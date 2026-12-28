# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Transfer and output curves of a MOSFET sheet's vector figures, for partgen_fetsheet.py.

An entry names the figures it was checked for: `channel: {'transfer': (page, figure, title, condition, (temperatures)),
'output': (page, figure, title, (gate voltages)), 'way': options of figvec.figures,
'pieces': True to join pieces, 'output_way' and 'output_pieces': the same for the output figure alone}`. A figure whose curves do not match its labels one to one is refused.
"""
import math

import figcurves
import figread
import figvec

EXACT = 'vector path vertices read from the PDF figure (tools/parts/figvec.py), axes fitted to the grid lines; '
sig = lambda x,n=4:float(f'{x:.{n}g}')


def positive(g):
    """The figure with the axes of a P-channel sheet as magnitudes."""
    x0,x1,y0,y1 = g['limits']
    kx,ky = -1 if x1<0 else 1,-1 if y1<0 else 1
    return g if kx==ky==1 else {**g,'limits':(kx*x0,kx*x1,ky*y0,ky*y1),'traces':[{**t,'points':[(kx*x,ky*y) for x,y in t['points']]} for t in g['traces']]}


def curves(g,span):
    x0,x1,y0,y1 = g['limits']
    return [c for c in figcurves.curves(g,span=span) if len(c)>3 and max(p[1] for p in c)>y0+.02*(y1-y0)]


def by_heat(cs,g,temperatures):
    """The curves of a transfer figure, one per temperature: at a small current the hottest channel needs the least gate voltage."""
    if len(cs)!=len(temperatures):
        raise ValueError(f'transfer: {len(cs)} curves, {len(temperatures)} temperatures')
    low = .04*g['limits'][3] if g['y']!='log' else 1.1*max(c[0][1] for c in cs)      # on a logarithmic axis 4 % of the largest current lies near the crossing
    at = [figcurves.crossing(c,low) for c in cs]
    if None in at:
        raise ValueError('transfer: a curve does not reach a small current')
    order = sorted(range(len(cs)),key=lambda k:at[k])
    if any(at[b]-at[a]<.008*(g['limits'][1]-g['limits'][0]) for a,b in zip(order,order[1:])):
        raise ValueError('transfer: the curves are not apart at a small current')
    return list(zip(sorted(temperatures,reverse=True),(cs[k] for k in order)))


def by_drive(cs,g,volts):
    """The curves of an output figure, one per gate voltage: the higher the gate voltage, the higher the current."""
    if len(cs)!=len(volts):
        raise ValueError(f'output: {len(cs)} curves, {len(volts)} gate voltages')
    x = .98*min(c[-1][0] for c in cs)
    at = sorted(cs,key=lambda c:-figcurves.value(c,x))
    level = [figcurves.value(c,x) for c in at]
    if any(a-b<.01*g['limits'][3] for a,b in zip(level,level[1:])):
        raise ValueError('output: curves lie on each other')
    return list(zip(sorted(volts,reverse=True),at))


def joined(g,near=.03):
    """The figure with every curve in one piece, for a sheet that draws a curve in steps, one after the other along the curve.

    A piece runs half a line width past both of its ends; the vertex is the middle between the ends of two neighbours. The points
    inside a piece are kept where it is longer than one step (more than four points)."""
    if 'limits' not in g or not g['traces']:
        return g
    fx,fy = figcurves.unit(g)
    (x0,x1),(y0,y1) = sorted(g['limits'][:2]),sorted(g['limits'][2:])
    apart = lambda a,b:math.dist((fx(a[0]),fy(a[1])),(fx(b[0]),fy(b[1])))
    inner = lambda p:p[1:-1] if len(p)>4 else []
    runs = []
    for t in g['traces']:
        p = t['points']
        if len(p)<2 or p[0]==p[-1]:                    # a box behind a label
            continue
        last = runs[-1] if runs else None
        if last:
            if len(last)==1 and min(apart(last[0][0],e) for e in (p[0],p[-1]))<min(apart(last[0][-1],e) for e in (p[0],p[-1])):
                last[0] = last[0][::-1]                # which end of the first piece was its start is known now
            end = last[-1][-1]
            q = p if apart(end,p[0])<=apart(end,p[-1]) else p[::-1]
            if apart(end,q[0])<near:
                last.append(q)
                continue
        runs.append([p])
    lines = []
    for r in runs:
        line = [r[0][0],*inner(r[0])]
        for p,q in zip(r,r[1:]):
            line += [((p[-1][0]+q[0][0])/2,(p[-1][1]+q[0][1])/2),*inner(q)]
        lines.append([*line,r[-1][-1]])
    return {**g,'traces':[dict(colour='',width=0.,points=[(min(max(x,x0),x1),min(max(y,y0),y1)) for x,y in q]) for q in lines if len(q)>2]}


def add(rec,pdf,channel,options,pieces=False):
    read = {}
    channel = dict(channel)
    own = {'output':(channel.pop('output_way',None),channel.pop('output_pieces',False))}
    options,pieces = channel.pop('way',options),channel.pop('pieces',pieces and 'way' not in channel)      # another way of reading than that of the other figures
    for role,(page,k,title,*rest) in channel.items():
        way,whole = own[role] if own.get(role,(None,))[0] is not None else (options,pieces)
        at = page,repr(way)
        read.setdefault(at,figvec.figures(str(pdf),page,**way))
        g = positive(joined(read[at][k]) if whole else read[at][k])
        def store(key,x,c,cond):
            pts,e = figread.fewer(c,g)
            fit = lambda a:a.replace('log','logarithmic')
            points = [[sig(a),sig(max(b,0))] for a,b in pts]
            rec['curves'][key] = dict(x=x,y='id_A',points=[p for j,p in enumerate(points) if j==0 or p[0]>points[j-1][0]],cond=cond,method='digitized',src='ds',loc=f'p. {page}, "{title}"',
                                      uncertainty=EXACT+f'{fit(g["x"])} x, {fit(g["y"])} y; '+figread.said(e))
        if role=='transfer':
            for t,c in by_heat(curves(g,.2),g,rest[1]):
                store(f'transfer_{t}C'.replace('-','m'),'vgs_V',c,f'{rest[0]}, TJ {t} C')
        else:
            for v,c in by_drive(curves(g,.2),g,rest[0]):
                key = 'output_'+(f'{v:g}V' if v%1==0 else f'{v:g}'.replace('.','V'))
                store(key,'vds_V',c,f'VGS {v:g} V, '+(rest[1] if len(rest)>1 else 'TJ 25 C'))
                if c[0][1]>.02*g['limits'][3]:
                    rec['curves'][key]['note'] = f'The curve starts at {sig(c[0][1],3):g} A; nothing of its line was read below.'
