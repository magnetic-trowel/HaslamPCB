# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate rankings that change on an independent DC support.

Hold every non-DC term fixed. The subtotal stress is a sensitivity experiment,
never a replacement electrical solve or a new weight in the Pareto test.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import contacts10
import lock10 as lock
import origins10
from run10 import independent
import score10


def sign(delta):
    return "lower" if delta < 0 else "higher" if delta > 0 else "equal"


def opposite(a,b):
    return {a,b} == {"lower","higher"}


def validate(folder, timing, module):
    tag = lock.digest([timing["programs"],lock.sha(origins10.__file__),lock.sha(module.__file__)])
    source = lock.read(folder/"source.json")
    if source != dict(code=tag, manifest_sha256=timing["manifest_sha256"]):
        raise ValueError("secondary pass does not match this primary run")

    def read(key):
        item = lock.read(folder/(key+".json"))
        token = item.pop("sha256")
        if token != lock.digest(item) or item["code"] != tag or item["job"] != key:
            raise ValueError("changed secondary receipt")
        return item["result"]
    return read


def local_models(contact):
    """Aggregate comparable driven-rail power with no net counted twice."""
    values, pitches, gaps = {}, {}, []
    rails = contact["rails"]
    for net,r in rails.items():
        if "samples" not in r:
            gaps.append([net, "contact missing"])
            continue
        if r["distinct_triangle_meshes"] < 2:
            gaps.append([net, "triangle support incomplete or repeated"])
        pitches[net] = []
        for i,s in enumerate(r["samples"]):
            pitches[net].append(s["pitch_mm"])
            if "triangle" in s:
                values.setdefault(f"triangle-{i}", {})[net] = s["triangle"]["loss_W"]
            for model in ("land","wall"):
                for j,x in enumerate(s["fv"].get(model,s["fv"]["land"])):
                    values.setdefault(f"{model}-{i}-{j}", {})[net] = x["loss_W"]
    return ({k:sum(q.values()) for k,q in values.items() if q.keys() == rails.keys()},
            pitches, gaps)


def totals(row, origins, contact):
    compact, pitches, gaps = local_models(contact)
    extra = {k:q["peec"]["median"]-row["axes"]["dc_W"]["peec"]["median"]
             for k,q in row["projection"].items() if "peec" in q}
    values = {}
    for grid in origins["grids"]:
        pitch = grid["pitch_mm"]
        for phase in ("original","half"):
            x = grid[phase]
            if "unsupported" in x:
                gaps.append([pitch,phase,"topology or solve unsupported"])
                continue
            primary = {k:x[k] for k in ("max_drop_V","concentration_A_mm2")}
            dc = x["loss_W"]
            replaced = sum(x["rail_W"][net] for net in contact["rails"])
            for tag,loss in {"native":dc, **{k:dc-replaced+v for k,v in compact.items()}}.items():
                result = {"dc_W":loss}
                if tag == "native":
                    result.update(primary)
                result.update({"subtotal/"+k:loss+w for k,w in extra.items()})
                values[pitch,phase,tag] = result
    return values, pitches, gaps


def pair(a, b, phase, contact):
    standard = score10.compare(a,b)
    out = dict(board=a["board"], seed=a["seed"], left=a["arm"], right=b["arm"],
               primary=standard["outcome"], axes={}, gaps=[])
    if not standard["both_clean"] or standard["outcome"] == "same-artifact":
        return out
    required = ("dc_W", "max_drop_V", "concentration_A_mm2")
    if standard.get("support_mismatch") or any(
            "peec" not in row["axes"].get(axis,{}) for row in (a,b) for axis in required):
        out["gaps"].append("primary nodal support unavailable")
        return out
    if standard["outcome"] == "incomplete":
        # A missing thermal or electric axis must not hide a DC reversal.
        out["gaps"].append("incomplete primary coverage")
    x,p,u = totals(a,phase(a["job"]),contact(a["job"]))
    y,q,v = totals(b,phase(b["job"]),contact(b["job"]))
    out["gaps"].extend(u + v)
    if p != q:
        out["gaps"].append("different local mesh sizes")
    out["local_pitches_mm"] = [p,q]
    if x.keys() != y.keys():
        out["gaps"].append("different available stress cases")
    for name in ("dc_W","max_drop_V","concentration_A_mm2", *(
            "subtotal/"+k for k in sorted(a["projection"].keys() & b["projection"].keys()))):
        if name.startswith("subtotal/"):
            mode = name.split("/",1)[1]
            first,second = a["projection"][mode],b["projection"][mode]
            supported = standard["subtotal"][mode]
        else:
            first,second = a["axes"][name],b["axes"][name]
            supported = standard["direction"][name]
        baseline = first["peec"]["median"]-second["peec"]["median"]
        sensitivity = out["axes"][name] = dict(
            primary_direction=supported, nominal_delta=baseline, trials=[],
            any_origin_reversal=False, any_contact_reversal=False,
            primary_sign_reversal=False, nominal_sign_reversal=False)
        for k in sorted(x.keys() & y.keys()):
            pitch,origin,model = k
            if name not in x[k] or name not in y[k]:
                continue
            d = x[k][name]-y[k][name]
            direction = sign(d)
            check = dict(pitch_mm=pitch, origin=origin, contact=model, delta=d, direction=direction)
            sensitivity["trials"].append(check)
            sensitivity["primary_sign_reversal"] |= opposite(direction,supported)
            sensitivity["nominal_sign_reversal"] |= opposite(direction,sign(baseline))
            other = (pitch,"original",model)
            if origin == "half" and other in x and other in y:
                ref = sign(x[other][name]-y[other][name])
                sensitivity["any_origin_reversal"] |= opposite(direction,ref)
            other = (pitch,origin,"native")
            if model != "native" and other in x and other in y:
                ref = sign(x[other][name]-y[other][name])
                sensitivity["any_contact_reversal"] |= opposite(direction,ref)
    return out


def report(primary, origins, contacts, baseline):
    independent()
    scores = score10.score(primary)
    timing = lock.read(primary/"field-timing.json")
    if timing["manifest_sha256"] != scores["manifest_sha256"]:
        raise ValueError("changed primary identity")
    phase = validate(origins,timing,origins10)
    contact = validate(contacts,timing,contacts10)
    base = {(c["board"],c["seed"]):c for c in scores["candidates"]
            if c["arm"] == baseline and c["chosen"]}
    if not base:
        raise ValueError("no selected baseline")
    rows = []
    for c in scores["candidates"]:
        if c["chosen"] and c["arm"] != baseline:
            key = c["board"],c["seed"]
            if key in base:
                rows.append(pair(c,base[key],phase,contact))
    return dict(program_sha256=lock.sha(__file__), manifest_sha256=scores["manifest_sha256"],
                comparisons=rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary", type=Path)
    ap.add_argument("origins", type=Path)
    ap.add_argument("contacts", type=Path)
    ap.add_argument("baseline")
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    evidence = report(args.primary,args.origins,args.contacts,args.baseline)
    lock.write(args.output,evidence)
    print(Counter(q["primary"] for q in evidence["comparisons"]))
