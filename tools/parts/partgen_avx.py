# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for KYOCERA AVX ceramic capacitors from the data of the maker's catalogue SpiCat.

    python partgen_avx.py CACHE_DIR PART [PART ...] [--out records/capacitor]

PART is the ordering code (08055C104KAT2A). CACHE_DIR holds, fetched beforehand from https://spicat.kyocera-avx.com/api/,
Product/<PART> as <PART>.json, Chart/20/<n>/<PART> as <PART>.<n>.json for the charts that record lists (20 |Z|, 21 ESR, 22 temperature,
23 DC bias, 24 ripple current) and, where the record names one, the data sheet File/20/12/<PART>/<param> as <PART>.pdf. The modification
day of the product record is the day of retrieval. Needs pdftotext (poppler).
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import capesl
from haslam.parts import library as partlib
from partgen_murata import sig,TWO_ENDS
from partgen_samsung import BIAS,hertz,number,pick,points,taken

API = 'https://spicat.kyocera-avx.com/api/'
METRIC = {'0201':'0603','0402':'1005','0603':'1608','0805':'2012','1206':'3216','1210':'3225','1812':'4532'}
CHARTS = {20:('z','Impedance'),21:('esr','ESR'),22:('temp','Temperature'),23:('bias','DC Bias'),24:('ripple','Ripple Current')}
SCALE = {'p':1e-6,'n':1e-3,'μ':1.,'µ':1.,'u':1.}
# nH that the charts of the maker's C0G parts of a case mean: just above the resonance least and largest, at 1 GHz least and largest (parts resonant below 350 MHz)
AVX_C0G = {'0402':(.25,.3,.26,.26),'0603':(.52,.56,.43,.45),'0805':(.44,.52,.34,.43),'1206':(.58,.63,.38,.56),'1210':(.43,.45,.28,.33),'1812':(.56,.86,.23,.46)}
SHEET = re.compile(r'Capacitance\s+([pnuµμ])F\s+([\d.]+) to ([\d.]+)\s+@ (.+?)\s*\n.*?'
                   r'DF\s+%\s+([\d.]+) max\.\s+@ (.+?)\s*\n.*?'
                   r'IR\s+(GΩ|MΩ)\s+([\d.]+)( min\.)?\s+@ (.+?)\s*\n.*?'
                   r'DWV\s+Vdc\s+([\d.]+)\s+@ (.+?)\s*\n',re.S)


def spread(text):
    """'2.01 ±(0.2)' -> {min, typ, max}"""
    m = re.fullmatch(r'([\d.]+) ±\(([\d.]+)\)',text)
    if not m:
        raise ValueError(f'dimension {text}')
    v,d = map(float,m.groups())
    return dict(min=sig(v-d),typ=v,max=sig(v+d))


def record(part,cache):
    cache = Path(cache)
    main_file = cache/f'{part}.json'
    day = datetime.date.fromtimestamp(main_file.stat().st_mtime).isoformat()
    src = []

    def source(ident,f,url,kind,what):
        raw = f.read_bytes()
        src.append(dict(id=ident,kind=kind,url=API+url,retrieved=day,sha256=hashlib.sha256(raw).hexdigest(),revision=what))
        return raw

    page = json.loads(source('page',main_file,f'Product/{part}','web',f'KYOCERA AVX SpiCat product record (JSON behind https://spicat.kyocera-avx.com/product/{part})'))
    if page['name']!=part or page['type']!=20:
        raise ValueError('not the record of this part')
    data,info = page['data'],page['data']['info']
    param = {p['name']:p['value'] for p in data['parameters']}
    said = lambda name:f'parameters "{name}" = {param[name].strip()}'
    chart = {}
    for c in data['charts']:
        ident,name = CHARTS[c['id']]
        got = json.loads(source(ident,cache/f"{part}.{c['id']}.json",f"Chart/20/{c['id']}/{part}",'characterization',f'SpiCat chart data "{name}"'))
        if got['partType']!=part or got['requestFailed']:
            raise ValueError(f'chart {name} is of {got["partType"]}')
        if ident in ('z','esr','bias') and (got['selectedVoltagePercentage']!=0 or {v['prefix'] for v in got['charts'].values()}!={'25 °C'}):
            raise ValueError(f'condition of the chart {name}')
        chart[ident] = {k:(v,np.array([[p['xValue'],p['yValue']] for p in v['points']],float).T) for k,v in got['charts'].items()}
        chart[ident]['units'] = (got['xUnits'],got['yUnits'])
    P,C,gaps,notes,ambiguities = {},{},[],[],[]

    def put(key,s,loc,cond='',method=None,**v):
        P[key] = dict(**v,cond=cond,src=s,loc=loc,**({'method':method} if method else {}))

    def curve(key,x,y,pts,cond,s,loc):
        C[key] = dict(x=x,y=y,points=pts,cond=cond,src=s,loc=loc,method='vendor-data')

    diel = {'NP0':'C0G'}.get(param['Dielectric'],param['Dielectric'])
    size = param['Case Size']
    m = re.fullmatch(r'([\d.]+) ([pnμµu])',param['Capacitance'])
    cap = sig(float(m[1])*SCALE[m[2]])
    tol = float(re.fullmatch(r'± ([\d.]+) %',param['Tolerance'])[1])
    rated = float(param['Voltage'])
    put('capacitance_uF','page',said('Capacitance')+f', {said("Tolerance")}; limits computed as nominal x (1 +- tolerance)','25 °C, no DC bias','computed',min=sig(cap*(1-tol/100)),typ=cap,max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct','page',said('Tolerance'),'25 °C, no DC bias',min=-tol,max=tol)
    put('rated_V','page',said('Voltage'),'rated DC voltage',max=rated)
    dims = {d['name']:d['valueMillimeter'] for d in info['dimension']['dimensionItems']}
    if info['dimension']['eiaCode']!=size:
        raise ValueError('case size')

    sheets = (data['productFiles'] or {}).get('productDataSheets') or []
    if sheets:
        f = cache/f'{part}.pdf'
        text = subprocess.run(['pdftotext','-layout','-l','1',str(f),'-'],check=True,capture_output=True).stdout.decode()
        if f'{part} Datasheet' not in text:
            raise ValueError('not the sheet of this part')
        updated = subprocess.run(['pdftotext','-layout',str(f),'-'],check=True,capture_output=True).stdout.decode()
        source('ds',f,f"File/20/{sheets[0]['fileType']}/{part}/{sheets[0]['param']}",'datasheet',f'KYOCERA AVX "{part} Datasheet", "'+re.search(r'Updated: [\d.]+\d',updated)[0]+'"')
        m = SHEET.search(text)
        if not m:
            raise ValueError('Basic Specifications not read')
        unit,lo,hi,at,df,df_at,ir_unit,ir,ir_min,ir_at,dwv,dwv_at = m.groups()
        lo,hi = float(lo)*SCALE[unit],float(hi)*SCALE[unit]
        if abs(lo/(cap*(1-tol/100))-1)>.02 or abs(hi/(cap*(1+tol/100))-1)>.02:
            raise ValueError(f'the sheet gives {lo:g} to {hi:g} uF')
        clean = lambda t:re.sub(r'\s+',' ',t).replace(',t','; t').replace(' ,',',')
        P['capacitance_uF']['cond'] = f'{clean(at)}, 25 °C, no DC bias (level: data sheet p. 1)'
        put('dissipation_factor_fraction','ds','p. 1 Basic Specifications "DF"',clean(df_at),max=sig(float(df)/100))
        put('insulation_resistance_Mohm','ds','p. 1 Basic Specifications "IR"',clean(ir_at)+('' if ir_min else '; printed without min. or max., read as the least value'),min=sig(float(ir)*(1e3 if ir_unit=='GΩ' else 1)))
        put('dielectric_withstanding_test_V','ds','p. 1 Basic Specifications "DWV"','test voltage, '+clean(dwv_at),typ=float(dwv))
        lo,hi = map(float,re.search(r'Op(?:erating|\.) Temperature\s+(-\d+) ?°C to \+(\d+) ?°C',text).groups())
        put('temperature_min_C','ds','p. 1 Basic Specifications "Operating Temperature"','operating temperature',min=lo)
        put('temperature_max_C','ds','p. 1 Basic Specifications "Operating Temperature"','operating temperature',max=hi)
        if f'({size} ' not in text or not re.search(rf'\({size} {rated:g}V',text):
            raise ValueError('title of the sheet')
        for key,name in (('length','L'),('width','W'),('band_width','t')):
            m = re.search(rf'^\s+{name}\s+([\d.]+) ± ([\d.]+)\s',text,re.M)
            if not m:
                raise ValueError(f'dimension {name} of the sheet not read')
            here,there = spread(dims[name]),spread(f'{m[1]} ±({m[2]})')
            if max(abs(here[k]-there[k]) for k in here)>.0101:     # the sheets round to 0.01 mm
                ambiguities.append(dict(kind='document',keys=['band_width_mm' if name=='t' else f'body_{key}_mm'],says=f'The product record gives {name} {dims[name].replace("(","").replace(")","")} mm, the data sheet p. 1 {m[1]} ± {m[2]} mm.',used='the product record, which is kept up to date; the sheet carries its date in `revision`'))
        t2 = re.search(r'T max\.\s+([\d.]+)',text)
        if t2 and float(t2[1])!=float(dims['T max.']):
            ambiguities.append(dict(kind='document',keys=['body_thickness_mm'],says=f"The product record gives T max. {dims['T max.']} mm, the data sheet p. 1 {t2[1]} mm.",used='the product record, which is kept up to date; the sheet carries its date in `revision`'))
    else:
        t = chart['temp']
        x = next(v[1] for k,v in t.items() if k!='units')[0]
        for k,v in (('min',x[0]),('max',x[-1])):
            put(f'temperature_{k}_C','temp','end of the Temperature chart',f'range of the {diel} temperature chart; no data sheet is served for this part',**{k:float(v)})
    for key,name,cond in (('length','L',''),('width','W',''),('thickness','T max.','T max.')):
        v = dict(max=float(dims[name])) if name=='T max.' else spread(dims[name])
        put(f'body_{key}_mm','page',f'info.dimension "{name}"',cond,**v)
    put('band_width_mm','page','info.dimension "t"','termination band',**spread(dims['t']))

    zz,rr = (next(v[1] for k,v in chart[i].items() if k!='units') for i in ('z','esr'))
    if chart['z']['units']!=('Hz','Ω') or chart['esr']['units']!=('Hz','Ω') or (zz[0]!=rr[0]).any():
        raise ValueError('|Z| and ESR charts')
    freq,mag,res = zz[0],zz[1],rr[1]
    broken = bool((res/mag).max()>1.2)                            # a resistance far above |Z| cannot be: one of the two charts is wrong, the capacitance check below speaks for |Z|
    c1 = 1/(2*np.pi*freq*np.sqrt(np.maximum(mag**2-(0 if broken else res)**2,1e-30)))*1e6
    k1 = int(np.argmin(abs(np.log(freq/(1e3 if cap>=1e-3 else 1e6)))))
    if not .6<c1[k1]/cap<1.4:
        raise ValueError(f'impedance at {freq[k1]:.3g} Hz means {c1[k1]:.3g} uF')
    low = int(np.argmin(mag))
    put('srf_MHz','z',f'Impedance chart data, lowest of {len(freq)} vendor points',f'frequency of the smallest |Z|, {sig(1e3*mag[low],3):g} mohm, 0 V DC, 25 °C','vendor-data',typ=sig(freq[low]/1e6,3))
    keep = sorted({k for y in (mag,res)[:1 if broken else 2] for k in taken(np.array([freq,y]),110,True)})
    for key,s,y in (('esr','esr',res),('impedance','z',mag))[broken:]:
        curve(f'{key}_vs_frequency','frequency_Hz',f'{key}_mohm',points(np.array([freq,y])[:,keep],1.,1e3),'0 V DC, 25 °C (as the chart data say); the reference plane is not stated',s,f'{CHARTS[21 if key=="esr" else 20][1]} chart data, {len(keep)} of {len(freq)} vendor points')
    if broken:
        why = f'the ESR chart of SpiCat lies above its |Z| chart from {freq[res>mag].min()/1e6:.3g} to {freq[res>mag].max()/1e6:.3g} MHz, by up to {float((res/mag).max()):.0f} times, which cannot be'
        gaps.append(dict(key='esr_vs_frequency',reason=why))
    elif (res>mag*1.001).any():
        worst = freq[res>mag*1.001]
        notes.append(f'SpiCat models |Z| and ESR apart: from {worst.min()/1e6:.3g} to {worst.max()/1e6:.3g} MHz its ESR lies above its |Z|, by up to {100*float((res/mag).max()-1):.0f} %.')
    refused = {}
    if broken:
        refused['esl_nH'] = f'computed from |Z| and ESR, and {why}'
    elif (C['impedance_vs_frequency']['points'][-1][0]<1.5*freq[low]):
        refused['esl_nH'] = f'the curves end at {freq[-1]/1e6:.4g} MHz, too close above the resonance at {freq[low]/1e6:.4g} MHz'
    else:
        refused = capesl.put(P,C,'z',at='0 V, 25 °C',where='')
        falls = capesl.falling(P,C,'z')
        if falls:
            ambiguities.append(falls)
        other = AVX_C0G.get(size)
        if diel!='C0G' and other and 'esl_nH' in P and P['esl_nH']['typ']>=1.5*other[1]:
            s = capesl.solve(C,P['srf_MHz']['typ']*1e6)
            here = f'{P["esl_nH"]["typ"]:g} nH just above the resonance'+(f', {sig(s["at"](1e9)*1e9,2):g} nH at 1 GHz' if freq[-1]>=1e9 and 5e6*P['srf_MHz']['typ']<=1e9 else '')
            ambiguities.append(dict(kind='figure',keys=['esl_nH','impedance_vs_frequency'],says=f"The |Z| and ESR charts mean {here}; SpiCat's charts of C0G parts in the same case {size} mean {other[0]:g} to {other[1]:g} nH, {other[2]:g} to {other[3]:g} nH at 1 GHz. "
                                    'The inductance follows mainly from the case, and the documents give no reason for the difference.',used='the charts of this part; its inductance may be too high'))
    gaps += [dict(key=k,reason=v) for k,v in refused.items()]
    for k in () if broken else (100,400,500,600,1000,2000):
        put(f'esr_{hertz(k)}_mohm','esr','ESR chart data, interpolated (log-log)',f'{k} kHz, 0 V DC, 25 °C','vendor-data',typ=sig(1e3*float(np.exp(np.interp(np.log(k*1e3),np.log(freq),np.log(res)))),3))
    m = re.fullmatch(r'([\d.]+) ([mμ]?)',param.get('ESR at SRF','')+('' if ' ' in param.get('ESR at SRF','') else ' '))
    if m and float(m[1]):
        v = float(m[1])*{'m':1.,'μ':1e-3,'':1e3}[m[2]]
        put('esr_at_srf_mohm','page',said('ESR at SRF'),f'ESR at the self-resonance of the record, {param["SRF"].strip()}Hz, 0 V DC, 25 °C',typ=sig(v))
        drawn = 1e3*float(np.exp(np.interp(np.log(freq[low]),np.log(freq),np.log(res))))
        if abs(drawn/v-1)>.1 and not broken:
            ambiguities.append(dict(kind='document',keys=['esr_at_srf_mohm','esr_vs_frequency'],says=f'The product record gives {v:g} mohm at the self-resonance, the ESR chart {sig(drawn,3):g} mohm at {freq[low]/1e6:.3g} MHz.',used='each as given'))

    bias = next(v[1] for k,v in chart['bias'].items() if k!='units')
    if chart['bias']['units']!=('VDC','%') or bias[0][0]!=0 or abs(bias[1][0])>.05:
        raise ValueError('DC Bias chart')
    flat = not bias[1].any()
    curve('capacitance_vs_dc_bias','dc_bias_V','capacitance_uF',points(np.array([bias[0],cap*(1+bias[1]/100)])[:,taken(bias,5 if flat else 60)]),'25 °C; AC level and frequency not stated','bias',f'DC Bias chart data, thinned from {bias.shape[1]} vendor points'+('; the change is 0 % at every one' if flat else ''))
    C['capacitance_vs_dc_bias']['note'] = f'KYOCERA AVX gives the change from the 0 V value in percent; converted to uF with the nominal {cap:g} uF at 0 V.'
    top = bias[0][-1]
    if top<rated:
        notes.append(f'The DC Bias chart ends at {top:g} V, below the rated {rated:g} V.')
    for v in BIAS:
        if v<=min(top,rated):
            put(f'capacitance_bias_{number(v)}V_uF','bias',f'nominal capacitance x (1 + DC Bias chart change at {v:g} V / 100): assumes the 0 V value equals the nominal',f'{v:g} V DC, 25 °C','computed',typ=sig(cap*(1+float(np.interp(v,*bias))/100)))

    lines = {k:v for k,v in chart['temp'].items() if k!='units'}
    if chart['temp']['units'][0]!='°C':
        raise ValueError('Temperature chart')
    if set(lines)=={'MlccTemperature'}:
        curve('capacitance_vs_temperature','temperature_C','capacitance_change_pct',points(lines['MlccTemperature'][1]),'0 V DC; change relative to 25 °C','temp','Temperature chart data, all vendor points')
    elif {'MlccTempDeltaX1','MlccTempDeltaX2'}<=set(lines):
        for n,(k,other) in enumerate((('MlccTempDeltaX1','X2'),('MlccTempDeltaX2','X1'))):
            if lines[k][0]['prefix']!='Typical Cap.Change[%]':
                raise ValueError('Temperature chart')
            curve('capacitance_vs_temperature'+('_line2' if n else ''),'temperature_C','capacitance_change_pct',points(lines[k][1]),
                  f'0 V DC; change relative to 25 °C; one of the two lines that bound "Typical Cap.Change", the other is {other}','temp',f'Temperature chart data, line {k[-2:]}, all vendor points')
    else:
        raise ValueError(f'temperature lines {list(lines)}')
    for k,(v,xy) in ((k,v) for k,v in chart.get('ripple',{}).items() if k!='units'):
        f = float(re.fullmatch(r'(\d+) kHz',v['prefix'])[1])
        curve(f'temperature_rise_vs_ripple_current_{hertz(f)}','ripple_current_A','temperature_rise_K',points(pick(xy,21)),f'{f:g} kHz ripple, 25 °C; DC bias and board not stated','ripple',f'Ripple Current chart data, {f:g} kHz, thinned')
        if xy[1][-1]>=20:
            put(f'ripple_current_20K_{hertz(f)}_A','ripple',f'Ripple Current chart data, {f:g} kHz, linear interpolation at 20 K',f'{f:g} kHz ripple, 20 K temperature rise, 25 °C; DC bias and board not stated','computed',typ=sig(float(np.interp(20,xy[1],xy[0])),3))
    if not sheets:
        notes.append('SpiCat names no data sheet for this part: dissipation factor, insulation resistance and test voltage are not recorded.')
    link = info.get('linkedProduct') or {}
    variants = [link['linkedProductName']] if 'No change in form, fit or function' in (link.get('topDescription') or '') else []
    if variants:
        notes.append(f'KYOCERA AVX calls this a historical part number; {variants[0]} is the new one, "No change in form, fit or function".')
    notes += ['Land pattern not in these documents.','Generated by partgen_avx.py.']
    ctext = f'{cap:g} uF' if cap>=.01 else f'{sig(cap*1e3):g} nF' if cap>=1e-3 else f'{sig(cap*1e6):g} pF'
    return dict(schema=partlib.SCHEMA,mpn=part,manufacturer='KYOCERA AVX',**{'class':'capacitor'},status='research record',
                summary=f'KYOCERA AVX {ctext} +-{tol:g} % {rated:g} V {diel} MLCC in {size}',family=f"KYOCERA AVX {part[:4]} {diel} multilayer ceramic capacitor"+(', high voltage' if 'HIVOLT' in param['Series'] else ''),
                **({'variants':variants} if variants else {}),sources=src,
                package=dict(name=f'{size} ({METRIC[size]} metric)',body_mm=[P['body_length_mm']['typ'],P['body_width_mm']['typ'],P['body_thickness_mm']['max']],pins=dict(TWO_ENDS),src='page',loc='info.dimension; body height: the maximum; no land pattern in the documents'),
                params=P,curves=C,models=[dict(kind='s-parameter',url=f'https://spicat.kyocera-avx.com/product/{part}',note='SpiCat offers series and shunt S-parameters, not read. The product record (info.components) holds the elements of its equivalent circuits for |Z| and ESR; they are not used here, the curves come from the chart data.')],
                gaps=gaps,**({'ambiguities':ambiguities} if ambiguities else {}),notes=notes)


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
        except (ValueError,KeyError,IndexError,TypeError,StopIteration,AttributeError,OSError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        p = rec['params']
        print(f"{part}: {rec['summary'][12:]}; ESL {p.get('esl_nH',{}).get('typ')} nH, SRF {p['srf_MHz']['typ']} MHz, 5 V {p.get('capacitance_bias_5V_uF',{}).get('typ')} gaps {[g['key'] for g in rec['gaps']]}")
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
