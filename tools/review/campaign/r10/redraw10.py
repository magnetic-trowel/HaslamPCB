# SPDX-License-Identifier: GPL-3.0-or-later
"""Charge one native check per literal or assisted drawing. Keep every attempt."""
from pathlib import Path
from argparse import ArgumentParser

from draw10 import read,save,emit,sha,prompt
from retry10 import diagnostics


def latest(parent,checked,key,job,assisted):
    root=parent/"jobs"/key
    d=checked/key
    trial=read(d/"result.json")
    if (trial["seed"]!=job["seed"] or trial["start_sha256"]!=job["pcb"]
            or not trial["source_intact"] or sha(root/"problem.json")!=job["identity"]):
        raise ValueError("problem or geometry changed")
    if "failed" in read(root/"session.json"):
        return dict(error="Invalid, absent or incomplete drawing")
    if sha(root/"drawing.json")!=read(root/"session.json")["drawing"]:
        raise ValueError("expired drawing")
    out=dict(drawing=read(root/"drawing.json"))
    if trial.get("error"):
        out["error"]=trial["error"]
    if (d/"drc.json").exists():
        if sha(d/"board.kicad_pcb")!=trial["sha256"]:
            raise ValueError("wrong coordinates in native feedback")
        out["native"]=diagnostics(d)
    if assisted:
        if trial.get("feedback"):
            if trial["feedback"]!=sha(d/"feedback.json"):
                raise ValueError("wrong guidance")
            out["review"]=read(d/"feedback.json")
    return out


def prepare(parent,checked,work,spool,*,assisted):
    jobs,prompts={},{}
    for key,job in read(parent/"inputs.json").items():
        r=work/"jobs"/key
        prev=latest(parent,checked,key,job,assisted)
        r.mkdir(parents=True)
        problem=read(parent/"jobs"/key/"problem.json")
        save(r/"problem.json",problem)
        save(r/"previous.json",prev)
        jobs[key]=dict(job,previous=sha(r/"previous.json"))
        prompts[key]=prompt(read(r/"problem.json"),read(r/"previous.json"))
    save(work/"inputs.json", jobs)
    emit(spool,prompts)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("parent","checked","work","spool"):
        p.add_argument(name,type=Path)
    p.add_argument("--assisted",action="store_true")
    a=p.parse_args()
    prepare(a.parent,a.checked,a.work,a.spool,assisted=a.assisted)
