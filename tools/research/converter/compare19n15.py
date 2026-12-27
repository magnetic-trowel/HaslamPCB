# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Recompute yield and dominance independently of parent selection."""
from pathlib import Path
import json,csv,sys
from statistics import median
import numpy as np
from haslam.stage import promotion


def read(p):
    return json.loads(p.read_text())


def independent(rows):
    # Dense broadcast over objectives, no ranking helpers from the search.
    ids=sorted(rows)
    keys=sorted(rows[ids[0]])
    if any(sorted(r)!=keys for r in rows.values()):
        raise ValueError("inconsistent objectives")
    data=np.array([[rows[i][k] for k in keys] for i in ids])
    if not np.isfinite(data).all():
        raise ValueError("invalid metrics")
    diff=data[:,None,:,1]-data[None,:,:,0]
    dominated=((diff<=0).all(axis=2)&(diff<0).any(axis=2)).any(axis=0)
    return [i for i,d in zip(ids,dominated) if not d]


def report(base,prev,out):
    records=[read(f) for f in sorted(out.glob("*-????.json"))]
    families=sorted({r["board"] for r in records})
    arms={}
    for arm in ("old","new"):
        runs=[r for r in records if r["arm"]==arm]
        arms[arm]=dict(pairs=sorted((r["board"],r["seed"]) for r in runs),
                       eligible=sum(r["eligible"] for r in runs),
                       retained=sum(r["retained"] for r in runs),
                       elapsed=sum(r["wall"] for r in runs),median=median(r["wall"] for r in runs))
    assert arms["old"]["pairs"]==arms["new"]["pairs"]
    audit={}
    for n in families:
        hist=read(base/n/"final.json")
        boxes=dict(hist["bounds"])
        points={k:row[-1] for k,row in hist["samples"].items()}
        reference=read(base/n/"human.dense.json")
        def stamp(r):
            return sorted((v["subject"],v["name"],str(v["typ"])) for v in r["ledger"]
                          if v["name"] in ("I_A","V_V","f_sw_Hz"))
        for f in (prev/n).glob("*.verified.json"):
            k=f.name[:-len(".verified.json")]
            levels=read(f)["samples"]
            boxes[k]=promotion.box(levels)
            points[k]=levels[-1]
        baseline=independent(boxes)
        assert baseline==sorted(read(prev/n/"report.json")["after"])
        changes={}
        for row in records:
            if row["board"]!=n or not row["eligible"]:
                continue
            tag=f"{row['arm']}-{n}-{row['seed']}"
            levels=read(out/(tag+".axes.json"))
            if len(levels)!=2:
                raise ValueError("incomplete verification "+tag)
            for h in (.32,.24):
                r=read(out/f"{tag}.{h}.audit.json")
                if not r["clean"] or stamp(r)!=stamp(reference):
                    raise ValueError("mismatched physical inputs "+tag)
            boxes[tag]=promotion.box(levels)
            points[tag]=levels[-1]
            changes[tag]={k:abs(v-levels[0][k])/v if v else None for k,v in levels[-1].items()}
            row.update({k:levels[-1][k] for k in ("loss.copper","loop_nH","pickup.peak")})
        after=independent(boxes)
        assert after==sorted(k for k,b in boxes.items() if not any(promotion.dominates(a,b) for a in boxes.values()))
        full=independent({k:{t:[x,x] for t,x in v.items()} for k,v in points.items()})
        assert set(full)<=set(after)
        projection={k:{t:[v[t],v[t]] for t in ("loss.copper","loop_nH","pickup.peak")} for k,v in points.items()}
        audit[n]=dict(before=baseline,after=after,exact=full,changes=changes,
                      projected_before=independent({k:projection[k] for k in baseline}),
                      projected_after=independent(projection))
    with (out/"campaign.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["arm","board","seed","wall","eligible","retained","errors","opens",
            "mechanical","offer","loss.copper","loop_nH","pickup.peak"],extrasaction="ignore")
        w.writeheader()
        w.writerows(records)
    result=dict(arms=arms,audit=audit)
    (out/"results.json").write_text(json.dumps(result,indent=2))
    return result


if __name__=="__main__":
    report(*map(Path,sys.argv[1:]))
