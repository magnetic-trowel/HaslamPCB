# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Characterize a vendor MOSFET SPICE model in ngspice, the way its data sheet does.

Runs the vendor's library (PSpice syntax, ngspice compatibility mode psa; the only edits,
in a temporary copy, write `.param name value` as `name=value`, a diode's `{area}` as
`area={area}` and a capacitor model's VC1, VC2 as a C(V) expression, which ngspice needs) and measures on-resistance, threshold, capacitances, gate charge and the body diode.
Every number is a magnitude: for a P-channel part VDS, VGS and ID are applied
negative and reported positive, as partlib records store them.

Run `python spicefet.py LIB SUBCKT N|P ID_A VDS_V [VGS_V ...]` to print the figures, or
`python spicefet.py --record RECORD.json LIB SUBCKT [PINS]` to measure at the record's own test
conditions and store them there (names contain `_model`, method `model`). ngspice comes from
PATH or NGSPICE. LIB is a local copy; vendor model files are never committed.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import _haslam  # noqa: F401
import modelcheck
import json
import os
import re
import subprocess
import sys
import numpy as np

# gmin decides where the floating node between two diodes of some models settles, and with it their capacitance. 1e-12 is the
# default of PSpice, for which these models are written. A value counts only where a run with another gmin and other tolerances agrees.
OPTIONS = '.options gmin=1e-12 abstol=1e-12 reltol=1e-5 itl1=500 itl2=500'
OTHERS = '.options gmin=1e-11 abstol=1e-13 reltol=1e-6 itl1=500 itl2=500','.options gmin=1e-13 abstol=1e-12 reltol=1e-5 itl1=500 itl2=500'
BREAKDOWN = 250e-6   # A, the drain current at which data sheets define V(BR)DSS: from there on a capacitance means nothing


def _voltage_capacitors(text):
    """PSpice `Cx a b MODEL value` with VC1, VC2 in `.model MODEL CAP` as an ngspice C(V) expression."""
    models = {}
    for name,body in re.findall(r'(?im)^\.model[ \t]+(\w+)[ \t]+cap[ \t]*\(([^)]*)\)',text):
        k = {a.upper():float(b) for a,b in re.findall(r'(\w+)\s*=\s*([-+.\deE]+)',body)}
        if set(k)-{'VC1','VC2'}:
            raise ValueError(f'capacitor model {name}: {sorted(k)} not handled')
        models[name.upper()] = (k.get('VC1',0.),k.get('VC2',0.))
    def card(m):
        if m[4].upper() not in models:
            return m[0]
        c1,c2 = models[m[4].upper()]
        v = f'V({m[2]},{m[3]})'
        return f'{m[1]} {m[2]} {m[3]} C={{({m[5].strip("{}")})*(1+({c1!r})*{v}+({c2!r})*{v}*{v})}}'
    return re.sub(r'(?im)^(c\w*)[ \t]+(\w+)[ \t]+(\w+)[ \t]+([a-z_]\w*)[ \t]+(\S+)[ \t]*$',card,text)


def _ohmic(text):
    """PSpice adds a MOS model's RD and RS (ohm, not scaled by width) outside a BSIM3 channel; ngspice's BSIM3 has
    neither and drops them. Move them to resistors in the element cards."""
    models = {}
    for name,body in re.findall(r'(?ims)^\.model[ \t]+(\w+)[ \t]+[np]mos\b(.*?)(?=^[^+\s]|\Z)',text):
        if re.search(r'(?i)\blevel\s*=\s*7\b',body):
            r = {k.lower():float(v) for k,v in re.findall(r'(?i)\b(R[DS])[ \t]*=[ \t]*([-+.\deE]+)',body)}
            if any(r.values()):
                models[name.upper()] = (r.get('rd',0.),r.get('rs',0.))
    def card(m):
        if m[6].upper() not in models:
            return m[0]
        (rd,rs),name,d,s = models[m[6].upper()],m[1],m[2],m[4]
        out = [f'{name} {name}_d {m[3]} {name}_s {m[5]} {m[6]}{m[7]}']
        return '\n'.join(out+[f'R{name}_{k} {name}_{k} {n} {max(r,1e-9)!r}' for k,n,r in (('d',d,rd),('s',s,rs))])
    return re.sub(r'(?im)^(m\w*)[ \t]+(\w+)[ \t]+(\w+)[ \t]+(\w+)[ \t]+(\w+)[ \t]+(\w+)(.*)$',card,text)


def shared(x,y,at):
    """The value at `at` of samples some of which are failed operating points; nan where it cannot be told.

    Samples on one smooth curve, however steep, are taken as they are. Otherwise the value is on the straight line (y
    logarithmic) that more than half of them share within 0.2 %."""
    x,y = np.asarray(x,float),np.log(np.maximum(y,1e-18))
    if np.abs(np.diff(y,2)).max()<.01:
        return float(np.exp(np.interp(at,x,y)))
    lines = [np.abs(y-y[i]-(y[j]-y[i])/(x[j]-x[i])*(x-x[i]))<.002 for i in range(len(x)) for j in range(i+1,len(x)) if x[j]-x[i]>.3*np.ptp(x)]
    on = max(lines,key=np.sum)
    return float(np.exp(np.polyfit(x[on]-at,y[on],1)[1])) if on.sum()>len(x)/2 else float('nan')


def _median(tables):
    """The median of each place of some tables, without the nan in them."""
    t = np.array(tables)
    return np.array([[np.median(q) if len(q := t[:,i,j][~np.isnan(t[:,i,j])]) else np.nan for j in range(t.shape[2])] for i in range(t.shape[1])])


def gmin_said(x,off,unit='V'):
    """What a curve says of its dependence on gmin, '' where no other gmin moves a point by more than 2 %. off: a row per point, a column per OTHERS."""
    off = np.asarray(off,float)
    beyond = [a for a,q in zip(x,off) if np.nanmax(np.abs(q),initial=0)>.02]
    if not beyond:
        return ''
    says = []
    for k,o in enumerate(OTHERS):
        q = off[:,k][~np.isnan(off[:,k])]
        if len(q):
            says.append(f"{q[np.abs(q).argmax()]:+.1%} with {re.search('1e-[0-9]+',o)[0]}")
    where = f'at {beyond[0]:.4g} {unit}' if len(beyond)==1 else f'between {beyond[0]:.4g} and {beyond[-1]:.4g} {unit}'
    return f"the simulated value depends on the gmin of the simulation, here {re.search('1e-[0-9]+',OPTIONS)[0]}: by up to "+' and '.join(says)+f'; more than 2 % {where}'


def gmin_used(options,others):
    """What a curve run with other options than OPTIONS says of it, '' with those. others: {options: by what share the charge differs there, None where
    ngspice did not finish the run}; the run stands in the curve because one of them agrees."""
    if options==OPTIONS:
        return ''
    named = lambda o: re.search('1e-[0-9]+',o)[0]+(', which the other model curves use,' if o==OPTIONS else '')
    failed = [named(o) for o,q in others.items() if q is None]
    off = {o:q[np.abs(q).argmax()] for o,q in others.items() if q is not None}
    says = ['ngspice does not finish this run with '+' or with '.join(failed).rstrip(',')] if failed else []
    says += [f'with {named(o)} the charge differs by up to {q:+.1%}' for o,q in off.items() if abs(q)>=.02]
    says += ['with '+' and '.join(named(o) for o,q in off.items() if abs(q)<.02)+' the charge agrees within 2 %']
    return f"run with a gmin of {named(options)}: {'; '.join(says)}"


class UnreadableModel(RuntimeError):
    """A model ngspice cannot run at all."""


class Fet:
    """One subcircuit. `pins` is the node order of its .subckt line, e.g. 'DGS', 'DGST' with a temperature pin or 'DGSK' with a source sense pin."""
    def __init__(self,lib,name,polarity,pins='DGS'):
        if polarity not in ('N','P'):
            raise ValueError('polarity must be N or P')
        text = Path(lib).read_text(encoding='latin-1')
        if re.search(r'(?i)\blevel[ \t]*=[ \t]*6\b',text) and re.search(r'(?i)\bNPEAK\b',text):
            raise UnreadableModel(f'{name}: PSpice MOSFET level 6 (BSIM3 version 2), which ngspice does not have')
        text = re.sub(r'(?im)^(\s*\.param\s+\w+)[ \t]+(?=[^=\s])',r'\1=',text)
        text = re.sub(r'(?im)^(d\w*(?:[ \t]+\w+){3}[ \t]+)(?=\{)',r'\1area=',text)
        text = re.sub(r'(?im)^(?=released by:)','* ',text)   # one TI file lost the comment star here
        text = re.sub(r'(?i)\bCB[DS][ \t]*=[ \t]*0(?=\s)','',text)   # zero junction capacitances ngspice's BSIM3 has no parameter for
        self.text = _voltage_capacitors(_ohmic(text))
        self.name,self.pins = name,pins
        self.sign = 1 if polarity=='N' else -1

    def instance(self,**node):
        # T is a pin some onsemi models have for the junction temperature, one volt per degree.
        heat = '\nBtj tj 0 V=temper' if 'T' in self.pins else ''
        return 'X1 '+' '.join('tj' if p=='T' else node['S' if p=='K' else p] for p in self.pins)+' '+self.name+heat

    def run(self,cards,control,temperature=25.,timeout=120,options=None):
        """Run one deck and return the columns `wrdata out.txt` saved."""
        deck = '\n'.join(['fet','.include fet.lib',f'.temp {temperature}',options or OPTIONS,*cards,
                          '.control','set wr_singlescale','set numdgt=12',*control,'quit','.endc','.end',''])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder/'.spiceinit').write_text('set ngbehavior=psa\n')
            (folder/'fet.lib').write_text(self.text,encoding='latin-1')
            (folder/'fet.cir').write_text(deck)
            try:
                p = subprocess.run([os.environ.get('NGSPICE','ngspice'),'-b','fet.cir'],cwd=folder,
                                   capture_output=True,text=True,timeout=timeout)
            except subprocess.TimeoutExpired:
                raise RuntimeError(f'{self.name}: ngspice did not finish in {timeout} s') from None
            out = folder/'out.txt'
            if not out.exists():
                raise RuntimeError(f'{self.name}: ngspice gave no data\n'+(p.stdout+p.stderr)[-1500:])
            return np.loadtxt(out,ndmin=2).T

    def on_resistance(self,vgs,current,temperature=25.):
        """VDS/ID in ohm at a drain current, each gate voltage on its own."""
        return np.array([self._drop(1,v,current,temperature)/current for v in vgs])

    def threshold(self,current=250e-6,temperature=25.):
        """VGS with gate tied to drain at the data-sheet threshold current."""
        # Some models settle at a false point where the channel is off, and in some a sweep turns on up to a tenth late or early. So the value
        # is that of one operating point, where the same voltage forced with other options carries the current and a sweep turns on near it.
        s,fet = self.sign,self.instance(D='d',G='d',S='0')
        def point(source,save,options):
            try:
                return s*self.run([fet,source],['op',f'wrdata out.txt {save}'],temperature,timeout=30,options=options)[-1][-1]
            except RuntimeError:
                return float('nan')
        def swept(options):
            try:
                r = self.run([fet,'Vd d 0 0'],[f'dc Vd 0 {s*10} {s*.01}','wrdata out.txt i(vd)'],temperature,timeout=60,options=options)
            except RuntimeError:
                return float('nan')
            v,i = np.abs(r[0]),-s*r[-1]
            below = np.flatnonzero(i<current)
            if not len(below) or below[-1]+1==len(v):       # the sweep often stops early
                return float('nan')
            k = below[-1]+1
            return float(np.interp(current,i[k-1:k+1],v[k-1:k+1]))
        every = OPTIONS,*OTHERS
        for options in every:
            v = point(f'Id 0 d {s*current}','v(d)',options)
            if v==v and any(abs(-point(f'Vd d 0 {s*v}','i(vd)',o)/current-1)<.03 for o in every if o!=options) and any(abs(swept(o)/v-1)<.15 for o in every):
                return v
        return float('nan')

    def body_diode(self,currents,temperature=25.):
        """VSD in V, gate tied to source."""
        return np.array([self._drop(-1,0.,i,temperature) for i in currents])

    def _drop(self,way,vgs,current,temperature):
        """|VDS| at a drain current; way -1 is the body diode.

        Every way of solving settles at a false voltage in some models, a few percent to thousands of percent off, at
        scattered biases, and a single operating point is often a percent off. So a value counts only where another way of
        solving, with other options, agrees within 0.2 %: the current swept up from zero, the voltage swept up from zero, one
        operating point at the full current, and last that voltage forced. nan where none do."""
        s,found = self.sign*way,[]
        fet = self.instance(D='d',G='g',S='0')
        def forced(control,options):
            return s*self.run([fet,f'Vg g 0 {self.sign*vgs}',f'Id 0 d {s*current}'],[control,'wrdata out.txt v(d)'],temperature,timeout=20,options=options)[-1][-1]
        ways = (lambda o: forced(f'dc Id 0 {s*current} {s*current/200}',o)),(lambda o: self._swept(way,vgs,current,temperature,o)),(lambda o: forced('op',o))
        def carries(v,options):
            """Whether this voltage, forced, carries the current."""
            try:
                i = -s*self.run([fet,f'Vg g 0 {self.sign*vgs}',f'Vd d 0 {s*v}'],['op','wrdata out.txt i(vd)'],temperature,timeout=20,options=options)[-1][-1]
            except (RuntimeError,IndexError):
                return False
            return abs(i/current-1)<.002
        for k,options in ((0,OPTIONS),(1,OTHERS[0]),(0,OTHERS[0]),(1,OPTIONS),(2,OPTIONS),(2,OTHERS[0])):
            try:
                v = ways[k](options)
            except (RuntimeError,IndexError):
                continue
            if 0<v<=10:                                # above 10 V: avalanche
                for u,j,used in found:
                    if j!=k and used!=options and abs(v/u-1)<.002:
                        return u
                found.append((v,k,options))
        return next((v for v,_,used in found if carries(v,OTHERS[0] if used==OPTIONS else OPTIONS)),float('nan'))

    def _swept(self,way,vgs,current,temperature,options=None):
        """|VDS| at a drain current, from a sweep of the drain voltage away from zero; way -1 is the body diode. nan where 10 V do not reach the current, or where the model carries it
        at zero volt (no transistor does: ngspice settled at a false point)."""
        s = self.sign
        for top in (.1,1.,3.,10.):
            r = self.run([self.instance(D='d',G='g',S='0'),f'Vg g 0 {s*vgs}','Vd d 0 0'],
                         [f'dc Vd 0 {s*way*top} {s*way*top/400}','wrdata out.txt i(vd)'],temperature,options=options)
            v,i = np.abs(r[0]),np.maximum.accumulate(-s*way*r[-1])
            if i[0]>=current:
                return float('nan')
            if i[-1]>=current:
                k = int(np.argmax(i>=current))
                return float(np.interp(current,i[k-1:k+1],v[k-1:k+1]))
        return float('nan')

    def _admittances(self,v,options=None,frequency=1e5):
        """(Ciss, Coss, Crss) in F, with their signs, and the DC drain current in A at one drain bias, VGS = 0."""
        w,got = 2*np.pi*frequency,[]
        for ac_d,ac_g in ((1,0),(0,1)):
            r = self.run([self.instance(D='d',G='g',S='0'),f'Vd d 0 dc {self.sign*v} ac {ac_d}',f'Vg g 0 dc 0 ac {ac_g}'],
                         ['op',f'ac lin 1 {frequency} {frequency}','wrdata out.txt i(vd) i(vg) op1.i(vd)'],timeout=20,options=options)
            if len(r)!=6:
                raise RuntimeError(f'{self.name}: ngspice stopped before the small-signal run')
            got.append([float(q[-1]) for q in r])
        (_,_,d,_,g,i),(_,_,_,_,gate,_) = got                # imaginary parts of the currents into the two sources
        return np.array([-gate,-d,g])/w,abs(i)

    def _capacitance(self,v,nudges=(0,1e-3,-1e-3,5e-3)):
        """(Ciss, Coss, Crss) at one drain bias. nan where they have the wrong sign, where the drain conducts, or where neither a higher nor a lower gmin gives
        the same within 5 %; `self.spread[v]` is by what share each of the OTHERS differs; `self.conducting` collects the biases where it conducts, `self.negative` tells of a wrong sign."""
        for nudge in nudges:                                # a few biases have no operating point; next to them there is one
            try:
                c,i = self._admittances(v+nudge)
                break
            except RuntimeError:
                continue
        else:
            return (float('nan'),)*3
        if i>BREAKDOWN:
            self.conducting.append(v)
            return (float('nan'),)*3
        if min(c)<=0:
            self.negative = True
        else:
            off = np.full((len(OTHERS),3),np.nan)
            for k,options in enumerate(OTHERS):
                for n in dict.fromkeys((nudge,*nudges)):
                    try:
                        off[k] = self._admittances(v+n,options)[0]/c-1
                        break
                    except RuntimeError:
                        pass
            self.spread[v] = off
            if (np.abs(off).max(axis=1)<.05).any():         # false for nan
                return tuple(c)
        return (float('nan'),)*3

    def capacitances(self,vds):
        """(Ciss, Coss, Crss) in F at VGS = 0 for each drain bias, nan where the model gives no believable one. `self.conducting` is where the
        drain carries more than BREAKDOWN, `self.above_zero` tells that the values at 0 V are those just above it.
        `self.spread` tells how far each value moves with gmin."""
        self.conducting,self.above_zero,self.negative,self.spread = [],False,False,{}
        rows = [self._capacitance(v) for v in vds]
        # A few biases settle at a false point. Where a value is missing, off the line through its neighbours, or has only one, the
        # same is measured at 25 biases within 1.5 % of it, and `shared` takes the value most of them have. A real step in the curve stays.
        first = list(rows)
        for k in range(len(rows)):
            if not vds[k] or vds[k] in self.conducting:
                continue
            if 0<k<len(rows)-1:
                a,b,c = (np.log(first[j]) for j in (k-1,k,k+1))
                if np.abs(b-a-(c-a)*(vds[k]-vds[k-1])/(vds[k+1]-vds[k-1])).max()<=.02:     # false for nan too
                    continue
            near = [(v,q) for v in vds[k]*np.linspace(.985,1.015,25) if (q := self._capacitance(v,(0,)))[0]==q[0]]
            if near:
                self.spread[vds[k]] = _median([self.spread[v] for v,_ in near])
            rows[k] = (float('nan'),)*3
            if len(near)>12:
                x,ys = np.array([v for v,_ in near]),np.array([y for _,y in near]).T
                rows[k] = tuple(shared(x,y,vds[k]) for y in ys)
                if any(q!=q for q in rows[k]):
                    rows[k] = (float('nan'),)*3
        self.conducting = sorted(v for v in vds if v in self.conducting)
        for v in vds:                                       # one failed operating point of a neighbour is no dependence on gmin
            if v and v in self.spread and np.nanmax(np.abs(self.spread[v]),initial=0)>.05:
                for w in v*np.array([.992,.996,1.004,1.008]):
                    self._capacitance(w,(0,))
                self.spread[v] = _median([self.spread[w] for w in v*np.array([.992,.996,1.,1.004,1.008]) if w in self.spread])
        # Some models switch a capacitance at exactly 0 V: the value just above counts there. In a few it is still on the way at 1 mV.
        if len(rows) and not vds[0]:
            above = self._capacitance(1e-3)
            if not np.abs(np.log(np.array(above)/rows[0])).max()<=.02:
                rows[0],self.above_zero = above,True
                self.spread[vds[0]] = self.spread.get(1e-3,np.full((len(OTHERS),3),np.nan))
            if not np.abs(np.log(np.array(self._capacitance(1e-2))/rows[0])).max()<=.05:
                rows[0],self.above_zero = (float('nan'),)*3,False
        out = np.array(rows).T
        # Where every point nearby is false the median is false too: Crss jumps up and comes back
        # below its last value. nan there; a rise that stays (superjunction) is the model's own.
        crss,last = out[2],0
        for k in range(last+1,len(rows)):
            if crss[last]!=crss[last]:
                last = k
            elif crss[k]>1.05*crss[last] and (crss[k+1:]<=crss[last]).any():
                out[:,k] = np.nan
            elif crss[k]==crss[k]:
                last = k
        # Coss only falls with the drain voltage: a value under half of the next one is false.
        for k in range(1,len(rows)-1):
            if out[1][k]<.5*out[1][k+1]:
                out[:,k] = np.nan
        return out

    def gate_charge(self,vds,current,vmax,ig=1e-3,charge=400e-9):
        """(charge in C, VGS in V): constant gate current, clamped inductive load at vds. The first run that another one, with a
        different gmin, follows within 2 % on the way up. A run that jumps counts as failed: ngspice gave up on a time step there.
        `self.charge_spread` is then (VGS, by what share the charge differs in each of the OTHERS, nan where that run failed),
        `self.charge_gmin` what the curve says when the run is not the one with the gmin of all other curves."""
        at,runs,tried,why = vmax*np.array([.25,.5,.75,1.]),[],[],None
        for options in (OPTIONS,*OTHERS,OPTIONS.replace('1e-12','1e-10',1)):
            if len(runs)>len(OTHERS):
                break
            tried.append(options)
            try:
                q,v = self._gate_charge(vds,current,vmax,ig,charge,options)
                if np.diff(v).max()>.1*vmax:
                    raise RuntimeError(f'{self.name}: the run jumps over the gate plateau')
                runs.append((options,np.interp(at,np.maximum.accumulate(v),q),(q,v)))
            except RuntimeError as e:
                why = why or e
        for k,(options,y,first) in enumerate(runs):
            if any(np.abs(other/y-1).max()<.02 for _,other,_ in runs[k+1:]):
                by = {o:other/y-1 for o,other,_ in runs if o!=options}
                self.charge_spread = at,np.array([by.get(o,np.full(len(at),0. if o==options else np.nan)) for o in OTHERS]).T
                self.charge_gmin = gmin_used(options,{o:by.get(o) for o in tried if o!=options})
                return first
        raise RuntimeError(f'{self.name}: the gate charge depends on the smallest conductance (gmin) of the simulation') if len(runs)>1 else why

    def _gate_charge(self,vds,current,vmax,ig,charge,options=None,hold=False):
        """One run. A floating gate has no bias of its own, and gmin or some models lift it above zero. Then the run is repeated with
        the gate held at 0 V until the current starts."""
        s,end = self.sign,charge/ig
        # Scaled tolerances: the vendor tables multiply 1e15-sized gains, which stall tighter ones.
        r = self.run([self.instance(D='d',G='g',S='0'),f'Ig 0 g pwl(0 0 {end/1000} {s*ig})',f'Vdd vdd 0 {s*vds}',
                      f'Iload vdd d {s*current}','Dc '+('d vdd' if s>0 else 'vdd d')+' clamp',
                      '.model clamp d(is=1e-6 n=.3 rs=1m)','Rg g 0 1e9',
                      *(['Vhold hold 0 pwl(0 1 '+f'{end/2000} 1 {end/1000} 0)','Shold g 0 hold 0 shold','.model shold sw(vt=.5 vh=0 ron=.1 roff=1e12)'] if hold else []),
                      '.options method=gear reltol=1e-3 abstol=1e-6 vntol=1e-4 chgtol=1e-12'],
                     [f'tran {end/2000} {end} 0 {end/2000}','wrdata out.txt v(g)'],options=options)
        t,v = r[0],s*r[-1]
        if not hold and v[0]>1e-3*vmax:
            return self._gate_charge(vds,current,vmax,ig,charge,options,True)
        if v.max()<vmax:
            raise RuntimeError(f'{self.name}: gate charge run ended at {t[-1]*ig*1e9:.3g} nC, {v[-1]:.3g} V')
        stop = int(np.argmax(v>=vmax))
        return t[:stop+1]*ig,v[:stop+1]


def charge_of(x,c):
    """Integral of a capacitance over its bias; nan where more than a tenth of the points are missing, or two in a row, or one at an end."""
    gone = c!=c
    if gone.mean()>.1 or gone[0] or gone[-1] or (gone[1:]&gone[:-1]).any():
        return float('nan')
    x,c = x[~gone],c[~gone]
    return float(np.sum((c[1:]+c[:-1])*np.diff(x))/2)


def capacitance_notes(fet,vds,crss,where):
    """What the last run of `fet.capacitances(vds)` left out or took elsewhere."""
    notes,gone = [],[v for v,c in zip(vds,crss) if c!=c and v not in fet.conducting]
    if fet.above_zero and crss[0]==crss[0]:
        notes.append(f'{where}: the model capacitances at 0 V are taken at 1 mV, just above it, because the model gives none or other ones at exactly 0 V.')
    if fet.conducting:
        notes.append(f'{where}: the model breaks down below its rating: its drain carries more than {BREAKDOWN*1e6:g} uA from {fet.conducting[0]:.4g} V on, so no model capacitance is recorded there.')
    if gone:
        notes.append(f'{where}: no believable model capacitance at '+', '.join(f'{v:.4g}' for v in gone)+' V, so none is recorded there.')
    return notes


def measure(record,fet,src,where):
    """(params, curves, notes) of the model at the record's own test conditions."""
    from haslam.parts.switches import condition
    p,run = record['params'],where+' run in ngspice (spicefet.py)'
    params,curves,notes = {},{},[]
    def param(name,value,cond):
        if value!=value:
            raise RuntimeError(f'{where}: no value for {name}')
        params[name] = dict(typ=float(f'{value:.4g}'),cond=cond,method='model',src=src,loc=run)
    def curve(name,x,y,xs,ys,cond):
        pts = []
        for a,b in zip(xs,ys):
            a,b = float(f'{a:.4g}'),float(f'{b:.4g}')
            if b==b and (not pts or a>pts[-1][0]):       # b is nan where the channel cannot carry the current
                pts.append([a,b])
        curves[name] = dict(x=x,y=y,points=pts,cond=cond,method='model',src=src,loc=run)
    rated = {}
    for k in sorted(p):
        v,i = condition(p[k],'V_?GS'),condition(p[k],'I_?DS?') if k.startswith('rds_on') else None
        if k.startswith('rds_on') and 'model' not in k and v and i and 'TJ 125' not in p[k]['cond']:
            rated[v] = (k,i)
    top = p['vgs_max_V']['max']
    _,current = rated[max(rated)]
    for v,(k,i) in rated.items():
        param(k.replace('_mohm','_model_mohm'),1e3*fet.on_resistance([v],i)[0],f'VGS {v:g} V, ID {i:g} A, 25 C')
    vth = p['vgs_th_V'].get('max',p['vgs_th_V'].get('typ'))
    # From the first gate voltage above the largest rated threshold to the rating.
    vgs = [v for v in np.arange(.5,top+.01,.5) if v>vth and v>=.6*min(rated)]
    for t in (25,125):
        curve(f'rds_on_vs_vgs_model_{t}C','vgs_V','rds_on_mohm',vgs,1e3*fet.on_resistance(vgs,current,t),f'ID {current:g} A, {t} C')
    temps = [-50,-25,0,25,50,75,100,125,150]
    v = min(rated)
    r = np.array([fet.on_resistance([v],rated[v][1],t)[0] for t in temps])
    curve('rds_on_vs_temperature_model','tj_C','rds_on_ratio',temps,r/r[3],f'VGS {v:g} V, ID {rated[v][1]:g} A, relative to 25 C')
    m = re.search(r'I_?DS?\s*=?\s*([\d.]+)\s*[uµμ]A',p['vgs_th_V']['cond'])
    i = float(m[1]) if m else 250.
    turn_on = fet.threshold(i*1e-6)
    if turn_on<.3*p['vgs_th_V'].get('typ',vth):
        notes.append(f'{where}: the model carries {i:g} uA already at {turn_on:.2g} V with the gate tied to the drain, far below its turn-on, so no threshold is recorded; it leaks when it should be off.')
    else:
        param('vgs_th_model_V',turn_on,f'VGS = VDS, ID {i:g} uA, 25 C')
    diode = np.geomspace(.01,1,9)*current
    for t in (25,125):
        vsd = fet.body_diode(diode,t)
        drawn = record['curves'].get(f'body_diode_{t}C')
        if drawn and drawn['x']=='vsd_V':
            x,y = np.array(sorted(drawn['points'],key=lambda q:q[1])).T
            inside = (diode>=y[0])&(diode<=y[-1])
            off = np.abs(vsd/np.interp(diode,y,x)-1)[inside]
        else:
            off = np.zeros(1)
        if np.isnan(vsd).any() or (off.size and off.max()>.5):      # ngspice settles some behavioural diodes at a false operating point
            notes.append(f'{where}: ngspice gives no credible body diode at {t} C with this model ('+('no operating point below 10 V' if np.isnan(vsd).any() else
                         f'up to {off.max():.0%} off the data sheet curve')+'), so none is recorded; use the data sheet curve.')
            continue
        curve(f'body_diode_vf_model_{t}C','if_A','vsd_V',diode,vsd,f'VGS 0 V, {t} C')
    rating = p['vds_max_V']
    rating = rating.get('max',rating.get('min',rating.get('typ')))
    vds = sorted({0.,.25,.5,1.,1.5,2.,3.,4.,5.,6.,8.,*np.linspace(10,.95*rating,12),*(range(12,60,4) if rating>200 else ())} if rating>10 else np.linspace(0,.95*rating,16))
    ciss,coss,crss = fet.capacitances(vds)*1e12
    if np.isnan(crss).all():
        notes.append(f'{where}: the model gives no believable capacitances'+(' (some are negative)' if fet.negative else '')+', so none is recorded, and no switching charge was taken from it. Do not use it for switching loss.')
        return params,curves,notes+disagreements(p,params,where)
    notes += capacitance_notes(fet,vds,crss,where)
    if np.nanmin(coss)<.01*np.nanmin(ciss) and np.nanmax(coss)<.05*np.nanmax(ciss):
        notes.append(f'{where}: the model has no usable output or reverse capacitance (Coss {np.nanmax(coss):.2g} pF against Ciss '
                     f'{np.nanmax(ciss):.4g} pF), so no switching charge was taken from it. Do not use it for switching loss.')
        return params,curves,notes+disagreements(p,params,where)
    over = [v for v,a,b in zip(vds,coss,crss) if v>=1 and b>1.1*a]
    if over:
        notes.append(f'{where}: the reverse capacitance of the model is larger than its output capacitance from {over[0]:.4g} V on, which no real transistor '
                     'shows (Coss contains Crss). Use the data sheet capacitances for switching loss.')
    for n,(name,y) in enumerate((('ciss',ciss),('coss',coss),('crss',crss))):
        curve(f'{name}_vs_vds_model','vds_V',name+'_pF',vds,y,'VGS 0 V, 100 kHz, 25 C')
        kept = [v for v,c in zip(vds,y) if c==c]
        said = gmin_said(kept,[fet.spread[v][:,n] for v in kept])
        if said:
            curves[f'{name}_vs_vds_model']['uncertainty'] = said
    v = condition(p.get('qoss_nC',{}),'V_?D[SD]')
    if v:
        # A superjunction Coss falls a hundredfold within the first tens of volts.
        x = np.linspace(0,v,41) if v<=100 else np.unique(np.concatenate([v*np.linspace(0,1,51)**2,np.linspace(10,60,26)]))
        c = fet.capacitances(x)[1]
        if c[0]!=c[0]:                                      # nothing believable at 0 V itself
            x[0],c[0] = 1e-2,fet._capacitance(1e-2)[1]
        q = charge_of(x,c)
        if q==q:
            param('qoss_model_nC',q*1e9,f'VDS 0 to {v:g} V, VGS 0 V, integral of the simulated Coss')
        else:
            notes.append(f'{where}: too much of the simulated Coss below {v:g} V is missing, so no output charge is recorded.')
    q = p.get('qg_10V_nC',p.get('qg_nC',{}))
    v,i = condition(q,'V_?D[SD]'),condition(q,'I_?DS?') or current
    if v:
        full = min(top,max(10.,max(rated)))
        charge,at = 4*q.get('typ',q.get('max'))*1e-9,''
        try:
            Q,V = fet.gate_charge(v,i,full,charge=charge)
        except RuntimeError:
            try:
                Q,V = fet.gate_charge(v,i,full,ig=.1,charge=charge)
            except RuntimeError as e:
                return params,curves,notes+[f'{where}: ngspice gives no credible gate charge with this model ({e}), so none is recorded.']+disagreements(p,params,where)
            at = ', gate current 100 mA'
            notes.append(f'{where}: a 1 mA gate current does not reach {full:g} V within four times the rated charge (the model leaks or stores '
                         'charge slowly beside the gate), so the simulated gate charge was taken at 100 mA.')
        g = condition(q,'VGS') or max(rated)
        got = float(np.interp(g,V,Q))/(charge/4)
        if at and abs(got-1)>.4:
            notes = [n for n in notes if '1 mA gate current' not in n]+[f'{where}: ngspice gives no credible gate charge with this model (at '
                     f'100 mA it gives {got:.0%} of the rated charge), so none is recorded.']
            return params,curves,notes+disagreements(p,params,where)
        pick = np.unique(np.searchsorted(V,np.linspace(0,full,41)).clip(0,len(V)-1))
        curve('gate_charge_model','gate_charge_nC','vgs_V',Q[pick]*1e9,V[pick],f'VDS {v:g} V, ID {i:g} A, 25 C{at}')
        said = fet.charge_gmin or gmin_said(*fet.charge_spread)
        if said:
            curves['gate_charge_model']['uncertainty'] = said
        named = condition(p['qg_nC'],'VGS') or min(rated)
        for g in {named,*rated}:
            param(('qg_model_nC' if g==named else 'qg_'+(f'{g:g}V' if g%1==0 else f'{g:g}'.replace('.','V'))+'_model_nC'),1e9*float(np.interp(g,V,Q)),f'VDS {v:g} V, ID {i:g} A, VGS 0 to {g:g} V{at}')
    return params,curves,notes+disagreements(p,params,where)


def disagreements(rated,params,where,limit=modelcheck.LIMIT):
    """A note naming each typical value the model misses by more than `limit`, the one of the model's curves."""
    out = []
    for k,v in params.items():
        limits = rated.get(k.replace('_model',''),{})
        r = limits.get('typ')
        if r is None and not limits.get('min',v['typ'])<=v['typ']<=limits.get('max',v['typ']):
            out.append(f"{k.replace('_model','')} {v['typ']:g} against limits of "+' and '.join(f'{limits[n]:g} {n}' for n in ('min','max') if n in limits))
        if r and abs(v['typ']/r-1)>limit:
            out.append(f"{k.replace('_model','')} {v['typ']:g} against {r:g} ({v['typ']/r-1:+.0%})")
    return [f'{where}: the simulated model and the data sheet disagree on '+('' if any('limits' in o for o in out) else 'typical ')+'values: '+', '.join(out)+'. The solver uses the data sheet.'] if out else []


def store(path,lib,name,pins='DGS'):
    from haslam.parts import library as partlib
    path = Path(path)
    record = json.loads(path.read_text(encoding='utf-8'))
    src = [s['id'] for s in record['sources'] if s['kind']=='model']
    if len(src)!=1:
        raise ValueError(f'{path}: one model source expected, found {src}')
    try:
        params,curves,notes = measure(record,Fet(lib,name,record['polarity'],pins),src[0],Path(lib).name)
    except UnreadableModel as e:
        params,curves,notes = {},{},[f'{Path(lib).name}: not run, nothing here is simulated: {e}.']
    record['params'].update(params)
    record['curves'].update(curves)
    record['notes'] = [n for n in record.get('notes',[]) if n not in notes and not n.startswith(f'{Path(lib).name}: the simulated')]+notes
    record['ambiguities'] = [q for q in record.get('ambiguities',[]) if not q['says'].startswith(f'{Path(lib).name}: the simulated')]   # annotate moves the note there
    record = partlib.annotate(record)
    record = modelcheck.state(record)
    if partlib.check(record,path):
        raise ValueError(partlib.check(record,path))
    partlib.write(path,record)
    print(record['mpn'],{k:v['typ'] for k,v in params.items()},notes)


def main(argv):
    if argv[0]=='--record':
        return store(*argv[1:])
    lib,name,polarity = argv[:3]
    current,vds = float(argv[3]),float(argv[4])
    vgs = [float(v) for v in argv[5:]] or [4.5,10.]
    f = Fet(lib,name,polarity)
    q,v = f.gate_charge(vds,current,max(vgs))
    c = f.capacitances([vds])[:,0]
    print(json.dumps(dict(
        rds_on_mohm={str(g):round(1e3*r,4) for g,r in zip(vgs,f.on_resistance(vgs,current))},
        rds_on_125C_mohm={str(g):round(1e3*r,4) for g,r in zip(vgs,f.on_resistance(vgs,current,125.))},
        vgs_th_V=round(f.threshold(),4),vsd_V=round(float(f.body_diode([current])[0]),4),
        ciss_pF=round(c[0]*1e12,1),coss_pF=round(c[1]*1e12,1),crss_pF=round(c[2]*1e12,2),
        qg_nC={str(g):round(1e9*float(np.interp(g,v,q)),2) for g in vgs}),indent=1))


if __name__=='__main__':
    main(sys.argv[1:])
