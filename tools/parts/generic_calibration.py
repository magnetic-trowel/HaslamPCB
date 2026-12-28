# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How honest the populations of haslam.parts.generic_joint are about parts they have not seen: every record against the population drawn
without its whole series, and without every source its maker has part in.

    PYTHONPATH=haslam/src python tools/parts/generic_calibration.py [--parts DIR] [-j N] [--case N ...] [marginals | together | split | regions | pit | all]

    marginals  each quantity: refused, share of real values inside the middle 50, 80 and 90 %, and inside 90 % with every maker one vote (+- its
               standard error over the makers), width (median high/low), mean error of the median, interval score at 90 %; generic.estimate
               and the population
    together   quantities of one part jointly, by four ways to join the SAME margins: whole records (the module's), whole records with the makers'
               parts drawn apart, a Gaussian copula with the fitted rank correlation, and independent. Score: mean CRPS of the sums and
               differences of each two (logs, in units of their spread) and energy score; share of real sums and differences in the middle 90 %;
               +-: standard error of the difference to the first, over redraws of the makers
    split      variance of the logs beyond the law: between makers, between the series of a maker, within a series, piece to piece (max/typ)
    regions    marginals by the size of the quantity's estimate (thirds) and by the votes near
    pit        histogram of where the real value lies in its population, in tenths
Every source is one vote, by at most RECORDS of its records."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).parent))
import _haslam                      # noqa: E402,F401  puts haslam/src on the path
from haslam.parts import generic as G,generic_joint as J,library          # noqa: E402
from generic_report import CUTS,left_out,median,short          # noqa: E402

RECORDS = 6
POINTS = 1024
LEVELS = (.05,.1,.25,.5,.75,.9,.95)
SIDE,HEIGHT = ('inductance_uH','side_mm'),('inductance_uH','side_mm','height_mm')
CHIP,CAN = ('capacitance_uF','area_mm2'),('area_mm2','height_mm','capacitance_uF','rated_V')
CASES = [('inductor',G.MAGNETIC,('dcr_mohm','isat_A'),SIDE),('inductor',G.MAGNETIC,('dcr_mohm','isat_A'),HEIGHT),
         ('inductor',G.MAGNETIC,('dcr_mohm','isat_A','irms_A','srf_MHz'),SIDE),('inductor',G.COIL,('dcr_mohm','srf_MHz'),SIDE),
         ('capacitor','class 2',('esr_mohm','esl_nH'),CHIP),('capacitor','class 2',('esr_mohm','loss_ratio'),(*CHIP,'bias_V')),
         ('capacitor','class 1',('esr_mohm','esl_nH'),CHIP),
         *(('capacitor',f'aluminium {x}',('esr_100kHz_mohm','ripple_A'),f) for x in ('polymer','electrolytic') for f in (CAN,('area_mm2','capacitance_uF'))),
         *(('diode',x,('cj_5V_pF','vf_V'),f) for x in ('Schottky','PN') for f in (('if_avg_A','vrrm_V','area_mm2'),)),
         *(('mosfet',x,('rds_on_mohm','coss_pF'),('id_A','vds_max_V','area_mm2')) for x in ('N-channel silicon','N-channel SiC','N-channel GaN','P-channel')),
         ('protection','unidirectional',('vclamp_V',),('vrwm_V',)),('protection','bidirectional',('vclamp_V',),('vrwm_V',))]


# the fact that tells the populations of a class apart: known wherever a board says which one
MARK = {'aluminium electrolytic':('general',),'PN':('signal',)}


def laws(kind,same,quantities,given):
    """{quantity: the facts its law uses of those given}."""
    return {q:tuple(f for f in G.LAWS[kind][q][0] if f in (*given,*MARK.get(same,()))) for q in quantities}


def _records(kind,same,given,root):
    """(the records that state the given facts, those facts); of a ceramic's rows those without a bias stay, for what does not depend on it."""
    given = (*given,*MARK.get(same,()))
    return [r for r in G.rows(kind,root) if r.get('same')==same and all(r.get(f) for f in given if f!='bias_V')],given


def held_out(kind,same,quantities,given,root,by,apart=False):
    """For up to RECORDS records of each source, by the population without its source or maker: dicts with `row`, `source`, `maker`, `w` (its share of the
    source's vote), `real` (logs), and `V`, `p`, `votes` (None where refused). Records without a quantity asked are left out."""
    facts = laws(kind,same,quantities,given)
    rows,given = _records(kind,same,given,root)
    whole = J.Joint(rows,quantities,facts)
    source = {(r['mpn'],r.get('bias_V')):r['series'] for r in whole.rows}
    name = lambda r:source.get((r['mpn'],r.get('bias_V')))
    rng,groups = np.random.default_rng(0),{}
    said = {}
    for r in rows:
        said.setdefault(r['mpn'],{}).update({q:r[q] for q in quantities if r.get(q) and not r.get('bias_V')})
    for r in rows:
        if name(r) and all(r.get(f) for f in given):
            groups.setdefault(name(r),[]).append(r)
    makers = {}
    for s,g in groups.items():
        for r in g:
            makers.setdefault(r['maker'],set()).add(s)
    out = []
    pick = {s:[g[i] for i in rng.choice(len(g),min(len(g),RECORDS),replace=False)] for s,g in groups.items()}
    for g in groups if by=='series' else makers:
        gone = {g} if by=='series' else makers[g]
        rest = [r for r in rows if name(r) not in gone]
        joint = J.Joint(rest,quantities,facts)
        for s in gone:
            for r in pick[s]:
                if by=='maker' and r['maker']!=g:
                    continue
                x = dict(row=r,source=s,maker=r['maker'],w=1/len(pick[s]),real=np.log([r.get(q) or said[r['mpn']].get(q,np.nan) for q in quantities]),V=None)
                got = joint.draw(r) if joint.asked and not joint.refused else None
                if got:
                    _,x['V'],x['p'],x['votes'] = got
                    if apart:                               # the same records, each quantity with a maker's part of its own
                        root_,joint.alike = joint.alike,np.eye(len(joint.asked))
                        x['apart'] = joint.draw(r)[1]
                        joint.alike = root_
                out.append(x)
    return out


def levels(v,p,votes):
    """The LEVELS of a weighted sample, the unseen part one vote more (generic.quantile)."""
    ok = ~np.isnan(v); w = p[ok]/p[ok].sum()*votes
    return [G.quantile(v[ok],w,q) for q in LEVELS]


def table(got,j):
    """(source, maker, vote, real, levels, place in its population, votes) of a quantity where it is known."""
    got = [x for x in got if not np.isnan(x['real'][j])]
    have = [x for x in got if x['V'] is not None and not np.isnan(x['V'][:,j]).all()]
    Q = np.array([levels(x['V'][:,j],x['p'],x['votes']) for x in have])
    y,w = np.array([x['real'][j] for x in have]),np.array([x['w'] for x in have])
    place = np.array([np.nansum(np.where(x['V'][:,j]<x['real'][j],x['p'],0))/x['p'][~np.isnan(x['V'][:,j])].sum() for x in have])
    return 1-w.sum()/sum(x['w'] for x in got),np.array([x['maker'] for x in have]),w,y,Q,place,np.array([x['votes'] for x in have])


def marks(maker,w,y,Q):
    """Text of the scores of some held-out values."""
    if len(y)<10:
        return f'{"-":>62}'
    inside = lambda a:(y>=Q[:,a]-1e-9)&(y<=Q[:,-1-a]+1e-9)
    each = np.array([np.average(inside(0)[maker==m],weights=w[maker==m]) for m in np.unique(maker)])
    miss = np.maximum(Q[:,0]-y,0)+np.maximum(y-Q[:,-1],0)
    return (''.join(f'{"-":>5}' if np.isnan(Q[:,a]).any() else f'{np.average(inside(a),weights=w):>5.0%}' for a in (2,1,0))+f'{each.mean():>6.0%}+-{each.std()/len(each)**.5:<4.0%}'
            f'{np.exp(median(Q[:,-1]-Q[:,0],w)):>8.3g}{np.exp(np.average(abs(y-Q[:,3]),weights=w)):>7.2f}{np.average(Q[:,-1]-Q[:,0]+miss/LEVELS[0],weights=w):>7.2f}')


HEAD = f'{"no":>5}{"50":>5}{"80":>5}{"90":>5}{"each maker":>12}{"wide":>8}{"err":>7}{"score":>7}'


def title(case):
    kind,same,q,given = case
    return f'{same or kind} from {short(given)}'


def marginals(case,root):
    kind,same,qs,given = case
    out = [f'  {title(case):<56}'+' |'.join([HEAD]*len(CUTS))+'   '+' | '.join(f'{by} out' for by in CUTS)]
    cut = {by:held_out(kind,same,qs,given,root,by) for by in CUTS}
    for j,q in enumerate(qs):
        law = G.Law([r for r in G.rows(kind,root) if r.get('same')==same],q,laws(kind,same,qs,given)[q])
        cells = {'estimate':[],'population':[]}
        for by in CUTS:
            no,m,w,y,Q,*_ = table(cut[by],j)
            cells['population'].append(f'{no:>5.0%}'+marks(m,w,y,Q))
            (P,),ok = left_out(law,by)
            Z = np.full((ok.sum(),len(LEVELS)),np.nan); Z[:,3],Z[:,0],Z[:,-1] = P[ok].T
            cells['estimate'].append(f'{1-law.w[ok].sum()/law.w.sum():>5.0%}'+marks(np.array(law.makers)[law.m[ok]],law.w[ok],law.y[ok],Z))
        out += [f'    {q+", "+name:<54}'+' |'.join(c) for name,c in cells.items()]
    return '\n'.join(out)


def _crps(z,y):
    """CRPS of an ascending sample of equal weights."""
    n = len(z)
    return abs(z-y).mean()-((2*np.arange(1,n+1)-n-1)*z).sum()/n**2


WAYS = ('whole records','makers apart','rank correlation','independent')


def together(case,root):
    kind,same,qs,given = case
    if len(qs)<2:
        return ''
    out = [f'  {title(case)}: {", ".join(qs)}']
    pairs = [(a,b,s) for a,b in combinations(range(len(qs)),2) for s in (1,-1)]
    # the rank correlation of all that the laws leave over, as a normal copula's
    j = J.Joint(_records(kind,same,given,root)[0],qs,laws(kind,same,qs,given))
    part = {q:dict(zip(j.laws[q].makers,j.mixed[q].maker)) for q in qs}
    Z = np.array([[e+part[q].get(r['maker'],0) for e,q in zip(v,qs)] for r,v in zip(j.rows,j.R)])
    Z,name = Z[(ok := ~np.isnan(Z).any(1))],np.array([r['series'] for r,o in zip(j.rows,ok) if o])
    unit = np.unique(name,return_inverse=True)[1]; vote = 1/np.bincount(unit)[unit]
    rank = np.array([np.argsort(np.argsort(z)) for z in Z.T],float)
    C = 2*np.sin(np.pi/6*np.cov(rank,aweights=vote)/np.sqrt(np.outer(*[np.cov(rank,aweights=vote).diagonal()]*2)))
    root_C,sd = np.linalg.cholesky(C+1e-6*np.eye(len(C))),np.sqrt(np.diag(np.cov(Z.T,aweights=vote)))
    out[0] += '; rank correlation '+' '.join(f'{C[a,b]:+.2f}' for a,b in combinations(range(len(qs)),2))
    for by in CUTS:
        rng,got = np.random.default_rng(0),[]
        for x in held_out(kind,same,qs,given,root,by,apart=True):
            if x['V'] is None or np.isnan(x['real']).any():
                continue
            ok = ~np.isnan(x['V']).any(1); V,p,U = x['V'][ok],x['p'][ok],x['apart'][ok]
            if not len(V):
                continue
            take = lambda u:np.searchsorted(np.cumsum(p)/p.sum(),u).clip(0,len(p)-1)
            i = take((np.arange(POINTS)+rng.random())/POINTS)
            whole = V[i]
            margin = np.sort(whole,axis=0)
            order = lambda A:np.take_along_axis(margin,np.argsort(np.argsort(A,axis=0),axis=0),0)
            ways = {'whole records':whole,'makers apart':order(U[i]),'rank correlation':order(rng.normal(size=whole.shape)@root_C.T),
                    'independent':order(rng.random(whole.shape))}
            line = []
            for way in WAYS:
                W,y = ways[way]/sd,x['real']/sd
                c = [(np.sort(W[:,a]+s*W[:,b]),y[a]+s*y[b]) for a,b,s in pairs]
                k = rng.permutation(POINTS)
                line.append([np.mean([_crps(z,v) for z,v in c]),np.linalg.norm(W-y,axis=1).mean()-np.linalg.norm(W-W[k],axis=1).mean()/2,
                             np.mean([np.quantile(z,.05)<=v<=np.quantile(z,.95) for z,v in c])])
            got.append((x['maker'],x['w'],line))
        maker,w,A = np.array([g[0] for g in got]),np.array([g[1] for g in got]),np.array([g[2] for g in got])
        names = np.unique(maker)
        num = np.array([(w[maker==m,None,None]*A[maker==m]).sum(0) for m in names]); den = np.array([w[maker==m].sum() for m in names])
        mean = num.sum(0)/den.sum()
        k = np.random.default_rng(1).integers(0,len(names),(1000,len(names)))
        draw = num[k].sum(1)/den[k].sum(1)[:,None,None]
        se = (draw-draw[:,:1]).std(0)
        out.append(f'    {by+" out":<12}'+' | '.join(f'{way}: {mean[i,0]:.3f} ({mean[i,0]-mean[0,0]:+.3f}+-{se[i,0]:.3f}) {mean[i,1]:.3f} {mean[i,2]:.0%}' for i,way in enumerate(WAYS)))
    return '\n'.join(out)


def split(case,root):
    kind,same,qs,given = case
    facts = laws(kind,same,qs,given)
    j = J.Joint(_records(kind,same,given,root)[0],qs,facts)
    unit,inner = J._units(kind,root),np.diag(j.within())
    out = [f'  {title(case):<56}{"makers":>8}{"series":>8}{"within":>8}{"piece":>8}   standard deviations of the logs']
    for q,v in zip(qs,inner):
        if q in j.mixed:
            m = j.mixed[q]
            out.append(f'    {q:<54}{np.sqrt(m.ratio*m.s2):>8.2f}{np.sqrt(max(m.s2-v,0)):>8.2f}{np.sqrt(v):>8.2f}{unit.get(q,np.nan):>8.2f}')
        else:
            out.append(f'    {q}: {j.refused[q]}')
    return '\n'.join(out)


def regions(case,root):
    kind,same,qs,given = case
    out = [f'  {title(case):<56}'+' |'.join([HEAD]*len(CUTS))+'   '+' | '.join(f'{by} out' for by in CUTS)]
    cut = {by:held_out(kind,same,qs,given,root,by) for by in CUTS}
    for j,q in enumerate(qs):
        T = {by:table(cut[by],j) for by in CUTS}
        ends = np.quantile(T[CUTS[0]][4][:,3],[0,1/3,2/3,1]); ends[[0,-1]] = -99,99
        many = np.median(T[CUTS[0]][6])
        parts = [(f'{"low mid high".split()[k]} (to {np.exp(ends[k+1]):.3g})' if k<2 else 'high',lambda t,k=k:(t[4][:,3]>ends[k])&(t[4][:,3]<=ends[k+1])) for k in range(3)]
        parts += [(f'votes near to {many:.0f}',lambda t:t[6]<=many),('more',lambda t:t[6]>many)]
        for name,sel in parts:
            out.append(f'    {q+", "+name:<54}'+' |'.join(f'{"":>5}'+marks(*(t[i][sel(t)] for i in (1,2,3,4))) for t in T.values()))
    return '\n'.join(out)


def pit(case,root):
    kind,same,qs,given = case
    out = [f'  {title(case)}']
    for by in CUTS:
        got = held_out(kind,same,qs,given,root,by)
        for j,q in enumerate(qs):
            _,_,w,_,_,place,_ = table(got,j)
            h = np.histogram(place,np.linspace(0,1,11),weights=w)[0]/w.sum()
            out.append(f'    {q+", "+by+" out":<54}'+''.join(f'{v:>5.0%}' for v in h))
    return '\n'.join(out)


TABLES = dict(marginals=marginals,together=together,split=split,regions=regions,pit=pit)


def _only(cuts):
    globals()['CUTS'] = cuts


def main():
    ap = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what',nargs='*',default=['marginals'])
    ap.add_argument('--parts',type=Path,default=library.ROOT)
    ap.add_argument('--case',type=int,nargs='*',help='numbers of the CASES, from 0')
    ap.add_argument('-j',type=int,default=1,help='processes')
    ap.add_argument('--by',choices=CUTS,help='only with these left out')
    a = ap.parse_args()
    if a.by:
        globals()['CUTS'] = (a.by,)
    cases = CASES if a.case is None else [CASES[i] for i in a.case]
    with ProcessPoolExecutor(a.j,initializer=_only,initargs=(CUTS,)) as pool:
        for what in TABLES if 'all' in a.what else a.what:
            print(f'{what}:',flush=True)
            for text in pool.map(TABLES[what],cases,[a.parts]*len(cases)):
                if text:
                    print(text,flush=True)


if __name__=='__main__':
    main()
