"""Delta: the one palette and type of the overlay and the stats page. webui/index.html
repeats these in its :root (tests/test_style.py keeps the two the same)."""

BG = "#0B0D10"
PLATE = "#14171C"
PLATE_2 = "#1C2027"
LINE = "#2A2F38"
INK = "#F4F5F7"
INK_2 = "#A7ADB8"
INK_3 = "#6C7380"
GOOD = "#2FBF5B"
TIGHT = "#F2B33D"
BAD = "#FF5A4F"
GOLD = "#F2C94C"
SILVER = "#C9CED6"
BRONZE = "#D08B5B"

TOKENS = {"bg": BG, "plate": PLATE, "plate-2": PLATE_2, "line": LINE, "ink": INK, "ink-2": INK_2, "ink-3": INK_3,
          "good": GOOD, "tight": TIGHT, "bad": BAD, "gold": GOLD, "silver": SILVER, "bronze": BRONZE}

# Bundled (see fonts.py), then system fallbacks Tk can find.
COND = ("Barlow Condensed", "Roboto Condensed", "Arial Narrow", "DejaVu Sans Condensed", "Segoe UI", "Helvetica")
SANS = ("Barlow", "Inter", "Segoe UI", "Noto Sans", "DejaVu Sans", "Helvetica")
