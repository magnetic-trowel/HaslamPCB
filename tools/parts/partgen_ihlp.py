# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for further inductance values of a Vishay IHLP series.

    python partgen_ihlp.py CACHE_DIR PART [PART ...] | all [--out records/inductor]
    python partgen_ihlp.py CACHE_DIR --check

CACHE_DIR holds the series data sheet, the constants tables (ihlptables.pdf) and the unpacked SPICE
library (sp/). Nothing is downloaded and nothing from the cache is committed.

One record of each series is in the library already (SERIES[...]['sibling']); what does not depend on
the inductance value (package, shared ratings, application notes, gaps) is taken from it. The table row,
the loss constants, the SPICE element and the two curves are read for each value. --check rebuilds the
siblings and compares them with the committed records. A performance graph is found by the inductance
printed above it, and its first point must agree with the nominal value.
"""
import argparse
import copy
import datetime
import hashlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib

HERE = Path(__file__).parent
SERIES = {
    '2525CZ': dict(pdf='ds2525cz.pdf',pages=(3,4),sibling='IHLP2525CZER2R2M01',size='6.86 × 6.47 × 3.0 mm',values=(.22,.33,.47,.68,.82,1.,1.5,6.8,8.2),table=4),
    '2020CZ': dict(pdf='ds2020cz.pdf',pages=(2,3),sibling='IHLP2020CZER3R3M01',size='5.49 × 5.18 × 3.0 mm',values=(.22,.33,.47,.68,.82,1.,1.5,2.2),table=2),
}
KF,KB = 1.188,2.118         # -01 material, document 34252 notes (4) and (5)


def mpn(series,l,package='ER'):
    code = f'R{round(l*100):02d}' if l<1 else f'{l:.1f}'.replace('.','R')
    return f'IHLP{series}{package}{code}M01'


PARTS = {mpn(s,l):(s,l) for s,f in SERIES.items() for l in f['values']}


def sig(x,n=5):
    return float(f'{x:.{n}g}')


def layout(pdf,first,last):
    return subprocess.run(['pdftotext','-layout','-f',str(first),'-l',str(last),str(pdf),'-'],check=True,capture_output=True).stdout.decode()


def row(pdf,l):
    """DCR typ and max, heat and saturation current, SRF from the page 1 table."""
    for line in layout(pdf,1,1).splitlines():
        m = re.match(r'\s*(\d+\.?\d*)\s+(\d+\.?\d*)\s+(\d+\.?\d*)\s+(\d+\.?\d*)\s+(\d+\.?\d*)\s+(\d+\.?\d*)\b',line)
        if m and float(m[1])==l:
            return dict(zip(('dcr','dcr_max','heat','sat','srf'),map(float,m.groups()[1:])))
    raise ValueError(f'{pdf}: no row {l}')


def constants(pdf,series,l):
    """The -01 row of document 34251: DCR, IHEAT, ISAT, RTH, PHEAT, ET100, K0, K1."""
    lines = layout(pdf,1,20).splitlines()
    k = next(k for k,t in enumerate(lines) if re.match(rf'\s*IHLP-{series}-01\b',t))
    for t in lines[k+1:]:
        if 'IHLP-' in t:
            break
        n = t.split()
        if len(n)>=9 and float(n[0])==l:
            return dict(zip(('dcr','heat','sat','rth','pheat','et100','k0','k1'),map(float,n[1:9])))
    raise ValueError(f'34251: no row {series} {l}')


def element(sub,series,l):
    text = sub.read_text(errors='replace').replace('\r','')
    name = f'IHLP{series}-01_{l:g}uH'
    m = re.search(rf'^\.subckt {re.escape(name)}\s.*?^\.ends',text,re.M|re.S|re.I)
    unit = {'':1,'k':1e3,'m':1e-3,'p':1e-12,'n':1e-9,'u':1e-6}
    val = lambda s:float(re.match(r'[\d.]+',s)[0])*unit[re.sub(r'[\d.]','',s)]
    flux = re.search(r'flux=([\d.]+u)\*([\d.]+)\*2\*tanh\(x/2/([\d.]+)\)',m[0])
    if flux[2]!=flux[3]:
        raise ValueError(f'{name}: flux law {flux[0]}')
    raw = {k:re.search(rf'{k}\s*=\s*(\S+)',m[0])[1] for k in ('Rser','Rpar','Cpar','Ipk')}
    line = text[:m.start()].count('\n')+1
    return dict(l=val(flux[1]),sat=float(flux[2]),**{k:val(v) for k,v in raw.items()},name=name,line=line,
        text=f"{flux[0]}, "+', '.join(f'{k} {v}' for k,v in raw.items()))


def impedance(e,f):
    w = 2j*np.pi*np.asarray(f,float)
    return 1/(1/(e['Rser']+w*e['l'])+1/e['Rpar']+w*e['Cpar'])


def panel(pdf,pages,l):
    """The performance graph whose heading, printed above it, is this inductance."""
    for page in pages:
        words = figvec._words(str(pdf),page)
        order = figvec.figures(str(pdf),page,tol=.02)
        for g in order:
            x0,y0,x1,_ = g['frame']
            for x,y,t,left,_ in words:
                if t in ('µH','μH') and y0-18<y<y0 and x0<x<x1:
                    n = next(w[2] for w in words if abs(w[1]-y)<1 and 0<left-w[4]<6)
                    if float(n)==l:
                        if g.get('error'):
                            raise ValueError(f'{l} uH: {g["error"]}')
                        if g['x']!='linear':
                            raise ValueError(f'{l} uH: page {page} is a frequency graph, not current')
                        return g,page
    raise ValueError(f'{l} uH: no graph')


def losses(c,l,dcr,f,d,ripple):
    fe = f/(2*math.pi*(d-d*d))
    b = 100*l*ripple/c['et100']
    r = dcr*(274.5+25)/259.5
    return c['k0']*fe**(KF-1)*b**KB*f*1e-14,c['k1']*ripple**2*math.sqrt(f)*r


def model_loss(e,f,d,ripple):
    """AC loss of the SPICE element for a triangular ripple, beyond its DC resistance."""
    n = np.arange(1,int(1e8/f)+1)
    amp = ripple*np.abs(np.sin(np.pi*n*d))/(np.pi**2*n**2*d*(1-d))
    return float((amp**2/2*(impedance(e,n*f).real-e['Rser'])).sum())


def record(series,l,cache):
    f = SERIES[series]
    sib = json.loads((HERE/'parts/inductor'/f"{f['sibling']}.json").read_text())
    pdf,tables = cache/f['pdf'],cache/'ihlptables.pdf'
    sub, = (cache/'sp').rglob('IHLP_commercial.sub')
    t,c,e = row(pdf,l),constants(tables,series,l),element(sub,series,l)
    # an older DCR in the model is recorded below; a different current would mean the wrong element
    if e['l']*1e6-l>1e-9 or e['sat']!=t['sat'] or e['Ipk']!=t['heat'] or abs(e['Rser']*1e3/t['dcr']-1)>.1:
        raise ValueError(f'{series} {l}: SPICE element and table differ: {e} {t}')
    name = mpn(series,l)
    lt = f'{l:g}'
    known = {s['id']:s for s in sib['sources']}
    sha = lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    for i,p in (('ds',pdf),('an-tables',tables),('spice',cache/'spice.zip'),('an-loss',cache/'ihlpse.pdf')):
        if sha(p)!=known[i]['sha256']:
            raise ValueError(f'{p.name} is not the document the sibling record cites')
    day = lambda p:datetime.date.fromtimestamp(p.stat().st_mtime).isoformat()
    sources = [{**known[i],'retrieved':day(p)} for i,p in (('ds',pdf),('spice',cache/'spice.zip'),('an-loss',cache/'ihlpse.pdf'),('an-tables',tables))]
    at = f'p. 1 "Standard Electrical Specifications" row {lt} µH'
    const = (f'Document 34251 (Rev. 20-Apr-16) p. {f["table"]} "IHLP-{series[:4]} APPLICATIONS" table IHLP-{series}-01 row {lt} µH: DCR {c["dcr"]:g}, IHEAT {c["heat"]:g} A, '
             f'ISAT {c["sat"]:g} A, RTH {c["rth"]:g} °C/W, PHEAT {c["pheat"]:g} W, ET100 {c["et100"]:g} V-µs, K0 {c["k0"]:g}, K1 {c["k1"]:g}')
    model = f'IHLP_commercial.sub (Commercial/IHLP_commercial_rev_2026-3-2) line {e["line"]} .subckt {e["name"]}: {e["text"]}; evaluated with numpy as (L1 + Rser) || Rpar || Cpar (LTspice inductor element)'
    # curves
    g,page = panel(pdf,f['pages'],l)
    ts = [x['points'] for x in g['traces'] if x['width']>.8 and len(x['points'])>4 and max(q[1] for q in x['points'])>.05*g['limits'][3]]
    ind = max(ts,key=lambda q:min(q)[1])
    heat = min(ts,key=lambda q:min(q)[1])
    if len(ts)!=2:
        raise ValueError(f'{name}: {len(ts)} traces')
    top = g['limits'][3]
    def line(points,scale,digits,floor=False):
        out = []
        for x,y in sorted(points):
            x,y = round(max(x,0),3),round(max(y*scale,0) if floor else y*scale,digits)
            if not out or x>out[-1][0]:
                out.append([x,y])
        return out
    ind,heat = line(ind,1,4),line(heat,100/top,2,True)
    l0 = ind[0][1]
    if not .8<l0/l<1.2:
        raise ValueError(f'{name}: the curve starts at {l0} uH')
    err = max(g['residual'],.003)
    spread = f"±{sig(err*g['limits'][1],2):g} A, ±{sig(err*top,2):g} µH, ±{sig(err*100,2):g} K (line vertices from the PDF vectors; worst distance of a tick label from its grid line {g['residual']:.1%} of the axis)"
    where = f'p. {page} "Performance Graphs" {lt} µH panel'
    irise = float(np.interp(40,[q[1] for q in heat],[q[0] for q in heat])) if heat[-1][1]>40 else None
    lsat = float(np.interp(t['sat'],*np.array(ind).T))
    past = t['sat']<=ind[-1][0]*1.01
    curves = {
        'inductance_vs_current':dict(x='current_A',y='inductance_uH',points=ind,cond='typical, DC bias, 25 °C ambient',src='ds',loc=where+', curve "L"',method='digitized',uncertainty=spread,
            note=f'Vendor polyline; these are all its vertices. 0 A value {l0:g} µH (nominal {lt} µH)'+(f'; at {t["sat"]:g} A, the table Isat, {lsat:.3g} µH, {1-lsat/l0:.1%} below its 0 A value.' if past else f'; the curve ends at {ind[-1][0]:g} A, before the table Isat of {t["sat"]:g} A.')),
        'temperature_rise_vs_current':dict(x='current_A',y='temperature_rise_K',points=heat,cond='DC current, 25 °C ambient, vendor test conditions (board not described); typical',src='ds',loc=where+', curve "ΔT °C" (right axis 0-100 °C)',method='digitized',uncertainty=spread,
            note='All vertices of the vendor polyline.'),
        'inductance_drop_vs_current':dict(x='current_A',y='drop_fraction',points=[[0,0],[t['sat'],.2]],cond='approximately 20 % drop at the typical Isat (note 2); 25 °C',src='ds',loc=at+'; note (2)',method='table')}
    i = np.linspace(0,2*e['sat'],21)
    curves['inductance_vs_current_model'] = dict(x='current_A',y='inductance_uH',points=[[sig(a,6),sig(e['l']*1e6/math.cosh(a/2/e['sat'])**2)] for a in i],
        cond='vendor SPICE flux law, no temperature dependence',src='spice',loc=model+f"; L(I) = dflux/dI = L0·sech²(I/(2·{e['sat']:g} A))",method='model',
        note='The SPICE flux law gives a 21.4 % drop at the table Isat and is pinned to the nominal L0, not to the typical curve.')
    fz = [.1,.2,.3,.5,.7,1,1.5,2,3,5,7,10,15,20,30,50,70,100]+([150,200,300] if t['srf']>=50 else [])
    curves['impedance_vs_frequency'] = dict(x='frequency_MHz',y='impedance_ohm',points=[[x,sig(abs(impedance(e,x*1e6)))] for x in fz],cond='0 A, small signal',src='spice',loc=model,method='model')
    fr = [100,200,300,500,700,1000,1500,2000,3000,5000]
    curves['ac_resistance_vs_frequency'] = dict(x='frequency_kHz',y='resistance_mohm',points=[[x,sig(impedance(e,x*1e3).real*1e3)] for x in fr],cond='0 A, small signal; Re Z of the vendor SPICE element, including Rser = DCR',src='spice',loc=model,method='model')
    grid = np.geomspace(1e6,1e9,200001)
    im = impedance(e,grid).imag
    srf = float(grid[np.argmax(im<0)])/1e6
    # params: the shared ratings from the sibling, the rest from this row
    p = copy.deepcopy(sib['params'])
    fresh = {'inductance_uH':dict(typ=l),'dcr_mohm':dict(typ=t['dcr'],max=t['dcr_max']),'srf_MHz':dict(typ=t['srf']),'isat_A':dict(typ=t['sat']),'isat_20pct_A':dict(typ=t['sat']),
        'irms_A':dict(typ=t['heat']),'irms_40K_rise_A':dict(typ=t['heat']),'thermal_resistance_K_W':dict(typ=c['rth']),'p_heat_40K_W':dict(typ=c['pheat']),'et100_V_us':dict(typ=c['et100']),
        'srf_model_MHz':dict(typ=sig(srf,4)),'thermal_resistance_check_K_W':dict(typ=sig(40/c['pheat'],4))}
    shared = ('inductance_tolerance_pct','inductance_test_frequency_kHz','inductance_test_level_V','temperature_max_C','operating_temperature_C','reference_ambient_C','voltage_max_V')
    old = f"row {sib['params']['inductance_uH']['typ']:g} µH"
    p = {k:v for k,v in p.items() if k in fresh or k in shared}
    for k,v in p.items():
        if k in fresh:
            v.pop('max',None)
            v.update(fresh[k])
        v['loc'] = const+('; computed 40/PHEAT' if k.endswith('check_K_W') else '') if v['src']=='an-tables' else model+'; first zero of Im Z' if v['src']=='spice' else v['loc'].replace(old,f'row {lt} µH')
    p['inductance_zero_current_figure_uH'] = dict(typ=l0,cond='typical curve at 0 A, 25 °C',src='ds',loc=where+', L curve first vertex',method='digitized',uncertainty=spread)
    if irise:
        p['irms_40K_figure_A'] = dict(typ=round(irise,2),cond='typical ΔT curve, 25 °C ambient',src='ds',loc=where+' ΔT curve where ΔT = 40 °C, linear interpolation between vertices',method='digitized',uncertainty=spread)
    # loss
    ripple = .3*t['heat']
    core,ac = losses(c,l,t['dcr']/1e3,6e5,.15,ripple)
    spice = model_loss(e,6e5,.15,ripple)
    lm = copy.deepcopy(sib['loss_model'])
    lm['coefficients'] = dict(K0=c['k0'],Kf=KF,Kb=KB,ET100_V_us=c['et100'],K1=c['k1'],L_uH=l,DCR_typ_ohm=sig(t['dcr']/1e3))
    lm['loc'] = lm['loc'].split('constants from')[0]+'constants from '+const
    same = abs(c['dcr']*1e3-t['dcr'])<.02*t['dcr'] and c['heat']==t['heat'] and c['sat']==t['sat']
    differs = f"The 2016 constants table lists DCR {c['dcr']*1e3:g} mΩ, IHEAT {c['heat']:g} A and ISAT {c['sat']:g} A for this value; the 2026 data sheet row has {t['dcr']:g} mΩ, {t['heat']:g} A and {t['sat']:g} A. The loss model uses the data sheet's DCR with the 2016 constants."
    lm['note'] = (f'Check against the 34252 worked example (IHLP-4040DZ-01 0.56 µH, 300 kHz, D 0.46, ET 4.14 V-µs): the formula gives Pcore 0.248 W and Pac 0.217 W, as printed. '
        f'For this part at 600 kHz, D 0.15, ripple {ripple:.3g} A pp (30 % of the heat rating), 25 °C: Pcore {core*1e3:.3g} mW, Pac {ac*1e3:.3g} mW. '
        f'The vendor SPICE element (Rpar) gives {spice*1e3:.2g} mW for the same ripple (harmonic sum of Re Z - Rser to 100 MHz).'+('' if same else ' '+differs))
    notes = [f"Isat ({t['sat']:g} A) is a typical value at an approximate 20 % drop, not the 30 % drop many makers use; the heat rating ({t['heat']:g} A) is a typical value for an approximate 40 K rise from 25 °C ambient. No minimum or guaranteed current is printed."]
    notes += sib['notes'][1:4]
    notes.append(f"SPICE model: LTspice inductor with flux=L0*Ia*2*tanh(I/(2 Ia)) (Ia = table Isat), Rser = DCR typ, Rpar and Cpar; Ipk = heat rating. Model SRF {srf:.4g} MHz, table {t['srf']:g} MHz. The flux= and Rpar syntax is LTspice's; the values are in the loc fields. Use the loss formula for loss and the model for small-signal impedance.")
    if t['sat']>t['heat']*1.3 and irise and abs(irise/t['heat']-1)>.05:
        notes.append(f"The ΔT curve reaches 40 K at {irise:.3g} A against the {t['heat']:g} A table heat rating.")
    if past and not .15<1-lsat/l0<.25:
        notes.append(f'At the table Isat the L curve is {1-lsat/l0:.1%} below its 0 A value; the table defines Isat at approximately 20 %.')
    if past:
        drop = 1-np.array([q[1] for q in ind])/l0
        if drop[-1]>.2:
            p['isat_20pct_figure_A'] = dict(typ=sig(float(np.interp(.2,drop,[q[0] for q in ind])),3),cond='typical L curve, 20 % below its 0 A value, 25 °C ambient',src='ds',loc=where+' L curve, linear interpolation between vertices',method='digitized',uncertainty=spread)
    if not same:
        notes.append(differs)
    if abs(e['Rser']*1e3-t['dcr'])>1e-6:
        notes.append(f"The SPICE element has Rser {e['Rser']*1e3:g} mΩ; the data sheet row has {t['dcr']:g} mΩ typ. Use dcr_mohm; ac_resistance_vs_frequency carries the model's value.")
    gaps = [copy.deepcopy(x) for x in sib['gaps'] if x['key']!='stock']
    gaps.append(dict(key='stock',reason='No distributor listing looked up.'))
    models = copy.deepcopy(sib['models'])
    models[0]['note'] = models[0]['note'].replace(f"IHLP{series}-01_{sib['params']['inductance_uH']['typ']:g}uH",e['name'])
    summary = (f"{lt} µH ±20 % IHLP-{series}-01 composite-core shielded power inductor, {f['size']}; DCR {t['dcr']:g}/{t['dcr_max']:g} mOhm typ/max at 25 °C; Isat {t['sat']:g} A typ (about 20 % drop); "
        f"heat-rating current {t['heat']:g} A typ (about 40 K rise); SRF {t['srf']:g} MHz typ; Vishay core-loss constants and LTspice model available.")
    return dict(schema='haslam.part/1',mpn=name,manufacturer=sib['manufacturer'],**{'class':'inductor'},status='research record',summary=summary,family=sib['family'],
        variants=[f'{name} (ER: 2000 pcs on 13-inch reel)',f"{mpn(series,l,'EK')} (EK: 2500 pcs on 13-inch reel; same electrical row)"],
        sources=sources,package=sib['package'],params=p,curves=curves,loss_model=lm,models=models,gaps=gaps,notes=notes)


def check(cache):
    """Rebuild the hand-made sibling records and print every number that differs by over 1 %."""
    worst = 0
    for s,f in SERIES.items():
        sib = json.loads((HERE/'parts/inductor'/f"{f['sibling']}.json").read_text())
        new = record(s,sib['params']['inductance_uH']['typ'],cache)
        for k,v in sib['params'].items():
            for n in ('min','typ','max'):
                a,b = v.get(n),new['params'].get(k,{}).get(n)
                if a!=b and (a is None or b is None or abs(b/a-1)>.01):
                    print(f"{sib['mpn']} {k}.{n}: committed {a}, rebuilt {b}")
        if any(abs(new['loss_model']['coefficients'][k]-v)>1e-9 for k,v in sib['loss_model']['coefficients'].items()):
            print(sib['mpn'],'loss coefficients differ')
        for k,c in sib['curves'].items():
            a,b = np.array(c['points'],float),np.array(new['curves'][k]['points'],float)
            keep = (a[:,0]>=b[0,0])&(a[:,0]<=b[-1,0])
            gap = np.abs(np.interp(a[keep,0],*b.T)-a[keep,1]).max()/np.abs(a[:,1]).max()
            worst = max(worst,gap)
            print(f"{sib['mpn']} {k}: largest gap {gap:.2%} of full scale")
    return worst


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='*')
    a.add_argument('--out',type=Path,default=HERE/'parts/inductor')
    a.add_argument('--check',action='store_true')
    a = a.parse_args(argv)
    unknown = set(a.part)-{*PARTS,'all'}
    if unknown or not (a.part or a.check):
        raise SystemExit(f'unknown {sorted(unknown)}; parts: '+' '.join(PARTS))
    if a.check:
        return int(check(a.cache)>.02)
    for name in PARTS if 'all' in a.part else a.part:
        rec = record(*PARTS[name],a.cache)
        path = a.out/partlib.filename(name)
        problems = partlib.check(rec,path)
        if problems:
            raise SystemExit(f'{name}: {problems}')
        path.write_text(json.dumps(rec,indent=1,ensure_ascii=False)+'\n',encoding='utf-8')
        print(rec['summary'])
        print('   ',rec['curves']['inductance_vs_current']['note'],rec['curves']['inductance_vs_current']['uncertainty'][:40])
        for n in rec['notes'][5:]:
            print('   -',n)


if __name__=='__main__':
    sys.exit(main())
