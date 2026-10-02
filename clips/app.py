"""App shell: tray icon, global hotkey, pasting, toast, theme, single instance."""
import datetime as dt
import getpass
import json
import os
import sys
import traceback
from ctypes import wintypes as wt

from PySide6.QtCore import QMimeData, QObject, QPoint, QPropertyAnimation, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QGuiApplication, QImage
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

from . import theme, win32
from .monitor import Monitor
from .popup import Popup
from .settings import SettingsWindow
from .store import Store
from .theme import G, P, app_icon, font, icon_font
from .widgets import painter

APPDIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Clips")
DEFAULTS = {
    "hotkey": "Alt+Shift+V", "position": "Mouse pointer", "paste_plain": False, "autostart": False,
    "paused": False, "theme": "Match Windows", "accent": "Violet",
    "max_items": 1000, "keep_days": 30, "images": True,
    "exclude": ["KeePass", "KeePassXC", "1Password", "Bitwarden"],
    "welcomed": False,
}


class Settings(dict):
    def __init__(self, folder):
        super().__init__(DEFAULTS)
        self.path = os.path.join(folder, "settings.json")
        try:
            with open(self.path, encoding="utf-8") as f:
                self.update({k: v for k, v in json.load(f).items() if k in DEFAULTS})
        except Exception:
            pass

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass


class Toast(QWidget):
    """A small 'Copied' bubble that fades out by itself."""

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.text = ""
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.finished.connect(lambda: self.hide() if self.windowOpacity() < .05 else None)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(lambda: self._animate(1.0, 0.0, 300))

    def _animate(self, a, b, ms):
        self.fade.stop()
        self.fade.setDuration(ms)
        self.fade.setStartValue(a)
        self.fade.setEndValue(b)
        self.fade.start()

    def show_text(self, text, ms=1400):
        from PySide6.QtGui import QFontMetrics
        self.text = text
        self.setFixedSize(QFontMetrics(font(9.5, 600)).horizontalAdvance(text) + 56, 38)
        pos = QCursor.pos() + QPoint(14, 18)
        g = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
        self.move(min(pos.x(), g.right() - self.width()), min(pos.y(), g.bottom() - self.height()))
        self.setWindowOpacity(0.0)
        self.show()
        self._animate(0.0, 1.0, 120)
        self.timer.start(ms)

    def paintEvent(self, _e):
        p = painter(self)
        r = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.NoPen)
        p.setBrush(P.c("surface2"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setPen(P.c("accent"))
        p.setFont(icon_font(13))
        p.drawText(QRectF(14, 0, 18, r.height()), Qt.AlignCenter, G.CHECK)
        p.setPen(P.c("text"))
        p.setFont(font(9.5, 600))
        p.drawText(r.adjusted(38, 0, -14, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text)


class HotkeyHost(QWidget):
    """An invisible window that receives the global hotkey message."""
    pressed = Signal()

    def nativeEvent(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wt.MSG.from_address(int(message))
            if msg.message == 0x0312 and msg.wParam == 1:  # WM_HOTKEY
                self.pressed.emit()
                return True, 0
        return super().nativeEvent(event_type, message)


class Controller(QObject):
    def __init__(self, start_hidden=False):
        super().__init__()
        self.s = Settings(APPDIR)
        self.store = Store(APPDIR)
        self.icon = app_icon()
        self.settings_win = None
        self.hotkey_ok = False
        self.apply_theme()
        self.store.prune(self.s["max_items"], self.s["keep_days"])

        self.monitor = Monitor(self)
        self.popup = Popup(self)
        self.toast = Toast()
        self.host = HotkeyHost()
        self.host.pressed.connect(self.hotkey)
        self.register_hotkey()

        self.tray = QSystemTrayIcon(self.icon, self)
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._fill_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(lambda r: self.open_popup(None, center=False) if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        self._tray_state()

        self._system_dark = win32.apps_dark()
        self.theme_watch = QTimer(self, interval=3000)
        self.theme_watch.timeout.connect(self._check_system_theme)
        self.theme_watch.start()
        self.daily = QTimer(self, interval=3600 * 1000)  # expire old clips even if the app runs for weeks
        self.daily.timeout.connect(lambda: self.store.prune(self.s["max_items"], self.s["keep_days"]))
        self.daily.start()

        if not self.s["welcomed"]:
            self.s["welcomed"] = True
            self.s.save()
            QTimer.singleShot(800, lambda: self.tray.showMessage(
                "Clips is ready", f"Copy anything, then press {self.s['hotkey']} to see and paste your history.",
                self.icon, 8000))
        if not start_hidden:
            QTimer.singleShot(250, lambda: self.open_popup(None, center=True))

    # -- popup -----------------------------------------------------------
    def hotkey(self):
        if self.popup.isVisible():
            self.popup.hide()
            return
        fg = win32.foreground()
        target = fg if fg and win32.window_pid(fg) != os.getpid() else None
        self.open_popup(target, center=self.s["position"] == "Screen center")

    def open_popup(self, target, center=False):
        self.popup.open(target, at_cursor=not center)

    def use(self, clip_id, plain=None, paste=True):
        """Put a clip on the clipboard and, if Clips was opened from another app, paste it there."""
        c = self.store.get(clip_id)
        if not c:
            return
        plain = self.s["paste_plain"] if plain is None else plain
        mime = QMimeData()
        if c["kind"] == "image":
            mime.setImageData(QImage(self.store.image_path(c["image"])))
        elif c["kind"] == "files":
            paths = [p for p in c["text"].splitlines() if p]
            mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
            mime.setText(c["text"])
        else:
            mime.setText(c["text"])
            if c["html"] and not plain:
                mime.setHtml(c["html"])
        QGuiApplication.clipboard().setMimeData(mime)
        self.store.touch(clip_id)
        target = self.popup.target if paste else None
        self.popup.hide()
        if target:
            QTimer.singleShot(60, lambda: self._paste(target))
        else:
            self.toast.show_text("Copied")

    def _paste(self, target):
        if win32.force_foreground(target):
            QTimer.singleShot(40, lambda: None if win32.send_paste(target)
                              else self.toast.show_text("Copied. Press Ctrl+V to paste"))
        else:  # the app closed, or Windows wouldn't hand focus back: leave it on the clipboard
            self.toast.show_text("Copied. Press Ctrl+V to paste")

    # -- tray --------------------------------------------------------------
    def _fill_menu(self):
        m = self.menu
        m.clear()
        m.addAction(f"Open Clips\t{self.s['hotkey']}").triggered.connect(lambda: self.open_popup(None, center=True))
        m.addAction("Resume saving" if self.s["paused"] else "Pause saving").triggered.connect(
            lambda: self.set_setting("paused", not self.s["paused"]))
        m.addAction("Settings…").triggered.connect(self.open_settings)
        m.addSeparator()
        m.addAction("Quit Clips").triggered.connect(self.quit)

    def _tray_state(self):
        paused = self.s["paused"]
        self.tray.setIcon(app_icon(paused))
        self.tray.setToolTip(f"Clips  ·  {'paused' if paused else self.s['hotkey'] + ' to open'}")

    def open_settings(self):
        if self.settings_win is None:
            self.settings_win = SettingsWindow(self)
        self.settings_win.sync()
        self.settings_win.show()
        self.settings_win.raise_()
        self.settings_win.activateWindow()

    # -- settings & theme ------------------------------------------------
    def set_setting(self, key, value):
        self.s[key] = value
        self.s.save()
        if key in ("theme", "accent"):
            self.apply_theme()
        elif key == "hotkey":
            self.register_hotkey()
        elif key == "paused":
            self._tray_state()
            if self.settings_win:
                self.settings_win.sync()
            if self.popup.isVisible():
                self.popup.refresh(keep=True)
        elif key == "autostart":
            pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
            try:
                win32.set_autostart(value, f'"{pyw}" "{os.path.abspath(sys.argv[0])}" --tray')
            except OSError:
                pass
        elif key in ("max_items", "keep_days"):
            self.store.prune(self.s["max_items"], self.s["keep_days"])

    def register_hotkey(self):
        hwnd = int(self.host.winId())
        win32.unregister_hotkey(hwnd, 1)
        self.hotkey_ok = win32.register_hotkey(hwnd, 1, self.s["hotkey"])
        if self.settings_win:
            self.settings_win.show_status()
        if hasattr(self, "tray"):
            self._tray_state()

    def apply_theme(self):
        self._system_dark = win32.apps_dark()
        theme.apply(self.s["theme"], self.s["accent"], self._system_dark)
        app = QApplication.instance()
        app.setPalette(theme.qpalette())
        app.setStyleSheet(theme.stylesheet())
        if self.settings_win:
            self.settings_win.style_titlebar()
        for w in QApplication.allWidgets():
            w.update()

    def _check_system_theme(self):
        if self.s["theme"] == "Match Windows" and win32.apps_dark() != self._system_dark:
            self.apply_theme()

    def quit(self):
        win32.unregister_hotkey(int(self.host.winId()), 1)
        self.tray.hide()
        QApplication.quit()


def _log_errors():
    path = os.path.join(APPDIR, "error.log")

    def hook(kind, value, tb):
        try:
            os.makedirs(APPDIR, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"\n--- {dt.datetime.now():%Y-%m-%d %H:%M:%S}\n")
                f.write("".join(traceback.format_exception(kind, value, tb)))
        except Exception:
            pass
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = hook


def main():
    _log_errors()
    win32.set_app_id("Clips.ClipboardManager")
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Clips")
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())

    name = f"clips-clipboard-{getpass.getuser()}"
    sock = QLocalSocket()
    sock.connectToServer(name)
    if sock.waitForConnected(300):  # already running: open that one instead
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return 0
    server = QLocalServer()
    QLocalServer.removeServer(name)
    server.listen(name)

    ctl = Controller(start_hidden="--tray" in sys.argv)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), ctl.open_popup(None, center=True)))
    return app.exec()
