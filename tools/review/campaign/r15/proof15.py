# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck each reported directional result directly against the independent intervals."""
from argparse import ArgumentParser
import csv
import json
from pathlib import Path


def verify(scope,metric,left,right):
    probes={tuple(sorted(r["measurements"]["paired"]["probe_mm"])) for r in left+right}
    assert len(probes)==1 and len(next(iter(probes)))==2
    key=metric.partition("/")[0]
    if scope=="electric":
        methods={"coverage","panel"}
    elif key in ("dc_W","sense_V","max_drop_V"):
        methods={"wall","land","overlay_wall","overlay_land","peec"}
        supports={tuple(sorted(r["fv_mm"])) for r in left+right}
        assert len(supports)==1 and len(next(iter(supports)))==2
    else:
        methods={"steady"} if key=="thermal_rise_K" else {"peec"}
    def get(r,method,bound):
        values=r["measurements"]["paired"][scope][metric]
        assert methods==set(values)
        m=values[method]
        assert m["count"]==(4 if method in {"wall","land","overlay_wall","overlay_land"}
                            or key=="victim_F" else 2)
        assert m["low"]<=m["median"]<=m["high"]
        return m[bound]
    for method in methods:
        assert min(get(r,method,"high") for r in left)<min(get(r,method,"low") for r in right)


def inspect(work,report,current="R15",previous="R14"):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    known={current:["capacity","capacity2"],"Astra":["raw","retry"],previous:["fit","hybrid"],
           "human":["human"],"as_saved":["human"]}
    checked=0
    studies={}
    for kind in ("axes","leaders"):
        with (report/(kind+".csv")).open() as stream:
            for row in csv.DictReader(stream):
                b=row["board"]
                if b not in studies:
                    studies[b]=json.loads((work/("both-"+b)/"judgments.json").read_bytes())["records"]
                by={r["arm"]:r for r in studies[b] if str(r["seed"])==row["seed"]}
                def group(name):
                    return [by[a] for a in known[name] if a in by and (by[a]["strict"] or
                            (name=="as_saved" and by[a]["submitted_clean"] and by[a]["mechanical"]))]
                if kind=="axes":
                    if row["decision"] not in ("lower","higher"):
                        continue
                    l,r=group(row["left"]),group(row["right"])
                    if row["decision"]=="higher":
                        l,r=r,l
                else:
                    if row["status"]!="separated":
                        assert not row["winners"]
                        continue
                    candidates=group(current)+group("Astra")+group(previous)
                    if row["scope"]!="generated":
                        candidates+=group("human" if row["scope"]=="strict" else "as_saved")
                    l=[by[a] for a in row["winners"].split()]
                    h,={x["artifact_sha"] for x in l}
                    assert {x["arm"] for x in l}=={x["arm"] for x in candidates if x["artifact_sha"]==h}
                    r=[v for v in candidates if v["artifact_sha"]!=h]
                assert l and r
                verify(row["group"],row["axis"],l,r)
                checked+=1
    print(checked,"confirmed decision rows")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("work",type=Path)
    parser.add_argument("report",type=Path)
    inspect(**vars(parser.parse_args()))
