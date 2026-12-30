# SPDX-License-Identifier: GPL-3.0-or-later
"""Read an attempt without treating process status or claimed DRC as authority."""
from collections import Counter,defaultdict,deque
import re
import json
from hashlib import sha256
import math
from sys import float_info

from .summary import digest,_object


def _num(n):
    return type(n) in (int,float) and -float_info.max<=n<=float_info.max


def _kind(tag):
    # Never forward file names, sentences or text from layout items.
    return tag if isinstance(tag,str) and re.fullmatch("[a-z][a-z0-9_]{0,79}",tag) else "other"


def _markers(items):
    pts=[]
    for item in items if isinstance(items,list) else ():
        pos=item.get("pos") if isinstance(item,dict) else None
        if isinstance(pos,dict) and all(_num(pos.get(a)) for a in ("x","y")):
            pt=[pos["x"],pos["y"]]
            if pt not in pts:
                pts.append(pt)
    return pts


def read_attempt(drc_path=None,route_path=None,*,limit=5):
    """Read only stage telemetry from a host trace. Never use it as model data.

    Archived HaslamPCB diagnostic traces sometimes include infinite costs
    for unused options. Never turn these into finite measurements. All
    extracted fields must pass strict JSON checks, as must the entire DRC.
    """
    from .summary import read_json
    drc=None
    if drc_path is not None:
        drc=read_json(drc_path)
        if not isinstance(drc,dict):
            raise ValueError("expected native DRC object")
    if route_path is None:
        return inspect(drc,limit=limit)
    raw=route_path.read_bytes()
    unsupported=0
    def number(token):
        nonlocal unsupported
        value=float(token)
        if not math.isfinite(value):
            unsupported+=1
        return value
    data=json.loads(raw.decode("utf-8-sig"),object_pairs_hook=_object,parse_float=number,parse_constant=number)
    if (not isinstance(data,dict) or not isinstance(data.get("router"),dict) or
            not isinstance(data["router"].get("report",{}),dict)):
        raise ValueError("expected router telemetry in a HaslamPCB report")
    def project(obj,keys):
        return {k:obj[k] for k in keys if k in obj}
    fields=project(data,("status","budget_s"))
    stage=fields["router"]=project(data["router"],("timed_out",))
    stage["report"]=project(data["router"].get("report",{}),
        ("final_state","autorouter_stop","connections","incomplete","slot_wait_s","job_timeout_s","slot_gave_up"))
    # Reject nonfinite values in any selected field, even nonnumeric states.
    json.dumps(fields,allow_nan=False)
    out=inspect(drc,fields,limit=limit)
    out["route"]["file_sha256"]=sha256(raw).hexdigest()
    if unsupported:
        out["route"]["nonfinite_outside_telemetry"]=unsupported
    return out


def _router(record):
    """An interrupted initial route can be followed by a successful repair."""
    if not isinstance(record,dict) or not isinstance(record.get("router"),dict):
        raise ValueError("expected a HaslamPCB route report with a router section")
    runner=record["router"]
    inner=runner.get("report")
    if inner is None:
        inner={}
    if not isinstance(inner,dict):
        raise ValueError("expected router.report to be an object")
    result={"digest":digest(record)}
    for key,obj in (("status",record),("final_state",inner),("autorouter_stop",inner)):
        raw=obj.get(key)
        if isinstance(raw,str):
            name=raw.upper()
            result[key]=name if name in {
                "ROUTED","TIMED_OUT","STAGNATION","COMPLETED","FAILED","CANCELLED","TERMINATED"
            } else "OTHER"
    for k in ("incomplete","connections","job_timeout_s","slot_wait_s"):
        if k in inner and inner[k] is not None:
            v=inner[k]
            if not _num(v) or v<0 or k in ("incomplete","connections") and type(v)!=int:
                raise ValueError("invalid inner router count or time")
            result[k]=v
    for name,scope in (("slot_gave_up",inner),("timed_out",runner)):
        if name in scope:
            if type(scope[name])!=bool:
                raise ValueError("expected a boolean router state")
            result[name]=scope[name]
    if _num(record.get("budget_s")) and record["budget_s"]>=0:
        result["outer_budget_s"]=record["budget_s"]
    result["interrupted"]=bool(result.get("timed_out") or result.get("slot_gave_up")
        or any(result.get(k) in ("TIMED_OUT","CANCELLED","TERMINATED","FAILED")
            for k in ("final_state","autorouter_stop")))
    return result


def _native(drc,limit):
    for name in ("violations","unconnected_items"):
        if not isinstance(drc.get(name),list):
            raise ValueError("provide native KiCad JSON including violations and unconnected_items")
    severities=drc.get("included_severities",[])
    parity=drc.get("schematic_parity",[])
    ignored=drc.get("ignored_checks",[])
    if not all(isinstance(x,list) for x in (severities,parity,ignored)):
        raise ValueError("unexpected native DRC fields")
    errors=Counter()
    warnings=Counter()
    suppressed=Counter()
    examples=defaultdict(deque)
    openings=0
    for where,rows in (("violations",drc["violations"]),("opens",drc["unconnected_items"]),
                       ("schematic",parity)):
        for row in rows:
            if not isinstance(row,dict):
                raise ValueError("invalid native finding")
            severity=row.get("severity")
            if severity not in ("error","warning","exclusion","excluded"):
                raise ValueError("unknown native severity")
            code=_kind(row.get("type")) if where=="violations" else where
            if severity in ("exclusion","excluded"):
                suppressed[code]+=1
                continue
            if where=="opens":
                openings+=1
            elif severity=="warning":
                warnings[code]+=1
                continue
            else:
                errors[code]+=1
            if drc.get("coordinate_units")=="mm":
                coords=_markers(row.get("items"))
                if coords:
                    examples[code].append(coords)
    # Use a round-robin across failure kinds. A hundred disconnected
    # terminals should not hide the single hole-clearance error.
    hints=[]
    while examples and (not limit or len(hints)<limit):
        for kind in sorted(examples):
            if limit and len(hints)>=limit:
                break
            hints.append(dict(kind=kind,items_mm=examples[kind].popleft()))
            if not examples[kind]:
                del examples[kind]
    silenced=sorted({_kind(x.get("key")) if isinstance(x,dict) else "other" for x in ignored})
    return dict(digest=digest(drc),opens=openings,error_count=sum(errors.values()),errors=errors,
                warnings=warnings,excluded=suppressed,ignored_checks=silenced,
                error_coverage="declared" if "error" in severities else "unknown",
                warning_coverage="declared" if "warning" in severities else "unknown",
                locations=hints,without_location_here=openings+sum(errors.values())-len(hints))


def inspect(drc=None,router=None,*,limit=5):
    if (drc is None and router is None) or type(limit)!=int or limit<0:
        raise ValueError("provide at least one attempt report and a nonnegative limit")
    report=dict(schema="haslam.review.attempt/1",verified=False,holds=[],
                scope="Diagnostics from supplied records only. No binding to the board or proof of "
                      "refill, parity, mechanical clearance or verification. Locations are item anchors. "
                      "Inspect the exact markers in the editor. Router counters can precede repairs.")
    holds=report["holds"]
    if router is not None:
        report["route"]=_router(router)
    if drc is None:
        holds.append("missing_native_report")
        report["next"]="Refill the actual saved copy and check native errors and opens."
        return report
    if not isinstance(drc,dict):
        raise ValueError("expected a native JSON object")
    native=report["native"]=_native(drc,limit)
    if native["error_coverage"]=="unknown":
        holds.append("native_error_coverage_unknown")
    if native["excluded"].get("opens") or "unconnected_items" in native["ignored_checks"]:
        holds.append("inspect_suppressed_connections")
    if native["errors"]:
        holds.append("native_errors")
    if native["opens"]:
        holds.append("native_opens")
    if native["errors"]:
        report["next"]=("Inspect placement, cutouts and courtyards before routing again."
            if any("courtyard" in k for k in native["errors"]) else
            "Correct the marked conflicts on a copy. Refill and recheck continuity after each change.")
    elif native["opens"]:
        report["next"]=("Keep the placement. Retry routing without queue starvation before moving parts."
            if report.get("route",{}).get("interrupted") else
            "Inspect the open terminals and bottlenecks. Try a different escape before replacing the pose.")
    elif holds:
        report["next"]="Collect native DRC with error coverage and unconnected items."
    else:
        report["next"]=("Check ignored rules, exclusions, warnings and saved terminal groups. If independently "
                        "clean, compare physics before replacing a routed copy.")
    return report
