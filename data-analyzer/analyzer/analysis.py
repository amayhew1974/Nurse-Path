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
MOVER_Z = 2.0  # how far (in standard deviations) a rate must move before a group is called out


@dataclass
class KPI:
    label: str
    value: float
    format: str
    note: str = ""
    change: float | None = None  # fractional change vs the previous period, if known
    higher_is_better: bool = True
    target: float | None = None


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


def _value(df: pd.DataFrame, m: Measure) -> float:
    """The measure over a whole set of rows."""
    col = df[m.column]
    if m.agg == "count":
        return float(col.notna().sum())
    if m.agg == "mean":
        return float(col.mean()) if col.notna().any() else float("nan")
    if m.agg == "rate":
        den = float(df[m.denominator].sum())
        return float(col.sum()) / den * m.per if den else float("nan")
    return float(col.sum())


def _group(df: pd.DataFrame, key: str | pd.Series, m: Measure) -> pd.Series:
    """The measure for each group."""
    if m.agg == "rate":
        g = df.groupby(key, observed=True)[[m.column, m.denominator]].sum()
        den = g[m.denominator].astype(float)
        return (g[m.column].astype(float) / den.where(den > 0) * m.per).astype(float)
    g = df.groupby(key, observed=True)[m.column]
    return {"count": g.count, "mean": g.mean}.get(m.agg, g.sum)().astype(float)


def _weight(df: pd.DataFrame, key: str | pd.Series, m: Measure) -> pd.Series:
    """How much data sits behind each group's figure (used to ignore tiny groups)."""
    if m.agg == "rate":
        return df.groupby(key, observed=True)[m.denominator].sum().astype(float)
    if m.agg == "mean":
        return df.groupby(key, observed=True)[m.column].count().astype(float)
    return _group(df, key, m).abs()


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
        out[m.key] = out["period_obj"].map(vals).fillna(0.0 if m.additive else float("nan"))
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
    if m.additive and len(vals) > top_n:
        other = vals.iloc[top_n - 1:].sum()
        vals = pd.concat([vals.iloc[: top_n - 1], pd.Series({"Other": other})])
    elif len(vals) > top_n:
        vals = vals.iloc[:top_n]  # highest first: the best groups, or the worst when lower is better
    out = vals.rename_axis(dim).reset_index(name=m.key)
    if m.additive:
        total = out[m.key].sum()
        out["share"] = out[m.key] / total if total else 0.0
    return out


def _plural(n: int, word: str) -> str:
    if n == 1:
        return f"1 {word}"
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return f"{n} {word[:-1]}ies"
    return f"{n} {word}s"


def analyze(cleaned: CleanResult, s: AnalysisSettings) -> Analysis:
    df = cleaned.data
    for m in s.measures:
        for c in m.columns:
            if c not in df.columns:
                raise ValueError(f"Column '{c}' (used by measure '{m.label}') isn't in the cleaned data. "
                                 f"Available columns: {', '.join(df.columns)}")
    dims = [d for d in s.dimensions if d in df.columns]
    m0 = s.measures[0]
    lbl0 = m0.label if m0.label[:2].isupper() else m0.label.lower()  # keep acronyms like CLABSI

    trend, partial = _trend(df, s)
    breakdowns = {d: _breakdown(df, d, m0, s.top_n) for d in dims}

    date_range = None
    if s.date_column and s.date_column in df.columns and df[s.date_column].notna().any():
        date_range = (df[s.date_column].min(), df[s.date_column].max())

    # Latest complete period vs the one before it.
    complete = trend[~trend["partial"]] if trend is not None else None
    period_change: dict[str, float | None] = {}
    if complete is not None and len(complete) >= 2:
        last, prev = complete.iloc[-1], complete.iloc[-2]
        for m in s.measures:
            period_change[m.key] = pct_change(last[m.key], prev[m.key])

    kpis = [KPI(m.label, _value(df, m), m.format, note=m.basis, change=period_change.get(m.key),
                higher_is_better=m.higher_is_better, target=m.target) for m in s.measures]
    kpis.append(KPI("Rows analysed", float(len(df)), "number", note="After cleaning"))

    findings: list[Finding] = []
    recs: list[str] = []
    grain = s.time_grain
    good_word = "improvement" if not m0.higher_is_better else "rise"

    if complete is not None and len(complete) >= 2:
        last, prev = complete.iloc[-1], complete.iloc[-2]
        ch = period_change.get(m0.key)
        if ch is not None:
            direction = "rose" if ch > 0 else "fell" if ch < 0 else "was flat"
            verdict = "" if not ch else (" (better)" if m0.is_better(ch) else " (worse)")
            findings.append(Finding(
                f"{m0.label} {direction} {signed_pct(ch).lstrip('+−')} in {last['label']}" if ch else
                f"{m0.label} was flat in {last['label']}",
                f"{m0.label} was {short(last[m0.key], m0.format)} in {last['label']}, compared with "
                f"{short(prev[m0.key], m0.format)} in {prev['label']} ({signed_pct(ch)}){verdict}.",
                "trend", "trend"))
        per_year = PERIODS_PER_YEAR[grain]
        if grain != "year" and len(complete) > per_year:
            year_ago = complete.iloc[-1 - per_year]
            yoy = pct_change(last[m0.key], year_ago[m0.key])
            if yoy is not None:
                findings.append(Finding(
                    f"{m0.label} {signed_pct(yoy)} versus {year_ago['label']}",
                    f"{last['label']} {lbl0} of {short(last[m0.key], m0.format)} compares with "
                    f"{short(year_ago[m0.key], m0.format)} in {year_ago['label']}.",
                    "trend", "trend"))
        w = WINDOW[grain]
        span_words = f"{w} {grain}{'s' if w > 1 else ''}"
        if len(complete) >= 2 * w:
            if m0.additive:
                recent, earlier = complete[m0.key].iloc[-w:].sum(), complete[m0.key].iloc[-2 * w:-w].sum()
            else:
                keys = list(complete[PERIOD_COLUMN])
                in_keys = lambda ks: df[df[PERIOD_COLUMN].isin(ks)] if PERIOD_COLUMN in df.columns else df.iloc[0:0]
                recent, earlier = _value(in_keys(keys[-w:]), m0), _value(in_keys(keys[-2 * w:-w]), m0)
            mom = pct_change(recent, earlier)
            if mom is not None and m0.agg != "mean" and abs(mom) > 0.05:
                if m0.is_better(mom):
                    recs.append(f"Identify what drove the {abs(mom) * 100:.0f}% {good_word} in {lbl0} over the last "
                                f"{span_words} so it can be sustained and repeated.")
                else:
                    recs.append(f"Investigate the {abs(mom) * 100:.0f}% {'rise' if mom > 0 else 'drop'} in {lbl0} "
                                f"over the last {span_words} and confirm whether it is seasonal or structural.")
        vals = complete[m0.key].dropna()
        if not vals.empty:
            best = complete.loc[vals.idxmax() if m0.higher_is_better else vals.idxmin()]
            findings.append(Finding(
                f"Best {grain}: {best['label']}",
                f"The {'highest' if m0.higher_is_better else 'lowest'} {lbl0} in the period was "
                f"{short(best[m0.key], m0.format)} in {best['label']}.",
                "trend", "trend"))

    overall0 = _value(df, m0)
    for d in dims:
        b = breakdowns[d]
        if b.empty:
            continue
        label = d.replace("_", " ")
        if m0.additive:
            top = b.iloc[0]
            findings.append(Finding(
                f"{top[d]} leads {label} with {top['share'] * 100:.0f}% of {lbl0}",
                f"{top[d]} contributed {short(top[m0.key], m0.format)}"
                + (f", ahead of {b.iloc[1][d]} at {short(b.iloc[1][m0.key], m0.format)}" if len(b) > 1 else "")
                + ".",
                "mix", d))
            if top["share"] > 0.5 and len(b) > 1:
                recs.append(f"Reduce reliance on {top[d]}: it accounts for {top['share'] * 100:.0f}% of "
                            f"{lbl0} by {label}.")
            continue
        if len(b) < 2:
            continue
        ranked = b.dropna(subset=[m0.key])
        worst = ranked.iloc[-1] if m0.higher_is_better else ranked.iloc[0]
        best = ranked.iloc[0] if m0.higher_is_better else ranked.iloc[-1]
        word = "lowest" if m0.higher_is_better else "highest"
        detail = (f"{worst[d]} is at {short(worst[m0.key], m0.format)}, against {short(overall0, m0.format)} overall "
                  f"and {short(best[m0.key], m0.format)} for {best[d]}.")
        missing = ranked[[m0.misses_target(v) for v in ranked[m0.key]]]
        if m0.target is not None and not len(missing):
            ok = "at or above" if m0.higher_is_better else "at or below"
            detail += f" All {_plural(len(ranked), label)} are {ok} the target of {short(m0.target, m0.format)}."
        elif m0.target is not None:
            side = "below" if m0.higher_is_better else "above"
            detail += (f" {_plural(len(missing), label)} of {len(ranked)} {'is' if len(missing) == 1 else 'are'} "
                       f"{side} the target of {short(m0.target, m0.format)}.")
        findings.append(Finding(f"{worst[d]} has the {word} {lbl0} by {label}", detail, "mix", d))
        if m0.target is not None and len(missing) and d == dims[0]:
            names = ", ".join(str(n) for n in missing[d].head(3))
            recs.append(f"Prioritise improvement work on {names}: {lbl0} is "
                        f"{'below' if m0.higher_is_better else 'above'} the target of {short(m0.target, m0.format)}.")

    # Biggest movers per dimension: recent window vs the one before.
    if trend is not None and complete is not None and m0.agg != "mean":
        w = WINDOW[grain]
        keys = list(complete[PERIOD_COLUMN])
        if len(keys) >= 2 * w and PERIOD_COLUMN in df.columns:
            recent_keys, earlier_keys = keys[-w:], keys[-2 * w:-w]
            movers = []
            for d in dims:
                dd = df.assign(_k=df[d].astype("string").fillna("(blank)"))
                rec_rows, earl_rows = dd[dd[PERIOD_COLUMN].isin(recent_keys)], dd[dd[PERIOD_COLUMN].isin(earlier_keys)]
                both = pd.concat([_group(rec_rows, "_k", m0).rename("recent"),
                                  _group(earl_rows, "_k", m0).rename("earlier"),
                                  _weight(earl_rows, "_k", m0).rename("weight")], axis=1)
                both = both.dropna()
                both = both[both["earlier"] > 0]
                if both.empty:
                    continue
                both["pct"] = (both["recent"] - both["earlier"]) / both["earlier"]
                # Only call out groups large enough to matter (≥5% of the data in the window).
                both = both[both["weight"] >= 0.05 * both["weight"].sum()]
                if m0.agg == "rate":
                    # Rates built on a handful of events swing wildly by chance (1 → 4 falls is "+300%").
                    # Keep a change only if it is unlikely to be chance. If nothing changed, events would
                    # split between the two windows in proportion to their days (a binomial split):
                    # z = (recent events − expected) / √variance, kept when |z| ≥ MOVER_Z.
                    per_group = lambda rows, col: rows.groupby("_k", observed=True)[col].sum().reindex(both.index).fillna(0)
                    o_r, o_e = per_group(rec_rows, m0.column), per_group(earl_rows, m0.column)
                    d_r, d_e = per_group(rec_rows, m0.denominator), per_group(earl_rows, m0.denominator)
                    share = d_r / (d_r + d_e).where(d_r + d_e > 0)
                    total = o_r + o_e
                    expected, variance = total * share, total * share * (1 - share)
                    z = (o_r - expected) / variance.where(variance > 0) ** 0.5
                    both = both[z.abs().fillna(0) >= MOVER_Z]
                for name, row in both.iterrows():
                    movers.append((d, name, row))
            if movers:
                span = f"the last {w} {grain}s" if w > 1 else f"the latest {grain}"
                up = max(movers, key=lambda x: x[2]["pct"])
                down = min(movers, key=lambda x: x[2]["pct"])
                desc = lambda x: f"{x[1]} ({x[0].replace('_', ' ')})"
                move = lambda x, verb: (f"{x[1]} {verb} from {short(x[2]['earlier'], m0.format)} to "
                                        f"{short(x[2]['recent'], m0.format)} in {span} compared with the {w} before.")
                if up[2]["pct"] > 0.05:
                    if m0.higher_is_better:
                        findings.append(Finding(f"Fastest growth: {desc(up)} {signed_pct(up[2]['pct'])}",
                                                move(up, "grew"), "mover", up[0]))
                        recs.append(f"Put more investment behind {desc(up)}, the fastest-growing group "
                                    f"({signed_pct(up[2]['pct'])}).")
                    else:
                        findings.append(Finding(f"Biggest worsening: {desc(up)}, {signed_pct(up[2]['pct'])}",
                                                f"{lbl0[0].upper() + lbl0[1:]}: " + move(up, "rose"), "mover", up[0]))
                        recs.append(f"Review {desc(up)}: {lbl0} rose {up[2]['pct'] * 100:.0f}% in {span}; "
                                    "check staffing, case mix and prevention practice there.")
                if down[2]["pct"] < -0.05:
                    if m0.higher_is_better:
                        findings.append(Finding(f"Biggest decline: {desc(down)} {signed_pct(down[2]['pct'])}",
                                                move(down, "fell"), "mover", down[0]))
                        recs.append(f"Review {desc(down)}: it declined {abs(down[2]['pct']) * 100:.0f}% and needs a "
                                    "recovery plan or a decision to deprioritise.")
                    else:
                        findings.append(Finding(f"Biggest improvement: {desc(down)}, {signed_pct(down[2]['pct'])}",
                                                f"{lbl0[0].upper() + lbl0[1:]}: " + move(down, "fell"), "mover", down[0]))
                        recs.append(f"Learn from {desc(down)}: {lbl0} fell {abs(down[2]['pct']) * 100:.0f}%; "
                                    "share what changed with other teams.")

    # Other measures that missed their target overall.
    for m in s.measures[1:]:
        v = _value(df, m)
        if m.misses_target(v):
            findings.append(Finding(
                f"{m.label} is {'below' if m.higher_is_better else 'above'} target",
                f"{m.label} was {short(v, m.format)} over the period, against a target of {short(m.target, m.format)}.",
                "target"))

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
