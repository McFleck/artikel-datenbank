"""Startpunkt der Artikel-Datenbank."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QProcess, QSettings, QStandardPaths
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from artikel import theme
from artikel.db import Database
from artikel.icons import app_icon
from artikel.netz import NetzServer
from artikel.ui import MainWindow
from artikel.updater import Updater
from artikel.version import __version__


def data_dir() -> Path:
    override = os.environ.get("ARTIKEL_DATA_DIR")
    if override:
        return Path(override)
    docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home() / "Documents")
    return Path(docs) / "Artikel-Datenbank"


def main() -> int:
    if hasattr(sys, "frozen") and os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("McFleck.ArtikelDatenbank")

    app = QApplication(sys.argv)
    app.setApplicationName("Artikel-Datenbank")
    app.setOrganizationName("ArtikelDatenbank")
    app.setApplicationVersion(__version__)
    app.setWindowIcon(app_icon())
    app.setFont(QFont(theme.FONT_FAMILY, 10))
    app.setStyle("Fusion")

    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)

    # Nur eine Instanz gleichzeitig (schuetzt die Datenbank)
    lock = QLockFile(str(folder / ".app.lock"))
    if not lock.tryLock(15000 if os.environ.get("ARTIKEL_RESTART") == "1" else 100):
        QMessageBox.information(None, "Artikel-Datenbank", "Die Artikel-Datenbank ist bereits geöffnet.")
        return 0

    try:
        db = Database(folder)
        db.backup()
    except Exception as e:  # noqa: BLE001
        QMessageBox.critical(None, "Artikel-Datenbank", f"Die Datenbank konnte nicht geöffnet werden:\n{e}")
        return 1

    netz = NetzServer(folder, __version__)
    netz.start()

    settings = QSettings()
    theme.apply(app, settings.value("theme", "light"))
    win = MainWindow(db, __version__, settings, netz=netz)
    geo = settings.value("geometry")
    if geo:
        win.restoreGeometry(geo)
    win.show()

    updater = Updater(win, folder, __version__)
    updater.start()

    # Fernbefehle vom Dev-Client
    netz.update_status = lambda: updater.status
    netz.bridge.update_check.connect(updater.start)

    def restart():
        os.environ["ARTIKEL_RESTART"] = "1"
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        QProcess.startDetached(sys.executable, args)
        app.quit()

    netz.bridge.restart.connect(restart)

    code = app.exec()
    netz.stop()
    db.conn.close()
    lock.unlock()
    return code


if __name__ == "__main__":
    sys.exit(main())
