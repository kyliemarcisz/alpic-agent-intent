"""Daily Agent Avalanche Forecast: who to contact today, and why.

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

    # The one list that matters: who to contact today. Our 10 leads + watchlist, plus any public incident.
    acts = {}
    for x in today.itertuples():
        ours = x.org in contacts
        why, nxt, link = [], "", ""
        if x.level == 5:
            why.append(f"Public incident: {short(str(x.incident_title).split(' (')[0])}")
            nxt, link = "Reach out today with help, not a pitch", x.incident_url
        if ours and x.delta > 0:
            why.append(f"Heating up: {NAME.get(x.prev_level, 'new')} to {NAME[x.level]} since yesterday")
        if ours and x.fresh_24h_users:
            n = x.fresh_24h_users
            why.append(f"{n} new issues from users since yesterday" if n > 1 else "1 new issue from a user since yesterday")
            link = link or x.fresh_24h_urls.split(" | ")[0]
        if why:
            tier = contacts[x.org]["tier"] if ours else ""
            nxt = nxt or ("Send the approved first message today" if tier in ("A", "B")
                          else "Watchlist: consider adding to the lead list")
            acts[x.org] = dict(org=x.org, level=x.level, why=why, next=nxt, link=link, lead=tier in ("A", "B"),
                               heating=ours and x.delta > 0, users=x.fresh_24h_users, score=x.score)
    # incident first, then accounts heating up, then leads before watchlist, then most user demand
    actions = sorted(acts.values(), key=lambda a: (a["level"] != 5, not a["heating"], not a["lead"],
                                                   -a["users"], -a["score"]))[:5]
    radar = today[(~today["org"].isin(list(contacts))) & (today["delta"] > 0) & (today["level"] >= FOCUS)
                  & (today["level"] < 5)].sort_values("score", ascending=False).head(3)

    return dict(day=day, now=now, source=source, today=today, warnings=warnings, moves=moves,
                fresh=fresh, slabs=slabs, top=top, counts=counts, who=who, n=len(today),
                actions=actions, radar=radar)


def short(s: str, n: int = 90) -> str:
    s = str(s)
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "..."


# ------------------------------------------------------------------ renderers
def to_markdown(r) -> str:
    who = r["who"]
    L = [f"# Agent Avalanche Forecast, {r['day']:%a %b %d, %Y}",
         f"{len(r['actions'])} accounts to contact today · {r['n']} companies tracked on GitHub", "",
         "## Who to contact today"]
    for i, a in enumerate(r["actions"], 1):
        c, n = who(a["org"])
        link = f" ([link]({a['link']}))" if a["link"] else ""
        L.append(f"{i}. **{c}**{f' · {n}' if n else ''} ({NAME[a['level']]}): {'; '.join(a['why'])}{link}. "
                 f"Next: {a['next']}.")
    if not r["actions"]:
        L.append("Nothing new on our accounts today.")
    if len(r["radar"]):
        L += ["", "## New on the radar",
              ", ".join(f"{x.org} ({NAME[x.level]})" for x in r["radar"].itertuples())]
    L += ["", "_Danger level = how much public MCP pain an account showed this month: "
              "Moderate, Considerable, High, Extreme (a public incident)._"]
    return "\n".join(L) + "\n"


def to_slack(r) -> dict:
    who = r["who"]
    emoji = {1: ":large_green_circle:", 2: ":large_yellow_circle:", 3: ":large_orange_circle:",
             4: ":red_circle:", 5: ":black_circle:"}
    lines = []
    for a in r["actions"]:
        c, n = who(a["org"])
        why = "; ".join(a["why"])
        why = f"<{a['link']}|{why}>" if a["link"] else why
        lines.append(f"{emoji[a['level']]} *{c}*{f' · {n}' if n else ''}\n      {why}\n      _Next: {a['next']}_")
    b = [{"type": "header", "text": {"type": "plain_text", "text": f"Who to contact today, {r['day']:%a %b %d}"}},
         {"type": "section", "text": {"type": "mrkdwn", "text": "\n".join(lines) or "Nothing new on our accounts today."}}]
    if len(r["radar"]):
        b.append({"type": "context", "elements": [{"type": "mrkdwn", "text": "New on the radar: " + ", ".join(
            f"{x.org} ({NAME[x.level]})" for x in r["radar"].itertuples())}]})
    return {"blocks": b}


def to_html(r) -> str:
    who = r["who"]
    e = html.escape

    def pill(l):
        fg = "#071717" if l in (1, 2, 3) else "#FFFFFF"
        return f'<span class="pill" style="background:{COLOR[l]};color:{fg}">{NAME[l]}</span>'

    rows = ""
    for i, a in enumerate(r["actions"], 1):
        c, n = who(a["org"])
        why = "<br>".join(e(w) for w in a["why"])
        if a["link"]:
            why = f'<a href="{e(a["link"])}">{why}</a>'
        warn = " warn" if a["level"] == 5 else ""
        rows += (f'<div class="row{warn}"><div class="num">{i}</div><div class="l">'
                 f'<div class="co">{e(c)}{f"<span class=who> · {e(n)}</span>" if n else ""}</div>'
                 f'<div class="why">{why}</div><div class="next">Next: {e(a["next"])}</div></div>'
                 f'<div class="r">{pill(a["level"])}</div></div>')
    rows = rows or '<div class="empty">Nothing new on our accounts today.</div>'
    radar = ""
    if len(r["radar"]):
        radar = ('<div class="radar"><b>New on the radar:</b> ' + ", ".join(
            f"{e(x.org)} ({NAME[x.level]})" for x in r["radar"].itertuples()) + "</div>")

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Agent Avalanche Forecast {r['day']}</title>
<style>
:root{{--ink:#071717;--line:#E2E8E4;--muted:#5E6B68;--mag:#C7084F;--cyan:#89F0EB}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:#EEF3F0;font-family:Inter,system-ui,sans-serif;color:var(--ink);padding:40px}}
.card{{max-width:760px;margin:0 auto;background:#fff;border:1px solid var(--line);border-radius:16px;overflow:hidden}}
.top{{background:var(--ink);color:#fff;padding:28px 32px 24px}}
.tag{{font:500 12px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.08em;color:var(--cyan)}}
h1{{font:700 30px/1.15 Inter,sans-serif;margin-top:10px;letter-spacing:-.01em}}
.meta{{font:400 14px/1.4 Inter;color:#B9C7C4;margin-top:6px}}
section{{padding:8px 32px 8px}}
.row{{display:flex;align-items:flex-start;gap:16px;padding:18px 0;border-bottom:1px solid var(--line)}}
.row:last-child{{border-bottom:0}}
.row.warn{{background:#FFF4F6;margin:0 -32px;padding:18px 32px}}
.num{{font:700 15px/1 'JetBrains Mono',monospace;color:var(--muted);width:18px;padding-top:3px}}
.l{{flex:1;min-width:0}}
.co{{font:700 17px/1.3 Inter}} .who{{font-weight:400;color:var(--muted)}}
.why,.why a{{font:400 14.5px/1.45 Inter;color:var(--ink);text-decoration:none;margin-top:4px}}
.next{{font:600 13px/1.4 Inter;color:var(--mag);margin-top:6px}}
.pill{{font:600 12px/1 Inter;padding:6px 10px;border-radius:999px;white-space:nowrap}}
.radar{{margin:8px 32px 0;padding:14px 0 0;border-top:1px solid var(--line);font:400 13px/1.5 Inter;color:var(--muted)}}
.radar b{{color:var(--ink)}}
.empty{{font:400 14px Inter;color:var(--muted);padding:18px 0}}
.foot{{padding:16px 32px 22px;font:400 12px/1.5 Inter;color:var(--muted);margin-top:14px;display:flex;justify-content:space-between;gap:20px}}
.foot b{{color:var(--ink);font-weight:600}}
</style></head><body><div class="card">
<div class="top"><div class="tag">[ AGENT AVALANCHE FORECAST ]</div><h1>Who to contact today</h1>
<div class="meta">{r['day']:%a, %b %d, %Y} · {len(r['actions'])} accounts to contact · {r['n']} companies tracked on GitHub</div></div>
<section>{rows}</section>
{radar}
<div class="foot"><span>Danger level = how much public MCP pain an account showed this month. Extreme = a public incident.</span><span><b>alpic.ai</b> · GTM</span></div>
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
