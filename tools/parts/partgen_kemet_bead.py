# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) of the KEMET Z-SMS signal line chip beads, six ferrite materials A to F, from the series sheet with vector charts.

    python partgen_kemet_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead]

CACHE_DIR holds ZSMS.pdf with its address in ZSMS.pdf.url. Every chart carries the part number as its title and draws |Z|, R and X in three colours; which of the two lower lines is R
and which X is taken from their course (partgen_fenghua_bead.named) and must agree with the legend's colours. from_figure tests |Z| = sqrt(R^2+X^2) and the table value.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
import chosen
import figvec
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_chilisin_bead import from_figure
from partgen_fenghua_bead import named
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import sig

# p. 3: case, length, width, thickness (mm, tolerance); land pattern: gap A, pad length B, pad width C, all as ranges
SIZES = {'0201':('0201 (0603 metric)',(.6,.03,.03),(.3,.03),(.3,.03),(.2,.3),(.2,.3),(.25,.4)),'0402':('0402 (1005 metric)',(1.,.05,.05),(.5,.05),(.5,.05),(.45,.55),(.4,.5),(.45,.55)),
         '0603':('0603 (1608 metric)',(1.6,.15,.15),(.8,.15),(.8,.15),(.8,1.),(.6,.8),(.6,.8)),'0805':('0805 (2012 metric)',(2.,.1,.3),(1.25,.2),(1.25,.2),(.8,1.2),(.8,1.2),(.9,1.6))}
USE = dict(A='broadband noise',B='above 20 MHz',C='above 100 MHz',D='around 200 MHz',E='low cross point of R and X',F='low DC resistance')
ROW = re.compile(r'\s*(Z(0201|0402|0603|0805)C(\d{3})([A-F])SMST)\s+([\d,]+)\s+±\s*25\s*%\s+(\d\.\d+)\s+(\d\.\d+)\s*$')


def figures(pdf,count):
    """{part: (page, top of the axis, curves)}, {part: why not}."""
    out,bad = {},{}
    for page in range(1,count+1):
        titles = [(x,y,t) for x,y,t,_,_ in figvec._words(str(pdf),page) if re.fullmatch(r'Z\d{4}C\d{3}[A-F]SMST',t)]
        for f in figvec.figures(str(pdf),page):
            x0,y0,x1,_ = f['frame']
            above = [t for x,y,t in titles if x0<x<x1 and 0<y0-y<20]
            if len(above)!=1:
                continue
            part = above[0]
            if part in out or part in bad:
                raise ValueError(f'two figures of {part}')
            if 'error' in f:
                bad[part] = f['error']
                continue
            curve = {}
            for t in f['traces']:
                c = [float(v) for v in re.findall(r'[\d.]+',t['colour'])]
                name = 'Z' if c[0]>80 else 'R' if c[2]>1.3*c[0] else 'X'
                if name in curve:
                    bad[part] = f'two curves {name}'
                curve[name] = sorted(set(t['points']))
            if len(curve)==3 and part not in bad:
                out[part] = page,f['limits'][3],curve
            else:
                bad.setdefault(part,f'curves {sorted(curve)}')
    return out,bad


def record(part,row,fig,src):
    page_,size,material,z,amps,dcr = row
    page,top,curve = fig
    curve,swapped = named(curve)
    if swapped:
        raise ValueError('R and X lie the other way round than the legend says')
    said = 'temperature not stated'
    loc,floc = f'p. {page_} Table 1, row {part}',f'p. {page} figure {part}'
    lim = dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond=f'100 MHz, {said}',src='sheet',loc=loc)
    P = {'impedance_100MHz_ohm':lim,'dcr_mohm':dict(max=dcr,cond=f'DC, {said}',src='sheet',loc=loc),
         'rated_current_A':dict(max=amps,cond='DC; the sheet does not say what the rating is based on',src='sheet',loc=loc)}
    for k,a in (('min',-55.),('max',125.)):
        P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature, including self-heating','src':'sheet','loc':'p. 3 Performance Characteristics'}
    C,srf,notes,off,zf = from_figure(curve,top,100.,lim,floc)
    if srf:
        P['srf_MHz'] = srf
    case,L,W,T,gap,pad,wide = SIZES[size]
    body = f'p. 3 Dimensions, size {size}'
    P['body_length_mm'] = dict(min=sig(L[0]-L[1]),typ=L[0],max=sig(L[0]+L[2]),cond='',src='sheet',loc=body)
    P['body_width_mm'] = dict(min=sig(W[0]-W[1]),typ=W[0],max=sig(W[0]+W[1]),cond='',src='sheet',loc=body)
    unclear = []
    if size=='0805':
        P['body_thickness_mm'] = dict(min=.65,max=1.45,cond='either 0.85 or 1.25 mm, each ±0.2 mm',src='sheet',loc=body)
        unclear.append(dict(kind='variant',keys=['body_thickness_mm'],says='the sheet gives size 0805 in two heights, 0.85 and 1.25 mm, without saying which part has which',used='the taller one, 1.25 mm + 0.2 mm'))
    else:
        P['body_thickness_mm'] = dict(min=sig(T[0]-T[1]),typ=T[0],max=sig(T[0]+T[1]),cond='',src='sheet',loc=body)
    a,b,c = (sum(v)/2 for v in (gap,pad,wide))
    x = sig((a+b)/2,5)
    package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],lands_mm=[[1,-x,0,sig(b),sig(c)],[2,x,0,sig(b),sig(c)]],pins=dict(TWO_ENDS),src='sheet',
                   loc=body+' and Land Pattern; body height: the maximum; lands from the middle of the ranges')
    kind = f'Z-SMS multilayer chip ferrite bead, material {material}'
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='KEMET',**{'class':'ferrite_bead'},status='research record',
               summary=f'KEMET {kind} ({USE[material]}), {z:g} ohm at 100 MHz, {amps:g} A, {dcr:g} mohm maximum, {case}',family=f'KEMET {kind}',
               variants=[f'{part}: T is tape and reel'],sources=src,package=package,params=P,curves=C,gaps=[dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current')],
               **(dict(ambiguities=unclear) if unclear else {}),notes=notes+['The sheet of 2023-08-08 is marked OBSOLETE.','Generated by partgen_kemet_bead.py.'])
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
    pdf = Path(a.cache)/'ZSMS.pdf'
    pages = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f')
    pages = [p for p in pages if p.strip()]
    for s,p in (('FB0004_Z-SMS • 8/8/2023',0),('OBSOLETE',0),('−55°C to +125°C (includes self temperature rise)',2)):
        if s not in pages[p]:
            raise ValueError(f'not on p. {p+1}: {s}')
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'KEMET FB0004_Z-SMS, 8/8/2023, {len(pages)} pages')]
    table,odd = {},[]
    for i,p in enumerate(pages,1):
        for line in p.splitlines():
            m = ROW.match(line)
            if m:
                z = float(m[5].replace(',',''))
                if z!=float(m[3][:2])*10**int(m[3][2]):
                    raise ValueError(f'{m[1]}: {z:g} ohm in the table')
                table[m[1]] = i,m[2],m[4],z,float(m[6]),sig(float(m[7])*1e3)
            elif re.match(r'\s*Z\d{4}C\w+\s+[\d±]',line):
                odd.append(line.strip())
    figs,wrong = figures(pdf,len(pages))
    print(f'{len(table)} rows, {len(figs)} figures; lines not read: {odd}; rows without a figure: {sorted(set(table)-set(figs))}; figures not read: {wrong}; figures without a row: {sorted(set(figs)-set(table))}')
    failed = 0
    for part in table:
        if a.parts and part not in a.parts or part not in figs:
            continue
        try:
            rec,off,err,zf = record(part,table[part],figs[part],src)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.parts)
        print(f'{part}: figure {zf:.4g} ohm, |Z| against R and X {off:.1%}, circuit error {err:.0%}')
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
