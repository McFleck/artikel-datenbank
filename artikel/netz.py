"""Zugriff im Heimnetz: kleiner HTTP-Server fuer den Dev-Client.

- Nur Geraete aus privaten Netzen (192.168.x.x, 10.x.x.x, ...) werden bedient.
- Jede Anfrage braucht den 6-stelligen Kopplungscode (Header "X-Code").
- Nach zu vielen falschen Codes wird die Adresse fuer 5 Minuten gesperrt.
- Per UDP-Broadcast kann der Dev-Client die App im Netz finden.
"""
from __future__ import annotations

import base64
import hmac
import ipaddress
import json
import secrets
import socket
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from .db import Database, DuplicateError

PORT = 47820
DISCOVERY_PORT = 47821
DISCOVERY_MAGIC = b"ARTIKEL_DATENBANK_SUCHE"
MAX_BODY = 25 * 1024 * 1024
MAX_FAILS, BLOCK_SECONDS = 8, 300


class NetzConfig:
    def __init__(self, data_dir: Path):
        self.path = data_dir / "netz.json"
        data = {}
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = {}
        self.aktiv: bool = data.get("aktiv", True)
        self.code: str = data.get("code") or self.new_code(save=False)
        self.save()

    def new_code(self, save=True) -> str:
        self.code = f"{secrets.randbelow(1_000_000):06d}"
        if save:
            self.save()
        return self.code

    def save(self):
        self.path.write_text(json.dumps({"aktiv": self.aktiv, "code": self.code}), encoding="utf-8")


def local_addresses() -> list[str]:
    addrs = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        addrs.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            addrs.add(info[4][0])
    except OSError:
        pass
    return sorted(a for a in addrs if not a.startswith("127."))


def _is_private(ip: str) -> bool:
    try:
        a = ipaddress.ip_address(ip)
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


class Bridge(QObject):
    """Leitet Fernbefehle aus dem Server-Thread in den GUI-Thread."""
    update_check = Signal()
    restart = Signal()


class NetzServer:
    def __init__(self, data_dir: Path, version: str):
        self.data_dir, self.version = data_dir, version
        self.config = NetzConfig(data_dir)
        self.httpd: ThreadingHTTPServer | None = None
        self.udp: socket.socket | None = None
        self.error = ""
        self._local = threading.local()
        self._fails: dict[str, list[float]] = {}
        self._lock = threading.Lock()
        self.last_client = ""
        self.bridge = Bridge()
        self.update_status = lambda: ""  # wird von main gesetzt

    # ---------- Steuerung ----------

    @property
    def running(self) -> bool:
        return self.httpd is not None

    def start(self):
        if self.running or not self.config.aktiv:
            return
        try:
            handler = type("Handler", (_Handler,), {"server_ref": self})
            self.httpd = ThreadingHTTPServer(("0.0.0.0", PORT), handler)
            self.httpd.daemon_threads = True
            threading.Thread(target=self.httpd.serve_forever, daemon=True, name="netz-http").start()
            self.error = ""
        except OSError as e:
            self.httpd = None
            self.error = f"Port {PORT} ist belegt oder gesperrt ({e.strerror or e})."
            return
        try:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.udp.bind(("0.0.0.0", DISCOVERY_PORT))
            threading.Thread(target=self._discovery_loop, args=(self.udp,), daemon=True, name="netz-udp").start()
        except OSError:
            self.udp = None  # Suche geht dann nicht, direkte IP-Eingabe schon

    def stop(self):
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close(); self.httpd = None
        if self.udp:
            try:
                self.udp.close()
            except OSError:
                pass
            self.udp = None

    def set_active(self, aktiv: bool):
        self.config.aktiv = aktiv; self.config.save()
        self.start() if aktiv else self.stop()

    def _discovery_loop(self, sock: socket.socket):
        while True:
            try:
                data, addr = sock.recvfrom(1024)
            except OSError:
                return
            if data.strip() == DISCOVERY_MAGIC and _is_private(addr[0]):
                reply = json.dumps({"name": socket.gethostname(), "port": PORT, "version": self.version}).encode()
                try:
                    sock.sendto(reply, addr)
                except OSError:
                    pass

    # ---------- Hilfen fuer den Handler ----------

    def db(self) -> Database:
        d = getattr(self._local, "db", None)
        if d is None:
            d = Database(self.data_dir)
            self._local.db = d
        return d

    def blocked(self, ip: str) -> bool:
        with self._lock:
            now = time.time()
            fails = [t for t in self._fails.get(ip, []) if now - t < BLOCK_SECONDS]
            self._fails[ip] = fails
            return len(fails) >= MAX_FAILS

    def check_code(self, ip: str, code: str) -> bool:
        ok = hmac.compare_digest((code or "").strip(), self.config.code)
        if not ok:
            with self._lock:
                self._fails.setdefault(ip, []).append(time.time())
        return ok


def _artikel_json(a) -> dict:
    return asdict(a)


class _Handler(BaseHTTPRequestHandler):
    server_ref: NetzServer
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keine Konsolenausgabe
        pass

    # ---------- Antworten ----------

    def _send(self, status: int, body: bytes, ctype="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, obj):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _err(self, status: int, msg: str):
        self._json(status, {"fehler": msg})

    def _raw(self, limit: int) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        if n > limit:
            raise ValueError("Datei zu groß")
        return self.rfile.read(n) if n else b""

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ValueError("Anfrage zu groß")
        raw = self.rfile.read(n) if n else b""
        return json.loads(raw or b"{}")

    # ---------- Routing ----------

    def _handle(self, method: str):
        srv = self.server_ref
        ip = self.client_address[0]
        url = urlparse(self.path)
        path = url.path
        if not _is_private(ip):
            return self._err(403, "Nur im Heimnetz erlaubt")
        if path == "/api/info":
            return self._json(200, {"name": socket.gethostname(), "version": srv.version, "app": "artikel-datenbank"})
        if srv.blocked(ip):
            return self._err(429, "Zu viele falsche Codes. Bitte 5 Minuten warten.")
        if not srv.check_code(ip, self.headers.get("X-Code", "")):
            return self._err(401, "Falscher Kopplungscode")
        srv.last_client = ip
        db = srv.db()
        try:
            if path == "/api/stand" and method == "GET":
                return self._json(200, {"stand": db.stand()})
            if path == "/api/artikel" and method == "GET":
                return self._json(200, [_artikel_json(a) for a in db.all()])
            if path == "/api/artikel" and method == "POST":
                b = self._body()
                a = db.create(b.get("nummer", ""), b.get("name", ""), b.get("preis"), b.get("notizen", ""),
                              _decode_image(b.get("bild")))
                return self._json(201, _artikel_json(a))
            if path.startswith("/api/artikel/"):
                a = db.get(int(path.rsplit("/", 1)[1]))
                if not a:
                    return self._err(404, "Artikel nicht gefunden")
                if method == "PUT":
                    b = self._body()
                    if "bild" not in b:
                        img = None
                    elif not b["bild"]:
                        img = False
                    else:
                        img = _decode_image(b["bild"])
                    a = db.update(a, b.get("nummer", ""), b.get("name", ""), b.get("preis"), b.get("notizen", ""), img)
                    return self._json(200, _artikel_json(a))
                if method == "DELETE":
                    db.delete(a)
                    return self._json(200, {"ok": True})
            if path.startswith("/api/bilder/") and method == "GET":
                name = Path(path.rsplit("/", 1)[1]).name
                f = db.image_dir / name
                if not name or not f.is_file():
                    return self._err(404, "Bild nicht gefunden")
                ctype = "image/png" if name.endswith(".png") else "image/jpeg"
                return self._send(200, f.read_bytes(), ctype)
            if path == "/api/status" and method == "GET":
                return self._json(200, _status(srv, db))
            if path == "/api/sicherungen" and method == "POST":
                name = _backup_now(srv)
                return self._json(201, {"name": name})
            if path.startswith("/api/sicherungen/") and method == "GET":
                name = Path(path.rsplit("/", 1)[1]).name
                f = srv.data_dir / "sicherungen" / name
                if not name or not f.is_file():
                    return self._err(404, "Sicherung nicht gefunden")
                return self._send(200, f.read_bytes(), "application/octet-stream")
            if path == "/api/wiederherstellen" and method == "POST":
                data = self._raw(2 * 1024 ** 3)
                return self._json(200, restore_backup(srv, db, data))
            if path == "/api/update-pruefen" and method == "POST":
                srv.bridge.update_check.emit()
                return self._json(202, {"ok": True})
            if path == "/api/neustart" and method == "POST":
                srv.bridge.restart.emit()
                return self._json(202, {"ok": True})
            if path == "/api/nachrichten" and method == "GET":
                seit = int(parse_qs(url.query).get("seit", ["0"])[0])
                return self._json(200, db.messages(seit))
            if path == "/api/nachrichten" and method == "POST":
                b = self._body()
                return self._json(201, db.send_message(b.get("text", ""), absender="dev"))
            return self._err(404, "Unbekannte Anfrage")
        except DuplicateError as e:
            return self._err(409, str(e))
        except (ValueError, KeyError) as e:
            return self._err(400, str(e))
        except Exception as e:  # noqa: BLE001
            return self._err(500, f"Interner Fehler: {e}")

    def do_GET(self): self._handle("GET")
    def do_POST(self): self._handle("POST")
    def do_PUT(self): self._handle("PUT")
    def do_DELETE(self): self._handle("DELETE")


def _status(srv: NetzServer, db: Database) -> dict:
    folder = srv.data_dir / "sicherungen"
    backups = []
    if folder.exists():
        for f in sorted(folder.iterdir(), key=lambda f: f.stat().st_mtime, reverse=True):
            if f.is_file():
                st = f.stat()
                backups.append({"name": f.name, "groesse": st.st_size,
                                "zeit": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))})
    img_bytes = sum(f.stat().st_size for f in db.image_dir.iterdir() if f.is_file())
    return {
        "name": socket.gethostname(), "version": srv.version, "ordner": str(srv.data_dir),
        "artikel": len(db.all()), "bilder_mb": round(img_bytes / 1e6, 1),
        "update": srv.update_status(), "sicherungen": backups,
    }


def _backup_now(srv: NetzServer) -> str:
    from .updater import backup_data
    return backup_data(srv.data_dir, srv.version, prefix="sicherung").name


def restore_backup(srv: NetzServer, db: Database, data: bytes) -> dict:
    """Spielt eine Sicherung (ZIP mit artikel.db und bilder/) ein.

    Vorher wird der aktuelle Stand gesichert. Die Datenbank wird ueber die SQLite-Backup-API
    in die laufende Datenbank kopiert, damit alle offenen Verbindungen den neuen Stand sehen.
    """
    import io
    import shutil
    import sqlite3
    import tempfile
    import zipfile

    from .updater import backup_data

    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("Das ist keine gültige Sicherungsdatei (ZIP).") from None
    names = z.namelist()
    if "artikel.db" not in names:
        raise ValueError("In der Sicherung fehlt artikel.db.")
    with tempfile.TemporaryDirectory() as tmp:
        tmpdb = Path(tmp) / "artikel.db"
        tmpdb.write_bytes(z.read("artikel.db"))
        src = sqlite3.connect(tmpdb)
        try:
            n = src.execute("SELECT count(*) FROM artikel").fetchone()[0]
        except sqlite3.DatabaseError:
            src.close()
            raise ValueError("Die Datenbank in der Sicherung ist beschädigt oder ungültig.") from None
        safety = backup_data(srv.data_dir, srv.version, prefix="vor-wiederherstellung")
        # Bilder ersetzen
        img_dir = db.image_dir
        old = Path(tmp) / "alte_bilder"
        shutil.move(str(img_dir), str(old))
        img_dir.mkdir()
        try:
            for name in names:
                if name.startswith("bilder/") and not name.endswith("/"):
                    (img_dir / Path(name).name).write_bytes(z.read(name))
            src.backup(db.conn)
        except Exception:
            shutil.rmtree(img_dir, ignore_errors=True)
            shutil.move(str(old), str(img_dir))
            raise
        finally:
            src.close()
    return {"artikel": n, "sicherung_vorher": safety.name}


def _decode_image(data) -> QImage | None:
    if not data:
        return None
    raw = base64.b64decode(data.split(",", 1)[-1])
    img = QImage.fromData(raw)
    if img.isNull():
        raise ValueError("Bild konnte nicht gelesen werden")
    return img
