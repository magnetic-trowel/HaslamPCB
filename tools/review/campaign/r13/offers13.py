# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage proposed copper on fresh copies. Never use the external referee to choose."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
from time import monotonic


def select(menu):
    options = menu["trials"]
    if not options:
        return {}
    result = {"first":options[0]}
    predicted = [r for r in options if r.get("estimated_total_uW") is not None]
    if predicted:
        result["forecast"] = min(predicted,key=lambda r:r["estimated_total_uW"])
    quiet = next((r for r in options if r["kind"]=="switch-held"), None)
    if quiet:
        result["compact"] = quiet
    if len({r["id"] for r in result.values()})<2:
        other = next((r for r in options if r.get("kind")!=options[0]["kind"]), None)
        if other:
            result["contrast"] = other
    return result


def stamp(path):
    return sha256(path.read_bytes()).hexdigest()


def under_original_rules(pcb, dest):
    """Save a second copy for native recheck. Preserve the editor output too."""
    folder = dest.parent.parent/"same-rules"/dest.parent.name
    folder.mkdir(parents=True)
    copyfile(dest,folder/dest.name)
    for suffix in (".kicad_pro",".kicad_dru"):
        sidecar = pcb.with_suffix(suffix)
        if sidecar.is_file():
            copyfile(sidecar,folder/dest.with_suffix(suffix).name)
    # No native eligibility inferred here. Refill, inspect and run DRC again.
    return folder/dest.name


def experiment(pcb,data,out,review,cad,proposal=None):
    out.mkdir(parents=True,exist_ok=False)
    original = stamp(pcb)
    times = {}
    def run(label,cmd):
        before = monotonic()
        path = out/(label+".json")
        with path.open("xb") as log, (out/(label+".log")).open("xb") as err:
            p = subprocess.run(cmd,stdout=log,stderr=err,check=False)
        times[label] = dict(seconds=monotonic()-before,code=p.returncode)
        (out/"costs.json").write_text(json.dumps(times))
        return path
    flags = []
    if proposal:
        if stamp(pcb)!=stamp(proposal.parent.parent.parent.parent/"starts"/proposal.parent.parent.name/"board.kicad_pcb"):
            raise ValueError("wrong parent for the authored proposal")
        request = json.loads(proposal.read_bytes())
        edit = {k:v for k,v in request.items() if k in ("geometry","width","tracks")}
        if not edit:
            print("No copper changes requested")
            return
        idea = out/"idea.json"
        idea.write_text(json.dumps(edit))
        flags = ["--edit",idea]
    report = run("screen",[review,pcb,"--loads",data/"loads.json","--checks",data/"checks.json",
                           "--pitch","0.5","--assist",*flags])
    menu = run("menu",[review,"--report",report,"--variant","all"])
    info = json.loads(menu.read_bytes())
    if proposal:
        choices = {}
        for row in info["trials"]:
            if row["kind"]=="projected":
                choices.setdefault("projected",row)
            elif row.get("relation")=="preserves_projection":
                choices.setdefault("extended",row)
        if not choices:
            print("no supported projection")
    else:
        choices = select(info)
    seen = {}
    for name,r in choices.items():
        key = r["id"]
        if key in seen:
            print(name,"same as",seen[key])
            continue
        seen[key] = name
        work = out/(name+"-staged")
        receipt = run(name,[review,pcb,"--report",report,"--variant",key,"--stage",work])
        if not (work/"board.kicad_pcb").is_file() or times[name]["code"]!=0:
            print(name,"stage held")
            continue
        row = json.loads(receipt.read_bytes())
        if row["parent_sha256"]!=original or row["board_sha256"]!=stamp(work/"board.kicad_pcb"):
            raise ValueError("different staged input")
        save = out/name
        save.mkdir()
        for f in work.glob("board.*"):
            if f.suffix in (".kicad_pro",".kicad_dru"):
                copyfile(f,save/f.name)
        dest = save/"board.kicad_pcb"
        run(name+"-refill",[os.environ["HASLAM_KICAD_PYTHON"],cad,work/dest.name,dest,"{}"])
        if times[name+"-refill"]["code"] or not dest.exists():
            print(name,"refill held")
            continue
        under_original_rules(pcb,dest)
        print(name,r["kind"],stamp(dest),flush=True)
    if stamp(pcb)!=original:
        raise ValueError("original was altered")


if __name__=="__main__":
    ap = ArgumentParser()
    ap.add_argument("--proposal",type=Path)
    for item in ("pcb","data","out","review","cad"):
        ap.add_argument(item,type=Path)
    experiment(**vars(ap.parse_args()))
