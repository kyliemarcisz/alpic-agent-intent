"""One command for the whole workflow.

    python go.py           # uses the cached GitHub collection if it exists (seconds)
    python go.py --fresh   # recollect signals from GitHub first (about 15 min, needs GITHUB_TOKEN)
    python go.py --as-of 2026-11-26   # replay the submitted run

Then open output/approve.csv, type yes or no per lead, and run: python approve.py
"""
import subprocess
import sys
from pathlib import Path

STEPS = [
    ("Collect and score signals from GitHub", ["run.py"]),
    ("Verify the top accounts and draft first messages", ["build_leads.py"]),
    ("Draw the trail map", ["trail_map.py"]),
    ("Write the daily Snow Report", ["snow_report.py"]),
]

fresh = "--fresh" in sys.argv
as_of = sys.argv[sys.argv.index("--as-of") + 1] if "--as-of" in sys.argv else None
DATED = {"run.py", "snow_report.py"}
for i, (label, cmd) in enumerate(STEPS, 1):
    if cmd == ["run.py"] and not fresh and Path("output/signals_qualified.csv").exists():
        print(f"[{i}/4] {label}: using cached signals (pass --fresh to recollect)")
        continue
    print(f"[{i}/4] {label}")
    args = [*cmd, "--as-of", as_of] if as_of and cmd[0] in DATED else cmd
    done = subprocess.run([sys.executable, *args], capture_output=True, text=True)
    if done.returncode:
        print(done.stdout[-2000:], done.stderr[-2000:])
        raise SystemExit(f"Step {i} failed: {' '.join(cmd)}")

print("\nReady for approval: output/approve.csv (10 leads)")
print("Type yes or no in the approve column, save, then run: python approve.py")
