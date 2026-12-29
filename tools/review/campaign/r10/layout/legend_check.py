# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired native check of visible reference-field positions on isolated copies.

The input is a JSON list of {id,file,pcb_sha256}. The original board, rules
and sidecars are immutable. Output filenames never derive from source paths.
"""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from statistics import median
import subprocess
from time import perf_counter

from haslam.board import sexpr as sx
from haslam.review import stage
from haslam.review.silk_text import compose


def stamp(raw):
    return sha256(raw).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def verify(source,edited,report):
    """Prove the change set again using decoded S-expressions, fills included."""
    if set(source)!=set(edited):
        raise ValueError("changed project files")
    for ext,raw in source.items():
        if ext!=".kicad_pcb" and edited[ext]!=raw:
            raise ValueError("changed design rules")
    def tree(files):
        return sx.parse(files[".kicad_pcb"].decode("utf-8"))
    before,after = tree(source),tree(edited)
    moved = {r["ref"]:r for r in report["moves"]}
    for name,row in moved.items():
        for doc,key in ((before,"from_local_mm"),(after,"to_local_mm")):
            (fp,label), = [(fp,p) for fp in sx.kids(doc,"footprint")
                           for p in sx.kids(fp,"property") if p[1:3]==["Reference",name]]
            if (sx.flag(fp,"locked") or sx.flag(label,"locked") or sx.flag(label,"hide")
                    or sx.value(label,"layer") not in ("F.SilkS","B.SilkS")):
                raise ValueError("a locked, hidden or non-silk reference changed")
            at, = sx.kids(label,"at")
            if list(map(float,at[1:3]))!=row[key]:
                raise ValueError("position differs from receipt")
            at[1:3] = ["X","Y"]
    if before!=after:
        raise ValueError("unreported drawing, placement, routing, assembly or fill changes")


def drc(folder):
    target = folder/"drc.json"
    pcb = folder/"board.kicad_pcb"
    cmd = [os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors",
           "--format","json","-o",target,pcb]
    with (folder/"native.log").open("x") as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    checks = read(target)
    rows = checks["violations"]
    labels = Counter((r["type"],tuple(sorted(i.get("uuid","") for i in r["items"])))
                     for r in rows if r["type"].startswith("silk_"))
    return dict(silk=Counter(r["type"] for r in rows if r["type"].startswith("silk_")),
                errors=Counter(r["type"] for r in rows if r["severity"]=="error"),
                other=Counter(r["type"] for r in rows if not r["type"].startswith("silk_")),
                opens=len(checks["unconnected_items"]),drc_sha256=stamp(target.read_bytes())),labels


def trial(root,row):
    folder = root/row["id"]
    folder.mkdir()
    source = Path(row["file"])
    before = stage._files(source)
    if stamp(before[".kicad_pcb"])!=row["pcb_sha256"]:
        raise ValueError("changed source digest")
    stage._write(folder/"original",before)
    start = perf_counter()
    report = compose(source,{"move":"all"},folder/"trial")
    seconds = perf_counter()-start
    (folder/"report.json").write_text(json.dumps(report,allow_nan=False,sort_keys=True))
    if not report["staged"]:
        stage._write(folder/"trial",before)
    after = stage._files(folder/"trial/board.kicad_pcb")
    verify(before,after,report)
    origin,base = drc(folder/"original")
    final,new = drc(folder/"trial")
    if before!=stage._files(source):
        raise ValueError("source changed during the trial")
    if after!=stage._files(folder/"trial/board.kicad_pcb"):
        raise ValueError("editor changed the staged files")
    result = dict(id=row["id"],parent_sha256=report["parent_sha256"],
                  board_sha256=report["board_sha256"],seconds=seconds,
                  moved=[v["ref"] for v in report["moves"]],before=origin,after=final,
                  added=sum((new-base).values()),removed=sum((base-new).values()))
    print(row["id"],len(result["moved"]),sum(base.values()),sum(new.values()),
          result["added"],final["opens"],final["errors"],round(seconds,3),flush=True)
    return result


if __name__=="__main__":
    parser = ArgumentParser()
    parser.add_argument("manifest",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--jobs",type=int,choices=[1,2],default=1)
    args = parser.parse_args()
    rows = read(args.manifest)
    ids = {r["id"] for r in rows}
    if not rows or len(ids)!=len(rows) or not all(re.fullmatch(r"[\w-]+",key) for key in ids):
        raise ValueError("require unique safe trial IDs")
    args.output.mkdir(parents=True)
    with ThreadPoolExecutor(args.jobs) as pool:
        records = list(pool.map(lambda q:trial(args.output,q),rows))
    output = args.output/"summary.json"
    output.write_text(json.dumps(records,allow_nan=False,sort_keys=True))
    print("Median seconds",median(r["seconds"] for r in records),"SHA256",stamp(output.read_bytes()))
