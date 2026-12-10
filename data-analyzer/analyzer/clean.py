"""Step 2: clean the data and record every change in a log."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .config import CleaningSettings

MISSING_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-", "--", "not recorded", "unknown date"}
_NUMBER_JUNK = re.compile(r"[\s$€£,%]|USD|EUR|GBP", re.IGNORECASE)


@dataclass
class LogEntry:
    step: str
    column: str
    rows_affected: int
    detail: str


@dataclass
class CleanResult:
    data: pd.DataFrame
    log: list[LogEntry] = field(default_factory=list)
    rows_in: int = 0
    rows_out: int = 0
    outlier_rows: int = 0
    column_renames: dict[str, str] = field(default_factory=dict)

    @property
    def log_frame(self) -> pd.DataFrame:
        return pd.DataFrame([e.__dict__ for e in self.log], columns=["step", "column", "rows_affected", "detail"])


def snake_case(name: str) -> str:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name).strip())
    name = re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower()
    return name or "column"


def _is_text(s: pd.Series) -> bool:
    return pd.api.types.is_object_dtype(s) or pd.api.types.is_string_dtype(s)


def _to_number(s: pd.Series) -> pd.Series:
    if not _is_text(s):
        return pd.to_numeric(s, errors="coerce")
    cleaned = s.astype("string").str.replace(_NUMBER_JUNK, "", regex=True)
    # (123) accounting negatives
    cleaned = cleaned.str.replace(r"^\((.*)\)$", r"-\1", regex=True)
    return pd.to_numeric(cleaned, errors="coerce")


def _to_date(s: pd.Series) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    return pd.to_datetime(s.astype("string"), errors="coerce", format="mixed")


class Cleaner:
    def __init__(self, settings: CleaningSettings):
        self.s = settings
        self.log: list[LogEntry] = []

    def _note(self, step: str, column: str, rows: int, detail: str) -> None:
        self.log.append(LogEntry(step, column, int(rows), detail))

    def run(self, raw: pd.DataFrame) -> CleanResult:
        df = raw.copy()
        rows_in = len(df)
        renames: dict[str, str] = {}

        if self.s.standardize_column_names:
            new_cols, seen = [], {}
            for c in df.columns:
                base = snake_case(c)
                n = seen.get(base, 0)
                seen[base] = n + 1
                new = base if n == 0 else f"{base}_{n + 1}"
                new_cols.append(new)
                if new != c:
                    renames[str(c)] = new
            df.columns = new_cols
            if renames:
                self._note("Standardize column names", "(all)", 0,
                           f"Renamed {len(renames)} column(s) to lower_snake_case.")

        # Trim text and turn missing-value placeholders ('', 'N/A', 'null') into real blanks.
        for c in df.columns:
            if not _is_text(df[c]):
                continue
            col = df[c].astype("string")
            if self.s.trim_whitespace:
                trimmed = col.str.strip().str.replace(r"\s{2,}", " ", regex=True)
                changed = int(((trimmed != col) & col.notna()).sum())
                if changed:
                    self._note("Trim whitespace", c, changed, "Removed leading/trailing or repeated spaces.")
                col = trimmed
            placeholder = col.str.lower().isin(MISSING_TOKENS) & col.notna()
            if placeholder.any():
                self._note("Standardize blanks", c, int(placeholder.sum()),
                           "Treated placeholders such as '', 'N/A' and 'null' as missing.")
                col = col.mask(placeholder)
            df[c] = col

        if self.s.drop_empty_rows:
            empty = df.isna().all(axis=1)
            if empty.any():
                df = df[~empty]
                self._note("Drop empty rows", "(all)", int(empty.sum()), "Removed rows with no values at all.")

        if self.s.drop_duplicates:
            subset = [c for c in self.s.duplicate_subset if c in df.columns] or None
            dup = df.duplicated(subset=subset, keep="first")
            if dup.any():
                df = df[~dup]
                key = ", ".join(subset) if subset else "all columns"
                self._note("Remove duplicates", key, int(dup.sum()), f"Kept the first copy of rows repeated on {key}.")

        for c in self.s.date_columns:
            if c not in df.columns:
                self._note("Convert to date", c, 0, "Column not found; skipped.")
                continue
            before_missing = int(df[c].isna().sum())
            df[c] = _to_date(df[c])
            bad = int(df[c].isna().sum()) - before_missing
            self._note("Convert to date", c, int(df[c].notna().sum()),
                       "Parsed mixed date formats." + (f" {bad} value(s) couldn't be read and were set to blank." if bad else ""))

        numeric_cols = [c for c in self.s.numeric_columns if c in df.columns]
        for c in self.s.numeric_columns:
            if c not in df.columns:
                self._note("Convert to number", c, 0, "Column not found; skipped.")
        if self.s.auto_detect_numeric:
            for c in df.columns:
                if c in numeric_cols or c in self.s.date_columns or not _is_text(df[c]):
                    continue
                vals = df[c].dropna()
                if len(vals) == 0:
                    continue
                parsed = _to_number(vals)
                if parsed.notna().mean() >= 0.95 and vals.astype("string").str.contains(r"\d").mean() >= 0.95:
                    numeric_cols.append(c)
        for c in numeric_cols:
            before_missing = int(df[c].isna().sum())
            df[c] = _to_number(df[c])
            bad = int(df[c].isna().sum()) - before_missing
            self._note("Convert to number", c, int(df[c].notna().sum()),
                       "Removed currency symbols, thousands separators and % signs."
                       + (f" {bad} value(s) weren't numbers and were set to blank." if bad else ""))

        for c in self.s.title_case_columns:
            if c in df.columns and _is_text(df[c]):
                col = df[c].astype("string")
                fixed = col.str.replace(r"[A-Za-z]+(?:'[A-Za-z]+)?", lambda m: m.group(0).capitalize(), regex=True)
                changed = int(((fixed != col) & col.notna()).sum())
                df[c] = fixed
                if changed:
                    self._note("Standardize capitalization", c, changed, "Made labels consistent (e.g. 'NORTH' → 'North').")

        for c, floor in self.s.min_values.items():
            if c in df.columns:
                bad = df[c] < floor
                if bad.any():
                    df = df[~bad.fillna(False)]
                    self._note("Remove invalid values", c, int(bad.sum()), f"Removed rows where {c} was below {floor}.")

        for c in self.s.required_columns:
            if c in df.columns:
                missing = df[c].isna()
                if missing.any():
                    df = df[~missing]
                    self._note("Remove incomplete rows", c, int(missing.sum()), f"Removed rows with no {c}.")

        for c, value in self.s.fill_missing.items():
            if c in df.columns:
                missing = df[c].isna()
                if missing.any():
                    df[c] = df[c].fillna(value)
                    self._note("Fill missing values", c, int(missing.sum()), f"Filled blanks with '{value}'.")

        outlier_mask = pd.Series(False, index=df.index)
        for c in self.s.outlier_columns:
            if c not in df.columns or not pd.api.types.is_numeric_dtype(df[c]):
                continue
            col = df[c]
            if self.s.outlier_method == "log_iqr":
                # Money and counts are skewed; judging them on a log scale stops large-but-normal
                # values being flagged while still catching data-entry errors (extra zeros).
                pos = col.where(col > 0)
                logs = np.log10(pos.astype(float))
                q1, q3 = logs.quantile([0.25, 0.75])
                iqr = q3 - q1
                lo, hi = 10 ** (q1 - self.s.outlier_threshold * iqr), 10 ** (q3 + self.s.outlier_threshold * iqr)
                mask = (col < lo) | (col > hi)
                how = f"outside {lo:,.2f} to {hi:,.2f} (IQR rule on a log scale, {self.s.outlier_threshold}×)"
            elif self.s.outlier_method == "zscore":
                std = col.std()
                mask = ((col - col.mean()).abs() / std > self.s.outlier_threshold) if std else col * False
                how = f"more than {self.s.outlier_threshold} standard deviations from the mean"
            else:
                q1, q3 = col.quantile([0.25, 0.75])
                iqr = q3 - q1
                lo, hi = q1 - self.s.outlier_threshold * iqr, q3 + self.s.outlier_threshold * iqr
                mask = (col < lo) | (col > hi)
                how = f"outside {lo:,.2f} to {hi:,.2f} ({self.s.outlier_threshold}× IQR rule)"
            mask = mask.fillna(False)
            if mask.any():
                outlier_mask |= mask
                action = "Removed" if self.s.remove_outliers else "Flagged (kept)"
                self._note("Outliers", c, int(mask.sum()), f"{action} values {how}.")

        outlier_rows = int(outlier_mask.sum())
        if self.s.outlier_columns:
            if self.s.remove_outliers:
                df = df[~outlier_mask]
            else:
                df["is_outlier"] = outlier_mask.astype(bool)

        df = df.reset_index(drop=True)
        self._note("Summary", "(all)", len(df), f"{rows_in:,} rows in, {len(df):,} rows out "
                   f"({rows_in - len(df):,} removed).")
        return CleanResult(df, self.log, rows_in, len(df), outlier_rows, renames)


def clean(raw: pd.DataFrame, settings: CleaningSettings) -> CleanResult:
    return Cleaner(settings).run(raw)


def to_excel_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Convert pandas-only dtypes (nullable strings, NA) to plain Python values Excel writers accept."""
    out = df.copy()
    for c in out.columns:
        if _is_text(out[c]):
            out[c] = out[c].astype(object).where(out[c].notna(), None)
        elif pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].astype(object).where(out[c].notna(), None)
        elif pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].astype(object).where(out[c].notna(), None)
    return out.replace({np.nan: None})
