# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in through-land heat sensitivity. Each board owns its matrix and solves.

For one powered through-hole package, a thermal RHS moves its plated-land
watts to the exposed far lands on the same pins. The signed temperature
change is linear in the transferred fraction. Compare like injection
patterns on compatible boards; retain the larger independent envelope for
absolute sensitivity. These are hypotheses, not a package model.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
import shapely as sh

from haslam.board.transform import place_geom
from haslam.place.legalize import hole_shape, pad_shape
from . import heat_mesh as fem
from .summary import digest


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def applicable(snapshot, spec):
    return any(spec["part_W"].get(fp.ref, 0) > 0 and
               any(p.kind == "thru_hole" and p.drill for p in fp.pads)
               for fp in snapshot.board.footprints)


def _polygon(g):
    # Local footprint frame, at the same geometric precision as the FEM.
    return sh.set_precision(g, fem.SNAP).normalize().wkb_hex


def _contacts(s, m, spec, sources):
    """Resolve actual drilled lands. No via, bare hole or buried source substitution."""
    modes, links, pins, seen = [], [], [], set()
    for fp in sorted(s.board.footprints, key=lambda x: x.ref):
        ref = fp.ref
        watts = spec["part_W"].get(ref, 0.)
        if watts <= 0:
            continue
        j, ids, weight = sources[ref]
        k = len(m.layers) - 1 - j
        _check({j, k} == {0, len(m.layers) - 1}, ref + " mounting face unresolved")
        front, back = m.layers[j], m.layers[k]
        requested = spec.get("contacts", {}).get(ref, {})
        total, eligible = np.zeros(m.n), np.zeros(m.n)
        numbered = set()

        def placed(g):
            return place_geom(g, fp.x, fp.y, fp.rot, fp.side)

        for pad in sorted(fp.pads, key=lambda p: p.number):
            if front not in pad.layers or pad.kind == "np_thru_hole":
                continue
            if requested and not requested.get(pad.number):
                continue
            key = ref + "." + pad.number
            _check(pad.number not in numbered, key + " has ambiguous physical lands")
            numbered.add(pad.number)
            land = pad_shape(pad, front)
            pin = [key, pad.net, front, pad.kind, sorted(pad.layers), _polygon(land)]
            pins.append(pin)
            area = m.land([placed(land)])
            if requested:
                area *= requested[pad.number] / area.sum()
            total += area
            if pad.kind != "thru_hole" or not pad.drill:
                continue
            _check({back, "F.Mask", "B.Mask"}.issubset(pad.layers), key + " needs two exposed lands")
            bore = hole_shape(pad)
            margin = pad.mask_margin if pad.mask_margin is not None else s.board.rules.mask_margin
            opening = land if margin >= 0 else land.buffer(margin)
            _check(bore.area > 0 and opening.contains_properly(bore), key + " incomplete exposed annulus")
            pin.append(margin)
            _check(land.equals(pad_shape(pad, back)), key + " layer-dependent annulus")
            pin.append(_polygon(bore))
            hole = placed(bore)
            for face in (front, back):
                _check(sum(n == pad.net and g.equals(hole) for n, g in s._plated.get(face, ())) == 1,
                       key + " unresolved plating")
            rims = [(rim, share) for center, rim, share in m.barrels
                    if center.distance(hole.centroid) < 5 * fem.SNAP]
            _check(len(rims) == 1 and seen.isdisjoint(rims[0][0]), key + " ambiguous barrel")
            rim, share = rims[0]
            seen.update(rim)
            eligible += area
            # Optional stress only. The drilled void lies *inside* the original plated
            # wall. Place an axial copper core across the two external annuli in parallel.
            g = fem.K_CU * hole.area * 1.e-3 / abs(s.z[back] - s.z[front])
            links.append((rim + j*m.n, rim + k*m.n, g * share))
        if not eligible.any():
            continue
        # The original nodal load remains authoritative. Individual land areas
        # only partition nodes. Reject overlaps or disagreements beyond the
        # existing source accounting tolerance of heat._distribute.
        _check(np.abs(total[ids]/total.sum() - weight).sum() <= 1.e-7,
               ref + " inconsistent mounted source support")
        moved = watts * weight * np.divide(eligible[ids], total[ids],
                                           out=np.zeros_like(weight), where=total[ids] > 0)
        _check(moved.sum() > 0, ref + " no transferable heat")
        modes.append((ids + j*m.n, ids + k*m.n, moved))
    stack = [(l, s.z[l], s.thickness[l]) for l in m.layers]
    key = digest([stack, pins, spec["part_W"], spec.get("contacts", {}), spec["h_W_m2K"],
                  spec["ambient_C"], spec["through_contacts"]])
    return modes, links, key


def _with_core(matrix, links):
    rows, cols, vals = [], [], []
    for a, b, g in links:
        rows.extend([a, b, a, b])
        cols.extend([a, b, b, a])
        vals.extend([g, g, -g, -g])
    return matrix + coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                               shape=matrix.shape).tocsc()


def _response(m, matrix, solve, modes, sources, anchor=None):
    """One solve per *package* on the same factors, no combinations of boards."""
    q = m.power.ravel()
    t = solve(q) if anchor is None else anchor.ravel()
    lo, hi, far = t.copy(), t.copy(), t.copy()

    def defects(x, power):
        return abs(m.sink.ravel() @ x - power.sum()), np.max(np.abs(matrix @ x - power))

    balance, residual = defects(t, q)
    remaining = q.copy()
    for a, b, moved in modes:
        remaining[a] -= moved
        rhs = np.zeros_like(q)
        rhs[a], rhs[b] = -moved, moved
        delta = solve(rhs)
        far += delta
        lo += np.minimum(0., delta)
        hi += np.maximum(0., delta)
        de, dr = defects(delta, rhs)
        balance += de
        residual += dr
    balance, residual = balance/q.sum(), residual/q.sum()
    # Sums of absolute defects cover every package fraction in [0,1].
    if not (remaining.min() >= -np.finfo(float).eps * q.sum() and
            balance <= 1.e-6 and residual <= 1.e-6 and np.isfinite(hi).all()
            and lo.min() >= -1.e-8 * hi.max()):
        raise fem.ConditioningError("through-contact passivity, residual or energy check failed")

    def metrics(x):
        z = x.reshape(m.power.shape)
        return {"board_rise_K":float(x.max()), **{
            "contact_rise_K/" + ref:float(z[j, ids] @ w)
            for ref, (j, ids, w) in sources.items()}}

    return dict(mount=metrics(t), half=metrics((t+far)/2), fillet=metrics(far),
                independent_K=[float(lo.max()), float(hi.max())],
                balance=float(balance), residual=float(residual))


def solve(s, mesh, spec, sources):
    """Reuse the nominal LU when available. Never invalidate a usable nominal solve."""
    mode = spec["through_contacts"]
    if not applicable(s, spec):
        theta, data = mesh.solve()
        data["through_contacts"] = dict(status="not_applicable", mode=mode, reason="no powered through holes")
        return theta, data
    try:
        factor = splu(mesh.matrix)
        theta, data = mesh.solve(factor=factor)
    except (ValueError, RuntimeError) as exc:
        theta, data = mesh.solve()
        data["through_contacts"] = dict(status="unavailable", mode=mode, reason=str(exc))
        return theta, data
    data["through_contacts"] = result = dict(mode=spec["through_contacts"], status="unavailable",
                  mesh_sha256=mesh.hash, board_sha256=s.saved.board_sha256)
    try:
        modes, links, signature = _contacts(s, mesh, spec, sources)
        if not modes:
            result.update(status="not_applicable", reason="no powered through lands")
            return theta, data
        probes = dict(plated=_response(mesh, mesh.matrix, factor.solve, modes, sources, theta))
        del factor                # one numerical factorization resident at a time
        if spec["through_contacts"] == "lands_and_pin":
            core = _with_core(mesh.matrix, links)
            probes["copper_pin"] = _response(mesh, core, splu(core).solve, modes, sources)
        result.update(status="ok", pattern_sha256=signature, probes=probes,
                      heated_packages=len(modes), plated_pads=len(links),
                      movable_W=float(sum(w.sum() for _, _, w in modes)))
    except (ValueError, RuntimeError, ArithmeticError, sh.errors.GEOSException) as exc:
        result.update(reason=str(exc), retry=isinstance(exc, fem.ConditioningError))
    return theta, data

def retry(row, shifted):
    """A failed signed perturbation may need a different grid origin than nominal."""
    first = row.get("through_contacts", {})
    if first.pop("retry", False):
        try:
            alt = shifted()
        except (ValueError, ArithmeticError, RuntimeError, sh.errors.GEOSException) as exc:
            first["recovery_error"] = str(exc)
            return
        other = alt["through_contacts"]
        if other["status"] == "ok":
            other["recovery"] = dict(grid="half-cell translation", reason=first["reason"],
                                     original_mesh_sha256=row.get("mesh_sha256"),
                                     mount_change_K=alt["peak_rise_K"]-row["peak_rise_K"])
            row["through_contacts"] = other
        else:
            first["recovery_error"] = other["reason"]

def collect(row, extra=None):
    """Capture matched probes by case, never as unrelated global extremes."""
    if "through_contacts" not in row:
        return None
    levels = [row] + ([row["refinement"]] if "refinement" in row else [])
    if extra is not None:
        levels.append(extra)
    probes = [level.get("through_contacts", {}) for level in levels]
    first = probes[0]
    info = dict(mode=first["mode"], status="unavailable")
    if all(z.get("status") == "not_applicable" for z in probes):
        return dict(info, status="not_applicable", reason=first["reason"])
    for level,p in zip(levels,probes):
        if p.get("status") != "ok":
            return dict(info, reason=p.get("reason", "missing contact refinement"))
        origin = p.get("recovery", {}).get("original_mesh_sha256", p["mesh_sha256"])
        if not origin or origin != level.get("mesh_sha256"):
            return dict(info, reason="contact evidence on a different thermal mesh")
        if (first["pattern_sha256"], first["board_sha256"]) != (p["pattern_sha256"], p["board_sha256"]):
            return dict(info, reason="contact geometry or board changed within refinement")
    samples, envelopes = {}, []
    for p in probes:
        for case, response in p["probes"].items():
            envelopes.extend(response["independent_K"])
            for side in ("mount", "half", "fillet"):
                values = samples.setdefault(case+"/"+side, {})
                for key, value in response[side].items():
                    values.setdefault(key, []).append(value)
    for level in levels:
        envelopes.append(level["peak_rise_K"])
    return dict(info, status="ok", pattern_sha256=first["pattern_sha256"],
                board_sha256=first["board_sha256"], samples=samples,
                shifted_levels=sum("recovery" in p for p in probes),
                independent_K=[min(envelopes), max(envelopes)],
                heated_packages=first["heated_packages"], plated_pads=first["plated_pads"])


def attach(record, row, extra=None):
    data = collect(row, extra)
    if data is None:
        return
    if data["status"] == "ok" and record.get("board_sha256") != data["board_sha256"]:
        data = dict(status="unavailable", mode=data["mode"], reason="contact evidence on a different board")
    record["through_contacts"] = data
    if data["status"] == "unavailable":
        record["missing"] = sorted(set(record["missing"]) | {"through-contact sensitivity"})


def _owned(record):
    info = record.get("through_contacts")
    if info and info["status"] == "ok" and info["board_sha256"] != record.get("board_sha256"):
        return dict(status="unavailable", reason="contact evidence on a different board")
    return info


def _matched(a, b):
    if not (a or b):
        return None
    if not a or not b:
        return "missing contact study"
    if a["status"] == b["status"] == "not_applicable":
        return None
    for item in (a,b):
        if item["status"] != "ok":
            return item["reason"]
    if a["pattern_sha256"] != b["pattern_sha256"]:
        return "different through-contact geometry, stack or loading"
    if a["samples"].keys() != b["samples"].keys():
        return "different contact scenarios"
    for name, axes in a["samples"].items():
        if axes.keys() != b["samples"][name].keys():
            return "different heated contacts"
    return None


def preserves(better, other, *, prefer=None):
    """A nominally dominant option can lose support, never gain it here."""
    a, b = (_owned(better), _owned(other))
    if _matched(a,b):
        return False
    if not a or a["status"] == "not_applicable":
        return True
    if prefer is not None:
        return all(prefer in axes and max(axes[prefer]) < min(b["samples"][name][prefer])
                   for name,axes in a["samples"].items())
    return all(max(values) <= min(b["samples"][name][key])
               for name,axes in a["samples"].items() for key,values in axes.items())


def notice(info):
    out = {k:info[k] for k in ("status","mode","reason","heated_packages","plated_pads",
                               "independent_K","shifted_levels") if k in info}
    if info["status"] == "ok":
        out["scope"] = ("Mounted, equal and opposite land heat with the same plated walls. "
                        + ("Includes a solid Cu pin probe. " if info["mode"] == "lands_and_pin" else "")
                        + "Mounted-face readings and an independent board-rise envelope in K. "
                        "Ranking samples matching contacts only. "
                        "Pin fit and solder coverage unknown.")
    return out


def compare(record, base):
    """Retain original directions and identify contact-dependent conclusions."""
    from .trade import direction, interval
    a, b = (_owned(record), _owned(base))
    if not (a or b):
        return None
    if reason := _matched(a,b):
        return dict(status="unmatched", reason=reason, ranking="unavailable")
    out = notice(a)
    if a["status"] != "ok":
        return out
    changed = {}
    for case, axes in a["samples"].items():
        for key, x in axes.items():
            old = direction(interval(record,key),interval(base,key))
            new = direction([min(x),max(x)], [min(b["samples"][case][key]),max(b["samples"][case][key])])
            if old != new:
                changed.setdefault(key, {"nominal":old})[case] = new
    out["ranking"] = "contact_dependent" if changed else "unchanged_in_matched_probes"
    if changed:
        out["changes"] = changed
    return out
