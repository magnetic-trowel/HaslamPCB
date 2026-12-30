# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent charge sensitivity. Commands never use field results while screening."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

from account12 import load_native,sha
from outcomes12 import read

PILOT={"latch","servo","relay"}
TARGETS={"routed":[("r12","unaided")],"drawings":[("hybrid","native")]}
REVISIONS=("deterministic","control","guided","hybrid")


def pairs(folder):
    """Lock inputs by submitted bytes, include native failures and identical artwork."""
    rows=read(folder/"manifest.json")["rows"]
    data=read(folder/"audit.json")
    if len(rows)!=len(data):
        raise ValueError("unexpected audit length")
    grouped=defaultdict(dict)
    for row,record in zip(rows,data):
        if any(row[k]!=record[k] for k in ("board","seed","arm","id","chosen")):
            raise ValueError("misaligned native record")
        match=grouped[row["board"],row["seed"]]
        if not (row["chosen"] or row["id"]=="input"):
            continue
        meta,stamp=load_native(folder,row)
        path=Path(record["file"])
        if (row["lock"]["files"]!=record["files"] or
                any(sha(path.with_suffix(k))!=v for k,v in record["files"].items())):
            raise ValueError("changed board or project file")
        value=dict(job=row["job"],sha=meta["sha"],stamp=stamp,file=str(path),strict=meta["strict"])
        if row["id"]=="input" and match.setdefault("parent",value)["job"]!=value["job"]:
            raise ValueError("mixed parents")
        if row["chosen"]:
            if row["arm"] in match:
                raise ValueError("duplicate selection")
            match[row["arm"]]=value
    for (name,seed),menu in sorted(grouped.items()):
        for left,right in TARGETS.get(folder.name,[(arm,"parent") for arm in REVISIONS]):
            a,b=menu.get(left),menu.get(right)
            test=dict(group=folder.name,board=name,seed=seed,left=left,right=right,
                      pilot=name in PILOT)
            if not a or not b:
                yield dict(test,status="no-pair"),None
            elif not a["strict"] or not b["strict"]:
                yield dict(test,status="held"),None
            elif a["job"]==b["job"] or a["sha"]==b["sha"]:
                yield dict(test,status="unchanged"),None
            else:
                yield dict(test,after=a["job"],before=b["job"],status="test",
                           receipts=[a["stamp"],b["stamp"]]),(a,b)


def probe(exe,dir_,source,a,b):
    from haslam.review.dc import Snapshot
    from haslam.review.summary import digest
    # Bind an independently reread, native DRC clean, fill-stable trial.
    if not a["strict"] or not b["strict"]:
        raise ValueError("absent independent authority")
    check=Snapshot(a["file"])
    if check.saved.board_sha256!=a["sha"]:
        raise ValueError("changing input")
    ref=dict(refilled=True,producer="KiCad native R12 refill and stability check "+a["stamp"],
             board_sha256=a["sha"],fill_inputs_sha256=digest(check.saved.inputs))
    dir_.mkdir()
    (dir_/"refill.json").write_text(json.dumps(ref))
    (dir_/"request.json").write_text(json.dumps(source))
    cmd=["/usr/bin/time","-o","cost","-f","%M %U %S",str(exe),a["file"],"--before",b["file"],
         "--charge","request.json","--refill-record","refill.json","--refine"]
    env=dict(os.environ,PATH="/no-programs")
    env.pop("PYTHONPATH",None)
    t=perf_counter()
    with (dir_/"screen.json").open("xb") as out,(dir_/"errors").open("xb") as err:
        rc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=err,cwd=dir_,env=env).returncode
    stats=dict(seconds=perf_counter()-t,exit=rc)
    rss,u,s=map(float,(dir_/"cost").read_text().splitlines()[-1].split())
    stats.update(cpu_s=u+s,peak_KiB=rss)
    if rc not in (0,1):
        return dict(stats,invalid=True)
    result=read(dir_/"screen.json")
    if (result["schema"]!="haslam.review.charge/1" or result["board_sha256"]!=a["sha"]
            or result["before_sha256"]!=b["sha"] or digest(source)!=result["request_sha256"]
            or bool(rc)!=bool(result["holds"])):
        raise ValueError("mismatched review")
    return dict(stats,report=sha(dir_/"screen.json"))


def save(path,payload):
    with path.open("x",encoding="utf-8") as f:
        json.dump(payload,f,sort_keys=True,allow_nan=False,indent=1)
        f.write("\n")


def collect(folder,exe,out):
    inputs={k:read(Path(__file__).with_name(k+".json")) for k in ("sources","pencil_sources")}
    if inputs["sources"].keys() & inputs["pencil_sources"].keys():
        raise ValueError("direct sample overlaps")
    tests=[(t,x) for k in [*TARGETS,*("edit"+c for c in "abcdef")] for t,x in pairs(folder/k)]
    out.mkdir()
    wheel,=exe.resolve().parents[2].glob("*.whl")
    save(out/"plan.json",dict(pairs=[v for v,_ in tests],wheel=sha(wheel),exe=sha(exe),
         inputs=inputs,script=sha(Path(__file__))))
    print(len(tests),Counter(t["status"] for t,_ in tests),sha(out/"plan.json"),flush=True)
    records={}
    start=perf_counter()
    for event,task in tests:
        if not task:
            continue
        a,b=task
        pair=a["job"]+"-"+b["job"]
        if pair not in records:
            src=inputs["pencil_sources" if event["group"]=="drawings" else "sources"][event["board"]]
            records[pair]=probe(exe,out/pair,src,a,b)
            print(len(records),event["board"],records[pair]["exit"],flush=True)
    save(out/"timing.json",dict(records=records,seconds=perf_counter()-start,plan=sha(out/"plan.json")))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("exe",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    collect(a.root.resolve(),a.exe.resolve(),a.output)
