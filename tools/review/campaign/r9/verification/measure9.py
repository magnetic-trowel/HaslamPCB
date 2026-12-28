# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent R9 measurements on a native, refilled board. No optimizer input."""
from __future__ import annotations

from copy import deepcopy
from collections import Counter
import hashlib
import math
from pathlib import Path
from time import perf_counter

import numpy as np

import cold8
import verify
from haslam.board.kicad_file import load
from haslam.circuit import brief as B
from haslam.em import solve as ES
from haslam.em.kicad import BoardMesh, canonical_order
from haslam.excite import capacitive, dc, evaluate, hotloop, observe
from haslam.physics import coverage
from haslam.route.critical_recheck import fills_of


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def config(src):
    """Freeze operating conditions before reading a candidate or its assessment."""
    src = Path(src)
    checks, roles, loads, op, switch = (cold8.read(src / (key + ".json"))
        for key in ("checks", "roles", "loads", "operating", "switching"))
    if checks.get("switching", switch) != switch:
        raise ValueError("conflicting switching inputs")
    if switch.get("schema") != "haslam.review.switching/1" or not switch.get("nodes"):
        raise ValueError("expected explicit switching node evidence")
    if not all(positive(op[k]) for k in ("V_in_V", "V_out_V", "I_out_A")):
        raise ValueError("invalid converter operating point")
    if not all(isinstance(op[k], str) and op[k] for k in ("controller", "vin", "vout")):
        raise ValueError("missing converter identity")
    if not set(switch["nodes"]).issubset(roles.get("compact", [])):
        raise ValueError("switch missing from compact roles")
    probes, points, contact_layers = {}, {}, {}
    for net, spec in switch["nodes"].items():
        drive = checks["loops"][spec["drive"]]["drive"]
        if not drive or not spec["source"] or not spec["assumptions"]:
            raise ValueError(f"{net} missing circuit drive or provenance")
        probes[net] = drive
        contact_layers[net] = checks["loops"][spec["drive"]].get("contact_layers", {})
        if not set(contact_layers[net]) <= {t for _,a,b in drive for t in (a,b)}:
            raise ValueError("declared contact outside switching loop")
        names = set()
        for c in spec["corners"]:
            keys = ("frequency_Hz", "swing_V", "rise_s", "fall_s", "current_A", "duty")
            if not (isinstance(c.get("name"), str) and c["name"] and c["name"] not in names
                    and all(positive(c.get(k)) for k in keys) and c["duty"] < 1):
                raise ValueError(f"invalid or repeated {net} operating point")
            names.add(c["name"])
            if c["frequency_Hz"] * (c["rise_s"] + c["fall_s"]) / 2 > min(c["duty"], 1 - c["duty"]):
                raise ValueError(f"overlapping pulse ramps on {net}")
            points.setdefault(c["name"], {})[net] = c
    if "nominal" not in points or any(set(p) != set(probes) for p in points.values()):
        raise ValueError("each operating point must specify every drive")
    out = dict(op=op, loads=loads, drives=probes, points=points, switch=switch,
               contact_layers=contact_layers)
    if (src/"observations.json").is_file():
        import matrix9
        out["observations"] = matrix9.specification(src/"observations.json", probes)
    return out


def closed_loop(probes, drive, layers, pitch):
    """Resolve through-hole package closure without forcing DC onto one layer."""
    b = probes.pc.board
    legs, contacts = [], []
    area, flux = np.zeros(3), np.zeros(3)
    for net, a, z in drive:
        contacts_on_net = probes.pads[net]
        counts = Counter(k for k,_,_ in contacts_on_net)
        if counts[a] != 1 or counts[z] != 1:
            raise ValueError("missing or ambiguous switching contact")
        pads = [(k if counts[k] == 1 else f"{k}#{i}",g,ll)
                for i,(k,g,ll) in enumerate(contacts_on_net)]
        inj = {a:1., z:-1.}
        sol = cold8.copper_sheet.evaluate(net, b.tracks, b.vias, pads, probes.all_fills.get(net, {}),
            inj, dict(probes.pc.sp.tcu), b.stackup.thickness, dict.fromkeys(probes.layers,0.),
            pitch=pitch, z=probes.z, electrical_only=True, loss_map="closed")
        m = sol["moments"].real
        area += np.cross(m[:,:3], m[:,3:]).sum(axis=0)/2
        flux += m[:,3:].sum(axis=0)
        leg = []
        for t in (a,z):
            ll = next(layers for k,_,layers in pads if k==t)
            layer = layers.get(t, next(iter(ll)) if len(ll)==1 else None)
            if layer not in probes.z or layer not in ll and "*.Cu" not in ll:
                raise ValueError(f"declare the package layer of {t}")
            x = np.asarray(sol["pad_origins_mm"][t])
            y = np.array([*x[:2], probes.z[layer]])
            area += inj[t]*np.cross(y,x)/2
            flux += inj[t]*(x-y)
            leg.append(y)
        contacts.append(leg)
        legs.append(dict(net=net,injection_A=inj,unit_power_W=sol["power"],nodes=sol["nodes"]))
    for (_,a),(b,_) in zip(contacts,contacts[1:]+contacts[:1]):
        area += np.cross(a,b)/2
        flux += b-a
    residual = float(np.linalg.norm(flux))
    if not residual <= 1e-4 or not np.all(np.isfinite(area)):
        raise ArithmeticError("loop failed vector closure")
    return dict(legs=legs, area_mm2=float(np.linalg.norm(area)), area_vector_mm2=area,
                closure_residual_mm=residual, contact_layers=layers)


def circuit(b, cfg):
    """Recognize by net and controller on each actual board, preserving all other sources."""
    op = cfg["op"]
    raw = B.build(b, facts=False, inverting=True)
    cells = [s for s in raw["structures"] if s.get("kind") == "commutation_cell"]
    match = {}
    for net, drive in cfg["drives"].items():
        cold8.validate(cfg["loads"], drive, {}, b)
        found = [s for s in cells if s.get("sw") == net and
                 raw["parts"].get(s.get("controller"), {}).get("ref") == op["controller"]]
        if len(found) != 1:
            raise ValueError(f"no unique cell for {op['controller']} on {net}. Found "
                             f"{[(s['id'], s.get('sw')) for s in cells]}")
        s = found[0]
        if (s.get("class"),s.get("vin"),s.get("vout")) != (op["topology"],op["vin"],op["vout"]):
            raise ValueError("recognized topology or power rails differ from declared converter")
        match[net] = {k: s.get(k) for k in ("id", "class", "topology", "rail", "vin", "vout", "gnd", "sw")}
        match[net]["controller"] = op["controller"]
    return match


def model_board(board, cfg):
    """Resolve explicitly declared electrical evidence only, never change the saved board."""
    b = deepcopy(board)
    op, changes = cfg["op"], []
    role = B.build(b, facts=False, inverting=True)["parts"]
    for fp in b.footprints:
        if role.get(fp.uuid, {}).get("kind") != "diode":
            continue
        pads = [p for p in fp.pads if p.net]
        if len(pads) != 2 or {p.number for p in pads} not in ({"A","C"}, {"A","K"}):
            continue
        for p in pads:
            if not p.pinfunction:
                p.pinfunction = p.number
                changes.append(dict(terminal=fp.ref+"."+p.number, pinfunction=p.pinfunction,
                                    basis="explicit anode and cathode pad identifiers"))
    if "winding" in op:
        w = op["winding"]
        fp, = [f for f in b.footprints if f.ref == w["ref"]]
        sw, = cfg["drives"].keys()
        other = op["vin"] if op["topology"] == "boost" else op["vout"]
        if (role[fp.uuid]["kind"] != "inductor" or not positive(w["H"]) or not w["basis"]
                or {p.net for p in fp.pads if p.net} != {sw, other}):
            raise ValueError("stated winding unsupported by board")
        value = f"{w['H']*1e6:.12g}uH"
        changes.append(dict(ref=fp.ref, original=fp.value, electrical_value=value, basis=w["basis"]))
        fp.value = value
    return b, changes


def plans(cfg, match, separate=False):
    """Combine equal-band edge sweeps only using the unmodified solver's interval API.

    Index 0 is nominal, indices 3 and 4 are the two box vertices when
    n_corners=2. Nuisance part/ambient variables also move at the vertices,
    so use only the nominal point for thermal and whole-board DC diagnostics.
    """
    rows = {n: intent(cfg["op"], match, p, cfg["loads"]) for n,p in cfg["points"].items()}
    single = {n:(v,0) for n,v in rows.items()}
    if separate or len(rows) != 3 or len(match) != 1:
        return single
    node, = match
    sid = match[node]["id"]
    times = sorted((v["cells"][sid]["t_i_s"], n) for n,v in rows.items())
    edges = [t for t, _ in times]
    if (times[1][1] != "nominal" or len(set(edges)) != 3 or
            1 / (math.pi*max(edges)) < observe.F_PATTERN):
        return single
    for f in rows.values():
        f["cells"][sid]["t_i_s"] = edges
    if len({cold8.digest(f) for f in rows.values()}) != 1:
        return {n:(intent(cfg["op"], match, p, cfg["loads"]),0) for n,p in cfg["points"].items()}
    return {n:(rows[n], i) for (_, n),i in zip(times, (3,0,4))}


def intent(op, match, points, loads):
    # Explicit edge-time scenario. The backend has one current commutation time,
    # while t_v is inferred from part Coss. Both are recorded after the solve.
    facts = {"cells": {}, "nets": {
        op["vin"]: {"V_V": op["V_in_V"]},
        op["vout"]: {"V_V": op["V_out_V"], "I_A": op["I_out_A"]}}}
    # Keep the same connector load, source and assumed overall conversion
    # ratio as the frozen DC probes. Never silently use a connector prior.
    inputs = [(pin.rsplit(".", 1)[0], amps) for pin, amps in loads[op["vin"]].items() if amps > 0]
    outputs = [(pin.rsplit(".", 1)[0], -amps) for pin, amps in loads[op["vout"]].items() if amps < 0]
    if len({p for p, _ in inputs}) == 1:
        facts["nets"][op["vin"]].update(source=inputs[0][0], kind="external")
    if not math.isclose(sum(a for _, a in outputs), op["I_out_A"], rel_tol=1e-10):
        raise ValueError("inconsistent mean output current")
    for ref, amps in outputs:
        x = facts.setdefault("parts", {}).setdefault(ref, {"I_A_by_rail": {}})["I_A_by_rail"]
        x[op["vout"]] = x.get(op["vout"], 0.) + amps
    pin = op["V_in_V"] * math.fsum(a for _, a in inputs)
    pout = op["V_out_V"] * op["I_out_A"]
    eta = pout / pin
    if math.isclose(eta, 1., rel_tol=1e-10):
        eta = 1.
    if not 0 < eta <= 1:
        raise ValueError("mean input power below output power")
    vi, vo = op["V_in_V"], op["V_out_V"]
    if len(points) == 1:
        net, c = next(iter(points.items()))
        rails = op.get("rails", {}).get(c["name"])
        if rails:
            vi, vo = rails["V_in_V"], rails["V_out_V"]
            if not positive(vi) or not positive(vo):
                raise ValueError("invalid declared corner rails")
        elif op.get("topology") == "buck" and c["name"] != "nominal":
            # The R9 buck fixtures specify an ideal CCM duty at the operating
            # point. A second output setting can change duty at unchanged Vin.
            vi = c["swing_V"]
            ideal = vi * c["duty"]
            # Multiplication may round a nominal value (12 * .3 vs 3.6).
            # Preserve the supplied physical value for identical edge sweeps.
            if not math.isclose(ideal, vo, rel_tol=4*math.ulp(1.)):
                vo = ideal
        facts["nets"][op["vin"]]["V_V"] = vi
        facts["nets"][op["vout"]]["V_V"] = vo
    for net, c in points.items():
        facts["cells"][match[net]["id"]] = {
            "V_V": c["swing_V"], "I_A": c["current_A"], "f_sw_Hz": c["frequency_Hz"],
            "t_i_s": min(c["rise_s"], c["fall_s"]), "vin": op["vin"], "vout": op["vout"],
            "V_in_V": vi, "V_out_V": vo,
            "I_out_A": op["I_out_A"], "eta": eta}
    return facts


def current_identity(board, facts, loads):
    expected = {p: a for inj in loads.values() for p, a in inj.items()}
    if len(expected) != sum(len(i) for i in loads.values()):
        raise ValueError("terminal assigned to more than one load")
    actual = dc.planned_injections(deepcopy(board), deepcopy(facts), per_net=True)
    if not all(math.isfinite(a) for a in actual.values()):
        raise ArithmeticError("non-finite full DC excitation")
    delta = {p: actual.get(p, 0.) - expected.get(p, 0.) for p in sorted(set(expected) | set(actual))}
    return dict(actual_A=actual, expected_A=expected, delta_A=delta,
                matches=all(math.isclose(expected.get(p, 0.), actual.get(p, 0.),
                                         rel_tol=1e-10, abs_tol=1e-14) for p in delta))


def electrostatics(es, net):
    """Rebuild an entire Maxwell column, including sub-threshold couplings.

    Use the backend's convergence tolerance and verify the residual with a
    fresh operator application. Do not treat the iteration count as proof.
    """
    m = es.m
    idx = np.nonzero(m.lab >= 0)
    lab = m.lab[idx]
    v = (lab == m.nets.index(net)).astype(float)
    if not v.any():
        raise ValueError(f"no electrostatic panels on {net}")
    diag = np.array([es._t00(i) for i in range(es.L)])
    tol = 1e-6
    q, it = es._cg(v, idx, diag, tol, 2000)
    Q = np.zeros(m.lab.shape)
    Q[idx] = q
    residual = float(np.linalg.norm(es.apply(Q)[idx] - v) / np.linalg.norm(v))
    if not math.isfinite(residual) or residual > tol:
        raise ArithmeticError(f"electrostatic residual {residual:g} exceeds requested {tol:g}")
    vals = np.bincount(lab, weights=q, minlength=len(m.nets))
    col = {n: float(vals[i]) for i, n in enumerate(m.nets) if (lab == i).any()}
    C = col[net]
    if not positive(C) or not all(math.isfinite(x) for x in col.values()):
        raise ArithmeticError("invalid Maxwell column")
    # Keep signs. A positive off-diagonal cannot be a physical capacitance.
    return dict(self_F=C, column_F=col, world_F=math.fsum(col.values()),
                positive_offdiag_F=math.fsum(max(x, 0.) for n, x in col.items() if n != net),
                legacy_retained_F=math.fsum(col.values()) +
                    math.fsum(-x for n, x in col.items() if n != net and -x > capacitive.MIN_C),
                driven_panels=int(v.sum()), iterations=it, residual=residual, tolerance=tol)


def terminals(bm, cfg, harmonics=(1,3,5), *, nsub=2, all_nets=False):
    """A second full-backend path imposing the exact terminal probes.

    No lumped component branches. Drive the declared loop legs simultaneously
    so the return can redistribute around neighboring conductors. Assign
    dissipated power using copper islands, not possibly negative AC port work.
    """
    ports = {t:n for n, row in cfg["loads"].items() for t in row}
    for drive in cfg["drives"].values():
        for net, a, b in drive:
            for t in (a,b):
                if ports.setdefault(t, net) != net:
                    raise ValueError("inconsistent terminal net")
    # The DSN sheet and Cartesian checks treat every pad as equipotential,
    # including passive lands not carrying an imposed terminal current. Use
    # that same contact model before comparing the independent EM network.
    contact_nets = set(ports.values())
    for t, pads in sorted(bm.pads.items()):
        if pads and (pads[0][2].net in contact_nets or (all_nets and pads[0][2].net)):
            ports.setdefault(t, pads[0][2].net)
    for t in sorted(ports):
        bm.pad(t)
    net = ES.Network(bm.m)
    op = ES.Operator(net)
    names = {}
    for t, n in ports.items():
        comp = net.comp[net.term_node[t]]
        if names.setdefault(comp, n) != n:
            raise ValueError("joined terminal nets")
    branch_comp = net.comp[net.br_a]

    def solve_at(inj, hz):
        base = net.R
        try:
            if hz:
                net.R = hotloop._skin_R(net, hz, nsub)
            (v, info), = ES.potentials_many(bm.m, [inj], hz, net=net, op=op, light=True,
                                             tol=1e-8, leak=1e-12)
        finally:
            net.R = base
        if info["unbalanced"] or not info["converged"]:
            raise ArithmeticError(f"open or unconverged terminal drive at {hz:g} Hz")
        joule = np.real(info["sys"].zdiag) * np.abs(info["I"])**2
        total = float(joule.sum())
        supplied = math.fsum(v[t].real * i for t,i in inj.items())
        if not positive(total) or not positive(float(supplied)):
            raise ArithmeticError("nonphysical terminal dissipation")
        pieces = np.bincount(branch_comp, weights=joule, minlength=net.ncomp)
        by_net = {n:math.fsum(pieces[k] for k in names if names[k] == n) for n in sorted(set(names.values()))}
        return dict(Hz=hz, watts=total, by_net_W=by_net, port_W=supplied,
                    unconnected_island_W=math.fsum(p for i,p in enumerate(pieces) if i not in names),
                    energy_relative=abs(total-supplied)/total, iters=info["iters"],
                    L_H=ES.stored_inductance(net, op, info["I"]) if hz else None)

    dc_inj = {t:a for inj in cfg["loads"].values() for t,a in inj.items()}
    out = dict(dc=solve_at(dc_inj, 0.), drives={})
    for sw, drive in cfg["drives"].items():
        p = cfg["points"]["nominal"][sw]
        inj = {}
        for _, a, b in drive:
            inj[a] = inj.get(a, 0.) + 1.
            inj[b] = inj.get(b, 0.) - 1.
        hz = p["frequency_Hz"]
        hs = [solve_at(inj, n*hz) for n in harmonics]
        R = [dict(R_mohm=x["watts"]*1e3, f_MHz=x["Hz"]/1e6) for x in hs]
        out["drives"][sw] = dict(injection_A=inj, harmonics=hs, nominal_pulse_W=pulse_loss(p, R))
    return out


def static(path, b, fills, cfg, pitch):
    start = perf_counter()
    b = deepcopy(b)
    b.stackup, _, _ = evaluate.assume_stackup(b)
    bm = BoardMesh(str(path), evaluate.board_window(b), pitch, nsub=2, b=b, fills=fills)
    m = bm.m
    receipt = hashlib.sha256(m.lab.tobytes() + m.cov.tobytes()).hexdigest()
    result = dict(mesh_sha256=receipt, pitch_mm=m.pitch, topology=bm.topology,
                  er=list(b.stackup.er), gaps_mm=list(b.stackup.gaps), nets={})
    for model, area in (("full", False), ("partial", True)):
        try:
            es = capacitive._solver(b, bm, area)
            for net in cfg["drives"]:
                result["nets"].setdefault(net, {})[model] = electrostatics(es, net)
            if area:
                result.update(partial_panels=len(es.delta), unknown_panels=es.unknown)
            if cfg.get("observations"):
                import matrix9
                known = {n:result["nets"][n][model] for n in cfg["drives"]}
                result.setdefault("response", {})[model] = matrix9.evaluate(
                    es, cfg["drives"], cfg["observations"], cfg["points"]["nominal"], known)
        except Exception as exc:
            result[model + "_error"] = repr(exc)
    try:
        result["fixed_terminals"] = terminals(bm, cfg)
    except Exception as exc:
        result["fixed_terminal_error"] = repr(exc)
    return verify.plain(dict(result, seconds=perf_counter() - start))


def solve(path, b, fills, pitch, facts):
    start = perf_counter()
    ev = evaluate.evaluate(str(path), pitch=pitch, cell_pitch=pitch/2, nsub=2, n_corners=2,
                           seed=0, b=deepcopy(b), fills=fills, intent=deepcopy(facts),
                           log=lambda *_: None)
    keys = ("cells", "observations", "total", "ledger", "open_cells", "dc_open_rails",
            "mesh", "notes", "capabilities", "corners", "bands", "seed", "stackup",
            "capacitive", "observers", "pitch", "window", "solver_stats", "hazards",
            "assumptions", "base_passives", "cell_heat", "part_power_W", "harms")
    result = {k: ev[k] for k in keys if k in ev}
    result.update(verified_capabilities=coverage.verified(ev), intent=facts,
                  seconds=perf_counter() - start)
    return verify.plain(result)


def read_board(path):
    b = load(path)
    canonical_order(b)
    return b, fills_of(path)


def pulse_loss(c, samples, n=199):
    """Independent harmonic sum from the R(f) samples of the full solver.

    D is measured between edge midpoints. The derivative of a trapezoid is a
    pair of opposite rectangular pulses. Distinct edge durations are retained.
    Assumes current follows the stated switching edge durations.
    """
    scale = c["frequency_Hz"]
    r = np.asarray([x["R_mohm"]*1e-3 for x in samples])
    f = np.asarray([x["f_MHz"]*1e6 for x in samples])
    if (len(f) < 2 or not np.all(np.isfinite(r) & (r > 0) & np.isfinite(f) & (f > 0))
            or not np.all(np.diff(f) > 0)):
        raise ValueError("missing or non-physical harmonic resistances")
    k = np.arange(1, n+1)
    freq = k * scale
    R = np.exp(np.interp(np.log(freq), np.log(f), np.log(r)))
    R *= np.sqrt(np.maximum(1., freq / f[-1]))
    ramps = (np.sinc(freq * c["rise_s"]) -
             np.sinc(freq * c["fall_s"]) * np.exp(-2j*np.pi*k*c["duty"]))
    rms2 = (np.abs(ramps) * c["current_A"] / (np.pi*k))**2 / 2
    return float(R @ rms2)


def charged(column, c):
    C, swing, f = column["self_F"], c["swing_V"], c["frequency_Hz"]
    dvdt = swing / min(c["rise_s"], c["fall_s"])
    return dict(C_F=C, Q_edge_C=C*swing, peak_displacement_A=C*dvdt,
                hard_cycle_W=C*swing*swing*f, hard_turnon_W=.5*C*swing*swing*f,
                dvdt_V_s=dvdt, induced_A={n: -x*dvdt for n, x in column["column_F"].items() if x < 0})
