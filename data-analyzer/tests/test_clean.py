import pandas as pd

from analyzer.clean import clean, snake_case
from analyzer.config import CleaningSettings


def test_snake_case():
    assert snake_case("Order Date") == "order_date"
    assert snake_case("salesChannel") == "sales_channel"
    assert snake_case("  Revenue ($) ") == "revenue"


def messy():
    return pd.DataFrame({
        "Order ID": ["A1", "A2", "A2", "A3", None, "A5", "A6"],
        "Order Date": ["2026-01-05", "01/06/2026", "01/06/2026", "2026/01/07", "2026-01-08", "not recorded", "2026-01-09"],
        "Region": [" north", "NORTH", "NORTH", "South ", "", "south", None],
        "Revenue": ["$1,200.50", "300", "300", "N/A", "50", "75 USD", "999999"],
        "Units": ["2", "1", "1", "-3", "1", "1", "1"],
    })


def test_cleaning_steps():
    s = CleaningSettings(date_columns=["order_date"], numeric_columns=["revenue", "units"],
                         title_case_columns=["region"], required_columns=["order_id", "order_date"],
                         min_values={"units": 1}, fill_missing={"region": "Unknown"})
    r = clean(messy(), s)
    df = r.data
    assert list(df.columns)[:3] == ["order_id", "order_date", "region"]
    assert r.rows_in == 7
    # duplicate A2 removed, A3 negative units removed, missing id removed, unreadable date removed
    assert sorted(df["order_id"]) == ["A1", "A2", "A6"]
    assert df.loc[df.order_id == "A1", "revenue"].item() == 1200.50
    assert set(df["region"]) == {"North", "Unknown"}
    assert pd.api.types.is_datetime64_any_dtype(df["order_date"])
    steps = {e.step for e in r.log}
    assert {"Remove duplicates", "Convert to date", "Remove invalid values", "Remove incomplete rows",
            "Fill missing values", "Standardize capitalization"} <= steps


def test_outliers_flagged_not_removed_by_default():
    df = pd.DataFrame({"amount": [100, 110, 95, 105, 120, 98, 102, 50000]})
    r = clean(df, CleaningSettings(outlier_columns=["amount"]))
    assert r.outlier_rows == 1
    assert r.data["is_outlier"].sum() == 1
    assert len(r.data) == 8


def test_outliers_removed_when_asked():
    df = pd.DataFrame({"amount": [100, 110, 95, 105, 120, 98, 102, 50000]})
    r = clean(df, CleaningSettings(outlier_columns=["amount"], remove_outliers=True))
    assert len(r.data) == 7


def test_auto_detects_numbers_stored_as_text():
    df = pd.DataFrame({"price": ["1,000", "2,500", "$30"], "name": ["a", "b", "c"]})
    r = clean(df, CleaningSettings())
    assert pd.api.types.is_numeric_dtype(r.data["price"])
    assert not pd.api.types.is_numeric_dtype(r.data["name"])
