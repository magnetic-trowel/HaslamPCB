# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional frequency sharing on the chopped port of a closed CCM stage."""
import math
from dataclasses import dataclass
import numpy as np

from . import cycle, cycle_barrels, dc_screen, operating_cases
from haslam.route.critical_physics import via_current
from haslam.route.critical_modules import DT_MAX_K


class _InsufficientHarmonics(ValueError):
    """An omitted mode can still resonate."""


class _MemoryBound(ValueError):
    """The next harmonic level does not fit in the memory available."""


# The band searches start from this many harmonics and double them (the omitted-tail bound falls as 1/(N+1), _solve)
# until the band closes to its tolerance; only the memory available bounds the count (converge_harmonics).
HARMONICS_START = 64
# The source band's numerical tolerance (A): the worst external RMS current is enclosed to 1 mA, three orders below the
# ampere-scale source and capacitor ratings it is compared with.
TOLERANCE_A = 1e-3


def _fits(need, what):
    """Raise _MemoryBound when `need` bytes are over the memory available for `what`."""
    from haslam.physics.memory import refuse_over
    over = refuse_over(need, what)
    if over:
        raise _MemoryBound(over)


def converge_harmonics(search, *, count=HARMONICS_START):
    """(result, resolution) of search(count) with the harmonic count doubled until result["converged"].

    An undamped mode above the last harmonic (_InsufficientHarmonics) also doubles it. Each search reports
    "truncation", its bound on what the omitted harmonics can add; a doubling that does not lower it makes no progress
    and raises ArithmeticError. The next level not fitting in memory stops the refinement at the last level that did
    (resolution state "memory_bound", with the note); none fitting raises. resolution: state converged | memory_bound,
    harmonics, and each level's harmonics and truncation."""
    if type(count) is not int or count < 1:
        raise ValueError("invalid harmonic count")
    last, history = None, []
    while True:
        try:
            result = search(count)
        except _InsufficientHarmonics:
            history.append(dict(harmonics=count, state="undamped_mode_above_last_harmonic"))
            count *= 2
            continue
        except (_MemoryBound, MemoryError) as exc:
            if last is None:
                raise
            history.append(dict(harmonics=count, note=str(exc) or f"{count} harmonics ran out of memory"))
            return last[0], dict(state="memory_bound", harmonics=last[1], history=history)
        history.append(dict(harmonics=count, truncation=result["truncation"]))
        if result["converged"]:
            return result, dict(state="converged", harmonics=count, history=history)
        if last is not None and result["truncation"] >= last[0]["truncation"]:
            raise ArithmeticError(f"harmonic refinement made no progress at {count} harmonics "
                                  f"(omitted-tail bound {result['truncation']:.3g})")
        last = result, count
        count *= 2


def _transfer(export, patterns, ports, nets):
    """One electrical solve per driven column and net. Test reciprocity."""
    from haslam.physics import copper_sheet
    from haslam.route.critical_recheck import RoutedBoard
    from .compound import normalize

    board, fills = export.mesh.board, export.mesh.fills
    routed = RoutedBoard(board, fills, brief={})
    st = board.stackup
    sheets, sections, nodes = {}, [], {}
    for net in nets:
        sites, vias, metal = normalize(routed.pads(net), board.vias, fills.get(net, {}), st.copper)
        drills = {(v.x, v.y): v.drill for v in vias if v.net == net}
        if len(drills) != sum(v.net == net for v in vias):
            raise ValueError("ambiguous stacked via")
        port = next((e["port"] for e in ports if e["net"] == net), None)
        names = {f"{fp.ref}.{pad.number}" for fp, pad, _ in sites}
        columns = []
        for pattern in patterns:
            amps = abs(math.fsum(pattern.get(key, 0.) for key in names))
            contact = None if port is None else dict(port, current_A=amps)
            columns.append(dc_screen.contacts(sites, pattern, contact))
        n = len(columns)
        matrix = np.zeros((n, n))
        spans = {}
        registry = None
        for i, (pads, flow) in enumerate(columns):
            scale = sum(x for x in flow.values() if x > 0)
            if not scale:
                continue
            result = copper_sheet.evaluate(
                net, board.tracks, vias, pads, metal, flow, dict(zip(st.copper, st.cu_thickness)),
                st.thickness, dict.fromkeys(st.copper, 0.), pitch=export.options["sheet_pitch"]/2,
                z=routed.z, electrical_only=True, terminal_model=True)
            if nodes.setdefault(net, result["nodes"]) != result["nodes"]:
                raise ValueError("different active meshes")
            voltage = dict(result["terminal_V"])
            for j, (_, other) in enumerate(columns):
                if any(k not in voltage and v for k, v in other.items()):
                    raise ValueError("disconnected supply terminals")
                matrix[i, j] = scale*math.fsum(voltage[k]*v for k, v in other.items() if v)
            if not math.isclose(matrix[i, i], scale**2*result["power"], rel_tol=1e-6, abs_tol=1e-12):
                raise ArithmeticError("terminal power mismatch")
            keys = set()
            for x, y, start, end, amp in result["dc_sections"]:
                key = x, y, start, end
                keys.add(key)
                spans.setdefault(key, [0.]*n)[i] = scale*amp
            if registry is not None and keys != registry:
                raise ValueError("inconsistent span registry")
            registry = keys
        if registry is None or set(drills) != {key[:2] for key in spans}:
            raise ValueError("incomplete via coverage")
        # Relative to the matrix norm. Tiny cross terms have no useful
        # elementwise relative accuracy when references differ.
        if np.linalg.norm(matrix-matrix.T) > 1e-6*np.linalg.norm(matrix):
            raise ArithmeticError("nonreciprocal terminal solve")
        sheets[net] = passive((matrix+matrix.T)/2, n).tolist()
        for (x, y, start, end), values in sorted(spans.items()):
            sections.append(dict(net=net, x_mm=x, y_mm=y, start=start, end=end,
                                 capacity_A=via_current(drills[x, y], dT=DT_MAX_K), response=values))
    return sheets, sections, nodes


def passive(matrix, n):
    if np.iscomplexobj(matrix):
        raise ValueError("real matrix required")
    a = np.asarray(matrix, dtype=float)
    if (a.shape != (n, n) or not np.isfinite(a).all()
            or not np.allclose(a, a.T, atol=1e-16, rtol=1e-10)
            or np.linalg.eigvalsh(a)[0] < -1e-9*np.linalg.norm(a)):
        raise ValueError("invalid passive matrix")
    return (a + a.T)/2


def extract(export, *, extra=()):
    """Build reusable response for winding, external port and local capacitors.

    Each extra is an explicitly verified (rail pad, return pad) pair.
    Use only the chopped rail and its shared return. Preserve all loads
    on the return, including the winding-side triangular component.
    """
    board, fills = export.mesh.board, export.mesh.fills
    if (export._signature() != export._stamp
            or operating_cases.stamp(board, fills) != export.mesh._stamp):
        raise ValueError("changed host")
    buck = export.cell["class"] == "buck"
    rail = export.cell["vin" if buck else "vout"]
    ground = export.cell["gnd"]
    pins = {}
    for f in board.footprints:
        for p in f.pads:
            pins.setdefault(f"{f.ref}.{p.number}", []).append((f.uuid, p.net))

    def restrict(flow):
        return {k: v for k, v in flow.items() if v and pins[k][0][1] in (rail, ground)}

    isolated = export.ports is not None
    flows = cycle.paths(board, export.cell) if isolated else (export.a, export.b, export.c)
    patterns = [restrict(p) for p in flows]
    ports = [e for e in export.ports or () if e["net"] in (rail, ground)]
    used = set().union(*patterns)
    sign = 1 if buck else -1
    for positive, negative in extra:
        if (positive in used or negative in used or len(pins.get(positive, [])) != 1
                or len(pins.get(negative, [])) != 1
                or pins[positive][0][0] != pins[negative][0][0]
                or pins[positive][0][1] != rail or pins[negative][0][1] != ground):
            raise ValueError("unverified additional pair")
        external = {} if isolated else export.terminals["feed" if buck else "load"]
        core = {k: v for k, v in patterns[1].items() if k not in external}
        patterns.append(core | {positive: sign, negative: -sign})
        used.update((positive, negative))
    if any(len(pins[k]) != 1 for k in used):
        raise ValueError("ambiguous supply contact")

    sheets, sections, nodes = _transfer(export, patterns, ports, (rail, ground))
    ids = {f"{f.ref}.{p.number}": p.uuid for f in board.footprints for p in f.pads
           if p.net == rail and len(pins[f"{f.ref}.{p.number}"]) == 1}
    # A loop detector can select a small bypass despite larger capacitors
    # on the same rails. Never silently assume their effective impedances.
    omitted = sorted(f.ref for f in board.footprints
                     if f.uuid in export.cell.get("caps", ())
                     and {rail, ground} <= {p.net for p in f.pads}
                     and all(f"{f.ref}.{p.number}" not in used for p in f.pads))
    return dict(omitted_cell_caps=omitted, rail_ids=ids, buck=buck, rail=rail, ground=ground,
                sheets=sheets, sections=sections, active_nodes=nodes,
                requested_pitch_mm=export.options["sheet_pitch"]/2,
                patterns=patterns, isolated=isolated, exits=operating_cases.stamp(ports).hex(),
                host=export._stamp.hex(), mesh=export.mesh._stamp.hex())


def _solve(model, *, winding_A, port_A, ripple_pp_A, frequency_Hz,
           resistance_ohm, inductance_H, capacitance_F, count=128):
    """Solve the RLC split and bound uncomputed harmonics within this model.

    Resistance excludes the extracted copper. Inductance includes the loop
    geometry and external parts. Both matrices use the pattern order
    [winding, external chopped port, local, ...]. Capacitors only on locals.
    """
    n = len(model["patterns"])
    # the batched solve's complex (count, n, n) arrays: impedance, loop rows, the solve and its currents
    _fits(count*4*16*n*n, f"the harmonic solve at {count} harmonics")
    if (n < 3 or not 0 < port_A < winding_A < math.inf
            or not 0 < frequency_Hz < math.inf or type(model["buck"]) is not bool):
        raise ValueError("invalid closed operating point")
    caps = np.asarray(capacitance_F, float)
    if caps.shape != (n-2,) or not np.all(np.isfinite(caps) & (caps > 0)):
        raise ValueError("need effective capacitance for each bypass")
    sheets = {k: passive(v, n) for k, v in model["sheets"].items()}
    if len(sheets) != 2 or set(sheets) != {model["rail"], model["ground"]}:
        raise ValueError("missing chopped rail or return")
    r = passive(resistance_ohm, n) + sum(sheets.values())
    l = passive(inductance_H, n)
    c = np.diag(np.r_[0., 0., 1/caps])
    # B applies both excitations with no bypass. Each D column transfers
    # one ampere from the external port to one local loop.
    b = np.eye(n)[:, :2]
    d = np.eye(n)[:, 2:] - b[:, 1:2]
    if np.linalg.eigvalsh(d.T @ r @ d)[0] <= 0:
        raise ValueError("undamped circulating mode")
    k = port_A/winding_A
    u, v = cycle_barrels.coefficients(winding_A, k, ripple_pp_A, model["buck"], count)
    excitation = np.column_stack([u, v])
    base = excitation @ b.T
    w = (2*math.pi*frequency_Hz*np.arange(1, count+1))[:, None, None]
    z = r + 1j*(w*l - c/w)
    loop = d.T @ z
    local = np.linalg.solve(loop @ d, -loop @ base[:, :, None])
    current = base + local[:, :, 0] @ d.T
    if (not np.isfinite(current).all()
            or np.max(np.abs(loop @ current[:, :, None])) > 1e-8):
        raise ArithmeticError("KVL residual")

    # Complete the tail with its high-frequency split and enclose the
    # remainder using the coercivity of the projected reactance.
    w0 = 2*math.pi*frequency_Hz*(count+1)
    gap = np.linalg.eigvalsh(d.T @ (l-c/w0**2) @ d)[0]
    if gap <= 0:
        raise _InsufficientHarmonics("increase count beyond the last undamped resonance")
    high = b - d @ np.linalg.solve(d.T @ l @ d, d.T @ l @ b)
    variance = ripple_pp_A**2/12
    full = np.array([[variance, k*variance],
                     [k*variance, k*(1-k)*winding_A**2+k*variance]])
    residual = full - (excitation.conj().T @ excitation).real
    vals, vec = np.linalg.eigh(residual)
    if vals.min() < -1e-10*max(1., np.trace(full)):
        raise ArithmeticError("negative residual energy")
    root = vec*np.sqrt(np.maximum(vals, 0.))
    # Frobenius norms include the actual residual covariance. The terms
    # are real linear forms on complex phasors, so imaginary covariance
    # does not enter the sum of squared magnitudes.
    tail = high @ root
    error = (np.linalg.norm(d.T @ r @ tail)/w0 +
             np.linalg.norm(d.T @ c @ tail)/w0**2)/gap
    dc = b @ [winding_A, port_A]
    known = np.outer(dc, dc) + (current.conj().T @ current).real

    # At omitted harmonics write the circulating impedance divided by
    # j omega as M - j N. The real part of its inverse is
    # inv(M + N inv(M) N). Bound that matrix from both sides.
    m0 = d.T @ (l-c/w0**2) @ d
    n0 = d.T @ r @ d / w0
    h = d[1]
    lower = h @ np.linalg.solve(d.T @ l @ d + n0 @ np.linalg.solve(m0, n0), h)
    upper = h @ np.linalg.solve(m0, h)
    return _Solution(model, count, sheets, d, known, tail, error, loop, w, current,
                     port_A, lower, upper)


def replay(model, **case):
    """Pointwise RMS and reference loss intervals for one sensitivity case."""
    return _solve(model, **case).point()


@dataclass
class _Solution:
    model: dict
    count: int
    sheets: dict
    d: np.ndarray
    known: np.ndarray
    tail: np.ndarray
    error: float
    loop: np.ndarray
    w: np.ndarray
    current: np.ndarray
    port: float
    lower: float
    upper: float

    def point(self):
        model, n, count, sheets = self.model, len(self.d), self.count, self.sheets
        d, known, tail, error = self.d, self.known, self.tail, self.error

        def interval(transform):
            a = np.atleast_2d(transform)
            if a.shape[1] != n or not np.isfinite(a).all():
                raise ValueError("bad observation")
            fixed = np.sum((a @ known)*a)
            mid = np.linalg.norm(a @ tail)
            spread = np.linalg.norm(a @ d, 2)*error
            return [float(math.sqrt(max(0., fixed)+x*x)) for x in
                    (max(0., mid-spread), mid+spread)]

        watts = {}
        for net, sheet in sheets.items():
            eig, q = np.linalg.eigh(sheet)
            watts[net] = [x*x for x in interval(np.sqrt(np.maximum(eig, 0.))[:, None]*q.T)]
        sections = []
        for s in model["sections"]:
            limit = s["capacity_A"]
            if not 0 < limit < math.inf:
                raise ValueError("invalid barrel rating")
            if np.shape(s["response"]) != (n,):
                raise ValueError("invalid span response")
            bounds = interval(s["response"])
            sections.append(dict(s, rms_A=bounds, utilization=[x/limit for x in bounds]))
        peak = [max((s["utilization"][i] for s in sections), default=0.) for i in (0, 1)]
        state = ("no_sections" if not sections else "over_limit" if peak[0] > 1 else
                 "unresolved" if peak[1] > 1 else "screened")
        return dict(state=state, verified=False, sections=sections, peak_utilization=peak,
                    omitted_cell_caps=model.get("omitted_cell_caps"),
                    rms_A=[interval(row) for row in np.eye(n)], reference_W=watts,
                    harmonics=count, tail_error_A=float(error),
                    scope="fixed waveform, chopped rail and return, linear RLC sensitivity")


def source_band(model, *, additional_H, tolerance_A=TOLERANCE_A, **case):
    """Enclose worst external RMS as series inductance increases by 0..additional_H.

    One batched solve plus a rank-one update per harmonic. The original
    inductance matrix includes the lower endpoint. All other inputs fixed.
    The interval reflects harmonic and search truncation, not model error.
    The band is bisected until every interval that can still hold the
    maximum resolves its own bound to tolerance_A/2 (the bound tends to the
    point value as an interval shrinks); what remains open is the omitted
    harmonics' share ("truncation"), which converge_harmonics closes.
    """
    import heapq
    if not 0 <= additional_H < math.inf or not 0 < tolerance_A < math.inf:
        raise ValueError("invalid band")
    s = _solve(model, **case)
    # x(t) = x(0)/(1 + t j w e' D inv(D' Z D) D' e)
    h = s.d[1]
    gain = 1j*s.w[:, 0, 0]*(np.linalg.solve(s.loop @ s.d, h[:, None])[:, :, 0] @ h)
    if not np.isfinite(gain).all():
        raise ArithmeticError("singular loop")
    power = np.abs(s.current[:, 1])**2
    vertex = np.divide(-gain.real, abs(gain)**2, out=np.zeros_like(power), where=abs(gain) > 0)
    # Above the last resonance Im(inv(D'ZD)) is negative semidefinite,
    # so each omitted source magnitude is non-increasing with added L.
    center = np.linalg.norm(s.tail[1])
    spread = np.linalg.norm(h)*s.error
    omitted = (center+spread)**2
    minimum = max(0., center-spread)**2

    def rms(t, remainder=0.):
        return math.sqrt(s.port**2 + np.sum(power/abs(1+t*gain)**2) + remainder)

    def witness(t):
        return rms(t, minimum/(1+t*s.upper)**2), t

    queue, settled = [], []
    best = max(witness(t) for t in (0., additional_H))

    def insert(a, b):
        nonlocal best
        peaks = np.clip(vertex, a, b)
        best = max(best, witness((a+b)/2))
        tail = omitted/(1+a*s.lower)**2
        upper = rms(peaks, tail)
        # the interval's own resolution: its bound less the largest point value with the same tail
        spread = upper - max(rms(t, tail) for t in (a, (a+b)/2, b))
        heapq.heappush(queue, (-upper, a, b, spread))

    insert(0., additional_H)
    while queue and -queue[0][0] > best[0]+tolerance_A:
        item = heapq.heappop(queue)
        _, a, b, spread = item
        if spread <= tolerance_A/2:
            settled.append(item)
            continue
        mid = (a+b)/2
        if mid == a or mid == b:
            raise ArithmeticError(f"source band search made no progress: an interval at float resolution "
                                  f"still spans {spread:.3g} A")
        insert(a, mid)
        insert(mid, b)
    hi = max([-x[0] for x in queue + settled] + [best[0]])
    return dict(worst_rms_A=[best[0], hi], witness_added_H=best[1],
                omitted_cell_caps=model.get("omitted_cell_caps"),
                intervals=len(queue)+len(settled), converged=hi-best[0] <= tolerance_A,
                truncation=float(omitted-minimum), omitted_upper_A2=float(omitted), verified=False)


def envelope(model, scenarios, *, tolerance_A=TOLERANCE_A, count=HARMONICS_START):
    """Report controlling source RMS by evidence class without granting clearance.

    scenarios maps stable names to category, evidence, additional_H and
    case (replay inputs without count). Optional source_limit_A applies
    only to external RMS. A witness is a point, never a bound on other
    observables across the band.
    """
    if not scenarios or type(count) is not int or count < 1:
        raise ValueError("empty scenarios or invalid harmonic count")
    rows = []
    for name, request in scenarios.items():
        category = request.get("category")
        evidence = request.get("evidence")
        if (not isinstance(name, str) or not name.strip() or category not in ("required", "probe")
                or not isinstance(evidence, str) or not evidence.strip()):
            raise ValueError("unlabeled operating case")
        row = dict(name=name, category=category, evidence=evidence)
        rows.append(row)
        try:
            limit = request.get("source_limit_A")
            if limit is not None and not 0 < limit < math.inf:
                raise ValueError("invalid source limit")
            inputs = request["case"]
            result, resolution = converge_harmonics(
                lambda n: source_band(model, additional_H=request["additional_H"],
                                      tolerance_A=tolerance_A, count=n, **inputs), count=count)
            lo, hi = result["worst_rms_A"]
            l = np.array(inputs["inductance_H"], dtype=float, copy=True)
            l[1, 1] += result["witness_added_H"]
            witness = replay(model, **(inputs | {"inductance_H": l}), count=resolution["harmonics"])
            if witness["rms_A"][1][1] + 1e-9 < lo:
                raise ArithmeticError("inconsistent source witness")
            row.update(result, harmonics=resolution["harmonics"], resolution=resolution, source_limit_A=limit,
                       state=("unknown_limit" if limit is None else "over_limit" if lo > limit
                              else "unresolved" if hi > limit else "within_source_limit"),
                       witness_section_state=witness["state"],
                       witness_peak_utilization=witness["peak_utilization"],
                       witness_reference_W=witness["reference_W"])
        except (ArithmeticError, ValueError, KeyError, TypeError, np.linalg.LinAlgError) as exc:
            row.update(state="unsupported", reason=str(exc))

    groups = {}
    for category in ("required", "probe"):
        subset = [r for r in rows if r["category"] == category]
        if not subset:
            groups[category] = dict(state="absent")
            continue
        if any("worst_rms_A" not in r for r in subset):
            groups[category] = dict(state="incomplete")
            continue
        peak = [max(r["worst_rms_A"][i] for r in subset) for i in (0, 1)]
        groups[category] = dict(state="partial_bank" if model.get("omitted_cell_caps") else "bounded",
                                worst_rms_A=peak,
                                contenders=[r["name"] for r in subset if r["worst_rms_A"][1] >= peak[0]])
    return dict(verified=False, groups=groups, cases=rows,
                omitted_cell_caps=model.get("omitted_cell_caps"),
                scope="external RMS only, witness checks on chopped rail and shared return")


def mesh_comparison(control, refined):
    """Check sampling of one unchanged mesh input. Counts cannot prove convergence."""
    for k in ("mesh", "patterns", "isolated", "rail", "ground", "buck", "rail_ids"):
        if control[k] != refined[k]:
            raise ValueError("unmatched mesh inputs")
    if any(control.get(k) != refined.get(k) for k in ("finite_contact_rail", "contact_stamp", "exits")):
        raise ValueError("different contact formulations")
    if not 0 < refined["requested_pitch_mm"] < control["requested_pitch_mm"]:
        raise ValueError("expected finer pitch request")
    nets = [control["rail"], control["ground"]]
    counts = {k: [m["active_nodes"][k] for m in (control, refined)] for k in nets}
    stalled = [k for k, (a, b) in counts.items() if b <= a]
    return dict(state="no_node_growth" if stalled else "more_nodes",
                stalled=stalled, nodes=counts, verified=False)
