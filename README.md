# Artikel-Datenbank

Desktop-App für Windows zum Erfassen von Shop-Artikeln: Artikelnummer (beliebiger Text, garantiert eindeutig), Name, Bild sowie optional Preis und Notizen.

## Installation

Neuesten Installer von der [Releases-Seite](https://github.com/McFleck/artikel-datenbank/releases/latest) laden (`ArtikelDatenbank-Setup-….exe`) und ausführen. Keine Administratorrechte nötig.

## Updates

Jeder Push auf `main` baut automatisch eine neue Version (GitHub Actions) und veröffentlicht den Installer als Release.
Die installierte App prüft bei jedem Start, ob es eine neuere Version gibt. Wenn ja:

1. Datenbank und Bilder werden als ZIP gesichert (`Dokumente\Artikel-Datenbank\sicherungen\vor-update_…zip`, die letzten 10 bleiben erhalten).
2. Der Installer wird geladen und still installiert.
3. Die App startet neu.

Die Versionsnummer ist `VERSION` (z. B. `1.0`) plus die laufende Build-Nummer, also `1.0.7`.

## Daten

Alle Daten liegen getrennt vom Programm in `Dokumente\Artikel-Datenbank`:

| Pfad | Inhalt |
| --- | --- |
| `artikel.db` | SQLite-Datenbank mit allen Artikeln |
| `bilder\` | Artikelbilder (beim Speichern auf max. 1200 px verkleinert) |
| `sicherungen\` | tägliche Sicherung (14 Tage) und Sicherungen vor Updates |

Die Artikelnummer ist in der Datenbank mit `UNIQUE` abgesichert; Groß-/Kleinschreibung und Leerzeichen am Rand gelten nicht als Unterschied.

## Heimnetz und Dev-Client

Die App startet einen kleinen Server im Heimnetz (Port 47820, Suche per UDP 47821). Zugriff nur aus privaten Netzen und nur mit dem 6-stelligen Kopplungscode (Button **Netzwerk**). Darüber kann ein lokaler Dev-Client (nicht in diesem Repo) Artikel bearbeiten, Nachrichten schicken (Button **Nachrichten**), Updates anstoßen, die App neu starten sowie Sicherungen herunterladen und wieder einspielen.

## Bedienung

- **Strg+N** neuer Artikel, **Strg+F** suchen, **Strg+S** speichern, **Esc** schließen
- Bild per Drag & Drop, Klick oder **Strg+V** aus der Zwischenablage
- **Export**: alle Artikel als CSV für Excel
- Mond-/Sonnen-Symbol oben rechts: Hell-/Dunkel-Modus

## Entwicklung

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Technik: Python 3.12, PySide6 (Qt), SQLite. Build: PyInstaller + Inno Setup (`packaging/`, `.github/workflows/release.yml`).
