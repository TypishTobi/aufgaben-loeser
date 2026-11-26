#!/bin/bash
# Installiert den Aufgaben-Löser für diesen Benutzer:
#   Programm:  ~/Library/Application Support/Aufgaben-Loeser
#   App:       ~/Applications/Aufgaben-Löser.app
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/Library/Application Support/Aufgaben-Loeser"
APP="$HOME/Applications/Aufgaben-Löser.app"

echo "== Aufgaben-Löser wird installiert =="

# --- Python 3.9+ mit tkinter suchen
PY=""
for c in /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 \
         /Library/Frameworks/Python.framework/Versions/3.10/bin/python3 \
         /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if [ -x "$c" ] && "$c" -c "import sys, tkinter, venv; assert sys.version_info >= (3, 9)" >/dev/null 2>&1; then
    PY="$c"; break
  fi
done

if [ -z "$PY" ]; then
  echo "Python (mit tkinter) wurde nicht gefunden."
  echo "Der Python-Installer von python.org wird jetzt heruntergeladen und geöffnet."
  echo "Bitte installieren und danach diese Datei noch einmal öffnen."
  PKG="/tmp/python-3.12.10-macos11.pkg"
  curl -L --fail -o "$PKG" "https://www.python.org/ftp/python/3.12.10/python-3.12.10-macos11.pkg"
  open "$PKG"
  read -r -p "Enter drücken zum Schließen …" _
  exit 1
fi
echo "Benutze Python: $PY"

# --- laufendes Programm beenden
pkill -f "Aufgaben-Loeser/app/launcher.py" 2>/dev/null || true
pkill -f "Aufgaben-Loeser/app/overlay_mac.py" 2>/dev/null || true

# --- Dateien kopieren
mkdir -p "$DEST/app"
cp -R "$SRC/app/." "$DEST/app/"
cp "$SRC/Deinstallieren.command" "$DEST/" 2>/dev/null || true

# --- virtuelle Umgebung + Pakete
if [ ! -x "$DEST/.venv/bin/python" ] || ! "$DEST/.venv/bin/python" -c "import tkinter" >/dev/null 2>&1; then
  rm -rf "$DEST/.venv"
  "$PY" -m venv "$DEST/.venv"
fi
echo "Pakete werden installiert (dauert einen Moment) …"
"$DEST/.venv/bin/python" -m pip install --disable-pip-version-check -q --upgrade pip
"$DEST/.venv/bin/python" -m pip install --disable-pip-version-check -q -r "$DEST/app/requirements-mac.txt"
"$DEST/.venv/bin/python" -c "import anthropic, google.genai, AppKit, Quartz, tkinter"

# --- App-Symbol im Programme-Ordner anlegen
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/MacOS/Aufgaben-Loeser" <<EOF
#!/bin/bash
exec "$DEST/.venv/bin/python" "$DEST/app/launcher.py" "\$@"
EOF
chmod +x "$APP/Contents/MacOS/Aufgaben-Loeser"
[ -f "$SRC/icon.icns" ] && cp "$SRC/icon.icns" "$APP/Contents/Resources/icon.icns"
cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Aufgaben-Löser</string>
  <key>CFBundleDisplayName</key><string>Aufgaben-Löser</string>
  <key>CFBundleIdentifier</key><string>io.github.typishtobi.aufgaben-loeser</string>
  <key>CFBundleExecutable</key><string>Aufgaben-Loeser</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
EOF
touch "$APP"

echo ""
echo "== Fertig! =="
echo "Der Aufgaben-Löser startet jetzt (kleines „H“ oben links)."
echo "Später starten: Programme-Ordner (im Benutzerordner) → Aufgaben-Löser."
echo ""
echo "Wichtig – einmalig in Systemeinstellungen → Datenschutz & Sicherheit erlauben:"
echo "  • Bedienungshilfen   (für die Hotkeys)"
echo "  • Bildschirmaufnahme (für Screenshots und die automatische Textfarbe)"
echo "Danach den Aufgaben-Löser einmal beenden (Rechtsklick auf H → Beenden) und neu starten."
open "$APP"
read -r -p "Enter drücken zum Schließen …" _
