# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records from declared data-sheet rows, shared by partgen_driver, partgen_loadswitch, partgen_reference and partgen_opto.

A generator holds F = {file: sheet}; file is the path in the cache without .pdf (`ti/ucc27517`, `lcsc/C2960`), with a #name behind it where one sheet covers several series. A sheet:

    maker, family, summary ('{what}' is the part's own text), rows, parts = {MPN: part}
    revision    text printed in the sheet; a TI sheet's is read from page 1
    gaps {key: reason}, seen {key: ({min, typ, max}, condition, place)} (read by eye where the text layer is garbled), notes [], equations {name: (expr, place, check[, set_by of clock_setting])}, figures [...], models [...]
A part: pkg (a name of PACKAGE or PADS) or package (a dict), pins (names in order, '-' for a position left out, or A1=NAME ...), polarity or chips where the class has them, and any of rows, what, gaps, notes, figures, equations, printed

    row      name|page|min/typ/max|factor|condition[|flags]      flags: ~ the numbers stand on lines further apart than NEAR; text;
             peak, valley or average: the kind of a current limit
             or name|page|=label|factor|condition, the three cells printed after this text (a regular expression, ' or ' for its bar) in its row
    curves   {name: curve}: points copied from table rows, method table, each number looked for on the page of its loc; or computed from a row, which `printed` names as a pattern to be found there
    figure   (page, index, (x, y) a point on the curve or None for the only one, name, x name, y name, x factor, y factor, condition, caption[, options])
             a curve drawn in pieces: a list of points, one on each piece, in the order of x
             options are those of figvec.figures (strokes: a curve drawn as many short lines, joined, unless chain=False); swap: the record's x is the figure's y (x factor and y factor are the record's); chain: a curve drawn as short pieces in a row, with the option strokes; ink: only the lines whose colour starts so, as figvec names it; log: the record's x may be read linearly or in its logarithm, enough points are kept for both; low, high: leave out the points below or above this x of the figure; zero: a point beside an axis lies on it; end: the x at which the line is drawn to end, taken where the reading ends within 0.5 % of the axis of it; begin: where the points of log begin, instead of 0.5 % of the axis; same_as: the part whose record holds the same curve and stands for it
             option flip=True: the sheet has the y name on its horizontal axis; the point is given as drawn, x, y and the factors as wanted
             option within=share: keep the points between which library.interpolate, linear in x or in its logarithm, stays within this share of the value
    web      {'file': a distributor's saved product page beside the sheet, 'params': {key: (name of the parameter there, its text, {min, typ, max}, condition)}}: what a part number fixes and the sheet leaves open
    image    True for a sheet without a text layer: revision and part number are not looked for, all facts stand in seen and web
    model    (TI literature number, title, what could be read)

Each number must be printed on the page named, and the numbers of one row within NEAR successive lines of it, in the order given
when they share a line; zeros at the end may be left out. --show prints the lines found, to be read against the row's meaning: the check cannot tell a wrong row.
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
from partgen_fet import declared,digits,page_count,sig,text
from partgen_ti_switcher import DS,PACKAGE,STOCK,ZIP,column,dual,library,model_params,quad  # noqa: F401

NEAR = 4
GAP = .04          # of the frame, between two drawn pieces of one curve, as in figcurves.chains
EDGE = .01         # of the frame: the drawing of a line that leaves it may stop this far short of its edge
SAID = set()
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
 'DWV':('DWV0008A','SOIC-8 wide (DWV0008A)',[7.5,5.85,2.8],dual(8,10.9,1.27,1.8,.6),'1.8 0.6 1.27 10.9'),
 'DWY':('DWY0006A','SOIC-6 wide (DWY0006A)',[7.5,4.68,3.55],dual(6,10.75,1.27,1.905,.76),'1.905 0.76 1.27 10.75'),
 'D14':('D0014A','SOIC-14 (D0014A)',[8.65,3.9,1.75],dual(14,5.4,1.27,1.55,.6),'1.55 0.6 1.27 5.4'),
}


def number(v):
    """Pattern of a number of a row as a page prints it, standing alone or after a line of dots. Zeros at the end may be left out of the row (12 for
    12.0 or 12.00). digits says which commas are allowed; with its zeros too, three digits after a comma are thousands: 1.2 is not found in 1,200."""
    v = v.lstrip('-')
    if ',' in v:
        form = digits(v)
    elif not re.fullmatch(r'\d*\.?\d*',v):                                       # a range, 0.4-0.5: as it stands
        form = digits(v)
    elif '.' in v:
        whole,part = v.split('.')
        form = whole+(r'[.,]' if whole in ('','0') else r'(?:\.|,(?!\d{3}(?!\d)))')+part+'0*'
    else:
        form = digits(v)+r'(?:\.0+)?'
    return rf'(?:(?<![\d.])|(?<=\.\.)){form}(?!\d|\.\d)'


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


def as_printed(page,v):
    """The value of a row with the zeros at its end that the page prints. Its point and digits stay those of the row."""
    m = re.fullmatch(r'-?\d*\.?\d+',v) and re.search(number(v),page)
    zeros = re.search(r'0*$' if '.' in v else r'(\.0+)?$',m[0][len(v.lstrip('-')):] if '.' in v else m[0])[0] if m else ''
    return v+zeros


def rows(pdf,table,show=False,ratings=()):
    """ratings: the keys, without the prefix of a chip, whose page and value belong to the table of ratings."""
    out = {}
    for line in filter(None,table.splitlines()):
        base,flags = line.split('|')[:5],'|'.join(line.split('|')[5:])
        if base[2].startswith('='):
            base[2] = cells(text(pdf,int(base[1])),base[2][1:])
        base[2] = '/'.join((base[2]+'//').split('/')[:3])
        shown = '/'.join(as_printed(text(pdf,int(base[1])),v) for v in base[2].split('/'))
        out.update(declared(pdf,'|'.join([*base[:2],shown,*base[3:]])))
        key,page = base[:2]
        if 'abs_max' in key and 'max' not in out[key]:
            raise ValueError(f'{key}: an absolute maximum stands in the column max')
        hit = found(text(pdf,int(page)),[v for v in base[2].replace('±','').split('/') if v])
        if not hit and '~' not in flags:
            raise ValueError(f'{key}: {base[2]} does not stand together on p. {page}')
        if show:
            print(f'{key:28}{base[2]:18}x{base[3]:6} {base[4][:40]:42}<',re.sub(r'\s+',' ',hit[1])[:150] if hit else 'APART')
        p = out[key]
        p['loc'] = f'p. {page} '+('thermal characteristics' if key.startswith('theta') else 'ratings' if 'abs_max' in key or key in ratings or key.partition('_')[2] in ratings else 'electrical characteristics')
        if 'text' in flags:
            p.update(method='text',loc=f'p. {page} text')
        kind = re.search('peak|valley|average',flags)
        if kind:
            p['type'] = kind[0]
    return out


def dense(q,g,step=.02):
    """More points on the long straight strokes of a figure with a log axis: straight on paper is not straight in its numbers."""
    fx,fy = figcurves.unit(g)
    out = q[:1]
    for (a,b),(c,d) in zip(q,q[1:]):
        n = int(((fx(c)-fx(a))**2+(fy(d)-fy(b))**2)**.5/step) if 'log' in (g['x'],g['y']) else 0
        between = lambda kind,u,v,k:u*(v/u)**k if kind=='log' else u+(v-u)*k
        out += [(between(g['x'],a,c,i/(n+1)),between(g['y'],b,d,i/(n+1))) for i in range(1,n+1)]+[(c,d)]
    return out


def beside(p,q):
    """Distance of the point p from the line q, both in fractions of the frame."""
    best = 9.
    for (a,b),(c,d) in zip(q,q[1:]):
        n = (c-a)**2+(d-b)**2
        k = min(max(((p[0]-a)*(c-a)+(p[1]-b)*(d-b))/n,0),1) if n else 0
        best = min(best,((a+k*(c-a)-p[0])**2+(b+k*(d-b)-p[1])**2)**.5)
    return best


def leaves(q):
    """The edge (0 bottom, 1 top) that the line q, in fractions of the frame, crosses at its last point or would within EDGE of it if it went on
    in the same direction; None for a line that ends inside the frame."""
    (x,y) = q[-1]
    if not 0<y<1:
        return int(y>=1)
    a,b = next((p for p in q[::-1] if ((p[0]-x)**2+(p[1]-y)**2)**.5>=EDGE),q[0])
    edge = int(y>b)
    way = ((x-a)**2+(y-b)**2)**.5
    return edge if y!=b and abs(edge-y)*way/abs(y-b)<=EDGE else None


def pieces(g,points,key):
    """The line drawn in pieces, one through each point, from left to right. Where it runs straight up, x advances by 0.1 % (figcurves keeps
    only one point there). Parts outside the frame are held at its edge. Two pieces that do not meet are refused, not bridged, unless the line
    left the frame between them and came back over the same edge: the figure shows nothing there. Returns the line as runs of points without such a
    break. A break also is where one piece reaches the top of the frame and goes on further right. figvec leaves out straight strokes of two points unless `strokes` asks for them.
    What no rule can know, a first or last piece that is not named, is printed: the range covered, and whether a drawn piece goes on from its end."""
    fx,fy = figcurves.unit(g)
    x0,x1,y0,y1 = g['limits']
    # in fractions of the frame, not clipped: a line that leaves the frame lies beyond 0 or 1. A log axis has no place for 0
    paper = lambda q:[(fx(max(x,x0) if g['x']=='log' else x),fy(max(y,y0) if g['y']=='log' else y)) for x,y in q]
    held = lambda q:[(min(max(a,0),1),min(max(b,0),1)) for a,b in q]
    out,runs,used,line = [],[0],[],[]                                # line: the pieces so far on paper
    for at in points:
        p = fx(at[0]),fy(at[1])
        t = min(g['traces'],key=lambda t:beside(p,paper(t['points'])))
        if beside(p,paper(t['points']))>.01:
            raise ValueError(f'{key}: no piece through {at}')
        q = t['points'] if t['points'][0][0]<t['points'][-1][0] else t['points'][::-1]
        q = dense(q,g) if len(q)==2 else q
        new,around = paper(q),False
        if out:
            a,b = held(line)[-1],held(new)[0]
            apart = ((b[0]-a[0])**2+(b[1]-a[1])**2)**.5 if b[0]>=a[0] else min(beside(b,held(line)),beside(a,held(new)))
            around = b[0]>=a[0] and leaves(line) is not None and leaves(line)==leaves(new[::-1])
            if apart>GAP and not around:
                raise ValueError(f'{key}: no piece named between {out[-1][0]:.4g} and {q[0][0]:.4g}: the figure shows no line there')
            if held(new)[-1][0]<a[0]-.004:
                raise ValueError(f'{key}: the piece through {at} ends left of the one before it')
        used,line = used+[t],line+new
        for n,(x,y) in enumerate(q):
            x,y = min(max(x,x0),x1),min(max(y,y0),y1)
            y = 0. if g['y']!='log' and abs(y)<1e-3*(y1-y0) else y
            if out and x<=out[-1][0]:
                if x<out[-1][0]*.9 or abs(fy(y)-fy(out[-1][1]))<.004:
                    continue
                x = out[-1][0]*1.001
            if out and fx(x)-fx(out[-1][0])>.02 and (around if n==0 else min(fy(y),fy(out[-1][1]))>.988):
                runs.append(len(out))
            out.append((x,y))
    more = []
    for t in g['traces']:
        if any(t is u for u in used) or not any(all(t.get(k)==u.get(k) for k in ('width','colour')) for u in used):
            continue
        q = sorted(paper(t['points']))
        more += [f'left to {min(t["points"])[0]:.4g}']*(beside(line[0],q[-2:])<GAP/2 and q[0][0]<line[0][0]-GAP/2)
        more += [f'right to {max(t["points"])[0]:.4g}']*(beside(line[-1],q[:2])<GAP/2 and q[-1][0]>line[-1][0]+GAP/2)
    says = f'{key}: {len(points)} pieces cover x {out[0][0]:.4g} to {out[-1][0]:.4g} of a frame {x0:.4g} to {x1:.4g}'+''.join(f'; A DRAWN PIECE GOES ON {m}' for m in more)
    if says not in SAID:                                         # a figure of a family is read for each of its parts
        SAID.add(says)
        print(says)
    return [out[a:b] for a,b in zip(runs,runs[1:]+[len(out)])]


def curve(pdf,f):
    page,index,at,key,x,y,sx,sy,cond,title,*opt = f
    opt = dict(opt[0]) if opt else {}
    swap,low,high,zero,end = opt.pop('swap',False),opt.pop('low',None),opt.pop('high',None),opt.pop('zero',False),opt.pop('end',None)
    flip,within,same = opt.pop('flip',False),opt.pop('within',None),opt.pop('same_as',None)
    both,joined,begin,ink = opt.pop('log',False),opt.pop('chain','dashes' if opt.get('strokes') else False),opt.pop('begin',None),opt.pop('ink',None)
    g = figvec.figures(str(pdf),page,**opt)[index]
    if ink:
        g['traces'] = [t for t in g['traces'] if t['colour'].startswith(ink)]
    if isinstance(at,list):
        runs = pieces(g,at,f'{Path(pdf).stem} p. {page} {key}')
    else:
        _,fy = figcurves.unit(g)
        near,lines = [],figcurves.chains(g,lap=.03) if joined=='dashes' else figcurves.chains(g,span=.15) if joined else figcurves.curves(g)
        if at is None:
            if len(lines)!=1:
                raise ValueError(f'{key}: p. {page} figure {index} "{g["title"][:50]}": {len(lines)} curves, name a point of the one meant')
            at = lines[0][0]
        for c in lines:
            v = figcurves.value(c,at[0])
            if v is not None and (g['y']!='log' or v>0):
                near.append((abs(fy(v)-fy(at[1])),c))
        near.sort(key=lambda n:n[0])
        if not near or near[0][0]>.02 or len(near)>1 and near[1][0]<1.5*near[0][0]:
            raise ValueError(f'{key}: p. {page} figure {index} "{g["title"][:50]}": no single curve through {at}: {[round(n[0],3) for n in near]}')
        runs = [near[0][1]]
    if len(runs)>1 and (flip or swap):
        raise ValueError(f'{key}: the line leaves the frame, and is read with its axes exchanged')
    other = 0 if swap else 1                                     # the axis the record reads off
    share = lambda v:within*abs(v)
    def few(run):
        run = figcurves.dense(run,g)
        if flip or swap:
            run = sorted((b,a) for a,b in run)
        run = (figcurves.either if run[0][0]>0 else figcurves.chords)(run,share)
        return [(a,b) for b,a in run] if flip or swap else run
    def linear_and_log(run):
        a,b = g['limits'][2*other:2*other+2]
        tol,start = figcurves.accuracy(g)[other],.005*g['limits'][3 if swap else 1] if begin is None else begin
        q = sorted((p[1-other],p[other]) for p in figcurves.dense(run,g) if p[1-other]>=start)
        q = [p for i,p in enumerate(q) if i==0 or p[0]>q[i-1][0]]
        return [(p[1],p[0]) if swap else p for p in figcurves.either(q,lambda v:tol*abs(b-a))],tol
    if within:
        parts = [few(r) for r in runs]
        kept = f'straight lines between the points, x linear or logarithmic, stay within {within:.1%} of the value'
    else:
        parts,tols = zip(*[linear_and_log(r) if both else figcurves.thin(r,g) for r in runs])
        kept = f"thinned to within {max(tols):.1%} of the frame {'width' if both and swap else 'height'}"
    _,fy = figcurves.unit(g)
    breaks = [(a[-1][0],b[0][0],'above' if fy(a[-1][1])>.5 else 'below') for a,b in zip(parts,parts[1:])]
    pts = [q for r in parts for q in r]
    if flip:
        pts = sorted((b,a) for a,b in pts)
    if swap:
        pts = sorted((b,a) for a,b in pts if a>0 and b>0)
    if zero:                                                     # a line that starts on an axis starts at 0, not a drawing error beside it
        pts = [tuple(0. if abs(v)<2e-3*abs(b-a) else v for v,a,b in zip(p,g['limits'][::2],g['limits'][1::2])) for p in pts]
    if low is not None:
        pts = [p for p in pts if p[0]>=low]
    if high is not None:
        pts = [p for p in pts if p[0]<=high]
    if end is not None and pts:                                  # the printed end of a line, where the reading ends within its error of it
        a,b = g['limits'][2 if swap else 0:][:2]
        if abs(pts[-1][0]-end)>.005*abs(b-a):
            raise ValueError(f'{key}: p. {page} figure {index}: the line ends at {pts[-1][0]:.4g}, not at {end:g}')
        pts = [p for p in pts[:-1] if p[0]<end]+[(end,pts[-1][1])]
    if sx<0:                                                     # a magnitude of negative numbers rises the other way
        pts = pts[::-1]
    pts = [[sig(a*sx,4)+0.,sig(b*sy,4)+0.] for a,b in pts]
    pts = [p for i,p in enumerate(pts) if i==0 or p[0]>pts[i-1][0]]
    undrawn = [(*sorted(sig(v*sx,4)+0. for v in (a,b)),way) for a,b,way in breaks]
    undrawn = sorted(u for u in undrawn if pts[0][0]<=u[0] and u[1]<=pts[-1][0])
    edge = lambda way:sig(g['limits'][3 if way=='above' else 2]*sy,3)
    gone = dict(undrawn=[[a,b] for a,b,_ in undrawn],
                note='; '.join(f"between {a:g} and {b:g} {x.split('_')[-1]} the line is {way} the frame ({edge(way):g} {y.split('_')[-1]})" for a,b,way in undrawn)) if undrawn else {}
    return key,dict(x=x,y=y,points=pts,cond=cond,method='digitized',src='ds',loc=f'p. {page} {title}',**gone,
                    uncertainty=f'read from the vector drawing through its grid, {kept}; reading error about 0.5 % of full scale'
                    +(f", and the axis labels stand up to {g['residual']:.1%} of the frame off its grid" if swap and g['residual']>figvec.FIT_TOL else ''),
                    **({'same_as':same} if same else {}))


def ti_package(pdf,pages,name):
    drawing,label,body,lands,numbers = PADS.get(name) or PACKAGE[name]
    page = next((i for i in range(len(pages),0,-1) if re.search(drawing,pages[i-1]) and 'BOARD LAYOUT' in pages[i-1]),None)
    if page is None:
        raise ValueError(f'no land drawing {drawing}')
    for n in numbers.split():
        if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)|(?<!\d){re.escape(n.lstrip("0") if n.startswith("0.") else n)}(?!\d|\.\d)',pages[page-1]):
            raise ValueError(f'{n} is not on the land drawing, p. {page}')
    return dict(name=label,body_mm=body,lands_mm=lands,loc=f'p. {page} {drawing} land pattern')


def listed(page,key,name,words):
    """Raise unless a product page lists the parameter `name` with the text `words` and with no other: such a page prints values of other parts too."""
    values = set(re.findall(rf'"name":"{re.escape(name)}","value":"([^"]*)"',page))
    if values!={words}:
        raise ValueError(f'{key}: the product page gives {sorted(values)} for {name}, not {words}')


def record(kind,F,mpn,cache,show=False):
    file,f = next((k,v) for k,v in F.items() if mpn in v['parts'])
    q = f['parts'][mpn]
    file = file.split('#')[0]
    pdf = cache/(file+'.pdf')
    ti = file.startswith('ti/')
    pages = [text(pdf,i) for i in range(1,page_count(pdf)+1)]
    flat = [re.sub(r'[\s\x02]+',' ',p) for p in pages]                # some sheets print a control character for a space
    if 'revision' in f:
        rev = f['revision']
        if not f.get('undated') and not f.get('image') and not any(re.sub('[−–‐‑]','-',rev) in p for p in flat):
            raise ValueError(f'revision {rev} is not printed')
    else:
        rev = re.search(r'\b(S[A-Z]{2}\w{4,7}) ?- ?([A-Z]+ \d{4})(?: ?- ?REVISED ([A-Z]+ \d{4}))?',flat[0])[0]
    printed = q.get('printed',mpn)
    if not f.get('image') and not any(printed in p for p in flat):
        raise ValueError(f'{printed} is not in the data sheet')
    table = {l.split('|')[0]:l for l in (f['rows']+'\n'+q.get('rows','')).splitlines() if l}
    P = rows(pdf,'\n'.join(l for l in table.values() if l.split('|')[2]),show,f.get('ratings',()))
    for k,(v,cond,loc) in {**f.get('calc',{}),**q.get('calc',{})}.items():
        P[k] = dict(v,cond=cond,src='ds',loc=loc,method=v.get('method','computed'))
    for k,(v,cond,loc) in {**f.get('seen',{}),**q.get('seen',{})}.items():
        P[k] = dict(**v,cond=cond,src='ds',loc=loc+', read from the rendered page, '+('which is an image' if f.get('image') else 'its text layer is garbled'),method='table')
    order = partlib.REQUIRED[kind]
    C = dict(curve(pdf,x) for x in [*f.get('figures',[]),*q.get('figures',[])])
    C.update({k:dict(v,src='ds') for k,v in {**f.get('curves',{}),**q.get('curves',{})}.items()})
    for k,v in C.items():
        first,last = re.search(r'pp?\. (\d+)(?:-(\d+))?',v['loc']).groups()            # a table may run over pages, pp. 9-12
        page = '\n'.join(pages[int(first)-1:int(last or first)])
        if 'printed' in v and not re.search(v.pop('printed'),page):
            raise ValueError(f'{k}: its row is not printed, {v["loc"]}')
        if v['method']=='table' and (lost := [n for x in v['points'] for n in x if not re.search(number(f'{n:.10g}')+rf'|(?<![\d.]){abs(n):.10g}{"" if n%1 else "[.]"}0+(?!\d)',page.replace(',',''))]):
            raise ValueError(f'{k}: {lost} not printed, {v["loc"]}')
    date = lambda p:datetime.date.fromtimestamp(p.stat().st_mtime).isoformat()
    source = lambda i,kind,url,r,p,**k:dict(id=i,kind=kind,url=url,revision=r,retrieved=date(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),**k)
    if ti:
        url = DS.format(file.split('/')[1])
    else:
        url = pdf.with_suffix('.url') if pdf.with_suffix('.url').exists() else Path(str(pdf)+'.url')
        url = url.read_text().split()[0].replace('http://','https://')
    S = [source('ds','datasheet',url,rev,pdf,**(dict(note=f"copy of the maker's sheet kept by LCSC under {file.split('/')[1]}") if file.startswith('lcsc/') else {}))]
    if web := q.get('web'):
        path = cache/web['file']
        page = path.read_text(errors='replace')
        if f'"{mpn}"' not in page:
            raise ValueError(f'{path.name} is the page of another part')
        S.append(source('web','web',path.with_suffix('.html.url').read_text().split()[0],'undated',path,note="parameters on the distributor's product page"))
        for k,(name,words,v,cond) in web['params'].items():
            listed(page,k,name,words)
            P[k] = dict(**v,cond=cond,src='web',loc=f'product page, {name}: {words}',method='table')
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
    if f.get('turn'):                                           # the longer side first
        package['body_mm'] = [*sorted(package['body_mm'][:2],reverse=True),package['body_mm'][2]]
    for n in package.pop('numbers','').split():
        if not re.search(number(n),pages[int(re.search(r'p\. (\d+)',package['loc'])[1])-1]):
            raise ValueError(f'land pattern: {n} is not printed ({package["loc"]})')
    pins = dict(x.split('=') for x in names) if '=' in names[0] else {str(i+1):x for i,x in enumerate(names) if x!='-'}
    if 'pad' in f:                                              # the net of the exposed pad, where the pins only call it one
        pins = {k:f['pad'] if v in ('EP','PAD') else v for k,v in pins.items()}
    if len(names)+1==len(package.get('lands_mm',[])):
        pins[str(package['lands_mm'][-1][0])] = q.get('pad',f.get('pad','thermal pad'))
    elif 'lands_mm' not in package and '=' not in names[0] and (pad := q.get('pad',f.get('pad'))):    # an exposed pad without a published land
        pins[str(len(names)+1)] = pad
    package = dict({k:v for k,v in package.items() if k!='loc'},pins=pins,src='ds',loc=package['loc'])
    if 'lands_mm' not in package:
        why['package.lands_mm'] = package.pop('nolands','the data sheet gives no land pattern')
    E = {k:dict(expr=e,src='ds',loc=l,method='text',check=c,**({'set_by':by[0]} if by else {})) for k,(e,l,c,*by) in {**f.get('equations',{}),**q.get('equations',{})}.items()}
    if not M:
        why.setdefault('spice_model',"No SPICE model was looked up: the data sheet names none." if not ti else 'No SPICE model was read for this record.')
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':kind},**({'polarity':q.get('polarity',f.get('polarity'))} if q.get('polarity',f.get('polarity')) else {}),**({'chips':q.get('chips',f.get('chips'))} if q.get('chips',f.get('chips')) else {}),status='research record',
               summary=f"{mpn}: {f['summary'].format(what=q.get('what',''))}, {package['name']}.",family=q.get('family',f['family']),control=f.get('control'),
               variants=[dict(mpn=m,note='this record' if m==mpn else 'own record') for m in f['parts']]+[dict(mpn=m,note=n) for m,n in q.get('variants',[])],
               outputs=q.get('outputs',f.get('outputs')),sources=S,package=package,params=P,curves=C,equations=E,models=M,notes=f.get('notes',[])+q.get('notes',[]))
    # outputs: what a supervisor's output pins do, [{pin, stage, active}]; an empty field is dropped below
    if 'ambiguities' in f or 'ambiguities' in q:
        rec['ambiguities'] = [dict(kind=k,keys=keys.split(),says=s,used=u) for k,keys,s,u in f.get('ambiguities',[])+q.get('ambiguities',[])]
    rec = json.loads(json.dumps({k:v for k,v in rec.items() if v}))
    for k,held,reason in (('tj_max_C','tj_abs_max_C','The data sheet gives only the absolute maximum, tj_abs_max_C.'),
                          ('current_limit_A','current_short_A','The data sheet gives only the current into a short, current_short_A.')):
        if held in P and k in partlib.missing(rec):
            why.setdefault(k,reason)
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


def share(f):
    """same_as for the figures that several parts of the sheet f hold: the first part by name stands for them, and one figure counts once."""
    one,own = {},{}
    for m,q in sorted(f['parts'].items()):
        own[m] = []
        for x in f.get('figures',[])+q.get('figures',[]):
            head = one.setdefault(str(x),m)
            opt = [x[-1]] if isinstance(x[-1],dict) else []
            own[m].append(x if head==m else (*x[:len(x)-len(opt)],dict(*opt,same_as=head)))
    f.pop('figures',None)
    for m,q in f['parts'].items():
        q['figures'] = own[m]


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
