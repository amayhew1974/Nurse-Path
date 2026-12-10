import pytest

from analyzer.config import ConfigError, load_report
from analyzer.nursing_sample import build_nursing_database
from analyzer.pipeline import run_report
from conftest import ROOT


def test_nursing_demo_runs_and_flags_planted_pattern(tmp_path):
    db = build_nursing_database(tmp_path / "nursing.db")
    cfg = load_report(ROOT / "reports" / "nursing_quality_demo.toml")
    cfg.database_url = f"sqlite:///{db}"
    cfg.output_dir = tmp_path / "out"
    cfg.use_ai_summary = False
    result = run_report(cfg, use_ai=False)
    for path in (result.excel, result.dashboard, result.presentation):
        assert path.exists() and path.stat().st_size > 0
    text = result.dashboard.read_text(encoding="utf-8")
    assert "5 North" in text
    assert "per 1,000 patient days" in text


def _sqlserver_report(tmp_path, db_block):
    p = tmp_path / "r.toml"
    p.write_text(f'[report]\nname = "x"\n[database]\n{db_block}\n[query]\ntable = "t"\n'
                 '[[analysis.measures]]\ncolumn = "a"\nlabel = "A"\n', encoding="utf-8")
    return p


def test_sqlserver_windows_auth_url(tmp_path):
    cfg = load_report(_sqlserver_report(tmp_path, 'type = "sqlserver"\nserver = "SQL01"\ndatabase = "Quality"'))
    url = str(cfg.database_url)
    assert url.startswith("mssql+pyodbc://SQL01/Quality")
    assert "Trusted_Connection=yes" in url and "ODBC+Driver+18" in url


def test_sqlserver_sql_login_reads_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SQLSERVER_USER", "analyst")
    monkeypatch.setenv("SQLSERVER_PASSWORD", "s3cret")
    cfg = load_report(_sqlserver_report(
        tmp_path, 'type = "sqlserver"\nserver = "SQL01"\ndatabase = "Quality"\nauth = "sql"'))
    assert "analyst" in str(cfg.database_url)


def test_sqlserver_placeholder_is_rejected():
    with pytest.raises(ConfigError):
        load_report(ROOT / "reports" / "nursing_quality_sqlserver.toml")
