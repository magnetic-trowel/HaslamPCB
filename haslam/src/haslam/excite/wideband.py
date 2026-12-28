# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole-spectrum evaluation of a laid-out board: every harm summed over every harmonic, from one
reduced model (docs/topics/architecture/physics-frequency-coverage.md).

    python -m haslam.excite.wideband BOARD.kicad_pcb [--pitch 0.25] [--intent FILE] [-o out.json]

1. The whole circuit goes into the copper (haslam.excite.circuit.lump_all): every source and every
   observer is a fixed unit port.
2. haslam.em.reduce builds the board's passive reduced model from DC to f_max, the smaller of 300 MHz and
   the quasi-static limit of the board's size (theta = w l / v = 0.3 across its diagonal), with its
   error estimated on the layout share of every source-observer pair.
3. At every corner of the assumption ledger, each source's trapezoid (I, D, t_i, f_sw) is summed over
   its harmonics up to f_max (haslam.excite.spectrum): each observer's waveform peak (overshoot, supply,
   victim pickup) against its bound, each harmonic of the cable common mode against the CISPR line,
   and the AC losses in the copper and in every part.
4. The DC band (haslam.excite.dc) as in haslam.excite.evaluate; its copper loss is the DC and the AC copper
   loss together.

Sources sharing a harmonic add in amplitude (their phases are unknown: the worst case).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from types import SimpleNamespace

import numpy as np

from . import capacitive as CP
from . import dc as DC
from . import harm as HA
from . import heat as HT
from . import models as M
from . import observe as O
from . import params as PA
from . import receivers as RX
from . import sources as S
from . import spectrum as SP

SKIN_VALIDITY = ("one-sided crowding (copper facing its return across a dielectric: traces and pours over planes, "
                 "plane pairs): R within -8%..+7% of nsub = 8 solves, 1-200 MHz, at nsub = 2; two-sided crowding (go and "
                 "return side by side without a plane, striplines) -30%..+9%, under-corrected above 100 MHz, so its ring "
                 "Q stays high (docs/research/physics/field-solver-accuracy.md)")
F_TOP = 3e8
THETA = 0.3                 # electrical size below which the quasi-static model holds
EPS_EFF = 3.5               # FR4 microstrip, for the limit's wave speed


def _accounted_channels(bd, dcp, P, source):
    """Channel watts already included by part_heat for this excitation only.

    A synchronous switch's pulsed I²R already contains its own harmonics.
    Other sources can still induce current in that device. Keep their loss,
    and keep all parasitic branches and unmodelled devices.
    """
    if source.kind != "cell":
        return set()
    covered = set()
    for feed in dcp.feeds.values():
        if feed["kind"] != "cell":
            continue
        cell = feed["cell"]
        if not cell["rect"] and source.name in (cell["src"], cell.get("src2")):
            covered.update(ref for ref, _, _ in HT.switch_parts(cell, .5) if ref)
    bridge = getattr(dcp, "bridge_legs", {}).get(source.name)
    if bridge and "R_path" in P.get(source.name, {}):
        covered.add(bridge[0])
    return {e.name for e in bd.circuit.elems if e.kind == "sync_on"
            and e.name.split(":")[0] in covered and source.meta.get("sw") in (e.a, e.b)}


def _collect_part_watts(parts, thermal, watts, covered, corner, ncp):
    """Retain the full AC power balance separately from incremental heat."""
    for nm, pw in watts.items():
        parts.setdefault(nm, np.zeros(ncp))[corner] += pw
        if nm not in covered:
            ref = nm.split(":")[0].split(".")[0]
            thermal.setdefault(ref, np.zeros(ncp))[corner] += pw


def _ports(srcs, obs, term):
    from .circuit import port
    out = []
    for s in srcs:
        out.append(port(term, s.a, s.b, s.pa, s.pb))
    for o in obs:
        if o.kind == "cm" and "pads" in o.meta:
            a, b = o.meta["pads"]
            out.append({term(None, a): 1.0, term(None, b): -1.0})
        else:
            out.append(port(term, o.a, o.b, o.pa, o.pb))
    return out


def _ideal(bd, s, obs, f):
    """The observers' values for source s with ideal copper (the circuit alone)."""
    V = bd.circuit.solve(f, [s], skip=(CP.KIND,))[s.name]["V"]
    out = np.zeros(len(obs), complex)
    for k, o in enumerate(obs):
        if o.kind == "cm" and "pads" in o.meta:
            a, b = o.meta["pads"]
            out[k] = V.get(bd.net_of[a], 0) - V.get(bd.net_of[b], 0)
        else:
            out[k] = V.get(o.b, 0) - V.get(o.a, 0)
    return out


def _wave_params(P, s, val):
    """(I, D, t_r, f_sw) of source s at one corner's values."""
    return val["I_A"], (val.get("D", 0.5) if s.kind == "cell" else 0.5), val["t_i_s"], val["f_sw_Hz"]


def evaluate(path, pitch=0.25, nsub=2, intent=None, n_corners=16, seed=0, log=print, tol=1e-3, capacitive=True,
             skin=True, fills=None):
    from .beliefs import board_facts
    intent = board_facts(intent, path)
    from haslam.board import transform
    from haslam.board.kicad_file import load
    from haslam.circuit import brief as B
    from haslam.em import reduce as RD
    from haslam.em import solve as ES
    from haslam.em.kicad import BoardMesh
    from haslam.intent.facts import name_parts
    from .beliefs import corners, n_points
    from .heat import part_draws
    from .circuit import lump_all, lump_into
    from haslam.parts import ring as ring_form
    from .evaluate import _dc_harms, ledger_for
    t0 = time.time()
    b = load(path)
    name_parts(b, intent)
    brief = B.build(b, facts=intent or None)
    brief, intent = S.resolved_legs(brief, intent)
    bd = M.build(b, brief, intent)
    srcs = S.add_all(bd, brief, intent=intent)
    obs = O.observers(bd, brief, srcs)
    P, ledger = ledger_for(bd, brief, srcs, intent)
    O.rate_overshoot(obs, P, records=True)
    obs = O.rate_victims(obs, P, ledger, bd, brief, srcs, intent)
    dcp = DC.plan(b, brief, bd, P, srcs, intent)
    for p in dcp.params:
        ledger.add(p)
    xs, ys = [], []
    for fp in b.footprints:
        for pd in fp.pads:
            x, y = transform.pad_xy(fp, pd)
            xs.append(x), ys.append(y)
    window = (min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3)
    bm = BoardMesh(path, window, pitch, nsub=nsub, b=b, fills=fills)
    from .evaluate import mesh_report
    priced = {bd.net_of.get(q) for x in list(srcs) + list(obs) for q in (x.pa, x.pb) if q} - {None}
    mesh_rep, mesh_notes = mesh_report(bm.m, priced, nsub)
    pads = {q for e in bd.circuit.elems for q in (e.pa, e.pb) if q}
    pads |= {q for s in srcs for q in (s.pa, s.pb) if q} | {q for o in obs for q in (o.pa, o.pb) if q}
    pads |= {q for o in obs if o.kind == "cm" for q in o.meta.get("pads", ())} | dcp.dc_pads
    for q in sorted(pads):
        try:
            bm.pad(q)
        except (KeyError, ValueError):
            pass

    def mesh_pad(t):
        if t not in bm.m.terminals:
            raise KeyError(t)
        return t
    # unrouted connections: a net whose pads lie on more than one island of the bare copper (reported)
    bare = ES.Network(bm.m)
    unrouted = []
    for n_, pads_ in bd.pads_of.items():
        comps = {int(bare.comp[bare.term_node[q]]) for q in pads_ if q in bare.term_node}
        if len(comps) > 1:
            unrouted.append(n_)
    del bare
    # the DC copper first (only the parts that conduct at DC), then the whole circuit for the AC model
    lump_into(SimpleNamespace(elems=[e for e in bd.circuit.elems if e.kind in DC.DC_KINDS]), mesh_pad,
              lambda a, c, zf, nm: bm.m.part(a, c, name=nm, zf=zf))
    net_dc = ES.Network(bm.m)
    op_dc = ES.Operator(net_dc)
    bm.m.lumped = []
    n_cm = 0
    if capacitive:
        # the layout's capacitive couplings become parts of the circuit (haslam.excite.capacitive)
        coupl, _ = CP.couplings(b, bm, bd, brief, srcs, log=log)
        n_cm = CP.add_to_circuit(bd, coupl)
        n0 = len(bd.circuit.elems)
        obs = obs + CP.add_world(bd, CP.world(b, bm, log=log))
        n_cm += len(bd.circuit.elems) - n0
        for e in bd.circuit.elems[-n_cm:] if n_cm else []:
            for q in (e.pa, e.pb):
                try:
                    bm.pad(q)
                except (KeyError, ValueError):
                    pass
    term, skipped = lump_all(bd, mesh_pad, lambda a, c, zf, nm: bm.m.part(a, c, name=nm, zf=zf), bm.m.internal_node)
    net = ES.Network(bm.m)
    op = ES.Operator(net)
    diag = math.hypot(window[2] - window[0], window[3] - window[1]) * 1e-3
    f_qs = THETA * 299792458.0 / math.sqrt(EPS_EFF) / (2 * math.pi * diag)
    f_max = min(F_TOP, f_qs)
    log(f"wideband: {len(bm.m.lumped)} parts in the copper ({n_cm} capacitive couplings, {len(skipped)} with a pad outside), "
        f"{len(bm.m.internal)} internal nodes; {len(srcs)} sources, {len(obs)} observers; "
        f"f_max {f_max / 1e6:.0f} MHz (quasi-static limit {f_qs / 1e6:.0f} MHz); setup {time.time() - t0:.1f}s")
    ns = len(srcs)
    rows, cols = list(range(ns, ns + len(obs))), list(range(ns))
    model = RD.Reduced(op, _ports(srcs, obs, term), log=log)

    def scale(f):
        Zr = model.Z(f)[np.ix_(rows, cols)]
        Zi = np.stack([_ideal(bd, s, obs, f) for s in srcs], 1)
        Zl = Zr - Zi
        return np.abs(Zl) + 1e-3 * np.abs(Zl).max()
    model.build(f_max, tol=tol, rows=rows, cols=cols, scale=scale, f0=(0.0, min(10e6, f_max / 3)))
    est = model.history[-1][3] if model.history else None          # calibrated by the snapshots' true errors
    if skin:
        # the copper's crowding through its thickness beyond what nsub filaments hold (haslam.em.skin): each layer's R
        # times F/F_nsub at every harmonic, so AC copper loss and ring damping (Q, the ring-band peaks) follow
        model.skin_correction()
    log(f"wideband: model of order {model.V.shape[1]} from snapshots {[round(f / 1e6, 4) for f in model.freqs]} MHz "
        f"in {model.seconds:.0f}s; estimated worst relative error {est:.1e}")
    # per corner, per source: the harmonic sums
    drawn = part_draws(P, n_corners, seed)
    cps = {s.name: corners(P[s.name].values(), n=n_corners, seed=seed, parts=drawn) for s in srcs}
    ncp = n_points(n_corners)
    from haslam.physics.coverage import finish, host_plan
    baseline = host_plan(b,brief,intent or {},srcs,obs,dcp,ncp)
    required = {s.name for s in srcs}
    for axis,source in baseline["required"]:
        if axis in ("hotloop","unresolved_switch"):
            required.add(source)
        if axis=="loss.copper":
            required.update(("dc","thermal"))
    if srcs:
        required.update(("skin","electrostatic"))
    plan = dict(wideband=True,required=sorted(required|{"reduction"}),corners=ncp,
                diagnostic=not (skin and capacitive))
    harmonic_W = {s.name:[] for s in srcs}
    tot = [0.0] * ncp
    U = {}                                          # (observer, source) -> [u per corner]
    worst_f = {}
    ac_cu = np.zeros(ncp)
    above = set()
    parts = {}
    ac_by_ref, covered_channels = {}, set()
    left = {}
    t1 = time.time()
    cm_amp = {}                                     # cm observer -> {harmonic frequency: summed amplitude} per corner
    ring = {}                                       # cell -> per corner (parameters, switch-node ring peak V)
    rad_amp = [dict() for _ in range(ncp)]          # the board's loop radiation, the same way
    for j, s in enumerate(srcs):
        covered = _accounted_channels(bd, dcp, P, s)
        covered_channels.update(covered)
        for c in range(ncp):
            val = {k[1]: v for k, v in cps[s.name][c].items()}
            I, D, tr, fsw = _wave_params(P, s, val)
            if f_max < fsw:
                above.add(s.name)             # no harmonic inside the model's band: its harms are not computed
                continue
            r = SP.totals(model, j, rows, I, D, tr, fsw, f_max, ideal=lambda f, s=s: _ideal(bd, s, obs, f))
            harmonic_W[s.name].append(float(r["copper"]))
            ac_cu[c] += r["copper"]
            _collect_part_watts(parts, ac_by_ref, r["parts"], covered, c, ncp)
            left[s.name] = max(left.get(s.name, 0.0), r["left_out"])
            for f, e in zip(r["f"], r["E"]):
                if f >= O.F_CM[0]:
                    key = round(f / 1e3)
                    rad_amp[c][key] = rad_amp[c].get(key, 0.0) + e
            for k, o in enumerate(obs):
                if o.kind == "overshoot" and o.meta.get("source") != s.name:
                    continue
                if o.kind == "cm":
                    band = (r["f"] >= O.F_CM[0]) & (r["f"] <= O.F_CM[1])
                    d = cm_amp.setdefault(o.name, [dict() for _ in range(ncp)])[c]
                    for f, v in zip(r["f"][band], np.abs(r["V"][k][band])):
                        key = round(f / 1e3)                     # harmonics of different sources: by kHz
                        d[key] = d.get(key, 0.0) + v             # unknown phases: amplitudes add
                    continue
                bound = o.bound
                pk = float(r["peak"][k])
                rxv = O.rx_at(o, s.name, cps[s.name][c])
                if rxv is not None:
                    # what the victim pin responds to (haslam.excite.receivers): the waveform through its pole
                    bound, f_rx = rxv
                    if f_rx:
                        pk = RX.filtered_peak(r["V"][k], r["f"], f_rx, r["wave"].shape[1])
                # its own loop's waveform against the switch's rating, as the evaluator's estimate (harm.price)
                u = HA.rating_u(val, pk) if o.kind == "overshoot" else pk / bound if bound else 0.0
                U.setdefault((o.name, s.name), [0.0] * ncp)[c] = u
                if o.kind == "overshoot":
                    ring.setdefault(s.name, [None] * ncp)[c] = (val, float(r["peak"][k]))
    for oname, per in cm_amp.items():
        us = []
        for c, d in enumerate(per):
            best, fb = 0.0, None
            for key, v in d.items():
                f = key * 1e3
                rr = v / O.cm_v_lim(f)
                if rr > best:
                    best, fb = rr, f
            us.append(best)
            worst_f[oname] = fb if c == 0 else worst_f.get(oname)
        U[(oname, "all")] = us
    us = []
    for c, d in enumerate(rad_amp):
        best, fb = 0.0, None
        for key, e in d.items():
            rr = e / float(SP.cispr_b_amp(key * 1e3))
            if rr > best:
                best, fb = rr, key * 1e3
        us.append(best)
        if c == 0:
            worst_f["radiated:loop"] = fb
    if any(us):
        U[("radiated:loop", "all")] = us
    log(f"wideband: harmonic sums over {ncp} corners in {time.time() - t1:.1f}s")
    # the commutation's voltage edge: the linear model drives a cell by its current (the rectifier
    # conducting), so its switch node moves by the hot loop's ring, not by the swing V in t_v that a real
    # commutation makes; that swing through each victim's mutual capacitance (haslam.em.cprice: the router's
    # own model, v = C_m (V / t_v) R (1 - exp(-t_v / (R C_node)))) adds to the victim's peak at every corner
    edge_rows = 0
    if capacitive:
        from haslam.em.cprice import CapPrices
        cval = {s.name: [{k[1]: v for k, v in cps[s.name][c].items()} for c in range(ncp)] for s in srcs}
        cpx = CapPrices(bd, brief, srcs, [o for o in obs if o.kind == "victim"], cval, log=lambda *a: None)
        F = cpx.solve(bm, b)
        for (oname, a, n), us in (F.u.items() if F is not None else ()):
            sname = cpx._pair(oname, a)["src"]
            cur = U.setdefault((oname, sname), [0.0] * ncp)
            for c in range(ncp):
                cur[c] += float(us[c])
            edge_rows += 1
        if edge_rows:
            log(f"wideband: voltage-edge pickup on {edge_rows} victim pairs: {cpx.report(F)}")
    harms = []
    for (oname, sname), us in U.items():
        o = next((x for x in obs if x.name == oname), None)
        for c in range(ncp):
            tot[c] += HA.price(o.kind if o else "radiated", us[c])
        kind, basis = (o.kind, o.basis) if o else ("radiated", "the board's loop radiation (its magnetic dipole moment) "
                                                   "at 10 m against CISPR 32 class B; cables apart")
        harms.append(dict(observer=oname, source=sname, kind=kind, u=us[0], u_lo=min(us), u_hi=max(us),
                          basis=basis, f_worst_MHz=round(worst_f[oname] / 1e6, 2) if worst_f.get(oname) else None))
    notes = list(mesh_notes) + ([f"skin: each layer's copper R scaled by F/F_{nsub} per harmonic (haslam.em.skin); valid for "
                                 + SKIN_VALIDITY] if skin else [f"skin: off; copper R as {nsub} filaments hold it "
                                                                 f"(reads low above ~10 MHz, ring Q high)"])
    dc_rows = _dc_harms(dcp, bm, b, net_dc, op_dc, cps, srcs, n_corners, seed, tot, notes, log, ac_copper=ac_cu) \
        if dcp.loads or dcp.self_loads else []
    harms += dc_rows
    if covered_channels:
        notes.append("thermal: own channel harmonics already in switch conduction or efficiency; "
                     "retained in AC branch powers, excluded from additional heat: " +
                     ", ".join(sorted(covered_channels)))
    tcr, hazards = {}, []
    thermal_rows = []
    if dcp.loads or dcp.self_loads:
        thermal_rows = HT.evaluate(bm, b, bd, dcp, P, net_dc, op_dc, cps, srcs, n_corners, seed, tot, notes, intent,
                             ac_parts=ac_by_ref, log=log, ledger=ledger, tcr_out=tcr)
    harms += thermal_rows
    from .evaluate import apply_tcr
    apply_tcr(harms, tcr, tot, notes, hazards)
    harms.sort(key=lambda h: -(h["u_hi"] or 0))
    from .evaluate import bias_hazards
    hazards += bias_hazards(harms, pitch)
    from .evaluate import totals
    # the AC model carries the copper as it is (an open connection is physics here: a floating pad, or an
    # open loop that rings without bound), so only the DC band, which skips an open flow, voids the score
    from .evaluate import DC_VOID
    unc = (["dc"] if any(n.startswith(DC_VOID) for n in notes) else []) + sorted(above)
    # a reduced model that did not converge (snapshot limit with the error above tol, or a snapshot solve at
    # its iteration limit): the harms rest on it, so the totals are marked uncertain (not voided: the model is
    # still the best estimate, its error unknown to the stated tolerance)
    uncertain = _model_doubts(model, est, tol)
    notes += uncertain
    if above:
        notes.append(f"switching above the model's f_max {f_max / 1e6:.0f} MHz: {sorted(above)}: their harms are not computed")
    if unrouted:
        notes.insert(0, f"unrouted: {len(unrouted)} nets have pads on separate copper islands ({', '.join(sorted(unrouted)[:8])}); "
                        f"their harms are of the board as it stands, so compare only boards with the same open connections")
    # overshoot hazards join the TCR and mesh-error ones above
    for sname, per in ring.items():
        s = next(x for x in srcs if x.name == sname)
        got = [x for x in per if x is not None]
        known, objects = PA.bus_known(P[sname]), sorted({r for r in (O._ref(s.pa), O._ref(s.pb)) if r})
        vals = [v for v, _ in got]
        if not known:
            vals = HA.at_bus(vals, min(abs(P[sname]["V"].lo), abs(P[sname]["V"].hi)))
        # this model's waveform is the copper's answer to a trapezoid of the switch current: the simple estimate, with every harmonic
        h = HA.overshoot_hazard(sname, objects + [s.meta.get("sw") or s.a], vals, [p for _, p in got],
                                where=" (switch-node waveform peak over every harmonic to f_max)", bus_known=known,
                                estimate=ring_form.simple_basis((s.meta.get("ring") or {}).get("edge", "integrated")))
        hazards += [x for x in (h, HA.supply_hazard(sname, objects, [v for v, _ in got], known)) if x]
    result = dict(harmonic_W=harmonic_W,coupling_elements=n_cm,
                solved_rows=dict(dc=len(dc_rows),thermal=len(thermal_rows)),board=path, pitch=pitch, seconds=round(time.time() - t0, 1), seed=seed, f_max=f_max,
                model=dict(order=int(model.V.shape[1]), snapshots=model.freqs, estimated_error=est,
                           converged=bool(model.converged) and not uncertain, unconverged_snapshots=model.unconverged,
                           history=model.history, nsub=nsub,
                           skin_correction=dict(on=bool(skin), validity=SKIN_VALIDITY) if skin else dict(on=False)),
                total=dict(totals(tot, unc), unrouted=sorted(unrouted), uncertain=bool(uncertain)),
                ac_loss=dict(copper_W=dict(typical=float(ac_cu[0]), hi=float(ac_cu.max())),
                             parts_W={k: dict(typical=float(v[0]), hi=float(v.max())) for k, v in
                                      sorted(parts.items(), key=lambda kv: -kv[1].max()) if v.max() > 0}),
                left_out=left, ledger=ledger.rows(),
                questions=[dict(subject=p.subject, name=p.name, lo=p.lo, hi=p.hi, unit=p.unit, basis=p.basis)
                           for p in ledger.flagged()],
                harms=harms, hazards=hazards, mesh=mesh_rep, notes=notes + ([f"{len(skipped)} parts with a pad outside the copper model: {skipped[:8]}"]
                                            if skipped else [])
                + ([f"cable common mode computed to {f_max / 1e6:.0f} MHz of the CISPR band's {O.F_CM[1] / 1e6:.0f} MHz: "
                    f"above, the board is not electrically small and the quasi-static model does not hold"]
                   if f_max < O.F_CM[1] else []))
    return finish(result,plan)


def _model_doubts(model, est, tol):
    """Notes on why the reduced model's harms are uncertain (empty when it converged to tol)."""
    out = []
    if model.unconverged:
        out.append(f"model uncertain: solves at {[round(f / 1e6, 4) for f in model.unconverged]} MHz stopped at their "
                   f"iteration limit; their snapshots are in the basis and calibrate its error estimate")
    if est is None or est > tol or model.converged is False and not model.unconverged:
        out.append(f"model uncertain: estimated error {'unknown' if est is None else f'{est:.1e}'} against tol "
                   f"{tol:.0e} at the snapshot limit; the totals carry that error")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="haslam.excite.wideband")
    ap.add_argument("board")
    ap.add_argument("--pitch", type=float, default=0.25)
    ap.add_argument("--nsub", type=int, default=2, help="filaments through each copper layer's thickness (haslam.em.mesh.Layer)")
    ap.add_argument("--intent")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--tol", type=float, default=1e-3)
    ap.add_argument("--no-capacitive", action="store_true")
    ap.add_argument("--no-skin-correction", action="store_true", help="copper R as nsub filaments hold it (haslam.em.skin)")
    ap.add_argument("-o")
    a = ap.parse_args(argv)
    from .beliefs import load_intent
    r = evaluate(a.board, a.pitch, nsub=a.nsub, intent=load_intent(a.intent) if a.intent else None, seed=a.seed, tol=a.tol, capacitive=not a.no_capacitive,
                 skin=not a.no_skin_correction,
                 log=lambda m: print(m, file=sys.stderr, flush=True))
    from .evaluate import print_total
    print_total(r["total"])
    print(f"model: order {r['model']['order']}, snapshots {[round(f / 1e6, 3) for f in r['model']['snapshots']]} MHz, "
          f"estimated error {r['model']['estimated_error']:.1e}; harmonics to {r['f_max'] / 1e6:.0f} MHz "
          f"(left out: {', '.join(f'{k} {v:.1%}' for k, v in r['left_out'].items())})")
    al = r["ac_loss"]
    print(f"AC loss: copper {al['copper_W']['typical'] * 1e3:.2f} mW (corners up to {al['copper_W']['hi'] * 1e3:.2f}); "
          + ", ".join(f"{k} {v['typical'] * 1e3:.2f} mW" for k, v in list(al["parts_W"].items())[:6]))
    print("harms (u at typical, [lowest .. highest over the corners]):")
    for h in r["harms"][:25]:
        print(f"  {h['u']:8.3f} [{h['u_lo']:7.3f} .. {h['u_hi']:7.3f}]  {h['observer']}  <-  {h['source']}"
              + (f"  (worst harmonic {h['f_worst_MHz']} MHz)" if h.get("f_worst_MHz") else "")
              + (f"  ({h['T_C']} C, corners up to {h['T_hi_C']} C)" if h.get("T_C") is not None else ""))
    for n in r["notes"]:
        print("note:", n)
    if a.o:
        json.dump(r, open(a.o, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
