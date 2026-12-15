"""Kleine Linien-Icons als SVG, in beliebiger Farbe gerendert."""
from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from . import theme

PATHS = {
    "box": '<path d="M4 8l8-4.5L20 8v8l-8 4.5L4 16z M4 8l8 4.5L20 8 M12 12.5V20.5"/>',
    "image": '<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M20.5 16l-5-5-8.5 8"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "download": '<path d="M12 4v11m0 0l-4-4m4 4l4-4M5 19h14"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4 4"/>',
    "grid": '<rect x="4" y="4" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.5"/>'
            '<rect x="4" y="13.5" width="6.5" height="6.5" rx="1.5"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.5"/>',
    "list": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "chat": '<path d="M5 5.5h14a1.5 1.5 0 0 1 1.5 1.5v8a1.5 1.5 0 0 1-1.5 1.5H10l-4.5 3.5V16.5H5A1.5 1.5 0 0 1 3.5 15V7A1.5 1.5 0 0 1 5 5.5z"/>',
    "wifi": '<path d="M3.5 9.5a12 12 0 0 1 17 0M6.5 12.8a7.5 7.5 0 0 1 11 0M9.5 16a3 3 0 0 1 5 0"/><circle cx="12" cy="19" r=".8"/>',
    "remote": '<rect x="3.5" y="4.5" width="17" height="11" rx="1.5"/><path d="M8.5 19.5h7M12 15.5v4"/>',
    "moon": '<path d="M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4"/>',
    "send": '<path d="M4 12l16-8-6 16-2.5-6.5z M11.5 13.5L20 4"/>',
}


def _svg(name: str, color: QColor, stroke: float = 1.8) -> bytes:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color.name()}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{PATHS[name]}</svg>').encode()


def pixmap(name: str, size: int, color: QColor | None = None, ratio: float = 2.0) -> QPixmap:
    color = color or theme.C["muted"]
    pm = QPixmap(int(size * ratio), int(size * ratio))
    pm.fill(Qt.transparent)
    r = QSvgRenderer(QByteArray(_svg(name, color, 1.6 if size > 24 else 2.0)))
    p = QPainter(pm); r.render(p, QRectF(0, 0, pm.width(), pm.height())); p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: QColor | None = None) -> QIcon:
    if name == "app":
        return app_icon()
    return QIcon(pixmap(name, 18, color or theme.C["text"]))


def app_icon() -> QIcon:
    ic = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(s, s); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(theme.C["accent"]); p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.22, s * 0.22)
        m = s * 0.2
        QSvgRenderer(QByteArray(_svg("box", QColor("white"), 2.0))).render(p, QRectF(m, m, s - 2 * m, s - 2 * m))
        p.end(); ic.addPixmap(pm)
    return ic
