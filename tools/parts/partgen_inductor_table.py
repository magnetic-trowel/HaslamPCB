# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for power inductors of many makers from their printed tables.

    python partgen_inductor_table.py CACHE_DIR [SHEET ...] [--out DIR] [--again] [--list]

Each data sheet is one declaration in inductor_sheets.py: where the file lies below CACHE_DIR, the table's columns in order, the definitions its notes give, the body and
the land pattern read from the rendered drawing. A row is taken only if it has exactly the declared columns; every line that names a part but does not fit is printed. The
inductance code in the part number must agree with the row, and phrases the declaration relies on (`says`) must be printed on their page.
Figures are read by sheetfigs.py (one panel per part) and seriesfig.py (declared charts). What was not read is a gap with its reason; every declaration must state one or have figures.

The library holds a selection of each long series, since every run loads it: the first and last value, both sides of a change of size or tolerance, one value per E3 step (per
E6 step where that leaves less than 6), the parts whose curves were read, and the parts in NAMED (inductor_sheets.py). The declarations read the full tables; --list prints
them. To bring back a part that was thinned out, add its name to NAMED and run its sheet; records that exist are not touched.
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

import seriesfig
import sheetfigs

NUM = r'\d+(?:\.\d+)?|\.\d+'
E3,E6 = (1,2.2,4.7),(1,1.5,2.2,3.3,4.7,6.8)
CASE = dict(typ='typ',max='max',min='min')


def tidy(text):
    """The page text with full-width characters, slashed zeros and split tolerances made plain."""
    text = text.translate({c:c-0xFEE0 for c in range(0xFF01,0xFF5F)}).replace('Ø','0').replace('−','-').replace('–','-').replace('µ','μ').replace('　',' ')
    text = re.sub(r'(?<=\d),(?=\d{3}\b)','',text)
    text = re.sub(r'\+/-|\+/−','±',text)
    return re.sub(r'\s*±\s*(\d+)\s*%?',r' ±\1% ',text)


def pages(pdf,crop=None):
    """The text of every page; crop: (x, y, width, height[, words to drop]) in points, the part of the pages the table stands in; the words are a pattern, for a watermark."""
    if crop:
        return cropped(pdf,crop)
    return [tidy(p) for p in subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').split('\f')]


def cropped(pdf,crop):
    """Lines of the words that start inside the box, page by page: words whose middles lie within 2.5 points are one line."""
    x,y,w,h,*drop = crop
    out = []
    html = subprocess.run(['pdftotext','-bbox',str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    for page in html.split('<page ')[1:]:
        lines = []
        words = re.findall(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',page)
        for a,b,c,d,t in sorted(words,key=lambda v:(float(v[1])+float(v[3]),float(v[0]))):
            a,mid = float(a),(float(b)+float(d))/2
            if x<=a<x+w and y<=mid<y+h and not (drop and re.fullmatch(drop[0],t)):
                if not lines or mid-lines[-1][0]>2.5:
                    lines.append((mid,[]))
                lines[-1][1].append((a,t))
        out.append(tidy('\n'.join('  '.join(t for _,t in sorted(l)) for _,l in lines).replace('&lt;','<').replace('&gt;','>').replace('&amp;','&')))
    return out


def squeezed(text):
    return re.sub(r'\s+','',text)


def code_uH(code):
    """Inductance of a part-number code: 101 and 4R7 and R47 in µH, 1N5 not used here."""
    if 'R' in code:
        return float(code.replace('R','.'))
    if '.' in code:
        return float(code)
    if not re.fullmatch(r'\d{3}',code):
        raise ValueError(f'inductance code {code}')
    return int(code[:2])*10.**int(code[2])


def value(token,scale):
    """A printed number: the suffix m is a thousandth, K a thousand and M a million of the column's unit."""
    m = re.fullmatch(rf'({NUM})(m|K|k|M)?',token)
    if not m:
        raise ValueError(f'not a number: {token}')
    return float(f"{float(m[1])*scale*dict(m=1e-3,K=1e3,k=1e3,M=1e6).get(m[2],1):.9g}")


def inductance(token,scale):
    m = re.fullmatch(rf'({NUM})(μH|uH|mH|H)?',token)
    if not m:
        raise ValueError(f'not an inductance: {token}')
    return float(f"{float(m[1])*(dict(mH=1e3,H=1e6).get(m[2],1) if m[2] else scale):.9g}")


SCALE = dict(dcr_mohm='dcr',isat_A='amp',irms_A='amp',rated_current_A='amp',isat_rated_A='amp',irms_rated_A='amp',srf_MHz='srf',q_test_frequency_kHz='fq',inductance_test_frequency_kHz='ft')
SHORT = dict(dcr='dcr_mohm',isat='isat_A',irms='irms_A',rated='rated_current_A',isat_rated='isat_rated_A',irms_rated='irms_rated_A',srf='srf_MHz',q='q_ratio',fq='q_test_frequency_kHz',k='core_flux_k_factor_G_per_uH_A',ft='inductance_test_frequency_kHz')


def rows(sheet,text):
    """[(name, match, page, {key: {field: value}})] of the table rows, and the lines that name a part but do not fit."""
    out,odd = {},[]
    unit = dict(dict(dcr=1.,amp=1.,srf=1.,fq=1.,ft=1.,L=1.),**sheet.get('unit',{}))
    names = re.compile(sheet['name'])
    for n,page in enumerate(text,1):
        if 'pages' in sheet and n not in sheet['pages']:
            continue
        for line in page.splitlines():
            for bad,good in sheet.get('fix',()):
                line = re.sub(bad,good,line)
            m = names.search(line)
            if not m:
                if re.search(sheet.get('near') or (rf"{re.escape(sheet['series'])}\w*-\s*\w+\s.*\d" if isinstance(sheet['series'],str) else '(?!)'),line) and not re.search(sheet.get('quiet','(?!)'),line):
                    odd.append((n,' '.join(line.split())+'  [name not understood]'))
                continue
            rest = re.sub(r'(?<=[\d.])\s+m(?=\s|$)','m',re.sub(r'[()\[\]*]',' ',line[m.end():]))
            tokens = re.sub(rf'({NUM})\s+([μum]H)\b',r'\1\2',rest).split()
            tokens = [re.sub(r'(?<=\d)(?:mΩ|Ω|MHz|A|kHz)$','',t) for t in tokens]
            cols = sheet['cols']
            if len(tokens)!=len(cols):
                if 'quiet' in sheet and re.search(sheet['quiet'],line):
                    continue
                odd.append((n,' '.join(line.split()))); continue
            got = {}
            try:
                for col,tok in zip(cols,tokens):
                    if col=='skip' or (tok in ('-','--','—') and col.startswith('?')):
                        continue
                    col = col.lstrip('?')
                    if col=='L':
                        got['L'] = inductance(tok,unit['L'])
                    elif col=='tol':
                        got['tol'] = int(re.fullmatch(r'±?(\d+)%?',tok)[1])
                    elif col[0]=='#':           # a dimension of this row, for the body and lands functions
                        got.setdefault('dim',{})[col[1:]] = value(tok,1.)
                    else:
                        key,field = col.split('.')
                        key = SHORT.get(key,key)
                        kind = SCALE.get(key) or ('amp' if key.endswith('_A') else None)
                        got.setdefault(key,{})[field] = value(tok,unit.get(kind,1.) if kind else 1.)
            except (ValueError,TypeError) as e:
                if 'quiet' in sheet and re.search(sheet['quiet'],line):
                    continue
                odd.append((n,f"{' '.join(line.split())}  [{e}]")); continue
            name = sheet['mpn'](m) if 'mpn' in sheet else m[0].strip(' □')
            said = float(f"{code_uH(m['code'])*sheet.get('codeunit',1.):.9g}") if 'code' in m.groupdict() else got['L']
            got.setdefault('L',said)
            if abs(said-got['L'])>sheet.get('codenear',1e-6)*said:       # codenear: how far a maker's rounded code may stand from the table
                odd.append((n,f"{' '.join(line.split())}  [name says {said:g} µH]")); continue
            if 'tol' not in got:
                tol = sheet['tol']
                got['tol'] = tol[m['tol']] if isinstance(tol,dict) else tol(got) if callable(tol) else tol
            if name in out:
                if out[name][2]!=got:
                    odd.append((n,f'{name}: second row differs'))
                continue
            out[name] = (m,n,got)
    return [(k,*v) for k,v in out.items()],odd


def sane(table,sheet):
    """Problems of a table: maximum below typical, and a part whose resistance or current stands off its neighbours (a digit lost or a column shifted)."""
    bad = []
    for name,_,_,g in table:
        for k,v in g.items():
            if isinstance(v,dict) and 'typ' in v and 'max' in v and k=='dcr_mohm' and v['max']<v['typ']:
                bad.append(f'{name}: {k} maximum {v["max"]} below typical {v["typ"]}')
        for a,b in (('isat_rated_A','isat_A'),('irms_rated_A','irms_A')):
            if a in g and b in g and g[a]['max']>g[b]['typ']:
                bad.append(f'{name}: {a} {g[a]["max"]} above {b} {g[b]["typ"]}')
    for key,power in (('dcr_mohm',1),('isat_A',-.5),('irms_A',-.5),('rated_current_A',-.5)):
        series = {}
        for name,m,_,g in table:
            if key in g:
                series.setdefault((sheet.get('group',lambda m:'')(m)),[]).append((g['L'],next(iter(g[key].values())),name))
        for s in series.values():
            s.sort()
            for (l0,a,_),(l1,b,name),(l2,c,_) in zip(s,s[1:],s[2:]):
                if l0<l1<l2:
                    want = math.log(a)+(math.log(c)-math.log(a))*math.log(l1/l0)/math.log(l2/l0)
                    if abs(math.log(b)-want)>sheet.get('jump',.45):
                        bad.append(f'{name}: {key} {b:g} stands off its neighbours {a:g} and {c:g}')
    return bad


def spread(table,few=8,least=6,group=lambda m:'',state=lambda r:None,named=()):
    """The rows kept of each group. All of a short one (up to `few`). Else the first and last value, the values on both sides of a change of `state` (body, land pattern,
    tolerance), those `named`, and the value nearest to each step of E3, or of E6 where E3 leaves less than `least`. Of rows with one inductance the first is kept."""
    out,groups = [],{}
    for r in table:
        groups.setdefault(group(r[1]),[]).append(r)
    for g in groups.values():
        if len(g)<=few:
            out += g; continue
        first = {}
        for r in g:
            first.setdefault(r[3]['L'],r)
        have = sorted(first)
        must = {have[0],have[-1]}|{L for a,b in zip(have,have[1:]) if state(first[a])!=state(first[b]) for L in (a,b)}
        for steps in (E3,E6):
            near = {(w,min(have,key=lambda L:abs(math.log(L/w)))) for w in (s*10.**d for d in range(-2,6) for s in steps)}
            kept = must|{L for w,L in near if abs(math.log(L/w))<.2}
            if len(kept)>=least:
                break
        out += [r for r in g if (r[3]['L'] in kept and r is first[r[3]['L']]) or r[0] in named]
    return out


def state(sheet):
    """What a change of size or rating shows in, for a row of this sheet."""
    of = lambda v,r:v(r[1],r[3]) if callable(v) else v
    return lambda r:(of(sheet['body'],r),of(sheet.get('lands'),r),r[3]['tol'])


def number(x):
    return f'{x:.6g}'


def frequency(sheet,L):
    f = sheet.get('freq')
    if isinstance(f,(int,float,str)) or f is None:
        return f
    return next(k for top,k in f if L<=top*(1+1e-9))


def heating(body,g):
    """I²R at the heating or rated current over the surface of the body, mW/cm²; sheets print 3 to 2300, so a factor 1000 in a unit shows."""
    first = lambda k:next(iter(g[k].values()),None) if k in g else None
    i,r = first('irms_A') or first('irms_rated_A') or first('rated_current_A'),first('dcr_mohm')
    l,w,h = body
    return i*i*r/(2*(l*w+l*h+w*h)/100) if i and r else None


def undrawn(charts,L,bad,heat):
    """Why a part of L µH has no curve from the charts of its sheet; bad: what the reader refused, per chart."""
    charts = [(c,b) for c,b in zip(charts,bad) if bool(c.get('heat'))==heat]
    what = 'the temperature rise' if heat else 'L'
    for c,b in charts:
        if L in c['labels']:
            return f"The sheet draws {what} against current for this value (p. {c['page']}), but the curve was not taken: {c.get('skip',{}).get(L) or b}."
    drawn = sorted({v for c,_ in charts for v in c['labels']}|{v for c,_ in charts for v in c.get('also',())})
    pages = ' and '.join(str(p) for p in sorted({c['page'] for c,_ in charts}))
    return f"The sheet draws {what} against current for {', '.join(f'{v:g}' for v in drawn)} µH only (p. {pages})."


def record(sheet,name,m,page,g,source,figure,shared=(),nocurve=None,noheat=None):
    L,tol = g['L'],g['tol']
    tol = tol if isinstance(tol,tuple) else (-tol,tol)
    loc = f'p. {page}, {sheet.get("table","specification table")}, row {name}'
    head = sheet.get('heads',{})
    q = lambda v,col,**k: dict(v,src='ds',loc=f'{loc}, {col}',**k)
    f,level = frequency(sheet,L),sheet.get('level')
    if f=='q':
        f = g['q_test_frequency_kHz']['typ']
    if 'inductance_test_frequency_kHz' in g:
        f = g.pop('inductance_test_frequency_kHz')['typ']
    test = ', '.join(([f'{f:g} kHz'] if f else [])+([f'{level:g} V'] if level else [sheet['current']] if 'current' in sheet else [])) or 'test frequency not stated'
    said = f'{tol[1]:g}' if -tol[0]==tol[1] else f'{tol[0]:g}/+{tol[1]:g}'
    P = dict(inductance_uH=q(dict(typ=L),head.get('L','Inductance'),cond=f'{test}; no DC bias; tolerance {"±" if "/" not in said else ""}{said} %'),
             inductance_tolerance_pct=q(dict(min=tol[0],max=tol[1]),sheet.get('tolcol','Inductance, tolerance'),cond=test))
    if f:
        P['inductance_test_frequency_kHz'] = q(dict(typ=f),sheet.get('freqcol','test condition of the inductance'),cond=f'{level:g} V' if level else sheet.get('current','test level not stated'))
    if level:
        P['inductance_test_level_V'] = q(dict(typ=level),sheet.get('freqcol','test condition of the inductance'),cond=f'{sheet.get("rms","rms not stated")}, at {f:g} kHz')
    drop,rise = (sheet[k](g) if callable(sheet.get(k)) else sheet.get(k) for k in ('drop','rise'))
    of,ta = sheet.get('of','initial'),sheet.get('ta')
    amb = f'at {ta} °C' if ta else 'ambient temperature not stated'
    heat = sheet.get('rise_amb',amb)            # ambient of the heating current where it differs from that of the saturation current
    left = 'initial (0 A)' if of=='initial' else 'nominal'
    marks = lambda v,paired=False:'; typical' if paired or ('typ' in v and sheet.get('typical')) else '' if len(v)>1 or 'max' in v or 'min' in v else '; column not marked typ or max'
    says = {
        'dcr_mohm':lambda v:sheet['dcr_ta'] if isinstance(sheet.get('dcr_ta'),str) else f"at {sheet['dcr_ta']} °C" if sheet.get('dcr_ta') else 'measuring temperature not stated',
        'isat_A':lambda v:f"DC current at which the inductance falls {drop} % from its {left} value, {amb}"+marks(v,'isat_rated_A' in g),
        'isat_rated_A':lambda v:f"DC current at which the inductance falls {drop} % from its {left} value, {amb}; the column's rated (maximum) figure",
        'irms_A':lambda v:f"DC current for a temperature rise of {rise} °C, {heat}"+marks(v,'irms_rated_A' in g)+'; test board not stated'*(not sheet.get('board'))+('; '+sheet['board'] if sheet.get('board') else ''),
        'irms_rated_A':lambda v:f"DC current for a temperature rise of {rise} °C, {heat}; the column's rated (maximum) figure",
        'rated_current_A':lambda v:sheet['rated'],
        'srf_MHz':lambda v:'self-resonant frequency'+('; minimum' if 'min' in v else f"; {sheet['srf_typ'] if isinstance(sheet['srf_typ'],str) else 'typical'}" if sheet.get('srf_typ') else '; column not marked typ or min'),
        'q_ratio':lambda v:f"at {g['q_test_frequency_kHz']['typ']:g} kHz" if 'q_test_frequency_kHz' in g else sheet.get('qcond','test frequency not stated'),
        'core_flux_k_factor_G_per_uH_A':lambda v:'Bp-p (gauss) = K x L (µH) x ΔI (A, peak to peak)',
        'q_test_frequency_kHz':lambda v:'test frequency of q_ratio'}
    order = [k for k in ('dcr_mohm','isat_A','isat_rated_A','irms_A','irms_rated_A','rated_current_A') if k in g]
    for k in order+[k for k in g if k not in order and k not in ('L','tol','Lbias','dim')]:
        v = g[k]
        cond = says[k](v) if k in says else sheet['conds'][k]
        cond = cond(g) if callable(cond) else cond
        P[k] = q(v,head.get(k,sheet['cols'] and k.rsplit('_',1)[0]),cond=cond)
    if 'isat_A' in g and drop:
        P[f'isat_{drop:g}pct_A'] = dict(P['isat_A'],typ=g['isat_A']['typ']) if 'typ' in g['isat_A'] else dict(P['isat_A'])
    if 'irms_A' in g and rise:
        P[f'irms_{rise:g}K_rise_A'] = dict(P['irms_A'])
    define(P,drop=drop,rise=rise,of=of if of=='nominal' else 'zero-current')
    fixed = sheet.get('facts',{})
    for k,(v,where,cond) in fixed.items():
        P[k] = dict(v,src='ds',loc=where,cond=cond)
    # package
    body = sheet['body'](m,g) if callable(sheet['body']) else sheet['body']
    lands = sheet.get('lands')
    lands = lands(m,g) if callable(lands) else lands
    dim = sheet['dim'](m,g) if callable(sheet['dim']) else sheet['dim']
    pk = dict(name=sheet['package'](m) if callable(sheet['package']) else sheet['package'],body_mm=list(body),pins={'1':"winding terminal (pin numbering is this record's convention)",'2':'winding terminal'},src='ds')
    if lands:
        overall,gap,width = lands
        pad = round((overall-gap)/2,4)
        x = round((overall+gap)/4,4)
        pk['lands_mm'] = [[1,-x,0,pad,width],[2,x,0,pad,width]]
        dim += f"; land pattern: two {pad:g} × {width:g} mm pads, {overall:g} mm overall, {gap:g} mm between them"
    pk['loc'] = dim
    load = heating(body,g)
    if load and not 1<load<5000:
        raise ValueError(f'{load:.3g} mW per cm² of surface at the rated current: a unit of the DCR or current column is likely wrong')
    C = {}
    if 'isat_A' in g and drop and 'typ' in g['isat_A']:
        C['inductance_drop_vs_current'] = dict(x='current_A',y='drop_fraction',points=[[0.,0.],[g['isat_A']['typ'],drop/100]],cond=f'drop relative to the {left} inductance, {amb}',src='ds',loc=f"{loc}, {head.get('isat_A','isat')}",method='table')
    family = sheet['family'](m) if callable(sheet['family']) else sheet['family']
    rec = dict(schema=partlib.SCHEMA,mpn=name,manufacturer=sheet['maker'],**{'class':'inductor'},status='research record',summary='',family=family,sources=[source],package=pk,params=P,curves=C,models=[],gaps=[],notes=list(sheet.get('notes',[])))
    if sheet.get('variants') and sheet['variants'](m):
        rec['variants'] = sheet['variants'](m)
    doubts = []
    nocurve = nocurve or sheet.get('nocurve')
    if figure and figure['L'] and not .7<figure['L'][figure['t0']][0][1]/L<1.35:
        nocurve = f"The panel under this part's name (p. {figure['page']}) starts at {figure['L'][figure['t0']][0][1]:.3g} µH, not at this part's inductance; it was not used."
        noheat = f"The panel under this part's name (p. {figure['page']}) is that of another inductance; its temperature rise curve was not used either."
        figure = None
    if 'Lbias' in g:            # a second inductance column: the inductance at the rated current
        i,l = next(iter(g[sheet['bias']].values())),g['Lbias']['typ']
        C['inductance_vs_current'] = dict(x='current_A',y='inductance_uH',points=[[0.,L],[i,l]],cond=f'{amb}; the two values of the table, nothing known between them; {sheet["biastol"]}',src='ds',loc=f'{loc}, L columns',method='table')
    for curve,chart,hot in shared:
        key,part = ('irms_A',rise) if chart.get('heat') else ('isat_A',drop)
        limit = next(((g[key][k],w) for k,w in (('typ','typical' if sheet.get('typical') else 'the'),('max','maximum'),('min','minimum')) if k in g.get(key,{})),(None,''))
        doubts += seriesfig.attach(rec,curve,chart,part,*((None,'') if hot else limit),hot)
    if figure:
        doubts += sheetfigs.attach(rec,figure,drop or sheet['rated_drop'],g.get('isat_A',g.get('isat_rated_A',{})).get('typ'),rise or sheet['rated_rise'])
    gaps = []
    if 'rated_current_A' in P:
        d,r = sheet.get('rated_drop'),sheet.get('rated_rise')
        for k,at,fig in (('isat_A',f'{d} % drop',f'isat_{d}pct_figure_A'),('irms_A',f'{r} °C rise',f'irms_{r}K_figure_A')):
            if k not in P:
                gaps.append(dict(key=k,reason=f"The sheet gives one rated current only ({sheet['why']}): rated_current_A."+(f" The figure puts the {at} at {fig}." if fig in P else '')))
    for k in ('isat_A','irms_A'):
        if k not in P and not any(x['key']==k for x in gaps):
            gaps.append(dict(key=k,reason=sheet['absent'][k]))
    if 'dcr_mohm' not in P:
        gaps.append(dict(key='dcr_mohm',reason=sheet['absent']['dcr_mohm']))
    if 'srf_MHz' not in P:
        gaps.append(dict(key='srf_MHz',reason='Not published in the data sheet.'))
    if 'temperature_max_C' not in P:
        gaps.append(dict(key='temperature_max_C',reason='The data sheet states no operating temperature range.'))
    if 'inductance_vs_current' not in C:
        why = nocurve
        if not why:
            raise ValueError('no curve of L, and no reason declared')
        gaps.append(dict(key='inductance_vs_current',reason=why+(f" Known: the {drop:g} % drop point of the table." if 'inductance_drop_vs_current' in C else '')))
    if noheat and 'temperature_rise_vs_current' not in C:
        gaps.append(dict(key='temperature_rise_vs_current',reason=noheat))
    gaps.append(dict(key='loss_model',reason=sheet.get('noloss','The data sheet gives no core-loss or AC-resistance data and no model.')))
    if not lands:
        gaps.append(dict(key='package.lands_mm',reason=sheet['nolands']))
    gaps.append(dict(key='stock',reason='Distributor stock was not looked up.'))
    rec['gaps'] = gaps
    d = P.get('dcr_mohm',{})
    bits = [f"{number(L)} µH {'±' if '/' not in said else ''}{said} % {sheet['tech'](m) if callable(sheet['tech']) else sheet['tech']} ({sheet['maker']} {sheet['series'](m) if callable(sheet['series']) else sheet['series']})",' × '.join(f'{x:g}' for x in body)+' mm (height max)']
    if d:
        bits.append('DCR '+'/'.join(number(d[k]) for k in ('typ','max') if k in d)+' mΩ '+'/'.join(k for k in ('typ','max') if k in d))
    pick = lambda k:next((f'{number(P[k][x])} A' for x in ('typ','max','min') if x in P[k]),None)
    for k,label in (('isat_A',f'Isat at {drop} % drop'),('irms_A',f'Irms at {rise} °C rise')):
        if k in P:
            rated = k.replace('_A','_rated_A')
            bits.append(f'{label} {pick(k)}'+(f' typ, {pick(rated)} rated' if rated in P else ''))
    if 'rated_current_A' in P:
        bits.append(f"rated {pick('rated_current_A')} ({sheet['why']})")
    rec['summary'] = ', '.join(bits)+('; saturation and heating curves from the sheet.' if 'inductance_vs_current' in C and 'temperature_rise_vs_current' in C else '; saturation curve from the sheet.' if 'inductance_vs_current' in C and (figure or shared) else '; heating curve from the sheet.' if 'temperature_rise_vs_current' in C else '; table values only.')
    if not rec['notes']:
        del rec['notes']
    return rec,doubts


def run(sheet,cache,out,again=False,listing=False,named=()):
    """Write the records of one declaration; returns (written, failures). named: parts taken whatever the thinning says."""
    pdf = cache/sheet['file']
    text = pages(pdf)
    plain = [squeezed(p) for p in text]
    for page,phrase in sheet.get('says',()):
        if not re.search(phrase,plain[page-1] if page else ''.join(plain)):
            raise ValueError(f"{sheet['id']}: p. {page} does not say {phrase}")
    if callable(sheet.get('read')):
        sheet = dict(sheet,**sheet['read'](text,plain))
    table,odd = rows(sheet,pages(pdf,sheet['crop']) if 'crop' in sheet else text)
    for n,line in odd:
        print(f"  {sheet['id']} p. {n} not taken: {line[:200]}")
    skip = {}
    for note in sane(table,sheet):
        if note.split(':')[0] in sheet.get('ok',()):
            continue
        print(f"  {sheet['id']} refused: {note}"); skip[note.split(':')[0]] = note
    for name,reason in sheet.get('leave',{}).items():
        print(f"  {sheet['id']} left out: {name}: {reason}"); skip[name] = reason
    rest = [r for r in table if r[0] not in sheet.get('leave',{})]
    kept = [r for r in spread(rest,group=sheet.get('group',lambda m:''),state=state(sheet),named=named) if r[0] not in skip]
    print(f"{sheet['id']}: {len(table)} rows, {len(kept)} taken")
    if listing:
        for name,_,page,g in table:
            print('   ',name,page,g)
        return 0,0
    figures,refused,refused_heat,pictures = {},{},{},{}
    if sheet.get('figures'):
        if isinstance(sheet['figures'],dict):       # panels of L and of the temperature rise apart; the dict says what the two test boards are
            figures,bad,pictures = sheetfigs.read_apart(pdf,{r[0] for r in table},sheet.get('alias'))
            figures = {n:dict(f,**sheet['figures']) for n,f in figures.items()}
        else:
            figures,bad = sheetfigs.read(pdf,{r[0] for r in table}|{sheet['figname'](r[0]) for r in table if 'figname' in sheet},sheet.get('legend'))
        for b in bad:
            if '0 frames' in b and any(n in b for n in figures):
                continue
            print(f"  {sheet['id']} figure: {b}")
            m = re.match(r'(?:p\. \d+ )?(\S+): (.*)',b)
            if m and 'temperature rise' in m[2]:
                refused_heat.setdefault(m[1],m[2].removeprefix('temperature rise: ').replace('1 temperature rise curves','only one of the two curves was found'))
            if m and '0 frames' not in b and 'no inductance panel' not in b and 'temperature rise' not in b:
                refused.setdefault(m[1],m[2])
    charts,shared,said = sheet.get('charts',()),{},[]
    # figures name a part by the inductance of its code, which the table may give more closely (1.15 for 1R2)
    mark = sheet.get('mark','code')
    marked = {n:float(f"{code_uH(m[mark])*sheet.get('codeunit',1.):.9g}") if mark in m.groupdict() else g['L'] for n,m,_,g in table}
    for chart in charts:
        try:
            got,bad = seriesfig.assign(seriesfig.curves(pdf,chart),chart['labels'],marked,chart.get('heat'))
        except ValueError as e:
            got,bad = {},[str(e)]
        got = {n:c for n,c in got.items() if marked[n] not in chart.get('skip',{})}
        said.append('; '.join(bad))
        for n,c in got.items():
            shared.setdefault(n,[]).append((c,chart,False))
        if 'hot' in chart and got:
            shared[next(iter(got))].append((seriesfig.curves(pdf,chart,chart['hot'][0])[0],chart,True))
        print(f"  {sheet['id']} p. {chart['page']}: {len(got)} curves"+''.join('; '+b for b in bad))
    kept += [r for r in table if any(c.get('keep',True) for _,c,_ in shared.get(r[0],())) and r not in kept and r[0] not in skip]
    heats = any(c.get('heat') for c in charts)
    def reasons(name):
        """Why the part has no curve of L, and none of the temperature rise."""
        L,title = marked[name],sheet['figname'](name) if 'figname' in sheet else name
        why = undrawn(charts,L,said,False) if any(not c.get('heat') for c in charts) else None
        if sheet.get('figures'):
            fig = figures.get(name) or figures.get(title) or dict(L=None,T=None)
            # the text for a whole sheet says that the panel is a picture: only where the page shows one under the part's name
            shown = not isinstance(sheet['figures'],dict) or pictures.get(title,0)==(not fig['L'])+(not fig['T'])
            told = lambda key:(sheet.get(key) or {}).get(name) if isinstance(sheet.get(key),dict) else sheet.get(key) if shown else None
            own = lambda key:isinstance(sheet.get(key),dict) and name in sheet[key]           # a text for this very part goes before what the reader says
            why = f"The panel under this part's name was not taken; the reader refused it: {refused[title]}." if title in refused and not own('nopanel') else told('nopanel')
            if not why and not fig['L']:
                raise ValueError('no curve, and the sheet does not say why (nopanel)')
            if not fig['T']:
                hot = told('nopanel_heat')
                if own('nopanel_heat'):
                    pass
                elif title in refused_heat:
                    hot = f"The temperature rise curve under this part's name was not taken; the reader refused it: {refused_heat[title]}."
                elif title in refused and isinstance(sheet['figures'],dict):
                    hot = f"The temperature rise panel of this part was not taken; the reader refused it: {refused[title]}."
                elif title in refused:
                    hot = f"The panel under this part's name holds the temperature rise too; it was not taken, since the reader refused the panel: {refused[title]}."
                if not hot:
                    raise ValueError('no temperature rise curve, and the sheet does not say why (nopanel_heat)')
                return why,hot
        return why,undrawn(charts,L,said,True) if heats else None
    web = Path(str(pdf)+'.url')
    source = dict(id='ds',kind='datasheet',url=sheet.get('url') or web.read_text().split()[0],revision=sheet['revision'],
                  retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    done = failed = 0
    for name,m,page,g in kept:
        path = Path(out)/partlib.filename(name)
        if path.exists() and not again:
            print(f'  {name}: record exists'); continue
        try:
            rec,doubts = record(sheet,name,m,page,json.loads(json.dumps(g)),source,figures.get(name) or ('figname' in sheet and figures.get(sheet['figname'](name))) or None,shared.get(name,()),*reasons(name))
            rec = json.loads(json.dumps(rec))
            problems = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
        except ValueError as e:
            problems,doubts = [str(e)],[]
        if problems:
            print(f'  {name} FAILED:','; '.join(problems)[:300]); failed += 1; continue
        for d in doubts:
            print(f'  {name} look at: {d}')
        partlib.write(path,rec); done += 1
    return done,failed


def main(argv=None):
    from inductor_sheets import NAMED,SHEETS
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('sheets',nargs='*',help='ids or id prefixes; none: all')
    ap.add_argument('--out',default=str(partlib.ROOT/'inductor'))
    ap.add_argument('--again',action='store_true',help='rewrite records that exist already')
    ap.add_argument('--list',action='store_true',help='print the rows read, write nothing')
    a = ap.parse_args(argv)
    total = failed = 0
    for s in SHEETS:
        if a.sheets and not any(s['id'].startswith(x) for x in a.sheets):
            continue
        try:
            n,bad = run(s,Path(a.cache),a.out,a.again,a.list,NAMED)
        except (ValueError,OSError,KeyError) as e:
            print(s['id'],'FAILED:',repr(e)); failed += 1; continue
        total += n; failed += bad
    print(total,'records,',failed,'failed')
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
