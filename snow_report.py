"""Daily Snow Report: what changed on the mountain since yesterday.

    python snow_report.py --as-of 2026-11-26
    SLACK_WEBHOOK_URL=... python snow_report.py     # also posts to Slack

Reads output/signals_qualified.csv (from run.py). Yesterday comes from
output/history/<yesterday>.csv when it exists, otherwise it is replayed from the same
signals with the clock set back 24h (only signals created before then count), so the
very first report still shows real movement.

Writes output/snow_report.md, output/snow_report.slack.json, output/snow_report.html
and today's snapshot to output/history/.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
import yaml

from agent_intent.forecast import COLOR, LEVELS, NAME, accounts

OUT = Path("output")
HIST = OUT / "history"
FOCUS = 3  # Considerable and above are worth a salesperson's morning


def load_contacts() -> dict:
    """Contacts per org. Prefers the leads + watchlist, where contacts.resolve has filled in real names."""
    files = [f for f in (Path("output/final_leads.csv"), Path("output/watchlist.csv")) if f.exists()]
    if files:
        d = pd.concat([pd.read_csv(f) for f in files])
        if "org" in d:
            return {r.org: {"company": r.company, "name": r.name, "tier": r.tier} for r in d.itertuples()}
    p = Path("enrichment/verified_leads.yaml")
    if not p.exists():
        return {}
    return {l["org"]: {"company": l["company"], "name": l["contact"]["name"], "tier": l["tier"]}
            for l in yaml.safe_load(p.read_text())["leads"]}


def build(as_of: str | None):
    cfg = yaml.safe_load(Path("config.yaml").read_text())
    now = (datetime.fromisoformat(as_of) + timedelta(hours=23, minutes=59)).replace(tzinfo=timezone.utc) \
        if as_of else datetime.now(timezone.utc)
    day = now.date()
    sig = pd.read_csv(OUT / "signals_qualified.csv")

    today = accounts(sig, now, cfg)
    prev_path = HIST / f"{day - timedelta(days=1)}.csv"
    if prev_path.exists():
        yday, source = pd.read_csv(prev_path), "snapshot"
    else:
        yday, source = accounts(sig, now - timedelta(days=1), cfg), "replay"
    HIST.mkdir(parents=True, exist_ok=True)
    today.to_csv(HIST / f"{day}.csv", index=False)
    today.to_csv(OUT / "forecast.csv", index=False)

    contacts = load_contacts()
    prev_level = dict(zip(yday["org"], yday["level"]))
    today["prev_level"] = today["org"].map(prev_level).fillna(0).astype(int)
    today["delta"] = today["level"] - today["prev_level"]

    def who(org):
        c = contacts.get(org)
        return (c["company"], c["name"]) if c else (org, "")

    warnings = today[today["level"] == 5]
    moves = today[(today["delta"] != 0) & ((today["level"] >= FOCUS) | (today["prev_level"] >= FOCUS))]
    moves = moves.sort_values(["delta", "score"], ascending=[False, False]).head(6)
    fresh = today[(today["fresh_24h"] > 0) & (today["level"] >= FOCUS)]
    fresh = fresh.sort_values(["fresh_24h_users", "score"], ascending=False).head(6)  # user demand first
    slabs = today[today["n_stations"] >= 2].sort_values(["n_stations", "score"], ascending=False).head(6)
    top = today.head(5)
    counts = today["level"].value_counts().to_dict()

    return dict(day=day, now=now, source=source, today=today, warnings=warnings, moves=moves,
                fresh=fresh, slabs=slabs, top=top, counts=counts, who=who, n=len(today))


# ------------------------------------------------------------------ renderers
def split_label(x) -> str:
    """'11 new: 3 from users, 8 from the team' (zero parts dropped)."""
    parts = []
    if x.fresh_24h_users:
        parts.append(f"{x.fresh_24h_users} from {'a user' if x.fresh_24h_users == 1 else 'users'}")
    if x.fresh_24h_team:
        parts.append(f"{x.fresh_24h_team} from the team")
    if len(parts) == 1:
        return f"{x.fresh_24h} new, all from {'users' if x.fresh_24h_users else 'the team'}" \
            if x.fresh_24h > 1 else f"1 new, from {'a user' if x.fresh_24h_users else 'the team'}"
    return f"{x.fresh_24h} new: " + ", ".join(parts)


def to_markdown(r) -> str:
    who = r["who"]
    L = [f"# Snow Report, {r['day']:%a %b %d, %Y}",
         f"{r['n']} companies on the mountain. " + " · ".join(
             f"{NAME[l]} {r['counts'].get(l, 0)}" for l, *_ in reversed(LEVELS)), ""]
    if len(r["warnings"]):
        L.append("## Avalanche warning")
        for x in r["warnings"].itertuples():
            c, n = who(x.org)
            L.append(f"- **{c}**{f' ({n})' if n else ''}: [{x.incident_title}]({x.incident_url})")
        L.append("")
    L += ["## Stacked slabs: 2+ stations fired (Loaded slope, Fresh tracks, Lift line)"]
    for x in r["slabs"].itertuples():
        c, n = who(x.org)
        L.append(f"- **{c}** ({NAME[x.level]}): {x.stations}{f', contact {n}' if n else ''}")
    if not len(r["slabs"]):
        L.append("- None today.")
    L.append("")
    L.append("## Level changes since yesterday")
    for x in r["moves"].itertuples():
        c, n = who(x.org)
        arrow = "up" if x.delta > 0 else "down"
        L.append(f"- **{c}** {NAME.get(x.prev_level, 'new')} to {NAME[x.level]} ({arrow})"
                 f"{f', contact {n}' if n else ''}")
    if not len(r["moves"]):
        L.append("- No level changes.")
    L += ["", "## Fresh powder: new GitHub activity in the last 24h",
          "_New MCP issues and pull requests since yesterday. Users = demand (strongest buying signal). "
          "Team = they are building it themselves._", ""]
    for x in r["fresh"].itertuples():
        c, _ = who(x.org)
        t, u = x.fresh_24h_titles.split(" | ")[0], x.fresh_24h_urls.split(" | ")[0]
        L.append(f"- **{c}** ({NAME[x.level]}): {split_label(x)}. Latest: [{t}]({u})")
    L += ["", "## Top runs today"]
    for i, x in enumerate(r["top"].itertuples(), 1):
        c, n = who(x.org)
        L.append(f"{i}. **{c}** {NAME[x.level]}, score {x.score:.1f}{f', contact {n}' if n else ''}")
    L += ["", f"_Yesterday from {r['source']}. Levels: Low < 3 < Moderate < 8 < Considerable < 18 < High; "
              f"Extreme = public incident._"]
    return "\n".join(L) + "\n"


def to_slack(r) -> dict:
    who = r["who"]
    emoji = {1: ":large_green_circle:", 2: ":large_yellow_circle:", 3: ":large_orange_circle:",
             4: ":red_circle:", 5: ":black_circle:"}
    b = [{"type": "header", "text": {"type": "plain_text", "text": f"Snow Report, {r['day']:%a %b %d}"}},
         {"type": "context", "elements": [{"type": "mrkdwn", "text": f"{r['n']} companies on the mountain · " + " · ".join(
             f"{emoji[l]} {r['counts'].get(l, 0)}" for l, *_ in reversed(LEVELS))}]}]
    for x in r["warnings"].itertuples():
        c, n = who(x.org)
        b.append({"type": "section", "text": {"type": "mrkdwn",
                  "text": f"{emoji[5]} *Avalanche warning: {c}*{f' · {n}' if n else ''}\n<{x.incident_url}|{x.incident_title}>"}})
    b.append({"type": "divider"})
    lines = []
    for x in r["moves"].itertuples():
        c, n = who(x.org)
        lines.append(f"{emoji[x.level]} *{c}* {NAME.get(x.prev_level, 'new')} → {NAME[x.level]}{f' · {n}' if n else ''}")
    b.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Level changes*\n" + ("\n".join(lines) or "None")}})
    lines = []
    for x in r["fresh"].itertuples():
        c, _ = who(x.org)
        t, u = x.fresh_24h_titles.split(" | ")[0], x.fresh_24h_urls.split(" | ")[0]
        lines.append(f"{emoji[x.level]} *{c}* · {split_label(x)}\n      Latest: <{u}|{t[:80]}>")
    b.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Fresh powder: new GitHub activity, last 24h*\n"
              "_Users = demand. Team = building it themselves._\n" + ("\n".join(lines) or "None")}})
    return {"blocks": b}


def to_html(r) -> str:
    who = r["who"]
    e = html.escape

    def pill(l):
        fg = "#071717" if l in (1, 2, 3) else "#FFFFFF"
        return f'<span class="pill" style="background:{COLOR[l]};color:{fg}">{NAME[l]}</span>'

    def row(company, contact, right, sub="", url=""):
        title = f'<a href="{e(url)}">{e(sub)}</a>' if url else e(sub)
        return (f'<div class="row"><div class="l"><div class="co">{e(company)}'
                f'{f"<span class=who> · {e(contact)}</span>" if contact else ""}</div>'
                f'{f"<div class=sub>{title}</div>" if sub else ""}</div><div class="r">{right}</div></div>')

    scale = "".join(
        f'<div class="seg"><div class="bar" style="background:{c}"></div><div class="n">{r["counts"].get(l, 0)}</div>'
        f'<div class="lab">{n}</div></div>' for l, n, c, _ in LEVELS)

    warn = "".join(
        f'<div class="warn"><div class="wtag">[ AVALANCHE WARNING ]</div>'
        f'<div class="wco">{e(who(x.org)[0])}<span class="who"> · {e(who(x.org)[1])}</span></div>'
        f'<a class="wlink" href="{e(x.incident_url)}">{e(x.incident_title)}</a></div>'
        for x in r["warnings"].itertuples())

    moves = "".join(
        row(who(x.org)[0], who(x.org)[1],
            f'<span class="from">{NAME.get(x.prev_level, "new")}</span><span class="arrow">→</span>{pill(x.level)}')
        for x in r["moves"].itertuples()) or '<div class="empty">No level changes.</div>'
    def marks(x):
        on = set(x.stations.split(" + "))
        return '<span class="mk">' + "".join(
            f'<i class="{"on" if s in on else ""}"></i>' for s in ("Loaded slope", "Fresh tracks", "Lift line")) + "</span>"

    slabs = "".join(
        row(who(x.org)[0], who(x.org)[1], f'{marks(x)}{pill(x.level)}', x.stations)
        for x in r["slabs"].itertuples()) or '<div class="empty">No stacked slabs today.</div>'

    def split(x):
        u, t = x.fresh_24h_users, x.fresh_24h_team
        seg = []
        if u:
            seg.append(f'<span class="su">{u} user{"s" if u != 1 else ""}</span>')
        if t:
            seg.append(f'<span class="st">{t} team</span>')
        return (f'<div class="fr"><div class="fn">{x.fresh_24h} new</div>'
                f'<div class="fs">{" · ".join(seg)}</div></div>')

    fresh = "".join(
        row(who(x.org)[0], "", f'{split(x)}{pill(x.level)}',
            "Latest: " + x.fresh_24h_titles.split(" | ")[0], x.fresh_24h_urls.split(" | ")[0])
        for x in r["fresh"].itertuples()) or '<div class="empty">No fresh snow.</div>'

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Snow Report {r['day']}</title>
<style>
:root{{--ink:#071717;--paper:#F7FAF7;--line:#E2E8E4;--muted:#5E6B68;--mag:#C7084F;--cyan:#89F0EB;--lime:#E3FFC5}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#EEF3F0;font-family:Inter,system-ui,sans-serif;color:var(--ink);padding:40px}}
.card{{max-width:760px;margin:0 auto;background:#fff;border:1px solid var(--line);border-radius:16px;overflow:hidden}}
.top{{background:var(--ink);color:#fff;padding:28px 32px 24px;position:relative;overflow:hidden}}
.top:after{{content:"";position:absolute;inset:0;background-image:linear-gradient(rgba(137,240,235,.07) 1px,transparent 1px),linear-gradient(90deg,rgba(137,240,235,.07) 1px,transparent 1px);background-size:24px 24px;pointer-events:none}}
.tag{{font:500 12px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.08em;color:var(--cyan)}}
h1{{font:700 30px/1.15 Inter,sans-serif;margin-top:10px;letter-spacing:-.01em}}
.meta{{font:400 14px/1.4 Inter;color:#B9C7C4;margin-top:6px}}
.scale{{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;padding:22px 32px;border-bottom:1px solid var(--line)}}
.bar{{height:6px;border-radius:2px}} .seg .n{{font:700 22px/1 Inter;margin-top:10px}} .seg .lab{{font:500 12px/1.3 Inter;color:var(--muted);margin-top:4px}}
.warn{{margin:22px 32px 0;padding:16px 18px;border-radius:12px;background:#FFF4F6;border:1px solid #F3C6D3}}
.wtag{{font:600 11px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.08em;color:var(--mag)}}
.wco{{font:700 17px/1.3 Inter;margin-top:8px}} .wlink{{display:block;font:400 14px/1.45 Inter;color:var(--ink);margin-top:4px;text-decoration:none}}
section{{padding:22px 32px 6px}}
h2{{font:600 12px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.08em;color:var(--muted);text-transform:uppercase;margin-bottom:8px}}
.row{{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:11px 0;border-bottom:1px solid var(--line)}}
.row:last-child{{border-bottom:0}}
.co{{font:600 15px/1.3 Inter}} .who{{font-weight:400;color:var(--muted)}}
.sub,.sub a{{font:400 13px/1.4 Inter;color:var(--muted);text-decoration:none;margin-top:2px}}
.r{{display:flex;align-items:center;gap:8px;white-space:nowrap}}
.pill{{font:600 12px/1 Inter;padding:6px 10px;border-radius:999px}}
.from{{font:500 12px/1 Inter;color:var(--muted)}} .arrow{{color:var(--muted)}}
.fr{{text-align:right;margin-right:4px}} .fn{{font:700 14px/1.2 Inter}} .fs{{font:500 12px/1.3 Inter;color:var(--muted);margin-top:2px}}
.mk{{display:flex;gap:3px;margin-right:6px}} .mk i{{width:9px;height:9px;border:1.5px solid var(--ink);display:inline-block}} .mk i.on{{background:var(--ink)}}
.su{{color:#C7084F;font-weight:600}} .st{{color:#0E7C76;font-weight:600}}
.explain{{font:400 13px/1.5 Inter;color:var(--muted);margin:-2px 0 6px}}
.empty{{font:400 14px Inter;color:var(--muted);padding:10px 0}}
.foot{{padding:18px 32px 24px;font:400 12px/1.5 Inter;color:var(--muted);border-top:1px solid var(--line);margin-top:16px;display:flex;justify-content:space-between}}
.foot b{{color:var(--ink);font-weight:600}}
</style></head><body><div class="card">
<div class="top"><div class="tag">[ SNOW REPORT ]</div><h1>Agent Avalanche Forecast</h1>
<div class="meta">{r['day']:%a, %b %d, %Y} · {r['n']} companies on the mountain · GitHub, last 30 days</div></div>
<div class="scale">{scale}</div>
{warn}
<section><h2>Stacked slabs · 2+ stations fired</h2>
<div class="explain">Stations: <b>Loaded slope</b> (issues on their MCP repo) · <b>Fresh tracks</b> (MCP / agent launch in the changelog) · <b>Lift line</b> (hiring to own their MCP or agent experience). Two or more stacked = start control work today.</div>{slabs}</section>
<section><h2>Level changes since yesterday</h2>{moves}</section>
<section><h2>Fresh powder · new GitHub activity, last 24h</h2>
<div class="explain">New MCP issues and pull requests since yesterday. <span class="su">Users</span> = demand, the strongest buying signal. <span class="st">Team</span> = they are building it themselves.</div>{fresh}</section>
<div class="foot"><span>Levels on fixed score thresholds. Extreme = public incident.</span><span><b>alpic.ai</b> · GTM</span></div>
</div></body></html>"""


def trim_png(path: Path, pad: int = 80):
    """Crop the empty page below the card so the PNG fits its content."""
    from PIL import Image, ImageChops
    im = Image.open(path).convert("RGB")
    bg = Image.new("RGB", im.size, im.getpixel((2, 2)))
    box = ImageChops.difference(im, bg).getbbox()
    if box:
        im.crop((0, 0, im.size[0], min(im.size[1], box[3] + pad))).save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of")
    args = ap.parse_args()
    r = build(args.as_of)
    (OUT / "snow_report.md").write_text(to_markdown(r))
    slack = to_slack(r)
    (OUT / "snow_report.slack.json").write_text(json.dumps(slack, indent=2))
    (OUT / "snow_report.html").write_text(to_html(r))
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome:  # PNG of the card, for decks and posts
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                        "--window-size=840,2400", "--force-device-scale-factor=2",
                        f"--screenshot={(OUT / 'snow_report.png').resolve()}",
                        str((OUT / "snow_report.html").resolve())], capture_output=True, timeout=60)
        trim_png(OUT / "snow_report.png")
    hook = os.environ.get("SLACK_WEBHOOK_URL")
    if hook:
        requests.post(hook, json=slack, timeout=15).raise_for_status()
        print("posted to Slack")
    print(to_markdown(r))


if __name__ == "__main__":
    main()
