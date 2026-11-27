"""Run the Alpic agent-intent workflow.

    export GITHUB_TOKEN=...      # any classic or fine-grained token, public read is enough
    python run.py                 # writes output/signals.csv, output/leads.csv, output/leads.json
    python run.py --as-of 2026-11-26 --window 30
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import yaml

from agent_intent.pipeline import Pipeline, to_rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--as-of")
    ap.add_argument("--window", type=int)
    ap.add_argument("--top", type=int)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text())
    if args.as_of:
        cfg["as_of"] = args.as_of
    if args.window:
        cfg["window_days"] = args.window
    if args.top:
        cfg["scoring"]["top_n"] = args.top

    raw, qualified, leads = Pipeline(cfg).run()

    out = Path(cfg["output_dir"])
    out.mkdir(exist_ok=True)
    pd.DataFrame(to_rows(raw)).to_csv(out / "signals_raw.csv", index=False)
    pd.DataFrame(to_rows(qualified)).sort_values("score", ascending=False).to_csv(out / "signals_qualified.csv", index=False)
    df = pd.DataFrame(to_rows(leads))
    df.to_csv(out / "leads.csv", index=False)
    (out / "leads.json").write_text(json.dumps(to_rows(leads), indent=2))

    print(f"\n{len(leads)} leads -> {out/'leads.csv'}\n")
    cols = ["tier", "score", "company", "contact_login", "contact_name", "top_signal_date", "top_signal_family", "top_signal_title"]
    with pd.option_context("display.max_colwidth", 60, "display.width", 220):
        print(df[cols].to_string(index=False))


if __name__ == "__main__":
    main()
