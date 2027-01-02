# SPDX-License-Identifier: GPL-3.0-or-later
"""Pair each Indicators field on the final readback to a measured or identical parent probe."""
from pathlib import Path
import csv
import sys
import grade20
import grade_coverage as coverage
import lock10 as lock
import gates12 as g
import dispatch12


def rows(work,name,donor):
    root=work/name
    prior=work/donor
    plan=work/"plan"
    if lock.sha(plan/"fieldplan.json")!=grade20.PLAN or lock.digest(g.pin(plan))!=grade20.HEADER:
        raise ValueError("unexpected assessor")
    warm=root/"warm-exclusive.json"
    src=g.readpacket(warm)
    if src["code"]["controls"]!=lock.sha(prior/"audit.json"):
        raise ValueError("changed parent study")
    reference=Path(__file__).with_name("grade_novel.py")
    log,_,extra=coverage.field_log(root,reference)
    expected,pending=dispatch12.tasks(root,plan,())
    if pending or set(log["jobs"])!=set(expected):
        raise ValueError("missing probe")
    old={r["job"] for _,r in g.frozen(prior,prior/"audit.json")}
    seen=set()
    for key,record in sorted(log["jobs"].items()):
        job,pitch=key.split("-",1)
        relative=Path(job)/("probe-"+pitch+".json")
        packet=g.readpacket(root/relative)
        if packet["binding"]["job"]!=job or packet["pitch_mm"]!=float(pitch):
            raise ValueError("changed probe")
        digest=lock.sha(root/relative)
        if job in old:
            if key in src["jobs"] or lock.sha(prior/relative)!=digest:
                raise ValueError("shared probe did not replay exactly")
            source=donor
        else:
            if record["status"]!="measured" or record!=src["jobs"][key]:
                raise ValueError("missing measurement")
            source=name
            seen.add(key)
        yield dict(study=name,job=job,pitch_mm=pitch,source=source,probe_sha256=digest,
                   field_receipt_sha256=extra["warm_sha256"])
    if seen!=src["jobs"].keys():
        raise ValueError("unaccounted computation")


def main(work,out):
    studies=("both-indicators","edit-indicators","independent-return-edit-indicators")
    table=[r for donor,name in zip(studies,studies[1:]) for r in rows(work,name,donor)]
    with out.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    print(len(table),"jobs",sum(r["source"]!=r["study"] for r in table),"exact replays",lock.sha(out))


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))
