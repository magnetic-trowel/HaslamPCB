# SPDX-License-Identifier: GPL-3.0-or-later
"""Blocked paired prompt ablation. Model stage only. No referee access."""
import argparse
import hashlib
from pathlib import Path
import random
import shutil

import seed10
from experiment9 import read, save, sha
from retry10 import message
from run14 import inputs

SEED = 615821
ARMS = ("base1", "base2", "hint1", "hint2")


def schedule(root):
    jobs = inputs(root)
    exact = {}
    for k in sorted(jobs):
        first = root/"runs"/k
        controls = [first/arm for arm in ("fit","capacity")]
        if sha(controls[0]/"placed.kicad_pcb")!=sha(controls[1]/"placed.kicad_pcb"):
            continue
        if not all(sha(controls[0]/name)==sha(controls[1]/name)
                   for name in ("start.kicad_pcb","placed.kicad_pro","board.kicad_pcb","board.kicad_pro")):
            raise ValueError("different physical outcomes")
        if read(controls[0]/"decision.json")["id"]!=read(controls[1]/"decision.json")["id"]:
            raise ValueError("different first ID")
        folders = [root/s/"jobs"/k for s in ("hybrid","capacity2")]
        for name in ("problem.json","reserve.json"):
            hashes = [(sha(d/name) if (d/name).exists() else None) for d in folders]
            if hashes[0]!=hashes[1]:
                raise ValueError("different rules or problem")
        left,right = [read(d/"previous.json") for d in folders]
        for key in ("estimated_route_trials","alternate_placement"):
            if not right.pop(key):
                raise ValueError("empty evidence")
        if left!=right:
            raise ValueError("different common observations")
        exact[k] = dict(first=sha(controls[0]/"placed.kicad_pcb"),
                        board=sha(controls[0]/"board.kicad_pcb"),
                        reserve=sha(folders[0]/"reserve.json") if (folders[0]/"reserve.json").exists() else None,
                        shared=sha(folders[0]/"previous.json"),extended=sha(folders[1]/"previous.json"),
                        problem=sha(folders[0]/"problem.json"))
    if len(exact)!=16:
        raise ValueError("unexpected eligible pairs")
    rng = random.Random(SEED)
    keys = sorted(exact)
    rng.shuffle(keys)
    rows = []
    for start in range(0,len(keys),4):
        arms = list(ARMS)
        offsets = list(range(4))
        rng.shuffle(arms)
        rng.shuffle(offsets)
        for i,k in enumerate(keys[start:start+4]):
            for worker in range(4):
                arm = arms[(worker+offsets[i])%4]
                slot = "b"+hashlib.sha256(f"{SEED}:{k}:{arm}".encode()).hexdigest()[:15]
                rows.append(dict(slot=slot,case=k,worker=worker+1,arm=arm,
                                 source="capacity2" if arm.startswith("hint") else "hybrid"))
    return dict(seed=SEED,parity=exact,rows=rows)


def prepare(root,work,spool):
    plan = schedule(root)
    jobs,hashes = {},{}
    work.mkdir(parents=True)
    queue = spool/"queue"
    queue.mkdir(parents=True)
    for item in plan["rows"]:
        k,s,slot = item["case"],item["source"],item["slot"]
        old = root/s/"jobs"/k
        new = work/"jobs"/slot
        new.mkdir(parents=True)
        for name in ("problem.json","previous.json","reserve.json"):
            if (old/name).exists():
                shutil.copyfile(old/name,new/name)
        jobs[slot] = read(root/s/"inputs.json")[k]
        text = seed10.safe(message(read(new/"problem.json"),read(new/"previous.json")))
        target = queue/(slot+".1.prompt")
        target.write_bytes(text.encode())
        hashes[slot] = sha(target)
        if hashes[slot]!=read(old/"session.json")["question"]:
            raise ValueError("changed paired prompt")
    save(spool/"manifest.json",list(jobs))
    save(spool/"digests.json",hashes)
    save(work/"inputs.json",jobs)
    save(work/"schedule.json",dict(**plan,prompts=hashes))
    print(len(hashes),len(set(hashes.values())),sha(work/"schedule.json"))


def collect(root,work,spool):
    plan = read(work/"schedule.json")
    if {k:v for k,v in plan.items() if k!="prompts"}!=schedule(root):
        raise ValueError("schedule drift")
    if (plan["prompts"]!=read(spool/"digests.json") or
            [t["slot"] for t in plan["rows"]]!=read(spool/"manifest.json")):
        raise ValueError("queue changed")
    seed10.collect(work,spool)
    for t in plan["rows"]:
        session = read(work/"jobs"/t["slot"]/"session.json")
        if session["question"]!=plan["prompts"][t["slot"]]:
            raise ValueError("prompt drift")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("prepare","collect"))
    for field in ("root","work","spool"):
        parser.add_argument(field,type=Path)
    args = parser.parse_args()
    (prepare if args.action=="prepare" else collect)(args.root,args.work,args.spool)
