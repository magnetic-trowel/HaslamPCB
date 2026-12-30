# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the frozen DRAW10 direct PCB policy on local pre-authorized responses.

Run in the sealed experiment directory. No model client, no automatic routing.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
from time import perf_counter

from binds import bind, digest, read
from draw10 import collect
from ink10 import trial
from onepass10 import OnePass
from redraw10 import prepare
from drawvote10 import make
from vote10 import build, freeze
from drawcost10 import ledger
from experiment9 import save, files, PCB

W = Path.cwd()
V = Path(os.environ["V"])
SEAL = os.environ["PEN_SEAL"]

def checked():
    p = W / "protocol.json"
    if digest(p) != SEAL or bind() != read(p):
        raise ValueError("frozen program, wheel or fixture has changed")

def jobs(stem):
    return read(W / stem / "inputs.json")

def collect_one(stem):
    origin, spool = W / stem, W / (stem+"spool")
    ids = jobs(stem)
    if set(read(spool/"manifest.json")) != set(ids):
        raise ValueError("unexpected response roster")
    if any(not (spool/"queue"/(key+".1.json")).is_file() for key in ids):
        raise ValueError("still awaiting one or more model sessions")
    collect(origin, spool)
    for key in ids:
        session = read(origin/"jobs"/key/"session.json")
        if (session["answer"] != digest(spool/"queue"/(key+".1.json")) or
                session["question"] != digest(spool/"queue"/(key+".1.in"))):
            raise ValueError("model response changed")

def branches(t):
    native = "native"+str(t).zfill(2) if t>1 else "first"
    help_ = "help"+str(t).zfill(2) if t>1 else "first"
    return [(native, "literal"), (help_, "assisted")]

def run(t):
    specs = branches(t)
    for stem in dict(specs):
        collect_one(stem)
    data = [(s, k, v, mode) for s,mode in specs for k,v in jobs(s).items()]
    if len(data)!=28:
        raise ValueError("expected 28 attempted starts")
    def single(row):
        s,key,item,mode = row
        src = W / s / "jobs" / key
        dst = W / (s+mode) / key
        if dst.exists():
            # Never buy a second native run after interruption.
            r = read(dst/"result.json")
            if not r["source_intact"] or r["start_sha256"]!=item["pcb"]:
                raise ValueError("unsafe prior run")
            return
        treatment = OnePass(V) if mode=="assisted" else None
        trial(src, dst, key, item, assist=treatment)
    start = perf_counter()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(single,data))
    checked()
    receipts = {}
    for s,key,item,mode in data:
        folder = W / (s+mode) / key
        if not read(folder/"result.json")["source_intact"]:
            raise ValueError("source changed")
        receipts[(s+mode)+"/"+key] = {p.name:digest(p) for p in folder.iterdir()
            if p.is_file() and p.suffix in (".json",".kicad_pcb",".kicad_pro",".kicad_dru")}
    seal = W/("turn%d.json"%t)
    if not seal.exists():
        save(seal,dict(wall_s=perf_counter()-start,trials=receipts))
    if receipts!=read(seal)["trials"]:
        raise ValueError("trial data changed")
    print(seal.name,digest(seal))

def emit(t):
    sources = branches(t)
    if t<4:
        for (stem,mode),(target,_) in zip(sources,branches(t+1)):
            spool = W / (target+"spool")
            if not (spool/"digests.json").exists():
                prepare(W/stem,W/(stem+mode),W/target,spool,assisted=mode=="assisted")
            print(spool.name,digest(spool/"digests.json"),len(read(spool/"digests.json")),flush=True)
    else:
        groups=make(W)
        save(W/"draw-vote.json",groups)
        votes = W/"votes"
        build(groups,votes)
        print(votes.name,digest(votes/"digests.json"),len(read(votes/"digests.json")),flush=True)

def finish():
    votes = W/"votes"
    for t in range(1,5):
        for stem in dict(branches(t)):
            collect_one(stem)
        for rel,items in read(W/("turn%d.json"%t))["trials"].items():
            for name,d in items.items():
                if digest(W/rel/name)!=d:
                    raise ValueError("artifact changed")
    if not (votes/"seal.json").exists():
        freeze(votes)
    result = ledger(W,votes)
    save(W/"costs.json",result)
    print("audit",digest(votes/"audit.json"),"cost",digest(W/"costs.json"))

if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("turn",type=int,choices=[1,2,3,4,5])
    t = p.parse_args().turn
    checked()
    if t==5:
        finish()
    else:
        run(t)
        emit(t)
