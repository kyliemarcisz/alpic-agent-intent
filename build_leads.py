"""Merge pipeline signals with the verified contact layer into the final lead list.

    python build_leads.py   ->  output/final_leads.csv, output/final_leads.md

Fails loudly if a chosen signal URL is not in the pipeline output, so every lead
is traceable to a signal the workflow actually captured.
"""
from pathlib import Path

from datetime import datetime, timezone

import pandas as pd
import yaml

from agent_intent.forecast import accounts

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
    rows.append({
        "tier": l["tier"],
        "danger_level": fc.loc[l["org"], "level_name"],
        "score": round(float(a["score"]), 1) if a is not None else None,
        "name": c["name"],
        "role": c["role"],
        "company": l["company"],
        "contact_github": c["source"],
        "contact_x": c.get("x", ""),
        "contact_linkedin": c.get("linkedin", ""),
        "signal": top["title"],
        "signal_link": l["signals"][0],
        "signal_date": top["created_at"][:10],
        "signal_family": top["family"],
        "supporting_signals": " | ".join(f"{d[:10]} {u}" for u, d in zip(s.index, s["created_at"]) if u != l["signals"][0]),
        "signals_30d_total": int(a["n_signals"]) if a is not None else len(l["signals"]),
        "why_now": " ".join(l["why_now"].split()),
        "alpic_angle": l["alpic_angle"],
        "buyer_to_multithread": l["buyer_to_multithread"],
    })

df = pd.DataFrame(rows)
df["tier_rank"] = df["tier"].map({"A": 0, "B": 1, "C": 2})
df = df.sort_values(["tier_rank", "score"], ascending=[True, False]).drop(columns="tier_rank")
df.to_csv("output/final_leads.csv", index=False)

md = ["| # | Tier (danger) | Name | Role | Company | Signal (date) | Why now |", "|---|---|---|---|---|---|---|"]
for i, r in enumerate(df.itertuples(), 1):
    md.append(f"| {i} | {r.tier} ({r.danger_level}) | {r.name} | {r.role} | {r.company} | [{r.signal}]({r.signal_link}) ({r.signal_date}) | {r.why_now} |")
Path("output/final_leads.md").write_text("\n".join(md) + "\n")
print(df[["tier", "danger_level", "score", "name", "company", "signal_date", "signal_family"]].to_string(index=False))
