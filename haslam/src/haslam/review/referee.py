# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a caller-pinned receipt from the separate native and field audit.

Integrity is relative to a trusted host digest. Never accept a model assertion
of verification, run a supplied command, or load files named in that receipt.
"""
from hashlib import sha256
import json
import math

from .summary import read_json


def stamp(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def files(board):
    return {ext:sha256(board.with_suffix(ext).read_bytes()).hexdigest()
            for ext in (".kicad_pcb",".kicad_pro",".kicad_dru")
            if ext==".kicad_pcb" or board.with_suffix(ext).is_file()}


def _digest(x):
    return isinstance(x,str) and len(x)==64 and set(x)<=set("0123456789abcdef")


def _sample(row):
    if not isinstance(row,dict) or type(row.get("count"))!=int or row["count"]<2:
        return False
    v = [row.get(k) for k in ("low","median","high")]
    return all(type(x) in (float,int) and math.isfinite(x) for x in v) and 0<=v[0]<=v[1]<=v[2]


def inspect(receipt,board_files,loads,checks):
    if (receipt.get("schema")!="haslam.review.referee/1" or
            receipt.get("inputs")!=stamp([loads,checks]) or
            receipt.get("files")!=board_files or
            not all(_digest(receipt.get(k)) for k in ("manifest_sha256","score_sha256","case","job"))):
        raise ValueError("different board, project, assay, or unbound score")
    r = receipt["candidate"]
    if (r["job"]!=receipt["job"] or r["case"]!=receipt["case"] or
            r["submitted_sha256"]!=board_files[".kicad_pcb"] or
            r["artifact_sha256"]!=stamp(board_files) or r.get("chosen") is not True):
        raise ValueError("independent result belongs to a different nomination")
    holds = []
    if (r.get("strict") is not True or r.get("refilled_clean") is not True
            or r.get("opens")!=0 or r.get("errors")!={} or r.get("excluded_errors")!={}
            or r.get("issues")!=[]):
        holds.append("native, refill or identity failure")
    if r.get("missing")!={}:
        holds.append("incomplete full solver")
    grids = r.get("field_support",{}).get("grids",[])
    if len(set(map(tuple,grids)))<2:
        holds.append("missing grid variation")
    cov = r.get("coverage",{})
    if (sorted(loads)!=cov.get("loaded_nets") or sorted(checks.get("loops",{}))!=cov.get("closed_loops")
            or sorted(checks.get("sense",{}))!=cov.get("sense")):
        holds.append("different loads or incomplete probes")
    required = {"dc_W":"peec","max_drop_V":"peec","concentration_A_mm2":"peec"}
    if checks.get("heat"):
        required["thermal_rise_K"]="steady"
        if cov.get("thermal")!=checks["heat"]:
            holds.append("thermal setup differs")
    for k in checks.get("sense",{}):
        required["sense_V/"+k]="peec"
    for k,loop in checks.get("loops",{}).items():
        required["loop_H/"+k]="peec"
        if "receiver" in loop:
            required["copper_mutual_H/"+k]="peec"
            required["shared_ohm/"+k]="peec"
    for k in checks.get("switching",{}).get("nodes",{}):
        required["switch_L_H/"+k]="peec"
        for prefix in ("pulse_W/","charge_W/"):
            if not r.get("axes",{}).get(prefix+k):
                holds.append("missing "+prefix+k)
    axes = r.get("axes",{})
    for key,model in required.items():
        if not _sample(axes.get(key,{}).get(model)):
            holds.append("missing paired "+key)
    if not any(_sample(v) for k,v in axes.get("dc_W",{}).items() if k in ("land","wall")):
        holds.append("missing independent finite volume")
    return dict(status="withheld" if holds else "verified",holds=holds,board_sha256=r["submitted_sha256"],
                job=r["job"],axes=axes,scope="Submitted geometry and sampled probes only. "
                "Direction, convergence beyond the grids and operating limits are separate questions.")


def attach(result,path,request,board,loads,checks):
    key = result["recommended"]
    if (not key or not isinstance(request,dict) or set(request)!={"path","sha256"}
            or not isinstance(request["path"],str) or not _digest(request["sha256"])):
        raise ValueError("independent requires an eligible nominee, receipt path and trusted sha256")
    origin = path.parent/request["path"]
    if sha256(origin.read_bytes()).hexdigest()!=request["sha256"]:
        raise ValueError("independent receipt changed")
    receipt = read_json(origin)
    if sha256(origin.read_bytes()).hexdigest()!=request["sha256"]:
        raise ValueError("receipt changed while reading")
    facts = files(board)
    if facts[".kicad_pcb"]!=result["records"][key]["board_sha256"]:
        raise ValueError("nominee changed after review")
    evidence = inspect(receipt,facts,loads,checks)
    evidence.update(nominee=key,sha256=request["sha256"])
    result.update(independent=evidence,verification_status=evidence["status"])
