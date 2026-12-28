# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Murata BLM and BLE chip ferrite beads from Murata's own published data.

    python partgen_murata_bead.py CACHE_DIR PART [PART ...] [--out records/ferrite_bead]

PART is Murata's number without the packing letter (BLM18PG121SN1). Per part it reads the SimSurfing product list (fb.csv), the
part's row on its reference sheet, the characteristics service (|Z|, R and |X| against frequency, |Z| against frequency at each DC
current) and the SPICE netlist. The service gives |X| without its sign; the sign comes from the netlist, which must agree with all
three curves. Every download is kept in CACHE_DIR (one connection, a pause after each request) and never committed.
"""
import argparse
import csv
import io
import json
import re
import sys
import urllib.error
import zipfile
from pathlib import Path

import numpy as np

import _haslam  # noqa: F401
import figcurves
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import SERVICE,Cache,chara_url,curves_of,sig,TWO_ENDS
from partgen_murata_inductor import elements,solve

LIST = 'https://ds.murata.co.jp/simsurfing_data/data/fb.zip'
SHEET_URL = 'https://pim.murata.com/'
# sheet: (body L, W and T with tolerance, T by the letter after the impedance code where it depends on it; reflow lands a (gap), b
# (overall length), c (width); the types whose land drawing also has the wider copper d). Read off the drawings of section 5 and the tables of section 12.1.
SHEETS = {
    'ENFA0003':((1.6,.15),(.8,.15),{'S':(.8,.15),'SG T':(.5,.15),'T':(.6,.15)},(.7,2.0,.7),('P','S','K')),
    'ENFA0004':((1.6,.15),(.8,.15),{'S':(.8,.15)},(.7,2.0,.7),()),
    'ENFA0005':((2.0,.2),(1.25,.2),{'S':(.85,.2)},(1.2,2.4,1.25),('P','S')),
    'ENFA0006':((3.2,.2),(1.6,.2),{'S':(1.1,.2)},(2.0,4.3,1.8),('P','S')),
    'ENFA0007':((4.5,.2),(1.6,.2),{'S':(1.6,.2)},(3.0,6.0,1.2),('P',)),
    'ENFA0018':((1.0,.05),(.5,.05),{'S':(.5,.05)},(.4,1.2,.5),('P','AX','KD')),
    'ENFA0020':((.6,.03),(.3,.03),{'S':(.3,.03)},(.25,.8,.3),('PG','PX','AX')),
    'ENFA0021':((1.6,.15),(.8,.15),{'S':(.8,.15),'T':(.5,.15)},(.7,2.0,.7),()),
    'ENFA0091':((3.2,.2),(1.6,.2),{'S':(1.6,.2)},(2.0,4.3,1.8),('K',)),
    'ENFA0106':((3.2,.2),(2.5,.2),{'S':(2.0,.2)},(2.2,4.4,2.05),('S',)),
}
DERATED = {2000.:(2.,1.),1000.:(None,1.),500.:(None,.5)}        # ENFA0021: mA in the table -> A to 85 C, A at 125 C, from its derating diagram
SIZES = {(.6,.3):'0201 (0603 metric)',(1.0,.5):'0402 (1005 metric)',(1.6,.8):'0603 (1608 metric)',(2.0,1.25):'0805 (2012 metric)',
         (3.2,1.6):'1206 (3216 metric)',(4.5,1.6):'1806 (4516 metric)',(3.2,2.5):'1210 (3225 metric)'}


def number(v):
    """0.5 -> '0p5', 1 -> '1' (current in a name)."""
    return f'{v:g}'.replace('.','p')


def sheet_row(part,code,pages,row):
    """(page, impedance {min, typ, max}, A up to 85 C or None, A at 125 C or None, ohm at first, ohm after the tests, land page, body page)."""
    typ = float(row['Z100'])
    for page,text in enumerate(pages,1):
        lines = [l for l in text.splitlines() if l.strip()]
        for i,line in enumerate(lines):
            m = re.match(r'\s*'+re.escape(part)+r'[A-Z]\s(.*)',line)
            if not m or 'Part Number' in text and re.search(r'Tape|taping',line):
                continue
            rest = m[1].replace('％','%').replace(',','')
            z = dict(typ=typ)
            s = re.match(r'\s*(?:([\d.]+)±([\d.]+)(%?)|([\d.]+) ?min\.|([\d.]+) to ([\d.]+))',rest)
            split = re.search(r'(?:^|\s)([\d.]+)±([\d.]+)\s',lines[i-1]) if i and re.search(r'(?<![\d.)])%',lines[i+1] if i+1<len(lines) else '') else None
            if s and not (s[4] and split):
                if s[1]:
                    d = typ*float(s[2])/100 if s[3] else float(s[2])
                    if float(s[1])!=typ:
                        raise ValueError(f'sheet impedance {s[1]} against list {typ}')
                    z.update(min=sig(typ-d),max=sig(typ+d))
                elif s[4]:
                    z.update(min=float(s[4]))
                else:
                    z.update(min=float(s[5]),max=float(s[6]))
                rest = rest[s.end():]
            elif split and float(split[1])==typ:
                z.update(min=sig(typ*(1-float(split[2])/100)),max=sig(typ*(1+float(split[2])/100)))
            else:
                raise ValueError('impedance limits not understood: '+line.strip())
            toks = [t for t in re.split(r'\s+',re.split(r'\s(?:For|for)\b',rest)[0].strip()) if re.fullmatch(r'-|[\d.]+',t)]
            if code=='ENFA0106':
                now,r0,r1 = (float(t) for t in toks[-3:])
                return page,z,now,None,r0*1e-3,r1*1e-3
            if code=='ENFA0021':
                now,r0,r1 = (float(t) for t in toks[-3:])
                return (page,z,*DERATED[now],r0,r1)
            cool,hot,r0,r1 = toks[-4:]
            return page,z,None if cool=='-' else float(cool)/1e3,float(hot)/1e3,float(r0),float(r1)
    raise ValueError(f'no ratings row for {part} on {code}')


def record(part,cache):
    raw,sha,day = cache.get('fb.zip',LIST)
    rows = csv.DictReader(io.TextIOWrapper(zipfile.ZipFile(io.BytesIO(raw)).open('fb.csv'),'utf-8-sig'))
    row = next((r for r in rows if r['part_number']==part),None)
    if row is None:
        raise ValueError('not in fb.csv')
    src = [dict(id='list',kind='web',url=LIST,retrieved=day,sha256=sha,revision=f'SimSurfing ferrite bead product list fb.csv inside fb.zip, as served {day}; row {part}')]
    obj = row['reference_spec_en_object_key']
    name = obj.split('/')[-1]
    code = name.split('_')[0]
    if code not in SHEETS:
        raise ValueError(f'sheet {code} is not described')
    (L,dL),(W,dW),thick,(a,b,c),wide = SHEETS[code]
    _,sha,day = cache.get(name+'.pdf',SHEET_URL+obj)
    pages = cache.text(name+'.pdf')
    m = re.search(r'Spec No\.: (JENF243A[_-]\w+-\d+)',pages[0])
    src.append(dict(id='ds',kind='datasheet',url=SHEET_URL+obj,retrieved=day,sha256=sha,revision=f'Murata reference specification {m[1]} ({len([p for p in pages if p.strip()])} pages)'))
    page,z100,cool,hot,r0,r1 = sheet_row(part,code,pages,row)
    listed = float(row['RatedCurrent_mA'])/1e3
    if listed not in (cool,hot):
        raise ValueError(f'rated current: list {listed}, sheet {cool}, {hot}')
    if abs(float(row['RdcMax'])-r0)>1e-9:
        raise ValueError(f"DC resistance: list {row['RdcMax']}, sheet {r0}")
    if not all(f'{t}°C to +125°C' in re.sub(r'\s+',' ',pages[0]) for t in ('-55',)):
        raise ValueError('temperature range')
    loc = f'p. {page} section 3 Part Number and Rating, row {part}*'

    P,C,gaps,notes = {},{},[],[]
    P['impedance_100MHz_ohm'] = dict(z100,cond='100 MHz, no DC bias, room temperature',src='ds',loc=loc+'; list column Z100')
    if row['Z1G']:
        low = next((m for line in pages[page-1].splitlines() if re.match(rf'\s*{re.escape(part)}[A-Z]\s',line) for m in [re.search(rf"([\d.]+) ?min\.\s+{float(row['Z1G']):g}\s",line.replace(',',''))] if m),None)
        P['impedance_1GHz_ohm'] = dict(**(dict(min=float(low[1])) if low else {}),typ=float(row['Z1G']),cond='1 GHz, no DC bias, room temperature',src='ds' if low else 'list',loc=loc+'; typical value also list column Z1G' if low else 'column Z1G')
    P['dcr_mohm'] = dict(**({'typ':sig(float(row['Rdc_Typ'])*1e3)} if row['Rdc_Typ'] else {}),max=sig(r0*1e3),cond='DC, room temperature, as delivered',src='ds',loc=loc+'; typical value from list column Rdc_Typ' if row['Rdc_Typ'] else loc)
    P['dcr_after_test_mohm'] = dict(max=sig(r1*1e3),cond='limit after the mechanical and environmental tests',src='ds',loc=loc)
    if cool is not None:
        P['rated_current_A'] = dict(max=cool,cond='DC, ambient temperature up to 85 °C; the sheet derates it above' if code!='ENFA0106' else 'DC; the sheet states no ambient temperature',src='ds',loc=loc)
    else:
        P['rated_current_A'] = dict(max=hot,cond='DC, ambient temperature up to 125 °C',src='ds',loc=loc)
    if hot is not None:
        P['rated_current_125C_A'] = dict(max=hot,cond='DC, ambient temperature 125 °C',src='ds',loc=loc)
    P['temperature_min_C'] = dict(min=-55.,cond='operating temperature',src='ds',loc='p. 1 section 3 Operating temperature range')
    P['temperature_max_C'] = dict(max=125.,cond='operating temperature',src='ds',loc='p. 1 section 3 Operating temperature range')

    def served(id,kind,what):
        url = chara_url(part,kind)
        data,h,d = cache.get(f'{part}.{kind}.json',url)
        got = curves_of(data)
        meta = json.loads(data)['JsonCharaData'][0]['charadata'][0]
        if (meta['x_subunit']+meta['x_unit'],meta['y_subunit']+meta['y_unit'])!=('MHz','ohm'):
            raise ValueError(f'{kind}: axes')
        src.append(dict(id=id,kind='characterization',url=url,retrieved=d,sha256=h,revision=f'Murata SimSurfing characteristics service, {part}, {what}'))
        return got

    z,r,x = (np.array(served('ss_'+k,k,what)[0][1],float).T for k,what in (('z','|Z| against frequency'),('r','R against frequency'),('x','|X| against frequency')))
    url = SERVICE+f'ReqType=GetNetList&partnumbers={part}'
    data,h,d = cache.get(f'{part}.mod',url)
    text = data.decode('utf-8','replace')
    if f'.SUBCKT {part} ' not in text:
        raise ValueError('not the netlist asked for')
    src.append(dict(id='net',kind='model',url=url,retrieved=d,sha256=h,revision=f'Murata SPICE netlist {part}.mod (no date in the file)'))
    model = solve(elements(text),z[0]*1e6)
    if not (z[0]==r[0]).all() or not (z[0]==x[0]).all():
        raise ValueError('the three curves have different frequencies')
    off = max(np.abs(np.abs(model)/z[1]-1).max(),(np.abs(model.real-r[1])/z[1]).max(),(np.abs(np.abs(model.imag)-np.abs(x[1]))/z[1]).max())
    if off>.01:
        raise ValueError(f'the netlist misses the curves by {off:.1%} of |Z|')
    said = 'no DC bias, temperature not stated; about 70 vendor points spaced evenly in log f, and those that straight lines need to stay within 2 % of all {}'.format(len(z[0]))
    P['srf_MHz'] = dict(typ=sig(z[0][np.argmax(z[1])],3),cond=f'frequency of the largest |Z|, {sig(z[1].max(),3):g} ohm, no DC bias',src='ss_z',loc='|Z| curve maximum',method='vendor-data')
    if np.argmax(z[1])==len(z[1])-1:
        P['srf_MHz'] = dict(min=P['srf_MHz']['typ'],cond='|Z| still rises at the end of the data',src='ss_z',loc='|Z| curve, last point',method='vendor-data')
    signed = np.copysign(x[1],model.imag)
    keep = lambda f,y,least=70,floor=0.:figcurves.within(list(zip(f.tolist(),y.tolist())),.02,least,floor)
    for key,sid,y,what in (('impedance','ss_z',z[1],'|Z|'),('resistance','ss_r',r[1],'R'),('reactance','ss_x',signed,'X')):
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=keep(z[0],y,70,0. if key=='impedance' else .002),cond=said if key=='impedance' else said+', or 0.2 % of the largest',src=sid,loc=what+' curve',method='vendor-data')
    if (signed<0).any():
        C['reactance_vs_frequency']['note'] = 'The service serves |X|; negative (capacitive) where the netlist is.'
    i100 = float(np.interp(100,*z))
    if abs(i100/z100['typ']-1)>.1:
        notes.append(f"The |Z| curve gives {sig(i100,3):g} ohm at 100 MHz, the rating {z100['typ']:g} ohm typical: scale the curve or accept the offset, both are Murata's.")

    if row['bias_characteristic']:
        got = served('ss_bias','dc_superimpose','|Z| against frequency at each DC current')
        curves = sorted((float(cap)/1e3,np.array(pts,float).T) for cap,pts in got)
        if curves[0][0]!=0:
            raise ValueError('bias data do not start at 0 A')
        at = [(amps,float(np.exp(np.interp(np.log(100),np.log(p[0]),np.log(p[1]))))) for amps,p in curves]
        C['impedance_vs_dc_bias'] = dict(x='dc_bias_A',y='impedance_ohm',points=[[amps,sig(v)] for amps,v in at],cond='100 MHz, temperature not stated',src='ss_bias',loc='DC superimpose curves read at 100 MHz',method='vendor-data')
        for amps,p in curves:                       # with their own unbiased curve: it is another sample than impedance_vs_frequency
            C[f'impedance_vs_frequency_dc{number(amps)}A'] = dict(x='frequency_MHz',y='impedance_ohm',points=keep(*p,45),
                                                                  cond=f'{amps:g} A DC, temperature not stated; about 45 vendor points spaced evenly in log f, and those that straight lines need to stay within 2 % of all {len(p[0])}',src='ss_bias',loc=f'DC superimpose curve {amps*1e3:g} mA',method='vendor-data')
        xs,ys = zip(*at)
        for amps in (.5,1.,2.,3.):
            if amps<=xs[-1]:
                P[f'impedance_100MHz_{number(amps)}A_ohm'] = dict(typ=sig(float(np.interp(amps,xs,ys)),3),cond=f'100 MHz, {amps:g} A DC',src='ss_bias',loc='DC superimpose curves read at 100 MHz'+('' if amps in xs else ', linear between currents'),method='vendor-data')
        if abs(at[0][1]/i100-1)>.1:
            notes.append(f'Murata measured the bias curves and the unbiased curve on different samples: {sig(at[0][1],3):g} against {sig(i100,3):g} ohm at 100 MHz and 0 A.')
        if xs[-1]<P['rated_current_A']['max']:
            notes.append(f"The bias data end at {xs[-1]:g} A, below the rated {P['rated_current_A']['max']:g} A.")
    else:
        gaps.append(dict(key='impedance_vs_dc_bias',reason='SimSurfing serves no bias data for this part (fb.csv column bias_characteristic is empty) and the sheet has none'))

    kind = part[:7]
    tk = part[11] if part[10].isdigit() else part[10]
    T,dT = thick.get(kind[5:]+' '+tk) or thick[tk]
    for n,(v,dv) in zip(('length','width','thickness'),((L,dL),(W,dW),(T,dT))):
        P[f'body_{n}_mm'] = dict(min=sig(v-dv),typ=v,max=sig(v+dv),cond='',src='ds',loc='section 5 Appearance and Dimensions')
    hold = [i for i,p in enumerate(pages,1) if re.search(r'12\.1\s+Land dimensions',p)][0]
    flat = re.sub(r'\s+',' ',pages[hold-1])
    if not {a,b,c}<={float(v) for v in re.findall(r'\d+\.\d+',flat)}:
        raise ValueError('land dimensions are not on the sheet')
    copper = ' (solder resist opening; the copper is wider, dimension d of the same table, by rated current and copper thickness)' if part[5:].startswith(wide) else ''
    package = dict(name=SIZES[L,W],body_mm=[L,W,sig(T+dT)],pins=dict(TWO_ENDS),lands_mm=[[1,-sig((a+b)/4),0,sig((b-a)/2),c],[2,sig((a+b)/4),0,sig((b-a)/2),c]],src='ds',
                   loc=f'p. {hold} section 12.1 Land dimensions, reflow: gap a {a:g}, overall length b {b:g}, width c {c:g} mm'+copper+'; body height: the maximum')
    if row['production_status_en-us']!='B':
        notes.append(f"fb.csv production_status_en-us is {row['production_status_en-us']} (most parts carry B; the list does not explain its codes). Check availability before designing it in.")
    notes += ['Generated by partgen_murata_bead.py.']
    use = 'for DC power lines' if re.search(re.escape(part)+r'[A-Z].*For DC power',pages[page-1]) else 'for general use' if re.search(re.escape(part)+r'[A-Z].*For general',pages[page-1]) else ''
    rated = P['rated_current_A']['max']
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Murata',**{'class':'ferrite_bead'},status='research record',
               summary=f"Murata {kind} chip ferrite bead, {z100['typ']:g} ohm at 100 MHz, {rated:g} A, {sig(r0*1e3):g} mohm maximum, {SIZES[L,W]}"+(f' ({use})' if use else ''),
               family=f'Murata {kind} multilayer chip ferrite bead',variants=[part+x for x in 'DBJLKH' if part+x in flat+pages[page-1]] or [part+'*'],sources=src,package=package,params=P,curves=C,
               models=[dict(kind='spice',url=url,note='Murata SPICE netlist (.mod, R, L and C between port1 and port2, "Copyright(C) Murata Manufacturing Co., Ltd."), no DC bias. It gives the recorded curves; haslam.parts.bead fits its own network to them. File not committed.')],
               gaps=gaps,notes=notes)
    fit = [(amps,bead.circuit(rec,amps).error()) for amps in bead.biased(rec)]
    if max(e for amps,e in fit)>.5:
        notes.append("Murata's bias curves of this part are noisy below about 10 MHz, where |Z| is under 0.1 ohm: the fitted circuit under bias misses single points there by more than half.")
    return rec,fit


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='+')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    cache,failed = Cache(a.cache),0
    Path(a.out).mkdir(parents=True,exist_ok=True)
    for part in a.parts:
        try:
            rec,fit = record(part,cache)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,LookupError,urllib.error.URLError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        print(f"{part}: {len(rec['params'])} params, {len(rec['curves'])} curves, gaps {[g['key'] for g in rec['gaps']]}, circuit error "+', '.join(f'{x:g} A {100*e:.0f} %' for x,e in fit))
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
