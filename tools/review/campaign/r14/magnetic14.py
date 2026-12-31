# SPDX-License-Identifier: GPL-3.0-or-later
"""Capture the old real magnetic inputs, then replay both versions and a direct oracle.

On the baseline (5571dfa2) set PYTHONPATH to its haslam/src. Pass the
R13 development Flyup portfolio with the original first followed by the
loss, joint and quiet variants. Run capture on a private directory.
On the accelerated release, pass the same directory and the path to the
baseline magnetic.py to time and check. Neither run needs native CAD.
Do not distribute captured current arrays with the public tables.
"""
from argparse import ArgumentParser
from contextlib import redirect_stdout
import csv
from importlib import util
import json
import math
from pathlib import Path
import resource
import sys
from time import process_time

import numpy as np
from scipy.spatial.distance import cdist
from haslam.review import magnetic as fast


def capture(path,portfolio,charge):
    from haslam.review import __main__ as app
    if hasattr(fast,"transfer"):
        raise ValueError("run capture with the original solver")
    solve=fast.solve
    path.mkdir()
    count=0
    def trace(a,b,radius):
        nonlocal count
        value,info=solve(a,b,radius)
        if count<9:
            np.savez(path/f"{count}.npz",x=a[0],u=a[1],y=b[0],v=b[1])
            meta=dict(index=count,same=a is b,radius=radius,value=value,info=info)
            (path/f"{count}.json").write_text(json.dumps(meta,allow_nan=False))
        count+=1
        return value,info
    fast.solve=trace
    try:
        with (path/"full.json").open("x") as f, redirect_stdout(f):
            code=app.main(["--portfolio",str(portfolio),"--tradeoffs","--charge",str(charge),"--refine"])
        if code or count<9:
            raise ValueError("incomplete portfolio")
    finally:
        fast.solve=solve


def baseline(src):
    spec=util.spec_from_file_location("baseline",src)
    m=util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if hasattr(m,"transfer") or not hasattr(fast,"transfer"):
        raise ValueError("expected distinct versions")
    return m


def sample(path,n):
    j=json.loads((path/f"{n}.json").read_bytes())
    with np.load(path/f"{n}.npz",allow_pickle=False) as pack:
        x,u,y,v=(pack[k] for k in "xuyv")
    if j["index"]!=n or j["same"]!=(n%3==0) or j["info"]["method"]!="free-space Ewald":
        raise ValueError("expected a self/full/partial triple at each of three pitches")
    a=x,u
    return a,a if j["same"] else (y,v),j


def oracle(a,b,radius):
    """Direct dot products at original patch centers. Include vertical terms."""
    x,u=a
    y,v=b
    def terms():
        for i in range(0,len(x),256):
            for j in range(0,len(y),2048):
                f,g=slice(i,i+256),slice(j,j+2048)
                d=cdist(x[f],y[g],"sqeuclidean")
                d+=radius*radius
                np.sqrt(d,out=d)
                w=u[f].real@v[g].real.T
                w/=d
                yield np.sum(w)
    return .1*math.fsum(terms())


def run(path,old,direct):
    w=csv.writer(sys.stdout,lineterminator="\n")
    w.writerow("run,mesh,part,variant,cpu,value,abserr,bound,method,highwater".split(","))
    for j in range(2):
        for pitch in (range(3) if j==0 else reversed(range(3))):
            ref=None
            for part in range(3):
                a,b,r=sample(path,3*pitch+part)
                radius=r["radius"]
                pair=[(old,"before"),(fast,"after")]
                for model,name in (pair if (pitch+j+part)%2 else reversed(pair)):
                    t=process_time()
                    corrected=fast.transfer(ref,a,b,radius) if model is fast and part==2 else None
                    value,stamp=corrected or model.solve(a,b,radius)
                    sec=process_time()-t
                    if model is fast and part==1:
                        ref=a,b,radius,value,stamp
                    delta=abs(value-r["value"])
                    w.writerow([j,pitch,part,name,sec,value,delta,stamp["kernel_error_nH"],
                                stamp["method"],resource.getrusage(resource.RUSAGE_SELF).ru_maxrss])
                    if delta>stamp["kernel_error_nH"]+r["info"]["kernel_error_nH"]:
                        raise ValueError("different beyond the combined kernel budgets")
    if not direct:
        return
    with direct.open("x",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow("sample,pairs,oracle_s,truth,orig_err,speed_err,kernel_envelope".split(","))
        for n in range(9):
            a,b,j=sample(path,n)
            t=process_time()
            truth=oracle(a,b,j["radius"])
            dt=process_time()-t
            if n%3==2:
                val,meta=fast.transfer(ref,a,b,j["radius"])
            else:
                val,meta=fast.solve(a,b,j["radius"])
                if n%3==1:
                    ref=a,b,j["radius"],val,meta
            err=abs(val-truth)
            orig=abs(j["value"]-truth)
            w.writerow([n,len(a[0])*len(b[0]),dt,truth,orig,err,meta["kernel_error_nH"]])
            if not (err<=meta["kernel_error_nH"] and orig<=j["info"]["kernel_error_nH"]):
                raise ValueError("outside analytic bound in this regression")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--capture",nargs=2,type=Path,metavar=("PORTFOLIO","CHARGE"))
    mode.add_argument("--before",type=Path)
    p.add_argument("--oracle",type=Path)
    args=p.parse_args()
    if args.capture:
        capture(args.directory,*args.capture)
    else:
        run(args.directory,baseline(args.before),args.oracle)
