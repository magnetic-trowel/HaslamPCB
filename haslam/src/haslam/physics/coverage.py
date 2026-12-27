# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Plan from circuit facts before solving. Recheck physical witnesses before ranking."""
from math import isfinite
import re

SCHEMA = "haslam.physics/1"


def host_plan(board, brief, facts, sources, observers, dc, corners, *, diagnostic=False):
    cells = {"cell:"+s["id"]: s for s in brief.get("structures", ())
             if s.get("kind")=="commutation_cell"}
    # Stated cells are an independent backstop against a lost recognizer.
    for key in facts.get("cells", {}):
        cells.setdefault(key if key.startswith("cell:cell:") else "cell:"+key, {})
    for s in sources:
        if s.kind=="cell":
            cells.setdefault(s.name, {})
    need = []
    from haslam.circuit.roles import BRIDGE_OUTPUT
    # A grouped brief must not let an unexcited motor output count as solved.
    expected_outputs = {net for c in cells.values() for net in
                        (c.get("bridge") or {}).get("sw_nets",())
                        if (c.get("bridge") or {}).get("type")=="integrated"}
    actual_outputs = {getattr(s,"meta",{}).get("sw") for s in sources if s.kind=="cell"}
    for net in expected_outputs-actual_outputs:
        need.append(["unresolved_switch",net])
    for name, cell in cells.items():
        for axis in ("hotloop","loss.loop","loss.loop_ac","overshoot.peak"):
            need.append([axis,name])
        if cell.get("inductor"):
            need.append(["loss.copper_ac",name])
        if cell.get("sw") or any(s.name==name and s.meta.get("sw") for s in sources):
            need.append(["loss.swnode",name])
    if (dc and (dc.loads or dc.self_loads)) or any(c.get("inductor") for c in cells.values()):
        parts = brief.get("parts",{}).values()
        components = any(p.get("kind") in {"ic","module","transistor","diode","regulator"}
                         for p in parts)
        thermal_axis = "temp.junction" if cells or components else "heat.track"
        need.extend([["loss.copper",None],[thermal_axis,None]])
    for s in sources:
        if s.kind!="cell":
            need.append(["response",s.name])
    if sources and any(o.kind=="victim" for o in observers):
        need.extend(["pickup.peak",s.name] for s in sources)
    # An inferred regulator on a switch-labelled inductor cannot silently
    # degrade to DC just because no source could be constructed.
    parts = {p["ref"]:p for p in brief.get("parts",{}).values()}
    inductors = {p.net for f in board.footprints if parts.get(f.ref,{}).get("kind")=="inductor"
                 for p in f.pads if p.net}
    known = {c.get("sw") for c in cells.values()}
    for f in board.footprints:
        info = parts.get(f.ref,{})
        if info.get("subtype")=="motor_driver" and not info.get("dnp"):
            for net in {p.net for p in f.pads if p.net and BRIDGE_OUTPUT.fullmatch(
                    getattr(p,"pinfunction",None) or "")}-actual_outputs:
                if not net.startswith("unconnected-"):
                    need.append(["unresolved_switch",f.ref+"@"+net])
        if info.get("kind")!="ic":
            continue
        for net in ({p.net for p in f.pads} & inductors) - known:
            if re.fullmatch(r"(SW|LX|PH)\d*",net.split("/")[-1],re.I):
                need.append(["unresolved_switch",f.ref+"@"+net])
    return dict(required=sorted(need,key=str),corners=corners,diagnostic=diagnostic)


def valid(values, count):
    return bool(values) and len(values)==count and all(isinstance(v,(int,float)) and isfinite(v) for v in values)


def audit(ev, plan):
    if plan.get("wideband"):
        return wideband_audit(ev,plan)
    observed = {}
    missing = []
    n = plan["corners"]
    for axis,source in plan["required"]:
        key = axis+("/"+source if source else "")
        if axis=="hotloop":
            rows = [r for r in ev.get("cells",[]) if r["source"]==source and r.get("state")=="ok"
                    and 0 < r.get("L_loop_nH",0) < float("inf")]
        else:
            rows = []
            for ob in ev.get("observations",[]):
                scope = ob.get("scope",{})
                if source and scope.get("source")!=source:
                    continue
                if axis!="response" and ob["id"]!=axis:
                    continue
                if ob.get("open") or ob.get("invalid_why") or not valid(ob.get("values"),n):
                    continue
                if axis=="loss.loop_ac":
                    hs = scope.get("R_harmonics_mohm",[])
                    if len(hs)<2 or not valid(hs,len(hs)) or min(hs)<0:
                        continue
                if axis=="loss.swnode" and not any((ev.get("capacitive") or {}).values()):
                    continue
                rows.append(ob)
        if rows:
            observed[key] = len(rows)
        else:
            missing.append(key)
    if plan["diagnostic"]:
        missing.append("diagnostic-only")
    if not observed and not missing:
        missing.append("no operating model")
    return dict(schema=SCHEMA,plan=plan,observed=observed,missing=missing,complete=not missing)


def finish(ev,plan):
    receipt = ev["capabilities"] = audit(ev,plan)
    if receipt["missing"] and not plan["diagnostic"]:
        total = ev["total"]
        total.update(complete=False,not_computed=list(total.get("not_computed",[]))+
                     ["physics/"+k for k in receipt["missing"]],robust=None,typical=None,p90=None,worst=None,best=None)
    return ev


def verified(ev):
    receipt = ev.get("capabilities") or {}
    try:
        return (receipt.get("schema")==SCHEMA and "plan" in receipt
                and receipt==audit(ev,receipt["plan"]) and receipt["complete"])
    except (KeyError,TypeError,AttributeError,ValueError):
        return False


def check_recipe(recipe):
    """A host may bind only a measured export from the supported power search."""
    from haslam.optimization import CoverageError
    from math import isclose
    try:
        winner = recipe["selection"]["choices"][0]
        proof = winner["physics"]
        event = proof["operators"]["battery_buck"]
        evidence = event["evidence"]
        sample, = evidence["observations"]
        axes = ("battery_W","inverse_hours","ripple_V","loop_H","droop_V","peak_A")
        valid_export = (proof["schema"]==SCHEMA and proof["complete"] and event["status"]=="ran"
                        and sample["ports"]==4 and sample["charges"]>0 and sample["efficiency_points"]>0
                        and sample["controller"]==winner["design"]["part"]
                        and sample["coil"]==winner["design"]["coil"] and len(sample["digest"])==64
                        and all(len(evidence["intervals"][axis])==2 and
                                all(isclose(value,winner["metrics"][axis],rel_tol=1e-5,abs_tol=1e-14)
                                    for value in evidence["intervals"][axis]) for axis in axes))
    except (KeyError,TypeError,ValueError,IndexError):
        valid_export = False
    if not valid_export:
        raise CoverageError("Missing or inconsistent battery model export")


def wideband_audit(ev, plan):
    """The broadband solver integrates harmonics directly, without cell windows."""
    observed, missing = {}, []
    model = ev["model"]
    for key in plan["required"]:
        if key=="reduction":
            ok = model["order"]>0 and bool(model["snapshots"]) and model["converged"]
        elif key=="skin":
            ok = model["skin_correction"]["on"]
        elif key=="electrostatic":
            ok = ev["coupling_elements"]>0
        elif key in ("dc","thermal"):
            ok = ev["solved_rows"][key]>0
        else:
            ok = valid(ev["harmonic_W"].get(key),plan["corners"])
        if ok:
            observed[key] = True
        else:
            missing.append(key)
    if plan["diagnostic"]:
        missing.append("diagnostic-only")
    return dict(schema=SCHEMA,plan=plan,observed=observed,missing=missing,complete=not missing)


def comparable(evaluations):
    """A missing solver cannot erase the corresponding term for all contenders."""
    expected = None
    for ev in evaluations:
        if not verified(ev) or not ev.get("total",{}).get("complete"):
            raise ValueError("Comparison requires complete physics evidence for every layout")
        plan = ev["capabilities"]["plan"]
        if expected is not None and plan!=expected:
            raise ValueError("Different physics obligations across layouts")
        expected = plan
