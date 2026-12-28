# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Series inductance of a capacitor record from its own 0 V impedance and ESR curves.

Im Z = wL - 1/(wC), so Im Z/w is not the inductance: just above resonance most of wL is still cancelled by 1/(wC).
`put(params, curves)` writes esl_nH and, when 100 MHz lies above twice the resonance, esl_100MHz_nH.

Ceramic: C is what the curve gives below resonance, 0.2 to 0.5 times the self-resonant frequency (SRF); L is the median over
the curve points from 1.2 to 2 times the SRF. L of a multilayer part falls with frequency (the current crowds towards the lands),
therefore the second value at 100 MHz. Where L and C put the resonance further than LIMIT from the SRF, esl_nH is left out.
Digitized curves: `error` is the relative reading error of |Z| and ESR. Where they lie closer together than that, Im Z is unknown and so is
the fit; a value that moves by more than LIMIT when the two errors go against each other is left out, and `put` returns why.
Polarized (tantalum, polymer): C falls with frequency along the resistive pores and L is constant, and the ESR hides the
resonance in |Z|. L and C are fitted together over 2 to 10 times the zero of Im Z.
"""
import numpy as np

import _haslam  # noqa: F401
from haslam.parts.library import number

FALLS = 1.6         # ratio of esl_nH to the inductance far above the resonance from which a record says that one value does not do
LIMIT = .15         # as the tests allow between L, C and the self-resonance


def reactance(curves):
    """f (Hz), |Im Z| (ohm) at the points of impedance_vs_frequency that esr_vs_frequency has too where that curve has no
    others (a grid, with points added to the impedance only near its dip), else at all of them."""
    z,r = (np.array(curves[k]['points'],float).T for k in ('impedance_vs_frequency','esr_vs_frequency'))
    both = np.isin(z[0],r[0])
    z = z[:,both] if both.sum()==len(r[0])>=10 else z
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


def spread(curves,srf,polarized,error,srf_error,C):
    """Largest relative change of (esl_nH, inductance at 100 MHz with the capacitance C) from reading errors of |Z|, ESR and the resonance."""
    def both(z,r,s):
        moved = {k:dict(points=[[f,y*g] for f,y in curves[k]['points']]) for k,g in (('impedance_vs_frequency',z),('esr_vs_frequency',r))}
        f,x = reactance(moved)
        with np.errstate(divide='ignore',invalid='ignore'):
            return np.array([solve(moved,srf*s,polarized)['L'],float(np.interp(np.log(1e8),np.log(f),(x+1/(2*np.pi*f*C))/(2*np.pi*f)))])
    base = both(1,1,1)
    moves = [(1+error,1-error,1),(1-error,1+error,1)]+([] if polarized else [(1,1,1+srf_error),(1,1,1-srf_error)])
    with np.errstate(divide='ignore',invalid='ignore'):
        d = np.max([np.abs(both(*m)/base-1) for m in moves],axis=0)
    return [float(v) if b>0 and np.isfinite(v) else np.inf for v,b in zip(d,base)]


def falling(params,curves,src,error=0.):
    """The inductance of a ceramic part falls with frequency. Where esl_nH, just above the resonance, is FALLS times that at ten times the
    resonance or more, return the entry of `ambiguities` that says so, and write esl_1GHz_nH where esl_100MHz_nH does not hold the lower value."""
    if 'esl_nH' not in params:
        return None
    srf = next(params[k]['typ'] for k in ('srf_model_MHz','srf_MHz') if number(params.get(k,{}).get('typ')))*1e6
    s = solve(curves,srf)
    f,x = reactance(curves)
    sig = lambda v,n=3:float(f'{v:.{n}g}')
    here = params['esl_nH']['typ']
    if f[-1]<10*srf or here<FALLS*1e9*s['at'](10*srf):
        return None
    key = 'esl_100MHz_nH'
    if (key not in params or here<FALLS*params[key]['typ']) and 5*srf<=1e9<=f[-1]:
        key = 'esl_1GHz_nH'
        params[key] = dict(typ=sig(s['at'](1e9)*1e9),src=src,method='computed',loc=params['esl_nH']['loc'],**({'uncertainty':f'+-{100*error:.0f} % (reading error of |Z|)'} if error else {}),
                           cond=f"series inductance at 1 GHz, {params['esl_nH']['cond'].split(', ',1)[1].split(': ')[0]}: (Im Z + 1/(2 pi f C))/(2 pi f) with C = {s['C']*1e6:.3g} uF")
    held = [k for k in ('esl_nH','esl_100MHz_nH','esl_1GHz_nH') if k in params]
    return dict(kind='condition',keys=held,says=f"The inductance of this curve falls with frequency: {here:g} nH from 1.2 to 2 times the resonance, {1e9*s['at'](10*srf):.2g} nH at ten times it ({10*srf/1e6:.3g} MHz).",
                used='esl_nH is the value just above the resonance and fits the resonant frequency; well above it use '+(key if key in params else 'the impedance curve'))


def put(params,curves,src,polarized=False,note='',error=0.,srf_error=0.,at='0 V, 25 C',where=', component only'):
    """Write esl_nH (and esl_100MHz_nH) into params, in place of what is there. Returns {key: reason} of what the curves do not determine.

    With `error` (digitized curves) each value states its uncertainty; a polarized part whose fit is not determined gets
    esl_100MHz_nH with the rated capacitance, which hardly counts there. `at`: DC bias and temperature of the curves, `where`: the reference plane when the maker states it.
    """
    sig = lambda v,n=3:float(f'{v:.{n}g}')
    srf = next((params[k]['typ'] for k in ('srf_model_MHz','srf_MHz') if number(params.get(k,{}).get('typ'))),0.)*1e6
    if not srf and not polarized:
        raise ValueError('no self-resonant frequency')
    refused = {}
    if error:
        rated = params['capacitance_uF']['typ']*1e-6
        d = spread(curves,srf,polarized,error,srf_error,rated)
        if d[0]>LIMIT:
            near = '2 and 10 times the frequency of the lowest |Im Z|' if polarized else '1.2 and 2 times the self-resonant frequency'
            refused['esl_nH'] = f'the curves do not determine it: between {near}, |Z| and ESR lie so close together that their reading errors (+-{100*error:.1f} %) move the result by more than {100*LIMIT:.0f} %'
            for k in ('esl_nH','esl_100MHz_nH'):
                params.pop(k,None)
            if d[1]>LIMIT:
                refused['esl_nH'] += '; at 100 MHz the same holds'
                refused['esl_100MHz_nH'] = f'at 100 MHz |Z| and ESR lie so close together that their reading errors (+-{100*error:.1f} %) move the inductance by more than {100*LIMIT:.0f} %'
                return refused
            refused['esl_nH'] += '; esl_100MHz_nH holds the inductance at 100 MHz'
            f,x = reactance(curves)
            L = float(np.interp(np.log(1e8),np.log(f),(x+1/(2*np.pi*f*rated))/(2*np.pi*f)))
            params['esl_100MHz_nH'] = dict(typ=sig(L*1e9),src=src,method='computed',uncertainty=f'+-{100*d[1]:.0f} % (reading error of the two curves)',
                                           cond=f'series inductance at 100 MHz, {at}{where}{note}: (Im Z + 1/(2 pi f C))/(2 pi f) with the rated C = {rated*1e6:.3g} uF',
                                           loc='computed from impedance_vs_frequency and esr_vs_frequency, Im Z = sqrt(|Z|^2 - ESR^2)')
            return refused
    s = solve(curves,srf,polarized)
    own = 1/(2*np.pi*(s['L']*s['C'])**.5)
    if polarized:
        say = f"L and C fitted together to Im Z = 2 pi f L - 1/(2 pi f C) at the {len(s['f'])} curve points from {s['f'][0]/1e6:.3g} to {s['f'][-1]/1e6:.3g} MHz: C there {s['C']*1e6:.3g} uF"
        zero = f"the zero of Im Z at {s['srf']/1e6:.3g} MHz"
    else:
        say = (f"L = (Im Z + 1/(2 pi f C))/(2 pi f), median of the {len(s['f'])} curve points from {s['f'][0]/1e6:.3g} to {s['f'][-1]/1e6:.3g} MHz ({s['l'].min()*1e9:.3g} to {s['l'].max()*1e9:.3g} nH), "
               f"C = {s['C']*1e6:.3g} uF from the same curve at 0.2 to 0.5 x SRF")
        zero = f"the SRF of {s['srf']/1e6:.3g} MHz"
    P = dict(typ=sig(s['L']*1e9),src=src,method='computed',
             cond=f"series inductance just above resonance, {at}{where}{note}: {say}; 1/(2 pi sqrt(L C)) = {own/1e6:.3g} MHz against {zero}",
             loc='computed from impedance_vs_frequency and esr_vs_frequency, Im Z = sqrt(|Z|^2 - ESR^2)')
    new = dict(esl_nH=P)
    if 2*s['srf']<=1e8:
        new['esl_100MHz_nH'] = dict(typ=sig(s['at'](1e8)*1e9),src=src,method='computed',loc=P['loc'],
                                    cond=f"series inductance at 100 MHz, {at}{where}{note}: (Im Z + 1/(2 pi f C))/(2 pi f) with C = {s['C']*1e6:.3g} uF")
    if error:
        for (k,p),v in zip(new.items(),d):
            p['uncertainty'] = f'+-{100*v:.0f} % (reading error of the two curves'+('' if polarized else ' and of the resonance')+')'
    if not polarized and abs(own/s['srf']-1)>LIMIT:       # C or L changes with frequency around the resonance: no single value fits both sides
        params.pop('esl_nH',None)
        del new['esl_nH']
        refused['esl_nH'] = f"no single inductance fits the curve: with C = {s['C']*1e6:.3g} uF from below the resonance and L = {s['L']*1e9:.3g} nH from above it the resonance is at {own/1e6:.3g} MHz against {zero}"
    old = list(params.items())
    params.clear()
    for k,v in old:
        if k=='esl_nH':
            params.update(new)
        elif k!='esl_100MHz_nH':
            params[k] = v
    params.update({k:v for k,v in new.items() if k not in params})
    return refused
