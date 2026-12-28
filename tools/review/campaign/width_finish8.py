# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the R8 width pilot through the same public review and cold backend."""
import argparse
from pathlib import Path
import shutil

from finish8 import BOARD,check_stats
from fixtures8 import read,save,sha
from placement8 import copy_files,files


def freeze(width, joint, out):
    source = read(width/"selection.json")
    reference = read(joint/"starts.json")
    controls = {k:v for k,v in reference.items() if v["seed"]==347}
    items = {row["job"].removesuffix("-ordinary"):row for row in source["items"]}
    if len(items)!=len(source["items"]) or items.keys()!=controls.keys():
        raise ValueError("incomplete width panel")
    paths = {}
    starts = {}
    for key, row in items.items():
        name = row["name"]
        base = controls[key]
        path = width/"pool"/row["key"]/BOARD
        check = width/"checks"/row["key"]
        receipt = read(path.parent/"run.json")
        raw = read(check/"stats.json")
        check_stats(raw,key,path,check)
        if (row["key"]!=base["route"]["pool"] or base["board"]!=name or
                row["files"]!=files(width/row["input"]) or receipt["files"]!=files(path)
                or receipt["placed_files"]!=row["files"] or receipt["proposal"]!=row["proposal"]
                or raw.get("error") or sha(check/"audit.json")!=raw["audit_sha256"]):
            raise ValueError("unmatched placed parent, routing output or grade for "+key)
        for f in ("cad.py","checker/cold8.py","checker/verify.py",
                  *(f"data/{name}/{k}.json" for k in ("fixed","roles","checks","loads"))):
            if sha(joint/f)!=sha(width/f) or sha(width/f)!=raw["sources"][Path(f).name]:
                raise ValueError("changed verification protocol "+f)
        if sha(joint/"installed"/key/"checks.json")!=base["checks_sha256"]:
            raise ValueError("different operating case")
        job = starts[key] = dict(board=name,board_sha256=sha(path),group=base["group"],
                seed=base["seed"],arm="width",run_sha256=sha(path.parent/"run.json"),
                checks_sha256=base["checks_sha256"],parent=base["board_sha256"])
        if raw["clean"]:
            job["source"] = row["key"]
            job.update({s:v for s,v in files(path).items() if s!=".kicad_pcb"})
            paths[key] = path
    out.mkdir(parents=True)
    for f in ("cad.py","checker/cold8.py","checker/verify.py"):
        (out/f).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(joint/f,out/f)
    for key,job in starts.items():
        for folder in (Path("data")/job["board"], Path("installed")/key, Path("checks")/job["board"]/"human"):
            shutil.copytree(joint/folder,out/folder)
        if key in paths:
            copy_files(paths[key],out/"starts"/key/BOARD)
    save(out/"starts.json",starts)
    save(out/"selection.json",dict(width=sha(width/"selection.json"),joint=sha(joint/"starts.json"),
                                   starts=sha(out/"starts.json")))
    print(len(starts),"starts",len(paths),"usable")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for param in ("width","joint","out"):
        parser.add_argument(param,type=Path)
    freeze(**vars(parser.parse_args()))
