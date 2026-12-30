# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the raw distribution output and an additional version-only projection.

Keep raw identities visible even when the only change is the release number.
Reject all other byte differences, including ordering or numerical drift.
"""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median


def body(raw,version):
    data=json.loads(raw)
    if not isinstance(data,dict) or data.get("solver_version")!=version:
        raise ValueError("wrong installed release")
    projected,count=re.subn(rb'("solver_version"\s*:\s*")'+re.escape(version.encode())+b'"',
                            rb'\1VERSION"',raw)
    if count!=1:
        raise ValueError("multiple or malformed revision fields")
    return sha256(projected).hexdigest()


def check(path,original,new):
    report=json.loads((path/"ledger.json").read_text())
    if len({r["sample"] for r in report})!=len(report) or not report:
        raise ValueError("empty or repeated benchmark")
    result=[]
    for row in report:
        folder=path/row["sample"]
        if row!=json.loads((folder/"pair.json").read_text()):
            raise ValueError("trial differs from ledger")
        for name,expected in row["inputs"].items():
            if sha256((folder/name).read_bytes()).hexdigest()!=expected:
                raise ValueError("changed fixture")
        values={}
        hashes=set()
        for kind,version in (("original",original),("new",new)):
            runs=[(k,r) for k,r in row["runs"].items() if k.startswith(kind)]
            for k,r in runs:
                raw=(folder/(k+".json")).read_bytes()
                if (not r["ok"] or r["exit"] or not r["wall_s"]>0 or
                        sha256(raw).hexdigest()!=r["sha"]):
                    raise ValueError("failed timing or stale output")
                hashes.add(body(raw,version))
            values[kind]=dict(repetitions=len(runs),version=version,
                              median_s=median(r["wall_s"] for _,r in runs),
                              median_cpu_s=median(r["cpu_s"] for _,r in runs),
                              peak_MiB=max(r["peak_MiB"] for _,r in runs))
        if values["original"]["repetitions"]!=values["new"]["repetitions"]:
            raise ValueError("unbalanced repeats")
        result.append(dict(sample=row["sample"],slot=row["slot"],**values,identical=row["identical"],
                           speedup=values["original"]["median_s"]/values["new"]["median_s"],
                           same_except_version=len(hashes)==1))
    return result


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("original")
    p.add_argument("new")
    p.add_argument("output",type=Path)
    a=p.parse_args()
    records=check(a.folder,a.original,a.new)
    with a.output.open("x",encoding="utf-8") as out:
        json.dump(records,out,indent=2,sort_keys=True,allow_nan=False)
        out.write("\n")
    if not all(r["same_except_version"] for r in records):
        raise SystemExit("results changed, inspect raw comparisons")
