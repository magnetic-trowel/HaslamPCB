# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of coupled inductors, transformers and common-mode chokes (docs/topics/workflow/adding-parts.md) from the table of a series data sheet.

    python partgen_windings.py CACHE_DIR [SHEET|PART ...] [--show] [--only]      (none named: all; --show prints each row as read)

CACHE_DIR holds the sheets (`coilcraft/msd7342.pdf` with its .url file). partgen_windings_sheets.py declares what was read from the rendered
pages of each: columns, conditions, pins and dots, body and land pattern. A sheet:

    kind maker family summary file revision         revision must be printed in the sheet
    page, part (regular expression of the part number as printed), cols, mpn (format of the order code, {} the printed number)
    table   {part as printed: 'numbers'} instead of reading the page, for tables whose cells span rows; each number must still be printed there
    size    height tolerance of the words of a row, for tables with other text drawn over them
    pick    how many rows to keep, spread evenly over the table (always the first and the last); `also` names rows kept besides (common
            values of coupled inductors by default)
    rows    facts common to the series, lines as in rowgen
    curves  impedance curves of a choke, a function(part) -> what impedance() takes, or None with the reason in `partial`
    cond    {key: condition}, type {key: which windings carry the current}
    windings {rows, measured, dots, loc} or a function(part, turns) that gives it, package {name, body_mm or nobody, lands_mm or nolands, loc, numbers}
    drop, rise   criteria of isat_A and irms_A;  derive: function(params) for values computed from others, facts: function(part, params) for
            what differs from part to part, which may return ambiguities;  drawn_at: page of the figure of inductance over current of a coupled inductor
    gaps, notes, ambiguities, figures(part, value) -> rowgen figure tuples

A column is KEY[+KEY]:LIMIT[:FACTOR]; `tol` takes ±20%, `ztol` the same for the impedance at 100 MHz, `turns` a number of a turns ratio (for a windings function), `-` skips. A cell '>0.99' is stored as a minimum, an empty cell printed as a dash is left out.
A row whose count of cells differs from the columns is refused, and part numbers of the page that gave no row are printed.
"""
import argparse
import datetime
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
import figcurves
import figvec
from partgen_fet import sig,text
from ratings import define
import rowgen

STOCK = dict(key='stock',reason='not looked up: the distributor listings this library used before are not open to automated requests')
COMMON = ('-103','-223','-473','-100','-220','-470')       # 10, 22 and 47 uH, the values most boards of a SEPIC converter name
CELL = re.compile(r'[<>≥≤]?\d[\d,]*(?:\.\d+)?|\.\d+')


def words(pdf,page):
    out = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return [(*map(float,m.groups()[:4]),re.sub('[−–‐‑]','-',html.unescape(m[5]))) for m in
            re.finditer(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">([^<]*)</word>',out)]


def table(pdf,s):
    """{part number as printed: [cells]} of the page, by the position of the words: a row is what stands on the line of its part number, in its letter size."""
    if 'table' in s:
        body = re.sub(r'\.{3,}',' ',text(pdf,s['page']))
        out = {}
        for part,cells in s['table'].items():
            for c in cells.split():
                n = c.lstrip('<>±').rstrip('%')
                if n!='-' and not re.search(rowgen.number(n),body):
                    raise ValueError(f'{part}: {n} is not printed on p. {s["page"]}')
            if s.get('printed',lambda p:p)(part) not in re.sub(r'\s+',' ',body):
                raise ValueError(f'{part} is not printed on p. {s["page"]}')
            out[part] = cells.split()
        return out
    W,out,lost = words(pdf,s['page']),{},[]
    x0,x1 = s.get('x',(0,1e9))
    for a,b,c,d,t in W:
        m = re.match(s['part'],t)
        if not m or not x0<=a<=x1:
            continue
        mid,high = (b+d)/2,d-b
        line = sorted((p,v) for p,q,r,u,v in W if x0<=p<=x1 and p>a and abs((q+u)/2-mid)<s.get('near',.25)*high and abs((u-q)/high-1)<s.get('size',.2))
        said = t[m.end():]+' '+' '.join(v for _,v in line)
        said = re.sub(r'(±) *(\d+) *%?',r' \1\2 ',re.sub(r'^_+','',said)).replace('_',' ')
        for old,new in s.get('fix',()):
            said = re.sub(old,new,said)
        cells = [v.replace('..','.') for v in said.split()]
        if len(cells)!=len(s['cols'].split()):
            lost.append(f'{m[0]}: {cells}')
        elif m[0] not in out:
            out[m[0]] = cells
    if lost:
        print('   ROWS NOT READ',s['file'],*lost,sep='\n      ')
    return out


def picked(names,n,also=()):
    if not n or len(names)<=n:
        return names
    keep = {round(i*(len(names)-1)/(n-1)) for i in range(n)}
    return [x for i,x in enumerate(names) if i in keep or any(a in x for a in also)]


def groups(w):
    """The rows of each winding, the halves of a tapped one together."""
    out = {}
    for r in w['rows']:
        out.setdefault(re.sub(r'_[a-d]$','',r[0]),[]).append(r)
    return out.values()


def pins_of(w,extra):
    """{pin: function} from the windings: `L1 start (dot)`, `L1 end`; a pin two windings share is a tap."""
    out,uses = {},{}
    for name,a,b,_ in w['rows']:
        uses.setdefault(a,[]).append((name,'start'+(' (dot)' if w['dots']=='printed' else '')))
        uses.setdefault(b,[]).append((name,'end'))
    for pin,u in uses.items():
        group = re.sub(r'_[a-d]$','',u[0][0])
        out[pin] = f'{group.replace("_"," ")} tap' if len(u)>1 else ' '.join(u[0]).replace('_',' ')
    out.update(extra)
    return dict(sorted(out.items(),key=lambda p:(len(p[0]),p[0])))


def ends(W,frame):
    """((x left, x right), (y bottom, y top)) printed beside the corners of a frame."""
    a,b,c,d = frame
    N = [((p+r)/2,(q+u)/2,r,float(t.replace(',',''))) for p,q,r,u,t in W if re.fullmatch(r'[\d,]*\.?\d+',t)]
    def label(x,y,left):
        side = [(abs(q-y)+abs(p-x)/9,v) for p,q,r,v in N if (r<=a+1 and abs(q-y)<8 and x-40<p if left else abs(p-x)<15 and 2<q-y<18)]
        if not side:
            raise ValueError(f'no axis label at {x:.0f}, {y:.0f}')
        return min(side)[1]
    return (label(a,d,0),label(c,d,0)),(label(a,d,1),label(a,b,1))


def points(line,share):
    """Points of a dense curve on two logarithmic axes between which a straight line, over x or its logarithm and in y or its logarithm, stays within `share` of y."""
    logs = [(x,math.log(y)) for x,y in line]
    for part in (.9,.7,.5,.3,.1):          # never all of it: the values are rounded to four digits
        keep = {x for x,_ in figcurves.either(line,lambda v:part*share*v)}|{x for x,_ in figcurves.either(logs,lambda v:part*share)}
        out = [p for p in line if p[0] in keep]
        at = lambda u,v,x,a,b:v(a[1])+(v(b[1])-v(a[1]))*(u(x)-u(a[0]))/(u(b[0])-u(a[0]))
        off,k = 0.,0
        for x,y in line:
            while k<len(out)-2 and out[k+1][0]<x:
                k += 1
            off = max(off,*(abs(at(u,v,x,out[k],out[k+1])-v(y))/(y if v is float else 1) for u in (float,math.log) for v in (float,math.log)))
        if off<=.92*share:
            return out
    raise ValueError('the curve cannot be read back from its points')


def impedance(pdf,part,P,page,x=None,y=None,title=None,index=None,order=None,rank=False,below=None,scale=1,cond='typical',only=None,near=10):
    """The impedance curves of a choke over frequency. The figure is the one under the word `title`, or number `index` with the curves of several
    parts, told apart by colour: `order` names the parts from the lowest to the highest common-mode curve at `near` MHz (rank: dark colours are
    the common-mode curves and pale ones the differential, these in the order `below` at 100 MHz). x and y are the ends of the axes where the labels at the corners are not to be read as printed. Of the two curves of a
    part the common-mode one is the higher at `near` MHz; only='common' where the sheet draws no other."""
    G = figvec.figures(str(pdf),page,crossing=True)
    if title:
        over = [(f['frame'][1]-w[3],i) for i,f in enumerate(G) for w in words(pdf,page) if w[4].endswith(title) and f['frame'][0]-20<(w[0]+w[2])/2<f['frame'][2]+20 and -5<f['frame'][1]-w[3]<30]
        if not over:
            raise ValueError(f'{part}: no figure under {title} on p. {page}')
        index = min(i for gap,i in over if gap<min(over)[0]+6)            # an impedance figure stands left of the one of the temperature rise
    a,b,c,d = G[index]['frame']
    if not (x and y):
        seen = ends(words(pdf,page),G[index]['frame'])
        x,y = x or seen[0],y or seen[1]
    g = figvec.figures(str(pdf),page,crossing=True,ends={(page,round((a+c)/2),round((b+d)/2)):(('log',*x),('log',*y))})[index]
    level = lambda curve:figcurves.value(curve,near) or 0
    if rank:
        found = []
        for names,pale in ((below or order,True),(order,False)):
            sets = figcurves.curves(dict(g,traces=[t for t in g['traces'] if (min(map(float,re.findall(r'[\d.]+',t['colour'])))>45)==pale]))
            if len(sets)!=len(names):
                raise ValueError(f'{part}: {len(sets)} {"pale" if pale else "dark"} curves for {len(names)} parts')
            found.append(sorted(sets,key=lambda q:figcurves.value(q,100 if pale else near) or 0)[names.index(part)])
    elif order:
        sets = [sorted(figcurves.curves(dict(g,traces=[t for t in g['traces'] if t['colour']==k])),key=level) for k in {t['colour'] for t in g['traces']}]
        sets = sorted((q for q in sets if q),key=lambda q:level(q[-1]))
        if len(sets)!=len(order) or any(len(q)!=(1 if only else 2) for q in sets):
            raise ValueError(f'{part}: {[len(q) for q in sets]} curves by colour for {len(order)} parts')
        found = sets[order.index(part)]
    else:
        found = sorted(figcurves.curves(g),key=level)
        if len(found)!=(1 if only else 2):
            raise ValueError(f'{part}: {len(found)} curves in its figure')
    out = {}
    for mode,curve in zip(('common','differential'),found[::-1]):
        line = figcurves.dense(curve,g,.0015)
        e = max(figcurves.accuracy(g)[1],.002)
        share = (y[1]/y[0])**e-1
        pts = points(line,min(share,.02))
        out[f'{mode}_mode_impedance_vs_frequency'] = dict(x='frequency_MHz',y=f'{mode}_mode_impedance_ohm',points=[[sig(a,5),sig(b*scale,4)] for a,b in pts],cond=cond,method='digitized',src='ds',
            loc=f'p. {page} figure of impedance against frequency, {part}'+(', normal mode' if mode=='differential' else ''),
            uncertainty=f'read from the vector drawing to {e:.1%} of the frame height, {share:.1%} of the value; straight lines between the points, over the frequency or its logarithm, stay within {min(share,.02):.1%} of the line')
    return out


def against_table(part,P,C):
    """Ambiguities: where the common-mode curve is more than 20 % from the typical impedance of the table, or its peak elsewhere."""
    c = C.get('common_mode_impedance_vs_frequency')
    if not c:
        return []
    out,pts = [],c['points']
    what,used = c['loc'],'Both: the table in params, the figure in curves.'
    for at in (10,100):
        k = f'common_mode_impedance_{at}MHz_ohm'
        if 'typ' in P.get(k,{}) and pts[0][0]<=at<=pts[-1][0]:
            v,t = figcurves.value(pts,at),P[k]['typ']
            print(f'      {part}: {v:.4g} ohm at {at} MHz on the curve, {t} in the table'+('' if .8<=v/t<=1.2 else '   FAR APART'))
            if not .8<=v/t<=1.2:
                out.append(('figure',k,f'At {at} MHz the table gives {t:g} ohm typical, the curve ({what}) {sig(v,2):g} ohm.',used))
    z,f = (P.get(f'common_mode_impedance_peak_{u}',{}).get('typ') for u in ('ohm','MHz'))
    if z and f:
        x,v = max(pts,key=lambda p:p[1])
        if not (.8<=v/z<=1.25 and 1/1.4<=x/f<=1.4):
            print(f'      {part}: peak {v:.4g} ohm at {x:.4g} MHz on the curve, {z} at {f} in the table   FAR APART')
            out.append(('figure','common_mode_impedance_peak_ohm common_mode_impedance_peak_MHz',f'The table puts the highest impedance, {z:g} ohm, at {f:g} MHz, the curve ({what}) {sig(v,2):g} ohm at {sig(x,2):g} MHz.',used))
    return out


def record(cache,s,part,cells):
    pdf = cache/(s['file']+'.pdf')
    where = s.get('at',f"p. {s['page']} table, row {part}")
    P,tol,turns = {},None,[]
    for col,cell in zip(s['cols'].split(),cells):
        if col=='-' or cell in ('-','N/A'):
            continue
        if col=='tol':
            tol = float(cell.strip('±%'))
            continue
        if col=='ztol':
            z = float(cell.strip('±%'))
            P['common_mode_impedance_100MHz_tolerance_pct'] = dict(min=-z,max=z,cond=s['cond']['common_mode_impedance_100MHz_ohm'],src='ds',loc=where)
            continue
        if col=='turns':
            turns.append(float(cell))
            continue
        keys,limit,*factor = col.split(':')
        if not CELL.fullmatch(cell):
            raise ValueError(f'{part}: {keys} is {cell!r}')
        if cell[0] in '<>≥≤':
            limit,cell = 'max' if cell[0] in '<≤' else 'min',cell[1:]
        for key in keys.split('+'):
            p = P.setdefault(key,dict(cond=s['cond'][key],src='ds',loc=where))
            p[limit] = sig(float(cell.replace(',',''))*float(factor[0] if factor else 1),6)
    P.update(rowgen.rows(pdf,s['rows']))
    if 'derive' in s:
        s['derive'](P)
    doubts = s['facts'](part,P) or [] if 'facts' in s else []
    main = {'coupled_inductor':'inductance','transformer':'magnetizing_inductance','common_mode_choke':'common_mode_inductance'}[s['kind']]
    tol = tol or s.get('tol')
    if tol and main+'_uH' in P:
        P[main+'_tolerance_pct'] = dict(zip(('min','max'),tol if isinstance(tol,tuple) else (-tol,tol)),cond=P[main+'_uH']['cond'],src='ds',loc=where)
    define(P,s.get('drop'),s.get('rise'))
    for k,p in P.items():
        if re.match(r'(isat|irms)_.*A$',k):
            p['type'] = s['type'][k] if k in s.get('type',{}) else s['type'][k[:4]]
    order = partlib.REQUIRED[s['kind']]
    P = dict(sorted(P.items(),key=lambda x:order.index(x[0]) if x[0] in order else 99))
    P = {k:{f:p[f] for f in ('min','typ','max','cond','type','src','loc','method','note') if f in p} for k,p in P.items()}
    C = {}
    knots = sorted((P[k]['typ'],int(k[5:7])) for k in P if re.fullmatch(r'isat_\d\dpct_A',k))
    if s['kind']=='coupled_inductor' and len(knots)>1:
        L,pts = P['inductance_uH']['typ'],[[0,P['inductance_uH']['typ']]]
        for i,d in knots:
            if i>pts[-1][0]:
                pts.append([i,sig(L*(1-d/100),5)])
        C['inductance_vs_current'] = dict(x='current_A',y='inductance_uH',points=pts,cond=P['isat_A']['cond'].split(';')[0],method='computed',src='ds',loc=where,
            note='Computed: nominal inductance x (1 - drop) at the Isat currents of the table; the shape between the points was not read. The sheet draws the inductance over the current for example values on p. '+str(s['drawn_at'])+'. The current is the '+P['isat_A']['type']+'.')
    for f in s['figures'](part,P) if 'figures' in s else ():
        k,c = rowgen.curve(pdf,f)
        C[k] = c
    how = s['curves'](part) if 'curves' in s else None
    if how:
        C.update(impedance(pdf,part,P,**how))
    flat = re.sub(r'\s+',' ',''.join(text(pdf,i+1) for i in range(rowgen.page_count(pdf))))
    if s['revision'] not in flat:
        raise ValueError(f"revision {s['revision']} is not printed")
    url = Path(str(pdf)+'.url') if Path(str(pdf)+'.url').exists() else pdf.with_suffix('.url')
    source = dict(id='ds',kind='datasheet',url=url.read_text().split()[0],revision=s['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                  sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    if s['file'].startswith('lcsc/'):
        source['note'] = f"copy of the maker's sheet kept by LCSC under {s['file'].split('/')[1]}"
    w = dict(s['windings'](part,turns) if callable(s['windings']) else s['windings'],src='ds')
    w['rows'] = [list(r) for r in w['rows']]
    package = dict(s['package'](part) if callable(s['package']) else s['package'])
    drawing = text(pdf,int(re.search(r'p\. (\d+)',package['loc'])[1]))
    for n in package.pop('numbers','').split():
        if not re.search(rowgen.number(n)+'|'+rowgen.number(n.replace('.',',')),drawing):
            raise ValueError(f"package: {n} is not printed ({package['loc']})")
    why = dict(s.get('gaps',{}))
    if 'curves' in s and not how:
        why.update({k:s['partial'] for k in partlib.REQUIRED[s['kind']] if k.endswith('_vs_frequency')})
    if 'nobody' in package:
        why['package.body_mm'] = package.pop('nobody')
    elif package['body_mm'][0]<package['body_mm'][1]:
        raise ValueError('package.body_mm: the longer side first')
    if 'nolands' in package:
        why['package.lands_mm'] = package.pop('nolands')
    package = dict({k:v for k,v in package.items() if k not in ('loc','pins')},pins=pins_of(w,package.get('pins',{})),src='ds',loc=package['loc'])
    mpn = s.get('mpn','{}').format(part)
    say = lambda k,u,f=1:'/'.join(f'{P[k][n]*f:.4g}' for n in ('min','typ','max') if n in P[k])+' '+u if k in P else None
    facts = [x for x in (say(main+'_uH','µH'),say('common_mode_impedance_100MHz_ohm','ohm at 100 MHz'),say('dcr_mohm','mohm each winding'),say('isat_A','A Isat'),say('volt_time_V_us','V us'),say('rated_current_A','A'),
                         say('isolation_kV','V between windings',1000)) if x]
    ratio = ':'.join(f'{sum(q[3] for q in g):.4g}' for g in groups(w))
    rec = dict(schema=partlib.SCHEMA,mpn=mpn,manufacturer=s['maker'],**{'class':s['kind']},status='research record',
               summary=f"{s['summary']}, turns {ratio}, {', '.join(facts)}.",family=s['family'],variants=s.get('variants',[]),sources=[source],
               package=package,windings=w,params=P,curves=C,models=s.get('models',[]),notes=s.get('notes',[]))
    unlike = (*s.get('ambiguities',()),*doubts,*against_table(part,P,C))
    if unlike:
        rec['ambiguities'] = [dict(kind=k,keys=keys.split(),says=a,used=u) for k,keys,a,u in unlike if all(x in P or x in C for x in keys.split())]
    rec = json.loads(json.dumps({k:v for k,v in rec.items() if v}))
    if w['dots']=='not printed':
        why.setdefault('windings.dots','')
    why.setdefault('spice_model','No SPICE model was looked up for this record.')
    lost = [k for k in partlib.missing(rec) if k not in why]
    if lost:
        raise ValueError(f'{mpn}: {lost} missing and no reason is given')
    rec['gaps'] = [dict(key=k,reason=v) for k,v in why.items() if k not in P and k not in C]+[STOCK]
    return partlib.annotate(rec)            # the order of the ambiguities in the file


def main(argv=None):
    from partgen_windings_sheets import S
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('names',nargs='*')
    ap.add_argument('--show',action='store_true')
    a = ap.parse_args(argv)
    bad = 0
    unknown = [n for n in a.names if n not in S and not any(re.match(s.get('part','(?!)'),n) or n in s.get('table',{}) for s in S.values())]
    if unknown:
        print('nothing declares',*unknown)
        return 1
    for name,s in S.items():
        if a.names and name not in a.names and not any(re.match(s.get('part','(?!)'),n) or n in s.get('table',{}) for n in a.names):
            continue
        got,made = table(a.cache/(s['file']+'.pdf'),s),0
        keep = picked(list(got),s.get('pick',8),s.get('also',COMMON if s['kind']=='coupled_inductor' else ()))
        for part,cells in got.items():
            if a.names and name not in a.names and part not in a.names:
                continue
            if a.show:
                print(f'   {part:22}',*cells,'' if part in keep else '   (not kept)')
            if part not in keep and part not in a.names:
                continue
            try:
                rec = record(a.cache,s,part,cells)
                path = partlib.ROOT/s['kind']/partlib.filename(rec['mpn'])
                path.parent.mkdir(exist_ok=True)
                partlib.write(path,rec)
                problems = partlib.check(rec,path)+partlib.missing(rec)
            except (ValueError,KeyError,IndexError) as e:
                problems = [f'{type(e).__name__} {e}']
            for p in problems:
                print(f'{part}: {p}')
            bad += bool(problems)
            made += not problems
        print(f'{name}: {made} records of {len(got)} rows')
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
