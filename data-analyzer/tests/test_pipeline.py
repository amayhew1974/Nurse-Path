import shutil
import subprocess

import pytest
from openpyxl import load_workbook
from pptx import Presentation

from analyzer.analysis import analyze, add_period_column
from analyzer.clean import clean
from analyzer.pipeline import run_report
from analyzer.query import QueryError, run_query


def test_end_to_end(sample_cfg):
    seen = []
    result = run_report(sample_cfg, lambda i, s, m: seen.append(i))
    assert sorted(set(seen)) == [0, 1, 2, 3, 4, 5]
    for p in (result.excel, result.dashboard, result.presentation):
        assert p.exists() and p.stat().st_size > 10_000

    wb = load_workbook(result.excel)
    assert wb.sheetnames == ["Dashboard", "Summary", "Clean Data", "Raw Data", "Cleaning Log"]
    assert len(wb["Dashboard"]._charts) == 5  # trend + 4 breakdowns
    assert str(wb["Summary"]["B6"].value).startswith("=SUM(")

    deck = Presentation(result.presentation)
    assert len(deck.slides) == 10
    charts = [sh for s in deck.slides for sh in s.shapes if sh.has_chart]
    assert len(charts) == 5

    html = result.dashboard.read_text(encoding="utf-8")
    assert "Plotly.newPlot" in html and "Key findings" in html


def test_findings_match_the_data(sample_cfg):
    raw = run_query(sample_cfg.database_url, sample_cfg.sql)
    cleaned = clean(raw, sample_cfg.cleaning)
    cleaned.data = add_period_column(cleaned.data, sample_cfg.analysis)
    a = analyze(cleaned, sample_cfg.analysis)
    total = cleaned.data["revenue"].sum()
    assert a.kpis[0].value == pytest.approx(total)
    assert a.trend["sum_revenue"].sum() == pytest.approx(total)
    for b in a.breakdowns.values():
        assert b["sum_revenue"].sum() == pytest.approx(total)
        assert b["share"].sum() == pytest.approx(1.0)
    assert a.findings and a.recommendations


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice not installed")
def test_excel_formulas_recalculate_to_python_values(sample_cfg, tmp_path):
    result = run_report(sample_cfg)
    out = tmp_path / "recalc"
    subprocess.run(["soffice", "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(out),
                    str(result.excel)], check=True, capture_output=True, timeout=180)
    wb = load_workbook(out / result.excel.name, data_only=True)
    clean_ws = wb["Clean Data"]
    headers = [c.value for c in clean_ws[1]]
    col = headers.index("revenue")
    expected = sum(r[col] or 0 for r in clean_ws.iter_rows(min_row=2, values_only=True))
    assert wb["Summary"]["B6"].value == pytest.approx(expected)
    assert wb["Dashboard"]["B5"].value == pytest.approx(expected)


def test_bad_query_gives_a_clear_error(sample_cfg):
    with pytest.raises(QueryError, match="Query failed"):
        run_query(sample_cfg.database_url, "SELECT * FROM no_such_table")


def test_empty_result_is_reported(sample_cfg):
    with pytest.raises(QueryError, match="no rows"):
        run_query(sample_cfg.database_url, "SELECT * FROM orders WHERE 1 = 0")
