"""Chart builders styled after the ECB Data Portal's own charts.

Kept separate from app.py because this is reusable curve/chart-shaping
logic, not Streamlit-specific glue -- the same reasoning that keeps
quantlib_compare.py separate from the core pricing engine.

The colors and fonts below aren't guesses: they were read directly off
data.ecb.europa.eu's own CSS custom properties and computed styles
(--primary, --secondary, --light, --dark, and the body/h1 font-family),
so the look is the real ECB Data Portal palette, not an approximation of
it: a white background, one muted steel blue for the data itself, light
gray horizontal gridlines only, and no gradients or shadows.
"""
import numpy as np
import plotly.graph_objects as go

from .curve import DiscountCurve

ECB_BLUE = "#3e70a2"
ECB_PANEL = "#edf3f6"
ECB_GRID = "#dadada"
ECB_TEXT = "#252525"
ECB_FONT = "Open Sans, Verdana, Helvetica, sans-serif"


def _ecb_layout(fig: go.Figure, title: str, x_title: str, y_title: str) -> go.Figure:
    """Apply the shared ECB-style chrome: white background, light gray
    horizontal gridlines only (no vertical gridlines -- that's what
    keeps it feeling like a restrained statistics portal chart rather
    than a busy trading-terminal one), thin axis lines, Open Sans."""
    fig.update_layout(
        title=dict(text=title, font=dict(family=ECB_FONT, size=18, color=ECB_TEXT)),
        font=dict(family=ECB_FONT, color=ECB_TEXT, size=13),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        margin=dict(l=60, r=30, t=60, b=50),
        hoverlabel=dict(font_family=ECB_FONT),
        showlegend=False,
    )
    fig.update_xaxes(
        title_text=x_title,
        showgrid=False,
        zeroline=False,
        showline=True,
        linecolor=ECB_GRID,
        ticks="outside",
        tickcolor=ECB_GRID,
    )
    fig.update_yaxes(
        title_text=y_title,
        showgrid=True,
        gridcolor=ECB_GRID,
        gridwidth=1,
        zeroline=False,
        showline=True,
        linecolor=ECB_GRID,
    )
    return fig


def ecb_style_curve_chart(curve: DiscountCurve, title: str = "Discount curve — zero rates") -> go.Figure:
    """A smooth zero-rate-vs-maturity line (sampled finely, since the
    curve's log-linear interpolation means the zero rate itself is NOT a
    straight line between pillars, even though ln(discount factor) is),
    with the actual pillar quotes marked on top of it."""
    t_min = max(curve.times[0] * 0.1, 0.05)
    t_max = curve.times[-1]
    fine_t = np.linspace(t_min, t_max, 200)
    fine_rates = [curve.zero_rate(t) * 100 for t in fine_t]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=fine_t,
            y=fine_rates,
            mode="lines",
            line=dict(color=ECB_BLUE, width=1.5),
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=curve.times,
            y=[r * 100 for r in curve.zero_rates],
            mode="markers",
            marker=dict(color=ECB_BLUE, size=7, line=dict(color="#FFFFFF", width=1)),
            hovertemplate="%{x:.2f}Y: %{y:.3f}%<extra></extra>",
        )
    )
    return _ecb_layout(fig, title, "Maturity (years)", "Zero rate (%)")


def ecb_style_shock_chart(
    shocks_bp: list, fair_values: list, base_value: float, title: str = "Rate-shock scenario"
) -> go.Figure:
    """Bar chart of fair value under a set of parallel curve shocks (in
    basis points), with a dashed reference line at the unshocked (0bp)
    fair value so the size of each move is easy to read at a glance."""
    labels = [f"{bp:+d}bp" for bp in shocks_bp]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=labels,
            y=fair_values,
            marker_color=ECB_BLUE,
        )
    )
    fig.add_hline(
        y=base_value,
        line=dict(color=ECB_TEXT, width=1, dash="dash"),
        opacity=0.5,
    )
    return _ecb_layout(fig, title, "Parallel curve shock", "Fair value")
