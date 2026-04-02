from __future__ import annotations

import json
from typing import Any

import plotly.graph_objects as go

def _json(fig: go.Figure) -> str:
    return json.dumps({"data": fig.data, "layout": fig.layout},
                      cls=plotly.utils.PlotlyJSONEncoder)

import plotly

PALETTE = {
    "positive": "#198754",
    "neutral":  "#6c757d",
    "negative": "#dc3545",
    "primary":  "#2e4057",
    "accent":   "#fd7e14",
}

def trend_chart(dates: list, scores: list) -> str:
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=dates, y=scores, mode="lines+markers",
        line=dict(color=PALETTE["primary"], width=2),
        marker=dict(size=6),
        name="Средняя оценка",
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=220,
        xaxis_title="Дата",
        yaxis_title="Оценка",
        yaxis=dict(range=[0, 5.5]),
        paper_bgcolor="white",
        plot_bgcolor="#f8f9fa",
    )
    return _json(fig)

def sentiment_pie(pos: float, neu: float, neg: float) -> str:
    fig = go.Figure(go.Pie(
        labels=["Позитивные", "Нейтральные", "Негативные"],
        values=[pos, neu, neg],
        marker_colors=[PALETTE["positive"], PALETTE["neutral"], PALETTE["negative"]],
        hole=0.45,
        textinfo="percent",
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=220,
        showlegend=True,
        legend=dict(orientation="h", y=-0.15),
        paper_bgcolor="white",
    )
    return _json(fig)

def sentiment_time_chart(
    dates: list,
    pos_vals: list,
    neu_vals: list,
    neg_vals: list,
) -> str:
    fig = go.Figure()
    fig.add_trace(go.Bar(x=dates, y=pos_vals, name="Позитив",
                         marker_color=PALETTE["positive"]))
    fig.add_trace(go.Bar(x=dates, y=neu_vals, name="Нейтрально",
                         marker_color=PALETTE["neutral"]))
    fig.add_trace(go.Bar(x=dates, y=neg_vals, name="Негатив",
                         marker_color=PALETTE["negative"]))
    fig.update_layout(
        barmode="stack",
        margin=dict(l=0, r=0, t=10, b=0),
        height=260,
        legend=dict(orientation="h"),
        paper_bgcolor="white",
        plot_bgcolor="#f8f9fa",
    )
    return _json(fig)

def keywords_bar(words: list[str], scores: list[float]) -> str:
    fig = go.Figure(go.Bar(
        x=scores[::-1], y=words[::-1],
        orientation="h",
        marker_color=PALETTE["primary"],
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=260,
        paper_bgcolor="white",
        plot_bgcolor="#f8f9fa",
    )
    return _json(fig)

def incidents_status_bar(statuses: list[str], counts: list[int]) -> str:
    colors = {
        "new": "#0dcaf0", "assigned": "#6f42c1",
        "in_progress": "#fd7e14", "resolved": "#198754", "closed": "#6c757d",
    }
    fig = go.Figure(go.Bar(
        x=statuses,
        y=counts,
        marker_color=[colors.get(s, "#aaa") for s in statuses],
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=220,
        paper_bgcolor="white",
        plot_bgcolor="#f8f9fa",
    )
    return _json(fig)

def incidents_priority_pie(priorities: list[str], counts: list[int]) -> str:
    colors = {"low": "#198754", "medium": "#ffc107",
              "high": "#dc3545", "critical": "#212529"}
    fig = go.Figure(go.Pie(
        labels=priorities, values=counts,
        marker_colors=[colors.get(p, "#aaa") for p in priorities],
        hole=0.4,
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=220,
        paper_bgcolor="white",
    )
    return _json(fig)

def incidents_timeline(dates: list, created: list, closed: list) -> str:
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=dates, y=created, name="Создано",
                             mode="lines+markers",
                             line=dict(color=PALETTE["negative"])))
    fig.add_trace(go.Scatter(x=dates, y=closed, name="Закрыто",
                             mode="lines+markers",
                             line=dict(color=PALETTE["positive"])))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=220,
        paper_bgcolor="white",
        plot_bgcolor="#f8f9fa",
    )
    return _json(fig)

def rotation_fairness_bar(names: list[str], counts: list[int]) -> str:
    fig = go.Figure(go.Bar(
        x=names, y=counts,
        marker_color=PALETTE["primary"],
    ))
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0),
        height=260,
        xaxis_title="Участник",
        yaxis_title="Число дежурств",
        paper_bgcolor="white",
        plot_bgcolor="#f8f9fa",
    )
    return _json(fig)
