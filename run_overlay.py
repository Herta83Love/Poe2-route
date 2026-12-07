"""PyInstaller entry point (equivalent to `python -m poe2_overlay`)."""

import sys

from poe2_overlay.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
