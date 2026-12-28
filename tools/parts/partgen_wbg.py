# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of silicon carbide MOSFETs and cascodes, and of gallium nitride transistors, from the maker's sheet (class mosfet).

    python partgen_wbg.py CACHE PART [PART ...|family|all] [--show]

Every maker's sheets share one table layout, so a family has one list of rows, read by the place of a number under the Min, Typ and Max
of the table's head. A row of the list:

    key|label|factor|condition          label: regular expression looked for in the text left of the numbers; `a>>b` the first row with b
                                        (and with numbers) after a row with a. A leading ? marks a row some sheets lack: it is printed.
    key|~text|factor|condition          text: regular expression over the page's text in one line, with the groups min, typ, max
Conditions take {name} from the family's `vars`, regular expressions with one group over the whole sheet.

Figures are found by caption and read by figauto.read, which refuses another number of curves than declared. Every curve that a table value
lies on is compared with it: more than LIMIT apart stops the part unless the part's `apart` names the figure as looked at.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

import figauto
import figcurves
import figread
import figvec
import onsemi_cases
import partgen_optimos
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import page_count,sig,text

NUM = r'(?:[-+±]\s?)?\d[\d,]*(?:\.\d+)?'
TRIPLE = r'(?P<min>-?[\d.]+|-) (?P<typ>-?[\d.]+|-) (?P<max>-?[\d.]+|-)(?= )'          # the three cells of a row in the text of one line
LIMIT = .25          # largest difference between a figure and the table; .45 for Crss, a few pF at the bottom of a logarithmic axis
EXACT = 'line vertices read from the PDF vectors (tools/parts/figauto.py), axes fitted to the printed labels; '


def table(page):
    """[(label, [min, typ, max])] of the lines under a Min / Typ / Max head, by the column a number stands in."""
    out,c = [],None
    for l in page.split('\n'):
        h = re.search(r'\b(Min)\.?(?:imum)?\s+(Typ)\.?(?:ical)?\s+(Max)\.?\b',l,re.I)
        if h:
            c = [(h.start(i)+h.end(i))/2 for i in (1,2,3)]
            continue
        if not c or not l.strip():
            continue
        w,v,left = min(c[1]-c[0],c[2]-c[1]),['']*3,len(l)
        put = lambda x:'' if x.strip('-—')=='' else x.replace(' ','').replace(',','').lstrip('+')
        cell = rf'({NUM}|[-—]+)'
        whole = re.search(rf'(?<!\S){cell}\s+{cell}\s+{cell}(?:\s+\S{{1,5}})?\s*$',l)
        if whole and abs((whole.start(1)+whole.end(1))/2-c[0])<1.2*w:          # three cells: their order counts, not their place
            v,left = [put(x) for x in whole.groups()],whole.start(1)
        else:
            for m in re.finditer(rf'(?<!\S){cell}(?!\S)',l):
                x = (m.start()+m.end())/2
                k = min(range(3),key=lambda i:abs(x-c[i]))
                if m.start()>c[0]-w and x<c[2]+w:
                    if abs(x-c[k])>.55*w and put(m[1]) or v[k]:                # between two columns
                        v[k] = 'unclear'
                    else:
                        v[k] = put(m[1])
                    left = min(left,m.start())
        out.append((re.sub(r'\s+',' ',l[:left]).strip(),v))
    return out


class Sheet:
    def __init__(s,pdf):
        s.pdf = pdf
        s.pages = [text(pdf,i).replace('\uf0b0','°').replace('\x02',' ') for i in range(1,page_count(pdf)+1)]
        s.flat = [re.sub(r'\s+',' ',p) for p in s.pages]
        s.rows = [(i+1,*r) for i,p in enumerate(s.pages) for r in table(p)]

    def find(s,rx):
        for i,p in enumerate(s.flat):
            m = re.search(rx,p)
            if m:
                return i+1,m
        return None,None

    def row(s,label):
        steps = label.split('>>')
        at = 0
        for k,rx in enumerate(steps):
            last = k==len(steps)-1
            while at<len(s.rows) and not (re.search(rx,s.rows[at][1]) and (not last or any(s.rows[at][2]))):
                at += 1
            if at==len(s.rows):
                return None
            if last:
                return s.rows[at]


def variables(s,wanted):
    out = {}
    for name,rx in wanted.items():
        for one in rx if isinstance(rx,tuple) else (rx,):
            _,m = s.find(one)
            if m:
                out[name] = m[1].replace(' ','')
                break
    return out


def place(key):
    return ('thermal characteristics' if key.startswith('theta') else 'ratings' if key in ('vds_max_V','vgs_max_V','id_A','idm_A','pd_W','tj_max_C','eas_J','id_tc100_A','vgs_max_surge_V','vgs_drive_V') else
            'electrical characteristics')


def params(s,rows,V,show=False):
    out,lost = {},[]
    for line in filter(None,(l.strip() for l in rows.splitlines())):
        key,rest = line.split('|',1)
        rx,factor,cond = rest.rsplit('|',2)
        may = key.startswith('?')
        key = key.lstrip('?')
        if key in out:
            continue
        if may and any(n not in V for n in re.findall(r'\{(\w+)\}',key)):
            lost.append(key)
            continue
        key = key.format(**V)
        need = re.findall(r'\{([a-z]\w*)\}',cond+factor+rx)
        for n in need:
            rx = rx.replace('{'+n+'}',V.get(n,''))
        if any(n not in V for n in need):
            if may:
                lost.append(f'{key} ({[n for n in need if n not in V]})')
                continue
            raise ValueError(f'{key}: {need} not in {sorted(V)}')
        if rx.startswith('~'):
            page,m = s.find(rx[1:].replace('TRIPLE',TRIPLE))
            v = [m.groupdict().get(k) for k in ('min','typ','max')] if m else None
            v = v and [x and x.strip('-') and x.replace(' ','').replace(',','').lstrip('+') for x in v]
        else:
            hit = s.row(rx)
            page,v = (hit[0],hit[2]) if hit else (None,None)
        if not v or not any(v):
            if may:
                lost.append(key)
                continue
            raise ValueError(f'{key}: no row {rx}')
        if 'unclear' in v:
            raise ValueError(f'{key}: a number between two columns on p. {page}')
        f = float(factor.format(**V) or 1)
        p = {k:sig(float(x.replace('±','')) *f,6) for k,x in zip(('min','typ','max'),v) if x}
        if v[2] and v[2].startswith('±'):
            p['min'] = -p['max']
        out[key] = dict(p,cond=cond.format(**V),src='ds',loc=f'p. {page} {place(key)}')
        if show:
            print(f'  {key:24}{p}  {out[key]["cond"]}')
    if lost and show:
        print('  rows not in this sheet:',', '.join(lost))
    return out


def turned(g,cs,kx,ky):
    """A figure and its curves with the sign of an axis turned."""
    x0,x1,y0,y1 = g['limits']
    lim = (*sorted((kx*x0,kx*x1)),*sorted((ky*y0,ky*y1)))
    return {**g,'limits':lim},[sorted((kx*x,ky*y) for x,y in c) for c in cs]


def corner(pdf,page,caption):
    """The axis ends of a plot of the third quadrant, whose labels stand above it and right of it."""
    frame = figauto.locate(str(pdf),page,caption,True)[0]
    x0,y0,x1,y1 = frame
    lab = figauto.labels(figvec._words(str(pdf),page))
    top = [(x,v,p) for x,y,v,l,r,p in lab if x0-8<x<x1+10 and y0-18<y<y0-1]
    right = [(y,v,p) for x,y,v,l,r,p in lab if y0-7<y<y1+7 and x1+1<l<x1+30]
    ends = []
    for name,got,lo,hi in (('x',top,x0,x1),('y',right,y1,y0)):
        a = figauto.axis(got,lo,hi)
        if not a:
            raise ValueError(f'p. {page} {caption}: the {name} labels {[v for _,v,_ in got]} do not read')
        span = abs(a[2]-a[1])
        ends.append((a[0]+'!',figauto.nice(a[0],a[1],span),figauto.nice(a[0],a[2],span)))
    return tuple(ends)


def united(g,pieces=None,near=.02):
    """The curves of a figure drawn in pieces: a piece goes on where another ends; near: the largest gap, a part of the frame."""
    fx,fy = figcurves.unit(g)
    far = lambda a,b:math.hypot(fx(a[0])-fx(b[0]),fy(a[1])-fy(b[1])) if fx(b[0])>fx(a[0])-.02 else 9
    cs = [sorted(q['points']) if q['points'][0][0]>q['points'][-1][0] else list(q['points']) for q in ([dict(points=q) for q in pieces] if pieces else g['traces'])]
    while True:
        hit = min(((far(a[-1],b[0]),i,j) for i,a in enumerate(cs) for j,b in enumerate(cs) if i!=j),default=(9,0,0))
        if hit[0]>near:
            return [sorted(q) for q in cs]
        _,i,j = hit
        cs = [q for k,q in enumerate(cs) if k not in (i,j)]+[cs[i]+cs[j]]


def middle(outline):
    """The middle line of a monotone curve drawn as a filled outline [(x, y)], x ascending: cut across where the line runs flat, along where it runs
    steep, the ends left out by the width of the line."""
    ring = list(zip(outline,outline[1:]+outline[:1]))
    cuts = []
    for i in (0,1):
        lo,hi = min(q[i] for q in outline),max(q[i] for q in outline)
        for k in range(1,n:=max(2,int((hi-lo)/.4))):
            s = lo+(hi-lo)*(k+.013)/n
            c = [u[1-i]+(v[1-i]-u[1-i])*(s-u[i])/(v[i]-u[i]) for u,v in ring if (u[i]-s)*(v[i]-s)<0]
            if len(c)==2:
                cuts.append((abs(c[0]-c[1]),i,s,sum(c)/2,min(s-lo,hi-s)))
    if not cuts:
        return []
    wide = sorted(c[0] for c in cuts)[len(cuts)//4]
    q = sorted((s,m) if i==0 else (m,s) for t,i,s,m,end in cuts if t<1.5*wide and end>.7*wide)
    return [a for a,b in zip(q,[(-1e9,0),*q]) if a[0]>b[0]]


def outlined(pdf,page,at,n):
    """(figure, curves) of a plot whose curves are each one filled outline, drawn on beyond the frame; at: a point inside the frame."""
    (x0,y0,x1,y1),below,left = figauto.locate(pdf,page,at)
    (kx,a,b),(ky,c,d) = [(k,figauto.nice(k,u,s),figauto.nice(k,v,s)) for lab,lo,hi in ((below,x0,x1),(left,y1,y0)) for k,u,v in (figauto.axis(lab,lo,hi),) for s in (abs(math.log10(v/u) if k=='log' else v-u),)]
    to = lambda kind,u,v,q:u*(v/u)**q if kind=='log' else u+(v-u)*q
    svg = figvec._tool('pdftocairo','-svg','-f',str(page),'-l',str(page),pdf,'-')
    out = []
    for m in re.finditer(r'<path style=" *stroke:none;fill-rule:\w+;fill:rgb\(([\d.]+)%[^"]*" d="([^"]*)"',svg[svg.find('</defs>'):]):
        for part in m[2].split('M')[1:] if float(m[1])<40 else ():
            p = [(float(u),float(v)) for u,v in re.findall(r'(-?[\d.]+) (-?[\d.]+)',part)]
            if len(p)>24 and max(x for x,_ in p)-min(x for x,_ in p)>.3*(x1-x0):
                q = figvec._clip(middle(figvec.outline(part)),x0,y0,x1,y1)
                if len(q)>4 and q[-1][0]-q[0][0]>.3*(x1-x0):
                    out.append([(to(kx,a,b,(x-x0)/(x1-x0)),to(ky,c,d,(y1-y)/(y1-y0))) for x,y in q])
    if len(out)!=n:
        raise ValueError(f'p. {page} {at}: {len(out)} outlines look like curves, not {n}')
    return dict(x=kx,y=ky,limits=(a,b,c,d),frame=(x0,y0,x1,y1),title='',traces=[]),out


class Curves:
    def __init__(c,s,rec,f,show):
        c.s,c.rec,c.f,c.show = s,rec,f,show
        c.P,c.C = rec['params'],rec['curves']

    def page(c,caption):
        for i,p in enumerate(c.s.flat):
            if re.search(caption.removeprefix('^^'),p) and i>0:
                return i+1
        raise ValueError(f'no figure {caption}')

    def read(c,role):
        spec = c.f['figs'].get(role)
        if spec is None or role in c.f.get('skip',{}):
            return None
        caption,n,*opt = spec
        opt = dict(opt[0]) if opt else {}
        page = opt.pop('page',None) or c.page(caption)
        if opt.pop('corner',None):
            opt['ends'] = corner(c.s.pdf,page,caption)
        if opt.pop('snap',None):
            opt['ends'] = snapped(c.s.pdf,page,caption)
        most,whole = opt.pop('most',None),opt.pop('whole',None)           # whole: the curves are cut under their labels; so many there are
        at = opt.pop('at',None)                                         # a point inside the frame, page points: the caption stands at a table's cell
        name = caption
        if at:
            caption = at
        if 'grid' in opt:                                   # a plot whose grid lines tell its frame; grid: the axis ends its labels do not give
            at = [g for g in partgen_optimos.figures(str(c.s.pdf),page) if re.search(caption.removeprefix('^^'),g['title']) and ('limits' in g or 'residual' not in g and opt['grid'])]
            at = [g for g in at if 'limits' in g] or at[:1]
            if not at:
                raise ValueError(f'p. {page} {caption}: no plot with readable axes')
            if opt.pop('pieces',None):                       # curves cut where a label or a dash stands on them
                g,cs = at[0],united(at[0])
                if len(cs)!=n:
                    raise ValueError(f'p. {page} {caption}: {len(cs)} curves of {len(g["traces"])} pieces, not {n}')
                c.at = page,caption.removeprefix('^^')
                return {**g,'x':g['x'],'y':g['y']},cs
            x0,y0,x1,y1 = at[0]['frame']
            ends = opt.pop('grid')
            if not ends:
                a = at[0]['limits']
                ends = [(('log!' if key!='linear' else 'linear!'),float(f'{u:.2g}') if key!='linear' else round(u,2)+0.,float(f'{v:.2g}') if key!='linear' else round(v,2)+0.) for key,u,v in ((at[0]['x'],a[0],a[1]),(at[0]['y'],a[2],a[3]))]
            opt['ends'] = tuple(ends)
            caption = ((x0+x1)/2,(y0+y1)/2)
        if opt.pop('outline',None):
            c.at = page,name.removeprefix('^^')
            return outlined(str(c.s.pdf),page,at,n)
        for i,want in enumerate(n if isinstance(n,tuple) else (n,)):
            try:
                g,cs = figauto.read(str(c.s.pdf),page,caption,want,**{'held':True,**opt})
                break
            except ValueError:
                if i==(len(n) if isinstance(n,tuple) else 1)-1:
                    raise
        if whole:
            cs = united(g,cs,.25)
            if len(cs)!=whole:
                raise ValueError(f'p. {page} {name}: {len(cs)} curves, not {whole}')
        if most:                                            # a second set of coarse lines lies in the same frame
            cs = sorted(cs,key=len)[-most:]
        c.at = page,re.sub(r'\\','',caption.removeprefix('^^')) if isinstance(caption,str) else name.removeprefix('^^')
        return g,cs

    def store(c,key,x,y,points,cond,g,sy=1.,note=None,title=None):
        x0,x1,y0,y1 = g['limits']
        ex,ey = 1e-3*(x1-x0),1e-3*(y1-y0)
        pts = [(min(max(a,x0),x1),min(max(b,y0),y1)) for a,b in points if x0-20*ex<=a<=x1+20*ex and (g['y']=='log' and b>0 or g['y']!='log')]
        pts,e = figread.fewer(pts,g)
        fit = lambda a:a.replace('log','logarithmic')
        pts = [[sig(0. if abs(a)<.2*ex and g['x']!='log' else a),sig((0. if abs(b)<.2*ey and g['y']!='log' else b)*sy)] for a,b in pts]
        pts = [p for i,p in enumerate(pts) if i==0 or p[0]>pts[i-1][0]]
        c.C[key] = dict(x=x,y=y,points=pts,cond=cond,method='digitized',src='ds',loc=f'p. {c.at[0]}, "{title or c.at[1]}"',uncertainty=EXACT+f'{fit(g["x"])} x, {fit(g["y"])} y; '+figread.said(e))
        if note:
            c.C[key]['note'] = note

    def against(c,role,what,got,want):
        off = got/want-1
        if c.show:
            print(f'  {role}: {what} reads {got:.4g}, table {want:g} ({off:+.1%})')
        if abs(off)>(.45 if what=='crss_pF' else LIMIT) and role not in c.f.get('apart',()):
            raise ValueError(f'{role} {what}: figure {got:.4g}, table {want:g}')
        return f'reads {got:.3g} against {want:g} typ in the table'+(f' ({off:+.0%}: the figure and the table disagree)' if abs(off)>.1 else '')


def figures(s,rec,f,V,show):
    """The curves every family draws, and what follows from them."""
    c = Curves(s,rec,f,show)
    P,C = rec['params'],rec['curves']
    typ = lambda k:P.get(k,{}).get('typ')
    title = f.get('titles',{})
    got = c.read('rds_t')
    if got:
        g,cs = got
        pick,cond = f['rds_t']
        cs.sort(key=lambda q:-figcurves.value(q,min(125,q[-1][0])))
        q = cs[pick]
        at = figcurves.value(q,25)
        if not at:
            raise ValueError('RDS(on) against temperature does not reach 25 C')
        note = None
        unit = f.get('rds_t_unit')
        if unit:
            note = f'at 25 C the figure '+c.against('rds_t','25 C',at*unit,typ('rds_on_mohm'))+'; the curve is divided by its own value at 25 C'
        elif abs(at-1)>.05:
            raise ValueError(f'normalized RDS(on) reads {at:.3g} at 25 C')
        for t in (125,150,175):
            hot = typ(f'rds_on_{t}C_mohm')
            r = figcurves.value(q,min(t,q[-1][0])) if q[-1][0]>t-4 else None
            if hot and r:
                txt = c.against('rds_t',f'{t} C',r/at*typ('rds_on_mohm'),hot)
                note = (note+'; ' if note else '')+f'at {t} C it gives a resistance that '+txt
        x0,x1,y0,y1 = g['limits']
        c.store('rds_on_vs_temperature','temperature_C','rds_on_normalized_ratio',[(a,b/at) for a,b in q],cond.format(**V)+'; normalized to 25 C',{**g,'limits':(x0,x1,y0/at,y1/at)},note=note,title=title.get('rds_t'))
    got = c.read('rds_v')
    if got:
        g,cs = got
        pick,cond,unit = f['rds_v']
        lo = max(q[0][0] for q in cs)
        lo += f.get('rds_lo',.3)*(min(q[-1][0] for q in cs)-lo)
        cs.sort(key=lambda q:-figcurves.value(q,lo))
        for key,(k,cond) in (pick if isinstance(pick,dict) else {'rds_on_vs_vgs_25C':(pick,cond)}).items():
            q = cs[k]
            v = float(V['vg'])
            r = figcurves.value(q,min(v,q[-1][0])) if q[-1][0]>v-.1 else None
            note = f'at {v:g} V '+c.against('rds_v',f'{v:g} V',r*unit,typ('rds_on_mohm')) if r and '25C' in key else None
            c.store(key,'vgs_V','rds_on_mohm',q,cond.format(**V),g,unit,note,title.get('rds_v'))
    got = c.read('rds_i')
    if got:
        g,cs = got
        mid = (max(q[0][0] for q in cs)+min(q[-1][0] for q in cs))/2
        cs.sort(key=lambda q:-figcurves.value(q,mid))
        for key,(k,cond) in f['rds_i'].items():
            q,unit,note = cs[k],f.get('rds_i_unit',1.),None
            i = float(V.get('idr',0))
            if '25C' in key and '125C' not in key and i and typ('rds_on_mohm'):      # the cold curves cross: the one of 25 C is known by the table
                near = [(abs(math.log(figcurves.value(a,i)*unit/typ('rds_on_mohm'))),n) for n,a in enumerate(cs) if a[0][0]<=i<=a[-1][0]]
                if not near:
                    continue
                q = cs[min(near)[1]]
                note = f'at {i:g} A '+c.against('rds_i','25 C',figcurves.value(q,i)*unit,typ('rds_on_mohm'))
            c.store(key.format(**V),'id_A','rds_on_mohm',q,cond.format(**V),g,unit,note,title.get('rds_i'))
    got = c.read('cap')
    if got:
        g,cs = got
        k = f.get('cap_unit',1.)
        v = float(V['vc'])
        cs = [figcurves.dense(q,g) for q in cs]
        v = min(v,*(q[-1][0] for q in cs))
        if v<.94*float(V['vc']):
            raise ValueError(f'capacitance curves end at {v:g} V')
        cs.sort(key=lambda q:-figcurves.value(q,v))
        for key,name,q in zip(('ciss_vs_vds','capacitance_vs_vds','crss_vs_vds'),('ciss_pF','coss_pF','crss_pF'),cs):
            note = f'at {v:.4g} V '+c.against('cap',name,figcurves.value(q,v)*k,typ(name)) if typ(name) else None
            c.store(key,'vds_V',name,q,f'{name[0].upper()+name[1:4]}, VGS 0 V, {V["fc"]}',g,k,note,title.get('cap'))
        p = np.array(cs[1])
        lead = p[0,0]
        x = np.linspace(0,v,20001)
        y = np.interp(x,p[:,0],p[:,1])*k
        held = f'; the curve starts at {lead:.2g} V and is held constant below' if lead>.005 else ''
        have = 'qoss_nC' in P
        whole = dict(cond=f'VDS {v:.4g} V, VGS 0 V'+('' if have else '; not tabulated'),method='computed',src='ds',loc=f'integral of the Coss curve (p. {c.at[0]}) from 0 to {v:.4g} V'+held)
        P['qoss_from_coss_nC' if have else 'qoss_nC'] = dict(typ=sig(float(np.sum((y[1:]+y[:-1])*np.diff(x))/2)/1e3,3),**whole)
        P['eoss_from_coss_nJ' if 'eoss_nJ' in P else 'eoss_nJ'] = dict(typ=sig(float(np.sum((y[1:]*x[1:]+y[:-1]*x[:-1])*np.diff(x))/2)/1e3,3),**{**whole,'loc':whole['loc'].replace('the Coss curve','Coss times VDS over the Coss curve')})
        if 'eoss_said' in f:
            P['eoss_nJ']['cond'] = P['eoss_nJ']['cond'].replace('not tabulated',f['eoss_said'])
        for a,b in (('qoss_nC','qoss_from_coss_nC'),('eoss_nJ','eoss_from_coss_nJ')):
            m = re.search(r'VDS (?:0 to )?([\d.]+) V',P.get(a,{}).get('cond',''))
            if b in P and m and abs(float(m[1])/v-1)<.02 and typ(a):
                P[b]['note'] = c.against('coss_int',b,P[b]['typ'],typ(a))
        if 'co_er_pF' in P:                                                    # the same energy, printed as a capacitance
            top = float(re.search(r'0 to ([\d.]+) V',P['co_er_pF']['cond'])[1])
            if top<=v*1.001:
                i = x<=top
                own = float(np.sum((y[i][1:]*x[i][1:]+y[i][:-1]*x[i][:-1])*np.diff(x[i])))/top**2
                if abs(own/typ('co_er_pF')-1)>.25:
                    P['co_er_pF']['note'] = f'the Coss curve (p. {c.at[0]}) gives {own:.3g} pF over the same range ({own/typ("co_er_pF")-1:+.0%}: the figure and the table disagree)'
    got = c.read('gate')
    if got:
        g,cs = got
        pick,cond = f['gate']
        cs.sort(key=lambda q:q[-1][0])
        if pick=='gate_n':
            pick = V['gate_n']
            if pick is None:
                raise ValueError('no curve for the drain voltage of the table')
        q = cs[pick]
        v = float(V['vq'])
        low = float(V.get('vq0',0))
        up = figcurves.crossing(q,min(v,q[-1][1]))
        down = figcurves.crossing(q,low) if low<q[-1][1] and q[0][1]<low-.01 else q[0][0]
        note = f'from {low:g} to {v:g} V '+c.against('gate','Qg',up-down,typ('qg_nC')) if up and q[-1][1]>v-.3 and typ('qg_nC') else None
        if q[0][1]<-.01:                                                       # magnitudes only: the part of the curve below zero gate voltage is told in the note
            zero = figcurves.crossing(q,0.)
            note = (note+'; ' if note else '')+f'the figure starts at {q[0][1]:.3g} V; the {zero-q[0][0]:.3g} nC up to 0 V are left out here, and the charge axis is that of the figure'
            q = [(zero,0.)]+[a for a in q if a[0]>zero and a[1]>0]
        c.store('gate_charge','gate_charge_nC','vgs_V',q,cond.format(**V),g,1.,note,title.get('gate'))
        if typ('qgs_nC') and typ('qgd_nC') and 'vgs_plateau_V' not in P:
            mid = down+typ('qgs_nC')+typ('qgd_nC')/2
            P['vgs_plateau_V'] = dict(typ=sig(figcurves.value(q,mid),3),cond=cond.format(**V)+'; VGS at Qgs + Qgd/2 on the gate-charge curve',method='digitized',src='ds',loc=C['gate_charge']['loc'])
    got = c.read('vth')
    if got:
        g,cs = got
        c.store('threshold_vs_temperature','temperature_C','vgs_th_V',cs[0],f['vth'].format(**V),g,1.,None,title.get('vth'))
        if typ('vgs_th_V') and cs[0][0][0]<=25:
            C['threshold_vs_temperature']['note'] = 'at 25 C '+c.against('vth','25 C',figcurves.value(cs[0],25),typ('vgs_th_V'))
    for role in ('rev','rev_hot','diode'):
        got = c.read(role)
        if not got:
            continue
        g,cs = got
        if g['limits'][0]<0 and g['limits'][1]<=-.02*g['limits'][0] or f.get('rev_sign'):
            g,cs = turned(g,cs,-1,-1)
        level = .5*min(q[-1][1] for q in cs) if g['y']!='log' else .3*min(q[-1][1] for q in cs)
        cs.sort(key=lambda q:-figcurves.crossing(q,level))          # the largest voltage first
        for key,(k,cond) in f[role].items():
            q = cs[k]
            toe = max((i for i,a in enumerate(q) if a[1]<=.005*q[-1][1]),default=0)       # below it the line lies on the axis
            q = q[toe:]
            vf,note = P.get('body_diode_vf_V',{}),None
            m = re.search(r'IS ([\d.]+) A',vf.get('cond',''))
            if '25C' in key and '125C' not in key and m and 'typ' in vf and q[0][1]<=float(m[1])<=q[-1][1] and 'body_diode' in key:
                note = f'at {float(m[1]):g} A '+c.against(role,'VSD',figcurves.crossing(q,float(m[1])),vf['typ'])
            c.store(key.format(**V),'vsd_V','source_current_A',q,cond.format(**V),g,f.get('is_unit',1.),note,title.get(role))
    if figread.misplaced(C):
        raise ValueError(figread.misplaced(C))


FAMILIES = {}
GAPS = dict(rg_ohm='The sheet gives no gate resistance.',qrr_nC='The sheet gives no reverse-recovery charge.',theta_jc_K_W='The sheet gives no junction-to-case value.',
            rds_on_vs_temperature='The sheet has no such figure.',capacitance_vs_vds='The sheet has no such figure.',qoss_nC='Not tabulated, and there is no Coss curve to integrate.',
            qg_nC='The sheet gives no gate charge.',qgs_nC='The sheet gives no gate-to-source charge.',qgd_nC='The sheet gives no gate-to-drain charge.',body_diode_vf_V='The sheet gives no reverse voltage.',
            stock='No distributor listing looked up.',theta_ja_K_W='The sheet gives no junction-to-ambient value.')
THT = 'Through-hole. The sheet gives no hole or land pattern, so none is stored.'


PLAIN = figvec._tool


def formed(*command):
    """pdftocairo's drawing of a page whose plots are form objects: their paths, which it keeps apart as named surfaces, put in their place."""
    out = PLAIN(*command)
    if '-svg' not in command:
        return out
    add = []
    for name,dx,dy in re.findall(r'<use xlink:href="#(surface\d+)" transform="matrix\(1,0,0,1,([-\d.]+),([-\d.]+)\)"/>',out):
        start = out.index(f'<g id="{name}"')
        depth = 0
        for m in re.finditer(r'<g\b|</g>',out[start:]):
            depth += 1 if m[0]=='<g' else -1
            if not depth:
                break
        for tag in re.findall(r'<path\b[^>]*>',out[start:start+m.end()],re.S):
            line = re.fullmatch(r'M ([\d.]+) ([\d.]+) L ([\d.]+) ([\d.]+) ',re.search(r' d="([^"]*)"',tag)[1])
            if line and 4.5<abs(float(line[1])-float(line[3]))+abs(float(line[2])-float(line[4]))<5.5 and (line[1]==line[3] or line[2]==line[4]):
                continue                                            # a tick outside the frame, which would be taken for the end of the axis
            m1 = re.search(r'transform="matrix\(([^)]*)\)"',tag)
            v = [float(x) for x in re.split(r'[ ,]+',m1[1].strip())] if m1 else [1.,0.,0.,1.,0.,0.]
            put = 'transform="matrix({},{},{},{},{},{})"'.format(*v[:4],v[4]+float(dx),v[5]+float(dy))
            add.append(tag.replace(m1[0],put) if m1 else tag[:-2]+' '+put+'/>')
    return out.replace('</svg>','\n'.join(add)+'\n</svg>')


def record(name,cache,show=False):
    fam = next(f for f in FAMILIES.values() if name in f['parts'])
    own = fam['parts'][name]
    f = {**fam,**own}
    for k in ('gaps','skip','vars','figs','titles'):
        f[k] = {**fam.get(k,{}),**own.get(k,{})}
    f['figs'] = {k:v for k,v in f['figs'].items() if v}
    pdf = cache/(f['file'] if 'file' in own else fam['file'](name))
    pdf = pdf.with_name(pdf.name+'.pdf')
    s = Sheet(pdf)
    if not s.find(re.escape(f.get('printed',name)))[0]:
        raise ValueError(f'{name} is not in the sheet')
    figvec._tool = formed if f.get('forms') else PLAIN
    V = {**(f['special'](s) if 'special' in f else {}),**variables(s,f['vars']),**own.get('set',{})}
    if show:
        print(name,V)
    P = params(s,own.get('rows','')+'\n'+fam['rows'],V,show)
    for k in own.get('drop',()):
        P.pop(k,None)
    if 'vgs_max_V' in P and f.get('vgs_minus') and P['vgs_max_V'].get('min',-1)>0:         # the font of the sheet loses the minus sign in the text; the rendered page shows it
        P['vgs_max_V']['min'] *= -1
    if 'vgs_max_V' in P and f.get('vgs_both'):
        P['vgs_max_V'] = {'min':-P['vgs_max_V']['max'],**P['vgs_max_V']}
    if 'qrr_with_qoss' in f:
        page,m = s.find(f['qrr_with_qoss'])
        if not m:
            raise ValueError('the sheet does not say that the recovery charge includes the output charge')
        q = dict(typ=1.,cond='1: qrr_nC holds the capacitive charge of the output (Qoss) too, by the words of the sheet; not to be added a second time',src='ds',loc=f'p. {page} "{m[0].replace(" vj","")}"')
        P = {a:b for k,v in P.items() for a,b in ((k,v),*([('qrr_includes_qoss_ratio',q)] if k=='qrr_nC' else []))}
    page,m = s.find(f['revision'])
    if not m:
        raise ValueError('no revision')
    url = next(u for u in (pdf.with_suffix('.url'),Path(str(pdf)+'.url')) if u.exists()).read_text().split()[0].replace('http://','https://')
    date = datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat()
    ds = dict(id='ds',kind='datasheet',url=url,revision=re.sub(r'\s+',' ',m[1] if m.groups() else m[0]).strip(),retrieved=date,sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    if '/lcsc/' in str(pdf):
        ds['note'] = f"copy of the maker's sheet kept by LCSC under {pdf.stem}"
    pk = f['package']
    package = {**(fam['packages'][pk] if isinstance(pk,str) else pk),'src':'ds'}
    if 'on' in package:                               # words the page of the drawing prints
        i,_ = s.find(package.pop('on'))
        if not i:
            raise ValueError('package drawing not found')
        package['loc'] = f'p. {i} '+package['loc']
    elif 'page' in package:
        package['loc'] = f'p. {package.pop("page") if package["page"]>0 else len(s.pages)+1+package.pop("page")} '+package['loc']
    rec = dict(schema=partlib.SCHEMA,mpn=f.get('mpn',name),manufacturer=f['maker'],**{'class':'mosfet'},polarity='N',status='research record',summary='',family=f['family'],
               variants=[dict(mpn=a,note=b) for a,b in f.get('variants',[])],sources=[ds],package=package,params=P,curves={},models=f.get('models',[]),gaps=[],notes=[n.format(**V) for n in [*fam.get('notes',[]),*own.get('more',[])]])
    figures(s,rec,f,V,show)
    why = {**GAPS,**f['gaps']}
    for k,v in f['skip'].items():
        for key in dict(cap=('capacitance_vs_vds','qoss_nC'),rds_t=('rds_on_vs_temperature',),gate=('gate_charge',),rds_v=('rds_on_vs_vgs_25C',),rev=('body_diode_25C',),diode=('body_diode_25C',)).get(k,(k,)):
            why[key] = v
    for k in (*partlib.REQUIRED['mosfet'],'theta_ja_K_W','stock','spice_model',*(k for k in why if k.startswith('package') or k in('gate_charge','rds_on_vs_vgs_25C','body_diode_25C') and (k in f['gaps'] or k in why and k not in GAPS))):
        if k not in P and k not in rec['curves'] and k not in {g['key'] for g in rec['gaps']} and not (k=='spice_model' and rec['models']):
            rec['gaps'].append(dict(key=k,reason=why[k]))
    r = P['rds_on_mohm']
    part = lambda p,unit,scale=1:' / '.join(f'{p[k]/scale:g}' for k in ('typ','max') if k in p)+f' {unit}'+(' typ/max' if len({'typ','max'}&set(p))==2 else ' typ' if 'typ' in p else ' max')
    g = P['vgs_max_V']
    rec['summary'] = (f"{rec['mpn']}: {P['vds_max_V']['max']:g} V N-channel {f['kind']}, "+(part(r,'mohm') if r.get('typ',r.get('max'))<1000 else part(r,'ohm',1000))+f" at {V.get('drive','VGS '+V['vg']+' V')}, "
                      +(f"Qg {part(P['qg_nC'],'nC')}, " if 'qg_nC' in P else '')+(f"{f['recovery']}, " if 'recovery' in f else f"Qrr {P['qrr_nC']['typ']:g} nC, " if 'typ' in P.get('qrr_nC',{}) else '')
                      +(f"gate limits {g['min']:g} to {g['max']:g} V, " if 'max' in g else f"gate driven by a current, limit {g['min']:g} V, ")+f"{package['name'].split(' (')[0]}.")
    if 'ambiguities' in f:
        rec['ambiguities'] = [dict(kind=k,keys=keys.split(),says=a,used=b) for k,keys,a,b in f['ambiguities']]
    return json.loads(json.dumps(rec))


# --- ROHM SiC MOSFETs -------------------------------------------------------------------------------------------------------------
ROHM = {
 'TO-247N':dict(name='TO-247-3 (ROHM TO-247N)',body_mm=[21.0,16.0,5.2],pins={'1':'G','2':'D','3':'S'},on='Package Dimensions',loc='package dimensions: body 21.0 x 16.0 mm nominal, height 5.0 +/- 0.2, leads in line at 5.45 mm, 1.2 x 0.6 mm',note=THT+' The tab is the drain.'),
 'TO-247N old':dict(name='TO-247-3 (ROHM TO-247N)',pins={'1':'G','2':'D','3':'S'},page=1,loc='outline and inner circuit',note='Through-hole. The sheet has no dimensioned drawing.'),
 'TO-3PFM':dict(name='TO-3PFM (ROHM, fully moulded)',pins={'1':'G','2':'D','3':'S'},page=1,loc='outline and inner circuit',note='Through-hole.'),
 'TO-247-4L':dict(name='TO-247-4 (ROHM TO-247-4L)',body_mm=[23.45,16.0,5.2],pins={'1':'D','2':'S (power source)','3':'S (driver source, gate return)','4':'G'},on='Package Dimensions',
    loc='package dimensions: body 23.45 x 16.00 mm nominal, height 5.00 +/- 0.20, leads at 5.08 (1 to 2) and 2.54 mm',note=THT+' The tab is the drain.'),
 'TO-263-7L':dict(name='TO-263-7 (ROHM TO-263-7L)',body_mm=[10.2,9.1,4.7],pins={'1':'G','2':'S (driver source, gate return)',**{str(i):'S (power source)' for i in range(3,8)},'8':'D (tab)'},
    lands_mm=[*([i+1,round(-3.81+1.27*i,2),6.45,.9,3.4] for i in range(7)),[8,0,-3.95,11.0,8.4]],on='Package Dimensions',
    loc='package dimensions and, on the next page, the recommended footprint: tab 11.0 x 8.4 mm, leads 0.9 x 3.4 at 1.27, 16.3 over all; body nominal without the tab, height 4.5 + 0.2. Origin at the middle of the pattern, y down'),
}
ROHM_ROWS = r'''
vds_max_V|~Drain - [Ss]ource [Vv]oltage VDSS (?P<max>\d+) V|1|absolute maximum
id_A|~T[cC] = 25°C (?:ID )?(?:\*1 )?(?:ID )?(?P<max>[\d.]+) A|1|continuous, TC 25 C; limited by the junction temperature
id_tc100_A|~T[cC] = 100°C (?:ID )?(?:\*1 )?(?:ID )?(?P<max>[\d.]+) A|1|continuous, TC 100 C
idm_A|~ID,pulse(?: \*2)? (?P<max>[\d.]+) A|1|pulsed, 10 us, duty 1 % at most, TC 25 C
vgs_max_V|~VGSS(?:_DC)? (?P<min>-?\d+) to (?P<max>\+?\d+) V|1|DC, gate to source
vgs_max_surge_V|~(?:VGSS[-_]surge ?(?:\*\d )?|\(tsurge < 300ns\) VGSS_surge )(?P<min>-?\d+) to (?P<max>\+?\d+) V|1|surge shorter than 300 ns
?vgs_drive_V|~VGS_on \*6 \+(?P<min>\d+) to \+(?P<max>\d+) V|1|recommended turn-on gate voltage; 0 V recommended for turn-off
?vgs_drive_V|~VGS_op ?\*4 0 / \+(?P<max>\d+) V|1|recommended drive voltage: 0 V off, this value on
?pd_W|~(?:TC=25°C, See Fig.1|PD) (?P<max>\d+) ?W|1|TC 25 C
tj_max_C|~[Jj]unction temperature Tv?j (?P<max>\d+) °C|1|absolute maximum
bvdss_V|(?i)source breakdown>>(Tv?j = 25°C|V\(BR\)DSS)|1|VGS 0 V, ID {ibv} mA, 25 C
idss_uA|(?i)zero gate voltage>>Tv?j = 25°C|1|VDS {vds} V, VGS 0 V, 25 C
?idss_150C_uA|(?i)zero gate voltage>>Tv?j = 150°C|1|VDS {vds} V, VGS 0 V, 150 C
igss_nA|IGSS\+|1|VGS {vgp} V, VDS 0 V
igss_reverse_nA|IGSS-|1|VGS {vgn} V, VDS 0 V
vgs_th_V|(?i)gate threshold voltage|1|{vth}, 25 C
theta_jc_K_W|junction - case|1|junction to case
?theta_ja_K_W|junction - ambient|1|junction to ambient; the sheet does not describe the mounting
rds_on_mohm|(?i)static drain - source>>Tv?j = 25°C|{k}|VGS {vg} V, ID {idr} A, 25 C
?rds_on_125C_mohm|(?i)static drain - source>>^Tv?j = 125°C|{k}|VGS {vg} V, ID {idr} A, 125 C
?rds_on_150C_mohm|(?i)static drain - source>>^Tv?j = 150°C|{k}|VGS {vg} V, ID {idr} A, 150 C
rg_ohm|Gate input resistance|1|f 1 MHz, open drain
gfs_S|Transconductance|1|VDS 10 V, ID {idr} A
ciss_pF|Input capacitance|1|VDS {vc} V, VGS 0 V, f 1 MHz
coss_pF|Output capacitance|1|VDS {vc} V, VGS 0 V, f 1 MHz
crss_pF|Reverse transfer capacitance|1|VDS {vc} V, VGS 0 V, f 1 MHz
co_er_pF|Co\(er\)|1|VDS 0 to {ver} V, VGS 0 V
qg_nC|(?i)total gate charge|1|VDS {vgq} V, ID {idq} A, VGS {vq} V
qgs_nC|(?i)gate - source charge|1|VDS {vgq} V, ID {idq} A, VGS {vq} V
qgd_nC|(?i)gate - drain charge|1|VDS {vgq} V, ID {idq} A, VGS {vq} V
td_on_ns|Turn - on delay|1|{sw}
tr_ns|Rise time|1|{sw}
td_off_ns|Turn - off delay|1|{sw}
tf_ns|Fall time|1|{sw}
body_diode_vf_V|Forward voltage|1|IS {isd} A, VGS 0 V, 25 C
trr_ns|Reverse recovery time|1|{rr}, 25 C
qrr_nC|Reverse recovery charge|1|{rr}, 25 C
irrm_A|Peak reverse recovery|1|{rr}, 25 C
'''
ROHM_VARS = dict(ibv=r'VGS = 0 ?V, ID = ([\d.]+) ?mA',vds=r'VDS ?= ?(\d+)V, VGS = 0V|VDS =(\d+)V',vgp=r'VGS = \+?(\d+)V ?, VDS = 0V',vgn=r'VGS = (-?\d+)V ?, VDS = 0V',
    idr=r'VGS = 18V, ID = ([\d.]+)A',isd=r'VGS = 0V, IS = ([\d.]+)A',vc=r'VDS = (\d+)V Reverse transfer|Coss VDS = (\d+)V',ver=r'VDS = 0V to (\d+)V',header=r'RDS\(on\) \(Typ\.\) ([\d.]+ ?(?:m|W|Ω))')


def rohm_vars(s):
    """The conditions of a ROHM sheet; the three generations word them differently."""
    V = {'vg':'18','fc':'f 1 MHz, 25 C'}
    for k,rx in ROHM_VARS.items():
        _,m = s.find(rx)
        if m:
            V[k] = next(x for x in m.groups() if x).replace(' ','')
    V['k'] = '1' if 'm' in V['header'] else '1000'
    V['vgn'] = '-'+V['vgn'].lstrip('-')
    flat = ' '.join(s.flat[1:4])
    m = re.search(r'VGS ?\(th\)(?: \*\d)? VDS = (VGS|10V), ID = ([\d.]+)mA',flat)
    V['vth'] = f'VDS {m[1].replace("10V","10 V")}, ID {m[2]} mA'
    m = re.search(r'VDD = (\d+)V, VGS ?= ?18V .{0,30}?ID = ([\d.]+)A',flat)
    m = m or re.search(r'VDD = (\d+)V, ID ?= ?([\d.]+)A .{0,40}?VGS = 18V/0V',flat)
    if m:                                             # second generation: resistive load
        load = re.search(r'RL = ([\d.]+)',flat)[1]
        V['sw'] = f'VDD {m[1]} V, ID {m[2]} A, VGS 18 V, RG 0 ohm, resistive load {load} ohm'
    c = re.search(r'Gate Charge characteristics.*?(?:VDD|VDS) = (\d+)V.*?ID = ([\d.]+)A',flat)
    q = c or re.search(r'VDS = (\d+)V (?:Total Gate charge Qg \*\d - [\d.]+ - |Total Gate charge.{0,30}?)ID = ([\d.]+)A',flat)
    V['vgq'],V['idq'],V['vq'] = q[1],q[2],'18'
    if 'sw' not in V:
        m = re.search(r'VDS = (\d+)V Turn - on delay time.{0,40}?ID = ([\d.]+)A.*?VGS = \+?(\S+ ?/ ?\S+).*?RG = ([\d.]+)Ω',flat)
        load = re.search(r'RL = ([\d.]+)',flat)
        L = re.search(r'RG = [\d.]+Ω, L = (\d+)',flat)
        V['sw'] = f'VDS {m[1]} V, ID {m[2]} A, VGS {"18 to 0 V"}, RG {m[4]} ohm, '+(f'resistive load {load[1]} ohm' if load else f'inductive load {L[1]} uH' if L else 'inductive load')
    m = re.search(r'IF ?= ?([\d.]+)A.*?VR ?= ?(\d+)V.*?di/dt ?= ?(\d+)A',s.flat[3])
    V['rr'] = f'IF {m[1]} A, VR {m[2]} V, di/dt {m[3]} A/us'
    page = next(p for p in s.flat[6:9] if re.search(r'Fig\.1[013] Gate Threshold',p))
    m = re.search(r'= ([\d.]+) ?mA',page)
    V['vthf'] = f'VDS 10 V, ID {m[1]} mA' if m else V['vth']
    if not m:
        print('  threshold figure: conditions not read')
    return V


GEN2 = dict(figs=dict(rds_v=(r'^^Fig\.12 ',2),rds_t=(r'^^Fig\.13 ',2),cap=(r'^^Fig\.15 Typical Cap',3),gate=(r'^^Fig\.18 ',1),vth=(r'^^Fig\.10 ',1),diode=(r'^^Fig\.22 ',4)),
    rds_t=(1,'VGS 18 V, ID {idr} A'),rds_v=(1,'ID {idr} A, 25 C',1000.),diode={'body_diode_25C':(1,'VGS 0 V, 25 C, typical'),'body_diode_150C':(3,'VGS 0 V, 150 C, typical')},
    titles=dict(rds_v='Fig.12 Static Drain - Source On - State Resistance vs. Gate - Source Voltage',rds_t='Fig.13 Static Drain - Source On - State Resistance vs. Junction Temperature',cap='Fig.15 Typical Capacitance vs. Drain - Source Voltage',
                gate='Fig.18 Dynamic Input Characteristics',vth='Fig.10 Gate Threshold Voltage vs. Junction Temperature',diode='Fig.22 Body Diode Forward Current vs. Source - Drain Voltage'))
GEN3 = dict(apart=('cap',),figs=dict(rds_v=(r'^^Fig\.15 ',3),rds_t=(r'^^Fig\.16 ',3),cap=(r'^^Fig\.19 Typical Cap',3),gate=(r'^^Fig\.21 Dynamic',1),vth=(r'^^Fig\.13 ',1),rev=(r'^^Fig\.6 ',4),rev_hot=(r'^^Fig\.9 ',4)),
    rds_t=(1,'VGS 18 V, ID {idr} A'),rds_v=(1,'ID {idr} A, 25 C',1000.),rev={'body_diode_25C':(2,'VGS 0 V, 25 C, typical'),'reverse_conduction_vgs_m4V_25C':(0,'VGS -4 V, 25 C, typical')},rev_hot={'body_diode_150C':(2,'VGS 0 V, 150 C, typical')},
    titles=dict(rds_v='Fig.15 Static Drain - Source On - State Resistance vs. Gate - Source Voltage',rds_t='Fig.16 Static Drain - Source On - State Resistance vs. Junction Temperature',cap='Fig.19 Typical Capacitance vs. Drain - Source Voltage',
                gate='Fig.21 Dynamic Input Characteristics',vth='Fig.13 Gate Threshold Voltage vs. Junction Temperature',rev='Fig.6 Tvj = 25 C 3rd Quadrant Characteristics',rev_hot='Fig.9 Tvj = 150 C 3rd Quadrant Characteristics'))
GEN4 = dict(figs=dict(rds_v=(r'^^Fig\.13 ',3),rds_t=(r'^^Fig\.14 ',3),cap=(r'^^Fig\.17 Typical Cap',3),gate=(r'^^Fig\.19 Dynamic',1),vth=(r'^^Fig\.11 ',1),rev=(r'^^Fig\.5 ',(4,3)),rev_hot=(r'^^Fig\.7 ',(4,3))),
    rds_t=(1,'VGS 18 V, ID {idr} A'),rds_v=(1,'ID {idr} A, 25 C',1000.),rev={'body_diode_25C':(1,'VGS 0 V, 25 C, typical'),'reverse_conduction_vgs_m4V_25C':(0,'VGS -4 V, 25 C, typical')},rev_hot={'body_diode_150C':(1,'VGS 0 V, 150 C, typical')},
    titles=dict(rds_v='Fig.13 Static Drain - Source On - State Resistance vs. Gate - Source Voltage',rds_t='Fig.14 Static Drain - Source On - State Resistance vs. Virtual Junction Temperature',cap='Fig.17 Typical Capacitance vs. Drain - Source Voltage',
                gate='Fig.19 Dynamic Input Characteristics',vth='Fig.11 Gate Threshold Voltage vs. Virtual Junction Temperature',rev='Fig.5 Tvj = 25 C 3rd Quadrant Characteristics',rev_hot='Fig.7 Tvj = 150 C 3rd Quadrant Characteristics'))
SIC_GATE = 'The gate limits are not symmetrical: a driver for silicon MOSFETs that swings to its full negative supply can exceed the negative one.'
ROHM_FAMILY = dict(maker='ROHM',file=lambda n:f'rohm/{n.lower()}-e',vars={},special=rohm_vars,rows=ROHM_ROWS,packages=ROHM,revision=r'(\d+\.\w+\.\d{4} - Rev\.\w+|\d{4}\.\d+ - Rev\.\w+)',vgs_minus=True,rds_t_unit=1000.,
    kind='silicon carbide MOSFET',gate=(0,'VDS {vgq} V, ID {idq} A, 25 C'),vth='{vthf}',gaps=dict(spice_model='The sheet names no SPICE model; the maker\'s site was not searched for one.'))
for tag,gen,extra,names in (('2nd',GEN2,[],'SCT2080KE:TO-247N old SCT2160KE:TO-247N old SCT2280KE:TO-247N old SCT2450KE:TO-247N old SCT2H12NZ:TO-3PFM'),
                      ('3rd',GEN3,['The maker advises against a gate drive below 13 V: thermal runaway.'],'SCT3017AL:TO-247N SCT3022AL:TO-247N SCT3030AL:TO-247N SCT3060AL:TO-247N SCT3080AL:TO-247N SCT3120AL:TO-247N SCT3022KL:TO-247N SCT3030KL:TO-247N SCT3040KL:TO-247N SCT3080KL:TO-247N SCT3105KL:TO-247N SCT3160KL:TO-247N '
                       'SCT3060AR:TO-247-4L SCT3080AR:TO-247-4L SCT3040KR:TO-247-4L SCT3080KR:TO-247-4L SCT3105KR:TO-247-4L SCT3080AW7:TO-263-7L SCT3120AW7:TO-263-7L SCT3160KW7:TO-263-7L'),
                      ('4th',GEN4,[],'SCT4018KE:TO-247N SCT4036KE:TO-247N SCT4062KE:TO-247N SCT4026DE:TO-247N SCT4045DE:TO-247N SCT4013DR:TO-247-4L SCT4018KR:TO-247-4L SCT4036KR:TO-247-4L SCT4062KR:TO-247-4L SCT4026DR:TO-247-4L SCT4045DR:TO-247-4L SCT4026DW7:TO-263-7L SCT4045DW7:TO-263-7L SCT4062KW7:TO-263-7L')):
    FAMILIES['rohm'+tag[0]] = {**ROHM_FAMILY,**gen,'family':f'ROHM SCT{tag[0]}, {tag} generation silicon carbide (SiC) MOSFETs','notes':[SIC_GATE,*extra],
        'parts':{a:dict(package=b) for a,b in re.findall(r'(\w+):(.+?)(?= SCT|$)',names)}}
def around(s,label,up,down):
    """The text of the rows about the first one with this label, which has numbers."""
    hit = s.row(label)
    if not hit:
        raise ValueError(f'no row {label}')
    i = s.rows.index(hit)
    return ' '.join(r[1] for r in s.rows[max(0,i-up):i+down+1] if r[0]==hit[0])


def first(rx,*texts):
    for t in texts:
        m = re.search(rx,t)
        if m:
            return next(x for x in m.groups() if x).replace(' ','')
    raise ValueError(f'{rx} not in {texts[0][:300]!r}')


# --- onsemi SiC cascodes (formerly UnitedSiC, Qorvo) ------------------------------------------------------------------------------
CASCODE = {
 '340AN':dict(name='TO-247-4 (onsemi CASE 340AN)',body_mm=[20.96,15.9,5.31],pins={'1':'D','2':'S','3':'S (Kelvin source, gate return)','4':'G'},on=r'MECHANICAL CASE OUTLINE.*CASE 340AN',
    loc='case outline 340AN: D and E nominal, A maximum; leads at 5.08 (1 to 2) and 2.54 mm; pins from the drawing on p. 1',note=THT+' The case is the drain.'),
 '340AK':dict(name='TO-247-3 (onsemi CASE 340AK)',body_mm=[20.96,15.9,5.31],pins={'1':'G','2':'D','3':'S'},on=r'MECHANICAL CASE OUTLINE.*CASE 340AK',
    loc='case outline 340AK: D and E nominal, A maximum; leads in line at 5.44 mm; pins from the drawing on p. 1',note=THT+' The case is the drain.'),
 '418BA':dict(name='TO-263-7 (D2PAK-7, onsemi CASE 418BA)',body_mm=[10.18,9.08,4.56],pins={'1':'G','2':'S (Kelvin source, gate return)',**{str(i):'S' for i in range(3,8)},'8':'D (tab)'},
    lands_mm=[*([i+1,round(-3.81+1.27*i,2),6.25,.9,3.9] for i in range(7)),[8,0,-3.71,10.48,3.62],[8,-3.62,-6.86,3.24,2.68],[8,3.62,-6.86,3.24,2.68]],on=r'MECHANICAL CASE OUTLINE.*CASE 418BA',
    loc='case outline 418BA: E and D nominal, A maximum; recommended PCB footprint on the next page: tab 10.48 x 6.30 with a notch 4.00 x 2.68, leads 0.90 x 3.90 at 1.27, 6.20 between, 16.40 over all. Origin at the middle of the pattern, y down'),
 '418AJ':{**{k:v for k,v in onsemi_cases.CASES['418AJ'].items() if k in ('name','body_mm','lands_mm','pins')},'on':r'MECHANICAL CASE OUTLINE.*CASE 418AJ','loc':onsemi_cases.CASES['418AJ']['loc']},
}
CASCODE_ROWS = r"""
vds_max_V|~(?i)(?:Drain-Source Voltage VDS|VDS Drain-Source Voltage) (?P<max>\d+) V|1|absolute maximum
vgs_max_V|~(?i)(?:Gate-Source Voltage VGS|VGS Gate-Source Voltage) DC (?P<min>-\d+) to (?P<max>\+\d+)|1|DC, gate to source
?vgs_max_ac_V|~AC \(f > 1 Hz\) (?P<min>-\d+) to (?P<max>\+\d+)|1|AC, f above 1 Hz
id_A|~Continuous Drain Current \(Note 1\) (?:ID )?{idr1} (?P<max>[\d.]+)|1|{idc}
?id_tc100_A|~TC = 100 ?°?C (?P<max>[\d.]+)|1|continuous, TC 100 C
idm_A|~Pulsed Drain Current \(Note 2\) (?:IDM )?TC = 25 ?°?C (?P<max>[\d.]+)|1|pulsed, limited by the junction temperature, TC 25 C
eas_J|~(?:EAS )?Single Pulsed Avalanche Energy \(Note 3\) (?:EAS )?L ?= ?15 mH, IAS ?= [\d.]+ A (?P<max>[\d.]+) mJ|0.001|single pulse, 15 mH, IAS {ias} A, starting at 25 C
pd_W|~(?:Ptot Power Dissipation|Power Dissipation Ptot) TC = 25 ?°?C (?P<max>[\d.]+) W|1|TC 25 C
tj_max_C|~Maximum Junction Temperature (?:TJ, ?max )?(?P<max>\d+)|1|absolute maximum
theta_jc_K_W|Junction-to-Case|1|junction to case
bvdss_V|(?i)drain-source breakdown|1|VGS 0 V, ID 1 mA, 25 C
idss_uA|^(?:IDSS )?Total Drain Leakage|1|VDS {vds} V, VGS 0 V, 25 C
?idss_175C_uA|Total Drain Leakage>>VDS = {vds} V, VGS = 0 V, ?(?:TJ = 175|$)|1|VDS {vds} V, VGS 0 V, 175 C
igss_uA|(?i)IGSS|Gate Leakage|1|VDS 0 V, VGS {vgs}, 25 C
rds_on_mohm|(?i)on-resistance.*TJ = 25|1|VGS {vg} V, ID {idr} A, 25 C
?rds_on_125C_mohm|(?i)on-resistance.*TJ = 25>>TJ = 125|1|VGS {vg} V, ID {idr} A, 125 C
rds_on_175C_mohm|(?i)on-resistance.*TJ = 25>>TJ = 175|1|VGS {vg} V, ID {idr} A, 175 C
vgs_th_V|(?i)gate threshold voltage|1|VDS 5 V, ID 10 mA, 25 C
rg_ohm|(?i)gate resistance|1|f 1 MHz, open drain
body_diode_vf_V|(?i)forward voltage|1|IS {isd} A, VGS 0 V, 25 C
qrr_nC|Reverse Recovery Charge|1|{rr}
?qrr_{hotrr}C_nC|~Reverse Recovery Charge(?: Qrr)? V(?:(?!TJ|nC).)*? . (?P<typ>[\d.]+) . nC(?:(?!TJ).)*TJ = {hotrr} |1|{rrhot}
trr_ns|Reverse Recovery Time|1|{rr}
ciss_pF|Input Capacitance|1|VDS {vc} V, VGS 0 V, f 100 kHz
coss_pF|^(?:Coss )?Output Capacitance|1|VDS {vc} V, VGS 0 V, f 100 kHz
crss_pF|Reverse Transfer Capacitance|1|VDS {vc} V, VGS 0 V, f 100 kHz
co_er_pF|Coss\(er\)|1|VDS 0 to {ver} V, VGS 0 V
co_tr_pF|Coss\(tr\)|1|VDS 0 to {ver} V, VGS 0 V
eoss_nJ|(?i)coss stored energy|1000|VDS {ver} V, VGS 0 V
qg_nC|(?i)total gate charge|1|VDS {vgq} V, ID {idq} A, VGS {vq0} to {vq} V
qgd_nC|(?i)gate-drain charge|1|VDS {vgq} V, ID {idq} A, VGS {vq0} to {vq} V
qgs_nC|(?i)gate-source charge|1|VDS {vgq} V, ID {idq} A, VGS {vq0} to {vq} V
td_on_ns|Turn-on Delay|1|{sw}
tr_ns|Rise Time|1|{sw}
td_off_ns|Turn-off Delay|1|{sw}
tf_ns|Fall Time|1|{sw}
"""


def cascode_vars(s):
    V = {'fc':'f 100 kHz, 25 C'}
    r = around(s,r'(?i)on-resistance.*TJ = 25',2,2)
    V['vg'],V['idr'] = first(r'VGS = ([1-9]\d*) V',r),first(r'ID = ([\d.]+) A',r)
    V['vds'] = first(r'VDS = (\d+) V',around(s,'Total Drain Leakage',0,1))
    r = around(s,'IGSS|Gate Leakage',1,2)
    V['vgs'] = first(r'VGS = (-\d+ V ?/ ?\+ ?\d+ V|[-+][1-9]\d* V|[1-9]\d* V)',r).replace('V',' V').replace('/',' / ').replace('+','')
    V['ias'] = first(r'IAS ?= ([\d.]+) A',s.flat[1])
    m = re.search(r'Continuous Drain Current \(Note 1\) (?:ID )?(TC (?:=|<) (\d+) ?°?C)',s.flat[1])
    V['idr1'] = m[1].replace('°','°?').replace('<','<')
    V['idc'] = f'continuous, TC {"below " if "<" in m[1] else ""}{m[2]} C'
    V['isd'] = first(r'IS = ([\d.]+) A',around(s,'(?i)forward voltage',0,0))
    r = around(s,'Reverse Recovery Charge',2,5)
    r2 = r[r.index('Reverse Recovery Charge'):] if re.search(r'Reverse Recovery Charge.*?V(?:DS|R) ?= ',r) else r
    slope = re.search(r'di/dt = ([\d,]+) A',r2)
    V['rr'] = f'VDS {first(r"V(?:DS|R) ?= ?([0-9]+) V",r2)} V, IS {first(r"IS = ([0-9.]+) A",r2)} A, VGS {first(r"VGS = (-?[0-9]+) V",r2)} V, '+(f'di/dt {slope[1].replace(",","")} A/us, ' if slope else '')+f'{first(r"TJ = ([0-9]+) ?",r2)} C'
    blocks = re.findall(r'Reverse Recovery Charge(?: Qrr)? (V(?:DS|R) = (\d+) V, IS = ([\d.]+) A,(?:(?!TJ).)*)TJ = (\d+)',' '.join(s.flat[1:3]))
    if len(blocks)==2 and V['rr'].endswith(' 25 C'):                            # the same test once more, hot
        b,vds,amps,hot = blocks[1]
        V['hotrr'] = hot
        V['rrhot'] = f'VDS {vds} V, IS {amps} A, VGS {first(r"VGS = (-?[0-9]+) V",b.replace("−","-"))} V, di/dt {first(r"di/dt = ([0-9,]+) A",b).replace(",","")} A/us, {hot} C'
        if V['rrhot'][:-len(hot)-2]!=V['rr'][:-4]:
            raise ValueError(f'the two recovery tests differ in more than temperature: {V["rr"]}; {V["rrhot"]}')
    elif len(blocks)!=1:
        raise ValueError(f'{len(blocks)} recovery tests')
    r = around(s,'Input Capacitance',1,3)
    V['vc'] = first(r'VDS = (\d+) V',r)
    V['ver'] = first(r'VDS = 0 V to (\d+) V',around(s,r'Coss\(er\)',2,4))
    r = around(s,'(?i)total gate charge',1,3)
    V['vgq'],V['idq'] = first(r'VDS = (\d+) V',r),first(r'ID = ([\d.]+) A',r)
    m = re.search(r'VGS = (-?\d+) V to ?\+?(\d+) V',r)
    V['vq0'],V['vq'] = m[1],m[2]
    r = around(s,'Turn-on Delay',1,9)
    r = r[r.index('Turn-on Delay'):]
    m = re.search(r'Gate Driver ?= ?(-?\d+) V,? to \+?(\d+) V',r)
    on,off = re.search(r'Turn-on RG[,_] ?EXT = ([\d.]+)',r),re.search(r'Turn-off ?RG[,_] ?EXT = ([\d.]+)',r)
    both = re.search(r'RG[,_] ?EXT = ([\d.]+)',r)
    hot = first(r'TJ = (\d+)',around(s,'Turn-on Delay',0,14).split('Turn-on Delay')[1]+' '+r)        # the first of the two blocks
    V['sw'] = (f'VDS {first(r"VDS = ([0-9]+) V",r)} V, ID {first(r"ID = ([0-9.]+) A",r)} A, gate drive {m[1]} to {m[2]} V, '
               +(f'RG {on[1]} ohm on, {off[1]} ohm off' if on and off else f'RG {both[1]} ohm')+f', inductive load, {hot} C')
    m = re.search(r'Temperature at VGS = (\d+) V and ID = ([\d.]+) A',' '.join(s.flat[3:6]))
    V['rtc'] = f'VGS {m[1]} V, ID {m[2]} A' if m else f'VGS {V["vg"]} V'
    m = re.search(r'Voltage vs\. Junction (?:Figure 8\. Typical Gate Charge at (?:ID = [\d.]+ A )?)?Temperature at VDS = (\d+) V and ID = ([\d.]+) mA',' '.join(s.flat[3:7]))
    V['vthf'] = f'VDS {m[1]} V, ID {m[2]} mA' if m else 'drain voltage and current not read'
    return V


FAMILIES['cascode'] = dict(maker='onsemi',file=lambda n:f'onsemi/{n.lower()}-d',vars={},special=cascode_vars,rows=CASCODE_ROWS,packages=CASCODE,revision=r'((?:January|February|March|April|May|June|July|August|September|October|November|December),? \d{4} - Rev\. ?\w+)',
    kind='silicon carbide cascode (SiC JFET over a silicon MOSFET)',family='onsemi (formerly UnitedSiC, Qorvo) silicon carbide (SiC) cascode JFETs',
    figs=dict(rds_t=(r'Figure 4\. ',(1,2)),rds_i=(r'Figure 5\. ',(3,4)),cap=(r'Figure 13\. ',3),gate=(r'Figure 8\. ',(1,2)),vth=(r'Figure 7\. ',1),rev=(r'Figure 10\. ',(4,3)),rev_hot=(r'Figure 11\. ',(4,3))),
    rds_t=(0,'{rtc}'),rds_i={'rds_on_vs_id_25C':(1,'VGS 12 V, 25 C'),'rds_on_vs_id_175C':(0,'VGS 12 V, 175 C')},gate=(0,'VDS {vgq} V, ID {idq} A, 25 C'),vth='{vthf}',
    rev={'body_diode_25C':(-3,'VGS 0 V, 25 C, typical')},rev_hot={'body_diode_175C':(-3,'VGS 0 V, 175 C, typical')},
    titles=dict(rds_t='Figure 4. Normalized On-Resistance vs. Temperature',rds_i='Figure 5. Typical Drain-Source On-Resistances at VGS = 12 V',cap='Figure 13. Typical Capacitances',gate='Figure 8. Typical Gate Charge',vth='Figure 7. Threshold Voltage vs. Junction Temperature',
                rev='Figure 10. 3rd Quadrant Characteristics at TJ = 25 C',rev_hot='Figure 11. 3rd Quadrant Characteristics at TJ = 175 C'),
    gaps=dict(rds_on_vs_vgs='The sheet draws the on-resistance against current and temperature at 12 V only; between about 8 and 20 V the drive changes little, because the gate drives the silicon MOSFET, not the SiC JFET.',spice_model='The sheet names no SPICE model; the maker\'s site was not searched for one.'),
    notes=['A cascode: the gate drives a low-voltage silicon MOSFET, so a 0 to 12 or 15 V drive is enough and the threshold is near 5 V; the gate resistor controls the turn-off edge only weakly and the sheet uses RC snubbers.',
           'In reverse the current flows through the body diode of the silicon MOSFET and the JFET channel; the recovered charge is mostly the output charge.'],
    parts={a:dict(package=b) for a,b in re.findall(r'(\w+):(\w+)','UJ4C075018K4S:340AN UJ4C075023K3S:340AK UJ4C075033K3S:340AK UJ4C075044K3S:340AK UJ4C075060K3S:340AK UJ4C075023B7S:418BA UJ4C075033B7S:418BA UJ4SC075006K4S:340AN UJ4SC075009K4S:340AN UJ4SC075011K4S:340AN '
        'UJ3C065030K3S:340AK UJ3C065080K3S:340AK UJ3C065080B3:418AJ UJ3C120040K3S:340AK UJ3C120080K3S:340AK UJ3C120150K3S:340AK UF3C065030K4S:340AN UF3C065040B3:418AJ UF3C065080K3S:340AK UF3C065080B7S:418BA UF3C120040K4S:340AN UF3C120080K3S:340AK UF3C120150B7S:418BA '
        'UF3C170400K3S:340AK UF3C170400B7S:418BA UF3SC065007K4S:340AN UF3SC120009K4S:340AN')})
def snapped(pdf,page,caption):
    """The axis ends of a plot whose last label stands at the end of its axis, though the words are not centred on the lines."""
    frame,below,left = figauto.locate(str(pdf),page,caption)
    x0,y0,x1,y1 = frame
    ends = []
    for lab,lo,hi in ((below,x0,x1),(left,y1,y0)):
        kind,a,b = figauto.axis(lab,lo,hi)
        put = math.log10 if kind=='log' else float
        span = abs(put(b)-put(a))
        if kind=='log' and lab is left:             # 10K, 50K are not read as numbers
            lab = left+[(w[1],1000.*float(w[2][:-1]),None) for w in figvec._words(str(pdf),page) if re.fullmatch(r'\d+K',w[2]) and w[3]<x0 and w[4]>x0-32 and y0-7<w[1]<y1+7]
        near = [min((v for _,v,_ in lab if kind!='log' or v>0),key=lambda v:abs(put(v)-put(e))) for e in (a,b)]
        a,b = [n if abs(put(n)-put(e))<(.035 if kind=='log' else .025)*span else e for n,e in zip(near,(a,b))]
        ends.append((kind+'!',a,b))
    return tuple(ends)


# --- Wolfspeed (Cree) C2M, C3M ------------------------------------------------------------------------------------------------------
WOLF_THT = 'Through-hole.'
WOLF = {
 'TO-247-4L':dict(name='TO-247-4 (Wolfspeed TO-247-4L)',body_mm=[23.45,15.94,5.21],pins={'1':'D','2':'S','3':'S (driver source, gate return)','4':'G'},on=r'Package TO-247-4L',
    loc='package drawing: D and E middle of the limits, A maximum; pins from p. 1'),
 'TO-247-3':dict(name='TO-247-3',body_mm=[20.95,15.94,5.21],pins={'1':'G','2':'D','3':'S'},on=r'Package TO-247-3',note='Through-hole. Recommended pads 3.05 mm round (0.12 in) with holes of 2.03 mm (0.08 in), 5.44 mm apart. The tab is the drain.',
    loc='package drawing: D and E middle of the limits, A maximum; pins from the pinout beside it; solder pad layout below it'),
 'TO-263-7':dict(name='TO-263-7 (D2PAK-7)',body_mm=[10.18,9.08,4.57],pins={'1':'G','2':'S (driver source, gate return)',**{str(i):'S' for i in range(3,8)},'8':'D (tab)'},
    lands_mm=[*([i+1,round(-3.81+1.27*i,2),6.764,.9,3.4] for i in range(7)),[8,0,-4.336,10.48,4.82],[8,-3.445,-7.605,3.59,1.718],[8,3.445,-7.605,3.59,1.718]],on=r'(?:TO-263-7|7L D2PAK)',
    loc='package drawing: E and D typical, A maximum; PCB pad layout below it: tab 10.480 x 6.538 with a notch 3.300 x 1.718, leads 0.900 x 3.400 at 1.270, 16.928 over all. Origin at the middle of the pattern, y down'),
}
WOLF_PADS = dict(old='Through-hole. Recommended pads 2.29 x 4.06 mm with holes of 1.78 mm, pin 1 to 2 5.08 mm apart, the others 2.54 mm. The tab is the drain.',new='Through-hole. Recommended oval pads 1.84 x 3.46 mm with slots 1.33 x 2.01 mm, pin 1 to 2 5.08 mm apart, the others 2.54 mm. The tab is the drain.')
WOLF_ROWS = r"""
vds_max_V|~(?i)Drain ?- ?Source Voltage(?:, TC = 25.{0,3}C)?(?: VDS ?max)? (?P<max>\d+)|1|absolute maximum
vgs_max_V|~(?P<min>-\d+) ?/ ?\+(?P<max>\d+) (?:V )?(?:AC|Absolute|Fig\. 29)|1|{vgc}
?vgs_drive_V|~(?P<min>-\d+)/\+(?P<max>\d+) (?:V )?(?:Static|Recommended)|1|recommended static drive, off and on
?vgs_drive_V|~Turn-Off Voltage (?P<min>-\d+) V|1|recommended static drive, off; on at {vg} V
?id_A|~(?P<max>[\d.]+) (?:A )?VGS = \d+ V, TC = 25|1|continuous, TC 25 C
?id_A|~Current, VGS = \d+ V, TC = 25.{0,3}C (?P<max>[\d.]+)|1|continuous, TC 25 C
?id_tc100_A|~(?P<max>[\d.]+) (?:A )?VGS = \d+ V, TC = 100|1|continuous, TC 100 C
?id_tc100_A|~Current, VGS = \d+ V, TC = 100.{0,3}C (?P<max>[\d.]+)|1|continuous, TC 100 C
idm_A|~Pulsed Drain Current(?:, Pulse width tP limited by Tjmax)?(?: ID ?\(pulsed\))? (?P<max>[\d.]+)|1|pulse width limited by the junction temperature
?eas_J|~(?i)Avalanche energy, Single pu?l?u?se (?P<max>[\d.]+) mJ|0.001|single pulse, {eas}
?eas_J|~(?i)Avalanche energy, Single pu?l?u?se (?P<max>[\d.]+) J|1|single pulse, {eas}
pd_W|~Power Dissipation(?:, TC ?= ?25.{0,3}C, TJ = \d+.{0,3}C)?(?: PD)? (?P<max>[\d.]+)|1|TC 25 C, TJ {tj} C
tj_max_C|~TC ?= ?25.{0,3}C, TJ = (?P<max>\d+)|1|the power rating is given for this junction temperature, the end of the operating range
bvdss_V|~Breakdown Voltage (?:V\(BR\)DSS )?(?P<min>\d+)|1|VGS 0 V, ID 100 uA, 25 C
vgs_th_V|~(?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+) V VDS = VGS, ID = [\d.]+ mA|1|VDS = VGS, ID {ith} mA, 25 C
idss_uA|~Zero Gate Voltage Drain Current (?:IDSS )?(?:. )?(?P<typ>[\d.]+) (?P<max>[\d.]+)|1|VDS {vds} V, VGS 0 V, 25 C
igss_uA|~Gate-Source Leakage Current (?:IGSS )?(?:. )?(?:10 )?(?P<max>\d+)|0.001|VGS {vg} V, VDS 0 V, 25 C
?rds_on_mohm|~(?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+) VGS = {vg} V, ID = {idr} A Fig|1|VGS {vg} V, ID {idr} A, 25 C
rds_on_mohm|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VGS = {vg} V, ID = {idr} A (?:Fig|\D)|1|VGS {vg} V, ID {idr} A, 25 C
rds_on_{hot}C_mohm|~(?P<typ>[\d.]+) (?:. )?VGS = {vg} V, ID = {idr} ?A, TJ = {hot}|1|VGS {vg} V, ID {idr} A, {hot} C
ciss_pF|~Input Capacitance (?:Ciss . )?(?P<typ>[\d.]+)|1|VDS {vc} V, VGS 0 V, f {fc}
coss_pF|~(?:{coss})(?P<typ>[\d.]+)|1|VDS {vc} V, VGS 0 V, f {fc}
crss_pF|~Reverse Transfer Capacitance (?:Crss . )?(?P<typ>[\d.]+)|1|VDS {vc} V, VGS 0 V, f {fc}
?co_er_pF|~\(Energy Related\) (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
?co_tr_pF|~\(Time Related\) (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
eoss_nJ|~Coss Stored Energy (?:Eoss . )?(?P<typ>[\d.]+)|1000|VDS {vc} V, VGS 0 V
rg_ohm|~Internal Gate Resistance (?:RG\(int\) . )?(?P<typ>[\d.]+)|1|f 1 MHz
qgs_nC|~Gate to Source Charge (?:Qgs . )?(?P<typ>[\d.]+)|1|VDS {vgq} V, ID {idr} A, VGS {vq0} to {vq} V
qgd_nC|~Gate to Drain Charge (?:Qgd . )?(?P<typ>[\d.]+)|1|VDS {vgq} V, ID {idr} A, VGS {vq0} to {vq} V
qg_nC|~Total Gate Charge (?:Qg . )?(?P<typ>[\d.]+)|1|VDS {vgq} V, ID {idr} A, VGS {vq0} to {vq} V
body_diode_vf_V|~(?P<typ>[\d.]+) (?:. )?(?:V )?VGS = - ?\d V, I(?:SD|F) = [\d.]+ A|1|IS {isd} A, VGS {voff} V, 25 C
?trr_ns|~Reverse Recover[y]? [Tt]ime1? (?:trr )?(?P<typ>[\d.]+)|1|{rr}
qrr_nC|~Reverse Recovery Charge1? (?:Qrr )?(?P<typ>[\d.]+)|1|{rr}
?qrr_{slope2}A_us_nC|~Reverse Recovery Charge (?P<typ>[\d.]+) nC (?:Note 1 )?di[fF]/dt = {slope2} A|1|{rr2}
?theta_jc_K_W|~Junction to Case (?:R.JC )?(?P<typ>0\.\d+) (?P<max>\d\.\d+)|1|junction to case
theta_jc_K_W|~Junction to Case (?:R.JC )?(?P<{thc}>\d\.\d+)|1|junction to case
theta_ja_K_W|~(?i)Junction to Ambient (?:R.JA )?(?P<{thc}>\d+)|1|junction to ambient
td_on_ns|~Turn-On Delay Time (?:td\(on\) . )?(?P<typ>[\d.]+)|1|{sw}
tr_ns|~Rise Time (?:tr . )?(?P<typ>[\d.]+)|1|{sw}
td_off_ns|~Turn-Off Delay Time (?:td\(off\) . )?(?P<typ>[\d.]+)|1|{sw}
tf_ns|~Fall Time (?:tf . )?(?P<typ>[\d.]+)|1|{sw}
"""


def wolf_vars(s):
    t = ' '.join(s.flat[:3])
    V = dict(fc=first(r'[fƒ] = ([\d.]+ [Mk][Hh]z)',t[t.index('Input Capacitance'):]).replace('Hz',' Hz').replace('hz',' Hz').replace('M H','MH').replace('k H','kH'))
    m = re.search(r'([\d.]+) VGS = (\d+) V, ID = ([\d.]+) ?A (?!Fig\. 1)',t[t.index('Leakage Current'):])
    V['vg'],V['idr'] = m[2],m[3]
    V['hot'] = first(rf'VGS = {V["vg"]} V, ID = [\d.]+ ?A, TJ = (\d+)',t)
    V['tj'] = V['hot']
    V['ith'] = first(r'VDS = VGS, ID = ([\d.]+) mA',t)
    V['vds'] = first(r'VDS = (\d+) V, VGS = 0 V',t[t.index('Leakage Current')-300:])
    V['vgc'] = 'AC, f above 1 Hz, and for no longer than transients: see vgs_drive_V for the static drive' if 'AC (' in t else 'transients under 100 ns' if '100 ns' in t else 'absolute maximum'
    cap = t[t.index('Input Capacitance'):]
    V['vc'] = first(r'VDS = (\d+) V',cap)
    V['coss'] = r'Output Capacitance (?:Coss . )?' if re.search(r'Output Capacitance (?:Coss . )?\d',t) else r'VGS = 0 V (?=\d+ .{0,40}Output Capacitance)|Input Capacitance [\d.]+ VGS = 0 V '
    q = t[t.index('Gate to Source Charge'):]
    V['vgq'] = first(r'VDS = (\d+) V',q)
    m = re.search(r'VGS = (-\d+) ?V?/\+?(\d+) V',q)
    V['vq0'],V['vq'] = m[1],m[2]
    m = re.search(r'VGS = (- ?\d) V, I(?:SD|F) = ([\d.]+) A',t)
    V['voff'],V['isd'] = m[1].replace(' ',''),m[2]
    r = t[t.index('Reverse Recovery Charge')-120:]
    V['rr'] = (f'VR {first(r"VR = ([0-9]+) V",r)} V, IS {first(r"ISD = ([0-9.]+) A, VR",r)} A, VGS {V["voff"]} V, di/dt {first(r"di[fF] ?/ ?dt = ([0-9]+) A",r)} A/us, '+f'{first(r"TJ = ([0-9]+)",r[r.index("/dt"):] if "/dt" in r else r)} C')
    tests = re.findall(r'VGS = (-\d) V, ISD = ([\d.]+) A, VR = (\d+) V Qrr Reverse Recovery Charge [\d.]+ nC (?:Note 1 )?di[fF]/dt = (\d+) A/.s, TJ = (\d+)',t)
    if len(tests)==2 and tests[0][3]!=tests[1][3]:
        g,amps,volts,slope,hot = tests[1]
        V['slope2'],V['rr2'] = slope,f'VR {volts} V, IS {amps} A, VGS {g} V, di/dt {slope} A/us, {hot} C'
    if len(re.findall(r'Reverse Recovery Charge',t))!=max(1,len(tests)):
        raise ValueError('recovery tests not read')
    V['eas'] = 'ID '+first(r'ID = ([\d.]+) ?A, VDD',t)+' A, VDD 50 V' if re.search(r'ID = [\d.]+ ?A, VDD = 50',t) else ''
    if not V['eas']:
        del V['eas']
    r = t[t.index('Turn-On Delay'):]
    g = re.search(r'VGS = (-\d+) ?V?/\+?(\d+) V',r)
    V['sw'] = f'VDS {first(r"VDD = ([0-9]+) V",r)} V, ID {V["idr"]} A, gate drive {g[1]} to {g[2]} V, RG {first(r"RG[(]ext[)] = ([0-9.]+)",r)} ohm, 25 C'
    r = t[t.index('Junction to Case'):]
    V['thc'] = 'max' if re.search(r'Max\. Unit',t[t.index('Thermal Characteristics'):][:200]) and not re.search(r'Typ\. Max\.',t[t.index('Thermal Characteristics'):][:200]) else 'typ'
    return V


FAMILIES['wolf'] = dict(maker='Wolfspeed',file=None,vars={},special=wolf_vars,rows=WOLF_ROWS,packages=WOLF,revision=r'(Rev\. \w+,? +(?:\d\d-\d{4}|[A-Z][a-z]+ \d{4}))',
    kind='silicon carbide',family='Wolfspeed (Cree) C2M and C3M silicon carbide (SiC) MOSFETs',
    figs=dict(rds_t=(r'Figure 4\. ',1),rds_i=(r'Figure 5\. ',3),cap=(r'Figure 18\. ',3),gate=(r'Figure 12\. ',1),vth=(r'Figure 11\. ',1),rev=(r'Figure 9\. ',3,dict(corner=1)),rev_hot=(r'Figure 10\. ',3,dict(corner=1)),diode=(r'Figure 14\. ',(4,5),dict(corner=1))),
    rds_t=(0,'VGS {vg} V, ID {idr} A'),rds_i={'rds_on_vs_id_25C':(1,'VGS {vg} V, 25 C'),'rds_on_vs_id_{hot}C':(0,'VGS {vg} V, {hot} C')},gate=(0,'VDS {vgq} V, ID {idr} A, 25 C'),vth='VDS = VGS, ID {ith} mA',
    rev={'body_diode_25C':(0,'VGS {voff} V, 25 C, typical')},rev_hot={'body_diode_{hot}C':(0,'VGS {voff} V, {hot} C, typical')},diode={'reverse_conduction_on_25C':(-1,'channel on at VGS {vg} V, 25 C, typical')},
    titles=dict(rds_t='Figure 4. Normalized On-Resistance vs. Temperature',rds_i='Figure 5. On-Resistance vs. Drain Current',cap='Figure 18. Capacitances vs. Drain-Source Voltage',gate='Figure 12. Gate Charge Characteristics',vth='Figure 11. Threshold Voltage vs. Temperature',
                rev='Figure 9. Body Diode Characteristic at 25 C',rev_hot='Figure 10. Body Diode Characteristic, hot',diode='Figure 14. 3rd Quadrant Characteristic at 25 C'),
    notes=[SIC_GATE],gaps=dict(spice_model='The sheet links the models of the maker; none was read.'),
    parts={a:dict(package=b,file=f'lcsc/{c}') for a,b,c in re.findall(r'(\w+):([\w-]+):(\w+)','C3M0075120K:TO-247-4L:C5693030 C3M0065100K:TO-247-4L:C5713514 C3M0040120K:TO-247-4L:C5588747 C3M0021120K:TO-247-4L:C5713521 C3M0060065D:TO-247-3:C5713508 '
        'C2M0080120D:TO-247-3:C5713516 C3M0065090J:TO-263-7:C5713512 C3M0075120J:TO-263-7:C5567652 C3M0280090J:TO-263-7:C5693029')})
# --- Renesas (Transphorm) SuperGaN --------------------------------------------------------------------------------------------------
GAN3 = {'1':'G','2':'S','3':'D'}
NOLAND = 'The sheet gives no land pattern, so none is stored.'
TOLT = {**{str(i):'D' for i in range(1,9)},'9':'G','10':'S (Kelvin source, gate return)',**{str(i):'S' for i in range(11,17)},'tab':'S (exposed heat slug on top)'}
RENESAS = {
 'TO-247-3':dict(name='TO-247-3 (Transphorm outline 200019)',body_mm=[20.85,15.9,5.19],pins=GAN3,loc='outline drawing: D and E nominal, A maximum; leads in line at 5.46 mm; G, S, D from the left in the picture of the part',note=THT+' The tab is the source.'),
 'TO-220':dict(name='TO-220-3 (Transphorm outline 200014)',body_mm=[14.95,10.25,4.73],pins=GAN3,loc='outline drawing: D and E nominal, A maximum; leads in line at 2.54 mm; G, S, D from the left in the picture of the part',note=THT+' The tab is the source.'),
 'TO-263':dict(name='TO-263 (D2PAK-3)',body_mm=[10.16,9.15,4.70],pins={**GAN3,'4':'S (tab)'},loc='outline drawing: E and D nominal, A maximum; lead 2 is cut short; G, S, D from the left in the picture of the part',note=NOLAND+' The tab is the source.'),
 'TOLL':dict(name='TOLL (10 x 12 mm, Transphorm outline ENG000513)',body_mm=[10.43,9.9,2.40],loc='outline drawing: D and E middle of the limits, A maximum; 11.68 over the leads; pin numbers and names from the bottom view on p. 1',
    pins={**{str(i):'S' for i in range(1,7)},'7':'S (Kelvin source, gate return)','8':'G',**{str(i):'D (one lead along the side)' for i in range(9,12)},'12':'S (large pad)'},note=NOLAND),
 'TOLT':dict(name='TOLT-16 (10 x 15 mm, top-side cooled, Transphorm outline)',body_mm=[10.15,9.9,2.35],loc='outline drawing: D and E middle of the limits, A maximum; 15.00 over the leads at 1.20 mm',pins=TOLT,note=NOLAND+' Heat leaves through the slug on top.'),
 'TOLT-R':dict(name='TOLT-16 (Renesas PSC-5184-01, top-side cooled)',body_mm=[10.1,9.9,2.30],loc='outline drawing: nominal, it gives no maximum height; recommended land pattern: pads 0.78 x 2.10 at 1.20, 15.60 over all, 11.40 between the rows; pin names from the table two pages on',
    pins=TOLT,lands_mm=[[i+1,round(-4.2+1.2*i,2),6.75,.78,2.1] for i in range(8)]+[[i+9,round(4.2-1.2*i,2),-6.75,.78,2.1] for i in range(8)],note='Heat leaves through the slug on top.'),
 'PQFN':dict(name='PQFN 8 x 8 mm (Transphorm outline 200119)',body_mm=[8.0,8.0,1.10],pins={'G':'G','D':'D','S':'S (large pad)'},loc='outline drawing: D and E nominal, A maximum; two leads 2.25 x 0.80 at 4.75 mm, source pad 7.00 x 4.18; it prints letters, no pin numbers',note=NOLAND),
 'PQFN-B':dict(name='PQFN 8 x 8 mm (Transphorm outline for TP65HxxxG4LSGB)',body_mm=[8.0,8.0,1.10],pins={**{str(i):'D' for i in range(1,5)},'5':'S','6':'S','7':'S (Kelvin source, gate return)','8':'G','9':'S (large pad)'},
    loc='outline drawing: D and E nominal, A maximum; leads 1.00 x 0.50 at 2.00 mm, source pad 6.94 x 3.20; pin numbers and names from the bottom view on p. 1',note=NOLAND),
}
RENESAS_ROWS = r"""
vds_max_V|~Drain to source voltage \(TJ = -55°C to 150°C\) (?:- )?(?P<max>\d+)|1|absolute maximum, TJ -55 to 150 C
vds_transient_V|~Transient drain to source voltage(?:, non-repetitive)? (?:\[1\]|\(a\)) (?:- )?(?P<max>\d+)|1|{spike}
vgs_max_V|~Gate to source voltage (?:-20 |- )?[±+](?P<max>\d+)|1|absolute maximum, both signs
id_A|~Continuous drain current (?:at TC = |@TC=)25°C (?:\[3\] |\(\w\) )?(?:- )?(?P<max>[\d.]+)|1|continuous, TC 25 C
id_tc100_A|~Continuous drain current (?:at TC = |@TC=)100°C (?:\[3\] |\(\w\) )?(?:- )?(?P<max>[\d.]+)|1|continuous, TC 100 C
idm_A|~Pulsed drain current \(pulse width: 10µs\) (?:- )?(?P<max>[\d.]+)|1|10 us pulse
pd_W|~Maximum power dissipation (?:at TC = |@TC=)25°C (?:- )?(?P<max>[\d.]+)|1|TC 25 C
tj_max_C|~(?i)junction (?:operating temperature )?-55 (?:to )?\+(?P<max>\d+)|1|absolute maximum
theta_jc_K_W|~Junction-to-case (?P<typ>[\d.]+)|1|junction to case
theta_ja_K_W|~Junction-to-ambient (?:\[\d\] |\(\w\) |\w )?(?P<typ>\d+)|1|junction to ambient; see the sheet for the board
bvdss_V|~(?i)drain-source voltage (?:VGS = 0V(?:, ID = 1mA)? )?(?P<min>650)|1|VGS 0 V, 25 C
vgs_th_V|~Gate threshold voltage (?:VDS = VGS, ID = [\d.]+mA )?(?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|VDS = VGS, ID {ith} mA, 25 C
rds_on_mohm|~{ron}|1|VGS {vg} V, ID {idr} A, 25 C; dynamic on-resistance, tested after high drain voltage
rds_on_150C_mohm|~{rhot}|1|VGS {vg} V, ID {idr} A, 150 C
?idss_uA|~VDS ?= ?650V, VGS ?= ?0V, [-—] (?P<typ>[\d.]+) (?P<max>[\d.]+) (?:IDSS.{0,50} )?TJ = 25|1|VDS 650 V, VGS 0 V, 25 C
?idss_uA|~[-—] (?P<typ>[\d.]+) (?P<max>[\d.]+) (?:[^ ]{1,3} )?VDS=650V, VGS=0V(?!, TJ)|1|VDS 650 V, VGS 0 V, 25 C
?igss_uA|~VGS ?= ?20V(?: [-—])+ (?P<max>\d+)|0.001|VGS 20 V, 25 C
?igss_uA|~[-—] [-—] (?P<max>\d+) (?:nA )?VGS=20V|0.001|VGS 20 V, 25 C
ciss_pF|~Input capacitance [-—] (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f {fc}
coss_pF|~Output capacitance [-—] (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f {fc}
crss_pF|~Reverse transfer capacitance [-—] (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f {fc}
?co_er_pF|~energy related (?:\[2\] |\(\w\) )?(?:VGS = 0V, )?[-—] (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
?co_tr_pF|~time related (?:\[3\] |\(\w\) )?(?:VDS = 0V to 400V )?[-—] (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
qg_nC|~Total gate charge(?: \(\w\))? [-—] (?P<typ>[\d.]+)|1|{q}
qgs_nC|~Gate-source charge [-—] (?P<typ>[\d.]+)|1|{q}
qgd_nC|~Gate-drain charge [-—] (?P<typ>[\d.]+)|1|{q}
qoss_nC|~Output charge(?: \(\w\))? [-—] (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
td_on_ns|~Turn-on delay [-—] (?P<typ>[\d.]+)|1|{sw}
tr_ns|~Rise time (?:(?:(?![-—] \d).){0,60}? )?[-—] (?P<typ>[\d.]+)|1|{sw}
td_off_ns|~Turn-off delay (?:(?:(?![-—] \d).){0,60}? )?[-—] (?P<typ>[\d.]+)|1|{sw}
tf_ns|~Fall time (?:(?:(?![-—] \d).){0,60}? )?[-—] (?P<typ>[\d.]+)|1|{sw}
?body_diode_vf_V|~VGS = 0V, IS = ?{isd}A (?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|IS {isd} A, VGS 0 V, 25 C; the GaN channel and the silicon MOSFET in series, there is no body diode of the 650 V switch
?body_diode_vf_V|~VGS = 0V, IS = ?{isd}A - (?P<typ>[\d.]+)|1|IS {isd} A, VGS 0 V, 25 C; the GaN channel and the silicon MOSFET in series, there is no body diode of the 650 V switch
?body_diode_vf_V|~[-—] (?P<typ>[\d.]+) (?:(?P<max>[\d.]+)|—) (?:V )?VGS=0V, IS={isd}A|1|IS {isd} A, VGS 0 V, 25 C; the GaN channel and the silicon MOSFET in series, there is no body diode of the 650 V switch
?qrr_nC|~Reverse recovery charge (?:\(\w\) )?— (?P<typ>[\d.]+)|1|IS {isd} A, VDD 400 V, di/dt 1000 A/us, 25 C; the sheet gives zero and leaves the output charge out: qoss_nC still has to be moved
?trr_ns|~Reverse recovery time — (?P<typ>[\d.]+)|1|IS {isd} A, VDD 400 V, di/dt 1000 A/us, 25 C; the time in which the output charge is moved
"""


def renesas_vars(s):
    t = ' '.join(p for p in s.flat if '.......' not in p)
    t = t[t.index('Absolute Maximum'):]
    V = dict(ith=first(r'VDS ?= ?VGS, ID ?= ?([\d.]+)mA',t))
    new = 'R07DS' in t
    m = re.search(r'VGS ?= ?(\d+)V, ID ?= ?([\d.]+)A',t)
    V['vg'],V['idr'] = m[1],m[2]
    if new:
        V['ron'] = rf'VGS = {m[1]}V, ID = {m[2]}A, (?:[^-]{{0,60}}? )?- (?P<typ>[\d.]+) (?P<max>[\d.]+) (?:.{{0,60}}? )?TJ = 25'
        V['rhot'] = rf'VGS = {m[1]}V, ID = {m[2]}A, (?:m. )?- (?P<typ>[\d.]+) - (?:m. )?TJ = 150'
    else:
        V['ron'] = rf'— (?P<typ>[\d.]+) (?P<max>[\d.]+) (?:.{{0,60}}? )?VGS={m[1]}V, ID={m[2]}A'
        V['rhot'] = rf'(?:VGS=10V, ID={m[2]}A, — (?P<a>[\d.]+) — (?:m. )?TJ=150|— (?P<b>[\d.]+) — (?:m. )?VGS={m[1]}V, ID={m[2]}A, TJ=150)'
        r = re.search(V['rhot'],t)
        V['rhot'] = rf'— (?P<typ>{r["a"] or r["b"]}) —'
    V['fc'] = re.sub(r'(?=[kM]Hz)',' ',first(r'f ?= ?([\d.]+[kM]Hz)',t[t.index('Input capacitance'):]))
    m = re.search(r'VDS ?= ?400V, VGS ?= ?0V to.*?(\d+)V, .*?ID ?= ?([\d.]+)A',t[t.index('Total gate charge')-60:])
    V['q'] = f'VDS 400 V, ID {m[2]} A, VGS 0 to {m[1]} V'
    c = t[t.index('Turn-on delay')-60:t.index('Turn-on delay')+420]
    one = lambda rx:first(rx,c)
    m = re.search(r'RG\(on\) = ([\d.]+).{0,20}?RG\(off\) = ([\d.]+)',c)
    g = f'{m[1]} ohm on, {m[2]}' if m else one(r'RG(?:_on)? ?= ?([0-9.]+)')
    V['sw'] = f'VDS 400 V, ID {one(r"ID ?= ?([0-9.]+)A")} A, gate drive 0 to {one(r"(?<![0-9])(8|10|12)V")} V, RG {g} ohm, 25 C'
    V['isd'] = first(r'VGS ?= ?0V, IS ?= ?([\d.]+)A',t)
    m = re.search(r'spike duration <? ?(\d+) ?([µm])s',t)
    d = re.search(r'spike duty cycle D ?< ?([\d.]+)',t)
    V['spike'] = 'off state, '+(f'spikes under {m[1]} {m[2].replace("µ","u")}s, '+(f'duty cycle under {d[1]}' if d else 'not repetitive') if m else 'transient; see the note of the sheet')
    return V


FAMILIES['renesas'] = dict(maker='Renesas',file=lambda n:f'renesas/{n.lower()}',vars={},special=renesas_vars,rows=RENESAS_ROWS,packages=RENESAS,revision=r'(R07DS\d+EU\d+ Rev\.[\d.]+\d|TP65H\w+\.\w+)',vgs_both=True,recovery='no reverse recovery',
    kind='gallium nitride cascode (GaN transistor over a silicon MOSFET)',family='Renesas (Transphorm) SuperGaN 650 V gallium nitride (GaN) cascode transistors',figs={},
    skip=dict(rds_t='The figure of the sheet is a picture without vectors; not read.',cap='The figure of the sheet is a picture without vectors; not read. The output charge from 0 to 400 V is in the table.',gate_charge='The figure of the sheet is a picture without vectors; not read.'),
    gaps=dict(qrr_nC='The sheet gives no number: it calls the recovery charge negligible, because only the low-voltage silicon MOSFET has a body diode. The output charge qoss_nC still has to be moved.',
              spice_model='The sheet links a page of models; none was read.',rg_ohm='The sheet gives no gate resistance.'),
    notes=['A cascode: the gate drives a low-voltage silicon MOSFET, so threshold and gate limits are those of a silicon part, and the gate resistor controls the drain edge only weakly.',
           'There is no body diode of the 650 V switch itself: reverse current flows through the GaN channel and the body diode or channel of the silicon MOSFET.'],
    parts={a:dict(package=b) for a,b in re.findall(r'(\w+):([\w-]+)','TP65H015G5WS:TO-247-3 TP65H030G4PRS:TOLT-R TP65H030G4PWS:TO-247-3 TP65H035G4QS:TOLL TP65H035G4WS:TO-247-3 TP65H050G4BS:TO-263 TP65H050G4WS:TO-247-3 TP65H070G4LSGB:PQFN-B TP65H070G4PS:TO-220 TP65H070G4RS:TOLT '
        'TP65H100G4PS:TO-220 TP65H150G4LSG:PQFN TP65H150G4PS:TO-220 TP65H300G4LSG:PQFN')})
for name in ('TP65H050G4BS','TP65H050G4WS','TP65H070G4PS','TP65H100G4PS','TP65H300G4LSG'):
    FAMILIES['renesas']['parts'][name]['more'] = ['The table prints the gate limit with a plus sign only; the leakage rows are specified at both signs, so the limit is taken for both.']
FAMILIES['renesas']['parts']['TP65H035G4QS']['more'] = ['The front page prints a recovery charge of 150 nC, which is the Qoss of the table (p. 4); the table gives a Qrr of 0 without Qoss (p. 5). The table is recorded.']
# --- onsemi EliteSiC MOSFETs --------------------------------------------------------------------------------------------------------
ELITE = {
 '340CX':{**{k:v for k,v in onsemi_cases.CASES['340CX'].items() if k in ('name','body_mm','pins','note')},'on':r'MECHANICAL CASE OUTLINE.*CASE 340CX','body_mm':[20.82,15.62,4.82],'loc':'height D (without the leads) maximum, width E nominal and thickness A maximum; leads in line at 5.56 mm'},
 '340CJ':dict(name='TO-247-4 (onsemi CASE 340CJ)',body_mm=[22.54,15.6,5.20],pins={'1':'D','2':'S','3':'S (driver source, gate return)','4':'G'},on=r'MECHANICAL CASE OUTLINE.*CASE 340CJ',
    loc='case outline 340CJ: D and E nominal, A maximum; leads at 5.08 (1 to 2) and 2.54 mm; pins from the drawing on p. 1',note=THT+' The case is the drain.'),
 '418BJ':dict(name='TO-263-7 (D2PAK-7, onsemi CASE 418BJ)',body_mm=[9.9,9.2,4.70],pins={'1':'G','2':'S (driver source, gate return)',**{str(i):'S' for i in range(3,8)},'8':'D (tab)'},
    lands_mm=[*([i+1,round(-3.81+1.27*i,2),6.4,.95,3.0] for i in range(7)),[8,0,-3.3,10.5,5.1],[8,-3.75,-6.875,3.0,2.05],[8,3.75,-6.875,3.0,2.05]],on=r'MECHANICAL CASE OUTLINE.*CASE 418BJ',
    loc='case outline 418BJ: E and D nominal, A maximum; land pattern recommendation beside it: tab 10.50 x 7.15 with a notch 4.50 x 2.05, leads 0.95 x 3.00 at 1.27, 5.65 between, 15.80 over all. Origin at the middle of the pattern, y down'),
}
ELITE_ROWS = r"""
vds_max_V|~Drain-to-Source Voltage VDSS (?P<max>\d+) V|1|absolute maximum
vgs_max_V|~{vgr}|1|absolute maximum
vgs_drive_V|~{vop}|1|recommended operating values
?id_A|~TC = 25 ?°C IDC? (?P<max>[\d.]+) A|1|continuous, TC 25 C
?id_A|~IDC? (?P<max>[\d.]+) A|1|continuous, TC 25 C
?id_tc100_A|~TC = 100 ?°C IDC? (?P<max>[\d.]+) A|1|continuous, TC 100 C
idm_A|~IDM (?P<max>[\d.]+) A|1|pulsed, 25 C, limited by the junction temperature
pd_W|~PDC? (?P<max>[\d.]+) W|1|TC 25 C
eas_J|~EAS (?P<max>[\d.]+) mJ|0.001|single pulse, {eas}, starting at 25 C
tj_max_C|~{tj}|1|absolute maximum
theta_jc_K_W|~(?i)Junction-to-Case(?:\(Notes? [\d, ]+\)|[^\d(]|\((?!Note))*(?P<max>[\d.]+)|1|junction to case
theta_ja_K_W|~(?i)Junction-to-Ambient(?:\(Notes? [\d, ]+\)|[^\d(]|\((?!Note))*(?P<max>\d+)|1|{ja}
bvdss_V|Drain-to-Source Breakdown Voltage|1|VGS 0 V, ID 1 mA, 25 C
idss_uA|Zero Gate Voltage Drain Current|1|VDS {vds} V, VGS 0 V, 25 C
igss_uA|Gate-to-Source Leakage Current|{ig}|VGS at both limits, VDS 0 V, 25 C
vgs_th_V|Gate Threshold Voltage|1|VDS = VGS, ID {ith} mA, 25 C
rds_on_mohm|VGS = {vg} V, ID = {idr} A, TJ = 25|1|VGS {vg} V, ID {idr} A, 25 C
?rds_on_{hot}C_mohm|VGS = {vg} V, ID = {idr} A, TJ = {hot}|1|VGS {vg} V, ID {idr} A, {hot} C
?rds_on_{vg2}V_mohm|VGS = {vg2} V, ID = {idr} A, TJ = 25|1|VGS {vg2} V, ID {idr} A, 25 C
ciss_pF|Input Capacitance|1|VDS {vc} V, VGS 0 V, f 1 MHz
coss_pF|Output Capacitance|1|VDS {vc} V, VGS 0 V, f 1 MHz
crss_pF|Reverse Transfer Capacitance|1|VDS {vc} V, VGS 0 V, f 1 MHz
qg_nC|Total Gate Charge|1|VDS {vgq} V, ID {idq} A, VGS {vq0} to {vq} V
qgs_nC|Gate-to-Source Charge|1|VDS {vgq} V, ID {idq} A, VGS {vq0} to {vq} V
qgd_nC|Gate-to-Drain Charge|1|VDS {vgq} V, ID {idq} A, VGS {vq0} to {vq} V
rg_ohm|Gate[- ]Resistance|1|f 1 MHz
td_on_ns|(?i)Turn-On Delay Time|1|{sw}
tr_ns|Rise Time|1|{sw}
td_off_ns|(?i)Turn-Off Delay Time|1|{sw}
tf_ns|Fall Time|1|{sw}
body_diode_vf_V|Forward Diode Voltage|1|IS {isd} A, VGS {voff} V, 25 C
trr_ns|Reverse Recovery Time|1|{rr}
qrr_nC|Reverse Recovery Charge|1|{rr}
"""


def elite_vars(s):
    t = ' '.join(s.flat[:3]).replace('_C','°C')
    s.rows = [(p,l.replace('_C','°C'),v) for p,l,v in s.rows]
    V = {}
    low,high = r'(?P<min>-\d+)',r'\+?(?P<max>\d+)'
    V['vgr'] = rf'Gate-to-Source Voltage VGS {low}/{high}' if re.search(rf'Gate-to-Source Voltage VGS {low}/',t) else rf'Gate-to-Source Voltage VGS {high}/{low}'
    V['vop'] = next(a for a in (rf'VGSop {low}/{high}',rf'VGSop {high}/{low}',rf'VGSop {low}\.\.\.0/{high}') if re.search(a,t))
    V['tj'] = r'Range \+(?P<max>\d+)' if re.search(r'Range \+\d+',t) else r'TJ, Tstg (?:-55 to )?\+(?P<max>\d+)'
    m = re.search(r'EAS of [\d.]+ mJ is based on starting TJ = 25 ?°C; L = ([\d.]+) mH, IAS = ([\d.]+) A',t)
    V['eas'] = f'{m[1]} mH, IAS {m[2]} A'
    V['ja'] = 'junction to ambient'+(', on FR-4 with 1 square inch of 2 oz copper' if re.search(r'1 ?in2 pad of 2 oz',t) else '')
    V['vds'] = first(r'VDSS (\d+) V',t)
    V['ig'] = '0.001' if re.search(r'IGSS .{0,70}?\d+ nA',t) else '1'
    V['ith'] = first(r'VGS = VDS ?, ID = ([\d.]+) mA',t)
    hit = [(m[1],m[2]) for _,l,v in s.rows if (m := re.search(r'VGS = (\d+) V, ID = ([\d.]+) A, TJ = 25',l)) and v[1] and v[2]]
    V['vg'],V['idr'] = hit[0]
    other = [m[1] for _,l,v in s.rows if (m := re.search(r'VGS = (\d+) V, ID = ([\d.]+) A, TJ = 25',l)) and v[1] and m[1]!=V['vg']]
    if other:
        V['vg2'] = other[0]
    V['hot'] = first(rf'VGS = {V["vg"]} V, ID = {V["idr"]} A, TJ = (1\d+)',t)
    V['vc'] = first(r'VDS = (\d+) V',t[t.index('Input Capacitance'):])
    V['fc'] = 'f 1 MHz, 25 C'
    q = t[t.index('Total Gate Charge'):]
    m = re.search(r'VGS = (-\d+)/\+?(\d+) V, VDS = (\d+) V, .*?ID = ([\d.]+) A',q)
    V['vq0'],V['vq'],V['vgq'],V['idq'] = m.groups()
    q = t[re.search(r'(?i)turn-on delay time',t).start():]
    m = re.search(r'VGS = (-\d+)/\+?(\d+) V,.{0,40}? VDS = (\d+) V,.{0,40}? ID = ([\d.]+) A,.{0,40}? RG = ([\d.]+)',q)
    V['sw'] = f'VDS {m[3]} V, ID {m[4]} A, gate drive {m[1]} to {m[2]} V, RG {m[5]} ohm, inductive load, 25 C'
    m = re.search(r'VGS = (-\d+) V, ISD = ([\d.]+) A, TJ = 25',t)
    V['voff'],V['isd'] = m.groups()
    q = t[t.index('Reverse Recovery Time'):][:400]
    m = re.search(r'ISD = ([\d.]+) A',q)
    v = re.search(r'V(?:DS|DD) = (\d+) V',q)
    V['rr'] = f'IS {m[1]} A, di/dt {first(r"dt = ([0-9]+) A",q)} A/us, '+(f'VDS {v[1]} V, ' if v else '')+'25 C'
    page = next(p for p in s.flat[3:] if re.search(r'Total Figure \d|Gate Charge Characteristics|vs\. Total',p))
    vdd = sorted({int(a) for a in re.findall(r'VDD = (\d+) V',page)})
    V['gate_n'] = vdd.index(int(V['vgq'])) if int(V['vgq']) in vdd and len(vdd)==3 else None
    return V


SNAP = dict(snap=1)
FAMILIES['elite'] = dict(maker='onsemi',file=lambda n:f'onsemi/{n.lower()}-d',vars={},special=elite_vars,rows=ELITE_ROWS,packages=ELITE,revision=r'((?:January|February|March|April|May|June|July|August|September|October|November|December),? \d{4} ?- Rev\. ?\w+)',
    kind='silicon carbide',rds_lo=.03,family='onsemi EliteSiC silicon carbide (SiC) MOSFETs',
    figs=dict(rds_t=(r'Figure 3\. ',1,SNAP),rds_v=(r'Figure 4\. ',2,SNAP),rev=(r'Figure 6\. ',3,SNAP),gate=(r'Figure 7\. ',(3,),SNAP),cap=(r'Figure 8\. ',3,SNAP)),
    rds_t=(0,'VGS {vg} V, ID {idr} A'),rds_v=({'rds_on_vs_vgs_25C':(0,'ID {idr} A, 25 C')},'',1.),gate=('gate_n','VDS {vgq} V, ID {idq} A, 25 C'),rev={'body_diode_25C':(1,'VGS {voff} V, 25 C, typical'),'body_diode_175C':(2,'VGS {voff} V, 175 C, typical')},
    titles=dict(rds_t='Figure 3. On-Resistance Variation with Temperature',rds_v='Figure 4. On-Resistance vs. Gate-to-Source Voltage',rev='Figure 6. Diode Forward Voltage vs. Current',gate='Figure 7. Gate-to-Source Voltage vs. Total Charge',cap='Figure 8. Capacitance vs. Drain-to-Source Voltage'),
    notes=[SIC_GATE],gaps=dict(spice_model='The maker has models on its site; none was read.'),
    parts={a:dict(package=b) for a,b in re.findall(r'(\w+):(\w+)','NTHL015N065SC1:340CX NTHL025N065SC1:340CX NTHL045N065SC1:340CX NTHL060N065SC1:340CX NTHL075N065SC1:340CX NTHL020N090SC1:340CX NTHL060N090SC1:340CX NTHL020N120SC1:340CX NTHL040N120SC1:340CX NTHL080N120SC1A:340CX NTHL160N120SC1:340CX '
        'NTH4L015N065SC1:340CJ NTH4L045N065SC1:340CJ NTH4L040N120SC1:340CJ NTBG045N065SC1:418BJ NTBG060N090SC1:418BJ NTBG080N120SC1:418BJ NTBG160N120SC1:418BJ')})
E3 = FAMILIES['elite']
FAMILIES['elite3'] = {**E3,'family':'onsemi EliteSiC M3S silicon carbide (SiC) MOSFETs','figs':dict(rds_t=(r'Figure 3\. ',1,SNAP),rds_v=(r'Figure 4\. ',2,SNAP),rev=(r'Figure 10\. ',3,SNAP),gate=(r'Figure 11\. ',(3,),SNAP),cap=(r'Figure 12\. ',3,SNAP)),
    'titles':{**E3['titles'],'rev':'Figure 10. Diode Forward Voltage vs. Current','gate':'Figure 11. Gate-to-Source Voltage vs. Total Charge','cap':'Figure 12. Capacitance vs. Drain-to-Source Voltage'},
    'parts':{a:dict(package='340CJ') for a in ('NTH4L022N120M3S','NTH4L030N120M3S','NTH4L040N120M3S')}}
# --- Infineon CoolSiC -------------------------------------------------------------------------------------------------------------
COOL = {
 'TO-247-3':dict(name='TO-247-3 (Infineon PG-TO247-3)',body_mm=[21.1,16.13,5.21],pins={'1':'G','2':'D','3':'S'},page=14,loc='package drawing (body D 21.10, E 16.13, height A 5.21 maximum, leads at 5.44) and p. 1 pin names',note=THT+' The tab is the drain.'),
 'TO-263-7':dict(name='TO-263-7 (Infineon PG-TO263-7-12)',body_mm=[10.2,9.45,4.5],pins={'1':'G','2':'S (sense source, gate return)',**{str(i):'S (power source)' for i in range(3,8)},'8':'D (tab)'},page=14,
    loc='package drawing (body E 10.20, D 9.45, height A 4.50 maximum, leads at 1.27) and p. 1 pin names',note='The sheet gives no land pattern, so none is stored. The maker warns that the source and the sense pin are not exchangeable.'),
}
COOL_ROWS = r"""
vds_max_V|~VDSS (?P<max>\d+) V|1|absolute maximum, Tvj 25 C and above
id_A|~TC = 25°C ID (?P<max>[\d.]+) A|1|continuous, VGS 18 V, TC 25 C
id_tc100_A|~TC = 25°C ID [\d.]+ A TC = 100°C (?P<max>[\d.]+)|1|continuous, VGS 18 V, TC 100 C
idm_A|~ID,pulse ?1 (?P<max>[\d.]+) A|1|pulsed, limited by the junction temperature, VGS 18 V; verified by design
vgs_max_V|~duty cycle VGS (?P<min>-\d+) ?… ?(?P<max>\d+) V|1|largest transient voltage, below 1 % duty cycle; the sheet gives no static limit
vgs_drive_V|~VGS,on (?P<min>\d+) ?… ?(?P<max>\d+)|1|recommended turn-on gate voltage; 0 V recommended for turn-off
pd_W|~Ptot (?P<max>[\d.]+) W|1|TC 25 C
tj_max_C|~temperature Tvj -55 ?… ?(?P<max>\d+) °C|1|absolute maximum
theta_jc_K_W|Rth\(j-c\)|1|junction to case
theta_ja_K_W|Rth\(j-a\)|1|junction to ambient, leaded
idss_uA|IDSS>>Tvj = 25°C|1|VDS {vds} V, VGS 0 V, 25 C
idss_175C_uA|IDSS>>Tvj = 175°C|1|VDS {vds} V, VGS 0 V, 175 C
igss_nA|IGSS|1|VGS {vgp} V, VDS 0 V
igss_reverse_nA|IGSS>>VGS = -|1|VGS {vgn} V, VDS 0 V
vgs_th_V|VGS\(th\)>>Tvj ?= 25°C|1|VDS VGS, ID {ith} mA, 25 C, after a pulse of 1 ms at VGS 20 V
vgs_th_175C_V|VGS\(th\)>>Tvj ?= ?175°C|1|VDS VGS, ID {ith} mA, 175 C, after a pulse of 1 ms at VGS 20 V
rds_on_mohm|VGS = 18V, ID>>Tvj = 25°C|1|VGS 18 V, ID {idr} A, 25 C
rds_on_100C_mohm|VGS = 18V, ID>>Tvj = 100°C|1|VGS 18 V, ID {idr} A, 100 C
rds_on_175C_mohm|VGS = 18V, ID>>Tvj = 175°C|1|VGS 18 V, ID {idr} A, 175 C
rds_on_15V_mohm|VGS = 15V, ID>>Tvj = 25°C|1|VGS 15 V, ID {idr} A, 25 C
rg_ohm|RG,int|1|f 1 MHz, VAC 25 mV
gfs_S|gfs|1|VDS 20 V, ID {idr} A
ciss_pF|Ciss|1|VDS {vc} V, VGS 0 V, f 1 MHz
coss_pF|Coss VDD|1|VDS {vc} V, VGS 0 V, f 1 MHz
crss_pF|Crss|1|VDS {vc} V, VGS 0 V, f 1 MHz
eoss_nJ|Eoss|1000|VDS {vc} V, VGS 0 V
qg_nC|QG|1|VDS {vgq} V, ID {idq} A, VGS 0 to {vq} V, turn-on pulse
qgs_nC|QGS,pl|1|VDS {vgq} V, ID {idq} A, VGS 0 to {vq} V, turn-on pulse, up to the plateau
qgd_nC|QGD|1|VDS {vgq} V, ID {idq} A, VGS 0 to {vq} V, turn-on pulse
td_on_ns|td\(on\)|1|{sw}
tr_ns|Rise time|1|{sw}
td_off_ns|td\(off\)|1|{sw}
tf_ns|Fall time|1|{sw}
eon_uJ|Eon|1|{sw}
eoff_uJ|Eoff|1|{sw}
body_diode_vf_V|VSD>>Tvj = 25°C|1|IS {isd} A, VGS 0 V, 25 C
body_diode_vf_100C_V|VSD>>Tvj = 100°C|1|IS {isd} A, VGS 0 V, 100 C
body_diode_vf_175C_V|VSD>>Tvj = 175°C|1|IS {isd} A, VGS 0 V, 175 C
qrr_nC|~Tvj = 25°C Diode reverse recovery Qrr VDD.{0,80}? - (?P<typ>[\d.]+) - nC|1|VR {vr} V, IS {isd} A, VGS 0 V, di/dt {didt} A/us, 25 C; includes the capacitive charge
qrr_175C_nC|~Tvj = 175°C Diode reverse recovery Qrr VDD = {vr}V, ISD = {isd}A,.{0,60}? - (?P<typ>[\d.]+) - nC dif/dt = {didt}A|1|VR {vr} V, IS {isd} A, VGS 0 V, di/dt {didt} A/us, 175 C; includes the capacitive charge
irrm_A|~Diode peak reverse Irrm.{0,60}?current - (?P<typ>[\d.]+) -|1|VR {vr} V, IS {isd} A, VGS 0 V, di/dt {didt} A/us, 25 C
"""


def cool_vars(s):
    """The conditions of a CoolSiC M1H sheet of 1200 V."""
    p = ' '.join(s.flat[3:7])
    V = dict(vg='18',vq='18',fc='f 1 MHz, 25 C',vds=first(r'IDSS VGS = 0V, VDS = (\d+)V',p),vgp=first(r'IGSS VGS = (\d+)V',p),vgn=first(r'VGS = (-\d+)V, VDS = 0V',p),ith=first(r'ID = ([\d.]+)mA, VDS = VGS',p),idr=first(r'VGS = 18V, ID = ([\d.]+)A',p),
             isd=first(r'VGS = 0V, ISD = ([\d.]+)A',p),vc=first(r'Coss VDD = (\d+)V, VGS = 0V',p),vgq=first(r'QG .{0,20}?VDD = (\d+)V',p),idq=first(r'QG .{0,20}?VDD = \d+V, ID = ([\d.]+)A',p),vr=first(r'VDD = (\d+)V, ISD',p),didt=first(r'dif/dt = (\d+)A',p))
    m = re.search(r'td\(on\) VDD = (\d+)V, ID = ([\d.]+)A,.*?VGS = (-?\d+)/(\d+)V, RG,ext = ([\d.]+)Ω.*?Lσ = (\d+)nH',p)
    if not re.search(r'VGS = 0/18V, turn-on pulse',p) or re.search(r'VDD = \d+V, ISD = ([\d.]+)A',p)[1]!=V['isd']:
        raise ValueError('the conditions of the gate charge or of the recovery differ')
    V['sw'] = f'VDD {m[1]} V, ID {m[2]} A, VGS {m[3]} to {m[4]} V, RG {m[5]} ohm, stray inductance {m[6]} nH, the body diode as freewheeling diode, 25 C'
    V['vthf'] = f"VDS VGS, ID {first(r'Figure 6 .*?IDS = ([0-9.]+) ?mA',s.flat[8])} mA"
    return V


FAMILIES['coolsic'] = dict(qrr_with_qoss=r'Qrr includes also QC',maker='Infineon',file=lambda n:f'infineon/{n.lower()}',vars={},special=cool_vars,rows=COOL_ROWS,packages=COOL,revision=r'Datasheet \d+ of 17 (\d\.\d+ 20\d\d-\d\d-\d\d)',kind='silicon carbide MOSFET',
    family='Infineon CoolSiC M1H silicon carbide (SiC) MOSFETs',rds_t_unit=1.,notes=[SIC_GATE],gaps=dict(spice_model="The sheet names no SPICE model; the maker's site was not searched for one.",rds_on_vs_vgs_25C='The sheet has no figure of the resistance over gate voltage; the values at 15 V and 18 V are in the table.'),
    figs=dict(rds_t=(r'Figure 9 ',2),gate=(r'Figure 10 ',1),cap=(r'Figure 11 ',3),vth=(r'Figure 6 ',1),rev=(r'Figure 13 ',4),rev_hot=(r'Figure 14 ',4)),
    rds_t=(1,'VGS 18 V, ID {idr} A'),gate=(0,'VDS {vgq} V, ID {idq} A, turn-on pulse, 25 C'),vth='{vthf}',
    rev={'body_diode_25C':(1,'VGS 0 V, 25 C, typical'),'reverse_conduction_vgs_m2V_25C':(0,'VGS -2 V, 25 C, typical'),'reverse_conduction_vgs_18V_25C':(3,'VGS 18 V, 25 C, typical')},rev_hot={'body_diode_175C':(1,'VGS 0 V, 175 C, typical')},
    titles=dict(rds_t='Figure 9 Typical on-resistance as a function of junction temperature',gate='Figure 10 Typical gate charge',cap='Figure 11 Typical capacitance as a function of drain-source voltage',vth='Figure 6 Typical gate-source threshold voltage as a function of junction temperature',
                rev='Figure 13 Typical body diode forward current as function of forward voltage, Tvj 25 C',rev_hot='Figure 14 Typical body diode forward current as function of forward voltage, Tvj 175 C'),
    parts={**{f'IMBG120R{r}M1H':dict(package='TO-263-7') for r in ('030','045','090','220','350')},**{f'IMW120R{r}M1H':dict(package='TO-247-3') for r in ('030','060','090','140','220','350')}})
for _n,_p in FAMILIES['coolsic']['parts'].items():                                       # a diode drop that rises with temperature at low current: not stored
    if _n=='IMBG120R045M1H' or _n.startswith('IMW'):
        _p.update(skip=dict(rev_hot='see the note'),more=['Figure 14 (175 C) draws the body diode at low current some tens of millivolts above Figure 13 (25 C), against its own table, where the drop falls with temperature; the hot curve is therefore not stored.'])

# the 650 V sheets: the table of the superjunction MOSFETs, printed with or without spaces
HSOF = [[1,-4.2,5.435,.8,2.5],[2,-3.0,5.435,.8,2.5],*([i,round(-4.2+1.2*(i-1),1),5.435,.8,2.5] for i in range(3,9)),[9,0,-2.615,9.7,8.0]]


def cool17_vars(s):
    """The conditions of a CoolSiC 1700 V sheet."""
    p = ' '.join(s.flat[2:6])
    V = dict(vg='12',vq='12',fc='f 1 MHz, 25 C',idr=first(r'RDS\(on\) ID = ([\d.]+) A',p),ith=first(r'VGS\(th\) ID = ([\d.]+) mA',p),didt='1000',vc='1000')
    if set(re.findall(r'(?:VDD|VDS) = (\d+) V',p))!={'0','1000','1700','20'} or set(re.findall(r'IS?D = ([\d.]+) A',p))!={V['idr']} or set(re.findall(r'RG,ext = (\d+)',p))!={'22'} or not re.search(r'VGS = 0/12 V.*?Lσ = 40 nH.*?diSD/dt = 1000 A/µs',p):
        raise ValueError('the conditions differ from those written here')
    V['sw'] = f"VDD 1000 V, ID {V['idr']} A, VGS 0 to 12 V, RG 22 ohm, stray inductance 40 nH, the body diode as freewheeling diode, 25 C"
    return V


COOL17_ROWS = r"""
vds_max_V|~VDSS Tvj ≥ 25 °C (?P<max>\d+) V|1|absolute maximum, Tvj 25 C and above
id_A|~IDDC VGS = 12 V Tc = 25 °C (?P<max>[\d.]+) A|1|continuous, VGS 12 V, TC 25 C
id_tc100_A|~Rth\(j-c,max\), Tc = 100 °C (?P<max>[\d.]+)|1|continuous, VGS 12 V, TC 100 C
idm_A|~IDM VGS = 12 V (?P<max>[\d.]+) A|1|pulsed, limited by the junction temperature, VGS 12 V; verified by design
vgs_max_V|~max\. VGS (?P<min>-7)\.\.\.(?P<max>20) V|1|absolute maximum, static
vgs_transient_V|~D < 0\.01 (?P<min>-10)\.\.\.(?P<max>23) V|1|largest transient voltage, at most 0.5 us and below 1 % duty cycle
vgs_drive_V|~VGS\(on\) (?P<min>12)\.\.\.(?P<max>18) V|1|recommended turn-on gate voltage; 0 V recommended for turn-off
pd_W|~Ptot Tc = 25 °C (?P<max>[\d.]+) W|1|TC 25 C
tj_max_C|~junction Tvj -55 (?P<max>\d+) °C|1|absolute maximum
theta_jc_K_W|~Rth\(j-c\) (?P<typ>[\d.]+) (?P<max>[\d.]+) K/W|1|junction to case
theta_ja_K_W|~Rth\(j-a\) (?P<max>[\d.]+) K/W|1|junction to ambient; the sheet does not tell the board
idss_uA|~IDSS VDS = 1700 V, VGS = 0 V Tvj = 25 °C (?P<typ>[\d.]+) (?P<max>[\d.]+) µA|1|VDS 1700 V, VGS 0 V, 25 C
idss_175C_uA|~µA current Tvj = 175 °C (?P<typ>[\d.]+)|1|VDS 1700 V, VGS 0 V, 175 C
igss_nA|~nA VGS = 20 V (?P<max>\d+)|1|VGS 20 V, VDS 0 V
vgs_th_V|~VDS = VGS Tvj = 25 °C (?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+) V|1|VDS VGS, ID {ith} mA, 25 C, after a pulse of 1 ms at VGS 20 V
vgs_th_175C_V|~1 ms pulse Tvj = 175 °C (?P<typ>[\d.]+)|1|VDS VGS, ID {ith} mA, 175 C, after a pulse of 1 ms at VGS 20 V
rds_on_mohm|~RDS\(on\) ID = [\d.]+ A Tvj = 25 °C, (?P<typ>\d+) m\S resistance VGS\(on\) = 12 V|1|VGS 12 V, ID {idr} A, 25 C
rds_on_15V_mohm|~Tvj = 25 °C, (?P<typ>\d+) (?P<max>\d+) VGS\(on\) = 15 V|1|VGS 15 V, ID {idr} A, 25 C
rds_on_18V_mohm|~Tvj = 25 °C, (?P<typ>\d+) VGS\(on\) = 18 V|1|VGS 18 V, ID {idr} A, 25 C
rds_on_100C_mohm|~Tvj = 100 °C, (?P<typ>\d+) VGS\(on\) = 12 V|1|VGS 12 V, ID {idr} A, 100 C
rds_on_175C_mohm|~Tvj = 175 °C, (?P<typ>\d+) VGS\(on\) = 12 V|1|VGS 12 V, ID {idr} A, 175 C
rg_ohm|~VAC = 25 mV (?P<typ>[\d.]+) \S Input|1|f 1 MHz, VAC 25 mV
gfs_S|~VDS = 20 V (?P<typ>[\d.]+) S|1|VDS 20 V, ID {idr} A
ciss_pF|~Ciss VDS.{0,45}?kHz, (?P<typ>[\d.]+) pF|1|VDS 1000 V, VGS 0 V, f 1 MHz
coss_pF|~Coss VDS.{0,45}?kHz, (?P<typ>[\d.]+) pF|1|VDS 1000 V, VGS 0 V, f 1 MHz
crss_pF|~Crss VDS.{0,45}?kHz, (?P<typ>[\d.]+) pF|1|VDS 1000 V, VGS 0 V, f 1 MHz
qg_nC|~QG VDD.{0,45}?turn-on (?P<typ>[\d.]+) nC|1|VDS 1000 V, ID {idr} A, VGS 0 to 12 V, turn-on pulse
qgs_nC|~QGS\(pl\) VDD.{0,45}?turn-on (?P<typ>[\d.]+) nC|1|VDS 1000 V, ID {idr} A, VGS 0 to 12 V, turn-on pulse, up to the plateau
qgd_nC|~QGD VDD.{0,45}?turn-on (?P<typ>[\d.]+) nC|1|VDS 1000 V, ID {idr} A, VGS 0 to 12 V, turn-on pulse
td_on_ns|~td\(on\) VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) ns|1|{sw}
tr_ns|~tr VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) ns|1|{sw}
td_off_ns|~td\(off\) VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) ns|1|{sw}
tf_ns|~tf VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) ns|1|{sw}
eon_uJ|~Eon VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) µJ|1|{sw}
eoff_uJ|~Eoff VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) µJ|1|{sw}
body_diode_vf_V|~VSD ISD.{0,25}?Tvj = 25 °C (?P<typ>[\d.]+) V|1|IS {idr} A, VGS 0 V, 25 C
body_diode_vf_175C_V|~V voltage Tvj = 175 °C (?P<typ>[\d.]+) MOSFET|1|IS {idr} A, VGS 0 V, 175 C
qrr_nC|~Qfr VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) nC|1|VR 1000 V, IS {idr} A, VGS 0 V, di/dt {didt} A/us, 25 C; the sheet calls it forward recovery charge, and it includes the capacitive charge
qrr_175C_nC|~Qfr VDD = 1000 V, Tvj = 25 °C [\d.]+ nC charge ISD = {idr} A, VGS = 0 V, T = 175 °C (?P<typ>[\d.]+) .diSD/dt = {didt} A|1|VR 1000 V, IS {idr} A, VGS 0 V, di/dt {didt} A/us, 175 C; the sheet calls it forward recovery charge, and it includes the capacitive charge
irrm_A|~Ifrm VDD = 1000 V, Tvj = 25 °C (?P<typ>[\d.]+) A|1|VR 1000 V, IS {idr} A, VGS 0 V, di/dt {didt} A/us, 25 C
"""
COOL17 = {'TO-263-7':dict(name='TO-263-7 (Infineon PG-TO263-7-U05)',body_mm=[10.2,9.45,4.5],pins={**COOL['TO-263-7']['pins'],'2':'S (Kelvin sense, gate return)'},page=12,
    loc='package drawing (body D 10.20, E 9.45, height A 4.50 maximum, leads at 1.27) and p. 1 pin names',note=COOL['TO-263-7']['note'])}
FAMILIES['coolsic17'] = dict(qrr_with_qoss=r'Qfr (?:vj )?includes also QC',maker='Infineon',file=lambda n:f'infineon/{n.lower()}',vars={},special=cool17_vars,rows=COOL17_ROWS,packages=COOL17,forms=True,eoss_said='the value of the table is left out, see the notes',apart=('cap',),revision=r'(Revision 1\.\d+ 20\d\d-\d\d-\d\d)',kind='silicon carbide MOSFET',
    family='Infineon CoolSiC 1700 V (M1) silicon carbide (SiC) MOSFETs',rds_t_unit=1.,notes=[SIC_GATE,'The series is made for flyback converters whose controller drives the gate with 12 V and 0 V; the sheet specifies resistance, charge and switching at 12 V.','The stored energy in the table of the output capacitance is left out: it is about a third of Coss x VDS^2 / 2 at 1000 V, the least that a capacitance falling with voltage can store. eoss_nJ is integrated from the figure instead. The figure lies above the tabulated Coss at 1000 V.','The front page prints the resistance of the 12 V row with "VGS = 18 V"; the table (12, 15 and 18 V) is recorded.'],
    gaps=dict(spice_model="The sheet names no SPICE model; the maker's site was not searched for one.",rds_on_vs_vgs_25C='The sheet has no figure of the resistance over gate voltage; the values at 12, 15 and 18 V are in the table.'),
    figs={k:(rx,n,dict(page=p,at=at)) for k,p,at,n,rx in (('vth',8,(440,276),1,'Typical gate-source threshold voltage'),('rds_t',9,(176,276),2,'Typical on-state resistance'),('gate',9,(445,276),1,'Typical gate charge'),('cap',9,(174,600),3,'Typical capacitance'),('rev',9,(445,600),4,'Typical reverse drain current'),('rev_hot',10,(175,288),4,'Typical reverse drain current'))},
    rds_t=(0,'VGS 12 V, ID {idr} A'),gate=(0,'VDS 1000 V, ID {idr} A, turn-on pulse, 25 C'),vth='VDS VGS, ID {ith} mA',
    rev={'body_diode_25C':(1,'VGS 0 V, 25 C, typical'),'reverse_conduction_vgs_m5V_25C':(0,'VGS -5 V, 25 C, typical'),'reverse_conduction_vgs_12V_25C':(2,'VGS 12 V, 25 C, typical')},rev_hot={'body_diode_175C':(1,'VGS 0 V, 175 C, typical')},
    titles=dict(rds_t='Typical on-state resistance as a function of junction temperature',gate='Typical gate charge',cap='Typical capacitance as a function of drain-source voltage',vth='Typical gate-source threshold voltage as a function of junction temperature',
                rev='Typical reverse drain current as a function of reverse drain voltage, Tvj 25 C',rev_hot='Typical reverse drain current as a function of reverse drain voltage, Tvj 175 C'),
    parts={f'IMBF170R{r}M1':dict(package='TO-263-7',figs=dict(rds_t=('Typical on-state resistance',2,dict(page=9,at=(176,276),ends=(('linear!',-50,175),('linear!',lo,hi)))))) for r,lo,hi in (('1K0',200,2200),('650',100,1500),('450',100,1000))})


COOL65 = {
 'TO-247-3':dict(name='TO-247-3 (Infineon PG-TO247-3)',body_mm=[21.5,16.3,5.3],pins={'1':'G','2':'D','3':'S'},on=r'Figure ?1 ?Outline ?PG-TO247-3',loc='package outline PG-TO247-3 (body D 21.50, E 16.30, height A 5.30 maximum, leads at 5.44) and p. 1 pin names',note=THT+' The tab is the drain.'),
 'TO-247-4':dict(name='TO-247-4 (Infineon PG-TO247-4)',body_mm=[21.1,15.9,5.1],pins={'1':'D','2':'S (power source)','3':'S (driver source, gate return)','4':'G'},on=r'Figure ?1 ?Outline ?PG-TO247-4',
    loc='package outline PG-TO247-4 (body D 21.10, E 15.90, height A 5.10 maximum; leads 1 to 2 at 5.08, then 2.54 and 2.79 mm in the bent form of the drawing) and p. 1 pin names',note=THT+' The tab is the drain. The maker warns that the source and the driver source pin are not exchangeable.'),
 'TO-263-7':dict(name='TO-263-7 (Infineon PG-TO263-7)',body_mm=[10.2,9.45,4.5],pins=COOL['TO-263-7']['pins'],on=r'Figure ?1 ?Outline ?PG-TO263-7',loc='package outline PG-TO263-7-U01 (body E 10.20, D 9.45, height A 4.50 maximum, leads at 1.27) and p. 1 pin names',note=COOL['TO-263-7']['note']),
 'HSOF-8':dict(name='HSOF-8 (TOLL, Infineon PG-HSOF-8)',body_mm=[10.58,10.1,2.4],pins={'1':'G','2':'S (driver source, gate return)',**{str(i):'S (power source)' for i in range(3,9)},'9':'D (tab)'},lands_mm=HSOF,on=r'Figure ?2 ?Footprint ?[Dd]rawing ?PG-HSOF-8',
    loc='footprint drawing PG-HSOF-8; outline on the page before: body E 10.10, D 10.58, height A 2.40 maximum, length with the leads H 11.88; origin at the mark of the footprint drawing, y down, leads 0.8 x 2.5 at 1.2 mm',
    note='All pads are solder mask defined. The drain land is 9.7 mm wide; the drawing widens it to 10.1 mm over its last 1.5 mm and narrows it to 8.7 mm over 2.8 mm next to that. The drawing joins the source lands 3 to 8 to one copper area. The maker warns that the source and the driver source pin are not exchangeable.'),
}
COOL65_ROWS = r"""
vds_max_V|~VDSS (?P<max>\d+) - - V|1|drain to source voltage, VGS 0 V; the sheet guarantees it as the smallest breakdown voltage
id_A|~(?P<max>[\d.]+) T[cC] ?= ?25 ?°C Continuous DC drain|1|continuous, TC 25 C; limited by the junction temperature
id_tc100_A|~(?P<max>[\d.]+) T[cC] ?= ?100 ?°C Peak drain|1|continuous, TC 100 C; limited by the junction temperature
idm_A|~ IDM TRIPLE|1|pulsed, limited by the junction temperature, TC 25 C, VGS 18 V
eas_J|~ EAS TRIPLE|.001|single pulse, ID {ias} A, VDD 50 V
vgs_max_V|~\(static\) ?3\) VGS TRIPLE|1|static
vgs_max_surge_V|~\(transient\) VGS TRIPLE|1|transient, {surge}
vgs_drive_V|~ VGS\(on\) TRIPLE|1|recommended turn-on voltage; 0 V recommended for turn-off
pd_W|~ Ptot TRIPLE|1|TC 25 C
theta_jc_K_W|~Rth\(j-c\) TRIPLE|1|junction to case
?theta_ja_K_W|~Rth\(j-a\) TRIPLE|1|junction to ambient, {ja}
bvdss_V|~ VDSS TRIPLE V VGS|1|VGS 0 V, ID {ibv} mA, 25 C
vgs_th_V|~ VGS\(th\) TRIPLE V|1|VDS VGS, ID {ith} mA, 25 C, after a pulse of 1 ms at VGS 20 V
idss_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VDS ?= ?650 ?V, ?VGS ?= ?0 ?V, ?Tj ?= ?25|1|VDS 650 V, VGS 0 V, 25 C
idss_175C_uA|~(?P<typ>[\d.]+) - VDS ?= ?650 ?V, ?VGS ?= ?0 ?V, ?Tj ?= ?175|1|VDS 650 V, VGS 0 V, 175 C
igss_nA|~ IGSS TRIPLE|1|VGS 20 V, VDS 0 V
rds_on_mohm|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VGS ?= ?18 ?V, ?ID ?= ?[\d.]+ ?A, ?Tj ?= ?25|1|VGS 18 V, ID {idr} A, 25 C
rds_on_175C_mohm|~(?P<typ>[\d.]+) - VGS ?= ?18 ?V, ?ID ?= ?[\d.]+ ?A, ?Tj ?= ?175|1|VGS 18 V, ID {idr} A, 175 C
?rds_on_15V_mohm|~(?P<typ>[\d.]+) - VGS ?= ?15 ?V, ?ID ?= ?[\d.]+ ?A, ?Tj ?= ?25|1|VGS 15 V, ID {idr} A, 25 C
?rds_on_20V_mohm|~(?P<typ>[\d.]+) - VGS ?= ?20 ?V, ?ID ?= ?[\d.]+ ?A, ?Tj ?= ?25|1|VGS 20 V, ID {idr} A, 25 C
rg_ohm|~ RG,int TRIPLE|1|f 1 MHz
ciss_pF|~ Ciss TRIPLE|1|VDS 400 V, VGS 0 V, f 250 kHz
coss_pF|~ Coss TRIPLE|1|VDS 400 V, VGS 0 V, f 250 kHz
crss_pF|~ Crss TRIPLE|1|VDS 400 V, VGS 0 V, f 250 kHz
qoss_nC|~ Qoss TRIPLE|1|VDS 400 V, VGS 0 V; calculated by the maker from Coss
co_er_pF|~ Co\(er\) TRIPLE|1|VDS 0 to 400 V, VGS 0 V
co_tr_pF|~ Co\(tr\) TRIPLE|1|VDS 0 to 400 V, VGS 0 V
eoss_nJ|~Eoss ?@ ?400 ?V (?P<typ>[\d.]+)|1000|VDS 400 V
qg_nC|~ QG TRIPLE|1|VDS 400 V, ID {idr} A, VGS 0 to 18 V
qgs_nC|~ QGS\(pl\) TRIPLE|1|VDS 400 V, ID {idr} A, VGS 0 to 18 V, up to the plateau
qgd_nC|~ QGD TRIPLE|1|VDS 400 V, ID {idr} A, VGS 0 to 18 V
td_on_ns|~ td\(on\) TRIPLE|1|{sw}
tr_ns|~Rise time tr TRIPLE|1|{sw}
td_off_ns|~ td\(off\) TRIPLE|1|{sw}
tf_ns|~Fall time tf TRIPLE|1|{sw}
?eon_uJ|~ Eon TRIPLE|1|{sw}{loss}
?eoff_uJ|~ Eoff TRIPLE|1|{sw}{loss}
body_diode_vf_V|~ VSD TRIPLE|1|IS {idr} A, VGS 0 V, 25 C
?trr_ns|~(?P<typ>[\d.]+) (?:- )?diS/dt ?= ?1000 ?A/.s; ?see ?table ?9 MOSFET forward recovery time|1|{rr}
trr_ns|~ tfr TRIPLE|1|{rr}
?qrr_nC|~(?P<typ>[\d.]+) (?:- )?diS/dt ?= ?1000 ?A/.s; ?see ?table ?9 MOSFET forward recovery charge|1|{rr}; the sheet calls it forward recovery charge Qfr of the MOSFET and says that it includes Qoss
qrr_nC|~ Qfr TRIPLE|1|{rr}; the sheet calls it forward recovery charge Qfr of the MOSFET and says that it includes Qoss
?qrr_4000A_us_nC|~Qfr (?:\S \S )?nC (?:- )?(?P<typ>[\d.]+) (?:- )?VDD ?= ?400 ?V, ?IS ?= ?{idr} ?A, ?diS/dt ?= ?4000 ?A|1|VR 400 V, IS {idr} A, di/dt 4000 A/us, 25 C; the sheet calls it forward recovery charge Qfr of the MOSFET and says that it includes Qoss
?irrm_A|~(?P<typ>[\d.]+) (?:- )?diS/dt ?= ?1000 ?A/.s; ?see ?table ?9 Ifrm|1|{rr}
irrm_A|~ Ifrm TRIPLE|1|{rr}
"""


def cool65_vars(s):
    """The conditions of a CoolSiC sheet of 650 V; every current of the tables is the same one."""
    p = ' '.join(s.flat[2:8])
    V = dict(vg='18',vq='18',vc='400',fc='f 250 kHz, 25 C',ias=first(r'EAS .{0,20}?ID ?= ?([\d.]+) ?A, ?VDD ?= ?50 ?V',p),ibv=first(r'VGS ?= ?0 ?V, ?ID ?= ?([\d.]+) ?mA',p),ith=first(r'VDS ?= ?VGS, ?ID ?= ?([\d.]+) ?mA',p),
             idr=first(r'VGS ?= ?18 ?V, ?ID ?= ?([\d.]+) ?A, ?Tj',p),surge='at most 1 % of the time' if re.search(r'≤ ?1% ?duty ?cycle/fsw',p) else 'at most 500 ns and 1 % duty cycle' if re.search(r'tp ?≤ ?500 ?ns, ?duty ?cycle ?≤ ?1 ?%',p) else None)
    if set(re.findall(r'VDD ?= ?400 ?V, ?(?:ID|IS) ?= ?([\d.]+) ?A',p))|set(re.findall(r'VGS ?= ?0 ?V, ?IS ?= ?([\d.]+) ?A',p))|set(re.findall(r'VGS ?= ?0/18 ?V,.{0,40}?ID ?= ?([\d.]+) ?A',p))!={V['idr']}:
        raise ValueError('the test currents differ')
    if not re.search(r'f ?= ?250 ?kHz',p) or not re.search(r'VGS\(off\) - 0 - V',p) or not re.search('Q ?fr ?includes ?Q ?oss',p):
        raise ValueError('conditions of the capacitance, the turn-off voltage or the recovery not found')
    m = re.search(r'Leaded|device on PCB, minimal footprint',p)
    if m:
        V['ja'] = 'leaded' if m[0]=='Leaded' else 'device on a board, minimal footprint'
    V['sw'] = f"VDD 400 V, ID {V['idr']} A, VGS 0 to 18 V, RG {first(r'RG,ext ?= ?([0-9.]+) ?[\u2126\u03a9]',p)} ohm, 25 C"
    V['rr'] = f"VR 400 V, IS {V['idr']} A, di/dt 1000 A/us, 25 C"
    V['loss'] = '; half bridge without an external diode'+(', from measurements of the TO-263-7 part' if 'based on TO-263-7 measurements' in p else '') if 'half-bridge configuration' in p else ''
    return V


GRID = dict(grid=())
PIECES = dict(grid=(),pieces=1)
COOL65_FAMILY = dict(qrr_with_qoss=r'Q ?fr ?includes ?Q ?oss',maker='Infineon',file=lambda n:f'infineon/{n.lower()}',vars={},special=cool65_vars,rows=COOL65_ROWS+r'tj_max_C|~Operating junction temperature Tj TRIPLE|1|absolute maximum',packages=COOL65,revision=r'(Revision 2\.\d(?= https)|Rev\. ?\d\.\d, ?\d{4}-\d\d-\d\d)',kind='silicon carbide MOSFET',notes=[SIC_GATE],
    gaps=dict(spice_model='Appendix A links the maker\'s page of simulation models; the model was not fetched, so its terms are not known here.',rds_on_vs_vgs_25C='The sheet draws the resistance over the drain current at 125 C for several gate voltages, not over the gate voltage.',theta_ja_K_W='The sheet gives no junction-to-ambient value.'),
    figs=dict(rds_t=(r'^^Diagram ?8: ?',1,dict(grid=(('linear!',-50,175),('linear!',0,2)))),gate=(r'^^Diagram ?10: ?',1,GRID),cap=(r'^^Diagram ?15: ?',3,GRID),rev=(r'^^Diagram ?11: ?',2,GRID),diode=(r'^^Diagram ?12: ?',2,GRID)),
    rds_t=(0,'VGS 18 V, ID {idr} A'),gate=(0,'VDS 400 V, ID {idr} A pulsed, 25 C'),rev={'body_diode_25C':(0,'VGS 0 V, 25 C, typical'),'body_diode_175C':(1,'VGS 0 V, 175 C, typical')},diode={'reverse_conduction_vgs_18V_25C':(1,'VGS 18 V, 25 C, typical')},
    titles=dict(rds_t='Diagram 8: Drain-source on-state resistance',gate='Diagram 10: Typ. gate charge',cap='Diagram 15: Typ. capacitances',rev='Diagram 11: Typ. reverse drain current characteristics',diode='Diagram 12: Typ. reverse drain current characteristics'))
FAMILIES['coolsic65'] = {**COOL65_FAMILY,'family':'Infineon CoolSiC 650 V G1 (M1H) silicon carbide (SiC) MOSFETs','parts':{'IMBG65R022M1H':dict(package='TO-263-7'),'IMBG65R048M1H':dict(package='TO-263-7'),'IMBG65R107M1H':dict(package='TO-263-7'),
    'IMW65R027M1H':dict(package='TO-247-3'),'IMW65R107M1H':dict(package='TO-247-3',figs=dict(rev=(r'^^Diagram ?11: ?',2,dict(grid=(('linear!',0,8),('log!',.1,100)))))),'IMZA65R048M1H':dict(package='TO-247-4'),'IMT65R048M1H':dict(package='HSOF-8')}}
FAMILIES['coolsic65g2'] = {**COOL65_FAMILY,'family':'Infineon CoolSiC 650 V G2 (M2H) silicon carbide (SiC) MOSFETs','parts':{'IMBG65R040M2H':dict(package='TO-263-7',figs={k:(rf'^^Diagram ?{i}: ?',n,PIECES) for k,i,n in (('rds_t',8,1),('gate',10,1),('cap',15,3),('rev',11,2),('diode',12,2))}),
    'IMT65R033M2H':dict(package='HSOF-8',figs=dict(rds_t=(r'^^Diagram ?8: ?',1,dict(grid=(('linear!',-50,175),('linear!',.5,2))))))}}

# --- Infineon CoolGaN -------------------------------------------------------------------------------------------------------------
NOBODY = 'There is no body diode. In reverse the channel conducts at body_diode_vf_V with the gate at 0 V, and a negative gate voltage adds to that drop. No recovery charge is stored, but the output charge is moved at every edge.'
OHMIC = 'GaN transistor whose gate is a diode: it is driven by a current (ig_avg_mA) and clamps itself near 3 to 4 V, so the sheet names no positive voltage limit. A driver with a fixed output voltage needs the RC network of the test circuit; 5 V or more straight on the gate exceeds the current limit.'
QUAD = lambda w:[*([i,-3+2*(i-1),3.85,w,.8] for i in range(1,5)),*([i,3-2*(i-5),-3.85,w,.8] for i in range(5,9)),[9,0,-.7,6.94,3.2]]
QPINS = {**{str(i):'D' for i in range(1,5)},'5':'S','6':'S','7':'S (Kelvin source, gate return)','8':'G','9':'S (exposed pad)'}
TOLLG = {**{str(i):'S' for i in range(1,7)},'7':'S (Kelvin source, gate return)','8':'G','9':'D (drain contact on the side opposite the leads)'}
DSO20 = {**{str(i):'S' for i in range(1,8)},'8':'S (Kelvin source, gate return)','9':'G','10':'G',**{str(i):'D' for i in range(13,19)},**{str(i):'not connected' for i in (11,12,19,20)}}
GANPK = {
 'HSOF-8':dict(name='HSOF-8 (TOLL, Infineon PG-HSOF-8-3)',body_mm=[10.575,10.1,2.4],pins=TOLLG,on='PG-HSOF-8-3 Package Outline',loc='package outline: 9.9 +/- 0.2 x 10.375 +0.2/-0.1 mm, height 2.3 +/- 0.1; p. 1 pin table',note=NOLAND+' The metal under the body is the source, not the drain as in silicon parts of this outline.'),
 'HSOF-8 G5':dict(name='HSOF-8 (TOLL, Infineon PG-HSOF-8)',body_mm=[10.575,10.1,2.4],pins=TOLLG,on='Figure 1 Outline PG-HSOF-8',loc='package outline PG-HSOF-8-U04: E 10.10, D 10.575, height A 2.40 maximum; p. 1 pin names',
    note='The metal under the body is the source, not the drain as in silicon parts of this outline. The footprint drawing on the next page has one stepped source area joined to leads 1 to 6; it is not stored, since rectangles do not describe it.'),
 'LSON-8':dict(name='LSON-8 8 x 8 mm (Infineon PG-LSON-8-1)',body_mm=[8.1,8.1,1.35],pins=QPINS,on='PG-LSON-8-1 Package Outline',loc='package outline: D and E 8.10, height A 1.35 maximum, leads at 2.00; p. 1 pin table',note=NOLAND),
 'LSON-8 G5':dict(name='LSON-8 8 x 8 mm (Infineon PG-LSON-8)',body_mm=[8.1,8.1,1.35],pins=QPINS,lands_mm=QUAD(1.1),on='Figure 2 Footprint drawing PG-LSON-8',loc='footprint drawing: leads 1.1 x 0.8 at 2 mm, rows 7.7 mm apart, exposed pad 6.94 x 3.2 with its edge 0.9 mm below the middle, y down; outline on the page before: D and E 8.10, height A 1.35 maximum',note='All pads are solder mask defined.'),
 'TSON-8 G5':dict(name='TSON-8 8 x 8 mm (Infineon PG-TSON-8)',body_mm=[8.0,8.0,1.1],pins=QPINS,lands_mm=QUAD(1.0),on='Figure 2 Footprint drawing PG-TSON-8',loc='footprint drawing: leads 1.0 x 0.8 at 2 mm, rows 7.7 mm apart, exposed pad 6.94 x 3.2 with its edge 0.9 mm below the middle, y down; outline on the page before: D and E 8.00, height A 1.10 maximum',note='No pad is solder mask defined.'),
 'TSON-8 5x6':dict(name='TSON-8 5 x 6 mm (Infineon PG-TSON-8)',body_mm=[6.0,5.0,1.1],pins={'1':'S','2':'S','3':'S (Kelvin source, gate return)','4':'G','5':'D (one lead along the side, marked 5 to 8 in the drawing)','9':'S (exposed pad)'},on=r'PG-TSON-8-\d Package Outline',loc='package outline: 5 x 6 mm, height 1.1 maximum, leads at 1.27; p. 1 pin table',note=NOLAND),
 'DSO-20-85':dict(name='DSO-20 (Infineon PG-DSO-20-85), heat slug below',body_mm=[15.9,11.0,3.5],pins={**DSO20,'21':'S (heat slug)'},on='PG-DSO-20-85 Package Outline',loc='package outline: 15.9 x 11 mm nominal, height 3.5 maximum, leads at 1.27; p. 1 pin table',note=NOLAND),
 'DSO-20-87':dict(name='DSO-20 (Infineon PG-DSO-20-87), heat slug on top',body_mm=[15.9,11.0,3.5],pins={**DSO20,'21':'S (heat slug on top)'},on='PG-DSO-20-87 Package Outline',loc='package outline: 15.9 x 11 mm nominal, height 3.5 maximum, leads at 1.27; p. 1 pin table',note=NOLAND),
 'HDSOP-16':dict(name='HDSOP-16 (TOLT, Infineon PG-HDSOP-16), cooled on top',body_mm=[10.3,10.1,2.35],pins={**{str(i):'D' for i in range(1,9)},'9':'G','10':'S (Kelvin source, gate return)',**{str(i):'S' for i in range(11,17)},'17':'S (heat slug on top)'},
    lands_mm=[*([i,round(-4.2+1.2*(i-1),1),6.85,.8,2.7] for i in range(1,9)),*([i,round(4.2-1.2*(i-9),1),-6.85,.8,2.7] for i in range(9,17))],on='Figure 2 Footprint drawing PG-HDSOP-16',
    loc='footprint drawing: leads 0.8 x 2.7 at 1.2 mm, rows 13.7 mm apart, y down; outline on the page before: D 10.10, E1 10.30, height A 2.35 maximum, 15.20 mm over the leads',note='No pad is solder mask defined.'),
}
GAN_ROWS = r"""
vds_max_V|~VDS,max TRIPLE V|1|continuous, VGS 0 V
vds_surge_V|~VDS,surge TRIPLE V|1|switching surge, DC bus 700 V, 105 C, at most 100 kHz and 100 s in all; a measure of robustness, not an operating value
?vds_transient_V|~VDS,trans TRIPLE V|1|shorter than 1 us, below 1 % duty cycle, 1 million pulses
?bvdss_V|~VDS,bd TRIPLE V|1|destructive breakdown, VGS 0 V, ID {ibv} mA
id_A|~drain source(?: 1\))? ID TRIPLE A|1|continuous, TC 25 C, limited by the junction temperature
?id_tc100_A|~TC = 25 °C; Tj = Tj, max - - (?P<max>[\d.]+) TC = 100|1|continuous, TC 100 C
?idm_A|~ID,pulse TRIPLE A TC = 25|1|pulsed, TC 25 C, IG {ig} mA
idm_A|~-[\d.]+ (?P<max>[\d.]+) See Diagram 3, 5|1|pulsed, 25 C, IG {ig} mA
ig_avg_mA|~IG,avg TRIPLE mA|1|continuous gate current, average
?ig_pulse_A|~IG,pulsed (?P<min>-[\d.]+) - (?P<max>[\d.]+) A|1|pulsed gate current, 50 ns, 100 kHz
ig_pulse_A|~IG,pulse - - (?P<max>[\d.]+) mA|.001|pulsed gate current, 50 ns, 100 kHz
vgs_max_V|~Gate source voltage, continuous (?:6|\d\)) VGS TRIPLE V|1|continuous, negative side; there is no positive voltage limit, the gate is a diode and its current is limited (ig_avg_mA)
vgs_max_surge_V|~VGS,pulse TRIPLE V|1|pulsed, 50 ns at 100 kHz, open drain
vgs_clamp_V|~VGS, clamp TRIPLE V|1|reverse clamping of the gate at -1 mA
pd_W|~Ptot TRIPLE W|1|TC 25 C
tj_max_C|~perating (?:junction )?temperature Tj TRIPLE|1|absolute maximum
theta_jc_K_W|~RthJC TRIPLE|1|junction to case
?theta_ja_K_W|~RthJA .{0,200}?RthJA TRIPLE|1|junction to ambient, on a 40 x 40 x 1.5 mm FR4 board with 6 cm2 of 70 um copper, still air
vgs_th_V|~(?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+) (?:V )?IDS ?= ?[\d.]+ mA; VDS ?= ?10 V; Tj ?= ?25|1|VDS 10 V, ID {ith} mA, 25 C
idss_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) (?:.A )?VDS ?= ?\d+ V; VGS ?= ?0 V; Tj ?= ?25|1|VDS {vds} V, VGS 0 V, 25 C
idss_150C_uA|~(?P<typ>[\d.]+) - (?:.A )?VDS ?= ?\d+ V; VGS ?= ?0 V; Tj ?= ?150|1|VDS {vds} V, VGS 0 V, 150 C
rds_on_mohm|~(?P<typ>0\.\d+) (?P<max>0\.\d+) (?:\S )?IG ?= ?[\d.]+ mA; ID ?= ?[\d.]+ A; Tj ?= ?25|1000|IG {ig} mA, ID {idr} A, 25 C
rds_on_150C_mohm|~(?P<typ>0\.\d+) - (?:\S )?IG ?= ?[\d.]+ mA; ID ?= ?[\d.]+ A; Tj ?= ?150|1000|IG {ig} mA, ID {idr} A, 150 C
rg_ohm|~Gate resistance(?: \d\))?(?: RG,int)? - (?P<typ>[\d.]+) - \S|1|impedance measurement at resonance, open drain
ciss_pF|~capacitance Ciss (?:- )?(?P<typ>[\d.]+)(?= )|1|VDS 400 V, VGS 0 V, f 1 MHz
coss_pF|~capacitance Coss (?:- )?(?P<typ>[\d.]+)(?= )|1|VDS 400 V, VGS 0 V, f 1 MHz
crss_pF|~capacitance Crss (?:VGS = 0 V; VDS = 400 V; )?(?:- )?(?P<typ>[\d.]+)(?= )|1|VDS 400 V, VGS 0 V, f 1 MHz
co_er_pF|~Co\(er\) (?:- )?(?P<typ>[\d.]+)(?= )|1|VDS 0 to 400 V, VGS 0 V
co_tr_pF|~Co\(tr\) (?:- )?(?P<typ>[\d.]+)(?= )|1|VDS 0 to 400 V, VGS 0 V
qoss_nC|~charge Qoss (?:- )?(?P<typ>[\d.]+)(?= )|1|VDS 0 to 400 V, VGS 0 V
?eoss_nJ|~energy Eoss (?:- )?(?P<typ>[\d.]+)(?= )|1000|VDS 0 to 400 V
td_on_ns|~td\(on\) (?:- )?(?P<typ>[\d.]+)(?= )|1|{sw}
tr_ns|~Rise time tr (?:- )?(?P<typ>[\d.]+)(?= )|1|{sw}
td_off_ns|~td\(off\) (?:- )?(?P<typ>[\d.]+)(?= )|1|{sw}
tf_ns|~Fall time tf (?:- )?(?P<typ>[\d.]+)(?= )|1|{sw}
qg_nC|~Gate charge(?: \d\))? QG - (?P<typ>[\d.]+) - nC|1|VDS 400 V, ID {idr} A, {qgc}
body_diode_vf_V|~VSD TRIPLE V|1|IS {idr} A, VGS 0 V, 25 C; reverse conduction of the channel, there is no body diode
qrr_nC|~Qrr(?: 1)? TRIPLE nC|1|the sheet gives zero, without Qoss: the channel conducts in reverse and stores no minority carriers; the output charge qoss_nC still has to be moved
"""


def gan_vars(s):
    """The conditions of a CoolGaN sheet of 600 or 650 V."""
    p = ' '.join(s.flat[2:7])
    V = dict(vg='3',vq='3',vc='400',fc='f 1 MHz, 25 C',vds=first(r'V VDS ?= ?(\d+) V; VGS ?= ?0 V; Tj ?= ?25|(?:.A )?VDS ?= ?(\d+) V; VGS ?= ?0 V; Tj ?= ?25',p),ith=first(r'IDS ?= ?([\d.]+) mA; VDS ?= ?10 V; Tj ?= ?25',p))
    m = re.search(r'IG ?= ?([\d.]+) mA; ID ?= ?([\d.]+) A; Tj ?= ?25',p)
    V['ig'],V['idr'],V['drive'] = m[1],m[2],f'IG {m[1]} mA'
    b = re.search(r'VDS,bd \S+ - - V VGS = 0 V, IDS = ([\d.]+) mA',p)
    if b:
        V['ibv'] = b[1]
    rc = next(m for m in (re.search(r'ID ?= ?([\d.]+) ?A[,;] ?RON ?= ?([\d.]+) ?(?:Ohm|\S); ?ROFF ?= ?([\d.]+)(?: ?(?:Ohm|[ΩΩ]))?;?(?: Turn-off delay time td\(off\) \S+ \S+ \S+ ns Ohm;| Turn-off delay time td\(off\) \S+ - - ns)? ?RSS ?= ?([\d.]+) ?(?:Ohm|\S); ?C\w ?= ?([\d.]+) ?nF.*?VDRV ?= ?12 ?V',q) for q in s.flat[3:14]) if m)
    V['sw'] = f'VDS 400 V, ID {rc[1]} A, 12 V driver over the RC gate network of the test circuit (RON {rc[2]}, ROFF {rc[3]}, RSS {rc[4]} ohm, {rc[5]} nF), 25 C'
    m = re.search(r'IGS = 0 to ([\d.]+) mA; VDS ?= 400 V',p)
    V['qgc'] = f'IG up to {m[1]} mA' if m else 'VGS 0 to 3 V' if 'VGS=0 to 3 V; VDS=400 V' in p else None
    if not re.search(rf"VGS ?= ?0 ?V; ISD ?= ?{re.escape(V['idr'])} A",p):
        raise ValueError('the current of the reverse voltage differs')
    return V


GAN_FAMILY = dict(maker='Infineon',file=lambda n:f'infineon/{n.lower()}',vars={},special=gan_vars,rows=GAN_ROWS,packages=GANPK,revision=r'(Revision \d\.\d(?= https)|Rev\. ?\d\.\d+)',kind='enhancement-mode GaN transistor',recovery='no recovery charge',notes=[OHMIC,NOBODY],
    gaps=dict(spice_model="The sheet names no SPICE model; the maker's site was not searched for one.",rds_on_vs_vgs_25C='The gate is driven by a current; the sheet draws the resistance over the drain current for several gate currents, at 125 C.',qgs_nC='The sheet gives the total gate charge only.',qgd_nC='The sheet gives the total gate charge only.'))
FAMILIES['coolgan'] = {**GAN_FAMILY,'family':'Infineon CoolGaN 600 V (D1) gallium nitride (GaN) transistors with ohmic p-GaN gate','rds_t_unit':1.,
    'figs':dict(rds_t=(r'Figure 10 ',1,dict(at=(420,250))),gate=(r'Figure 19 ',1,dict(at=(150,600))),cap=(r'Figure 20 ',3,dict(at=(400,600),outline=1)),rev=(r'Figure 17 ',2,dict(at=(150,250),outline=1))),
    'rds_t':(0,'IG {ig} mA, ID {idr} A; the figure states no VGS'),'gate':(0,'VDS 400 V, ID {idr} A, 25 C'),'rev':{'body_diode_25C':(0,'VGS 0 V, 25 C, typical; the channel conducts, there is no body diode')},
    'titles':dict(rds_t='Figure 10 Drain-source on-state resistance',gate='Figure 19 Typ. gate charge',cap='Figure 20 Typ. capacitances',rev='Figure 17 Typ. channel reverse characteristics'),
    'parts':{'IGT60R070D1':dict(package='HSOF-8'),'IGLD60R070D1':dict(package='LSON-8'),'IGLD60R190D1':dict(package='LSON-8'),'IGLR60R190D1':dict(package='TSON-8 5x6'),'IGLR60R260D1':dict(package='TSON-8 5x6',figs=dict(gate=(r'Figure 19 ',1,dict(at=(150,600),outline=1)))),'IGLR60R340D1':dict(package='TSON-8 5x6'),
             'IGO60R070D1':dict(package='DSO-20-85'),'IGOT60R070D1':dict(package='DSO-20-87')}}
FAMILIES['coolgan5'] = {**GAN_FAMILY,'family':'Infineon CoolGaN 650 V G5 (D2) gallium nitride (GaN) transistors with ohmic p-GaN gate',
    'figs':dict(rds_t=(r'^^Diagram 10: ',1,GRID),gate=(r'^^Diagram 17:? ',1,GRID),cap=(r'^^Diagram 18: ',3,GRID),rev=(r'^^Diagram 15: ',7,GRID)),
    'rds_t':(0,'IG {ig} mA, ID {idr} A; the figure states no VGS'),'gate':(0,'VDS 400 V, ID {idr} A pulsed, 25 C'),'rev':{'body_diode_25C':(5,'VGS 0 V, 25 C, typical; the channel conducts, there is no body diode'),'reverse_conduction_vgs_m4V_25C':(1,'VGS -4 V, 25 C, typical')},
    'titles':dict(rds_t='Diagram 10: Drain-source on-state resistance',gate='Diagram 17: Typ. gate charge',cap='Diagram 18: Typ. capacitances',rev='Diagram 15: Typ. channel reverse characteristics'),
    'parts':{'IGT65R055D2':dict(package='HSOF-8 G5'),'IGLT65R055D2':dict(package='HDSOP-16'),'IGLD65R140D2':dict(package='LSON-8 G5',figs=dict(rds_t=(r'^^Diagram 10: ',1,dict(grid=(('linear!',-50,150),('linear!',.6,2.2)))))),'IGL65R080D2':dict(package='TSON-8 G5')}}

# the 60 and 100 V sheets: a Schottky gate, driven by a voltage
TSON6 = dict(name='TSON-6 3 x 5 mm (Infineon PG-TSON-6), die exposed on top',body_mm=[5.1,3.1,1.032],pins={'1':'G','2':'D','3':'S','4':'D','5':'S','6':'S'},lands_mm=[[1,-1.175,2.24,.85,.53],[2,0,1.075,3.2,.35],[3,0,0,3.2,.35],[4,0,-1.075,3.2,.35],[5,0,-2.24,3.2,.53],[6,.625,2.24,1.95,.53]],
    on='Figure 2 Footprint drawing PG-TSON-6',loc='footprint drawing: strips 3.2 wide at 1.075 mm, end strips 0.53 high of which the outer 0.13 is teeth, y down; outline on the page before: D 3.10, E 5.10, height A 1.032 maximum',
    note='The exposed silicon on top is joined to the source inside; the maker advises against using it as a connection.')
VSON4 = dict(name='VSON-4 3 x 3 mm (Infineon PG-VSON-4)',body_mm=[3.1,3.1,1.0],pins={'1':'G','2':'D','3':'S','4':'S'},lands_mm=[[1,-1.175,1.2025,.85,.605],[2,0,0,3.2,.35],[3,0,-1.2025,3.2,.605],[4,.625,1.2025,1.95,.605]],
    on='Figure 2 Footprint drawing PG-VSON-4',loc='footprint drawing: strips 3.2 wide, end strips 0.605 high of which the outer 0.205 is teeth, y down; outline on the page before: D and E 3.10, height A 1.00 maximum')
GAN3_ROWS = r"""
vds_max_V|~Continuous drain-source voltage VDS TRIPLE V|1|continuous, VGS 0 V
vds_transient_V|~VDS, pulse TRIPLE V|1|pulsed, 1 h in all; a measure of robustness, not an operating value
id_A|~(?P<max>[\d.]+) VGS=5 V, TC=25|1|continuous, VGS 5 V, TC 25 C
id_ta25_A|~ID - - A (?P<max>[\d.]+) VGS=5 V, TA=25|1|continuous, VGS 5 V, TA 25 C, {ja} K/W on a four-layer board
idm_A|~(?P<max>[\d.]+) Tj=25 °C Pulsed drain current|1|pulsed, 25 C
vgs_max_V|~Table 3 .{0,140}? VGS (?P<min>-[\d.]+) [\d.]+ (?P<max>[\d.]+) V|1|recommended operating range; the sheet gives no other static limit
vgs_max_surge_V|~Pulsed gate-source voltage 1\) VGS TRIPLE V|1|pulsed, 100 h in all
vgs_drive_V|~Table 3 .{0,140}? VGS -[\d.]+ (?P<typ>[\d.]+) [\d.]+ V|1|recommended turn-on gate voltage
pd_W|~(?P<max>[\d.]+) TC=25 °C Power dissipation|1|TC 25 C
tj_max_C|~ (?P<max>150) °C - Junction temperature Tj -40|1|absolute maximum
theta_jc_K_W|~RthJC - \S+ - Thermal resistance, junction - case, (?P<typ>[\d.]+) (?P<max>[\d.]+) bottom|1|junction to the bottom of the case
?theta_jc_K_W|~RthJC - \S+ - (?P<typ>[\d.]+) (?P<max>[\d.]+) Thermal resistance, junction - case, bottom|1|junction to the bottom of the case
?theta_jc_K_W|~RthJC - °C/W - (?P<typ>[\d.]+) (?P<max>[\d.]+) bottom|1|junction to the bottom of the case
theta_jc_top_K_W|~case, (?P<typ>[\d.]+) (?P<max>[\d.]+) top|1|junction to the top of the case
theta_ja_K_W|~With vias on 4 layer PCB, vertical RthJA - (?P<typ>[\d.]+) -|1|junction to ambient, on a four-layer board with vias, upright in still air
vgs_th_V|~VGS\(th\) TRIPLE V|1|VDS VGS, ID {ith} mA, 25 C
idss_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VDS=\d+ V, VGS=0 V, Tj=25|1|VDS {vds} V, VGS 0 V, 25 C
idss_125C_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VDS=\d+ V, VGS=0 V, Tj=125|1|VDS {vds} V, VGS 0 V, 125 C
igss_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VGS=5 V, Tj=25|1|VGS 5 V, VDS 0 V, 25 C
igss_125C_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VGS=5 V, Tj=125|1|VGS 5 V, VDS 0 V, 125 C
igss_reverse_uA|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VGS=-4 V, Tj=25|1|VGS -4 V, VDS 0 V, 25 C
rds_on_mohm|~RDS\(on\) TRIPLE m|1|VGS 5 V, ID {idr} A, 25 C
rg_ohm|~ RG TRIPLE|1|gate resistance
ciss_pF|~Ciss (?P<typ>[\d.]+) (?P<max>[\d.]+)(?= )|1|VDS {vc} V, VGS 0 V, f 1 MHz
coss_pF|~Coss - (?P<typ>[\d.]+) (?P<max>[\d.]+)(?= )|1|VDS {vc} V, VGS 0 V, f 1 MHz
crss_pF|~Crss (?P<typ>[\d.]+) (?P<max>[\d.]+)(?= )|1|VDS {vc} V, VGS 0 V, f 1 MHz
qg_nC|~ Qg (?P<typ>[\d.]+) (?P<max>[\d.]+) nC|1|VDS {vc} V, ID {idr} A, VGS 0 to 5 V
qgs_nC|~ Qgs (?P<typ>[\d.]+) - nC|1|VDS {vc} V, ID {idr} A, VGS 0 to 5 V
qg_th_nC|~ Qg\(th\) (?P<typ>[\d.]+) - nC|1|VDS {vc} V, ID {idr} A, up to the threshold
qgd_nC|~ Qgd (?P<typ>[\d.]+) - nC|1|VDS {vc} V, ID {idr} A, VGS 0 to 5 V
qsw_nC|~ Qsw (?P<typ>[\d.]+) - nC|1|VDS {vc} V, ID {idr} A, VGS 0 to 5 V
vgs_plateau_V|~ Vplateau (?P<typ>[\d.]+) - V|1|VDS {vc} V, ID {idr} A
qoss_nC|~ Qoss TRIPLE nC|1|VDS {vc} V, VGS 0 V
is_A|~ IS (?P<min>[\d.]+) - - A TC=25|1|continuous reverse current, TC 25 C; printed as a minimum
body_diode_vf_V|~(?P<typ>[\d.]+) (?P<max>[\d.]+) VGS=0 V, IS,pulse=[\d.]+ A, Tj=25|1|IS {idr} A pulsed, VGS 0 V, 25 C; reverse conduction of the channel, there is no body diode
qrr_nC|~ Qrr TRIPLE nC|1|the sheet gives zero at VR {vc} V, IS {idr} A, di/dt 100 A/us: the channel conducts in reverse and stores no minority carriers; the output charge qoss_nC still has to be moved
"""


def gan3_vars(s):
    """The conditions of a CoolGaN sheet of 60 or 100 V."""
    p = ' '.join(s.flat[2:7])
    V = dict(vg='5',vq='5',fc='f 1 MHz, 25 C',ja=first(r'RthJA=(\d+) °C/W',p),ith=first(r'VDS=VGS, ID=([\d.]+) mA',p),vds=first(r'VDS=(\d+) V, VGS=0 V, Tj=25',p),idr=first(r'VGS=5 V, ID=([\d.]+) A',p),vc=first(r'VGS=0 V, VDS=(\d+) V, f=1 MHz',p))
    v,i = V['vc'],V['idr']
    if not all(x in p for x in (f'VDS={v} V, ID={i} A, VGS=0 to 5 V',f'VDS={v} V, VGS=0 V 6)',f'VGS=0 V, IS,pulse={i} A, Tj=25',f'VR={v} V, IS,pulse={i} A','=100 A/')):
        raise ValueError('the conditions of the charges or of the reverse conduction differ')
    return V


AXES11 = (('linear!',-50,175),('linear!',0,2.5))
FAMILIES['coolgan3'] = dict(maker='Infineon',file=lambda n:f'infineon/{n.lower()}',vars={},special=gan3_vars,rows=GAN3_ROWS,packages={'TSON-6':TSON6,'VSON-4':VSON4},revision=r'(Revision \d\.\d(?= https))',kind='enhancement-mode GaN transistor',recovery='no recovery charge',
    family='Infineon CoolGaN G3 gallium nitride (GaN) transistors of 60 and 100 V with Schottky gate',notes=["GaN transistor, not a silicon MOSFET: the gate stands only -4 to 5.5 V in operation, and the sheet's on-resistance is at 5 V. A 10 V or 12 V gate drive destroys it.",NOBODY],
    gaps=dict(spice_model="The sheet names no SPICE model; the maker's site was not searched for one."),
    figs=dict(rds_v=(r'^^Diagram 10: ',2,GRID),rds_t=(r'^^Diagram 11: ',1,dict(grid=AXES11)),cap=(r'^^Diagram 13: ',3,GRID),rev=(r'^^Diagram 7: ',(6,7),GRID)),skip=dict(gate='The figure draws three dashed curves over each other; not read. The charges and the plateau are in the table.'),
    rds_v=({'rds_on_vs_vgs_25C':(1,'ID {idr} A, 25 C'),'rds_on_vs_vgs_150C':(0,'ID {idr} A, 150 C')},'',1.),rds_t=(0,'VGS 5 V, ID {idr} A'),rev={'body_diode_25C':(2,'VGS 0 V, 25 C, typical; the channel conducts, there is no body diode')},
    titles=dict(rds_v='Diagram 10: Typ. drain-source on-state resistance',rds_t='Diagram 11: Drain-source on-state resistance',cap='Diagram 13: Typ. capacitances',rev='Diagram 7: Typ. channel reverse characteristics'),
    parts={'IGC033S10S1':dict(package='TSON-6'),'IGC019S06S1':dict(package='TSON-6'),'IGB110S101':dict(package='VSON-4',apart=('cap',),more=['Diagram 13 shows Ciss and Coss 16 and 25 % above the typical values of the table at 50 V; its Coss adds up to the output charge of the table.'])})

# --- GeneSiC G2R and G3R ------------------------------------------------------------------------------------------------------------
GENESIC = {
 'TO-263-7':dict(name='TO-263-7 (GeneSiC)',body_mm=[10.28,9.23,4.56],pins={'1':'G','2':'S (Kelvin source, gate return)',**{str(i):'S' for i in range(3,8)},'8':'D (tab)'},on=r'TO-263-7 Package Outline',
    lands_mm=[*([i+1,round(-3.81+1.27*i,2),6.525,.8,3.2] for i in range(7)),[8,0,-4.965,10.48,6.32]],
    loc='package outline: E 10.18 +/-0.1, D 9.08 +/-0.15, A 4.43 +/-0.13; pad layout beside it: leads 0.8 x 3.2 at 1.27, tab 10.48 x 6.32, 16.25 over all, y down; pins from the package view, which prints names and no numbers: G, KS, then S from the left',
    note='The tab pad of the maker has a notch 3.3 mm wide in its outer edge; stored as one rectangle. The source and Kelvin source pins may not be exchanged.'),
 'TO-247-4':dict(name='TO-247-4 (GeneSiC)',body_mm=[23.6,16.13,5.21],pins={'1':'D','2':'S','3':'S (Kelvin source, gate return)','4':'G'},on=r'TO-247-4 Package Outline',loc='package outline, maxima; pins from the package view, which prints names and no numbers: D, S, KS, G from the left',
    note='Through-hole. Recommended pads 2.24 mm round with holes of 1.7 mm, pin 1 to 2 5.08 mm apart, the others 2.54 mm. The case is the drain. The source and Kelvin source pins may not be exchanged.'),
 'TO-247-3':dict(name='TO-247-3 (GeneSiC)',body_mm=[21.1,16.13,5.21],pins={'1':'G','2':'D','3':'S'},on=r'TO-247-3 Package Outline',loc='package outline, maxima; pins from the package view, which prints names and no numbers: G, D, S from the left',
    note='Through-hole. Recommended pads 3.05 mm round with holes of 2.03 mm, 5.44 mm apart. The case is the drain.'),
}
GENESIC_ROWS = r"""
vds_max_V|~VDS\(max\) VGS = 0 V, ID = 100 µA (?P<max>\d+)|1|VGS 0 V, ID 100 uA
vgs_max_V|~VGS\(max\) (?P<min>-\d+) / \+(?P<max>\d+)|1|dynamic limit; the sheet names no static one apart from the recommended drive
vgs_drive_V|~{drv}|1|recommended static gate drive, off and on
id_A|~TC = 25°C, VGS = -5 / \+{vg} V (?P<max>[\d.]+)|1|continuous, TC 25 C, VGS -5 / {vg} V
id_tc100_A|~TC = 100°C, VGS = -5 / \+{vg} V (?P<max>[\d.]+)|1|continuous, TC 100 C, VGS -5 / {vg} V
idm_A|~ID\(pulse\) .{0,50}?Note 1 (?P<max>[\d.]+) A|1|pulse under 3 us, duty cycle under 1 %
pd_W|~PD T[Cc] = 25°C (?P<max>[\d.]+) W|1|TC 25 C
eas_J|~EAS L = [\d.]+ mH, IAS = [\d.]+ A (?P<max>[\d.]+) mJ|0.001|{eas}
tj_max_C|~Tj , Tstg -55 to (?P<max>\d+)|1|absolute maximum
theta_jc_K_W|Thermal Resistance, Junction - Case|1|junction to case
bvdss_V|~VDSS VGS = 0 V, ID = 100 µA (?P<min>\d+)|1|VGS 0 V, ID 100 uA, 25 C
idss_uA|Zero Gate Voltage Drain Current|1|VDS {vds} V, VGS 0 V, 25 C
igss_uA|~VDS = 0 V, VGS = {vgm} V (?P<max>\d+)(?= )|0.001|VGS {vgm} V, VDS 0 V, 25 C
vgs_th_V|VDS = VGS, ID = {ith} mA(?!, Tj)|1|VDS VGS, ID {ith} mA, 25 C
?vgs_th_{hot}C_V|~VDS = VGS, ID = {ith} mA, Tj = {hot}°C (?P<typ>[\d.]+)|1|VDS VGS, ID {ith} mA, {hot} C
rds_on_mohm|VGS = {vg} V, ID = {idr} A(?!, Tj)|1|VGS {vg} V, ID {idr} A, 25 C
rds_on_{hot}C_mohm|~VGS = {vg} V, ID = {idr} A, Tj = {hot}°C (?P<typ>[\d.]+)|1|VGS {vg} V, ID {idr} A, {hot} C
?rds_on_18V_mohm|VGS = 18 V, ID = {idr} A(?!, Tj)|1|VGS 18 V, ID {idr} A, 25 C
?rds_on_18V_{hot}C_mohm|~VGS = 18 V, ID = {idr} A, Tj = {hot}°C (?P<typ>[\d.]+)|1|VGS 18 V, ID {idr} A, {hot} C
gfs_S|~VDS = 10 V, ID = {idr} A (?P<typ>[\d.]+)|1|VDS 10 V, ID {idr} A, 25 C
ciss_pF|~Ciss (?P<typ>[\d.]+) Output|1|VDS {vc} V, VGS 0 V, f 1 MHz
coss_pF|~Coss (?P<typ>[\d.]+) pF|1|VDS {vc} V, VGS 0 V, f 1 MHz
crss_pF|~Crss (?P<typ>[\d.]+) Coss|1|VDS {vc} V, VGS 0 V, f 1 MHz
co_er_pF|~Co\(er\) (?P<typ>[\d.]+)|1|VDS 0 to {vc} V, VGS 0 V
co_tr_pF|~Co\(tr\) (?P<typ>[\d.]+)|1|VDS 0 to {vc} V, VGS 0 V
qoss_nC|~Qoss f = 1 MHz, VAC = 25 ?mV (?P<typ>[\d.]+) nC|1|VDS {vc} V, VGS 0 V
qgs_nC|~Qgs VDS = {vq} V, VGS ?= -5 / \+{vgq} V (?P<typ>[\d.]+)|1|{q}
qgd_nC|~Qgd ID = {idq} A (?P<typ>[\d.]+)|1|{q}
qg_nC|~Qg Per IEC607478-4 (?P<typ>[\d.]+)|1|{q}
rg_ohm|~RG\(int\) f = 1 MHz, VAC = 25 mV (?P<typ>[\d.]+)|1|f 1 MHz
td_on_ns|~td\(on\) (?P<typ>[\d.]+)|1|{sw}
tr_ns|~Rise Time tr (?:VDD = \d+ V, VGS = \S+V )?(?P<typ>[\d.]+)|1|{sw}
td_off_ns|~td\(off\) (?:Timing relative to VDS, Inductive load )?(?P<typ>[\d.]+)|1|{sw}
tf_ns|~Fall Time tf (?P<typ>[\d.]+)|1|{sw}
?eon_uJ|~EOn (?P<typ>[\d.]+) |1|{sw}, with the body diode of a second part
?eoff_uJ|~EOff (?P<typ>[\d.]+) |1|{sw}, with the body diode of a second part
is_A|~IS VGS = -5 V, T[Cc] = 100°C (?P<max>[\d.]+)|1|continuous, VGS -5 V, TC 100 C
body_diode_vf_V|~VGS = -5 V, ISD = {isd} A (?P<typ>[\d.]+)|1|VGS -5 V, ISD {isd} A, 25 C
body_diode_vf_{hot}C_V|~VGS = -5 V, ISD = {isd} A, Tj = {hot}°C (?P<typ>[\d.]+)|1|VGS -5 V, ISD {isd} A, {hot} C
trr_ns|~trr (?P<typ>[\d.]+) ns|1|{rr}, 25 C
qrr_nC|~Qrr (?P<typ>[\d.]+) nC|1|{rr}, 25 C
irrm_A|~Irrm (?P<typ>[\d.]+) A|1|{rr}, 25 C
qrr_{hot}C_nC|~Qrr [\d.]+ nC .*? Qrr (?P<typ>[\d.]+) nC|1|{rr}, {hot} C
"""


def genesic_vars(s):
    """The conditions of a GeneSiC sheet; its tables stand on the first three pages."""
    p = ' '.join(s.flat[:3])
    V = dict(fc='f 1 MHz, 25 C',hot=first(r'Tj = (1\d\d)°C',p),vg='15' if 'VGS = 15 V, ID = ' in p[p.index('Transconductance'):] else '20',vgm=first(r'VGS\(max\) -\d+ / \+(\d+)',p),vds=first(r'IDSS VDS = (\d+) V',p),ith=first(r'VDS = VGS, ID = ([\d.]+) mA',p),isd=first(r'VGS = -5 V, ISD = ([\d.]+) A',p))
    V['idr'] = first(rf'VGS = {V["vg"]} V, ID = ([\d.]+) A',p[p.index('Transconductance'):])
    V['vc'] = first(r'VDS = (\d+) V, VGS = 0 V Coss Stored',p)
    V['vq'],V['vgq'],V['idq'] = re.search(r'Qgs VDS = (\d+) V, VGS ?= -5 / \+(\d+) V [\d.]+ Gate-Drain Charge Qgd ID = ([\d.]+) A',p).groups()
    V['q'] = f'VDS {V["vq"]} V, ID {V["idq"]} A, VGS -5 to {V["vgq"]} V'
    m = re.search(r'VDD = (\d+) V, VGS = -5/\+(\d+)V .{0,30}?RG\(ext\) = ([\d.]+) Ω, L = ([\d.]+) µH, ID = ([\d.]+) A',p[p.index('Turn-On Delay'):])
    V['sw'] = f'VDD {m[1]} V, ID {m[5]} A, VGS -5 / {m[2]} V, RG(ext) {m[3]} ohm, {m[4]} uH, 25 C'
    m = re.search(r'EAS L = ([\d.]+) mH, IAS = ([\d.]+) A',p)
    V['eas'] = f'single pulse, {m[1]} mH, {m[2]} A'
    m = re.search(r'VGS = -5 V, ISD = ([\d.]+) A, VR = (\d+) V .{0,50}?dif/dt = (\d+) A/µs, Tj = 25°C',p)
    V['rr'] = f'ISD {m[1]} A, VR {m[2]} V, VGS -5 V, di/dt {m[3]} A/us'
    a = re.search(r'VGS\(op\)-ON (?:\+15 to )?\+?(\d+) ',p)
    V['drv'] = r'VGS\(op\)-ON (?:\+15 to )?\+?(?P<max>\d+) .{0,70}?VGS\(op\)-OFF (?P<min>-\d+)' if a else r'VGS\(op\) Recommended Operation (?P<min>-\d+) / \+(?P<max>\d+)'
    return V


PICTURE = 'The figure of the sheet is a picture without vectors; not read.'
FAMILIES['genesic'] = dict(maker='GeneSiC',file=lambda n:f'genesic/{n}',vars={},special=genesic_vars,rows=GENESIC_ROWS,packages=GENESIC,revision=r'(Rev \d\d/[A-Z][a-z]{2})',kind='silicon carbide MOSFET',family='GeneSiC G2R and G3R silicon carbide (SiC) MOSFETs',figs={},
    skip=dict(rds_t=PICTURE+' The on-resistance at 25 C and hot is in the table.',cap=PICTURE+' The capacitances at one voltage, the output charge and the effective output capacitances are in the table.',gate_charge=PICTURE),
    notes=[SIC_GATE],gaps=dict(spice_model='The sheet links the models of the maker; none was read.'),
    parts={a:dict(package=dict(J='TO-263-7',K='TO-247-4',D='TO-247-3')[a[-1]]) for a in 'G2R1000MT17D G2R1000MT17J G2R120MT33J G2R50MT33K G3R12MT12K G3R160MT12D G3R160MT12J G3R160MT17D G3R20MT12K G3R20MT17K G3R30MT12K G3R350MT12J G3R40MT12K G3R450MT17J G3R45MT17D G3R60MT07J G3R75MT12J G3R75MT12K'.split()})

# --- GaN Systems (now Infineon) and Nexperia, enhancement-mode GaN of 650 V ----------------------------------------------------------
GANSYS = {
 'B':dict(name='GaNPX bottom-side cooled 5.0 x 6.6 mm (GaN Systems)',body_mm=[6.56,5.01,.587],pins={'1':'D','2':'G','3':'S (also the thermal pad)'},lands_mm=[[1,0,-2.91,3.76,.6],[2,-2.13,1.81,.6,1.0],[3,.55,1.67,3.76,3.07]],on='Recommended PCB Footprint',
    loc='recommended footprint, origin at the middle of the package, y down; package dimensions on the next page: A 5.01, B 6.56, height C 0.51 +0.077',note='The maker asks for a separate source-sense trace to the source land for the gate loop.'),
 'T':dict(name='GaNPX top-side cooled 9.0 x 7.6 mm (GaN Systems)',body_mm=[9.0,7.64,.621],pins={'1':'D','2':'G','3':'S','4':'G (second gate, may be left open)'},lands_mm=[[1,0,-3.22,6.94,1.05],[2,-3.77,3.22,1.3,1.05],[3,0,3.22,5.07,1.05],[4,3.77,3.22,1.3,1.05]],on='Recommended PCB Footprint',
    loc='recommended footprint, origin at the middle of the package, y down; package dimensions on the next page: A 9.00, B 7.64, height C 0.54 +0.081',note='Heat leaves through the pad on top, which is joined to the source inside. No copper or vias under the package on the top layer.'),
}
GANSYS_ROWS = r"""
vds_max_V|~Drain-to-Source Voltage VDS (?P<max>\d+) V|1|absolute maximum; the part has no avalanche rating
vds_transient_V|~VDS\(transient\) (?P<max>\d+) V|1|under 1 us
vgs_max_V|~VGS (?P<min>-\d+) to \+(?P<max>\d+) V|1|absolute maximum
vgs_max_surge_V|~VGS\(transient\) (?P<min>-\d+) to \+(?P<max>\d+) V|1|under 1 us
id_A|~\(Tcase ?= ?25 °C\) IDS (?P<max>[\d.]+)|1|continuous, case at 25 C
id_tc100_A|~\(Tcase ?= ?100 °C\) IDS (?P<max>[\d.]+)|1|continuous, case at 100 C
idm_A|~IDS Pulse (?P<max>\d+)|1|50 us pulse, VGS 6 V
tj_max_C|~TJ -55 to \+(?P<max>\d+)|1|absolute maximum
theta_jc_K_W|~RΘJC (?P<typ>[\d.]+)|1|junction to case, {side}
?theta_ja_K_W|~RΘJA (?P<typ>[\d.]+)|1|junction to ambient, four-layer board with 2 oz copper, 25 x 25 mm under the thermal and drain pads
bvdss_V|~V\(BL\)DSS (?P<min>\d+) V|1|VGS 0 V, 25 C
rds_on_mohm|~RDS\(on\) (?P<typ>[\d.]+) (?P<max>[\d.]+) m\S|1|VGS 6 V, ID {idr} A, 25 C
rds_on_150C_mohm|~RDS\(on\) (?P<typ>[\d.]+) m\S|1|VGS 6 V, ID {idr} A, 150 C
vgs_th_V|~VGS\(th\) (?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|VDS = VGS, ID {ith} mA, 25 C
igss_uA|~IGS (?P<typ>[\d.]+) µA|1|VGS 6 V, VDS 0 V, 25 C
vgs_plateau_V|~Vplat (?P<typ>[\d.]+)|1|VDS 400 V, ID {id} A
idss_uA|~IDSS (?P<typ>[\d.]+) (?P<max>[\d.]+) µA|1|VDS 650 V, VGS 0 V, 25 C
idss_150C_uA|~IDSS (?P<typ>[\d.]+) µA|1|VDS 650 V, VGS 0 V, 150 C
rg_ohm|~ RG (?P<typ>[\d.]+)|1|f 5 MHz, open drain
ciss_pF|~CISS (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f 100 kHz
coss_pF|~COSS (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f 100 kHz
crss_pF|~CRSS (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f 100 kHz
co_er_pF|~CO\(ER\) (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
co_tr_pF|~CO\(TR\) (?P<typ>[\d.]+)|1|VDS 0 to 400 V, VGS 0 V
qg_nC|~ QG (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 to 6 V
qgs_nC|~ QGS (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 to 6 V
qgd_nC|~ QGD (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 to 6 V
qoss_nC|~QOSS (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V
qrr_nC|~QRR (?P<typ>[\d.]+)|1|the sheet gives zero: there is no body diode and no minority charge; the output charge qoss_nC still has to be moved
?eoss_uJ|~EOSS (?P<typ>[\d.]+)|1|VDS 400 V, VGS 0 V, f 100 kHz
"""


def gansys_vars(s):
    """The conditions of a GaN Systems sheet; the tables stand on pages 2 to 5."""
    p = ' '.join(s.flat[1:5])
    if not all(x in p for x in ('VDS = 650 V','f = 100 kHz','VGS = 0 to 6 V','VDS = 0 to 400 V')): raise ValueError('other conditions')
    return dict(fc='f 100 kHz, 25 C',vg='6',idr=first(r'On Resistance RDS\(on\).{0,60}?IDS = ([\d.]+) A',p),ith=first(r'IDS = ([\d.]+) mA',p),id=first(r'Vplat.{0,40}?IDS = ([\d.]+) A',p),side=first(r'junction-to-case\) . (\w+) side',p)+' side')


EMODE = "GaN transistor, not a silicon MOSFET: the gate stands only -10 to 7 V, and the sheet's on-resistance is at 6 V. A 10 V or 12 V gate drive destroys it."
FAMILIES['gansys'] = dict(maker='GaN Systems',file=None,vars={},special=gansys_vars,rows=GANSYS_ROWS,packages=GANSYS,revision=r'(Rev \d{6})',kind='enhancement-mode GaN transistor',recovery='no recovery charge',family='GaN Systems GS665 650 V gallium nitride (GaN) transistors',figs={},
    skip=dict(rds_t=PICTURE+' The on-resistance at 25 and 150 C is in the table.',cap=PICTURE+' The capacitances at 400 V, the output charge and the effective output capacitances are in the table.',gate_charge=PICTURE),
    notes=[EMODE,NOBODY],gaps=dict(body_diode_vf_V='The table gives no reverse voltage; it stands only in figures that are pictures. With the gate at 0 V the channel conducts in reverse from about the threshold voltage, more with a negative gate voltage.',spice_model='The sheet names SPICE models of the maker; none was read.'),
    parts={'GS66504B':dict(package='B',file='lcsc/C2856303'),'GS66516T':dict(package='T',file='lcsc/C35293157')})
NEXGAN_ROWS = r"""
vds_max_V|~VDS drain-source voltage -55 °C ≤ Tj ≤ 150 °C - - (?P<max>\d+)|1|absolute maximum, -55 to 150 C
vds_transient_V|~VTDS .{0,80}?δfactor = 0.01 (?:- )+(?P<max>\d+)|1|1 us pulses, duty factor 0.01
vgs_max_V|~VGS gate-source voltage (?P<min>-[\d.]+) (?P<max>[\d.]+) V|1|absolute maximum; an ESD structure conducts below about -1.4 V
id_A|~ID drain current VGS = 6 V; Tmb = 25 °C \[1\] (?:- )+(?P<max>[\d.]+)|1|continuous, mounting base at 25 C, limited by saturation
idm_A|~IDM .{0,60}?\[1\] (?:- )+(?P<max>[\d.]+)|1|pulse under 10 us
pd_W|~Ptot .{0,60}?Fig\. 1 (?:- )+(?P<max>[\d.]+)|1|mounting base at 25 C
tj_max_C|~Tj junction temperature -55 (?:- )?(?P<max>\d+)|1|absolute maximum
theta_jc_K_W|~Rth\(j-c\) .{0,60}?- - (?P<max>[\d.]+)|1|junction to case
theta_ja_K_W|~Rth\(j-a\) .{0,60}?- - (?P<max>[\d.]+)|1|junction to ambient; the sheet does not describe the board
vgs_th_V|~VGS\(th\).{0,80}?Tj = 25 °C; .{0,20}?(?P<min>1[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+) V|1|VDS = VGS, ID 17.2 mA, 25 C
idss_uA|~IDSS .{0,70}?Tj = 25 °C; .{0,8}?- (?P<typ>[\d.]+) (?P<max>[\d.]+) µA|1|VDS 650 V, VGS 0 V, 25 C
igss_uA|~IGSS .{0,70}?Tj = 25 °C; .{0,8}?- (?P<typ>[\d.]+) - µA|1|VGS 6 V, VDS 0 V, 25 C
rds_on_mohm|~RDSon .{0,90}?Tj = 25 °C; .{0,30}?- (?P<typ>[\d.]+) (?P<max>[\d.]+) m\S|1|VGS 6 V, ID 5 A, 25 C
rds_on_150C_mohm|~VGS = 6 V; ID = 5 A; Tj = 150 °C; .{0,20}?- (?P<typ>[\d.]+) - m\S|1|VGS 6 V, ID 5 A, 150 C
rg_ohm|~RG gate resistance .{0,50}?- (?P<typ>[\d.]+) - \S|1|f 5 MHz, open drain
qg_nC|~QG\(tot\) .{0,90}?- (?P<typ>[\d.]+) - nC|1|VDS 400 V, ID 5 A, VGS 6 V
qgs_nC|~QGS .{0,90}?- (?P<typ>[\d.]+) - nC|1|VDS 400 V, ID 5 A, VGS 6 V
qgd_nC|~QGD .{0,90}?- (?P<typ>[\d.]+) - nC|1|VDS 400 V, ID 5 A, VGS 6 V
vgs_plateau_V|~VGS\(pl\) .{0,90}?- (?P<typ>[\d.]+) - V|1|VDS 400 V, ID 5 A
ciss_pF|~Ciss .{0,90}?- (?P<typ>[\d.]+) - pF|1|VDS 400 V, VGS 0 V, f 100 kHz
coss_pF|~Coss .{0,60}?- (?P<typ>[\d.]+) - pF|1|VDS 400 V, VGS 0 V, f 100 kHz
crss_pF|~Crss .{0,60}?- (?P<typ>[\d.]+) - pF|1|VDS 400 V, VGS 0 V, f 100 kHz
co_er_pF|~Co\(er\) .{0,120}?- (?P<typ>[\d.]+) - pF|1|VDS 0 to 400 V, VGS 0 V
co_tr_pF|~Co\(tr\) .{0,120}?- (?P<typ>[\d.]+) - pF|1|VDS 0 to 400 V, VGS 0 V
qoss_nC|~Qoss .{0,80}?\[\d\] - (?P<typ>[\d.]+) - nC|1|VDS 400 V, VGS 0 V
body_diode_vf_V|~VSD .{0,110}?- (?P<typ>[\d.]+) - V|1|IS 5 A, VGS 0 V, 25 C; reverse conduction of the channel, there is no body diode
"""
FAMILIES['nexgan'] = dict(maker='Nexperia',file=None,vars={},special=lambda s:dict(fc='f 100 kHz, 25 C',vg='6',vq='6',vgq='400',idq='5',idr='5',vc='400',vds='650'),rows=NEXGAN_ROWS,revision=r'(\d+ April 2023)',kind='enhancement-mode GaN transistor',recovery='no recovery charge',family='Nexperia 650 V enhancement-mode gallium nitride (GaN) FETs',
    packages={'SOT8075':dict(name='DFN-8 5 x 6 mm (Nexperia DFN5060-5, SOT8075-1)',body_mm=[6.0,5.0,1.0],pins={**{str(i):'D' for i in range(1,5)},'5':'S','6':'S','7':'S (Kelvin source, gate return)','8':'G','9':'S (mounting base)'},on='Footprint information for reflow soldering',
        lands_mm=[*([i+1,round(-1.905+1.27*i,3),2.875,.55,1.15] for i in range(4)),[1,0,2.55,4.36,.5],*([5+i,round(1.905-1.27*i,3),-2.9,.55,1.1] for i in range(4)),[9,0,-.8,4.36,2.15]],
        loc='reflow footprint: drain leads joined by a bar 0.5 high, leads 0.55 wide at 1.27, exposed pad 4.36 x 2.15 with its middle 0.8 off the middle, 6.9 over all, y down; pin numbers from the pinning table; outline: D 5, E 6, A 1.0 maximum')},
    figs=dict(rds_t=(r'Fig\. 11\. ',1),cap=(r'Fig\. 17\. ',3),gate=(r'Fig\. 16\. ',1),vth=(r'Fig\. 8\. ',1)),rds_t=(0,'VGS 6 V, ID 5 A'),gate=(0,'VDS 400 V, ID 5 A, 25 C'),vth='VDS = VGS, ID 17.2 mA',
    titles=dict(rds_t='Fig. 11. Normalized drain-source on-state resistance factor',cap='Fig. 17. Input, output and reverse transfer capacitances',gate='Fig. 16. Gate-source voltage as a function of gate charge',vth='Fig. 8. Gate-source threshold voltage as a function of junction temperature'),
    notes=["GaN transistor, not a silicon MOSFET: the gate stands only -1.4 to 7 V, and the sheet's on-resistance is at 6 V. A driver that turns off to a negative supply, or drives 10 V, exceeds the limits.",NOBODY],
    gaps=dict(qrr_nC='The sheet gives no separate number: the recovery charge is the output charge qoss_nC, because without a body diode no minority carriers are stored.',spice_model='The sheet names no SPICE model.'),
    parts={'GAN140-650FBE':dict(package='SOT8075',file='lcsc/C20235669')})

# --- ST third-generation and Microchip (Microsemi) SiC MOSFETs, one sheet of each is to be had -----------------------------------------
STSIC_ROWS = r"""
vds_max_V|~VDS Drain-source voltage (?P<max>\d+) V|1|absolute maximum
vgs_max_V|~Gate-source voltage (?P<min>-\d+) to (?P<max>\d+)|1|absolute maximum
vgs_drive_V|~\(recommended operating values\) (?P<min>-\d+) to (?P<max>\d+)|1|recommended operating values
vgs_max_surge_V|~over lifetime (?P<min>-\d+) to (?P<max>\d+)|1|pulse under 1 us, 10 hours in all
id_A|~TC = 25 °C (?P<max>\d+) ID|1|continuous, TC 25 C, limited by the package
id_tc100_A|~TC = 100 °C (?P<max>\d+)|1|continuous, TC 100 C
idm_A|~Drain current \(pulsed\) (?P<max>\d+)|1|pulsed, limited by the safe operating area
pd_W|~TC = 25 °C (?P<max>\d+) W|1|TC 25 C
tj_max_C|~-55 to (?P<max>\d+)|1|absolute maximum
theta_jc_K_W|~junction-to-case (?P<typ>[\d.]+)|1|junction to case; the sheet does not say whether typical or maximum
theta_ja_K_W|~junction-to-ambient (?P<typ>[\d.]+)|1|junction to ambient
bvdss_V|~V\(BR\)DSS .{0,60}?ID = 1 mA (?P<min>\d+)|1|VGS 0 V, ID 1 mA, 25 C
idss_uA|~IDSS .{0,60}?VDS = 1200 V (?P<max>\d+)|1|VDS 1200 V, VGS 0 V, 25 C
igss_uA|~IGSS .{0,60}?to 22 V ±(?P<max>\d+)|0.001|VGS -10 to 22 V, VDS 0 V, 25 C
vgs_th_V|~VGS\(th\) .{0,60}?ID = 10 mA (?P<min>[\d.]+) (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|VDS = VGS, ID 10 mA, 25 C
rds_on_mohm|~VGS = 18 V, ID = 60 A (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|VGS 18 V, ID 60 A, 25 C
rds_on_15V_mohm|~VGS = 15 V, ID = 60 A (?P<typ>[\d.]+)|1|VGS 15 V, ID 60 A, 25 C
rds_on_200C_mohm|~TJ = 200 °C (?P<typ>[\d.]+)|1|VGS 18 V, ID 60 A, 200 C
ciss_pF|~Ciss .{0,40}?- (?P<typ>[\d.]+) - pF|1|VDS 800 V, VGS 0 V, f 1 MHz
coss_pF|~Coss .{0,70}?- (?P<typ>[\d.]+) - pF|1|VDS 800 V, VGS 0 V, f 1 MHz
crss_pF|~Crss .{0,50}?- (?P<typ>[\d.]+) - pF|1|VDS 800 V, VGS 0 V, f 1 MHz
qg_nC|~Qg .{0,40}?- (?P<typ>[\d.]+) - nC|1|VDS 800 V, ID 60 A, VGS -5 to 18 V
qgs_nC|~Qgs .{0,80}?- (?P<typ>[\d.]+) - nC|1|VDS 800 V, ID 60 A, VGS -5 to 18 V
qgd_nC|~Qgd .{0,40}?- (?P<typ>[\d.]+) - nC|1|VDS 800 V, ID 60 A, VGS -5 to 18 V
rg_ohm|~Rg .{0,60}?- (?P<typ>[\d.]+) - |1|f 1 MHz, ID 0 A
eon_uJ|~Eon .{0,70}?- (?P<typ>[\d.]+) - |1|{sw}, inductive load, with the body diode
eoff_uJ|~Eoff .{0,80}?- (?P<typ>[\d.]+) - |1|{sw}, inductive load, with the body diode
td_on_ns|~td\(on\) .{0,40}?- (?P<typ>[\d.]+) - ns|1|{sw}
tr_ns|~tr Rise time .{0,40}?- (?P<typ>[\d.]+) - ns|1|{sw}
td_off_ns|~td\(off\) .{0,80}?- (?P<typ>[\d.]+) - ns|1|{sw}
tf_ns|~tf Fall time .{0,40}?- (?P<typ>[\d.]+) - ns|1|{sw}
body_diode_vf_V|~VSD .{0,60}?- (?P<typ>[\d.]+) (?:- )?V|1|ISD 60 A, VGS 0 V, 25 C
trr_ns|~trr Reverse recovery time - (?P<typ>[\d.]+)|1|ISD 60 A, VDD 800 V, di/dt 1000 A/us, 25 C
qrr_nC|~Qrr Reverse recovery charge - (?P<typ>[\d.]+)|1|ISD 60 A, VDD 800 V, di/dt 1000 A/us, 25 C
irrm_A|~IRRM .{0,60}?- (?P<typ>[\d.]+)|1|ISD 60 A, VDD 800 V, di/dt 1000 A/us, 25 C
"""
FAMILIES['stsic'] = dict(maker='STMicroelectronics',file=None,vars={},special=lambda s:dict(fc='f 1 MHz, 25 C',vg='18',vq0='-5',vq='18',vgq='800',idq='60',idr='60',vc='800',vds='1200',sw='VDD 800 V, ID 60 A, VGS -5 to 18 V, RG 4.7 ohm'),rows=STSIC_ROWS,revision=r'(DS14307 - Rev 2)',
    kind='silicon carbide MOSFET',family='ST third-generation (G3) silicon carbide (SiC) MOSFETs',notes=[SIC_GATE],
    packages={'HIP247-4':dict(name='TO-247-4 (ST HiP247-4)',body_mm=[21.1,15.9,5.1],pins={'1':'D','2':'S (power source)','3':'S (driver source, gate return)','4':'G'},on='HiP247-4 package outline',loc='outline drawing, dimensions on the next page: D, E and A maxima, leads at 5.08 (1 to 2) and 2.54 mm; pins from page 1',note=THT+' The case is the drain.')},
    figs=dict(rds_t=(r'Figure 14\. ',1,dict(ends=(('linear!',-75,225),('linear!',0,3)),at=(425,200))),cap=(r'Figure 8\. ',3,dict(ends=(('log!',.1,1000),('log!',10,1e5)),at=(425,200))),gate=(r'Figure 7\. ',1,dict(ends=(('linear!',0,200),('linear!',-5,20)),at=(170,200)))),rds_t=(0,'VGS 18 V, ID 60 A'),gate=(0,'VDS 800 V, ID 60 A, 25 C'),
    titles=dict(rds_t='Figure 14. Normalized on-resistance vs temperature',cap='Figure 8. Typical capacitance characteristics',gate='Figure 7. Typical gate charge characteristics'),
    gaps=dict(qoss_nC='The sheet gives no output charge; the capacitance curve is stored.',spice_model='The sheet names no SPICE model.'),
    parts={'SCT015W120G3-4AG':dict(package='HIP247-4',file='lcsc/C5456203')})
MSC_ROWS = r"""
vds_max_V|~VDSS Drain source voltage (?P<max>\d+)|1|absolute maximum
vgs_max_V|~VGS Gate-source voltage (?P<max>\d+) to (?P<min>-\d+)|1|absolute maximum
id_A|~TC = 25 °C (?P<max>\d+) A|1|continuous, TC 25 C
id_tc100_A|~TC = 100 °C (?P<max>\d+)|1|continuous, TC 100 C
idm_A|~Pulsed drain current 1 (?P<max>\d+)|1|repetitive, limited by the junction temperature
pd_W|~TC = 25 °C (?P<max>\d+) W|1|TC 25 C
eas_J|~EAS .{0,80}?ID = 40 A (?P<max>\d+)|0.001|single pulse, VDS 150 V, VGS 20 V, ID 40 A
theta_jc_K_W|~thermal resistance (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|junction to case
tj_max_C|~Operating junction temperature -55 (?P<max>\d+)|1|absolute maximum
bvdss_V|~breakdown voltage VGS = 0 V, I ?D = 100 µA (?P<min>\d+)|1|VGS 0 V, ID 100 uA, 25 C
rds_on_mohm|~VGS = 20 V, ID = 40 A (?P<typ>[\d.]+) (?P<max>[\d.]+)|1|VGS 20 V, ID 40 A, 25 C
vgs_th_V|~VGS = VDS, ID = 3 mA (?P<min>[\d.]+) (?P<typ>[\d.]+)|1|VDS = VGS, ID 3 mA, 25 C; falls 3.5 mV per degree
idss_uA|~VDS = 1200 V, VGS = 0 V (?P<max>\d+)|1|VDS 1200 V, VGS 0 V, 25 C
idss_125C_uA|~V DS = 1200 V, V GS = 0 V (?P<max>\d+)|1|VDS 1200 V, VGS 0 V, 125 C
igss_uA|~±(?P<max>\d+) nA|0.001|VGS 20 V and -10 V, 25 C
ciss_pF|~Input capacitance .{0,60}?VAC = 25 mV, (?P<typ>\d+)|1|VDS 1000 V, VGS 0 V, f 1 MHz
crss_pF|~Reverse transfer (?P<typ>\d+)|1|VDS 1000 V, VGS 0 V, f 1 MHz
coss_pF|~Output capacitance (?P<typ>\d+)|1|VDS 1000 V, VGS 0 V, f 1 MHz
qg_nC|~Total gate charge .{0,40}?800 V (?P<typ>\d+)|1|VDS 800 V, ID 40 A, VGS -5 to 20 V
qgs_nC|~Gate-source charge (?P<typ>\d+)|1|VDS 800 V, ID 40 A, VGS -5 to 20 V
qgd_nC|~Gate-drain charge (?P<typ>\d+)|1|VDS 800 V, ID 40 A, VGS -5 to 20 V
td_on_ns|~Turn-on delay time .{0,60}?ID = 40 A (?P<typ>\d+)|1|{sw}
tr_ns|~Current rise time (?P<typ>\d+)|1|{sw}
td_off_ns|~Turn-off delay time MSC025SMA120B \(Vg=-5 V\) (?P<typ>\d+)|1|{sw}
tf_ns|~Current fall time (?P<typ>\d+)|1|{sw}
eon_uJ|~Turn-on switching energy 2 (?P<typ>\d+)|1|{sw}, including the energy of the body diode
eoff_uJ|~Turn-off switching energy (?P<typ>\d+)|1|{sw}
rg_ohm|~drain short (?P<typ>[\d.]+)|1|f 1 MHz, 25 mV, drain shorted
body_diode_vf_V|~ISD = 40 A, VGS = 0 V (?P<typ>[\d.]+)|1|ISD 40 A, VGS 0 V, 25 C
body_diode_vf_vgs_minus5_V|~I SD = 40 A, V GS = -5 V (?P<typ>[\d.]+)|1|ISD 40 A, VGS -5 V, 25 C
trr_ns|~Reverse recovery time .{0,40}?(?P<typ>\d+) ns|1|ISD 40 A, VDD 800 V, VGS -5 V, di/dt 1000 A/us, 25 C
qrr_nC|~Reverse recovery charge (?P<typ>\d+)|1|ISD 40 A, VDD 800 V, VGS -5 V, di/dt 1000 A/us, 25 C
irrm_A|~Reverse recovery current (?P<typ>[\d.]+)|1|ISD 40 A, VDD 800 V, VGS -5 V, di/dt 1000 A/us, 25 C
"""
FAMILIES['msc'] = dict(maker='Microchip',file=None,vars={},special=lambda s:dict(fc='f 1 MHz, 25 C',vg='20',idr='40',sw='VDD 800 V, ID 40 A, VGS -5 to 20 V, RG 2.5 ohm, body diode of a second part, 25 C'),rows=MSC_ROWS,revision=r'(050-7735 MSC025SMA120B Datasheet Revision C)',
    kind='silicon carbide MOSFET',family='Microchip (Microsemi) MSC silicon carbide (SiC) MOSFETs',figs={},notes=[SIC_GATE,'The sheet names no recommended gate drive; its on-resistance is at 20 V and its switching from -5 V to 20 V.'],
    skip=dict(rds_t=PICTURE,cap=PICTURE+' The capacitances at 1000 V are in the table.',gate_charge=PICTURE),
    packages={'TO-247':dict(name='TO-247-3 (Microsemi)',body_mm=[21.46,16.26,5.31],pins={'1':'G','2':'D','3':'S','4':'D (tab)'},on='Table 6 . TO-247 Dimensions',loc='dimension table: H, N and A maxima, leads at 5.45 mm; terminal list at its end',note=THT+' The tab is the drain.')},
    gaps=dict(qoss_nC='The sheet gives no output charge.',spice_model='The sheet names no SPICE model.'),
    parts={'MSC025SMA120B':dict(package='TO-247',file='lcsc/C3290749')})

APART = {'NTHL020N090SC1':dict(skip=dict(rev='The figure of the diode voltage could not be read curve by curve.')),'NTHL080N120SC1A':dict(skip=dict(rds_t='The labels of the figure could not be read.',cap='The labels of the figure could not be read to the end of the axis.')),**{a:dict(skip={k:'The figures of this sheet are pictures without vectors; not read.' for k in ('rds_t','rds_v','rev','gate','cap')}) for a in ('NTBG060N090SC1','NTHL060N090SC1')},'C3M0040120K':dict(figs=dict(cap=(r'Figure 18\. ',6,dict(most=3)))),**{a:dict(figs=dict(cap=(r'Figure 18\. ',6,dict(most=3)))) for a in ('C3M0075120J','C3M0280090J')},**{a:dict(skip=dict(rds_i='The curves of Figure 5 at 25 C and -55 C run into each other and could not be read one by one.')) for a in ('UF3C120150B7S','UJ4SC075006K4S')},'SCT2H12NZ':dict(skip=dict(diode='The body-diode figure (Fig.22) could not be read curve by curve.')),'SCT3022AL':dict(apart=('cap','rds_t','rds_v'),more=['Fig.16 draws 33 mohm at 25 C and 18 V where the table and Fig.17 give 22 mohm: use the shape of rds_on_vs_temperature with care.'])}
for name in ('UF3C065030K4S','UF3C065040B3'):
    APART[name] = dict(skip=dict(gate='The line of Figure 8 is drawn into the frame of the plot and could not be read.'))
for name,vds,lo,hi in (('UF3SC065007K4S',700.,1.,1e5),('UF3SC120009K4S',1200.,1.,1e5),('UJ4SC075006K4S',800.,1.,1e5),('UJ4SC075009K4S',800.,1.,3e4),('UJ4SC075011K4S',800.,.1,3e4)):
    APART.setdefault(name,{})['figs'] = dict(cap=(r'Figure 13\. ',3,dict(ends=(('linear!',0.,vds),('log!',lo,hi)))))    # labels a line off; the ends read from the page
for name,k in APART.items():
    next(f for f in FAMILIES.values() if name in f['parts'])['parts'][name].update(k)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+')
    a.add_argument('--out',type=Path,default=partlib.ROOT/'mosfet')
    a.add_argument('--show',action='store_true')
    a = a.parse_args(argv)
    bad = 0
    for name in [n for k,f in FAMILIES.items() for n in f['parts'] if a.part==['all'] or n in a.part or k in a.part]:
        try:
            rec = record(name,a.cache,a.show)
            path = a.out/partlib.filename(rec['mpn'])
            problems = partlib.check(modelcheck.state(rec),path)+partlib.missing(rec)
            if problems:
                raise ValueError(problems)
        except (ValueError,StopIteration,KeyError,TypeError,IndexError,AttributeError) as e:
            bad += 1
            print(f'{name}: FAILED {type(e).__name__} {e}',flush=True)
            if a.show:
                import traceback
                traceback.print_exc()
            continue
        partlib.write(path,rec)
        print(rec['summary'],'| gaps',[g['key'] for g in rec['gaps']],'|',{k:len(c['points']) for k,c in rec['curves'].items()},flush=True)
    return 1 if bad else 0


if __name__=='__main__':
    sys.exit(main())
