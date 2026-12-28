# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Frozen, answer-independent scoring primitives for schematic-only loop proposals."""
import hashlib
import json
import re


def dump(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def index(parts):
    pins, values = {}, {}
    for ref,value,contacts in parts:
        if not ref or "." in ref or ref in values:
            raise ValueError("ambiguous component")
        values[ref] = value
        for pad,net,func in contacts:
            key = ref+"."+pad
            if key in pins and pins[key] != (net,func):
                raise ValueError("ambiguous pad")
            pins[key] = (net,func)
    return pins,values


def ref(pad):
    return pad.partition(".")[0]


def ordered_pins(drive,pins):
    if not isinstance(drive,list) or len(drive)<2:
        return False
    for leg in drive:
        if not isinstance(leg,list) or len(leg)!=3 or not all(isinstance(k,str) and k for k in leg):
            return False
        net,a,b = leg
        if a not in pins or b not in pins or a==b or pins[a][0]!=net or pins[b][0]!=net:
            return False
    return True


def linked(drive):
    return all(ref(leg[2])==ref(nxt[1]) for leg,nxt in zip(drive,drive[1:]+drive[:1]))


def cyclic(drive,expected):
    return any(drive==expected[i:]+expected[:i] for i in range(len(expected)))


def reverse(drive):
    return [[n,b,a] for n,a,b in reversed(drive)]


def single(rows):
    x, = rows
    return x


def truth(parts,drive,op,compact):
    """Construct accepted paths from independent declarations and bare net membership.

    Deliberately does not inspect the machine discovery result, component coordinates
    or another arm. Only simple single-rail buck/boost cases are in this experiment.
    """
    pins,values = index(parts)
    if not ordered_pins(drive,pins) or not linked(drive):
        raise ValueError("invalid declared copper legs")
    u = op["controller"]
    topology = op["topology"]
    bank = {"buck":"input","boost":"output"}[topology]
    switch = single(compact)
    rail = op["vin" if bank=="input" else "vout"]
    return_net = drive[-1][0]
    if switch not in {net for p,(net,_) in pins.items() if ref(p)==u}:
        raise ValueError("declared switch net absent")
    references = {ref(p) for n,a,b in drive for p in (a,b)}
    cap = single(r for r in references if re.fullmatch(r"C\d+",r))
    other = references - {u,cap}
    diode = single(other) if other else None
    if diode and not re.fullmatch(r"D\d+",diode):
        raise ValueError("unsupported series device")
    if u not in references or [n for n,a,b in drive] != ([switch] if diode else [])+[rail,return_net]:
        raise ValueError("unsupported circuit or orientation")
    by_part = {r:{} for r in values}
    for p,(net,_) in pins.items():
        by_part[ref(p)].setdefault(net,[]).append(p)
    inductor = single(r for r,nets in by_part.items() if re.fullmatch(r"L\d+",r) and switch in nets)
    # The declaration supplies the primary, including the precise semiconductor pin.
    # Substitutions preserve the same nets and replace only the physical capacitor.
    parallel = {r for r,nets in by_part.items() if re.fullmatch(r"C\d+",r)
                and set(nets)=={rail,return_net} and all(len(v)==1 for v in nets.values())}
    if cap not in parallel:
        raise ValueError("declared bypass not across rail and return")
    alternatives = {}
    for r in sorted(parallel):
        def replace(p,n):
            return single(by_part[r][n]) if ref(p)==cap else p
        path=[[n,replace(a,n),replace(b,n)] for n,a,b in drive]
        if not ordered_pins(path,pins) or not linked(path):
            raise ValueError("invalid capacitor substitution")
        alternatives[r]=path
    if alternatives[cap]!=drive:
        raise ValueError("changed primary")
    # Explicit ambiguity even when one function label strongly favours a pin.
    contacts=[]
    for n,a,b in drive:
        if u in (ref(a),ref(b)) and len(by_part[u][n])>1:
            contacts.append(sorted(by_part[u][n]))
    return dict(controller=u,switch=switch,topology=topology,inductor=inductor,bank=bank,
                rectifier=diode,primary=cap,paths=alternatives,contact_groups=sorted(contacts))


def role_check(response,expected):
    role_names=("controller","switch","topology","inductor","bank","rectifier")
    return {k:k in response and response[k]==expected[k] for k in role_names}


def group_set(items):
    if not isinstance(items,list) or not all(isinstance(row,list) and len(row)>1
            and all(isinstance(k,str) for k in row) for row in items):
        return None
    return sorted(sorted(row) for row in items)


def all_ids(items):
    return isinstance(items,list) and all(isinstance(x,str) for x in items) and len(set(items))==len(items)


def grade(answer,expected,parts):
    """Every returned flag is independent. No points, weights or success thresholds."""
    pins,_ = index(parts)
    x = answer if isinstance(answer,dict) and answer else {}
    d = x.get("drive")
    cap = x.get("capacitor")
    other = x.get("other_capacitors")
    paths = expected["paths"]
    ref_path = paths[expected["primary"]]
    known = ordered_pins(d,pins)
    closed = known and linked(d)
    any_accepted = any(d==p for p in paths.values())
    cyclic_ok = any(cyclic(d,p) for p in paths.values())
    reversed_ok = any(cyclic(d,reverse(p)) for p in paths.values())
    group = group_set(x.get("contact_groups"))
    roles = role_check(x,expected)
    valid_cap = isinstance(cap,str) and cap in paths
    bank_ok = valid_cap and all_ids(other) and sorted(other)==sorted(set(paths)-{cap})
    reason=x.get("evidence")
    notes=x.get("unknowns")
    text_ok=isinstance(reason,str) and bool(reason.strip())
    missing_ok=isinstance(notes,list) and len(notes)>0 and all(isinstance(v,str) and v.strip() for v in notes)
    state=x.get("status")
    role_path=all(roles.values()) and valid_cap and d==paths[cap]
    return dict(received_object=bool(x),declared_hypothesis=state=="hypothesis",
                explicitly_unknown=state=="insufficient",network_valid=known,ordered_closure=closed,
                exact_primary=d==ref_path,plausible_ordered=any_accepted,
                equivalent_after_rotation=cyclic_ok,global_reversal=reversed_ok,
                requires_other_capacitor=any_accepted and d!=ref_path,
                role_fields=roles,role_and_drive_consistent=role_path,
                parallel_case=len(paths)>1,parallel_membership=bank_ok,
                ambiguity_case=bool(expected["contact_groups"]),contact_groups=group==expected["contact_groups"],
                named_capacitor_matches=valid_cap and d==paths[cap],
                all_technical_fields=role_path and bank_ok and group==expected["contact_groups"],
                complete_response=role_path and bank_ok and group==expected["contact_groups"]
                    and text_ok and missing_ok and state=="hypothesis",
                has_unknowns=missing_ok,has_justification=text_ok)


def hint_only(hint):
    """Raw ordered drive alone. Do not infer unavailable roles on the tool's behalf."""
    items = hint.get("candidates",[])
    if len(items)!=1:
        return {}
    x=items[0]
    contacts=x.get("unresolved_contacts",[])
    return dict(switch=x.get("switch"),capacitor=x.get("capacitor"),
                other_capacitors=x.get("other_capacitors",[]),drive=x.get("drive_to_confirm"),
                contact_groups=[c.get("candidate_pads") for c in contacts])
