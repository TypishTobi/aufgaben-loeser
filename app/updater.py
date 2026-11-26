"""Updates aus den GitHub-Releases laden.

Ein Release enthält den Ordner app/ im Quellcode-Archiv. Beim Update werden die Dateien
aus app/ über die installierten kopiert; geänderte Abhängigkeiten werden per pip nachinstalliert.
Die Einstellungen (~/.aufgaben_loeser.json) werden nie angefasst.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

from version import REPO, VERSION

APP_DIR = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "aufgaben-loeser-updater", "Accept": "application/vnd.github+json"}


def _ver(tag):
    parts = []
    for p in tag.lstrip("vV").split("."):
        num = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(num) if num else 0)
    return tuple(parts + [0] * (3 - len(parts)))


def check(timeout=5):
    """-> dict(tag=..., zip=...) wenn eine neuere Version existiert, sonst None."""
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest", headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    tag = data.get("tag_name", "")
    if tag and _ver(tag) > _ver(VERSION):
        return {"tag": tag, "zip": data["zipball_url"]}
    return None


def _requirements_file():
    return os.path.join(APP_DIR, "requirements-mac.txt" if sys.platform == "darwin" else "requirements-win.txt")


def _hash(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def _venv_python():
    """Python der virtuellen Umgebung (für pip), auch wenn gerade pythonw läuft."""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-len("pythonw.exe")] + "python.exe"
    return exe


def apply(info, timeout=60):
    """Lädt das Release-Archiv und ersetzt die Dateien in app/. Gibt True zurück, wenn etwas geändert wurde."""
    req = urllib.request.Request(info["zip"], headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    req_before = _hash(_requirements_file())
    changed = False
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        with tempfile.TemporaryDirectory() as tmp:
            for name in z.namelist():
                parts = name.split("/", 1)  # erster Teil = <repo>-<commit>/
                if len(parts) < 2 or not parts[1].startswith("app/") or name.endswith("/"):
                    continue
                rel = parts[1][len("app/"):]
                if not rel or ".." in rel.split("/"):
                    continue
                target = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(name) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            if not os.path.exists(os.path.join(tmp, "version.py")):
                raise RuntimeError("Update-Archiv unvollständig")
            for root, _dirs, files in os.walk(tmp):
                for fn in files:
                    src = os.path.join(root, fn)
                    dst = os.path.join(APP_DIR, os.path.relpath(src, tmp))
                    if _hash(src) != _hash(dst):
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copy2(src, dst)
                        changed = True
    if _hash(_requirements_file()) != req_before:
        flags = 0x08000000 if sys.platform.startswith("win") else 0  # CREATE_NO_WINDOW
        subprocess.run([_venv_python(), "-m", "pip", "install", "-q", "-r", _requirements_file()],
                       check=False, creationflags=flags)
    return changed


if __name__ == "__main__":
    found = check()
    print(f"Installiert: {VERSION}, verfügbar: {found['tag'] if found else 'keine neuere'}")
