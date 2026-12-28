# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Würth Elektronik WE-CBF and WE-CBA chip beads from their one-part data sheets.

    python partgen_wuerth_bead.py CACHE_DIR [ORDER_CODE ...] [--out records/ferrite_bead]

CACHE_DIR holds ORDER_CODE.pdf with its address in ORDER_CODE.pdf.url. The table on p. 1 is read as text, the curves are vector lines on p. 2 and 3 (figvec): |Z|, R and X by the
colours of the legend, |Z| under direct current by legend and order, and the derating against ambient temperature. |Z| must be sqrt(R^2+X^2) and must meet the table at 100 MHz.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import math
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
import chosen
import figvec
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import sig

# size on the sheet: case, body (length, width, height) with tolerance, gap and width of the lands, overall length W for high speed and wide band, for high current
SIZES = {'0603':('0603 (1608 metric)',(1.6,.8,.8),.2,.7,.7,2.2,2.6)}
XS = [round(10**(i/12),4) for i in range(43)]      # frequencies of the points in a record, MHz; round the maximum there are more


def table(text):
    """The rows of Electrical Properties and the values of General Information."""
    r = {}
    m = re.search(r'Impedance @ 100 MHz\s+Z?\s*100 MHz\s+([\d.]+)\s+Ω\s+±25%',text)
    r['z'] = float(m[1])
    m = re.search(r'Maximum Impedance\s+(?:Zmax\s*)?([\d.]+) MHz\s+([\d.]+)\s+Ω\s+typ\.',text)
    r['peak'] = float(m[1]),float(m[2])
    r['amps'] = {float(k):float(a)/1e3 for k,a in re.findall(r'Rated Current(?: \d)?\s+(?:IR ?\d?\s+)?ΔT = (\d+) K\s+(?:IR ?\d?\s+)?(\d+)\s+mA\s+max\.',text)}
    r['dcr'] = float(re.search(r'DC Resistance\s+RDC\s+(?:@ 20 °C\s+)?([\d.]+)\s+Ω\s+max\.',text)[1])
    r['type'] = re.search(r'Type\s+(High Speed|High Current|Wide Band)',text)[1]
    m = re.search(r'Operating Temperature\s+(-\d+) (?:°C )?up to \+(\d+) °C',text)
    r['temps'] = float(m[1]),float(m[2])
    r['size'] = re.search(r'\s(0\d{3}|1\d{3})\s+(?:eiSos|\d{3}\.\d{3})',text)[1]
    r['revision'] = re.search(r'\b(\d{3}\.\d{3})\b',text)[1]
    r['date'] = re.search(r'\b(20\d\d-\d\d-\d\d)\b',text)[1]
    r['series'] = re.search(r'WE-CB[AF]',text)[0]
    return r


def at(trace,x,log=True):
    """The trace at one x, or None outside its range."""
    v = figvec.sample(trace,[x],log,log)
    return v[0][1] if v else None


def hue(colour):
    v = [float(x) for x in re.findall(r'[\d.]+(?=%)',colour)]
    if max(v)-min(v)<8:
        return 'black' if max(v)<30 else 'grey'
    return 'red' if v[0]==max(v) else 'blue'


def figures(pdf):
    """({Z, R, X}, {ampere: |Z| trace}, derating trace)"""
    main,bias,derate = None,{},None
    for page in (2,3):
        for joined in (False,True):
            for f in figvec.figures(str(pdf),page,dashes=joined):
                if 'limits' not in f or not f['traces']:
                    continue
                a = f['title']
                if f['x']=='linear' and derate is None:
                    derate = page,max(f['traces'],key=lambda t:len(t['points']))['points']
                elif f['x']=='log' and '@' in a and not bias:
                    amps = sorted(float(m)/1e3 for m in re.findall(r'@ (\d+)mA',a))
                    t = sorted((t['points'] for t in f['traces']),key=lambda p:-at(p,10.))   # more current, less impedance
                    if len(t)!=len(amps):
                        raise ValueError(f'{len(t)} curves under current for {amps}')
                    bias = dict(zip(amps,t,strict=True))
                elif f['x']=='log' and '@' not in a and main is None:
                    c = {hue(t['colour']):t['points'] for t in f['traces']}
                    main = dict(Z=c['black'],R=c['red'],X=c.get('blue') or c['grey'],top=f['limits'][3])
    return main,bias,derate


def points(trace,low):
    q = [(f,v) for f,v in trace if v>=low]
    lo,hi = q[0][0],q[-1][0]
    top = max(q,key=lambda p:p[1])[0]
    xs = sorted({lo,hi}|{x for x in [*XS,*(top*1.05**i for i in range(-8,9))] if lo*1.02<x<hi/1.02})
    return [[sig(x),sig(v)] for x,v in figvec.sample(trace,xs,True,True)]


def record(code,pdf):
    pages = [p for p in subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f') if p.strip()]
    if code not in pages[0]:
        raise ValueError('the sheet is of another part')
    r = table(pages[0])
    case,body,tol,gap,width,speed,current = SIZES[r['size']]
    drawn = re.sub(r'\s','',pages[0])
    for s in (f'{body[0]:g}±{tol:g}',f'{body[1]:g}±{tol:g}',f'W={speed:g}',f'W={current:g}'):
        if s.replace('.',',') not in drawn:
            raise ValueError(f'{s} is not on the drawing')
    curve,bias,derate = figures(pdf)
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'Würth Elektronik {code} data sheet, revision {r["revision"]}, {r["date"]} ({len(pages)} pages)')]
    el = 'p. 1 Electrical Properties'
    P = {'impedance_100MHz_ohm':dict(min=sig(.75*r['z']),typ=r['z'],max=sig(1.25*r['z']),cond='100 MHz, 20 °C',src='sheet',loc=el),
         'impedance_peak_ohm':dict(typ=r['peak'][1],cond=f'largest impedance, at {r["peak"][0]:g} MHz, 20 °C',src='sheet',loc=el),
         'dcr_mohm':dict(max=sig(r['dcr']*1e3),cond='DC, 20 °C',src='sheet',loc=el)}
    rise = min(r['amps'])
    P['rated_current_A'] = dict(max=sig(r['amps'][rise]),cond=f'DC; temperature rises by {rise:g} K, board not stated',src='sheet',loc=el)
    notes = [f'The sheet also rates {a:g} A for a temperature rise of {k:g} K.' for k,a in r['amps'].items() if k!=rise]
    for k,a in zip(('min','max'),r['temps'],strict=True):
        P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature','src':'sheet','loc':'p. 1 General Information'}
    for n,a in zip(('length','width','thickness'),body,strict=True):
        P[f'body_{n}_mm'] = dict(min=sig(a-tol),typ=a,max=sig(a+tol),cond='',src='sheet',loc='p. 1 Dimensions')
    misfit = []
    for f in XS:
        z,a,x = (at(curve[k],f) for k in 'ZRX')
        if a and x and z:
            misfit.append(abs(math.hypot(a,x)/z-1))
    z100 = at(curve['Z'],100.)
    if len(misfit)<8 or max(misfit)>.12 or not .75*r['z']<=z100<=1.25*r['z']:
        raise ValueError(f'curves do not fit: {max(misfit,default=9):.1%}, {z100:.4g} ohm at 100 MHz')
    if abs(z100/r['z']-1)>.1:
        notes.append(f'The |Z| curve gives {sig(z100,3):g} ohm at 100 MHz, the table {r["z"]:g} ohm: both are from the sheet, the difference is inside the tolerance.')
    C,off = {},'+-3 % (vector lines on logarithmic axes)'
    for key,k in (('impedance','Z'),('resistance','R'),('reactance','X')):
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=points(curve[k],1.02),cond='typical, 20 °C, no DC bias stated',src='sheet',loc=f'p. 2 Typical Impedance Characteristics, curve {"XL" if k=="X" else k}',
                                      method='digitized',uncertainty=off)
    C['reactance_vs_frequency']['note'] = 'The figure shows positive (inductive) reactance only; above the zero crossing the size follows from |Z| and R.'
    peak = max(curve['Z'],key=lambda p:p[1])
    unclear = []
    if abs(peak[1]/r['peak'][1]-1)>.1:
        unclear.append(dict(kind='figure',keys=['impedance_peak_ohm'],says=f'the largest |Z| of the curve is {sig(peak[1],3):g} ohm at {sig(peak[0],3):g} MHz, the table gives {r["peak"][1]:g} ohm at {r["peak"][0]:g} MHz',
                            used='the table for impedance_peak_ohm, the curve for the curves and srf_MHz'))
    if peak[0]<.8*curve['Z'][-1][0]:
        P['srf_MHz'] = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc='p. 2 Typical Impedance Characteristics, maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    for amps,t in bias.items():
        C[f'impedance_vs_frequency_dc{amps:g}A'.replace('.','p')] = dict(x='frequency_MHz',y='impedance_ohm',points=points(t,1.02),cond=f'{amps:g} A DC, typical, 20 °C',src='sheet',loc=f'p. 2 DC bias current, curve Z @ {amps*1e3:g}mA',
                                                                         method='digitized',uncertainty=off)
    gaps = []
    if bias:
        C['impedance_vs_dc_bias'] = dict(x='dc_bias_A',y='impedance_ohm',points=[[0.,sig(z100,3)]]+[[a,sig(at(t,100.),3)] for a,t in bias.items()],cond='100 MHz, typical, 20 °C',src='sheet',
                                         loc='p. 2 curves of both figures read at 100 MHz',method='digitized',uncertainty=off)
    else:
        gaps.append(dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current'))
    page,trace = derate
    knee = max(t for t,v in trace if v>99.8)
    xs = [knee]+[t for t in (90.,95.,100.,105.,110.,115.,120.) if t>knee+2]
    C['rated_current_vs_temperature'] = dict(x='ambient_temperature_C',y='rated_current_ratio',points=[[0.,1.]]+[[sig(t,3),sig(min(v,100.)/100,3)] for t,v in figvec.sample(trace,xs)]+[[125.,0.]],
                                             cond='share of the rated current',src='sheet',loc=f'p. {page} Derating Curve',method='digitized',uncertainty='+-0.02')
    w = current if r['type']=='High Current' else speed
    a = sig((w-gap)/2)
    x = sig((w+gap)/4,5)
    package = dict(name=case,body_mm=[body[0],body[1],sig(body[2]+tol)],pins=dict(TWO_ENDS),lands_mm=[[1,-x,0,a,width],[2,x,0,a,width]],src='sheet',
                   loc=f'p. 1 Dimensions; Recommended Land Pattern with W = {w:g} mm for the type {r["type"]}; body height: the maximum')
    family = f'Würth Elektronik {r["series"]} multilayer chip ferrite bead'
    rec = dict(schema=partlib.SCHEMA,mpn=code,manufacturer='Würth Elektronik',**{'class':'ferrite_bead'},status='research record',
               summary=f'{family} ({r["type"].lower()}), {r["z"]:g} ohm at 100 MHz, {r["amps"][rise]:g} A, {r["dcr"]*1e3:g} mohm maximum, {case}',family=family,variants=[f'{code}: order code'],
               sources=src,package=package,params=P,curves=C,**(dict(gaps=gaps) if gaps else {}),**(dict(ambiguities=unclear) if unclear else {}),notes=notes+['Generated by partgen_wuerth_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%}.')
    return rec,max(misfit),err,z100


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('codes',nargs='*',default=[])
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    failed = 0
    for code in a.codes or sorted(p.stem for p in Path(a.cache).glob('*.pdf')):
        try:
            rec,off,err,z100 = record(code,Path(a.cache)/f'{code}.pdf')
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{code}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.codes)
        print(f'{code}: |Z| against R and X {off:.1%}, circuit {err:.0%}, {z100:.4g} ohm at 100 MHz')
    return 1 if chosen.absent(a.codes) or failed else 0


if __name__=='__main__':
    sys.exit(main())
