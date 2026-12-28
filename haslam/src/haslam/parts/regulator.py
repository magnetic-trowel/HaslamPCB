# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating point of a linear regulator from its record (haslam.parts, class `regulator`).

    python -m haslam.parts.regulator AP2112K-3.3TRG1 --vin 5 --iout 0.3 [--ta 25] [--vout 3.3]

Static behaviour only: output voltage with its limits, dropout, ground current, dissipation, junction
temperature and ripple rejection. Nothing is assumed. A quantity the record does not support is None and
`notes` says why; an operating point the record does not cover raises ValueError or sets a flag.

Two bounds are used where a sheet gives few points, both because the quantity rises with load current:
the dropout at a listed current holds as an upper bound for every smaller current, and the ground
current at a listed current is a lower bound for every larger one.
"""
import argparse
import json
import math
import re
import sys
from functools import lru_cache

from . import board, library as partlib


def limits(p):
    """(low, typical, high) of a param; the typical value is the middle where the sheet gives only limits."""
    low,high = p.get('min',p.get('typ',p.get('max'))),p.get('max',p.get('typ',p.get('min')))
    return low,p.get('typ',(low+high)/2),high


def worst(p):
    """The largest value a param allows: its max, else its typ (then the caller must say it is typical)."""
    return p.get('max',p.get('typ'))


def dropout_mV(rec,iout,which='typ'):
    """(dropout, how) at a load current: 'curve', 'bound' (listed at a larger current) or None if not covered."""
    names = ('dropout_vs_current','dropout_vs_current_model') if which=='typ' else ('dropout_max_vs_current',)
    for name in names:
        c = rec.get('curves',{}).get(name)
        if c and iout<=c['points'][-1][0]:
            if iout<c['points'][0][0]:
                return c['points'][0][1],'bound'
            return partlib.interpolate(rec,name,iout),'curve'
    if which=='typ' and 'dropout_max_vs_current' in rec.get('curves',{}):          # no typical value: the maximum at this load bounds it
        top,how = dropout_mV(rec,iout,'max')
        typ = rec['params'].get('dropout_mV',{})
        if how and 'typ' not in typ:
            return top,'bound'
    p = rec.get('params',{}).get('dropout_mV')
    if p and which in p and iout<=rec['params']['dropout_at_A']['typ']:
        return p[which],'bound'
    if which=='typ' and p and 'max' in p and iout<=rec['params']['dropout_at_A']['typ']:
        return p['max'],'bound'
    return None,None


@lru_cache(maxsize=512)
def named(text,vout):
    """The records of the regulators that a board's text can mean, those that make vout (V) where some do: of the longest word that is or starts a part
    number. A word ends at a dash where no record goes on (NCP1117-5.0 names NCP1117ST50T3G by its voltage)."""
    at = {board.plain(p.stem):p for p in (partlib.ROOT/'regulator').glob('*.json')}
    words = {w for t in re.split(r'[\s:,;()_]+',text or '') for w in (board.plain(t),board.plain(t.split('-')[0]))}
    for w in sorted(words,key=lambda w:(-len(w),w)):
        if len(w)<board.FAMILY_MIN or not re.search(r'[A-Z]',w) or not re.search(r'\d',w):
            continue
        hits = [at[w]] if w in at else [p for n,p in sorted(at.items()) if n.startswith(w) and not (w[-1].isdigit() and n[len(w)].isdigit())]
        if hits:
            recs = [partlib.load(p) for p in hits]
            volts = lambda r: r.get('params',{}).get('vout_V',{}).get('typ')
            return tuple(r for r in recs if volts(r) and abs(volts(r)-vout)<=0.05*vout) or tuple(recs)
    return ()


def ground_uA(rec,iout):
    """(ground current, how): 'curve', or 'lower bound' when the load is above the last listed point."""
    c = rec.get('curves',{}).get('ground_current_vs_current')
    if c:
        (x0,y0),(x1,y1) = c['points'][0],c['points'][-1]
        if iout<x0:
            return y0,'curve start'
        return (partlib.interpolate(rec,'ground_current_vs_current',iout),'curve') if iout<=x1 else (y1,'lower bound')
    q = rec.get('params',{}).get('quiescent_uA')
    return (None,None) if q is None else (q.get('typ',q.get('max')),'no-load value' if iout else 'table')


def model_psrr_dB(psrr,pole,zero,f):
    """Ripple rejection of TI's behavioural LDO model: the input drives RINP || C1, then PSRR*RINP || C2 to
    the reference, with corners at `pole` and `zero`. The part VXX keeps is Z2/(Z1+Z2)."""
    z1,z2 = 1/(1+1j*f/pole),psrr/(1+1j*f/zero)
    return -20*math.log10(abs(z2/(z1+z2)))


def psrr_dB(rec,f):
    """(rejection, how): measured curve first, then the listed frequency, then the maker's model."""
    c = rec.get('curves',{}).get('psrr_vs_frequency')
    if c and c['points'][0][0]<=f<=c['points'][-1][0]:
        return partlib.interpolate(rec,'psrr_vs_frequency',f,logx=True),'curve'
    p = rec.get('params',{})
    if 'psrr_dB' in p and math.isclose(p['psrr_at_Hz']['typ'],f):
        return p['psrr_dB'].get('typ',p['psrr_dB'].get('min')),'table'
    m = [p.get('model_'+k) for k in ('psrr_ratio','pole_Hz','zero_Hz')]
    c = rec.get('curves',{}).get('psrr_vs_frequency_model')
    if c and f>c['points'][-1][0]:         # above it the parts of the model left out of the closed form matter
        return None,None
    return (model_psrr_dB(*(x['typ'] for x in m),f),'model') if all(m) else (None,None)


def operating_point(rec,vin,iout,ta=25.,vout=None):
    """The static state at input voltage, load current and ambient temperature. vout sets an adjustable part.
    A record with `polarity` N regulates below ground: vin, vout and the voltages returned are negative, iout and every
    drop and loss stay positive, and vout_min_V is the lower (more negative) limit."""
    if rec.get('polarity')=='N':
        if vin>=0 or vout is not None and vout>=0:
            raise ValueError('negative regulator: input and output are below ground')
        o = operating_point({k:v for k,v in rec.items() if k!='polarity'},-vin,iout,ta,None if vout is None else -vout)
        return dict(o,vin_V=vin,vout_nominal_V=-o['vout_nominal_V'],vout_min_V=-o['vout_max_V'],vout_max_V=-o['vout_min_V'],vout_V=-o['vout_V'])
    if rec.get('class')!='regulator':
        raise ValueError(f"{rec.get('mpn')}: not a regulator record")
    p,notes,flags = rec['params'],[],[]
    if iout<0:
        raise ValueError('a linear regulator only sources current')
    ref = p.get('reference_V') or p.get('set_current_uA')
    if ref:
        if vout is None:
            raise ValueError('adjustable part: give the output voltage the divider sets')
        lo,hi = p['vout_V'].get('min',0),p['vout_V'].get('max',vin)
        if not lo<=vout<=hi:
            raise ValueError(f'output {vout} V outside {lo:g} to {hi:g} V')
        r = limits(ref)
        low,nominal,high = (vout*x/r[1] for x in r)
        notes.append('output limits scale with the reference; add the tolerance of the divider')
    else:
        if vout is not None:
            raise ValueError('fixed output part')
        low,nominal,high = limits(p['vout_V'])
    for key,v,what in (('vin_V',vin,'input'),('vin_minus_vout_V',vin-nominal,'input less output')):
        if key in p and not p[key].get('min',0)-1e-9<=v<=p[key]['max']+1e-9:
            raise ValueError(f"{what} {v:g} V outside {p[key].get('min',0):g} to {p[key]['max']:g} V")
    if 'vin_V' not in p and 'max' in p.get('vin_abs_max_V',{}):
        top = p['vin_abs_max_V']['max']
        if vin>top+1e-9:
            raise ValueError(f'input {vin:g} V above the absolute maximum of {top:g} V')
        notes.append(f'no operating input range in the record; checked against the absolute maximum of {top:g} V')
    if iout>p['iout_max_A'].get('max',p['iout_max_A'].get('min',p['iout_max_A'].get('typ'))):
        flags.append('above rated output current')
    lim = p.get('current_limit_A')
    if lim and iout>lim.get('min',lim.get('typ',math.inf)):
        flags.append('may be in current limit')
    if 'iout_min_mA' in p and iout*1e3<worst(p['iout_min_mA']):
        flags.append('below the minimum load for regulation')
    out = dict(vin_V=vin,iout_A=iout,vout_nominal_V=nominal,vout_min_V=low,vout_max_V=high)
    typ,how = dropout_mV(rec,iout)
    high_mV,_ = dropout_mV(rec,iout,'max')
    out.update(dropout_mV=typ,dropout_max_mV=high_mV,headroom_mV=(vin-nominal)*1e3)
    vo = nominal
    if typ is None:
        notes.append('no dropout given up to this load current')
        if vin<=nominal:
            raise ValueError('input at or below the output, and no dropout to compute it with')
    elif vin-nominal<typ/1e3:
        vo = max(vin-typ/1e3,0)
        flags.append('in dropout'+(' (upper bound of the dropout)' if how=='bound' else ''))
        out['vout_min_V'] = min(low,vo)
        if high_mV:
            out['vout_min_V'] = min(low,max(vin-high_mV/1e3,0))
    elif high_mV and vin-nominal<high_mV/1e3:
        flags.append('may be in dropout')
        out['vout_min_V'] = min(low,vin-high_mV/1e3)
    out['vout_V'] = vo
    # The magnitudes per volt and per ampere; the test conditions of vout_V are in its cond.
    out['line_step_mV_per_V'] = worst(p['line_regulation_mV_V']) if 'line_regulation_mV_V' in p else None
    out['load_step_mV'] = worst(p['load_regulation_mV_A'])*iout if 'load_regulation_mV_A' in p else None
    ig,how = ground_uA(rec,iout)
    if ig is None:
        notes.append('no ground current in the record; its loss is left out')
    elif how in ('lower bound','no-load value'):
        notes.append(f'ground current is the {how}; the current at this load is not given')
    out['ground_uA'] = ig
    out['dissipation_W'] = (vin-vo)*iout+vin*(ig or 0)*1e-6
    out['efficiency'] = vo*iout/(vin*(iout+(ig or 0)*1e-6)) if iout else 0.
    if 'theta_ja_K_W' in p:
        out['tj_C'] = ta+out['dissipation_W']*worst(p['theta_ja_K_W'])
        key = next((k for k in ('tj_max_C','tj_abs_max_C') if 'max' in p.get(k,{})),None)
        if key is None:
            notes.append('no junction limit in the record')
        elif key=='tj_abs_max_C':
            notes.append(f"no operating junction limit in the record; checked against the absolute maximum of {p[key]['max']:g} C")
        if key and out['tj_C']>p[key]['max']:
            flags.append('junction above its limit' if key=='tj_max_C' else 'junction above its absolute maximum')
    else:
        out['tj_C'] = None
        notes.append('no thermal resistance in the record')
    return dict(out,flags=flags,notes=notes)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('mpn')
    a.add_argument('--vin',type=float,required=True)
    a.add_argument('--iout',type=float,required=True)
    a.add_argument('--ta',type=float,default=25.)
    a.add_argument('--vout',type=float)
    a = a.parse_args(argv)
    rec = partlib.load(partlib.ROOT/'regulator'/partlib.filename(a.mpn))
    print(json.dumps(operating_point(rec,a.vin,a.iout,a.ta,a.vout),indent=1))


if __name__=='__main__':
    sys.exit(main())
