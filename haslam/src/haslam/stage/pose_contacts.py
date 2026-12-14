# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional contact repricing for a single two-land move on continuous foil."""
from collections import Counter
from math import isfinite

from shapely.affinity import translate

from haslam.route.critical_recheck import pad_poly


def sweep(board, fills, moving, anchors, offsets, *, permissions, amps, specific, pitches,
          translations, sheet, bank, rank):
    """Rank only the unchanged foil component under each land.

    anchors maps each net to (footprint UUID, pad UUID). The caller selects
    the two reference contacts and supplies a positive DC-equivalent probe.
    This excludes tracks, other layers, barrels and other terminal currents.
    A new refill always requires a fresh solve before using a result.
    """
    import numpy as np

    pitches = sorted(set(pitches), reverse=True)
    if len(pitches) < 2 or not all(isfinite(x) and x > 0 for x in [amps, specific, *pitches]):
        raise ValueError("require positive probe, contact resistivity and distinct pitches")
    if len(anchors) != 2 or set(anchors) != {p.net for p in moving.pads}:
        raise ValueError("need one fixed contact on each net")
    origin = (0., 0.)
    reasons = translations(board, fills, moving, [origin, *offsets], permissions=permissions)
    if reasons[origin]:
        raise ValueError("ineligible incumbent")
    ok = [key for key in reasons if not reasons[key]]
    if len(ok) < 2:
        raise ValueError("no eligible translation")
    layer = moving.side + ".Cu"
    thickness = board.stackup.cu_thickness[board.stackup.copper.index(layer)]
    lands = []
    for pad in moving.pads:
        shape = pad_poly(moving, pad, layer)
        region, = [g for g in fills[pad.net][layer] if g.covers(shape)]
        key = anchors[pad.net]
        if not all(key):
            raise ValueError("missing reference identity")
        fixed, = [pad_poly(f, p, layer) for f in board.footprints if f is not moving and f.on_board
                  for p in f.pads if (f.uuid, p.uuid) == key and p.net == pad.net and layer in p.layers
                  and p.kind == "smd" and not p.drill]
        if not region.covers(fixed):
            raise ValueError("reference outside intact foil")
        lands.append((region, fixed, shape))
    case = ([amps], [0j], [[0j]], np.empty((1, 0)))
    grids = []
    for pitch in pitches:
        banks, nodes = [], []
        poses = {key: [] for key in ok}
        for region, fixed, shape in lands:
            model = sheet(region, [fixed, shape], pitch_mm=pitch, thickness_mm=thickness)
            nodes.append(model.n)
            b = bank(model, 1, [[1., -1.]], specific=specific)
            for key in ok:
                if key != origin:
                    b.add_mask(key, translate(shape, *key))
                poses[key].append(key if key != origin else model.tags[-1])
            banks.append(b)
        if grids and any(a >= b for a, b in zip(grids[-1]["nodes"], nodes)):
            raise ValueError("contact mesh stalled")
        rows = rank(banks, poses, origin, [case], refine=len(ok)-1)
        change = {key: float(row["change_W"][0]) for key, row in rows.items()}
        if set(change) != set(ok) or not all(map(isfinite, change.values())):
            raise ValueError("incomplete contact scores")
        grids.append(dict(pitch_mm=pitch, nodes=nodes, change_W=change))
    worst = {key: max(g["change_W"][key] for g in grids) for key in ok}
    return dict(order=sorted(ok, key=worst.get), grids=grids, reasons=reasons, verified=False)


def offsets(proposal, fractions, tangents):
    """Combine forward obstacle relief with sliding along the obstacle face.

    Scale both axes by the original displacement. Recheck clearance at the
    destination. The original motion may itself be diagonal to an obstacle.
    """
    uid, = proposal.proposed
    x, y, *old = proposal.original[uid]
    a, b, *new = proposal.proposed[uid]
    dx, dy = a-x, b-y
    if old != new or not (dx or dy) or not all(map(isfinite, (dx, dy))):
        raise ValueError("expected one nonzero pure translation")
    tangents = tuple(tangents)
    result = {}
    for f in fractions:
        for t in tangents:
            if not isfinite(f) or not isfinite(t) or f <= 0:
                raise ValueError("expected positive forward and finite lateral scales")
            result[f*dx-t*dy, f*dy+t*dx] = None
    return list(result)


def consensus(reviews):
    """Retain the root and order moves by worst change across reference pairs."""
    grids = [g for r in reviews for g in r["grids"]]
    if not grids:
        raise ValueError("no grid evidence")
    keys = set(grids[0]["change_W"])
    if (0., 0.) not in keys or any(set(g["change_W"]) != keys for g in grids):
        raise ValueError("inconsistent alternatives")
    worst = {k: max(g["change_W"][k] for g in grids) for k in keys}
    return sorted(keys, key=lambda k: (worst[k], k != (0., 0.), k))


def reprice_exits(path, cells, full, checks, exits, **options):
    """On a disposable board, size new channels for full independent demand.

    movable_ports uses current_A to choose widths and may replace the port
    record. Restore both original load fields before the final access check.
    The caller must discard the board on any failure and reprice new copper.
    """
    from copy import deepcopy
    from . import interface, wire

    trial = deepcopy(exits)
    previous = {e["net"]: e["port"] for e in exits}
    loads = {}
    for e in trial:
        p = e["port"]
        if e["net"] in loads:
            raise ValueError("ambiguous exit")
        loads[e["net"]] = {k: p[k] for k in ("current_A", "design_current_A") if k in p}
        if any(x is not None and not isfinite(x) for x in loads[e["net"]].values()):
            raise ValueError("invalid exit current")
        if p.get("design_current_A") is not None:
            p["current_A"] = interface.port_load(p)
    sized = {e["net"]: e["port"] for e in trial}
    board, fills = wire.movable_ports(path, cells, full, checks, trial, **options)
    if Counter(e["net"] for e in trial) != Counter(loads.keys()):
        raise ValueError("changed exit inventory")
    for e in trial:
        if e.get("previous_port") is sized[e["net"]]:
            e["previous_port"] = deepcopy(previous[e["net"]])
        for k in ("current_A", "design_current_A"):
            e["port"].pop(k, None)
        e["port"].update(loads[e["net"]])
    interface._verify_ports(path, trial, fills=fills)
    return board, fills, trial


def exit_options(path, exits, fills, drivers):
    """Yield independent routing options for all currently blocked exits.

    Each call to reprice_exits needs a fresh copy of the same path. Drivers
    are explicitly selected powered pad names per net, never guessed from
    an arbitrary member. Empty drivers still allow existing-tree alternatives.
    """
    from . import interface
    try:
        interface._verify_ports(path, exits, fills=fills)
        return
    except interface.WalledPorts as exc:
        blocked = frozenset(exc.nets)
    if not blocked:
        return
    eligible = {e["net"]: set(e.get("pads", ())) for e in exits}
    for label, relocate in (("local", blocked), ("perimeter", ())):
        yield label, dict(relocate=relocate)
        if all(drivers.get(n) and set(drivers[n]) <= eligible[n] for n in blocked):
            yield label + "-source", dict(relocate=relocate, bypass={n: set(drivers[n]) for n in blocked})
