# SPDX-License-Identifier: GPL-3.0-or-later
"""Atomically register supplemental diagnostics with the independent referee."""
from argparse import ArgumentParser
from pathlib import Path
import csv
from runhost14 import read, save, sha, inputs, publish
from types import SimpleNamespace


def completed(work):
    jobs = inputs(work.parent)
    for b in sorted({j["board"] for j in jobs.values()}):
        group = {k:j for k,j in jobs.items() if j["board"]==b}
        if not all((work/b/str(j["seed"])/"audit.json").is_file() for j in group.values()):
            continue
        stage = work/"complete"/b
        stage.mkdir(parents=True,exist_ok=True)
        alias = stage/b
        if not alias.exists():
            alias.symlink_to((work/b).resolve(),target_is_directory=True)
        if alias.resolve()!=(work/b).resolve():
            raise ValueError("unexpected source")
        publish(SimpleNamespace(work=stage),group,"host")
        target = work/("host-"+b+".json")
        data = read(stage/"host-batch.json")
        if target.exists():
            if read(target)!=data:
                raise ValueError("changed submission")
            continue
        tmp=target.with_suffix(".new")
        save(tmp,data)
        tmp.rename(target)
        print("published",b)


def emit(work,arm):
    rows = read(work/(arm+"-ledger.json"))
    batch = read(work/(arm+"-batch.json"))
    costs = []
    seen = set()
    for r in rows:
        board,seed = r["case"].rsplit("-",1)
        reuse = arm=="pour" and board in seen
        seen.add(board)
        costs.append(dict(board=board,seed=int(seed),arm=arm,status=r.get("status","saved"),
                          sha256=r["sha256"],shared=reuse,
                          wall_s=r.get("wall_s",r.get("seconds")),cpu_s=r.get("cpu_s"),
                          peak_KiB=r.get("peak_KiB")))
    target = work/(arm+"-cost.csv")
    tmp = target.with_suffix(".new")
    with tmp.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=costs[0])
        w.writeheader()
        w.writerows(costs)
    tmp.replace(target)
    for b in sorted(seen):
        members = [m for m in batch if m["board"]==b]
        for m in members:
            if sha(Path(m["file"]))!=m["sha256"]:
                raise ValueError("changed geometry")
        path = work/(arm+"-"+b+".json")
        if path.exists():
            if read(path)!=members:
                raise ValueError("changed registration")
            continue
        tmp = path.with_suffix(".new")
        save(tmp,members)
        tmp.rename(path)
        print(b,len(members))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("arm",choices=("pour","host","completed"))
    a=p.parse_args()
    if a.arm=="completed":
        completed(a.work)
    else:
        emit(a.work,a.arm)
