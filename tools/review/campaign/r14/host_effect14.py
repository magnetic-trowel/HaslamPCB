# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate editor defaults, human placement and skill contributions.

Keep the original comparison immutable. Each comparison needs the same
case, project, assessor and both forms of numerical support. A repeated
no-zone reference is one geometry, even if listed under three seeds.
"""
from argparse import ArgumentParser
import csv
from pathlib import Path

from compare14 import (SMALL,LARGE,PRIMARY,SEEDS,ARMS,contrasts,planned,paired,support,
                       eligible,status,validated,write,stamp,check_circuit)
from edits14 import summary


def envelope_identity(docs):
    versions={(d["fieldplan"],d["file"],d["program"]) for d in docs}
    cases={(r["board"],r["case"]) for d in docs for r in d["records"]}
    original={(r["artifact_sha"],r["file_sha"]) for d in docs for r in d["records"]
              if r["arm"]=="human"}
    if len(versions)!=1 or len(cases)!=1 or len(original)!=1:
        raise ValueError("mixed programs, briefs, or references")


def checked_rows(d,b,arm,base,receipts):
    index={}
    for r in d["records"]:
        a,s=r["arm"],r["seed"]
        if r["board"]!=b or a not in (arm,"human") or s not in SEEDS or (s,a) in index:
            raise ValueError("unexpected result in host assessment")
        index[s,a]=r
    for s in SEEDS:
        if (s,"human") not in index:
            raise ValueError("missing human during host assessment")
        v=index.get((s,arm))
        cost=receipts[b,s,arm]
        path=base/b/("pour-locked" if arm=="pour" else str(s))/"board.kicad_pcb"
        if (bool(v)!=bool(cost["sha256"]) or
                v and (v["file_sha"]!=cost["sha256"] or v["file_sha"]!=stamp(path))):
            raise ValueError("unbound control or missing submission")
    return index


def observations(b,s,records,group,common,left,right):
    x=[records[name] for name in group[left] if eligible(records[name])]
    y=[records[name] for name in group[right] if status(records[name],right=="as_saved")]
    evidence=x+y
    fv={tuple(sorted(r.get("fv_mm") or [])) for r in evidence}
    meshes={support(paired(r)) for r in evidence}
    both=len(meshes)==1 and None not in meshes
    case=dict(common,board=b,seed=s,left_files=len({r["artifact_sha"] for r in x}),
              right_files=len({r["artifact_sha"] for r in y}),
              probe_mm=" ".join(map(str,next(iter(meshes)))) if both else "",
              common_fv=len(fv)==1 and len(next(iter(fv)))>=2)
    for row in contrasts(records,group,[(left,right)],case,sorted(planned(b)),enforce=True):
        if row["axis"].partition("/")[0] in ("dc_W","max_drop_V","sense_V"):
            if row["n_left"] and row["n_right"] and not row["common_fv"]:
                row["decision"]="missing"
                row["fully_measured"]=False
        yield row


def audit(grade,out,partial):
    base=grade.parent/"runner"/"host"
    ledger={}
    for a in ("host","pour"):
        path=base/(a+"-cost.csv")
        if partial and not path.exists():
            continue
        with path.open(newline="") as f:
            entries=list(csv.DictReader(f))
        expected={(b,s,a) for b in SMALL|LARGE if a=="host" or b in ("sockets","rails","register")
                  for s in SEEDS}
        for row in entries:
            key=row["board"],int(row["seed"]),row["arm"]
            expected.remove(key)
            ledger[key]=row
        if expected:
            raise ValueError("incomplete cost ledger")
    schedules=[]
    axes=[]
    for b in sorted(SMALL|LARGE):
        reports={}
        indexes={}
        for a in ("host","pour"):
            if (b,SEEDS[0],a) not in ledger:
                continue
            path=grade/("independent-"+a+"-"+b)/"judgments.json"
            if not path.exists():
                if all(not ledger[b,s,a]["sha256"] for s in SEEDS):
                    indexes[a]={}
                    continue
                if partial:
                    continue
                raise ValueError("unfinished host comparison")
            reports[a]=validated(path)
            indexes[a]=checked_rows(reports[a],b,a,base,ledger)
        combined=grade/("both-"+b)/"judgments.json"
        if not partial or combined.exists():
            reports["both"]=validated(combined)
            indexes["both"]=check_circuit(reports["both"],b,(*ARMS,"human"),
                                         grade.parent/"runner",grade.parent/"lead")
        if reports:
            envelope_identity(reports.values())
        for s in SEEDS:
            controls={}
            for a in ("pour","host"):
                if a not in indexes:
                    continue
                data=indexes[a]
                control=data.get((s,a))
                controls[a]=control
                v=control or {}
                schedules.append(dict(ledger[b,s,a],submitted=bool(v),strict=eligible(v),
                                    artifact=v.get("artifact_sha"),**summary(v)))
                records={a:control,"human":data.get((s,"human"))}
                groups={a:(a,),"human":("human",),"as_saved":("human",)}
                for ref in ("human","as_saved"):
                    axes.extend(observations(b,s,records,groups,dict(phase="control"),a,ref))
            if "host" in controls and "pour" in controls:
                groups={a:(a,) for a in controls}
                axes.extend(observations(b,s,controls,groups,dict(phase="control"),"host","pour"))
            if "both" in indexes:
                records={a:indexes["both"].get((s,a)) for a in ARMS}
                records.update(controls)
                for variant in ("first","both"):
                    for a in controls:
                        for method,members in PRIMARY.items():
                            groups={method:members[:1] if variant=="first" else members,a:(a,)}
                            axes.extend(observations(b,s,records,groups,dict(phase=variant),method,a))
    out.mkdir()
    write(out/"trials.csv",schedules)
    write(out/"controls.csv",axes)
    print(len(schedules),"slots,",len({r["artifact"] for r in schedules if r["strict"]}),
          "strict geometries,",len(axes),"scheduled axes")
    for r in axes:
        if r["phase"]=="control" and r["seed"]==SEEDS[0] and r["axis"]=="dc_W":
            print(r["board"],r["left"],r["right"],r["decision"],r["probe_mm"])


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--partial",action="store_true")
    audit(**vars(p.parse_args()))
