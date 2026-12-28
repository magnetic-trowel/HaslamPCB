# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired diagnostic on archived A decisions. Run in the campaign directory.

Use the campaign router environment. Supply the independent verifier's
PYTHONPATH with --verify-path. Only projection/ receives new evidence.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter, sleep

# Use the working tree for projection only. Child processes use their original
# routing and grading environments, without changing any installed wheels.
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"haslam/src"))
from haslam.review.dc import Snapshot
from haslam.review.placement import project


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path,obj):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(obj,indent=2))
    tmp.replace(path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args,folder,timeout=90,env=None,allow_output=None):
    with (folder/"commands.log").open("a") as log:
        print(*args,file=log,flush=True)
        p = subprocess.run(args,stdout=log,stderr=log,timeout=timeout,env=env)
        if p.returncode and not (allow_output and allow_output.exists()):
            p.check_returncode()


def summary(stats):
    return dict(clean=stats["clean"],errors=stats["errors"],opens=stats["opens"],
                mechanical=stats["geometry"]["mechanical"]["clear"],
                dc={k:row["sum_probe_loss_W"] for k,row in stats["dc"].items()},
                area={k:row["loop"].get("area_mm2") for k,row in stats["dc"].items()},
                loops={k:[(c["cell"],c.get("L_loop_nH")) for c in sample.get("cells",[])]
                       for k,sample in stats["excitation"].items()})


def verify(job,out,verify_path):
    name = job.split("-")[0]
    checked = out/"checked"
    checked.mkdir(exist_ok=True)
    run([sys.executable,"verify.py",name,out/"board.kicad_pcb",checked],out,1200,
        env=dict(os.environ,PYTHONPATH=verify_path))
    stats = read(checked/"stats.json")
    if stats["status"]!="done":
        raise RuntimeError("incomplete verification")
    return summary(stats)


def route(job,queue,out,row,prior):
    name,seed,arm = job.split("-")
    data = Path("data")/name/seed
    a = Path("runs")/job/"A"
    text = read(queue/f"{job}.1.json")["text"]
    cmd = json.loads(text[text.index("{"):text.rindex("}")+1])
    if "option" in cmd:
        if arm not in ("suggest","combined") or cmd.get("place"):
            raise ValueError("unavailable option")
        poses = read(data/"options.json")["alternatives"][cmd["option"]]["place"]
    else:
        poses = cmd.get("place",{})
    if any(k in cmd for k in ("width","tracks","geometry","addition")):
        raise ValueError("not an isolated placement comparison")
    stats = read(Path("checks")/job/"A/stats.json")
    if stats["status"]!="done" or stats["input_sha256"]!=sha(a/"board.kicad_pcb"):
        raise ValueError("A verification incomplete or mismatched")
    row["original"] = summary(stats)
    report = project(Snapshot(a/"input.kicad_pcb"),poses,fixed=read(data/"place.json")["fixed"]["refs"])
    if (out/"plan.json").exists() and read(out/"plan.json")!=json.loads(json.dumps(report)):
        raise ValueError("existing projection belongs to different inputs")
    write(out/"plan.json",report)
    p = report["projection"]
    row.update(status=p["status"],conflicts=len(p["conflicts"]),original_sha256=stats["input_sha256"])
    if p["status"]=="exact" or not poses:
        row.update(reused=True,projected=row["original"],path=str(a/"board.kicad_pcb"))
        return False
    if prior and (prior/"board.kicad_pcb").exists():
        prev = read(prior/"plan.json")["projection"]
        if (prev["place"]==json.loads(json.dumps(p["place"]))
                and sha(prior/"input.kicad_pcb")==sha(a/"input.kicad_pcb")):
            checkpoint = prior/"checked/stats.json"
            end = perf_counter()+1200
            while perf_counter()<end:
                checked = read(checkpoint) if checkpoint.exists() else {}
                if checked.get("status") in ("done","error"):
                    break
                sleep(5)
            if checked.get("status")!="done" or sha(prior/"board.kicad_pcb")!=checked["input_sha256"]:
                raise RuntimeError("prior verification incomplete or mismatched")
            row.update(reused=True,projected=summary(checked),path=str(prior/"board.kicad_pcb"))
            return False
    row.update(reused=False,path=str(out/"board.kicad_pcb"))
    if (out/"board.kicad_pcb").exists():
        return True
    src = out/"input.kicad_pcb"
    for suffix in (".kicad_pcb",".kicad_pro",".kicad_dru"):
        original = a/("input"+suffix)
        if original.exists():
            shutil.copyfile(original,src.with_suffix(suffix))
    cad = [os.environ["HASLAM_KICAD_PYTHON"],"cad.py"]
    placed = out/"placed.kicad_pcb"
    run([*cad,src,placed,json.dumps(dict(place=p["place"],reset_routes=True))],out)
    routed = out/"routed.kicad_pcb"
    run([sys.executable,"-m","haslam.route.cli","route",placed,routed,"--seed",seed,"--time","95",
         "--rounds","2","--no-finish","--recheck","off","--report",out/"route.json"],out,170,
        env=dict(os.environ,HASLAM_FR_XMX="1g",HASLAM_FR_SLOTS="4"),allow_output=routed)
    run([*cad,routed,out/"board.kicad_pcb","{}"],out)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("queue",type=Path)
    parser.add_argument("--verify-path",required=True)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--holdout",action="store_true",help="evaluate the next 24 archived decisions")
    group.add_argument("--recheck",choices=("edge","tangent"),nargs="?",const="edge",
                        help="write a separate iteration, reusing identical verified layouts")
    args = parser.parse_args()
    root = Path("projection")
    prior = root if args.recheck else None
    if prior:
        root /= args.recheck
    if args.holdout:
        root /= "holdout"
    root.mkdir(parents=True,exist_ok=True)
    all_jobs = read(Path("manifest.json"))
    jobs = all_jobs[12:36] if args.holdout else all_jobs[:12]
    rows = {job:{} for job in jobs}
    pending = {}
    start = perf_counter()

    def collect(wait=False):
        for job,future in list(pending.items()):
            if wait or future.done():
                try:
                    rows[job]["projected"]=future.result()
                except Exception as exc:
                    rows[job]["error"]=repr(exc)
                print("verified",job,rows[job].get("error",""),flush=True)
                del pending[job]
                write(root/"pairs.json",rows)

    with ThreadPoolExecutor(1) as verifier:
        for job,row in rows.items():
            out = root/job
            out.mkdir(exist_ok=True)
            try:
                old = prior/job if prior else None
                if args.recheck=="tangent" and (prior/"edge"/job/"checked/stats.json").exists():
                    old = prior/"edge"/job
                if route(job,args.queue,out,row,old):
                    pending[job]=verifier.submit(verify,job,out,args.verify_path)
            except Exception as exc:
                row["error"]=repr(exc)
            print(round(perf_counter()-start,2),job,row.get("status"),row.get("error",""),flush=True)
            collect()
            write(root/"pairs.json",rows)
        collect(wait=True)


if __name__=="__main__":
    main()
