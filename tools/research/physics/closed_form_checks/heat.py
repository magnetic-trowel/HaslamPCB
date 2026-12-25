# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Track heating: own 2-D cross-section conduction (finite volumes, two-sided film) vs IPC laws; via K/W; fin K0; board film h."""
import numpy as np, math, scipy.sparse as sp, scipy.sparse.linalg as sl
from haslam.physics import width as W, kernels as K
rho=1.72e-8
def xsec(w,t=.035,H=1.6,Wd=100.,h=10.,plane=None,kxy=.8,kz=.3,nz=16,outer=True):
    """K per (W/m) at the track; half model by symmetry"""
    x=np.r_[np.linspace(0,w/2,9),w/2+np.geomspace(.02,Wd/2-w/2,60)] ; dx=np.diff(x); xc=(x[1:]+x[:-1])/2; nx=len(dx); dz=H/nz
    n=nx*nz; I=np.arange(n).reshape(nx,nz); A=sp.lil_matrix((n,n)); b=np.zeros(n)
    kx=np.full((nx,nz),kxy)*dz
    tr=xc<w/2
    kx[tr,0]+=390*t                              # track on top cell row
    if plane is not None: kx[:,min(nz-1,int(plane/dz))]+=390*t
    def add(i,j,g): A[i,i]+=g;A[j,j]+=g;A[i,j]-=g;A[j,i]-=g
    for i in range(nx):
        for j in range(nz):
            if i+1<nx:
                g=1/(dx[i]/2/kx[i,j]+dx[i+1]/2/kx[i+1,j]); add(I[i,j],I[i+1,j],g)
            if j+1<nz: add(I[i,j],I[i,j+1],kz*dx[i]/dz)
        A[I[i,0],I[i,0]]+=1/(1/(h*dx[i]*1e-3)+ (0 if tr[i] else dz/2/(kz*dx[i])))
        A[I[i,-1],I[i,-1]]+=1/(1/(h*dx[i]*1e-3)+dz/2/(kz*dx[i]))
        if tr[i]: b[I[i,0]]+=.5*dx[i]/(w/2)
    T=sl.spsolve(A.tocsc(),b); return T[I[0,0]]      # rise for 1 W/m in the full track (half =.5)
print("rise at given current: own cross-section (h 10 two faces; T-dependent R off) / with plane 0.2 mm below / IPC-2221 / IPC-2152 fit")
for w,I in ((.15,.5),(.25,1),(.5,2),(1,3),(2.5,5),(5,8)):
    q=I*I*rho/(w*.035e-6); r=xsec(w)*q; rp=xsec(w,plane=.2)*q
    i21=W.ipc_rise(I,w,.035,10.,True,'ipc2221'); i52=W.ipc_rise(I,w,.035,10.,True,'ipc2152'); r15=xsec(w,h=15.)*q; rs=xsec(w,Wd=30.)*q
    inn=W.ipc_rise(I,w,.0175,10.,False)
    print(f"w{w} I{I}: own {r:.1f} (h15 {r15:.1f}; 30 mm board {rs:.1f}) plane {rp:.1f} | 2221 {i21:.1f} 2152 {i52:.1f} | inner 2221 (17.5 um) {inn:.1f} vs own at 17.5um {xsec(w,t=.0175)*q*2:.1f}")
print("exponent dT~I^2 (own) vs 2221 I^2.27: factor when the current is 3x the ampacity:",3**(1/.44)/9)
print("via K/W 1.6 mm:"); 
for d,tp in ((.3,.018),(.3,.020),(.3,.025),(.2,.02),(.305,.0175)):
    for conv,A in (("finished hole d (pi t (d+t))",math.pi*tp*(d+tp)),("drill d (pi t (d-t))",math.pi*tp*(d-tp))):
        k=[1.6e-3/(390*A*1e-6)]; print(d,tp,conv,round(k[0],1),end=' ; ')
    print()
from haslam import materials as M; print("code barrel_area", [ (d,round(M.barrel_area_mm2(d),5), round(1.6e-3/390/M.barrel_area_mm2(d)*1e6,1)) for d in (.2,.3,.4)], M.VIA_PLATING_MM)
print("fin K0 point vs axisymmetric own FD: 2 x 35 um copper, 1.6 mm FR4, h10, source disc a=1.5mm top, thickness-resolved")
def axi(a,H=1.6,t=.035,h=10.,R=250.,nz=10,f=(1,1)):
    r=np.r_[np.linspace(0,a,12),a+np.geomspace(.05,R-a,90)]; dr=np.diff(r); rc=(r[1:]+r[:-1])/2; nr=len(rc); dz=H/nz; Ar=math.pi*(r[1:]**2-r[:-1]**2)
    I=np.arange(nr*nz).reshape(nr,nz); A=sp.lil_matrix((nr*nz,)*2); b=np.zeros(nr*nz); kx=np.full((nr,nz),.8)*dz; kx[:,0]+=390*t*f[0]; kx[:,-1]+=390*t*f[1]
    for i in range(nr):
        for j in range(nz):
            if i+1<nr:
                g=2*math.pi*1e-3/( math.log(r[i+1]/max(rc[i],1e-9))/kx[i,j]+math.log(rc[i+1]/r[i+1])/kx[i+1,j]); g=g; A[I[i,j],I[i,j]]+=g;A[I[i+1,j],I[i+1,j]]+=g;A[I[i,j],I[i+1,j]]-=g;A[I[i+1,j],I[i,j]]-=g
            if j+1<nz:
                g=.3*Ar[i]/dz*1e-3; A[I[i,j],I[i,j]]+=g;A[I[i,j+1],I[i,j+1]]+=g;A[I[i,j],I[i,j+1]]-=g;A[I[i,j+1],I[i,j]]-=g
        for j in (0,nz-1): A[I[i,j],I[i,j]]+=h*Ar[i]*1e-6
        if rc[i]<a: b[I[i,0]]+=Ar[i]/(math.pi*a*a)
    T=sl.spsolve(A.tocsc(),b).reshape(nr,nz); return rc,T
for f in ((1,1),(.2,1)):
    rc,T=axi(1.5,f=f); gs,lam=K.fin_params([.035,.035],f,1.6); print("G_s",gs,"lam",lam)
    from scipy.special import k1
    x=1.5/lam; print(" self: fin disc",(1-x*k1(x))/(math.pi*(1.5e-3)**2*20),"own top",T[0,0])
    for r in (3,5,10,20,40,80):
        i=np.argmin(abs(rc-r)); print(f"  r{rc[i]:.1f}: K0 {K.fin_point(rc[i],gs,lam):.2f} own top {T[i,0]:.2f} bottom {T[i,-1]:.2f}  ({100*(K.fin_point(rc[i],gs,lam)/T[i,0]-1):+.0f}%)")
