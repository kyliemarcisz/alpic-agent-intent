"""Agent Avalanche Forecast: a 5-level danger scale for MCP pressure.

Avalanche forecasters rate danger 1 to 5 (Low, Moderate, Considerable, High, Extreme).
Here the "snowpack" is agent demand piling up on a company's MCP surface. The level is
read from the account score (same formula as the pipeline) on fixed thresholds, so it is
comparable day to day, plus an incident trigger for a public trust or security slide.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from .pipeline import TEAM_ASSOC, org_score, signal_score, _dt

LEVELS = [
    # level, name, color (EAWS / North American scale hues), one-line meaning
    (1, "Low", "#57B947", "A quiet request or two. Watch."),
    (2, "Moderate", "#F6D32D", "Steady demand on their MCP surface."),
    (3, "Considerable", "#F39324", "Auth, hosting or client issues piling up."),
    (4, "High", "#E3262C", "Users and team visibly fighting the infra."),
    (5, "Extreme", "#1A1A1A", "A public incident. Reach out today."),
]
NAME = {l: n for l, n, _, _ in LEVELS}
COLOR = {l: c for l, _, c, _ in LEVELS}


@dataclass
class _S:  # lightweight signal for rescoring from CSV
    family: str
    score: float
    author: str = ""


def level_for(score: float, incident: bool, cfg: dict) -> int:
    t = cfg["forecast"]["thresholds"]
    lvl = 1
    for i, name in enumerate(["moderate", "considerable", "high"], start=2):
        if score >= t[name]:
            lvl = i
    if incident and lvl >= cfg["forecast"]["incident_min_level"]:
        lvl = 5
    return lvl


# The three stations that feed the forecast (see README). Supporting families roll up into Loaded slope.
STATIONS = {"fresh_tracks": "Fresh tracks", "lift_line": "Lift line"}


def stations_for(families) -> list[str]:
    fam = set(families)
    out = ["Loaded slope"] if fam - set(STATIONS) else []
    return out + [STATIONS[f] for f in STATIONS if f in fam]


def accounts(signals: pd.DataFrame, now: datetime, cfg: dict) -> pd.DataFrame:
    """Score every qualified account as of `now`, using only signals created before `now`."""
    hl = cfg["scoring"]["recency_half_life_days"]
    f = cfg["forecast"]
    trust = re.compile(f["incident_title_regex"])
    rows = []
    sig = signals[signals["created_at"].map(lambda c: _dt(c) <= now)]
    for org, g in sig.groupby("org"):
        scored = sorted(
            ((_S(r.family, signal_score(r.weight, r.created_at, r.reactions, r.comments, now, hl),
                 r.author if isinstance(r.author, str) else ""), r)
             for r in g.itertuples()), key=lambda x: -x[0].score)
        score = org_score([s for s, _ in scored])
        incident_rows = [r for _, r in scored
                         if r.reactions >= f["incident_reactions"]
                         or (trust.search(r.title) and r.reactions + r.comments >= f["incident_trust_engagement"])]
        incident = bool(incident_rows)
        top = scored[0][1]
        last_24h = sorted((r for _, r in scored if (now - _dt(r.created_at)).total_seconds() <= 86400),
                          key=lambda r: r.created_at, reverse=True)  # newest first
        rows.append({
            "org": org, "score": round(score, 2), "n_signals": len(g),
            "n_authors": int(g["author"].dropna().str.lower().nunique()),
            "level": level_for(score, incident, cfg),
            "incident": incident,
            "incident_url": incident_rows[0].url if incident else "",
            "incident_title": incident_rows[0].title if incident else "",
            "top_signal_title": top.title, "top_signal_url": top.url, "top_signal_date": top.created_at[:10],
            "stations": " + ".join(stations_for(g["family"])),
            "n_stations": len(stations_for(g["family"])),
            "fresh_24h": len(last_24h),
            # who the new activity came from: users hitting problems (demand) vs the team building
            "fresh_24h_users": sum(1 for r in last_24h if r.author_association not in TEAM_ASSOC),
            "fresh_24h_team": sum(1 for r in last_24h if r.author_association in TEAM_ASSOC),
            "fresh_24h_urls": " | ".join(r.url for r in last_24h[:3]),
            "fresh_24h_titles": " | ".join(r.title for r in last_24h[:3]),
        })
    df = pd.DataFrame(rows).sort_values("score", ascending=False)
    df["level_name"] = df["level"].map(NAME)
    return df.reset_index(drop=True)
