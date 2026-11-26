"""Baut die Installer nach dist/:
  Aufgaben-Loeser-Setup-<version>.exe   (Windows, braucht Inno Setup 6)
  Aufgaben-Loeser-Mac-<version>.zip     (macOS, Installieren.command + Programm)

  python tools/build.py           beide
  python tools/build.py --mac     nur Mac-Zip
  python tools/build.py --win     nur Windows-Installer
"""

import os
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "app")
DIST = os.path.join(ROOT, "dist")


def version():
    src = open(os.path.join(APP, "version.py"), encoding="utf-8").read()
    return re.search(r'VERSION\s*=\s*"([^"]+)"', src).group(1)


def app_files():
    for name in sorted(os.listdir(APP)):
        if name.endswith((".py", ".txt", ".png", ".ico")):
            yield name


def lf(data):
    return data.replace(b"\r\n", b"\n")


def build_mac(ver):
    out = os.path.join(DIST, f"Aufgaben-Loeser-Mac-{ver}.zip")
    base = "Aufgaben-Loeser-Mac"
    mac = os.path.join(ROOT, "installer", "mac")

    def add(z, src, arc, mode=0o644, text=False):
        data = open(src, "rb").read()
        if text:
            data = lf(data)
        info = zipfile.ZipInfo(f"{base}/{arc}", date_time=(2026, 1, 1, 0, 0, 0))
        info.external_attr = (0o100000 | mode) << 16  # Unix-Rechte (ausführbar für .command)
        info.create_system = 3  # Unix, damit macOS die Rechte übernimmt
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, data)

    with zipfile.ZipFile(out, "w") as z:
        add(z, os.path.join(mac, "Installieren.command"), "Installieren.command", 0o755, text=True)
        add(z, os.path.join(mac, "Deinstallieren.command"), "Deinstallieren.command", 0o755, text=True)
        add(z, os.path.join(mac, "LIESMICH.txt"), "LIESMICH.txt", text=True)
        add(z, os.path.join(mac, "icon.icns"), "icon.icns")
        for name in app_files():
            add(z, os.path.join(APP, name), f"app/{name}", text=name.endswith((".py", ".txt")))
    print("Mac:", out)
    return out


def find_iscc():
    for p in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"),
              os.path.expandvars(r"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"),
              os.path.expandvars(r"%ProgramFiles%\Inno Setup 6\ISCC.exe")):
        if os.path.exists(p):
            return p
    return shutil.which("iscc")


def build_win(ver):
    iscc = find_iscc()
    if not iscc:
        sys.exit("Inno Setup 6 fehlt (winget install JRSoftware.InnoSetup)")
    win = os.path.join(ROOT, "installer", "windows")
    # Inno Setup und PowerShell 5 brauchen UTF-8 mit BOM, sonst werden Umlaute falsch angezeigt
    for name in ("setup.iss", "setup_env.ps1"):
        p = os.path.join(win, name)
        text = open(p, encoding="utf-8-sig").read()
        open(p, "w", encoding="utf-8-sig", newline="\r\n").write(text.replace("\r\n", "\n"))
    subprocess.run([iscc, "/Q", f"/DAppVersion={ver}", os.path.join(win, "setup.iss")], check=True)
    out = os.path.join(DIST, f"Aufgaben-Loeser-Setup-{ver}.exe")
    print("Windows:", out)
    return out


def main():
    os.makedirs(DIST, exist_ok=True)
    ver = version()
    want_mac = "--win" not in sys.argv
    want_win = "--mac" not in sys.argv and sys.platform.startswith("win")
    outs = []
    if want_mac:
        outs.append(build_mac(ver))
    if want_win:
        outs.append(build_win(ver))
    return outs


if __name__ == "__main__":
    main()
