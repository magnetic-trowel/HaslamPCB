# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Target impedance |Z|<=Zt for f<=fh: what voltage follows? Random VRM + 3 capacitor stages, each scaled so max|Z|=Zt=1 up to fh.
Method: Z(s) as rational function, ramp-step (rise 0.35/fh) response by residues; worst case over |i|<=1/2 pp toggling by integral of |h|."""
import numpy as np
rng=np.random.default_rng(1); P=np.polynomial.polynomial
def run(kind):
    fh=1e8; out=[]
    while len(out)<400:
        n=3
        fz=10**np.sort(rng.uniform(4,8,n))       # series resonance of each stage
        z0=10**rng.uniform(-.7,.5,n); R=z0*10**rng.uniform(-1.3,0.3,n)
        w=2*np.pi*fz; L=z0/w; C=1/(z0*w)
        Lv=10**rng.uniform(-9,-5); Rv=10**rng.uniform(-3,-.3)
        # Y = sum sC/(s2LC+sRC+1) + 1/(sLv+Rv)
        num=np.array([1.]); den=np.array([Rv,Lv])
        for i in range(n):
            d=np.array([1,R[i]*C[i],L[i]*C[i]]); m=np.array([0,C[i]])
            num=P.polyadd(P.polymul(num,d),P.polymul(m,den)); den=P.polymul(den,d)
        Zf=lambda s:P.polyval(s,den)/P.polyval(s,num)
        f=np.logspace(2,8,1500); z=np.abs(Zf(2j*np.pi*f)); zm=z.max()
        if kind=="flat" and z[f>1e5].min()/zm<0.2: continue
        # poles; Z = Linf*s + R0 + sum r/(s-p): Linf = series of all L in parallel
        p=P.polyroots(num); 
        q,rem=P.polydiv(den,num)
        dn=P.polyder(num); r=P.polyval(p,rem)/P.polyval(p,dn)
        q=np.r_[q,0,0]; Li,R0=q[1],q[0]
        if (p.real>0).any(): continue
        tr=.35/fh
        t=np.r_[np.linspace(0,tr,60),tr+np.logspace(-11,np.log10(12/np.abs(p.real).min()),6000)]
        def step_ramp(t):   # integral of ramp-step: v = 1/tr*(G(t)-G(t-tr)), G=int of step response of residues part
            G=lambda x:np.where(x>0,sum((rr/pp)*((np.exp(pp*np.maximum(x,0))-1)/pp-np.maximum(x,0)) for rr,pp in zip(r,p)).real,0)
            i=np.clip(t/tr,0,1); return Li*(t<=tr)/tr+R0*i+(G(t)-G(t-tr))/tr
        v=np.abs(step_ramp(t)).max()/zm
        # toggling worst case (full swing 0..1 A): deviation from mean => max(int h+, int h-) of the residue part + R0
        tt=np.logspace(-12,np.log10(20/np.abs(p.real).min()),40000); h=sum(rr*np.exp(pp*tt) for rr,pp in zip(r,p)).real
        pos=np.trapezoid(np.maximum(h,0),tt); neg=np.trapezoid(np.maximum(-h,0),tt)
        out.append((v,(R0+max(pos,neg)+min(pos,neg))/zm))
    a=np.array(out); print(kind,"step/ (Zt*I): median %.2f p90 %.2f max %.2f | worst toggling pattern pk-pk/(Zt*I): median %.2f p90 %.2f max %.2f"%(*np.percentile(a[:,0],[50,90,100]),*np.percentile(a[:,1],[50,90,100])))
run("any"); run("flat")
