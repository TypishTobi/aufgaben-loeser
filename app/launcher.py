#!/usr/bin/env python3
"""Startet den Aufgaben-Löser: erst nach Updates suchen, dann das Overlay für dieses System öffnen.

  launcher.py              normaler Start (mit Update-Prüfung, wenn eingeschaltet)
  launcher.py --no-update  ohne Update-Prüfung
  launcher.py --restart    wartet, bis die alte Instanz beendet ist (nach einem Update)
  launcher.py --settings   nur das Einstellungsfenster (wird vom Mac-Overlay benutzt)
"""

import os
import subprocess
import sys
import time
import traceback

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

LOG_PATH = os.path.join(os.path.expanduser("~"), ".aufgaben_loeser.log")
_lock = None  # hält die Einzel-Instanz-Sperre, solange das Programm läuft


def _try_lock():
    global _lock
    if sys.platform.startswith("win"):
        import ctypes
        k = ctypes.windll.kernel32
        h = k.CreateMutexW(None, False, "Local\\AufgabenLoeserOverlay")
        if h and k.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            k.CloseHandle(h)
            return False
        _lock = h
        return True
    import fcntl
    f = open(os.path.join(os.path.expanduser("~"), ".aufgaben_loeser.lock"), "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    _lock = f
    return True


def acquire_lock(wait_seconds=0.0):
    end = time.time() + wait_seconds
    while True:
        if _try_lock():
            return True
        if time.time() >= end:
            return False
        time.sleep(0.3)


def restart(extra_args=("--no-update",)):
    """Neue Instanz starten (sie wartet, bis diese beendet ist)."""
    kwargs = {}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen([sys.executable, os.path.join(APP_DIR, "launcher.py"), "--restart", *extra_args],
                     cwd=APP_DIR, **kwargs)


def log_error(where):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} {where}\n{traceback.format_exc()}\n")
    except OSError:
        pass


def main():
    args = sys.argv[1:]
    if "--settings" in args:
        try:
            import settings_ui
            settings_ui.main_standalone()
        except Exception:  # noqa: BLE001
            log_error("Einstellungsfenster")
            raise
        return

    if not acquire_lock(8.0 if "--restart" in args else 0.0):
        return  # läuft schon

    import core
    cfg = core.load_config()
    if cfg.get("auto_update", True) and "--no-update" not in args:
        try:
            import updater
            info = updater.check(timeout=4)
            if info and updater.apply(info):
                restart()
                return
        except Exception:  # noqa: BLE001  offline o. ä. -> einfach normal starten
            log_error("Update-Prüfung")

    if sys.platform == "darwin":
        import overlay_mac as overlay
    else:
        import overlay_win as overlay
    overlay.main()


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        log_error("Absturz")
        raise
