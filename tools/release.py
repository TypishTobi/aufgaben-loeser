"""Neue Version veröffentlichen.

  python tools/release.py 1.0.1 "Was ist neu"

1. trägt die Version in app/version.py ein
2. baut beide Installer (tools/build.py)
3. Commit + Tag v<version> + Push
4. legt das GitHub-Release mit den Installern an (gh CLI)

Installierte Programme finden das Release beim nächsten Start (oder per „Nach Updates suchen“).
"""

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build  # noqa: E402


def run(*cmd):
    print("$", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def main():
    if len(sys.argv) < 2 or not re.fullmatch(r"\d+\.\d+\.\d+", sys.argv[1]):
        sys.exit('Aufruf: python tools/release.py 1.2.3 "Was ist neu"')
    ver = sys.argv[1]
    notes = sys.argv[2] if len(sys.argv) > 2 else f"Version {ver}"
    vfile = os.path.join(ROOT, "app", "version.py")
    src = open(vfile, encoding="utf-8").read()
    open(vfile, "w", encoding="utf-8", newline="\n").write(
        re.sub(r'VERSION\s*=\s*"[^"]+"', f'VERSION = "{ver}"', src))
    outs = build.main()
    run("git", "add", "-A")
    run("git", "commit", "-m", f"Version {ver}")
    run("git", "tag", f"v{ver}")
    run("git", "push", "origin", "HEAD", "--tags")
    run("gh", "release", "create", f"v{ver}", *outs, "--title", f"Aufgaben-Löser {ver}", "--notes", notes)


if __name__ == "__main__":
    main()
