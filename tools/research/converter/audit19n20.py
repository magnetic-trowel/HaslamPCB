# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Audit independently from search, then refine all physically eligible offspring."""
from pathlib import Path
import sys
import json
import time
import traceback
from haslam.stage import dispatch
from check19n16 import check,save
from verify19n17 import probe


def signature(stem):
    return {suffix:dispatch.digest(stem.with_suffix(suffix)) for suffix in
            (".kicad_pcb",".kicad_pro",".kicad_dru",".haslam_intent.json")
            if stem.with_suffix(suffix).is_file()}


def refine(stem,archive=None):
    """Reuse fine levels only after an independent coarse solve and identity check."""
    target=stem.with_suffix(".probe.json")
    stamp=signature(stem)
    probes=list(stem.parent.glob("*.probe.json"))
    if archive:
        probes.extend(archive.glob("*.probe.json"))
    for f in sorted(probes):
        p=f.with_suffix("").with_suffix("")
        if (p.name.split("-")[1]!=stem.name.split("-")[1] or
                signature(p)!=stamp or p.with_suffix(".fills").read_bytes()!=stem.with_suffix(".fills").read_bytes()
                or p.with_suffix(".axes.json").read_bytes()!=stem.with_suffix(".axes.json").read_bytes()):
            continue
        row=json.loads(f.read_text())
        row["duplicate_of"]=("previous/" if f.parent!=stem.parent else "")+p.name
        save(target,row)
        return
    probe(stem.with_suffix(".fills"))


def audit(work,key,archive=None):
    d=work/key
    path=d/"slots.json"
    out=work/"checked"
    for entry in json.loads(path.read_text()):
        stem=out/(key+"-"+entry["tag"])
        result=stem.with_suffix(".check.json")
        if not result.exists():
            save(result,check(d,d/entry["tag"],out))
        if json.loads(result.read_text())["eligible"] and not stem.with_suffix(".probe.json").exists():
            refine(stem,archive)


def watch(work,arm,worker,count,limit):
    keys=sorted(p.parent.name+"-"+str(seed) for p in (work/"sources").glob("*/dispatch.json")
                for seed in (2309,2417,2531))[worker::count]
    todo={arm+"-"+key:0 for key in keys}
    end=time.monotonic()+limit
    while todo and time.monotonic()<end:
        for k in list(todo):
            f=work/k/"slots.json"
            if not f.exists() or len(json.loads(f.read_text()))<=todo[k]:
                continue
            n=len(json.loads(f.read_text()))
            print(time.ctime(),k,n,flush=True)
            try:
                audit(work,k)
            except Exception:
                traceback.print_exc()
            todo[k]=n
            if n>=2:
                del todo[k]
        if todo:
            time.sleep(8)
    print("remaining",todo,flush=True)


if __name__=="__main__":
    if sys.argv[1]=="--watch":
        watch(Path.cwd(),sys.argv[2],*map(int,sys.argv[3:]))
    else:
        for k in sys.argv[1:]:
            audit(Path.cwd(),k)
