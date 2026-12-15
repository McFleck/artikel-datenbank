"""Schreibt die Versionsnummer in artikel/version.py."""
import sys
from pathlib import Path

version = sys.argv[1].lstrip("vV")
p = Path(__file__).resolve().parent.parent / "artikel" / "version.py"
p.write_text(f'# Automatisch beim Build gesetzt.\n__version__ = "{version}"\n', encoding="utf-8")
print("Version:", version)
