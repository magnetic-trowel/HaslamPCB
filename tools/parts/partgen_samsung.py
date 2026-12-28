# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for Samsung CL ceramic capacitors from the chart data of Samsung's product pages.

    python partgen_samsung.py CACHE_DIR PART [PART ...] [--out records/capacitor]

PART is the full ordering code (CL10A106KP8NNNC). CACHE_DIR holds the product page
https://product.samsungsem.com/mlcc/<PART without its last letter>.do as <PART without its last letter>.html, fetched beforehand; its
modification day is the day of retrieval. The page carries, as JSON, |Z| and R against frequency at 0 V, the capacitance change with
DC bias, temperature and AC voltage, and the temperature rise with ripple current. The specification sheet and the SPICE models are
served to a form only; a record made here has no land pattern and no impedance under bias.
"""
import argparse
import datetime
import hashlib
import html
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import capesl
import figcurves
from haslam.parts import library as partlib
from partgen_murata import sig

SIZES = {'0201 (0603)':'0201 (0603 metric)','0402 (1005)':'0402 (1005 metric)','0603 (1608)':'0603 (1608 metric)','0805 (2012)':'0805 (2012 metric)',
         '1206 (3216)':'1206 (3216 metric)','1210 (3225)':'1210 (3225 metric)'}
BIAS = (3.3,5.,9.,12.,16.,24.,36.,48.,80.)


def text_of(page):
    t = re.sub(r'<script.*?</script>|<style.*?</style>','',page,flags=re.S)
    return re.sub(r'(\s*\|\s*)+',' | ',html.unescape(re.sub(r'<[^>]+>','|',t)))


def charts(page):
    """{(chart, kHz of ripple | 'bias' | ''): (attributes, {sub: 2 x n array})}"""
    m = re.search(r'var datasheetData = (?=\[)',page)
    if not m:
        raise ValueError('no chart data on the page')
    out = {}
    for e in json.JSONDecoder().raw_decode(page[m.end():])[0]:
        part, = e['selectPartsList']
        if (part['vdc'],part['adc'],part['degC'])!=(0,0,25):
            raise ValueError('chart condition')
        key = (e['graphType'],'bias' if 'dsBiasVdc' in part else '')
        out[key] = (part,{c.get('graphSubType') or c.get('rippleFreq') or 'data':np.array([[float(q['x']),float(q['y'])] for q in c['data']]).T for c in part['chartList']})
    return out


def number(v):
    return f'{v:g}'.replace('.','p')


def hertz(k):
    """A frequency in kHz as keys spell it: 500kHz, 1MHz."""
    return f'{k:g}kHz' if k<1000 else f'{k/1000:g}MHz'.replace('.','p')


def taken(xy,n,log=False,tol=.01):
    """Places of the vendor's points to keep: about n evenly spread, first, last, lowest and highest, and as many more as a reader that
    interpolates between them needs to find every point within `tol`: relative where log and all of y is positive, else of the span of y."""
    x,y = (np.log(xy[0]) if log else xy[0]),xy[1]
    keep = {int(np.argmin(abs(x-v))) for v in np.linspace(x[0],x[-1],n)}|{int(np.argmin(y)),int(np.argmax(y))}
    relative = log and y.min()>0
    return figcurves.fill(xy[0] if relative else x,y,y,keep,tol*y if relative else np.full(len(y),max(tol*np.ptp(y),1e-9)),(float,math.log) if relative else (float,))


def pick(xy,n,log=False):
    return xy[:,taken(xy,n,log)]


def points(xy,fx=1.,fy=1.,digits=4):
    out = [[sig(a*fx,digits),sig(b*fy,digits)] for a,b in xy.T.tolist()]
    return [p for i,p in enumerate(out) if not i or p[0]!=out[i-1][0]]      # a voltage served twice stays once


def record(part,cache):
    f = Path(cache)/f'{part[:-1]}.html'
    raw = f.read_bytes()
    page = raw.decode('utf-8')
    day = datetime.date.fromtimestamp(f.stat().st_mtime).isoformat()
    text = text_of(page)
    base = part[:-1]
    if f'| {base}# |' not in text:
        raise ValueError('not the page of this part')
    packs = sorted(set(re.findall(re.escape(base)+r'[A-Z0-9](?= )',text[:text.index('Size Code')])))
    if part not in packs:
        raise ValueError(f'package code: the page lists {packs}')

    def cell(name,pattern):
        m = re.search(r'\| '+name+r' \| '+pattern+r' \|',text)
        if not m:
            raise ValueError(f'{name} not on the page')
        return m.groups()

    size, = cell('Size Code',r'(\d{4} \(\d{4}\))')
    body = {n:tuple(map(float,cell(f'{c} Size',r'([\d.]+)±([\d.]+)mm'))) for n,c in (('length','L'),('width','W'),('thickness','T'))}
    diel,low,high = cell('Temperature Characteristic',r'(\w+)\((-\d+) ~ \+(\d+)\)')
    value,unit = cell('Capacitance',r'([\d.]+)([pnu])F')
    cap = float(value)*{'p':1e-6,'n':1e-3,'u':1.}[unit]
    tol,per = cell('Tolerance',r'±([\d.]+)(%|pF)')
    tol = float(tol) if per=='%' else 100*float(tol)*1e-6/cap
    volts = float(cell('Rated Voltage',r'([\d.]+)Vdc')[0])
    status, = cell('Status',r'([^|]+)')
    made, = cell('Created :',r'(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d)')
    url = f'https://product.samsungsem.com/mlcc/{base}.do'
    src = [dict(id='page',kind='web',url=url,retrieved=day,sha256=hashlib.sha256(raw).hexdigest(),
                revision=f'Samsung Electro-Mechanics product page "{base}#", "Created : {made} KST"; chart data embedded as JSON (var datasheetData)')]
    data = charts(page)
    P,C,notes = {},{},[]
    put = lambda key,loc,cond='',method=None,**v:P.__setitem__(key,dict(**v,cond=cond,src='page',loc=loc,**({'method':method} if method else {})))
    curve = lambda key,x,y,pts,cond,loc:C.__setitem__(key,dict(x=x,y=y,points=pts,cond=cond,src='page',loc=loc,method='vendor-data'))
    info,z = data['DCBias','']
    kHz = info['dsDcFre']/1e3
    level = f"{kHz:g} kHz, {info['dsDcSign']:g} Vrms"
    put('capacitance_uF','Characteristics table "Capacitance", "Tolerance"; limits computed as nominal x (1 +- tolerance)','25 °C, no DC bias; test level not in the table','computed',min=sig(cap*(1-tol/100)),typ=sig(cap),max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct','Characteristics table "Tolerance"','25 °C',min=-sig(tol),max=sig(tol))
    put('rated_V','Characteristics table "Rated Voltage"','rated DC voltage',max=volts)
    for k,v in (('min',low),('max',high)):
        put(f'temperature_{k}_C',f'Characteristics table "Temperature Characteristic {diel}({low} ~ +{high})"',f'{diel} temperature characteristic range',**{k:float(v)})
    for n,(v,d) in body.items():
        put(f'body_{n}_mm','Size table',min=sig(v-d),typ=v,max=sig(v+d))

    dc = z['data'][:,np.argsort(z['data'][0],kind='stable')]        # some charts are served with a segment out of order
    if dc[0][0]!=0 or abs(dc[1][0])>1e-9:
        raise ValueError('DC bias chart does not start at 0 V, 0 %')
    top = dc[0][-1]
    curve('capacitance_vs_dc_bias','dc_bias_V','capacitance_uF',points(np.array([dc[0],cap*(1+dc[1]/100)])[:,taken(dc,60)]),f'25 °C, LCR meter {level}','DC Bias chart data, thinned')
    C['capacitance_vs_dc_bias']['note'] = f'Samsung gives the change from the 0 V value in percent; converted to uF with the nominal {sig(cap):g} uF at 0 V.'
    if top<volts:
        notes.append(f'The DC bias chart ends at {top:g} V, below the rated {volts:g} V.')
    for v in BIAS:
        if v<=min(top,volts):
            put(f'capacitance_bias_{number(v)}V_uF',f'nominal capacitance x (1 + DC Bias chart change at {v:g} V / 100): assumes the 0 V value equals the nominal',f'{v:g} V DC, 25 °C, {level}','computed',typ=sig(cap*(1+float(np.interp(v,*dc))/100)))
    info,z = data['TCC','']
    warm = f"{info['dsTccFre']/1e3:g} kHz, {info['dsTccSign']:g} Vrms"
    curve('capacitance_vs_temperature','temperature_C','capacitance_change_pct',points(pick(z['TCC'],36)),f'0 V DC, LCR meter {warm}; change relative to 25 °C','TCC chart data, thinned')
    if ('TCC','bias') in data:
        info,z = data['TCC','bias']
        v = info['dsBiasVdc']
        curve(f'capacitance_vs_temperature_dc{number(v)}V','temperature_C','capacitance_change_pct',points(pick(z['BiasTCC'],36)),f"{v:g} V DC, LCR meter {info['dsDcFre']/1e3:g} kHz, {info['dsDcSign']:g} Vrms; change relative to 0 V at 25 °C",'Bias TCC chart data, thinned')
    if ('ACVolt','') in data:
        ac = data['ACVolt',''][1]['data']
        ac = ac[:,np.argsort(ac[0],kind='stable')]
        curve('capacitance_vs_ac_voltage','ac_rms_V','capacitance_change_pct',points(pick(ac,40,log=True)),f'0 V DC, 25 °C, LCR meter {kHz:g} kHz; change relative to the catalogue level','AC Voltage chart data, thinned')
        small = float(ac[1][0])
        if ac[0][0]<=.0101 and abs(small)>1:
            put('capacitance_change_ac10mV_pct','AC Voltage chart data, vendor point at 0.01 V','0.01 Vrms, 0 V DC, 25 °C, relative to the catalogue level','vendor-data',typ=sig(small))
            notes.append(f'At converter ripple of some 10 mV the capacitance is that of the small signal: {sig(small,3):g} % against the catalogue level. The DC-bias and temperature charts are at the levels in their conditions; the impedance curves are small signal.')

    m = data['|Z|_R',''][1]
    if (m['|Z|'][0]!=m['R'][0]).any():
        raise ValueError('|Z| and R at different frequencies')
    freq,mag,res = m['|Z|'][0]*1e6,m['|Z|'][1],m['R'][1]
    use = (freq>=1e3*.999)&(freq<=6.001e9)
    for key,y,name in (('esr',res,'R'),('impedance',mag,'|Z|')):
        curve(f'{key}_vs_frequency','frequency_Hz',f'{key}_mohm',points(pick(np.array([freq,y])[:,use],110,log=True),1.,1e3),'0 V DC, 25 °C, small signal, component only (Samsung "Precise" model)',f'|Z|, R chart data, {name}, thinned')
    low = int(np.argmin(mag))
    put('srf_MHz',f'|Z|, R chart, lowest vendor point of {len(freq)}',f'frequency of the smallest |Z|, {sig(mag[low]*1e3,3):g} mohm, 0 V DC, 25 °C','vendor-data',typ=sig(freq[low]/1e6,3))
    react = np.where(freq>freq[low],1,-1)*np.sqrt(np.maximum(mag**2-res**2,0))
    gaps = [dict(key=k,reason=why) for k,why in capesl.put(P,C,'page').items()]
    for k in (100,400,500,600,1000,2000):
        if k*1e3<freq[0]:
            continue
        put(f'esr_{hertz(k)}_mohm','|Z|, R chart data, interpolated (log-log)',f'{k} kHz, 0 V, 25 °C','vendor-data',typ=sig(1e3*float(np.exp(np.interp(np.log(k*1e3),np.log(freq),np.log(res)))),3))
    f1 = max(1e3,float(freq[0]))
    c1 = -1/(2*np.pi*f1*float(np.interp(f1,freq,react)))*1e6
    if abs(c1/cap-1)>.6:
        raise ValueError(f'impedance at {sig(f1/1e3,3):g} kHz means {c1:.4g} uF against {cap:g} uF')
    put('capacitance_smallsignal_model_1kHz_uF' if f1==1e3 else 'capacitance_smallsignal_model_uF',f'-1/(2 pi f Im Z) of the |Z|, R chart at {sig(f1/1e3,3):g} kHz',f'{sig(f1/1e3,3):g} kHz, 0 V DC, 25 °C, small signal','computed',typ=sig(c1))

    if ('RippleCurr','') in data:
        for k,xy in data['RippleCurr',''][1].items():
            f = hertz(float(k))
            curve(f'temperature_rise_vs_ripple_current_{f}','ripple_current_A','temperature_rise_K',points(pick(xy,21)),f'{k} kHz ripple, RMS current, 25 °C; DC bias and board not stated',f'Temperature Rise by Ripple Current chart, {k} kHz, thinned')
            if xy[1][-1]>=20:
                put(f'ripple_current_20K_{f}_A',f'Temperature Rise by Ripple Current chart, {k} kHz data, linear interpolation at 20 K',f'{k} kHz ripple, 25 °C; DC bias and board not stated by Samsung','computed',typ=sig(float(np.interp(20,xy[1],xy[0])),3))
            else:
                put(f'ripple_current_chart_end_{f}_A',f'Temperature Rise by Ripple Current chart, {k} kHz data, last vendor point',f'{k} kHz ripple, 25 °C, temperature rise {sig(xy[1][-1],3):g} K at this current (the chart stops there); DC bias and board not stated by Samsung','vendor-data',typ=sig(xy[0][-1],3))
    if status.strip()!='Mass Production':
        notes.append(f'Status on the page: {status.strip()}'+(' (not recommended for new designs).' if status.strip()=='NRND' else '.'))
    m = re.search(r'\| (Derating [AB]) \|',text)
    if m:
        notes.append(f'Product-page sticker "{m[1]}": Samsung asks for consultation about its high-temperature load.')
    notes += ['Land pattern, dissipation factor and insulation resistance are in the specification sheet and the impedance under DC bias in the SPICE models; Samsung serves both to a form only, they were not read.',
              'Generated by partgen_samsung.py.']
    cap_text = f'{sig(cap):g} uF' if cap>=.01 else f'{sig(cap*1e3):g} nF' if cap>=.001 else f'{sig(cap*1e6):g} pF'
    L,W,T = (body[k][0] for k in ('length','width','thickness'))
    others = [p for p in packs if p!=part]
    return dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Samsung Electro-Mechanics',**{'class':'capacitor'},status='research record',
                summary=f'Samsung Electro-Mechanics {cap_text} +-{tol:g} % {volts:g} V {diel} MLCC in {size[:4]}',
                family=f'Samsung CL{part[2:4]} {diel} multilayer ceramic capacitor',**({'variants':others} if others else {}),sources=src,
                package=dict(name=SIZES[size],body_mm=[L,W,sig(T+body['thickness'][1])],src='page',loc='Size table; body height: the maximum; no land pattern on the page'),params=P,curves=C,
                models=[dict(kind='spice',url='https://weblib.samsungsem.com/mlcc/mlcc-ec.do?partNumber='+base,note='Samsung SPICE and S-parameter download page; the files come from a form (HTTP POST) and were not read.')],gaps=gaps,notes=notes)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    a = ap.parse_args(argv)
    failed = 0
    for part in a.parts:
        try:
            rec = record(part,a.cache)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,OSError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        p = rec['params']
        print(f"{part}: {rec['summary'][26:]}; ESL {p.get('esl_nH',{}).get('typ')} nH, SRF {p['srf_MHz']['typ']} MHz, C small signal {[v['typ'] for k,v in p.items() if k.startswith('capacitance_smallsignal')]} uF, 5 V {p.get('capacitance_bias_5V_uF',{}).get('typ')}")
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
