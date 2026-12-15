"""Farben, Schrift und Stylesheet."""
from PySide6.QtGui import QColor

ACCENT = "#2b59c3"
ACCENT_HOVER = "#234aa6"
ACCENT_SOFT = "#eef3fd"
BG = "#f6f7f9"
SURFACE = "#ffffff"
BORDER = "#e4e7ec"
BORDER_STRONG = "#d0d5dd"
TEXT = "#101828"
MUTED = "#667085"
FAINT = "#98a2b3"
DANGER = "#d92d20"
OK = "#079455"

C = {k: QColor(v) for k, v in dict(
    accent=ACCENT, accent_soft=ACCENT_SOFT, bg=BG, surface=SURFACE, border=BORDER,
    border_strong=BORDER_STRONG, text=TEXT, muted=MUTED, faint=FAINT, placeholder="#f2f4f7",
).items()}

FONT_FAMILY = "Segoe UI"
MONO_FAMILY = "Cascadia Mono, Consolas"

QSS = f"""
* {{ font-family: "{FONT_FAMILY}"; font-size: 10pt; color: {TEXT}; }}
QMainWindow, #central {{ background: {BG}; }}
QToolTip {{ background: {TEXT}; color: white; border: 0; padding: 4px 8px; }}

#header {{ background: {SURFACE}; border-bottom: 1px solid {BORDER}; }}
#appTitle {{ font-size: 13pt; font-weight: 600; }}
#appCount {{ color: {MUTED}; font-size: 9pt; }}
#logo {{ background: {ACCENT}; border-radius: 9px; }}

QPushButton {{
    background: {SURFACE}; border: 1px solid {BORDER_STRONG}; border-radius: 7px;
    padding: 7px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: #f9fafb; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton#primary {{ background: {ACCENT}; color: white; border: 1px solid {ACCENT}; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #a4b6e3; border-color: #a4b6e3; }}
QPushButton#danger {{ background: {DANGER}; color: white; border: 1px solid {DANGER}; }}
QPushButton#danger:hover {{ background: #b42318; }}
QPushButton#dangerGhost {{ background: transparent; border: 0; color: {DANGER}; }}
QPushButton#dangerGhost:hover {{ background: #fef3f2; }}
QPushButton#link {{ background: transparent; border: 0; color: {ACCENT}; padding: 2px 0; font-weight: 600; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#linkDanger {{ background: transparent; border: 0; color: {DANGER}; padding: 2px 0; font-weight: 600; }}
QPushButton#seg {{ border-radius: 0; padding: 6px 10px; border: 1px solid {BORDER_STRONG}; }}
QPushButton#seg:checked {{ background: {ACCENT_SOFT}; }}
QPushButton#segLeft {{ border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 6px 10px; }}
QPushButton#segRight {{ border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: 0; padding: 6px 10px; }}
QPushButton#segLeft:checked, QPushButton#segRight:checked {{ background: {ACCENT_SOFT}; }}

QLineEdit, QPlainTextEdit, QComboBox {{
    background: {SURFACE}; border: 1px solid {BORDER_STRONG}; border-radius: 7px;
    padding: 7px 10px; selection-background-color: {ACCENT};
}}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QLineEdit[state="bad"] {{ border: 1px solid {DANGER}; }}
QLineEdit[state="good"] {{ border: 1px solid {OK}; }}
QLineEdit#nummer {{ font-family: {MONO_FAMILY}; }}
QComboBox::drop-down {{ border: 0; width: 24px; }}
QComboBox QAbstractItemView {{ border: 1px solid {BORDER}; selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; outline: 0; padding: 4px; }}

QLabel#fieldLabel {{ font-weight: 600; font-size: 9.5pt; }}
QLabel#optional {{ color: {FAINT}; font-size: 9pt; }}
QLabel#msg {{ color: {MUTED}; font-size: 9pt; }}
QLabel#msg[state="bad"] {{ color: {DANGER}; }}
QLabel#msg[state="good"] {{ color: {OK}; }}
QLabel#dialogTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#emptyTitle {{ font-size: 13pt; font-weight: 600; }}
QLabel#emptyText {{ color: {MUTED}; }}

QListView {{ background: transparent; border: 0; outline: 0; }}
QListView#list {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}

QDialog {{ background: {SURFACE}; }}
#dialogFoot {{ background: #fcfcfd; border-top: 1px solid {BORDER}; }}
#dialogHead {{ border-bottom: 1px solid {BORDER}; }}

#toast {{ background: {TEXT}; color: white; border-radius: 9px; padding: 10px 16px; }}
#toast[error="true"] {{ background: {DANGER}; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #cfd4dc; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #b0b7c3; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMessageBox QLabel {{ min-width: 320px; }}
"""
