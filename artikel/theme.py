"""Farben, Schrift und Stylesheet, umschaltbar zwischen hell und dunkel."""
from PySide6.QtGui import QColor, QPalette

FONT_FAMILY = "Segoe UI"
MONO_FAMILY = "Cascadia Mono, Consolas"

PALETTES = {
    "light": dict(
        accent="#2b59c3", accent_hover="#234aa6", accent_soft="#eef3fd", on_accent="#ffffff",
        bg="#f6f7f9", surface="#ffffff", border="#e4e7ec", border_strong="#d0d5dd",
        text="#101828", muted="#667085", faint="#98a2b3", danger="#d92d20", danger_soft="#fef3f2",
        ok="#079455", placeholder="#f2f4f7", hover="#f9fafb", foot="#fcfcfd", drop="#fafbfc",
        primary_disabled="#a4b6e3", scroll="#cfd4dc", scroll_hover="#b0b7c3", img_bg="#ffffff",
        tooltip_bg="#101828", tooltip_fg="#ffffff",
    ),
    "dark": dict(
        accent="#5b8def", accent_hover="#7aa3f3", accent_soft="#1d2a44", on_accent="#ffffff",
        bg="#0f1217", surface="#171b22", border="#262c36", border_strong="#353c48",
        text="#e7eaf0", muted="#9aa3b2", faint="#6b7483", danger="#f0675c", danger_soft="#3a1f1d",
        ok="#3ccf8e", placeholder="#1e232c", hover="#1c2129", foot="#14181e", drop="#141920",
        primary_disabled="#2f4470", scroll="#3a414d", scroll_hover="#4b5362", img_bg="#ffffff",
        tooltip_bg="#e7eaf0", tooltip_fg="#101828",
    ),
}

MODE = "light"
P: dict[str, str] = dict(PALETTES["light"])
C: dict[str, QColor] = {}

# Kurznamen (werden bei set_mode aktualisiert)
ACCENT = ACCENT_SOFT = BG = SURFACE = BORDER = TEXT = MUTED = DANGER = OK = ""
QSS = ""


def _build_qss(p: dict) -> str:
    return f"""
* {{ font-family: "{FONT_FAMILY}"; font-size: 10pt; color: {p['text']}; }}
QMainWindow, #central, QDialog, QMessageBox {{ background: {p['bg']}; }}
QDialog {{ background: {p['surface']}; }}
QToolTip {{ background: {p['tooltip_bg']}; color: {p['tooltip_fg']}; border: 0; padding: 4px 8px; }}

#header {{ background: {p['surface']}; border-bottom: 1px solid {p['border']}; }}
#appTitle {{ font-size: 13pt; font-weight: 600; }}
#appCount {{ color: {p['muted']}; font-size: 9pt; }}
#logo {{ background: {p['accent']}; border-radius: 9px; }}

QPushButton {{
    background: {p['surface']}; border: 1px solid {p['border_strong']}; border-radius: 7px;
    padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: {p['hover']}; }}
QPushButton:focus {{ border-color: {p['accent']}; }}
QPushButton#primary {{ background: {p['accent']}; color: {p['on_accent']}; border: 1px solid {p['accent']}; }}
QPushButton#primary:hover {{ background: {p['accent_hover']}; border-color: {p['accent_hover']}; }}
QPushButton#primary:disabled {{ background: {p['primary_disabled']}; border-color: {p['primary_disabled']}; }}
QPushButton#danger {{ background: {p['danger']}; color: white; border: 1px solid {p['danger']}; }}
QPushButton#dangerGhost {{ background: transparent; border: 0; color: {p['danger']}; }}
QPushButton#dangerGhost:hover {{ background: {p['danger_soft']}; }}
QPushButton#link {{ background: transparent; border: 0; color: {p['accent']}; padding: 2px 0; font-weight: 600; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#linkDanger {{ background: transparent; border: 0; color: {p['danger']}; padding: 2px 0; font-weight: 600; }}
QPushButton#iconBtn {{ background: transparent; border: 0; border-radius: 8px; padding: 6px; }}
QPushButton#iconBtn:hover {{ background: {p['hover']}; }}
QPushButton#segLeft {{ border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 6px 10px; }}
QPushButton#segRight {{ border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: 0; padding: 6px 10px; }}
QPushButton#segLeft:checked, QPushButton#segRight:checked {{ background: {p['accent_soft']}; }}

QLineEdit, QPlainTextEdit, QComboBox {{
    background: {p['surface']}; border: 1px solid {p['border_strong']}; border-radius: 7px;
    padding: 7px 10px; selection-background-color: {p['accent']}; selection-color: white;
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {p['accent']}; }}
QLineEdit[state="bad"] {{ border: 1px solid {p['danger']}; }}
QLineEdit[state="good"] {{ border: 1px solid {p['ok']}; }}
QLineEdit#nummer {{ font-family: {MONO_FAMILY}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox QAbstractItemView {{ background: {p['surface']}; border: 1px solid {p['border']};
    selection-background-color: {p['accent_soft']}; selection-color: {p['text']}; outline: 0; padding: 4px; }}
QCheckBox {{ spacing: 8px; }}

QLabel#fieldLabel {{ font-weight: 600; font-size: 9.5pt; }}
QLabel#optional {{ color: {p['faint']}; font-size: 9pt; }}
QLabel#required {{ color: {p['danger']}; font-weight: 600; }}
QLabel#msg {{ color: {p['muted']}; font-size: 9pt; }}
QLabel#msg[state="bad"] {{ color: {p['danger']}; }}
QLabel#msg[state="good"] {{ color: {p['ok']}; }}
QLabel#dialogTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#emptyTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#emptyText {{ color: {p['muted']}; }}
#dupBox {{ background: {p['danger_soft']}; border: 1px solid {p['danger']}; border-radius: 10px; }}
QLabel#dupTitle {{ color: {p['danger']}; font-weight: 600; font-size: 9pt; background: transparent; }}
QLabel#dupImg {{ background: {p['img_bg']}; border-radius: 7px; }}
QLabel#dupName {{ font-weight: 600; background: transparent; }}
QLabel#dupNr {{ color: {p['muted']}; font-family: {MONO_FAMILY}; font-size: 9pt; background: transparent; }}
QLabel#emptyIcon {{ background: {p['accent_soft']}; border-radius: 15px; }}

QListView {{ background: transparent; border: 0; outline: 0; }}
QListView#list {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 10px; }}
QListWidget {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 4px; outline: 0; }}
QListWidget::item {{ padding: 6px; border-radius: 5px; }}
QListWidget::item:selected {{ background: {p['accent_soft']}; color: {p['text']}; }}
QTextBrowser {{ border: 0; background: {p['bg']}; padding: 10px; }}

#dialogFoot {{ background: {p['foot']}; border-top: 1px solid {p['border']}; }}
#dialogHead {{ border-bottom: 1px solid {p['border']}; }}

#toast {{ background: {p['tooltip_bg']}; color: {p['tooltip_fg']}; border-radius: 9px; padding: 10px 16px; }}
#toast[error="true"] {{ background: {p['danger']}; color: white; }}
#codeBox {{ font-family: Consolas, monospace; font-size: 22pt; font-weight: 600; color: {p['accent']};
    background: {p['accent_soft']}; border-radius: 8px; padding: 8px 14px; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['scroll']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p['scroll_hover']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMessageBox QLabel {{ min-width: 320px; }}
"""


def set_mode(mode: str) -> str:
    """Stellt die Farben um und gibt das passende Stylesheet zurueck."""
    global MODE, QSS, ACCENT, ACCENT_SOFT, BG, SURFACE, BORDER, TEXT, MUTED, DANGER, OK
    MODE = "dark" if mode == "dark" else "light"
    P.clear(); P.update(PALETTES[MODE])
    C.clear(); C.update({k: QColor(v) for k, v in P.items()})
    ACCENT, ACCENT_SOFT, BG, SURFACE = P["accent"], P["accent_soft"], P["bg"], P["surface"]
    BORDER, TEXT, MUTED, DANGER, OK = P["border"], P["text"], P["muted"], P["danger"], P["ok"]
    QSS = _build_qss(P)
    return QSS


def palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.Window, C["bg"]); pal.setColor(QPalette.WindowText, C["text"])
    pal.setColor(QPalette.Base, C["surface"]); pal.setColor(QPalette.AlternateBase, C["hover"])
    pal.setColor(QPalette.Text, C["text"]); pal.setColor(QPalette.Button, C["surface"])
    pal.setColor(QPalette.ButtonText, C["text"]); pal.setColor(QPalette.Highlight, C["accent"])
    pal.setColor(QPalette.HighlightedText, QColor("white")); pal.setColor(QPalette.PlaceholderText, C["faint"])
    pal.setColor(QPalette.ToolTipBase, C["tooltip_bg"]); pal.setColor(QPalette.ToolTipText, C["tooltip_fg"])
    pal.setColor(QPalette.Link, C["accent"])
    return pal


def apply(app, mode: str) -> None:
    app.setStyleSheet(set_mode(mode))
    app.setPalette(palette())


set_mode("light")
