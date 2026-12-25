# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Slot / void in the plane under a track: added loop inductance by own sheet PEEC against return_path.slot_l and mu0 l/(2 ln(4l/g))."""
import numpy as np, math, sys
from sheet import rect
from haslam.physics import return_path as RP
from scipy.sparse.linalg import LinearOperator, cg
MU=.1
class Plane:
    def __init__(s,nx,ny,p):
        s.nx,s.ny,s.p=nx,ny,p
        fx,fy=2*nx,2*ny; ix=np.minimum(np.arange(fx),fx-np.arange(fx)); iy=np.minimum(np.arange(fy),fy-np.arange(fy))
        I,J=np.meshgrid(ix*p,iy*p,indexing='ij'); K=MU*rect(I,J,0.,p,p,p,p)/p**2    # nH per bar pair (len p, width p)
        s.K=np.fft.rfft2(K); s.f=(fx,fy)
    def M(s,Jx,Jy):
        def c(J): return np.fft.irfft2(np.fft.rfft2(J,s.f)*s.K,s.f)[:J.shape[0],:J.shape[1]]
        return c(Jx),c(Jy)
def solve(X,Y,p,h,w,slot,a,centre=True):
    """plane X x Y mm, pitch p; track along x of length a centred, height h, width w; slot (len ly along y, width gx) centred at yoff; returns L nH"""
    nx,ny=int(round(X/p)),int(round(Y/p)); P=Plane(nx,ny,p)
    xc=(np.arange(nx)+.5)*p-X/2; yc=(np.arange(ny)+.5)*p-Y/2
    dead=np.zeros((nx,ny),bool)
    if slot:
        l,g,y0=slot; dead=(np.abs(xc)[:,None]<g/2)&(np.abs(yc-y0)[None]<l/2)
    # x bars between nodes (i,j)-(i+1,j)
    ax=~(dead[1:]|dead[:-1]); ay=~(dead[:,1:]|dead[:,:-1])
    # track as x strips, uniform-ish edge-peaked distribution fixed
    m=9; e=(1-np.cos(np.pi*np.arange(m+1)/m))/2*w-w/2; tc=(e[1:]+e[:-1])/2; tw=np.diff(e); 
    # distribution: flat-ish microstrip ~ min energy over image plane is close to 1/sqrt; use that
    q=1/np.sqrt(1-(tc/(w/2)*.98)**2)*tw; q/=q.sum()
    bx=np.zeros((nx-1,ny)); xb=(np.arange(nx-1)+1)*p-X/2
    Tself=0
    for i in range(m):
        bx+=q[i]*MU*rect(xb[:,None],yc[None]-tc[i],h,a,tw[i],p,p)/(tw[i]*p)
        for k in range(m): Tself+=q[i]*q[k]*MU*rect(0,tc[i]-tc[k],0.,a,tw[i],a,tw[k])/(tw[i]*tw[k])
    bx=-bx      # return current flows -x: energy cross term with +J taken along -x
    # particular solution: unit current entering plane at x=+a/2 spread over width w columns, leaving at -a/2, detouring round the slot
    i0=np.argmin(np.abs(xc+a/2)); i1=np.argmin(np.abs(xc-a/2)); js=np.where(np.abs(yc)<=max(w/2,p*.51))[0]
    Jx=np.zeros((nx-1,ny)); Jy=np.zeros((nx,ny-1))     # J measured along +x for a current of -x return => use sign s.t. return positive = -x; define R=J(-x)
    jd=(np.where(yc>slot[2]+slot[0]/2)[0][0]) if slot else None
    for j in js:
        c=1/len(js)
        if not slot: Jx[i0:i1,j]+=c; continue
        im0=np.where(xc<-slot[1]/2-p)[0][-1]; im1=np.where(xc>slot[1]/2+p)[0][0]
        Jx[i0:im0,j]+=c; Jy[im0,j:jd]+=c; Jx[im0:im1,jd]+=c; Jy[im1,j:jd]-=c; Jx[im1:i1,j]+=c
    # loops: plaquette (i,j): psi; slot plaquettes touching dead bars tied
    act=np.ones((nx-1,ny-1),bool)
    tie=np.zeros_like(act)
    if slot:
        bad=np.zeros_like(act)
        bad|=~ax[:,:-1]|~ax[:,1:]|~ay[:-1,:]|~ay[1:,:]; tie=bad
    def B(psi):
        x=np.zeros((nx-1,ny)); y=np.zeros((nx,ny-1)); x[:,:-1]+=psi; x[:,1:]-=psi; y[1:,:]+=psi; y[:-1,:]-=psi; return x,y
    def BT(x,y): return x[:,:-1]-x[:,1:]+y[1:,:]-y[:-1,:]
    nt=tie.sum(); free=~tie; n=free.sum()+(1 if nt else 0)
    def up(v):
        s=np.zeros(act.shape); s[free]=v[:free.sum()]
        if nt: s[tie]=v[-1]
        return s
    def dn(s):
        return np.r_[s[free],s[tie].sum()] if nt else s[free]
    def A(v): return dn(BT(*P.M(*B(up(v)))))
    V0=P.M(Jx,Jy); rhs=-dn(BT(V0[0]+bx,V0[1]))
    d=np.ones(n); 
    if nt: d[-1]=1/math.sqrt(nt)*0+1/nt
    v,info=cg(LinearOperator((n,n),A),rhs,rtol=1e-7,maxiter=4000,M=LinearOperator((n,n),lambda z:z*d))
    x,y=B(up(v)); x+=Jx; y+=Jy; Vx,Vy=P.M(x,y)
    return Tself+float((x*Vx).sum()+(y*Vy).sum()+2*(x*bx).sum()), info
if __name__=='__main__':
    print("no slot check: L/len by difference (a=16 vs 8), h.2 w.4, p.2:",)
    p=.2
    L1,_=solve(30,20,p,.2,.4,None,8); L2,_=solve(30,20,p,.2,.4,None,16); 
    from haslam.physics import kernels as K
    print((L2-L1)/8, "HJ", K.lprime_hj(.4,.2))
    for h,w in ((.2,.4),(.1,.2),(1.5,.4)):
      for l,g in ((2,.4),(5,.4),(5,1.2),(10,.4),(10,1.2),(16,.4),(16,2.)):
        for y0 in ((0,l/2*.6) if l>=5 else (0,)):
            p=.2
            a=20; a0,_=solve(40,30,p,h,w,None,a); a1,_=solve(40,30,p,h,w,(l+1e-6,g+1e-6,y0),a)
            d=a1-a0; dl,dr=l/2+y0,l/2-y0; f=RP.slot_l(dl,dr,4.5)*1e9; lp=RP.lprime(w,h)*1e6*max(g-0*w,0)
            fe=.4*math.pi*l/(2*math.log(4*l/g))
            print(f"h{h} w{w} slot {l}x{g} off {y0:.1f}: PEEC +{d:.3f} nH | code slot_l {f:.3f} +lp*g {f+lp:.3f} ({100*((f+lp)/d-1):+.0f}%) | mu0 l/2ln(4l/g) {fe:.3f} ({100*(fe/d-1):+.0f}%)",flush=True)
