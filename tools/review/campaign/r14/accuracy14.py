# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve signed directions, conditional errors and cost without counting silence as success."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
import csv
from math import isfinite
from pathlib import Path
from statistics import median

from compare14 import write,read,stamp
from paired_screen14 import verdict
from retest14 import TOOLS


CATEGORIES=("agree","opposite","reference only","screen only","neither",
            "models differ","missing","held","ungraded")


def records(p):
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def metric(axis):
    name=axis.partition("/")[0]
    if name not in {"dc_W","max_drop_V","concentration_A_mm2","sense_V","loop_H",
                    "loop_area_mm2","copper_mutual_H","shared_ohm","world_F","source_F",
                    "victim_F"}:
        raise ValueError("unrecognized prediction")
    return name


def index(rows,fields):
    table={}
    for r in rows:
        key=tuple(r[x] for x in fields)
        if key in table:
            raise ValueError("duplicate observation")
        table[key]=r
    return table


def checked(root):
    studies={r["case"]:r for r in records(root/"studies.csv")}
    directions=index(records(root/"directions.csv"),["case","axis","left","right"])
    mag=index(records(root/"magnitudes.csv"),["case","axis","label"])
    for (case,axis,a,b),r in directions.items():
        study=studies[case]
        expected=verdict(r["local"],r["reference"])
        if (r["diagnostic"]!=expected or r["observed"]!=
                (expected if study["screen"]=="screen_only" else "held") or
                r["fully_paired"]!=(expected if study["comparable"]=="True" else "ungraded")):
            raise ValueError("inconsistent case or hold")
        if any(mag[case,axis,k]["screen"]!=study["screen"] for k in (a,b)):
            raise ValueError("inconsistent measurements")
    return studies,directions,mag


def summarize(rows,measure):
    hist=Counter(rows)
    if hist.keys()-set(CATEGORIES):
        raise ValueError("unknown decision category")
    magnitudes=list(measure)
    samples=[m for m in magnitudes if m["abs_error"]!=""]
    values=[float(m["error_pct"]) for m in samples if m["error_pct"]!=""]
    if any(v<0 or not isfinite(v) for v in values):
        raise ValueError("non-finite relative error")
    return dict(pairs=sum(hist.values()),**{k.replace(" ","_"):hist[k] for k in CATEGORIES},
                sign_tests=hist["agree"]+hist["opposite"],
                drawings=len(magnitudes),readable=len(samples),relative_n=len(values),
                mid_abs_pct=median(values) if values else None,
                max_abs_pct=max(values) if values else None,
                ref_zero_in_interval=sum(m["includes_zero"]=="True" for m in samples))


def analyze(label,study,directions,mag,allowed=None):
    for scope in (["common_screen"] if allowed is not None else ["observed","fully_paired"]):
        by_axis=defaultdict(list)
        sizes=defaultdict(list)
        for (case,axis,a,b),r in directions.items():
            if allowed is not None and case not in allowed:
                continue
            value=r["observed" if allowed is not None else scope]
            for key in ("all",metric(axis)):
                by_axis[key].append(value)
        for (case,axis,k),r in mag.items():
            if allowed is not None and case not in allowed:
                continue
            if (r["screen"]!="screen_only" or
                    scope=="fully_paired" and study[case]["comparable"]!="True"):
                continue
            for key in ("all",metric(axis)):
                sizes[key].append(r)
        for key,v in sorted(by_axis.items()):
            yield dict(dataset=label,scope=scope,axis=key,**summarize(v,sizes[key]))


def agreement(a,b):
    left={k:r for k,r in a.items() if r["screen"]!="unopposed"}
    right={k:r for k,r in b.items() if r["screen"]!="unopposed"}
    for k in left.keys()&right.keys():
        if left[k]["eligible"]!=right[k]["eligible"]:
            raise ValueError("different menu sizes")
    return {k for k in left.keys()&right.keys()
            if left[k]["screen"]==right[k]["screen"]=="screen_only"}


def check_clients(root,reviews,partial):
    files=[]
    versions=list(TOOLS)
    controls=[x["study"] for x in read(root/"controls.json")]
    for case in controls:
        rows=[]
        inputs=[]
        for version in versions:
            p=root/("paired-reviews-"+version)/case
            if (p/"no-pair.json").exists():
                inputs.append(stamp(p/"no-pair.json"))
                rows.append(dict(case=case,version=version,status="unopposed"))
                continue
            if partial and not (p/"interleaved.json").exists():
                break
            info=read(p/"interleaved.json")
            row=info["summary"]
            c=info["context"]
            if (c["archive"]!=TOOLS[version] or c["version"]!=version or
                    c["case"]!=case or c["order"]!=row["order"] or
                    row["case"]!=case or row["version"]!=version or
                    info["elapsed"]!=stamp(p/"timing") or
                    any(stamp(p/k)!=v for k,v in c["inputs"].items()) or
                    row["status"]!="failed" and stamp(p/"screen.json")!=row["measurement"]):
                raise ValueError("changed timed review")
            wall,user,kernel,peak=map(float,(p/"timing").read_text().splitlines()[-1].split())
            if (wall,user+kernel,int(peak))!=(row["wall_s"],row["cpu_s"],row["rss_KiB"]):
                raise ValueError("changed resources")
            if case in reviews[version][0] and reviews[version][0][case]["screen"]!=row["status"]:
                raise ValueError("conflicting disposition")
            inputs.append(c["inputs"])
            rows.append(row)
        if len(rows)!=2 and partial:
            continue
        if inputs[0]!=inputs[1]:
            raise ValueError("different copies, proof or charge request")
        if "unopposed" not in {r["status"] for r in rows} and {r["order"] for r in rows}!={1,2}:
            raise ValueError("not a timing pair")
        files.extend(rows)
    return files


def timing(rows):
    for v in TOOLS:
        subset=[r for r in rows if r["version"]==v]
        cost=[r for r in subset if r["status"]!="unopposed"]
        if not cost:
            continue
        statuses=Counter(r["status"] for r in subset)
        for k in ("wall_s","cpu_s","rss_KiB"):
            values=[r[k] for r in cost]
            yield dict(version=v,measure=k,menus=len(cost),screened=statuses["screen_only"],
                       held=statuses["held"],failed=statuses["failed"],unopposed=statuses["unopposed"],
                       first=sum(r["order"]==1 for r in cost),
                       total=sum(values) if k!="rss_KiB" else None,
                       median=median(values),minimum=min(values),maximum=max(values))


def main(work,blank,old,new,out,partial):
    reports={k:checked(p) for k,p in zip(TOOLS,(old,new),strict=True)}
    a,b=reports.values()
    case_overlap=agreement(a[0],b[0])
    for case in a[0].keys()&b[0].keys():
        def fixed(table):
            return {k:(v["reference"],v["reference_single"]) for k,v in table.items() if k[0]==case}
        if fixed(a[1])!=fixed(b[1]):
            raise ValueError("case does not share a reference")
    live=check_clients(work,reports,partial)
    blank_data=checked(blank)
    if not partial and (len(live)!=2*len(read(work/"controls.json")) or
                        any(len(t[0])!=len(live)//2 for t in reports.values()) or len(blank_data[0])!=24):
        raise ValueError("incomplete review coverage")
    rows=list(analyze("blank",*blank_data))
    for version,data in reports.items():
        rows.extend(analyze(version,*data))
        rows.extend(analyze(version,*data,allowed=case_overlap))
    out.mkdir()
    write(out/"accuracy.csv",rows)
    write(out/"costs.csv",list(timing(live)))
    write(out/"reviews.csv",live)
    for r in rows:
        if r["axis"]=="all":
            print(r["dataset"],r["scope"],r["agree"],r["opposite"],r["held"],r["missing"])
    print("same unheld portfolios",len(case_overlap))


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("work","blank","old","new","out"):
        p.add_argument(key,type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
