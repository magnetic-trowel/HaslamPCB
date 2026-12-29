# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched, cold-process timing for saved two-step and one-shot drawing requests."""
import argparse
from pathlib import Path
from statistics import median
from shutil import copyfile

from bridge import Stages
from experiment9 import sha, read, save, files, PCB


def trial(src, work, python, fast):
    out = work/("combined" if fast else "separate")
    out.mkdir(parents=True)
    source = src/"start.kicad_pcb"
    for suffix in files(source):
        copyfile(source.with_suffix(suffix),out/("start"+suffix))
    for k in ("request","path","checks","loads"):
        copyfile(src/(k+".json"),out/(k+".json"))
    stages = {}
    runner = Stages(out, dict(stages=stages), python)
    flags = ["--loads","loads.json","--checks","checks.json"]
    if fast:
        spec = read(out/"request.json")
        if spec.pop("limit")!=1:
            raise ValueError("expected a single placement")
        save(out/"draft.json",dict(layout=spec,paths=read(out/"path.json"),fit=True))
        r = runner.reviewer("draft",[source.name,"--draft","draft.json",*flags,"--stage","drawn"],
                            output="draft-result.json",accept=(0,1))
        if not r["staged"]:
            return dict(status="blocked",step=r["step"],stages=stages)
        geometry = r["geometry"]
    else:
        p = runner.reviewer("layout",[source.name,"--layout","request.json",*flags],output="layout.json")
        name = p["placement"]["alternatives"][0]["id"]
        runner.reviewer("place",[source.name,"--report","layout.json","--variant",name,
                                 "--stage","placed"],output="placed.json")
        f = "placed/"+PCB
        d = runner.reviewer("paths",[f,"--paths","path.json","--checks","checks.json"],output="paths.json")
        geometry = d["options"][0]["geometry"]
        r = runner.reviewer("stage",[f,"--report","paths.json","--variant",d["options"][0]["id"],
                                     "--stage","drawn"],output="receipt.json")
    dest = out/"drawn"/PCB
    if (sha(dest)!=r["board_sha256"] or files(source)!=files(out/source.name)
            or files(dest)!=dict(files(source),**{".kicad_pcb":sha(dest)})):
        raise ValueError("file mismatch")
    return dict(status="ok",sha256=sha(dest),same_as_original=geometry==read(src/"geometry.json"),
                wall=sum(m["wall_s"] for m in stages.values()),
                cpu=sum(m["user_s"]+m["system_s"] for m in stages.values()),
                peak=max(m["peak_rss_KiB"]/1024 for m in stages.values()),stages=stages)


def run(direct,work,python):
    results = []
    for directory in sorted(direct.glob("*assisted")):
        for src in sorted(directory.glob("*")):
            if not src.is_dir():
                continue
            key = directory.name+"-"+src.name
            dest = work/key
            order = (False,True) if len(results)%2==0 else (True,False)
            a = {flag:trial(src,dest,python,flag) for flag in order}
            same = all(t.get("same_as_original") for t in a.values()) and a[True]["sha256"]==a[False]["sha256"]
            row = dict(key=key,matched=same,separate=a[False],combined=a[True])
            save(dest/"times.json",row)
            results.append(row)
            print(key,same,flush=True)
    ok = [r for r in results if r["matched"]]
    print("matched",len(ok),"/",len(results))
    if ok:
        for m in ("wall","cpu","peak"):
            before,after = ([r[k][m] for r in ok] for k in ("separate","combined"))
            print(m,"medians",median(before),median(after),"paired ratio",median(x/y for x,y in zip(before,after)),
                  "max",max(before),max(after))
    save(work/"times.json",results)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("direct","work","python"):
        p.add_argument(name,type=Path)
    a = p.parse_args()
    run(a.direct,a.work,a.python)
