# Data Analyzer

Pull data from a database, clean it, and get three finished files with one click:

| Output | What's in it |
|---|---|
| **Excel workbook** (`.xlsx`) | `Dashboard` sheet (summary tiles + native Excel charts + findings), `Summary` (live formulas over the data), `Clean Data`, `Raw Data`, `Cleaning Log` (every change made, and why) |
| **Interactive dashboard** (`.html`) | Opens in any browser, works offline. Hover for exact values, switch the trend chart between measures, expand data tables |
| **PowerPoint deck** (`.pptx`) | Title, executive summary, key numbers, trend, one slide per breakdown, data quality, recommendations. Charts are native, so you can edit them in PowerPoint; speaker notes are included |

```
[Query database] → [Clean data] → [Analyse] → [Excel workbook] → [Dashboard] → [PowerPoint]
```

It ships with a demo database, so you can see a full run before connecting your own.

---

## Nursing quality reports

Two ready-made reports track nursing-sensitive indicators per 1,000 patient days (or line/catheter days) by unit, unit type and facility, with targets:
falls, falls with injury, pressure injuries, CLABSI and CAUTI.

- **Patient Care Quality (Demo)** (`reports/nursing_quality_demo.toml`) runs on a fictional hospital database
  (10 units, 24 months) that is built automatically. Pick it and click Run to see the whole flow.
- **Patient Care Quality (SQL Server)** (`reports/nursing_quality_sqlserver.toml`) is the same report for your real data:
  1. Open the file (or click *Edit settings*) and set `server` and `database`.
  2. Sign-in: leave `auth = "windows"` to use your Windows login, or set `auth = "sql"` and put
     `SQLSERVER_USER` / `SQLSERVER_PASSWORD` in `.env`.
  3. Check the table and column names in `queries/nursing_quality_sqlserver.sql` match your database
     (it expects `dbo.Units`, `dbo.DailyCensus` and `dbo.QualityEvents`; rename them to yours).
  4. Install [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server), click *Test connection*, then *Run*.

---

## Quick start (the two clicks)

You need **Python 3.11 or newer** ([python.org/downloads](https://www.python.org/downloads/); on Windows, tick *"Add python.exe to PATH"* during install).

1. **Start it**
   - **Windows:** double-click `Run Data Analyzer.bat`
   - **Mac:** double-click `Run Data Analyzer.command` (the first time, right-click → *Open* to get past the security prompt)

   The first launch takes a minute to install what it needs. After that it opens straight away.

2. **Pick a report and click ▶ Run analysis.** A progress bar walks through the steps, then the results folder opens with the three files.

Each run goes in its own time-stamped folder under `output/`, so earlier results are never overwritten.

### Command line (and scheduling)

```bash
pip install -r requirements.txt
python -m analyzer                                  # open the window
python -m analyzer run reports/sample_sales.toml    # run one report, no window
python -m analyzer run reports/sample_sales.toml --open   # ...and open the results
python -m analyzer test reports/sample_sales.toml   # check the database connection only
python -m analyzer list                             # list saved reports
```

To run a report automatically (for example every Monday at 7am), point Windows Task Scheduler or `cron` at
`python -m analyzer run reports/your_report.toml`, run from this folder.

---

## Setting up your own report

A **report** is one small settings file in the `reports/` folder. Copy `reports/sample_sales.toml`, rename it, and change it. It appears in the window's drop-down the next time you open it.

### 1. Connecting to your database

Keep passwords out of the report file: put the connection string in a `.env` file, which git ignores.

1. Copy `.env.example` to `.env` and fill in `ANALYZER_DB_URL`.
2. In your report, use `url_env` instead of `url`:

```toml
[database]
url_env = "ANALYZER_DB_URL"
```

3. Install the driver for your database (`pip install …`, or uncomment it in `requirements.txt` before first launch):

| Database | Connection string | Driver |
|---|---|---|
| SQL Server | `mssql+pyodbc://USER:PASS@SERVER/DB?driver=ODBC+Driver+18+for+SQL+Server` | `pyodbc` (+ Microsoft's ODBC Driver 18) |
| PostgreSQL | `postgresql+psycopg://USER:PASS@HOST:5432/DB` | `psycopg[binary]` |
| MySQL / MariaDB | `mysql+pymysql://USER:PASS@HOST:3306/DB` | `PyMySQL` |
| Oracle | `oracle+oracledb://USER:PASS@HOST:1521/?service_name=SVC` | `oracledb` |
| SQLite | `sqlite:///path/to/file.db` | built in |

For SQL Server with Windows login, use `mssql+pyodbc://@SERVER/DB?driver=ODBC+Driver+18+for+SQL+Server&trusted_connection=yes`.
Use **Test connection** in the window (or `python -m analyzer test …`) to check it.

The tool only reads data; it runs exactly the query you give it. Use a read-only database account if you can.

### 2. The query

```toml
[query]
sql = """
SELECT order_id, order_date, region, revenue
FROM sales
WHERE order_date >= '2025-01-01'
"""
# or:  file = "queries/sales.sql"     (path relative to the report file)
# or:  table = "sales"                (whole table)
```

### 3. Cleaning

Column names are tidied first ("Order Date" becomes `order_date`). **Use these tidied names in every setting below.**

| Setting | What it does |
|---|---|
| `drop_duplicates`, `duplicate_subset` | Remove repeated rows (whole row, or rows that repeat the listed columns) |
| `date_columns` | Read mixed date formats (`2026-01-05`, `01/05/2026`, `2026/01/05`) |
| `numeric_columns` | Turn `$1,200.50`, `15%`, `300 USD` into numbers. Number-like text columns are also detected automatically |
| `title_case_columns` | Make labels consistent: `NORTH`, ` north ` → `North` |
| `required_columns` | Drop rows missing any of these |
| `min_values` | Drop impossible values, e.g. `{ units = 1 }` |
| `fill_missing` | Fill blanks, e.g. `{ region = "Unknown" }` |
| `outlier_columns`, `outlier_method`, `outlier_threshold`, `remove_outliers` | Find extreme values. `log_iqr` (default) suits money and counts; `iqr` and `zscore` are also available. Outliers are flagged in an `is_outlier` column unless `remove_outliers = true` |

Whitespace is always trimmed, and placeholders such as `N/A`, `null` and `-` always count as blank. Every change is listed in the **Cleaning Log**.

### 4. Analysis

```toml
[analysis]
date_column = "order_date"     # optional; turns on trends and period comparisons
time_grain = "month"           # day | week | month | quarter | year
dimensions = ["region", "product_category"]   # one chart + one slide each
top_n = 8                      # longer lists fold the rest into "Other"

[[analysis.measures]]          # the first measure drives the charts and findings
column = "revenue"
label = "Revenue"
agg = "sum"                    # sum | count | mean
format = "currency"            # currency | number | percent
```

Findings are produced automatically from the numbers:
- the latest period compared with the one before, and with the same period last year;
- the best period;
- the biggest contributor in each dimension;
- the fastest-growing and fastest-declining groups (recent periods compared with the ones before);
- data quality.

If the latest period isn't over yet (for example, the month is still running), it is marked *partial* and left out of the comparisons.

---

## Optional: let Claude write the summary

The built-in summary is written by rules, so it works offline and never sends data anywhere. For more natural wording, Claude can write the executive summary and recommendations instead:

1. Get an API key at [console.anthropic.com](https://console.anthropic.com) and add it to `.env` as `ANTHROPIC_API_KEY=…`.
2. Tick **Let Claude write the summary** in the window, set `use_ai_summary = true` in the report file, or pass `--ai` on the command line.

**What is sent:** only the computed figures: totals, the trend table, breakdown tables and the rule-based findings. **No raw or cleaned rows are sent.** Check your organisation's policy before you use this with sensitive data. If the call fails for any reason, the run carries on with the built-in summary. Slides and the dashboard say when the text came from Claude.

---

## Project layout

```
data-analyzer/
├── Run Data Analyzer.bat / .command   one-click launchers
├── reports/sample_sales.toml          example report (copy this)
├── analyzer/
│   ├── gui.py            the window
│   ├── pipeline.py       runs the steps in order
│   ├── query.py          step 1: database → DataFrame
│   ├── clean.py          step 2: cleaning + log
│   ├── analysis.py       totals, trends, breakdowns, findings, recommendations
│   ├── excel_report.py   step 3: workbook with live formulas and native charts
│   ├── dashboard_html.py step 4: interactive HTML dashboard
│   ├── presentation.py   step 5: PowerPoint deck
│   ├── ai_summary.py     optional Claude summary
│   ├── theme.py          colours used everywhere (swap in your brand here)
│   └── sample_data.py    builds the messy demo database
└── tests/                pytest suite (python -m pytest)
```

## Troubleshooting

| Problem | Fix |
|---|---|
| *"Python 3.11 or newer is needed"* | Install Python from python.org, then run the launcher again |
| Window doesn't open on Linux | `sudo apt install python3-tk`, or use the command line |
| *"The database driver … isn't installed"* | `pip install` the driver from the table above (inside `.venv` if you use the launchers: `.venv\Scripts\pip install pyodbc`) |
| *"Measure column 'x' isn't in the cleaned data"* | Use the tidied, lower_snake_case column name; the error lists the available ones |
| Excel says the file needs repair | Please report it with the report file (minus passwords) |
| Very large results | Excel holds about 1 million rows per sheet; anything beyond that is cut off, with a note on the Dashboard. Aggregate in SQL first for big tables |
