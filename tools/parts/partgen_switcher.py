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
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared,page_count,sig,text
from partgen_ti_switcher import STOCK

RT = 'the package drawing gives no land pattern'
NOMODEL = 'The sheet and the listing offer no SPICE model.'
PEAK = dict(type='peak')
F = {}
F['SY8089AAAC'] = dict(file='C78988',maker='Silergy',revision='AN_SY8089/A Rev. 0.9A',printed='SY8089AAAC',family='SY8089A (SY8089A1AAC is a later 1.5 MHz part with its own sheet)',
 summary='2.7 to 5.5 V input, 2 A (3 A peak) synchronous buck, 110/80 mohm switches, 1 MHz, internal compensation, hiccup short-circuit protection, 100 % duty, SOT23-5',
 pins='EN GND LX IN FB',package=dict(name='SOT23-5',body_mm=[2.95,1.6,1.3],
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
 pins='FB PG VIN PGND NC LX EN SGND',tab=('EP','no connection inside, to the ground plane for heat'),package=dict(name='U-DFN2020-8 (Type E)',body_mm=[2.,2.,.6],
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
    pins = {str(i+1):x for i,x in enumerate(f['pins'].split())}
    if 'tab' in f:
        pins[f['tab'][0]] = f['tab'][1]+(' (exposed pad)' if f['tab'][0]=='EP' else ' (tab)')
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
        partlib.write(partlib.ROOT/'controller'/partlib.filename(mpn),record(mpn,a.cache))


if __name__=='__main__':
    sys.exit(main())
