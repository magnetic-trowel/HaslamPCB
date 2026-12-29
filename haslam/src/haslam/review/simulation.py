# SPDX-License-Identifier: GPL-3.0-or-later
"""Read trusted, saved haslam.sim evaluations. Never load or run a SPICE deck."""
from collections import Counter
from hashlib import sha256
import math
import re

from .summary import digest, read_json


def _sha(path):
    return sha256(path.read_bytes()).hexdigest()


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _valid_sha(value):
    return isinstance(value,str) and re.fullmatch("[0-9a-f]{64}",value)


def _finite(v):
    return type(v) in (int,float) and math.isfinite(v)


def _interval(row):
    if not isinstance(row,dict):
        return None
    lo,typ,hi=(row.get(k) for k in ("lo","typ","hi"))
    if all(_finite(x) for x in (lo,typ,hi)) and lo<=typ<=hi:
        return lo,typ,hi


def _samples(t):
    """Common measured quantities only. A failed corner invalidates the test."""
    values={}
    for item in t["requirements"]:
        name=item["meas"]
        _require(name not in values,"duplicate response")
        if any(item.get(side+"_status") in ("error","incomplete")
               or not _interval(item.get(side)) for side in ("ideal","routed")):
            return {}
        values[name]={side:_interval(item[side]) for side in ("ideal","routed")}
    for name,record in t["info"].items():
        _require(name not in values,"ambiguous response name")
        ideal,routed=(record.get(k) or {} for k in ("ideal","routed"))
        n=len(t["params"])
        expected=1 if not n else 1+2**n if n<=3 else 3
        if (len(ideal)!=expected or ideal.keys()!=routed.keys() or "typ" not in ideal or
                not all(_finite(v) for r in (ideal,routed) for v in r.values())):
            return {}
        values[name]={key:(min(r.values()),r["typ"],max(r.values()))
                      for key,r in (("ideal",ideal),("routed",routed))}
    return values


def _test(t):
    status=t["status"]
    _require(status in {"unknown","error","fail","incomplete","marginal","pass","info"},
             "unrecognized simulation status")
    issues=[]
    if t["problems"] or status=="error":
        issues.append("simulator")
    if t.get("incomplete") or status=="incomplete":
        issues.append("disconnected")
    if t["unknown"] or status=="unknown":
        issues.append("missing_facts")
    if "extraction" not in t:
        issues.append("no_routed_extraction")
    values={} if issues else _samples(t)
    if not issues and not values:
        issues.append("incomplete_measurement")
    basis=Counter()
    for row in (*t["params"].values(),*t["requirements"]):
        src=(row.get("src") or "").split(":",1)[0]
        basis[src if src in {"prior","inferred","design","datasheet","standard"} else "other"]+=1
    conditions=digest([t["params"], t["nets"], sorted(t["info"]),
                       [{k:q.get(k) for k in ("meas","op","bound","src")} for q in t["requirements"]]])
    return dict(kind=t["kind"],reported=status,inputs=dict(basis),held=issues,values=values,
                conditions=conditions)


def _load(board,path):
    data=read_json(path)
    _require(data["schema"]=="haslam.sim.evaluation/1","expected a HaslamPCB simulation evaluation")
    signature=data["board"]["sha256"]
    bench=data["testbench"]["sha256"]
    _require(signature==_sha(board),"the simulated board has changed")
    _require(_valid_sha(bench),"missing testbench identity")
    setup=data.get("simulation_inputs")
    if setup is not None:
        _require(_valid_sha(setup["input"]) and _valid_sha(setup["solver"]) and
                 all(h is None or _valid_sha(h) for h in (setup["schematic"],setup["pintypes"])),
                 "incomplete simulation setup")
        for suffix in (".kicad_pro",".kicad_dru"):
            side=board.with_suffix(suffix)
            _require(setup["rules"][suffix]==(_sha(side) if side.is_file() else None),
                     "the simulated project rules have changed")
    tests={}
    for t in data["tests"]:
        name=t["id"]
        _require(isinstance(name,str) and name and name not in tests,"duplicate or empty test")
        tests[name]=_test(t)
    _require(bool(tests),"no circuit tests")
    _require(dict(Counter(t["reported"] for t in tests.values()))==data["summary"],
             "different summary and test counts")
    return dict(board_sha256=signature,testbench_sha256=bench,source_sha256=_sha(path),
                setup=digest(setup) if setup else None,tests=tests,
                skipped_parts=len(data.get("design_skipped",{})))


def _name(v):
    return re.sub("[^A-Za-z0-9/.:_+()=-]","_",v)[:90]


def _range(v):
    return dict(typ=v[1],low=v[0],high=v[2])


def _show(t,older,limit):
    result={k:v for k,v in t.items() if k not in {"values","conditions"}}
    result["kind"]=_name(result["kind"])
    if older:
        result["before_reported"]=older["reported"]
        if older["held"]:
            result["baseline_held"]=older["held"]
        elif t["conditions"]!=older["conditions"]:
            result["baseline_held"]=["different_conditions"]
        elif not t["held"] and t["values"].keys()!=older["values"].keys():
            result["baseline_held"]=["different_measurements"]
        elif any(v["ideal"]!=older["values"][k]["ideal"] for k,v in t["values"].items()):
            result["baseline_held"]=["different_ideal_response"]
    if t["held"]:
        return result
    rows=[]
    for name,v in t["values"].items():
        d=dict(quantity=_name(name),ideal=_range(v["ideal"]),routed=_range(v["routed"]))
        if older and not result.get("baseline_held"):
            u=older["values"][name]["routed"]
            d.update(before=_range(u),change_typ=v["routed"][1]-u[1],
                     range_order=("lower" if v["routed"][2]<u[0] else
                                  "higher" if v["routed"][0]>u[2] else "overlap"))
        rows.append(d)
    result.update(measures=rows[:limit or None],quantity_count=len(rows))
    return result


def summarize(board,path,*,before=None,baseline=None,limit=5):
    """Routed evidence, subject to the supplied assumptions. No implied objective."""
    now=_load(board,path)
    old=None
    if before or baseline:
        _require(before and baseline,"use --before and --before-simulation together")
        old=_load(before,baseline)
        _require(now["testbench_sha256"]==old["testbench_sha256"],"different testbenches")
        _require(now["setup"] and now["setup"]==old["setup"],"no common simulation setup")
        _require({k:t["kind"] for k,t in now["tests"].items()}==
                 {k:t["kind"] for k,t in old["tests"].items()},"different test sets")
        from .__main__ import _design
        from haslam.board.kicad_file import load
        _require(_design(load(board))==_design(load(before)),"different board designs")
    result={k:v for k,v in now.items() if k!="tests"}
    if old:
        result.update(before_sha256=old["board_sha256"],before_source_sha256=old["source_sha256"])
    keys=sorted(now["tests"])
    items=[]
    count=Counter()
    for key in keys:
        t=now["tests"][key]
        row=_show(t,old["tests"][key] if old else None,limit)
        row["test"]=_name(key)
        if row["held"]:
            count.update(row["held"])
        elif row.get("baseline_held"):
            count.update(["baseline_unavailable"])
        else:
            count.update(["observed"])
        items.append(row)
    def risk(row):
        return (0 if "simulator" in row["held"] or "disconnected" in row["held"]
                else 1 if row["reported"] in {"fail","marginal"} else
                2 if row["held"] or row.get("baseline_held") else 3)
    items.sort(key=risk)
    result.update(schema="haslam.review.simulation/1",test_count=len(items),coverage=dict(count),
                  tests=items[:limit or None],
                  scope=("Saved circuit evidence only. Reported bounds may come from priors. "
                         "Use filled-copper measurements for loss, return and heat. "
                         "A cell's p_loss includes the switching devices. "
                         "Ranges describe sampled cases, not certified limits."))
    return result
