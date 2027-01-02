# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only R14 study plan and sealed packet identity check."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import gates12 as gate
import lock10 as lock

FILE_SHA="b35aafdcc5015cd2a88920e8811432ad1d9d4a5e351363df1136ca5524f75ac3"
PLAN_SHA="837b378627a07f63628155ae286385937b75bde2b7487899cad20c7f6745db88"


def check(work):
    p=work/"plan"
    if lock.sha(p/"fieldplan.json")!=FILE_SHA or lock.digest(gate.pin(p))!=PLAN_SHA:
        raise ValueError("wrong plan or changed engine")
    counts=Counter()
    for binding in sorted(work.glob("*/binding.json")):
        folder=binding.parent
        if lock.read(binding)["fieldplan_sha256"]!=FILE_SHA:
            raise ValueError("wrong file digest in "+folder.name)
        counts["bindings"]+=1
        for item in folder.glob("support/*.json"):
            if gate.readpacket(item)["fieldplan"]!=PLAN_SHA:
                raise ValueError("wrong support header in "+folder.name)
            counts["support"]+=1
        if not (folder/"complete").exists():
            continue
        doc=gate.readpacket(folder/"judgments.json")
        if doc["fieldplan"]!=PLAN_SHA or doc["manifest"]!=lock.read(folder/"manifest.json")["manifest_sha256"]:
            raise ValueError("wrong score header in "+folder.name)
        counts["judgments"]+=1
        for probe in folder.glob("*/probe-*.json"):
            if gate.readpacket(probe)["binding"]["fieldplan"]!=PLAN_SHA:
                raise ValueError("wrong field header in "+folder.name)
            counts["fields"]+=1
    return dict(counts)


if __name__=="__main__":
    args=ArgumentParser(description=__doc__)
    args.add_argument("work",type=Path)
    print(check(args.parse_args().work))
