"""Settings window."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QHBoxLayout, QKeySequenceEdit, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from . import win32
from .theme import MODES, P
from .widgets import Card, Dropdown, Swatches, Toggle, label

KEEP_ITEMS = {100: "100 clips", 500: "500 clips", 1000: "1,000 clips", 5000: "5,000 clips"}
KEEP_DAYS = {1: "1 day", 7: "7 days", 30: "30 days", 90: "90 days", 0: "Never"}
POSITIONS = ["Mouse pointer", "Screen center"]
ENTER = ["With formatting", "As plain text"]


class SettingsWindow(QWidget):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        s = ctl.s
        self.setObjectName("window")
        self.setWindowTitle("Clips settings")
        self.setWindowIcon(ctl.icon)
        self.resize(460, 680)
        self.setMinimumWidth(420)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body = QWidget()
        body.setObjectName("page")
        self.v = QVBoxLayout(body)
        self.v.setContentsMargins(20, 14, 20, 20)
        self.v.setSpacing(8)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.NoFrame)
        area.setWidget(body)
        outer.addWidget(area)
        self.v.addWidget(label("Settings", "h1"))

        c = self._section("General")
        self.hotkey = QKeySequenceEdit(QKeySequence(s["hotkey"]))
        self.hotkey.setMaximumSequenceLength(1)
        self.hotkey.setFixedWidth(150)
        self.hotkey.editingFinished.connect(self._set_hotkey)
        self._row(c, "Open Clips with", "Works from any app", self.hotkey)
        self.hk_status = label("", "faint", wrap=True)
        c.layout().addWidget(self.hk_status)
        self._row(c, "Open at", None, self._dropdown("position", {p: p for p in POSITIONS}, 150))
        enter = Dropdown(ENTER, ENTER[int(s["paste_plain"])], 150)
        enter.changed.connect(lambda v: ctl.set_setting("paste_plain", v == ENTER[1]))
        self._row(c, "Enter pastes", "Shift+Enter does the other one", enter)
        self._row(c, "Start with Windows", "Runs quietly in the tray", self._toggle("autostart"))
        self.pause = self._toggle("paused")
        self._row(c, "Pause saving", "Nothing new is recorded until you turn this off", self.pause)

        c = self._section("Appearance")
        theme = Dropdown(MODES, s["theme"], 150)
        theme.changed.connect(lambda v: ctl.set_setting("theme", v))
        self._row(c, "Theme", None, theme)
        sw = Swatches(s["accent"])
        sw.changed.connect(lambda v: ctl.set_setting("accent", v))
        self._row(c, "Accent color", None, sw)

        c = self._section("History")
        self._row(c, "Keep up to", "Pinned clips don't count and are never removed",
                  self._dropdown("max_items", KEEP_ITEMS, 130))
        self._row(c, "Forget clips after", None, self._dropdown("keep_days", KEEP_DAYS, 130))
        self._row(c, "Save images", "Screenshots and copied pictures", self._toggle("images"))
        c.layout().addWidget(label("Never save copies from these apps  (one per line)", "muted"))
        apps = QPlainTextEdit("\n".join(s["exclude"]))
        apps.setFixedHeight(84)
        t = QTimer(apps, singleShot=True, interval=500)
        t.timeout.connect(lambda: ctl.set_setting("exclude", [x.strip() for x in apps.toPlainText().splitlines()
                                                              if x.strip()]))
        apps.textChanged.connect(t.start)
        c.layout().addWidget(apps)
        row = QHBoxLayout()
        clear = QPushButton("Clear history…")
        clear.setObjectName("danger")
        clear.clicked.connect(self._clear)
        row.addWidget(clear)
        row.addStretch()
        c.layout().addLayout(row)

        self.v.addWidget(label("Copies that password managers mark as private are never recorded. "
                               "Everything stays on this PC.", "faint", wrap=True))
        self.v.addStretch()
        self.show_status()

    def _section(self, title):
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(label(title.upper(), "h2"))
        card = Card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 10, 12, 12)
        cl.setSpacing(6)
        lay.addWidget(card)
        self.v.addWidget(box)
        return card

    def _row(self, card, title, sub, control):
        row = QHBoxLayout()
        row.setSpacing(12)
        text = QVBoxLayout()
        text.setSpacing(0)
        text.addWidget(label(title))
        if sub:
            text.addWidget(label(sub, "faint", wrap=True))
        row.addLayout(text, 1)
        row.addWidget(control, 0, Qt.AlignVCenter | Qt.AlignRight)
        card.layout().addLayout(row)

    def _toggle(self, key):
        t = Toggle(bool(self.ctl.s[key]))
        t.toggled.connect(lambda on: self.ctl.set_setting(key, on))
        return t

    def _dropdown(self, key, options, width):
        d = Dropdown(list(options.values()), options.get(self.ctl.s[key], list(options.values())[0]), width)
        d.changed.connect(lambda v: self.ctl.set_setting(key, {n: k for k, n in options.items()}[v]))
        return d

    def _set_hotkey(self):
        text = self.hotkey.keySequence().toString(QKeySequence.PortableText).split(",")[0].strip()
        if text:
            self.ctl.set_setting("hotkey", text)
        self.show_status()

    def show_status(self):
        if self.ctl.hotkey_ok:
            self.hk_status.setText(f"✓  Press {self.ctl.s['hotkey']} anywhere to open Clips.")
        else:
            self.hk_status.setText(f"⚠  {self.ctl.s['hotkey']} couldn't be registered. Another app may be using it, "
                                   "or it needs Ctrl, Alt, Shift or Win.")

    def sync(self):
        self.pause.set_quietly(self.ctl.s["paused"])

    def _clear(self):
        box = QMessageBox(QMessageBox.Warning, "Clear history",
                          "Delete every clip except pinned ones? This can't be undone.",
                          QMessageBox.Cancel | QMessageBox.Yes, self)
        box.button(QMessageBox.Yes).setText("Clear")
        if box.exec() == QMessageBox.Yes:
            self.ctl.store.clear()

    def showEvent(self, e):
        super().showEvent(e)
        self.style_titlebar()

    def style_titlebar(self):
        win32.style_titlebar(int(self.winId()), P.bg, P.muted, P.border, P.dark)
