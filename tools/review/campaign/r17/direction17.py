# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic only. Does co-movement of both interval ends prioritize verification?"""
from argparse import ArgumentParser
from collections import Counter
from results17 import BOARDS, SEEDS, Path, read, direct, eligible, validated, write


def shift(doc,before,after,key):
    directions=set()
    for report in (doc,doc.get("refined_subset",doc)):
        if report.get("holds"):
            return "held"
        table=report["measurements"].get(key)
        if not table or None in table:
            return "held"
        data=dict(zip(report["order"],table,strict=True))
        for a,b in zip(data[before],data[after],strict=True):
            directions.add("lower" if a>b else "higher" if a<b else "overlap")
    return directions.pop() if len(directions)==1 else "overlap"


def compare(tag,board,seed,saved,first,second,before,after):
    if not eligible(first) or not eligible(second) or first["case"]!=second["case"]:
        raise ValueError("invalid holdout")
    if saved["board_sha256"]!={before:first["file_sha"],after:second["file_sha"]}:
        raise ValueError("not the same layouts")
    for k,axis in (("drive_copper_nH","loop_H"),("copper_partial_pH","copper_mutual_H")):
        hint=shift(saved,before,after,k+"/transient")
        full=direct(second,first,"axes",axis+"/transient")
        status=("held" if hint not in ("lower","higher") else
                "unresolved" if full not in ("lower","higher") else
                "confirmed" if hint==full else "reversed")
        yield dict(group=tag,board=board,seed=seed,metric=axis,hint=hint,full=full,outcome=status)


def rows(root):
    import results16 as old
    for test,source,boards,seeds,first in (("placement",root,BOARDS,SEEDS,"fit"),
             ("archive",root.parent/"editorR16",old.BOARDS,old.SEEDS,"capacity")):
        for b in boards:
            for s in seeds:
                f=source/"lead/own"/f"{b}-{s}"/"comparison.json"
                if not f.exists():
                    continue
                inputs=validated(source/"grade"/("both-"+b)/"judgments.json")["records"]
                by={v["arm"]:v for v in inputs if v["seed"]==s}
                yield from compare(test,b,s,read(f),by[first],by["capacity2"],first,"capacity2")
    for b in BOARDS:
        inputs=validated(root/"grade"/("edit-"+b)/"judgments.json")["records"]
        for s in SEEDS:
            by={v["arm"]:v for v in inputs if v["seed"]==s}
            for a,c,name in (("fit","r16combined","result"),("fit","r17balanced","result"),
                             ("r16combined","r17balanced","sibling")):
                f=root/"copper/jobs"/f"{b}-{s}"/c/(name+".json")
                if f.exists() and f.stat().st_size:
                    yield from compare(a+"-"+c,b,s,read(f),by[a],by[c],"before","after")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    data=list(rows(a.root))
    write(a.out,data)
    for category in ("placement","archive","edits"):
        for axis in ("loop_H","copper_mutual_H"):
            print(category,axis,Counter(x["outcome"] for x in data if x["metric"]==axis and
                (x["group"]==category or (category=="edits" and "-" in x["group"]))))
