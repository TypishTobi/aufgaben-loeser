@echo off
rem Entwickler-Start ohne Installation (benutzt .venv in diesem Ordner)
cd /d "%~dp0"
start "" .venv\Scripts\pythonw.exe app\launcher.py --no-update
