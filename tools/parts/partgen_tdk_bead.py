# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for TDK MPZ and MMZ chip beads from TDK's type sheets.

    python partgen_tdk_bead.py CACHE_DIR TYPE [PART ...] [--out records/ferrite_bead]

TYPE is a type sheet (MPZ1608); CACHE_DIR holds it as TYPE.pdf with its address in TYPE.pdf.url. Without PART every row of the ratings
table is written. Ratings come from the table; |Z|, R and X from the part's own figure, whose curves are vector paths (figvec.py). The
three curves must obey |Z|^2 = R^2 + X^2 and |Z| at 100 MHz must lie inside the rated tolerance. Rows and figures that find no partner
are printed.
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
import figcurves
import figvec
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS

# type: case, body L and W with tolerance, T (None: column of the table) with tolerance, land pad length, gap and width, unit of the current
# column, the page of the drawings. Read off the drawings of each sheet.
SHEETS = {
    'MPZ0603':('0201 (0603 metric)',(.6,.03),(.3,.03),(.3,.03),(.25,.3,.3),'mA',3),
    'MPZ1005':('0402 (1005 metric)',(1.,.05),(.5,.05),(.5,.05),(.5,.4,.5),'A',3),
    'MPZ1608':('0603 (1608 metric)',(1.6,.15),(.8,.15),(None,.15),(.6,.8,.8),'A',6),
    'MPZ2012':('0805 (2012 metric)',(2.,.2),(1.25,.2),(.85,.2),(.8,1.,1.2),'A',3),
    'MMZ1005':('0402 (1005 metric)',(1.,.05),(.5,.05),(.5,.05),(.5,.4,.5),'mA',6),
    'MMZ1608':('0603 (1608 metric)',(1.6,.15),(.8,.15),(None,.15),(.6,.8,.8),'mA',8),
    'MMZ2012':('0805 (2012 metric)',(2.,.2),(1.25,.2),(.85,.2),(.8,1.,1.2),'mA',6),
}
COLOURS = {'Z':0,'X':1,'R':2}       # the strongest of red, green, blue
# A at 125 C by the rated A, right end of the derating figure beside the table (flat up to 85 C, straight from there)
DERATED = {'MPZ0603':{1.9:1.5,1.6:1.25,1.2:.85,1.:.75},'MPZ1005':{3.:1.5,1.7:1.1,1.5:.9,1.2:.7},'MPZ2012':{6.:2.5,4.:2.,3.:1.5,2.5:1.,2.:1.,1.5:1.},
           'MPZ1608':{6.:2.,5.:2.,3.5:1.,3.:1.,2.3:1.,2.2:1.,2.:1.,1.8:1.,1.7:1.,1.5:1.,1.2:.5,1.:.5,.8:.5}}
FLOOR = .04                         # of the axis: a curve lower than this is not read
READ = .005                         # of the axis: reading error of a vector curve


def sig(v,n=4):
    return float(f'{v:.{n}g}')


def pages(pdf):
    return subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f')


def ratings(sheet,text):
    """{part: (page, ohm, minus, plus or None, DC ohm, A, T)} of the ratings tables."""
    thick,unit = SHEETS[sheet][3][0],SHEETS[sheet][5]
    out = {}
    for page,t in enumerate(text,1):
        for line in t.splitlines():
            m = re.match(rf'\s*([\d.]+)(?:\s*±([\d.]+)(%?)[^\s\d.%]?|(typ\.))\s+([\d.]+)\s+([\d.]+)\s+(?:([\d.]+)\s+)?({sheet}[A-Z]\d{{3}}[A-Z]{{2}}\w{{3}})\s*$',line)
            if m:
                z = float(m[1])
                d = None if m[4] else z*float(m[2])/100 if m[3] else float(m[2])
                if (m[7] is None)!=(thick is not None):
                    raise ValueError('thickness column: '+line)
                out[m[8]] = page,z,d,float(m[5]),float(m[6])/(1e3 if unit=='mA' else 1),float(m[7]) if m[7] else thick
            elif re.search(rf'{sheet}[A-Z]\d{{3}}[A-Z]{{2}}\w{{3}}\s*$',line) and re.match(r'\s*\d',line):
                print('row not matched:',line.strip())
    return out


def figures(pdf,npages,sheet):
    """{part number as printed over the figure: (page, axis top in ohm, {'Z','R','X': [(MHz, ohm)]})}"""
    out = {}
    for page in range(1,npages+1):
        words = list(figvec._words(str(pdf),page))
        names = [(x,y,t,left) for x,y,t,left,_ in words if re.fullmatch(sheet+r'[A-Z]\d{3}[A-Z]{1,2}\w*',t)]
        found = figvec.figures(str(pdf),page,tol=.02)
        ends,mine = {},{}
        for f in found:
            x0,y0,x1,y1 = f['frame']
            above = [(y0-y,t) for x,y,t,left in names if 0<y0-y<22 and x0-40<left<x0+20]
            tops = [(abs(y-y0),float(t)) for x,y,t,_,r in words if re.fullmatch(r'\d+',t) and abs(y-y0)<4 and x0-26<x and r<x0+1]
            labels = {t for x,y,t,_,_ in words if y1-1<y<y1+18 and x0-12<x<x1+18 and re.fullmatch('10*',t)}
            if not above or not tops:
                continue
            if len(labels&{'1','10','100','1000','10000'})<4 or labels&{'100000'}:
                print(f'{min(above)[1]}: frequency axis is not 1 to 10000 MHz',sorted(labels))
                continue
            key = (page,(x0+x1)/2,(y0+y1)/2)
            ends[key] = ('log!',1.,1e4),('linear',0.,min(tops)[1])
            mine[key] = min(above)[1]
        if not ends:
            continue
        for f in figvec.figures(str(pdf),page,tol=.02,ends=ends):
            x0,y0,x1,y1 = f['frame']
            name = next((n for (_,x,y),n in mine.items() if x0<x<x1 and y0<y<y1),None)
            if name is None:
                continue
            if 'limits' not in f:
                out[name] = page,None,None,None,f.get('error') or 'axes not understood'
                continue
            top = f['limits'][3]
            got,bad = {},None
            for k,i in COLOURS.items():
                rgb = lambda c:[float(v) for v in re.findall(r'([\d.]+)%',c)]
                part = dict(f,traces=[t for t in f['traces'] if len(set(rgb(t['colour'])))>1 and max(range(3),key=rgb(t['colour']).__getitem__)==i])
                pts = sorted({sig(x,5):(x,y) for t in part['traces'] for x,y in t['points']}.values())
                if len(pts)<8:
                    bad = f'curve {k} has {len(pts)} points'
                    break
                reach = sorted((t['points'][0][0],t['points'][-1][0]) if t['points'][0][0]<=t['points'][-1][0] else (t['points'][-1][0],t['points'][0][0]) for t in part['traces'])
                end = reach[0][1]
                for a,b in reach[1:]:
                    if a>1.25*end:
                        bad = bad or f'curve {k} has a hole from {end:.3g} to {a:.3g} MHz'
                    end = max(end,b)
                up = down = back = 0          # a sharp resonance whose drawn line folds back on itself
                for _,v in pts[:pts.index(max(pts,key=lambda q:q[1]))+1]:
                    up = max(up,v)
                    back = max(back,up-v)
                for _,v in pts[:pts.index(max(pts,key=lambda q:q[1])):-1]:
                    down = max(down,v)
                    back = max(back,down-v)
                if k!='X' and back>.02*top:
                    bad = bad or f'curve {k} folds back at its peak: too sharp a resonance to read'
                got[k] = pts,part
            if name in out:
                raise ValueError(f'{name}: two figures')
            out[name] = page,top,{k:v[0] for k,v in got.items()},f,bad
    return out


def at(pts,f):
    if not pts[0][0]<=f<=pts[-1][0]:
        return None
    for (a,b),(c,d) in zip(pts,pts[1:]):
        if a<=f<=c:
            return d if c<a*(1+1e-9) else b+(d-b)*math.log(f/a)/math.log(c/a)


def figure_facts(P,C,notes,curve,top,z,d,floc,maker):
    """Curves and figure values of one bead from its read Z, R and X; top = ohm at the top of the axis, z and d = rated ohm at 100 MHz and
    its tolerance (None: typical only). Returns the largest disagreement of |Z| with R and X, relative to the axis."""
    unc = f'+-{sig(READ*top,2):g} ohm ({READ:.1%} of the axis)'
    Z,R,X = curve['Z'],curve['R'],curve['X']
    worst = 0
    for f in (2*1.25**k for k in range(33)):
        v = [at(c,f) for c in (Z,R,X)]
        if None not in v:
            worst = max(worst,abs(v[0]-math.hypot(v[1],v[2]))/top)
    if worst>.04:
        raise ValueError(f'|Z|, R and X of the figure disagree by {worst:.1%} of the axis')
    z100 = at(Z,100.)
    if d is not None and abs(z100-z)>d*1.02+READ*top or d is None and abs(z100-z)>.3*z:
        raise ValueError(f'the figure gives {z100:.3g} ohm at 100 MHz, the table {z:g}')
    if abs(z100/z-1)>.1:
        notes.append(f'The |Z| curve gives {sig(z100,3):g} ohm at 100 MHz, the table {z:g} ohm: both are {maker}\'s, '+('the difference is inside the tolerance.' if d is not None else 'the table states no tolerance.'))
    floor = min(FLOOR*top,.9*z100)
    for key,k,pts in (('impedance','Z',Z),('resistance','R',R),('reactance','X',X)):
        high = [i for i,(f,v) in enumerate(pts) if v>=floor]
        pts = pts[high[0]:high[-1]+1]
        points = figcurves.thin_for_readers(pts,READ*top)
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=points,cond=f'temperature and DC bias not stated; parts of the curve below {sig(floor,2):g} ohm not read; straight lines between the points, over f or log f, keep the uncertainty',
                                      src='sheet',loc=floc+f', curve {k}',method='digitized',uncertainty=unc)
    C['reactance_vs_frequency']['note'] = 'The figure shows positive (inductive) reactance only; above the zero crossing the size follows from |Z| and R.'
    peak = max(Z,key=lambda p:p[1])
    if peak[0]<.95*Z[-1][0]:
        P['srf_MHz'] = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc=floc+', maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    if Z[-1][0]>1000:
        P['impedance_1GHz_ohm'] = dict(typ=sig(at(Z,1000.),3),cond='1 GHz, temperature not stated',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=unc)
    return worst


def record(sheet,part,row,fig,pdf,text):
    case,(L,dL),(W,dW),(_,dT),(pad,gap,width),unit,drawn = SHEETS[sheet]
    page,z,d,dcr,amps,T = row
    fpage,top,curve,_,wrong = fig
    if wrong:
        raise ValueError(wrong)
    series = sheet[:3]
    power = series=='MPZ'
    raw = pdf.read_bytes()
    date = re.search(r'\b(20[12]\d{5})\b','\n'.join(text))[1]
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(raw).hexdigest(),
                revision=f'TDK {sheet} type sheet, {date[:4]}-{date[4:6]}-{date[6:]}')]
    loc,floc = f'p. {page} characteristics specification table, row {part}',f'p. {fpage} "Z, X, R vs. frequency", figure of this part'
    P,C,notes = {},{},[]
    P['impedance_100MHz_ohm'] = dict(typ=z,**(dict(min=sig(z-d),max=sig(z+d)) if d is not None else {}),cond='100 MHz, temperature not stated',src='sheet',loc=loc)
    P['dcr_mohm'] = dict(max=sig(dcr*1e3),cond='DC, temperature not stated',src='sheet',loc=loc)
    said = 'up to 85 °C product temperature, derated above (rated_current_125C_A)' if power else 'the sheet states no temperature and no derating'
    P['rated_current_A'] = dict(max=sig(amps),cond='DC; '+said,src='sheet',loc=loc)
    if power:
        full = max(DERATED[sheet])
        P['rated_current_125C_A'] = dict(max=DERATED[sheet][sig(amps)],cond='DC, product temperature 125 °C (self-heating included); straight line from the rated current at 85 °C',src='sheet',
                                         loc=f'p. {page} "Rated current vs. temperature characteristics (derating)"',method='digitized',uncertainty=f'+-{sig(.005*full):g} A')
    where = 'p. 1 features, operating temperature range' if sheet!='MMZ2012' else 'p. 3 temperature range table (Chinese edition of the sheet)'
    if not re.search(r'[–-]55 to \+125',text[0 if sheet!='MMZ2012' else 2]):
        raise ValueError('temperature range')
    P['temperature_min_C'] = dict(min=-55.,cond='operating temperature',src='sheet',loc=where)
    P['temperature_max_C'] = dict(max=125.,cond='operating temperature',src='sheet',loc=where)

    worst = figure_facts(P,C,notes,curve,top,z,d,floc,'TDK')
    flat = re.sub(r'\s+',' ',text[drawn-1])
    for v,t in ((L,dL),(W,dW),(T,dT)):
        if not re.search(rf'(?<![\d.]){v:g}(\.0)?±{t:g}(?!\d)',flat):
            raise ValueError(f'{v:g}±{t:g} is not on the drawing page')
    for n,v,t in (('length',L,dL),('width',W,dW),('thickness',T,dT)):
        P[f'body_{n}_mm'] = dict(min=sig(v-t),typ=v,max=sig(v+t),cond='',src='sheet',loc=f'p. {drawn} shape and dimensions')
    wide = '; the pattern may be wider than the solder resist opening, dimension d of the table beside it, by rated current and copper thickness' if sheet=='MPZ0603' else ''
    c = sig((gap+pad)/2)
    package = dict(name=case,body_mm=[L,W,sig(T+dT)],pins=dict(TWO_ENDS),lands_mm=[[1,-c,0,pad,width],[2,c,0,pad,width]],src='sheet',loc=f'p. {drawn} recommended land pattern: pads {pad:g} long and {width:g} wide, gap {gap:g} mm'+wide+'; body height: the maximum')
    use = 'for power lines' if power else 'for signal lines'
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='TDK',**{'class':'ferrite_bead'},status='research record',
               summary=f'TDK {sheet} chip bead {use}, {z:g} ohm at 100 MHz, {sig(amps):g} A, {sig(dcr*1e3):g} mohm maximum, {case}',
               family=f'TDK {series} chip bead {use}, material {part[7]}',sources=src,package=package,params=P,curves=C,
               gaps=[dict(key='impedance_vs_dc_bias',reason='the type sheet has no curve or value under DC current')],notes=notes+['Generated by partgen_tdk_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%} at its low end, where the drawn curve falls faster with falling frequency than a passive inductance can.')
    return rec,worst,err


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('sheet',choices=SHEETS)
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/f'{a.sheet}.pdf'
    text = pages(pdf)
    rows,figs = ratings(a.sheet,text),figures(pdf,len([t for t in text if t.strip()]),a.sheet)
    print(f'{a.sheet}: {len(rows)} rows, {len(figs)} figures')
    failed = 0
    used = set()
    for part in a.parts or rows:
        try:
            name = [n for n in figs if part.startswith(n)]
            if len(name)!=1:
                raise ValueError(f'{len(name)} figures')
            used.add(name[0])
            rec,worst,err = record(a.sheet,part,rows[part],figs[name[0]],pdf,text)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        print(f'{part}: |Z| against R and X within {worst:.1%} of the axis, circuit error {err:.0%}')
    if not a.parts:
        for n in sorted(set(figs)-used):
            print('figure without a row:',n)
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
