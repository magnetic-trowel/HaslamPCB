# SPDX-License-Identifier: GPL-3.0-or-later
"""Check necessary circuit conditions before optimizing the board.

An optimistic DC graph is deliberately permissive. A disconnected pair is
interesting even if we allow every unknown device to short all of its pins.
A connected pair establishes neither operation nor the direction of current.
"""
from collections import Counter, defaultdict
import re


_UNIT = re.compile(r"^\s*(?:\d+(?:[.,]\d*)?|[.,]\d+)\s*[pnumµμ]?\s*([FH])(?:$|[\s/])", re.I)


def _unit(p):
    m = _UNIT.match(p.value)
    return m[1].upper() if m else None


def _declared(specs, nl, counts):
    from .intent import _evidence
    if not isinstance(specs, dict):
        raise ValueError("dc_sources must map names to pairs of terminals")
    pins = defaultdict(list)
    for p in nl.parts.values():
        if counts[p.refdes] == 1 and not p.dnp:
            for k in p.active_pins():
                pins[f"{p.refdes}.{k.number}"].append((p.ref, k.net))
    for name, spec in sorted(specs.items()):
        _evidence(spec, "terminals")
        keys = spec["terminals"]
        if (not name.strip() or not isinstance(keys, list) or len(keys) != 2 or keys[0] == keys[1]
                or not all(isinstance(k, str) and len(pins[k]) == 1 for k in keys)):
            raise ValueError("dc_sources needs pairs of distinct, unambiguous connected terminals")
        a, b = (pins[k][0] for k in keys)
        yield dict(name=name, nets=[a[1], b[1]], **spec), a[0] if a[0] == b[0] else None


def _reach(net, by_net, parts, skip):
    reached, used, queue = {net}, {skip}, [net]
    while queue:
        for ref in by_net[queue.pop()] - used:
            used.add(ref)
            for n in parts[ref].nets - reached:
                reached.add(n)
                queue.append(n)
    return reached


def survey(board, specs=None, roles=None):
    from haslam.circuit.netlist import Netlist
    nl = Netlist.from_board(board)
    counts = Counter(p.refdes for p in nl.parts.values())
    roles = roles or {}
    sources = list(_declared({} if specs is None else specs, nl, counts))
    excluded = {src for _, src in sources}
    by_net, opened = defaultdict(set), {}
    findings = []
    for ref, p in sorted(nl.parts.items()):
        declared = roles.get(ref)
        kind = declared or {"C":"capacitor", "L":"inductor"}.get(p.prefix)
        unit = _unit(p)
        if (not p.dnp and len(p.active_pins()) == 2 and
                (kind, unit) in {("inductor", "F"), ("capacitor", "H")}):
            findings.append(dict(kind="unit_disagreement", ref=ref, value=p.value, expected=kind,
                                 basis="role" if declared else "reference prefix",
                                 question="Confirm the part identity and units in the schematic and BOM."))
        # Do not use a contradictory reference to rule out a DC connection.
        if p.dnp or (kind == "capacitor" and len(p.active_pins()) == 2 and unit != "H"):
            opened[ref] = "DNP" if p.dnp else "capacitor"
            continue
        for n in p.nets:
            by_net[n].add(ref)
        if (p.prefix in {"BT", "BAT"} and len(p.active_pins()) == 2 and not declared
                and counts[p.refdes] == 1 and ref not in excluded):
            pins = p.active_pins()
            if (set(k.fn for k in pins) == {"+", "-"} or
                    re.search(r"battery|cell[_ ]?holder", p.value+" "+p.lib_id, re.I)):
                sources.append((dict(name=ref, confidence="inferred", source="two-terminal battery",
                                     terminals=[f"{ref}.{k.number}" for k in pins],
                                     nets=[k.net for k in pins]), ref))
    results = []
    for row, skip in sources:
        a, b = row["nets"]
        if a == b:
            status = "same_net"
            findings.append(dict(kind=status, **row, question="Check whether the source pins share a net."))
        else:
            reach = _reach(a, by_net, nl.parts, skip)
            status = "possible" if b in reach else "no_board_dc_path"
            if b not in reach:
                other = _reach(b, by_net, nl.parts, skip)
                boundary = [dict(ref=r, kind=kind, nets=sorted(nl.parts[r].nets))
                            for r, kind in opened.items() if any(nl.parts[r].nets & s and
                            nl.parts[r].nets - s for s in (reach, other))]
                findings.append(dict(kind=status, **row, boundary=boundary,
                                     question="Check external links, population and DC return before routing."))
        results.append(dict(**row, status=status))
    return dict(sources=results, findings=findings,
                scope="Necessary DC topology only. Omit the source part for a same-part pair. "
                      "Two-pin capacitors and DNP are open. Other parts may connect any pins. "
                      "No bias, direction, impedance, external wiring or functionality is verified.")


def notice(report, out):
    """One small witness, even if the full inspection has many sources."""
    audit = report.get("circuit", report.get("inspect", {}).get("circuit", {}))
    if issues := audit.get("findings"):
        first = min(issues, key=lambda r: r["kind"] == "unit_disagreement")
        out["circuit_review"] = dict(count=len(issues), first=first, scope=audit["scope"])
