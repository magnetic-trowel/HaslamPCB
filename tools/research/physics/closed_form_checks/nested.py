# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Second method for loop L: a closed strip loop as N nested filament loops (offset polygons, mitred corners) in parallel, PEC image plane,
high-frequency limit (min magnetic energy at fixed total current). Neumann integrals: inner closed form, outer composite Gauss."""
import numpy as np, math
xg,wg=np.polynomial.legendre.leggauss(8)
# graded outer panels towards both ends (corners touch there)
g=np.array([0,.01,.05,.2,.5,.8,.95,.99,1.]); T=np.concatenate([(a+(b-a)*(xg+1)/2) for a,b in zip(g[:-1],g[1:])]); W=np.concatenate([(b-a)*wg/2 for a,b in zip(g[:-1],g[1:])])
def neu(P0,P1,Q0,Q1,rho):
    """0.1 * dot * int int 1/sqrt(r^2+rho^2), arrays (n,3) vs (m,3) -> (n,m); rho (n,m) or scalar regulariser"""
    dp=P1-P0; dq=Q1-Q0; lq=np.linalg.norm(dq,axis=1); uq=dq/lq[:,None]
    X=P0[:,None,:]+T[None,:,None]*dp[:,None,:]               # n,k,3
    r=X[:,:,None,:]-Q0[None,None]                             # n,k,m,3
    s=(r*uq[None,None]).sum(-1); d2=(r**2).sum(-1)-s*s
    d=np.sqrt(np.maximum(d2,0)+np.asarray(rho)[...,None,:]**2 if np.ndim(rho) else np.maximum(d2,0)+rho**2)
    I=np.arcsinh(s/d)+np.arcsinh((lq-s)/d)
    return .1*(dp@uq.T)*np.einsum('k,nkm->nm',W,I)
def offset(P,o):
    n=len(P); out=[]
    A=.5*sum(P[i][0]*P[(i+1)%n][1]-P[(i+1)%n][0]*P[i][1] for i in range(n)); sg=1 if A>0 else -1
    for i in range(n):
        a=P[i]-P[i-1]; b=P[(i+1)%n]-P[i]; a=a/np.hypot(*a); b=b/np.hypot(*b)
        na=np.array([a[1],-a[0]])*sg; nb=np.array([b[1],-b[0]])*sg   # outward
        m=(na+nb)/(1+na@nb); out.append(P[i]+o*m)
    return np.array(out)
def loop(P,w,h,N=16,t=0.,plane=True,uniform=False):
    P=np.array(P,float); e=(1-np.cos(np.pi*np.arange(N+1)/N))/2 if not uniform else np.arange(N+1)/N
    c=(e[1:]+e[:-1])/2*w-w/2; dw=np.diff(e)*w
    zs=[h] if t==0 else [h+t*.0,h+t]                # two skins for a thick strip
    F=[];S0=[];S1=[];gm=[];own=[]
    k=0
    for z in zs:
        for o,d in zip(c,dw):
            q=offset(P,o); q3=np.c_[q,np.full(len(q),z)]
            S0.append(q3); S1.append(np.roll(q3,-1,0)); own+= [k]*len(q); gm+=[d*.2235]*len(q); k+=1
    if t>0:                                           # side skins
        for o in (-w/2,w/2):
            for zz in (h+t*.2,h+t*.5,h+t*.8):
                q=offset(P,o); q3=np.c_[q,np.full(len(q),zz)]; S0.append(q3);S1.append(np.roll(q3,-1,0)); own+=[k]*len(q); gm+=[t*.3*.2235]*len(q); k+=1
    S0=np.concatenate(S0);S1=np.concatenate(S1);own=np.array(own);gm=np.array(gm)
    n=len(own); rho=np.where(own[:,None]==own[None],np.sqrt(gm[:,None]*gm[None]),1e-9)
    M=neu(S0,S1,S0,S1,rho); M=(M+M.T)/2
    if plane:
        f=np.array([1,1,-1.]); m=-neu(S0,S1,S0*f,S1*f,1e-9); M+=(m+m.T)/2
    K=np.zeros((k,k)); np.add.at(K,(own[:,None],own[None]),M)
    x=np.linalg.solve(K,np.ones(k)); return 1/x.sum()
