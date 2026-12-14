# SPDX-License-Identifier: GPL-3.0-or-later
"""Physical contact identities and energy-conserving Stage 08 to 04 transfer."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Land:
    footprint: str
    pad: str
    package: str
    group: str
    evidence: str


@dataclass(frozen=True)
class Deposit:
    kind: str
    layer: str
    land: Land | None
    xy_mm: np.ndarray
    watts: np.ndarray


def solve_tagged(model, layer, lands, drives, *, specific, leads):
    """Run a Stage 08 ContactSheet in the supplied physical wetting-region order.

    Keys in each drive are explicit group IDs, with positive current into
    copper. Evidence can name a hypothetical scenario. Numbering is never
    evidence for a package tie. Result powers are per state, not summed.
    """
    lands = tuple(lands)
    ids = {(p.footprint, p.pad) for p in lands}
    if (not layer or len(ids) != len(lands) or len(lands) != len(model.sizes)
            or any(not all((p.footprint, p.pad, p.package, p.group, p.evidence))
                   for p in lands)):
        raise ValueError("missing physical land identity or evidence")
    if hasattr(model, "tags"):
        expected = [(layer, p.pad) for p in lands]
        if list(model.tags) != expected:
            raise ValueError("supply matching layer and physical contact_ids")
    if len({(p.footprint, p.package) for p in lands}) != len({p.footprint for p in lands}):
        raise ValueError("inconsistent package mapping")
    names = list(dict.fromkeys(p.group for p in lands))
    if not drives or any(set(row) != set(names) for row in drives):
        raise ValueError("unmatched package drive")
    for name in names:
        if len({p.footprint for p in lands if p.group == name}) != 1:
            raise ValueError("group spans packages")
    raw = []
    result = model.solve([[row[k] for k in names] for row in drives], specific,
                         groups=[names.index(p.group) for p in lands], lead_ohm=leads,
                         deposit=lambda xy, w: raw.append((xy, w)))
    if len(raw) != len(lands) + 1:
        raise ValueError("unexpected contact callback layout")
    if (result.lead_W.shape != (len(drives), len(lands))
            or not np.isfinite(result.lead_W).all() or np.any(result.lead_W < 0)):
        raise ValueError("invalid lead power")
    packets = []
    for i, (xy, w) in enumerate(raw):
        expected = result.interface_W[:, i-1] if i else result.copper_W
        if (xy.shape != (len(w), 2) or w.shape != (len(w), len(drives))
                or not np.isfinite(xy).all() or not np.isfinite(w).all() or np.any(w < 0)
                or not np.allclose(w.sum(0), expected, atol=1e-12, rtol=1e-8)):
            raise ArithmeticError("unexpected spatial heat packet")
        packets.append(Deposit("interface" if i else "foil", layer,
                                lands[i-1] if i else None, xy, w))
    return result, packets


def partition(scene, result, packets, *, fraction, weights):
    """Return incremental board and package watts for the specified duty mix.

    Assign fraction of interface loss to copper, the balance and all leads
    to packages. Caller must exclude existing duplicate loss terms.
    """
    duty = np.asarray(weights, float)
    if (duty.shape != result.total_W.shape or not np.isfinite(duty).all()
            or np.any(duty < 0) or not np.isclose(duty.sum(), 1, atol=1e-12, rtol=0)
            or not 0 <= fraction <= 1 or len(packets) != result.lead_W.shape[1]+1):
        raise ValueError("invalid partition")
    ledger(result, packets, duty)
    q = np.zeros_like(scene.q, dtype=float)
    packages = np.zeros(len(scene.refs))
    grid = scene.grid
    for i, packet in enumerate(packets):
        interface = packet.kind == "interface"
        if interface != bool(i) or packet.kind not in ("foil", "interface"):
            raise ValueError("incomplete packet order")
        w = packet.watts @ duty
        if interface:
            j = scene.refs.index(packet.land.package)
            packages[j] += (1-fraction)*w.sum() + result.lead_W[:, i-1] @ duty
            w = w * fraction
        layer = grid.names.index(packet.layer)
        y, x = np.array([grid.cell(a, b) for a, b in packet.xy_mm]).T
        if (np.any(y < 0) or np.any(x < 0) or np.any(y >= grid.active.shape[0])
                or np.any(x >= grid.active.shape[1]) or not grid.active[y, x].all()):
            raise ValueError("off-board heat")
        np.add.at(q[layer], (y, x), w)
    if not np.isclose(q.sum()+packages.sum(), result.total_W @ duty, atol=1e-12, rtol=1e-8):
        raise ArithmeticError("lost contact or package heat")
    return q, packages


def barrel_packets(mixed):
    """Emit per-state barrel losses in W. Keep weights for downstream averaging."""
    for row in mixed:
        for layer in (row["start"], row["end"]):
            yield dict(kind="barrel", layer=layer, uid=row["uid"],
                       span=(row["start"], row["end"]), xy_mm=row["xy"],
                       weights=tuple(row["weights"]),
                       watts=tuple(.5*x for x in row["watts"]))


def ledger(result, packets, weights):
    """Preserve land, layer and duty provenance for a downstream heat solver.

    Each row includes per-state values in W. Deposit only the requested
    fraction of interface heat on the board. Leads are package terms.
    """
    duty = np.asarray(weights, float)
    if (duty.shape != result.total_W.shape or not np.isfinite(duty).all()
            or np.any(duty < 0) or not np.isclose(duty.sum(), 1, atol=1e-12, rtol=0)
            or len(packets) != result.lead_W.shape[1]+1):
        raise ValueError("invalid heat ledger")
    if (len({p.layer for p in packets}) != 1 or
            len({p.land for p in packets[1:]}) != len(packets)-1):
        raise ValueError("inconsistent heat provenance")
    rows = []
    for i, p in enumerate(packets):
        if p.kind != ("interface" if i else "foil") or bool(p.land) != bool(i):
            raise ValueError("invalid packet kind")
        expected = result.interface_W[:, i-1] if i else result.copper_W
        if (p.watts.shape != (len(p.xy_mm), len(duty)) or np.any(p.watts < 0)
                or not np.allclose(p.watts.sum(0), expected, rtol=1e-8, atol=1e-12)):
            raise ValueError("unmatched packet")
        row = dict(kind=p.kind, layer=p.layer, land=p.land, weights=tuple(duty),
                   xy_mm=p.xy_mm, watts=p.watts)
        if i:
            row.update(lead_W=result.lead_W[:, i-1], signed_A=result.contact_A[:, i-1],
                       rms_A_mm2=float(np.sqrt(duty @ (result.rms_contact_A_mm2[:, i-1]**2))))
        rows.append(row)
    return rows


def harmonic_partition(scene, response, model, layer, lands, drives, conductor, *,
                       specific, leads, fraction):
    """Transfer one disjoint conductor's resolved RMS heat to Stage 04.

    Rows of drives are the same physical group dictionaries used for the
    conductor operator, in response column order. Orthogonal real equivalent
    states preserve every quadratic loss, including cross terms. They cannot
    represent signed peaks or waveform timing. No missing tail heat, TCR,
    background loss or qualification is inferred.
    """
    from .port_moves import _check
    lands = tuple(lands)
    names = list(dict.fromkeys(p.group for p in lands))
    r = _check(conductor)
    if (len(drives) != len(r) or any(set(row) != set(names) for row in drives)
            or r.shape != response.matrix.shape):
        raise ValueError("unknown harmonic basis")
    _check(response.matrix-r)
    d = np.array([[row[k] for k in names] for row in drives], float)
    if not np.isfinite(d).all() or np.any(abs(d.sum(1)) > 1e-10):
        raise ValueError("unbalanced contact excitation")
    # Recheck identity against every column, including unexcited modes.
    baseline, _ = solve_tagged(model, layer, lands, drives, specific=specific, leads=leads)
    if not np.allclose(baseline.volts @ d.T, r, atol=1e-11, rtol=1e-7):
        raise ValueError("physical operator mismatch")
    values, vectors = np.linalg.eigh(_check(response.frozen))
    states = (np.sqrt(len(r)*np.maximum(values, 0.))[:, None]*vectors.T) @ d
    samples = [dict(zip(names, row)) for row in states]
    result, packets = solve_tagged(model, layer, lands, samples, specific=specific, leads=leads)
    q, p = partition(scene, result, packets, fraction=fraction, weights=np.full(len(r), 1/len(r)))
    watts = float(np.sum(response.frozen*r))
    if not np.isclose(q.sum()+p.sum(), watts, atol=1e-11, rtol=1e-7):
        raise ArithmeticError("harmonic heat mismatch")
    return q, p
