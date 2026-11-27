"""Step 3: turn the approval sheet into an Apollo import.

    1. Open output/approve.csv in Excel or Google Sheets.
    2. Type yes (or no) in the approve column for each lead. Save it as CSV.
       Optional: if Beacon could audit their server on Day 0, paste the top finding in
       beacon_finding and the first message will lead with it.
    3. python approve.py

Writes output/apollo_import.csv (Apollo > Contacts > Import CSV, then add to a sequence)
and logs every decision to output/history/decisions.csv so next month's scoring can learn.
Nothing is sent from here: a person sends the first message.
"""
from datetime import date
from pathlib import Path

import pandas as pd

YES = {"yes", "y", "x", "1", "true", "ok", "approve", "approved"}
NO = {"no", "n", "0", "false", "skip", "reject"}

sheet = pd.read_csv("output/approve.csv", encoding="utf-8-sig", dtype=str).fillna("")
if "beacon_finding" not in sheet:
    sheet["beacon_finding"] = ""
decision = sheet["approve"].str.strip().str.lower()
approved = sheet[decision.isin(YES)]
skipped = sheet[decision.isin(NO)]
pending = sheet[~decision.isin(YES | NO)]

if approved.empty:
    raise SystemExit("No leads approved yet. Type yes in the approve column of output/approve.csv, save, rerun.")

def message(r) -> str:
    """Beacon finding filled in on Day 0? Lead with it. Otherwise send the drafted, issue-led message."""
    finding = r["beacon_finding"].strip().rstrip(".")
    if not finding:
        return r["first_message"]
    first = r["contact"].split()[0]
    return (f"Hi {first}, I ran {r['company']}'s MCP server through Beacon, Alpic's ChatGPT and Claude "
            f"readiness audit. Top finding: {finding}. Want the full report? It's yours either way.")


approved = approved.assign(first_message=approved.apply(message, axis=1))
names = approved["contact"].str.split(" ", n=1, expand=True).reindex(columns=[0, 1]).fillna("")
pd.DataFrame({
    "First Name": names[0],
    "Last Name": names[1],
    "Title": approved["role"],
    "Company": approved["company"],
    "Person Linkedin Url": approved["linkedin"],
    "Signal": approved["signal_link"],
    "Why Now": approved["why_now"],
    "First Message": approved["first_message"],
}).to_csv("output/apollo_import.csv", index=False)

log = Path("output/history/decisions.csv")
log.parent.mkdir(exist_ok=True)
rows = sheet.assign(decision=decision.map(lambda d: "approved" if d in YES else "skipped" if d in NO else "pending"),
                    decided_on=date.today().isoformat())[["decided_on", "company", "contact", "decision", "signal_link"]]
rows.to_csv(log, mode="a", header=not log.exists(), index=False)

print(f"{len(approved)} approved, {len(skipped)} skipped, {len(pending)} still pending")
print("-> output/apollo_import.csv: import into Apollo and add to the matching sequence")
for r in approved.itertuples():
    print(f"   {r.rank:>2}. {r.company}: {r.contact}")
