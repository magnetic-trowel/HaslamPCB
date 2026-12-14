# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in full-board rejection screen. Ideal exposed terminals on actual fills."""
from dataclasses import dataclass
from inspect import signature

import numpy as np

from haslam.physics import copper_sheet
from haslam.route.critical_physics import via_current
from haslam.route.critical_recheck import RoutedBoard
from .port_moves import _check, solve


@dataclass(frozen=True)
class Ports:
    net: str
    pairs: tuple
    terminals: tuple
    matrix: np.ndarray
    spans: tuple
    signed: np.ndarray
    limits: np.ndarray
    nodes: int
    pitch: float
    exact_pitch: bool = False
    extraction: str = "unspecified"


def _retry(matrix, powers, signed, pairs, sample):
    """Recover small reciprocity failures using two independent power identities."""
    if not np.allclose(matrix, matrix.T, rtol=1e-7, atol=1e-10):
        raise ArithmeticError("large terminal reciprocity error")
    result = np.diag(np.asarray(powers, float))
    for i, (p, q) in enumerate(pairs):
        for j, (u, v) in enumerate(pairs[:i]):
            values = []
            for sign in (-1., 1.):
                flow = {p: 1., q: -1.}
                flow[u] = flow.get(u, 0.) + sign
                flow[v] = flow.get(v, 0.) - sign
                power, measured, _ = sample({k: x for k, x in flow.items() if x})
                expected = signed[i] + sign*signed[j]
                if (measured.shape != expected.shape or not np.isfinite(power) or power < 0
                        or not np.allclose(measured, expected, atol=1e-7, rtol=1e-7)):
                    raise ArithmeticError("retry failed section or power check")
                values.append(sign*.5*(power-powers[i]-powers[j]))
            mutual = sum(values)/2
            if not np.allclose([*values, matrix[i, j], matrix[j, i]], mutual,
                               atol=1e-10, rtol=1e-7):
                raise ArithmeticError("retry failed polarization check")
            result[i, j] = result[j, i] = mutual
    return _check(result)


def extract(board, fills, net, pairs, *, pitch, floating=(), rise=10.,
            exact_pitch=False, retry=False, diagnostics=None):
    """Recover an ideal DC operator by polarization on a fixed copper mesh.

    pairs are ordered (source pad UUID, sink pad UUID). Named terminals are
    equipotential even in columns where undriven. Other single-layer lands
    are passive foil only. Plated pads are ideal layer ties. This hypothesis
    is inappropriate if an omitted package bonds distinct terminals.
    exact_pitch requires a solver that refuses silent mesh coarsening.
    retry allows small native reciprocity failures to be independently
    polarized and checked against the signed sections on the same grid.
    """
    if (not net or fills is None or not 0 < pitch < np.inf or not 0 < rise < np.inf):
        raise ValueError("invalid refill request")
    pairs = tuple(tuple(pair) for pair in pairs)
    named = set(floating)
    for p, q in pairs:
        if p == q:
            raise ValueError("shorted drive")
        named.update([p, q])
    if not pairs or not all(named):
        raise ValueError("missing physical ports")
    rb = RoutedBoard(board, fills, brief={})
    shapes = {l: list(gs) for l, gs in fills.get(net, {}).items()}
    pads = []
    identities = set()
    for _, pad, geom in rb.pads(net):
        if not pad.uuid or pad.uuid in identities:
            raise ValueError("duplicate or unlabelled pad")
        identities.add(pad.uuid)
        layers = tuple(l for l in rb.cu if l in pad.layers or "*.Cu" in pad.layers)
        if not layers:
            raise ValueError("no copper layer")
        for layer in layers:
            shapes.setdefault(layer, []).append(geom)
        if pad.uuid not in named and len(layers) == 1:
            continue
        if len(layers) > 1 and pad.kind != "thru_hole":
            raise ValueError("unverified vertical bond")
        # Only coalesce physically overlapping, unexcited, equal-span copper.
        for j in reversed(range(len(pads))):
            key, other, sides = pads[j]
            if set(layers).intersection(sides) and geom.intersection(other).area > 1e-10:
                if layers != sides or key in named or pad.uuid in named:
                    raise ValueError("ambiguous physical contacts")
                geom = geom.union(other)
                pads.pop(j)
        pads.append((pad.uuid, geom, layers))
    if not named <= identities:
        raise ValueError("terminal missing from net")
    st = board.stackup
    vias = [v for v in board.vias if v.net == net]
    lookup = {(v.x, v.y): v for v in vias}
    if (len(lookup) != len(vias) or len({v.uuid for v in vias}) != len(vias)
            or any(not v.uuid or v.type != "through" or not 0 < v.drill < v.size for v in vias)):
        raise ValueError("unresolved routing via")
    keys, nodes = None, None
    # J112-source exposes the terminal voltages in the same unit solution.
    # Use one solve per drive when available. Otherwise polarize on Stage 03.
    params = signature(copper_sheet.evaluate).parameters
    native = "terminal_model" in params
    options = {"terminal_model": True} if native else {"signed_dc": True}

    if exact_pitch:
        if "exact_pitch" not in params:
            raise ValueError("exact sheet pitch unavailable")
        options["exact_pitch"] = True

    def sample(flow):
        nonlocal keys, nodes
        scale = sum(v for v in flow.values() if v > 0)
        if not scale:
            return 0., np.zeros(len(keys)), {}
        out = copper_sheet.evaluate(
            net, board.tracks, vias, pads, shapes, flow,
            dict(zip(st.copper, st.cu_thickness)), st.thickness, dict.fromkeys(st.copper, 0.),
            pitch=pitch, z=rb.z, electrical_only=True, **options)
        spans = tuple((x, y, a, b) for x, y, a, b, _ in out["dc_sections"])
        if keys is None:
            keys, nodes = spans, out["nodes"]
            if set(lookup) != {s[:2] for s in spans} or len(set(spans)) != len(spans):
                raise ValueError("unrepresented routing via")
        if keys != spans or nodes != out["nodes"]:
            raise ArithmeticError("inconsistent basis mesh")
        amps = np.array([row[-1] for row in out["dc_sections"]])*scale
        if not np.isfinite(amps).all() or not np.isfinite(out["power"]) or out["power"] <= 0:
            raise ArithmeticError("invalid sample")
        return out["power"]*scale**2, amps, dict(out.get("terminal_V", ()))

    r = np.zeros((len(pairs), len(pairs)))
    signed, powers = [], []
    for i, (p, q) in enumerate(pairs):
        r[i, i], branch, volts = sample({p: 1., q: -1.})
        powers.append(r[i, i])
        signed.append(branch)
        if native:
            if not all(u in volts and v in volts for u, v in pairs):
                raise ValueError("port not on reference island")
            row = [volts[u]-volts[v] for u, v in pairs]
            if not np.isclose(row[i], r[i, i], atol=1e-10, rtol=1e-7):
                raise ArithmeticError("terminal energy mismatch")
            r[i] = row
            continue
        for j, (u, v) in enumerate(pairs[:i]):
            flow = {p: 1., q: -1.}
            flow[u] = flow.get(u, 0.)-1.
            flow[v] = flow.get(v, 0.)+1.
            power, measured, _ = sample(flow)
            if not np.allclose(measured, branch-signed[j], atol=1e-7, rtol=1e-7):
                raise ArithmeticError("section superposition mismatch")
            r[j, i] = r[i, j] = .5*(r[i, i]+r[j, j]-power)
    method = "terminal" if native else "difference"
    error = float(np.max(np.abs(r-r.T)))
    if native and retry and not np.allclose(r, r.T, rtol=1e-7, atol=1e-11):
        r = _retry(r, powers, signed, pairs, sample)
        method = "sum_difference"
    r = _check(r)
    if diagnostics is not None:
        diagnostics.append(dict(net=net, method=method, asymmetry_ohm=error, nodes=nodes,
                                pitch_mm=pitch, exact_pitch=exact_pitch))
    limits = np.array([via_current(lookup[x, y].drill, dT=rise) for x, y, _, _ in keys])
    spans = tuple((lookup[x, y].uuid, a, b) for x, y, a, b in keys)
    return Ports(net, pairs, tuple(sorted(named)), r, spans, np.array(signed),
                 limits, nodes, pitch, exact_pitch, method)


def review(before, after, cases, *, floor_W=1e-9):
    """Compare refilled candidates at two or more meshes. Never grant approval.

    Maps requested pitch to ordered, disjoint Ports with the same column
    conventions. A repeated node count is conservatively inconclusive.
    """
    if (before.keys() != after.keys() or len(before) < 2 or not cases
            or not 0 <= floor_W < np.inf):
        raise ValueError("incomplete comparison")
    reasons, results = set(), []
    reference = None
    counts = set()
    for pitch in sorted(before, reverse=True):
        for stage, ports in enumerate((before[pitch], after[pitch])):
            signature = [(p.net, p.pairs, p.terminals) for p in ports]
            if reference is None:
                reference = signature
            if (signature != reference or not ports or len({p.net for p in ports}) != len(ports)
                    or any(p.pitch != pitch or p.matrix.shape != ports[0].matrix.shape for p in ports)):
                raise ValueError("unmatched refill basis")
            for p in ports:
                key = stage, p.net, p.nodes
                if key in counts:
                    reasons.add("repeated mesh size")
                counts.add(key)
        for name, case in cases.items():
            samples = []
            for ports in (before[pitch], after[pitch]):
                out = solve(sum(p.matrix for p in ports), *case)
                loads = {p.net: float(np.max(out.rms(p.signed)/p.limits, initial=0.))
                         for p in ports}
                loss = {p.net: float(np.sum(p.matrix*out.frozen)) for p in ports}
                samples.append(dict(loss_W=out.loss_W, peak_util=loads, net_W=loss))
            a, b = samples
            change = b["loss_W"]-a["loss_W"]
            if change >= -floor_W:
                reasons.add("no consistent gain")
            for net in b["net_W"]:
                if b["net_W"][net] > a["net_W"][net]+floor_W:
                    reasons.add("conductor loss regression")
                if b["peak_util"][net] > 1:
                    reasons.add("barrel overload")
                if b["peak_util"][net] > a["peak_util"][net]+1e-6:
                    reasons.add("barrel utilization regression")
            results.append(dict(case=name, pitch_mm=pitch, before=a, after=b, delta_W=change))
    return dict(verified=False, reasons=sorted(reasons), results=results)


def supply_table(rail, ground, *, buck, omitted_cell_caps, pulse_only=False):
    """Map matched full-board operators to the Stage 12 point/band API.

    Columns are winding, remote supply, then local supplies. If pulse_only
    is explicit, the winding column is absent from BOTH inputs. Prepend a
    zero winding response for a conditional two-terminal pulse experiment.
    This does not model all paths on a converter. The caller identifies
    each matching supply pair and checks polarity and bypass inventory.
    """
    if (rail.net == ground.net or rail.pitch != ground.pitch or type(buck) is not bool
            or rail.matrix.shape != ground.matrix.shape or type(pulse_only) is not bool
            or len(rail.pairs) != len(ground.pairs)
            or len(rail.pairs) + int(pulse_only) < 3 or omitted_cell_caps is None):
        raise ValueError("incomplete source or return basis")
    sections, sheets = [], {}
    for p in (rail, ground):
        sheets[p.net] = np.pad(p.matrix, ((1, 0), (1, 0))) if pulse_only else p.matrix.copy()
        for key, amps, limit in zip(p.spans, p.signed.T, p.limits, strict=True):
            values = np.r_[0., amps] if pulse_only else amps
            sections.append(dict(net=p.net, via_uuid=key[0], start=key[1], end=key[2],
                                 response=values.tolist(), capacity_A=float(limit)))
    patterns = list(zip(rail.pairs, ground.pairs, strict=True))
    if pulse_only:
        patterns.insert(0, None)
    return dict(rail=rail.net, ground=ground.net, patterns=patterns, sheets=sheets,
                buck=buck, sections=sections, omitted_cell_caps=omitted_cell_caps,
                pulse_only=pulse_only, verified=False)
