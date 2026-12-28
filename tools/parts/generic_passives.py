#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the ranges of a board's capacitors and inductors (ESR, ESL, bias loss, winding resistance) do to its switching observations.

    PYTHONPATH=haslam/src python tools/parts/generic_passives.py BOARD.kicad_pcb [--pitch .25] [--draws 16] [--check] [--out FILE.json]

Every pair of a source and an observer the evaluator prices from the board's solve (harm.pair_u, both bands) is priced at stratified draws of the passives, parts of the
same value and ranges alike, every other parameter typical. A ceramic's ESR, ESL and bias loss are those of one possible part (generic_joint: a
low ESR goes with a high ESL, correlation -0.7), any other quantity is log-uniform in its range; beside it at today's corners, where the passives are
typical. One field solve a frequency serves all draws (haslam.excite.portsweep). A cell's own
overshoot is left out: the evaluator takes it from the copper's stored energy, not from the impedance with the capacitors in it. --check: the last draw again by a full solve."""
import argparse
from collections import defaultdict
from dataclasses import replace
import json
import math
from pathlib import Path
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _haslam  # noqa: E402,F401
from haslam.board.kicad_file import load  # noqa: E402
from haslam.circuit.brief import build as build_brief  # noqa: E402
from haslam.circuit.roles import cells_inverting  # noqa: E402
from haslam.em import solve as ES  # noqa: E402
from haslam.em.kicad import BoardMesh, canonical_order  # noqa: E402
from haslam.excite import evaluate as E, generics, harm as HA, models as M, observe as O, sources as SR  # noqa: E402
from haslam.excite.beliefs import corners  # noqa: E402
from haslam.excite.circuit import lump_into  # noqa: E402
from haslam.excite.portsweep import Ports  # noqa: E402
from haslam.parts import generic as G, generic_joint  # noqa: E402


KNOWN = {}          # (nominal F, ranges) of a ceramic -> what the library was asked about it


def remember(real):
    """haslam.excite.generics.ceramic, which also keeps what it was asked under the ranges it gave."""
    def ceramic(C, v_bias=None, area=None, text="", rated=None, esl=None, **k):
        got = real(C, v_bias, area, text, rated, esl, **k)
        kind = G.DIELECTRIC.search(text.upper())
        two = kind[1][0] == "X" if kind else C * 1e6 > generics.CLASS2_FROM_UF * (1 - 1e-6)
        if got.get("source") == "prior":
            KNOWN[C, tuple(sorted((q, tuple(got[q][1:])) for q in ("ESR", "ESL", "k") if q in got))] = \
                (dict(capacitance_uF=C * 1e6, area_mm2=area, rated_V=rated, bias_V=v_bias), "class 2" if two else "class 1")
        return got
    return ceramic


def whole_parts(e, n):
    """{quantity: n values}, every i-th of them of one possible part and the parts stratified by their ESL; {} without a joint population."""
    asked = KNOWN.get((e.par.get("C_nominal"), tuple(sorted((q, tuple(v)) for q, v in e.par.get("ranges", {}).items()))))
    if not asked:
        return {}
    want = ("esl_nH", "esr_mohm") + ("loss_ratio",) * ("k" in e.par["ranges"] and bool(asked[0]["bias_V"]))
    pop = generic_joint.draws("capacitor", asked[0], want, asked[1])
    if not pop or pop.refused:
        return {}
    pop = pop.complete()
    order = np.argsort(pop.vectors[:, 0], kind="stable")
    r = np.random.default_rng(zlib.crc32(repr(asked).encode()))
    at = order[np.searchsorted(np.cumsum(pop.weights[order]), (r.permutation(n) + r.random(n)) / n * pop.weights.sum()).clip(0, len(order) - 1)]
    esl, esr, *loss = pop.vectors[at].T
    return dict(ESL=esl * 1e-9, ESR=esr * 1e-3, **({"k": 1 / (1 + loss[0])} if loss else {}))


def ranges(bd):
    """{element: (its text's key, {quantity: (lo, hi)})} of the passives with a range on the copper."""
    out = {}
    for e in bd.circuit.elems:
        if not (e.pa and e.pb):
            continue
        if e.kind == "C":
            r = {q: tuple(v) for q, v in e.par.get("ranges", {}).items() if v[0] < v[1]}
            nominal = e.par.get("C_nominal")
        else:
            d = bd.inductors.get(e.name, {}) if e.kind == "L" else {}
            r = {"DCR": (d["lo"], d["hi"])} if d.get("source") == "prior" and d["lo"] < d["hi"] else {}
            nominal = d.get("L")
        if r:
            out[e.name] = (f"{e.kind} {nominal:.3g} " + ", ".join(f"{q} {a:.3g}..{b:.3g}" for q, (a, b) in sorted(r.items())), r)
    return out


def impedances(bd, un, u, whole, i):
    """{element: z} of draw i: the values of `whole` where it has the element, else every quantity at u(key, quantity), 0 .. 1 in its range."""
    z = {}
    for e in bd.circuit.elems:
        if e.name not in un:
            continue
        key, r = un[e.name]
        v = {q: lo * (hi / lo) ** u(key, q) for q, (lo, hi) in r.items()} | {q: float(x[i]) for q, x in whole.get(e.name, {}).items()}
        if e.kind == "C":
            v = {"ESR": e.par["ESR"], "ESL": e.par["ESL"], "k": e.par["C"] / e.par["C_nominal"], **v}
            z[e.name] = M._rlc(v["ESR"], v["ESL"], v["k"] * e.par["C_nominal"])
        else:
            z[e.name] = M._par(M._rl(v["DCR"], bd.inductors[e.name]["L"]), M._rlc(0, 0, 5e-12))
    return z


def mesh_of(path, b, bd, pitch):
    bm = BoardMesh(path, E.board_window(b), pitch, nsub=1, b=b)
    for t in sorted(set(bd.net_of)):
        try:
            bm.pad(t)
        except (KeyError, ValueError):
            pass

    def pad(t):
        if t not in bm.m.terminals:
            raise KeyError(t)
        return t
    lump_into(bd.circuit, pad, lambda a, c, zf, n: bm.m.part(a, c, name=n, zf=zf))
    return bm


def bands_of(srcs, P):
    """{source: (f_sw, edge frequency)}, the evaluator's two bands."""
    out = {}
    for s in srcs:
        f0, f1 = P[s.name]["f_sw"].typ, O.gentle_f(s)
        out[s.name] = (f0, max(f1, 2 * f0) if f0 >= f1 else f1)
    return out


def points_of(bd, brief, srcs, P, bands):
    """{source: its corner points}, a cell's with its turn-off current (the ripple's peak), as the evaluator prices them."""
    pts = {s.name: corners(P[s.name].values()) for s in srcs}
    E._turnoff_currents(bd, brief, srcs, P, pts, {k: dict(fund=v[0], edge=v[1]) for k, v in bands.items()})
    return pts


def priced(brief, srcs, obs):
    """The (source, observer) pairs the evaluator prices from the board's impedance."""
    ref = {u: p.get("ref") for u, p in (brief.get("parts") or {}).items()}
    cells = {st["id"]: {ref.get(u) for u in [st.get("controller"), *(st.get("switches") or {}).values()] if u} - {None}
             for st in brief.get("structures") or [] if st.get("kind") == "commutation_cell"}
    return {(s.name, o.name) for s in srcs for o in obs if o.kind != "overshoot" and not E.own_input_pin(o, s, cells)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("board")
    ap.add_argument("--pitch", type=float, default=.25)
    ap.add_argument("--draws", type=int, default=16)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--apart", action="store_true", help="every quantity its own draw, as if ESR, ESL and bias loss had nothing to do with each other")
    ap.add_argument("--out")
    a = ap.parse_args()
    t0 = time.time()
    b = load(a.board)
    canonical_order(b)
    b.stackup, _, _ = E.assume_stackup(b)
    brief = build_brief(b, inverting=cells_inverting(True))
    generics.ceramic = remember(generics.ceramic)
    bd = M.build(b, brief)
    srcs = SR.add_all(bd, brief)
    obs = O.observers(bd, brief, srcs)
    P, ledger = E.ledger_for(bd, brief, srcs)
    O.rate_overshoot(obs, P)
    obs = O.rate_victims(obs, P, ledger, bd, brief, srcs, None)
    un, elems = ranges(bd), bd.circuit.elems
    cols = {}

    def column(key, q):
        if (key, q) not in cols:
            cols[key, q] = (np.random.default_rng(zlib.crc32(f"{key}\0{q}".encode())).permutation(a.draws) + .5) / a.draws
        return cols[key, q]
    whole = {} if a.apart else {e.name: w for e in elems if e.kind == "C" and e.name in un and (w := whole_parts(e, a.draws))}
    draws = [{}] + [impedances(bd, un, lambda k, q, i=i: column(k, q)[i], whole, i) for i in range(a.draws)]
    print(f"{len(un)} passives with a range, of {len({k for k, _ in un.values()})} texts, {len(whole)} drawn as whole parts; {len(srcs)} sources, {len(obs)} observers", flush=True)
    bm = mesh_of(a.board, b, bd, a.pitch)
    net = ES.Network(bm.m)
    op, pads = ES.Operator(net), set(bm.m.terminals)

    def circuit(z):
        bd.circuit.elems = [replace(e, z=z.get(e.name, e.z)) for e in elems]

    def patterns(z, f):
        circuit(z)
        r = bd.circuit.solve(f, srcs)
        return ({s.name: ({k: v for k, v in r[s.name]["Ja"].items() if k in pads}, O.ideal(bd, r[s.name])) for s in srcs},
                {o.name: O.pattern(bd, o, f, active=True) for o in obs})

    def seen(pat, s, v):
        return [complex(O.bilinear(pat[1][o.name], v) - O.bilinear(pat[1][o.name], pat[0][s][1])) for o in obs]
    bands, pairs = bands_of(srcs, P), priced(brief, srcs, obs)
    points = points_of(bd, brief, srcs, P, bands)
    Z, own, closes = {}, defaultdict(list), E._circuit_closes(bd, True)
    leak = {s.name: E.CELL_LEAK if s.kind == "cell" else 1e-3 for s in srcs}
    for f in sorted({f for v in bands.values() for f in v}):
        pats = [patterns(z, f) for z in draws]
        live = [s.name for s in srcs if f in bands[s.name] and max(map(abs, pats[0][0][s.name][0].values()), default=0) > 1e-6]
        if not live:
            continue
        t = time.time()
        base = {s: v for s, (v, _) in zip(live, ES.potentials_many(bm.m, [pats[0][0][s][0] for s in live], f, net=net, op=op, light=True,
                                                                             leak=[leak[s] for s in live])) if v is not None}
        for o in obs:
            own[o.name].append(pats[0][1][o.name])
        t1 = time.time()
        shift = {(s, i): {k: p[0][s][0].get(k, 0) - x for k, x in pats[0][0][s][0].items()} for s in base for i, p in enumerate(pats)}
        size = {s: max(map(abs, pats[0][0][s][0].values())) for s in base}
        ports = Ports(bm.m, net, op, f, list(un), list(shift.values()), leak=[leak[s] for s, _ in shift] or 1e-3, size=[size[s] for s, _ in shift] or 1.0)
        print(f"{f:.3g} Hz: {len(live)} patterns {t1 - t:.1f} s, {len(ports.v)} responses {time.time() - t1:.1f} s", flush=True)
        for s, v0 in base.items():
            Z[s, f] = np.array([seen(p, s, ports.at(v0, {n: g(2 * math.pi * f) for n, g in z.items()}, shift[s, i], leak[s], size[s])) for i, (z, p) in enumerate(zip(draws, pats))])
        if a.check:
            circuit(draws[-1])
            full = mesh_of(a.board, b, bd, a.pitch)
            for s in base:
                v = ES.potentials_many(full.m, [pats[-1][0][s][0]], f, light=True)[0][0]
                want = np.array(seen(pats[-1], s, v))
                print(f"    {s}: largest difference to a full solve {np.abs(Z[s, f][-1] - want).max() / np.abs(want).max():.1e} of the largest impedance", flush=True)
    # an observer whose own copper is open is priced with no source, as in the evaluator
    shut = {n for n, Js in own.items() if all(map(closes, Js)) and E._open_observer(net, Js, set(bd.net_of) - pads, bd.net_of)}
    rows = []
    for s in srcs:
        f0, f1 = bands[s.name]
        pts = points[s.name]
        for j, o in enumerate(obs):
            if (s.name, f0) not in Z or (s.name, f1) not in Z or (s.name, o.name) not in pairs or o.name in shut:
                continue

            def u(i, pt):
                return HA.pair_u(o.kind, o.bound, Z[s.name, f0][i, j], Z[s.name, f1][i, j].imag / (2 * math.pi * f1), {k[1]: v for k, v in pt.items()},
                                 O.rx_at(o, s.name, pt))[0]
            rows.append(dict(observer=o.name, source=s.name, kind=o.kind, typical=u(0, pts[0]), passives=[u(i + 1, pts[0]) for i in range(a.draws)],
                             corners=[u(0, p) for p in pts]))
    kinds = defaultdict(list)
    for r in rows:
        if r["typical"] > 0:
            kinds[r["kind"]].append([x / r["typical"] for x in (max(r["passives"]), min(r["passives"]), max(r["corners"]))])
    for k, v in kinds.items():
        hi, lo, today = np.array(v).T
        print(f"{k:10s} {len(v):4d} pairs: over the draws the largest u / typical median {np.median(hi):.2f}, 90 % {np.quantile(hi, .9):.2f}, most {hi.max():.3g}; the smallest "
              f"{np.median(lo):.2f}; today's corners {np.median(today):.2f}")
    beyond = [r for r in rows if max(r["passives"]) > max(1, *r["corners"])]
    print(f"{len(beyond)} pairs over their limit at a draw with everything else typical, beyond all of today's corners; {time.time() - t0:.0f} s")
    if a.out:
        Path(a.out).write_text(json.dumps(rows))


if __name__ == "__main__":
    main()
