# SPDX-License-Identifier: GPL-3.0-or-later
"""Reusable native and measured branches on a common routed parent."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import re

from advice8 import END, emit, safe, short
from apply8 import parse, request
from experiment9 import (CASE, FIRST, PCB, checked, execute, files, native, read, restore,
                         save, sha, translate)
from handoff9 import public
from retry9 import AGAIN, evidence
from fidelity import admission9

CAD = Path(__file__).resolve().parents[1]/"cad.py"

NOTES = """
Local measurements on the unchanged parent's filled copper follow. All values are estimates.
The largest isolated track loss excludes overlapping copper. Low isolated loss can coexist with
a bad pad or plane transition. Losses on the mean net and on its pulse leg are distinct.
Proposed widths, contact gains and clearances are hypotheses. Check simultaneous edits and returns.
"""
STRATEGY = """
Use the physical diagnosis to try a different topology where useful. Trace the current through
both contacts and back. A large zone on the wrong face can do almost nothing. If a hot pad is
isolated from parallel copper, think about access on both ends, drills and return displacement.
Keep high-slew metal local. Test another face, asymmetric widening or a simpler shape only when
it serves a real path. Preserve intentionally shaped copper and sensitive paths.
"""


def original(root, key):
    base, meta = checked(root,key)
    _, previous, _ = evidence(root,key,1,meta)
    return base,meta,previous


def measurements(report, card, meta):
    from haslam.review.assist import brief
    rev = {k:v for v,k in meta["trackids"].items()}
    guide = brief(report["guide"],detail="traces",limit=5)
    traces = [{k:v for k,v in t.items() if k in (
        "net","uuid","layer","width_mm","length_mm","exclusive_uW","signed_A","section_status")}
              for t in guide["traces"]]
    switching = {}
    for k,r in card.get("switching",{}).items():
        switching[k] = {n:r[n] for n in ("pulse_uW","charge_uW","node_pF","rms_ac_A",
                        "costliest_pulse_leg","sensitivity_uW","clamped_uA") if n in r}
    data = dict(mean=guide["rails"],isolated=traces,switching=switching,
                cautions=card.get("blocked_measurements",{}))
    pre = report.get("assist",{}).get("preflight",{})
    if pre:
        data["rough_conflicts"] = pre.get("conflicts",[])[:5]
    return public(data,rev)


def message(root, key, folder, treatment):
    base,meta,previous = original(root,key)
    body = (FIRST+CASE+AGAIN+"\n"+short(read(base/"geometry.json"))+"\n"
            +short(dict(candidate=previous)))
    if treatment!="native":
        report,card = read(folder/"review.out"),read(folder/"next.out")
        if report["board_sha256"] != meta["files"][".kicad_pcb"] or card["board_sha256"]!=report["board_sha256"]:
            raise ValueError("stale evidence")
        info = measurements(report,card,meta)
        if treatment=="strategy":
            body += STRATEGY
        elif treatment!="measured":
            raise ValueError("unknown intervention")
        body += NOTES + short(info)
    text = safe(body+END)
    if re.search(r"https?://|haslam[.]|kicad_pcb|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",text,re.I):
        raise ValueError("provenance leaked")
    return text


def project(root, key, out, python, pitch, *, source=None, count=0, driver=None):
    base,meta,prev = original(root,key)
    folder = out/key
    folder.mkdir(parents=True)
    raw = (source or root/"ordinary")/key/"request.json"
    edit = read(raw) if raw.exists() else {}
    part = {k:edit[k] for k in ("width","tracks","geometry") if k in edit}
    if part:
        save(folder/"idea.json",part)
    def call(name, *args):
        v = execute(folder,name,[python,"-I",*args])
        if v["exit"] not in (0,1) or not (folder/(name+".out")).stat().st_size:
            raise ValueError(f"{key} {name} failed")
        return read(folder/(name+".out"))
    args = [base/PCB,"--loads",base/"loads.json","--checks",base/"r9.json"]
    code = ["-m","haslam_review.review"]
    argv = ["--edit","idea.json"] if part else []
    report = call("review",*code,*args,"--refine","--assist","--pitch",pitch,*argv)
    card = call("next",*code,"--report","review.out","--next")
    if report["board_sha256"] != meta["files"][".kicad_pcb"] or card["board_sha256"]!=report["board_sha256"]:
        raise ValueError("proposal applied to wrong board")
    before = files(base/PCB)
    info = dict(board=meta["board"],seed=meta["seed"],parent=before,pitch=pitch,count=count,
                version=report["solver_version"], request=sha(raw) if raw.exists() else None)
    if count and "trial" in card:
        if not driver:
            raise ValueError("supply the packaged host driver")
        host = call("host",driver,*args,"--report","review.out","--out","trials","--count",count,
                    "--kicad-cli",os.environ["HASLAM_KICAD_CLI"],"--next")
        table = read(folder/"trials"/"result.json")
        if before != files(base/PCB) or table["selected"] != host["selected"]:
            raise ValueError("stale evaluation")
        info["choices"] = {n:dict(kind=x["kind"],native=x["status"])
                           for n,x in table["rows"].items()}
        info["selected"] = host["selected"]
    info.update(timings=[read(p) for p in sorted(folder.glob("*-timing.json"))],
                checksums={p.name:sha(p) for p in folder.glob("*.out")})
    save(folder/"receipt.json",info)
    print(key,info.get("selected"),[x["kind"] for x in report.get("assist",{}).get("variants",[])[:4]],
          round(sum(r["wall_s"] for r in info["timings"]),2),flush=True)


def dispatch(root, cases, scenarios, spool, out):
    prompt, jobs = {}, {}
    for key in cases:
        for method in scenarios:
            content = message(root,key,out/key,method)
            job = "edit-"+sha256((key+"/"+method).encode()).hexdigest()[:16]
            if job in jobs:
                raise ValueError("duplicate request")
            prompt[job] = content
            jobs[job] = dict(key=key,method=method,sha=sha256(content.encode()).hexdigest())
    emit(spool,prompt)
    save(spool/"private.json",jobs)


def apply(root, job, spool, out):
    row = read(spool/"private.json")[job]
    key, method = row["key"],row["method"]
    base,meta,_ = original(root,key)
    folder = out/method/key
    folder.mkdir(parents=True)
    queue = spool/"queue"
    path = queue/(job+".1.in")
    if sha(path)!=row["sha"] or path.read_bytes()!=message(root,key,out/key,method).encode():
        raise ValueError("selection context changed")
    response = read(queue/(job+".1.json"))
    result = dict(usage=response.get("usage"),wall_s=response.get("duration"),selected="input")
    try:
        value = parse(response)
        shown = request(value,read(base/"loads.json"),read(Path(meta["data"])/"roles.json"))
        edit = translate(shown,meta["trackids"])
        save(folder/"request.json",edit)
        save(folder/"shown.json",shown)
        result["status"] = "retained"
        if edit:
            src,dst = base/PCB,folder/PCB
            restore(src,dst)
            if execute(folder,"apply",[os.environ["HASLAM_KICAD_PYTHON"],CAD,src,dst,short(edit)])["exit"]:
                raise ValueError("invalid edit")
            checks = native(folder,src)
            result.update(status="failed",files=files(dst),native=checks)
            if admission9.check(base,meta,folder,result,edit,record=True) and checks["clear"]:
                result.update(selected="candidate",status="checked")
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        result.update(status="invalid",error=str(exc)[:160])
    save(folder/"outcome.json",result)
    print(key,method,result["status"],result.get("native",{}).get("errors",[])[:4],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("step",choices=("project","dispatch","apply"))
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--cases",nargs="+")
    p.add_argument("--scenarios",nargs="+",default=["measured","strategy"])
    p.add_argument("--python",type=Path)
    p.add_argument("--driver",type=Path)
    p.add_argument("--source",type=Path)
    p.add_argument("--spool",type=Path)
    p.add_argument("--count",type=int,default=0)
    p.add_argument("--pitch",type=float,default=.5)
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args()
    root, out = a.root.resolve(), a.out.resolve()
    cases = a.cases or sorted(read(root/"inputs.json"))
    if a.step=="dispatch":
        dispatch(root,cases,a.scenarios,a.spool,out)
    else:
        def go(k):
            if a.step=="apply":
                return apply(root,k,a.spool,out)
            project(root,k,out,a.python.absolute(),a.pitch,source=a.source,count=a.count,driver=a.driver)
        with ThreadPoolExecutor(a.workers) as pool:
            list(pool.map(go,read(a.spool/"manifest.json") if a.step=="apply" else cases))
