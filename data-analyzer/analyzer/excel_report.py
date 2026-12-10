"""Step 3: the Excel workbook (data, live-formula summary, dashboard sheet with native charts)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.marker import Marker
from openpyxl.chart.series import DataPoint
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from . import theme
from .analysis import PERIOD_COLUMN, Analysis
from .clean import CleanResult, to_excel_safe
from .config import ReportConfig
from .formatting import EXCEL_FORMATS

EXCEL_MAX_ROWS = 1_048_575
COMPACT = {
    "currency": '[>=1000000]"$"0.0,,"M";[>=1000]"$"0.0,"K";"$"#,##0',
    "number": '[>=1000000]0.0,,"M";[>=10000]0.0,"K";#,##0',
    "decimal": "#,##0.00",
    "percent": "0.0%",
}

HEADER_FILL = PatternFill("solid", fgColor=theme.hex6(theme.ACCENT_DARK))
HEADER_FONT = Font(name=theme.FONT, bold=True, color="FFFFFF")
TITLE_FONT = Font(name=theme.FONT, size=18, bold=True, color=theme.hex6(theme.INK))
SUB_FONT = Font(name=theme.FONT, size=10, color=theme.hex6(theme.INK_2))
SECTION_FONT = Font(name=theme.FONT, size=12, bold=True, color=theme.hex6(theme.ACCENT_DARK))
BODY_FONT = Font(name=theme.FONT, size=10, color=theme.hex6(theme.INK))
THIN = Side(style="thin", color=theme.hex6(theme.GRID))


def _measure_fmt(fmt: str, agg: str) -> str:
    if fmt == "currency" and agg == "mean":
        return '"$"#,##0.00'
    return EXCEL_FORMATS[fmt]


def _autosize(ws, df: pd.DataFrame, start_col: int = 1, max_width: int = 45) -> None:
    for i, col in enumerate(df.columns):
        sample = [len(str(v)) for v in df[col].head(200) if v is not None]
        width = max([len(str(col))] + sample) + 2
        ws.column_dimensions[get_column_letter(start_col + i)].width = min(max(width, 9), max_width)


def _write_table(ws, df: pd.DataFrame, name: str, start_row: int = 1, formats: dict[str, str] | None = None) -> None:
    """Write a DataFrame as a formatted Excel table with filters and a frozen header."""
    formats = formats or {}
    safe = to_excel_safe(df)
    cols = [str(c) for c in safe.columns]
    for j, c in enumerate(cols, start=1):
        ws.cell(row=start_row, column=j, value=c)
    for i, row in enumerate(safe.itertuples(index=False), start=start_row + 1):
        for j, v in enumerate(row, start=1):
            ws.cell(row=i, column=j, value=v)
    last_row = start_row + max(len(safe), 1)
    for j, c in enumerate(cols, start=1):
        fmt = formats.get(c)
        if fmt is None and pd.api.types.is_datetime64_any_dtype(df[df.columns[j - 1]]):
            fmt = "yyyy-mm-dd"
        if fmt:
            for r in range(start_row + 1, last_row + 1):
                ws.cell(row=r, column=j).number_format = fmt
    ref = f"A{start_row}:{get_column_letter(len(cols))}{last_row}"
    table = Table(displayName=name, ref=ref)
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(table)
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    _autosize(ws, safe)


def _header_row(ws, row: int, values: list[str], col: int = 1) -> None:
    for j, v in enumerate(values, start=col):
        c = ws.cell(row=row, column=j, value=v)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _style_axes(chart) -> None:
    for axis in (chart.x_axis, chart.y_axis):
        axis.delete = False  # openpyxl hides axes by default in recent Excel builds
        axis.majorTickMark = "none"
        axis.minorTickMark = "none"
        axis.graphicalProperties = GraphicalProperties(ln=LineProperties(solidFill=theme.hex6(theme.AXIS)))
    chart.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill=theme.hex6(theme.GRID)))
    chart.x_axis.majorGridlines = None


class WorkbookBuilder:
    def __init__(self, cfg: ReportConfig, raw: pd.DataFrame, cleaned: CleanResult, analysis: Analysis):
        self.cfg, self.raw, self.cleaned, self.a = cfg, raw, cleaned, analysis
        self.wb = Workbook()
        self.notes: list[str] = []

    # ---- data sheets -------------------------------------------------------------
    def _clean_sheet(self):
        ws = self.wb.create_sheet("Clean Data")
        df = self.cleaned.data
        if len(df) > EXCEL_MAX_ROWS:
            self.notes.append(f"Clean data has {len(df):,} rows; only the first {EXCEL_MAX_ROWS:,} fit in Excel.")
            df = df.head(EXCEL_MAX_ROWS)
        formats = {}
        for m in self.a.measures:
            if m.agg in ("sum", "mean"):
                formats[m.column] = _measure_fmt(m.format, "sum") if m.format != "currency" else '"$"#,##0.00'
        _write_table(ws, df, "CleanData", formats=formats)
        self.n = max(len(df), 1)
        self.col_letter = {c: get_column_letter(i + 1) for i, c in enumerate(df.columns)}
        return ws

    def _raw_sheet(self):
        ws = self.wb.create_sheet("Raw Data")
        df = self.raw
        if len(df) > EXCEL_MAX_ROWS:
            self.notes.append(f"Raw data has {len(df):,} rows; only the first {EXCEL_MAX_ROWS:,} fit in Excel.")
            df = df.head(EXCEL_MAX_ROWS)
        # Column names straight from the query; make them unique and non-blank for the table.
        df = df.copy()
        seen: dict[str, int] = {}
        cols = []
        for c in df.columns:
            c = str(c) or "column"
            seen[c] = seen.get(c, 0) + 1
            cols.append(c if seen[c] == 1 else f"{c} ({seen[c]})")
        df.columns = cols
        _write_table(ws, df, "RawData")

    def _log_sheet(self):
        ws = self.wb.create_sheet("Cleaning Log")
        ws["A1"] = "Cleaning Log"
        ws["A1"].font = TITLE_FONT
        ws["A2"] = "Every change made between the Raw Data and Clean Data sheets, in the order it was applied."
        ws["A2"].font = SUB_FONT
        log = self.cleaned.log_frame.rename(columns={
            "step": "Step", "column": "Column", "rows_affected": "Rows affected", "detail": "Detail"})
        _write_table(ws, log, "CleaningLog", start_row=4, formats={"Rows affected": "#,##0"})
        ws.column_dimensions["D"].width = 90

    # ---- formulas ----------------------------------------------------------------
    def _rng(self, column: str) -> str:
        L = self.col_letter[column]
        return f"'Clean Data'!${L}$2:${L}${self.n + 1}"

    def _total_formula(self, m) -> str:
        r = self._rng(m.column)
        if m.agg == "rate":
            return f"=IFERROR(SUM({r})/SUM({self._rng(m.denominator)})*{m.per:g},\"\")"
        return {"sum": f"=SUM({r})", "count": f"=COUNTA({r})", "mean": f"=IFERROR(AVERAGE({r}),\"\")"}[m.agg]

    def _filtered_formula(self, m, key_col: str, key_cell: str) -> str:
        """Measure for rows where key_col equals key_cell. SUMPRODUCT gives an exact text match
        (SUMIFS would read keys like '2026-01' as dates)."""
        r, k = self._rng(m.column), self._rng(key_col)
        match = f"--({k}={key_cell})"
        if m.agg == "sum":
            return f"=SUMPRODUCT({match},{r})"
        if m.agg == "count":
            return f"=SUMPRODUCT({match},--({r}<>\"\"))"
        if m.agg == "rate":
            d = self._rng(m.denominator)
            return f"=IFERROR(SUMPRODUCT({match},{r})/SUMPRODUCT({match},{d})*{m.per:g},\"\")"
        return f"=IFERROR(SUMPRODUCT({match},{r})/SUMPRODUCT({match},--({r}<>\"\")),\"\")"

    # ---- summary -----------------------------------------------------------------
    def _summary_sheet(self):
        ws = self.wb.create_sheet("Summary", 0)
        a, cfg = self.a, self.cfg
        ws["A1"] = f"{cfg.name}: Summary"
        ws["A1"].font = TITLE_FONT
        ws["A2"] = ("Every figure on this sheet is a live formula over the Clean Data sheet: edit the data "
                    "and it recalculates.")
        ws["A2"].font = SUB_FONT
        ws.column_dimensions["A"].width = 30
        for c in "BCDEFG":
            ws.column_dimensions[c].width = 18

        row = 4
        ws.cell(row=row, column=1, value="Key figures").font = SECTION_FONT
        row += 1
        _header_row(ws, row, ["Measure", "Value", "Change vs prior period"])
        self.kpi_cells: dict[str, str] = {}
        self.kpi_change_cells: dict[str, str] = {}
        kpi_rows_start = row + 1
        for m in a.measures:
            row += 1
            ws.cell(row=row, column=1, value=f"{m.label} ({m.basis.lower()})")
            c = ws.cell(row=row, column=2, value=self._total_formula(m))
            c.number_format = _measure_fmt(m.format, m.agg)
            self.kpi_cells[m.key] = f"Summary!$B${row}"
            self.kpi_change_cells[m.key] = f"Summary!$C${row}"
        row += 1
        ws.cell(row=row, column=1, value="Rows analysed")
        ws.cell(row=row, column=2, value=f"=ROWS({self._rng(self.cleaned.data.columns[0])})").number_format = "#,##0"
        self.kpi_cells["_rows"] = f"Summary!$B${row}"
        for r in range(kpi_rows_start, row + 1):
            for col in (1, 2, 3):
                ws.cell(row=r, column=col).border = Border(bottom=THIN)
                ws.cell(row=r, column=col).font = BODY_FONT

        # Trend table
        self.trend_ref = None
        if a.trend is not None and PERIOD_COLUMN in self.col_letter:
            row += 2
            ws.cell(row=row, column=1, value=f"By {a.time_grain}").font = SECTION_FONT
            row += 1
            _header_row(ws, row, ["Period key", "Period"] + [m.label for m in a.measures])
            ws.column_dimensions["A"].width = 30
            header = row
            first = row + 1
            for _, t in a.trend.iterrows():
                row += 1
                ws.cell(row=row, column=1, value=str(t[PERIOD_COLUMN]))
                label = t["label"] + (" (partial)" if t["partial"] else "")
                ws.cell(row=row, column=2, value=label)
                for j, m in enumerate(a.measures, start=3):
                    c = ws.cell(row=row, column=j, value=self._filtered_formula(m, PERIOD_COLUMN, f"$A{row}"))
                    c.number_format = _measure_fmt(m.format, m.agg)
            last = row
            self.trend_ref = (header, first, last)
            # Change vs prior period uses the last two complete periods.
            complete_last = last - 1 if a.partial_last_period else last
            if complete_last - 1 >= first:
                for j, m in enumerate(a.measures, start=3):
                    L = get_column_letter(j)
                    cell = ws[self.kpi_change_cells[m.key].split("!")[1].replace("$", "")]
                    cell.value = f"=IFERROR({L}{complete_last}/{L}{complete_last - 1}-1,\"\")"
                    cell.number_format = '+0.0%;-0.0%;0.0%'
                period_name = a.trend.iloc[complete_last - first]["label"]
                ws.cell(row=kpi_rows_start - 1, column=3, value=f"Change: {period_name} vs prior")

        # Breakdown tables
        self.breakdown_refs: dict[str, tuple[int, int, int]] = {}
        m0 = a.primary
        for dim, b in a.breakdowns.items():
            row += 2
            ws.cell(row=row, column=1, value=f"{m0.label} by {dim.replace('_', ' ')}").font = SECTION_FONT
            row += 1
            heads = [dim.replace("_", " ").title(), m0.label] + (["Share"] if "share" in b.columns else [])
            _header_row(ws, row, heads)
            header = row
            first = row + 1
            for _, br in b.iterrows():
                row += 1
                member = str(br[dim])
                ws.cell(row=row, column=1, value=member)
                if member == "Other" and m0.additive:
                    f = f"={self._total_formula(m0)[1:]}-SUM(B{first}:B{row - 1})"
                else:
                    key = '""' if member == "(blank)" else f"$A{row}"
                    f = self._filtered_formula(m0, dim, key)
                c = ws.cell(row=row, column=2, value=f)
                c.number_format = _measure_fmt(m0.format, m0.agg)
            last = row
            if "share" in b.columns:
                for r in range(first, last + 1):
                    c = ws.cell(row=r, column=3, value=f"=IFERROR(B{r}/SUM($B${first}:$B${last}),0)")
                    c.number_format = "0.0%"
            self.breakdown_refs[dim] = (header, first, last)
        return ws

    # ---- dashboard ----------------------------------------------------------------
    def _dashboard_sheet(self, summary):
        ws = self.wb.create_sheet("Dashboard", 0)
        a, cfg = self.a, self.cfg
        ws.sheet_view.showGridLines = False
        ws.sheet_properties.tabColor = theme.hex6(theme.PRIMARY)
        ws.column_dimensions["A"].width = 2
        for i in range(2, 30):
            ws.column_dimensions[get_column_letter(i)].width = 10.5

        ws["B1"] = cfg.name
        ws["B1"].font = Font(name=theme.FONT, size=22, bold=True, color=theme.hex6(theme.INK))
        ws.row_dimensions[1].height = 34
        sub = cfg.subtitle
        if a.date_range:
            sub += f"  ·  {a.date_range[0]:%d %b %Y} to {a.date_range[1]:%d %b %Y}"
        sub += f"  ·  Generated {datetime.now():%d %b %Y %H:%M}"
        ws["B2"] = sub.strip("  ·")
        ws["B2"].font = SUB_FONT

        # KPI tiles: three columns each.
        tiles = [(m.label, self.kpi_cells[m.key], m.format, self.kpi_change_cells.get(m.key)) for m in a.measures]
        tiles.append(("Rows analysed", self.kpi_cells["_rows"], "number", None))
        tile_fill = PatternFill("solid", fgColor="F3F7FD")
        col = 2
        for label, ref, fmt, change_ref in tiles[:6]:
            ws.merge_cells(start_row=4, start_column=col, end_row=4, end_column=col + 2)
            ws.merge_cells(start_row=5, start_column=col, end_row=5, end_column=col + 2)
            ws.merge_cells(start_row=6, start_column=col, end_row=6, end_column=col + 2)
            c = ws.cell(row=4, column=col, value=label.upper())
            c.font = Font(name=theme.FONT, size=9, bold=True, color=theme.hex6(theme.INK_2))
            v = ws.cell(row=5, column=col, value=f"={ref}")
            v.font = Font(name=theme.FONT, size=22, bold=True, color=theme.hex6(theme.ACCENT_DARK))
            v.number_format = COMPACT[fmt]
            if change_ref:
                ch = ws.cell(row=6, column=col,
                             value=f'=IF({change_ref}="","",TEXT({change_ref},"+0.0%;-0.0%")&" vs prior {a.time_grain}")')
                ch.font = Font(name=theme.FONT, size=9, color=theme.hex6(theme.INK_2))
            for r in (4, 5, 6):
                for cc in range(col, col + 3):
                    ws.cell(row=r, column=cc).fill = tile_fill
                ws.cell(row=r, column=col).alignment = Alignment(horizontal="left", vertical="center", indent=1)
            col += 3
        ws.row_dimensions[5].height = 34

        anchor_row = 8
        m0 = a.primary
        if self.trend_ref:
            header, first, last = self.trend_ref
            ch = LineChart()
            ch.title = f"{m0.label} by {a.time_grain}" + (" (last period partial)" if a.partial_last_period else "")
            ch.style = 2
            ch.height, ch.width = 8, 36.4
            ch.legend = None
            data = Reference(summary, min_col=3, min_row=header, max_row=last)
            cats = Reference(summary, min_col=2, min_row=first, max_row=last)
            ch.add_data(data, titles_from_data=True)
            ch.set_categories(cats)
            s = ch.series[0]
            s.graphicalProperties.line.solidFill = theme.hex6(theme.PRIMARY)
            s.graphicalProperties.line.width = 28575  # 2.25pt
            s.marker = Marker(symbol="circle", size=5)
            s.marker.graphicalProperties = GraphicalProperties(solidFill=theme.hex6(theme.PRIMARY))
            s.marker.graphicalProperties.line.solidFill = theme.hex6(theme.PRIMARY)
            s.smooth = False
            _style_axes(ch)
            ch.y_axis.numFmt = COMPACT[m0.format]
            ch.y_axis.title = None
            ws.add_chart(ch, f"B{anchor_row}")
            anchor_row += 17

        # Breakdown bars, two per row.
        positions = ["B", "K"]  # charts sit in a two-column grid under the trend
        for i, (dim, (header, first, last)) in enumerate(self.breakdown_refs.items()):
            bc = BarChart()
            bc.type = "bar"
            bc.style = 2
            bc.title = f"{m0.label} by {dim.replace('_', ' ')}"
            bc.height, bc.width = 8, 17.5
            bc.legend = None
            bc.gapWidth = 60
            data = Reference(summary, min_col=2, min_row=header, max_row=last)
            cats = Reference(summary, min_col=1, min_row=first, max_row=last)
            bc.add_data(data, titles_from_data=True)
            bc.set_categories(cats)
            s = bc.series[0]
            s.graphicalProperties.solidFill = theme.hex6(theme.PRIMARY)
            s.graphicalProperties.line.noFill = True
            members = list(a.breakdowns[dim][dim].astype(str))
            if "Other" in members:
                pt = DataPoint(idx=members.index("Other"))
                pt.graphicalProperties.solidFill = theme.hex6(theme.OTHER)
                pt.graphicalProperties.line.noFill = True
                s.dPt.append(pt)
            s.dLbls = DataLabelList()
            s.dLbls.showVal = True
            for flag in ("showSerName", "showCatName", "showLegendKey", "showPercent"):
                setattr(s.dLbls, flag, False)
            _style_axes(bc)
            bc.x_axis.scaling.orientation = "maxMin"  # largest at the top
            bc.y_axis.numFmt = COMPACT[m0.format]
            bc.y_axis.majorGridlines = None
            bc.y_axis.delete = True
            ws.add_chart(bc, f"{positions[i % 2]}{anchor_row}")
            if i % 2 == 1:
                anchor_row += 17
        if len(self.breakdown_refs) % 2 == 1:
            anchor_row += 17

        # Findings and recommendations
        r = anchor_row
        ws.cell(row=r, column=2, value="Key findings").font = SECTION_FONT
        for f in a.findings:
            r += 1
            ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=18)
            c = ws.cell(row=r, column=2, value=f"•  {f.headline}. {f.detail}")
            c.font = BODY_FONT
            c.alignment = Alignment(wrap_text=True, vertical="top")
            ws.row_dimensions[r].height = 28
        r += 2
        ws.cell(row=r, column=2, value="Recommended next steps").font = SECTION_FONT
        for rec in a.recommendations:
            r += 1
            ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=18)
            c = ws.cell(row=r, column=2, value=f"→  {rec}")
            c.font = BODY_FONT
            c.alignment = Alignment(wrap_text=True, vertical="top")
            ws.row_dimensions[r].height = 28
        if a.narrative_source == "claude":
            r += 2
            ws.cell(row=r, column=2, value="Findings written with Claude from the computed figures; check before sharing.").font = SUB_FONT
        for note in self.notes:
            r += 1
            ws.cell(row=r, column=2, value=f"Note: {note}").font = SUB_FONT
        ws.sheet_view.zoomScale = 90
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_area = f"A1:S{r + 1}"
        return ws

    def build(self, path: Path) -> Path:
        default = self.wb.active
        self._clean_sheet()
        summary = self._summary_sheet()
        self._raw_sheet()
        self._log_sheet()
        self._dashboard_sheet(summary)
        self.wb.remove(default)
        # Order: Dashboard, Summary, Clean Data, Raw Data, Cleaning Log
        order = ["Dashboard", "Summary", "Clean Data", "Raw Data", "Cleaning Log"]
        self.wb._sheets = [self.wb[n] for n in order]
        self.wb.active = 0
        self.wb.calculation.fullCalcOnLoad = True
        props = self.wb.properties
        props.title, props.creator = self.cfg.name, self.cfg.author or "Data Analyzer"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.wb.save(path)
        return path


def build_workbook(cfg: ReportConfig, raw: pd.DataFrame, cleaned: CleanResult, analysis: Analysis, path: Path) -> Path:
    return WorkbookBuilder(cfg, raw, cleaned, analysis).build(path)
