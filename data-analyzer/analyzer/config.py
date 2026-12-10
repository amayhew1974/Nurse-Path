"""Report settings: one TOML file describes a whole run (source, query, cleaning, analysis)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = APP_DIR / "reports"


class ConfigError(ValueError):
    """Raised when a report file is missing something or has a bad value."""


@dataclass
class Measure:
    column: str
    label: str
    agg: str = "sum"  # sum | mean | count | rate
    format: str = "number"  # number | decimal | currency | percent
    denominator: str | None = None  # rate only: rate = sum(column) / sum(denominator) * per
    per: float = 1000
    higher_is_better: bool = True  # false for things like falls or infections
    target: float | None = None  # optional goal; values on the wrong side of it are called out

    def __post_init__(self) -> None:
        if self.agg not in {"sum", "mean", "count", "rate"}:
            raise ConfigError(f"Measure '{self.column}': agg must be sum, mean, count or rate, not '{self.agg}'.")
        if self.format not in {"number", "decimal", "currency", "percent"}:
            raise ConfigError(f"Measure '{self.column}': format must be number, decimal, currency or percent.")
        if self.agg == "rate" and not self.denominator:
            raise ConfigError(f"Measure '{self.column}': a rate needs a denominator column "
                              "(e.g. denominator = \"patient_days\").")

    @property
    def key(self) -> str:
        """Unique name for this measure (the same column can be summed and averaged)."""
        if self.agg == "rate":
            return f"rate_{self.column}_per_{self.denominator}"
        return f"{self.agg}_{self.column}"

    @property
    def additive(self) -> bool:
        """Sums and counts can be added across groups (shares, 'Other' buckets); means and rates can't."""
        return self.agg in {"sum", "count"}

    @property
    def columns(self) -> list[str]:
        return [self.column] + ([self.denominator] if self.denominator else [])

    @property
    def basis(self) -> str:
        if self.agg == "rate":
            return f"per {self.per:,.0f} {self.denominator.replace('_', ' ')}"
        return {"sum": "Total", "mean": "Average", "count": "Count"}[self.agg]

    def is_better(self, change: float) -> bool:
        return change > 0 if self.higher_is_better else change < 0

    def misses_target(self, value: float) -> bool:
        if self.target is None or value != value:  # NaN never misses
            return False
        return value < self.target if self.higher_is_better else value > self.target


@dataclass
class CleaningSettings:
    standardize_column_names: bool = True
    trim_whitespace: bool = True
    drop_empty_rows: bool = True
    drop_duplicates: bool = True
    duplicate_subset: list[str] = field(default_factory=list)
    date_columns: list[str] = field(default_factory=list)
    numeric_columns: list[str] = field(default_factory=list)
    auto_detect_numeric: bool = True
    title_case_columns: list[str] = field(default_factory=list)
    required_columns: list[str] = field(default_factory=list)
    fill_missing: dict[str, object] = field(default_factory=dict)
    min_values: dict[str, float] = field(default_factory=dict)
    outlier_columns: list[str] = field(default_factory=list)
    outlier_method: str = "log_iqr"  # log_iqr (best for money/counts) | iqr | zscore
    outlier_threshold: float = 3.0
    remove_outliers: bool = False


@dataclass
class AnalysisSettings:
    measures: list[Measure]
    dimensions: list[str] = field(default_factory=list)
    date_column: str | None = None
    time_grain: str = "month"  # day | week | month | quarter | year
    top_n: int = 10

    def __post_init__(self) -> None:
        if not self.measures:
            raise ConfigError("[analysis] needs at least one measure.")
        keys = [m.key for m in self.measures]
        if len(keys) != len(set(keys)):
            raise ConfigError("Two measures use the same column and agg; remove the duplicate.")
        if self.time_grain not in {"day", "week", "month", "quarter", "year"}:
            raise ConfigError("time_grain must be day, week, month, quarter or year.")

    @property
    def primary(self) -> Measure:
        return self.measures[0]


@dataclass
class ReportConfig:
    name: str
    path: Path
    database_url: str
    sql: str
    cleaning: CleaningSettings
    analysis: AnalysisSettings
    output_dir: Path
    subtitle: str = ""
    author: str = ""
    use_ai_summary: bool = False

    @property
    def safe_name(self) -> str:
        keep = "".join(c if c.isalnum() or c in "-_ " else "" for c in self.name)
        return "_".join(keep.split()) or "report"


PLACEHOLDERS = {"", "YOURSERVER", "YourDatabase"}


def _sqlserver_url(db: dict) -> str:
    """Build a SQL Server connection from plain settings, so nobody has to hand-encode a URL."""
    from sqlalchemy.engine import URL

    server = os.environ.get(db.get("server_env", ""), "") or db.get("server", "")
    database = os.environ.get(db.get("database_env", ""), "") or db.get("database", "")
    if server in PLACEHOLDERS or database in PLACEHOLDERS:
        raise ConfigError("SQL Server isn't set up yet: open this report file and fill in server and database "
                          "under [database] (or set them in .env).")
    auth = db.get("auth", "windows").lower()
    query = {"driver": db.get("driver", "ODBC Driver 18 for SQL Server")}
    if db.get("trust_server_certificate", True):
        query["TrustServerCertificate"] = "yes"
    if db.get("encrypt") is not None:
        query["Encrypt"] = "yes" if db["encrypt"] else "no"
    username = password = None
    if auth == "windows":
        query["Trusted_Connection"] = "yes"
    elif auth == "sql":
        user_env, pw_env = db.get("username_env", "SQLSERVER_USER"), db.get("password_env", "SQLSERVER_PASSWORD")
        username, password = os.environ.get(user_env), os.environ.get(pw_env)
        if not username or not password:
            raise ConfigError(f"auth = \"sql\" needs {user_env} and {pw_env} in your .env file (see .env.example).")
    else:
        raise ConfigError("[database] auth must be \"windows\" or \"sql\".")
    port = db.get("port")
    url = URL.create("mssql+pyodbc", username=username, password=password, host=server,
                     port=int(port) if port else None, database=database, query=query)
    return url.render_as_string(hide_password=False)


def _resolve_db_url(raw: dict, base: Path) -> str:
    db = raw.get("database") or {}
    if db.get("type", "").lower() in ("sqlserver", "mssql"):
        return _sqlserver_url(db)
    url = db.get("url")
    if db.get("url_env"):
        url = os.environ.get(db["url_env"]) or url
        if not url:
            raise ConfigError(
                f"Environment variable {db['url_env']} is not set. Add it to your .env file "
                "(see .env.example)."
            )
    if not url:
        raise ConfigError("[database] needs either url or url_env.")
    # Make relative SQLite paths relative to the report file, not the current folder.
    prefix = "sqlite:///"
    if url.startswith(prefix) and not url.startswith("sqlite:////"):
        rest = url[len(prefix):]
        if rest and rest != ":memory:" and not Path(rest).is_absolute():
            url = prefix + str((base / rest).resolve())
    return url


def _resolve_sql(raw: dict, base: Path) -> str:
    q = raw.get("query") or {}
    if q.get("file"):
        sql_path = (base / q["file"]).resolve()
        if not sql_path.exists():
            raise ConfigError(f"Query file not found: {sql_path}")
        return sql_path.read_text(encoding="utf-8")
    if q.get("sql"):
        return q["sql"]
    if q.get("table"):
        return f"SELECT * FROM {q['table']}"
    raise ConfigError("[query] needs sql, file or table.")


def load_report(path: str | Path) -> ReportConfig:
    """Read a report TOML file and return a validated ReportConfig."""
    path = Path(path).resolve()
    if not path.exists():
        raise ConfigError(f"Report file not found: {path}")
    load_dotenv(APP_DIR / ".env")
    load_dotenv(path.parent / ".env")
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path.name} is not valid TOML: {exc}") from exc

    base = path.parent
    report = raw.get("report") or {}
    analysis_raw = dict(raw.get("analysis") or {})
    measures = [Measure(**m) for m in analysis_raw.pop("measures", [])]
    known = set(AnalysisSettings.__dataclass_fields__) - {"measures"}
    unknown = set(analysis_raw) - known
    if unknown:
        raise ConfigError(f"Unknown [analysis] settings: {', '.join(sorted(unknown))}")
    analysis = AnalysisSettings(measures=measures, **analysis_raw)

    cleaning_raw = raw.get("cleaning") or {}
    unknown = set(cleaning_raw) - set(CleaningSettings.__dataclass_fields__)
    if unknown:
        raise ConfigError(f"Unknown [cleaning] settings: {', '.join(sorted(unknown))}")
    cleaning = CleaningSettings(**cleaning_raw)

    out = Path(report.get("output_dir", "../output"))
    if not out.is_absolute():
        out = (base / out).resolve()

    return ReportConfig(
        name=report.get("name", path.stem.replace("_", " ").title()),
        subtitle=report.get("subtitle", ""),
        author=report.get("author", ""),
        use_ai_summary=bool(report.get("use_ai_summary", False)),
        path=path,
        database_url=_resolve_db_url(raw, base),
        sql=_resolve_sql(raw, base),
        cleaning=cleaning,
        analysis=analysis,
        output_dir=out,
    )


def list_reports(folder: Path = REPORTS_DIR) -> list[Path]:
    return sorted(folder.glob("*.toml"))
