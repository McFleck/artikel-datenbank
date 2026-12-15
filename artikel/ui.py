"""Benutzeroberflaeche der Artikel-Datenbank."""
from __future__ import annotations

import html
import re
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (QAbstractListModel, QEvent, QModelIndex, QPoint, QPropertyAnimation, QRect,
                            QRectF, QSize, QSortFilterProxyModel, Qt, QTimer, Signal)
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetrics, QGuiApplication, QImage, QImageReader,
                           QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QListView,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QStackedWidget,
                               QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTextBrowser, QVBoxLayout, QWidget)

from . import theme
from .db import Artikel, Database, DuplicateError
from .icons import icon, pixmap

ROLE_ART = Qt.UserRole + 1
IMAGE_FILTER = "Bilder (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)"


def format_preis(p: float | None) -> str:
    if p is None:
        return ""
    s = f"{p:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{s} €"


def parse_preis(text: str) -> tuple[bool, float | None]:
    s = text.strip().replace("€", "").replace(" ", "")
    if not s:
        return True, None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"\d+(\.\d{1,2})?", s):
        return False, None
    return True, float(s)


# =====================================================================
# Modell
# =====================================================================

class ArtikelModel(QAbstractListModel):
    def __init__(self, db: Database):
        super().__init__()
        self.db = db
        self.items: list[Artikel] = []
        self.thumbs: dict[str, QPixmap] = {}

    def reload(self):
        try:
            items = self.db.all()
        except Exception:  # noqa: BLE001  (z. B. Gegenstelle offline)
            return False
        self.beginResetModel()
        self.items = items
        self.endResetModel()
        return True

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        a = self.items[index.row()]
        if role == ROLE_ART:
            return a
        if role == Qt.DisplayRole:
            return a.name
        if role == Qt.ToolTipRole:
            return f"{a.nummer}\n{a.name}"
        return None

    def thumb(self, a: Artikel, size: int) -> QPixmap | None:
        if not a.bild:
            return None
        key = f"{a.bild}@{size}"
        pm = self.thumbs.get(key)
        if pm is None:
            reader = QImageReader(str(self.db.image_dir / a.bild))
            reader.setAutoTransform(True)
            src = reader.size()
            if src.isValid():
                reader.setScaledSize(src.scaled(size, size, Qt.KeepAspectRatio))
            img = reader.read()
            pm = QPixmap.fromImage(img) if not img.isNull() else QPixmap()
            self.thumbs[key] = pm
        return pm if not pm.isNull() else None

    def upsert(self, a: Artikel):
        for i, x in enumerate(self.items):
            if x.id == a.id:
                self.items[i] = a
                idx = self.index(i)
                self.dataChanged.emit(idx, idx)
                return
        self.beginInsertRows(QModelIndex(), len(self.items), len(self.items))
        self.items.append(a)
        self.endInsertRows()

    def remove(self, a: Artikel):
        for i, x in enumerate(self.items):
            if x.id == a.id:
                self.beginRemoveRows(QModelIndex(), i, i)
                del self.items[i]
                self.endRemoveRows()
                return

    def find_duplicate(self, nummer: str, exclude_id: int | None) -> Artikel | None:
        key = nummer.strip().casefold()
        for a in self.items:
            if a.id != exclude_id and a.nummer.strip().casefold() == key:
                return a
        return None


class ArtikelFilter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.query = ""
        self.sort_key = "geaendert"
        self.setDynamicSortFilter(True)

    def set_query(self, q: str):
        self.query = q.strip().casefold()
        self.invalidateFilter()

    def set_sort(self, key: str):
        self.sort_key = key
        self.invalidate()
        self.sort(0, Qt.AscendingOrder)

    def filterAcceptsRow(self, row, parent):
        if not self.query:
            return True
        a: Artikel = self.sourceModel().items[row]
        q = self.query
        return q in a.nummer.casefold() or q in a.name.casefold() or q in a.notizen.casefold()

    def lessThan(self, left, right):
        a: Artikel = left.data(ROLE_ART)
        b: Artikel = right.data(ROLE_ART)
        k = self.sort_key
        if k == "nummer":
            return _natural(a.nummer) < _natural(b.nummer)
        if k == "name":
            return a.name.casefold() < b.name.casefold()
        if k == "preis":
            pa = a.preis if a.preis is not None else float("inf")
            pb = b.preis if b.preis is not None else float("inf")
            return pa < pb
        return a.geaendert > b.geaendert  # neueste zuerst


def _natural(s: str):
    return [(0, int(t), "") if t.isdigit() else (1, 0, t) for t in re.split(r"(\d+)", s.casefold())]


# =====================================================================
# Darstellung der Artikel (Kacheln und Liste)
# =====================================================================

class ArtikelDelegate(QStyledItemDelegate):
    CARD_W, CARD_H, GAP = 210, 300, 16
    ROW_H = 68

    def __init__(self, model: ArtikelModel, parent):
        super().__init__(parent)
        self.model = model
        self.mode = "grid"
        self.query = ""
        base = QFont(theme.FONT_FAMILY, 10)
        self.f_title = QFont(base); self.f_title.setWeight(QFont.DemiBold)
        self.f_price = QFont(base)
        self.f_note = QFont(base)
        self.f_mono = QFont("Cascadia Mono"); self.f_mono.setFamilies(["Cascadia Mono", "Consolas", "monospace"])
        self.f_mono.setPointSizeF(9)
        self.refresh_theme()

    def refresh_theme(self):
        self.box = pixmap("box", 40, theme.C["border_strong"])
        self.box_small = pixmap("box", 22, theme.C["border_strong"])

    def sizeHint(self, option, index):
        if self.mode == "grid":
            return QSize(self.CARD_W + self.GAP, self.CARD_H + self.GAP)
        return QSize(option.rect.width(), self.ROW_H)

    def paint(self, p: QPainter, option: QStyleOptionViewItem, index):
        a: Artikel = index.data(ROLE_ART)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        hover = bool(option.state & QStyle.State_MouseOver)
        selected = bool(option.state & QStyle.State_Selected)
        if self.mode == "grid":
            self._paint_card(p, option.rect, a, hover, selected)
        else:
            self._paint_row(p, option.rect, a, hover, selected, index.row() == 0)
        p.restore()

    def _paint_card(self, p, rect: QRect, a: Artikel, hover, selected):
        r = QRectF(rect.x() + self.GAP / 2, rect.y() + self.GAP / 2, self.CARD_W, self.CARD_H)
        path = QPainterPath(); path.addRoundedRect(r, 10, 10)
        p.fillPath(path, theme.C["surface"])
        border = theme.C["accent"] if selected else (theme.C["border_strong"] if hover else theme.C["border"])
        p.setPen(QPen(border, 1.5 if selected else 1)); p.drawPath(path)

        img_rect = QRectF(r.x() + 1, r.y() + 1, r.width() - 2, r.width() - 2)
        p.save()
        clip = QPainterPath(); clip.addRoundedRect(img_rect, 9, 9)
        p.setClipPath(clip)
        pm = self.model.thumb(a, 2 * self.CARD_W)
        if pm:
            p.fillRect(img_rect, theme.C["img_bg"])
            target = _fit(pm.size(), img_rect.adjusted(10, 10, -10, -10))
            p.drawPixmap(target, pm, QRectF(pm.rect()))
        else:
            p.fillRect(img_rect, theme.C["placeholder"])
            p.drawPixmap(int(img_rect.center().x() - 20), int(img_rect.center().y() - 20), self.box)
        p.restore()
        p.setPen(QPen(theme.C["border"], 1))
        p.drawLine(img_rect.bottomLeft(), img_rect.bottomRight())

        x, y, w = r.x() + 14, img_rect.bottom() + 12, r.width() - 28
        y = self._pill(p, x, y, w, a.nummer)
        p.setFont(self.f_title); p.setPen(theme.C["text"])
        fm = QFontMetrics(self.f_title)
        title = fm.elidedText(a.name, Qt.ElideRight, int(w))
        p.drawText(QRectF(x, y + 6, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter, title)
        if a.preis is not None:
            p.setFont(self.f_price); p.setPen(theme.C["muted"])
            p.drawText(QRectF(x, y + 6 + fm.height() + 2, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       format_preis(a.preis))

    def _pill(self, p, x, y, max_w, text) -> float:
        fm = QFontMetrics(self.f_mono)
        t = fm.elidedText(text, Qt.ElideRight, int(max_w - 14))
        w = fm.horizontalAdvance(t) + 14
        h = fm.height() + 4
        pill = QPainterPath(); pill.addRoundedRect(QRectF(x, y, w, h), 5, 5)
        p.fillPath(pill, theme.C["accent_soft"])
        p.setFont(self.f_mono); p.setPen(theme.C["accent"])
        p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, t)
        return y + h

    def _paint_row(self, p, rect: QRect, a: Artikel, hover, selected, first):
        if selected:
            p.fillRect(rect, theme.C["accent_soft"])
        elif hover:
            p.fillRect(rect, theme.C["hover"])
        if not first:
            p.setPen(QPen(theme.C["border"], 1))
            p.drawLine(rect.left() + 12, rect.top(), rect.right() - 12, rect.top())

        th = QRectF(rect.x() + 14, rect.y() + 8, 52, 52)
        path = QPainterPath(); path.addRoundedRect(th, 7, 7)
        pm = self.model.thumb(a, 104)
        p.save(); p.setClipPath(path)
        if pm:
            p.fillRect(th, theme.C["img_bg"])
            p.drawPixmap(_fit(pm.size(), th.adjusted(3, 3, -3, -3)), pm, QRectF(pm.rect()))
        else:
            p.fillRect(th, theme.C["placeholder"])
            p.drawPixmap(int(th.center().x() - 11), int(th.center().y() - 11), self.box_small)
        p.restore()
        p.setPen(QPen(theme.C["border"], 1)); p.drawPath(path)

        x = th.right() + 16
        right = rect.right() - 16
        cy = rect.y(); h = rect.height()
        fm_mono = QFontMetrics(self.f_mono)
        p.setFont(self.f_mono); p.setPen(theme.C["accent"])
        p.drawText(QRectF(x, cy, 180, h), Qt.AlignLeft | Qt.AlignVCenter, fm_mono.elidedText(a.nummer, Qt.ElideRight, 172))
        x += 190
        price_w = 110
        avail = right - price_w - x
        name_w = avail * 0.5
        fm = QFontMetrics(self.f_title)
        p.setFont(self.f_title); p.setPen(theme.C["text"])
        p.drawText(QRectF(x, cy, name_w - 12, h), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(a.name, Qt.ElideRight, int(name_w - 12)))
        if a.notizen:
            fmn = QFontMetrics(self.f_note)
            p.setFont(self.f_note); p.setPen(theme.C["muted"])
            note = a.notizen.replace("\n", "  ")
            p.drawText(QRectF(x + name_w, cy, avail - name_w - 8, h), Qt.AlignLeft | Qt.AlignVCenter,
                       fmn.elidedText(note, Qt.ElideRight, int(avail - name_w - 8)))
        p.setFont(self.f_price); p.setPen(theme.C["muted"])
        p.drawText(QRectF(right - price_w, cy, price_w, h), Qt.AlignRight | Qt.AlignVCenter,
                   format_preis(a.preis) or "–")


def _fit(size: QSize, box: QRectF) -> QRectF:
    if size.isEmpty():
        return box
    s = min(box.width() / size.width(), box.height() / size.height())
    w, h = size.width() * s, size.height() * s
    return QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h)


# =====================================================================
# Bildfeld (Drag & Drop, Klick, Einfuegen)
# =====================================================================

class ImageDrop(QFrame):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedSize(260, 260)
        self.image: QImage | None = None
        self.hover = False
        self.setToolTip("Bild hierher ziehen, klicken oder mit Strg+V einfügen")

    def set_image(self, img: QImage | None):
        self.image = img if img is not None and not img.isNull() else None
        self.update()

    def choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Bild wählen", str(Path.home() / "Pictures"), IMAGE_FILTER)
        if path:
            self.load_file(path)

    def load_file(self, path: str) -> bool:
        reader = QImageReader(path); reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            QMessageBox.warning(self, "Bild", "Diese Datei konnte nicht als Bild gelesen werden.")
            return False
        self.set_image(img); self.changed.emit()
        return True

    def paste(self) -> bool:
        md = QGuiApplication.clipboard().mimeData()
        if md.hasImage():
            img = QImage(md.imageData())
            if not img.isNull():
                self.set_image(img); self.changed.emit(); return True
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile() and self.load_file(u.toLocalFile()):
                    return True
        return False

    # Ereignisse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.choose()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.choose()
        else:
            super().keyPressEvent(e)

    def enterEvent(self, e): self.hover = True; self.update()
    def leaveEvent(self, e): self.hover = False; self.update()

    def dragEnterEvent(self, e):
        md = e.mimeData()
        if md.hasImage() or md.hasUrls():
            e.acceptProposedAction(); self.hover = True; self.update()

    def dragLeaveEvent(self, e): self.hover = False; self.update()

    def dropEvent(self, e):
        self.hover = False
        md = e.mimeData()
        if md.hasUrls():
            for u in md.urls():
                if u.isLocalFile() and self.load_file(u.toLocalFile()):
                    break
        elif md.hasImage():
            self.set_image(QImage(md.imageData())); self.changed.emit()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath(); path.addRoundedRect(r, 12, 12)
        active = self.hover or self.hasFocus()
        if self.image is not None:
            p.fillPath(path, theme.C["img_bg"])
            p.save(); p.setClipPath(path)
            p.drawImage(_fit(self.image.size(), r.adjusted(8, 8, -8, -8)), self.image)
            p.restore()
            p.setPen(QPen(theme.C["accent"] if active else theme.C["border"], 1.5)); p.drawPath(path)
            return
        p.fillPath(path, theme.C["accent_soft"] if active else theme.C["drop"])
        pen = QPen(theme.C["accent"] if active else theme.C["border_strong"], 1.5, Qt.DashLine)
        p.setPen(pen); p.drawPath(path)
        p.drawPixmap(int(r.center().x() - 17), int(r.center().y() - 50), pixmap("image", 34, theme.C["faint"]))
        f = QFont(theme.FONT_FAMILY, 10); f.setWeight(QFont.DemiBold); p.setFont(f); p.setPen(theme.C["text"])
        p.drawText(QRectF(r.x(), r.center().y() - 6, r.width(), 22), Qt.AlignCenter, "Bild hierher ziehen")
        p.setFont(QFont(theme.FONT_FAMILY, 9)); p.setPen(theme.C["faint"])
        p.drawText(QRectF(r.x() + 10, r.center().y() + 18, r.width() - 20, 40), Qt.AlignHCenter | Qt.AlignTop,
                   "oder klicken zum Auswählen\n(auch Einfügen mit Strg+V)")


# =====================================================================
# Dialog: Artikel anlegen / bearbeiten
# =====================================================================

class ArtikelDialog(QDialog):
    def __init__(self, parent, db: Database, model: ArtikelModel, artikel: Artikel | None):
        super().__init__(parent)
        self.db, self.model, self.artikel = db, model, artikel
        self.result_artikel: Artikel | None = None
        self.deleted = False
        self.image_changed = False
        self.setWindowTitle("Artikel bearbeiten" if artikel else "Neuer Artikel")
        self.setModal(True)
        self.setMinimumWidth(780)

        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        head = QWidget(); head.setObjectName("dialogHead")
        hl = QHBoxLayout(head); hl.setContentsMargins(24, 18, 24, 16)
        t = QLabel(self.windowTitle()); t.setObjectName("dialogTitle"); hl.addWidget(t); hl.addStretch()
        root.addWidget(head)

        body = QHBoxLayout(); body.setContentsMargins(24, 22, 24, 22); body.setSpacing(24)
        left = QVBoxLayout(); left.setSpacing(10)
        self.drop = ImageDrop(); left.addWidget(self.drop)
        links = QHBoxLayout()
        self.btn_pick = QPushButton("Bild wählen"); self.btn_pick.setObjectName("link")
        self.btn_pick.setCursor(Qt.PointingHandCursor)
        self.btn_rm = QPushButton("Bild entfernen"); self.btn_rm.setObjectName("linkDanger")
        self.btn_rm.setCursor(Qt.PointingHandCursor)
        links.addWidget(self.btn_pick); links.addStretch(); links.addWidget(self.btn_rm)
        left.addLayout(links)
        # Hinweis, welchem Artikel die eingegebene Nummer schon gehoert
        self.dup_box = QFrame(); self.dup_box.setObjectName("dupBox"); self.dup_box.setFixedWidth(260)
        dl = QVBoxLayout(self.dup_box); dl.setContentsMargins(12, 10, 12, 12); dl.setSpacing(6)
        dt = QLabel("Nummer gehört bereits zu:"); dt.setObjectName("dupTitle"); dl.addWidget(dt)
        self.dup_img = QLabel(); self.dup_img.setAlignment(Qt.AlignCenter); self.dup_img.setFixedHeight(140)
        self.dup_img.setObjectName("dupImg"); dl.addWidget(self.dup_img)
        self.dup_name = QLabel(); self.dup_name.setObjectName("dupName"); self.dup_name.setWordWrap(True)
        dl.addWidget(self.dup_name)
        self.dup_nr = QLabel(); self.dup_nr.setObjectName("dupNr"); dl.addWidget(self.dup_nr)
        self.dup_box.hide()
        left.addSpacing(6); left.addWidget(self.dup_box); left.addStretch()
        body.addLayout(left)

        fields = QVBoxLayout(); fields.setSpacing(4)
        self.f_nummer = QLineEdit(); self.f_nummer.setObjectName("nummer"); self.f_nummer.setMaxLength(100)
        self.f_nummer.setPlaceholderText("z. B. TS-1042 oder Tasse_blau")
        self.m_nummer = self._field(fields, "Artikelnummer", True, self.f_nummer)
        self.f_name = QLineEdit(); self.f_name.setMaxLength(300); self.f_name.setPlaceholderText("z. B. Keramiktasse Blau 300 ml")
        self.m_name = self._field(fields, "Name", True, self.f_name)
        self.f_preis = QLineEdit(); self.f_preis.setPlaceholderText("0,00 €"); self.f_preis.setMaximumWidth(200)
        self.m_preis = self._field(fields, "Preis", False, self.f_preis)
        self.f_notizen = QPlainTextEdit(); self.f_notizen.setPlaceholderText("Interne Notizen, Lieferant, Maße …")
        self.f_notizen.setMinimumHeight(100)
        self._field(fields, "Notizen", False, self.f_notizen, msg=False)
        body.addLayout(fields, 1)
        root.addLayout(body, 1)

        foot = QWidget(); foot.setObjectName("dialogFoot")
        fl = QHBoxLayout(foot); fl.setContentsMargins(20, 14, 20, 14); fl.setSpacing(8)
        self.btn_delete = QPushButton("Löschen"); self.btn_delete.setObjectName("dangerGhost")
        self.btn_cancel = QPushButton("Abbrechen")
        self.btn_save = QPushButton("Speichern"); self.btn_save.setObjectName("primary"); self.btn_save.setDefault(True)
        fl.addWidget(self.btn_delete); fl.addStretch(); fl.addWidget(self.btn_cancel); fl.addWidget(self.btn_save)
        root.addWidget(foot)

        if artikel:
            self.f_nummer.setText(artikel.nummer); self.f_name.setText(artikel.name)
            self.f_preis.setText(format_preis(artikel.preis).replace(" €", ""))
            self.f_notizen.setPlainText(artikel.notizen)
            ip = db.image_path(artikel)
            if ip and ip.exists():
                self.drop.set_image(QImage(str(ip)))
        else:
            self.btn_delete.hide()
        self._sync_image_buttons()

        self.btn_pick.clicked.connect(self.drop.choose)
        self.btn_rm.clicked.connect(self._remove_image)
        self.drop.changed.connect(self._image_changed)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save.clicked.connect(self._save)
        self.btn_delete.clicked.connect(self._delete)
        self.f_nummer.textChanged.connect(self._check_nummer)
        self.f_name.textChanged.connect(lambda: self._set_msg(self.m_name, self.f_name, "", ""))
        self.f_preis.textChanged.connect(self._check_preis)
        QShortcut(QKeySequence.Save, self, activated=self._save)
        QShortcut(QKeySequence.Paste, self.drop, activated=self.drop.paste, context=Qt.WidgetShortcut)
        self._dirty = False
        for w in (self.f_nummer, self.f_name, self.f_preis):
            w.textEdited.connect(self._mark_dirty)
        self.f_notizen.textChanged.connect(self._mark_dirty)
        if artikel:
            self._check_nummer()
        self.f_nummer.setFocus()

    def _mark_dirty(self, *_):
        self._dirty = True

    def _field(self, layout, label, required, widget, msg=True):
        row = QHBoxLayout(); row.setSpacing(6)
        lbl = QLabel(label); lbl.setObjectName("fieldLabel"); row.addWidget(lbl)
        extra = QLabel("*" if required else "optional"); extra.setObjectName("optional")
        if required:
            extra.setObjectName("required")
        row.addWidget(extra); row.addStretch()
        layout.addLayout(row); layout.addSpacing(2); layout.addWidget(widget)
        if not msg:
            return None
        m = QLabel(""); m.setObjectName("msg"); m.setMinimumHeight(20)
        layout.addWidget(m); layout.addSpacing(4)
        return m

    def _set_msg(self, label: QLabel, field: QLineEdit, state: str, text: str):
        label.setText(text)
        for w in (label, field):
            w.setProperty("state", state)
            w.style().unpolish(w); w.style().polish(w)

    def _check_nummer(self) -> bool:
        nr = self.f_nummer.text()
        ok = True
        if not nr.strip():
            self._set_msg(self.m_nummer, self.f_nummer, "", "")
            ok = False
        else:
            dup = self.model.find_duplicate(nr, self.artikel.id if self.artikel else None)
            if dup:
                self._set_msg(self.m_nummer, self.f_nummer, "bad", f"Bereits vergeben an „{dup.name}“.")
                ok = False
            else:
                self._set_msg(self.m_nummer, self.f_nummer, "good", "Nummer ist frei.")
        self._show_duplicate(dup if nr.strip() else None)
        self.btn_save.setEnabled(ok or not nr.strip())
        return ok

    def _show_duplicate(self, dup: Artikel | None):
        if dup is None:
            self.dup_box.hide(); return
        pm = self.model.thumb(dup, 480)
        if pm:
            scaled = pm.scaled(QSize(236, 140) * pm.devicePixelRatio(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.dup_img.setPixmap(scaled)
        else:
            self.dup_img.setPixmap(pixmap("box", 40, theme.C["border_strong"]))
        self.dup_name.setText(dup.name)
        self.dup_nr.setText(dup.nummer + (f"  ·  {format_preis(dup.preis)}" if dup.preis is not None else ""))
        self.dup_box.show()

    def _check_preis(self) -> bool:
        ok, _ = parse_preis(self.f_preis.text())
        self._set_msg(self.m_preis, self.f_preis, "" if ok else "bad", "" if ok else "Bitte als Zahl eingeben, z. B. 19,99")
        return ok

    def _image_changed(self):
        self.image_changed = True; self._dirty = True
        self._sync_image_buttons()

    def _remove_image(self):
        self.drop.set_image(None); self._image_changed()

    def _sync_image_buttons(self):
        has = self.drop.image is not None
        self.btn_rm.setVisible(has)
        self.btn_pick.setText("Bild ersetzen" if has else "Bild wählen")

    def _save(self):
        if not self.btn_save.isEnabled():
            return
        ok = True
        if not self.f_nummer.text().strip():
            self._set_msg(self.m_nummer, self.f_nummer, "bad", "Bitte eine Artikelnummer eingeben."); ok = False
        elif not self._check_nummer():
            ok = False
        if not self.f_name.text().strip():
            self._set_msg(self.m_name, self.f_name, "bad", "Bitte einen Namen eingeben."); ok = False
        if not self._check_preis():
            ok = False
        if not ok:
            for f in (self.f_nummer, self.f_name, self.f_preis):
                if f.property("state") == "bad" or not f.text().strip() and f is not self.f_preis:
                    f.setFocus(); break
            return
        _, preis = parse_preis(self.f_preis.text())
        notizen = self.f_notizen.toPlainText()
        try:
            if self.artikel:
                img = None
                if self.image_changed:
                    img = self.drop.image if self.drop.image is not None else False
                self.result_artikel = self.db.update(self.artikel, self.f_nummer.text(), self.f_name.text(), preis, notizen, img)
            else:
                self.result_artikel = self.db.create(self.f_nummer.text(), self.f_name.text(), preis, notizen, self.drop.image)
        except DuplicateError as e:
            self._set_msg(self.m_nummer, self.f_nummer, "bad", str(e)); self.f_nummer.setFocus(); return
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Fehler", f"Speichern fehlgeschlagen:\n{e}"); return
        self._dirty = False
        self.accept()

    def _delete(self):
        a = self.artikel
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Artikel löschen")
        box.setText(f"„{a.name}“ ({a.nummer}) wirklich löschen?")
        box.setInformativeText("Der Artikel und sein Bild werden entfernt. Das lässt sich nicht rückgängig machen.")
        yes = box.addButton("Endgültig löschen", QMessageBox.DestructiveRole); yes.setObjectName("danger")
        box.addButton("Abbrechen", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is yes:
            try:
                self.db.delete(a)
            except Exception as e:  # noqa: BLE001
                QMessageBox.critical(self, "Fehler", f"Löschen fehlgeschlagen:\n{e}"); return
            self.deleted = True
            self._dirty = False
            self.accept()

    def reject(self):
        if self._dirty:
            r = QMessageBox.question(self, "Änderungen verwerfen?",
                                     "Du hast ungespeicherte Änderungen. Wirklich schließen?",
                                     QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel)
            if r != QMessageBox.Discard:
                return
        super().reject()


# =====================================================================
# Kurze Meldung unten im Fenster
# =====================================================================

class Toast(QLabel):
    def __init__(self, parent: QWidget, text: str, error=False):
        super().__init__(text, parent)
        self.setObjectName("toast"); self.setProperty("error", "true" if error else "false")
        self.adjustSize()
        self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 28)
        eff = QGraphicsOpacityEffect(self); self.setGraphicsEffect(eff)
        self.anim = QPropertyAnimation(eff, b"opacity", self); self.anim.setDuration(180)
        self.anim.setStartValue(0.0); self.anim.setEndValue(1.0); self.anim.start()
        self.show(); self.raise_()
        QTimer.singleShot(4500 if error else 2400, self._fade)

    def _fade(self):
        self.anim.setDirection(QPropertyAnimation.Backward)
        self.anim.finished.connect(self.deleteLater); self.anim.start()


# =====================================================================
# Hauptfenster
# =====================================================================

class MainWindow(QMainWindow):
    def __init__(self, db: Database, version: str, settings, netz=None, title="Artikel-Datenbank", subtitle="",
                 extra_buttons=()):
        super().__init__()
        self.db, self.settings, self.netz = db, settings, netz
        self.subtitle = subtitle
        self.msg_dialog: MessagesDialog | None = None
        self.unread = 0
        self.last_msg_id = 0
        self.setWindowTitle(title)
        self.setWindowIcon(icon("app"))
        self.resize(1280, 820); self.setMinimumSize(760, 520)

        self.model = ArtikelModel(db)
        self.proxy = ArtikelFilter(); self.proxy.setSourceModel(self.model)

        central = QWidget(); central.setObjectName("central"); self.setCentralWidget(central)
        root = QVBoxLayout(central); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        # Kopfzeile
        header = QWidget(); header.setObjectName("header")
        hl = QHBoxLayout(header); hl.setContentsMargins(28, 14, 28, 14); hl.setSpacing(12)
        logo = QLabel(); logo.setObjectName("logo"); logo.setFixedSize(38, 38); logo.setAlignment(Qt.AlignCenter)
        logo.setPixmap(pixmap("box", 22, QColor("white")))
        hl.addWidget(logo)
        tbox = QVBoxLayout(); tbox.setSpacing(0)
        title = QLabel(title); title.setObjectName("appTitle")
        self.count = QLabel(""); self.count.setObjectName("appCount")
        tbox.addWidget(title); tbox.addWidget(self.count)
        hl.addLayout(tbox); hl.addStretch()
        if version:
            ver = QLabel(f"v{version}"); ver.setObjectName("appCount"); hl.addWidget(ver); hl.addSpacing(8)
        self.btn_msgs = QPushButton(icon("chat"), " Nachrichten"); self.btn_msgs.setToolTip("Nachrichten mit dem Dev-Client")
        self.btn_msgs.setCursor(Qt.PointingHandCursor); self.btn_msgs.setIconSize(QSize(16, 16)); hl.addWidget(self.btn_msgs)
        if netz is not None:
            self.btn_netz = QPushButton(icon("wifi"), " Netzwerk"); self.btn_netz.setToolTip("Zugriff im Heimnetz und Kopplungscode")
            self.btn_netz.setCursor(Qt.PointingHandCursor); self.btn_netz.setIconSize(QSize(16, 16)); hl.addWidget(self.btn_netz)
            self.btn_netz.clicked.connect(self.open_netz)
        extra_btns = []
        for ic, text, tip, cb in extra_buttons:
            b = QPushButton(icon(ic), f" {text}"); b.setToolTip(tip); b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(16, 16)); b.clicked.connect(cb); hl.addWidget(b); extra_btns.append((b, ic))
        self.btn_export = QPushButton(icon("download"), " Export"); self.btn_export.setToolTip("Alle Artikel als CSV für Excel speichern")
        self.btn_new = QPushButton(icon("plus", QColor("white")), " Neuer Artikel"); self.btn_new.setObjectName("primary")
        self.btn_new.setToolTip("Neuer Artikel (Strg+N)")
        for b in (self.btn_export, self.btn_new):
            b.setCursor(Qt.PointingHandCursor); b.setIconSize(QSize(16, 16)); hl.addWidget(b)
        self.btn_theme = QPushButton(); self.btn_theme.setObjectName("iconBtn"); self.btn_theme.setFixedSize(36, 36)
        self.btn_theme.setCursor(Qt.PointingHandCursor); self.btn_theme.setIconSize(QSize(18, 18))
        self.btn_theme.clicked.connect(self.toggle_theme)
        hl.addSpacing(2); hl.addWidget(self.btn_theme)
        self._themed: list = [(self.btn_export, "download")] + extra_btns
        if netz is not None:
            self._themed.append((self.btn_netz, "wifi"))
        root.addWidget(header)

        # Werkzeugleiste
        tools = QHBoxLayout(); tools.setContentsMargins(28, 20, 28, 6); tools.setSpacing(10)
        self.search = QLineEdit(); self.search.setPlaceholderText("Nach Nummer, Name oder Notiz suchen …   (Strg+F)")
        self.search.addAction(icon("search", theme.C["faint"]), QLineEdit.LeadingPosition)
        self.search.setClearButtonEnabled(True); self.search.setMinimumHeight(38)
        self.sort = QComboBox(); self.sort.setMinimumHeight(38); self.sort.setMinimumWidth(180)
        for label, key in (("Zuletzt geändert", "geaendert"), ("Artikelnummer", "nummer"), ("Name", "name"), ("Preis", "preis")):
            self.sort.addItem(label, key)
        self.btn_grid = QPushButton(icon("grid"), ""); self.btn_grid.setObjectName("segLeft")
        self.btn_list = QPushButton(icon("list"), ""); self.btn_list.setObjectName("segRight")
        self.btn_grid.setToolTip("Kacheln"); self.btn_list.setToolTip("Liste")
        seg = QHBoxLayout(); seg.setSpacing(0)
        for b in (self.btn_grid, self.btn_list):
            b.setCheckable(True); b.setMinimumHeight(38); b.setCursor(Qt.PointingHandCursor); seg.addWidget(b)
        tools.addWidget(self.search, 1); tools.addWidget(self.sort); tools.addLayout(seg)
        root.addLayout(tools)

        # Inhalt
        self.stack = QStackedWidget()
        self.view = QListView(); self.view.setModel(self.proxy)
        self.view.setMouseTracking(True); self.view.setUniformItemSizes(True)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.view.verticalScrollBar().setSingleStep(24)
        self.view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.delegate = ArtikelDelegate(self.model, self.view); self.view.setItemDelegate(self.delegate)
        wrap = QWidget(); wl = QVBoxLayout(wrap); wl.setContentsMargins(20, 6, 20, 20); wl.addWidget(self.view)
        self.stack.addWidget(wrap)
        self.empty = self._build_empty(); self.stack.addWidget(self.empty)
        root.addWidget(self.stack, 1)

        # Ereignisse
        self.btn_new.clicked.connect(lambda: self.open_editor(None))
        self.btn_export.clicked.connect(self.export)
        self.btn_msgs.clicked.connect(self.open_messages)
        self.search.textChanged.connect(self._on_search)
        self.sort.currentIndexChanged.connect(lambda: self._set_sort(self.sort.currentData()))
        self.btn_grid.clicked.connect(lambda: self.set_mode("grid"))
        self.btn_list.clicked.connect(lambda: self.set_mode("list"))
        self.view.activated.connect(self._open_index)
        self.view.clicked.connect(self._open_index)
        QShortcut(QKeySequence.New, self, activated=lambda: self.open_editor(None))
        QShortcut(QKeySequence.Find, self, activated=lambda: (self.search.setFocus(), self.search.selectAll()))
        QShortcut(QKeySequence(Qt.Key_Delete), self.view, activated=self._delete_selected, context=Qt.WidgetShortcut)
        self.view.installEventFilter(self)

        self.apply_theme()
        self.model.reload()
        sort_key = settings.value("sort", "geaendert")
        i = self.sort.findData(sort_key); self.sort.setCurrentIndex(max(0, i))
        self._set_sort(self.sort.currentData())
        self.set_mode(settings.value("view", "grid"))
        self._refresh()
        self.model.rowsInserted.connect(self._refresh); self.model.rowsRemoved.connect(self._refresh)
        self.model.modelReset.connect(self._refresh)

        # Aenderungen von aussen (Netzwerk) und neue Nachrichten regelmaessig abholen
        self.offline = False
        self.seen_key = f"nachrichten_gesehen/{getattr(self.db, 'host', 'lokal')}"
        self.last_stand = self._safe(self.db.stand)
        self.msgs_loaded = False
        self._load_messages()
        self.poll = QTimer(self); self.poll.setInterval(2500); self.poll.timeout.connect(self._poll); self.poll.start()

    # ---------- Aufbau ----------

    def _build_empty(self):
        w = QWidget(); l = QVBoxLayout(w); l.setAlignment(Qt.AlignCenter); l.setSpacing(8)
        ic = QLabel(); ic.setObjectName("emptyIcon"); ic.setFixedSize(60, 60); ic.setAlignment(Qt.AlignCenter)
        self.empty_icon = ic
        self.empty_title = QLabel(); self.empty_title.setObjectName("emptyTitle"); self.empty_title.setAlignment(Qt.AlignCenter)
        self.empty_text = QLabel(); self.empty_text.setObjectName("emptyText"); self.empty_text.setAlignment(Qt.AlignCenter)
        self.empty_text.setWordWrap(True); self.empty_text.setFixedWidth(460)
        self.empty_btn = QPushButton(icon("plus", QColor("white")), " Ersten Artikel anlegen"); self.empty_btn.setObjectName("primary")
        self.empty_btn.setCursor(Qt.PointingHandCursor); self.empty_btn.clicked.connect(lambda: self.open_editor(None))
        l.addWidget(ic, 0, Qt.AlignHCenter); l.addSpacing(6)
        l.addWidget(self.empty_title); l.addWidget(self.empty_text, 0, Qt.AlignHCenter); l.addSpacing(10)
        l.addWidget(self.empty_btn, 0, Qt.AlignHCenter)
        return w

    # ---------- Verhalten ----------

    def set_mode(self, mode: str):
        mode = "list" if mode == "list" else "grid"
        self.delegate.mode = mode
        self.btn_grid.setChecked(mode == "grid"); self.btn_list.setChecked(mode == "list")
        if mode == "grid":
            self.view.setObjectName("grid")
            self.view.setViewMode(QListView.IconMode); self.view.setFlow(QListView.LeftToRight)
            self.view.setWrapping(True); self.view.setResizeMode(QListView.Adjust)
            self.view.setMovement(QListView.Static); self.view.setSpacing(0)
        else:
            self.view.setObjectName("list")
            self.view.setViewMode(QListView.ListMode); self.view.setFlow(QListView.TopToBottom)
            self.view.setWrapping(False); self.view.setResizeMode(QListView.Adjust)
        self.view.style().unpolish(self.view); self.view.style().polish(self.view)
        self.view.doItemsLayout()
        self.settings.setValue("view", mode)

    def _set_sort(self, key):
        self.proxy.set_sort(key); self.settings.setValue("sort", key)

    def _on_search(self, text):
        self.proxy.set_query(text); self._refresh()

    def _safe(self, fn, *a):
        try:
            return fn(*a)
        except Exception:  # noqa: BLE001
            return None

    def _load_messages(self):
        """Alle Nachrichten laden; was seit dem letzten Lesen eingegangen ist, zaehlt als ungelesen."""
        try:
            msgs = self.db.messages(0)
        except Exception:  # noqa: BLE001
            return
        self.msgs_loaded = True
        self.last_msg_id = msgs[-1]["id"] if msgs else 0
        seen = int(self.settings.value(self.seen_key, 0) or 0)
        missed = [m for m in msgs if m["id"] > seen and m["absender"] != self.db.me]
        self.unread = len(missed)
        self._update_msg_button()
        if missed:
            QTimer.singleShot(600, lambda: self.toast(
                f"{len(missed)} neue Nachricht(en), während du weg warst" if len(missed) > 1
                else f"Neue Nachricht: {missed[0]['text'][:80]}"))

    def _mark_seen(self):
        self.settings.setValue(self.seen_key, self.last_msg_id)

    def _poll(self):
        try:
            stand = self.db.stand()
            if not self.msgs_loaded:
                self._load_messages()
            flush = getattr(self.db, "flush_outbox", None)
            if flush and flush() and self.msg_dialog is not None:
                self.msg_dialog.drop_pending()
            new = self.db.messages(self.last_msg_id)
        except Exception:  # noqa: BLE001
            if not self.offline:
                self.offline = True; self._refresh()
            return
        if self.offline:
            self.offline = False; self._refresh()
        if stand != self.last_stand:
            self.last_stand = stand
            if not QApplication.activeModalWidget():
                self.model.reload()
            else:
                self.last_stand = None  # nach dem Dialog erneut pruefen
        for m in new:
            self.last_msg_id = m["id"]
            if self.msg_dialog is not None:
                self.msg_dialog.add(m)
                if self.msg_dialog.isVisible():
                    self._mark_seen()
            if m["absender"] != self.db.me:
                if self.msg_dialog is None or not self.msg_dialog.isVisible():
                    self.unread += 1
                    self.toast(f"Neue Nachricht: {m['text'][:80]}")
                QApplication.alert(self)
        self._update_msg_button()

    def _update_msg_button(self):
        self.btn_msgs.setText(f" Nachrichten ({self.unread})" if self.unread else " Nachrichten")
        self.btn_msgs.setObjectName("primary" if self.unread else "")
        self.btn_msgs.setIcon(icon("chat", QColor("white") if self.unread else None))
        self.btn_msgs.style().unpolish(self.btn_msgs); self.btn_msgs.style().polish(self.btn_msgs)

    def open_messages(self):
        if self.msg_dialog is None:
            self.msg_dialog = MessagesDialog(self, self.db)
            try:
                for m in self.db.messages(0):
                    self.msg_dialog.add(m)
            except Exception:  # noqa: BLE001
                self.toast("Gegenstelle gerade nicht erreichbar. Nachrichten werden später zugestellt.", error=True)
            for m in getattr(self.db, "pending_messages", lambda: [])():
                self.msg_dialog.add(m)
        self.unread = 0; self._update_msg_button(); self._mark_seen()
        self.msg_dialog.show(); self.msg_dialog.raise_(); self.msg_dialog.activateWindow()
        self.msg_dialog.input.setFocus()

    def toggle_theme(self):
        mode = "light" if theme.MODE == "dark" else "dark"
        theme.apply(QApplication.instance(), mode)
        self.settings.setValue("theme", mode)
        self.apply_theme()
        self._update_msg_button()
        if self.msg_dialog is not None:
            self.msg_dialog.rerender()

    def apply_theme(self):
        dark = theme.MODE == "dark"
        self.btn_theme.setIcon(icon("sun" if dark else "moon"))
        self.btn_theme.setToolTip("Hell-Modus" if dark else "Dunkel-Modus")
        for b, name in self._themed:
            b.setIcon(icon(name))
        self.btn_grid.setIcon(icon("grid")); self.btn_list.setIcon(icon("list"))
        for a in self.search.actions():
            a.setIcon(icon("search", theme.C["faint"]))
        self.empty_icon.setPixmap(pixmap("box", 30, theme.C["accent"]))
        self.delegate.refresh_theme()
        self.view.viewport().update()

    def open_netz(self):
        NetzDialog(self, self.netz).exec()

    def _refresh(self, *_):
        total = len(self.model.items)
        shown = self.proxy.rowCount()
        if total == 0:
            self.count.setText("Keine Artikel")
        elif self.proxy.query:
            self.count.setText(f"{shown} von {total} Artikeln")
        else:
            self.count.setText("1 Artikel" if total == 1 else f"{total} Artikel")
        if self.subtitle:
            self.count.setText(f"{self.subtitle} · {self.count.text()}")
        if getattr(self, "offline", False):
            self.count.setText(self.count.text() + " · keine Verbindung")
        if shown == 0:
            if total:
                self.empty_title.setText("Nichts gefunden")
                self.empty_text.setText(f"Kein Artikel passt zu „{self.search.text().strip()}“.")
                self.empty_btn.hide()
            else:
                self.empty_title.setText("Noch keine Artikel")
                self.empty_text.setText("Lege deinen ersten Artikel an. Artikelnummer und Name genügen, "
                                        "Bild, Preis und Notizen sind optional.")
                self.empty_btn.show()
            self.stack.setCurrentWidget(self.empty)
        else:
            self.stack.setCurrentIndex(0)

    def _open_index(self, index: QModelIndex):
        self.open_editor(index.data(ROLE_ART))

    def open_editor(self, a: Artikel | None):
        dlg = ArtikelDialog(self, self.db, self.model, a)
        if dlg.exec() != QDialog.Accepted:
            return
        if dlg.deleted:
            self.model.remove(a); self.toast(f"„{a.name}“ gelöscht")
            self.last_stand = self._safe(self.db.stand)
        elif dlg.result_artikel:
            r = dlg.result_artikel
            self.last_stand = self._safe(self.db.stand)
            self.model.upsert(r)
            self.proxy.invalidate()
            self.toast("Änderungen gespeichert" if a else f"„{r.name}“ angelegt")
        self._refresh()

    def _delete_selected(self):
        idx = self.view.currentIndex()
        if idx.isValid():
            self.open_editor(idx.data(ROLE_ART))

    def eventFilter(self, obj, e):
        if obj is self.view and e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Return, Qt.Key_Enter):
            idx = self.view.currentIndex()
            if idx.isValid():
                self.open_editor(idx.data(ROLE_ART)); return True
        return super().eventFilter(obj, e)

    def export(self):
        if not self.model.items:
            self.toast("Noch keine Artikel zum Exportieren.", error=True); return
        default = Path.home() / "Documents" / f"artikel-export-{datetime.now():%Y-%m-%d}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "Export speichern", str(default), "CSV für Excel (*.csv)")
        if not path:
            return
        try:
            n = self.db.export_csv(Path(path))
            self.toast(f"{n} Artikel exportiert")
        except OSError as e:
            self.toast(f"Export fehlgeschlagen: {e}", error=True)

    def toast(self, text, error=False):
        Toast(self.centralWidget(), text, error)

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        if self.msg_dialog is not None:
            self.msg_dialog.close()
        super().closeEvent(e)


# =====================================================================
# Nachrichten
# =====================================================================

class MessagesDialog(QDialog):
    def __init__(self, parent, db):
        super().__init__(parent)
        self.db = db
        self.ids: set[int] = set()
        self.setWindowTitle("Nachrichten")
        self.resize(520, 600)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        head = QWidget(); head.setObjectName("dialogHead")
        hl = QHBoxLayout(head); hl.setContentsMargins(20, 14, 20, 12)
        t = QLabel("Nachrichten"); t.setObjectName("dialogTitle"); hl.addWidget(t); hl.addStretch()
        who = QLabel("Dev-Client ↔ App"); who.setObjectName("appCount"); hl.addWidget(who)
        lay.addWidget(head)
        self.view = QTextBrowser(); self.view.setOpenLinks(False)
        lay.addWidget(self.view, 1)
        foot = QWidget(); foot.setObjectName("dialogFoot")
        fl = QVBoxLayout(foot); fl.setContentsMargins(16, 12, 16, 14); fl.setSpacing(8)
        quick = QHBoxLayout(); quick.setSpacing(8)
        if db.me == "app":
            quick_texts = ("✓ Funktioniert", "✗ Funktioniert nicht", "Gesehen, ich teste es")
        else:
            quick_texts = ("Neue Version ist da, bitte testen", "Ist notiert", "Erledigt ✓")
        for text in quick_texts:
            b = QPushButton(text); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, t=text: self.send(t)); quick.addWidget(b)
        if db.me == "app":
            idea = QPushButton("💡 Vorschlag"); idea.setCursor(Qt.PointingHandCursor)
            idea.setToolTip("Einen Verbesserungsvorschlag an den Entwickler schreiben")
            idea.clicked.connect(self._suggest); quick.addWidget(idea)
        quick.addStretch(); fl.addLayout(quick)
        row = QHBoxLayout(); row.setSpacing(8)
        self.input = QLineEdit(); self.input.setPlaceholderText("Nachricht schreiben … (Enter zum Senden)")
        self.input.setMinimumHeight(38); self.input.returnPressed.connect(lambda: self.send(self.input.text()))
        btn = QPushButton(icon("send", QColor("white")), " Senden"); btn.setObjectName("primary"); btn.setMinimumHeight(38)
        btn.clicked.connect(lambda: self.send(self.input.text()))
        row.addWidget(self.input, 1); row.addWidget(btn); fl.addLayout(row)
        lay.addWidget(foot)
        # Enter im Eingabefeld darf keinen Schnellantwort-Button mit ausloesen
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False); b.setDefault(False)
        self.html: list[str] = []
        self.msgs: list[dict] = []

    def _suggest(self):
        if not self.input.text().startswith("💡 Vorschlag: "):
            self.input.setText("💡 Vorschlag: " + self.input.text())
        self.input.setFocus(); self.input.end(False)

    def drop_pending(self):
        self.msgs = [m for m in self.msgs if not m.get("ausstehend")]
        self.rerender()

    def rerender(self):
        msgs = self.msgs
        self.ids, self.html, self.msgs = set(), [], []
        for m in msgs:
            self.add(m)

    def add(self, m: dict):
        if m["id"] in self.ids:
            return
        self.ids.add(m["id"]); self.msgs.append(m)
        mine = m["absender"] == self.db.me
        who = "Du" if mine else ("Dev-Client" if m["absender"] == "dev" else "App")
        zeit = m["zeit"].replace("T", " ")[:16]
        if m.get("ausstehend"):
            zeit += " · wird zugestellt, sobald die Gegenstelle erreichbar ist"
        bg, fg = (theme.ACCENT, "#ffffff") if mine else (theme.SURFACE, theme.TEXT)
        if m.get("ausstehend"):
            bg, fg = theme.P["primary_disabled"], "#ffffff"
        border = theme.ACCENT if mine else theme.BORDER
        align = "right" if mine else "left"
        text = html.escape(m["text"]).replace("\n", "<br>")
        self.html.append(
            f'<table width="100%" cellspacing="0" cellpadding="0" style="margin: 6px 0;"><tr><td align="{align}">'
            f'<div style="color:{theme.MUTED}; font-size:8pt;">{who} · {zeit}</div>'
            f'<table cellpadding="9" cellspacing="0" style="background:{bg}; border: 1px solid {border};">'
            f'<tr><td style="color:{fg};">{text}</td></tr></table></td></tr></table>')
        self.view.setHtml("".join(self.html))
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    def send(self, text: str):
        text = text.strip()
        if not text:
            return
        try:
            m = self.db.send_message(text)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, "Nachricht", f"Senden fehlgeschlagen:\n{e}"); return
        self.input.clear()
        self.add(m)
        p = self.parent()
        if p is not None and not m.get("ausstehend") and m["id"] > p.last_msg_id:
            p.last_msg_id = m["id"]; p._mark_seen()


# =====================================================================
# Netzwerk-Einstellungen
# =====================================================================

class NetzDialog(QDialog):
    def __init__(self, parent, netz):
        super().__init__(parent)
        from .netz import PORT, local_addresses
        self.netz = netz
        self.setWindowTitle("Netzwerk")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 22, 24, 20); lay.setSpacing(10)
        t = QLabel("Zugriff im Heimnetz"); t.setObjectName("dialogTitle"); lay.addWidget(t)
        info = QLabel("Damit kann der Dev-Client von einem anderen PC im selben Netzwerk auf diese Datenbank "
                      "zugreifen und Nachrichten schicken. Ohne den Kopplungscode ist kein Zugriff möglich.")
        info.setWordWrap(True); info.setObjectName("emptyText"); lay.addWidget(info)
        self.chk = QCheckBox("Zugriff im Netzwerk erlauben"); self.chk.setChecked(netz.config.aktiv)
        lay.addWidget(self.chk)
        lay.addSpacing(6)
        lbl = QLabel("Kopplungscode"); lbl.setObjectName("fieldLabel"); lay.addWidget(lbl)
        self.code = QLabel(); self.code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.code.setObjectName("codeBox")
        lay.addWidget(self.code, 0, Qt.AlignLeft)
        self.status = QLabel(); self.status.setWordWrap(True); self.status.setObjectName("msg"); lay.addWidget(self.status)
        addrs = ", ".join(f"{a}" for a in local_addresses()) or "unbekannt"
        adr = QLabel(f"Adresse dieses PCs: {addrs}  (Port {PORT})"); adr.setObjectName("emptyText")
        adr.setTextInteractionFlags(Qt.TextSelectableByMouse); lay.addWidget(adr)
        lay.addSpacing(8)
        row = QHBoxLayout()
        newc = QPushButton("Neuen Code erzeugen"); newc.clicked.connect(self._new_code)
        ok = QPushButton("Schließen"); ok.setObjectName("primary"); ok.clicked.connect(self.accept)
        row.addWidget(newc); row.addStretch(); row.addWidget(ok); lay.addLayout(row)
        self.chk.toggled.connect(self._toggle)
        self._sync()

    def _new_code(self):
        self.netz.config.new_code(); self._sync()

    def _toggle(self, on):
        self.netz.set_active(on); self._sync()

    def _sync(self):
        self.code.setText(self.netz.config.code)
        if not self.netz.config.aktiv:
            self.status.setText("Netzwerkzugriff ist ausgeschaltet."); self.status.setProperty("state", "")
        elif self.netz.running:
            last = f" Zuletzt verbunden: {self.netz.last_client}" if self.netz.last_client else ""
            self.status.setText("Aktiv, wartet auf Verbindungen." + last); self.status.setProperty("state", "good")
        else:
            self.status.setText(self.netz.error or "Nicht gestartet."); self.status.setProperty("state", "bad")
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
