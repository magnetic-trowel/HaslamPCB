# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck the delivered reader on unchanged author inputs with part heat available."""
from argparse import ArgumentParser
import csv
from pathlib import Path

from blank_review14 import pin
from compare14 import PRIMARY, SEEDS, SMALL, LARGE
from context14 import review
from options14 import bundle, read, stamp
from pick14 import PROGRAM
from saved_menus14 import digest, check_summary, handoff


CLIENTS={"0.12.7":PROGRAM,
         "0.12.8":"4ac0342eb6dc8e3fe949a9caf24d5df64c1c1bbca03a8b9208cf17e466beaea8"}


def cases(owner):
    with (owner/"final/starts.csv").open(newline="") as f:
        subjects = list(csv.DictReader(f))
    if (len(subjects) != 72 or {(r["board"], int(r["seed"]), r["method"]) for r in subjects}
            != {(b,s,m) for b in SMALL|LARGE for s in SEEDS for m in PRIMARY}):
        raise ValueError("incomplete author enrollment")
    return [r for r in subjects if r["state"] in {"held","screen_only","context hold"}]


def identity(doc, case, files, version="0.12.7"):
    if (version not in CLIENTS or doc["solver_version"] != version or doc["board_sha256"] != files
            or doc["native"] != "unchecked" or doc["case_sha256"] != case):
        raise ValueError("changed client input")


def pair(work, path, grade, item, dest, python, tool, version="0.12.7"):
    menu, source = read(path/"own.json"), read(path/"charge.json")
    original = read(path/"preflight/screen.json")
    subject = item["board"]+"-"+item["seed"]
    proof = read(work/"blank-check124"/subject/"proof.json")
    hashes = {k: stamp(Path(p)) for k,p in menu["boards"].items()}
    if len(set(hashes.values())) != 2 or set(hashes) != set(PRIMARY[item["method"]]):
        raise ValueError("not a two-drawing author set")
    identity(original, digest(dict(portfolio=menu,sources=source)), hashes)
    if "heat" in menu["checks"]:
        raise ValueError("already supplied")
    base = Path(menu["blank"]).parent
    fixture = read(grade/("both-"+item["board"])/"manifest.json")["rows"]
    thermal, loads = base/"thermal.json", base/"loads.json"
    def verify():
        if (read(loads) != menu["loads"] or not fixture or
                any({p.name:stamp(p) for p in (thermal,loads)} !=
                    {p.name:r["lock"]["fixture"][p.name] for p in (thermal,loads)}
                    for r in fixture)):
            raise ValueError("changed inputs")
        for name,p in menu["boards"].items():
            candidates = [q["files"] for q in proof.values() if q["board_sha256"] == hashes[name]]
            if candidates != [bundle(Path(p))]:
                raise ValueError("changed project")
    verify()
    cooling = read(thermal)
    if set(cooling) & {"solver","pin_sharing"}:
        raise ValueError("unexpected heating protocol")
    spec = dict(cooling, solver="layered", pin_sharing="area_and_equal")
    new = dict(menu,checks=dict(menu["checks"],heat=spec))
    dest.mkdir(parents=True,exist_ok=True)
    file = dest/"heat.json"
    pin(file,new)
    token = dict(charge=str(path/"charge.json"),case=digest(dict(portfolio=new,sources=source)),
                 menu=stamp(file),sources=stamp(path/"charge.json"))
    pre, pt = review(python,tool,file,dest/"preflight","identity",token)
    identity(pre,token["case"],hashes,version)
    if pre["holds"] != original["holds"]:
        raise ValueError("context changed by supplying heat")
    out = dict(board=item["board"], seed=item["seed"], method=item["method"],
               inputs=stamp(thermal), case=token["case"], preflight_s=pt["elapsed_s"])
    if pre["holds"]:
        out.update(state="context hold")
    else:
        screen, tm = review(python,tool,file,dest/"run","field",token)
        identity(screen,token["case"],hashes,version)
        short, reader = handoff(python,tool,dest/"run/screen.json",dest)
        leaders = check_summary(screen,short)
        pick = leaders.get((None,"board_K"),("",))[0]
        out.update(state=screen["status"],solve_s=tm["elapsed_s"],cpu_s=tm["cpu_s"],
                   peak_KiB=tm["rss_KiB"],read_s=reader["seconds"],heat_pick=pick,
                   screen=stamp(dest/"run/screen.json"),view=stamp(dest/"handoff.json"))
    verify()
    pin(dest/"observation.json",out)
    return out


def run(work, grade, out, python, tool, boards, one, version="0.12.7"):
    owner=work/"author127"
    if stamp(tool)!=CLIENTS[version] or read(owner/"build.json")["program"]!=PROGRAM:
        raise ValueError("unexpected client")
    for item in cases(owner):
        key="-".join(item[k] for k in ("board","seed","method"))
        if item["board"] not in boards or one and one != key:
            continue
        result=pair(work,owner/key,grade,item,out/key,python,tool,version)
        print(key,result["state"],result.get("heat_pick"),result.get("solve_s"),flush=True)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    for name in ("work","grade","out","python","tool"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--boards",nargs="+",default=sorted(SMALL|LARGE),choices=sorted(SMALL|LARGE))
    parser.add_argument("--one")
    parser.add_argument("--version", choices=sorted(CLIENTS),default="0.12.7")
    run(**vars(parser.parse_args()))
