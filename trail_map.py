"""Trail map: one pixel-art mountain, one flag per lead (rank 1 on the summit), colored by danger level.

    python trail_map.py      ->  output/trail_map.html (+ output/trail_map.png if Chrome is available)

Reads output/final_leads.csv (build_leads.py). Everything is drawn here: no external assets.
"""
from __future__ import annotations

import html
import re
import math
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from agent_intent.forecast import COLOR, LEVELS


OUT = Path("output")
W, H = 1600, 1000          # canvas
MW = 760                   # map panel width
CELL = 10                  # pixel-art cell
INK, PAPER = "#071717", "#FFFFFF"
SNOW, SNOW_SHADE, SNOW_DEEP = "#F3FBF8", "#CFF2EE", "#A9E6E1"
LEVEL_OF = {n: l for l, n, _, _ in LEVELS}



# ------------------------------------------------------------------ terrain
PEAKS = [(MW / 2, 720, 200)]  # one summit: height on the slope = heat


def ridge(x: float) -> float:
    h = max(p_h * math.exp(-((x - p_x) / p_w) ** 2 / 2) for p_x, p_h, p_w in PEAKS)
    return H - 60 - max(h, 120)


def snap(v: float) -> int:
    return int(v // CELL) * CELL


def terrain_svg() -> str:
    parts = []
    for x in range(0, MW, CELL):
        top = snap(ridge(x + CELL / 2))
        shade = SNOW_SHADE if x + CELL / 2 > MW / 2 else SNOW      # east face in shade
        parts.append(f'<rect x="{x}" y="{top}" width="{CELL}" height="{H - top}" fill="{shade}"/>')
        parts.append(f'<rect x="{x}" y="{top}" width="{CELL}" height="{CELL}" fill="{SNOW_DEEP if shade == SNOW_SHADE else SNOW}"/>')
    return "\n".join(parts)


def sky_svg() -> str:
    g = [f'<rect width="{MW}" height="{H}" fill="{INK}"/>']
    for x in range(0, MW, 40):
        g.append(f'<line x1="{x}" y1="0" x2="{x}" y2="{H}" stroke="#89F0EB" stroke-opacity=".06"/>')
    for y in range(0, H, 40):
        g.append(f'<line x1="0" y1="{y}" x2="{MW}" y2="{y}" stroke="#89F0EB" stroke-opacity=".06"/>')
    return "\n".join(g)


# ------------------------------------------------------------------ flags
def flags_svg(leads: pd.DataFrame) -> str:
    """Rank 1 on the summit; each next lead one step lower, alternating sides. Higher = hotter."""
    g = []
    for i, r in enumerate(leads.itertuples()):
        step = (i + 1) // 2
        x = MW / 2 + (1 if i % 2 else -1) * step * 64 if i else MW / 2
        y = snap(ridge(x))
        color = COLOR[LEVEL_OF[r.danger_level]]
        fg = INK if color in ("#F39324", "#F6D32D", "#57B947") else PAPER
        g.append(f'<rect x="{x - 1.5}" y="{y - 58}" width="3" height="58" fill="#89F0EB"/>')
        g.append(f'<rect x="{x - 17}" y="{y - 92}" width="34" height="34" fill="{color}" stroke="#F6FAF9" stroke-width="2"/>')
        g.append(f'<text x="{x}" y="{y - 69}" text-anchor="middle" font-family="Inter" font-weight="700" '
                 f'font-size="17" fill="{fg}">{i + 1}</text>')
    return "\n".join(g)


# ------------------------------------------------------------------ panel
def panel_html(leads: pd.DataFrame, day: str) -> str:
    e = html.escape
    rows = []
    for i, r in enumerate(leads.itertuples(), 1):
        lv = LEVEL_OF[r.danger_level]
        fg = INK if lv <= 3 else PAPER
        role = re.split(r",| \(| on | at ", r.role)[0].strip()
        d = pd.Timestamp(r.signal_date)
        rows.append(f'''<div class="row"><div class="num" style="background:{COLOR[lv]};color:{fg}">{i}</div>
<div class="who"><div class="co">{e(r.company.split(" (")[0])}</div><div class="ct">{e(r.name)} · {e(role)}</div>
<div class="why">{e(r.headline)}</div></div>
<div class="dt">{d:%b} {d.day}</div></div>''')
    used = sorted({LEVEL_OF[x] for x in leads["danger_level"]})
    legend = "".join(f'<div class="lg"><span style="background:{c}"></span>{n}</div>' for l, n, c, _ in LEVELS if l in used)
    return f'''<div class="panel">
<div class="tag">[ TRAIL MAP ]</div>
<h1>This month\u2019s 10 hottest accounts</h1>
<div class="meta">{e(day)} · public GitHub signals, last 30 days · higher on the mountain = hotter</div>
<div class="list">{"".join(rows)}</div>
<div class="legend">{legend}</div>
</div>'''


def main():
    leads = pd.read_csv(OUT / "final_leads.csv").reset_index(drop=True)
    day = pd.Timestamp(leads["signal_date"].max()).strftime("%b %d, %Y")
    svg = f'''<svg class="map" viewBox="0 0 {MW} {H}" width="{MW}" height="{H}" xmlns="http://www.w3.org/2000/svg"
 shape-rendering="crispEdges">{sky_svg()}{terrain_svg()}{flags_svg(leads)}</svg>'''
    page = f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Alpic trail map</title><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{W}px;height:{H}px;display:flex;font-family:Inter,system-ui,sans-serif;color:{INK};background:{PAPER}}}
.map{{display:block;flex:none}}
.panel{{flex:1;padding:56px 52px 40px;display:flex;flex-direction:column}}
.tag{{font:600 13px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.1em;color:#C7084F}}
h1{{font:800 38px/1.08 Inter;letter-spacing:-.02em;margin-top:16px}}
.meta{{font:400 14px/1.4 Inter;color:#5E6B68;margin-top:12px}}
.list{{margin-top:22px;flex:1}}
.row{{display:flex;align-items:center;gap:16px;padding:8px 0;border-bottom:1px solid #E6ECE9}}
.row:last-child{{border-bottom:0}}
.num{{width:32px;height:32px;flex:none;display:grid;place-items:center;font:700 14px Inter;border:2px solid {INK}}}
.who{{flex:1;min-width:0}} .co{{font:700 16px/1.2 Inter}} .ct{{font:400 13px/1.35 Inter;color:#5E6B68}} .why{{font:500 13.5px/1.35 Inter;color:{INK};margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
.dt{{font:600 13px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;color:#5E6B68;width:60px;text-align:right}}
.run{{font:500 11px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;color:#5E6B68;margin-left:8px;letter-spacing:.02em}}
.st{{display:flex;gap:3px}} .st i,.sk i{{width:9px;height:9px;border:1.5px solid {INK};display:inline-block}} .st i.on,.sk i.on{{background:{INK}}}
.sk{{gap:3px}} .sk i:last-of-type{{margin-right:5px}}
.lv{{width:96px;text-align:right;font:600 12px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.04em;text-transform:uppercase}}
.legend{{display:flex;gap:16px;flex-wrap:wrap;padding-top:18px;border-top:1px solid #E6ECE9;font:500 12px Inter;color:#5E6B68}}
.lg{{display:flex;align-items:center;gap:6px}} .lg span{{width:12px;height:12px;display:inline-block}}
.foot{{margin-top:14px;font:400 12px Inter;color:#5E6B68}} .foot b{{color:{INK}}}
</style></head><body>{svg}{panel_html(leads, day)}</body></html>'''
    (OUT / "trail_map.html").write_text(page)
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    if chrome:
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                        f"--window-size={W},{H}", "--force-device-scale-factor=2",
                        f"--screenshot={(OUT / 'trail_map.png').resolve()}", str((OUT / "trail_map.html").resolve())],
                       capture_output=True, timeout=60)
    print("wrote output/trail_map.html" + (" and output/trail_map.png" if chrome else ""))


if __name__ == "__main__":
    main()
