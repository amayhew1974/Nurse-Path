"""One colour system for Excel, the HTML dashboard and the slides.

Categorical colours are assigned in this fixed order (never cycled) and were checked
for colour-blind separation. Swap these hex values to apply your own brand.
"""

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
PRIMARY = SERIES[0]
OTHER = "#a3a3a3"  # used for the "Other" bucket so it never looks like a real group

INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SURFACE = "#ffffff"
PAGE = "#f6f7f9"
GOOD = "#006c10"
BAD = "#b3261e"
ACCENT_DARK = "#0e3d7e"  # title bars and headers
ACCENT_LIGHT = "#cce3fd"

FONT = "Segoe UI"


def hex6(color: str) -> str:
    """'#257de0' → '257DE0' (the form openpyxl and python-pptx expect)."""
    return color.lstrip("#").upper()
