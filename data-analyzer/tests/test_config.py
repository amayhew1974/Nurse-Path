import pytest

from analyzer.config import ConfigError, load_report

BASE = """
[report]
name = "T"
[database]
url = "sqlite:///x.db"
[query]
table = "orders"
[[analysis.measures]]
column = "revenue"
label = "Revenue"
"""


def write(tmp_path, text):
    p = tmp_path / "r.toml"
    p.write_text(text)
    return p


def test_loads_minimal_report(tmp_path):
    cfg = load_report(write(tmp_path, BASE))
    assert cfg.sql == "SELECT * FROM orders"
    assert cfg.database_url == f"sqlite:///{(tmp_path / 'x.db').resolve()}"
    assert cfg.analysis.primary.key == "sum_revenue"


def test_unknown_setting_is_reported(tmp_path):
    with pytest.raises(ConfigError, match="Unknown \\[cleaning\\]"):
        load_report(write(tmp_path, BASE + "\n[cleaning]\ndrop_dupes = true\n"))


def test_missing_env_url(tmp_path, monkeypatch):
    monkeypatch.delenv("NOPE_URL", raising=False)
    text = BASE.replace('url = "sqlite:///x.db"', 'url_env = "NOPE_URL"')
    with pytest.raises(ConfigError, match="NOPE_URL"):
        load_report(write(tmp_path, text))


def test_bad_agg(tmp_path):
    with pytest.raises(ConfigError, match="agg"):
        load_report(write(tmp_path, BASE + 'agg = "median"\n'))
