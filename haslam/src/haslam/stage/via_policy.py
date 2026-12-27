# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply the stage assembly rule to individual physical pins, even after host repair."""
from collections import defaultdict

from haslam.stage.options import via_in_pad


def pins(board, cells):
    """Role pins and dedicated control links, never a whole ground or supply rail.

    A two-terminal pull or filter can share a private control signal without
    being a named role. Include its signal end only if the other end is on a
    stage rail and no other surface-mounted device shares that signal.
    A through-hole header has no SMD solder joint to protect.
    """
    owners = defaultdict(set)
    for f in board.footprints:
        for p in f.pads:
            if p.net and p.kind == "smd":
                owners[p.net].add(f.ref)
    result = set()
    for c in cells:
        if c.get("reason") and not any(c.get(k) for k in ("offers", "used", "selected", "required")):
            continue
        refs = {r for group in c["roles"].values() for r in group}
        rails = {v for k, v in c["nets"].items() if k in ("vin", "vout", "gnd", "output_return")}
        for f in board.footprints:
            if f.ref in refs:
                result.update((f.ref, p.number) for p in f.pads if p.kind == "smd")
            elif len(f.pads) == 2:
                for i, p in enumerate(f.pads):
                    if (p.kind == "smd" and p.net and p.net not in rails and f.pads[1-i].net in rails
                            and owners[p.net] & refs and owners[p.net] - refs == {f.ref}):
                        result.add((f.ref, p.number))
    return result


def repair_pins(board, path):
    """Ordinary pad escapes stay available even on shared nets."""
    if via_in_pad(path) != "forbid":
        return set()
    from haslam.stage.dispatch import recognize
    return pins(board, recognize(board))


def audit(board, cells, board_path=None, intent=None):
    """Inspect delivered SMD copper, not routing attempts or heuristics about via nets."""
    import shapely as sh
    from haslam.route.critical_recheck import pad_poly

    mode = via_in_pad(board_path, intent)
    contacts, warnings = [], []
    report = dict(mode=mode, contacts=contacts, warnings=warnings, complete=True)
    if mode == "allow" or not board.vias or not cells:
        return report
    protected = pins(board, cells)
    pads = [(f.ref, p, layer, pad_poly(f, p, layer))
            for f in board.footprints for p in f.pads
            if p.kind == "smd" and (f.ref, p.number) in protected
            for layer in ("F.Cu", "B.Cu") if {layer, "*.Cu", "F&B.Cu"}.intersection(p.layers)]
    if not pads:
        return report
    tree = sh.STRtree([g for _, _, _, g in pads])
    for via in board.vias:
        pt = sh.Point(via.x, via.y)
        for i in sorted(tree.query(pt, predicate="dwithin", distance=via.size / 2)):
            ref, pad, layer, geom = pads[i]
            if via.type != "through" and layer not in via.layers:
                continue
            distance = geom.distance(pt)
            if distance >= via.size / 2 - 1e-9:
                continue
            kind = ("center" if geom.covers(pt) else
                    "drill_only" if distance < via.drill / 2 - 1e-9 else "annulus_only")
            pin = f"{ref}.{pad.number}"
            contacts.append(dict(pin=pin, layer=layer, net=via.net, pad_net=pad.net, kind=kind,
                                 via=via.uuid, xy_mm=[via.x, via.y]))
            if mode == "warn":
                warnings.append(f"Via in pad ({kind}): {pin} {layer}, {via.net} at ({via.x:g}, {via.y:g}) mm")
    report["complete"] = mode != "forbid" or not contacts
    return report
