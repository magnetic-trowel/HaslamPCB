# SPDX-License-Identifier: GPL-3.0-or-later
"""Symmetric second turns. Only the treatment sees lightweight routed feedback."""
from pathlib import Path
from argparse import ArgumentParser

from experiment9 import files
from haslam.review.checks import protected
from haslam.review.layout_feedback import feedback
from retry10 import diagnostics, message
from seed10 import emit,read,save,sha


def opened(directory, problem):
    """Only an explicit native error identifying the same real net at each end."""
    known = {p[1] for r in problem["parts"].values() for p in r["pads"] if p[1]}
    selected = set()
    for row in read(directory/"drc.json")["unconnected_items"]:
        items = row.get("items",[])
        if row.get("severity","error")!="error" or len(items)<2:
            continue
        matching = {n for n in known if all("["+n+"]" in v["description"] for v in items)}
        if len(matching)==1:
            selected.update(matching)
    return sorted(selected)


def previous(directory, job, pose, problem, *, assisted):
    if pose is None:
        return {"error":"Missing, invalid or incomplete placement"},None
    d = read(directory/"result.json")
    if (d["seed"]!=job["seed"] or d["start_sha256"]!=job["pcb"] or not d["source_intact"]
            or files(directory/"start.kicad_pcb")!=files(Path(job["data"])/"start.kicad_pcb")):
        raise ValueError("changed board or seed")
    if not (directory/"decision.json").is_file():
        if not assisted or not (directory/"plan.json").is_file():
            return dict(pose,error="No placement result available"),None
        plan = read(directory/"plan.json")
        return dict(pose,blocked=plan.get("reason","No legal placement"),conflicts=plan.get("conflicts",[])[:4]),None
    decision = read(directory/"decision.json")
    if not assisted and pose["requested"]!=decision["place"]:
        raise ValueError("native proposal altered")
    prev = dict(requested=decision["place"])
    if not any((directory/k).is_file() for k in ("preflight.json","drc.json")):
        return dict(prev,error="No native diagnostic available"),None
    prev["native"] = diagnostics(directory)
    if not assisted:
        return prev,None
    prev["fitter"] = decision.get("correction",{})
    if d.get("opens"):
        opens = opened(directory,problem)
        if opens:
            eligible = sorted(set(opens)&protected(read(directory/"checks.json")))
            prev["try_escape"] = opens
            # Priority alone still allows an unrelated fallback escape.
            known = {p[1] for r in problem["parts"].values() for p in r["pads"] if p[1]}
            return prev,dict(opens=opens,route_sensitive=eligible,exclude_nets=sorted(known-set(opens)))
    if (directory/"measured.json").exists():
        analysis = read(directory/"measured.json")
        if (d.get("opens")!=0 or d.get("errors")!={} or
                analysis["board_sha256"]!=d["sha256"] or sha(directory/"board.kicad_pcb")!=d["sha256"]):
            raise ValueError("feedback not from a clean, saved route")
        prev["replan"] = feedback(analysis,limit=3)
    return prev,None


def prepare(origin, tested, work, spool, *, assisted):
    jobs, prompts = {},{}
    for key,job in read(origin/"inputs.json").items():
        folder=origin/"jobs"/key
        session=read(folder/"session.json")
        problem=read(folder/"problem.json")
        if job["identity"]!=sha(folder/"problem.json"):
            raise ValueError("stale problem")
        pose=None
        if "failed" not in session:
            if sha(folder/"pose.json")!=session["pose"]:
                raise ValueError("changed model response")
            pose=read(folder/"pose.json")
        prev,reserve=previous(tested/key/("fit" if assisted else "raw"),job,pose,problem,assisted=assisted)
        out=work/"jobs"/key
        out.mkdir(parents=True)
        save(out/"previous.json",prev)
        save(out/"problem.json",problem)
        jobs[key]=dict(job,previous=sha(out/"previous.json"))
        if reserve:
            save(out/"reserve.json",reserve)
            jobs[key]["reserve"]=sha(out/"reserve.json")
        prompts[key]=message(problem,read(out/"previous.json"))
    save(work/"inputs.json",jobs)
    emit(spool,prompts)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("origin","tested","work","spool"):
        p.add_argument(k,type=Path)
    p.add_argument("--assisted",action="store_true")
    a=p.parse_args()
    prepare(a.origin,a.tested,a.work,a.spool,assisted=a.assisted)
