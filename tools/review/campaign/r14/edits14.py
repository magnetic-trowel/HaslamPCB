# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile every edit trial with its independently assessed, saved copy.

Write public tables without prompts, credentials, board text or local paths.
Paid jobs include rejections. An identical offer consumes a menu label but
cannot earn an extra design.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from options14 import bundle, read, stamp, R13
from post14 import R14


def validated(file):
    report=read(file)
    s=report.pop("sha256")
    code=json.dumps(report,sort_keys=True,allow_nan=False,separators=(",",":")).encode()
    if sha256(code).hexdigest()!=s:
        raise ValueError("changed referee report")
    return report


def write(path,rows):
    if not rows:
        raise ValueError("empty ledger "+path.name)
    with path.open("x",newline="") as f:
        cols=list(dict.fromkeys(k for r in rows for k in r))
        out=csv.DictWriter(f,cols,lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def canonical(p,cache):
    from haslam.review.dc import Snapshot
    from haslam.review.trade import preserved
    from haslam.review.summary import digest
    before=bundle(p)
    h=digest(before)
    if h in cache:
        return cache[h]
    board=Snapshot(p)
    if before!=bundle(p) or board.saved.board_sha256!=before[".kicad_pcb"]:
        raise ValueError("changed during read")
    poses=sorted((f.ref,f.x,f.y,f.rot,f.side) for f in board.board.footprints)
    rules={k:v for k,v in before.items() if k!=".kicad_pcb"}
    result=digest([rules,poses,preserved(board,board.board.nets)])
    cache[h]=result
    return result


def direct(tests,arm):
    pair,=[r for r in tests if r["scope"]=="paired" and
           {r["left_arm"],r["right_arm"]}=={"parent",arm}]
    left=pair["left_arm"]==arm
    outcome=pair["outcome"]
    if outcome in ("left-dominates","right-dominates"):
        outcome="dominates" if left==outcome.startswith("left-") else "dominated"
    def orient(section,key):
        value=pair.get(section,{}).get(key)
        return value if left else {"lower":"higher","higher":"lower"}.get(value,value)
    return dict(relative=outcome,common_full=pair.get("full",False),
                dc_change=orient("direction","dc_W"),
                hot_change=orient("direction","thermal_rise_K"))


def summary(record):
    q=record.get("measurements",{}).get("paired",{})
    def field(key,scale,model="peec",section="axes"):
        items=[v[model] for n,v in q.get(section,{}).items()
               if n.partition("/")[0]==key and model in v]
        if len(items)==1:
            return round(items[0]["median"]*scale,10)
    return dict(primary_complete=q.get("complete",False),
                dc_uW=field("dc_W",1e6),drop_uV=field("max_drop_V",1e6),
                j_eff_A_mm2=field("concentration_A_mm2",1),
                drive_nH=field("loop_H",1e9),sense_uV=field("sense_V",1e6),
                board_K=field("thermal_rise_K",1,"steady"),
                first_victim_fF_if_single=field("victim_F",1e15,"panel","electric"))


def account(work, runner, grade, case, cache):
    folder=work/"offers"/case
    ctrl=read(folder/"r14/outcomes.json")
    key=dict(case=case,board=ctrl["board"],seed=ctrl["seed"],parent=ctrl["parent_arm"])
    home=runner/"edits"/key["board"]
    authored=home/"parent.json"
    model=authored.is_file() and read(authored)["sha256"]==ctrl["parent_sha256"] and (
        read(authored)["seed"]==key["seed"] and read(authored)["arm"]==key["parent"])
    parent=read(authored if model else work/"other"/case/"parent.json")
    if parent["sha256"]!=ctrl["parent_sha256"] or parent["files"]!=bundle(Path(parent["file"])):
        raise ValueError("changed parent")
    report=grade/("edit-"+case)/"judgments.json"
    results=validated(report) if report.exists() else None
    if results:
        refs={r["arm"]:r for r in results["records"]}
        if len(refs)!=len(results["records"]):
            raise ValueError("duplicate outcome")
        front=results["pareto"][key["board"]+"-"+str(key["seed"])+"/paired"]
    runs,models,choices=[],[],{}
    controls=[dict(arm="parent",sha256=parent["sha256"],file=parent["file"])]
    if model:
        controls+=read(home/"submitted.json")
        for job in read(home/"offers.json"):
            use=job["usage"] or {}
            models.append(dict(**key,arm=job["arm"],status=job["status"],wall_s=job["wall_s"],
                      inputs=use.get("input_tokens"),cached=use.get("cached_input_tokens"),
                      outputs=use.get("output_tokens"),reasoning=use.get("reasoning_output_tokens")))
    for method in ["r13","r14"]+(["model-origin","model-plain"] if model else []):
        path=folder/method/"outcomes.json"
        if not path.is_file():
            if not (folder/(method+".absent.json")).is_file():
                raise ValueError("incomplete method")
            runs.append(dict(**key,method=method,status="absent",reasons="no authored proposal"))
            continue
        data=read(path)
        if (data["parent_sha256"]!=parent["sha256"] or data["method"]!=method
                or data["wheel"]!=(R13 if method=="r13" else R14)):
            raise ValueError("incompatible intervention")
        jobs=data["jobs"]
        reasons=" | ".join(f"{k}={v}" for k,v in sorted(data["held"].items()))
        if data["submitted"]:
            state="partial" if data["held"] else "executed"
        elif data["held"] and all(v in {"no applicable offer","no author edit","unchanged PCB bytes"}
                                  for v in data["held"].values()):
            state="no change"
        else:
            state="held"
        runs.append(dict(**key,method=method,status=state,reasons=reasons,
                         selected=len(data.get("selected",{})),repeated=len(data["repeated"]),
                         submitted=len(data["submitted"]),job_count=len(jobs),
                         menu_screen_s=round(sum(r["seconds"] for k,r in jobs.items() if k in ("menu","screen")),4),
                         elapsed_s=round(sum(r["seconds"] for r in jobs.values()),4),
                         cpu_s=round(sum(r["cpu_s"] for r in jobs.values()),4),
                         rss_KiB=max((r["rss_KiB"] for r in jobs.values()),default=None)))
        controls.extend(data["submitted"])
    for offer in controls:
        arm=offer["arm"]
        path=Path(offer["file"])
        if arm in choices or stamp(path)!=offer["sha256"]:
            raise ValueError("duplicated or changed submission")
        row=choices[arm]=dict(**key,arm=arm,sha256=offer["sha256"],
                              geometry=canonical(path,cache),verified=False)
        if not results:
            continue
        ref=refs[arm]
        if ref["file_sha"]!=row["sha256"] or int(ref["seed"])!=key["seed"] or ref["board"]!=key["board"]:
            raise ValueError("mismatched independently evaluated design")
        row.update(verified=True,strict=ref["strict"])
        if not ref["strict"]:
            continue
        primary=ref["artifact_sha"]
        row.update(**summary(ref),artifact_sha=primary)
        row["front"]=("incomplete" if not row["primary_complete"] else
                      "surviving" if primary in front["surviving"] else
                      "dominated" if primary in front["dominated"] else "incomplete")
        if arm!="parent":
            row.update(**direct(results["comparisons"],arm))
            row["changed"]=row["geometry"]!=choices["parent"]["geometry"]
    return runs,models,list(choices.values())


def main(work,runner,grade,out,partial):
    cache={}
    groups=[[],[],[]]
    if partial:
        names=sorted({f.stem for dest in ("queued","empty") for f in (work/dest).glob("*.json")})
    else:
        names=sorted({x["study"] for x in read(work/"controls.json")})
    for case in names:
        print(case,flush=True)
        rows=account(work,runner,grade,case,cache)
        for target,items in zip(groups,rows,strict=True):
            target.extend(items)
    out.mkdir(parents=True,exist_ok=False)
    for name,rows in zip(("performance","authors","trials"),groups,strict=True):
        if rows:
            write(out/(name+".csv"),rows)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    for field in ("work","runner","grade","out"):
        ap.add_argument(field,type=Path)
    ap.add_argument("--partial",action="store_true")
    main(**vars(ap.parse_args()))
