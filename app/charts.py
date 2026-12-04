"""Chart and table helpers for the project detail page (no Streamlit import).
MODULE: charts
PURPOSE: Build the S_Curve Plotly figure (PV, EV, AC, Status_Date marker and the
         BAC_current step line) and the Change_Order table with its totals
         (Req 11.5, 11.8, 25.9, 26.7, 26.8). Pure functions, unit-testable.
AUTHOR: Frankenstein Fiscal team
VERSION: 1.0
"""
from __future__ import annotations
from dataclasses import dataclass
import html
from datetime import date
from typing import Optional, Sequence
import plotly.graph_objects as go
from app.theme import PALETTE, plotly_template
from src.i18n import t
from src import evm
from src.evm import WeeklyPoint
from src.detail import PHOTO_DISCREPANCY, PHOTO_OK, PHOTO_PENDING, ReportMarker
from src.models import ChangeOrderRecord
from src.progress_series import GAP_AHEAD, GAP_BEHIND, PercentSeries, gap_label_key
from src.pv import ChangeOrderInput
Y_AXIS_TITLE = "USD"
# Legend names: the acronym and its meaning (Req 30.6).
NAME_PV = t("chart.pv", "en")
NAME_EV = t("chart.ev", "en")
NAME_AC = t("chart.ac", "en")
NAME_BAC = t("chart.bac", "en")
# Message key and text shown instead of the chart with fewer than 2 snapshot dates (Req 26.8).
MSG_NEED_SNAPSHOTS = "s_curve_need_snapshots"
MESSAGES: dict[str, str] = {
    MSG_NEED_SNAPSHOTS: ("Not enough history for an S-curve yet. Upload a weekly snapshots file "
                         "or save progress reports to give the ghost something to plot."),
}
FLAG_IN_EFFECT = "in effect"
FLAG_NOT_YET = "not yet in effect"
FLAG_NOT_COUNTED = "not counted"
@dataclass
class SCurve:
    """Either a figure or a message key (never both)."""
    figure: Optional[go.Figure] = None
    message_key: Optional[str] = None
def bac_step_points(
    bac_original: float,
    change_orders: Sequence[ChangeOrderInput],
    first: date,
    last: date,
) -> list[tuple[date, float]]:
    """BAC_current at `first` and at each approved Change_Order date inside (first, last]."""
    dates = sorted({c.date for c in change_orders
                    if c.status == "approved" and first < c.date <= last})
    return [(first, evm.bac_current(bac_original, change_orders, first))] + [
        (d, evm.bac_current(bac_original, change_orders, d)) for d in dates]
def build_s_curve_figure(
    series: Sequence[WeeklyPoint],
    status_date: date,
    bac_steps: Sequence[tuple[date, float]],
    pv_daily: Optional[Sequence[tuple[date, float]]] = None,
    lang: str = "en",
    orders: Sequence[ChangeOrderRecord] = (),
    reports: Sequence[ReportMarker] = (),
) -> SCurve:
    """S_Curve of cumulative PV, EV and AC in USD.
    PV is drawn daily from `pv_daily` when given, otherwise at the snapshot dates.
    EV and AC are drawn at the snapshot dates. BAC_current is a step line that
    changes on each approved Change_Order date. With fewer than 2 snapshot
    dates, returns a message key instead of a figure (Req 26.8).
    """
    if len({p.date for p in series}) < 2:
        return SCurve(message_key=MSG_NEED_SNAPSHOTS)
    fig = go.Figure()
    pv_x, pv_y = ([d for d, _ in pv_daily], [v for _, v in pv_daily]) if pv_daily else (
        [p.date for p in series], [p.pv for p in series])

    def end_label(count: int, text: str) -> list[str]:
        return [""] * (count - 1) + [text]      # direct label on the last point of a line

    fig.add_trace(go.Scatter(
        x=pv_x, y=pv_y, mode="lines+text", name=t("chart.pv", lang), text=end_label(len(pv_x), "PV"),
        textposition="middle right", textfont=dict(color=PALETTE["series_pv"]),
        line=dict(color=PALETTE["series_pv"], width=3, dash="solid")))
    dates = [p.date for p in series]
    fig.add_trace(go.Scatter(
        x=dates, y=[p.ev for p in series], mode="lines+markers+text", name=t("chart.ev", lang),
        text=end_label(len(dates), "EV"), textposition="top right",
        textfont=dict(color=PALETTE["alive"]),
        line=dict(color=PALETTE["alive"], width=3, dash="solid"),
        marker=dict(symbol="circle", size=7)))
    fig.add_trace(go.Scatter(
        x=dates, y=[p.ac for p in series], mode="lines+markers+text", name=t("chart.ac", lang),
        text=end_label(len(dates), "AC"), textposition="bottom right",
        textfont=dict(color=PALETTE["accent"]),
        line=dict(color=PALETTE["accent"], width=3, dash="dashdot"),
        marker=dict(symbol="diamond", size=8)))
    if bac_steps:
        last_x = max([p.date for p in series] + [d for d, _ in bac_steps] + [status_date])
        xs = [d for d, _ in bac_steps]
        ys = [v for _, v in bac_steps]
        if xs[-1] < last_x:               # extend the last level to the end of the chart
            xs.append(last_x)
            ys.append(ys[-1])
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=t("chart.bac", lang),
                                 line=dict(color=PALETTE["series_bac"], width=2, dash="dash",
                                           shape="hv")))
    add_report_markers(fig, reports, [(p.date, p.ev) for p in series], lang)
    add_change_order_lines(fig, orders, status_date, lang)
    iso = status_date.isoformat()
    fig.add_shape(type="line", x0=iso, x1=iso, y0=0, y1=1, xref="x", yref="paper",
                  line=dict(color=PALETTE["text"], width=1, dash="dot"), name="status_date")
    fig.add_annotation(x=iso, y=1, xref="x", yref="paper", text=t("chart.status_date", lang), showarrow=False,
                       yanchor="bottom", font=dict(color=PALETTE["muted"]))
    fig.update_layout(yaxis_title=Y_AXIS_TITLE, xaxis_title=t("chart.date", lang), template=plotly_template(),
                      legend=dict(orientation="h", yanchor="bottom", y=1.08),
                      margin=dict(l=10, r=40, t=50, b=10))
    return SCurve(figure=fig)
# --- Overlays: approved change orders and field progress reports ---------------------------------------------
REPORT_COMMENT_CHARS = 140
def change_order_label(co_id: str, amount_usd: float, lang: str = "en") -> str:
    """"CO-001 +USD 90.6K" (Spanish: "CO-001 +USD 90,6K"); M above one million."""
    sign = "+" if amount_usd >= 0 else "-"
    value = abs(amount_usd)
    number = f"{value / 1_000_000:.2f}M" if value >= 1_000_000 else f"{value / 1_000:.1f}K"
    if lang == "es":
        number = number.replace(".", ",")
    return f"{co_id} {sign}USD {number}"
def orders_in_effect(orders: Sequence[ChangeOrderRecord], status_date: date) -> list[ChangeOrderRecord]:
    """Approved orders dated on or before the Status_Date, oldest first. Pending and future orders are left out."""
    return sorted((o for o in orders if o.status == "approved" and o.date <= status_date),
                  key=lambda o: (o.date, o.co_id))
def add_change_order_lines(fig: go.Figure, orders: Sequence[ChangeOrderRecord], status_date: date,
                           lang: str = "en") -> None:
    """A dashed vertical line and a label at the date of each approved order in effect."""
    for i, o in enumerate(orders_in_effect(orders, status_date)):
        iso = o.date.isoformat()
        fig.add_shape(type="line", x0=iso, x1=iso, y0=0, y1=1, xref="x", yref="paper",
                      line=dict(color=PALETTE["zombie"], width=1.5, dash="dash"), name=f"co_{o.co_id}")
        fig.add_annotation(x=iso, y=0.97 - 0.09 * (i % 3), xref="x", yref="paper", showarrow=False,
                           text=change_order_label(o.co_id, o.amount_usd, lang), xanchor="left", yanchor="top",
                           font=dict(color=PALETTE["zombie"], size=12), bgcolor=PALETTE["surface"])
def report_tooltip(m: ReportMarker, lang: str = "en") -> str:
    """Hover text of one field report: date, package and reported %, comment and photo check result if any."""
    esc = lambda text: html.escape(str(text), quote=False)          # noqa: E731 - Plotly renders <br> only
    lines = [f"<b>{esc(t('chart.report_title', lang, date=m.date.isoformat()))}</b>",
             esc(t("chart.report_package", lang, code=m.wbs_code, percent=f"{m.percent:.1f}%"))]
    comment = m.comment.strip()
    if comment:
        short = comment if len(comment) <= REPORT_COMMENT_CHARS else comment[:REPORT_COMMENT_CHARS - 1] + "…"
        lines.append(esc(t("chart.report_comment", lang, comment=short)))
    if m.photo == PHOTO_OK:
        lines.append(esc(t("chart.report_photo_ok", lang, visible=f"{m.visible_percent or 0:.0f}%")))
    elif m.photo == PHOTO_DISCREPANCY:
        lines.append(esc(t("chart.report_photo_flag", lang, visible=f"{m.visible_percent or 0:.0f}%",
                           reported=f"{m.percent:.0f}%")))
    elif m.photo == PHOTO_PENDING:
        lines.append(esc(t("chart.report_photo_pending", lang)))
    return "<br>".join(lines)
def value_on_or_before(points: Sequence[tuple[date, float]], when: date) -> Optional[float]:
    """Value of the last point dated on or before `when`; None when there is none."""
    best: Optional[float] = None
    for d, v in points:
        if d <= when:
            best = v
    return best
def add_report_markers(fig: go.Figure, reports: Sequence[ReportMarker], curve: Sequence[tuple[date, float]],
                       lang: str = "en") -> None:
    """Markers on the actual curve at the date of each field report. `curve` is the actual line (date, y)."""
    xs, ys, texts, colors = [], [], [], []
    for m in reports:
        y = value_on_or_before(curve, m.date)
        if y is None:
            continue
        xs.append(m.date.isoformat())
        ys.append(y)
        texts.append(report_tooltip(m, lang))
        colors.append(PALETTE["flatline"] if m.photo == PHOTO_DISCREPANCY else PALETTE["text"])
    if not xs:
        return
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="markers", name=t("chart.reports", lang), hovertext=texts, hoverinfo="text",
        marker=dict(symbol="star", size=14, color=colors, line=dict(color=PALETTE["alive"], width=2))))
def gap_text(gap_points: Optional[float], lang: str = "en") -> str:
    """"ahead by X pts", "behind by X pts" or "on plan" for the Status_Date callout ("" without a gap)."""
    key = gap_label_key(gap_points)
    if key is None or gap_points is None:
        return ""
    return t(f"chart.gap_{key}", lang, pts=f"{abs(round(gap_points, 1)):.1f}")
def build_percent_figure(series: PercentSeries, status_date: date, lang: str = "en",
                         orders: Sequence[ChangeOrderRecord] = (),
                         reports: Sequence[ReportMarker] = ()) -> SCurve:
    """"Physical progress (%)" view: Planned % (PV / BAC) to the planned finish and Actual % (EV / BAC)
    up to the Status_Date, y-axis 0..100, a one-decimal label only on the last point and a gap callout.
    AC is never drawn here (Req 32.5). Fewer than 2 actual points returns the message key (Req 32.7)."""
    if len(series.actual) < 2 or not series.planned:
        return SCurve(message_key=MSG_NEED_SNAPSHOTS)
    fig = go.Figure()
    # A text label only on the last point (the Status_Date); every value stays in the hover tooltip.
    planned_text = [f"{v:.1f}%" if d == series.actual[-1][0] else "" for d, v in series.planned]
    actual_text = [""] * (len(series.actual) - 1) + [f"{series.actual[-1][1]:.1f}%"]
    hover = "%{x|%Y-%m-%d}: %{y:.1f}%<extra>%{fullData.name}</extra>"
    fig.add_trace(go.Scatter(
        x=[d for d, _ in series.planned], y=[v for _, v in series.planned], mode="lines+text",
        name=t("chart.planned_pct", lang), text=planned_text, textposition="bottom right",
        textfont=dict(color=PALETTE["series_pv"]), hovertemplate=hover,
        line=dict(color=PALETTE["series_pv"], width=3, dash="solid")))
    fig.add_trace(go.Scatter(
        x=[d for d, _ in series.actual], y=[v for _, v in series.actual], mode="lines+markers+text",
        name=t("chart.actual_pct", lang), text=actual_text, hovertemplate=hover,
        textposition="top left", textfont=dict(color=PALETTE["alive"]),
        line=dict(color=PALETTE["alive"], width=3, dash="solid"),
        marker=dict(symbol="circle", size=7)))
    add_report_markers(fig, reports, series.actual, lang)
    add_change_order_lines(fig, orders, status_date, lang)
    iso = status_date.isoformat()
    fig.add_shape(type="line", x0=iso, x1=iso, y0=0, y1=1, xref="x", yref="paper",
                  line=dict(color=PALETTE["text"], width=1, dash="dot"), name="status_date")
    callout = gap_text(series.gap_points, lang)
    if callout and series.gap_date is not None:
        key = gap_label_key(series.gap_points)
        color = PALETTE["alive"] if key == GAP_AHEAD else (
            PALETTE["flatline"] if key == GAP_BEHIND else PALETTE["muted"])
        fig.add_annotation(
            x=series.gap_date.isoformat(), y=series.actual[-1][1], xref="x", yref="y",
            text=f"{t('chart.gap_prefix', lang)}: {callout}", showarrow=True, arrowhead=2,
            arrowcolor=color, ax=-70, ay=-50, font=dict(color=color, size=14),
            bgcolor=PALETTE["surface"], bordercolor=color, borderwidth=1)
    fig.update_layout(yaxis=dict(title=t("chart.pct_axis", lang), range=[0, 100], ticksuffix="%"),
                      xaxis_title=t("chart.date", lang), template=plotly_template(),
                      legend=dict(orientation="h", yanchor="bottom", y=1.08),
                      margin=dict(l=10, r=40, t=50, b=10))
    return SCurve(figure=fig)
@dataclass
class ChangeOrderTable:
    rows: list[dict]
    bac_original: float
    bac_current: float
    approved_total: float            # approved orders in effect at the Status_Date (may be negative)
    pending_total: float
def change_order_flag(status: str, order_date: date, status_date: date) -> str:
    """"in effect", "not yet in effect" (approved after the Status_Date) or "not counted" (pending)."""
    if status == "pending":
        return FLAG_NOT_COUNTED
    return FLAG_IN_EFFECT if order_date <= status_date else FLAG_NOT_YET
def change_order_table(
    orders: Sequence[ChangeOrderRecord],
    bac_original: float,
    status_date: date,
) -> ChangeOrderTable:
    """Rows with a flag per order plus BAC_original, BAC_current, Approved_Total and Pending_Total."""
    inputs = [ChangeOrderInput(amount=o.amount_usd, date=o.date, status=o.status, wbs_code=o.wbs_code)
              for o in orders]
    rows = [{
        "co_id": o.co_id,
        "wbs_code": o.wbs_code,
        "description": o.description,
        "amount_usd": o.amount_usd,
        "status": o.status,
        "date": o.date.isoformat(),
        "flag": change_order_flag(o.status, o.date, status_date),
    } for o in sorted(orders, key=lambda o: (o.date, o.co_id))]
    return ChangeOrderTable(
        rows=rows,
        bac_original=bac_original,
        bac_current=evm.bac_current(bac_original, inputs, status_date),
        approved_total=sum(o.amount_usd for o in orders
                           if o.status == "approved" and o.date <= status_date),
        pending_total=sum(o.amount_usd for o in orders if o.status == "pending"),
    )
