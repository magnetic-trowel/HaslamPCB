# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild a nomination receipt from audited native, FV and field files.

Run with the sealed reference backend on PYTHONPATH, with no reviewer.
The caller pins the manifest and controls how receipt digests are delivered.
"""
from argparse import ArgumentParser
from pathlib import Path

import lock10 as lock
import score10


def assay(data):
    roles = lock.read(data/"roles.json")
    checks = lock.read(data/"checks.json")
    if roles["compact"]:
        checks["compact_nets"] = roles["compact"]
    if (data/"thermal.json").is_file():
        checks["heat"] = lock.read(data/"thermal.json")
    if (data/"switching.json").exists():
        raise ValueError("switching model equivalence needs explicit host mapping")
    return lock.digest([lock.read(data/"loads.json"),checks])


def export(manifest,expected,output,dest,arm):
    if lock.sha(manifest)!=expected:
        raise ValueError("unexpected selection manifest")
    rows = lock.read(manifest)
    sealed = lock.seal(rows)
    if sealed!=lock.read(output/"manifest.json"):
        raise ValueError("different referee inputs")
    report = score10.score(output)
    if report["manifest_sha256"]!=sealed["manifest_sha256"]:
        raise ValueError("audit changed")
    index = {}
    for src,rec,r in zip(rows,sealed["rows"],report["candidates"],strict=True):
        if not src["chosen"] or src["arm"]!=arm:
            continue
        if (r["job"]!=rec["job"] or not r["chosen"] or r["id"]!=src["id"]
                or r["arm"]!=src["arm"] or r["stage"]!="layout"):
            raise ValueError("different trial")
        data = Path(src["data"])
        obj=dict(schema="haslam.review.referee/1",inputs=assay(data),case=rec["case"],job=rec["job"],
                 files=rec["lock"]["files"],manifest_sha256=sealed["manifest_sha256"],
                 score_sha256=report["score_sha256"],candidate=r)
        key = f'{r["board"]}-{r["seed"]}'
        if key in index:
            raise ValueError("repeated case")
        path=dest/(rec["job"]+"-"+str(r["seed"])+".json")
        lock.write(path,obj)
        index[key]=dict(path=str(path.resolve()),sha256=lock.sha(path))
    if lock.sha(manifest)!=expected or lock.seal(rows)!=sealed:
        raise ValueError("sources changed")
    lock.write(dest/"receipts.json",index)
    print(len(index),lock.sha(dest/"receipts.json"))


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("dest",type=Path)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--arm",default="r11")
    a=parser.parse_args()
    export(a.manifest,a.sha256,a.output,a.dest,a.arm)
