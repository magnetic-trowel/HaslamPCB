# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) of the Fenghua CBG, CBW (high current) and CBM (ultra-high current) chip beads from the three series sheets, whose figures are vector charts.

    python partgen_fenghua_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead]

CACHE_DIR holds fenghua_cbg.pdf, fenghua_cbw.pdf and fenghua_cbm.pdf with their addresses in NAME.pdf.url. Figures are read as in partgen_chilisin_bead.py. The legend names
the orange line R and the gray line X in every figure, but in some the two are exchanged: the reactance is the line that carries |Z| at the low end and falls
below the other at the high end, so the lines are named by that, and a record whose legend says otherwise tells it as an ambiguity. Rows without a figure (the
060303 figures are pictures), rows with nominal impedance 0 and figures that do not read are printed.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import re
import sys
from pathlib import Path

import _haslam  # noqa: F401
import chosen
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_chilisin_bead import READ,created,from_figure,page_curves,text_of
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import at,sig

COLOURS = {'rgb(35.699463%,60.798645%,83.499146%)':'Z','rgb(92.89856%,48.999023%,19.198608%)':'R','rgb(64.698792%,64.698792%,64.698792%)':'X'}
ROW = r'^\s*(CB[GMW]\d{6}[A-Z]\d{3}T)\s+(?:±(\d+)(%|Ω)|(\d+)[~～](\d+)Ω)\s+(\d+)\s+(50|100)\s+(\d*\.\d+)\s+(\d+)\s*$'
SHEETS = {'fenghua_cbg':('CBG','multilayer chip ferrite bead','Fenghua "Multilayer Chip Ferrite Beads", CBG series, version A3 (2025-12-01)','A3  2025-12-01',13),
          'fenghua_cbw':('CBW','multilayer chip ferrite high-current bead','Fenghua "Multilayer Chip Ferrite High Current Beads", CBW series, version A1 (2025-03-10)','A1  2025-03-10',15),
          'fenghua_cbm':('CBM','multilayer chip ferrite ultra-high-current bead','Fenghua "Multilayer Chip Ferrite Ultra-High Current Beads", CBM series, version A3 (2025-12-01)','A3  2025-12-01',15)}
# p. 2 Dimension: case, length, width, thickness, terminal length D (mm, tolerance)
SIZES = {'060303':('0201 (0603 metric)',(.6,.03),(.3,.03),(.3,.03)),'100505':('0402 (1005 metric)',(1.,.15),(.5,.15),(.5,.15)),
         '160808':('0603 (1608 metric)',(1.6,.2),(.8,.2),(.8,.2)),'201209':('0805 (2012 metric)',(2.,.2),(1.2,.2),(.9,.2)),
         '321609':('1206 (3216 metric)',(3.2,.2),(1.6,.2),(.9,.2)),'322513':('1210 (3225 metric)',(3.2,.2),(2.5,.2),(1.3,.2)),
         '451616':('1806 (4516 metric)',(4.5,.2),(1.6,.2),(1.6,.2)),'453215':('1812 (4532 metric)',(4.5,.2),(3.2,.2),(1.5,.2))}
DERATED = {1.5:.8,2.:1.,2.5:1.,3.:1.,4.:1.,5.:1.,6.:1.}   # A at up to 85 °C: A at 125 °C, the lines of the derating chart (that of 1 A is flat)


def rows(pages):
    """{part: (page, min, typ, max ohm, MHz, mohm, A)} and the table lines that do not read."""
    out,odd = {},[]
    for i,page in enumerate(pages,1):
        for line in page.splitlines():
            m = re.match(ROW,line)
            if m:
                z = float(m[6])
                lo,hi = (float(m[4]),float(m[5])) if m[4] else (z-float(m[2]),z+float(m[2])) if m[3]=='Ω' else (z*(1-float(m[2])/100),z*(1+float(m[2])/100))
                if m[1] in out:
                    raise ValueError(f'{m[1]} stands twice')
                out[m[1]] = i,sig(lo),z,sig(hi),float(m[7]),sig(float(m[8])*1e3),float(m[9])/1e3
            elif re.match(r'\s*CB[GMW]\d{6}\w+\s+[\d±]',line):
                odd.append(line.strip())
    return out,odd


def named(curve):
    """(curves with R and X named by their course, whether that exchanges the names of the legend)."""
    Z,a,b = (curve[k] for k in 'ZRX')
    top = max(v for _,v in Z)
    f = [1.05**i for i in range(200)]
    f = [q for q in f if all(at(c,q) is not None for c in (Z,a,b))]
    peak = max(Z,key=lambda p:p[1])[0]
    low = [q for q in f if .15*top<at(Z,q)<.4*top and q<peak]
    high = f[-8:]
    if len(low)<3:
        raise ValueError('no low end to tell R from X')
    first,last = sum(at(b,q)-at(a,q) for q in low)/len(low)/top,sum(at(b,q)-at(a,q) for q in high)/len(high)/top
    if abs(first)<.03 or first*last>=0:
        raise ValueError(f'R and X cannot be told apart: X less R {first:.2f} at the low end, {last:.2f} at the high end')
    return (curve,False) if first>0 else (dict(Z=Z,R=b,X=a),True)


def record(part,row,fig,name,pdf,pages,twins=()):
    series,kind,title,_,dpage = SHEETS[name]
    rpage,lo,z,hi,mhz,dcr,amps = row
    page,top,curve = fig
    curve,swapped = named(curve)
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'{title}, {len([p for p in pages if p.strip()])} pages (file of {created(pdf)})')]
    loc,floc = f'p. {rpage} Electrical Characteristics, row {part}',f'p. {page} figure {part}'
    lim = dict(min=lo,typ=z,max=hi,cond=f'{mhz:g} MHz, 50 mV, 15 °C to 35 °C',src='sheet',loc=loc)
    P = {'impedance_100MHz_ohm':lim}
    if mhz!=100:
        P = {'impedance_100MHz_ohm':dict(typ=sig(at(curve['Z'],100.),3),cond=f'100 MHz, temperature not stated; the table rates this part at {mhz:g} MHz only',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=f'+-{sig(READ*top,2):g} ohm (1 % of the axis)'),
             f'impedance_{mhz:g}MHz_ohm':lim}
    P['dcr_mohm'] = dict(max=dcr,cond='DC, 15 °C to 35 °C',src='sheet',loc=loc)
    P['rated_current_A'] = dict(max=amps,cond='DC; surface temperature rise at most 40 °C, board not stated'+('; up to 85 °C, derated above' if amps>1 else ''),src='sheet',loc=loc+'; meaning: p. 2 Rated current')
    notes,gaps,unclear = [],[],[]
    if amps in DERATED:
        P['rated_current_125C_A'] = dict(max=DERATED[amps],cond=f'DC, operating temperature 125 °C; straight line from {amps:g} A at 85 °C',src='sheet',loc=f'p. {dpage} derating chart, line {amps:g} A',method='digitized',uncertainty='+-0.05 A')
    elif amps==1:
        unclear.append(dict(kind='document',keys=['rated_current_A'],says=f'Above 85 °C the English text on p. {dpage} derates beads of "1A and over", the Chinese text those above 1 A; the chart draws the 1 A line flat up to 125 °C.',used='the chart and the Chinese text: 1 A up to 125 °C'))
    elif amps>1:
        notes.append(f'The derating chart on p. {dpage} has no line for {amps:g} A; its lines for 2 A to 6 A are flat up to 85 °C and end at 1 A at 125 °C, that for 1.5 A ends at 0.8 A.')
    for k,a in (('min',-55.),('max',125.)):
        P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature, including the temperature rise of the surface','src':'sheet','loc':'Reliability Test Method, item 1 Operating Temperature Range'}
    C,srf,more,off,zf = from_figure(curve,top,mhz,lim,floc)
    if srf:
        P['srf_MHz'] = srf
    if twins:
        notes.append(f'The sheet prints the same curves for {", ".join(twins)}.')
    if swapped:
        unclear.append(dict(kind='figure',keys=['resistance_vs_frequency','reactance_vs_frequency'],says=f'the legend of the figure on p. {page} names the orange line R and the gray line X, but the orange line carries |Z| at the low end and falls below the gray one at the high end, as only a reactance does',used='orange as X, gray as R'))
    case,L,W,T = SIZES[part[3:9]]
    body = f'p. 2 Dimension, type {part[3:9]}'
    for n,(a,t) in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=sig(a-t),typ=a,max=sig(a+t),cond='',src='sheet',loc=body)
    package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],pins=dict(TWO_ENDS),src='sheet',loc=body+'; body height: the maximum')
    gaps += [dict(key='lands_mm',reason='the sheet recommends no land pattern'),dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current')]
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Fenghua',**{'class':'ferrite_bead'},status='research record',
               summary=f'Fenghua {series} {kind}, {z:g} ohm at {mhz:g} MHz, {amps:g} A, {dcr:g} mohm maximum, {case}',family=f'Fenghua {series} {kind}',
               sources=src,package=package,params=P,curves=C,gaps=gaps,**(dict(ambiguities=unclear) if unclear else {}),notes=notes+more+['Generated by partgen_fenghua_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%}.')
    return rec,off,err,zf


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    failed = 0
    for name,(_,_,_,version,_) in SHEETS.items():
        pdf = Path(a.cache)/f'{name}.pdf'
        pages = text_of(pdf)
        if version.split() not in [l.split()[:2] for p in pages for l in p.splitlines()]:
            raise ValueError(f'{name}: not version {version}')
        table,odd = rows(pages)
        figs,wrong = {},{}
        for i in range(1,len(pages)):
            got,bad = page_curves(pdf,i,COLOURS,table,below=True)
            if set(got)&set(figs):
                raise ValueError(f'two figures: {set(got)&set(figs)}')
            figs.update(got)
            wrong.update(bad)
        print(f'{name}: {len(table)} rows, {len(figs)} figures; lines not read: {odd}; rows without a figure: {sorted(set(table)-set(figs)-set(wrong))}; figures not read: {wrong}')
        same = {}
        for part,(_,_,curve) in figs.items():
            same.setdefault(tuple(round(at(curve['Z'],f) or 0,1) for f in (10,30,100,200,400,700)),[]).append(part)
        same = {p:[q for q in v if q!=p] for v in same.values() for p in v}
        for part in table:
            if a.parts and part not in a.parts or part not in figs:
                continue
            try:
                if not table[part][2]:
                    raise ValueError('nominal impedance 0')
                rec,off,err,z100 = record(part,table[part],figs[part],name,pdf,pages,same[part])
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{part}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.parts)
            print(f'{part}: figure {z100:.4g} ohm, |Z| against R and X {off:.1%}, circuit error {err:.0%}'+('; legend exchanged' if rec.get('ambiguities') else ''))
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
