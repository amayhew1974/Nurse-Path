"""Step 4: an interactive, self-contained HTML dashboard (works offline, opens in any browser)."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

from . import theme
from .analysis import Analysis
from .config import ReportConfig
from .formatting import full, short, signed_pct

PLOT_CONFIG = {"displaylogo": False, "responsive": True,
               "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"]}


def _d3_format(fmt: str, agg: str = "sum") -> str:
    if fmt == "currency":
        return "$,.2f" if agg == "mean" else "$,.0f"
    if fmt == "percent":
        return ".1%"
    if fmt == "decimal":
        return ",.2f"
    return ",.0f"


def _axis_format(fmt: str) -> str:
    return {"currency": "$~s", "percent": ".0%", "decimal": ",.1f"}.get(fmt, "~s")


def _base_layout(title: str, height: int) -> dict:
    return dict(
        title=dict(text=title, x=0, xanchor="left", font=dict(size=15, color=theme.INK)),
        height=height,
        margin=dict(l=8, r=16, t=48, b=8),
        paper_bgcolor=theme.SURFACE,
        plot_bgcolor=theme.SURFACE,
        font=dict(family="system-ui, -apple-system, 'Segoe UI', sans-serif", size=12, color=theme.INK_2),
        hoverlabel=dict(bgcolor="white", bordercolor=theme.AXIS, font=dict(color=theme.INK)),
        showlegend=False,
        autosize=True,
    )


def trend_figure(a: Analysis) -> go.Figure | None:
    t = a.trend
    if t is None or t.empty:
        return None
    fig = go.Figure()
    buttons = []
    n = len(a.measures)
    for i, m in enumerate(a.measures):
        visible = i == 0
        complete = t[~t["partial"]]
        fig.add_trace(go.Scatter(
            x=complete["label"], y=complete[m.key], mode="lines+markers", name=m.label, visible=visible,
            line=dict(color=theme.PRIMARY, width=2), marker=dict(size=7, color=theme.PRIMARY,
                                                               line=dict(width=2, color=theme.SURFACE)),
            hovertemplate=f"%{{x}}<br><b>%{{y:{_d3_format(m.format, m.agg)}}}</b><extra>{m.label}</extra>",
        ))
        # The incomplete latest period is drawn dashed so nobody reads it as a real drop.
        if a.partial_last_period and len(t) >= 2:
            tail = t.iloc[-2:]
            fig.add_trace(go.Scatter(
                x=tail["label"], y=tail[m.key], mode="lines+markers", name=f"{m.label} (partial)",
                visible=visible, line=dict(color=theme.PRIMARY, width=2, dash="dot"),
                marker=dict(size=7, color=theme.SURFACE, line=dict(width=2, color=theme.PRIMARY)),
                hovertemplate=f"%{{x}} (partial)<br><b>%{{y:{_d3_format(m.format, m.agg)}}}</b><extra></extra>",
            ))
    per = 2 if a.partial_last_period and len(t) >= 2 else 1
    for i, m in enumerate(a.measures):
        vis = [False] * (n * per)
        for k in range(per):
            vis[i * per + k] = True
        buttons.append(dict(label=m.label, method="update",
                            args=[{"visible": vis},
                                  {"yaxis.tickformat": _axis_format(m.format),
                                   "title.text": f"{m.label} by {a.time_grain}"}]))
    layout = _base_layout(f"{a.primary.label} by {a.time_grain}", 380)
    layout.update(
        hovermode="x",
        xaxis=dict(showgrid=False, linecolor=theme.AXIS, ticks="", showspikes=True, spikemode="across",
                   spikecolor=theme.AXIS, spikethickness=1, spikedash="solid"),
        yaxis=dict(gridcolor=theme.GRID, zeroline=False, tickformat=_axis_format(a.primary.format), rangemode="tozero"),
    )
    if n > 1:
        layout["updatemenus"] = [dict(type="buttons", direction="right", x=1, xanchor="right", y=1.18, yanchor="top",
                                      buttons=buttons, showactive=True, bgcolor="#f1f3f6",
                                      bordercolor=theme.GRID, font=dict(size=11, color=theme.INK))]
    fig.update_layout(**layout)
    return fig


def breakdown_figure(a: Analysis, dim: str) -> go.Figure:
    b = a.breakdowns[dim]
    m = a.primary
    names = b[dim].astype(str).tolist()
    values = b[m.key].tolist()
    colors = [theme.OTHER if nme == "Other" else theme.PRIMARY for nme in names]
    custom = [[f"{s * 100:.1f}% of total"] for s in b["share"]] if "share" in b.columns else [[""] for _ in names]
    fig = go.Figure(go.Bar(
        x=values, y=names, orientation="h", marker=dict(color=colors, line=dict(width=0)),
        text=[short(v, m.format) for v in values], textposition="outside", cliponaxis=False,
        textfont=dict(color=theme.INK, size=12), customdata=custom,
        hovertemplate=f"%{{y}}<br><b>%{{x:{_d3_format(m.format, m.agg)}}}</b><br>%{{customdata[0]}}<extra></extra>",
    ))
    layout = _base_layout(f"{m.label} by {dim.replace('_', ' ')}", 90 + 38 * len(names))
    layout.update(
        bargap=0.35,
        barcornerradius=4,
        xaxis=dict(visible=False, range=[0, max([v for v in values if v == v] + [m.target or 0, 1e-9]) * 1.18]),
        yaxis=dict(autorange="reversed", ticks="", showgrid=False, linecolor=theme.AXIS,
                   tickfont=dict(color=theme.INK, size=12)),
    )
    fig.update_layout(**layout)
    if m.target is not None:
        fig.add_vline(x=m.target, line=dict(color=theme.INK_2, width=1.5, dash="dash"),
                      annotation_text=f"Target {short(m.target, m.format)}", annotation_position="top",
                      annotation_font=dict(size=11, color=theme.INK_2))
    return fig


def _div(fig: go.Figure) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG, default_width="100%")


CSS = f"""
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: {theme.PAGE}; color: {theme.INK};
  font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }}
header {{ background: {theme.ACCENT_DARK}; color: white; padding: 28px 40px 24px; }}
header h1 {{ margin: 0 0 6px; font-size: 26px; font-weight: 650; }}
header p {{ margin: 0; opacity: .85; font-size: 14px; }}
main {{ max-width: 1280px; margin: 0 auto; padding: 24px 40px 48px; }}
.tiles {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 20px; }}
.tile {{ background: {theme.SURFACE}; border: 1px solid rgba(11,11,11,.08); border-radius: 10px; padding: 16px 18px; }}
.tile .label {{ font-size: 12px; font-weight: 600; letter-spacing: .04em; text-transform: uppercase; color: {theme.INK_2}; }}
.tile .value {{ font-size: 30px; font-weight: 650; margin: 6px 0 4px; color: {theme.INK}; }}
.tile .delta {{ font-size: 13px; color: {theme.INK_2}; }}
.tile .delta.up {{ color: {theme.GOOD}; }} .tile .delta.down {{ color: {theme.BAD}; }}
.card {{ background: {theme.SURFACE}; border: 1px solid rgba(11,11,11,.08); border-radius: 10px; padding: 12px 16px; margin-bottom: 20px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(460px, 1fr)); gap: 20px; }}
.grid .card {{ margin-bottom: 0; }}
h2 {{ font-size: 17px; margin: 28px 0 12px; }}
.findings li {{ margin: 0 0 10px; line-height: 1.45; }}
.findings b {{ color: {theme.INK}; }}
.note {{ color: {theme.INK_2}; font-size: 13px; }}
table {{ border-collapse: collapse; width: 100%; font-size: 13px; font-variant-numeric: tabular-nums; }}
th, td {{ text-align: left; padding: 6px 10px; border-bottom: 1px solid {theme.GRID}; }}
th {{ color: {theme.INK_2}; font-weight: 600; }}
td.num, th.num {{ text-align: right; }}
details {{ margin-top: 8px; }} summary {{ cursor: pointer; font-weight: 600; padding: 6px 0; }}
footer {{ color: {theme.INK_2}; font-size: 12px; text-align: center; padding: 16px; }}
"""


def _table(headers: list[str], rows: list[list[str]], numeric_from: int = 1) -> str:
    th = "".join(f'<th class="{"num" if i >= numeric_from else ""}">{html.escape(h)}</th>' for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td class="{"num" if i >= numeric_from else ""}">{html.escape(str(v))}</td>'
                         for i, v in enumerate(r)) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>"


def build_dashboard(cfg: ReportConfig, a: Analysis, path: Path, log_rows: list[list[str]] | None = None) -> Path:
    e = html.escape
    tiles = []
    for k in a.kpis:
        delta = ""
        if k.change is not None:
            better = (k.change > 0) == k.higher_is_better
            cls = "" if not k.change else ("up" if better else "down")
            arrow = "▲" if k.change > 0 else "▼" if k.change < 0 else "●"
            delta = f'<div class="delta {cls}">{arrow} {signed_pct(k.change)} vs prior {a.time_grain}</div>'
        else:
            delta = f'<div class="delta">{e(k.note)}</div>'
        if k.target is not None:
            side = "≥" if k.higher_is_better else "≤"
            delta += f'<div class="delta">{e(k.note)} · target {side} {e(short(k.target, k.format))}</div>'
        tiles.append(f'<div class="tile"><div class="label">{e(k.label)}</div>'
                     f'<div class="value" title="{e(full(k.value, k.format))}">{e(short(k.value, k.format))}</div>{delta}</div>')

    charts = []
    tf = trend_figure(a)
    if tf is not None:
        note = (f'<p class="note">The dotted segment is {e(a.trend.iloc[-1]["label"])}, which is not complete yet.</p>'
                if a.partial_last_period else "")
        charts.append(f'<div class="card">{_div(tf)}{note}</div>')
    breakdown_cards = [f'<div class="card">{_div(breakdown_figure(a, d))}</div>' for d in a.breakdowns]

    findings = "".join(f"<li><b>{e(f.headline)}.</b> {e(f.detail)}</li>" for f in a.findings)
    recs = "".join(f"<li>{e(r)}</li>" for r in a.recommendations)
    ai_note = ('<p class="note">Summary and recommendations written with Claude from the computed figures. '
               'Check them before sharing.</p>' if a.narrative_source == "claude" else "")

    # Table view of every chart, for screen readers, printing and exact numbers.
    tables = []
    m0 = a.primary
    if a.trend is not None:
        rows = [[t["label"] + (" (partial)" if t["partial"] else "")] + [full(t[m.key], m.format) for m in a.measures]
                for _, t in a.trend.iterrows()]
        tables.append(f"<details><summary>By {e(a.time_grain)}</summary>"
                      f"{_table(['Period'] + [m.label for m in a.measures], rows)}</details>")
    for d, b in a.breakdowns.items():
        rows = [[r[d], full(r[m0.key], m0.format)] + ([f"{r['share'] * 100:.1f}%"] if "share" in b.columns else [])
                for _, r in b.iterrows()]
        heads = [d.replace("_", " ").title(), m0.label] + (["Share"] if "share" in b.columns else [])
        tables.append(f"<details><summary>{e(m0.label)} by {e(d.replace('_', ' '))}</summary>{_table(heads, rows)}</details>")
    if log_rows:
        tables.append(f"<details><summary>Cleaning log</summary>"
                      f"{_table(['Step', 'Column', 'Rows affected', 'Detail'], log_rows, numeric_from=2)}</details>")

    sub = e(cfg.subtitle)
    if a.date_range:
        sub += f" · {a.date_range[0]:%d %b %Y} to {a.date_range[1]:%d %b %Y}"
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(cfg.name)}: Dashboard</title>
<style>{CSS}</style>
<script>{get_plotlyjs()}</script>
</head><body>
<header><h1>{e(cfg.name)}</h1><p>{sub}</p></header>
<main>
<section class="tiles" aria-label="Key figures">{''.join(tiles)}</section>
{''.join(charts)}
<div class="grid">{''.join(breakdown_cards)}</div>
<div class="grid">
<section class="card findings"><h2>Key findings</h2><ul>{findings}</ul>{ai_note}</section>
<section class="card findings"><h2>Recommended next steps</h2><ul>{recs}</ul></section>
</div>
<section class="card"><h2>Data tables</h2>{''.join(tables)}</section>
</main>
<footer>Generated {datetime.now():%d %b %Y %H:%M} by Data Analyzer · {a.quality['rows_out']:,} rows analysed
 · Hover over any chart for exact values</footer>
<script>
// Charts are drawn before the grid has its final width; fit each one to its card.
window.addEventListener("load", () =>
  document.querySelectorAll(".js-plotly-plot").forEach(el => Plotly.Plots.resize(el)));
</script>
</body></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path
