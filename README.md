# Aufgaben-Löser

Ein kleines Overlay für Windows und macOS: Aufgabe einfügen oder einen Screenshot um die Maus machen,
Enter drücken – die KI (Gemini gratis oder Claude) schreibt die Antwort direkt ins Feld.
Kein Fenster, kein Hintergrund, nur der Text und ein kleines „H“.

## Herunterladen

Unter [Releases](https://github.com/TypishTobi/aufgaben-loeser/releases/latest):

- **Windows:** `Aufgaben-Loeser-Setup-<version>.exe` herunterladen und ausführen.
  Fehlt Python, lädt der Installer es automatisch von python.org (nur für deinen Benutzer, keine Admin-Rechte nötig).
  Windows SmartScreen warnt eventuell („Unbekannter Herausgeber“) → „Weitere Informationen“ → „Trotzdem ausführen“.
- **macOS:** `Aufgaben-Loeser-Mac-<version>.zip` herunterladen, entpacken,
  Rechtsklick auf `Installieren.command` → „Öffnen“. Details in `LIESMICH.txt`.

Danach: Rechtsklick auf das **H** → Einstellungen → API-Key eintragen
(ein Gemini-Key ist gratis: <https://aistudio.google.com/apikey>).

## Updates

Das Programm sucht beim Start automatisch nach einer neueren Version in den Releases und installiert sie
(abschaltbar unter Einstellungen → Updates). Rechtsklick auf das H → „Nach Updates suchen“ prüft sofort.
Die Einstellungen und Keys in `~/.aufgaben_loeser.json` bleiben dabei erhalten.

## Bedienung

| | |
|---|---|
| Klick auf „H“ | Feld aktivieren |
| „H“ ziehen | verschieben |
| Rechtsklick auf „H“ | Menü (Einstellungen, Leeren, Position zurücksetzen, Ausblenden, Updates, Beenden) |
| Enter / Shift+Enter | abschicken / neue Zeile |
| Esc | Feld leeren |

Globale Hotkeys (alle einstellbar; auf dem Mac Cmd statt Strg):

| Standard | Funktion |
|---|---|
| Strg+Alt+H | direkt ins Feld schreiben |
| Strg+Alt+S | Screenshot um die Maus ins Feld (Enter schickt ab) |
| Strg+Alt+Enter | abschicken |
| Strg+Alt+I | ein-/ausblenden |
| Strg+Alt+E | Einstellungen öffnen |
| Strg+Alt+M | Feld zur Maus verschieben |

## Für Entwickler

```
app/                Programm (wird bei Updates ersetzt)
  launcher.py       Start: Update-Prüfung, dann Overlay
  overlay_win.py    Windows-Overlay (Tkinter + Win32)
  overlay_mac.py    Mac-Overlay (AppKit)
  core.py           Einstellungen, KI-Anfragen
  settings_ui.py    Einstellungsfenster
  updater.py        Updates aus GitHub-Releases
installer/windows/  Inno-Setup-Skript + Python-Einrichtung
installer/mac/      Installieren.command / Deinstallieren.command
tools/build.py      baut beide Installer nach dist/
tools/release.py    neue Version veröffentlichen
```

Neue Version veröffentlichen (Windows, braucht Inno Setup 6 und die GitHub-CLI):

```
python tools/release.py 1.0.1 "Was ist neu"
```
