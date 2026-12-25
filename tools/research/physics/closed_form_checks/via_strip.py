# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Via self and image term, plane-pair spreading, and a strip fed by one via (sheet PEEC) against the closed forms."""
import numpy as np, math
from sheet import rect
from haslam.physics import fastloop as FL, kernels as K
MU=.1
def tube(l,r,lo,n=64):
    """ring-averaged self of a thin tube, plus its PEC image (tube [lo,lo+l], image [-lo-l,-lo] same direction), nH"""
    th=(np.arange(n)+.5)*2*np.pi/n; d=2*r*np.sin(th/2)
    s=np.mean([FL.m_par(l,l,0,x) for x in d]); 
    im=np.mean([FL.m_par(l,l,-(2*lo+l),x) for x in d]); return s,im
print("via self + image over the plane it lands on: own tube average vs loop_fast vertical term")
for l,lo in ((.1,0),(.2,0),(.5,0),(1.5,0),(.2,1.3)):
    for r in (.1,.15,.3):
        s,im=tube(l,r,lo); f=FL.loop_fast([],[(0,0,lo,lo+l,r)]); f=FL._vertical_terms([],[(0,0,lo,lo+l,r)]); print(f"l{l} lo{lo} r{r}: tube {s+im:.4f} code {f:.4f} ({100*(f/(s+im)-1):+.1f}%)")
def strip(l,w,h,p,r=None,w_end=None):
    """L of a sheet strip (length l between via centres, extended by w/2 beyond each) over image plane; injection: over a ring r at both via centres (None: uniform across the width at the ends)"""
    ext=w/2 if r else 0; nx=int(round((l+2*ext)/p)); ny=int(round(w/p)); xc=(np.arange(nx)+.5)*p-ext; yc=(np.arange(ny)+.5)*p-w/2
    X,Y=np.meshgrid(xc,yc,indexing='ij'); idx=np.arange(nx*ny).reshape(nx,ny)
    ex=np.c_[idx[:-1].ravel(),idx[1:].ravel()]; ey=np.c_[idx[:,:-1].ravel(),idx[:,1:].ravel()]
    def Mm(px,py):
        dx=np.subtract.outer(px,px); dy=np.subtract.outer(py,py); return MU*(rect(dx,dy,0.,p,p,p,p)-rect(dx,dy,2*h,p,p,p,p))/p**2
    c=X.ravel(),Y.ravel()
    Mx=Mm((c[0][ex[:,0]]+c[0][ex[:,1]])/2,c[1][ex[:,0]]); My=Mm(c[0][ey[:,0]],(c[1][ey[:,0]]+c[1][ey[:,1]])/2)
    n=nx*ny; ne=len(ex)+len(ey); M=np.zeros((ne,ne)); M[:len(ex),:len(ex)]=Mx; M[len(ex):,len(ex):]=My
    A=np.zeros((n,ne)); E=np.r_[ex,ey]; A[E[:,0],np.arange(ne)]=-1; A[E[:,1],np.arange(ne)]=1   # inflow
    b=np.zeros(n)
    if r:
        for x0,sg in ((0,-1),(l,1)):
            d=np.hypot(c[0]-x0,c[1]); m=np.maximum(0,1-np.abs(d-r)/p); b+=sg*m/m.sum()
    else: b[idx[0]]=-1/ny; b[idx[-1]]=1/ny
    Mi=np.linalg.inv(M); S=A@Mi@A.T; S=S[1:,1:]; ph=np.r_[0,np.linalg.solve(S,b[1:])]; i=Mi@A.T@ph
    return i@M@i
print("strip between two vias over a plane (sheet PEEC, current enters at a ring) vs strip_self")
for h in (.1,.2,.5,1.5):
    for w,r in ((.3,.1),(.5,.15),(1.,.15),(2.,.15)):
        for l in (1.,2.,4.):
            if l<w: continue
            p=max(w/12,.04 if l<4 else .06); p=w/round(w/p)
            a=strip(l,w,h,p,r); f=FL.strip_self(l,w,h); print(f"h{h} w{w} l{l}: PEEC {a:.4f} code {f:.4f} ({100*(f/a-1):+.0f}%)",flush=True)
print("plane-pair spreading ln(D/r) vs exact two-electrode acosh(D/2r)")
for D in (.5,.7,1,2,5): print(D,*(f"r{r}: {100*(math.log(D/r)/math.acosh(D/2/r)-1):+.1f}%" for r in (.1,.15,.2)), f"| pad r .3 instead of barrel .15: {100*(max(math.log(D/.3),0.00995)/math.acosh(D/.3)-1):+.0f}%")
