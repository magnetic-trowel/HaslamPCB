# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate sensitivity for an exhausted LU solve. Reuse the full frozen FV assembly.

The ordinary and symmetric sparse solves receive identical matrices and loads on
three controls. This program never edits or replaces a primary receipt.
"""
from __future__ import annotations
import argparse
import hashlib
import math
import os
from pathlib import Path
import resource
import time
from types import FunctionType, SimpleNamespace
import numpy as np
from scipy.sparse import linalg
import gates12 as g
from gates12 import d, l, i, plain

CONTROLS = ("filter", "bridge", "pump")
TARGET = "transceiver"


def local(fn, **changes):
    return FunctionType(fn.__code__, dict(fn.__globals__, **changes), fn.__name__, fn.__defaults__, fn.__closure__)


def key(system, load):
    digest=hashlib.sha256()
    for x in (system.shape, system.indptr, system.indices, system.data, load):
        q=np.asarray(x)
        digest.update(str((q.shape,q.dtype)).encode())
        digest.update(q.tobytes())
    return digest.hexdigest()


def physical(root, folder, out, name):
    start=time.perf_counter();cpu=time.process_time()
    plan=g.pin(folder)
    assert name in CONTROLS+(TARGET,)
    if name==TARGET:
        for n in CONTROLS:
            chk=g.readpacket(out/(n+".json"))
            assert chk["program"]==l.sha(__file__) and chk["control"] and chk["verified"]
            assert chk["fv"]==plan["dc"] and chk["manifest"]==l.sha(root/"manifest.json")
            assert chk["board"]==n
    jobs={rec["job"]:(q,rec) for q,rec in g.frozen(root,root/"audit.json")
          if rec["arm"]=="human" and q["board"]==name}
    assert len(jobs)==1
    job,(row,rec)=next(iter(jobs.items()))
    gate,saved=g.entry(root,plan,row,rec)
    assert saved and gate["submitted_clean"]
    src,board,fills=saved
    cfg=i.inputs(row["data"],board)
    assert l.sha(src)==plan["boards"][name]["human"][l.PCB]
    control=name!=TARGET
    archive=g.readpacket(root/job/"submitted_dc.json") if control else None
    if control:
        assert archive["dc"]["complete"] and archive["program"]==l.sha(g.__file__)
        assert archive["dc_code"]==plan["dc"] and archive["job"]==job
    logs=[]
    def direct(A,rhs,permc_spec):
        t=time.perf_counter()
        assert permc_spec=="MMD_AT_PLUS_A" and A.format=="csc" and A.shape[0]==len(rhs)
        stamp=key(A,rhs)
        assert not (A-A.T).nnz
        assert (A.diagonal()>0).all() and np.isfinite(A.data).all()
        r=dict(sha256=stamp,n=int(A.shape[0]),nnz=int(A.nnz))
        print(name,len(logs),r["n"],r["nnz"],stamp[:12],flush=True)
        if control:
            ref=linalg.spsolve(A.copy(),rhs.copy(),permc_spec=permc_spec)
            check=key(A,rhs)
            assert check==stamp
        lu=linalg.splu(A.copy(),permc_spec=permc_spec,diag_pivot_thresh=0.,
                       options={"SymmetricMode":True})
        assert np.array_equal(lu.perm_r,lu.perm_c) and np.all(lu.U.diagonal()>0)
        x=lu.solve(rhs.copy())
        assert key(A,rhs)==stamp
        r.update(factor_nnz=lu.nnz,relative_residual=float(np.linalg.norm(A@x-rhs)/np.linalg.norm(rhs)))
        assert np.isfinite(x).all() and r["relative_residual"]<1e-7
        if control:
            r["relative_solution_delta"]=float(np.max(np.abs(x-ref))/np.max(np.abs(ref)))
            assert r["relative_solution_delta"]<1e-7
        r["seconds"]=time.perf_counter()-t
        logs.append(r)
        return x
    # Copy only the dispatch bindings. Every coefficient and electrode comes
    # from the same frozen net, rail, geometry, phase and load routines.
    vol=local(d.fv8._voltage,linalg=SimpleNamespace(spsolve=direct))
    solve=local(d.fv8.solve,_voltage=vol)
    solve.__kwdefaults__=d.fv8.solve.__kwdefaults__
    sweep=local(d._sweep,fv8=SimpleNamespace(**dict(vars(d.fv8),solve=solve)))
    compare=local(d.dc_study,_sweep=sweep)
    result=plain(compare(board,fills,cfg))
    assert logs and result["pitches_mm"]==plan["boards"][name]["geometry"]["reference_mm"]
    assert result["complete"]
    difference=[];energy=[];kcl=[];reciprocity=[]
    for group in ("rails","overlay_rails"):
        for net,a in result.get(group,{}).items():
            for pos,obs in enumerate(a["samples"]):
                energy.append(obs["energy_relative"])
                kcl.append(obs["kcl_relative"])
                for s in obs["sense"].values():
                    energy.append(s["reverse_energy"])
                    kcl.append(s["reverse_kcl"])
                    reciprocity.append(s["reciprocity"])
                if control:
                    old=archive["dc"][group][net]
                    assert old["injection_A"]==a["injection_A"]
                    z=old["samples"][pos]
                    for k in ("phase","pitch_mm","contact","nodes","edges"):
                        assert z[k]==obs[k]
                    for k in ("loss_W","drop_V"):
                        difference.append(abs(z[k]-obs[k])/abs(z[k]))
                    assert set(z["port_V"])==set(obs["port_V"])
                    for k,v in obs["port_V"].items():
                        difference.append(abs(z["port_V"][k]-v)/abs(z["drop_V"]))
    assert max(energy+kcl+reciprocity+difference)<1e-7
    report=plain(dict(program=l.sha(__file__),fv=plan["dc"],manifest=l.sha(root/"manifest.json"),
        primary_credit=False,control=control,board=name,job=job,verified=True,
        max_relative_energy=max(energy),max_kcl=max(kcl),max_reciprocity=max(reciprocity,default=None),
        max_direct_delta=max((r["relative_solution_delta"]for r in logs if control),default=None),
        max_residual=max(r["relative_residual"] for r in logs),max_replay_delta=max(difference,default=None),
        calls=logs,cpu_s=time.process_time()-cpu,elapsed_s=time.perf_counter()-start,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,dc=result))
    out.mkdir(exist_ok=True,parents=True)
    g.save(out/(name+".json"),report)
    print(name,"verified",len(logs),"calls",report["max_residual"],report["max_replay_delta"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("root","folder","out"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("name",choices=CONTROLS+(TARGET,))
    physical(**vars(parser.parse_args()))
