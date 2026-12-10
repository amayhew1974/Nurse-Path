"""Step 3 (thinking part): totals, trends, breakdowns and plain-English findings."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .clean import CleanResult
from .config import AnalysisSettings, Measure
from .formatting import pct_change, short, signed_pct

PERIOD_FREQ = {"day": "D", "week": "W", "month": "M", "quarter": "Q", "year": "Y"}
# How many periods make up a "recent window" when comparing recent vs earlier results.
WINDOW = {"day": 7, "week": 4, "month": 3, "quarter": 1, "year": 1}
PERIODS_PER_YEAR = {"day": 365, "week": 52, "month": 12, "quarter": 4, "year": 1}
PERIOD_COLUMN = "period"


@dataclass
class KPI:
    label: str
    value: float
    format: str
    note: str = ""
    change: float | None = None  # fractional change vs the previous period, if known


@dataclass
class Finding:
    headline: str
    detail: str
    kind: str  # trend | mix | mover | quality
    chart: str | None = None  # "trend" or a dimension name


@dataclass
class Analysis:
    measures: list[Measure]
    kpis: list[KPI]
    trend: pd.DataFrame | None
    breakdowns: dict[str, pd.DataFrame]
    findings: list[Finding]
    recommendations: list[str]
    quality: dict[str, object]
    date_range: tuple[pd.Timestamp, pd.Timestamp] | None = None
    partial_last_period: bool = False
    time_grain: str = "month"
    narrative_source: str = "rules"
    executive_summary: list[str] = field(default_factory=list)

    @property
    def primary(self) -> Measure:
        return self.measures[0]


def period_label(p: pd.Period, grain: str) -> str:
    if grain == "month":
        return p.strftime("%b %Y")
    if grain == "quarter":
        return f"Q{p.quarter} {p.year}"
    if grain == "year":
        return str(p.year)
    if grain == "week":
        return "Wk of " + p.start_time.strftime("%d %b %Y")
    return p.start_time.strftime("%d %b %Y")


def add_period_column(df: pd.DataFrame, settings: AnalysisSettings) -> pd.DataFrame:
    """Add a text period key (e.g. '2026-03') used by charts and Excel SUMIFS formulas."""
    if not settings.date_column or settings.date_column not in df.columns:
        return df
    out = df.copy()
    periods = out[settings.date_column].dt.to_period(PERIOD_FREQ[settings.time_grain])
    out[PERIOD_COLUMN] = periods.astype("string")
    return out


def _agg(series: pd.Series, how: str) -> float:
    if how == "count":
        return float(series.notna().sum())
    if how == "mean":
        return float(series.mean()) if series.notna().any() else float("nan")
    return float(series.sum())


def _group(df: pd.DataFrame, key: str | pd.Series, m: Measure) -> pd.Series:
    g = df.groupby(key, observed=True)[m.column]
    return {"count": g.count, "mean": g.mean}.get(m.agg, g.sum)().astype(float)


def _trend(df: pd.DataFrame, s: AnalysisSettings) -> tuple[pd.DataFrame | None, bool]:
    if not s.date_column or s.date_column not in df.columns:
        return None, False
    dated = df[df[s.date_column].notna()]
    if dated.empty:
        return None, False
    periods = dated[s.date_column].dt.to_period(PERIOD_FREQ[s.time_grain])
    full_range = pd.period_range(periods.min(), periods.max(), freq=PERIOD_FREQ[s.time_grain])
    out = pd.DataFrame({"period_obj": full_range})
    out[PERIOD_COLUMN] = out["period_obj"].astype(str)
    out["label"] = [period_label(p, s.time_grain) for p in full_range]
    for m in s.measures:
        vals = _group(dated, periods, m)
        out[m.key] = out["period_obj"].map(vals).fillna(0.0 if m.agg != "mean" else float("nan"))
    last = full_range[-1]
    data_end = dated[s.date_column].max()
    period_len = last.end_time - last.start_time
    # The latest period is incomplete if it hasn't ended yet, or the data stops well before its end.
    partial = last.end_time > pd.Timestamp.now() or (last.end_time - data_end) > period_len * 0.1
    out["partial"] = False
    out.loc[out.index[-1], "partial"] = bool(partial)
    return out, bool(partial)


def _breakdown(df: pd.DataFrame, dim: str, m: Measure, top_n: int) -> pd.DataFrame:
    vals = _group(df, df[dim].astype("string").fillna("(blank)"), m).sort_values(ascending=False)
    if m.agg != "mean" and len(vals) > top_n:
        other = vals.iloc[top_n - 1:].sum()
        vals = pd.concat([vals.iloc[: top_n - 1], pd.Series({"Other": other})])
    elif len(vals) > top_n:
        vals = vals.iloc[:top_n]
    out = vals.rename_axis(dim).reset_index(name=m.key)
    if m.agg != "mean":
        total = out[m.key].sum()
        out["share"] = out[m.key] / total if total else 0.0
    return out


def analyze(cleaned: CleanResult, s: AnalysisSettings) -> Analysis:
    df = cleaned.data
    for m in s.measures:
        if m.column not in df.columns:
            raise ValueError(f"Measure column '{m.column}' isn't in the cleaned data. "
                             f"Available columns: {', '.join(df.columns)}")
    dims = [d for d in s.dimensions if d in df.columns]
    m0 = s.measures[0]

    trend, partial = _trend(df, s)
    breakdowns = {d: _breakdown(df, d, m0, s.top_n) for d in dims}

    date_range = None
    if s.date_column and s.date_column in df.columns and df[s.date_column].notna().any():
        date_range = (df[s.date_column].min(), df[s.date_column].max())

    # Latest complete period vs the one before it.
    complete = trend[~trend["partial"]] if trend is not None else None
    kpis: list[KPI] = []
    period_change: dict[str, float | None] = {}
    if complete is not None and len(complete) >= 2:
        last, prev = complete.iloc[-1], complete.iloc[-2]
        for m in s.measures:
            period_change[m.key] = pct_change(last[m.key], prev[m.key])

    for m in s.measures:
        kpis.append(KPI(m.label, _agg(df[m.column], m.agg), m.format,
                        note={"sum": "Total", "mean": "Average", "count": "Count"}[m.agg],
                        change=period_change.get(m.key)))
    kpis.append(KPI("Rows analysed", float(len(df)), "number", note="After cleaning"))

    findings: list[Finding] = []
    recs: list[str] = []
    grain = s.time_grain

    if complete is not None and len(complete) >= 2:
        last, prev = complete.iloc[-1], complete.iloc[-2]
        ch = period_change.get(m0.key)
        if ch is not None:
            direction = "rose" if ch > 0 else "fell" if ch < 0 else "was flat"
            findings.append(Finding(
                f"{m0.label} {direction} {signed_pct(ch).lstrip('+−')} in {last['label']}" if ch else
                f"{m0.label} was flat in {last['label']}",
                f"{m0.label} was {short(last[m0.key], m0.format)} in {last['label']}, compared with "
                f"{short(prev[m0.key], m0.format)} in {prev['label']} ({signed_pct(ch)}).",
                "trend", "trend"))
        per_year = PERIODS_PER_YEAR[grain]
        if grain != "year" and len(complete) > per_year:
            year_ago = complete.iloc[-1 - per_year]
            yoy = pct_change(last[m0.key], year_ago[m0.key])
            if yoy is not None:
                findings.append(Finding(
                    f"{signed_pct(yoy)} versus the same period last year",
                    f"{last['label']} {m0.label.lower()} of {short(last[m0.key], m0.format)} compares with "
                    f"{short(year_ago[m0.key], m0.format)} in {year_ago['label']}.",
                    "trend", "trend"))
        w = WINDOW[grain]
        if len(complete) >= 2 * w:
            recent = complete[m0.key].iloc[-w:].sum()
            earlier = complete[m0.key].iloc[-2 * w:-w].sum()
            mom = pct_change(recent, earlier)
            if mom is not None and m0.agg != "mean":
                if mom < -0.05:
                    recs.append(f"Investigate the {abs(mom) * 100:.0f}% drop in {m0.label.lower()} over the last "
                                f"{w} {grain}{'s' if w > 1 else ''} and confirm whether it is seasonal or structural.")
                elif mom > 0.05:
                    recs.append(f"Identify what drove the {mom * 100:.0f}% rise in {m0.label.lower()} over the last "
                                f"{w} {grain}{'s' if w > 1 else ''} so it can be repeated.")
        best = complete.loc[complete[m0.key].idxmax()]
        findings.append(Finding(
            f"Best {grain}: {best['label']}",
            f"The highest {m0.label.lower()} in the period was {short(best[m0.key], m0.format)} in {best['label']}.",
            "trend", "trend"))

    if m0.agg == "mean":
        for d in dims:
            b = breakdowns[d]
            if len(b) < 2:
                continue
            top, low = b.iloc[0], b.iloc[-1]
            label = d.replace("_", " ")
            findings.append(Finding(
                f"{top[d]} has the highest {m0.label.lower()} by {label}",
                f"{top[d]} averages {short(top[m0.key], m0.format)}, compared with {short(low[m0.key], m0.format)} "
                f"for {low[d]}.", "mix", d))
    if m0.agg != "mean":
        for d in dims:
            b = breakdowns[d]
            if b.empty:
                continue
            top = b.iloc[0]
            label = d.replace("_", " ")
            findings.append(Finding(
                f"{top[d]} leads {label} with {top['share'] * 100:.0f}% of {m0.label.lower()}",
                f"{top[d]} contributed {short(top[m0.key], m0.format)}"
                + (f", ahead of {b.iloc[1][d]} at {short(b.iloc[1][m0.key], m0.format)}" if len(b) > 1 else "")
                + ".",
                "mix", d))
            if top["share"] > 0.5 and len(b) > 1:
                recs.append(f"Reduce reliance on {top[d]}: it accounts for {top['share'] * 100:.0f}% of "
                            f"{m0.label.lower()} by {label}.")

    # Biggest movers per dimension: recent window vs the one before.
    if trend is not None and complete is not None and m0.agg != "mean":
        w = WINDOW[grain]
        keys = list(complete[PERIOD_COLUMN])
        if len(keys) >= 2 * w and PERIOD_COLUMN in df.columns:
            recent_keys, earlier_keys = keys[-w:], keys[-2 * w:-w]
            movers = []
            for d in dims:
                dd = df.assign(_k=df[d].astype("string").fillna("(blank)"))
                r = _group(dd[dd[PERIOD_COLUMN].isin(recent_keys)], "_k", m0)
                e = _group(dd[dd[PERIOD_COLUMN].isin(earlier_keys)], "_k", m0)
                both = pd.concat([r.rename("recent"), e.rename("earlier")], axis=1).fillna(0)
                both = both[both["earlier"] > 0]
                if both.empty:
                    continue
                both["delta"] = both["recent"] - both["earlier"]
                both["pct"] = both["delta"] / both["earlier"]
                # Only call out members large enough to matter (≥5% of the window's total).
                both = both[both["earlier"] >= 0.05 * both["earlier"].sum()]
                for name, row in both.iterrows():
                    movers.append((d, name, row))
            if movers:
                span = f"the last {w} {grain}s" if w > 1 else f"the latest {grain}"
                up = max(movers, key=lambda x: x[2]["pct"])
                down = min(movers, key=lambda x: x[2]["pct"])
                if up[2]["pct"] > 0.05:
                    findings.append(Finding(
                        f"Fastest growth: {up[1]} ({up[0].replace('_', ' ')}) {signed_pct(up[2]['pct'])}",
                        f"{up[1]} grew from {short(up[2]['earlier'], m0.format)} to {short(up[2]['recent'], m0.format)} "
                        f"in {span} compared with the {w} before.",
                        "mover", up[0]))
                    recs.append(f"Put more investment behind {up[1]} ({up[0].replace('_', ' ')}), the fastest-growing "
                                f"group ({signed_pct(up[2]['pct'])}).")
                if down[2]["pct"] < -0.05:
                    findings.append(Finding(
                        f"Biggest decline: {down[1]} ({down[0].replace('_', ' ')}) {signed_pct(down[2]['pct'])}",
                        f"{down[1]} fell from {short(down[2]['earlier'], m0.format)} to "
                        f"{short(down[2]['recent'], m0.format)} in {span} compared with the {w} before.",
                        "mover", down[0]))
                    recs.append(f"Review {down[1]} ({down[0].replace('_', ' ')}): it declined "
                                f"{abs(down[2]['pct']) * 100:.0f}% and needs a recovery plan or a decision to deprioritise.")

    removed = cleaned.rows_in - cleaned.rows_out
    quality = {
        "rows_in": cleaned.rows_in,
        "rows_out": cleaned.rows_out,
        "rows_removed": removed,
        "pct_removed": removed / cleaned.rows_in if cleaned.rows_in else 0.0,
        "outliers": cleaned.outlier_rows,
        "steps": len([e for e in cleaned.log if e.rows_affected and e.step != "Summary"]),
    }
    findings.append(Finding(
        f"{cleaned.rows_out:,} clean rows from {cleaned.rows_in:,} raw rows",
        f"Cleaning removed {removed:,} rows ({quality['pct_removed'] * 100:.1f}%) and found "
        f"{cleaned.outlier_rows:,} outlier(s); see the Cleaning Log sheet for every change.",
        "quality"))
    if quality["pct_removed"] > 0.02 or cleaned.outlier_rows:
        recs.append("Fix data quality at the source: duplicates, blanks and unreadable values were removed "
                    "or flagged during cleaning (see the Cleaning Log).")
    if partial:
        recs.append(f"Re-run this report after {trend.iloc[-1]['label']} closes; the latest {grain} is incomplete "
                    "and is excluded from period comparisons.")
    if not recs:
        recs.append("Results are stable; keep monitoring with this report on a regular schedule.")

    analysis = Analysis(
        measures=list(s.measures), kpis=kpis, trend=trend, breakdowns=breakdowns,
        findings=findings, recommendations=recs, quality=quality, date_range=date_range,
        partial_last_period=partial, time_grain=grain,
    )
    analysis.executive_summary = [f.headline for f in findings if f.kind != "quality"][:5]
    return analysis
