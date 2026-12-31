# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce independent copper offers, native saves, timings, and held edits."""
import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
from time import monotonic

R13 = "6198ec0ff96f0c027ace32a35ef898779304856ffbce36a1df6f34cfc4fc6cfd"
SEEDS = (12721,38867,58309)
ARMS = ("raw","retry","fit","hybrid","capacity","capacity2")


def read(p):
    return json.loads(p.read_bytes())


def save(p,data):
    with p.open("x") as f:
        json.dump(data,f,sort_keys=True,indent=1,allow_nan=False)


def stamp(p):
    return sha256(p.read_bytes()).hexdigest()


def bundle(pcb):
    return {suffix:stamp(pcb.with_suffix(suffix))
            for suffix in (".kicad_pcb",".kicad_pro",".kicad_dru")
            if pcb.with_suffix(suffix).is_file()}


def choose(gates, boards, seeds=SEEDS):
    rows = {}
    for r in gates:
        b,s,a = r["board"],int(r["seed"]),r["arm"]
        if b not in boards or s not in seeds or a not in ARMS:
            continue
        if (b,s,a) in rows:
            raise ValueError("duplicate gate")
        if r["strict"] not in ("True","False"):
            raise ValueError("missing gate outcome")
        if r["strict"]=="True" and (r["opens"]!="0" or r["errors"]!="0"
                or r["mechanical"]!="True" or len(r["sha256"])!=64):
            raise ValueError("inconsistent strict receipt")
        rows[b,s,a] = r if r["strict"]=="True" else None
    result = []
    for board in sorted(boards):
        def selection(order,seedset):
            for seed in seedset:
                for arm in order:
                    if (board,seed,arm) not in rows:
                        raise ValueError("missing gate")
                    if rows[board,seed,arm]:
                        return rows[board,seed,arm]
        for seed in seeds:
            if r:=selection(ARMS,[seed]):
                result.append(dict(r,selection="common"))
        if r:=selection(ARMS[-2:],seeds):
            if r["sha256"] not in {t["sha256"] for t in result if t["board"]==board}:
                result.append(dict(r,selection="placement"))
    return result


def select(menu,method):
    records = {v["id"]:v for v in menu["trials"]}
    if len(records)!=len(menu["trials"]):
        raise ValueError("duplicate IDs")
    if method.startswith("model"):
        choices = {}
        for r in menu["trials"]:
            if r["kind"]=="projected":
                choices.setdefault("projected",r["id"])
            elif r.get("relation")=="preserves_projection":
                choices.setdefault("extended",r["id"])
        return choices
    names = ("first","forecast","compact")
    if method=="r14":
        names += ("joint","quiet")
    offers = menu["independent_offers"]
    entries = {k:offers[k] for k in names if k in offers}
    if any(records[key]["origin"]!="automatic" for key in entries.values()):
        raise ValueError("authored or derived idea in automatic slot")
    return entries


def experiment(parent, data, out, wheel, cad, sources, method, proposal=None):
    """Use a separate process for each CLI call. Preserve raw bytes and errors."""
    out.mkdir(parents=True,exist_ok=False)
    pcb = Path(parent["file"])
    before = bundle(pcb)
    if parent["sha256"]!=before[".kicad_pcb"]:
        raise ValueError("different parent")
    review = wheel.parent/"env/bin/haslam-review"
    ledger = dict(board=parent["board"],seed=int(parent["seed"]),parent_arm=parent["arm"],
                  parent_sha256=parent["sha256"],method=method)
    row = dict(**ledger,wheel=stamp(wheel),jobs={},submitted=[],held={},repeated={},
               inputs={k:stamp(data/(k+".json")) for k in ("loads","checks")})
    def call(key,argv):
        start = monotonic()
        path = out/(key+".json")
        timing = out/(key+".time")
        with path.open("xb") as f, (out/(key+".log")).open("xb") as err:
            run = subprocess.run(["/usr/bin/time","-f","%U %S %M","-o",timing,
                                  *argv],stdout=f,stderr=err,check=False)
        u,s,rss = timing.read_text().splitlines()[-1].split()
        row["jobs"][key] = dict(code=run.returncode,seconds=monotonic()-start,
                                cpu_s=float(u)+float(s),rss_KiB=int(rss))
        return run.returncode,path

    def stage():
        flags = []
        if method=="r13":
            if row["wheel"]!=R13:
                raise ValueError("wrong R13 control wheel")
        else:
            save(out/"sources.json",sources)
            row["inputs"]["sources"] = stamp(out/"sources.json")
            flags.extend(["--charge",out/"sources.json"])
        if method.startswith("model"):
            if not proposal or stamp(Path(proposal["parent"]))!=parent["sha256"]:
                raise ValueError("wrong author start")
            request = read(Path(proposal["edit"]))
            edit = {k:v for k,v in request.items() if k in ("geometry","width","tracks")}
            if not edit:
                row["held"]["request"]="no author edit"
                return
            save(out/"edit.json",edit)
            flags.extend(["--edit",out/"edit.json"])
            row["inputs"]["edit"] = stamp(out/"edit.json")
        code,screen = call("screen",[review,pcb,"--loads",data/"loads.json","--checks",
                                   data/"checks.json","--pitch","0.5","--assist",*flags])
        if code not in (0,1) or not screen.stat().st_size:
            row["held"]["screen"]="screen did not produce a usable report"
            return
        review_data = read(screen)
        if (review_data["board_sha256"]!=parent["sha256"] or
                (method!="r13" and review_data["assist"].get("charge_request")!=sources)):
            raise ValueError("different controls or charge declaration")
        code,path = call("menu",[review,"--report",screen,"--variant","all"])
        if code not in (0,1) or not path.stat().st_size:
            row["held"]["menu"]="menu unavailable"
            return
        menu = read(path)
        if menu["board_sha256"]!=parent["sha256"]:
            raise ValueError("menu from different parent")
        chosen = row["selected"] = select(menu,method)
        if not chosen:
            row["held"]["menu"]="no applicable offer"
        seen = {}
        for label,key in chosen.items():
            if key in seen:
                row["repeated"][label]=seen[key]
                continue
            seen[key]=label
            work = out/(label+"-staged")
            code,path = call(label,[review,pcb,"--report",screen,"--variant",key,"--stage",work])
            if code or not (work/"board.kicad_pcb").is_file():
                row["held"][label]="staging"
                continue
            receipt = read(path)
            if (receipt["parent_sha256"]!=parent["sha256"] or
                    receipt["board_sha256"]!=stamp(work/"board.kicad_pcb")):
                raise ValueError("wrong staging receipt")
            dest = out/label/"board.kicad_pcb"
            dest.parent.mkdir()
            for suffix in before.keys()-{".kicad_pcb"}:
                copyfile(pcb.with_suffix(suffix),dest.with_suffix(suffix))
            code,_ = call(label+"-refill",[os.environ["HASLAM_KICAD_PYTHON"],cad,
                                         work/dest.name,dest,"{}"])
            if code or not dest.exists():
                row["held"][label]="refill"
                continue
            target = out/"same-rules"/label/dest.name
            target.parent.mkdir(parents=True)
            copyfile(dest,target)
            for suffix in before.keys()-{".kicad_pcb"}:
                copyfile(pcb.with_suffix(suffix),target.with_suffix(suffix))
            sha = stamp(dest)
            if bundle(target)!={**before,".kicad_pcb":sha}:
                raise ValueError("native transfer changed project")
            if sha==parent["sha256"]:
                row["held"][label]="unchanged PCB bytes"
                continue
            row["submitted"].append({k:v for k,v in dict(ledger,arm=method+"-"+label,
                                                    file=str(target),sha256=sha).items()
                                     if k!="method"})
    try:
        stage()
    finally:
        save(out/"outcomes.json",row)
        if bundle(pcb)!=before:
            raise ValueError("source modified")
    return row


if __name__=="__main__":
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="action",required=True)
    parents=sub.add_parser("select")
    for name in ("gates","sources","out"):
        parents.add_argument(name,type=Path)
    run=sub.add_parser("run")
    for name in ("parent","data","out","wheel","cad","sources"):
        run.add_argument(name,type=Path)
    run.add_argument("method",choices=["r13","r14","model-origin","model-plain"])
    run.add_argument("--edit",type=Path)
    a=p.parse_args()
    if a.action=="select":
        with a.gates.open(newline="") as f:
            save(a.out,choose(csv.DictReader(f),read(a.sources)))
    else:
        parent=read(a.parent)
        proposal=dict(parent=parent["file"],edit=a.edit) if a.edit else None
        result=experiment(parent,a.data,a.out.resolve(),a.wheel.resolve(),a.cad.resolve(),
                          read(a.sources)[parent["board"]],a.method,proposal)
        print(a.method,result["board"],len(result["submitted"]),result["held"],result["repeated"])
