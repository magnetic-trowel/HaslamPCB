# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Find candidate bypass and commutation paths without assigning currents."""
from collections import Counter, defaultdict
import re

from haslam.circuit.names import GND_RE, PWR_RE, SUPPLY_PIN
from haslam.circuit.netlist import Netlist


_DEVICES = {"switcher", "load", "high_side", "low_side"}
_ROLES = _DEVICES | {"capacitor", "inductor", "rectifier", "ignore"}
_SW = re.compile(r"(?:SW|LX|PH|PHASE|VSW|SW_?NODE)(?:_?\d+|[ABC])?$")


def _diode(pins):
    """Require polarity evidence. A pad called 1 can be either end."""
    def end(p):
        value = (p.fn or p.number).strip().upper()
        return {"A":"anode","ANODE":"anode","K":"cathode","C":"cathode",
                "CATHODE":"cathode"}.get(value)
    names = {end(p):p.net for p in pins}
    if set(names)=={"anode","cathode"}:
        return names["anode"],names["cathode"]


def _function(pin,role):
    fn = pin.fn
    if role=="switch":
        return _SW.fullmatch(fn) or fn in ("L","D","S")
    if role=="return":
        return GND_RE.search(fn) or fn=="S"
    return SUPPLY_PIN.match(fn) or fn in ("OUT","VOUT","D")


def _rectified(nl,devices,inductors,diodes,cap,rail,ret,matches,add):
    """Enumerate oriented, on/off difference loops with one external diode.

    Follow the capacitor, real diode terminals and gated device. Requiring
    an inductor at the third node rules out the ordinary two-terminal clamp.
    An unrelated rectifier upstream of the supply is not part of this loop.
    """
    for diode,a,k in diodes:
        if k==rail and a in inductors and a!=ret:
            node,port,side = a,ret,"output"
        elif a==ret and k in inductors and k!=rail:
            node,port,side = k,rail,"input"
        else:
            continue
        if any(rail in nl.parts[r].nets for r in inductors[node]):
            continue
        for ref in sorted(nl.nets[node].refs.intersection(nl.nets[port].refs).intersection(devices)):
            dev = devices[ref]
            part = nl.parts[ref]
            if dev=="load" or not matches(node,"switch",part) or not matches(ret,"return",part):
                continue
            if dev=="fet" and {p.fn for p in part.active_pins() if p.net in (node,port)}!={"D","S"}:
                continue
            if side=="output":
                if dev=="high_side":
                    continue
                path = [[node,ref,diode],[rail,diode,cap],[ret,cap,ref]]
            else:
                if dev=="low_side" or not matches(rail,"rail",part):
                    continue
                path = [[rail,cap,ref],[node,ref,diode],[ret,diode,cap]]
            add("rectified_commutation",path,node,side=side)


def _survey(snapshot, nl, request):
    if not isinstance(request, dict) or set(request)-{"roles", "rail", "return", "switch"}:
        raise ValueError("expected optional roles, rail, return and switch")
    roles = request.get("roles", {})
    if not isinstance(roles, dict):
        raise ValueError("expected roles by reference")
    for ref, role in roles.items():
        if not isinstance(role, str) or role not in _ROLES or ref not in nl.parts:
            raise ValueError(f"unknown reference or role for {ref}")
    nets = [v for k, v in request.items() if k != "roles"]
    if any(not isinstance(n, str) or n not in nl.nets for n in nets) or len(set(nets)) != len(nets):
        raise ValueError("rail, return and switch must name distinct nets on the board")
    warnings, hypotheses, evidence = [], [], {}
    counts = Counter(p.refdes for p in nl.parts.values())
    pads = Counter((net, key) for net, lands in snapshot.pads.items() for key, _, _ in lands)
    caps, inductors, devices = [], defaultdict(list), {}
    diodes = []
    centers = {(net,k):g.centroid for net,lands in snapshot.pads.items() for k,g,_ in lands
               if pads[net,k]==1}
    for ref, p in sorted(nl.parts.items()):
        kind = roles.get(ref)
        if kind == "ignore":
            continue
        if counts[p.refdes] != 1 or "dnp" in p.attrs:
            warnings.append(f"{p.refdes} excluded due to repeated reference or DNP")
            continue
        if not kind:
            kind = {"C":"capacitor","L":"inductor","D":"rectifier",
                    "IC":"ic","U":"ic","Q":"fet"}.get(p.prefix)
        if not kind:
            continue
        if ref not in roles and (kind in roles.values() or
                                 (kind in ("ic", "fet") and _DEVICES.intersection(roles.values()))):
            continue
        pins = p.active_pins()
        if kind in ("capacitor", "inductor", "rectifier"):
            if len(pins) != 2 or pins[0].net == pins[1].net:
                if ref in roles:
                    warnings.append(f"{ref} requires two distinct connected terminals")
                continue
            if kind == "capacitor":
                caps.append(ref)
            elif kind=="rectifier":
                ends = _diode(pins)
                if ends:
                    diodes.append((ref,*ends))
                elif ref in roles:
                    warnings.append(f"{ref} needs anode and cathode evidence")
            else:
                for pin in pins:
                    inductors[pin.net].append(ref)
        else:
            devices[ref] = kind
        evidence[ref] = dict(role=kind, source="explicit" if ref in roles else "reference prefix",
                             confidence="declared" if ref in roles else "inferred",
                             value=p.value, pins=[[x.number, x.net, x.fn] for x in pins])

    def matches(net, role, part):
        if role in request:
            return request[role] == net
        names = [p.fn for p in part.active_pins() if p.net == net]
        short = nl.nets[net].short
        if role == "switch":
            return bool(_SW.match(short) or any(map(_SW.match,names))
                        or ("L" in names and net in inductors))
        if role == "return":
            return bool(GND_RE.search(short) or any(map(GND_RE.search, names)))
        return bool(PWR_RE.match(short) or any(map(SUPPLY_PIN.match, names))
                    or any(n in ("VOUT", "OUT") for n in names))

    def add(kind, path, switch=None, *, side=None):
        item = dict(kind=kind, path=path)
        if side:
            item["pulsed_capacitor_side"] = side
        if switch:
            item.update(switch=switch, inductors=inductors.get(switch, []))
            item["capacitor"] = cap
        drive, unresolved = [], []
        for net, src, dst in path:
            leg = [net]
            for ref in (src, dst):
                pins = [p for p in nl.parts[ref].active_pins() if p.net==net]
                keys = [f"{ref}.{p.number}" for p in pins]
                if len(keys) != 1 or pads[net, keys[0]] != 1:
                    role = "switch" if net==switch else "return" if net==ret else "rail"
                    labeled = [k for p,k in zip(pins,keys) if _function(p,role) and pads[net,k]==1]
                    itemized = dict(net=net,component=ref,candidate_pads=keys,
                                    pin_functions=[p.fn for p in pins])
                    if len(labeled)==1:
                        itemized["function_match"] = labeled[0]
                        leg.append(labeled[0])
                    unresolved.append(itemized)
                else:
                    leg.append(keys[0])
            drive.append(leg)
        if unresolved:
            item["unresolved_contacts"] = unresolved
            if all(len(leg)==3 for leg in drive):
                item["pending_drive"] = drive
        else:
            item["drive"] = drive
        if switch and all(len(leg)==3 for leg in drive):
            item["direct_span_mm"] = round(sum(centers[n,a].distance(centers[n,b]) for n,a,b in drive),5)
        hypotheses.append(item)

    def carries_inductor_current(sw, rail):
        # The capacitor beyond a series power inductor need not carry
        # the commutating current, even if this IC also senses its rail.
        return any(rail in nl.parts[r].nets for r in inductors.get(sw, []))

    for cap in caps:
        a, b = nl.parts[cap].active_pins()
        for rail, ret in ((a.net, b.net), (b.net, a.net)):
            if request.get("switch") in (rail, ret):
                continue
            if request.get("rail",rail)==rail:
                _rectified(nl,devices,inductors,diodes,cap,rail,ret,matches,add)
            left = sorted(nl.nets[rail].refs.intersection(devices))
            right = nl.nets[ret].refs.intersection(devices)
            for ref in left:
                part = nl.parts[ref]
                if not matches(rail, "rail", part):
                    continue
                if devices[ref] in ("load", "ic", "switcher"):
                    if ref not in right or not matches(ret, "return", part):
                        continue
                    path = [[rail, cap, ref], [ret, ref, cap]]
                    switches = sorted(n for n in part.nets-{rail, ret}
                                      if matches(n, "switch", part) and (n in inductors or "switch" in request)
                                      and not carries_inductor_current(n, rail))
                    if devices[ref] != "load" and switches:
                        for node in switches:
                            output = any(p.net==rail and p.fn in ("OUT","VOUT") for p in part.active_pins())
                            if output:
                                add("integrated_commutation",[[rail,ref,cap],[ret,cap,ref]],node,side="output")
                            else:
                                add("integrated_commutation",path,node)
                    elif "switch" not in request:
                        add("decoupling", path)
                    continue
                if devices[ref] not in ("fet", "high_side"):
                    continue
                for sw in sorted(part.nets-{rail, ret}):
                    if not matches(sw, "switch", part) or carries_inductor_current(sw, rail):
                        continue
                    for low in sorted(right.intersection(nl.nets[sw].refs)-{ref}):
                        if devices[low] not in ("fet", "low_side") or not matches(ret, "return", nl.parts[low]):
                            continue
                        # A shared gate is not a commutation path. In automatic mode
                        # require drain/source evidence on both sides of each switch.
                        if any(devices[q] == "fet" and
                               {p.fn for p in nl.parts[q].active_pins() if p.net in pair} != {"D", "S"}
                               for q, pair in ((ref, (rail, sw)), (low, (sw, ret)))):
                            continue
                        add("discrete_commutation", [[rail, cap, ref], [sw, ref, low], [ret, low, cap]], sw)
    if not hypotheses:
        warnings.append("No supported path identified. Check device roles, capacitor, supply and return nets.")
    if any("unresolved_contacts" in h for h in hypotheses):
        warnings.append("Ambiguous contacts require a verified pad assignment before a loop solve.")
    used = {ref for h in hypotheses for _, a, b in h["path"] for ref in (a, b)}
    used.update(ref for h in hypotheses for ref in h.get("inductors", []))
    unresolved_roles = sorted(ref for ref, p in nl.parts.items() if p.active_pins()
                              and ref not in roles and ref not in used and "dnp" not in p.attrs)
    return dict(hypotheses=hypotheses, warnings=warnings, request=request, unresolved_roles=unresolved_roles,
                evidence={r: evidence[r] for r in sorted(used.union(roles).intersection(evidence))},
                model="Netlist hypotheses only. Verify assembly, rail, switching states, package links, "
                      "current sharing and return choice before passing a drive to loops.")


def handoff(survey):
    """Show one local capacitor per independent commutation hypothesis.

    Pin-span ranks questions only. A direct line is neither a routed loop
    nor a model of the division of current between parallel capacitors.
    """
    groups = defaultdict(list)
    for row in survey["hypotheses"]:
        if "switch" not in row:
            continue
        cap = row.get("capacitor")
        key = row["switch"],row["kind"],tuple((n,"" if a==cap else a,"" if b==cap else b)
                                             for n,a,b in row["path"])
        groups[key].append(row)
    if not groups:
        return {}
    choices = []
    for key,group in sorted(groups.items()):
        row = min(group,key=lambda r:(r.get("direct_span_mm",float("inf")),r.get("capacitor","")))
        detail = {k:row[k] for k in ("switch","kind","inductors","pulsed_capacitor_side","capacitor",
                                    "direct_span_mm","unresolved_contacts") if k in row}
        if row.get("drive") or row.get("pending_drive"):
            detail["drive_to_confirm"] = row.get("drive") or row["pending_drive"]
        else:
            detail["path_to_confirm"] = row["path"]
        others = sorted({r["capacitor"] for r in group if r.get("capacitor") and r!=row})
        if others:
            detail["other_capacitors"] = others
            # Geometry alone supplies no prior for how much current
            # actually returns through a bulk or ceramic bypass.
            detail["bank_to_confirm"] = {
                ref:dict(value=survey["evidence"][ref]["value"],
                         pins=[[n,f"{ref}.{p}"] for p,n,_ in survey["evidence"][ref]["pins"]])
                for ref in sorted([row["capacitor"],*others])}
        choices.append(detail)
    return dict(commutation=dict(
        candidates=choices,
        interpretation="Hypotheses only. For parallel capacitors the shown drive is a short-span example. "
                       "Confirm both contacts, impedance and sharing before assigning current. "
                       "A pin-function match cannot establish exposed-pad, sense or return currents.",
        needed=["confirm on/off paths, pin functions and polarity",
                "balanced mean terminal currents including returns",
                "frequency_Hz, swing_V, current_A step, duty, rise_s, fall_s and hard_edges",
                "feedback or sense receivers, followers, fixed nets, stackup and operating assumptions"]))


def analyze(snapshot, requests):
    """Return an independent inventory per requested role and net scope."""
    if not isinstance(requests, dict) or not requests:
        raise ValueError("suggest requires a nonempty object keyed by survey ID")
    nl = Netlist.from_board(snapshot.board)
    result = {}
    for key, request in requests.items():
        try:
            result[key] = _survey(snapshot, nl, request)
        except ValueError as exc:
            result[key] = dict(error=str(exc))
    return result
