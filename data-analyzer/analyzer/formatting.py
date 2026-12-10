"""Number formatting shared by Excel, the HTML dashboard and the slides."""

from __future__ import annotations

import math

EXCEL_FORMATS = {
    "currency": '"$"#,##0',
    "number": "#,##0",
    "decimal": "#,##0.00",
    "percent": "0.0%",
}


def short(value: float | None, fmt: str = "number") -> str:
    """Compact form for tiles and headlines: $1.2M, 34.5K, 12.3%."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if fmt == "percent":
        return f"{value * 100:.1f}%"
    if fmt == "decimal":
        return f"{value:,.2f}"
    sign = "-" if value < 0 else ""
    v = abs(value)
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if v >= limit:
            text = f"{v / limit:.1f}".rstrip("0").rstrip(".") + suffix
            break
    else:
        text = f"{v:,.0f}" if v >= 100 or float(v).is_integer() else f"{v:,.2f}"
    return f"{sign}${text}" if fmt == "currency" else f"{sign}{text}"


def full(value: float | None, fmt: str = "number") -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if fmt == "percent":
        return f"{value * 100:.1f}%"
    if fmt == "currency":
        return f"${value:,.0f}"
    if fmt == "decimal":
        return f"{value:,.2f}"
    return f"{value:,.0f}" if float(value).is_integer() or abs(value) >= 100 else f"{value:,.2f}"


def pct_change(new: float, old: float) -> float | None:
    if old in (0, None) or new is None:
        return None
    return (new - old) / abs(old)


def signed_pct(change: float | None) -> str:
    if change is None:
        return "n/a"
    return f"{'+' if change >= 0 else '−'}{abs(change) * 100:.1f}%"
