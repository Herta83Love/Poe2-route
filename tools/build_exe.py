"""Build the standalone overlay with PyInstaller.

    pip install -r requirements-build.txt
    python tools/build_exe.py

Output (on Windows): dist/PoE2LevelingOverlay/
    PoE2LevelingOverlay.exe   single-file executable with data bundled
    data/                     editable copy; if present it overrides the bundled data
    samples/                  logs for --replay
    README.md, CREDITS.md
and dist/PoE2LevelingOverlay.zip containing the same folder.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "PoE2LevelingOverlay"


def main() -> int:
    os.chdir(ROOT)
    check = subprocess.run([sys.executable, "-m", "poe2_overlay", "--validate"])
    if check.returncode != 0:
        print("route data is invalid; fix it before building", file=sys.stderr)
        return check.returncode

    work, dist = os.path.join("build", "pyinstaller"), os.path.join("dist", NAME)
    shutil.rmtree(dist, ignore_errors=True)
    cmd = [
        sys.executable, "-m", "PyInstaller", os.path.join(ROOT, "run_overlay.py"),
        "--name", NAME,
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--add-data", f"{os.path.join(ROOT, 'data')}{os.pathsep}data",
        "--distpath", dist,
        "--workpath", work,
        "--specpath", work,
        # Qt modules the overlay never imports; keeps the exe smaller.
        "--exclude-module", "PySide6.QtNetwork",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtMultimedia",
        "--exclude-module", "PySide6.QtPdf",
        "--exclude-module", "tkinter",
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)

    shutil.copytree("data", os.path.join(dist, "data"))
    shutil.copytree("samples", os.path.join(dist, "samples"))
    for fn in ("README.md", "CREDITS.md", "MARKET.md"):
        shutil.copy(fn, dist)
    archive = shutil.make_archive(os.path.join("dist", NAME), "zip", "dist", NAME)
    print(f"built {dist} and {archive}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
