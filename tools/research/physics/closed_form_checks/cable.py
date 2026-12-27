# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cable common mode: Ott formula and its cap, and Z_cm = 150 ohm, against a thin wire with a standing-wave current."""
import numpy as np, math
from haslam.physics import criteria as CR
eta=376.73;c=299792458.
def E_sin(l,f,r=10.,arrange='dipole'):
    """max over angle of |E| at r (free space) x2 ground, per A of the LARGEST current: centre-fed straight wire, sinusoidal current, length l total"""
    k=2*math.pi*f/c; th=np.linspace(1e-3,math.pi/2,400); H=l/2; kh=k*H
    z=np.linspace(-H,H,2001); I=np.sin(k*(H-abs(z))); I/=abs(I).max()
    feed=abs(math.sin(kh))/ (1 if kh>math.pi/2 else math.sin(kh)); 
    F=[abs(np.trapezoid(I*np.exp(1j*k*z*math.cos(t)),z))*math.sin(t) for t in th]
    return 2*eta*k/(4*math.pi*r)*max(F), feed
print("cable_e vs straight wire with standing-wave current (free ends), per A of peak current: cable 1 m")
for f in (30e6,50e6,95e6,100e6,150e6,200e6,230e6,400e6,1e9):
    e,_=E_sin(1.,f); u=2*eta*2*math.pi*f/c*1./(4*math.pi*10)     # uniform-current short dipole
    print(f"{f/1e6:.0f} MHz: code {CR.cable_e(f,1.):.2f}  uniform-current short dipole {u:.2f}  sinusoidal current {e:.2f}  code/true {20*math.log10(CR.cable_e(f,1.)/e):+.1f} dB")
print("cable as one arm, board (0.1 m) as the other: current max at ... total l=1.1 off-centre feed; use max current on wire as above with l=1.1", [round(20*math.log10(CR.cable_e(f,1.)/E_sin(1.1,f)[0]),1) for f in (30e6,100e6,136e6,230e6)])
print("cable lengths 0.3,2 m:", [(l,int(f/1e6),round(20*math.log10(CR.cable_e(f,1.,l)/E_sin(l,f)[0]),1)) for l in (.3,2.,3.) for f in (30e6,100e6,230e6)])
print("limits: i_lim uA at 30,100,230 MHz",[round(CR.cable_i_lim(f)*1e6,2) for f in (30e6,95e6,100e6,230e6)], "Ott const check 2*mu0/(2)*... =",2*eta/(2*c), "exact vs 1.257e-6")
print("Z_cm: thin-wire dipole input |Z| (induced EMF, a=1.5 mm) total length 1.1 m centre fed vs 150")
from scipy.special import sici
def Z(l,f,a=1.5e-3):
    k=2*math.pi*f/c; kl=k*l; g=.5772156649; S=lambda x:sici(x)[0]; C=lambda x:sici(x)[1]
    Rm=eta/(2*math.pi)*(g+math.log(kl)-C(kl)+.5*math.sin(kl)*(S(2*kl)-2*S(kl))+.5*math.cos(kl)*(g+math.log(kl/2)+C(2*kl)-2*C(kl)))
    Xm=eta/(4*math.pi)*(2*S(kl)+math.cos(kl)*(2*S(kl)-S(2*kl))-math.sin(kl)*(2*C(kl)-C(2*kl)-C(2*k*a*a/l)))
    s=math.sin(kl/2)**2; return Rm/s,Xm/s
for f in (30e6,60e6,100e6,130e6,136e6,150e6,180e6,230e6):
    R,X=Z(1.1,f); print(int(f/1e6),"R %.0f X %.0f |Z| %.0f  150/|Z| %.2f"%(R,X,math.hypot(R,X),150/math.hypot(R,X)))
print("trapezoid envelope vs exact harmonics: worst ratio", )
from haslam.physics import kernels as K
w=[];T=1000.
for d in (.1,.275,.5):
  for tr in (1,5,20):
    for n in range(1,400):
        ex=2*d*abs(np.sinc(n*d)*np.sinc(n*tr/T)); en=K.trapezoid_envelope(1.,n/T,T,tr,d); w.append(en/ex if ex>1e-12 else 99); assert en>=ex*(1-1e-9) or print("below",d,tr,n,en/ex)
print("min envelope/exact",min(w))
