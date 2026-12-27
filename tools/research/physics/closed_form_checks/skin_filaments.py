# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""R of a track over a perfect plane: 2-D filaments against the slab factor F alone and against the field evaluators' form, two filaments per 0.25 mm column times F / F_2 (haslam.em.skin)."""
import math, sys
import numpy as np
from haslam.em import skin
MU0=4e-7*math.pi; SIG=skin.SIGMA_CU; T=.035
def ref(w,h,f,nw=56,nt=20,pitch=.25,nsub=2):
    g=lambda n,L:(1-np.cos(np.pi*np.arange(n+1)/n))/2*L
    k=max(1,round(w/pitch))
    # fine edges include the coarse column edges
    m=max(6,int(nw/k)); m+=m%2
    ex=np.unique(np.concatenate([[0]]+[j*w/k+(g(m,w/k) if k==1 else np.arange(m+1)/m*w/k) for j in range(k)]).round(12))
    if k>1: ex=np.unique(np.concatenate([ex,g(24,w/k)[:8],w-g(24,w/k)[:8]]).round(12))
    ez=g(nt,T)
    x=(ex[1:]+ex[:-1])/2; z=(ez[1:]+ez[:-1])/2; dx=np.diff(ex); dz=np.diff(ez)
    X,Z=np.meshgrid(x,z); A=np.outer(dz,dx).ravel(); X=X.ravel(); Z=Z.ravel()+h
    D=np.hypot(X[:,None]-X[None],Z[:,None]-Z[None]); DX,DZ=np.meshgrid(dx,dz)
    np.fill_diagonal(D,.2235*(DX+DZ).ravel())
    Di=np.hypot(X[:,None]-X[None],Z[:,None]+Z[None])
    L=MU0/(2*math.pi)*np.log(Di/D); R=1/(SIG*A*1e-6)
    def solve(R,L):
        y=np.linalg.solve(np.diag(R)+2j*math.pi*f*L,np.ones(len(R))); y/=y.sum(); return (R*abs(y)**2).sum(), y
    rdc=1/(SIG*w*T*1e-6)
    fine,_=solve(R,L)
    col=np.minimum((X/(w/k)).astype(int),k-1); row=np.minimum(((Z-h)/(T/nsub)).astype(int),nsub-1); c=col*nsub+row
    P=np.zeros((len(A),k*nsub)); P[np.arange(len(A)),c]=A; Ac=P.sum(0); P/=Ac
    r0,_=solve(1/(SIG*Ac*1e-6),P.T@L@P)
    kf=skin.correction(f,T*1e-3,nsub)
    r1,_=solve(kf/(SIG*Ac*1e-6),P.T@L@P)
    return fine/rdc, r0/rdc, r1/rdc, skin.slab(f,T*1e-3)
if __name__=='__main__':
    print("R/Rdc: fine 2-D | nsub2 | nsub2 x F/F2 (evaluator) | slab F ;  error of evaluator form")
    for h in (.1,.2,1.5):
        for w in (.15,.2,.25,.5,1.,3.):
            print(f"h{h} w{w}: "+"  ".join(f"{f/1e6:.0f}MHz {a:.2f} {b:.2f} {c:.2f} {s:.2f} {100*(c/a-1):+.0f}%" for f in (1e7,3e7,1e8,2e8) for a,b,c,s in [ref(w,h,f)]))
    print("grid check",ref(.2,.1,1e8),ref(.2,.1,1e8,90,30),ref(.2,.1,2e8),ref(.2,.1,2e8,90,30))
