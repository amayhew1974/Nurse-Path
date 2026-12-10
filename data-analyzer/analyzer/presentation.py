"""Step 5: a PowerPoint deck of the findings, with native (editable) charts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from . import theme
from .analysis import Analysis, Finding
from .config import ReportConfig
from .formatting import full, short, signed_pct

FONT = "Calibri"
HEAD_FONT = "Calibri"
W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)
NAVY = RGBColor.from_string(theme.hex6(theme.ACCENT_DARK))
BLUE = RGBColor.from_string(theme.hex6(theme.PRIMARY))
INK = RGBColor.from_string(theme.hex6(theme.INK))
INK2 = RGBColor.from_string(theme.hex6(theme.INK_2))
GRID = RGBColor.from_string(theme.hex6(theme.GRID))
GREY = RGBColor.from_string(theme.hex6(theme.OTHER))
GOOD = RGBColor.from_string(theme.hex6(theme.GOOD))
BAD = RGBColor.from_string(theme.hex6(theme.BAD))
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TINT = RGBColor(0xF1, 0xF5, 0xFB)
ICE = RGBColor.from_string(theme.hex6(theme.ACCENT_LIGHT))

EXCEL_NUM = {"currency": '"$"#,##0', "number": "#,##0", "decimal": "#,##0.00", "percent": "0.0%"}
AXIS_NUM = {"currency": '[>=1000000]"$"0.0,,"M";[>=1000]"$"0,"K";"$"0',
            "number": '[>=1000000]0.0,,"M";[>=10000]0,"K";#,##0', "decimal": "0.0", "percent": "0%"}
LABEL_NUM = dict(AXIS_NUM, currency='[>=1000000]"$"0.0,,"M";[>=1000]"$"0.0,"K";"$"0', decimal="0.00")


def _change_runs(k, suffix: str):
    """'▲ +12.0%' coloured by whether the change is good news for this measure."""
    good = (k.change >= 0) == k.higher_is_better
    return [(("▲ " if k.change >= 0 else "▼ ") + signed_pct(k.change), {"color": GOOD if good else BAD, "bold": True}),
            (suffix, {"color": INK2})]


def _text(slide, x, y, w, h, paragraphs, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT,
          anchor=MSO_ANCHOR.TOP, font=FONT, space_after=0, name=None):
    """Add a text box. `paragraphs` is a string or a list of strings / lists of (text, overrides) runs."""
    box = slide.shapes.add_textbox(x, y, w, h)
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(paragraphs, str):
        paragraphs = [paragraphs]
    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        runs = [(para, {})] if isinstance(para, str) else para
        for text, opts in runs:
            r = p.add_run()
            r.text = text
            f = r.font
            f.name = opts.get("font", font)
            f.size = Pt(opts.get("size", size))
            f.bold = opts.get("bold", bold)
            f.color.rgb = opts.get("color", color)
    return box


def _rect(slide, x, y, w, h, fill, shape=MSO_SHAPE.RECTANGLE, name=None):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.fill.background()
    s.shadow.inherit = False
    if name:
        s.name = name
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = 0.06
    return s


def _number_badge(slide, x, y, n, fill=BLUE, size=Inches(0.5)):
    c = _rect(slide, x, y, size, size, fill, MSO_SHAPE.OVAL, name=f"Badge {n}")
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    r = p.add_run()
    r.text = str(n)
    r.font.size, r.font.bold, r.font.name = Pt(16), True, FONT
    r.font.color.rgb = WHITE
    return c


class DeckBuilder:
    def __init__(self, cfg: ReportConfig, a: Analysis):
        self.cfg, self.a = cfg, a
        self.prs = Presentation()
        self.prs.slide_width, self.prs.slide_height = W, H
        self.blank = self.prs.slide_layouts[6]
        self.page = 0

    # ---- frame ---------------------------------------------------------------------
    def _slide(self, dark=False):
        s = self.prs.slides.add_slide(self.blank)
        bg = s.background.fill
        bg.solid()
        bg.fore_color.rgb = NAVY if dark else WHITE
        self.page += 1
        if not dark:
            _text(s, MARGIN, H - Inches(0.45), Inches(8), Inches(0.3), self.cfg.name, size=10, color=INK2,
                  name="Footer")
            _text(s, W - MARGIN - Inches(1), H - Inches(0.45), Inches(1), Inches(0.3), str(self.page), size=10,
                  color=INK2, align=PP_ALIGN.RIGHT, name="Slide number")
        return s

    def _title(self, s, title, kicker=None):
        y = Inches(0.45)
        if kicker:
            _text(s, MARGIN, y, Inches(11), Inches(0.3), kicker.upper(), size=12, bold=True, color=BLUE, name="Kicker")
            y += Inches(0.35)
        _text(s, MARGIN, y, W - 2 * MARGIN, Inches(0.9), title, size=28, bold=True, color=INK, font=HEAD_FONT,
              name="Title")

    # ---- slides --------------------------------------------------------------------
    def title_slide(self):
        a, cfg = self.a, self.cfg
        s = self._slide(dark=True)
        _text(s, MARGIN, Inches(2.2), Inches(11.5), Inches(1.4), cfg.name, size=44, bold=True, color=WHITE,
              anchor=MSO_ANCHOR.BOTTOM, name="Title")
        sub = [cfg.subtitle] if cfg.subtitle else []
        if a.date_range:
            d0, d1 = a.date_range
            sub.append(f"Data from {d0.day} {d0:%B %Y} to {d1.day} {d1:%B %Y}")
        _text(s, MARGIN, Inches(3.8), Inches(11.5), Inches(1.0), sub, size=18, color=ICE, space_after=6,
              name="Subtitle")
        now = datetime.now()
        by = f"Prepared {now.day} {now:%B %Y}" + (f" · {cfg.author}" if cfg.author else "")
        _text(s, MARGIN, Inches(6.3), Inches(11), Inches(0.4), by, size=12, color=ICE, name="Byline")

    def summary_slide(self):
        a = self.a
        s = self._slide()
        self._title(s, "Executive summary", "Overview")
        items = a.executive_summary or [f.headline for f in a.findings][:5]
        y = Inches(1.75)
        step = Inches(min(0.95, 4.6 / max(len(items), 1)))
        for i, text in enumerate(items, start=1):
            _number_badge(s, MARGIN, y, i)
            _text(s, MARGIN + Inches(0.75), y, Inches(6.9), Inches(0.5), text, size=18, color=INK,
                  anchor=MSO_ANCHOR.MIDDLE, name=f"Summary point {i}")
            y += step
        # Hero number on the right.
        k = a.kpis[0]
        panel_x = Inches(8.6)
        _rect(s, panel_x, Inches(1.75), W - panel_x - MARGIN, Inches(4.6), TINT, MSO_SHAPE.ROUNDED_RECTANGLE,
              name="Hero panel")
        _text(s, panel_x + Inches(0.4), Inches(2.2), Inches(3.4), Inches(0.4), k.label.upper(), size=13, bold=True,
              color=INK2, name="Hero label")
        _text(s, panel_x + Inches(0.4), Inches(2.6), Inches(3.4), Inches(1.2), short(k.value, k.format), size=60,
              bold=True, color=NAVY, name="Hero value")
        lines = [k.note + (f" · {a.date_range[0]:%b %Y}–{a.date_range[1]:%b %Y}" if a.date_range else "")]
        if k.change is not None:
            lines.append(_change_runs(k, f" in the latest {a.time_grain}"))
        if k.target is not None:
            lines.append(f"Target {'≥' if k.higher_is_better else '≤'} {short(k.target, k.format)}")
        _text(s, panel_x + Inches(0.4), Inches(3.9), Inches(3.4), Inches(1.0), lines, size=14, color=INK2,
              space_after=4, name="Hero note")
        if a.narrative_source == "claude":
            _text(s, MARGIN, Inches(6.55), Inches(7.5), Inches(0.3),
                  "Summary written with Claude from the computed figures.", size=10, color=INK2)
        s.notes_slide.notes_text_frame.text = "\n".join(f"{f.headline}: {f.detail}" for f in a.findings)

    def kpi_slide(self):
        a = self.a
        s = self._slide()
        self._title(s, "Key numbers at a glance", "Headline figures")
        kpis = a.kpis[:6]
        cols = 3 if len(kpis) > 4 else max(len(kpis), 1)
        rows = (len(kpis) + cols - 1) // cols
        gap = Inches(0.3)
        cw = (W - 2 * MARGIN - gap * (cols - 1)) / cols
        ch = Inches(2.15) if rows > 1 else Inches(2.8)
        for i, k in enumerate(kpis):
            x = MARGIN + (cw + gap) * (i % cols)
            y = Inches(1.75) + (ch + gap) * (i // cols)
            _rect(s, int(x), int(y), int(cw), int(ch), TINT, MSO_SHAPE.ROUNDED_RECTANGLE, name=f"KPI card {i + 1}")
            pad = Inches(0.35)
            _text(s, int(x + pad), int(y + Inches(0.3)), int(cw - 2 * pad), Inches(0.35), k.label.upper(), size=12,
                  bold=True, color=INK2)
            _text(s, int(x + pad), int(y + Inches(0.65)), int(cw - 2 * pad), Inches(0.9), short(k.value, k.format),
                  size=44, bold=True, color=NAVY)
            basis = k.note + (f" · target {'≥' if k.higher_is_better else '≤'} {short(k.target, k.format)}"
                              if k.target is not None else "")
            note = ([_change_runs(k, f" vs prior {a.time_grain}")] if k.change is not None else []) + [basis]
            _text(s, int(x + pad), int(y + ch - Inches(0.75)), int(cw - 2 * pad), Inches(0.6), note, size=12,
                  color=INK2, space_after=2)
        s.notes_slide.notes_text_frame.text = "\n".join(f"{k.label}: {full(k.value, k.format)}" for k in a.kpis)

    def _commentary(self, s, findings: list[Finding], x, y, w, extra: list[str] | None = None):
        """Side panel. The first finding is already the slide title, so only its detail is repeated."""
        _rect(s, x, y, w, Inches(4.75), TINT, MSO_SHAPE.ROUNDED_RECTANGLE, name="Commentary panel")
        paras = []
        for i, f in enumerate(findings):
            if i > 0:
                paras.append([(f.headline, {"bold": True, "color": INK, "size": 15})])
            paras.append([(f.detail, {"color": INK2, "size": 14})])
        for e in extra or []:
            paras.append([(e, {"color": INK2, "size": 14})])
        _text(s, x + Inches(0.3), y + Inches(0.3), w - Inches(0.6), Inches(4.15), paras, space_after=8,
              name="Commentary")

    def _style_chart(self, chart, fmt):
        chart.font.name, chart.font.size = FONT, Pt(12)
        chart.font.color.rgb = INK2
        chart.has_legend = False
        chart.has_title = False  # the slide title already says what the chart shows
        va = chart.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = GRID
        va.format.line.fill.background()
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = AXIS_NUM[fmt], False
        ca = chart.category_axis
        ca.format.line.color.rgb = RGBColor.from_string(theme.hex6(theme.AXIS))
        ca.has_major_gridlines = False

    def trend_slide(self):
        a = self.a
        t = a.trend
        if t is None or len(t) < 2:
            return
        m = a.primary
        trend_findings = [f for f in a.findings if f.chart == "trend"]
        s = self._slide()
        self._title(s, trend_findings[0].headline if trend_findings else f"{m.label} over time", f"{m.label} trend")
        cd = CategoryChartData()
        cd.categories = [lbl + ("*" if p else "") for lbl, p in zip(t["label"], t["partial"])]
        cd.add_series(m.label, [round(float(v), 2) for v in t[m.key].fillna(0)], number_format=EXCEL_NUM[m.format])
        gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, MARGIN, Inches(1.75), Inches(8.0), Inches(4.75), cd)
        gf.name = "Trend chart"
        ch = gf.chart
        self._style_chart(ch, m.format)
        ser = ch.series[0]
        ser.smooth = False
        ser.format.line.color.rgb = BLUE
        ser.format.line.width = Pt(2.25)
        ser.marker.style, ser.marker.size = XL_MARKER_STYLE.CIRCLE, 6
        ser.marker.format.fill.solid()
        ser.marker.format.fill.fore_color.rgb = BLUE
        ser.marker.format.line.color.rgb = WHITE
        ch.category_axis.tick_labels.font.size = Pt(10)
        extra = []
        if a.partial_last_period:
            extra.append(f"* {t.iloc[-1]['label']} is not complete yet, so it is left out of comparisons.")
        self._commentary(s, trend_findings[:3], Inches(8.9), Inches(1.75), W - Inches(8.9) - MARGIN, extra)
        s.notes_slide.notes_text_frame.text = "\n".join(f.detail for f in trend_findings)

    def breakdown_slide(self, dim: str):
        a = self.a
        b = a.breakdowns[dim]
        if b.empty:
            return
        m = a.primary
        label = dim.replace("_", " ")
        related = [f for f in a.findings if f.chart == dim]
        s = self._slide()
        self._title(s, related[0].headline if related else f"{m.label} by {label}", f"{m.label} by {label}")
        cd = CategoryChartData()
        rows = b.iloc[::-1]  # PowerPoint draws bar charts bottom-up; reverse so the largest is on top
        cd.categories = [str(v) for v in rows[dim]]
        cd.add_series(m.label, [round(float(v), 2) for v in rows[m.key]], number_format=EXCEL_NUM[m.format])
        gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, MARGIN, Inches(1.75), Inches(8.0), Inches(4.75), cd)
        gf.name = f"{label.title()} chart"
        ch = gf.chart
        self._style_chart(ch, m.format)
        ch.value_axis.visible = False
        ch.value_axis.has_major_gridlines = False
        ch.plots[0].gap_width = 60
        ser = ch.series[0]
        ser.format.fill.solid()
        ser.format.fill.fore_color.rgb = BLUE
        for i, name in enumerate(rows[dim].astype(str)):
            if name == "Other":
                pt = ser.points[i]
                pt.format.fill.solid()
                pt.format.fill.fore_color.rgb = GREY
        plot = ch.plots[0]
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.number_format, dl.number_format_is_linked = LABEL_NUM[m.format], False
        dl.position = XL_LABEL_POSITION.OUTSIDE_END
        dl.font.size, dl.font.color.rgb = Pt(12), INK
        extra = []
        if "share" in b.columns and len(b) > 1:
            top3 = b.head(3)
            extra.append("Top contributors: " + ", ".join(
                f"{r[dim]} {r['share'] * 100:.0f}%" for _, r in top3.iterrows()) + ".")
        self._commentary(s, related[:2], Inches(8.9), Inches(1.75), W - Inches(8.9) - MARGIN, extra)
        s.notes_slide.notes_text_frame.text = "\n".join(f.detail for f in related)

    def quality_slide(self):
        q = self.a.quality
        s = self._slide()
        self._title(s, f"The analysis uses {q['rows_out']:,} clean rows out of {q['rows_in']:,}", "Data quality")
        stats = [("Rows from database", f"{q['rows_in']:,}"), ("Rows after cleaning", f"{q['rows_out']:,}"),
                 ("Rows removed", f"{q['rows_removed']:,}"), ("Outliers found", f"{q['outliers']:,}")]
        gap = Inches(0.3)
        cw = (W - 2 * MARGIN - gap * 3) / 4
        for i, (lbl, val) in enumerate(stats):
            x = int(MARGIN + (cw + gap) * i)
            _rect(s, x, Inches(1.75), int(cw), Inches(1.6), TINT, MSO_SHAPE.ROUNDED_RECTANGLE, name=f"Stat {i + 1}")
            _text(s, x + Inches(0.3), Inches(1.95), int(cw - Inches(0.6)), Inches(0.7), val, size=36, bold=True,
                  color=NAVY)
            _text(s, x + Inches(0.3), Inches(2.75), int(cw - Inches(0.6)), Inches(0.4), lbl, size=13, color=INK2)
        steps = [e for e in self.log if e[2] and e[0] != "Summary"]
        # Steps that removed or changed meaning come first; routine type conversions last.
        priority = {"Remove duplicates": 0, "Remove invalid values": 1, "Remove incomplete rows": 2, "Outliers": 3,
                    "Fill missing values": 4, "Standardize blanks": 5, "Standardize capitalization": 6}
        steps = sorted(steps, key=lambda e: (priority.get(e[0], 9), -e[2]))[:7]
        if steps:
            rows, cols = len(steps) + 1, 3
            tbl = s.shapes.add_table(rows, cols, MARGIN, Inches(3.65), W - 2 * MARGIN,
                                     Inches(0.36) * rows).table
            widths = [Inches(3.0), Inches(1.6), W - 2 * MARGIN - Inches(4.6)]
            for j, wdt in enumerate(widths):
                tbl.columns[j].width = int(wdt)
            for j, head in enumerate(["Cleaning step", "Rows", "What changed"]):
                self._cell(tbl.cell(0, j), head, bold=True, color=WHITE, fill=NAVY, right=j == 1)
            for i, (step, col, n, detail) in enumerate(steps, start=1):
                fill = WHITE if i % 2 else TINT
                self._cell(tbl.cell(i, 0), f"{step} ({col})" if col and not col.startswith("(") else step, fill=fill)
                self._cell(tbl.cell(i, 1), f"{n:,}", fill=fill, right=True)
                self._cell(tbl.cell(i, 2), detail, fill=fill)

    @staticmethod
    def _cell(cell, text, bold=False, color=INK, fill=WHITE, right=False):
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
        cell.margin_left = cell.margin_right = Inches(0.12)
        cell.margin_top = cell.margin_bottom = Inches(0.04)
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.RIGHT if right else PP_ALIGN.LEFT
        r = p.add_run()
        r.text = text
        r.font.size, r.font.bold, r.font.name = Pt(12), bold, FONT
        r.font.color.rgb = color

    def recommendations_slide(self):
        a = self.a
        s = self._slide(dark=True)
        _text(s, MARGIN, Inches(0.55), Inches(11), Inches(0.35), "NEXT STEPS", size=12, bold=True, color=ICE)
        _text(s, MARGIN, Inches(0.9), Inches(12), Inches(0.8), "Recommendations", size=36, bold=True, color=WHITE)
        recs = a.recommendations[:5]
        y = Inches(2.0)
        step = Inches(min(1.0, 4.8 / max(len(recs), 1)))
        for i, r in enumerate(recs, start=1):
            _number_badge(s, MARGIN, y, i, fill=BLUE)
            _text(s, MARGIN + Inches(0.75), y, Inches(11.2), Inches(0.5), r, size=18, color=WHITE,
                  anchor=MSO_ANCHOR.MIDDLE, name=f"Recommendation {i}")
            y += step
        s.notes_slide.notes_text_frame.text = "\n".join(a.recommendations)

    def build(self, path: Path, log: list[tuple] | None = None) -> Path:
        self.log = log or []
        self.title_slide()
        self.summary_slide()
        self.kpi_slide()
        self.trend_slide()
        for d in self.a.breakdowns:
            self.breakdown_slide(d)
        self.quality_slide()
        self.recommendations_slide()
        props = self.prs.core_properties
        props.title, props.author = self.cfg.name, self.cfg.author or "Data Analyzer"
        path.parent.mkdir(parents=True, exist_ok=True)
        self.prs.save(path)
        return path


def build_presentation(cfg: ReportConfig, a: Analysis, path: Path, log: list[tuple] | None = None) -> Path:
    return DeckBuilder(cfg, a).build(path, log)
