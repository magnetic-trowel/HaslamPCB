# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pw_scan.py OUT.jsonl ID...: per board, the human's wide nets (reference routing of the route task).

signal width w_s = the track width carrying the most length on the board. Per net, trunk width w_h = the largest
width w with at least 40 % of the net's track length at >= w. A net is wide when w_h >= max(0.38, 1.5 w_s) mm,
it has >= 8 mm of track and >= 2 pads."""
import os
WORK = os.environ.get("PW_WORK", f"/var/tmp/{os.environ.get('USER', '')}/power-width")
CACHE = os.environ.get("HASLAMRES_TASK_CACHE", f"/var/tmp/{os.environ.get('USER', '')}/haslamres-task-cache")
import glob, json, math, sys
from collections import defaultdict
from pathlib import Path
from haslam.board.kicad_file import load

def scan(i):
    d = sorted(glob.glob(f"{CACHE}/{i}.*/"))
    d = [x for x in d if Path(x, "route/input/board.kicad_pcb").exists()]
    if not d:
        return {"id": i, "err": "no route task"}
    d = d[-1]
    b = load(Path(d, "reference/board.kicad_pcb"))
    by_w = defaultdict(float); net_w = defaultdict(lambda: defaultdict(float))
    for t in b.tracks:
        L = math.dist(t.start, t.end)
        w = round(t.width, 3)
        by_w[w] += L; net_w[t.net][w] += L
    if not by_w:
        return {"id": i, "dir": d, "err": "no tracks"}
    ws = max(by_w, key=by_w.get)
    npads = defaultdict(int)
    for f in b.footprints:
        for p in f.pads:
            if p.net: npads[p.net] += 1
    zone_nets = {z.net for z in b.zones if getattr(z, "net", None)} if b.zones else set()
    wide = {}
    for n, hist in net_w.items():
        if not n: continue
        Ln = sum(hist.values()); acc = 0.0; wh = 0.0
        for w in sorted(hist, reverse=True):
            acc += hist[w]
            if acc >= 0.4 * Ln:
                wh = w; break
        if wh >= max(0.38, 1.5 * ws) and Ln >= 8 and npads[n] >= 2:
            wide[n] = {"w_h": wh, "L": round(Ln, 1), "pads": npads[n], "zone": n in zone_nets}
    return {"id": i, "dir": d, "w_s": ws, "n_fp": len(b.footprints), "layers": len(b.copper) if hasattr(b, "copper") else None,
            "wide": wide}

with open(sys.argv[1], "a") as o:
    for i in sys.argv[2:]:
        try: r = scan(i)
        except Exception as e: r = {"id": i, "err": f"{type(e).__name__}: {e}"}
        o.write(json.dumps(r) + "\n"); o.flush()
