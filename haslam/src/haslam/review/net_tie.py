# SPDX-License-Identifier: GPL-3.0-or-later
"""Witness local, declared net ties without treating them as ordinary shorts.

A positive witness only identifies the two bits of metal in contact. It
does not connect logical net names, change the routed graph, or authorize a
per-net field solve on a physical conductor shared by several logical nets.
"""
from collections import Counter, defaultdict



def _components(layer, pieces):
    """Connected components of a single footprint's graphics and pad lands.

    Do not borrow a track, fill or another footprint's metal to complete a
    bridge. As on a normal sheet, a shared edge can conduct, a vertex cannot.
    """
    import shapely as sh
    from .dc import _finite_joins

    shapes = [piece[1] for piece in pieces]
    # A single MultiPolygon can have disconnected islands. Never treat the
    # common database item or pad number as proof of a continuous bridge.
    if any(g.geom_type != "Polygon" or not g.is_valid or not g.area for g in shapes):
        return
    pairs = [(i, j) for i, j in sh.STRtree(shapes).query(
        shapes, predicate="intersects").T if i < j]
    adj = defaultdict(set)
    for i, j, unresolved in _finite_joins(shapes, pairs):
        if unresolved is None:
            adj[i].add(j)
            adj[j].add(i)
    remaining = set(adj)
    while remaining:
        seen = set()
        todo = [min(remaining)]
        while todo:
            i = todo.pop()
            if i not in seen:
                seen.add(i)
                todo.extend(adj[i]-seen)
        remaining -= seen
        members = {pieces[i][0] for i in seen if pieces[i][0] is not None}
        joints = []
        for i, j in sorted((i, j) for i in seen for j in adj[i] if i < j):
            a, g = pieces[i]
            b, h = pieces[j]
            joint = g.intersection(h)
            p = joint.representative_point()
            names = [f"pad {number}" if number is not None else f"graphic {k}"
                     for number, k in ((a, i), (b, j))]
            evidence = dict(layer=layer, between=names, xy_mm=[p.x, p.y],
                            area_mm2=joint.area, contact="overlap" if joint.area else "shared_edge")
            joints.append(((layer, min(id(g), id(h)), max(id(g), id(h))), evidence))
        yield members, joints


def _external(snapshot, graphics, annotated):
    """A zone or trace can contact a bridge *outside* its net's local pad.

    Keep even a declared member net's external contacts in the ordinary
    short screen. Another conductor there changes the boundary conditions.
    """
    import shapely as sh
    owners = snapshot._tie_owner
    for layer, entries in graphics.items():
        items = snapshot._shapes[layer]
        tree = sh.STRtree([g for _, g, _ in items])
        fills = {id(g) for row in snapshot.saved.layers if row.layer == layer for g in row.polygons}
        tracks = {id(g) for (_, l), strokes in snapshot._strokes.items() if l == layer for _, g in strokes}
        for key, (report, witness) in entries.items():
            ref, _, shape = owners[key]
            for j in sorted(tree.query(shape, predicate="intersects")):
                net, g, node = items[j]
                if owners.get(id(g), (None,))[0] == ref:
                    continue
                joint = g.intersection(shape)
                p = joint.representative_point()
                kind = ("track" if id(g) in tracks else "saved_fill" if id(g) in fills else "electrode" if node in snapshot._electrodes
                        else "other_copper")
                # A trace or fill terminating inside its own pad also touches
                # any tie graphic printed over that part of the pad. Require
                # the ENTIRE intersection in one explicitly witnessed land.
                # Area alone misses a protruding line or isolated point.
                lands = [(owners[id(land)][1], land) for name, land, _ in items
                         if name and name == net and id(land) in owners
                         and owners[id(land)][0] == ref and owners[id(land)][1] in witness["tie_pads"]]
                covered = [pad for pad, land in lands if land.covers(joint)]
                if (len(covered) == 1 and (id(g) in tracks or id(g) in fills)
                        and joint.area and sh.set_precision(joint, 1e-7).area):
                    row = dict(layer=layer, net=net, pad=covered[0], xy_mm=[p.x, p.y],
                               kind=kind, area_mm2=joint.area)
                    report.setdefault("pad_landings", []).append(row)
                    annotated[layer, min(key,id(g)), max(key,id(g))] = dict(
                        witness, tie_contact="inside_member_pad", landing_pad=covered[0])
                else:
                    outside = joint.difference(sh.union_all([land for _,land in lands]))
                    report.setdefault("external_contacts", []).append(dict(
                        layer=layer, net=net, kind=kind, xy_mm=[p.x,p.y], area_mm2=joint.area,
                        outside_member_pad_mm2=outside.area, inside_member_pad=bool(covered)))


def inspect(snapshot):
    """Return explicit holds and exact shape-pair annotations for this copy."""
    footprints = snapshot.board.footprints
    owners = snapshot._tie_owner
    refs = Counter(f.ref for f in footprints)
    groups = defaultdict(lambda: defaultdict(list))
    for layer, shapes in snapshot._shapes.items():
        for _, g, _ in shapes:
            local = owners.get(id(g))
            if local and local[2] is g:
                groups[local[0]][layer].append((local[1], g))
    reports, annotated = [], {}
    graphics = defaultdict(dict)
    for index, fp in enumerate(footprints):
        if not fp.net_ties:
            continue
        pads = defaultdict(list)
        for pad in fp.pads:
            pads[pad.number].append(pad.net)
        declared = Counter(p for group in fp.net_ties for p in group)
        regions = [row for l, pieces in groups[index].items() for row in _components(l, pieces)]
        for group in fp.net_ties:
            numbers = set(group)
            nets = sorted({net for p in numbers for net in pads[p] if net})
            report = dict(ref=fp.ref, pads=list(group), nets=nets, contacts=[],
                          status="unresolved", hold="inspect_declared_net_tie")
            if (refs[fp.ref] != 1 or len(numbers) < 2 or len(nets) < 2 or
                    any(not p or len(pads[p]) != 1 or not pads[p][0] or declared[p] != 1 for p in numbers)):
                report["reason"] = "missing or ambiguous pad, reference, group or net"
            else:
                # A jumper declaration lists allowed contacts, not the
                # as-built position. Keep each owner-only island separate.
                bridges = []
                for members, joints in regions:
                    if len(members) < 2 or not members <= numbers:
                        continue
                    joined = sorted({pads[n][0] for n in members})
                    if len(joined) < 2:
                        continue
                    active = [n for n in group if n in members]
                    bridges.append(dict(layer=joints[0][0][0], pads=active, nets=joined))
                    witness = dict(tie_ref=fp.ref, tie_pads=active,
                                   tie_contact="declared_local_bridge", hold="joined_conductor_analysis_required")
                    for pair, contact in joints:
                        report["contacts"].append(contact)
                        for key in pair[1:]:
                            if owners[key][1] is None:
                                graphics[pair[0]][key] = (report, witness)
                        annotated[pair] = witness
                if bridges:
                    complete = any(len(b["pads"]) == len(group) for b in bridges)
                    report.update(status="local_metal_bridge" if complete else "partial_local_bridge",
                                  bridges=bridges, hold="joined_conductor_analysis_required",
                                  unconfirmed_pads=sorted(numbers.difference(*(b["pads"] for b in bridges))))
                else:
                    report["reason"] = "no finite same-layer owner-only bridge for the declared pads"
            for net in nets:
                joined = any(net in b["nets"] for b in report.get("bridges", ()))
                hold = report["hold"] if joined else "inspect_declared_net_tie"
                snapshot.issues[net].add(f"declared net tie {fp.ref}: {hold}")
            reports.append(report)
    _external(snapshot, graphics, annotated)
    return reports, annotated


def contact_holds(c):
    """Count layer/net pairs in the legacy contact gate, retaining every hold."""
    pairs = c.get("possible_shorts", ())
    named = sum("tie_ref" in row for row in pairs)
    return {k:v for k,v in (("possible_shorts", len(pairs)-named),
                           ("joined_conductor_analysis_required", named)) if v}


def contact_delta(before, after):
    """An ordinary contact replacing the same layer/net pair's tie is new."""
    def keys(c, ordinary=False):
        return {(r["layer"], *sorted(r["nets"])) for r in c.get("possible_shorts", ())
                if not ordinary or "tie_ref" not in r}

    a, b = keys(before), keys(after)
    external = keys(after, True) - keys(before, True)
    return sorted((b-a) | external), sorted(a-b)
