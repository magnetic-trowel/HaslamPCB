# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent check of the signed proposal integral on routed boards."""
import math
from pathlib import Path
import json
import numpy as np
from scipy.integrate import quad
from haslam.stage import cancellation,dispatch


def reference(source,victim):
    # Integrate the first line analytically. Only an outer adaptive scalar
    # quadrature remains. This shares no quadrature nodes with the screen.
    terms=[]
    for a,b in zip(source,np.roll(source,-1,axis=0)):
        length=math.dist(a,b)
        if not length:
            continue
        axis=(b-a)/length
        for c,d in zip(victim,np.roll(victim,-1,axis=0)):
            step=d-c
            scale=float(axis @ step)
            if not scale:
                continue
            def integrand(t):
                r=c+t*step-a
                s=float(axis @ r)
                h=math.sqrt(sum(x*x for x in r-s*axis))
                return math.asinh(s/h)+math.asinh((length-s)/h)
            value,error=quad(integrand,0.,1.,epsabs=1e-11,epsrel=1e-11,limit=200)
            if error>1e-9*max(abs(value),1):
                raise ArithmeticError("unresolved reference integral")
            terms.append(.1*scale*value)
    return math.fsum(terms),math.fsum(abs(v) for v in terms)


def check(folder):
    original=cancellation.mutual
    data=[]
    def probe(a,b,n):
        out=original(a,b,n)
        exact=reference(a,b)
        data.append((n,abs(out[0]-exact[0]),abs(out[1]-exact[1])))
        return out
    cancellation.mutual=probe
    try:
        for mode in ("shield","balance"):
            for file in folder.glob("*/*-"+mode+"*.audit.json"):
                parent=json.loads(file.read_text())["parent"]
                board=dispatch.load(file.parent/(parent+".kicad_pcb"))
                _,proposal=cancellation.proposals(board,dispatch.recognize(board),mode)
                prior=json.loads(file.read_text())["cancellation"]
                print(file.name,"matches archived offsets", [r["offset_mm"] for r in prior]==
                      [r["offset_mm"] for r in proposal])
    finally:
        cancellation.mutual=original
    if not data:
        raise ValueError("no cancellation trials")
    for n in sorted({r[0] for r in data}):
        errors=np.asarray([r[1:] for r in data if r[0]==n])
        print(n,len(errors),"absolute nH median, max",np.median(errors,axis=0),errors.max(axis=0))


if __name__=="__main__":
    import sys
    check(Path(sys.argv[1]))
