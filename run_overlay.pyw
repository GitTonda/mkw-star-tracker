# Double-click launcher for the Star Tracker app (Windows: .pyw runs without a console window).
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mkw_star_tracker.__main__ import lower_priority  # noqa: E402
from mkw_star_tracker.app import run  # noqa: E402

lower_priority()
run()
