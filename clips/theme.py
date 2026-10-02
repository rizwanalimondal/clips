"""Themes, colors, fonts, icon glyphs, the stylesheet and the painted app icon (shared look with Pomodoro).

`P` is the live palette: `apply()` rewrites it in place, so painting code always reads the current theme.
"""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPalette, QPen, QPixmap

THEMES = {
    "Dark": dict(dark=True, bg="#18181a", surface="#212124", surface2="#2a2a2e", hover="#333338",
                 border="#2f2f34", text="#f2f2f5", muted="#9b9ba3", faint="#5f5f66"),
    "Light": dict(dark=False, bg="#f3f3f6", surface="#ffffff", surface2="#ebebf0", hover="#e0e0e7",
                  border="#dedee5", text="#1c1c1f", muted="#6b6b74", faint="#a6a6ae"),
    "Midnight": dict(dark=True, bg="#000000", surface="#0f0f11", surface2="#1a1a1d", hover="#242428",
                     border="#1f1f23", text="#f2f2f5", muted="#8e8e96", faint="#4c4c53"),
    "Nord": dict(dark=True, bg="#2e3440", surface="#353c4a", surface2="#3d4556", hover="#465062",
                 border="#3f4758", text="#eceff4", muted="#a5adbd", faint="#6c768a"),
    "Paper": dict(dark=False, bg="#f4efe6", surface="#fbf8f2", surface2="#ece5d8", hover="#e2d9c9",
                  border="#e0d7c6", text="#3a3127", muted="#7c7163", faint="#b0a594"),
}
MODES = ["Match Windows", *THEMES]
ACCENTS = {"Tomato": "#ff6b5b", "Ocean": "#4f9dff", "Violet": "#a47cff", "Mint": "#34cf8f",
           "Amber": "#ffad33", "Rose": "#ff5c8d"}


def mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor.fromRgbF(*(x + (y - x) * t for x, y in zip(a.getRgbF()[:3], b.getRgbF()[:3]))).name()


def deepen(hex_color, amount=.1):
    h, s, l, a = QColor(hex_color).getHslF()
    return QColor.fromHslF(max(0.0, h), s, max(.3, l - amount), a).name()


def ink_on(color):
    def lin(v):
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in QColor(color).getRgbF()[:3])
    lum = .2126 * r + .7152 * g + .0722 * b
    return QColor("#18181a") if (lum + .05) / .05 >= 1.05 / (lum + .05) else QColor("#ffffff")


class Palette:
    def __init__(self):
        self.set("Dark", "Violet")

    def set(self, name, accent):
        t = THEMES[name]
        self.name, self.dark = name, t["dark"]
        self.accent_name = accent if accent in ACCENTS else "Violet"
        for k, v in t.items():
            setattr(self, k, v)
        self.raised = mix(self.surface, self.surface2, .55)
        a = ACCENTS[self.accent_name]
        self.accent = a if self.dark else deepen(a)

    def c(self, role, a=None):
        col = QColor(getattr(self, role) if isinstance(role, str) and hasattr(self, role) else role)
        if a is not None:
            col.setAlphaF(a)
        return col

    def overlay(self, a):
        return QColor(255, 255, 255, int(a * 255)) if self.dark else QColor(0, 0, 0, int(a * 200))


P = Palette()


def apply(mode, accent, system_dark):
    name = ("Dark" if system_dark else "Light") if mode == "Match Windows" else mode
    P.set(name if name in THEMES else "Dark", accent)


def accent_swatch(name):
    c = ACCENTS[name]
    return QColor(c if P.dark else deepen(c))


class G:
    """Segoe Fluent Icons code points."""
    SEARCH, PIN, DELETE, SETTINGS, CLOSE = "", "", "", "", ""
    LINK, IMAGE, FOLDER, FILE, COPY, PASTE = "", "", "", "", "", ""
    EDIT, MORE, PALETTE, TEXT, HISTORY, OPEN = "", "", "", "", "", ""
    PAUSE, PLAY, CHECK, WARN, DOWN, LEFT = "", "", "", "", "", ""
    ADD, MINUS = "", ""


def font(size, weight=400, display=False):
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display" if display else "Segoe UI Variable Text", "Segoe UI"])
    f.setPointSizeF(size)
    f.setWeight(QFont.Weight(weight))
    return f


def icon_font(px):
    f = QFont()
    f.setFamilies(["Segoe Fluent Icons", "Segoe MDL2 Assets"])
    f.setPixelSize(px)
    return f


def stylesheet():
    input_bg = P.surface2 if P.dark else P.surface
    card_border = "none" if P.dark else f"1px solid {P.border}"
    handle = P.text if P.dark else "#ffffff"
    handle_border = "none" if P.dark else f"1px solid {P.faint}"
    on_accent = ink_on(P.accent).name()
    return f"""
* {{ outline: none; }}
QWidget {{ color: {P.text}; font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 10pt; }}
QWidget#window, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {P.bg}; }}
QFrame#card {{ background: {P.surface}; border-radius: 12px; border: {card_border}; }}
QLabel {{ background: transparent; border: none; }}
QLabel#h1 {{ font-family: "Segoe UI Variable Display", "Segoe UI"; font-size: 17pt; font-weight: 600; }}
QLabel#h2 {{ color: {P.muted}; font-size: 8.5pt; font-weight: 600; letter-spacing: 1px; }}
QLabel#muted {{ color: {P.muted}; }}
QLabel#faint {{ color: {P.faint}; font-size: 9pt; }}
QLineEdit, QPlainTextEdit, QKeySequenceEdit QLineEdit {{
    background: {input_bg}; border: 1px solid {P.border}; border-radius: 8px; padding: 6px 10px;
    selection-background-color: {P.accent}; selection-color: {on_accent};
}}
QLineEdit:focus, QPlainTextEdit:focus {{ border: 1px solid {P.faint}; }}
QLineEdit#search {{ background: transparent; border: none; padding: 4px 2px; font-size: 11pt; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {P.hover}; border-radius: 3px; min-height: 30px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: {P.faint}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QScrollBar:horizontal {{ height: 0; }}
QMenu {{ background: {P.surface}; border: 1px solid {P.border}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 26px 7px 12px; border-radius: 6px; }}
QMenu::item:selected {{ background: {P.surface2}; }}
QMenu::item:disabled {{ color: {P.faint}; }}
QMenu::separator {{ height: 1px; background: {P.border}; margin: 5px 8px; }}
QMenu::indicator {{ width: 0; }}
QToolTip {{ background: {P.surface2}; color: {P.text}; border: 1px solid {P.border}; padding: 5px 8px; border-radius: 6px; }}
QListWidget {{ background: transparent; border: none; }}
QListWidget::item {{ border: none; }}
QMessageBox, QInputDialog, QDialog {{ background: {P.surface}; }}
QPushButton {{ background: {P.surface2}; border: none; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: {P.hover}; }}
QPushButton#danger {{ color: {"#ff8a80" if P.dark else "#c8372a"}; }}
QPushButton#primary {{ background: {P.accent}; color: {on_accent}; font-weight: 600; }}
QPushButton#primary:hover {{ background: {QColor(P.accent).lighter(110).name()}; }}
"""


def qpalette():
    pal = QPalette()
    for role, color in ((QPalette.Window, P.bg), (QPalette.Base, P.surface2), (QPalette.AlternateBase, P.surface),
                        (QPalette.Button, P.surface2), (QPalette.Text, P.text), (QPalette.WindowText, P.text),
                        (QPalette.ButtonText, P.text), (QPalette.ToolTipBase, P.surface2), (QPalette.ToolTipText, P.text),
                        (QPalette.PlaceholderText, P.faint), (QPalette.Highlight, P.accent),
                        (QPalette.HighlightedText, ink_on(P.accent).name())):
        pal.setColor(role, QColor(color))
    return pal


# -- the app icon: a little clipboard ---------------------------------------
def paint_icon(p, r, paused=False):
    s = r.width()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    board = QRectF(r.x() + s * .14, r.y() + s * .12, s * .72, s * .84)
    g = QLinearGradient(board.topLeft(), board.bottomRight())
    g.setColorAt(0, QColor("#b49bff" if not paused else "#9a9aa3"))
    g.setColorAt(1, QColor("#7b5cf0" if not paused else "#6b6b74"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(board, s * .12, s * .12)
    paper = board.adjusted(s * .1, s * .14, -s * .1, -s * .09)
    p.setBrush(QColor(255, 255, 255, 235))
    p.drawRoundedRect(paper, s * .05, s * .05)
    p.setPen(QPen(QColor(123, 92, 240, 150 if not paused else 90), max(1.0, s * .045), Qt.SolidLine, Qt.RoundCap))
    for i, w in enumerate((.75, .55, .68)):
        y = paper.top() + paper.height() * (.3 + i * .22)
        p.drawLine(QPointF(paper.left() + paper.width() * .14, y), QPointF(paper.left() + paper.width() * w, y))
    clip = QRectF(r.x() + s * .33, r.y() + s * .04, s * .34, s * .17)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#3a2a85" if not paused else "#4a4a52"))
    p.drawRoundedRect(clip, s * .06, s * .06)
    p.restore()


def app_icon(paused=False):
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        paint_icon(p, QRectF(0, 0, size, size), paused)
        p.end()
        icon.addPixmap(pm)
    return icon
