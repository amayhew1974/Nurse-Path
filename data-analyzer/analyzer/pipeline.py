"""Runs the whole process: query → clean → Excel → dashboard → PowerPoint."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from .ai_summary import ai_available, enhance_with_claude
from .analysis import add_period_column, analyze
from .clean import clean
from .config import ReportConfig, load_report
from .dashboard_html import build_dashboard
from .excel_report import build_workbook
from .presentation import build_presentation
from .query import describe_url, run_query

STAGES = ["Query database", "Clean data", "Analyse", "Build Excel workbook", "Build dashboard",
          "Build PowerPoint"]

# progress(stage_index, stage_name, message)
Progress = Callable[[int, str, str], None]


@dataclass
class RunResult:
    output_dir: Path
    excel: Path
    dashboard: Path
    presentation: Path
    messages: list[str] = field(default_factory=list)
    seconds: float = 0.0


def _noop(i: int, stage: str, msg: str) -> None:  # pragma: no cover
    pass


def run_report(cfg: ReportConfig | str | Path, progress: Progress = _noop, use_ai: bool | None = None) -> RunResult:
    """Run every stage for one report and return the paths of the files it wrote."""
    started = time.monotonic()
    if not isinstance(cfg, ReportConfig):
        cfg = load_report(cfg)
    messages: list[str] = []

    def say(i: int, msg: str) -> None:
        messages.append(msg)
        progress(i, STAGES[i], msg)

    say(0, f"Connecting to {describe_url(cfg.database_url)}")
    raw = run_query(cfg.database_url, cfg.sql)
    say(0, f"Fetched {len(raw):,} rows and {len(raw.columns)} columns.")

    say(1, "Cleaning data")
    cleaned = clean(raw, cfg.cleaning)
    cleaned.data = add_period_column(cleaned.data, cfg.analysis)
    say(1, f"{cleaned.rows_out:,} clean rows ({cleaned.rows_in - cleaned.rows_out:,} removed, "
           f"{cleaned.outlier_rows:,} outliers).")

    say(2, "Working out totals, trends and findings")
    analysis = analyze(cleaned, cfg.analysis)
    want_ai = cfg.use_ai_summary if use_ai is None else use_ai
    if want_ai:
        if ai_available():
            say(2, "Asking Claude to write the summary (sends computed figures only, no rows)")
            say(2, enhance_with_claude(analysis, cfg.name))
        else:
            say(2, "Claude summary skipped: no ANTHROPIC_API_KEY found. Using the built-in summary.")
    say(2, f"{len(analysis.findings)} findings, {len(analysis.recommendations)} recommendations.")

    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out = cfg.output_dir / f"{cfg.safe_name}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    say(3, "Writing Excel workbook")
    xlsx = build_workbook(cfg, raw, cleaned, analysis, out / f"{cfg.safe_name}.xlsx")
    say(3, f"Saved {xlsx.name}")

    say(4, "Writing interactive dashboard")
    log_rows = [[e.step, e.column, f"{e.rows_affected:,}", e.detail] for e in cleaned.log]
    html = build_dashboard(cfg, analysis, out / f"{cfg.safe_name}_dashboard.html", log_rows)
    say(4, f"Saved {html.name}")

    say(5, "Writing PowerPoint presentation")
    log = [(e.step, e.column, e.rows_affected, e.detail) for e in cleaned.log]
    pptx = build_presentation(cfg, analysis, out / f"{cfg.safe_name}.pptx", log)
    say(5, f"Saved {pptx.name}")

    return RunResult(out, xlsx, html, pptx, messages, time.monotonic() - started)
