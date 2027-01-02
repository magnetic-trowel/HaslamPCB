# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare one copper offer to the other revision opportunities on the same draft."""
from argparse import ArgumentParser
from itertools import combinations
from collections import Counter

from results17 import BOARDS,SEEDS,HERE,Path,probes,records,eligible,verify,direct,write,validated


def cohort(root,b,s):
    main=records(root/("both-"+b),s,SEEDS)
    extra=validated(root/("edit-"+b)/"judgments.json")["records"]
    candidates={v["arm"]:v for v in extra if v["seed"]==s}
    for k in ("fit","human"):
        if eligible(main[k]) and (k not in candidates or
               any(candidates[k][x]!=main[k][x] for x in ("file_sha","artifact_sha","case","strict"))):
            raise ValueError(f"unmatched {b} {s} {k}")
    pool=root/("independent-pooled-"+b)
    if pool.exists():
        roster=validated(pool/"judgments.json")["records"]
        updated={r["arm"]:r for r in roster if r["seed"]==s}
        for name,old in {**main,**candidates}.items():
            if not old.get("file_sha"):
                continue
            if name not in updated or any(updated[name][k]!=old[k] for k in
                                          ("file_sha","artifact_sha","case","strict")):
                raise ValueError("changed pooled identity "+name)
        main.update(updated)
        candidates.update(updated)
    return {**{k:main[k] for k in ("fit","human","hybrid","retry","capacity2")},
            **{k:candidates.get(k) for k in ("r16combined","r17balanced")}}


def compare(root,b,s):
    group=cohort(root,b,s)
    axes=probes(b,HERE,17)
    for left,right in combinations(group,2):
        a,v=group[left],group[right]
        ok=eligible(a) and eligible(v)
        if ok and a["case"]!=v["case"]:
            raise ValueError("incompatible load case")
        for section,key in axes:
            sign=direct(a,v,section,key) if ok else "no pair"
            if sign in ("lower","higher"):
                x,y=(a,v) if sign=="lower" else (v,a)
                verify(section,key,[x],[y])
            yield dict(board=b,seed=s,left=left,right=right,axis=key,decision=sign,
                       left_ok=eligible(a),right_ok=eligible(v),
                       same=ok and a["artifact_sha"]==v["artifact_sha"])


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    data=[r for b in BOARDS for s in SEEDS for r in compare(args.grade,b,s)]
    write(args.out,data)
    for arm in ("fit","human","hybrid","retry","capacity2","r16combined"):
        print(arm,Counter(r["decision"] for r in data if r["axis"]=="dc_W"
                        and r["left"]==arm and r["right"]=="r17balanced"))
