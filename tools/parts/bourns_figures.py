# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""L against current and temperature rise against current of Bourns inductor sheets: one small panel per value (blue L on the left axis, red temperature
rise on the right axis), or one panel for a group of values with the value codes printed at the ends of the curves.

The panels are vector paths. Their labels run evenly from 0 to the last value, 0 and the last value standing on the frame's edges. The grid lines
between are drawn unevenly (up to about 1 % of the axis off), so the edges carry the scale; the largest distance of a label's grid line from it is kept as
the uncertainty of the axis, and a panel above GRID is refused.
"""
import math
import re
import subprocess

import numpy as np

import figpanels
import figvec

GRID = 0.013         # largest distance, fraction of the axis, between a label's grid line and the scale between the frame's edges
LABEL = 0.05         # largest distance of a printed label from its place (labels at the ends of an axis are moved inwards or outwards)
LEVEL = 0.16         # largest difference between a curve's 0 A value and the nominal inductance


def even_axis(labels,grid,lo,hi):
    """(last value, largest residual, misprint or '') of an axis that runs evenly from 0 at lo to the last label at hi (lo > hi for a vertical axis).
    One or two labels off an otherwise even row of six are taken as misprints and reported."""
    row = []
    for p,t in sorted(labels,key=lambda l:(l[0]-lo)/(hi-lo)):
        if figpanels.NUM.fullmatch(t):
            q = ((p-lo)/(hi-lo),float(t.replace(',','.')))
            if row and row[-1][1]==q[1]==0:           # the 0 of the other axis stands beside it
                row[-1] = min(row[-1],q,key=lambda r:abs(r[0]))
            else:
                row.append(q)
    n = len(row)-1
    if n<2 or row[0][1]!=0:
        raise ValueError(f'axis labels {[v for _,v in row]}')
    tops = {row[-1][1],round(row[-2][1]/(n-1)*n,6)}
    odd = lambda top:[(v,i*top/n) for i,(_,v) in enumerate(row) if abs(v-i*top/n)>max(.0051 if top<=1.5 else .006,.0051*top)]
    top = min(sorted(tops,key=lambda t:t!=row[-1][1]),key=lambda t:len(odd(t)))
    if odd(top) and (n<5 or len(odd(top))>2):
        raise ValueError(f'axis labels not even: {[v for _,v in row]}')
    said = ', '.join(f'{v:g} for {w:g}' for v,w in odd(top))
    got = {i*top/n:p for i,(p,_) in enumerate(row)}
    values = sorted(got)
    off = max(abs(got[v]-v/top) for v in values)
    if off>LABEL+.03:
        raise ValueError(f'label {off:.1%} of the axis from its place')
    res = 0. if grid is None else max(min(abs((g-lo)/(hi-lo)-v/top) for g in grid) for v in values)
    if res>GRID:
        raise ValueError(f'grid line {res:.1%} of the axis from its label')
    return top,(off if grid is None else res),said


def _colour(c):
    v = [float(x) for x in re.findall(r'[\d.]+(?=%)',c)]
    if len(v)!=3 or max(v)<15:
        return 'black'
    return 'red' if v[0]>v[2]+25 else 'blue' if v[2]>v[0]+25 else 'other'


def _curve(strokes,frame,xtop,ytop):
    x0,y0,x1,y1 = frame
    best = max(figpanels.joined(strokes),key=lambda c:c[-1][0]-c[0][0])
    out = []
    for x,y in best:
        q = (max(0.,(x-x0)/(x1-x0)*xtop),(y1-y)/(y1-y0)*ytop)
        if not out or q[0]>out[-1][0]:
            out.append(q)
    return out


def thin(points,xtop,ytop,tol=.0015):
    """Douglas-Peucker in fractions of the axes."""
    def go(a,b):
        (xa,ya),(xb,yb) = points[a],points[b]
        far,at = 0,None
        for i in range(a+1,b):
            x,y = points[i]
            d = abs(y-(ya+(yb-ya)*(x-xa)/(xb-xa)))/ytop
            if d>far:
                far,at = d,i
        return [a,b] if far<=tol else go(a,at)[:-1]+go(at,b)
    return [points[i] for i in go(0,len(points)-1)]


def read(pdf,series,nominal,pages=None):
    """{code: dict(L=points, T=points or None, xtop, ytop, ttop, xres, yres, tres, loc)} and a list of what could not be read. nominal {code: uH}."""
    out,bad = {},[]
    count = int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],check=True,capture_output=True,text=True).stdout)[1])
    for page in pages or range(2,count+1):
        words = figvec._words(str(pdf),page)
        found_panels = figpanels.panels(pdf,page)
        if not any(p['curves'] for p in found_panels):
            found_panels = figpanels.panels(pdf,page,ribbons=True)
        for p in found_panels:
            x0,y0,x1,y1 = f = p['frame']
            names = [w for w in p['above'].split() if w.startswith(series+'-')]
            if not names or not p['curves']:
                continue
            title = ' ~ '.join(names)
            try:
                xtop,xres,xsaid = even_axis(p['below'],p['vs'],x0,x1)
                ytop,yres,ysaid = even_axis(p['left'],p['hs'],y1,y0)
                by = {}
                for c,_,l in p['curves']:
                    if max(q[0] for q in l)-min(q[0] for q in l)>.3*(x1-x0):
                        by.setdefault(_colour(c),[]).append(l)
                common = dict(page=page,title=title,xtop=xtop,ytop=ytop,xres=xres,yres=yres,T=None,said=[(a,t) for a,t in (('current',xsaid),('inductance',ysaid)) if t])
                if len(names)==1:
                    code = names[0].split('-',1)[1]
                    found = [(code,dict(common,L=_curve(by['blue'],f,xtop,ytop)))]
                    if 'red' in by:
                        right = [(y,t) for x,y,t,l,_ in words if x1-1<l<x1+14 and y0-6<y<y1+2.5]
                        try:
                            ttop,tres,tsaid = even_axis(right,None,y1,y0)
                            found[0][1].update(T=_curve(by['red'],f,xtop,ttop),ttop=ttop,tres=tres,tsaid=tsaid)
                        except ValueError as e:
                            bad.append(f'p. {page} {title}: temperature axis: {e}')
                else:
                    ends = [n.split('-',1)[1] for n in names]
                    codes = list(nominal)
                    group = [c for c in codes[codes.index(ends[0]):codes.index(ends[1])+1]]
                    inside = [w[2] for w in p['words']]
                    group = sorted((c for c in group if c in inside),key=nominal.get)
                    curves = sorted((_curve([l],f,xtop,ytop) for _,_,l in p['curves'] if max(q[0] for q in l)-min(q[0] for q in l)>.2*(x1-x0)),key=lambda c:c[0][1])
                    if len(group)!=len(curves):
                        raise ValueError(f'{len(curves)} curves for {group}')
                    found = []
                    for c,l in zip(group,curves):
                        # the label printed nearest to the end of the curve must be its own
                        ex,ey = x0+l[-1][0]/xtop*(x1-x0),y1-l[-1][1]/ytop*(y1-y0)
                        near = sorted((((w[0]-ex)**2+(4*(w[1]-ey))**2)**.5,w[2]) for w in p['words'] if w[2] in group)
                        found.append((c,dict(common,L=l,label=[t for _,t in near[:2]])))
                for code,c in found:
                    if code not in nominal:
                        raise ValueError(f'{code} is not in the table')
                    if abs(c['L'][0][1]/nominal[code]-1)>LEVEL:
                        bad.append(f"p. {page} {code}: curve starts at {c['L'][0][1]:.4g} µH, nominal {nominal[code]:g}")
                        continue
                    if c['L'][0][0]>.02*xtop:
                        bad.append(f"p. {page} {code}: curve starts at {c['L'][0][0]:.3g} A"); continue
                    if code in out:
                        bad.append(f'p. {page} {code}: second panel'); continue
                    c['L'][0] = (0.,c['L'][0][1])
                    out[code] = c
            except (ValueError,KeyError) as e:
                bad.append(f'p. {page} {title}: {e!r}')
    return out,bad


def _at(points,x):
    return next((b+(d-b)*(x-a)/(c-a) for (a,b),(c,d) in zip(points,points[1:]) if a<=x<=c),None)


def _down(points,part):
    want = points[0][1]*(1-part)
    return next((a+(c-a)*(b-want)/(b-d) for (a,b),(c,d) in zip(points,points[1:]) if b>=want>d),None)


def _sig(x,n=4):
    return float(f'{x:.{n}g}')


def attach_rise(rec,fig,irms,where=''):
    """Put the temperature-rise curve of one part into its record, and say so in its gap; returns the ambiguities it raises."""
    T,amb,C = fig['T'],[],rec['curves']
    pts = [(0.,0.)]+[(x,max(0.,y)) for x,y in T if x>.01*fig['xtop']]
    at = _at(pts,irms)
    tn = f'Curve ends at {pts[-1][0]:.4g} A, {pts[-1][1]:.3g} °C. The 0 A point is definitional.'
    if at is not None:
        tn += f" At the table's Irms ({irms:g} A for 40 °C) the curve shows {at:.3g} °C."
        if abs(at-40)>5:
            amb.append(dict(kind='figure',keys=['irms_A','temperature_rise_vs_current'],says=f"At the table's Irms ({irms:g} A, defined at 40 °C rise) the plotted temperature rise is {at:.3g} °C; the sheet states no test board for either.",
                            used='both, as printed: params hold the table, curves the figure. Neither is corrected.'))
    if fig.get('tsaid'):
        amb.append(dict(kind='figure',keys=['temperature_rise_vs_current'],says=f"The temperature axis of the panel prints {fig['tsaid']}: the other labels run evenly.",used='the even axis; the label is taken as a misprint'))
    few = [[_sig(x),_sig(y,3)] for x,y in thin(pts,fig['xtop'],fig['ttop'],.003)]
    limit_T = lambda y:max(fig.get('tres',0),.0075)*fig['ttop']
    few = figpanels.fill(few,pts,limit_T,lambda x,y:[_sig(x),_sig(y,3)])
    figpanels.refuse_far(few,pts,limit_T,f"{rec['mpn']} temperature_rise_vs_current")
    C['temperature_rise_vs_current'] = dict(x='current_A',y='temperature_rise_K',points=few,
        cond='DC; ambient and test board not stated',src='ds',loc=fig.get('where_T') or where.replace('blue curve (left axis)','red curve (right axis)'),method='digitized',
        uncertainty=fig.get('unc_T') or f"±{_sig(max(fig['tres'],.01)*fig['ttop'],2):g} °C and ±{_sig(max(fig['xres'],.004)*fig['xtop'],2):g} A: vector path, right axis taken evenly between the frame edges",note=tn)
    for g in rec['gaps']:
        if g['key']=='irms_20K_rise_A':
            g['reason'] = 'Only the 40 °C-rise Irms is tabulated; the plotted temperature rise is in curves.temperature_rise_vs_current.'
    return amb


def attach(rec,fig,isat,drop,irms):
    """Put the curves of one part (an entry of read()) into its record: curves, what they say against the table, gaps and texts."""
    L,T = fig['L'],fig['T']
    top,(iend,lend) = L[0][1],L[-1]
    nominal = rec['params']['inductance_uH']['typ']
    single = ' ~ ' not in fig['title']
    where = f"p. {fig['page']}, panel {fig['title']}, "+(('blue curve (left axis)' if T else 'its curve') if single else f"curve {rec['mpn'].split('-',1)[1]} (told apart by its level among the curves of the panel and the label at its end)")
    where = fig.get('where',where)
    scale = 'vector path, axis running evenly between the frame edges; the grid lines between are drawn up to {} of the axis off, which is the accuracy taken'
    points = [[_sig(x),_sig(y)] for x,y in thin(L,fig['xtop'],fig['ytop'])]
    limit = lambda y:fig.get('half') or max(fig['yres'],.004)*fig['ytop']
    points = figpanels.fill(points,L,limit,lambda x,y:[_sig(x),_sig(y)])
    figpanels.refuse_far(points,L,limit,f"{rec['mpn']} inductance_vs_current")
    ten = [(p,_down(L,p/100)) for p in (10,20,30)]
    note = f"Curve ends at {iend:.4g} A, {lend:.4g} µH ({1-lend/top:.1%} below its own 0 A value of {top:.4g} µH, which is {top/nominal-1:+.1%} from nominal)."
    note += ''.join(f' {p} % below at {i:.3g} A.' for p,i in ten if i)
    known = min(isat,iend) if isat<=iend*1.012 else None
    here = 1-_at(L,known)/top if known else None
    amb = []
    if here is not None:
        note += f" At the table's Isat ({isat:g} A for {drop} %) the curve is {here:.1%} down."
        if abs(here-drop/100)>.03:
            amb.append(dict(kind='figure',keys=['isat_A','inductance_vs_current'],says=f"At the table's Isat ({isat:g} A, defined at {drop} % drop) the plotted curve is only {here:.1%} below its own 0 A value."
                            if here<drop/100 else f"At the table's Isat ({isat:g} A, defined at {drop} % drop) the plotted curve is already {here:.1%} below its own 0 A value.",
                            used='both, as printed: params hold the table, curves the figure. Neither is corrected.'))
    else:
        note += f" The table's Isat ({isat:g} A for {drop} %) is beyond the end of the curve."
    if fig['said']:
        amb.append(dict(kind='figure',keys=['inductance_vs_current'],says='; '.join(f'the {a} axis of the panel prints {t}' for a,t in fig['said'])+': the other labels and the grid run evenly.',
                        used='the even axis; the label is taken as a misprint'))
    C = rec['curves']
    C['inductance_vs_current'] = dict(x='current_A',y='inductance_uH',points=points,cond='DC bias, typical curve; temperature of the figure not stated',src='ds',loc=where,method='digitized',
        uncertainty=fig.get('unc') or f"±{_sig(max(fig['yres'],.004)*fig['ytop'],2):g} µH and ±{_sig(max(fig['xres'],.004)*fig['xtop'],2):g} A: "+scale.format(f"{max(fig['xres'],fig['yres']):.1%}"),note=note)
    closed = {'inductance_vs_current'}
    if T:
        amb += attach_rise(rec,fig,irms,where)
    rec['gaps'] = [g for g in rec['gaps'] if g['key'] not in closed]
    if amb:
        rec['ambiguities'] = rec.get('ambiguities',[])+amb
    rec['summary'] = rec['summary'].replace('; table values only.','; L against current '+('and temperature rise ' if T else '')+'from the sheet\'s figure.')
    rec['notes'] = [n for n in rec['notes'] if not n.startswith('Table values only')]+[fig.get('note') or 'The plotted curves are smoothed typical curves (one to three Bezier pieces each): do not extrapolate past their ends.']


def core_loss(pdf,page=2):
    """[(MHz, [(gauss peak to peak, mW)])] of the "Core Loss vs. Flux Density" figure of the SRR1260 sheet, and the fit P_mW = k*f_MHz**a*B**b of its part from 100 gauss up.
    The legend gives two frequencies one colour, so the curves are told apart by their order: loss rises with frequency at every flux density."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    drawn = [(c,l) for _,c,_,ls in figvec._paths(svg,rules=True,steps=24) for l in ls]
    words = [(x,y,t) for x,y,t,_,_ in figvec._words(str(pdf),page) if 400<y<592]
    left,bottom = next((x,y) for x,y,t in words if t=='0.01')
    frame = [l for _,l in drawn if len(l)==2 and figvec._straight(l) and abs(max(p[1] for p in l)-bottom)<3 and min(p[0] for p in l)>left]
    v = sorted(l[0][0] for l in frame if figvec._straight(l)=='v')
    h = max(l[0][1] for l in frame)
    y1 = min(min(p[1] for p in l) for l in frame if figvec._straight(l)=='v')
    x0,x1 = v[0],v[-1]
    for t,x,y in (('10000',None,y1),('1000',x1,None),('100',None,y1+(h-y1)/3),('0.1',None,h-(h-y1)/6)):
        if not any(w==t and (x is None or abs(u-x)<4) and (y is None or abs(v-y)<3) for u,v,w in words):
            raise ValueError(f'label {t} is not at its place on the axes')
    to = lambda p:(1+2*(p[0]-x0)/(x1-x0),-2+6*(h-p[1])/(h-y1))
    curves = [[to(p) for p in l] for _,l in drawn if len(l)>4 and l[-1][0]-l[0][0]>.45*(x1-x0) and min(p[1] for p in l)>y1 and max(p[1] for p in l)<h]
    curves.sort(key=lambda c:-np.interp(math.log10(150),*zip(*c)))
    mhz = (1.,.8,.5,.4,.3,.2,.1)
    if len(curves)!=len(mhz):
        raise ValueError(f'{len(curves)} core-loss curves')
    for at in (1.5,2.,2.4):
        level = [np.interp(at,*zip(*c)) for c in curves]
        if level!=sorted(level,reverse=True):
            raise ValueError('core-loss curves cross')
    rows = [(math.log10(f),x,float(np.interp(x,*zip(*c)))) for f,c in zip(mhz,curves) for x in np.arange(2.,c[-1][0]+1e-9,.05)]
    A = np.array([[1,a,b] for a,b,_ in rows])
    y = np.array([r[2] for r in rows])
    s = np.linalg.lstsq(A,y,rcond=None)[0]
    err = 10**(A@s-y)-1
    out = []
    for f,c in zip(mhz,curves):
        raw = figpanels.dense([(10**a,10**b) for a,b in c],True,True)
        pts = figpanels.sparse(raw,lambda y:.02*y)        # the stated uncertainty is 5 %
        out.append((f,figpanels.fill(pts,raw,lambda y:.05*y)))
    return out,dict(k=10**s[0],a=float(s[1]),b=float(s[2]),low=float(err.min()),high=float(err.max()),rms=float(np.sqrt((np.log(1+err)**2).mean())))

