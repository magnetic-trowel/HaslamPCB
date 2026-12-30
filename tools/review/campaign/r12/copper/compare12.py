# SPDX-License-Identifier: GPL-3.0-or-later
"""Local R12 replay. Every contender is separately staged from a common parent."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import time

from experiment9 import PCB, execute, files, native, read, restore, save, sha
from fidelity import gate9
from routed12 import answer, checked, prompt, schedule
from haslam.review.dc import Snapshot
from haslam.review import assist

CAD = Path(__file__).resolve().parents[2]/"cad.py"


def rights(base, row):
    roles = read(Path(row["data"])/"roles.json")
    return dict(editable=list(roles.get("editable_nets",read(base/"loads.json"))),
                preserve=roles["preserve_nets"])


def requested(edit, base, *, staged=False):
    geo = read(base/"geometry.json")
    idx = {t.uuid[:8]:t.net for t in Snapshot(base/PCB).board.tracks}
    nets = set(edit.get("width",{}))
    nets.update(idx[key[:8]] for key in edit.get("tracks",{}))
    nets.update(q["net"] for k in ("tracks","vias","pours") for q in edit.get("geometry",{}).get(k,()))
    if not staged and nets.intersection(read(base/"checks.json").get("compact_nets",[])):
        raise ValueError("compact path requires separate permission and staging")
    if nets-set(geo["editable_nets"]):
        raise ValueError("outside editable_nets")


def realize(base,row,d,edit,*,report=None,pick=None):
    pcb=d/PCB
    proposed=report is not None
    save(d/"request.json",edit)
    evidence=dict(status="invalid", assisted=proposed,edit_sha256=sha(d/"request.json"))
    if not edit:
        evidence["status"]="retained"
        return evidence
    try:
        requested(edit,base,staged=proposed)
        if proposed:
            from haslam.review.stage import stage
            if assist.expand(report,pick)["trial"]["edit"]!=edit:
                raise ValueError("proposal changed")
            start,cpu=time.perf_counter(),time.process_time()
            receipt=stage(Snapshot(base/PCB),report,pick,d/"stage")
            save(d/"staged.json",receipt)
            save(d/"stage-timing.json",dict(wall_s=time.perf_counter()-start,cpu_s=time.process_time()-cpu))
            import shutil
            for ext in files(d/"stage"/PCB):
                shutil.copyfile((d/"stage"/PCB).with_suffix(ext),pcb.with_suffix(ext))
        else:
            restore(base/PCB,pcb)
            bridge=Path(__file__).resolve().with_name("cadfile12.py")
            cmd = [os.environ["HASLAM_KICAD_PYTHON"],bridge,os.getenv("R12_CAD",CAD),
                   base/PCB,pcb,d/"request.json",evidence["edit_sha256"]]
            run=execute(d,"apply",cmd)
            if run["exit"] or not pcb.is_file():
                raise ValueError("editor refused geometry")
        result = native(d,base/PCB)
        evidence.update(native=result,files=files(pcb), status="drc")
        proof=gate9.gate(base/PCB,pcb,edit,**rights(base,row),assisted=proposed,
                         source_sha256=row["files"][".kicad_pcb"],saved_sha256=evidence["files"][".kicad_pcb"])
        evidence["proof"]=proof
        if result["clear"]:
            evidence["status"]="checked" if proof["eligible"] else "mismatch"
    except (ValueError,TypeError,KeyError,IndexError,OverflowError) as exc:
        evidence["detail"]=str(exc)[:160]
    if files(base/PCB)!=row["files"]:
        raise ValueError("changed input")
    return evidence


def batch(root, keys, method, workers=2):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(lambda key:method(root,key),keys))

def second(root,key):
    d=root/"trials"/key/"origin"
    result=read(d/"summary.json")
    if result.get("session",{}).get("parse_error"):
        return dict(previous={},status="malformed: submit a complete new edit")
    value,edit,meta=answer(root,"origin",key)
    if (result["session"]!=meta or value!=read(d/"shown.json") or edit!=read(d/"request.json")
            or result["edit_sha256"]!=sha(d/"request.json")):
        raise ValueError("source proposal changed")
    feedback=dict(previous=value,status=result["status"])
    if "native" in result:
        if result["files"]!=files(d/PCB):
            raise ValueError("evaluated proposal changed")
        n=result["native"]
        feedback.update(opens=n["opens"], errors=dict(Counter(n["errors"])), warnings=n["warnings"])
        if n["errors"]:
            # Explain locations, without IDs or free-form text from the board or evaluator.
            feedback["violations"]=[dict(kind=r["type"],positions_mm=[a["pos"] for a in r["items"] if "pos" in a])
                for r in read(d/"drc.json")["violations"] if r.get("severity")=="error"][:5]
    return feedback


def send_second(root,arm,hints=None):
    if arm not in ("plain","critic") or (arm=="critic")!=(hints is not None):
        raise ValueError("measured evidence is only for the guided pass")
    messages={}
    for key in read(root/"inputs.json"):
        base,_=checked(root,key)
        messages[key]=prompt(base,second(root,key),hints[key] if hints is not None else None)
    schedule(root,arm,messages)

def guidance(root,key,report):
    from haslam.review.focus import assess
    base,row=checked(root,key)
    diagnosis=assess(report,priorities=row.get("priorities",[]))
    labels={v:k for k,v in row["trackids"].items()}
    values=dict(focus=diagnosis.get("focus",{}).get("question"),
                target=diagnosis.get("focus",{}).get("target"),
                evidence=diagnosis["evidence"], scope=diagnosis["scope"])
    if "local" in diagnosis:
        local=diagnosis["local"].copy()
        local["lead"]=dict(local["lead"],uuid=labels[local["lead"]["uuid"][:8]])
        local["edit"]=dict(tracks={labels[k[:8]]:v for k,v in local["edit"]["tracks"].items()})
        values["local"]=local
    values["advice"]=("Try one coherent change with evidence. Check the named loop, common return, "
                           "solder lands and intentional necks. The suggested widths only passed a local "
                           "geometry screen. Preserve other tracks, and skip a change if uncertain. "
                           "A missing fill estimate is not zero. No solver output overrides native rules.")
    def concise(v):
        if type(v) is float:
            return float(f"{v:.5g}")
        if isinstance(v,dict):
            return {k:concise(z)for k,z in v.items()}
        if isinstance(v,list):
            return [concise(z)for z in v]
        return v
    result=concise(values)
    if "local" in result:
        result["local"]["edit"]=values["local"]["edit"]
    return result

def recommendation(report,goal):
    from haslam.review.focus import assess
    summary=assess(report,priorities=goal)
    choices=summary["choices"]
    first=summary.get("focus",{}).get("trial")
    if first is None or first.get("origin")!="automatic":
        first=choices.get("automatic")
    return summary,first


def deterministic(root,key,arm):
    """One physical trial per call. No retry after a failed or unsafe attempt."""
    base,row=checked(root,key)
    d=root/"trials"/key/arm
    d.mkdir(parents=True)
    mixed=arm=="hybrid"
    prior=root/("mixed" if mixed else "input")/key
    assay=prior/("patched.out" if (prior/"patched.out").exists() else "assist.out")
    if (prior/"stamp.json").exists() and sha(assay)!=read(prior/"stamp.json")["report"]:
        raise ValueError("changed reviewer receipt")
    report=read(assay)
    if report["board_sha256"]!=row["files"][".kicad_pcb"]:
        raise ValueError("assist report changed")
    info,first=recommendation(report,row.get("priorities",[]))
    if mixed:
        first=info["choices"].get("combined") or info["choices"].get("projected")
    if arm=="local":
        edit=info.get("local",{}).get("edit",{})
        if edit:
            # An ordinary additive-free width request through the same CAD writer.
            edit=dict(tracks={uid[:8]:value for uid,value in edit["tracks"].items()})
            allow=rights(base,row)
            edit.update(editable_nets=allow["editable"],preserve_nets=allow["preserve"])
        result=realize(base,row,d,edit)
        result["method"]="focus"
    elif first is not None:
        pick=first["id"]
        v=assist.expand(report,pick)["trial"]
        result=realize(base,row,d,v["edit"],report=report,pick=pick)
        result.update(method=v["kind"],handle=first)
    else:
        result=realize(base,row,d,{})
        result.update(method="no eligible proposal")
    result["report_sha256"]=sha(assay)
    save(d/"summary.json",result)
    print(key,arm,result["method"],result["status"],result.get("detail"),
          str(Counter(result.get("native",{}).get("errors",[])))[:150],flush=True)
    return result

def isolated_cad(root, key, arm):
    """Only validated local numeric geometry. No sessions, text or feedback."""
    base,row=checked(root,key)
    path = root/"requested"/key/arm/"edit.json"
    edit = read(path)
    folder=path.parent
    if any(sha(folder/(item+".json"))!=value for item,value in read(folder/"hashes.json").items()):
        raise ValueError("request contents changed")
    if (not isinstance(edit,dict) or
            set(edit)-{"width","tracks","geometry","editable_nets","preserve_nets"}):
        raise ValueError("invalid local edit schema")
    gate9._schema(edit)
    if edit:
        roles=rights(base,row)
        if (set(edit["editable_nets"])!=set(roles["editable"]) or
                set(edit["preserve_nets"])!=set(roles["preserve"])):
            raise ValueError("wrong editable net contract")
    d=root/"trials"/key/arm
    d.mkdir(parents=True)
    result=realize(base,row,d,edit)
    result["source_geometry_sha256"]=sha(path)
    result["session"]=read(folder/"session.json")
    if result["session"].get("parse_error"):
        result["status"]="invalid"
    save(d/"shown.json",read(folder/"shown.json"))
    save(d/"summary.json",result)
    print(key,arm,result["status"],flush=True)
    return result
