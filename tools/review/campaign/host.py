# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind R7 editor. Separate process from the reference grader. Run in campaign directory."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor

from haslam.board.kicad_file import load
from haslam.stage import mechanics
from haslam_review.review.archive import Archive
from haslam_review.review.dc import Snapshot
from haslam_review.review.__main__ import inspect
from haslam_review.review.loops import analyze
from haslam_review.review.edits import propose
from haslam_review.review.summary import digest
from haslam_review.review.portfolio import replay
from floorplans import read, short

ROOT = Path.cwd()
QUEUE = Path(os.environ["T"]) / "queue"
CAD = Path(__file__).with_name("cad.py")
NAMES = ["A", "B"]


def write(p, data):
    tmp = p.with_suffix(".partial")
    tmp.write_text(data)
    tmp.replace(p)


def run(cmd, timeout=90):
    proc = subprocess.run(list(map(str, cmd)), text=True, capture_output=True, timeout=timeout)
    if proc.returncode:
        raise ValueError(f"editor exited {proc.returncode}: "+(proc.stdout+proc.stderr)[-400:])
    return proc.stdout


def parse(job, step):
    record = read(QUEUE / f"{job}.{step}.json")
    if record.get("error") or "text" not in record:
        raise RuntimeError("missing model response")
    text = record["text"]
    obj = json.loads(text[text.index("{"):text.rindex("}")+1])
    if not isinstance(obj, dict):
        raise ValueError("expected object")
    return obj


def measure(board, loads, checks, pitch):
    report = inspect(board, loads, pitch=pitch, refine=True)
    report["checks"] = {"loops": analyze(board, checks["loops"], pitch=pitch, refine=True)}
    report["checks_sha256"] = digest(checks)
    return report


def command(data, seed, jobdir, step, arm, decision):
    poses = decision.get("place", {})
    if "option" in decision:
        if arm not in ("suggest","combined") or step != 1 or poses:
            raise ValueError("placement option unavailable")
        poses = read(data/seed/"options.json")["alternatives"][decision["option"]]["place"]
    if set(poses) & set(read(data/seed/"place.json")["fixed"]["refs"]):
        raise ValueError("fixed component")
    edits = {k:decision[k] for k in ("width","tracks","geometry") if k in decision}
    if "addition" in decision:
        if arm not in ("suggest","combined") or step != 2:
            raise ValueError("copper option unavailable")
        edits["geometry"] = read(jobdir/"additions.json")[decision["addition"]]["geometry"]
    return poses, edits


def summary(path, fixed, loads):
    b = load(path)
    dr = path.with_suffix(".drc.json")
    run([os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--format","json","-o",dr,path])
    native = read(dr)
    issues = [r for r in native["violations"] if r["severity"]=="error"]
    opens = native["unconnected_items"]
    mech = mechanics.inspect(b, fixed)
    tracks = {}
    for t in b.tracks:
        if t.net in loads:
            tracks.setdefault(t.net, []).append([t.uuid[:8], round(t.width,3), list(t.start), list(t.end)])
    import math
    return dict(errors=len(issues), opens=len(opens), mechanical=mech["clear"],
                problems=[(i.get("description"),[item.get("description") for item in i["items"]]) for i in (issues+opens)[:3]],
                obstacles=(mech["overlap"]+mech["outside"])[:3], vias=len(b.vias),
                length_mm=round(sum(math.dist(t.start,t.end) for t in b.tracks),2),
                strokes={n:sorted(ts,key=lambda t:-math.dist(t[2],t[3]))[:6] for n,ts in tracks.items()}), issues+opens,mech


def stage(job,step):
    begin=time.monotonic()
    name,seed,arm=job.split("-")
    data=ROOT/"data"/name
    jobdir=ROOT/"runs"/job
    jobdir.mkdir(parents=True,exist_ok=True)
    loads,checks,fixed=[read(data/(k+".json")) for k in ("loads","checks","fixed")]
    archive=Archive(jobdir/"archive.db",dict(job=job,loads=loads,checks=checks))
    if step==3:
        decision=parse(job,step)
        label=decision.get("select")
        if label not in NAMES:
            raise ValueError("expected A or B")
        write(jobdir/"selected.json",short(decision))
        archive.close()
        return
    label=NAMES[step-1]
    folder=jobdir/label
    folder.mkdir(exist_ok=True)
    boardpath=folder/"board.kicad_pcb"
    parent="start"
    msg={}
    try:
        try:
            archive.get("start")
        except ValueError:
            base = jobdir/"base"/"board.kicad_pcb"
            base.parent.mkdir(exist_ok=True)
            run([os.environ["HASLAM_KICAD_PYTHON"],CAD,data/seed/"placed.kicad_pcb",base,"{}"])
            archive.save("start",base)
        decision=parse(job,step)
        poses,edits=command(data,seed,jobdir,step,arm,decision)
        if step==2 and not decision.get("reset"):
            parent="A"
        src=folder/"input.kicad_pcb"
        if not src.exists():
            archive.checkout(parent,src)
        elif not archive.matches(parent, src):
            raise ValueError("existing input differs from selected checkpoint")
        # All fixtures use the same default project. Loading under another
        # basename makes KiCad synthesize a different top-level sheet. Keep
        # the original sidecars in the journal and confirm identical output.
        if archive.get(parent)["files"].get(".kicad_pro") != archive.get("start")["files"].get(".kicad_pro"):
            raise ValueError("fixture project rules changed")
        working=folder/"working.kicad_pcb"
        raw=src.read_text(encoding="utf-8")
        if poses:
            from haslam.route.critical_write import _blocks
            # Remove top-level tracks only. KiCad's SWIG collection can
            # invalidate sibling objects when deleting from a loaded board.
            blocks=list(_blocks(raw,("segment","via","arc")))
            for _,a,z in reversed(blocks):
                raw=raw[:a]+raw[z:]
        working.write_text(raw,encoding="utf-8")
        src=working
        if set(edits.get("width",{})) - loads.keys():
            raise ValueError("width request outside tested nets")
        if edits.get("tracks"):
            ids={t.uuid[:8] for t in load(src).tracks if t.net in loads}
            if set(edits["tracks"]) - ids:
                raise ValueError("unknown or protected track")
        for kind in ("tracks","vias","pours"):
            if any(t["net"] not in loads for t in edits.get("geometry",{}).get(kind,[])):
                raise ValueError("geometry outside tested nets")
        if parent=="start" or poses:
            placed=folder/"placed.kicad_pcb"
            run([os.environ["HASLAM_KICAD_PYTHON"],CAD,src,placed,short(dict(place=poses))])
            route=folder/"routed.kicad_pcb"
            try:
                run([sys.executable,"-m","haslam.route.cli","route",placed,route,"--seed",seed,"--time","95",
                     "--rounds","2","--no-finish","--recheck","off","--report",folder/"route.json"],timeout=170)
            except ValueError:
                if not route.exists():
                    raise
            src=route
        if edits:
            edits.update(editable_nets=sorted(loads), preserve_nets=checks.get("preserve_nets", []))
        run([os.environ["HASLAM_KICAD_PYTHON"],CAD,src,boardpath,short(edits)])
        anchors=mechanics.anchor_parts(load(data/"start.kicad_pcb"),fixed)
        msg,errors,mech=summary(boardpath,anchors,loads)
        record=dict(board_sha256=hashlib.sha256(boardpath.read_bytes()).hexdigest(),
                    violations=[dict(kind=i.get("type"),items=i["items"]) for i in errors]+mech["overlap"]+mech["outside"])
        archive.save(label,boardpath,parent=parent,request=decision,evidence=record)
        if arm!="ordinary":
            try:
                board=Snapshot(boardpath)
                if arm in ("measure","combined"):
                    r=measure(board,loads,checks,.5)
                    (folder/"report.json").write_text(short(r))
                    msg["probes_uW_mV"]={k:[round(v["loss_W"]*1e6,4), round(v["drop_V"]*1e3,4)]
                                         if "loss_W" in v else v.get("error") for k,v in r["results"].items()}
                    loop=r["checks"]["loops"]["bypass"]
                    msg["loop_mm2"]=loop.get("drive_area_mm2",loop.get("error"))
                    msg["repeated_mesh"]=[k for k,v in r["results"].items() if v.get("nodes")==v.get("refinement",{}).get("nodes")]
                if step==1 and arm in ("suggest","combined"):
                    trials=propose(board, loads, pitch=.5, limit=6, fixed=checks.get("preserve_nets", ()))
                    (folder/"proposals.json").write_text(short(trials))
                    options=[t for t in trials["trials"] if t.get("geometry") and not t.get("error")]
                    (jobdir/"additions.json").write_text(short(options))
                    msg["additions"]=[[i,t["request"]["kind"],t["request"]["net"],
                                       round(t["delta_W"]*1e6,4) if arm=="combined" and "delta_W" in t else None]
                                      for i,t in enumerate(options)]
                if step==2 and (folder/"report.json").exists() and (jobdir/"A/report.json").exists():
                    axes=[["results",n,"loss_W"] for n in loads]+[["loops","bypass","drive_area_mm2"]]
                    def evaluate(key,h):
                        if h==.5:
                            return read(jobdir/key/"report.json")
                        return measure(Snapshot(jobdir/key/"board.kicad_pcb"),loads,checks,h)
                    ranks=replay(NAMES,evaluate,axes,pitch=.5,attempts=3)
                    (jobdir/"rank.json").write_text(short(ranks))
                    msg["tradeoffs"]=list(ranks["choices"].values())
                    msg["unresolved"]=ranks["ranking"]["unresolved"]
            except Exception as exc:
                (folder/"screen-error.txt").write_text(traceback.format_exc())
                msg["screen_unavailable"]=str(exc)[:120]
    except Exception as exc:
        (folder/"error.txt").write_text(traceback.format_exc())
        msg={"editor_failure":str(exc)[-230:]}
        try:
            archive.failed(parent,{"step":step},repr(exc))
        except ValueError:
            archive.failed(None,{"step":step},repr(exc))
    archive.close()
    msg["editor_s"]=round(time.monotonic()-begin,3)
    write(folder/"result.json",short(msg))
    if step==1:
        prompt="""A results. Strokes keyed by net are [ID,width,start,end], up to six per net. Choose a competing B. Use {"reset":true} to restart from automatic poses, especially on failure. Or change poses from A using place and reroute. Or edit A via {"width":{"net":mm}} or {"tracks":{"ID":mm}}. If additions offered [index,kind,net,estimated delta uW or null], choose {"addition":index}. You can author geometry via {"geometry":{"tracks":[{"net":"..","layer":"F.Cu","start":[x,y],"end":[x,y],"width":mm}],"pours":[{"net":"..","layer":"F.Cu","ring":[[x,y],...]}]}}. Only edit tested nets. Width/track edits require existing IDs. Try to improve, preserve feasibility. Give JSON only with short why. No tools.\n"""
    else:
        msg.pop("strokes",None)
        prompt='B results. Choose the better saved board. Prioritize clean and connected. Return just {"select":"A" or "B","why":"one short tradeoff"}. No tools.\n'
    write(QUEUE/f"{job}.{step+1}.prompt",prompt+short(msg))


def main():
    jobs=read(ROOT/"manifest.json")
    active={}
    seen=set()
    with ProcessPoolExecutor(4) as pool:
        while len(seen)<len(jobs)*3 or active:
            for key,f in list(active.items()):
                if f.done():
                    try:
                        f.result()
                    except Exception:
                        print(key,traceback.format_exc(),flush=True)
                    del active[key]
            for step in (3,2,1):
                for job in jobs:
                    if len(active)>=4:
                        break
                    key=(job,step)
                    if key in seen:
                        continue
                    dst=ROOT/"runs"/job/"selected.json" if step==3 else QUEUE/f"{job}.{step+1}.in"
                    if dst.exists() or (step<3 and dst.with_suffix(".prompt").exists()):
                        seen.add(key)
                    elif (QUEUE/f"{job}.{step}.json").exists():
                        active[key]=pool.submit(stage,job,step)
                        seen.add(key)
                        print(len(seen),job,step,flush=True)
            time.sleep(.8)


if __name__=="__main__":
    main()
