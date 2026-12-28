# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The quantities of one generic part together: weighted whole parts instead of an interval a quantity.

    p = draws('inductor',dict(inductance_uH=10,side_mm=4),('dcr_mohm','isat_A'))      a Population, or a generic.Refusal (false)
    p.vectors[i]                 one part that could be meant: its values in the order of p.quantities, nan where its record is silent
    p.weights[i]                 its probability (they sum to 1)
    p.complete().at(u)           the vector at the share u in 0..1 of the population, ordered by the first quantity

Every row is a real record moved to the asked facts by the law of each quantity (generic.Law): its own residuals, all from the same record, so
whatever hangs together in real parts hangs together here, without a model of it. Weights are those of generic.estimate: one vote a source,
fading with distance.

What is shared by whom:
- parts of one text and footprint are one purchase: ONE row holds for all of them (`key` names the unknown);
- parts of the same class but another value or body are other records: at most the source (`sources[i]`) is common, and about its mean
  they scatter by `within`, the covariance of the log values among the parts of one series;
- `unit`: log(maximum/typical) of a quantity where the records print both, the maker's bound on the spread from piece to piece. nan: unknown.

`components`: the populations a text leaves open (low-impedance or general-purpose cans, class 1 or class 2). component[i] is the index of a
row's population. An inductor without `same`, or an 'N-channel' MOSFET, is such a mixture by itself (generic.populations). Their `share` is evidence of what boards hold where `basis` says so; without evidence `basis` is '' and the shares are
equal only so that the weights sum to 1: results are then to be told for each population by itself (`only`)."""
from dataclasses import dataclass,replace
from functools import lru_cache
from math import log

import numpy as np

from . import generic as G,library


@dataclass(frozen=True)
class Component:
    name: str
    share: float
    basis: str = ''             # the evidence for the share, '' for none
    reason: str = ''            # why it has no rows, '' where it has


@dataclass(frozen=True,eq=False)
class Population:
    key: tuple                  # names the unknown: equal keys, one draw
    quantities: tuple
    components: tuple           # of Component
    component: np.ndarray       # (n,) index into components
    vectors: np.ndarray         # (n, quantities) values in the records' units
    weights: np.ndarray         # (n,) sum 1
    sources: tuple              # (n,) name of the source of each row
    votes: float                # the whole votes the weights amount to: an unseen part is one more
    within: np.ndarray          # (quantities, quantities) covariance of the log values among parts of one series
    unit: np.ndarray            # (quantities,) median log(max/typ)
    refused: dict               # {quantity: reason} of those all nan
    basis: str

    def only(self,k):
        """The population of component k alone."""
        i = np.flatnonzero(self.component==k)
        return replace(self,key=(*self.key,self.components[k].name),components=(replace(self.components[k],share=1.),),component=np.zeros(len(i),int),
                       vectors=self.vectors[i],weights=self.weights[i]/self.weights[i].sum(),sources=tuple(self.sources[j] for j in i))

    def points(self,quantity,shares):
        """The values of a quantity below which the given shares of the population lie."""
        v = self.vectors[:,self.quantities.index(quantity)]
        ok = np.flatnonzero(~np.isnan(v)); order = ok[np.argsort(v[ok])]
        c = np.cumsum(self.weights[order])
        return v[order[np.searchsorted(c,np.asarray(shares)*c[-1]).clip(0,len(c)-1)]]

    def complete(self):
        """The same with every gap filled that any row can fill: the value the row's other quantities let expect (least squares in the logs over
        the rows of its component that hold both) times the residual of another row, so the spread and the dependence stay."""
        V = np.log(self.vectors)
        out = V.copy()
        for k in range(len(self.components)):
            mine = np.flatnonzero(self.component==k)
            for q in range(V.shape[1]):
                gaps = mine[np.isnan(V[mine,q])]
                for have in {tuple(~np.isnan(V[i])) for i in gaps}:
                    todo = [i for i in gaps if tuple(~np.isnan(V[i]))==have]
                    use = np.flatnonzero(have)
                    give = mine[~np.isnan(V[mine][:,[q,*use]]).any(1)]
                    if len(give)<=len(use)+1:
                        use,give = use[:0],mine[~np.isnan(V[mine,q])]
                    if not len(give):
                        continue
                    A = np.c_[np.ones(len(give)),V[np.ix_(give,use)]]
                    w = self.weights[give]
                    b = np.linalg.lstsq(A*np.sqrt(w)[:,None],V[give,q]*np.sqrt(w),rcond=None)[0]
                    rest = V[give,q]-A@b
                    order = np.argsort(rest,kind='stable')
                    c = np.cumsum(w[order])/w.sum()
                    u = (np.arange(1,len(todo)+1)*(5**.5-1)/2)%1            # evenly over the residuals
                    out[todo,q] = np.c_[np.ones(len(todo)),V[np.ix_(todo,use)]]@b+rest[order[np.searchsorted(c,u).clip(0,len(c)-1)]]
        return replace(self,vectors=np.exp(out))

    def at(self,u):
        """The vectors at the shares u (0..1) of the population, by the first quantity from low to high: even steps of u give a stratified draw."""
        order = np.lexsort((self.vectors[:,0],))
        c = np.cumsum(self.weights[order])
        return self.vectors[order[np.searchsorted(c,np.asarray(u)*c[-1]).clip(0,len(c)-1)]]


ANY = '_any'            # a quantity every record holds: the law over it gives the weights, the hull and the sources of a whole record
SPREAD = 8              # draws of the maker's part for each record


SHARES = np.unique(np.r_[np.geomspace(1e-5,.1,100),np.linspace(.1,.9,100),1-np.geomspace(1e-5,.1,100)])


@lru_cache(maxsize=64)
def _even(n,k):
    """(shares (n,), standard normal values (n, k)) spread evenly, the same at every call."""
    from scipy.stats import qmc          # (half a second to import: only who draws pays)
    z = qmc.Sobol(k+1,seed=0).random_base2(int(np.ceil(np.log2(n))))[:n].clip(1e-5,1-1e-5)
    from scipy.special import ndtri
    return z[:,0],ndtri(z[:,1:])


class Joint:
    """Records with several quantities each: the law of every quantity in the facts it uses, and the weights in the facts of all."""

    def __init__(self,rows,quantities,facts):
        self.quantities = tuple(quantities)
        rows = [r for r in rows if any(r.get(q) for q in quantities)]
        self.laws = {q:G.Law(rows,q,facts[q]) for q in quantities}
        self.refused = {q:why for q,law in self.laws.items() if (why := law.refusal() if law.rows else 'no record gives it')}
        self.asked = [q for q in quantities if q not in self.refused]
        self.all = tuple(dict.fromkeys(f for q in self.asked for f in facts[q]))
        if not self.asked:
            return
        self.mixed = {q:self.laws[q].fit() for q in self.asked}
        self.rest = {q:{self._name(q,self.laws[q].rows[i]):float(e) for i,e in zip(m.order,m.rest)} for q,m in self.mixed.items()}
        # sources: series joined wherever they share the evidence of any quantity
        whole = [r for r in rows if any(r.get(q) for q in self.asked)]
        same = lambda r:tuple((r.get('of') or {}).get(q) or r['mpn'] for q in self.asked)
        names = [r['series'] for r in whole]
        for k in range(len(self.asked)):
            names = G._sources(names,[same(r)[k] for r in whole])
        self.whole = G.Law([{**r,'series':s,ANY:1.,'of':{ANY:same(r)}} for r,s in zip(whole,names)],ANY,self.all)
        self.fitted = self.whole.fit()
        order = np.argsort(np.unique(self.whole.s,return_inverse=True)[1],kind='stable')          # Law.fit sorts the records by source
        self.rows = [self.whole.rows[i] for i in order]
        self.R = np.array([[self.rest[q].get(self._name(q,r),np.nan) if q in self.rest else np.nan for q in self.quantities] for r in self.rows])
        self.alike = self._makers()

    def _name(self,q,r):
        return r['mpn'],r.get('bias_V') if 'bias_V' in self.laws[q].facts else None

    def _makers(self):
        """Correlation of the makers' parts of the quantities, over the makers that have both (0 for fewer than 3)."""
        names = sorted({m for q in self.asked for m in self.laws[q].makers})
        a = np.full((len(names),len(self.asked)),np.nan)
        for j,q in enumerate(self.asked):
            for m,v in zip(self.laws[q].makers,self.mixed[q].maker):
                a[names.index(m),j] = v
        R = np.eye(a.shape[1])
        for i in range(len(R)):
            for j in range(i):
                z = a[~np.isnan(a[:,[i,j]]).any(1)][:,[i,j]]
                if len(z)>2 and z.std(0).min()>1e-9:
                    R[i,j] = R[j,i] = np.corrcoef(z.T)[0,1]
        e,v = np.linalg.eigh(R)
        return v*np.sqrt(np.maximum(e,0))                   # a root of it

    def _place(self,law,corners,known,twin):
        """The facts of a law at the known ones, held in the records' hull as generic.estimate does; None where it refuses. twin: the other population
        of electrolytic cans, which answers for a part that this one's records do not reach (Law.either)."""
        x = law.design([known])[0]
        at = law.place(x,corners)
        if at is None and twin:
            other = law.place(y := law.design([twin])[0],corners)
            if other is not None:
                at = law.place(x,corners,np.inf)
                at = np.where(x!=y,x,other) if at is None else at
        return at

    def draw(self,known,twin=None):
        """(index of the record, log vectors, weights, votes) at the known facts; a Refusal where generic.estimate refuses every quantity. A bias beyond
        those the records answer for goes on from the last one by the law's own exponent, as generic.bias_loss does."""
        bias,means = known.get('bias_V'),{}
        for q in self.asked:
            law = self.laws[q]
            tries = [bias] if 'bias_V' not in law.facts else sorted({min(max(bias,G.BIASES_V[0]),G.BIASES_V[-1]),*G.BIASES_V},key=lambda v:abs(log(v/bias)))
            for v in tries:
                at = self._place(law,self.mixed[q],dict(known,bias_V=v),twin and dict(twin,bias_V=v))
                if at is not None:
                    break
            if at is None:
                continue
            means[q] = at,at@self.mixed[q].b
            if 'bias_V' in law.facts and v!=bias:
                k = law.facts.index('bias_V')+1
                means[q] = at,means[q][1]+(log(bias)-at[k])*max(self.mixed[q].b[k],0)
                known = dict(known,bias_V=v); twin = twin and dict(twin,bias_V=v)
        if not means:
            return G.Refusal(f"{', '.join(f'{f} {known[f]:.3g}' for f in self.all)}: outside what the records cover")
        at = self._place(self.whole,self.fitted,known,twin)
        votes,w = self.whole.weights(self.whole.design([known])[0] if at is None else at,self.fitted)
        if 'bias_V' in self.all:                   # a record has a row a bias: the nearest one speaks for it
            b,near = log(known['bias_V']),{}
            for i,r in enumerate(self.rows):
                d = abs(log(r['bias_V'])-b)
                if r['mpn'] not in near or d<near[r['mpn']][0]:
                    near[r['mpn']] = d,i
            keep = np.zeros(len(w),bool); keep[[i for _,i in near.values()]] = True
            w = np.where(keep,w,0)
        w = w/w.sum()
        i = np.argsort(-w,kind='stable')
        i = i[:np.searchsorted(np.cumsum(w[i]),1-1e-4)+1]                     # the last 1e-4 of the weight is many far records
        share,z = _even(len(i)*SPREAD,len(self.asked))
        normal = z@self.alike.T
        i = np.repeat(i,SPREAD)
        V = np.full((len(i),len(self.quantities)),np.nan)
        for j,q in enumerate(self.asked):
            if q in means:
                x,mean = means[q]
                from scipy.special import gammaincinv
                sd,dof = self.mixed[q].new(x)
                t = normal[:,j]*np.sqrt(dof/np.interp(share,SHARES,2*gammaincinv(dof/2,SHARES)))
                k = self.quantities.index(q)
                V[:,k] = mean+self.R[i,k]+sd*t
        ok = ~np.isnan(V).all(1)
        return i[ok],V[ok],w[i[ok]]/w[i[ok]].sum(),float(votes.sum())

    def within(self):
        """Covariance of the residuals among the records of one series: the mean over the series that have two or more."""
        n = len(self.quantities)
        S,F = np.zeros((n,n)),np.zeros((n,n))
        by = {}
        for r,v in zip(self.rows,self.R):
            by.setdefault((r['series'],r.get('bias_V')),[]).append(v)
        for v in map(np.array,by.values()):
            for a in range(n):
                for b in range(n):
                    z = v[~np.isnan(v[:,[a,b]]).any(1)][:,[a,b]]
                    if len(z)>1:
                        S[a,b] += np.cov(z.T)[0,1]; F[a,b] += 1
        return np.where(F>0,S/np.maximum(F,1),np.nan)


@lru_cache(maxsize=16)
def _units(kind,root):
    """{quantity: median log(max/typ)} over the makers' records that print both."""
    got = {}
    for path in sorted((library.Path(root)/kind).glob('*.json')):
        for name,p in library.load(path)['params'].items():
            if isinstance(p,dict) and p.get('typ',0) and p.get('max',0) and p['max']>p['typ']>0:
                got.setdefault(name,[]).append(log(p['max']/p['typ']))
    return {q:float(np.median(v)) for q,v in got.items()}


@lru_cache(maxsize=64)
def _joint(kind,same,quantities,facts,root):
    return Joint([r for r in G.rows(kind,root) if r.get('same')==same],quantities,dict(facts))


def _facts(kind,quantity,known,same,told=True):
    """The facts the law of a quantity uses, or a Refusal. told: the part is known to be of `same`."""
    usable,needed = G.LAWS[kind][quantity][0],G.needs(kind,quantity,same if told else None)
    split = same=='aluminium electrolytic' and 'general' in usable
    facts = tuple(f for f in usable if (known.get(f) or 0)>0 or split and f=='general')
    return facts if any(set(n)<=set(facts) for n in needed) else G.Refusal(f"{quantity} needs {' or '.join(' and '.join(n) for n in needed)}")


def draws(kind,facts,quantities,same=None,root=library.ROOT,shares=()):
    """The Population of the parts a text can mean, or a generic.Refusal. facts: {fact: value} as for generic.estimate; same: the kind of part within
    the class, or a tuple of them where the text leaves it open; shares: ((share, its evidence), ...) of these, equal where there is no evidence."""
    return _draws(kind,tuple(sorted((f,v) for f,v in facts.items() if v)),tuple(quantities),same if isinstance(same,tuple) else (same,),root,tuple(shares))


def _mean(within):
    """The mean of matrices over those that know each entry, nan where none does."""
    n = np.sum(~np.isnan(within),0)
    return np.where(n>0,np.nansum(within,0)/np.maximum(n,1),np.nan)


@lru_cache(maxsize=512)
def _draws(kind,facts,quantities,sames,root,shares):
    known = dict(facts)
    kinds = G.populations(kind,known,sames[0]) if len(sames)==1 and not shares else None       # an inductor's core, a MOSFET's semiconductor
    if kinds:
        sames,shares = tuple(k for k,_ in kinds[0]),tuple((v,kinds[1]) for _,v in kinds[0])
    open_ = []
    for same in sames:
        if same=='aluminium electrolytic' and not known.get('general'):
            open_ += [(same,g,f'{same}, {name}') for g,name in ((1.,'low impedance'),(G.GENERAL,'general purpose'))]
        else:
            open_.append((same,known.get('general'),same or kind.replace('_',' ')))
    comps,parts,refused,within,records = [],[],{},[],0
    for same,general,name in open_:
        k = dict(known,general=general) if general else known
        use = {q:_facts(kind,q,k,same,not kinds) for q in quantities}
        no = {q:f.reason for q,f in use.items() if isinstance(f,G.Refusal)}
        no.update({q:f'{q} is stated' for q in quantities if known.get(q)})
        ask = tuple(q for q in quantities if q not in no)
        got = G.Refusal('; '.join(no.values()))
        if ask:
            j = _joint(kind,same,ask,tuple((q,use[q]) for q in ask),root)
            no.update(j.refused)
            twin = dict(known,general=G.GENERAL*1./general) if same=='aluminium electrolytic' and not known.get('general') else None
            got = j.draw(k,twin) if j.asked else G.Refusal('; '.join(no.values()))
        if got:
            i,v,w,votes = got
            src = tuple(j.rows[k]['series'] for k in i)
            V = np.full((len(v),len(quantities)),np.nan); C = np.full((len(quantities),)*2,np.nan)
            at = [quantities.index(q) for q in ask]
            V[:,at] = v; C[np.ix_(at,at)] = j.within()
            records += len({j.rows[k]['mpn'] for k in i})
            parts.append((len(comps),src,V,w,votes)); within.append(C)
        refused.update({q:why for q,why in no.items()})
        share,basis = shares[sames.index(same)] if shares else (1/len(sames),'')
        of = [s for s,*_ in open_].count(same)                    # (the two populations of electrolytic cans halve theirs: nothing tells them)
        comps.append(Component(name,share/of,basis if of==1 else '',reason='' if got else got.reason))
    if not parts:
        return G.Refusal('; '.join(dict.fromkeys(c.reason for c in comps)))
    if kinds:                                      # as generic.estimate: no answer where the populations that give none hold too much of the parts
        for k,q in enumerate(quantities):
            silent = {sames[i] for i in range(len(sames)) if not any(p[0]==i and not np.isnan(p[2][:,k]).all() for p in parts)}
            silent -= {G.COIL} if q=='isat_A' and len(silent)<len(sames) else set()
            if silent and not G.covers(*kinds,silent):
                refused[q] = next((c.reason for s,c in zip(sames,comps) if s in silent and c.reason),refused.get(q,'outside what the records cover'))
                for p in parts:
                    p[2][:,k] = np.nan
        ok = [~np.isnan(p[2]).all(1) for p in parts]
        parts = [(p[0],tuple(s for s,o in zip(p[1],o_) if o),p[2][o_],p[3][o_]/p[3][o_].sum(),p[4]) for p,o_ in zip(parts,ok) if o_.any()]
        if not parts:
            return G.Refusal('; '.join(dict.fromkeys(refused.values())))
    total = sum(comps[k].share for k,*_ in parts)
    V = np.exp(np.concatenate([p[2] for p in parts]))
    unit = _units(kind,root)
    n = sum(p[4] for p in parts)/len(parts)
    src = tuple(s for p in parts for s in p[1])
    return Population((kind,*sames,*facts),quantities,tuple(comps),np.concatenate([np.full(len(p[1]),p[0]) for p in parts]),V,
                      np.concatenate([p[3]*comps[p[0]].share/total for p in parts]),src,n,_mean(within),
                      np.array([unit.get(q,np.nan) for q in quantities]),{q:refused.get(q,'outside what the records cover') for k,q in enumerate(quantities) if np.isnan(V[:,k]).all()},
                      f"{records} records of {len(set(src))} series, {n:.0f} votes near")
