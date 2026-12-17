# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent ngspice AC circuit for the LM27402 averaged return ratio."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import numpy as np
from real8c import loop,Compensation


def check(L=4.4e-6,rd=.06,C=33e-6,esr=.00152,esl=.325e-9,fs=500e3,network=Compensation()):
    # Lossless matched line implements half-period delay. The source
    # impedance is zero and the far end is matched, so no divider.
    deck = f"""Return ratio
Vs in 0 AC 1
Rt in fb {13600*network.divider_scale}
Rb fb 0 {3000*network.divider_scale}
R3 in lead {network.lead_R}
C3 lead fb {network.lead_C}
C2 fb comp {network.shunt_C}
R2 comp lag {network.series_R}
C1 lag fb {network.series_C}
Gamp pole 0 fb 0 1
Ra pole 0 316.227766016838
Ca pole 0 79.577471545948n
Ebuffer comp 0 pole 0 1
Epwm pwm 0 comp 0 -7
Tdelay pwm 0 sw 0 z0=50 td={.5/fs}
Rmatch sw 0 50
Edrive drive 0 sw 0 1
L1 drive dcr {L}
R1 dcr out {rd}
Rload out 0 2.20448
Resr out a {esr}
Lesl a b {esl}
Cout b 0 {C}
.control
set numdgt=15
ac dec 100 1 {fs/2}
wrdata loop.dat v(out)
quit
.endc
.end
"""
    with TemporaryDirectory() as wd:
        (Path(wd)/'loop.cir').write_text(deck)
        subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','loop.cir'],
                       cwd=wd,check=True,capture_output=True,timeout=30)
        f,x,y = np.loadtxt(Path(wd)/'loop.dat').T
    if len(f)<500 or not np.isfinite([f,x,y]).all():
        raise ValueError('incomplete AC analysis')
    h = loop(f,L,rd,C,esr,esl,fs,network)
    return dict(points=len(f),max_relative=max(abs((x+1j*y)/h-1)))


if __name__=='__main__':
    for scale,fs in [(.8,400e3),(1.,500e3),(1.2,600e3)]:
        print(check(L=4.4e-6*scale,C=33e-6*scale,fs=fs))


def coupled(r,k,larger=False):
    """One physical AC stamp per harmonic. Only share excitation and card values."""
    from real8c import simulate,terminal,Corner,IO,INPUT,OUTPUT
    trace = {}
    card = Corner(nominal_uH=5.6,dcr=.0315) if larger else Corner()
    simulate(r,card,n=512,probe=trace)
    f = k*500000
    def ac(name,x):
        return f'{name} AC {abs(x)} {np.angle(x,deg=True)}'
    deck = ['Nine-port cross-check',ac('Iin 0 bus',trace['feed'][k-1]),
            ac('Vsw drive out',trace['drive'][k-1])]
    src = np.array([1.,0.,1.,1.,1.,1.,0.,0.,0.])
    L = np.array(r['L_H'])+5e-9*np.outer(src,src)
    R = np.array(r['R_ohm'])+.045*np.outer(src,src)
    cap = terminal(r,card)
    for j in range(9):
        start = {0:'bus',8:'drive'}.get(j,'0')
        deck += [f'Vs{j} {start} m{j} 0',f'L{j} m{j} b{j}_0 {L[j,j]}']
        for h in range(j):
            coupling = L[j,h]/np.sqrt(L[j,j]*L[h,h])
            deck.append(f'K{j}_{h} L{j} L{h} {coupling}')
        for h in range(9):
            deck.append(f'H{j}_{h} b{j}_{h} b{j}_{h+1} Vs{h} {R[j,h]}')
        if j==0:
            deck.append('Vret b0_9 0 0')
        elif j==1:
            deck.append('Rpickup b1_9 0 50')
        elif j==8:
            rd = (.0315 if larger else .0285)*(1+.00393*(r['temperature_C']['L1']-25))
            rated,srf,scale = (5.6e-6,25e6,20) if larger else (4.7e-6,26e6,21)
            deck += [f'Rw b8_9 winding {rd+.0285*np.sqrt(k)}',
                     f'Lw winding 0 {rated*(1-IO/scale)}',
                     f'Cw b8_9 0 {1/((2*np.pi*srf)**2*rated)}']
        else:
            part = INPUT if j<6 else OUTPUT
            dest = '0' if j<6 else 'out'
            deck += [f'Re{j} b{j}_9 e{j} {2*part.resistance(f)}',
                     f'Le{j} e{j} c{j} {1.15e-9 if j<6 else .65e-9}',
                     f'Ce{j} c{j} {dest} {cap[j-2]}']
    deck += ['.control','set numdgt=15',f'ac lin 1 {f} {f}',
             'wrdata network.dat v(out) '+' '.join(f'i(vs{j})' for j in range(9)),
             'quit','.endc','.end']
    with TemporaryDirectory() as wd:
        (Path(wd)/'board.cir').write_text('\n'.join(deck)+'\n')
        job = subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','board.cir'],
                             cwd=wd,check=True,capture_output=True,timeout=30)
        if not (Path(wd)/'network.dat').exists():
            raise ArithmeticError(job.stderr.decode()[-500:])
        freq,x,y = np.loadtxt(Path(wd)/'network.dat').reshape(10,3).T
    if not np.all(freq==f) or not np.isfinite([x,y]).all():
        raise ValueError('incomplete network check')
    error = abs(x+1j*y-np.r_[trace['volts'][k-1],trace['amps'][k-1]])
    return dict(harmonic=k,V=error[0],A=max(error[1:]))
