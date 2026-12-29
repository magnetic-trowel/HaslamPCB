# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare installed offline placement output with KiCad's own pose operations."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import subprocess
import sys


def check_native(src, other, spec):
    import pcbnew as native

    parent = native.LoadBoard(str(src))
    board = native.LoadBoard(str(other))
    if not parent or not board:
        raise ValueError("native load failed")
    row = json.loads(Path(spec).read_text())
    pins = {}
    for footprint in parent.GetFootprints():
        name = footprint.GetReference()
        if name in pins:
            raise ValueError("ambiguous part")
        pins[name] = footprint
    for name,(x,y,a) in row["place"].items():
        f = pins[name]
        if f.IsLocked():
            raise ValueError("attempted locked move")
        f.SetOrientation(native.EDA_ANGLE(a,native.DEGREES_T))
        f.SetPosition(native.VECTOR2I(round(x*1e6), round(y*1e6)))
    pads = 0
    worst = 0.
    for f in board.GetFootprints():
        target = pins.pop(f.GetReference())
        if (target.GetLayer()!=f.GetLayer() or target.GetPosition()!=f.GetPosition()
                or f.GetValue()!=target.GetValue() or f.IsLocked()!=target.IsLocked()
                or abs(math.remainder(f.GetOrientationDegrees()-target.GetOrientationDegrees(),360))>1e-6):
            raise ValueError("different pose for " + f.GetReference())
        for p,q in zip(f.Pads(),target.Pads(),strict=True):
            if (p.GetNumber()!=q.GetNumber() or p.GetNetname()!=q.GetNetname()
                    or tuple(p.GetLayerSet().Seq())!=tuple(q.GetLayerSet().Seq())
                    or p.GetSize()!=q.GetSize()
                    or abs(math.remainder(p.GetOrientationDegrees()-q.GetOrientationDegrees(),360))>2e-6):
                raise ValueError("different pad properties for " + f.GetReference())
            a,b = p.GetPosition(),q.GetPosition()
            worst=max(worst,abs(a.x-b.x),abs(a.y-b.y))
            pads+=1
    if pins or worst>1:
        raise ValueError(("different native pad positions (nm)",worst,sorted(pins)))
    print(json.dumps(dict(pads=pads, max_nm=worst)))


def exercise(path, exe, out):
    from experiment9 import files, execute, read, save
    from seed10 import sha
    key = path.name
    work = out/key
    work.mkdir(parents=True)
    meta = read(path.parent.parent/"inputs.json")[key]
    data = Path(meta["data"])
    board = data/"start.kicad_pcb"
    before = files(board)
    if sha(board)!=meta["pcb"]:
        raise ValueError("changed draft")
    req = dict(read(path/"pose.json"),fixed=sorted(read(data/"fixed.json")),
               drive=read(data/"plan.json").get("drive",[]),seed=meta["seed"])
    checks = dict(read(data/"checks.json"),compact_nets=read(data/"roles.json")["compact"],
                  preserve_nets=read(data/"roles.json")["preserve_nets"])
    save(work/"spec.json",req)
    save(work/"checks.json",checks)

    def run(name,*args):
        # Installed route must work in a clean environment with no CAD on PATH.
        env={k:os.environ[k] for k in ("PATH","OPENBLAS_NUM_THREADS","OMP_NUM_THREADS") if k in os.environ}
        env["PATH"]=os.devnull
        with (work/(name+".out")).open("xb") as f,(work/(name+".log")).open("xb") as log:
            subprocess.run([exe,"-I","-m","haslam_review.review",*args],
                           cwd=work,stderr=log,stdout=f,env=env,check=True)
        return read(work/(name+".out"))

    report = run("layout",board,"--layout","spec.json","--loads",data/"loads.json","--checks","checks.json")
    shortlist = run("next","--report","layout.out","--next")
    key_id = shortlist["id"]
    run("pose","--report","layout.out","--variant",key_id)
    receipt = run("staged",board,"--report","layout.out","--variant",key_id,"--stage","copy")
    copy = work/"copy"/"board.kicad_pcb"
    if (files(board)!=before or sha(copy)!=receipt["board_sha256"] or
            any(files(copy).get(k)!=v for k,v in before.items() if k!=".kicad_pcb")):
        raise ValueError("source or project changed")
    if execute(work,"native",[os.environ["HASLAM_KICAD_PYTHON"],Path(__file__).resolve(),
                              "native",board,copy,"pose.out"])["exit"]:
        raise ValueError(key+" differs from native pose operation")
    if execute(work,"drc",[os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--format","json",
                           "--all-track-errors","-o","check.json",copy])["exit"]:
        raise ValueError(key+" failed DRC invocation")
    rules = read(work/"check.json")
    result = dict(board=meta["board"],seed=meta["seed"],version=report["solver_version"],
                  moved=receipt["moved"], native=read(work/"native.out"),
                  errors=dict(Counter(x["type"] for x in rules["violations"] if x.get("severity")=="error")),
                  expected_pre_route_opens=len(rules["unconnected_items"]))
    save(work/"result.json",result)
    print(key,result["moved"],result["native"],result["errors"],flush=True)


if __name__ == "__main__":
    if sys.argv[1]=="native":
        check_native(*sys.argv[2:])
    else:
        p = argparse.ArgumentParser(description=__doc__)
        p.add_argument("exe",type=Path)
        p.add_argument("out",type=Path)
        p.add_argument("roots",type=Path,nargs="+")
        p.add_argument("--workers",type=int,default=2)
        a=p.parse_args()
        keys=[d for root in a.roots for d in (root/"jobs").glob("*") if (d/"pose.json").is_file()]
        with ThreadPoolExecutor(a.workers) as pool:
            list(pool.map(lambda path:exercise(path,a.exe.absolute(),a.out.resolve()),keys))
