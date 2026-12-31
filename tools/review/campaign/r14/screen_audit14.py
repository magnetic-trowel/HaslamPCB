# SPDX-License-Identifier: GPL-3.0-or-later
"""Check screen retention against the measured subset of the exact same portfolio."""
from argparse import ArgumentParser
from collections import Counter
from itertools import combinations
from pathlib import Path

from compare14 import paired, support
from edits14 import validated, write
from options14 import read, stamp
from peraxis14 import inspect


def decisions(report,screen):
    labels=screen["order"]
    eligible=set(labels)
    if len(eligible)<2 or len(eligible)!=len(labels) or eligible!=set(screen["board_sha256"]):
        raise ValueError("missing or duplicate portfolio member")
    saved=set(screen["retained"])
    if not saved<=eligible or (not saved and not screen["holds"]):
        raise ValueError("inconsistent retained labels")
    rows={}
    for r in report["records"]:
        a=r["arm"]
        if a in eligible:
            if a in rows or r["file_sha"]!=screen["board_sha256"][a] or not r["strict"]:
                raise ValueError("unmatched portfolio nominee")
            rows[a]=r
    if set(rows)!=eligible or len({(r["board"],r["seed"]) for r in rows.values()})!=1:
        raise ValueError("mixed study")
    pairs={frozenset((p["left_arm"],p["right_arm"])):p for p in report["comparisons"]
           if p["scope"]=="paired" and {p["left_arm"],p["right_arm"]}<=eligible}
    grids={support(paired(r)) for r in rows.values()}
    supported=len(grids)==1 and None not in grids
    ready=supported and all(paired(r).get("complete") for r in rows.values())
    losses=set()
    for k,v in combinations(labels,2):
        if rows[k]["artifact_sha"]==rows[v]["artifact_sha"]:
            continue
        c=pairs.get(frozenset((k,v)))
        if not c or not c.get("full"):
            ready=False
            continue
        if c["outcome"]=="left-dominates":
            losses.add(rows[c["right_arm"]]["artifact_sha"])
        if c["outcome"]=="right-dominates":
            losses.add(rows[c["left_arm"]]["artifact_sha"])
    artifacts={r["artifact_sha"] for r in rows.values()}
    kept={rows[k]["artifact_sha"] for k in saved}
    held=bool(screen["holds"])
    if held and "pending_review" in screen and set(screen["pending_review"])!=eligible:
        raise ValueError("a held candidate was lost")
    countable=ready and not held
    front=artifacts-losses
    return dict(eligible=len(artifacts),retained=len(kept),status=screen["status"],
                reference_complete=bool(ready),comparable=countable,
                reference_survivors=len(front) if countable else None,
                kept_survivors=len(front & kept) if countable else None,
                pruned_dominated=len(losses-kept) if countable else None,
                lost_survivors=len(front-kept) if countable else None)


def audit(directory,target,reference):
    from haslam.review.summary import digest
    baseline=read(directory/"bound.json")
    source=read(directory/"charge.json")
    local=read(target/"screen.json")
    if local["case_sha256"]!=digest(dict(portfolio=baseline,sources=source)):
        raise ValueError("changed portfolio or sources")
    if {k:stamp(directory/Path(f)) for k,f in baseline["boards"].items()}!=local["board_sha256"]:
        raise ValueError("saved artifact changed")
    grade=validated(reference/"judgments.json")
    axes=list(inspect(local,grade,source))
    meta=decisions(grade,local)
    timing=target/("time" if (target/"time").is_file() else "timing")
    seconds,user,sys,rss=map(float,timing.read_text().splitlines()[-1].split())
    return dict(board=axes[0]["board"],seed=axes[0]["seed"],**meta,
                wall_s=seconds,cpu_s=round(user+sys,5),rss_KiB=int(rss)),axes


def main(work,grade,out,inputs,replay,partial):
    summary,points=[],[]
    studies=set()
    for p in sorted(inputs.glob("*/bound.json")):
        source=p.parent
        dest=replay/source.name if replay else source
        case="-".join(source.name.split("-")[:3])
        ref=grade/("edit-"+case)
        if partial and (not (ref/"judgments.json").is_file() or
                        not (dest/"screen.json").is_file() or not (dest/"screen.json").stat().st_size):
            continue
        if case in studies:
            raise ValueError("duplicate portfolio")
        studies.add(case)
        s,v=audit(source,dest,ref)
        summary.append(dict(case=case,**s))
        points.extend(dict(case=case,**r) for r in v)
    if not partial and (work/"controls.json").is_file():
        for row in read(work/"controls.json"):
            if row["study"] not in studies and not (inputs/row["study"]/"no-pair.json").is_file():
                raise ValueError(f'unexplained missing portfolio {row["study"]}')
    out.mkdir(parents=True,exist_ok=True)
    write(out/"support.csv",summary)
    write(out/"axes.csv",points)
    print("study status",Counter((r["status"],r["reference_complete"]) for r in summary))
    print("point status",Counter(r["decision"] for r in points))
    print("front rows",[(x["case"],x["reference_survivors"],x["kept_survivors"])
                        for x in summary if x["comparable"]])


if __name__=="__main__":
    p=ArgumentParser()
    for name in ("work","grade","out","inputs"):
        p.add_argument(name,type=Path)
    p.add_argument("--replay",type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
