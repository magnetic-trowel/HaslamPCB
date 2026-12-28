# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze the paired editing experiment from routed, unpolished R7 drafts.

Use only design identity, feasibility, editor action and fixed order to choose
the start. No electrical scores or human poses enter the treatment prompts.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save(path, data):
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True, allow_nan=False, ensure_ascii=False, indent=1))
    tmp.replace(path)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def copy_board(src, dest):
    dest.parent.mkdir(exist_ok=True, parents=True)
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        p=src.with_suffix(suffix)
        if p.exists():
            shutil.copyfile(p, dest.with_suffix(suffix))


DEV = {"analog1","buck5","down1","linear","up1","usb1"}
# Expert-supplied high-dV/dt terminal roles for the fixture briefs, identified
# on the schematic, not by matching net names in the editor or reviewer.
SWITCH = {"buck5":"U1.8","buck6":"U7.2","down1":"U1.2","motor":"Q1.3","up1":"U1.1","up3":"U1.1"}
ARMS = ("ordinary","measure","suggest","combined")


def freeze(src, original):
    with (original/"candidates.csv").open(newline="") as f:
        candidates=list(csv.DictReader(f))
    with (original/"sessions.csv").open(newline="") as f:
        calls={s["job"]:s for s in csv.DictReader(f)}
    drafts={}
    for r in candidates:
        name,seed,arm,step=(r[k] for k in ("board","seed","arm","revision"))
        if arm=="human":
            continue
        key=f"{name}-{seed}"
        group=drafts.setdefault(key,[])
        if r["status"]!="done" or r["clean"]!="True":
            continue
        if step=="B" and calls[f"{key}-{arm}"]["second_action"] not in ("reset","place"):
            continue
        group.append((step,ARMS.index(arm),r["path"]))
    dest=Path("data")
    dest.mkdir()
    for name in sorted({key.split("-")[0] for key in drafts}):
        data=dest/name
        data.mkdir()
        for file in ("fixed.json","brief.json","checks.json","plan.json","loads.json","human.kicad_pcb"):
            shutil.copyfile(src/"data"/name/file,data/file)
        loads=read(data/"loads.json")
        nets={k:set(v) for k,v in loads.items()}
        for net,a,b in read(data/"plan.json")["drive"]:
            nets.setdefault(net,set()).update((a,b))
        compact=[net for net,terms in nets.items() if SWITCH.get(name) in terms]
        if len(compact)!=int(name in SWITCH):
            raise ValueError(f"unresolved switch on {name}")
        save(data/"roles.json",dict(compact=compact,preserve_nets=[]))
    records={}
    for key,options in sorted(drafts.items()):
        name,seed=key.split("-")
        group="development" if name in DEV and seed!="569" else "transfer" if name in DEV else "confirmation"
        entry=records[key]=dict(board=name,seed=seed,group=group)
        if not options:
            entry.update(excluded="no clean unpolished route")
            continue
        source=src/min(options)[-1]
        stats=read(source.with_name("stats.json"))
        if not stats["clean"] or sha(source)!=stats["refilled_sha256"]:
            raise ValueError("changed start")
        target=Path("starts")/key/"board.kicad_pcb"
        copy_board(source,target)
        entry.update(source=source.relative_to(src).as_posix(),board_sha256=sha(target))
        for suffix in (".kicad_pro",".kicad_dru"):
            if target.with_suffix(suffix).exists():
                entry[suffix]=sha(target.with_suffix(suffix))
    save(Path("starts.json"),records)
    print({k:v.get("source","-") for k,v in records.items()})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("source",type=Path)
    p.add_argument("r7_results",type=Path)
    a=p.parse_args()
    freeze(a.source,a.r7_results)
