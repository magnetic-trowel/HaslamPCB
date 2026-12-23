# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of switching regulators (class controller) from sheets of makers other than Texas Instruments.

partgen_switcher.py CACHE MPN... | all     CACHE/lcsc/<LCSC code>.pdf is the maker's sheet, <LCSC code>.url its address.

Every number of `rows` is checked against the page it is quoted from (partgen_fet.declared).
"""
import argparse
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

import figcurves
import figvec
import partlib
from partgen_fet import declared,page_count,sig,text
from partgen_ti_switcher import STOCK

RT = 'the package drawing gives no land pattern'
NOMODEL = 'The sheet and the listing offer no SPICE model.'
PEAK = dict(type='peak')
F = {}
F['SY8089AAAC'] = dict(file='C78988',maker='Silergy',revision='AN_SY8089/A Rev. 0.9A',printed='SY8089AAAC',family='SY8089A (SY8089A1AAC is a later 1.5 MHz part with its own sheet)',
 summary='2.7 to 5.5 V input, 2 A (3 A peak) synchronous buck, 110/80 mohm switches, 1 MHz, internal compensation, hiccup short-circuit protection, 100 % duty, SOT23-5',
 pins='EN GND LX IN FB',package=dict(name='SOT23-5',body_mm=[1.6,2.95,1.3],
  lands_mm=[[1,-1.2,-.95,.8,.55],[2,-1.2,0.,.8,.55],[3,-1.2,.95,.8,.55],[4,1.2,.95,.8,.55],[5,1.2,-.95,.8,.55]],
  loc='p. 9 "Recommended Pad Layout": pads 0.80 x 0.55 mm, 0.95 pitch, rows 2.40 apart centre to centre; body at mid tolerance, highest height. Pins from p. 2'),
 rows='''vin_V|2|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|2|-0.3//6.0|1|IN
uvlo_V|4|//2.5|1|input lockout threshold (direction not stated), hysteresis 0.2 V
quiescent_uA|4|/55/|1|IOUT 0, VFB 105 % of the reference (not switching)
shutdown_uA|4|/0.1/1|1|EN 0
reference_V|4|0.588/0.6/0.612|1|TA 25 C, VIN 5 V
switch_high_side_mohm|4|/110/|1|PFET, TA 25 C, VIN 5 V
switch_low_side_mohm|4|/80/|1|NFET, TA 25 C, VIN 5 V
current_limit_A|4|3.5//|1|PFET (peak) current limit
clock_kHz|4|/1/|1000|IOUT 500 mA
on_time_min_ns|4|/75/|1|minimum on time
duty_max_pct|4|100//|1|maximum duty cycle
soft_start_ms|4|/1.2/|1|internal
en_high_V|4|1.5//|1|EN rising
en_low_V|4|//0.4|1|EN falling
lx_discharge_ohm|4|/50/|1|output discharge switch
tsd_C|4|/160/|1|thermal shutdown
tj_max_C|2|-40//125|1|recommended junction temperature
tj_abs_max_C|2|-40//150|1|absolute maximum junction temperature
theta_ja_K_W|2|/170/|1|2 x 2 inch FR-4, 2 oz copper (note 2)
theta_jc_K_W|2|/130/|1|note 2
iout_max_A|1|//2|1|continuous; 3 A peak''',
 clock=('f_SW = 1 MHz fixed','p. 4 oscillator frequency','Typical only.'),
 output=('V_OUT = 0.6 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND, both 10 kohm to 1 Mohm','p. 2 pin FB, p. 7','R1 100 kohm, R2 50 kohm: 1.8 V, the example of p. 7'),
 more=dict(inductor_ripple=dict(expr='L = V_OUT*(1 - V_OUT/V_IN,MAX)/(F_SW*I_OUT,MAX*40 %)',src='ds',loc='p. 7 output inductor',check='1.8 V, 5.5 V, 2 A, 1 MHz: 1.51 uH; the circuit of p. 1 uses 2.2 uH')),
 gaps={'efficiency':'The efficiency figures are pictures.'},
 notes=['SY8089A folds the clock back to about 30 % and the current limit to 3.0 A on a short circuit (p. 7) and does not latch off; SY8089AAC, the other part of this sheet, latches.','A 22 pF capacitor across R1 is recommended for large load steps (p. 8).'])
F['XL4015E1'] = dict(file='C51661',maker='XLSEMI',revision='Rev 2.0',printed='XL4015E1',family='XL4015',
 summary='8 to 36 V input, 5 A buck with an internal 60 mohm P-channel switch and an external Schottky diode, 180 kHz, internal compensation, 100 % duty, TO263-5L',
 pins='GND FB SW VC VIN',tab=('6','SW'),package=dict(name='TO263-5L',loc='p. 9 package information; pins and tab from p. 2'),
 rows='''vin_V|5|8//36|1|input operation voltage
vin_abs_max_V|4|-0.3//40|1|VIN
quiescent_uA|5|/2.1/5|1000|VFB 5 V (not switching)
reference_V|5|1.225/1.25/1.275|1|VIN 8 to 40 V, VOUT 5 V, 0.5 to 5 A
switch_high_side_mohm|5|/60/80|1|internal PMOS, VIN 12 V, ISW 5 A
current_limit_A|5|/7/|1|switch current limit, VFB 0
clock_kHz|5|144/180/216|1|VIN 12 V, IOUT 500 mA
clock_short_kHz|5|/48/|1|output shorted
duty_max_pct|5|/100/|1|VFB 0
efficiency_pct|5|/87/|1|VIN 12 V, VOUT 5 V, 5 A
efficiency_24V_12V_pct|5|/93/|1|VIN 24 V, VOUT 12 V, 4 A
tj_max_C|4|-40//125|1|operating junction temperature
theta_ja_K_W|4|/30/|1|TO263-5L, free air
iout_max_A|1|//5|1|constant output current
inductor_uH|3|/47/|1|typical application circuit, 5 A
cout_uF|3|/330/|1|typical application circuit, 25 V''',
 clock=('f_SW = 180 kHz fixed','p. 5 oscillator frequency','144 to 216 kHz over the parts.'),
 output=('V_OUT = 1.25 V*(1 + R2/R1), R2 from VOUT to FB, R1 from FB to GND','p. 3 figure 4','R2 10 kohm, R1 3.3 kohm: 5.04 V for the 5 V circuit; R2 13 kohm, R1 1.5 kohm: 12.08 V for the 12 V circuit of p. 7'),
 gaps={'on_time_min_ns':'Not in the data sheet.'},
 figures=[(6,0,[(f'VIN={v}V,VOUT=5V',f'efficiency_{v}V_5V',f'VIN {v} V, VOUT 5 V, 47 uH, MBRD1045G') for v in (8,12,24,36)],'Figure 6 efficiency'),
          (7,0,[(f'VIN={v}V,VOUT=12V',f'efficiency_{v}V_12V',f'VIN {v} V, VOUT 12 V, 47 uH, MBRD1045G') for v in (15,24,36)],'Figure 8 efficiency')],
 notes=['The sheet draws a 33 nF capacitor across the upper feedback resistor and 1 uF from VC to VIN; both belong to the circuit.','The current limit is a typical number without limits.'])
F['MT2492'] = dict(file='C89358',maker='Aerosemi',revision='MT2492 data sheet, undated',nocheck=True,printed='MT2492',family='MT2492',
 summary='4.5 to 16 V input, 2 A synchronous buck, 90/70 mohm switches, 600 kHz, pulse skipping at light load, internal compensation, hiccup, SOT23-6',
 pins='BS GND FB EN VIN SW',package=dict(name='SOT23-6',loc='p. 2 pin configuration'),
 rows='''vin_V|3|4.5//16|1|input voltage range
vin_abs_max_V|2|-0.3//17|1|VIN
uvlo_V|3|//4.4|1|lockout threshold (direction not stated)
quiescent_uA|3|/0.4/0.6|1000|VEN 2 V, VFB 1.1 V (not switching)
shutdown_uA|3|/1/|1|VEN 0
reference_V|3|0.588/0.6/0.612|1|TA 25 C, VIN 4.5 V and up
switch_high_side_mohm|3|/90/|1|TA 25 C, VIN 12 V
switch_low_side_mohm|3|/70/|1|TA 25 C, VIN 12 V
current_limit_A|3|/3/|1|upper switch (peak), minimum duty cycle
clock_kHz|3|/0.6/|1000|VIN 12 V, VOUT 5 V
duty_max_pct|3|/92/|1|VFB 0.6 V
on_time_min_ns|3|/60/|1|minimum on time
soft_start_ms|5|/1/|1|internal
tsd_C|3|/160/|1|thermal shutdown
iout_max_A|1|//2|1|output current
inductor_uH|7|4.7//22|1|recommended for most applications; the circuit of p. 1 uses 10 uH''',
 clock=('f_SW = 600 kHz fixed','p. 3 oscillation frequency','Typical only.'),
 output=('V_OUT = 0.6 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND','p. 7 setting the output voltage','R1 49.9 kohm, R2 19 kohm: 2.18 V, the resistors of the circuit on p. 1 (its output voltage is not printed)'),
 gaps={'tj_max_C':'The sheet gives an operating range of -40 to 85 C (ambient) and a 160 C thermal shutdown, but no maximum junction temperature.','theta_ja_K_W':'Not in the data sheet.','efficiency':'The efficiency figures are pictures.'},
 notes=['The reference row is printed for an input up to 18 V, above the 17 V absolute maximum of the input.','Below the current where the inductor current reaches zero the part skips pulses (PFM).'])


def record(mpn,cache):
    f = F[mpn]
    pdf = cache/'lcsc'/(f['file']+'.pdf')
    pages = [re.sub(r'\s+',' ',text(pdf,i)) for i in range(1,page_count(pdf)+1)]
    if not f.get('nocheck') and not any(f['revision'] in p for p in pages):
        raise ValueError(f'{mpn}: {f["revision"]} is not printed')
    if not any(f['printed'] in p for p in pages):
        raise ValueError(f'{mpn}: {f["printed"]} is not in the data sheet')
    P = declared(pdf,f['rows'])
    P['current_limit_A'].update(PEAK)
    C = {}
    for page,index,series,title in f.get('figures',()):
        g = figvec.figures(str(pdf),page,crossing=True)[index]
        for label,key,cond in series:
            colour = next(c for c,l in g['legend'] if l.startswith(label))
            c, = figcurves.curves({**g,'traces':[t for t in g['traces'] if t['colour']==colour]})
            pts,tol = figcurves.thin(c,g)
            pts = [p for i,p in enumerate(pts) if i==0 or p[0]>pts[i-1][0]]
            C[key] = dict(x='load_current_A',y='efficiency_pct',points=[[sig(x),sig(y)] for x,y in pts],cond=cond,method='digitized',src='ds',loc=f'p. {page} {title}',
                          uncertainty=f'read from the vector drawing through its grid, thinned to within {tol:.1%} of the frame height; reading error about 0.3 % of full scale')
    pins = {str(i+1):x for i,x in enumerate(f['pins'].split())}
    if 'tab' in f:
        pins[f['tab'][0]] = f['tab'][1]+' (tab)'
    package = dict(f['package'],pins=pins,src='ds')
    why = dict(f.get('gaps',{}),**({} if 'lands_mm' in package else {'package.lands_mm':RT}),spice_model=NOMODEL)
    eq = lambda t:dict(expr=t[0],src='ds',loc=t[1],check=t[2])
    src = dict(id='ds',kind='datasheet',url=pdf.with_suffix('.url').read_text().strip(),revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
               sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),note=f"copy of the maker's sheet kept by LCSC under {f['file']}")
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'controller'},status='research record',summary=f"{mpn}: {f['summary']}.",family=f['family'],
               variants=[dict(mpn=mpn,note='this record')],sources=[src],package=package,params=P,curves=C,
               equations=dict(clock_setting=eq(f['clock']),output_setting=eq(f['output']),**f.get('more',{})),notes=f.get('notes',[]))
    rec = json.loads(json.dumps({k:v for k,v in rec.items() if v}))
    lost = [k for k in partlib.missing(rec) if k not in why]
    if lost:
        raise ValueError(f'{mpn}: {lost} missing and no reason is given')
    rec['gaps'] = [dict(key=k,reason=v) for k,v in why.items()]+[STOCK]
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    for mpn in F if a.mpn==['all'] else a.mpn:
        (partlib.ROOT/'controller'/partlib.filename(mpn)).write_text(json.dumps(record(mpn,a.cache),indent=1,ensure_ascii=False)+'\n',encoding='utf-8')


if __name__=='__main__':
    sys.exit(main())
