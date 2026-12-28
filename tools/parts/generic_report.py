# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How well haslam.parts.generic does on parts it has not seen: every record estimated with its whole series left out, and with every
source its maker has part in left out.

    PYTHONPATH=haslam/src python tools/parts/generic_report.py [--parts DIR] [-j N] [qualify | laws | facts | against | width | reach | others | all]

    qualify what a library answers for, and why not the rest: run it when the library has grown. A range counts where its score beats that
            of the simulator's class range (where it has none: of the range from no fact at all), a typical value where its mean error is
            not above the class value's, both with series out AND with makers out. haslam.excite.generics.RANGE_ONLY holds the outcome.
    laws    each quantity with the sets of facts a board gives
    facts   each law without one of its facts, and without any
    against the typical value against the simulator's class value, by size
    width   the bandwidth of the weights (generic.WIDTH)
    cans    electrolytic cans of a known and of an unknown series, low impedance and general purpose
    reach   parts whose rating, height or (polarized) capacitance lies beyond the records', by how far (generic.HOLD)
    others  classes the module does not answer for, and why
DIR is a folder of records (default the library). Columns: records, independent sources (series; those that print one table count once),
makers; `no` the share refused; `in` the share of real values inside low..high (nominal 90 %); `wide` the median high/low; `err` the
factor between typical and real value, median/mean; `score` the mean over the sources of log width + miss/TAIL (Winkler's interval
score, less is better, a refusal not counted). First with series out, after the bar with makers out. Every source is one vote."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import re
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).parent))
import _haslam                      # noqa: E402,F401  puts haslam/src on the path
from haslam.parts import generic as G,library          # noqa: E402
from haslam.excite import loads,models,params          # noqa: E402

T = G.TAIL
CUTS = ('series','maker')


def left_out(law,by,widths=(None,)):
    """([log [typical, low, high] of every record] a bandwidth, answered), from the law without its series or its maker's sources."""
    P,ok = np.zeros((len(widths),len(law.y),3)),np.zeros(len(law.y),bool)
    for g,_ in enumerate(law.series if by=='series' else law.makers):
        have = np.arange(len(law.series))!=g if by=='series' else ~law.of[g]
        if have.sum()<G.SERIES_MIN or law.of[:,have].any(1).sum()<2:
            continue
        fitted,seen = law.fit((by,g)),{}
        for i in np.flatnonzero((law.s if by=='series' else law.m)==g):
            key = tuple(law.X[i])
            if key not in seen:
                x = law.place(law.X[i],fitted)
                seen[key] = None if x is None else [law.range([x],fitted,h)[0] for h in widths]
            if seen[key] is not None:
                ok[i] = True; P[:,i] = seen[key]
    return P,ok


def median(x,w):
    o = np.argsort(x); c = np.cumsum(w[o]); return float(x[o][np.searchsorted(c,c[-1]/2)])


def score(y,w,P,ok):
    """(refused, inside, width, median error, mean error, score), every source one vote."""
    if not ok.any():
        return 1.,*[np.nan]*5
    share,y,v,(t,lo,hi) = 1-w[ok].sum()/w.sum(),y[ok],w[ok],P[ok].T
    mean = lambda x:float((x*v).sum()/v.sum())
    miss = np.maximum(lo-y,0)+np.maximum(y-hi,0)
    return share,mean(miss<=1e-9),np.exp(median(hi-lo,v)),np.exp(median(abs(y-t),v)),np.exp(mean(abs(y-t))),mean(hi-lo+miss/T)


def line(name,law):
    head = f'  {name:<58.58}{len({r["mpn"] for r in law.rows}):>5}{len(law.series) if law.rows else 0:>5}{len(law.makers) if law.rows else 0:>4}'
    why = law.refusal() if law.rows else 'no record gives it'
    if why:
        return f'{head}   refused: {why}'
    cells = []
    for by in CUTS:
        P,ok = left_out(law,by)
        cells.append('{:>5.0%}{:>5.0%}{:>7.3g}{:>6.2f}/{:.2f}{:>6.2f}'.format(*score(law.y,law.w,P[0],ok)))
    return head+' |'.join(cells)


HEAD = f'  {"quantity from facts":<58}{"rec":>5}{"src":>5}{"mk":>4}'+' |'.join([f'{"no":>5}{"in":>5}{"wide":>7}{"err":>11}{"score":>6}']*2)


def short(facts):
    return ' '.join(re.sub('_[^_]*$','',f) for f in facts) or 'nothing'


def groups(kind,root):
    rows = G.rows(kind,root)
    return [(s,[r for r in rows if r.get('same')==s]) for s in dict.fromkeys(r.get('same') for r in rows)]


def quantities(root):
    for kind,table in G.LAWS.items():
        for same,rows in groups(kind,root) or [(None,[])]:
            for q,(usable,_) in table.items():
                needed = G.needs(kind,q,same)
                if rows:
                    usable = tuple(f for f in usable if any(r.get(f) for r in rows))
                    needed = tuple((*n,'general') if 'general' in usable else n for n in needed)
                if not rows or any(r.get(q) for r in rows):
                    yield kind,same,q,usable,needed


# ------------------------------------------------------------------ the class values and ranges the simulator has, in the records' units
def _size(r):
    return min(models.CHIP_LW,key=lambda s:abs(np.log(models.CHIP_LW[s][0]*models.CHIP_LW[s][1]/r['area_mm2'])))


def _dcr(r):
    return [k*r['inductance_uH']*1e-3/r['side_mm']**2 for k in (models.DCR_K[1],models.DCR_K[0],models.DCR_K[2])]


def _irms(r):
    i = np.sqrt(loads.T_RISE_K/(loads.RTH_1MM*r['side_mm']**-loads.RTH_P*_dcr(r)[0]*1e-3))
    return [i,*(i*x for x in loads.I_EST_SPREAD['prior'])]


def _can(r):
    side = np.sqrt(r['area_mm2'])
    if 'polymer' in r['same'] or 'hybrid' in r['same']:
        return [models.POLYMER_ESR*1e3]
    return [next(x[-1] for x in (models.SMD_ALU if r['smd'] else models.RADIAL) if side<=x[0])*1e3]


def _loss(r):
    return [max(1/models.mlcc_bias_factor(r['capacitance_uF']*1e-6,r['bias_V'],_size(r))[0]-1,G.LOSS_MIN)]


TODAY = {('inductor','dcr_mohm'):_dcr,('inductor','irms_A'):_irms,
         ('diode','cj_5V_pF'):lambda r:[np.sqrt(params.C_RECT[0]*params.C_RECT[1])*1e12,*(c*1e12 for c in params.C_RECT)],
         ('mosfet','coss_pF'):lambda r:[np.sqrt(30*1000),30,1000],
         ('capacitor','esr_mohm'):lambda r:[models.mlcc_esr(r['capacitance_uF']*1e-6)*1e3],
         ('capacitor','esl_nH'):lambda r:[models.ESL.get(_size(r),models.ESL_DEFAULT)*1e9],
         ('capacitor','loss_ratio'):_loss,('capacitor','esr_100kHz_mohm'):_can}


def today(kind,q,law):
    """log [typical, low, high] of the class value for every record of a law, typical alone where the class has no range; None without."""
    make = TODAY.get((kind,q))
    if not make or kind=='inductor' and 'side_mm' not in law.facts or kind=='capacitor' and 'area_mm2' not in law.facts:
        return None
    return np.log([make(r) for r in law.rows])


# ------------------------------------------------------------------ the tables: each a list of (function, arguments) that give a text
def qualify(root):
    yield str,('  range: score of the generic / of the class range or no fact; typical: mean error of the generic / of the class value; both: series out | makers out',)
    for kind,same,q,usable,needed in quantities(root):
        sets = [tuple(f for f in usable if f in n) for n in needed]
        if kind=='inductor':
            sets = [('inductance_uH','side_mm',*more) for more in ((),('height_mm',),('rated_A',)) if set(more)<=set(usable)]
        for facts in dict.fromkeys(sets):
            yield _qualify,(root,kind,same,q,facts)


def _rows(root,kind,same):
    return [r for r in G.rows(kind,root) if r.get('same')==same]


def _qualify(root,kind,same,q,facts):
    law = G.Law(_rows(root,kind,same),q,facts)
    name = f'  {" ".join((kind,same or "",q))+" from "+short(facts):<72} '
    why = law.refusal() if law.rows else 'no record gives it'
    if why:
        return name+'NO: '+why
    old = today(kind,q,law)
    blank = G.Law(law.rows,q,())
    cells,ranges,typs = [],[],[]
    for by in CUTS:
        P,ok = left_out(law,by); a = score(law.y,law.w,P[0],ok)
        if old is not None and old.shape[1]==3:
            b = score(law.y,law.w,old,ok)[5]
        else:
            N,_ = left_out(blank,by); b = score(law.y,law.w,N[0],ok)[5]
        ranges.append(a[5]<b); cell = f'{a[1]:.0%} in, {a[5]:.2f} / {b:.2f}'
        if old is not None:
            t = score(law.y,law.w,np.column_stack([old[:,0]]*3),ok)[4]
            typs.append(a[4]<=t); cell += f', typical {a[4]:.2f} / {t:.2f}'
        cells.append(cell)
    return (f'{name}range {"yes" if all(ranges) else "NO "}  typical {"-  " if old is None else "yes" if all(typs) else "NO "}  '+' | '.join(cells))


def _line(root,kind,same,q,facts,name=None,whole=()):
    rows = [r for r in _rows(root,kind,same) if all(r.get(f) for f in whole)]
    return line(name or ' '.join(filter(None,(kind if kind!='capacitor' or not same else '',same,q,'from',short(facts)))),G.Law(rows,q,facts))


def laws(root):
    yield str,(HEAD,)
    for kind,same,q,usable,needed in quantities(root):
        for facts in dict.fromkeys([usable,*([('inductance_uH','side_mm')] if kind=='inductor' else []),*(tuple(f for f in usable if f in n) for n in needed)]):
            yield _line,(root,kind,same,q,facts)


def facts(root):
    yield str,(HEAD,)
    for kind,same,q,usable,_ in quantities(root):
        for name,use in [('all',usable),*((f'without {short([f])}',tuple(x for x in usable if x!=f)) for f in usable),('nothing',())]:
            yield _line,(root,kind,same,q,use,f'{same or kind} {q}: {name}',usable)          # the same records for every row


def cans(root):
    """The two populations of electrolytic cans, and a can of which it is not known which it is: the range over both, for the parts of each."""
    yield str,(f'  {"":<76}'+' |'.join(f'{by+" out: no":>17}{"in":>5}{"wide":>7}{"err":>11}{"class":>7}' for by in CUTS),)
    for q in ('esr_100kHz_mohm','ripple_A'):
        for f in (('area_mm2','capacitance_uF'),('area_mm2','capacitance_uF','rated_V'),('area_mm2','height_mm','capacitance_uF','rated_V'),('capacitance_uF','rated_V')):
            yield _cans,(root,q,(*f,'general'))


def _cans(root,q,facts):
    law = G.Law(_rows(root,'capacitor','aluminium electrolytic'),q,facts)
    if not law.rows or law.refusal():
        return ''
    old = np.log([_can(r)[0] for r in law.rows]) if q=='esr_100kHz_mohm' and 'area_mm2' in facts else None
    general,cells = law.X[:,facts.index('general')+1]>0,{}
    for by in CUTS:
        known,ok = left_out(law,by)
        both,yes = np.zeros((len(law.y),3)),np.zeros(len(law.y),bool)
        for g in range(len(law.series if by=='series' else law.makers)):
            have = np.arange(len(law.series))!=g if by=='series' else ~law.of[g]
            fitted = law.fit((by,g)) if have.sum()>=G.SERIES_MIN else None
            for i in np.flatnonzero((law.s if by=='series' else law.m)==g) if fitted else ():
                got = law.either(law.X[i],fitted)
                if got:
                    yes[i] = True; both[i] = got[0]
        for name,P,o in (('known',known[0],ok),('unknown',both,yes)):
            for pop,m in (('low impedance',~general),('general purpose',general)):
                w = law.w[m]
                s = score(law.y[m],w,P[m],o[m])
                was = '-' if old is None else f'{np.exp((abs(law.y-old)[m]*w).sum()/w.sum()):.2f}'
                cells.setdefault((name,pop),[]).append(f'{s[0]:>17.0%}{s[1]:>5.0%}{s[2]:>7.3g}{s[3]:>6.2f}/{s[4]:.2f}{was:>7}')
    return '\n'.join(f'  {pop+", series "+name+": "+q.split("_")[0]+" from "+short(facts[:-1]):<76}'+' |'.join(c) for (name,pop),c in cells.items())


BINS = {'inductor':('side_mm',(0,2.2,3.2,5,8,99)),'capacitor':('area_mm2',(0,.3,.8,2,4,6,99)),'can':('area_mm2',(0,26,41,70,110,9999)),
        'diode':('area_mm2',(0,3,7,15,999)),'mosfet':('area_mm2',(0,3,7,15,999))}


def against(root):
    yield str,(f'  {"":<46}'+' |'.join(f'{by+" out: src":>17}{"new med/mean":>14}{"class":>11}{"worse in":>9}{"in":>5}{"wide":>6}' for by in CUTS),)
    for kind,q in TODAY:
        for same,_ in groups(kind,root):
            use = {'inductor':('inductance_uH','side_mm'),'capacitor':('capacitance_uF','area_mm2')+('bias_V',)*(q=='loss_ratio')}.get(kind,('area_mm2',))
            yield _against,(root,kind,same,q,('area_mm2','capacitance_uF','rated_V') if q=='esr_100kHz_mohm' else use)


def _against(root,kind,same,q,facts):
    """The typical value against the class value by size: median and mean factor of error, and in how many of 1000 draws of the sources
    the new mean error is the larger."""
    law = G.Law(_rows(root,kind,same),q,facts)
    if not law.rows or law.refusal():
        return ''
    fact,edges = BINS['can' if q=='esr_100kHz_mohm' else kind]
    old,size,rng = today(kind,q,law)[:,0],np.array([r[fact] for r in law.rows]),np.random.default_rng(0)
    cut = {by:left_out(law,by) for by in CUTS}
    out = []
    for a,b in ((0,1e9),*zip(edges,edges[1:])):
        cells = []
        for by in CUTS:
            (P,),ok = cut[by]
            m = ok&(size>a)&(size<=b); n = len(set(law.s[m]))
            if n<5:
                cells.append(f'{n:>17}{"-":>45}'); continue
            w,new,was = law.w[m],abs(law.y-P[:,0])[m],abs(law.y-old)[m]
            d,v = np.zeros((2,len(law.series))); np.add.at(d,law.s[m],w*(new-was)); np.add.at(v,law.s[m],w)
            worse = (d[rng.choice(np.flatnonzero(v),(1000,n))].sum(1)>0).mean()
            s = score(law.y,law.w,P,m)
            cells.append(f'{n:>17}{np.exp(median(new,w)):>9.2f}/{np.exp((new*w).sum()/w.sum()):.2f}{np.exp(median(was,w)):>7.2f}/{np.exp((was*w).sum()/w.sum()):.2f}{worse:>9.0%}{s[1]:>5.0%}{s[2]:>6.3g}')
        out.append(f'  {(same or kind)+" "+q+" "+("all" if b==1e9 else f"{fact[:4]} {a:g}-{b:g}"):<46}'+' |'.join(cells))
    return '\n'.join(out)


WIDTHS = (.25,.35,.5,.7,1,2,99)


def width(root):
    yield str,(f'  {"score, mean error by bandwidth: series out, makers out":<60}'+''.join(f'{f"{h:g}" if h<99 else "all":>12}' for h in WIDTHS),)
    for kind,same,q,usable,needed in quantities(root):
        for facts in dict.fromkeys((usable[:2] if kind=='inductor' else usable,tuple(f for f in usable if f in needed[-1]))):
            yield _width,(root,kind,same,q,facts)


def _width(root,kind,same,q,facts):
    law = G.Law(_rows(root,kind,same),q,facts)
    if not law.rows or law.refusal():
        return ''
    out = []
    for by in CUTS:
        P,ok = left_out(law,by,WIDTHS)
        out.append(f'  {" ".join((same or kind,q))+" from "+short(facts)+", "+by:<60.60}'+''.join(f'{s[5]:>7.2f}{s[4]:>5.2f}' for s in (score(law.y,law.w,p,ok) for p in P)))
    return '\n'.join(out)


ENDS = (1,1.2,1.5,2,3,1e4)


def reach(root):
    """Parts beyond the cut end of the records' facts that may be held (generic.may_hold), taken at that end: the share inside, and real over typical."""
    yield str,(f'  {"beyond the records by a factor up to":<60}'+''.join(f'{f"{e:g}" if e<1e3 else "more":>14}' for e in ENDS[1:]),)
    for kind,same,q,usable,_ in quantities(root):
        for f in usable:
            if G.may_hold(f,same):
                yield _reach,(root,kind,same,q,usable,f)


def _reach(root,kind,same,q,facts,f):
    law = G.Law(_rows(root,kind,same),q,facts)
    if not law.rows or law.refusal():
        return ''
    j,got,hold = facts.index(f)+1,[],G.HOLD
    G.HOLD = 1e9
    for cut in (.4,.6,.8):
        for sign in (1,-1):
            z = sign*law.X[:,j]; beyond = z>np.quantile(z,cut)+1e-9
            near = G.Law([r for r,b in zip(law.rows,beyond) if not b],q,facts)
            if not near.rows or near.refusal():
                continue
            fitted,i = near.fit(),np.flatnonzero(beyond)
            for i in np.random.default_rng(0).choice(i,min(len(i),250),replace=False):
                x = near.place(law.X[i],fitted)
                off = 0 if x is None else abs(x-law.X[i])
                if x is not None and off.argmax()==j:
                    _,lo,hi = y = near.range([x],fitted)[0]
                    got.append((off[j],lo<=law.y[i]<=hi,law.y[i]-y[0],law.w[i]))
    G.HOLD = hold
    if not got:
        return ''
    off,hit,err,w = np.array(got,float).T
    cell = lambda m:f'{np.average(hit[m],weights=w[m]):>8.0%}{np.exp(np.average(err[m],weights=w[m])):>6.2f}' if m.sum()>15 else f'{"-":>14}'
    return f'  {" ".join((same or kind,q))+", "+f:<60}'+''.join(cell((off>np.log(a))&(off<=np.log(b))) for a,b in zip(ENDS,ENDS[1:]))


def others(root):
    """Candidates with a plausible law, not answered for."""
    yield str,(HEAD,)
    for name,_,_,q,f in _others(root):
        yield _other,(root,name,q,f)


def _others(root):
    one,area = G._one,G._area

    def read(kind,make):
        out = []
        for path in sorted((Path(root)/kind).glob('*.json')):
            r = library.load(path); x = make(r,r['params'])
            out += [dict(x,mpn=r['mpn'],maker=G.maker(r),series=f'{G.maker(r)} {x.get("series") or G.series(r)}')] if x else []
        return out
    diode = lambda r,p:dict(area_mm2=area(r),if_avg_A=one(p,'if_avg_A'))
    bjt = lambda pol:lambda r,p:dict(series=re.match(r'[a-z]*\d+|.*',r['mpn'].lower())[0],area_mm2=area(r),hfe=one(p,'hfe_ratio'),ft_MHz=one(p,'ft_MHz'),
                                     cob_pF=one(p,'cob_pF')) if r['polarity']==pol else None
    tvs = lambda r,p:dict(vrwm_V=one(p,'vrwm_V'),area_mm2=area(r),cj_pF=one(p,'cj_pF'),ipp_A=one(p,'ipp_A'))
    yield from (('diode','diode',diode,'if_avg_A',f) for f in (('area_mm2',),()))
    yield from ((f'{p}{"PN"[p=="P"]}{p} transistor','bjt',bjt(p),q,f) for p in 'NP' for q in ('hfe','ft_MHz','cob_pF') for f in (('area_mm2',),()))
    yield from (('protector','protection',tvs,q,f) for q in ('cj_pF','ipp_A') for f in (('vrwm_V','area_mm2'),()))
    _others.read = read


def _other(root,name,q,f):
    kind,make = next((k,m) for n,k,m,a,b in _others(root) if (n,a,b)==(name,q,f))
    *_,_ = _others(root)
    return line(f'{name}: {q} from {short(f)}',G.Law(_others.read(kind,make),q,f))


TABLES = dict(qualify=qualify,laws=laws,facts=facts,against=against,width=width,reach=reach,cans=cans,others=others)


def main():
    ap = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what',nargs='*',default=['qualify'])
    ap.add_argument('--parts',type=Path,default=library.ROOT)
    ap.add_argument('-j',type=int,default=1,help='processes')
    a = ap.parse_args()
    with ProcessPoolExecutor(a.j) as pool:
        for what in TABLES if 'all' in a.what else a.what:
            print(f'{what}:',flush=True)
            for job in [pool.submit(f,*x) for f,x in TABLES[what](a.parts)]:
                if job.result():
                    print(job.result(),flush=True)


if __name__=='__main__':
    main()
