# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-lock replay of independent offers. No solver grades in the selection step."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import json
import os
import subprocess
from time import perf_counter

from account12 import load_native,sha
from outcomes12 import read
from screen12 import inputs


def plan(panel):
    index=defaultdict(dict)
    for k in "abcdef":
        folder=panel/("edit"+k)
        audit=read(folder/"audit.json")
        for row,doc in zip(read(folder/"manifest.json")["rows"],audit,strict=True):
            if any(row[key]!=doc[key] for key in ("board","seed","id","arm","chosen")):
                raise ValueError("misaligned plans")
            if row["id"] not in {"automatic","origin","input"}:
                continue
            meta,stamp=load_native(folder,row)
            path=Path(doc["file"])
            if (doc["files"]!=row["lock"]["files"] or
                    any(sha(path.with_suffix(k))!=v for k,v in doc["files"].items())):
                raise ValueError("layout changed")
            item=dict(job=row["job"],file=str(path),data=doc["data"],sha=meta["sha"],
                      strict=meta["strict"],stamp=stamp)
            group=index[row["board"],row["seed"]]
            other=group.setdefault(row["id"],item)
            if any(item[k]!=other[k] for k in ("sha","strict","data")):
                raise ValueError("inconsistent duplicate")
    return [dict(board=board,seed=seed,offers=offers) for (board,seed),offers in sorted(index.items())]


def selected(offers):
    out={}
    existing=set()
    for k in ("input","origin","automatic"):
        trial=offers.get(k)
        if not trial or not trial["strict"] or trial["sha"] in existing:
            continue
        existing.add(trial["sha"])
        out[k]=trial
    return out


def save(path,value):
    with path.open("x") as out:
        json.dump(value,out,indent=2,sort_keys=True,allow_nan=False)
        out.write("\n")


def prepare(item,folder,source):
    from haslam.review.dc import Snapshot
    from haslam.review.summary import digest
    use=selected(item["offers"])
    if "input" not in use or len(use)<2:
        return False
    paths={}
    records={}
    for key,entry in use.items():
        copy=Snapshot(entry["file"])
        if copy.saved.board_sha256!=entry["sha"]:
            raise ValueError("modified layout")
        paths[key]=entry["file"]
        records[key]=dict(refilled=True,producer="KiCad native R12 stable refill "+entry["stamp"],
                          board_sha256=entry["sha"],fill_inputs_sha256=digest(copy.saved.inputs))
    loads,checks=inputs(Path(use["input"]["data"]))
    save(folder/"portfolio.json",dict(boards=paths,loads=loads,checks=checks,baseline="input",
                                     pitch_mm=.5,refill_records=records))
    save(folder/"sources.json",source)
    return True


def screen(folder,exe):
    cmd=["/usr/bin/time","-f","%M %U %S","-o","rss",str(exe),
         "--portfolio","portfolio.json","--tradeoffs","--charge","sources.json"]
    env=dict(os.environ,PATH="/no-programs")
    env.pop("PYTHONPATH",None)
    t=perf_counter()
    with (folder/"screen.json").open("xb") as out,(folder/"stderr").open("xb") as err:
        rc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err,cwd=folder,env=env).returncode
    elapsed=perf_counter()-t
    r,user,sys=map(float,(folder/"rss").read_text().splitlines()[-1].split())
    result=dict(exit=rc,seconds=elapsed,cpu_s=user+sys,peak_MiB=r/1024,
                digest=sha(folder/"screen.json"))
    if rc in (0,1) and (folder/"screen.json").stat().st_size:
        report=read(folder/"screen.json")
        if report["schema"]!="haslam.review.alternatives/1" or report["recommended"] is not None:
            raise ValueError("unexpected comparison result")
        result.update(retained=report["retained"],holds=list(report["holds"]),status=report["status"])
    return result


def replay(panel,exe,out):
    items=plan(panel)
    sources=read(Path(__file__).with_name("sources.json"))
    out.mkdir()
    wheel,=exe.resolve().parents[2].glob("*.whl")
    save(out/"plan.json",dict(items=items,sources=sources,wheel=sha(wheel),command=sha(exe)))
    print("planned",len(items),sha(out/"plan.json"),flush=True)
    results=[]
    for item in items:
        board=item["board"]
        folder=out/(board+"-"+str(item["seed"]))
        folder.mkdir()
        if not prepare(item,folder,sources[board]):
            stats=dict(status="no separate clean offer")
        else:
            stats=screen(folder,exe)
        stats.setdefault("status","error")
        results.append(dict(board=board,seed=item["seed"],**stats))
        save(folder/"result.json",results[-1])
        print(board,stats["status"],stats.get("holds",[]),int(stats.get("seconds",0)),flush=True)
    save(out/"results.json",results)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("panel","exe","out"):
        p.add_argument(k,type=Path)
    a=p.parse_args()
    replay(a.panel.resolve(),a.exe.resolve(),a.out)
