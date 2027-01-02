# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplemental host and mechanical controls. Never creates a new author session."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

from haslam.review.dc import Snapshot
import run18
from run18 import base,pilot,read,save,sha,wheel
import run21,treatment21
from runstats21 import pose_id,route_info

HOST_SHA="fb5eb065712a26f23d9996d049ecb12e2121fd0efcec364cd41d6199b0c7b89b"
MOUNT_SHA="00f3b000c4f93e05fb08d3c05114f842a59189936b78b33a71118ed297ceeecf"


def check_environment(a):
    from hashlib import sha256
    import haslam.route.bridge
    root=Path(haslam.route.bridge.__file__).parents[1]
    table=read(a.root/"host-manifest.json")
    if (sha256(json.dumps(table,sort_keys=True).encode()).hexdigest()!=HOST_SHA
            or any(sha(root/k)!=v for k,v in table.items())):
        raise ValueError("missing host payload")
    if sha(a.mount/"release/pins.json")!=MOUNT_SHA:
        raise ValueError("changed enrollment")
    if wheel(a.base)!=run21.CONTROL or wheel(a.current)!=a.digest:
        raise ValueError("different planner")


def trial(a,case,data,slot):
    board,seed=case.split("-")
    src=a.root/"runs"/case
    target=a.mount/"runner/runs"/case
    target.mkdir(parents=True,exist_ok=True)
    dest=target/slot
    orig=src/slot
    if dest.exists() or dest.with_suffix(".skip").exists():
        raise FileExistsError(dest)
    if (src/(slot+".skip")).is_file() or not (orig/"decision.json").is_file():
        save(dest.with_suffix(".skip"),dict(status="missing original decision"))
        return
    # Transfer original selected poses directly, preserving the original
    # native geometry on the unchanged board. Never inject local physics into another revision.
    original=read(orig/"decision.json")
    fixed=set(pilot.inputs(data)[2])
    requested={k:v for k,v in original["place"].items() if k not in fixed}
    save(dest.with_suffix(".json"),dict(requested=requested))
    opts=SimpleNamespace(data=data,source=None,wheel_python=a.base,
            planner=a.current if slot=="capacity" else a.base,
            planner_sha=a.digest if slot=="capacity" else run21.CONTROL,placement_only=False,
            reuse=[],share_route=[],pose=dest.with_suffix(".json"),competition=None,
            seat_from=None,optional_reserve=False,out=dest,seed=int(seed),arm="raw",slot=slot,
            time=210,rounds=2,pitch=.5,cad=a.cad,plan_only=False,v1=False,intent=None,
            reserve=None,reservation_id="all")
    try:
        pilot.experiment(opts)
    except Exception:
        if not (dest/"result.json").exists():
            raise
    r=read(dest/"result.json")
    if (not r["source_intact"] or r["start_sha256"]!=sha(data/"start.kicad_pcb")
            or r["seed"]!=int(seed)):
        raise ValueError("changed host input")
    print(case,slot,r["status"],r.get("opens"),flush=True)


class RestoreStage(base.Stages):
    def native(self):
        if self.out.parent.name.startswith("camera-"):
            return super().native()
        source=PRIMARY/"runs"/self.out.parent.name/self.out.name
        p=source/"placed.kicad_pcb"
        if sha(p)!=read(source/"result.json")["placed_sha256"]:
            raise ValueError("changed original placement")
        shutil.copyfile(p,self.out/"placed.kicad_pcb")
        self.ledger["restored_placement"]=True


def exact(a,s,intent,runner):
    """Use exact original selected path proposals. Revalidate all affected pins."""
    original=read(PRIMARY/"runs"/a.out.parent.name/a.slot/"decision.json")
    return None,dict(kind="exact replay",place=read(a.pose)["requested"],
                     trial_paths=original.get("trial_paths",[]))


def report(a):
    board=a.board
    rows=[]
    submitted=[]
    for seed in sorted(run21.SEEDS):
        case=f"{board}-{seed}"
        for slot in (base.ORDER[:3] if a.first else base.ORDER):
            orig=a.root/"runs"/case/slot
            dest=a.mount/"runner/runs"/case/slot
            skip=dest.with_suffix(".skip")
            if skip.exists():
                rows.append(dict(board=board,seed=seed,arm=slot,status=read(skip)["status"]))
                continue
            r=read(dest/"result.json")
            p=dest/"board.kicad_pcb"
            old=read(orig/"decision.json")["place"]
            fixed=set(r["fixed"])
            requested=read(dest.with_suffix(".json"))["requested"]
            if requested!={k:v for k,v in old.items() if k not in fixed}:
                raise ValueError("proposal was not a projection of the original")
            if requested!=read(dest/"decision.json")["place"]:
                raise ValueError("changed replay placement")
            rp=route_info(dest/"route.json")[0].get("ref_planes",{}) if (dest/"route.json").is_file() else {}
            plane=rp.get("nets",{})
            if board=="video" and rp:
                for filename in ("prewired.kicad_pcb","placed.kicad_pcb","placed.kicad_pro","placed.kicad_dru"):
                    if (orig/filename).is_file() and sha(orig/filename)!=sha(dest/filename):
                        raise ValueError("different route source")
            if r.get("sha256"):
                if sha(p)!=r["sha256"]:
                    raise ValueError("changed submission")
                # Record nomination independently from the actual final fill.
                live=Snapshot(p)
                if not all(any(z.net==n and layer in z.layers for z in live.board.zones)
                           for layer,n in plane.items()):
                    raise ValueError("lost reference zone")
                submitted.append(dict(board=board,seed=seed,arm=slot,file=str(p.absolute()),sha256=r["sha256"]))
            rows.append(dict(board=board,seed=seed,arm=slot,status=r["status"],sha256=r.get("sha256"),
                             input_pose_sha256=pose_id(old),projected_pose_sha256=pose_id(requested),
                             frozen_anchors=len(set(old)&fixed),pre_errors=sum((r.get("pre_errors") or {}).values()),
                             opens=r.get("opens"),errors=sum(r["errors"].values()) if "errors" in r else None,
                             ref_error=bool(rp.get("error")),planes=" ".join(f"{l}={n}" for l,n in sorted(plane.items())),
                             wall_s=r["total_s"],peak_stage_KiB=r.get("peak_stage_rss_KiB"),
                             result_sha256=sha(dest/"result.json")))
    out=a.mount/"runner"
    label=board+"-first" if a.first else board
    with (out/(label+"-cost.csv")).open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=dict.fromkeys(k for row in rows for k in row))
        w.writeheader()
        w.writerows(rows)
    temp=out/(label+".tmp")
    save(temp,submitted)
    temp.rename(out/(label+".json"))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("root","mount","cad","base","current"):
        p.add_argument(k,type=Path)
    p.add_argument("digest")
    p.add_argument("board",choices=("camera","video"))
    p.add_argument("slots",nargs="*")
    p.add_argument("--report",action="store_true")
    p.add_argument("--first",action="store_true")
    p.add_argument("--seed",type=int,choices=run21.SEEDS)
    p.add_argument("--workers",type=int,default=1)
    a=p.parse_args()
    PRIMARY=a.root
    check_environment(a)
    run18.CONTROL=run21.CONTROL
    run18.SEEDS=run21.SEEDS
    run18.setup()
    release=a.mount/"release" if a.board=="camera" else a.root/"selection"
    case,=(c for c in read(release/"public.json") if c["name"]==a.board)
    slots=a.slots
    if not set(slots)<=set(base.ORDER):
        raise ValueError("unknown branch")
    # No feedback replay in this control. Only attach the prewire hook.
    treatment21.install(SimpleNamespace(slots=["capacity"],current=a.current,base=a.base))
    pilot.decision=exact
    pilot.Stages=RestoreStage
    def process(seed):
        for slot in slots:
            trial(a,f"{a.board}-{seed}",Path(case["data"]),slot)
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(process,[a.seed] if a.seed else sorted(run21.SEEDS)))
    if a.report:
        report(a)
