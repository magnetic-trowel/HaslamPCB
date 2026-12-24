# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md, class `zener`) for Zener diode series from the data sheet.

    python partgen_zener.py CACHE_DIR PART [PART ...] | all

CACHE_DIR/lcsc holds the sheets under their LCSC part code, each with its address in `<code>.url`. Nothing is
downloaded and nothing from the cache is committed.

One sheet covers a whole series, one table row per nominal voltage; the row is parsed, not retyped. The typical
figures of such sheets have the nominal voltage as the x axis (dynamic impedance, capacitance, temperature
coefficient): each record holds what those curves say at its own voltage. `vz_vs_iz` is the integral of the typical
impedance over the current, through the nominal voltage at the test current.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import figcurves
import figvec
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared
from partgen_onsemi_diode import S425,TWO
from partgen_regulator import STOCK,sig,text

KA = {'1':'cathode','2':'anode'}
F = {}

F['C82088'] = dict(maker='onsemi',revision='MMSZ5221BT1/D, March 2015, Rev. 14',printed='Rev. 14',pages=(3,4),
 row=re.compile(r'^ *(MMSZ52\d\d[BC])T1G(?:/T3G)? +\w\w +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) *$',re.M),suffix='T1G',
 what='500 mW Zener diode',package=dict(name='SOD-123 (onsemi CASE 425)',body_mm=S425['body_mm'],pins=KA,lands_mm=TWO(3.275,.91,1.22)),
 land='p. 7 case outline 425 soldering footprint: pads 0.91 x 1.22 mm, gap 2.36 mm, 4.19 mm over both; body maxima',
 rows='''pd_W|1|//500|.001|lead at 75 C; derate 6.7 mW/K above
theta_ja_K_W|1|/340/|1|FR-5 board, minimum footprint
theta_K_W|1|/150/|1|junction to lead
tj_max_C|1|-55//150|1|junction and storage
vf_V|3|//0.9|1|10 mA, 25 C
vf_at_mA|3|//10|1|test current of vf_V''',
 zz=(5,4,{1:(2.397,239.3),5:(2.382,61.22),20:(2.485,18.83)}),cj=(6,0,{'0':(2.436,344.1),'1':(2.397,254.5),'half':(2.415,239.8)}),
 tc=((5,0,(2.461,-1.633)),(5,1,(12.19,7.57))),vf=(5,5,(.6706,1.001),'drawn for the 91 V part'),pulse=(5,3,(.3043,49.1)))
F['C894530'] = dict(maker='onsemi',revision='MM3Z2V4T1/D, September 2014, Rev. 11',printed='Rev. 11',pages=(2,),
 row=re.compile(r'^ *(MM3Z\w+?)T1G +\w\w +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([−-]?[\d.]+) +([−-]?[\d.]+) +([\d.]+) *$',re.M),suffix='T1G',
 what='300 mW Zener diode',package=dict(name='SOD-323 (onsemi CASE 477)',body_mm=[1.8,1.35,1.0],pins=KA,lands_mm=TWO(2.225,.63,.83)),
 land='p. 5 case outline 477 soldering footprint: pads 0.63 x 0.83 mm, gap 1.60 mm, 2.85 mm over both; body maxima',
 rows='''pd_W|1|//300|.001|FR-4 board, 25 C; derate 2.4 mW/K above
theta_ja_K_W|1|/416/|1|FR-4 board, 1 cm2 pad, single sided
tj_max_C|1|-65//150|1|junction and storage
vf_V|2|//0.9|1|10 mA, 25 C
vf_at_mA|2|//10|1|test current of vf_V''',
 ends={'Figure 1':(('log',3,80),('log',1,1000)),'Figure 3':(('log',4,70),('log',1,1000))},
 zz=(3,0,{1:(3.02,280.55),5:(3.02,71.79)}),cj=(3,2,{'0':(4.0,217.29),'1':(4.0,162.48),'half':(4.0,137.29)}),
 vf=(3,1,(.6706,1.014),'one curve for the series'))
F['C85181'] = dict(maker='Diodes Incorporated',revision='DS18010 Rev. 28 - 2, October 2017',printed='Rev. 28 - 2',pages=(2,3),
 row=re.compile(r'^ *(MMSZ52\d\dB) +\w\w +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d.]+) +([\d,]+) +([\d.]+) +([\d.]+) *$',re.M),suffix='-7-F',izk=.25,nominal_first=True,
 what='500 mW Zener diode',package=dict(name='SOD123 (Diodes Incorporated)',body_mm=[2.85,1.7,1.35],pins=KA,lands_mm=TWO(3.15,.9,.95)),
 land='p. 4 suggested pad layout: X 0.900, X1 4.050, Y 0.950 mm; body maxima',
 rows='''pd_W|2|//500|.001|lead at 75 C; 0.37 W at 25 C ambient
theta_ja_K_W|2|/338/|1|sheet note 5 board
tj_max_C|2|-65//150|1|operating and storage
vf_V|2|//0.9|1|10 mA, 25 C
vf_at_mA|2|//10|1|test current of vf_V''')

WHY = dict(zz_vs_iz='the sheet gives maxima at two currents only for this part; its impedance figure does not reach or cannot be read at this voltage',
 vz_vs_iz='needs the typical impedance over current',cj_vs_vr='the capacitance figure does not reach or cannot be read at this voltage',
 cj_pF='the capacitance figure does not reach or cannot be read at this voltage',tempco_mV_K='no value for this voltage in the sheet')


def rows(file,cache):
    """{type number: the row's values} of a series table."""
    f,out = F[file],{}
    for page in f['pages']:
        for m in f['row'].finditer(text(cache/'lcsc'/(file+'.pdf'),page)):
            v = [float(x.replace(',','').replace('−','-')) for x in m.groups()[1:]]
            keys = ('nom','min','max','izt','zzt','zzk','ir','vr') if f.get('nominal_first') else ('min','nom','max','izt','zzt','zzk','izk','ir','vr','tc0','tc1','cmax')
            out.setdefault(m[1]+f['suffix'],dict(zip(keys,v),page=page))
    return out


def curve(cache,file,page,index,start,spread=.01):
    f = F[file]
    g = figvec.figures(cache/'lcsc'/(file+'.pdf'),page,tol=.03,ends=f.get('ends'))[index]
    hit = [c for c in figcurves.curves(g) if all(abs(a/b-1)<spread for a,b in zip(c[0],start))]
    if not hit:
        raise ValueError(f'{file} p. {page} figure {index}: no curve starts at {start}')
    return max(hit,key=len)


def at(points,x,slack=1.05):
    """Log-log value; a curve that starts or ends within `slack` of x gives its end value."""
    if x<points[0][0]:
        return points[0][1] if points[0][0]/x<slack else None
    if x>points[-1][0]:
        return points[-1][1] if x/points[-1][0]<slack else None
    for (a,b),(c,d) in zip(points,points[1:]):
        if a<=x<=c:
            return d if a==c else math.exp(math.log(b)+math.log(x/a)/math.log(c/a)*math.log(d/b))


def integral(zz,i0,i1):
    """Volts from i0 to i1 (mA) along an impedance curve [(mA, ohm)] that is a power law between its points."""
    if i1<i0:
        return -integral(zz,i1,i0)
    total = 0.
    for (a,b),(c,d) in zip(zz,zz[1:]):
        lo,hi = max(a,i0),min(c,i1)
        if lo<hi:
            n = math.log(d/b)/math.log(c/a)
            k = b/a**n
            total += k*(math.log(hi/lo) if abs(n+1)<1e-9 else (hi**(n+1)-lo**(n+1))/(n+1))
    return total*1e-3


def record(mpn,cache):
    file,r = next((k,q[mpn]) for k in F for q in [rows(k,cache)] if mpn in q)
    f,pdf = F[file],cache/'lcsc'/(file+'.pdf')
    if f['printed'] not in ' '.join(re.sub(r'\s+',' ',text(pdf,i)) for i in (1,2)).replace('−','-').replace('Rev. 28 -2','Rev. 28 - 2'):
        raise ValueError(f'{mpn}: {f["printed"]} is not on p. 1 or 2')
    v,P,C,notes = r['nom'],{},{},[]
    loc = f"p. {r['page']} electrical characteristics"
    def put(key,cond,**k):
        P[key] = dict(**{a:sig(b,6) for a,b in k.items()},cond=cond,src='ds',loc=loc)
    put('vz_V',f"{r['izt']:g} mA, junction in thermal equilibrium" if f['maker']=='onsemi' else f"{r['izt']:g} mA",min=r['min'],typ=v,max=r['max'])
    put('vz_at_mA','test current of vz_V and zz_ohm',typ=r['izt'])
    put('zz_ohm',f"{r['izt']:g} mA"+(', 1 kHz' if f['maker']=='onsemi' else ''),max=r['zzt'])
    izk = r.get('izk',f.get('izk'))
    put('zzk_ohm',f'{izk:g} mA'+(', 1 kHz' if f['maker']=='onsemi' else ''),max=r['zzk'])
    put('zzk_at_mA','test current of zzk_ohm',typ=izk)
    put('ir_uA',f"VR {r['vr']:g} V, 25 C",max=r['ir'])
    put('ir_at_V','test voltage of ir_uA',typ=r['vr'])
    P.update(declared(pdf,f['rows']))
    if 'theta_K_W' in P:
        P['theta_jl_K_W'] = P.pop('theta_K_W')
    if 'tc0' in r:
        put('tempco_mV_K','at the test current',min=r['tc0'],max=r['tc1'])
    fig = lambda page,index:f'p. {page} figure {index+1} of the page'
    read = dict(src='ds',method='digitized',uncertainty='2 % of the axis')
    for page,index,start in f.get('tc',()):
        c = curve(cache,file,page,index,start,spread=.02)
        if c[0][0]*.98<=v<=c[-1][0]*1.01:
            P['tempco_mV_K'] = dict(typ=sig(figcurves.value(c,min(max(v,c[0][0]),c[-1][0])),3),cond='at the test current, -55 to 150 C, typical',loc=fig(page,index),**read)
    if 'zz' in f:
        page,index,which = f['zz']
        zz = [(i,at(curve(cache,file,page,index,s),v)) for i,s in sorted(which.items())]
        zz = [(i,sig(z,3)) for i,z in zz if z]
        if len(zz)>1:
            C['zz_vs_iz'] = dict(x='iz_mA',y='zz_ohm',points=[list(q) for q in zz],cond='25 C, 1 kHz, typical, read at this nominal voltage',loc=fig(page,index),**read)
            lo,hi = zz[0][0],zz[-1][0]
            if lo<=r['izt']<=hi:
                span = sorted({lo,hi,r['izt'],*(i for i in (1.5,2,3,5,7,10,15) if lo<i<hi)})
                C['vz_vs_iz'] = dict(x='iz_mA',y='vz_V',points=[[i,sig(v+integral(zz,r['izt'],i),5)] for i in span],src='ds',method='computed',loc=fig(page,index)+' and '+loc,
                    cond=f"25 C at the junction, typical: nominal voltage at {r['izt']:g} mA plus the integral of zz_vs_iz")
                typ = at(zz,r['izt'])
                if typ>r['zzt']:
                    notes.append(f"The typical impedance of the figure at {r['izt']:g} mA, {typ:.3g} ohm, is above the {r['zzt']:g} ohm maximum of the table: the figure is a series average.")
    if 'cj' in f:
        page,index,which = f['cj']
        c = {k:at(curve(cache,file,page,index,s),v) for k,s in which.items()}
        pts = sorted((dict([('0',0.),('1',1.),('half',v/2)])[k],sig(x,3)) for k,x in c.items() if x)
        if len(pts)==3 and all(b[0]>a[0]+.3 and b[1]<a[1] for a,b in zip(pts,pts[1:])) or len(pts)==3 and (pts:=[pts[0],pts[-1]]) and pts[1][1]<pts[0][1]:
            C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[list(q) for q in pts],cond='25 C, 1 MHz, typical, read at this nominal voltage; the last point is half of it',loc=fig(page,index),**read)
            P['cj_pF'] = dict(typ=pts[0][1],cond='VR 0 V, 1 MHz, typical'+(f"; the table gives {r['cmax']:g} max" if 'cmax' in r else ''),loc=fig(page,index),**read)
            if 'cmax' in r and pts[0][1]>r['cmax']:
                del P['cj_pF']['typ']
                notes.append(f"The capacitance figure reads {pts[0][1]:g} pF at 0 V, above the {r['cmax']:g} pF maximum of the table: the figure is a series average.")
            if 'cmax' in r:
                P['cj_pF'].update(max=r['cmax'],loc=fig(page,index)+' (typ), '+loc+' (max)')
    if 'cmax' in r and 'cj_pF' not in P:
        put('cj_pF','VR 0 V, 1 MHz',max=r['cmax'])
    if 'vf' in f:
        page,index,start,say = f['vf']
        c = curve(cache,file,page,index,start)
        c = sorted((y,x) for x,y in c)
        pts = [[i,sig(figcurves.value(c,i),4)] for i in (1.5,2,3,5,7,10,20,30,50,70,100,200,300) if c[0][0]<=i<=c[-1][0]]
        C['vf_vs_if'] = dict(x='if_mA',y='vf_V',points=pts,cond=f'25 C, typical, {say}',loc=fig(page,index),**read)
    if 'pulse' in f:
        page,index,start = f['pulse']
        P['ppk_W'] = dict(typ=sig(at(curve(cache,file,page,index,start),1.),3),cond='rectangular pulse of 1 ms, 25 C, not repetitive: the maximum of the figure',loc=fig(page,index),**read)
    P = {k:P[k] for k in sorted(P,key=lambda k:partlib.REQUIRED['zener'].index(k) if k in partlib.REQUIRED['zener'] else 99)}
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'zener'},status='research record',
        summary=f"{mpn}: {v:g} V {(r['max']-r['min'])/2/v*100:.0f} % {f['what']}, {f['package']['name'].split(' (')[0]}, at most {r['zzt']:g} ohm at {r['izt']:g} mA.",
        family=f"{'MMSZ52xx' if 'MMSZ' in mpn else 'MM3Z'} series of {f['maker']}",variants=[dict(mpn=mpn,note='this record; the series is one record per voltage')],
        sources=[dict(id='ds',kind='datasheet',url=pdf.with_suffix('.url').read_text().strip(),revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
            sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),note=f"copy of the maker's sheet kept by LCSC under {file}")],
        params=P,curves=C,notes=notes,package=dict(f['package'],src='ds',loc=f['land']))
    rec = json.loads(json.dumps({k:x for k,x in rec.items() if x}))
    rec['gaps'] = [dict(key=k,reason=WHY[k]) for k in partlib.missing(rec)]+[dict(key='spice_model',reason="the maker's model library returns no file under this part's name" if f['maker']=='onsemi' else 'none was looked for: the maker closes its document folder to scripts'),STOCK]
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    every = [m for k in F for m in rows(k,a.cache)]
    folder = partlib.ROOT/'zener'
    folder.mkdir(exist_ok=True)
    for mpn in every if a.mpn==['all'] else a.mpn:
        (folder/partlib.filename(mpn)).write_text(json.dumps(record(mpn,a.cache),indent=1,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    sys.exit(main())
