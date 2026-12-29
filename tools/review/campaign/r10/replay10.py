# SPDX-License-Identifier: GPL-3.0-or-later
"""Remeasure sealed drawing menus from a genuinely blank common design.

A net frozen within a drawing trial can legitimately be different on a new
layout of the same blank. Keep every input and its own evidence immutable.
This is an offline, read-only comparison of independently authored drawings.
Do not use this protocol for edits of a populated parent or as edit permission.
"""
from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench10 import REVIEW, offline
from experiment9 import files, read, save, sha
from haslam.review.dc import Snapshot
from pilot import inputs


def load_slates(root,expected,arm):
    sealed = root/"vote"/"audit.json"
    if sha(sealed)!=expected:
        raise ValueError("unsealed drawing panel")
    groups = defaultdict(list)
    for row in read(sealed):
        if row["arm"]==arm:
            groups[f'{row["board"]}-{row["seed"]}'].append(row)
    if groups.keys()!=read(root/"first"/"inputs.json").keys():
        raise ValueError("use a cohort where every menu has a clean input")
    return groups


def run(python,root,out,key,rows,confirm, *, blank=False):
    dest=out/key
    dest.mkdir(parents=True)
    meta=read(root/"first"/"inputs.json")[key]
    data=Path(meta["data"])
    source=data/"start.kicad_pcb"
    board=Snapshot(source).board
    if (sha(source)!=meta["pcb"] or board.tracks or board.vias or board.copper or
            any(z.locked for z in board.zones)):
        raise ValueError("requires the original blank without preserved routes or locked pours")
    loads,checks,_,_=inputs(data)
    # These holds apply inside a single drawing. All nets are independently
    # routed from the blank on each attempt, with no parent route to retain.
    observed=checks.get("preserve_nets",[])
    menu={}
    for row in rows:
        path=Path(row["file"])
        stored=read(path.parent/"result.json")
        if (data!=Path(row["data"]) or row["id"] in menu or files(path)!=row["files"]
                or sha(path)!=row["pcb_sha256"] or stored.get("errors")!={} or stored.get("opens")!=0
                or stored["start_sha256"]!=meta["pcb"] or stored["seed"]!=meta["seed"]):
            raise ValueError("unverified alternative")
        menu[row["id"]]=str(path)
    original,=[row["id"] for row in rows if row["chosen"]]
    spec=dict(boards=menu,baseline=min(menu),checks=dict(checks,preserve_nets=[]),loads=loads,pitch_mm=.5)
    if blank:
        del spec["baseline"]
        spec["blank"]=str(source)
    if observed:
        spec["observe_nets"]=observed
    save(dest/"portfolio.json",spec)
    args=(*REVIEW,"--portfolio","portfolio.json")
    if confirm:
        args+=("--refine",)
    measurements=offline(dest,python,"measured",*args)
    contrast=offline(dest,python,"comparison",*REVIEW,"--report","measured.out","--tradeoffs")
    if set(measurements["records"])!=set(menu) or any(
            measurements["records"][k]["board_sha256"]!=sha(Path(p)) for k,p in menu.items()):
        raise ValueError("changed board during comparison")
    card = contrast.get("complements") or {}
    save(dest/"selection.json",dict(original=original,default=measurements["recommended"],
         complements=[r["choice"] for r in card.get("alternatives",[])],
         unresolved=measurements["unresolved"],preferred_axis=measurements["prefer"],
         checks=checks,
         hashes={p.name:sha(p) for p in dest.iterdir() if p.suffix in (".out",".json")}))
    print(key,len(menu),original,measurements["recommended"],len(measurements["unresolved"]),flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("python",type=Path)
    p.add_argument("audit")
    p.add_argument("--arm",default="hybrid")
    p.add_argument("--refine",action="store_true")
    p.add_argument("--blank",action="store_true",help="bind all drawings directly to the common unrouted design")
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--keys",nargs="+")
    a=p.parse_args()
    groups=load_slates(a.root,a.audit,a.arm)
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(lambda k:run(a.python.absolute(),a.root,a.out,k,groups[k],a.refine,blank=a.blank),
                      a.keys or groups))
