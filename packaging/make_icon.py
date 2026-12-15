"""Erzeugt build/app.ico aus dem App-Icon (fuer exe und Installer)."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402
from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication([])
from artikel.icons import app_icon  # noqa: E402

out = Path(__file__).resolve().parent / "app.ico"
png = out.with_suffix(".png")
app_icon().pixmap(QSize(256, 256)).save(str(png), "PNG")
Image.open(png).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("geschrieben:", out)
