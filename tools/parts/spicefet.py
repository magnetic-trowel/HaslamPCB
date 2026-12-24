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
import json
import os
import re
import subprocess
import sys
import numpy as np

OPTIONS = '.options gmin=1e-14 abstol=1e-12 reltol=1e-5 itl1=500 itl2=500'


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


class Fet:
    """One subcircuit. `pins` is the node order of its .subckt line, e.g. 'DGS', or 'DGST' with a temperature pin."""
    def __init__(self,lib,name,polarity,pins='DGS'):
        if polarity not in ('N','P'):
            raise ValueError('polarity must be N or P')
        text = Path(lib).read_text(encoding='latin-1')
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
        return 'X1 '+' '.join('tj' if p=='T' else node[p] for p in self.pins)+' '+self.name+heat

    def run(self,cards,control,temperature=25.,timeout=120):
        """Run one deck and return the columns `wrdata out.txt` saved."""
        deck = '\n'.join(['fet','.include fet.lib',f'.temp {temperature}',OPTIONS,*cards,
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
        """VDS/ID in ohm at a forced drain current (VGS swept downward from the largest)."""
        s,out = self.sign,[]
        for v in vgs:
            r = self.run([self.instance(D='d',G='g',S='0'),f'Vg g 0 {s*v}',f'Id 0 d {s*current}'],
                         ['op','wrdata out.txt v(d)'],temperature)
            out.append(s*r[-1][-1]/current)
        return np.array(out)

    def threshold(self,current=250e-6,temperature=25.):
        """VGS with gate tied to drain at the data-sheet threshold current."""
        r = self.run([self.instance(D='d',G='d',S='0'),f'Id 0 d {self.sign*current}'],
                     ['op','wrdata out.txt v(d)'],temperature)
        return self.sign*r[-1][-1]

    def body_diode(self,currents,temperature=25.):
        """VSD in V, gate tied to source, current forced source to drain."""
        s,out = self.sign,[]
        for i in currents:
            r = self.run([self.instance(D='d',G='0',S='0'),f'Id 0 d {-s*i}'],['op','wrdata out.txt v(d)'],temperature)
            out.append(-s*r[-1][-1])
        return np.array(out)

    def capacitances(self,vds,frequency=1e5):
        """(Ciss, Coss, Crss) in F at VGS = 0 for each drain bias."""
        w,rows = 2*np.pi*frequency,[]
        def small_signal(v,ac_d,ac_g):
            return self.run([self.instance(D='d',G='g',S='0'),f'Vd d 0 dc {self.sign*v} ac {ac_d}',
                             f'Vg g 0 dc 0 ac {ac_g}'],
                            [f'ac lin 1 {frequency} {frequency}','wrdata out.txt i(vd) i(vg)'],timeout=20)
        for v in vds:
            got = []
            for ac_d,ac_g in ((1,0),(0,1)):
                for nudge in (0,1e-3,-1e-3,5e-3,None):      # a few biases have no operating point; next to them there is one
                    try:
                        r = small_signal(v+(nudge or 0),ac_d,ac_g)
                        break
                    except RuntimeError:
                        if nudge is None:
                            raise
                got.append((abs(r[2][-1])/w,abs(r[4][-1])/w))       # imaginary parts of the two currents
            (coss,crss),(_,ciss) = got
            rows.append((ciss,coss,crss))
        return np.array(rows).T

    def gate_charge(self,vds,current,vmax,ig=1e-3,charge=400e-9,hold=False):
        """(charge in C, VGS in V): constant gate current, clamped inductive load at vds.

        A floating gate has no bias of its own and some models settle it above zero. Then the run is
        repeated with the gate held at 0 V until the current starts."""
        s,end = self.sign,charge/ig
        # Scaled tolerances: the vendor tables multiply 1e15-sized gains, which stall tighter ones.
        r = self.run([self.instance(D='d',G='g',S='0'),f'Ig 0 g pwl(0 0 {end/1000} {s*ig})',f'Vdd vdd 0 {s*vds}',
                      f'Iload vdd d {s*current}','Dc '+('d vdd' if s>0 else 'vdd d')+' clamp',
                      '.model clamp d(is=1e-6 n=.3 rs=1m)','Rg g 0 1e9',
                      *(['Vhold hold 0 pwl(0 1 '+f'{end/2000} 1 {end/1000} 0)','Shold g 0 hold 0 shold','.model shold sw(vt=.5 vh=0 ron=.1 roff=1e12)'] if hold else []),
                      '.options method=gear reltol=1e-3 abstol=1e-6 vntol=1e-4 chgtol=1e-12'],
                     [f'tran {end/2000} {end} 0 {end/2000}','wrdata out.txt v(g)'])
        t,v = r[0],s*r[-1]
        if not hold and v[0]>.02*vmax:
            return self.gate_charge(vds,current,vmax,ig,charge,True)
        if v.max()<vmax:
            raise RuntimeError(f'{self.name}: gate charge run ended at {t[-1]*ig*1e9:.3g} nC, {v[-1]:.3g} V')
        stop = int(np.argmax(v>=vmax))
        return t[:stop+1]*ig,v[:stop+1]


def measure(record,fet,src,where):
    """(params, curves, notes) of the model at the record's own test conditions."""
    from haslam.parts.switches import condition
    p,run = record['params'],where+' run in ngspice (spicefet.py)'
    params,curves,notes = {},{},[]
    def param(name,value,cond):
        params[name] = dict(typ=float(f'{value:.4g}'),cond=cond,method='model',src=src,loc=run)
    def curve(name,x,y,xs,ys,cond):
        pts = []
        for a,b in zip(xs,ys):
            a,b = float(f'{a:.4g}'),float(f'{b:.4g}')
            if not pts or a>pts[-1][0]:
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
    param('vgs_th_model_V',fet.threshold(i*1e-6),f'VGS = VDS, ID {i:g} uA, 25 C')
    diode = np.geomspace(.01,1,9)*current
    for t in (25,125):
        curve(f'body_diode_vf_model_{t}C','if_A','vsd_V',diode,fet.body_diode(diode,t),f'VGS 0 V, {t} C')
    rating = p['vds_max_V']
    rating = rating.get('max',rating.get('min',rating.get('typ')))
    vds = sorted({0.,.25,.5,1.,1.5,2.,3.,4.,5.,6.,8.,*np.linspace(10,.95*rating,12)} if rating>10 else np.linspace(0,.95*rating,16))
    ciss,coss,crss = fet.capacitances(vds)*1e12
    if crss[0]<.5*crss[1]:                                  # an ideal switch inside the model, off at exactly 0 V
        vds,ciss,coss,crss = vds[1:],ciss[1:],coss[1:],crss[1:]
    if coss.min()<.01*ciss.min() and coss.max()<.05*ciss.max():
        notes.append(f'{where}: the model has no usable output or reverse capacitance (Coss {coss.max():.2g} pF against Ciss '
                     f'{ciss.max():.4g} pF), so no switching charge was taken from it. Do not use it for switching loss.')
        return params,curves,notes
    for name,y in (('ciss',ciss),('coss',coss),('crss',crss)):
        curve(f'{name}_vs_vds_model','vds_V',name+'_pF',vds,y,'VGS 0 V, 100 kHz, 25 C')
    v = condition(p.get('qoss_nC',{}),'V_?D[SD]')
    if v:
        x = np.linspace(0,v,41)
        c = fet.capacitances(x)[1]
        param('qoss_model_nC',float(np.sum((c[1:]+c[:-1])*np.diff(x))/2)*1e9,f'VDS 0 to {v:g} V, VGS 0 V, integral of the simulated Coss')
    q = p.get('qg_10V_nC',p['qg_nC'])
    v,i = condition(q,'V_?D[SD]'),condition(q,'I_?DS?') or current
    if v:
        full = min(top,max(10.,max(rated)))
        charge,at = 4*q.get('typ',q.get('max'))*1e-9,''
        try:
            Q,V = fet.gate_charge(v,i,full,charge=charge)
        except RuntimeError:
            Q,V = fet.gate_charge(v,i,full,ig=.1,charge=charge)
            at = ', gate current 100 mA'
            notes.append(f'{where}: a 1 mA gate current does not reach {full:g} V within four times the rated charge (the model leaks or stores '
                         'charge slowly beside the gate), so the simulated gate charge was taken at 100 mA.')
        pick = np.unique(np.searchsorted(V,np.linspace(0,full,41)).clip(0,len(V)-1))
        curve('gate_charge_model','gate_charge_nC','vgs_V',Q[pick]*1e9,V[pick],f'VDS {v:g} V, ID {i:g} A, 25 C{at}')
        named = condition(p['qg_nC'],'VGS') or min(rated)
        for g in {named,*rated}:
            param(('qg_model_nC' if g==named else 'qg_'+(f'{g:g}V' if g%1==0 else f'{g:g}'.replace('.','V'))+'_model_nC'),1e9*float(np.interp(g,V,Q)),f'VDS {v:g} V, ID {i:g} A, VGS 0 to {g:g} V{at}')
    return params,curves,notes+disagreements(p,params,where)


def disagreements(rated,params,where,limit=.25):
    """A note naming each typical value the model misses by more than `limit`."""
    out = []
    for k,v in params.items():
        r = rated.get(k.replace('_model',''),{}).get('typ')
        if r and abs(v['typ']/r-1)>limit:
            out.append(f"{k.replace('_model','')} {v['typ']:g} against {r:g} ({v['typ']/r-1:+.0%})")
    return [f'{where}: the simulated model misses the data sheet typical values: '+', '.join(out)+'. Both are kept; the solver uses the data sheet.'] if out else []


def store(path,lib,name,pins='DGS'):
    from haslam.parts.library import check
    path = Path(path)
    record = json.loads(path.read_text(encoding='utf-8'))
    src = [s['id'] for s in record['sources'] if s['kind']=='model']
    if len(src)!=1:
        raise ValueError(f'{path}: one model source expected, found {src}')
    params,curves,notes = measure(record,Fet(lib,name,record['polarity'],pins),src[0],Path(lib).name)
    record['params'].update(params)
    record['curves'].update(curves)
    record['notes'] = [n for n in record.get('notes',[]) if n not in notes and not n.startswith(f'{Path(lib).name}: the simulated')]+notes
    if check(record,path):
        raise ValueError(check(record,path))
    path.write_text(json.dumps(record,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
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
