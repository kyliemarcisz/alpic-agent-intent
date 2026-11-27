"""Snow study stations 2 and 3: Fresh tracks (changelogs) and Lift line (job posts).

Station 1, Loaded slope (GitHub), lives in pipeline.py and runs live on every run.
Stations 2 and 3 run their collectors where the network allows (daily GitHub Action);
each run also writes a dated snapshot to data/stations/, and the pipeline scores from
the snapshot. That keeps every run reproducible and every signal traceable to a URL.

    Fresh tracks  a changelog / news entry launching MCP or agent support in the window
                  -> "they just shipped; the infra problems come next"
    Lift line     an open role that OWNS the company's product MCP server or agent
                  experience -> "they are about to build it"
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests

from .pipeline import Signal

# A role counts only if it builds or owns the company's OWN agent surface.
# "Uses MCP internally" (security, GTM, internal tooling) is not a buying signal for Alpic.
OWNS_PRODUCT_MCP = re.compile(
    r"(?i)(own|build|extend|ship|maintain)[^.]{0,60}\b(our|the)\b[^.]{0,30}\b(mcp server|mcp servers|agent experience|"
    r"agent integrations|chatgpt app|claude connector)")
INTERNAL_ONLY = re.compile(r"(?i)(internal tooling|internal ai|gtm|security workflows|enterprise security|it operations)")
AGENT_LAUNCH = re.compile(r"(?i)\b(mcp|model context protocol|ai agents?|agentic|claude|chatgpt|connector|llms\.txt|x402)\b")

# Prompt for the LLM extraction step in Fresh tracks (changelog pages differ too much for one parser).
EXTRACT_PROMPT = (
    "From this changelog page, list every entry dated between {start} and {end}. "
    "Return JSON: [{{date: YYYY-MM-DD, title, url, summary}}]. Use the entry's own date; "
    "if only a relative or inferred date exists, add date_quality explaining it.")


# --------------------------------------------------------------------------- live collectors
def collect_lift_line(boards: dict[str, str], start: str) -> list[dict]:
    """boards: {org: 'greenhouse:<token>' | 'ashby:<name>' | 'lever:<name>'}. Public, no-auth ATS APIs."""
    out = []
    for org, b in boards.items():
        ats, name = b.split(":", 1)
        try:
            if ats == "greenhouse":
                jobs = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{name}/jobs",
                                    params={"content": "true"}, timeout=20).json().get("jobs", [])
                rows = [(j["title"], j["absolute_url"], j.get("updated_at", "")[:10], j.get("content", "")) for j in jobs]
            elif ats == "ashby":
                jobs = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{name}",
                                    params={"includeCompensation": "false"}, timeout=20).json().get("jobs", [])
                rows = [(j["title"], j["jobUrl"], j.get("publishedAt", "")[:10], j.get("descriptionPlain", "")) for j in jobs]
            else:  # lever
                jobs = requests.get(f"https://api.lever.co/v0/postings/{name}", params={"mode": "json"}, timeout=20).json()
                rows = [(j["text"], j["hostedUrl"],
                         datetime.fromtimestamp(j.get("createdAt", 0) / 1000, timezone.utc).date().isoformat(),
                         j.get("descriptionPlain", "")) for j in jobs]
        except requests.RequestException:
            continue
        for title, url, date, text in rows:
            if OWNS_PRODUCT_MCP.search(text) and not INTERNAL_ONLY.search(title):
                out.append({"org": org, "title": title, "url": url, "date": date,
                            "date_quality": "ATS posted/updated date", "evidence": OWNS_PRODUCT_MCP.search(text).group(0)})
    return out


def collect_fresh_tracks(pages: dict[str, str], start: str, end: str, llm) -> list[dict]:
    """pages: {org: changelog_url}. llm(prompt, text) -> JSON list. Keeps agent-related launches only."""
    out = []
    for org, url in pages.items():
        try:
            html = requests.get(url, timeout=20).text
        except requests.RequestException:
            continue
        for e in llm(EXTRACT_PROMPT.format(start=start, end=end), html):
            if start <= e.get("date", "") <= end and AGENT_LAUNCH.search(e.get("title", "") + " " + e.get("summary", "")):
                out.append({"org": org, **e, "evidence": e.get("summary", "")})
    return out


# --------------------------------------------------------------------------- snapshots -> signals
def load_station_signals(cfg: dict, start: datetime, end: datetime) -> list[Signal]:
    sigs = []
    for name, spec in cfg["stations"].items():
        path = Path(spec["snapshot"])
        if not path.exists():
            continue
        snap = json.loads(path.read_text())
        for it in snap["items"]:
            date = it.get("date") or snap["captured"]  # undated open role: seen on capture day
            d = datetime.fromisoformat(date).replace(tzinfo=timezone.utc)
            # Lift line counts while the role is open; Fresh tracks only inside the window
            if name == "fresh_tracks" and not (start <= d <= end):
                continue
            sigs.append(Signal(
                family=name, weight=spec["weight"], alpic_product=spec["alpic_product"],
                repo="", org=it["org"], number=0, kind=name, title=it["title"], url=it["url"],
                author="", author_association="", created_at=d.isoformat().replace("+00:00", "Z"),
                reactions=0, comments=0, state="open"))
    return sigs
