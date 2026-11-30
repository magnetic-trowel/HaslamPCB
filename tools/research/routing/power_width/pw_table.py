# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pw_table.py RUNS CONTROL ARM...: corpus testbed results, paired per board and seed against CONTROL.

Width: share of wide-net track length below 0.95 x class width away from pads. Physics (per wide net, over the human's
wide pad pairs at the human-sized current): hottest track rise dT (C; human by construction ~10), resistance ratio to
the human's copper. Routing: KiCad unconnected items, DRC errors by type, vias, track length. 95 % bootstrap over
boards for paired ratios."""
import os
WORK = os.environ.get("PW_WORK", f"/var/tmp/{os.environ.get('USER', '')}/power-width")
import glob, json, math, os, random, re, sys
from collections import Counter, defaultdict
RUNS, CTRL, ARMS = sys.argv[1], sys.argv[2], sys.argv[3:]
TASKS = f"{WORK}/corpus/tasks"

def load(arm, b, s):
    d = f"{RUNS}/{arm}/{b}/s{s}"
    try:
        m = json.load(open(d + "/measure.json")); drc = json.load(open(d + "/drc.json"))
    except Exception:
        return None
    log = open(d + "/route.log").read()
    if "for a Freerouting slot" in log:
        return None          # starved of a Freerouting slot (host contention): not a valid run
    pcb = open(d + "/board.kicad_pcb").read()
    err = Counter(v["type"] for v in drc.get("violations", []) if v.get("severity") == "error")
    return dict(m=m, unc=len(drc.get("unconnected_items", [])), err=err,
                vias=len(re.findall(r"^\s*\(via\b", pcb, re.M)))

def net_stats(m, ref):
    out = {}
    for n, r in m["nets"].items():
        rr = {(p["a"], p["b"]): p for p in ref["nets"][n]["pairs"]}
        dts, rat, opens = [], [], 0
        for p in r["pairs"]:
            h = rr.get((p["a"], p["b"]))
            if h is None: continue
            if p["R"] is None: opens += 1; continue
            dts.append(p["dT"]); rat.append(max(p["R"], 1e-6) / h["R"] if h["R"] > 0 else 1.0)
        out[n] = dict(L=r["L"], Ls=r["L_short"], dT=max(dts) if dts else None,
                      dT_h=max((p["dT"] for p in ref["nets"][n]["pairs"]), default=None),
                      rr=math.exp(sum(map(math.log, rat)) / len(rat)) if rat else None, opens=opens)
    return out

def boot(pairs, f, n=2000):
    """pairs: [(ctrl, arm)] per board; f(list) -> ratio arm/ctrl of sums."""
    random.seed(1); bs = []
    for _ in range(n):
        smp = [random.choice(pairs) for _ in pairs]; bs.append(f(smp))
    bs.sort(); return bs[int(0.025 * n)], bs[int(0.975 * n)]

boards = sorted(os.listdir(TASKS))
refs = {b: json.load(open(f"{TASKS}/{b}/ref.json")) for b in boards if os.path.exists(f"{TASKS}/{b}/ref.json")}
for arm in [CTRL] + ARMS:
    agg = defaultdict(float); per_board = []; dT_all = []; unc_b = []; err = Counter(); n_run = 0
    for b in refs:
        for s in (0, 1):
            c, a = load(CTRL, b, s), load(arm, b, s)
            if c is None or a is None: continue
            n_run += 1
            ns, nc = net_stats(a["m"], refs[b]), net_stats(c["m"], refs[b])
            L = sum(v["L"] for v in ns.values()); Ls = sum(v["Ls"] for v in ns.values())
            Lc = sum(v["L"] for v in nc.values()); Lsc = sum(v["Ls"] for v in nc.values())
            hot = sum(1 for v in ns.values() if v["dT"] is not None and v["dT"] > 20)
            hotc = sum(1 for v in nc.values() if v["dT"] is not None and v["dT"] > 20)
            nn = sum(1 for v in ns.values() if v["dT"] is not None)
            per_board.append(dict(b=b, s=s, Ls=Ls, L=L, Lsc=Lsc, Lc=Lc, hot=hot, hotc=hotc, nn=nn,
                                  unc=a["unc"], uncc=c["unc"], e=sum(a["err"].values()), ec=sum(c["err"].values()),
                                  v=a["vias"], vc=c["vias"], op=sum(v["opens"] for v in ns.values()),
                                  opc=sum(v["opens"] for v in nc.values())))
            dT_all += [v["dT"] for v in ns.values() if v["dT"] is not None]
            err += a["err"]
    if not per_board:
        print(arm, "no paired runs"); continue
    S = lambda k, rows: sum(r[k] for r in rows)   # noqa: E731
    sh = S("Ls", per_board) / max(S("L", per_board), 1e-9)
    dT_all.sort(); q = lambda x: dT_all[int(x * (len(dT_all) - 1))] if dT_all else float("nan")   # noqa: E731
    ru = lambda rows: (S("unc", rows) + 0.5) / (S("uncc", rows) + 0.5)   # noqa: E731
    lo, hi = boot(per_board, ru)
    print(f"{arm:10} runs {n_run:3d} | short {100*sh:5.1f} % of wide length | nets dT>20C {S('hot',per_board):3d}/{S('nn',per_board)} "
          f"(ctrl {S('hotc',per_board)}) | dT p50 {q(.5):5.1f} p90 {q(.9):6.1f} p99 {q(.99):6.1f} | pair opens {S('op',per_board)} "
          f"(ctrl {S('opc',per_board)}) | unconnected {S('unc',per_board)} vs {S('uncc',per_board)} x{ru(per_board):.3f} "
          f"[{lo:.3f},{hi:.3f}] | DRC err {S('e',per_board)} vs {S('ec',per_board)} | vias {S('v',per_board)} vs {S('vc',per_board)}")
    if arm != CTRL:
        print("   DRC by type:", dict(err.most_common(8)))
