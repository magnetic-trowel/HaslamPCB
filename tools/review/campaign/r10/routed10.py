# SPDX-License-Identifier: GPL-3.0-or-later
"""Four opportunities to revise the *same* routed draft, with all failures charged.

Use the earliest clean native-authored placement, then its retry. If neither
routed, record the failure and allow the fitted layout as a shared draft only.
No incumbent is selected for its performance. Model tools have no judge data.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import re
from shutil import copyfile

from advice8 import BRIEF, END, msg_geometry, emit, safe, short
from experiment9 import CASE, FIRST, PCB, checked, files, native, ordinary, save, sha, read
from haslam.review.dc import Snapshot
from retry9 import AGAIN, evidence
from seed10 import material


EXTRA = """
Reduce loss without sacrificing thermal behavior, signal integrity or assembly.
Trace current all the way back. Consider via heat, narrow cross sections, EMI,
exposed fields and sensitivity to the stated transient and sense tests if supplied.
Show trade-offs. Preserve every intentional width or shape constraint.
"""


def choose(a, b, key, job):
    notes = {}
    for name, sub, root in (("raw","raw",a),("retry","raw",b),("fit","fit",a),("refit","fit",b)):
        folder = root/key/sub
        r = read(folder/"result.json")
        if r["seed"] != job["seed"] or r["start_sha256"] != job["pcb"]:
            raise ValueError("draft identity changed")
        notes[name] = r["status"]
        if r.get("errors") == {} and r.get("opens") == 0 and r.get("sha256"):
            if sha(folder/PCB) != r["sha256"]:
                raise ValueError("changed routing")
            return folder/PCB, name, notes
    return None, None, notes


def prepare(work, name, job, source):
    data, target = Path(job["data"]), work/"starts"/name
    target.mkdir(parents=True)
    p = target/PCB
    start = files(source)
    ref = data/"reference.kicad_pcb"
    if any(start.get(k) != files(ref).get(k) for k in (".kicad_pro", ".kicad_dru")):
        raise ValueError("project or rules changed")
    copyfile(source, p)
    run = native(target, ref)
    if files(source) != start:
        raise ValueError("changed original")
    info = dict(board=job["board"], seed=job["seed"], data=str(data), start=start,
                native=run, files=files(p), inputs={})
    if not run["clear"]:
        return info
    geometry, checks, loads = common(data, p)
    mapping = {}
    for i,track in enumerate(geometry["tracks"],1):
        code = f"T{i}"
        mapping[code], track[0] = track[0], code
    for k in ("checks","roles","loads","fixed","plan","brief","thermal","switching","observations"):
        item = data/(k+".json")
        if item.exists():
            info["inputs"][k] = sha(item)
    info["trackids"] = mapping
    for k,v in (("loads",loads),("geometry",geometry),("r9",checks)):
        save(target/(k+".json"), v)
    info["geometry_sha256"] = sha(target/"geometry.json")
    info["prompt_sha256"] = sha256(prompt(read(target/"geometry.json")).encode()).hexdigest()
    info["settings"] = {k:sha(target/(k+".json")) for k in ("r9","loads","drc")}
    return info


def common(data, path):
    roles, loads, checks = (read(data/(n+".json")) for n in ("roles","loads","checks"))
    g = msg_geometry(Snapshot(path),data,loads,roles)
    g.pop("title")
    # Give the model the same signed tests and known part heat as at placement.
    brief = material(data)
    extra = ("observe_voltage_difference","separate_transient_tests","thermal_scenario")
    g.update({k:brief[k] for k in extra if k in brief})
    if set(checks) & {"compact_nets","preserve_nets","switching"}:
        raise ValueError("duplicate definitions")
    checks.update(compact_nets=roles["compact"], preserve_nets=roles["preserve_nets"])
    if (data/"thermal.json").exists():
        checks["heat"] = read(data/"thermal.json")
    if (data/"switching.json").exists():
        spec = read(data/"switching.json")
        if set(spec["nodes"]) != set(roles["compact"]):
            raise ValueError("inconsistent switched nodes")
        for name,node in spec["nodes"].items():
            node.update(explore_width=True, explore_vias=True, explore_path=True)
            if not any(r["name"]=="nominal" for r in node["corners"]):
                raise ValueError("missing nominal scenario")
            if checks["loops"][node["drive"]]["drive"] != g["critical_loop"]:
                raise ValueError("mismatched drive")
        if (data/"observations.json").exists():
            node, = spec["nodes"].values()
            obs = node["observations"] = read(data/"observations.json")
            g.update(sensitive_inputs=obs["victims"],possible_slew_followers=obs["followers"])
        g["switching"] = brief["switching"]
        checks["switching"] = dict(spec, loads="mean", operating="nominal", hard_edges=2)
    return g, checks, loads


def prompt(geometry, suffix="", text=END):
    content = FIRST+CASE if geometry.get("switching") else BRIEF
    message = safe(content+EXTRA+suffix+"\n"+short(geometry)+text)
    if re.search(r"https?://|haslam[.]|kicad_pcb|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",message,re.I):
        raise ValueError("non-public metadata")
    return message


def draft(origin, work, a, b, *, workers):
    jobs = read(origin/"inputs.json")
    def trial(key):
        job = jobs[key]
        path, kind, attempts = choose(a, b, key, job)
        outcome = dict(parent=kind, statuses=attempts, board=job["board"], seed=job["seed"])
        if path is not None:
            outcome.update(prepare(work, key, job, path))
        return key, outcome
    work.mkdir(parents=True)
    with ThreadPoolExecutor(workers) as pool:
        built = dict(pool.map(trial,jobs))
    save(work/"all.json",built)
    manifest = {key:r for key,r in built.items() if r.get("native",{}).get("clear")}
    save(work/"inputs.json",manifest)
    print(len(manifest),"common native drafts out of",len(built),flush=True)


def message(work,key,attempt):
    folder,record = checked(work,key)
    g = read(folder/"geometry.json")
    if attempt == 1:
        return prompt(g)
    rows = {}
    for i in range(1,attempt):
        label,detail,_ = evidence(work,key,i,record)
        rows[label] = detail
    return prompt(g,AGAIN,"\n"+short(rows)+END)


def dispatch(work, out, attempt, *, apply, workers):
    batch = read(work/"inputs.json")
    queue = work/("first" if attempt==1 else "attempt-"+str(attempt))
    if not apply:
        prompts = {key:message(work,key,attempt) for key in batch}
        if attempt == 1 and any(batch[k]["prompt_sha256"]!=sha256(v.encode()).hexdigest()
                                for k,v in prompts.items()):
            raise ValueError("draft changed before dispatch")
        emit(out,prompts)
        return
    if sorted(read(out/"manifest.json"))!=sorted(batch):
        raise ValueError("missing sessions")
    (queue/"queue").mkdir(parents=True)
    for h in ("digests.json","manifest.json"):
        copyfile(out/h,queue/h)

    def act(key):
        src, dst = out/"queue", queue/"queue"
        name = key+".1"
        if (src/(name+".in")).read_bytes()!=message(work,key,attempt).encode():
            raise ValueError("model inputs have changed")
        for ext in (".in",".json"):
            copyfile(src/(name+ext),dst/(name+ext))
        ordinary(work,key,attempt)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(act,batch))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("--draft", nargs=3, type=Path, metavar=("ORIGIN","FIRST","SECOND"))
    p.add_argument("--attempt", type=int, choices=range(1,5))
    p.add_argument("--spool", type=Path)
    p.add_argument("--apply",action="store_true")
    p.add_argument("--workers",type=int,default=2)
    a = p.parse_args()
    if a.draft:
        origin,first,second = a.draft
        draft(origin,a.work,first,second,workers=a.workers)
    if a.attempt:
        if not a.spool:
            p.error("provide --spool")
        dispatch(a.work,a.spool,a.attempt,apply=a.apply,workers=a.workers)
