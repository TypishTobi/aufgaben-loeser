#!/bin/bash
# Entfernt den Aufgaben-Löser. Die Einstellungen (~/.aufgaben_loeser.json) bleiben, außer du sagst ja.
pkill -f "Aufgaben-Loeser/app/launcher.py" 2>/dev/null || true
pkill -f "Aufgaben-Loeser/app/overlay_mac.py" 2>/dev/null || true
rm -rf "$HOME/Applications/Aufgaben-Löser.app" "$HOME/Library/Application Support/Aufgaben-Loeser"
read -r -p "Einstellungen und API-Keys auch löschen? (j/n) " a
if [ "$a" = "j" ]; then rm -f "$HOME/.aufgaben_loeser.json" "$HOME/.aufgaben_loeser.log" "$HOME/.aufgaben_loeser.lock"; fi
echo "Aufgaben-Löser wurde entfernt."
read -r -p "Enter drücken zum Schließen …" _
