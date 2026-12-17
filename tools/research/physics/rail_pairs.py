#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-rail physics comparison (rails closed in both arms only): copper loss per net, drop per (rail, load), hottest
track per net. One observation per rail and pair, so an open rail on either side neither flatters nor penalises.
A pair is left out when either arm's DC solve was not computed (the evaluation's `not_computed` names "dc"): its
rails read as closed with no current, and any ratio against them is meaningless; the output names those pairs.
Layout: EXPERIMENT_DIR/phys-lean/<board>/<run>.eval.json.gz and <run>.json (sve.py physics-one). PAIRS_JSON:
{"diff": [[board, attempt, base run, arm run], ...]} (copper differs; identical pairs carry no physics change).
usage: rail_pairs.py EXPERIMENT_DIR PAIRS_JSON [BOARD_PREFIX,...] (one group of boards)"""
import collections, gzip, json, math, statistics as S, sys
from math import comb
from pathlib import Path
E = Path(sys.argv[1]).resolve()
def jload(p):
    try: return json.load(gzip.open(p, "rt") if str(p).endswith(".gz") else open(p))
    except (OSError, ValueError): return None
def dc_missing(b, run):
    s = jload(E / "phys-lean" / b / f"{run}.json") or {}
    return "dc" in (s.get("not_computed") or [])
def phys(b, run):
    ev = jload(E / "phys-lean" / b / f"{run}.eval.json.gz")
    if not ev or dc_missing(b, run): return None
    loss, drop, heat = collections.Counter(), {}, {}
    for o in ev.get("observations") or []:
        if not o.get("values"): continue
        med = S.median(o["values"]); sc = o.get("scope") or {}
        if o.get("id") == "drop.rail": drop[(sc.get("rail"), sc.get("load"))] = med
        elif o.get("id") == "heat.track":
            for n in sc.get("nets") or []:
                if med > heat.get(n, (-1,))[0]: heat[n] = (med, sc.get("width_mm"), sc.get("layer"))
        elif o.get("id") == "loss.copper":
            bn = {k: float(v) for k, v in (sc.get("by_net") or {}).items() if v}; tot = sum(bn.values())
            for k, v in bn.items(): loss[k] += v * (med / tot if tot > 0 else 0.0)
    return dict(loss=loss, drop=drop, heat=heat, open=set((ev.get("dc_open_rails") or {}).keys()))
P = jload(E / sys.argv[2])
GRP = sys.argv[3].split(",") if len(sys.argv) > 3 else None
if GRP: P["diff"] = [d for d in P["diff"] if any(d[0].startswith(g) for g in GRP)]
nodc = [(b, a) for b, a, rb, rc in P["diff"] if dc_missing(b, rb) or dc_missing(b, rc)]
np = sum(1 for b, a, rb, rc in P["diff"] if phys(b, rb) and phys(b, rc)); print(f"pairs with both evaluations: {np} of {len(P['diff'])}")
print(f"left out, DC not computed in either arm: {len(nodc)}" + (f" ({', '.join(f'{b} a{a}' for b, a in nodc)})" if nodc else ""))
obs = {m: [] for m in ("loss", "drop", "heat")}; worst = []
for b, a, rb, rc in P["diff"]:
    x, y = phys(b, rb), phys(b, rc)
    if not x or not y: continue
    op = x["open"] | y["open"]
    for n in set(x["loss"]) & set(y["loss"]) - op:
        if x["loss"][n] > 0: obs["loss"].append((b, a, n, x["loss"][n], y["loss"][n]))
    for k in set(x["drop"]) & set(y["drop"]):
        if k[0] not in op and x["drop"][k] > 0: obs["drop"].append((b, a, k, x["drop"][k], y["drop"][k]))
    for n in set(x["heat"]) & set(y["heat"]) - op:
        if x["heat"][n][0] > 0:
            obs["heat"].append((b, a, n, x["heat"][n][0], y["heat"][n][0]))
            worst.append((y["heat"][n][0] - x["heat"][n][0], b, a, n, x["heat"][n], y["heat"][n]))
def p2(k, n): return min(1.0, sum(comb(n, i) for i in range(max(k, n - k), n + 1)) / 2 ** n * 2) if n else 1.0
print(f"# per-rail physics, rails closed in both arms ({E.name})\n")
print("| metric | rail observations | worse | better | same | geomean | sign p |\n|---|---|---|---|---|---|---|")
for m, v in obs.items():
    r = [y / x for *_, x, y in v if x > 0 and y > 0]
    w = sum(y > x * 1.0001 for *_, x, y in v); bt = sum(y < x * 0.9999 for *_, x, y in v)
    g = math.exp(S.mean([math.log(t) for t in r])) - 1 if r else 0.0
    print(f"| {m} | {len(v)} | {w} | {bt} | {len(v) - w - bt} | {g:+.1%} | {p2(w, w + bt):.2f} |")
worst.sort(reverse=True)
print("\nlargest hottest-track increases (rise K base -> fix, track width mm):")
for d, b, a, n, hx, hy in worst[:6]:
    print(f"- {b} a{a} {n}: {hx[0]:.2f} K ({hx[1]} mm) -> {hy[0]:.2f} K ({hy[1]} mm {hy[2]})")
