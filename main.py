"""Startpunkt der Artikel-Datenbank."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QSettings, QStandardPaths
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from artikel import theme
from artikel.db import Database
from artikel.icons import app_icon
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
    app.setStyleSheet(theme.QSS)

    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)

    # Nur eine Instanz gleichzeitig (schuetzt die Datenbank)
    lock = QLockFile(str(folder / ".app.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "Artikel-Datenbank", "Die Artikel-Datenbank ist bereits geöffnet.")
        return 0

    try:
        db = Database(folder)
        db.backup()
    except Exception as e:  # noqa: BLE001
        QMessageBox.critical(None, "Artikel-Datenbank", f"Die Datenbank konnte nicht geöffnet werden:\n{e}")
        return 1

    settings = QSettings()
    win = MainWindow(db, __version__, settings)
    geo = settings.value("geometry")
    if geo:
        win.restoreGeometry(geo)
    win.show()

    updater = Updater(win, folder, __version__)
    updater.start()

    code = app.exec()
    db.conn.close()
    lock.unlock()
    return code


if __name__ == "__main__":
    sys.exit(main())
