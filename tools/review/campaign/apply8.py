# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply isolated edits to immutable board copies. No verification scores here."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor,as_completed
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from fixtures8 import read, save, sha
from haslam.review.archive import Archive
from haslam.review.neutral import _object
from haslam.review.summary import digest

HERE=Path(__file__).resolve().parent
ARMS=("ordinary","rule","rails","traces","experiments")


def parse(response):
    if response.get("error") or not response.get("text"):
        raise ValueError("model response unavailable")
    text=response["text"].strip()
    block=re.fullmatch(r"```(?:json)?\s*(.*?)\s*```",text,re.S|re.I)
    value=json.loads(block[1] if block else text,object_pairs_hook=_object)
    if not isinstance(value,dict):
        raise ValueError("expected request object")
    json.dumps(value,allow_nan=False)
    return value


def request(value,loads,roles):
    if not isinstance(value,dict) or value.keys()-{"why","geometry","width","tracks"}:
        raise ValueError("unsupported edit")
    if not isinstance(value.get("why",""),str):
        raise ValueError("expected short reason")
    work={k:v for k,v in value.items() if k!="why"}
    if not all(isinstance(v,dict) for v in work.values()):
        raise ValueError("expected edit mappings")
    if not any(work.values()):
        return {}
    return dict(work,editable_nets=sorted(loads),preserve_nets=roles["preserve_nets"])


def prepare_native(edit):
    """Translate locally generated UUIDs to the CAD bridge's unique prefixes."""
    if not edit.get("tracks"):
        return edit
    mapping={k[:8]:v for k,v in edit["tracks"].items()}
    if len(mapping)!=len(edit["tracks"]):
        raise ValueError("ambiguous track prefix")
    return dict(edit,tracks=mapping)


def run(args,log,timeout=120):
    with log.open("ab") as f:
        cmd=list(map(str,args))
        p=subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,check=False)
    if p.returncode!=0:
        lines=log.read_text(errors="replace").splitlines()
        message=next((line for line in reversed(lines) if line.startswith(("ValueError:","TypeError:"))),None)
        raise ValueError(message[:160] if message else f"native operation exited {p.returncode}")


def apply(src,path,work):
    for suffix in (".kicad_pro",".kicad_dru"):
        if src.with_suffix(suffix).exists():
            shutil.copyfile(src.with_suffix(suffix),path.with_suffix(suffix))
    if not work:
        shutil.copyfile(src,path)
        return
    run([os.environ["HASLAM_KICAD_PYTHON"],HERE/"cad.py",src,path,
         json.dumps(work,allow_nan=False,separators=(",",":"))],path.parent/"write.log")
    # SaveBoard may register a schematic sheet in an otherwise unmodified
    # new KiCad project. Keep the parent's precise bytes for the next DRC.
    # Never normalize away an electrical, fabrication or rule change.
    expected=src.with_suffix(".kicad_pro")
    current=path.with_suffix(".kicad_pro")
    if expected.exists() and current.exists() and sha(expected)!=sha(current):
        before,after=read(expected),read(current)
        for project in (before,after):
            project.get("schematic",{}).pop("top_level_sheets",None)
        if before!=after:
            raise ValueError("unexpected project change after refill")
        shutil.copyfile(expected,current)


def drc(path):
    target=path.parent/"drc.json"
    run([os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--format","json","-o",target,path],path.parent/"write.log")
    raw=read(target)
    violations=[r for r in raw["violations"] if r["severity"]=="error"]+raw["unconnected_items"]
    return dict(errors=dict(Counter(r["type"] for r in violations)),opens=len(raw["unconnected_items"]),
                violations=violations,clear=not violations)


def archive_for(key):
    src=Path("starts")/key/"board.kicad_pcb"
    data=Path("data")/key.split("-")[0]
    config={k:read(data/(k+".json")) for k in ("loads","roles","checks")}
    path=Path("live")/key
    path.mkdir(exist_ok=True,parents=True)
    return Archive(path/"archive.db",dict(key=key,**config)),config,src


def prepare(key):
    archive,_,src=archive_for(key)
    try:
        try:
            archive.get("start")
        except ValueError:
            archive.save("start",src)
        if not archive.matches("start",src):
            raise ValueError("frozen start changed")
    finally:
        archive.close()


def submit(key,label,edit,*,parent="start",cost=None):
    archive,config,_=archive_for(key)
    try:
        return attempt(archive,key,label,edit,parent,config,cost)
    finally:
        archive.close()


def attempt(archive,key,label,edit,parent,config,cost):
    if not re.fullmatch("[a-z0-9_-]{1,80}",label):
        raise ValueError("invalid trial name")
    d=Path("live")/key/label
    path=d/"board.kicad_pcb"
    request_id=digest([parent,archive.get(parent)["snapshot"],edit])
    result=d/"outcome.json"
    if result.exists():
        prior=read(result)
        if prior["request_sha256"]!=request_id or (
                prior.get("board_sha256") and not archive.matches(label,path)):
            raise ValueError("stale or changed output")
        return prior
    d.mkdir(parents=True,exist_ok=True)
    src=d/"input/board.kicad_pcb"
    if not src.exists():
        archive.checkout(parent,src)
    if not archive.matches(parent,src):
        raise ValueError("mismatched branch source")
    save(d/"decision.json",edit)
    row=dict(key=key,arm=label,parent=parent,request_sha256=request_id,cost=cost or {})
    t=time.perf_counter()
    try:
        work=request(edit,config["loads"],config["roles"])
        row["action"]=sorted(work.keys()-{"editable_nets","preserve_nets"})
        apply(src,path,work)
        row["apply_s"]=time.perf_counter()-t
        native=drc(path)
        evidence=dict(board_sha256=sha(path),violations=native.pop("violations"))
        archive.save(label,path,parent=parent,request=work,evidence=evidence)
        row.update(**native,board_sha256=evidence["board_sha256"])
    except (KeyError,ValueError,TypeError,OverflowError,subprocess.TimeoutExpired,OSError) as exc:
        row["editor_error"]=type(exc).__name__ if isinstance(exc,(OSError,subprocess.TimeoutExpired)) else str(exc)[:200]
        archive.failed(parent,edit,row["editor_error"])
    row["editor_s"]=time.perf_counter()-t
    save(result,row)
    return row


def from_model(folder,job):
    key,arm=job.rsplit("-",1)
    response=read(folder/"queue"/(job+".1.json"))
    if response.get("error") or "usage" not in response:
        raise RuntimeError(f"missing model response for {job}")
    try:
        edit=parse(response)
    except (ValueError,TypeError):
        edit={"malformed":True}
    cost=dict(model_s=response["duration"],**response["usage"])
    return submit(key,arm,edit,cost=cost)


def from_width(key,scale):
    path=Path("starts")/key
    raw=read(path/"widths.json")[f"width{scale}"]
    widths={k[:8]:w for k,w in raw.items()}
    if len(widths)!=len(raw):
        raise ValueError("colliding track prefixes")
    return submit(key,f"width{scale}",dict(tracks=widths),cost=read(path/"timing.json"))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model",type=Path)
    ap.add_argument("--widths",action="store_true")
    ap.add_argument("--workers",type=int,default=3)
    ap.add_argument("--follow",action="store_true")
    args=ap.parse_args()
    inputs={k:r for k,r in read(Path("starts.json")).items() if r.get("source")}
    failures=[]
    for key in inputs:
        prepare(key)
    with ProcessPoolExecutor(args.workers) as pool:
        active={}
        if args.widths:
            for k in inputs:
                for s in (2,4,8):
                    active[pool.submit(from_width,k,s)]=(k,f"width{s}")
        todo=set(read(args.model/"manifest.json")) if args.model else set()
        while active or todo:
            for f in list(active):
                if f.done():
                    k,arm=active.pop(f)
                    try:
                        r=f.result()
                        print(k,arm,r.get("editor_error",r.get("errors")),round(r["editor_s"],2),flush=True)
                    except Exception as exc:
                        failures.append((k,arm))
                        print("ERROR",k,arm,repr(exc)[:180],flush=True)
            for job in sorted(todo):
                if (args.model/"queue"/(job+".1.json")).exists():
                    active[pool.submit(from_model,args.model,job)]=job.rsplit("-",1)
                    todo.remove(job)
            if not args.follow:
                todo.clear()
            if active or todo:
                time.sleep(.75)
    if failures:
        raise SystemExit(str(failures))


if __name__=="__main__":
    main()
