"""A demo patient-care quality database with the same tables as reports/nursing_quality_sqlserver.toml.

Tables (a typical layout; rename to match yours in queries/nursing_quality.sql):

    Units          UnitID, UnitName, UnitType, Facility
    DailyCensus    UnitID, CensusDate, PatientDays, CentralLineDays, CatheterDays
    QualityEvents  EventID, UnitID, EventDate, EventType, HarmLevel

EventType is one of: Fall, Pressure Injury, CLABSI, CAUTI, Medication Error.
All data is synthetic. Built-in stories for the demo: falls climb on 5 North in recent
months, CLABSI improves in the MICU, and a few data-entry problems for the cleaner to catch.
"""

from __future__ import annotations

import math
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

# name, type, facility, beds, base rates per 1,000 days: falls, HAPI, CLABSI, CAUTI, med errors
UNITS = [
    ("3 West", "Med-Surg", "Main Campus", 32, 3.2, 1.4, 0.9, 1.1, 3.5),
    ("4 West", "Med-Surg", "Main Campus", 30, 2.8, 1.2, 0.8, 1.0, 3.0),
    ("5 North", "Med-Surg", "Main Campus", 28, 3.0, 1.3, 0.9, 1.2, 3.2),
    ("6 East", "Telemetry", "Main Campus", 26, 2.6, 0.9, 0.7, 0.9, 2.8),
    ("2 South", "Step-Down", "Main Campus", 20, 2.2, 1.6, 1.0, 1.0, 2.6),
    ("MICU", "Critical Care", "Main Campus", 18, 1.1, 2.6, 1.8, 1.5, 4.2),
    ("SICU", "Critical Care", "Main Campus", 16, 0.9, 2.2, 1.2, 1.4, 3.8),
    ("Oncology", "Med-Surg", "North Campus", 24, 3.6, 1.8, 1.1, 1.0, 4.0),
    ("Pediatrics", "Pediatrics", "North Campus", 20, 0.8, 0.4, 0.6, 0.5, 2.0),
    ("Mother-Baby", "Women's Health", "North Campus", 22, 0.5, 0.2, 0.3, 0.4, 1.5),
]
HARM, HARM_WEIGHTS = ["No Harm", "Minor", "Moderate", "Severe"], [70, 21, 7, 2]


def _poisson(rng: random.Random, lam: float) -> int:
    # Knuth's method; fine for the small daily rates used here.
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def build_nursing_database(path: str | Path, seed: int = 9, end: date | None = None, months: int = 24) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    rng = random.Random(seed)
    end = end or date(2026, 11, 30)
    first = date(end.year - (months // 12), end.month, 1) + timedelta(days=32)
    start = first.replace(day=1)
    days = (end - start).days + 1

    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE Units (UnitID INTEGER PRIMARY KEY, UnitName TEXT, UnitType TEXT, Facility TEXT);
        CREATE TABLE DailyCensus (UnitID INTEGER, CensusDate DATE, PatientDays INTEGER,
                                  CentralLineDays INTEGER, CatheterDays INTEGER);
        CREATE TABLE QualityEvents (EventID INTEGER PRIMARY KEY, UnitID INTEGER, EventDate DATE,
                                    EventType TEXT, HarmLevel TEXT);
    """)
    unit_rows = []
    for uid, (name, utype, fac, *_rest) in enumerate(UNITS, start=1):
        # Messy reference data: inconsistent case, stray spaces, one facility left blank.
        utype = utype.upper() if uid == 3 else (f" {utype} " if uid == 7 else utype)
        unit_rows.append((uid, name, utype, "" if uid == 9 else fac))
    con.executemany("INSERT INTO Units VALUES (?,?,?,?)", unit_rows)

    census, events = [], []
    for uid, (name, utype, _fac, beds, falls, hapi, clabsi, cauti, med) in enumerate(UNITS, start=1):
        for i in range(days):
            d = start + timedelta(days=i)
            progress = i / days
            occ = min(1.0, max(0.5, rng.gauss(0.86 if d.month in (12, 1, 2) else 0.8, 0.07)))
            pdays = round(beds * occ)
            line_share = 0.55 if utype == "Critical Care" else 0.12
            cath_share = 0.45 if utype == "Critical Care" else 0.15
            cl = round(pdays * line_share * rng.uniform(0.85, 1.15))
            cath = round(pdays * cath_share * rng.uniform(0.85, 1.15))
            census.append([uid, d.isoformat(), pdays, cl, cath])

            fall_rate = falls
            if name == "5 North" and (end.year - d.year) * 12 + end.month - d.month < 3:  # last 3 months
                fall_rate *= 2.6
            clabsi_rate = clabsi * (1.0 - 0.6 * progress) if name == "MICU" else clabsi
            hapi_rate = hapi * (1.0 - 0.15 * progress)  # a gentle system-wide improvement
            for etype, rate, base in (("Fall", fall_rate, pdays), ("Pressure Injury", hapi_rate, pdays),
                                      ("CLABSI", clabsi_rate, cl), ("CAUTI", cauti, cath),
                                      ("Medication Error", med, pdays)):
                for _ in range(_poisson(rng, rate * base / 1000)):
                    events.append([uid, d.isoformat(), etype, rng.choices(HARM, HARM_WEIGHTS)[0]])

    # Data problems the cleaner should catch.
    for row in rng.sample(census, 40):  # census entered twice
        census.append(list(row))
    for row in rng.sample(census, 6):  # census never entered
        row[2] = None
    for row in rng.sample(census, 4):  # unit closed that day but row still written
        row[2] = 0
    con.executemany("INSERT INTO DailyCensus VALUES (?,?,?,?,?)", census)
    con.executemany("INSERT INTO QualityEvents (UnitID, EventDate, EventType, HarmLevel) VALUES (?,?,?,?)", events)
    con.commit()
    con.close()
    return path


if __name__ == "__main__":  # pragma: no cover
    out = Path(__file__).resolve().parent.parent / "sample_data" / "nursing_quality.db"
    print(f"Wrote {build_nursing_database(out)}")
