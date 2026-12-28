# SPDX-License-Identifier: GPL-3.0-or-later
"""Local export of verified layouts and evidence, excluding service logs and IDs."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED
from results import read


PRIVATE = re.compile(rb"(?:[\\/]+(?:home|users)[\\/]+|thread_id|[\w.+-]+@[\w.-]+\.[a-z]{2,}\b)",re.I)


def portable(content):
    """Replace legacy workstation paths in model links and plotting settings only."""
    def scrub(match):
        if not PRIVATE.search(match[3]):
            return match[0]
        relative = b"./" if match[2]==b"outputdirectory" else b"unavailable.step"
        return match[1]+relative+b'"'
    return re.sub(rb'(?m)^([ \t]*\((model|outputdirectory)[ \t]+")([^"\r\n]*)"',scrub,content)


def export(out):
    sessions=list(csv.DictReader((out/"sessions.csv").open(newline="")))
    if len(sessions)!=144 or not all(s["choice"] in ("A","B") for s in sessions):
        raise ValueError("incomplete campaign")
    dst=out/"R7-boards.zip"
    with ZipFile(dst.with_suffix(".tmp"),"w",compression=ZIP_DEFLATED) as z:
        stored=set()
        changes={}

        def add(p,key=None):
            key=key or p.as_posix()
            if key in stored:
                return
            if Path(key).is_absolute() or ".." in Path(key).parts:
                raise ValueError("unsafe export path")
            content=p.read_bytes()
            if p.suffix==".kicad_pcb":
                safe=portable(content)
                if safe!=content:
                    changes[key]=dict(verified=hashlib.sha256(content).hexdigest(),
                                      portable=hashlib.sha256(safe).hexdigest())
                    content=safe
            if p.suffix!=".png" and PRIVATE.search(content):
                raise ValueError("check private metadata in "+key)
            stored.add(key)
            z.writestr(key,content)

        def layout(folder):
            s=read(folder/"stats.json")
            if s.get("status")!="done":
                raise ValueError("unfinished verification")
            for name,hash_key in (("board.kicad_pcb","refilled_sha256"),("drc.json","drc_sha256")):
                p=folder/name
                if hashlib.sha256(p.read_bytes()).hexdigest()!=s[hash_key]:
                    raise ValueError("changed evidence")
                add(p)
            add(folder/"stats.json")
            for p in folder.glob("board.kicad_*"):
                if p.suffix in (".kicad_pro",".kicad_dru"):
                    add(p)

        add(Path("manifest.json"))
        for item in read(out/"index.json"):
            b=item["board"]
            layout(Path("reference")/b)
            for key in ("loads","checks","brief","plan","fixed"):
                add(Path("data")/b/(key+".json"))
            add(out/(b+".png"),"images/"+b+".png")
        for s in sessions:
            for revision in ("A","B"):
                p=Path("checks")/s["job"]/revision
                if (p/"failed.json").exists():
                    add(p/"failed.json")
                else:
                    layout(p)
        for key in ("index.json","candidates.csv","sessions.csv","frontiers.csv"):
            add(out/key,key)
        for run in ("tangent","holdout"):
            p=Path("projection")/run/"pairs.json"
            if p.exists():
                add(p)
                for row in read(p).values():
                    if "projected" in row and not row["path"].startswith("runs/"):
                        layout(Path(row["path"]).parent/"checked")
        for file in [Path(__file__).with_name("README.md"), Path(__file__).resolve().parents[3]/"docs/research/physics/review-r7.md"]:
            add(file,file.name)
        z.writestr("portable-paths.json",json.dumps(changes,indent=1))
    with ZipFile(dst.with_suffix(".tmp")) as z:
        assert z.testzip() is None
        print(len(z.namelist()),"files",sum(n.endswith(".kicad_pcb") for n in z.namelist()),"layouts")
    dst.with_suffix(".tmp").replace(dst)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("output",type=Path)
    export(ap.parse_args().output)
