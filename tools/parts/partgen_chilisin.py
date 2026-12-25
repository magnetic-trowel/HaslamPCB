# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for Chilisin MHCC / MHCI molded power chokes, from the series catalogue.

    python partgen_chilisin.py CATALOGUE.pdf [PART ...] [--out records/inductor]      (no part: every row without a record)

CATALOGUE.pdf is the 23-page "Molding Power Choke - MHCC/MHCI Series" sheet as LCSC hosts it (page 1: dimensions and land pattern of every
size, then one electrical table per size). Every number comes from the text of its row; the size's dimensions from the two tables of page 1
(read from the same text and checked against the rendered page). L and temperature rise against current are read from
the catalogue's two charts of the size (vector polylines, one colour per value). Their points are rounded to a grid of STEP page points, so a chart
that puts 0.1 uH beside 10 uH says nothing about the small values: a curve is kept only when half a step is at most COARSE of its nominal inductance.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from ratings import define
import figpanels
import figvec
import numpy as np
from bourns_figures import attach,attach_rise,even_axis
from scipy.optimize import linear_sum_assignment

ALONE = 0.11         # a curve starts this near to its value's nominal inductance, when it has to be told by that alone
COARSE = 0.03        # largest reading error of L (half a step) that a curve may have, fraction of the nominal value
CLEAR = 4.          # page points by which the labels must lie nearer to their curves than in any other pairing of the two
STEP = 0.75          # page points: grid on which the charts' points were rounded
URL = 'https://datasheet.lcsc.com/datasheet/pdf/9a8c88491c6eccf1203c96061e881ed6.pdf?productCode=C285744'
ROW = re.compile(r'^\s*(MH[CI][CI])(\d{5})-(\w+)-(R\d+A?)\s+([\d.]+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$')
DIM = re.compile(r'^\s*(\d{5})\s+([\d.]+)(?:±([\d.]+))?\s+([\d.]+)(?:±([\d.]+))?\s+([\d.]+)(?:±([\d.]+))?\s+([\d.]+)(?:±([\d.]+))?\s+([\d.]+)(?:±([\d.]+))?\s+(\d{5})\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$')


def read(pdf):
    text = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    dims,rows = {},{}
    for line in text.splitlines():
        m = DIM.match(line)
        if m and m[1]==m[12]:
            g = m.groups()
            dims[m[1]] = dict(A=float(g[1]),Atol=g[2],B=float(g[3]),Btol=g[4],C=float(g[5]),Ctol=g[6],D=float(g[7]),F=float(g[9]),pA=float(g[12]),pB=float(g[13]),pC=float(g[14]))
        m = ROW.match(line)
        if m:
            mpn = f'{m[1]}{m[2]}-{m[3]}-{m[4]}'
            if mpn in rows:
                raise ValueError(f'{mpn} appears twice')
            rows[mpn] = dict(size=m[2],L=float(m[5]),tol=int(m[6]),f=int(m[7]),rdc=float(m[8]),isat=float(m[9]),irms=float(m[10]),code=m[3])
    return dims,rows


def axis(labels,grid,lo,hi):
    """(position -> value, last value, largest residual). An axis from 0 to its last label at the frame's edges, or else the scale that fits its labels' grid lines."""
    try:
        top,res,said = even_axis(labels,grid,lo,hi)
        if not said:
            return (lambda p:(p-lo)/(hi-lo)*top),top,res
    except ValueError:
        pass
    a,b = min(lo,hi),max(lo,hi)
    mid = {}
    for p,t in labels:                               # the 0 of the other axis stands beside this one's
        if figpanels.NUM.fullmatch(t) and (t not in mid or min(abs(p-lo),abs(p-hi))<min(abs(mid[t]-lo),abs(mid[t]-hi))):
            mid[t] = p
    f = figpanels.fit([(p,t) for t,p in mid.items()],grid,a,b)
    if isinstance(f,str) or f['kind']!='linear':
        raise ValueError(str(f)[:300])
    return f['to'],max(f['ends']),f['res']


def even(points):
    """Points whose rounded currents fall together are taken as one, at the mean height."""
    out = []
    for x,y in points:
        if out and x<=out[-1][0]+1e-9:
            out[-1][1].append(y)
        else:
            out.append((x,[y]))
    return [(x,sum(ys)/len(ys)) for x,ys in out]


def figures(pdf,page,rows):
    """{mpn: dict(L=points, T=points, ytop, xtop, ttop, xres, step)} of the page's two spreadsheet charts: one colour per value in both. rows {mpn: row} of the page.
    The charts are polylines with their points rounded to STEP page points, so the reading error of L is half a step whatever the value."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    strokes = [(c,l) for _,c,w,ls in figvec._paths(svg) for l in ls if w>1.2 and c!='rgb(0%,0%,0%)']
    thin = [(c,l) for _,c,w,ls in figvec._paths(svg) for l in ls if w>.4 and c!='rgb(0%,0%,0%)']           # one curve goes on in a thin stroke
    got = {}
    for p in figpanels.panels(pdf,page):
        kind = 'L' if 'Inductance' in p['above'] else 'T' if 'Change' in p['above'] else None
        if not kind:
            continue
        x0,y0,x1,y1 = p['frame']
        tox,xtop,xres = axis(p['below'],p['vs'],x0,x1)
        toy,ytop,yres = axis(p['left'],p['hs'],y1,y0)
        colours = {}
        for c,l in strokes if kind=='L' else thin:
            if all(x0-1<x<x1+1 and y0-1<y<y1+1 for x,y in l):
                if l not in colours.setdefault(c,[]):          # some charts draw a line twice
                    colours[c].append(l)
        lines = [(c,even([(max(0.,tox(x)),toy(y)) for x,y in l])) for c,ls in colours.items() for l in figpanels.joined(ls,1.) if l[-1][0]-l[0][0]>.03*(x1-x0)]
        got[kind] = dict(xtop=xtop,ytop=ytop,xres=xres,yres=yres,inside={w[2] for w in p['words']},words=p['words'],at=lambda x,y,tox=tox,toy=toy:(tox(x),toy(y)),step=STEP/(y1-y0)*(toy(y0)-toy(y1)),lines=lines)
    if set(got)!={'L','T'}:
        raise ValueError(f'p. {page}: charts {sorted(got)}')
    by = sorted((m for m in rows if rows[m]['code'][:-1] in got['L']['inside']),key=lambda m:rows[m]['L'])
    curves = sorted(got['L']['lines'],key=lambda c:c[1][0][1])
    pairs = list(zip(by,curves))
    if len(by)!=len(curves):                         # small values run together at the bottom: only curves near one value alone are taken
        near = lambda m,l:abs(l[0][1]/rows[m]['L']-1)<ALONE
        pairs = [(m,k) for m in rows for k in curves if near(m,k[1]) and sum(near(n,k[1]) for n in rows if rows[n]['L']!=rows[m]['L'])==0 and sum(near(m,j[1]) for j in curves)==1 and rows[m]['code'][:-1] in got['L']['inside']]
    out = {}
    for m,(c,l) in pairs:
        if l[0][0]>.01*got['L']['xtop'] or abs(l[0][1]-rows[m]['L'])>.17*rows[m]['L']+got['L']['step']:
            raise ValueError(f"p. {page} {m}: curve starts at {l[0]}; all {[(round(k[1][0][1],3),rows[n]['L']) for n,k in pairs]}")
        hot = [t for d,t in got['T']['lines'] if d==c] if sum(d==c for d,_ in curves)==1 else []
        a,b,half = got['L'],got['T'],got['L']['step']/2
        out[m] = dict(L=l,T=hot[0] if len(hot)==1 else None,xtop=a['xtop'],ytop=a['ytop'],xres=a['xres'],yres=a['yres'],ttop=b['ytop'],tres=b['yres'],said=[],page=page,title='chart',half=half,
            where=f"p. {page}, chart \"Inductance vs DC Current\", curve {rows[m]['code'][:-1]} (told apart by its 0 A level and the labels in the chart)",
            where_T=f"p. {page}, chart \"Temperature Change vs DC Current\", the curve in the colour of {rows[m]['code'][:-1]} in the inductance chart",
            unc=f"±{half:.2g} µH ({half/rows[m]['L']:.1%} of nominal) and ±{.005*a['xtop']:.2g} A: vector polyline whose points are rounded to {STEP} page points; axis residual {max(a['xres'],a['yres']):.1%}",
            unc_T=f"±{max(b['step']/2,.005*b['ytop']):.2g} °C and ±{.005*b['xtop']:.2g} A: vector polyline whose points are rounded to {STEP} page points; axis residual {max(b['xres'],b['yres']):.1%}",
            note='The plotted curves are straight pieces between a few measured or computed points: do not extrapolate past their ends.')
    return out,rises(got['T'],rows,out,page)


def rises(chart,rows,known,page):
    """{mpn: dict(T=points, where_T, unc_T, ...) or a reason} of the temperature chart for the parts whose curve its label tells: every label stands at the end of its curve.

    The labels are given to the curves so that they lie nearest to their ends in sum. A pairing counts if every other one is CLEAR worse, if the colour
    of the part's curve in the inductance chart (known) says the same, or if the currents at 40 degC fit the table better than in the second-best pairing; a part for which the two contradict each other gets none."""
    parts = {r['code'][:-1]:m for m,r in rows.items()}
    label = [w for w in chart['words'] if w[2] in parts]
    lines = chart['lines']
    if not label or not lines:
        return {}
    ends = [l[-1] for _,l in lines]
    place = [chart['at'](w[0],w[1]) for w in label]
    wide,tall = (abs(a-b) for a,b in zip(chart['at'](1000,0),chart['at'](0,1000)))      # units per 1000 page points
    far = np.array([[1000*math.hypot((x-a)/wide,(y-b)/tall) for x,y in place] for a,b in ends])
    first = dict(zip(*linear_sum_assignment(far)))
    colour = {}
    for m,k in known.items():
        if k['T']:
            colour[m] = next(i for i,(_,l) in enumerate(lines) if l==k['T'])
    agreed = {i:j for i,j in first.items() if colour.get(parts[label[j][2]])==i}
    for i,j in agreed.items():
        keep = far[i,j]
        far[i,:],far[:,j] = 1e4,1e4
        far[i,j] = keep
    best = linear_sum_assignment(far)
    def miss(pairs):
        """How far the currents at 40 degC of the paired curves lie from the Irms of the table, which is defined there; inf if a curve ends before."""
        off = 0.
        for i,j in zip(*pairs):
            l = lines[i][1]
            at = next((a+(c-a)*(40-b)/(d-b) for (a,b),(c,d) in zip(l,l[1:]) if b<=40<d),None)
            off += abs(math.log(at/rows[parts[label[j][2]]]['irms'])) if at else math.inf
        return off
    out = {}
    for i,j in zip(*best):
        m = parts[label[j][2]]
        other = far.copy()
        other[i,j] = 1e5
        second = linear_sum_assignment(other)
        margin = other[second].sum()-far[best].sum()
        if m in colour and colour[m]!=i:
            out[m] = 'the label at the end of its curve and the colour of the curve in the inductance chart name different curves'
        elif i not in agreed and margin<CLEAR and not miss(best)<miss(second):
            out[m] = 'its label in the temperature-rise chart stands between the ends of two curves'
        else:
            out[m] = dict(T=lines[i][1],xtop=chart['xtop'],ttop=chart['ytop'],tres=chart['yres'],
                where_T=f"p. {page}, chart \"Temperature Change vs DC Current\", the curve whose end is labelled {label[j][2]}",
                unc_T=f"±{max(chart['step']/2,.005*chart['ytop']):.2g} °C and ±{.005*chart['xtop']:.2g} A: vector polyline whose points are rounded to {STEP} page points; axis residual {max(chart['xres'],chart['yres']):.1%}")
    return out


def code_L(code):
    c = code[:-1]
    return float(c.replace('R','.')) if 'R' in c else float(c[:2])*10**int(c[2])


def record(mpn,r,dims,source,fig=None,rise=None):
    d = dims[r['size']]
    if abs(code_L(r['code'])-r['L'])>1e-9 or r['code'][-1]!='M' or r['tol']!=20:
        raise ValueError(f'{mpn}: code and row disagree')
    series = mpn.split('-')[0]
    loc = f"p. {r.get('page','?')} electrical table of {series}, row {mpn}"
    q = lambda v,col,**k: dict(v,src='ds',loc=loc+f', {col} column',**k)
    A,B,C = d['A'],d['B'],d['C']
    top = round(C+float(d['Ctol'] or 0),3)              # the largest height the table allows
    length = f" ±{d['Btol']} (under the header 'B Max')" if d['Btol'] else ' max'
    tall = f" ±{d['Ctol']} (under the header 'C Max')" if d['Ctol'] else ' max'
    P = dict(
        inductance_uH=q(dict(typ=r['L']),'Inductance',cond=f"{r['f']} kHz, 0.5 V (Measure Equipment note), 0 A DC; tolerance ±{r['tol']} %"),
        inductance_tolerance_pct=q(dict(min=-r['tol'],max=r['tol']),'Tolerance',cond=f"{r['f']} kHz"),
        inductance_test_frequency_kHz=q(dict(typ=r['f']),'Test Frequency',cond='0.5 V'),
        inductance_test_level_V=dict(typ=0.5,cond=f"test signal at {r['f']} kHz (rms not stated)",src='ds',loc='table notes, "L: WK 3260B or WK 6500P, 100kHz 0.5V"'),
        dcr_mohm=q(dict(max=r['rdc']),'RDC (mΩ) Max',cond='maximum; the catalogue prints no typical value; temperature not stated'),
        isat_A=q(dict(typ=r['isat']),'Isat (A) Typ.',cond='typical DC current at which inductance drops 30 % from its value without current (table note); temperature not stated'),
        isat_30pct_A=q(dict(typ=r['isat']),'Isat (A) Typ.',cond='typical, 30 % inductance drop'),
        irms_A=q(dict(typ=r['irms']),'Irms (A) Typ.',cond='typical DC current for a 40 °C temperature rise from 25 °C ambient (table note); test board not stated'),
        irms_40K_rise_A=q(dict(typ=r['irms']),'Irms (A) Typ.',cond='typical, 40 °C rise from 25 °C ambient; test board not stated'),
        temperature_max_C=dict(min=-55,max=125,cond='operating temperature including self-temperature rise',src='ds',loc='table notes, Operating temperature range'),
        voltage_max_V=dict(max=30,cond='absolute maximum voltage, DC',src='ds',loc='table notes, "Absolute maximum voltage 30VDC"'))
    if d['Ctol']:
        P['body_thickness_mm'] = dict(min=round(C-float(d['Ctol']),3),typ=C,max=top,cond=f"C {C:g} ±{d['Ctol']} mm, printed under the header 'C Max'",src='ds',loc=f"p. 1 Shape and Dimensions, type {r['size']}")
    define(P,drop=30,rise=40)                           # notes under every electrical table
    pk = dict(name=f"{r['size']} ({B:g} x {A:g} mm, {series})",body_mm=[B,A,top],
        pins={'1':"winding terminal (not polarity marked; pin numbering is this record's convention)",'2':'winding terminal'},
        lands_mm=[[1,-d['pB']/2,0,d['pC'],d['pA']],[2,d['pB']/2,0,d['pC'],d['pA']]],src='ds',
        loc=(f"p. 1 Shape and Dimensions, type {r['size']}: B {B:g}{length} (length along the terminals) × A {A:g}"+(f" ±{d['Atol']}" if d['Atol'] else '')+f" mm, C {C:g}{tall} (height); body_mm holds A nominal, B "
             f"{'nominal' if d['Btol'] else 'maximum'} and the maximum height; "
             f"Recommended Pattern: A {d['pA']:g} (pad length across the terminal axis) × C {d['pC']:g} (pad width) mm, B {d['pB']:g} mm read as the pad centre distance from the drawing"))
    isat = r['isat']
    why = r['why_not']
    C_ = {'inductance_drop_vs_current':dict(x='current_A',y='drop_fraction',points=[[0.0,0.0],[isat,0.3]],cond='drop relative to the zero-current inductance; typical Isat',src='ds',loc=loc+', Isat column; table notes',method='table')}
    gaps = [dict(key='loss_model',reason='The catalogue gives no core-loss, AC-resistance or impedance data and no model.'),
            dict(key='srf_MHz',reason='Not published in the catalogue.'),
            dict(key='inductance_vs_current',reason=''+why+' Known: nominal at 0 A and the 30 % point of the table (inductance_drop_vs_current).'),
            dict(key='dcr_typ',reason='Only the maximum RDC is printed.'),
            dict(key='dcr_temperature_coefficient',reason='Not published.'),
            dict(key='inductance_vs_current_other_temperatures',reason='Not published.'),
            dict(key='inductance_vs_frequency',reason='Not published.'),
            dict(key='irms_20K_rise_A',reason='Only the 40 °C rise is tabulated; the curve of this value could not be told apart in the temperature-rise chart, or is not drawn.')]
    odd = [f'{n} {v:g} ±{t} mm under the header "{n} Max"' for n,v,t in (('B',B,d['Btol']),('C',C,d['Ctol'])) if t]
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer='Chilisin',**{'class':'inductor'},status='research record',
        summary=f"{r['L']:g} µH ±{r['tol']} % molded magnetically shielded power choke ({series}), {B:g} × {A:g} × {top:g} mm, DCR max {r['rdc']:g} mΩ, Isat {isat:g} A typ at 30 % drop, Irms {r['irms']:g} A typ at 40 °C rise; table values only.",
        family=f"Chilisin {series}, molded magnetically shielded power choke ('Molding Power Choke')",
        variants=[f"{mpn} (the suffix after the tolerance code is the 'Material' field of the ordering code, which the catalogue does not decode)"],sources=[source],package=pk,params=P,curves=C_,models=[],gaps=gaps,
        notes=['Isat and Irms are typical values (column headers "Typ."); RDC is a maximum. Test conditions are one note block per size table: the notes are the same on every size.',
               "Pin numbers are this record's convention; the catalogue drawing shows no start-of-winding mark.",
               'Table values only.'])
    if odd:
        rec['ambiguities'] = [dict(kind='document',keys=[],says='package.body_mm: the dimension table prints '+' and '.join(odd)+'.',used='body_mm holds B as printed, and the height with its tolerance added: the larger reading')]
    if fig:
        attach(rec,fig,isat,30,r['irms'])
    if 'temperature_rise_vs_current' not in rec['curves']:
        if isinstance(rise,dict):
            amb = attach_rise(rec,rise,r['irms'])
            if amb:
                rec['ambiguities'] = rec.get('ambiguities',[])+amb
            rec['summary'] = rec['summary'].replace('; table values only.','; temperature rise against current from the sheet\'s figure.')
            rec['notes'] = [n for n in rec['notes'] if not n.startswith('Table values only')]+['The plotted curves are straight pieces between a few measured or computed points: do not extrapolate past their ends.']
        else:
            next(g for g in rec['gaps'] if g['key']=='irms_20K_rise_A')['reason'] = 'Only the 40 °C rise is tabulated; '+(rise or "the catalogue's temperature-rise chart of this size draws no curve with this value's label")+'.'
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('pdf')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    a = ap.parse_args(argv)
    pdf = Path(a.pdf)
    dims,rows = read(pdf)
    missing_size = {r['size'] for r in rows.values()}-set(dims)
    if missing_size:
        print('FAILED: no dimensions for size',sorted(missing_size)); return 1
    # page of each row
    pages = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').split('\f')
    for mpn,r in rows.items():
        r['page'] = next(i for i,p in enumerate(pages,1) if re.search(re.escape(mpn)+r'\s',p))
    source = dict(id='ds',kind='datasheet',url=URL,revision='Chilisin "Molding Power Choke - MHCC/MHCI Series" catalogue, 23 pages, LCSC copy; no revision printed (PDF created 2012-11-07, modified 2017-03-22)',
                  retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    figs,rise = {},{}
    for page in sorted({r['page'] for r in rows.values()}):
        here = {m:r for m,r in rows.items() if r['page']==page}
        try:
            read_,got = figures(pdf,page,here)
            rise.update(got)
        except ValueError as e:
            print('CHART NOT READ:',e)
            read_ = {}
        for m,r in here.items():
            f = read_.get(m)
            r['why_not'] = "The catalogue's chart of this size does not draw or label this value, or draws it too close to another to tell them apart."
            if f and f['half']>COARSE*r['L']:
                r['why_not'] = f"The catalogue's chart of this size is too coarse for this value: its points are rounded to ±{f['half']:.2g} µH."
            elif f:
                figs[m] = f
    failed = 0
    for mpn in (a.parts or list(rows)):
        path = Path(a.out)/partlib.filename(mpn)
        if mpn not in rows or path.exists() and (not a.again or mpn=='MHCI06030-4R7M-R8'):      # that one was finished by hand before this generator
            if a.parts:
                print(mpn,'FAILED:','record exists' if path.exists() else 'not in the catalogue'); failed += 1
            continue
        try:
            rec = json.loads(json.dumps(record(mpn,rows[mpn],dims,source,figs.get(mpn),rise.get(mpn))))
        except ValueError as e:
            print(e); failed += 1; continue
        bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
        if bad:
            print(mpn,'FAILED:','; '.join(bad)); failed += 1; continue
        partlib.write(path,rec)
        print(mpn,rec['summary'])
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
