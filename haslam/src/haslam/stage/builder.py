# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared opt-in proposal and comparison path for power-stage synthesis."""
from dataclasses import asdict, is_dataclass


def interleave(streams):
    """A failed specialist must not suppress other independent proposals."""
    def attempt(stream):
        try:
            yield from stream()
        except (ValueError, ArithmeticError, RuntimeError, OSError, LookupError) as exc:
            yield ("planning", (), 1., {"failure": f"{type(exc).__name__}: {exc}"})

    active = [attempt(stream) for stream in streams]
    while active:
        for stream in active.copy():
            try:
                yield next(stream)
            except StopIteration:
                active.remove(stream)


def record_edits(edits):
    """Convert placements only after search so retries still use typed poses."""
    result = []
    for kind, nets, factor, request in edits:
        if request and is_dataclass(request.get("proposal")):
            request = dict(request, proposal=asdict(request["proposal"]))
        result.append((kind, nets, factor, request))
    return tuple(result)


def band_peak(r, l, series, grid):
    """Single port, coupled copper, frozen RL. Search sampled brackets only."""
    import numpy as np
    from scipy.linalg import eigvals, eigvalsh
    from scipy.optimize import minimize_scalar
    from . import loop_pose, port_moves, impedance_search

    grid = np.unique(grid)
    if len(grid) < 2:
        raise ValueError("need a frequency interval")
    seed = impedance_search.with_modes(grid, series)
    n = len(series)
    if any(np.shape(a) != (n, n) for a in (r, l)):
        raise ValueError("unmatched source and capacitors")
    d = np.eye(n)[:, 1:] - np.eye(n)[:, :1]
    rm = d.T @ (r + np.diag([a for a, _, _ in series])) @ d
    lm = d.T @ (l + np.diag([a for _, a, _ in series])) @ d
    k = np.diag([1/c for _, _, c in series[1:]])
    omega = np.sqrt(eigvalsh(k, lm))
    # Scale time near the fastest mode before linearizing Ls²+Rs+K.
    w = omega[-1]
    eye = np.eye(n-1)
    roots = eigvals(np.block([[0*eye, eye],
                              [-np.linalg.solve(lm, k)/w**2, -np.linalg.solve(lm, rm)/w]]))*w
    extra = np.r_[omega, abs(roots), abs(roots.imag)]/(2*np.pi)
    points = np.unique(np.r_[seed, extra[(extra >= grid[0]) & (extra <= grid[-1])]])
    points = points[np.r_[True, np.diff(np.log(points)) > 1e-10]]
    points = np.unique(np.r_[points, grid[-1]])

    def magnitude(f):
        z = r + 2j*np.pi*f[:, None, None]*l
        return abs(loop_pose.response(z, port_moves.impedances(f, series), f)["impedance"])

    y = magnitude(points)
    best = int(y.argmax())
    peak, freq = y[best], points[best]
    for i in range(1, len(y)-1):
        if y[i] >= max(y[i-1], y[i+1]):
            opt = minimize_scalar(lambda x: -magnitude(np.array([x]))[0], method="bounded",
                                  bounds=(points[i-1], points[i+1]))
            if not opt.success:
                raise ArithmeticError("unresolved impedance maximum")
            if -opt.fun > peak:
                peak, freq = -opt.fun, opt.x
    return float(peak), float(freq)


def operating_case(copper_r, copper_l, series, grid, *, buck, edge_s, **case):
    """Pulse-only source at switch. No winding, host or package copper inferred.

    Copper matrices are capacitor loops in series order excluding the source.
    Place their combined loss in a single sheet for the voltage calculation
    only. Never use this allocation for thermal deposition.
    """
    import numpy as np
    from . import cycle_voltage
    n = len(series)
    if any(np.shape(m) != (n-1, n-1) for m in (copper_r, copper_l)):
        raise ValueError("unmatched copper loops")
    r, l = [np.pad(m, ((1, 0), (1, 0))) for m in (copper_r, copper_l)]
    peak, hz = band_peak(r, l, series, grid)
    pad = lambda m: np.pad(m, ((1, 0), (1, 0)))
    model = dict(patterns=[None]*(n+1), buck=buck, rail="loop", ground="included",
                 sheets={"loop": pad(r), "included": np.zeros((n+1, n+1))})
    bounds = cycle_voltage.ripple(
        model, edge_s=edge_s, resistance_ohm=pad(np.diag([a for a, _, _ in series])),
        inductance_H=pad(l+np.diag([a for _, a, _ in series])),
        capacitance_F=[c for _, _, c in series[1:]], **case)["vpp_V"]
    return dict(peak_ohm=peak, witness_Hz=hz, vpp_lower_V=bounds[0], vpp_V=bounds[1])


def evaluate_bank(path, *, cell, shares, sources, scales, pitches, frequencies,
                  grid, operating, contacts=(), extra_caps=()):
    """Fresh native refill. Keep each extraction frequency as its own RL model."""
    import numpy as np
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.em.kicad import BoardMesh, canonical_order
    from haslam.excite import models
    from haslam.excite.evaluate import board_window
    from haslam.route.critical_recheck import fills_of
    from . import loop_pose, copper_shield, port_moves

    board = canonical_order(load(str(path)))
    brief = build(board)
    structure, = [s for s in brief["structures"] if s["kind"] == "commutation_cell"
                  and s["id"] == cell]
    bank = loop_pose.bank(board, dict(structure, caps=set(structure["caps"]).union(extra_caps)),
                          models.build(board, brief).circuit.elems, shares)
    labels = sorted(set(contacts).union(*bank.drives))
    identity = tuple(sorted((f.ref, p.number, p.uuid, p.net) for f in board.footprints
                            for p in f.pads if f.ref+"."+p.number in labels))
    fills = fills_of(str(path))
    results = {}
    if (len(set(pitches)) < 2 or not all(0 < p < np.inf for p in pitches)
            or not all(len(x) for x in (sources, scales, frequencies))):
        raise ValueError("incomplete comparison")
    for pitch in pitches:
        mesh = BoardMesh(str(path), board_window(board), pitch, nsub=2, b=board, fills=fills)
        for label in labels:
            mesh.pad(label)
        rows = results[pitch] = {}
        for freq in frequencies:
            r, l = copper_shield.port_rl(mesh.m, bank.drives, frequency_Hz=freq)
            for scale in scales:
                caps = [(esr, esl, c*x) for (c, esr, esl), x in zip(bank.parts, scale, strict=True)]
                for rs, ls in sources:
                    series = [(rs, ls, None), *caps]
                    row = operating_case(r, l, series, grid, **operating)
                    z = r + 2j*np.pi*freq*l
                    response = loop_pose.response(z[None], port_moves.impedances([freq], caps), [freq])
                    row.update(loop_R_ohm=float(response["copper_ohm"][0]),
                               loop_L_H=float(response["copper_H"][0]),
                               cap_share=float(abs(response["amps"]).max()))
                    rows[freq, tuple(scale), rs, ls] = row
    return (cell, bank.names, bank.signature, bank.parts, identity), results


METRICS = ("loop_R_ohm", "loop_L_H", "cap_share", "peak_ohm", "vpp_V")


def comparison(before, after, allowances):
    """Conservative engineering screen, never an accuracy certificate."""
    import math
    from .loop_pose import compare
    if set(allowances) != set(METRICS) or any(not 0 <= v < math.inf for v in allowances.values()):
        raise ValueError("declare every absolute allowance in SI units")
    summary = compare(before, after, metrics=METRICS)
    fine, coarse = sorted(before)[:2]
    for metric, info in summary["metrics"].items():
        upper = []
        for key in before[fine]:
            def delta(pitch):
                return after[pitch][key][metric]-before[pitch][key][metric]
            shift = abs(delta(fine)-delta(coarse))
            margin = 0.
            if metric == "vpp_V":
                for table in (before, after):
                    for pitch in (fine, coarse):
                        row = table[pitch][key]
                        if not 0 <= row["vpp_lower_V"] <= row[metric]:
                            raise ValueError("invalid ripple interval")
                        margin += row[metric]-row["vpp_lower_V"]
            upper.append(delta(fine)+shift+margin)
        info.update(screen_delta=max(upper), allowance=allowances[metric])
    failed = [m for m, v in summary["metrics"].items() if v["screen_delta"] > allowances[m]]
    summary["raw_rejection"] = summary["rejection"]
    summary["rejection"] = "outside allowance: "+", ".join(failed) if failed else None
    return summary


def electrical_guard(scenarios, allowances):
    """Memoize only within one run over immutable native stage snapshots."""
    from copy import deepcopy
    from hashlib import sha256
    from pathlib import Path
    scenarios = deepcopy(scenarios)
    allowances = dict(allowances)
    if not scenarios:
        raise ValueError("missing operating cases")
    cache = {}

    def screen(name, path):
        path = Path(path).resolve()
        key = name, path, sha256(path.read_bytes()).digest()
        if key not in cache:
            cache[key] = evaluate_bank(path, **scenarios[name])
        return cache[key]

    def review(parent, trial, record):
        checks = record["coupled"] = {}
        for name in scenarios:
            key, before = screen(name, parent)
            other, after = screen(name, trial)
            if key != other:
                return "changed loop identity"
            checks[name] = comparison(before, after, allowances)
        return next((v["rejection"] for v in checks.values() if v["rejection"]), None)
    return review


def shared_field(mesh, banks, frequency_Hz):
    """Keep all switch spans when adapting multi-device loops to Stage 03.

    A rectangular incidence table is required. The solver uses path labels
    only for topology. Extract every physical span, including switch copper.
    """
    import numpy as np
    from . import loop_matrix, loop_pose, copper_shield

    drives, patterns = shared_paths(banks)
    basis, transform = loop_pose.drive_basis(drives)
    r, l = copper_shield.port_rl(mesh, basis, frequency_Hz=frequency_Hz)
    return loop_matrix.LoopMatrix(patterns, frequency_Hz, transform @ r @ transform.T,
                                  transform @ l @ transform.T, len(basis))


def shared_paths(banks):
    import numpy as np
    if not banks or not banks[0].names:
        raise ValueError("empty shared bank")
    names = banks[0].names
    if len(set(names)) != len(names) or any(
            b.names != names or b.parts != banks[0].parts or len(b.drives) != len(names)
            for b in banks):
        raise ValueError("inconsistent shared components")
    drives = [row for bank in banks for row in bank.drives]
    keys = sorted(set().union(*drives))
    incidence = np.array([[row.get(k, 0.) for k in keys] for row in drives])
    table = incidence.reshape(len(banks), len(names), -1)
    if (not np.allclose(table-table[:, :1], table[:1]-table[:1, :1], rtol=0., atol=1e-12)
            or np.linalg.matrix_rank(incidence) != len(names)+len(banks)-1):
        raise ValueError("nonseparable sources or repeated sink")
    # Abstract graph keys, never physical terminal labels for supply_H.
    patterns = tuple(((("bank", name), ("load", i)), (("return", i), ("cap", name)))
                     for i in range(len(banks)) for name in names)
    return drives, patterns


def phase_envelope(field, series, rms_A):
    """Exact per-branch maximum over independent phases at a single frequency."""
    import numpy as np
    from .loop_matrix import simultaneous
    currents = np.asarray(rms_A)
    if (currents.ndim != 1 or np.iscomplexobj(currents) or not currents.size
            or not np.isfinite(currents).all() or min(currents) < 0):
        raise ValueError("need nonnegative RMS magnitudes")
    transfer = np.column_stack([simultaneous(field, series, x)["branch_A"]
                                for x in np.diag(currents)])
    witness = np.exp(-1j*np.angle(transfer))
    worst = abs(transfer).sum(axis=1)
    for j, phases in enumerate(witness):
        result = simultaneous(field, series, currents*phases)
        if not np.isclose(abs(result["branch_A"][j]), worst[j], rtol=1e-8, atol=1e-10):
            raise ArithmeticError("phase witness mismatch")
    return dict(worst_A=worst, independent_A=np.linalg.norm(transfer, axis=1),
                witness_rad=np.angle(witness))


def host_replay(replay, required):
    """Adapt a one-module full-host router and its per-case audit to exploration.

    replay(pair) must actually place this pair and return the host report and
    mapping of scenario names to host_feeds.rank inputs from the final refill.
    """
    from .host_feeds import check_host, rank
    required = frozenset(required)
    if not required:
        raise ValueError("empty host envelope")

    def check(pair, record):
        record["retained"] = False
        report, cases = replay(pair)
        unknown = check_host(report, [pair[0]])
        if unknown:
            return "unresolved host current"
        if set(cases) != required:
            return "changed host case coverage"
        scores = record["scores"] = {}
        for name in sorted(required):
            scores[name] = rank(cases[name])
            if scores[name] is None:
                return "failed host load or cooling"
        record["retained"] = True
        return None
    return check
