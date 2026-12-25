# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records from declared data-sheet rows, shared by partgen_driver, partgen_loadswitch, partgen_reference and partgen_opto.

A generator holds F = {file: sheet}; file is the path in the cache without .pdf (`ti/ucc27517`, `lcsc/C2960`). A sheet:

    maker, family, summary ('{what}' is the part's own text), rows, parts = {MPN: part}
    revision    text printed in the sheet; a TI sheet's is read from page 1
    gaps {key: reason}, notes [], equations {name: (expr, place, check)}, figures [...], models [...]
A part: pkg (a name of PACKAGE or PADS) or package (a dict), pins (names in order, '-' for a position left out, or A1=NAME ...), and any of rows, what, gaps, notes, figures, equations, printed

    row      name|page|min/typ/max|factor|condition[|flags]      flags: ~ the numbers stand on lines further apart than NEAR; text
             or name|page|=label|factor|condition, the three cells printed after this text (a regular expression, ' or ' for its bar) in its row
    curves   {name: curve}: points copied from table rows, method table, each number looked for on the page of its loc
    figure   (page, index, (x, y) a point on the curve, name, x name, y name, x factor, y factor, condition, caption[, options])
             a curve drawn in pieces: a list of points, one on each piece, in the order of x
    model    (TI literature number, title, what could be read)

Each number must be printed on the page named, and the numbers of one row within NEAR successive lines of it, in the order given
when they share a line. --show prints the lines found, to be read against the row's meaning: the check cannot tell a wrong row.
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

import figcurves
import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared,page_count,sig,text
from partgen_ti_switcher import DS,PACKAGE,STOCK,ZIP,column,dual,library,model_params,quad  # noqa: F401

NEAR = 4
# more TI packages, as PACKAGE: drawing, name, body, lands, numbers the land drawing must print
PADS = {
 'DGN':('DGN0008[DGH]','HVSSOP-8 with pad (DGN0008)',[3,3,1.1],dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 0.65 4.4 2 3'),
 'DSD':('DSD0008D','WSON-8 (DSD0008D)',[3,3,.8],dual(8,2.8,.65,.6,.31,pad=(1.2,2.15)),'0.6 0.31 0.65 2.8 1.2 2.15'),
 'DRM':('DRM0008A','VSON-8 (DRM0008A)',[4,4,1],dual(8,3.8,.8,.6,.3,pad=(2.45,3.38)),'0.6 0.3 0.8 3.8 2.45 3.38'),
 'DGS':('DGS0010A','VSSOP-10 (DGS0010A)',[3,3,1.1],dual(10,4.4,.5,1.45,.3),'1.45 0.3 0.5 4.4'),
 'NGT':('NGT0008A','WSON-8 (NGT0008A)',[4,4,.8],dual(8,3.8,.8,.6,.3,pad=(2.6,3)),'0.6 0.3 0.8 3.8 2.6 3'),
 'DSG':('DSG0008A','WSON-8 (DSG0008A)',[2,2,.8],dual(8,1.9,.5,.5,.25,pad=(.9,1.6)),'0.5 0.25 1.9 0.9 1.6'),
 'DW16':('DW0016B','SOIC-16 wide (DW0016B)',[10.3,7.5,2.65],dual(16,9.75,1.27,1.65,.6),'1.65 0.6 1.27 9.75'),            # the HV / isolation option
 'DWK':('DWK0014A','SOIC-14 wide on a 16-pin outline (DWK0014A)',[10.3,7.5,2.65],[l for l in dual(16,9.75,1.27,1.65,.6) if l[0] not in ('12','13')],'1.65 0.6 1.27 9.75'),
 'DWV':('DWV0008A','SOIC-8 wide (DWV0008A)',[5.85,7.5,2.8],dual(8,10.9,1.27,1.8,.6),'1.8 0.6 1.27 10.9'),
 'DWY':('DWY0006A','SOIC-6 wide (DWY0006A)',[4.68,7.5,3.55],dual(6,10.75,1.27,1.905,.76),'1.905 0.76 1.27 10.75'),
 'D14':('D0014A','SOIC-14 (D0014A)',[8.65,3.9,1.75],dual(14,5.4,1.27,1.55,.6),'1.55 0.6 1.27 5.4'),
}


def number(v):
    return rf'(?<![\d.]){re.escape(v.lstrip("-"))}(?!\d|\.\d)'


def found(page,values):
    """(lines spanned, text) of the closest place of a page that prints all values; None when they are nowhere near each other."""
    lines = [l for l in page.split('\n') if l.strip()]
    ordered = re.compile('.*?'.join(number(v) for v in values))
    for l in lines:
        if ordered.search(l):
            return 1,l
    for n in range(2,NEAR+1):
        for i in range(len(lines)-n+1):
            part = '\n'.join(lines[i:i+n])
            if all(re.search(number(v),part) for v in values):
                return n,part


def cells(page,label):
    """min/typ/max of the one table row whose text matches the label and then prints three cells, a dash for an empty one."""
    label,hits = label.replace(' or ','|'),[]
    for l in page.split('\n'):
        m = re.search(label,l)
        t = m and re.search(r'(?<!\S)'+r'\s+'.join([r'([-–—−]+|[-−+]?\d+(?:\.\d+)?)']*3)+r'(?!\S)',l[m.end():])
        if t:
            hits.append('/'.join('' if re.fullmatch('[-–—−]+',x) else x.lstrip('+').replace('−','-') for x in t.groups()))
    if len(hits)!=1:
        raise ValueError(f'{len(hits)} rows of three cells match {label!r}: {hits}')
    return hits[0]


def rows(pdf,table,show=False):
    out = {}
    for line in filter(None,table.splitlines()):
        base,flags = line.split('|')[:5],'|'.join(line.split('|')[5:])
        if base[2].startswith('='):
            base[2] = cells(text(pdf,int(base[1])),base[2][1:])
        base[2] = '/'.join((base[2]+'//').split('/')[:3])
        out.update(declared(pdf,'|'.join(base)))
        key,page = base[:2]
        hit = found(text(pdf,int(page)),[v for v in base[2].replace('±','').split('/') if v])
        if not hit and '~' not in flags:
            raise ValueError(f'{key}: {base[2]} does not stand together on p. {page}')
        if show:
            print(f'{key:28}{base[2]:18}x{base[3]:6} {base[4][:40]:42}<',re.sub(r'\s+',' ',hit[1])[:150] if hit else 'APART')
        p = out[key]
        p['loc'] = f'p. {page} '+('thermal characteristics' if key.startswith('theta') else 'ratings' if 'abs_max' in key else 'electrical characteristics')
        if 'text' in flags:
            p.update(method='text',loc=f'p. {page} text')
    return out


def pieces(g,points,key):
    """The line drawn in pieces, one through each point, from left to right. Where it runs straight up, x advances by 0.1 % (figcurves keeps
    only one point there). Parts outside the frame are held at its edge."""
    fx,fy = figcurves.unit(g)
    x0,x1,y0,y1 = g['limits']
    out = []
    for at in points:
        px,py = fx(at[0]),fy(at[1])
        def off(t):
            q = [(fx(max(x,x0) if g['x']=='log' else x),fy(max(y,y0) if g['y']=='log' else y)) for x,y in t['points']]
            best = 9.
            for (a,b),(c,d) in zip(q,q[1:]):
                n = (c-a)**2+(d-b)**2
                k = min(max(((px-a)*(c-a)+(py-b)*(d-b))/n,0),1) if n else 0
                best = min(best,((a+k*(c-a)-px)**2+(b+k*(d-b)-py)**2)**.5)
            return best
        t = min(g['traces'],key=off)
        if off(t)>.01:
            raise ValueError(f'{key}: no piece through {at}')
        q = t['points'] if t['points'][0][0]<t['points'][-1][0] else t['points'][::-1]
        for x,y in q:
            x,y = min(max(x,x0),x1),min(max(y,y0),y1)
            y = 0. if g['y']!='log' and abs(y)<1e-3*(y1-y0) else y
            if out and x<=out[-1][0]:
                if x<out[-1][0]*.98 or abs(fy(y)-fy(out[-1][1]))<.004:
                    continue
                x = out[-1][0]*1.001
            out.append((x,y))
    return figcurves.thin(out,g)


def curve(pdf,f):
    page,index,at,key,x,y,sx,sy,cond,title,*opt = f
    g = figvec.figures(str(pdf),page,**(opt[0] if opt else {}))[index]
    if isinstance(at,list):
        pts,tol = pieces(g,at,key)
    else:
        _,fy = figcurves.unit(g)
        near = []
        for c in figcurves.curves(g):
            v = figcurves.value(c,at[0])
            if v is not None and (g['y']!='log' or v>0):
                near.append((abs(fy(v)-fy(at[1])),c))
        near.sort(key=lambda n:n[0])
        if not near or near[0][0]>.02 or len(near)>1 and near[1][0]<1.5*near[0][0]:
            raise ValueError(f'{key}: p. {page} figure {index} "{g["title"][:50]}": no single curve through {at}: {[round(n[0],3) for n in near]}')
        pts,tol = figcurves.thin(near[0][1],g)
    pts = [[sig(a*sx,4),sig(b*sy,4)] for a,b in pts]
    pts = [p for i,p in enumerate(pts) if i==0 or p[0]>pts[i-1][0]]
    return key,dict(x=x,y=y,points=pts,cond=cond,method='digitized',src='ds',loc=f'p. {page} {title}',
                    uncertainty=f'read from the vector drawing through its grid, thinned to within {tol:.1%} of the frame height; reading error about 0.5 % of full scale')


def ti_package(pdf,pages,name):
    drawing,label,body,lands,numbers = PADS.get(name) or PACKAGE[name]
    page = next((i for i in range(len(pages),0,-1) if re.search(drawing,pages[i-1]) and 'BOARD LAYOUT' in pages[i-1]),None)
    if page is None:
        raise ValueError(f'no land drawing {drawing}')
    for n in numbers.split():
        if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)|(?<!\d){re.escape(n.lstrip("0") if n.startswith("0.") else n)}(?!\d|\.\d)',pages[page-1]):
            raise ValueError(f'{n} is not on the land drawing, p. {page}')
    return dict(name=label,body_mm=body,lands_mm=lands,loc=f'p. {page} {drawing} land pattern')


def record(kind,F,mpn,cache,show=False):
    file,f = next((k,v) for k,v in F.items() if mpn in v['parts'])
    q = f['parts'][mpn]
    pdf = cache/(file+'.pdf')
    ti = file.startswith('ti/')
    pages = [text(pdf,i) for i in range(1,page_count(pdf)+1)]
    flat = [re.sub(r'\s+',' ',p) for p in pages]
    if 'revision' in f:
        rev = f['revision']
        if not f.get('undated') and not any(re.sub('[−–‐‑]','-',rev) in p for p in flat):
            raise ValueError(f'revision {rev} is not printed')
    else:
        rev = re.search(r'\b(S[A-Z]{2}\w{4,7}) ?- ?([A-Z]+ \d{4})(?: ?- ?REVISED ([A-Z]+ \d{4}))?',flat[0])[0]
    printed = q.get('printed',mpn)
    if not any(printed in p for p in flat):
        raise ValueError(f'{printed} is not in the data sheet')
    table = {l.split('|')[0]:l for l in (f['rows']+'\n'+q.get('rows','')).splitlines() if l}
    P = rows(pdf,'\n'.join(l for l in table.values() if l.split('|')[2]),show)
    for k,(v,cond,loc) in {**f.get('calc',{}),**q.get('calc',{})}.items():
        P[k] = dict(v,cond=cond,src='ds',loc=loc,method=v.get('method','computed'))
    order = partlib.REQUIRED[kind]
    C = dict(curve(pdf,x) for x in [*f.get('figures',[]),*q.get('figures',[])])
    C.update({k:dict(v,src='ds') for k,v in {**f.get('curves',{}),**q.get('curves',{})}.items()})
    for k,v in C.items():
        page = pages[int(re.search(r'p\. (\d+)',v['loc'])[1])-1]
        if v['method']=='table' and (lost := [n for x in v['points'] for n in x if not re.search(number(f'{n:g}')+rf'|(?<![\d.]){n:g}\.0+(?!\d)|(?<![\d.]){n:.2f}(?!\d)',page)]):
            raise ValueError(f'{k}: {lost} not printed, {v["loc"]}')
    date = lambda p:datetime.date.fromtimestamp(p.stat().st_mtime).isoformat()
    source = lambda i,kind,url,r,p,**k:dict(id=i,kind=kind,url=url,revision=r,retrieved=date(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),**k)
    if ti:
        url = DS.format(file.split('/')[1])
    else:
        url = pdf.with_suffix('.url') if pdf.with_suffix('.url').exists() else Path(str(pdf)+'.url')
        url = url.read_text().split()[0].replace('http://','https://')
    S = [source('ds','datasheet',url,rev,pdf,**(dict(note=f"copy of the maker's sheet kept by LCSC under {file.split('/')[1]}") if file.startswith('lcsc/') else {}))]
    M = []
    why = {**f.get('gaps',{}),**q.get('gaps',{})}
    for lit,title,note,*values in q.get('models',f.get('models',[])):
        if values:
            path = cache/'ti/models'/(lit+'.zip')
            lib,name = library(path)
            S.append(source('model','model',ZIP.format(lit),f'{lit} "{title}"',path,note=f'{name}, plain text netlist'))
            P.update(model_params(lib,name,values[0]))
        M.append(dict(url=lit if lit.startswith('https') else ZIP.format(lit),kind='spice',note=f'{title}; {note}'))
    P = dict(sorted(P.items(),key=lambda x:order.index(x[0]) if x[0] in order else 99))
    names = q['pins'].split(';') if ';' in q['pins'] else q['pins'].split()
    package = ti_package(pdf,pages,q['pkg']) if isinstance(q.get('pkg'),str) else dict(q.get('pkg') or f['pkg'])
    for n in package.pop('numbers','').split():
        if not re.search(number(n),pages[int(re.search(r'p\. (\d+)',package['loc'])[1])-1]):
            raise ValueError(f'land pattern: {n} is not printed ({package["loc"]})')
    pins = dict(x.split('=') for x in names) if '=' in names[0] else {str(i+1):x for i,x in enumerate(names) if x!='-'}
    if len(names)+1==len(package.get('lands_mm',[])):
        pins[str(package['lands_mm'][-1][0])] = q.get('pad',f.get('pad','thermal pad'))
    package = dict({k:v for k,v in package.items() if k!='loc'},pins=pins,src='ds',loc=package['loc'])
    if 'lands_mm' not in package:
        why['package.lands_mm'] = package.pop('nolands','the data sheet gives no land pattern')
    E = {k:dict(expr=e,src='ds',loc=l,method='text',check=c) for k,(e,l,c) in {**f.get('equations',{}),**q.get('equations',{})}.items()}
    if not M:
        why.setdefault('spice_model',"No SPICE model was looked up: the data sheet names none." if not ti else 'No SPICE model was read for this record.')
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':kind},status='research record',
               summary=f"{mpn}: {f['summary'].format(what=q.get('what',''))}, {package['name']}.",family=q.get('family',f['family']),
               variants=[dict(mpn=m,note='this record' if m==mpn else 'own record') for m in f['parts']]+[dict(mpn=m,note=n) for m,n in q.get('variants',[])],
               sources=S,package=package,params=P,curves=C,equations=E,models=M,notes=f.get('notes',[])+q.get('notes',[]))
    if 'ambiguities' in f or 'ambiguities' in q:
        rec['ambiguities'] = [dict(kind=k,keys=keys.split(),says=s,used=u) for k,keys,s,u in f.get('ambiguities',[])+q.get('ambiguities',[])]
    rec = json.loads(json.dumps({k:v for k,v in rec.items() if v}))
    lost = [k for k in partlib.missing(rec) if k not in why]
    if lost:
        raise ValueError(f'{lost} missing and no reason is given')
    rec['gaps'] = [dict(key=k,reason=v) for k,v in why.items() if k not in P and k not in C and k[10:] not in E]+[STOCK]
    return rec


def link(F,table):
    """Add models to the parts they are of. A line: literature number|title|start of the part number (regular expression)|what was tried."""
    for l in table.strip().splitlines():
        lit,title,mpn,note = l.split('|')
        found = [q for f in F.values() for m,q in f['parts'].items() if re.match(mpn,m)]
        if not found:
            raise ValueError(f'{lit}: no part {mpn}')
        for q in found:
            q['models'] = [*q.get('models',[]),(lit,title,'plain text netlist; '+note)]


def main(kind,F,doc,argv=None):
    ap = argparse.ArgumentParser(description=doc.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+',help='part numbers, a file of F, or all')
    ap.add_argument('--show',action='store_true',help='print the line each row was found on')
    a = ap.parse_args(argv)
    bad = 0
    folder = partlib.ROOT/kind
    folder.mkdir(exist_ok=True)
    for mpn in [m for k,f in F.items() for m in f['parts'] if a.mpn==['all'] or m in a.mpn or k in a.mpn]:
        try:
            rec = record(kind,F,mpn,a.cache,a.show)
            partlib.write(folder/partlib.filename(mpn),rec)
            problems = partlib.check(rec,folder/partlib.filename(mpn))+partlib.missing(rec)
        except (ValueError,StopIteration,IndexError,KeyError) as e:
            problems = [f'{type(e).__name__} {e}']
        for p in problems:
            print(f'{mpn}: {p}')
        bad |= bool(problems)
    return bad


if __name__=='__main__':
    sys.exit(__doc__)
