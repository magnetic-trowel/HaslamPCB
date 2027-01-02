# SPDX-License-Identifier: GPL-3.0-or-later
"""Publish the installed-layer sensitivity study separately from the original verdict."""
import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

from results16 import BOARDS,SEEDS,page,write

DIAGNOSTIC=("mixer","bipolar")


def rows(p):
    with p.open() as stream:
        return list(csv.DictReader(stream))


def combine(folder):
    out=folder/"diagnostic"
    out.mkdir(exist_ok=True)
    (out/"analysis").mkdir(exist_ok=True)
    for b in DIAGNOSTIC:
        proof=rows(folder/"installed"/("both-"+b)/"identity.csv")
        before=[v for v in rows(folder/"analysis/gates.csv") if v["board"]==b]
        after=[v for v in rows(folder/"installed/analysis/gates.csv") if v["board"]==b]
        key=lambda r:(r["seed"],r["arm"],r["sha"])
        if set(map(key,before))!=set(map(key,after)):
            raise ValueError("different submissions")
        for v in after:
            initial,=[r for r in before if key(r)==key(v)]
            if v["strict"]!=initial["strict"]:
                receipt,=[r for r in proof if r["sha256"]==v["sha"] and r["arm"]==v["arm"]
                          and r["seed"]==v["seed"]]
                if receipt["only_issue"]!="True" or receipt["equivalent"]!="True":
                    raise ValueError("unproven change")
    for name in ("axes","leaders","gates"):
        path=Path("analysis")/(name+".csv")
        data=[]
        for b in BOARDS:
            src=folder/"installed" if b in DIAGNOSTIC else folder
            data.extend(dict(r,identity="active" if b in DIAGNOSTIC else "strict")
                        for r in rows(src/path) if r["board"]==b)
        write(out/path,data)
    with TemporaryDirectory() as temp:
        root=Path(temp)
        (root/"boards").mkdir()
        shutil.copytree(out/"analysis",root/"analysis")
        for b in BOARDS:
            src=folder/"installed" if b in DIAGNOSTIC else folder
            for png in (src/"boards").glob(b+"-*.png"):
                shutil.copyfile(png,root/"boards"/png.name)
        (folder.parent/"R16-installed.html").write_text(page(root,BOARDS,SEEDS,16,DIAGNOSTIC),encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    combine(**vars(p.parse_args()))
