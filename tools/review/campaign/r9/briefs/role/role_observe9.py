# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Private arm-blind review cards and privacy-safe results export.

Read the cards, assign the descriptive observations in RUBRIC.md, seal the
annotation JSON, then join the per-arm results. No display of service metadata.
"""
import argparse
import csv
from pathlib import Path
from statistics import median

from role_queue9 import read,save
from role_score9 import dump,digest
from role_collect9 import verify

FIELDS = ("specific_path_reason","operating_or_switching_request","parallel_caveat","pin_caveat",
          "unit_caveat","unsupported_claim")


def cards(path):
    answers=read(path/"blind.private.json")
    for token, entry in sorted(answers.items()):
        print(token,dump(entry["answer"]))


def annotate(path,marks):
    answers=read(path/"blind.private.json")
    if set(answers)!=set(marks):
        raise ValueError("blind review coverage mismatch")
    for key,flags in marks.items():
        if len(flags)!=len(FIELDS) or not set(flags)<={"0","1","-"}:
            raise ValueError("one yes, no or inapplicable mark required per field")
        if "-" in flags[:2]+flags[-1:]:
            raise ValueError("reason, operating observations and unsupported claims apply to all")
    return {key:dict(zip(FIELDS,[None if x=="-" else x=="1" for x in flags])) for key,flags in marks.items()}


def publish(frozen,receipt,folder,annotations,expected,out):
    cases,jobs=verify(frozen,receipt)
    report=read(folder/"summary.json")
    if report["freeze"]!=receipt or digest(annotations.read_bytes())!=expected:
        raise ValueError("different answers or methods")
    marks=annotate(folder,read(annotations))
    if len(jobs)!=len(marks):
        raise ValueError("missing cases")
    results=[]
    for line in report["observations"]:
        raw=cases[line["board"]]
        m=line["metrics"]
        row=dict(schematic=line["board"],cohort=line["cohort"],arm=line["arm"],status=line["status"])
        if line["job"]!=digest(("blind\0"+raw["jobs"][line["arm"]]).encode())[:16]:
            raise ValueError("unbound qualitative annotation")
        flags=marks.pop(line["job"])
        if ((flags["parallel_caveat"] is not None)!=m["parallel_case"] or
            (flags["pin_caveat"] is not None)!=m["ambiguity_case"]):
            raise ValueError("incorrect qualitative subset")
        row.update({k:v for k,v in m.items() if k!="role_fields"})
        row.update({"role_"+k:v for k,v in m["role_fields"].items()})
        row.update({"manual_"+k:v for k,v in flags.items()})
        row.update(line["cost"])
        results.append(row)
    if marks:
        raise ValueError("unused observations")
    quality={}
    for cohort in ("matched","pilot","overall"):
        quality[cohort]={}
        for arm in ("unaided","assisted"):
            data=[r for r in results if r["arm"]==arm and (cohort=="overall" or r["cohort"]==cohort)]
            quality[cohort][arm]={}
            for field in FIELDS:
                values=[r["manual_"+field] for r in data if r["manual_"+field] is not None]
                quality[cohort][arm][field]={"yes":sum(values),"n":len(values)}
    out.mkdir(parents=True)
    with (out/"paired.csv").open("x",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    seconds=read(frozen/"local-seconds.json")
    manifest=dict(freeze_sha256=receipt,observations_sha256=expected,paired_sha256=digest((out/"paired.csv").read_bytes()),
                  estimates=report["summary"],human_readable=quality,raw_hypotheses={k:v["raw_hint"] for k,v in cases.items()},
                  extraction=dict(n=len(seconds),median_s=median(seconds.values()),total_s=sum(seconds.values())))
    save(out/"results.json",manifest)
    return manifest


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    blind=sub.add_parser("cards")
    blind.add_argument("folder",type=Path)
    publish_args=sub.add_parser("publish")
    for key in ("frozen","folder","marks","out"):
        publish_args.add_argument(key,type=Path)
    publish_args.add_argument("--receipt",required=True)
    publish_args.add_argument("--annotations",required=True)
    a=p.parse_args()
    if a.action=="cards":
        cards(a.folder)
    else:
        publish(a.frozen,a.receipt,a.folder,a.marks,a.annotations,a.out)
