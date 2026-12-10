import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analyzer.config import load_report  # noqa: E402
from analyzer.sample_data import build_sample_database  # noqa: E402


@pytest.fixture(scope="session")
def sample_db(tmp_path_factory):
    return build_sample_database(tmp_path_factory.mktemp("db") / "sample_sales.db")


@pytest.fixture()
def sample_cfg(sample_db, tmp_path):
    cfg = load_report(ROOT / "reports" / "sample_sales.toml")
    cfg.database_url = f"sqlite:///{sample_db}"
    cfg.output_dir = tmp_path / "output"
    cfg.use_ai_summary = False
    return cfg
