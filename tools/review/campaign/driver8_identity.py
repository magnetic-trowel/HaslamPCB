# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare a compatible release's complete public exchange after driver8.py replay."""
import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path

import driver8 as d
from fixtures8 import read, save, sha


def rebind(request, card, target):
    """Change only protocol ID fields after verifying both releases' ordered actions."""
    old,new = map(d.verified_variants,(request,target))
    if list(old.values())!=list(new.values()) or old.keys()&new.keys():
        raise ValueError("different proposals or reused release IDs")
    ids = dict(zip(old,new,strict=True))
    report,initial = deepcopy(request),deepcopy(card)
    report["solver_version"] = target["solver_version"]
    for item in report["assist"]["variants"]:
        item["id"] = ids[item["id"]]
    if trial := initial.get("trial"):
        trial["id"] = ids[trial["id"]]
        if other := trial.get("without_compact_additions"):
            other["id"] = ids[other["id"]]
    return report,initial


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--before",required=True,type=Path)
    args = p.parse_args()
    jobs = d.plans()
    replay = args.out/"replay.json"
    evidence = read(replay)
    folders = args.before,args.out
    if (evidence["pending"] or set(evidence["records"])!=jobs.keys()
            or evidence["plans"]!=[sha(f/"plan.json") for f in folders]):
        raise ValueError("incomplete or unrelated replay")
    counts,records = Counter(),{}
    for key,info in jobs.items():
        a,b = (f/key for f in folders)
        rows = [d.summarize(key,info,f) for f in (a,b)]
        if [r["receipt_sha256"] for r in rows]!=evidence["records"][key]["receipts"]:
            raise ValueError("changed release evidence")
        request,card = rebind(read(a/"request.json"),read(a/"next.json"),read(b/"request.json"))
        counts["reissued"] += len(request["assist"]["variants"])
        item = records[key] = {}
        for name,expected in (("request.json",request),("next.json",card),("output.json",None)):
            paths = a/name,b/name
            if name=="output.json" and all(not path.exists() for path in paths):
                continue
            if expected is None:
                expected = read(paths[0])
            same = d._digest(expected)==d._digest(read(paths[1]))
            hashes = [sha(path) for path in paths]
            item[name] = dict(sha256=hashes,equivalent=same)
            counts[name+"_count"] += 1
            counts[name+"_bytes"] += hashes[0]==hashes[1]
            counts[name+"_equivalent"] += same
    save(args.out/"identity.json",dict(replay_sha256=sha(replay),summary=counts,records=records))
    print(dict(counts))


if __name__=="__main__":
    main()
