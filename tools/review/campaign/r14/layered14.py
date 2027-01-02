# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the offline skill, without any CAD programs, on sealed board jobs.

Post-freeze diagnostic only. Time both modes, keep failures visible and
require identical electrical excitation on both sides. Compare temperatures
numerically only when actually solved on identical meshes.
"""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess

from edits14 import write,validated
from options14 import read,stamp


def inputs(folder):
    rows=validated(folder/"judgments.json")["records"]
    manifest=read(folder/"manifest.json")
    jobs={(r["board"],r["seed"],r["arm"],r["job"]):r for r in rows}
    if len(jobs)!=len(rows):
        raise ValueError("duplicated native claim")
    plans=[]
    seen=set()
    for row,item in zip(read(folder/"audit.json"),manifest["rows"],strict=True):
        r=jobs.pop(tuple(item[k] for k in ("board","seed","arm","job")))
        if (r["artifact_sha"] in seen or not (r["strict"] or r["arm"]=="human" and r["submitted_clean"])):
            continue
        source=item["lock"]
        pcb=Path(row["file"])
        data=Path(row["data"])
        files={pcb:r["file_sha"],**{data/k:source["fixture"][k] for k in ("loads.json","thermal.json")}}
        if (row["files"]!=source["files"] or row["files"][".kicad_pcb"]!=files[pcb] or
                any(row[k]!=r[k] for k in ("board","arm","seed"))):
            raise ValueError("unmatched study")
        seen.add(r["artifact_sha"])
        plans.append((r,pcb,data,files))
    if jobs:
        raise ValueError("missing study inputs")
    return plans


def proof(report,loads,opts,mode):
    power=math.fsum(opts["part_W"].values())
    h=report["checks"]["heat"]["board"]
    fine=h.get("refinement",{})
    defects=[]
    evidence={}
    grids=report["pitch_plan"]
    steps=[grids[k+"_mm"] for k in ("first","second")]
    if set(report["results"])!=set(loads):
        raise ValueError("different load study")
    for net,r in report["results"].items():
        b=r.get("refinement",{})
        if r.get("error") or b.get("error"):
            defects.append("electrical error")
        elif b.get("same_mesh") is not False or not b.get("denser"):
            defects.append("insufficient electrical refinement")
        elif (r["injection_A"]!=loads[net] or r["mesh_sha256"]==b["mesh_sha256"] or
                [r["pitch_mm"],b["pitch_mm"]]!=steps):
            raise ValueError("changed loads or mesh")
    if h.get("error") or fine.get("error"):
        defects.append(h.get("error") or fine["error"])
    elif fine.get("same_mesh") is not False or not fine.get("denser"):
        defects.append("insufficient thermal refinement")
    if defects:
        return dict(eligible=False,issues=" | ".join(sorted(set(defects))))
    for idx,p in enumerate((h,fine)):
        watts=math.fsum((r.get("refinement") if idx else r)["loss_W"] for r in report["results"].values())
        if not (0<=p["balance"]<=1.e-6 and 0<=p["residual"]<=1.e-6 and
                 p["pitch_mm"]==steps[idx] and math.isfinite(p["peak_rise_K"]) and
                 math.isclose(watts+power,p["board_W"],abs_tol=1.e-12,rel_tol=1.e-7)):
            raise ValueError("thermal accounting mismatch")
        info=p.get("linear_solver",{})
        if (mode=="layered")!=(info.get("method")=="layered_pcg"):
            raise ValueError("unexpected numerical method")
        for k in ("peak_rise_K","mesh_sha256","dc_W","nodes","triangles","residual","balance"):
            evidence[k+str(idx+1)]=p[k]
        for k in ("iterations","factor_bytes","relative_residual"):
            evidence[k+str(idx+1)]=info.get(k)
        evidence["step"+str(idx+1)]=p["thermal_grid"]["step_mm"]
    return dict(eligible=True,issues="",**evidence)


def run(job,i,study,work,python,tool):
    r,pcb,data,files=job
    def verify():
        if any(stamp(p)!=s for p,s in files.items()):
            raise ValueError("changed board or loads")
    verify()
    spec=read(data/"thermal.json")
    if "solver" in spec:
        raise ValueError("fixture already requests a solver")
    modes=["direct","layered"]
    if i%2:
        modes.reverse()
    results={}
    for mode in modes:
        name=r["artifact_sha"]
        folder=work/name/mode
        opts=dict(spec,**({"solver":"layered"} if mode=="layered" else {}))
        item=dict(study=study,board=r["board"],artifact=name,strict=r["strict"],arm=r["arm"],
                  mechanical=r["mechanical"],tool=stamp(tool),mode=mode,first=mode==modes[0])
        f=folder/"packet.json"
        if f.exists():
            saved=read(f)
            if any(saved[k]!=v for k,v in item.items()) or saved["report"]!=stamp(folder/"result.json"):
                raise ValueError("stale CLI manifest")
            item=saved
        else:
            folder.mkdir(parents=True)
            (folder/"thermal.json").write_text(json.dumps(dict(heat=opts,compact_nets=[],preserve_nets=[])))
            with (folder/"result.json").open("xb") as out,(folder/"cli.log").open("xb") as err:
                proc=subprocess.run(["/usr/bin/time","-o","measure","-f","%e %U %S %M",
                    python,"-I",tool,pcb,"--loads",data/"loads.json","--checks","thermal.json",
                    "--pitch","auto","--refine"],stdout=out,stderr=err,cwd=folder,
                    env=dict(os.environ,PATH="/nonexistent"))
            verify()
            wall,user,system,rss=map(float,(folder/"measure").read_text().splitlines()[-1].split())
            item.update(code=proc.returncode,wall_s=wall,cpu_s=round(user+system,3),peak_KiB=int(rss),
                        report=stamp(folder/"result.json"))
            if not (folder/"result.json").stat().st_size:
                item.update(eligible=False,issues="no report")
            else:
                out=read(folder/"result.json")
                if out["board_sha256"]!=r["file_sha"] or out["solver_version"]!="0.12.3":
                    raise ValueError("changed board or software")
                item.update(proof(out,read(data/"loads.json"),opts,mode))
                if proc.returncode and item["eligible"]:
                    item.update(eligible=False,issues="CLI error")
            f.write_text(json.dumps(item,allow_nan=False))
        results[mode]=item
        print(item["board"],mode,item["cpu_s"],item.get("peak_rise_K2"),item["issues"][:85],flush=True)
    a,b=results["direct"],results["layered"]
    comparable=False
    if a["eligible"] and b["eligible"]:
        comparable=all(a[k+str(j)]==b[k+str(j)] for k in ("mesh_sha256","dc_W") for j in (1,2))
    diff=max(abs(a[k]-b[k]) for k in ("peak_rise_K1","peak_rise_K2")) if comparable else None
    return [dict(v,comparable=comparable,peak_difference_K=diff) for v in results.values()]


def main(study,work,python,tool):
    rows=[]
    jobs=inputs(study)
    for i,j in enumerate(jobs):
        rows+=run(j,i,study.name,work,python.absolute(),tool.resolve())
    write(work/"study.csv",rows)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    for key in ("study","work","python","tool"):
        ap.add_argument(key,type=Path)
    main(**vars(ap.parse_args()))
