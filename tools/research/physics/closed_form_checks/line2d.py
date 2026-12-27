# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Own 2-D boundary-element line constants (rectangular conductors, thickness t, over a plane, slab eps) vs the closed forms."""
import numpy as np, math
from haslam.physics import kernels as K, return_path as RP
E0=8.8541878e-12; C0=299792458.
def panels(x0,w,h,t,n=60,m=16):
    g=lambda n:(1-np.cos(np.pi*np.arange(n+1)/n))/2
    P=[]
    a=x0-w/2+w*g(n)
    for z in ((h,h+t) if t>0 else (h,)):
        P+= [((a[i],z),(a[i+1],z)) for i in range(n)]
    if t>0:
        b=h+t*g(m)
        for x in (x0-w/2,x0+w/2): P+=[((x,b[i]),(x,b[i+1])) for i in range(m)]
    return np.array(P)
def lnint(P,Q0,Q1):
    """integral of ln|P-Q| over segment Q / length"""
    d=Q1-Q0; L=np.hypot(d[:,0],d[:,1]); u=d/L[:,None]
    r=P[:,None,:]-Q0[None]; s=(r*u[None]).sum(-1); p=np.abs(r[...,0]*u[None,:,1]-r[...,1]*u[None,:,0])
    def F(a): 
        r2=np.maximum(a*a+p*p,1e-300); return .5*a*np.log(r2)-a+p*np.arctan2(a,np.maximum(p,1e-300))
    return (F(s)-F(s-L))/L
def cmat(conds,h,er=1.):
    P=np.concatenate([panels(*c) for c in conds]); own=np.concatenate([[k]*len(panels(*c)) for k,c in enumerate(conds)])
    M=P.mean(1); k=(er-1)/(er+1)
    def im(s): Q=P.copy(); Q[...,1]=-Q[...,1]+s; return lnint(M,Q[:,0],Q[:,1])
    G=-lnint(M,P[:,0],P[:,1])
    if k==0: G+=im(0.)
    else:
        G+=k*im(2*h)
        for n in range(1,60): G+=(1-k*k)*(-k)**(n-1)*im(2*h-2*n*h)
    G/=2*np.pi*E0
    n=len(conds); C=np.zeros((n,n))
    for j in range(n): 
        q=np.linalg.solve(G,(own==j)*1.)
        for i in range(n): C[i,j]=q[own==i].sum()
    return C            # F/m
if __name__=='__main__':
    print("L' nH/mm: BEM t=0, BEM t=35um, HJ err% vs t=0, vs t=35; Wheeler (return_path.lprime) err% vs t=35")
    for h in (.1,.2,.5,1.5):
        for w in (.1,.15,.25,.5,1,3,10):
            L=[1/(C0**2*cmat([(0,w,h,t)],h)[0,0])*1e6 for t in (0,.035)]
            a=K.lprime_hj(w,h); b=RP.lprime(w,h)*1e6
            print(f"h{h:4} w{w:5} {L[0]:.4f} {L[1]:.4f} HJ {100*(a/L[0]-1):+6.2f} {100*(a/L[1]-1):+6.2f}  Wh {100*(b/L[1]-1):+6.2f}")
    print("C' pF/mm er 4.4: BEM t0,t35, HJ err% each")
    for h in (.1,.2,.5,1.5):
        for w in (.1,.15,.25,.5,1,3):
            c=[cmat([(0,w,h,t)],h,4.4)[0,0]*1e9 for t in (0,.035)]; a=K.cprime_hj(w,h,4.4)
            print(f"h{h:4} w{w:5} {c[0]:.4f} {c[1]:.4f}  {100*(a/c[0]-1):+6.2f} {100*(a/c[1]-1):+6.2f}")
