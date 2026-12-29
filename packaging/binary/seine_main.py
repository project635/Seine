"""PyInstaller entry shim.

PyInstaller needs a real script as the entrypoint; the package itself uses
relative imports, so we import and call main() from here.
"""
import sys

from seine.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
