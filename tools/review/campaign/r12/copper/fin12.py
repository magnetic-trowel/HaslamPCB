# SPDX-License-Identifier: GPL-3.0-or-later
"""Export an explicit before→after relation for every attempted thermal supplement."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path

from experiment9 import files,read,save,sha


def pairs(folder):
    hashes=read(folder/"digests.json")
    if hashes!={k:sha(folder/(k+".json")) for k in ("rows","ledger")}:
        raise ValueError("changed supplement")
    groups=defaultdict(dict)
    for r in read(folder/"rows.json"):
        group=r["board"],r["seed"],r["arm"]
        if r["id"] in groups[group] or files(Path(r["file"]))!=r["files"]:
            raise ValueError("ambiguous or altered board")
        groups[group][r["id"]]=r
    result=[]
    for row in read(folder/"ledger.json"):
        key=row["board"],row["seed"],row["arm"]
        if key not in groups:
            raise ValueError("missing parent")
        eligible=groups.pop(key)
        attempts=row["attempts"]
        parent,=[k for k in ("plain","critic","origin") if k in attempts] or ["input"]
        child,=set(attempts)-{parent,"input"}
        if parent not in eligible or "input" not in eligible:
            raise ValueError("changed or unavailable parent")
        data=attempts[child]
        item=dict(board=key[0],seed=key[1],arm=key[2],before_id=parent,
                  before_files=eligible[parent]["files"],status=data["status"],after_id=None,
                  attempted_id=child)
        if data["method"]!="fin" or data["origin"]["id"]!=parent:
            raise ValueError("wrong operation or ancestry")
        if parent!="input" and (data["origin"]["files"]!=item["before_files"] or
               data["origin"]["edit_sha256"]!=eligible[parent]["edit_sha256"]):
            raise ValueError("different prior edit")
        if child in eligible:
            actual=eligible[child]
            if data["status"]!="checked" or sha(Path(actual["edit"]))!=actual["edit_sha256"]:
                raise ValueError("unverified fin edit")
            item.update(after_id=child,after_files=actual["files"])
        elif data["status"]=="checked":
            raise ValueError("missing eligible fin")
        result.append(dict(item,manifest=str(folder/"rows.json"),rows_sha256=hashes["rows"]))
    if groups:
        raise ValueError("missing ledger entries")
    return result


def export(path,folders):
    rows=[row for folder in folders for row in pairs(folder)]
    if not rows or len({(r["board"],r["seed"],r["arm"]) for r in rows})!=len(rows):
        raise ValueError("missing or duplicate thermal contrasts")
    save(path,rows)
    return sha(path)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("folders",nargs="+",type=Path)
    args=p.parse_args()
    print(export(args.output.resolve(),[d.resolve() for d in args.folders]))
