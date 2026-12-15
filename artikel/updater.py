"""Auto-Update ueber GitHub Releases.

Ablauf beim Start (nur in der installierten .exe):
1. Neueste Release auf GitHub abfragen.
2. Ist sie neuer: Daten sichern (Datenbank + Bilder als ZIP), Installer laden.
3. Installer still ausfuehren; er startet die App danach neu.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

REPO = "McFleck/artikel-datenbank"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_PATTERN = re.compile(r"^ArtikelDatenbank-Setup-.*\.exe$", re.I)
USER_AGENT = "ArtikelDatenbank-Updater"


def parse_version(v: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", v.split("-")[0])
    return tuple(int(n) for n in nums[:3]) if nums else (0,)


def is_newer(remote: str, local: str) -> bool:
    if "dev" in local:
        return False  # Entwicklerversion nie automatisch ueberschreiben
    return parse_version(remote) > parse_version(local)


def fetch_latest(timeout: float = 6.0) -> dict | None:
    req = urllib.request.Request(API_LATEST, headers={"User-Agent": USER_AGENT,
                                                       "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    for asset in data.get("assets", []):
        if ASSET_PATTERN.match(asset.get("name", "")):
            return {"version": data.get("tag_name", "").lstrip("vV"), "url": asset["browser_download_url"],
                    "size": asset.get("size", 0), "notes": data.get("body") or ""}
    return None


def backup_data(data_dir: Path, old_version: str, prefix: str = "vor-update") -> Path:
    """Sichert artikel.db (konsistent ueber die SQLite-Backup-API) und alle Bilder in ein ZIP."""
    target_dir = data_dir / "sicherungen"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    target = target_dir / f"{prefix}_v{old_version}_{stamp}.zip"
    with tempfile.TemporaryDirectory() as tmp:
        db_copy = Path(tmp) / "artikel.db"
        src_db = data_dir / "artikel.db"
        if src_db.exists():
            src = sqlite3.connect(src_db); dst = sqlite3.connect(db_copy)
            with dst:
                src.backup(dst)
            src.close(); dst.close()
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            if db_copy.exists():
                z.write(db_copy, "artikel.db")
            img_dir = data_dir / "bilder"
            if img_dir.exists():
                for f in img_dir.iterdir():
                    if f.is_file():
                        z.write(f, f"bilder/{f.name}", compress_type=zipfile.ZIP_STORED)
    # je Art nur die letzten 10 Sicherungen behalten
    for old in sorted(target_dir.glob(f"{prefix}_*.zip"))[:-10]:
        old.unlink(missing_ok=True)
    return target


def download(url: str, dest: Path, progress=None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(256 * 1024):
            f.write(chunk); done += len(chunk)
            if progress and total:
                progress(int(done * 100 / total))


def run_installer(path: Path) -> None:
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(path), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS",
                      "/RELAUNCH=1"], creationflags=flags if os.name == "nt" else 0, close_fds=True)


def can_self_update() -> bool:
    return getattr(sys, "frozen", False) and os.name == "nt"


# ---------------------------------------------------------------------
# Qt-Anbindung: Pruefen im Hintergrund, Installieren mit Fortschritt
# ---------------------------------------------------------------------

class CheckWorker(QThread):
    found = Signal(dict)

    def __init__(self, local_version: str):
        super().__init__()
        self.local_version = local_version

    def run(self):
        try:
            info = fetch_latest()
        except Exception:  # offline, GitHub nicht erreichbar, ...
            return
        if info and is_newer(info["version"], self.local_version):
            self.found.emit(info)


class InstallWorker(QThread):
    progress = Signal(int, str)
    failed = Signal(str)
    ready = Signal(str)

    def __init__(self, info: dict, data_dir: Path, local_version: str):
        super().__init__()
        self.info, self.data_dir, self.local_version = info, data_dir, local_version

    def run(self):
        try:
            self.progress.emit(0, "Daten werden gesichert …")
            backup = backup_data(self.data_dir, self.local_version)
            self.progress.emit(5, f"Gesichert: {backup.name}")
            dest = Path(tempfile.gettempdir()) / f"ArtikelDatenbank-Setup-{self.info['version']}.exe"
            download(self.info["url"], dest,
                     lambda pct: self.progress.emit(5 + int(pct * 0.95), "Update wird heruntergeladen …"))
            self.ready.emit(str(dest))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class Updater(QObject):
    """Haelt die Worker am Leben und verbindet sie mit dem Fenster."""

    def __init__(self, window, data_dir: Path, version: str):
        super().__init__(window)
        self.window, self.data_dir, self.version = window, data_dir, version
        self.check = None
        self.install = None
        self.status = "noch nicht geprüft"

    def start(self):
        if not can_self_update() or os.environ.get("ARTIKEL_NO_UPDATE") == "1":
            self.status = "Auto-Update nur in der installierten Version"
            return
        if self.install is not None or (self.check is not None and self.check.isRunning()):
            return
        self.status = "wird geprüft …"
        self.check = CheckWorker(self.version)
        self.check.found.connect(self._install)
        self.check.finished.connect(self._checked)
        self.check.start()

    def _checked(self):
        if self.install is None:
            self.status = f"aktuell (geprüft {datetime.now():%H:%M})"

    def _install(self, info: dict):
        self.status = f"Update auf {info['version']} läuft"
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

        dlg = QProgressDialog(f"Update auf Version {info['version']} …", None, 0, 100, self.window)
        dlg.setWindowTitle("Artikel-Datenbank wird aktualisiert")
        dlg.setWindowModality(Qt.WindowModal); dlg.setMinimumDuration(0); dlg.setAutoClose(False)
        dlg.setCancelButton(None); dlg.setMinimumWidth(420); dlg.show()

        self.install = InstallWorker(info, self.data_dir, self.version)

        def on_progress(pct, text):
            dlg.setValue(pct); dlg.setLabelText(text)

        def on_ready(path):
            dlg.setLabelText("Update wird installiert, die App startet gleich neu …")
            dlg.setValue(100)
            run_installer(Path(path))
            QApplication.quit()

        def on_failed(msg):
            dlg.close()
            self.install = None
            self.status = f"Update fehlgeschlagen: {msg}"
            QMessageBox.warning(self.window, "Update fehlgeschlagen",
                                f"Das Update konnte nicht installiert werden:\n{msg}\n\n"
                                "Du kannst normal weiterarbeiten, beim nächsten Start wird es erneut versucht.")

        self.install.progress.connect(on_progress)
        self.install.ready.connect(on_ready)
        self.install.failed.connect(on_failed)
        self.install.start()
