# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Series inductance of a capacitor record from its own 0 V impedance and ESR curves.

Im Z = wL - 1/(wC), so Im Z/w is not the inductance: just above resonance most of wL is still cancelled by 1/(wC).
`put(params, curves)` writes esl_nH and, when 100 MHz lies above twice the resonance, esl_100MHz_nH.

Ceramic: C is what the curve gives below resonance, 0.2 to 0.5 times the self-resonant frequency (SRF); L is the median over
the curve points from 1.2 to 2 times the SRF. L of a multilayer part falls with frequency (the current crowds towards the lands),
therefore the second value at 100 MHz.
Polarized (tantalum, polymer): C falls with frequency along the resistive pores and L is constant, and the ESR hides the
resonance in |Z|. L and C are fitted together over 2 to 10 times the zero of Im Z.
"""
import numpy as np

import _haslam  # noqa: F401
from haslam.parts.library import number


def reactance(curves):
    """f (Hz), |Im Z| (ohm) at the points of impedance_vs_frequency that esr_vs_frequency has too, or at all of them if the two share fewer than ten."""
    z,r = (np.array(curves[k]['points'],float).T for k in ('impedance_vs_frequency','esr_vs_frequency'))
    both = np.isin(z[0],r[0])
    z = z[:,both] if both.sum()>=10 else z
    esr = np.exp(np.interp(np.log(z[0]),np.log(r[0]),np.log(r[1])))
    return z[0],np.sqrt(np.clip(z[1]**2-esr**2,0,None))*1e-3


def solve(curves,srf,polarized=False):
    """dict of L and C (H, F), srf (Hz, the zero of Im Z for a polarized part), the points used f and their inductances l."""
    f,x = reactance(curves)
    w = 2*np.pi*f
    if polarized:
        srf = f[np.argmin(x)]
        k = (f>=2*srf)&(f<=10*srf)
        L,q = np.linalg.lstsq(np.c_[np.ones(k.sum()),-(srf/f[k])**2],x[k]/w[k],rcond=None)[0]
        C = 1/(q*(2*np.pi*srf)**2)
    else:
        low = (f>=.2*srf)&(f<=.5*srf)
        C = float(np.median((1-(f[low]/srf)**2)/(w[low]*x[low])))
        k = (f>=1.2*srf)&(f<=2*srf)
    l = (x+1/(w*C))/w
    if k.sum()<2:
        raise ValueError(f'{k.sum()} curve points above the resonance')
    return dict(L=float(L if polarized else np.median(l[k])),C=float(C),srf=float(srf),f=f[k],l=l[k],
                at=lambda y:float(np.interp(np.log(y),np.log(f),l)))


def put(params,curves,src,polarized=False,note=''):
    """Write esl_nH (and esl_100MHz_nH) into params, in place of what is there."""
    sig = lambda v,n=3:float(f'{v:.{n}g}')
    srf = next(params[k]['typ'] for k in ('srf_model_MHz','srf_MHz') if number(params.get(k,{}).get('typ')))*1e6
    s = solve(curves,srf,polarized)
    if polarized:
        say = f"L and C fitted together to Im Z = 2 pi f L - 1/(2 pi f C) at the {len(s['f'])} curve points from {s['f'][0]/1e6:.3g} to {s['f'][-1]/1e6:.3g} MHz: C there {s['C']*1e6:.3g} uF"
        zero = f"the zero of Im Z at {s['srf']/1e6:.3g} MHz"
    else:
        say = (f"L = (Im Z + 1/(2 pi f C))/(2 pi f), median of the {len(s['f'])} curve points from {s['f'][0]/1e6:.3g} to {s['f'][-1]/1e6:.3g} MHz ({s['l'].min()*1e9:.3g} to {s['l'].max()*1e9:.3g} nH), "
               f"C = {s['C']*1e6:.3g} uF from the same curve at 0.2 to 0.5 x SRF")
        zero = f"the SRF of {s['srf']/1e6:.3g} MHz"
    P = dict(typ=sig(s['L']*1e9),src=src,method='computed',
             cond=f"series inductance just above resonance, 0 V, 25 C, component only{note}: {say}; 1/(2 pi sqrt(L C)) = {1/(2e6*np.pi*(s['L']*s['C'])**.5):.3g} MHz against {zero}",
             loc='computed from impedance_vs_frequency and esr_vs_frequency, Im Z = sqrt(|Z|^2 - ESR^2)')
    new = dict(esl_nH=P)
    if 2*s['srf']<=1e8:
        new['esl_100MHz_nH'] = dict(typ=sig(s['at'](1e8)*1e9),src=src,method='computed',loc=P['loc'],
                                    cond=f"series inductance at 100 MHz, 0 V, 25 C, component only{note}: (Im Z + 1/(2 pi f C))/(2 pi f) with C = {s['C']*1e6:.3g} uF")
    old = list(params.items())
    params.clear()
    for k,v in old:
        if k=='esl_nH':
            params.update(new)
        elif k!='esl_100MHz_nH':
            params[k] = v
    params.update({k:v for k,v in new.items() if k not in params})
    return s
