# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated host controls. Preserve the reference and registered benchmark."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
import os
import shutil
import subprocess

from options14 import bundle
from run14 import inputs, pilot, read, save, sha, wheel, R13_DIGEST

NO_POUR = {"rails","register","sockets"}


def cad(mode,source,folder):
    subprocess.run([os.environ["HASLAM_KICAD_PYTHON"],Path(__file__).with_name("runhost_cad14.py"),
                    mode,source,folder],check=True)


def setup(work,j):
    d = Path(j["data"])
    folder = work/j["board"]
    folder.mkdir(parents=True,exist_ok=True)
    if not (folder/"evidence.json").is_file():
        cad("prepare",d,folder)
    meta = read(folder/"evidence.json")
    if (meta["human"]!=sha(d/"human.kicad_pcb") or meta["blank"]!=j["pcb"]
            or any(not z[2] for z in meta["initial_zones"])!=(j["board"] not in NO_POUR)):
        raise ValueError("changed materials")
    if j["board"] in NO_POUR:
        target = folder/"pour-locked"
        target.mkdir(exist_ok=True)
        source = d/"human.kicad_pcb"
        for ext,value in bundle(source).items():
            if ext!=".kicad_pcb":
                to = target/("board"+ext)
                if not to.exists():
                    shutil.copyfile(source.with_suffix(ext),to)
                if sha(to)!=value:
                    raise ValueError("different project")
        if not (target/"audit.json").exists():
            cad("pour",d,target)


def route(a,key,j):
    root = a.work/j["board"]
    out = root/str(j["seed"])
    data = Path(j["data"])
    request = SimpleNamespace(data=data,source=None,wheel_python=a.base,
                placement_only=False,reuse=[],share_route=[],pose=root/"poses.json",
                competition=None,seat_from=None,optional_reserve=False,out=out,
                seed=j["seed"],arm="raw",slot="host",time=210,rounds=2,pitch=.5,
                cad=a.cad,plan_only=False,v1=False,intent=None,reserve=None,reservation_id="all")
    if not (out/"result.json").is_file():
        try:
            pilot.experiment(request)
        except Exception:
            if not (out/"result.json").is_file():
                raise
    r = read(out/"result.json")
    base = read(a.runner/"runs"/key/"capacity"/"result.json")
    if not r["source_intact"] or any(r[k]!=base[k] for k in ("seed","name","source_files",
            "start_sha256","native_policy_sha256","budget_s","rounds","pitch","review_inputs_sha256")):
        raise ValueError("changed route policy")
    if (out/"placed.kicad_pcb").exists() and not (out/"audit.json").exists():
        cad("check",data,out)


def publish(a,jobs,arm):
    batch,records = [],[]
    for k,j in sorted(jobs.items()):
        b,s = j["board"],j["seed"]
        common = a.work/b
        if arm=="pour":
            if b not in NO_POUR:
                continue
            folder = common/"pour-locked"
            stamp = read(folder/"audit.json")
            if stamp["normalized"]!=stamp["restored"]:
                raise ValueError("changed reference objects")
            h = stamp["board"]
            ledger = dict(seconds=stamp["seconds"],restored=stamp["restored"])
        else:
            folder = common/str(s)
            r = read(folder/"result.json")
            h = r.get("sha256")
            if h and (r["status"]=="failed" or h!=read(folder/"audit.json")["board"]):
                raise ValueError("unverified route")
            ledger = dict(status=r["status"],wall_s=r["total_s"],peak_KiB=r["peak_stage_rss_KiB"],
                    opens=r.get("opens"),errors=r.get("errors"),failure=r.get("failure"),
                    cpu_s=sum(t.get("user_s",0)+t.get("system_s",0) for t in r["stages"].values()))
        if h:
            pcb = folder/"board.kicad_pcb"
            if bundle(pcb)!={**bundle(Path(j["data"])/"human.kicad_pcb"),".kicad_pcb":h}:
                raise ValueError("changed sidecar or board")
            batch.append(dict(board=b,seed=s,arm=arm,file=str(pcb.resolve()),sha256=h))
        records.append(dict(case=k,arm=arm,sha256=h,**ledger))
    for suffix,data in (("batch",batch),("ledger",records)):
        path = a.work/(arm+"-"+suffix+".json")
        if not path.exists():
            save(path,data)
        if read(path)!=data:
            raise ValueError("changed diagnostic")
    print(arm,len(batch),len(records),flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("runner","work","cad","base"):
        p.add_argument(name,type=Path)
    p.add_argument("action",choices=("setup","route"))
    a=p.parse_args()
    jobs=inputs(a.runner)
    if wheel(a.base)!=R13_DIGEST or os.environ["HASLAM_FR_XMX"]!="2g":
        raise ValueError("policy drift")
    for j in jobs.values():
        if j["seed"]==12721:
            setup(a.work,j)
    publish(a,jobs,"pour")
    if a.action=="route":
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda x:route(a,*x),sorted(jobs.items())))
        publish(a,jobs,"host")
