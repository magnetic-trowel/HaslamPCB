# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of switching regulators (class controller) from sheets of makers other than Texas Instruments.

partgen_switcher.py CACHE MPN... | all     CACHE/lcsc/<LCSC code>.pdf is the maker's sheet, <LCSC code>.url its address.

Every number of `rows` is checked against the page it is quoted from (partgen_fet.declared).

Entries written with `part` are shorter: `file` may name a sheet in another folder of the cache (`rohm/bd9c301fj`), and a row is
`name page min/typ/max condition`, rows parted by `;` or a line end, with the names of SHORT. The values are in the unit
of the full name unless a factor follows them (`f 5 /1.3/ *1000`). `near` checks more than `declared`: the numbers of one row must stand within
three printed lines of each other.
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
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared,page_count,sig,text
from partgen_ti_switcher import STOCK

RT = 'the package drawing gives no land pattern'
RT2 = 'No land pattern was read from the sheet.'
NOMODEL = 'The sheet and the listing offer no SPICE model.'
PEAK = dict(type='peak')
F = {}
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

def ncp3170(k,clock,clock_rows,page,eff):
    F[f'NCP3170{k}DR2G'] = dict(file='C145192',maker='onsemi',revision='NCP3170/D',nocheck=True,printed=f'NCP3170{k}DR2G',family='NCP3170',
     summary=f'4.5 to 18 V input, 3 A synchronous buck, 90/25 mohm P-channel and N-channel switches, {clock}, peak-current control with external compensation (OTA), diode emulation at light load, power good, SOIC-8',
     pins='PGND VIN AGND FB COMP EN PG VSW',package=dict(name='SOIC-8',
      lands_mm=[[i+1,-2.75 if i<4 else 2.75,(1.5-i if i<4 else i-5.5)*-1.27,1.52,.6] for i in range(8)],
      loc='p. 26 "Soldering footprint": pads 1.52 x 0.6 mm, 1.27 pitch, 4.0 inside and 7.0 outside. Pins from p. 2'),
     rows='''vin_V|3|4.5//18|1|recommended operating conditions
vin_abs_max_V|3|-0.3//20|1|VIN
uvlo_V|4|/4.41/|1|VIN rising; 4.13 V falling
quiescent_uA|4|/1.7/2.0|1000|VFB 0.8 V (not switching)
shutdown_uA|4|/13/17|1|EN 0
reference_V|4|0.792/0.8/0.808|1|TA 25 C
switch_high_side_mohm|4|/90/130|1|VIN 12 V; 100 typ, 150 max at 4.5 V
switch_low_side_mohm|4|/25/35|1|VIN 12 V; 29 typ, 39 max at 4.5 V
current_limit_A|4|4.0//6.0|1|by design
ea_gm_uS|4|/201/|1|transconductance of the error amplifier
ea_source_uA|4|/20.1/|1|FB at 0
ea_sink_uA|4|/21.3/|1|FB at 2 V
ea_dc_gain_dB|4|40/55/|1|by design
slope_V_A|2|/0.030/|1|block diagram, sum of the current sense and the slope compensation
soft_start_ms|4|3.5/4.6/6.0|1|ramp of the reference
en_high_V|4|/1.41/|1|enable threshold, single value
tsd_C|4|/164/|1|thermal shutdown, by design
tj_max_C|3|-40//125|1|recommended junction temperature
tj_abs_max_C|3|//150|1|absolute maximum junction temperature
theta_ja_K_W|3|/87/|1|2 x 2 inch FR-4, 2 oz copper (note 2)
theta_jc_K_W|3|/37.8/|1|note 2
iout_max_A|1|//3|1|output current\n'''+clock_rows,
     clock=(f'f_SW = {clock} fixed','p. 4 oscillator frequency','A: 450 to 550 kHz; B: 900 to 1100 kHz.'),
     output=('V_OUT = 0.8 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to AGND','p. 21','R1 24.9 kohm, R2 8.06 kohm: 0.8*(1 + 3.089) = 3.27 V; table 7 lists the pair for 3.3 V'),
     figures=[(page,i,[((.3,3.,y),f'efficiency_{vi}V_{vo}V'.replace('.','p'),f'VIN {vi} V, VOUT {vo} V, {clock}') for vo,y in c],f'{t} efficiency') for i,vi,t,c in eff],
     gaps={'on_time_min_ns':'The sheet gives a minimum duty ratio, duty_min_pct, and no time.','en_low_V':'One threshold only, en_high_V.'},
     notes=['The efficiency curves are read from 0.3 A up; below that the lines of the figure cross.','The part turns the lower switch off at zero inductor current, so the light-load behaviour is that of a diode rectifier.'])
ncp3170('A','500 kHz','clock_kHz|4|450/500/550|1|A version\nduty_max_pct|4|91//96|1|A version\nduty_min_pct|4|6.0//11|1|A version, VIN 12 V',8,
 [(0,12,'Figure 20',((5,92.77),(3.3,90.69),(1.8,85.93),(1.2,82.0))),(1,5,'Figure 21',((3.3,90.14),(1.8,86.69),(1.2,83.32)))])
ncp3170('B','1 MHz','clock_kHz|4|900/1000/1100|1|B version\nduty_max_pct|4|90//96|1|B version\nduty_min_pct|4|4.0//11.5|1|B version, VIN 12 V',9,
 [(0,12,'Figure 24',((5,94.47),(3.3,92.16),(1.8,82.33),(1.2,75.45))),(1,5,'Figure 25',((3.3,91.56),(1.8,82.6),(1.2,77.65)))])
F['AP3441SHE-7B'] = dict(file='C2070918',maker='Diodes Incorporated',revision='DS39754 Rev. 3 - 2',printed='AP3441SHE-7B',family='AP3441 (AP3441L latches off after a short circuit or an overvoltage)',
 summary='2.7 to 5.5 V input, 3 A synchronous buck, 72/53 mohm switches, 1 MHz, pulse skipping at light load, internal compensation, hiccup, 100 % duty, power good, U-DFN2020-8',
 pins='FB PG VIN PGND NC LX EN SGND',package=dict(name='U-DFN2020-8 (Type E)',body_mm=[2.,2.,.6],
  lands_mm=[[i+1,(i-1.5 if i<4 else 5.5-i)*.5,.9 if i<4 else -.9,.35,.5] for i in range(8)]+[['EP',0,0,1.8,1.]],
  loc='p. 12 "Suggested Pad Layout": X 0.35, Y 0.5, C 0.5, X1 1.8, Y1 1.0, Y2 2.3. Pins from p. 2; the pad has no connection inside'),
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|input voltage
uvlo_V|5|/2.4/2.5|1|VIN rising, hysteresis 0.2 V
quiescent_uA|5|/55/|1|VFB 0.65 V (not switching)
shutdown_uA|5|/0.1/1|1|EN 0
reference_V|5|0.591/0.6/0.609|1|TA 25 C
switch_high_side_mohm|5|/72/|1|100 mA, VIN 5 V
switch_low_side_mohm|5|/53/|1|100 mA, VIN 5 V
current_limit_A|5|3.5//|1|peak inductor current
clock_kHz|5|0.8/1/1.2|1000|TA 25 C
duty_max_pct|5|100//|1|maximum duty cycle
soft_start_ms|5|0.7/1.0/1.3|1|internal
en_high_V|5|1.5//|1|enabled
en_low_V|5|//0.4|1|disabled
lx_discharge_ohm|5|/50/|1|output discharge switch
vin_ovp_V|5|/6.3/|1|VIN rising
tsd_C|5|/150/|1|over temperature protection
tj_max_C|4|-40//125|1|recommended junction temperature
tj_abs_max_C|4|//150|1|absolute maximum
theta_ja_K_W|4|/70/|1|absolute maximum table
theta_jc_K_W|4|/8.2/|1|simulated
iout_max_A|1|//3|1|maximum output current''',
 clock=('f_SW = 1 MHz fixed','p. 5 oscillator frequency','0.8 to 1.2 MHz.'),
 output=('V_OUT = 0.6 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to SGND','p. 2 typical application','R1 200 kohm, R2 100 kohm: 1.8 V, the circuit of p. 2'),
 gaps={'on_time_min_ns':'Not in the data sheet.','efficiency':'The efficiency figure is drawn with markers on a logarithmic axis and was not read.'},
 notes=['The circuit of p. 2 uses 2.2 uH, two 22 uF output capacitors and 22 pF across R1.'])
F['AP3211KTR-G1'] = dict(file='C154863',maker='Diodes Incorporated',revision='DS41396 Rev. 2 - 2',printed='AP3211KTR-G1',family='AP3211',
 summary='4.5 to 18 V input, 1.5 A non-synchronous (external Schottky) buck, 350 mohm switch, 1.4 MHz, peak-current control, internal compensation, hiccup, SOT-23-6',
 pins='BS GND FB EN IN SW',package=dict(name='SOT-23-6',
  lands_mm=[[i+1,-1.3 if i<3 else 1.3,(i-1 if i<3 else 4-i)*.95,1.,.7] for i in range(6)],loc='p. 10 "Suggested Pad Layout": Z 3.6, G 1.6, X 0.7, Y 1.0, E 0.95. Pins from p. 2'),
 rows='''vin_V|3|4.5//18|1|recommended operating conditions
vin_abs_max_V|3|-0.3//20|1|input pin
uvlo_V|4|3.3/3.8/4.3|1|VIN rising, hysteresis 0.2 V
quiescent_uA|4|/0.8/1.1|1000|VFB 0.9 V (not switching)
shutdown_uA|4|/0.1/1.0|1|EN 0
reference_V|4|0.785/0.810/0.835|1|TA 25 C
switch_high_side_mohm|4|/0.35/|1000|1 A
switch_leakage_uA|4|/0.1/10|1|VIN 18 V, EN 0
current_limit_A|4|1.8/2.4/|1|switch current limit
clock_kHz|4|1.1/1.4/1.7|1000|TA 25 C; 460 kHz typ in a short circuit
duty_max_pct|4|/90/|1|VFB 0.6 V
on_time_min_ns|4|/100/|1|minimum on time
soft_start_ms|4|/200/|0.001|internal
en_high_V|4|1.5//|1|enabled
en_low_V|4|//0.4|1|disabled
fb_ovp_V|4|/0.972/|1|feedback overvoltage threshold
tsd_C|4|/160/|1|thermal shutdown
tj_abs_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/220/|1|absolute maximum table
iout_max_A|3|1.5//|1|recommended operating conditions''',
 clock=('f_SW = 1.4 MHz fixed; 460 kHz while FB is below 0.25 V','p. 4 oscillator frequency','1.1 to 1.7 MHz.'),
 output=('V_OUT = 0.81 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND','p. 1 typical application','R1 49.9 kohm, R2 16.3 kohm: 3.29 V; the circuit of p. 1 says 3.3 V'),
 gaps={'tj_max_C':'The sheet gives an ambient range of -40 to 85 C, a 150 C absolute maximum and a 160 C thermal shutdown.','switch_low_side_mohm':'External Schottky diode.','efficiency':'The efficiency figure has an uneven logarithmic axis and was not read.'},
 notes=['The circuit of p. 1 uses 4.7 uH, 22 uF at the output and 10 nF between BS and SW.'])


F['PAM2401SCADJ'] = dict(file='C508238',maker='Diodes Incorporated',revision='DS37285 Rev. 1 - 2',printed='PAM2401SCADJ',family='PAM2401',
 summary='0.9 to 4.75 V input, synchronous boost, 100/150 mohm switches, 1 MHz, current-mode control, resistor-set current limit of 1 to 3 A, internal compensation, output disconnect, pulse skipping, MSOP-8',
 pins='LX EN VIN AGND FB RSET OUT PGND',package=dict(name='MSOP-8',
  lands_mm=[[i+1,-1.975 if i<4 else 1.975,round((i-1.5 if i<4 else 5.5-i)*.65,4),1.35,.45] for i in range(8)],loc='p. 9 "Suggested Pad Layout": Y1 5.3, Y 1.35, X 0.45, C 0.65. Pins from p. 2'),
 rows='''vin_V|4|0.9//4.75|1|VOUT 5 V, no load; 2.7 V and up for 1 A
vin_abs_max_V|3|-0.3//6.0|1|input pin
vin_start_V|4|/1/|1|0.1 A, VOUT 3.3 V
vout_V|4|2.5//5|1|adjustable range
quiescent_uA|4|/150/|1|no load, switching, VOUT 5 V
shutdown_uA|4|/0.1/1|1|EN low
clock_kHz|4|0.8/1/1.2|1000|oscillator
duty_max_pct|4|/87.5/|1|maximum duty cycle
reference_V|4|0.588/0.6/0.612|1|no load
switch_low_side_mohm|4|/100/170|1|N-channel switch
switch_high_side_mohm|4|/150/250|1|P-channel synchronous rectifier
current_limit_A|4|/3/|1|RSET open or above 200 kohm; 1.5 at 100 kohm, 1 at 66 kohm; by design
precharge_current_A|4|/500/|0.001|while VOUT + 0.5 V is below VIN
switch_leakage_uA|4|0.1//2|1|LX; the sheet prints 0.1 under MIN
en_high_V|4|1.5//|1|VIN 3.3 V; 0.8 at 0.9 V
en_low_V|4|//0.2|1|VIN above 1.2 V
tsd_C|4|/160/|1|50 C hysteresis
tj_max_C|3|-40//125|1|recommended operating conditions
theta_ja_K_W|3|//180|1|MSOP-8
theta_jc_K_W|3|//75|1|MSOP-8''',
 clock=('f_SW = 1 MHz fixed','p. 4 oscillator frequency','0.8 to 1.2 MHz.'),
 output=('V_OUT = 0.6 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND','p. 5 output voltage set equation','R2 100 kohm, R1 750 kohm: 5.1 V (computed); the sheet gives them for 5 V'),
 figures=[(6,0,[(f'Vin={v}V',f'efficiency_{v.replace(".","p")}V_5V',f'VIN {v} V, VOUT 5 V') for v in ('3.3','4.5')],'Figure 4 efficiency, MSOP-8')],
 gaps={'on_time_min_ns':'Not in the sheet.'})


SHORT = dict(vin='vin_V',vabs='vin_abs_max_V',sw='sw_abs_max_V',vout='vout_V',iq='quiescent_uA',ish='shutdown_uA',ref='reference_V',hs='switch_high_side_mohm',ls='switch_low_side_mohm',
 swr='switch_mohm',lim='current_limit_A',lval='current_limit_valley_A',lneg='current_limit_negative_A',f='clock_kHz',fr='clock_range_kHz',ton='on_time_min_ns',toff='off_time_min_ns',dmax='duty_max_pct',dmin='duty_min_pct',ss='soft_start_ms',
 iss='soft_start_uA',uvr='uvlo_rising_V',uvf='uvlo_falling_V',uvh='uvlo_hysteresis_V',uv='uvlo_V',enh='en_high_V',enl='en_low_V',enr='en_rising_V',enf='en_falling_V',tsd='tsd_C',tsdh='tsd_hysteresis_C',tj='tj_max_C',tja='tj_abs_max_C',
 ja='theta_ja_K_W',jc='theta_jc_K_W',jt='theta_jc_top_K_W',jb='theta_jc_bot_K_W',io='iout_max_A',gm='ea_gm_uS',leak='switch_leakage_uA',l='inductor_uH',gcs='current_sense_gain_A_V',vf='rectifier_vf_V',tss='soft_start_us')
RATING = ('vin_abs_max_V','sw_abs_max_V','tj_abs_max_C')
SAYS = dict(vin_V='recommended operating range',vin_abs_max_V='absolute maximum',sw_abs_max_V='absolute maximum',tj_max_C='operating junction temperature',tj_abs_max_C='absolute maximum',
 iout_max_A='rated output current',tsd_C='thermal shutdown',vout_V='output voltage range',theta_ja_K_W='junction to ambient',theta_jc_K_W='junction to case',theta_jc_top_K_W='junction to case top',theta_jc_bot_K_W='junction to case bottom')
ROW = re.compile(r'(\w+) (\d+) ([-±\d./,]+)(?: \*([\d.e-]+))?(?: (.+))?$')


def near(pdf,page,values):
    """Whether the numbers of a row are printed within three lines of each other."""
    lines = [l for l in text(pdf,page).split('\n') if l.strip()]
    want = [re.compile(rf'(?<!\d)(?<!\d\.){re.escape(v.lstrip("-"))}(?![\d]|\.\d)') for v in values.replace('±','').split('/') if v]
    return any(all(w.search('\n'.join(lines[i:i+3])) for w in want) for i in range(len(lines)))


def full(rows,cond):
    """The rows of `part` in the form `declared` reads."""
    out = []
    for r in filter(None,map(str.strip,re.split(r'[;\n]',rows))):
        m = ROW.match(r)
        if not m:
            raise ValueError(f'not a row: {r}')
        key = SHORT.get(m[1],m[1])
        out.append('|'.join((key,m[2],m[3],m[4] or '1',m[5] or SAYS.get(key,'absolute maximum' if '_abs_max_' in key else cond))))
    return '\n'.join(out)


def divider(ref,page,r1,r2,where='R1 from VOUT to FB, R2 from FB to GND'):
    """The output setting of a part with a feedback divider, with a pair of resistors in kohm as the example."""
    return (f'V_OUT = {ref} V*(1 + R1/R2), {where}',f'p. {page}',f'computed: R1 {r1} kohm, R2 {r2} kohm: {sig(ref*(1+r1/r2),4)} V')


def part(mpn,file,maker,rev,summary,pins,package,rows,clock,output,cond,gaps='',why=None,**more):
    """One compact entry. `gaps`: required facts the sheet does not give; `why`: those with a reason of their own."""
    F[mpn] = dict(dict(file=file,maker=maker,revision=rev,printed=mpn,family=mpn,summary=summary,pins=pins,package=package if isinstance(package,dict) else dict(name=package),
                       rows=full(rows,cond),strict=True,clock=clock,output=output,gaps=dict({k:'Not in the data sheet.' for k in gaps.split()},**(why or {}))),**more)


def dual(n,pitch,row,length,width,ep=None):
    """Lands of a two-row package, pads `length` long across the body, `row` apart centre to centre."""
    k = n//2
    return [[i+1,-row/2 if i<k else row/2,round(((k-1)/2-(i if i<k else n-1-i))*-pitch,4),length,width] for i in range(n)]+([['EP',0,0,*ep]] if ep else [])


# --- ROHM: the maker's own sheets -------------------------------------------------------------------------------------------------
HTSOP = dict(name='HTSOP-J8, exposed pad',loc='pins from p. 2')
VQFN16 = dict(name='VQFN016V3030, exposed pad',body_mm=[3.,3.,1.],loc='body from p. 1 (greatest height), pins from p. 2')
def rohm(mpn,file,rev,*a,**k):
    part(mpn+'-E2','rohm/'+file,'ROHM Semiconductor',rev,*a,**dict(dict(printed=mpn,family=mpn),**k))
TJROHM = 'maximum junction temperature, absolute maximum ratings (the only junction limit printed)'
for m,file,rev,io,vin,ref,f,frange,hs,lsr,lim,iq,dm,ss,pw,pout,uv in (
    ('BD9E301EFJ-LB','bd9e301efj-lb','Rev.004',2.5,'36','0.98/1.00/1.02','570 kHz','484/570/656',170,140,'5.0','1.5/2.5','85/90/95','1.5/3.0/6.0',150,22,('6.1/6.4/6.7','100/200/300')),
    ('BD9E303EFJ-LB','bd9e303efj-lb','Rev.003',3,'36','0.990/1.000/1.010','300 kHz','255/300/345',90,80,'5.2','2.2/3.0','90/95/99','1.25/2.50/5.00',200,18,('4.7/5.0/5.3','1.2/1.4/1.6'))):
    rohm(m,file,rev,f'7 to {vin} V input, {io:g} A synchronous buck, {hs}/{lsr} mohm switches, {f}, current-mode control with external compensation, HTSOP-J8','BOOT VIN EN AGND FB COMP PGND SW',HTSOP,
     f'''vin 5 7.0//{vin}; vabs 5 -0.3//40; iq 5 /{iq} *1000 VFB 1.1 V, not switching; ish 5 /0/10 VEN 0; ref 5 {ref}
f 5 {frange}; dmax 5 {dm}; hs 5 /{hs}/ 100 mA; ls 5 /{lsr}/ 100 mA; lim 5 /{lim}/ over current limit; uvf 5 {uv[0]} VIN falling; uvh 5 {uv[1]} *{.001 if uv[1]=="100/200/300" else 1}
enh 5 2.5//; enl 5 //0.8; ss 5 {ss}; ton 5 /{pw}/ shortest output pulse the setting may ask for (note 2); tj 5 -40//150 operating junction temperature range, absolute maximum ratings
ja {'25 /33.3/' if io==2.5 else '23 /45.2/'} 4-layer board; io 5 //{io:g}; vout 5 1.0// highest: VIN times {'0.7' if io==2.5 else '0.8'}''',(f'f_SW = {f} fixed','p. 5 switching frequency',frange.replace('/',' to ',1).split(' to ')[0]+' to '+frange.split('/')[2]+' kHz.'),
     divider(1.,pout,40,10),'Ta 25 C, VIN 24 V, VEN 3 V',printed=m,
     family=m[:7]+' (the same sheet covers '+m.replace('EFJ','UEFJ')+')')
rohm('BD9E302EFJ','bd9e302efj','Rev.002','7 to 28 V input, 3 A synchronous buck, 90/70 mohm switches, 550 kHz, current-mode control with external compensation, light-load mode, HTSOP-J8','BOOT VIN EN AGND FB COMP PGND SW',HTSOP,
 '''vin 6 7.0//28; vabs 5 -0.3//30; iq 6 /290/580 VFB 0.9 V, not switching; ish 6 /0/10 VEN 0; ref 6 0.792/0.800/0.808; f 6 484/550/616; hs 6 /90/ 100 mA; ls 6 /70/ 100 mA; lim 6 /5.2/ over current limit
uvf 6 6.0/6.4/6.7 VIN falling; uvh 6 100/200/300 *0.001; enh 6 2.5//; enl 6 //0.8; ss 6 1.2/2.5/5.0; ton 6 /200/ shortest output pulse the setting may ask for (note 1); ja 5 /45.2/ 4-layer board (2s2p), 206.4 on one layer
io 6 //3.0; vout 6 1.0// highest: VIN times 0.7''',('f_SW = 550 kHz fixed','p. 6 switching frequency','484 to 616 kHz.'),divider(.8,30,30,10),'Ta 25 C, VIN 12 V, VEN 3 V',why={'tj_max_C':'The ratings give the ambient range (-40 to 85 C) and no junction limit; the thermal shutdown is at 175 C.'})
rohm('BD9E100FJ-LB','bd9e100fj-lb','Rev.003','7 to 36 V input, 1 A synchronous buck, 300/300 mohm switches, 1 MHz, current-mode control with external compensation, SOP-J8','BOOT VIN EN AGND FB COMP PGND SW',dict(name='SOP-J8',loc='pins from p. 2'),
 '''vin 5 7.0//36; vabs 5 -0.3//40; iq 5 /1.5/2.5 *1000 VFB 1.1 V, not switching; ish 5 /0/10 VEN 0; ref 5 0.98/1.00/1.02; f 5 0.85/1.00/1.15 *1000; dmax 5 85/90/95; hs 5 /300/ 100 mA; ls 5 /300/ 100 mA; lim 5 /3.0/ over current limit
uvf 5 6.1/6.4/6.7 VIN falling; uvh 5 100/200/300 *0.001; enh 5 2.5//; enl 5 //0.8; ss 5 1.5/3.0/6.0; ton 5 /150/ shortest output pulse the setting may ask for (note 2); tj 5 -40//150 operating junction temperature range, absolute maximum ratings
ja 25 /185.2/ 1-layer board, 70 x 70 mm of copper on the back; io 5 //1.0; vout 5 1.0// highest: VIN times 0.7''',('f_SW = 1 MHz fixed','p. 5 switching frequency','0.85 to 1.15 MHz.'),divider(1.,22,40,10),'Ta 25 C, VIN 24 V, VEN 3 V')
for io,hs,lim,uv,uvh,mind in ((3,65,'3.5','3.75/4.0/4.25','0.2','12.5'),(4,65,'4.5','3.75/4.0/4.25','0.2','12.5'),(5,50,'5.5','3.8/4.1/4.4','0.3','7.5'),(6,50,'6.5','3.8/4.1/4.4','0.3','7.5')):
    m = f'BD9C{io}01'+('FJ' if io==3 else 'EFJ')
    rohm(m,m.lower(),'Rev.004' if io<5 else 'Rev.005',f'4.5 to 18 V input, {io} A synchronous buck, {hs}/35 mohm P-channel and N-channel switches, 500 kHz, current-mode control with external compensation, {"SOP-J8" if io==3 else "HTSOP-J8"}',
     'PGND VIN AGND FB COMP EN SW SW',dict(name='SOP-J8',loc='pins from p. 2') if io==3 else HTSOP,
     f'''vin 3 4.5//18.0; vabs 3 //20; sw 3 //20; iq 4 /1.5/2.5 *1000 active, VFB 0.75 V; ish 4 /1.0/10.0 VEN 0; ref 4 0.792/0.800/0.808 FB joined to COMP; f 4 450/500/550; hs 4 /{hs}/ 1 A; ls 4 /35/ 1 A; leak 4 /0/5 VIN 18 V
lim 4 {lim}//; dmin 4 //{mind}; uvr 4 {uv} VIN sweep up; uvh 4 /{uvh}/; enh 4 2.0//; enl 4 //0.8; ss 4 0.5/1.0/2.0; tj 3 //150 {TJROHM}; io 3 //{io}.0''',
     ('f_SW = 500 kHz fixed','p. 4 switching frequency','450 to 550 kHz.'),divider(.8,14,30,10),'Ta 25 C, VIN 12 V, VEN 5 V',
     why={'on_time_min_ns':'The sheet limits the duty ratio (duty_min_pct) and gives no time.','theta_ja_K_W':'The sheet gives the allowable dissipation and its derating, and no thermal resistance.'},
     notes=['The output falls with the input: at 5 V input the sheet sets the output with 0.793 V in place of 0.8 V (p. 14).'] if io==3 else [])
rohm('BD9D320EFJ','bd9d320efj','Rev.001','4.5 to 18 V input, 3 A synchronous buck, 100/70 mohm switches, 700 kHz, constant on-time control, HTSOP-J8','EN FB VREG SS GND SW BOOT VIN',HTSOP,
 f'''vin 4 4.5/12/18; vabs 4 //20; sw 4 //20; iq 5 /1/2 *1000 VEN 3 V, no load, not switching; ish 5 /2/15 VEN at GND; ref 5 0.753/0.765/0.777 VOUT 1.8 V; f 1 /700/; hs 5 /100/200; ls 5 /70/140; lim 5 /5/ lower switch (p. 13), not tested at outgoing inspection (note 5)
on_time_ns 5 /215/ VIN 12 V, VOUT 1.8 V; toff 5 100/200/; iss 5 1.4/2.0/2.6; enh 5 2.2//; enl 5 //0.3; tj 4 //150 {TJROHM}; io 4 //3; vout 4 0.765//7 and between 0.07 and 0.65 times VIN''',
 ('f_SW = about 700 kHz, set by the on time: t_ON = V_OUT/(V_IN*f_SW)','p. 1, p. 5 on time','VOUT 1.8 V, VIN 12 V, 215 ns: 698 kHz.'),divider(.765,15,20,10),'Ta 25 C, VIN 12 V, VEN 3 V',limit='valley',
 why={'on_time_min_ns':'The sheet gives the on time at one point (on_time_ns) and no least one.','theta_ja_K_W':'The sheet gives the allowable dissipation and its derating, and no thermal resistance.'})
for io,ron,iq,typ,low in ((3,60,'350/500','6.0','3.8'),(4,60,'350/500','6.5','4.8'),(6,25,'400/600','9','7.5')):
    rohm(f'BD9A{io}00MUV',f'bd9a{io}00muv','Rev.003' if io==3 else 'Rev.002',f'2.7 to 5.5 V input, {io} A synchronous buck, {ron}/{ron} mohm switches, 1 MHz, current-mode control with external compensation, light-load mode, power good, VQFN016V3030',
     'PVIN PVIN PGND PGND AGND FB ITH MODE SS SW SW SW BOOT PGD EN AVIN',VQFN16,
     f'''vin 5 2.7//5.5; vabs 5 -0.3//7; iq 6 /{iq} no load, not switching; ish 6 /0/10 EN at GND; ref 6 0.792/0.8/0.808; f 6 800/1000/1200; hs 6 /{ron}/{2*ron}; ls 6 /{ron}/{2*ron}; lim 20 /{typ}/ upper switch, design value; current_limit_low_A 22 {low}// least value in the soft-start design example; tj 20 //150 as named by the text on the thermal shutdown
uvf 6 2.35/2.45/2.55 VIN falling; uvr 6 2.425/2.55/2.7 VIN rising; enh 6 2.0//; enl 6 //0.8; ss 6 0.5/1.0/2.0 internal; iss 6 0.9/1.8/3.6; io 5 //{io}; vout 5 0.8// highest: VPVIN times 0.7; ja 26 /47.0/ 4-layer board with 5505 mm2 of copper on each layer, 70.62 with 6.28 mm2, 201.6 on one layer''',
     ('f_SW = 1 MHz fixed','p. 6 switching frequency','800 to 1200 kHz.'),divider(.8,23,30,10),'Ta 25 C, VIN 5 V, VEN 5 V',
     gaps='on_time_min_ns')
for io,ron,iq,low,typ,up,enl,ja in ((2,50,'40/60','2.9','4.5',None,'0.8',0),(3,35,'35/50','3.8','5.0',None,'0.3',0),(4,30,'45/80','4.5','7','9.5','0.8',1),(5,30,'45/80','5.5','7.4','9.5','0.8',1),(6,30,'45/80','6.5','8','11','0.8',0)):
    rohm(f'BD9B{io}00MUV',f'bd9b{io}00muv','Rev.00'+'0011322'[io],f'2.7 to 5.5 V input, {io} A synchronous buck, {ron}/{ron} mohm switches, 1 or 2 MHz by the FREQ pin, constant on-time control, light-load mode, power good, VQFN016V3030',
     'PVIN PVIN PGND PGND AGND FB FREQ MODE SS SW SW SW BOOT PGD EN AVIN',VQFN16,
     f'''vin 5 2.7//5.5; vabs 5 -0.3//7; iq 6 /{iq} FREQ high, no load, not switching; ish 6 /0/10 EN at GND; ref 6 0.792/0.8/0.808; f 1 /1/ *1000 FREQ high; 2 MHz with FREQ low
clock_high_kHz 1 /2/ *1000 FREQ low; on_time_1V2_ns 6 192/240/288 VOUT 1.2 V, FREQ high; on_time_1V2_fast_ns 6 96/120/144 VOUT 1.2 V, FREQ low; hs 6 /{ron}/{2*ron}; ls 6 /{ron}/{2*ron}
lim 18 /{typ}/ {'upper switch' if not up else 'lower switch'}; tj 19 //150 as named by the text on the thermal shutdown; current_limit_low_A 21 {low}// {'over current limit' if not up else 'lower switch'}, design example
uvf 6 2.35/2.45/2.55 VIN falling; uvr 6 2.425/2.55/2.7 VIN rising; enh 6 2.0//; enl 6 //{enl}; ss 6 0.5/1.0/2.0 internal; iss 6 0.5/1.0/2.0; io 5 //{io}{'.0' if io==5 else ''}; vout 5 0.8// highest: VPVIN times 0.8'''.replace('high; 2 MHz','high, 2 MHz')
     +(f'\ncurrent_limit_high_side_A 18 /{up}/ upper switch' if up else '')+('\nja 5 /57.5/ 4-layer board (2s2p), 189.0 on one layer' if ja else '\nja 24 /47.0/ 4-layer board with 5505 mm2 of copper on each layer, 70.62 with 6.28 mm2, 201.6 on one layer'),
     ('f_SW = 1 MHz with FREQ at AVIN, 2 MHz with FREQ at ground, set by the on time','p. 1, p. 6 on time','VOUT 1.2 V, VIN 5 V, 240 ns: 1 MHz; 120 ns: 2 MHz.'),divider(.8,22,30,10),'Ta 25 C, VIN 5 V, VEN 5 V',
     limit='valley' if up else 'peak',why={'on_time_min_ns':'The sheet gives the on time at VOUT 1.2 V (on_time_1V2_ns) and no least one.'})
rohm('BD9B304QWZ','bd9b304qwz','Rev.002','2.7 to 5.5 V input, 3 A synchronous buck, 40/40 mohm switches, 1 or 2 MHz by the FREQ pin, constant on-time control, light-load mode, 2 x 2 mm','VIN EN BOOT SW MODE FREQ FB GND',
 dict(name='UMMP008AZ020, exposed pad',body_mm=[2.,2.,.4],loc='body from p. 1 (greatest height), pins from p. 2'),
 f'''vin 6 2.7//5.5; vabs 5 -0.3//7; iq 6 /40/60 FREQ high, no load, not switching; ish 6 /0/10 EN at GND; ref 6 0.792/0.8/0.808; f 1 /1/ *1000 FREQ high, 2 MHz with FREQ low; clock_high_kHz 1 /2/ *1000 FREQ low
on_time_1V2_ns 6 192/240/288 VOUT 1.2 V, FREQ high; on_time_1V2_fast_ns 6 96/120/144 VOUT 1.2 V, FREQ low; hs 6 /40/80; ls 6 /40/80; lim 17 /5.5/ upper switch
uvf 6 2.35/2.45/2.55 VIN falling; uvr 6 2.425/2.55/2.7 VIN rising; enh 6 2.0//; enl 6 //0.8; ss 6 0.5/1.0/2.0; tj 5 //150 {TJROHM}; ja 5 /67.8/ 4-layer board (2s2p), 376.0 on one layer; io 6 0//3; vout 6 0.8// highest: VIN times 0.8''',
 ('f_SW = 1 MHz with FREQ at VIN, 2 MHz with FREQ at ground, set by the on time','p. 1, p. 6 on time','VOUT 1.2 V, VIN 5 V, 240 ns: 1 MHz; 120 ns: 2 MHz.'),divider(.8,21,30,10),'Ta 25 C, VIN 5 V, VEN 5 V',why={'on_time_min_ns':'The sheet gives the on time at VOUT 1.2 V (on_time_1V2_ns) and no least one.'})
rohm('BD9B305QUZ','bd9b305quz','Rev.002','2.7 to 5.5 V input, 3 A synchronous buck, 50/40 mohm switches, 1 MHz, constant on-time control, light-load mode, power good, 2 x 2 mm','BOOT SW PGD FB SS EN VIN GND',
 dict(name='VMMP08LZ2020, exposed pad',body_mm=[2.,2.,.4],loc='body from p. 1 (greatest height), pins from p. 2'),
 f'''vin 6 2.7//5.5; vabs 5 -0.3//7; iq 6 /15/30 no load, not switching; ish 6 /0/10 VEN 0; ref 6 0.591/0.600/0.609 PWM mode; f 1 /1/ *1000; on_time_1V8_ns 6 270/360/450 VOUT 1.8 V, PWM mode; hs 6 /50/100; ls 6 /40/80
lim 19 /4.5/ lower switch; current_limit_high_side_A 19 /6.5/ upper switch; uvf 6 2.350/2.450/2.550 VIN falling; uvr 6 2.425/2.550/2.700 VIN rising; enr 6 0.875/0.920/0.965; enf 6 0.830/0.875/0.920; ss 6 0.6/1.0/1.4 SS open; iss 6 0.6/1.0/1.4
tj 5 //150 {TJROHM}; ja 5 /90.30/ 4-layer board (2s2p), 208.30 on one layer; io 6 0//3.0; vout 6 0.6// highest: VIN times 0.8''',
 ('f_SW = 1 MHz, set by the on time','p. 1, p. 6 on time','VOUT 1.8 V, VIN 5 V, 360 ns: 1 MHz.'),divider(.6,31,20,10),'Ta 25 C, VIN 5 V, VEN 5 V',limit='valley',why={'on_time_min_ns':'The sheet gives the on time at VOUT 1.8 V (on_time_1V8_ns) and no least one.'})
part('BD9G101G-TR','rohm/bd9g101g','ROHM Semiconductor','Rev.010','6 to 42 V input, 0.5 A non-synchronous (external Schottky) buck, 800 mohm switch, 1.5 MHz, current-mode control, internal compensation, SSOP6','BST GND FB EN VCC LX',dict(name='SSOP6',loc='pins from p. 2'),
 f'''vin 5 6//42; vabs 4 //45; sw 4 //45; iq 4 /0.7/1.2 *1000 FB 1.2 V, not switching; ish 4 /0/5 VEN 0; ref 4 0.739/0.750/0.761; f 4 1.3/1.5/1.7 *1000; dmax 4 85//; hs 4 /800/; ton 4 /100/; lim 4 0.85/1.2/
gcs 4 /3/; ss 4 1.2/4.0/; uvf 4 5.1/5.4/5.7 detection; uvh 4 /200/300 *0.001; enh 4 2.0//; enl 4 //0.8; tj 4 //150 {TJROHM}; tsd 4 /175/; io 5 //500 *0.001; vout 5 1.0// highest: VCC times 0.7''',
 ('f_SW = 1.5 MHz fixed','p. 4 switching frequency','1.3 to 1.7 MHz.'),('V_OUT = 0.75 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND','p. 6','R1 3.9 kohm, R2 0.68 kohm: 5.05 V; the sheet gives them for 5 V'),'Ta 25 C, VCC 24 V, VOUT 5 V, EN 3 V',
 printed='BD9G101G',why={'theta_ja_K_W':'The sheet gives the allowable dissipation (0.675 W) and no thermal resistance in the table of ratings.'})
part('BD9G102G-LBTR','rohm/bd9g102g-lb','ROHM Semiconductor','Rev.002','6 to 42 V input, 0.5 A non-synchronous (external Schottky) buck, 800 mohm switch, 1 MHz, current-mode control, internal compensation, SSOP6','BST GND FB EN VCC LX',dict(name='SSOP6',loc='pins from p. 2'),
 f'''vin 5 6//42; vabs 4 -0.3//45; sw 4 -0.3//45; iq 6 /0.5/1.0 *1000 FB 1.2 V, not switching; ish 6 /0/10 EN 0; ref 6 0.735/0.750/0.765; f 6 0.80/1.00/1.20 *1000; hs 6 /800/; ton 6 /80/; lim 6 0.8/1.2/ over-current threshold of the switch; uvf 6 5.0/5.3/5.6 VCC falling
uvh 6 /200/400 *0.001; enr 6 1.7/1.8/1.9 output active; enl 6 //0.5 shut down; tj 4 //150 {TJROHM}; ja 4 /185.4/ 4-layer board (2s2p), 376.5 on one layer; io 5 //500 *0.001; vout 5 0.75// highest: VCC times 0.8; l 5 15// least value''',
 ('f_SW = 1 MHz fixed','p. 6 oscillating frequency','0.80 to 1.20 MHz.'),divider(.75,20,39,6.8),'Ta 25 C, VCC 18 V, VOUT 5 V, EN 3 V',printed='BD9G102G-LB')
rohm('BD9G201EFJ-LB','bd9g201efj-lb','Rev.003','4.5 to 42 V input, 1.5 A non-synchronous (external Schottky) buck, 140 mohm switch, 300 kHz, 250 to 500 kHz by an external clock, current-mode control with external compensation, HTSOP-J8ES','LX GND VC FB SYNC EN BST VCC',
 dict(name='HTSOP-J8ES, exposed pad',loc='pins from p. 2'),
 f'''vin 5 4.5//42 4.65 V to start; vabs 4 //45; sw 4 //45; iq 6 /1.2/2.4 *1000 VFB 1.2 V; ish 6 /0/10 VEN 0; ref 6 0.788/0.800/0.812; f 6 270/300/330 no external clock; sync_range_kHz 5 250//500 external clock; dmax 6 95.0/97.0/99.9; hs 6 /140/; ton 5 //200 note 7
lim 6 2/3/; ss 6 5.6/8.0/10.4; uvf 6 3.65/4.00/4.35 VCC falling; uvh 6 50/200/300 *0.001; enr 6 1.65/1.80/1.95; sync_high_V 6 2.0//5.5; sync_low_V 6 //0.8; tj 4 //150 {TJROHM}; ja 4 /45.2/ 4-layer board (2s2p), 206.4 on one layer
io 5 //1.5; vout 5 0.8// least value; l 5 11// least value''',('f_SW = 300 kHz, or the clock at SYNC, 250 to 500 kHz','p. 6 oscillating frequency, p. 5','270 to 330 kHz without a clock.'),divider(.8,19,43,8.2),'Ta 25 C, VCC 12 V, EN 3 V')


# --- Renesas (Intersil): the maker's own sheets --------------------------------------------------------------------------------------
def renesas(mpn,file,rev,*a,**k):
    part(mpn,'renesas/'+file,'Renesas Electronics',rev,*a,**dict(dict(family=mpn[:-4] if mpn.endswith('RTZ') else mpn[:-3]),**k))
DFN12 = dict(name='DFN 4x3, 12 leads, exposed pad',loc='pins from p. 2')
RFS = ('f_SW = 500 kHz with FS at VCC, or R_FS[kohm] = 108.75*(t - 0.2 us)/1 us with t the period, 300 kHz to 2 MHz','computed: 340 kohm: 300 kHz; 32.4 kohm: 2.01 MHz')
renesas('ISL85415FRZ','isl85415','Rev.5.01','3 to 36 V input, 0.5 A synchronous buck, 450/250 mohm switches, 300 kHz to 2 MHz by a resistor, peak current-mode control, 12-lead DFN','SS SYNC BOOT VIN PHASE PGND EN PG VCC FB COMP FS',dict(DFN12,loc='pins from pp. 4 and 5'),
 """vin 7 3//36; vabs 7 -0.3//42; tja 7 //150; tj 7 -40//125; ja 7 /44/; jc 7 /5.5/; iq 8 /80/ PFM mode, VFB 0.7 V; ish 8 /1.8/2.5; f 8 440/500/560 FS at VCC; clock_340k_kHz 8 240/300/360 340 kohm from FS to ground; clock_32k4_kHz 8 /2000/ 32.4 kohm from FS to ground
toff 8 /150/; ton 8 /90/; gm 8 165/230/295; current_sense_ohm 8 0.54/0.6/0.66; ref 8 0.594/0.600/0.606; uvr 8 /2.75/2.95; uvf 8 2.4/2.6/; iss 8 1.5/2/2.5; ss 8 1.7/2.4/3.1 SS at VCC
lim 9 0.8/0.9/1; current_limit_pfm_A 9 0.26/0.3/0.34; lneg 9 -0.46/-0.40/-0.34; hs 9 /450/600; ls 9 /250/330; tsd 9 /150/; tsdh 9 /20/; enf 9 0.4/1/; enr 9 /1.2/1.4; io 1 //500 *0.001""",
 (RFS[0],'p. 23',RFS[1]),('R3 = R2*0.6 V/(V_OUT - 0.6 V), R2 from VOUT to FB, R3 from FB to GND','p. 21','computed: R2 90.9 kohm, 5 V: 12.4 kohm'),'Ta -40 to 125 C, VIN 3 to 36 V, typical at 25 C, 24 V input unless the sheet names another')
for m,rev,io,lim,ref in (('ISL85418','Rev.6.00','0.8 A','1/1.2/1.4',''),('ISL85410','Rev.8.00','1 A','1.3/1.5/1.7','')):
    renesas(m+'FRZ',m.lower(),rev,f'3 to 40 V input, {io} synchronous buck, 250/90 mohm switches, 300 kHz to 2 MHz by a resistor, peak current-mode control, 12-lead DFN','SS SYNC BOOT VIN PHASE PGND EN PG VCC FB COMP FS',DFN12,
     f"""vin 6 3//40; vabs 6 -0.3//43; sw 6 //44 20 ns; tja 6 //150; tj 6 -40//125; ja 6 /42/; jc 6 /4.5/; iq 6 /80/ PFM mode; ish 6 /2/4; f 6 430/500/570 FS at VCC; clock_340k_kHz 6 240/300/360 340 kohm from FS to ground; clock_32k4_kHz 6 /2000/ 32.4 kohm from FS to ground
toff 6 /150/; ton 6 /90/; gm 6 165/230/295; current_sense_ohm 6 0.46/0.5/0.54; ref 6 0.590/0.599/0.606; uvr 6 /2.75/2.95; uvf 6 2.35/2.6/; iss 7 4.2/5.5/6.5; ss 7 1.5/2.4/3.4 SS at VCC
lim 7 {lim}; current_limit_pfm_A 7 0.34/0.4/0.5; lneg 7 -0.67/-0.6/-0.53; hs 7 /250/350; ls 7 /90/130; tsd 7 /150/; tsdh 7 /20/; enf 7 0.4/1/; enr 7 /1.2/1.4; io 1 //{io[:-2]}""",
     (RFS[0],'p. 16',RFS[1]),('R3 = R2*0.6 V/(V_OUT - 0.6 V), R2 from VOUT to FB, R3 from FB to GND','p. 15','computed: R2 90.9 kohm, 5 V: 12.4 kohm'),'Ta -40 to 125 C, VIN 3 to 40 V, typical at 25 C')
for m,io,lim in (('ISL85412','150 mA','0.36/0.4/0.44'),('ISL85413','300 mA','0.54/0.6/0.66')):
    renesas(m+'FRTZ',m.lower(),'Rev 1.00',f'3.5 to 40 V input, {io} synchronous buck, 900/500 mohm switches, 700 kHz, peak current-mode control, 3 x 3 mm TDFN','MODE BOOT VIN PHASE EN PG VCC FB',dict(name='TDFN 3x3, 8 leads, exposed pad (ground)',loc='pins from p. 2'),
     f"""vin 5 3.5//40; vabs 5 -0.3//43; sw 5 //44 20 ns; tja 5 //150; tj 5 -40//125; ja 5 /47/; jc 5 /4/; iq 5 /50/ PFM mode; ish 5 /1.8/2.5; uvr 5 /3.3/3.46; uvf 5 2.76/3/; f 5 600/700/784; toff 5 /130/; ton 5 /90/; current_sense_ohm 5 0.84/0.93/1.02; ref 5 0.589/0.599/0.606
ss 6 1.5/2.3/3.1; lim 6 {lim}; current_limit_pfm_A 6 0.17/0.22/0.27; lneg 6 -0.33/-0.30/-0.27; hs 6 /900/1300; ls 6 /500/800; tsd 6 /150/; tsdh 6 /20/; enf 6 0.4/1.0/; enr 6 /1.2/1.45; io 1 //{io[:-3]} *0.001""",
     ('f_SW = 700 kHz fixed','p. 5 switching frequency','600 to 784 kHz.'),('R3 = R2*0.6 V/(V_OUT - 0.6 V), R2 from VOUT to FB, R3 from FB to GND','p. 16','computed: R2 90.9 kohm, 5 V: 12.4 kohm'),'Tj -40 to 125 C, VIN 3.5 to 40 V, typical at 25 C')
for m,rev,p,vmax,f,toff,hs,enh,enl,eq,iq in (('ISL85402IRZ','Rev 1.00',6,36,'1950/2200/2450','/210/325','/125/180','2','0.8','p. 17','1.2'),('ISL85403FRZ','Rev.4.00',7,40,'1870/2200/2530','/210/330','/127/140','1.7','1','p. 19','1.3')):
    renesas(m,m[:8].lower(),rev,f'3 to {vmax} V input, 2.5 A buck with an internal upper switch and a driver for an external lower one, or a boost stage ahead of it, 200 kHz to 2.2 MHz, peak current-mode control, 20-lead QFN','EN FS SS FB COMP ILIMIT MODE PGOOD PHASE PHASE EXT_BOOST SYNC LGATE PGND BOOT VIN VIN SGND VCC AUXVCC',
     dict(name='QFN 4x4, 20 leads, thermal pad (not joined to the IC)',loc=f'pins from p. {p-4 if p==6 else 5}'),
     f"""vin {p} 3.05//{vmax}; vabs {p} -0.3//44; sw {p} -0.3//44; tj {p} -40//125; ja {p} /40/; {'jc 7 /3.5/; ' if vmax==40 else 'ish 6 /1.8/3; '}{'ish 7 /2.8/4.5; ' if vmax==40 else ''}iq {p} /300/ PFM mode, no load; quiescent_pwm_uA {p} /{iq}/ *1000 forced PWM, no load; vcc_V {p} 4.2/4.5/4.8; uvr {p+1} 2.82/2.9/3.05 VCC rising; uvf {p+1} /2.6/2.8 VCC falling; enh {p+1} {enh}//; enl {p+1} //{enl}
f {p+1} 450/500/550 FS at VCC, open or at ground; clock_665k_kHz {p+1} 160/200/240 665 kohm from FS to ground; clock_51k1_kHz {p+1} {f} 51.1 kohm from FS to ground; ton {p+1} /130/225; toff {p+1} {toff}; ref {p+1} /0.8/ accuracy 1 percent; iss {p+1} 3/5/7
hs {p+2} {hs}; lim {p+2} 3/3.6/4.2 ILIMIT at VCC, open or at ground; hiccup_limit_pct {p+2} /115/ of the cycle-by-cycle limit; ea_out_V {p+1} /3.6/ highest COMP voltage; io 1 //2.5""",
     ('f_SW = 500 kHz with FS at VCC, open or at ground; a resistor from FS to ground sets 200 kHz to 2.2 MHz by the curve',f'p. {17 if vmax==40 else 7}','665 kohm: 200 kHz; 51.1 kohm: 2200 kHz.'),divider(.8,eq[3:],52.5,10,'R1 (R_UP) from VOUT to FB, R2 (R_LOW) from FB to GND'),'Ta -40 to 105 C, VIN 12 V, typical at 25 C')
renesas('ISL85033IRTZ','isl85033','Rev.8.02','4.5 to 28 V input, dual 3 A non-synchronous (external Schottky) buck, 75 mohm switches, 300 kHz to 2 MHz, peak current-mode control, 28-lead TQFN',
 'COMP1 FB1 SS1 PGND1 BOOT1 PHASE1 PHASE1 VIN1 VIN1 EN1 VCC EN2 VIN2 VIN2 PHASE2 PHASE2 BOOT2 PGND2 SS2 FB2 COMP2 PGOOD2 SYNCOUT SYNCIN SGND NC FS PGOOD1',dict(name='TQFN 4x4, 28 leads, exposed pad (signal ground)',loc='pins from pp. 3 and 4'),
 """vin 8 4.5//28; vabs 8 -0.3//30; sw 8 -0.3//33; tja 8 //150; tj 18 //125 for continuous operation, the ratings allow 150 C; ja 8 /38/; jc 8 /3/; iq 8 /1.2/2.2 *1000; ish 8 /20/45; uvr 8 /3.9/4.4; uvf 8 3.2/3.7/; f 8 420/500/580 FS at VCC
clock_383k_kHz 8 /300/ 383 kohm from FS to ground; clock_40k2_kHz 8 /2000/ 40.2 kohm from FS to ground; toff 8 /130/; ton 18 /150/; gm 8 125/205/285; current_sense_ohm 8 0.18/0.21/0.24; ref 8 0.792/0.8/0.808; ss 8 1.5/2.5/3.5; iss 8 1.4/2/2.6
lim 9 4.1/5.1/6.1; hs 9 /75/150; tsd 9 /150/; tsdh 9 /20/; enh 9 2//; enl 9 //0.8; io 1 //3 each channel""",
 ('f_SW = 500 kHz with FS at VCC; a resistor from FS to ground sets 300 kHz to 2 MHz','p. 8 nominal switching frequency, p. 18','383 kohm: 300 kHz; 40.2 kohm: 2000 kHz.'),
 ('R2 = (V_OUT - 0.8 V)*R3/0.8 V, R2 from VOUT to FB, R3 from FB to GND','p. 16','computed: 3.3 V, R3 10 kohm: R2 31.3 kohm'),'Ta -40 to 85 C, VIN 4.5 to 28 V, typical at 25 C')
for m,file,p,rev,io,lims,tr,ish,f1,f2 in (('ISL8016IRAJZ','isl8016',7,'Rev 1.00',6,('7.7/9.5/11.5','5.5/6.5/8.0','3/4.0/5'),'0.117/0.138/0.16','5/7','450/525/600','3300/3900/4500'),('ISL8018IRAJZ','isl8018',6,'Rev 0.00',8,('9.7/12.8/15.8','6.7/8.8/10.9','4/5.6/7.2'),'/0.11/','5/9.5','440/520/600','3200/3700/4200')):
    renesas(m,file,rev,f'2.7 to 5.5 V input, {io} A synchronous buck, 31/19 mohm switches, 500 kHz to 4 MHz, peak current-mode control with a limit in three steps, output margining, 20-lead QFN','PGND PHASE PHASE PHASE VIN VIN VIN PG SYNCOUT SYNCIN EN FS VSET ISET SS COMP VFB SGND PGND PGND',
     dict(name='QFN 3x4, 20 leads, exposed pad (signal ground)',loc='pins from p. 3'),
     f"""vin 1 2.7//5.5; vabs {p} -0.3//5.8 7 V for 20 ms; tj {p} -55//125; ja {p} /42/; jc {p} /5/; uvr {p} /2.5/2.7; uvf {p} 2.2/2.4/; iq {p} /70/ PFM mode, no load; ish {p} /{ish}; ref {p} 0.594/0.600/0.606 VSET open; reference_margin_high_V {p} 0.651/0.660/0.669 VSET at VIN
reference_margin_low_V {p} 0.531/0.540/0.549 VSET at ground; ss {p} /1/ SS at ground; iss {p} 1.4/1.8/2.2; lim {p+1} {lims[0]} ISET open; current_limit_mid_A {p+1} {lims[1]} ISET at VIN; current_limit_low_A {p+1} {lims[2]} ISET at ground; lneg {p+1} -4.25/-3/-1.75
current_sense_ohm {p+1} {tr}; hs {p+1} /31/45 VIN 5 V; ls {p+1} /19/35 VIN 5 V; ton {p+1} //140; f {p+1} 800/1000/1200 FS at VIN; clock_402k_kHz {p+1} {f1} 402 kohm from FS to ground; clock_42k4_kHz {p+1} {f2} 42.4 kohm from FS to ground; tsd {p+2} /150/; io 1 //{io}""",
     ('f_SW = 1 MHz with FS at VIN, or R_T[kohm] = 220000/f_OSC[kHz] - 14, 500 kHz to 4 MHz',f'p. {p+9}','computed: 402 kohm: 529 kHz; 42.4 kohm: 3.90 MHz'),
     ('V_OUT = 0.6 V*(1 + R2/R3), R2 from VOUT to VFB, R3 from VFB to GND',f'p. {p+11}','VSET shifts it by 10 percent up or down.'),'VIN 2.7 to 5.5 V, Ta -40 to 85 C, typical at 25 C, 3.6 V input',family=file.upper())
for m,rev,io,lp,tr in (('ISL85009FRZ','Rev.3.00',9,5,'12.5/15/16.5 21 17/8.5'),('ISL85014FRZ','Rev.3.00',14,6,'17.5/20/21.5 23 15/6.5')):
    lim,low,ron = tr.split(); hs,ls = ron.split('/')
    renesas(m,m[:8].lower(),rev,f'3.8 to 18 V input, {io} A synchronous buck, {hs}/{ls} mohm switches, 300 or 600 kHz, peak current-mode control, 15-lead 3.5 x 3.5 mm TQFN','SYNC MODE FREQ PG VDD BOOT GND PHASE PVIN FB COMP DNC DNC EN VIN',dict(name='TQFN 3.5x3.5, 15 leads',loc=f'pins from p. {lp-1}'),
     f"""vin {lp} 3.8//18 PVIN, with VIN joined to an outside supply of 4.5 V or more; vin_logic_V {lp} 4.5//18 VIN pin; vabs {lp} -0.3//22; tj {lp} -55//150 ratings, the characteristics hold to 125 C; ja {lp} /33/; jc {lp} /1.2/; iq {lp} /3/5 *1000 EN 2 V, FB 0.64 V; ish {lp} /8/13; uvr {lp} //4.49 VIN pin; uvf {lp} 3.4// VIN pin
enr {lp} 0.5/0.6/0.7; f {lp} 540/600/660 FREQ open; clock_low_kHz {lp} 250/280/310 FREQ at ground; ton {lp} /90/150; toff {lp} /140/170; sync_range_kHz {lp} 100//1000; ref {lp+1} 0.5895/0.6{'00' if io==14 else ''}/0.6105; current_sense_ohm {lp+1} 0.05{'0' if io==14 else ''}/0.055/0.063; ss {lp+1} 1.9/3{'.0' if io==14 else ''}/4.7
lim {lp+1} {lim} upper switch; current_limit_low_side_A {lp+1} /{low}/ lower switch; lneg {lp+1} -10.8/-7.5/-5.5; tsd {lp+1} /160/; tsdh {lp+1} /10/; hs {lp+1} /{hs}/ 900 mA; ls {lp+1} /{ls}/ 900 mA; io 1 //{io}""",
     ('f_SW = 600 kHz with FREQ open, 280 kHz with FREQ at ground, or the clock at SYNC',f'p. {lp} nominal switching frequency','The text rounds the lower one to 300 kHz.'),
     ('R2 = R1*0.6 V/(V_OUT - 0.6 V), R1 from VOUT to FB, R2 from FB to GND',f'p. {13 if io==9 else 14}','computed: 1.8 V, R1 100 kohm: R2 50 kohm'),'Tj -40 to 125 C, VIN 4.5 to 18 V, typical at 25 C',family=m[:8])
renesas('ISL8002BIRZ','isl8002b','Rev 3.00','2.7 to 5.5 V input, 2 A synchronous buck, 117/86 mohm switches, 2 MHz, peak current-mode control, 2 x 2 mm TDFN','VIN EN MODE PG SS/TR FB PGND PHASE',dict(name='TDFN 2x2, 8 leads, exposed pad (ground)',loc='pins from p. 4'),
 """vin 6 2.7//5.5; vabs 6 -0.3//6 7 V for 20 ms; tja 6 -55//125; tj 6 -40//125; ja 6 /71/; jc 6 /7/; uvr 6 /2.5/2.7; uvf 6 2.2/2.4/; iq 6 /35/60 PFM mode, no load; ish 6 /20/30; ref 6 0.595/0.600/0.605 Tj -40 to 85 C; ss 6 /1/ SS/TR at VIN; lim 6 2.7/3.2/3.7; lneg 6 -2.37/-1.8/-1; tsd 6 /150/; tsdh 6 /25/
current_sense_ohm 7 0.24/0.3/0.40; hs 7 /117/ VIN 5 V; ls 7 /86/ VIN 5 V; f 7 1700/2000/2300; enl 7 //1; enh 7 1.4//; ton 16 /90/ the on time needs to be greater; io 3 //2""",
 ('f_SW = 2 MHz fixed','p. 7 nominal switching frequency','1700 to 2300 kHz.'),('R1 = R2*(V_O/V_FB - 1), V_FB 0.6 V, R1 from VOUT to FB, R2 from FB to GND','p. 19','computed: 1.8 V, R2 100 kohm: R1 200 kohm'),'Tj -40 to 125 C, VIN 2.7 to 5.5 V, typical at 25 C',family='ISL8002B (FRZ: to 125 C ambient)')
for m,p,rev,io,lim,tr,iqs,uv,tsd in (('ISL8013AIRZ',5,'Rev 2.01',3,'4.0/4.8/5.9','0.213/0.25/0.287','/30/45','/2.6/2.8',None),('ISL8014AIRZ',4,'Rev 2.00',4,'4.9/6.0/7.1','0.17/0.20/0.23','/30/45','/2.6/2.8',140)):
    renesas(m,m[:8].lower(),rev,f'2.8 to 5.5 V input, {io} A synchronous buck, 50/50 mohm switches, 1 MHz, peak current-mode control, 16-lead QFN','VIN VIN VDD SYNCH EN NC PG VFB SGND SGND PGND PGND LX LX LX NC',dict(name='QFN 4x4, 16 leads, exposed pad',loc=f'pins from p. {p-2}'),
     f"""vin {p} 2.8//5.5; vabs {p} -0.3//6 7 V for 20 ms; tj {p} -55//125; ja {p} /39/; jc {p} /3/; uvr {p} {uv}; uvf {p} 2.15/2.35/; iq {p} {iqs} no load, not switching; ish {p} /0.1/2; ref {p} 0.790/0.8/0.810; lim {p} {lim}; current_sense_ohm {p} {tr}; hs {p} /50/75 VIN 5 V
ls {p+1} /50/75 VIN 5 V; f {p+1} 0.80/{'1.00' if p==5 else '1.0'}/1.20 *1000; ton {p+1} //140; enl {p+1} //0.4; enh {p+1} 1.4//; io 1 //{io}"""+(f'; tsd {p+1} /{tsd}/' if tsd else ''),
     ('f_SW = 1 MHz fixed, or the clock at SYNCH',f'p. {p+1} PWM switching frequency','0.80 to 1.20 MHz.'),('V_OUT = 0.8 V*(1 + R2/R3), R2 from VOUT to VFB, R3 from VFB to GND',f'p. {15 if p==5 else 14}','computed: R2 124 kohm, R3 100 kohm: 1.792 V'),'VIN 2.8 to 5.5 V, Ta -40 to 85 C, typical at 25 C, 3.6 V input',family=m[:8])
BB = 'LX2 LX2 PGND LX1 LX1 PVIN PVIN PVIN PVIN VIN EN MODE SGND SGND FB NC VOUT VOUT VOUT VOUT'
for m,rev,pins,body,ja,jc,vfb,f,hs,ls,lim,iq,ish,uv,tsd,io_v,eq in (
  ('ISL91107IRTAZ','Rev 0.00','LX2 LX2 PGND PGND LX1 LX1 PVIN PVIN PVIN PVIN NC VIN EN MODE SGND FB VOUT VOUT VOUT VOUT','TQFN 3x4',41,'5.5','0.788/0.8/0.812','2.25/2.5/2.75',55,47,'3.8/4.1/4.8','45/60','0.05/0.6','/1.75/1.795 1.60/1.71/',150,'PVIN 2.8 V, VOUT 3.3 V','p. 10'),
  ('ISL91110IRAZ','Rev 0.00',BB,'TQFN 4x4',39,'4','0.783/0.80/0.813','2.1/2.50/2.9',47,40,'4.9/5.4/5.9','35/60','0.05/1.0','/1.725/1.775 1.550/1.650/',155,'PVIN 2.5 V, VOUT 3.3 V','p. 10'),
  ('ISL91127IRAZ','Rev 1.01',BB,'QFN 4x4',40,'5','0.783/0.800/0.813','2.1/2.5/2.9',32,37,'3.7/4.5/5','30/55','0.05/1.00','/1.725/1.795 1.55/1.65/',155,'PVIN 2.5 V, VOUT 3.3 V','p. 10')):
    fp = 5 if m=='ISL91127IRAZ' else 4
    renesas(m,{'ISL91107IRTAZ':'isl91107ir','ISL91110IRAZ':'isl91110ir','ISL91127IRAZ':'isl91127ir'}[m],rev,f'1.8 to 5.5 V input, 2 A synchronous buck-boost with four switches, {hs} mohm P-channel and {ls} mohm N-channel, 2.5 MHz, light-load mode, 20-lead {body[:-4]}',pins,dict(name=body+', 20 leads, thermal pad (ground)',loc='pins from p. 3'),
     f"""vin 4 1.8//5.5; vabs 4 -0.3//6.5; sw 4 -0.3//6.5; tj 4 //125 maximum junction temperature; ja 4 /{ja}/; jc 4 /{jc}/; uvr 4 {uv.split()[0]}; uvf 4 {uv.split()[1]}; iq 4 /{iq} PFM mode, no load; ish 4 /{ish}; ref 4 {vfb}; f {fp} {f} *1000; ton {fp} /80/
switch_p_mohm 5 /{hs}/ VIN 3.6 V; switch_n_mohm 5 /{ls}/ VIN 3.6 V; lim 5 {lim} P-channel switch at the input; tsd 5 /{tsd}/; tsdh 5 /30/; enh 5 1.4//; enl 5 //0.4; io 1 //2 {io_v}""",
     ('f_SW = 2.5 MHz fixed',f'p. {fp} oscillator frequency',f.split('/')[0]+' to '+f.split('/')[2]+' MHz.'),('V_OUT = 0.8 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND',eq,'computed: R1 187 kohm, R2 60.4 kohm: 3.277 V'),
     'Ta -40 to 85 C, VIN 1.8 to 5.5 V, typical at 25 C, 3.6 V input, 3.3 V output, 1 uH',family=m[:10]+(' (IRTNZ: 3.3 V output)' if m=='ISL91107IRTAZ' else ' (IRNZ: 3.3 V output)'))
renesas('ISL9120IIAZ','isl9120','Rev.3.00','1.8 to 5.5 V input, 0.8 A synchronous buck-boost with four switches, 50/50 mohm, adaptive current limit in place of a clock, bypass mode, 1.41 x 1.41 mm ball package',
 {'A1':'LX1','A2':'VIN','A3':'BYP','B1':'PGND','B2':'EN','B3':'GND','C1':'LX2','C2':'VOUT','C3':'FB'},dict(name='WLCSP 1.41x1.41, 9 balls',loc='pins from p. 2'),
 """vin 4 1.8//5.5; vabs 4 -0.3//6.5; sw 4 -0.3//6.5; tj 4 //125 maximum junction temperature; ja 4 /95/; theta_jb_K_W 4 /27/ junction to the board; uvr 4 /1.725/1.790; uvf 4 1.550/1.650/; iq 4 /41/55 VOUT 3.7 V; ish 4 /0.005/1; vout 4 1.00//5.20; ref 4 /0.80/
switch_p_mohm 5 /50/; switch_n_mohm 5 /50/; lim 5 /2/ highest of 32 levels from 0.35 A up; ss 5 /1/ from EN to the output voltage; tsd 5 /150/; tsdh 5 /35/; enh 5 1.4//; enl 5 //0.4; io 1 //800 *0.001 VIN 2.5 V, VOUT 3.3 V""",
 None,('V_OUT = 0.8 V*(1 + R1/R2), R1 from VOUT to FB, R2 from FB to GND','p. 10','The sheet proposes R1 187 kohm.'),'Ta -40 to 85 C, VIN 1.8 to 5.5 V, typical at 25 C, 3.6 V input, 3.3 V output',
 why={'clock_kHz':'The part has no clock: it sends pulses up to a current level that follows the load (p. 9).','equations.clock_setting':'The part has no clock: it sends pulses up to a current level that follows the load (p. 9).','on_time_min_ns':'Not in the data sheet.'},family='ISL9120 (IINZ: 3.3 V output)')
renesas('ISL9113ERAZ','isl9113','Rev 3.00','0.8 to 4.7 V input, synchronous boost with a 1.3 A switch, 200/350 mohm, 1.8 MHz, peak current-mode control, adjustable 3 to 5.2 V output, 2 x 2 mm DFN','PGND VOUT NC FB EN AGND VBAT SW',dict(name='DFN 2x2, 8 leads',loc='pins from p. 4'),
 """vin 6 0.8//4.7 after start-up, 3.0 V to start at 50 ohm load; vabs 6 -0.3//6.5; sw 6 -0.5//6.5; tj 6 -20//125; ja 6 /80/; jc 6 /15/; uvf 6 0.68/0.70/0.76 lockout; ref 6 784/800/816 *0.001; vout 6 3.0//5.2 VBAT 2.8 V; iq 6 /20/45 from VOUT, no load; ish 6 /0.5/2
switch_n_mohm 6 /0.20/ *1000; switch_p_mohm 6 /0.35/ *1000; lim 6 1.1/1.3/1.5 N-channel switch; dmax 6 85/87.5/; f 6 1.5/1.8/2.0 *1000 DFN version; tss 6 /0.2/1 *1000; io 1 //500 *0.001 VBAT 3.0 V, VOUT 5 V""",
 ('f_SW = 1.8 MHz fixed','p. 6 PWM switching frequency','1.5 to 2.0 MHz in the DFN version.'),('V_OUT = V_FB*(1 + R1/R2), V_FB 0.8 V, R1 from VOUT to FB, R2 from FB to GND','p. 9','computed: R1 523 kohm, R2 100 kohm: 4.98 V'),'Ta -20 to 85 C, VBAT 3.0 V, VOUT 5 V, typical at 25 C',gaps='on_time_min_ns',family='ISL9113 (ER7Z: 5 V output; EIAZ and EI9Z in a ball package)')
for m,file,rev,vabs,ref,iq,lim,limc,uv,uvh,iss in (('ISL97516IUZ','isl97516','Rev 6.00','6.5','1.272/1.294/1.309','3/4','1.7/2.0/','','2.1/2.2/2.3',100,'4/6/8'),('ISL97519AIUZ','isl97519a','Rev 3.00','6','1.228/1.24/1.252','3/4.5','1.5/2.0/',' VDD above 2.8 V','1.95/2.1/2.25',140,'2/3/4')):
    renesas(m,file,rev,'2.3 to 5.5 V input, non-synchronous boost with a 2 A, 200 mohm switch, 620 kHz or 1.25 MHz by a pin, current-mode control with external compensation, 8-lead MSOP','COMP FB EN GND LX VDD FSEL SS',dict(name='MSOP, 8 leads',loc='pins from p. 2'),
     f"""vin 3 2.3//5.5; vabs 3 //{vabs}; sw 3 //27; tj 3 //135 operating junction temperature; ish 3 /1/5; iq 3 /0.7/ *1000 FB 1.3 V, not switching; quiescent_switching_uA 3 /{iq} *1000 FB 1.0 V, switching; ref 3 {ref}; lim 3 {lim} peak input current{limc}; dmax 3 85/92/ 600 kHz setting
f 3 1000/1250/1500 FSEL at VDD; clock_low_kHz 3 500/620/740 FSEL at ground; swr 3 /0.2/ *1000 VDD 2.7 V, 1 A; enl 3 //0.5; enh 3 1.5//; gm 3 70/130/150; uvr 3 {uv}; uvh 3 /{uvh}/ *0.001; iss 3 {iss}; tsd 3 /150/""",
     ('f_SW = 1250 kHz with FSEL at VDD, 620 kHz with FSEL at ground','p. 3 switching frequency accuracy','1000 to 1500 kHz, 500 to 740 kHz.'),(f'V_OUT = V_FB*(1 + R1/R2), V_FB {ref.split("/")[1]} V, R1 from VOUT to FB, R2 from FB to GND','p. 6',f'computed: R1 85.2 kohm, R2 10 kohm: {float(ref.split("/")[1])*9.52:.2f} V'),
     'VIN 3.3 V, VOUT 12 V, Ta -40 to 85 C, typical at 25 C',gaps='on_time_min_ns theta_ja_K_W',family=file.upper())
renesas('ISL97656IRTZ','isl97656','Rev 6.00','2.2 to 6 V input, non-synchronous boost with a 4 A, 120 mohm switch, 640 kHz or 1.22 MHz by a pin, current-mode control with external compensation, 10-lead TDFN','COMP FB EN GND GND LX LX VIN FREQ SS',dict(name='TDFN 3x3, 10 leads, exposed pad',loc='pins from p. 1'),
 """vin 2 2.2//6.0; vabs 2 //6.5; sw 2 //26; tj 2 //135 maximum continuous junction temperature; ja 2 /53/; jc 2 /3/; ish 2 /0.1/5; iq 2 /0.7/ *1000 FB 1.3 V, not switching; quiescent_switching_uA 2 /3/5 *1000 FB 1.0 V; ref 2 1.22/1.24/1.26; lim 2 3.8/4.0/5.1 peak input current; dmax 2 85/92/ 640 kHz setting
f 2 1000/1220/1500 FREQ at VIN; clock_low_kHz 2 500/640/740 FREQ at ground; swr 2 /0.12/ *1000 VIN 2.7 V, 1 A; enl 2 //0.5; enh 2 1.5//; gm 2 70/130/250; uvr 2 2.00/2.10/2.20; uvh 2 /50/ *0.001; iss 2 2.5/4.5/7.5; tsd 2 /150/""",
 ('f_SW = 1220 kHz with FREQ at VIN, 640 kHz with FREQ at ground','p. 2 switching frequency accuracy','1000 to 1500 kHz, 500 to 740 kHz.'),divider(1.24,6,85.5,10),'VIN 3 V, VOUT 12 V, Ta -40 to 85 C, typical at 25 C',gaps='on_time_min_ns',family='ISL97656')
for ov,typ,iled in (('14','14//',70),('18','18//',50),('26','26//28',30)):
    renesas(f'ISL97634IRT{ov}Z-T','isl97634','Rev 4.00',f'2.4 to 5.5 V input, LED-driver boost with internal Schottky diode and a 470 mA, 900 mohm switch, 1.45 MHz, 95 mV feedback, {ov} V overvoltage protection, 2 x 3 mm TDFN','GND VIN PWM/EN NC FB FBSW VOUT LX',dict(name='TDFN 2x3, 8 leads, pad',loc='pins from p. 3'),
     f"""vin 4 2.4//5.5; vabs 4 -0.3//6; sw 4 -0.3//28; tj 4 //125 maximum junction temperature; ja 4 /77/; jc 4 /12/; iq 4 /0.8/1.5 *1000 enabled, not switching; ish 4 //1; f 4 1,300/1,450/1,600; dmax 4 90/95/; lim 4 400/470/ *0.001 LX current; swr 4 /900/ 100 mA; ref 4 90/95/100 *0.001; fbsw_ohm 4 /10/
rectifier_vf_V 4 /600/850 *0.001 100 mA; ovp_V 4 {typ}; enl 4 //0.6; enh 4 1.5//; pwm_on_min_us 4 /1.5/; led_current_max_mA 8 //{iled} table 1""",
     ('f_SW = 1.45 MHz fixed','p. 4 switching frequency','1.3 to 1.6 MHz.'),('I_LED = V_FB/R_SET, V_FB 95 mV','p. 6','computed: 4.75 ohm: 20 mA'),'VIN 3 V, Ta -40 to 85 C, typical at 25 C',gaps='on_time_min_ns',family='ISL97634 (14, 18 and 26 V protection)')
renesas('ISL97631IHTZ-T7','isl97631','Rev 1.00','2.7 to 5.5 V input, LED-driver boost with internal Schottky diode and a 350 mA, 750 mohm switch, 1.35 MHz, 100 mV feedback, 6-lead TSOT','VOUT GND LX ENAB FB VIN',dict(name='TSOT, 6 leads',loc='pins from p. 1'),
 """vin_min_V 2 2.7// VOUT 16 V, 20 mA; vin 2 //5.5 VOUT 25 V, 20 mA; vabs 2 -0.3//6; sw 2 -0.3//27; tj 2 //150 maximum junction temperature, the only junction limit printed; ja 2 /190/; ref 2 80/100/120 *0.001; iq 2 /0.6/1.0 *1000 enabled, not switching; ish 2 //1; f 2 0.8/1.35/1.8 *1000; dmax 2 85/90/ 25 C
lim 2 280/350/ *0.001 25 C, 250 mA least over temperature; swr 2 /750/ 100 mA; vf 2 /0.75/0.9 100 mA; enh 2 2.5//; enl 2 //0.6""",
 ('f_SW = 1.35 MHz fixed','p. 2 switching frequency','0.8 to 1.8 MHz.'),('I_LED = V_FB/R_SET, V_FB 100 mV','p. 4','computed: 4.75 ohm: 21 mA'),'VIN 3 V, Ta -40 to 85 C, typical at 25 C',gaps='on_time_min_ns',printed='ISL97631IHTZ-T7',family='ISL97631')


# --- Alpha & Omega Semiconductor: the maker's own sheets ------------------------------------------------------------------------------
AOST = 'absolute maximum, the only junction limit printed'
def aos(mpn,rev,pins,package,rows,volts,ref,eq,why=None,gaps='',clock=None,f=None,**k):
    """`f`: (page, 'min/typ/max' in kHz); `eq`: page and the two resistors of the example in kohm."""
    part(mpn,'aos/'+mpn,'Alpha & Omega Semiconductor',rev,k.pop('summary'),pins,package,rows,clock or (f'f_SW = {f[1].split("/")[1]} kHz fixed',f'p. {f[0]} frequency',f[1].split('/')[0]+' to '+f[1].split('/')[2]+' kHz.'),
         divider(ref,*eq) if isinstance(eq,tuple) and len(eq)==3 and not isinstance(eq[0],str) else eq,volts,gaps,why,**dict(dict(printed=mpn[:7]),**k))
SO8 = lambda p: dict(name='SO-8',loc=f'pins from p. {p}')
EP8 = lambda what: dict(name=f'SO-8 with exposed pad ({what})',loc='pins from p. 2')
DFN8 = lambda what: dict(name=f'DFN, 8 leads, exposed pad ({what})',loc='pins from p. 2')
DUTY = {'on_time_min_ns':'The sheet limits the duty ratio (duty_min_pct) and gives no time.'}
NONSYNC = 'non-synchronous (external Schottky) buck'
aos('AOZ1281DI','Rev. 1.0','LX VIN VIN EN FB GND GND BST',DFN8('may be joined to ground'),
 f"""vin 3 3.0//26; vabs 3 //30; vout 3 0.8// highest: 0.85 times VIN; ja 3 /55/; tj 3 //150 {AOST}; uvr 3 //2.9; uvf 3 2.3//; uvh 3 /200/ *0.001; iq 3 /1/1.5 *1000 VFB 1 V; ish 3 //8; ref 3 784/800/816 *0.001; enl 3 //0.4; enh 3 1.2//; f 3 1.2/1.5/1.8 *1000; dmax 3 /87/; ton 3 /100/; lim 3 2.2/2.6/; tss 3 /400/
hs 3 /240/ VIN 12 V; switch_high_side_3V3_mohm 3 /380/ VIN 3.3 V; tsd 3 /150/; io 1 //1.8""",'Ta 25 C, VIN 12 V; the limits printed in bold hold from -40 to 85 C',.8,(7,49.9,9.53),f=(3,'1200/1500/1800'),
 summary='3 to 26 V input, 1.8 A '+NONSYNC+', 240 mohm switch, 1.5 MHz, current-mode control, 2 x 2 mm DFN',notes=['The text on p. 7 sets the current limit at 2 A, the table gives 2.2 A least and 2.6 A typical.'])
aos('AOZ1282CI-1','Rev. 2.1','BST GND FB EN VIN LX',dict(name='SOT23-6L',loc='pins from p. 2'),
 f"""vin 3 4.5//36; vabs 3 //40; vout 3 0.8// highest: 0.85 times VIN; ja 3 /220/; tj 3 //150 {AOST}; uvr 3 //2.9; uvf 3 2.3//; uvh 3 /260/ *0.001; iq 3 /1/1.5 *1000 FB 1 V; ish 3 //8; ref 3 784/800/816 *0.001; enl 3 //0.4; enh 3 1.2//; f 3 800/1000/1200; dmax 3 /87/ 120 mA; ton 3 /150/; lim 3 0.75/0.95/
ss 3 /0.6/; hs 3 /420/; tsd 3 /150/""",'Ta 25 C, VIN 12 V; the limits printed in bold hold from -40 to 85 C',.8,(7,49.9,9.53),f=(3,'800/1000/1200'),summary='4.5 to 36 V input '+NONSYNC+', 420 mohm switch, 1 MHz, 0.95 A current limit, current-mode control, SOT23-6L')
aos('AOZ1282DI','Rev. 2.2','LX VIN VIN EN FB GND GND BST',DFN8('may be joined to ground'),
 f"""vin 3 4.5//36; vabs 3 //40; vout 3 0.8// highest: 0.85 times VIN; ja 3 /55/; tj 3 //150 {AOST}; uvr 3 //2.9; uvf 3 2.3//; uvh 3 /260/ *0.001; iq 3 /1/1.5 *1000 FB 1 V; ish 3 //8; ref 3 784/800/816 *0.001; enl 3 //0.4; enh 3 1.2//; f 3 360/450/540; dmax 3 /87/; ton 3 /150/; lim 3 1.5/1.9/
ss 3 /1.5/; hs 3 /420/; tsd 3 /150/; io 1 //1.2""",'Ta 25 C, VIN 12 V; the limits printed in bold hold from -40 to 85 C',.8,(7,49.9,9.53),f=(3,'360/450/540'),summary='4.5 to 36 V input, 1.2 A '+NONSYNC+', 420 mohm switch, 450 kHz, current-mode control, 2 x 2 mm DFN')
for m,rev,io,lim,vin,vabs,ss in (('AOZ1210AI','Rev. 1.7',2,'2.5//5.0','27','30','4'),('AOZ1212AI','Rev. 1.7',3,'4.0//6.0','27','30','6'),('AOZ1240AI','Rev. 1.3',2,'2.5//4.5','32','34','4')):
    aos(m,rev,'LX BST GND FB COMP EN VIN VBIAS',SO8(2),
     f"""vin 4 4.5//{vin}; vabs 3 //{vabs}; ja 3 /105/; tj 3 //150 {AOST}; vout 3 0.8// highest: {'VIN' if m=='AOZ1240AI' else '0.85 times VIN'}; uvr 4 /4.3/; uvf 4 /4.1/; iq 4 /2/3 *1000 VFB 1.2 V; ish 4 /3/20; ref 4 0.782/0.8/0.818; enl 4 //0.6; enh 4 2.5//; f 4 315/370/425; dmax 4 85//; dmin 4 //6; gm 4 /200/; lim 4 {lim}
ss 4 /{ss}/; hs 4 /70/100; tsd 4 /145/; io 1 //{io}""",f'Ta 25 C, VIN 12 V{"" if m=="AOZ1240AI" else ", VOUT 3.3 V"}; the limits printed in bold hold from -40 to 85 C',.8,(7,31.6,10),DUTY,f=(4,'315/370/425'),summary=f'4.5 to {vin} V input, {io} A '+NONSYNC+', 70 mohm switch, 370 kHz, peak current-mode control with external compensation, SO-8')
for m,rev,io,pg,lim,hs,hs5,vhys in (('AOZ1015AI','Rev. 1.4',1.5,4,'2//3.6','97/130','166/200','100'),('AOZ1016AI','Rev. 1.7',2,4,'2.5//3.6','97/130','166/200','160'),('AOZ1017AI','Rev. 1.2',3,5,'4//5','40/50','65/85','100')):
    q = pg-1
    aos(m,rev,'VIN PGND AGND FB COMP EN LX LX' if m=='AOZ1017AI' else 'PGND VIN AGND FB COMP EN LX LX',SO8(2),
     f"""vin 4 4.5//16; vabs {'4' if pg==5 else '3'} //18; ja {'4' if pg==5 else '3'} /87/; tj {'4' if pg==5 else '3'} //150 {AOST}; vout {'4' if pg==5 else '3'} 0.8// highest: VIN; uvr PG /4.00/; uvf PG /3.70/; iq PG /2/3 *1000 VFB 1.2 V; ish PG /1/10; ref PG 0.782/0.8/0.818; enl PG //0.6; enh PG 2.0//; f PG 400/500/600; dmax PG 100//; dmin PG //6; gm PG /200/
lim PG {lim}; ss PG /2.2/; hs PG /{hs} VIN 12 V; switch_high_side_5V_mohm PG /{hs5} VIN 5 V; tsd PG /150/; io 1 //{io}""".replace('PG',str(4)),'Ta 25 C, VIN 12 V, VOUT 3.3 V; the limits printed in bold hold from -40 to 85 C',.8,(7,31.6,10),DUTY,f=(4,'400/500/600'),
     summary=f'4.5 to 16 V input, {io} A '+NONSYNC+f', {hs.split("/")[0]} mohm P-channel switch, 500 kHz, peak current-mode control with external compensation, SO-8')
aos('AOZ1031AI','Rev. 1.6','PGND VIN AGND FB COMP EN LX LX',SO8(2),
 f"""vin 4 4.5//18; vabs 3 //20; ja 3 /87/; jc 3 /30/; tj 3 //150 {AOST}; vout 3 0.8// highest: VIN; uvr 4 /4.1/; uvf 4 /3.7/; iq 4 /1.6/2.5 *1000 VFB 1.2 V; ish 4 /1/10; ref 4 0.788/0.8/0.812; enl 4 //0.6; enh 4 2//; f 4 500/600/700; dmax 4 100//; dmin 4 //9; gm 4 /200/; lim 4 4.0//5.0; ss 4 /2.2/; hs 4 /80/100 VIN 12 V; ls 4 /30/36 VIN 12 V; tsd 4 /150/; io 1 //3""",
 'Ta 25 C, VIN 12 V, VOUT 3.3 V',.8,(7,31.6,10),DUTY,f=(4,'500/600/700'),summary='4.5 to 18 V input, 3 A synchronous buck, 80/30 mohm switches, 600 kHz, peak current-mode control with external compensation, SO-8')
for m,rev,io,pins,lim,hs,ls,vh,ss,dm,ton,extra in (
  ('AOZ1036PI','Rev. 1.1',5,'PGND VIN AGND FB COMP EN NC NC','5.8/6.5/','55','19','100','ss 4 /3/','100','/150/','sync'),
  ('AOZ1050PI','Rev. 1.0',2,'PGND VIN AGND FB COMP EN SS NC','2.5/3.5/','80','50','100','ss 4 /2/ 16 nF at SS; iss 2 /5/','85','//150',''),
  ('AOZ1051PI','Rev. 1.0',3,'PGND VIN AGND FB COMP EN SS NC','3.5/4.5/','70','40','100','ss 4 /2/ 10 nF at SS; iss 2 /5/','85','//150',''),
  ('AOZ3013PI','Rev. 1.0',3,'PGND VIN AGND FB COMP EN SS LX','3.5/4.5/','65','36','200','ss 4 /2/ 16 nF at SS; iss 2 /5/','85','//150',''),
  ('AOZ3017PI','Rev. 0.4',4,'PGND VIN AGND FB COMP EN SS LX','4.8/5.5/','60','20','200','ss 4 /2/ 16 nF at SS; iss 2 /5/','85','//150',''),
  ('AOZ3018PI','Rev. 0.2',5,'PGND VIN AGND FB COMP EN SS LX','5.8/6.5/','55','19','200','ss 4 /2/ 16 nF at SS; iss 2 /5/','85','//150',''),
  ('AOZ3024PI','Rev. 1.1',3,'PGND VIN AGND FB COMP EN PGOOD LX','3.5/4.5/','70','40','200','ss 4 3/4.5/6','85','//150','')):
    fmin = '410' if m=='AOZ3017PI' else '400'
    aos(m,rev,pins,EP8('LX'),
     f"""vin 4 4.5//18; vabs 3 //20; ja 3 /50/; tj 3 //150 {AOST}; vout 3 0.8// highest: {'VIN' if m=='AOZ1036PI' else '0.85 times VIN'}; uvr 4 /4.1/; uvf 4 /3.7/; iq 4 /1.6/2.5 *1000 VFB 1.2 V; ish 4 /1/10; ref 4 0.788/0.8/0.812; enl 4 //0.6; enh 4 2//; uvh 4 // x
f 4 {fmin}/500/600; dmax 4 {dm}//; ton 4 {ton}; gm 4 /200/; lim 4 {lim}; {ss}; hs 4 /{hs}/ VIN 12 V; ls 4 /{ls}/ VIN 12 V; tsd 4 /150/; io 1 //{io}""".replace('; uvh 4 // x',''),
     'Ta 25 C, VIN 12 V, VOUT 3.3 V; the limits printed in bold hold from -40 to 85 C',.8,(7,31.6,10),f=(4,fmin+'/500/600'),summary=f'4.5 to 18 V input, {io} A synchronous buck, {hs}/{ls} mohm switches, 500 kHz, peak current-mode control with external compensation, SO-8 with exposed pad')
for m,rev,pins,pk,ja,hs,ls,iq,pg in (('AOZ3015AI','Rev. 1.1','PGND VIN AGND VCC FB COMP LX EN',SO8(2),87,65,30,'0.5/0.7 *1000',7),('AOZ3015PI','Rev. 2.0','PGND VIN AGND VCC FB COMP EN VOUT',EP8('LX'),50,85,50,'350/500',6)):
    aos(m,rev,pins,pk,
     f"""vin 4 4.5//18; vabs 3 //20; ja 3 /{ja}/; tj 3 //150 {AOST}; vout 3 0.8// highest: 0.85 times VIN; uvr 4 /4/; uvf 4 /3.7/; iq 4 /{iq} no load, VOUT 5 V; ish 4 /1/2; ref 4 0.788/0.8/0.812; enl 4 //0.6; enh 4 2//; f 4 400/500/600 2 A; dmax 4 85//; ton 4 /200/ 2 A; gm 4 /200/; lim 4 3.5/4/; ss 4 /5/
hs 4 /{hs}/ VIN 12 V; ls 4 /{ls}/ VIN 12 V; tsd 4 /150/; io 1 //3""",'Ta 25 C, VIN 12 V, VOUT 5 V; the limits printed in bold hold from -40 to 85 C',.8,(pg,52.3,10),f=(4,'400/500/600'),
     summary=f'4.5 to 18 V input, 3 A synchronous buck, {hs}/{ls} mohm switches, 500 kHz, light-load mode, peak current-mode control with external compensation, '+pk['name'])
aos('AOZ3101DI','Rev. 1.1','EN VIN LX GND BST VCC COMP FB',DFN8('ground'),
 f"""vin 3 4.5//18; vabs 3 //20; ja 3 /50/; tj 3 //150 {AOST}; vout 3 0.8// highest: 0.85 times VIN; uvr 3 /4.0/4.4; uvf 3 /3.7/; iq 3 /0.5/0.9 *1000 VFB 1.2 V; ish 3 /3/10; ref 3 0.784/0.800/0.816; enl 3 //0.6; enh 3 2//; ss 3 /1.5/; f 3 400/500/600; dmax 3 /85/; ton 3 /90/; gm 3 /200/; lim 4 2.5/3.5/4.5
hs 4 /160/; ls 4 /80/; tsd 4 /150/; io 1 //2""",'Ta 25 C, VIN 12 V, VOUT 3.3 V; the limits printed in bold hold from -40 to 85 C',.8,(7,31.6,10),f=(3,'400/500/600'),summary='4.5 to 18 V input, 2 A synchronous buck, 160/80 mohm switches, 500 kHz, peak current-mode control with external compensation, 3 x 3 mm DFN')
aos('AOZ3103DI','Rev. 1.0','EN LX VIN GND BST VCC COMP FB',DFN8('LX'),
 f"""vin 3 4.5//18; vabs 3 //20; ja 3 /50/; tj 3 //150 {AOST}; vout 3 0.8// highest: 0.85 times VIN; uvr 3 /4.1/; uvf 3 /3.7/; iq 3 //0.8 *1000 VFB 1.2 V; ish 3 /2/5; ref 3 0.788/0.800/0.812; enl 3 //0.6; enh 3 2//; ss 3 /4/; f 3 400/500/600; dmax 3 /85/; ton 3 /90/; gm 3 /500/; lim 4 3.5/4.5/6.5
hs 4 /80/; ls 4 /30/; tsd 4 /150/; io 1 //3""",'Ta 25 C, VIN 12 V, VOUT 3.3 V',.8,(6,31.6,10),f=(3,'400/500/600'),summary='4.5 to 18 V input, 3 A synchronous buck, 80/30 mohm switches, 500 kHz, peak current-mode control with external compensation, 3 x 3 mm DFN')
aos('AOZ6605PI','Rev. 2.1','SS EN VIN GND BST VCC COMP FB',EP8('LX'),
 f"""vin 3 4.5//18; vabs 3 //20; ja 3 /40/; tj 3 //150 {AOST}; uvr 3 /4.0/4.45; uvf 3 3.3/3.7/; iq 3 /250/ no load; ish 3 /1/10; ref 3 0.598/0.607/0.616; enl 3 //0.6; enh 3 2//; ss 3 /2.5/ 22 nF at SS; f 3 550/650/750; dmax 3 85//; ton 3 //110; gm 4 /400/; lim 4 5.5/6/; hs 4 /55/; ls 4 /12/; tsd 4 /150/; io 1 //5""",
 'Ta 25 C, VIN 12 V, VOUT 3.3 V; the limits printed in bold hold from -40 to 85 C',.6,(9,45.3,10),f=(3,'550/650/750'),summary='4.5 to 18 V input, 5 A synchronous buck, 55/12 mohm switches, 650 kHz, light-load mode, peak current-mode control with external compensation, SO-8 with exposed pad',
 notes=['The output equation on p. 9 uses 0.6 V; the table gives the feedback voltage as 0.607 V typical.'])
for m,io,lim,ls in (('AOZ6622DI',2,'3.0/3.5/','90'),('AOZ6623DI',3,'3.5/4.5/','80')):
    aos(m,'Rev. 1.1','GND LX LX VIN FB NC EN BST',DFN8('ground'),
     f"""vin 3 4.5//18; vabs 3 //20; ja 3 /50/; tj 3 //150 {AOST}; vout 3 0.8// highest: 0.85 times VIN; uvr 3 /4.1/4.35; uvf 3 3.4/3.7/; iq 3 /0.55/ *1000 VFB 1.2 V; ish 3 /1/3; ref 3 0.784/0.800/0.816; enl 3 //0.6; enh 3 2//; ss 3 /1.5/; f 3 400/550/660; dmax 3 88//; dmin 3 //7.5; lim 3 {lim}
hs 4 /150/; ls 4 /{ls}/; tsd 3 /150/; io 1 //{io}""",'Ta 25 C, VIN 12 V, VOUT 3.3 V; the limits printed in bold hold from -40 to 85 C',.8,(9,31.6,10),DUTY,f=(3,'400/550/660'),summary=f'4.5 to 18 V input, {io} A synchronous buck, 150/{ls} mohm switches, 550 kHz, internal compensation, 3 x 3 mm DFN',printed=m)
for m,rev,io,lim,ls,pg in (('AOZ6662DI','Rev. 1.2',2,'3/4/','90',9),('AOZ6663DI','Rev. 1.0',3,'3.5/4.5/','80',10)):
    aos(m,rev,'GND LX VIN COMP VCC FB EN BST',DFN8('ground'),
     f"""vin 3 4.5//18; vabs 3 //20; ja 3 /50/; tj 3 //150 {AOST}; vout 3 0.6//6; uvr 3 /4.1/4.49; uvf 3 3.2/3.7/; iq 3 /250/ FB 1.2 V; ish 3 /0.1/1; ref 3 0.591/0.6/0.609; enl 3 //0.6; enh 3 2//; ss 3 /3.5/5.6; f 3 600/750/900 above 0.5 A; dmax 3 65//; ton 3 /30/ printed as controllable minimum duty cycle in ns; lim 3 {lim}
hs 4 /145/; ls 4 /{ls}/; tsd 3 /150/; io 1 //{io}""",'Ta 25 C, VIN 12 V, VOUT 3.3 V, 4.7 uH; the limits printed in bold hold from -40 to 85 C',.6,(pg,45.3,10),f=(3,'600/750/900'),
     summary=f'4.5 to 18 V input, {io} A synchronous buck, 145/{ls} mohm switches, 750 kHz, light-load mode, current-mode control with external compensation, 3 x 3 mm DFN',printed=m,family=m+' and '+m+'-01 (other light-load mode)')
for m,rev,io,lim,hs,pg,pp in (('AOZ6682CI','Rev. 1.2',2,'2.5//','125',8,4),('AOZ6683CI','Rev. 2.3',3,'3.1//','110',9,3)):
    aos(m,rev,'GND LX VIN FB EN BST',dict(name='TSOT23-6L',loc='pins from p. 2'),
     f"""vin 3 4.5//18; vabs 3 -0.3//20; ja 3 /90/; tja 3 //150; tj 3 -40//125; vout 3 0.8//6; uvr 3 /4.1/4.3; uvf 3 3.2/3.7/; iq 3 /200/290 FB 1.2 V; ish 3 /0.1/1; ref 3 0.784/0.8/0.816; enl 3 //0.6; enh 3 2//; ss 3 /2.8/; f {pp} /750/ above 0.5 A; dmax {pp} /80/; dmin {pp} //8; ton {pp} /60/; lim 4 {lim}{'' if io==2 else ' printed as output current limit'}
hs 4 /{hs}/; ls 4 /55/; tsd 4 /150/; io 1 //{io}""",'Ta 25 C, VIN 12 V, VOUT 3.3 V',.8,(pg,31.6,10),clock=('f_SW = 750 kHz fixed, lower at light load',f'p. {pp} frequency','The sheet gives no limits.'),
     summary=f'4.5 to 18 V input, {io} A synchronous buck, {hs}/55 mohm switches, 750 kHz, light-load mode, current-mode control with internal compensation, TSOT23-6L',limit=None,printed=m,notes=['The sheet does not say whether the current limit holds the peak or the valley of the inductor current.'])
for m,rev,io,vmin,p,lim,hs,ls,jc,vt,iss in (('AOZ1237QI-01','Rev. 2.0',8,'2.7',5,'8//','35/45','12/15','0.6','24','7/10/15'),('AOZ1267QI-01','Rev. 3.0',8,'2.7',5,'8//','35/45','12/15','4.5','28','7/10/15'),('AOZ1268QI-01','Rev. 2.0',10,'6.5',4,'12//','28/35','8/10','4.5','28','7/11/15')):
    ain = 'IN' if io==10 else 'AIN'
    aos(m,rev,f'PGOOD EN PFM AGND FB TON {ain} IN IN LX LX PGND PGND PGND PGND LX LX LX PGND BST VCC IN SS',dict(name='QFN 4x4, 23 leads, pads for IN and LX',loc=f'pins from p. {p-1}'),
     f"""vin {p} {vmin}//28{'' if io==10 else ' below 6.5 V with VCC from an outside supply'}; vabs {p} -0.3//30; sw {p} -2//30; ja {p} /40/; jc {p} /{jc}/; tj {p} //150 {AOST}; vout {p} 0.8// highest: 0.85 times VIN; uvr {p} /4.0/4.4; uvf {p} 3.2/3.7/; iq {p} /2/3 *1000 VFB 1 V; ish {p} /1/20; ref {p} 0.792/0.800/0.808; enl {p} //0.5; enh {p} 2.5//
on_time_100k_ns {p} 200/250/300 100 kohm, VIN 12 V; on_time_100k_high_vin_ns {p} /150/ 100 kohm, VIN {vt} V; ton {p} /100/; toff {p} /250/; iss {p+1} {iss}; hs {p+1} /{hs}; ls {p+1} /{ls}; lim {p+1} {lim} lower switch; tsd {p+1} /145/; io 1 //{io}
clock_kHz {p+5} /500/ 1.8 V output with 137 kohm from IN to TON""",'Ta 25 C, VIN 12 V, VCC 5 V, EN 5 V; the limits printed in bold hold from -40 to 85 C',.8,('V_OUT = 0.8 V*(1 + R1/R2), R1 from the output to FB, R2 from FB to AGND','p. 2 typical application','The sheet draws the divider and prints no equation. Its 2.5 kohm and 8 kohm give 1.05 V.' if io==10 else 'The sheet draws the divider and prints no equation.'),limit='valley',
     clock=('f_SW[kHz] = 38000*V_OUT/R_TON[kohm]',f'p. {p+5}','computed: 1.8 V, 137 kohm: 499 kHz'),summary=f'{vmin} to 28 V input, {io} A synchronous buck, {hs.split("/")[0]}/{ls.split("/")[0]} mohm switches, on time by a resistor, constant on-time control, light-load mode, 23-lead QFN')
for m,file,vin,vabs,ref,refv,f,ton,ss,ron,uvf,pins,pk,ja,rs in (('AOZ1083CI','Rev. 1.0','3//26','30','266/280/294',.28,'1.2/1.5/1.8 *1000','100','400','240','2.3','BST GND FB DIM VIN LX',dict(name='SOT23-6L',loc='pins from p. 2'),220,'0.233'),
                                             ('AOZ1084DI','Rev. 1.0','4.5//36','40','147/160/173',.16,'360/450/540','150','600','420','2.2','LX VIN VIN DIM FB GND GND BST',DFN8('may be joined to ground'),55,'0.133')):
    aos(m,file,pins,pk,
     f"""vin 3 {vin}; vabs 3 //{vabs}; ja 3 /{ja}/; tj 3 //150 {AOST}; uvr 3 //2.9; uvf 3 {uvf}//; uvh 3 /200/ *0.001; iq 3 /1/1.5 *1000; ish 3 //8; ref 3 {ref} *0.001 LED current feedback; enl 3 //0.4 DIM; enh 3 1.2// DIM; f 3 {f}; dmax 3 /87/; ton 3 /{ton}/; lim 3 1.5/1.9/2.3; tss 3 /{ss}/; hs 3 /{ron}/ VIN 12 V; tsd 3 /150/; io 1 //1.2""",
     'Ta 25 C, VIN 12 V; the limits printed in bold hold from -40 to 85 C',refv,(f'I_LED = {refv} V/R_S, R_S from the cathode of the LED string to GND','p. 6',f'computed: {rs} ohm: 1.2 A'),
     f=(3,'1200/1500/1800' if refv==.28 else '360/450/540'),summary=f'{vin.replace("//"," to ")} V input, 1.2 A LED-driver buck, external Schottky, {ron} mohm switch, {"1.5 MHz" if refv==.28 else "450 kHz"}, {int(refv*1000)} mV feedback, PWM dimming')
for m,rev,pins,pk,out,lim,iq,lx,extra in (('AOZ1905DI','Rev. 2.0','COMP FB EN GND GND LX LX IN FSEL SS',dict(name='DFN 3x3, 10 leads, exposed pad',loc='pins from p. 2'),'24','2/2.7/3.5','1','30','dmax 4 /89/ VIN 2.7 V; dmin 4 /24/ FSEL at IN'),
                                     ('AOZ1915DI','Rev. 1.1','LX LX LX IN FSEL SS COMP FB EN GND GND OUT',dict(name='DFN 4x3, 12 leads, two exposed pads (OUT, ground)',loc='pins from p. 2'),'22','1.5/2.2/2.9','1.2','26','dmax 4 /87/ FSEL at IN; vf 4 /0.3/ 100 mA, internal diode')):
    aos(m,rev,pins,pk,
     f"""vin 3 2.7//5.5; vabs 3 -0.3//6; sw 3 -0.3//{lx}; vout 3 //{out} least value: VIN; ja 3 /48/; uvr 4 //2.6; uvh 4 /200/ *0.001; iq 4 //{iq} *1000 FB 1.4 V; ish 4 //1; ref 4 1.143/1.17/1.197; iss 4 7/10/13; gm 4 /200/; f 4 960/1200/1440 FSEL at IN; clock_low_kHz 4 480/600/720 FSEL at ground; {extra}
swr 4 /0.20/0.25 *1000; lim 4 {lim}; tj 10 /145/ maximum junction temperature by the text on the thermal design; tsd 4 /145/; tsdh 4 /35/; enh 4 1.5//; enl 4 //0.4""",'Ta 25 C, VIN 3.3 V; the limits printed in bold hold from -40 to 85 C',1.2,('V_OUT = 1.2 V*(1 + R2/R1), R2 from VOUT to FB, R1 from FB to GND','p. 7','The table of the sheet gives R2 270 kohm, R1 30 kohm for 12 V.'),{},gaps='on_time_min_ns',
     clock=('f_SW = 1.2 MHz with FSEL at IN, 600 kHz with FSEL at ground','p. 4 switching frequency','960 to 1440 kHz, 480 to 720 kHz.'),summary=f'2.7 to 5.5 V input, boost up to {out} V with a {lim.split("/")[1]} A, 200 mohm switch{", internal Schottky diode" if m=="AOZ1915DI" else ", external Schottky"}, 600 kHz or 1.2 MHz by a pin, peak current-mode control with external compensation, DFN',
     notes=['The output equation on p. 7 uses 1.2 V; the table gives the feedback voltage as 1.17 V typical.'])


# --- Diodes Incorporated, Silergy, XLSemi, Aerosemi, Legend-Si, XDS: sheets from the LCSC listing -----------------------------------
def fixed(f,page,note='No other clock setting.'):
    """The clock setting of a part with a fixed oscillator."""
    return (f'f_SW = {f} fixed',f'p. {page} switching frequency',note)


def lc(mpn,file,maker,rev,summary,pins,package,rows,cond,clock,output,**k):
    """`part`, with the test condition beside the rows."""
    part(mpn,file,maker,rev,summary,pins,package,rows,clock,output,cond,**k)


DI = 'Diodes Incorporated'
LEDR = 'R_S from the cathode of the LED string to GND'
for m,f,rev,io,pins,iq,hs,ls,lim,lval,extra,rr,cl,pg,pp in (
  ('AP64351SP-13','C3192339','Rev. 4 - 2',3.5,'BST VIN EN SS FB COMP GND SW','ish 6 /1/5; iq 6 /22/',75,45,'4.25/5/5.75','/5.5/','f 6 510/570/630; uvh 6 /400/ *0.001; ss 6 /2/ 10 nF at SS','0.8//39',fixed('570 kHz',6),14,3),
  ('AP64500SP-13','C2070920','Rev. 5 - 2',5,'BST VIN EN RT/CLK FB COMP GND SW','ish 6 /1/3; iq 6 /25/',45,20,'6.8/8/9.2','/9/','f 6 450/500/550 200 kohm at RT/CLK; fr 6 100//2200; uvh 6 /400/ *0.001; ss 6 /4/','0.8//39',('RT[kohm] = 100000/f_SW[kHz], RT from RT/CLK to GND','p. 14','computed: 200 kohm: 500 kHz'),14,3),
  ('AP64502QSP-13','C3192342','Rev. 2 - 2',5,'BST VIN EN RT/CLK FB SS GND SW','ish 6 /1/; iq 6 /25/',45,20,'6.8/8/9.2','/9/','f 6 430/500/570 200 kohm at RT/CLK; fr 6 100//2200; uvf 6 /3.1/; ss 6 /4/ 10 nF at SS','0.8//',('RT[kohm] = 100000/f_SW[kHz], RT from RT/CLK to GND','p. 15','computed: 200 kohm: 500 kHz'),14,3)):
    q = m=='AP64502QSP-13'
    lc(m,f,DI,rev,f'3.8 to 40 V input, {io} A synchronous buck, {hs}/{ls} mohm switches, '+('570 kHz' if io==3.5 else '100 kHz to 2.2 MHz by a resistor')+', peak current-mode control, SO-8EP',pins,dict(name='SO-8EP, exposed pad (ground)',loc=f'pins from p. {pp}'),
     f"""vin 5 3.8//40; vabs 5 -0.3//42.0; ja 5 /45/; jc 5 /5/; tja 5 //160; tj 5 -40//{150 if q else 125}; vout 5 {rr}{' highest: VIN' if q else ''}; {iq}; uvr 6 /3.5/3.7; {extra}; hs 6 /{hs}/; ls 6 /{ls}/; lim 6 {lim}; lval 6 {lval}; ton 6 /100/; ref 6 0.792/0.800/0.808
enr 6 /1.18/1.25; enf 6 1.03/1.09/; tsd 6 /160/; tsdh 6 /25/; io 1 //{io}""".replace('ref 6 0.792/0.800/0.808','ref 6 792/800/808 *0.001' if not q else 'ref 6 0.792/0.800/0.808'),f"{'TJ' if q else 'Ta'} 25 C, VIN 12 V",cl,divider(.8,pg,52.3,10),printed=m[:-5],limit='peak',family=m[:-5])
for m,f,rev,io,iq,ish,hs,ls,lim,clk,ton,toff,pg in (('AP62200WU-7','C2158024','Rev. 6 - 2',2,135,1.3,90,65,'2.0/2.4/2.8','750',90,220,17),('AP62200Z6-7','C2158024','Rev. 6 - 2',2,135,1.3,90,65,'2.0/2.4/2.8','750',90,220,17),
    ('AP62201Z6-7','C2158024','Rev. 6 - 2',2,270,1.3,90,65,'2.0/2.4/2.8','750',90,220,17),('AP62250WU-7','C5184228','Rev. 2 - 2',2.5,155,1.5,75,45,'3.2/3.7/4.2','1.3',65,200,15),('AP62250Z6-7','C5184228','Rev. 2 - 2',2.5,155,1.5,75,45,'3.2/3.7/4.2','1.3',65,200,15)):
    z = 'Z6' in m
    lc(m,f,DI,rev,f'4.2 to 18 V input, {io} A synchronous buck, {hs}/{ls} mohm switches, {clk} {"kHz" if clk=="750" else "MHz"}, {"light-load mode" if "201" not in m else "forced continuous conduction"}, constant on-time control, {"SOT563" if z else "TSOT26"}',
     'VIN SW GND BST EN FB' if z else 'GND SW VIN FB EN BST',dict(name='SOT563' if z else 'TSOT26',loc='pins from p. 3'),
     f"""vin 4 4.2//18.0; vabs 4 -0.3//20.0 DC, 22 V for 400 ms; ja 4 /{110 if z else 70}/; jc 4 /{8 if z else 12}/; tja 4 //160; tj 4 -40//125; vout 4 0.8//7.0; ish 5 /{ish}/; iq 5 /{iq}/; uvr 5 /3.90/4.15; uvf 5 /3.6/; hs 5 /{hs}/; ls 5 /{ls}/; lim 5 {lim} lower switch
f 5 /{clk}/{'' if clk=='750' else ' *1000'} VOUT 5 V, continuous conduction; ton 5 /{ton}/; toff 5 /{toff}/; ref 5 0.792/0.800/0.808; enr 5 /1.20/1.25; enf 5 1.04/1.10/; ss 5 /2.5/; tsd 5 /160/; tsdh 5 /20/; io 1 //{io}""",'TJ 25 C, VIN 12 V',
     fixed(clk+(' kHz' if clk=='750' else ' MHz')+' at 5 V output',5,'An on-time control; the clock moves with the working point.'),divider(.8,pg,52.3,10),printed=m[:7],family=m[:7],limit='valley')
lc('AP3032KTR-G1','C264086',DI,'Rev. 1. 2','2.7 to 9 V input, boost LED driver up to 27 V, 1.2 A NPN switch, 1 MHz, 200 mV feedback, dimming at CTRL, SOT-23-6','SW GND FB CTRL OV VIN',dict(name='SOT-23-6',loc='pins from p. 2'),
 """vin 4 2.7//9; vabs 4 //20; sw 4 //38; ja 4 /265/; tj 4 //150 junction limit of the ratings; iq 5 3.0/4.0/5.0 *1000 not switching; ish 5 /50/; output_ovp_V 5 /27/; ref 5 188/200/212 *0.001 LED current feedback; f 5 0.75/1/1.3 *1000; dmax 5 90/93/; lim 5 1.2/1.4/ 60 % duty; switch_vcesat_V 5 /300/ *0.001 1 A; tsd 5 /160/; tsdh 5 /20/; tss 5 /300/""",
 'Ta 25 C, VIN 5 V',fixed('1 MHz',5),('I_LED = 200 mV/R_ISET, R_ISET from the cathode of the LED string to GND','p. 9','computed: 10 ohm: 20 mA'),gaps='on_time_min_ns',printed='AP3032',family='AP3032 (BCD Semiconductor, now Diodes Incorporated)')
lc('AP3019AKTR-G1','C44956',DI,'Rev. 3 - 2','2.5 to 16 V input, boost LED driver up to 30 V, 550 mA NPN switch, internal Schottky diode, 1.2 MHz, 200 mV feedback, dimming at CTRL, SOT-23-6','SW GND FB CTRL VOUT VIN',dict(name='SOT-23-6',loc='pins from p. 2'),
 """vin 4 2.5//16; vabs 3 //20; sw 3 //38; ja 3 /265/; jc 4 /60/; tj 3 //150 junction limit of the ratings; iq 4 1.5/2.5/3.2 *1000 not switching; ish 4 2.0/4.0/6.0; output_ovp_V 4 /30/; ref 4 188/200/212 *0.001 LED current feedback; f 4 0.9/1.2/1.5 *1000; dmax 4 90/93/; lim 4 /550/ *0.001; switch_vcesat_V 4 /360/ *0.001 250 mA; vf 4 /0.7/ 150 mA; enh 4 1.8//; enl 4 //0.5; tss 4 /300/""",
 'Ta 25 C, VIN 3 V',fixed('1.2 MHz',4),('I_LED = 200 mV/R1, R1 from the cathode of the LED string to GND','p. 7','computed: 10 ohm: 20 mA'),gaps='on_time_min_ns',printed='AP3019A',family='AP3019A')
lc('PAM2803AAF095','C55801',DI,'Rev. 2 - 2','0.9 V start-up, boost LED driver for one white LED up to 750 mA, 2 A switch, external Schottky, 1 MHz, 95 mV feedback, SOT23-6','SW GND FB SHDN VOUT VIN',dict(name='SOT23-6',loc='pins from p. 2'),
 """vin 3 0.9// highest: 0.2 V below the LED voltage; vabs 2 //6; sw 2 -0.3//6; ja 3 //250; jc 3 //130; tj 2 -40//125; iq 3 /1/3 *1000 switching; ish 3 //1; start_V 3 /0.9/ 370 mA; hold_V 3 /0.75/ 750 to 200 mA; ref 3 90/95/100 *0.001 LED current feedback; f 3 0.85/1.0/1.15 *1000; enh 3 1.0//; enl 3 //0.4; tsd 3 /150/; tsdh 3 /15/; swr 3 /0.1/ *1000; lim 3 2//""",
 'Ta 25 C, VIN 2.4 V, 750 mA',fixed('1 MHz',3),('I_LED = 95 mV/R_S, R_S from the LED cathode to GND','p. 6','computed: 0.127 ohm: 748 mA'),gaps='on_time_min_ns',printed='PAM2803',family='PAM2803')
for m,io,lim,ron in (('PAM2421AECADJR',3,'3//','130'),('PAM2422AECADJR',4.5,'4.5//','100'),('PAM2423AECADJR',5.5,'5.5//','70')):
    lc(m,'C781891',DI,'Rev. 1 - 1',f'2.7 to 5.5 V input, boost with a {io} A, {ron} mohm switch, external Schottky, 520 kHz, external compensation, SOP-8(EP)','PGND IN EN COMP AGND FB SS SW',dict(name='SOP-8(EP), exposed pad (ground)',loc='pins from p. 2'),
     f"""vin 4 2.7//5.5; vabs 3 -0.3//6.5; sw 3 -0.3//28; ja 3 //180; jc 3 //75; tj 3 -40//125; uvr 4 /2.5/; uvh 4 /200/ *0.001; iq 4 /0.25/0.35 *1000 not switching; ish 4 /0.1/1.0; f 4 /520/; dmax 4 85//; ref 4 1.237/1.262/1.287; lim 4 {lim} VIN 3.2 V, 70 % duty; swr 4 /{ron}/; leak 4 //15; iss 4 2.0/4.5/7.0; enh 4 1.4//; enl 4 //0.4; tsd 4 /160/; tsdh 4 /40/""",
     'Ta 25 C, VIN 5 V',fixed('520 kHz',4,'The sheet gives no limits.'),divider(1.262,7,30,10),gaps='on_time_min_ns',printed=m[:7],family=m[:7],
     **(dict(notes=['The current limit table on p. 4 prints PAM2421 at its third row, 5.5 A; the switch resistance rows and the ordering table give 5.5 A to PAM2423.']) if io==5.5 else {}))

SI = 'Silergy'
BSX = 'BS GND FB EN IN LX'
def silergy(m,f,rev,io,pins,pkg,pr,pe,rows,ref,ex,eqp,summary,fclk,gaps='',**k):
    # pr, pe: pages of the ratings and of the electrical table
    lc(m,f,SI,rev,summary,pins,dict(name=pkg,loc='pins from the pin table'),rows.replace('PR',str(pr)).replace('PE',str(pe))+(f'; io 1 //{io}' if io else ''),k.pop('cond',0) or 'Ta 25 C, '+k.pop('at','VIN 5 V'),fixed(fclk,k.pop('fp',pe)),divider(ref,eqp,*ex) if not isinstance(ref,tuple) else ref,gaps=gaps,family=k.pop('family',m[:-3]),printed=m,**k)
silergy('SY8201ABC','C108052','Rev.2',1,BSX,'SOT23-6',2,3,"""vin PR 4.5//27; vabs PR //30; ja PR /250/; jc PR /130/; tj PR -40//125; iq PE /400/; ish PE /5/10; ref PE 0.588/0.6/0.612; hs PE /0.35/ *1000; ls PE /0.15/ *1000; lim PE 1.5// lower switch; enr PE 1.5//; enf PE //0.4; uvr PE //4.5; uvh PE /0.4/; ton PE /50/; toff PE /100/; tsd PE /150/; tsdh PE /15/; f 1 /500/ heavy load, no limits""",
 .6,(45.3,10),2,'4.5 to 27 V input, 1 A synchronous buck, 350/150 mohm switches, 500 kHz, constant on-time control, SOT23-6','500 kHz at heavy load',fp=1,limit='valley',at='VIN 12 V')

lc('XL7005A','C50848','XLSemi','Rev 1.0','5 to 80 V input, 0.4 A non-synchronous (external Schottky) buck, bipolar switch, 150 kHz, SOP8-EP','VIN SW FB EN GND GND GND GND',dict(name='SOP8-EP, exposed pad (ground)',loc='pins from p. 2'),
 """vin 5 5//80; vabs 4 -0.3//85; ja 4 /60/; tja 4 -40//150; tj 4 -40//125; ref 5 1.225/1.25/1.275; ish 5 /85/200 EN 2 V; iq 5 /2.5/5 *1000; f 5 120/150/180; lim 5 /0.5/; en_off_V 5 /1.6/ EN is active low; en_on_V 5 /0.8/ EN is active low; switch_vcesat_V 5 /0.87/ 0.4 A; dmax 5 /100/; io 1 //0.4""",
 'Ta 25 C, VIN 48 V',fixed('150 kHz',5),('V_OUT = 1.25 V*(1 + R2/R1), R2 from the output to FB, R1 from FB to GND','p. 8 Figure 10','computed: R2 10 kohm, R1 3.3 kohm: 5.04 V'),gaps='on_time_min_ns')
lc('LGS5145','C5123971','Legend-Si','Rev.A V1.0','5 to 55 V input, non-synchronous (external Schottky) buck with a 1.2 A peak limit, 600 mohm switch, 1.2 MHz, SOT23-6','BST GND FB EN VIN SW',dict(name='SOT23-6',loc='pins from p. 2'),
 """vin 3 5//55; vabs 2 -0.3//60; ja 3 /173/; theta_jb_K_W 3 /33.2/ junction to the board; jt 3 /116/; tj 8 -40//105 guaranteed operating range, 125 C for a long time shortens the life; uvr 3 /4.2/; uvf 3 /3.5/; iq 3 /150/; ish 3 /4/; hs 3 /600/; ref 3 0.792/0.812/0.832; f 3 1/1.2/1.4 *1000; dmax 3 90/94/; lim 3 /1.2/; ton 3 /60/ unit printed as nA; ss 3 /2.4/; enh 3 /1.4/; enl 3 /1/; tsd 3 /150/""",
 'TJ 25 C',fixed('1.2 MHz',3),('V_OUT = 0.812 V*(R_F + R_G)/R_G, R_F from the output to FB, R_G from FB to GND','p. 6','table 6: 82 kohm, 16 kohm: 4.97 V'),limit='peak',
 notes=['The places of the sheet disagree on tj_max_C: 105 C on p. 8 (guaranteed operating range), 125 C on p. 1 and in the heading of the table on p. 3.','The places of the sheet disagree on the least vin_V: 5 V in the table on p. 3, 4.5 V on p. 1 and in the conditions of the EN thresholds on p. 3.'])
lc('LGS6302B5','C5123975','Legend-Si','Rev.C V1.2','3 to 60 V input, boost with a 1.7 A, 350 mohm switch, external Schottky, 1.2 MHz, SOT23-5','SW GND FB EN VIN',dict(name='SOT23-5',loc='pins from p. 2'),
 """vin 3 3.0//60; vabs 2 -0.3//60; sw 2 -0.3//60; ja 3 /210/; jt 3 /122/; tj 7 -40//125; uvr 3 /3.0/; uvf 3 /2.6/; iq 3 /180/ no load, not switching, VIN 12 V; ish 3 /10/ EN 0, VIN 12 V; swr 3 330/350/410; f 3 1.05/1.2/1.35 *1000; dmax 3 /90/; lim 3 1.5/1.7/2.1 VIN 5 V; ref 3 1.195/1.2/1.205; enr 3 /0.5/; enf 3 /0.4/; tsd 3 /150/""",
 'TJ 25 C',fixed('1.2 MHz',3),('V_OUT = 1.2 V*(R_F + R_G)/R_G, R_F from the output to FB, R_G from FB to GND, R_G no more than 30 kohm','p. 6','computed: R_F 33 kohm, R_G 3.6 kohm: 12.2 V'),gaps='on_time_min_ns',printed='LGS6302',family='LGS6302',limit='peak')
lc('LGS63042EP','C5280696','Legend-Si','Rev.A V0.4','3 to 60 V, LED driver for boost, buck and buck-boost, 1.7 A, 350 mohm switch, external Schottky, 1.2 MHz, 200 mV sense above the LED string, PWM dimming, ESOP8','NC GND SW SW VIN CSN OVP EN',dict(name='ESOP8, exposed pad (ground)',loc='pins from p. 3'),
 """vin 4 3.0//60; vabs 3 -0.3//60; sw 3 -0.3//60; ja 4 /173/ the sheet does not say for which of the two packages; tj 3 -40//125; uvr 4 /3.0/; uvf 4 /2.6/; iq 4 /180/; ish 4 /10/; swr 4 330/350/410; ref 4 0.195/0.2/0.205 LED current sense, VIN(OUT) to CSN; f 4 1.05/1.2/1.35 *1000; ton 4 /120/; lim 4 1.5/1.7/2.1; enr 4 0.31/0.5/0.54; enf 4 0.25/0.35/0.38; tsd 4 /150/""",
 'TJ 25 C',fixed('1.2 MHz',4),('I_LED = 0.2 V/R_sense, R_sense from VIN(OUT) to CSN','p. 3','computed: 1 ohm: 200 mA'),printed='LGS63042',family='LGS6304X',limit='peak')


# --- Belling, XDS, CR Powtech, Microchip, Toll, MaxLinear, Richtek, JoulWatt, Vishay: sheets from the LCSC listing ------------------
lc('BL8039CB5TR','C2924844','Belling','BL8039','2.6 to 5.5 V input, 2 A synchronous buck, 180/130 mohm switches, 2 MHz, SOT23-5','EN GND SW VIN FB',dict(name='SOT23-5',loc='pins from p. 5'),
 """vin 2 2.6//5.5; vabs 2 //8; ja 2 /200/; tj 2 //125 maximum operating junction temperature; input_ovp_V 2 /6.1/; ref 2 0.588/0.6/0.612; iq 2 /80/; ish 2 //1; f 2 1.6/2/2.4 *1000; hs 2 /180/; ls 2 /130/; uv 2 1.9/2.1/2.3; uvh 2 /100/ *0.001; lim 2 /2.7/3.3; enh 2 1.2//; enl 2 //0.5; tsd 2 /160/; tsdh 2 /15/; io 1 //2""",
 'Ta 25 C, VIN 5 V',fixed('2 MHz',2),('V_OUT = 0.6 V*(1 + R1/R2), R1 from the output to FB, R2 from FB to GND','p. 1 typical application, p. 5 pin FB','The sheet draws the divider and prints no equation; its 240 kohm and 120 kohm give the 1.8 V of the drawing.'),gaps='on_time_min_ns',printed='BL8039',family='BL8039',notes=['This sheet prints no revision or date; the revision field holds its title.'])
lc('TX4139','C329266','XDS','V1.1','4.5 to 75 V input, 2 A non-synchronous (external Schottky) buck, 130 mohm switch, 200 kHz, peak current limit by a sense resistor, ESOIC8','SW ILIM VIN GND FB EN POK BS',dict(name='ESOIC8, exposed pad (ILIM)',loc='pins from p. 2'),
 """vin 2 4.5//75; vabs 2 //76; ja 2 /45/; jc 2 /15/; tj 2 //150 absolute maximum, the only junction limit printed; vout 2 0.8//40; ref 3 0.785/0.805/0.825; hs 3 /130/; lim 3 1.2/1.35/1.5 set by the sense resistor from VIN to ILIM, whose value this row does not state; f 3 160/200/240; clock_foldback_kHz 3 /70/ VFB 0 V; ton 3 /100/; uvr 3 3.0/3.3/3.6; uvh 3 200// *0.001; iq 3 /400/700; tsd 3 /160/; io 1 //2""",
 'Ta 25 C, VIN 12 V',fixed('200 kHz',3),('V_OUT = 0.805 V*(1 + R1/R2), R1 from the output to FB, R2 from FB to GND','p. 3','The table of the sheet gives R1 300 kohm, R2 57.1 kohm for 5 V.'),
 notes=['The table on p. 4 names 50, 40 and 30 mohm sense resistors for 0.8, 1.0 and 2.0 A of output current and prints no equation.','The first page gives an output range up to 50 V, the operating conditions on p. 2 up to 40 V; this record holds 40 V.'])
lc('PT4115B89E','C84512','CR Powtech','Rev EN_2.9','6 to 30 V input, 1.2 A LED-driver buck, external Schottky, hysteretic control with a high-side sense resistor, up to 1 MHz, PWM or voltage dimming, SOT89-5','SW GND DIM CSN VIN',dict(name='SOT89-5, tab (ground)',loc='pins from p. 2'),
 """vin 3 6//30; vabs 2 -0.3//45; sw 2 -0.3//45; ja 2 /45/; tj 2 -40//150 the only junction range printed; uvf 3 /5.1/; uvh 3 /500/ *0.001; clock_max_kHz 3 //1 *1000; ref 3 95/98/101 *0.001 mean of VIN - CSN, A type; quiescent_off_uA 3 /95/ DIM below 0.3 V; enh 3 2.5// DIM; enl 3 //0.3 DIM; ls 4 /0.6/ *1000 VIN 12 V, the switch is on the low side; io 4 //1.2; tsd 4 /160/; tsdh 4 /20/""",
 'Ta 25 C, VIN 12 V',None,('I_OUT = 0.1 V/R_S, R_S from VIN to CSN, R_S at least 0.082 ohm','p. 11','computed: 0.13 ohm: 0.77 A'),gaps='on_time_min_ns',printed='PT4115B89E',family='PT4115 (A type; PT4115B89E-B is sorted to 99 to 105 mV)',
 why={'clock_kHz':'Hysteretic control: the clock follows the inductor and the voltages; the sheet gives only the 1 MHz limit.','equations.clock_setting':'Hysteretic control without a set clock.','current_limit_A':'The sheet gives no limit beyond the regulated 1.2 A.','quiescent_uA':'Only the current with the output off is given (quiescent_off_uA).'})
lc('MCP1664T-E/OT','C625339','Microchip','DS20005408A','2.4 to 5.5 V input, boost LED driver up to 32 V with a 1.8 A, 0.4 ohm switch, external Schottky, 500 kHz, 300 mV feedback, SOT-23-5','SW GND VFB EN VIN',dict(name='SOT-23, 5 leads',loc='pins from p. 9'),
 """vin 3 2.4//5.5; vabs 3 //6.0; ja 4 /201.0/; tj 4 -40//125; vout 3 //32; uvr 3 /2.3/; uvf 3 /1.85/; ref 3 275/300/325 *0.001; ish 3 /0.04/; lim 3 /1.8/; swr 3 /0.4/ *1000; dmax 3 /90/; f 3 425/500/575; enable_high_vin_pct 3 85//; enable_low_vin_pct 3 //7.5; tss 4 /100/ to 90 % of the LED current, the table has lost the micro sign and prints s, Figure 2-10 has us; tsd 4 /150/; tsdh 4 /20/""",
 'Ta 25 C, VIN 3.3 V',fixed('500 kHz',3),('I_LED = 300 mV/R_SET, R_SET from the cathode of the LED string to GND','p. 15','computed: 12 ohm: 25 mA'),gaps='on_time_min_ns quiescent_uA',printed='MCP1664T-E/OT',family='MCP1664')
lc('MCP16301T-E/CH','C57168','Microchip','DS20005004D','4 to 30 V input, 600 mA non-synchronous (external Schottky) buck, 460 mohm switch, 500 kHz, peak current-mode control, SOT-23-6','BOOST GND VFB EN VIN SW',dict(name='SOT-23, 6 leads',loc='pins from p. 9'),
 """vin 3 4//30; ja 4 /190.5/; tj 4 -40//125; vout 3 2.0//15.0; ref 3 0.784/0.800/0.816; uvr 3 /3.5/4.0; uvf 3 2.4/3.0/; f 3 425/500/550; dmax 3 90/95/; dmin 3 /1/; hs 3 /0.46/ *1000; lim 3 /1.3/; iq 3 /2/7.5 *1000; ish 3 /7/10; io 3 600// *0.001; enh 3 1.4//; enl 3 //0.4; tss 4 /300/; tsd 4 /150/; tsdh 4 /30/""",
 'Ta 25 C, VIN 12 V',fixed('500 kHz',3),divider(.8,17,31.6,10,'R1 from VOUT to VFB, R2 from VFB to GND'),why=DUTY,printed='MCP16301T-E/CH',family='MCP16301 (MCP16301H: 4.7 to 36 V input)')
lc('TMI7003C','C840566','Toll Microelectronic','V1.5','2.5 to 5.5 V input, three 1.5 A synchronous bucks, 300/180 mohm switches, 1.5 MHz, 3 x 3 mm QFN','NC FB3 FB2 NC NC LX2 VIN2 EN2 EN1 VIN1 LX1 NC NC FB1 NC NC NC EN3 VIN3 LX3',dict(name='QFN3X3-20, exposed pad (ground)',loc='pins from p. 3'),
 """vin 5 2.5//5.5; vabs 2 -0.3//7.0; sw 2 -0.3//7.0; tja 2 //150; tj 4 -40//125; ja 4 /75/; input_ovp_V 5 /6.0/; uv 5 /2.3/; iq 5 /40/75 light-load mode, FB at 105 %; quiescent_pwm_uA 5 /150/300 FB at 90 %; ish 5 /0.1/2; ref 5 0.588/0.600/0.612; f 5 /1.5/ *1000; hs 5 /300/; ls 5 /180/; lim 5 1.5// each channel; enh 5 1.5//; enl 5 //0.4; tss 5 750/1000/1250; tsd 5 /160/; tsdh 5 /20/""",
 'Ta 25 C, VIN 5 V',fixed('1.5 MHz',5,'The sheet gives no limits.'),divider(.6,11,50,10),gaps='on_time_min_ns')
for m,io,hs,ls,pd in (('XR76203ELTR-F',3,'115/160','40/59','59'),('XR76205EL-F',5,'42/59','40/59','59'),('XR76208EL-F',8,'42/59','16.2/21.5','21.5')):
    lc(m,'C555356','MaxLinear','Rev 1D',f'5 to 40 V input, {io} A synchronous buck, {hs.split("/")[0]}/{ls.split("/")[0]} mohm switches, 100 to 800 kHz by a resistor, constant on-time control, current limit by a resistor, 5 x 5 mm QFN',
     'ILIM EN/MODE TON SS PGOOD FB AGND VIN VCC AGND SW SW SW SW PGND PGND PGND PGND PGND SW PVIN PVIN PVIN PVIN PVIN PVIN PVIN PVIN SW BST',dict(name='QFN 5x5, 30 leads, pads for AGND, PVIN, SW and PGND',loc='pins from p. 5 and 6'),
     f"""vin 2 5//40 5 V with VCC tied to VIN, 5.5 V with VCC regulating; tja 2 //150; tj 2 -40//125; ja 2 /{ {3:28,5:26,8:25}[io] }/ JEDEC 51; fr 2 100//800; iq 2 /0.7/2 *1000 not switching, FB 0.7 V; ish 2 /1/; enr 2 1.8/1.9/2.0; en_ccm_dcm_V 2 2.8/3.0/3.1; uvr 3 4.00/4.25/4.40 VCC; uvh 3 /230/ *0.001 VCC; ref 3 0.594/0.600/0.606; f 3 379/435/512 VOUT 5.0 V, 35.7 kohm at TON; ton 3 /120/ 14 kohm at TON, VIN 40 V; toff 3 /250/350
iss 3 6/10/14 magnitude; current_limit_source_uA 3 45/50/55; current_limit_offset_mV 3 -8/0/8; tsd 4 /150/; tsdh 4 /15/; hs 4 /{hs}; ls 4 /{ls}; io 4 //{io} printed as a least value""",
     'TJ 25 C, VIN 24 V; limits from -40 to 125 C where the sheet marks them',('R_ON = (V_OUT/(f*Eff) - 25 ns*V_IN)/(3.05e-10), R_ON in ohm from TON to AGND, Eff the efficiency','p. 14','computed: 5 V from 24 V at 435 kHz and 95 %: 37.7 kohm; the table gives 435 kHz at 35.7 kohm'),divider(.6,14,14.7,2),
     why={'current_limit_A':'Set by the resistor from ILIM to SW against the lower switch: the source is current_limit_source_uA (see equations.current_limit_setting).'},printed=m[:7],family='XR76203, XR76205, XR76208',
     more=dict(current_limit_setting=dict(expr=f'R_LIM = (I_OCP*R_DS + 8 mV)/45 uA with R_DS = {pd} mohm, the largest at 25 C',src='ds',loc='p. 14',check=f'computed: I_OCP {io} A: {round((io*float(pd)+8)/45,2)} kohm')))
RI = 'Richtek'
lc('RT8075ZQW','C250416',RI,'DS8075-04','2.5 to 5.5 V input, two 1 A synchronous bucks, 250/260 mohm switches, 1.25 MHz, 3 x 3 mm DFN','EN1 FB1 VIN2 GND LX2 EN2 FB2 VIN1 GND LX1',dict(name='WDFN-10L 3x3, exposed pad (ground)',loc='pins from p. 2'),
 """vin 3 2.5//5.5; vabs 3 -0.3//6.5; ja 3 /68/; jc 3 /7.8/; tja 3 //150; tj 3 -40//125; ref 3 0.588/0.6/0.612; iq 3 /70/; ish 3 /0.1/1; uvr 3 /2.1/; uvh 3 /0.18/; f 3 1/1.25/1.5 *1000; enh 3 1.5//; enl 3 //0.4; tsd 3 /160/; lim 3 1.2/1.5/2.1; hs 3 /0.25/ *1000; ls 3 /0.26/ *1000; io 1 //1 each channel""",
 'Ta 25 C, VIN 3.6 V',fixed('1.25 MHz',3),divider(.6,8,45.3,10),gaps='on_time_min_ns')
lc('RT8097AHGB','C3031686',RI,'DS8097A-12','2.7 to 6 V input, 2 A synchronous buck, 100/70 mohm switches, 1 MHz, constant on-time current-mode control, hiccup, SOT-23-5','EN GND LX VIN FB',dict(name='SOT-23-5',loc='pins from p. 2'),
 """vin 5 2.7//6; vabs 5 -0.3//6.5; ja 5 /97.8/; jc 5 /7.1/; tja 5 -40//150; tj 5 -40//125; ref 5 0.593/0.6/0.607; iq 5 /22/; ish 5 //1; f 5 0.8/1/1.2 *1000; ls 5 /70/; hs 5 /100/; lim 5 2.2/3.1/3.9 lower switch; uvr 6 /2.25/2.5; uvf 6 /2/; tsd 6 /150/; enh 6 1.5//; enl 6 //0.4; ss 6 /1.2/; toff 6 70/120/180; dmax 6 70//; io 4 //2""",
 'Ta 25 C, VIN 3.6 V',fixed('1 MHz',5),divider(.6,12,45.3,10),gaps='on_time_min_ns',limit='valley',printed='RT8097AHGB',family='RT8097A (H: hiccup, L: latched off)')
lc('RT6258BGQUF','C426468',RI,'DS6258B/C-01','4.5 to 23 V input, 8 A synchronous buck with a fixed 3.3 V output, 20/10 mohm switches, 500 kHz, constant on-time control, 3.3 V 100 mA linear regulator, 3 x 3 mm QFN','BOOT LX LX PGND VIN EN PGOOD AGND VCC VOUT LDO3 FF',dict(name='UQFN-12HL 3x3 (FC)',loc='pins from the drawing on p. 2'),
 """vin 6 4.5//23; vabs 6 -0.3//27; ja 6 /35.8/; tja 6 //150; tj 6 -40//125; ish 6 40/50/60; iq 6 80/100/130; enl 6 //0.4; enh 6 0.8//; en_normal_mode_V 6 2.3//; vout 7 3.267/3.3/3.333 VIN 12 V, TA 25 C; hs 7 14/20/26; ls 7 8/10/12; lim 7 9/10.4/11.8 lower switch; f 7 0.42/0.5/0.58 *1000; ton 7 40/50/80; toff 7 150/200/300; ss 7 1.3/1.65/2; uvr 7 //4.5; uvh 7 /0.3/; ldo_V 8 3.25/3.3/3.35; tsd 8 /150/; io 1 //8""",
 'Ta 25 C, VIN 12 V',fixed('500 kHz',7),('V_OUT = 3.3 V fixed','p. 7 output voltage setpoint','3.267 to 3.333 V'),why={'reference_V':'Fixed output without a feedback divider (vout_V).'},limit='valley',family='RT6258B (3.3 V), RT6258C (5.1 V)')
lc('RT8458AGJ6','C3039674',RI,'DS8458A-09','LED-driver buck controller for rectified mains, external MOSFET, 17 to 31 V supply, 47 kHz, 220 mV average current sense, analog dimming, TSOT-23-6','VCC GND GATE ACTL VC SENSE',dict(name='TSOT-23-6',loc='pins from p. 2'),
 """vin 4 17//31 supply VCC; vabs 4 -0.3//40 supply VCC; ja 4 /255/; jc 4 /135/; tja 4 //150; tj 4 -40//125; uvr 4 /17/19 start; uvf 4 /8/9 least voltage after the start; iq 4 /2/5 *1000 VCC 24 V; startup_uA 4 /250/300 the most at which VCC stops its hiccup; ish 4 /1/5 before the start, VCC 5 V; f 4 38/47/56; dmax 4 /97/; blanking_ns 4 /300/; toff 4 /600/; ref 5 213/220/227 *0.001 LED current sense, magnitude: the sheet prints -213, -220 and -227 mV, SENSE lies below GND; gate_max_V 5 /12.6/16; gate_rise_ns 5 /60/150 1 nF; gate_fall_ns 5 /30/100 1 nF; output_ovp_V 5 32/35/38 at VCC; tsd 5 /150/""",
 'Ta 25 C, VCC 24 V',fixed('47 kHz',4),('I_OUT = 220 mV/R_S, R_S from SENSE to GND, ACTL above 1.2 V','p. 9','computed: 0.628 ohm: 350 mA'),printed='RT8458A',family='RT8458A',
 why={'current_limit_A':'External MOSFET and sense resistor; the sheet gives the average-current sense voltage (reference_V) and no peak limit.','on_time_min_ns':'The sheet gives the 300 ns blanking time (blanking_ns) and no least on time.'})
lc('RT6365GSP','C3024482',RI,'DS6365-02','4 to 60 V input, 5 A non-synchronous (external Schottky) buck, 70 mohm switch, 100 kHz to 2.5 MHz by a resistor, peak current-mode control with external compensation, SOP-8 with exposed pad','BOOT VIN EN RT/SYNC FB COMP GND SW',dict(name='SOP-8 (exposed pad, not joined inside)',loc='pins from p. 3'),
 """vin 10 4//60; vabs 10 -0.3//65; sw 10 -0.6//65; tja 10 //150; tj 10 -40//125; ja 10 /31.7/ JEDEC board; jt 10 /46.4/; jb 10 /4.1/; vout 10 0.8// highest: VIN; uvr 11 4.1/4.3/4.5; uvf 11 3.8/3.9/4; ish 11 /2.25/5; iq 11 /100/135; enr 11 1.1/1.2/1.3; ref 11 0.792/0.8/0.808; hs 11 /70/140; gm 11 /440/; gcs 11 /17/; lim 11 6.375/7.5/8.625 500 kHz, VOUT 5 V; ton 12 //135 IOUT 1 A; f 12 450/500/550 200 kohm at RT/SYNC; fr 1 100//2500; ss 12 1.4/2/2.6 10 to 90 %; io 1 //5""",
 'Ta 25 C, VIN 12 V',('R_RT[kohm] = 120279/f_SW[kHz]^1.033, R_RT from RT/SYNC to GND','p. 21','computed: 500 kHz: 196 kohm; the table gives 500 kHz at 200 kohm'),divider(.8,24,52.3,10))
lc('MIC28517T-E/PHA','C623943','Microchip','DS20006317C','4.5 to 70 V input, 8 A synchronous buck, 18/18 mohm switches, 270 to 800 kHz by a divider, adaptive on-time control, 6 x 6 mm QFN','ILIM PGND SW BST PVIN PVIN PVIN PVIN PVIN PVIN PVIN SW SW SW SW PGND PGND PGND PGND SW PVDD PGND EXTVDD EN FREQ MODE FB AGND PGND VDD SVIN PG',dict(name='VQFN 6x6, 32 leads, pads for PGND, PVIN and SW',loc='pins from p. 18'),
 """vin 3 4.5//70; vabs 3 -0.3//71; tja 3 //150; tj 5 -40//125; ja 5 /33.3/; uvr 3 3.7/4.2/4.5 VDD; uvh 3 /600/ *0.001 VDD; iq 3 /1.25/ *1000 FB 1.5 V; ish 3 /0.15/2; ref 4 0.594/0.6/0.606; enh 4 1.6//; enl 4 //0.6; f 4 720/800/880 FREQ at PVIN; clock_low_kHz 4 230/270/300 FREQ at 33 % of PVIN; dmax 4 /85/; toff 4 100/200/300; ton 4 /60/; ss 4 2.5//40; lim 4 9.2/10/10.8 2.21 kohm at ILIM; hs 4 /18/; ls 4 /18/; tsd 5 /150/; tsdh 5 /15/; io 1 //8""",
 'Ta 25 C, VIN 12 V, VOUT 5 V',('f_SW = 800 kHz*R3/(R3 + R4), R4 from PVIN to FREQ, R3 from FREQ to AGND','p. 22','270 to 800 kHz; 800 kHz with FREQ at PVIN. The sheet calls the result estimated.'),divider(.6,22,10,1.37),limit=None,printed='MIC28517T-E/PHA',family='MIC28517',more=dict(current_limit_setting=dict(expr='R_CL = (I_LIM + dI_L/2)*R_DS(on)/I_CL, R_CL from ILIM to SW, I_LIM the load current limit, R_DS(on) 18 mohm of the lower MOSFET, I_CL 96 uA',src='ds',loc='p. 22 eq. 5-4',check='computed: 10 A, 3.57 A of ripple: 2.21 kohm; the table gives 10 A with 2.21 kohm')),
 notes=['The current limit row does not say whether it is the peak or the valley of the inductor current; the limit is sensed on the lower switch (p. 22).','The pin table names a range up to 75 V for PVIN; the operating ratings and this record hold 70 V.'])
VI = 'Vishay'
S46 = {str(i):n for i,n in enumerate('VCIN PGOOD EN BOOT PHASE PHASE VIN VIN PGND PGND PGND SW SW SW GL VDRV PGND ULTRASONIC SS VSNS COMP VFB AGND fSW ILIMIT VDD MODE AGND VIN PGND'.split(),1)}
for m,io,lim,r in (('SiC461ED-T1-GE3',10,'10.4/13/15.6',60),('SiC463ED-T1-GE3',4,'4.8/6/7.2',40),('SiC464ED-T1-GE3',2,'3.2/4/4.8',60)):
    lc(m,'C3191905',VI,'Rev. R',f'4.5 to 60 V input, {io} A synchronous buck, 100 kHz to 2 MHz by a resistor, constant on-time control with external compensation, ultrasonic and power-save modes, PowerPAK MLP55-27L',S46,dict(name='PowerPAK MLP55-27L, pads 28 to 30 for AGND, VIN and PGND',loc='pins from p. 2'),
     f"""vin 4 4.5//60; vabs 3 -0.3//66; sw 3 -0.3//66; tja 3 -40//150; tj 4 -40//125; ja 3 /12/; jc 3 /2/; ish 4 /4/8; iq 4 /235/325 not switching, VFB above 0.8 V; ref 4 792/800/808 *0.001; gm 4 /0.3/ *1000; ton 4 /90/110; toff 4 190/250/310; clock_light_load_min_kHz 4 20// ultrasonic mode on; iss 4 3/5/7; lim 5 {lim} {r} kohm at ILIMIT; uvr 4 4/4.25/4.5 VDD; uvh 4 /225/ *0.001 VDD; tsd 5 /150/; tsdh 5 /35/; enr 5 /1.35/; enf 5 /1.2/; io 1 //{io}""",
     'TJ -40 to 125 C, VIN 48 V',('R_fSW = V_OUT/(f_SW*190e-12), R_fSW from fSW to AGND','p. 11','computed: 5 V, 500 kHz: 52.6 kohm'),('R_FB_H = R_FB_L*(V_OUT - 0.8 V)/0.8 V, R_FB_H from the output to VFB, R_FB_L (10 kohm at most) to AGND','p. 11','computed: 52.3 kohm, 10 kohm: 4.98 V'),limit='valley',
     why={'clock_kHz':'Set by a resistor; the sheet gives the range (clock_range_kHz) and no row at one resistor.'},printed=m,family='SiC461, SiC462, SiC463, SiC464')
for m,vmin,mode in (('SiC431AED-T1-GE3','4.5','ultrasonic'),('SiC431BED-T1-GE3','4.5','power save'),('SiC431CED-T1-GE3','3','ultrasonic, 5 V from outside'),('SiC431DED-T1-GE3','3','power save, 5 V from outside')):
    lc(m,'C2071422',VI,'Rev. D',f'{vmin} to 24 V input, 24 A synchronous buck, 6/2 mohm switches, 300 kHz to 1 MHz by a resistor, constant on-time control, light-load mode: {mode}, PowerPAK MLP44-24L',
     {str(i):n for i,n in enumerate('VIN VIN PGND PGND SW SW SW SW SW GL GL VDRV PGND PGOOD VDD AGND FB VOUT EN MODE2 MODE1 VIN BOOT PHASE AGND VIN PGND GL'.split(),1)},dict(name='PowerPAK MLP44-24L, pads 25 to 28 for AGND, VIN, PGND and GL',loc='pins from p. 2'),
     f"""vin 3 {vmin}//24; vabs 3 -0.3//25; sw 3 -0.3//25; tja 3 -40//150; tj 3 -40//125; ja 3 /16/; jc 3 /2/; vout 3 0.6//20 also below 0.9 times VIN; uvr 4 3.3/3.6/3.9 VDD; uvh 4 /300/ *0.001 VDD; ish 4 /0.5/3; iq 4 /50/120 not switching, FB above 0.6 V; ref 4 594/600/606 *0.001; ton 4 /50/65; toff 4 205/250/305; hs 4 /6/; ls 4 /2/; lim 4 /32/ 499 kohm at MODE2, tolerance 20 %; tsd 4 /150/; tsdh 4 /25/; enh 4 1.6//; enl 4 //0.4; ss 4 1.8/3/4.2 MODE2 resistor to AGND; io 2 //24""",
     'TJ -40 to 125 C, VIN 12 V',('f_SW = 300, 500, 750 or 1000 kHz with 51, 100, 200 or 499 kohm at MODE1, to AGND for the light-load mode, to VDD for continuous conduction','p. 7 Table 1','Four steps; the sheet gives no limits of the frequency.'),('R_FB_H = R_FB_L*(V_OUT - 0.6 V)/0.6 V, R_FB_H from the output to FB, R_FB_L (10 kohm at most) to AGND','p. 16','computed: 45.3 kohm, 10 kohm: 3.32 V'),limit='valley',
     why={'clock_kHz':'One of four steps by a resistor (clock_range_kHz); the sheet gives no tolerance.'},printed=m,family='SiC431')
lc('SiC401ACD-T1-GE3','C143049',VI,'Rev. E','3 to 17 V input, 15 A synchronous buck, up to 1 MHz by a resistor, constant on-time control, ultrasonic power-save mode, linear regulator, PowerPAK MLP32-55G',
 {str(i):n for i,n in enumerate('FB VOUT VDD AGND FBL VIN SS BST VIN VIN VIN NC LXBST NC PGND PGND PGND PGND PGND PGND PGND PGND LX LX LX PGOOD ILIM LXS EN/PSV AGND tON ENL'.split(),1)},dict(name='PowerPAK MLP32-55G, pads for AGND, VIN and LX',loc='pins from p. 3'),
 """vin 5 3//17; vabs 4 -0.3//20; sw 4 -0.3//20; tj 4 //150 maximum junction temperature; ja 4 /50/ IC section; vout 4 0.6// highest: 0.75 times VIN; ish 5 /10/20 VIN 17 V; iq 5 /0.3/ *1000 VDD supply, power-save mode, no load; ref 5 0.594/0.600/0.606; clock_max_kHz 5 //1000; on_time_133k_ns 5 999/1110/1220 VOUT 5 V, 133 kohm; f 5 /300/ VOUT 5 V, 133 kohm at tON; ton 5 /80/; toff 5 /250/; iss 5 /3/; uvr 5 2.5//3 VDD; uvf 5 2.4//2.9 VDD; lim 6 12.75/15/17.25 3945 ohm at ILIM; tsd 6 /150/; io 11 //15""".replace('; io 11 //15',''),
 'VIN 12 V, VDD 5 V, limits from -40 to 85 C',('R_tON = 1/(25 pF*f_SW) with VDD above 3.6 V, R_tON from tON to AGND','p. 15','computed: 300 kHz: 133 kohm, the table row'),divider(.6,15,45.3,10,'R1 from VOUT to FB, R2 from FB to AGND; half the ripple adds to it'),limit='valley',printed='SiC401ACD-T1-GE3',family='SiC401A, SiC401B')
# --- onsemi: the maker's own sheets ------------------------------------------------------------------------------------------------
ON = 'onsemi'
PFM = {'clock_kHz':'No fixed clock: pulse-frequency control with a longest on time (on_time_max_us) and a shortest off time (off_time_min_ns).','equations.clock_setting':'No fixed clock: pulse-frequency control.','on_time_min_ns':'Not in the data sheet; it gives the longest on time (on_time_max_us).'}
END = ['The first page is marked as discontinued.']
SO8 = dict(name='SOIC-8',loc='pins from the pin table')
TSOP5 = dict(name='TSOP-5 (SOT-23-5)',loc='pins from the pin table')
def osemi(m,f,rev,*a,**k):
    lc(m,'onsemi/'+f,ON,rev,*a,printed=k.pop('printed',m),family=k.pop('family',re.match(r'[A-Z]+\d+',m)[0]),**k)
osemi('NCP1521BSNT1G','ncp1521b','Rev. 8','2.7 to 5.5 V input, 600 mA synchronous buck, 400/400 mohm switches, 1.5 MHz, light-load mode, TSOP-5','VIN GND EN FB LX',TSOP5,
 """vin 4 2.7//5.5; vabs 3 //7.0 all pins; tj 3 -40//125; ja 3 /300/ recommended soldering footprint; iq 4 /30/45 light-load mode, not switching; ish 4 /0.2/1.5; uvf 4 2.2/2.4/2.55; enh 4 1.2//; enl 4 //0.4; ref 4 /0.6/; vout 4 0.9//3.3; lim 4 /1200/ *0.001; f 4 1.3/1.5/1.8 *1000; dmax 4 //100; tss 4 /320/500; tsd 4 /160/; tsdh 4 /25/; hs 4 /400/; ls 4 /400/""",
 'Ta 25 C, VIN 3.6 V, VOUT 1.2 V, limits from -40 to 85 C',fixed('1.5 MHz',4),divider(.6,2,100,100,'R1 from the output to FB, R2 from FB to GND, from the drawing'),gaps='on_time_min_ns',notes=END)
osemi('NCP1529ASNT1G','ncp1529','Rev. 7','2.7 to 5.5 V input, 1 A synchronous buck, 400/300 mohm switches, 1.7 MHz, light-load mode, TSOP-5','EN GND SW VIN FB',TSOP5,
 """vin 5 2.7//5.5; vabs 4 //7.0 all pins; tj 4 -40//150 junction operating temperature; ja 4 /300/ TSOP-5; theta_ja_recommended_layout_K_W 4 /110/ TSOP-5; iq 5 /28/39 not switching, no load; ish 5 /0.3/1.0; uvf 5 2.2/2.4/2.55; uvh 5 /100/ *0.001; enh 5 1.2//; enl 5 //0.4; ref 5 /0.6/; vout 5 0.9//3.3; io 5 1//; f 5 1.2/1.7/2.2 *1000; dmax 5 //100; tss 5 /310/500; hs 5 /400/; ls 5 /300/; lim 5 /1.6/; tsd 5 /180/; tsdh 5 /40/""",
 'Ta 25 C, VIN 3.6 V, VOUT 1.2 V, limits from -40 to 85 C',fixed('1.7 MHz',5),divider(.6,12,100,100,'R1 from the output to FB, R2 from FB to GND'),gaps='on_time_min_ns',notes=END)
osemi('NCP1532MUAATXG','ncp1532','Rev. 7','2.7 to 5.5 V input, dual synchronous buck, 400/300 mohm switches, 2.25 MHz, light-load mode or synchronisation, power-on reset, UDFN10','FB1 EN1 VIN SW1 GND MODE/SYNC SW2 POR EN2 FB2',dict(name='UDFN10, exposed pad (power ground)',loc='pins from the pin table'),
 """vin 5 2.7//5.5; vabs 4 //7.0 all pins; tj 4 -40//150 junction operating temperature; ja 4 /200/; theta_ja_recommended_layout_K_W 4 /40/; iq 5 /50/70 not switching, no load; ish 5 /0.3/1.0; uvf 5 2.2/2.4/2.55; uvh 5 /100/ *0.001; enh 5 1.2//; enl 5 //0.4; ref 5 /0.6/; vout 5 0.9//3.3; f 5 1.8/2.25/2.7 *1000; clock_sync_MHz 5 1.8//3.0; dmax 5 //100; tss 5 /230/350; hs 6 /400/; ls 6 /300/; lim 6 1.2/1.6/; tsd 6 /180/; tsdh 6 /40/""",
 'Ta 25 C, VIN 3.6 V, VOUT 1.2 V, limits from -40 to 85 C',fixed('2.25 MHz',5,'MODE/SYNC takes a clock of 1.8 to 3.0 MHz.'),divider(.6,13,100,100,'R1 from the output to FB, R2 from FB to GND, for each output'),gaps='on_time_min_ns',notes=END)
osemi('NCP1597BMNTWG','ncp1597b','Rev. 3','4.0 to 5.5 V input, 2 A synchronous buck, 140/90 mohm switches, 1 MHz, DFN10','EN VCC VCCP AGND FB NC LX LX PGND PGND',dict(name='DFN10, exposed pad',loc='pins from the pin table'),
 """vin 4 4.0//5.5; vabs 3 //6.5; tja 3 -40//150; ja 3 /68.5/ 1 square inch of 1 oz copper; uvr 4 3.2/3.5/3.8; uvh 4 /335/ *0.001; iq 4 /1.7/2.0 *1000 VIN 5 V, not switching; ish 4 /1.8/3.0; ref 4 0.788/0.800/0.812; dmax 4 82/85/; ton 4 /50/; lim 4 2.7/3.9/4.3 in regulation; current_limit_soft_start_A 4 4.0/5.3/6.1; f 4 0.87/1.0/1.13 *1000; hs 4 /140/200; ls 4 /90/125; enh 4 1.4//; enl 4 //0.4; ss 4 /1.0/; tsd 4 /185/; tsdh 4 /30/; io 1 //2""",
 'TJ 25 C, VIN 4.0 to 5.5 V, VOUT 1.2 V, limits for Ta -40 to 85 C',fixed('1 MHz',4),('V_OUT = 0.8 V*(R1 + R2)/R2, R1 from the output to FB, R2 from FB to GND','p. 11','computed: 5 kohm, 10 kohm: 1.2 V'),why={'tj_max_C':'Only the absolute maximum of 150 C is given.'},notes=['The first page is marked as last shipments.'])
osemi('NCP1599MNTWG','ncp1599','Rev. 2','3.0 to 5.5 V input, 3 A synchronous buck, 140/90 mohm switches, 1 MHz, external compensation, DFN6','FB GND LX VCCP VCC COMP',dict(name='DFN6, exposed pad',loc='pins from the pin table'),
 """vin 5 3.0//5.5; vabs 3 //6.5; tja 3 -40//150; ja 3 /68.5/; uvr 5 2.3/2.75/2.99; uvh 5 /500/ *0.001; iq 5 /1.8/2.2 *1000 VIN 5 V, not switching; ref 5 0.788/0.800/0.812; gm 5 /1000/; dmax 5 82//; ton 5 //50; gcs 5 /5.0/; lim 5 3.83/4.18/4.54 VIN 4.0 to 5.5 V; f 5 0.87/1.0/1.13 *1000; hs 5 /140/175; ls 5 /90/100; ss 5 /1.0/; tsd 5 /170/; tsdh 5 /40/; io 1 //3""",
 'TJ 25 C, VIN 3.0 to 5.5 V, VOUT 1.2 V, limits from -40 to 125 C',fixed('1 MHz',5),('R1 = R2*(V_OUT/0.8 V - 1), R1 from the output to FB, R2 from FB to GND','p. 3','computed: 1.2 V, R2 10 kohm: 5 kohm'),why={'tj_max_C':'Only the absolute maximum of 150 C is given.'},notes=END)
NCSW = 'SWC SWE CT GND CII VCC Ipk '
CT3 = ('C_T = 381.6e-6/f_osc - 343e-12','p. 9','computed: 150 kHz: 2.2 nF, the table row')
def ncsw(m,f,rev,summary,pin8,rows,cond,out,t,**k):
    osemi(m,f,rev,summary,NCSW+pin8,SO8,rows+f"""; ja 3 /180/ SOIC-8; f 4 110/150/190 CT 2.2 nF, TJ 25 C; current_sense_threshold_mV 4 165/200/235 between VCC and Ipk; switch_vce_V 4 /1.0/1.3 1.0 A; supply_mA 4 //7.0 VCC 5 to 40 V, switching; tsd 4 /160/; tsdh 4 /10/; switch_current_abs_max_A 3 //1.5; tj 3 {t}""",
          cond,CT3,out,limit=None,family=m[:7],
          why={'current_limit_A':'External: 200 mV across the user shunt between VCC and Ipk; see current_sense_threshold_mV and equations.current_limit_setting.','on_time_min_ns':'Not in the data sheet.','quiescent_uA':'The sheet gives only the supply current while switching (supply_mA).',},
          more=dict(current_limit_setting=dict(expr='R_SC = 0.20 V/I_pk(switch)',src='ds',loc='p. 9',check='computed: 1.33 A: 0.15 ohm')),**k)
VTH = ('V_OUT = V_TH*(R2/R1 + 1), V_TH 1.25 V, R2 from the output to CII, R1 from CII to GND','p. 9','computed: 3 kohm, 1 kohm: 5.0 V')
for m,t,acc in (('NCP3063DR2G','0//70','1.5'),('NCP3063BDR2G','-40//125','2')):
    ncsw(m,'ncp3063','Rev. 11','boost, buck or inverting regulator with a 40 V, 1.5 A Darlington switch, 150 kHz by a capacitor, comparator with a 1.25 V reference, SOIC-8','N.C.',f'vin 1 //40 operation up to 40 V input; vabs 3 //40; ref 4 /1.250/ tolerance {acc} %, TJ 25 C',f'TJ {t.replace("//"," to ")} C, VCC 5.0 V',VTH,t)
for m,t in (('NCP3064DR2G','0//70'),('NCP3064BDR2G','-40//125')):
    ncsw(m,'ncp3064','Rev. 9','boost, buck or inverting regulator with a 40 V, 1.5 A Darlington switch, 150 kHz by a capacitor, comparator with a 1.25 V reference, on/off input, SOIC-8','ON/OFF','vin 1 3.0//40; vabs 3 //42; ref 4 /1.25/ tolerance 1.5 %, TJ 25 C; enh 4 2.4//; enl 4 //0.8; ish 4 /85/100 TJ 25 C',f'TJ {t.replace("//"," to ")} C, VCC 5.0 V',
         ('V_OUT = V_TH*(R1/R2 + 1), V_TH 1.25 V, R1 from the output to CII, R2 from CII to GND','p. 9','computed: 3 kohm, 1 kohm: 5.0 V'),t)
ncsw('NCP3066DR2G','ncp3066','Rev. 9','boost, buck or inverting LED driver with a 40 V, 1.5 A Darlington switch, 150 kHz by a capacitor, 235 mV feedback, on/off input, SOIC-8','ON/OFF','vin 1 3.0//40; vabs 3 //42; ref 4 /235/ *0.001 LED current feedback, tolerance 5 %; enh 4 2.4//; enl 4 //0.8; ish 4 /85/120 TJ 25 C','TJ 0 to 85 C, VCC 5.0 V',
     ('I_LED = 0.235 V/R_sense, R_sense from CII to GND in series with the LEDs','p. 9','computed: 0.68 ohm: 346 mA'),'0//85')
osemi('NCP3135MNTXG','ncp3135','Rev. 2','2.9 to 5.5 V input, 5 A synchronous buck, 1.1 MHz, external compensation, voltage mode, 3 x 3 mm QFN16','EN NC PGD VBST SW SW SW PS COMP FB AGND VDD VIN VIN PGND PGND',dict(name='QFN16 3x3, exposed pad',loc='pins from the pin table'),
 """vin 4 2.9//5.5; vabs 4 //6.5; tja 4 -40//150; tj 4 -40//125; ja 4 /45/; uvr 5 /2.8/; uvh 5 /130/ *0.001; iq 5 /2.2/3.5 *1000 not switching; ish 5 //8.0 VDD; ref 5 594/600/606 *0.001 Ta -40 to 85 C; lim 5 6.9/7.2/8.1 upper switch, for four cycles, VIN 3.3 V, VOUT 1.5 V, 1 uH; current_limit_latch_A 5 7.0/8.1/; enr 6 1.1/1.18/1.30; f 6 0.99/1.1/1.21 *1000 continuous conduction; toff 6 /100/140; dmax 6 84/89/; ss 6 /1.0/; tsd 6 130/140/150; tsdh 6 /40/; io 1 //5""",
 'Ta 25 C, VDD and VIN 3.3 and 5.0 V, limits from -40 to 125 C',fixed('1.1 MHz',6),divider(.6,3,45.3,10,'R1 from the output to FB, R2 from FB to GND, from Figure 2'),gaps='on_time_min_ns')
osemi('NCP5007SNT1G','ncp5007','Rev. 6','2.7 to 5.5 V input, boost LED driver up to 22 V, 50 mA, 200 mV feedback, dimming at EN, TSOP-5','FB GND EN Vout Vbat',TSOP5,
 """vin 4 2.7//5.5; vabs 4 //6.0; output_abs_max_V 4 //28; ja 4 /250/; tj 4 -25//125; output_compliance_V 4 22/24.5/; io 4 50// *0.001 three LEDs, VIN 3.6 V, 22 uH; ish 4 /1.0/3.0 VIN 5.5 V; tsd 4 /160/; tsdh 4 /30/; enh 5 1.3//; enl 5 //0.4; ref 5 170/200/230 *0.001 LED current feedback; swr 5 /1.7/ *1000""",
 'Ta 25 C',None,('R1 = 200 mV/I_out, R1 from the LED string and FB to GND','p. 8 eq. 9','computed: 10 ohm: 20 mA'),
 why={'clock_kHz':'Varies with input, output, load and inductor (p. 6 eq. 8); the sheet gives no value in the table.','equations.clock_setting':'No fixed clock: the cycle is the charge time of the inductor to its peak current plus the discharge time.',
      'current_limit_A':'Not in the data sheet table.','quiescent_uA':'The sheet gives only the standby current.','on_time_min_ns':'Not in the data sheet.'},notes=END)
NC14 = 'CE OUT NC GND LX'
for s,lo,v,hi,i,imax,sk in (('30','2.925',3.0,'3.075',37,60,'100/130/'),('33','3.218',3.3,'3.383',37,60,'100/135/'),('50','4.875',5.0,'5.125',70,100,'100/160/')):
    osemi(f'NCP1400ASN{s}T1G','ncp1400a','Rev. 12',f'0.8 V start-up, {v} V fixed output boost up to 100 mA, internal switch, external Schottky, 180 kHz, TSOP-5',NC14,TSOP5,
     f"""vabs 4 //6.0 at OUT; ja 4 /250/; tj 4 -40//125; vout 5 {lo}/{v}/{hi} VIN 0.7 times VOUT, 10 mA; f 4 144/180/216; dmax 4 68/75/82; start_V 4 /0.8/0.95 no load; ss 4 0.5/2.0/; switch_voltage_limit_V 4 0.65/0.8/1.0; switch_sink_mA 4 {sk} 0.4 V at LX; enh 5 0.9//; enl 5 //0.3; iq 5 /7.0/15 VOUT 0.5 V above its setting; supply_switching_uA 5 /{i}/{imax} VOUT 0.96 times its setting; ish 5 /0.6/1.5 Ta -40 to 85 C""",
     'Ta 25 C',fixed('180 kHz',4),(f'V_OUT = {v} V fixed','p. 5 output voltage','The last two digits before T1G name the voltage.'),gaps='on_time_min_ns',limit=None,family='NCP1400A',
     why={'vin_V':'The table gives the start-up voltage (start_V) and no operating range of the input.','reference_V':'Fixed output voltage; see vout_V.','current_limit_A':'The switch is limited by its voltage (switch_voltage_limit_V), not by a current in the table.'})
for s,lo,v,hi,i,imax,sk in (('30','2.925',3.0,'3.075',42,60,'130/190/'),('33','3.218',3.3,'3.383',45,60,'130/200/'),('50','4.875',5.0,'5.125',70,100,'130/215/')):
    osemi(f'NCP1402SN{s}T1G','ncp1402','Rev. 10',f'0.8 V start-up, {v} V fixed output boost up to 200 mA, internal switch, external Schottky, pulse-frequency control, TSOP-5',NC14,TSOP5,
     f"""vabs 4 //6.0 at OUT; ja 4 /250/; tj 4 -40//125; vout 5 {lo}/{v}/{hi}; on_time_max_us 5 3.6/5.5/7.6; toff 5 1.0/1.45/1.9 *1000; dmax 5 70/78/85; start_V 5 /0.8/0.95 no load; hold_V 5 0.3// no load; ss 5 0.3/2.0/; switch_voltage_limit_V 5 0.45/0.65/0.9; switch_sink_mA 5 {sk} 0.4 V at LX; enh 5 0.9//; enl 5 //0.3; iq 5 /13/15 VOUT 0.5 V above its setting; supply_switching_uA 5 /{i}/{imax} VOUT 0.96 times its setting; ish 5 /0.6/1.0 Ta -40 to 85 C""",
     'Ta 25 C',None,(f'V_OUT = {v} V fixed','p. 5 output voltage','The last two digits before T1G name the voltage.'),limit=None,family='NCP1402',
     why={'vin_V':'The table gives the start-up and the hold voltage and no operating range of the input.','reference_V':'Fixed output voltage; see vout_V.','current_limit_A':'The switch is limited by its voltage (switch_voltage_limit_V), not by a current in the table.',**PFM})
osemi('NCP1403SNT1G','ncp1403','Rev. 7','1.2 to 5.5 V supply, boost up to 15 V, internal switch, external Schottky, pulse-frequency control, TSOP-5','CE FB VDD GND LX',TSOP5,
 """vin 4 1.2//5.5; vabs 3 -0.3//6.0; sw 3 -0.3//16.0; ja 3 /250/; tj 3 -40//150 junction operating temperature; toff 4 0.8/1.3/1.5 *1000; on_time_max_us 4 4.0/6.0/8.4; dmax 4 75/83/91; start_V 4 /1.3/1.8 no load; ss 4 0.5/10/; switch_sink_mA 4 100/130/ 0.4 V at LX; switch_voltage_limit_V 4 0.55/0.75/1.0; enh 4 0.9//; enl 4 //0.3; ref 4 0.76/0.8/0.84; supply_switching_uA 4 /130/200 FB 0 V; iq 4 /19/25 not switching; ish 4 /0.3/0.8 VDD 5.0 V""",
 'Ta 25 C, VDD 3.0 V, VOUT 15 V',None,('V_OUT = 0.8 V*(R_FB1/R_FB2 + 1), R_FB1 from the output to FB, R_FB2 from FB to GND','p. 2','computed: 200 kohm, 11.3 kohm: 15.0 V'),limit=None,
 why={'current_limit_A':'The switch is limited by its voltage (switch_voltage_limit_V), not by a current in the table; Figure 11 (p. 6) shows the current against the input voltage.',**PFM},notes=END)
osemi('NCP1406SNT1G','ncp1406','Rev. 6','1.4 to 5.5 V supply, boost up to 25 V, internal 0.7 ohm switch, external Schottky, pulse-frequency control, TSOP-5','CE FB VDD GND LX',TSOP5,
 """vin 5 1.4//5.5; vabs 4 -0.3//6.0; sw 4 -0.3//27; ja 4 /250/; tj 4 -40//150 junction operating temperature; toff 5 0.08/0.13/0.20 *1000; on_time_max_us 5 0.58/0.90/1.40; dmax 5 84/90/96; start_V 5 /1.8/2.0 no load; ss 5 /3.0/8.0; swr 5 /0.7/ *1000 VDD 5.0 V; lim 5 /0.80/; enh 5 0.9//; enl 5 //0.3; uvf 5 /1.0/1.3; ref 5 1.178/1.190/1.202 Ta 25 C; supply_switching_mA 5 /0.7/1.5 FB 0 V; iq 5 /15/25 not switching; ish 5 /0.3/1.3 VDD 5.0 V; tsd 5 /140/; tsdh 5 /10/""",
 'Ta 25 C, VDD 3.0 V, VOUT 25 V, limits from -40 to 85 C',None,('V_OUT = 1.19 V*(R1/R2 + 1), R1 from the output to FB, R2 from FB to GND','p. 3','computed: 620 kohm, 110 kohm: 7.9 V'),why=PFM)
B14 = """toff {p} /0.12/0.22 *1000 FB 1.0 V; on_time_max_us {p} 0.46/0.72/1.15 FB 1.0 V"""
for m,f,rev,pkg,pins,ja,io,note in (('NCP1421DMR2G','ncp1421','Rev. 8','Micro8 (MSOP-8)','FB LBI/EN LBO REF BAT GND LX OUT',240,600,None),('NCP1422MNR2G','ncp1422','Rev. 5','DFN-10, exposed pad','FB LBI/EN LBO NC REF BAT GND LX NC OUT',68.5,800,['The first page says: not recommended for new design.'])):
    osemi(m,f,rev,f'1.0 to 5.0 V input, {io} mA synchronous boost up to 5.0 V, 0.3/0.3 ohm switches, pulse-frequency control, low-battery detector, {pkg.split(",")[0]}',pins,dict(name=pkg,loc='pins from the pin table'),
     f"""vin 4 1.0//5.0; vabs 3 -0.3//5.5; ja 3 /{ja}/; tj 3 -40//150 junction operating temperature; vout 4 1.5//5.0; ref 4 1.192/1.200/1.208 Ta 25 C; swr 4 /0.3/ *1000; rectifier_mohm 4 /0.3/ *1000; lim 4 /1.5/; iq 4 /8.5/14 into OUT, FB 1.4 V; quiescent_input_uA 4 /1.3/{3 if ja==240 else 3.0} into BAT, 1.8 V; {B14.format(p=4)}; ss 4 /1.5/20 VIN 2.5 V, VOUT 5.0 V; ish 4 /50/ *0.001 into BAT, 3.3 V; enf 4 0.35/0.5/0.67 LBI/EN, Ta 25 C; tsd 4 //145; tsdh 4 /30/; io 1 //{io} *0.001 VIN 2.5 V, VOUT 3.3 V""",
     'Ta 25 C, VOUT 3.3 V, limits from -40 to 85 C',None,('R1 = R2*(V_OUT/V_REF - 1), V_REF 1.20 V, R1 from the output to FB, R2 from FB to GND','p. 11','computed: 3.3 V, R2 200 kohm: 350 kohm'),why=PFM,**(dict(notes=note) if note else {}))
osemi('NCP1423DMR2G','ncp1423','Rev. 9','0.8 V to VOUT input, synchronous boost up to 3.3 V, 200 mA from 2.5 V, 0.3/0.6 ohm switches, pulse-frequency control, low-battery detector, Micro10','EN REF FB GND OUT BAT LX ADEN LBI LBO',dict(name='Micro10 (MSOP-10)',loc='pins from the pin table'),
 """vin 3 0.8// highest: VOUT; vabs 2 -0.3//6.0; ja 2 /250/; tj 2 -40//150 junction operating temperature; vout 3 1.8//3.3; start_V 3 /0.85/0.90; ref 3 0.493/0.500/0.508 Ta 25 C; swr 3 /0.3/0.45 *1000; rectifier_mohm 3 /0.6/0.8 *1000; lim 3 /1.2/; iq 3 /9.0/12 into OUT, FB 0.7 V; quiescent_input_uA 3 /2.0/3.0 into BAT, 1.2 V; ish 3 /0.5/1.5 into BAT, 3.3 V; on_time_max_us 3 1.15/1.4/2.8 FB 0 V; toff 3 80/200/350 FB 0 V; io 3 200// *0.001 VIN 2.5 V; ss 3 /2.0/8.0 VIN 1.2 V; enf 3 0.34/0.50/0.68 VBAT 1.2 V; tsd 3 //145; tsdh 3 /30/""",
 'Ta 25 C, VOUT 3.3 V, limits from -40 to 85 C',None,('V_OUT = 0.5 V*(1 + R1/R2), R1 from the output to FB, R2 from FB to GND','p. 11','computed: 560 kohm, 100 kohm: 3.3 V'),why=PFM)
EXTL = lambda t:{'current_limit_A':t,'on_time_min_ns':'Not in the data sheet.'}
osemi('NCP1034DR2G','ncp1034','Rev. 15','synchronous buck controller for a bus up to 100 V, external N-MOSFETs, 25 to 500 kHz by a resistor, voltage mode, SOIC-16','OCset FB COMP SS/SD SYNC PGND LDRV DRVVCC VB HDRV VS VCC OCIN GND RT UVLO',dict(name='SOIC-16',loc='pins from the pin table'),
 """vin 5 //100 converter input; vcc_V 5 10//18; ja 5 /130/; tja 5 -40//150; tj 5 -40//125; fr 5 25//500; ref 6 /1.25/ tolerance 1.5 %; iq 6 /2.0/3.0 *1000 VCC, not switching, 10 kohm at RT; uvr 6 7.9/8.9/9.8 VCC; uvf 6 7.3/8.2/9.0 VCC; enr 6 1.19/1.25/1.31 UVLO; enf 6 1.10/1.15/1.20 UVLO; f 6 170/200/230 20 kohm at RT; clock_10k_kHz 6 320/375/430 10 kohm at RT; ton 6 //200 200 kHz; dmax 6 80// 400 kHz; gm 7 1500/3150/4000; iss 7 15/20/25; dead_time_ns 7 30/60/120""",
 'VCC 12 V, limits from -40 to 125 C',('f_SW from the curve against R_T, R_T from RT to GND','p. 12 Figure 20','No formula in the sheet; the table gives 20 kohm: 200 kHz and 10 kohm: 375 kHz.'),divider(1.25,13,30,10,'R1 from the output to FB, R2 from FB to GND'),limit=None,
 why={'current_limit_A':'External: the drop across the lower MOSFET is compared through a divider at OCset; see equations.current_limit_setting.'},
 more=dict(current_limit_setting=dict(expr='R7 = R8/(3.56*R_DS(on)*I_pk), R8 10 kohm',src='ds',loc='p. 17 eq. 17',check='computed: 10 mohm, 20 A: 14.0 kohm')))
DV8 = ('R2 = R1*V_REF/(V_OUT - V_REF), V_REF 0.8 V, R1 from the output to FB, R2 from FB to GND','p. 9','computed: 3.3 V, R1 30 kohm: 9.6 kohm')
P158 = 'BST TG GND BG VCC FB COMP/DIS PHASE'
OC1 = dict(current_limit_setting=dict(expr='I_OCth = I_OCSET*R_OCSET/R_DS(on)',src='ds',loc='p. 7 eq. 1',check='computed: 10 uA, 20 kohm, 10 mohm: 20 A'))
OCW = EXTL('External: the drop across the lower MOSFET against a threshold of 50 to 550 mV set by a resistor at BG; see equations.current_limit_setting.')
osemi('NCP1579DR2G','ncp1579','Rev. 5','synchronous buck controller for 4.5 to 13.2 V supply, external N-MOSFETs, 275 kHz, voltage mode, SOIC-8',P158,SO8,
 """vin 4 4.5//13.2 VCC; vabs 3 //15 VCC; ja 3 /165/; jc 3 /45/; tj 3 0//125; iq 4 1.0//8.0 *1000 VCC 13.2 V, not switching; uvr 4 3.8//4.2; uvh 4 300/370/440 *0.001; ref 4 784/800/816 *0.001; f 4 233/275/317; dmax 4 70/75/80; gm 4 3.0//4.4 *1000; iss 4 7.0//14; overcurrent_set_uA 4 /10/""",
 'Ta 0 to 70 C, VCC 4.5 to 13.2 V',fixed('275 kHz',4),DV8,limit=None,why=OCW,more=OC1,notes=END)
for m,f in (('NCP1587DR2G','250/275/300'),('NCP1587ADR2G','180/200/220')):
    osemi(m,'ncp1587','Rev. 6',f'synchronous buck controller for 4.5 to 13.2 V supply, external N-MOSFETs, {f.split("/")[1]} kHz, voltage mode, SOIC-8',P158,SO8,
     f"""vin 4 4.5//13.2 VCC; vabs 3 //15 VCC; ja 3 /165/; jc 3 /45/; tj 3 0//125; iq 4 1.0//8.0 *1000 VCC 13.2 V, not switching; uvr 4 3.8//4.2; uvh 4 /350/ *0.001; ref 4 792/800/808 *0.001; f 4 {f}; dmax 4 70/75/80; gm 4 3.0//4.4 *1000; iss 4 8.49/11/13.3""",
     'Ta 0 to 70 C, VCC 4.5 to 13.2 V',fixed(f.split('/')[1]+' kHz',4),DV8,limit=None,why=OCW,more=OC1,notes=END)
for m,f in (('NCP1589AMNTWG','270/300/330'),('NCP1589BMNTWG','540/600/660')):
    osemi(m,'ncp1589a','Rev. 5',f'synchronous buck controller for 4.5 to 13.2 V supply, external N-MOSFETs, {f.split("/")[1]} kHz, voltage mode, power good, DFN10','BOOT LX UG LG GND VCC COMP/DISB FB VOS PGOOD',dict(name='DFN10, exposed pad',loc='pins from the pin table'),
     f"""vin 4 4.5//13.2 VCC; vabs 3 //15 VCC; ja 3 /165/; jc 3 /45/; tj 3 0//150; {'iq 4 1.0//8.0 *1000 VCC 13.2 V, not switching; ' if m[7]=='A' else ''}uvr 4 3.8/4.0/4.2; uvf 4 3.4/3.6/3.8; ref 4 0.7936/0.8/0.8064; f 4 {f}; dmax 4 70/75/80; ss 4 3.0//7.0""",
     'Ta 0 to 70 C, VCC 4.5 to 13.2 V',fixed(f.split('/')[1]+' kHz',4),('R4 = R1*V_REF/(V_OUT - V_REF), V_REF 0.8 V, R1 from the output to FB, R4 from FB to GND','p. 8','computed: 1.65 V, R1 4.12 kohm: 3.878 kohm, the result on p. 9'),limit=None,
     why=dict(EXTL('External: the drop across the lower MOSFET against 10 uA times the resistor at LG; see equations.current_limit_setting.'),**({} if m[7]=='A' else {'quiescent_uA':'The row of the table names only the NCP1589A.'})),more=dict(current_limit_setting=dict(expr='I_OC = 10 uA*R_OCSET/R_DS(on), R_OCSET 5 to 55 kohm from LG to GND; 640 mV without it',src='ds',loc='p. 6',check='computed: 10 kohm: 100 mV, the example of the sheet')),notes=END)
osemi('NCP1580DR2G','ncp1580','Rev. 4','synchronous buck controller for 4.5 to 13.2 V supply, external N-MOSFETs, 350 kHz, voltage mode, SOIC-8','BST TG GND BG VCC FB COMP PHASE',SO8,
 """vin 4 4.5//13.2 VCC; vabs 3 //15 VCC; jc 3 /45/; tj 3 -40//150 junction operating temperature; iq 4 /1.0/1.75 *1000 not switching; uvr 4 3.85/4.2/; uvh 4 /0.5/; ref 4 0.788/0.800/0.812 Ta 0 to 70 C; f 4 288/350/412; dmax 4 85/90/95; ton 4 50/100/150; ss 4 1.0/2.0/3.0; tsd 4 /160/""",
 'Ta -40 to 85 C, VCC 4.5 to 13.2 V',fixed('350 kHz',4),('R2 = R1*V_REF/(V_OUT - V_REF), V_REF 0.8 V, R1 from the output to FB, R2 from FB to GND','p. 9','computed: 3.3 V, R1 30 kohm: 9.6 kohm'),limit=None,
 why={'current_limit_A':'The sheet names no over-current circuit.','theta_ja_K_W':'The table gives only the resistance to the case; Figure 16 (p. 10) shows the one to the air against the copper area.'})
# --- Offline and current-mode PWM controllers, resonant half-bridge controllers: onsemi and ST, sheets from the LCSC listing --------
OPTO = 'The output is set outside, through an optocoupler at the feedback pin.'
RSENSE = lambda v:dict(current_limit_setting=dict(expr=f'I_pk(max) = {v} V/R_S',src='ds',loc='current sense threshold of the table',check=f'computed: 0.5 ohm: {sig(float(v)/.5,3)} A'))
SHUNT = lambda v:f'External: the limit is {v} V across the user shunt in the source of the MOSFET; see current_sense_threshold_mV and equations.current_limit_setting.'
P384 = 'COMP VFB CS RT/CT GND OUTPUT VCC VREF'
F384 = ('f = 1/(R_T*C_T*ln(((V_valley - V_ref)/(V_peak - V_ref))*((R_T*I_dis + V_peak - V_ref)/(R_T*I_dis + V_valley - V_ref)))), V_valley 1.2 V, V_peak 2.8 V, V_ref 5 V, I_dis 8.3 mA','p. 8 eq. 5','computed: 10 kohm, 3.3 nF: 52 kHz, the table row')
O384 = lambda p:('V_OUT = 2.5 V*(1 + R1/R2) in a circuit without isolation, R1 from the output to VFB, R2 from VFB to GND',f'p. {p} voltage feedback input','computed: 11.2 kohm, 2.94 kohm: 12.0 V')
def uc384(m,file,maker,rev,half,rows,cond,clock,page,loc,**k):
    x, c2 = m[5], m[2]=='2'                       # last digit of the type; the UC284x column of the table
    hi = x in '24'
    v5, fb = ('4.95/5.0/5.05','2.45/2.5/2.55') if c2 else ('4.9/5.0/5.1','2.42/2.5/2.58')
    on = ('15/16/17' if c2 else '14.5/16/17.5') if hi else '7.8/8.4/9.0'
    off = ('9.0/10/11' if c2 else '8.5/10/11.5') if hi else '7.0/7.6/8.2'
    if maker=='STMicroelectronics':
        v5, fb, off = (t.replace('5.0/','5.00/').replace('4.9/','4.90/').replace('/5.1','/5.10') if t==v5 and not c2 else t.replace('/5.0/','/5.00/').replace('/2.5/','/2.50/').replace('9.0/10','9/10') for t in (v5,fb,off))
    lc(m,file,maker,rev,f'current-mode PWM controller for an external MOSFET, {"50" if half else "96"} % duty, starts at {"16" if hi else "8.4"} V, {"-25 to 85" if c2 else "0 to 70"} C, clock by a resistor and a capacitor to 500 kHz, SOIC-8',P384,dict(name='SOIC-8',loc='pins from p. '+loc),
       rows.format(v5=v5,fb=fb,on=on,off=off),cond.format('-25 to 85' if c2 else '0 to 70'),clock,O384(page),limit=None,family=m[:7],
       why={'vin_V':'The table gives the start threshold, the lowest operating voltage and the clamp; VCC is limited by a zener diode (vcc_zener_V).','current_limit_A':SHUNT('1.0'),'on_time_min_ns':'Not in the data sheet; it gives the delay from the sense input to the output (sense_delay_ns).'},
       more=RSENSE('1.0'),**k)
ROW384 = """; reference_output_V {a} {{v5}} VREF pin, 1 mA; {f} {a} 49/52/55; {f2} {a} 225/250/275 6.2 kohm, 1.0 nF; oscillator_discharge_mA {d} 7.8/8.3/8.8; ref {d} {{fb}}; current_sense_gain_V_V {b} 2.85/3.0/3.15; current_sense_threshold_mV {b} 0.9/1.0/1.1 *1000; sense_delay_ns {b} /150/300; uvr {b} {{on}}; uvf {b} {{off}}; dmax {c} {dm}; startup_uA {e} /0.3/0.5 *1000; iq {e} /12/17 *1000; vcc_zener_V {e} 30/36/ 25 mA"""
C384 = 'Ta 25 C, VCC 15 V, 10 kohm, 3.3 nF, limits from {} C'
for m,f in (('UC2842BD1R2G','C16414'),('UC3842BD1R2G','C16414'),('UC2843BD1R2G','C16414'),('UC3843BD1R2G','C16414')):
    uc384(m,f,ON,'Rev. 17',False,'vabs 2 //30 zero series impedance; ja 2 /178/ SOIC-8; tj 2 //150 operating junction temperature'+ROW384.format(a=3,b=4,c=4,d=3,e=4,dm='94/96/',f='f',f2='clock_6k2_1n_kHz'),C384,F384,3,'5')
for m,f in (('UC2844BD1R2G','C98715'),('UC3844BD1R2G','C98715'),('UC2845BD1R2G','C98715'),('UC3845BD1R2G','C98715')):
    uc384(m,f,ON,'Rev. 11',True,'vabs 2 //36 zero series impedance; ja 2 /178/ SOIC-8; tj 2 //150 operating junction temperature'+ROW384.format(a=2,b=3,c=4,d=3,e=4,dm='47/48/50',f='oscillator_kHz',f2='oscillator_6k2_1n_kHz'),C384,
          ('f_SW = 0.86/(R_T*C_T), half of the oscillator f_osc = 1.72/(R_T*C_T), for R_T above 5 kohm','p. 4 Figure 2, p. 5 pin RT/CT','computed: 10 kohm, 3.3 nF: the oscillator runs at 52 kHz, the table row, and the output switches at 26 kHz'),3,'1',printed=m[:5]+'x'+m[6:],derived={'clock_kHz':dict(min=24.5,typ=26.,max=27.5,cond='10 kohm, 3.3 nF, TJ 25 C',src='ds',loc='p. 2 oscillator frequency, p. 1 flip-flop',method='computed',note='half of oscillator_kHz: the flip-flop blanks every second cycle')})
STM = 'STMicroelectronics'
for m in ('UC2843BD1013TR','UC3843BD1013TR'):
    uc384(m,'C111202',STM,'March 1999',False,'vabs 2 //30 low-impedance source; ja 3 //150 SO8; tj 2 -40//150 junction operating temperature'+ROW384.format(a=3,b=3,c=4,d=3,e=4,dm='94/96/100',f='f',f2='clock_6k2_1n_kHz').replace('3.0/3.15','3/3.15').replace('0.9/1.0/1.1','0.9/1/1.1').replace('uvr 3','uvr 4').replace('uvf 3','uvf 4'),C384,('f_osc from the curves against R_T and C_T','p. 5 Figure 2','No formula in the sheet; the table gives 10 kohm, 3.3 nF: 52 kHz.'),3,'2',printed=m[:9])
lc('SG3525AP','C68323',STM,'June 2000','voltage-mode PWM controller with two alternating totem-pole outputs, 5.1 V reference, 120 Hz to 400 kHz, SO16','INV.INPUT N.I.INPUT SYNC OSC.OUTPUT CT RT DISCHARGE SOFT-START COMP SHUTDOWN OUTPUT-A GROUND VC OUTPUT-B +Vi VREF',dict(name='SO16 narrow',loc='pins from p. 1'),
 """vabs 2 //40; tja 2 -55//150; vin 6 8//35; reference_output_V 3 5/5.1/5.2 Tj 25 C; oscillator_max_kHz 3 400// 2 kohm, 470 pF; oscillator_min_Hz 3 //120 200 kohm, 0.1 uF; clock_sync_threshold_V 3 1.2/2/2.8; gm 3 1.1/1.5/ *1000 Tj 25 C; dmax 4 45/49/ each output; iss 4 25/50/80; uvlo_V 4 6/7/8; supply_mA 4 /14/20 VIN 35 V""",
 'VIN 20 V, limits from 0 to 70 C',('f_SW = f_osc/2 at each output, f_osc = 1/(C_T*(0.7*R_T + 3*R_D))','p. 4','computed: 3.6 kohm, 10 nF, 0 ohm: the oscillator runs at 39.7 kHz (the sheet calls it approximate and names 40 kHz), each output at 19.8 kHz'),
 ('V_OUT = V_NI*(1 + R1/R2), V_NI the part of the 5.1 V reference at the non-inverting input, R1 from the output to INV.INPUT, R2 from there to GND','error amplifier with both inputs on pins, p. 1','computed: 5.1 V at the input, 13.5 kohm, 10 kohm: 12.0 V'),
 limit=None,printed='SG3525AP',family='SG2525A, SG3525A',
 why={'clock_kHz':'Set by a resistor and a capacitor; the table gives a tolerance of 6 % at an oscillator frequency of 40 kHz and the ends of its range (oscillator_max_kHz, oscillator_min_Hz).','reference_V':'Both inputs of the error amplifier are on pins; the 5.1 V reference is on the pin VREF (reference_output_V).','current_limit_A':'The part has no current sense input, only a shutdown pin.','on_time_min_ns':'Not in the data sheet.','tj_max_C':'Only the absolute maximum of 150 C is given.',
      'quiescent_uA':'The row of the supply current is called total standby current, 14 mA typical (supply_mA).','theta_ja_K_W':'The sheet gives the resistance from the junction to an alumina substrate for the SO16 package.'})
for m,rec in (('NCP1397ADR2G','latched'),('NCP1397BDR2G','auto-recovery')):
    lc(m,'C50420',ON,'Rev. 4',f'resonant half-bridge controller with a 600 V high-side driver, 50 to 500 kHz by resistors, adjustable dead time, {rec} over-current protection, SOIC-16 less pin 13',
     {str(i):n for i,n in enumerate('CSS(dis) Fmax Ctimer Rt BO FB DT Skip/Disable Fault GND Mlower VCC NC HB Mupper Vboot'.split(),1) if i!=13},dict(name='SOIC-16, less pin 13',loc='pins from the pin table'),
     """vabs 5 //20 VCC; bridge_abs_max_V 5 -1//600; ja 5 /130/; uvr 6 9.7/10.5/11.3 VCC; uvf 6 8.7/9.5/10.3 VCC; startup_uA 6 //300; iq 6 /4/ *1000 300 kHz, no load at the drivers; clock_min_kHz 6 58.2/60/61.8 34 kohm at Rt; clock_max_kHz 6 440/500/560 1.9 kohm at Fmax; dmax 6 48/50/52 duty of each output; dead_time_ns 6 250/290/340 10 kohm at DT; tsd 7 140//; tsdh 7 /30/; fault_threshold_V 7 1.47/1.55/1.63 OCP comparator; brown_out_V 7 0.99/1.04/1.09""",
     'TJ 25 C, VCC 12 V, limits from -40 to 125 C',('F_min from the curves against the resistor at Rt, F_max from the curves against the resistor at Fmax','p. 14 and 15 Figures 29 to 31','No formula in the sheet; the table gives 34 kohm: 60 kHz and 1.9 kohm: 500 kHz.'),None,limit=None,family='NCP1397A, NCP1397B',
     why={'vin_V':'The table gives the start threshold and the lowest operating voltage; the maximum rating of VCC is 20 V.','clock_kHz':'Variable by design: the feedback moves it between clock_min_kHz and clock_max_kHz.','reference_V':OPTO,'equations.output_setting':OPTO,'current_limit_A':'External: a voltage at the pin Fault, compared with fault_threshold_V.','on_time_min_ns':'Not in the data sheet.','tj_max_C':'The header of the table names 150 C as the maximum; no operating range is given.'})
for m,oc,p7 in (('NCP1380ADR2G','latched','over-voltage and over-temperature'),('NCP1380BDR2G','auto-recovery','over-voltage and over-temperature'),('NCP1380CDR2G','latched','over-voltage and brown-out'),('NCP1380DDR2G','auto-recovery','over-voltage and brown-out')):
    lc(m,'C15428',ON,'Rev. 1',f'quasi-resonant current-mode flyback controller for an external MOSFET, valley lock-out, {oc} overload protection, {p7} input, SOIC-8','ZCD FB CS GND DRV VCC Fault CT',dict(name='SOIC-8',loc='pins from p. 1'),
     """vabs 6 -0.3//28; ja 6 /120/; tja 6 //150; uvr 6 16/17/18; uvf 6 8.3/9/9.4; startup_uA 6 /10/20; iq 6 /1.7/2.0 *1000 enabled, 10 kHz, no load at DRV; supply_mA 6 /2.65/3.0 65 kHz, 1 nF; current_sense_threshold_mV 6 0.76/0.8/0.84 *1000; blanking_ns 6 210/275/330; sense_delay_ns 7 /125/175""",
     'TJ 25 C, VCC 12 V, limits from -40 to 125 C',None,None,limit=None,family='NCP1380',more=RSENSE('0.8'),
     why={'vin_V':'The table gives the start threshold and the lowest operating voltage; the maximum rating of VCC is 28 V.','clock_kHz':'Quasi-resonant: the clock follows the load and the input (valley switching, then a foldback by the capacitor at CT).','equations.clock_setting':'Quasi-resonant: no fixed clock.','reference_V':OPTO,'equations.output_setting':OPTO,'current_limit_A':SHUNT('0.8'),
          'on_time_min_ns':'The sheet gives the leading edge blanking (blanking_ns), which it calls the minimum on time minus the delay, and the delay (sense_delay_ns).','tj_max_C':'The operating range of -40 to 125 C stands without the word junction; the maximum junction temperature is 150 C.'})
for m,f,i,oc in (('NCP1253ASN65T1G','61/65/71','1.4/2.2','latched'),('NCP1253BSN65T1G','61/65/71','1.4/2.2','auto-recovery'),('NCP1253ASN100T1G','92/100/108','1.7/2.5','latched'),('NCP1253BSN100T1G','92/100/108','1.7/2.5','auto-recovery')):
    k = f.split('/')[1]
    lc(m,'C190290',ON,'Rev. 1',f'current-mode flyback controller for an external MOSFET, {k} kHz with frequency foldback, {oc} overload protection, TSOP-6','GND FB NC CS VCC DRV',dict(name='TSOP-6 (SOT-23-6)',loc='pins from p. 1'),
     f"""vabs 4 //28; ja 4 /360/; tja 4 //150; uvr 4 16/18/20; uvf 4 8.2/8.8/9.4; startup_uA 4 //15; iq 4 /{i} *1000 {k} kHz, no load at DRV; current_sense_threshold_mV 4 0.744/0.8/0.856 *1000 TJ 25 C; sense_delay_ns 5 /100/150; blanking_ns 5 /300/; ss 5 /4/; f 5 {f}; dmax 5 76/80/84; vcc_ovp_V 5 24/25.5/27; fault_timer_ms 5 100/130/160""",
     'TJ 25 C, VCC 12 V, limits from -40 to 125 C',fixed(k+' kHz',5,'Folds back to 26 kHz at light load.'),None,limit=None,family='NCP1253',more=RSENSE('0.8'),
     why={'vin_V':'The table gives the start threshold and the lowest operating voltage; the maximum rating of VCC is 28 V.','reference_V':OPTO,'equations.output_setting':OPTO,'current_limit_A':SHUNT('0.8'),'on_time_min_ns':'The sheet gives the leading edge blanking (blanking_ns) and the delay (sense_delay_ns).','tj_max_C':'Only the maximum junction temperature of 150 C is given.'})
for v,d,on,dv,t in (('A','45.6/48/49.6','9.4/10/10.6','48','10/15/20'),('B','76/80/84','9.4/10/10.6','80','10/15/20'),('C','61/65/69','9.4/10/10.6','65','10/15/20'),('D','44.2/45.6/47.2','13.1/14/14.9','45.6','10/15/20'),('E','44.2/45.6/47.2','13.1/14/14.9','45.6','120/155/200')):
    lc(f'NCP1252{v}DR2G','C904430',ON,'Rev. 8',f'current-mode forward and flyback controller for an external MOSFET, {dv} % duty, 50 to 500 kHz by a resistor, starts at {on.split("/")[1]} V, SOIC-8','FB BO CS RT GND Drv VCC SSTART',dict(name='SOIC-8',loc='pins from the pin table'),
     f"""vin 2 8//28 VCC, pin table; vabs 2 //28 continuous; ja 2 /169/ SOIC-8; tja 2 //150; uvr 4 {on}; uvf 4 8.4/9/9.6; startup_uA 4 //100; iq 4 0.5/1.4/2.2 *1000 100 kHz, DRV open; supply_mA 4 2.0/2.7/3.5 100 kHz, 1 nF; current_sense_threshold_mV 4 0.92/1/1.08 *1000; blanking_ns 4 /160/; sense_delay_ns 4 /70/150; f 4 92/100/108; clock_8k5_kHz 4 425/500/550 8.5 kohm at RT; dmax 4 {d}; iss 5 8.8/10/11; fault_timer_ms 5 {t}""",
     'TJ 25 C, VCC 15 V, 43 kohm at RT, limits from -25 to 125 C',('f_SW by R_T from RT to GND, 50 to 500 kHz','p. 4 oscillator frequency','No formula in the sheet; the table gives 43 kohm: 100 kHz and 8.5 kohm: 500 kHz.'),None,limit=None,family='NCP1252',more=RSENSE('1.0'),
     why={'reference_V':OPTO,'equations.output_setting':OPTO,'current_limit_A':SHUNT('1.0'),'on_time_min_ns':'The sheet gives the leading edge blanking (blanking_ns) and the delay (sense_delay_ns).','tj_max_C':'Only the maximum junction temperature of 150 C is given.'})
for t,r,i in (('0','/22/35','90/100/110'),('1','/22/35','225/250/275'),('2','/11/16','225/250/275'),('3','/11/16','315/350/385'),('4','/11/16','405/450/495')):
    lc(f'NCP101{t}ST65T3G','C894932',ON,'Rev. 24',f'offline switcher with a 700 V, {r.split("/")[1]} ohm MOSFET and a {i.split("/")[1]} mA peak limit, supplied from the drain, 65 kHz, SOT-223',{'1':'VCC','2':'FB','3':'Drain','4':'GND (tab)'},dict(name='SOT-223',loc='pins from p. 3'),
     f"""vcc_abs_max_V 4 -0.3//10; sw 4 -0.3//700; ja 4 /55/ SOT-223, 1.0 square inch of 2.0 oz copper; theta_ja_0p36in2_K_W 4 /74/ SOT-223, 0.36 square inch; theta_junction_lead_K_W 4 /14/ SOT-223; tja 4 //150; vcc_source_off_V 4 7.9/8.5/9.1; vcc_source_on_V 4 6.9/7.5/8.1; supply_mA 4 /0.92/1.1 switching at 65 kHz; swr 4 {r} *1000 50 mA; lim 5 {i} *0.001; sense_delay_ns 5 /125/; blanking_ns 5 /250/; f 5 59/65/71; dmax 5 62/67/72; ss 5 /1.0/; tsd 5 140/150/160; tsdh 5 /50/""",
     'TJ 25 C, VCC 8.0 V, limits from -40 to 125 C',fixed('65 kHz',5,'100 and 130 kHz are other order codes.'),None,family='NCP1010, NCP1011, NCP1012, NCP1013, NCP1014',
     why={'vin_V':'The part takes its supply from the drain (breakdown 700 V); it needs 15 V there to start (p. 5).','reference_V':OPTO,'equations.output_setting':OPTO,'quiescent_uA':'The sheet gives only the supply current while switching (supply_mA).','on_time_min_ns':'The sheet gives the leading edge blanking (blanking_ns) and the delay (sense_delay_ns).','tj_max_C':'Only the maximum junction temperature of 150 C is given.'})
for m,pk,ja,jc in (('VIPer22AS-E','SO-8',55,25),('VIPer22ADIP-E','DIP-8',45,15)):
    lc(m,'C5318',STM,'Rev 2',f'offline switcher with a 730 V, 15 ohm MOSFET and a 0.7 A peak limit, 60 kHz, 9 to 38 V supply, {pk}','SOURCE SOURCE FB VDD DRAIN DRAIN DRAIN DRAIN',dict(name=pk,loc='pins from the connection diagram'),
     f"""vin 1 9//38 VDD; vabs 3 0//50 VDD; sw 3 -0.3//730 drain, start-up source off (VDD has reached the start threshold and stays above the stop threshold), TJ 25 to 125 C; sw_startup_abs_max_V 3 -0.3//400 drain, start-up source on, TJ 25 to 125 C; ja 3 //{ja} {pk}, 200 mm2 of copper; jc 3 //{jc} {pk}; swr 4 /15/17 *1000 0.4 A; iq 4 /3/5 *1000 not switching; supply_mA 4 /4.5/ switching; uvf 4 7/8/9; uvr 4 13/14.5/16; vdd_ovp_V 4 38/42/46; f 5 54/60/66 TJ 0 to 100 C; lim 5 0.56/0.7/0.84; sense_delay_ns 5 /200/; blanking_ns 5 /500/; ton 5 /700/; tsd 5 140/170/; tsdh 5 /40/""",
     'TJ 25 C, VDD 18 V',fixed('60 kHz',5),None,family='VIPer22A',why={'reference_V':OPTO,'equations.output_setting':OPTO,'tj_max_C':'The ratings call the junction temperature internally limited.'})
lc('VIPER26LN','C134483',STM,'Rev 2','offline switcher with an 800 V, 7 ohm MOSFET and a 0.7 A peak limit, 60 kHz, 3.3 V feedback for outputs without isolation, DIP-7',{'1':'GND','2':'VDD','3':'LIM','4':'FB','5':'COMP','7':'DRAIN','8':'DRAIN'},dict(name='DIP-7',loc='pins from p. 4'),
 """vin 6 11.5//23.5 VDD; sw 5 //800; ja 5 //80 DIP-7, 100 mm2 of copper; theta_junction_pin_K_W 5 //35 DIP-7; tj 5 -40//150 operating junction temperature; swr 6 //7 *1000 0.2 A, TJ 25 C; uvr 6 12/13/14; uvf 6 7/8/9; iq 6 //0.6 *1000 not switching; supply_mA 6 //2.5 60 kHz, drain at 120 V; ref 7 3.2/3.3/3.4; gm 7 /2/ *1000; lim 7 0.66/0.7/0.74 TJ 25 C; ss 7 /8.5/; ton 7 //480; f 7 54/60/66; dmax 7 70//80; tsd 7 150/160/; tsdh 7 /30/""",
 'TJ -25 to 125 C, VDD 14 V',fixed('60 kHz',7,'The VIPER26HN runs at 115 kHz.'),('V_OUT = 3.3 V*(1 + R_H/R_L) without isolation, R_H from the output to FB, R_L from FB to GND; with isolation through COMP','p. 15 Figure 23','computed: 26.1 kohm, 10 kohm: 11.9 V'),family='VIPER26')
RFM = 'The output is set outside, through an optocoupler that draws current from the pin RFmin.'
P6599 = 'Css DELAY CF RFmin STBY ISEN LINE DIS PFC_STOP GND LVG Vcc N.C. OUT HVG VBOOT'
for m,f,rev,r,e,i1,i2 in (('L6599ADTR','C61742','Rev 7',9,17,'0.77/0.8/0.83','1.45/1.5/1.55'),('L6599DTR','C28558','Rev 3',8,16,'0.76/0.8/0.84','1.44/1.5/1.56')):
    lc(m,f,STM,rev,'resonant half-bridge controller with a 600 V high-side driver, up to 500 kHz by a capacitor and resistors, two-level over-current protection, SO16',P6599,dict(name='SO16 narrow',loc='pins from the pin table'),
     f"""vin {r} 8.85//16; bootstrap_abs_max_V {r-1} -1//618; tj {r-1} -40//150 junction operating temperature; ja {r-1} //120 SO16; uvr {r} 10/10.7/11.4; uvf {r} 7.45/8.15/8.85; uvh {r} /2.55/; startup_uA {r} /200/250; iq {r} /1.5/2 *1000 STBY 1 V; supply_mA {r} /3.5/5; blanking_ns {r} /250/; current_sense_threshold_mV {r} {i1} *1000 frequency shift at ISEN; latch_threshold_V {r} {i2} ISEN; sense_delay_ns {r} /300/400; dmax {r+1} 48/50/52 duty of each output; f {r+1} 58.2/60/61.8 lowest frequency, 12 kohm at RFmin; clock_2k7_kHz {r+1} 240/250/260 2.7 kohm at RFmin; dead_time_us {r+1} 0.2/0.3/0.4""",
     'TJ 0 to 105 C, VCC 15 V, CF 470 pF, 12 kohm at RFmin',('f_min = 1/(3*C_F*R_Fmin), f_max = 1/(3*C_F*(R_Fmin parallel R_Fmax))',f'p. {e} eq. 1','computed: 470 pF, 12 kohm: 59.1 kHz; the table gives 60 kHz'),None,limit=None,printed=m,family=m[:-3],
     why={'vin_abs_max_V':'The ratings call VCC self-limited.','reference_V':RFM,'equations.output_setting':RFM,'current_limit_A':'External: 0.8 V at ISEN from the user sense circuit shifts the frequency, 1.5 V latches the part off; see current_sense_threshold_mV.','on_time_min_ns':'Not in the data sheet.'})
# --- onsemi (automotive buck, former Fairchild) and Renesas: the makers' own sheets --------------------------------------------------
DVF = lambda ref,p,fig:(f'V_OUT = {ref} V*(1 + RFB1/RFB2), RFB1 from the output to FB, RFB2 from FB to GND',f'p. {p} {fig}','computed from the values of the sheet: 100 ohm, 31.6 ohm: 3.33 V')
for m,f,rev,pkg,ja,io,lim in (('NCV890100MWTXG','ncv890100','Rev. 4','DFN8 3x3 with wettable flanks',50,1.2,'1.4/1.55/1.7'),('NCV890200PDR2G','ncv890200','Rev. 3','SOIC-8 EP',40,2,'2.2/2.45/2.7')):
    osemi(m,f,rev,f'4.5 to 28 V input (withstands 40 V), {io} A automotive buck, 650 mohm switch, external Schottky, 2 MHz (1 MHz above 20 V), external compensation, {pkg}','VIN DRV GND EN COMP FB BST SW',dict(name=pkg+', exposed pad (GND)',loc='pins from the pin table'),
     f"""vin 5 4.5//28 range of the table; vabs 3 -0.3//40; sw 3 -0.7//40; ja 3 /{ja}/ 1 square inch, 4-layer board; tj 3 -40//150 operating junction temperature; ish 5 //5 VIN 13.2 V, TJ 25 C; iq 5 //3 *1000 VIN 13.2 V, enabled; uvr 5 4.1//4.5; uvf 5 3.9//4.4; uvh 5 0.1//0.2; enl 5 0.8//; enh 5 //2; ss 5 0.8/1.4/2.0; ref 5 0.786/0.8/0.814; gm 5 0.6/1/1.5 *1000 VIN 4.5 to 18 V; f 5 1.8/2.0/2.2 *1000 VIN 4.5 to 18 V; clock_high_input_kHz 5 0.9/1.0/1.1 *1000 VIN 20 to 28 V; hs 6 //650; ton 6 45//70; toff 6 30/50/70 500 kHz; lim 6 {lim}; tsd 6 150//190; tsdh 6 5//20; io 1 //{io}""",
     'TJ -40 to 150 C, VIN 4.5 to 28 V',fixed('2 MHz',5,'Falls to 1 MHz above 20 V at the input and further in a short circuit.'),DVF(.8,14,'Figure 29'),printed=m,family=m[:9])
for m,f,rev,vmin,vabs,uvf,uvh,iss,pg in (('NCP6324BMTAATBG','ncp6324','Rev. 9','2.5','6.0','2.4','60/140/200',30,13),('NCP6324CMTAATBG','ncp6324','Rev. 9','2.5','6.0','2.4','60/140/200',30,13),('NCP6334BMTAATBG','ncp6334b','Rev. 5','2.3','7.0','2.3','60//200',30,12),('NCP6334CMTAATBG','ncp6334b','Rev. 5','2.3','7.0','2.3','60//200',30,12)):
    n = m[5]=='2'; pr,pe,pl = ((4,5,6) if n else (3,4,5)); pin = 'PG' if m[7]=='B' else 'MODE'
    ss = 'ss 6 /0.1/ 10 to 90 %' if n else 'ss 5 /0.4/1 to 90 %'
    osemi(m,f,rev,f'{vmin} to 5.5 V input, 2 A synchronous buck, 3 MHz, light-load mode, {"power good" if pin=="PG" else "mode"} pin, 2 x 2 mm WDFN8',f'PGND SW AGND FB EN {pin} AVIN PVIN',dict(name='WDFN8 2x2, exposed pad (not connected inside, solder to ground)',loc='pins from the pin table'),
     f"""vin {pe} {vmin}//5.5; vabs {pr} -0.3//{vabs}; ja {pr} /62/ evaluation board; jt {pr} /12/; jb {pr} /30/ to the board; tj {pr} -40//125; iq {pe} /30/ not switching, light-load mode; ish {pe} //1; vout {pe} 0.6// highest: VIN; ref {pe} 594/600/606 *0.001; dmax {pe} /100/; io {pe} 2.0//; lim {pe} 2.3/2.8/3.3 upper switch; hs {pe} /{160 if n else 140}/200 VIN 3.6 V; ls {pe} /110/140 VIN 3.6 V; uvf {pe} //{uvf}; uvh {pe} {uvh} *0.001; f {pl} 2.7/3.0/3.3 *1000; {ss}; enh {pl} 1.1//; enl {pl} //0.4; tsd {pl} /150/; tsdh {pl} /25/""",
     'TJ 25 C, VIN 3.6 V, VOUT 1.8 V, 1 uH, limits to TJ 125 C',fixed('3 MHz',pl),('V_OUT = 0.6 V*(1 + R1/R2), R1 (220 kohm) from the output to FB, R2 from FB to AGND',f'p. {pg}','computed: 220 kohm, 110 kohm: 1.8 V'),gaps='on_time_min_ns',printed=m,family=m[:7])
osemi('FAN5331SX','fan5331','Rev. 2','2.7 to 5.5 V input, boost up to 20 V, 1 A switch, external Schottky, 1.6 MHz, SOT-23-5','SW GND FB SHDN VIN',dict(name='SOT-23-5',loc='pins from the pin table'),
 """vin 3 2.7//5.5; vabs 2 //6.0; sw 2 -0.3//23; tja 2 //150; ja 2 /265/; vout 3 //20 lowest: VIN; lim 3 0.7/1/ VIN 3.2 V; swr 3 /0.7/ *1000; iq 3 /0.7/ *1000 not switching; ish 3 /0.1/2; enh 3 1.5//; enl 3 //0.5; ref 3 1.205/1.230/1.255 no load; f 3 1.15/1.6/1.85 *1000; dmax 3 87/93/""",
 'Ta 25 C, VIN 3.6 V, limits from -40 to 85 C',fixed('1.6 MHz',3),('V_OUT = 1.23 V*(1 + R1/R2), R1 from the output to FB, R2 from FB to GND','p. 7','computed: 150 kohm, 13.4 kohm: 15.0 V, the test circuit'),gaps='on_time_min_ns',printed='FAN5331SX',family='FAN5331',notes=['The first page is marked as last shipments.'],why={'tj_max_C':'Only the absolute maximum of 150 C is given.'})
B9 = {'A1':'VOUT','A2':'VOUT','A3':'VIN','B1':'SW','B2':'SW','B3':'EN','C1':'PGND','C2':'PGND','C3':'AGND'}
WL9 = dict(name='WLCSP-9, 0.4 mm pitch',loc='pins from the pin table')
FX = lambda v,p:(f'V_OUT = {v} V fixed',f'p. {p}','Other voltages are other order codes.')
for m,pk,pins,ja in (('FAN4860UC5X','WLCSP-6, 0.4 mm pitch',{'A1':'VIN','B1':'SW','C1':'EN','C2':'FB','B2':'VOUT','A2':'GND'},130),('FAN4860UMP5X','UMLP-6 2x2, exposed pad (GND)','GND VOUT FB EN SW VIN',57)):
    osemi(m,'fan4860','Rev. 4','2.3 to 4.5 V input, 5.0 V fixed output synchronous boost, 200 mA, light-load mode, 3 MHz, '+pk.split(',')[0],pins,dict(name=pk,loc='pins from the pin table'),
 f"""vin 3 2.3//4.5; vabs 3 -0.3//5.5; sw 3 -0.3//5.5; tja 3 -40//150; tj 3 -40//125; ja 4 /{ja}/; iq 4 /37/45 no load; ish 4 /0.5/1.5; uvr 4 /2.2/2.3; uvh 4 /190/ *0.001; enh 4 1.05//; enl 4 //0.4; vout 4 4.80/5.05/5.15 VIN 2.3 to 4.5 V, up to 200 mA; toff 4 195/240/265 200 mA; io 5 200// *0.001 VIN 2.3 V; lim 5 930/1100/1320 *0.001; tss 5 /100/300 200 mA; swr 5 /300/; rectifier_mohm 5 /400/; tsd 5 /150/; tsdh 5 /30/""",
 'Ta 25 C, VIN 3.6 V, limits from -40 to 85 C',('f_SW = 3 MHz','p. 13','In continuous conduction, from the text; the table gives the off time.'),FX('5.0',4),printed=m,family='FAN4860',
 why={'clock_kHz':'Only the text names 3 MHz, in continuous conduction (pp. 1 and 13); the table gives the off time (off_time_min_ns).','reference_V':'Fixed output voltage; see vout_V.','on_time_min_ns':'A minimum on time in proportion to VIN is described (p. 13), without a value.'})
osemi('FAN48610UC50X','fan48610','Rev. 5','2.5 to 4.8 V input, 5.0 V fixed output synchronous boost, 1 A, 80/65 mohm switches, light-load mode, 2.5 MHz, WLCSP-9',B9,WL9,
 """vin 4 2.5//4.8; vabs 3 -0.3//6.0; sw 3 -0.3//6.0; tja 3 -40//150; tj 4 -40//125; ja 4 /50/; io 4 //1000 *0.001; iq 4 /85/125 no load; ish 4 /3/10; uvr 4 /2.2/2.3; uvh 4 /150/ *0.001; enh 4 1.05//; enl 4 //0.4; f 4 2.0/2.5/3.0 *1000 1 A; swr 5 /80/130; rectifier_mohm 5 /65/115; lval 5 /3.00/3.85; tsd 5 /150/; tsdh 5 /20/""",
 'Ta 25 C, VIN 3.6 V, VOUT 5.0 V, limits from -40 to 85 C',fixed('2.5 MHz',4),FX('5.0',2),family='FAN48610',printed='FAN48610UC50X',why={'reference_V':'Fixed output voltage, 5.0 V with -2 and +4 % (p. 4).','current_limit_A':'The limit is on the valley of the inductor current; see current_limit_valley_A.','on_time_min_ns':'Not in the data sheet.'})
for m,f,rev,v,vmax,vo,pr,pt,pe,ja,tss,off in (('FAN48615UC08X','fan48615','Rev. 2','5.25','5.5','5.40',4,4,5,50,440,True),('FAN48619UC50X','fan48619','Rev. 3','5.0','4.5','5.0',4,4,5,101,425,False)):
    osemi(m,f,rev,f'2.7 to {vmax} V input, {v} V fixed output synchronous boost, 1 A, 63/52 mohm switches, 2.3 MHz, pass-through mode, WLCSP-9',B9,WL9,
     f"""vin {pr} 2.7//{vmax}; vabs {pr} -0.3//6.0; sw {pr} -0.3//6.0; tja {pr} -40//150; tj {pr} -40//125; ja {pt} /{ja}/; iq {pe} /95/ no load, not switching; pass_through_uA {pe} /3.5/ EN 0 V; uvr {pe} /2.20/; uvh {pe} /150/ *0.001; enh {pe} 1.05//; enl {pe} //0.4; f {pe} 1.8/2.3/2.8 *1000 300 mA; tss {pe} /{tss}/ 150 mA; swr {pe} /63/; rectifier_mohm {pe} /52/""",
     f'Ta 25 C, VIN 3.6 V, VOUT {vo} V',fixed('2.3 MHz',pe),FX(v,1 if off else 2),family=m[:8],printed=m,gaps='on_time_min_ns',why={'reference_V':f'Fixed output voltage, {v} V within 2 % (p. 5).','current_limit_A':'A valley current limit is described (p. 9), without a value.'},**(dict(notes=['The first page is marked as obsolete.','The table is taken at 5.40 V, the output of another order code of the sheet.']) if off else {}))
def rns(m,f,rev,*a,**k):
    lc(m,'renesas/'+f,'Renesas Electronics',rev,*a,printed=k.pop('printed',m),family=k.pop('family',re.match(r'[A-Z]+\d+A?',m)[0]),**k)
D08 = lambda p,r2,r3:('V_O = 0.8 V*(1 + R2/R3), R2 from the output to the feedback pin, R3 from there to GND',f'p. {p} eq. 2',f'computed: {r2} kohm, {r3} kohm: {sig(.8*(1+r2/r3),3)} V')
rns('ISL8009AIRZ-T','isl8009a','Rev 3.00','2.7 to 5.5 V input, 1.5 A synchronous buck, 1.6 MHz, light-load mode by a pin, reset output with timer, 2 x 3 mm DFN8','VIN EN POR SKIP RSI VFB GND LX',dict(name='DFN8 2x3, exposed pad (GND)',loc='pins from p. 1'),
 """vin 3 2.7//5.5; vabs 3 -0.3//6.5; tj 3 -55//125 junction temperature range; ja 3 /55/; jc 3 /5.5/; io 3 //1.5; uvr 3 /2.5/2.7; uvf 3 2.2/2.4/; iq 3 /17/30 no load, light-load mode; ish 3 /0.1/2 VIN 5.5 V; ref 3 0.784/0.8/0.816; gm 3 /20/; hs 3 /0.12/0.22 *1000 VIN 5.5 V; ls 3 /0.11/0.22 *1000 VIN 5.5 V; lim 3 1.8/2.1/2.6; dmax 3 90//; f 3 1.35/1.6/1.75 *1000; ton 3 /70/100; ss 3 /1.1/; enl 4 //0.4; enh 4 1.4//; tsd 4 /140/; tsdh 4 /25/""",
 'Ta 25 C, VIN 5 V, 2.2 uH',fixed('1.6 MHz',3),D08(12,124,100))
rns('ISL8011IRZ','isl8011','Rev 2.00','2.7 to 5.5 V input, 1.2 A synchronous buck, 1.6 MHz, 200 ms power-on reset, 3 x 3 mm DFN10','PVIN VCC EN POR GND N/C FB SGND PGND PHASE',dict(name='DFN10 3x3, exposed pad',loc='pins from p. 1'),
 """vin 1 2.7//5.5; vabs 2 -0.3//6.5; tj 2 -55//125 junction temperature range; ja 2 /48/; jc 2 /5/; io 2 1.2//; uvr 2 /2.5/2.7; uvf 2 2.2/2.4/; iq 2 /5/8 *1000 no load, switching; ish 2 /0.1/2 VIN 5.5 V; ref 2 0.784/0.8/0.816 Ta 0 to 85 C; gm 2 /20/; hs 2 /0.12/0.22 *1000; ls 2 /0.11/0.22 *1000; lim 2 1.5/2.1/2.6; dmax 2 /100/; f 2 1.35/1.6/1.75 *1000 Ta -40 to 85 C; ton 2 //140; ss 2 /1.1/; enl 3 //0.4; enh 3 1.4//; tsd 3 /150/; tsdh 3 /25/""",
 'Ta 25 C, VIN 3.6 V, 1.8 uH',fixed('1.6 MHz',2,'The first page says 1.5 MHz.'),D08(8,124,100))
rns('ISL8012IRZ','isl8012','Rev 2.00','2.7 to 5.5 V input, 2 A synchronous buck, 1 MHz, light-load mode by a pin, power good with timer, 3 x 3 mm DFN10','VIN VCC EN PG MODE RSI VFB SGND PGND LX',dict(name='DFN10 3x3, exposed pad (PGND and SGND)',loc='pins from p. 2'),
 """vin 5 2.7//5.5; vabs 5 -0.3//6; tj 5 -55//125 junction temperature range; ja 5 /49/; jc 5 /5.5/; io 5 0//2; uvr 5 /2.5/2.7; uvf 5 2.2/2.4/; iq 5 /40/60 no load, light-load mode; ish 5 /0.1/2 VIN 5.5 V; ref 5 0.784/0.8/0.816 Ta 0 to 85 C; gm 5 /20/; hs 5 /0.12/0.22 *1000 VIN 5.5 V; ls 5 /0.11/0.22 *1000 VIN 5.5 V; lim 5 2.65/3.00/3.50; dmax 5 /100/; f 5 0.840/1/1.16 *1000 Ta 0 to 85 C; ton 6 /80/100; ss 6 /1.1/; enl 6 //0.4; enh 6 1.4//""",
 'Ta 25 C, VIN 3.6 V, limits from -40 to 85 C',fixed('1 MHz',5),('R2/R3 = V_O/0.8 V - 1, R2 from the output to VFB, R3 from VFB to GND','p. 14 eq. 2','computed: 124 kohm, 100 kohm of Figure 1: 1.79 V'))
for m,f,rev,vm,io,vab,vo,eva,ish,uv,frq,to,tn,hs,ls,lim,pl,tsh,pr2 in (('RAA2112304GP3#JA0','raa211230','Rev.1.02',24,3,26,14,51,'/1.5/5','0.1','500','/275/380',60,85,45,'2.7/3.1/3.5',7,20,6),('RAA2113204GP3#JA0','raa211320','Rev.1.01',30,2,32,16,50,'/1.5/10','100','475','/225/330',70,125,75,'1.75/2.3/3',8,40,7)):
    rns(m,f,rev,f'4.5 to {vm} V input, {io} A synchronous buck, {hs}/{ls} mohm switches, {frq} kHz, constant on-time current-mode control, TSOT23-6','GND SW VIN FB EN BST',dict(name='TSOT23-6',loc='pins from p. 5'),
     f"""vin {pr2} 4.5//{vm}; vabs 6 -0.3//{vab}; tja 6 -40//150; tj {pr2} -40//125; ja 6 /105/; theta_ja_evaluation_board_K_W 6 /{eva}/; jc 6 /45/ centre of the top; vout {pr2} 0.765//{vo}; io {pr2} 0//{io}; iq 7 /400/ not switching; ish 7 {ish}; uvr 7 /4.3/4.55; uvh 7 /425/ *0.001; enr 7 1.2/1.3/1.45; enl 7 /0.7/; f 7 /{frq}/ VOUT 1.05 V, 1 A; toff 7 {to}; ton 7 /{tn}/; ss 7 /0.8/; ref 7 0.75/0.765/0.78 25 C; hs 7 /{hs}/; ls 7 /{ls}/; lval {pl} {lim} lower switch; tsd {pl} /170/; tsdh {pl} /{tsh}/""",
     'Ta 25 C, VIN 12 V, limits from -40 to 125 C',fixed(frq+' kHz at 1.05 V output',7,'An on-time control; the sheet gives no limits.'),('R_FB1 = R_FB2*(V_OUT - 0.765 V)/0.765 V, R_FB1 from the output to FB, R_FB2 from FB to GND','p. 17 eq. 3','computed: 3.3 V, 20 kohm: 66.3 kohm'),family=f.upper(),
     why={'current_limit_A':'The limit is on the valley of the inductor current; see current_limit_valley_A.'})
QF = {**{str(i):'PGND' for i in (1,13,14,15,16,17,18,19)},'2':'SW','3':'VIN','4':'BST','5':'EBIAS','6':'FB','7':'AGND','8':'PG','9':'FS','10':'VCC','11':'EN','12':'VIN','20':'VIN'}
for m,pk,pins,ja,ev,jc,pg,hs,ls in (('RAA211250GNP#HA0','QFN-20 3.5x4',QF,48.3,27.3,'6.0',7,70,25),('RAA211250GSP#HA0','HTSSOP-16, exposed pad (AGND)','PGND PGND PGND VIN EN VCC FS PG AGND FB SS EBIAS BST SW SW SW','35.0','20.1','3.0',8,115,40)):
    rns(m,'raa211250','Rev.1.02',f'4.5 to 30 V input, 5 A synchronous buck, {hs}/{ls} mohm switches, 400 kHz or 200 to 800 kHz by a resistor, peak current-mode control, {pk.split(",")[0]}',pins,dict(name=pk,loc='pins from p. 4'),
     f"""vin 7 4.5//30; vabs 6 -0.3//35; tja 6 -40//150; tj 7 -40//125; ja 6 /{ja}/; theta_ja_evaluation_board_K_W 6 /{ev}/; jc 6 /{jc}/; vout 7 0.8// highest: 90 % of VIN; io 7 0//5; ish 7 /1/; iq 7 /90/200 not switching, EBIAS 3.3 V; uvr 7 3.9/4.25/4.5; uvh 7 /325/ *0.001; enr 7 1.125/1.3/1.375; ref 7 0.792/0.8/0.808 -40 to 125 C; hs {pg} /{hs}/; ls {pg} /{ls}/; ss 8 /0.5/ inside{'' if m[8:11]=='GNP' else '; iss 8 3.75/5.3/6.5'}; f 8 360/400/440 FS at VCC; ton 8 /96/; toff 8 //220; fr 8 200//800; lim 8 7.0/8.5/9.5 upper switch; lval 8 5/6/ lower switch; tsd 8 /155/; tsdh 8 /20/""",
     'Ta 25 C, VIN 24 V, limits from -40 to 125 C',('f_SW by R_FS from FS to AGND: 590 kohm 200 kHz, 374 kohm 300 kHz, 261 kohm 400 kHz, 205 kohm 500 kHz, 165 kohm 600 kHz, 140 kohm 700 kHz, 121 kohm 800 kHz','p. 14 Table 1','400 kHz with FS at VCC; the sheet gives a table and a curve, no formula.'),
     ('R_FB1 = R_FB2*(V_OUT - 0.8 V)/0.8 V, R_FB1 from the output to FB, R_FB2 (20 kohm) from FB to GND','p. 16 eq. 4','computed: 3.3 V, 20 kohm: 62.5 kohm; the sheet uses 61.9 kohm'),family='RAA211250')
# --- Power Integrations: the maker's own sheets, one record per size and package ---------------------------------------------------
PI = 'Power Integrations'
PIP = {'P':'DIP-8','G':'SMD-8 (gull wing DIP)','D':'SO-8','K':'eSOP-12'}
PIWHY = {'vin_V':'The part takes its supply from the drain; the table gives only the lowest drain voltage (drain_supply_min_V) and the breakdown voltage.','vin_abs_max_V':'The part takes its supply from the drain; see sw_abs_max_V.',
         'tj_max_C':'The operating range of -40 to 150 C stands under the absolute maximum ratings; the table holds for -40 to 125 C.'}
def pint(mpn,file,rev,size,pack,pins,summary,printed,rows,cond,out,family,ja,**k):
    a,b,c,page = ja
    lc(mpn,'power/'+file,PI,rev,summary+', '+PIP[pack],pins,dict(name=PIP[pack]+{'P':', 7 pins','G':', 7 pins','D':', 7 pins','K':', 11 pins, exposed pad (SOURCE)'}[pack],loc='pins from p. '+k.pop('at')),
       f"""ja {page} /{b}/ soldered to 1 square inch of 2 oz copper; theta_ja_0p36in2_K_W {page} /{a}/ soldered to 0.36 square inch of 2 oz copper; jc {page} /{c}/ {"exposed pad" if pack=="K" else "SOURCE pin close to the plastic"}; tja {page} -40//150 junction, normally limited by the internal circuit; """+rows,
       cond,k.pop('clock'),out,family=family,printed=printed,why=dict(PIWHY,**k.pop('why',{})),**k)
FBDIV = lambda ref,r1,r3,p,fig,more:(f'V_OUT = {ref} V*(1 + R1/R3), R1 from the feedback capacitor C3 to FB, R3 from FB to SOURCE; to first order the voltage at C3 is the output voltage',f'p. {p} {fig}',f'computed from the 12 V circuit of the sheet: {r1} kohm, {r3} kohm: {sig(float(ref)*(1+r1/r3),4)} V{more}')
JA = {'P':(70,60,11),'G':(70,60,11),'D':(100,80,30),'K':(45,38,2)}
for n,bv,ipk,i2,lim,didt,red,redt,ton,tp,ron,ri,dv,io in (
    (3202,725,600,'98/160','126/136/146',55,'70/80/90',28,'373/534/687',13,'48/55.2',13,18,80),
    (3204,725,1230,'113/180','240/257/275',65,'180/205/230',65,'356/475/594',13,'24/27.6',25,18,170),
    (3205,725,2460,'141/220','350/375/401',75,'227/259/291',75,'412/531/650',13,'12/13.8',35,18,270),
    (3206,725,3750,'165/250','450/482/515',95,'325/370/415',95,'442/591/734',13,'7/8.1',45,18,360),
    (3207,725,3750,'190/290','725/780/835',95,'545/620/695',95,'656/875/1094',13,'7/8.1',45,18,575),
    (3208,725,6300,'275/405','970/1040/1110',165,'739/840/941',165,'435/580/725',13,'4.25/4.85',45,25,775),
    (3209,725,10200,'300/460','1200/1300/1400',165,'925/1050/1175',165,'442/591/734',13,'2.70/3.20',45,25,1000),
    (3294,900,968,'120/170','240/257/275',65,'180/205/230',65,'356/480/599',14,'17/19.6',83,25,170),
    (3296,900,3194,'225/320','450/482/515',95,'325/370/415',95,'350/550/760',14,'5.3/6.1',163,25,360)):
    big = n in (3208,3209)
    for pack in 'PGD' if bv==725 else 'PG':
        pint(f'LNK{n}{pack}'+('' if pack=='P' else '-TL'),'linkswitch-tn2_family_datasheet','Rev. Q 06/23',n,pack,{'1':'BP/M','2':'FB','4':'D','5':'S','6':'S','7':'S','8':'G' if big and pack!='D' else 'S'},
             f'offline switcher for buck, buck-boost and flyback with a {bv} V, {ron.split("/")[0]} ohm MOSFET and a {lim.split("/")[1]} mA peak limit, 66 kHz, on/off control at a 2.0 V feedback pin, supplied from the drain',
             f'LNK{n}P/G'+('/D' if bv==725 else ''),
             f"""sw 11 -0.3//{bv}; drain_current_abs_max_A 11 //{ipk} *0.001 peak, Figures 15 and 23 above 400 V; f 11 62/66/70 average, TJ 25 C; clock_jitter_kHz 11 /4/ peak to peak; dmax 11 {'66/69/73' if bv==725 else '65/68/72'}; ref 11 1.97/2.00/2.03 FB pin at the turn-off threshold, TJ 25 C; fb_threshold_uA 11 44/49/54 turn-off, TJ 25 C; iq 11 /{95 if big else 75}/ drain supply, not switching, FB at 2.1 V; supply_mA 11 /{i2} *0.001 drain supply, switching, FB open;
              uvr 2 /5.0/ BP/M pin rising, block diagram, 4.5 V falling; bypass_V 12 4.7/5.0/5.2 BP/M pin; bypass_hysteresis_V 12 {'0.35/0.47/0.60' if big else '0.37/0.47/0.57'}; bypass_shunt_V 12 4.9/5.2/5.5 2 mA; lim 12 {lim} *0.001 0.1 uF at BP/M, di/dt {didt} mA/us, TJ 25 C; current_limit_reduced_A 13 {red} *0.001 1 uF at BP/M, di/dt {redt} mA/us, TJ 25 C; ton {tp} {ton}; blanking_ns 14 300/450/ TJ 25 C; tsd 14 135/142/150; tsdh 14 /75/;
              swr 14 /{ron} *1000 {ri} mA, TJ 25 C; drain_supply_min_V 15 {dv}// TJ 25 C; auto_restart_on_ms 15 /50/ TJ 25 C; buck_output_current_ccm_mA 1 /{io}/ typical, buck converter in continuous mode, 85 to 265 VAC""",
             'TJ -40 to 125 C',FBDIV('2.0',11.8,2.49,5,'Figure 8',' (the pin takes 49 uA through R1, which adds 0.58 V)'),'LinkSwitch-TN2',(*JA[pack],11),at='2',clock=fixed('66 kHz',11,'The control skips cycles; jitter 4 kHz.'))
for n,ipk,i2,lim,didt,ton,ron,ri,io in ((302,'200','200/260','126/136/146',55,'280/360/475','48/55.2',13,80),(304,'400','200/260','240/257/275',65,'280/360/475','24/27.6',25,170),(305,'800','220/280','350/375/401',75,'360/460/610','12/13.8',35,280),(306,'1400','250/310','450/482/515',95,'400/500/675','7/8.1',45,360)):
    for pack in 'PGD':
        pint(f'LNK{n}{pack}N'+('' if pack=='P' else '-TL'),'linkswitch-tn_family_datasheet','Rev. P 12/21',n,pack,{'1':'BP','2':'FB','4':'D','5':'S','6':'S','7':'S','8':'S'} if pack=='D' else {'1':'S','2':'S','3':'BP','4':'FB','5':'D','7':'S','8':'S'},
             f'offline switcher for buck and buck-boost with a 700 V, {ron.split("/")[0]} ohm MOSFET and a {lim.split("/")[1]} mA peak limit, 66 kHz, on/off control at a 1.65 V feedback pin, supplied from the drain{", without auto-restart" if n==302 else ""}',
             f'LNK{n}P/G/D',
             f"""sw 9 -0.3//700; drain_current_abs_max_A 9 //{ipk} *0.001 peak, drain above 400 V; f 9 62/66/70 average, TJ 25 C; clock_jitter_kHz 9 /4/ peak to peak; dmax 9 66/69/72; ref 9 1.54/1.65/1.76 FB pin at the turn-off threshold; fb_threshold_uA 9 30/49/68 turn-off, TJ 25 C; iq 9 /160/220 drain supply, not switching, FB at 2 V or more; supply_mA 9 /{i2} *0.001 drain supply, switching, FB open;
              uvr 3 /5.8/ BP pin rising, text, 4.85 V falling; bypass_V 10 5.55/5.8/6.10 BP pin; bypass_hysteresis_V 10 0.8/0.95/1.2; lim 10 {lim} *0.001 di/dt {didt} mA/us, TJ 25 C; ton 10 {ton}; blanking_ns 10 170/215/ TJ 25 C; tsd 10 135/142/150; tsdh 10 /75/; swr 11 /{ron} *1000 {ri} mA, TJ 25 C; drain_supply_min_V 11 50//{"" if n==302 else "; auto_restart_on_ms 11 /50/ TJ 25 C"}; buck_output_current_ccm_mA 1 /{io}/ typical, buck converter in continuous mode, 85 to 265 VAC""",
             'TJ -40 to 125 C',FBDIV('1.65',13.0,2.05,4,'Figure 5',''),'LinkSwitch-TN',(*JA[pack],9),at='3',clock=fixed('66 kHz',9,'The control skips cycles; jitter 4 kHz.'))
TNYL = {'0':('196/210/233','196/210/237',210),'1':('233/250/277','233/250/283',250),'2':('256/275/305','256/275/311',275),'3':('326/350/388','326/350/396',350),'4':('419/450/499','419/450/509',450),'5':('512/550/610','512/550/622',550),'6':('605/650/721','605/650/735',650),'7':('698/750/833','698/750/848',750),'8':('791/850/943','791/850/961',850)}
TNYS = ('233/250/267','256/275/294','326/350/374','419/450/481','512/550/588','605/650/695','698/750/802')
TNYG = ('273','300','382','491','600','709','818')
TNYR = (('28/32',25),('19/22',28),('14/16',35),('7.8/9.0',45),('5.2/6.0',55),('3.9/4.5',65),('2.6/3.0',75))
for four in (False,True):
    for i in range(7):
        n = (284 if four else 274)+i
        for pack in ('PDK' if i<5 else 'PK') if four else 'PG':
            g = pack=='G'
            lim = '/'.join(TNYS[i].split('/')[:2]+[TNYG[i]]) if g else TNYS[i]
            low,high = TNYL[str(i)][g],TNYL['0' if i==0 else str(i+2)][g]
            dl = (42,50,55,70,90,110,130)[i] if four else (50,55,70,90,110,130,150)[i]
            dh = (42,70,90,110,130,150,170)[i] if four else dl
            ds = (50,55,70,90,110,130,150)[i]
            i2 = (('360/400','410/440','430/470','510/550','615/650','715/800','875/930') if four else ('275/360','295/400','310/430','365/460','445/540','510/640','630/760'))[i]
            pint(f'TNY{n}{pack}{"G" if four else "N"}'+('' if pack=='P' else '-TL'),'tinyswitch-4_family_datasheet' if four else 'tinyswitch-iii_family_datasheet','Rev. H 09/26' if four else 'Rev. N 12/21',n,pack,
                 {'1':'EN/UV','2':'BP/M','3':'NC','4':'NC','6':'D',**{str(q):'S' for q in range(7,13)},'EP':'S'} if pack=='K' else {'1':'EN/UV','2':'BP/M','4':'D','5':'S','6':'S','7':'S','8':'S'},
                 f'offline flyback switcher with a {725 if four else 700} V, {TNYR[i][0].split("/")[0]} ohm MOSFET and a {lim.split("/")[1]} mA peak limit, 132 kHz, on/off control through an optocoupler, supplied from the drain',f'TNY{n}',
                 f"""sw 12 -0.3//{725 if four else 700}; drain_current_abs_max_A 12 //{(400,560,720,880,1040,1200,1360)[i]} *0.001 peak, drain at 400 V or more; f 12 124/132/140 average, TJ 25 C; clock_jitter_kHz 12 /8/ peak to peak; dmax 12 62/{67 if four else 65}/; enable_threshold_uA 12 {"-150/-122/-90" if four else "-150/-115/-90"} EN/UV pin, upper turn-off threshold; iq 12 /{330 if four else 290}/ drain supply, not switching; supply_mA 12 /{i2} *0.001 drain supply, switching, EN/UV open;
                  uvr 3 /5.85/ BP/M pin rising, text, 4.9 V falling; bypass_V 13 5.6/5.85/{"6.3" if four else "6.15"} BP/M pin; bypass_hysteresis_V 13 0.80/0.95/1.20; bypass_shunt_V 13 6.0/6.4/{"6.85" if four else "6.7"} 2 mA; line_undervoltage_uA 13 {"23.75/25/26.25" if four else "22.5/25/27.5"} EN/UV pin, TJ 25 C; lim 13 {lim} *0.001 0.1 uF at BP/M, di/dt {ds} mA/us, TJ 25 C; current_limit_reduced_A 14 {low} *0.001 1 uF at BP/M, di/dt {dl} mA/us, TJ 25 C; current_limit_increased_A 14 {high} *0.001 10 uF at BP/M, di/dt {dh} mA/us, TJ 25 C;
                  blanking_ns 15 170/215/ TJ 25 C; sense_delay_ns 15 /150/ TJ 25 C; tsd 15 135/142/150; tsdh 15 /75/; swr {15 if i<3 else 16} /{TNYR[i][0]} *1000 {TNYR[i][1]} mA, TJ 25 C; drain_supply_min_V 16 50//; auto_restart_on_ms 16 /64/ TJ 25 C""",
                 'TJ -40 to 125 C',None,'TinySwitch-4' if four else 'TinySwitch-III',(*JA[pack],12),at='2',clock=fixed('132 kHz',12,'The control skips cycles; jitter 8 kHz.'),
                 why={'reference_V':'The output is set outside, through an optocoupler that draws current from the pin EN/UV.','equations.output_setting':'The output is set outside, through an optocoupler that draws current from the pin EN/UV.','on_time_min_ns':'The sheet gives the leading edge blanking (blanking_ns) and the delay (sense_delay_ns).'},
                 notes=['With 10 uF at BP/M the TNY'+str(n)+' keeps the reduced current limit (note F of the table).'] if i==0 else [])

# --- Facts of the ratings and first pages, added after the first independent review --------------------------------------------------
MORE_ROWS = """PAM2401SCADJ; sw 3 -0.3//6.0
AP3211KTR-G1; sw 3 //21
MCP1664T-E/OT; sw 3 //36; io 3 /300/ *0.001 5.0 V input, 4 LEDs (200 mA at 3.3 V, 4 LEDs and 150 mA at 4.2 V, 8 LEDs)
MCP16301T-E/CH; sw 3 -0.5//40
XR7620.*; sw 2 -1//43
LGS5145; sw 2 -0.3//60; io 1 //1
NCP3063B?DR2G; sw 3 0//40 collector to emitter
NCP306(4B?|6)DR2G; sw 3 -0.3//42 collector to emitter
NCP3135MNTXG; sw 4 -1//6.5
NCP140(0A|2)SN..T1G; sw 4 -0.3//6.0
NCP1400ASN..T1G; io 2 //100 *0.001
NCP1579DR2G; sw 3 -0.7//26 PHASE, supply return of the upper driver
NCP1580DR2G; sw 3 -0.7//30 PHASE, supply return of the upper driver
NCP1587A?DR2G; sw 3 -5.0//35 supply return of the upper driver
NCP1589[AB]MNTWG; sw 3 -5//35 supply return of the upper driver
NCP6324.MTAATBG; sw 4 -0.3//6.0
NCP6334.MTAATBG; sw 3 -0.3//7.0
ISL8009AIRZ-T; sw 3 -1.5//6.5
ISL8012IRZ|ISL8013AIRZ; sw 5 -0.3//6.5 DC
ISL8014AIRZ; sw 4 -0.3//6.5 DC
ISL8016IRAJZ; sw 7 -0.3//6.5 DC
ISL8018IRAJZ; sw 6 -0.3//6.5 DC
ISL8002BIRZ; sw 6 -0.3//6 DC
ISL85009FRZ; sw 5 -0.7//22 DC
ISL85014FRZ; sw 6 -0.7//22 DC
RAA2112304GP3#JA0; sw 6 -0.7//26.3
FAN4861[59]UC..X; io 1 //1000 *0.001
FAN5331SX; output_current_A 3 35// *0.001 2.7 V input, 15 V output: the load of the start-up rows
SiC401ACD-T1-GE3; io 1 //15
AOZ1282CI-1; io 1 //600 *0.001
PAM2803AAF095; io 3 750// *0.001 maximum output current range, printed in the column of the minimum
TMI7003C; io 1 //1.5 each channel
NCP1521BSNT1G; io 1 //600 *0.001
NCP3063B?DR2G; clock_max_kHz 8 //250 the text, the first page names 150 kHz operation
NCP3064B?DR2G; clock_max_kHz 9 //250 the text, the first page names 150 kHz operation
L6599A?DTR; clock_max_kHz 1 //500 feature list
UC[23]84[23]BD1.*; clock_max_kHz 1 //500 feature list
UC[23]84[45]BD1R2G; clock_max_kHz 1 //500 output switching frequency, half the oscillator
NCP1252.DR2G; clock_max_kHz 4 500// the part reaches at least this, guaranteed by design"""
for line in MORE_ROWS.split('\n'):
    pattern,rows = line.split('; ',1)
    hit = [m for m in F if re.fullmatch(pattern,m)]
    if not hit:
        raise ValueError(f'no part for the rows {pattern}')
    for m in hit:
        F[m]['rows'] += '\n'+full(rows,'')

# What sets the clock of a part that is not fixed, and the printed range in kHz: parts, set_by, page, lowest, highest, words of the page (or None: two rows of the table)
CLOCKS = [
    ('BD9B([2-6]00MUV|304QWZ)-E2','pin',1,1000,2000,'2MHz/1MHz','two modes by the pin FREQ'),
    ('ISL854(15|18|10)FRZ','resistor',1,300,2000,'300kHz to 2MHz','resistor from FS to ground; the inside 500 kHz with FS at VCC'),
    ('ISL8540[23][IF]RZ','resistor',1,200,2200,'200kHz to 2.2MHz','resistor from FS to ground; the inside 500 kHz with FS at VCC, open or at ground'),
    ('ISL85033IRTZ','resistor',1,300,2000,'300kHz to 2MHz','resistor from FS to ground; the inside 500 kHz with FS at VCC'),
    ('ISL801[68]IRAJZ','resistor',1,500,4000,'500kHz to 4MHz','resistor from FS to ground; the inside 1 MHz with FS at VIN'),
    ('ISL85009FRZ','pin',5,280,600,None,'two steps by the pin FREQ, typical values; the first page calls the lower one 300 kHz'),('ISL85014FRZ','pin',6,280,600,None,'two steps by the pin FREQ, typical values; the first page calls the lower one 300 kHz'),
    ('ISL975(16|19A)IUZ','pin',3,620,1250,None,'two steps by the pin FSEL, typical values'),('ISL97656IRTZ','pin',2,640,1220,None,'two steps by the pin FREQ, typical values'),('AOZ19[01]5DI','pin',4,600,1200,None,'two steps by the pin FSEL, typical values'),
    ('AOZ1237QI-01','resistor',9,100,1000,'100kHz to 1MHz','resistor from IN to TON'),('AOZ1267QI-01','resistor',9,200,1000,'200kHz to 1MHz','resistor from IN to TON'),('AOZ1268QI-01','resistor',8,200,1000,'200kHz to 1MHz','resistor from IN to TON'),
    ('AP6450(0|2Q)SP-13','resistor',6,100,2200,None,'resistor at RT/CLK'),('XR7620.EL.*','resistor',2,100,800,'100kHz to 800kHz','resistor at TON, recommended'),('RT6365GSP','resistor',1,100,2500,'100kHz to 2.5MHz','resistor at RT/SYNC'),
    ('MIC28517T-E/PHA','resistor',1,270,800,'270 kHz to 800 kHz','divider at FREQ'),('SiC46.ED-T1-GE3','resistor',1,100,2000,'100 kHz to 2 MHz','resistor at fSW'),
    ('SiC431.ED-T1-GE3','resistor',7,300,1000,None,'one of four steps by the resistor at MODE1'),('SiC401ACD-T1-GE3','resistor',1,200,1000,'200 kHz to 1 MHz','resistor at tON'),
    ('NCP3066DR2G','capacitor',8,100,250,'100.250 kHz ?','capacitor at CT'),('NCP3063B?DR2G','capacitor',8,None,250,'up to 250 kHz','the sheet names 150 kHz and'),('NCP3064B?DR2G','capacitor',9,None,250,'up to 250 kHz','the sheet names 150 kHz and'),
    ('NCP1034DR2G','resistor',5,25,500,None,'resistor at RT'),('SG3525AP','resistor',6,.05,200,'100 Hz to 400 KHz','each output, half of the recommended oscillator range of 100 Hz to 400 kHz, by a resistor and a capacitor'),
    ('UC[23]84[2-5]BD1.*','resistor',1,None,500,'500 ?kHz','resistor and capacitor at RT/CT;'),('L6599A?DTR','resistor',1,None,500,'Up to 500 kHz',''),
    ('NCP1397.DR2G','resistor',1,50,500,'50 kHz up to 500 kHz','two resistors, one for each end of the swing'),('NCP1252.DR2G','resistor',11,50,500,'between 50 kHz','resistor at RT'),
    ('RAA211250G.P#HA0','resistor',8,200,800,None,'resistor at FS; 400 kHz with FS at VCC'),
]
for pattern,by,page,low,high,words,how in CLOCKS:
    hit = [m for m in F if re.fullmatch(pattern,m)]
    if not hit:
        raise ValueError(f'no part for the clock {pattern}')
    for m in hit:
        F[m]['set_by'] = by
        F[m]['rows'] = '\n'.join(r for r in F[m]['rows'].split('\n') if not r.startswith('clock_range_kHz|'))
        F[m]['clock_words'] = page,words
        if low is None:
            F[m]['gaps']['clock_range_kHz'] = f'Only a highest value is printed ({high} kHz, p. {page}); {how+" " if how else ""}no lowest one.'.replace('150 kHz and no','150 kHz as its frequency and no')
        else:
            F[m]['clock_range'] = dict(min=float(low),max=float(high),cond=how,src='ds',loc=f'p. {page}')

# --- More ROHM parts ----------------------------------------------------------------------------------------------------------------
rohm('BD9E104FJ','bd9e104fj','Rev.001','7 to 26 V input, 1 A synchronous buck, 250/200 mohm switches, 570 kHz, current-mode control with external compensation, light-load mode, SOP-J8','BOOT VIN EN AGND FB COMP PGND SW',dict(name='SOP-J8',loc='pins from p. 2'),
 f'''vin 6 7.0//26.0; vabs 5 -0.3//30.0; sw 5 -0.5//30.0; tj 5 //150 {TJROHM}; ja 5 /76.9/ 4-layer board (2s2p), 149.3 on one layer; iq 6 /250/500 VFB 0.9 V, not switching; ish 6 /0/10 VEN 0; ref 6 0.784/0.800/0.816; f 6 484/570/656
hs 6 /250/ 100 mA; ls 6 /200/ 100 mA; lim 6 2.1/2.4/2.7 over current limit, without switching, not tested at outgoing inspection (note 3); uvf 6 6.1/6.4/6.7 VIN falling; uvh 6 100/200/300 *0.001; enh 6 2.5//; enl 6 0//0.8; ss 6 1.2/2.5/5.0
ton 6 /250/ shortest output pulse the setting may ask for (note 2); io 6 //1.0; vout 6 1.0// highest: VIN times 0.5''',('f_SW = 570 kHz fixed','p. 6 switching frequency','484 to 656 kHz.'),divider(.8,21,52.5,10,'R1 from VOUT to FB (the sum of two resistors in the sheet), R2 from FB to GND'),'Ta 25 C, VIN 12 V, VEN 3 V')
for m,vmax,f,frange,iq,ish,uvh,en,hs,ls,lim,ja,pg,hump,light in (
    ('BD9E200FP4-ZTL',26,500,'390/500/590','95/175','4/15','300/350/400','enr 6 /1.21/1.28; enf 6 1.10/1.19/',270,140,'3.9','117.9 229.5',26,'TSOT23-6L',', light-load mode'),
    ('BD9E201FP4-ZTL',28,350,'250/350/450','510/800','8.5/20.0','250/350/450','enr 6 1.10/1.21/1.30; enf 6 1.00/1.10/1.20',290,165,'4.1','111.9 223.9',28,'TSOT23-6L',''),
    ('BD9E202FP4-ZTL',28,500,'390/500/590','95/175','4/15','300/350/400','enr 6 /1.21/1.28; enf 6 1.10/1.19/',270,140,'3.9','123.0 231.1',26,'TSOT23-6CJ',', light-load mode')):
    j4,j1 = ja.split()
    part(m,'rohm/'+m[:-2].lower(),'ROHM Semiconductor','Rev.002',f'4.5 to {vmax} V input, 2 A synchronous buck, 185/98 mohm switches, {f} kHz, current-mode control with internal compensation{light}, {hump}','GND SW VIN FB EN BOOT',dict(name=hump,loc='pins from p. 2'),
     f"""vin 6 4.5//{vmax}.0; vabs 5 -0.3//30; tj 5 //150 {TJROHM}; ja 5 /{j4}/ 4-layer board (2s2p), {j1} on one layer; iq 6 /{iq} no load, not switching; ish 6 /{ish} VEN 0; ref 6 0.587/0.596/0.605; f 6 {frange}
hs 6 /185/{hs}; ls 6 /98/{ls}; lim 6 2.5/3.2/{lim} upper switch, not tested at outgoing inspection (note 3); uvf 6 3.7/3.9/4.1 VIN falling; uvh 6 {uvh} *0.001; {en}; ss 6 3.5/5.0/6.5; dmax 6 80//
io 6 0//2; vout 6 0.7// and at least 0.1 times VIN, highest: VIN times 0.8""",(f'f_SW = {f} kHz fixed','p. 6 switching frequency',frange.split('/')[0]+' to '+frange.split('/')[2]+' kHz.'),divider(.596,pg,110,15),'Ta 25 C, VIN 12 V, VEN 3 V','on_time_min_ns',printed=m[:-2],family=m[:-2])
part('BD9E304FP4-LBZTL','rohm/bd9e304fp4-lbz','ROHM Semiconductor','Rev.003','4.5 to 36 V input, 3 A synchronous buck, 100/60 mohm switches, 300 kHz, current-mode control with external compensation, light-load mode, TSOT23-8L','EN VIN GND FB COMP SS SW BOOT',dict(name='TSOT23-8L',loc='pins from p. 2'),
 """vin 6 4.5//36.0; vabs 5 -0.3//39; tj 6 //125 note 1, the ratings allow 150 C; tja 5 //150; ja 5 /82.8/ 4-layer board (2s2p), 182.4 on one layer; iq 6 /45/90 no load, not switching; ish 6 /3/15 VEN 0; ref 6 0.591/0.600/0.609; f 6 255/300/345
hs 6 50/100/150; ls 6 30/60/90; lim 6 4.5/5.0/5.5 upper switch, not tested at outgoing inspection (note 3); lval 6 3.0/3.5/4.0 lower switch, not tested at outgoing inspection (note 3); uvr 6 4.05/4.25/4.45 VIN rising; uvf 6 3.7/3.9/4.1 VIN falling
uvh 6 300/350/400 *0.001; enr 6 1.1/1.2/1.3; enf 6 1.0/1.1/1.2; ss 6 1.75/2.50/3.25 SS open; iss 6 2.0/2.5/3.0; dmax 6 80//; gm 33 /42/; gcs 33 /11.76/; io 6 0//3; vout 6 0.7// and at least 0.1 times VIN, highest: VIN times 0.8""",
 ('f_SW = 300 kHz fixed','p. 6 switching frequency','255 to 345 kHz.'),divider(.6,33,110,15),'Ta 25 C, VIN 12 V, VEN 3 V','on_time_min_ns',printed='BD9E304FP4-LBZ',family='BD9E304FP4-LBZ')
part('BD9G500EFJ-LAE2','rohm/bd9g500efj-la','ROHM Semiconductor','Rev.002','7 to 76 V input, 5 A non-synchronous (external Schottky) buck, 100 mohm switch, 100 to 650 kHz, current-mode control with external compensation, HTSOP-J8','SW GND COMP FB RT EN BOOT VIN',HTSOP,
 f"""vin 6 7//76; vabs 5 -0.3//80.0 85 V for 1 ms at a duty of 50 % or less; tj 5 //150 {TJROHM}; ja 5 /24.3/ 4-layer board (2s2p), 112.8 on one layer; iq 6 /0.75/1.50 *1000 VFB 3.0 V, TJ 25 C; ish 6 /0/10 VEN 0, TJ 25 C; ref 6 0.99/1.00/1.01
f 6 180/200/220 47 kohm from RT to GND, TJ 25 C; fr 6 100//650 resistor at RT, TJ 25 C; hs 6 /100/140 50 mA, TJ 25 C; lim 6 6.4/8.0/ without switching, open loop, not tested at outgoing inspection (note 5); uvf 6 6.1/6.4/6.7 VIN falling
uvh 6 100/200/300 *0.001; enh 6 2.5//; enl 6 0//0.4; ss 6 15/20/25; ton 6 /350/ shortest output pulse the setting may ask for (note 2); gm 28 /200/; gcs 28 /14/; io 6 0//5; vout 6 1.0// highest: VIN times 0.97""",
 ('RT[kohm] = 18423/f_SW[kHz]^1.127, RT from RT to GND','p. 26','computed: 200 kHz: 47.0 kohm; the table gives 200 kHz with 47 kohm'),divider(1.,28,40,10,'R1 from VOUT to FB (the sum of two resistors in the sheet), R2 from FB to GND'),'TJ -40 to 125 C, VIN 48 V, VEN 3 V',set_by='resistor',printed='BD9G500EFJ-LA',family='BD9G500EFJ-LA (the same sheet covers BD9G500UEFJ-LA)')
rohm('BD9D300MUV','bd9d300muv','Rev.002','4 to 17 V input, 3 A synchronous buck, 110/50 mohm switches, 1.25 MHz, constant on-time control, light-load mode, power good, VQFN016V3030','SW SW SW PGD FB AGND RESERVE MODE SS AVIN PVIN PVIN EN VOUTS PGND PGND',VQFN16,
 f"""vin 6 4.0//17; vabs 5 -0.3//20; tj 5 //150 {TJROHM}; ja 5 /57.5/ 4-layer board (2s2p), 189.0 on one layer; iq 6 /20/40 no load, not switching; ish 6 /3/10 VEN 0; ref 6 0.792/0.800/0.808; f 1 /1.25/ *1000 key specification; on_time_ns 6 /333/ VOUT 5.0 V
hs 6 /110/220; ls 6 /50/100; leak 6 /0/10; lim 6 3.1/3.8/ lower switch, not tested at outgoing inspection (note 3); uvf 6 3.4/3.6/3.8 VIN falling; uvh 6 /200/ *0.001; enh 6 0.9//; enl 6 //0.3; ss 6 0.4/1/1.8 SS open; iss 6 2.3/2.5/2.7
io 6 0//3; vout 6 0.9//5.25 and at least 0.125 times VIN""",('f_SW = about 1.25 MHz, set by the on time: t_ON = V_OUT/(V_IN*f_SW)','p. 1, p. 6 on time','VOUT 5 V, VIN 12 V, 333 ns: 1251 kHz.'),divider(.8,32,270,51),'Ta 25 C, VIN 12 V, VEN 5 V, MODE at GND',limit='valley',
 why={'on_time_min_ns':'The sheet gives the on time at one point (on_time_ns) and no least one.'})

# --- More onsemi controllers ----------------------------------------------------------------------------------------------------------
OFFLINE = lambda v,tail:{'vin_V':f'The table gives the start threshold and the lowest operating voltage; the maximum rating of VCC is {tail} V.','reference_V':OPTO,'equations.output_setting':OPTO,'current_limit_A':SHUNT(v),
 'on_time_min_ns':'The sheet gives the leading edge blanking (blanking_ns) and the delay (sense_delay_ns).'}
for v,k in (('A',65),('B',65),('C',65),('F',65),('A',100),('B',100)):
    f,i = ('61/65/71','1.4/2.2') if k==65 else ('92/100/108','1.7/2.5')
    osemi(f'NCP1251{v}SN{k}T1G','ncp1251','Rev. 15',f'current-mode flyback controller for an external MOSFET, {k} kHz with frequency foldback, {"latched" if v=="A" else "auto-recovery"} overload protection, {"auto-recovery" if v=="C" else "latched"} VCC overvoltage protection, over power compensation, TSOP-6','GND FB OPP/OVP CS VCC DRV',dict(name='TSOP-6 (SOT-23-6)',loc='pins from p. 2'),
     f"""vabs 4 //28 continuous; ja 4 /360/; tja 4 //150; uvr 5 16/18/20; uvf 5 8.2/8.8/9.4; startup_uA 5 //15; iq 5 /{i} *1000 {k} kHz, no load at DRV; current_sense_threshold_mV 5 0.744/0.8/0.856 *1000 TJ 25 C, pin 3 at ground; sense_delay_ns 5 /100/150; blanking_ns 5 /300/; ss 5 /4/; f 6 {f}; dmax 6 76/80/84; clock_light_load_min_kHz 6 22/26/30
vcc_ovp_V 6 24/25.5/27; fault_timer_ms 6 100/130/160""",
     'TJ 25 C, VCC 12 V, limits from -40 to 125 C',fixed(f'{k} kHz',6,'Folds back to 26 kHz at light load.'),None,limit=None,more=RSENSE('0.8'),why=dict(OFFLINE('0.8',28),tj_max_C='Only the maximum junction temperature of 150 C is given.'))
for k,f3,f0,s0 in ((40,'37/42/47','36/42/48','1.2/1.4'),(60,'57/65/73','52/61/70','1.4/1.6'),(100,'90/103/115','86/103/116','1.9/2.2')):
    osemi(f'NCP1203D{k}R2G','ncp1203','Rev. 13',f'current-mode flyback controller for an external MOSFET, {k} kHz version, skip cycle, 500 V start-up source, SOIC-8','Adj FB CS GND Drv VCC NC HV',dict(name='SOIC-8',loc='pins from p. 2'),
     f"""vabs 3 //16; hv_abs_max_V 3 //500 pin HV, VCC decoupled with 10 uF; ja 3 /178/ SOIC; jc 3 /57/; tj 3 -40//125; tja 3 //150; uvr 4 12.2/12.8/14; uvf 4 7.2/7.8/8.4; iq 4 /750/880 no load at Drv; supply_mA 4 /{'2.0/2.2' if k==100 else s0} 1 nF at Drv; startup_source_mA 4 3.5/6.0/9.0 VCC 10 V
current_sense_threshold_mV 4 0.85/0.92/1.0 *1000; sense_delay_ns 4 /90/160; blanking_ns 4 /230/; f 4 {f3}; dmax 4 74/80/87; tsd 3 /170/; tsdh 3 /30/""",
     'TJ 25 C, VCC 11 V, limits from 0 to 125 C',fixed(f'{f3.split("/")[1]} kHz typical',4,f'The {k} kHz version.'),None,limit=None,more=RSENSE('0.92'),why=OFFLINE('0.92',16))
    osemi(f'NCP1200D{k}R2G','ncp1200','Rev. 20',f'current-mode flyback controller for an external MOSFET, {k} kHz version, supplied from the high-voltage rail (dynamic self-supply), skip cycle, SOIC-8','Adj FB CS GND Drv VCC NC HV',dict(name='SOIC-8',loc='pins from p. 2'),
     f"""vabs 3 //16; hv_abs_max_V 3 //500 pin HV, VCC decoupled with 10 uF, 450 V with VCC at ground; ja 3 /178/ SOIC; jc 3 /57/; tja 3 //150; vcc_source_off_V 4 10.3/11.4/12.5 VCC rising; vcc_source_on_V 4 8.8/9.8/11 VCC falling; iq 4 /710/880 no load at Drv; supply_mA 4 /{s0} 1 nF at Drv; startup_source_mA 4 2.8/4.0/ VCC 10 V
current_sense_threshold_mV 4 0.8/0.9/1.0 *1000; sense_delay_ns 4 /100/160; blanking_ns 4 /230/; f 4 {f0}; dmax 4 74/80/87; tsd 3 /140/""",
     'TJ 25 C, VCC 11 V, limits from -25 to 125 C',fixed(f'{f0.split("/")[1]} kHz typical',4,f'The {k} kHz version.'),None,limit=None,more=RSENSE('0.9'),
     why=dict(OFFLINE('0.9',16),vin_V='VCC is held between the two levels of the start-up source (vcc_source_on_V, vcc_source_off_V); its maximum rating is 16 V.',tj_max_C='Only the maximum junction temperature of 150 C is given.'))
for m,f,rev,k,d,ss,cl,drv in (('NCV887100D1R2G','ncv8871','Rev. 18','153/170/187','86/88/90','6.0/7.4/8.8','360/400/440','10/10.5/11'),('NCV887103D1R2G','ncv8871','Rev. 18','306/340/374','91/93/95','3.0/3.7/4.4','180/200/220','8.0/8.4/8.8'),
    ('NCV887104D1R2G','ncv8871','Rev. 18','306/340/374','91/93/95','3.0/3.7/4.4','180/200/220','8.0/8.4/8.8'),('NCV887105D1R2G','ncv8871','Rev. 18','153/170/187','86/88/90','6.0/7.4/8.8','360/400/440','10/10.5/11'),
    ('NCV887302D1R2G','ncv8873','Rev. 12','360/400/440','90/92.5/95','3.3/4.0/4.7','180/200/220','6.0/6.3/6.6')):
    led = f=='ncv8873'; typ = lambda t:t.split('/')[1]
    osemi(m,f,rev,f'3.2 to 40 V input, non-synchronous boost{"" if led else ", SEPIC or flyback"} controller for an external MOSFET, {typ(k)} kHz, {typ(cl)} mV current limit, {"0.2 V feedback for LED current, " if led else "hiccup short-circuit protection, " if m[7:9] in ("00","03") else "without short-circuit protection, "}automotive, SOIC-8',
     'EN/SYNC ISNS GND GDRV VDRV VIN VC VFB',dict(name='SOIC-8',loc='pins from the pin table'),
     f"""vin 4 3.2//40; vabs 3 -0.3//40 45 V in a load dump; ja 3 /100/ 1 square inch of 1 oz copper; tj 3 -40//150; iq 4 /1.5/2.5 *1000 enabled, not switching; ish 4 /2.0/6.0 VIN 13.2 V, TJ -40 to 125 C; ton 4 90/115/140 minimum pulse width; dmax 4 {d}; f 4 {k}; ss 4 {ss}; enh 4 2.0//5.0; enl 4 0//800 *0.001
current_sense_threshold_mV 4 {cl}; sense_delay_ns 4 /80/125; gm {4 if led else 5} 0.8/1.2/1.63 *1000; ref {4 if led else 5} {'0.194/0.200/0.206 LED current feedback' if led else '1.176/1.200/1.224'}; vdrv_V 5 {drv}; uvf 5 {'2.95/3.05/3.15' if led else '3.0/3.1/3.2'} VIN falling; uvh 5 {'50/150/250' if led else '50/125/200'} *0.001; tsd {5 if led else 6} 160/170/180; tsdh {5 if led else 6} 10/15/20""",
     'TJ -40 to 150 C, VIN 3.2 to 40 V',fixed(typ(k)+' kHz',4,'Can be synchronized at EN/SYNC, from 80 percent of the fixed clock up to 1.1 MHz.'),
     ('I_LED = 0.2 V/R_F1, R_F1 between VFB and GND','p. 10 item 6','computed: 1.5 ohm: 0.133 A') if led else ('V_OUT = 1.2 V*(1 + R_upper/R_lower), R_upper from the output to VFB, R_lower from VFB to GND','p. 11 item 6','computed: 90 kohm, 10 kohm: 12.0 V'),
     limit=None,more={'current_limit_setting':dict(expr=f'I_pk(max) = {float(typ(cl))/1000:g} V/R_S',src='ds',loc='p. 10 item 2',check=f'computed: 20 mohm: {float(typ(cl))/20:g} A')},printed=m[:8],family=m[:7],
     why={'current_limit_A':SHUNT(f'{float(typ(cl))/1000:g}')})
for v,t in (('50','4.9/5.0/5.1'),('33','3.234/3.3/3.366')):
    n = '5.0' if v=='50' else '3.3'
    osemi(f'NCV890430MW{v}TXG','ncv890430','Rev. 2',f'3.5 to 37 V input (withstands 45 V), 0.6 A automotive synchronous buck with a P-channel upper switch and 100 % duty, 550/300 mohm, fixed {n} V, 2 MHz (1 MHz above 20 V), reset output, DFN8 3x3','VIN RSTB GND EN VOUT SYNC PGND SW',dict(name='DFN8 3x3 with wettable flanks, exposed pad (GND)',loc='pins from the pin table'),
     f"""vin 1 3.5//37; vabs 3 -0.3//45; sw 3 -0.7//40; ja 3 /40/ 1 square inch, 4-layer board; tj 3 -40//150; iq 4 /2.0/3.0 *1000 VIN 13.2 V, not switching; ish 4 /5.0/8.0 VIN 13.2 V, TJ 25 C; uvr 4 4.1//4.5; uvf 4 3.2//3.5; ss 4 0.8/1.4/2.0; vout 4 {t} load above 100 mA and below 0.6 A; f 4 1.8/2.0/2.2 *1000 VIN 4.5 to 18 V; clock_high_input_kHz 4 0.9/1.0/1.1 *1000 VIN 20 to 28 V
lim 4 1.5/1.7/1.9 upper switch; lval 4 1.5/2.1/2.7 lower switch; hs 4 /550/1000; ls 4 /300/550; ton 4 45//70; toff 4 /30/50 2 MHz, duty below 100 %; enh 5 2.0//; enl 5 //0.8; clock_sync_MHz 5 1.8//2.5; tsd 5 155//190; tsdh 5 5.0//20; io 1 0.6// rated output current, at least""",
     'TJ -40 to 150 C, VIN 4.5 to 28 V',fixed('2 MHz',4,'Falls to 1 MHz above 20 V at the input and further in a short circuit.'),(f'V_OUT = {n} V fixed, no divider','p. 4','The order code sets the voltage (p. 9).'),family='NCV890430',why={'reference_V':'Fixed output voltage: the sheet gives no feedback reference.'})

# --- onsemi's LM257x and LM259x, ST VIPER12A ---------------------------------------------------------------------------------------
D2P = [[i+1,-6.485,round((i-2)*1.702,3),3.05,1.016] for i in range(5)]+[['TAB',3.82,0,8.38,10.49]]
VREF = lambda pg,r1,r2:('V_OUT = 1.23 V*(1 + R2/R1), R2 from the output to Feedback, R1 (1 to 5 kohm) from Feedback to ground',f'p. {pg}',f'computed: R1 {r1} kohm, R2 {r2} kohm: {sig(1.23*(1+r2/r1),3)} V; the example of the sheet')
def simple(m,f,rev,io,vsat,lim,rows,fixv,eq,pins,pkg,ja,jc,rp,k):
    osemi(m,f,rev,f'up to 40 V input, {io} A non-synchronous (external Schottky) buck, bipolar switch, {k} kHz, {f"fixed {fixv} V" if fixv else "adjustable"} output, voltage-mode control with internal compensation, {pkg}',pins,dict(name=pkg,loc='pins from the pin table' if pkg!='TO-220-5' else 'pins from p. 1'),
     f"""vabs {rp} //45; sw {rp} -1.0// output to ground, steady state; tj 3 -40//125; tja {rp} //150; ja {rp} /{ja}/; {f'jc {rp} /5.0/; ' if jc else ''}{rows}; switch_vce_sat_V 4 {vsat[0]} {vsat[1]} A; lim 4 {lim}; io 1 //{io}""",
     'TJ 25 C, VIN 12 V',fixed(f'{k} kHz',4,'Falls when the output is overloaded.'),eq,gaps='on_time_min_ns',printed=m,family=f.upper())
P5 = {'1':'Vin','2':'Output','3':'GND','4':'Feedback','5':'ON/OFF'}
for f,rev,io,vsat,lim,ish,pg in (('lm2575','Rev. 14','1.0',('/1.0/1.2','1.0'),'1.7/2.3/3.0','15/80/200',10),('lm2576','Rev. 11','3.0',('/1.5/1.8','3.0'),'4.2/5.8/6.9','/80/200',11)):
    a = f=='lm2575'; load = '0.2' if a else '0.5'
    for m,v in ((('LM2575D2T-ADJR4G',''),('LM2575D2T-3.3R4G','3.3'),('LM2575D2T-5R4G','5.0'),('LM2575D2T-12R4G','12'),('LM2575D2T-15R4G','15'),('LM2575T-ADJG',''),('LM2575T-3.3G','3.3'),('LM2575T-5G','5.0'),('LM2575T-12G','12'),('LM2575T-15G','15')) if a else
        (('LM2576D2T-ADJR4G',''),('LM2576D2TR4-3.3G','3.3'),('LM2576D2TR4-5G','5.0'),('LM2576D2TR4-012G','12'),('LM2576D2T-15G','15'),('LM2576T-ADJG',''),('LM2576T-005G','5.0'))):
        d2 = 'D2T' in m
        vlow,tol = {'':('8.0','1.217/1.23/1.243'),'3.3':('4.75' if a else '6.0','3.234/3.3/3.366'),'5.0':('8.0','4.9/5.0/5.1'),'12':('15','11.76/12/12.24'),'15':('18','14.7/15/15.3')}[v]
        vt = {'12':'25','15':'30'}.get(v,'12')
        simple(m,f,rev,io,vsat,lim,f"""vin 3 //40 the limits of the output voltage hold from {vlow} V; {'vout' if v else 'ref'} 3 {tol} VIN {vt} V, load {load} A, TJ 25 C; {'' if v else 'vout 24 1.23//37 adjustable version; '}iq 4 /5.0/9.0 *1000 switch off, TJ 25 C; ish 4 {ish} ON/OFF at 5.0 V, TJ 25 C
f 4 47/52/58 typical at TJ 25 C, limits from 0 to 125 C; {'ref 2 /1.235/ block diagram, no limits given; ' if v else ''}dmax 4 94/98/; on_off_high_V 4 2.2// regulator off, TJ 25 C, typical threshold 1.4 V; on_off_low_V 4 //1.0 regulator on, TJ 25 C, typical threshold 1.2 V""",v,
            VREF(pg,1.8,9.88) if not v else (f'V_OUT = {v} V fixed, Feedback to the output','p. 3','The order code sets the voltage (p. 24).'),{**P5,'TAB':'GND'} if d2 else P5,'D2PAK-5 (TO-263-5)' if d2 else 'TO-220-5',70 if d2 else 65,True,2,52)
for m,f,rev,io,vsat,lim,ish,vlow,load,pins,pkg,ja in (
    ('LM2594DADJR2G','lm2594','Rev. 1','0.5',('/1.0/1.2','0.5'),'0.7/1.0/1.6','/50/200','8.0','0.1 to 0.5',{'1':'NC','2':'NC','3':'NC','4':'FB','5':'ON/OFF','6':'GND','7':'VIN','8':'OUTPUT'},'SOIC-8',175),
    ('LM2595DSADJR4G','lm2595','Rev. 4','1.0',('/1.0/1.2','1.0'),'1.2/2.1/2.4','/50/200','8.0','0.2 to 1.0',{'1':'Output','2':'Vin','3':'GND','4':'Feedback','5':'ON/OFF','TAB':'GND'},'D2PAK-5 (TO-263-5)',70),
    ('LM2596DSADJR4G','lm2596','Rev. 2','3.0',('/1.5/1.8','3.0'),'4.2/5.6/6.9','/80/200','8.5','0.5 to 3.0',{**P5,'TAB':'GND'},'D2PAK-5 (TO-263-5)',70)):
    simple(m,f,rev,io,vsat,lim,f"""vin 3 4.5//40; ref 4 1.193/1.23/1.267 typical at VIN 12 V, limits for {vlow} to 40 V and {load} A, TJ 25 C; vout 1 1.23//37; iq 4 /5.0/10 *1000 switch off, TJ 25 C; ish 4 {ish} ON/OFF at 5.0 V, TJ 25 C; f 4 135/150/165 TJ 25 C; dmax 4 /95/
on_off_high_V 4 2.2// regulator off, TJ 25 C, typical threshold 1.6 V; on_off_low_V 4 //1.0 regulator on, TJ 25 C, typical threshold 1.6 V""",'',VREF(9,1,3),pins,pkg,ja,pkg!='SOIC-8',3 if f=='lm2594' else 2,150)
for m,pk,ja,jc in (('VIPER12AS-E','SO-8',55,25),('VIPER12ADIP-E','DIP-8',45,15)):
    lc(m,'C7522',STM,'Rev 2',f'offline switcher with a 730 V, 27 ohm MOSFET and a 0.4 A peak limit, 60 kHz, 9 to 38 V supply, {pk}','SOURCE SOURCE FB VDD DRAIN DRAIN DRAIN DRAIN',dict(name=pk,loc='pins from the connection diagram on p. 6'),
     f"""vin 1 9//38 VDD; vabs 3 0//50 VDD; sw 3 -0.3//730 drain, start-up source off (VDD has reached the start threshold and stays above the stop threshold), TJ 25 to 125 C; sw_startup_abs_max_V 3 -0.3//400 drain, start-up source on, TJ 25 to 125 C; ja 3 //{ja} {pk}, 200 mm2 of copper; jc 3 //{jc} {pk}; swr 4 /27/30 *1000 0.2 A; iq 4 /3/5 *1000 not switching; supply_mA 4 /4.5/ switching; uvf 4 7/8/9; uvr 4 13/14.5/16; vdd_ovp_V 4 38/42/46; f 5 54/60/66 TJ 0 to 100 C; lim 5 0.32/0.4/0.48; sense_delay_ns 5 /200/; blanking_ns 5 /500/; ton 5 /700/; tsd 5 140/170/; tsdh 5 /40/""",
     'TJ 25 C, VDD 18 V',fixed('60 kHz',5),None,family='VIPER12A',why={'reference_V':OPTO,'equations.output_setting':OPTO,'tj_max_C':'The ratings call the junction temperature internally limited.'})


# --- Package outlines and land patterns, read from the rendered drawing of each sheet --------------------------------------------
# Body = [across the rows, along the rows, greatest height]; pin 1 is top left and y increases downwards, as on the board.
NONE = 'The sheet has a package drawing but prints no land pattern.'


def two(n,pitch,outer,pad,width,ep=None):
    """dual() from the printed outer distance of the pads."""
    return dual(n,pitch,round(outer-pad,4),pad,width,ep)


def quad(side,end,row,col,pad,width,pitch,ep=None):
    """Lands of a four-sided package: `side` pins on the left and right, `end` pins at the bottom and top, pad centres `row` and `col` apart."""
    at = lambda i,n:round((i-(n-1)/2)*pitch,4)
    L = [[-row/2,at(i,side),pad,width] for i in range(side)]+[[at(i,end),col/2,width,pad] for i in range(end)]
    L += [[-x,-y,w,h] for x,y,w,h in L]
    return [[i+1,*r] for i,r in enumerate(L)]+([['EP',0,0,*ep]] if ep else [])


def balls(rows,cols,dia,pitch=.4):
    return [['ABC'[r]+str(c+1),round((c-(cols-1)/2)*pitch,4),round((r-(rows-1)/2)*pitch,4),dia,dia] for r in range(rows) for c in range(cols)]


def without(lands,*pins):
    return [r for r in lands if r[0] not in pins]


def five(pitch,row,pad,width):
    """SOT-23-5: the six-pin pattern less the middle pad of the right row."""
    return [[4 if p==4 else 5 if p==6 else p,*r] for p,*r in dual(6,pitch,row,pad,width) if p!=5]


def box(pin,x0,x1,y0,y1):
    return [pin,round((x0+x1)/2,4),round((y0+y1)/2,4),round(x1-x0,4),round(y1-y0,4)]


SO8E = dual(8,1.27,5.74,2.2,.8)
S95 = dual(6,.95,2.4,.8,.63)
DFN33 = dual(8,.65,2.8,.5,.4,(1.25,2.7))
TSOP5 = five(.95,2.4,1.,.7)
SO751 = two(8,1.27,7.,1.52,.6)
SY6 = dual(6,.95,2.4,1.,.6)
R12 = dual(12,.5,2.8,.6,.23,(1.7,3.3))
R20 = quad(5,5,3.8,3.8,.6,.25,.5,(2.7,2.7))
R3X4 = quad(6,4,2.8,3.8,.6,.25,.5,(1.65,2.65))
LANDS15 = [[i+1,1.25-.5*i,-1.61,.25,.68] for i in range(6)]+[[7,0,-.748,3.9,.45],[8,0,.001,3.9,.45],[9,0,.654,3.9,.258]]+[[i+10,-1.25+.5*i,1.61,.25,.68] for i in range(6)]
RAA20 = [box(1,-1.375,1.375,-1.68,-.875),box(1,-1.95,0,-1.125,-.875),box(13,0,1.95,-1.125,-.875),[2,-.975,-.325,1.95,.3],[3,-1.65,.35,.6,.25],[4,-1.65,1.,.6,.25]]+\
        [[5+i,-1.25+.5*i,1.9,.25,.6] for i in range(6)]+[[11,1.65,1.,.6,.25],[12,1.65,.35,.6,.25]]+[[14+i,1.25-.5*i,-1.94,.25,.52] for i in range(6)]+[[20,0,.35,1.,.25]]
XR30 = [[1+i,2.592,1.5-.5*i,1.016,.3] for i in range(7)]+[[8+i,1.5-.5*i,-2.592,.3,1.016] for i in range(3)]+[box(11,-.15,.145,-3.4,-2.2),box(12,-.65,-.35,-3.4,-2.2),box(13,-1.15,-.85,-3.4,-2.2),
        box(14,-1.615,-1.35,-3.4,-2.2)]+[box(15+i,-3.4,-2.198,-2.15+.5*i,-1.85+.5*i) for i in range(5)]+[box(20,-2.9,-2.09,.35,.65),box(21,-3.4,-2.2,.865,1.15),box(22,-3.4,-2.2,1.35,1.65)]+\
       [box(23+i,-2.15+.5*i,-1.85+.5*i,2.2,3.4) for i in range(5)]+[box(28,.35,.635,2.2,3.4),[29,1.,2.592,.3,1.016],[30,1.5,2.592,.3,1.016],
        box('AGND',.37,1.885,-1.885,.188),box('SW',-1.615,.145,-2.2,.63),box('PGND',-2.198,-1.864,-2.15,.15),box('PVIN',-2.2,.635,.865,2.2)]
SIC46 = [[i+1,-2.525,y,.95,.35] for i,y in enumerate((-1.7,-1.05,-.4,.25,1.25,1.75))]+[box(p,x-.175,x+.175,2.35,3.) for p,x in ((7,-1.52),(8,-.87),(9,.26),(10,.76),(11,1.26))]+\
        [[12+i,2.525,y,.95,.35] for i,y in enumerate((1.9,1.4,.9))]+[box(13,2.05,2.35,.725,2.075)]+[[15+i,2.525,.25-.5*i,.95,.35] for i in range(5)]+[[20+i,1.75-.5*i,-2.525,.35,.95] for i in range(8)]+\
        [box(28,-1.7,1.7,-1.75,-.65),box(29,-1.75,-.65,-.35,2.35),box(30,-.35,1.17,-.35,.62),box(30,-.35,1.75,.62,2.35)]
SIC43 = [box(p,-2.3,-1.75,y-.15,y+.15) for p,y in ((1,-.825),(2,-.375),(3,.525),(4,.975))]+[box(p,x-.15,x+.15,1.575,2.3) for p,x in ((5,-1.475),(6,-1.025),(7,-.575),(8,.125),(9,.575),(10,1.025))]+[box(5,-1.625,.725,1.575,1.85)]+\
        [[11+i,1.9375,round(1.425-.45*i,4),.725,.3] for i in range(7)]+[[p,x,-1.9375,.3,.725] for p,x in ((18,1.475),(19,1.025),(20,.575),(21,.125),(22,-.575),(23,-1.025),(24,-1.475))]+\
        [box(25,-.3,1.275,-1.275,-.225),box(26,-1.75,-.6,-1.275,-.225),box(27,-1.75,1.075,.075,.53),box(27,-1.75,.425,.53,1.275),box(28,.695,1.275,.8,1.18)]
SO8A,SO8P,S6A,SO,SOP,S6B,S5S = [3.9,4.9,1.75],[3.9,4.96,1.7],[1.6,2.9,1.25],[3.9,4.9,1.75],[3.9,4.9,1.],[1.6,2.95,1.4],[1.5,3.,1.1]
PIHOLES = 'Through-hole part: the sheet prints a hole pattern (0.86 mm holes, 2.54 mm apart, rows 7.62 mm apart), but gives the pads as .06 in and as 1.41 mm, which do not agree.'
SO8C = without(dual(8,1.27,4.9,2.,.6),3)
DIPP,SMDG = [6.35,9.44,3.68],[6.35,9.44,3.98]


def gull(*missing):
    """SMD-8 of Power Integrations, printed in inches: pads .080 long, .420 over all; .046, .060, .060, .046 wide with left edges at 0, .086, .186, .286."""
    at = [round((e+w/2-.166)*25.4,3) for e,w in ((0,.046),(.086,.06),(.186,.06),(.286,.046))]
    return without([[i+1 if side<0 else 8-i,side*4.318,at[i],2.032,(1.168,1.524,1.524,1.168)[i]] for side in (-1,1) for i in range(4)],*missing)


# parts (pattern), page of the drawing, body, lands (or the reason why there are none)
OUTLINES = [
    ('AOZ1(015|016|017|031|240|212)AI',13,SO8A,SO8E),('AOZ(1210|3015)AI',12,SO8A,SO8E),
    ('AOZ1036PI',15,SO8P,SO8E+[['EP',0,0,2.71,3.7]]),('AOZ(1050|1051|3013|3017|3018|3024)PI',12,SO8P,SO8E+[['EP',0,0,2.71,3.7]]),('AOZ3015PI',11,SO8P,SO8E+[['EP',0,0,2.71,3.7]]),('AOZ6605PI',14,SO8P,SO8E+[['EP',0,0,2.71,3.7]]),
    ('AOZ1083CI',10,S6A,S95),('AOZ1282CI-1',11,S6A,S95),('AOZ6682CI',12,[1.6,2.9,.95],S95),('AOZ6683CI',13,[1.6,2.9,.95],S95),
    ('AOZ(1281|1084)DI',10,[2.,2.,.8],dual(8,.5,1.7,.3,.25,(.9,1.5))),('AOZ1282DI',11,[2.,2.,.8],dual(8,.5,1.7,.3,.25,(.9,1.5))),
    ('AOZ662[23]DI',13,[3.,3.,.9],DFN33),('AOZ6662DI',14,[3.,3.,.9],DFN33),('AOZ6663DI',15,[3.,3.,.9],DFN33),
    ('AOZ3101DI',12,[3.,3.,.9],'The printed land pattern does not give the length of the pads.'),('AOZ3103DI',11,[3.,3.,.9],'The printed land pattern does not give the length of the pads.'),
    ('AOZ1905DI',14,[3.,3.,.8],dual(10,.5,2.6,.4,.25,(1.65,2.38))),('AOZ1915DI',12,[3.,4.,1.],dual(12,.5,2.7,.5,.23)+[box('OUT',-.8,.8,-1.75,-.715),box('GND',-.8,.8,-.315,1.75)]),
    ('AOZ12[36]7QI-01',14,[4.,4.,1.],'The printed land pattern leaves the position of several pads without a dimension.'),('AOZ1268QI-01',13,[4.,4.,1.],'The printed land pattern leaves the position of several pads without a dimension.'),
    ('BD9E100FJ-LB-E2',29,[3.9,4.9,1.65],NONE),('BD9C301FJ-E2',19,[3.9,4.9,1.65],NONE),('BD9E301EFJ-LB-E2',29,SOP,NONE),('BD9C[456]01EFJ-E2',19,SOP,NONE),('BD9D320EFJ-E2',22,SOP,NONE),('BD9E303EFJ-LB-E2',27,SOP,NONE),
    ('BD9E302EFJ-E2',40,SOP,NONE),('BD9G201EFJ-LB-E2',27,SOP,NONE),('BD9G101G-TR',24,S6A,NONE),('BD9G102G-LBTR',26,S6A,NONE),
    ('ISL85415FRZ',30,[3.,4.,1.],R12),('ISL854(18|10)FRZ',21,[3.,4.,1.],R12),('ISL85412FRTZ',19,[3.,3.,.8],dual(8,.5,2.8,.6,.25,(1.64,2.38))),('ISL85413FRTZ',20,[3.,3.,.8],dual(8,.5,2.8,.6,.25,(1.64,2.38))),
    ('ISL85402IRZ',22,[4.,4.,1.],R20),('ISL85403FRZ',24,[4.,4.,1.],R20),('ISL91110IRAZ',13,[4.,4.,1.],R20),('ISL91127IRAZ',12,[4.,4.,1.],R20),('ISL85033IRTZ',25,[4.,4.,.8],quad(7,7,3.8,3.8,.6,.2,.4,(2.5,2.5))),
    ('ISL8016IRAJZ',22,[3.,4.,1.],R3X4),('ISL8018IRAJZ',21,[3.,4.,1.],R3X4),('ISL91107IRTAZ',13,[3.,4.,.8],R3X4),('ISL85009FRZ',20,[3.5,3.5,.8],LANDS15),('ISL85014FRZ',21,[3.5,3.5,.8],LANDS15),
    ('ISL8002BIRZ',22,[2.,2.,.8],dual(8,.5,1.9,.5,.25,(.8,1.45))),('ISL8013AIRZ',17,[4.,4.,1.],quad(4,4,3.6,3.6,.8,.28,.65,(2.1,2.1))),('ISL8014AIRZ',16,[4.,4.,1.],quad(4,4,3.6,3.6,.8,.28,.65,(2.1,2.1))),
    ('ISL9120IIAZ',13,[1.41,1.41,.55],balls(3,3,.24)),('ISL9113ERAZ',14,[2.,2.,1.],dual(8,.5,1.9,.5,.22,(.9,1.55))),('ISL975(16|19A)IUZ',9,[3.,3.,1.1],dual(8,.65,4.4,1.4,.4)),
    ('ISL97656IRTZ',9,[3.,3.,.8],dual(10,.5,2.8,.6,.25,(1.64,2.38))),('ISL97634IRT..Z-T',12,[3.,2.,.8],dual(8,.5,2.8,.6,.25,(1.8,1.65))),('ISL97631IHTZ-T7',8,[1.6,2.9,1.],NONE),('ISL8009AIRZ-T',13,[3.,2.,1.],dual(8,.5,2.8,.6,.25,(1.8,1.65))),
    ('ISL8011IRZ',10,[3.,3.,.95],NONE),('ISL8012IRZ',17,[3.,3.,.9],'The printed land pattern does not give the distance between the two rows of pads.'),
    ('RAA211(230|320)4GP3#JA0',22,[1.6,2.9,1.1],dual(6,.95,2.4,1.2,.6)),('RAA211250GSP#HA0',22,[4.4,5.,1.2],dual(16,.65,5.65,1.45,.35,(2.7,2.7))),('RAA211250GNP#HA0',21,[3.5,4.,.9],RAA20),
    ('NCP1521BSNT1G',13,S5S,TSOP5),('NCP1529ASNT1G',15,S5S,TSOP5),('NCP5007SNT1G',21,S5S,TSOP5),('NCP1400ASN..T1G',17,S5S,TSOP5),('NCP140(2SN..|3SN|6SN)T1G',19,S5S,TSOP5),
    ('NCP1532MUAATXG',16,[3.,3.,.55],two(10,.5,3.3048,.5651,.3008,(1.8508,2.6016))),('NCP1597BMNTWG|NCP1422MNR2G',13,[3.,3.,1.],two(10,.5,3.3,.55,.3,(1.9,2.64))),('NCP1589[AB]MNTWG',11,[3.,3.,1.],two(10,.5,3.3,.55,.3,(1.9,2.64))),
    ('NCP1599MNTWG',15,[3.,3.,1.],two(6,.95,3.31,.63,.45,(1.7,2.6))),('NCP3063B?DR2G',18,SO,SO751),('NCP306(4B?|6)DR2G',19,SO,SO751),('NCP15(79|80)DR2G',12,SO,SO751),('NCP1587A?DR2G',16,SO,SO751),('NCP1252.DR2G',20,SO,SO751),
    ('NCP1380.DR2G',26,SO,SO751),('UC[23]84[23]BD1R2G',21,SO,SO751),('UC[23]84[45]BD1R2G',18,SO,SO751),('NCP3135MNTXG',13,[3.,3.,1.],quad(4,4,2.69,2.69,.61,.3,.5,(1.78,1.78))),
    ('NCP1421DMR2G',14,[3.,3.,1.1],two(8,.65,5.25,.8,.48)),('NCP1423DMR2G',15,[3.,3.,1.1],two(10,.5,5.28,1.04,.32)),('NCP1034DR2G',25,[3.9,9.9,1.75],two(16,1.27,6.4,1.12,.58)),
    ('NCP1397.DR2G',27,[3.9,9.9,1.75],without(two(16,1.27,6.4,1.12,.58),13)),('NCP1253.SN.*',15,S5S,two(6,.95,3.2,.95,.6)),('NCV890100MWTXG',18,[3.,3.,1.],two(8,.65,3.3,.53,.4,(1.66,2.46))),
    ('NCV890200PDR2G',18,SO,two(8,1.27,7.,1.52,.76,(2.51,3.2))),('NCP6324.MTAATBG',15,[2.,2.,.8],two(8,.5,2.3,.5,.3,(1.,1.7))),('NCP6334.MTAATBG',14,[2.,2.,.8],two(8,.5,2.3,.5,.3,(1.,1.7))),('FAN5331SX',10,[1.6,2.9,1.45],five(.95,2.6,1.1,.6)),
    ('FAN4860UC5X',17,[.88,1.23,.625],balls(3,2,.2)),('FAN48610UC50X',12,[1.215,1.215,.62],balls(3,3,.215)),('FAN4861[59]UC..X',11,[1.215,1.215,.62],balls(3,3,.215)),
    ('UC[23]843BD1013TR',13,SO,NONE),('VIPer22AS-E',18,SO,NONE),('VIPer22ADIP-E',17,[6.35,9.27,5.33],NONE),('VIPER26LN',20,[6.35,9.27,5.33],NONE),('L6599ADTR',33,[3.9,9.9,1.75],two(16,1.27,6.6,1.25,.55)),('L6599DTR',34,[3.9,9.9,1.75],NONE),('SG3525AP',11,[3.9,9.9,1.75],NONE),
    ('AP64(351|500)SP-13',25,[3.9,4.9,1.5],two(8,1.27,6.5,1.505,.802,(2.613,3.502))),('AP64502QSP-13',20,[3.9,4.9,1.5],two(8,1.27,6.5,1.505,.802,(2.613,3.502))),
    ('AP6220[01]Z6-7',22,[1.2,1.6,.6],dual(6,.5,1.27,.67,.3)),('AP62250Z6-7',20,[1.2,1.6,.6],dual(6,.5,1.27,.67,.3)),('AP62200WU-7',22,[1.6,2.9,1.],two(6,.95,3.2,1.,.7)),('AP62250WU-7',20,[1.6,2.9,1.],two(6,.95,3.2,1.,.7)),
    ('AP3032KTR-G1',12,[1.6,2.92,1.45],NONE),('AP3019AKTR-G1',10,[1.6,2.96,1.45],NONE),('PAM2803AAF095',8,[1.6,2.9,1.1],NONE),('PAM242[123]AECADJR',9,SO,NONE),
    ('SY8201ABC',4,S6B,SY6),
    ('XL7005A',9,SO,NONE),('LGS5145',16,[1.6,2.9,1.45],dual(6,.95,2.6,1.1,.6)),('LGS6302B5',25,[1.6,2.9,1.45],five(.95,2.6,1.1,.6)),
    ('LGS63042EP',19,SO,dual(8,1.27,5.4,1.55,.6,(2.71,3.4))),('BL8039CB5TR',7,[1.6,2.9,1.3],NONE),('TX4139',8,[3.9,4.9,1.65],NONE),('PT4115B89E',17,[2.45,4.5,1.6],NONE),
    ('MCP1664T-E/OT',23,[1.55,2.9,1.45],five(.95,2.8,1.1,.6)),('MCP16301T-E/CH',31,[1.55,2.9,1.45],dual(6,.95,2.8,1.1,.6)),('TMI7003C',16,[3.,3.,.6],NONE),('RT8075ZQW',11,[3.,3.,.8],NONE),('RT8097AHGB',15,[1.6,2.896,1.295],NONE),
    ('RT8458AGJ6',13,[1.6,2.896,1.],NONE),('RT6258BGQUF',22,[3.,3.,.6],NONE),('RT6365GSP',34,[3.905,4.9,1.753],two(8,1.27,6.8,1.3,.7,(2.4,3.4))),
    ('SiC401ACD-T1-GE3',29,[5.,5.,.9],NONE),('SiC431.ED-T1-GE3',22,[4.,4.,.8],SIC43),('SiC46.ED-T1-GE3',27,[5.,5.,.8],SIC46),('XR7620.EL.*',20,[5.,5.,1.],XR30),
    ('MIC28517T-E/PHA',32,[6.,6.,.9],'The land pattern drawing is there, but the page with the sizes of the pads (sheet 2 of 2) is missing in this copy.'),
    ('LNK3[0-9]{3}P',21,DIPP,PIHOLES),('LNK3[0-9]{3}G-TL',22,SMDG,gull(3)),('LNK3[0-9]{3}D-TL',23,SO,SO8C),('LNK30.PN',15,DIPP,PIHOLES),('LNK30.GN-TL',16,SMDG,gull(6)),('LNK30.DN-TL',17,SO,SO8C),
    ('TNY2(7[4-9]|80)PN|TNY2(8[4-9]|90)PG',21,DIPP,PIHOLES),('TNY2(7[4-9]|80)GN-TL',22,SMDG,gull(3)),('TNY28[4-8]DG-TL',22,SO,SO8C),
    ('TNY2(8[4-9]|90)KG-TL',23,[8.89,10.16,2.49],without(dual(12,1.78,10.9,1.7,.71,(5.51,8.15)),5)),
    ('BD9E104FJ-E2',29,[3.9,4.9,1.65],NONE),('BD9E200FP4-ZTL',34,[1.6,2.9,.95],NONE),('BD9E201FP4-ZTL',36,[1.6,2.9,.95],NONE),('BD9E202FP4-ZTL',34,[1.6,2.9,1.1],NONE),('BD9E304FP4-LBZTL',42,[1.6,2.92,.95],NONE),
    ('BD9G500EFJ-LAE2',35,SOP,NONE),('BD9D300MUV-E2',38,[3.,3.,1.],NONE),
    ('NCP1251.SN.*',24,S5S,two(6,.95,3.2,.95,.6)),('NCP1203D.*',15,SO,SO751),('NCP1200D.*',16,SO,SO751),('NCV8871.*',20,SO,SO751),('NCV8873.*',12,SO,SO751),('NCV890430MW.*',10,[3.,3.,1.],two(8,.65,3.3,.53,.4,(1.66,2.46))),
    ('LM2575D2T.*|LM2576D2T.*',28,[9.19,10.02,4.57],D2P),('LM257[56]T-.*',27,[10.22,15.05,4.57],'Through-hole package: the sheet prints no hole pattern.'),('LM2595DS.*',23,[9.19,10.02,4.57],D2P),('LM2596DS.*',26,[9.19,10.02,4.57],D2P),
    ('LM2594D.*',22,SO,SO751),('VIPER12AS-E',18,SO,NONE),('VIPER12ADIP-E',17,[6.35,9.27,5.33],NONE),
    ('MT2492',9,[1.6,2.9,1.45],dual(6,.95,2.6,1.2,.6)),('XL4015E1',9,[8.7,10.16,4.7],NONE),('AP3211KTR-G1',9,[1.6,2.96,1.45],None),('PAM2401SCADJ',9,[3.,3.,1.1],None),('NCP3170[AB]DR2G',26,[3.9,4.9,1.75],None),
]
for pattern,page,body,lands in OUTLINES:
    hit = [m for m in F if re.fullmatch(pattern,m)]
    if not hit:
        raise ValueError(f'no part for the outline {pattern}')
    for m in hit:
        p = F[m]['package'] = dict(F[m]['package'],body_mm=body)
        if lands is None:                           # the lands are in the entry already
            p['loc'] += f'; body (greatest height) from the drawing on p. {page}'
            continue
        if isinstance(lands,str):
            F[m]['no_lands'] = lands
        else:
            p['lands_mm'] = lands
        p['loc'] += f'; body (greatest height){"" if isinstance(lands,str) else " and lands"} from the drawing on p. {page}'
for m,t in {'LGS63042EP':'the exposed pad is the opening of the solder mask','RT6365GSP':'the exposed pad is option 2 of the drawing (2.40 x 3.40 mm, the long side along the pins), the one that the ordering code SP names on p. 2',
            'MCP1664T-E/OT':'the pad sizes are printed as maxima','MCP16301T-E/CH':'the pad sizes are printed as maxima'}.items():
    F[m]['package']['loc'] += '; '+t
for m in F:
    if F[m]['package'].get('body_mm') is DIPP:
        F[m]['package']['loc'] += '; the height is that of the plastic body alone, which sits at least 0.38 mm above the board'
    if F[m]['package'].get('body_mm') is SMDG:
        F[m]['package']['loc'] += '; the height is the highest body (3.68) plus the highest stand-off (0.30)'
    if m.startswith('XR7620'):
        F[m]['package']['loc'] += '; pin 20 is not dimensioned there and was scaled from the drawing'
    if m.startswith('SiC46'):
        F[m]['package']['loc'] += '; the strip that joins pins 12 to 14 was scaled from the drawing'
for m in F:
    p = F[m]['package']
    if p['name'].startswith('DFN, 8 leads'):
        p['name'] = p['name'].replace('DFN, 8 leads',f'DFN-8 {p["body_mm"][0]:g}x{p["body_mm"][1]:g}')
    if re.fullmatch('NCP101[0-4]ST.*|FAN4860UMP5X',m):
        F[m]['no_lands'] = f'The sheet has no drawing of the {"UMLP-6" if m[0]=="F" else "SOT-223"} package, so neither body size nor land pattern is given.'


# --- Ratings of the switch pin that the sheet prints relative to the input, and those for short pulses -------------------------------
# parts, page, words of the page (spaces taken out), pin, volts above the input, lowest volts, name of the input
# `.*?0.3V` where the text layer loses the sign: those were read on the page
ABOVE = [
    ('XL(4015E1|7005A)',4,'VSW-0.3toVin','SW',0,-.3,'VIN'),('MT2492',2,'SWVoltage.*?0.3Vto.Vin.0.5V.','SW',.5,-.3,'VIN'),('NCP3170[AB]DR2G',3,'VSWVIN.0.3V-0.7V','VSW',.3,-.7,'VIN'),('AP3441SHE-7B',4,'LXPinVoltage-0.3toVIN.0.3','LX',.3,-.3,'VIN'),
    ('BD9E(301EFJ-LB|303EFJ-LB|302EFJ|100FJ-LB)-E2',5,'SWInputVoltageVSW-0.5toVIN.0.3','SW',.3,-.5,'VIN'),('BD9(A[346]|B[2-6])00MUV-E2|BD9D300MUV-E2',5,'SW(Terminal)?VoltageVSW-0.3toVPVIN.0.3','SW',.3,-.3,'PVIN'),
    ('BD9B30(4QWZ|5QUZ)-E2|BD9E20[012]FP4-ZTL|BD9E304FP4-LBZTL',5,'SW(Terminal)?VoltageVSW-0.3toVIN.0.3','SW',.3,-.3,'VIN'),('BD9G500EFJ-LAE2',5,'SWPinVoltageVSW-0.5toVIN.0.3','SW',.3,-.5,'VIN'),
    ('ISL85415FRZ',7,'PHASEtoGND.DC.-0.3VIN.0.3.DC.','PHASE',.3,-.3,'VIN'),('ISL854(18|10)FRZ',6,'PHASEtoGND.*?0.3VtoVIN.0.3V.DC.','PHASE',.3,-.3,'VIN'),('ISL8541[23]FRTZ',5,'PHASEtoGND.*?0.3VtoVIN.0.3V.DC.','PHASE',.3,-.3,'VIN'),
    ('ISL8011IRZ',2,'EN,MODE,PHASE,POR.*?0.3VtoVCC.0.3V','PHASE',.3,-.3,'VCC, the supply of the control circuit'),('RAA2113204GP3#JA0|RAA211250G.P#HA0',6,'SW-0.7VIN.0.3V','SW',.3,-.7,'VIN'),
    ('AOZ1281DI|AOZ1084DI|AOZ1083CI',3,'LXtoGND-0.7VtoVVIN.2V','LX',2,-.7,'VIN'),('AOZ1282(CI-1|DI)|AOZ12(10|12|40)AI|AOZ(6605PI|6622DI|6623DI|6662DI|6663DI|3101DI|3103DI)',3,'LXtoGND-0.7VtoV?VIN.0.3V','LX',.3,-.7,'VIN'),
    ('AOZ1016AI',3,'LXtoAGND-0.3VtoVIN.0.3V','LX',.3,-.3,'VIN'),('AOZ1017AI',4,'LXtoAGND-0.7VtoVIN.0.3V','LX',.3,-.7,'VIN'),('AOZ(1015AI|1031AI|1036PI|1050PI|1051PI|3013PI|3015AI|3015PI|3017PI|3018PI|3024PI)',3,'LXtoAGND-0.7VtoVIN.0.3V','LX',.3,-.7,'VIN'),
    ('AOZ668[23]CI',3,'SwitchingNodeDC.*?-0.3VtoVIN.0.3V','LX',.3,-.3,'VIN'),('AP64(351|500|502Q)SP-13',5,'-0.3toVIN.0.3.DC.','SW',.3,-.3,'VIN'),('AP62(200|201|250)(WU|Z6)-7',4,'-1.0toVIN.0.3.DC.','SW',.3,-1,'VIN'),
    ('SY8201ABC',2,'LX,ENVoltage.*?VIN.0.3V','LX',.3,None,'IN'),
    ('TX4139',2,'VSW.*?0.3VtoVIN.0.3V','SW',.3,-.3,'VIN'),('RT8075ZQW',3,'LX1,LX2PinVoltage.*?-0.3Vto.VIN.0.3V.','LX1, LX2',.3,-.3,'VIN'),
    ('RT8097AHGB',5,'LXPinSwitchVoltage.*?-0.3Vto.VIN.0.3V.','LX',.3,-.3,'VIN'),('RT6258BGQUF',6,'SwitchVoltage,VLX.*?-0.3Vto.VIN.0.3V.','LX',.3,-.3,'VIN'),('MIC28517T-E/PHA',3,'SW,ILIMtoPGND.*?0.3Vto.PVIN.0.3V.','SW',.3,-.3,'PVIN'),
    ('NCP1521BSNT1G',3,'MaximumVoltageEN,FB,LXVmaxVIN.0.3V','LX',.3,-.3,'VIN; no pin above 7.0 V'),('NCP1597BMNTWG|NCP1599MNTWG',3,'LXtoGNDVin.0.7V','LX',.7,-.7,'VCCP'),
]
# parts, page, words, pin and pulse length, lowest volts, highest volts (a text such as '+2': above the input)
PULSE = [
    ('NCP3170[AB]DR2G',3,'for35nsVSWSTVIN.10V-5V','VSW, 35 ns',-5,'+10'),('AP3441SHE-7B',4,'-3toVIN.3for<20ns','LX, below 20 ns',-3,'+3'),('BD9E20[01]FP4-ZTL',5,'SWVoltage.(5|10)nspulsewidth.VSWAC-3V','SW, {} ns',-3,None),
    ('BD9E202FP4-ZTL',5,'SWVoltage.5nspulsewidth.VSWAC-4V','SW, 5 ns',-4,None),('BD9E304FP4-LBZTL',5,'SWVoltage.30nspulsewidth.VSWAC-3V','SW, 30 ns',-3,None),
    ('ISL85415FRZ',7,'PHASEtoGND-243.20ns.','PHASE, 20 ns',-2,43),('ISL854(18|10)FRZ',6,'PHASEtoGND.*?2Vto.?44V.20ns.','PHASE, 20 ns',-2,44),('ISL8541[23]FRTZ',5,'PHASEtoGND.*?2Vto44V.20ns.','PHASE, 20 ns',-2,44),
    ('ISL85033IRTZ',8,'PHASE1/2toGND.*?7V.<10ns.','PHASE1, PHASE2, below 10 ns',-7,None),('ISL801[68]IRAJZ',{'ISL8016IRAJZ':7,'ISL8018IRAJZ':6},'PHASE[.-]*1.5V.100ns.*?7V.20ms.','PHASE, lowest 100 ns, highest 20 ms',-1.5,7),
    ('ISL8002BIRZ',6,'PHASE[.-]*1.5V.100ns.*?7V.20ms.','PHASE, lowest 100 ns, highest 20 ms',-1.5,7),('ISL801[34]AIRZ',{'ISL8013AIRZ':5,'ISL8014AIRZ':4},'LX[.-]*1.5V.100ns.*?7V.20ms.','LX, lowest 100 ns, highest 20 ms',-1.5,7),
    ('ISL8012IRZ',5,'LX[.-]*1.5V.100ns.','LX, 100 ns',-1.5,None),('ISL850(09|14)FRZ',{'ISL85009FRZ':5,'ISL85014FRZ':6},'PHASEtoGND[.-]*2Vto.22V.40ns.','PHASE, 40 ns',-2,22),('ISL9113ERAZ',6,'Pulse<10ns.*?0.5Vto8.0V','SW, below 10 ns',-.5,8),
    ('AOZ1282(CI-1|DI)',3,'LXtoGNDtransient<10ns-3V','LX, below 10 ns',-3,None),('AOZ1031AI',3,'LXtoAGND-3Vfor20nS','LX, 20 ns',-3,None),('AOZ1036PI',3,'LXtoAGND23V.<50ns.','LX, below 50 ns',None,23),('AOZ3015AI',3,'LXtoAGND.<20ns.-5Vto20V','LX, below 20 ns',-5,20),('AOZ3015PI',3,'LXtoAGND.<20ns.-5Vto22V','LX, below 20 ns',-5,22),
    ('AOZ(1050|1051|3013|3017|3018|3024)PI',3,'LXtoAGND.20ns.-5Vto22V','LX, 20 ns',-5,22),('AOZ(3101DI|3103DI|6605PI|662[23]DI|666[23]DI)',3,'LXtoGND(Transient)?.20ns.-5Vto22V','LX, 20 ns',-5,22),('AOZ668[23]CI',3,'SwitchingNodeTransient.20ns..*?-5Vto22V','LX, 20 ns',-5,22),
    ('AOZ12[36]7QI-01',5,'LXtoPGNDTransient.t<20ns..*?7VtoVIN.7V','LX, below 20 ns',-7,'+7'),('AOZ1268QI-01',4,'LXtoPGNDTransient.t<20ns..*?7VtoVIN.7V','LX, below 20 ns',-7,'+7'),
    ('AP64(351|500|502Q)SP-13',5,'-2.5toVIN.2.0.20ns.','SW, 20 ns',-2.5,'+2'),('AP62(200|201|250)(WU|Z6)-7',4,'-2.5toVIN.2.0.20ns.','SW, 20 ns',-2.5,'+2'),
    ('SY8201ABC',2,'DynamicLXvoltagein50nsduration.*?IN.3VtoGND-4V','LX, 50 ns',-4,'+3'),('TMI7003C',2,'LXVoltage.<10nstransient.-2.5.7.5V','LX, below 10 ns (below 5 ns: -3.5 to 8.5 V)',-2.5,7.5),
    ('XR7620.EL.*',2,'transientis-5Vforlessthan50ns','SW, below 50 ns',-5,None),('RT8097AHGB',5,'<20ns.*?-4.5Vto7.5V','LX, below 20 ns',-4.5,7.5),('RT6258BGQUF',6,'<30ns.*?-5Vto28V','LX, below 30 ns',-5,28),('RT6365GSP',10,'SW.t.100ns..*?-5Vto70V','SW, 100 ns or less',-5,70),
    ('SiC46[1-4]ED-T1-GE3',3,'SW/PHASE.AC.ReferencetoPGND.100ns-10to72','SW and PHASE, 100 ns',-10,72),('SiC431.ED-T1-GE3',3,'SW/PHASE.AC.100ns.referencetoPGND-8to.30','SW and PHASE, 100 ns',-8,30),('SiC401ACD-T1-GE3',4,'LX.transient<100ns.toPGND-2to20','LX, below 100 ns',-2,20),
    ('NCP159(7B|9)MNTWG',3,'Vin.1.0.t<20ns..*?-5.0.t<100ns.','LX, highest below 20 ns, lowest below 100 ns',-5,'+1'),('NCP3135MNTXG',4,'Pulse<20ns,E=5mJ-310','SW, below 20 ns, 5 mJ',-3,10),('NCP1579DR2G',3,'-5.0Vfor<50ns','PHASE, below 50 ns',-5,None),('NCP1580DR2G',3,'-2.0V,t<50ns','PHASE, below 50 ns',-2,None),
    ('NCP1587A?DR2G',3,'40V<50ns-10Vfor<200ns','PHASE, highest below 50 ns, lowest below 200 ns',-10,40),('NCP1589[AB]MNTWG',3,'40Vfor<100ns-10Vfor<200ns','LX, highest below 100 ns, lowest below 200 ns',-10,40),
    ('NCV890[12]00.*|NCV890430MW.*',3,'MinVoltageSW-20ns-3.0V','SW, 20 ns',-3,None),('FAN4860U.*',3,'Transient.10ns,3MHz-1.06.5','SW, 10 ns, 3 MHz',-1,6.5),('FAN48610UC50X',3,'Transient.10ns,3MHz-1.08.0','SW, 10 ns, 3 MHz',-1,8),('FAN4861[59]UC..X',4,'Transient.10ns,3MHz-1.08.0','SW, 10 ns, 3 MHz',-1,8),
    ('RAA2112304GP3#JA0',6,'SW.20nstransient.-328V','SW, 20 ns',-3,28),('RAA2113204GP3#JA0',6,'SW.20nstransient.-3VIN.2V','SW, 20 ns',-3,'+2'),('RAA211250G.P#HA0',6,'SWTransient-3.for15ns.VIN.2V','SW, lowest 15 ns, highest without a time',-3,'+2'),
]
for line in """ISL854(10|18)FRZ|ISL8541[23]FRTZ;
NCP1529ASNT1G|NCP1532MUAATXG; sw 4 -0.3//7.0 all pins
NCP142[12].*; sw 3 -0.3//5.5 all input and output pins, LX among them
NCP1423DMR2G; sw 2 -0.3//6.0 all input and output pins, LX among them
NCP5007SNT1G; sw 4 //28 pin Vout, which joins the inductor and the diode""".split('\n'):
    pattern,rows = line.split(';',1)
    for m in [m for m in F if re.fullmatch(pattern,m)]:
        F[m]['rows'] = '\n'.join([r for r in F[m]['rows'].split('\n') if not r.startswith('sw_abs_max_V|')]+([full(rows,'')] if rows.strip() else []))
for pattern,why in (('BL8039CB5TR','The ratings give a voltage only for the input.'),):
    for m in [m for m in F if re.fullmatch(pattern,m)]:
        F[m]['gaps']['sw_abs_max_V'] = why
for r in ABOVE+PULSE:
    if not any(re.fullmatch(r[0],m) for m in F):
        raise ValueError(f'no part for the switch rating {r[0]}')


def switch_ratings(mpn,pages,P,why):
    """Add the ratings of ABOVE and PULSE; refuse a converter with a switch inside that has no rating of the switch pin and no reason."""
    said = lambda page,words:re.search(words,re.sub(r'\s','',pages[page-1]).replace('\u2212','-'))
    hit = lambda T:[(r[1][mpn] if isinstance(r[1],dict) else r[1],*r[2:]) for r in T if re.fullmatch(r[0],mpn)]
    for page,words,pin,over,low,supply in hit(ABOVE):
        if not said(page,words):
            raise ValueError(f'{mpn}: {words} is not on p. {page}')
        P['sw_abs_max_above_vin_V'] = dict(max=float(over),cond=f'{pin}, absolute maximum above {supply}'+('' if low is None else f'; lowest {low:g} V to ground'),src='ds',loc=f'p. {page} absolute maximum ratings')
        why['sw_abs_max_V'] = 'Printed relative to the input: see sw_abs_max_above_vin_V.'
    for page,words,pin,low,high in hit(PULSE):
        found = said(page,words)
        if not found:
            raise ValueError(f'{mpn}: {words} is not on p. {page}')
        if '{}' in pin:
            pin = pin.format(found[1])
        loc,over = f'p. {page} absolute maximum ratings',isinstance(high,str)
        span = dict(**({} if low is None else dict(min=float(low))),**({} if high is None or over else dict(max=float(high))))
        if span:
            P['sw_pulse_abs_max_V'] = dict(**span,cond=pin,src='ds',loc=loc)
        if over:
            P['sw_pulse_abs_max_above_vin_V'] = dict(max=float(high),cond=pin+', above the input',src='ds',loc=loc)
    if {'switch_high_side_mohm','switch_low_side_mohm','switch_mohm','switch_vce_sat_V','switch_leakage_uA'}&set(P) and not {'sw_abs_max_V','sw_abs_max_above_vin_V'}&set(P) and 'sw_abs_max_V' not in why:
        raise ValueError(f'{mpn}: no rating of the switch pin')


# --- Net of every exposed pad, read from the pin table or the pin drawing of each sheet ---------------------------------------------
# A pad that the sheet leaves unnamed is called UNSPECIFIED and has a gap; it must not be joined to a net by guess.
PADS = [
    ('AOZ(1036|1050|1051|3013|3015|3017|3018|3024|6605)PI|AOZ3103DI',{'EP':'LX'},''),('AOZ1915DI',{'OUT':'OUT','GND':'GND'},''),('AOZ(1281|1282|1084)DI',{'EP':'GND'},'not needed electrically, may be joined to GND'),('AOZ(662[23]|666[23])DI',{'EP':'GND'},''),
    ('AOZ3101DI',{'EP':'GND'},'the pin drawing and p. 11 name GND, while the text of pin 3 speaks of an exposed pad LX'),('AOZ1905DI',{'EP':'GND'},'by the layout of p. 10, no other statement'),('AOZ12[36][78]QI-01',{'IN':'IN','LX':'LX'},''),
    ('AP3441SHE-7B',{'EP':'GND'},'not connected inside, ground plane recommended'),('BD9[A-G].*(EFJ|MUV|QWZ|QUZ).*',{'EP':'GND'},'joined to the ground plane of the board'),('ISL854(15|18|10)FRZ|ISL8541[23]FRTZ',{'EP':'GND'},''),
    ('ISL8540[23][IF]RZ',{'EP':'GND'},'not connected inside, must lie on the ground plane'),('ISL85033IRTZ|ISL801[68]IRAJZ|ISL801[34]AIRZ',{'EP':'SGND'},''),('ISL8002BIRZ|ISL9113ERAZ|ISL911(10|27)IRAZ|ISL91107IRTAZ|ISL801[12]IRZ',{'EP':'PGND'},''),
    ('ISL97634IRT..Z-T|ISL8009AIRZ-T',{'EP':'GND'},''),('AP64.*SP-13|PAM242.AECADJR|XL7005A|LGS63042EP|TMI7003C|RT8075ZQW|FAN4860UMP5X',{'EP':'GND'},''),('TX4139',{'EP':'ILIM'},''),('XR7620.*',{'AGND':'AGND','SW':'SW','PGND':'PGND','PVIN':'PVIN'},''),
    ('RT6365GSP',{'EP':'NC'},'not connected inside'),('MIC28517T-E/PHA',{'PGND':'PGND','PVIN':'PVIN','SW':'SW'},''),('SiC401ACD-T1-GE3',{'PAD1':'AGND','PAD2':'VIN','PAD3':'LX'},''),('NCP1532MUAATXG|NCP1599MNTWG|NCV890.*',{'EP':'GND'},''),
    ('NCP1597BMNTWG|NCP3135MNTXG',{'EP':'PGND'},''),('NCP63[23]4.MTAATBG',{'EP':'AGND'},'not connected inside, soldered to ground'),('RAA211250GSP#HA0',{'EP':'AGND'},''),
    ('ISL97656IRTZ|NCP1422MNR2G|NCP1589[AB]MNTWG',{'EP':'UNSPECIFIED'},''),
]
for pattern,nets,remark in PADS:
    hit = [m for m in F if re.fullmatch(pattern,m)]
    if not hit:
        raise ValueError(f'no part for the pads {pattern}')
    for m in hit:
        F[m]['pads'] = nets
        if remark:
            F[m]['package']['loc'] += '; exposed pad: '+remark
        if 'UNSPECIFIED' in nets.values():
            F[m]['gaps']['package.pins.EP'] = 'The sheet draws an exposed pad and gives it no name and no net.'
for m in F:
    p = F[m]['package']
    if 'body_mm' in p:                              # the order of the library: the longer side, the other side, the greatest height
        a,b,c = p['body_mm']
        p['body_mm'] = [max(a,b),min(a,b),c]
    if re.fullmatch('NCP1200.*|NCP1203.*|NCP101[0-4].*',m):
        F[m]['nomodel'] = 'The first page names SPICE models on the site of the maker; none was fetched.'
# parts without a clock: the way of control, named on the page
for pattern,page,words in (('ISL9120IIAZ',1,'PFM'),('PT4115B89E',1,'Hysteretic Control'),('NCP5007SNT1G',1,'PFM'),('NCP1402SN..T1G',2,'PFM'),('NCP140[36]SNT1G',1,'PFM'),('NCP142[123].*',1,'PFM'),('NCP1380.DR2G',1,'Quasi-Resonant')):
    for m in [m for m in F if re.fullmatch(pattern,m)]:
        said = F[m]['gaps'].pop('equations.clock_setting')
        F[m]['no_clock'] = page,words
        F[m]['more'] = dict(F[m].get('more',{}),clock_setting=dict(expr=said,src='ds',loc=f'p. {page} "{words}"',check='No clock to compute.',set_by='none'))
F['RAA211250GNP#HA0']['package']['loc'] += '; the thin lines from pad 20 to pad 12 are extension lines of the 0.25 mm dimension, not copper (both pads are VIN)'


def record(mpn,cache):
    f = F[mpn]
    pdf = cache/((f['file'] if '/' in f['file'] else 'lcsc/'+f['file'])+'.pdf')
    own = '/' in f['file']                          # the maker's own copy, not LCSC's
    link = pdf.with_suffix('.url') if pdf.with_suffix('.url').exists() else pdf.with_name(pdf.name+'.url')
    pages = [re.sub(r'\s+',' ',text(pdf,i)) for i in range(1,page_count(pdf)+1)]
    if not f.get('nocheck') and not any(f['revision'] in p for p in pages):
        raise ValueError(f'{mpn}: {f["revision"]} is not printed')
    if not any(f['printed'] in p for p in pages):
        raise ValueError(f'{mpn}: {f["printed"]} is not in the data sheet')
    if f.get('strict'):
        for row in f['rows'].split('\n'):
            key,page,values = row.split('|')[:3]
            if not near(pdf,int(page),values):
                raise ValueError(f'{mpn}: {key} {values} is not in one place on p. {page}')
    old = ['The first page is marked as not recommended for new designs.'] if f.get('strict') and re.search('(?i)not recommended for new designs',pages[0]) else []
    P = declared(pdf,f['rows'])
    for key,p in P.items():
        if f.get('strict') or key in RATING:
            p['loc'] = p['loc'].split(' ele')[0]+(' absolute maximum ratings' if key in RATING else ' recommended operating conditions' if 'recommended' in p['cond'] else '')
    if 'clock_words' in f:
        page,words = f['clock_words']
        if words and not re.search(words.replace('.',r'\.') if '?' not in words else words,pages[page-1]):
            raise ValueError(f'{mpn}: {words} is not on p. {page}')
        if 'clock_range' in f:
            P['clock_range_kHz'] = f['clock_range']
    if 'current_limit_A' in P and f.get('limit','peak'):
        P['current_limit_A'].update(type=f.get('limit','peak'))
    P.update(f.get('derived',{}))
    if 'no_clock' in f and f['no_clock'][1].lower() not in pages[f['no_clock'][0]-1].lower():
        raise ValueError(f'{mpn}: {f["no_clock"]} is not printed')
    gaps = dict(f.get('gaps',{}))
    switch_ratings(mpn,[text(pdf,i) for i in range(1,page_count(pdf)+1)],P,gaps)
    C = {}
    for page,index,series,title in f.get('figures',()):
        g = figvec.figures(str(pdf),page,crossing=True)[index]
        for label,key,cond in series:
            if isinstance(label,str):
                colour = next(c for c,l in g['legend'] if l.startswith(label))
                c, = figcurves.curves({**g,'traces':[t for t in g['traces'] if t['colour']==colour]})
            else:                       # (first x used, last point): curves of one colour, told apart by where they end
                x0,x1,y1 = label
                c, = [[q for q in c if q[0]>=x0] for c in figcurves.curves(g) if abs(c[-1][0]/x1-1)<.01 and abs(c[-1][1]-y1)<.1]
            pts,tol = figcurves.thin(c,g)
            pts = [p for i,p in enumerate(pts) if i==0 or p[0]>pts[i-1][0]]
            C[key] = dict(x='load_current_A',y='efficiency_pct',points=[[sig(x),sig(y)] for x,y in pts],cond=cond,method='digitized',src='ds',loc=f'p. {page} {title}',
                          uncertainty=f'read from the vector drawing through its grid, thinned to within {tol:.1%} of the frame height; reading error about 0.3 % of full scale')
    if f['clock'] and 'set_by' not in f and (re.search('R_|RT|C_T|kohm',f['clock'][0]) or 'clock_range_kHz' in P):
        raise ValueError(f'{mpn}: say what sets the clock')
    pins = f['pins'] if isinstance(f['pins'],dict) else {str(i+1):x for i,x in enumerate(f['pins'].split())}
    if 'tab' in f:
        pins[f['tab'][0]] = f['tab'][1]+' (tab)'
    pins = dict(pins,**f.get('pads',{}))
    lost = {str(r[0]) for r in f['package'].get('lands_mm',())}-set(pins)
    if lost or 'exposed' in f['package']['name'] and not {'EP','GND','AGND'}&set(pins):
        raise ValueError(f'{mpn}: pads {sorted(lost)} have no net')
    package = dict(f['package'],pins=pins,src='ds')
    why = dict(gaps,**({} if 'lands_mm' in package else {'package.lands_mm':f.get('no_lands',RT2 if f.get('strict') else RT)}),spice_model=f.get('nomodel',NOMODEL))
    eq = lambda t:dict(expr=t[0],src='ds',loc=t[1],check=t[2])
    src = dict(id='ds',kind='datasheet',url=link.read_text().strip(),revision=f['revision'],retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
               sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),note="the maker's own copy" if own else f"copy of the maker's sheet kept by LCSC under {f['file']}")
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer=f['maker'],**{'class':'controller'},status='research record',summary=f"{mpn}: {f['summary']}.",family=f['family'],
               variants=[dict(mpn=mpn,note='this record')],sources=[src],package=package,params=P,curves=C,
               equations=dict(**({'clock_setting':dict(eq(f['clock']),set_by=f.get('set_by','fixed'))} if f['clock'] else {}),**({'output_setting':eq(f['output'])} if f['output'] else {}),**f.get('more',{})),notes=f.get('notes',[])+old)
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
        partlib.write(partlib.ROOT/'controller'/partlib.filename(mpn),record(mpn,a.cache))


if __name__=='__main__':
    sys.exit(main())
