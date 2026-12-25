# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam's own numbers for the coupon, read from the finished KiCad boards. PYTHONPATH selects the haslam under test.

    python predict_haslam.py em BOARD.kicad_pcb OUT.json [--pitch 0.25 0.125] [--f 30e6]
    python predict_haslam.py th BOARD.kicad_pcb OUT.json [--pitch 0.25]

em: haslam.em.kicad.BoardMesh and haslam.em.solve with the skin correction the hot-loop quote uses, port 1 driven, port 2
read (Z21). Three grid alignments per pitch, because the answer may depend on where the cells fall; the net ties are
joined cell by cell along their seams. th: haslam.em.thermal on one cell of the board, heat from the copper's own I^2 R.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np

import structures as S


def join_seams(m, s):
    """The net ties: every pair of neighbouring cells across a tie's seam is joined. (Shorting the two pads would make them
    equipotential and drop the inductance of their own length, 1.6 mm on an 0402 strap.)"""
    k = 0
    for q in s["parts"]:
        if q["kind"] not in ("tie", "short0402"):
            continue
        a, b = (m.net_id(n) for n in q["nets"])
        x, y = S.xy(s, (q["x"], q["y"]))
        reach = q.get("h", 0.5) / 2 + 2 * m.pitch
        X, Y = m.centres()
        for dj, di in ((0, 1), (1, 0)):
            A, B = m.lab[0][:m.ny - dj, :m.nx - di], m.lab[0][dj:, di:]
            near = np.hypot(X - x, Y - y)[:m.ny - dj, :m.nx - di] < reach
            for j, i in np.argwhere(near & (((A == a) & (B == b)) | ((A == b) & (B == a)))):
                for t, c in (("a", (j, i)), ("b", (j + dj, i + di))):
                    m.terminals[f"seam{k}{t}"] = [(0, int(c[0]), int(c[1]))]
                m.part(f"seam{k}a", f"seam{k}b")
                k += 1
    if not k:
        raise ValueError(f"{s['name']}: no seam cells")


def em(path, a):
    from haslam.board.kicad_file import load
    from haslam.em import solve as ES
    from haslam.em.kicad import BoardMesh
    from haslam.excite.hotloop import _skin_R
    from haslam.route.critical_recheck import fills_of
    b, fills, out = load(path), fills_of(path), {}
    for s in S.structures("em"):
        n = s["name"]
        if n.startswith("RS") or n in ("OPEN", "DOPEN") or (a.only and n not in a.only):
            continue
        # a real 0402 is meshed as a 0.5 mm copper strap would be: LOAD and DPART have no such copper, so they are left out
        if n in ("LOAD", "DPART"):
            continue
        pts = [S.xy(s, p) for t in s["tracks"] for p in t[2:4]] + [S.xy(s, v[1:]) for v in s["vias"]]
        x0, y0, x1, y1 = (min(p[0] for p in pts) - 3, min(p[1] for p in pts) - 2.2, max(p[0] for p in pts) + 3, max(p[1] for p in pts) + 2.2)
        for pitch in a.pitch:
            vals = []
            for ox, oy in ((0, 0), (0.5, 0.5), (0.25, 0)):
                # cell faces at multiples of the pitch from the tee, then shifted by a fraction of a cell
                tx, ty = s["at"][0] + ox * pitch, s["at"][1] + oy * pitch
                w = (tx - np.ceil((tx - x0) / pitch) * pitch, ty - np.ceil((ty - y0) / pitch) * pitch,
                     tx + np.ceil((x1 - tx) / pitch) * pitch, ty + np.ceil((y1 - ty) / pitch) * pitch)
                w = (max(w[0], w[0] % pitch - pitch), max(w[1], w[1] % pitch - pitch), w[2], w[3])
                t0 = time.time()
                bm = BoardMesh(path, tuple(map(float, w)), pitch, nsub=2, b=b, fills=fills)
                join_seams(bm.m, s)
                p = [bm.pad(f"J_{n}_{k}.{m}") for k in (1, 2) for m in (1, 2)]
                net = ES.Network(bm.m)
                op = ES.Operator(net)
                net.R = _skin_R(net, a.f, 2)
                v, i = ES.potentials(bm.m, {p[0]: 1.0, p[1]: -1.0}, a.f, read=p, net=net, op=op, tol=1e-6)
                z = v[p[2]] - v[p[3]]
                vals.append(dict(L_nH=z.imag / (2 * np.pi * a.f) * 1e9, R_mohm=z.real * 1e3, converged=bool(i["converged"]),
                                 unbalanced=int(i["unbalanced"]), s=round(time.time() - t0, 1)))
            out.setdefault(n, {})[str(pitch)] = vals
            print(n, pitch, " ".join(f"{q['L_nH']:.3f}" for q in vals), "nH", vals[0], flush=True)
    return out


def th(path, a):
    from haslam import materials as MAT
    from haslam.board.kicad_file import load
    from haslam.em.kicad import BoardMesh
    from haslam.em.thermal import Thermal
    from haslam.route.critical_recheck import fills_of
    b, fills, out = load(path), fills_of(path), {}
    gaps = [r[1] for r in S.STACK if not r[0].endswith(".Cu")]
    for s in S.structures("th"):
        n, cx, cy = s["name"], *s["at"]
        for pitch in a.pitch:
            win = (cx - S.CELL_W / 2, cy - S.CELL_H / 2, cx + S.CELL_W / 2, cy + S.CELL_H / 2)
            bm = BoardMesh(path, win, pitch, nsub=1, b=b, fills=fills)
            m = bm.m
            X, Y = m.centres()
            res = {}
            if s["heat"]["kind"] == "trace":                  # uniform I^2 R along the trace, 1 A at 20 C
                w = s["heat"]["w"]
                hot = (abs(Y - cy) < w / 2) & (abs(X - cx) < 19.5)
                q_mm = MAT.RHO_CU_OHM_MM / (w * 0.035)         # W/mm at 1 A
                read, total = hot & (abs(X - cx) < s["heat"]["gauge"] / 2), q_mm * 39.0
            else:
                h = S.MEANDER["side"] / 2
                hot = read = (abs(X - cx) < h) & (abs(Y - cy) < h)
                total = 1.0
            Q = np.zeros(m.lab.shape)
            Q[0][hot] = total / hot.sum()
            for hh in a.h:
                T = Thermal(m, gaps, h=hh).solve(Q)
                res[str(hh)] = float(np.asarray(T)[0][read].mean())
            out.setdefault(n, {})[str(pitch)] = res
            print(n, pitch, res, "K per A^2" if s["heat"]["kind"] == "trace" else "K/W", flush=True)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("kind", choices=("em", "th"))
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--pitch", type=float, nargs="+", default=[0.25])
    ap.add_argument("--f", type=float, default=30e6)
    ap.add_argument("--h", type=float, nargs="+", default=[8.0, 10.0, 14.0])
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--rev", help="commit of the haslam under test, when it is not a git checkout")
    a = ap.parse_args(argv)
    import haslam
    src = Path(haslam.__file__).resolve().parent
    sha = subprocess.run(["git", "-C", str(src), "rev-parse", "--short=9", "HEAD"], capture_output=True, text=True).stdout.strip()
    out = dict(haslam=a.rev or sha, kind=a.kind, f=a.f, values=dict(em=em, th=th)[a.kind](a.board, a))
    Path(a.out).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
