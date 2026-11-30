# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pw_measure.py TASK BOARD.kicad_pcb OUT.json [--ref]: width and physics proxies of a routed board's wide nets.

TASK holds nets.json (pw_make.py). Zones must be filled in BOARD (refill.py first). Per wide net n (i_max = the
IPC-2221 current of the human's trunk width at 10 C):
- L, L_short: track length, and length narrower than 0.95 x class width away from pads (a segment with both ends
  within 1 mm of a same-net pad is a neck and not counted).
- pairs: pad pairs the human joined with wide copper (--ref picks them: effective width d / R >= max(1.2 w_s,
  0.5 w_h), up to 10 pads per net, R from a resistive solve of the copper with 1 A in at one pad and out at the
  other, haslam.route.power_copper.branch_currents; tracks w / L, pads, vias and fills joined). For each pair:
  R (squares, = L/w summed as sum i^2 L / w), and dT_max, the IPC-2221 rise of the hottest non-neck track when
  i_max flows between the two pads (outer k 0.048, inner 0.024, 35 um).
Opens give R = inf. --ref writes TASK/pairs.json; later runs read it."""
import json, math, sys
from pathlib import Path
from collections import defaultdict

def rise(i, w_mm, outer=True, cu_um=35.0):
    if i <= 0: return 0.0
    area = (w_mm / 0.0254) * (cu_um / 25.4)
    return (i / ((0.048 if outer else 0.024) * area ** 0.725)) ** (1 / 0.44)

def key(a, b):
    return (round(a[0], 4), round(a[1], 4), round(b[0], 4), round(b[1], 4))

def main():
    task, board, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    ref = "--ref" in sys.argv
    from shapely.geometry import Point
    from haslam.route import power_copper as P
    spec = json.loads((task / "nets.json").read_text())
    w_s = spec["w_s"]
    pc = P.PowerCopper(board, {}, log=lambda *a, **k: None)
    pads = defaultdict(list)
    for fps in pc.sp.pads_by_fp.values():
        for p in fps:
            if p.kind == "pad" and isinstance(p.owner, tuple):
                pads[p.net].append((f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers))
    outer = {pc.sp.cu[0], pc.sp.cu[-1]} if pc.sp.cu else set()
    tracks = pc.board.tracks
    pairs_file = task / "pairs.json"
    pairs = {} if ref else json.loads(pairs_file.read_text())
    res = {"nets": {}}

    def solve(net, a, b):
        st = {}
        P.branch_currents(net, tracks, pc.board.vias, pads[net], pc.fills.get(net) or {}, {a: 1.0, b: -1.0}, stats=st)
        return st.get("track_i", [])

    for net, v in spec["nets"].items():
        mine = [t for t in tracks if t.net == net]
        by_key = {key(t.start, t.end): t for t in mine}
        by_key.update({key(t.end, t.start): t for t in mine})
        geoms = [g for _k, g, _l in pads[net]]
        def neck(t):
            return all(min((g.distance(Point(xy)) for g in geoms), default=9e9) <= 1.0 for xy in (t.start, t.end))
        L = sum(math.dist(t.start, t.end) for t in mine)
        Ls = sum(math.dist(t.start, t.end) for t in mine if t.width < 0.95 * v["w_h"] and not neck(t))
        r = {"L": round(L, 2), "L_short": round(Ls, 2), "pairs": []}
        toks = []
        seen = set()
        for tk, g, _l in sorted(pads[net], key=lambda x: -x[1].area):
            if tk not in seen: seen.add(tk); toks.append((tk, g))
        toks = toks[:10]
        if ref:
            cand = [(a, b) for i, (a, ga) in enumerate(toks) for (b, gb) in toks[i + 1:]]
        else:
            cand = [tuple(x) for x in pairs.get(net, [])]
        gpos = {tk: g.centroid for tk, g in toks}
        keep = []
        for a, b in cand:
            ti = solve(net, a, b) if mine else []
            R = 0.0; dT = 0.0; flow = 0.0
            for ln, i in ti:
                c = list(ln.coords); t = by_key.get(key(c[0], c[-1]))
                if t is None or i <= 0: continue
                Lt = math.dist(t.start, t.end); R += i * i * Lt / max(t.width, 1e-6); flow = max(flow, i)
                if not neck(t):
                    dT = max(dT, rise(i * v["i_max"], t.width, t.layer in outer))
            if flow < 0.5:           # 1 A did not get from a to b through tracks: open (or only through fills)
                R = math.inf if not (pc.fills.get(net)) else R
            if ref:
                d = gpos[a].distance(gpos[b]) if a in gpos and b in gpos else 0
                if R > 0 and math.isfinite(R) and d > 2.0 and d / R >= max(1.2 * w_s, 0.5 * v["w_h"]):
                    keep.append([a, b])
                    r["pairs"].append({"a": a, "b": b, "R": round(R, 4), "dT": round(dT, 2), "d": round(d, 2)})
            else:
                r["pairs"].append({"a": a, "b": b, "R": (round(R, 4) if math.isfinite(R) else None), "dT": round(dT, 2)})
        if ref: pairs[net] = keep
        res["nets"][net] = r
    if ref: pairs_file.write_text(json.dumps(pairs, indent=1))
    Path(out).write_text(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
