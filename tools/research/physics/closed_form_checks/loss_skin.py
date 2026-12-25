# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dielectric and conductor loss of 50 ohm microstrip at 2.44 GHz (boundary elements); slab skin factor against 2-D filaments."""
import numpy as np, math
from haslam.em import skin
from haslam.physics import kernels as K, priors as PR
from line2d import panels, lnint, cmat
C0=299792458.; mu=4e-7*math.pi; sig=5.8e7
def Rhf(w,h,t,f):
    """HF ohm/m from surface charge ~ surface current (PEC limit), trace + plane"""
    P=panels(0,w,h,t,120,40); M=P.mean(1); Q=P.copy(); Q[...,1]*=-1; G=-lnint(M,P[:,0],P[:,1])+lnint(M,Q[:,0],Q[:,1])
    q=np.linalg.solve(G,np.ones(len(P))); I=q.sum(); l=np.hypot(*(P[:,1]-P[:,0]).T); Rs=math.sqrt(math.pi*f*mu/sig)
    tr=(q**2/l).sum()/I**2
    x=np.linspace(-40*h-w,40*h+w,20001); H=(q[None]*(1/math.pi)*M[:,1]/((x[:,None]-M[:,0])**2+M[:,1]**2)).sum(1)/I
    return 1e3*Rs*tr,1e3*Rs*np.trapezoid(H**2,x)
print("microstrip loss at 2.44 GHz, er 4.4 tand .02, smooth copper; dB/mm: dielectric exact fill, simple pi f sqrt(ee) tand/c, conductor, total (total with x1.6 rough)")
f=2.44e9
for h in (.1,.2,.36,1.5):
    ws=np.geomspace(.3,3,60)*h*1.9/1; z=[1/(C0*math.sqrt(cmat([(0,w,h,.035)],h,1.)[0,0]*cmat([(0,w,h,.035)],h,4.4)[0,0])) for w in ws]; w=np.interp(-50,-np.array(z),ws)
    ca=cmat([(0,w,h,.035)],h,1.)[0,0];ce=cmat([(0,w,h,.035)],h,4.4)[0,0]; d=1e-3; dC=(cmat([(0,w,h,.035)],h,4.4*(1+d))[0,0]-ce)/d   # dC/dln er
    ee=ce/ca; ad=math.pi*f*math.sqrt(ee)/C0*(dC/ce)*.02*8.686e-3; asim=math.pi*f*math.sqrt(ee)/C0*.02*8.686e-3
    a,b=Rhf(w,h,.035,f); ac=(a+b)/100*8.686e-3
    print(f"h{h} w50 {w:.3f} ee {ee:.2f}: diel {ad:.4f} simple {asim:.4f} ({100*(asim/ad-1):+.0f}%) cond {ac:.4f} (plane share {b/(a+b):.2f}) total {ad+ac:.4f}; rough {ad+1.6*ac:.4f}  code {PR.WORLD['feed_alpha_db_mm']}")
print("HF limit of R/Rdc at 100 MHz from surface charge (trace only) vs slab:",[(h,w,round(Rhf(w,h,.035,1e8)[0]*sig*w*.035e-6,2)) for h,w in ((.1,.2),(.2,.5),(.2,3.),(1.5,.5),(1.5,3.))],"slab",round(skin.slab(1e8,35e-6),2))
print("effect on line: total dB/mm at 5.5 GHz h.2 w.353 scaled")
