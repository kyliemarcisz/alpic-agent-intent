"""Merge pipeline signals with the verified contact layer into the final lead list.

    python build_leads.py   ->  output/final_leads.csv, output/final_leads.md

Fails loudly if a chosen signal URL is not in the pipeline output, so every lead
is traceable to a signal the workflow actually captured.
"""
from pathlib import Path

from datetime import datetime, timezone

import pandas as pd
import yaml

import os

from agent_intent.contacts import resolve
from agent_intent.forecast import accounts, stations_for
from agent_intent.github_client import GitHub

TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
gh = GitHub(TOKEN) if TOKEN else None  # no token: contact resolution is skipped, verified layer used as-is

# Pick the run: tier -> ski run + sequence (see OUTREACH.md, "The descent")
RUN = {"A": "First chair", "B": "Groomed run", "C": "Base lodge"}
DESCENT = {
    "First chair": [("Day 0", "internal", "Lift ticket: run Beacon if their server is public, or deploy their open-source server on Alpic and run it there; paste the top finding in approve.csv"),
                    ("Day 1", "X DM / LinkedIn message", "Engineer: the approved first message (Beacon-led if a finding was pasted, otherwise issue-led)"),
                    ("Day 2", "Email", "Engineer: findings as screenshots + the live endpoint URL. One CTA: 15 min"),
                    ("Day 4", "LinkedIn connect", "Buyer: the demand evidence (links to their users' issues)"),
                    ("Day 6", "Email", "Engineer: Fresh powder bump, the newest signal from the Snow Report"),
                    ("Day 8", "Email", "Buyer: business case + 2-week pilot"),
                    ("Day 12", "Email", "Last chair: 'leaving the endpoint up until Friday'")],
    "Groomed run": [("Day 0", "internal", "Lift ticket: Beacon check where the server is public"),
                    ("Day 1", "X DM / LinkedIn", "Their thread + offer the Beacon results"),
                    ("Day 3", "Email", "Results + one matching Alpic customer story"),
                    ("Day 6", "LinkedIn", "Buyer: demand evidence"),
                    ("Day 10", "Email", "Last chair: office hours on remote MCP + OAuth")],
    "Base lodge": [("Weekly", "X follow + newsletter", "Nurture; promoted to a run the day a second station fires")],
}


def md(d) -> str:
    """'Nov 21' on every OS (strftime's %-d does not work on Windows)."""
    d = datetime.fromisoformat(str(d)[:10])
    return f"{d:%b} {d.day}"


def short(s: str, n: int = 60) -> str:
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "..."


def opener(r: dict, lift: str = "", fresh: str = "") -> tuple[str, str]:
    """Touch 1, written from the lead's own signals. Never pitched inside their GitHub thread."""
    first = r["name"].split()[0] if "to confirm" not in r["name"] else "there"
    day = md(r["signal_date"])
    co = r["company"].split(" (")[0]
    body = [f"Hi {first}, saw the {day} issue on your MCP server: \"{short(r['signal'])}\" ({{link}})."]
    if fresh:
        body.append(f"Congrats on the {md(fresh)} launch, too.")
    if lift:
        body.append(f"Noticed you're hiring for {lift} as well.")
    body.append("Alpic hosts remote MCP servers, handles transport and sign-in at its gateway, "
                "and shows every tool call. Worth 15 minutes?")
    return f"{co} MCP server: a free Beacon readout?", " ".join(body)

sig = pd.read_csv("output/signals_qualified.csv").set_index("url")
auto = pd.read_csv("output/leads.csv").set_index("org")
spec = yaml.safe_load(Path("enrichment/verified_leads.yaml").read_text())
cfg = yaml.safe_load(Path("config.yaml").read_text())
as_of = cfg.get("as_of") or spec.get("as_of")
now = (datetime.fromisoformat(as_of).replace(hour=23, minute=59, tzinfo=timezone.utc) if as_of
       else datetime.now(timezone.utc))
fc = accounts(sig.reset_index(), now, cfg).set_index("org")

rows = []
for l in spec["leads"]:
    missing = [u for u in l["signals"] if u not in sig.index]
    if missing:
        raise SystemExit(f"{l['org']}: signal not found in pipeline output: {missing}")
    s = sig.loc[l["signals"]].sort_values("created_at", ascending=False)
    top = sig.loc[l["signals"][0]]
    a = auto.loc[l["org"]] if l["org"] in auto.index else None
    c = l["contact"]
    st = stations_for(s["family"])
    # Who's on the slope: resolve the login to a reachable person (see agent_intent/contacts.py)
    lift = s[s["family"] == "lift_line"]
    res = resolve(gh, c["login"], l["org"], l["company"],
                  (lift["title"].iloc[0], lift.index[0]) if len(lift) else None) if gh else {}
    if res.get("name") and ("to confirm" in c["name"] or c["name"] == c["login"]):
        c = {**c, "name": res["name"]}  # verified layer had no name: take the resolver's
    found_via = res.get("found_via") or "profile check (manual)"
    if res and not res.get("verified_domain"):
        same = res.get("name", "").lower() == c["name"].lower()
        found_via = "profile check + commit name matches" if same else "profile check (manual)"
    rows.append({
        "org": l["org"],
        "tier": l["tier"],
        "run": RUN[l["tier"]],
        "stations": " + ".join(st),
        "avalanche_risk": "Stacked slab" if len(st) >= 2 else "",
        "play": l.get("play", "Scale"),
        "danger_level": fc.loc[l["org"], "level_name"],
        "score": round(float(a["score"] if a is not None else fc.loc[l["org"], "score"]), 1),
        "name": c["name"],
        "role": c["role"],
        "company": l["company"],
        "contact_github": c["source"],
        "contact_found_via": found_via,
        "employment_verified": res.get("verified_domain", ""),
        "contact_fallback": res.get("fallback", ""),
        "contact_next_checks": "; ".join(res.get("next_checks", [])),
        "contact_x": c.get("x", ""),
        "contact_linkedin": c.get("linkedin", ""),
        "signal": top["title"],
        "signal_link": l["signals"][0],
        "signal_date": top["created_at"][:10],
        "signal_family": top["family"],
        "supporting_signals": " | ".join(f"{d[:10]} {u}" for u, d in zip(s.index, s["created_at"]) if u != l["signals"][0]),
        "signals_30d_total": int(a["n_signals"] if a is not None else fc.loc[l["org"], "n_signals"]),
        "headline": l.get("headline", top["title"]),
        "why_now": " ".join(l["why_now"].split()),
        "alpic_angle": l["alpic_angle"],
        "buyer_to_multithread": (f'{l["buyer"]["name"]}, {l["buyer"]["title"]}' if l.get("buyer")
                                 else f'{l["buyer_to_multithread"]} (role, name to find)'),
        "buyer_source": l["buyer"]["source"] if l.get("buyer") else "",
    })

for r, l in zip(rows, spec["leads"]):
    s = sig.loc[l["signals"]]
    pick = lambda f: s[s["family"] == f]["title"].iloc[0] if (s["family"] == f).any() else ""
    fr = s[s["family"] == "fresh_tracks"]["created_at"]
    r["opener_subject"], r["opener_body"] = opener(r, pick("lift_line"), fr.iloc[0] if len(fr) else "")
    if l.get("opener"):  # hand-written first touch beats the template
        r["opener_body"] = " ".join(l["opener"].split())
    r["opener_body"] = r["opener_body"].replace("{link}", r["signal_link"])
df = pd.DataFrame(rows)
df["tier_rank"] = df["tier"].map({"A": 0, "B": 1, "C": 2})
df = df.sort_values(["tier_rank", "score"], ascending=[True, False]).drop(columns="tier_rank")

# Only the top N buyable accounts go to approval; Base lodge and overflow go to the watchlist
max_n = int(cfg.get("max_leads", 10))
ready = df[df["tier"] != "C"]
watch = pd.concat([ready.iloc[max_n:], df[df["tier"] == "C"]])
df = ready.head(max_n).reset_index(drop=True)
watch[["org", "tier", "company", "name", "role", "danger_level", "headline", "signal_link", "signal_date"]].to_csv(
    "output/watchlist.csv", index=False)
df.to_csv("output/final_leads.csv", index=False)

# The approval sheet: one row per lead, open in Excel or Google Sheets, type yes or no in column A
first = lambda n: n.split()[0]
pd.DataFrame({
    "approve": "",
    "beacon_finding": "",
    "rank": range(1, len(df) + 1),
    "company": df["company"].str.split(" (", regex=False).str[0],
    "contact": df["name"],
    "role": df["role"].str.split(r",| \(| on | at ", regex=True).str[0].str.strip()
            + df["role"].str.contains("to confirm").map({True: " (title to confirm)", False: ""}),
    "fit": df["tier"].map({"A": "Strong: likely to buy hosting", "B": "Medium: big team, pitch audit + analytics"}),
    "pitch": df["alpic_angle"],
    "why_now": df["headline"] + " (" + df["signal_date"].map(md) + ")",
    "signal_link": df["signal_link"],
    "first_message": df["opener_body"] if "opener_body" in df else "",
    "buyer": df["buyer_to_multithread"],
    "linkedin": df["contact_linkedin"].fillna(""),
}).to_csv("output/approve.csv", index=False, encoding="utf-8-sig")

md = ["| # | Run (danger) | Stations | Name | Role | Company | Signal (date) | Why now |",
      "|---|---|---|---|---|---|---|---|"]
for i, r in enumerate(df.itertuples(), 1):
    md.append(f"| {i} | {r.run} ({r.danger_level}) | {r.stations} | {r.name} | {r.role} | {r.company} | "
              f"[{r.signal}]({r.signal_link}) ({r.signal_date}) | {r.why_now} |")
Path("output/final_leads.md").write_text("\n".join(md) + "\n")

# The descent: one outreach card per lead (opener + dated sequence)
D = ["# The descent: outreach per lead", "",
     "Generated by build_leads.py from each lead's own signal. Day 0 is the day the account enters the run.", ""]
for i, r in enumerate(df.itertuples(), 1):
    D += [f"## {i}. {r.company}: {r.name}, {r.role}",
          f"**{r.run}** · danger {r.danger_level} · stations: {r.stations}{' · **' + r.avalanche_risk + '**' if r.avalanche_risk else ''} · play: {r.play}", "",
          f"Why now: {r.why_now}", "",
          f"Contact found via: {r.contact_found_via}" + (f" (@{r.employment_verified})" if r.employment_verified else "")
          + (f" · if no reply, route to: {r.contact_fallback}" if r.contact_fallback else ""), "",
          f"**Subject:** {r.opener_subject}  ", f"{r.opener_body}", "",
          "| When | Channel | Touch |", "|---|---|---|"]
    D += [f"| {d} | {c} | {x} |" for d, c, x in DESCENT[r.run]]
    D += [f"", f"Buyer to multithread: {r.buyer_to_multithread}", ""]
Path("output/the_descent.md").write_text("\n".join(D))
print(df[["run", "danger_level", "stations", "name", "company", "contact_found_via", "employment_verified"]].to_string(index=False))
