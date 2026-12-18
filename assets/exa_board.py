"""exa_board — the house look for every Exasol dashboard ("Decision Intelligence").

Approved by the user 2026-12-17 on am-revenue ("this is wonderful ... keep this
view forever whenever I create a dashboard"). Every new board imports this module
instead of copying CSS, so the look cannot drift and one fix lands everywhere:
deploy_dashboard.py pushes it into each app workspace on every deploy.

WHAT A BOARD GETS FROM HERE
  * The page: brand bar (logo, live pill, Refresh, Share), title + pitch, source
    chips, filter row, mono caption, white HEADLINE card with sparkline and
    "Recommended move", KPI strip, Insights | Action plan, 2x2 charts, tables,
    "What this data cannot tell you", footer.          -> page(...)
  * Units. Every amount goes through money(); every rate through pct(); counts
    through count(); durations through days(). The currency symbol is ONE setting:
        set_currency("$")      known currency   -> $2.91M, axis "Revenue ($)"
        set_currency(None,     not recorded     -> 2.91M, and a note under the
                     note=...)                     KPI strip says why
    Never guess a symbol the data does not record (user rule, 2026-12-17).
  * A federated cache: FederatedCache runs one query, keeps the rows for N
    minutes, warms at start and survives a failed refresh. Use it whenever a
    source sits behind a virtual schema (~6 s per Databricks/Snowflake trip).

WHAT A BOARD STILL WRITES ITSELF: its SQL, its derivations, its tiles, its
insight rules (deterministic, gated on spread) and its four figures.
"""
import threading
import time
from datetime import date

import plotly.graph_objects as go
from dash import dcc, html

# --- brand tokens ----------------------------------------------------------------
INK, INK_2, MUTED = "#002E40", "#1D3A4A", "#5B6B75"
LINE = "rgba(11,23,48,0.14)"
EXA_NAVY, EXA_GREEN = "#002E40", "#5FC33B"
RISK = "#F0857D"          # the one chart colour that means "act on this"
NEUTRAL = "#9DB8C6"       # every ordinary bar: Exasol navy, softened
HEALTHY = "#9BD67F"       # clearly better than the baseline: Exasol green, softened
SUBJECT = "#002E40"       # the series the board's question is about
REST = "#C9D7DF"          # everything else in a stacked split
PLATFORM = {"Exasol": EXA_GREEN, "Databricks": "#F26B3A", "Snowflake": "#29B5E8",
            "S3": "#8C6BB1", "MongoDB": "#3F9142", "PostgreSQL": "#336791"}
EXASOL_LOGO = "data:image/svg+xml;base64,PD94bWwgdmVyc2lvbj0iMS4wIiBlbmNvZGluZz0iVVRGLTgiIHN0YW5kYWxvbmU9Im5vIj8+PCFET0NUWVBFIHN2ZyBQVUJMSUMgIi0vL1czQy8vRFREIFNWRyAxLjEvL0VOIiAiaHR0cDovL3d3dy53My5vcmcvR3JhcGhpY3MvU1ZHLzEuMS9EVEQvc3ZnMTEuZHRkIj48c3ZnIHdpZHRoPSIxMDAlIiBoZWlnaHQ9IjEwMCUiIHZpZXdCb3g9IjAgMCAzNzYzIDE1MTMiIHZlcnNpb249IjEuMSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIiB4bWxuczp4bGluaz0iaHR0cDovL3d3dy53My5vcmcvMTk5OS94bGluayIgeG1sOnNwYWNlPSJwcmVzZXJ2ZSIgeG1sbnM6c2VyaWY9Imh0dHA6Ly93d3cuc2VyaWYuY29tLyIgc3R5bGU9ImZpbGwtcnVsZTpldmVub2RkO2NsaXAtcnVsZTpldmVub2RkO3N0cm9rZS1saW5lam9pbjpyb3VuZDtzdHJva2UtbWl0ZXJsaW1pdDoyOyI+PHJlY3QgaWQ9IkV4YXNvbF9Mb2dvXzIwMjVfRGFyayIgeD0iMS4zNzgiIHk9IjIuMTQ2IiB3aWR0aD0iMzc1OC40NyIgaGVpZ2h0PSIxNTA2Ljg1IiBzdHlsZT0iZmlsbDpub25lOyIvPjxnPjxwYXRoIGQ9Ik0xODguMjc4LDM1MC43MTVsMCw3OTUuMTkybDQ5My45MjUsLTBsMCwtMTI0LjQ1OWwtMzQ5LjQ5MiwwbDAsLTIxMy43NzVsMjY3Ljc0MiwwbDAsLTEyNC4yMzNsLTI2Ny43NDIsMGwwLC0yMDguNWwzMzEuNTc1LDBsMCwtMTI0LjIyNWwtNDc2LjAwOCwwWiIgc3R5bGU9ImZpbGw6IzAwMmU0MDtmaWxsLXJ1bGU6bm9uemVybzsiLz48cGF0aCBkPSJNMTY5NS4zMSwxMDM2Ljg0YzkzLjE0MSwzLjIyNSAxNzEuMjc1LC02OS42NTggMTc0LjUxNiwtMTYyLjgwOGMwLjIyNSwtNC4yIDAuMjI1LC04LjQxNyAwLC0xMi42MjVjMS4yNzUsLTkzLjcwOSAtNzMuNjU4LC0xNzAuNzE3IC0xNjcuMzY2LC0xNzEuOTkybC03LjE1LDBjLTkyLjUwOSwtMy4wOTIgLTE3MC4wMTcsNjkuMzc1IC0xNzMuMTM0LDE2MS44OTJsMCwxMC4xYy0yLjcsOTQuMTgzIDcxLjQ1OSwxNzIuNzMzIDE2NS42NSwxNzUuNDMzbDcuNDg0LDBabTE3NS42NjYsMjguMDE3Yy0zNy42NTgsNjEuNzY2IC0xMTkuODY2LDkzLjIyNSAtMTkwLjEzMyw5My4yMjVjLTE1Mi43LC0wIC0yODcuMDMzLC0xMTQuODA5IC0yODcuMDMzLC0yOTUuNTI1Yy02LjIsLTE1Ni4xMTcgMTE1LjMzMywtMjg3LjcwOSAyNzEuNDUsLTI5My45MDljMC4xNDEsMCAwLjI4MywtMC4wMDggMC40MjUsLTAuMDE2bDE1LjE1OCwtMGM2OC44OTIsLTAgMTUxLjMyNSwyNy43OTEgMTkwLjEzMyw5MS44NWwwLC04MC4xMzRsMTIzLjUzNCwwbC0wLDU2NS41NjdsLTEyMy41MzQsMGwwLC04MS4wNThaIiBzdHlsZT0iZmlsbDojMDAyZTQwO2ZpbGwtcnVsZTpub256ZXJvOyIvPjxwYXRoIGQ9Ik0yMTcwLjg2LDk3NS43NTRjNDIuNDA5LDM5LjUgOTcuNzU5LDYyLjE5MiAxNTUuNjg0LDYzLjgzNGM0MC4xOTEsLTAgNzQuODU4LC0xNy45MDkgNzQuODU4LC01MS42NjdjLTAsLTg0Ljk1OCAtMjc3LjYxNywtNzMuOTMzIC0yNzcuNjE3LC0yNTcuNDA4YzAsLTEwNi41NDIgOTUuMDY3LC0xNjguMDg0IDIxOC4zNzUsLTE2OC4wODRjMTI4LjgyNSwwIDE5MS41MDksNjQuOTg0IDE5MS41MDksNjQuOTg0bC01Mi41ODQsMTA1LjE2NmMtMzkuNDkxLC0zMi4yODMgLTg5LjA2NiwtNDkuNjc1IC0xNDAuMDc1LC00OS4xMzNjLTM2Ljk2NiwtMCAtNzIuNzkxLDE1LjYwOCAtNzIuNzkxLDUxLjQzM2MtMCw4MC42IDI3Ny44NSw3MC40OTIgMjc3Ljg1LDI1NC4xOTJjLTAsOTUuMyAtODIuODkyLDE3MS4zIC0yMTguNjA5LDE3MS4zYy04MS44ODMsMS41NzUgLTE2MS4yMzMsLTI4LjQ0MiAtMjIxLjU4MywtODMuODA4bDY0Ljk4MywtMTAwLjgwOVoiIHN0eWxlPSJmaWxsOiMwMDJlNDA7ZmlsbC1ydWxlOm5vbnplcm87Ii8+PHBhdGggZD0iTTI5MzIuMywxMDM5LjU5YzkzLjg0MSwtMC4yNSAxNjkuNzE2LC03Ni41MzMgMTY5LjQ1OCwtMTcwLjM4M2wwLC03LjgwOWM0Ljg5MiwtOTMuNzE2IC02Ny4xMjUsLTE3My42NSAtMTYwLjg1LC0xNzguNTMzYy05My43MTcsLTQuODgzIC0xNzMuNjUsNjcuMTMzIC0xNzguNTMzLDE2MC44NThsLTAsMTcuNjc1Yy00LjU1LDkzLjQ1OSA2Ny4zLDE3My4wMTcgMTYwLjc0MSwxNzcuOTY3bDguMjY3LDBtMCwtNDc3LjE2N2MxNzQuNzQyLDAgMzE0LjgwOCwxMjQuMjM0IDMxNC44MDgsMjk4LjUxN2MwLDE3NC4yODMgLTE0MC4wNjYsMjk4LjUwOCAtMzEzLjY1OCwyOTguNTA4Yy0xNzMuNiwwIC0zMTQuNTkyLC0xMjMuMDc1IC0zMTQuNTkyLC0yOTguNTA4YzAsLTE3NS40MzMgMTM5Ljg0MiwtMjk4LjUxNyAzMTMuNDQyLC0yOTguNTE3IiBzdHlsZT0iZmlsbDojMDAyZTQwO2ZpbGwtcnVsZTpub256ZXJvOyIvPjxwYXRoIGQ9Ik0zMzUyLjI4LDM1MC43MTVsMTQxLjIxNywwbC0wLDU5Ny4wMjVjLTAsNjIuNjgzIDIxLjM1OCw3OC4zIDU4LjMyNSw3OC4zYzExLjAyNSwwIDIxLjEyNSwtMS4xNSAyMS4xMjUsLTEuMTVsLTAsMTI0LjQ1OGMtMTUuMjE3LDIuMTA5IC0zMC41NTgsMy4xODQgLTQ1LjkyNSwzLjIxN2MtNzguMywwIC0xNzUuODkyLC0xOS45NzUgLTE3NS44OTIsLTE4My43bDEuMTUsLTYxOC4xNVoiIHN0eWxlPSJmaWxsOiMwMDJlNDA7ZmlsbC1ydWxlOm5vbnplcm87Ii8+PHBhdGggZD0iTTc1OC40MzYsMTE0NS45MWwyMTcuNDU4LC0yODMuODE3bC0yMTYuNTQyLC0yODIuMjA4bDE2Ny4xNjcsLTBsMjE2LjU0MiwyODIuMjA4bC0yMTcuNjg0LDI4My44MTdsLTE2Ni45NDEsLTBaIiBzdHlsZT0iZmlsbDojNWZjMzNiO2ZpbGwtcnVsZTpub256ZXJvOyIvPjxwYXRoIGQ9Ik0xMDg5LjEsNzIxLjMzMWw4My41ODMsMTA5LjA3NWwxOTEuMjgzLC0yNTAuNzU4bC0xNjcuNCwtMC4yMjVsLTEwNy40NjYsMTQxLjkwOFoiIHN0eWxlPSJmaWxsOiMwMDJlNDA7ZmlsbC1ydWxlOm5vbnplcm87Ii8+PHBhdGggZD0iTTEwODkuMSwxMDA0bDgzLjU4MywtMTA5LjA3NWwxOTEuMjgzLDI1MC43NWwtMTY3LjQsMC4yMzNsLTEwNy40NjYsLTE0MS45MDhaIiBzdHlsZT0iZmlsbDojMDAyZTQwO2ZpbGwtcnVsZTpub256ZXJvOyIvPjwvZz48L3N2Zz4="
FONT = '"Figtree", system-ui, -apple-system, sans-serif'
FONTS_URL = ("https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800;900"
             "&family=JetBrains+Mono:wght@400;500;700&display=swap")


# =================================================================================
# UNITS — one place decides how every number reads
# =================================================================================
_UNIT = {"symbol": None, "note": ""}


def set_currency(symbol, note=""):
    """symbol: "$", "€", "₹", "£" ... when the data records it (a currency column,
    or the user says so). None when it does not — then amounts stay bare and
    `note` is printed under the KPI strip, e.g. "Amounts are in the source's own
    units: no currency is recorded in SALES_ORDERS." Call once, at import time."""
    _UNIT["symbol"] = symbol or None
    _UNIT["note"] = "" if symbol else (note or
                                       "Amounts are shown without a symbol: the source "
                                       "does not record a currency.")


def currency():
    return _UNIT["symbol"] or ""


def unit_note():
    return _UNIT["note"]


def num(value):
    """Tolerant float: None, '', Decimal, '1,234' -> float."""
    if value is None or value == "":
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        try:
            return float(str(value).replace(",", ""))
        except ValueError:
            return 0.0


def _compact(n, money_digits=False):
    a = abs(n)
    for cut, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= cut:
            return f"{n / cut:.{2 if (suf in 'MB' and money_digits) else 1}f}{suf}"
    return f"{n:,.0f}"


def money(value):
    """2,907,832 -> $2.91M (or 2.91M with no recorded currency). Sign before the
    symbol: -$8.9K, never $-8.9K."""
    n = num(value)
    return ("-" if n < 0 else "") + currency() + _compact(abs(n), money_digits=True)


def money_full(value):
    """Exact amount for tables that must reconcile: $2,907,832.94."""
    n = num(value)
    return ("-" if n < 0 else "") + currency() + f"{abs(n):,.2f}"


def short(value):
    """Compact chart label, no unit: 441.7K."""
    return _compact(num(value))


def money_short(value):
    n = num(value)
    return ("-" if n < 0 else "") + currency() + _compact(abs(n))


def pct(value, digits=1, signed=False):
    n = num(value)
    return f"{n:+.{digits}f}%" if signed else f"{n:.{digits}f}%"


def pp(value, digits=1):
    return f"{num(value):+.{digits}f}pp"


def count(value, noun=None):
    n = int(round(num(value)))
    return f"{n:,}" + (f" {noun}{'' if n == 1 else 's'}" if noun else "")


def days(value):
    n = int(round(num(value)))
    return f"{n:,} day{'' if n == 1 else 's'}"


def ratio(part, whole):
    """100 * part / whole, 0 when whole is 0."""
    return 100.0 * part / whole if whole else 0.0


def money_axis(title):
    """Axis title for an amount axis: 'Revenue ($)' or plain 'Revenue'."""
    return f"{title} ({currency()})" if currency() else title


def money_hover(axis="y"):
    """Hover fragment for an amount: '$%{y:,.0f}'."""
    return currency() + "%{" + axis + ":,.0f}"


def month_name(ym):
    """'2026-03' -> 'Mar'."""
    return date(int(ym[:4]), int(ym[5:7]), 1).strftime("%b")


def tile(label, value, note, kind="money"):
    """A KPI tile. share_html reads label/value/note/good/delta unconditionally, so
    every key is always present. `kind` marks amount tiles for the unit note."""
    return {"label": label, "value": value, "note": note, "good": True, "delta": "",
            "kind": kind}


# =================================================================================
# FIGURES
# =================================================================================
def base_fig(title, y_title, height=340):
    figure = go.Figure()
    figure.update_layout(
        title={"text": title, "font": {"size": 14, "color": INK, "family": FONT,
                                       "weight": 600},
               "x": 0, "xanchor": "left", "y": 0.96},
        height=height, margin={"l": 58, "r": 24, "t": 64, "b": 48},
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT, "color": INK_2, "size": 12},
        hovermode="x unified", barcornerradius=4, bargap=0.38,
        hoverlabel={"bgcolor": "#FFFFFF", "bordercolor": "#DCE3EE",
                    "font": {"color": INK, "family": FONT}},
        legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "x": 0,
                "font": {"size": 11, "color": INK_2}, "bgcolor": "rgba(0,0,0,0)",
                "traceorder": "normal"},
        xaxis={"showgrid": False, "linecolor": LINE, "tickfont": {"color": MUTED},
               "zeroline": False},
        yaxis={"title": {"text": y_title, "font": {"size": 11, "color": MUTED}},
               "gridcolor": "rgba(15,23,42,0.05)", "zerolinecolor": LINE,
               "tickfont": {"color": MUTED}})
    return figure


def empty_fig(message, height=340):
    figure = base_fig("", "", height)
    figure.add_annotation(text=message, showarrow=False, font={"color": MUTED, "size": 13})
    figure.update_xaxes(visible=False); figure.update_yaxes(visible=False)
    return figure


def stacked(fig, x, parts, total_text, horizontal=False, amount=True):
    """Stacked bars with the TOTAL labelled once per bar (not every segment).
    parts: [(name, values, colour), ...] — the subject first, so it reads first."""
    hv = money_hover("x" if horizontal else "y") if amount else \
        "%{" + ("x" if horizontal else "y") + ":,.0f}"
    for name, values, colour in parts:
        fig.add_trace(go.Bar(
            x=values if horizontal else x, y=x if horizontal else values, name=name,
            orientation="h" if horizontal else "v", marker_color=colour,
            hovertemplate=("%{y}: " if horizontal else "%{x}: ") + hv
            + f"<extra>{name}</extra>"))
    totals = [sum(p[1][i] for p in parts) for i in range(len(x))]
    fig.add_trace(go.Scatter(
        x=totals if horizontal else x, y=x if horizontal else totals,
        mode="text", text=total_text, showlegend=False, hoverinfo="skip",
        textposition="middle right" if horizontal else "top center",
        textfont={"size": 11, "color": INK_2}, cliponaxis=False))
    fig.update_layout(barmode="stack")
    if amount and currency():
        (fig.update_xaxes if horizontal else fig.update_yaxes)(tickprefix=currency())
    return fig


def spark(xs, ys, label_fn=None):
    """The headline's sparkline: navy line on the white headline card, latest marked."""
    label_fn = label_fn or money_short
    fig = go.Figure()
    if ys:
        fig.add_trace(go.Scatter(
            x=xs, y=ys, mode="lines", line={"color": EXA_NAVY, "width": 2.5,
                                            "shape": "spline"},
            fill="tozeroy", fillcolor="rgba(0,46,64,0.06)",
            hovertemplate="%{x}: " + currency() + "%{y:,.0f}<extra></extra>"))
        fig.add_trace(go.Scatter(x=[xs[-1]], y=[ys[-1]], mode="markers+text",
                                 marker={"size": 9, "color": EXA_GREEN,
                                         "line": {"width": 3, "color": "#FFFFFF"}},
                                 text=[label_fn(ys[-1])], textposition="top left",
                                 textfont={"size": 13, "color": INK, "family": FONT},
                                 hoverinfo="skip"))
    fig.update_layout(height=190, margin={"l": 0, "r": 6, "t": 24, "b": 0},
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      showlegend=False, xaxis={"visible": False},
                      yaxis={"visible": False, "range": [0, max(ys or [1]) * 1.15]},
                      hoverlabel={"bgcolor": "#FFFFFF", "font": {"color": INK}})
    return fig


def for_print(figs):
    """Share snapshot is a white page."""
    for fig in figs.values():
        fig.update_layout(paper_bgcolor="#ffffff", plot_bgcolor="#ffffff")
    return figs


# =================================================================================
# PAGE COMPONENTS
# =================================================================================
TONE = {"bad": ("#D92D20", "Risk"), "warn": ("#DC6803", "Watch"),
        "good": ("#079455", "Strength"), "info": ("#667085", "Context")}
PRIORITY = {"bad": ("High", "#D92D20"), "warn": ("Medium", "#DC6803"),
            "info": ("Low", "#667085")}


def insight(f, i=0):
    colour, label = TONE.get(f.get("tone"), TONE["info"])
    return html.Div([
        html.Span([html.I(style={"background": colour}), label], className="tag"),
        html.Div(f.get("text", ""), className="txt"),
        html.Div(f.get("meaning", ""), className="mean"),
    ], className=f"ins tone-{f.get('tone', 'info')}",
       style={"animationDelay": f"{0.06 * i:.2f}s"})


def actions(findings, default_owner="Leadership", limit=6):
    """Every finding's move, highest risk first. Strengths carry no action item."""
    rank = {"bad": 0, "warn": 1, "info": 2}
    items = sorted((f for f in findings if f.get("tone") in rank and f.get("action")),
                   key=lambda f: rank[f["tone"]])[:limit]
    if not items:
        return [html.Div("No actions in this scope.", className="sec-sub")]
    out = []
    for i, f in enumerate(items, start=1):
        level, colour = PRIORITY[f["tone"]]
        out.append(html.Div([
            dcc.Checklist(options=[{"label": "", "value": "done"}], value=[],
                          inputStyle={"accentColor": EXA_GREEN}, style={"marginTop": "4px"}),
            html.Div(str(i), className="num"),
            html.Div([
                html.Div(f["action"], className="what"),
                html.Div([
                    html.Span([html.I(style={"background": colour}), f"{level} priority"],
                              className="chip prio"),
                    html.Span(f.get("owner") or default_owner, className="chip"),
                ], className="meta"),
            ]),
        ], className="act"))
    return out


def kpi_strip(tiles):
    """The KPI strip, plus the unit note under it when an amount tile is shown and
    the currency is not recorded."""
    def _delta(t):
        text = str(t.get("delta") or "").replace("&#9650;", "▲").replace("&#9660;", "▼")
        if not text:
            return None
        return html.Span(text, className="delta " + ("up" if t.get("good") else "down"))

    cells = [html.Div([html.Div(t["label"], className="lbl"),
                       html.Div(t["value"], className="val"),
                       _delta(t),
                       html.Div(t["note"], className="note")],
                      className="glass kpi", style={"animationDelay": f"{0.05 * i:.2f}s"})
             for i, t in enumerate(tiles)]
    out = [html.Div(cells, className="kpis",
                    style={"gridTemplateColumns": f"repeat({max(1, len(cells))}, minmax(0, 1fr))"})]
    if unit_note() and any(t.get("kind") == "money" for t in tiles):
        out.append(html.Div([html.Span("i", className="unit-i"), unit_note()],
                            className="unit-note"))
    return out


def glance(items):
    """The headline card's right side: 3-5 facts, each a label, a value, a short
    note and an optional 0-100 bar. Replaced the sparkline 2026-12-18 (user did not
    like it; the trend is already a chart further down).
    items: [{"label", "value", "note", "pct" (0-100 or None), "tone" good/bad/None}]"""
    rows = []
    for it in items:
        pct = it.get("pct")
        tone = it.get("tone") or ""
        rows.append(html.Div([
            html.Div([html.Span(it["label"], className="g-lbl"),
                      html.Span(it["value"], className="g-val " + tone)],
                     className="g-top"),
            html.Div(html.Div(className="g-fill " + tone,
                              style={"width": f"{max(2, min(100, pct)):.1f}%"}),
                     className="g-bar") if pct is not None else None,
            html.Div(it.get("note") or "", className="g-note"),
        ], className="g-row"))
    return html.Div(rows, className="glance")


def hero(eyebrow, big, label, sub, move=None, spark_title="", spark_fig=None,
         side_title="", side=None):
    """The headline card: ONE number a room can read from the back. Right side:
    `side` (a glance(...) list of facts) preferred; spark_fig kept for old boards."""
    if side is not None:
        right = html.Div([html.Div(side_title, className="eyebrow"), glance(side)])
        return [html.Div([
            html.Div(eyebrow, className="eyebrow"),
            html.Div(big, className="big"),
            html.Div(label, className="big-label"),
            html.Div(sub, className="big-sub"),
            html.Div([html.B("Recommended move"), move], className="move") if move else None,
        ]), right]
    return [
        html.Div([
            html.Div(eyebrow, className="eyebrow"),
            html.Div(big, className="big"),
            html.Div(label, className="big-label"),
            html.Div(sub, className="big-sub"),
            html.Div([html.B("Recommended move"), move], className="move") if move else None,
        ]),
        html.Div([
            html.Div(spark_title, className="eyebrow"),
            dcc.Graph(figure=spark_fig or go.Figure(), config={"displayModeBar": False},
                      style={"marginTop": "8px"}),
        ]),
    ]


def lead_move(findings):
    f = next((f for f in findings if f.get("tone") == "bad" and f.get("action")), None) \
        or next((f for f in findings if f.get("tone") == "warn" and f.get("action")), None)
    return f["action"] if f else None


def source_chips(sources, join_label=None):
    """sources: [("Exasol", "SALES_ORDERS", "orders · revenue"), ("Databricks", ...)]."""
    out = []
    for i, (platform, table, what) in enumerate(sources):
        if i and join_label:
            out.append(html.Span(join_label, className="join"))
        out.append(html.Span([html.B(platform), f" {table} ", html.Span(what)],
                             className="src",
                             style={"--c": PLATFORM.get(platform, EXA_NAVY)}))
    return html.Div(out, className="sources")


def page(*, title, pitch, sources, filter_spec, tables, negatives, footer,
         refresh_label=None, join_label=None, insights_sub=None, filter_multi=True,
         ask=None):
    """The whole page, with the standard component ids every board's callbacks use:
      filter-<key> (dropdowns), caption, live-badge, hero, kpis, insights, actions,
      fig-a..fig-d, table-<key> (one per entry in `tables`), btn-share, dl,
      share-link, boot (one-shot Interval), and btn-refresh when refresh_label is set.
    tables: [(key, heading, note), ...]. filter_multi=False gives single-select
    dropdowns (value None = all). ask: an optional component (the Ask panel), placed
    straight after the KPI strip."""
    brand_right = [html.Span([html.I(), html.Span("Live on Exasol", id="live-badge")],
                             className="live")]
    if refresh_label:
        brand_right.append(html.Button(refresh_label, id="btn-refresh", n_clicks=0,
                                       className="btn ghost"))
    brand_right.append(html.Button("Share snapshot", id="btn-share", n_clicks=0,
                                   className="btn"))
    filters = html.Div(
        [html.Div([html.Label(lbl, className="flabel"),
                   dcc.Dropdown(id=f"filter-{k}", options=[],
                                value=[] if filter_multi else None, multi=filter_multi,
                                placeholder="All")])
         for k, _d, lbl in filter_spec], className="glass filters")
    return html.Div([
        dcc.Interval(id="boot", interval=350, n_intervals=0, max_intervals=1),
        dcc.Download(id="dl"),
        html.Div([
            html.Div([html.Img(src=EXASOL_LOGO, alt="Exasol", className="logo"),
                      html.Span(className="brand-sep"),
                      html.Span("Decision Intelligence", className="brand-tag")],
                     className="brand-left"),
            html.Div(brand_right, className="brand-right"),
        ], className="brandbar"),
        html.Div(id="share-link", className="share-link"),
        html.Div([
            html.Div([html.Div(title, className="title"),
                      html.Div(pitch, className="subtitle")]),
            source_chips(sources, join_label) if sources else None,
        ], className="topbar"),
        filters,
        html.Div(id="caption", className="caption"),
        dcc.Loading(html.Div(id="hero", className="glass hero"), type="dot", color=EXA_GREEN),
        html.Div(id="kpis"),
        ask,
        html.Div([
            html.Div([html.H3("Insights", className="sec"),
                      html.Div(insights_sub or "What the data says, and what it means. "
                               "Every figure is computed live.", className="sec-sub"),
                      html.Div(id="insights")], className="glass"),
            html.Div([html.H3("Action plan", className="sec"),
                      html.Div("The moves these findings call for, highest risk first. "
                               "Tick them off as you go.", className="sec-sub"),
                      html.Div(id="actions")], className="glass"),
        ], className="split"),
        html.Div([html.Div(dcc.Graph(id=cid, config={"displayModeBar": False}),
                           className="glass") for cid in ("fig-a", "fig-b", "fig-c", "fig-d")],
                 className="charts"),
        *[html.Div([html.H3(head, className="sec"), html.Div(note, className="sec-sub"),
                    html.Div(id=f"table-{key}", className="tbl-scroll")],
                   className="glass tbl") for key, head, note in tables],
        html.Details([html.Summary("What this data cannot tell you"),
                      html.Ul([html.Li(x) for x in negatives], id="nd-list",
                              style={"marginTop": "12px"})], className="glass nd"),
        html.Div([html.Img(src=EXASOL_LOGO, alt="Exasol", className="foot-logo"),
                  html.Span(footer)], className="foot"),
    ], id="root", className="aurora")


# =================================================================================
# FEDERATED CACHE — one round trip per `seconds`, never per click
# =================================================================================
class FederatedCache:
    """Runs one SQL file through dash-server, keeps the (normalised) rows for
    `seconds`, and keeps serving the last good rows if a refresh fails.

        CACHE = FederatedCache("queries/business/base.sql", normalise=_norm)
        rows, err = CACHE.get(server, metadata, __file__)            # cached
        rows, err = CACHE.get(server, metadata, __file__, force=True) # Refresh
    """

    def __init__(self, sql_path, normalise=None, seconds=600):
        self.sql_path, self.normalise, self.seconds = sql_path, normalise, seconds
        self.rows, self.at, self.pulled, self.took = None, 0.0, "", 0.0
        self._lock = threading.Lock()

    def get(self, server, metadata, app_file, force=False):
        from board import has_error, load_rows      # dash-server helper, via board.py
        with self._lock:
            if self.rows is not None and not force and time.time() - self.at < self.seconds:
                return self.rows, None
            t0 = time.time()
            out = load_rows(server, metadata, app_file, self.sql_path)
            if has_error(out) or not out:
                return self.rows, (out.get("_error") if has_error(out)
                                   else "the query returned no rows")
            self.rows = self.normalise(out) if self.normalise else out
            self.at, self.took = time.time(), time.time() - t0
            self.pulled = time.strftime("%H:%M")
            return self.rows, None

    def warm(self, server, metadata, app_file):
        def _run():
            try:
                with server.app_context():
                    self.get(server, metadata, app_file)
            except Exception:
                pass                          # the first callback loads it instead
        threading.Thread(target=_run, daemon=True).start()

    def stamp(self, source="the source"):
        return (f"read from {source} at {self.pulled} ({self.took:.1f}s round trip, "
                f"cached {self.seconds // 60} min)")


def select(rows, filter_spec, values):
    """Apply multi-select filter values to normalised rows in memory."""
    out = rows
    for i, (_k, dim, _l) in enumerate(filter_spec):
        chosen = set(values[i] or [])
        if chosen:
            out = [r for r in out if r.get(dim) in chosen]
    return out


def options(rows, dim, order=None):
    vals = {r.get(dim) for r in rows if r.get(dim)}
    ordered = ([v for v in order if v in vals] + sorted(vals - set(order))) if order \
        else sorted(vals)
    return [{"label": v, "value": v} for v in ordered]


# =================================================================================
# CSS + index
# =================================================================================
CSS = """
:root {
  /* PREMIUM NEUTRAL: ink + greys, one muted red for risk. Product-grade, not a poster. */
  --bg: #F7F7F8; --card: #FFFFFF; --sunk: #F9FAFB;
  --line: #E6ECEF; --line-2: #F1F4F6;
  /* Exasol brand: navy #002E40 for ink, green #5FC33B as the single accent */
  --navy: #002E40; --green: #5FC33B; --green-ink: #3E8722; --green-soft: #EEF8E9;
  --ink: #002E40; --ink-2: #2B4452; --muted: #5B6B75; --faint: #8F9DA6;
  --risk: #D92D20; --ok: #5FC33B;
  --a1: #002E40; --soft: #EEF3F5;
  --radius: 12px;
  --shadow: 0 1px 2px rgba(16,24,40,.04);
  /* Dash 4 component theme */
  --Dash-Fill-Inverse-Strong: #FFFFFF; --Dash-Text-Strong: #002E40;
  --Dash-Text-Primary: #002E40; --Dash-Text-Weak: #5B6B75;
  --Dash-Stroke-Strong: #CFD9DE; --Dash-Stroke-Weak: #E6ECEF;
  --Dash-Fill-Interactive-Strong: #5FC33B; --Dash-Fill-Interactive-Weak: #EEF8E9;
  --Dash-Shading-Weak: rgba(16,24,40,0.04); --Dash-Shading-Strong: rgba(16,24,40,0.10);
}
html, body { background: #F3F6F8; margin: 0; }
.aurora { min-height: 100vh; color: var(--ink); position: relative;
  /* a faint brand glow behind the header, then a calm canvas */
  background:
    radial-gradient(900px 420px at 0% 0%, rgba(95,195,59,.10), transparent 70%),
    radial-gradient(900px 480px at 100% 0%, rgba(0,46,64,.08), transparent 70%),
    linear-gradient(180deg, #F4F8F7 0, #F3F6F8 600px);
  font-family: "Figtree", system-ui, -apple-system, sans-serif; font-size: 14px;
  font-feature-settings: "cv11", "ss01"; -webkit-font-smoothing: antialiased;
  padding: 32px 40px 56px; box-sizing: border-box; overflow-x: hidden;
  max-width: 1480px; margin: 0 auto; }
.aurora > * { position: relative; z-index: 1; }
/* FILTER FIX: the open dropdown must sit above the cards that follow it */
.aurora > .filters { z-index: 60; }
.dash-dropdown-content, .dash-dropdown-options { z-index: 1000 !important; }
.dash-dropdown-placeholder { color: var(--faint) !important; }
.dash-dropdown-value-item { background: var(--green-soft) !important; color: var(--ink) !important;
  border-radius: 6px; }

/* ---- header --------------------------------------------------------------- */
/* brand bar: a thin Exasol-green rule, the logo, and the live + share controls */
.aurora::before { content: ""; position: fixed; left: 0; right: 0; top: 0; height: 3px;
  background: var(--green); z-index: 100; }
.brandbar { display: flex; justify-content: space-between; align-items: center; gap: 16px;
  flex-wrap: wrap; padding: 2px 0 18px; border-bottom: 1px solid var(--line); }
.brand-left, .brand-right { display: flex; align-items: center; gap: 14px; }
.logo { height: 30px; width: auto; display: block; }
.brand-sep { width: 1px; height: 22px; background: var(--line); }
.brand-tag { font-size: 12.5px; font-weight: 700; color: var(--muted); letter-spacing: .14em;
  text-transform: uppercase; }
.share-link { text-align: right; font-size: 12px; margin-top: 6px; }
.share-link:empty { display: none; }
.topbar { display: flex; justify-content: space-between; align-items: flex-end; gap: 20px;
  flex-wrap: wrap; padding: 24px 0 0; }
.live { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 500;
  color: var(--ink-2); background: #fff; border: 1px solid var(--line); padding: 6px 12px;
  border-radius: 999px; }
.live i { width: 6px; height: 6px; border-radius: 50%; background: var(--green); display: inline-block;
  box-shadow: 0 0 0 3px rgba(95,195,59,.18); }
.title { font-size: 34px; font-weight: 800; letter-spacing: -0.03em; margin: 0 0 4px;
  line-height: 1.2; color: var(--ink); }
.subtitle { color: var(--muted); font-size: 14px; }
.btn { font: 500 13px "Figtree", sans-serif; color: #FFFFFF; background: var(--ink); border: 1px solid var(--ink);
  padding: 9px 16px; border-radius: 8px; cursor: pointer; transition: background .15s; }
.btn:hover { background: #0A4259; }
.share-link a { color: var(--ink) !important; font-weight: 500; text-decoration: underline; }
.tabs-wrap { margin: 18px 0 6px; }

/* ---- cards ---------------------------------------------------------------- */
.glass { background: var(--card); border: 1px solid var(--line); border-radius: var(--radius);
  box-shadow: var(--shadow); padding: 20px 22px; }
.filters { display: flex; gap: 12px; flex-wrap: wrap; align-items: flex-end; margin-top: 20px;
  padding: 0; background: transparent; border: 0; box-shadow: none; }
.filters .flabel { display: block; font-size: 12px; font-weight: 500; color: var(--muted);
  margin-bottom: 6px; }
.filters .dash-dropdown { min-width: 180px; background: #fff; }
.dash-dropdown-option, .dash-options-list-option { display: flex !important; align-items: center;
  gap: 8px; white-space: nowrap; }
.dash-dropdown-option label, .dash-options-list-option label { display: inline !important;
  font: 400 13.5px "Figtree", sans-serif !important; text-transform: none !important;
  letter-spacing: 0 !important; color: var(--ink) !important; margin: 0 !important; }
.caption { color: var(--faint); font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 11.5px; margin: 10px 0 0; }

/* ---- headline ------------------------------------------------------------- */
.hero { display: grid; grid-template-columns: minmax(280px, 1.1fr) minmax(280px, 1fr);
  gap: 32px; margin-top: 20px; padding: 24px 26px; }
/* 2026-12-17: the headline is a WHITE card like every other section (user: the navy
   block "looks odd man out comparing other sections"). One green accent on top. */
.hero.glass { position: relative; overflow: hidden; border-top: 3px solid var(--green); }
.eyebrow { font-size: 11.5px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase;
  color: #4A5C67; }
.big { font-size: 56px; font-weight: 800; letter-spacing: -0.04em; line-height: 1;
  margin: 14px 0 8px; color: var(--ink); font-variant-numeric: tabular-nums; }
.big-label { font-size: 16px; font-weight: 600; color: var(--ink); }
.big-sub { font-size: 13px; color: #3F5562; margin-top: 8px; line-height: 1.6; }
.move { margin-top: 18px; padding: 12px 16px; border-radius: 10px; background: #EEF8E9;
  border: 1px solid #D5EEC9; border-left: 3px solid var(--green); font-size: 13.5px;
  line-height: 1.6; color: var(--ink); }
.move b { color: #3E8722; font-weight: 700; display: block; font-size: 12px; margin-bottom: 2px; }

.glance { margin-top: 14px; display: grid; gap: 14px; }
.g-row { padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.g-row:last-child { border-bottom: 0; padding-bottom: 0; }
.g-top { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.g-lbl { font-size: 13.5px; font-weight: 600; color: var(--ink); }
.g-val { font-size: 15px; font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums;
  white-space: nowrap; }
.g-val.good { color: #3E8722; } .g-val.bad { color: #B42318; }
.g-bar { height: 6px; border-radius: 999px; background: #EEF3F5; margin-top: 7px; overflow: hidden; }
.g-fill { height: 100%; border-radius: 999px; background: var(--ink); }
.g-fill.good { background: var(--green); } .g-fill.bad { background: #D9534F; }
.g-note { font-size: 12px; color: #4A5C67; margin-top: 5px;
  font-family: "JetBrains Mono", ui-monospace, monospace; }

/* ---- KPI strip: one card, hairline dividers -------------------------------- */
.kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); margin-top: 16px;
  background: var(--card); border: 1px solid var(--line); border-radius: var(--radius);
  box-shadow: var(--shadow); overflow: hidden; }
.kpi { position: relative; padding: 18px 20px; border: 0; border-radius: 0; box-shadow: none;
  border-right: 1px solid var(--line); background: transparent; }
.kpi:last-child { border-right: 0; }
.kpi .lbl { font-size: 10.5px; font-weight: 700; letter-spacing: .05em; text-transform: uppercase; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--muted); padding-right: 16px; }
.kpi .val { font-size: 28px; font-weight: 800; letter-spacing: -0.03em; margin: 8px 0 4px;
  color: var(--ink); font-variant-numeric: tabular-nums; }
.kpi .note { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 11.5px; color: var(--faint); line-height: 1.5; }
.kpis { border-top: 3px solid var(--green); }
.pill { position: absolute; top: 16px; right: 14px; display: inline-flex; align-items: center; gap: 5px;
  font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 999px; }
.pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; display: inline-block; }
.pill-ok { color: #3E8722; background: #EAF7E3; }
.pill-watch { color: #B42318; background: #FDECEA; }
.kpi .lbl { padding-right: 76px; }

/* ---- insights + actions ---------------------------------------------------- */
.split { display: grid; grid-template-columns: minmax(320px, 1.35fr) minmax(300px, 1fr);
  gap: 16px; margin-top: 16px; }
h3.sec { margin: 0 0 2px; font-size: 16px; font-weight: 700; letter-spacing: -0.02em; color: var(--ink);
  display: flex; align-items: center; gap: 8px; }
h3.sec::before { content: ""; width: 4px; height: 16px; border-radius: 2px; background: var(--green); }
.sec-sub { font-size: 12.5px; color: var(--muted); margin-bottom: 14px; }
.ins { display: block; padding: 14px 0; border-bottom: 1px solid var(--line-2); }
.ins:last-child { border-bottom: 0; padding-bottom: 2px; }
.ins .tag { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; font-weight: 500;
  color: var(--muted); margin-bottom: 4px; }
.ins .tag i, .chip.prio i { width: 6px; height: 6px; border-radius: 50%; display: inline-block; }
.ins .txt { font-size: 14.5px; font-weight: 600; color: var(--ink); line-height: 1.5; }
.ins .mean { font-size: 13px; color: var(--muted); margin-top: 4px; line-height: 1.6; }

.act { display: flex; gap: 12px; align-items: flex-start; padding: 14px 0;
  border-bottom: 1px solid var(--line-2); }
.act:last-child { border-bottom: 0; }
.act .num { flex: 0 0 24px; height: 24px; border-radius: 6px; display: grid; place-items: center;
  font-weight: 600; font-size: 12px; color: var(--ink-2); background: var(--line-2);
  font-variant-numeric: tabular-nums; }
.act .what { font-size: 13.5px; color: var(--ink); line-height: 1.55; font-weight: 500; }
.act .meta { margin-top: 8px; display: flex; gap: 6px; flex-wrap: wrap; }
.chip { display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 500;
  padding: 2px 8px; border-radius: 6px; border: 1px solid var(--line); color: var(--ink-2);
  background: #fff; }
.act input[type=checkbox] { appearance: none; -webkit-appearance: none; width: 18px; height: 18px;
  margin: 3px 0 0; border-radius: 5px; border: 1.5px solid #D0D5DD; background: #fff;
  cursor: pointer; display: grid; place-items: center; transition: all .15s; }
.act input[type=checkbox]:hover { border-color: var(--green); }
.act input[type=checkbox]:checked { background: var(--green); border-color: var(--green); }
.act input[type=checkbox]:checked::after { content: "✓"; color: #FFFFFF; font-weight: 700; font-size: 12px; }
.act:has(input:checked) .what { text-decoration: line-through; color: var(--faint); }

/* ---- charts + table --------------------------------------------------------- */
.charts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
.charts .glass { padding: 12px 16px 6px; }
.tbl { margin-top: 16px; }
.tbl table, .ask table { min-width: 560px; }
.tbl th, .ask th { color: var(--muted) !important; font-weight: 500 !important; font-size: 12px !important;
  border-bottom: 1px solid var(--line) !important; background: var(--sunk) !important;
  position: sticky; top: 0; text-transform: none !important; letter-spacing: 0 !important; }
.tbl td, .ask td { color: var(--ink-2) !important; border-bottom: 1px solid var(--line-2) !important;
  font-variant-numeric: tabular-nums; }
.tbl tr, .ask tr { background: transparent !important; }
.tbl tbody tr:hover, .ask tbody tr:hover { background: var(--sunk) !important; }
.tbl-scroll { max-height: 440px; overflow: auto; }
#q-out:not(:empty) { margin-top: 12px; }

/* ---- Ask ------------------------------------------------------------------- */
.ask { margin-top: 16px; padding: 20px 22px;
  background: linear-gradient(120deg, #EEF8E9 0%, #FFFFFF 42%, #FFFFFF 70%, #EAF2F5 100%); }
.ask-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.ask-title { display: flex; align-items: center; gap: 12px; }
.ask-star { display: none; }
.ask-h { margin: 0; font-size: 16px; font-weight: 700; letter-spacing: -0.01em; color: var(--ink); }
.ask-sub { font-size: 12.5px; color: var(--muted); margin-top: 2px; }
.ask-pill { font: 600 11.5px "Figtree", sans-serif; color: var(--green-ink); background: #fff;
  border: 1px solid #CDEBC0;
  padding: 3px 8px; border-radius: 6px; white-space: nowrap; }
.ask-bar { display: flex; align-items: center; gap: 10px; margin-top: 14px; padding: 4px 4px 4px 14px;
  border-radius: 10px; border: 1px solid #D0D5DD; background: #fff; transition: box-shadow .15s, border-color .15s; }
.ask-bar:focus-within { border-color: var(--green); box-shadow: 0 0 0 4px rgba(95,195,59,.15); }
.ask-glass { flex: 0 0 16px; width: 16px; height: 16px; font-size: 0;
  background: no-repeat center / 16px 16px url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%2398A2B3' stroke-width='2.2' stroke-linecap='round'%3E%3Ccircle cx='11' cy='11' r='7'/%3E%3Cpath d='M20 20l-3.5-3.5'/%3E%3C/svg%3E"); }
.ask-bar .dash-input-container { flex: 1; min-width: 0; border: 0 !important; background: transparent !important;
  box-shadow: none !important; padding: 0 !important; outline: none !important; }
.ask-bar input { flex: 1; min-width: 0; border: 0 !important; outline: none !important; box-shadow: none !important;
  background: transparent; color: var(--ink); padding: 10px 2px; font: 14px "Figtree", sans-serif; }
.ask-bar input::placeholder { color: var(--faint); }
.ask-bar .btn { padding: 8px 16px; flex: 0 0 auto; }
.chips { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-top: 12px; }
.try { font-size: 12px; color: var(--faint); margin-right: 2px; }
.qchip { font: 400 12.5px "Figtree", sans-serif; color: var(--ink-2); background: #fff;
  border: 1px solid var(--line); border-radius: 8px; padding: 6px 10px; cursor: pointer; transition: all .15s; }
.qchip:hover { border-color: var(--green); background: var(--green-soft); color: var(--green-ink); }
.ask pre { background: var(--sunk) !important; color: var(--ink-2) !important; border-color: var(--line) !important; }
.ask summary { color: var(--muted) !important; }

details.nd { margin-top: 16px; }
details.nd summary { cursor: pointer; font-size: 14px; font-weight: 500; color: var(--ink); }
details.nd li { font-size: 13px; color: var(--muted); line-height: 1.65; margin-bottom: 6px; }
.foot { display: flex; align-items: center; justify-content: center; gap: 12px; color: var(--faint);
  font-size: 12px; margin-top: 32px; padding-top: 20px; border-top: 1px solid var(--line); }
.foot-logo { height: 18px; width: auto; opacity: .9; }
@media (max-width: 1100px) { .kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .kpi { border-bottom: 1px solid var(--line); } }
@media (max-width: 860px) { .hero, .split, .charts { grid-template-columns: 1fr; }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .big { font-size: 44px; } .title { font-size: 24px; } .aurora { padding: 20px 16px 40px; } }
""" + """
/* --- exa_board: approved 2026-12-17 (am-revenue) --------------------------- */
.aurora { background:
    radial-gradient(900px 460px at 0% 0%, rgba(95,195,59,.20), transparent 70%),
    radial-gradient(1000px 520px at 100% 0%, rgba(0,46,64,.16), transparent 70%),
    linear-gradient(180deg, #DCE6EA 0, #E2EBEE 380px, #EEF3F5 560px, #F3F6F8 700px); }
.subtitle { color: #3F5562; }
.sources { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.src { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; font-weight: 500;
  color: var(--ink-2); background: #fff; border: 1px solid var(--line); padding: 6px 12px;
  border-radius: 8px; border-top: 3px solid var(--c); }
.src b { font-weight: 700; color: var(--ink); }
.src span { font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 11px;
  color: var(--faint); }
.join { font-size: 12px; color: var(--faint); }
.btn.ghost { background: #fff; color: var(--ink); border-color: var(--line); }
.btn.ghost:hover { background: var(--sunk); }
.tbl + .tbl { margin-top: 16px; }
.kpi .lbl { padding-right: 8px; }
/* READABILITY (2026-12-17, user: "background and font both are light and its not
   visible, make the font darker"). Nothing on the tinted header band, and no small
   data text anywhere, may use the faint grey: secondary text is #3F5562 or darker. */
.subtitle { color: #2B4452; }
.caption { color: #3F5562 !important; }
.join { color: #3F5562; font-weight: 500; }
.src span { color: #4A5C67; }
.filters .flabel { color: #1D3A4A !important; font-weight: 600 !important; }
.dash-dropdown-placeholder, .dash-dropdown-value { color: #4A5C67 !important; }
.kpi .note { color: #4A5C67 !important; }
.sec-sub { color: #4A5C67 !important; }
.kpi .delta { display: inline-block; font-size: 11.5px; font-weight: 700; padding: 1px 8px;
  border-radius: 999px; margin: 0 0 6px; }
.kpi .delta.up { color: #3E8722; background: #EAF7E3; }
.kpi .delta.down { color: #B42318; background: #FDECEA; }
.unit-note { display: flex; align-items: center; gap: 8px; margin: 8px 2px 0;
  font-family: "JetBrains Mono", ui-monospace, monospace; font-size: 11.5px; color: var(--muted); }
.unit-i { flex: 0 0 16px; width: 16px; height: 16px; border-radius: 50%; display: grid;
  place-items: center; font: 700 10px "Figtree", sans-serif; color: #fff;
  background: var(--faint); }
"""

INDEX = """<!DOCTYPE html>
<html>
  <head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>""" + CSS + """</style>
  </head>
  <body>
    {%app_entry%}
    <footer>{%config%}{%scripts%}{%renderer%}</footer>
  </body>
</html>"""
