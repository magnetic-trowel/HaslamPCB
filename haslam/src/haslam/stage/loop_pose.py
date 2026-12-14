# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional signed copper impedance for comparing congestion-driven poses."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Bank:
    names: tuple
    drives: tuple
    parts: tuple
    signature: tuple


def bank(board, cell, elements, shares):
    """Close each member of a declared bank through the same switch path.

    Each consecutive pair is a copper path. Multi-pin packages need explicit
    signed-path fractions (nonnegative by pin, direction from loop order).
    """
    by = {f.uuid: f for f in board.footprints}
    loop = cell["loop"]
    if len(loop) < 4 or len(loop) % 2 or loop[0][0] != loop[-1][0]:
        raise ValueError("need an ordered capacitor-ended commutation loop")

    def terminal(uid, numbers):
        nums = [numbers] if isinstance(numbers, str) else numbers
        fp = by[uid]
        keys = [fp.ref+"."+n for n in nums]
        weights = [1.] if len(keys) == 1 else [shares[k] for k in keys]
        if not np.isfinite(weights).all() or min(weights) < 0 or abs(sum(weights)-1) > 1e-10:
            raise ValueError("invalid contact fractions")
        result = []
        for n, k, w in zip(nums, keys, weights, strict=True):
            lands = [p for p in fp.pads if p.number == n]
            if (len({p.net for p in lands}) != 1 or any(not p.net or not p.uuid for p in lands)
                    or len({p.uuid for p in lands}) != len(lands)):
                raise ValueError("missing physical terminal")
            result.append((k, lands[0].net, w, tuple(sorted(p.uuid for p in lands))))
        return result

    middle = [terminal(*entry) for entry in loop[1:-1]]
    ends = [terminal(*loop[i])[0][1] for i in (0, -1)]
    ids = sorted(set(cell["caps"]))
    if loop[0][0] not in ids or ends[0] == ends[1]:
        raise ValueError("ambiguous capacitor bank")
    names, drives, parts, signature = [], [], [], []
    for uid in ids:
        fp = by[uid]
        e, = [e for e in elements if e.name == fp.ref and e.kind == "C"]
        names.append(fp.ref)
        parts.append(tuple(e.par[k] for k in ("C", "ESR", "ESL")))
        a, b = [[p for p in fp.pads if p.net == n] for n in ends]
        if len(a) != 1 or len(b) != 1:
            raise ValueError("ambiguous capacitor lands")
        path = [terminal(uid, a[0].number), *middle, terminal(uid, b[0].number)]
        if {e.pa, e.pb} != {path[0][0][0], path[-1][0][0]}:
            raise ValueError("capacitor model mismatch")
        flow = {}
        for start, end in zip(path[::2], path[1::2], strict=True):
            if len({t[1] for t in start+end}) != 1:
                raise ValueError("inconsistent loop nets")
            for side, sign in ((start, 1), (end, -1)):
                for token, net, weight, identity in side:
                    flow[token] = flow.get(token, 0.)+sign*weight
                    signature.append((token, net, sign*weight, identity))
        drives.append(flow)
    return Bank(tuple(names), tuple(drives), tuple(parts), tuple(signature))


def extract(path, board, fills, drives, frequencies, *, pitch, nsub=2, contacts=()):
    """Batch all signed drives on one complete module mesh. SI except pitch (mm)."""
    from haslam.em import solve
    from haslam.em.kicad import BoardMesh
    from haslam.excite.evaluate import board_window
    from haslam.excite.hotloop import _skin_R

    drives = tuple(drives)
    if not drives or not 0 < pitch < np.inf or any(
            not d or not all(np.isfinite(w) for w in d.values()) or abs(sum(d.values())) > 1e-10
            for d in drives):
        raise ValueError("invalid copper drive or pitch")
    mesh = BoardMesh(str(path), board_window(board), pitch, nsub=nsub, b=board, fills=fills)
    for k in sorted(set(contacts).union(k for row in drives for k in row)):
        mesh.pad(k)
    network = solve.Network(mesh.m)
    resistance, op = network.R, None
    for f in frequencies:
        if not 0 < f < np.inf:
            raise ValueError("invalid frequency")
        network.R = _skin_R(network, f, nsub)
        results = solve.potentials_many(mesh.m, drives, f, net=network, op=op, light=True,
                                        leak=0., tol=1e-6)
        network.R = resistance
        columns = []
        for v, info in results:
            if v is None or info["unbalanced"] or not info.get("converged", True):
                raise ValueError("open or unresolved field solve")
            op = info["op"]
            columns.append([sum(w*v[k] for k, w in d.items() if w) for d in drives])
        z = np.asarray(columns).T
        if not np.isfinite(z).all() or not np.allclose(z, z.T, rtol=1e-4, atol=1e-8):
            raise ValueError("nonreciprocal copper")
        yield f, (z+z.T)/2


def response(copper, external, hz):
    """Distribute a unit RMS phasor. Positive Z means voltage drop.

    Copper is a reciprocal, mutually coupled RL matrix per frequency.
    External is the series impedance per branch excluding all copper.
    """
    z = np.asarray(copper, complex)
    ext = np.asarray(external, complex)
    f = np.asarray(hz, float)
    if (ext.ndim != 2 or not ext.size or f.shape != (len(ext),)
            or z.shape != (*ext.shape, ext.shape[1]) or np.any(f <= 0)
            or not all(np.isfinite(x).all() for x in (f, z, ext))
            or np.any(ext.real < 0) or not np.allclose(z, z.swapaxes(1, 2), atol=1e-11)
            or any(np.linalg.eigvalsh(x).min() < -1e-10 for x in (z.real, z.imag))):
        raise ValueError("invalid passive loop basis")
    n = ext.shape[1]
    a = z + ext[:, :, None]*np.eye(n)
    # Solve equal port voltage and KCL together, including at series resonance.
    k = np.empty((len(f), n+1, n+1), complex)
    k[:, :n, :n] = a
    k[:, :n, n] = -1
    k[:, n, :n] = 1
    k[:, n, n] = 0
    if np.any(np.linalg.cond(k) > 1e12):
        raise ValueError("unresolved branch sharing")
    rhs = np.zeros((len(f), n+1, 1))
    rhs[:, -1] = 1.
    result = np.linalg.solve(k, rhs)[..., 0]
    x, volts = result[:, :-1], result[:, -1]
    power = np.einsum('hi,hij,hj->h', x.conj(), z, x)
    external_power = (abs(x)**2*ext).sum(1)
    if (not np.allclose(x.sum(1), 1, atol=1e-10, rtol=1e-9) or
            not np.allclose(power+external_power, volts, atol=1e-10, rtol=1e-8)):
        raise ArithmeticError("loop power or current mismatch")
    return dict(amps=x, impedance=volts, copper_ohm=power.real,
                copper_H=power.imag/(2*np.pi*f), esr_ohm=external_power.real)


def sweep(bank, copper, frequencies, scales, *, impedances):
    """Inject Stage 03 port_moves.impedances. Scale effective C per member."""
    for factors in scales:
        factors = tuple(factors)
        if len(factors) != len(bank.parts) or any(not 0 < a < np.inf for a in factors):
            raise ValueError("invalid capacitance scenario")
        parts = [(r, l, c*a) for (c, r, l), a in zip(bank.parts, factors, strict=True)]
        yield factors, response(copper, impedances(frequencies, parts), frequencies)


def spectrum(bank, copper, hz, scales, *, impedances, pulse=None):
    """Scenario rows. Supply complex RMS phasors for a finite, discrete spectrum."""
    hz = tuple(hz)
    if not hz or any(a >= b for a, b in zip(hz, hz[1:])):
        raise ValueError("need ascending frequencies")
    if pulse is not None:
        pulse = np.asarray(pulse, complex)
        if pulse.shape != (len(hz),) or not np.isfinite(pulse).all():
            raise ValueError("invalid pulse")
    out = {}
    for scenario, r in sweep(bank, copper, hz, scales, impedances=impedances):
        if scenario in out:
            raise ValueError("duplicate scenario")
        values = dict(low_R_ohm=r["copper_ohm"][0], high_R_ohm=r["copper_ohm"][-1],
                      high_L_H=r["copper_H"][-1], high_Z_ohm=abs(r["impedance"][-1]),
                      peak_share=abs(r["amps"]).max())
        if pulse is not None:
            power = abs(pulse)**2
            values.update(copper_W=power@r["copper_ohm"], esr_W=power@r["esr_ohm"],
                          ripple_V=np.linalg.norm(pulse*r["impedance"]),
                          peak_cap_rms_A=np.sqrt(power@abs(r["amps"])**2).max())
        if not np.isfinite(list(values.values())).all():
            raise ArithmeticError("unresolved scenario")
        out[scenario] = values
    if not out:
        raise ValueError("missing scenarios")
    return out


def compare(before, after, *, metrics):
    """Screen paired grids on matched excitation keys. Never pool independent extrema.

    Inputs map pitch in mm to {scenario: metric dictionary}. At each scenario
    compare the fine-grid change to its shift since the previous grid.
    This is a resolution heuristic, not a discretization error bound.
    """
    metrics = tuple(metrics)
    if (len(before) < 2 or before.keys() != after.keys() or not metrics
            or any(not 0 < p < np.inf for p in before)):
        raise ValueError("need matching grids and metrics")
    fine, coarse = sorted(before)[:2]
    keys = before[fine].keys()
    if not keys or any(r.keys() != keys for d in (before, after) for r in d.values()):
        raise ValueError("unmatched excitation")
    summary = {}
    for name in metrics:
        values = np.asarray([[[d[p][k][name] for k in keys] for p in (fine, coarse)]
                             for d in (before, after)], float)
        if (values.ndim != 3 or not np.isfinite(values).all() or np.any(values < 0)):
            raise ValueError("invalid loop metric")
        delta, prior = values[1]-values[0]
        drift = abs(delta-prior)
        summary[name] = dict(worst_delta=float(delta.max()), best_delta=float(delta.min()),
                             max_shift=float(drift.max()), regressed=bool((delta > drift).any()),
                             improved=bool((delta < -drift).all()),
                             unresolved=bool(((abs(delta) <= drift) & (abs(delta)+drift > 0)).any()))
    reason = ("loop regression" if any(r["regressed"] for r in summary.values())
              else "loop unresolved" if any(r["unresolved"] for r in summary.values()) else None)
    return dict(rejection=reason, metrics=summary, verified=False)


def screen(path, cell, shares, *, scales, pitches, frequencies, impedances, pulse=None,
           extra_caps=(), contacts=()):
    """Rebuild a local bank from one native refill and immutable operating cases.

    extra_caps lists explicitly participating capacitor UUIDs on the same rails.
    Same-number lands share an ideal contact in BoardMesh. Pass the same
    contacts (including idle terminals) for local and full bank trials.
    """
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite import models
    from haslam.route.critical_recheck import fills_of

    from haslam.em.kicad import canonical_order
    board = canonical_order(load(str(path)))
    contacts = tuple(sorted(set(contacts)))
    all_lands = tuple(sorted((f.ref, p.number, p.uuid, p.net) for f in board.footprints
                             for p in f.pads if f.ref+"."+p.number in contacts))
    fills = fills_of(str(path))
    brief = build(board)
    structure, = [s for s in brief["structures"] if s["id"] == cell and s["kind"] == "commutation_cell"]
    structure = dict(structure, caps=set(structure["caps"]).union(extra_caps))
    model = models.build(board, brief)
    group = bank(board, structure, model.circuit.elems, shares)
    frequencies = tuple(frequencies)
    scales = tuple(map(tuple, scales))
    pitches = tuple(pitches)
    if len(set(pitches)) < 2 or any(not 0 < p < np.inf for p in pitches) or not frequencies:
        raise ValueError("need distinct pitches and frequencies")
    key = (cell, group.names, group.signature, group.parts, contacts, all_lands, frequencies,
           tuple(pulse) if pulse is not None else None)
    grids = {}
    for p in pitches:
        fields = extract(path, board, fills, group.drives, frequencies, pitch=p, contacts=contacts)
        copper = np.stack([z for _, z in fields])
        grids[p] = spectrum(group, copper, frequencies, scales, impedances=impedances, pulse=pulse)
    return key, grids


def guard(scenarios, metrics):
    """Opt-in stage_feedback.refine callback for fixed paired comparisons.

    Each named scenario evaluates one immutable path to (identity, grids).
    Include every required cell, source, return and impedance scenario.
    """
    metrics = tuple(metrics)
    if not scenarios or not metrics:
        raise ValueError("missing electrical constraints")
    scenarios = dict(scenarios)

    def review(parent, candidate, record):
        checks = record["loop_checks"] = {}
        for name, run in scenarios.items():
            key, before = run(parent)
            updated, after = run(candidate)
            if key != updated:
                return "changed loop basis"
            checks[name] = compare(before, after, metrics=metrics)
        return next((r["rejection"] for r in checks.values() if r["rejection"]), None)
    return review


def drive_basis(drives):
    """Select independent physical drives and a checked reconstruction matrix.

    A rail with N capacitor branches and M switch paths needs at most
    N + M - 1 solves for all N*M loops if every path shares the same bank.
    """
    from scipy.linalg import qr

    drives = tuple(drives)
    keys = sorted({key for d in drives for key in d})
    if not keys:
        raise ValueError("missing physical drives")
    a = np.array([[d.get(k, 0.) for k in keys] for d in drives], float)
    if (not np.isfinite(a).all() or np.any(abs(a.sum(1)) > 1e-11)
            or np.any(abs(a).sum(1) == 0)):
        raise ValueError("invalid drive")
    _, _, order = qr(a.T, pivoting=True, mode="economic")
    ids = order[:np.linalg.matrix_rank(a)]
    if len(ids) == len(drives):
        return drives, np.eye(len(drives))
    transform = np.linalg.lstsq(a[ids].T, a.T, rcond=None)[0].T
    if not np.allclose(transform@a[ids], a, atol=1e-12, rtol=1e-12):
        raise ArithmeticError("lost physical drive")
    return tuple(drives[i] for i in ids), transform


def joint_fields(path, board, fills, banks, frequencies, *, pitch, contacts=()):
    """Same-refill copper operators for independent excitations of multiple cells."""
    banks = tuple(banks)
    drives, transform = drive_basis(d for b in banks for d in b.drives)
    rows = np.split(transform, np.cumsum([len(b.drives) for b in banks])[:-1])
    terminals = set(contacts).union(k for b in banks for d in b.drives for k in d)
    for f, z in extract(path, board, fills, drives, frequencies, pitch=pitch, contacts=terminals):
        yield f, tuple(t@z@t.T for t in rows)
