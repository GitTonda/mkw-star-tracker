"""Entry point for the frozen Windows app (PyInstaller can't run a package's __main__ directly)."""
import sys

from mkw_star_tracker.__main__ import main

sys.exit(main())
