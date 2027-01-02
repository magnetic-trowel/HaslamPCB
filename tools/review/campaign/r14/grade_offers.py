# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind post-route interventions to native-qualified, unmodified controls."""
from pathlib import Path
import sys

import gates12 as gate
import lock10 as lock


def cohort(work, queue, dest):
    specs=lock.read(queue)
    if not specs:
        raise ValueError("empty cohort")
    references=lock.read(work/"plan/humans.json")
    controls={}
    originals=[work/"human",*(p.parent/"audit" for p in
                  sorted((work/"batches").glob("*/done")))]
    for src in originals:
        for metadata,item in gate.frozen(src,src/"audit.json"):
            key=(item["board"],item["seed"],item["arm"])
            native=lock.read(src/item["job"]/"native.json")["result"]
            if native["strict"]:
                if key in controls:
                    raise ValueError("repeated parent identity")
                controls[key]=metadata
    parents={}
    labels=set()
    rows=[]
    for r in specs:
        board,seed,arm=r["board"],r["seed"],r["arm"]
        key=board,seed
        if (not arm or arm in ("human","parent") or (key,arm) in labels):
            raise ValueError("ambiguous variant")
        labels.add((key,arm))
        original=controls[board,seed,r["parent_arm"]]
        if original["files"][lock.PCB]!=r["parent_sha256"]:
            raise ValueError("changed parent")
        if key not in parents:
            parents[key]=original
            human,=(a for a in references if (a["board"],a["seed"])==key)
            rows.append(human)
            if original["arm"]!="human":
                rows.append(dict(original,arm="parent"))
        if parents[key]!=original:
            raise ValueError("different control for a single comparison")
        path=Path(r["file"])
        files=lock.hashes(lock.board_files(path))
        if not path.is_absolute() or files!=dict(original["files"],**{lock.PCB:r["sha256"]}):
            raise ValueError("changed candidate bytes or sidecars")
        rows.append(dict(original,arm=arm,id="offer",file=str(path),files=files,stage="layout"))
    lock.seal(rows)
    if dest.exists() and lock.read(dest)!=rows:
        raise ValueError("changed intervention set")
    lock.write(dest,rows)
    print(len(specs),"edits",len(parents),"comparisons",lock.sha(dest))


if __name__=="__main__":
    cohort(*map(Path,sys.argv[1:]))
