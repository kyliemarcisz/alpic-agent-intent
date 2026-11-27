"""Trail map: one pixel-art mountain, one run per verified lead, colored by danger level.

    python trail_map.py      ->  output/trail_map.html (+ output/trail_map.png if Chrome is available)

Reads output/final_leads.csv (build_leads.py). Everything is drawn here: no external assets.
"""
from __future__ import annotations

import html
import re
import math
import random
import shutil
import subprocess
from pathlib import Path

import pandas as pd

from agent_intent.forecast import COLOR, LEVELS

STATIONS = ["Loaded slope", "Fresh tracks", "Lift line"]

OUT = Path("output")
W, H = 1600, 1000          # canvas
MW = 980                   # map panel width
CELL = 10                  # pixel-art cell
INK, PAPER = "#071717", "#FFFFFF"
SNOW, SNOW_SHADE, SNOW_DEEP = "#F3FBF8", "#CFF2EE", "#A9E6E1"
PINE, PINE_DARK = "#1D5550", "#123B38"
LEVEL_OF = {n: l for l, n, _, _ in LEVELS}

random.seed(7)


# ------------------------------------------------------------------ terrain
PEAKS = [(150, 560, 120), (395, 820, 150), (640, 700, 135), (860, 540, 120)]  # (x, height, width)


def ridge(x: float) -> float:
    h = max(p_h * math.exp(-((x - p_x) / p_w) ** 2 / 2) for p_x, p_h, p_w in PEAKS)
    h += 10 * math.sin(x / 41)                               # gentle rock texture
    return H - 70 - max(h, 140)


def snap(v: float) -> int:
    return int(v // CELL) * CELL


def terrain_svg() -> str:
    parts = []
    cols = range(0, MW, CELL)
    tops = {x: snap(ridge(x + CELL / 2)) for x in cols}
    for x in cols:
        top = tops[x]
        px = max(PEAKS, key=lambda p: p[1] * math.exp(-((x - p[0]) / p[2]) ** 2 / 2))[0]
        shade = SNOW_SHADE if x + CELL / 2 > px else SNOW     # east face of each peak in shade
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




def pine(x: int, y: int, rows: int) -> str:
    out = []
    for row in range(rows):
        w = row * 2 + 1
        out.append(f'<rect x="{x - row * CELL}" y="{y + row * CELL}" width="{w * CELL}" height="{CELL}" '
                   f'fill="{PINE if row < rows - 1 else PINE_DARK}"/>')
    out.append(f'<rect x="{x}" y="{y + rows * CELL}" width="{CELL}" height="{2 * CELL}" fill="{PINE_DARK}"/>')
    return "".join(out)


# ------------------------------------------------------------------ runs
def runs_svg(leads: pd.DataFrame) -> tuple[str, list]:
    n = len(leads)
    # most dangerous runs start highest: spread start points across the ridge near the peaks
    starts = sorted(range(60, MW - 60, (MW - 120) // n)[:n], key=lambda x: ridge(x))
    order = leads.assign(lv=leads["danger_level"].map(LEVEL_OF)).sort_values(
        ["lv", "score"], ascending=[False, False]).index.tolist()
    g, markers, all_cells = [], [], []
    ends = list(range(70, MW - 70, (MW - 140) // n))[:n]
    pairs = sorted(zip(sorted(starts), ends))                  # keep runs from crossing too much
    assign = dict(zip(sorted(starts, key=lambda x: ridge(x)), order))
    for (x0, x1) in pairs:
        idx = assign[x0]
        row = leads.loc[idx]
        color = COLOR[LEVEL_OF[row["danger_level"]]]
        y0 = snap(ridge(x0)) + 2 * CELL
        y1 = H - 60
        amp = random.choice([16, 22, 28])
        phase = random.uniform(0, math.pi)
        cells = []
        for i in range(260):
            t = i / 259
            x = x0 + (x1 - x0) * t + amp * math.sin(t * math.pi * 2 + phase) * math.sin(t * math.pi)
            y = y0 + (y1 - y0) * t
            y = max(y, ridge(x) + 2 * CELL)
            c = (snap(x), snap(y))
            if c not in cells:
                cells.append(c)
        all_cells.append(cells)
        for k, (cx, cy) in enumerate(cells):
            if k % 3 == 2:  # dashed, like a groomed run on a piste map
                continue
            g.append(f'<rect x="{cx}" y="{cy}" width="{CELL}" height="{CELL}" fill="{color}"/>')
        markers.append((idx, cells[0][0] + CELL / 2, cells[0][1] - 4, color))
    bottoms = sorted(c[-1][0] for c in all_cells)
    trees = []
    for xa, xb in zip(bottoms, bottoms[1:]):
        if xb - xa >= 60:
            trees.append(pine(snap((xa + xb) / 2), H - 100, 3))
    for xa in (bottoms[0] - 50, bottoms[-1] + 50):
        if 20 < xa < MW - 30:
            trees.append(pine(snap(xa), H - 100, 3))
    g = trees + g
    for idx, mx, my, color in markers:
        num = leads.index.get_loc(idx) + 1
        fg = INK if color in ("#F39324", "#F6D32D", "#57B947") else PAPER
        g.append(f'<rect x="{mx - 15}" y="{my - 30}" width="30" height="30" fill="{color}" stroke="{INK}" stroke-width="2"/>')
        g.append(f'<text x="{mx}" y="{my - 9}" text-anchor="middle" font-family="Inter" font-weight="700" '
                 f'font-size="15" fill="{fg}">{num}</text>')
    return "\n".join(g), markers


# ------------------------------------------------------------------ panel
def panel_html(leads: pd.DataFrame, day: str) -> str:
    e = html.escape
    rows = []
    for i, r in enumerate(leads.itertuples(), 1):
        lv = LEVEL_OF[r.danger_level]
        fg = INK if lv <= 3 else PAPER
        role = re.split(r",| \(| on | at ", r.role)[0].strip()
        fired = set(str(r.stations).split(" + "))
        dots = "".join(f'<i class="{"on" if s in fired else ""}" title="{s}"></i>' for s in STATIONS)
        name = r.name.split(" (")[0]
        rows.append(f'''<div class="row"><div class="num" style="background:{COLOR[lv]};color:{fg}">{i}</div>
<div class="who"><div class="co">{e(r.company.split(" (")[0])}<span class="run">{e(r.run)}</span></div><div class="ct">{e(name)} · {e(role)}</div></div>
<div class="st">{dots}</div>
<div class="lv" style="color:{COLOR[lv] if lv != 2 else '#B79A00'}">{e(r.danger_level)}</div></div>''')
    legend = "".join(f'<div class="lg"><span style="background:{c}"></span>{n}</div>' for _, n, c, _ in LEVELS)
    legend += '<div class="lg sk"><i class="on"></i><i class="on"></i><i></i>Stations: Loaded slope · Fresh tracks · Lift line</div>'
    return f'''<div class="panel">
<div class="tag">[ TRAIL MAP ]</div>
<h1>Where MCP pressure<br>is building</h1>
<div class="meta">{e(day)} · {len(leads)} verified accounts · GitHub, last 30 days</div>
<div class="list">{"".join(rows)}</div>
<div class="legend">{legend}</div>
<div class="foot"><b>alpic.ai</b> · Agent Avalanche Forecast</div>
</div>'''


def main():
    leads = pd.read_csv(OUT / "final_leads.csv").reset_index(drop=True)
    day = pd.Timestamp(leads["signal_date"].max()).strftime("%b %d, %Y")
    runs, _ = runs_svg(leads)
    svg = f'''<svg class="map" viewBox="0 0 {MW} {H}" width="{MW}" height="{H}" xmlns="http://www.w3.org/2000/svg"
 shape-rendering="crispEdges">{sky_svg()}{terrain_svg()}{runs}</svg>'''
    page = f'''<!DOCTYPE html><html><head><meta charset="utf-8"><title>Alpic trail map</title><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{W}px;height:{H}px;display:flex;font-family:Inter,system-ui,sans-serif;color:{INK};background:{PAPER}}}
.map{{display:block;flex:none}}
.panel{{flex:1;padding:56px 52px 40px;display:flex;flex-direction:column}}
.tag{{font:600 13px/1 'JetBrains Mono','DejaVu Sans Mono',monospace;letter-spacing:.1em;color:#C7084F}}
h1{{font:800 40px/1.08 Inter;letter-spacing:-.02em;margin-top:16px}}
.meta{{font:400 14px/1.4 Inter;color:#5E6B68;margin-top:12px}}
.list{{margin-top:26px;flex:1}}
.row{{display:flex;align-items:center;gap:14px;padding:9px 0;border-bottom:1px solid #E6ECE9}}
.row:last-child{{border-bottom:0}}
.num{{width:28px;height:28px;flex:none;display:grid;place-items:center;font:700 14px Inter;border:2px solid {INK}}}
.who{{flex:1;min-width:0}} .co{{font:650 15px/1.2 Inter}} .ct{{font:400 12.5px/1.35 Inter;color:#5E6B68;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}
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
