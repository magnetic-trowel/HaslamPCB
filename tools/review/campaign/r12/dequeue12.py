# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary routing sensitivity. No new priors, model responses or placements."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from time import perf_counter


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def save(p,data):
    with p.open("x",encoding="utf-8") as out:
        json.dump(data,out,sort_keys=True,indent=1,allow_nan=False)
        out.write("\n")


def notes(report):
    inner=report["router"]["report"]
    return dict(host_status=report["status"],outer_timeout=report["router"].get("timed_out"),
        host_s=report["seconds"],router_s=report["router"]["seconds"],
        **{k:inner.get(k) for k in ("peak_mb","cpu_s","slot_wait_s","slot_gave_up","job_timeout_s",
                                    "final_state","autorouter_stop","incomplete")})


def register(work):
    pins=read(work/"selection/pins.json")
    boards=sorted(pins,key=lambda k:(-pins[k]["movable"],k))[:2]
    enroll=[]
    for name in sorted(boards):
        for seed in sorted(pins[name]["seeds"]):
            base=work/"runs"/(name+"-"+str(seed))
            legal=[]
            for arm in ("raw","fit"):
                d=base/arm
                record=read(d/"result.json")
                if record["seed"]!=seed or record["budget_s"]!=210 or not record["source_intact"]:
                    raise ValueError("unexpected prior trial")
                if not record["pre_errors"]:
                    legal.append(arm)
            if not legal or "fit" not in legal:
                raise ValueError("missing admitted starting point")
            root=base/legal[0]
            route=read(root/"route.json")
            profile=read(root/"result.json")
            if route["seed"]!=seed or route["budget_s"]!=210 or route["opts"]["rounds"]!=2 or route["opts"]["passes"]:
                raise ValueError("unexpected router policy")
            inputs={ext:sha(root/("placed"+ext)) for ext in profile["source_files"]}
            for arm in legal:
                folder=base/arm
                record=read(folder/"result.json")
                if (record["placed_sha256"]!=inputs[".kicad_pcb"] or
                        any(sha(folder/("placed"+ext))!=v or
                            ext!=".kicad_pcb" and v!=record["source_files"][ext] for ext,v in inputs.items())
                        or sha(Path(route["input"]))!=inputs[".kicad_pcb"]):
                    raise ValueError("stored placement or project differs")
            order=[210,840] if len(enroll)%2==0 else [840,210]
            enroll.append(dict(name=name,seed=seed,movable=pins[name]["movable"],arms=legal,
                         original=dict(**notes(route),opens=profile["opens"],errors=profile["errors"]),
                         inputs=inputs,opts=route["opts"],original_sha=sha(root/"result.json"),
                         route_sha=sha(root/"route.json"),budgets=order))
    return enroll


def launch(folder,key,command,timeout):
    before=perf_counter()
    with (folder/(key+".log")).open("xb") as log:
        rc=subprocess.run(["/usr/bin/time","-o",key+".use","-f","%M %U %S",
                           "/usr/bin/timeout","--kill-after=30",str(timeout),*command],
                          cwd=folder,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT).returncode
    info=dict(wall_s=perf_counter()-before,code=rc)
    measured=(folder/(key+".use")).read_text().splitlines()
    if measured:
        peak,user,kernel=map(float,measured[-1].split())
        info.update(peak_KiB=peak,cpu_s=user+kernel)
    return info


def one(work,case,seconds,folder,cad):
    from pilot import verify
    from haslam.review.dc import Snapshot
    source=work/"runs"/(case["name"]+"-"+str(case["seed"]))/case["arms"][0]
    folder.mkdir()
    for ext,expected in case["inputs"].items():
        for stem in (("placed",) if ext==".kicad_pcb" else ("placed","routed","board")):
            dst=folder/(stem+ext)
            copyfile(source/("placed"+ext),dst)
            if sha(dst)!=expected:
                raise ValueError("changed replay input")
    rewrites=[]
    def restore(stage):
        # KiCad can migrate project defaults on save. Keep the generated
        # sidecar for audit but start every stage with the original rules,
        # identically to the frozen native launcher.
        for ext,expected in case["inputs"].items():
            if ext==".kicad_pcb":
                continue
            for stem in ("placed","routed","board"):
                dst=folder/(stem+ext)
                if sha(dst)!=expected:
                    backup=folder/(stage+"-"+stem+ext)
                    copyfile(dst,backup)
                    rewrites.append(dict(stage=stage,name=stem+ext,generated=sha(backup)))
                    copyfile(source/("placed"+ext),dst)
                    if sha(dst)!=expected:
                        raise ValueError("project no longer matches registration")
    costs={}
    def run(key,cmd,timeout):
        cost=costs[key]=launch(folder,key,cmd,timeout)
        return cost["code"]==0
    result=dict(board=case["name"],seed=case["seed"],arms=case["arms"],budget_s=seconds,costs=costs,
                status="route failed",project_rewrites=rewrites)
    if not run("route",[sys.executable,"-m","haslam.route.cli","route","placed.kicad_pcb",
            "routed.kicad_pcb","--seed",str(case["seed"]),"--time",str(seconds),"--rounds","2",
            "--no-finish","--recheck","off","--report","route.json"],2*seconds+170):
        return result
    route=read(folder/"route.json")
    if (route["seed"]!=case["seed"] or route["budget_s"]!=seconds or route["opts"]!=case["opts"] or
            any(sha(folder/("placed"+ext))!=value for ext,value in case["inputs"].items())):
        raise ValueError("unmatched replay")
    restore("route")
    result.update(notes(route))
    result.update(status="refill failed",route_sha=sha(folder/"route.json"))
    if not run("refill",[os.environ["HASLAM_KICAD_PYTHON"],str(cad.resolve()),"routed.kicad_pcb",
                         "board.kicad_pcb","{}"],150):
        return result
    restore("refill")
    result.update(status="DRC failed")
    if not run("drc",[os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors","--format",
                       "json","-o","drc.json","board.kicad_pcb"],150):
        return result
    restore("drc")
    grade=read(folder/"drc.json")
    pose=Snapshot(folder/"placed.kicad_pcb")
    saved=Snapshot(folder/"board.kicad_pcb")
    verify(pose,saved,{})
    saved_files={e:sha(folder/("board"+e)) for e in case["inputs"]}
    if any(case["inputs"][e]!=v for e,v in saved_files.items() if e!=".kicad_pcb"):
        raise ValueError("changed project")
    result.update(opens=len(grade["unconnected_items"]),files=saved_files,drc_sha=sha(folder/"drc.json"),
                  errors=dict(Counter(v["type"] for v in grade["violations"] if v["severity"]=="error")),
                  warnings=dict(Counter(v["type"] for v in grade["violations"] if v["severity"]!="error")),
                  vias=len(saved.board.vias),status="measured",pose_confirmed=True)
    return result


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("work","folder","cad"):
        parser.add_argument(name,type=Path)
    parser.add_argument("--lock")
    opts=parser.parse_args()
    path=opts.folder/"registration.json"
    policy=dict(inputs=register(opts.work),cad=sha(opts.cad),script=sha(Path(__file__)),
                heap=os.environ["HASLAM_FR_XMX"],slots=os.environ["HASLAM_FR_SLOTS"])
    if not opts.lock:
        opts.folder.mkdir()
        save(path,policy)
        print(sha(path))
        return
    if sha(path)!=opts.lock or read(path)!=policy:
        raise ValueError("registration differs")
    rows=[]
    for case in policy["inputs"]:
        for budget in case["budgets"]:
            folder=opts.folder/(case["name"]+"-"+str(case["seed"])+"-"+str(budget))
            path=folder/"answer.json"
            if path.is_file():
                data=read(path)
                if (data["board"],data["seed"],data["budget_s"])!=(case["name"],case["seed"],budget):
                    raise ValueError("unmatched receipt")
            else:
                data=one(opts.work,case,budget,folder,opts.cad)
                save(path,data)
            rows.append(data)
            print(data["board"],data["seed"],budget,data["status"],data.get("opens"),data.get("errors"),
                  data.get("slot_wait_s"),data.get("final_state"),flush=True)
    if register(opts.work)!=policy["inputs"]:
        raise ValueError("inputs changed during replay")
    save(opts.folder/"report.json",dict(lock=opts.lock,observations=rows))


if __name__=="__main__":
    main()
