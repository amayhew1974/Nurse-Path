"""Command line.

    python -m analyzer                       open the desktop app
    python -m analyzer run reports/x.toml    run one report (good for scheduling)
    python -m analyzer list                  list saved reports
    python -m analyzer test reports/x.toml   check the database connection
    python -m analyzer sample                rebuild the demo database
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import APP_DIR, ConfigError, list_reports, load_report


def _ensure_sample() -> None:
    """Build the demo databases on first use (they're generated, not stored in git)."""
    folder = APP_DIR / "sample_data"
    if not (folder / "sample_sales.db").exists():
        from .sample_data import build_sample_database
        build_sample_database(folder / "sample_sales.db")
    if not (folder / "nursing_quality.db").exists():
        from .nursing_sample import build_nursing_database
        build_nursing_database(folder / "nursing_quality.db")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="analyzer", description="Query → clean → Excel → dashboard → PowerPoint")
    sub = parser.add_subparsers(dest="cmd")
    p_run = sub.add_parser("run", help="run a report from start to finish")
    p_run.add_argument("report", help="path to a report .toml file")
    p_run.add_argument("--ai", action="store_true", help="have Claude write the summary (needs an API key)")
    p_run.add_argument("--no-ai", action="store_true", help="never call Claude, even if the report asks to")
    p_run.add_argument("--open", action="store_true", help="open the output folder when finished")
    sub.add_parser("list", help="list the reports in the reports folder")
    p_test = sub.add_parser("test", help="check that a report's database can be reached")
    p_test.add_argument("report")
    sub.add_parser("sample", help="rebuild the demo databases")
    sub.add_parser("gui", help="open the desktop app (the default)")
    args = parser.parse_args(argv)

    if args.cmd in (None, "gui"):
        _ensure_sample()
        from .gui import launch
        return launch()

    if args.cmd == "sample":
        for name in ("sample_sales.db", "nursing_quality.db"):
            (APP_DIR / "sample_data" / name).unlink(missing_ok=True)
        _ensure_sample()
        print(f"Rebuilt the demo databases in {APP_DIR / 'sample_data'}")
        return 0

    if args.cmd == "list":
        for p in list_reports():
            print(p.relative_to(APP_DIR))
        return 0

    _ensure_sample()
    try:
        cfg = load_report(Path(args.report))
    except ConfigError as exc:
        print(f"Report settings problem: {exc}", file=sys.stderr)
        return 2

    if args.cmd == "test":
        from .query import QueryError, test_connection
        try:
            print(test_connection(cfg.database_url))
            return 0
        except QueryError as exc:
            print(exc, file=sys.stderr)
            return 1

    from .pipeline import STAGES, run_report
    from .query import QueryError

    def progress(i: int, stage: str, msg: str) -> None:
        print(f"[{i + 1}/{len(STAGES)}] {stage}: {msg}")

    use_ai = True if args.ai else False if args.no_ai else None
    try:
        result = run_report(cfg, progress, use_ai=use_ai)
    except (QueryError, ValueError) as exc:
        print(f"Run stopped: {exc}", file=sys.stderr)
        return 1
    print(f"\nDone in {result.seconds:.1f}s. Files are in:\n  {result.output_dir}")
    for p in (result.excel, result.dashboard, result.presentation):
        print(f"  - {p.name}")
    if args.open:
        from .gui import open_path
        open_path(result.output_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
