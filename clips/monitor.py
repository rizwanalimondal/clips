"""Watches the clipboard and saves what you copy."""
import os
import re

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QImage, QPixmap

from . import win32
from .store import content_hash

LINK = re.compile(r"(?:https?://|www\.)\S+")
COLOR = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})"
                   r"|rgba?\(\s*\d{1,3}\s*,\s*\d{1,3}\s*,\s*\d{1,3}\s*(?:,\s*[\d.]+\s*)?\)")
MAX_TEXT, MAX_HTML, MAX_PIXELS = 1_000_000, 2_000_000, 40_000_000


def text_kind(text):
    t = text.strip()
    if LINK.fullmatch(t):
        return "link"
    if COLOR.fullmatch(t):
        return "color"
    return "text"


def parse(mime, images=True):
    """Clipboard contents -> (kind, text, html, QImage) or None if there's nothing worth keeping."""
    if mime is None:
        return None
    if mime.hasUrls():
        urls = mime.urls()
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if paths and len(paths) == len(urls):
            return "files", "\n".join(paths), None, None
    if mime.hasText():
        text = mime.text()
        if text.strip():
            text = text[:MAX_TEXT]
            html = mime.html() if mime.hasHtml() else None
            if html and len(html) > MAX_HTML:
                html = None
            return text_kind(text), text, html, None
    if images and mime.hasImage():
        img = mime.imageData()
        if isinstance(img, QPixmap):
            img = img.toImage()
        if isinstance(img, QImage) and not img.isNull() and img.width() * img.height() <= MAX_PIXELS:
            return "image", None, None, img
    return None


class Monitor(QObject):
    captured = Signal(int, bool)  # clip id, is new

    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.cb = QGuiApplication.clipboard()
        self._debounce = QTimer(self, singleShot=True, interval=120)  # apps often set the clipboard in bursts
        self._debounce.timeout.connect(self.capture)
        self.cb.dataChanged.connect(self._debounce.start)

    def excluded(self, exe, app):
        names = {x.strip().lower().removesuffix(".exe") for x in self.ctl.s["exclude"] if x.strip()}
        return exe.removesuffix(".exe") in names or app.lower() in names

    def capture(self, retry=True):
        s = self.ctl.s
        if s["paused"] or win32.ignore_requested():
            return
        try:
            if win32.clipboard_private():  # password managers mark their copies this way
                return
        except Exception:
            pass
        pid, path = win32.clipboard_owner()
        ours = pid == os.getpid()
        exe = os.path.basename(path).lower() if path else ""
        app = win32.app_name(path) if path else ""
        if exe and self.excluded(exe, app):
            return
        item = parse(self.cb.mimeData(), s["images"])
        if item is None:
            if retry:  # the clipboard can be briefly locked by the app that's writing to it
                QTimer.singleShot(150, lambda: self.capture(False))
            return
        self.save(item, None if ours else exe, None if ours else app)

    def save(self, item, exe, app):
        kind, text, html, img = item
        store, image_name, size = self.ctl.store, None, None
        if kind == "image":
            img = img.convertToFormat(QImage.Format_ARGB32)
            digest = content_hash("image", bytes(img.constBits()))
            image_name = f"{digest}.png"
            path = store.image_path(image_name)
            if not os.path.exists(path):
                img.save(path, "PNG")
            size = (img.width(), img.height())
        else:
            digest = content_hash(kind, text)
        clip_id, new = store.add(kind, text, html, image_name, size, digest, exe, app)
        if new:
            store.prune(self.ctl.s["max_items"], self.ctl.s["keep_days"])
        self.captured.emit(clip_id, new)
        return clip_id
