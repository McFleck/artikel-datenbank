"""Datenhaltung: SQLite-Datenbank und Bilddateien im Ordner "daten"."""
from __future__ import annotations

import csv
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

MAX_IMAGE_SIZE = 1200


def nummer_key(nummer: str) -> str:
    """Vergleichsschluessel: Gross-/Kleinschreibung und Leerzeichen am Rand egal."""
    return nummer.strip().casefold()


class DuplicateError(Exception):
    pass


@dataclass
class Artikel:
    id: int
    nummer: str
    name: str
    preis: float | None
    notizen: str
    bild: str
    erstellt: str
    geaendert: str


class Database:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.image_dir = data_dir / "bilder"
        self.image_dir.mkdir(parents=True, exist_ok=True)
        self.path = data_dir / "artikel.db"
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS artikel (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                nummer     TEXT NOT NULL,
                nummer_key TEXT NOT NULL UNIQUE,
                name       TEXT NOT NULL,
                preis      REAL,
                notizen    TEXT NOT NULL DEFAULT '',
                bild       TEXT NOT NULL DEFAULT '',
                erstellt   TEXT NOT NULL,
                geaendert  TEXT NOT NULL
            )
            """
        )
        self.conn.commit()

    # ---------- Lesen ----------

    def all(self) -> list[Artikel]:
        rows = self.conn.execute(
            "SELECT id, nummer, name, preis, notizen, bild, erstellt, geaendert FROM artikel"
        ).fetchall()
        return [Artikel(**dict(r)) for r in rows]

    def find_by_nummer(self, nummer: str, exclude_id: int | None = None) -> Artikel | None:
        row = self.conn.execute(
            "SELECT id, nummer, name, preis, notizen, bild, erstellt, geaendert "
            "FROM artikel WHERE nummer_key = ? AND id IS NOT ?",
            (nummer_key(nummer), exclude_id),
        ).fetchone()
        return Artikel(**dict(row)) if row else None

    def image_path(self, a: Artikel) -> Path | None:
        return self.image_dir / a.bild if a.bild else None

    # ---------- Schreiben ----------

    def create(self, nummer: str, name: str, preis: float | None, notizen: str,
               image: QImage | None) -> Artikel:
        nummer, name = nummer.strip(), name.strip()
        self._check(nummer, name, None)
        now = _now()
        bild = self._store_image(image) if image is not None else ""
        try:
            cur = self.conn.execute(
                "INSERT INTO artikel (nummer, nummer_key, name, preis, notizen, bild, erstellt, geaendert) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (nummer, nummer_key(nummer), name, preis, notizen.strip(), bild, now, now),
            )
            self.conn.commit()
        except sqlite3.IntegrityError:
            self._remove_image(bild)
            raise DuplicateError(f"Die Artikelnummer „{nummer}“ ist bereits vergeben.")
        return Artikel(cur.lastrowid, nummer, name, preis, notizen.strip(), bild, now, now)

    def update(self, a: Artikel, nummer: str, name: str, preis: float | None, notizen: str,
               image: QImage | None | bool) -> Artikel:
        """image: QImage = neues Bild, False = Bild entfernen, None = unveraendert."""
        nummer, name = nummer.strip(), name.strip()
        self._check(nummer, name, a.id)
        bild = a.bild
        old_image = None
        if image is False:
            old_image, bild = a.bild, ""
        elif image is not None:
            old_image, bild = a.bild, self._store_image(image)
        now = _now()
        try:
            self.conn.execute(
                "UPDATE artikel SET nummer=?, nummer_key=?, name=?, preis=?, notizen=?, bild=?, geaendert=? "
                "WHERE id=?",
                (nummer, nummer_key(nummer), name, preis, notizen.strip(), bild, now, a.id),
            )
            self.conn.commit()
        except sqlite3.IntegrityError:
            if bild != a.bild:
                self._remove_image(bild)
            raise DuplicateError(f"Die Artikelnummer „{nummer}“ ist bereits vergeben.")
        if old_image:
            self._remove_image(old_image)
        return Artikel(a.id, nummer, name, preis, notizen.strip(), bild, a.erstellt, now)

    def delete(self, a: Artikel) -> None:
        self.conn.execute("DELETE FROM artikel WHERE id=?", (a.id,))
        self.conn.commit()
        self._remove_image(a.bild)

    def export_csv(self, target: Path) -> int:
        items = sorted(self.all(), key=lambda a: a.nummer.casefold())
        with open(target, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Artikelnummer", "Name", "Preis", "Notizen", "Bilddatei", "Erstellt", "Geändert"])
            for a in items:
                preis = "" if a.preis is None else f"{a.preis:.2f}".replace(".", ",")
                w.writerow([a.nummer, a.name, preis, a.notizen, a.bild, a.erstellt, a.geaendert])
        return len(items)

    def backup(self) -> None:
        """Taegliche Sicherung der Datenbank (die letzten 14 werden behalten)."""
        folder = self.data_dir / "sicherungen"
        folder.mkdir(exist_ok=True)
        target = folder / f"artikel-{datetime.now():%Y-%m-%d}.db"
        if not target.exists():
            dst = sqlite3.connect(target)
            with dst:
                self.conn.backup(dst)
            dst.close()
        for old in sorted(folder.glob("artikel-*.db"))[:-14]:
            old.unlink(missing_ok=True)

    # ---------- intern ----------

    def _check(self, nummer: str, name: str, exclude_id: int | None) -> None:
        if not nummer:
            raise ValueError("Bitte eine Artikelnummer eingeben.")
        if not name:
            raise ValueError("Bitte einen Namen eingeben.")
        dup = self.find_by_nummer(nummer, exclude_id)
        if dup:
            raise DuplicateError(f"Die Artikelnummer „{dup.nummer}“ ist bereits vergeben.")

    def _store_image(self, image: QImage) -> str:
        if max(image.width(), image.height()) > MAX_IMAGE_SIZE:
            image = image.scaled(MAX_IMAGE_SIZE, MAX_IMAGE_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if image.hasAlphaChannel():
            name, fmt, quality = f"{uuid.uuid4().hex}.png", "PNG", -1
        else:
            name, fmt, quality = f"{uuid.uuid4().hex}.jpg", "JPG", 90
        if not image.save(str(self.image_dir / name), fmt, quality):
            raise OSError("Das Bild konnte nicht gespeichert werden.")
        return name

    def _remove_image(self, name: str) -> None:
        if name:
            (self.image_dir / Path(name).name).unlink(missing_ok=True)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


