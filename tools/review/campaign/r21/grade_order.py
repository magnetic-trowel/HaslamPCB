# SPDX-License-Identifier: GPL-3.0-or-later
"""Off-study factor ordering check. No grade writer, no partial solution accepted."""
from copy import copy
from pathlib import Path
import csv
import math
import resource
import sys
import time
from types import FunctionType, SimpleNamespace
import dc10
import gates12 as g
import lock10 as l
import grade21
import grade_fv_active as fv
from verify import plain


def clone(f,**overrides):
    return FunctionType(f.__code__,dict(f.__globals__,**overrides),f.__name__,f.__defaults__,f.__closure__)


def execute(root):
    proof=g.readpacket(root/"prefill.json")
    job,=[j for j,t in proof["jobs"].items() if t.get("profiled")]
    original=proof["jobs"][job]
    pin=g.pin(root.parent/"plan")
    if l.digest(pin)!=grade21.HEADER:raise ValueError("not a registered plan")
    row,rec=next((r,k) for r,k in g.frozen(root,root/"audit.json") if k["job"]==job)
    if l.sha(root/job/"dc.json")!=original["packet"]:raise ValueError("wrong DC witness")
    reference=g.readpacket(root/job/"dc.json")["result"]
    _,saved=g.entry(root,pin,row,rec)
    _,b,fills=saved
    cfg=fv.fields.inputs(row["data"],b)
    calls=[]
    base=dc10.fv8
    def ordered(a,b,*,permc_spec):
        if permc_spec!="MMD_AT_PLUS_A":raise ValueError("reference changed")
        start=time.perf_counter()
        x=base.linalg.spsolve(a,b,permc_spec="COLAMD")
        calls.append(time.perf_counter()-start)
        return x
    voltage=clone(base._voltage,linalg=SimpleNamespace(spsolve=ordered))
    solve=clone(base.solve,_voltage=voltage)
    solve.__kwdefaults__=base.solve.__kwdefaults__
    model=fv.active_module()
    model.fv8=SimpleNamespace(**dict(vars(base),solve=solve))
    trial=plain(model.dc_study(b,fills,cfg,pitches=reference["pitches_mm"]))
    if trial["complete"]!=reference["complete"]:raise ValueError("changed completion")
    def flatten(r):
        return {(key,rail,s["pitch_mm"],tuple(s["phase"]),s["contact"]):s for key in ("rails","overlay_rails")
            for rail,q in r.get(key,{}).items() for s in q["samples"]}
    a,b=map(flatten,(reference,trial))
    if a.keys()!=b.keys():raise ValueError("changed domain")
    diffs=[]
    residual=[]
    for k,x in a.items():
        y=b[k]
        if any(x.get(t)!=y.get(t) for t in ("cells","nodes","edges","active_A","error")):
            raise ValueError("changed graph or held samples")
        if "error" in x:continue
        for t in ("loss_W","drop_V"):
            diffs.append(abs(y[t]/x[t]-1))
        residual.extend((y["kcl_relative"],y["energy_relative"]))
        for t,s in x["sense"].items():
            v=y["sense"][t]
            diffs.append(abs((v["V"]-s["V"])/x["drop_V"]))
            residual.extend((v["reverse_energy"],v["reverse_kcl"],v["reciprocity"]))
    if not all(map(math.isfinite,diffs+residual)):raise ValueError("nonfinite")
    return dict(board=row["board"],board_sha256=row["files"][l.PCB],job=job,packet=original["packet"],
                solver=l.sha(base.__file__),ordering="COLAMD",calls=len(calls),linear_s=sum(calls),
                original_s=reference["seconds"],trial_s=trial["seconds"],samples=len(a),peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                errors=sum("error" in v for v in a.values()),max_scaled_change=max(diffs),max_residual=max(residual))


if __name__=="__main__":
    row=execute(Path(sys.argv[1]).resolve())
    print(row)
    with open(sys.argv[2],"x",newline="") as stream:
        w=csv.DictWriter(stream,fieldnames=list(row))
        w.writeheader()
        w.writerow(row)

