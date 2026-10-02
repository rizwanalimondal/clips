"""The popup: search, filters and the list of clips. Click or Enter pastes into the app you came from."""
import datetime as dt
import os
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFontMetrics, QGuiApplication, QPainterPath, QPen,
                           QPixmap, QTextLayout)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QInputDialog, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import win32
from .monitor import text_kind
from .theme import G, P, font, icon_font
from .widgets import IconButton, label, painter

FILTERS = ["All", "Pinned", "Text", "Links", "Images", "Files"]
SHADOW = 16


def ago(ts):
    d = time.time() - ts
    if d < 60:
        return "now"
    if d < 3600:
        return f"{int(d // 60)}m ago"
    if d < 86400:
        return f"{int(d // 3600)}h ago"
    day, today = dt.date.fromtimestamp(ts), dt.date.today()
    if day == today - dt.timedelta(days=1):
        return "yesterday"
    if (today - day).days < 7:
        return day.strftime("%A")
    return day.strftime("%b %d")


def preview(c):
    if c["kind"] == "image":
        return f"Image  ·  {c['width']} × {c['height']}"
    if c["kind"] == "files":
        paths = [p for p in (c["text"] or "").splitlines() if p]
        names = ", ".join(os.path.basename(p.rstrip("\\/")) or p for p in paths[:4])
        return names + (f"  +{len(paths) - 4} more" if len(paths) > 4 else "")
    return " ".join((c["text"] or "").split())[:400]


def wrap_two(text, f, width):
    """Up to two lines of word-wrapped text, the second elided if it runs over."""
    layout = QTextLayout(text, f)
    layout.beginLayout()
    spans = []
    while len(spans) < 2:
        line = layout.createLine()
        if not line.isValid():
            break
        line.setLineWidth(width)
        spans.append((line.textStart(), line.textLength()))
    layout.endLayout()
    lines = [text[s:s + n].strip() for s, n in spans]
    if len(spans) == 2 and sum(spans[1]) < len(text):
        lines[1] = QFontMetrics(f).elidedText(text[spans[1][0]:], Qt.ElideRight, int(width))
    return lines or [""]


class FilterBar(QWidget):
    changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.index = 0
        self.setFixedHeight(30)
        self.setCursor(Qt.PointingHandCursor)

    @property
    def current(self):
        return FILTERS[self.index]

    def select(self, i, emit=True):
        self.index = i % len(FILTERS)
        self.update()
        if emit:
            self.changed.emit(self.current)

    def mousePressEvent(self, e):
        self.select(int(e.position().x() / (self.width() / len(FILTERS))))

    def paintEvent(self, _e):
        p = painter(self)
        seg = self.width() / len(FILTERS)
        for i, name in enumerate(FILTERS):
            r = QRectF(i * seg + 1, 1, seg - 2, self.height() - 2)
            sel = i == self.index
            if sel:
                p.setPen(Qt.NoPen)
                p.setBrush(P.c("surface2"))
                p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            p.setPen(P.c("text") if sel else P.c("muted"))
            p.setFont(font(9, 600 if sel else 400))
            p.drawText(r, Qt.AlignCenter, name)


class ClipDelegate(QStyledItemDelegate):
    ROW = 66

    def __init__(self, popup):
        super().__init__(popup)
        self.popup = popup
        self.thumbs = {}

    def sizeHint(self, opt, idx):
        return QSize(opt.rect.width(), self.ROW)

    def _rects(self, rect):
        r = QRectF(rect).adjusted(2, 2, -2, -2)
        tile = QRectF(r.x() + 10, r.center().y() - 21, 42, 42)
        pin = QRectF(r.right() - 62, r.center().y() - 14, 28, 28)
        trash = QRectF(r.right() - 32, r.center().y() - 14, 28, 28)
        return r, tile, pin, trash

    def _thumb(self, name, side):
        pm = self.thumbs.get(name)
        if pm is None:
            src = QPixmap(self.popup.ctl.store.image_path(name))
            if src.isNull():
                pm = QPixmap()
            else:
                pm = src.scaled(side * 2, side * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                pm = pm.copy((pm.width() - side * 2) // 2, (pm.height() - side * 2) // 2, side * 2, side * 2)
            if len(self.thumbs) > 300:
                self.thumbs.clear()
            self.thumbs[name] = pm
        return pm

    def paint(self, p, opt, idx):
        c = idx.data(Qt.UserRole)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
        r, tile, pin, trash = self._rects(opt.rect)
        selected = idx.row() == self.popup.list.currentRow()
        hover = bool(opt.state & QStyle.State_MouseOver)
        if selected or hover:
            p.setPen(Qt.NoPen)
            p.setBrush(P.c("surface2") if selected else P.c("raised"))
            p.drawRoundedRect(r, 10, 10)
        if selected:
            p.setBrush(P.c("accent"))
            p.drawRoundedRect(QRectF(r.x(), r.y() + 14, 3, r.height() - 28), 1.5, 1.5)

        # leading tile: thumbnail, color swatch or kind icon
        clip = QPainterPath()
        clip.addRoundedRect(tile, 9, 9)
        kind = c["kind"]
        if kind == "image" and c["image"]:
            pm = self._thumb(c["image"], 42)
            p.save()
            p.setClipPath(clip)
            p.fillRect(tile, P.overlay(.06))
            if not pm.isNull():
                p.drawPixmap(tile, pm, QRectF(pm.rect()))
            p.restore()
        elif kind == "color" and QColor((c["text"] or "").strip()).isValid():
            p.setPen(QPen(P.overlay(.15), 1))
            p.setBrush(QColor(c["text"].strip()))
            p.drawPath(clip)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(P.overlay(.06))
            p.drawPath(clip)
            p.setPen(P.c("accent") if kind == "link" else P.c("muted"))
            p.setFont(icon_font(17))
            p.drawText(tile, Qt.AlignCenter, {"link": G.LINK, "files": G.FOLDER, "color": G.PALETTE}.get(kind, G.TEXT))

        # right side: shortcut number, pin and delete on hover
        right = r.right() - 12
        if hover:
            for rect, glyph, on in ((pin, G.PIN, c["pinned"]), (trash, G.DELETE, False)):
                p.setPen(P.c("accent") if on else P.c("muted"))
                p.setFont(icon_font(13))
                p.drawText(rect, Qt.AlignCenter, glyph)
            right = pin.left() - 4
        else:
            if c["pinned"]:
                p.setPen(P.c("accent"))
                p.setFont(icon_font(12))
                p.drawText(QRectF(right - 16, r.y() + 8, 16, 16), Qt.AlignCenter, G.PIN)
            if idx.row() < 9:
                p.setPen(P.c("faint"))
                p.setFont(font(8))
                p.drawText(QRectF(right - 40, r.bottom() - 22, 40, 14), Qt.AlignRight | Qt.AlignVCenter,
                           f"Ctrl+{idx.row() + 1}")
            right -= 22

        # main text
        x = tile.right() + 12
        width = max(40.0, right - x)
        body = preview(c)
        if c["title"]:
            tf = font(10, 600)
            p.setFont(tf)
            p.setPen(P.c("text"))
            p.drawText(QRectF(x, r.y() + 7, width, 19), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(tf).elidedText(c["title"], Qt.ElideRight, int(width)))
            p.setFont(font(9))
            p.setPen(P.c("muted"))
            p.drawText(QRectF(x, r.y() + 25, width, 17), Qt.AlignVCenter | Qt.AlignLeft,
                       QFontMetrics(font(9)).elidedText(body, Qt.ElideRight, int(width)))
        else:
            bf = font(9.5)
            p.setFont(bf)
            p.setPen(P.c("text"))
            for i, line in enumerate(wrap_two(body, bf, width)):
                p.drawText(QRectF(x, r.y() + 7 + i * 17, width, 17), Qt.AlignVCenter | Qt.AlignLeft, line)
        meta = [m for m in (c["source_app"], ago(c["used"])) if m]
        if c["size"] and c["size"] > 400 and kind == "text":
            meta.append(f"{c['size']:,} characters")
        p.setFont(font(8))
        p.setPen(P.c("faint"))
        p.drawText(QRectF(x, r.bottom() - 21, width, 14), Qt.AlignVCenter | Qt.AlignLeft,
                   QFontMetrics(font(8)).elidedText("  ·  ".join(meta), Qt.ElideRight, int(width)))
        p.restore()

    def editorEvent(self, event, model, opt, idx):
        if event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton:
            c = idx.data(Qt.UserRole)
            _r, _tile, pin, trash = self._rects(opt.rect)
            pos = event.position()
            if pin.contains(pos):
                self.popup.toggle_pin(c)
            elif trash.contains(pos):
                self.popup.delete(c)
            else:
                self.popup.use(c)
            return True
        return False


class Popup(QWidget):
    def __init__(self, ctl):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.ctl, self.target, self.busy = ctl, None, 0
        self.setFixedSize(440 + 2 * SHADOW, 580 + 2 * SHADOW)
        v = QVBoxLayout(self)
        v.setContentsMargins(SHADOW + 12, SHADOW + 10, SHADOW + 12, SHADOW + 10)
        v.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        icon = label(G.SEARCH, "muted")
        icon.setStyleSheet('font-family: "Segoe Fluent Icons", "Segoe MDL2 Assets"; font-size: 15px;')  # beats the app font
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Search clipboard history")
        self.search.installEventFilter(self)
        self.search.textChanged.connect(lambda: self._debounce.start())
        self.pause_btn = IconButton(G.PAUSE, 32, 13, "")
        self.pause_btn.clicked.connect(lambda: ctl.set_setting("paused", not ctl.s["paused"]))
        gear = IconButton(G.SETTINGS, 32, 14, "Settings")
        gear.clicked.connect(lambda: (self.hide(), ctl.open_settings()))
        head.addSpacing(4)
        head.addWidget(icon)
        head.addWidget(self.search, 1)
        head.addWidget(self.pause_btn)
        head.addWidget(gear)
        v.addLayout(head)

        self.filters = FilterBar()
        self.filters.changed.connect(lambda _: self.refresh())
        v.addWidget(self.filters)

        self.list = QListWidget()
        self.delegate = ClipDelegate(self)
        self.list.setItemDelegate(self.delegate)
        self.list.setMouseTracking(True)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.setSelectionMode(QAbstractItemView.NoSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.currentRowChanged.connect(lambda _: self.list.viewport().update())
        v.addWidget(self.list, 1)
        self.empty = label("", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        v.addWidget(self.empty, 1)

        foot = QHBoxLayout()
        self.hint = label("", "faint")
        self.count = label("", "faint")
        foot.addWidget(self.hint, 1)
        foot.addWidget(self.count)
        v.addLayout(foot)

        self._debounce = QTimer(self, singleShot=True, interval=90)
        self._debounce.timeout.connect(self.refresh)
        ctl.monitor.captured.connect(lambda *_: self.refresh(keep=True) if self.isVisible() else None)

    # -- showing -------------------------------------------------------
    def open(self, target, at_cursor):
        self.target = target
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.filters.select(0, emit=False)
        self.refresh()
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        g = screen.availableGeometry()
        if at_cursor:
            pos = QCursor.pos() - QPoint(SHADOW + 40, SHADOW + 20)
        else:
            pos = g.center() - QPoint(self.width() // 2, self.height() // 2)
        pos.setX(max(g.left() - SHADOW, min(pos.x(), g.right() - self.width() + SHADOW)))
        pos.setY(max(g.top() - SHADOW, min(pos.y(), g.bottom() - self.height() + SHADOW)))
        self.move(pos)
        self.show()
        self.raise_()
        win32.force_foreground(int(self.winId()))
        self.activateWindow()
        self.search.setFocus()

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and not self.isActiveWindow() and self.isVisible():
            QTimer.singleShot(0, self._maybe_hide)
        super().changeEvent(e)

    def _maybe_hide(self):
        if self.busy or self.isActiveWindow() or QApplication.activePopupWidget() or QApplication.activeModalWidget():
            return
        self.hide()

    def refresh(self, keep=False):
        current = self.list.currentItem().data(Qt.UserRole)["id"] if keep and self.list.currentItem() else None
        query, filt = self.search.text(), self.filters.current
        items = self.ctl.store.items(filt, query)
        self.list.clear()
        row = 0
        for i, c in enumerate(items):
            it = QListWidgetItem()
            it.setData(Qt.UserRole, c)
            self.list.addItem(it)
            if c["id"] == current:
                row = i
        self.list.setCurrentRow(row if items else -1)
        self.list.setVisible(bool(items))
        self.empty.setVisible(not items)
        if query:
            self.empty.setText(f"Nothing matches “{query}”.")
        elif filt == "Pinned":
            self.empty.setText("Nothing pinned yet.\nRight-click a clip (or press Ctrl+P) to keep it forever.")
        elif filt != "All":
            self.empty.setText(f"No {filt.lower()} copied yet.")
        else:
            self.empty.setText("Copy something and it'll show up here.")
        paused = self.ctl.s["paused"]
        self.pause_btn.set_glyph(G.PLAY if paused else G.PAUSE, "Resume saving" if paused else "Pause saving")
        self.pause_btn.tint = "accent" if paused else None
        self.pause_btn.update()
        if paused:
            self.hint.setText("Saving is paused. New copies aren't recorded.")
        elif self.target:
            self.hint.setText("Enter paste  ·  Shift+Enter plain  ·  Ctrl+P pin")
        else:
            self.hint.setText("Enter copy  ·  Ctrl+P pin  ·  Shift+Del delete")
        n = len(items)
        self.count.setText(f"{n}{'+' if n >= 400 else ''} clip{'' if n == 1 else 's'}" if items else "")

    # -- actions -------------------------------------------------------
    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.UserRole) if it else None

    def use(self, c, plain=None):
        if c:
            self.ctl.use(c["id"], plain)

    def toggle_pin(self, c):
        if c:
            self.ctl.store.set_pinned(c["id"], not c["pinned"])
            self.refresh(keep=True)

    def delete(self, c):
        if c:
            row = self.list.currentRow()
            self.ctl.store.delete(c["id"])
            self.refresh()
            self.list.setCurrentRow(min(row, self.list.count() - 1))

    def _dialog(self, fn):
        self.busy += 1
        try:
            return fn()
        finally:
            self.busy -= 1
            self.activateWindow()
            self.search.setFocus()

    def rename(self, c):
        title, ok = self._dialog(lambda: QInputDialog.getText(self, "Name this clip", "Name (shown instead of the text):",
                                                              text=c["title"] or ""))
        if ok:
            self.ctl.store.set_title(c["id"], title.strip())
            if title.strip() and not c["pinned"]:
                self.ctl.store.set_pinned(c["id"], True)  # named clips are snippets: keep them
            self.refresh(keep=True)

    def edit(self, c):
        full = self.ctl.store.get(c["id"])
        text, ok = self._dialog(lambda: QInputDialog.getMultiLineText(self, "Edit clip", "Text:", full["text"] or ""))
        if ok and text.strip():
            self.ctl.store.set_text(c["id"], text, text_kind(text))
            self.refresh(keep=True)

    def _menu(self, pos):
        it = self.list.itemAt(pos)
        if not it:
            return
        self.list.setCurrentItem(it)
        c = it.data(Qt.UserRole)
        textual = c["kind"] in ("text", "link", "color")
        m = QMenu(self)
        if self.target:
            m.addAction("Paste").triggered.connect(lambda: self.use(c))
            if textual:
                m.addAction("Paste as plain text").triggered.connect(lambda: self.use(c, plain=True))
        m.addAction("Copy").triggered.connect(lambda: self.ctl.use(c["id"], paste=False))
        m.addSeparator()
        m.addAction("Unpin" if c["pinned"] else "Pin (keep forever)").triggered.connect(lambda: self.toggle_pin(c))
        m.addAction("Rename…").triggered.connect(lambda: self.rename(c))
        if textual:
            m.addAction("Edit…").triggered.connect(lambda: self.edit(c))
        if c["kind"] == "link":
            url = c["text"].strip()
            m.addAction("Open link").triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl(url if "://" in url else "https://" + url)))
        if c["kind"] == "files":
            first = (c["text"] or "").splitlines()[0]
            m.addAction("Show in folder").triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(first))))
        m.addSeparator()
        m.addAction("Delete").triggered.connect(lambda: self.delete(c))
        self._dialog(lambda: m.exec(self.list.viewport().mapToGlobal(pos)))

    # -- keyboard ------------------------------------------------------
    def eventFilter(self, obj, e):
        if obj is self.search and e.type() == QEvent.KeyPress:
            key, mods = e.key(), e.modifiers()
            n = self.list.count()
            row = self.list.currentRow()
            page = max(1, self.list.viewport().height() // ClipDelegate.ROW)
            moves = {Qt.Key_Down: 1, Qt.Key_Up: -1, Qt.Key_PageDown: page, Qt.Key_PageUp: -page}
            if key in moves and n:
                self.list.setCurrentRow(max(0, min(n - 1, row + moves[key])))
                return True
            if key in (Qt.Key_Home, Qt.Key_End) and mods & Qt.ControlModifier and n:
                self.list.setCurrentRow(0 if key == Qt.Key_Home else n - 1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                shift = bool(mods & Qt.ShiftModifier)
                self.use(self.current(), plain=(not self.ctl.s["paste_plain"]) if shift else None)
                return True
            if key == Qt.Key_Escape:
                self.hide()
                return True
            if key in (Qt.Key_Tab, Qt.Key_Backtab):
                self.filters.select(self.filters.index + (-1 if key == Qt.Key_Backtab else 1))
                return True
            if mods & Qt.ControlModifier and Qt.Key_1 <= key <= Qt.Key_9:
                i = key - Qt.Key_1
                if i < n:
                    self.use(self.list.item(i).data(Qt.UserRole))
                return True
            if mods & Qt.ControlModifier and key == Qt.Key_P:
                self.toggle_pin(self.current())
                return True
            if mods & Qt.ShiftModifier and key == Qt.Key_Delete:
                self.delete(self.current())
                return True
            if key == Qt.Key_F2 and self.current():
                self.rename(self.current())
                return True
        return super().eventFilter(obj, e)

    def paintEvent(self, _e):
        p = painter(self)
        card = QRectF(self.rect()).adjusted(SHADOW, SHADOW, -SHADOW, -SHADOW)
        p.setPen(Qt.NoPen)
        for i in range(SHADOW, 0, -2):  # soft drop shadow
            p.setBrush(QColor(0, 0, 0, int(34 * (1 - i / SHADOW) ** 2)))
            p.drawRoundedRect(card.adjusted(-i, -i + 3, i, i + 3), 14 + i, 14 + i)
        p.setPen(QPen(P.c("border"), 1))
        p.setBrush(P.c("surface"))
        p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 14, 14)
