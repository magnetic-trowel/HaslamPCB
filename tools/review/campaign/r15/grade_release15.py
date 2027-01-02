# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify R15 receipts and publish a path-free inventory, never rerank variants."""
import csv
from argparse import ArgumentParser

from grade15 import FIRST,SECOND,PLAN,HEADER,Path,gates12,grade_registry,lock


def build(work,out,include_alternate):
    if lock.sha(work/"plan/fieldplan.json")!=PLAN or lock.digest(gates12.pin(work/"plan"))!=HEADER:
        raise ValueError("changed referee")
    primary=list(grade_registry.primary(work))
    controls=lock.read(work/"plan/humans.json")
    expected={(r["board"],r["seed"],a) for r in controls for a in grade_registry.LABELS}
    planned={(p["board"],p["seed"],p["arm"]):p["sha256"] for p in primary}
    if not expected or len(primary)!=len(expected) or set(planned)!=expected:
        raise ValueError("incorrect primary roster")
    if include_alternate:
        with (work/"alternate-gates.csv").open() as f:
            alternate=list(csv.DictReader(f))
        roster={(r["board"],r["seed"],a) for r in controls for a in ("capacity","alternate")}
        if (len(alternate)!=len(roster) or
                {(r["board"],int(r["seed"]),r["arm"]) for r in alternate}!=roster):
            raise ValueError("incomplete alternate gate register")
        for r in alternate:
            key=r["board"],int(r["seed"]),r["arm"]
            if key in planned and planned[key]!=r["sha256"]:
                raise ValueError("changed first offer")
            planned[key]=r["sha256"]
    boards=sorted({k[0] for k in planned})
    for kind in (["both","independent"] if include_alternate else ["both"]):
        arms=set(FIRST)|set(SECOND) if kind=="both" else {"capacity","alternate"}
        for b in boards:
            name=kind+"-"+b
            study=work/name
            if not (study/"exported").exists():
                raise ValueError("incomplete study "+name)
            score=gates12.readpacket(study/"judgments.json")
            support=gates12.readpacket(study/"support"/(b+".json"))
            heat=gates12.readpacket(study/"balance-split.json")
            entries=gates12.frozen(study,study/"audit.json")
            manifest=lock.read(study/"manifest.json")["manifest_sha256"]
            if (heat["primary"]!=manifest or score["manifest"]!=manifest
                    or support["fieldplan"]!=HEADER or score["fieldplan"]!=HEADER
                    or support["lock"]!=lock.digest([rec for row,rec in entries])
                    or lock.read(study/"binding.json")["fieldplan_sha256"]!=PLAN):
                raise ValueError("changed measurement")
            advertised={(k[1],k[2]):v for k,v in planned.items() if k[0]==b and k[2] in arms and v}
            submitted={(r["seed"],r["arm"]):r["files"][lock.PCB] for r,q in entries if r["arm"]!="human"}
            if advertised!=submitted or len(entries)!=len(submitted)+2:
                raise ValueError("different submission set")
            for f in ("heat.csv","intervals.csv","gallery/index.html"):
                if lock.sha(study/f)!=lock.sha(out/name/f):
                    raise ValueError("changed export")
            times={}
            for stage in ("native","fv","support","field","report","gallery"):
                r=lock.read(study/"history"/stage/"0000.json")
                if r["manifest"]!=manifest or r["stage"]!=stage:
                    raise ValueError("unbound duration")
                times[stage+"_elapsed_s"]=r["elapsed_s"]
            strict=[v for v in score["records"] if v["strict"] and v["arm"]!="human"]
            valid=[v for v in strict if v["measurements"].get("paired",{}).get("complete")]
            with (study/"heat.csv").open() as f:
                area={x["artifact"] for x in csv.DictReader(f) if x["arm"]!="human"
                      and x["eligible"]=="True" and x["median"]}
            yield dict(study=name,slots=12 if kind=="both" else 4,submitted=len(submitted),
                       strict=len(strict),distinct_strict=len({x["artifact_sha"] for x in strict}),
                       distinct_primary_complete=len({x["artifact_sha"] for x in valid}),
                       distinct_area_sensitivity=len(area),fieldplan_bytes=PLAN,fieldplan=HEADER,
                       manifest=manifest,primary_sha256=lock.sha(study/"judgments.json"),
                       sensitivity_sha256=lock.sha(study/"balance-split.json"),
                       intervals_sha256=lock.sha(study/"intervals.csv"),
                       heat_sha256=lock.sha(study/"heat.csv"),
                       gallery_sha256=lock.sha(study/"gallery/index.html"),**times)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--alternate",action="store_true")
    args=p.parse_args()
    rows=list(build(args.work,args.out,args.alternate))
    path=args.work/"graded-cohorts.csv"
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows),lock.sha(path))
