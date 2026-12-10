"""Step 1: run the report's SQL against its database and return a DataFrame."""

from __future__ import annotations

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError


class QueryError(RuntimeError):
    """Raised when the database can't be reached or the query fails."""


def describe_url(url: str) -> str:
    """The connection URL with any password hidden, safe for logs and slides."""
    try:
        return make_url(url).render_as_string(hide_password=True)
    except Exception:  # noqa: BLE001 - only used for display
        return "(unreadable connection string)"


def _engine(url: str):
    try:
        return create_engine(url)
    except ModuleNotFoundError as exc:
        raise QueryError(
            f"The database driver '{exc.name}' isn't installed. See README → 'Connecting to your database' "
            "for the pip package to install."
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise QueryError(f"Bad database URL ({describe_url(url)}): {exc}") from exc


def _hint(detail: str) -> str:
    """Plain-English next steps for the SQL Server errors people hit most."""
    d = str(detail)
    if "IM002" in d or "Data source name not found" in d or "Can't open lib" in d:
        return (" → The Microsoft ODBC driver isn't installed. Install 'ODBC Driver 18 for SQL Server' from "
                "Microsoft (or set driver = \"ODBC Driver 17 for SQL Server\" if that's the one you have).")
    if "18456" in d or "Login failed" in d:
        return " → The login was rejected. Check auth, the username/password in .env, or ask for database access."
    if "08001" in d or "HYT00" in d or "timeout" in d.lower():
        return (" → The server couldn't be reached. Check the server name (e.g. SERVER\\INSTANCE), that you're "
                "on the network or VPN, and that the firewall allows port 1433.")
    if "certificate" in d.lower() or "SSL" in d:
        return " → Encryption/certificate problem. Try trust_server_certificate = true in the report file."
    if "Invalid object name" in d or "42S02" in d:
        return " → A table name in the query doesn't exist. Edit the query file to use your table names."
    if "Invalid column name" in d or "42S22" in d:
        return " → A column name in the query doesn't exist. Edit the query file to use your column names."
    return ""


def test_connection(url: str) -> str:
    """Open and close a connection. Returns a short message; raises QueryError on failure."""
    engine = _engine(url)
    try:
        with engine.connect() as con:
            con.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        detail = getattr(exc, "orig", None) or exc
        raise QueryError(f"Couldn't connect to {describe_url(url)}: {detail}{_hint(detail)}") from exc
    finally:
        engine.dispose()
    return f"Connected to {describe_url(url)}"


def run_query(url: str, sql: str) -> pd.DataFrame:
    engine = _engine(url)
    try:
        with engine.connect() as con:
            df = pd.read_sql_query(text(sql), con)
    except (SQLAlchemyError, pd.errors.DatabaseError) as exc:
        # pandas wraps driver errors; report the database's own message.
        cause = exc.__cause__ if isinstance(exc, pd.errors.DatabaseError) and exc.__cause__ else exc
        detail = getattr(cause, "orig", None) or cause
        raise QueryError(f"Query failed: {detail}{_hint(detail)}") from exc
    finally:
        engine.dispose()
    if df.empty:
        raise QueryError("The query ran but returned no rows, so there is nothing to analyse.")
    return df
