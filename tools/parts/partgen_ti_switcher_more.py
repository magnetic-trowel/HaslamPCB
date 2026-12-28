#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""More records of Texas Instruments switching converters: charge pumps, power modules, controllers and further buck, boost and buck-boost families.

    python partgen_ti_switcher_more.py CACHE all|MPN...

Row format, packages, checks and the record writer are those of partgen_ti_switcher.py; this file only holds more families.
`cls` is the class of the record when it is not `controller` (a charger with a switching converter; its clock_setting stays in the equations);
`linear` marks a charger without a converter, which has none.
`also` names the parts of the same sheet whose records partgen_ti_switcher.py writes.
"""
import argparse
import re
import sys
from pathlib import Path

import output_totals
import partgen_ti_switcher as base
from haslam.parts import library as partlib
from partgen_ti_switcher import (NO_ON,PACKAGE,PADS,along_x,check_top,column,divider,dual,fam,fixed,frame,quad,theta)

F = {}
NOT_READ = 'the model of the product page was not read for this record'
NO_REF = ('reference_V','the output is not set by a divider at a feedback pin')
PUMP_LIMIT = ('current_limit_A','a charge pump without a stated current limit')


def noset(text,loc,check):
    """An output that no divider sets, with one worked example."""
    return dict(expr=text,src='ds',loc=loc,check=check)


def span(low,high,cond,loc):
    """A clock range whose two ends the sheet prints in different units or rows."""
    return dict(clock_range_kHz=dict(min=low,max=high,cond=cond,src='ds',loc=loc,method='text'))


# --- charge pumps
F['lm27761'] = fam(family='LM27761',
 parts={'LM27761DSGR':dict(pkg='DSG',pins='VIN GND CPOUT VOUT VFB EN C1- C1+ EP',rows=theta(4,'67.7 89.9 37.6 2.4 38 9.4'))},
 summary='2.7-5.5 V input charge-pump inverter with a low-noise negative linear regulator behind it, 250 mA, output -1.5 to -5 V by a divider, 2 MHz',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|//5.8|1|VIN to GND, or GND to VOUT
vout_magnitude_V|5|1.5//5|1|the output is negative: -5 to -1.5 V
iout_max_A|4|0//250|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
quiescent_uA|5|/370/600|1|open circuit, no load, VIN 5 V
shutdown_uA|5|/7/12|1|VIN 5 V
clock_kHz|5|1.7/2/2.3|1000|VIN 3.6 V
output_resistance_ohm|5|/2/|1|charge pump output CPOUT, VIN 5.5 V
dropout_mV|5|/30/|1|linear regulator, 100 mA, VOUT -5 V
reference_V|5|1.202/1.22/1.238|1|feedback pin; the output is -1.22 V x (R1 + R2)/R2
en_high_V|5|1.2//|1|VIN 2.7 to 5.5 V
en_low_V|5|//0.4|1|VIN 2.7 to 5.5 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ (1.7 to 2.3 MHz); no setting pin','p. 5 switching frequency'),
  output_setting=dict(expr='V_OUT = -1.22 V*(R1 + R2)/R2, R2 at least 50 kohm (R1 from V_OUT to VFB, R2 from VFB to ground)',src='ds',loc='p. 13 eq. 5',check='R1 147.5 kohm, R2 100 kohm: -3.02 V (computed)')),
 gaps=[NO_ON,PUMP_LIMIT],notes=['The sheet prints the undervoltage lockout as 2.6 V with VIN falling and 2.4 V with VIN rising, the wrong way round; it is not recorded.'])
F['lm27762'] = fam(family='LM27762',
 parts={'LM27762DSSR':dict(pkg='DSS12',pins='PGOOD FB+ VIN GND CP OUT- FB- EN- C1- C1+ OUT+ EN+ EP',rows=theta(4,'62.2 54.7 25.6 1.8 25.6 -')+'\n'+theta(5,'- - - - - 9.2'))},
 summary='2.7-5.5 V input charge-pump inverter with a positive and a negative low-noise linear regulator, 250 mA each, outputs of 1.5 to 5 V and -1.5 to -5 V by dividers, 2 MHz',
 rows='''vin_V|4|2.7//5.5|1|operating input voltage
vin_abs_max_V|4|//5.8|1|VIN to GND, or GND to the negative output
vout_V|5|1.5//5|1|positive output
vout_negative_magnitude_V|5|1.5//5|1|negative output: -5 to -1.5 V
iout_max_A|4|0//250|0.001|operating output current
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|//150|1|maximum junction temperature
quiescent_uA|5|/390/|1|open circuit, no load, both outputs on, VIN 5 V
shutdown_uA|5|/0.5/5|1|VIN 5 V
clock_kHz|5|1.7/2/2.3|1000|VIN 3.6 V
output_resistance_ohm|5|/2.5/|1|charge pump output, VIN 5.5 V, 100 mA
dropout_mV|5|/45/|1|positive regulator, 100 mA, VOUT 5 V
dropout_negative_mV|5|/30/|1|negative regulator, 100 mA, VOUT -5 V
reference_V|5|1.182/1.2/1.218|1|FB+, positive output
reference_negative_magnitude_V|5|1.202/1.22/1.238|1|FB-: -1.22 V
en_high_V|5|1.2//|1|VIN 2.7 to 5.5 V
en_low_V|5|//0.4|1|VIN 2.7 to 5.5 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ (1.7 to 2.3 MHz); no setting pin','p. 5 switching frequency'),
  output_setting=dict(expr='positive V_OUT = 1.2 V*(R1 + R2)/R2; negative V_OUT = -1.22 V*(R3 + R4)/R4; R2 and R4 at least 50 kohm',src='ds',loc='p. 13 eq. 1, p. 14 eq. 3',check='R1 150 kohm, R2 100 kohm: 3 V (computed)')),
 gaps=[NO_ON,PUMP_LIMIT])
F['lm2664'] = fam(family='LM2664',
 parts={'LM2664M6X/NOPB':dict(pkg='DBV6',pins='GND OUT CAP- SD V+ CAP+',rows='theta_ja_K_W|4|/210/|1|board not stated')},
 summary='1.8-5.5 V input unregulated charge-pump inverter, 40 mA, 80 kHz',
 rows='''vin_V|5|1.8//5.5|1|supply voltage
vin_abs_max_V|4|//5.8|1|V+ to GND, or GND to OUT
iout_max_A|5|40//|0.001|output current, a guaranteed minimum
tj_max_C|4|-40//85|1|operating junction temperature, recommended
tj_abs_max_C|4|//150|1|maximum junction temperature
quiescent_uA|5|/220/500|1|no load, V+ 5 V
shutdown_uA|5|/1/|1|V+ 5 V
switches_sum_ohm|5|/4/8|1|sum of the four switches, 40 mA
output_resistance_ohm|5|/12/25|1|40 mA; with the resistance of the capacitors
oscillator_kHz|5|80/160/|1|twice the switching frequency
clock_kHz|5|40/80/|1|output switches at half the oscillator frequency''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 160 kHz typ, output switches at half of it; no setting pin','p. 5 oscillator and switching frequency'),
  output_setting=noset('No setting: V_OUT = -(V+) + I_L*R_OUT, unregulated','p. 5 output resistance','V+ 5 V, 40 mA in 12 ohm: -4.52 V (computed)')),
 gaps=[NO_ON,NO_REF,PUMP_LIMIT])
F['lm2775'] = fam(family='LM2775',
 parts={'LM2775DSGR':dict(pkg='DSG',vout=5,pins='PFM C1- C1+ OUTDIS EN VOUT VIN GND EP',rows=theta(4,'71.6 95.0 41.5 3.2 41.8 12.8'))},
 summary='2.7-5.5 V input regulated step-up charge pump, 5 V fixed output, 2 MHz, pulse frequency modulation by a pin',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN and VOUT
output_V|5|4.8/5/5.2|1|180 mA, VIN 3.6 V, TA -40 to 85 C
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/75/150|1|no load, PFM high
quiescent_pwm_uA|5|/5/|1000|no load, PFM low
shutdown_uA|5|/0.7/3|1|EN low
current_limit_A|5|/600/|0.001|VIN 3.6 V|type:average input current
en_high_V|5|1.2//|1|EN, OUTDIS, PFM
en_low_V|5|//0.4|1|EN, OUTDIS, PFM
uvlo_falling_V|5|/2.4/|1|VIN falling
uvlo_rising_V|5|/2.6/|1|VIN rising
clock_kHz|5|1.7/2/2.3|1000|VIN 3.6 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ (1.7 to 2.3 MHz); no setting pin','p. 5 switching frequency'),
  output_setting=noset('Fixed 5 V output, no divider','p. 5 output voltage regulation','4.8 to 5.2 V at 180 mA')),
 gaps=[NO_ON,('reference_V','fixed output: no feedback pin and no reference stated')])
F['lm2776'] = fam(family='LM2776',
 parts={'LM2776DBVR':dict(pkg='DBV6',pins='VOUT GND VIN EN C1+ C1-',rows=theta(4,'187 158.2 33.3 37.8 32.8 -'))},
 summary='2.7-5.5 V input unregulated charge-pump inverter, 200 mA, 2 MHz, pulse frequency modulation at light load',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
iout_max_A|4|0//200|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/100/200|1|no load, VIN 3.6 V
shutdown_uA|5|/0.1/1|1|EN low
output_resistance_ohm|5|/2.5/|1|VIN 3.6 V
current_limit_A|5|/400/|0.001|VIN 3.6 V|type:output current
en_high_V|5|1.2//|1|EN, normal operation
en_low_V|5|//0.4|1|EN, shutdown
uvlo_falling_V|5|/2.4/|1|VIN falling
uvlo_rising_V|5|/2.6/|1|VIN rising
clock_kHz|5|1.7/2/2.3|1000|VIN 3.6 V|note:pulse frequency modulation at light load''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ (1.7 to 2.3 MHz); no setting pin','p. 5 switching frequency'),
  output_setting=noset('V_OUT = -V_IN + I_OUT*R_OUT, unregulated','p. 5 output resistance','V_IN 5 V, 0.1 A in 2.5 ohm: -4.75 V (computed)')),
 gaps=[NO_ON,NO_REF])
F['tps60403'] = fam(family='TPS60400 (variable frequency), TPS60401 (20 kHz), TPS60402 (50 kHz) and TPS60403 (250 kHz)',
 parts={f'TPS6040{i}DBVR':dict(pkg='DBV5',pins='OUT IN CFLY- GND CFLY+',m=m,rows=f'quiescent_uA|5|{iq}|1|no load, VI 5 V\nclock_kHz|5|{ck}|1|{cc}\nflying_capacitor_uF|3|/{c}/|1|typical, device comparison table')
  for i,m,iq,ck,cc,c in ((0,'50 to 250 kHz following input voltage and load','/125/270','30//350','voltage-controlled oscillator; 50 to 250 typical',1),(1,'20 kHz','/65/190','13/20/28','fixed frequency',10),
   (2,'50 kHz','/120/270','30/50/70','fixed frequency',3.3),(3,'250 kHz','/425/700','150/250/300','fixed frequency',1))},
 summary='1.8-5.25 V input unregulated charge-pump inverter, 60 mA, {m}',
 rows='''vin_V|4|1.8//5.25|1|recommended operating conditions; from 1.6 V at TC 0 C and above
vin_abs_max_V|4|-0.3//5.5|1|IN to GND
iout_max_A|4|//60|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
output_resistance_ohm|5|/12/15|1|25 C, VI 5 V, with the typical flying capacitor
'''+theta(4,'221.2 81.9 39.8 3.3 38.9 -'),
 equations=dict(clock_setting=fixed('Fixed by the version; no setting pin','p. 5 internal switching frequency'),
  output_setting=noset('V_OUT = -V_I + I_O*R_OUT, unregulated','p. 5 output voltage and impedance','V_I 5 V, 20 mA in 12 ohm: -4.76 V (computed)')),
 gaps=[NO_ON,NO_REF,PUMP_LIMIT])

# --- step-down converters
F['tps62a06'] = fam(family='TPS62A06 (power save mode) and TPS62A06A (forced PWM)',
 parts={'TPS62A06DRLR':dict(pkg='DRL',pins='GND SW VIN EN FB PG',mode='power save mode at light load',rows='quiescent_uA|5|/26/|1|not switching, EN high, VFB 610 mV'),
  'TPS62A06ADRLR':dict(pkg='DRL',pins='GND SW VIN EN FB PG',mode='forced PWM',rows='quiescent_uA|5|/26/|1|not switching, EN high, VFB 610 mV')},
 summary='2.5-5.5 V input, 6 A synchronous step-down converter with integrated 15/10 mohm switches, 2.2 MHz adaptive off time with peak current control, {mode}, 0.6 V reference, internal compensation, power good',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, EN, PG
vout_V|4|0.6///|1|up to VIN
iout_max_A|4|0//6|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
shutdown_uA|5|/0.01/4|1|EN low, TJ -40 to 85 C
uvlo_rising_V|5|2.3/2.4/2.5|1|VIN rising
uvlo_falling_V|5|2.2/2.3/2.4|1|VIN falling
en_high_V|5|1.2//|1|EN rising
en_low_V|5|//0.4|1|EN falling
reference_V|5|591/600/609|0.001|PWM mode; 594 to 606 mV over TJ 0 to 125 C
clock_kHz|5|/2200/|1|forced PWM, VIN 5 V, VOUT 1.8 V|note:typical only; set by the adaptive off time
soft_start_ms|5|/0.5/1|1|EN high to VFB 0.56 V
switch_high_side_mohm|5|/15/|1|VIN 5 V
switch_low_side_mohm|5|/10/|1|VIN 5 V
current_limit_A|5|8.2/10/|1|high side|type:peak (high side)
current_limit_valley_A|5|/9.1/|1|low side|type:valley (low side)
tsd_C|5|/170/|1|20 C hysteresis
inductor_uH|4|/0.22/|1|effective inductance, recommended operating conditions
'''+theta(4,'137.5 60.2 22.0 1.4 21.6 -'),
 equations=dict(clock_setting=fixed('No setting pin: 2.2 MHz typ at V_IN 5 V and V_OUT 1.8 V from an adaptive off time','p. 5 switching frequency'),
  output_setting=divider(.6,'p. 11 eq. 2',1.8,100,more='; R2 at most 100 kohm')),
 gaps=[NO_ON])
PACKAGE['PW24'] = ('PW0024A','TSSOP-24 (PW0024A)',[7.8,4.4,1.2],dual(24,5.8,.65,1.5,.45),'1.5 0.45 5.8 0.65')
PACKAGE['RGE'] = ('RGE0024B','VQFN-24 (RGE0024B)',[4,4,1],quad(24,3.8,.5,.6,.25,2.45),'0.6 0.25 3.8 0.5 2.45')
F['tps53126'] = fam(family='TPS53126',
 parts={'TPS53126PWR':dict(pkg='PW24',pins='DRVH1 VBST1 EN1 VO1 VFB1 GND TEST1 VFB2 VO2 EN2 VBST2 DRVH2 SW2 DRVL2 PGND2 TRIP2 TEST2 V5FILT VREG5 VIN TRIP1 PGND1 DRVL1 SW1',rows=theta(5,'88.9 26.5 43.5 1.1 43.0 -')),
  'TPS53126RGER':dict(pkg='RGE',pins='VO1 VFB1 GND TEST1 VFB2 VO2 EN2 VBST2 DRVH2 SW2 DRVL2 PGND2 TRIP2 TEST2 V5FILT VREG5 VIN TRIP1 PGND1 DRVL1 SW1 DRVH1 VBST1 EN1 EP',rows=theta(5,'35.4 39.1 13.6 0.5 13.6 3.8'))},
 pad='net not named in the sheet',
 summary='4.5-24 V input dual synchronous step-down controller for external N-channel MOSFETs, D-CAP2 adaptive on time at 350 or 700 kHz by a pin, 0.765 V reference, no external compensation, low-side on-resistance current limit',
 rows='''vin_V|4|4.5//24|1|recommended operating conditions
vin_abs_max_V|4|-0.3//26|1|VIN, EN1, EN2
sw_abs_max_V|4|-2//26|1|SW1, SW2
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
quiescent_uA|5|/450/800|1|both channels on, VFB 0.8 V, TA 25 C
shutdown_uA|5|/30/60|1|EN 0 V, TA 25 C, VREG5 on
reference_V|5|755/765/775|0.001|TA 25 C, 350 kHz (TEST2 at ground); 748 to 768 mV, 758 typ, at 700 kHz
vcc_V|5|4.6/5.0/5.2|1|VREG5, VIN 5.5 to 24 V, TA 25 C
gate_high_pullup_ohm|5|/5.5/11|1|source, 100 mA
gate_high_pulldown_ohm|5|/2.5/5|1|sink, 100 mA
gate_low_pullup_ohm|5|/4/12|1|source, 100 mA
gate_low_pulldown_ohm|5|/2/4|1|sink, 100 mA
soft_start_ms|5|0.85/1.2/1.4|1|internal
uvlo_rising_V|5|3.7/4.0/4.3|1|V5FILT, wake up
uvlo_hysteresis_V|5|0.2/0.3/0.4|1|V5FILT
en_high_V|6|2.0//|1|EN1, EN2
en_low_V|6|//0.3|1|EN1, EN2
trip_current_uA|6|8.5/10/11.5|1|TRIP source current, TA 25 C; 4000 ppm/C
trip_voltage_mV|6|30//300|1|setting range
tsd_C|6|/150/|1|20 C hysteresis
on_time_ns|6|/490/|1|channel 1, SW 12 V, VO 1.8 V, 350 kHz; 165 at 700 kHz
off_time_min_ns|6|/285/|1|TA 25 C, 350 kHz; 216 at 700 kHz
clock_kHz|12|/350/|1|TEST2 at ground|text
clock_range_kHz|12|350//700|1|the two settings of TEST2: ground and V5FILT|text''',
 equations=dict(clock_setting=dict(expr='TEST2 at ground: 350 kHz; TEST2 at V5FILT: 700 kHz',src='ds',loc='p. 12 switching frequency selection',set_by='pin'),
  output_setting=divider(.765,'p. 16 eq. 11, without the ripple term',1.8,10,more=' at 350 kHz; 0.758 V at 700 kHz; the sheet adds half the ripple at VFB to the reference'),
  current_limit_setting=dict(expr='V_trip = (I_OCL - (V_IN - V_O)*V_O/(2*L*f_SW*V_IN))*R_DS(on) of the low side; R_trip = V_trip/10 uA',src='ds',loc='p. 16 eq. 13 and 14',check='V_trip 100 mV: 10 kohm (computed)')),
 gaps=[NO_ON,('current_limit_A','set by a resistor and the low-side MOSFET outside; see equations.current_limit_setting')])

# --- step-up converters
PACKAGE['DRC11'] = ('DRC0010G','VSON-10 with pad (DRC0010G)',[3,3,1],dual(10,2.8,.5,.6,.24,pad=(1.6,2.15)),'0.6 0.24 2.8 0.5 1.6 2.15')
F['tps61230'] = fam(family='TPS61230 (adjustable), TPS61231 (with output discharge) and TPS61232 (5 V)',
 parts={'TPS61230DRCR':dict(pkg='DRC11',pins='SW SW VOUT VOUT PG SS FB HYS EN VIN EP',rows='reference_V|5|0.985/1/1.015|1|PWM mode; 1.007 V typ in PFM\nvout_V|5|2.5//5.5|1|output voltage range'),
  'TPS61232DRCR':dict(pkg='DRC11',pins='SW SW VOUT VOUT PG SS FB HYS EN VIN EP',vout=5,rows='output_V|5|4.9/5.0/5.1|1|PWM mode; 5.035 V typ in PFM')},
 summary='2.3-5.5 V input synchronous step-up converter with integrated 50/50 mohm switches, 5 A valley current limit, quasi-constant 2 MHz, pulse frequency modulation at light load, {out}, internal compensation, power good',
 rows='''vin_V|4|2.3//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|all pins
sw_abs_max_V|4|-0.3//7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
uvlo_rising_V|5|/2.1/2.2|1|VIN rising
uvlo_falling_V|5|/2.0/2.1|1|VIN falling
quiescent_uA|5|/35/60|1|not switching, VOUT 5 V, TJ -40 to 85 C
shutdown_uA|5|/1.5/6|1|EN up to 0.4 V, TJ -40 to 85 C
soft_start_current_uA|5|/5/|1|SS
en_high_V|5|1.15/1.19/1.23|1|threshold rising
en_low_V|5|1.11/1.14/1.18|1|threshold falling
current_limit_A|5|4.0/5.0/6.0|1|switch|type:valley
switch_high_side_mohm|5|/50/75|1|rectifier, VOUT 5 V
switch_low_side_mohm|5|/50/75|1|switch, VOUT 5 V
tsd_C|5|/150/|1|20 C hysteresis
clock_kHz|12|/2/|1000|quasi-constant, PWM mode|text
'''+theta(4,'49.1 57.2 26.6 0.8 23.8 4.5'),
 equations=dict(clock_setting=fixed('No setting pin: quasi-constant 2 MHz','p. 11 and 12'),
  output_setting=divider(1,'p. 13 eq. 5',5,100,more='. Fixed 5 V version: FB goes to V_OUT')),
 gaps=[NO_ON,('reference_V','fixed output version: the divider is inside; the adjustable version has 1 V')])
F['tps61291'] = fam(family='TPS61291',
 parts={'TPS61291DRVR':dict(pkg='DRV',pins='SW VOUT VIN EN/BYP VSEL GND EP',rows=theta(4,'71.2 93.5 46.7 2.5 41.1 11.1'))},
 pad='not connected',
 summary='0.9-5 V input synchronous step-up converter with integrated 400/600 mohm switches, 1 A switch current limit, hysteretic current control, 2.5, 3.0 or 3.3 V output by a pin, bypass mode',
 rows='''vin_V|4|0.9//5|1|once started; 1.5 V to start
vin_abs_max_V|4|-0.3//5.5|1|VIN
sw_abs_max_V|4|-0.3//7|1|SW
vout_V|8|2.5//3.3|1|2.5, 3.0 or 3.3 V by VSEL|text
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|maximum junction temperature
quiescent_uA|5|/5.7/9|1|into VOUT, boost mode, not switching, VOUT 3.3 V; 0.4 typ into VIN
bypass_quiescent_uA|5|/0.015/0.5|1|into VIN, bypass mode, VIN 3 V
uvlo_falling_V|5|/0.65/0.9|1|VIN decreasing
switch_high_side_mohm|5|/0.6/|1000|rectifier, VOUT 3.3 V
switch_low_side_mohm|5|/0.4/|1000|main switch, VOUT 3.3 V
bypass_switch_mohm|5|/1.2/|1000|VIN 1.8 V, 50 mA
current_limit_A|5|700/1000/1300|0.001|VOUT 3.3 V|type:switch
en_high_V|5|1.2//|1|EN/BYP, VIN above 1.5 V; 0.8 x VIN below
en_low_V|5|//0.3|1|EN/BYP, VIN above 1.5 V; 0.2 x VIN below
tsd_C|5|/140/|1|20 C hysteresis''',
 equations=dict(clock_setting=dict(expr='No clock: hysteretic current control',src='ds',loc='block diagram and operation',check='the frequency follows the inductor, the input and the output voltage; none is printed'),
  output_setting=noset('VSEL at ground: 3.3 V; at VOUT: 3.0 V; floating: 2.5 V, read at start-up','p. 8 output voltage selection','VSEL at ground: 3.3 V')),
 gaps=[NO_ON,('clock_kHz','no clock: hysteretic control, no frequency printed'),('reference_V','the divider is inside')])
PACKAGE['PWP14K'] = ('PWP0014K','HTSSOP-14 with pad (PWP0014K)',[5,4.4,1.2],dual(14,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 5.8 0.65 3.4 5')
F['tps61175'] = fam(family='TPS61175',
 parts={'TPS61175PWPR':dict(pkg='PWP14K',pins='SW SW VIN EN SS SYNC AGND COMP FB FREQ NC PGND PGND PGND EP',rows=theta(5,'45.2 34.9 30.1 1.5 29.9 5.8'))},
 pad='AGND',
 summary='2.9-18 V input non-synchronous step-up converter with an integrated 40 V, 3 A, 130 mohm switch, peak current mode at 200 kHz to 2.2 MHz set by a resistor, output up to 38 V, 1.229 V reference, external compensation',
 rows='''vin_V|4|2.9//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
sw_abs_max_V|4|-0.3//40|1|SW
vout_V|4|//38|1|from VIN
clock_range_kHz|4|200//2200|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
quiescent_uA|5|//3.5|1000|switching without load
shutdown_uA|5|//1.5|1|EN at ground
uvlo_falling_V|5|/2.5/2.7|1|130 mV hysteresis
en_high_V|5|1.2//|1|VIN 2.9 to 18 V
en_low_V|5|//0.4|1|VIN 2.9 to 18 V
reference_V|5|1.204/1.229/1.254|1|FB
ea_gm_uS|5|240/340/440|1|
ea_ro_Mohm|5|/10/|1|
clock_kHz|6|1.0/1.2/1.4|1000|RFREQ 80 kohm
duty_max_pct|6|89/93/|1|RFREQ 80 kohm
on_time_min_ns|6|/60/|1|RFREQ 80 kohm
switch_low_side_mohm|6|/0.13/0.25|1000|VIN 3.6 V
current_limit_A|6|3/3.8/5|1|at the maximum duty cycle|type:peak
soft_start_current_uA|6|/6/|1|SS
tsd_C|6|/160/|1|15 C hysteresis''',
 equations=dict(clock_setting=dict(expr='R_FREQ from the table: 443 kohm 240 kHz, 256 kohm 400 kHz, 176 kohm 600 kHz, 80 kohm 1.2 MHz, 40 kohm 2.2 MHz',src='ds',loc='p. 9 table 2, p. 6',check='80 kohm: 1.2 MHz, a row of the electrical table'),
  output_setting=divider(1.229,'p. 14 eq. 9',12,10)))
F['tps61041'] = fam(family='TPS61040 (400 mA) and TPS61041 (250 mA)',also=['TPS61040DBVR'],
 parts={'TPS61041DBVR':dict(pkg='DBV5',pins='SW GND FB EN VIN',rows=theta(4,'205.2 118.3 34.8 12.2 33.9 -'))},
 summary='1.8-6 V input non-synchronous step-up converter with an integrated 30 V, 750 mohm switch, 250 mA peak current limit with a minimum off time of 400 ns (PFM, up to 1 MHz), output up to 28 V',
 rows='''vin_V|4|1.8//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
sw_abs_max_V|4|-0.3//30|1|SW
vout_V|4|//28|1|from VIN
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
quiescent_uA|5|/28/50|1|not switching, VFB 1.3 V
shutdown_uA|5|/0.1/1|1|EN at ground
uvlo_falling_V|5|/1.5/1.7|1|undervoltage lockout threshold
en_high_V|5|1.3//|1|EN
en_low_V|5|//0.4|1|EN
off_time_min_ns|5|250/400/550|1|minimum off time
on_time_max_us|5|4/6/7.5|1|maximum on time
switch_low_side_mohm|5|/750/1250|1|VIN 2.4 V, 200 mA
current_limit_A|5|215/250/285|0.001|TPS61041|type:peak
reference_V|5|1.208/1.233/1.258|1|feedback trip point, VIN 1.8 to 6 V
clock_kHz|4|//1|1000|recommended maximum; the frequency follows the load|note:no fixed clock''',
 equations=dict(clock_setting=dict(expr='No clock: the switch turns on when FB is low and off at the peak current, with a minimum off time of 400 ns',src='ds',loc='p. 5 minimum off time and current limit',check='f stays below 1/(t_on + 400 ns); the sheet recommends at most 1 MHz'),
  output_setting=divider(1.233,'p. 13 eq. 5',18,160)),
 gaps=[NO_ON])
F['tps61087'] = fam(family='TPS61087',
 parts={'TPS61087DRCR':dict(pkg='DRC',pins='COMP FB EN AGND PGND SW SW IN FREQ SS EP',rows=theta(5,'54.7 67.2 29.6 2.3 29.8 15.6')),
  'TPS61087DSCR':dict(pkg='DSC',pins='COMP FB EN AGND PGND SW SW IN FREQ SS EP',rows=theta(5,'55.3 84.8 29.7 5.4 29.8 10.9'))},
 pad='AGND',literal=span(650,1200,'typical values of the two settings of FREQ','p. 6 oscillator frequency'),
 summary='2.5-6 V input non-synchronous step-up converter with an integrated 20 V, 130 mohm switch, 4 A current limit, 650 kHz or 1.2 MHz by a pin, output up to 18.5 V, 1.238 V reference, external compensation',
 rows='''vin_V|5|2.5//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7.0|1|IN
sw_abs_max_V|4|-0.3//20|1|SW
vout_V|5|//18.5|1|from VIN + 0.5 V
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
quiescent_uA|5|/75/100|1|not switching, VFB 1.3 V
shutdown_uA|5|//1|1|EN at ground
uvlo_falling_V|5|//2.4|1|VIN falling
uvlo_rising_V|5|//2.5|1|VIN rising
en_high_V|6|2//|1|EN and FREQ, VIN 2.5 to 6 V; 1.6 V for EN up to VIN 4.3 V
en_low_V|6|//0.5|1|EN and FREQ
reference_V|6|1.230/1.238/1.246|1|FB
ea_gm_uS|6|/107/|1|
switch_low_side_mohm|6|/0.13/0.18|1000|VIN 5 V, at the current limit; 0.16 typ and 0.23 max ohm at 3 V
current_limit_A|6|3.2/4.0/4.8|1|switch|type:peak
soft_start_current_uA|6|7/10/13|1|SS 1.238 V
clock_kHz|6|0.9/1.2/1.5|1000|FREQ at VIN; 480 to 820 kHz, 650 typ, at ground
tsd_C|5|/150/|1|14 C hysteresis''',
 equations=dict(clock_setting=dict(expr='FREQ at ground: 650 kHz; FREQ at V_IN: 1.2 MHz',src='ds',loc='p. 6 oscillator frequency, p. 10',set_by='pin'),
  output_setting=divider(1.238,'p. 14, V_S/V_FB - 1',12,18)),
 gaps=[NO_ON])
F['tps61093'] = fam(family='TPS61093',
 parts={'TPS61093DSKR':dict(pkg='DSK',pins='GND VIN CP2 CP1 EN SS FB OUT SW VO EP',rows=theta(4,'49.2 63.3 23.4 1.1 23.0 5.7'))},
 pad='net not named in the pin table',
 summary='1.6-6 V input step-up converter with an integrated 250 mohm switch, power diode and output isolation switch, 1.1 A current limit, 1.2 MHz, output up to 17 V, 0.5 V reference',
 rows='''vin_V|4|1.6//6|1|recommended operating conditions
vin_abs_max_V|3|-0.3//7|1|VIN
sw_abs_max_V|3|-0.3//20|1|SW, VO, OUT
vout_V|4|//17|1|at VO
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|3|//150|1|maximum operating junction temperature
quiescent_uA|5|/0.9/1.5|1000|switching without load
shutdown_uA|5|//1|1|EN at ground, VIN 6 V
uvlo_falling_V|5|/1.5/1.55|1|50 mV hysteresis
en_high_V|5|1.2//|1|VIN 1.6 to 6 V
en_low_V|5|//0.3|1|VIN 1.6 to 6 V
reference_V|5|0.49/0.5/0.51|1|FB
clock_kHz|5|1.0/1.2/1.4|1000|
duty_max_pct|5|90/93/|1|TA 85 C
on_time_min_ns|5|/65/|1|minimum on pulse width
switch_low_side_mohm|5|/0.25/0.4|1000|VIN 3 V
isolation_switch_mohm|5|/2.5/4|1000|VO 5 V
diode_vf_V|5|/0.8/|1|integrated power diode, 500 mA
current_limit_A|5|0.9/1.1/1.5|1|switch|type:peak
overload_limit_mA|5|200/300/|1|isolation switch
tsd_C|5|/150/|1|15 C hysteresis''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.2 MHz typ; no setting pin','p. 5 oscillator frequency'),
  output_setting=divider(.5,'p. 3 FB pin: 0.5 V feedback regulation with a divider',15,10)))
F['tps61096a'] = fam(family='TPS61096A',
 parts={'TPS61096ADSSR':dict(pkg='DSS12',pins='LVI1 LVI2 VIN SW ILIM EN FB VOSNS VOUT GND HVO2 HVO1 EP',rows=theta(4,'65.1 72.4 29.7 2.5 29.7 10.7'))},
 pad='net not named in the pin table',
 summary='1.8-5.5 V input step-up converter with an integrated 30 V, 450 mohm switch and power diode, 1 uA quiescent current, 0.25 or 0.5 A peak current limit by a pin, pulse frequency modulation, output 4.5 to 28 V, 1 V reference, two level shifters',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, EN, ILIM, LVI1, LVI2
sw_abs_max_V|4|-0.3//32|1|SW, VOUT, VOSNS, HVO1, HVO2
vout_V|4|4.5//28|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
uvlo_rising_V|5|/1.5/1.7|1|0.2 V hysteresis
quiescent_uA|5|/1.2/2.5|1|into VIN, not switching, TJ -40 to 85 C; 0.2 typ into VOUT
shutdown_uA|5|/0.07/0.3|1|into VIN
reference_V|5|0.98/1/1.02|1|FB
ovp_V|5|28.2/29.4/30.6|1|output overvoltage protection, 0.8 V hysteresis
switch_low_side_mohm|5|/450/700|1|VIN 3.6 V
current_limit_A|5|0.35/0.5/0.6|1|ILIM high; 0.15 to 0.35, 0.25 typ, with ILIM low|type:peak
soft_start_ms|5|/1/4.5|1|
en_high_V|6|//1.2|1|EN
en_low_V|6|0.4//|1|EN
tsd_C|6|/150/|1|25 C hysteresis''',
 equations=dict(clock_setting=dict(expr='No clock: pulse frequency modulation with a peak current limit',src='ds',loc='p. 5; operation',check='no frequency is printed'),
  output_setting=divider(1,'p. 15 eq. 1',12,100)),
 gaps=[NO_ON,('clock_kHz','no clock: pulse frequency modulation, no frequency printed')])
F['tps61090'] = fam(family='TPS61090 (adjustable), TPS61091 (3.3 V) and TPS61092 (5 V)',
 parts={'TPS61090RSAR':dict(pkg='RSA',pins='VOUT NC SW SW PGND PGND PGND VBAT LBI SYNC EN LBO GND FB VOUT VOUT EP',rows='reference_V|4|490/500/510|0.001|FB\nvout_V|4|1.8//5.5|1|output voltage range')},
 pad='net not named in the pin table',
 summary='1.8-5.5 V input synchronous step-up converter with integrated 55/55 mohm switches, 2.2 A switch current limit, 600 kHz, synchronizable, power save mode by a pin, {out}, 0.5 V reference, low-battery comparator',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|SW, VOUT, LBO, VBAT, SYNC, EN, FB
sw_abs_max_V|4|-0.3//7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
clock_kHz|4|500/600/700|1|
sync_range_kHz|4|500//700|1|frequency range for synchronization
current_limit_A|4|2000/2200/2500|0.001|VOUT 5 V|type:switch
switch_low_side_mohm|4|/55/|1|boost switch, VOUT 5 V
switch_high_side_mohm|4|/55/|1|rectifying switch, VOUT 5 V
quiescent_uA|5|/10/25|1|into VBAT, no load, VBAT 1.8 V, VOUT 5 V; into VOUT 10 typ, 20 max
shutdown_uA|5|/0.1/1|1|EN 0 V, VBAT 2.4 V
uvlo_falling_V|5|/1.5/|1|VBAT decreasing
tsd_C|5|/140/|1|overtemperature protection''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ; SYNC takes a clock of 500 to 700 kHz; no setting pin','p. 4 oscillator frequency'),
  output_setting=divider(.5,'p. 14 programming the output voltage',3.3,180)),
 gaps=[NO_ON,('theta_ja_K_W','the sheet has no thermal table')])
F['tps61097a-33'] = fam(family='TPS61097A-33',
 parts={'TPS61097A-33DBVR':dict(pkg='DBV5',vout=3.3,pins='VIN GND EN VOUT L',rows=theta(4,'208.7 124.5 36.9 14.7 36 -'))},
 summary='0.9-5.5 V input synchronous step-up converter with integrated 1/1 ohm switches, 400 mA switch current limit, 3.3 V fixed output, bypass switch in shutdown, 5 uA quiescent current',
 rows='''vin_V|3|0.9//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//7|1|VIN
sw_abs_max_V|3|-0.3//7|1|L
output_V|4|3.20/3.30/3.40|1|VIN 1.2 V, 10 mA
tj_max_C|3|-40//125|1|recommended operating conditions
tj_abs_max_C|3|-40//150|1|junction temperature
current_limit_A|4|200/400/475|0.001|VOUT 3.3 V|type:switch
switch_high_side_mohm|4|/1.0/|1000|rectifier, VOUT 3.3 V
switch_low_side_mohm|4|/1.0/|1000|main switch, VOUT 3.3 V
bypass_switch_mohm|4|/3.4/|1000|VIN 1.2 V, 100 mA
quiescent_uA|4|/5/8|1|into VOUT, no load, VIN 1.2 V; into VIN 2 typ, 4 max
shutdown_uA|4|/0.005/0.15|1|EN 0 V, VIN 1.2 V
uvlo_falling_V|4|/0.6/0.8|1|VIN decreasing, turn off
tsd_C|4|/150/|1|20 C hysteresis''',
 equations=dict(clock_setting=dict(expr='No clock: the sheet states no oscillator or switching frequency',src='ds',loc='p. 4 electrical characteristics',check='no frequency is printed'),
  output_setting=noset('Fixed 3.3 V output, divider inside','p. 4 output voltage','3.20 to 3.40 V at 10 mA')),
 gaps=[NO_ON,('clock_kHz','no switching frequency printed'),('reference_V','fixed output: the divider is inside')])
PACKAGE['DSE'] = ('DSE0006A','WSON-6 (DSE0006A)',[1.5,1.5,.8],[['1',-.55,-.5,.8,.25],['2',-.6,0,.7,.25],['3',-.6,.5,.7,.25],['4',.6,.5,.7,.25],['5',.6,0,.7,.25],['6',.6,-.5,.7,.25]],'0.8 0.7 0.25 0.5 1.2')
def boost98(vout,m,sub,ls,hs,iq,out):
    return dict(pkg='DSE',vout=vout,pins='VMAIN SW VIN MODE VSUB GND',m=m,f=sub,rows=f'output_V|6|{out}|1|VMAIN, active mode, PWM, open loop\nswitch_low_side_mohm|5|{ls}|1|active mode\nswitch_high_side_mohm|5|{hs}|1|rectifier, active mode\nquiescent_uA|5|{iq}|1|into VMAIN, active mode, not switching; into VIN 2 typ, 4 max')
F['tps61098'] = fam(family='TPS61098 (4.3 V, LDO), TPS610981 and TPS610982 (3.3 V, LDO), TPS610985 (3.0 V, load switch), TPS610986 (3.3 V, load switch) and TPS610987 (4.3 V, LDO)',
 parts={'TPS610981DSER':boost98(3.3,'3.3 V','a 3.0 V linear regulator','/350/650','/500/700','/15/23','3.201/3.3/3.399'),
  'TPS610982DSER':boost98(3.3,'3.3 V','a 2.8 V linear regulator','/350/650','/500/700','/18/23','3.201/3.3/3.399'),
  'TPS610985DSER':boost98(3.0,'3.0 V','a load switch','/400/700','/550/750','/15/23','2.91/3.0/3.09')},
 summary='0.7-4.5 V input synchronous step-up converter with {m} main output and {f} as second output, 500 mA switch current limit, hysteretic current control, low-power mode with 300 nA',
 rows='''vin_V|4|0.7//4.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//4.7|1|VIN, SW, VMAIN, VSUB
sw_abs_max_V|4|-0.3//4.7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
current_limit_A|5|350/500/650|0.001|VIN 0.7 V to VMAIN|type:switch
inductor_ripple_mA|5|/100/|1|inductor current ripple
second_output_limit_mA|5|200//|1|VSUB, TJ -20 to 125 C
mode_high_V|6|1.2//|1|MODE
mode_low_V|6|//0.4|1|MODE
tsd_C|6|/150/|1|25 C hysteresis
'''+theta(4,'207.3 118.9 136.4 8.3 136.4 -'),
 equations=dict(clock_setting=dict(expr='No clock: hysteretic control with 100 mA of inductor ripple',src='ds',loc='p. 5 inductor current ripple',check='the ripple and the voltages across the inductor set the frequency; none is printed'),
  output_setting=noset('Fixed outputs by version, dividers inside','p. 3 device comparison table, p. 6','VMAIN within 3 % in PWM operation')),
 gaps=[NO_ON,('clock_kHz','no clock: hysteretic control, no frequency printed'),('reference_V','fixed output: the divider is inside')])
F['lm2662'] = fam(family='LM2662 (frequency pin) and LM2663 (shutdown pin)',
 parts={'LM2662MX/NOPB':dict(pkg='D8',pins='FC CAP+ GND CAP- OUT LV OSC V+',m='10 or 75 kHz by a pin',rows='''quiescent_uA|5|/1.3/4|1000|no load, FC at V+; 0.3 typ, 0.8 max mA with FC open
clock_kHz|5|27.5/75/|1|output switches, FC at V+; 3.5 min, 10 typ with FC open
clock_range_kHz|5|10//75|1|typical values of the two settings of FC''',equations=dict(clock_setting=dict(expr='FC open: 10 kHz; FC at V+: 75 kHz, half of the oscillator frequency; a capacitor at OSC lowers it',src='ds',loc='p. 5 switching frequency, p. 10',set_by='pin'))),
  'LM2663MX/NOPB':dict(pkg='D8',pins='SD CAP+ GND CAP- OUT LV OSC V+',m='75 kHz',rows='''quiescent_uA|5|/1.3/4|1000|no load, SD at ground
shutdown_uA|5|/10/|1|SD high
clock_kHz|5|27.5/75/|1|output switches; oscillator at 150 kHz''',equations=dict(clock_setting=fixed('Fixed internal oscillator, 150 kHz typ, output switches at half of it; no setting pin','p. 5 and note 6')))},
 summary='1.5-5.5 V input unregulated charge pump, inverter or doubler, 200 mA, {m}',
 rows='''vin_V|5|1.5//5.5|1|inverter with LV at ground; from 3.5 V with LV open, from 2.5 V as a doubler
iout_max_A|5|200//|0.001|output current, a guaranteed minimum
tj_max_C|4|-40//105|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
output_resistance_ohm|5|/3.5/7|1|200 mA
theta_ja_K_W|4|/170/|1|board not stated''',
 equations=dict(output_setting=noset('Inverter: V_OUT = -(V+) + I_L*R_OUT; doubler: V_OUT = 2*V+ - I_L*R_OUT; unregulated','p. 5 output resistance','inverter, V+ 5 V, 200 mA in 3.5 ohm: -4.3 V (computed)')),
 gaps=[NO_ON,NO_REF,PUMP_LIMIT])
F['tps60150'] = fam(family='TPS60150',
 parts={'TPS60150DRVR':dict(pkg='DRV',vout=5,pins='GND VIN VOUT CP+ CP- ENA EP',rows=theta(4,'69.1 79.8 38.6 1.2 38.4 9.2'))},
 pad='net not named in the pin table',
 summary='2.7-5.5 V input regulated step-up charge pump, 5 V fixed output, 140 mA, 1.5 MHz, skip mode at light load',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|all pins
output_V|5|4.8/5/5.2|1|up to 50 mA, VIN 2.7 to 5.5 V
iout_max_A|5|140//|0.001|VIN 3.3 to 5.5 V; 120 mA from 3.1 V
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum operating junction temperature
quiescent_uA|5|/80/|1|skip mode, no load, not switching
quiescent_loaded_mA|5|/4.7/|1|140 mA load
shutdown_uA|5|//1|1|ENA 0 V
current_short_A|5|/80/|0.001|VOUT 0 V
uvlo_V|5|/1.9/2.1|1|undervoltage lockout threshold
clock_kHz|5|/1.5/|1000|
soft_start_us|5|/150/|1|enable to 90 % of the output
en_high_V|5|1.3//|1|ENA
en_low_V|5|//0.4|1|ENA
tsd_C|5|/160/|1|recovers at 140 C''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 5 switching frequency'),
  output_setting=noset('Fixed 5 V output, divider inside','p. 5 output voltage','4.8 to 5.2 V up to 50 mA')),
 gaps=[NO_ON,('reference_V','fixed output: no feedback pin'),('current_limit_A','only the current into a short is given, see current_short_A')])
PACKAGE['RWL'] = ('RWL0009A','VQFN-9 (RWL0009A)',[2.5,2.5,1],[['1',-.9,-.77,1.1,.3],['2',0,-.17,2.9,.3],['3',-1.15,.475,.6,.25],['4',-.75,1.15,.25,.6],['5',-.25,1.15,.25,.6],['6',.25,1.15,.25,.6],['7',.75,1.15,.25,.6],['8',1.15,.475,.6,.25],['9',.725,-.77,1.45,.3]],'2.9 1.45 1.1 0.9 0.725 0.3 0.77 0.17 0.475 1.15 2.3 0.6 0.25 0.5')
F['tps61236p'] = fam(family='TPS61235P (5.1 V) and TPS61236P (adjustable)',
 parts={'TPS61235PRWLR':dict(pkg='RWL',vout=5.1,pins='PGND SW VIN CC AGND FB EN INACT VOUT',rows='output_V|5|5.0/5.1/5.2|1|PWM mode; 5.2 V typ in PFM'),
  'TPS61236PRWLR':dict(pkg='RWL',pins='PGND SW VIN CC AGND FB EN INACT VOUT',rows='reference_V|5|1.219/1.244/1.269|1|PWM mode; 1.256 V typ in PFM\nvout_V|4|2.9//5.5|1|recommended operating conditions')},
 summary='2.3 V to V_OUT - 0.6 V input synchronous step-up converter with integrated 14/14 mohm switches, 8 A valley current limit, quasi-constant 1 MHz, pulse frequency modulation at light load, {out}, programmable constant output current',
 rows='''vin_V|4|2.3//|1|recommended operating conditions; up to VOUT - 0.6 V
vin_abs_max_V|4|-0.3//6|1|VIN, EN, VOUT, CC, INACT, FB
sw_abs_max_V|4|-0.3//7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
uvlo_rising_V|5|/2.2/2.3|1|125 mV hysteresis
quiescent_uA|5|/5/30|1|into VOUT, not switching, VOUT 5.1 V; into VIN 5 typ, 11 max
shutdown_uA|5|/0.01/3|1|TJ -40 to 85 C
switch_high_side_mohm|5|/14/30|1|VOUT 5.1 V
switch_low_side_mohm|5|/14/30|1|VOUT 5.1 V
clock_kHz|5|750/1000/1250|1|VOUT 5.1 V, PWM mode
current_limit_A|5|6.5/8/9.5|1|TJ -20 to 100 C|type:valley
en_high_V|6|1.0//|1|EN
en_low_V|6|//0.4|1|EN
tsd_C|5|/140/|1|15 C hysteresis
inductor_uH|4|0.7/1/1.3|1|effective inductance, recommended
'''+theta(4,'28.7 24.1 10.9 0.1 10.8 1.6'),
 equations=dict(clock_setting=dict(expr='No setting pin: quasi-constant 1 MHz',src='ds',loc='p. 10 and p. 5 switching frequency',check='V_IN 3.6 V, V_OUT 5 V: switch on time (1 - V_IN/V_OUT)/f = 280 ns (computed)'),
  output_setting=divider(1.244,'p. 17 programming the output voltage',5,300,more='. Fixed 5.1 V version: FB goes to V_OUT')),
 gaps=[NO_ON,('reference_V','fixed output version: the divider is inside; the adjustable version has 1.244 V')])
F['lm2750'] = fam(family='LM2750-5.0 and LM2750-ADJ',
 parts={'LM2750SDX-5.0/NOPB':dict(pkg=None,pkgname='WSON-10 (DSC0010A)',body=[3,3,.8],lands=dual(10,2.8,.5,.6,.25,pad=(1.6,2)),landsloc='p. 28 DSC0010A recommended land pattern, turned to pin 1 upper left',vout=5,pins='VOUT VOUT GND SD GND GND CAP- VIN VIN CAP+ EP',rows='output_V|5|4.8/5/5.2|1|VIN 2.9 to 5.6 V, up to 120 mA\nvin_V|4|2.7//5.6|1|recommended operating conditions'),
  'LM2750SDX-ADJ/NOPB':dict(pkg=None,pkgname='WSON-10 (DSC0010A)',body=[3,3,.8],lands=dual(10,2.8,.5,.6,.25,pad=(1.6,2)),landsloc='p. 28 DSC0010A recommended land pattern, turned to pin 1 upper left',pins='VOUT VOUT FB SD GND GND CAP- VIN VIN CAP+ EP',rows='reference_V|5|1.17/1.232/1.294|1|FB, VIN 3.1 V\nvout_V|4|3.8//5.2|1|recommended operating conditions\nvin_V|4|2.7//5.6|1|VOUT 4.9 to 5.2 V; up to VOUT + 0.7 V below')},
 summary='2.7-5.6 V input regulated step-up charge pump, {out}, 120 mA, 1.7 MHz',
 rows='''vin_abs_max_V|4|-0.3//6|1|VIN
iout_max_A|4|0//120|0.001|VIN 2.9 to 5.6 V; 40 mA from 2.7 V
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/5/10|1000|no load, SD high, switching
shutdown_uA|5|//2|1|SD 0 V
clock_kHz|5|1/1.7/|1000|
current_limit_A|5|/300/|0.001|VOUT shorted to ground|type:output current into a short
en_high_V|6|1.3//|1|SD
en_low_V|6|//0.4|1|SD
'''+theta(5,'45.6 46.2 21.5 0.7 21.8 6.5'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.7 MHz typ; no setting pin','p. 5 switching frequency'),
  output_setting=divider(1.23,'p. 12 eq. 3',5,4.32,more='; R1 + R2 from 15 to 20 kohm. Fixed 5 V version: divider inside')),
 gaps=[NO_ON,('reference_V','fixed output version: the divider is inside')])
F['tps61161'] = fam(family='TPS61160 (26 V open-LED protection) and TPS61161 (38 V)',
 parts={'TPS61160DRVR':dict(pkg='DRV',pins='FB COMP GND SW CTRL VIN EP',f='26 V',rows='ovp_V|7|25/26/27|1|open LED protection at SW'),
  'TPS61161DRVR':dict(pkg='DRV',pins='FB COMP GND SW CTRL VIN EP',f='38 V',rows='ovp_V|7|37/38/39|1|open LED protection at SW')},
 pad='connect to the ground plane',
 summary='2.7-18 V input non-synchronous step-up white LED driver with an integrated 40 V, 0.3 ohm switch, 0.7 A peak current limit, 600 kHz, 0.2 V feedback for the LED current, {f} open-LED protection, external compensation',
 rows='''vin_V|5|2.7//18|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|VIN
sw_abs_max_V|5|-0.3//40|1|SW
vout_V|5|//38|1|from VIN, recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|//150|1|operating junction temperature
quiescent_uA|6|//1.8|1000|switching without load
shutdown_uA|6|//1|1|CTRL at ground, VIN 4.2 V
uvlo_falling_V|6|/2.2/2.5|1|70 mV hysteresis
en_high_V|6|1.2//|1|CTRL
en_low_V|6|//0.4|1|CTRL
reference_V|6|196/200/204|0.001|FB, full brightness
clock_kHz|6|500/600/700|1|
duty_max_pct|6|93/95/|1|VFB 100 mV
on_time_min_ns|6|/40/|1|minimum on pulse width
ea_gm_uS|6|240/320/400|1|
ea_ro_Mohm|6|/6/|1|
switch_low_side_mohm|6|/0.3/0.6|1000|VIN 3.6 V
current_limit_A|7|0.56/0.7/0.84|1|at the maximum duty cycle|type:peak
tsd_C|7|/160/|1|15 C hysteresis
'''+theta(5,'96.1 89 65.9 3.2 66.3 40.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ; no setting pin','p. 6 oscillator frequency'),
  output_setting=noset('I_LED = 200 mV/R_SET (from FB to ground); the LED string sets the output voltage','p. 6 feedback regulation voltage','R_SET 10 ohm: 20 mA (computed)')))
F['tps61165'] = fam(family='TPS61165',
 parts={'TPS61165DBVR':dict(pkg='DBV6',pins='VIN CTRL SW GND COMP FB',rows=theta(4,'210.1 46.8 56.7 0.5 50.2 -')),
  'TPS61165DRVR':dict(pkg='DRV',pins='FB COMP GND SW CTRL VIN EP',rows=theta(4,'80.7 55.4 140.2 0.3 36.5 0.9'))},
 pad='connect to the ground plane',
 summary='3-18 V input non-synchronous step-up LED driver with an integrated 40 V, 0.3 ohm switch, 1.2 A peak current limit, 1.2 MHz, 0.2 V feedback for the LED current, 38 V open-LED protection, external compensation',
 rows='''vin_V|4|3//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
sw_abs_max_V|4|-0.3//40|1|SW
vout_V|4|//38|1|from VIN, recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
quiescent_uA|5|//2.3|1000|switching without load
shutdown_uA|5|//1|1|CTRL at ground, VIN 4.2 V
uvlo_falling_V|5|/2.2/2.5|1|70 mV hysteresis
en_high_V|5|1.2//|1|CTRL
en_low_V|5|//0.4|1|CTRL
reference_V|5|196/200/204|0.001|FB, full brightness
clock_kHz|5|1.0/1.2/1.5|1000|
duty_max_pct|5|90/93/|1|VFB 100 mV
on_time_min_ns|5|/40/|1|minimum on pulse width
ea_gm_uS|5|240/320/400|1|
ea_ro_Mohm|5|/6/|1|
switch_low_side_mohm|5|/0.3/0.6|1000|VIN 3.6 V
current_limit_A|5|0.96/1.2/1.44|1|at the maximum duty cycle|type:peak
tsd_C|5|/160/|1|15 C hysteresis''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.2 MHz typ; no setting pin','p. 5 oscillator frequency'),
  output_setting=noset('I_LED = 200 mV/R_SET (from FB to ground); the LED string sets the output voltage','p. 5 feedback regulation voltage','R_SET 0.57 ohm: 351 mA (computed)')))

# --- constant on-time step-down converters for high input voltage
F['lm5008a'] = fam(family='LM5008A',
 parts={'LM5008AMMX/NOPB':dict(pkg='DGK',pins='SW BST RCL RTN FB RT/SD VCC VIN',rows=theta(4,'139.7 51.2 70.5 3.4 69.5 -')),
  'LM5008ASDX/NOPB':dict(pkg='NGU',pins='SW BST RCL RTN FB RT/SD VCC VIN EP',rows=theta(4,'42 27.6 18.5 0.3 18.5 4.3'))},
 pad='net not named in the pin table',
 summary='6-95 V input, 350 mA non-synchronous step-down converter with an integrated 1.25 ohm switch, constant on time set by a resistor and inversely proportional to the input, 2.5 V reference, no compensation',
 rows='''vin_V|4|6//95|1|recommended operating conditions
vin_abs_max_V|4|-0.3//100|1|VIN to GND
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/550/750|1|FB 3 V, VIN 48 V; typ at 25 C, max over temperature
shutdown_uA|5|/110/176|1|RT/SD 0 V; typ at 25 C, max over temperature
vcc_V|5|6.6/7/7.4|1|VIN 48 V; limits over temperature
vcc_uvlo_V|5|/5.3/|1|VCC increasing, 190 mV hysteresis
current_limit_A|5|0.41/0.51/0.61|1|limits over temperature|type:peak, followed by an off time set by RCL
on_time_200k_10V_us|5|2.15/2.77/3.5|1|RON 200 kohm, VIN 10 V
on_time_200k_95V_ns|5|200/300/420|1|RON 200 kohm, VIN 95 V
off_time_min_ns|5|/300/|1|FB 0 V
reference_V|5|2.445/2.5/2.55|1|limits over temperature
ovp_V|5|/2.875/|1|at FB, switch off
switch_mohm|6|/1.25/2.57|1000|200 mA; typ at 25 C, max over temperature
tsd_C|5|/165/|1|25 C hysteresis
on_time_min_ns|11|400//|1|recommended at the maximum input|text
clock_kHz|14|/223/|1|design example: RT 324 kohm, VOUT 10 V|text''',
 equations=dict(clock_setting=dict(expr='t_ON = 1.385e-10*R_T/V_IN (s, ohm, V), so f = V_OUT/(1.385e-10*R_T) in continuous conduction',src='ds',loc='p. 11 eq. 4',check='R_T 324 kohm, V_OUT 10 V: 223 kHz (computed), as on p. 14',set_by='resistor'),
  output_setting=divider(2.5,'p. 5 reference, p. 14 parts list',10,1,'R_FB2','R_FB1')),
 gaps=[('clock_range_kHz','no range printed; the on time must stay above 400 ns at the highest input')])
# --- step-up converters in chip-scale packages and at high current
PACKAGE['YFF9'] = ('YFF0009','DSBGA-9 (YFF0009)',[1.318,1.222,.625],[[f'{c}{n+1}',(n-1)*.4,(i-1)*.4,.23,.23] for i,c in enumerate('ABC') for n in range(3)],'0.23 0.4')
PACKAGE['YFF9B'] = ('YFF0009','DSBGA-9 (YFF0009)',[1.336,1.236,.625],PACKAGE['YFF9'][3],'0.23 0.4')
_yff9 = 'A1=VOUT A2=VOUT A3=VIN B1=SW B2=SW B3=EN C1=GND C2=GND C3='
F['tps61240'] = fam(family='TPS61240 (500 mA valley limit) and TPS61241 (600 mA)',
 parts={'TPS61240DRVR':dict(pkg='DRV',vout=5,pins='GND VOUT FB EN L VIN EP',rows='current_limit_A|5|500/600/|0.001|VOUT 5 V|type:valley\n'+theta(4,'104.1 97.1 74.0 4.5 74.4 48.4')),
  'TPS61241YFFR':dict(pkg='YFF6',vout=5,balls='A1=VIN A2=GND B1=L B2=VOUT C1=EN C2=FB',rows='current_limit_A|5|600/700/|0.001|VOUT 5 V|type:valley\n'+theta(4,'132.7 1.2 22.4 5.2 22.4 -'))},
 pad='net not named in the pin table',
 summary='2.3-5.5 V input synchronous step-up converter with integrated 250/290 mohm switches, 5 V fixed output, 200 mA, quasi-constant 3.5 MHz, power save mode',
 rows='''vin_V|4|2.3//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN, L, EN
sw_abs_max_V|4|-0.3//7|1|L
output_V|5|4.9/5.0/5.1|1|VIN 2.3 to 5.5 V, up to 200 mA
iout_max_A|5|200//|0.001|VIN 2.3 to 5.5 V
tj_max_C|4|-40//125|1|recommended operating conditions
current_short_A|5|200/350/|0.001|peak
switch_high_side_mohm|5|/290/|1|VIN 5 V, TA 25 C
switch_low_side_mohm|5|/250/|1|VIN 5 V, TA 25 C
quiescent_uA|5|/30/40|1|no load, power save mode
shutdown_uA|5|//1.5|1|EN at ground
uvlo_falling_V|5|/2.0/2.1|1|VIN falling
uvlo_rising_V|5|/2.1/2.2|1|VIN rising
en_high_V|5|//1.0|1|EN
en_low_V|5|0.4//|1|EN
clock_kHz|5|/3.5/|1000|depends on the output current, figure 7
soft_start_us|5|//300|1|enable to output at no load
tsd_C|5|/140/|1|20 C hysteresis
inductor_uH|4|0.4/1/1.5|1|recommended operating conditions''',
 equations=dict(clock_setting=fixed('No setting pin: quasi-constant 3.5 MHz','p. 5 and p. 9'),
  output_setting=noset('Fixed 5 V output, divider inside; FB goes to V_OUT','p. 13 programming the output voltage','4.9 to 5.1 V up to 200 mA')),
 gaps=[NO_ON,('reference_V','fixed output: the divider is inside')])
def boost253(vout,out,vin,uv,lim,en,iq=''):
    return dict(pkg='YFF9',vout=vout,balls=_yff9+'MODE',rows=f'output_V|6|{out}|1|PWM operation, open loop\nvin_V|5|{vin}|1|recommended operating conditions\n{uv}\ncurrent_limit_A|6|{lim}|1|auto PFM and ultrasonic mode|type:valley\n{en}')
_a253 = ('4.9/5/5.1','2.3//5.5','uvlo_rising_V|6|/2.2/2.3|1|VIN rising\nuvlo_falling_V|6|/2.1/2.2|1|VIN falling')
F['tps61253a'] = fam(family='TPS61253A and TPS61253F (5 V) and TPS61253E (5.25 V)',
 parts={'TPS61253AYFFR':boost253(5,*_a253,'3.4/4/4.6','en_high_V|6|//1.2|1|EN\nen_low_V|6|0.4//|1|EN'),
  'TPS61253FYFFR':boost253(5,*_a253,'3.9/4.5/5.1','en_high_V|6|//0.9|1|EN\nen_low_V|6|0.36//|1|EN'),
  'TPS61253EYFFR':boost253(5.25,'5.145/5.25/5.355','2.5//5.5','uvlo_rising_V|6|2.4/2.5/2.6|1|VIN rising\nuvlo_falling_V|6|2.3/2.4/2.5|1|VIN falling','3.9/4.5/5.1','en_high_V|6|//0.9|1|EN\nen_low_V|6|0.36//|1|EN')},
 summary='2.3-5.5 V input synchronous step-up converter with integrated 35/60 mohm switches, {out}, 1.5 A, quasi-constant 3.8 MHz, automatic, ultrasonic or forced PWM mode by a pin',
 rows='''vin_abs_max_V|5|-0.3//6|1|VIN, EN, MODE, VOUT
sw_abs_max_V|5|-0.3//7|1|SW
iout_max_A|3|//1500|0.001|device comparison table|text
tj_max_C|5|-40//125|1|recommended operating conditions
quiescent_uA|6|/42/50|1|into VIN, not switching, VIN 3.6 V, VOUT 5 V; into VOUT 6.6 typ, 12 max
shutdown_uA|6|/0.05/1.3|1|EN at ground, TJ -40 to 85 C
switch_low_side_mohm|6|/35/55|1|
switch_high_side_mohm|6|/60/80|1|
clock_kHz|7|/3800/|1|PWM mode, VIN 3.6 V; above 25 kHz in ultrasonic mode
soft_start_us|7|/600/|1|EN high to output, no load
tsd_C|7|/150/|1|20 C hysteresis
inductor_uH|5|0.33//1.3|1|effective inductance, recommended operating conditions
'''+theta(5,'108.3 1.2 28.8 0.6 28.9 -'),
 equations=dict(clock_setting=fixed('No setting pin: quasi-constant 3.8 MHz','p. 7 and p. 11'),
  output_setting=noset('Fixed outputs by version, divider inside','p. 4 device comparison, p. 6','TPS61253A: 4.9 to 5.1 V')),
 gaps=[NO_ON,('reference_V','fixed output: no feedback pin')])
def boost256(vout,out,cond,vin,lim):
    return dict(pkg='YFF9B',vout=vout,balls=_yff9+'BP',rows=f'output_V|7|{out}|1|{cond}\nvin_V|5|{vin}|1|recommended operating conditions\ncurrent_limit_A|8|{lim}|0.001|EN high, BP low, open loop|type:valley')
F['tps61256'] = fam(family='TPS61253 and TPS61256 (5 V), TPS61254 and TPS61258 (4.5 V), TPS61259 (5.1 V) and TPS612592 (5.2 V)',
 parts={'TPS61253YFFR':boost256(5,'4.92/5/5.08','PWM operation, no load, open loop','2.65//4.85','3300/3620/3900'),
  'TPS61254YFFR':boost256(4.5,'4.43/4.5/4.57','PWM operation, no load, open loop','2.5//4.35','1900/2150/2400'),
  'TPS61256YFFR':boost256(5,'4.9/5/5.2','VIN 2.65 to 4.85 V, up to 700 mA','2.5//4.85','1900/2150/2400'),
  'TPS61258YFFR':boost256(4.5,'4.3/4.5/4.65','VIN 3.3 to 4.35 V, up to 1500 mA','2.65//4.35','3300/3620/3900'),
  'TPS61259YFFR':boost256(5.1,'5.02/5.1/5.18','PWM operation, no load, open loop','2.65//4.85','3300/3620/3900')},
 summary='2.5-4.85 V input synchronous step-up converter with integrated 100/170 mohm switches, {out}, quasi-constant 3.5 MHz, power save mode, bypass pin',
 rows='''vin_abs_max_V|5|-0.3//7|1|VIN, VOUT, SW, EN, BP
sw_abs_max_V|5|-0.3//7|1|SW
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating virtual junction
quiescent_uA|6|/30/45|1|into VIN, not switching, no load, VIN 3.6 V; into VOUT 7 typ, 15 max
shutdown_uA|6|/0.85/5.0|1|EN and BP at ground
uvlo_falling_V|6|/2.0/2.1|1|0.1 V hysteresis
en_high_V|6|1.0//|1|EN, BP
en_low_V|6|//0.4|1|EN, BP
switch_high_side_mohm|8|/170/|1|
switch_low_side_mohm|8|/100/|1|
clock_kHz|8|/3.5/|1000|VIN 3.6 V, VOUT 4.5 V
tsd_C|8|/140/|1|20 C hysteresis
inductor_uH|5|0.7/1.0/2.9|1|recommended operating conditions
'''+theta(6,'108.3 1.0 18 4.2 17.9 -'),
 equations=dict(clock_setting=fixed('No setting pin: quasi-constant 3.5 MHz','p. 8 and p. 15'),
  output_setting=noset('Fixed outputs by version, divider inside','p. 4 device options, p. 7','TPS61256: 4.9 to 5.2 V')),
 gaps=[NO_ON,('reference_V','fixed output: no feedback pin')])
RQQ = [['1',-1.4125,-.875,.575,.25],['1',-1.2375,-1.1,.225,.7],['2',-1.425,-.375,.55,.25],['3',-1.075,.2,1.25,.4],['3',-.65,.725,.4,1.45],['4',0,.25,.4,1],
       ['5',1.075,.2,1.25,.4],['5',.65,.725,.4,1.45],['6',1.425,-.375,.55,.25],['7',1.4125,-.875,.575,.25],['7',1.2375,-1.1,.225,.7],*[[str(8+i),.75-.5*i,-1.175,.25,.55] for i in range(4)]]
PACKAGE['RQQ'] = ('RQQ0011A','VQFN-HR-11 (RQQ0011A)',[3,2.5,1],RQQ,'1.175 0.575 0.225 0.4875 0.7 0.875 0.375 0.25 0.55 1.425 1.25 1.45 0.65 0.4 1')
F['tps61288'] = fam(family='TPS61288 (HotRod) and TPS61288L (HotRod Lite)',
 parts={'TPS61288RQQR':dict(pkg='RQQ',pins='FB COMP PGND SW VOUT EN VIN BST SW AGND VCC',rows=theta(5,'71.4 - - 2.7 15.8 -')+'\ntheta_ja_evm_K_W|5|/33.6/|1|evaluation board')},
 summary='2-18 V input synchronous step-up converter with integrated 6.5/8.5 mohm switches, 15 A peak current limit, output 4.5 to 18 V, quasi-constant 500 kHz, pulse frequency modulation at light load, 0.6 V reference, external compensation',
 rows='''vin_V|5|2.0//18|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|VIN, VOUT, SW
sw_abs_max_V|5|-0.3//20|1|SW
vout_V|5|4.5//18|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating junction temperature
uvlo_rising_V|6|/2.3/2.4|1|VIN rising
uvlo_falling_V|6|1.8/1.9/2|1|VIN falling, VOUT above 3 V
vcc_V|6|/4.8/|1|5 mA, VIN 9 V
quiescent_uA|6|/110/165|1|into VOUT, not switching, TJ -40 to 85 C; into VIN 3 typ, 10 max
shutdown_uA|6|//2.1|1|TJ -40 to 85 C
reference_V|6|0.588/0.6/0.612|1|PWM operation
switch_high_side_mohm|6|/8.5/|1|VCC 5 V
switch_low_side_mohm|6|/6.5/|1|VCC 5 V
current_limit_A|6|12/15/17.1|1|VIN 7.2 V, VOUT 16 V, 2.2 uH, TJ -20 to 125 C|type:peak
en_high_V|6|//1.2|1|EN
en_low_V|6|0.4//|1|EN
ea_gm_uS|6|/180/|1|
current_sense_gain_A_V|6|/13.5/|1|peak inductor current over COMP voltage
soft_start_ms|6|/3/|1|VIN 7.2 V, VOUT 16 V
clock_kHz|6|440/500/600|1|VIN 7.2 V, VOUT 16 V, and VIN 3.6 V, VOUT 13 V
on_time_min_ns|6|/60/110|1|
tsd_C|7|/160/|1|20 C hysteresis
inductor_uH|5|0.8//5.6|1|effective inductance, recommended operating conditions''',
 equations=dict(clock_setting=fixed('No setting pin: 500 kHz typ from an off time that follows the input and output voltage','p. 6 switching frequency, p. 10'),
  output_setting=divider(.6,'p. 14 eq. 1',16,20)))
F['lmc7660'] = fam(family='LMC7660',
 parts={'LMC7660IMX/NOPB':dict(pkg='D8',pins='NC CAP+ GND CAP- VOUT LV OSC V+',rows='')},
 summary='1.5-10 V input unregulated charge-pump inverter, 20 mA, 5 kHz switching from a 10 kHz oscillator',
 rows='''vin_V|2|3//10|1|pin 6 open; 1.5 to 3.5 V with pin 6 at ground
tj_max_C|2|//150|1|absolute maximum junction temperature; no recommended value printed
quiescent_uA|2|/120/200|1|no load, 25 C; 400 max over temperature
output_resistance_ohm|3|/55/100|1|20 mA, 25 C; 120 max over temperature
oscillator_kHz|3|/10/|1|pin 7 open
theta_ja_K_W|2|/160/|1|SOIC, board not stated''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 10 kHz typ, divided by two (block diagram); a capacitor at OSC lowers it; no setting pin','p. 3 oscillator frequency, p. 1 block diagram, p. 7'),
  output_setting=noset('V_OUT = -(V+) + I_L*R_OUT, unregulated','p. 3 output source resistance','V+ 5 V, 20 mA in 55 ohm: -3.9 V (computed)')),
 literal=dict(clock_kHz=dict(typ=5,cond='output switches, half of the oscillator frequency',src='ds',loc='p. 3 oscillator frequency; p. 1 block diagram, divide by two',method='computed')),
 gaps=[NO_ON,NO_REF,PUMP_LIMIT])
# --- battery chargers with a switching converter (class `charger`)
RGEH = ('RGE0024H','VQFN-24 (RGE0024H)',[4,4,1],quad(24,3.825,.5,.58,.24,2.7),'0.58 0.24 0.5 3.825 2.7')
PACKAGE['RGEH'] = RGEH
RTW = dict(pkg=None,pkgname='WQFN-24 (RTW)',body=[4,4,.8],lands=quad(24,3.95,.5,.85,.28,2.7))
BY_REGISTER = [('prog_gain_V','the charge current is set in a register, not by a resistor'),
               ('iprecharge_ratio','set in a register as a current, see iprecharge_A'),('iterm_ratio','set in a register as a current, see iterm_A'),
               ('rds_on_mohm','a switching charger without a linear pass element: see the switch_ and rds_on_bat_ values'),
               ('icharge_vs_tj','no curve of charge current over junction temperature was digitised; tj_reg_C has the regulated temperature')]
F['bq24193'] = fam(family='bq24193',cls='charger',
 parts={'BQ24193RGER':dict(pkg='RGEH',pins='VBUS PSEL PG STAT SCL SDA INT OTG CE ILIM TS1 TS2 BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='3.9-17 V input, 4.5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 5 V 1.3 A boost out of the battery, set over I2C',
 rows='''vin_V|6|3.9//17|1|recommended operating conditions
vin_abs_max_V|5|-2//22|1|VBUS
sw_abs_max_V|5|-2//20|1|SW
uvlo_rising_V|6|3.6//|1|VBUS rising, for active I2C, no battery
iin_max_A|6|//3|1|recommended operating conditions
vreg_V|30|3.504//4.400|1|register range in 16 mV steps; accuracy 0.5 %|text
icharge_max_A|6|//4.5|1|recommended operating conditions; register range 512 to 4544 mA
iprecharge_A|29|128//2048|0.001|register range|text
iterm_A|29|128//2048|0.001|register range|text
vprecharge_V|7|2.8/3.0/3.1|1|precharge to fast charge, REG04[1] = 1
recharge_drop_V|7|/100/|0.001|below the regulated voltage, REG04[0] = 0
quiescent_uA|6|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|6|//5|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|6|/32/55|1|no VBUS, battery switch on, -40 to 85 C; 12 typ, 20 max with it off
rds_on_in_mohm|7|/23/38|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|7|/27/45|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|7|/32/48|1|SW to PGND, TJ -40 to 125 C
rds_on_bat_mohm|7|/12/20|1|SYS to BAT, TJ -40 to 125 C
ilim_gain_V|8|435/485/530|1|input current limit times RILIM, 1.5 A
current_limit_A|8|5.3/7/|1|high-side switch|type:peak
clock_kHz|8|1300/1500/1700|1|
vin_ovp_V|6|17.4/18/|1|VBUS rising
tj_reg_C|8|115/120/125|1|REG06[1:0] = 11, junction temperature regulation
tsd_C|8|/160/|1|30 C hysteresis
tj_max_C|6|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(6,'32.2 29.8 9.1 0.3 9.1 2.2'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 8 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2], up to 4544 mA (I2C register); input current limit 485 V/R_ILIM at most','p. 29 charge current control register, p. 8 K_ILIM','n = 24 (default 011000): 2048 mA')),
 gaps=BY_REGISTER)
F['bq24195l'] = fam(family='bq24195 and bq24195L',cls='charger',
 parts={f'BQ24195{v}RGER':dict(pkg='RGEH',m=m,pins='VBUS D+ D- STAT SCL SDA INT OTG CE ILIM TS1 TS2 BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows=r)
  for v,m,r in (('','4.5 A','icharge_max_A|6|//4.5|1|recommended operating conditions; register range 512 to 4544 mA'),
   ('L','2.5 A','icharge_max_A|6|//2.5|1|system output current, bq24195L; register range 512 to 2496 mA|text'))},
 summary='3.9-17 V input, {m} switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 5.1 V boost out of the battery, USB input detection, set over I2C',
 rows='''vin_V|5|3.9//17|1|recommended operating conditions
vin_abs_max_V|5|-2//22|1|VBUS
sw_abs_max_V|5|-2//20|1|SW
uvlo_rising_V|6|3.6//|1|VBUS rising, for active I2C, no battery
iin_max_A|6|//3|1|recommended operating conditions
vreg_V|30|3.504//4.400|1|register range in 16 mV steps; accuracy 0.5 %|text
iprecharge_A|29|128//2048|0.001|register range|text
iterm_A|29|128//2048|0.001|register range|text
vprecharge_V|7|2.8/3.0/3.1|1|precharge to fast charge, REG04[1] = 1
recharge_drop_V|7|/100/|0.001|below the regulated voltage, REG04[0] = 0
quiescent_uA|6|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|6|//5|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|6|/32/55|1|no VBUS, battery switch on, -40 to 85 C; 12 typ, 20 max with it off
rds_on_in_mohm|7|/23/38|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|7|/30/48|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|7|/35/51|1|SW to PGND, TJ -40 to 125 C
rds_on_bat_mohm|7|/12/20|1|SYS to BAT, TJ -40 to 125 C
ilim_gain_V|8|435/485/530|1|input current limit times RILIM, 1.5 A
vin_ovp_V|6|17.4/18/|1|VBUS rising
tj_reg_C|8|/120/|1|REG06[1:0] = 11, junction temperature regulation
tsd_C|8|/160/|1|30 C hysteresis
tj_max_C|6|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
current_limit_A|8|5.3/7/|1|high-side switch|type:peak
clock_kHz|8|1300/1500/1700|1|
'''+theta(6,'32.2 29.8 9.1 0.3 9.1 2.2'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 8 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2] (I2C register), up to 4544 mA, bq24195L 2496 mA; input current limit 485 V/R_ILIM at most','p. 29 charge current control register, p. 8 K_ILIM','n = 24 (default 011000): 2048 mA')),
 gaps=BY_REGISTER)
REG895 = '''vin_abs_max_V|@A|-2//22|1|VBUS, converter not switching
sw_abs_max_V|@A|-2//16|1|SW; -3 V for 10 ns
iin_max_A|@A|//3.25|1|recommended operating conditions
vprecharge_V|@C|2.8/3/3.1|1|precharge to fast charge, REG06[1] = 1
iprecharge_A|@C|64//1024|0.001|register range in 64 mA steps
iterm_A|@C|64//1024|0.001|register range in 64 mA steps
recharge_drop_V|@C|/100/|0.001|below the regulated voltage, REG06[0] = 0; 200 mV with 1
vreg_V|@C|3.840//4.608|1|register range in 16 mV steps; accuracy 0.5 %
vin_V|@Q|3.9//14|1|VBUS operating range
uvlo_rising_V|@Q|3.6//|1|VBUS, for active I2C, no battery
quiescent_uA|@Q|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|@Q|//5|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|@Q|/32/60|1|no VBUS, battery switch on, TJ below 85 C; 12 typ, 23 max with it off
rds_on_bat_mohm|@C|/11/19|1|SYS to BAT, TJ -40 to 125 C
vin_ovp_V|@Q|14//14.6|1|VBUS rising
tj_max_C|@Q|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''
def reg895(a,q,c): return REG895.replace('@A',str(a)).replace('@Q',str(q)).replace('@C',str(c))
F['bq25895'] = fam(family='BQ25895',cls='charger',
 parts={'BQ25895RTWR':dict(RTW,landsloc='p. 64 land pattern RTW',pins='VBUS D+ D- STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID DSEL EP',rows='')},
 summary='3.9-14 V input, 5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 4.55-5.55 V 3.1 A boost out of the battery, high-voltage adapter handshake, set over I2C',
 rows=reg895(6,7,8)+'''icharge_max_A|6|//5|1|recommended operating conditions; register range 0 to 5056 mA in 64 mA steps
rds_on_in_mohm|8|/27/44|1|reverse blocking switch, VBUS to PMID, TJ -40 to 125 C
switch_high_side_mohm|8|/27/47|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|8|/16/28|1|SW to GND, TJ -40 to 125 C
ilim_gain_V|9|320/355/390|1|input current limit times RILIM, 1.5 A
clock_kHz|11|1320/1500/1680|1|digital clock and PWM switching frequency
tj_reg_C|9|/120/|1|REG08[1:0] = 11, junction temperature regulation
tsd_C|9|/160/|1|30 C hysteresis
'''+theta(7,'31.8 27.9 8.7 0.3 8.7 2.0'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 9 and p. 11'),
  charge_current=noset('I_CHG = 64 mA*n, n the seven bits REG04[6:0] (I2C register), up to 5056 mA; input current limit 355 V/R_ILIM at most','p. 8 fast charge current, p. 9 K_ILIM','n = 79: 5056 mA')),
 gaps=[*BY_REGISTER,('current_limit_A','the sheet gives no peak limit of the converter switches')])
F['bq25896'] = fam(family='bq25896',cls='charger',
 parts={'BQ25896RTWR':dict(RTW,landsloc='p. 64 land pattern RTW',pins='VBUS PSEL PG STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID NC EP',rows='')},
 summary='3.9-14 V input, 3 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 4.55-5.55 V boost out of the battery, set over I2C',
 rows=reg895(7,8,9)+'''icharge_max_A|7|//3|1|recommended operating conditions; register range 0 to 3008 mA in 64 mA steps
rds_on_in_mohm|8|/27/44|1|reverse blocking switch, VBUS to PMID, TJ -40 to 125 C
switch_high_side_mohm|9|/33/53|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|9|/18/30|1|SW to GND, TJ -40 to 125 C
ilim_gain_V|10|320/355/390|1|input current limit times RILIM, 1.5 A
clock_kHz|12|1320/1500/1680|1|digital clock and PWM switching frequency
tj_reg_C|10|/120/|1|REG08[1:0] = 11, junction temperature regulation
tsd_C|10|/160/|1|30 C hysteresis
'''+theta(8,'31.8 27.9 8.7 0.3 8.7 2.0'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 10 and p. 12'),
  charge_current=noset('I_CHG = 64 mA*n, n the seven bits REG04[6:0] (I2C register), up to 3008 mA; input current limit 355 V/R_ILIM at most','p. 9 fast charge current, p. 10 K_ILIM','n = 47: 3008 mA')),
 gaps=[*BY_REGISTER,('current_limit_A','the sheet gives no peak limit of the converter switches')])
F['bq25601'] = fam(family='BQ25601',cls='charger',
 parts={'BQ25601RTWR':dict(RTW,landsloc='p. 63 land pattern RTW',pins='VAC PSEL PG STAT SCL SDA INT NC CE NC TS QON BAT BAT SYS SYS GND GND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='3.9-13.5 V input, 3 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, boost out of the battery, set over I2C',
 rows='''vin_V|8|3.9//13.5|1|VBUS operating range
vin_abs_max_V|7|-2//22|1|VAC and VBUS, converter not switching
sw_abs_max_V|7|-2//16|1|SW
uvlo_rising_V|8|/3.3/3.6|1|VAC rising
iin_max_A|7|//3.25|1|recommended operating conditions
vreg_V|10|3.856//4.624|1|register range in 32 mV steps; accuracy 0.5 %
icharge_max_A|7|//3.0|1|recommended operating conditions; register range 0 to 3000 mA in 60 mA steps
iprecharge_A|10|153/171/189|0.001|register at 180 mA
iterm_A|10|150/180/216|0.001|register at 180 mA, charge current above 780 mA
vprecharge_V|10|3.0/3.12/3.24|1|precharge to fast charge
recharge_drop_V|10|90/120/150|0.001|below the regulated voltage, REG04[0] = 0; 230 mV typ with 1
quiescent_uA|8|/1.5/3|1000|into VBUS at 12 V, converter not switching
battery_leakage_uA|8|//5|1|VBUS below the lockout, VBAT 4.5 V, between BAT and VBUS, TJ below 85 C
battery_standby_uA|8|/58/85|1|no VBUS, battery switch on, I2C disabled, TJ below 85 C; 17 typ, 33 max with it off
rds_on_in_mohm|9|/45/|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|9|/62/|1|PMID to SW, VREGN 5 V
switch_low_side_mohm|9|/71/|1|SW to GND, VREGN 5 V
rds_on_bat_mohm|9|/19.5/30|1|BAT to SYS, VBAT 4.2 V, TJ -40 to 125 C
current_limit_A|12|5.2//8.0|1|high-side switch, cycle by cycle|type:peak
clock_kHz|12|1320/1500/1680|1|buck mode
vin_ovp_V|9|6.1/6.4/6.7|1|VAC rising, REG06[7:6] = 01, the default
tj_reg_C|11|/110/|1|REG05[1] = 1, junction temperature regulation; 90 C with 0
tsd_C|11|/160/|1|
tj_max_C|8|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
tj_abs_max_C|7|-40//150|1|operating junction temperature
'''+theta(8,'35.6 22.7 11.9 0.2 12 2.6'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 12 PWM switching frequency'),
  charge_current=noset('I_CHG = 60 mA*n, n the register code (I2C), up to 3000 mA','p. 10 charge current regulation','n = 12: 720 mA')),
 gaps=BY_REGISTER)
F['bq25883'] = fam(family='BQ25883',cls='charger',
 parts={'BQ25883RGER':dict(pkg='RGEH',pins='D- STAT CE SDA SCL INT TS ILIM PG NC REGN BTST BAT BAT SYS SYS SW SW GND GND PMID PMID VBUS D+ EP',rows='')},
 summary='3.9-6.2 V input, 2.2 A switching charger for two lithium cells in series from a 5 V source (step-up), 1.5 MHz, power path with integrated switches, 5 V output from the battery, set over I2C',
 rows='''vin_V|7|3.9//6.2|1|VBUS operating range
vin_abs_max_V|6|-0.3//20|1|VBUS, converter not switching
sw_abs_max_V|6|-0.3//13|1|SW
uvlo_rising_V|7|/3.3/3.68|1|VBUS rising, for active I2C, no battery
iin_max_A|6|//3.3|1|recommended operating conditions, average
vreg_V|7|6.8//9.2|1|two cells; register range in 10 mV steps
vreg_at_8V4_V|7|8.35/8.4/8.44|1|register at 8.40 V, TJ 0 to 85 C
icharge_max_A|7|//2200|0.001|charge current regulation range, from 100 mA in 50 mA steps|text
iprecharge_A|8|50//800|0.001|register range in 50 mA steps
iterm_A|8|50//800|0.001|register range in 50 mA steps
vprecharge_V|8|5.7/6/6.3|1|two cells, precharge to fast charge, register at 6.0 V
recharge_drop_V|8|/200/|0.001|below the regulated voltage, VRECHG = 01
quiescent_uA|7|/1.5/3|1000|into VBUS, converter not switching
battery_standby_uA|7|/12/20|1|out of BAT
switch_high_side_mohm|8|/32/46.5|1|SW to SYS, TJ -40 to 125 C
switch_low_side_mohm|8|/42/62.9|1|SW to GND, TJ -40 to 125 C
rds_on_bat_mohm|8|/18/22.5|1|SYS to BAT, TJ -40 to 85 C
ilim_gain_V|8|1012/1098/1185|1|input current limit times RILIM, 1.5 A
rds_on_in_mohm|9|/33/50.9|1|blocking switch, VBUS to PMID, TJ -40 to 125 C
tj_reg_C|9|/120/|1|TREG = 120 C, junction temperature regulation
tsd_C|9|/150/|1|recovers at 120 C
clock_kHz|12|1.35/1.5/1.65|1000|digital clock and PWM switching frequency
vin_ovp_V|7|6.2//6.6|1|VBUS rising
tj_abs_max_C|6|-40//150|1|junction temperature
tj_max_C|7|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(6,'32.4 26.7 10.7 0.4 10.6 -')+'\n'+theta(7,'- - - - - 3.7'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 10 and p. 12'),
  charge_current=noset('I_CHG set in 50 mA steps in a register (I2C), 100 to 2200 mA; input current limit 1098 V/R_ILIM at most','p. 7 charge current regulation, p. 8 K_ILIM','R_ILIM 732 ohm: 1.5 A (computed)')),
 gaps=[*BY_REGISTER,('battery_leakage_uA','see battery_standby_uA: the sheet has no separate row for the leakage between BAT and VBUS'),('current_limit_A','the sheet gives no peak limit of the converter switches')])
RVA = dict(pkg=None,pkgname='VQFN-16 (RVA)',body=[3.5,3.5,1],lands=quad(16,3.5,.5,.8,.28,2.14))
PACKAGE['RGR'] = ('RGR0020A','VQFN-20 (RGR0020A)',[3.5,3.5,1],quad(20,3.3,.5,.6,.24,2.05),'0.6 0.24 3.3 0.5 2.05')
BY_DIVIDER = [('recharge_drop_V','printed at the feedback pin, see recharge_drop_fb_V; the battery side follows the divider'),
              ('vprecharge_V','printed at the feedback pin, see vprecharge_fb_V; the battery side follows the divider'),
              ('rds_on_mohm','a switching charger with external transistors'),('tj_reg_C','the sheet has no regulation of the junction temperature, only a shutdown'),
              ('icharge_vs_tj','the sheet has no regulation of the junction temperature')]
F['bq24650'] = fam(family='BQ24650',cls='charger',
 parts={'BQ24650RVAR':dict(RVA,landsloc='p. 38 land pattern RVA',pins='VCC MPPSET STAT1 TS STAT2 VREF TERM_EN VFB SRN SRP GND REGN LODRV PH HIDRV BTST EP',rows='')},
 summary='5-28 V input step-down battery charge controller for solar panels, constant input voltage regulation, 2.1-26 V battery set by a divider, 600 kHz, external N-channel transistors, charge current by a sense resistor',
 rows='''vin_V|6|5//28|1|VCC operating range
vin_abs_max_V|5|-0.3//33|1|VCC
sw_abs_max_V|5|-2//36|1|PH
vreg_V|3|2.1//26|1|battery voltage, by the divider at VFB|text
reference_V|6|/2.1/|1|VFB regulation; accuracy 0.5 % at TJ 0 to 85 C, 0.7 % at -40 to 125 C
input_regulation_V|7|/1.2/|1|MPPSET pin, the panel voltage follows its divider; accuracy 0.6 %
charge_sense_mV|6|/40/|1|SRP to SRN at the fast charge current; accuracy 3 %
precharge_sense_mV|6|/4/|1|SRP to SRN; accuracy 25 %
prog_gain_V|6|/40/|0.001|fast charge current times the sense resistor RSR
icharge_max_A|3|//10|1|maximum battery charging current, device comparison table|text
iprecharge_ratio|14|/1/|0.1|1/10 of the fast charge current|text
iterm_ratio|14|/1/|0.1|1/10 of the fast charge current|text
vprecharge_fb_V|7|1.54/1.55/1.56|1|VFB pin, precharge to fast charge
recharge_drop_fb_V|7|35/50/65|0.001|VFB pin, below the regulated 2.1 V
uvlo_rising_V|7|3.65/3.85/4|1|VCC rising
charge_enable_vcc_V|7|/4.35/|1|VCC rising, resume charge
vin_ovp_V|7|31/32/33|1|VCC rising
quiescent_uA|6|/2/3|1000|into VCC, charge done
quiescent_charging_uA|6|/25/|1000|into VCC, charging, total gate charge 10 nC
battery_leakage_uA|6|//15|1|out of the battery, VCC below it
clock_kHz|9|510/600/690|1|
ramp_vin_ratio|9|/7/|0.01|PWM ramp height over VCC, printed as 7 %|text
drv_high_pull_up_ohm|9|/3.3/6|1|HIDRV
drv_high_pull_down_ohm|9|/1/1.4|1|HIDRV
drv_low_pull_up_ohm|9|/4.1/7|1|LODRV
drv_low_pull_down_ohm|9|/1/1.4|1|LODRV
dead_time_ns|9|/30/|1|no load at the drivers
regn_V|8|5.7/6.0/6.3|1|VCC above 10 V
tsd_C|8|/145/|1|15 C hysteresis
tj_max_C|6|-40//125|1|recommended operating conditions
'''+theta(6,'43.8 81 16 0.6 15.77 4'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ (510 to 690 kHz); no setting pin','p. 9 PWM switching frequency'),
  charge_current=noset('I_CHARGE = 40 mV/R_SR','p. 14 eq. 3','R_SR 20 mohm: 2 A, as printed'),
  output_setting=noset('V_BAT = 2.1 V*(1 + R2/R1), R2 from VFB to the battery, R1 from VFB to ground','p. 13 eq. 1','R1 100 kohm, R2 499 kohm: 12.58 V (computed)')),
 gaps=BY_DIVIDER)
F['bq24610'] = fam(family='BQ24610 and BQ24617',cls='charger',
 parts={f'{n}RGER':dict(pkg='RGE',m=m,pins='ACN ACP ACDRV CE STAT1 TS TTC PG STAT2 VREF ISET1 VFB SRN SRP ISET2 ACSET GND REGN LODRV PH HIDRV BTST BATDRV VCC EP',rows=r)
  for n,m,r in (('BQ24610','5-28 V input','vin_V|7|5//28|1|VCC operating range\nvin_ovp_V|9|31.04/32/32.96|1|VCC rising\nvreg_V|3|2.1//26|1|battery voltage, by the divider at VFB|text'),
   ('BQ24617','5-24 V input','vin_V|7|5//24|1|VCC operating range\nvin_ovp_V|9|25.22/26/26.78|1|VCC rising\nvreg_V|3|2.1//22|1|battery voltage, by the divider at VFB|text'))},
 summary='{m} step-down battery charge controller with power path selection and input current limit, 1 to 6 lithium cells, 600 kHz, external N-channel transistors, charge current by a sense resistor and a control voltage',
 rows='''vin_abs_max_V|5|-0.3//33|1|VCC
sw_abs_max_V|5|-2//36|1|PH
reference_V|7|/2.1/|1|VFB regulation; accuracy 0.5 % at TJ 0 to 85 C, 0.7 % at -40 to 125 C
charge_sense_mV|7|//100|1|SRP to SRN, fast charge; accuracy 3 % at 40 mV
icharge_max_A|3|//10|1|maximum battery charging current, device comparison table|text
kiset_A_V|7|/5/|1|charge current per volt at ISET1, sense resistor 10 mohm
kiset_pre_A_V|7|/1/|1|precharge and termination current per volt at ISET2, sense resistor 10 mohm
iset_max_V|7|//2|1|ISET1, ISET2 and ACSET range
vprecharge_fb_V|8|1.534/1.55/1.566|1|VFB pin, rising, precharge to fast charge
recharge_drop_fb_V|8|35/50/65|0.001|VFB pin, below the regulated 2.1 V
uvlo_rising_V|8|3.65/3.85/4|1|VCC rising
charge_enable_vcc_V|8|/4.35/4.5|1|VCC rising, resume charge
quiescent_uA|7|/2/5|1000|into VCC, ACP and ACN, charge done
battery_leakage_uA|7|//15|1|out of the battery, VCC below it
clock_kHz|11|510/600/690|1|
ramp_vin_ratio|11|/7/|0.01|PWM ramp height over VCC, printed as 7 %|text
drv_high_pull_up_ohm|11|/3.3/6|1|HIDRV
drv_high_pull_down_ohm|11|/1/1.3|1|HIDRV
drv_low_pull_up_ohm|11|/4.1/7|1|LODRV
drv_low_pull_down_ohm|11|/1/1.4|1|LODRV
dead_time_ns|11|/30/|1|no load at the drivers
regn_V|10|5.7/6/6.3|1|VCC above 10 V
tsd_C|9|/145/|1|15 C hysteresis
tj_max_C|6|0//125|1|recommended operating conditions
'''+theta(6,'43 54.3 20 0.6 19 4'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ (510 to 690 kHz); no setting pin','p. 11 PWM switching frequency'),
  charge_current=noset('I_CHARGE = V_ISET1/(20*R_SR), V_ISET1 0 to 2 V','p. 17 eq. 2','V_ISET1 2 V, R_SR 10 mohm: 10 A, as printed'),
  precharge_current=noset('I_PRECHARGE = V_ISET2/(100*R_SR); the termination current follows the same pin','p. 17 eq. 4, p. 7 K_TERM','V_ISET2 1 V, R_SR 10 mohm: 1 A, as K_ISET2'),
  input_current=noset('I_DPM = V_ACSET/(20*R_AC)','p. 17 eq. 3','V_ACSET 2 V, R_AC 10 mohm: 10 A, as K_ACSET'),
  output_setting=noset('V_BAT = 2.1 V*(1 + R2/R1), R2 from VFB to the battery, R1 from VFB to ground','p. 17 eq. 1','R1 100 kohm, R2 500 kohm: 12.6 V (computed)')),
 gaps=[('prog_gain_V','the current follows a control voltage and the sense resistor, see kiset_A_V and the equation'),('iprecharge_ratio','set apart from the fast charge current at ISET2, see kiset_pre_A_V'),
  ('iterm_ratio','set apart from the fast charge current at ISET2, see kiset_pre_A_V'),*BY_DIVIDER])
HARVEST = [('prog_gain_V','the charge current is not programmed: it follows the power of the source'),('icharge_max_A','not stated: the current follows the power of the source, see current_limit_A'),
           ('iprecharge_ratio','no precharge phase'),('vprecharge_V','no precharge phase'),('iterm_ratio','no termination by current: the converter stops at the overvoltage threshold'),
           ('rds_on_mohm','a switching charger: see switch_high_side_mohm, switch_low_side_mohm and rds_on_bat_mohm'),('tj_reg_C','no regulation of the junction temperature, only a shutdown'),
           ('icharge_vs_tj','no regulation of the junction temperature'),('uvlo_rising_V','no input lockout stated; vin_cold_start_V is what starts it from empty')]
def over(loc,vbias,r1,r2,text):
    return noset(f'highest battery voltage V_BAT_OV = 1.5*{vbias} V*(1 + ROV2/ROV1), ROV2 from VRDIV to VBAT_OV, ROV1 from VBAT_OV to ground',loc,f'ROV1 {r1} Mohm, ROV2 {r2} Mohm: {text}')
F['bq25504'] = fam(family='BQ25504',cls='charger',pad='VSS',
 parts={'BQ25504RGTR':dict(pkg='RGT',pins='VSS VIN_DC VOC_SAMP VREF_SAMP OT_PROG VBAT_OV VRDIV VBAT_UV OK_HYST OK_PROG VBAT_OK AVSS VSS VBAT VSTOR LBST EP',rows='')},
 summary='0.13-3 V input energy-harvesting step-up charger with maximum power point tracking, 600 mV cold start, 330 nA quiescent current, 2.5-5.25 V battery, thresholds set by dividers',
 rows='''vin_V|6|0.13//3|1|recommended operating conditions, after the cold start
vin_abs_max_V|6|-0.3//5.5|1|VIN_DC
vin_cold_start_V|7|/600/700|0.001|VSTOR empty, TA 0 to 85 C
vreg_V|7|2.5//5.25|1|overvoltage threshold, battery rising, by a divider; accuracy 5 % with 0.1 % resistors
recharge_drop_V|7|18/35/89|0.001|hysteresis of the overvoltage threshold
vbat_uv_hysteresis_mV|7|40/80/125|1|undervoltage threshold
bias_V|8|1.21/1.25/1.27|1|VBIAS, reference of the thresholds
current_limit_A|7|/200/300|0.001|VIN 0.5 to 3 V, VSTOR 4.2 V|type:peak input current
switch_low_side_mohm|7|//2|1000|VBAT 4.2 V
switch_high_side_mohm|7|//5|1000|rectifier, VBAT 4.2 V
rds_on_bat_mohm|7|//2|1000|VBAT to VSTOR, VBAT 4.2 V, 50 mA
clock_kHz|7|//1|1000|step-up converter mode; pulse frequency modulation
quiescent_uA|7|/330/750|0.001|into VSTOR, no input, undervoltage; 570 typ, 1400 max in overvoltage
battery_leakage_uA|7|/1/5|0.001|VBAT 2.1 V, 25 C; 80 max at -40 to 65 C
tsd_C|8|/120/|1|OT_PROG high; 65 C with OT_PROG low
tj_max_C|6|-40//105|1|recommended operating conditions
tj_abs_max_C|6|-40//125|1|operating junction temperature
inductor_uH|6|19.8/22/24.2|1|recommended operating conditions
'''+theta(7,'48.5 63.9 22 1.8 22 6.5'),
 equations=dict(clock_setting=fixed('Fixed: up to 1 MHz typ, pulse frequency modulation; no setting pin','p. 7 boost converter mode switching frequency'),
  charge_current=noset('Not programmed: the charger holds the input at the sampled fraction of its open-circuit voltage, and the battery takes what the source gives','p. 7 and p. 12','no formula, so no number to compute'),
  output_setting=over('p. 13 VBAT_OV',1.25,5.62,4.22,'3.28 V, as printed on p. 25')),
 gaps=HARVEST)
_harvest20 = '''vin_abs_max_V|@A|-0.3//5.5|1|VIN_DC
vin_V|@A|0.1//5.1|1|recommended operating conditions, after the cold start
vin_cold_start_V|@E|/600/700|0.001|VSTOR empty, TA 0 to 85 C
current_limit_A|@E|/230/285|0.001|VIN 0.5 to 4 V, VSTOR 4.2 V|type:peak
rds_on_bat_mohm|@E|/0.95/1.50|1000|battery to VSTOR, 4.2 V
switch_low_side_mohm|7|/0.70/0.90|1000|battery at 4.2 V
switch_high_side_mohm|7|/2.30/3.00|1000|rectifier, battery at 4.2 V
tsd_C|7|/125/|1|junction temperature when charging is discontinued
vreg_V|@B|2.2//5.5|1|overvoltage threshold, battery rising, by a divider; accuracy 2 % with 0.1 % resistors
vbat_uv_V|@B|1.91/1.95/2|1|battery falling, internal
bias_V|8|1.205/1.21/1.217|1|VBIAS, reference of the thresholds
tj_max_C|@A|-40//105|1|recommended operating conditions
tj_abs_max_C|@A|-40//125|1|operating junction temperature
'''
F['bq25570'] = fam(family='bq25570',cls='charger',pad='VSS',
 parts={'BQ25570RGRR':dict(pkg='RGR',pins='VSS VIN_DC VOC_SAMP VREF_SAMP EN VOUT_EN VBAT_OV VRDIV NC OK_HYST OK_PROG VOUT_SET VBAT_OK VOUT VSS LBUCK NC VBAT VSTOR LBOOST EP',rows='')},
 summary='0.1-5.1 V input energy-harvesting step-up charger with maximum power point tracking and a 93 mA step-down converter behind it, 600 mV cold start, 488 nA quiescent current, 2.2-5.5 V battery, thresholds and output set by dividers',
 rows=_harvest20.replace('@A','5').replace('@E','6').replace('@B','7')+'''recharge_drop_V|7|/24/55|0.001|hysteresis of the overvoltage threshold at 5.25 V
clock_kHz|7|/1/|1000|charger, the highest frequency; pulse frequency modulation
quiescent_uA|6|/488/700|0.001|both converters enabled, no input, VSTOR 2.1 V, 25 C
battery_leakage_uA|6|/1/5|0.001|ship mode, VBAT 2.1 V, 25 C; 30 max at -40 to 85 C
buck_vout_V|8|1.3///|1|up to VSTOR - 0.2 V, by a divider at VOUT_SET
buck_iout_max_A|8|93/110/|0.001|VSTOR 3.3 V, VOUT 1.8 V
buck_current_limit_A|8|160/185/205|0.001|VSTOR 2.4 to 5.5 V|type:peak
buck_switch_low_side_mohm|7|/0.80/1.00|1000|battery at 4.2 V
buck_switch_high_side_mohm|7|/1.60/2.00|1000|battery at 4.2 V
clock_buck_kHz|7|/500/|1|the highest frequency; pulse frequency modulation
inductor_uH|5|/22/|1|LBOOST; 10 uH typ, 4.7 min at LBUCK
'''+theta(6,'34.6 49.0 12.5 0.5 12.6 1.0'),
 equations=dict(clock_setting=fixed('Fixed: up to 1 MHz (charger) and 500 kHz (step-down converter), pulse frequency modulation; no setting pin','p. 7 maximum switching frequencies'),
  charge_current=noset('Not programmed: the charger holds the input at the sampled fraction of its open-circuit voltage, and the battery takes what the source gives','p. 7 and p. 8','no formula, so no number to compute'),
  output_setting=over('p. 15 VBAT_OV',1.21,5.62,7.32,'4.18 V, as printed on p. 25'),
  buck_output_setting=noset('V_OUT = 1.21 V*(ROUT1 + ROUT2)/ROUT1','p. 16 VOUT','ROUT1 8.66 Mohm, ROUT2 4.22 Mohm: 1.80 V (computed)')),
 gaps=HARVEST)
F['bq25505'] = fam(family='bq25505',cls='charger',pad='VSS',
 parts={'BQ25505RGRR':dict(pkg='RGR',pins='VSS VIN_DC VOC_SAMP VREF_SAMP EN NC VBAT_OV VRDIV VB_SEC_ON VB_PRI_ON OK_HYST OK_PROG VBAT_OK VBAT_PRI VSS NC NC VBAT_SEC VSTOR LBOOST EP',rows='')},
 summary='0.1-5.1 V input energy-harvesting step-up charger with maximum power point tracking and gate outputs that switch between a secondary and a primary battery, 600 mV cold start, 325 nA quiescent current, 2.2-5.5 V battery, thresholds set by dividers',
 rows=_harvest20.replace('@A','6').replace('@E','7').replace('@B','8')+'''recharge_drop_V|8|/24/45|0.001|hysteresis of the overvoltage threshold at 5.25 V
clock_kHz|7|/1.0/|1000|the highest frequency; pulse frequency modulation
quiescent_uA|7|/325/400|0.001|enabled, no input, VSTOR 2.1 V, 25 C; 700 max at -40 to 85 C
battery_leakage_uA|7|/1/5|0.001|ship mode, both batteries at 2.1 V, 25 C; 20 max at -40 to 85 C
inductor_uH|6|22//|1|recommended operating conditions
'''+theta(7,'34.6 49.0 12.5 0.5 12.6 1.0'),
 equations=dict(clock_setting=fixed('Fixed: up to 1 MHz typ, pulse frequency modulation; no setting pin','p. 7 maximum charger switching frequency'),
  charge_current=noset('Not programmed: the charger holds the input at the sampled fraction of its open-circuit voltage, and the battery takes what the source gives','p. 7 and p. 8','no formula, so no number to compute'),
  output_setting=over('p. 13 VBAT_OV',1.21,5.62,7.32,'4.18 V, as printed on p. 22')),
 gaps=HARVEST)
NO_CURVE = ('icharge_vs_tj','no curve of charge current over junction temperature was digitised; tj_reg_C has the regulated temperature')
BUCK_RDS = ('rds_on_mohm','a switching charger without a linear pass element: see the switch_ and rds_on_bat_ values')
F['bq25606'] = fam(family='BQ25606',cls='charger',
 parts={'BQ25606RGER':dict(pkg='RGEH',pins='VAC NC D+ D- STAT OTG PG ILIM CE ICHG TS VSET BAT BAT SYS SYS GND GND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='3.9-13.5 V input, 3 A stand-alone switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, boost out of the battery, charge current, input current and 4.2/4.35/4.4 V set by resistors',
 rows='''vin_V|9|3.9//13.5|1|VBUS operating range
vin_abs_max_V|8|-2//22|1|VAC and VBUS, converter not switching
sw_abs_max_V|8|-2//16|1|SW
uvlo_rising_V|9|3.36/3.65/3.97|1|VAC rising, input present and REGN on
iin_max_A|8|//3.25|1|recommended operating conditions
vreg_V|10|4.187/4.208/4.229|1|VSET open (above 50 kohm), TJ -40 to 85 C
vreg_vset_low_V|10|4.330/4.352/4.374|1|VSET below 500 ohm
vreg_vset_10k_V|10|4.378/4.4/4.422|1|VSET 10 kohm
icharge_max_A|8|//3.0|1|recommended operating conditions
prog_gain_V|10|639/677/715|1|charge current times RICHG, 372 and 562 ohm
icharge_1k1_A|10|516/615/715|0.001|RICHG 1100 ohm
icharge_562R_A|10|1.14/1.218/1.28|1|RICHG 562 ohm
icharge_372R_A|10|1.715/1.813/1.89|1|RICHG 372 ohm
iprecharge_ratio|11|4.1//5.4|0.01|of the charge current, RICHG 372 ohm; 5 % nominal
iterm_ratio|11|3.0//7.0|0.01|of the charge current, RICHG 372 ohm
vprecharge_V|10|3.0/3.1/3.24|1|precharge to fast charge
recharge_drop_V|11|87/121/156|0.001|below the regulated voltage
quiescent_uA|9|/1.5/3|1000|into VBUS at 12 V, converter not switching
battery_leakage_uA|9|//5|1|VBUS below the lockout, VBAT 4.5 V, between BAT and VBUS, TJ below 85 C
battery_standby_uA|9|/58/85|1|no VBUS, VBAT 4.5 V, TJ below 85 C
rds_on_in_mohm|10|/45/|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|10|/62/|1|PMID to SW, VREGN 5 V
switch_low_side_mohm|10|/70/|1|SW to GND, VREGN 5 V
rds_on_bat_mohm|10|/19.5/30|1|BAT to SYS, VBAT 4.2 V, TJ -40 to 125 C
ilim_gain_V|11|459/478/500|1|input current limit times RILIM
current_limit_A|12|5.2//8.0|1|high-side switch, cycle by cycle|type:peak
clock_kHz|12|1320/1500/1680|1|buck mode; boost mode 1412 typ
vin_ovp_V|9|13.5/14.28/14.91|1|VAC rising
tj_reg_C|12|/110/|1|junction temperature regulation
tsd_C|12|/160/|1|
tj_max_C|9|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
tj_abs_max_C|8|-40//150|1|operating junction temperature
'''+theta(9,'31.9 27 9.2 0.4 9.2 2.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 12 PWM switching frequency'),
  charge_current=noset('I_CHG = K_ICHG/R_ICHG, K_ICHG = 677 A*ohm; input current limit 478 A*ohm/R_ILIM','p. 10 K_ICHG, p. 11 K_ILIM','R_ICHG 562 ohm: 1.205 A (computed), 1.14 to 1.28 A in the table')),
 gaps=[BUCK_RDS,NO_CURVE])
F['bq25616'] = fam(family='BQ25616 and BQ25616J',cls='charger',
 parts={f'BQ25616{v}RTWR':dict(RTW,landsloc='p. 49 land pattern RTW',m=m,pins='VAC ACDRV D+ D- STAT OTG PG ILIM CE ICHG TS VSET BAT BAT SYS SYS GND GND SW SW BTST REGN PMID VBUS EP',rows='')
  for v,m in (('','hot/cold thermistor limits'),('J','thermistor profile of four temperatures (JEITA)'))},
 summary='4-13.5 V input, 3 A stand-alone switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, gate drive for an input switch, boost out of the battery, charge current, input current and 4.1/4.2/4.35 V set by resistors, {m}',
 rows='''vin_V|8|4//13.5|1|VBUS operating range
vin_abs_max_V|7|-2//22|1|VBUS, converter not switching; VAC -2 to 30 V
sw_abs_max_V|7|-0.3//16|1|SW
uvlo_rising_V|8|/3.3/3.7|1|VBUS rising, for active bias, no battery
iin_max_A|7|//3.2|1|recommended operating conditions
vreg_V|9|4.1832/4.2/4.2168|1|VSET open (above 50 kohm), TJ 0 to 85 C
vreg_vset_low_V|9|4.3326/4.35/4.3674|1|VSET below 500 ohm
vreg_vset_10k_V|9|4.0836/4.1/4.1164|1|VSET 10 kohm
icharge_max_A|7|//3|1|recommended operating conditions
prog_gain_V|9|639/677/715|1|charge current times RICHG
icharge_1k1_A|9|0.516/0.615/0.715|1|RICHG 1100 ohm
icharge_562R_A|9|1.14/1.205/1.28|1|RICHG 562 ohm
icharge_372R_A|9|1.715/1.82/1.89|1|RICHG 372 ohm
iprecharge_ratio|9|/5/|0.01|of the charge current
iterm_ratio|9|/5/|0.01|of the charge current
vprecharge_V|9|3/3.12/3.24|1|precharge to fast charge
recharge_drop_V|9|90/100/150|0.001|below the regulated voltage
quiescent_uA|8|/2.3/|1000|into VBUS at 5 V, converter switching, charge disabled, no load
battery_standby_uA|8|/9.5/15|1|VBAT 4.5 V, battery switch on, TJ below 85 C
rds_on_in_mohm|8|/45/|1|blocking switch, VBUS to PMID
switch_high_side_mohm|9|/62/|1|
switch_low_side_mohm|9|/71/|1|
rds_on_bat_mohm|10|/19.5/30|1|TJ -40 to 125 C
ilim_gain_V|10|459/478/500|1|input current limit times RILIM
current_limit_A|12|5.2//8.0|1|high-side switch, cycle by cycle|type:peak
clock_kHz|12|1.32/1.5/1.68|1000|
vin_ovp_V|8|13.5/14.2/14.85|1|VAC rising
tj_reg_C|11|/110/|1|junction temperature regulation
tsd_C|11|/150/|1|recovers at 130 C
tj_max_C|8|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
tj_abs_max_C|7|-40//150|1|junction temperature
'''+theta(7,'31.9 27 9.2 0.4 9.2 -')+'\n'+theta(8,'- - - - - 2.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 12 PWM switching frequency'),
  charge_current=noset('I_CHG = K_ICHG/R_ICHG, K_ICHG = 677 A*ohm; input current limit 478 A*ohm/R_ILIM','p. 9 K_ICHG, p. 10 K_ILIM','R_ICHG 562 ohm: 1.205 A, as printed')),
 gaps=[BUCK_RDS,NO_CURVE,('battery_leakage_uA','see battery_standby_uA: the sheet has no separate row for the leakage between BAT and VBUS')])
F['bq25628e'] = fam(family='BQ25628E',cls='charger',nolands='drawn on p. 75 (RYK0018A, corner lands in L shape); not transcribed for this record',
 parts={'BQ25628ERYKR':dict(pkg=None,pkgname='WQFN-HR-18 (RYK0018A)',body=[3,2.5,.8],landsloc='p. 5 pin functions',pins='BTST REGN PG ILIM TS_BIAS TS QON BAT SYS STAT INT SDA SCL CE GND SW PMID VBUS',rows='')},
 summary='3.9-18 V input, 2 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 1.5 uA battery quiescent current, set over I2C',
 rows='''vin_V|8|3.9//18|1|VBUS operating range
vin_abs_max_V|7|-2//26|1|VBUS, converter not switching
sw_abs_max_V|7|//21|1|SW; -2 V for 50 ns
uvlo_rising_V|8|3.2/3.35/3.5|1|VBUS rising, for active I2C, no battery
iin_max_A|7|//3.2|1|recommended operating conditions
vreg_V|9|3.50//4.80|1|register range in 10 mV steps; accuracy 0.4 % at TJ -10 to 85 C
icharge_max_A|7|//2|1|recommended operating conditions; register range 0.04 to 2 A in 40 mA steps
iprecharge_A|9|10//310|0.001|register range in 10 mA steps
iterm_A|10|5//310|0.001|register range in 5 mA steps
vprecharge_V|10|2.9/3.0/3.1|1|precharge to fast charge
recharge_drop_V|10|/100/|0.001|below the regulated voltage, VRECHG = 0; 200 mV with 1
quiescent_uA|8|/450/|1|into VBUS at 5 V, converter switching, charge disabled, no load
battery_standby_uA|8|/1.5/3|1|VBAT 4 V, no VBUS, battery switch on
battery_shutdown_uA|8|/0.1/0.2|1|VBAT 4 V, no VBUS, shutdown mode
rds_on_bat_mohm|10|/15/25|1|SYS to BAT
ilim_gain_V|11|2250/2500/2750|1|input current limit times RILIM, 1.6 A
tj_reg_C|11|/120/|1|TREG = 1, junction temperature regulation; 60 C with 0
tsd_C|11|/140/|1|
clock_kHz|13|1.35/1.5/1.65|1000|
rds_on_in_mohm|13|/26/34|1|VBUS to PMID, TJ -40 to 85 C
switch_high_side_mohm|13|/55/78|1|PMID to SW, TJ -40 to 85 C
switch_low_side_mohm|13|/60/90|1|SW to PGND, TJ -40 to 85 C
tj_max_C|7|-40//125|1|recommended operating conditions
inductor_uH|7|0.68//2.2|1|recommended operating conditions
'''+theta(8,'60.1 42.1 13.0 1.3 12.8 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 13 PWM switching frequency'),
  charge_current=noset('I_CHG set in 40 mA steps in a register (I2C), 0.04 to 2 A; input current limit 2500 A*ohm/R_ILIM at most','p. 9 charge current regulation, p. 11 K_ILIM','R_ILIM 1.5 kohm: 1.67 A (computed)')),
 gaps=[*BY_REGISTER,('battery_leakage_uA','see battery_standby_uA and battery_shutdown_uA'),('current_limit_A','the sheet gives no peak limit of the converter switches')])

# --- linear battery chargers (class `charger`, no converter)
NO_CLOCK = noset('No clock: a linear charger','-','-')
YBG8 = [[f'{"ABCD"[r]}{c+1}',-.2+.4*c,-.6+.4*r,.23,.23] for r in range(4) for c in range(2)]
PACKAGE['DGQ10'] = ('DGQ0010D','HVSSOP-10 (DGQ0010D)',[3,3,1.1],dual(10,4.4,.5,1.45,.3,pad=[1.83,1.89]),'1.45 0.3 4.4 0.5 1.83 1.89')
PACKAGE['YFP6'] = ('YFP0006','DSBGA-6 (YFP0006)',[1.58,.88,.5],[[f'{"ABC"[r]}{c+1}',-.2+.4*c,-.4+.4*r,.23,.23] for r in range(3) for c in range(2)],'0.4 0.23')
base.DRAWN['DQC0010A']['bq24210'] = 30
F['bq24210'] = fam(family='bq24210',cls='charger',linear=True,pad='VSS',
 parts={'BQ24210DQCR':dict(pkg='DQC',pins='VBUS ISET VSS VTSB TS PG EN CHG VDPM BAT EP',rows='')},
 summary='800 mA linear charger for one lithium cell from a solar panel or a weak source, 4.2 V, input voltage regulation that follows the battery or a resistor, load mode from battery to input, 20 V input rating',
 rows='''vin_V|4|3.5//18|1|recommended VBUS range; charging stops above vin_ovp_V
vin_abs_max_V|4|-0.3//20|1|VBUS
vin_ovp_V|5|7.3/7.5/7.7|1|VBUS rising
uvlo_rising_V|5|3.15/3.3/3.45|1|VBUS rising
vreg_V|6|4.16/4.20/4.23|1|25 mA, normal temperature
icharge_max_A|4|//0.8|1|recommended operating conditions
prog_gain_V|6|373/390/407|1|charge current times RISET, 250 to 800 mA
vprecharge_V|6|2.4/2.5/2.6|1|precharge to fast charge
iprecharge_ratio|6|18/20/22|0.01|of the charge current, 250 mA and above
iterm_ratio|6|8/10/12|0.01|of the charge current, 250 mA and above
recharge_drop_V|6|0.070/0.095/0.120|1|below the regulated voltage, normal temperature
quiescent_uA|6|/0.8/1.2|1000|into VBUS at 6 V, charge complete
battery_leakage_uA|6|//5|1|EN high, VBUS 0 V, BAT 4.2 V
vin_dpm_low_V|5|3.55/3.65/3.75|1|input voltage regulation, RVDPM 1 kohm
vin_dpm_high_V|5|4.8/5/5.1|1|input voltage regulation, RVDPM 10 kohm
tj_reg_C|7|/125/|1|temperature regulation limit
tsd_C|7|/155/|1|
tj_max_C|4|0//125|1|recommended operating conditions
'''+theta(5,'60.7 53.1 22.2 0.8 22.1 4.7'),
 literal=dict(rds_on_mohm=dict(typ=500,max=800,cond='250 mV typ, 400 max dropout at 0.5 A',src='ds',loc='p. 6 drop-out',method='computed')),
 equations=dict(clock_setting=NO_CLOCK,
  charge_current=noset('I_OUT = K_ISET/R_ISET, K_ISET = 390 A*ohm above 250 mA','p. 6 fast charge current factor','R_ISET 487 ohm: 0.8 A (computed)'),
  input_voltage_regulation=noset('V_BUS_DPM = 3.5 V + 0.15 V/kohm*R_VDPM, 1 to 10 kohm; pin open: it follows the battery','p. 5 VBUS_DPM','R_VDPM 10 kohm: 5 V, as in the table')),
 gaps=[NO_CURVE,('rprog_kohm','the sheet prints two ranges: 675 ohm to 10.8 kohm on p. 4 and 469 ohm to 7.5 kohm on p. 6')])
RGY24 = dict(pkg=None,pkgname='VQFN-24 (RGY)',body=[5.5,3.5,1])
def cells(n,pin14,rows,m): return {f'{n}RGYR':dict(RGY24,m=m,pins=f'SW PVCC PVCC AVCC ACN ACP CMSRC ACDRV STAT TS TTC VREF ISET {pin14} SRN SRP ACSET OVPSET BATDRV REGN BTST PGND PGND SW EP',rows=rows)}
_cell = 'vreg_V|{v}|/4.2/|1|per cell, one to three cells by the CELL pin; accuracy 0.5 % at TJ 0 to 85 C\nvprecharge_V|{p}|2.87/2.9/2.93|1|per cell, precharge to fast charge\nrecharge_drop_V|{p}|70/100/130|0.001|per cell, below the regulated voltage'
def buck1600(p0,p1,p2,p3,p4,iout,hs,ls,lim,gain,rac,leak,ovp,uvp):
    return f'''vin_V|{p1}|4.5//17|1|AVCC operating range during charging
vin_abs_max_V|{p0}|-0.3//20|1|PVCC; AVCC, ACP and ACN -0.3 to 30 V
sw_abs_max_V|{p0}|-2//20|1|SW
vout_V|{p0}|//13.5|1|recommended operating conditions
icharge_max_A|{p0}|0.6//{iout}|1|recommended operating conditions, sense resistor 10 mohm
kiset_A_V|{p1}|/5/|1|charge current per volt at ISET, sense resistor 10 mohm
kacset_A_V|{p1}|/{gain}/|1|input current per volt at ACSET, sense resistor {rac} mohm
iprecharge_ratio|{p1}|/10/|0.01|of the charge current
iterm_ratio|{p2}|/10/|0.01|of the charge current
uvlo_rising_V|{p2}|3.4/3.6/3.8|1|AVCC rising
quiescent_uA|{p1}|/2.5/5|1000|into AVCC, ACP and ACN, charge enabled, not switching
battery_leakage_uA|{p1}|//{leak}|1|out of the battery, AVCC below it, TJ 0 to 85 C
ovp_pin_V|{p3}|{ovp}|1|OVPSET rising
uvp_pin_V|{p3}|{uvp}|1|OVPSET falling
tj_reg_C|{p3}|/120/|1|junction temperature regulation
tsd_C|{p3}|/150/|1|
current_limit_A|{p3}|{lim}|1|high-side switch|type:peak
clock_kHz|{p4}|1360/1600/1840|1|
switch_high_side_mohm|{p4}|{hs}|1|BTST above SW by 4.5 V
switch_low_side_mohm|{p4}|{ls}|1|
regn_V|{p4-(p4==12)}|5.7/6/6.3|1|AVCC above 10 V
tj_max_C|{p1}|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
tj_abs_max_C|{p0}|-40//155|1|junction temperature
theta_ja_K_W|{p0}|/35.7/|1|board not stated in the sheet
psi_jt_K_W|{p0}|/0.4/|1|board not stated in the sheet
psi_jb_K_W|{p0}|/31.2/|1|board not stated in the sheet'''
BY_ISET = [('prog_gain_V','the current follows a control voltage and the sense resistor, see kiset_A_V and the equation'),BUCK_RDS,NO_CURVE]
def iset1600(loc,ck,rac): return dict(clock_setting=fixed('Fixed internal oscillator, 1.6 MHz typ; no setting pin',ck),charge_current=noset('I_CHARGE = V_ISET/(20*R_SR), V_ISET above 0.12 V; below 0.04 V the charger is off',loc,'V_ISET 0.5 V, R_SR 10 mohm: 2.5 A, as K_ISET'),
    input_current=noset('I_DPM = V_ACSET/(20*R_AC)',loc,rac))
F['bq24133'] = fam(family='BQ24133',cls='charger',pad='AGND',nolands='the sheet has no drawing of the RGY land pattern',
 parts=cells('BQ24133','CELL',_cell.format(v=8,p=9),''),
 summary='4.5-17 V input, 2.5 A stand-alone switching charger for one to three lithium cells, 1.6 MHz, integrated switches, input current limit, gate drives for power path switches',
 rows=buck1600(7,8,9,10,12,'2.5','/80/150','/95/160','6//','2.5',20,15,'1.55/1.6/1.65','0.45/0.5/0.55'),
 equations=iset1600('p. 17 eq. 1, p. 5 ACSET','p. 12 PWM switching frequency','V_ACSET 2 V, R_AC 20 mohm: 5 A, as K_DPM'),gaps=BY_ISET)
F['bq24170'] = fam(family='bq24170 and bq24172',cls='charger',pad='AGND',nolands='the sheet has no drawing of the RGY land pattern',
 parts={**cells('BQ24170','CELL',_cell.format(v=7,p=8),'4.2 V per cell, cell count by a pin'),
  **cells('BQ24172','FB','reference_V|7|/2.1/|1|FB pin, the battery voltage follows its divider; accuracy 0.5 % at TJ 0 to 85 C\nvreg_V|6|//13.5|1|by the divider at FB, highest recommended output voltage\nvprecharge_fb_V|8|1.43/1.45/1.47|1|FB pin, precharge to fast charge\nrecharge_drop_fb_V|8|35/50/65|0.001|FB pin, below the regulated 2.1 V','battery voltage by a divider')},
 summary='4.5-17 V input, 4 A stand-alone switching charger for one to three lithium cells, {m}, 1.6 MHz, integrated switches, input current limit, gate drives for power path switches',
 rows=buck1600(6,7,8,9,10,'4','/25/45','/60/110','8/11.5/','5',10,15,'1.57/1.6/1.63','0.487/0.497/0.507'),
 equations={**iset1600('p. 16 eq. 2, eq. 4','p. 10 PWM switching frequency','V_ACSET 0.8 V, R_AC 10 mohm: 4 A, as K_DPM'),'output_setting':noset('bq24172: V_BAT = 2.1 V*(1 + R2/R1), R2 from FB to the battery, R1 from FB to ground; bq24170: 4.2, 8.4 or 12.6 V by the CELL pin','p. 15 battery voltage regulation','R1 100 kohm, R2 300 kohm: 8.4 V (computed)')},
 gaps=[*BY_ISET,*BY_DIVIDER[:2]])
F['bq24735'] = fam(family='bq24735',cls='charger',
 parts={'BQ24735RGRR':dict(pkg='RGR',pins='ACN ACP CMSRC ACDRV ACOK ACDET IOUT SDA SCL ILIM BATDRV SRN SRP GND LODRV REGN BTST HIDRV PHASE VCC EP',rows='')},
 summary='4.5-24 V input step-down battery charge controller for one to four lithium cells, set over SMBus, turbo boost mode that adds battery power to the adapter, 750 kHz, external N-channel transistors and power path selector',
 rows='''vin_V|5|4.5//24|1|VCC operating range
vin_abs_max_V|4|-0.3//30|1|VCC
sw_abs_max_V|4|-2//30|1|PHASE; -4 V at 2 % duty cycle
vreg_V|5|1.024//19.2|1|register range
charge_sense_mV|5|0//81.28|1|SRP to SRN
input_sense_mV|6|0//80.64|1|ACP to ACN
sense_gain_V_V|6|/20/|1|IOUT pin over the sense voltage
regn_V|6|5.5/6/6.5|1|0 to 45 mA
uvlo_rising_V|6|3.5/3.75/4|1|VCC rising
battery_leakage_uA|6|//5|1|VBAT 16.8 V, no adapter, battery switch off, TJ 0 to 85 C
quiescent_uA|7|/1.5/3|1000|into VCC, ACP and ACN, charge enabled, not switching
acok_V|7|2.376/2.4/2.424|1|ACDET rising
vin_ovp_pin_V|7|3.05/3.15/3.25|1|ACDET rising
fault_high_side_mV|7|450/750/1200|1|ACP to PHASE, default
fault_low_side_mV|7|70/135/220|1|PHASE to GND, default
clock_kHz|8|600/750/900|1|default; 885 or 615 typ by ChargeOption bits 10 and 9
vprecharge_V|8|2.4/2.5/2.6|1|SRN falling; below it the charge current is held at 0.5 A with 10 mohm
tsd_C|8|/155/|1|
drv_high_pull_up_ohm|8|/6/10|1|HIDRV
drv_high_pull_down_ohm|8|/0.65/1.3|1|HIDRV
drv_low_pull_up_ohm|9|/7.5/12|1|LODRV
drv_low_pull_down_ohm|9|/0.9/1.4|1|LODRV
dead_time_ns|9|/20/|1|both edges
tj_max_C|5|0//125|1|recommended operating conditions
'''+theta(5,'46.8 56.9 46.6 0.6 15.3 4.4'),
 literal=dict(clock_range_kHz=dict(min=465,max=1100,cond='615 typ to 885 typ over the register settings, with tolerance',src='ds',loc='p. 8 PWM oscillator',method='text')),
 equations=dict(clock_setting=dict(expr='Register: 750 kHz default, 885 kHz with ChargeOption bits [10:9] = 11, 615 kHz with 01',set_by='register',src='ds',loc='p. 8 PWM oscillator',check='default: 600 to 900 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 6 charge current regulation','register 1000h: 4096 mA at 10 mohm')),
 gaps=[('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','no ratio: below the battery threshold the current is held at 0.5 A with 10 mohm'),('iterm_ratio','no termination in the chip: the host stops the charge'),
  ('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),*BY_DIVIDER[2:]])
PACKAGE['RTEK'] = ('RTE0016K','WQFN-16 (RTE0016K)',[3,3,.8],quad(16,2.8,.5,.6,.24,1.66),'0.6 0.24 2.8 0.5 1.66')
PACKAGE['RTEJ'] = ('RTE0016J','WQFN-16 (RTE0016J)',[3,3,.8],quad(16,2.8,.5,.6,.24,1.66),'0.6 0.24 2.8 0.5 1.66')
PACKAGE['YKB16'] = ('YKB0016','DSBGA-16 (YKB0016)',[1.542,1.494,.5],[[f'{"ABCD"[r]}{c+1}',round((c-1.5)*.35,4),round((r-1.5)*.35,4),.2,.2] for r in range(4) for c in range(4)],'0.35 0.2')
PACKAGE['YBH6'] = ('YBH0006-C03','DSBGA-6 (YBH0006)',[1.288,.9,.4],[[f'{"ABC"[r]}{c+1}',-.2+.4*c,-.4+.4*r,.2,.2] for r in range(3) for c in range(2)],'0.4 0.2')
F['tps61372'] = fam(family='TPS61372',
 parts={'TPS61372YKBR':dict(pkg='YKB16',balls=' '.join(f'{b}={n}' for b,n in zip([f'{r}{c}' for r in 'ABCD' for c in '1234'],'FB COMP NC MODE GND GND GND EN SW SW SW BST VOUT VOUT VOUT VIN'.split())),rows='')},
 summary='2.5-5.5 V input synchronous step-up converter with integrated 33/104 mohm switches and load disconnect, output 5 to 16 V, 3.8 A peak current limit, 1.5 MHz, automatic or forced PWM mode by a pin, external compensation',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, EN, COMP, FB, MODE, NC
sw_abs_max_V|4|-0.3//19|1|SW, VOUT
vout_V|4|5//16|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
uvlo_rising_V|5|//2.32|1|TJ -40 to 125 C
uvlo_falling_V|5|//2.1|1|TJ -40 to 125 C
quiescent_uA|5|/74/110|1|into VIN, not switching, TJ -40 to 85 C; into VOUT 10 typ, 26 max
shutdown_uA|5|/0.03/1|1|EN at ground
reference_V|5|0.585/0.594/0.603|1|
switch_low_side_mohm|5|/33/|1|VIN 4 V, VOUT 12 V, TJ 25 C
switch_high_side_mohm|5|/104/|1|high-side switch and disconnect switch, VIN 4 V, VOUT 12 V, TJ 25 C
current_limit_A|5|3.4/3.8/4.3|1|automatic PFM, VIN 3 to 4.5 V, VOUT 5 to 16 V; 3.6 typ in forced PWM|type:peak
clock_kHz|1|/1.5/|1000|moderate to heavy load; the table on p. 6 gives 1.2 to 1.7 MHz without a typ|text
clock_foldback_kHz|6|470/535/600|1|output near the input voltage, VIN 4 V
soft_start_ms|6|/0.9/|1|
ea_gm_uS|6|/175/|1|VIN 4 V, VOUT 12 V, TJ 25 C
ovp_V|6|16.5/17.3/18|1|VOUT rising
on_time_min_ns|6|/75/95|1|VIN 4 V
tsd_C|6|/140/|1|20 C hysteresis
'''+theta(5,'87.1 0.7 24.1 0.4 24.3 -'),
 equations=dict(clock_setting=fixed('No setting pin: 1.5 MHz; 535 kHz typ while VOUT is below 120 % of VIN at start-up','p. 1 and p. 10'),
  output_setting=divider(.594,'p. 13 eq. 1',12,100,'R_UP','R_DOWN')))
F['tps61378-q1'] = fam(family='TPS61378-Q1',
 parts={'TPS61378QWRTERQ1':dict(pkg='RTEK',pins='VIN BST SW SW MODE/SYNC VCC GND GND VO OUT PG ILIM FB COMP EN FREQ EP',rows='')},
 summary='2.3-14 V input synchronous step-up converter with integrated 50/50 mohm switches and a 100 mohm load disconnect switch, output 4 to 18.5 V, adjustable peak current limit to 4.8 A, 200 kHz to 2.2 MHz with spread spectrum, automatic or forced PWM mode, automotive grade',
 rows='''vin_V|5|2.3//14|1|recommended operating conditions
vin_abs_max_V|5|-0.3//16|1|VIN
sw_abs_max_V|5|-0.3//23|1|SW, OUT, VO; -2 to 25 V for 10 ns
vout_V|5|4//18.5|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
uvlo_rising_V|6|/2.2/2.3|1|VIN rising
uvlo_falling_V|6|/2.04/2.2|1|VIN falling
vcc_V|6|/4.8/|1|6 mA, VOUT 9 V
quiescent_uA|6|/25/35|1|into VIN, no load; into OUT 10 typ, 20 max
shutdown_uA|6|/0.6/5|1|VIN 14 V, EN at ground
reference_V|6|0.788/0.800/0.812|1|FB resistance 16 kohm, TJ -40 to 125 C
switch_low_side_mohm|6|/50/|1|VCC 4.85 V
switch_high_side_mohm|6|/50/|1|VCC 4.85 V
switch_disconnect_mohm|7|/100/|1|VCC 4.85 V
current_limit_A|7|4/4.8/5.55|1|RLIM 20 kohm, duty cycle 65 %|type:peak
clock_kHz|7|2050/2200/2400|1|RFREQ 18 kohm; 200 typ with 218 kohm
clock_range_kHz|7|200//2200|1|synchronisation range; p. 13 gives the same range for RFREQ
duty_max_pct|7|78//|1|RFREQ 18 kohm
ea_gm_uS|7|/70/|1|COMP 1 V
ovp_V|6|19.3/20/20.5|1|VIN 3.3 V, VOUT rising
'''+theta(5,'46.2 43.5 18.5 1.1 18.5 -')+'\ntheta_jc_bot_K_W|6|/8.8/|1|JEDEC board',
 equations=dict(clock_setting=dict(expr='f = 41.9/(R_FREQ + 1.05) (MHz, kohm)',src='ds',loc='p. 13 eq. 1',set_by='resistor',check=f'R_FREQ 18 kohm: {41.9/19.05:.2f} MHz (computed), 2.2 MHz in the text and the table'),
  output_setting={**divider(.8,'p. 18 eq. 4',9,100,'R_UP','R_DOWN'),'expr':'V_OUT = 0.8 V*(1 + R_UP/R_DOWN), with at least 14.4 kohm seen from FB; a single resistor from FB to ground picks a fixed output: up to 2.4 kohm 5 V, 3.6 to 4.8 kohm 5.25 V, 7.2 to 9.6 kohm 5.5 V'},
  current_limit=noset('R_LIM = 90.56/I_LIM + 1.184 (kohm, A), R_LIM from ILIM to ground','p. 13 eq. 2',f'4.8 A: {90.56/4.8+1.184:.1f} kohm (computed), 20 kohm in the text')),
 gaps=[NO_ON])
F['tps61391'] = fam(family='TPS61391',
 parts={'TPS61391RTER':dict(pkg='RTEJ',pins='NC NC MON2 MON1 APD MONIN GND SW CAP VIN ISHORT FB EN AVCC AVCC AGND EP',rows='')},
 summary='2.5-5.5 V input step-up converter with integrated 85 V 900 mohm switch, output 20 to 85 V, 1 A peak current limit, 700 kHz, with a two-output current mirror for avalanche photodiode bias',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|all pins but SW, APD, MONIN and CAP
sw_abs_max_V|4|-0.3//85|1|SW, APD, MONIN, CAP
vout_V|4|20//85|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
uvlo_falling_V|5|/2.4/2.5|1|VIN falling
quiescent_uA|5|/110/140|1|into VIN, no switching, TJ -40 to 85 C; into VOUT 340 typ, into AVCC 140 typ
shutdown_uA|5|//1|1|into VIN, EN at ground, TJ -40 to 85 C
reference_V|5|1.182/1.2/1.218|1|TJ -40 to 125 C
switch_low_side_mohm|5|/900/1300|1|VIN 3 to 5.5 V
current_limit_A|5|800/1000/1200|0.001|VIN 3.3 V, VOUT 60 V|type:peak
clock_kHz|5|600/700/800|1|VIN 3.3 V, VOUT 60 V
mirror_mon1_ratio|5|0.76/0.8/0.84|1|APD current 5 to 200 uA
mirror_mon2_ratio|5|0.19/0.2/0.21|1|APD current 100 uA to 2 mA
mirror_drop_V|5|2.2/2.5/2.8|1|APD current 1 mA
tsd_C|5|/150/|1|
'''+theta(4,'52.9 54.4 27.9 2.0 27.8 12.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 700 kHz; no setting pin','p. 5 and p. 8'),
  output_setting={**divider(1.2,'p. 13 eq. 3',60,10,'R_UP','R_DOWN'),'check':'R_UP 487 kohm, R_DOWN 10 kohm: 59.6 V (computed), 60 V in the text'}),
 gaps=[NO_ON])
F['tps55330'] = fam(family='TPS55330',
 parts={'TPS55330RTER':dict(pkg='RTE',pins='SW VIN EN SS SYNC AGND COMP FB FREQ NC PGND PGND PGND NC SW SW EP',rows='')},
 summary='2.9-16 V input step-up, SEPIC or flyback converter with integrated 24 V 60 mohm low-side switch, 5.25 A minimum current limit, 100 kHz to 1.2 MHz, 1.229 V reference, external compensation and soft start',
 rows='''vin_V|4|2.9//16|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN, EN
sw_abs_max_V|4|-0.3//24|1|SW
vout_V|4|//22|1|recommended operating conditions, from VIN up
tj_max_C|4|-40//150|1|recommended operating conditions
uvlo_falling_V|5|/2.5/2.7|1|VIN falling
quiescent_uA|5|/0.5/|1000|not switching, FB at 2 V
shutdown_uA|5|/2.7/10|1|EN at ground
en_threshold_V|5|0.9/1.08/1.30|1|EN rising
reference_V|5|1.204/1.229/1.254|1|over temperature; 1.220 to 1.238 at TA 25 C
ea_gm_uS|5|240/360/440|1|
clock_kHz|5|460/577/740|1|RFREQ 80 kohm
duty_max_pct|5|89/96/|1|FB 1 V, RFREQ 80 kohm
on_time_min_ns|5|/77/|1|RFREQ 80 kohm
switch_low_side_mohm|5|/60/110|1|VIN 5 V; 70 typ, 120 max at 3 V
current_limit_A|5|5.25/6.6/7.75|1|at the largest duty cycle|type:peak
soft_start_uA|5|/6/|1|charging current of the SS capacitor
tsd_C|5|/165/|1|
'''+theta(4,'43.3 38.7 14.5 0.4 14.5 3.5'),
 literal=dict(clock_range_kHz=dict(min=100,max=1200,cond='by the FREQ resistor',src='ds',loc='p. 1 features',method='text')),
 equations=dict(clock_setting=dict(expr='f = 41600*R_FREQ**-0.97 (kHz, kohm)',src='ds',loc='p. 10 eq. 2',set_by='resistor',check=f'R_FREQ 80 kohm: {41600*80**-.97:.0f} kHz (computed), 577 kHz typ in the table on p. 5; 78.7 kohm for 600 kHz on p. 14'),
  output_setting=divider(1.229,'p. 5 reference, p. 10 section 7.3.4',12,10,'R_SH','R_SL')))
def b6102(vout,lim,vin,adj): return dict(pkg='DRC',**({'vout':vout} if vout else {}),pins='EN VOUT FB LBO GND VBAT LBI PS SW PGND EP',out=f'{vout} V output' if vout else 'output 1.8 to 5.5 V',
    rows=f'vin_V|5|0.9//{vin}|1|after start-up\n'+(f'current_limit_A|5|/{lim}/|0.001|VOUT 3.3 V|type:peak' if '/' not in lim else f'current_limit_A|5|{lim}|0.001|VOUT 3.3 V|type:peak')+(f'\nreference_V|5|490/500/510|0.001|\nvout_V|5|1.8//5.5|1|' if adj else f'\noutput_V|3|/{vout}/|1|device comparison table; the electrical table on p. 5 prints a total accuracy of 3 % with line and load regulation'))
F['tps61026'] = fam(family='TPS61020, TPS61028 and TPS61029 (adjustable), TPS61024 (3.0 V), TPS61025 (3.3 V), TPS61026 and TPS61027 (5 V)',pad='PGND',
 parts={'TPS61020DRCR':{**b6102(None,'1200/1500/1800','6.5',True)},'TPS61025DRCR':b6102(3.3,'1200/1500/1800','6.5',False),'TPS61026DRCR':b6102(5,'1500/1800/2100','5.5',False),
  'TPS61027DRCR':b6102(5,'1200/1500/1800','6.5',False),'TPS61028DRCR':b6102(None,'800','6.5',True),'TPS61029DRCR':b6102(None,'1500/1800/2100','5.5',True)},
 summary='0.9 V and up input synchronous step-up converter with integrated 260/290 mohm switches, {out}, 600 kHz, power save mode by a pin, low-battery comparator',
 rows='''vin_abs_max_V|4|-0.3//7|1|every pin named in the table
sw_abs_max_V|4|-0.3//7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating virtual junction
vin_start_V|5|/0.9/1.2|1|start-up into 120 ohm
clock_kHz|5|480/600/720|1|
switch_low_side_mohm|5|/260/|1|VOUT 3.3 V
switch_high_side_mohm|5|/290/|1|VOUT 3.3 V
quiescent_uA|5|/1/3|1|into VBAT at 1.2 V; into VOUT at 3.3 V 25 typ, 45 max
shutdown_uA|5|/0.1/1|1|VBAT 1.2 V, TA 25 C
uvlo_falling_V|5|/0.8/|1|the LBI voltage falling
tsd_C|5|/140/|1|
'''+theta(4,'47.2 67.5 21.6 1.7 21.8 3.6'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ; no setting pin','p. 5 oscillator frequency'),
  output_setting={**divider(.5,'p. 12 eq. 1',3.3,180,'R3','R4'),'expr':'TPS61020, TPS61028, TPS61029: V_OUT = 0.5 V*(1 + R3/R4), R3 from V_OUT to FB, R4 from FB to ground, near 200 kohm; the fixed versions have the divider inside'}),
 gaps=[NO_ON,('reference_V','printed for the adjustable versions only; in a fixed version the divider is inside')])
def b6101(vout,out,lim,isw): return dict(pkg='DGS10',**({'vout':vout} if vout else {}),pins='EN COMP FB GND VOUT VBAT SW ADEN LBI LBO',out=f'{vout} V output' if vout else 'output 1.5 to 3.3 V',
    rows=(f'output_V|5|{out}|1|VIN 0.8 V to VOUT, 0 to 100 mA\ncurrent_limit_A|5|{lim}|1|once started|type:peak' if vout else 'reference_V|5|480/500/520|0.001|\nvout_V|5|1.5//3.3|1|programmable range')+f'\nvin_V|5|0.8//{vout or 3.3}|1|once started; up to VOUT\nswitch_low_side_mohm|5|{isw[0]}|1000|VOUT {isw[2]} V\nswitch_high_side_mohm|5|{isw[1]}|1000|VOUT {isw[2]} V')
_sw33 = ('/0.2/0.37','/0.3/0.45','3.3')
F['tps61016'] = fam(family='TPS61010 (adjustable), TPS61011 (1.5 V), TPS61012 (1.8 V), TPS61013 (2.5 V), TPS61014 (2.8 V), TPS61015 (3.0 V) and TPS61016 (3.3 V)',
 parts={'TPS61010DGSR':b6101(None,'','',_sw33),'TPS61015DGSR':b6101(3.0,'2.9/3.0/3.1','1/1.06/',_sw33),'TPS61016DGSR':b6101(3.3,'3.2/3.3/3.4','1.07/1.13/',_sw33)},
 summary='0.8 V and up input synchronous step-up converter for one or two cells with integrated switches, {out}, 500 kHz, external compensation, low-battery comparator, output discharge pin',
 rows='''vin_abs_max_V|4|-0.3//3.6|1|VBAT, VOUT, EN, LBI, FB, ADEN
sw_abs_max_V|4|-0.3//7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
vin_start_V|5|/0.85/0.9|1|start-up into 33 ohm
iout_max_A|5|250//|0.001|largest continuous output current, printed in the min column, VIN above 1.8 V; 100 above 0.8 V
clock_kHz|5|420/500/780|1|
duty_max_pct|5|/85/|1|printed without a column
quiescent_uA|6|/31/46|1|into VBAT and SW, no load; into VOUT 5 typ, 8 max
shutdown_uA|6|/1/3|1|EN at ground, TA 25 C
'''+theta(4,'161.8 36.3 82.7 1.3 81.1 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ; no setting pin','p. 5 oscillator frequency'),
  output_setting={**divider(.5,'p. 17 eq. 1',2.5,500,'R3','R4'),'expr':'TPS61010: V_OUT = 0.5 V*(1 + R3/R4), R3 from V_OUT to FB, R4 from FB to ground; the fixed versions have the divider inside and FB open'}),
 gaps=[NO_ON,('reference_V','printed for the TPS61010 only; in a fixed version the divider is inside'),('current_limit_A','printed for the fixed versions only, not for the adjustable TPS61010')])
F['tlv61046a'] = fam(family='TLV61046A',
 parts={'TLV61046ADBVR':dict(pkg='DBV6',pins='SW GND FB EN VOUT VIN',rows='')},
 summary='1.8-5.5 V input step-up converter with integrated 450 mohm switch, power diode and isolation switch, output 3.3 to 28 V, 0.98 A peak current limit, quasi-constant 1.05 MHz, pulse frequency modulation at light load',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, EN, FB
sw_abs_max_V|4|-0.3//32|1|SW, VOUT
vout_V|4|3.3//28|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
uvlo_rising_V|5|/1.75/1.8|1|VIN rising
uvlo_falling_V|5|/1.55/1.6|1|VIN falling
quiescent_uA|5|/110/200|1|into VIN, not switching, VOUT 12 V
shutdown_uA|5|/0.1/1.0|1|TA 25 C
reference_V|5|0.775/0.795/0.815|1|PWM mode, TJ -40 to 125 C
output_fb_vin_V|5|11.7/12.1/12.4|1|FB tied to VIN, TJ 0 to 125 C
switch_low_side_mohm|5|/450/|1|VOUT 12 V
switch_isolation_mohm|5|/850/|1|VOUT 12 V
clock_kHz|5|850/1050/1250|1|VIN 3.6 V, VOUT 12 V, PWM mode
current_limit_A|5|680/980/1250|0.001|VIN 3.6 V, VOUT 12 V|type:peak
ovp_V|5|28/29.2/30.4|1|0.9 V hysteresis
tsd_C|5|/150/|1|
inductor_uH|4|/10/|1|recommended operating conditions, 2.2 less 30 % to 22 plus 30 %
'''+theta(4,'177.7 120.6 33.2 21.5 32.6 -'),
 equations=dict(clock_setting=fixed('No setting pin: quasi-constant 1.05 MHz typ (1.0 MHz in the text)','p. 5 and p. 9'),
  output_setting={**divider(.795,'p. 12 eq. 1',12,80),'expr':'V_OUT = 0.795 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, below 80 kohm; FB tied to V_IN gives 12 V'}),
 gaps=[NO_ON])
F['tlv61048'] = fam(family='TLV61048',
 parts={'TLV61048DBVR':dict(pkg='DBV6',pins='SW GND FB EN VIN FREQ',rows='')},
 summary='2.65-5.5 V input step-up converter with integrated 85 mohm low-side switch, output 3.3 to 14 V, 3.7 A peak current limit, 600 kHz or 1 MHz by a pin, pulse frequency modulation at light load, 0.8 V reference',
 rows='''vin_V|4|2.65//5.5|1|recommended operating conditions; falling to 2.4 V
vin_abs_max_V|4|-0.3//6|1|VIN, EN, FREQ
sw_abs_max_V|4|-0.3//18|1|SW
vout_V|4|3.3//14|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
uvlo_rising_V|5|/2.55/2.65|1|VIN rising
uvlo_falling_V|5|2.3/2.4/|1|VIN falling
quiescent_uA|5|/100/|1|into VIN, no switching
reference_V|5|0.78/0.8/0.82|1|PWM mode, TA -40 to 125 C
switch_low_side_mohm|5|/85/|1|VIN 3.3 V, VOUT 12 V
clock_kHz|5|430/550/630|1|FREQ open or high, called 600 kHz in the text; VIN 3.3 V, VOUT 12 V
clock_high_kHz|5|850/1000/1250|1|FREQ at ground, VIN 3.3 V, VOUT 12 V
clock_range_kHz|5|550//1000|1|typical values of the two settings of FREQ
current_limit_A|5|2.9/3.7/4.5|1|600 kHz setting, VIN 3.3 V|type:peak
tsd_C|5|/150/|1|
inductor_uH|4|2.2/4.7/10|1|recommended operating conditions
'''+theta(4,'177.7 120.6 33.2 21.5 32.6 -'),
 equations=dict(clock_setting=dict(expr='FREQ open or high: 600 kHz; FREQ at ground: 1 MHz',src='ds',loc='p. 8 frequency select',set_by='pin',check='the table has 550 and 1000 kHz typ for the two settings (p. 5)'),
  output_setting={**divider(.8,'p. 11 eq. 1',12,150),'expr':'V_OUT = 0.8 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, below 150 kohm'}),
 gaps=[NO_ON])
def hyst(loc,vin,vout,l): return dict(expr='No clock: hysteretic current control. The inductor current swings by 200 mA, so f = V_IN*(V_OUT - V_IN)/(L*0.2 A*V_OUT)',src='ds',loc=loc,check=f'V_IN {vin} V, V_OUT {vout} V, L {l} uH: {vin*(vout-vin)/(l*1e-6*.2*vout)/1e3:.0f} kHz (computed)')
NO_FIX = ('clock_kHz','there is no clock: the 200 mA ripple and the inductor set the frequency (equations.clock_setting)')
F['tlv61220'] = fam(family='TLV61220',
 parts={'TLV61220DBVR':dict(pkg='DBV6',pins='SW GND EN FB VOUT VBAT',rows='')},
 summary='0.7-5.5 V input synchronous step-up converter with integrated 600/1000 mohm switches (3.3 V out), output 1.8 to 5.5 V, 400 mA switch current limit, hysteretic current mode control, 5 uA quiescent current from the output',
 rows='''vin_V|4|0.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7.5|1|VBAT, SW, VOUT, EN, FB
sw_abs_max_V|4|-0.3//7.5|1|SW
vout_V|5|1.8//5.5|1|
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
vin_start_V|5|//0.7|1|start-up into 150 ohm or more; the sheet does not mark the column
reference_V|5|483/500/513|0.001|
ripple_A|5|/200/|0.001|inductor current
current_limit_A|5|220/400/|0.001|VOUT 3.3 V, VIN 1.2 V, TA 25 C|type:switch
switch_high_side_mohm|5|/1000/|1|VOUT 3.3 V; 700 at 5 V
switch_low_side_mohm|5|/600/|1|VOUT 3.3 V; 550 at 5 V
quiescent_uA|5|/5/7.5|1|into VOUT, VIN 1.2 V, VOUT 3.3 V, no load; into VIN 0.5 typ, 0.9 max
shutdown_uA|5|/0.2/0.5|1|VIN 1.2 V
uvlo_falling_V|5|/0.5/0.7|1|VIN falling
tsd_C|5|/140/|1|
'''+theta(4,'185.7 124.3 31.3 22.9 30.8 -'),
 equations=dict(clock_setting=hyst('p. 5 inductor current ripple, p. 13 eq. 2',1.2,3.3,4.7),
  output_setting=divider(.5,'p. 13 eq. 1',3.3,180)),
 gaps=[NO_ON,NO_FIX])
F['tlv61225'] = fam(family='TLV61225',
 parts={'TLV61225DCKR':dict(pkg='DCK6',vout=3.3,pins='VIN FB GND VOUT L EN',rows='')},
 summary='0.7-3.3 V input synchronous step-up converter with integrated 600/1000 mohm switches, 3.3 V output, 400 mA switch current limit, hysteretic current mode control, 5 uA quiescent current from the output',
 rows='''vin_V|3|0.7//3.3|1|recommended operating conditions
vin_abs_max_V|3|-0.3//7.5|1|VIN, L, VOUT, EN, FB
sw_abs_max_V|3|-0.3//7.5|1|L
output_V|4|3.13/3.3/3.43|1|VIN below VOUT
tj_max_C|3|-40//125|1|recommended operating conditions
tj_abs_max_C|3|-40//150|1|operating junction temperature
ripple_A|4|/200/|0.001|inductor current
current_limit_A|4|160/400/|0.001|VOUT 3.3 V, VIN 1.2 V|type:switch
switch_high_side_mohm|4|/1000/|1|VOUT 3.3 V
switch_low_side_mohm|4|/600/|1|VOUT 3.3 V
quiescent_uA|4|/5/10|1|into VOUT, VIN 1.2 V, no load; into VIN 0.5 typ, 1 max
shutdown_uA|4|/0.2/1|1|VIN 1.2 V
uvlo_falling_V|4|/500/|0.001|VIN falling
tsd_C|4|/140/|1|
'''+theta(4,'231.9 55.8 77.3 0.7 76.4 -'),
 equations=dict(clock_setting=hyst('p. 4 inductor current ripple, p. 9 eq. 1',1.2,3.3,4.7),
  output_setting=noset('Fixed 3.3 V: divider inside, FB tied to V_OUT','p. 3 pin functions','3.13 to 3.43 V')),
 gaps=[NO_ON,NO_FIX,('reference_V','fixed output: the divider is inside')])
def b61299(pkg,lim,m,uv='0.7',vmax='5.5',c='VIN 3.6 V, VOUT 5 V'):
    scale = 1 if '.' in lim else .001
    th = theta(5,'130.0 0.9 39.4 - - -')+'\npsi_jt_K_W|6|/0.2/|1|JEDEC board\npsi_jb_K_W|6|/39.4/|1|JEDEC board' if pkg=='YBH6' else theta(5,'135.6 66.3 24.6 - - -')+'\npsi_jt_K_W|6|/1.6/|1|JEDEC board\npsi_jb_K_W|6|/24.4/|1|JEDEC board'
    return dict(pkg=pkg,m=m,**(dict(balls='A1=VIN B1=SW C1=EN C2=VSEL B2=VOUT A2=GND') if pkg=='YBH6' else dict(pins='VIN SW EN VSEL VOUT GND')),
      rows=f'current_limit_A|7|{lim}|{scale}|average input current, {c}|type:average input\nuvlo_rising_V|6|//{uv}|1|VIN rising\nvout_V|5|1.8//{vmax}|1|recommended operating conditions; 21 settings\n'+th)
F['tps61299'] = fam(family='TPS61299x (true shutdown) and TPS61299xA (pass through with EN low)',
 parts={'TPS61299DRLR':b61299('DRL','0.96/1.2/1.44','1.2 A').copy(),'TPS61299ADRLR':b61299('DRL','0.96/1.2/1.44','1.2 A',uv='0.9'),'TPS61299YBHR':b61299('YBH6','0.96/1.2/1.44','1.2 A'),
  'TPS612993YBHR':b61299('YBH6','38/50/62','50 mA'),'TPS612994YBHR':b61299('YBH6','80/100/120','100 mA'),'TPS612996YBHR':b61299('YBH6','400/500/600','500 mA',c='VIN 3 V, VOUT 3.5 V'),'TPS612997YBHR':b61299('YBH6','1500/1900/2300','1.9 A',vmax='5.0')},
 summary='0.5-5.5 V input synchronous step-up converter with integrated 88/150 mohm switches, output 1.8 V and up in 21 steps by one resistor, average input current limit {m}, 95 nA quiescent current, hysteretic current mode control',
 rows='''vin_V|5|0.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6.5|1|VIN, VOUT, SW, EN, VSEL
sw_abs_max_V|5|-0.3//6.5|1|SW; -0.7 to 10 V for 1 ns
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating junction temperature
quiescent_uA|6|/95/300|0.001|into VOUT, not switching; into VIN 1 nA typ
switch_high_side_mohm|7|/150/|1|VOUT 5 V
switch_low_side_mohm|7|/88/|1|VOUT 5 V
ripple_A|7|/350/|0.001|inductor current
clock_kHz|14|/3/|1000|approximate, VIN 3.6 V, VOUT 5 V, 1 uH; it varies, see the equation|text
tsd_C|7|/150/|1|
''',
 equations=dict(clock_setting=dict(expr='No clock: hysteretic current control with 350 mA of ripple, f = V_IN*(V_OUT - V_IN*eta)/(L*0.35 A*V_OUT), eta the efficiency',src='ds',loc='p. 14 eq. 1',check=f'V_IN 3.6 V, V_OUT 5 V, L 1 uH, eta 0.95: {3.6*(5-3.6*.95)/(1e-6*.35*5)/1e6:.2f} MHz (computed), about 3 MHz in the text'),
  output_setting=noset('A 1 % resistor from VSEL to ground, read at start-up: 0 ohm 3.3 V, 3.01k 5.5 V, 6.19k 5.2 V, 7.87k 5 V, 9.76k 4.8 V, 12.1k 4.5 V, 18.2k 4.3 V, 22.6k 4 V, 28.7k 3.8 V, 49.9k 3.6 V, 75k 3.5 V, 100k 3.2 V, 124k 3 V, 154k 2.8 V, 191k 2.5 V, 237k 2.2 V, 294k 2 V, 365k 1.8 V','p. 14 table 7-1','3.3 V with VSEL at ground')),
 gaps=[NO_ON,('reference_V','no feedback pin: a resistor at VSEL picks the output')])
F['tps65131'] = fam(family='TPS65131 (2 A) and TPS65130 (0.8 A)',
 parts={f'TPS6513{n}RGER':dict(pkg='RGE',f=c,pins='INP PGND PGND VIN INN INN BSW ENP PSP ENN PSN NC OUTN OUTN VNEG FBN VREF CN AGND NC CP FBP VPOS INP EP',
   rows=f'current_limit_A|5|{l}|0.001|step-up switch, VPOS 8 V|type:peak\ncurrent_limit_neg_A|5|{l}|0.001|inverter switch') for n,c,l in (('1','1.95 A','1800/1950/2200'),('0','0.8 A','700/800/900'))},
 summary='2.7-5.5 V input dual converter with integrated switches: a step-up output to 15 V and an inverting output to -15 V, {f} switch current limits, 1.38 MHz, external compensation, control pin for a battery switch',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, INN
sw_abs_max_V|4|-0.3//17|1|INP, VPOS; OUTN no more than 24 V below VIN
vout_V|4|//15|1|step-up output, from the input plus 0.5 V
vout_neg_V|4|-15//-2|1|inverting output
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating virtual junction
reference_V|5|1.189/1.213/1.237|1|FBP, step-up output; the VREF pin gives 1.2 to 1.225
reference_neg_V|5|-0.024/0/0.024|1|FBN, inverting output
switch_inverter_mohm|5|/440/620|1|VIN 3.6 V
switch_low_side_mohm|5|/170/200|1|step-up switch, VPOS 10 V
quiescent_uA|5|/300/500|1|into VIN; into VPOS and VNEG 100 typ, 120 max each
shutdown_uA|5|/0.2/1.5|1|both enables at ground
uvlo_falling_V|5|2.1/2.35/2.7|1|threshold, direction not stated
tsd_C|6|/150/|1|
clock_kHz|6|1250/1380/1500|1|
duty_max_pct|6|/87.5/|1|both converters
duty_min_pct|6|/12.5/|1|both converters
'''+theta(5,'34.1 36.8 12.2 0.4 12.3 2.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.38 MHz typ; no setting pin','p. 6 oscillator frequency'),
  output_setting=divider(1.213,'p. 13 eq. 1',10.5,130),
  output_neg_setting=noset('V_NEG = -1.213 V*R3/R4, R3 from V_NEG to FBN, R4 from FBN to VREF, below 200 kohm','p. 13 eq. 2',f'R3 1 Mohm, R4 121.2 kohm: {-1.213*1000/121.2:.2f} V, -10 V in the text')),
 gaps=[NO_ON])
PACKAGE['DPD'] = ('DPD0012A','WSON-12 (DPD0012A)',[3,3,.8],dual(12,2.8,.45,.6,.2,pad=(1.21,2.02)),'0.6 0.2 0.45 2.8 1.21 2.02')
F['tps65133'] = fam(family='TPS65133',
 parts={'TPS65133DPDR':dict(pkg='DPD',pins='SWP PGND VPOS GND AGND GND EN GND VNEG SWN AVIN PVIN EP',vout=5,rows='')},
 summary='2.9-5 V input dual converter with integrated switches: fixed 5 V step-up output and fixed -5 V inverting buck-boost output, 250 mA each, 1.7 MHz, output discharge',
 rows='''vin_V|4|2.9//5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|PVIN, AVIN, EN, SWP, VPOS
sw_abs_max_V|4|-0.3//6|1|SWP; SWN -6.5 to 5.5 V
tj_max_C|4|-40//125|1|recommended operating conditions
output_V|5|4.95/5/5.05|1|VPOS
output_neg_V|5|-5.05/-5/-4.95|1|VNEG
iout_max_A|1|//250|0.001|each output, title of the sheet|text
uvlo_rising_V|5|//2.5|1|VI rising
uvlo_falling_V|5|//2.1|1|VI falling
shutdown_uA|5|/0.1/15|1|EN at ground, into AVIN, PVIN and SWP
switch_low_side_mohm|5|/250/|1|step-up
switch_high_side_mohm|5|/350/|1|step-up
current_limit_A|5|0.8/1.1/|1|step-up, inductor valley current|type:valley
current_limit_neg_A|5|1.5/2.2/|1|inverting converter, inductor valley current
clock_kHz|5|1.2/1.7/2.2|1000|step-up at 200 mA; 1 to 2.4 MHz for the inverting converter
tsd_C|5|/135/|1|
'''+theta(4,'51.5 41.7 25 0.5 25.2 4.4'),
 equations=dict(clock_setting=fixed('No setting pin: about 1.7 MHz, varying slightly with the operating point','p. 8 and p. 9'),
  output_setting=noset('Both outputs fixed at the factory: 5 V and -5 V, 1 %','p. 8 and p. 9','4.95 to 5.05 V')),
 gaps=[NO_ON,('reference_V','fixed outputs: no feedback pin'),('quiescent_uA','not in the data sheet')])
F['lm27313'] = fam(family='LM27313 (1.6 MHz)',
 parts={'LM27313XMFX/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',rows='')},
 summary='2.7-14 V input step-up, SEPIC or flyback converter with integrated 30 V 500 mohm switch, 1.25 A switch current limit, 1.6 MHz, 1.23 V reference, internal compensation',
 rows='''vin_V|5|2.7//14|1|TJ -40 to 125 C
vin_abs_max_V|3|-0.4//14.5|1|input supply voltage
sw_abs_max_V|3|-0.4//30|1|SW
vout_V|4|//30|1|recommended switch voltage
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|1.205/1.230/1.255|1|VIN 3 V, limits over TJ -40 to 125 C
current_limit_A|5|0.80/1.25/|1|duty cycle up to 50 %|type:peak
switch_low_side_mohm|5|/500/650|1|100 mA
quiescent_uA|5|/400/500|1|not switching, limit over TJ -40 to 125 C; 2.1 mA typ switching
shutdown_uA|5|/0.024/1|1|SHDN at 0 V
clock_kHz|5|1.15/1.6/1.90|1000|limits over TJ -40 to 125 C
duty_max_pct|5|80/88/|1|limit over TJ -40 to 125 C
'''+theta(4,'166.3 71.8 28.1 2.1 27.7 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.6 MHz typ; no setting pin','p. 5 and p. 8'),
  output_setting=divider(1.23,'p. 11 eq. 2',12,13.3)),
 gaps=[NO_ON])
PACKAGE['PW14'] = ('PW0014A','TSSOP-14 (PW0014A)',[5,4.4,1.2],dual(14,5.8,.65,1.5,.45),'1.5 0.45 5.8 0.65')
PACKAGE['PW16'] = ('PW0016A','TSSOP-16 (PW0016A)',[5,4.4,1.2],dual(16,5.8,.65,1.5,.45),'1.5 0.45 5.8 0.65')
def fslct(loc,lo,hi): return dict(expr=f'FSLCT at ground: {lo}; FSLCT at V_IN: {hi}',src='ds',loc=loc,set_by='pin')
F['lm2698'] = fam(family='LM2698',
 parts={'LM2698MM-ADJ/NOPB':dict(pkg='DGK',pins='VC FB SHDN GND VSW VIN FSLCT NC',rows='')},
 summary='2.2-12 V input step-up converter with integrated 18 V 200 mohm switch, 1.9 A switch current limit, 600 kHz or 1.25 MHz by a pin, 1.26 V reference, external compensation',
 rows='''vin_V|5|2.2//12|1|TJ -40 to 125 C
vin_abs_max_V|4|-0.3//12|1|VIN, FSLCT
sw_abs_max_V|4|-0.3//18|1|SW
vout_V|4|//17.5|1|recommended switch voltage
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|1.23/1.26/1.29|1|limits over TJ -40 to 125 C
current_limit_A|5|1.35/1.9/2.4|1|VIN 2.7 V, limits over TJ -40 to 125 C|type:peak
quiescent_uA|5|/1.3/2|1000|FB at 0 V, not switching, limit over TJ -40 to 125 C
shutdown_uA|5|/5/10|1|limit over TJ -40 to 125 C
ea_gm_uS|5|40/135/290|1|limits over TJ -40 to 125 C
duty_max_pct|5|78/85/|1|FSLCT at ground, limit over TJ -40 to 125 C
clock_kHz|5|480/600/720|1|FSLCT at ground, limits over TJ -40 to 125 C
clock_high_kHz|5|1/1.25/1.5|1000|FSLCT at VIN, limits over TJ -40 to 125 C
switch_low_side_mohm|6|/0.2/0.4|1000|VIN 2.7 V, 1 A, limit over TJ -40 to 125 C
uvlo_rising_V|6|1.95/2.05/2.2|1|on threshold, limits over TJ -40 to 125 C
uvlo_falling_V|6|1.85/1.95/2.1|1|off threshold, limits over TJ -40 to 125 C
'''+theta(5,'142.5 49.7 69.5 4 67.8 -'),
 literal=dict(clock_range_kHz=dict(min=600,max=1250,cond='typical values of the two settings of FSLCT',src='ds',loc='p. 5 switching frequency',method='text')),
 equations=dict(clock_setting=fslct('p. 3 pin functions, p. 5','600 kHz','1.25 MHz'),
  output_setting={**divider(1.26,'p. 5 feedback voltage, p. 14 typical circuit',10,140,'R_FB1','R_FB2',method='computed'),'check':f'R_FB1 1 Mohm, R_FB2 140 kohm: {1.26*(1+1000/140):.2f} V (computed), 10 V in the circuit of p. 14'}),
 gaps=[('on_time_min_ns','printed as a duty cycle instead: 15 % typ at 600 kHz, 30 % typ at 1.25 MHz')])
F['lm2700'] = fam(family='LM2700',
 parts={'LM2700MTX-ADJ/NOPB':dict(pkg='PW14',pins='VC FB SHDN AGND PGND PGND PGND SW SW SW NC VIN FSLCT NC',rows='')},
 summary='2.2-12 V input step-up converter with integrated 18 V 80 mohm switch, 3.6 A switch current limit, 600 kHz or 1.25 MHz by a pin, 1.26 V reference, external compensation',
 rows='''vin_V|5|2.2//12|1|
vin_abs_max_V|4|//12|1|VIN, FSLCT
sw_abs_max_V|4|//18|1|SW
vout_V|4|//17.5|1|operating switch voltage
tj_max_C|4|-40//125|1|operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
reference_V|5|1.2285/1.26/1.2915|1|
current_limit_A|5|2.55/3.6/4.3|1|VIN 2.7 V|type:peak
quiescent_uA|5|/1.2/2|1000|not switching, FSLCT at ground
shutdown_uA|5|/5/20|1|
ea_gm_uS|5|40/155/290|1|
duty_max_pct|5|78/85/|1|FSLCT at ground
clock_kHz|5|480/600/720|1|FSLCT at ground
clock_high_kHz|5|1/1.25/1.5|1000|FSLCT at VIN
switch_low_side_mohm|5|/80/150|1|VIN 2.7 V, 2 A
theta_ja_K_W|5|/150/|1|TSSOP, package only''',
 literal=dict(clock_range_kHz=dict(min=600,max=1250,cond='typical values of the two settings of FSLCT',src='ds',loc='p. 5 switching frequency',method='text')),
 equations=dict(clock_setting=fslct('p. 2 pin description, p. 5','600 kHz','1.25 MHz'),
  output_setting=divider(1.26,'p. 9 eq. 2',8,20,'R_FB1','R_FB2')),
 gaps=[('on_time_min_ns','printed as a duty cycle instead: 15 % typ at 600 kHz, 30 % typ at 1.25 MHz')])
F['lm2623'] = fam(family='LM2623 and LM2623A',
 parts={'LM2623AMMX/NOPB':dict(pkg='DGK',m='2.85 A',pins='PGND EN FREQ FB SGND VDD BOOT SW',rows='current_limit_A|5|2.2//|1|LM2623A; 2.85 typ, set as 2. 85 in the sheet|type:peak'),
  'LM2623MMX/NOPB':dict(pkg='DGK',m='1.2 A',pins='PGND EN FREQ FB SGND VDD BOOT SW',rows='current_limit_A|5|1.2//|1|LM2623|type:peak')},
 summary='0.8-14 V input step-up converter with integrated 14 V 170 mohm switch, {m} switch current limit, gated oscillator of 300 kHz to 2 MHz with an adjustable duty cycle, 1.24 V reference',
 rows='''vin_start_V|5|//1.1|1|at the supply pin VDD, no load, 25 C
vin_run_V|5|/0.65/0.8|1|once started, no load
vdd_V|4|3//5|1|supply pin VDD, recommended operating conditions
vin_abs_max_V|4|-0.5//10|1|VDD, BOOT, EN, FB
sw_abs_max_V|4|-0.5//14.5|1|SW
vout_V|5|/14/|1|printed in the typ column
tj_abs_max_C|4|//150|1|
reference_V|5|1.2028/1.24/1.2772|1|limits over -40 to 85 C
quiescent_uA|5|/80/110|1|into VDD, FB above 1.3 V, limit over -40 to 85 C
shutdown_uA|5|/0.01/2.5|1|EN below 0.2 V, limit over -40 to 85 C
switch_low_side_mohm|5|/0.17/0.26|1000|limit over -40 to 85 C
tsd_C|8|/160/|1|on again at about 135 C|text
'''+theta(4,'152.5 53.9 73.2 5.5 72.0 -'),
 literal=dict(vin_V=dict(min=.8,max=14,cond='converted input range; VDD needs 3 to 5 V, from the output if the input is lower',src='ds',loc='p. 1 description',method='text'),
  clock_range_kHz=dict(min=300,max=2000,cond='recommended',src='ds',loc='p. 11 switching frequency',method='text')),
 equations=dict(clock_setting=dict(expr='A resistor from V_IN to FREQ sets the oscillator, 300 kHz to 2 MHz; the relation is only in a figure, no formula',src='ds',loc='p. 11 section 8.2.2.5',set_by='resistor',check='table conditions: 121 kohm from VDD to FREQ, no frequency printed for it'),
  output_setting=divider(1.24,'p. 11 eq. 1',5,100,'R_F1','R_F2')),
 gaps=[NO_ON,('clock_kHz','the table prints no frequency; the oscillator follows the resistor at FREQ, figure 3'),('tj_max_C','only the ambient range, -40 to 85 C, and the 150 C limit are printed')])
F['lm3224'] = fam(family='LM3224',
 parts={'LM3224MMX-ADJ/NOPB':dict(pkg='DGK',pins='VC FB SHDN GND SW VIN FSLCT SS',rows='')},
 summary='2.7-7 V input step-up converter with integrated 21 V 150 mohm switch, 2.45 A switch current limit, 615 kHz or 1.25 MHz by a pin, 1.26 V reference, external compensation and soft start',
 rows='''vin_V|5|2.7//7|1|
vin_abs_max_V|4|//7.5|1|VIN, SHDN, FSLCT
sw_abs_max_V|4|//21|1|SW
tj_max_C|4|-40//125|1|operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
reference_V|5|1.2285/1.26/1.2915|1|
current_limit_A|5|1.9/2.45/2.8|1|VIN 2.7 V|type:peak
quiescent_uA|5|/1.3/2.0|1000|not switching
shutdown_uA|5|/0.1/2.0|1|
soft_start_uA|5|7.5/11/13|1|SS pin current
ea_gm_uS|5|40/87/135|1|
duty_max_pct|5|85/92.5/|1|
clock_kHz|5|450/615/750|1|FSLCT at ground
clock_high_kHz|5|0.9/1.25/1.5|1000|FSLCT at VIN
switch_low_side_mohm|5|/0.15/0.4|1000|VIN 2.7 V, 1 A
''',
 literal=dict(clock_range_kHz=dict(min=615,max=1250,cond='typical values of the two settings of FSLCT',src='ds',loc='p. 5 switching frequency',method='text')),
 equations=dict(clock_setting=fslct('p. 2 pin description, p. 5','615 kHz','1.25 MHz'),
  output_setting=divider(1.26,'p. 10 eq. 2',8,20,'R_FB1','R_FB2')),
 gaps=[NO_ON,('theta_ja_K_W','no thermal figure in the data sheet')])
PACKAGE['DSCB'] = ('DSC0010B','WSON-10 (DSC0010B)',[3,3,.8],dual(10,2.75,.5,.65,.25,pad=(1.2,2)),'0.65 0.25 2.75 0.5 1.2 2')
F['lm4510'] = fam(family='LM4510',pad='GND',
 parts={'LM4510SDX/NOPB':dict(pkg='DSCB',pins='SW PGND VIN EN SS AGND COMP FB NC VOUT EP',rows='')},
 summary='2.7-5.5 V input synchronous step-up converter with integrated 450/900 mohm switches and true shutdown isolation, output to 18 V, 1.2 A switch current limit, 1 MHz, 1.265 V reference, external compensation and soft start',
 rows='''vin_V|5|2.7//5.5|1|condition of the feedback voltage row
vin_abs_max_V|4|-0.3//6.5|1|VIN
sw_abs_max_V|4|-0.3//21|1|VOUT; SW up to VOUT plus 0.3 V
vout_V|4|//18|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|1.24/1.265/1.29|1|limits over TJ -40 to 125 C
switch_low_side_mohm|5|/0.45/1.1|1000|0.3 A
switch_high_side_mohm|5|/0.9/1.1|1000|0.3 A, VOUT 10 V
current_limit_A|5|1/1.2/1.8|1|low-side switch|type:peak
quiescent_uA|5|/0.8/2|1000|not switching, limit over TJ -40 to 125 C
shutdown_uA|5|/0.002/0.050|1|EN at 0 V
clock_kHz|5|0.85/1/1.2|1000|limits over TJ -40 to 125 C
duty_max_pct|5|88/94/|1|FB at 0 V, limit over TJ -40 to 125 C
ea_gm_uS|5|70/130/200|1|limits over TJ -40 to 125 C
'''+theta(5,'36 48.3 22 0.6 22.1 3.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1 MHz typ; no setting pin','p. 5 switching frequency'),
  output_setting={**divider(1.265,'p. 13 adjusting output voltage',16,20.5,'R_F1','R_F2'),'check':f'R_F1 240 kohm, R_F2 20.5 kohm: {1.265*(1+240/20.5):.2f} V (computed), 16 V in the circuit'}),
 gaps=[('on_time_min_ns','printed as a duty cycle instead: 15 % typ, 20 % max')])
F['lm5000'] = fam(family='LM5000-3 (300 and 700 kHz)',
 parts={'LM5000-3MTCX/NOPB':dict(pkg='PW16',pins='COMP FB SHDN AGND PGND PGND PGND PGND SW SW SW BYP VIN SS FS TEST',rows='')},
 summary='3.1-40 V input step-up, flyback or forward converter with integrated 80 V 160 mohm switch, 2 A switch current limit, 300 or 700 kHz by a pin, 1.259 V reference, external compensation and soft start',
 rows='''vin_V|4|3.1//40|1|
vin_abs_max_V|3|-0.3//40|1|VIN
sw_abs_max_V|3|-0.3//80|1|SW
tj_max_C|3|-40//125|1|operating conditions
tj_abs_max_C|3|//150|1|maximum junction temperature
reference_V|3|1.2330/1.259/1.2840|1|
current_limit_A|3|1.35/2.0/2.7|1||type:peak
quiescent_uA|3|/2.0/2.5|1000|not switching, FS at 0 V
shutdown_uA|3|/18/30|1|
ea_gm_uS|4|150/410/750|1|
duty_max_pct|4|85/90/|1|FS at 0 V
on_time_min_ns|4|/165/|1|
clock_kHz|4|240/300/360|1|FS at 0 V
clock_high_kHz|4|550/700/840|1|FS open
clock_range_kHz|4|300//700|1|typical values of the two settings of FS
switch_low_side_mohm|4|/160/445|1|1 A
uvlo_rising_V|4|2.74/2.92/3.10|1|on threshold
soft_start_uA|4|8/11/14|1|
theta_ja_K_W|4|/150/|1|TSSOP, package only''',
 equations=dict(clock_setting=dict(expr='FS at ground: 300 kHz; FS open: 700 kHz',src='ds',loc='p. 2 pin descriptions, p. 4',set_by='pin'),
  output_setting=divider(1.259,'p. 11 eq. 2',48,10,'R_FB1','R_FB2')))
PACKAGE['NGT'] = ('NGT0008A','WSON-8 (NGT0008A)',[4,4,.8],dual(8,3.8,.8,.6,.3,pad=(2.6,3)),'0.6 0.3 3.8 0.8 2.6 3')
base.DRAWN['D0008A'] = {**base.DRAWN.get('D0008A',{}),'lm5002':37}
F['lm5002'] = fam(family='LM5002',
 parts={'LM5002MAX/NOPB':dict(pkg='D8',pins='SW VIN VCC GND RT FB COMP EN',rows=theta(4,'105.7 50.8 46.1 8.2 45.6 -')),
  'LM5002SDX/NOPB':dict(pkg='NGT',pins='COMP EN SW VIN VCC GND RT FB EP',rows=theta(4,'37.1 25.8 14.2 0.2 14.4 3.8'))},
 summary='3.1-75 V input step-up, flyback, forward or SEPIC converter with integrated 75 V 850 mohm switch, 0.5 A cycle-by-cycle current limit, 50 kHz to 1.5 MHz, 1.26 V reference, external compensation',
 rows='''vin_V|4|3.1//75|1|recommended operating conditions
vin_abs_max_V|4|//76|1|VIN
sw_abs_max_V|4|-0.3//76|1|SW, steady state
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
vcc_V|5|6.55/6.85/7.15|1|regulator output
uvlo_rising_V|5|2.6/2.8/3|1|VCC rising
quiescent_uA|5|/3.1/4.5|1000|FB at 1.5 V
shutdown_uA|5|/95/130|1|EN at 0 V
en_threshold_V|5|1.2/1.26/1.32|1|standby threshold, EN rising; full shutdown at 0.45 typ
switch_low_side_mohm|5|/850/1600|1|0.25 A, with the current sense resistance
current_limit_A|5|0.4/0.5/0.6|1|cycle by cycle|type:peak
clock_kHz|5|225/260/295|1|RT 48.7 kohm; 780 typ at 15.8 kohm
on_time_min_ns|5|/25/|1|COMP above its offset
duty_max_pct|5|80/85/90|1|
reference_V|5|1.241/1.26/1.279|1|
tsd_C|5|/165/|1|20 C hysteresis
''',
 literal=dict(clock_range_kHz=dict(min=50,max=1500,cond='recommended, printed as 50 KHz to 1.5 MHz',src='ds',loc='p. 3 RT pin',method='text')),
 equations=dict(clock_setting=dict(expr='R_T = 13.1e9*(1/f_SW - 83 ns) (ohm, Hz, s)',src='ds',loc='p. 10 eq. 1',set_by='resistor',check=f'48.7 kohm: {1/(48.7e3/13.1e9+83e-9)/1e3:.0f} kHz (computed), 260 kHz typ in the table on p. 5'),
  output_setting={**divider(1.26,'p. 5 feedback reference, p. 22 feedback resistors',5,3.4,'R_FB_TOP','R_FB_BOTTOM',method='computed'),'check':f'10.2 kohm and 3.4 kohm: {1.26*(1+10.2/3.4):.2f} V (computed), 5 V output in the example'}))
F['lm5121'] = fam(family='LM5121',
 parts={'LM5121MHX/NOPB':dict(pkg='PWP20',pins='DS DG CSN CSP VIN UVLO SS SYNCIN/RT AGND FB COMP SLOPE MODE RES PGND LO VCC SW HO BST EP',rows='')},
 summary='4.5-65 V input synchronous step-up controller for external N-channel transistors with control of a disconnection switch, inrush limit and circuit breaker, to 1 MHz, 1.2 V reference, peak current mode control',
 rows='''vin_V|5|4.5//65|1|recommended operating conditions; 3 V at CSP and CSN with VIN held up
vin_abs_max_V|4|-0.3//75|1|VIN, CSP, CSN
sw_abs_max_V|4|-5.0//105|1|SW
vout_V|5|//100|1|recommended switch node voltage
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
quiescent_uA|6|/4/5|1000|into VIN, not switching
shutdown_uA|6|/9/17|1|UVLO at 0 V
vcc_V|6|6.9/7.6/8.3|1|no load
uvlo_rising_V|6|3.9/4.0/4.1|1|VCC rising
uvlo_pin_V|6|1.17/1.20/1.23|1|UVLO pin rising
reference_V|6|1.188/1.200/1.212|1|
ea_gain_dB|6|/80/|1|DC gain
clock_kHz|6|400/450/500|1|RT 20 kohm; 875 typ at 10 kohm
current_sense_threshold_mV|7|65.5/75.0/87.5|1|CSP to CSN, cycle-by-cycle limit, TJ -40 to 125 C
inrush_threshold_mV|7|80/110/133|1|CSP to CSN
breaker_threshold_mV|7|143/160/170|1|CSP to CSN, rising
on_time_min_ns|7|/150/|1|LO, slope resistor 20 kohm; 300 at 200 kohm
soft_start_uA|7|7.5/10/12|1|
dead_time_ns|8|50/80/115|1|LO fall to HO rise, no load; 60 to 105 the other way
gate_high_source_A|8|/1.9/|1|HO, driver supply 7.6 V
gate_high_sink_A|8|/3.2/|1|HO, driver supply 7.6 V
gate_low_source_A|8|/2.0/|1|LO
gate_low_sink_A|8|/3.2/|1|LO
tsd_C|8|/165/|1|
theta_ja_K_W|5|/40/|1|typical, board not stated in the row
theta_jc_bot_K_W|5|/4/|1|typical''',
 literal=dict(clock_range_kHz=dict(max=1000,cond='free running or synchronised, up to 1 MHz; no lower end printed',src='ds',loc='p. 1 features',method='text')),
 equations=dict(clock_setting=dict(expr='R_T = 9e9/f_SW (ohm, Hz)',src='ds',loc='p. 15 eq. 4',set_by='resistor',check='R_T 20 kohm: 450 kHz, as in the table on p. 6'),
  output_setting=divider(1.2,'p. 36 eq. 34',12,5.62,'R_FB2','R_FB1'),
  current_limit_setting=noset('Peak inductor current = V_CS-TH1/R_S, V_CS-TH1 75 mV typ, less the slope compensation','p. 7 cycle-by-cycle threshold','10 mohm: 7.5 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting')])
F['lm5158'] = fam(family='LM5158 (3.26 A) and LM51581 (1.63 A)',
 parts={f'LM5158{n}RTER':dict(pkg='RTE',m=m,pins='PGND VCC BIAS PGOOD RT EN/UVLO/SYNC AGND COMP FB SS MODE NC SW SW NC PGND EP',rows=f'current_limit_A|8|{l}|1||type:peak') for n,m,l in (('','3.75 A','3.26/3.75/4.24'),('1','1.875 A','1.63/1.875/2.12'))},
 summary='3.2-60 V input step-up, SEPIC or flyback converter with integrated 85 V 133 mohm switch, {m} peak current limit, 100 kHz to 2.2 MHz, spread spectrum, 1 V reference, external compensation and soft start',
 rows='''vin_V|6|3.2//60|1|BIAS pin, recommended operating conditions; the converter input goes down to 1.5 V with BIAS supplied
vin_abs_max_V|6|-0.3//65|1|BIAS
sw_abs_max_V|6|-0.3//85|1|SW, DC
vout_V|6|//83|1|recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
tj_abs_max_C|6|-40//150|1|junction temperature
quiescent_uA|7|/670/850|1|BIAS operating current, RT 220 kohm
shutdown_uA|7|/2.6/5|1|BIAS 12 V, UVLO at 0 V
vcc_V|7|4.66/4.9/5.14|1|18 mA
uvlo_rising_V|7|3.05/3.10/3.15|1|VCC rising
uvlo_pin_V|7|1.425/1.5/1.575|1|UVLO pin rising
soft_start_uA|7|9/10/11|1|
clock_kHz|8|388/440/492|1|RT 49.3 kohm; 2200 typ at 9.09 kohm
clock_range_kHz|6|100//2200|1|recommended operating conditions
on_time_min_ns|8|/80/|1|RT 9.09 kohm
duty_max_pct|8|80/85/90|1|RT 9.09 kohm
reference_V|8|0.99/1/1.01|1|
ea_gm_uS|8|/2/|1000|
switch_low_side_mohm|8|/133/290|1|BIAS 12 V
tsd_C|8|/175/|1|
'''+theta(7,'45.6 44.8 19.1 0.8 19.1 6.7')+'\ntheta_ja_evm_K_W|7|/32.7/|1|evaluation board',
 equations=dict(clock_setting=dict(expr='R_T = 2.21e10/f - 955 (ohm, Hz)',src='ds',loc='p. 18 eq. 5',set_by='resistor',check=f'440 kHz: {(2.21e10/440e3-955)/1e3:.1f} kohm (computed), 49.3 kohm in the table on p. 8'),
  output_setting=divider(1,'p. 24 eq. 9',12,4.53,'R_FBT','R_FBB')))
F['lm3488'] = fam(family='LM3488',
 parts={'LM3488MMX/NOPB':dict(pkg='DGK',pins='ISEN COMP FB AGND PGND DR FA/SYNC/SD VIN',rows='')},
 summary='2.97-40 V input low-side N-channel controller for step-up, SEPIC and flyback converters, 100 kHz to 1 MHz, 1.26 V reference, peak current mode control with a sense resistor',
 rows='''vin_V|4|2.97//40|1|recommended operating conditions
vin_abs_max_V|4|//45|1|input voltage
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|junction temperature
clock_range_kHz|4|100//1000|1|recommended operating conditions
reference_V|5|1.24/1.26/1.28|1|limits over TJ -40 to 125 C
uvlo_falling_V|5|/2.85/2.97|1|threshold, direction not stated; limit over TJ -40 to 125 C
clock_kHz|5|360/400/430|1|RFA 40 kohm, limits over TJ -40 to 125 C
drv_pull_up_ohm|5|/16/|1|0.2 A, VIN 5 V
drv_pull_down_ohm|5|/4.5/|1|0.2 A
gate_drive_V|5|/7.2/|1|VIN 7.2 V and above; it follows a lower VIN
gate_peak_A|4|//1|1|driver output, below 10 us, absolute maximum
duty_max_pct|5|/100/|1|
on_time_min_ns|5|230/325/550|1|limits over TJ -40 to 125 C
quiescent_uA|5|/2.7/3.0|1000|switching, limit over TJ -40 to 125 C
shutdown_uA|5|/5/|1|FA/SYNC/SD at 5 V, VIN 5 V
current_sense_threshold_mV|5|125/156/190|1|VIN 5 V, limits over TJ -40 to 125 C
short_circuit_threshold_mV|5|250/343/415|1|VIN 5 V, limits over TJ -40 to 125 C
ea_gm_uS|5|365/800/1265|1|limits over TJ -40 to 125 C
soft_start_ms|6|/4/|1|internal
tsd_C|6|/165/|1|
'''+theta(4,'151.2 45.3 85.6 1.5 84.2 -'),
 equations=dict(clock_setting=dict(expr='A resistor from FA/SYNC/SD to ground sets the oscillator, 100 kHz to 1 MHz; the sheet gives the relation in a curve only, no formula',src='ds',loc='p. 15 frequency adjust',set_by='resistor',check='R_FA 40 kohm: 400 kHz typ, table on p. 5'),
  output_setting=divider(1.26,'p. 21 eq. 14',5,20,'R_F1','R_F2'),
  current_limit_setting=noset('Peak current at the V_SENSE threshold: V_SENSE/R_SEN, 156 mV typ, less the internal compensation ramp of 92 mV typ over a full period','p. 5 current sense threshold','25 mohm: 6.2 A at a short on time (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('vout_V','no range in the sheet: the power stage outside sets it')])
F['lm3477'] = fam(family='LM3477 and LM3477A',
 parts={f'LM3477{a}MMX/NOPB':dict(pkg='DGK',m=m,pins='ISEN COMP/SD FB GND SW DR CB VIN',rows=r) for a,m,r in (('','350 mV','current_sense_threshold_mV|4|125/155/190|1|0 % duty cycle, limits over TJ -40 to 125 C; 74 typ at 100 %\nshort_circuit_threshold_mV|4|270/350/420|1|VIN 5 V'),('A','310 mV','current_sense_threshold_mV|4|135/165/200|1|0 % duty cycle, limits over TJ -40 to 125 C; 65 typ at 100 %\nshort_circuit_threshold_mV|4|260/310/380|1|VIN 5 V'))},
 summary='2.97-35 V input step-down controller for one external high-side N-channel transistor and a diode, 500 kHz, 1.27 V reference, peak current mode control with a sense resistor, short-circuit threshold {m}, hysteretic mode at light load',
 rows='''vin_V|3|2.97//35|1|operating ratings
vin_abs_max_V|3|//36|1|input voltage
tj_max_C|3|-40//125|1|operating ratings
reference_V|3|1.252/1.270/1.290|1|limits over TJ -40 to 125 C
uvlo_rising_V|3|/2.87/2.97|1|threshold, direction not stated
clock_kHz|3|435/500/575|1|
drv_high_pull_up_ohm|3|/7/|1|0.2 A, VIN 5 V
drv_high_pull_down_ohm|3|/4/|1|0.2 A
gate_drive_V|3|/7.2/|1|boot voltage, VIN 7.2 V and above; it follows a lower VIN
duty_max_pct|3|88/93/|1|
on_time_min_ns|3|230/330/495|1|
quiescent_uA|4|/2.0/3.0|1000|switching
shutdown_uA|4|/5/8|1|VIN 5 V
ea_gm_uS|4|365/750/1265|1|limits over TJ -40 to 125 C
soft_start_ms|4|/5/|1|internal
tsd_C|5|/165/|1|
theta_ja_K_W|5|/200/|1|MM package''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ; no setting pin','p. 3 switching frequency'),
  output_setting={**divider(1.27,'p. 15 programming the output voltage',2.5,20,'R_FB1','R_FB2')},
  current_limit_setting=noset('Peak current at V_CL(D)/R_SN; the threshold falls from the value at 0 % duty cycle to that at 100 %','p. 16 and p. 4','LM3477, 20 mohm, short on time: 7.75 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('vout_V','no range in the sheet: the power stage outside sets it')])
F['lm5118'] = fam(family='LM5118',
 parts={'LM5118MHX/NOPB':dict(pkg='PWP20',pins='VIN UVLO RT EN RAMP AGND SS FB COMP VOUT SYNC CS CSG PGND LO VCC VCCX HB HO HS EP',rows='')},
 summary='3-75 V input buck-boost controller for two external N-channel transistors and two diodes, moving from step-down to buck-boost as the input nears the output, to 500 kHz, 1.23 V reference, emulated current mode control',
 rows='''vin_V|6|3//75|1|recommended operating conditions
vin_abs_max_V|6|-0.3//76|1|VIN, EN, VOUT
sw_abs_max_V|6|-4//76|1|HS
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/40/|1|board not stated in the row
theta_jc_bot_K_W|6|/4/|1|
quiescent_uA|7|/4.5/5.5|1000|into VIN, VCCX at 0 V; 1 typ with VCCX at 5 V
shutdown_uA|7|/1/10|1|EN at 0 V
vcc_V|7|6.8/7/7.2|1|VCCX at 0 V
uvlo_rising_V|7|3.52/3.7/3.86|1|VCC rising
uvlo_pin_V|7|1.191/1.231/1.271|1|UVLO pin rising
soft_start_uA|7|7.5/10.5/13.5|1|
reference_V|7|1.212/1.23/1.248|1|
ea_gain_dB|7|/80/|1|DC gain
on_time_min_ns|8|/70/|1|HO
clock_kHz|8|178/200/224|1|RT 29.11 kohm; 515 typ at 9.525 kohm
current_sense_threshold_mV|8|-147/-125/-103|1|CS to CSG, step-down mode, RAMP at 0
current_sense_threshold_bb_mV|8|-300/-255/-218|1|CS to CSG, buck-boost mode, RAMP at 0
gate_low_source_A|8|/2.2/|1|LO, 8 V
gate_low_sink_A|8|/2.7/|1|LO, 8 V
gate_high_source_A|8|/2.2/|1|HO, 8 V
gate_high_sink_A|8|/3.5/|1|HO, 8 V
tsd_C|9|/165/|1|''',
 literal=dict(clock_range_kHz=dict(min=50,max=500,cond='recommended',src='ds',loc='p. 4 RT pin',method='text')),
 equations=dict(clock_setting=dict(expr='R_T = 6.4e9/f - 3.02e3 (ohm, Hz)',src='ds',loc='p. 15 eq. 1',set_by='resistor',check=f'200 kHz: {(6.4e9/2e5-3020)/1e3:.2f} kohm (computed), 29.11 kohm in the table on p. 8'),
  output_setting={**divider(1.23,'p. 31 eq. 36',12,.309,'R8','R9'),'check':f'R8 2.67 kohm, R9 309 ohm: {1.23*(1+2670/309):.2f} V (computed), 12 V in the example'},
  current_limit_setting=noset('Peak current from V_CS(TH)/R_S, 125 mV typ in step-down mode and 255 mV typ in buck-boost mode, less the emulated ramp','p. 8 current limit','15 mohm, step-down: 8.3 A before the ramp (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('vout_V','no range in the recommended table')])
def wcsp(name,rows,cols,d,e,h=.625): return dict(pkg=None,pkgname=name,body=[d,e,h])
OUTLINE_ONLY = 'the sheet draws the package outline only, no land pattern'
def grid(names): return ' '.join(f'{b}={n}' for n,bs in names for b in bs.split(','))
_g63010 = grid([('EN','A4'),('FB','E3'),('GND','C3,D3,E4'),('L1','B1,B2'),('L2','D1,D2'),('PGND','C1,C2'),('PS','C4'),('SYNC','B4'),('VIN','A1,A2'),('VINA','A3'),('VINA1','B3'),('VOUT','E1,E2'),('VSEL','D4')])
_w20 = wcsp('DSBGA-20 (YFF0020)',5,4,2.156,1.952)
F['tps63010'] = fam(family='TPS63010 (adjustable), TPS63011 (3.3 or 2.8 V) and TPS63012 (3.4 or 2.9 V)',nolands=OUTLINE_ONLY,
 parts={'TPS63010YFFR':dict(_w20,balls=_g63010,out='output 1.2 to 5.5 V',rows='reference_V|5|489/500/507|0.001|\nvout_V|5|1.2//5.5|1|'),
  'TPS63011YFFR':dict(_w20,balls=_g63010,vout=3.3,out='3.3 or 2.8 V output by a pin',rows='output_V|5|3.241/3.3/3.359|1|VSEL high\noutput_low_V|5|2.75/2.8/2.85|1|VSEL low'),
  'TPS63012YFFR':dict(_w20,balls=_g63010,vout=3.4,out='3.4 or 2.9 V output by a pin',rows='output_V|5|3.339/3.4/3.461|1|VSEL high\noutput_low_V|5|2.848/2.9/2.952|1|VSEL low')},
 summary='2-5.5 V input buck-boost converter with one inductor and four integrated 100 mohm switches, {out}, 2.2 A switch current limit, 2.4 MHz with synchronisation, power save mode by a pin',
 rows='''vin_V|5|2//5.5|1|
vin_abs_max_V|4|-0.3//7|1|every pin named in the table
sw_abs_max_V|4|-0.3//7|1|L1, L2
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
clock_kHz|5|2200/2400/2600|1|2200 to 3000 with an external clock
current_limit_A|5|2000/2200/2400|0.001|VIN 3.6 V, TA 25 C|type:switch
switch_high_side_mohm|5|/100/|1|VIN 3.6 V
switch_low_side_mohm|5|/100/|1|VIN 3.6 V
quiescent_uA|5|/40/50|1|into VINA at 3.6 V, VOUT 3.3 V, no load; into VIN 1 typ, 2 max
shutdown_uA|5|/0.1/1.5|1|into VINA; into VIN 1 max
uvlo_falling_V|5|1.5/1.7/1.8|1|VINA falling
tsd_C|5|/140/|1|
'''+theta(4,'71.1 0.5 11.4 2 11.3 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.4 MHz typ; the SYNC pin takes 2.2 to 3 MHz','p. 5 oscillator frequency'),
  output_setting={**divider(.5,'p. 16 eq. 1',3.3,200),'expr':'TPS63010: V_OUT = 0.5 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, near 200 kohm; the fixed versions have the divider inside, FB tied to V_OUT'}),
 gaps=[NO_ON,('reference_V','printed for the adjustable TPS63010 only; in a fixed version the divider is inside')])
_g63024 = grid([('VOUT','A1,A2,A3'),('FB','A4'),('L2','B1,B2,B3'),('PFM/PWM','B4'),('PGND','C1,C2,C3'),('GND','C4'),('L1','D1,D2,D3'),('EN','D4'),('VIN','E1,E2,E3'),('VINA','E4')])
_w20b = wcsp('DSBGA-20 (YFF0020)',5,4,2.116,1.796)
def b6302(vout,v,pkg=None,extra=''): return dict(_w20b if not pkg else dict(pkg=pkg),**(dict(balls=_g63024) if not pkg else dict(pins='L2 PGND L1 VIN VIN VIN VINA EN GND PFM/PWM FB VOUT VOUT VOUT')),
   **({'vout':vout} if vout else {}),out=f'{vout} V output' if vout else f'output {"2.3" if extra else "2.5"} to 3.6 V',rows=(f'output_V|5|{v}|1|PWM mode; PFM mode up to {"2.987" if vout==2.9 else "3.399"}' if vout else 'reference_V|5|/0.8/|1|1 % in PWM mode, -1 to 3 % in PFM mode\n'+('vout_V|5|2.3//3.6|1|table; 2.5 to 3.6 in the recommended operating conditions' if extra else 'vout_V|4|2.5//3.6|1|recommended operating conditions'))+extra)
ROWS6302 = '''vin_V|{r}|2.3//5.5|1|recommended operating conditions
vin_abs_max_V|{a}|-0.3//7|1|VIN, L1, EN, VINA, PFM/PWM
sw_abs_max_V|{a}|-0.3//7|1|L1; L2 no more than 4 V, 5.5 V as a transient
tj_max_C|{r}|-40//125|1|recommended operating conditions
quiescent_uA|5|/35/70|1|into VIN, not switching, VIN 3.6 V, VOUT 3.3 V; into VOUT 12 typ
shutdown_uA|5|/0.1/2|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|1.6/1.7/2|1|VIN falling
switch_high_side_mohm|5|/35/|1|step-down side, VIN 3 V, VOUT 3.3 V; 25 on the step-up side
switch_low_side_mohm|5|/50/|1|step-down side, VIN 3 V, VOUT 3.3 V
clock_kHz|{f}|/2.5/|1000|
tsd_C|5|/140/|1|
'''
EQ6302 = lambda p,n: dict(clock_setting=fixed('Fixed internal oscillator, 2.5 MHz typ; no setting pin',f'p. {5 if n=="24" else 6} switching frequency'),
  output_setting={**divider(.8,f'p. {p} eq. 7',3.3,180),'expr':f'TPS630{n}{"0" if n=="25" else ""}: V_OUT = 0.8 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, near 180 kohm; the fixed versions have the divider inside, FB tied to V_OUT'})
FIX8 = ('reference_V','printed for the adjustable version only; in a fixed version the divider is inside')
F['tps63024'] = fam(family='TPS63024 (adjustable), TPS630241 (2.9 V) and TPS630242 (3.3 V)',nolands=OUTLINE_ONLY,
 parts={'TPS63024YFFR':b6302(None,''),'TPS630241YFFR':b6302(2.9,'2.871/2.9/2.929'),'TPS630242YFFR':b6302(3.3,'3.267/3.3/3.333')},
 summary='2.3-5.5 V input buck-boost converter with one inductor and four integrated switches, {out}, 3 A average input current limit, 2.5 MHz, power save mode by a pin',
 rows=ROWS6302.format(r=4,a=3,f=5)+'current_limit_A|5|2.12/3/3.54|1|VIN 3 V, VOUT 3.3 V|type:average input\ninductor_uH|4|0.5/1/1.3|1|recommended operating conditions\n'+theta(4,'53.8 0.5 10.1 1.4 9.8 -'),
 equations=EQ6302(16,'24'),gaps=[NO_ON,FIX8])
PACKAGE['RNC'] = ('RNC0014A','VQFN-HR-14 (RNC0014A)',[3,2.5,1],[['1',-.555,-.49,1.79,.22],['2',-.555,0,1.79,.24],['3',-.555,.49,1.79,.22],*[[str(4+i),-.75+.5*i,1.4,.24,.6] for i in range(4)],['8',1.15,.5,.6,.24],['9',1.15,0,.6,.24],['10',1.15,-.5,.6,.24],*[[str(11+i),.75-.5*i,-1.4,.24,.6] for i in range(4)]],'1.79 0.555 0.49 0.22 0.24 2.8 0.5 1.15 0.6')
_t25 = '\n'+theta(5,'71.1 0.5 11.4 2 11.3 -')
F['tps630250'] = fam(family='TPS630250 (adjustable), TPS630251 (2.9 V) and TPS630252 (3.3 V)',nolands=OUTLINE_ONLY,
 parts={'TPS630250YFFR':b6302(None,'',extra=_t25),'TPS630250RNCR':b6302(None,'','RNC',extra='\n'+theta(5,'69.2 38.2 12.7 1.9 12.7 -')),'TPS630251YFFR':b6302(2.9,'2.871/2.9/2.929',extra=_t25),'TPS630252YFFR':b6302(3.3,'3.267/3.3/3.333',extra=_t25)},
 summary='2.3-5.5 V input buck-boost converter with one inductor and four integrated switches, {out}, 4.5 A average input current limit, 2.5 MHz, power save mode by a pin',
 rows=ROWS6302.format(r=4,a=4,f=6)+'current_limit_A|6|3.5/4.5/5|1|VIN 3 V, VOUT 3.3 V, TJ 65 to 125 C|type:average input\niout_max_A|5|/2/|1|VIN 2.5 V and above, VOUT 3.3 V\ninductor_uH|4|0.5/1/1.3|1|recommended operating conditions',
 equations=EQ6302(15,'25'),gaps=[NO_ON,FIX8])
F['tps63036'] = fam(family='TPS63036',nolands=OUTLINE_ONLY,
 parts={'TPS63036YFGR':dict(wcsp('DSBGA-8 (YFG0008)',4,2,1.844,1.106),balls='A1=VIN A2=EN B1=L1 B2=PS/SYNC C1=L2 C2=GND D1=VOUT D2=FB',rows='')},
 summary='1.8-5.5 V input buck-boost converter with one inductor and four integrated 200 mohm switches, output 1.2 to 5.5 V, 1 A average input current limit, 2 MHz (2.2 to 2.6 MHz synchronised), power save mode by a pin, 0.5 V reference',
 rows='''vin_V|4|1.8//5.5|1|above 2 V to start
vin_abs_max_V|3|-0.3//7|1|VIN, L1, L2, VOUT, PS/SYNC, EN, FB
sw_abs_max_V|3|-0.3//7|1|L1, L2
vout_V|4|1.2//5.5|1|
tj_max_C|3|-40//125|1|recommended operating conditions
tj_abs_max_C|3|-40//150|1|operating virtual junction
reference_V|4|495/500/505|0.001|PS/SYNC high, no more than 5 mA
clock_kHz|4|1800/2000/2200|1|2200 to 2600 with an external clock
current_limit_A|4|/1000/|0.001|VIN 3.6 V, TA 25 C|type:average input
switch_high_side_mohm|4|/200/|1|VIN 3.6 V
switch_low_side_mohm|4|/200/|1|VIN 3.6 V
quiescent_uA|4|/25/35|1|into VIN, no load, VIN 3.6 V, VOUT 3.3 V; into VOUT 4 typ, 6 max
shutdown_uA|4|/0.1/0.9|1|VIN 3.6 V
uvlo_rising_V|4|1.6/1.8/2.0|1|
uvlo_falling_V|4|1.4/1.5/1.6|1|
tsd_C|4|/140/|1|
'''+theta(4,'84 0.7 43.9 2.9 43.7 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ; the PS/SYNC pin takes 2.2 to 2.6 MHz','p. 4 oscillator frequency'),
  output_setting=divider(.5,'p. 12 eq. 4',3.3,100)),
 gaps=[NO_ON])
PACKAGE['YFF12'] = ('YFF0012','DSBGA-12 (YFF0012)',[1.716,1.316,.625],[[f'{c}{n}',round((n-2)*.4,4),round((i-1.5)*.4,4),.23,.23] for i,c in enumerate('ABCD') for n in (1,2,3)],'0.4 0.23')
PACKAGE['YFF15'] = ('YFF0015','DSBGA-15 (YFF0015)',[2.285,1.374,.625],[[f'{c}{n}',round((n-2)*.4,4),round((i-2)*.4,4),.23,.23] for i,c in enumerate('ABCDE') for n in (1,2,3)],'0.4 0.23')
PACKAGE['RMW'] = ('RMW0012A','VQFN-HR-12 (RMW0012A)',[2.5,2.5,1],[*[[str(1+i),-1.15,-.75+.5*i,.6,.25] for i in range(4)],['5',-.25,1.15,.25,.6],['6',.25,1.15,.25,.6],*[[str(7+i),1.15,.75-.5*i,.6,.25] for i in range(4)],['11',.25,-1.15,.25,.6],['12',-.25,-1.15,.25,.6]],'0.6 0.25 0.5 2.3')
_y12 = dict(pkg='YFF12',balls=grid([('L1','A1'),('VIN','A2'),('EN','A3'),('GND','B1'),('ILIM0','B2'),('ILIM1','B3'),('L2','C1'),('PFM/PWM','C2'),('PG','C3'),('VOUT','D1'),('FB','D2'),('SS','D3')]))
_r12 = dict(pkg='RMW',pins='L1 GND L2 VOUT FB PFM/PWM SS PG GND ILIM0 EN VIN')
_ty,_tr = '\n'+theta(5,'89.9 0.7 43.9 2.9 43.7 -'),'\n'+theta(5,'37.3 30.4 8.0 0.4 7.8 2.5')
_a50,_f51 = 'reference_V|6|/0.8/|1|1.1 % in PWM mode, -1 to 3 % in PFM mode\nvout_V|6|2.5//5.5|1|','output_V|6|3.27/3.3/3.34|1|PWM mode; up to 3.39 in PFM mode'
F['tps63050'] = fam(family='TPS63050 (adjustable) and TPS63051 (3.3 V)',
 parts={'TPS63050YFFR':dict(_y12,out='output 2.5 to 5.5 V',rows=_a50+_ty),'TPS63050RMWR':dict(_r12,out='output 2.5 to 5.5 V',rows=_a50+_tr),
  'TPS63051YFFR':dict(_y12,vout=3.3,out='3.3 V output',rows=_f51+_ty),'TPS63051RMWR':dict(_r12,vout=3.3,out='3.3 V output',rows=_f51+_tr)},
 summary='2.5-5.5 V input buck-boost converter with one inductor and four integrated switches, {out}, 0.5 A, 2.5 MHz, adjustable soft start, power save mode by a pin, power good',
 rows='''vin_V|5|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|VIN, L1, EN, VOUT, FB, PFM/PWM
sw_abs_max_V|5|-0.3//7|1|L1, L2; L2 9.5 V as a transient
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating junction temperature
iout_max_A|6|/500/|0.001|both current limit pins high
quiescent_uA|6|/43/65|1|into VIN, VIN 3.6 V, VOUT 3.3 V, no load; into VOUT 10
shutdown_uA|6|/0.1/1|1|EN at 0 V
uvlo_falling_V|6|1.6/1.7/1.8|1|VIN falling
switch_high_side_mohm|6|/145/|1|input side, 500 mA; 95 on the output side
switch_low_side_mohm|6|/170/|1|input side, 500 mA; 115 on the output side
current_limit_A|6|550//1400|0.001|step-up mode, VIN 2.7 to 3.3 V, VOUT 3.3 V, both current limit pins high; the sheet does not mark the columns in its text|type:input
clock_kHz|7|/2.5/|1000|
tsd_C|6|/140/|1|
inductor_uH|5|1/1.5/2.2|1|recommended operating conditions
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.5 MHz typ; no setting pin','p. 7 switching frequency'),
  output_setting={**divider(.8,'p. 18 eq. 7',3.3,200),'expr':'TPS63050: V_OUT = 0.8 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, near 200 kohm; fixed output of the TPS63051: divider inside, FB tied to V_OUT'}),
 gaps=[NO_ON,FIX8])
_y15 = dict(pkg='YFF15',balls=grid([('EN','A1'),('VIN','A2,A3'),('MODE','B1'),('L1','B2,B3'),('AGND','C1'),('GND','C2,C3'),('FB','D1'),('L2','D2,D3'),('PG','E1'),('VOUT','E2,E3')]))
F['tps63805'] = fam(family='TPS63805 and TPS63807 (small output capacitor), TPS63806 (fast load steps)',
 parts={'TPS63805YFFR':dict(_y15,m='5 A',rows='current_limit_A|5|4/5/5.75|1|step-up mode, VIN 2.5 V and above; 3.8 typ in step-down mode|type:peak\nquiescent_uA|5|/11/|1|into VIN, not switching, VIN 3.6 V, VOUT 3.3 V, TJ 25 C'),
  'TPS63806YFFR':dict(_y15,m='5.5 A',rows='current_limit_A|5|4.4/5.5/6.25|1|step-up mode, VIN 2.5 V and above; 4 typ in step-down mode|type:peak\nquiescent_uA|5|/13/|1|into VIN, not switching, VIN 3.6 V, VOUT 3.3 V, TJ 25 C'),
  'TPS63807YFFR':dict(_y15,m='5 A',rows='current_limit_A|5|4/5/5.75|1|step-up mode, VIN 2.5 V and above; 3.8 typ in step-down mode|type:peak\nquiescent_uA|5|/11/|1|into VIN, not switching, VIN 3.6 V, VOUT 3.3 V, TJ 25 C')},
 summary='1.3-5.5 V input buck-boost converter with one inductor and four integrated switches, output 1.8 to 5.2 V, {m} peak current limit, 1.4 to 2.1 MHz with the operating point, power save mode by a pin, 0.5 V reference, power good',
 rows='''vin_V|4|1.3//5.5|1|recommended operating conditions; 1.7 V typ to start
vin_abs_max_V|4|-0.3//6|1|every pin named in the table
sw_abs_max_V|4|-0.3//6|1|L1, L2; -3 to 9 V below 10 ns
vout_V|4|1.8//5.2|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
shutdown_uA|5|/45/600|0.001|EN low, VIN 3.6 V, TJ -40 to 85 C
uvlo_rising_V|5|1.6/1.7/1.79|1|VIN rising
uvlo_falling_V|5|1.2/1.25/1.29|1|VIN falling, once started
en_threshold_V|5|1.07/1.1/1.13|1|EN rising
reference_V|5|/500/|0.001|1 % in PWM mode
ovp_V|5|5.5/5.7/5.9|1|VOUT rising
clock_kHz|6|/1.4/|1000|VIN 3.3 V, VOUT 3.3 V, no load; 2.1 MHz at VIN 2.3 V, 1.6 MHz at 4.3 V
switch_high_side_mohm|6|/47/|1|step-down side, VIN 3 V, VOUT 3.3 V; 43 on the step-up side
switch_low_side_mohm|6|/30/|1|step-down side, VIN 3 V, VOUT 3.3 V; 18 on the step-up side
tsd_C|5|/150/|1|
inductor_uH|4|0.37/0.47/0.57|1|effective, recommended operating conditions
'''+theta(4,'78.8 0.6 19.5 0.3 19.5 -'),
 equations=dict(clock_setting=noset('No clock pin: the frequency follows the operating point, 1.4 to 2.1 MHz typ in the table','p. 6 inductor switching frequency','VIN 3.3 V, VOUT 3.3 V: 1.4 MHz'),
  output_setting=divider(.5,'p. 18 eq. 3',3.3,91)),
 gaps=[NO_ON])
FSW55 = dict(expr='f = 1000/(0.05*R_FSW + 35) (MHz, ohm), R_FSW from FSW to ground',src='ds',set_by='resistor',check=f'100 kohm: {1000/(.05*1e5+35)*1e3:.0f} kHz (computed), 200 kHz typ in the table on p. 7')
_i2c = '''reference_V|7|1.117/1.129/1.141|1|external divider, REF=0780H after start; 45 mV to 1.2 V by a register
clock_kHz|7|180/200/220|1|RFSW 100 kohm; 2200 typ at {r} kohm
clock_range_kHz|7|200//2200|1|typical values at the two resistors of the table
uvlo_rising_V|6|2.8/2.9/3.0|1|VIN rising
uvlo_falling_V|6|2.6/2.65/2.7|1|VIN falling
quiescent_uA|6|/760/860|1|into VIN, not switching, VOUT 0.8 V; the same into VOUT above VIN
en_threshold_V|6|1.20/1.23/1.26|1|EN/UVLO rising
vcc_V|6|5.0/5.2/5.4|1|50 mA, VIN 8 V, VOUT 20 V
discharge_mA|6|40/100/170|1|VOUT 20 V
iout_sense_mV|{s}|48/50/52|1|ISP to ISN, IOUT_LIMIT 11100100b
ea_gm_uS|8|/190/|1|
tsd_C|9|/175/|1|
'''
NOLAND_HR = 'the lands of this package are long bars of several sizes; they were not transcribed, see the drawing in the sheet'
F['tps55289'] = fam(family='TPS55289',nolands=NOLAND_HR+', p. 45',
 parts={'TPS55289RYQR':dict(pkg=None,pkgname='VQFN-HR-21 (RYQ0021A)',body=[5,3,1],pins='EN/UVLO MODE SCL SDA DITH/SYNC FSW VIN SW1 PGND SW2 VOUT ISP ISN FB/INT COMP CDC AGND VCC BOOT2 BOOT1 EXTVCC',rows='')},
 summary='3-30 V input buck-boost converter with four integrated switches, output 0.8 to 22 V in 10 mV steps over I2C, 8 A average inductor current limit, 200 kHz to 2.2 MHz, output current limit and cable drop compensation',
 rows='''vin_V|5|3.0//30|1|recommended operating conditions
vin_abs_max_V|5|-0.3//35|1|VIN
sw_abs_max_V|5|-0.3//35|1|SW1; SW2 25 V
vout_V|5|0.8//22|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|junction temperature
shutdown_uA|6|/0.8/3|1|VIN 3 to 14 V
'''+_i2c.format(r='8.4',s=7)+'''switch_high_side_mohm|7|/14/|1|step-down side; 11 on the step-up side
switch_low_side_mohm|7|/22/|1|step-down side; 11 on the step-up side
on_time_min_ns|7|/90/130|1|step-down mode
current_limit_A|7|6.7/8/|1|VIN 8 V, VOUT 20 V, 400 kHz|type:average inductor
current_limit_peak_A|7|/13/|1|step-up high side
'''+theta(6,'43.4 22.3 7.4 0.7 7.2 -'),
 equations=dict(clock_setting=dict(FSW55,loc='p. 18 eq. 3'),
  output_setting=noset('V_OUT = V_REF*(1 + R_UP/R_BT) with the external divider, or V_REF over one of four ratios in register 04h; V_REF from the 11-bit DAC, 45 mV to 1.2 V','p. 19 eq. 5 and section 7.3.12','VOUT_FS=03h, REF=0780h: 20 V typ, table on p. 7')))
F['tps55288'] = fam(family='TPS55288',nolands=NOLAND_HR+', p. 53',
 parts={'TPS55288RPMR':dict(pkg=None,pkgname='VQFN-HR-26 (RPM0026A)',body=[4,3.5,1],pins='DR1L DR1H VIN EN/UVLO SCL SDA DITH/SYNC FSW PGND AGND VOUT ISP ISN FB/INT MODE CDC ILIM COMP VCC BOOT2 SW2 BOOT1 SW1 PGND SW2 VOUT',rows='')},
 summary='2.7-36 V input buck-boost converter with two integrated switches on the step-up side and drivers for two external ones, output 0.8 to 22 V in 20 mV steps over I2C, average inductor current limit to 16.5 A by a resistor, 200 kHz to 2.2 MHz',
 rows='''vin_V|5|2.7//36|1|recommended operating conditions
vin_abs_max_V|5|-0.3//40|1|VIN
sw_abs_max_V|5|-0.3//40|1|SW1; SW2 25 V
vout_V|5|0.8//22|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|junction temperature
shutdown_uA|6|/6.8/10|1|VIN 2.9 to 14 V
'''+_i2c.format(r='9.09',s=8).replace('REF=0780H after start','REF=03C0h').replace('|760/860','|760/860')+'''switch_high_side_mohm|7|/7.6/|1|step-up side
switch_low_side_mohm|7|/7.1/|1|step-up side
on_time_min_ns|7|/90/130|1|step-down mode
current_limit_A|7|14/16.5/19|1|RILIM 20 kohm, VIN 8 V, VOUT 20 V, 400 kHz, forced PWM|type:average inductor
current_limit_peak_A|7|/25/|1|high side, RILIM 20 kohm
'''+theta(6,'47.5 23.8 12.8 0.5 12.7 7.8'),
 equations=dict(clock_setting=dict(expr='f = 1000/(0.05*R_FSW + 20) (MHz, ohm), R_FSW from FSW to ground',src='ds',loc='p. 18 eq. 3',set_by='resistor',check=f'100 kohm: {1000/(.05*1e5+20)*1e3:.0f} kHz (computed), 200 kHz typ in the table on p. 7'),
  output_setting=noset('V_OUT = V_REF*(1 + R_UP/R_BT) with the external divider, or V_REF over one of four ratios in a register; V_REF from the 10-bit DAC, 45 mV to 1.2 V','p. 19 eq. 6 and section 7.3.11','VOUT_FS=03h, REF=03C0h: 20 V typ, table on p. 7')))
PACKAGE['PWP20W'] = ('PWP0020W','HTSSOP-20 with pad (PWP0020W)',[6.5,4.4,1.2],dual(20,5.8,.65,1.5,.45,pad=(3.4,6.5)),'1.5 0.45 5.8 0.65 3.4 6.5')
_p5516 = 'PGND L1 BST1 VINP VINL IGN PS IGN_PWRL SS_EN PG_DLY VREG_Q VREG GND VOS_FB PG VOUT_SENSE VOUT GND BST2 L2 EP'
_a5516 = 'vin_V|6|3.6/14/36|1|after start; 5.3 V to start\nreference_V|7|0.784/0.8/0.816|1|normal mode\nvout_V|7|5.7//9|1|\niout_max_A|8|800//|0.001|input at least 2 V above an output above 8 V; 300 at VIN 3.6 V to 0.76*VOUT, VOUT 5.7 to 8 V'
F['tps55165-q1'] = fam(family='TPS55160-Q1, TPS55162-Q1 (adjustable) and TPS55165-Q1 (5 V or 12 V)',
 parts={'TPS55160QPWPRQ1':dict(pkg='PWP20W',pins=_p5516,out='output 5.7 to 9 V, low-power mode',rows=_a5516),
  'TPS55162QPWPRQ1':dict(pkg='PWP20W',pins=_p5516,out='output 5.7 to 9 V, no low-power mode',rows=_a5516),
  'TPS55165QPWPRQ1':dict(pkg='PWP20W',pins=_p5516,vout=5,out='5 or 12 V output by a pin, low-power mode',rows='''vin_V|6|2/14/36|1|after start, 5 V output; from 4 V with the 12 V output; 5.3 V to start
output_V|7|4.9/5/5.1|1|normal mode, VOS_FB to GND
output_high_V|7|11.76/12/12.24|1|normal mode, VOS_FB to VREG
quiescent_uA|7|0//15|1|low-power mode, VIN 12 V, VOUT 5 V, TJ 25 C, not switching
iout_max_A|8|1//|1|5 V output, VIN 6 V and above; 0.4 at 2.3 to 3.8 V; 0.8 for 12 V output at VIN 14 V and above''')},
 summary='36 V input automotive buck-boost converter with one inductor and four integrated switches, {out}, 2 MHz, spread spectrum by a pin, ignition wake-up, power good with a delay',
 rows='''vin_abs_max_V|5|-0.3//40|1|VINP, VINL
tj_max_C|5|-40//150|1|recommended operating conditions
switch_high_side_mohm|8|/150/300|1|step-down side; the same on the step-up side
switch_low_side_mohm|8|/150/300|1|step-down side; the same on the step-up side
current_limit_A|8|2/3.5/4.5|1|normal mode|type:peak
current_limit_average_A|8|/2/2.8|1|coil, 4.7 uH
shutdown_uA|6|//3|1|VIN 12 V, TJ 25 C
uvlo_falling_V|9|1.8//2|1|VIN falling; 3.6 to 4 for the 12 V output
ovlo_V|9|36//40|1|VIN rising, switching stops
tsd_C|10|175//210|1|
inductor_uH|6|3.3/4.7/6.2|1|recommended components
clock_kHz|1|/2/|1000|front page, typical; Figure 7-2 on p. 13 over temperature
'''+theta(6,'35.4 19.8 16.8 0.5 16.5 0.9'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ; no setting pin','p. 21 normal mode'),
  output_setting={**divider(.8,'p. 29 eq. 1',8,100),'expr':'TPS55160-Q1, TPS55162-Q1: V_OUT = 0.8 V*(1 + R1/R2), R1 from V_OUT to VOS_FB, R2 from VOS_FB to ground, the sum below 1 Mohm; fixed outputs of the TPS55165-Q1: 5 V with VOS_FB to GND, 12 V with VOS_FB to VREG'}),
 gaps=[NO_ON,('reference_V','printed for the adjustable TPS55160-Q1 and TPS55162-Q1 only; the TPS55165-Q1 has the divider inside'),
  ('quiescent_uA','printed for the TPS55165-Q1 only; the table has no row for the adjustable parts')])
PACKAGE['SILG'] = ('SIL0008G','MicroSiP-8 (SIL0008G)',[3,2.6,1.5],dual(8,1.9,.65,.6,.3,pad=(.6,2.25)),'1.9 0.65 0.6 0.3 2.25')
def b82(m,out,lim,cur): return dict(m=m,rows=f'iout_max_A|4|0//{out}|1|recommended operating conditions\n'+f'current_limit_A|5|{cur}|1|VIN 6 V, TJ 25 C|type:peak (high-side switch)')
for _slug,_out,_cur in (('tps82150',1,'1.7/2.2/2.7'),('tps82140',2,'3/3.5/4')):
    _n = _slug.upper()
    F[_slug] = fam(family=_n,
     parts={_n+'SILR':dict(pkg='SIL',pins='EN VIN GND VOUT VOUT FB PG SS/TR EP',**b82(f'{_out} A',_out,None,_cur))},
     summary='3-17 V input, {m} synchronous step-down power module with the inductor and 90/40 mohm switches inside, output 0.9 to 6 V, 2 MHz with power save mode, 0.8 V reference, soft start and tracking pin, power good',
     rows='''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|4|0.9//6|1|recommended operating conditions
tj_max_C|4|-40//125|1|absolute maximum module temperature, inductor included; 110 for 100 000 h
reference_V|5|785/800/815|0.001|PWM; up to 823 mV in power save mode with 22 uF
clock_kHz|5|/2.0/|1000|1 A, VOUT 1.8 V
on_time_min_ns|8|/80/|1|approximately, by which low outputs lower the frequency
switch_high_side_mohm|5|/90/170|1|VIN 6 V and up; 120 typ at 3 V
switch_low_side_mohm|5|/40/70|1|VIN 6 V and up; 50 typ at 3 V
dropout_resistance_mohm|5|/125/|1|100 % duty, VIN 6 V and up, inductor included; 160 at 3 V
quiescent_uA|5|/20/35|1|no load, not switching
shutdown_uA|5|/1.5/7.4|1|EN low
uvlo_rising_V|5|2.8/2.9/3.0|1|VIN rising
uvlo_falling_V|5|2.6/2.7/2.8|1|VIN falling
soft_start_current_uA|5|2.1/2.5/2.8|1|out of SS/TR
tsd_C|5|/160/|1|temperature rising
'''+theta(4,'58.2 9.4 14.4 0.9 14.2 21.3'),
     equations=dict(clock_setting=noset('No clock pin: the on time follows the input and output voltage for 2 MHz typ','p. 8 equation 1','VIN 12 V, 1 A, 1.8 V out: 2.0 MHz typ in the table'),
      output_setting=divider(.8,'p. 12 eq. 6',1.8,100)))
PACKAGE['SILC'] = ('SIL0008C','MicroSiP-8 (SIL0008C)',[3,2.8,1.33],dual(8,2.2,.65,.5,.4,pad=(1.1,1.9)),'0.5 0.4 2.2 0.65 1.1 1.9')
_p85 = 'EN PG VIN VIN GND GND FB VOUT EP'
F['tps82085'] = fam(family='TPS82084 (2 A) and TPS82085 (3 A)',
 parts={'TPS82084SILR':dict(pkg='SILC',pins=_p85,m='2 A',rows='iout_max_A|4|0//2|1|recommended operating conditions\ncurrent_limit_A|5|/3.6/|1||type:peak (high-side switch)'),
  'TPS82085SILR':dict(pkg='SILC',pins=_p85,m='3 A',rows='iout_max_A|4|0//3|1|recommended operating conditions\ncurrent_limit_A|5|3.7/4.6/5.5|1||type:peak (high-side switch)')},
 summary='2.5-6 V input, {m} synchronous step-down power module with the 0.47 uH inductor and 31/23 mohm switches inside, output 0.8 V to the input, 2.4 MHz with power save mode, 0.8 V reference, power good',
 rows='''vin_V|3|2.5//6|1|recommended operating conditions
vin_abs_max_V|3|-0.3//7|1|EN, PG, VIN, FB, VOUT
tj_max_C|4|-40//125|1|module temperature, recommended operating conditions
reference_V|5|792/800/808|0.001|PWM; up to 817 mV in power save mode with 22 uF
clock_kHz|5|/2.4/|1000|1 A
switch_high_side_mohm|5|/31/56|1|500 mA
switch_low_side_mohm|5|/23/45|1|500 mA
dropout_resistance_mohm|5|/69/|1|100 % duty, inductor included
quiescent_uA|4|/17/25|1|no load, not switching, TJ -40 to 85 C, VIN 2.5 to 5.5 V
shutdown_uA|4|/0.7/5|1|EN low
uvlo_rising_V|4|2.3/2.4/2.5|1|VIN rising
uvlo_falling_V|4|2.1/2.2/2.3|1|VIN falling
tsd_C|4|/150/|1|temperature rising
'''+theta(4,'64.6 30.1 23.5 0.1 23.3 17.2'),
 equations=dict(clock_setting=noset('No clock pin: the on time follows the input and output voltage for 2.4 MHz typ','p. 7 section PWM operation','1 A: 2.4 MHz typ in the table on p. 5'),
  output_setting=divider(.8,'p. 11 eq. 3',1.2,180)),gaps=[NO_ON])
PACKAGE['SIP9'] = ('SIP0009F','MicroSiP-9 (SIP0009F)',[2.9,2.3,1.1],[[f'{c}{n}',n-2,round((i-1)*.8,4),.3,.3] for i,c in enumerate('ABC') for n in (1,2,3)],'0.3 0.8')
_b740 = 'A1=VSEL3 A2=VSEL2 A3=VSEL1 B1=LOAD B2=CTRL B3=EN C1=VOUT C2=GND C3=VIN'
F['tps82740b'] = fam(family='TPS82740A (1.8 to 2.5 V) and TPS82740B (2.6 to 3.3 V)',
 parts={'TPS82740ASIPR':dict(pkg='SIP9',balls=_b740,out='output 1.8 to 2.5 V',rows='vout_V|6|1.8//2.5|1|in 0.1 V steps by three pins; 2 % at 100 mA'),
  'TPS82740BSIPR':dict(pkg='SIP9',balls=_b740,out='output 2.6 to 3.3 V',rows='vout_V|6|2.6//3.3|1|in 0.1 V steps by three pins; 2 % at 100 mA')},
 summary='2.2-5.5 V input, 0.2 A step-down power module with inductor and capacitors inside, {out} in 0.1 V steps by three pins, 360 nA quiescent current, a second output through a load switch',
 rows='''vin_V|4|2.2//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN
iout_max_A|4|//200|0.001|VOUT and LOAD together, VIN at least 0.7 V above VOUT; 100 mA nearer to it
tj_max_C|4|-40//90|1|recommended operating conditions; 125 absolute maximum
clock_kHz|15|//1.7|1000|reached near full load, falls with the load
current_limit_A|5|/430/|0.001|high side and low side, VIN 2.2 to 5.5 V|type:switch
quiescent_uA|5|/360/2300|0.001|CTRL low, not switching; 460 or 500 nA typ switching without load
shutdown_uA|5|/70/|0.001|VIN; 150 at TA 60 C
uvlo_rising_V|5|/2.075/2.15|1|VIN rising
uvlo_falling_V|5|/1.925/2|1|VIN falling
load_switch_ohm|5|/0.6/1.25|1|VOUT to LOAD, 50 mA
theta_ja_K_W|5|/83/|1|board not stated in the sheet
theta_jc_top_K_W|5|/53/|1|board not stated in the sheet
''',
 equations=dict(clock_setting=noset('No clock pin: the frequency follows the load and the input voltage, 1.7 MHz at most','p. 15','full load: up to 1.7 MHz'),
  output_setting=noset('No divider: VSEL3 VSEL2 VSEL1 as a binary number n give 1.8 V + n*0.1 V (TPS82740A) or 2.6 V + n*0.1 V (TPS82740B)','pp. 3-4 output voltage setting table','TPS82740B with 1 1 1: 3.3 V')),
 gaps=[NO_ON,('reference_V','three selection pins set the output; the internal reference is not printed')])
PACKAGE['SIL10D'] = ('SIL0010D','MicroSiP-10 (SIL0010D)',[2.5,2,1.1],dual(10,1.25,.5,.65,.25),'0.65 0.25 1.25 0.5')
_p828 = 'VIN VIN EN PG VOUT VOUT VOUT FB GND GND'
def b828(n,v=None,lim=None,fp=''):
    a,l,d = {1:('1 A','0.47 uH','/115/145'),2:('2 A','0.24 uH','/90/120'),3:('3 A','0.24 uH','/70/95')}[n]
    r = f'iout_max_A|4|0//{n}|1|recommended operating conditions\ncurrent_limit_A|5|{lim or {1:"1.75/2.2/2.75",2:"2.7/3.3/3.9",3:"3.7/4.3/5.0"}[n]}|1||type:peak (high-side switch)\ndropout_resistance_mohm|5|{d}|1|100 % duty, VIN 2.7 V, TJ 25 C, inductor included\n'
    r += 'quiescent_uA|5|/8/|1000|no load, switching, forced PWM' if fp else 'quiescent_uA|5|/4/10|1|no load, not switching'
    if v: r += f'\noutput_V|5|{v}|1|PWM mode'
    else: r += '\nreference_V|5|594/600/606|0.001|PWM mode\nvout_V|4|0.6//4|1|recommended operating conditions'
    return dict(pkg='SIL10D',pins=_p828,m=a,f=l+' inductor and 26/26 mohm switches inside, '+('forced PWM' if fp else 'power save mode'),out=f'{float(v.split("/")[1])} V output' if v else 'output 0.6 to 4 V',rows=r,**({'vout':float(v.split('/')[1])} if v else {}))
_v828 = {1:'1.188/1.2/1.212',2:'1.782/1.8/1.818',3:'2.475/2.5/2.525',4:'3.267/3.3/3.333'}
F['tpsm82822'] = fam(family='TPSM82821 (1 A), TPSM82822 (2 A) and TPSM82823 (3 A)',
 parts={'TPSM82821SILR':b828(1),'TPSM82821ASILR':b828(1,lim='1.7/2.1/2.4',fp='y'),'TPSM828212SILR':b828(1,_v828[2]),'TPSM828214SILR':b828(1,_v828[4]),
  'TPSM82822SILR':b828(2),'TPSM82822ASILR':b828(2,fp='y'),'TPSM828221SILR':b828(2,_v828[1]),'TPSM828222SILR':b828(2,_v828[2]),'TPSM828224SILR':b828(2,_v828[4]),
  'TPSM82823SILR':b828(3),'TPSM82823ASILR':b828(3,fp='y')},
 summary='2.4-5.5 V input, {m} synchronous step-down power module with the {f}, {out}, 4 MHz, power good',
 rows='''vin_V|4|2.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, FB, EN, PG
tj_max_C|4|-40//125|1|recommended operating conditions
clock_kHz|5|/4/|1000|1 A
switch_high_side_mohm|5|/26/|1|
switch_low_side_mohm|5|/26/|1|
shutdown_uA|5|/0.05/0.5|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|2.1/2.2/2.3|1|VIN falling
tsd_C|5|/150/|1|temperature rising
'''+theta(4,'92.6 49.6 27.7 5.8 26.9 -'),
 equations=dict(clock_setting=noset('No clock pin: the on time follows the input and output voltage for 4 MHz typ','p. 7','1 A: 4 MHz typ in the table on p. 5'),
  output_setting={**divider(.6,'p. 12 eq. 5',1.8,100),'expr':'adjustable versions: V_OUT = 0.6 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, no more than 100 kohm; fixed versions have the divider inside, FB tied to V_OUT'}),
 gaps=[NO_ON,('reference_V','printed for the adjustable versions only; in a fixed version the divider is inside')])
_p913 = 'PGND PGND PGND SW PGND PGND PGND PGND PGND VOUT VOUT VOUT VOUT VOUT VOUT PGND PGND VIN PG PSNS NR/SS FB S-CONF EN/SYNC PGND PGND VOUT PGND'
def b913(pin,i,pk,v): return dict(pkg=None,pkgname='B0QFN-28 (RDU0028A)',body=[5.5,4.5,1.9],pins=_p913,m=f'{i} A',rows=f'iout_max_A|4|0//{i}|1|recommended operating conditions\ncurrent_limit_A|6|{pk}|1||type:peak\ncurrent_limit_valley_A|6|/{v}/|1|')
F['tpsm82913'] = fam(family='TPSM82912 (2 A) and TPSM82913 (3 A)',nolands='four corner lands are L-shaped and were not transcribed; see the drawing on p. 36',
 parts={'TPSM82912RDUR':b913('',2,'2.9/3.5/4.0','3.4'),'TPSM82913RDUR':b913('',3,'3.7/4.3/5.1','4.2')},
 summary='3-17 V input, {m} low-noise step-down power module with inductor inside, output 0.8 to 5.5 V, 2.2 or 1 MHz by a resistor and synchronisation, compensation for a second filter with a ferrite bead, 0.8 V reference, noise reduction pin',
 rows='''vin_V|4|3.0//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN, EN/SYNC, PG, S-CONF
vout_V|4|0.8//5.5|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|6|0.792/0.8/0.808|1|
clock_kHz|6|1.98/2.2/2.42|1000|2.2 MHz setting; 0.9 to 1.18 MHz in the 1 MHz setting
clock_range_kHz|6|1//2.2|1000|the two settings
sync_range_kHz|6|1.9//2.42|1000|2.2 MHz setting; 0.86 to 1.2 MHz in the other
on_time_min_ns|6|/35/70|1|VIN 5 V and up, 1 A
switch_high_side_mohm|6|/57/95|1|VIN 5 V and up
switch_low_side_mohm|6|/20/39|1|VIN 5 V and up
quiescent_uA|5|/5/|1000|no load, switching at 1 MHz
shutdown_uA|5|/0.3/70|1|EN low
uvlo_rising_V|5|2.85/2.92/3.0|1|VIN rising
en_threshold_V|5|0.97/1.01/1.04|1|EN/SYNC rising
soft_start_current_uA|5|67.5/75/82.5|1|out of NR/SS
noise_out_uV|6|/13.3/|1|100 Hz to 100 kHz, 5 V to 1.2 V, 2.2 MHz, 220 nF
tsd_C|5|/170/|1|temperature rising
theta_ja_K_W|5|/31.3/|1|JEDEC board; 30.2 on the evaluation board
theta_jc_top_K_W|5|/22.4/|1|
theta_jb_K_W|5|/7.2/|1|
''',
 equations=dict(clock_setting=dict(expr='f_SW is 2.2 MHz or 1 MHz by the step of the resistor from S-CONF to ground, which also sets spread spectrum, output discharge and synchronisation; see the table of the sheet',src='ds',loc='Table 7-1 and p. 19',set_by='resistor',check='2.2 MHz setting: 1.98 to 2.42 MHz in the table on p. 6'),
  output_setting=divider(.8,'p. 24 eq. 6',1.2,4.99)))
PACKAGE['NDW7'] = ('NDW0007A','TO-PMOD-7 (NDW0007A)',[10.16,9.85,4.57],[*[[str(i+1),7.66,round(3.81-1.27*i,4),3.06,.89] for i in range(7)],['8',.355,0,8.54,5.35]],'')
for _s,_n in (('lmz14203',29),('lmz14203h',31),('lmz12003',28),('lmz22005',36)): base.DRAWN.setdefault('NDW0007A',{})[_s] = _n
SIL8E = dict(pkg=None,pkgname='MicroSiP-8 (SIL0008E)',body=[3.5,3.5,1.75])
NO_DRAW = 'the sheet has no drawing of the package, only its body size on the front page'
for _slug,_i,_cur,_low,_ss in (('lmz21700',650,'1.2/1.5/1.9','0.9','2.2/2.5/2.8'),('lmz21701',1000,'1.4/1.8/2.2','1.2','2.5/2.84/3.2')):
    F[_slug] = fam(family=_slug.upper(),nolands=NO_DRAW,
     parts={_slug.upper()+'SILR':dict(SIL8E,pins='SS FB PG VOUT GND VOS EN VIN EP',rows=f'iout_max_A|4|0//{_i}|0.001|recommended operating conditions\ncurrent_limit_A|5|{_cur}|1|TJ 25 C|type:peak (high-side switch)\ncurrent_limit_valley_A|5|/{_low}/|1|low-side switch\nsoft_start_current_uA|5|{_ss}|1|out of SS')},
     summary=f'3-17 V input, {_i/1000:g} A synchronous step-down power module with the 2.2 uH inductor and 82/40 mohm switches inside, output 0.9 to 6 V, power save mode, soft start pin, power good',
     rows='''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|4|0.9//6|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|6|0.7869/0.803/0.8191|1|
switch_high_side_mohm|5|/82/|1|VIN 6 V and up; 120 typ at 3 V
switch_low_side_mohm|5|/40/|1|VIN 6 V and up; 50 typ at 3 V
inductor_uH|5|/2.2/|1|inside the module
inductor_dcr_mohm|5|/92/|1|inside the module
quiescent_uA|5|/17/28|1|no load, not switching; 25 max to 85 C
shutdown_uA|5|/1.5/5|1|EN low; 4 max to 85 C
uvlo_rising_V|5|2.8/2.9/3|1|VIN rising
tsd_C|5|/160/|1|temperature rising
'''+theta(4,'42.6 20.8 9.4 1.5 9.3 1.8'),
     equations=dict(clock_setting=noset('No clock pin: the on time follows the input voltage, and the frequency depends on the output voltage and the load','p. 9 and the frequency curves of section 8.2.3','low outputs run at a lower frequency; the sheet gives curves for each output'),
      output_setting={**divider(.803,'p. 11 eq. 4 with the reference of p. 6; the equation prints 0.8 V',1.8,82)}),
     gaps=[NO_ON,('clock_kHz','given only as curves over the load for each output voltage')])
base.DRAWN['SIL0008G'] = {'lmz10501':29}
F['lmz10501'] = fam(family='LMZ10501',pad='SGND',
 parts={'LMZ10501SILR':dict(pkg='SILG',pins='EN VCON FB SGND VOUT PGND VIN VREF EP',rows='')},
 summary='2.7-5.5 V input, 1 A synchronous step-down power module with the inductor inside, output 0.6 to 3.6 V set by a control voltage from a divider at the 2.35 V reference pin, fixed 2 MHz',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.2//6.0|1|VIN, VREF to SGND
vout_V|1|0.6//3.6|1|front page
iout_max_A|4|0//1000|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
vref_out_V|14|/2.35/|1|the VREF pin; the output is 2.5 times the voltage at VCON
reference_times_gain_V|5|5.7575/5.875/5.9925|1|VIN 5.5 V, VCON 1.44 V
control_gain_ratio|5|2.4375/2.5/2.5750|1|VCON to FB
clock_kHz|5|1.75/2.0/2.25|1000|
on_time_min_ns|5|/50/|1|
current_limit_A|5|1025/1350/|0.001|VCON 1.72 V|type:average output
dropout_resistance_mohm|5|/305/575|1|VIN to VOUT, 200 mA
quiescent_uA|5|/6.5/9.5|1000|VIN 5.5 V, VCON 1.6 V, no load
shutdown_uA|5|/11/18|1|VIN 3.6 V, EN 0.5 V
uvlo_rising_V|5|2.24/2.41/2.64|1|VIN rising
tsd_C|5|/150/|1|temperature rising
'''+theta(4,'45.8 25 9.2 1.5 9.1 25'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2 MHz typ; no setting pin','p. 5 internal oscillator frequency'),
  output_setting=dict(expr='V_OUT = 5.875 V*R_B/(R_B + R_T), R_T (80 to 300 kohm) from VREF to VCON, R_B from VCON to SGND; 5.875 V is the 2.35 V reference times the gain of 2.5',src='ds',loc='p. 14 eq. 3',check=f'R_T 150 k, R_B 66.5 k: {5.875*66.5/216.5:.3f} V (computed)')),gaps=[('reference_V','the output is 2.5 times the voltage at VCON; see vref_out_V and control_gain_ratio')])
F['lmz20502'] = fam(family='LMZ20502',nolands=NO_DRAW,
 parts={'LMZ20502SILR':dict(SIL8E,pkgname='MicroSiP-8 (SIL)',pins='PG EN MODE FB VOUT GND NC VIN EP',rows='')},
 summary='2.7-5.5 V input, 2 A synchronous step-down power module with the inductor inside, output 0.8 to 3.6 V, fixed 3 MHz, power save or forced PWM by a pin, 0.6 V reference, power good',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.2//6|1|VIN
vout_V|4|0.8//3.6|1|recommended operating conditions
iout_max_A|4|0//2|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|6|0.594/0.6/0.606|1|VIN 3.6 V
clock_kHz|6|2.5/3.0/3.2|1000|
on_time_min_ns|6|/50/|1|
current_limit_A|6|2.1/2.7/|1||type:peak switch
quiescent_uA|6|/72/90|1|AUTO mode, not switching; 490 typ, 620 max in forced PWM
shutdown_uA|6|/0.7/1.5|1|VIN 3.6 V, EN at 0 V
uvlo_rising_V|6|/2.5/|1|
uvlo_falling_V|6|/2.3/|1|
tsd_C|6|/159/|1|temperature rising
'''+theta(5,'42.6 20.8 9.4 1.5 9.3 1.8'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 3 MHz typ; no setting pin','p. 6 internal oscillator frequency'),
  output_setting=divider(.6,'p. 17 eq. 1',1.8,100)))
PACKAGE['SIL10A'] = ('SIL0010A','MicroSiP-10 (SIL0010A)',[3.8,3,1.578],[*[[str(i+1),-1.525,round(-1.2+.6*i,4),.65,.3] for i in range(5)],*[[str(10-i),1.525,round(-1.2+.6*i,4),.65,.3] for i in range(5)],['11',-.175,0,.7,2.9]],'3.05 0.6 0.65 0.3 0.7 2.9 0.175')
_p236 = 'GND MODE/SYNC VIN EN PGOOD VOUT FB DNC DNC DNC EP'
_f236 = 'clock_kHz|7|675/750/825|1|VIN 24 V\nsync_range_kHz|7|500//825|1|'
F['lmzm23601'] = fam(family='LMZM23601 (adjustable), LMZM23601V3 (3.3 V) and LMZM23601V5 (5 V)',
 parts={'LMZM23601SILR':dict(pkg='SIL10A',pins=_p236,out='output 1.2 to 15 V, 1 MHz',rows='reference_V|6|0.985/1/1.015|1|VIN 4 to 36 V\nvout_V|5|1.2//15|1|recommended operating conditions\nclock_kHz|7|890/1000/1090|1|VIN 24 V; 800 at 36 V\nsync_range_kHz|7|700//1100|1|VIN below 28 V'),
  'LMZM23601V3SILR':dict(pkg='SIL10A',pins=_p236,vout=3.3,out='3.3 V output, 0.75 MHz',rows='output_V|5|/3.3/|1|1.5 %, VIN 4 to 36 V\n'+_f236),
  'LMZM23601V5SILR':dict(pkg='SIL10A',pins=_p236,vout=5,out='5 V output, 0.75 MHz',rows='output_V|5|/5/|1|1.5 %, VIN 4 to 36 V\n'+_f236)},
 summary='4-36 V input, 1 A synchronous step-down power module with the 10 uH inductor inside, {out} with synchronisation, power save or forced PWM by a pin, power good',
 rows='''vin_V|5|4//36|1|recommended operating conditions
vin_abs_max_V|5|-0.3//40|1|VIN
iout_max_A|5|0//1|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
on_time_min_ns|8|/50/80|1|0.5 A
current_limit_A|7|1.45/1.81/2.2|1|near zero duty|type:peak (high-side switch)
current_limit_valley_A|7|1/1.2/1.43|1|low-side switch
switch_high_side_mohm|8|/220/|1|
switch_low_side_mohm|8|/200/|1|
inductor_uH|8|/10/|1|inside the module
inductor_dcr_mohm|8|/390/|1|inside the module
quiescent_uA|6|/7/|1|VIN pin, not switching, VIN 12 V, VOUT 5 V, TJ 25 C; 48 typ, 80 max more into VOUT
shutdown_uA|6|/1.8/|1|EN at 0 V, VIN 12 V, TJ 25 C
uvlo_rising_V|6|3.1/3.5/3.85|1|VIN rising
tsd_C|8|/155/|1|temperature rising
theta_ja_K_W|5|/45/|1|board not stated in the sheet
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1 MHz typ in the adjustable version and 750 kHz in the fixed ones; an external clock may replace it at MODE/SYNC','p. 7 switching frequency'),
  output_setting={**divider(1.0,'p. 25 eq. 1',5,25.5),'expr':'adjustable version: V_OUT = 1.0 V*(1 + R_FBT/R_FBB), R_FBT from V_OUT to FB, R_FBB from FB to ground, 100 kohm or less together; fixed versions have the divider inside, FB tied to V_OUT'}),
 gaps=[('reference_V','printed for the adjustable version only; in a fixed version the divider is inside')])
def _ron(vout,k,ueq,oeq,tpage): return dict(clock_setting=dict(expr='f = V_OUT/(1.3e-10*R_ON) (Hz, V, ohm), R_ON from VIN to RON, in continuous conduction; t_ON = 1.3e-10*R_ON/V_IN must be 150 ns or more',src='ds',loc=ueq,set_by='resistor',check=f'V_OUT {vout} V, R_ON {k} k: {vout/(1.3e-10*k*1e3)/1e3:.0f} kHz (computed)'),output_setting=divider(.8,oeq,vout,1.07))
NO_RON = [('clock_kHz','the resistor at RON and the output voltage set it (equations.clock_setting); the table has no value'),('clock_range_kHz','the front page says up to 1 MHz; no lower end is printed')]
_ndw = 'VIN RON EN GND SS FB VOUT EP'
for _slug,_mpn,_vin,_abs,_out,_vf,_lim,_max,_eq,_oeq,_th in (
  ('lmz14203','LMZ14203TZX-ADJ/NOPB','6//42','43.5','0.8 to 6 V','0.784/0.804/0.825','3.2/4.2/5.25',None,'p. 16 eq. 13','p. 14 eq. 2','19.3'),
  ('lmz12003','LMZ12003TZX-ADJ/NOPB','4.5//20','25','0.8 to 6 V','0.773/0.793/0.813','3.2/4.2/5.25',None,'p. 14 eq. 10','p. 12 eq. 2','19.3'),
  ('lmz14203h','LMZ14203HTZX/NOPB','6//42','43.5','5 V and up','0.782/0.803/0.822','3.2/4.7/5.5',None,'p. 19 eq. 16','p. 17 eq. 2','16')):
    F[_slug] = fam(family=_slug.upper(),
     parts={_mpn:dict(pkg='NDW7',pins=_ndw,rows='')},
     summary=f'{_vin.replace("//","-")} V input, 3 A synchronous step-down power module with a shielded inductor inside, output {_out}, constant on time by a resistor, to 1 MHz, 0.8 V reference, soft start pin, one-sided TO-PMOD package',
     rows=f'''vin_V|4|{_vin}|1|recommended operating conditions
vin_abs_max_V|3|-0.3//{_abs}|1|VIN, RON to GND
tj_max_C|4|-40//125|1|recommended operating conditions
iout_max_A|1|//3|1|front page
reference_V|5|{_vf}|1|3 A, TJ -40 to 125 C{"; from 10 mA" if _slug.endswith("h") else ""}
on_time_min_ns|{4 if _slug!="lmz14203" else 5}|/150/|1|
off_time_min_ns|{4 if _slug!="lmz14203" else 5}|/260/|1|
current_limit_A|4|{_lim}|1|TJ -40 to 125 C|type:average output
en_threshold_V|4|1.1/1.18/1.25|1|EN rising
quiescent_uA|5|/1/|1000|not switching, FB at 0.86 V
shutdown_uA|5|/25/|1|EN at 0 V
soft_start_current_uA|4|{"8/10/15" if _slug.endswith("h") else "5/8/11"}|1|out of SS
tsd_C|5|/165/|1|temperature rising
theta_ja_K_W|4|/{_th}/|1|{"4-layer board 76 x 76 mm, 1 oz" if _slug.endswith("h") else "4-layer JEDEC board, no air flow"}
theta_jc_top_K_W|4|/1.9/|1|no air flow
''',
     equations=_ron(12 if _slug.endswith('h') else 3.3,249 if _slug.endswith('h') else 61.9,_eq,_oeq,4),gaps=NO_RON)
F['lmz22005'] = fam(family='LMZ22005',pad='PGND',
 parts={'LMZ22005TZX/NOPB':dict(pkg='NDW7',pins='VIN SYNC EN AGND FB SS/TRK VOUT EP',rows='')},
 summary='6-20 V input, 5 A synchronous step-down power module with a shielded inductor inside, output 0.8 to 6 V, 812 kHz with synchronisation from 650 to 950 kHz, 0.796 V reference, soft start and tracking pin, one-sided TO-PMOD package',
 rows='''vin_V|4|6//20|1|recommended operating conditions
vin_abs_max_V|4|-0.3//24|1|VIN to PGND
iout_max_A|1|//5|1|front page
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.776/0.796/0.816|1|3 A, TJ -40 to 125 C
clock_kHz|5|711/812/914|1|free running
sync_range_kHz|5|650//950|1|
current_limit_A|5|5.4//|1|TJ -40 to 125 C|type:average output
en_threshold_V|5|1.1/1.279/1.458|1|EN rising
quiescent_uA|5|/2.6/|1000|not switching, FB at 0.86 V
shutdown_uA|5|/70/|1|EN at 0 V
soft_start_current_uA|5|40/50/60|1|out of SS/TRK
duty_max_ratio|5|/83/|0.01|
tsd_C|5|/165/|1|temperature rising
theta_ja_K_W|4|/19.3/|1|4-layer evaluation board, 60 vias, no air flow
theta_jc_top_K_W|4|/1.9/|1|no air flow
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 812 kHz typ; the SYNC pin takes 650 to 950 kHz','p. 5 free-running oscillator frequency'),
  output_setting=divider(.796,'p. 20 eq. 4 and 5',3.3,1.07)),gaps=[NO_ON])
def pinmap(text):
    """'1,4-5=AGND 2=DNC': the names of all pins in the order of their numbers."""
    out = {}
    for item in text.split():
        nums,name = item.split('=')
        for part in nums.split(','):
            a,_,b = part.partition('-')
            for n in range(int(a),int(b or a)+1):
                if n in out: raise ValueError(f'pin {n} twice')
                out[n] = name
    if sorted(out)!=list(range(1,len(out)+1)): raise ValueError('a pin is missing: '+text)
    return ' '.join(out[n] for n in sorted(out))
def bigmod(pkgname,body,pins): return dict(pkg=None,pkgname=pkgname,body=body,pins=pinmap(pins))
BIGLAND = 'the module has many lands of several sizes; they were not transcribed, see the drawing in the sheet'
NO_IQ = ('quiescent_uA','the sheet prints only the standby current with INH/UVLO at ground (shutdown_uA)')
def rset(k,ref,loc,vout,sign=''):
    r = k/(vout/ref-1)
    return dict(expr=f'V_OUT = {ref} V*(1 + {k} kohm/R_SET), R_SET from VADJ to AGND, SENSE+ to V_OUT; the upper resistor of {k} kohm is inside',src='ds',loc=loc,check=f'V_OUT {vout} V: R_SET = {r:.3f} kohm (computed)')
def rtable(pairs,loc,lead): return dict(expr=f'{lead}; other values by the resistor from RT/CLK to AGND, table of the sheet: '+', '.join(f'{r} kohm {f} kHz' for r,f in pairs),src='ds',loc=loc,set_by='resistor',check=f'{pairs[-1][0]} kohm: {pairs[-1][1]} kHz (table)')
F['lmz31506'] = fam(family='LMZ31506',nolands=BIGLAND,
 parts={'LMZ31506RUQR':dict(bigmod('B1QFN-47 (RUQ0047A)',[15,9,2.95],'1-2,34,45=AGND 3-4,15-16,18-20,22-23,30-32=DNC 5=ISHARE 6=SS/TR 7=STSEL 8-9=INH/UVLO 10-14,17,46=PH 21,24-29,47=VOUT 33=PWRGD 35=RT/CLK 36-38=PGND 39-41=PVIN 42=VIN 43=VADJ 44=SENSE+'),rows='')},
 summary='4.5-14.5 V input (power input from 1.6 V), 6 A step-down power module with inductor and switches inside, output 0.6 to 5.5 V by one resistor, 250 to 780 kHz, synchronisation, current sharing, tracking, power good',
 rows='''vin_V|3|4.5//14.5|1|VIN pin; PVIN 1.6 to 14.5
vin_abs_max_V|2|-0.3//16|1|VIN, PVIN, INH/UVLO
sw_abs_max_V|2|-1//20|1|PH
iout_max_A|3|0//6|1|TA 85 C, natural convection
vout_V|3|0.6//5.5|1|
tj_max_C|2|-40//125|1|absolute maximum
reference_V|11|/0.6/|1|equation 1; 1 % set point at TA 25 C
clock_kHz|4|200/250/300|1|RT/CLK open
clock_range_kHz|11|250//780|1|table 2
sync_range_kHz|4|250//780|1|
current_limit_A|4|/11/|1||type:output overcurrent
shutdown_uA|4|/2/4|1|INH to AGND
uvlo_rising_V|3|/4.0/4.5|1|VIN rising
uvlo_falling_V|3|3.5/3.85/|1|VIN falling
tsd_C|4|160/175/|1|
theta_ja_K_W|3|/13/|1|100 x 100 mm board, 1 oz copper, natural convection
psi_jt_K_W|3|/2.5/|1|the same board
''',
 equations=dict(clock_setting=rtable([(590,330),(261,430),(200,480),(165,530),(140,580),(121,630),(107,680),(95.3,730),(86.6,780)],'p. 11 table 2','RT/CLK open: 250 kHz typ'),output_setting=rset(1.43,.6,'p. 11 eq. 1',1.8)),
 gaps=[NO_ON,NO_IQ])
F['lmz31704'] = fam(family='LMZ31704',nolands=BIGLAND,
 parts={'LMZ31704RVQR':dict(bigmod('B3QFN-42 (RVQ0042A)',[10,10,4.4],'1,11-12,39-40=PVIN 2,23=AGND 3=VIN 4=OCP_SEL 5,9,24=DNC 6=ILIM 7=SYNC_OUT 8=PWRGD 10,13-19,42=PH 20-21,31-33=PGND 22=RT/CLK 25=ISHARE 26=VADJ 27=SENSE+ 28=SS/TR 29=STSEL 30=INH/UVLO 34-38,41=VOUT'),rows='')},
 summary='4.5-17 V input (power input from 2.95 V), 4 A step-down power module with inductor and switches inside, output 0.6 to 5.5 V by one resistor, 200 kHz to 1.2 MHz, synchronisation, current sharing, tracking, power good',
 rows='''vin_V|3|4.5//17|1|VIN pin; PVIN 2.95 to 17
vin_abs_max_V|3|-0.3//20|1|VIN, PVIN
sw_abs_max_V|3|-1.0//20|1|PH
iout_max_A|4|0//4|1|TA 85 C, natural convection
vout_V|3|0.6//5.5|1|
tj_max_C|3|-40//125|1|absolute maximum
reference_V|12|/0.6/|1|equation 1; 1 % set point at TA 25 C
clock_kHz|5|400/500/600|1|169 kohm from RT/CLK to AGND; 200 typ open
clock_range_kHz|3|200//1200|1|recommended operating conditions
sync_range_kHz|5|200//1200|1|
current_limit_A|4|/9/|1|ILIM open; 6 typ with ILIM to AGND|type:output overcurrent
shutdown_uA|5|/2/10|1|INH to AGND
uvlo_rising_V|4|/4/4.5|1|VIN rising
uvlo_falling_V|4|3.5/3.85/|1|VIN falling
tsd_C|5|/175/|1|
theta_ja_K_W|4|/13.3/|1|100 x 100 mm board, 2 oz copper, natural convection
psi_jt_K_W|4|/1.6/|1|the same board
''',
 equations=dict(clock_setting=rtable([(1000,250),(487,300),(90.9,750),(63.4,1000),(169,500)],'p. 12 table 2','RT/CLK open: 200 kHz'),output_setting=rset(1.43,.6,'p. 12 eq. 1',1.8)),
 gaps=[NO_ON,NO_IQ])
F['lmz35003'] = fam(family='LMZ35003',nolands=BIGLAND,
 parts={'LMZ35003RKGR':dict(bigmod('B1QFN-41 (RKG0041A)',[11,9,2.8],'1,4-5,30,32-34,37=AGND 2-3,25=DNC 6-7,21-24,38,41=PH 8-9=GND_PT 10-15,39=VOUT 16-20,40=PGND 26=VIN 27=INH/UVLO 28=SS/TR 29=STSEL 31=RT/CLK 35=PWRGD 36=VADJ'),rows='')},
 summary='7-50 V input, 2.5 A step-down power module with inductor and switches inside, output 2.5 to 15 V by one resistor, 400 kHz to 1 MHz, synchronisation, tracking, power good',
 rows='''vin_V|2|7//50|1|recommended operating conditions
vin_abs_max_V|2|-0.3//65|1|VIN
sw_abs_max_V|2|-0.6//65|1|PH
iout_max_A|3|0//2.5|1|
vout_V|2|2.5//15|1|recommended operating conditions
tj_max_C|2|-40//105|1|absolute maximum
reference_V|14|/0.798/|1|equation 1; 2 % set point at TA 25 C
clock_kHz|4|300/400/500|1|RT/CLK open
clock_range_kHz|2|400//1000|1|recommended operating conditions
sync_range_kHz|4|300//1000|1|
current_limit_A|3|/5.1/|1||type:output overcurrent
shutdown_uA|4|/1.3/4|1|INH to AGND
tsd_C|4|/180/|1|
theta_ja_K_W|3|/14/|1|100 x 100 mm 4-layer board, 1 oz copper, natural convection
psi_jt_K_W|3|/3.3/|1|the same board
''',
 equations=dict(clock_setting=rtable([(1100,500),(549,600),(365,700),(267,800),(215,900),(178,1000)],'p. 16 table 7','RT/CLK open: 400 kHz typ'),
  output_setting=dict(expr='V_OUT = 0.798 V*(1 + R_SET/10 kohm), R_SET from V_OUT to VADJ; the lower resistor of 10 kohm is inside',src='ds',loc='p. 14 eq. 1',check=f'5 V: R_SET = {10*(5/.798-1):.1f} kohm (computed), 52.3 in the table')),
 gaps=[NO_ON,NO_IQ])
F['lmz34002'] = fam(family='LMZ34002',nolands=BIGLAND,
 parts={'LMZ34002RKGR':dict(bigmod('B1QFN-41 (RKG0041A)',[11,9,2.8],'1,4-5,32-34,37=A_VOUT 2-3,25,35=DNC 6-7,21-24,38,41=PH 8-9=VOUT_PT 10-15,39=GND 16-20,40=VOUT 26=VIN 27=INH/UVLO 28=SS 29=STSEL 30=RT 31=CLK 36=VADJ'),rows='')},
 summary='4.5-40 V input, inverting power module with inductor and switches inside, output -3 to -17 V at up to 2 A and 15 W by one resistor, 800 or 500 kHz, synchronisation, adjustable soft start',
 rows='''vin_V|2|4.5//40|1|recommended operating conditions; VIN and the magnitude of VOUT together are limited, see the sheet
vin_abs_max_V|2|-0.3//45|1|VIN, against A_VOUT
iout_max_A|3|0//2|1|VIN 12 V, VOUT -5 V; 15 W at most
tj_max_C|2|-40//105|1|absolute maximum
reference_V|15|/0.798/|1|equation 1; 2 % set point at TA 25 C
clock_kHz|4|700/800/900|1|RT to A_VOUT
clock_range_kHz|20|500//800|1|the two settings of table 5
sync_range_kHz|4|700//900|1|RT short; 400 to 600 with 93.1 kohm
current_limit_A|3|/3/|1||type:output overcurrent
shutdown_uA|4|/1.3/4|1|INH to A_VOUT
tsd_C|4|/180/|1|
theta_ja_K_W|3|/14/|1|100 x 100 mm board, 1 oz copper, natural convection
psi_jt_K_W|3|/3.3/|1|the same board
''',
 equations=dict(clock_setting=dict(expr='RT to A_VOUT: 800 kHz typ; 93.1 kohm from RT to A_VOUT: 500 kHz',src='ds',loc='p. 20 table 5',set_by='resistor',check='0 ohm: 800 kHz, 93.1 kohm: 500 kHz (table)'),
  output_setting=dict(expr='|V_OUT| = 0.798 V*(1 + R_SET/10 kohm), R_SET from GND to VADJ; the other resistor of 10 kohm is inside',src='ds',loc='p. 15 eq. 1',check=f'-5 V: R_SET = {10*(5/.798-1):.1f} kohm (computed), 52.3 in the table')),
 gaps=[NO_ON,NO_IQ])
F['lmz30606'] = fam(family='LMZ30606',nolands=BIGLAND,
 parts={'LMZ30606RKGR':dict(bigmod('B1QFN-39 (RKG)',[11,9,2.8],'1,5,29,33-34=AGND 2-3,15-16,26=DNC 4=RT/CLK 6=SS/TR 7=STSEL 8-14,38=VOUT 17-25,39=PH 27=PWRGD 28=INH/UVLO 30-32=VIN 35=VADJ 36=SENSE+ 37=PGND'),rows='')},
 summary='2.95-6 V input, 6 A step-down power module with inductor and switches inside, output 0.8 to 3.6 V by one resistor, 500 kHz to 2 MHz, synchronisation, tracking, power good',
 rows='''vin_V|3|2.95//6|1|the minimum rises with the output and the frequency
vin_abs_max_V|2|-0.3//7|1|VIN, PWRGD
sw_abs_max_V|2|-0.6//7|1|PH; -2 V below 10 ns
iout_max_A|3|0//6|1|TA 85 C, natural convection
vout_V|3|0.8//3.6|1|
tj_max_C|2|-40//125|1|absolute maximum
clock_kHz|3|400/500/600|1|RT/CLK open
clock_range_kHz|3|500//2000|1|the range of synchronisation; table 4 uses 650 to 1000
sync_range_kHz|3|500//2000|1|
current_limit_A|3|/9/|1||type:output overcurrent
shutdown_uA|3|/70/100|1|INH to AGND
uvlo_rising_V|3|/3.05/3.135|1|VIN rising
uvlo_falling_V|3|2.5/2.75/|1|VIN falling
tsd_C|3|/170/|1|
theta_ja_K_W|2|/12/|1|100 x 100 mm board, 1 oz copper, natural convection
psi_jt_K_W|2|/2.2/|1|the same board
''',
 literal=dict(reference_V=dict(typ=.799,cond='equation 1, printed as a picture; 1 % set point at TA 25 C',src='ds',loc='p. 10 eq. 1',method='table')),
 equations=dict(clock_setting=rtable([(1200,650),(715,750),(348,1000)],'p. 10 table 4','RT/CLK open: 500 kHz typ'),output_setting=rset(1.43,.799,'p. 10 eq. 1',1.8)),
 gaps=[NO_ON,NO_IQ])
F['lmzm33606'] = fam(family='LMZM33606',nolands=BIGLAND,
 parts={'LMZM33606RLXR':dict(bigmod('B3QFN-41 (RLX)',[16,10,4],'1-6,31-33=SW 7=DNC 8,11,23,30,34-35,38,40-41=PGND 9=VCC 10=BIAS_SEL 12=RT 13=SS/TRK 14=NC 15=FB 16,21=AGND 17=PGOOD 18=PGOOD_PU 19=SYNC/MODE 20=EN 22,39=VIN 24-29,36-37=VOUT'),rows='')},
 summary='3.5-36 V input, 6 A synchronous step-down power module with inductor and switches inside, output 1 to 20 V, 350 kHz to 2.2 MHz by a resistor, synchronisation, forced PWM or power save by a pin, tracking, power good',
 rows='''vin_V|6|3.5//36|1|recommended operating conditions
vin_abs_max_V|5|-0.3//42|1|VIN to PGND
iout_max_A|6|0//6|1|recommended operating conditions
vout_V|6|1//20|1|recommended operating conditions
tj_max_C|5|-40//125|1|absolute maximum
reference_V|7|0.987/1.006/1.017|1|
clock_kHz|8|440/500/560|1|RT open
clock_range_kHz|8|350//2200|1|350 to 1200 recommended
current_limit_A|7|/9/|1||type:output overcurrent
shutdown_uA|7|/0.8/10|1|VIN 12 V, EN at 0 V
uvlo_rising_V|7|/3.12/|1|VIN rising, VOUT 2.5 V, no load
uvlo_falling_V|7|/2.62/|1|VIN falling, VOUT 2.5 V, no load
soft_start_current_uA|7|1.8/2/2.2|1|out of SS/TRK
tsd_C|6|/160/|1|
theta_ja_K_W|6|/13.9/|1|75 x 75 mm board, 2 oz copper, natural convection
psi_jt_K_W|6|/1.2/|1|the same board
''',
 equations=dict(clock_setting=dict(expr='f = (1/R_RT + 0.0007)/2.675e-5 (kHz, kohm), R_RT from RT to AGND; RT open: 500 kHz typ',src='ds',loc='p. 20 eq. 3',set_by='resistor',check=f'38.3 kohm: {(1/38.3+.0007)/2.675e-5:.0f} kHz (computed), 1000 in table 6'),
  output_setting=divider(1.006,'p. 16 eq. 1',5,10)),
 gaps=[NO_ON,('quiescent_uA','the sheet prints only the current into BIAS_SEL')])
F['lmr14203'] = fam(family='LMR14203',parts={'LMR14203XMK/NOPB':dict(pkg='DDC',pins='CB GND FB SHDN VIN SW',rows='')},
 summary='4.5-42 V input, 0.3 A step-down converter with an integrated 0.9 ohm switch and an external diode, output 0.765 to 34 V, fixed 1.25 MHz, 0.765 V reference, SOT-23-6 thin',
 rows='''vin_V|3|4.5//42|1|operating conditions|text
vin_abs_max_V|3|-0.3//45|1|VIN|text
sw_abs_max_V|3|-0.3//45|1|SW|text
tj_max_C|3|-40//125|1|operating conditions|text
reference_V|4|0.747/0.765/0.782|1|
clock_kHz|4|0.95/1.25/1.50|1000|FB at 0.5 V; 0.35 MHz typ with FB at 0 V
on_time_min_ns|4|/100/|1|
switch_high_side_mohm|4|/0.9/1.6|1000|
current_limit_A|4|/525/|0.001||type:switch
quiescent_uA|4|/1.30/1.75|1000|on, not switching
shutdown_uA|4|/16/40|1|SHDN at 0 V
duty_max_ratio|4|81/87/|0.01|
theta_ja_K_W|4|/121/|1|board not stated beside the value
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.25 MHz typ; no setting pin','p. 4 switching frequency'),output_setting=divider(.765,'p. 7 eq. 2',5,1)))
F['lmr14010a'] = fam(family='LMR14010A',parts={'LMR14010ADDCR':dict(pkg='DDC',pins='CB GND FB SHDN VIN SW',rows='')},
 summary='4-40 V input (45 V transient), 1 A step-down converter with an integrated 500 mohm switch and an external diode, fixed 700 kHz, pulse skipping at light load, 0.765 V reference, SOT-23-6 thin',
 rows='''vin_V|4|4//40|1|recommended operating conditions
vin_abs_max_V|4|-0.3//45|1|VIN to GND
sw_abs_max_V|4|-1//45|1|SW to GND
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.74/0.765/0.79|1|
clock_kHz|5|550/700/850|1|
switch_high_side_mohm|5|/500/|1|VIN 12 V
current_limit_A|5|/1500/|0.001|VIN 12 V|type:switch
quiescent_uA|5|/30/|1|no load, VIN 12 V, not switching
shutdown_uA|5|/1/3|1|SHDN at 0 V
uvlo_rising_V|5|//4|1|VIN rising
uvlo_falling_V|5|3//|1|VIN falling
en_threshold_V|5|1.05/1.25/1.38|1|SHDN rising
tsd_C|5|/170/|1|
theta_ja_K_W|4|/102/|1|board not stated in the sheet
theta_jc_top_K_W|4|/36.9/|1|board not stated in the sheet
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 700 kHz typ; no setting pin','p. 5 switching frequency'),output_setting=divider(.765,'p. 8 section 6.3.3',5,10)),gaps=[NO_ON])
for _s,_i,_l,_n in (('lmr14050',5,'6.2/7.9/9.7','LMR14050'),('lmr14020',2,'2.5/3.2/3.8','LMR14020')):
    F[_s] = fam(family=_n,pad='GND',parts={_n+'SDDAR':dict(pkg='DDA8',pins='BOOT VIN EN RT/SYNC FB SS GND SW EP',m=f'{_i} A',rows=f'iout_max_A|1|//{_i}|1|front page|text\ncurrent_limit_A|5|{_l}|1|VIN 12 V, TA 25 C|type:peak (high-side switch)')},
     summary='4-40 V input, {m} step-down converter with an integrated 90 mohm switch and an external diode, output 0.8 to 28 V, 200 kHz to 2.5 MHz by a resistor, synchronisation, 40 uA quiescent current, external soft start, 0.75 V reference',
     rows='''vin_V|4|4//40|1|recommended operating conditions
vin_abs_max_V|4|-0.3//44|1|VIN, EN to GND
sw_abs_max_V|4|-3//44|1|SW to GND
vout_V|4|0.8//28|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.735/0.750/0.765|1|TJ -40 to 125 C; 0.744 to 0.756 at 25 C
clock_kHz|6|400/500/600|1|49.9 kohm
clock_range_kHz|4|200//2500|1|RT mode, recommended operating conditions
sync_range_kHz|4|250//2300|1|recommended operating conditions
on_time_min_ns|6|/75/|1|VIN 12 V, 1 A
switch_high_side_mohm|5|/90/180|1|VIN 12 V
quiescent_uA|5|/40/|1|not switching, TA 25 C
shutdown_uA|5|/1.0/3.0|1|EN at 0 V, TA 25 C
uvlo_rising_V|5|3.5/3.7/3.9|1|VIN rising
en_threshold_V|5|1.05/1.20/1.38|1|EN
soft_start_current_uA|5|/3/|1|TA 25 C, out of SS
tsd_C|5|/170/|1|
'''+theta(5,'43.2 52.1 16.4 5.2 16.4 7.8'),
     equations=dict(clock_setting=dict(expr='R_T = 32537*f^-1.045 (kohm, kHz), R_T from RT/SYNC to GND',src='ds',loc='p. 12 eq. 5',set_by='resistor',check=f'500 kHz: {32537*500**-1.045:.1f} kohm (computed), 49.9 in the table on p. 6'),output_setting=divider(.75,'p. 11 eq. 1',5,17.8)))
F['lmr12010'] = fam(family='LMR12010',
 parts={'LMR12010XMK/NOPB':dict(pkg='DDC',pins='BOOST GND FB EN VIN SW',out='1.6 MHz',rows='clock_kHz|5|1.2/1.6/1.9|1000|\nduty_max_ratio|5|85/92/|0.01|\nduty_min_ratio|5|/2/|0.01|'),
  'LMR12010YMK/NOPB':dict(pkg='DDC',pins='BOOST GND FB EN VIN SW',out='3 MHz',rows='clock_kHz|5|2.2/3.0/3.6|1000|\nduty_max_ratio|5|78/85/|0.01|\nduty_min_ratio|5|/8/|0.01|')},
 summary='3-20 V input, 1 A step-down converter with an integrated 300 mohm switch and an external diode, fixed {out}, current mode with internal compensation, 0.8 V reference, SOT-23-6 thin',
 rows='''vin_V|4|3//20|1|recommended operating ratings|text
vin_abs_max_V|4|-0.5//24|1|VIN|text
sw_abs_max_V|4|-0.5//24|1|SW|text
iout_max_A|1|//1|1|front page|text
tj_max_C|4|-40//125|1|recommended operating ratings|text
theta_ja_K_W|4|/118/|1|3 x 3 in 4-layer board, 2 oz, still air; 204 on a 2-layer board|text
reference_V|5|0.784/0.800/0.816|1|
switch_high_side_mohm|5|/300/600|1|BOOST to SW 3 V
current_limit_A|5|1.2/1.7/2.5|1|BOOST to SW 3 V|type:switch
quiescent_uA|5|/1.5/2.5|1000|switching
shutdown_uA|5|/30/|0.001|EN at 0 V
uvlo_rising_V|5|/2.74/2.90|1|VIN rising
uvlo_falling_V|5|2.0/2.3/|1|VIN falling
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.6 MHz typ (LMR12010X) or 3 MHz typ (LMR12010Y); no setting pin','p. 5 switching frequency'),output_setting=divider(.8,'p. 18 section 8.2.1.8',3.3,10)),
 gaps=[('on_time_min_ns','the sheet prints a minimum duty cycle instead (duty_min_ratio)')])
base.DRAWN['NGG0006A']['lmr10510'] = 29
F['lmr10510'] = fam(family='LMR10510',pad='GND',
 parts={'LMR10510XMF/NOPB':dict(pkg='DBV5',pins='SW GND FB EN VIN',out='1.6 MHz',f='SOT-23-5',rows='clock_kHz|5|1.2/1.6/1.95|1000|\nquiescent_uA|5|/3.3/5|1000|switching, FB at 0.55 V\nduty_max_ratio|5|86/94/|0.01|\nduty_min_ratio|5|/5/|0.01|\nswitch_high_side_mohm|5|/130/195|1|SOT-23\ntheta_ja_K_W|5|/118/|1|no air flow\ntheta_jc_K_W|5|/80/|1|'),
  'LMR10510YMF/NOPB':dict(pkg='DBV5',pins='SW GND FB EN VIN',out='3 MHz',f='SOT-23-5',rows='clock_kHz|5|2.25/3.0/3.75|1000|\nquiescent_uA|5|/4.3/6.5|1000|switching, FB at 0.55 V\nduty_max_ratio|5|82/90/|0.01|\nduty_min_ratio|5|/7/|0.01|\nswitch_high_side_mohm|5|/130/195|1|SOT-23\ntheta_ja_K_W|5|/118/|1|no air flow\ntheta_jc_K_W|5|/80/|1|'),
  'LMR10510YSDX/NOPB':dict(pkg='NGG',pins='FB GND SW VIND VINA EN EP',out='3 MHz',f='WSON-6',rows='clock_kHz|5|2.25/3.0/3.75|1000|\nquiescent_uA|5|/4.3/6.5|1000|switching, FB at 0.55 V\nduty_max_ratio|5|82/90/|0.01|\nduty_min_ratio|5|/7/|0.01|\nswitch_high_side_mohm|5|/150/|1|WSON\ntheta_ja_K_W|5|/80/|1|no air flow\ntheta_jc_K_W|5|/18/|1|')},
 summary='3-5.5 V input, 1 A step-down converter with an integrated P-channel switch and an external diode, fixed {out}, current mode with internal compensation, 0.6 V reference, {f}',
 rows='''vin_V|4|3//5.5|1|recommended operating ratings|text
vin_abs_max_V|4|-0.5//7|1|VIN|text
sw_abs_max_V|4|-0.5//7|1|SW|text
iout_max_A|1|//1|1|front page|text
tj_max_C|4|-40//125|1|recommended operating ratings|text
reference_V|5|0.588/0.600/0.612|1|
current_limit_A|5|1.2/1.75/|1|VIN 3.3 V|type:switch
shutdown_uA|5|/30/|0.001|EN at 0 V
uvlo_rising_V|5|/2.73/2.90|1|VIN rising
uvlo_falling_V|5|1.85/2.3/|1|VIN falling
tsd_C|5|/165/|1|
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.6 MHz typ (LMR10510X) or 3 MHz typ (LMR10510Y); no setting pin','p. 5 switching frequency'),output_setting=divider(.6,'p. 15 section 9.2.1.6',1.8,10)),
 gaps=[('on_time_min_ns','the sheet prints a minimum duty cycle instead (duty_min_ratio)')])
F['lmr10530'] = fam(family='LMR10530',pad='SGND',
 parts={f'LMR10530{v}SDX/NOPB':dict(pkg=None,pkgname='WSON-10 (DSC0010A)',body=[3,3,.8],lands=dual(10,2.8,.5,.6,.25,pad=(1.6,2)),landsloc='p. 33 DSC0010A recommended land pattern, turned to pin 1 upper left',pins='VINC EN SGND NC FB PGND SW SW VIND VIND EP',out=o,rows=r) for v,o,r in (
  ('X','1.5 MHz','clock_kHz|5|1.1/1.5/1.95|1000|\nquiescent_uA|5|/3.2/5|1000|switching, FB at 0.55 V\nduty_max_ratio|5|86/95/|0.01|\nduty_min_ratio|5|/5/|0.01|'),
  ('Y','3 MHz','clock_kHz|5|2.25/3.0/3.75|1000|\nquiescent_uA|5|/4.3/6.5|1000|switching, FB at 0.55 V\nduty_max_ratio|5|80/90/|0.01|\nduty_min_ratio|5|/7/|0.01|'))},
 summary='3-5.5 V input, 3 A step-down converter with an integrated 58 mohm P-channel switch and an external diode, fixed {out}, current mode with internal compensation, 0.6 V reference',
 rows='''vin_V|4|3//5.5|1|recommended operating ratings|text
vin_abs_max_V|4|-0.5//7|1|VINC, VIND|text
sw_abs_max_V|4|-0.5//7|1|SW|text
iout_max_A|1|//3|1|front page|text
tj_max_C|4|-40//125|1|recommended operating ratings|text
reference_V|5|0.588/0.600/0.612|1|
switch_high_side_mohm|5|/58/90|1|
current_limit_A|5|3.4/4.4/|1||type:switch
shutdown_uA|5|/300/|0.001|EN at 0 V
uvlo_rising_V|5|/2.70/2.90|1|VIN rising
uvlo_falling_V|5|1.85/2.35/|1|VIN falling
tsd_C|5|/165/|1|
theta_ja_K_W|5|/53/|1|no air flow
theta_jc_K_W|5|/12/|1|
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ (LMR10530X) or 3 MHz typ (LMR10530Y); no setting pin','p. 5 switching frequency'),output_setting=divider(.6,'p. 19 section 8.2.1.6',1.8,10)),
 gaps=[('on_time_min_ns','the sheet prints a minimum duty cycle instead (duty_min_ratio)')])
F['lmr23610'] = fam(family='LMR23610',pad='AGND',parts={'LMR23610ADDAR':dict(pkg='DDA8',pins='SW BOOT VCC FB EN/SYNC AGND VIN PGND EP',rows='')},
 summary='4-36 V input, 1 A synchronous step-down converter with integrated 185/105 mohm switches, output 1 to 28 V, 400 kHz with synchronisation from 200 kHz to 2.2 MHz, pulse skipping at light load, internal compensation and soft start, 1 V reference',
 rows='''vin_V|4|4//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//42|1|VIN to PGND
vout_V|4|1//28|1|recommended operating conditions
iout_max_A|4|0//1|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.98/1/1.02|1|TJ -40 to 125 C; 0.985 to 1.015 at 25 C
clock_kHz|6|340/400/460|1|
sync_range_kHz|6|200//2200|1|EN/SYNC
on_time_min_ns|6|/60/90|1|
off_time_min_ns|6|/100/|1|
current_limit_A|5|1.4/2/2.6|1||type:peak inductor
current_limit_valley_A|5|1/1.5/2.1|1|low side
switch_high_side_mohm|5|/185/|1|VIN 12 V, 1 A
switch_low_side_mohm|5|/105/|1|VIN 12 V, 1 A
quiescent_uA|5|/75/|1|not switching, VIN 12 V, FB at 1.1 V
shutdown_uA|5|/2/4|1|EN at 0 V, VIN 12 V
uvlo_rising_V|5|3.3/3.7/3.9|1|VIN rising
uvlo_falling_V|5|2.9/3.3/3.5|1|VIN falling
en_threshold_V|5|1.4/1.55/1.7|1|EN/SYNC rising
vcc_V|5|/4.1/|1|
tsd_C|5|162/170/178|1|
theta_ja_K_W|5|/42.0/|1|the other rows of this table look misplaced in the sheet and are left out
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 400 kHz typ; an external clock of 200 kHz to 2.2 MHz may be coupled into EN/SYNC','p. 6 default switching frequency'),output_setting=divider(1.0,'p. 11 eq. 1',5,22.1)))
F['lmr33640'] = fam(family='LMR33640',pad='AGND',parts={f'LMR33640{v}DDAR':dict(pkg='DDA8J',pins='PGND VIN EN PG FB VCC BOOT SW EP',out=o,rows=r) for v,o,r in (('A','400 kHz','clock_kHz|7|340/400/460|1|'),('D','1 MHz','clock_kHz|7|860/1000/1140|1|'))},
 summary='3.8-36 V input, 4 A synchronous step-down converter with integrated 95/66 mohm switches, output 1 to 24 V, fixed {out}, pulse skipping at light load, internal compensation and soft start, 1 V reference, power good',
 rows='''vin_V|5|3.8//36|1|recommended operating conditions
vin_abs_max_V|5|-0.3//38|1|VIN to PGND
vout_V|5|1//24|1|recommended operating conditions
iout_max_A|5|0//4|1|recommended operating conditions
tj_max_C|5|-40//125|1|temperature range of the recommended operating conditions
reference_V|6|0.985/1/1.015|1|
on_time_min_ns|7|/75/108|1|
off_time_min_ns|7|/50/85|1|
current_limit_A|6|4.8/5.5/6.2|1||type:peak (high-side switch)
current_limit_valley_A|6|3.9/4.5/5|1|low side
switch_high_side_mohm|7|/95/160|1|
switch_low_side_mohm|7|/66/110|1|
quiescent_uA|6|/24/34|1|not switching, FB at 1.2 V
shutdown_uA|6|/5/10|1|EN at 0 V
en_threshold_V|6|1.2/1.231/1.26|1|EN rising
vcc_V|6|4.75/5/5.25|1|VIN 6 to 36 V
tsd_C|8|/165/|1|
'''+theta(6,'42.9 54 13.6 4.3 13.8 4.3'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 400 kHz typ (LMR33640A) or 1 MHz typ (LMR33640D); no setting pin','p. 7 switching frequency'),output_setting=divider(1.0,'p. 20 eq. 3',5,24.9)))
F['lmr36520'] = fam(family='LMR36520',pad='GND',parts={f'LMR36520{v}DDAR':dict(pkg='DDA8',pins='PGND VIN EN PG FB VCC BOOT SW EP',out=o,rows=r) for v,o,r in (('A','pulse skipping at light load','quiescent_uA|6|/26/36|1|EN at 3.3 V, not switching'),('FA','forced PWM',''))},
 summary='4.2-65 V input (70 V transient), 2 A synchronous step-down converter with integrated 245/165 mohm switches, output 1 to 28 V, fixed 400 kHz, {out}, internal compensation and soft start, 1 V reference, power good',
 rows='''vin_V|5|4.2//65|1|recommended operating conditions
vin_abs_max_V|5|-0.3//70|1|VIN to PGND
sw_abs_max_V|5|-0.3//70.3|1|SW to PGND
vout_V|5|1//28|1|recommended operating conditions
iout_max_A|5|0//2|1|recommended operating conditions
tj_max_C|5|-40//150|1|absolute maximum; the limits of the tables hold to 125
reference_V|6|0.985/1/1.015|1|
clock_kHz|7|340/400/460|1|
on_time_min_ns|7|/92/|1|
off_time_min_ns|7|/80/102|1|
current_limit_A|6|2.4/3/3.6|1||type:peak (high-side switch)
current_limit_valley_A|6|1.8/2.3/2.8|1|low side
switch_high_side_mohm|7|/245/465|1|0.5 A
switch_low_side_mohm|7|/165/310|1|0.5 A
shutdown_uA|6|/5.3/|1|EN at 0 V
en_threshold_V|6|1.157/1.231/1.3|1|EN rising
vcc_V|6|4.75/5/5.25|1|VIN 6 to 65 V
tsd_C|8|/170/|1|
'''+theta(6,'42.9 54 13.6 4.3 13.8 4.3'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 400 kHz typ; no setting pin','p. 7 internal oscillator frequency'),output_setting=divider(1.0,'p. 18 eq. 3',5,24.9)),
 gaps=[('quiescent_uA','printed for the variant with pulse skipping only')])
def b365(v=None): return dict(pkg=None,pkgname='VQFN-HR-9 (RPE0009B)',body=[2,2,1],pins='RT PGOOD EN/UVLO VIN SW BOOT VCC '+('VOUT/BIAS' if v else 'FB')+' GND',out=f'{v} V output' if v else 'adjustable output',**({'vout':v} if v else {}),
  rows=('output_V|7|3.25/3.3/3.34|1|forced PWM' if v==3.3 else 'output_V|7|4.93/5/5.07|1|forced PWM')+'\nquiescent_uA|6|0.8/1.2/1.7|1|VIN pin, not switching, VIN 24 V; 14 min, 18 typ, 22 max more into VOUT/BIAS' if v else 'reference_V|7|0.985/1/1.01|1|forced PWM\nquiescent_uA|6|14/18/22|1|not switching, VIN 24 V, FB at 1.05 V')
F['lmr36506'] = fam(family='LMR36506',nolands='the corner lands are L-shaped and were not transcribed; see the drawing on p. 45',
 parts={'LMR36506RRPER':b365(),'LMR36506R3RPER':b365(3.3),'LMR36506R5RPER':b365(5)},
 summary='3.6-65 V input (70 V transient), 0.6 A synchronous step-down converter with integrated 560/280 mohm switches, {out}, 200 kHz to 2.2 MHz by a resistor, pulse skipping at light load, internal compensation and soft start, 1 V reference, power good, 2 x 2 mm',
 rows='''vin_V|5|3.6//65|1|recommended operating conditions, after start
vin_abs_max_V|5|-0.3//70|1|VIN to GND
sw_abs_max_V|5|-0.3//70.3|1|SW to GND
iout_max_A|5|0//0.6|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
clock_kHz|8|0.34/0.4/0.46|1000|39.2 kohm; 1 MHz with RT to VCC, 2.2 MHz with RT to GND
clock_range_kHz|5|0.2//2.2|1000|recommended operating conditions
on_time_min_ns|8|40/57/80|1|VIN 24 V, 0.6 A
current_limit_A|7|0.87/1/1.11|1|short circuit, high side|type:peak (high-side switch)
current_limit_valley_A|7|0.6/0.7/0.752|1|low side
switch_high_side_mohm|7|/560/920|1|0.3 A
switch_low_side_mohm|7|/280/460|1|0.3 A
shutdown_uA|6|/1/1.6|1|EN at 0 V, VIN 24 V
uvlo_rising_V|6|/3.4/3.5|1|VIN rising
uvlo_falling_V|6|2.45/3.0/|1|VIN falling
en_threshold_V|6|1.16/1.263/1.36|1|EN rising
vcc_V|7|3.125/3.15/3.22|1|
tsd_C|9|158/168/180|1|
'''+theta(6,'84.4 47.5 26.1 0.9 25.9 -'),
 equations=dict(clock_setting=dict(expr='RT to VCC: 1 MHz; RT to GND: 2.2 MHz; a resistor from RT to GND sets 200 kHz to 2.2 MHz by the curve of figure 7-4, no formula in the sheet',src='ds',loc='p. 14 table 7-1',set_by='resistor',check='39.2 kohm: 0.4 MHz typ in the table on p. 8'),
  output_setting=noset('Fixed output versions have the divider inside, VOUT/BIAS tied to V_OUT; the adjustable one: V_OUT = 1.0 V*(1 + R_FBT/R_FBB), R_FBT from V_OUT to FB, R_FBB from FB to GND','p. 30 eq. 6','V_OUT 5 V, R_FBB 24.9 kohm: R_FBT 99.6 kohm (computed)')),
 gaps=[('reference_V','printed for the adjustable version only; in a fixed version the divider is inside')])
F['lmr38020'] = fam(family='LMR38020',pad='GND',parts={f'LMR38020{v}DDAR':dict(pkg='DDA8',pins='GND EN VIN RT/SYNC FB PG BOOT SW EP',out=o,rows=r) for v,o,r in (
  ('S','pulse skipping at light load, spread spectrum','quiescent_uA|5|/40/|1|EN at 3.3 V, not switching'),('F','forced PWM',''),('FS','forced PWM, spread spectrum',''))},
 summary='4.2-80 V input (85 V transient), 2 A synchronous step-down converter with integrated 303/133 mohm switches, output 1 to 75 V, 200 kHz to 2.2 MHz by a resistor, synchronisation, {out}, internal compensation and soft start, 1 V reference, power good',
 rows='''vin_V|4|4.2//80|1|recommended operating conditions; 3.8 once running
vin_abs_max_V|4|-0.3//85|1|VIN to PGND
sw_abs_max_V|4|-0.3//85|1|SW to PGND
vout_V|4|1//75|1|recommended operating conditions
iout_max_A|4|0//2|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
reference_V|5|0.985/1/1.015|1|forced PWM
clock_kHz|5|430/525/650|1|49.9 kohm
clock_range_kHz|4|200//2200|1|recommended operating conditions
sync_range_kHz|4|300//2100|1|recommended operating conditions
on_time_min_ns|5|/80/131|1|VIN 24 V, 1 A
current_limit_A|5|2.6/3.2/3.8|1||type:peak (high-side switch)
current_limit_valley_A|5|1.8/2.3/2.8|1|low side
switch_high_side_mohm|5|/303/|1|
switch_low_side_mohm|5|/133/|1|
shutdown_uA|5|/3/10|1|EN at 0 V
en_threshold_V|5|1.1/1.25/1.4|1|EN rising
tsd_C|6|/163/|1|
'''+theta(5,'42.9 54 13.6 4.3 13.8 4.3'),
 equations=dict(clock_setting=dict(expr='R_T = 30970*f^-1.027 (kohm, kHz), R_T from RT/SYNC to GND',src='ds',loc='p. 11 eq. 2',set_by='resistor',check=f'525 kHz: {30970*525**-1.027:.1f} kohm (computed), 49.9 in the table on p. 5'),output_setting=divider(1.0,'p. 11 eq. 1',5,24.9)),
 gaps=[('quiescent_uA','printed for the variant with pulse skipping only')])
F['lmr51420'] = fam(family='LMR51420',parts={f'LMR51420{v}DDCR':dict(pkg='DDC',pins='GND SW VIN FB EN CB',out=o,rows=r) for v,o,r in (
  ('X','500 kHz, pulse skipping at light load','clock_kHz|5|450/500/560|1|\nquiescent_uA|5|/40/65|1|EN at 3 V, not switching'),
  ('Y','1.1 MHz, pulse skipping at light load','clock_kHz|5|0.95/1.1/1.25|1000|\nquiescent_uA|5|/40/65|1|EN at 3 V, not switching'),
  ('XF','500 kHz, forced PWM','clock_kHz|5|450/500/560|1|'),('YF','1.1 MHz, forced PWM','clock_kHz|5|0.95/1.1/1.25|1000|'))},
 summary='4.5-36 V input, 2 A synchronous step-down converter with integrated 120/70 mohm switches, output from 0.6 V, fixed {out}, internal compensation and soft start, 0.6 V reference, SOT-23-6 thin',
 rows='''vin_V|4|4.5//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN
sw_abs_max_V|4|-0.3//38|1|SW
iout_max_A|4|/2/|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
reference_V|5|0.591/0.6/0.609|1|
on_time_min_ns|5|/70/|1|VIN 12 V, 2 A
off_time_min_ns|5|/150/|1|VIN 4.5 V
current_limit_A|5|2.7/3.5/5.1|1||type:peak (high-side switch)
current_limit_valley_A|6|1.7/2.5/3.4|1|low side
switch_high_side_mohm|5|/0.12/|1000|TJ 25 C
switch_low_side_mohm|5|/0.07/|1000|TJ 25 C
shutdown_uA|5|/3/15|1|EN at 0 V
uvlo_rising_V|5|/3.89/4.5|1|VIN rising
uvlo_falling_V|5|3.35/3.58/|1|VIN falling
en_threshold_V|5|1.1/1.227/1.36|1|EN rising
tsd_C|6|/163/|1|
'''+theta(5,'107.8 52.4 23.3 9.3 23.0 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ (LMR51420X) or 1.1 MHz typ (LMR51420Y); no setting pin','p. 5 switching frequency'),output_setting=divider(.6,'p. 17 eq. 9',5,13.7)),
 gaps=[('quiescent_uA','printed for the variants with pulse skipping only')])
PACKAGE['DRR12G'] = ('DRR0012G','WSON-12 (DRR0012G)',[3,3,.8],dual(12,2.78,.5,.62,.25,pad=(1.3,2.5)),'0.62 0.25 2.78 0.5 1.3 2.5')
_p514 = 'SW SW SW BOOT PG RT FB AGND EN VIN VIN VIN EP'
_i5,_i4 = 'iout_max_A|4|0//5|1|recommended operating conditions\ncurrent_limit_A|5|6.4/8/9.6|1||type:peak (high-side switch)\ncurrent_limit_valley_A|5|/5/|1|low side','iout_max_A|4|0//4|1|recommended operating conditions\ncurrent_limit_A|5|5.5/6.5/7.5|1||type:peak (high-side switch)\ncurrent_limit_valley_A|5|/4/|1|low side'
_iq5 = '\nquiescent_uA|5|/25/|1|EN at 3.3 V, not switching'
F['lmr51450'] = fam(family='LMR51440 (4 A) and LMR51450 (5 A)',pad='PGND',
 parts={'LMR51440SDRRR':dict(pkg='DRR12G',pins=_p514,m='4 A',out='pulse skipping at light load, spread spectrum',rows=_i4+_iq5),'LMR51450SDRRR':dict(pkg='DRR12G',pins=_p514,m='5 A',out='pulse skipping at light load, spread spectrum',rows=_i5+_iq5),
  'LMR51450FNDRRR':dict(pkg='DRR12G',pins=_p514,m='5 A',out='forced PWM',rows=_i5)},
 summary='4-36 V input, {m} synchronous step-down converter with integrated 78/45 mohm switches, output 0.8 to 28 V, 200 kHz to 1.1 MHz by a resistor, {out}, internal compensation and soft start, 0.8 V reference, power good',
 rows='''vin_V|4|4.0//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN to PGND
sw_abs_max_V|4|-0.3//38|1|SW to PGND
vout_V|4|0.8//28|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
reference_V|5|0.792/0.8/0.808|1|TJ 25 C
clock_kHz|6|450/500/550|1|RT open; 495 typ with 31.6 kohm, 1000 with 14.3 kohm or RT to ground
clock_range_kHz|4|200//1100|1|recommended operating conditions
on_time_min_ns|6|/75/|1|VIN 24 V, 1 A
switch_high_side_mohm|6|/78/|1|
switch_low_side_mohm|6|/45/|1|
shutdown_uA|5|/3/6|1|EN at 0 V, VIN 24 V
uvlo_rising_V|5|//3.9|1|VIN rising
uvlo_falling_V|5|3.4//|1|VIN falling
en_threshold_V|5|1.1/1.25/1.4|1|EN rising
tsd_C|6|/160/|1|
'''+theta(5,'47.4 44.6 20.7 0.7 20.7 6.3'),
 equations=dict(clock_setting=dict(expr='R_T = 30542*f^-1.108 (kohm, kHz), R_T from RT to AGND; RT open: 500 kHz typ, RT to ground: 1 MHz typ',src='ds',loc='p. 14 eq. 2',set_by='resistor',check=f'495 kHz: {30542*495**-1.108:.1f} kohm (computed), 31.6 in the table on p. 6'),output_setting=divider(.8,'p. 21 eq. 8',5,19.1)),
 gaps=[('quiescent_uA','printed for the variants with pulse skipping only')])
_l1,_l06 = 'iout_max_A|4|//1|1|recommended operating conditions\ncurrent_limit_A|6|1.25/1.6/1.95|1||type:peak (high-side switch)\ncurrent_limit_valley_A|6|0.9/1.1/1.3|1|low side, TJ -40 to 105 C','iout_max_A|4|//0.6|1|recommended operating conditions\ncurrent_limit_A|6|0.8/1.1/1.4|1||type:peak (high-side switch)\ncurrent_limit_valley_A|6|0.62/0.8/0.98|1|low side'
_pfm,_fpw = '\nquiescent_uA|5|/26.5/40|1|EN at 3 V, not switching','\nquiescent_uA|5|/420/|1|EN at 3 V, forced PWM'
_fx,_fy = '\nclock_kHz|5|340/400/460|1|','\nclock_kHz|5|0.935/1.1/1.265|1000|'
F['lmr51610'] = fam(family='LMR51606 (0.6 A) and LMR51610 (1 A)',
 parts={f'LMR516{c}{v}DBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',m=m,out=o,rows=l+r) for c,v,m,o,l,r in (
  ('10','X','1 A','400 kHz, pulse skipping at light load',_l1,_pfm+_fx),('10','XF','1 A','400 kHz, forced PWM',_l1,_fpw+_fx),('10','Y','1 A','1.1 MHz, pulse skipping at light load',_l1,_pfm+_fy),
  ('06','X','0.6 A','400 kHz, pulse skipping at light load',_l06,_pfm+_fx),('06','Y','0.6 A','1.1 MHz, pulse skipping at light load',_l06,_pfm+_fy))},
 summary='4-65 V input (70 V transient), {m} synchronous step-down converter with integrated 0.7/0.36 ohm switches, output 0.8 to 28 V, fixed {out}, internal compensation and soft start, 0.8 V reference, SOT-23-6',
 rows='''vin_V|4|4//65|1|recommended operating conditions
vin_abs_max_V|4|-0.3//70|1|VIN to GND
sw_abs_max_V|4|-0.3//70|1|SW to GND
vout_V|4|0.8//28|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
reference_V|5|0.788/0.8/0.812|1|
on_time_min_ns|5|/80/|1|VIN 12 V, 0.1 A
off_time_min_ns|6|/200/|1|VIN 5 V
switch_high_side_mohm|5|/0.7/|1000|VIN 12 V, TJ 25 C
switch_low_side_mohm|5|/0.36/|1000|VIN 12 V, TJ 25 C
shutdown_uA|5|/0.8/3|1|EN at 0 V
uvlo_rising_V|5|/3.82/4|1|VIN rising
uvlo_falling_V|5|3.4/3.56/|1|VIN falling
en_threshold_V|5|1.1/1.227/1.36|1|EN rising
tsd_C|6|/165/|1|
'''+theta(5,'147.8 71.1 36.6 14.2 36.4 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 400 kHz typ (X versions) or 1.1 MHz typ (Y versions); no setting pin','p. 5 switching frequency'),output_setting=divider(.8,'p. 18 eq. 7',5,19.1)))
def b436(i,v,ch=None):
    """One LMR436x0 orderable: i the output current, v the output of the fixed setting, ch for the MODE/SYNC variant."""
    out,iq = {3.3:('3.27/3.3/3.33','/1.2/2.2'),5:('4.94/5.00/5.06','/1.6/3')}[v]
    return dict(pkg=None,pkgname='VQFN-HR-9 (RPE0009A)',body=[2,2,1],pins=('MODE/SYNC' if ch else 'RT')+' PGOOD EN/UVLO VIN SW BOOT VCC VOUT/FB GND',vout=v,
     out=f'{v} V output, or adjustable with a divider',f='fixed 1 MHz with synchronisation' if ch else '200 kHz to 2.2 MHz by a resistor',m=f'{i} A',
     rows=f'output_V|6|{out}|1|FPWM mode, VIN {"3.6" if v==3.3 else "5.5"} to 36 V\nreference_V|6|0.99/1.00/1.01|1|adjustable setting, FPWM mode\nquiescent_uA|6|{iq}|1|current into VIN, not switching, fixed {v} V output\niout_max_A|5|0//{i}|1|recommended operating conditions\n'
      +('current_limit_A|6|2.8/3.4/3.9|1||type:peak (high-side switch)\ncurrent_limit_valley_A|7|1.9/2.2/2.53|1|\n' if i==2 else 'current_limit_A|6|1.4/1.8/2.1|1||type:peak (high-side switch)\ncurrent_limit_valley_A|6|0.85/1.1/1.4|1|\n')
      +('clock_kHz|7|0.9/1/1.1|1000|1 MHz variant, FPWM mode\nsync_range_kHz|7|0.2//2.5|1000|' if ch else 'clock_kHz|7|0.9/1/1.1|1000|RT at VCC\nclock_low_kHz|7|0.34/0.4/0.46|1000|39.2 kohm 0.1 % resistor'))
F['lmr43620'] = fam(family='LMR43620/LMR43610',parts={'LMR43620MB5RPER':b436(2,5,1),'LMR43620R5RPER':b436(2,5),'LMR43610MB3RPER':b436(1,3.3,1),'LMR43610R3RPER':b436(1,3.3)},
     summary='3-36 V input, {m} synchronous step-down converter, {out}, {f}, 1.2 to 1.6 uA quiescent current, 1 V reference, 2 mm x 2 mm VQFN',
     rows='''vin_V|5|3.0//36|1|recommended operating conditions, after start-up; 3.6 V to start
vin_abs_max_V|5|-0.3//42|1|VIN to GND
tj_max_C|5|-40//150|1|recommended operating conditions
theta_ja_K_W|6|/84.4/|1|JEDEC board; 50 on the evaluation board
theta_jc_top_K_W|6|/47.5/|1|JEDEC board
theta_jb_K_W|6|/26.1/|1|JEDEC board
psi_jt_K_W|6|/0.9/|1|JEDEC board
psi_jb_K_W|6|/25.9/|1|JEDEC board
uvlo_rising_V|6|3.2/3.35/3.5|1|VIN rising, before start-up
uvlo_falling_V|6|2.45/2.7/3|1|VIN falling
en_threshold_V|6|1.16/1.23/1.3|1|EN rising
shutdown_uA|6|/0.25/1|1|EN at 0 V
switch_high_side_mohm|7|/132/260|1|1 A
switch_low_side_mohm|7|/75/140|1|1 A
on_time_min_ns|8|/65/75|1|FPWM mode, 1 A
tsd_C|8|158/168/186|1|
''',
     equations=dict(clock_setting=dict(expr='RT variant: R_T = 18286/f^1.021 (kohm, kHz), R_T from RT to GND; RT at VCC 1 MHz, RT at GND 2.2 MHz. MODE/SYNC variant: fixed 1 MHz, or the clock at MODE/SYNC',src='ds',loc='p. 15 eq. 1 and table 8-2',set_by='resistor',check=f'400 kHz: {18286/400**1.021:.1f} kohm (computed), 39.2 in the table on p. 7'),
      output_setting=dict(expr='Fixed when VOUT/FB is wired to the output; with a divider V_OUT = 1 V*(1 + R_FBT/R_FBB), R_FBT parallel R_FBB 5 to 10 kohm',src='ds',loc='p. 30 section 9.2.2.2',check=f'33.2 k and 14.3 k: {1+33.2/14.3:.2f} V, 3.3 V in table 9-1')),literal=span(200,2200,'RT variant, resistor at RT','p. 1 features'),
     nolands=NOLAND_HR)
base.DRAWN['NGG0006A']['lmr62421'] = 32
F['lmr62421'] = fam(family='LMR62421',pad='GND',
 parts={'LMR62421XMF/NOPB':dict(pkg='DBV5',pins='SW GND FB EN VIN',f='SOT-23-5',rows='reference_V|5|1.230/1.255/1.280|1|SOT-23, TJ -40 to 125 C\nswitch_low_side_mohm|5|/170/330|1|SOT-23\ntheta_ja_K_W|5|/118/|1|no air flow; board not stated beside the value\ntheta_jc_K_W|5|/60/|1|'),
  'LMR62421XSD/NOPB':dict(pkg='NGG',pins='PGND VIN EN FB AGND SW EP',f='WSON-6',rows='reference_V|5|1.225/1.255/1.285|1|WSON, TJ -40 to 125 C\nswitch_low_side_mohm|5|/190/350|1|WSON\ntheta_ja_K_W|5|/80/|1|no air flow; board not stated beside the value\ntheta_jc_K_W|5|/18/|1|')},
 summary='2.7-5.5 V input, output up to 24 V, 2.1 A (minimum limit) low-side switch for step-up and SEPIC converters, fixed 1.6 MHz, current mode with internal compensation, 1.255 V reference, {f}',
 rows='''vin_V|1|2.7//5.5|1|front page|text
vin_abs_max_V|4|-0.5//7|1|VIN|text
sw_abs_max_V|4|-0.5//26.5|1|SW|text
tj_max_C|4|-40//125|1|operating ratings|text
clock_kHz|5|1200/1600/2000|1|
duty_max_ratio|5|88/96/|0.01|
duty_min_ratio|5|/5/|0.01|
current_limit_A|5|2.1/3/|1||type:switch
quiescent_uA|5|/7.0/11|1000|switching
shutdown_uA|5|/80/|0.001|EN at 0 V
uvlo_rising_V|5|/2.3/2.65|1|VIN rising
uvlo_falling_V|5|1.7/1.9/|1|VIN falling
soft_start_ms|5|/4/|1|
tsd_C|5|/160/|1|
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.6 MHz typ; no setting pin','p. 5 switching frequency'),output_setting=divider(1.255,'p. 13 setting the output voltage',12,10,top='R2',low='R1')),
 gaps=[('on_time_min_ns','the sheet prints a minimum duty cycle instead (duty_min_ratio)'),('vout_V','the front page gives only the upper end, 24 V')])
F['lmr61428'] = fam(family='LMR61428',
 parts={'LMR61428XMM/NOPB':dict(pkg='DGK',pins='PGND EN FREQ FB SGND VDD BOOT SW',rows='')},
 summary='1.2-14 V input step-up converter with an integrated 0.17 ohm switch and an external diode, output 1.24 to 14 V, gated oscillator with 70 % duty, 300 kHz to 2 MHz by a resistor, 80 uA quiescent current, 1.24 V reference, VSSOP-8',
 rows='''vin_V|1|1.2//14|1|front page|text
sw_abs_max_V|3|-0.5//14.5|1|SW|text
vdd_V|3|2.5//5|1|VDD pin, operating conditions|text
vout_V|9|1.24//14|1|text of the sheet|text
ta_max_C|3|-40//85|1|ambient, operating conditions|text
tj_max_C|3|//150|1|TJmax, absolute maximum|text
theta_ja_K_W|3|/240/|1|board not stated beside the value|text
start_up_V|4|/1.1/1.2|1|no load
vin_run_V|4|/0.65/|1|no load, once started
reference_V|4|1.2028/1.24/1.2772|1|
duty_max_ratio|4|60/70/80|0.01|fixed duty of the switch
quiescent_uA|4|/80/110|1|into VDD, FB above 1.3 V, EN at VDD
shutdown_uA|4|/0.01/2.5|1|VDD, BOOT and SW at 5.0 V
current_limit_A|4|/2.85/|1||type:switch peak
switch_low_side_mohm|4|/0.17/|1000|
''',
 equations=dict(clock_setting=noset('No equation: R_FQ from FREQ to VDD, by the curve of figure 15; 300 kHz to 2 MHz recommended','p. 10 setting the switching frequency','-'),output_setting=dict(expr='V_OUT = 1.24 V*(1 + R_top/R_bottom), divider from V_OUT to FB to ground',src='ds',loc='p. 4 VFB; p. 9 setting the output voltage',check=f'5 V with 100 k to ground: {100*(5/1.24-1):.0f} k (computed)')),
 literal=span(300,2000,'recommended','p. 10 setting the switching frequency'),gaps=[NO_ON,('clock_kHz','the resistor at FREQ sets it; the table has no value'),('vin_abs_max_V','the sheet limits SW, BOOT and VDD, there is no VIN pin')])
F['lmr64010'] = fam(family='LMR64010',
 parts={'LMR64010XMF/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',rows='')},
 summary='2.7-14 V input step-up converter with an integrated 1 A, 0.5 ohm switch and an external diode, output up to 40 V, fixed 1.6 MHz, current mode with internal compensation, 1.23 V reference, SOT-23-5',
 rows='''vin_V|4|2.7//14|1|
vin_abs_max_V|3|-0.4//14.5|1|input supply|text
sw_abs_max_V|3|-0.4//40|1|SW|text
tj_max_C|3|-40//125|1|operating junction temperature range|text
theta_ja_K_W|3|/265/|1|board not stated beside the value|text
reference_V|4|1.205/1.230/1.255|1|VIN 3 V
clock_kHz|4|1.15/1.6/1.85|1000|
duty_max_ratio|4|87/93/|0.01|
switch_low_side_mohm|4|/500/650|1|100 mA
current_limit_A|4|1.0/1.5/|1||type:switch
quiescent_uA|4|/400/500|1|not switching, SHDN at 5 V
shutdown_uA|4|/0.024/1|1|SHDN at 0 V
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.6 MHz typ; no setting pin','p. 4 switching frequency'),output_setting=divider(1.23,'p. 10 eq. 2',12,13.3)),
 gaps=[NO_ON,('vout_V','the front page gives only the upper end, 40 V')])
F['lmr70503'] = fam(family='LMR70503',
 parts={'LMR70503TM/NOPB':dict(pkg=None,pkgname='DSBGA-8 (YFX0008)',body=[1.64,.855,.675],lands=[[f'{"ABCD"[r]}{c+1}',-.2+.4*c,round(-.6+.4*r,4),.225,.225] for r in range(4) for c in range(2)],landsloc='p. 24 YFX0008 land pattern example',
  balls=grid([('VREF','A1'),('FB','A2'),('EN','B1'),('VOUT','B2'),('GND','C1,C2'),('SW','D1'),('VIN','D2')]),rows='')},
 summary='2.8-5.5 V input inverting buck-boost converter with an integrated 1.1 ohm switch and an external diode, output -0.9 to -5.5 V, 320 mA switch current limit, 500 kHz lowest clock, 1.19 V reference, 0.84 mm x 1.615 mm DSBGA-8',
 rows='''vin_V|3|2.8//5.5|1|operating ratings|text
vin_abs_max_V|3|-0.5//6.0|1|VIN to GND|text
vout_V|3|-5.5//-0.9|1|operating ratings|text
tj_max_C|3|-40//125|1|operating ratings|text
vref_out_V|3|1.166/1.19/1.214|1|VREF pin, 100 kohm to GND
quiescent_uA|3|/245/300|1|not switching, VIN 5.5 V
shutdown_uA|3|/0.01/1|1|EN at 0 V, VIN 5.5 V
uvlo_rising_V|3|/2.55/2.7|1|VIN rising
en_threshold_V|3|/1.05/1.2|1|EN rising, VIN 5.5 V
clock_kHz|3|400/500/|1|lowest switching frequency; it rises with load
on_time_min_ns|3|/70/|1|no load
switch_high_side_mohm|3|/1.1/2|1000|VIN 2.8 V
current_limit_A|4|270/320/370|0.001||type:switch peak
tsd_C|4|/165/|1|rising
''',
 equations=dict(clock_setting=dict(set_by='none',src='ds',loc='p. 10 operation',expr='No setting: the peak-current control keeps the switching frequency above 500 kHz typ; no setting pin'),output_setting=dict(expr='|V_OUT| = 1.19 V*R_B/R_T (R_T from VREF to FB, 20 to 100 kohm; R_B from VOUT to FB)',src='ds',loc='p. 15 eq. 3',check=f'-5 V with R_T 23.7 k: {23.7*5/1.19:.1f} k (computed)')),
 gaps=[('reference_V','the feedback pin works at ground level against VREF; see vref_out_V'),('theta_ja_K_W','not in the data sheet')])
F['lmr24220'] = fam(family='LMR24220',
 parts={'LMR24220TL/NOPB':dict(pkg=None,pkgname='DSBGA-28 (YPA0028)',body=[3.676,2.48,.675],
  balls=grid([('PGND','A1,B1,C1,D1'),('SW','A2,A3,B2,B3,C2,C3,D2,D3,D4'),('VIN','A4,B4'),('BST','C4'),('VCC','E1,E2'),('AGND','E3,E4,F1,F2,F3,G3'),('RON','F4'),('FB','G1'),('SS','G2'),('EN','G4')]),rows='')},
 summary='4.5-42 V input, 2 A synchronous step-down converter, constant on-time without loop compensation, up to 1 MHz by a resistor, external soft start, 0.8 V reference, 28-ball DSBGA',
 rows='''vin_V|4|4.5//42|1|operating ratings|text
vin_abs_max_V|4|-0.3//43.5|1|VIN to SW, SW to AGND|text
iout_max_A|1|//2|1|front page|text
tj_max_C|4|-40//125|1|operating ratings|text
theta_ja_K_W|4|/50/|1|28-ball DSBGA, note 2 of the sheet|text
quiescent_uA|5|/0.7/1|1000|not switching, FB at 1 V
shutdown_uA|5|/25/40|1|EN at 0 V
switch_high_side_mohm|5|/0.18/0.375|1000|
switch_low_side_mohm|5|/0.11/0.225|1000|
soft_start_current_uA|5|/11/|1|SS at 0.5 V
current_limit_A|5|2.156/2.8/3.4|1||type:valley (synchronous switch)
on_time_min_ns|5|/150/|1|
off_time_min_ns|5|/260/|1|
en_threshold_V|5|1.13/1.18/1.23|1|EN rising
reference_V|5|0.784/0.8/0.816|1|
tsd_C|5|/165/|1|
''',
 equations=_ron(3.3,50,'p. 10 eq. 2','p. 10 eq. 3',5),gaps=NO_RON,nolands='seven by four balls at 0.5 mm, drawn on p. 26 with letters along the long side; not transcribed')
base.PACKAGE['PWP14A'] = ('PWP0014A','HTSSOP-14 with pad (PWP0014A)',[5,4.4,1.2],dual(14,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 5.8 0.65 3.4 5')
F['lm5005'] = fam(family='LM5005',pad='AGND',
 parts={'LM5005MH/NOPB':dict(pkg='PWP20',pins='VCC SD VIN VIN SYNC COMP FB RT RAMP AGND SS OUT PGND PGND IS IS SW SW PRE BST EP',rows='')},
 summary='7-75 V input, 2.5 A step-down converter with an integrated 170 mohm switch and an external diode, 50 to 500 kHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, HTSSOP-20',
 rows='''vin_V|5|7//75|1|recommended operating conditions
vin_abs_max_V|5|//76|1|VIN to GND
sw_abs_max_V|5|-1.5//76|1|SW to GND, steady state
iout_max_A|5|0//2.5|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/35.2/|1|JEDEC board
theta_jc_top_K_W|5|/17.8/|1|JEDEC board
theta_jb_K_W|5|/15.5/|1|JEDEC board
psi_jt_K_W|5|/0.4/|1|JEDEC board
psi_jb_K_W|5|/15.3/|1|JEDEC board
theta_jc_bot_K_W|6|/1.2/|1|JEDEC board
quiescent_uA|6|/2/4.5|1000|FB at 1.3 V
shutdown_uA|6|/48/85|1|SD at 0 V
vcc_uvlo_rising_V|6|5.03/5.35/5.67|1|VCC rising
en_threshold_V|6|1.17/1.225/1.28|1|SD pin, standby threshold
switch_high_side_mohm|6|/170/340|1|
soft_start_current_uA|6|7/10/14|1|
clock_kHz|6|180/200/220|1|32.4 kohm
clock_high_kHz|6|425/485/545|1|11 kohm
clock_range_kHz|3|50//500|1|recommended, RT pin|text
on_time_min_ns|6|/80/|1|
off_time_min_ns|6|416/500/575|1|forced off-time
reference_V|7|1.207/1.225/1.243|1|FB wired to COMP
current_limit_A|19|/3.5/4.25|1|text of the sheet; the table row has no value|text ; type:peak
tsd_C|7|/165/|1|
''',
 equations=dict(clock_setting=dict(expr='R_T = 7407/f - 4.3 (kohm, kHz), R_T from RT to AGND',src='ds',loc='p. 10 eq. 1',set_by='resistor',check=f'300 kHz: {7407/300-4.3:.1f} kohm (computed), 20.5 k chosen on p. 19'),output_setting=divider(1.225,'p. 21 eq. 16',5,1.65,top='R_FB1',low='R_FB2')))
def cot(expr,loc,vout,k,f,out): return dict(clock_setting=dict(expr=expr,src='ds',loc=loc,set_by='resistor',check=f'V_OUT {vout} V, {k} kohm: {f:.0f} kHz (computed)'),output_setting=out)
def nocot(hi='1 MHz',where='the front page'): return [('clock_kHz','the resistor and the output voltage set it (equations.clock_setting); the table has no value'),('clock_range_kHz',f'{where} gives only an upper end, {hi}' if hi else 'no range is printed')]
F['lm5006'] = fam(family='LM5006',
 parts={'LM5006MM/NOPB':dict(pkg='DGS10',pins='SW BST LG RTN UV UVO FB RT/SD VCC VIN',rows='')},
 summary='6-75 V input, 600 mA step-down converter with an integrated 0.56 ohm switch and a gate driver for an optional synchronous rectifier, constant on-time without loop compensation, on-time by a resistor, input undervoltage flag, 2.5 V reference, VSSOP-10',
 rows='''vin_V|3|6//75|1|operating ratings|text
vin_abs_max_V|3|-0.3//80|1|VIN to RTN|text
iout_max_A|1|//600|0.001|title of the sheet|text
tj_max_C|3|-40//125|1|operating ratings|text
quiescent_uA|3|/1/1.32|1000|FB at 3 V, VIN 48 V
shutdown_uA|3|/20/70|1|RT/SD at 0 V
vcc_uvlo_rising_V|3|/4/4.8|1|VCC rising
switch_high_side_mohm|3|/0.56/1.1|1000|200 mA
current_limit_A|3|700/1175/1500|0.001||type:peak
off_time_min_ns|4|/260/347|1|VIN 6 V
on_time_min_ns|13|/200/|1|lowest on-time the sheet recommends, for proper current limit|text
reference_V|4|2.4365/2.5/2.5625|1|trip point for switch on
tsd_C|4|/165/|1|
theta_ja_K_W|4|/200/|1|DGS package, board not stated beside the value
''',
 equations=cot('f = V_OUT*(V_IN - 0.5)/(1.25e-10*V_IN*(R_T + 500)) (Hz, V, ohm), R_T from VIN to RT/SD, in continuous conduction; t_ON = 1.25e-10*(R_T + 500)/(V_IN - 0.5) + 30 ns','p. 11; p. 13 eq. 5',10,249,10*(48-.5)/(1.25e-10*48*249500)/1e3,divider(2.5,'p. 11 eq. 4',10,1,top='R_FB2',low='R_FB1')),
 gaps=nocot(None))
F['lm5007'] = fam(family='LM5007',pad='RTN',
 parts={'LM5007MM/NOPB':dict(pkg='DGK',pins='SW BST RCL RTN FB RON VCC VIN',f='VSSOP-8',rows=theta(4,'158.3 51.3 78.5 4.9 77.2 -')),
  'LM5007SD/NOPB':dict(pkg='NGT',pins='SW BST RCL RTN FB RON VCC VIN EP',f='WSON-8',rows=theta(4,'38.1 27.8 15.1 0.2 15.3 4.5'))},
 summary='9-75 V input, 0.5 A step-down converter with an integrated 0.74 ohm, 80 V switch and an external diode, constant on-time without loop compensation, on-time and current-limit off-time by resistors, 2.5 V reference, {f}',
 rows='''vin_V|4|9//75|1|recommended operating conditions
vin_abs_max_V|4|//80|1|VIN to RTN
iout_max_A|1|//0.5|1|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
vcc_uvlo_rising_V|5|/6.3/|1|VCC rising
quiescent_uA|5|/500/675|1|not switching, FB at 3 V
shutdown_uA|5|/100/200|1|RON at 0 V
switch_high_side_mohm|5|/0.74/1.34|1000|0.2 A
current_limit_A|5|535/725/900|0.001||type:peak
on_time_min_ns|3|/300/|1|lowest on-time the sheet recommends|text
off_time_min_ns|5|/300/|1|FB at 0 V
reference_V|5|2.445/2.5/2.550|1|trip point for switch on
tsd_C|5|/165/|1|
''',
 equations=cot('f = V_OUT/(1.42e-10*R_ON) (Hz, V, ohm), R_ON from VIN to RON, in continuous conduction; t_ON = 1.42e-10*R_ON/V_IN','p. 8 eq. 2; p. 3 pin table',10,200,10/(1.42e-10*2e5)/1e3,divider(2.5,'p. 8 eq. 3',10,10)),
 gaps=nocot(None))
F['lm5009a'] = fam(family='LM5009A',pad='EP',
 parts={'LM5009AMM/NOPB':dict(pkg='DGK',pins='SW BST RCL RTN FB RT/SD VCC VIN',f='VSSOP-8',rows=theta(4,'157.7 50.2 77.9 4.5 76.5 -')),
  'LM5009ASD/NOPB':dict(pkg='NGU',pins='SW BST RCL RTN FB RT/SD VCC VIN EP',f='WSON-8',rows=theta(4,'42.8 41.5 20.1 0.4 20.2 4.5'))},
 summary='6-95 V input, 150 mA step-down converter with an integrated 2.2 ohm, 100 V switch and an external diode, constant on-time without loop compensation, on-time and current-limit off-time by resistors, 2.5 V reference, {f}',
 rows='''vin_V|4|6//95|1|recommended operating conditions
vin_abs_max_V|4|-0.3//100|1|VIN to GND
iout_max_A|1|//150|0.001|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
vcc_uvlo_rising_V|5|/5.3/|1|VCC rising
quiescent_uA|5|/550/750|1|FB at 3 V, VIN 48 V
shutdown_uA|5|/110/176|1|RT/SD at 0 V
current_limit_A|5|0.24/0.3/0.36|1||type:peak
on_time_min_ns|11|/400/|1|lowest on-time the sheet recommends, for proper current limit|text
off_time_min_ns|5|/300/|1|FB at 0 V
reference_V|5|2.445/2.5/2.55|1|trip point for switch on
switch_high_side_mohm|6|/2.2/4.6|1000|200 mA
clock_range_kHz|14|50//1100|1|recommended operating range|type:t|text
tsd_C|5|/165/|1|
'''.replace('|type:t|text','|text'),
 equations=cot('f = V_OUT/(1.385e-10*R_T) (Hz, V, ohm), R_T from VIN to RT/SD, in continuous conduction; t_ON = 1.385e-10*R_T/V_IN','p. 9 eq. 2; p. 11 eq. 4',10,309,10/(1.385e-10*309e3)/1e3,divider(2.5,'p. 9 eq. 3',10,1,top='R_FB2',low='R_FB1')),
 gaps=[nocot()[0]])
F['lm5010a'] = fam(family='LM5010A',pad='EP',
 parts={'LM5010ASD/NOPB':dict(pkg='DPR',pins='SW BST ISEN SGND RTN FB SS RON/SD VCC VIN EP',f='WSON-10',rows=theta(5,'36 31.9 13.2 0.3 13.5 3')),
  'LM5010AMH/NOPB':dict(pkg='PWP14A',pins='NC SW BST ISEN SGND RTN NC NC FB SS RON/SD VCC VIN NC EP',f='HTSSOP-14',rows=theta(5,'41.1 26.5 22.5 0.7 22.2 3.3'))},
 summary='6-75 V input, 1 A step-down converter with an integrated 0.35 ohm, 80 V switch and an external diode, constant on-time without loop compensation, up to 1 MHz by a resistor, valley current limit, external soft start, 2.5 V reference, {f}',
 rows='''vin_V|4|6//75|1|recommended operating conditions
vin_abs_max_V|4|-0.3//76|1|VIN to RTN
iout_max_A|4|//1|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/675/950|1|not switching, FB at 3 V
shutdown_uA|5|/100/200|1|RON/SD at 0 V
current_limit_A|5|1/1.25/1.5|1|current out of ISEN|type:valley
reference_V|5|2.445/2.5/2.55|1|TJ up to 125 C
switch_high_side_mohm|6|/0.35/0.8|1000|200 mA, TJ up to 125 C
off_time_min_ns|6|/260/|1|
tsd_C|6|/175/|1|
''',
 equations=cot('f = V_OUT*(V_IN - 1.4)/(V_IN*1.18e-10*(R_ON + 1400)) (Hz, V, ohm), R_ON from VIN to RON/SD, in continuous conduction; t_ON = 1.18e-10*(R_ON + 1400)/(V_IN - 1.4) + 67 ns','p. 11 eq. 5 and 7',5,200,5*(48-1.4)/(48*1.18e-10*201400)/1e3,divider(2.5,'p. 11 section 7.3.3',5,1,low='R2')),
 gaps=nocot()+[('on_time_min_ns','the sheet gives the shortest on-time as an equation of input and output voltage (p. 12 eq. 8), not a value')])
F['lm5013'] = fam(family='LM5013',pad='EP',
 parts={'LM5013DDAR':dict(pkg='DDA8',pins='GND VIN EN/UVLO RON FB PGOOD BST SW EP',rows='')},
 summary='6-100 V input, 3.5 A step-down converter with an integrated 0.25 ohm switch and an external diode, constant on-time without loop compensation, up to 1 MHz by a resistor, 10 uA sleep current, power good, 1.2 V reference, HSOIC-8',
 rows='''vin_V|6|6//100|1|recommended operating conditions
vin_abs_max_V|5|-0.3//100|1|VIN to GND
sw_abs_max_V|5|-1.5//100|1|SW to GND
iout_max_A|6|/3.0/3.5|1|recommended operating conditions
tj_max_C|5|-40//150|1|absolute maximum
'''+theta(6,'34.8 22.8 9.5 0.3 9.4 1.3')+'''
quiescent_uA|6|/10/20|1|sleep, EN at 2.5 V, not switching
active_uA|6|/450/|1|EN at 2.5 V
shutdown_uA|6|/3.1/9.9|1|EN/UVLO at 0 V
en_threshold_V|6|1.43/1.5/1.6|1|EN rising
reference_V|6|1.181/1.2/1.218|1|
on_time_min_ns|13|/50/|1|lowest on-time for proper operation|text
switch_high_side_mohm|7|/0.25/|1000|
current_limit_A|7|3.7/4.2/5|1||type:peak
tsd_C|7|/175/|1|
''',
 equations=cot('f = 2500*V_OUT/R_ON (kHz, V, kohm), R_ON from RON to GND, in continuous conduction; t_ON = R_ON/(2.5*V_IN) (us, kohm, V)','p. 13 eq. 3 and 4',12,100,2500*12/100,divider(1.2,'p. 13 eq. 2',12,49.9,top='R_FB1',low='R_FB2')),
 gaps=nocot('1000 kHz','the table of recommended conditions'))
for _s,_i,_l in (('lm5018',300,'390/575/750'),('lm5019',100,'150/240/300')):
    _t = {'NGU':'41.3 34.7 19.1 0.3 19.2 3.2','DDA8':'41.1 37.3 30.6 6.7 24.4 2.4'}
    F[_s] = fam(family=_s.upper(),pad='EP',parts={f'{_s.upper()}{a}/NOPB':dict(pkg=p,pins='RTN VIN UVLO RON FB VCC BST SW EP',f=f,rows=theta(4,_t[p])) for a,p,f in (('MR','DDA8','HSOIC-8'),('SD','NGU','WSON-8'))},
     summary=f'7.5-100 V input, {_i} mA synchronous step-down converter with integrated 0.8 ohm and 0.45 ohm switches, constant on-time without loop compensation, up to 1 MHz by a resistor, input undervoltage lockout pin, 1.225 V reference, '+'{f}',
     rows=f'''vin_V|4|7.5//100|1|recommended operating conditions
vin_abs_max_V|4|-0.3//100|1|VIN, UVLO to RTN
iout_max_A|1|//{_i}|0.001|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/1.75/|1000|not switching, FB at 3 V
shutdown_uA|5|/50/225|1|UVLO at 0 V
vcc_uvlo_rising_V|5|4.15/4.5/4.9|1|VCC rising
switch_high_side_mohm|5|/0.8/1.8|1000|200 mA
switch_low_side_mohm|5|/0.45/1|1000|200 mA
current_limit_A|5|{_l}|0.001||type:peak
reference_V|5|1.2/1.225/1.25|1|trip point for switch on
en_threshold_V|5|1.19/1.225/1.26|1|UVLO rising
on_time_min_ns|11|/100/|1|lowest on-time the sheet recommends, for proper current limit|text
off_time_min_ns|6|/144/|1|FB at 0 V
tsd_C|5|/165/|1|
''',
     equations=cot('f = V_OUT/(9e-11*R_ON) (Hz, V, ohm), R_ON from VIN to RON, in continuous conduction','p. 10 eq. 1',10,237,10/(9e-11*237e3)/1e3,divider(1.225,'p. 10 eq. 2',10,1,top='R_FB2',low='R_FB1')),
     gaps=nocot())
F['lm5161'] = fam(family='LM5161',pad='EP',
 parts={'LM5161PWPR':dict(pkg='PWP14A',pins='AGND PGND VIN EN/UVLO RON SS NC FPWM FB VCC BST SW SW NC EP',rows='')},
 summary='4.5-100 V input, 1 A synchronous step-down and isolated step-down converter with integrated 0.58 ohm and 0.24 ohm switches, constant on-time without loop compensation, up to 1 MHz by a resistor, forced-PWM pin, external soft start, 2 V reference, HTSSOP-14',
 rows='''vin_V|4|4.5//100|1|recommended operating conditions
vin_abs_max_V|4|-0.3//100|1|VIN to AGND
sw_abs_max_V|4|-1.5//100|1|SW to AGND
iout_max_A|4|//1|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'39.3 22.8 19.6 0.5 19.3 2.0')+'''
quiescent_uA|5|/2.3/2.8|1000|VIN 48 V, FB at 3 V, not switching
shutdown_uA|5|/50/90|1|VIN 48 V, EN/UVLO at 0 V
switch_high_side_mohm|5|/0.58/|1000|0.5 A
switch_low_side_mohm|5|/0.24/|1000|0.5 A
current_limit_A|5|1.3/1.61/1.9|1||type:peak (high-side switch)
current_limit_valley_A|5|1.3/1.6/1.9|1|low-side switch, sourcing
reference_V|6|1.975/2/2.015|1|VIN 48 V
soft_start_current_uA|6|7.5/10/12.5|1|SS at 0.5 V
en_threshold_V|6|1.195/1.24/1.272|1|EN/UVLO rising
on_time_min_ns|13|/150/|1|lowest on-time for proper operation|text
off_time_min_ns|6|/170/|1|FB at 0 V
tsd_C|6|/175/|1|
''',
 equations=cot('f = V_OUT/(1.008e-10*R_ON) (Hz, V, ohm), R_ON from VIN to RON, in continuous conduction; t_ON = 1.008e-10*R_ON/V_IN','p. 12 eq. 1; p. 13 eq. 3',12,402,12/(1.008e-10*402e3)/1e3,divider(2,'p. 12 eq. 2',12,1,top='R_FB2',low='R_FB1')),
 gaps=nocot())
F['lm5163'] = fam(family='LM5163',pad='EP',
 parts={'LM5163DDAR':dict(pkg='DDA8',pins='GND VIN EN/UVLO RON FB PGOOD BST SW EP',rows='')},
 summary='6-100 V input, 0.5 A synchronous step-down converter with integrated 0.725 ohm and 0.33 ohm switches, constant on-time without loop compensation, up to 1 MHz by a resistor, 10.5 uA sleep current, power good, 1.2 V reference, HSOIC-8',
 rows='''vin_V|4|6//100|1|recommended operating conditions
vin_abs_max_V|4|-0.3//100|1|VIN to GND
sw_abs_max_V|4|-1.5//100|1|SW to GND
iout_max_A|4|/0.5/0.6|1|recommended operating conditions
tj_max_C|4|-40//150|1|absolute maximum
'''+theta(5,'43.4 59.5 16.1 4.0 16.3 3.9')+'''
quiescent_uA|5|/10.5/25|1|sleep, EN at 2.5 V, FB at 1.5 V
active_uA|5|/600/880|1|EN at 2.5 V
shutdown_uA|5|/3/15|1|EN at 0 V
en_threshold_V|5|1.45/1.5/1.55|1|EN/UVLO rising
reference_V|5|1.181/1.2/1.218|1|FB falling
on_time_min_ns|12|/50/|1|lowest on-time for proper operation|text
switch_high_side_mohm|5|/0.725/|1000|
switch_low_side_mohm|5|/0.33/|1000|
current_limit_A|6|0.63/0.75/0.87|1||type:peak (high-side switch)
current_limit_valley_A|6|0.5/0.6/0.72|1|
tsd_C|6|/175/|1|TJ rising
''',
 equations=cot('f = 2500*V_OUT/R_ON (kHz, V, kohm), R_ON from RON to GND, in continuous conduction; t_ON = R_ON/(2.5*V_IN) (us, kohm, V)','p. 12 eq. 11 and 12',12,100,2500*12/100,divider(1.2,'p. 12 eq. 10',12,49.9,top='R_FB1',low='R_FB2')),
 gaps=nocot('1000 kHz','the table of recommended conditions'))
def b516(n,v=None,row=''): return dict(pkg='DRC',**({'vout':v} if v else {}),pins='SW VIN ILIM SS RT PGOOD EN '+('VOUT' if v else 'FB')+' HYS GND EP',out=f'{v} V output' if v else 'adjustable output',
 rows=f'output_V|5|{row}|1|' if v else {'LM5165':'reference_V|5|1.205/1.223/1.241|1|lower FB threshold; 1.233 V typ is the upper one in PFM mode','LM5166':'reference_V|5|1.208/1.223/1.238|1|lower FB threshold; 1.233 V typ is the upper one in PFM mode'}[n])
for _n,_i,_hs,_ls,_cl,_iq,_sd,_en,_t,_e,_o in (('LM5165',150,2,1,'220/240/264|0.001|ILIM at GND','/10.5/15','/4.6/6','1.163/1.212/1.262','47.7 59.9 22.1 1 22.2 -','p. 15 eq. 2','p. 16 eq. 5'),
                                      ('LM5166',500,.93,.48,'1125/1250/1375|0.001|highest setting of ILIM','/9.7/15','/4/6','1.163/1.22/1.276','49.1 57.2 26.6 0.8 23.8 4.8','p. 18 eq. 4','p. 20 section 7.3.4')):
    F[_n.lower()] = fam(family=_n,pad='GND',parts={f'{_n}DRCR':b516(_n),f'{_n}XDRCR':b516(_n,5,'4.9/5/5.1'),f'{_n}YDRCR':b516(_n,3.3,'3.23/3.3/3.37')},
     summary=f'3-65 V input, {_i} mA synchronous step-down converter with integrated {_hs} ohm and {_ls} ohm switches, '+'{out}, constant on-time with the frequency set by a resistor or pulse-frequency mode, 10 uA no-load current, current limit by a resistor, power good, VSON-10',
     rows=f'''vin_V|4|3//65|1|recommended operating conditions
vin_abs_max_V|4|-0.3//68|1|VIN, EN to GND
iout_max_A|4|0//{_i}|0.001|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
{theta(4,_t)}
quiescent_uA|5|{_iq}|1|no load, FB at 1.5 V, 25 C
shutdown_uA|5|{_sd}|1|EN at 0 V, 25 C
switch_high_side_mohm|5|/{_hs}/|1000|
switch_low_side_mohm|5|/{_ls}/|1000|
current_limit_A|5|{_cl}|type:peak (high-side switch)
uvlo_rising_V|5|2.6/2.75/2.95|1|VIN rising
uvlo_falling_V|5|2.35/2.45/2.6|1|VIN falling
en_threshold_V|5|{_en}|1|EN rising
soft_start_current_uA|6|/10/|1|SS at 1 V
soft_start_ms|6|/900/|0.001|SS open
on_time_min_ns|6|/180/|1|
tsd_C|6|/170/|1|
''',
     equations=dict(clock_setting=dict(expr='f = 10000*V_OUT/(1.75*R_RT) (kHz, V, kohm), R_RT from RT to GND, constant on-time in continuous conduction; RT at GND selects pulse-frequency mode',src='ds',loc=_e,set_by='resistor',check=f'5 V, 287 kohm: {5e4/1.75/287:.0f} kHz (computed)'),
      output_setting=dict(expr='Adjustable part: V_OUT = 1.223 V*(1 + R_FB1/R_FB2) (R_FB1 from V_OUT to FB); X and Y parts are fixed at 5 V and 3.3 V',src='ds',loc=_o,check=f'309 k and 100 k: {1.223*4.09:.2f} V (computed)')),
     gaps=[NO_REF,nocot()[0],('clock_range_kHz','the front page gives only an upper end, 600 kHz' if _n=='LM5166' else 'no range is printed')])
def b5168(i,m,p): return dict(pkg='DDA8' if p=='DDA' else 'NGU',pins='GND VIN EN/UVLO RT FB PGOOD BST SW EP',out=f'{i} A',m='pulse skipping at light load' if m=='P' else 'forced PWM',f='HSOIC-8' if p=='DDA' else 'WSON-8',
 rows=theta(6,'38.9 51.7 14.1 2.9 14.1 3.3' if p=='DDA' else '41.2 29.9 16.4 0.3 16.4 4.3')+('\nquiescent_uA|6|/10/25|1|EN at 2.5 V, PFM operation' if m=='P' else '\nquiescent_uA|6|/420/880|1|EN at 2.5 V, PWM operation')
  +f'\niout_max_A|5|/{i}/|1|recommended operating conditions\n'+('current_limit_A|6|0.356/0.42/0.484|1||type:peak (high-side switch)\ncurrent_limit_valley_A|7|0.27/0.336/0.42|1|' if i==.3 else 'current_limit_A|6|0.71/0.84/0.94|1||type:peak (high-side switch)\ncurrent_limit_valley_A|7|0.569/0.672/0.775|1|'))
F['lm5168'] = fam(family='LM5168/LM5169',pad='EP',parts={f'{n}{m}{p}R':b5168(i,m,p) for n,i in (('LM5168',.3),('LM5169',.65)) for m in 'PF' for p in ('DDA','NGU')},
     summary='6-115 V input, {out} synchronous step-down and isolated step-down converter with integrated 1.91 ohm and 0.74 ohm switches, {m}, constant on-time without loop compensation, 100 kHz to 1 MHz by a resistor, power good, 1.2 V reference, {f}',
     rows='''vin_V|5|6//115|1|recommended operating conditions
vin_abs_max_V|5|-0.3//120|1|VIN
sw_abs_max_V|5|-1.5//120|1|SW
tj_max_C|5|-40//150|1|absolute maximum; also the range of the electrical table
clock_range_kHz|5|100//1000|1|recommended operating conditions
shutdown_uA|6|/3/6|1|EN at 0 V, 25 C
en_threshold_V|6|1.45/1.5/1.55|1|EN rising
reference_V|6|1.181/1.2/1.218|1|FB falling
soft_start_ms|6|1.75/3/4.75|1|
switch_high_side_mohm|6|/1.91/|1000|
switch_low_side_mohm|6|/0.74/|1000|
on_time_min_ns|6|/50/|1|
off_time_min_ns|6|/50/|1|
tsd_C|7|/175/|1|rising
''',
     equations=cot('f = 2500*V_OUT/R_T (kHz, V, kohm), R_T from RT to GND, in continuous conduction; t_ON = R_T/(2.5*V_IN) (us, kohm, V)','p. 12 eq. 1 and 2',12,105,2500*12/105,divider(1.2,'p. 6 FB voltage',12,49.9,top='R_FB1',low='R_FB2')),
     gaps=[nocot()[0]])
def lm557(m,rds,dcr,lim,limloc,th,vmax,absv,top,p20,en,fhi,ss,sd,pages):
    """The 6 V to 42/75 V emulated-current-mode step-down family; pages: abs, thermal, table, table end, eq. RT, divider."""
    a,t,e,z,q,d = pages
    return dict(rows=f"""vin_V|{a}|6//{vmax}|1|recommended operating conditions
vin_abs_max_V|{a}|//{absv}|1|VIN to GND
iout_max_A|1|//{m}|1|front page|text
tj_max_C|{a}|-40//125|1|recommended operating conditions
{th}
quiescent_uA|{e}|/2/4.5|1000|FB at 1.3 V
shutdown_uA|{e}|/48/{sd}|1|SD at 0 V
vcc_uvlo_rising_V|{e}|5.03/5.35/5.67|1|VCC rising
en_threshold_V|{e}|{en}|1|SD pin, standby threshold
switch_high_side_mohm|{e}|{rds}|1|
{lim}
soft_start_current_uA|{e}|{ss}|1|
clock_kHz|{e}|180/200/220|1|32.4 kohm
clock_high_kHz|{e}|{fhi}|1|11 kohm
clock_range_kHz|{limloc}|50//{top}|1|by the resistor at RT|text
reference_V|{d}|1.207/1.225/1.243|1|FB wired to COMP
off_time_min_ns|{d}|416/500/575|1|forced off-time
on_time_min_ns|{d}|/80/|1|
tsd_C|{z}|/165/|1|
""",equations=dict(clock_setting=dict(expr='R_T = (1/f - 580e-9)/135e-12 (ohm, Hz), R_T from RT to AGND',src='ds',loc=f'p. {q} eq. 1',set_by='resistor',check=f'300 kHz: {(1/3e5-580e-9)/135e-12/1e3:.1f} kohm (computed), 21 k chosen in the sheet'),
      output_setting=divider(1.225,f'p. {d} feedback voltage; example of 5.11 k and 1.65 k for 5 V',5,1.65,top='R5',low='R6')))
_h20 = 'VCC SD VIN VIN SYNC COMP FB RT RAMP AGND SS OUT PGND PGND IS IS SW SW PRE BST EP'
_h16 = 'VCC SD VIN SYNC COMP FB RT RAMP AGND SS OUT PGND IS SW PRE BST'
_txt = 'current_limit_A|{p}|/4.2/5.1|1|text of the sheet; the table was not taken|text ; type:peak'
F['lm5576'] = fam(family='LM5576',pad='EP',parts={'LM5576MH/NOPB':dict(pkg='PWP20',pins=_h20,rows='')},
 summary='6-75 V input, 3 A step-down converter with an integrated 170 mohm switch and an external diode, 50 to 500 kHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, HTSSOP-20',
 **lm557(3,'/170/340','',_txt.format(p=20),10,theta(5,'40 33.6 6.9 1.3 14.8 -'),75,76,500,1,'1.17/1.225/1.28','425/485/545','7/10/14',85,(5,5,6,7,12,6)))
F['lm25576'] = fam(family='LM25576',pad='EP',parts={'LM25576MH/NOPB':dict(pkg='PWP20',pins=_h20,rows='')},
 summary='6-42 V input, 3 A step-down converter with an integrated 170 mohm switch and an external diode, 50 kHz to 1 MHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, HTSSOP-20',
 **lm557(3,'/170/340','',_txt.format(p=19),10,theta(5,'40 33.6 6.9 1.3 14.8 -'),42,45,1000,1,'1.17/1.225/1.28','425/485/545','7/10/14',85,(5,5,6,7,12,6)))
F['lm25576']['rows'] = F['lm25576']['rows'].replace('clock_range_kHz|10|50//1000|1|by the resistor at RT|text\n','')
F['lm25576']['literal'] = span(50,1000,'by the resistor at RT','p. 10')
F['lm5575'] = fam(family='LM5575',pad='EP',parts={'LM5575MH/NOPB':dict(pkg='PWP16',pins=_h16+' EP',rows='')},
 summary='6-75 V input, 1.5 A step-down converter with an integrated 330 mohm switch and an external diode, 50 to 500 kHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, HTSSOP-16',
 **lm557(1.5,'/330/660','','current_limit_A|6|1.8/2.1/2.5|1|RAMP at 0 V|type:peak',9,theta(5,'38.4 21.8 15.6 0.5 - -')+'\npsi_jb_K_W|6|/16.4/|1|JEDEC board\ntheta_jc_bot_K_W|6|/1.5/|1|JEDEC board',75,76,500,1,'1.18/1.225/1.27','425/485/525','7/10/13',70,(5,5,6,7,11,7)))
F['lm5574'] = fam(family='LM5574',parts={'LM5574MT/NOPB':dict(pkg='PW16',pins=_h16,rows='')},
 summary='6-75 V input, 0.5 A step-down converter with an integrated 750 mohm switch and an external diode, 50 to 500 kHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, TSSOP-16',
 **lm557(0.5,'/750/1500','','current_limit_A|6|0.6/0.7/0.8|1|RAMP at 0 V|type:peak',10,theta(5,'95 32 55 1.2 54 -'),75,76,500,1,'1.17/1.225/1.28','425/485/525','7/10/14',85,(5,5,6,7,11,6)))
F['lm25007'] = fam(family='LM25007',pad='RTN',
 parts={'LM25007MM/NOPB':dict(pkg='DGK',pins='SW BST RCL RTN FB RON/SD VCC VIN',f='VSSOP-8',rows='theta_ja_K_W|5|/200/|1|board not stated beside the value'),
  'LM25007SD/NOPB':dict(pkg='NGT',pins='SW BST RCL RTN FB RON/SD VCC VIN EP',f='WSON-8',rows='theta_ja_K_W|5|/40/|1|board not stated beside the value')},
 summary='9-42 V input, 0.5 A step-down converter with an integrated 0.74 ohm switch and an external diode, constant on-time without loop compensation, on-time and current-limit off-time by resistors, 2.5 V reference, {f}',
 rows='''vin_V|4|9//42|1|operating ratings|text
vin_abs_max_V|4|//45|1|VIN to RTN|text
iout_max_A|1|//0.5|1|title of the sheet|text
tj_max_C|4|-40//125|1|operating ratings|text
quiescent_uA|5|/500/675|1|not switching, FB at 3 V
shutdown_uA|5|/70/150|1|RON/SD at 0 V
switch_high_side_mohm|5|/0.74/1.34|1000|200 mA
current_limit_A|5|535/725/900|0.001||type:peak
off_time_min_ns|5|/300/|1|FB at 0 V
reference_V|5|2.445/2.5/2.550|1|trip point for switch on
tsd_C|5|/165/|1|
''',
 equations=cot('f = V_OUT/(1.42e-10*R_ON) (Hz, V, ohm), R_ON from VIN to RON/SD, in continuous conduction; t_ON = 1.42e-10*R_ON/V_IN','p. 7; p. 9 eq. 4',10,200,10/(1.42e-10*2e5)/1e3,dict(expr='V_OUT = 2.5 V*(1 + R_top/R_bottom), divider from V_OUT to FB to ground',src='ds',loc='p. 5 FB reference threshold; p. 9 figure 7',check='30 k and 10 k: 10 V, as figure 7')),
 gaps=nocot(None)+[NO_ON])
base.PACKAGE['DGQ10A'] = ('DGQ0010A','HVSSOP-10 with pad (DGQ0010A)',[3,3,1.1],dual(10,4.4,.5,1.45,.3,pad=(2.2,3.1)),'1.45 0.3 4.4 0.5 2.2 3.1')
F['lm25011'] = fam(family='LM25011',pad='EP',
 parts={f'LM25011{a}MY/NOPB':dict(pkg='DGQ10A',pins='VIN RT PGD SS SGND FB CSG CS SW BST EP',m=m,rows=f'off_time_min_ns|6|{t}|1|') for a,m,t in (('','ripple made inside','90/150/208'),('A','external ripple, shorter off-time','52/75/93'))},
 summary='6-42 V input, 2 A step-down converter with an integrated 0.3 ohm switch and an external diode, constant on-time up to 2 MHz by a resistor, {m}, current limit by a sense resistor, external soft start, power good, 2.51 V reference, HVSSOP-10',
 rows='''vin_V|4|6.0//42|1|recommended operating conditions
vin_abs_max_V|4|//45|1|VIN to SGND, TJ 25 C
sw_abs_max_V|4|-1.5//45|1|SW to SGND, steady state
iout_max_A|1|//2|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/48/|1|board not stated in the sheet
theta_jc_top_K_W|5|/54.3/|1|board not stated in the sheet
theta_jb_K_W|5|/34.2/|1|board not stated in the sheet
psi_jt_K_W|5|/4.0/|1|board not stated in the sheet
psi_jb_K_W|5|/33.9/|1|board not stated in the sheet
theta_jc_bot_K_W|5|/10/|1|board not stated in the sheet
quiescent_uA|6|/1200/1600|1|not switching, FB at 3 V
uvlo_rising_V|6|4.6/5.3/5.9|1|VIN rising
switch_high_side_mohm|6|/0.3/0.6|1000|200 mA
soft_start_current_uA|6|/10/|1|
current_sense_threshold_mV|6|115/130/146|1|CS below CSG; the sheet prints it as a negative voltage
reference_V|6|2.46/2.51/2.56|1|
on_time_min_ns|11|/90/|1|lowest on-time for proper operation|text
tsd_C|6|/155/|1|
''',
 equations=dict(cot('f = V_OUT/(4.1e-11*(R_T + 500) + V_IN*15e-9) (Hz, V, ohm), R_T from VIN to RT, in continuous conduction','p. 11 eq. 1',5,118,5/(4.1e-11*118500+12*15e-9)/1e3,divider(2.51,'p. 11 eq. 4',5,4.99,top='R_FB2',low='R_FB1')),current_limit_setting=noset('Valley current limit = 130 mV/R_S, R_S between CS and CSG','p. 6 current limit','50 mohm: 2.6 A (computed)')),
 gaps=nocot('2 MHz')+[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting')])
base.PACKAGE['PWP16G'] = ('PWP0016G','HTSSOP-16 with pad (PWP0016G)',[5,4.4,1.2],dual(16,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 5.8 0.65 3.4 5')
for _s,_i,_v,_a,_hs,_ls,_ip,_iv,_fr,_sd,_iq,_en,_ss,_ref in (('lm43603',3,36,42,120,65,'4.4/5.5/6.4','2.6/3/3.3','425/500/580','/1.2/3.1','/5.0/10','2/2.2/2.42','1.25/2/2.75',7),('lm46002',2,60,65,210,110,'3.6/4.5/5','1.8/2.05/2.3','410/500/590','/2.3/5','/7/12','2/2.1/2.42','1.17/2/2.75',6)):
    _o = 0 if _s=='lm43603' else 1
    F[_s] = fam(family=_s.upper(),pad='AGND',parts={f'{_s.upper()}PWPR':dict(pkg='PWP16G',pins='SW SW CBOOT VCC BIAS SYNC RT PGOOD FB AGND SS/TRK EN VIN VIN PGND PGND EP',rows='')},
     summary=f'3.5-{_v} V input, {_i} A synchronous step-down converter with integrated {_hs} mohm and {_ls} mohm switches, output 1 to 28 V, 200 kHz to 2.2 MHz by a resistor or 500 kHz without one, synchronisation, 27 uA quiescent current in regulation, soft start and tracking, 1.011 V reference, HTSSOP-16',
     rows=f'''vin_V|{5-_o}|3.5//{_v}|1|recommended operating conditions
vin_abs_max_V|{5-_o}|-0.3//{_a}|1|VIN to PGND
vout_V|{5-_o}|1//28|1|recommended operating conditions
iout_max_A|{5-_o}|0//{_i}|1|recommended operating conditions
tj_max_C|{5-_o}|-40//125|1|recommended operating conditions
{theta(6-_o,'38.9 24.3 19.9 0.7 19.7 1.7')}
quiescent_uA|{6-_o}|{_iq}|1|into VIN, not switching, BIAS at 3.4 V from outside
shutdown_uA|{6-_o}|{_sd}|1|EN at 0 V
en_threshold_V|{6-_o}|{_en}|1|EN rising, switching starts
reference_V|{7-_o}|0.994/1.011/1.030|1|TJ -40 to 125 C
tsd_C|{7-_o}|/160/|1|
current_limit_A|{7-_o}|{_ip}|1||type:peak (high-side switch)
current_limit_valley_A|{7-_o}|{_iv}|1|
soft_start_current_uA|{7-_o}|{_ss}|1|
soft_start_ms|{7-_o}|/4.1/|1|SS/TRK open
switch_high_side_mohm|{7-_o}|/{_hs}/|1|1 A
switch_low_side_mohm|{7-_o}|/{_ls}/|1|1 A
on_time_min_ns|{8-_o}|/125/165|1|
clock_kHz|{8-_o}|{_fr}|1|RT open
clock_range_kHz|{8-_o}|200//2200|1|1 % resistor at RT
''',
     equations=dict(clock_setting=dict(expr='R_T = 40200/f - 0.6 (kohm, kHz), R_T from RT to ground; RT open 500 kHz',src='ds',loc='p. 19 eq. 3',set_by='resistor',check=f'1000 kHz: {40200/1000-.6:.1f} kohm (computed)'+(', 39.2 in table 1' if _o else '')),output_setting=divider(1.011,f'p. {7-_o} feedback voltage',3.3,100,top='R_FBT',low='R_FBB')))
_t494 = '1IN+ 1IN- FEEDBACK DTC CT RT GND C1 E1 E2 C2 VCC OUTPUT_CTRL REF 2IN- 2IN+'
base.DRAWN['D0008A']['mc33063a'] = 29
F['mc33063a'] = fam(family='MC33063A/MC34063A',
 parts={'MC33063ADR':dict(pkg='D8',pins='SWC SWE CT GND FB VCC IPK DRC',out='-40 to 85 C',rows='ta_max_C|4|-40//85|1|free-air temperature'),
  'MC34063ADR':dict(pkg='D8',pins='SWC SWE CT GND FB VCC IPK DRC',out='0 to 70 C',rows='ta_max_C|4|0//70|1|free-air temperature')},
 summary='3-40 V input step-up, step-down or inverting converter with an integrated 1.5 A bipolar Darlington switch, gated oscillator up to 100 kHz by a capacitor, peak current limit by a sense resistor, 1.25 V reference, {out}',
 rows='''vin_V|4|3//40|1|recommended operating conditions
vin_abs_max_V|4|//40|1|VCC
switch_current_A|4|//1.5|1|absolute maximum
tj_max_C|4|//150|1|absolute maximum
theta_ja_K_W|4|/97/|1|D package
clock_kHz|4|24/33/42|1|1 nF, 25 C
clock_max_kHz|1|//100|1|front page|text
charge_current_uA|4|24/35/42|1|timing capacitor, 25 C
discharge_current_uA|4|140/220/260|1|timing capacitor, 25 C
current_sense_threshold_mV|4|250/300/350|1|VCC to IPK, 25 C
drop_on_V|5|/1/1.3|1|1 A, pins 1 and 8 connected (Darlington)
drop_on_saturated_V|5|/0.45/0.7|1|1 A, driver collector through 82 ohm to VCC
reference_V|5|1.225/1.25/1.275|1|25 C; 1.21 to 1.29 over the full range
quiescent_uA|5|//4|1000|VCC 5 to 40 V, 1 nF
''',
 equations=dict(clock_setting=dict(expr='C_T = 4e-5*t_ON (F, s), with t_ON + t_OFF = 1/f and the ratio of the two from the input and output voltage',src='ds',loc='p. 14 table of the step-up converter',set_by='capacitor',check='t_ON 15 us: 600 pF (computed)'),
  output_setting=divider(1.25,'p. 14 table, last row',12,1.2,top='R2',low='R1'),current_limit_setting=noset('R_SC = 0.3 V/I_pk, between VCC and IPK','p. 14 table','1.2 A: 0.25 ohm (computed)')),
 gaps=[NO_ON,('clock_range_kHz','the front page gives only an upper end, 100 kHz (clock_max_kHz)'),('current_limit_A','set by the sense resistor outside, up to 1.5 A peak; see equations.current_limit_setting'),('vout_V','no range in the sheet: it depends on the circuit around the switch')])
F['tlv62585'] = fam(family='TLV62585',
 parts={'TLV62585DRLR':dict(pkg='DRL',pins='GND SW VIN EN FB NC',f='no power-good output',rows=''),'TLV62585PDRLR':dict(pkg='DRL',pins='GND SW VIN EN FB PG',f='power good',rows='')},
 summary='2.5-5.5 V input, 3 A synchronous step-down converter with integrated 56/32 mohm switches, 1.5 MHz, adaptive off-time with peak current control, pulse skipping at light load, 0.6 V reference, {f}, SOT-563',
 rows='''vin_V|5|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|VIN, EN, PG
vout_V|5|0.6//5.5|1|recommended operating conditions, up to the input voltage
iout_max_A|5|0//3|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'132.7 43.8 27.3 1.2 26.6 -')+'''
quiescent_uA|6|/35/|1|no load, not switching
shutdown_uA|6|/0.7/2|1|EN low
uvlo_falling_V|6|/2.3/2.45|1|VIN falling
tsd_C|6|/150/|1|TJ rising
reference_V|6|588/600/612|0.001|PWM mode, TJ -40 to 125 C
switch_high_side_mohm|6|/56/|1|
switch_low_side_mohm|6|/32/|1|
current_limit_A|6|4/4.6/|1||type:peak (high-side switch)
clock_kHz|6|/1.5/|1000|VOUT 1.8 V, 1 A
''',
 equations=dict(clock_setting=fixed('Fixed by the internal off-time, 1.5 MHz typ; no setting pin','p. 6 PWM switching frequency'),output_setting=divider(.6,'p. 10 eq. 2',1.8,100)),gaps=[NO_ON])
_p130 = 'SW SW SW PG FB AGND FSW DEF SS/TR AVIN PVIN PVIN EN VOS PGND PGND EP'
for _s,_i,_v,_vo,_l in (('tlv62130',3,3,5.5,'3.6/4.2/'),('tlv62150',1,4,5,'1.4/1.7/')):
    F[_s] = fam(family=_s.upper(),pad='AGND',parts={f'{_s.upper()}{a}RGTR':dict(pkg='RGT',pins=_p130,m=m,rows='') for a,m in (('','PG open while off'),('A','PG low while off'))},
     summary=f'{_v}-17 V input, {_i} A synchronous step-down converter with integrated 90/40 mohm switches, DCS-Control, 2.5 or 1.25 MHz by a pin, output 0.9 to {_vo} V by a divider with a +5 % pin, soft start and tracking, 0.8 V reference, '+'{m}, VQFN-16',
     rows=f'''vin_V|6|{_v}//17|1|
vin_abs_max_V|5|-0.3//20|1|AVIN, PVIN
vout_V|6|0.9//{_vo}|1|VIN at or above VOUT
iout_max_A|1|//{_i}|1|front page|text
tj_max_C|5|-40//125|1|recommended operating conditions
{theta(5,'45 53.6 17.4 1.1 17.4 4.5')}
quiescent_uA|6|/19/27|1|no load, not switching
shutdown_uA|6|/1.5/4|1|EN low
uvlo_falling_V|6|2.6/2.7/2.8|1|VIN falling
tsd_C|6|/160/|1|
soft_start_current_uA|6|2.3/2.5/2.7|1|SS/TR
switch_high_side_mohm|6|/90/|1|VIN at or above 6 V
switch_low_side_mohm|6|/40/|1|VIN at or above 6 V
current_limit_A|6|{_l}|1|VIN 12 V, TA 25 C|type:peak (high-side switch)
reference_V|6|780/800/820|0.001|PWM mode
on_time_min_ns|11|/80/|1|for very small output voltages|text
clock_kHz|10|/2.5/|1000|FSW low; 1.25 MHz with FSW high|text
''',
     equations=dict(clock_setting=dict(expr='FSW low: 2.5 MHz typ; FSW high: 1.25 MHz typ (start with FSW low)',src='ds',loc='p. 10 section 8.3.5',set_by='pin'),output_setting=divider(.8,'p. 14 eq. 6' if _i==3 else 'p. 14 programming the output voltage',3.3,120)),
     literal=span(1250,2500,'typical values of the two settings of FSW','p. 10 section 8.3.5'))
base.PACKAGE['DMQ'] = ('DMQ0006A','VSON-HR-6 (DMQ0006A)',[1.5,1.5,1],[['1',-.65,-.5,.6,.25],['2',-.65,0,.6,.25],['3',-.65,.5,.6,.25],['4',.45,.5,1,.2],['5',.45,0,1,.2],['6',.45,-.5,1,.2]],'0.65 0.45 0.5 0.6 0.25 1 0.2')
F['tlv62595'] = fam(family='TLV62595',parts={'TLV62595DMQR':dict(pkg='DMQ',pins='EN PG FB GND SW VIN',rows='')},
 summary='2.5-5.5 V input, 4 A synchronous step-down converter with integrated 26/25 mohm switches, DCS-Control, 2.2 MHz, output 0.6 to 4 V, 10 uA quiescent current, power good, 1 % 0.6 V reference, 1.5 mm x 1.5 mm QFN',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, FB, EN, PG
vout_V|4|0.6//4.0|1|recommended operating conditions
iout_max_A|4|0//4|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'129.5 103.9 33.1 3.8 33.1 -')+'''
quiescent_uA|5|/10/|1|no load, not switching
shutdown_uA|5|/0.05/|1|EN low
uvlo_falling_V|5|2.1/2.2/2.3|1|VIN falling
tsd_C|5|/150/|1|TJ rising
reference_V|5|594/600/606|0.001|PWM mode
switch_high_side_mohm|5|/26/|1|
switch_low_side_mohm|5|/25/|1|
current_limit_A|5|4.8/5.6/|1||type:peak (high-side switch)
clock_kHz|5|/2.2/|1000|VOUT 1.8 V, 1 A
''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 2.2 MHz typ; no setting pin','p. 5 PWM switching frequency'),output_setting=divider(.6,'p. 11 section 8.2.2.2',1.8,100)),gaps=[NO_ON])
F['tlv62090'] = fam(family='TLV62090',pad='AGND',parts={'TLV62090RGTR':dict(pkg='RGT',pins='SW SW DEF PG FB AGND CP CN SS AVIN PVIN PVIN EN PGND PGND VOS EP',rows='')},
 summary='2.5-5.5 V input, 3 A synchronous step-down converter with integrated 50/40 mohm switches, DCS-Control, 1.4 MHz, output from 0.8 V, 20 uA quiescent current, power good, adjustable soft start, 0.8 V reference, VQFN-16',
 rows='''vin_V|5|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|PVIN, AVIN
iout_max_A|1|//3|1|title of the sheet|text
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'47 60 20 1.5 20 5.3')+'''
vout_V|6|0.8//5.5|1|up to the input voltage
quiescent_uA|6|/20/|1|not switching, into PVIN and AVIN
shutdown_uA|6|/0.6/5|1|into PVIN and AVIN
uvlo_falling_V|6|2.1/2.2/2.3|1|VIN falling
tsd_C|6|/150/|1|rising
soft_start_current_uA|6|6.3/7.5/8.7|1|
switch_high_side_mohm|6|/50/|1|500 mA
switch_low_side_mohm|6|/40/|1|500 mA
current_limit_A|6|3.7/4.6/5.5|1||type:peak (high-side switch)
clock_kHz|6|/1.4/|1000|3 A
reference_V|6|/0.8/|1|PWM mode; 1.4 % at 1 A
''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 1.4 MHz typ; no setting pin','p. 6 switching frequency'),output_setting=divider(.8,'p. 17 setting the output voltage',1.8,100)),gaps=[NO_ON])
PACKAGE['DDC5'] = ('DDC0005A','SOT-23-5 thin (DDC0005A)',[2.9,1.6,1.1],[['1',-1.35,-.95,1.1,.6],['2',-1.35,0,1.1,.6],['3',-1.35,.95,1.1,.6],['4',1.35,.95,1.1,.6],['5',1.35,-.95,1.1,.6]],'1.1 0.6 0.95 2.7')
PACKAGE['DRY'] = ('DRY0006A','USON-6 (DRY0006A)',[1,1.45,.6],[['1',-.275,-.5,.35,.2],['2',-.3,0,.3,.2],['3',-.3,.5,.3,.2],['4',.3,.5,.3,.2],['5',.3,0,.3,.2],['6',.3,-.5,.3,.2]],'0.35 0.3 0.2 0.5 0.6')
PACKAGE['DSS12A'] = ('DSS0012A','WSON-12 (DSS0012A)',[2,3,.8],dual(12,1.9,.5,.5,.25,pad=(.9,2)),'0.5 0.25 1.9 0.9 2')
_th224 = dict(DRV='67.8 88.5 37.2 2.0 37.6 7.9',DDC5='226.9 40.7 48.8 0.5 48.1 -')


def b2240(pkg,tp,cp,ref=None,v=None,c='',vp=3,more=''):
    """One part of the 2.25 MHz TPS62240 group: package, pages of the thermal and characteristic tables, fixed output and its page."""
    return dict(pkg=pkg,**({'vout':v} if v else {}),pins='SW MODE FB EN VIN GND EP' if pkg=='DRV' else 'VIN GND EN FB SW',out=f'{v} V output' if v else 'output from 0.6 V by a divider',
                f='mode pin' if pkg=='DRV' else c,rows=theta(tp,_th224[pkg])+'\n'+(f'output_V|{vp}|/{v}/|1|fixed output|text' if v else ref or f'reference_V|{cp}|/600/|0.001|PWM mode; 1.5 % at the feedback pin')+more)


_o224 = dict(expr='Adjustable part: V_OUT = 0.6 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground); fixed parts have no divider outside',src='ds',check='R1 360 kohm, R2 180 kohm: 1.8 V (computed)')
F['tps62240'] = fam(family='TPS62240',
 parts={'TPS62240DRVR':b2240('DRV',4,5),'TPS62240DDCR':b2240('DDC5',4,5,c='no mode pin'),'TPS62242DRVR':b2240('DRV',4,5,v=1.2),'TPS62243DRVR':b2240('DRV',4,5,v=1.8)},
 summary='2-6 V input, 300 mA synchronous step-down converter with integrated 240/180 mohm switches, 2.25 MHz fixed frequency, pulse-frequency mode at light load, 15 uA quiescent current, {out}, {f}',
 rows='''vin_V|4|2//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
iout_max_A|5|//300|0.001|VIN 2.3 to 6 V; 150 mA from 2 to 2.3 V
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/15/|1|PFM mode, not switching
shutdown_uA|5|/0.1/1|1|EN low
uvlo_falling_V|5|/1.85/|1|VIN falling
uvlo_rising_V|5|/1.95/|1|VIN rising
switch_high_side_mohm|5|/240/480|1|VIN 3.6 V, TA 25 C
switch_low_side_mohm|5|/180/380|1|VIN 3.6 V, TA 25 C
current_limit_A|5|0.56/0.7/0.84|1|VIN 3.6 V|type:peak (both switches)
tsd_C|5|/140/|1|
clock_kHz|5|2/2.25/2.5|1000|VIN 2 to 6 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ (2 to 2.5 MHz); no setting pin','p. 5 oscillator frequency'),output_setting=dict(_o224,loc='p. 10 eq. 2')),gaps=[NO_ON,('reference_V','fixed output: the divider is inside')])
# TPS62260DDCR is left out: the board record tps62260.json carries the thermal values of the DRV package for every TPS62260.
F['tps62260'] = fam(family='TPS62260',
 parts={'TPS62260DRVR':b2240('DRV',4,5),'TPS62261DRVR':b2240('DRV',4,5,v=1.8),'TPS62262DRVR':b2240('DRV',4,5,v=1.2),'TPS62262DDCR':b2240('DDC5',4,5,v=1.2,c='no mode pin'),'TPS62263DRVR':b2240('DRV',4,5,v=2.5)},
 summary='2-6 V input, 600 mA synchronous step-down converter with integrated 240/185 mohm switches, 2.25 MHz fixed frequency, pulse-frequency mode at light load, 15 uA quiescent current, {out}, {f}',
 rows='''vin_V|4|2//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
iout_max_A|5|//600|0.001|VIN 2.5 to 6 V; 300 mA from 2.3 to 2.5 V, 150 mA from 2 to 2.3 V
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/15/|1|PFM mode, not switching
shutdown_uA|5|/0.1/1|1|EN low
uvlo_falling_V|5|/1.85/|1|VIN falling
uvlo_rising_V|5|/1.95/|1|VIN rising
switch_high_side_mohm|5|/240/480|1|VIN 3.6 V, TA 25 C
switch_low_side_mohm|5|/185/380|1|VIN 3.6 V, TA 25 C
current_limit_A|5|0.8/1/1.2|1|VIN 3.6 V|type:peak (both switches)
tsd_C|5|/140/|1|
clock_kHz|5|2/2.25/2.5|1000|VIN 2 to 6 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ (2 to 2.5 MHz); no setting pin','p. 5 oscillator frequency'),output_setting=dict(_o224,loc='p. 11 output voltage setting')),gaps=[NO_ON,('reference_V','fixed output: the divider is inside')])
_q256 = '\nquiescent_uA|6|/15/|1|PFM mode, not switching'
_r256 = 'reference_V|6|/600/|0.001|PWM mode; 2.5 % at the feedback pin'
F['tps62560'] = fam(family='TPS62560',
 parts={'TPS62560DRVR':b2240('DRV',5,6,_r256+_q256),'TPS62561DDCR':b2240('DDC5',5,6,_r256+'\nquiescent_uA|6|/3.8/|1000|PWM mode, switching, no load, VIN 3 V, output 1.8 V',c='forced PWM only'),'TPS62562DRVR':b2240('DRV',5,6,v=1.8,vp=4,more=_q256)},
 summary='2.5-5.5 V input, 600 mA synchronous step-down converter with integrated 252/194 mohm switches, 2.25 MHz fixed frequency, {out}, {f}',
 rows='''vin_V|5|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|input voltage
iout_max_A|6|//600|0.001|VIN 2.5 to 5.5 V
tj_max_C|5|-40//125|1|recommended operating conditions
shutdown_uA|6|/0.5/|1|EN low
uvlo_falling_V|6|/1.85/|1|VIN falling
uvlo_rising_V|6|/1.95/|1|VIN rising
switch_high_side_mohm|6|/252/492|1|VIN 3.6 V, TA 25 C
switch_low_side_mohm|6|/194/391|1|VIN 3.6 V, TA 25 C
current_limit_A|6|0.8/1/1.2|1|VIN 3.6 V|type:peak (both switches)
tsd_C|6|/140/|1|
clock_kHz|6|/2.25/|1000|VIN 2 to 5.5 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ; no setting pin','p. 6 oscillator frequency'),output_setting=dict(_o224,loc='p. 11 output voltage setting')),gaps=[NO_ON,('reference_V','fixed output: the divider is inside')],
 notes=['The recommended output range of the adjustable parts starts at 0.85 V.'])
F['tps62230'] = fam(family='TPS62230',
 parts={f'TPS{n}DRYR':dict(pkg='DRY',vout=v,pins='MODE SW VIN GND EN FB',out=f'{v} V output, {f} MHz',rows=f'output_V|4|/{t}/|1|fixed output; 2 % at 25 C in PWM mode|text\nclock_kHz|4|/{f}/|1000|device comparison table; the converter has no oscillator|text')
        for n,v,t,f in (('62230',2.5,'2.5',3),('62231',1.8,'1.8',3),('62232',1.2,'1.2',3),('62233',3.0,'3.0',3),('62237',3.3,'3.3',2),('62239',1.0,'1.0',3))},
 summary='2.05-6 V input, 500 mA synchronous step-down converter with integrated 600/350 mohm switches, fixed {out}, adaptive on-time, pulse-frequency mode at light load, 22 uA quiescent current, 1 mm x 1.45 mm USON',
 rows='''vin_V|7|2.05//6|1|
vin_abs_max_V|5|-0.3//7|1|VIN and SW
iout_max_A|6|//500|0.001|VIN at least 3 to 3.6 V, output at least 1 V below; 350 mA from 2.5 V|text
tj_max_C|6|-40//125|1|recommended operating conditions
'''+theta(6,'294.5 166.5 166.1 27.3 159.9 -')+'''
quiescent_uA|7|/22/40|1|PFM mode, not switching
shutdown_uA|7|/0.1/1|1|EN low
uvlo_falling_V|7|/1.8/1.9|1|VIN falling
uvlo_rising_V|7|/1.9/2.05|1|VIN rising
switch_high_side_mohm|7|/600/850|1|VIN 3.6 V
switch_low_side_mohm|7|/350/480|1|VIN 3.6 V
current_limit_A|7|690/850/1050|0.001|VIN 3.6 V, open loop|type:peak (high-side switch)
current_limit_valley_A|7|550/840/1220|0.001|VIN 3.6 V, open loop
tsd_C|7|/150/|1|
on_time_min_ns|7|/135/|1|PWM mode, no load
''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, nominally 2 or 3 MHz with the part number; no setting pin','p. 4 device comparison table'),output_setting=noset('Fixed output, set inside the part; FB is the sense input','p. 4 device comparison table','TPS62231: 1.8 V')),gaps=[('reference_V','fixed output: the 0.7 V reference and the divider are inside')])
F['tps62740'] = fam(family='TPS62740',
 parts={'TPS62740DSSR':dict(pkg='DSS12A',m='300 mA',rows='iout_max_A|5|//300|0.001|input at least 0.7 V above the output\ncurrent_limit_A|6|480/600/720|0.001|VIN 2.2 to 5.5 V|type:peak (high-side switch)',pins='VIN SW GND CTRL VOUT LOAD PG VSEL4 VSEL3 VSEL2 VSEL1 EN EP'),
        'TPS62742DSSR':dict(pkg='DSS12A',m='400 mA',rows='iout_max_A|5|//400|0.001|VIN at least 3 V and 0.7 V above the output\ncurrent_limit_A|6|590/650/740|0.001|VIN 3 to 5.5 V|type:peak (high-side switch)',pins='VIN SW GND CTRL VOUT LOAD PG VSEL4 VSEL3 VSEL2 VSEL1 EN EP')},
 summary='2.2-5.5 V input, {m} synchronous step-down converter for low-power systems with integrated 0.6/0.36 ohm switches, 360 nA quiescent current, up to 2 MHz, output 1.8 to 3.3 V in 0.1 V steps by four pins, switched load output, power good',
 rows='''vin_V|5|2.2//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN
vout_V|6|1.8//3.3|1|set by VSEL1 to VSEL4
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'61.8 70.9 25.7 1.9 25.7 7.2')+'''
quiescent_uA|5|/360/1800|0.001|not switching, output 1.8 V, CTRL low
shutdown_uA|5|/70/1000|0.001|EN low
uvlo_rising_V|5|/2.075/2.15|1|VIN rising
uvlo_falling_V|5|/1.925/2|1|VIN falling
switch_high_side_mohm|5|/0.6/0.85|1000|VIN 3.6 V, 50 mA
switch_low_side_mohm|5|/0.36/0.5|1000|VIN 3.6 V, 50 mA
on_time_min_ns|6|/225/|1|VIN 3.6 V, output 2 V, no load
''',
 equations=dict(clock_setting=dict(expr='Fixed by the internal control (DCS-Control), up to 2 MHz; no setting pin',src='ds',loc='p. 9 section 9.1',set_by='fixed',check='p. 9: up to 2 MHz'),output_setting=noset('V_OUT = 1.8 V + 0.1 V*(8*VSEL4 + 4*VSEL3 + 2*VSEL2 + VSEL1), each pin 0 or 1','p. 4 table of output voltages','VSEL4 to VSEL1 = 1111: 3.3 V')),
 gaps=[NO_REF,('clock_kHz','the sheet only says up to 2 MHz, varying with the input voltage')])
F['tps62125'] = fam(family='TPS62125',parts={'TPS62125DSGR':dict(pkg='DSG',pins='GND VIN EN EN_hys FB VOS SW PG EP',rows='')},
 summary='3-17 V input, 300 mA synchronous step-down converter with integrated 1.5/0.6 ohm switches, DCS-Control up to 1 MHz, 13 uA quiescent current, enable comparator with adjustable threshold and hysteresis, output 1.2 to 10 V, power good, WSON-8',
 rows='''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|5|1.2//10|1|
iout_max_A|4|//300|0.001|VIN 6 to 17 V; 200 mA below 6 V
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'65.2 93.3 30.1 0.5 47.4 7.2')+'''
quiescent_uA|5|/13/23|1|not switching, EN at VIN
shutdown_uA|5|/0.35/2.4|1|enable comparator off, EN below 0.4 V
uvlo_falling_V|5|/2.8/2.85|1|VIN falling
uvlo_rising_V|5|/2.9/2.95|1|VIN rising
en_threshold_V|5|1.16/1.20/1.24|1|EN rising
switch_high_side_mohm|5|/1.5/2.6|1000|VIN 12 V, 100 mA
switch_low_side_mohm|5|/0.6/1|1000|VIN 12 V, 100 mA
current_limit_A|5|600/750/900|0.001|VIN 12 V|type:peak (high-side switch)
on_time_min_ns|5|/500/|1|VIN 5 V, output 2.5 V
tsd_C|5|/150/|1|
reference_V|5|/0.808/|1|2.5 %; the sheet uses 0.8 V to choose the divider
clock_kHz|10|/1/|1000|PWM mode, about; varies with input, output and inductance|text
''',
 equations=dict(clock_setting=fixed('Fixed by the internal minimum on-time and the ripple control, up to about 1 MHz; no setting pin','p. 10 PWM mode'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 13 eq. 5, p. 14',check='R1 1800 kohm, R2 576 kohm: 3.3 V (sheet table)')))
F['tps62110'] = fam(family='TPS62110',
 parts={'TPS62110RSAR':dict(pkg='RSA',out='output 1.2 to 16 V by a divider',rows='reference_V|7|/1.153/|1|2 %\nvout_V|7|1.153//16|1|adjustable'),
        'TPS62111RSAR':dict(pkg='RSA',vout=3.3,out='3.3 V output',rows='output_V|4|/3.3/|1|3 %|text'),'TPS62112RSAR':dict(pkg='RSA',vout=5,out='5 V output',rows='output_V|4|/5/|1|3 %|text')},
 summary='3.1-17 V input, 1.5 A synchronous step-down converter with integrated 165/145 mohm switches, 1 MHz fixed frequency, synchronizable from 0.8 to 1.4 MHz, {out}, low-battery comparator, power good, VQFN-16',
 rows='''vin_V|5|3.1//17|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|VIN, VINA
iout_max_A|7|/1500/|0.001|input at least 6 V; 1.2 A from 4.3 V, 0.5 A from 3.5 V
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'48.2 45.4 16.3 0.5 16.4 3.3')+'''
quiescent_uA|6|/20/|1|no load, SYNC low, 7.2 V, 25 C
shutdown_uA|6|/1.5/5|1|EN low
uvlo_falling_V|6|2.8/3/3.1|1|input falling
switch_high_side_mohm|6|/165/250|1|input at least 5.4 V, 350 mA
switch_low_side_mohm|6|/145/200|1|input at least 5.4 V, 350 mA
current_limit_A|6|2100/2400/2600|0.001|7.2 V in, 3.3 V out|type:peak (P-channel switch)
clock_kHz|7|900/1000/1100|1|
clock_sync_kHz|7|800//1400|1|clock at SYNC
on_time_min_ns|7|100//|1|main switch
tsd_C|7|/145/|1|
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1 MHz typ (900 to 1100 kHz); a clock at SYNC overrides it from 800 to 1400 kHz','p. 7 oscillator frequency'),
  output_setting=dict(expr='Adjustable part: V_OUT = 1.153 V*(R1 + R2)/R2 (R1 from V_OUT to FB); fixed parts have no divider outside',src='ds',loc='p. 16 eq. 3',check='R1 187 kohm, R2 100 kohm: 3.31 V (computed)')),gaps=[('reference_V','fixed output: the divider is inside')])
for _k,_p in F['tps62110']['parts'].items():
    _p['pins'] = 'PGND VIN VIN EN SYNC LBO LBI VINA AGND FB GND GND PG SW SW PGND EP'
F['tps62410'] = fam(family='TPS62410',parts={'TPS62410DRCR':dict(pkg='DRC',pins='ADJ2 MODE/DATA VIN FB1 DEF_1 SW1 EN1 GND EN2 SW2 EP',rows='')},
 summary='2.5-6 V input, dual 800 mA synchronous step-down converter with integrated 280/200 mohm switches, 2.25 MHz fixed frequency, outputs from 0.6 V by dividers or a one-wire interface, 32 uA quiescent current with both converters on, VSON-10',
 rows='''vin_V|4|2.5//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
iout_max_A|1|//800|0.001|each converter; title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'45.9 64.3 20.4 1.3 20.6 2.8')+'''
quiescent_uA|5|/32/48|1|both converters on, PFM mode, not switching
quiescent_one_channel_uA|5|/19/29|1|one converter on, PFM mode, not switching
shutdown_uA|5|/1.2/3|1|both off, VIN 3.6 V
uvlo_falling_V|5|/1.5/2.35|1|VIN falling
switch_high_side_mohm|6|/280/620|1|VIN 3.6 V
switch_low_side_mohm|6|/200/450|1|VIN 3.6 V
current_limit_A|6|1/1.2/1.38|1|each converter|type:peak (both switches)
tsd_C|6|/150/|1|
clock_kHz|6|2/2.25/2.5|1000|
reference_V|6|/600/|0.001|
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ (2 to 2.5 MHz); no setting pin','p. 6 oscillator frequency'),
  output_setting=dict(expr='V_OUT1 = 0.6 V*(1 + R11/R12), R11 from V_OUT1 to DEF_1; V_OUT2 = 0.6 V*(1 + R21/R22), R21 from V_OUT2 to ADJ2',src='ds',loc='p. 19 eq. 4 and 5',check='360 kohm and 180 kohm: 1.8 V (computed)')),gaps=[NO_ON])
F['tps62065'] = fam(family='TPS62065',pad='AGND',
 parts={'TPS62065DSGR':dict(pkg='DSG',f='mode pin',pins='PGND SW AGND FB EN MODE AVIN PVIN EP',rows=''),'TPS62067DSGR':dict(pkg='DSG',f='power good',pins='PGND SW AGND FB EN PG AVIN PVIN EP',rows='')},
 summary='2.9-6 V input, 2 A synchronous step-down converter with integrated 120/90 mohm switches, 3 MHz fixed frequency, pulse-frequency mode at light load, 18 uA quiescent current, output discharge, 0.6 V reference, {f}, WSON-8',
 rows='''vin_V|4|2.9//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|AVIN, PVIN
vout_V|4|0.8//6|1|up to the input voltage|text
iout_max_A|4|//2000|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'65.3 74.2 35.4 2.2 36 12.8')+'''
quiescent_uA|5|/18/|1|PFM mode, not switching
shutdown_uA|5|/0.1/1|1|EN low
uvlo_falling_V|5|1.73/1.78/1.83|1|VIN falling
uvlo_rising_V|5|1.9/1.95/1.99|1|VIN rising
switch_high_side_mohm|5|/120/180|1|VIN 3.6 V
switch_low_side_mohm|5|/90/130|1|VIN 3.6 V
current_limit_A|5|2300/2750/3300|0.001|VIN 2.9 to 6 V|type:peak (both switches)
tsd_C|5|/150/|1|
clock_kHz|5|2.6/3/3.4|1000|VIN 2.9 to 6 V
reference_V|5|/600/|0.001|PWM mode; 1.5 % at the feedback pin
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 3 MHz typ (2.6 to 3.4 MHz); no setting pin','p. 5 oscillator frequency'),output_setting=divider(.6,'p. 12 output voltage setting',1.8,100)),gaps=[NO_ON])
PACKAGE['RPJ'] = ('RPJ0009A','VQFN-HR-9 (RPJ0009A)',[1.5,2,1],[['1',-.625,-.25,.65,.2],['2',-.625,.25,.65,.2],['3',-.625,.75,.65,.2],['4',.45,.75,1,.2],['5',.625,.25,.65,.2],['6',.45,-.25,1,.2],['7',.5,-.925,.25,.55],['8',0,-.925,.25,.55],['9',-.5,-.925,.25,.55]],'0.625 0.45 0.65 0.2 0.25 0.925 0.55')
PACKAGE['YFP6C'] = ('YFP0006-C01','DSBGA-6 (YFP0006-C01)',[1.2,.8,.5],PACKAGE['YFP6'][3],'0.4 0.23')
PACKAGE['YWC6'] = ('YWC0006A','PowerWCSP-6 (YWC0006A)',[1.2,.8,.3],[[f'{"ABC"[r]}{c+1}',(-.274,.165)[c],round((r-1)*.43,4),(.15,.368)[c],(.237,.177,.237)[r]] for r in range(3) for c in range(2)],'0.439 0.165 0.43 0.15 0.368 0.237 0.177')
_g62088 = dict(balls='A1=EN A2=VIN B1=PG B2=SW C1=FB C2=GND')
def b2088(pkg,rows,out='output 0.6 to 4 V by a divider',v=None,pfm=True,i=3): return dict(_g62088,pkg=pkg,**({'vout':v} if v else {}),out=out,m=f'{i} A',f='pulse skipping at light load' if pfm else 'forced PWM',
 rows=theta(4,'141.3 1.7 47.3 0.5 47.5 -' if pkg=='YFP6C' else '130.9 1.1 27.3 0.7 27.2 -')+f'\niout_max_A|4|0//{i}|1|recommended operating conditions\ncurrent_limit_A|5|'+('3.6/4.3/5.0' if i==3 else '2.7/3.3/3.9')+'|1||type:peak (high-side switch)\n'
 +('quiescent_uA|5|/4/10|1|no load, not switching\n' if pfm else 'quiescent_uA|5|/8/|1000|no load, forced PWM\n')+rows)
_r2088 = 'reference_V|5|594/600/606|0.001|PWM mode\nvout_V|4|0.6//4.0|1|recommended operating conditions'
F['tps62088'] = fam(family='TPS62088',
 parts={'TPS62088YFPR':b2088('YFP6C',_r2088),'TPS62088YWCR':b2088('YWC6',_r2088),
  'TPS6208812YFPR':b2088('YFP6C','output_V|5|1.188/1.2/1.212|1|PWM mode','1.2 V output',1.2),'TPS6208818YFPR':b2088('YFP6C','output_V|5|1.782/1.8/1.818|1|PWM mode','1.8 V output',1.8),
  'TPS6208833YFPR':b2088('YFP6C','output_V|5|3.267/3.3/3.333|1|PWM mode','3.3 V output',3.3),
  'TPS62088AYFPR':b2088('YFP6C',_r2088,pfm=False),'TPS62089AYFPR':b2088('YFP6C',_r2088,pfm=False,i=2)},
 summary='2.4-5.5 V input, {m} synchronous step-down converter with integrated 26/26 mohm switches, DCS-Control, 4 MHz, {out}, {f}, output discharge, power good',
 rows='''vin_V|4|2.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, FB, EN, PG
tj_max_C|4|-40//125|1|recommended operating conditions
shutdown_uA|5|/0.05/0.5|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|2.1/2.2/2.3|1|VIN falling
tsd_C|5|/150/|1|TJ rising
switch_high_side_mohm|5|/26/|1|
switch_low_side_mohm|5|/26/|1|
clock_kHz|5|/4/|1000|1 A, output 1.8 V
''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 4 MHz typ; no setting pin','p. 5 PWM switching frequency'),output_setting=dict(expr='Adjustable part: V_OUT = 0.6 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground, at most 100 kohm); fixed parts have FB on V_OUT',src='ds',loc='p. 11 eq. 3',check='R1 200 kohm, R2 100 kohm: 1.8 V (computed)')),
 gaps=[NO_ON,('reference_V','fixed output: the divider is inside')],notes=['The body is the middle of the printed range of the outline drawing.'])
_g62866 = lambda a2: grid([('AGND','A1'),(a2,'A2'),('VOS','A3'),('PGND','B1,B2,B3'),('SW','C1,C2,C3'),('VIN','D1,D2,D3'),('EN','E1'),('SDA','E2'),('SCL','E3')])
PACKAGE['YCG15'] = ('YCG0015','DSBGA-15 (YCG0015)',[1.78,1.05,.5],[[f'{"ABCDE"[r]}{c+1}',round((c-1)*.35,4),round((r-2)*.35,4),.2,.2] for r in range(5) for c in range(3)],'0.35 0.2')
F['tps62866'] = fam(family='TPS62864 and TPS62866',
 parts={f'TPS6286{n}0{x}YCGR':dict(pkg='YCG15',balls=_g62866('VSET/VID' if x=='A' else 'VSET/PG'),m=f'{i} A',f='second voltage by the VID pin' if x=='A' else 'power good',rows=f'iout_max_A|5|0//{i}|1|recommended operating conditions\ncurrent_limit_A|6|{l}|1||type:peak (high-side switch)\ncurrent_limit_valley_A|6|/{v}/|1|low-side switch, forward')
        for n,i,l,v in ((4,4,'5/5.5/6','4.5'),(6,6,'7/7.7/8.5','6.5')) for x in 'AB'},
 summary='2.4-5.5 V input, {m} synchronous step-down converter with integrated 7/6.5 mohm switches, DCS-Control, 2.4 MHz, start-up output 0.4 to 1.15 V by one resistor and I2C control, {f}, 4 uA quiescent current',
 rows='''vin_V|5|2.4//5.5|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'91.8 0.8 23.5 0.4 23.3 -')+'''
quiescent_uA|6|/4/10|1|no load, not switching
shutdown_uA|6|/0.1/1|1|EN low, TJ -40 to 85 C
uvlo_rising_V|6|2.2/2.3/2.4|1|VIN rising
uvlo_falling_V|6|2.1/2.2/2.3|1|VIN falling
tsd_C|6|/150/|1|TJ rising
switch_high_side_mohm|6|/7/|1|
switch_low_side_mohm|6|/6.5/|1|
clock_kHz|7|/2.4/|1000|1 A, output 0.9 V
''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 2.4 MHz typ; no setting pin','p. 7 PWM switching frequency'),
  output_setting=dict(expr='Start-up output by the resistor from VSET to AGND: 249 kohm 1.15 V, 205 1.10, 162 1.05, 133 1.00, 105 0.95, 86.6 0.90, 68.1 0.85, 56.2 0.80, 44.2 0.75, 36.5 0.70, 28.7 0.65, 23.7 0.60, 18.7 0.55, 15.4 0.50, 12.1 0.45, 10 0.40; afterwards by I2C',src='ds',loc='p. 12 and 13 table 8-1',method='table',check='133 kohm: 1.00 V')),
 gaps=[NO_ON,NO_REF],notes=['The body is the middle of the printed range of the outline drawing.'])
F['tps62810'] = fam(family='TPS62810',
 parts={f'TPS6281{n}RWYR':dict(pkg=None,pkgname='VQFN-HR-9 (RWY0009B)',body=[2,3,1],pins='MODE/SYNC VIN SW GND FB SS/TR COMP/FSET EN PG',m=f'{i} A',rows=f'iout_max_A|3|//{i}|1|device comparison table|text\ncurrent_limit_A|7|{l}|1|VIN 3 to 6 V|type:peak (high-side switch)')
        for n,i,l in ((1,1,'2.0/2.6/3.25'),(2,2,'2.8/3.4/4.2'),(3,3,'3.9/4.5/5.25'),(0,4,'4.8/5.6/6.55'))},
 summary='2.75-6 V input, {m} synchronous step-down converter with integrated 37/15 mohm switches, 2.25 MHz fixed or 1.8 to 4 MHz by a resistor, synchronizable, TJ to 150 C, 0.6 V reference, power good, soft start and tracking',
 rows='''vin_V|5|2.75//6|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6.5|1|VIN
vout_V|5|0.6//5.5|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
'''+theta(5,'71.1 37.2 16.4 0.9 16.1 -')+'''
quiescent_uA|6|/15/30|1|not switching
shutdown_uA|6|/1.5/26|1|EN at 0 V, typ at 25 C, max at 150 C
uvlo_rising_V|6|2.5/2.6/2.75|1|VIN rising
uvlo_falling_V|6|2.25/2.5/2.6|1|VIN falling
tsd_C|6|/170/|1|TJ rising
soft_start_current_uA|7|2.1/2.5/2.8|1|SS/TR
switch_high_side_mohm|7|/37/60|1|VIN at least 5 V
switch_low_side_mohm|7|/15/35|1|VIN at least 5 V
clock_kHz|7|2.025/2.25/2.475|1000|COMP/FSET at VIN or GND
clock_range_kHz|7|1.8//4|1000|by a resistor at COMP/FSET
on_time_min_ns|7|/50/75|1|high-side switch, VIN 3.3 V
reference_V|7|/0.6/|1|1 % in PWM mode
''',
 equations=dict(clock_setting=dict(expr='R_CF from COMP/FSET to GND: f = 18 MHz*kohm/R_CF (4.5 to 10 kohm), 60 MHz*kohm/R_CF (15 to 33 kohm) or 180 MHz*kohm/R_CF (45 to 100 kohm); the range also picks the compensation; COMP/FSET at GND or VIN: 2.25 MHz',src='ds',loc='p. 12 and 13 eq. 1 to 3',set_by='resistor',check='10 kohm: 1.8 MHz; 45 kohm: 4 MHz'),
  output_setting=divider(.6,'p. 17 eq. 7',1.8,100)),nolands='pads 1, 5, 7 and 8 are L-shaped; the land pattern was not transcribed, see the drawing in the sheet')
_e2903 = lambda c,o,vf: dict(clock_setting=dict(expr='A resistor from MODE/S-CONF to GND or a logic level selects 2.5 MHz or 1 MHz, read at start',src='ds',loc=c,set_by='pin',check='2.5 or 1 MHz'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2) with the external divider (R1 from V_OUT to FB/VSET); or 16 fixed outputs from 0.4 to 5.5 V by one resistor at FB/VSET',src='ds',loc=o,check='R1 200 kohm, R2 100 kohm: 1.8 V (computed)'))
F['tps62903'] = fam(family='TPS62903',parts={'TPS62903RPJR':dict(pkg='RPJ',pins='PG SW VOS GND EN VIN MODE/S-CONF SS/TR FB/VSET',rows='')},
 summary='3-17 V input, 3 A synchronous step-down converter with integrated 62/22 mohm switches, DCS-Control, 2.5 or 1 MHz by a pin, output 0.4 to 5.5 V by a divider or one resistor, 4 uA quiescent current, TJ to 150 C, 1.5 mm x 2 mm QFN',
 rows='''vin_V|4|3.0//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN
vout_V|4|0.4//5.5|1|recommended operating conditions
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
'''+theta(5,'97.2 74.4 25 2.7 24.7 -')+'''
quiescent_uA|5|/4/|1|power save mode, not switching
shutdown_uA|5|/0.27/3.5|1|EN at 0 V
uvlo_rising_V|5|2.85/2.925/3.0|1|VIN rising
uvlo_falling_V|5|2.7/2.775/2.85|1|VIN falling
tsd_C|5|/170/|1|TJ rising
switch_high_side_mohm|5|/62/111|1|VIN above 4 V, 0.5 A
switch_low_side_mohm|5|/22/40|1|VIN above 4 V, 0.5 A
current_limit_A|5|4.0/4.6/5.5|1||type:peak (high-side switch)
current_limit_valley_A|5|4.0/4.4/5.0|1|low-side switch
clock_kHz|6|/2.5/|1000|2.5 MHz setting; 1 MHz with the other
on_time_min_ns|6|/50/|1|
reference_V|6|/0.6/|1|external divider; 0.9 %
soft_start_current_uA|6|2.3/2.5/2.7|1|SS/TR
''',
 literal=span(1000,2500,'typical values of the two settings','p. 6 switching frequency'),equations=_e2903('p. 6, p. 10','p. 18 eq. 10',0))
F['tps62993-q1'] = fam(family='TPS62993-Q1',parts={'TPS62993QRYTRQ1':dict(pkg=None,pkgname='VQFN-HR-9 (RYT0009A)',body=[2,2.2,.9],pins='PG SW VOS GND EN VIN MODE/S-CONF SS/TR FB/VSET',rows='')},
 summary='3-10 V input, 3 A automotive synchronous step-down converter with integrated 62/22 mohm switches, DCS-Control, 2.5 or 1 MHz by a pin, output 0.4 to 5.5 V by a divider or one resistor, 4 uA quiescent current, TJ to 165 C',
 rows='''vin_V|5|3.0//10|1|recommended operating conditions
vin_abs_max_V|5|-0.3//12|1|VIN
vout_V|5|0.4//5.5|1|recommended operating conditions
iout_max_A|5|0//3|1|recommended operating conditions
tj_max_C|5|-40//165|1|recommended operating conditions
theta_ja_K_W|5|/97.2/|1|JEDEC board
'''+'\n'.join(theta(6,'- 74.4 25 2.7 24.7 -').split('\n'))+'''
quiescent_uA|6|/4/|1|power save mode, not switching
shutdown_uA|6|/0.27/3.5|1|EN at 0 V
uvlo_rising_V|6|2.85/2.925/3.0|1|VIN rising
uvlo_falling_V|6|2.71/2.79/2.87|1|VIN falling
tsd_C|6|168/175/185|1|TJ rising
switch_high_side_mohm|6|/62/111|1|VIN above 4 V, 0.5 A
switch_low_side_mohm|6|/22/41|1|VIN above 4 V, 0.5 A
current_limit_A|6|4/4.4/5|1||type:peak (high-side switch)
current_limit_valley_A|6|3.8/4.3/4.8|1|low-side switch
clock_kHz|7|/2.5/|1000|2.5 MHz setting; 1 MHz with the other
on_time_min_ns|7|/30/|1|
reference_V|7|/0.6/|1|external divider; 1.25 %
''',
 literal=span(1000,2500,'typical values of the two settings','p. 7 switching frequency'),equations=_e2903('p. 7','p. 1 features',0),nolands='pads 3, 4, 7 and 9 are L-shaped; the land pattern was not transcribed, see the drawing in the sheet')
for _s,_i,_hs,_ls,_f,_t,_iq,_en,_hl,_ll,_tsd,_fr,_uvr,_uvf,_n,_e in (
  ('tps54202h',2,148,78,500,'89.2 39.5 14.7 1.2 14.7 -','45','1.28/1.35','2.5/3.2/3.9','2/3/4.3',155,'390/500/630','3.9/4.2/4.4','3.4/3.7/3.9','pulse skipping at light load','p. 11 eq. 3'),
  ('tps54308',3,85,40,350,'87.1 35.5 14.4 0.9 14.2 -','300','1.21/1.28','4/5/5.9','3.1/4/5.5',165,'255/350/445','3.8/4.1/4.45','3.3/3.6/3.9','forced continuous conduction','p. 10 eq. 3')):
    F[_s] = fam(family=_s.upper(),parts={f'{_s.upper()}DDCR':dict(pkg='DDC',pins='GND SW VIN FB EN BOOT',rows='')},
     summary=f'4.5-28 V input, {_i} A synchronous step-down converter with integrated {_hs}/{_ls} mohm switches, {_f} kHz fixed frequency, peak current mode with internal compensation, {_n}, 0.596 V reference, hiccup',
     rows=f'''vin_V|4|4.5//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|VIN
iout_max_A|1|//{_i}|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,_t)}
quiescent_uA|5|/{_iq}/|1|not switching, FB at 1 V
shutdown_uA|5|/2/|1|EN low
uvlo_rising_V|5|{_uvr}|1|VIN rising
uvlo_falling_V|5|{_uvf}|1|VIN falling
en_threshold_V|5|/{_en}|1|EN rising
reference_V|5|0.581/0.596/0.611|1|VIN 12 V
switch_high_side_mohm|5|/{_hs}/|1|TA 25 C
switch_low_side_mohm|5|/{_ls}/|1|TA 25 C, VIN 12 V
current_limit_A|5|{_hl}|1||type:peak (high-side switch)
current_limit_valley_A|5|{_ll}|1|low-side switch, sourcing
clock_kHz|5|{_fr}|1|
on_time_min_ns|5|/110/|1|1 A
tsd_C|5|/{_tsd}/|1|rising
''',
     equations=dict(clock_setting=fixed(f'Fixed internal oscillator, {_f} kHz typ; no setting pin','p. 5 switching frequency'),output_setting=divider(.596,_e,5,13.3,'R2','R3')))
F['tps54335a'] = fam(family='TPS54335A',
 parts={'TPS54335ADDAR':dict(pkg='DDA8',pins='BOOT VIN PH GND VSENSE COMP EN RT EP',f='50 kHz to 1.5 MHz by a resistor, fixed 2 ms soft start',rows='clock_kHz|6|384/480/576|1|100 kohm from RT to ground\nclock_range_kHz|6|50//1500|1|by the resistor at RT\nsoft_start_ms|6|/2/|1|internal',
          equations=dict(clock_setting=dict(expr='R_RT = 55300*f^-1.025 (kohm, kHz), R_RT from RT to ground',src='ds',loc='p. 15 eq. 4',set_by='resistor',check='480 kHz: 98.7 kohm (computed)'))),
        'TPS54336ADDAR':dict(pkg='DDA8',pins='BOOT VIN PH GND VSENSE COMP EN SS EP',f='340 kHz, soft start by a capacitor',rows='clock_kHz|6|272/340/408|1|\nsoft_start_current_uA|6|/2.3/|1|SS',
          equations=dict(clock_setting=fixed('Fixed internal oscillator, 340 kHz typ (272 to 408 kHz); no setting pin','p. 6 switching frequency')))},
 summary='4.5-28 V input, 3 A synchronous step-down converter with integrated 128/84 mohm switches, peak current mode with external compensation, {f}, 0.8 V reference, hiccup, HSOIC-8',
 rows='''vin_V|4|4.5//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|VIN
vout_V|4|0.8//24|1|recommended operating conditions
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
'''+theta(5,'42.1 50.9 31.8 8 13.5 7.1')+'''
quiescent_uA|5|/310/800|1|not switching, VSENSE at 810 mV
shutdown_uA|5|/2/10|1|EN at 0 V
uvlo_rising_V|5|/4/4.5|1|VIN rising
en_threshold_V|5|/1.21/1.28|1|EN rising
reference_V|5|0.788/0.8/0.812|1|over temperature; 0.7936 to 0.8064 V at 25 C
switch_high_side_mohm|5|/128/230|1|BOOT-PH 6 V
switch_low_side_mohm|5|/84/170|1|VIN 12 V
current_limit_A|5|4/4.9/6.5|1||type:peak (high-side switch)
current_limit_valley_A|5|3.5/4.7/6.1|1|low-side switch, sourcing
tsd_C|6|160/175/|1|
on_time_min_ns|6|/94/145|1|2 A
''',
 equations=dict(output_setting=divider(.8,'p. 12 eq. 1',5,1.91)))
# TPS54228DRCR is left out: the board record tps54228.json carries the values of the DDA package for every TPS54228.
def dcap(pkg,t,p,pins): return dict(pkg=pkg,pins=pins,rows=theta(p,t))
_dA,_dB = 'EN VFB VREG5 SS GND SW VBST VIN EP','EN VFB VREG5 SS GND SW SW VBST VIN VIN EP'
for _s,_i,_io,_parts,_hs,_ls,_f,_fp,_iq,_sd,_ref,_ocl,_oc,_ss,_tsd,_tp,_e,_pg,_loff in (
  ('tps54226',2,'1|//2|1|front page|text',{'TPS54226PWPR':dcap('PWP14K','55.6 51.3 26.4 1.8 20.6 4.3',2,'VO VFB VREG5 SS GND PG EN PGND PGND SW SW VBST VIN VCC EP'),'TPS54226RGTR':dcap('RGT','46.1 58.1 18.8 1.3 18.8 4.8',2,'VFB VREG5 SS GND PG EN PGND PGND SW SW SW VBST VIN VIN VCC VO EP')},
     '/160/','/110/',700,7,'800/1200','1.8/10','757/765/773','2.5/3.1/4.5','inductor 2.2 uH','1.4/2.0/2.6',150,4,'p. 13 eq. 3',(3,2,3,3),'pulse skipping at light load, power good'),
  ('tps54228',2,'4|//2|1|recommended operating conditions',{'TPS54228DDAR':dcap('DDA8','45.3 54.8 16.2 6.6 16 8.5',5,_dA)},
     None,'/108/',700,9,'800/1200','5/10','749/765/781','2.5/3.3/4.7','inductor 2.2 uH','1.4/2/2.6',165,5,'p. 12 eq. 3',(4,4,4,5),'pulse skipping at light load'),
  ('tps54327',3,'1|//3|1|title of the sheet|text',{'TPS54327DDAR':dcap('DDA8','42.1 50.9 31.8 5 13.5 7.1',5,_dA),'TPS54327DRCR':dcap('DRC','43.9 55.4 18.9 0.7 19.1 5.3',5,_dB)},
     '/100/','/70/',700,8,'800/1200','1.8/10','749/765/781','3.5/4.2/5.7','inductor 1.5 uH, TA -20 to 85 C','1.4/2/2.6',165,5,'p. 11 eq. 2',(4,4,4,5),'forced continuous conduction'),
  ('tps54427',4,'11|0//4|1|typical application',{'TPS54427DDAR':dcap('DDA8','42.1 50.9 31.8 5 13.5 7.1',5,_dA),'TPS54427DRCR':dcap('DRC','43.2 53.8 18.2 0.6 18.3 4.7',5,_dB)},
     None,'/53/',650,9,'950/1400','3.0/10','757/765/773','4.6/5.3/6.8','inductor 1.5 uH','4.2/6.0/7.8',170,6,'p. 12 eq. 2',(4,4,4,5),'forced continuous conduction'),
  ('tps54627',6,'1|//6|1|title of the sheet|text',{'TPS54627DDAR':dcap('DDA8','43.5 49.4 25.6 7.4 25.5 5.2',4,_dA)},
     '/36/','/28/',650,10,'950/1400','3/10','757/765/773','6.7/7.3/8.9','inductor 1.5 uH','4.2/6/7.8',165,5,'p. 12 eq. 2',(4,3,4,5),'forced continuous conduction'),
  ('tps54329',3,'1|//3|1|front page|text',{'TPS54329DDAR':dcap('DDA8','42.1 50.9 31.8 5 13.5 7.1',2,'VBST VIN SW GND VFB VREG5 EN SS EP')},
     '/100/','/74/',650,7,'800/1200','4.3/10','749/765/781','3.5/4.2/5.7','inductor 1.5 uH','4.2/6.0/7.8',165,4,'p. 12 eq. 2',(3,2,3,3),'forced continuous conduction')):
    if _hs is None:
        for _m,_p in _parts.items():
            _p['rows'] += '\nswitch_high_side_mohm|5|'+{'TPS54228DDAR':'/155/','TPS54228DRCR':'/165/','TPS54427DDAR':'/70/','TPS54427DRCR':'/74/'}[_m]+'|1|25 C, VBST-SW 5.5 V'
    _pv,_pa,_pj,_pe = _pg
    F[_s] = fam(family=_s.upper(),parts=_parts,
     summary=f'4.5-18 V input, {_i} A synchronous step-down converter with integrated '+(f"{_hs.strip('/')}/{_ls.strip('/')} mohm" if _hs else {'tps54228':'155/108 mohm','tps54427':'70 or 74/53 mohm'}[_s])+f' switches, D-CAP2 adaptive on-time at {_f} kHz, {_loff}, 0.765 V reference, adjustable soft start',
     rows=f'''vin_V|{_pv}|4.5//18|1|recommended operating conditions
vin_abs_max_V|{_pa}|-0.3//20|1|VIN|text
iout_max_A|{_io}
tj_max_C|{_pj}|-40//{125 if _s=='tps54226' else 150}|1|{'absolute maximum ratings; the recommended conditions give ambient temperature only' if _s=='tps54228' else 'recommended operating conditions'}
quiescent_uA|{_pe}|/{_iq}|1|not switching, VFB at 0.8 V, 25 C
shutdown_uA|{_pe}|/{_sd}|1|EN at 0 V, 25 C
reference_V|{_pe}|{_ref}|0.001|output 1.05 V, continuous mode, 25 C
switch_low_side_mohm|{_pe}|{_ls}|1|25 C
current_limit_A|{_pe}|{_ocl}|1|{_oc}|type:valley (low side) ; note:the comparator limits the valley of the inductor current; the table does not say which current it states
soft_start_current_uA|{_tp if _s!='tps54228' else 5}|{_ss}|1|SS
tsd_C|{_tp}|/{_tsd}/|1|not tested
clock_kHz|{_fp}|/{_f}/|1|pseudo-constant|text
'''+(f'switch_high_side_mohm|{_pe}|{_hs}|1|25 C, VBST-SW 5.5 V\n' if _hs else ''),
     equations=dict(clock_setting=fixed(f'Fixed by the adaptive on-time, {_f} kHz; no setting pin',f'p. {_fp} PWM frequency and adaptive on-time control'),output_setting=divider(.765,_e,3.3,22.1) if _s!='tps54226' else dict(expr='To 2.5 V: V_OUT = 0.765 V*(1 + R1/R2). Above 2.5 V: V_OUT = (0.763 V + 0.0017*V_OUT_SET)*(1 + R1/R2), V_OUT_SET the wanted output. R1 from V_OUT to VFB, R2 from VFB to ground',src='ds',loc='p. 13 eq. 3 and 4',check=f'V_OUT 3.3 V with R2 22.1 kohm: R1 = {22.1*(3.3/(.763+.0017*3.3)-1):.1f} kohm (computed)')),gaps=[NO_ON])
for _s,_i,_hs,_ls,_vref,_t,_p,_ref,_hl,_ll,_cf,_cl,_ck,_on,_e,_o,_low in (
  ('tps54320',3,'57/103','50/87',.8,'42.8 39.4 15.9 0.9 15.9 3.9',(4,5,5,6),'0.792/0.800/0.808','4.2/6.2/','3.8/5.8/',1200,'R_RT = 60281*f^-1.033 (kohm, kHz), 240 to 40.2 kohm from RT/CLK to ground; a clock at RT/CLK overrides it','480 kHz: 102.4 kohm (computed)','97/135','p. 21 eq. 17','p. 12 eq. 1',10),
  ('tps54622',6,'26/40','19/30',.6,'40.1 34.4 11.4 0.5 11.4 1.8',(5,6,6,7),'0.594/0.6/0.606','8/11/14','6.5/10/15',1600,'R_RT = 48000*f^-0.997 - 2 (kohm, kHz), 240 to 29 kohm from RT/CLK to ground; a clock at RT/CLK overrides it','480 kHz: 99.9 kohm (computed)','94/145','p. 20 eq. 13','p. 13 eq. 1',10),
  ('tps54821',8,'26/40','19/30',.6,'47.2 64.8 14.4 0.5 14.7 3.2',(4,5,5,6),'0.594/0.6/0.606','10.5/14.5/17','9.5/11.5/15',1600,'R_RT = 48000*f^-0.997 - 2 (kohm, kHz), 240 to 29 kohm from RT/CLK to ground; a clock at RT/CLK overrides it','480 kHz: 99.9 kohm (computed)','94/145','p. 14','p. 12 eq. 1',10)):
    _pr,_pt,_pe,_pc = _p
    F[_s] = fam(family=_s.upper(),parts={f'{_s.upper()}RHLR':dict(pkg='RHL',pins='RT/CLK GND GND PVIN PVIN VIN VSENSE COMP SS/TR EN PH PH BOOT PWRGD EP',rows='')},
     summary=f"4.5-17 V input (power stage from 1.6 V), {_i} A synchronous step-down converter with integrated {_hs.split('/')[0]}/{_ls.split('/')[0]} mohm switches, 200 kHz to {_cf/1000} MHz by a resistor or a clock, peak current mode with external compensation, {_vref} V reference, soft start and tracking, power good",
     rows=f'''vin_V|{_pr}|4.5//17|1|VIN, recommended operating conditions; the power input PVIN from 1.6 V
vin_abs_max_V|{_pr}|-0.3//20|1|VIN, PVIN
iout_max_A|{_pr}|0//{_i}|1|recommended operating conditions
tj_max_C|{_pr}|-40//{'125|1|at 8 A; 150 C at 6 A' if _s=='tps54821' else '150|1|recommended operating conditions'}
{theta(_pt,_t)}
quiescent_uA|{_pe}|/600/800|1|not switching
shutdown_uA|{_pe}|/2/5|1|EN at 0 V
uvlo_rising_V|{_pe}|/{'4' if _s=='tps54622' else '4.0'}/4.5|1|VIN rising
en_threshold_V|{_pe}|/1.21/1.26|1|EN rising
reference_V|{_pe}|{_ref}|1|0 to {_i} A
switch_high_side_mohm|{_pe}|/{_hs}|1|BOOT-PH 6 V
switch_low_side_mohm|{_pe}|/{_ls}|1|VIN 12 V
current_limit_A|{_pc}|{_hl}|1||type:peak (high-side switch)
current_limit_valley_A|{_pc}|{_ll}|1|low-side switch, sourcing
clock_kHz|{_pc}|400/480/560|1|100 kohm from RT/CLK to ground
clock_range_kHz|{_pc}|200//{_cf}|1|resistor or clock at RT/CLK
on_time_min_ns|{_pc}|/{_on}|1|2 A, 25 C
soft_start_current_uA|{_pc}|/2.3/|1|SS/TR
tsd_C|{_pc}|160/175/|1|
''',
     equations=dict(clock_setting=dict(expr=_cl,src='ds',loc=_e,set_by='resistor',check=_ck),output_setting=divider(_vref,_o,3.3,10)))
PACKAGE['RTW'] = ('RTW0024A','WQFN-24 (RTW0024A)',[4,4,.8],quad(24,3.8,.5,.6,.25,2.6),'0.6 0.25 3.8 0.5 2.6')
PACKAGE['RTV'] = ('RTV0032A','WQFN-32 (RTV0032A)',[5,5,.8],quad(32,4.8,.5,.6,.24,3.1),'0.6 0.24 4.8 0.5 3.1')
PACKAGE['RUK'] = ('RUK0020B','WQFN-20 (RUK0020B)',[3,3,.8],quad(20,2.8,.4,.6,.2,1.7),'0.6 0.2 2.8 0.4 1.7')
_outside = [('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('vout_V','no range in the sheet: the power stage outside sets it')]
_fet = ('current_limit_A','set by a resistor and the on-resistance of the MOSFET outside; see equations.current_limit_setting')
_novout = ('vout_V','no range in the sheet: the power stage outside sets it')
_lm511x = '''vin_V|{r}|5.5//65|1|recommended operating conditions
vin_abs_max_V|5|-0.3//75|1|VIN
tj_max_C|{r}|-40//125|1|recommended operating conditions
'''
F['lm5117'] = fam(family='LM5117',
 parts={'LM5117PMHX/NOPB':dict(pkg='PWP20',pins='UVLO DEMB RES SS RT AGND VCCDIS FB COMP CM RAMP CS CSG PGND LO VCC SW HO HB VIN EP',rows='theta_ja_K_W|6|/40/|1|HTSSOP\ntheta_jc_top_K_W|6|/4/|1|HTSSOP, the sheet does not say which side'),
  'LM5117PSQX/NOPB':dict(pkg='RTW',pins='DEMB RES SS RT AGND NC VCCDIS FB COMP CM RAMP CS CSG PGND LO VCC NC SW HO HB NC VIN NC UVLO EP',rows='theta_ja_K_W|6|/40/|1|WQFN\ntheta_jc_top_K_W|6|/6/|1|WQFN, the sheet does not say which side')},
 summary='5.5-65 V input synchronous step-down controller for external N-channel transistors, 50 to 750 kHz by a resistor, 0.8 V reference, emulated peak current mode control, current monitor output, {m}',
 rows=_lm511x.format(r=6)+'''quiescent_uA|7|/4.8/6.2|1000|VIN 48 V, not switching
shutdown_uA|7|/16/40|1|
reference_V|7|788/800/812|0.001|
clock_kHz|7|180/200/220|1|RT 25 kohm
clock_10k_kHz|7|430/480/530|1|RT 10 kohm
clock_range_kHz|1|50//750|1|programmable range|text
current_sense_threshold_mV|8|106/120/135|1|CS to CSG
on_time_min_ns|7|/100/|1|HO, VIN 65 V
tsd_C|8|/165/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = 5.2e9/f_SW - 948 ohm (f_SW in Hz) from RT to AGND',src='ds',loc='p. 15 eq. 3',set_by='resistor',check='200 kHz: 25.1 kohm (computed)'),
  output_setting=divider(.8,'p. 30',12,1),
  current_limit_setting=noset('Peak current: I = 120 mV/R_S between CS and CSG (cycle by cycle), less half the ripple for the output current','p. 8 current limit threshold','10 mohm: 12 A peak (computed)')),
 gaps=_outside)
F['lm5119'] = fam(family='LM5119',
 parts={'LM5119PSQX/NOPB':dict(pkg='RTV',pins='VCC1 LO1 PGND1 CSG1 CS1 RAMP1 SS1 VCCDIS FB1 COMP1 EN2 AGND RT RES COMP2 FB2 DEMB SS2 RAMP2 CS2 CSG2 PGND2 LO2 VCC2 SW2 HO2 HB2 UVLO VIN HB1 HO1 SW1 EP',rows='')},
 summary='5.5-65 V input dual synchronous step-down controller for external N-channel transistors, two outputs or two interleaved phases, 50 to 750 kHz by a resistor, 0.8 V reference, emulated peak current mode control',
 rows=_lm511x.format(r=5)+theta(6,'36.7 20.9 9 0.2 8.9 2.2')+'''
quiescent_uA|6|/6/7.3|1000|both channels on, not switching
shutdown_uA|6|/18/50|1|
reference_V|7|0.788/0.8/0.812|1|
clock_kHz|7|180/200/220|1|RT 25 kohm
clock_10k_kHz|7|430/480/530|1|RT 10 kohm
clock_range_kHz|1|50//750|1|programmable range|text
current_sense_threshold_mV|7|106/120/134|1|CS to CSG
on_time_min_ns|7|/100/|1|HO
tsd_C|8|/165/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = 5.2e9/f_SW - 948 ohm (f_SW in Hz) from RT to AGND',src='ds',loc='p. 14 eq. 1',set_by='resistor',check='200 kHz: 25.1 kohm (computed)'),
  output_setting=divider(.8,'p. 26 eq. 33',12,1),
  current_limit_setting=noset('Peak current: I = 120 mV/R_S between CS and CSG (cycle by cycle), less half the ripple for the output current','p. 7 current limit threshold, p. 23 eq. 13','10 mohm: 12 A peak (computed)')),
 gaps=_outside)
_p5176 = 'EN/UVLO VIN VISNS MODE DITH RT/SYNC SLOPE SS COMP AGND FB VOSNS ISNS- ISNS+ CSG CS PGOOD SW2 HDRV2 BOOT2 LDRV2 PGND VCC BIAS LDRV1 BOOT1 HDRV1 SW1'.split()
F['lm5176'] = fam(family='LM5176',
 parts={'LM5176PWPR':dict(pkg='PWP28V',pins=' '.join(_p5176)+' EP',rows=theta(6,'32.6 21.4 8.2 0.3 8.3 1')+'\ncurrent_sense_threshold_buck_mV|7|66/80/94|1|HTSSOP, valley\ncurrent_sense_threshold_boost_mV|7|100/120/140|1|HTSSOP, peak'),
  'LM5176RHFR':dict(pkg='RHF',pins=' '.join(_p5176[3:]+_p5176[:3])+' EP',rows=theta(6,'34.7 26.6 6.3 0.3 6.2 2.0')+'\ncurrent_sense_threshold_buck_mV|7|60/80/94|1|QFN, valley\ncurrent_sense_threshold_boost_mV|7|96/120/140|1|QFN, peak')},
 summary='4.2-55 V input synchronous four-switch buck-boost controller for external N-channel transistors, output 0.8 to 55 V, 100 to 600 kHz by a resistor, 0.8 V reference, average current loop, {m}',
 rows='''vin_V|5|4.2//55|1|recommended operating conditions
vin_abs_max_V|5|-0.3//60|1|VIN
vout_V|5|0.8//55|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
quiescent_uA|6|/2/4|1000|EN 2 V, FB 0.9 V
shutdown_uA|6|/2.6/10|1|EN at 0 V
reference_V|6|0.788/0.800/0.812|1|FB at COMP
clock_kHz|6|175/200/225|1|RT 40 kohm
clock_20k_kHz|6|350/390/430|1|RT 20 kohm
clock_range_kHz|5|100//600|1|recommended operating conditions
average_current_threshold_mV|7|43/50/57|1|ISNS+ to ISNS-
tsd_C|8|/165/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = (1/f_SW - 190 ns)/116 pF from RT/SYNC to AGND',src='ds',loc='p. 17 eq. 5',set_by='resistor',check='300 kHz: 27.1 kohm (computed; the sheet picks 27.4 kohm)'),
  output_setting=divider(.8,'p. 22 eq. 12',12,20),
  current_limit_setting=noset('Boost: peak inductor current 120 mV/R_SENSE; buck: valley inductor current 80 mV/R_SENSE','p. 23 eq. 17 and 18','8 mohm: 15 A peak in boost, 10 A valley in buck (computed)')),
 gaps=[NO_ON,_outside[0]])
F['tps40055'] = fam(family='TPS4005x',
 parts={f'TPS4005{n}PWPR':dict(pkg='PWP16',pins='KFF RT BP5 SYNC SGND SS/SD VFB COMP PGND LDRV BP10 SW HDRV BOOST VIN ILIM EP',m=m,rows='') for n,m in ((5,'the output sources and sinks current'),(7,'safe start into a precharged output'))},
 summary='8-40 V input synchronous step-down controller for external N-channel transistors, 100 kHz to 1 MHz by a resistor, 0.7 V reference, voltage mode control with input feed-forward, high-side on-resistance current limit, {m}',
 rows='''vin_V|4|8//40|1|recommended operating conditions
vin_abs_max_V|4|//45|1|VIN
tj_max_C|4|-40//125|1|
'''+theta(4,'38.3 28 9 0.4 8.9 2.9')+'''
quiescent_uA|5|/1.5/3|1000|not switching, output drivers off
clock_kHz|5|470/520/570|1|RT 90.9 kohm
reference_V|5|0.693/0.7/0.715|1|TJ -40 to 125 C
soft_start_current_uA|5|1.65/2.35/2.95|1|SS/SD
limit_set_current_uA|6|8.5/10/11.5|1|ILIM sink
on_time_min_ns|6|/100/150|1|HDRV
uvlo_rising_V|6|7.2/7.5/7.9|1|VIN, fixed lockout
tsd_C|6|/165/|1|''',
 literal=span(100,1000,'programmable up to 1 MHz (p. 1); the setting curve starts at 100 kHz','p. 8 figure of the switching frequency against RT'),
 equations=dict(clock_setting=dict(expr='R_T = 1/(f_SW*17.82e-6) - 17 kohm (f_SW in kHz) from RT to ground',src='ds',loc='p. 8 eq. 1',set_by='resistor',check='520 kHz: 90.9 kohm (computed)'),
  output_setting=dict(expr='R_BIAS = 0.7 V*R1/(V_O - 0.7 V), R1 from V_O to VFB, R_BIAS from VFB to ground',src='ds',loc='p. 14',check='V_O 3.3 V, R1 100 kohm: 26.9 kohm (computed)'),
  current_limit_setting=dict(expr='R_ILIM = (I_OC*R_DS(on) + V_OS)/(1.12*I_SINK) + 42.86 mV/I_SINK from ILIM to VIN',src='ds',loc='p. 12 eq. 8',check='I_OC*R_DS(on) 200 mV, V_OS 0, 10 uA: 22.1 kohm (computed)')),
 gaps=[_fet,_novout])
F['tps40077'] = fam(family='TPS40077',
 parts={'TPS40077PWPR':dict(pkg='PWP16',pins='KFF RT LVBP PGD SGND SS FB COMP PGND LDRV DBP SW HDRV BOOST VDD ILIM EP',rows='')},
 summary='4.5-28 V input synchronous step-down controller for external N-channel transistors, 100 kHz to 1 MHz by a resistor, 0.7 V reference, voltage mode control with input feed-forward, high-side on-resistance current limit, power good',
 rows='''vin_V|5|4.5//28|1|recommended operating conditions
vin_abs_max_V|5|//30|1|VDD
tj_max_C|5|-40//125|1|absolute maximum; no recommended value is printed
theta_ja_K_W|16|/37/|1|table of thermal resistance|text
quiescent_uA|6|/2.5/3.5|1000|output drivers not switching
clock_kHz|6|450/500/550|1|RT 90.9 kohm
reference_V|6|0.69/0.7/0.715|1|
soft_start_current_uA|6|7/12/17|1|SS
limit_set_current_uA|6|80/105/125|1|ILIM sink
on_time_min_ns|6|//150|1|minimum output pulse, no load on HDRV
uvlo_rising_V|7|4.15/4.3/4.45|1|VDD
tsd_C|7|/165/|1|''',
 literal=span(100,1000,'range of the setting equation','p. 1 and p. 14'),
 equations=dict(clock_setting=dict(expr='R_T = 1/(f_SW*17.82e-6) - 23 kohm (f_SW in kHz) from RT to ground',src='ds',loc='p. 14 eq. 3',set_by='resistor',check='500 kHz: 89.2 kohm (computed)'),
  output_setting=dict(expr='V_OUT = 0.7 V*(R_Z1 + R_SET)/R_SET, R_Z1 from V_OUT to FB, R_SET from FB to ground',src='ds',loc='p. 30 eq. 50',check='R_Z1 100 kohm, R_SET 63.4 kohm: 1.80 V (computed)'),
  current_limit_setting=dict(expr='R_ILIM = (I_SCP*R_DS(on) + V_ILIM(ofst))/I_ILIM, with the values of the design example -50 mV and 110 uA',src='ds',loc='p. 19 eq. 14',check='I_SCP*R_DS(on) 160 mV: 1.0 kohm (computed)')),
 gaps=[_fet,_novout])
F['tps40170'] = fam(family='TPS40170',
 parts={'TPS40170RGYR':dict(pkg=None,pkgname='VQFN-20 (RGY)',body=[3.5,4.5,1],pins='ENABLE SYNC M/S RT SS TRK FB COMP AGND VDD PGOOD ILIM PGND LDRV VBP SW HDRV BOOT VIN UVLO EP',rows='')},
 summary='4.5-60 V input synchronous step-down controller for external N-channel transistors, 100 to 600 kHz by a resistor, 0.6 V reference, voltage mode control with input feed-forward, tracking, synchronization in or out, high-side on-resistance current limit',
 rows='''vin_V|4|4.5//60|1|recommended operating conditions
vin_abs_max_V|4|-0.3//62|1|VIN
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'35.0 36.7 12.6 0.4 12.7 3.1')+'''
quiescent_uA|5|//4.5|1000|not switching
shutdown_uA|5|/1/2.5|1|ENABLE low
uvlo_rising_V|5|878/900/919|0.001|threshold at the UVLO pin
reference_V|5|591/600/609|0.001|
clock_kHz|5|270/300/330|1|RT 31.6 kohm
clock_100k_kHz|5|90/100/110|1|RT 100 kohm
clock_14k3_kHz|5|540/600/660|1|RT 14.3 kohm
clock_range_kHz|5|100//600|1|
on_time_min_ns|6|/75/100|1|VIN 12 V
limit_set_current_uA|6|9.00/9.75/10.45|1|ILIM
soft_start_current_uA|6|9.3/11.6/13.9|1|SS
tsd_C|7|155/165/175|1|''',
 equations=dict(clock_setting=dict(expr='R_RT = 1e4/f_SW - 2 kohm (f_SW in kHz) from RT to AGND',src='ds',loc='p. 15 eq. 4',set_by='resistor',check='300 kHz: 31.3 kohm (computed)'),
  output_setting=divider(.6,'p. 21 eq. 13',5,20),
  current_limit_setting=dict(expr='R_ILIM = I_OC*R_DS(on)/9.0 uA from ILIM to VIN',src='ds',loc='p. 15 eq. 6',check='I_OC*R_DS(on) 108 mV: 12 kohm (computed)')),
 gaps=[_fet,_novout],nolands='the sheet shows only a general picture of the package without dimensioned lands')
F['tps40192'] = fam(family='TPS4019x',
 parts={f'TPS4019{n}DRCR':dict(pkg='DRC',pins='ENABLE FB COMP VDD PGD BP5 LDRV BOOT SW HDRV EP',m=m,rows=f'clock_kHz|5|{c}|1|') for n,m,c in ((2,'600 kHz','500/600/700'),(3,'300 kHz','240/300/360'))},
 summary='4.5-18 V input synchronous step-down controller for external N-channel transistors, {m}, 0.591 V reference, voltage mode control, short-circuit threshold on the low-side on-resistance picked by a resistor, power good',
 rows='''vin_V|4|4.5//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VDD
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'46.4 51.4 21.8 0.9 22.0 6.6')+'''
reference_V|5|585/591/594|0.001|limits over TJ -40 to 125 C
quiescent_uA|5|/2.5/4|1000|ENABLE high
shutdown_uA|5|/45/70|1|ENABLE low
on_time_min_ns|5|//110|1|minimum controlled pulse; the sheet does not say more
short_circuit_threshold_mV|5|160/200/240|1|low side, COMP to ground open
short_circuit_threshold_4k_mV|5|80/100/120|1|low side, 4 kohm from COMP to ground
short_circuit_threshold_12k_mV|5|228/280/342|1|low side, 12 kohm from COMP to ground
short_circuit_threshold_high_side_mV|5|400/550/650|1|high side
uvlo_rising_V|6|3.9/4.2/4.4|1|VDD
tsd_C|6|/145/|1|''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, {f} by version; no setting pin'.replace('{f}','600 kHz (TPS40192) or 300 kHz (TPS40193)'),'p. 5 switching frequency'),
  output_setting=divider(.591,'p. 20 and 21 eq. 30',1.8,10),
  current_limit_setting=dict(expr='I_SCP = V_ILIM/R_DS(on) of the low-side MOSFET, V_ILIM 100, 200 or 280 mV by the resistor from COMP to ground (4 kohm, open, 12 kohm)',src='ds',loc='p. 12 eq. 2 and 3',check='200 mV, 5 mohm: 40 A (computed)')),
 gaps=[_fet,_novout])
F['tps40345'] = fam(family='TPS40345',
 parts={'TPS40345DRCR':dict(pkg='DRC',pins='VDD EN/SS PGOOD COMP FB BOOT HDRV SW LDRV/OC BP EP',rows='')},
 summary='3-20 V input synchronous step-down controller for external N-channel transistors, 600 kHz, 0.6 V reference, voltage mode control with input feed-forward, current limit on the low-side on-resistance set by a resistor, power good',
 rows='''vin_V|4|3//20|1|recommended operating conditions
vin_abs_max_V|4|-0.3//22|1|VDD
tj_max_C|4|-20//125|1|recommended operating conditions
'''+theta(4,'44.3 56.1 19.2 0.7 19.4 5.5')+'''
reference_V|5|592/600/608|0.001|
quiescent_uA|5|/2.5/3.5|1000|not switching
shutdown_uA|5|/70/100|1|EN/SS below 0.2 V
soft_start_current_uA|5|8/10/12|1|EN/SS
clock_kHz|5|540/600/660|1|
on_time_min_ns|5|//70|1|minimum controllable pulse width
limit_set_current_uA|6|9.5/10/10.5|1|LDRV/OC, read at start
short_circuit_threshold_high_side_mV|6|360/450/580|1|high side
tsd_C|6|/145/|1|''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ; no setting pin','p. 5 switching frequency'),
  output_setting=divider(.6,'p. 16 eq. 18',1.8,10),
  current_limit_setting=dict(expr='R_OCSET = ((I_OUT(max) - I_PP/2)*R_DS(on) - V_OCLOS)/(2*I_OCSET) from LDRV/OC to ground; I_OCSET 10 uA',src='ds',loc='p. 11 eq. 2',check='(I_OUT(max) - I_PP/2)*R_DS(on) 60 mV, V_OCLOS 0: 3.0 kohm (computed)')),
 gaps=[_fet,_novout])
F['tps40007'] = fam(family='TPS4000x',
 parts={f'TPS4000{n}DGQR':dict(pkg='DGQ10',pins='ILIM FB COMP SS/SD GND LDRV VDD SW HDRV BOOT EP',m=m,rows=f'clock_kHz|3|{c}|1|') for n,m,c in ((7,'300 kHz','250/300/350'),(9,'600 kHz','500/600/700'))},
 summary='2.25-5.5 V input synchronous step-down controller for external N-channel transistors, {m}, 0.7 V reference, voltage mode control, predictive gate drive, high-side on-resistance current limit, safe start into a precharged output',
 rows='''vin_V|3|2.25//5.5|1|VDD
vin_abs_max_V|2|//6.5|1|VDD
tj_max_C|2|-40//150|1|absolute maximum; no recommended value is printed
quiescent_uA|3|/1.4/2.0|1000|
shutdown_uA|3|/0.25/0.45|1000|SS/SD low
uvlo_rising_V|3|1.95/2.05/2.15|1|VDD
on_time_min_ns|3|/100/150|1|
reference_V|3|0.690/0.700/0.711|1|over line and temperature
limit_set_current_uA|3|11/15/19|1|ILIM sink, VDD 5 V''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 300 kHz (TPS40007) or 600 kHz (TPS40009); no setting pin','p. 3 oscillator frequency'),
  output_setting=dict(expr='V_OUT = 0.7 V*(1 + R6/R8), R6 from V_OUT to FB, R8 from FB to ground; the sheet prints no equation, only the application circuit',src='ds',loc='p. 17 figure 12',check='R6 10 kohm, R8 3.92 kohm: 2.49 V (computed), the circuit is for 2.5 V'),
  current_limit_setting=noset('The high-side MOSFET drop I*R_DS(on) is compared with R_ILIM*15 uA, R_ILIM from VDD to ILIM','p. 11','10 kohm, 5 mohm: 30 A (computed)')),
 gaps=[_fet,_novout,('theta_ja_K_W','only a power rating in the sheet')])
# TPS51116PWPR is left out: this edition of the sheet has no drawing or size of the HTSSOP version
F['tps51116'] = fam(family='TPS51116',
 parts={'TPS51116RGER':dict(pkg='RGE',pins='VTTGND VTTSNS GND MODE VTTREF COMP NC VDDQSNS VDDQSET S3 S5 NC PGOOD V5FILT V5IN CS CS_GND PGND DRVL LL DRVH VBST VLDOIN VTT EP',rows=theta(5,'35.3 41.1 12.9 - 12.9 3.6'))},
 summary='3-28 V conversion input DDR memory supply: synchronous step-down controller for external N-channel transistors (2.5 V, 1.8 V or adjustable), 3 A sink and source termination regulator and buffered reference, 400 kHz, D-CAP or current mode',
 rows='''vin_V|1|3.0//28|1|conversion input; the chip runs from 5 V at V5IN|text
vout_V|6|0.75//3.0|1|VDDQ, adjustable mode
reference_V|6|738.0/750.0/762.0|0.001|VDDQSET, adjustable mode, TA -40 to 85 C
quiescent_uA|5|/0.8/2|1000|V5IN, no load, S3 and S5 high
shutdown_uA|5|/0.1/1.0|1|S3 and S5 low
clock_kHz|20|/400/|1|pseudo-constant, continuous conduction|text
on_time_min_ns|7|/100/|1|
current_sense_threshold_mV|8|50/60/70|1|sense resistor scheme, PGND to CS
limit_set_current_uA|8|9/10/11|1|CS sink, on-resistance scheme
uvlo_rising_V|8|3.7/4.0/4.3|1|V5IN
tsd_C|8|/160/|1|''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 400 kHz; no setting pin','p. 20 PWM frequency and adaptive on-time control'),
  output_setting=dict(expr='VDDQSET at ground: 2.5 V; at V5IN: 1.8 V; with a divider from VDDQ: V = 0.75 V*(1 + R1/R2), 0.75 to 3 V. VTT and VTTREF are half of VDDQSNS',src='ds',loc='p. 20 table 1, p. 6 VDDQSET regulation voltage',check='R1 10 kohm, R2 10 kohm: 1.5 V (computed)'),
  current_limit_setting=noset('Sense resistor: valley current 60 mV/R_SENSE; on-resistance scheme: valley current R_TRIP*10 uA/R_DS(on), R_TRIP from CS to V5IN','p. 8 current limit threshold, p. 20','60 mV, 5 mohm: 12 A valley (computed)')),
 gaps=[_fet,('tj_max_C','no junction temperature rating found in the sheet')],notes=['The junction-to-top value of the RGE version is printed as "07" and is not recorded.'])
F['tps51117'] = fam(family='TPS51117',
 parts={'TPS51117PWR':dict(pkg='PW14',pins='EN_PSV TON VOUT V5FILT VFB PGOOD GND PGND DRVL V5DRV TRIP LL DRVH VBST',rows='')},
 summary='1.8-28 V conversion input synchronous step-down controller for external N-channel transistors, output 0.75 to 5.5 V, D-CAP adaptive on-time set by a resistor, 100 to 550 kHz, low-side on-resistance current limit, power good',
 rows='''vin_V|1|1.8//28|1|conversion input; the chip runs from 5 V|text
vout_V|5|0.75//5.5|1|adjustable range
tj_max_C|4|-40//125|1|absolute maximum; no recommended value is printed
quiescent_uA|5|/400/750|1|V5FILT and V5DRV, PWM mode
quiescent_skip_uA|5|/250/470|1|V5FILT and V5DRV, automatic skipping
shutdown_uA|5|/4.5/7.5|1|V5FILT, EN_PSV at 0 V
reference_V|5|/750/|0.001|1.6 % over TA -40 to 85 C
on_time_ns|5|/750/|1|RTON 250 kohm, LL 12 V, VOUT 2.5 V
on_time_min_ns|5|80/110/140|1|VOUT 0.75 V, RTON 100 kohm, 28 V
uvlo_rising_V|5|3.7/3.9/4.1|1|V5FILT
limit_set_current_uA|6|9/10/11|1|TRIP source
tsd_C|6|/160/|1|
clock_range_kHz|1|100//550|1|programmable|text''',
 equations=dict(clock_setting=dict(expr='T_ON = 19e-12*R_TON*((2/3*V_OUT + 100 mV)/V_IN) + 50 ns, f = V_OUT/(V_IN*T_ON); R_TON from TON to V_IN',src='ds',loc='p. 11 eq. 1',set_by='resistor',check='250 kohm, 12 V in, 2.5 V out: 749 ns, 278 kHz (computed)'),
  output_setting=divider(.75,'p. 14 eq. 4',1.5,10),
  current_limit_setting=dict(expr='V_TRIP = R_TRIP*10 uA (30 to 200 mV); I_OCP = V_TRIP/R_DS(on) + half the ripple current',src='ds',loc='p. 12',check='10 kohm, 5 mohm: 20 A valley (computed)')),
 gaps=[_fet,('clock_kHz','set by a resistor and the voltages; the sheet prints on-times, no frequency'),('theta_ja_K_W','no thermal resistance found in the sheet')])
_r5121 = '''tj_max_C|{t}|//150|1|absolute maximum; no recommended value is printed
quiescent_uA|{a}|/320/500|1|V5IN, no load
shutdown_uA|{a}|//1|1|V5IN, EN at 0 V
limit_set_current_uA|{b}|9/10/11|1|TRIP source
limit_threshold_mV|{b}|185/200/215|1|TRIP at 1.6 V
uvlo_rising_V|{b}|4.20/4.38/4.50|1|V5IN
tsd_C|{b}|/145/|1|
'''
_g5121 = [_fet,('theta_ja_K_W','only a power rating in the sheet')]
_l5121 = lambda loc: dict(expr='I_OCP = V_TRIP/(8*R_DS(on)) + half the ripple current, V_TRIP = R_TRIP*10 uA, 0.2 to 3 V',src='ds',loc=loc,check='100 kohm, 5 mohm: 25 A valley (computed)')
F['tps51217'] = fam(family='TPS51217',
 parts={'TPS51217DSCR':dict(pkg='DSC',pins='PGOOD TRIP EN VFB TRAN DRVL V5IN SW DRVH VBST EP',rows='')},
 summary='3-28 V conversion input synchronous step-down controller for external N-channel transistors, output 0.6 to 2.6 V, D-CAP adaptive on-time, 340 kHz, 0.6 V reference, output voltage transitions, low-side on-resistance current limit, power good',
 rows=_r5121.format(t=2,a=3,b=4)+'''vin_V|1|3//28|1|conversion input; the chip runs from 5 V at V5IN|text
vout_V|1|0.6//2.6|1||text
reference_V|3|/0.6000/|1|continuous conduction
clock_kHz|3|312/340/368|1|VIN 8 V, VOUT 1.1 V, 10 A
on_time_min_ns|3|/86/|1|VIN 28 V, VOUT 0.6 V''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 340 kHz; no setting pin','p. 3 switching frequency'),
  output_setting=dict(expr='R1 = (V_OUT - ripple/2 - 0.6 V)/0.6 V*R2, ripple the output ripple I_ripple*ESR; R1 from the output to VFB, R2 10 to 20 kohm to ground',src='ds',loc='p. 18 eq. 9',check='V_OUT 1.2 V, no ripple, R2 10 kohm: 10 kohm (computed)'),
  current_limit_setting=_l5121('p. 15 eq. 4 and 5')),gaps=_g5121)
F['tps51218'] = fam(family='TPS51218',
 parts={'TPS51218DSCR':dict(pkg='DSC',pins='PGOOD TRIP EN VFB RF DRVL V5IN SW DRVH VBST EP',rows='')},
 summary='3-28 V conversion input synchronous step-down controller for external N-channel transistors, output 0.7 to 2.6 V, D-CAP adaptive on-time, 290, 340, 380 or 430 kHz by a resistor, 0.7 V reference, low-side on-resistance current limit, power good',
 rows=_r5121.format(t=2,a=4,b=5)+'''vin_V|1|3//28|1|conversion input; the chip runs from 5 V at V5IN|text
vout_V|1|0.7//2.6|1||text
reference_V|4|/0.7000/|1|continuous conduction
clock_kHz|4|266/290/314|1|RF 470 kohm, VIN 8 V, VOUT 1.1 V, 10 A
clock_200k_kHz|4|312/340/368|1|RF 200 kohm
clock_100k_kHz|4|349/380/411|1|RF 100 kohm
clock_39k_kHz|4|395/430/465|1|RF 39 kohm
clock_range_kHz|12|290//430|1|typical values of the four settings
on_time_min_ns|4|/79/|1|VIN 28 V, VOUT 0.7 V, RF 39 kohm''',
 equations=dict(clock_setting=dict(expr='Resistor from RF to ground: 470 kohm 290 kHz, 200 kohm 340 kHz, 100 kohm 380 kHz, 39 kohm 430 kHz; tied to PGOOD through the resistor it gives forced continuous conduction after start',src='ds',loc='p. 12',set_by='resistor',method='table',check='200 kohm: 340 kHz'),
  output_setting=dict(expr='R1 = (V_OUT - ripple/2 - 0.7 V)/0.7 V*R2, ripple the output ripple I_ripple*ESR; R1 from the output to VFB, R2 10 to 20 kohm to ground',src='ds',loc='p. 17 eq. 9',check='V_OUT 1.05 V, no ripple, R2 10 kohm: 5 kohm (computed)'),
  current_limit_setting=_l5121('p. 15 eq. 5')),gaps=_g5121)
F['tps51225'] = fam(family='TPS51225',
 parts={f'TPS51225{x}RUKR':dict(pkg='RUK',pins='CS1 VFB1 VREG3 VFB2 CS2 EN2 PGOOD SW2 VBST2 DRVH2 DRVL2 VIN VREG5 VO1 DRVL1 DRVH1 VBST1 SW1 VCLK EN1 EP',m=m,rows=f'standby_uA|5|/{s}/|1|both channels off') for x,m,s in (('','the 5 V regulator goes off with EN1',95),('B','light load above the audible range',95),('C','the 5 V regulator stays on',180))},
 summary='5.5-24 V input dual synchronous step-down controller for external N-channel transistors with 5 V and 3.3 V linear regulators, D-CAP adaptive on-time, 300 and 355 kHz, 2 V reference, low-side on-resistance current limit, charge pump clock, {m}',
 rows='''vin_V|1|5.5//24|1|input range|text
vin_abs_max_V|3|-0.3//26|1|VIN
tj_max_C|3|//150|1|absolute maximum; no recommended value is printed
'''+theta(3,'94.1 58.1 64.3 31.8 58.0 5.9')+'''
quiescent_uA|5|/860/|1|VIN, no load, VO1 at 0 V; 30 typ with VO1 at 5 V
reference_V|5|1.98/2.00/2.02|1|VFB1 and VFB2
clock_kHz|5|240/300/360|1|channel 1, VIN 20 V
clock_2_kHz|5|280/355/430|1|channel 2, VIN 20 V
limit_set_current_uA|6|9/10/11|1|CS1 and CS2 source
tsd_C|6|/155/|1|''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-times, 300 kHz (channel 1) and 355 kHz (channel 2); no setting pin','p. 5 frequency'),
  output_setting=dict(expr='R1 = (V_OUT - ripple/2 - 2.0 V)*R2/2.0 V, R1 from the output to VFB, R2 10 to 20 kohm to ground',src='ds',loc='p. 16 eq. 5',check='V_OUT 5 V, no ripple, R2 10 kohm: 15 kohm (computed)'),
  current_limit_setting=dict(expr='V_TRIP = R_CS*I_CS/8 + 1 mV; valley current V_TRIP/R_DS(on)',src='ds',loc='p. 14 eq. 3',check='R_CS 100 kohm: 126 mV (computed)')),
 gaps=[_fet,_novout,('on_time_min_ns','no figure found in the sheet')])
_p5121 = 'VTTSNS VLDOIN VTT VTTGND VTTREF VREF GND REFIN VDDQSNS PGND DRVL V5IN SW DRVH VBST S5 S3 TRIP MODE PGOOD EP'
def _ddr(fa,th,s,c,l,rows,clock,span_,mode,out,lim):
    return fam(family=fa,parts={fa+'RUKR':dict(pkg='RUK',pins=_p5121,rows='')},
     summary='3-28 V conversion input DDR memory supply: synchronous step-down controller for external N-channel transistors (0.7 to 1.8 V), 2 A sink and source termination regulator and buffered reference, '+clock+' by a resistor, low-side on-resistance current limit',
     rows=f'''vin_V|1|3//28|1|conversion input; the chip runs from 5 V at V5IN|text
vout_V|1|0.7//1.8|1|VDDQ|text
{theta(th,'94.1 58.1 64.3 31.8 58.0 5.9')}
quiescent_uA|{s}|/590/|1|V5IN, no load, S3 and S5 high
shutdown_uA|{s}|//1|1|V5IN, S3 and S5 low
vref_V|{s}|1.7820/1.8000/1.8180|1|VREF output, to 300 uA, TA -40 to 85 C; it feeds the divider at REFIN
clock_kHz|{c}|/300/|1|MODE 100 kohm, VIN 12 V, VDDQ 1.8 V
clock_200k_kHz|{c}|/400/|1|MODE 200 kohm
on_time_min_ns|{c}|/60/|1|
limit_set_current_uA|{l}|9/10/11|1|TRIP source
limit_threshold_mV|{l}|190/200/210|1|TRIP at 1.6 V
uvlo_rising_V|{l}|4.2/4.4/4.5|1|V5IN
tsd_C|{l}|/140/|1|
'''+rows,literal=span_,
     equations=dict(clock_setting=mode,output_setting=dict(expr='VDDQ follows REFIN: V = 1.8 V*R2/(R1 + R2), R1 from VREF to REFIN, R2 from REFIN to ground; VTT and VTTREF are half of VDDQSNS',src='ds',loc=out,check='R1 10 kohm, R2 49.9 kohm: 1.50 V (computed)'),
      current_limit_setting=dict(expr='V_TRIP = R_TRIP*10 uA, 0.2 to 3 V; valley current V_TRIP/(8*R_DS(on))',src='ds',loc=lim,check='100 kohm, 5 mohm: 25 A valley (computed)')),
     gaps=[_fet,('reference_V','the output follows REFIN, set by a divider from the 1.8 V VREF output')])
F['tps51216'] = _ddr('TPS51216',2,4,4,6,'tj_max_C|2|//125|1|absolute maximum','300 or 400 kHz',span(300,400,'typical values of the two settings','p. 4'),
 dict(expr='Resistor from MODE to ground: 200 or 47 kohm 400 kHz, 100 or 68 kohm 300 kHz; it also picks the discharge mode',src='ds',loc='p. 16 table 2',set_by='resistor',method='table',check='100 kohm: 300 kHz'),'p. 17 figure','p. 20 eq. 4')
F['tps51916'] = _ddr('TPS51916',5,6,7,8,'clock_12k_kHz|7|/670/|1|MODE 12 kohm, D-CAP2\nclock_1k_kHz|7|/500/|1|MODE 1 kohm, D-CAP2\ntj_max_C|4|//125|1|absolute maximum','300 to 670 kHz',span(300,670,'typical values of the four settings','p. 7'),
 dict(expr='Resistor from MODE to ground: 100 or 68 kohm 300 kHz, 200 or 47 kohm 400 kHz (D-CAP), 33 or 1 kohm 500 kHz, 22 or 12 kohm 670 kHz (D-CAP2); it also picks the discharge mode',src='ds',loc='p. 20 table 2',set_by='resistor',method='table',check='100 kohm: 300 kHz'),'p. 24 eq. 6','p. 24 eq. 9')
PACKAGE['RTEF'] = ('RTE0016F','WQFN-16 (RTE0016F)',[3,3,.8],quad(16,2.8,.5,.6,.24,1.65),'0.6 0.24 2.8 0.5 1.65')
_two_dgq = dict(pkg=None,pkgname='HVSSOP-10 with pad (DGQ)',body=[3,3,1.1],nolands='the sheet has two land drawings for this package, DGQ0010D and DGQ0010H, with different thermal lands')
_p5406 = 'BOOT VIN EN SS/TR RT/CLK PWRGD VSENSE COMP GND PH EP'
_e5406 = lambda c,o: dict(clock_setting=dict(expr='R_T = 206033/f_SW^1.0888 kohm (f_SW in kHz) from RT/CLK to ground',src='ds',loc=c,set_by='resistor',check='581 kHz: 201 kohm (computed)'),output_setting=divider(.8,o,3.3,10))
def _f5406(name,a,r,th,parts,eq,extra,pg):
    return fam(family=name,parts=parts,summary='3.5-60 V input, {m} step-down converter with an integrated 200 mohm high-side switch, external diode, 100 kHz to 2.5 MHz by a resistor, synchronizable, 0.8 V reference, peak current mode control, pulse skipping at light load, soft start and tracking',
     rows=f'''vin_V|{r}|3.5//60|1|recommended operating conditions
vin_abs_max_V|{a}|-0.3//65|1|VIN
tj_max_C|{r}|-40//150|1|recommended operating conditions
shutdown_uA|{th}|/1.3/4|1|EN at 0 V, 25 C
reference_V|{th}|0.784/0.8/0.816|1|
switch_high_side_mohm|{th}|/200/410|1|VIN 12 V, BOOT-PH 6 V
'''+extra,equations=eq)
_v5406 = lambda n: {n+'DRCR':dict(pkg='DRC',pins=_p5406),n+'DGQR':dict(_two_dgq,pins=_p5406)}
def _th5406(p,garbled=False):
    return {'DRCR':theta(p,'40 - - - - -') if garbled else theta(p,'40 65 8 0.6 7.5 7.8'),'DGQR':theta(p,'62.5 - - - - -') if garbled else theta(p,'62.5 83 28 1.7 20.1 21')}
F['tps54060a'] = _f5406('TPS54060A',4,4,5,{k:dict(v,m='0.5 A',rows=_th5406(5,True)[k[-4:]]) for k,v in _v5406('TPS54060A').items()},_e5406('p. 20 eq. 11','p. 14 eq. 1'),'''vout_V|4|0.8//58|1|recommended operating conditions
iout_max_A|4|0//0.5|1|recommended operating conditions
quiescent_uA|5|/116/136|1|not switching, 25 C
current_limit_A|5|0.6/0.94/|1|VIN 12 V, 25 C|type:peak (high-side switch)
tsd_C|5|/182/|1|
clock_range_kHz|5|100//2500|1|by a resistor
clock_kHz|6|450/581/720|1|RT 200 kohm
soft_start_current_uA|6|/2/|1|SS/TR
on_time_min_ns|20|/130/|1|typical, from the text|text''',0)
F['tps54060a']['notes'] = ['The thermal table of the sheet prints the rows below junction-to-ambient against the wrong names (its junction-to-case (top) value is 1.7 C/W and its junction-to-top parameter 83 C/W); only junction-to-ambient is recorded.']
F['tps54160a'] = _f5406('TPS54160',5,6,6,{k:dict(v,m='1.5 A',rows=_th5406(6)[k[-4:]]) for k,v in {**_v5406('TPS54160A'),'TPS54160DGQR':dict(_two_dgq,pins=_p5406)}.items()},_e5406('p. 23 eq. 11','p. 15 eq. 1'),'''vout_V|6|0.8//58|1|recommended operating conditions
iout_max_A|6|0//1.5|1|recommended operating conditions
quiescent_uA|6|/116/136|1|not switching, 25 C
current_limit_A|7|1.8/2.7/|1|VIN 12 V, 25 C|type:peak (high-side switch)
tsd_C|7|/182/|1|
clock_range_kHz|7|100//2500|1|by a resistor
clock_kHz|7|450/581/720|1|RT 200 kohm
soft_start_current_uA|7|/2/|1|SS/TR
on_time_min_ns|23|/130/|1|typical, from the text|text''',0)
F['tps54260'] = _f5406('TPS54260',4,4,5,{k:dict(v,m='2.5 A',rows=_th5406(5)[k[-4:]]) for k,v in _v5406('TPS54260').items()},_e5406('p. 21 eq. 11','p. 14 eq. 1'),'''iout_max_A|4|//2.5|1|recommended operating conditions
quiescent_uA|5|/138/200|1|not switching, 25 C
current_limit_A|5|3.5/6.1/|1|VIN 12 V, 25 C|type:peak (high-side switch)
tsd_C|5|/182/|1|
clock_range_kHz|6|100//2500|1|by a resistor
clock_kHz|6|450/581/720|1|RT 200 kohm
soft_start_current_uA|6|/2/|1|SS/TR
on_time_min_ns|20|/135/|1|typical, from the text|text''',0)
F['tps54260']['gaps'] = [('vout_V','no range in the tables of the sheet')]
for _s,_i,_l,_sd in (('tps54340','3.5','4.5/5.5/6.8','/1.3/3.5'),('tps54540','5','6.3/7.5/8.8','/2.25/4.5')):
    _n = _s.upper()
    F[_s] = fam(family=_n,parts={_n+'DDAR':dict(pkg='DDA8',pins='BOOT VIN EN RT/CLK FB COMP GND SW EP',m=_i+' A',rows='')},
     summary='4.5-42 V input, {m} step-down converter with an integrated 92 mohm high-side switch, external diode, 100 kHz to 2.5 MHz by a resistor, synchronizable, 0.8 V reference, peak current mode control, pulse skipping at light load, internal soft start',
     rows=f'''vin_V|6|4.5//42|1|operating input voltage
vin_abs_max_V|5|-0.3//45|1|VIN
vout_V|5|0.8//41.1|1|recommended operating conditions
iout_max_A|5|0//{_i}|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
{theta(5,'42.0 45.8 23.4 5.9 23.4 3.6')}
uvlo_rising_V|6|4.1/4.3/4.48|1|VIN rising
shutdown_uA|6|{_sd}|1|EN at 0 V, 25 C
quiescent_uA|6|/146/175|1|FB 0.9 V, 25 C, not switching
reference_V|6|0.792/0.8/0.808|1|
switch_high_side_mohm|6|/92/190|1|VIN 12 V, BOOT-SW 6 V
current_limit_A|6|{_l}|1|all input voltages and temperatures, open loop|type:peak (high-side switch)
tsd_C|6|/176/|1|
clock_range_kHz|6|100//2500|1|by a resistor
clock_kHz|6|450/500/550|1|RT 200 kohm
soft_start_ms|7|/2.1/|1|500 kHz, 10 to 90 %
on_time_min_ns|{7 if _s=='tps54340' else 26}|/135/|1|typical|text''',
     equations=dict(clock_setting=dict(expr='R_T = 101756/f_SW^1.008 kohm (f_SW in kHz) from RT/CLK to ground; f_SW = 92417/R_T^0.991',src='ds',loc='p. 15',set_by='resistor',check='600 kHz: 161 kohm (computed; the design example prints 161 kohm)' if _s=='tps54340' else '400 kHz: 242 kohm (computed; the design example prints 242 kohm)'),
      output_setting=divider(.8,'p. 14 eq. 3',3.3,10.2,'R_HS','R_LS')))
for _s,_i,_l,_p in (('tps5420','2 A','3/4/5',(4,4,5,5,5,1)),('tps5410','1 A','1.2/1.55/1.9',(3,4,4,5,4,1))):
    _n = _s.upper(); a,r,e,c,k,f = _p; _u = '15/50'
    F[_s] = fam(family=_n,parts={_n+'DR':dict(pkg='D8',pins='BOOT NC NC VSENSE ENA GND VIN PH',m=_i,rows='')},
     summary='5.5-36 V input, {m} step-down converter with an integrated 100 mohm high-side switch, external diode, 500 kHz, 1.221 V reference, voltage mode control with internal compensation and input feed-forward',
     rows=f'''vin_V|{r}|5.5//36|1|recommended operating conditions
vin_abs_max_V|{a}|-0.3//40|1|VIN
iout_max_A|1|//{_i[0]}|1|continuous|text
tj_max_C|{r}|-40//125|1|recommended operating conditions
{theta(r,'75 54 55 15 56 -')}
quiescent_uA|{e}|/2/4.4|1000|not switching
shutdown_uA|{e}|/15/50|1|ENA at 0 V
uvlo_rising_V|{e}|/5.3/5.5|1|VIN rising
reference_V|{e}|1.196/1.221/1.245|1|TJ -40 to 125 C
clock_kHz|{k}|400/500/600|1|
current_limit_A|{c}|{_l}|1||type:peak (high-side switch)
switch_high_side_mohm|{c}|/100/230|1|VIN 12 V
tsd_C|{c}|135/162/|1|rising
on_time_min_ns|{k}|/150/200|1|minimum on pulse width''',
     equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ; no setting pin',f'p. {k} switching frequency'),
      output_setting=dict(expr='R2 = R1*1.221 V/(V_OUT - 1.221 V), R1 (10 kohm) from the output to VSENSE, R2 from VSENSE to ground',src='ds',loc='p. 16 output voltage setpoint',check='V_OUT 5 V, R1 10 kohm: 3.23 kohm (computed; the sheet picks 3.24 kohm)')),
     gaps=[('vout_V','no range in the tables of the sheet; the text ties it to duty cycle and minimum on-time')])
_p5431 = 'VIN VIN GND GND AGND VSENSE COMP RT/CLK SS/TR PH PH PH BOOT PWRGD EN VIN EP'
F['tps54319'] = fam(family='TPS54319',pad='GND',parts={'TPS54319RTER':dict(pkg='RTEF',pins=_p5431,rows='')},
 summary='2.95-6 V input, 3 A synchronous step-down converter with integrated 45/42 mohm switches, 300 kHz to 2 MHz by a resistor, synchronizable, 0.827 V reference, peak current mode control, power good, soft start and tracking',
 rows='''vin_V|3|2.95//6|1|operating input voltage
vin_abs_max_V|2|-0.3//7|1|VIN
iout_max_A|1|//3|1||text
tj_max_C|2|-40//150|1|temperature range of the sheet and absolute maximum
theta_ja_K_W|3|/51.7/|1|standard board
theta_ja_custom_board_K_W|3|/37.0/|1|2 x 2 inch, 4 layers, 2 oz copper, 4 thermal vias
theta_jc_top_K_W|3|/69.3/|1|
theta_jb_K_W|3|/22/|1|
psi_jt_K_W|3|/0.8/|1|
psi_jb_K_W|3|/19.2/|1|
theta_jc_bot_K_W|3|/6.2/|1|
uvlo_falling_V|3|/2.6/2.8|1|internal lockout, direction not stated
shutdown_uA|3|/2/5|1|EN at 0 V, 25 C
quiescent_uA|3|/360/575|1|VSENSE 0.9 V, VIN 5 V, 25 C, not switching
reference_V|3|0.802/0.827/0.852|1|TJ 0 to 85 C
switch_high_side_mohm|3|/45/81|1|BOOT-PH 5 V
switch_low_side_mohm|3|/42/81|1|VIN 5 V
current_limit_A|3|4.2/6.6/|1|VIN 3 V|type:peak (high-side switch)
tsd_C|3|/165/|1|
clock_range_kHz|4|300//2000|1|by a resistor
clock_kHz|4|400/500/600|1|RT 400 kohm
on_time_min_ns|4|/65/|1|3 A; 120 typ without load
soft_start_current_uA|4|/2.2/|1|SS/TR''',
 equations=dict(clock_setting=dict(expr='R_T = 311890/f_SW^1.0793 kohm (f_SW in kHz) from RT/CLK to ground; f_SW = 133870/R_T^0.9393',src='ds',loc='p. 15 eq. 9 and 10',set_by='resistor',check='500 kHz: 381 kohm (computed)'),output_setting=divider(.827,'p. 11 eq. 1',1.8,80)),
 gaps=[('vout_V','no range in the tables of the sheet')],notes=['The text layer of the sheet prints the microampere values with the unit "mA" (a lost Greek letter).'])
F['tps54418'] = fam(family='TPS54418',pad='GND',parts={'TPS54418RTER':dict(pkg='RTEF',pins=_p5431.replace('SS/TR','SS'),rows='')},
 summary='2.95-6 V input, 4 A synchronous step-down converter with integrated 30/30 mohm switches, 200 kHz to 2 MHz by a resistor, synchronizable, 0.8 V reference, peak current mode control, power good, soft start',
 rows='''vin_V|5|2.95//6|1|operating input voltage
vin_abs_max_V|4|-0.3//7|1|VIN
iout_max_A|1|//4|1||text
tj_max_C|4|-40//150|1|recommended operating conditions
theta_ja_K_W|4|/50/|1|
theta_ja_custom_board_K_W|4|/37/|1|2 x 2 inch, 4 layers, 2 oz copper, 4 thermal vias
theta_jc_top_K_W|4|/59.1/|1|
theta_jb_K_W|4|/23.1/|1|
psi_jt_K_W|4|/1.4/|1|
psi_jb_K_W|4|/23.1/|1|
theta_jc_bot_K_W|4|/7.9/|1|
shutdown_uA|5|/2/5|1|EN at 0 V, 25 C
quiescent_uA|5|/350/500|1|VSENSE 0.9 V, VIN 5 V, 25 C, not switching
reference_V|5|0.795/0.803/0.811|1|TJ -40 to 150 C
switch_high_side_mohm|5|/30/60|1|BOOT-PH 5 V
switch_low_side_mohm|5|/30/60|1|VIN 5 V
current_limit_A|5|5.0/6.4/|1|instantaneous peak|type:peak (high-side switch)
tsd_C|5|/175/|1|
clock_range_kHz|5|200//2000|1|by a resistor
clock_kHz|5|400/500/600|1|RT 400 kohm
on_time_min_ns|6|/60/|1|4 A; 110 typ without load
soft_start_current_uA|6|/1.8/|1|SS''',
 equations=dict(clock_setting=dict(expr='R_RT = 311890/f_SW^1.0793 kohm (f_SW in kHz) from RT/CLK to ground; f_SW = 133870/R_RT^0.9393',src='ds',loc='p. 15 eq. 5',set_by='resistor',check='500 kHz: 381 kohm (computed)'),output_setting=divider(.8,'p. 13 eq. 1',1.8,80)),
 gaps=[('vout_V','no range in the tables of the sheet')])
F['tps54478'] = fam(family='TPS54478',pad='GND',parts={'TPS54478RTER':dict(pkg='RTEF',pins=_p5431,rows='')},
 summary='2.95-6 V input, 4 A synchronous step-down converter with integrated 30/30 mohm switches, 200 kHz to 2 MHz by a resistor, synchronizable, 0.6 V reference, peak current mode control, hiccup current limit, power good, soft start and tracking',
 rows='''vin_V|4|2.95//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
iout_max_A|4|0//4|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
theta_ja_K_W|5|/49.1/|1|
shutdown_uA|5|/0.7/2.5|1|EN at 0 V, 25 C
quiescent_uA|5|/525/700|1|VSENSE 0.7 V, VIN 5 V, 25 C, not switching
reference_V|5|0.594/0.600/0.606|1|TJ -40 to 150 C
switch_high_side_mohm|5|/30/60|1|BOOT-PH 5 V
switch_low_side_mohm|5|/30/60|1|VIN 5 V
current_limit_A|5|5.2/6.5/8.2|1|VIN 6 V, 500 kHz|type:peak (high-side switch)
tsd_C|5|/165/|1|
clock_range_kHz|6|200//2000|1|by a resistor
clock_kHz|6|400/500/600|1|RT 78.7 kohm
on_time_min_ns|6|/100/|1|VIN 5 V, 2 A; 120 typ without load (p. 16)
soft_start_current_uA|6|/2.2/|1|SS/TR above 0.15 V; 45 typ below''',
 equations=dict(clock_setting=dict(expr='R_T = 90066/f_SW^1.135 kohm (f_SW in kHz) from RT/CLK to ground; f_SW = 23439/R_T^0.8813',src='ds',loc='p. 16 eq. 7 and 8',set_by='resistor',check='500 kHz: 77.8 kohm (computed)'),output_setting=divider(.6,'p. 13 eq. 1',1.8,10)),
 gaps=[('vout_V','no range in the tables of the sheet')],notes=['The thermal table of the sheet prints the rows below junction-to-ambient against the wrong names (junction-to-case (top) 0.7 C/W, junction-to-top parameter 50.7 C/W); only junction-to-ambient is recorded.'])
for _s in ('tps5420','tps5410'): base.DRAWN.setdefault('D0008A',{})[_s] = 33
def _dc(slug,name,parts,summary,rows,clock,cloc,out,gaps=(),**kw):
    F[slug] = fam(family=name,parts=parts,summary=summary,rows=rows,equations=dict(clock_setting=fixed(clock,cloc),output_setting=out),**({'gaps':list(gaps)} if gaps else {}),**kw)
_sot6,_drl6 = 'GND SW VIN VFB EN VBST','VIN SW GND BST EN FB'
_dc('tps562209','TPS562209 and TPS563209',{'TPS562209DDCR':dict(pkg='DDC',pins=_sot6,m='2 A',f='122/72 mohm',rows=theta(4,'109.2 44.5 13.4 2.3 60.4 -')+'\niout_max_A|1|//2|1|front page|text\nswitch_high_side_mohm|5|/122/|1|25 C\nswitch_low_side_mohm|5|/72/|1|25 C\ncurrent_limit_A|5|2.5/3.2/4.3|1|inductor 2.2 uH|type:direct output current'),
  'TPS563209DDCR':dict(pkg='DDC',pins=_sot6,m='3 A',f='68/39 mohm',rows=theta(4,'87.9 42.2 13.6 1.9 13.3 -')+'\niout_max_A|1|//3|1|front page|text\nswitch_high_side_mohm|5|/68/|1|25 C\nswitch_low_side_mohm|5|/39/|1|25 C\ncurrent_limit_A|5|3.5/4.2/5.3|1|inductor 1.5 uH|type:direct output current')},
 '4.5-17 V input, {m} synchronous step-down converter with integrated {f} switches, D-CAP2 adaptive on-time, 650 kHz, 0.765 V reference, forced continuous conduction, internal soft start','''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN
vout_V|1|0.76//7|1|output voltage range|text
tj_max_C|4|-40//150|1|absolute maximum; the recommended conditions give only TA -40 to 85 C
quiescent_uA|5|/650/900|1|EN 5 V, VFB 0.8 V, 25 C, not switching
shutdown_uA|5|/3.0/10|1|EN at 0 V, 25 C
reference_V|5|758/765/772|0.001|25 C, VO 1.05 V, continuous conduction
uvlo_rising_V|5|3.45/3.75/4.05|1|VIN rising
soft_start_ms|5|0.7/1.0/1.3|1|internal
tsd_C|5|/155/|1|by design
clock_kHz|12|/650/|1|quasi-fixed|text''','Fixed by the internal on-time, 650 kHz; no setting pin','p. 12',dict(expr='V_OUT = 0.765 V*(1 + R2/R3), R2 from the output to VFB, R3 from VFB to ground',src='ds',loc='p. 13 eq. 1',check='R2 3.74 kohm, R3 10 kohm: 1.05 V (computed)'),[NO_ON])
_dc('tps563231','TPS563231',{'TPS563231DRLR':dict(pkg='DRL',pins=_drl6,m='3 A',rows='')},'4.5-17 V input, {m} synchronous step-down converter with integrated 95/55 mohm switches, D-CAP3 adaptive on-time, 600 kHz, 0.6 V reference, pulse skipping at light load, 1.6 mm x 1.6 mm SOT-563',f'''vin_V|5|4.5//17|1|recommended operating conditions
vin_abs_max_V|5|-0.3//19|1|VIN
vout_V|1|0.6//7|1|output voltage range|text
iout_max_A|1|//3|1|front page|text
tj_max_C|5|-40//125|1|recommended operating conditions
{theta(6,'135.8 45.5 23.8 1.2 24.0 -')}
quiescent_uA|7|/220/300|1|EN 5 V, FB 0.7 V, not switching
shutdown_uA|7|/2/12|1|EN at 0 V
uvlo_rising_V|7|/4.0/4.3|1|VIN rising
uvlo_falling_V|7|3.3/3.6/|1|VIN falling
reference_V|7|588/600/612|0.001|TJ 25 C
switch_high_side_mohm|7|/95/|1|25 C
switch_low_side_mohm|7|/55/|1|25 C
current_limit_A|7|3/3.9/4.8|1|low-side switch|type:valley (low side)
on_time_min_ns|7|/80/|1|by design
soft_start_ms|7|/1.5/|1|internal
tsd_C|7|/160/|1|by design
clock_kHz|7|/600/|1|VIN 12 V, VOUT 3.3 V, continuous conduction''','Fixed by the internal on-time, 600 kHz; no setting pin','p. 7 switching frequency',divider(.6,'p. 14 eq. 2',3.3,10))
for _s,_i,_t1,_t2,_teff,_r,_hs,_ls,_cl,_tsd,_o,_opg in (('tps563202',3,'137.0 43.2 22.0 - - -','- - - 0.9 21.8 -','65.0','790/806/822',95,57,'3.3/4.4/5.6',172,.806,'0.806'),('tps562202',2,'141.0 42.0 25.5 - - -','- - - 1.0 25.3 -','75.0','788/804/820',140,84,'2.24/3.1/4',160,.804,'0.804')):
    _n = _s.upper()
    _dc(_s,_n,{_n+'DRLR':dict(pkg='DRL',pins=_drl6,m=f'{_i} A',rows='')},f'4.3-17 V input, {_i} A synchronous step-down converter with integrated {_hs}/{_ls} mohm switches, D-CAP2 adaptive on-time, 580 kHz, {_opg} V reference, pulse skipping at light load, 1.6 mm x 1.6 mm SOT-563',f'''vin_V|4|4.3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN
vout_V|1|{_opg}//7|1|output voltage range|text
iout_max_A|1|//{_i}|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,_t1)}
{theta(5,_t2)}
theta_ja_evm_K_W|4|/{_teff}/|1|on the evaluation board of the maker
quiescent_uA|6|/380/520|1|EN 5 V, FB 1 V, not switching
shutdown_uA|6|/1/3|1|EN at 0 V
uvlo_rising_V|6|/4.0/4.3|1|VIN rising
uvlo_falling_V|6|3.3/3.6/|1|VIN falling
reference_V|6|{_r}|0.001|25 C, continuous conduction; 0.815 typ in pulse skipping
switch_high_side_mohm|6|/{_hs}/|1|25 C
switch_low_side_mohm|6|/{_ls}/|1|25 C
current_limit_A|6|{_cl}|1|inductor valley current|type:valley (low side)
soft_start_ms|6|/1.2/|1|10 to 90 %
tsd_C|6|/{_tsd}/|1|by design
clock_kHz|6|/580/|1|VO 1.05 V, continuous conduction''','Fixed by the internal on-time, 580 kHz; no setting pin','p. 6 switching frequency',divider(_o,'p. 14 eq. 2',3.3,10,'R_FBT','R_FBB'),[NO_ON])
_dc('tps563240','TPS563240',{'TPS563240DDCR':dict(pkg='DDC',pins=_sot6,rows='')},'4.5-17 V input, 3 A synchronous step-down converter with integrated 70/30 mohm switches, D-CAP3 adaptive on-time, 1.4 MHz, 0.6 V reference, light load operation above 25 kHz',f'''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN
vout_V|1|0.6//7|1|output voltage range|text
iout_max_A|1|//3|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'117.1 57.3 31.2 11.2 31.3 -')}
quiescent_uA|5|/235/300|1|EN 5 V, VFB 0.7 V, 25 C, not switching
shutdown_uA|5|/2.5/10|1|EN at 0 V, 25 C
uvlo_rising_V|5|/4.2/4.4|1|VIN rising
uvlo_falling_V|5|3.6/3.8/|1|VIN falling
reference_V|5|588/600/612|0.001|continuous conduction
switch_high_side_mohm|5|/70/|1|25 C
switch_low_side_mohm|5|/30/|1|25 C
current_limit_A|5|5.5/6.3/7.1|1||type:peak (high-side switch)
current_limit_valley_A|5|3.1/3.9/4.7|1|low-side switch
on_time_min_ns|5|/50/|1|VIN 12 V, 3 A, by design
soft_start_ms|5|/1.7/|1|internal
tsd_C|5|/160/|1|by design
clock_kHz|5|/1400/|1|''','Fixed by the internal on-time, 1.4 MHz; no setting pin','p. 5 switching frequency',divider(.6,'p. 14 eq. 2',3.3,10))
_dc('tps563252','TPS56325x',{f'TPS56325{n}DRLR':dict(pkg='DRL',pins='VIN SW GND PG EN FB',m=m,rows=f'quiescent_uA|5|/{q}/|1|EN 5 V, FB 0.65 V, no load, not switching') for n,m,q in ((2,'pulse skipping at light load',100),(7,'forced continuous conduction',370))},'3-17 V input, 3 A synchronous step-down converter with integrated 55/24.3 mohm switches, D-CAP3 adaptive on-time, 1.2 MHz, 0.6 V reference, power good, bootstrap capacitor inside, {m}, 1.6 mm x 1.6 mm SOT-563',f'''vin_V|5|3//17|1|input voltage range
vin_abs_max_V|4|-0.3//18|1|VIN
vout_V|1|0.6//10|1|output voltage range|text
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'137.4 58.8 29.8 1.3 29.4 -')}
theta_ja_evm_K_W|5|/74/|1|on the evaluation board of the maker
shutdown_uA|5|/2/|1|EN at 0 V, no load
uvlo_rising_V|5|2.80/2.92/3.00|1|VIN rising
uvlo_falling_V|5|2.60/2.72/2.80|1|VIN falling
reference_V|5|591/600/609|0.001|TJ -40 to 125 C
switch_high_side_mohm|5|/55.0/|1|25 C, VIN at least 5 V
switch_low_side_mohm|5|/24.3/|1|25 C, VIN at least 5 V
clock_kHz|5|/1.2/|1000|25 C, VOUT 3.3 V
current_limit_A|5|3.1/4.1/5.0|1|inductor valley current|type:valley (low side)
tsd_C|6|/155/|1|by design''','Fixed by the internal on-time, 1.2 MHz; no setting pin','p. 5 switching frequency',divider(.6,'p. 16 eq. 3',3.3,10),[NO_ON])
_dc('tps56528','TPS56528',{'TPS56528DDAR':dict(pkg='DDA8',pins='EN VFB VREG5 PG GND SW VBST VIN EP',rows='')},'4.5-18 V input, 5 A synchronous step-down converter with integrated 68/37 mohm switches, D-CAP2 adaptive on-time, 650 kHz, 0.6 V reference, pulse skipping at light load, power good',f'''vin_V|4|4.5//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
iout_max_A|1|//5|1|title of the sheet|text
tj_max_C|4|-40//150|1|recommended operating conditions
{theta(5,'44.4 51.6 27.8 8.7 27.7 5.3')}
quiescent_uA|5|/170/350|1|EN 5 V, FB 0.7 V, 25 C, not switching
shutdown_uA|5|/3.8/10|1|EN at 0 V, 25 C
reference_V|5|588/600/612|0.001|TA -40 to 85 C, continuous conduction
switch_high_side_mohm|5|/68/|1|25 C
switch_low_side_mohm|5|/37/|1|25 C
current_limit_A|5|5.5/6.2/7.8|1|inductor 1.5 uH; the sheet does not say which current|text
tsd_C|5|/165/|1|by design
clock_kHz|10|/650/|1|pseudo-constant|text''','Fixed by the internal on-time, 650 kHz; no setting pin','p. 10',divider(.6,'p. 13',1.05,10),[NO_ON,('vout_V','only the lower end, 0.6 V, is printed')])
_dc('tps56628','TPS56628',{'TPS56628DDAR':dict(pkg='DDA8',pins='EN VFB VREG5 PG GND SW VBST VIN EP',rows='')},'4.5-18 V input, 6 A synchronous step-down converter with integrated 36/28 mohm switches, D-CAP2 adaptive on-time, 650 kHz, 0.765 V reference, pulse skipping at light load, power good',f'''vin_V|3|4.5//18|1|recommended operating conditions
vin_abs_max_V|2|-0.3//20|1|VIN
vout_V|1|0.76//5.5|1|output voltage range|text
iout_max_A|1|//6|1|title of the sheet|text
tj_max_C|2|-40//150|1|absolute maximum; the recommended conditions give only TA -40 to 85 C
{theta(2,'43.5 49.4 25.6 7.4 25.5 5.2')}
quiescent_uA|3|/950/1400|1|EN 5 V, VFB 0.8 V, 25 C, not switching
shutdown_uA|3|/3/10|1|EN at 0 V, 25 C
reference_V|3|757/765/773|0.001|25 C, continuous conduction; 0.751 to 0.779 over TA -40 to 85 C
switch_high_side_mohm|3|/36/|1|25 C
switch_low_side_mohm|3|/28/|1|25 C
current_limit_A|3|6.6/7.3/8.9|1|inductor 1.5 uH; the sheet does not say which current|text
soft_start_ms|4|0.7/1.0/1.3|1|internal
tsd_C|4|/165/|1|by design
clock_kHz|7|/650/|1|pseudo-constant|text''','Fixed by the internal on-time, 650 kHz; no setting pin','p. 7',divider(.765,'p. 12 eq. 2',1.05,22.1),[NO_ON])
_rnn = dict(pkg=None,pkgname='VQFN-HR-18 (RNN0018A)',body=[3.5,3.5,1],pins='BOOT VIN PGND PGND PGND SW SW PGND PGND PGND VIN AGND FB SS EN PGOOD VREG5 MODE')
_modeC = lambda p,o: dict(clock_setting=dict(expr='Two resistors at MODE, R_MH from VREG5 and R_ML to ground, pick 400, 800 or 1200 kHz, the current limit and forced or discontinuous conduction: with 51 kohm to ground 200 or 180 kohm gives 1200 kHz forced, 91 or 82 kohm 800 kHz, 150 or 120 kohm 400 kHz discontinuous',src='ds',loc=p,set_by='resistor',method='table',check='R_MH 120 kohm, R_ML 20 kohm: 800 kHz, forced conduction, high limit'),
  output_setting=divider(.6,o,1.2,10,'R_UPPER','R_LOWER'))
for _s,_n,_i,_vin,_sup,_t,_q,_sd,_hs,_ls,_cl,_cl1,_on,_ml,_ol,_ss,_uv in (
  ('tps568215','TPS568215',8,'4.5//17','4.5-17','42.3 23.9 10.0 0.5 10.0 0.5','/600/700','/7/',19,'9.4','8/9.4/10.8','6/7.1/8.15',54,'p. 15 table of the MODE pin','p. 20 eq. 6','/1.045/','4.1/4.3/4.5'),
  ('tps56c215','TPS56C215',12,'3.8//17','3.8-17','29.5 17.0 8.6 0.4 8.6 0.5','/146/','/9.3/','7.8','3.2','11.73/13.8/15.87','9.775/11.5/13.225',60,'p. 17 table of the MODE pin','p. 22 eq. 6','/1.2/','/4.25/')):
    F[_s] = fam(family=_n,parts={_n+'RNNR':dict(_rnn,rows='')},summary=f'{_sup} V input, {_i} A synchronous step-down converter with integrated {_hs}/{_ls} mohm switches, D-CAP3 adaptive on-time, 400, 800 or 1200 kHz and two current limits by resistors, 0.6 V reference, forced or discontinuous conduction, power good, soft start',
     rows=f'''vin_V|4|{_vin}|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|1|0.6//5.5|1|output voltage range|text
iout_max_A|4|0//{_i}|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
{theta(5,_t)}
quiescent_uA|5|{_q}|1|EN 5 V, 25 C, not switching
shutdown_uA|5|{_sd}|1|EN at 0 V, 25 C
reference_V|5|594/600/606|0.001|TJ -40 to 150 C
switch_high_side_mohm|5|/{_hs}/|1|25 C
switch_low_side_mohm|5|/{_ls}/|1|25 C
soft_start_current_uA|5|4.9/6/7.1|1|SS
current_limit_A|5|{_cl}|1|high setting of the MODE pin|type:valley (low side)
current_limit_low_setting_A|5|{_cl1}|1|low setting of the MODE pin, valley current
uvlo_rising_V|6|{_uv}|1|VREG5 rising
on_time_min_ns|6|/{_on}/|1|VIN 17 V, VOUT 0.6 V, 1200 kHz
soft_start_ms|6|{_ss}|1|internal
tsd_C|6|/160/|1|''',literal=span(400,1200,'the lowest and the highest of the three settings',_ml),
     equations=_modeC(_ml,_ol),gaps=[('clock_kHz','the table of the tests prints on-times; the MODE pin table gives 400, 800 and 1200 kHz as nominal values')],nolands='irregular lands, drawn in the sheet (RNN0018A); not transcribed')
_rje = quad(20,2.8,.45,.6,.2,.76); _rje[-1] = ['21',-.06,.018,.675,.76]
PACKAGE['RJEA'] = ('RJE0020A','VQFN-HR-20 (RJE0020A)',[3,3,1],_rje,'0.6 0.2 2.8 0.45 0.675 0.76 0.06 0.018')
F['tps568230'] = fam(family='TPS568230',pad='GND',parts={'TPS568230RJER':dict(pkg='RJEA',pins='BST VIN VIN VIN VIN SW GND GND PGOOD NC SS EN AGND FB MODE NC VCC GND SW SW EP',rows='')},
 summary='4.5-18 V input, 8 A synchronous step-down converter with integrated 19.5/9.5 mohm switches, D-CAP3 adaptive on-time, 600, 800 or 1000 kHz and the light load mode by resistors, 0.6 V reference, 105 uA quiescent current, power good, soft start',
 rows=f'''vin_V|4|4.5//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//22|1|VIN
vout_V|1|0.6//7|1|output voltage range|text
iout_max_A|4|//8|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'44.9 32.3 13.3 1.3 13.5 16.1')}
quiescent_uA|5|/105/|1|EN 3.3 V, no load, not switching
shutdown_uA|5|/2/|1|EN at 0 V, no load
reference_V|5|592/600/611|0.001|TJ -40 to 125 C
clock_kHz|5|/600/|1|600 kHz setting, VO 1 V, 25 C
on_time_min_ns|5|/60/|1|25 C
switch_high_side_mohm|5|/19.5/|1|25 C
switch_low_side_mohm|5|/9.5/|1|25 C
soft_start_ms|5|/1.3/|1|SS open
soft_start_current_uA|5|/5/|1|SS
current_limit_A|5|8.1/9.8/12|1|inductor valley current|type:valley (low side)
uvlo_rising_V|6|/4.2/4.4|1|VIN rising
uvlo_falling_V|6|3.6/3.8/|1|VIN falling
tsd_C|6|/150/|1|by design''',literal=span(600,1000,'the lowest and the highest of the three settings','p. 17 table 1'),
 equations=dict(clock_setting=dict(expr='Two resistors at MODE, R_MH from VCC and R_ML to ground: 330 kohm with 5.1, 15 or 27 kohm gives 600, 800 or 1000 kHz with pulse skipping; 300 with 43, 150 with 33, 160 with 51 the same above the audible range; 110, 75 or 51 with 51 kohm the same in forced conduction',src='ds',loc='p. 17 table 1',set_by='resistor',method='table',check='R_MH 330 kohm, R_ML 15 kohm: 800 kHz, pulse skipping'),
  output_setting=divider(.6,'p. 19 eq. 4',5,10,'R_UPPER','R_LOWER')))
F['tps56121'] = fam(family='TPS56121',parts={'TPS56121DQPR':dict(pkg=None,pkgname='LSON-CLIP-22 (DQP), 6 x 5 mm, thermal pad',body=[6,5,1.5],lands=dual(22,4.95,.5,.85,.28,pad=(3.24,5.48)),landsloc='p. 28-30, DQP drawings (images, read by eye): 0.85 x 0.28 mm lands, 0.5 mm pitch, 5.8 mm over the ends, pad 3.24 x 5.48 mm',pins='COMP FB GND BOOT GND SW SW SW SW SW SW VIN VIN VIN VIN VIN VIN ILIM BP VDD EN/SS PGD EP',rows='')},pad='GND',
 summary='4.5-14 V input, 15 A synchronous step-down converter with integrated 4.5/1.9 mohm switches, 300 kHz, 500 kHz or 1 MHz by a resistor, 0.6 V reference, voltage mode control with input feed-forward, current limit by a resistor, power good, soft start',
 rows=f'''vin_V|4|4.5//14|1|recommended operating conditions
vin_abs_max_V|4|-0.3//16.5|1|VDD, VIN
iout_max_A|1|//15|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'34.6 22.9 - 0.6 5.0 0.3')}
reference_V|5|594/600/606|0.001|TJ -40 to 125 C
shutdown_uA|5|/80/120|1|EN/SS at 0.2 V
quiescent_uA|5|/2.5/5.0|1000|FB 1 V, not switching
uvlo_rising_V|5|4.0//4.3|1|VDD
soft_start_current_uA|5|8/10/12|1|EN/SS
clock_kHz|5|450/500/550|1|COMP to ground open
clock_40k2_kHz|5|270/300/330|1|40.2 kohm from COMP to ground
clock_13k3_kHz|5|0.8/0.95/1.1|1000|13.3 kohm from COMP to ground
on_time_min_ns|5|//100|1|minimum controllable pulse width, by design
switch_high_side_mohm|6|/4.5/6.5|1|25 C
switch_low_side_mohm|6|/1.9/2.7|1|25 C
current_limit_A|6|27/34/39|1|25 C, fixed high-side limit; the low-side limit is set by a resistor|type:peak (high-side switch)
tsd_C|6|/145/|1|by design''',literal=span(300,1000,'nominal values of the lowest and the highest of the three settings','p. 1 and p. 12'),
 equations=dict(clock_setting=dict(expr='COMP to ground open: 500 kHz; 40.2 kohm: 300 kHz; 13.3 kohm: 1 MHz',src='ds',loc='p. 12 oscillator',set_by='resistor',method='table',check='40.2 kohm: 300 kHz'),
  output_setting=dict(expr='R7 = 0.6 V*R4/(V_OUT - 0.6 V), R4 (10 to 50 kohm) from the output to FB, R7 from FB to ground',src='ds',loc='p. 19 eq. 16',check='V_OUT 1.0 V, R4 20.5 kohm: 30.8 kohm'),
  current_limit_setting=dict(expr='R_OCSET = (I_OUT(max) - I_PP/2)*95 + 62.5 ohm from ILIM to ground (I in A)',src='ds',loc='p. 12 eq. 2',check='20 A trip point, ripple 4.2 A: 1.76 kohm')),
 gaps=[('vout_V','no range in the tables of the sheet')])
PACKAGE['RHAP'] = ('RHA0040P','VQFN-40 (RHA0040P)',[6,6,1],quad(40,5.8,.5,.6,.25,3.3),'0.6 0.25 5.8 0.5 3.3')
PACKAGE['NGQ'] = ('NGQ0008A','WSON-8 (NGQ0008A)',[3,3,.8],dual(8,2.8,.5,.6,.25,pad=(1.6,2)),'0.6 0.25 2.8 0.5 1.6 2')
F['lm5141'] = fam(family='LM5141',
 parts={'LM5141RGER':dict(pkg='RGE',pins='DEMB VDDA AGND RT DITH OSC LOL LO PGND VCC HB SW HO HOL VIN VCCX VOUT CS FB COMP PG SS EN RES EP',rows='')},
 summary='3.8-65 V input synchronous step-down controller for external N-channel transistors, 440 kHz or 2.2 MHz by a pin and trimmed by a resistor, 3.3 V, 5 V or 1.5 to 15 V by a divider, peak current mode control, 75 mV current limit threshold, gate drivers with separate source and sink pins, 35 uA standby current',
 rows='''vin_V|5|3.8//65|1|recommended operating conditions
vin_abs_max_V|4|-0.3//70|1|VIN
vout_V|5|1.5//15|1|VOUT and CS pins, recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'34.1 36.8 12.1 0.5 12.2 2.9')+'''
quiescent_uA|6|/35/45|1|standby, output in regulation, no load, not switching, DEMB at ground
shutdown_uA|6|/10/12.5|1|EN at 0 V, VIN 8 to 18 V
uvlo_rising_V|6|3.25/3.4/3.55|1|VCC rising
current_sense_threshold_mV|6|68/75/82|1|CS to VOUT
output_3v3_V|6|3.273/3.3/3.327|1|FB at VDDA, VIN 3.8 to 42 V
output_5v_V|6|4.96/5.0/5.04|1|FB at ground, VIN 5.5 to 42 V
reference_V|6|1.193/1.2/1.207|1|FB with a divider
soft_start_current_uA|8|16/22/28|1|SS
tsd_C|8|/175/|1|
clock_kHz|8|420/440/460|1|OSC at ground, VIN 8 to 18 V
clock_2m2_kHz|8|2100/2200/2300|1|OSC at VDDA, VIN 8 to 18 V
on_time_min_ns|8|/45/66|1|''',
 literal=span(300,2530,'typical ends: 300 to 500 kHz with OSC at ground, 1.8 to 2.53 MHz with OSC at VDDA','p. 8 switching characteristics'),
 equations=dict(clock_setting=dict(expr='OSC at ground 440 kHz, at VDDA 2.2 MHz; a resistor from RT to ground moves it: R_T = (1/f - 0.0216)/0.0086 kohm (f in MHz) in the 2.2 MHz range, R_T = (1/f - 1.38e-5)/4.5e-5 kohm (f in kHz) in the 440 kHz range; RT open or grounded: the fixed frequency',src='ds',loc='p. 13 eq. 1, p. 14 eq. 2',set_by='pin',check='2.2 MHz: 50.3 kohm; 440 kHz: 50.2 kohm (computed)'),
  output_setting=dict(expr='FB at VDDA: 3.3 V; FB at ground: 5 V; with a divider V_OUT = 1.2 V*(1 + R_FB2/R_FB1), R_FB2 from the output to FB, R_FB1 from FB to ground, their parallel value above 5 kohm',src='ds',loc='p. 16 eq. 4 and 5',check='R_FB2 90 kohm, R_FB1 10 kohm: 12 V (computed)'),
  current_limit_setting=noset('Peak inductor current = 75 mV/R_SENSE between CS and VOUT','p. 18 current limit','7 mohm: 10.7 A (computed)')),
 gaps=[_outside[0]])
F['lm5143'] = fam(family='LM5143',
 parts={'LM5143RHAR':dict(pkg='RHAP',pins='SS2 COMP2 FB2 CS2 VOUT2 VCCX PG2 HOL2 HO2 SW2 HB2 LOL2 LO2 PGND2 VCC VCC PGND1 LO1 LOL1 HB1 SW1 HO1 HOL1 PG1 VIN VOUT1 CS1 FB1 COMP1 SS1 EN1 RES DEMB MODE AGND VDDA RT DITH SYNCOUT EN2 EP',rows='')},
 summary='3.5-65 V input dual synchronous step-down controller for external N-channel transistors, two outputs or two interleaved phases, 100 kHz to 2.2 MHz by a resistor, 3.3 V, 5 V or 0.6 to 55 V by a divider, peak current mode control, 73 mV current limit threshold, gate drivers with separate source and sink pins',
 rows='''vin_abs_max_V|7|-0.3//70|1|VIN
vout_V|5|0.6//55|1|FB1 and FB2 with a divider|text
tj_max_C|8|-40//150|1|recommended operating conditions
'''+theta(8,'34.8 22.8 9.5 0.3 9.4 1.3')+'''
quiescent_uA|9|/24/|1|standby, channel 1 on at 3.3 V, no load, not switching
shutdown_uA|9|/3.5/7|1|EN1 and EN2 at 0 V
uvlo_rising_V|9|3.2/3.3/3.4|1|VCC rising
current_sense_threshold_mV|9|66/73/82|1|CS to VOUT
output_3v3_V|10|3.267/3.3/3.335|1|FB at VDDA, VIN 3.5 to 65 V
output_5v_V|10|4.95/5/5.05|1|FB at ground, VIN 5.5 to 65 V
reference_V|10|0.594/0.6/0.606|1|TJ -40 to 125 C
soft_start_current_uA|12|16/21/28|1|SS
tsd_C|12|/175/|1|
clock_kHz|12|195/220/245|1|RT 100 kohm; 100 typ at 220 kohm
clock_10k_kHz|12|/2.2/|1000|RT 10 kohm
on_time_min_ns|12|/38/80|1|''',
 literal={**span(100,2200,'programmable','p. 18 and p. 21'),'vin_V':dict(min=3.5,max=65,cond='test range of the 3.3 V output; the recommended table prints -0.3 to 65 V',src='ds',loc='p. 10 output voltage setpoint',method='text')},
 equations=dict(clock_setting=dict(expr='R_RT = 22/f_SW kohm (f_SW in MHz) from RT to AGND',src='ds',loc='p. 21 eq. 1',set_by='resistor',check='220 kHz: 100 kohm (computed)'),
  output_setting=dict(expr='FB at VDDA: 3.3 V; FB at ground: 5 V; with a divider R_FB1 = (V_OUT/0.6 V - 1)*R_FB2, R_FB1 from the output to FB, R_FB2 (10 to 20 kohm) from FB to ground',src='ds',loc='p. 23 eq. 5',check='V_OUT 12 V, R_FB2 10 kohm: 190 kohm (computed)'),
  current_limit_setting=noset('Peak inductor current = 73 mV/R_S between CS and VOUT','p. 25','7 mohm: 10.4 A (computed)')),
 gaps=[_outside[0]])
F['lm25145'] = fam(family='LM25145',pad='AGND',
 parts={'LM25145RGYR':dict(pkg='RGY20',pins='EN/UVLO RT SS/TRK COMP FB AGND SYNCOUT SYNCIN NC PGOOD ILIM PGND LO VCC EP NC BST HO SW VIN EP',rows='')},
 summary='6-42 V input synchronous step-down controller for external N-channel transistors, 100 kHz to 1 MHz by a resistor, 0.8 V reference, voltage mode control with input feed-forward, valley current limit on the low-side on-resistance or a shunt, synchronization in and out, power good',
 rows='''vin_V|7|6//42|1|recommended operating conditions
vin_abs_max_V|6|-0.3//45|1|VIN
tj_max_C|7|-40//125|1|recommended operating conditions
'''+theta(7,'36.8 28 11.8 0.4 11.7 2.1')+'''
quiescent_uA|7|/1.8/2.1|1000|EN/UVLO 1.5 V, SS/TRK 0 V, not switching
shutdown_uA|7|/13.5/16|1|EN/UVLO at 0 V
vcc_V|7|7.3/7.5/7.7|1|VIN 9 to 42 V, up to 20 mA
uvlo_rising_V|7|4.8/4.93/5.2|1|VCC rising
uvlo_pin_V|8|1.164/1.2/1.236|1|EN/UVLO rising
reference_V|8|792/800/808|0.001|FB at COMP
soft_start_current_uA|8|8.5/10/12|1|SS/TRK
clock_kHz|8|380/400/420|1|RT 25 kohm; 100 typ at 100 kohm, 780 typ at 12.5 kohm
on_time_min_ns|9|/40/60|1|HO, BST - SW 7 V
off_time_min_ns|9|/140/200|1|HO, BST - SW 7 V
limit_set_current_uA|9|90/100/110|1|ILIM source with a shunt
limit_set_current_rds_uA|9|180/200/220|1|ILIM source with the on-resistance as sense element, 25 C''',
 literal=span(100,1000,'set by the resistor at RT','p. 20 frequency adjust'),
 equations=dict(clock_setting=dict(expr='R_RT = 10^4/F_SW kohm (F_SW in kHz) from RT to AGND',src='ds',loc='p. 20 eq. 3',set_by='resistor',check='400 kHz: 25 kohm (computed); the table of the sheet has 24.9 kohm'),
  output_setting=divider(.8,'p. 19',5,10,'R_FB1','R_FB2'),
  current_limit_setting=noset('The low-side valley current gives the limit: I*R_DS(on) = R_ILIM*200 uA, or I*R_S = R_ILIM*100 uA with a shunt, R_ILIM from ILIM to the sense element','p. 9 overcurrent protection, p. 23','shunt 5 mohm, R_ILIM 750 ohm: 15 A valley (computed)')),
 gaps=[_fet,_novout])
F['lm5088'] = fam(family='LM5088',
 parts={f'LM5088MHX-{n}/NOPB':dict(pkg='PWP16',pins=f'VIN EN SS RAMP RT/SYNC GND COMP FB OUT {p} CSG CS SW HG BOOT VCC EP',m=m,rows='') for n,p,m in ((1,'DITH','frequency dithering'),(2,'RES','hiccup restart timer'))},
 summary='4.5-75 V input step-down controller for one external high-side N-channel transistor and a diode, 50 kHz to 1 MHz by a resistor, 1.205 V reference, emulated peak current mode control with a sense resistor, {m}',
 rows='''vin_V|5|4.5//75|1|recommended operating conditions
vin_abs_max_V|5|//76|1|VIN
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/40/|1|
theta_jc_bot_K_W|6|/6/|1|
quiescent_uA|6|/3.8/5.5|1000|operating, FB 1.3 V
shutdown_uA|6|/15/26|1|EN at 0 V
uvlo_rising_V|6|3.7/4/4.2|1|VCC rising
soft_start_current_uA|6|8/11/13|1|SS
reference_V|6|1.187/1.205/1.223|1|FB at COMP
clock_kHz|6|180/200/220|1|RT 31.6 kohm
clock_11k3_kHz|6|430/500/565|1|RT 11.3 kohm
current_sense_threshold_mV|7|112/120/136|1|CS to CSG, RAMP at 0 V
tsd_C|7|/165/|1|''',
 literal=span(50,1000,'recommended','p. 3 RT pin and p. 10'),
 equations=dict(clock_setting=dict(expr='R_RT = (1/f_SW - 280 ns)/152 pF from RT to GND',src='ds',loc='p. 12 eq. 1',set_by='resistor',check='200 kHz: 31.1 kohm (computed; the test table has 31.6 kohm)'),
  output_setting=dict(expr='V_OUT = 1.205 V*(1 + R_FB2/R_FB1), R_FB2 from V_OUT to FB, R_FB1 from FB to ground; from the application circuit, the sheet prints no equation',src='ds',loc='p. 11 figure 7-1, p. 13 error amplifier',check='R_FB2 31.5 kohm, R_FB1 10 kohm: 5.0 V (computed)'),
  current_limit_setting=noset('Peak current at V_CS(TH)/R_S, 120 mV typ between CS and CSG, less the emulated ramp','p. 7 current limit','10 mohm: 12 A before the ramp (computed)')),
 gaps=[NO_ON,*_outside])
F['lm25118'] = fam(family='LM25118',
 parts={'LM25118MHX/NOPB':dict(pkg='PWP20',pins='VIN UVLO RT EN RAMP AGND SS FB COMP VOUT SYNC CS CSG PGND LO VCC VCCX HB HO HS EP',rows='')},
 summary='3-42 V input buck-boost controller for two external N-channel transistors and two diodes, moving from step-down to buck-boost as the input nears the output, to 500 kHz, 1.23 V reference, emulated current mode control',
 rows='''vin_V|6|3//42|1|recommended operating conditions
vin_abs_max_V|6|-0.3//45|1|VIN, EN, VOUT
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/40/|1|JEDEC 4-layer board, 4 thermal vias
theta_ja_12_vias_K_W|6|/35/|1|JEDEC 4-layer board, 12 thermal vias
theta_ja_2_layer_K_W|6|/110/|1|JEDEC 2-layer board
theta_jc_bot_K_W|6|/4/|1|
quiescent_uA|7|/4.5/5.5|1000|into VIN, VCCX at 0 V; 1 typ with VCCX at 5 V
shutdown_uA|7|/1/10|1|EN at 0 V
vcc_V|7|6.8/7/7.2|1|VCCX at 0 V
uvlo_rising_V|7|3.52/3.7/3.86|1|VCC rising
uvlo_pin_V|7|1.191/1.231/1.271|1|UVLO pin rising
soft_start_current_uA|8|7.5/10.5/13.5|1|SS
reference_V|8|1.212/1.23/1.248|1|FB at COMP
on_time_min_ns|8|/70/|1|HO
clock_kHz|8|178/200/224|1|RT 29.11 kohm
clock_9k5_kHz|8|450/515/575|1|RT 9.525 kohm
current_sense_threshold_mV|8|-147/-125/-103|1|CS to CSG, step-down mode, RAMP at 0
current_sense_threshold_bb_mV|8|-300/-255/-218|1|CS to CSG, buck-boost mode, RAMP at 0
gate_low_source_A|8|/2.2/|1|LO, 8 V
gate_low_sink_A|8|/2.7/|1|LO, 8 V
gate_high_source_A|9|/2.2/|1|HO, 8 V
gate_high_sink_A|9|/3.5/|1|HO, 8 V
tsd_C|9|/165/|1|''',
 literal=span(50,500,'recommended','p. 4 RT pin, p. 12'),
 equations=dict(clock_setting=dict(expr='R_T = 6.4e9/f - 3.02e3 (ohm, Hz)',src='ds',loc='p. 15',set_by='resistor',check='200 kHz: 28.98 kohm (computed), 29.11 kohm in the table on p. 8'),
  output_setting=divider(1.23,'p. 30 eq. 43',12,.309,'R8','R9'),
  current_limit_setting=noset('Peak current from V_CS(TH)/R_S, 125 mV typ in step-down mode and 255 mV typ in buck-boost mode, less the emulated ramp','p. 8 current limit','15 mohm, step-down: 8.3 A before the ramp (computed)')),
 gaps=_outside)
F['lm34936'] = fam(family='LM34936',
 parts={'LM34936RHFR':dict(pkg='RHF',pins=' '.join(_p5176[3:]+_p5176[:3])+' EP',rows='')},
 summary='4.2-30 V input synchronous four-switch buck-boost controller for external N-channel transistors, output 0.8 to 30 V, 100 to 600 kHz by a resistor, 0.8 V reference, average current loop',
 rows='''vin_V|5|4.2//30|1|recommended operating conditions
vin_abs_max_V|5|-0.3//42|1|VIN
vout_V|5|0.8//30|1|VOSNS, recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
clock_range_kHz|5|100//600|1|recommended operating conditions
'''+theta(6,'34.7 26.6 6.3 0.3 6.2 2.0')+'''
quiescent_uA|6|/2/4|1000|EN 2 V, FB 0.9 V
shutdown_uA|6|/2.6/10|1|EN at 0 V
uvlo_rising_V|6|3.11/3.27/3.43|1|VCC rising
reference_V|6|0.788/0.800/0.812|1|FB at COMP
soft_start_current_uA|6|3.75/5/6.35|1|SS
clock_kHz|6|175/200/225|1|RT 40 kohm
clock_20k_kHz|6|350/390/430|1|RT 20 kohm
current_sense_threshold_buck_mV|7|60/80/94|1|valley
current_sense_threshold_boost_mV|7|96/120/140|1|peak
average_current_threshold_mV|7|43/50/57|1|ISNS(+) to ISNS(-)
tsd_C|8|/165/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = (1/f_SW - 190 ns)/116 pF from RT/SYNC to AGND',src='ds',loc='p. 17 eq. 5',set_by='resistor',check='300 kHz: 27.1 kohm (computed)'),
  output_setting=divider(.8,'p. 22 eq. 12',12,20,'R_FB2','R_FB1'),
  current_limit_setting=noset('Boost: peak inductor current 120 mV/R_SENSE; buck: valley inductor current 80 mV/R_SENSE','p. 23 eq. 17 and 18, p. 7','8 mohm: 15 A peak in boost, 10 A valley in buck (computed)')),
 gaps=[NO_ON,_outside[0]])
_hyst = lambda eq,loc: dict(expr='No oscillator, hysteretic control: F = V_OUT/V_IN*(V_IN - V_OUT)*ESR/(V_HYST*a*L + V_IN*delay*ESR), a = (R1 + R2)/R2, V_HYST 10 mV typ, delay that of the chip (90 ns typ) and of the transistor',src='ds',loc=loc,set_by='none',check='V_IN 12 V, V_OUT 3.3 V, 22 uH, ESR 80 mohm, delay 110 ns: 277 kHz (computed)')
def _lm348(name,parts,pins,r,m,eqs):
    return fam(family=name,parts={parts:dict(pkg='DGK',pins=pins,rows='')},summary='4.5-35 V input step-down controller for one external P-channel transistor and a diode, hysteretic control without compensation, above 1 MHz possible, '+m+', current limit on the on-resistance set by a resistor',
     rows='vin_V|4|4.5//35|1|recommended operating conditions\nvin_abs_max_V|4|-0.3//36|1|'+r,equations=eqs,gaps=[_fet,('clock_kHz','hysteretic: the parts around set it, see equations.clock_setting'),('vout_V','no range in the tables of the sheet')])
_adj = lambda loc: dict(expr='R_ADJ = I_IND_PEAK*R_DS(on)/I_CL_ADJ from ADJ to VIN, I_CL_ADJ 5.5 uA typ, 3.0 uA min for the design',src='ds',loc=loc,check='4 A, 100 mohm, 3 uA: 133 kohm (computed)')
F['lm3485'] = _lm348('LM3485','LM3485MMX/NOPB','ISENSE GND NC FB ADJ PWR_GND PGATE VIN','PGATE, ISENSE and ADJ; VIN is not listed\ntj_max_C|4|-40//125|1|recommended operating conditions\n'+theta(4,'163.3 56.7 83.2 5.9 81.9 -')+'''
quiescent_uA|5|/250/400|1|FB 1.5 V, not switching; max over TJ -40 to 125 C
reference_V|5|1.217/1.242/1.267|1|limits over TJ -40 to 125 C
hysteresis_mV|5|/14/20|1|comparator, TJ -40 to 125 C; 10 typ at 25 C
limit_set_current_uA|5|3.0/5.5/7.0|1|ADJ, limits over TJ -40 to 125 C
on_time_min_ns|5|/100/|1|normal operation, 1000 pF at PGATE
gate_source_A|5|/0.44/|1|VIN 7 V, PGATE 3.5 V
gate_sink_A|5|/0.32/|1|VIN 7 V, PGATE 3.5 V''','1.242 V reference',dict(clock_setting=_hyst(0,'p. 11 eq. 4'),output_setting=divider(1.242,'p. 11 eq. 1',3.3,20),current_limit_setting=_adj('p. 17 eq. 16')))
F['lm3489'] = _lm348('LM3489','LM3489MMX/NOPB','ISENSE GND EN FB ADJ PGND PGATE VIN','VIN\ntj_max_C|4|-40//125|1|recommended operating conditions; 150 for the Q1 version\n'+theta(5,'163.7 56.6 83.3 5.4 82 -')+'''
quiescent_uA|5|/280/400|1|FB 1.5 V, not switching
shutdown_uA|5|/7/15|1|EN at 0 V
reference_V|5|1.214/1.239/1.264|1|TJ -40 to 125 C
hysteresis_mV|5|/10/20|1|comparator
limit_set_current_uA|5|3/5.5/7|1|ADJ
on_time_min_ns|5|/100/|1|normal operation, 1000 pF at PGATE
gate_source_A|5|/0.44/|1|VIN 7 V, PGATE 3.5 V
gate_sink_A|5|/0.1/|1|VIN 7 V, PGATE 3.5 V''','1.239 V reference, enable pin',dict(clock_setting=_hyst(0,'p. 10 eq. 4'),output_setting=divider(1.239,'p. 10 eq. 1',3.3,20),current_limit_setting=_adj('p. 17 eq. 14')))
F['lm5085'] = fam(family='LM5085',
 parts={'LM5085MMX/NOPB':dict(pkg='DGK',pins='ADJ RT FB GND ISEN PGATE VCC VIN',rows=theta(4,'153 52.5 71.9 4.6 70.8 -')),
  'LM5085MYX/NOPB':dict(pkg='DGN',pins='ADJ RT FB GND ISEN PGATE VCC VIN EP',rows=theta(4,'54.1 49.1 26.7 1.3 26.5 3.6')),
  'LM5085SDX/NOPB':dict(pkg='NGQ',pins='ADJ RT FB GND ISEN PGATE VCC VIN EP',rows=theta(4,'44.8 39.4 11.6 0.3 11.6 5.0'))},
 summary='4.5-75 V input step-down controller for one external P-channel transistor and a diode, constant on-time set by a resistor, to 1 MHz, 1.25 V reference, current limit on the on-resistance or a sense resistor',
 rows='''vin_V|4|4.5//75|1|recommended operating conditions
vin_abs_max_V|3|-0.3//76|1|VIN
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|4|/1.3/1.8|1000|FB 1.4 V, not switching
shutdown_uA|4|/200/345|1|RT at 0 V
uvlo_rising_V|4|/3.8/|1|VCC (below VIN) increasing
limit_set_current_uA|5|32/40/48|1|ADJ
on_time_ns|5|276/360/435|1|VIN 48 V, RT 100 kohm
on_time_min_ns|5|55/140/235|1|in current limit, VIN 48 V, 25 mV overdrive
reference_V|5|1.225/1.25/1.275|1|
gate_source_A|5|/1.75/|1|VIN 12 V
gate_sink_A|5|/1.5/|1|VIN 12 V
tsd_C|5|/170/|1|''',
 equations=dict(clock_setting=dict(expr='t_ON = 1.45e-7*(R_T + 1.4)/(V_IN - 1.56 V + R_T/3167) + 50 ns (R_T in kohm, from VIN to RT), f = V_OUT/(V_IN*t_ON)',src='ds',loc='p. 11 eq. 3 and 4',set_by='resistor',check='R_T 100 kohm, 48 V: 366 ns (computed; 360 ns typ in the table)'),
  output_setting=divider(1.25,'p. 11 eq. 2',5,3.4,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr='I_CL = 40 uA*R_ADJ/R_DS(on), or R_SEN in place of R_DS(on); R_ADJ from ADJ to VIN',src='ds',loc='p. 12 eq. 8 and 9',check='2.0 kohm, 10 mohm: 8 A (computed)')),
 gaps=[_fet,('vout_V','no range in the tables of the sheet'),*nocot('1 MHz')])
F['lm3150'] = fam(family='LM3150',
 parts={'LM3150MHX/NOPB':dict(pkg='PWP14A',pins='VCC VIN EN FB SGND SS RON ILIM SGND SW HG BST LG PGND EP',rows='')},
 summary='6-42 V input synchronous step-down controller for external N-channel transistors, constant on-time set by a resistor with emulated ripple, to 1 MHz, 0.6 V reference, low-side on-resistance current limit',
 rows='''vin_V|4|6//42|1|recommended operating ratings
vin_abs_max_V|4|-0.3//47|1|VIN, RON
tj_max_C|4|-40//125|1|recommended operating ratings
'''+theta(4,'42.5 28.7 24.2 0.9 23.9 4.4')+'''
quiescent_uA|5|/3.5/5|1000|FB 1 V, not switching
shutdown_uA|5|/32/55|1|EN at 0 V
uvlo_rising_V|5|4.75/5.1/5.40|1|VCC rising
soft_start_current_uA|5|5.9/7.7/9.5|1|SS
limit_set_current_uA|5|75/85/95|1|ILIM
on_time_min_ns|5|/200/|1|
off_time_min_ns|5|/370/525|1|
reference_V|5|0.588/0.600/0.612|1|TJ -40 to 125 C
tsd_C|6|/165/|1|''',
 equations=dict(clock_setting=dict(expr='R_ON = (V_OUT*V_IN - V_OUT)/(V_IN*K*f_S) + R_OND, R_OND = -(V_IN - 1)*(16.5*V_IN + 100) - 1000 (ohm, V, Hz), K = 100 pC, from VIN to RON. For V_IN far above 1 V the sheet also gives R_ON = V_OUT/(K*f_S) for an ideal system (p. 9 eq. 1 and 2), t_ON = K*R_ON/V_IN',src='ds',loc='p. 16 eq. 26 and 27',set_by='resistor',check='V_IN 12 V, V_OUT 3.3 V, 500 kHz: R_OND -4.3 kohm, R_ON 56.2 kohm (p. 16 eq. 29 and 31)'),
  output_setting=divider(.6,'p. 10 eq. 5',3.3,4.99,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr='R_LIM = I_CL*R_DS(on)max/85 uA, I_CL the output current limit less half the ripple; R_LIM from ILIM to SW',src='ds',loc='p. 11 eq. 6 and 7',check='12 A, 12 mohm: 1.69 kohm (computed)')),
 gaps=[_fet,_novout,*nocot('1 MHz')])
F['bq24725a'] = fam(family='bq24725A',cls='charger',
 parts={'BQ24725ARGRR':dict(pkg='RGR',pins='ACN ACP CMSRC ACDRV ACOK ACDET IOUT SDA SCL ILIM BATDRV SRN SRP GND LODRV REGN BTST HIDRV PHASE VCC EP',rows='')},
 summary='4.5-24 V input step-down battery charge controller for one to four lithium cells, set over SMBus, 750 kHz, external N-channel transistors and charge pumps for an N-channel power path selector',
 rows='''vin_V|6|4.5//24|1|VCC operating range
vin_abs_max_V|4|-0.3//30|1|VCC
sw_abs_max_V|4|-2//30|1|PHASE; -4 V at 2 % duty cycle
vreg_V|6|1.024//19.2|1|register range
charge_sense_mV|6|0//81.28|1|SRP to SRN
input_sense_mV|6|0//80.64|1|ACP to ACN
sense_gain_V_V|6|/20/|1|IOUT pin over the sense voltage
uvlo_rising_V|7|3.5/3.75/4|1|VCC rising
battery_leakage_uA|7|//5|1|VBAT 16.8 V, no adapter, battery switch off, TJ 0 to 85 C
quiescent_uA|7|/1.5/3|1000|into VCC, ACP and ACN, charge enabled, not switching, TJ 0 to 85 C
standby_uA|7|/0.65/0.8|1000|into VCC, ACP and ACN, charge disabled, TJ 0 to 85 C
acok_V|7|2.376/2.4/2.424|1|ACDET rising
vin_ovp_pin_V|7|3.05/3.15/3.25|1|ACDET rising
clock_kHz|8|600/750/900|1|default; 885 or 615 typ by ChargeOption bits 10 and 9
vprecharge_V|8|2.4/2.5/2.6|1|SRN falling; below it the charge current is held at 0.5 A with 10 mohm
tsd_C|8|/155/|1|20 C hysteresis
drv_high_pull_up_ohm|9|/6/10|1|HIDRV
drv_high_pull_down_ohm|9|/0.65/1.3|1|HIDRV
drv_low_pull_up_ohm|9|/7.5/12|1|LODRV
drv_low_pull_down_ohm|9|/0.9/1.4|1|LODRV
dead_time_ns|9|/20/|1|both edges
tj_max_C|5|0//125|1|recommended operating conditions
'''+theta(5,'46.8 56.9 46.6 0.6 15.3 4.4'),
 literal=dict(clock_range_kHz=dict(min=465,max=1100,cond='615 typ to 885 typ over the register settings, with tolerance',src='ds',loc='p. 8 and p. 9 PWM oscillator',method='text')),
 equations=dict(clock_setting=dict(expr='Register: 750 kHz default, 885 kHz with ChargeOption bits [10:9] = 11, 615 kHz with 01',set_by='register',src='ds',loc='p. 8 and p. 9 PWM oscillator',check='default: 600 to 900 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 128 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 23 charge current register','register 1000h: 4096 mA at 10 mohm')),
 gaps=[('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','no ratio: below the battery threshold the current is held at 0.5 A with 10 mohm'),('iterm_ratio','no termination in the chip: the host stops the charge'),
  ('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),*BY_DIVIDER[2:]])
PACKAGE['RSNB'] = ('RSN0032B','WQFN-32 (RSN0032B)',[4,4,.8],quad(32,3.85,.4,.55,.2,2.8),'0.55 0.2 0.4 3.85 2.8')
F['bq25713'] = fam(family='BQ25713',cls='charger',
 parts={'BQ25713RSNR':dict(pkg='RSNB',pins='VBUS ACN ACP CHRG_OK OTG/VAP ILIM_HIZ VDDA IADPT IBAT PSYS PROCHOT SDA SCL CMPIN CMPOUT COMP1 COMP2 CELL_BATPRESZ SRN SRP BATDRV VSYS SW2 HIDRV2 BTST2 LODRV2 PGND REGN LODRV1 BTST1 HIDRV1 SW1 EP',rows='')},
 summary='3.5-24 V input buck-boost battery charge controller for one to four lithium cells, set over I2C, narrow voltage DC power path, four external N-channel transistors, 800 kHz or 1.2 MHz, output of 3 to 20.8 V back to the input',
 rows='''vin_V|10|3.5//26|1|input operating range, table; recommended up to 24 V
vin_abs_max_V|9|-0.3//30|1|VBUS
sw_abs_max_V|9|-2//30|1|SW1, SW2; -4 V for 25 ns
vreg_V|11|1.024//19.2|1|register range
vsys_min_V|10|1.024//19.2|1|register range
charge_sense_mV|11|0//81.28|1|SRP to SRN
input_sense_mV|12|0.5//64|1|ACP to ACN
iprecharge_A|11|/384/|0.001|clamp of the precharge current, 10 mohm sense resistor, two to four cells
sense_gain_input_V_V|13|/20/|1|IADPT pin, one of two settings
regn_V|12|5.7/6/6.3|1|VBUS 10 V
uvlo_rising_V|14|2.30/2.55/2.80|1|VBUS rising
start_vbus_V|14|3.2/3.5/3.9|1|VBUS rising, converter enable
vprecharge_V|15|/3/|1|precharge to fast charge, one cell
vin_ovp_V|15|25/26/27|1|VBUS rising
battery_standby_uA|13|/22/45|1|VBAT 18 V, low power mode
tsd_C|16|/155/|1|20 C hysteresis
clock_kHz|17|1020/1200/1380|1|REG0x01[1] = 0; 800 typ with it at 1
drv_high_pull_up_ohm|17|/6/|1|HIDRV1 and HIDRV2
drv_high_pull_down_ohm|17|/1.3/2.2|1|HIDRV1; HIDRV2 1.5 typ, 2.4 max
drv_low_pull_up_ohm|17|/6/|1|LODRV1; LODRV2 7.6 typ
drv_low_pull_down_ohm|17|/1.7/2.6|1|LODRV1; LODRV2 2.9 typ, 4.6 max
tj_max_C|9|-20//125|1|recommended operating conditions
'''+theta(10,'37.2 26.1 7.8 0.3 7.8 2.3'),
 literal=dict(clock_range_kHz=dict(min=680,max=1380,cond='800 typ and 1200 typ, the two register settings, with tolerance',src='ds',loc='p. 17 PWM switching frequency',method='text')),
 equations=dict(clock_setting=dict(expr='Register: 1.2 MHz with REG0x01[1] = 0, 800 kHz with 1',set_by='register',src='ds',loc='p. 17 PWM switching frequency',check='two settings: 680 to 920 and 1020 to 1380 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 64 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 56 charge current register, p. 11 charge current regulation','register 1000h, 64 steps: 4096 mA at 10 mohm')),
 gaps=[('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','no ratio: a clamp, see iprecharge_A'),('iterm_ratio','no termination in the chip: the host stops the charge'),
  ('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),
  ('quiescent_uA','the sheet gives input currents only while switching, for a given gate charge'),('battery_leakage_uA','see battery_standby_uA'),*BY_DIVIDER[2:]])
F['bq24296'] = fam(family='bq24296 and bq24297',cls='charger',
 parts={f'BQ2429{v}RGER':dict(pkg='RGEH',m=m,pins=f'VBUS {a} STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows='')
  for v,m,a in (('6','input source selection by a pin','PSEL PG'),('7','USB input detection','D+ D-'))},
 summary='3.9-6.2 V input, 3 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 5 V boost up to 1.5 A out of the battery, {m}, set over I2C',
 rows='''vin_V|8|3.9//6.2|1|recommended operating conditions
vin_abs_max_V|8|-2//15|1|VBUS, converter not switching
sw_abs_max_V|8|-2//7|1|SW; 8 V peak for 20 ns
uvlo_rising_V|9|3.6//|1|VBUS rising, for active I2C, no battery
iin_max_A|8|//3|1|recommended operating conditions
isys_max_A|8|//3.5|1|SYS, recommended operating conditions
vreg_V|38|3.504//4.400|1|register range; accuracy 0.5 % at 4.112 and 4.208 V|text
icharge_max_A|8|//3|1|recommended operating conditions; register range 512 to 3008 mA
iprecharge_A|37|128//2048|0.001|register range|text
iterm_A|37|128//2048|0.001|register range|text
vprecharge_V|10|2.8/3.0/3.1|1|precharge to fast charge, REG04[1] = 1
recharge_drop_V|10|/100/|0.001|below the regulated voltage, REG04[0] = 0
quiescent_uA|9|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|9|/5/|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|9|/32/55|1|no VBUS or high-impedance mode, battery switch on, -40 to 85 C
rds_on_in_mohm|9|/28/41|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|9|/39/58|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|10|/61/90|1|SW to PGND, TJ -40 to 125 C
rds_on_bat_mohm|10|/24/35|1|SYS to BAT, TJ -40 to 125 C
ilim_gain_V|10|395/435/475|1|input current limit times RILIM, 1.5 A
clock_kHz|12|1300/1500/1700|1|
vin_ovp_V|9|6.2/6.4/6.6|1|VBUS rising
tj_reg_C|11|/120/|1|REG06[1:0] = 11, junction temperature regulation
tsd_C|11|/160/|1|30 C hysteresis
tj_max_C|10|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(9,'32.2 29.8 9.1 0.3 9.1 2.2'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 12 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2], up to 3008 mA (I2C register); input current limit 435 V/R_ILIM at most','p. 37 charge current control register, p. 10 K_ILIM','n = 24 (default 011000): 2048 mA')),
 gaps=[*BY_REGISTER,('current_limit_A','no limit of the high-side switch is printed for the charge direction')])
_K2530 = [('iprecharge_ratio','see iprecharge_A: about a tenth of the charge current, but held at 63 mA with RICHG above 65 kohm typ'),('iterm_ratio','see iterm_A: 10 % of the charge current, held at 63 mA with RICHG above 65 kohm typ'),
 ('quiescent_uA','the sheet gives input currents only with the charger disabled, see shutdown_uA'),BY_REGISTER[3],BY_REGISTER[4]]
_r2530 = lambda p:f'''vin_abs_max_V|{p[0]}|-2//28|1|VBUS, converter not switching
sw_abs_max_V|{p[0]}|-2//20|1|SW
iprecharge_A|{p[2]}|50/100/150|0.001|charge current 1.0 A, RICHG 40.2 kohm
iterm_A|{p[2]}|70/100/130|0.001|charge current 1.0 A, RICHG 40.2 kohm
prog_gain_V|{p[3]}|36000/40000/44000|1|charge current times RICHG, 1.72 A
battery_leakage_uA|{p[1]}|/0.17/1.0|1|BAT and SW 4.5 V, VBUS open, TJ -40 to 65 C
uvlo_rising_V|{p[1]}|3.0//3.80|1|VBUS power on reset
start_vbus_V|{p[1]}|3.8/3.90/4.00|1|VBUS rising, regulator turns on
switch_high_side_mohm|{p[4]}|/50/82|1|PMID to SW
switch_low_side_mohm|{p[4]}|/45/72|1|SW to GND
current_limit_A|{p[3]}|5.2/6.2/6.7|1|high-side switch|type:peak
clock_kHz|{p[3]}|1.02/1.20/1.38|1000|
tj_reg_C|{p[3]}|111/120/133|1|junction temperature regulation
tsd_C|{p[3]}|/150/|1|rising; 125 falling
tj_max_C|{p[3]}|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''
_e2530 = lambda a,b,c:dict(clock_setting=fixed('Fixed internal oscillator, 1.2 MHz typ; no setting pin',a),charge_current=noset('I_CHG = K_ICHG/R_ICHG, K_ICHG = 40000 A*ohm typ',b,c))
F['bq25306'] = fam(family='BQ25306',cls='charger',
 parts={'BQ25306RTER':dict(pkg='RTE',pins='VBUS REGN STAT ICHG POL EN TS FB_GND FB BAT GND GND SW SW BTST PMID EP',rows='')},
 summary='4.1-17 V input, 3 A standalone switching charger for one or two lithium cells, 1.2 MHz, integrated switches, charge current by a resistor, charge voltage 3.4 to 9 V by a divider',
 rows='''vin_V|7|4.1//17|1|recommended operating conditions
icharge_max_A|7|//3|1|output current at SW, recommended operating conditions
vreg_V|9|3.400//9.000|1|by the divider at FB
reference_V|9|1094/1100/1104.5|0.001|FB in voltage regulation, TJ -40 to 85 C
vprecharge_ratio|9|68/70/72|0.01|FB over its regulated value, precharge to fast charge
recharge_ratio|9|95.2/96.4/97.6|0.01|FB over its regulated value, falling
shutdown_uA|8|/3.5/4.25|1|into VBUS at 5 V, charger disabled, VBAT 4 V, TJ -40 to 85 C
vin_ovp_V|8|17.00/17.40/17.80|1|VBUS rising
rds_on_in_mohm|9|/40/65|1|reverse blocking switch, VBUS to PMID
'''+_r2530((7,8,9,10,9))+theta(8,'45.8 48.5 19.0 1.3 19 7.9','JEDEC board'),
 equations=dict(_e2530('p. 10 PWM switching frequency','p. 21 equation, p. 10 K_ICHG','R_ICHG 23.2 kohm: 1.72 A'),
  output_setting=noset('V_BATREG = 1.1 V*(1 + R1/R2), R1 from the battery to FB, R2 from FB to FB_GND','p. 5 pin functions, FB','R1/R2 = 6.636: 8.4 V (computed)')),
 gaps=[('vprecharge_V','printed as a part of the regulated voltage, see vprecharge_ratio'),('recharge_drop_V','printed as a part of the regulated voltage, see recharge_ratio'),*_K2530])
F['bq25302'] = fam(family='BQ25302',cls='charger',
 parts={'BQ25302RTER':dict(pkg='RTE',pins='VBUS REGN STAT ICHG POL EN TS NC VSET BAT GND GND SW SW BTST PMID EP',rows='')},
 summary='4.1-6.2 V input, 2 A standalone switching charger for one lithium cell, 1.2 MHz, integrated switches, charge current by a resistor, charge voltage 4.1, 4.2, 4.35 or 4.4 V by a pin',
 rows='''vin_V|6|4.1//6.2|1|recommended operating conditions
icharge_max_A|6|//2|1|output current at SW, recommended operating conditions
vreg_V|8|4.178/4.200/4.218|1|VSET at ground, TJ -40 to 85 C; 4.100 open, 4.350 with 51 kohm, 4.400 with 10 kohm
vprecharge_V|8|2.90/3.00/3.10|1|precharge to fast charge
recharge_drop_V|8|110/160/216|0.001|below the regulated voltage
shutdown_uA|7|//4.1|1|into VBUS at 5 V, charger disabled, VBAT 4 V, TJ -40 to 85 C
vin_ovp_V|7|6.20/6.40/6.60|1|VBUS rising
rds_on_in_mohm|7|/40/65|1|reverse blocking switch, VBUS to PMID
'''+_r2530((6,7,8,9,8))+theta(7,'45.8 48.5 19.0 1.3 19.0 7.9','JEDEC board'),
 equations=_e2530('p. 9 PWM switching frequency','p. 21 equation, p. 9 K_ICHG','R_ICHG 23.2 kohm: 1.72 A'),
 gaps=_K2530)
F['bq25887'] = fam(family='BQ25887',cls='charger',
 parts={'BQ25887RGER':dict(pkg='RGEH',pins='PG STAT CD SDA SCL INT TS ILIM MID CBSET REGN BTST BAT BAT SNS SNS SW SW GND GND PMID PMID VBUS PSEL EP',rows='')},
 summary='3.9-6.2 V input, 2 A step-up switching charger for two lithium cells in series, 1.5 MHz, integrated switches, cell balancing, set over I2C',
 rows='''vin_V|6|3.9//6.2|1|recommended operating conditions
vin_abs_max_V|6|-0.3//20|1|VBUS, converter not switching
sw_abs_max_V|6|-0.3//13|1|SW
iin_max_A|6|//3.3|1|average, recommended operating conditions
vreg_V|7|3.4//4.6|1|register range for each of the two cells, in 5 mV steps; 4.20 default
vreg_cell_4V2_V|7|4.179/4.2/4.221|1|each cell, set to 4.20 V, TJ 0 to 85 C
icharge_max_A|6|//2.2|1|average, recommended operating conditions; register range 100 to 2200 mA
iprecharge_A|7|50//800|0.001|register range
iterm_A|8|50//800|0.001|register range
vprecharge_V|8|2.85/3/3.15|1|each cell, precharge to fast charge, 3.0 V setting
recharge_drop_V|8|/100/|0.001|each cell, below the regulated voltage, register at 01
uvlo_rising_V|7|/3.3/3.68|1|VBUS rising, for active I2C, no battery
quiescent_uA|7|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|7|/12/20|1|VBAT 9 V, no VBUS, ADC disabled, TJ below 85 C
shutdown_uA|7|/30/48|1|into VBUS at 5 V, high-impedance mode, no battery, below 85 C
rds_on_in_mohm|8|/33/51|1|blocking switch, VBUS to PMID, TJ -40 to 125 C
switch_high_side_mohm|8|/32/47|1|SW to SNS, TJ -40 to 125 C
switch_low_side_mohm|8|/42/63|1|SW to GND, TJ -40 to 125 C
ilim_gain_V|8|/1110/|1|input current limit times RILIM
clock_kHz|9|1.35/1.5/1.65|1000|
vin_ovp_V|7|6.2//6.6|1|VBUS rising
tj_reg_C|9|/120/|1|junction temperature regulation, 120 C setting
tsd_C|9|/150/|1|rising; 120 falling
tj_max_C|7|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(7,'32.4 26.7 10.7 0.4 10.6 3.7','JEDEC board'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 9 PWM switching frequency'),
  charge_current=noset('Charge current register in 50 mA steps from 100 to 2200 mA; input current limit 1110 V/R_ILIM at most','p. 7 ICHG_RANGE and ICHG_STEP, p. 8 K_ILIM','R_ILIM 740 ohm: 1.5 A (computed)')),
 gaps=[*BY_REGISTER,('current_limit_A','no peak limit of the converter switches is printed')])
RHLB = [['1',-.75,-2.15,.24,.6],*column(2,-1.65,.5,8,.6,.24),['10',-.75,2.15,.24,.6],['11',.75,2.15,.24,.6],*column(12,1.65,.5,8,.6,.24,up=True),['20',.75,-2.15,.24,.6],['21',0,0,2.05,3.05]]
PACKAGE['RHLB'] = ('RHL0020A','VQFN-20 (RHL0020A)',[4.5,3.5,1],RHLB,'0.6 0.24 3.3 0.5 4.3 1.5 2.05 3.05')
_i241 = dict(expr='I_CHARGE = 1000 V/A*1.0 V/(R_ISET1*R_SNS); precharge and termination 1000 V/A*0.1 V/(R_ISET2*R_SNS)',src='ds',loc='p. 26 equations of the design example, p. 8 K(ISET1), K(ISET2)',check='R_SNS 0.1 ohm, R_ISET1 7.5 kohm: 1.33 A; R_ISET2 7.5 kohm: 133 mA (computed)')
F['bq24103a'] = fam(family='bq24100, bq24103A, bq24105',cls='charger',
 parts={f'BQ24{n}RHLR':dict(pkg='RHLB',m=m,pins=f'OUT STAT1 IN IN PG VCC TTC ISET1 ISET2 VSS VTSB TS {x} BAT SNS CE PGND PGND {y} OUT EP',rows=r,equations=e)
  for n,m,x,y,r,e in (('100','one lithium cell, 4.2 V','NC','STAT2','vreg_V|7|/4.2/|1|accuracy 1 %; 0.5 % at 25 C',{}),
   ('103A','one or two lithium cells by a pin, 4.2 or 8.4 V','CELLS','NC','vreg_V|7|/4.2/|1|CELLS low; accuracy 1 %; 0.5 % at 25 C\nvreg_2_cells_V|7|/8.4/|1|CELLS high',{}),
   ('105','2.1 to 15.5 V by a divider','FB','STAT2','reference_V|7|/2.1/|1|FB in voltage regulation; accuracy 1 %, 0.5 % at 25 C\nvreg_V|4|2.1//15.5|1|by the divider at FB|text',
    dict(output_setting=noset('V_BAT = 2.1 V*(1 + R_top/R_bottom), R_top from the battery to FB, R_bottom from FB to ground','p. 7 feedback regulation voltage','ratio 3: 8.4 V (computed)'))))},
 summary='4.35-16 V input, 2 A standalone synchronous switching charger for {m}, 1.1 MHz, integrated switches, charge current by a sense resistor and a resistor',
 rows='''vin_V|7|4.35//16|1|IN and VCC, recommended operating conditions
vin_abs_max_V|6|//20|1|IN, VCC
sw_abs_max_V|6|-0.7//20|1|OUT
icharge_max_A|7|//2000|0.001|output current range of the converter
kiset1_V_A|8|/1000/|1|RISET1 current gain: 1 V over (RISET1 times the sense resistor) times this is the charge current
vprecharge_ratio|8|68/71.4/75|0.01|battery over its regulated voltage, precharge to fast charge
recharge_drop_V|8|75/100/125|0.001|each cell, below the regulated voltage
uvlo_rising_V|9|3.15/3.30/3.50|1|VCC rising
quiescent_uA|7|//5|1000|into VCC, not switching
standby_uA|7|//315|1|into VCC, CE high
battery_leakage_uA|7|//3.5|1|battery 4.2 V, sleep or not in charge, TJ 0 to 65 C
switch_high_side_mohm|9|//400|1|VCC 7 to 16 V; 500 from 4.5 to 7 V
switch_low_side_mohm|9|//130|1|VCC 7 to 16 V; 150 from 4.5 to 7 V
current_limit_A|9|2.6/3.6/4.5|1|cycle by cycle|type:peak
clock_kHz|9|/1.1/|1000|accuracy 9 %
tj_max_C|7|-40//125|1|recommended operating conditions
'''+theta(7,'39.2 39.3 15.8 0.6 15.8 3.6'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.1 MHz typ, 9 % accuracy; no setting pin','p. 9 PWM'),charge_current=_i241),
 gaps=[('prog_gain_V','two resistors set the charge current, see kiset1_V_A and the equation'),('iprecharge_ratio','set by its own resistor at ISET2, see the equation'),('iterm_ratio','set by its own resistor at ISET2, see the equation'),
  ('vprecharge_V','printed as a part of the regulated voltage, see vprecharge_ratio'),('tj_reg_C','the sheet has no regulation of the junction temperature, only a shutdown'),BY_REGISTER[3],('icharge_vs_tj','the sheet has no regulation of the junction temperature')])
_p2425 = lambda a,b,c,d,e,f:f'CE {a} {b} AGND {c} {d} {e} {f} TS ISET BAT BAT SYS SYS PGND PGND SW SW IN PMID BOOT ILIM VDPM LDO EP'
F['bq24250'] = fam(family='bq24250 and bq24253',cls='charger',
 parts={'BQ24250RGER':dict(pkg='RGEH',m='set over I2C or standalone',pins=_p2425('EN1','EN2','SDA','SCL','STAT','INT'),rows=''),
  'BQ24253RGER':dict(pkg='RGEH',m='standalone, USB input detection',pins=_p2425('D+','D-','EN1','EN2','CHG','PG'),rows='')},
 summary='4.35-10.5 V input, 2 A switching charger for one lithium cell, 3 MHz, power path with integrated switches, charge current by a resistor, {m}',
 rows='''vin_V|9|4.35//10.5|1|operating range
vin_abs_max_V|9|-0.3//22|1|IN
sw_abs_max_V|9|-0.7//12|1|SW
vreg_V|11|/4.2/|1|standalone and default; accuracy 0.75 %, 0.5 % at 25 C
icharge_max_A|11|//2000|0.001|fast charge current range from 500 mA
prog_gain_V|11|232.5/250/267.5|1|charge current times RISET
iprecharge_ratio|11|8/10/12|0.01|of the fast charge current
iterm_ratio|11|/10/|0.01|of the fast charge current, standalone; 10 % tolerance
vprecharge_V|11|2.9/3/3.1|1|precharge to fast charge
recharge_drop_V|11|70/115/160|0.001|below the regulated voltage
uvlo_rising_V|12|3.15/3.35/3.5|1|VIN rising
quiescent_uA|10|//5|1000|into IN, charge disabled, converter switching; 13 mA with charge enabled
standby_uA|10|/170/225|1|into IN at 5.5 V, high-impedance mode, TJ 0 to 85 C
battery_leakage_uA|10|/16/22|1|battery 4.2 V, no input or high-impedance mode, TJ 0 to 85 C
rds_on_in_mohm|13|/60/100|1|blocking switch, IN to PMID
switch_high_side_mohm|13|/100/150|1|PMID to SW
switch_low_side_mohm|13|/110/165|1|SW to PGND
rds_on_bat_mohm|10|/30/40|1|BAT to SYS, 4.2 V
ilim_gain_V|12|240/270/300|1|input current limit times RILIM
current_limit_A|13|2.6/3.2/3.8|1|cycle by cycle, SYS shorted|type:peak
clock_kHz|13|2.7/3/3.3|1000|
tj_reg_C|13|/125/|1|the charge current starts to fall
tsd_C|13|/150/|1|10 C hysteresis
tj_max_C|9|0//125|1|recommended operating conditions
'''+theta(10,'32.9 32.8 10.6 0.3 10.7 2.3'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 3 MHz typ; no setting pin','p. 13 oscillator frequency'),
  charge_current=noset('I_CHG = K_ISET/R_ISET, K_ISET = 250 A*ohm typ','p. 11 K_ISET','R_ISET 250 ohm: 1 A (computed)')),
 gaps=BY_REGISTER[3:])
F['bq24080'] = fam(family='bq24080 and bq24081',cls='charger',linear=True,
 parts={'BQ24080DRCR':dict(pkg='DRC',m='power good output and enable input',pins='IN GND STAT1 STAT2 VSS ISET GND PG CE OUT EP',rows=''),
  'BQ24081DRCR':dict(pkg='DRC',m='thermistor input and timer enable input',pins='IN GND STAT1 STAT2 VSS ISET GND TE TS OUT EP',rows='')},
 summary='1 A linear charger for one lithium cell, 4.2 V, 4.5-6.5 V input, charge current by a resistor, {m}',
 rows='''vin_V|4|4.5//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN
vreg_V|5|/4.2/|1|accuracy 1 %, 0.35 % at 25 C
icharge_max_A|5|//1000|0.001|output current range
iset_V|5|2.463/2.5/2.538|1|ISET pin at the programmed charge current
kiset_A_A|5|307/322/337|1|charge current over the ISET current, 50 mA to 1 A
vprecharge_V|5|2.8/3/3.2|1|precharge to fast charge
uvlo_falling_V|6|2.4/2.5/2.6|1|VCC falling
quiescent_uA|5|/1.2/2|1000|into VCC
standby_uA|5|//150|1|bq24080 with CE high, TJ 0 to 85 C
battery_leakage_uA|5|/2/5|1|sleep, VCC below the battery
rds_on_mohm|5|/350/500|1|dropout of 350 mV typ, 500 max at 1 A
tsd_C|6|/165/|1|TJ rising
tj_max_C|4|0//125|1|recommended operating conditions
'''+theta(4,'49.4 69.8 23.9 2.1 24.1 6.1'),
 literal=dict(prog_gain_V=dict(min=756.1,typ=805,max=855.3,cond='V(SET) times K(SET): charge current times RSET',src='ds',loc='p. 5 current regulation, p. 11 eq. 2',method='computed'),
  iprecharge_ratio=dict(typ=.102,cond='V(PRECHG) 255 mV over V(SET) 2.5 V',src='ds',loc='p. 5 precharge, p. 11 eq. 1',method='computed'),
  iterm_ratio=dict(typ=.1,cond='V(TERM) 250 mV over V(SET) 2.5 V',src='ds',loc='p. 5 termination detection, p. 11 eq. 4',method='computed'),
  recharge_drop_V=dict(min=.085,typ=.1,max=.115,cond='below the regulated voltage',src='ds',loc='p. 6 battery recharge threshold',method='text')),
 equations=dict(clock_setting=NO_CLOCK,charge_current=noset('I_CHG = K(SET)*V(SET)/R_SET, 322*2.5 V typ','p. 11 eq. 2','R_SET 805 ohm: 1 A (computed)')),
 gaps=[('uvlo_rising_V','the sheet gives the falling threshold only, see uvlo_falling_V'),('tj_reg_C','the sheet has no regulation of the junction temperature, only a shutdown'),('icharge_vs_tj','the sheet has no regulation of the junction temperature')])
F['bq25172'] = fam(family='BQ25172',cls='charger',linear=True,
 parts={'BQ25172DSGR':dict(pkg='DSG',pins='IN ISET TS GND STAT TMR VSET OUT EP',rows='')},
 summary='800 mA linear charger for one to six NiMH cells, 3-18 V input, 30 V input rating, timed charge with intermittent top-up, charge current, cell count and time by resistors',
 rows='''vin_V|4|3.0//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|IN
icharge_max_A|4|//0.8|1|recommended operating conditions
prog_gain_V|6|270/300/330|1|charge current times RISET, 10 to 800 mA
rprog_kohm|4|0.375//30|1|RISET
uvlo_rising_V|6|3.05/3.09/3.15|1|VIN rising, start of charge; 2.95 typ falling
recharge_cell_V|7|1.305/1.330/1.355|1|each cell, falling, two cells set
vout_ovp_cell_V|7|1.65/1.70/1.75|1|each cell, rising, normal temperature
quiescent_uA|6|/0.45/0.6|1000|VIN 5 V, OUT 3.8 V, charge enabled, no charge current
standby_uA|6|/190/|1|VIN 5 V, charge terminated
battery_leakage_uA|6|/0.350/0.8|1|OUT 4.2 V, no input, charge disabled, TJ below 105 C
rds_on_mohm|7|/845/1450|1|400 mA, TJ -40 to 125 C
current_limit_A|7|0.9/1/1.1|1|output
vin_ovp_V|6|18.1/18.4/18.7|1|VIN rising
tj_reg_C|7|/125/|1|the charge current falls to hold this junction temperature
tsd_C|7|/150/|1|rising; 135 falling
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'75.2 93.4 41.8 3.8 41.7 17.0','JEDEC board'),
 equations=dict(clock_setting=NO_CLOCK,charge_current=noset('I_CHG = K_ISET/R_ISET, K_ISET = 300 A*ohm typ','p. 6 K_ISET','R_ISET 375 ohm: 800 mA, as printed')),
 gaps=[('vreg_V','NiMH charge: constant current for a set time, no regulated voltage; see vout_ovp_cell_V'),('vprecharge_V','no precharge phase in the sheet'),('iprecharge_ratio','no precharge phase in the sheet'),
  ('iterm_ratio','the charge ends by the timer, not by a current'),('recharge_drop_V','an absolute threshold for each cell, see recharge_cell_V'),BY_REGISTER[4]])
_dqp = lambda p:dict(pkg=None,pkgname='LSON-CLIP-22 (DQP), 6 x 5 mm, thermal pad',body=[6,5,1.5],lands=dual(22,4.95,.5,.85,.28,pad=(3.24,5.48)),landsloc=f'p. {p}, DQP drawings (images, read by eye): 0.85 x 0.28 mm lands, 0.5 mm pitch, 5.8 mm over the ends, pad 3.24 x 5.48 mm')
_rf533 = lambda loc,p650:dict(expr=f'One resistor at RF, eight steps: 0 ohm to GND 250 kHz, 187 kohm to GND 300, 619 kohm to GND 400, open 500, 866 kohm to VREG {p650}, 309 kohm to VREG 750, 124 kohm to VREG 850, 0 ohm to VREG 970 kHz',src='ds',loc=loc,set_by='resistor',method='table',check='open: 500 kHz typ, 450 to 550')
_r12rip = lambda loc:dict(expr='R1 = (V_OUT - ripple/2 - 0.6 V)/0.6 V*R2, ripple the output ripple I_ripple*ESR; R1 from the output to VFB, R2 to ground',src='ds',loc=loc,check='V_OUT 1.2 V, no ripple, R2 10 kohm: 10 kohm (computed)')
_r533 = '''vdd_V|{a}|4.5//25|1|VDD, supply of the control circuit
vin_abs_max_V|{b}|-0.3//{v}|1|VIN
vout_V|1|0.6//5.5|1|output voltage range|text
reference_V|{c}|0.594/0.6/0.606|1|TA -40 to 85 C
quiescent_uA|{c}|/420/590|1|into VDD, not switching, 25 C
clock_kHz|{d}|450/500/550|1|RF open, 25 C
on_time_min_ns|{c}|/35/|1|VIN 17 V, VOUT 0.6 V
off_time_min_ns|{c}|150/260/400|1|25 C
uvlo_rising_V|{d}|4.00/4.20/4.33|1|VREG
tsd_C|{t}|/145/|1|
'''
F['tps53319'] = fam(family='TPS53318 and TPS53319',pad='GND',
 parts={f'TPS5331{n}DQPR':dict(_dqp('38 and 40'),m=m,pins='VFB EN PGOOD VBST ROVP LL LL LL LL LL LL VIN VIN VIN VIN VIN VIN VREG VDD MODE TRIP RF EP',rows=f'iout_max_A|3|//{i}|1|device comparison table|text') for n,m,i in ((8,'8 A',8),(9,'14 A',14))},
 summary='1.5-22 V power input, {m} synchronous step-down converter with integrated switches, 4.5-25 V control supply, D-CAP adaptive on-time, eight steps from 250 to 970 kHz by a resistor, 0.6 V reference, current limit by a resistor, 0.7 to 5.6 ms soft start and pulse skipping by a resistor, power good',
 rows=_r533.format(a=7,b=6,c=7,d=8,t=9,v=30)+'''vin_V|7|1.5//22|1|VIN, power conversion input
shutdown_uA|7|//122|1|EN at 0 V, 25 C
tj_max_C|6|-40//125|1|recommended operating conditions
current_limit_A|8|4.4/5.4/6.3|1|TRIP resistor 66.5 kohm|type:valley (low side)
limit_set_current_uA|8|/10/|1|TRIP source, 25 C; 3000 ppm/K
'''+theta(7,'27.2 17.1 5.9 0.8 5.8 1.2'),
 literal=span(200,1070,'the lowest and the highest of the eight steps, with tolerance','p. 8 switching frequency'),
 equations=dict(clock_setting=_rf533('p. 8 switching frequency',600),output_setting=_r12rip('p. 26 eq. 17'),
  current_limit_setting=dict(expr='R_TRIP = (I_OCP - half the ripple current)*12.3 kohm/A, I_OCP the load current at the limit',src='ds',loc='p. 26 eq. 18',check='valley 5.4 A: 66.4 kohm, the table prints 66.5')),gaps=[('switch_high_side_mohm','the sheet gives no on-resistance of the switches'),('switch_low_side_mohm','the sheet gives no on-resistance of the switches')])
F['tps53355'] = fam(family='TPS53355',pad='GND',
 parts={'TPS53355DQPR':dict(_dqp('40 to 42'),pins='VFB EN PGOOD VBST NC LL LL LL LL LL LL VIN VIN VIN VIN VIN VIN VREG VDD MODE TRIP RF EP',rows='')},
 summary='1.5-15 V power input, 30 A synchronous step-down converter with integrated 5/2 mohm switches, 4.5-25 V control supply, D-CAP adaptive on-time, eight steps from 250 to 970 kHz by a resistor, 0.6 V reference, current limit by a resistor, 0.7 to 5.6 ms soft start and pulse skipping by a resistor, power good',
 rows=_r533.format(a=6,b=5,c=6,d=7,t=7,v=25)+'''vin_V|6|1.5//15|1|VIN, power conversion input
iout_max_A|1|//30|1|title of the sheet|text
shutdown_uA|6|//10|1|EN at 0 V, 25 C
tj_max_C|5|-40//125|1|recommended operating conditions
switch_high_side_mohm|6|/5/|1|25 C
switch_low_side_mohm|6|/2/|1|25 C
limit_set_current_uA|7|9.4/10/10.6|1|TRIP source, 25 C; 4700 ppm/K
limit_threshold_mV|7|68.5/75.0/81.5|1|TRIP at 2.4 V
theta_ja_K_W|5|/27.2/|1|board not stated in the sheet
theta_jc_top_K_W|5|/17.1/|1|
theta_jb_K_W|6|/5.9/|1|
psi_jt_K_W|6|/0.8/|1|
psi_jb_K_W|6|/5.8/|1|
theta_jc_bot_K_W|6|/1.2/|1|''',
 literal=span(200,1070,'the lowest and the highest of the eight steps, with tolerance','p. 7 switching frequency'),
 equations=dict(clock_setting=_rf533('p. 7 switching frequency',650),output_setting=_r12rip('p. 29 eq. 20'),
  current_limit_setting=dict(expr='R_TRIP = (I_OCP - half the ripple current)*32*R_DS(on)/10 uA, with 1.5 mohm for about 30 A and 1.7 mohm for about 10 A; I_OCP the load current at the limit',src='ds',loc='p. 24 eq. 10',check='valley 30 A: 144 kohm (computed)')),
 gaps=[('current_limit_A','set by a resistor at TRIP, see equations.current_limit_setting; the table gives only the threshold voltage')])
PACKAGE['RVE'] = ('RVE0028A','VQFN-CLIP-28 (RVE0028A)',[4.5,3.5,1],
 [*column(1,-1.65,.4,9,.6,.2),*[[str(10+i),-.8+.4*i,2.15,.2,.6] for i in range(5)],*column(15,1.65,.4,9,.6,.2,up=True),*[[str(24+i),.8-.4*i,-2.15,.2,.6] for i in range(5)],['29',0,0,2.1,3.1]],'0.6 0.2 3.3 0.4 4.3 2.1 3.1')
F['tps53515'] = fam(family='TPS53515',pad='PGND',
 parts={'TPS53515RVER':dict(pkg='RVE',pins='RF PGOOD EN VBST NC SW SW SW SW PGND PGND PGND PGND PGND VIN VIN VIN NC VDD VREG MODE GND FB VO TRIP DNC GND1 GND2 EP',rows='')},
 summary='1.5-18 V power input, 12 A synchronous step-down converter with integrated 13.8/5.9 mohm switches, 4.5-25 V control supply, D-CAP3 adaptive on-time, eight steps from 250 kHz to 1 MHz by a divider, 0.6 V reference, current limit by a resistor, power good, 1 ms soft start',
 rows='''vin_V|5|1.5//18|1|VIN, recommended operating conditions
vdd_V|5|4.5//25|1|VDD, supply of the control circuit
vin_abs_max_V|5|-0.3//30|1|VIN
vout_V|1|0.6//5.5|1|output voltage range|text
iout_max_A|1|//12|1|title of the sheet|text
tj_max_C|5|-40//150|1|absolute maximum; the recommended table gives only an ambient range, -40 to 85 C
reference_V|7|597/600/603|0.001|25 C; -0.7 to 0.5 % for TJ -40 to 85 C
quiescent_uA|7|/1350/1850|1|into VDD, enabled, not switching, 25 C
standby_uA|7|/850/1150|1|into VDD, conversion off, 25 C
clock_kHz|7|/600/|1|divider ratio 0.297 at RF, VIN 12 V, VOUT 3.3 V
on_time_min_ns|7|/60/|1|25 C
off_time_min_ns|7|175/240/310|1|25 C
soft_start_ms|7|/1/|1|
switch_high_side_mohm|8|/13.8/15.5|1|25 C
switch_low_side_mohm|8|/5.9/7.0|1|25 C
current_limit_A|8|10.1/12/13.9|1|TRIP resistor 52.3 kohm; 7.2, 9.1, 11.0 with 38 kohm|type:valley (low side)
uvlo_rising_V|8|4.15/4.25/4.35|1|VDD
tsd_C|8|/140/|1|
'''+theta(6,'37.5 34.1 18.1 1.8 18.1 2.2'),
 literal=span(250,1000,'the lowest and the highest of the eight steps','p. 7 switching frequency'),
 equations=dict(clock_setting=dict(expr='Divider ratio at RF, R_L/(R_L + R_H), R_H from VREG and R_L to ground: below 0.041 250 kHz, 0.096 300, 0.16 400, 0.229 500, 0.297 600, 0.375 750, 0.461 850, above 0.557 1000 kHz',src='ds',loc='p. 7 switching frequency, p. 17 table 6-1',set_by='resistor',method='table',check='R_H 249 kohm, R_L 105 kohm: 0.297, 600 kHz'),
  output_setting=divider(.6,'p. 26 eq. 12',1.2,10)))
PACKAGE['RJN'] = ('RJN0012A','VQFN-HR-12 (RJN0012A)',[3,2,1],
 [['1',-.5,-.5,1.4,.25],['2',-.5,.5,1.4,.25],*[[str(3+i),-.75+.5*i,1.4,.25,.6] for i in range(4)],['7',.5,0,1.4,.25],['8',.9,-.5,.6,.25],*[[str(9+i),.75-.5*i,-1.4,.25,.6] for i in range(4)]],'1.4 0.6 0.25 0.5 2.8 1.5')
F['tps51386'] = fam(family='TPS51386',parts={'TPS51386RJNR':dict(pkg='RJN',pins='VIN PGND PG FB SS NC SW VBST VCC AGND EN MODE',rows='')},
 summary='4.5-24 V input, 8 A synchronous step-down converter with integrated 22/11 mohm switches, D-CAP3 adaptive on-time, 600 kHz, 0.6 V reference, pulse skipping or operation above the audible range by a pin, power good, soft start',
 rows='''vin_V|4|4.5//24|1|recommended operating conditions
vin_abs_max_V|4|-0.3//28|1|VIN
sw_abs_max_V|4|-1.0//28|1|SW
vout_V|1|0.6//5.5|1|output voltage range|text
iout_max_A|4|//8|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/72.7/|1|JEDEC board; 37.2 on the evaluation module
theta_jc_top_K_W|4|/50.1/|1|JEDEC board
theta_jb_K_W|4|/18.7/|1|JEDEC board
psi_jt_K_W|4|/1.8/|1|JEDEC board; 3.7 on the evaluation module
psi_jb_K_W|5|/18.4/|1|JEDEC board; 18.5 on the evaluation module
quiescent_uA|5|/84/|1|EN 3.3 V, no load, not switching
shutdown_uA|5|/3.7/|1|EN at 0 V, no load
reference_V|5|591/600/609|0.001|TJ -40 to 125 C; 594 to 606 mV at 25 C
clock_kHz|5|/600/|1|continuous conduction
on_time_min_ns|5|/65/75|1|25 C
off_time_min_ns|5|//190|1|25 C
soft_start_current_uA|5|4/5/6|1|SS
switch_high_side_mohm|5|/22/|1|25 C
switch_low_side_mohm|5|/11/|1|25 C
current_limit_A|5|9.5/11/12.5|1|low side|type:valley (low side)
uvlo_rising_V|5|/4.2/4.42|1|VCC
uvlo_falling_V|5|3.65/3.85/|1|VCC
tsd_C|6|/165/|1|''',
 equations=dict(clock_setting=fixed('Fixed, 600 kHz typ; no setting pin','p. 5 switching frequency'),
  output_setting=noset('V_OUT = 0.6 V*(1 + R_UPPER/R_LOWER), R_UPPER from the output to FB','p. 14 table 8-2, resistor pairs; the sheet prints no formula','table: 90 and 20 kohm for 3.3 V')))
F['tps51396a'] = fam(family='TPS51396A',pad='GND',parts={'TPS51396ARJER':dict(pkg='RJEA',pins='BST VIN VIN VIN VIN SW GND GND PGOOD NC SS EN AGND FB MODE NC VCC GND SW SW EP',rows='')},
 summary='4.5-24 V input, 8 A synchronous step-down converter with integrated 19.5/9.5 mohm switches, D-CAP3 adaptive on-time, 600, 800 or 1000 kHz and the light load mode by resistors, 0.6 V reference, 90 uA supply current without load, power good, soft start',
 rows=f'''vin_V|4|4.5//24|1|recommended operating conditions
vin_abs_max_V|4|-0.3//26|1|VIN
sw_abs_max_V|4|-2//26|1|SW
vout_V|1|0.6//7|1|output voltage range|text
iout_max_A|4|//8|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'44.9 32.3 13.3 1.3 13.5 16.1')}
quiescent_uA|5|/90/|1|EN 3.3 V, no load, switching
shutdown_uA|5|/2/|1|EN at 0 V, no load
reference_V|5|592/600/611|0.001|TJ -40 to 125 C
clock_kHz|5|/600/|1|600 kHz setting, VO 1 V, 25 C
on_time_min_ns|5|/60/|1|25 C
off_time_min_ns|5|//190|1|25 C
switch_high_side_mohm|5|/19.5/|1|25 C
switch_low_side_mohm|5|/9.5/|1|25 C
soft_start_ms|5|/1.3/|1|SS open
soft_start_current_uA|5|/5/|1|SS
current_limit_A|6|8.1/9.8/12|1|inductor valley current|type:valley (low side)
uvlo_rising_V|6|/4.2/4.4|1|VIN rising
uvlo_falling_V|6|3.6/3.8/|1|VIN falling
tsd_C|6|/150/|1|by design''',literal=span(600,1000,'the lowest and the highest of the three settings','p. 15 table 7-1'),
 equations=dict(clock_setting=dict(expr='Two resistors at MODE, R_MH from VCC and R_ML to ground: 330 kohm with 5.1, 15 or 27 kohm gives 600, 800 or 1000 kHz with pulse skipping; 300 with 43, 150 with 33, 160 with 51 the same above the audible range',src='ds',loc='p. 15 table 7-1',set_by='resistor',method='table',check='R_MH 330 kohm, R_ML 15 kohm: 800 kHz, pulse skipping'),output_setting=divider(.6,'p. 18 eq. 4',5,10,'R_UPPER','R_LOWER')))
F['tps53015'] = fam(family='TPS53015',parts={'TPS53015DGSR':dict(pkg='DGS10',pins='VFB PG VREG5 EN VIN PGND DRVL SW DRVH VBST',rows='')},
 summary='4.5-28 V input synchronous step-down controller for external N-channel transistors, D-CAP2 adaptive on-time, 500 kHz, 0.773 V reference, output to 7 V, low-side on-resistance current limit by a resistor, 1.4 ms soft start, pulse skipping at light load, power good',
 rows=f'''vin_V|4|4.5//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|VIN, EN, SW
vout_V|1|0.77//7|1|output voltage range|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'109.6 31.2 54.7 0.9 54.1 -')}
quiescent_uA|5|/660/|1|VFB 0.8 V, SW at 0 V, 25 C
shutdown_uA|5|/6.0/|1|EN at 0 V, no load, 25 C
reference_V|5|765.3/773.0/780.7|0.001|output 1.05 V, 25 C
clock_kHz|1|/500/|1|front page|text
on_time_ns|6|/250/|1|output 1.05 V
off_time_min_ns|6|/230/|1|25 C
soft_start_ms|5|/1.4/|1|
limit_threshold_mV|6|121/174/220|1|27 kohm from DRVL to ground, 25 C; 336 typ with 75 kohm, 50 typ with 6.8 kohm
drv_high_pull_up_ohm|5|/3.2/4.7|1|DRVH, 25 C
drv_high_pull_down_ohm|5|/1.4/2.4|1|DRVH, 25 C
drv_low_pull_up_ohm|5|/6.9/8.2|1|DRVL, 25 C
drv_low_pull_down_ohm|5|/0.8/1.7|1|DRVL, 25 C
uvlo_rising_V|6|/4.0/|1|VREG5
tsd_C|6|/150/|1|25 C hysteresis''',
 equations=dict(clock_setting=fixed('Fixed by the internal on-time, 500 kHz; no setting pin','p. 1 front page'),output_setting=divider(.773,'p. 17 eq. 11',1.05,10),
  current_limit_setting=dict(expr='I_OCL = V_TRIP/R_DS(on) + half the ripple current; V_TRIP by the resistor from DRVL to PGND: 6.8 kohm 0.050 V, 11 0.087, 18 0.125, 27 0.174, 39 0.224, 56 0.274, 75 0.336 V',src='ds',loc='p. 11 table 6-1 and eq. 1',method='table',check='27 kohm, 10 mohm: 17.4 A valley (computed)')),
 gaps=[_fet,('on_time_min_ns','the sheet gives the on-time at one point only, see on_time_ns')])
PACKAGE['RGTA'] = ('RGT0016A','VQFN-16 (RGT0016A)',[3,3,1],quad(16,2.8,.5,.6,.24,1.45),'0.6 0.24 2.8 0.5 1.45')
F['tps53219a'] = fam(family='TPS53219A',parts={'TPS53219ARGTR':dict(pkg='RGTA',pins='TRIP EN VFB RF MODE VDD GND PGND VREG VDRV DRVL SW DRVH VBST NC PGOOD EP',rows='')},
 summary='3-28 V conversion input synchronous step-down controller for external N-channel transistors, 4.5-25 V control supply, output 0.6 to 5.5 V, D-CAP adaptive on-time, eight steps from 250 to 970 kHz by a resistor, 0.6 V reference, low-side on-resistance current limit by a resistor, soft start time and pulse skipping by a resistor, power good',
 rows='''vin_V|1|3//28|1|conversion input voltage range|text
vdd_V|4|4.5//25|1|VDD, recommended operating conditions
vdd_abs_max_V|4|-0.3//28|1|VDD
sw_abs_max_V|4|-2//30|1|SW; -7 V below 20 ns
vout_V|1|0.6//5.5|1|output voltage range|text
tj_max_C|4|//150|1|absolute maximum; the recommended table gives only an ambient range, -40 to 85 C
quiescent_uA|5|/420/590|1|into VDD, not switching, 25 C
shutdown_uA|5|//10|1|into VDD, EN at 0 V, 25 C
reference_V|5|594/600/606|0.001|TA -40 to 85 C
on_time_min_ns|5|/35/|1|VIN 17 V, VOUT 0.6 V
off_time_min_ns|5|150/260/400|1|25 C
drv_high_pull_up_ohm|5|/1.5/3|1|DRVH
drv_high_pull_down_ohm|5|/0.7/1.8|1|DRVH
drv_low_pull_up_ohm|5|/1.0/2.2|1|DRVL
drv_low_pull_down_ohm|5|/0.5/1.2|1|DRVL
clock_kHz|6|450/500/550|1|RF open, 25 C
limit_set_current_uA|6|9/10/11|1|TRIP source, 25 C; 4700 ppm/K
limit_threshold_mV|6|185/200/215|1|TRIP at 1.6 V
uvlo_rising_V|6|4/4.18/4.5|1|VREG
tsd_C|6|/145/|1|
'''+theta(5,'51.3 85.4 20.1 1.3 19.4 6.0'),
 literal=span(200,1070,'the lowest and the highest of the eight steps, with tolerance','p. 6 switching frequency'),
 equations=dict(clock_setting=_rf533('p. 6 switching frequency',650),output_setting=_r12rip('p. 18 eq. 12'),
  current_limit_setting=dict(expr='I_OCP = V_TRIP/(8*R_DS(on)) + half the ripple current, V_TRIP = R_TRIP*10 uA, 0.2 to 3 V',src='ds',loc='p. 15 eq. 6, p. 6 threshold, p. 18 eq. 10',check='100 kohm, 5 mohm: 25 A valley (computed)')),gaps=[_fet])
_mode548 = lambda f,loc:dict(expr=f'MODE to VCC {f[0]} kHz, 243 kohm to AGND {f[1]}, 121 kohm to AGND {f[2]}, all with pulse skipping; 60.4 kohm to AGND {f[3]}, 30.1 kohm to AGND {f[4]}, short to AGND {f[5]} kHz, forced continuous conduction',src='ds',loc=loc,set_by='resistor',method='table',check=f'60.4 kohm: {f[3]} kHz')
F['tps548a28'] = fam(family='TPS548A28',nolands=NOLAND_HR+', p. 47',
 parts={'TPS548A28RWWR':dict(pkg=None,pkgname='VQFN-HR-21 (RWW0021A)',body=[4,3,1],pins='BOOT AGND TRIP MODE SS/REFIN VSNS- FB EN PGOOD VIN PGND PGND PGND PGND PGND PGND PGND PGND VCC SW VIN',rows='')},
 summary='4-16 V input (from 2.7 V with an external 3.3 V supply), 15 A synchronous step-down converter with integrated 10.2/3.1 mohm switches, D-CAP3 adaptive on-time, 600, 800 or 1000 kHz and the light load mode by a resistor, 0.6 V reference with differential sensing, current limit by a resistor, soft start or external reference, power good',
 rows=f'''vin_V|1|4//16|1|without external bias|text
vin_abs_max_V|5|-0.3//18|1|VIN
vout_V|1|0.6//5.5|1|output voltage range|text
iout_max_A|1|//15|1|title of the sheet|text
tj_max_C|5|-40//125|1|recommended operating conditions
{theta(6,'49.5 18.2 11.2 0.6 11.2 -','JEDEC board; 26.6 junction to ambient on the evaluation module')}
quiescent_uA|6|/680/850|1|into VIN, not switching, no external bias on VCC
shutdown_uA|6|/9.5/20|1|EN at 0 V, no external bias on VCC
uvlo_rising_V|6|2.80/2.87/2.94|1|VCC
reference_V|6|597/600/603|0.001|TJ 0 to 85 C; typical value at 25 C
clock_kHz|7|0.54/0.62/0.70|1000|MODE at AGND
on_time_min_ns|7|/70/85|1|first pulse
off_time_min_ns|7|//220|1|25 C
switch_high_side_mohm|7|/10.2/|1|25 C
switch_low_side_mohm|7|/3.1/|1|25 C
current_limit_clamp_A|7|15.1/18.4/21.4|1|largest limit, small TRIP resistor|type:valley (low side)
tsd_C|8|150/165/|1|''',
 literal=span(600,1000,'the lowest and the highest of the three settings, nominal','p. 17 table of the MODE pin'),
 equations=dict(clock_setting=_mode548((600,800,1000,1000,800,600),'p. 17 table of the MODE pin'),output_setting=divider(.6,'p. 15 eq. 1',1.2,10),
  current_limit_setting=dict(expr='R_TRIP = 60000/(I_OCP - half the ripple current) (ohm, A), I_OCP the load current at the limit; 4.0 to 14.7 kohm',src='ds',loc='p. 19 eq. 4',check='valley 12 A: 5 kohm (computed)')),
 gaps=[('current_limit_A','set by a resistor at TRIP, see equations.current_limit_setting; the table gives only the clamp')])
PACKAGE['RPG'] = ('RPG0014A','VQFN-HR-14 (RPG0014A)',[3,2,1],
 [*[[str(1+i),-1.2+w/2,-1+.5*i,w,.25] for i,w in enumerate((.6,.8,1.2,.8,.6))],['6',-.25,1.4,.25,.6],['7',.25,1.4,.25,.6],*[[str(8+i),1.2-w/2,1-.5*i,w,.25] for i,w in enumerate((.6,.8,.8,.8,.6))],['13',.25,-1.4,.25,.6],['14',-.25,-1.4,.25,.6]],'0.6 0.25 0.8 1.2 1.8 2.8 0.5')
F['tps54j060'] = fam(family='TPS54J060',
 parts={'TPS54J060RPGR':dict(pkg='RPG',pins='PGND SW VIN TRIP EN FB AGND SS/REFIN PGOOD BOOT SW MODE VCC PGND',rows='')},
 summary='4-16 V input (from 2.7 V with an external 3.3 V supply), 6 A synchronous step-down converter with integrated 22/8.5 mohm switches, D-CAP3 adaptive on-time, 600, 1100 or 2200 kHz and the light load mode by a resistor, 0.9 V reference, current limit by a resistor, soft start or external reference, power good',
 rows='''vin_V|4|4//16|1|with the internal 3 V regulator
vin_abs_max_V|4|-0.3//18|1|VIN
vout_V|1|0.9//5.5|1|output voltage range|text
iout_max_A|1|//6|1|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/64/|1|JEDEC board; 43.5 on the evaluation module
theta_jc_top_K_W|5|/40/|1|JEDEC board
theta_jb_K_W|5|/16.2/|1|JEDEC board
psi_jt_K_W|5|/1.7/|1|evaluation module
psi_jb_K_W|5|/21/|1|evaluation module
quiescent_uA|5|/750/900|1|not switching, no external bias on VCC
uvlo_rising_V|5|2.80/2.85/2.90|1|VCC
reference_V|5|891/900/909|0.001|TJ -40 to 125 C; typical value at 25 C
clock_kHz|5|935/1100/1265|1|MODE at AGND, forced continuous conduction
on_time_min_ns|6|/70/95|1|first pulse
off_time_min_ns|6|//220|1|25 C
soft_start_ms|6|1/1.5/|1|internal
switch_high_side_mohm|6|/22/|1|25 C
switch_low_side_mohm|6|/8.5/|1|25 C
current_limit_A|6|5.1/6.0/6.9|1|TRIP resistor 4.99 kohm|type:valley (low side)
tsd_C|7|155/170/|1|''',
 literal=span(600,2200,'the lowest and the highest of the three settings, nominal','p. 13 table of the MODE pin'),
 equations=dict(clock_setting=_mode548((1100,2200,600,600,2200,1100),'p. 13 table of the MODE pin'),output_setting=divider(.9,'p. 12 eq. 1',1.8,10),
  current_limit_setting=dict(expr='R_TRIP = 30000/(I_OCP - half the ripple current) (ohm, A), I_OCP the load current at the limit; 3.74 to 30.1 kohm',src='ds',loc='p. 15 eq. 4',check='valley 6 A: 5.0 kohm, the table has 4.99')))
F['tps543620'] = fam(family='TPS543620',nolands=NOLAND_HR+', p. 47',
 parts={'TPS543620RPYR':dict(pkg=None,pkgname='VQFN-HR-14 (RPY0014A)',body=[3,2.5,1],pins='SYNC/FSEL MODE PGOOD FB AGND BP5 EN VIN PGND SW PGND VIN SW BOOT',rows='')},
 summary='4-18 V input, 6 A synchronous step-down converter with integrated 25/6.5 mohm switches, fixed-frequency internally compensated current mode, 500, 750, 1000, 1500 or 2200 kHz by a resistor or synchronised, 0.5 V reference, output to 7 V, soft start, ramp and current limit by a resistor, power good',
 rows=f'''vin_V|4|4//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|4|0.5//7|1|
iout_max_A|4|//6|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
{theta(4,'58.9 37.8 7.3 0.9 7.2 -','JEDEC board; 29.1 junction to ambient on the evaluation module')}
quiescent_uA|5|/1200/1600|1|not switching
shutdown_uA|5|/15/25|1|EN at 0 V, VIN 12 V
uvlo_rising_V|5|3.9/4/4.1|1|VIN
reference_V|5|497.5/500/502.5|0.001|
clock_kHz|5|450/500/550|1|24.3 kohm; 675 to 825 with 17.4 kohm
switch_high_side_mohm|5|/25/|1|25 C, VIN 12 V
switch_low_side_mohm|5|/6.5/|1|25 C, high current limit setting
on_time_min_ns|5|/30/37|1|
off_time_min_ns|5|/115/140|1|
current_limit_A|5|8.6/9/9.6|1|high side, MODE 1.78 kohm; 4.2 to 4.8 with 22.1 kohm|type:peak
tsd_C|6|/165/175|1|''',
 literal=span(500,2200,'the lowest and the highest of the five settings, nominal','p. 5 switching frequency, p. 12 table 7-1'),
 equations=dict(clock_setting=dict(expr='Resistor from SYNC/FSEL to AGND, five settings: 24.3 kohm 500 kHz, 17.4 kohm 750, 11.8 kohm 1000, 8.06 kohm 1500, 4.99 kohm 2200 kHz; or a clock at the pin',src='ds',loc='p. 5 switching frequency, p. 12 table 7-1',set_by='resistor',method='table',check='11.8 kohm: 1000 kHz'),output_setting=divider(.5,'p. 11 eq. 3',1,10)))
PACKAGE['PWP16J'] = ('PWP0016J','HTSSOP-16 with pad (PWP0016J)',[5,4.4,1.2],dual(16,5.8,.65,1.5,.45,pad=(2.46,3.55)),'1.5 0.45 5.8 0.65 2.46 3.55')
_dc('tps54394','TPS54394',{'TPS54394PWPR':dict(pkg='PWP16J',pins='VIN1 VBST1 SW1 PGND1 EN1 PG1 VFB1 GND VREG5 VFB2 PG2 EN2 PGND2 SW2 VBST2 VIN2 EP',rows=theta(2,'41.4 27.1 20.8 1.0 20.6 2.7')),
  'TPS54394RSAR':dict(pkg='RSA',pins='VBST2 VIN2 VIN1 VBST1 SW1 PGND1 EN1 PG1 VFB1 GND VREG5 VFB2 PG2 EN2 PGND2 SW2 EP',rows=theta(2,'32.8 35.4 9.9 0.4 10.0 1.6'))},
 '4.5-18 V input, dual 3 A synchronous step-down converter with integrated 90/60 mohm switches, D-CAP2 adaptive on-time, 700 kHz, 0.765 V reference, 1 ms soft start, separate enable and power good for each output','''vin_V|3|4.5//18|1|recommended operating conditions
vin_abs_max_V|2|-0.3//20|1|VIN1, VIN2
vout_V|3|0.76//7.0|1|
iout_max_A|1|//3|1|each output, title of the sheet|text
tj_max_C|3|-40//150|1|recommended operating conditions
quiescent_uA|3|/1200/2000|1|both enabled, 25 C
shutdown_uA|3|/15/20|1|both disabled, 25 C
reference_V|3|758/765/773|0.001|25 C
clock_kHz|7|/700/|1|by the internal on-time|text
on_time_ns|3|/165/|1|SW 12 V, output 1.2 V
off_time_min_ns|3|/220/|1|25 C
soft_start_ms|3|/1.0/|1|
switch_high_side_mohm|3|/90/|1|25 C
switch_low_side_mohm|3|/60/|1|25 C
current_limit_A|4|3.5/4.7/6.5|1|inductor 2.2 uH
uvlo_rising_V|4|/3.83/|1|VREG5
tsd_C|4|/155/|1|''','Fixed by the internal on-time, 700 kHz; no setting pin','p. 7 PWM operation',divider(.765,'p. 13 eq. 2',1.2,10),
 gaps=[('on_time_min_ns','the sheet gives the on-time at one point only, see on_time_ns')])
F['tps54386'] = fam(family='TPS54383 and TPS54386',
 parts={f'TPS5438{n}PWPR':dict(pkg='PWP14K',m=m,pins='PVDD1 BOOT1 SW1 GND EN1 EN2 FB1 FB2 ILIM2 SEQ BP SW2 BOOT2 PVDD2 EP',rows=f'clock_kHz|6|{c}|1|',equations=dict(clock_setting=fixed(f'Fixed, {m} typ; no setting pin','p. 6 oscillator'))) for n,m,c in ((3,'310 kHz','255/310/375'),(6,'630 kHz','510/630/750'))},
 summary='4.5-28 V input, dual 3 A non-synchronous step-down converter with integrated 85 mohm high-side switches, {m}, outputs 180 degrees out of phase, internally compensated current mode, 0.8 V reference, sequencing by a pin, current limit of output 2 by a pin',
 rows=f'''vin_V|5|4.5//28|1|PVDD2, recommended operating conditions
vin_abs_max_V|5|//30|1|PVDD1, PVDD2
sw_abs_max_V|5|-2//30|1|SW1, SW2
iout_max_A|1|//3|1|each output|text
tj_max_C|5|-40//125|1|recommended operating conditions
{theta(5,'48.6 29.4 25.1 0.9 24.9 2.4')}
quiescent_uA|6|/1.8/3.0|1000|not switching, FB at 0.9 V
shutdown_uA|6|/70/150|1|both disabled
uvlo_rising_V|6|3.8/4.1/4.4|1|PVDD2
reference_V|6|786/800/812|0.001|TJ -40 to 125 C
soft_start_ms|6|1.5/2.1/2.7|1|
current_limit_A|6|3.6/4.5/5.6|1|output 1
switch_high_side_mohm|7|/85/|1|25 C; 165 at most over temperature
on_time_min_ns|7|/100/200|1|switch peak current above 1 A
tsd_C|7|/148/|1|by design''',
 equations=dict(clock_setting=fixed('Fixed; no setting pin','p. 6 oscillator'),output_setting=divider(.8,'p. 17 eq. 2',3.3,3.2)),gaps=[('vout_V','the front page gives 0.8 V to 90 % of the input, no upper figure in volts')])
# --- memory termination regulators (class `regulator`): the output follows half the memory supply and sources and sinks
_ddrgap = lambda drop,*more:[*more,('dropout_mV',drop),('line_regulation_mV_V','a termination regulator: the sheet gives the error against its reference instead, tracking_error_mV'),
  ('load_regulation_mV_A','a termination regulator: the sheet gives the error against its reference over load instead, tracking_error_mV'),('psrr_dB','no figure in the sheet'),
  ('dropout_vs_current','not digitised' if 'curve' in drop else 'no curve in the sheet'),('ground_current_vs_current','no curve in the sheet'),('psrr_vs_frequency','no curve in the sheet')]
_ONLYCURVE = 'the sheet has it as a curve only, not digitised'
def _ddr(slug,name,parts,summary,rows,vtt,out,gaps,**kw):
    F[slug] = fam(family=name,cls='regulator',linear=True,parts=parts,summary=summary,rows=rows,literal=dict(vout_V=vtt) if vtt else {},equations=dict(clock_setting=NO_CLOCK,output_setting=out),gaps=gaps,**kw)
_ddr('tps51200','TPS51200',{'TPS51200DRCR':dict(pkg='DRC',pins='REFIN VLDOIN VO PGND VOSNS REFOUT EN GND PGOOD VIN EP',rows='')},
 'memory termination regulator that sources and sinks, 3 A at least before the source limit, output equal to the reference input, 0.5 to 1.8 V, power input 1.1 to 3.5 V, 2.5 or 3.3 V supply, buffered 10 mA reference output, power good','''vin_V|1|1.1//3.5|1|VLDOIN, the power input|text
vbias_V|4|2.375//3.500|1|VIN, the supply of the control circuit
vin_abs_max_V|4|-0.3//3.6|1|VIN, VLDOIN, REFIN
vout_V|4|0.5//1.8|1|equal to REFIN, whose recommended range this is
iout_max_A|5|-2//2|1|load range of the output tolerance
tracking_error_mV|5|-25//25|1|VO against REFOUT, -2 to 2 A; 15 mV without load
current_limit_A|5|3//4.5|1|source limit, VOSNS 90 % of REFOUT
current_limit_sink_A|5|3.5//5.5|1|sink limit, VOSNS 110 % of REFOUT
quiescent_uA|5|/0.7/1|1000|into VIN, EN 3.3 V, no load, 25 C
shutdown_uA|5|/65/80|1|EN and REFIN at 0 V, no load, 25 C
uvlo_rising_V|6|2.2/2.3/2.375|1|VIN, 25 C
cout_min_uF|14|20//|1|needed for stability; three ceramic 10 uF capacitors recommended|text
tsd_C|6|/150/|1|by design
tj_max_C|4|-40//150|1|absolute maximum; the recommended conditions give only TA -40 to 85 C
'''+theta(4,'84.6 55.6 30.0 5.5 30.1 10.9'),None,noset('V_O = V_REFOUT = V_REFIN; a divider from the memory supply to REFIN sets it','p. 5 output voltage tolerance','REFIN 0.75 V: 0.75 V'),
 _ddrgap(_ONLYCURVE,('cout_esr_mohm','the sheet says only that capacitors of higher ESR should not be used')))
_ddr('tps51206','TPS51206',{'TPS51206DSQR':dict(pkg='DSQ',pins='VDDQSNS VLDOIN VTT PGND VTTSNS VTTREF S3 GND S5 VDD EP',rows='')},
 'memory termination regulator that sources and sinks 2 A peak, output half of the sensed memory supply, 3.1-6.5 V supply, buffered 10 mA reference output, S3 and S5 power states, one 10 uF ceramic output capacitor','''vin_V|4|//3.5|1|VLDOIN, the power input
vbias_V|4|3.1//6.5|1|VDD, the supply of the control circuit
vin_abs_max_V|4|-0.3//3.6|1|VLDOIN, VTTSNS, VDDQSNS
vbias_abs_max_V|4|-0.3//7|1|VDD, S3, S5
iout_max_A|1|//2|1|peak, source and sink; title of the sheet|text
tracking_error_mV|5|-40//40|1|VTT against half of VDDQSNS below 2 A, VDDQSNS 1.4 to 1.8 V, by design; 20 mV to 10 mA
current_limit_A|5|2//|1|source limit, VDDQSNS 1.8 V, VTT 0.7 V
current_limit_sink_A|5|2//|1|sink limit, VDDQSNS 1.8 V, VTT 1.1 V
quiescent_uA|5|/170/|1|into VDD, S3 and S5 at 5 V, no load, 25 C
standby_uA|5|/80/|1|into VDD, S3 at 0 V, S5 at 5 V, 25 C
uvlo_rising_V|5|2.67/2.90/3.00|1|VDD
cout_min_uF|10|10//|1|ceramic, close to VTT|text
tsd_C|5|/150/|1|by design
tj_max_C|4|-40//150|1|absolute maximum; the recommended conditions give only TA -40 to 105 C
'''+theta(4,'70.3 46.3 33.8 2.9 33.5 16.3'),dict(min=.6,max=.9,cond='half of VDDQSNS 1.2 to 1.8 V',src='ds',loc='p. 5 VTT output',method='computed'),
 noset('V_TT = V_VDDQSNS/2, set inside','p. 5 VTT output','VDDQSNS 1.5 V: 0.75 V'),_ddrgap(_ONLYCURVE,('cout_esr_mohm','no limit in the sheet; above 2 mohm it asks for a filter at VTTSNS')))
_ddr('tps51100','TPS51100',{'TPS51100DGQR':dict(pkg='DGQ10',pins='VDDQSNS VLDOIN VTT PGND VTTSNS VTTREF S3 GND S5 VIN EP',rows='')},
 'memory termination regulator that sources and sinks 3 A, output half of the sensed memory supply, 5 V supply, buffered 10 mA reference output, S3 and S5 power states','''vin_V|4|//3.6|1|VLDOIN, the power input
vbias_V|4|4.75//5.25|1|VIN, the supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VLDOIN, VDDQSNS
iout_max_A|1|//3|1|source and sink; title of the sheet|text
tracking_error_mV|5|-40//40|1|VTT against VTTREF at 3 A, memory supply 2.5 V; 20 mV without load
current_limit_A|5|3/3.8/6|1|source limit, output near its value; 1.5 to 3 A at 0 V
current_limit_sink_A|5|3/3.6/6|1|sink limit, output near its value
quiescent_uA|5|0.25/0.5/1|1000|into VIN, S3 and S5 at 5 V, no load, 25 C
standby_uA|5|25/50/80|1|into VIN, S3 at 0 V, S5 at 5 V, 25 C
uvlo_rising_V|6|3.4/3.7/4|1|VIN
cout_min_uF|14|20//|1|two ceramic 10 uF capacitors|text
tsd_C|6|/160/|1|
'''+theta(4,'60.3 63.5 51.6 1.5 22.3 9.5'),dict(min=.75,max=1.25,cond='half of a memory supply of 1.5 to 2.5 V, the points of the table',src='ds',loc='p. 5 VTT output',method='text'),
 noset('V_TT = V_VTTREF = V_VDDQSNS/2, set inside','p. 5 VTT and VTTREF output','VDDQSNS 1.8 V: 0.9 V'),_ddrgap('no figure in the sheet',('tj_max_C','the sheet rates the ambient temperature only, -40 to 85 C'),('cout_esr_mohm','no limit in the sheet; above 2 mohm it asks for a filter at VTTSNS')))
base.DRAWN['D0008A']['lp2998'] = 40
_lp299 = '''vbias_V|{p}|2.2//5.5|1|AVIN, the supply of the control circuit
vin_V|{p}|0//5.5|1|PVIN, the power input; never above AVIN
vin_abs_max_V|{p}|-0.3//6|1|AVIN; PVIN up to AVIN
iout_max_A|11|//1.5|1|continuous, source and sink; peaks up to 3 A|text
tracking_error_mV|{e}|-30/0/30|1|VTT against VREF, to 1.5 A, memory supply 2.5 V
quiescent_uA|{q}|/320/500|1|into AVIN, no load
shutdown_uA|7|/115/150|1|into AVIN, SD low
tsd_C|7|/165/|1|
tj_max_C|{p}|{t}//125|1|recommended operating conditions
'''
_ddrout = lambda loc:noset('V_REF = V_DDQ/2 by an inside divider of 100 kohm, V_TT follows V_REF',loc,'VDDQ 2.5 V: 1.25 V (computed); 1.258 V typ in the table')
_lpgap = lambda:_ddrgap('no figure in the sheet',('current_limit_A','no figure in the sheet'),('uvlo_rising_V','no figure in the sheet'),('cout_min_uF','the sheet asks for no minimum; it recommends more than 100 uF of low ESR'),('cout_esr_mohm','the sheet says the part is insensitive to output capacitor size and ESR'))
_lpv = lambda a,b,c:dict(min=a,max=b,cond=c,src='ds',loc='p. 6 VTT output voltage',method='text')
_ddr('lp2996a','LP2996-N and LP2996A',{'LP2996AMRX/NOPB':dict(pkg='DDA8',m='down to a 1.35 V memory supply',pins='GND SD VSENSE VREF VDDQ AVIN PVIN VTT EP',rows=theta(5,'56.5 65.1 36.5 15.9 36.5 8.4'))},
 'memory termination regulator that sources and sinks 1.5 A, 3 A peak, output half of the memory supply, {m}, 2.2-5.5 V supply, buffered reference output, shutdown pin that keeps the reference alive',
 _lp299.format(p=5,e=6,q=6,t=0),_lpv(.677,1.359,'no load, memory supply 1.35 to 2.7 V, typical values'),_ddrout('p. 11 detailed description'),_lpgap())
_ddr('lp2998','LP2998',{'LP2998MRX/NOPB':dict(pkg='DDA8',pins='GND SD VSENSE VREF VDDQ AVIN PVIN VTT EP',rows='theta_ja_K_W|5|/43/|1|SO PowerPAD'),'LP2998MAX/NOPB':dict(pkg='D8',pins='GND SD VSENSE VREF VDDQ AVIN PVIN VTT',rows='theta_ja_K_W|5|/151/|1|SOIC')},
 'memory termination regulator that sources and sinks 1.5 A, 3 A peak, output half of the memory supply, down to a 1.35 V memory supply, 2.2-5.5 V supply, -40 to 125 C, buffered reference output, shutdown pin that keeps the reference alive',
 _lp299.format(p=5,e=7,q=7,t=-40),_lpv(.677,1.359,'no load, memory supply 1.35 to 2.7 V, typical values'),_ddrout('p. 11 detailed description'),_lpgap())
# --- SIMPLE SWITCHER and PowerWise step-down converters of the LM283x, LM2x4xx, LM310x and LM2852 series
_283clk = {'X':('1.6 MHz','1.2/1.6/1.95'),'Y':('550 kHz','0.4/0.55/0.7'),'Z':('3 MHz','2.25/3.0/3.75')}
_283iq = {'X':'/3.3/5','Y':'/2.8/4.5','Z':'/4.3/6.5'}
_283 = lambda p:f'''vin_V|{p[0]}|3//5.5|1|recommended operating conditions
vin_abs_max_V|{p[1]}|-0.5//7|1|VIN
sw_abs_max_V|{p[1]}|-0.5//7|1|SW
vout_V|1|0.6//4.5|1|output voltage range|text
tj_max_C|{p[0]}|-40//125|1|recommended operating conditions
on_time_min_ns|1|/30/|1|front page, "as low as"|text
tsd_C|{p[2]}|/165/|1|'''
_283d = lambda io,ls,p,uv,cl:f'iout_max_A|1|//{io}|1|title of the sheet|text\nswitch_high_side_mohm|{p}|/{ls}|1|P-channel, 25 C typ, over temperature max\nuvlo_rising_V|{p}|/{uv}|1|VIN rising\ncurrent_limit_A|{p}|{cl}|1|VIN 3.3 V|type:peak\n'
_sot283 = 'SW GND FB EN VIN'
def _28(slug,name,mpn,opts,p,pkg,pins,io,ron,uv,cl,ref,th,out,fam_kw={}):
    F[slug] = fam(family=name,parts={mpn.format(o):dict(pkg=pkg,pins=pins,m=_283clk[o][0] if slug!='lm2833' or o!='X' else '1.5 MHz',rows=_283d(io,ron,p[2],uv,cl)+th+
      f'\nclock_kHz|{p[2]}|{"1.1/1.5/1.95" if slug+o=="lm2833X" else "2.25/3/3.75" if slug+o=="lm2831Z" else _283clk[o][1]}|1000|\nsupply_switching_mA|{p[2]}|{_283iq[o] if slug!="lm2833" or o!="X" else "/3.2/5"}|1|FB at 0.55 V, switching',
      equations=dict(clock_setting=fixed(f'Fixed by the version, {_283clk[o][0] if slug!="lm2833" or o!="X" else "1.5 MHz"} typ; no setting pin',f'p. {p[2]} switching frequency'))) for o in opts},
     summary=f'3-5.5 V input, {io} A non-synchronous step-down converter with an integrated {ron.split("/")[0]} mohm P-channel switch, {{m}}, internally compensated current mode, 0.6 V reference, internal soft start',
     rows=_283(p)+f'\nuvlo_falling_V|{p[2]}|{"1.85/2.35/" if slug=="lm2833" else "1.85/2.3/"}|1|VIN falling\nshutdown_uA|{p[2]}|{"/300/" if slug=="lm2833" else "/30/"}|0.001|EN at 0 V\nreference_V|{p[2]}|{ref}|1|',equations=dict(clock_setting=fixed('Fixed by the version; no setting pin',f'p. {p[2]} switching frequency'),output_setting=divider(.6,out,1.8,10)),
     gaps=[('quiescent_uA','the sheet gives the supply current while switching only, see supply_switching_mA')])
_28('lm2830','LM2830','LM2830{}MF/NOPB','XZ',(4,4,5),'DBV5',_sot283,'1.0','130/195','2.73/2.90','1.2/1.75/','0.588/0.600/0.612',theta(4,'165.2 69.9 27.3 1.8 26.8 -'),'p. 15 eq. 12')
_28('lm2831','LM2831','LM2831{}MF/NOPB','XYZ',(4,4,5),'DBV5',_sot283,'1.5','130/195','2.73/2.90','1.8/2.5/','0.588/0.600/0.612',theta(4,'163.4 114.4 26.8 12.4 26.2 -'),'p. 15 eq. 13')
_theta2 = lambda p,ja,jc:f'theta_ja_K_W|{p}|/{ja}/|1|3 x 3 in board, 2 oz copper on 4 layers, still air\ntheta_jc_bot_K_W|{p}|/{jc}/|1|junction to case, soldered to that board'
_28('lm2832','LM2832','LM2832{}MY/NOPB','XYZ',(3,3,4),'DGN','VIND VINA GND EN GND FB GND SW EP','2.0','155/240','2.73/2.90','2.4/3.25/','0.584/0.600/0.616',_theta2(4,80,18),'p. 12 eq. 13')
_28('lm2833','LM2833','LM2833{}MY/NOPB','XZ',(3,3,4),'DGQ10A','VINC EN SGND NC FB PGND SW SW VIND VIND EP','3.0','56/','2.70/2.90','3.4/4.4/','0.584/0.600/0.616',_theta2(4,50,11),'p. 16 eq. 15')
PACKAGE['RUM'] = ('RUM0016A','WQFN-16 (RUM0016A)',[4,4,.8],quad(16,3.8,.65,.6,.3,2.6),'0.6 0.3 0.65 3.8 2.6')
_26420q = 'VIND1 VIND1 SW1 PGND1 FB1 PG1 PG2 FB2 PGND2 SW2 VIND2 VIND2 EN2 AGND VINC EN1 EP'
_26420h = 'VINC EN1 VIND1 VIND1 SW1 PGND1 PGND1 FB1 PG1 GND GND PG2 FB2 PGND2 PGND2 SW2 VIND2 VIND2 EN2 AGND EP'
_26q,_26h = theta(6,'36.2 32.7 14.1 0.3 14.2 4.1')+'\nswitch_high_side_mohm|7|/75/135|1|P-channel\nswitch_low_side_mohm|7|/55/100|1|\n',theta(6,'38.5 21.0 19.9 0.7 19.7 3.5')+'\nswitch_high_side_mohm|7|/70/135|1|P-channel\nswitch_low_side_mohm|7|/45/80|1|\n'
F['lm26420'] = fam(family='LM26420',
 parts={f'LM26420{o}{k}/NOPB':dict(pkg=pk,m=m,f='75/55' if k=='SQ' else '70/45',pins=pi,rows=r+f'clock_kHz|7|{c}|1000|',equations=dict(clock_setting=fixed(f'Fixed by the version, {m} typ; no setting pin','p. 7 switching frequency')))
  for o,m,c in (('X','2.2 MHz','1.85/2.2/2.65'),('Y','550 kHz','0.4/0.55/0.7')) for k,pk,pi,r in (('SQ','RUM',_26420q,_26q),('MH','PWP20',_26420h,_26h))},
 summary='3-5.5 V input, dual 2 A synchronous step-down converter with integrated {f} mohm switches, {m}, outputs 180 degrees out of phase, internally compensated current mode, 0.8 V reference, separate enable and power good',
 rows='''vin_V|6|3//5.5|1|recommended operating conditions
vin_abs_max_V|6|-0.5//7|1|VIN
sw_abs_max_V|6|-0.5//7|1|SW
vout_V|1|0.8//4.5|1|output voltage range|text
iout_max_A|1|//2|1|each output, title of the sheet|text
tj_max_C|6|-40//125|1|recommended operating conditions
reference_V|7|0.788/0.8/0.812|1|
uvlo_rising_V|7|/2.628/2.9|1|VIN
uvlo_falling_V|7|2/2.3/|1|VIN
quiescent_uA|7|/3.3/5|1000|into VINC, both outputs on, not switching; 0.9 mA typ more into VIND
current_limit_A|7|2.4/3.3/|1|VIN 3.3 V|type:peak
tsd_C|7|/165/|1|''',
 equations=dict(clock_setting=fixed('Fixed by the version; no setting pin','p. 7 switching frequency'),output_setting=divider(.8,'p. 16 eq. 1',1.8,10)),gaps=[NO_ON])
_dc('lm26400y','LM26400Y',{'LM26400YMH/NOPB':dict(pkg='PWP16',pins='FB1 SS1 EN1 AVIN GND EN2 SS2 FB2 BST2 SW2 PVIN PVIN PVIN PVIN SW1 BST1 EP',rows='')},
 '3-20 V input, dual 2 A non-synchronous step-down converter with integrated 175 mohm switches, 520 kHz, outputs 180 degrees out of phase, internally compensated current mode, 0.6 V reference, separate enable and soft start',f'''vin_V|4|3//20|1|recommended operating conditions; from 3 to 5 V with an external bootstrap supply
vin_abs_max_V|4|-0.5//22|1|AVIN, PVIN
sw_abs_max_V|4|-0.5//22|1|SW
iout_max_A|1|//2|1|each output, title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'39.4 24.5 18 0.7 17.8 2.1')}
reference_V|5|0.585/0.6/0.617|1|TJ -40 to 125 C; 0.591 to 0.611 V for 0 to 85 C
uvlo_rising_V|5|/2.7/2.9|1|VIN
uvlo_falling_V|5|2/2.3/|1|VIN
clock_kHz|5|0.39/0.52/0.65|1000|
switch_high_side_mohm|5|/175/320|1|25 C typ, over temperature max
current_limit_A|5|2.5/3/4.5|1||type:peak
quiescent_uA|5|//4|1000|into AVIN, both channels on, not switching
soft_start_current_uA|5|11/16/21|1|SS
on_time_min_ns|11|/40/|1|"40 ns or so"|text
tsd_C|5|/165/|1|''','Fixed, 520 kHz typ; no setting pin','p. 5 switching frequency',divider(.6,'p. 19 eq. 6',1.2,5.9),gaps=[('vout_V','the front page gives only the lower end, 0.6 V')])
F['lm27341'] = fam(family='LM27341 and LM27342',
 parts={f'LM2734{n}MY/NOPB':dict(pkg='DGQ10A',m=m,pins='SW SW BOOST EN SYNC FB GND AVIN PVIN PVIN EP',rows=f'iout_max_A|1|//{i}|1|title of the sheet|text\ncurrent_limit_A|6|{l}|1||type:peak') for n,m,i,l in ((1,'1.5 A','1.5','2//3.7'),(2,'2 A','2','2.5//4'))},
 summary='3-20 V input, {m} non-synchronous step-down converter with an integrated 150 mohm switch, 2 MHz or synchronised from 1 to 2.35 MHz, internally compensated current mode, 1 V reference, 1 ms soft start',
 rows=f'''vin_V|4|3//20|1|recommended operating conditions
vin_abs_max_V|4|-0.5//24|1|AVIN, PVIN
sw_abs_max_V|4|-0.5//24|1|SW
vout_V|1|1//18|1|output voltage range|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'49.5 53.6 33.7 3.9 33.4 3.5')}
reference_V|5|0.984/1/1.014|1|TJ -40 to 125 C
uvlo_rising_V|5|2.6/2.75/2.9|1|VIN
soft_start_ms|5|0.5/1/1.5|1|
quiescent_uA|5|/2.4/|1000|not switching
clock_kHz|5|1.75/2/2.3|1000|SYNC at ground
clock_range_kHz|5|1//2.35|1000|by a clock at SYNC
switch_high_side_mohm|6|/150/320|1|25 C typ, over temperature max
on_time_min_ns|6|/65/|1|
tsd_C|6|/165/|1|''',
 equations=dict(clock_setting=noset('Fixed, 2 MHz, with SYNC at ground; a clock of 1 to 2.35 MHz at SYNC sets it otherwise','p. 5 oscillator','SYNC at ground: 2 MHz typ'),output_setting=divider(1,'p. 21 eq. 22',3.3,1)))
_ron310 = lambda loc,expr='':dict(expr='f = V_OUT/(1.3e-10*R_ON) (Hz, V, ohm), R_ON from VIN to RON, in continuous conduction'+expr,src='ds',loc=loc,set_by='resistor',check='V_OUT 3.3 V, 50 kohm: 508 kHz (computed)')
_310gaps = [('clock_kHz','the resistor at RON and the output voltage set it (equations.clock_setting); the table has no value'),('clock_range_kHz','the front page gives only an upper end, 1 MHz'),('vout_V','the front page gives no range; the lower end is the 0.8 V reference')]
F['lm3100'] = fam(family='LM3100',parts={'LM3100MH/NOPB':dict(pkg='PWP20',pins='NC SW SW VIN VIN BST GND SS NC NC TST NC FB EN RON VCC PGND PGND NC NC EP',rows='')},
 summary='4.5-36 V input, 1.5 A synchronous step-down converter with integrated 180/110 mohm switches, constant on-time without loop compensation, on-time by a resistor, up to 1 MHz, 0.8 V reference, soft start pin',
 rows='''vin_V|1|4.5//36|1|input voltage range|text
vin_abs_max_V|4|-0.3//40|1|VIN, RON to GND
iout_max_A|1|//1.5|1|output current|text
tj_max_C|4|-40//125|1|recommended operating conditions
theta_jc_bot_K_W|4|/6.5/|1|junction to case
quiescent_uA|5|/0.7/1|1000|FB at 1 V, not switching
shutdown_uA|5|/17/30|1|EN at 0 V
uvlo_rising_V|5|3.6/3.75/3.85|1|VCC
reference_V|5|0.784/0.8/0.816|1|TJ -40 to 125 C
switch_high_side_mohm|5|/0.18/0.35|1000|
switch_low_side_mohm|5|/0.11/0.2|1000|
soft_start_current_uA|5|6/8/9.8|1|SS
current_limit_A|5|/1.9/|1|synchronous switch|type:valley (low side)
on_time_min_ns|5|/200/|1|
off_time_min_ns|5|/260/|1|
tsd_C|5|/165/|1|''',
 equations=dict(clock_setting=_ron310('p. 10 eq. 2'),output_setting=divider(.8,'p. 10 eq. 3',3.3,10,'R_FB1','R_FB2')),gaps=[*_310gaps,('theta_ja_K_W','the thermal table has only junction to case')])
F['lm3102'] = fam(family='LM3102',parts={'LM3102MH/NOPB':dict(pkg='PWP20',pins='NC SW SW VIN VIN BST AGND SS NC NC GND NC FB EN RON VCC PGND PGND NC NC EP',rows='')},
 summary='4.5-42 V input, 2.5 A synchronous step-down converter with integrated 180/110 mohm switches, constant on-time without loop compensation, on-time by a resistor, up to 1 MHz, 0.8 V reference, soft start pin',
 rows='''vin_V|4|4.5//42|1|recommended operating conditions
vin_abs_max_V|4|-0.3//43.5|1|VIN, RON to AGND
iout_max_A|1|//2.5|1|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/30/|1|board not stated in the sheet
theta_jc_top_K_W|4|/6.5/|1|
quiescent_uA|5|/0.7/1|1000|FB at 1 V, not switching; 25 C typ, over temperature max
shutdown_uA|5|/25/40|1|EN at 0 V
uvlo_rising_V|5|3.6/3.75/3.9|1|VCC
reference_V|6|0.784/0.8/0.816|1|TJ -40 to 125 C
switch_high_side_mohm|5|/0.18/0.375|1000|
switch_low_side_mohm|5|/0.11/0.225|1000|
soft_start_current_uA|5|6/8/10|1|SS
current_limit_A|6|/2.7/|1|synchronous switch|type:valley (low side)
on_time_min_ns|6|/150/|1|
off_time_min_ns|6|/260/|1|
tsd_C|6|/165/|1|''',
 equations=dict(clock_setting=_ron310('p. 12 eq. 2'),output_setting=divider(.8,'p. 12 eq. 3',3.3,10,'R_FB1','R_FB2')),gaps=_310gaps)
F['lm2852'] = fam(family='LM2852',
 parts={f'LM2852{o}MXA-{v}/NOPB':dict(pkg='PWP14A',vout=float(v),m=m,pins='AVIN EN SGND SS NC PVIN PVIN SW SW PGND PGND NC NC SNS EP',rows=f'output_V|5|{r}|1|over line and temperature\nclock_kHz|6|{c}|1|\ncurrent_limit_A|5|{l}|1||type:peak',equations=dict(clock_setting=fixed(f'Fixed by the version, {m} typ; no setting pin','p. 6 oscillator')))
  for o,m,c,l,vs in (('X','1.5 MHz','1050/1500/1825','2.75/4/4.95',('1.2','1.8','3.3')),('Y','500 kHz','325/500/625','2.25/3/3.65',('1.2','1.8','3.3'))) for v in vs for r in ({'1.2':'1.173//1.227','1.8':'1.7595//1.8405','3.3':'3.2257//3.3743'}[v],)},
 summary='2.85-5.5 V input (power input from 1.5 V), 2 A synchronous step-down converter with integrated 75/55 mohm switches, {out}, {m}, voltage mode with the compensation inside, soft start by a capacitor',
 rows=f'''vin_V|4|1.5//5.5|1|PVIN; not above AVIN
vbias_V|4|2.85//5.5|1|AVIN
vin_abs_max_V|4|//6.5|1|PVIN, AVIN, EN, SNS
iout_max_A|1|//2|1|maximum load current|text
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'39.2 24.1 20.1 0.6 19.8 1.7')}
uvlo_rising_V|5|/2.47/2.85|1|AVIN; 25 C typ, over temperature max
quiescent_uA|5|/0.85/2|1000|not switching
shutdown_uA|5|/10/25|1|EN at 0 V
switch_high_side_mohm|5|/75/140|1|P-channel, 2 A
switch_low_side_mohm|5|/55/120|1|2 A
tsd_C|6|/165/|1|''',
 equations=dict(clock_setting=fixed('Fixed by the version; no setting pin','p. 6 oscillator'),output_setting=noset('Fixed output by version, set at the factory in steps of 0.1 V, divider inside','p. 5 output voltage','1.8 V version: 1.7595 to 1.8405 V')),
 gaps=[NO_ON,('reference_V','fixed outputs; the sheet does not give the inside reference')])
# --- several converters in one package, and more step-down converters
_quadr = lambda n,span,pitch,w,h,pad:[*quad(n,span,pitch,w,h,1)[:-1],[str(n+1),0,0,*pad]]
PACKAGE['RHAE'] = ('RHA0040E','VQFN-40 (RHA0040E)',[6,6,1],_quadr(40,5.8,.5,.6,.24,(3.52,2.62)),'0.6 0.24 0.5 5.8 3.52 2.62')
PACKAGE['RHBE'] = ('RHB0032E','VQFN-32 (RHB0032E)',[5,5,1],quad(32,4.8,.5,.6,.25,3.45),'0.6 0.25 0.5 4.8 3.45')
PACKAGE['PWP24U'] = ('PWP0024U','HTSSOP-24 with pad (PWP0024U)',[7.8,4.4,1.2],dual(24,5.8,.65,1.5,.45,pad=(3.4,7.8)),'1.5 0.45 5.8 0.65 3.4 7.8')
F['tps65251'] = fam(family='TPS65251',
 parts={'TPS65251RHAR':dict(pkg='RHAE',pins='RLIM3 SS3 COMP3 FB3 SYNC ROSC FB1 COMP1 SS1 RLIM1 EN1 BST1 VIN1 LX1 LX1 LX2 LX2 VIN2 BST2 EN2 RLIM2 SS2 COMP2 FB2 LOW_P GND PGOOD V7V V3V AGND GND VIN VIN VIN GND LX3 LX3 VIN3 BST3 EN3 EP',rows='')},
 summary='4.5-18 V input, three synchronous step-down converters of 3, 2 and 2 A with integrated switches, 300 kHz to 2.2 MHz by a resistor or synchronised, peak current mode, 0.8 V reference, current limit, soft start and enable of each output by its own pin, power good',
 rows=f'''vin_V|5|4.5//18|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|VIN1, VIN2, VIN3, LX1, LX2, LX3
iout_max_A|1|//3|1|buck 1, continuous; buck 2 and 3 2 A each|text
tj_max_C|5|-40//125|1|recommended operating conditions
{theta(5,'30 25.3 - 0.2 7.6 1.9')}
shutdown_uA|6|/1.3/|1000|all converters off
uvlo_rising_V|6|/4.22/|1|VIN
uvlo_falling_V|6|/4.1/|1|VIN
clock_range_kHz|6|0.3//2.2|1000|by the resistor at ROSC, 50 to 600 kohm
soft_start_current_uA|6|/5/|1|each SS pin
on_time_min_ns|6|/80/120|1|current sense blanking
switch_high_side_mohm|6|/95/|1|buck 1, 25 C; buck 2 and 3 120
switch_low_side_mohm|6|/50/|1|buck 1, 25 C; buck 2 and 3 80
current_limit_A|7|1.2//5.5|1|buck 1, range the resistor at RLIM1 sets, 75 to 300 kohm|type:peak
current_limit_2_A|7|1//4.1|1|buck 2, range the resistor at RLIM2 sets, 100 to 300 kohm
current_limit_3_A|7|1.3//4.4|1|buck 3, range the resistor at RLIM3 sets, 100 to 300 kohm
tsd_C|7|/160/|1|''',
 literal=dict(reference_V=dict(min=.784,typ=.8,max=.816,cond='2 % over VIN 4.5 to 18 V; 1 % at 12 V, 25 C',src='ds',loc='p. 6 feedback voltage',method='computed')),
 equations=dict(clock_setting=dict(expr='R_OSC = 174*f^-1.122 (kohm, MHz)',src='ds',loc='p. 12 eq. 1',set_by='resistor',check='800 kHz: 223.5 kohm (computed); the text asks for 230 kohm'),output_setting=divider(.8,'p. 13 eq. 3',3.3,12.8)),
 notes=['The thermal table prints 73 K/W junction to board, more than the 30 K/W junction to ambient; it is left out as a likely misprint.'],
 gaps=[('clock_kHz','a resistor sets it (equations.clock_setting); the table gives the range and 10 % accuracy at 800 kHz'),('quiescent_uA','the sheet gives the current only for converters that switch without load, 20 mA, 1.5 mA in low power mode'),('vout_V','the front page says from 0.8 V to close to the input, no upper figure in volts'),('theta_jb_K_W','the printed 73 K/W is a likely misprint, see notes')])
F['tps65263'] = fam(family='TPS65263',
 parts={'TPS65263RHBR':dict(pkg='RHBE',pins='EN3 SDA SCL AGND VOUT2 FB2 COMP2 SS2 BST2 LX2 PGND2 PVIN2 PVIN3 PGND3 LX3 BST3 SS3 COMP3 FB3 VOUT3 VOUT1 FB1 COMP1 SS1 BST1 LX1 PGND1 PVIN1 VIN V7V EN1 EN2 EP',rows='')},
 summary='4.5-18 V input, three synchronous step-down converters of 3, 2 and 2 A with integrated switches, 600 kHz, peak current mode, 0.6 V reference, start voltage by dividers, then 0.68 to 1.95 V in 10 mV steps over I2C, soft start and enable of each output by its own pin',
 rows=f'''vin_V|7|4.5//18|1|
vin_abs_max_V|6|-0.3//20|1|PVIN1, PVIN2, PVIN3, VIN
iout_max_A|1|//3|1|buck 1, continuous; buck 2 and 3 2 A each|text
tj_max_C|6|-40//125|1|absolute maximum; the recommended conditions give only TA -40 to 85 C
{theta(6,'33.3 25.7 7.4 0.3 7.3 2.1')}
quiescent_uA|7|/740/|1|all three on, not switching; 360 to 380 with one
shutdown_uA|7|/8/|1|all off
uvlo_rising_V|7|4/4.25/4.5|1|VIN
uvlo_falling_V|7|3.5/3.75/4|1|VIN
reference_V|7|0.594/0.6/0.606|1|TJ -40 to 125 C
clock_kHz|7|550/600/650|1|
soft_start_current_uA|7|4.3/5/6|1|each SS pin
on_time_min_ns|7|/80/100|1|
current_limit_A|7|4.5/5.5/6.5|1|buck 1|type:peak
current_limit_23_A|7|2.6/3.3/4|1|buck 2 and buck 3, peak
switch_high_side_mohm|7|/105/|1|buck 1, VIN 12 V; buck 2 and 3 140
switch_low_side_mohm|7|/65/|1|buck 1, VIN 12 V; buck 2 and 3 90
tsd_C|8|/160/|1|''',
 equations=dict(clock_setting=fixed('Fixed, 600 kHz typ; no setting pin','p. 7 oscillator'),output_setting=divider(.6,'p. 15 eq. 1',1.8,10)),
 gaps=[('vout_V','the sheet gives only the range over I2C, 0.68 to 1.95 V, not the range with a divider')])
F['tps65270'] = fam(family='TPS65270',
 parts={'TPS65270PWPR':dict(pkg='PWP24U',pins='EN1 FB1 SS1 COMP1 LOW_P VCC AGND ROSC COMP2 SS2 FB2 EN2 BST2 VIN2 LX2 LX2 GND GND GND GND LX1 LX1 VIN1 BST1 EP',rows=theta(5,'41.3 23.9 22.6 0.8 22.4 4')),
  'TPS65270RGER':dict(pkg='RGE',pins='SS2 FB2 EN2 BST2 VIN2 LX2 LX2 GND GND GND GND LX1 LX1 VIN1 BST1 EN1 FB1 SS1 COMP1 LOW_P VCC AGND ROSC COMP2 EP',rows=theta(5,'33.8 36.2 12.1 0.4 12.2 2.5'))},
 summary='4.5-18 V input, two synchronous step-down converters of 2 and 3 A with integrated switches, outputs to 15 V, 300 kHz to 1.4 MHz by a resistor, outputs 180 degrees out of phase, peak current mode, 0.8 V reference, pulse skipping, soft start and enable of each output by its own pin',
 rows='''vin_V|4|4.5//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN1, VIN2, LX1, LX2
vout_V|1|0.8//15|1|from the reference up to 15 V|text
iout_max_A|1|//3|1|buck 2, continuous; buck 1 2 A|text
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/1/|1000|not switching, LOW_P high
shutdown_uA|5|/10/|1|both off
uvlo_rising_V|5|4/4.2/4.45|1|VIN
uvlo_falling_V|5|3.65/3.85/4.1|1|VIN
soft_start_current_uA|5|/5/|1|each SS pin
clock_range_kHz|5|0.3//1.4|1000|by the resistor at ROSC
clock_kHz|5|425/500/575|1|ROSC 500 kohm; 0.85 to 1.15 MHz with 250 kohm
current_limit_A|5|/3.2/|1|buck 1|type:peak
current_limit_2_A|5|/4.1/|1|buck 2, peak
switch_high_side_mohm|6|/120/|1|buck 1; buck 2 95
switch_low_side_mohm|6|/80/|1|buck 1; buck 2 50
on_time_min_ns|6|/80/120|1|
tsd_C|6|/160/|1|''',
 literal=dict(reference_V=dict(min=.784,typ=.8,max=.816,cond='2 % over TJ -40 to 125 C; 1 % at 25 C',src='ds',loc='p. 5 feedback voltage',method='computed')),
 equations=dict(clock_setting=dict(expr='R_OSC = 239.13*f^-1.149 (kohm, MHz)',src='ds',loc='p. 10 eq. 1',set_by='resistor',check='800 kHz: 309 kohm (computed); the text asks for 300 kohm'),output_setting=divider(.8,'p. 10 eq. 3',3.3,12.8)))
F['tps65135'] = fam(family='TPS65135',
 parts={'TPS65135RTER':dict(pkg='RTE',pins='VIN OUTN OUTN VAUX GND FBG FB EN OUTP OUTP PGND PGND L2 L2 L1 L1 EP',rows='')},
 summary='2.5-5.5 V input split-rail converter with one inductor, positive output of 3 to 6 V and negative output of -2.5 to -7 V by three resistors, 750 mW, integrated switches, for displays, amplifiers and data converters',
 rows=f'''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
vout_V|5|3//6|1|positive output
vneg_V|5|-7//-2.5|1|negative output
pout_max_mW|4|//750|1|VI 2.9 V, outputs 10 V apart at most
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/44.8/|1|
theta_jc_top_K_W|4|/42/|1|
quiescent_uA|5|/7/|1000|enabled, into VIN
shutdown_uA|5|/0.1/2|1|EN low
uvlo_rising_V|5|/2/2.3|1|VIN
uvlo_falling_V|5|/1.8/2.1|1|VIN
tsd_C|5|/140/|1|
switch_q1_mohm|5|/250/|1|
switch_q2_mohm|5|/200/|1|
switch_q3_mohm|5|/500/|1|
switch_q4_mohm|5|/300/|1|
current_limit_A|5|0.9/1.2/1.6|1|switch Q2, VI 3.7 V|type:peak''',
 literal=dict(reference_V=dict(min=1.2276,typ=1.24,max=1.2524,cond='1 %, positive output',src='ds',loc='p. 5 output',method='computed')),
 equations=dict(clock_setting=noset('No setting: the frequency follows load and voltages; for the inductor current the sheet takes 1.5 MHz','p. 10 inductor current','1.5 MHz assumed by the sheet'),
  output_setting=noset('V_POS = 1.24 V*(1 + R1/R2), V_NEG = -1.24 V*R3/R2; R1 from OUTP to FB, R2 from FB to FBG, R3 from FBG to OUTN','p. 11 eq. 8 and 9','R1 365 kohm, R2 120 kohm: 5.01 V (computed)')),
 gaps=[NO_ON,('clock_kHz','the table has no value; the text calls 1.5 MHz a good assumption'),('iout_max_A','the sheet limits the power, 750 mW, and the mismatch of the two currents')])
_dcr = lambda expr,loc,check:dict(expr=expr,src='ds',loc=loc,set_by='resistor',check=check)
F['lm20242'] = fam(family='LM20242',parts={'LM20242MH/NOPB':dict(pkg='PWP20',pins='SS/TRK FB PGOOD COMP VIN VIN SW SW GND GND GND AGND SW SW VIN VIN BOOT VCC EN RT EP',rows='')},
 summary='4.5-36 V input, 2 A synchronous step-down converter with integrated 130/110 mohm switches, up to 1 MHz by a resistor, peak current mode, 0.8 V reference, soft start or tracking, power good, adjustable input lockout',
 rows='''vin_V|3|4.5//36|1|operating ratings
vin_abs_max_V|3|-0.3//38|1|VIN to GND
sw_abs_max_V|3|-0.5//38|1|SW; -1.5 V below 20 ns
iout_max_A|1|//2|1|output current|text
tj_max_C|3|-40//125|1|operating ratings
theta_ja_K_W|4|/30/|1|no air flow
theta_jc_bot_K_W|4|/5.6/|1|junction to case
quiescent_uA|3|/2/3|1000|
shutdown_uA|3|/150/180|1|EN at 0 V
uvlo_rising_V|3|3.65/3.9/4.2|1|VIN
reference_V|3|0.788/0.8/0.812|1|VIN 4.5 to 36 V
soft_start_current_uA|3|3/5/7|1|SS/TRK
switch_high_side_mohm|3|/130/225|1|0.2 A
switch_low_side_mohm|3|/110/190|1|0.2 A
clock_kHz|4|675/750/825|1|RT 49.9 kohm; 225 to 325 with 249 kohm
current_limit_A|4|3.1/3.7/4.65|1||type:peak
tsd_C|4|/170/|1|''',
 literal=span(100,1000,'by the resistor at RT, "from 100 kHz to 1 MHz"','p. 10 operation description'),
 equations=dict(clock_setting=_dcr('R_RT = 82000/f - 56 (kohm, kHz)','p. 16 eq. 8','750 kHz: 53.3 kohm (computed); the table has 49.9 kohm for 750 kHz'),output_setting=divider(.8,'p. 15 eq. 7',3.3,10.2,'R_FB1','R_FB2')),gaps=[('vout_V','no range in the sheet; table 1 goes from 0.8 to 3.3 V'),NO_ON])
_dc('lm3670','LM3670',{'LM3670MF-ADJ/NOPB':dict(pkg='DBV5',pins='VIN GND EN FB SW',rows='')},
 '2.5-5.5 V input, 350 mA synchronous step-down converter with integrated 360/250 mohm switches, 1 MHz, pulse frequency modulation at light load with 15 uA, output 0.7 to 2.5 V by a divider, 0.5 V reference','''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.2//6|1|VIN
vout_V|17|0.7//2.5|1|adjustable version, design parameters
iout_max_A|4|0//350|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'163.3 114.3 26.8 12.4 26.3 -')+'''
reference_V|5|/0.5/|1|adjustable output within -2.5 to 4.5 % at 10 mA
quiescent_uA|5|/15/30|1|no load, not switching
shutdown_uA|5|/0.1/1|1|
switch_high_side_mohm|5|/360/690|1|P-channel, VIN 3.6 V
switch_low_side_mohm|5|/250/660|1|VIN 3.6 V
current_limit_A|5|400/620/750|0.001||type:peak
clock_kHz|6|550/1000/1300|1|PWM mode''','Fixed, 1 MHz typ in PWM mode; no setting pin','p. 6 oscillator',divider(.5,'p. 17 eq. 10',1.8,200),gaps=[NO_ON],notes=['Versions with fixed outputs of 1.2, 1.5, 1.6, 1.8, 1.875 and 3.3 V have the divider inside; they have no record.'])
_rnp = lambda px,py:[*column(1,-1.825,.5,11,.75,.25),*[[str(12+i),-.75+.5*i,2.9,.25,.6] for i in range(4)],*column(16,1.825,.5,11,.75,.25,up=True),*[[str(27+i),.75-.5*i,-2.9,.25,.6] for i in range(4)],['31',0,0,px,py]]
PACKAGE['RNPB'] = ('RNP0030B','WQFN-30 (RNP0030B)',[6,4,.8],_rnp(1.8,4.5),'0.75 0.25 0.6 0.5 3.65 5.8 1.8 4.5')
PACKAGE['RNPA'] = ('RNP0030A','WQFN-30 (RNP0030A)',[6,4,.8],_rnp(2.2,4.6),'0.75 0.25 0.6 0.5 3.65 5.8 2.2 4.6')
_lm7 = '''vin_abs_max_V|5|-0.3//{a}|1|PVIN
tj_max_C|5|-40//150|1|absolute maximum
bias_uA|6|/21/50|1|into BIAS at 3.3 V, not switching
uvlo_rising_V|6|2.96/3.14/3.27|1|VCC
reference_V|6|0.987/1.006/1.017|1|PWM mode
soft_start_current_uA|7|1.8/2/2.2|1|SS/TRK
tsd_C|7|/160/|1|
clock_kHz|8|440/500/560|1|RT open
'''
F['lm76003'] = fam(family='LM76002 and LM76003',
 parts={f'LM7600{n}RNPR':dict(pkg='RNPB',m=m,pins='SW SW SW SW SW BOOT NC VCC BIAS RT SS/TRK FB AGND AGND AGND PGOOD SYNC/MODE EN NC PVIN PVIN PVIN NC PGND PGND PGND NC NC NC NC EP',rows=f'iout_max_A|5|0//{i}|1|recommended operating conditions\ncurrent_limit_A|7|{h}|1|high side, short circuit|type:peak\ncurrent_limit_low_side_A|7|{l}|1|valley') for n,m,i,h,l in ((2,'2.5 A','2.5','3.2/4.2/5.3','2.3/3.2/4.2'),(3,'3.5 A','3.5','4.35/5.5/6.8','3.4/4.2/5.3'))},
 summary='3.5-60 V input, {m} synchronous step-down converter with integrated 95/45 mohm switches, 300 kHz to 2.2 MHz by a resistor or synchronised, internally compensated peak current mode, 1.006 V reference, bias input, soft start or tracking, power good',
 rows=_lm7.format(a=65)+f'''vin_V|5|3.5//60|1|recommended operating conditions
{theta(6,'29.6 17.6 9.1 0.2 9.0 1.0')}
quiescent_uA|6|/0.9/12|1|into PVIN, not switching, BIAS at 3.3 V
shutdown_uA|6|/1.2/10|1|EN at 0 V, 25 C
switch_high_side_mohm|7|/95/150|1|1 A
switch_low_side_mohm|7|/45/85|1|1 A
on_time_min_ns|8|/65/95|1|
off_time_min_ns|8|/95/130|1|''',
 literal=span(300,2200,'by the resistor at RT, 133 to 17.4 kohm, or a clock at SYNC; nominal','p. 8 oscillator'),
 equations=dict(clock_setting=_dcr('R_T = 38400/(f - 14.33) (kohm, kHz); 500 kHz with RT open','p. 18 eq. 6','500 kHz: 79.07 kohm (computed), the table agrees'),output_setting=divider(1.006,'p. 14 eq. 1',5,20,'R_FBT','R_FBB')),
 gaps=[('vout_V','1 V up to 95 % of the input, no upper figure in volts')])
F['lm73605'] = fam(family='LM73605 and LM73606',
 parts={f'LM7360{n}RNPR':dict(pkg='RNPA',m=m,pins='SW SW SW SW SW CBOOT VCC BIAS RT SS/TRK FB NC NC NC NC PGOOD SYNC/MODE EN AGND PVIN PVIN PVIN PGND PGND PGND PGND NC NC NC NC EP',rows=f'iout_max_A|5|0//{i}|1|recommended operating conditions\ncurrent_limit_A|7|{h}|1|high side, short circuit|type:peak\ncurrent_limit_low_side_A|7|{l}|1|valley') for n,m,i,h,l in ((5,'5 A','5','6/7.3/8.35','4.79/5.5/6.1'),(6,'6 A','6','7.4/8.7/9.85','5.8/6.6/7.25'))},
 summary='3.5-36 V input, {m} synchronous step-down converter with integrated 53/31 mohm switches, 350 kHz to 2.2 MHz by a resistor or synchronised, internally compensated peak current mode, 1.006 V reference, bias input, soft start or tracking, power good',
 rows=_lm7.format(a=42)+f'''vin_V|5|3.5//36|1|recommended operating conditions
{theta(6,'34.3 14.6 7.3 0.1 7.1 1')}
quiescent_uA|6|/0.6/12|1|into PVIN, not switching, BIAS at 3.3 V
shutdown_uA|6|/0.8/10|1|EN at 0 V, 25 C
switch_high_side_mohm|7|/53/90|1|1 A
switch_low_side_mohm|7|/31/55|1|1 A
on_time_min_ns|8|/60/82|1|
off_time_min_ns|8|/70/120|1|''',
 literal=span(350,2200,'by the resistor at RT, 115 to 17.4 kohm, or a clock at SYNC; nominal','p. 8 oscillator'),
 equations=dict(clock_setting=_dcr('R_T = 1/(f*2.675e-5 - 0.0007) (kohm, kHz); 500 kHz with RT open','p. 19 eq. 13','500 kHz: 78.9 kohm (computed), the table has 78.7'),output_setting=divider(1.006,'p. 28 eq. 24',5,20,'R_FBT','R_FBB')),
 gaps=[('vout_V','1 V up to 95 % of the input, no upper figure in volts')])
PACKAGE['RGYF'] = ('RGY0024F','VQFN-24 (RGY0024F)',[5.5,3.5,1],
 [['1',-.75,-2.65,.25,.6],*column(2,-1.65,.5,10,.6,.25),['12',-.75,2.65,.25,.6],['13',.75,2.65,.25,.6],*column(14,1.65,.5,10,.6,.25,up=True),['24',.75,-2.65,.25,.6],['25',0,0,2.1,4.1]],'0.6 0.25 0.5 3.3 5.3 0.75 2.1 4.1')
F['lm5148'] = fam(family='LM5148',pad='AGND',
 parts={'LM5148RGYR':dict(pkg='RGYF',pins='NC NC CNFG RT EXTCOMP FB AGND VDDA VCC PGND LO VIN HO SW CBOOT VCCX PG/SYNCOUT PFM/SYNC EN ISNS+ VOUT NC NC NC EP',rows='')},
 summary='3.5-80 V input synchronous step-down controller for external N-channel transistors, output 0.8 to 55 V, 100 kHz to 2.2 MHz by a resistor, peak current mode with a shunt or inductor sensing, 0.8 V reference or 3.3, 5 and 12 V by a resistor, 9.5 uA sleep current, dual random spread spectrum, two devices can be paralleled',
 rows=f'''vin_V|5|3.5//80|1|recommended operating conditions
vin_abs_max_V|5|-0.3//85|1|VIN, SW
vout_V|5|0.8//55|1|recommended operating conditions
tj_max_C|6|-40//150|1|recommended operating conditions
{theta(6,'37.3 32 15.5 1.2 15.5 5.6')}
shutdown_uA|6|/2.3/3.8|1|EN at 0 V
standby_uA|6|/124/|1|not switching, EN 0.5 to 1 V
quiescent_uA|6|/9.5/19.7|1|sleep, output 3.3 V in regulation, no load
uvlo_rising_V|6|3.3/3.4/3.5|1|VCC
reference_V|6|795/800/808|0.001|
clock_kHz|7|1.98/2.2/2.42|1000|RT 9.52 kohm, VIN 12 V; 0.22 MHz with 97.6 kohm
on_time_min_ns|7|/50/|1|
off_time_min_ns|7|/90/|1|
limit_threshold_mV|8|49/60/73|1|ISNS+ to VOUT, peak
drv_high_source_A|8|/2.2/|1|HO
drv_high_sink_A|8|/3.2/|1|HO
drv_low_source_A|8|/2.2/|1|LO
drv_low_sink_A|8|/3.2/|1|LO''',
 literal=span(100,2200,'by the resistor at RT','p. 1 front page, p. 18 switching frequency'),
 equations=dict(clock_setting=_dcr('R_T = (1e6/f - 53)/45 (kohm, kHz)','p. 18 eq. 4','2100 kHz: 9.4 kohm (computed), the example uses 9.53'),
  output_setting={**divider(.8,'p. 20 eq. 6',5,10,'R_FB1','R_FB2'),'expr':'V_OUT = 0.8 V*(1 + R_FB1/R_FB2), R_FB1 from the output to FB, R_FB2 to ground; or FB to VDDA for 3.3 V, 24.9 kohm to VDDA for 5 V, 49.9 kohm for 12 V'}),gaps=[_fet])
# --- batch 22: the LM2267x family without the LM22670/676/679, three switching chargers, LCD bias and small multi-output supplies
def _lm2267(slug,amps,limit,ron,pins,pkg,divloc,feats,lands=None,ss=False,rt=0,fixed5=True):
    n = slug.upper(); s = 'MR' if pkg=='DDA8' else 'TJ'
    if lands: base.DRAWN['NDR0007A'][slug] = lands
    parts = {f'{n}{s}-ADJ/NOPB':dict(pkg=pkg,pins=pins,rows='reference_V|5|1.266/1.285/1.304|1|VIN 4.7 to 42 V, 25 C; 1.259 to 1.311 V over temperature\nfb_bias_nA|5|/230/|1|VFB 1.3 V')}
    if fixed5: parts[f'{n}{s}-5.0/NOPB'] = dict(pkg=pkg,pins=pins,vout=5,rows='output_V|5|4.925/5.0/5.075|1|FB, VIN 8 to 42 V, 25 C; 4.9 to 5.1 V over temperature')
    th = '60' if s=='MR' else '22'
    cond = 'board not stated in the sheet' if slug=='lm22674' else ('1 in2 of copper; 42 to 115 by the copper area' if s=='MR' else '1 in2 of copper; 20 to 30 by the copper area')
    rows = f'''vin_V|4|4.5//42|1|recommended operating conditions
vin_abs_max_V|4|//43|1|VIN to GND
sw_abs_max_V|4|-5//|1|SW to GND, DC; -10 V for pulses up to 50 ns; the upper limit is VIN
tj_max_C|4|-40//125|1|junction temperature
theta_ja_K_W|4|/{th}/|1|{cond}
quiescent_uA|5|/3.4/6|1000|VFB 5 V, max over temperature
shutdown_uA|5|/25/40|1|EN 0 V
current_limit_A|5|{limit}|type:peak (high side)
switch_high_side_mohm|5|{ron}
clock_kHz|5|400/500/600|1|{"RT/SYNC open, " if rt else ""}limits over temperature
off_time_min_ns|5|100/200/300|1|limits over temperature
on_time_min_ns|5|/100/|1|
en_falling_V|5|1.3/1.6/1.9|1|limits over temperature
en_hysteresis_V|5|/0.6/|1|
tsd_C|5|/150/|1|'''
    if ss: rows += '\nsoft_start_current_uA|5|30/50/70|1|limits over temperature\nsoft_start_us|9|/500/|1|SS open; about 26000 s/F x C_SS with 0.1 to 1 uF|text'
    clock = fixed('Fixed internal oscillator, 500 kHz typ (400 to 600 kHz); no setting pin','p. 5 oscillator frequency')
    kw = {}
    if rt:
        rows += '\nsync_range_kHz|5|//1|1000|external clock at RT/SYNC, which has to be above the internal frequency; printed in the TYP column'
        clock = dict(expr='RT/SYNC open: 500 kHz typ. A resistor of 25 to 200 kohm from RT/SYNC to ground sets 1 MHz to 200 kHz by a curve, about +/-25 %; no formula in the sheet',src='ds',loc=f'p. {rt} switching frequency adjustment',set_by='resistor',check='RT/SYNC open: 500 kHz')
        kw['literal'] = dict(clock_range_kHz=dict(min=200,max=1000,cond='RT/SYNC resistor of 200 to 25 kohm, about +/-25 %',src='ds',loc=f'p. {rt} text',method='text'))
    F[slug] = fam(family=n+(' (fixed 5 V and adjustable)' if fixed5 else ''),parts=parts,
     summary=f'4.5-42 V input, {amps} non-synchronous (external Schottky) step-down converter with an integrated high-side switch, 500 kHz{" (200 kHz to 1 MHz by a resistor, synchronizable)" if rt else ""} voltage mode with input feed-forward and internal compensation, {{out}}, {feats}',
     rows=rows,equations=dict(clock_setting=clock,output_setting=dict(expr='Adjustable version: V_OUT = 1.285 V*(1 + RFBT/RFBB) (RFBT from V_OUT to FB, RFBB from FB to ground, about 1 kohm)'+('. Fixed version: FB goes to V_OUT' if fixed5 else ''),src='ds',loc=divloc,check=base.check_top(1.285,3.3,1,'RFBT','RFBB'))),
     gaps=[('reference_V','fixed output version: the divider is inside')] if fixed5 else [],**kw)
_r1 = '/0.2/0.24|1000|25 C; 0.32 ohm max over temperature'; _r5 = '/0.1/0.14|1000|25 C; 0.2 ohm max over temperature'
_lm2267('lm22672','1 A','1.3/1.5/1.7|1|25 C; 1.2 to 1.8 A over temperature',_r1,'BOOT SS RT/SYNC FB EN GND VIN SW EP','DDA8','p. 16 output voltage divider selection','enable and soft start pin',ss=True,rt=10)
_lm2267('lm22674','500 mA','0.56/0.7/0.84|1|25 C; the limits over temperature are printed as 0.62 and 0.9 A',_r1,'BOOT NC NC FB EN GND VIN SW EP','DDA8','p. 13 output voltage divider selection','enable')
_lm2267('lm22675','1 A','1.3/1.5/1.7|1|25 C; 1.2 to 1.8 A over temperature',_r1,'BOOT NC NC FB EN GND VIN SW EP','DDA8','p. 13 output voltage divider selection','enable')
_lm2267('lm22677','5 A','6.0/7.1/8.4|1|25 C; 5.75 to 8.75 A over temperature',_r5,'SW VIN BOOT GND RT/SYNC FB EN EP','NDR','p. 15 output voltage divider selection','enable',lands=28,rt=9)
_lm2267('lm22678','5 A','6.0/7.1/8.4|1|25 C; 5.75 to 8.75 A over temperature',_r5,'SW VIN BOOT GND NC FB EN EP','NDR','p. 14 output voltage divider selection','enable',lands=27)
_lm2267('lm22680','2 A','2.32/2.8/3.4|1|limits over temperature',_r1,'BOOT SS RT/SYNC FB EN GND VIN SW EP','DDA8','p. 15 output voltage divider selection','enable and soft start pin',ss=True,rt=10,fixed5=False)
F['bq25890h'] = fam(family='BQ25890H',cls='charger',
 parts={'BQ25890HRTWR':dict(RTW,landsloc='p. 66 land pattern RTW',pins='VBUS D+ D- STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID DSEL EP',rows='')},
 summary='3.9-14 V input, 5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 4.55-5.55 V 2.45 A boost out of the battery, high-voltage adapter handshake, set over I2C',
 rows=reg895(6,7,8)+'''icharge_max_A|6|//5|1|recommended operating conditions; register range 0 to 5056 mA in 64 mA steps
rds_on_in_mohm|8|/27/44|1|reverse blocking switch, VBUS to PMID, TJ -40 to 125 C
switch_high_side_mohm|8|/27/47|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|8|/16/28|1|SW to GND, TJ -40 to 125 C
ilim_gain_V|9|315/350/385|1|input current limit times RILIM, 1.5 A
clock_kHz|10|1.32//1.68|1000|digital clock and PWM switching frequency; 1.5 MHz nominal
tj_reg_C|9|/120/|1|REG08[1:0] = 11, junction temperature regulation
tsd_C|9|/160/|1|30 C hysteresis
'''+theta(7,'31.8 27.9 8.7 0.3 8.7 2.0'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz nominal; no setting pin','p. 10 and p. 19'),
  charge_current=noset('I_CHG = 64 mA*n, n the seven bits REG04[6:0] (I2C register), up to 5056 mA; input current limit 350 V/R_ILIM at most','p. 8 fast charge current, p. 9 K_ILIM','n = 79: 5056 mA')),
 gaps=[*BY_REGISTER,('current_limit_A','the sheet gives no peak limit of the converter switches')])
PACKAGE['RRV'] = ('RRV0036A','VQFN-36 (RRV0036A)',[6,5,1],[*column(1,-2.4,.5,10,.6,.25),*[[str(11+i),round(-1.75+.5*i,3),2.9,.25,.6] for i in range(8)],*column(19,2.4,.5,10,.6,.25,up=True),*[[str(29+i),round(1.75-.5*i,3),-2.9,.25,.6] for i in range(8)],['37',0,0,3.6,4.6]],'0.6 0.25 0.5 4.8 5.8 3.6 4.6')
F['bq25756'] = fam(family='BQ25756',cls='charger',pad='PGND',
 parts={'BQ25756RRVR':dict(pkg='RRV',pins='SCL SDA INT STAT1 STAT2 PG CE TS ICHG ILIM_HIZ FBG FB SRN SRP NC NC PGND SW2 HIDRV2 BTST2 LODRV2 PGND DRV_SUP REGN LODRV1 BTST1 HIDRV1 SW1 ACN ACP NC VAC VAC ACUV ACOV FSW_SYNC EP',rows='')},
 summary='4.2-70 V input buck-boost charge controller for lithium batteries of up to 70 V, four external N-channel transistors, up to 20 A, 200 to 600 kHz by a resistor, input current and solar maximum power point regulation, reverse mode of 3.3 to 65 V, set over I2C or by pins',
 rows='''vin_V|7|4.2//70|1|VAC, recommended operating conditions
vin_abs_max_V|6|-0.3//85|1|VAC
sw_abs_max_V|6|-2//85|1|SW1, SW2
vbat_V|7|0//70|1|recommended operating conditions
icharge_max_A|8|0.4//20|1|register range, 5 mohm sense resistor
charge_gain_A_kohm|8|48/50/52|1|charge current times R_ICHG, 5 mohm sense resistor
input_gain_A_kohm|9|48/50/52|1|input current times R_ILIM_HIZ, 2 mohm sense resistor
vreg_fb_V|8|1.504//1.566|1|register range at FB; 1.536 nominal, 0.7 % over temperature
iprecharge_A|8|0.25//10|1|register range
iterm_A|9|0.25//10|1|register range
vprecharge_fb_pct|9|69.0/71.7/73.8|1|of the regulated FB voltage, VBAT_LOWV = 3
recharge_fb_pct|9|/97.6/|1|of the regulated FB voltage, VRECHG = 3
quiescent_uA|8|/0.75/1|1000|into VAC, not switching
battery_leakage_uA|8|/17/|1|VBAT 28 V, VAC 0 V, converter ADC off, below 105 C
uvlo_rising_V|8|4.2//|1|VAC rising, no battery, converter enable; printed in the minimum column|text
clock_kHz|12|425/500/575|1|R_FSW 50 kohm; 212/250/288 with 133 kohm
drv_high_pull_up_ohm|12|/3.4/|1|HIDRV1 and HIDRV2
drv_high_pull_down_ohm|12|/1.0/|1|HIDRV1 and HIDRV2
drv_low_pull_up_ohm|12|/3.4/|1|LODRV1 and LODRV2
drv_low_pull_down_ohm|12|/1.0/|1|LODRV1 and LODRV2
tsd_C|11|/150/|1|falling 135 C
tj_max_C|7|-40//125|1|recommended operating conditions
'''+theta(7,'29.4 18.8 9.9 0.2 9.8 2.5', 'JEDEC board'),
 literal=span(200,600,'by the resistor at FSW_SYNC or an external clock','p. 7 recommended operating conditions, p. 22 text'),
 equations=dict(clock_setting=_dcr('R_FSW = 1/(10*(f*5e-12 - 500e-9)) (ohm, Hz), from FSW_SYNC to PGND','p. 22 eq. 3','500 kHz: 50 kohm (computed), as in the characteristics table'),
  charge_current=noset('I_CHG = 50 A*kohm/R_ICHG with a 5 mohm sense resistor, or 100 mA steps in a register; the lower one holds','p. 23 and p. 24 eq. 4','R_ICHG 10 kohm: 5 A')),
 gaps=[*BY_DIVIDER,('vreg_V','set by the divider at FB; printed at the pin, see vreg_fb_V'),('prog_gain_V','printed as a current times a resistance with a 5 mohm sense resistor, see charge_gain_A_kohm'),
  ('iprecharge_ratio','set in a register as a current, see iprecharge_A'),('iterm_ratio','set in a register as a current, see iterm_A'),('current_limit_A','a controller; the sheet gives no peak limit threshold')])
F['bq25798'] = fam(family='BQ25798',cls='charger',nolands='the lands of the RQM0029A (p. 149) have several shapes and are not transcribed here',
 parts={'BQ25798RQMR':dict(pkg=None,pkgname='VQFN-HR-29 (RQM0029A)',body=[4,4,1],pins='STAT VBUS VBUS BTST1 REGN D+ D- VAC2 VAC1 ACDRV2 ACDRV1 QON CE SCL SDA TS ILIM_HIZ BATP BTST2 PROG INT BAT BAT SDRV SYS SW2 GND SW1 PMID',rows='')},
 summary='3.6-24 V input, 5 A buck-boost charger for one to four lithium cells with the four switches inside, 750 kHz or 1.5 MHz, power path, selector for two inputs, solar maximum power point tracking, 2.8-22 V output back to the input, set over I2C',
 rows='''vin_V|7|3.6//24|1|VBUS, recommended operating conditions
vin_abs_max_V|7|-2//30|1|VBUS, converter not switching
icharge_max_A|11|0.05//5|1|register range in 10 mA steps
vreg_V|10|3//18.8|1|register range in 10 mV steps
iprecharge_A|11|40//2000|0.001|register range in 40 mA steps
iterm_A|11|40//1000|0.001|register range in 40 mA steps
vprecharge_pct|11|71.0/72.5/74.0|1|of the regulated voltage, VBAT_LOWV = 11
recharge_drop_V|11|/200/|0.001|VRECHG 0011, charge voltage 8.4 V; 400 mV with 0111 at 16.8 V
uvlo_rising_V|9|3.25/3.4/3.55|1|VBUS
quiescent_uA|8|/3/|1000|into VBUS at 15 V, converter switching, charge disabled, no load
battery_standby_uA|8|/17/24|1|VBAT 8 V, no VBUS, battery switch on, converter ADC off
battery_leakage_uA|8|/0.5/0.7|1|VBAT 8 V, shut down mode, into BATP, TJ below 85 C
rds_on_bat_mohm|12|/11/|1|SYS to BAT
rds_on_in_mohm|14|/8/|1|VBUS to PMID sensing resistance
switch_buck_high_mohm|14|/24/|1|PMID to SW1
switch_buck_low_mohm|15|/35/|1|SW1 to GND
switch_boost_low_mohm|15|/28/|1|SW2 to GND
switch_boost_high_mohm|15|/17/|1|SW2 to SYS
input_ocp_A|9|7.0/8.0/9.0|1|VBUS over-current
clock_kHz|14|/1.5/|1000|750 kHz by the resistor at PROG or the register
tj_reg_C|13|/120/|1|one of four settings down to 60 C
tsd_C|13|/150/|1|TSHUT = 00; 30 C hysteresis
tj_max_C|8|-40//125|1|recommended operating conditions
'''+theta(8,'44.2 20.9 9.7 0.5 9.7 -'),
 equations=dict(clock_setting=dict(expr='750 kHz or 1.5 MHz by the resistor at PROG at power-up, then by a register bit',src='ds',loc='p. 14 PWM switching frequency, p. 25 table of PROG resistors',set_by='resistor',check='PROG 3.0 kohm: 1.5 MHz, one cell'),
  charge_current=noset('I_CHG = 10 mA*n from an I2C register, 0.05 to 5 A','p. 11 charge current regulation range and step','n = 100: 1 A')),
 literal=span(750,1500,'the two settings','p. 14 PWM switching frequency'),
 gaps=[*BY_REGISTER,('vprecharge_V','printed as a part of the regulated voltage, see vprecharge_pct'),('current_limit_A','the sheet names over-current protection of the four switches without figures; input_ocp_A is the limit at VBUS')])
F['tps65150'] = fam(family='TPS65150',
 parts={'TPS65150RGER':dict(pkg='RGE',pins='COMP GD FDLY FB DLY1 DLY2 VIN SW SW PGND PGND SUP VCOM IN FBP CTRL ADJ VGH CPI DRVP DRVN GND REF FBN EP',rows=theta(5,'34.3 36.2 12 0.5 12.1 3.2')),
  'TPS65150PWPR':dict(pkg=None,pkgname='HTSSOP-24 (PWP)',body=[7.8,4.4,1.2],nolands=OUTLINE_ONLY,pins='FB DLY1 DLY2 VIN SW SW PGND PGND SUP VCOM IN FBP CTRL ADJ VGH CPI DRVP DRVN GND REF FBN COMP GD FDLY EP',rows=theta(5,'36.4 18.8 15.9 0.4 15.7 1.3'))},
 summary='1.8-6 V input bias supply for LCD panels: boost converter up to 15 V with a 2 A switch, 1.2 MHz, positive charge pump regulator up to 30 V with gate voltage shaping, negative charge pump regulator, common voltage buffer, adjustable sequence',
 rows='''vin_V|5|1.8//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
sw_abs_max_V|4|//20|1|SW
vout_V|5|//15|1|boost converter; the output has to be above the input|text
tj_max_C|5|-40//125|1|recommended operating conditions
quiescent_uA|5|/14/25|1|into VIN, not switching
quiescent_sup_uA|5|/1.9/3|1000|into SUP, not switching
uvlo_rising_V|5|/1.7/1.9|1|VIN
reference_V|5|1.136/1.146/1.154|1|FB of the boost converter
switch_low_side_mohm|5|/200/300|1|output 10 V, 0.5 A
current_limit_A|5|2/2.5/3.4|1|SW|type:peak (low side)
reference_out_V|6|1.205/1.213/1.219|1|REF
fbp_reference_V|6|1.187/1.214/1.238|1|FBP, positive charge pump
fbn_reference_mV|6|-36/0/36|1|FBN, negative charge pump
clock_kHz|7|1.02/1.2/1.38|1000|
tsd_C|5|/155/|1|10 C hysteresis''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.2 MHz typ; no setting pin','p. 7 oscillator frequency'),output_setting=divider(1.146,'p. 13 eq. 3',10,100,'R1','R2')),
 gaps=[NO_ON])
F['tps65053'] = fam(family='TPS65053',pad='AGND',
 parts={n+'RGER':dict(pkg='RGEH',f=f,pins='VCC VIN_LDO1 VLDO1 FB_LDO1 THRESHOLD FB_LDO2 VLDO2 VINLDO2/3 VLDO3 RESET EN_LDO2 EN_LDO3 FB_DCDC2 PGND2 L2 VINDCDC1/2 L1 PGND1 FB_DCDC1 EN_DCDC1 EN_DCDC2 EN_LDO1 MODE AGND EP',
   rows=f'iout_dcdc1_mA|5|//1000|1|recommended operating conditions\niout_dcdc2_mA|5|//{b}|1|recommended operating conditions\nldo3_V|8|/{v}/|1|fixed') for n,f,b,v in (('TPS65053','1 A and 0.6 A','600','1.3'),('TPS650531','1 A each','1000','1.2'),('TPS650532','1 A each','1000','1.5'))},
 summary='2.5-6 V input supply with two synchronous step-down converters of {f}, 2.25 MHz, two adjustable linear regulators of 0.4 and 0.2 A, one fixed one of 0.2 A, reset generator, separate enables',
 rows='''vin_V|5|2.5//6|1|VINDCDC1/2
vin_abs_max_V|5|-0.3//7|1|all pins but EN_LDO1
vin_ldo_V|5|1.5//6.5|1|linear regulator inputs
tj_max_C|6|-40//125|1|recommended operating conditions
quiescent_uA|7|/32/40|1|both converters on, not switching, regulators off
shutdown_uA|7|/9/12|1|all off
uvlo_V|7|/1.8/2|1|VCC, falling or rising not stated
reference_V|8|/600/|0.001|FB_DCDC1, FB_DCDC2
ldo_reference_V|8|/1/|1|FB_LDO1, FB_LDO2
switch_high_side_mohm|7|/280/630|1|input 3.6 V
switch_low_side_mohm|7|/220/450|1|input 3.6 V
current_limit_A|7|1.19/1.4/1.65|1|converter 1|type:peak (high side)
ldo_dropout_mV|8|//280|1|400 mA out of the first, 200 mA out of the others, input 1.8 V
clock_kHz|8|2.025/2.25/2.475|1000|
tsd_C|7|/150/|1|20 C hysteresis; 140 C printed for the regulators
'''+theta(6,'31.4 29.0 8.2 0.3 8.2 1.6'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ; no setting pin','p. 8 oscillator frequency'),output_setting=divider(.6,'p. 22 eq. 4',3.3,100,'R1','R2')),
 gaps=[NO_ON,('vout_V','0.6 V up to the input voltage, no upper figure in volts')])
# --- batch 23: the LM267x SIMPLE SWITCHER parts not yet held, three older National step-down parts, LM2660, BQ25890 and BQ25892
base.DRAWN['KTW0007B'] |= {'lm2670':40,'lm2673':36,'lm2677':34}; base.DRAWN['NHM0014A'] |= {'lm2670':41,'lm2673':37,'lm2677':35}
def _lm26x(name,iout,pins5,kinds):
    """The parts of base.big26 for one more member: fifth pin and seventh pin by the member, thermal rows on p. 5."""
    q = base.big26(name,iout,(6,5,5,6),kinds,lambda v:{})
    for d in q.values():
        d['pins'] = d['pins'].replace('NC;FB;ON/OFF',pins5)
        d['rows'] = d['rows'].replace('theta_ja_K_W|4|','theta_ja_K_W|5|')
    return q
_k3 = dict(S='ADJ 3.3 5.0 12',SD='ADJ',T='ADJ')
_sync = '\nsync_range_kHz|{}|280//400|1|external clock at SYNC|text'
F['lm2670'] = fam(family='LM2670 (fixed 3.3, 5, 12 V and adjustable)',parts=_lm26x('LM2670',3,'SYNC;FB;ON/OFF',_k3),
 summary=base._s26.format(3,'0.15','ON/OFF pin, synchronisation input'),
 rows=base.rows26(3,5,('/0.15/0.17','0.29'),'current_limit_A|6|3.8/4.5/5.25|1|25 C; 3.6 to 5.4 A from -40 to 125 C|type:peak (switch), pulse by pulse')+base._on26+_sync.format(1),
 equations=dict(clock_setting=base._c26(6,225,280),output_setting=base._e26(25,11.23,14.8)),gaps=base._g26,notes=['A part number with X after the package letters is the same part on a reel.'])
F['lm2673'] = fam(family='LM2673 (fixed 3.3, 5, 12 V and adjustable)',parts=_lm26x('LM2673',5,'Current_adjust;FB;SS',_k3),
 summary=base._s26.format(5,'0.12','resistor-set current limit and soft-start pin').replace('5 A non','3 A non'),
 rows=base.rows26(5,5,('/0.12/0.14','0.225'),"""current_limit_A|6|5.5/6.3/7.6|1|R_ADJ 5.6 kohm, 25 C; 5.3 to 8.1 A from -40 to 125 C|type:peak (switch), pulse by pulse
current_limit_adjust_V|6|1.181/1.21/1.229|1|Current_adjust pin, 25 C
soft_start_uA|6|/3.7/6.9|1|out of SS; limit from -40 to 125 C
soft_start_threshold_V|6|0.53/0.63/0.74|1|switching starts; limits from -40 to 125 C"""),
 equations=dict(clock_setting=base._c26(6,225,280),output_setting=base._e26(22,11.23,14.8),
  current_limit_setting=dict(expr='I_CL = 37125/R_ADJ (A, ohm)',src='ds',loc='p. 6 note 1',check='R_ADJ 5.6 kohm: 37125/5600 = 6.63 A (computed); the table gives 6.3 A typ')),gaps=base._g26,notes=['A part number with X after the package letters is the same part on a reel.'])
F['lm2673']['rows'] = F['lm2673']['rows'].replace('iout_max_A|5|//5|1|load range of the output specification, from 100 mA','iout_max_A|1|//3|1|title of the sheet; its characteristics table prints 5 A as the load range')
F['lm2677'] = fam(family='LM2677 (fixed 3.3, 5, 12 V and adjustable)',parts=_lm26x('LM2677',5,'SYNC;FB;ON/OFF',_k3),
 summary=base._s26.format(5,'0.12','ON/OFF pin, synchronisation input'),
 rows=base.rows26(5,5,('/0.12/0.14','0.225'),'current_limit_A|6|6.1/7/8.3|1|25 C; 5.75 to 8.75 A from -40 to 125 C|type:peak (switch), pulse by pulse')+base._on26+_sync.format(1),
 equations=dict(clock_setting=base._c26(6,225,280),output_setting=base._e26(20,11.2,14.8)),gaps=base._g26,notes=['A part number with X after the package letters is the same part on a reel.'])
def _lm71(n,iout,half,lim,ron,extra=''):
    amp = {500:'0.5',1000:'1'}[iout]; span_ = '20 mA to 500 mA' if iout==500 else '20 mA to 1 A'
    vs = {'3.3':(3.3,'5|3.251/3.3/3.35','3.201 to 3.399',8),'5.0':(5,'5|4.925/5/5.075','4.85 to 5.15',8),'12':(12,'5|11.82/12/12.18','11.64 to 12.36',15)}
    def rows(v):
        if v=='ADJ': return f'vin_V|6|8//40|1|full load; 6.5 V and up for {half}\nreference_V|6|1.192/1.21/1.228|1|25 C, {span_}; 1.174 to 1.246 V from -40 to 125 C\nfb_bias_nA|6|/85/|1|VFB 1.3 V'
        o,val,wide,low = vs[v]
        return f'vin_V|5|{low}//40|1|full load'+(f'; 6.5 V and up for {half}' if low==8 else '')+f'\noutput_V|{val}|1|25 C, {span_}; {wide} V from -40 to 125 C'
    parts = {}
    for v in ('ADJ','3.3','5.0','12'):
        o = {} if v=='ADJ' else dict(vout=vs[v][0])
        parts[f'{n}M-{v}/NOPB'] = dict(pkg='D8',pins='CB SS SYNC FB ON/OFF GND VIN VSW',rows=rows(v)+'\ntheta_ja_K_W|4|/105/|1|SOIC-8 with about 1 in2 of copper',**o)
    parts[f'{n}N-ADJ/NOPB'] = dict(pkg=None,pkgname='PDIP-8 (P, R-PDIP-T8)',body=[9.59,6.35,5.08],nolands='through-hole package',pins='CB SS SYNC FB ON/OFF GND VIN VSW',rows=rows('ADJ')+'\ntheta_ja_K_W|4|/95/|1|PDIP-8 with about 1 in2 of copper')
    return dict(family=f'{n} (fixed 3.3, 5, 12 V and adjustable)',parts=parts,
     summary=f'8-40 V input, {amp} A non-synchronous (external Schottky) step-down converter with an integrated 0.25 ohm high-side switch, 260 kHz fixed frequency with synchronisation input, internal voltage-mode compensation, {{out}}, ON/OFF and soft start pins',
     rows=f"""vin_abs_max_V|4|//45|1|supply voltage
iout_max_A|5|{'//500|0.001' if iout==500 else '//1|1'}|load range of the output specification
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|junction temperature
clock_kHz|6|225/260/275|1|typical at 25 C, limits -40 to 125 C
current_limit_A|6|{lim}|type:peak (switch), pulse by pulse
switch_high_side_mohm|6|{ron}
quiescent_uA|6|/2.5/3.6|1000|not switching
shutdown_uA|6|/50/100|1|ON/OFF 0 V, 25 C; 150 max from -40 to 125 C
duty_max_pct|6|/95/|1|
en_high_V|6|/1.4/2|1|ON/OFF, limit for on over temperature
en_low_V|6|0.8//|1|ON/OFF, limit for off over temperature
enable_pullup_uA|6|7/20/37|1|out of ON/OFF at 0 V
sync_range_kHz|6|//400|1|external clock at SYNC, which has to be above the internal frequency; printed in the TYP column
soft_start_threshold_V|6|0.53/0.63/0.73|1|limits from -40 to 125 C
soft_start_current_uA|6|1.5/4.5/6.9|1|limits from -40 to 125 C""",
     equations=dict(clock_setting=base._c26(6,225,275),output_setting=dict(expr='ADJ: V_OUT = 1.21 V*(1 + R2/R1), R1 from FB to ground, 240 ohm to 1.5 kohm, R2 from V_OUT to FB; fixed versions: FB to the output capacitor',src='ds',loc='p. 21',check='R1 1 kohm, R2 15.53 kohm: 1.21*16.53 = 20.0 V (computed); the example of the sheet asks for 20 V')),
     gaps=base._g26,notes=['A part number with X after the package letters is the same part on a reel.'])
F['lm2671'] = fam(**_lm71('LM2671',500,'0.25 A','0.62/0.8/1.2|1|25 C; 0.575 to 1.25 A from -40 to 125 C','/0.25/0.4|1000|0.5 A, 25 C; 0.6 ohm max from -40 to 125 C'))
F['lm2672'] = fam(**_lm71('LM2672',1000,'0.5 A','1.25/1.55/2.1|1|25 C; 1.2 to 2.2 A from -40 to 125 C','/0.25/0.3|1000|1 A, 25 C; 0.5 ohm max from -40 to 125 C'))
base.DRAWN['D0008A'] |= {'lm2671':37,'lm2672':35,'lm2660':26}
F['lm2660'] = fam(family='LM2660',
 parts={'LM2660MX/NOPB':dict(pkg='D8',rows='theta_ja_K_W|4|/170/|1|board not stated'),'LM2660MM/NOPB':dict(pkg='DGK',rows='theta_ja_K_W|4|/250/|1|board not stated')},
 summary='1.5-5.5 V input unregulated charge pump, inverter or doubler, 100 mA, 5 or 40 kHz by a pin',
 rows="""vin_V|5|1.5//5.5|1|inverter with LV at ground; from 3.5 V with LV open, from 2.5 V as a doubler
iout_max_A|5|100//|0.001|output current, a guaranteed minimum
tj_max_C|4|-40//85|1|recommended operating conditions
output_resistance_ohm|5|/6.5/10|1|100 mA
quiescent_uA|5|/1/3|1000|no load, LV open, FC at V+; 0.12 typ, 0.5 max mA with FC open
clock_kHz|5|20/40/|1|output switches, FC at V+; 2.5 min, 5 typ with FC open
oscillator_kHz|5|40/80/|1|FC at V+""",
 literal=span(5,40,'typical values of the two settings of FC','p. 5 switching frequency'),
 equations=dict(clock_setting=dict(expr='FC open: 5 kHz; FC at V+: 40 kHz, half of the oscillator frequency; a capacitor at OSC lowers it',src='ds',loc='p. 5 switching frequency, p. 9',set_by='pin',check='FC at V+: 40 kHz'),
  output_setting=dict(expr='Inverter: V_OUT = -(V+) + I_L*R_OUT; doubler: V_OUT = 2*V+ - I_L*R_OUT; unregulated',src='ds',loc='p. 5 output resistance',check='inverter, V+ 5 V, 100 mA in 6.5 ohm: -4.35 V (computed)')),
 gaps=[NO_ON,('reference_V','the output is not set by a divider at a feedback pin'),('vout_V','the output follows the input'),('current_limit_A','a charge pump without a stated current limit')])
for _q in F['lm2660']['parts'].values(): _q['pins'] = 'FC CAP+ GND CAP- OUT LV OSC V+'
F['lm2651'] = fam(family='LM2651 (fixed 3.3 V and adjustable)',
 parts={'LM2651MTCX-ADJ/NOPB':dict(pkg='PW16',rows='reference_V|5|1.2/1.238/1.263|1|0.9 A; limits over temperature'),
  'LM2651MTCX-3.3/NOPB':dict(pkg='PW16',vout=3.3,rows='output_V|5|3.201/3.3/3.399|1|0.9 A; limits over temperature')},
 summary='4-14 V input, 1.5 A synchronous step-down converter with integrated 75 mohm switches, 300 kHz fixed frequency, current mode with a sleep mode at light load, external compensation, {out}, soft start and shutdown pin',
 rows="""vin_V|4|4//14|1|recommended operating conditions
vin_abs_max_V|4|//15|1|
iout_max_A|5|//1.5|1|load range of the regulation figures; title of the sheet
tj_max_C|4|-40//125|1|absolute maximum ratings table
quiescent_uA|5|/1.6/2|1000|typ at 25 C, max over temperature
shutdown_uA|5|/7/12|1|25 C; 20 max over temperature
switch_high_side_mohm|6|/75/130|1|either switch, max over temperature; 110 typ with the bond wires
switch_low_side_mohm|6|/75/130|1|either switch, max over temperature; 110 typ with the bond wires
uvlo_rising_V|6|/3.8/3.95|1|max over temperature
current_limit_A|6|1.55/2/2.6|1|VIN 5 V; limits over temperature|type:peak (high side)
clock_kHz|6|255/300/345|1|VIN 4 V; limits over temperature
duty_max_pct|6|92/95/|1|VIN 4 V
error_amp_gm_uS|6|/1250/|1|
soft_start_current_uA|6|7/11/14|1|limits over temperature
tsd_C|7|/165/|1|
"""+theta(4,'97.3 29.9 43.1 1.8 42.4 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 300 kHz typ (255 to 345 kHz); no setting pin','p. 6 oscillator frequency'),output_setting={**divider(1.238,'p. 14 eq. 6',2.5,10,'R1','R2'),'expr':'Adjustable version: V_OUT = 1.238 V*(1 + R1/R2), R1 from the output to FB, R2 to ground. Fixed version: FB goes to the output'}),
 gaps=[NO_ON,('reference_V','fixed output version: the divider is inside; the adjustable version has 1.238 V')])
for _q in F['lm2651']['parts'].values(): _q['pins'] = 'SW SW VIN VIN VIN VCB AVIN SD(SS) FB COMP NC AGND AGND PGND PGND PGND'
F['lm2738'] = fam(family='LM2738',
 parts={f'LM2738{o}{k}/NOPB':dict(pkg=p,m=m,pins='BOOST VIN VCC EN GND FB GND SW EP',rows=f'clock_kHz|5|{c}|1000|\nduty_max_pct|5|/{d}/|1|150 mA\nduty_min_pct|5|/{e}/|1|\n'+theta(5,t),equations=dict(clock_setting=fixed(f'Fixed by the version, {m}','p. 5 switching frequency')))
  for o,m,c,d,e in (('X','1.6 MHz','1.28/1.6/1.92','92','7.5'),('Y','550 kHz','0.364/0.55/0.676','95','2')) for k,p,t in (('MY','DGN','45.9 44.6 13.2 0.5 13.2 5.8'),('SD','NGQ','50.3 54.2 31.4 4.8 31.2 4'))},
 summary='3-20 V input, 1.5 A non-synchronous (external Schottky) step-down converter with an integrated 250 mohm high-side switch, {m} fixed frequency, current mode with internal compensation, 0.8 V reference',
 rows="""vin_V|4|3//20|1|recommended operating conditions
vin_abs_max_V|4|-0.5//24|1|VIN, VCC
sw_abs_max_V|4|-0.5//24|1|SW
iout_max_A|1|//1.5|1|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.784/0.800/0.816|1|
uvlo_rising_V|5|/2.7/2.9|1|VIN
uvlo_falling_V|5|2/2.3/|1|VIN
switch_high_side_mohm|5|/250/500|1|0.4 A, 3 V from BOOST to SW
current_limit_A|5|2/2.9/|1|VIN 3 V|type:peak (high side)
quiescent_uA|5|/1.9/|1000|not switching; switching 1.9 typ, 3 max mA
shutdown_uA|5|/400/|0.001|EN at 0 V
tsd_C|4|//165|1|""",
 equations=dict(clock_setting=fixed('Fixed by the version, 1.6 MHz (X) or 550 kHz (Y)','p. 5 switching frequency'),output_setting=divider(.8,'p. 18 eq. 22 and 23',3.3,10,'R1','R2')),
 gaps=[NO_ON,('vout_V','0.8 V and up; no upper figure in volts')])
F['lm2743'] = fam(family='LM2743',parts={'LM2743MTCX/NOPB':dict(pkg='PW14',pins='BOOT LG PGND SGND VCC PWGD ISEN EAO SS/TRACK FB FREQ SD PGND HG',rows='')},
 summary='1-16 V power input, 3-6 V supply, synchronous step-down controller for external N-channel transistors, 50 kHz to 1 MHz by a resistor, voltage mode with external compensation, 0.6 V reference, current limit by the low-side transistor, tracking, power good',
 rows="""vin_V|4|3//6|1|VCC, the control supply; the power input is separate
vin_abs_max_V|4|-0.3//7|1|VCC
vin_power_V|1|1//16|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.588/0.6/0.612|1|
quiescent_uA|5|1/1.5/2.1|1000|VCC 3.3 V, 600 kHz
shutdown_uA|5|/110/185|1|VCC 3.3 V, SD at 0 V
uvlo_rising_V|5|/2.76/|1|VCC
uvlo_falling_V|5|/2.42/|1|VCC
clock_kHz|5|475/600/725|1|RFADJ 45.74 kohm
limit_current_uA|5|25/40/55|1|ISEN, trip point
soft_start_current_uA|5|7/10/14|1|SS/TRACK
drv_high_pull_up_ohm|5|/3/|1|HG
drv_high_pull_down_ohm|5|/2/|1|HG
drv_low_pull_up_ohm|5|/3/|1|LG
drv_low_pull_down_ohm|5|/2/|1|LG
duty_max_pct|5|/80/|1|300 kHz; 73 at 1 MHz
error_amp_gbw_MHz|5|/9/|1|
"""+theta(4,'107.9 33.7 50.7 1.8 50 -'),
 literal=span(50,1000,'by the resistor at FREQ, 702.1 to 24.91 kohm','p. 5 oscillator, p. 11'),
 equations=dict(clock_setting=_dcr('RFADJ = -5.93 + 3.06*1e7/f + 0.24*1e12/f^2 (kohm, Hz), from FREQ to ground','p. 11 eq. 3','300 kHz: 98.7 kohm (computed), as in the characteristics table'),
  output_setting=divider(.6,'p. 11 eq. 2',1.2,10,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr='R_CS = R_DS(on),hot*I_LIM/25 uA, from ISEN to the switch node; the text asks for the least trip current, 25 uA, and equation 9 prints the typical 40 uA',src='ds',loc='p. 16 eq. 9',check='10 mohm hot, 10 A: 4 kohm (computed), 2.5 kohm with the 40 uA of equation 9')),
 gaps=[_fet,NO_ON,('current_limit_A','set by the resistor at ISEN and the low-side transistor, see limit_current_uA'),('vout_V','0.6 V and up; no upper figure in the tables')])
F['bq25890'] = fam(family='BQ25890',cls='charger',
 parts={n+'RTWR':dict(RTW,landsloc='p. 68 land pattern RTW',m=m,pins=f'VBUS {p} STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID {l} EP',rows='') for n,p,l,m in (('BQ25890','D+ D-','DSEL','detection and high-voltage adapter handshake at D+ and D-'),('BQ25892','PSEL PG','NC','source selection by a pin'))},
 summary='3.9-14 V input, 5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 4.55-5.55 V 2.45 A boost out of the battery, {m}, set over I2C',
 rows=reg895(9,10,11)+"""icharge_max_A|9|//5|1|recommended operating conditions; register range 0 to 5056 mA in 64 mA steps
rds_on_in_mohm|11|/27/44|1|reverse blocking switch, VBUS to PMID, TJ -40 to 125 C
switch_high_side_mohm|11|/27/47|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|11|/16/28|1|SW to GND, TJ -40 to 125 C
ilim_gain_V|12|320/355/390|1|input current limit times RILIM, 1.5 A
clock_kHz|13|1.32//1.68|1000|digital clock and PWM switching frequency; 1.5 MHz nominal
tj_reg_C|12|/120/|1|REG08[1:0] = 11, junction temperature regulation
tsd_C|12|/160/|1|30 C hysteresis
"""+theta(10,'31.8 27.9 8.7 0.3 8.7 2.0'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz nominal; no setting pin','p. 13 and p. 5'),
  charge_current=noset('I_CHG = 64 mA*n, n the seven bits REG04[6:0] (I2C register), up to 5056 mA; input current limit 355 V/R_ILIM at most','p. 11 fast charge current, p. 12 K_ILIM','n = 79: 5056 mA')),
 gaps=[*BY_REGISTER,('current_limit_A','the sheet gives no peak limit of the converter switches')])
# --- batch 24: National PowerWise and SIMPLE SWITCHER step-down parts, LM25116 and LM25117
F['lm2653'] = fam(family='LM2653',parts={'LM2653MTCX-ADJ/NOPB':dict(pkg='PW16',pins='SW SW VIN VIN VIN VCB AVIN SD(SS) FB COMP PGOOD LDELAY AGND PGND PGND PGND',rows='')},
 summary='4-14 V input, 1.5 A synchronous step-down converter with integrated 75 mohm switches, 300 kHz fixed frequency, current mode with a sleep mode at light load, external compensation, 1.238 V reference, power good, soft start and shutdown pin',
 rows='''vin_V|2|4//14|1|operating ratings
vin_abs_max_V|2|//15|1|
iout_max_A|2|//1.5|1|load range of the regulation figures; title of the sheet
tj_max_C|2|-40//125|1|absolute maximum ratings table
theta_ja_K_W|2|/140/|1|no heat sinking, worst case|text
reference_V|2|1.200/1.238/1.263|1|0.9 A; limits over temperature
uvlo_rising_V|2|/3.8/3.95|1|max over temperature
current_limit_A|2|1.55/2.0/2.60|1|VIN 5 V, output 2.5 V; limits over temperature|type:peak (high side)
quiescent_uA|3|/1.7/2.0|1000|max over temperature
shutdown_uA|3|/7/12|1|25 C; 20 max over temperature
switch_high_side_mohm|3|/75/130|1|either switch; 110 typ with the bond wires
switch_low_side_mohm|3|/75/130|1|either switch; 110 typ with the bond wires
error_amp_gm_uS|3|/1250/|1|
clock_kHz|3|255/300/345|1|VIN 4 V; limits over temperature
duty_max_pct|3|92/95/|1|VIN 4 V
soft_start_current_uA|3|7/11/14|1|limits over temperature
tsd_C|4|/165/|1|''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 300 kHz typ (255 to 345 kHz); no setting pin','p. 3 oscillator frequency'),output_setting=divider(1.238,'p. 11',2.5,10,'R1','R2')),
 gaps=[NO_ON,('vout_V','1.238 V and up; no upper figure in the tables')])
F['lm2854'] = fam(family='LM2854',
 parts={f'LM2854MHX-{k}/NOPB':dict(pkg='PWP16',m=m,pins='NC PGND PGND PGND PVIN PVIN PVIN NC NC AVIN EN SW SW SS AGND FB EP',rows=f'clock_kHz|5|{c}|1|',equations=dict(clock_setting=fixed(f'Fixed by the version, {m}','p. 5 switching frequency')))
  for k,m,c in (('500','500 kHz','400/525/580'),('1000','1 MHz','800/1050/1160'))},
 summary='2.95-5.5 V input, 4 A synchronous step-down converter with integrated 35 mohm switches, {m} fixed frequency, voltage mode with external compensation, 0.8 V reference, soft start pin',
 rows='''vin_V|4|2.95//5.5|1|recommended operating conditions, PVIN and AVIN
vin_abs_max_V|4|-0.3//6|1|
sw_abs_max_V|4|-0.3//6|1|SW
iout_max_A|1|//4|1|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
reference_V|5|0.790/0.8/0.808|1|
uvlo_rising_V|5|/2.6/2.95|1|AVIN
switch_high_side_mohm|5|/35/65|1|4 A
switch_low_side_mohm|5|/34/65|1|4 A
soft_start_current_uA|5|/2/|1|
current_limit_A|5|4.5/6/6.7|1||type:peak (high side)
quiescent_uA|5|/1.7/3|1000|not switching
shutdown_uA|5|/230/500|1|EN at 0 V
en_rising_V|5|0.8/1.23/1.65|1|
tsd_C|5|/165/|1|10 C hysteresis
'''+theta(4,'38.4 27.6 17.1 1.5 16.9 1.3'),
 equations=dict(clock_setting=fixed('Fixed by the version, 500 kHz or 1 MHz','p. 5 switching frequency'),output_setting=divider(.8,'p. 15 eq. 11',1.8,10,'R_FB1','R_FB2')),
 gaps=[NO_ON,('vout_V','0.8 V up to the input voltage, no upper figure in volts')])
F['lm2853'] = fam(family='LM2853',
 parts={f'LM2853MH-{v}/NOPB':dict(pkg='PWP14A',vout=float(v),pins='AVIN EN SGND SS NC PVIN PVIN SW SW PGND PGND NC NC SNS EP',rows=f'output_V|5|{r}|1|over line and temperature') for v,r in (('1.2','1.1730/1.2/1.227'),('1.5','1.4663/1.5/1.5337'),('1.8','1.7595/1.8/1.8405'),('2.5','2.4437/2.5/2.5563'),('3.3','3.2257/3.3/3.3743'))},
 summary='3-5.5 V input (power input from 1.5 V), 3 A synchronous step-down converter with integrated 40/32 mohm switches, {out}, 550 kHz, voltage mode with the compensation inside, soft start by a capacitor',
 rows='''vin_V|4|1.5//5.5|1|PVIN; the control supply AVIN is separate
avin_V|4|3//5.5|1|AVIN
vin_abs_max_V|4|-0.3//6|1|AVIN, PVIN, SW
iout_max_A|1|//3|1|title of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/38/|1|board not stated in the sheet
uvlo_rising_V|5|/2.47/3|1|AVIN
switch_high_side_mohm|5|/40/120|1|3 A
switch_low_side_mohm|5|/32/100|1|3 A
soft_start_resistance_kohm|5|/450/|1|inside, with the capacitor at SS
current_limit_A|5|3.6/5/|1||type:peak (high side)
quiescent_uA|5|/0.85/2|1000|not switching
shutdown_uA|5|/12/50|1|EN at 0 V
clock_kHz|5|325/550/725|1|
tsd_C|5|/165/|1|10 C hysteresis''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 550 kHz typ; no setting pin','p. 5 switching frequency'),output_setting=dict(expr='Fixed by the version: SNS goes to the output, the divider of 432 kohm is inside',src='ds',loc='p. 5 voltage tolerance and sense pin resistance',check='LM2853MH-1.8: 1.8 V')),
 gaps=[NO_ON,('reference_V','fixed output version; the sheet gives the output voltage, not the reference behind the divider')])
def _lm201(slug,amps,limit,ron,theta_,pages,clock,mode,pin16,rows='',lit=None,vref='0.788/0.8/0.812',shut='90'):
    """LM201xx: a 16-pin family of one pin-out, with SYNC or RT at pin 16."""
    n = slug.upper(); a,o,e,d,t = pages   # abs/operating, table, enable row, divider, thermal
    ck,eq = clock
    F[slug] = fam(family=n,parts={f'{n}MHX/NOPB':dict(pkg='PWP16',pins=f'SS/TRK FB PGOOD COMP NC PVIN PVIN SW SW PGND PGND EN VCC AVIN AGND {pin16} EP',rows='')},
     summary=f'2.95-5.5 V input, {amps} A synchronous step-down converter with integrated switches, {mode}, peak current mode with external compensation, 0.8 V reference, soft start or tracking, power good, adjustable input lockout',
     rows=f'''vin_V|{a}|2.95//5.5|1|AVIN, PVIN, operating ratings
vin_abs_max_V|{a}|-0.3//6|1|AVIN, PVIN
iout_max_A|1|//{amps}|1|title of the sheet|text
tj_max_C|{a}|-40//125|1|operating ratings
reference_V|{o}|{vref}|1|VIN 2.95 to 5.5 V
current_limit_A|{o}|{limit}|1|VIN 3.3 V|type:peak
switch_high_side_mohm|{o}|{ron[0]}|1|3.5 A
switch_low_side_mohm|{o}|{ron[1]}|1|3.5 A
quiescent_uA|{o}|/3.5/6|1000|not switching
shutdown_uA|{o}|/{shut}/180|1|EN at 0 V
uvlo_rising_V|{o}|2.45/2.7/2.95|1|VIN
soft_start_current_uA|{o}|2/4.5/7|1|SS/TRK at 0 V
{ck}
duty_max_pct|{o}|/85/|1|no load
on_time_min_ns|{o}|/100/|1|
en_rising_V|{e}|1.08/1.18/1.28|1|
error_amp_gm_uS|{e}|450/510/600|1|
tsd_C|{t}|/160/|1|
{theta_}{rows}''',
     equations=dict(clock_setting=eq,output_setting=divider(.8,d,1.2,10,'R_FB1','R_FB2')),**(dict(literal=lit) if lit else {}),
     gaps=[('vout_V','0.8 V up to near the input voltage by the duty cycle limit; no range in the tables')])
_s201 = dict(expr='Without a clock at SYNC: 410 kHz typ; a clock at SYNC of 500 kHz to 1.5 MHz sets the frequency',src='ds',set_by='pin',check='SYNC at ground: 410 kHz')
_r3 = ('/36/55','/32/52'); _r6 = ('/20/27','/16/23')
_lm201('lm20133',3,'4.7/5.2/5.7',_r3,'theta_ja_K_W|4|/38/|1|2 x 2 inch board of 4 layers|text',(3,4,4,'p. 16',4),('clock_kHz|4|360/410/460|1|no external clock',{**_s201,'loc':'p. 4 oscillator, p. 1 features'}),'410 kHz or 500 kHz to 1.5 MHz by an external clock','SYNC',lit=span(410,1500,'free running, and the highest external clock','p. 4 oscillator frequency and maximum external SYNC frequency'))
_lm201('lm20136',6,'7.65/8.5/9.35',_r6,'theta_ja_K_W|4|/25/|1|2 x 2 inch board of 4 layers|text',(3,3,4,'p. 18',4),('clock_kHz|3|360/410/460|1|SYNC static',{**_s201,'loc':'p. 3 oscillator, p. 1 features'}),'410 kHz or 500 kHz to 1.5 MHz by an external clock','SYNC',lit=span(410,1500,'free running, and the highest external clock','p. 3 oscillator frequency and maximum SYNC frequency'),shut='75')
_lm201('lm20143',3,'4.3/4.8/5.3',_r3,theta(4,'39.3 20.3 9.9 0.6 9.9 12.1'),(4,5,5,'p. 20',5),('clock_kHz|5|1350/1500/1650|1|RT 49.9 kohm; 450/510/570 with 249 kohm',_dcr('R_T = 154750/f - 55 (kohm, kHz), from RT to ground','p. 21 eq. 10','1500 kHz: 48.2 kohm (computed); the table has 49.9 kohm')),'500 kHz to 1.5 MHz by a resistor','RT',lit=span(500,1500,'by the resistor at RT','p. 1 features, p. 21'))
_lm201('lm20146',6,'7.35/8.5/9.35',_r6,'theta_ja_K_W|4|/25/|1|2 x 2 inch board of 4 layers|text',(3,3,4,'p. 16 eq. 7',4),('clock_kHz|3|675/750/825|1|RT 49.9 kohm; 225/260/290 with 249 kohm',_dcr('R_T = 78000/f - 55 (kohm, kHz), from RT to ground','p. 16 eq. 8','750 kHz: 49 kohm (computed); the table has 49.9 kohm')),'250 to 750 kHz by a resistor','RT',lit=span(250,750,'by the resistor at RT','p. 1 features'),vref='0.788/0.8/0.81',shut='75')
F['lm21215'] = fam(family='LM21215',
 parts={'LM21215MHX/NOPB':dict(pkg=None,pkgname='HTSSOP-20 (PWP0020AA)',body=[6.5,4.4,1.1],pins='ILIM SS/TRK EN AVIN PVIN PVIN PVIN PGND PGND PGND SW SW SW SW SW SW PGOOD COMP FB AGND EP',rows='')},
 summary='2.95-5.5 V input, 12 A synchronous step-down converter with integrated 7/4.3 mohm switches, 500 kHz fixed frequency, voltage mode with external compensation, 0.6 V reference, current limit by a resistor, soft start or tracking, power good',
 rows='''vin_V|4|2.95//5.5|1|operating ratings, PVIN and AVIN
vin_abs_max_V|4|-0.3//6|1|PVIN, AVIN
iout_max_A|1|//12|1|title of the sheet|text
tj_max_C|4|-40//125|1|operating ratings
theta_ja_K_W|4|/24/|1|board with twelve vias under the pad
reference_V|4|/0.6/|1|+/-1 % over temperature
switch_high_side_mohm|4|/7/9.0|1|12 A
switch_low_side_mohm|4|/4.3/6.0|1|12 A
current_limit_A|4|16.5/20/23.5|1|RILIM 16.5 kohm; 10 typ with 41.3 kohm|type:peak (high side)
quiescent_uA|4|/1.5/3|1000|not switching
shutdown_uA|4|/50/70|1|EN at 0 V
uvlo_rising_V|5|2.45/2.7/2.95|1|AVIN
soft_start_current_uA|5|1.3/1.9/2.5|1|SS/TRK
clock_kHz|5|475/500/525|1|
on_time_min_ns|5|/140/|1|high side
error_amp_gbw_MHz|5|/11/|1|
en_rising_V|5|1.20/1.35/1.45|1|
tsd_C|5|/165/|1|''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ (475 to 525 kHz); no setting pin','p. 5 switching frequency'),output_setting=divider(.6,'p. 17 eq. 2',1.2,10,'R_FB1','R_FB2')),
 gaps=[('vout_V','0.6 V up to the input voltage, no upper figure in volts')])
F['lm21305'] = fam(family='LM21305',nolands=OUTLINE_ONLY,
 parts={'LM21305SQ/NOPB':dict(pkg=None,pkgname='WQFN-28 (RSG)',body=[5,5,.8],pins='PVIN PVIN SW SW SW SW PGND PGND PGND PGND COMP PGOOD FB AGND EN FREQ AGND AGND AGND AGND 2V5 AVIN AVIN AGND 5V0 CBOOT PVIN PVIN EP',rows='')},
 summary='3-18 V input, 5 A synchronous step-down converter with integrated 44/22 mohm switches, 300 kHz to 1.5 MHz by a resistor or an external clock, peak current mode with external compensation, 0.598 V reference, power good',
 rows='''vin_V|5|3//18|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|PVIN, AVIN, SW
iout_max_A|1|//5|1|title of the sheet|text
tj_max_C|5|-40//125|1|recommended operating conditions
reference_V|6|0.588/0.598/0.608|1|
switch_high_side_mohm|6|/44/|1|5 A
switch_low_side_mohm|6|/22/|1|5 A
current_limit_A|6|5.9/7/7.87|1||type:peak (high side)
current_limit_valley_A|6|5.9/8/10.2|1|low side
quiescent_uA|6|/9/9.7|1000|18 V, not switching
shutdown_uA|6|/1/4.1|1|18 V; 0.1 typ, 2 max at 5 V
uvlo_rising_V|6|2.84/2.93/2.987|1|AVIN
uvlo_falling_V|6|2.66/2.73/2.83|1|AVIN
error_amp_gm_uS|6|/2400/|1|
clock_kHz|7|695/750/795|1|RFRQ 61.9 kohm
soft_start_ms|7|1.41/2.7/4.15|1|internal, 10 to 90 %
on_time_min_ns|7|/70/|1|1.5 MHz
off_time_min_ns|7|/50/|1|
tsd_C|7|/160/|1|10 C hysteresis
'''+theta(6,'36.9 22 9.9 0.2 9.8 2.1'),
 literal=span(300,1500,'typical, by the resistor at FREQ, 167.5 to 28.4 kohm','p. 7 oscillator frequency'),
 equations=dict(clock_setting=dict(expr='By the resistor from FREQ to AGND, points of the table: 28.4 kohm 1500 kHz, 61.9 kohm 750 kHz, 167.5 kohm 300 kHz; the rest only in a curve',src='ds',loc='p. 7 oscillator frequency, p. 9 Fig. 12',set_by='resistor',check='61.9 kohm: 750 kHz (table)'),output_setting=divider(.598,'p. 19 eq. 7',1.8,10,'R_FB1','R_FB2')),
 gaps=[('vout_V','0.598 V and up; no upper figure in the tables')])
F['lm25116'] = fam(family='LM25116',
 parts={'LM25116MHX/NOPB':dict(pkg='PWP20',pins='VIN UVLO RT/SYNC EN RAMP AGND SS FB COMP VOUT DEMB CS CSG PGND LO VCC VCCX HB HO SW EP',rows='')},
 summary='6-42 V input synchronous step-down controller for two external N-channel transistors, emulated peak current mode, 50 kHz to 1 MHz by a resistor, synchronizable, 1.215 V reference, 1.215 to 36 V output, external compensation, diode emulation',
 rows='''vin_V|5|6//42|1|recommended operating conditions
vin_abs_max_V|5|-0.3//45|1|VIN
sw_abs_max_V|5|-3//45|1|SW and CS
vout_V|1|1.215//36|1|feature list|text
tj_max_C|5|-40//125|1|recommended operating conditions
quiescent_uA|6|/4.6/6.5|1000|VCCX 0 V; 1 mA typ with VCCX at 5 V
shutdown_uA|6|/1/10|1|EN 0 V
vcc_V|6|7.1/7.4/7.7|1|
vcc_uvlo_V|6|4.3/4.5/4.7|1|VCC rising, 0.2 V hysteresis
uvlo_threshold_V|6|1.17/1.215/1.262|1|UVLO rising, 0.1 V hysteresis
soft_start_current_uA|7|8/11/14|1|SS 0 V
reference_V|7|1.195/1.215/1.231|1|FB connected to COMP
ea_gbw_MHz|7|/3/|1|unity gain bandwidth
clock_kHz|7|180/200/220|1|RT 16 kohm; 535 typ (480 to 590) at 5 kohm
current_sense_threshold_mV|7|94/110/126|1|VCCX 0 V, RAMP 0 V; 122 typ (105 to 139) with VCCX at 5 V
on_time_min_ns|7|/100/|1|HO, VIN 42 V, C_RAMP 50 pF
gate_high_source_A|8|/1/|1|HO at 0 V
gate_high_sink_A|8|/2.2/|1|HO at VCC
gate_low_source_A|8|/1.8/|1|LO at 0 V
gate_low_sink_A|8|/3.5/|1|LO at VCC
tsd_C|8|/170/|1|rising
'''+theta(6,'40.6 20.9 17.7 0.5 17.4 1.7'),
 literal=span(50,1000,'by the resistor at RT/SYNC; up to 750 kHz with VCC below 6 V','p. 3 RT/SYNC pin, p. 16'),
 equations=dict(clock_setting=_dcr('R_T = (1/f_SW - 450 ns)/284 pF','p. 16 eq. 1','250 kHz: 3.55 us/284 pF = 12.5 kohm, as printed on p. 23'),output_setting=divider(1.215,'p. 26 eq. 24',5,1.21,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr='I_LIM = V_CS(TH)/R_S, V_CS(TH) 110 mV typ, for the low-side current sampled before the high-side switch turns on plus the emulated ramp',src='ds',loc='p. 7 cycle-by-cycle sense voltage threshold, p. 24',check='10 mohm: 11 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),_fet])
F['lm25117'] = fam(family='LM25117',
 parts={'LM25117PMHX/NOPB':dict(pkg='PWP20',pins='UVLO DEMB RES SS RT AGND VCCDIS FB COMP CM RAMP CS CSG PGND LO VCC SW HO HB VIN EP',rows='theta_ja_K_W|6|/40/|1|HTSSOP\ntheta_jc_top_K_W|6|/4/|1|HTSSOP'),
  'LM25117PSQX/NOPB':dict(pkg='RTW',pins='DEMB RES SS RT AGND NC VCCDIS FB COMP CM RAMP CS CSG PGND LO VCC NC SW HO HB NC VIN NC UVLO EP',rows='theta_ja_K_W|6|/40/|1|WQFN\ntheta_jc_top_K_W|6|/6/|1|WQFN')},
 summary='4.5-42 V input synchronous step-down controller for external N-channel transistors, 50 to 750 kHz by a resistor, 0.8 V reference, emulated peak current mode, current monitor output, hiccup current limit, optional diode emulation',
 rows='''vin_V|6|4.5//42|1|recommended operating conditions
vin_abs_max_V|5|-0.3//45|1|VIN
sw_abs_max_V|5|-3.0//45|1|SW
tj_max_C|6|-40//125|1|recommended operating conditions
quiescent_uA|7|/4.8/6.2|1000|SS at 0 V
shutdown_uA|7|/16/40|1|UVLO at 0 V
vcc_V|7|6.85/7.6/8.2|1|no load
vcc_uvlo_V|7|3.75/4.0/4.15|1|VCC rising
uvlo_threshold_V|7|1.22/1.25/1.29|1|UVLO rising
soft_start_current_uA|7|7/10/12|1|SS at 0 V
reference_V|7|788/800/812|0.001|
ea_gbw_MHz|7|/3/|1|unity gain bandwidth
clock_kHz|7|180/200/220|1|RT 25 kohm; 480 typ (430 to 530) at 10 kohm
on_time_min_ns|7|/100/|1|HO, VIN 42 V
current_sense_threshold_mV|8|106/120/135|1|CSG to CS
gate_high_source_A|8|/2.2/|1|HO
gate_high_sink_A|8|/3.3/|1|HO
gate_low_source_A|8|/2.5/|1|LO
gate_low_sink_A|8|/3.3/|1|LO
tsd_C|8|/165/|1|''',
 literal=span(50,750,'programmable range','p. 1 features'),
 equations=dict(clock_setting=_dcr('R_T = 5.2e9/f_SW - 948 ohm (f_SW in Hz) from RT to AGND','p. 15 eq. 3','200 kHz: 25.1 kohm (computed)'),output_setting=divider(.8,'p. 30',3.3,1.05,'R_FB2','R_FB1'),
  current_limit_setting=noset('Peak current: I = 120 mV/R_S between CS and CSG (cycle by cycle), less half the ripple for the output current','p. 8 current limit threshold','10 mohm: 12 A peak (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),_fet,('vout_V','0.8 V and up; no upper figure in the tables')])
# --- batch 25: the 42 V and 48 V sisters of the LM5574, LM5017, LM5085, LM5088, LM5141 and LM5148, more bq246xx and bq2419x/2429x chargers
for _s,_v,_p,_i in (('bq24616',5,6,16),('bq24618',4.7,8,17)):
    _n = _s[-2:]
    F[_s] = fam(family=f'BQ246{_n}',cls='charger',
     parts={f'BQ246{_n}RGER':dict(pkg='RGE',pins='ACN ACP ACDRV CE STAT1 TS TTC PG STAT2 VREF ISET1 VFB SRN SRP ISET2 ACSET GND REGN LODRV PH HIDRV BTST BATDRV VCC EP',rows='')},
     summary=f'{_v}-28 V input step-down battery charge controller with power path selection and input current limit, 1 to 6 lithium cells, 600 kHz, '+('reduced current and voltage when hot or cold, ' if _n=='16' else '')+'external N-channel transistors, charge current by a sense resistor and a control voltage',
     rows=f'''vin_V|{_p}|{_v}//28|1|VCC operating range
vin_abs_max_V|{_p-1 if _n=='16' else 6}|-0.3//33|1|VCC
sw_abs_max_V|{_p-1 if _n=='16' else 6}|-2//36|1|PH
vin_ovp_V|{_p+(2 if _n=='16' else 1)}|31.04/32/32.96|1|VCC rising
vreg_V|3|2.1//26|1|battery voltage, by the divider at VFB|text
reference_V|{_p}|/2.1/|1|VFB regulation{', normal temperature; 2.05 and 2.025 in the two warm ranges at TS' if _n=='16' else ''}; accuracy 0.5 % at TJ 0 to 85 C, 0.7 % at -40 to 125 C
charge_sense_mV|{_p}|//100|1|SRP to SRN, fast charge; accuracy 3 % at 40 mV
icharge_max_A|3|//10|1|maximum battery charging current, device comparison table|text
kiset_A_V|{_p}|/5/|1|charge current per volt at ISET1, sense resistor 10 mohm
kiset_pre_A_V|{_p}|/1/|1|precharge and termination current per volt at ISET2, sense resistor 10 mohm
iset_max_V|{_p}|//2|1|ISET1, ISET2 and ACSET range
vprecharge_fb_V|{_p+1}|1.534/1.55/1.566|1|VFB pin, rising, precharge to fast charge
recharge_drop_fb_V|{_p+1}|35/50/65|0.001|VFB pin, below the regulated 2.1 V
uvlo_rising_V|{_p+1}|3.65/3.85/4|1|VCC rising
charge_enable_vcc_V|{_p+1}|/4.35/4.5|1|VCC rising, resume charge
quiescent_uA|{_p}|/2/5|1000|into VCC, ACP and ACN, charge done
battery_leakage_uA|{_p}|//15|1|out of the battery, VCC below it
clock_kHz|{10 if _n=='16' else 11}|510/600/690|1|
ramp_vin_ratio|{10 if _n=='16' else 11}|/7/|0.01|PWM ramp height over VCC, printed as 7 %|text
drv_high_pull_up_ohm|{9 if _n=='16' else 11}|/3.3/6|1|HIDRV
drv_high_pull_down_ohm|{9 if _n=='16' else 11}|/1/1.3|1|HIDRV
drv_low_pull_up_ohm|{10 if _n=='16' else 11}|/4.1/7|1|LODRV
drv_low_pull_down_ohm|{10 if _n=='16' else 11}|/1/1.4|1|LODRV
dead_time_ns|{10 if _n=='16' else 11}|/30/|1|no load at the drivers
regn_V|{9 if _n=='16' else 10}|5.7/6/6.3|1|VCC above 10 V
tsd_C|{8 if _n=='16' else 9}|/145/|1|15 C hysteresis
tj_max_C|{5 if _n=='16' else 7}|0//125|1|recommended operating conditions
'''+theta(6 if _n=='16' else 7,'43 54.3 20 0.6 19 4'),
     equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ (510 to 690 kHz); no setting pin',f'p. {10 if _n=="16" else 11} PWM switching frequency'),
      charge_current=noset('I_CHARGE = V_ISET1/(20*R_SR), V_ISET1 0 to 2 V',f'p. {_i} eq. 2','V_ISET1 2 V, R_SR 10 mohm: 10 A, as printed'),
      precharge_current=noset('I_PRECHARGE = V_ISET2/(100*R_SR); the termination current follows the same pin',f'p. {_i} eq. 4, K_TERM in the table','V_ISET2 1 V, R_SR 10 mohm: 1 A, as K_ISET2'),
      input_current=noset('I_DPM = V_ACSET/(20*R_AC)',f'p. {_i} eq. 3','V_ACSET 2 V, R_AC 10 mohm: 10 A, as K_ACSET'),
      output_setting=noset('V_BAT = 2.1 V*(1 + R2/R1), R2 from VFB to the battery, R1 from VFB to ground',f'p. {_i} eq. 1','R1 100 kohm, R2 500 kohm: 12.6 V (computed)')),
     gaps=[('prog_gain_V','the current follows a control voltage and the sense resistor, see kiset_A_V and the equation'),('iprecharge_ratio','set apart from the fast charge current at ISET2, see kiset_pre_A_V'),
      ('iterm_ratio','set apart from the fast charge current at ISET2, see kiset_pre_A_V'),*BY_DIVIDER])
F['lm25575'] = fam(family='LM25575',pad='EP',parts={'LM25575MH/NOPB':dict(pkg='PWP16',pins=_h16+' EP',rows='')},
 summary='6-42 V input, 1.5 A step-down converter with an integrated 330 mohm switch and an external diode, 50 kHz to 1 MHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, HTSSOP-16',
 **lm557(1.5,'/330/660','','current_limit_A|6|1.8/2.1/2.5|1|RAMP at 0 V|type:peak',9,theta(5,'38.4 21.8 15.6 0.5 - -')+'\npsi_jb_K_W|5|/16.4/|1|JEDEC board\ntheta_jc_bot_K_W|6|/1.5/|1|JEDEC board',42,45,1000,1,'1.18/1.225/1.27','425/485/525','7/10/13',70,(5,5,6,7,11,7)))
F['lm25574'] = fam(family='LM25574',parts={'LM25574MT/NOPB':dict(pkg='PW16',pins=_h16,rows='')},
 summary='6-42 V input, 0.5 A step-down converter with an integrated 750 mohm switch and an external diode, 50 kHz to 1 MHz by a resistor, emulated current mode, synchronisation, external soft start, 1.225 V reference, TSSOP-16',
 **lm557(0.5,'/750/1500','','current_limit_A|6|0.6/0.7/0.8|1|RAMP at 0 V|type:peak',10,theta(5,'95 32 55 1.2 54 -'),42,45,1000,1,'1.17/1.225/1.28','425/485/525','7/10/14',85,(5,5,6,7,12,6)))
for _s,_g in (('lm25574','p. 1 description, p. 10 overview'),('lm25575','p. 1 features, p. 9 overview')):
    F[_s]['rows'] = re.sub(r'clock_range_kHz[^\n]*\n','',F[_s]['rows']); F[_s]['literal'] = span(50,1000,'by the resistor at RT',_g)
F['lm25575']['rows'] = F['lm25575']['rows'].replace('off_time_min_ns|7|','off_time_min_ns|6|').replace('on_time_min_ns|7|','on_time_min_ns|6|')
for _s,_i,_l,_a,_e,_t in (('lm25017',650,'0.7/1.02/1.3',5,6,0),('lm25019',100,'0.150/0.270/0.370',4,6,1)):
    _q = lambda p,t: theta(_a,t) if not _t else theta(_a,' '.join(x if k!=3 else '-' for k,x in enumerate(t.split())))+f'\npsi_jt_K_W|5|/{t.split()[3]}/|1|board not stated in the sheet'
    F[_s] = fam(family=_s.upper(),pad='EP',parts={f'{_s.upper()}{a}/NOPB':dict(pkg=p,pins='RTN VIN UVLO RON FB VCC BST SW EP',f=f,rows=_q(p,t)) for a,p,f,t in (('MR','DDA8','HSOIC-8','41.1 37.3 30.6 6.7 24.4 2.4'),('SD','NGU','WSON-8','41.3 34.7 19.1 0.3 19.2 3.2'))},
     summary=f'7.5-48 V input, {_i} mA synchronous step-down converter with integrated 0.8 ohm and 0.45 ohm switches, constant on-time without loop compensation, up to 1 MHz by a resistor, input undervoltage lockout pin, 1.225 V reference, '+'{f}',
     rows=f'''vin_V|{_a}|7.5//48|1|recommended operating conditions
vin_abs_max_V|{_a}|-0.3//53|1|VIN, UVLO to RTN
iout_max_A|1|//{_i}|0.001|title of the sheet|text
tj_max_C|{_a}|-40//125|1|recommended operating conditions
quiescent_uA|6|/1.75/|1000|not switching, FB at 3 V
shutdown_uA|6|/50/225|1|UVLO at 0 V
vcc_uvlo_rising_V|6|4.15/4.5/4.9|1|VCC rising
switch_high_side_mohm|6|/0.8/1.8|1000|{'100' if _t else '200'} mA
switch_low_side_mohm|6|/0.45/1|1000|200 mA
current_limit_A|6|{'150/270/370|0.001' if _t else '0.7/1.02/1.3|1'}||type:peak
reference_V|6|1.2/1.225/1.25|1|trip point for switch on
en_threshold_V|6|1.19/1.225/1.26|1|UVLO rising
on_time_ns|6|188/250/336|1|VIN 48 V, 100 kohm at RON
on_time_min_ns|11|/100/|1|lowest on-time the sheet recommends, for proper current limit|text
off_time_min_ns|7|/144/|1|FB at 0 V
tsd_C|6|/165/|1|
''',
     equations=cot('f = V_OUT/(9e-11*R_ON) (Hz, V, ohm), R_ON from VIN to RON, in continuous conduction','p. 10 eq. 1',10,237,10/(9e-11*237e3)/1e3,divider(1.225,'p. 10 eq. 2',10,1,top='R_FB2',low='R_FB1')),
     gaps=nocot())
F['lm25085'] = fam(family='LM25085',
 parts={'LM25085MMX/NOPB':dict(pkg='DGK',pins='ADJ RT FB GND ISEN PGATE VCC VIN',rows=theta(4,'153 52.5 71.9 4.6 70.8 -')),
  'LM25085MYX/NOPB':dict(pkg='DGN',pins='ADJ RT FB GND ISEN PGATE VCC VIN EP',rows=theta(4,'54.1 49.1 26.7 1.3 26.5 3.6')),
  'LM25085SDX/NOPB':dict(pkg='NGQ',pins='ADJ RT FB GND ISEN PGATE VCC VIN EP',rows=theta(4,'44.8 39.4 11.6 0.3 11.6 5.0'))},
 summary='4.5-42 V input step-down controller for one external P-channel transistor and a diode, constant on-time set by a resistor, to 1 MHz, 1.25 V reference, current limit on the on-resistance or a sense resistor',
 rows='''vin_V|4|4.5//42|1|recommended operating conditions
vin_abs_max_V|4|-0.3//45|1|VIN
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/1.25/1.75|1000|FB 1.4 V, not switching
shutdown_uA|5|/175/300|1|RT at 0 V
uvlo_rising_V|5|/3.8/|1|VCC (below VIN) increasing
limit_set_current_uA|5|32/40/48|1|ADJ
on_time_ns|5|560/720/870|1|VIN 24 V, RT 100 kohm; 415 typ at 42 V
on_time_min_ns|5|55/140/235|1|in current limit, VIN 24 V, 25 mV overdrive
reference_V|5|1.225/1.25/1.275|1|
gate_source_A|5|/1.75/|1|VIN 12 V
gate_sink_A|5|/1.5/|1|VIN 12 V
tsd_C|6|/170/|1|''',
 equations=dict(clock_setting=dict(expr='t_ON = 1.45e-7*(R_T + 1.4)/(V_IN - 1.56 V + R_T/3167) + 50 ns (R_T in kohm, from VIN to RT), f = V_OUT/(V_IN*t_ON)',src='ds',loc='p. 12 eq. 3 and 4',set_by='resistor',check='R_T 100 kohm, 24 V: 704 ns (computed; 720 ns typ in the table)'),
  output_setting=divider(1.25,'p. 12 eq. 2',5,3.4,'R_FB2','R_FB1'),
  current_limit_setting=dict(F['lm5085']['equations']['current_limit_setting'],loc='p. 13 eq. 8, p. 14 eq. 9')),
 gaps=[_fet,('vout_V','no range in the tables of the sheet'),*nocot('1 MHz')])
F['lm25088'] = fam(family='LM25088',
 parts={f'LM25088MHX-{n}/NOPB':dict(pkg='PWP16',pins=f'VIN EN SS RAMP RT/SYNC GND COMP FB OUT {p} CSG CS SW HG BOOT VCC EP',m=m,rows='') for n,p,m in ((1,'DITH','frequency dithering'),(2,'RES','hiccup restart timer'))},
 summary='4.5-42 V input step-down controller for one external high-side N-channel transistor and a diode, 50 kHz to 1 MHz by a resistor, 1.205 V reference, emulated peak current mode control with a sense resistor, {m}',
 rows='''vin_V|5|4.5//42|1|recommended operating conditions
vin_abs_max_V|5|//45|1|VIN
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/40/|1|
theta_jc_bot_K_W|5|/6/|1|
quiescent_uA|6|/3.2/4.5|1000|operating, FB 1.3 V
shutdown_uA|6|/14/24|1|EN at 0 V
uvlo_rising_V|6|3.7/4/4.2|1|VCC rising
soft_start_current_uA|6|8/11/13|1|SS
reference_V|6|1.187/1.205/1.223|1|FB at COMP
on_time_min_ns|6|/55/|1|HG, VIN 36 V
off_time_min_ns|6|185/280/365|1|forced off time of HG
clock_kHz|6|180/200/220|1|RT 31.6 kohm
clock_11k3_kHz|6|430/500/565|1|RT 11.3 kohm
current_sense_threshold_mV|7|112/120/136|1|CS to CSG, RAMP at 0 V
gate_source_A|7|/1.5/|1|HG
gate_sink_A|7|/2/|1|HG
tsd_C|7|/165/|1|''',
 literal=span(50,1000,'recommended','p. 3 RT pin and p. 10'),
 equations=dict(clock_setting=dict(F['lm5088']['equations']['clock_setting'],loc='p. 11 eq. 1'),
  output_setting=dict(F['lm5088']['equations']['output_setting'],loc='p. 10 block diagram, p. 12 error amplifier'),
  current_limit_setting=F['lm5088']['equations']['current_limit_setting']),
 gaps=[*_outside])
F['lm25141'] = fam(family='LM25141',pad='AGND',
 parts={'LM25141RGER':dict(pkg='RGE',pins='DEMB VDDA AGND RT DITH OSC LOL LO PGND VCC HB SW HO HOL VIN VCCX VOUT CS FB COMP PG SS EN RES EP',rows='')},
 summary='3.8-42 V input synchronous step-down controller for external N-channel transistors, 2.2 MHz or 440 kHz by a pin with trimming by a resistor, 3.3 V, 5 V or 1.5 to 15 V by a divider, peak current mode with a shunt, 75 mV current limit threshold, gate drivers with separate source and sink pins',
 rows='''vin_V|5|3.8//42|1|recommended operating conditions
vin_abs_max_V|4|-0.3//47|1|VIN, SW
vout_V|5|1.5//15|1|VOUT and CS, recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'34.1 36.8 12.1 0.5 12.2 2.9')+'''
shutdown_uA|6|/10/12.5|1|EN at 0 V, VIN 8 to 18 V
quiescent_uA|6|/35/45|1|standby, output in regulation, no load, not switching, FB at VDDA
uvlo_rising_V|6|3.25/3.4/3.55|1|VCC
vcc_V|6|4.75/5/5.25|1|VIN 6 to 18 V, to 75 mA
current_sense_threshold_mV|6|68/75/82|1|CS to VOUT
current_sense_gain_V_V|6|11.4/12/12.6|1|
output_3v3_V|6|3.273/3.3/3.327|1|FB at VDDA, VIN 3.8 to 42 V
output_5v_V|6|4.96/5.0/5.04|1|FB at ground, VIN 5.5 to 42 V
reference_V|6|1.193/1.2/1.207|1|FB
drv_high_source_A|7|/3.25/|1|HO
drv_high_sink_A|7|/4.25/|1|HOL
drv_low_source_A|7|/3.25/|1|LO
drv_low_sink_A|7|/4.25/|1|LOL
soft_start_current_uA|8|16/22/28|1|SS
tsd_C|8|/175/|1|
clock_kHz|8|2100/2200/2300|1|OSC at VDDA
clock_low_kHz|8|420/440/460|1|OSC at ground
on_time_min_ns|8|/45/66|1|
off_time_min_ns|8|//100|1|''',
 literal=span(300,2530,'300 to 500 kHz with OSC at ground, 1800 to 2530 kHz with OSC at VDDA; nothing between','p. 14 table 1'),
 equations=dict(clock_setting=dict(expr='OSC at VDDA: 2.2 MHz, R_T = (1/f - 0.0216)/0.0086 (kohm, MHz); OSC at ground: 440 kHz, R_T = (1/f - 1.38e-5)/4.5e-5 (kohm, kHz); R_T from RT to ground, or RT open for the nominal value',src='ds',loc='p. 13 eq. 1, p. 14 eq. 2',set_by='pin',check=f'2.2 MHz: {(1/2.2-.0216)/.0086:.1f} kohm, 440 kHz: {(1/440-1.38e-5)/4.5e-5:.1f} kohm (computed), 50.18 and 50.1 in the table'),
  output_setting=dict(expr='FB at VDDA: 3.3 V; FB at ground: 5 V; with a divider R_FB2 = (V_OUT/1.2 V - 1)*R_FB1, R_FB2 from the output to FB, R_FB1 (10 to 20 kohm) from FB to ground',src='ds',loc='p. 16 eq. 4',check='V_OUT 12 V, R_FB1 10 kohm: 90 kohm (computed)'),
  current_limit_setting=noset('Peak inductor current = 75 mV/R_SENSE between CS and VOUT','p. 6 current limit threshold','9 mohm: 8.3 A (computed)')),
 gaps=[_fet,_outside[0]])
F['lm25148'] = fam(family='LM25148',pad='AGND',
 parts={'LM25148RGYR':dict(pkg='RGYF',pins='NC NC CNFG RT EXTCOMP FB AGND VDDA VCC PGND LO VIN HO SW CBOOT VCCX PG/SYNCOUT PFM/SYNC EN ISNS+ VOUT NC NC NC EP',rows='')},
 summary='3.5-42 V input synchronous step-down controller for external N-channel transistors, output 0.8 to 36 V, 100 kHz to 2.2 MHz by a resistor, peak current mode with a shunt or inductor sensing, 0.8 V reference or 3.3, 5 and 12 V by a resistor, 9.5 uA sleep current, dual random spread spectrum, two devices can be paralleled',
 rows=f'''vin_V|5|3.5//42|1|recommended operating conditions
vin_abs_max_V|5|-0.3//47|1|VIN to PGND
vout_V|5|0.8//36|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
{theta(6,'37.3 32 15.5 1.2 15.5 5.6')}
shutdown_uA|6|/2.3/3.8|1|EN at 0 V
standby_uA|6|/124/|1|not switching, EN 0.5 to 1 V
quiescent_uA|6|/9.5/19.7|1|sleep, output 3.3 V in regulation, no load
uvlo_rising_V|6|3.3/3.4/3.5|1|VCC
reference_V|6|795/800/808|0.001|
clock_kHz|7|1.98/2.2/2.42|1000|RT 9.09 kohm, VIN 12 V; 0.22 MHz with 97.6 kohm
on_time_min_ns|7|/50/|1|
off_time_min_ns|7|/90/|1|
limit_threshold_mV|8|49/60/73|1|ISNS+ to VOUT, peak
drv_high_source_A|8|/2.2/|1|HO
drv_high_sink_A|8|/3.2/|1|HO
drv_low_source_A|8|/2.2/|1|LO
drv_low_sink_A|8|/3.2/|1|LO
soft_start_ms|8|1.9/3/4.6|1|internal''',
 literal=span(100,2200,'by the resistor at RT','p. 1 front page, p. 16 switching frequency'),
 equations=dict(clock_setting=_dcr('R_T = (1e6/f - 53)/45 (kohm, kHz)','p. 16 eq. 3','2200 kHz: 8.9 kohm (computed), the table has 9.09'),
  output_setting={**divider(.8,'p. 18 eq. 5',5,10,'R_FB1','R_FB2'),'expr':'V_OUT = 0.8 V*(1 + R_FB1/R_FB2), R_FB1 from the output to FB, R_FB2 to ground; or FB to VDDA for 3.3 V, 24.9 kohm to VDDA for 5 V, 49.9 kohm for 12 V'},
  current_limit_setting=noset('R_S = 60 mV/(I_OUT(CL) + dI_L/2), between ISNS+ and VOUT','p. 19 eq. 9','5 mohm: 12 A peak (computed)')),gaps=[_fet])
_r241 = lambda ich,hs,ls,pre,vr:f'''vin_V|6|3.9//17|1|recommended operating conditions
vin_abs_max_V|5|-2//22|1|VBUS
sw_abs_max_V|5|-2//20|1|SW
iin_max_A|6|//3|1|recommended operating conditions
vreg_V|{vr}|3.504//4.400|1|register range in 16 mV steps; accuracy 0.5 %|text
icharge_max_A|6|//{ich}|1|recommended operating conditions
iterm_A|{pre}|128//2048|0.001|register range|text
vprecharge_V|7|2.8/3.0/3.1|1|precharge to fast charge, REG04[1] = 1
recharge_drop_V|7|/100/|0.001|below the regulated voltage, REG04[0] = 0
quiescent_uA|6|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|6|//5|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|6|/32/55|1|no VBUS, battery switch on, -40 to 85 C; 12 typ, 20 max with it off
rds_on_in_mohm|7|/23/38|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|7|{hs}|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|7|{ls}|1|SW to PGND, TJ -40 to 125 C
rds_on_bat_mohm|7|/12/20|1|SYS to BAT, TJ -40 to 125 C
ilim_gain_V|8|435/485/530|1|input current limit times RILIM, 1.5 A
current_limit_A|8|5.3/7/|1|high-side switch|type:peak
clock_kHz|8|1300/1500/1700|1|
tj_reg_C|8|/120/|1|REG06[1:0] = 11, junction temperature regulation
tsd_C|8|/160/|1|30 C hysteresis
tj_max_C|6|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(6,'32.2 29.8 9.1 0.3 9.1 2.2')
F['bq24190'] = fam(family='bq24190 and bq24192',cls='charger',
 parts={f'BQ2419{v}RGER':dict(pkg='RGEH',m=m,pins=f'VBUS {a} STAT SCL SDA INT OTG CE ILIM TS1 TS2 BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows=r)
  for v,m,a,r in (('0','USB input detection','D+ D-','iprecharge_A|31|128//2048|0.001|register range|text'),('2','input source selection by a pin','PSEL PG','iprecharge_A|31|128//2048|0.001|register range|text'),
   ('2I','input source selection by a pin, 4.112 V and 1.024 A by default','PSEL PG','iprecharge_A|3|//640|0.001|largest precharge current, device comparison table|text'))},
 summary='3.9-17 V input, 4.5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 5 V 1.3 A boost out of the battery, {m}, set over I2C',
 rows=_r241('4.5','/27/45','/32/48',31,32)+'\nuvlo_rising_V|7|3.6//|1|VBUS rising, for active I2C, no battery\nvin_ovp_V|7|17.4/18/|1|VBUS rising',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 8 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2], up to 4544 mA (I2C register); input current limit 485 V/R_ILIM at most','p. 31 charge current control register, p. 8 K_ILIM','n = 24 (011000): 2048 mA')),
 gaps=BY_REGISTER)
F['bq24196'] = fam(family='bq24196',cls='charger',
 parts={'BQ24196RGER':dict(pkg='RGEH',pins='VBUS PSEL PG STAT SCL SDA INT OTG CE ILIM TS1 TS2 BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='3.9-17 V input, 2.5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 5 V 1.3 A boost out of the battery, set over I2C',
 rows=_r241('2.5','/30/48','/35/51',29,30)+'\niprecharge_A|29|128//2048|0.001|register range|text\nuvlo_rising_V|6|3.6//|1|VBUS rising, for active I2C, no battery\nvin_ovp_V|6|17.4/18/|1|VBUS rising',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 8 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2], up to 2496 mA (I2C register); input current limit 485 V/R_ILIM at most','p. 29 charge current control register, p. 8 K_ILIM','n = 24 (default 011000): 2048 mA')),
 gaps=BY_REGISTER)
F['bq24295'] = fam(family='bq24295',cls='charger',
 parts={'BQ24295RGER':dict(pkg='RGEH',pins='VBUS D+ D- STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='3.9-6.2 V input, 3 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 4.55 to 5.5 V boost out of the battery at PMID, USB input detection, set over I2C',
 rows='''vin_V|7|3.9//6.2|1|recommended operating conditions
vin_abs_max_V|6|-2//15|1|VBUS, converter not switching
sw_abs_max_V|6|-2//7|1|SW; 8 V peak for 20 ns
uvlo_rising_V|7|3.6//|1|VBUS rising, for active I2C, no battery
iin_max_A|7|//3|1|recommended operating conditions
isys_max_A|7|//3.5|1|SYS, recommended operating conditions
vreg_V|35|3.504//4.400|1|register range; accuracy 0.5 % at 4.112 and 4.208 V|text
icharge_max_A|7|//3|1|recommended operating conditions; register range 512 to 3008 mA
iprecharge_A|34|128//2048|0.001|register range|text
iterm_A|34|128//2048|0.001|register range|text
vprecharge_V|8|2.8/3.0/3.1|1|precharge to fast charge, REG04[1] = 1
recharge_drop_V|8|/100/|0.001|below the regulated voltage, REG04[0] = 0
quiescent_uA|7|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|7|/5/|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|7|/32/55|1|no VBUS or high-impedance mode, battery switch on, -40 to 85 C
rds_on_in_mohm|8|/28/41|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|8|/39/58|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|8|/61/90|1|SW to PGND, TJ -40 to 125 C
rds_on_bat_mohm|8|/24/35|1|SYS to BAT, TJ -40 to 125 C
ilim_gain_V|8|395/435/475|1|input current limit times RILIM, 1.5 A
current_limit_A|10|5.3/7.5/|1|high-side switch|type:peak
clock_kHz|10|1300/1500/1700|1|
vin_ovp_V|7|6.2//6.6|1|VBUS rising
tj_reg_C|9|/120/|1|REG06[1:0] = 11, junction temperature regulation
tsd_C|9|/160/|1|30 C hysteresis
tj_max_C|8|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(7,'32.2 29.8 9.1 0.3 9.1 2.2'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 10 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2], up to 3008 mA (I2C register); input current limit 435 V/R_ILIM at most','p. 34 charge current control register, p. 8 K_ILIM','n = 8 (default 001000): 1024 mA')),
 gaps=BY_REGISTER)
# --- batch 26: more battery chargers: linear bq2406x and bq2517x, bq25186, bq2530x, the controllers bq24630/640/707/715
F['bq24630'] = fam(family='BQ24630',cls='charger',
 parts={'BQ24630RGER':dict(pkg='RGE',pins='ACN ACP ACDRV CE STAT1 TS TTC PG STAT2 VREF ISET1 VFB SRN SRP ISET2 ACSET GND REGN LODRV PH HIDRV BTST BATDRV VCC EP',rows='')},
 summary='5-28 V input step-down battery charge controller for lithium iron phosphate cells, power path selection and input current limit, 1.8 V feedback, 300 kHz, external N-channel transistors, charge current by a sense resistor and a control voltage',
 rows='''vin_V|5|5//28|1|VCC operating range
vin_abs_max_V|4|-0.3//33|1|VCC
sw_abs_max_V|4|-2//36|1|PH
vin_ovp_V|7|31.04/32/32.96|1|VCC rising
vreg_V|3|1.8//26|1|battery voltage, by the divider at VFB|text
reference_V|5|/1.8/|1|VFB regulation; accuracy 0.5 % at TJ 0 to 125 C, 0.7 % at -40 to 125 C
charge_sense_mV|6|//100|1|SRP to SRN, fast charge; accuracy 3 % at 40 mV
icharge_max_A|3|//10|1|maximum battery charging current, device comparison table|text
kiset_A_V|6|/5/|1|charge current per volt at ISET1, sense resistor 10 mohm
iprecharge_A|6|50/125/200|0.001|sense resistor 10 mohm
kterm_A_V|6|/1/|1|termination current per volt at ISET2, sense resistor 10 mohm
iset_max_V|6|//2|1|ISET1, ISET2 and ACSET range
vprecharge_fb_V|7|0.333/0.35/0.367|1|VFB pin, rising, precharge to fast charge
recharge_drop_fb_V|7|110/125/140|0.001|VFB pin, below the regulated 1.8 V
uvlo_rising_V|6|3.65/3.85/4|1|VCC rising
charge_enable_vcc_V|6|/4.35/4.5|1|VCC rising, resume charge
quiescent_uA|5|/2/5|1000|into VCC, ACP and ACN, charge done
battery_leakage_uA|5|//15|1|out of the battery, VCC below it
clock_kHz|9|255/300/345|1|
ramp_vin_ratio|9|/7/|0.01|PWM ramp height over VCC, printed as 7 %|text
drv_high_pull_up_ohm|9|/3.3/6|1|HIDRV
drv_high_pull_down_ohm|9|/1/1.3|1|HIDRV
drv_low_pull_up_ohm|9|/4.1/7|1|LODRV
drv_low_pull_down_ohm|9|/1/1.4|1|LODRV
dead_time_ns|9|/30/|1|no load at the drivers
regn_V|8|5.7/6/6.3|1|VCC above 10 V
tsd_C|7|/145/|1|15 C hysteresis
tj_max_C|5|0//125|1|recommended operating conditions
'''+theta(5,'43 54.3 20 0.6 19 4'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 300 kHz typ (255 to 345 kHz); no setting pin','p. 9 PWM switching frequency'),
  charge_current=noset('I_CHARGE = V_ISET1/(20*R_SR), V_ISET1 0 to 2 V','p. 15 eq. 2','V_ISET1 2 V, R_SR 10 mohm: 10 A, as printed'),
  termination=noset('I_TERM = V_ISET2/(100*R_SR)','p. 15 eq. 4','V_ISET2 1 V, R_SR 10 mohm: 1 A, as K_TERM'),
  input_current=noset('I_DPM = V_ACSET/(20*R_AC)','p. 15 eq. 3','V_ACSET 2 V, R_AC 10 mohm: 10 A, as K_ACSET'),
  output_setting=noset('V_BAT = 1.8 V*(1 + R2/R1), R2 from VFB to the battery, R1 from VFB to ground','p. 15 eq. 1','R1 100 kohm, R2 300 kohm: 7.2 V (computed)')),
 gaps=[('prog_gain_V','the current follows a control voltage and the sense resistor, see kiset_A_V and the equation'),('iprecharge_ratio','a fixed 1.25 mV across the sense resistor, see iprecharge_A'),
  ('iterm_ratio','set apart from the fast charge current at ISET2, see kterm_A_V'),*BY_DIVIDER])
F['bq24640'] = fam(family='BQ24640',cls='charger',
 parts={'BQ24640RVAR':dict(RVA,landsloc='p. 30 land pattern RVA',pins='VCC CE STAT TS PG VREF ISET VFB SRN SRP GND REGN LODRV PH HIDRV BTST EP',rows='')},
 summary='5-28 V input step-down charge controller for supercapacitors, constant current then constant voltage down to zero volts, 2.1 V feedback, 600 kHz, external N-channel transistors, charge current by a sense resistor and a control voltage',
 rows='''vin_V|5|5//28|1|VCC operating range
vin_abs_max_V|4|-0.3//33|1|VCC
sw_abs_max_V|4|-2//33|1|PH
vin_ovp_V|6|31/32/33|1|VCC rising
reference_V|5|/2.1/|1|VFB regulation; accuracy 0.5 % at TJ 0 to 85 C, 0.7 % at -40 to 125 C
charge_sense_mV|6|//100|1|SRP to SRN; accuracy 3 % at 40 mV
icharge_max_A|12|//10|1|full-scale 100 mV over a 10 mohm sense resistor|text
kiset_A_V|6|/5/|1|charge current per volt at ISET, sense resistor 10 mohm
iset_max_V|6|//2|1|ISET range
uvlo_rising_V|6|3.65/3.85/4|1|VCC rising
charge_enable_vcc_V|6|/4.35/4.5|1|VCC rising, resume charge
quiescent_uA|5|/1/1.5|1000|into VCC, CE low
battery_leakage_uA|5|//15|1|out of the output, VCC below it (sleep)
clock_kHz|7|510/600/690|1|
ramp_vin_ratio|7|/7/|0.01|PWM ramp height over VCC, printed as 7 %|text
drv_high_pull_up_ohm|7|/3.3/6|1|HIDRV
drv_high_pull_down_ohm|7|/1/1.3|1|HIDRV
drv_low_pull_up_ohm|7|/4.1/7|1|LODRV
drv_low_pull_down_ohm|7|/1/1.4|1|LODRV
dead_time_ns|7|/30/|1|no load at the drivers
regn_V|7|5.7/6/6.3|1|VCC above 10 V
tsd_C|6|/145/|1|15 C hysteresis
tj_max_C|5|0//125|1|recommended operating conditions
'''+theta(5,'43.8 81 16 0.6 15.77 4'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 600 kHz typ (510 to 690 kHz); no setting pin','p. 7 PWM switching frequency'),
  charge_current=noset('I_CHARGE = V_ISET/(20*R_SR), V_ISET 0 to 2 V','p. 12 eq. 2','V_ISET 2 V, R_SR 10 mohm: 10 A, as printed'),
  output_setting=noset('V_OUT = 2.1 V*(1 + R2/R1), R2 from VFB to the output, R1 from VFB to ground','p. 12 eq. 1','R1 100 kohm, R2 300 kohm: 8.4 V (computed)')),
 gaps=[('vreg_V','set by the divider at VFB; the sheet prints no range, see reference_V and the equation'),('prog_gain_V','the current follows a control voltage and the sense resistor, see kiset_A_V and the equation'),
  ('iprecharge_ratio','a supercapacitor charger: no precharge phase'),('vprecharge_V','a supercapacitor charger: no precharge phase'),('iterm_ratio','a supercapacitor charger: no termination, it holds the voltage'),
  ('recharge_drop_V','a supercapacitor charger: it does not stop, so there is no recharge threshold'),*BY_DIVIDER[2:]])
F['bq24707'] = fam(family='bq24707 and bq24707A',cls='charger',
 parts={f'BQ24707{a}RGRR':dict(pkg='RGR',m=m,pins='ACN ACP CMPOUT CMPIN ACOK ACDET IOUT SDA SCL ILIM IFAULT SRN SRP GND LODRV REGN BTST HIDRV PHASE VCC EP',rows='') for a,m in (('','adapter detection delay 1.3 s'),('A','adapter detection delay 1.2 ms'))},
 summary='4.5-24 V input step-down battery charge controller for one to four lithium cells, set over SMBus, 750 kHz, external N-channel transistors, an independent comparator, {m}',
 rows='''vin_V|6|4.5//24|1|VCC operating range
vin_abs_max_V|5|-0.3//30|1|VCC
sw_abs_max_V|5|-2//30|1|PHASE
vreg_V|6|1.024//19.2|1|register range
charge_sense_mV|6|0//81.28|1|SRP to SRN
input_sense_mV|6|0//80.64|1|ACP to ACN
sense_gain_V_V|6|/20/|1|IOUT pin over the sense voltage
uvlo_rising_V|7|3.5/3.75/4|1|VCC rising
battery_leakage_uA|7|//15|1|VBAT 16.8 V, VCC below it, TJ 0 to 85 C
quiescent_uA|7|/1.5/3|1000|into VCC, ACP and ACN, charge enabled, not switching, TJ 0 to 85 C
standby_uA|7|/0.5/1|1000|into VCC, ACP and ACN, charge disabled, TJ 0 to 85 C
acok_V|7|2.376/2.4/2.424|1|ACDET rising
regn_V|7|5.5/6/6.5|1|VCC above 6.5 V
clock_kHz|9|600/750/900|1|default; 885 or 615 typ by ChargeOption bits 10 and 9
vprecharge_V|8|2.4/2.5/2.6|1|SRN falling; below it the charge current is held at 0.5 A with 10 mohm
tsd_C|8|/155/|1|20 C hysteresis
drv_high_pull_up_ohm|9|/12/20|1|HIDRV
drv_high_pull_down_ohm|9|/0.65/1.3|1|HIDRV
drv_low_pull_up_ohm|9|/15/25|1|LODRV
drv_low_pull_down_ohm|9|/0.9/1.4|1|LODRV
tj_max_C|5|0//125|1|recommended operating conditions
'''+theta(5,'46.8 56.9 46.6 0.6 15.3 4.4'),
 literal=dict(clock_range_kHz=dict(min=465,max=1100,cond='615 typ to 885 typ over the register settings, with tolerance',src='ds',loc='p. 9 PWM oscillator',method='text')),
 equations=dict(clock_setting=dict(expr='Register: 750 kHz default, 885 kHz with ChargeOption bits [10:9] = 11, 615 kHz with 01',set_by='register',src='ds',loc='p. 9 PWM oscillator',check='default: 600 to 900 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 128 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 21 charge current register','register 1000h: 4096 mA at 10 mohm')),
 gaps=[('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','no ratio: below the battery threshold the current is held at 0.5 A with 10 mohm'),('iterm_ratio','no termination in the chip: the host stops the charge'),
  ('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),*BY_DIVIDER[2:]])
F['bq24715'] = fam(family='bq24715',cls='charger',
 parts={'BQ24715RGRR':dict(pkg='RGR',pins='ACN ACP CMSRC ACDRV ACOK ACDET IOUT SDA SCL CELL BATDRV SRN SRP GND LODRV REGN BTST HIDRV PHASE VCC EP',rows='')},
 summary='6-24 V input step-down battery charge controller for two or three lithium cells with narrow voltage DC power path, set over SMBus, 600 kHz, 800 kHz or 1 MHz, external N-channel transistors and a P-channel battery switch',
 rows='''vin_V|6|6//24|1|VCC operating range
vin_abs_max_V|4|-0.3//30|1|VCC
sw_abs_max_V|4|-2.5//30|1|PHASE
vreg_V|6|4.096//14.5|1|register range
vsys_min_V|6|4.096//14.5|1|register range
charge_sense_mV|6|0//81.28|1|SRP to SRN
input_sense_mV|7|0//80.64|1|ACP to ACN
sense_gain_V_V|7|/40/|1|IOUT pin over the input sense voltage
uvlo_rising_V|7|3/3.2/3.4|1|VCC rising
battery_standby_uA|8|/13.3/20|1|system on the battery, 12.6 V, low power mode, TJ -20 to 85 C; 50 typ, 70 max without it
quiescent_uA|8|/540/700|1|into VCC, ACP, ACN and CMSRC, 20 V, not switching, TJ -20 to 85 C
acok_V|8|2.376/2.4/2.424|1|ACDET rising
vin_ovp_V|8|24/26/28|1|VCC rising
regn_V|7|5.5/6/6.5|1|VCC above 6.5 V
tsd_C|9|/155/|1|20 C hysteresis
drv_high_pull_up_ohm|10|/4/5.5|1|HIDRV
drv_high_pull_down_ohm|10|/0.65/1.3|1|HIDRV
drv_low_pull_up_ohm|10|/4/6.2|1|LODRV
drv_low_pull_down_ohm|10|/0.9/1.4|1|LODRV
tj_max_C|5|-20//125|1|recommended operating conditions
'''+theta(5,'34.6 49.3 12.5 0.5 12.7 1'),
 literal=dict(clock_kHz=dict(min=720,typ=800,max=880,cond='default, printed as 800 kHz with 10 % either way',src='ds',loc='p. 9 PWM oscillator',method='computed'),
  clock_range_kHz=dict(min=540,max=1100,cond='600, 800 and 1000 typ, the three register settings, with 10 % tolerance',src='ds',loc='p. 9 PWM oscillator',method='computed')),
 equations=dict(clock_setting=dict(expr='Register: ChargeOption() bits [9:8] = 00: 600 kHz, 01: 800 kHz (default), 10: 1 MHz',set_by='register',src='ds',loc='p. 9 PWM oscillator, p. 23 charge option register',check='default: 720 to 880 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 128 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 24 charge current register','register 1000h: 4096 mA at 10 mohm')),
 gaps=[('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','below the minimum system voltage the current follows the register up to 384 mA with 10 mohm, no ratio'),('vprecharge_V','the threshold is the minimum system voltage register, see vsys_min_V'),
  ('iterm_ratio','no termination in the chip: the host stops the charge'),('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),
  ('battery_leakage_uA','the sheet gives the battery current only with the system on the battery, see battery_standby_uA'),*BY_DIVIDER[2:]])
F['bq24060'] = fam(family='bq24060, bq24061 and bq24064',cls='charger',linear=True,pad='VSS',
 parts={f'BQ2406{i}DRCR':dict(pkg='DRC',m=m,pins=f'IN TMR STAT1 STAT2 VSS ISET PG {p} BAT OUT EP',rows=f'vin_ovp_V|3|{o}|1|IN rising') for i,p,o,m in
  ((0,'TS','6.2/6.5/7.0','thermistor input, 6.5 V overvoltage threshold'),(1,'CE','6.2/6.5/7.0','enable pin, 6.5 V overvoltage threshold'),(4,'TS','10.2/10.5/11.7','thermistor input, 10.5 V overvoltage threshold'))},
 summary='1 A linear charger for one lithium cell, 4.2 V, 18 V input rating, charge current by a resistor, safety timer, thermal regulation, {m}',
 rows='''vin_V|2|4.35//16.5|1|IN, recommended operating conditions with battery detection working; from 3.5 V without it
vin_abs_max_V|2|-0.3//18|1|IN; up to 26 V for 87 hours at most|text
uvlo_rising_V|3|1.5//3.0|1|IN or OUT rising, power-down threshold
vreg_V|4|/4.20/|1|accuracy 0.5 % at 25 C, 1 % over temperature
icharge_max_A|4|//1000|0.001|output current range
dropout_V|4|//750|0.001|1 A
rprog_kohm|4|0.7//10|1|ISET
vprecharge_V|4|2.8/2.95/3.15|1|battery rising, precharge to fast charge
recharge_drop_V|5|75/100/135|0.001|below the regulated voltage
quiescent_uA|3|/4/6|1000|into IN, charger on, battery 4.5 V
standby_uA|3|/100/200|1|into IN, charger off, IN at 6 V
battery_leakage_uA|3|/1/5|1|after termination, or charger off
tj_reg_C|4|101/112/125|1|the charge current falls to hold this junction temperature
tsd_C|3|/155/|1|20 C hysteresis
tj_max_C|2|0//125|1|recommended operating conditions
theta_ja_K_W|2|/46.87/|1|JEDEC high-K board, 2 x 3 vias
theta_jc_bot_K_W|2|/3.21/|1|printed as theta_JC''',
 literal=dict(prog_gain_V=dict(min=315*2.45,typ=335*2.5,max=355*2.55,cond='charge current times RISET, K(SET) times V(SET), 100 to 1000 mA',src='ds',loc='p. 4 current regulation',method='computed'),
  iprecharge_ratio=dict(typ=.1,cond='250 mV over 2.5 V at ISET',src='ds',loc='p. 4 precharge set voltage',method='computed'),iterm_ratio=dict(typ=.1,cond='250 mV over 2.5 V at ISET',src='ds',loc='p. 5 charge termination set voltage',method='computed')),
 equations=dict(clock_setting=NO_CLOCK,charge_current=noset('I_OUT = K(SET)*V(SET)/R_ISET = 335*2.5 V/R_ISET','p. 4 output current range','R_ISET 1 kohm: 838 mA (computed)')),
 gaps=[('rds_on_mohm','the sheet has only the largest dropout, see dropout_V'),BY_REGISTER[4]])
_r2517 = lambda f:f'''vin_abs_max_V|4|-0.3//{f}|1|IN
icharge_max_A|4|//0.8|1|recommended operating conditions
prog_gain_V|6|270/300/330|1|charge current times RISET, 10 to 800 mA
rprog_kohm|4|0.375//30|1|RISET
uvlo_rising_V|6|3.05/3.09/3.15|1|VIN rising, start of charge; 2.95 typ falling
quiescent_uA|6|/0.45/0.6|1000|VIN 5 V, OUT 3.8 V, charge enabled, no charge current
battery_leakage_uA|6|/0.350/0.8|1|OUT 4.2 V, no input, charge disabled, TJ below 105 C
tj_reg_C|7|/125/|1|the charge current falls to hold this junction temperature
tsd_C|7|/150/|1|rising; 135 falling
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'75.2 93.4 41.8 3.8 41.7 17.0','JEDEC board')
F['bq25170'] = fam(family='BQ25170',cls='charger',linear=True,
 parts={'BQ25170DSGR':dict(pkg='DSG',pins='IN ISET TS GND STAT PG VSET OUT EP',rows='')},
 summary='800 mA linear charger for one lithium-ion or lithium iron phosphate cell, 3-6.6 V input, 30 V input rating, charge voltage 3.5 to 4.4 V and charge current by resistors',
 rows='''vin_V|4|3.0//6.6|1|recommended operating conditions
vreg_V|14|3.50//4.40|1|eight values by the resistor at VSET; accuracy 0.8 % at -40 to 125 C|text
iprecharge_ratio|6|/20/|0.01|of the charge current
iterm_ratio|7|/10/|0.01|of the charge current
vprecharge_V|7|2.7/2.8/3.0|1|OUT rising, lithium-ion setting; 2.0 typ for lithium iron phosphate
recharge_drop_V|7|75/100/125|0.001|below the regulated voltage, lithium-ion setting; 200 mV typ for lithium iron phosphate
standby_uA|6|/190/|1|VIN 5 V, charge terminated
vin_ovp_V|6|6.60/6.75/6.90|1|VIN rising
rds_on_mohm|7|/845/1450|1|400 mA, TJ -40 to 125 C
current_limit_A|7|0.9/1/1.1|1|output
'''+_r2517(30),
 equations=dict(clock_setting=NO_CLOCK,charge_current=noset('I_CHG = K_ISET/R_ISET, K_ISET = 300 A*ohm typ','p. 6 K_ISET','R_ISET 375 ohm: 800 mA, as printed'),
  output_setting=noset('Resistor at VSET: 100 kohm 3.50 V, 82 k 3.60, 62 k 3.70 (lithium iron phosphate); 47 k 4.05, 36 k 4.10, 27 k 4.20, 24 k 4.35, 18 k 4.40 (lithium-ion)','p. 14 table 7-1','27 kohm: 4.20 V')),
 gaps=[BY_REGISTER[4]])
F['bq25173'] = fam(family='BQ25173',cls='charger',linear=True,
 parts={'BQ25173DSGR':dict(pkg='DSG',pins='IN ISET CE GND STAT PG FB OUT EP',rows='')},
 summary='800 mA linear charger for supercapacitors, 3-18 V input, 40 V input rating, output up to 10.5 V by a divider with a 0.8 V reference, charge current by a resistor',
 rows='''vin_V|4|3.0//18|1|recommended operating conditions
vreg_V|4|0//10.5|1|output, recommended operating conditions; by the divider at FB
reference_V|6|/0.8/|1|FB; accuracy 1 % at -40 to 125 C
shutdown_uA|6|/2/4|1|VIN 5 V, CE high
vin_ovp_V|6|18.1/18.4/18.7|1|VIN rising
rds_on_mohm|6|/845/1450|1|400 mA, TJ -40 to 125 C
current_limit_A|6|0.9/1/1.1|1|output
'''+_r2517(40),
 equations=dict(clock_setting=NO_CLOCK,charge_current=noset('I_CHG = K_ISET/R_ISET, K_ISET = 300 A*ohm typ','p. 6 K_ISET','R_ISET 375 ohm: 800 mA, as printed'),
  output_setting=noset('V_REG = 0.8 V*(R_FBT + R_FBB)/R_FBB, R_FBT from OUT to FB, together at most 1 Mohm','p. 12 output voltage equation','R_FBT 604 kohm, R_FBB 301 kohm: 2.41 V (computed), the example of the sheet')),
 gaps=[('vprecharge_V','a supercapacitor charger: no precharge phase'),('iprecharge_ratio','a supercapacitor charger: no precharge phase'),('iterm_ratio','a supercapacitor charger: it holds the voltage without termination'),
  ('recharge_drop_V','a supercapacitor charger: it does not stop, so there is no recharge threshold'),BY_REGISTER[4]])
for _s,_v,_p in (('bq25300','3.582/3.6/3.618|1|VSET open, TJ -40 to 85 C; 4.050 at ground, 4.150 with 51 kohm, 4.200 with 10 kohm','22'),('bq25303j','4.179/4.200/4.221|1|VSET at ground, TJ -40 to 85 C; 4.100 open, 4.350 with 51 kohm, 4.400 with 10 kohm','23')):
    F[_s] = fam(family=_s.upper(),cls='charger',
     parts={f'{_s.upper()}RTER':dict(pkg='RTE',pins='VBUS REGN STAT ICHG POL EN TS NC VSET BAT GND GND SW SW BTST PMID EP',rows='')},
     summary='4.1-17 V input, 3 A standalone switching charger for one lithium cell, 1.2 MHz, integrated switches, charge current by a resistor, charge voltage '+('3.6, 4.05, 4.15 or 4.2 V' if _s=='bq25300' else '4.1, 4.2, 4.35 or 4.4 V')+' by a pin'+('' if _s=='bq25300' else ', reduced charge when cold or hot (JEITA)'),
     rows=f'''vin_V|7|4.1//17|1|recommended operating conditions
icharge_max_A|7|//3|1|output current at SW, recommended operating conditions
vreg_V|9|{_v}
vprecharge_V|9|2.90/3.00/3.10|1|precharge to fast charge
recharge_drop_V|9|110/160/216|0.001|below the regulated voltage
shutdown_uA|8|/3.5/4.25|1|into VBUS at 5 V, charger disabled, VBAT 4 V, TJ -40 to 85 C
vin_ovp_V|8|17.00/17.40/17.80|1|VBUS rising
rds_on_in_mohm|8|/40/65|1|reverse blocking switch, VBUS to PMID
'''+_r2530((7,8,9,10,8))+theta(8,'45.8 48.5 19.0 1.3 19 7.9','JEDEC board'),
     equations=_e2530('p. 10 PWM switching frequency',f'p. {_p} equation, p. 10 K_ICHG','R_ICHG 23.2 kohm: 1.72 A'),
     gaps=_K2530)
    F[_s]['rows'] = F[_s]['rows'].replace('current_limit_A|10|','current_limit_A|9|')
F['bq25303j']['rows'] = F['bq25303j']['rows'].replace('tj_reg_C|10|','tj_reg_C|9|').replace('tsd_C|10|','tsd_C|9|').replace('prog_gain_V|10|36000/40000/44000|1|charge current times RICHG, 1.72 A','prog_gain_V|5|/40,000/|1|charge current times RICHG; the table of this sheet has no row for it|text')
F['bq25303j']['equations']['charge_current']['loc'] = 'p. 23 equation, p. 5 ICHG pin'
for _s in ('bq25300','bq25303j'): F[_s]['rows'] = F[_s]['rows'].replace('/0.17/1.0|','/0.17/1|')
F['bq25303j']['rows'] = F['bq25303j']['rows'].replace('vin_V|7|4.1//17|1|recommended operating conditions','vin_V|8|4.1//17.0|1|operating range, electrical table')
F['tps62825'] = fam(family='TPS62824, TPS62825, TPS62826 and TPS62827',
 parts={f'TPS6282{n}DMQR':dict(pkg='DMQ',pins='EN PG FB GND SW VIN',m=f'{i} A',f=f,out=o,**({'vout':v} if v else {}),
   rows=f'''vin_V|4|{lo}//5.5|1|recommended operating conditions
iout_max_A|4|0//{i}|1|recommended operating conditions
current_limit_A|6|{l}|1|DC|type:peak (high-side switch)
'''+('quiescent_uA|5|/8/|1000|no load, forced PWM' if f=='forced PWM' else 'quiescent_uA|5|/4/10|1|no load, not switching')
   +('\nreference_V|5|594/600/606|0.001|PWM mode\nvout_V|4|0.6//4.0|1|recommended operating conditions' if not v else '\noutput_V|5|'+{3.3:'3.267/3.3/3.333',1.8:'1.78/1.8/1.82'}[v]+'|1|PWM mode'),
   **({'equations':dict(output_setting=noset(f'Fixed {v} V output, the FB pin connects to the output','p. 5, p. 12',f'{v} V typ'))} if v else {}))
  for n,i,lo,l,f,v,o in [(str(k)+s,j,q,l,'forced PWM' if s=='A' else 'pulse skipping at light load',None,'output 0.6 to 4 V by a divider')
     for k,j,q,l in ((4,1,'2.4','1.7/2.1/2.4'),(5,2,'2.4','2.74/3.3/3.9'),(6,3,'2.4','3.7/4.3/5.0'),(7,4,'2.5','4.8/5.6/6.4')) for s in (('A',) if k==4 else ('','A'))]
    +[('533',2,'2.4','2.74/3.3/3.9','pulse skipping at light load',3.3,'3.3 V output'),('518',2,'2.4','2.74/3.3/3.9','pulse skipping at light load',1.8,'1.8 V output')]},
 summary='2.4-5.5 V input, {m} synchronous step-down converter with integrated 26/25 mohm switches, {out}, 2.2 MHz on time that follows VOUT/VIN (DCS-Control), {f}, 100 % duty, power good, 1.5 mm QFN',
 rows='''vin_abs_max_V|4|-0.3//6|1|VIN, FB, EN, PG
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'129.5 103.9 33.1 3.8 - -')+'''
psi_jb_K_W|5|/33.1/|1|JEDEC board
shutdown_uA|5|/0.05/0.5|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|2.1/2.2/2.3|1|VIN falling
tsd_C|5|/150/|1|TJ rising
switch_high_side_mohm|5|/26/|1|
switch_low_side_mohm|5|/25/|1|
clock_kHz|6|/2.2/|1000|1 A, output 1.8 V|note:typical only; set by the on time
''',
 equations=dict(clock_setting=dict(expr='No setting pin: t_on = V_OUT/V_IN*450 ns, about 2.2 MHz in PWM',src='ds',loc='p. 8 eq. 1',set_by='fixed',check='V_IN 5 V, V_OUT 1.8 V: t_on = 162 ns, 1/450 ns = 2222 kHz (computed)'),output_setting=divider(.6,'p. 12 eq. 4',1.8,100)),gaps=[NO_ON,NO_REF])
_r6240 = lambda a,b,d,l1,l2,i1,ref: f'''vin_V|{a}|2.5//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
tj_max_C|{a}|-40//125|1|recommended operating conditions
'''+theta(a,'45.9 64.3 20.4 1.3 20.6 2.8')+f'''
quiescent_uA|5|/32/48|1|both converters on, PFM mode, not switching
quiescent_one_channel_uA|5|/19/29|1|one converter on, PFM mode, not switching
shutdown_uA|5|/1.2/3|1|both off, VIN 3.6 V
uvlo_falling_V|5|/1.5/2.35|1|VIN falling
uvlo_rising_V|5|//2.4|1|VIN rising
switch_high_side_mohm|6|/280/620|1|VIN 3.6 V
switch_low_side_mohm|6|/200/450|1|VIN 3.6 V
current_limit_A|6|{l2}|1|converter 2|type:peak (both switches)
current_limit_1_A|6|{l1}|1|converter 1, both switches
tsd_C|6|/150/|1|
clock_kHz|6|2.0/2.25/2.5|1000|
'''
_o6240 = lambda l: dict(expr='V_OUT1 = 0.6 V*(1 + R11/R12), R11 from V_OUT1 to DEF_1, FB1 at V_OUT1; V_OUT2 = 0.6 V*(1 + R21/R22), R21 from V_OUT2 to ADJ2',src='ds',loc=l,check='360 kohm and 180 kohm: 1.8 V (computed)')
_x6240 = lambda a,b,c: dict(expr=f'Fixed: V_OUT1 {a} V with DEF_1 low, {b} V with DEF_1 high; V_OUT2 {c} V; other values over the one-wire interface',src='ds',loc='p. 3 device options',check=f'V_OUT2 {c} V (table)')
_p6240 = 'ADJ2 MODE/DATA VIN FB1 DEF_1 SW1 EN1 GND EN2 SW2 EP'
F['tps62420'] = fam(family='TPS62420 (adjustable) and TPS62421 (fixed outputs)',
 parts={'TPS62420DRCR':dict(pkg='DRC',pins=_p6240,out='outputs from 0.6 V by dividers or a one-wire interface',rows='reference_V|6|/600/|0.001|\nvout_V|4|0.6//6|1|up to the input voltage|text')},
 summary='2.5-6 V input, dual 600 mA and 1 A synchronous step-down converter with integrated 280/200 mohm switches, 2.25 MHz fixed frequency, {out}, 32 uA quiescent current with both converters on, VSON-10',
 rows=_r6240(4,5,6,'0.85/1.0/1.15','1.19/1.4/1.61',600,6)+'iout_max_A|3|//1000|0.001|converter 2; converter 1 600 mA|text',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ (2 to 2.5 MHz); no setting pin','p. 6 oscillator frequency'),output_setting=_o6240('p. 21 eq. 4 and 5')),gaps=[NO_ON])
F['tps62400'] = fam(family='TPS62400 (adjustable), TPS62401, TPS62402, TPS62403 and TPS62404 (fixed outputs)',
 parts={'TPS62400DRCR':dict(pkg='DRC',pins=_p6240,out='outputs from 0.6 V by dividers or a one-wire interface',rows='reference_V|7|/600/|0.001|\nvout_V|5|0.6//6|1|up to the input voltage|text'),
  **{f'TPS6240{n}DRCR':dict(pkg='DRC',pins=_p6240,vout=c,out=f'fixed outputs of {a} or {b} V and {c} V, also over a one-wire interface',rows=f'output_V|3|/{c}/|1|converter 2, fixed default|text',equations=dict(output_setting=_x6240(a,b,c))) for n,a,b,c in ((1,1.575,1.1,1.8),(2,1.2,1.8,3.3),(3,1.575,1.1,2.8),(4,1.2,1.9,3.3))}},
 summary='2.5-6 V input, dual 400 and 600 mA synchronous step-down converter with integrated 280/200 mohm switches, 2.25 MHz fixed frequency, {out}, 32 uA quiescent current with both converters on, VSON-10',
 rows=_r6240(5,5,6,'0.68/0.8/0.92','0.85/1.0/1.15',400,7)+'iout_max_A|3|//600|0.001|converter 2; converter 1 400 mA|text',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.25 MHz typ (2 to 2.5 MHz); no setting pin','p. 6 oscillator frequency'),output_setting=_o6240('p. 23 eq. 4 and 5')),gaps=[NO_ON,NO_REF])
_r6292 = lambda pj,pq,pon,pr,i,hs,ls: f'''vin_V|4|3.0//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN
vout_V|4|0.4//5.5|1|recommended operating conditions
iout_max_A|4|0//{i}|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(pj,'120 45 25 1 - -')+f'''
psi_jb_K_W|5|/20/|1|JEDEC board
quiescent_uA|5|/4/|1|power save mode, not switching
shutdown_uA|5|/0.25/1.5|1|EN at 0 V
uvlo_rising_V|5|2.85/2.95/3.0|1|VIN rising
uvlo_falling_V|5|2.65/2.75/2.85|1|VIN falling
tsd_C|5|/170/|1|TJ rising
switch_high_side_mohm|5|/250/|1|
switch_low_side_mohm|5|/85/|1|
current_limit_A|5|{hs}|1||type:peak (high-side switch)
current_limit_valley_A|5|{ls}|1|low-side switch
clock_kHz|5|/2.5/|1000|2.5 MHz setting; 1 MHz with the other
on_time_min_ns|{pon}|/40/|1|
reference_V|6|/0.6/|1|external divider
'''
for _slug,_i,_a in (('tps629210','1',(5,5,6,6,'1','1.5/1.8/2.1','1.3/1.6/1.9')),('tps629203','0.3',(4,5,5,6,'0.3','0.8/1.1/1.4','0.5/0.9/1.3'))):
    F[_slug] = fam(family=_slug.upper(),parts={_slug.upper()+'DRLR':dict(pkg='DRL8',pins='FB/VSET PG VOS SW GND VIN EN MODE/S-CONF',rows='')},
     summary=f'3-17 V input, {_i} A synchronous step-down converter with integrated 250/85 mohm switches, DCS-Control, 2.5 or 1 MHz by a pin, output 0.4 to 5.5 V by a divider or one resistor, 4 uA quiescent current, SOT583',
     rows=_r6292(*_a),literal=span(1000,2500,'typical values of the two settings','p. 5 switching frequency'),equations=_e2903('p. 5','p. 20 eq. 12',0))
F['tps62901'] = fam(family='TPS62901',parts={'TPS62901RPJR':dict(pkg='RPJ',pins='PG SW VOS GND EN VIN MODE/S-CONF SS/TR FB/VSET',rows='')},
 summary='3-17 V input, 1 A synchronous step-down converter with integrated 62/22 mohm switches, DCS-Control, 2.5 or 1 MHz by a pin, output 0.4 to 5.5 V by a divider or one resistor, 4 uA quiescent current, TJ to 150 C, 1.5 mm x 2 mm QFN',
 rows=F['tps62903']['rows'].replace('0//3|1|recomm','0//1|1|recomm').replace('4.0/4.6/5.5','1.5/1.8/2.3').replace('4.0/4.4/5.0','1.2/1.6/2.0'),
 literal=span(1000,2500,'typical values of the two settings','p. 6 switching frequency'),equations=_e2903('p. 6','p. 18 eq. 10',0))
for _slug,_c,_e in (('tps62135','2.5',dict(expr='No setting pin: t_on = V_OUT/V_IN*400 ns in PWM, 2.5 MHz nominal',src='ds',loc='p. 10 eq. 1',set_by='fixed',check='V_IN 12 V, V_OUT 3.3 V: t_on = 110 ns (computed)')),
                    ('tps62136','1',dict(expr='No setting pin: t_on = V_IN/(V_IN - V_OUT)*250 ns, 1 MHz nominal',src='ds',loc='p. 10 eq. 1',set_by='fixed',check='V_IN 12 V, V_OUT 3.3 V: t_on = 345 ns, V_OUT/V_IN/t_on = 798 kHz (computed)'))):
    F[_slug] = fam(family=_slug.upper(),parts={_slug.upper()+'RGXR':dict(pkg='RGX',pins='VIN SW GND FB2 FB VOS PG EN SS/TR MODE VSEL',rows='')},
     summary=f'3-17 V input, 4 A synchronous step-down converter with integrated 100/39 mohm switches, {_c} MHz on time from VOUT and VIN (DCS-Control), PFM/PWM or forced PWM, two output voltages by a pin, 0.7 V reference, output discharge, soft start and tracking, 2 mm x 3 mm QFN',
     rows=f'''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|4|0.8//12|1|recommended operating conditions
iout_max_A|1|//4|1|title and features of the sheet|text
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'38.4 2.0 7.6 0.1 7.6 3.2')+f'''
quiescent_uA|5|/18/46|1|not switching
shutdown_uA|5|/1/8|1|EN at 0 V, max at TJ 85 C
uvlo_rising_V|5|2.8/2.9/3.0|1|VIN rising
uvlo_falling_V|5|2.5/2.6/2.7|1|VIN falling
tsd_C|5|/160/|1|
soft_start_current_uA|5|/2.5/|1|SS/TR
switch_high_side_mohm|6|/100/180|1|VIN 4 V or more
switch_low_side_mohm|6|/39/67|1|VIN 4 V or more
current_limit_A|6|4.8/5.6/6.5|1|DC value|type:peak (high-side switch)
current_limit_valley_A|6|4.8/5.6/6.5|1|low-side switch, DC value
clock_kHz|6|/{_c}/|1000|MODE high, VIN 12 V, output 3.3 V, 1 A
reference_V|6|/0.7/|1|1 % in PWM mode
''',equations=dict(clock_setting=_e,output_setting=divider(.7,'p. 13 eq. 8' if _c=='2.5' else 'p. 13 programming the output voltage',3.3,100)),
     gaps=[('on_time_min_ns','the text gives an absolute minimum of about 50 ns, no figure in a table')])
base.PACKAGE['DRB8A'] = ('DRB0008A','VSON-8 (DRB0008A)',[3,3,1],dual(8,2.8,.65,.6,.31,pad=(1.5,1.75)),'0.6 0.31 2.8 0.65 1.5 1.75')
F['tps61045'] = fam(family='TPS61045',parts={'TPS61045DRBR':dict(pkg='DRB8A',pins='L VIN DO FB CTRL GND PGND SW EP',rows='')},
 summary='1.8-6 V input, up to 28 V output non-synchronous step-up converter with an integrated 400 mohm switch and an input switch that cuts off the output, 375 mA switch current limit, pulse-frequency modulation up to 1 MHz, output adjustable by a pulse-programmed DAC, VSON-8',
 rows='''vin_V|4|1.8//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
sw_abs_max_V|4|//30|1|SW
vout_V|5|//28|1|from the input voltage
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/270/|1|
quiescent_uA|5|/40/65|1|no load, not switching
shutdown_uA|5|/0.1/1|1|CTRL at GND
uvlo_falling_V|5|/1.5/1.7|1|VIN falling
switch_low_side_mohm|5|/400/800|1|VIN 2.4 V
input_switch_mohm|5|/1/2|1000|VIN 2.4 V
current_limit_A|5|300/375/450|0.001||type:peak (main switch)
clock_kHz|4|//1|1000|recommended operating conditions|note:maximum; the frequency varies with load
reference_V|5|1.208/1.233/1.258|1|output 18 V, 10 mA
off_time_min_ns|8|/400/|1|
''',
 equations=dict(clock_setting=dict(expr='No clock: pulse-frequency modulation with a constant peak current of 375 mA typ and a minimum off time of 400 ns; the frequency follows the input, the output and the load, up to 1 MHz',src='ds',loc='p. 8 overview',set_by='none',check='inductor 4.7 uH, V_IN 3.6 V: 375 mA after 490 ns (computed)'),
  output_setting=dict(expr='V_OUT = 1.233 V*(1 + R1/R2) with DO open (R1 from V_OUT to FB, R2 from FB to ground); a third resistor from DO to FB lets the DAC move the output',src='ds',loc='p. 14 eq. 15',check='R2 160 kohm, R1 2200 kohm: 18.19 V (computed)')),
 gaps=[('on_time_min_ns','not in the data sheet, which gives a maximum on time of 6 us')])
F['tps61033'] = fam(family='TPS61033 (5.5 A) and TPS610333 (1.85 A)',
 parts={f'TPS61033{s}DRLR':dict(pkg='DRL8',pins='VIN EN MODE PG FB GND SW VOUT',m=f'{l.split("/")[1]} A',rows=f'current_limit_A|6|{l}|1|VIN 3.6 V, output 5.0 V|type:valley (low-side switch current at turn-on)') for s,l in (('','4.7/5.5/6.1'),('3','1.55/1.85/2.25'))},
 summary='1.8-5.5 V input, 2.2-5.5 V output synchronous step-up converter with integrated 46/25 mohm switches, {m} valley current limit, 2.4 MHz, 5 V fixed or adjustable by a divider, output cut off in shutdown and short-circuit protection, power good, SOT583',
 rows='''vin_V|5|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|VIN, EN, FB, SW, VOUT
vout_V|5|2.2//5.5|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'117.5 40.0 23.0 2.8 22.9 -')+'''
quiescent_uA|6|/5.3/9|1|into VOUT, not switching; the VIN pin draws 13 to 25 uA more
quiescent_vin_uA|6|13/20/25|1|into VIN, not switching
shutdown_uA|6|/0.1/0.2|1|VIN 3.6 V, TJ 25 C
uvlo_rising_V|6|/1.7/1.79|1|VIN rising
uvlo_falling_V|6|/1.6/|1|VIN falling
reference_V|6|591/600/609|0.001|PWM mode
output_fixed_V|6|4.93/5/5.07|1|FB at VIN
soft_start_ms|6|/0.86/|1|
switch_high_side_mohm|6|/46/|1|output 5.0 V
switch_low_side_mohm|6|/25/|1|output 5.0 V
clock_kHz|6|2.0/2.4/2.8|1000|VIN 3.6 V, output 5.0 V, PWM mode
on_time_min_ns|6|20/48/65|1|
tsd_C|6|/170/|1|TJ rising
''',
 equations=dict(clock_setting=fixed('Fixed, 2.4 MHz typ (2.0 to 2.8 MHz), quasi-constant; no setting pin','p. 6 switching frequency'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground); FB at VIN: fixed 5.0 V',src='ds',loc='p. 11 eq. 1',check='V_OUT 5 V with R2 100 kohm: R1 = 733.333 kohm (computed)')))
F['tps62510'] = fam(family='TPS62510',parts={'TPS62510DRCR':dict(pkg='DRC',pins='SW PGND AGND FB OVT EN MODE PG AVIN PVIN EP',rows='')},
 summary='1.8-3.8 V input, 1.5 A synchronous step-down converter with integrated 120/80 mohm switches, 1.5 MHz, synchronizable, output tracking, pulse skipping at light load or forced PWM, 0.6 V reference, power good, VSON-10',
 rows='''vin_V|4|1.8//3.8|1|recommended operating conditions
vin_abs_max_V|4|-0.3//4|1|PVIN, AVIN
vout_V|4|0.6//3.8|1|up to the input voltage|text
iout_max_A|4|//1500|0.001|VIN 1.8 to 3.6 V
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'48.5 71.2 23.0 2.1 23.1 4.7')+'''
quiescent_uA|5|/22/30|1|power save mode, not switching
shutdown_uA|5|/0.1/5|1|EN low
uvlo_falling_V|5|/1.55/1.58|1|AVIN falling
tsd_C|5|/160/|1|
switch_high_side_mohm|5|/120/170|1|VIN 3.3 V; 330 typ at 1.8 V
switch_low_side_mohm|5|/80/130|1|VIN 3.3 V; 200 typ at 1.8 V
current_limit_A|5|1.75/2/2.25|1||type:peak (both switches)
clock_kHz|5|1.3/1.5/1.7|1000|MODE high
clock_sync_kHz|5|1.15//2.25|1000|synchronization at MODE
reference_V|5|/0.6/|1|1 % in PWM mode
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ (1.3 to 1.7 MHz), or a clock of 1.15 to 2.25 MHz at MODE; no setting pin','p. 5 oscillator frequency'),output_setting=divider(.6,'p. 13 eq. 7',1.5,200)),
 gaps=[('on_time_min_ns','the sheet gives only a minimum duty cycle for synchronization, 75 ns times the clock')])
base.PACKAGE['DRR12C'] = ('DRR0012C','WSON-12 (DRR0012C)',[3,3,.8],dual(12,2.8,.5,.6,.25,pad=(1.5,2.5)),'0.6 0.25 2.8 0.5 1.5 2.5')
F['tps63710'] = fam(family='TPS63710',parts={'TPS63710DRRR':dict(pkg='DRR12C',pins='VAUX EN PG VREF FB CAP VOUT SW GND GND CP VIN EP',rows='')},
 summary='3.1-14 V input inverting converter with a flying capacitor and an inductor in the output path, -1 to -5.5 V output, 1 A, three integrated switches, 1.5 MHz, low-noise reference with a filter capacitor, WSON-12',
 rows='''vin_V|5|3.1//14|1|recommended operating conditions
vin_abs_max_V|4|-0.3//15|1|VIN, EN
vout_V|6|-5.5//-1|1|below ground; magnitude under 0.7 of the input
iout_max_A|5|//1|1|magnitude, duty cycle up to 70 %|text
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'44.3 47.7 18.9 0.4 19.1 5.8')+'''
quiescent_uA|6|/15/|1000|no load, EN high
shutdown_uA|6|/5/25|1|EN low, TJ -40 to 85 C
uvlo_falling_V|6|2.55/2.6/2.7|1|at VAUX, VIN falling
tsd_C|6|/160/|1|
switch_high_side_mohm|6|/80/130|1|VIN 5 V or more
switch_low_side_mohm|6|/120/190|1|VIN 5 V or more
switch_rectifier_mohm|6|/40/80|1|VIN 5 V or more
current_limit_A|6|1.4/2.1/3|1|VIN 4 to 14 V, duty cycle up to 70 %|type:peak (low-side switch)
clock_kHz|6|1400/1500/1600|1|
on_time_min_ns|6|/130/|1|
reference_V|6|/-0.7/|1|FB pin
''',
 equations=dict(clock_setting=fixed('Fixed, 1.5 MHz typ (1.4 to 1.6 MHz); no setting pin','p. 6 switching frequency'),
  output_setting=dict(expr='V_OUT = -0.778 V*(1 + R1/R2), R1 + R2 from 100 to 500 kohm between VREF and ground with FB at the tap; FB is at -0.7 V and a gain of 1/0.9 follows',src='ds',loc='p. 13 eq. 3',check='R1 196 kohm, R2 150 kohm: -1.795 V, -1.8 V in the table (computed)')))
F['tps65261'] = fam(family='TPS65261 (pulse skipping) and TPS65261-1 (forced PWM)',pad='AGND',
 parts={f'TPS65261{s}RHBR':dict(pkg='RHBE',f=f,pins='EN3 PGOOD RESET MODE V7V FB2 COMP2 SS2 BST2 LX2 PGND2 PVIN2 PVIN3 PGND3 LX3 BST3 SS3 COMP3 FB3 ROSC AGND FB1 COMP1 SS1 BST1 LX1 PGND1 PVIN1 VIN VDIV EN1 EN2 EP',rows='') for s,f in (('','pulse skipping at light load'),('-1','no pulse skipping'))},
 summary='4.5-18 V input, three synchronous step-down converters of 3, 2 and 2 A with integrated switches, 250 kHz to 2 MHz by a resistor, peak current mode, 0.6 V reference, {f}, automatic power sequence, input power-failure indicator, soft start and enable of each output by its own pin',
 rows='''vin_V|5|4.5//18|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|PVIN1, PVIN2, PVIN3, VIN
iout_max_A|1|//3|1|buck 1, continuous; buck 2 and 3 2 A each|text
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(5,'31.6 23.4 6.1 0.2 6.1 0.9')+'''
quiescent_uA|6|/605/|1|all three on, not switching; 330 with one
shutdown_uA|6|/9.2/|1|all off
uvlo_rising_V|6|4/4.25/4.5|1|VIN rising
uvlo_falling_V|6|3.5/3.75/4|1|VIN falling
reference_V|6|0.594/0.6/0.606|1|TJ -40 to 125 C
clock_kHz|7|560/600/640|1|R_OSC 73.2 kohm
clock_range_kHz|7|250//2000|1|by a resistor at ROSC
soft_start_current_uA|6|4.3/5/6|1|each SS pin
on_time_min_ns|6|/80/100|1|
gm_uS|6|/300/|1|error amplifier
current_limit_A|6|4.33/5.1/6.02|1|buck 1|type:peak
current_limit_23_A|6|2.6/3.1/3.73|1|buck 2 and buck 3, peak
switch_high_side_mohm|6|/100/|1|buck 1, VIN 12 V; buck 2 and 3 140
switch_low_side_mohm|6|/65/|1|buck 1, VIN 12 V; buck 2 and 3 95
''',
 equations=dict(clock_setting=dict(expr='f = 39557*R_OSC^-0.975 kHz with R_OSC in kohm, from ROSC to ground',src='ds',loc='p. 23 eq. 10',set_by='resistor',check=f'73.2 kohm: {39557*73.2**-.975:.0f} kHz (computed)'),output_setting=divider(.6,'p. 13 eq. 1',1.8,10)),
 gaps=[('vout_V','the sheet gives no output voltage range')])
base.PACKAGE['YZF24'] = ('YZF0024','DSBGA-24 (YZF0024)',[3.1,2.1,.625],[[f'{"ABCDEF"[r]}{c+1}',round((c-1.5)*.5,4),round((r-2.5)*.5,4),.245,.245] for r in range(6) for c in range(4)],'0.5 0.245')
_g6218 = grid([('SW1','A2,B2,C2'),('SW2','D2,E2,F2'),('PGND','A3,B3,C3,D3,E3,F3'),('VIN1','A1,B1,C1'),('VIN2','D1,E1,F1'),('VO','A4'),('FB','B4'),('AGND','C4'),('SS/TR','D4'),('EN','E4'),('PG','F4')])
_e6218 = dict(expr='No setting pin: t_off = V_IN/(5*V_OUT)*500 ns + 50 ns, f = (1 - V_OUT/V_IN)/t_off for each phase',src='ds',loc='p. 9 and 10 eq. 1 to 3',set_by='fixed',check='V_IN 12 V, V_OUT 3.3 V: t_off = 414 ns, f = 1753 kHz (computed)')
_r6218 = lambda vi,vmax,vo,i,l,c: f'''vin_V|5|4//{vi}|1|
vin_abs_max_V|4|-0.3//{vmax}|1|VIN1, VIN2
iout_max_A|4|6//|1|{c}
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'61.5 0.3 10.1 0.1 10.1 -')+f'''
quiescent_uA|5|/28/55|1|no load, not switching
shutdown_uA|5|/2.8/15|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|3.5/3.6/3.7|1|VIN falling
tsd_C|5|/160/|1|TJ rising
soft_start_current_uA|5|4.5/5/5.5|1|SS/TR
switch_high_side_mohm|5|/27/65|1|each phase, VIN 7.5 V
switch_low_side_mohm|5|/21/45|1|each phase, VIN 7.5 V
current_limit_A|5|{l}|1|each phase, VIN 7.5 V|type:peak (high-side switch)
'''
_k6218 = [NO_ON,('clock_kHz','no figure in the tables; it follows the input and output voltage')]
F['tps62180'] = fam(family='TPS62180 (adjustable) and TPS62182 (3.3 V)',
 parts={'TPS62180YZFR':dict(pkg='YZF24',balls=_g6218,out='0.9 to 6 V output by a divider',rows='reference_V|5|0.792/0.8/0.808|1|\nvout_V|5|0.9//6|1|'),'TPS62182YZFR':dict(pkg='YZF24',balls=_g6218,vout=3.3,out='3.3 V output',rows='output_V|5|/3.3/|1|1 % in PWM mode',equations=dict(output_setting=noset('Fixed 3.3 V output, FB connects to AGND','p. 3, p. 5','3.3 V typ')))},
 summary='4-15 V input, 6 A two-phase synchronous step-down converter with integrated 27/21 mohm switches in each phase, {out}, predictive off time, pulse skipping at light load, 28 uA quiescent current, soft start, power good, 2.1 mm x 3.1 mm wafer-level package',
 rows=_r6218(15,17,0,6,'4.0/4.7/5.5','output 0.9 to 3.3 V'),equations=dict(clock_setting=_e6218,output_setting=divider(.8,'p. 15 eq. 9',1.8,160)),gaps=_k6218+[NO_REF])
F['tps62184'] = fam(family='TPS62184',parts={'TPS62184YZFR':dict(pkg='YZF24',balls=_g6218,rows='reference_V|5|0.792/0.8/0.808|1|\nvout_V|5|0.9//3.5|1|')},
 summary='4-17 V input, 6 A two-phase synchronous step-down converter with integrated 27/21 mohm switches in each phase, 0.9 to 3.5 V output by a divider, predictive off time, pulse skipping at light load, 28 uA quiescent current, soft start, power good, 2.1 mm x 3.1 mm wafer-level package',
 rows=_r6218(17,20,0,6,'3.5/4.2/5.0','output 0.9 to 1.8 V; 5.5 A to 2.5 V, 5 A to 3.5 V'),equations=dict(clock_setting=dict(_e6218,loc='p. 8 and 9 eq. 1 to 3'),output_setting=divider(.8,'p. 14 eq. 9',1.8,160)),gaps=_k6218)
_mod = dict(nolands=BIGLAND)
_s14 = 'VIN EN PG MODE/SYNC VOUT GND FB SS/TR COMP/FSET GND VIN VIN GND GND'
_v13 = 'VOUT GND FB SS/TR COMP/FSET GND SW VIN EN PG MODE/SYNC GND VIN'
_c8281 = lambda l,mid: dict(expr=f'R_CF from COMP/FSET to GND: f = 18 MHz*kohm/R_CF (4.5 to 10 kohm), 60 MHz*kohm/R_CF (15 to 33 kohm) or 180 MHz*kohm/R_CF (45 to 100 kohm); the range also picks {mid}; COMP/FSET at GND or VIN: 2.25 MHz',src='ds',loc=l,set_by='resistor',check='10 kohm: 1.8 MHz; 45 kohm: 4 MHz')
_sil14 = dict(pkg=None,pkgname='uSiP-14 (SIL0014B)',body=[4,3,2.4],pins=_s14); _vca13 = dict(pkg=None,pkgname='QFN-FCMOD-13 (VCA0013A)',body=[3,2.5,2],pins=_v13)
F['tpsm82810'] = fam(family='TPSM82810 (4 A) and TPSM82813 (3 A)',**_mod,
 parts={f'TPSM828{n}{s}':dict(p,m=f'{i} A',f=f,rows=f'iout_max_A|3|//{i}|1|device comparison table|text\ncurrent_limit_A|6|{l}|1|VIN 3 to 6 V, static|type:peak (high-side switch)\n'+t)
  for n,i,l in ((10,4,'4.8/5.6/6.55'),(13,3,'3.9/4.5/5.25')) for s,p,f,t in (('SILR',_sil14,'',theta(5,'52.4 52.0 16.9 12.8 16.9 -')),('SSILR',_sil14,'spread spectrum, ',theta(5,'52.4 52.0 16.9 12.8 16.9 -')),('PVCAR',_vca13,'',theta(5,'73.0 34.1 20.9 - 20.6 -')))},
 summary='2.75-6 V input, {m} step-down power module with inductor and 37/15 mohm switches inside, 2.25 MHz fixed or 1.8 to 4 MHz by a resistor, synchronizable, {f}0.6 V reference, soft start and tracking, power good',
 rows='''vin_V|5|2.75//6|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6.5|1|VIN
vout_V|5|0.6//5.5|1|recommended operating conditions
tj_max_C|5|-40//125|1|absolute maximum
quiescent_uA|6|/15/21|1|not switching
shutdown_uA|6|/0.11/18|1|EN at 0 V
uvlo_rising_V|6|2.5/2.6/2.75|1|VIN rising
uvlo_falling_V|6|2.25/2.5/2.6|1|VIN falling
tsd_C|6|/170/|1|TJ rising
soft_start_current_uA|6|2.1/2.5/2.8|1|SS/TR
switch_high_side_mohm|6|/37/60|1|VIN 5 V or more
switch_low_side_mohm|6|/15/35|1|VIN 5 V or more
clock_kHz|7|2.025/2.25/2.475|1000|COMP/FSET at VIN or GND
clock_range_kHz|6|1.8//4|1000|synchronization; the same range by a resistor
on_time_min_ns|7|/50/75|1|VIN 3.3 V
reference_V|7|594/600/606|0.001|PWM mode
''',equations=dict(clock_setting=_c8281('p. 12 table 8-1','the compensation'),output_setting=divider(.6,'p. 17 eq. 6',1.8,100)))
F['tpsm82816'] = fam(family='TPSM82816',**_mod,
 parts={'TPSM82816SIER':dict(pkg=None,pkgname='uSiP-14 (SIE0014A)',body=[4,3,1.6],pins=_s14,rows=theta(7,'45.3 29 27.4 5.7 16.2 -')+'\ndropout_resistance_mohm|8|/27/|1|100 % duty'),
  'TPSM82816PVCAR':dict(_vca13,rows=theta(7,'72.1 37.2 21.2 - 20.8 -')+'\ndropout_resistance_mohm|8|/23/|1|100 % duty')},
 summary='2.7-6 V input, 6 A step-down power module with inductor and switches inside, 2.25 MHz fixed or 1.8 to 4 MHz by a resistor, synchronizable, spread spectrum by the same resistor, 0.6 V reference, soft start and tracking, power good',
 rows='''vin_V|6|2.7//6|1|recommended operating conditions
vin_abs_max_V|6|-0.3//6.5|1|VIN
vout_V|6|0.6//5.5|1|recommended operating conditions
iout_max_A|6|0//6|1|recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
quiescent_uA|7|/18/36|1|no load, not switching
shutdown_uA|7|/0.15/90|1|EN at GND
uvlo_rising_V|7|2.45/2.6/2.7|1|VIN rising
uvlo_falling_V|7|2.1/2.5/2.6|1|VIN falling
tsd_C|7|/180/|1|TJ rising
clock_kHz|7|2.08/2.25/2.4|1000|COMP/FSET at VIN or GND
clock_range_kHz|7|1.8//4|1000|synchronization; the same range by a resistor
soft_start_current_uA|7|8/10/12|1|SS/TR
current_limit_A|8|7.3/9.2/10.4|1|DC value, VIN 3 to 6 V|type:peak (high-side switch)
on_time_min_ns|8|/45/67|1|VIN 3.3 V or more
reference_V|8|/0.6/|1|1 % in PWM mode
''',equations=dict(clock_setting=_c8281('p. 12 eq. 2 to 4','the compensation and the spread spectrum'),output_setting=divider(.6,'p. 18 setting the output voltage',1.8,100)))
_b23 = '1=EN 2=PG 3=VSET/MODE 4-6,8-11,19-20=PGND 7=SW 12-15=VOUT 16=VOS 17=FB 18=AGND 21-22=VIN 23=EP'
F['tpsm82864a'] = fam(family='TPSM82864A (4 A) and TPSM82866A (6 A)',**_mod,
 parts={f'TPSM8286{n}AA0{s}R':dict(bigmod(name,body,pins),m=f'{n} A',rows=f'iout_max_A|5|//{n}|1|recommended operating conditions\ncurrent_limit_A|7|{h}|1||type:peak (high-side switch)\ncurrent_limit_valley_A|7|/{l}/|1|low-side switch\ndropout_resistance_mohm|7|{r}|1|100 % duty, VIN 3.3 V, TJ 25 C\n'+t)
  for n,h,l in ((4,'5/5.5/6','4.5'),(6,'7/7.9/9','6.5')) for s,name,body,pins,r,t in (
   ('SRDJ','B0QFN-23 (RDJ0023A)',[4,3.5,1.45],_b23,'/28/35',theta(6,'43.3 34.3 10.8 3.6 10.7 22.2')),('HRDM','B0QFN-23 (RDM0023A)',[4,3.5,1.85],_b23,'/26/',theta(6,'43.2 42.5 14.9 6.8 14.8 21.1')),
   *([('PRCF','QFN-FCMOD-15 (RCF0015A)',[3,2.3,2],'1,14=VIN 2=EN 3=PG 4=VSET/MODE 5-6=VOUT 7=VOS 8-9,12-13=PGND 10=FB 11=AGND 15=SW','/26/',theta(6,'66.4 31.8 19.5 - 18.8 -'))] if n==6 else []))},
 summary='2.4-5.5 V input, {m} step-down power module with inductor and switches inside, 2.4 MHz (DCS-Control), output from 0.6 V by a divider or one resistor, pulse skipping at light load or forced PWM, 4 uA quiescent current, power good',
 rows='''vin_V|5|2.4//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|VIN
vout_V|5|0.6//5.5|1|up to the input voltage|text
tj_max_C|5|-40//125|1|absolute maximum
quiescent_uA|7|/4/10|1|into VIN, not switching; 8 uA more into VOS at 1.8 V
shutdown_uA|7|/0.24/1|1|EN low, TJ -40 to 85 C
uvlo_rising_V|7|2.2/2.3/2.4|1|VIN rising
uvlo_falling_V|7|2.1/2.2/2.3|1|VIN falling
tsd_C|7|/150/|1|TJ rising
reference_V|7|594/600/606|0.001|adjustable output
clock_kHz|7|/2.4/|1000|1 A, output 1.2 V|note:typical only
''',equations=dict(clock_setting=fixed('Fixed by the internal control (DCS-Control), 2.4 MHz nominal; no setting pin','p. 7, p. 9'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2) with VSET/MODE high or low (R1 from V_OUT to FB, R2 from FB to ground); or a fixed output by one resistor of 10 to 249 kohm at VSET/MODE with FB at the output',src='ds',loc='p. 17 eq. 5',check='R2 100 kohm, R1 200 kohm: 1.8 V (computed)')),
 gaps=[('on_time_min_ns','the text gives approximately 50 ns, no figure in a table')])
F['tpsm82480'] = fam(family='TPSM82480',**_mod,parts={'TPSM82480MOPR':dict(bigmod('QFM-24 (MOP0024A)',[7.9,3.6,1.55],'1=VOUT1 2-3,20-21=PGND1 4,24=VIN1 5=EN 6=PG 7=VSEL 8=TG 9=MODE 10,23=VIN2 11-12,14,22=PGND2 13=VOUT2 15=SS/TR 16=AGND 17=FB 18=RS 19=VO'),rows='')},
 summary='2.4-5.5 V input, 6 A two-phase step-down power module with two inductors and switches inside, 2.2 MHz predictive off time, two output voltages by a pin, 0.6 V reference, pulse skipping or forced PWM, soft start and tracking, power good and thermal good outputs, 1.55 mm high',
 rows='''vin_V|5|2.4//5.5|1|VIN falling; 2.6 V needed when rising
vin_abs_max_V|4|-0.3//6|1|VIN
vout_V|4|0.6//5.5|1|recommended operating conditions
iout_max_A|4|6//|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(4,'32.2 13.6 11.5 0.53 11.3 -')+'''
quiescent_uA|5|/23/38|1|not switching, TJ -40 to 85 C
shutdown_uA|5|/0.5/18.5|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|2.2/2.3/2.4|1|VIN falling
tsd_C|5|/160/|1|PWM mode
soft_start_current_uA|5|4.7/5.25/5.8|1|SS/TR
switch_high_side_mohm|5|/36/98|1|each phase, VIN 3 V or more
switch_low_side_mohm|5|/29/72|1|each phase, VIN 3 V or more
current_limit_A|5|4.2/5.0/5.8|1|each phase|type:peak (high-side switch)
clock_kHz|10|/2.2/|1000|PWM mode|text
on_time_min_ns|10|/70/|1|typical, from the text|text
reference_V|6|/0.6/|1|1 % in PWM mode from -20 to 85 C
''',equations=dict(clock_setting=fixed('Fixed by the internal control, 2.2 MHz typ in PWM; no setting pin','p. 10 section 7.4.1'),output_setting=divider(.6,'p. 13 eq. 4',1.8,100)))
base.PACKAGE['SIS11'] = ('SIS0011A','MicroSiP-11 (SIS0011A)',[3,2.8,1.6],[[str(i+1),-1.075,y,.55,h] for i,(y,h) in enumerate(((-1.1625,.575),(-.5,.25),(0,.25),(.5,.25),(1.1625,.575)))]+[[str(10-i),1.075,y,.55,h] for i,(y,h) in enumerate(((-1.1625,.575),(-.5,.25),(0,.25),(.5,.25),(1.1625,.575)))]+[['11',0,0,.9,2.9]],'0.55 0.575 0.25 2.325 0.5 2.15 0.9 2.9')
F['tpsm82903'] = fam(family='TPSM82903',pad='GND',parts={'TPSM82903SISR':dict(pkg='SIS11',pins='VIN VIN EN MODE/S-CONF SS/TR PG FB/VSET SW/NC VOUT VOUT EP',rows='')},
 summary='3-17 V input, 3 A step-down power module with inductor and 62/22 mohm switches inside, DCS-Control, 2.5 or 1 MHz by a pin, output 0.4 to 5.5 V by a divider or one resistor, 4 uA quiescent current, 3 mm x 2.8 mm x 1.6 mm',
 rows='''vin_V|4|3.0//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN
vout_V|4|0.4//5.5|1|recommended operating conditions
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'58.2 34.5 26.9 0.3 26.6 26.0')+'''
quiescent_uA|5|/4/|1|power save mode, not switching
shutdown_uA|5|/0.27/3.5|1|EN at 0 V
uvlo_rising_V|5|2.85/2.925/3.0|1|VIN rising
uvlo_falling_V|5|2.7/2.775/2.85|1|VIN falling
tsd_C|5|/170/|1|TJ rising
switch_high_side_mohm|5|/62/111|1|VIN above 4 V, 0.5 A
switch_low_side_mohm|5|/22/40|1|VIN above 4 V, 0.5 A
dropout_resistance_mohm|6|/100/|1|100 % duty, VIN above 4 V
current_limit_A|6|4.1/4.9/5.8|1||type:peak (high-side switch)
current_limit_valley_A|6|3.8/4.3/4.7|1|low-side switch
clock_kHz|6|/2.5/|1000|2.5 MHz setting; 1 MHz with the other
on_time_min_ns|6|/50/|1|
reference_V|6|/0.6/|1|external divider; 0.9 %
''',literal=span(1000,2500,'typical values of the two settings','p. 6 switching frequency'),equations=_e2903('p. 6','p. 18 programming the output voltage',0))
F['tpsm53603'] = fam(family='TPSM53603',**_mod,parts={'TPSM53603RDAR':dict(bigmod('B3QFN-15 (RDA0015A)',[5.5,5,4.1],'1,14=VIN 2=EN 3,10-11=NC 4-5=DNC 6=PGOOD 7-8=VOUT 9=FB 12=AGND 13=V5V 15=EP'),rows='')},pad='PGND',
 summary='3.8-36 V input, 3 A step-down power module with inductor and switches inside, output 1 to 7 V by one resistor, 1.4 MHz, 24 uA quiescent current, power good, 5 mm x 5.5 mm x 4 mm',
 rows='''vin_V|4|3.8//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN
vout_V|4|1//7|1|recommended operating conditions
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//150|1|absolute maximum; the recommended conditions give only TA -40 to 105 C
'''+theta(5,'19.5 - - 1.0 5.5 -')+'''
quiescent_uA|5|/24/|1|not switching
shutdown_uA|5|/5/10|1|EN at 0 V
uvlo_rising_V|5|/3.55/|1|VIN rising
uvlo_falling_V|5|/3.05/|1|VIN falling
tsd_C|5|/165/|1|
reference_V|5|0.985/1/1.015|1|TJ -40 to 125 C
current_limit_A|5|/4.5/|1|output current|type:overcurrent threshold at the output
clock_kHz|6|/1.4/|1000|2 A; lower at a low ratio of output to input
''',equations=dict(clock_setting=fixed('Fixed inside, 1.4 MHz; no setting pin','p. 12 switching frequency'),output_setting=divider(1,'p. 12 eq. 1',3.3,4.35)),
 gaps=[NO_ON])
base.PACKAGE['SIL10C'] = ('SIL0010C','uSiP-10 (SIL0010C)',[3.7,2.8,1.9],[*[[str(i+1),-1.225,round(-1.6+.8*i,4),.75,.3] for i in range(5)],*[[str(10-i),1.225,round(-1.6+.8*i,4),.75,.3] for i in range(5)],['11',0,0,.4,4.1]],'1.225 0.8 0.75 0.3 0.4 4.1')
F['tpsm265r1'] = fam(family='TPSM265R1',pad='GND',
 parts={'TPSM265R1SILR':dict(pkg='SIL10C',pins='VOUT SS GND VIN VIN GND HYS FB EN PGOOD EP',out='output 1.223 to 15 V by a divider',rows='vout_V|4|1.223//15|1|recommended operating conditions\nreference_V|5|1.205/1.223/1.241|1|lower regulation threshold; the upper one is 1.233 V'),
  **{f'TPSM265R1V{n}SILR':dict(pkg='SIL10C',pins='VOUT SS GND VIN VIN GND HYS SENSE+ EN PGOOD EP',vout=v,out=f'{v} V output',rows=f'output_V|5|{r}|1|SENSE+ at the output',equations=dict(output_setting=noset(f'Fixed {v} V output, SENSE+ connects to the output','p. 5, p. 13',f'{v} V typ'))) for n,v,r in ((3,3.3,'3.23/3.3/3.37'),(5,5,'4.9/5.0/5.1'))}},
 summary='3-65 V input, 100 mA step-down power module with inductor and switches inside, {out}, pulse-frequency modulation, 10.5 uA quiescent current, enable with adjustable hysteresis, soft start, power good, 2.8 mm x 3.7 mm x 1.9 mm',
 rows='''vin_V|4|3//65|1|recommended operating conditions
vin_abs_max_V|4|-0.3//68|1|VIN
iout_max_A|4|//100|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|absolute maximum
'''+theta(5,'49.7 - - 2.3 28.7 -')+'''
quiescent_uA|5|/10.5/15|1|not switching, TA 25 C
shutdown_uA|5|/4.6/6.0|1|EN at 0 V, TA 25 C
uvlo_rising_V|5|2.60/2.75/2.95|1|VIN rising
uvlo_falling_V|5|2.35/2.45/2.60|1|VIN falling
current_limit_A|6|/130/|0.001|output current|type:overcurrent threshold at the output
soft_start_current_uA|6|/10/|1|SS at 1 V
tsd_C|6|/170/|1|
''',equations=dict(clock_setting=dict(expr='No clock: hysteretic pulse-frequency modulation; the sheet gives no relation for the frequency',src='ds',loc='p. 12',set_by='none',check='the lower and the upper regulation thresholds are 1.223 and 1.233 V (table)'),output_setting=divider(1.223,'p. 13 eq. 1',5,32.4)),
 gaps=[NO_ON,NO_REF,('clock_kHz','no clock: pulse-frequency modulation, no frequency printed')])
_r636 = lambda p,abs_,q,sd: f'''vin_V|{p}|3//36|1|after start-up; 3.95 V needed to start
vin_abs_max_V|{p-1}|-0.3//{abs_}|1|VIN
clock_range_kHz|{p}|200//2200|1|by a resistor at RT or a clock
tj_max_C|{p}|-40//125|1|recommended operating conditions
quiescent_uA|7|/{q}/|1|not switching, TA 25 C; VLDOIN draws 25 uA more
shutdown_uA|7|/{sd}/|1|EN/SYNC at 0 V, TA 25 C
clock_kHz|8|1980/2200/2420|1|R_RT 5.76 kohm; 200 kHz with 66.5 kohm
on_time_min_ns|8|/55/70|1|
tsd_C|8|158/168/180|1|'''
_c1346 = lambda l: dict(expr='R_RT (kohm) = 13.46/f (MHz) - 0.44, from RT to AGND',src='ds',loc=l,set_by='resistor',check=f'2.2 MHz: {13.46/2.2-.44:.2f} kohm (computed), 5.76 kohm in the table; 0.2 MHz: 66.86 kohm, 66.5 kohm in the table')
F['tpsm63604'] = fam(family='TPSM63604',**_mod,parts={'TPSM63604RDLR':dict(bigmod('B3QFN-20 (RDL0020A)',[5.5,5,4.1],'1=VIN1 2=SW 3=CBOOT 4=RBOOT 5=VLDOIN 6,11=AGND 7=VCC 8=VOUT1 9=VOUT2 10=FB 12=RT 13=PG 14=EN/SYNC 15=NC 16=VIN2 17-20=PGND'),rows='')},
 summary='3-36 V input, 4 A step-down power module with inductor and switches inside, output 1 to 16 V by a divider, 200 kHz to 2.2 MHz by a resistor, synchronizable, switch-node slew rate by a resistor, power good, 5 mm x 5.5 mm x 4 mm',
 rows=_r636(6,42,7,1)+'''
vout_V|6|1//16|1|recommended operating conditions
iout_max_A|6|0//4|1|recommended operating conditions
theta_ja_K_W|6|/33.1/|1|board of the sheet's note 2; 22.6 on the evaluation board
psi_jt_K_W|6|/1/|1|
psi_jb_K_W|6|/12.3/|1|
reference_V|7|/1.0/|1|TA 25 C; 1 % over the input range
current_limit_A|7|6.0/7.0/8.1|1|duty cycle near 0|type:peak (high-side switch)
current_limit_valley_A|7|4.0/4.8/5.4|1|low-side switch''',equations=dict(clock_setting=_c1346('p. 16 eq. 5'),output_setting=divider(1,'p. 14 eq. 1',3.3,10)))
F['tpsm63603'] = fam(family='TPSM63603',**_mod,
 parts={f'TPSM63603{s}RDHR':dict(bigmod('B0QFN-30 (RDH0030A)',[6,4,1.9],'1=RT 2=EN/SYNC 3-4,18-19=VIN 5-6,16-17,28-29=PGND 7-10,12-15,30=VOUT 11=SW 20=CBOOT 21=RBOOT 22=VLDOIN 23=VCC 24,27=AGND 25=FB 26=PG'),out=o,**({'vout':v} if v else {}),
   rows=(f'output_V|7|/{v}/|1|' if v else 'vout_V|6|1//16|1|recommended operating conditions\nreference_V|7|/1.0/|1|TA 25 C; 1 % over the input range'),**({'equations':dict(output_setting=noset(f'Fixed {v} V output','p. 3, p. 7',f'{v} V typ'))} if v else {}))
  for s,v,o in (('',None,'output 1 to 16 V by a divider'),('S',None,'spread spectrum, output 1 to 16 V by a divider'),('V3',3.3,'3.3 V output'),('V5',5,'5 V output'))},
 summary='3-36 V input, 3 A step-down power module with inductor and switches inside, {out}, 200 kHz to 2.2 MHz by a resistor, synchronizable, switch-node slew rate by a resistor, power good, 4 mm x 6 mm x 1.8 mm',
 rows=_r636(6,40,4,3)+'''
iout_max_A|6|0//3|1|recommended operating conditions
theta_ja_K_W|6|/33.5/|1|board of the sheet's note 2; 29.1 on the evaluation board
psi_jt_K_W|6|/4.1/|1|
psi_jb_K_W|6|/21.5/|1|
current_limit_A|7|5.6/6.2/6.8|1|duty cycle near 0|type:peak (high-side switch)
current_limit_valley_A|7|2.9/3.4/3.8|1|low-side switch''',equations=dict(clock_setting=_c1346('p. 18 eq. 5'),output_setting=divider(1,'p. 15 eq. 1',3.3,10)),gaps=[NO_REF])
F['tpsm63610'] = fam(family='TPSM63610',**_mod,parts={'TPSM63610RDFR':dict(bigmod('B3QFN-22 (RDF0022A)',[7.5,6.5,4.05],'1=VIN1 2=RBOOT 3=CBOOT 4=SW 5=VLDOIN 6=VCC 7,11,21-22=AGND 8=FB 9=VOUT1 10=VOUT2 12=RT 13=PG 14=SPSP 15=SYNC/MODE 16=NC 17=EN 18=VIN2 19-20=PGND'),rows='')},
 summary='3-36 V input, 8 A step-down power module with inductor and 21/13 mohm switches inside, output 1 to 20 V by a divider, 200 kHz to 2.2 MHz by a resistor, synchronizable, spread spectrum by a pin, power good, 6.5 mm x 7.5 mm x 4 mm',
 rows='''vin_V|5|3//36|1|recommended operating conditions; 3.7 V needed to start
vin_abs_max_V|5|-0.3//42|1|VIN, transient; 36 V continuous
vout_V|5|1//20|1|recommended operating conditions
clock_range_kHz|5|200//2200|1|by a resistor at RT or a clock
iout_max_A|5|0//8|1|recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/18/|1|evaluation board
'''+theta(6,'- 12.8 7.4 0.7 7.2 3.6')+'''
quiescent_uA|6|/0.5/10|1|into VIN, not switching, bias from 5 V; the bias input draws 18.5 uA more
shutdown_uA|6|/0.57/7.5|1|EN at 0 V, VIN 12 V
reference_V|7|0.985/1/1.015|1|VIN 3 to 36 V
current_limit_A|7|11.5/13.8/15.7|1|duty cycle near 0|type:peak (high-side switch)
current_limit_valley_A|7|8/9.2/10.5|1|low-side switch
clock_kHz|8|630/700/770|1|R_T 22.6 kohm
on_time_min_ns|8|/62/81|1|
switch_high_side_mohm|8|/21/39|1|1 A
switch_low_side_mohm|8|/13/25|1|1 A''',
 equations=dict(clock_setting=dict(expr='R_T (kohm) = 16.4/f (MHz) - 0.633, from RT to AGND',src='ds',loc='p. 16 eq. 5',set_by='resistor',check=f'0.7 MHz: {16.4/.7-.633:.1f} kohm (computed); the table gives 0.7 MHz with 22.6 kohm'),output_setting=divider(1,'p. 14 eq. 1',5,25)))
F['tpsm64404'] = fam(family='TPSM64404 and TPSM64406',**_mod,
 parts={f'TPSM6440{n}RCHR':dict(bigmod('QFN-28 (RCH0028B)',[7,6.5,2.1],'1=PG1 2=EN1 3=BIAS/VOSNS1 4=FB1 5=VCC 6=AGND 7=RT 8=FB2/SS 9=VOSNS2/COMP 10=EN2 11=CONFIG 12=PG2/SYNC_OUT 13=PGND2 14=VIN2 15=BOOT2 16-17=SW2 18-19=VOUT2 20-21=VOUT1 22-23=SW1 24=BOOT1 25=VIN1 26=PGND1 27=SYNC/MODE 28=PGND'),m=f'{i} A or one of {2*i} A',
   rows=f'iout_max_A|3|//{i}|1|each output, device comparison table|text\ncurrent_limit_A|9|{h}|1|each phase|type:peak (high-side switch)\ncurrent_limit_valley_A|9|{l}|1|low-side switch') for n,i,h,l in ((4,2,'/4.76/','/3.2/'),(6,3,'4.6/5.5/6.8','2.8/3.7/4.5'))},
 summary='3-36 V input step-down power module with two inductors and 37/24 mohm switches inside, two outputs of {m}, stackable, 0.8 to 16 V by dividers or fixed 3.3 and 5 V, 300 kHz to 2.2 MHz by a resistor, current mode, synchronizable, 6.5 mm x 7 mm x 2 mm',
 rows='''vin_V|7|3//36|1|recommended operating conditions; 3.8 V at most needed to start
vin_abs_max_V|7|-0.3//42|1|VIN1, VIN2, transient
vout_V|7|0.8//16|1|recommended operating conditions
tj_max_C|7|-40//125|1|recommended operating conditions
clock_range_kHz|7|300//2200|1|by a resistor at RT
theta_ja_K_W|8|/20/|1|evaluation board
psi_jb_K_W|8|/5.5/|1|evaluation board
quiescent_uA|8|/9/18|1|dual output, 3.3 and 5 V, bias from the output, TJ 125 C; 15 to 25 typ with one output
shutdown_uA|8|/1/8|1|EN at 0 V
uvlo_rising_V|8|/3.5/3.80|1|VIN rising
uvlo_falling_V|8|/2.55/3|1|VIN falling
reference_V|8|788/800/812|0.001|adjustable output
clock_kHz|9|360/400/450|1|R_T 39.2 kohm
switch_high_side_mohm|9|/37/75|1|1 A
switch_low_side_mohm|9|/23.9/50|1|1 A
on_time_min_ns|9|/40/62|1|VIN 20 V, 2 A
tsd_C|10|160/170/180|1|TJ rising''',
 equations=dict(clock_setting=dict(expr='R_T (kohm) = 16.4/f (MHz) - 0.633, from RT to AGND',src='ds',loc='p. 20 eq. 3',set_by='resistor',check=f'0.4 MHz: {16.4/.4-.633:.2f} kohm (computed, as in the sheet)'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R_FBT/R_FBB) (R_FBT from V_OUT to FB, 100 kohm; R_FBB from FB to AGND); FB1 or FB2 at VCC: 5 V, to AGND through 300 ohm or less: 3.3 V',src='ds',loc='p. 21 eq. 4, p. 8',check='R_FBB 32 kohm: 3.3 V (computed)')))
F['tpsm843620'] = fam(family='TPSM843620',**_mod,parts={'TPSM843620SITR':dict(bigmod('uSiP-15 (SIT0015A)',[3.5,3.5,1.6],'1=FB 2=AGND 3=BP5 4=PG 5=MODE 6=EN 7-9,15=PGND 10=VIN 11=SW 12=BOOT 13=SYNC/FSEL 14=VOUT'),rows='')},
 summary='4-18 V input, 6 A step-down power module with inductor and 25/6.5 mohm switches inside, output 0.5 to 5.5 V by a divider, 500 kHz to 2.2 MHz in five steps by a resistor, fixed-frequency current mode with internal compensation, synchronizable, current limit and ramp by a resistor, power good, 3.5 mm x 3.5 mm x 1.6 mm',
 rows='''vin_V|4|4//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|4|0.5//5.5|1|recommended operating conditions
iout_max_A|4|//6|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/31.2/|1|evaluation board
psi_jb_K_W|4|/8.99/|1|evaluation board
quiescent_uA|5|/1200/1600|1|not switching, VIN 12 V, 1 MHz
shutdown_uA|5|/15/25|1|EN at 0 V, VIN 12 V
uvlo_rising_V|5|3.9/4/4.1|1|VIN rising
reference_V|5|495/500/505|0.001|TJ -40 to 125 C
clock_kHz|5|900/1000/1100|1|R_FSEL 11.8 kohm
clock_sync_kHz|4|400//2600|1|external clock
switch_high_side_mohm|5|/25/|1|TJ 25 C, VIN 12 V
switch_low_side_mohm|5|/6.5/|1|TJ 25 C, high current limit; 13.9 with the low one
on_time_min_ns|5|/30/37|1|
current_limit_A|5|8.6/9/9.6|1|R_MODE 1.78 kohm; 4.5 typ with 22.1 kohm|type:peak (high-side switch)
current_limit_valley_A|5|6.4/7.3/8.1|1|R_MODE 1.78 kohm; 4.2 typ with 22.1 kohm
tsd_C|6|/165/175|1|''',literal=span(500,2200,'the lowest and the highest of five settings','p. 5 switching frequency'),
 equations=dict(clock_setting=dict(expr='R_FSEL from SYNC/FSEL to AGND picks one of five frequencies: 24.3 kohm 500 kHz, 17.4 kohm 750 kHz, 11.8 kohm 1 MHz, 8.06 kohm 1.5 MHz, 4.99 kohm 2.2 MHz',src='ds',loc='p. 5, p. 13 table 6-1',set_by='resistor',check='11.8 kohm: 1000 kHz (table)'),output_setting=divider(.5,'p. 12 eq. 3',1.2,10)))
_m848 = '1,8=VOUT 2=FB 3,9,23=AGND 4=DNC 5=TT 6=SS/TR 7=PGOOD 10=EN 11,22=VIN 12-15,18-21=PGND 16-17=SW 24=RT/CLK'
F['tpsm84824'] = fam(family='TPSM84824',**_mod,parts={'TPSM84824MOLR':dict(bigmod('QFM-24 (MOL0024A)',[7.5,7.5,5.4],_m848),rows='')},
 summary='4.5-17 V input, 8 A step-down power module with inductor and switches inside, output 0.6 to 10 V by a divider, 200 kHz to 1.6 MHz by a resistor, synchronizable, load-transient response set by a resistor, soft start and tracking, power good, 7.5 mm x 7.5 mm x 5.3 mm',
 rows='''vin_V|5|4.5//17|1|recommended operating conditions
vin_abs_max_V|5|-0.3//19|1|VIN
vout_V|5|0.6//10|1|recommended operating conditions
iout_max_A|5|0//8|1|recommended operating conditions
tj_max_C|5|-40//150|1|absolute maximum; the recommended conditions give only TA -40 to 105 C
'''+theta(6,'22 - - 2.1 13.6 -')+'''
shutdown_uA|6|/3/11|1|EN at 0 V
uvlo_rising_V|6|/4.1/4.3|1|VIN rising
uvlo_falling_V|6|3.7/3.9/|1|VIN falling
reference_V|6|0.595/0.6/0.605|1|TJ -40 to 125 C
current_limit_A|6|/11/|1|output current|type:overcurrent threshold at the output
soft_start_current_uA|7|/5/|1|SS/TR
tsd_C|7|/170/|1|
on_time_min_ns|7|//140|1|
clock_kHz|7|400/450/500|1|R_T 110 kohm
clock_range_kHz|7|200//1600|1|by a resistor at RT/CLK or a clock''',
 equations=dict(clock_setting=dict(expr='R_RT (kohm) = 58650*f^-1.028 with f in kHz, from RT/CLK to AGND',src='ds',loc='p. 12 eq. 2',set_by='resistor',check=f'450 kHz: {58650*450**-1.028:.1f} kohm (computed), 110 kohm in the table'),output_setting=divider(.6,'p. 11 eq. 1',1.2,10)),
 gaps=[('quiescent_uA','the sheet prints only the shutdown current')])
F['tpsm84424'] = dict(F['tpsm84824'],family='TPSM84424',summary=F['tpsm84824']['summary'].replace('8 A step-down','4 A step-down'),rows=F['tpsm84824']['rows'].replace('iout_max_A|5|0//8','iout_max_A|5|0//4'),parts={'TPSM84424MOLR':dict(F['tpsm84824']['parts']['TPSM84824MOLR'])})
F['tpsm846c23'] = fam(family='TPSM846C23',**_mod,parts={'TPSM846C23MOLR':dict(bigmod('QFM-59 (MOL0059A)',[16,15,6.4],'1,15=NC 2=ISHARE 3=VSHARE 4=VS+ 5=VS- 6=DIFFO 7=FB 8,21,30-31=DNC 9=COMP 10=AGND 11=SYNC 12=CNTL 13=RT 14=RT_SEL 16=ADDR1 17=ADDR0 18=DATA 19=CLK 20=ALERT 22-29=PH 32-36,42-43,54,56-59=PGND 37-41,55=VOUT 44-46,53=VIN 47=BP3 48=BP6_RTN 49=BP6 50=VINBP 51=BP_RTN 52=PGOOD'),rows='')},
 summary='4.5-15 V input, 35 A step-down power module with inductor and switches inside and a PMBus interface, output 0.35 to 2 V, 300 kHz to 1 MHz by a resistor, voltage mode with external compensation, synchronizable, current sharing of two modules, output voltage, current and temperature readout, 15 mm x 16 mm',
 rows='''vin_V|6|4.5/12/15|1|recommended operating conditions
vin_abs_max_V|6|-0.3//18|1|VIN; 19 V below 2 ms
vout_V|6|0.35//2.0|1|recommended operating conditions
iout_max_A|6|0//35|1|recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
'''+theta(7,'8.7 - - 0.9 4.3 -')+'''
quiescent_uA|7|/7.7/12|1000|not switching
reference_V|7|/500/|0.001|factory default without R_SET; moved over PMBus
current_limit_A|7|/42/|1|output current, factory default; 5 to 52 A over PMBus|type:overcurrent threshold at the output
uvlo_rising_V|9|/4.5/|1|turn-on voltage, factory default; 4.25 to 7.75 V over PMBus
uvlo_falling_V|9|/4/|1|turn-off voltage, factory default
clock_kHz|9|850/1000/1150|1|R_T 20.0 kohm, RT_SEL open
clock_range_kHz|9|300//1000|1|adjustment range
on_time_min_ns|9|/50/100|1|''',
 equations=dict(clock_setting=dict(expr='R_RT (kohm) = (18290 + 120*V_IN)/f with f in kHz, from RT to AGND with RT_SEL open; RT open and RT_SEL at AGND: 500 kHz',src='ds',loc='p. 22 eq. 3',set_by='resistor',check=f'V_IN 12 V, 1000 kHz: {(18290+1440)/1000:.2f} kohm (computed), 20.0 kohm in the table'),
  output_setting=dict(expr='V_OUT = 0.5 V*(1 + 10 kohm/R_SET) at the factory reference of 0.5 V (R_SET from FB to AGND); or over PMBus',src='ds',loc='p. 22 eq. 2',check='R_SET 7.15 kohm: 1.2 V (table), 1.199 V (computed)')))
# --- batch 29: further LM5xxx and LM25xxx controllers and high-voltage step-down converters
PACKAGE['RWG'] = ('RWG0040A','VQFN-40 (RWG0040A)',[6,6,.9],quad(40,5.8,.5,.6,.25,3.3),'0.6 0.25 0.5 5.8 3.3')
PACKAGE['PHP48'] = ('PHP0048C','HTQFP-48 with pad (PHP0048C)',[7,7,1.2],quad(48,8.5,.5,1.6,.3,4.6),'1.6 0.3 0.5 8.5 4.6')
PACKAGE['DCP38'] = ('DCP0038A','HTSSOP-38 with pad (DCP0038A)',[9.7,4.4,1.2],dual(38,5.8,.5,1.5,.3,pad=(2.9,4.7)),'1.5 0.3 0.5 5.8 2.9 4.7')
PACKAGE['RGYC'] = ('RGY0019C','VQFN-19 (RGY0019C)',[4.5,3.5,1],
 [['1',-.75,-2.15,.25,.6],*[[str(i+2),-1.65,-1.75+.5*i,.6,.27 if i==5 else .25] for i in range(8)],['10',-.75,2.15,.25,.6],['11',.75,2.15,.25,.6],
  *[[str(12+i),1.65,y,.6,.25] for i,y in enumerate((1.75,1.25,.25,-.25,-.75,-1.25,-1.75))],['19',.75,-2.15,.25,.6],['20',0,0,1.7,2.3]],'0.6 0.25 0.27 0.5 3.3 4.3 0.75 1.7 2.3')
_p149 = 'AVSS INJ CNFG RT EXTCOMP FB AGND VDDA VCC PGND LO VIN HO SW CBOOT VCCX PG/SYNCOUT PFM/SYNC EN ISNS+ VOUT AEFVDDA SENSE REFAGND EP'
for _s,_n,_v,_ab,_vo,_rt,_pc,_po,_pl,_pr,_vp in (('lm25149','LM25149',42,47,36,'9.09','p. 17 eq. 3','p. 19 eq. 5','p. 21 eq. 9','p. 1 front page, p. 17 switching frequency',(6,6)),
                                             ('lm5149','LM5149',80,85,55,'9.52','p. 18 eq. 4','p. 20 eq. 6','p. 22 eq. 10','p. 1 front page, p. 18 switching frequency',(6,6))):
    F[_s] = fam(family=_n,pad='AGND',parts={_n+'RGYR':dict(pkg='RGYF',pins=_p149,rows='')},
     summary=f'3.5-{_v} V input synchronous step-down controller for external N-channel transistors with an active filter for conducted noise, output 0.8 to {_vo} V, 100 kHz to 2.2 MHz by a resistor, peak current mode with a shunt or inductor sensing, 0.8 V reference or 3.3, 5 and 12 V by a resistor, 9.5 uA sleep current, spread spectrum',
     rows=f'''vin_V|{_vp[1]}|3.5//{_v}|1|recommended operating conditions
vin_abs_max_V|5|-0.3//{_ab}|1|VIN to PGND
vout_V|{_vp[1]}|0.8//{_vo}|1|recommended operating conditions
tj_max_C|6|-40//150|1|recommended operating conditions
{theta(6,'37.3 32 15.5 1.2 15.5 5.6')}
shutdown_uA|6|/2.3/3.8|1|EN at 0 V
standby_uA|6|/124/|1|not switching, EN 0.5 to 1 V
quiescent_uA|6|/9.5/19.7|1|sleep, output 3.3 V in regulation, no load
uvlo_rising_V|6|3.3/3.4/3.5|1|VCC
reference_V|7|795/800/808|0.001|
clock_kHz|8|1.98/2.2/2.42|1000|RT {_rt} kohm, VIN 12 V
on_time_min_ns|8|/50/|1|
off_time_min_ns|8|/90/|1|
limit_threshold_mV|9|49/60/73|1|ISNS+ to VOUT, peak
drv_high_source_A|8|/2.2/|1|HO
drv_high_sink_A|8|/3.2/|1|HO
drv_low_source_A|8|/2.2/|1|LO
drv_low_sink_A|{8 if _n=='LM25149' else 9}|/3.2/|1|LO
soft_start_ms|8|1.9/3/4.6|1|internal
tsd_C|9|/175/|1|''',
     literal=span(100,2200,'by the resistor at RT',_pr),
     equations=dict(clock_setting=_dcr('R_T = (1e6/f - 53)/45 (kohm, kHz)',_pc,f'2200 kHz: 8.9 kohm (computed), the table has {_rt}'),
      output_setting={**divider(.8,_po,5,10,'R_FB1','R_FB2'),'expr':'V_OUT = 0.8 V*(1 + R_FB1/R_FB2), R_FB1 from the output to FB, R_FB2 to ground; or FB to VDDA for 3.3 V, 24.9 kohm to VDDA for 5 V, 49.9 kohm for 12 V'},
      current_limit_setting=noset('R_S = 60 mV/(I_OUT(CL) + dI_L/2), between ISNS+ and VOUT',_pl,'5 mohm: 12 A peak (computed)')),gaps=[_fet])
F['lm25119'] = fam(family='LM25119',pad='EP',
 parts={'LM25119PSQX/NOPB':dict(pkg='RTV',pins='VCC1 LO1 PGND1 CSG1 CS1 RAMP1 SS1 VCCDIS FB1 COMP1 EN2 AGND RT RES COMP2 FB2 DEMB SS2 RAMP2 CS2 CSG2 PGND2 LO2 VCC2 SW2 HO2 HB2 UVLO VIN HB1 HO1 SW1 EP',rows='')},
 summary='4.5-42 V input dual synchronous step-down controller for external N-channel transistors, two outputs or two interleaved phases, 50 to 750 kHz by a resistor, 0.8 V reference, emulated peak current mode control',
 rows='''vin_V|5|4.5//42|1|recommended operating conditions
vin_abs_max_V|5|-0.3//45|1|VIN to AGND
tj_max_C|5|-40//125|1|recommended operating conditions
'''+theta(6,'36.7 20.9 9 0.2 8.9 2.2')+'''
quiescent_uA|6|/6/7.3|1000|both channels on, not switching
shutdown_uA|6|/15/33|1|
uvlo_rising_V|6|3.8/4/4.2|1|VCC
reference_V|7|0.788/0.8/0.812|1|
clock_kHz|7|180/200/220|1|RT 25 kohm
clock_10k_kHz|7|430/480/530|1|RT 10 kohm
clock_range_kHz|1|50//750|1|programmable range|text
current_sense_threshold_mV|7|106/120/134|1|CS to CSG
on_time_min_ns|7|/100/|1|HO, RAMP capacitor 50 pF
off_time_min_ns|7|220/320/430|1|HO
tsd_C|8|/165/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = 5.2e9/f_SW - 948 ohm (f_SW in Hz) from RT to AGND',src='ds',loc='p. 14 eq. 1',set_by='resistor',check='200 kHz: 25.1 kohm (computed)'),
  output_setting=divider(.8,'p. 26 eq. 33',3.3,2.21,'R_FB2','R_FB1'),
  current_limit_setting=noset('Peak current: I = 120 mV/R_S between CS and CSG (cycle by cycle), less half the ripple for the output current','p. 7 current limit threshold','10 mohm: 12 A peak (computed)')),
 gaps=_outside)
F['lm5140-q1'] = fam(family='LM5140-Q1',pad='EP',
 parts={'LM5140QRWGRQ1':dict(pkg='RWG',pins='SS2 COMP2 FB2 CS2 VOUT2 VCCX PG2 HOL2 HO2 SW2 HB2 LOL2 LO2 PGND2 VCC VCC PGND1 LO1 LOL1 HB1 SW1 HO1 HOL1 PG1 VIN VOUT1 CS1 FB1 COMP1 SS1 EN1 RES DEMB ILSET AGND VDDA OSC SYNIN SYNOUT EN2 EP',rows='')},
 summary='3.8-65 V input dual synchronous step-down controller for external N-channel transistors, two interleaved channels, 2.2 MHz or 440 kHz by a pin, 1.2 V reference or fixed 3.3, 5 and 8 V outputs, peak current mode, 35 uA standby current, automotive',
 rows='''vin_V|6|3.8//65|1|recommended operating conditions
vin_abs_max_V|5|-0.3//70|1|VIN
vout_V|6|1.5//15|1|recommended operating conditions, VOUT1 and VOUT2
tj_max_C|6|-40//150|1|recommended operating conditions
'''+theta(6,'34.8 22.8 9.5 1.3 9.4 0.3')+'''
shutdown_uA|7|/9/12.5|1|both channels off
quiescent_uA|7|/35/|1|channel 1 in regulation, channel 2 off, no load, not switching, DEMB at ground
uvlo_rising_V|7|3.25/3.4/3.55|1|VCC
reference_V|8|1.19/1.2/1.21|1|
clock_kHz|9|2060/2200/2340|1|OSC at VDDA, VIN 8 to 18 V
clock_low_kHz|9|410/440/470|1|OSC at ground, VIN 8 to 18 V
on_time_min_ns|9|/45/|1|
off_time_min_ns|10|//100|1|
limit_threshold_mV|7|66/73/80|1|ILSET at VDDA, CS to VOUT, peak
limit_threshold_low_mV|7|44/48/53|1|ILSET at ground, CS to VOUT, peak
drv_high_source_A|8|/3.25/|1|HO
drv_high_sink_A|8|/4.25/|1|HO
drv_low_source_A|9|/3.25/|1|LO
drv_low_sink_A|9|/4.25/|1|LO
soft_start_current_uA|9|16/22/28|1|SS
tsd_C|9|/175/|1|''',
 literal=span(350,2600,'with a clock at SYNIN: 350 to 550 kHz at the 440 kHz setting, 1800 to 2600 kHz at the 2.2 MHz setting; nothing between','p. 9 SYN input'),
 equations=dict(clock_setting=dict(expr='OSC at VDDA: 2.2 MHz; OSC at ground: 440 kHz; read once at power-up; a clock at SYNIN moves it',src='ds',loc='p. 16 oscillator',set_by='pin',check='OSC at VDDA: 2060 to 2340 kHz (table)'),
  output_setting=dict(expr='VOUT1: FB1 at VDDA 3.3 V, at ground 5 V; VOUT2: FB2 at VDDA 5 V, at ground 8 V; with a divider R_FB2 = (V_OUT/1.2 V - 1)*R_FB1, R_FB2 from the output to FB, R_FB1 (10 to 20 kohm) to ground',src='ds',loc='p. 20 eq. 3',check='V_OUT 5.5 V, R_FB1 10 kohm: 35.8 kohm (example of the sheet)'),
  current_limit_setting=noset('Peak inductor current = 73 mV or 48 mV (ILSET at VDDA or ground) over R_SENSE between CS and VOUT','p. 21 current sense','10 mohm, ILSET at VDDA: 7.3 A (computed)')),
 gaps=[_outside[0]])
F['lm25010'] = fam(family='LM25010',pad='EP',
 parts={'LM25010SD/NOPB':dict(pkg='DPR',pins='SW BST ISEN SGND RTN FB SS RON/SD VCC VIN EP',f='WSON-10',rows=theta(5,'36 31.9 13.2 0.3 13.5 3')),
  'LM25010MH/NOPB':dict(pkg='PWP14A',pins='NC SW BST ISEN SGND RTN NC NC FB SS RON/SD VCC VIN NC EP',f='HTSSOP-14',rows=theta(5,'41.1 26.5 22.5 0.7 22.2 3.3'))},
 summary='6-42 V input, 1 A step-down converter with an integrated 0.35 ohm switch and an external diode, constant on-time without loop compensation, up to 1 MHz by a resistor, valley current limit, external soft start, 2.5 V reference, {f}',
 rows='''vin_V|4|6//42|1|recommended operating conditions
vin_abs_max_V|4|-0.3//45|1|VIN to RTN
iout_max_A|4|//1|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/645/920|1|not switching
shutdown_uA|5|/90/170|1|RON/SD at 0 V
current_limit_A|5|1/1.25/1.5|1|current out of ISEN|type:valley
reference_V|5|2.445/2.5/2.55|1|TJ up to 125 C
switch_high_side_mohm|6|/0.35/0.8|1000|200 mA, TJ up to 125 C
off_time_min_ns|6|/260/|1|
tsd_C|6|/175/|1|
''',
 equations=cot('f = V_OUT*(V_IN - 1.4)/(V_IN*1.18e-10*(R_ON + 1400)) (Hz, V, ohm), R_ON from VIN to RON/SD, in continuous conduction; t_ON = 1.18e-10*(R_ON + 1400)/(V_IN - 1.4) + 67 ns','p. 11 eq. 5 and 7',5,200,5*(24-1.4)/(24*1.18e-10*201400)/1e3,divider(2.5,'p. 14 eq. 10',5,1)),
 gaps=nocot()+[('on_time_min_ns','the sheet gives the shortest on-time as an equation of input and output voltage (p. 11 eq. 8), not a value')])
F['lm5012'] = fam(family='LM5012',pad='EP',
 parts={'LM5012DDAR':dict(pkg='DDA8',pins='GND VIN EN/UVLO RON FB PGOOD BST SW EP',rows='')},
 summary='6-100 V input, 2.5 A step-down converter with an integrated 0.25 ohm switch and an external diode, constant on-time without loop compensation, up to 1 MHz by a resistor, 10 uA sleep current, power good, 1.2 V reference, HSOIC-8',
 rows='''vin_V|6|6//100|1|recommended operating conditions
vin_abs_max_V|5|-0.3//100|1|VIN to GND
sw_abs_max_V|5|-1.5//100|1|SW to GND
iout_max_A|1|/2.5/|1|front page|text
tj_max_C|5|-40//150|1|absolute maximum
'''+theta(6,'34.8 22.8 9.5 0.3 9.4 1.3')+'''
quiescent_uA|6|/10/20|1|sleep, EN at 2.5 V, not switching
shutdown_uA|6|/3.1/9.9|1|EN/UVLO at 0 V
reference_V|6|1.181/1.2/1.218|1|
on_time_min_ns|13|/50/|1|lowest on-time for proper operation|text
switch_high_side_mohm|7|/0.25/|1000|
current_limit_A|7|2.8/3.2/3.6|1||type:peak
tsd_C|7|/175/|1|
''',
 equations=cot('f = 2500*V_OUT/R_ON (kHz, V, kohm), R_ON from RON to GND, in continuous conduction; t_ON = R_ON/(2.5*V_IN) (us, kohm, V)','p. 13 eq. 3 and 4',12,100,2500*12/100,divider(1.2,'p. 13 eq. 2',12,49.9,top='R_FB1',low='R_FB2')),
 gaps=nocot('1000 kHz','the table of recommended conditions'))
F['lm5156'] = fam(family='LM5156 and LM51561 (hiccup mode protection)',pad='EP',
 parts={_n+'DSSR':dict(pkg='DSS12',pins='BIAS VCC GATE GND CS COMP DITHOFF FB SS RT PGOOD UVLO/SYNC EP',m=_m,rows='hiccup_enable_cycles_count|7|/64/|1|overload cycles before hiccup mode' if _n=='LM51561' else '') for _n,_m in (('LM5156','no hiccup mode'),('LM51561','hiccup mode overload protection'))},
 summary='2.97-60 V supply low-side controller for an external N-channel MOSFET, for boost, SEPIC and flyback converters, peak current mode, 100 kHz to 2.2 MHz set by a resistor, synchronizable, spread spectrum, 1 V reference, external compensation, {m}',
 rows='''vin_V|6|2.97//60|1|BIAS, recommended operating conditions
vin_abs_max_V|5|-0.3//65|1|BIAS to GND
tj_max_C|6|-40//125|1|recommended operating conditions
'''+theta(6,'63.1 62.4 31.6 2.2 31.5 10.7')+'''
shutdown_uA|6|/2.6/5|1|BIAS 12 V, UVLO 0 V
quiescent_uA|6|/490/550|1|operating, BIAS 12 V, UVLO 2 V, FB at the reference, RT 220 kohm
vcc_V|6|6.5/6.85/7|1|BIAS 8 V, no load
uvlo_rising_V|6|2.75/2.85/2.95|1|VCC
en_threshold_V|7|0.4/0.52/0.7|1|EN rising
uvlo_threshold_V|7|1.425/1.5/1.575|1|UVLO rising
soft_start_current_uA|7|9/10/11|1|
clock_kHz|7|1980/2200/2420|1|RT 9.09 kohm
clock_220k_kHz|7|85/100/115|1|RT 220 kohm
clock_range_kHz|6|100//2200|1|recommended operating conditions
on_time_min_ns|7|/50/|1|RT 9.09 kohm
duty_max_pct|7|80/85/90|1|RT 9.09 kohm; 93 typ (90 to 96) at 220 kohm
current_sense_threshold_mV|7|93/100/107|1|CS to GND
slope_compensation_uA|7|22.5/30/37.5|1|peak current out of CS, RT 220 kohm
reference_V|7|0.99/1/1.01|1|
ovp_pct|7|107/110/113|1|of the reference, FB rising
tsd_C|8|/175/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = 2.21e10/f_RT(typ) - 955 (ohm, Hz), R_T from RT to GND',src='ds',loc='p. 17 eq. 5',set_by='resistor',check='2200 kHz: 9.09 kohm (computed), as in the table'),
  output_setting=divider(1,'p. 23 eq. 14',12,10,'R_FBT','R_FBB'),
  current_limit_setting=noset('I_PEAK-CL = (100 mV - 30 uA*R_SL*(f_RT/f_SYNC)*D)/R_S','p. 22 eq. 10','R_S 8 mohm, R_SL 0: 12.5 A (computed)')),
 gaps=_outside)
F['lm5170'] = fam(family='LM5170',pad='EP',
 parts={'LM5170PHPR':dict(pkg='PHP48',pins='CSA2 CSB2 NC VINX NC VIN NC RAMP2 OVPA UVLO COMP2 SS SW2 HB2 HO2 NC LO2 PGND VCC LO1 NC HO1 HB1 SW1 OVPB COMP1 nFAULT RAMP1 OPT IPK VCCA NC BRKS BRKG CSB1 CSA1 IOUT1 IOUT2 EN1 SYNCIN SYNCOUT ISETD EN2 DIR ISETA AGND OSC DT EP',rows='')},
 summary='6-85 V high-voltage port, up to 60 V low-voltage port, two-phase bidirectional synchronous buck or boost controller for external N-channel transistors that regulates the average channel current by an analog or PWM command, 50 to 500 kHz by a resistor, needs a 10 V supply at VCC, HTQFP-48',
 rows='''vin_V|6|6//85|1|high-voltage port, recommended operating conditions
vin_abs_max_V|6|-0.3//95|1|VIN, VINX to AGND
vout_V|6|0//60|1|low-voltage port, buck mode, recommended operating conditions
vcc_V|6|9//12|1|external supply at VCC, recommended operating conditions
tj_max_C|7|-40//125|1|recommended operating conditions
'''+theta(7,'25.1 15.6 8.5 0.2 8.5 1.1')+'''
shutdown_uA|7|//20|1|into VIN, UVLO at 0 V
quiescent_uA|7|//10|1000|into VCC, standby, not switching
clock_kHz|9|90/100/110|1|OSC 40 kohm
clock_10k_kHz|9|335/375/410|1|OSC 10 kohm
clock_range_kHz|7|50//500|1|recommended operating conditions
off_time_min_ns|8|150/200/250|1|
current_command_gain_mV_V|8|19.7/20/20.3|1|average CSA to CSB voltage over the ISETA voltage, 50 mV
drv_high_source_A|9|/4/|1|HO
drv_high_sink_A|9|/5/|1|HO
drv_low_source_A|9|/4/|1|LO
drv_low_sink_A|9|/5/|1|LO
soft_start_current_uA|10|/25/|1|SS at 0 V
tsd_C|10|/175/|1|''',
 equations=dict(clock_setting=dict(expr='R_OSC = 40 kohm*100 kHz/f_OSC, from OSC to AGND',src='ds',loc='p. 27 eq. 17',set_by='resistor',check='100 kHz: 40 kohm (computed), as in the table; at 10 kohm the table has 375 kHz, not the 400 kHz of the equation'),
  output_setting=noset('no voltage loop inside: average channel current = 20 mV/V*V_ISETA/R_CS; a fixed or regulated output voltage needs a loop outside that drives ISETA','p. 8 ISET input','V_ISETA 2.5 V, 1 mohm: 50 A (computed)')),
 gaps=[_outside[0],('reference_V','a current controller: the sheet has no voltage reference for the output'),('on_time_min_ns','the sheet prints only the minimum off-time')])
F['lm5177'] = fam(family='LM5177',pad='EP',
 parts={'LM5177DCPR':dict(pkg='DCP38',pins='BIAS NC VIN EN/UVLO NC IMONOUT nFLT HO1_LL HO2_LL DTRK SYNC MODE CFG SLOPE RT SS/ATRK AGND COMP FB VOUT NC ISNSN ISNSP NC SW2 HB2 HO2 NC LO2 PGND VCC LO1 NC HO1 HB1 SW1 CSA CSB EP',rows='')},
 summary='3.5-60 V input synchronous four-switch buck-boost controller for external N-channel transistors, output 3.3 to 60 V, 100 to 600 kHz by a resistor, 1 V reference, peak current mode, bidirectional, average current monitor or limiter, 60 uA quiescent current, HTSSOP-38',
 rows='''vin_V|7|2.9//60|1|VIN sense, recommended operating conditions; below 3.5 V only with BIAS above 3.5 V
vin_abs_max_V|6|-0.3//85|1|VIN to AGND
vout_V|7|3.3//60|1|recommended operating conditions
tj_max_C|7|-40//125|1|recommended operating conditions
'''+theta(7,'33.6 18.4 15.2 0.5 15 1.2')+'''
shutdown_uA|8|/2.8/5|1|into VIN, EN at 0 V
quiescent_uA|8|/60/90|1|into BIAS, EN at 3.3 V, FB above 1 V
uvlo_rising_V|8|3.4/3.45/3.5|1|VCC
reference_V|10|0.99/1/1.01|1|
clock_kHz|9|540/600/660|1|RT 49.9 kohm
clock_316k_kHz|9|90/100/110|1|RT 316 kohm
clock_range_kHz|7|100//600|1|recommended operating conditions
on_time_min_ns|9|/197/|1|buck mode, RT 49.9 kohm; 154 typ in boost mode
limit_threshold_mV|9|38.5/50/58.5|1|CSA to CSB, peak
average_current_threshold_mV|10|49/50/51.7|1|ISNSP to ISNSN, limiter on, 25 C
soft_start_current_uA|9|8.9/10/11|1|SS/ATRK
tsd_C|11|/164/|1|''',
 equations=dict(clock_setting=dict(expr='R_T = (1/f_SW - 20 ns)*30.3e9 ohm/s from RT to ground',src='ds',loc='p. 23 eq. 2',set_by='resistor',check='600 kHz: 49.9 kohm (computed), as in the table'),
  output_setting=divider(1,'p. 39 eq. 18',16,4.77,'R_FB,top','R_FB,bot'),
  current_limit_setting=noset('Peak inductor current = 50 mV/R_CS between CSA and CSB','p. 9 current sense','5 mohm: 10 A (computed)')),
 gaps=[_outside[0]])
F['lm5190'] = fam(family='LM5190',pad='EP',
 parts={'LM5190RGYR':dict(pkg='RGYC',pins='ISET RT COMP FB AGND IMON/ILIM VCC PGND LO VIN HO SW CBOOT BIAS PGOOD FPWM/SYNC EN ISNS+ VOUT EP',rows='')},
 summary='5-80 V input synchronous step-down controller for external N-channel transistors with constant current and constant voltage loops, output 0.8 to 79 V, 100 kHz to 2.2 MHz by a resistor, 7.5 V gate drive, 0.8 V reference or fixed 5 and 12 V, 15 uA sleep current',
 rows='''vin_V|6|5//80|1|recommended operating conditions
vin_abs_max_V|6|-0.3//85|1|VIN to AGND
vout_V|6|0.8//79|1|recommended operating conditions
tj_max_C|6|-40//150|1|recommended operating conditions
'''+theta(7,'44.8 40.1 21.1 0.9 21.0 6.0')+'''
shutdown_uA|7|/2.3/4.5|1|EN at 0 V
standby_uA|7|/100/|1|not switching, EN 0.5 to 1 V
quiescent_uA|7|/15/30|1|sleep, VIN 24 V, VOUT and BIAS at 5 V
uvlo_rising_V|7|4.65/4.8/4.95|1|VCC
en_threshold_V|7|0.95/1.0/1.05|1|EN rising
reference_V|7|792/800/808|0.001|
clock_kHz|8|2.0/2.2/2.4|1000|RT 10 kohm to AGND, VIN 12 V
clock_242k_kHz|8|90/100/110|1|RT 242 kohm to AGND, VIN 12 V
on_time_min_ns|8|/26/50|1|
limit_threshold_mV|8|54/60/68|1|ISNS+ to VOUT, peak
soft_start_ms|2|/2.75/|1|internal|text
tsd_C|8|/175/|1|''',
 literal=span(100,2200,'by the resistor at RT','p. 1 front page, p. 15 switching frequency'),
 equations=dict(clock_setting=dict(expr='R_RT = (1e6/f_SW - 59)/41 (kohm, kHz), to AGND (fixed) or VCC (spread spectrum)',src='ds',loc='p. 16 eq. 1',set_by='resistor',check='400 kHz: 59.5 kohm (example of the sheet)'),
  output_setting={**divider(.8,'p. 17 eq. 4',12,7.15,'R_FBT','R_FBB'),'expr':'V_OUT = 0.8 V*(1 + R_FBT/R_FBB), R_FBT from the output to FB, R_FBB to ground; or FB to AGND for 5 V, to VCC for 12 V'},
  current_limit_setting=noset('R_S = 60 mV/(I_OUT(CL) + dI_L/2), between ISNS+ and VOUT; the constant-current loop limits lower by the resistor at IMON/ILIM','p. 18 eq. 8','5 mohm: 12 A peak (computed)')),
 gaps=[_outside[0]])
# --- batch 30: notebook charge controllers and switching chargers with power path
PACKAGE['RUY'] = ('RUY0028A','WQFN-28 (RUY0028A)',[4,4,.8],quad(28,3.8,.4,.6,.2,2.6),'0.6 0.2 0.4 3.8 2.6')
PACKAGE['YFF30'] = ('YFF0030','DSBGA-30 (YFF0030)',[2.4,2.0,.625],[[f'{"ABCDEF"[r]}{c+1}',round((c-2)*.4,4),round((r-2.5)*.4,4),.23,.23] for r in range(6) for c in range(5)],'0.4 0.23')
_host = [('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','no ratio: a clamp, see iprecharge_A'),('iterm_ratio','no termination in the chip: the host stops the charge'),
  ('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),
  ('quiescent_uA','the sheet gives input currents only while switching, for a given gate charge'),('battery_leakage_uA','see battery_standby_uA'),*BY_DIVIDER[2:]]
_nvdc = 'VBUS ACN ACP CHRG_OK {otg} ILIM_HIZ VDDA IADPT IBAT PSYS PROCHOT SDA SCL CMPIN CMPOUT COMP1 COMP2 CELL_BATPRESZ SRN SRP BATDRV VSYS SW2 HIDRV2 BTST2 LODRV2 PGND REGN LODRV1 BTST1 HIDRV1 SW1 EP'
for _s,_bus,_cells,_vop,_vrg,_ovp,_uv,_lines,_clk,_reg in (
  ('bq25730','I2C','one to five',26,'10|1.024//23.00','26.0/26.8/27.7','2.35/2.55/2.80',dict(absp=8,rng=9,smin='9|1.00//23.00',sens=10,isens=11,pre=10,gain=13,regn=12,uv=14,st=14,lowv=15,ovp=15,bat=12,tsd=16,tj=9,th=9,rh=17,rl=18,lo4='/6.8/',lo4o='2.2 typ'),
     ('17|680/800/920|1|REG0x01[1] = 0; 400 typ with it at 1',340,920,'400 typ and 800 typ','p. 17 PWM switching frequency','Register: 800 kHz with REG0x01[1] = 0, 400 kHz with 1','two settings: 340 to 460 and 680 to 920 kHz'),
     ('ChargeCurrent() register in 128 mA steps, 0 to 16.256 A, with a 5 mohm sense resistor; 64 mA steps to 8.128 A with 10 mohm','p. 49 charge current register','register 1000h, 64 steps: 8192 mA at 5 mohm')),
  ('bq25720','SMBus','one to four',26,'10|1.024//19.2','26.0/26.8/27.7','2.35/2.55/2.80',dict(absp=8,rng=9,smin='9|1.00//19.2',sens=10,isens=11,pre=10,gain=13,regn=12,uv=14,st=14,lowv=15,ovp=15,bat=12,tsd=17,tj=9,th=9,rh=18,rl=18,lo4='/7.6/',lo4o='2.9 typ'),
     ('17|1020/1200/1380|1|REG0x12[9] = 0; 800 typ with it at 1',680,1380,'800 typ and 1200 typ','p. 17 and p. 18 PWM switching frequency','Register: 1.2 MHz with REG0x12[9] = 0, 800 kHz with 1','two settings: 680 to 920 and 1020 to 1380 kHz'),
     ('ChargeCurrent() register in 64 mA steps, 0 to 8.128 A, with a 10 mohm sense resistor; full range 16.256 A with 5 mohm','p. 45 charge current register, p. 56','register 1000h, 64 steps: 4096 mA at 10 mohm')),
  ('bq25710','SMBus','one to four',24,'11|1.024//19.2','25/26/27','2.30/2.55/2.80',dict(absp=9,rng=10,smin='10|1.024//19.2',sens=11,isens=12,pre=11,gain=13,regn=12,uv=14,st=14,lowv=15,ovp=15,bat=13,tsd=16,tj=9,th=10,rh=17,rl=17,lo4='/7.6/',lo4o='2.9 typ'),
     ('17|1020/1200/1380|1|REG0x12[9] = 0; 800 typ with it at 1',680,1380,'800 typ and 1200 typ','p. 17 PWM switching frequency','Register: 1.2 MHz with REG0x12[9] = 0, 800 kHz with 1','two settings: 680 to 920 and 1020 to 1380 kHz'),
     ('ChargeCurrent() register in 64 mA steps, 64 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 55 charge current register','register 1000h, 64 steps: 4096 mA at 10 mohm'))):
    _p = _lines; _abs = 30 if _s=='bq25710' else 32
    F[_s] = fam(family=_s.upper(),cls='charger',
     parts={_s.upper()+'RSNR':dict(pkg='RSNB',pins=_nvdc.format(otg='OTG/VAP' if _s=='bq25710' else 'OTG/VAP/FRS'),rows='')},
     summary=f'3.5-26 V input buck-boost battery charge controller for {_cells} lithium cells, set over {_bus}, narrow voltage DC power path, four external N-channel transistors, '+('400 or 800 kHz' if _s=='bq25730' else '800 kHz or 1.2 MHz')+f', output of 3 to {"20.8" if _s=="bq25710" else "24"} V back to the input',
     rows=f'''vin_V|{_p['rng']}|3.5//26|1|input operating range, table{"; recommended up to 24 V" if _vop==24 else ""}
vin_abs_max_V|{_p['absp']}|-0.3//{_abs}|1|VBUS
sw_abs_max_V|{_p['absp']}|-2//{_abs}|1|SW1, SW2; -4 V for 25 ns
vreg_V|{_vrg}|1|register range
vsys_min_V|{_p['smin']}|1|register range
charge_sense_mV|{_p['sens']}|0//81.28|1|SRP to SRN
input_sense_mV|{_p['isens']}|0.5//64|1|ACP to ACN
iprecharge_A|{_p['pre']}|/384/|0.001|clamp of the precharge current, two or more cells
sense_gain_input_V_V|{_p['gain']}|/20/|1|IADPT pin, one of two settings
regn_V|{_p['regn']}|5.7/6/6.3|1|VBUS 10 V
uvlo_rising_V|{_p['uv']}|{_uv}|1|VBUS rising
start_vbus_V|{_p['st']}|3.2/3.5/3.9|1|VBUS rising, converter enable
vin_ovp_V|{_p['ovp']}|{_ovp}|1|VBUS rising
battery_standby_uA|{_p['bat']}|/22/45|1|VBAT 18 V, low power mode
tsd_C|{_p['tsd']}|/155/|1|temperature increasing
clock_kHz|{_clk[0]}
drv_high_pull_up_ohm|{_p['rh']}|/6/|1|HIDRV1 and HIDRV2
drv_high_pull_down_ohm|{_p['rh']}|/1.3/2.2|1|HIDRV1; HIDRV2 1.5 typ, 2.4 max
drv_low_pull_up_ohm|{_p['rl']}|/6/|1|LODRV1; LODRV2 {_p['lo4'].strip('/')} typ
drv_low_pull_down_ohm|{_p['rl']}|/1.7/2.6|1|LODRV1; LODRV2 {_p['lo4o']}, 4.6 max
tj_max_C|{_p['tj']}|-20//125|1|recommended operating conditions
'''+theta(_p['th'],'37.2 26.1 7.8 0.3 7.8 2.3'),
     literal=dict(clock_range_kHz=dict(min=_clk[1],max=_clk[2],cond=_clk[3]+', the two register settings, with tolerance',src='ds',loc=_clk[4],method='text')),
     equations=dict(clock_setting=dict(expr=_clk[5],set_by='register',src='ds',loc=_clk[4],check=_clk[6]),charge_current=noset(*_reg)),
     gaps=[*_host,('vprecharge_V','the threshold between precharge and fast charge follows the minimum system voltage; the sheet prints only the falling threshold for one cell, 2.8 V typ')])
_hpb = [('prog_gain_V','the charge current is set in a register'),('iprecharge_ratio','no ratio: the current is held low by a clamp below the battery threshold'),('iterm_ratio','no termination in the chip: the host stops the charge'),
  ('recharge_drop_V','the host restarts the charge'),('icharge_max_A','follows the transistors and the sense resistor: 81.28 mV over R_SR at most'),*BY_DIVIDER[2:]]
_ruy = 'ACN ACP CMSRC ACDRV ACOK ACDET IADP {a} PMON PROCHOT SDA SCL CMPIN CMPOUT BATPRES {b} {c} BATDRV SRN SRP ILIM GND LODRV REGN BTST HIDRV PHASE VCC EP'
F['bq24780s'] = fam(family='bq24780S',cls='charger',
 parts={'BQ24780SRUYR':dict(pkg='RUY',pins=_ruy.format(a='IDCHG',b='TB_STAT',c='BATSRC'),rows='')},
 summary='4.5-24 V input step-down battery charge controller for one to four lithium cells, set over SMBus, hybrid boost mode that adds battery power to the adapter, processor hot output and power monitor, 600 kHz to 1 MHz, external N-channel transistors and power path selector',
 rows='''vin_V|6|4.5//24|1|VCC, ACP and ACN operating range
vin_abs_max_V|5|-0.3//30|1|VCC
sw_abs_max_V|5|-2//30|1|PHASE; -4 V at 2 % duty cycle
vreg_V|6|1.024//19.2|1|register range
charge_sense_mV|6|0//81.28|1|SRP to SRN
input_sense_mV|7|0//80.64|1|ACP to ACN
sense_gain_V_V|7|/20/|1|IADP pin over the sense voltage; 40 by a register bit
regn_V|8|5.7/6/6.3|1|
uvlo_rising_V|8|2.4/2.6/2.8|1|VCC rising
battery_leakage_uA|8|//5|1|VBAT 16.8 V, VCC disconnected from the battery, low power mode
battery_standby_uA|8|/25/44|1|VBAT 16.8 V, VCC connected to the battery, low power mode, TJ 0 to 85 C
quiescent_uA|8|/1.6/3|1000|into VCC, ACP, ACN, ACDRV and CMSRC, charge enabled, not switching
standby_uA|8|/0.65/0.8|1000|as above, charge disabled
acok_V|8|2.375/2.4/2.425|1|ACDET rising
vin_ovp_V|9|24/26/28|1|VCC rising
vprecharge_V|9|2.3/2.5/2.8|1|SRN falling; 200 mV hysteresis; below it the charge current is held at 5 mV over the sense resistor
tsd_C|9|/155/|1|20 C hysteresis
clock_kHz|10|680/800/920|1|REG0x12[9:8] = 01; 600 typ with 00, 1000 typ with 10
drv_high_pull_up_ohm|10|/6/10|1|HIDRV
drv_high_pull_down_ohm|10|/0.9/1.4|1|HIDRV
drv_low_pull_up_ohm|10|/7.5/12|1|LODRV
drv_low_pull_down_ohm|10|/0.75/1.25|1|LODRV
tj_max_C|5|-20//125|1|recommended operating conditions
'''+theta(6,'33.3 29.7 6.5 0.3 6.5 1.3'),
 literal=dict(clock_range_kHz=dict(min=510,max=1150,cond='600, 800 and 1000 typ over the register settings, with tolerance',src='ds',loc='p. 10 PWM oscillator',method='text')),
 equations=dict(clock_setting=dict(expr='Register REG0x12[9:8]: 600 kHz with 00, 800 kHz with 01, 1 MHz with 10',set_by='register',src='ds',loc='p. 10 PWM oscillator',check='01: 680 to 920 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 128 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 32 charge current register','register 1000h: 4096 mA at 10 mohm')),
 gaps=_hpb)
F['bq24800'] = fam(family='BQ24800',cls='charger',
 parts={'BQ24800RUYR':dict(pkg='RUY',pins=_ruy.format(a='IDCHG',b='BST_STAT',c='BATSRC'),rows='')},
 summary='4.5-24 V input step-down battery charge controller for one to four lithium cells, set over SMBus, hybrid and battery-only boost modes, processor hot output and power monitor, 300 to 800 kHz, external N-channel transistors and power path selector',
 rows='''vin_V|8|4.5//24|1|input operating range
vin_abs_max_V|6|-0.3//30|1|VCC
sw_abs_max_V|6|-2//30|1|PHASE; -4 V at 2 % duty cycle
vreg_V|9|1.024//19.2|1|register range in 16 mV steps
icharge_range_A|9|0//8128|0.001|register range with a 10 mohm sense resistor
sense_gain_V_V|11|/20/|1|IADP pin over the sense voltage
regn_V|7|5.7/6.0/6.3|1|VCC 10 V
uvlo_rising_V|8|2.4/2.6/2.8|1|VCC rising
battery_leakage_uA|7|//5|1|VBAT 16.8 V, VCC disconnected from the battery, low power mode
battery_standby_uA|7|/25/44|1|VBAT 16.8 V, VCC connected to the battery, TJ 0 to 85 C
quiescent_uA|7|/1.60/3.00|1000|charge enabled, not switching
standby_uA|7|/0.65/0.80|1000|charge disabled
acok_V|8|2.375/2.4/2.43|1|ACDET rising
vin_ovp_V|8|24/26/28|1|VCC rising
vprecharge_V|25|/2.5/|1|SRN falling; below it the charge current is held at 0.5 A with 10 mohm|text
charge_ocp_sense_mV|12|80/90/100|1|SRP to SRN, cycle by cycle, 4 A setting and above
tsd_C|12|/155/|1|temperature increasing
clock_kHz|12|680/800/920|1|REG0x12[9:8] = 01; 600 typ with 00, 300 with 10, 400 with 11
drv_high_pull_up_ohm|12|/6/10|1|HIDRV
drv_high_pull_down_ohm|12|/0.9/1.4|1|HIDRV
drv_low_pull_up_ohm|12|/7.5/12|1|LODRV
drv_low_pull_down_ohm|12|/0.75/1.25|1|LODRV
tj_max_C|6|-40//125|1|recommended operating conditions
'''+theta(7,'33.3 29.7 6.5 0.3 6.5 1.3'),
 literal=dict(clock_range_kHz=dict(min=255,max=920,cond='300, 400, 600 and 800 typ over the register settings, with tolerance',src='ds',loc='p. 12 PWM switching frequency',method='text')),
 equations=dict(clock_setting=dict(expr='Register REG0x12[9:8]: 600 kHz with 00, 800 kHz with 01, 300 kHz with 10, 400 kHz with 11',set_by='register',src='ds',loc='p. 12 PWM switching frequency',check='01: 680 to 920 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 128 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 9 charge current regulation, p. 26','register 1000h: 4096 mA at 10 mohm')),
 gaps=_hpb)
F['bq24773'] = fam(family='bq24770 and bq24773',cls='charger',
 parts={f'BQ2477{n}RUYR':dict(pkg='RUY',pins=_ruy.format(a='IBAT',b='CELL',c='BAT'),m=m,rows='') for n,m in (('0','SMBus, 800 kHz by default'),('3','I2C, 1.2 MHz by default'))},
 summary='4.5-24 V input step-down battery charge controller for one to four lithium cells with narrow voltage DC power path, processor hot output and power monitor, 600 kHz to 1.2 MHz, external N-channel transistors, set over {m}',
 rows='''vin_V|6|4.5//24|1|input operating range
vin_abs_max_V|5|-0.3//30|1|VCC
sw_abs_max_V|5|-2.0//30|1|PHASE; -4 V at 2 % duty cycle
vreg_V|7|1.024//19.2|1|register range
vsys_min_V|6|1.024//19.2|1|register range
charge_sense_mV|7|0//81.28|1|SRP to SRN
iprecharge_A|7|/384/|0.001|clamp of the precharge current
regn_V|8|5/5.5/6|1|VCC above 10 V
uvlo_rising_V|9|2.5/2.7/2.9|1|VCC rising
battery_standby_uA|9|/22/30|1|VBAT 16.8 V, low power mode; 114 typ, 150 max with it off
quiescent_uA|9|/650/815|1|adapter standby, 20 V, VBAT 12.6 V
acok_V|9|2.37/2.4/2.43|1|ACDET rising
vin_ovp_V|9|24/26/28|1|VCC rising
vprecharge_V|10|5.96/6.17/6.37|1|two to four cells, rising; 2.89 min, 3.10 typ, 3.31 max for one cell
tsd_C|10|/155/|1|20 C hysteresis
clock_kHz|11|680/800/920|1|register 0x12[9:8] = 01, default of the bq24770; 1200 typ with 11, default of the bq24773
drv_high_pull_up_ohm|11|/4/|1|HIDRV
drv_high_pull_down_ohm|11|/0.65/1.3|1|HIDRV
drv_low_pull_up_ohm|11|/5.5/|1|LODRV
drv_low_pull_down_ohm|11|/1/1.45|1|LODRV
tj_max_C|6|-20//125|1|recommended operating conditions
'''+theta(6,'33.3 29.7 6.5 0.3 6.5 1.3'),
 literal=dict(clock_range_kHz=dict(min=510,max=1380,cond='600, 800, 1000 and 1200 typ over the register settings, with tolerance',src='ds',loc='p. 11 PWM oscillator',method='text')),
 equations=dict(clock_setting=dict(expr='Register 0x12[9:8]: 600 kHz with 00, 800 kHz with 01, 1 MHz with 10, 1.2 MHz with 11',set_by='register',src='ds',loc='p. 11 PWM oscillator, p. 3 device comparison',check='01: 680 to 920 kHz'),
  charge_current=noset('ChargeCurrent() register in 64 mA steps, 128 mA to 8.128 A, with a 10 mohm sense resistor; other resistors scale it by 10 mohm/R_SR','p. 32 charge current register','register 1000h: 4096 mA at 10 mohm')),
 gaps=[*[x for x in _hpb if x[0]!='iprecharge_ratio'],('iprecharge_ratio','no ratio: a clamp, see iprecharge_A'),('battery_leakage_uA','see battery_standby_uA')])
F['bq25886'] = fam(family='BQ25886',cls='charger',
 parts={'BQ25886RGER':dict(pkg='RGEH',pins='D- STAT CE GND OTG VSET TS ILIM PG ICHGSET REGN BTST BAT BAT SYS SYS SW SW GND GND PMID PMID VBUS D+ EP',rows='')},
 summary='4.3-6.2 V input, 2.2 A stand-alone switching charger for two lithium cells in series from a 5 V source (step-up), 1.5 MHz, power path with integrated switches, charge voltage and current by resistors, 5 V output from the battery',
 rows='''vin_V|7|4.3//6.2|1|VBUS operating range
vin_abs_max_V|6|-0.3//20|1|VBUS, converter not switching
sw_abs_max_V|6|-0.3//13|1|SW
uvlo_rising_V|7|/3.3/3.68|1|VBUS rising, no battery
iin_max_A|6|//3.3|1|recommended operating conditions, average
vreg_V|7|8.358/8.4/8.442|1|two cells, VSET open; 8.2, 8.7 or 8.8 V by the resistor at VSET
icharge_max_A|8|30//2200|0.001|charge current regulation range
charge_gain_kohm_A|8|/3810/|0.001|resistance at ICHGSET per ampere
iprecharge_ratio|19|/1/|0.1|1/10 of the charge current|text
iterm_ratio|19|/1/|0.1|1/10 of the charge current|text
vprecharge_V|8|5.7/6/6.3|1|two cells, precharge to fast charge
recharge_drop_V|8|/200/|0.001|below the regulated voltage
quiescent_uA|7|/1.5/3|1000|into VBUS, converter not switching
battery_standby_uA|7|/12/20|1|out of BAT
switch_high_side_mohm|8|/32/47|1|SW to SYS, TJ -40 to 125 C
switch_low_side_mohm|8|/42/63|1|SW to GND, TJ -40 to 125 C
rds_on_bat_mohm|8|/18/23|1|SYS to BAT, TJ -40 to 85 C
rds_on_in_mohm|8|/33/51|1|blocking switch, VBUS to PMID, TJ -40 to 125 C
tj_reg_C|9|/120/|1|junction temperature regulation
tsd_C|9|/150/|1|recovers at 120 C
clock_kHz|10|1.35/1.5/1.65|1000|
vin_ovp_V|7|6.2//6.6|1|VBUS rising
'''+theta(7,'32.4 26.7 10.7 0.4 10.6 3.7'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 10 PWM switching frequency'),
  charge_current=noset('I_CHG = R_ICHGSET/3810 ohm/A, R_ICHGSET from ICHGSET to ground; input current limit 1110 V/R_ILIM at most','p. 8 charge current regulation setting ratio and K_ILIM','R_ICHGSET 5.7 kohm: 1.5 A (computed)')),
 gaps=[*[x for x in BY_REGISTER if x[0] not in ('prog_gain_V','iprecharge_ratio','iterm_ratio')],('prog_gain_V','the current rises with the resistor: printed as ohm per ampere, see charge_gain_kohm_A'),('battery_leakage_uA','see battery_standby_uA: the sheet has no separate row for the leakage between BAT and VBUS'),
  ('current_limit_A','the sheet gives no peak limit of the converter switches'),('tj_max_C','the sheet rates the air temperature up to 85 C and prints no maximum junction temperature in the recommended conditions')])
F['bq25611d'] = fam(family='BQ25611D',cls='charger',
 parts={'BQ25611DRTWR':dict(RTW,landsloc='p. 61 land pattern RTW',pins='VAC D+ D- STAT SCL SDA INT NC CE BATSNS TS QON BAT BAT SYS SYS GND GND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='4-13.5 V input, 3 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, USB input detection, remote battery sense, 5 V boost out of the battery, set over I2C',
 rows='''vin_V|7|4//13.5|1|VBUS operating range
vin_abs_max_V|6|-2//22|1|VBUS, converter not switching
sw_abs_max_V|6|-0.3//16|1|SW
uvlo_rising_V|7|/3.3/3.7|1|VBUS rising, no battery
iin_max_A|6|//3.2|1|recommended operating conditions
vreg_V|8|3.49//4.51|1|register range
icharge_max_A|8|0//3|1|register range in 60 mA steps
iprecharge_A|8|60//780|0.001|register range in 60 mA steps
iterm_A|8|60//780|0.001|register range in 60 mA steps
vprecharge_V|9|3/3.12/3.24|1|battery rising, precharge to fast charge
recharge_drop_V|9|90/120/150|0.001|below the regulated voltage, VRECHG = 0; 210 mV typ with 1
quiescent_uA|7|/2.3/|1000|into VBUS at 5 V, converter switching, charge disabled, no load
battery_standby_uA|7|/9.5/15|1|VBAT 4.5 V, battery switch on, TJ below 85 C
battery_shipmode_uA|7|/7/9.5|1|battery switch off, TJ below 85 C
rds_on_in_mohm|8|/45/|1|blocking switch, VBUS to PMID
switch_high_side_mohm|8|/62/|1|PMID to SW
switch_low_side_mohm|8|/71/|1|SW to GND
rds_on_bat_mohm|9|/19.5/26|1|SYS to BAT, TJ -40 to 85 C
tj_reg_C|10|/110/|1|one of two settings, the other 90 C
tsd_C|10|/150/|1|recovers at 130 C
clock_kHz|11|1.32/1.5/1.68|1000|
tj_abs_max_C|6|-40//150|1|junction temperature
'''+theta(6,'35.6 22.7 11.9 - - -')+'\n'+theta(7,'- - - 0.2 - 2.6'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 11 PWM switching frequency'),
  charge_current=noset('I_CHG = 60 mA*n, n the register code (I2C), up to 3 A','p. 8 charge current regulation range and step','n = 12: 720 mA')),
 gaps=[*BY_REGISTER,('battery_leakage_uA','see battery_standby_uA and battery_shipmode_uA'),('current_limit_A','the sheet gives no peak limit of the converter switches'),('tj_max_C','the sheet rates the air temperature up to 85 C and prints only an absolute maximum of the junction temperature')])
F['bq25618'] = fam(family='BQ25618 and BQ25619',cls='charger',
 parts={'BQ25618YFFR':dict(pkg='YFF30',balls='A1=GND A2=SW A3=PMID A4=VBUS A5=VAC B1=GND B2=SW B3=PMID B4=VBUS B5=NC C1=BAT C2=SYS C3=BTST C4=REGN C5=PSEL D1=BAT D2=SYS D3=TS D4=QON D5=PMID_GOOD E1=BAT E2=SYS E3=CE E4=SDA E5=STAT F1=BAT F2=SYS F3=BATSNS F4=INT F5=SCL',f='DSBGA-30',
   rows='rds_on_in_mohm|9|/35/|1|blocking switch, VBUS to PMID\nswitch_high_side_mohm|9|/55/|1|PMID to SW\nswitch_low_side_mohm|9|/60/|1|SW to GND\n'+theta(8,'58.8 0.2 8.3 1.4 8.3 -')),
  'BQ25619RTWR':dict(RTW,landsloc='p. 67 land pattern RTW',pins='VAC PSEL PMID_GOOD STAT SCL SDA INT NC CE BATSNS TS QON BAT BAT SYS SYS GND GND SW SW BTST REGN PMID VBUS EP',f='WQFN-24',
   rows='rds_on_in_mohm|9|/45/|1|blocking switch, VBUS to PMID\nswitch_high_side_mohm|9|/62/|1|PMID to SW\nswitch_low_side_mohm|9|/71/|1|SW to GND\n'+theta(8,'35.6 22.7 11.9 0.2 12 2.6'))},
 summary='4-13.5 V input, 1.5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 20 mA termination, 5 V boost out of the battery, set over I2C, {f}',
 rows='''vin_V|8|4//13.5|1|VBUS operating range
vin_abs_max_V|7|-2//22|1|VBUS, converter not switching
sw_abs_max_V|7|-0.3//16|1|SW
iin_max_A|7|//3.2|1|recommended operating conditions
vreg_V|9|3.5//4.52|1|register range
icharge_max_A|9|0//1.5|1|register range in 20 mA steps
iprecharge_A|10|20//260|0.001|register range in 20 mA steps
iterm_A|10|20//260|0.001|register range in 20 mA steps
vprecharge_V|10|3/3.12/3.24|1|battery rising, precharge to fast charge
recharge_drop_V|10|90/120/150|0.001|below the regulated voltage, VRECHG = 0; 210 mV typ with 1
uvlo_rising_V|8|/3.65/3.9|1|VBUS rising, internal supply on
quiescent_uA|8|/2.3/|1000|into VBUS at 5 V, converter switching, charge disabled, no load
battery_standby_uA|8|/9.5/15|1|battery switch on, TJ below 85 C
battery_shipmode_uA|8|/7/9.5|1|battery switch off, TJ below 85 C
rds_on_bat_mohm|10|/19.5/26|1|SYS to BAT, TJ -40 to 85 C
tj_reg_C|11|/110/|1|one of two settings, the other 90 C
tsd_C|11|/150/|1|recovers at 130 C
clock_kHz|12|1.32/1.5/1.68|1000|
tj_abs_max_C|7|-40//150|1|junction temperature
inductor_uH|7|1//2.2|1|recommended operating conditions
''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 12 PWM switching frequency'),
  charge_current=noset('I_CHG = 20 mA*n, n the register code (I2C), up to 1180 mA at n = 59; the four codes above are 1290, 1360, 1430 and 1500 mA','p. 9 charge current regulation step, p. 35 register','n = 36: 720 mA')),
 gaps=[*BY_REGISTER,('battery_leakage_uA','see battery_standby_uA and battery_shipmode_uA'),('current_limit_A','the sheet gives no peak limit of the converter switches'),('tj_max_C','the sheet rates the air temperature up to 85 C and prints only an absolute maximum of the junction temperature')])
F['bq25620'] = fam(family='BQ25620 and BQ25622',cls='charger',nolands='drawn on p. 86 (RYK0018A, corner lands in L shape); not transcribed for this record',
 parts={f'BQ2562{n}RYKR':dict(pkg=None,pkgname='WQFN-HR-18 (RYK0018A)',body=[3,2.5,.8],landsloc='p. 5 pin functions',m=m,pins=f'BTST REGN PG {a} TS QON BAT SYS STAT INT SDA SCL CE GND SW PMID VBUS',rows=r) for n,a,m,r in
  (('0','D- D+','USB input detection',''),('2','ILIM TS_BIAS','input current limit by a resistor','ilim_gain_V|11|2250/2500/2750|1|input current limit times RILIM, 1.6 A'))},
 summary='3.9-18 V input, 3.5 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 1.5 uA battery quiescent current, boost out of the battery, {m}, set over I2C',
 rows='''vin_V|8|3.9//18|1|VBUS operating range
vin_abs_max_V|7|-2//26|1|VBUS, converter not switching
sw_abs_max_V|7|//21|1|SW; -2 V for 50 ns
uvlo_rising_V|9|3.2/3.35/3.5|1|VBUS rising, no battery
iin_max_A|7|//3.2|1|recommended operating conditions
vreg_V|9|3.50//4.80|1|register range in 10 mV steps; accuracy 0.4 % at TJ -10 to 85 C
icharge_max_A|7|//3.5|1|recommended operating conditions; register range 0.08 to 3.52 A in 80 mA steps
iprecharge_A|10|20//620|0.001|register range in 20 mA steps
iterm_A|10|10//620|0.001|register range in 10 mA steps
vprecharge_V|10|2.9/3.0/3.1|1|precharge to fast charge
recharge_drop_V|10|/100/|0.001|below the regulated voltage, VRECHG = 0; 200 mV with 1
quiescent_uA|8|/450/|1|into VBUS at 5 V, converter switching, charge disabled, no load
battery_standby_uA|8|/1.5/3|1|VBAT 4 V, no VBUS, battery switch on
battery_shutdown_uA|8|/0.1/0.2|1|VBAT 4 V, no VBUS, shutdown mode
rds_on_bat_mohm|10|/15/25|1|SYS to BAT
tj_reg_C|11|/120/|1|TREG = 1, junction temperature regulation; 60 C with 0
tsd_C|11|/140/|1|
clock_kHz|13|1.35/1.5/1.65|1000|
rds_on_in_mohm|14|/26/34|1|VBUS to PMID, TJ -40 to 85 C
switch_high_side_mohm|14|/55/78|1|PMID to SW, TJ -40 to 85 C
switch_low_side_mohm|14|/60/90|1|SW to PGND, TJ -40 to 85 C
tj_max_C|7|-40//125|1|recommended operating conditions
inductor_uH|7|0.68//2.2|1|recommended operating conditions
'''+theta(8,'60.1 42.1 13.0 1.3 12.8 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 13 PWM switching frequency'),
  charge_current=noset('I_CHG set in 80 mA steps in a register (I2C), 0.08 to 3.52 A','p. 9 charge current regulation range and step','n = 22: 1.76 A')),
 gaps=[*BY_REGISTER,('battery_leakage_uA','see battery_standby_uA and battery_shutdown_uA'),('current_limit_A','the sheet gives no peak limit of the converter switches')])
F['bq25672'] = fam(family='BQ25672',cls='charger',nolands='the lands of the RQM0029A (p. 141) have several shapes and are not transcribed here',
 parts={'BQ25672RQMR':dict(pkg=None,pkgname='VQFN-HR-29 (RQM0029A)',body=[4,4,1],pins='STAT VBUS VBUS BTST1 REGN D+ D- VAC2 VAC1 ACDRV2 ACDRV1 QON CE SCL SDA TS ILIM_HIZ BATP BTST2 PROG INT BAT BAT SDRV SYS SW2 GND SW1 PMID',rows='')},
 summary='3.6-24 V input, 3 A step-down charger for one to four lithium cells with the switches inside, 750 kHz or 1.5 MHz, power path, selector for two inputs, solar maximum power point tracking, 5-12 V output back to the input, set over I2C',
 rows='''vin_V|7|3.6//24|1|VBUS, recommended operating conditions
vin_abs_max_V|7|-2//30|1|VBUS, converter not switching
iin_max_A|7|//3.3|1|recommended operating conditions
icharge_max_A|11|0.05//3|1|register range in 10 mA steps
vreg_V|10|3//18.8|1|register range in 10 mV steps
iprecharge_A|11|40//2000|0.001|register range in 40 mA steps
iterm_A|11|40//1000|0.001|register range in 40 mA steps
vprecharge_pct|11|71.0/72.5/74.0|1|of the regulated voltage, VBAT_LOWV = 11
recharge_drop_V|11|/200/|0.001|VRECHG 0011, charge voltage 8.4 V; 400 mV with 0111 at 16.8 V
uvlo_rising_V|9|3.25/3.4/3.55|1|VBUS
quiescent_uA|8|/3/|1000|into VBUS at 15 V, converter switching, charge disabled, no load
battery_standby_uA|8|/17/24|1|VBAT 8 V, no VBUS, battery switch on, converter ADC off
battery_leakage_uA|8|/0.5/0.7|1|VBAT 8 V, shut down mode, into BATP, TJ below 85 C
rds_on_bat_mohm|11|/11/|1|SYS to BAT
rds_on_in_mohm|14|/8/|1|VBUS to PMID sensing resistance
switch_buck_high_mohm|14|/24/|1|PMID to SW1
switch_buck_low_mohm|14|/35/|1|SW1 to GND
switch_boost_low_mohm|14|/28/|1|SW2 to GND
switch_boost_high_mohm|14|/17/|1|SW2 to SYS
input_ocp_A|9|7.0/8.0/9.0|1|VBUS over-current
clock_kHz|14|/1.5/|1000|750 kHz by the resistor at PROG or the register
tj_reg_C|13|/120/|1|one of four settings down to 60 C
tsd_C|13|/150/|1|TSHUT = 00; 30 C hysteresis
tj_max_C|8|-40//125|1|recommended operating conditions
'''+theta(8,'44.2 20.9 9.7 0.5 9.7 -'),
 equations=dict(clock_setting=dict(expr='750 kHz or 1.5 MHz by the resistor at PROG at power-up, then by a register bit',src='ds',loc='p. 14 PWM switching frequency, p. 24 table of PROG resistors',set_by='resistor',check='PROG 3.0 kohm: 1.5 MHz, one cell'),
  charge_current=noset('I_CHG = 10 mA*n from an I2C register, 0.05 to 3 A','p. 11 charge current regulation range and step','n = 100: 1 A')),
 literal=span(750,1500,'the two settings','p. 14 PWM switching frequency'),
 gaps=[*BY_REGISTER,('vprecharge_V','printed as a part of the regulated voltage, see vprecharge_pct'),('current_limit_A','the sheet names over-current protection of the switches without figures; input_ocp_A is the limit at VBUS')])
# --- batch 31: classic and automotive step-down converters, a camera-class buck-boost and notebook converters
PACKAGE['RWK'] = ('RWK0011B','VQFN-11 (RWK0011B)',[2,2,1],[['1',-.675,-.225,1.05,.2],['2',0,.225,2.4,.2],*[[str(3+i),-.75+.5*i,.9125,.25,.575] for i in range(4)],['7',.675,-.225,1.05,.2],
 *[[str(8+i),.75-.5*i,-.9125,.25,.575] for i in range(4)]],'0.25 0.575 0.5 1.825 0.45 1.35 1.05 0.2 2.4')
PACKAGE['RGTF'] = ('RGT0016F','VQFN-16 (RGT0016F)',[3,3,1],quad(16,2.8,.5,.6,.24,1.65),'0.6 0.24 0.5 2.8 1.65')
PACKAGE['PWP16K'] = ('PWP0016K','HTSSOP-16 with pad (PWP0016K)',[5,4.4,1.2],dual(16,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 0.65 5.8 3.4 5')
PACKAGE['DRR12E'] = ('DRR0012E','WSON-12 (DRR0012E)',[3,3,.8],dual(12,2.78,.5,.62,.25,pad=(1.3,2.5)),'0.62 0.25 0.5 2.78 1.3 2.5')
PACKAGE['PWP16Q'] = ('PWP0016A','HTSSOP-16 with pad (PWP0016A)',[5,4.4,1.2],dual(16,5.8,.65,1.5,.45,pad=(3.3,3.3)),'1.5 0.45 0.65 5.8 3.3')
_corner = 'the corner lands are L-shaped, which the record cannot hold; not transcribed, see the drawing in the sheet'
F['tps62291'] = fam(family='TPS6229x',pad='GND',
 parts={'TPS62290DRVR':dict(pkg='DRV',pins='SW MODE FB EN VIN GND EP',out='adjustable output',rows='reference_V|5|/600/|0.001|',equations=dict(output_setting=divider(.6,'p. 11 output voltage setting',1.8,180))),
  **{f'TPS6229{d}DRVR':dict(pkg='DRV',pins='SW MODE FB EN VIN GND EP',vout=v,out=f'{v} V output',rows=f'output_V|3|/{v}/|1|fixed',equations=dict(output_setting=noset(f'Fixed output, {v} V; FB goes to the output','p. 3 pin functions',f'{v} V'))) for d,v in ((1,3.3),(3,1.8))}},
 summary='2.3-6 V input, 1 A synchronous step-down converter, {out}, 2.25 MHz, power save mode, 15 uA quiescent current, WSON-6',
 rows=f"""vin_V|4|2.3//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
sw_abs_max_V|4|-0.3//7|1|SW
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'67.8 88.6 37.2 2 37.6 7.9')}
iout_max_A|5|//1000|0.001|VIN 2.7 to 6 V
quiescent_uA|5|/15/|1|power save mode, not switching
shutdown_uA|5|/0.1/1|1|
uvlo_rising_V|5|/1.95/|1|
switch_high_side_mohm|5|/240/480|1|VIN 3.6 V, 25 C
switch_low_side_mohm|5|/185/380|1|VIN 3.6 V, 25 C
current_limit_A|5|1.19/1.4/1.68|1|VIN 3.6 V, high and low side|type:peak (high-side switch)
clock_kHz|5|2.0/2.25/2.5|1000|
tsd_C|5|/140/|1|""",
 equations=dict(clock_setting=fixed('Fixed 2.25 MHz','p. 5 oscillator')),
 gaps=[NO_ON,NO_REF])
F['tps62056'] = fam(family='TPS6205x',
 parts={**{f'TPS6205{d}DGSR':dict(pkg='DGS10',pins='VIN LBO GND PG FB LBI SYNC EN SW PGND',out='adjustable output, '+t,rows='reference_V|5|/0.5/|1|\nvout_V|5|0.7//6|1|adjustable range',equations=dict(output_setting=divider(.5,'p. 13 table 2',3.3,100))) for d,t in ((0,'standard low battery comparator'),(1,'low battery comparator that can also turn the converter on and off'))},
  **{f'TPS6205{d}DGSR':dict(pkg='DGS10',pins='VIN LBO GND PG FB LBI SYNC EN SW PGND',vout=v,out=f'{v} V output',rows=f'output_V|3|/{v}/|1|fixed',equations=dict(output_setting=noset(f'Fixed output, {v} V; FB goes to the output','p. 3 pin functions',f'{v} V'))) for d,v in ((2,1.5),(4,1.8),(6,3.3))}},
 summary='2.7-10 V input, 800 mA synchronous step-down converter, {out}, 850 kHz with synchronization, power save mode, 12 uA quiescent current, VSSOP-10',
 rows=f"""vin_V|5|2.7//10|1|input voltage range
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'154 50.6 73.6 5.1 72.4 -')}
iout_max_A|4|//800|0.001|recommended operating conditions
quiescent_uA|5|/12/20|1|
shutdown_uA|5|/1.5/5|1|
switch_high_side_mohm|5|/400/650|1|VI at least 5.4 V
switch_low_side_mohm|5|/300/450|1|VI at least 5.4 V
current_limit_A|5|1000/1200/1400|0.001|high side|type:peak (high-side switch)
clock_kHz|5|600/850/1000|1|
sync_kHz|5|600//1200|1|
on_time_min_ns|6|/100/|1|high side
tsd_C|6|/145/|1|""",
 equations=dict(clock_setting=fixed('Fixed 850 kHz; SYNC takes 600 to 1200 kHz','p. 5 oscillator')),
 gaps=[NO_REF])
F['tps62095'] = fam(family='TPS62095',pad='AGND',
 parts={'TPS62095RGTR':dict(pkg='RGT',pins='SW SW DEF PG FB AGND CP CN SS AVIN PVIN PVIN EN PGND PGND VOS EP',rows='')},
 summary='2.5-5.5 V input, 4 A synchronous step-down converter, 1.4 MHz, 0.8 V reference, internal charge pump for the high-side N-channel transistor, 20 uA quiescent current, QFN-16 3x3',
 rows=f"""vin_V|4|2.5//5.5|1|recommended operating conditions
iout_max_A|4|//4|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'47 60 20 1.5 20 5.3')}
quiescent_uA|5|/20/|1|
shutdown_uA|5|/0.6/5|1|
uvlo_falling_V|5|2.1/2.2/2.3|1|
switch_high_side_mohm|5|/50/|1|
switch_low_side_mohm|5|/40/|1|
current_limit_A|5|4.7/5.5/6.7|1|high side|type:peak (high-side switch)
clock_kHz|5|/1.4/|1000|
reference_V|5|/0.8/|1|
tsd_C|5|/150/|1|""",
 equations=dict(clock_setting=fixed('Fixed 1.4 MHz','p. 5 switching frequency'),output_setting=divider(.8,'p. 13 eq. 8',1.8,160)),gaps=[NO_ON])
F['tps62097'] = fam(family='TPS62097',
 parts={'TPS62097RWKR':dict(pkg='RWK',pins='PGND SW VOS FB PG EN PVIN AVIN SS/TR MODE AGND',out='adjustable output',rows='reference_V|5|792/800/808|0.001|',equations=dict(output_setting=divider(.8,'p. 13 eq. 4',1.2,20))),
  **{f'TPS62097{c}RWKR':dict(pkg='RWK',pins='PGND SW VOS FB PG EN PVIN AVIN SS/TR MODE AGND',vout=v,out=f'{v} V output',rows=f'output_V|3|/{v}/|1|fixed',equations=dict(output_setting=noset(f'Fixed output, {v} V','p. 3 device comparison table',f'{v} V'))) for c,v in (('18',1.8),('33',3.3))}},
 summary='2.5-6 V input, 2 A synchronous step-down converter, {out}, 1.5 to 2.5 MHz by a resistor, power save or forced PWM mode, soft start by a capacitor, 2x2 mm QFN-11',
 rows=f"""vin_V|4|2.5//6.0|1|recommended operating conditions
iout_max_A|4|//2|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(4,'83.4 61.0 19.9 4.4 19.9 2.0')}
quiescent_uA|5|/40/65|1|
shutdown_uA|5|/0.7/10|1|
uvlo_rising_V|5|2.3/2.4/2.5|1|
soft_start_uA|5|5.5/7.5/9.5|1|
switch_high_side_mohm|5|/40/68|1|VIN 5 V
current_limit_A|5|3.1/3.6/4.2|1|high side|type:peak (high-side switch)
clock_kHz|9|/2.00/|1000|MODE at AGND
tsd_C|5|/160/|1|""",
 literal=span(1500,2500,'five values by the resistor at MODE','p. 9 table 8-1'),
 equations=dict(clock_setting=dict(expr='Resistor from MODE to AGND, read at start: 8.2 kohm 1.5 MHz, 18 kohm 1.75, 0 ohm 2.0, 39 kohm 2.25, 75 kohm or open 2.5 MHz',src='ds',loc='p. 9 table 8-1',set_by='resistor',check='39 kohm: 2.25 MHz')),gaps=[NO_ON,NO_REF])
F['tps63810'] = fam(family='TPS6381x',
 parts={f'TPS6381{d}YFFR':dict(pkg='YFF15',balls='A1=EN A2=VIN A3=VIN B1=VSEL B2=LX1 B3=LX1 C1=AGND C2=GND C3=GND D1=SCL D2=LX2 D3=LX2 E1=SDA E2=VOUT E3=VOUT',m=m,rows='') for d,m in ((0,'I2C register map preset to start the output with EN'),(1,'output held off until it is enabled over I2C'))},
 summary='2.2-5.5 V input, 2.5 A buck-boost converter with I2C, output of 1.8 to 5.2 V in 25 mV steps, two presets by a pin, 13 uA quiescent current, DSBGA-15',
 rows=f"""vin_V|4|2.2//5.5|1|recommended operating conditions
vout_V|4|1.8//5.2|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'80.5 0.6 20.5 0.3 20.5 -')}
quiescent_uA|5|/13/|1|
shutdown_uA|5|/0.35/|1|
uvlo_rising_V|5|2/2.1/2.2|1|
current_limit_A|5|5.2//6.5|1|boost operation|type:switch
tsd_C|6|/150/|1|
clock_kHz|7|/2.0/|1000|buck operation; boost 2.6, buck-boost 1.6 MHz typ""",
 equations=dict(clock_setting=fixed('Fixed by the mode: 2.0 MHz as buck, 1.6 MHz as buck-boost, 2.6 MHz as boost','p. 7 switching frequency'),
  output_setting=noset('V_OUT = 1.8 V + code*25 mV with bit RANGE (bit 6 of register CONTROL, 0x01) at 0, as at start, 2.025 V + code*25 mV with RANGE at 1; the code in register VOUT1 (VSEL low, 3.3 V at start) or VOUT2 (VSEL high, 3.45 V at start)','p. 23 and p. 24 register VOUT1 and VOUT2','code 60: 3.3 V, 3.525 V in the high range')),
 gaps=[NO_ON,('reference_V','the output is set in a register, there is no feedback pin')])
F['tps53313'] = fam(family='TPS53313',pad='EP',
 parts={'TPS53313RGER':dict(pkg='RGE',pins='EN PG VIN VIN VIN VIN PGND PGND PGND PGND PGND PGND SW SW SW SW VBST BP7 BP3 AGND RT/SYNC MODE/SS COMP FB EP',rows='')},
 summary='4.5-16 V input, 6 A synchronous step-down converter, 250 kHz to 1.5 MHz by a resistor or a clock, voltage mode control with external compensation, 0.6 V reference, soft start and light load mode by one resistor or capacitor, QFN-24',
 rows=f"""vin_V|5|4.5//16|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
{theta(6,'44.1 35 19 0.5 18.8 8.9')}
uvlo_rising_V|6|4/4.23/4.4|1|
shutdown_uA|6|/58/|1|EN low, VIN 12 V
reference_V|6|/0.6/|1|
clock_kHz|7|/1/|1000|45.3 kohm at RT/SYNC, 10 % tolerance
current_limit_A|7|/6/|1|nothing at MODE/SS; 4.5 with 2.2 nF, 9 with 10 nF|type:peak (high-side switch)
on_time_min_ns|7|//90|1|
off_time_min_ns|7|/150/|1|
tsd_C|7|130/140/150|1|""",
 literal=span(250,1500,'by the resistor at RT/SYNC','p. 12 switching frequency'),
 equations=dict(clock_setting=dict(expr='By the resistor from RT/SYNC to GND, 250 kHz to 1.5 MHz; the sheet prints one point, 45.3 kohm for 1 MHz, and no formula',src='ds',loc='p. 7 and p. 12 switching frequency',set_by='resistor',check='45.3 kohm: 1 MHz'),output_setting=divider(.6,'p. 16 eq. 11',1.2,2,'R1','R2')),gaps=[('quiescent_uA','the sheet gives only the current with EN low')])
F['tps53311'] = fam(family='TPS53311',pad='PGND',
 parts={'TPS53311RGTR':dict(pkg='RGTF',pins='EN SYNC PGD VBST SW SW SW PS COMP FB AGND VDD VIN VIN PGND PGND EP',rows='')},
 summary='2.9-6 V input, 3 A synchronous step-down converter, 1.1 MHz with synchronization, voltage mode control with external compensation, 0.6 V reference, master and slave clocking 180 degrees apart, QFN-16 3x3',
 rows=f"""vin_V|4|2.9//6|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'42.8 51.3 16 0.7 16 4.4')}
quiescent_uA|5|/2.2/3.5|1000|VDD standby
uvlo_rising_V|5|/2.8/|1|
reference_V|5|/0.6/|1|
current_limit_A|5|4.2/4.5/4.8|1|high side|type:peak (high-side switch)
clock_kHz|6|0.99/1.1/1.21|1000|
off_time_min_ns|6|/100/140|1|
tsd_C|6|130/140/150|1|""",
 equations=dict(clock_setting=fixed('Fixed 1.1 MHz; SYNC locks it to a clock','p. 6 oscillator'),output_setting=divider(.6,'p. 14 eq. 1',1.5,2,'R1','R2')),gaps=[NO_ON])
F['tps51363'] = fam(family='TPS51363',pad='PGND',
 parts={'TPS51363RVER':dict(pkg='RVE',pins='PGOOD NU MODE NC BST SW SW SW SW PGND PGND PGND PGND PGND VIN VIN VIN V5 GND TRIP SLEW VSNS GSNS REFIN2 REFIN VREF NU EN EP',rows='')},
 summary='3-22 V input, 10 A synchronous step-down converter, 400 or 800 kHz by a pin, adaptive on-time control without compensation parts, output 0.6 to 2 V by a divider from a 2 V reference or four fixed voltages, differential sensing, external 5 V supply, QFN-28',
 rows=f"""vin_V|3|3//22|1|VIN; V5 needs 4.6 to 5.5 V
tj_max_C|2|-10//150|1|absolute maximum ratings
{theta(3,'40.2 22.8 20.1 1.6 19.4 2.2')}
quiescent_uA|4|/560/|1|into V5
reference_V|4|/2/|1|VREF pin
switch_high_side_mohm|4|//20|1|
switch_low_side_mohm|4|//10|1|
off_time_min_ns|4|/320/|1|
current_limit_A|5|10.5/12/13.5|1|TRIP at 5 V; 7 to 9 A with TRIP at 0 V|type:valley (low-side switch)
uvlo_rising_V|5|4.3/4.4/4.6|1|V5
clock_kHz|16|/400/|1|MODE at GND; 800 with MODE floating
vout_V|1|0.6//2|1|output voltage range""",
 literal=span(400,800,'two values by the MODE pin','p. 16 table 3'),
 equations=dict(clock_setting=dict(expr='MODE at GND: 400 kHz, MODE floating: 800 kHz',src='ds',loc='p. 16 table 3',set_by='pin',check='floating: 800 kHz'),
  output_setting=dict(expr='V_OUT = V_REFIN = 2 V*R2/(R1 + R2), R1 from VREF to REFIN, R2 to GND, R1 + R2 above 67 kohm; REFIN and REFIN2 at GND 1.05 V, REFIN open 1.2 V, REFIN2 open 1.5 V, both open 1.35 V',src='ds',loc='p. 14 table 2 and figure 28',check='R1 100 kohm, R2 100 kohm: 1.0 V (computed)')),gaps=[NO_ON])
F['tps51125a'] = fam(family='TPS51125A',pad='GND',
 parts={'TPS51125ARGER':dict(pkg='RGE',pins='ENTRIP1 VFB1 VREF TONSEL VFB2 ENTRIP2 VO2 VREG3 VBST2 DRVH2 LL2 DRVL2 EN0 SKIPSEL GND VIN VREG5 VCLK DRVL1 LL1 DRVH1 VBST1 PGOOD VO1 EP',rows='')},
 summary='5.5-28 V input dual synchronous step-down controller for external N-channel transistors, two outputs of 2 to 5.5 V plus always-on 5 V and 3.3 V, 100 mA linear regulators, four clocks by a pin, adaptive on-time control, charge pump clock output, QFN-24',
 rows="""vin_V|3|5.5//28|1|recommended operating conditions
vout_V|1|2//5.5|1|output voltage range
tj_max_C|2|-40//125|1|absolute maximum ratings
reference_V|4|1.95/1.98/2.01|1|VFB regulation voltage
quiescent_uA|4|/0.55/1|1000|
on_time_min_ns|5|/80/|1|
off_time_min_ns|5|/300/|1|
drv_high_pull_up_ohm|5|/4/8|1|DRVH
drv_high_pull_down_ohm|5|/1.5/4|1|DRVH
drv_low_pull_up_ohm|5|/4/8|1|DRVL
drv_low_pull_down_ohm|5|/1.5/4|1|DRVL
trip_source_uA|6|9.4/10/10.6|1|ENTRIP pins, 25 C
tsd_C|6|/150/|1|""",
 literal=span(200,460,'four pairs by the TONSEL pin','p. 6 TONSEL setting voltage'),
 equations=dict(clock_setting=dict(expr='TONSEL sets the pair for channel 1/channel 2: below 1.5 V 200/250 kHz, 2 V 245/305 kHz, 2.7 to 3.6 V 300/375 kHz, 5 V 365/460 kHz',src='ds',loc='p. 6 TONSEL setting voltage',set_by='pin',check='TONSEL at GND: 200 and 250 kHz'),
  output_setting=dict(expr='R1 = (V_OUT - 2.0)/2.0*R2 for the lowest ripple, R1 from the output to VFB, R2 (10 to 20 kohm) to GND; the ripple at VFB raises it by half its height',src='ds',loc='p. 27 output voltage setting',check='5 V with R2 = 20 kohm: R1 = 30 kohm (computed, no ripple)'),
  current_limit_setting=noset('V_TRIP(mV) = R_TRIP(kohm)*10 uA/9 - 24 mV; the valley current is V_TRIP over the low-side on-resistance','p. 26 current protection','160 kohm: 154 mV (computed)')),
 gaps=[_fet,('clock_kHz','the table gives the four pairs by the TONSEL voltage only, see equations.clock_setting'),('theta_ja_K_W','the sheet has a dissipation table only: 1.85 W at 25 C, 18.5 mW/K')])
F['tps54350'] = fam(family='TPS54350',pad='EP',
 parts={'TPS54350PWPR':dict(pkg='PWP16Q',pins='VIN VIN UVLO PWRGD RT SYNC ENA COMP VSENSE AGND PGND VBIAS LSG PH PH BOOT EP',rows='')},
 summary='4.5-20 V input, 3 A step-down converter with a gate driver for an optional external synchronous transistor, 250 or 500 kHz or 250 to 700 kHz by a resistor, synchronization in or out 180 degrees apart, 0.891 V reference, voltage mode control with input feed-forward, HTSSOP-16',
 rows="""vin_V|3|4.5//20|1|recommended operating conditions
vin_abs_max_V|2|-0.3//21.5|1|VIN|text
sw_abs_max_V|2|-1.5//22|1|PH|text
tj_max_C|3|-40//125|1|recommended operating conditions
theta_ja_K_W|2|/42.1/|1|pad soldered, 3 inch board; 151.9 without solder
quiescent_uA|3|/5/|1000|RT open, no external transistor
shutdown_uA|3|/1.0/|1000|
uvlo_rising_V|3|/4.32/4.49|1|
reference_V|3|0.882/0.891/0.899|1|
clock_kHz|3|400/500/600|1|RT open; 200 to 300 with RT grounded
sync_kHz|3|225//770|1|
on_time_min_ns|4|/180/|1|
current_limit_A|4|3.3/4.5/6.5|1|high side|type:peak (high-side switch)
tsd_C|4|/165/|1|""",
 literal=span(250,700,'by RT','p. 1 features'),
 equations=dict(clock_setting=dict(expr='RT(kohm) = 46000/(f_s(kHz) - 35.9); open 500 kHz, grounded 250 kHz',src='ds',loc='p. 7 eq. 4',set_by='resistor',check='500 kHz: 99.1 kohm (computed), the table has 100'),
  output_setting=dict(expr='R2 = R1*0.891/(V_O - 0.891), R1 (10 kohm) from the output to VSENSE, R2 to AGND',src='ds',loc='p. 10 eq. 8',check='3.3 V with 10 kohm: 3.70 kohm (computed)')),gaps=[])
_pq = [NO_REF]
F['lm62460'] = fam(family='LM62460/LM61480/LM61495',
 parts={f'{n}RPHR':dict(pkg=None,pkgname='VQFN-HR-16 (RPH0016A)',body=[4.5,3.5,1],nolands=_corner,pins='PGND2 VIN2 RBOOT CBOOT BIAS VCC FB AGND RT RESET SPSP SYNC/MODE EN VIN1 PGND1 SW',m=str(i),
   rows=f'iout_max_A|5|//{i}|1|recommended operating conditions\ncurrent_limit_A|7|{hs}|1|high side, short circuit, duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|7|{ls}|1|low side') for n,i,hs,ls in (('LM62460',6,'8/10.35/12.6','5.7/6.9/8.1'),('LM61480',8,'11.5/13.8/15.6','8/9.2/10.4'),('LM61495',10,'14/17.3/20','9.8/11.5/12.9'))},
 summary='3-36 V input, {m} A synchronous step-down converter with symmetrical input pins, 200 kHz to 2.2 MHz by a resistor, a pin or a clock, 1 V reference, adjustable switch node rise time, spread spectrum by a pin, under 1 uA quiescent current from the input, QFN-16 with wettable flanks',
 rows=f"""vin_V|5|3//36|1|recommended operating conditions; 3.7 V to start
vin_abs_max_V|5|-0.3//42|1|transient; 36 V continuous
tj_max_C|6|-40//150|1|recommended operating conditions
theta_ja_K_W|6|/51.3/|1|JESD 51-7 board; 21.6 on the evaluation board
theta_jc_top_K_W|6|/19.2/|1|
theta_jb_K_W|6|/12.2/|1|
psi_jt_K_W|6|/1.1/|1|
psi_jb_K_W|6|/12/|1|
quiescent_uA|6|/0.662/10|1|into VIN, not switching, BIAS at 5 V
shutdown_uA|6|/0.662/7.5|1|
uvlo_rising_V|7|//3.7|1|VIN at which the VCC lockout is released
reference_V|7|0.99/1/1.01|1|adjustable version
switch_high_side_mohm|8|/21/39|1|
switch_low_side_mohm|8|/13/25|1|
on_time_min_ns|8|/62/81|1|
off_time_min_ns|8|/70/103|1|VIN 5 V
clock_kHz|9|1.90/2.2/2.42|1000|RT at GND; 350 to 440 kHz with RT at VCC
clock_range_kHz|5|200//2200|1|recommended operating conditions
tsd_C|10|158/168/180|1|""",
 equations=dict(clock_setting=dict(expr='RT(kohm) = 16.4/f_SW(MHz) - 0.633; RT at GND 2.2 MHz, RT at VCC 400 kHz',src='ds',loc='p. 16 eq. 3',set_by='resistor',check='400 kHz: 40.37 kohm, 40.2 chosen'),
  output_setting=divider(1.0,'p. 14 output voltage divider',5,24.9)))
for _s,_d,_pk,_h,_rows,_cl,_clk4 in (('lm62440-q1','LM62440',dict(pkg=None,pkgname='VQFN-HR-14 (RJR0014A)',body=[4,3.5,1],nolands=_corner,pins='BIAS VCC AGND FB PGOOD MODE/SYNC EN VIN1 PGND1 SW PGND2 VIN2 RBOOT CBOOT'),None,
    f"""vin_V|5|3//36|1|recommended operating conditions; 3.95 V to start
vin_abs_max_V|5|-0.3//42|1|VIN1, VIN2
tj_max_C|5|-40//150|1|recommended operating conditions
theta_jc_top_K_W|6|/26.1/|1|
theta_jb_K_W|6|/19.2/|1|
psi_jt_K_W|6|/1.4/|1|
psi_jb_K_W|6|/19/|1|
theta_ja_K_W|6|/25/|1|on the LM61460-Q1 evaluation board
quiescent_uA|6|/9/18|1|into VIN, not switching, BIAS at 5 V
shutdown_uA|6|/0.6/6|1|25 C
uvlo_rising_V|6|/3.6/|1|VCC
switch_high_side_mohm|8|/41/82|1|
switch_low_side_mohm|8|/21/45|1|
on_time_min_ns|9|/55/70|1|
off_time_min_ns|9|/65/85|1|
tsd_C|9|158/168/180|1|""",dict(LM62440='current_limit_A|8|6/7/8.1|1|high side, duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|8|4/4.8/5.4|1|low side\niout_max_A|5|//4|1|recommended operating conditions'),'7|360/400/440|1|'),
  ('lm64460-q1','LM64440',dict(pkg=None,pkgname='VQFN-22 (RYF0022A)',body=[4,3.5,1.05],nolands=_corner,pins='CBOOT NC BIAS VCC FB PGOOD MODE/SYNC EN NC VIN2 NC PGND2 NC SW SW SW NC PGND1 NC VIN1 NC SW GND'),None,
    f"""vin_V|6|3//36|1|recommended operating conditions; 3.95 V to start
vin_abs_max_V|6|-0.3//42|1|VIN1, VIN2
tj_max_C|6|-40//150|1|recommended operating conditions
theta_jc_top_K_W|7|/30.3/|1|
theta_jb_K_W|7|/8.8/|1|
psi_jt_K_W|7|/1/|1|
psi_jb_K_W|7|/8.7/|1|
theta_jc_bottom_K_W|7|/8.6/|1|
theta_ja_K_W|7|/23.5/|1|on the LM64460-Q1 evaluation board
quiescent_uA|7|/9/18|1|into VIN, not switching, BIAS at 5 V
shutdown_uA|7|/0.6/6|1|25 C
uvlo_rising_V|8|/3.6/|1|VCC
switch_high_side_mohm|8|/41/82|1|
switch_low_side_mohm|8|/21/45|1|
on_time_min_ns|10|/55/70|1|VIN 20 V, 2 A
off_time_min_ns|10|/65/85|1|VIN 4 V, 1 A
tsd_C|9|158/168/180|1|""",dict(LM64440='current_limit_A|9|6/7/8.1|1|high side, duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|9|4.0/4.8/5.4|1|low side\niout_max_A|6|//4|1|recommended operating conditions',
                       LM64460='current_limit_A|9|8.9/10.3/11.5|1|high side, duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|9|6.1/7.1/8.1|1|low side\niout_max_A|6|//6|1|recommended operating conditions'),'')):
    _pp = {}
    for _n,_r in _cl.items():
        for _c,_v in (('A',None),('B',3.3),('C',5)):
            for _k,_kt in ((('P','2.1 MHz'),('L','400 kHz')) if _clk4 else (('P','2.1 MHz'),)):
                _pr = 7 if _clk4 else 8; _nm = f'{_n}{_c}{_k}PQ'+('RJRRQ1' if _clk4 else 'RYFRQ1')
                _x = _r+'\n'+(f'clock_kHz|{_clk4}' if _k=='L' else f'clock_kHz|{_pr}|1.9/2.1/2.3|1000|')
                if not _v: _x += '\nreference_V|'+('23' if _clk4 else '16')+'|/1/|1|adjustable versions|text'
                if _v: _x += f'\noutput_V|{_pr}|'+('3.2587/3.3/3.3413' if _v==3.3 else '4.9375/5/5.0625')+'|1|'
                _pp[_nm] = dict(_pk,rows=_x,f=_r.split('//')[-1][0],m=_kt,out=f'{_v} V output' if _v else 'adjustable output from 1 V',**({'vout':_v} if _v else {}),
                  equations=dict(clock_setting=fixed(f'Fixed {_kt}; MODE/SYNC takes 200 to 2200 kHz','p. 3 device comparison table'),
                    output_setting=noset(f'Fixed output, {_v} V; FB goes to the output','p. 3 device comparison table',f'{_v} V') if _v else divider(1.0,'p. 34 eq. 2' if _clk4 else 'p. 16 eq. 1',5,24.9)))
    F[_s] = fam(family=('LM62440-Q1' if _clk4 else 'LM64440-Q1/LM64460-Q1'),pad='GND',parts=_pp,
     summary='3-36 V input, {f} A automotive synchronous step-down converter with symmetrical input pins, {out}, {m}, light load mode and spread spectrum by a pin, QFN with '+('14' if _clk4 else '22')+' pins',rows=_rows,equations={},
     gaps=[('reference_V','fixed output version: the divider is inside; the adjustable versions have 1 V')])
_l63 = 'reference_V|8|0.985/1/1.015|1|adjustable version'
F['lm63635-q1'] = fam(family='LM63635-Q1',pad='PGND',
 parts={'LM63635DQPWPRQ1':dict(pkg='PWP16K',pins='SW SW CBOOT VCC RT VSEL SYNC/MODE RESET FB AGND EN VIN VIN NC PGND PGND EP',f='HTSSOP-16',m='250 kHz to 2.2 MHz by a resistor, 3.3 or 5 V or a divider by a pin',out='32',
   rows=f"vin_V|6|3.5//32|1|recommended operating conditions, HTSSOP\nvin_abs_max_V|6|-0.3//38|1|HTSSOP\n{theta(7,'43.1 35.4 18.5 0.9 18.5 4.5')}"),
  'LM63635DQDRRRQ1':dict(pkg='DRR12E',pins='SW CBOOT VCC RT VSEL SYNC/MODE RESET FB AGND EN NC VIN EP',f='WSON-12',m='250 kHz to 2.2 MHz by a resistor, 3.3 or 5 V or a divider by a pin',out='36',
   rows=f"vin_V|6|3.5//36|1|recommended operating conditions, WSON\nvin_abs_max_V|6|-0.3//42|1|WSON\n{theta(7,'47.4 44.6 20.7 0.7 20.7 6.3')}"),
  'LM63635CAQDRRRQ1':dict(pkg='DRR12E',pins='SW CBOOT NC VCC SYNC/MODE RESET FB NC AGND EN NC VIN EP',f='WSON-12',m='2.1 MHz, adjustable output',out='36',
   rows=f"vin_V|6|3.5//36|1|recommended operating conditions, WSON\nvin_abs_max_V|6|-0.3//42|1|WSON\n{theta(7,'47.4 44.6 20.7 0.7 20.7 6.3')}",
   equations=dict(clock_setting=fixed('Fixed 2.1 MHz; SYNC/MODE takes 250 to 2200 kHz','p. 3 device comparison table'),output_setting=divider(1.0,'p. 25 eq. 5',5,24.9)))},
 summary='3.5-{out} V input, 3.25 A automotive synchronous step-down converter, {m}, 1 V reference, 23 uA quiescent current, {f}',
 rows=_l63+"""
vout_V|6|1//20|1|recommended operating conditions
iout_max_A|6|0//3.25|1|recommended operating conditions
tj_max_C|6|-40//150|1|absolute maximum ratings
quiescent_uA|8|/23/40|1|not switching
shutdown_uA|8|/5.3/10|1|
uvlo_rising_V|8|//3.5|1|
current_limit_A|8|3.9/4.4/5.4|1|high side, duty cycle near 0|type:peak (high-side switch)
current_limit_valley_A|8|3.2/3.7/4.4|1|low side
switch_high_side_mohm|9|/93/|1|
switch_low_side_mohm|9|/61/|1|
on_time_min_ns|11|/50/75|1|
off_time_min_ns|11|/50/100|1|
clock_kHz|11|1.85/2.1/2.35|1000|RT at GND; fixed in the C version
tsd_C|12|155/163/175|1|""",
 literal=span(250,2200,'by the resistor at RT','p. 15 switching frequency selection'),
 equations=dict(clock_setting=dict(expr='RT(kohm) = 15770/f_SW(kHz); RT at GND 2.1 MHz, RT at VCC 400 kHz',src='ds',loc='p. 15 eq. 1',set_by='resistor',check='240 kHz: 65.7 kohm (computed), the table has 66.5'),
  output_setting={**divider(1.0,'p. 25 eq. 5',5,24.9),'expr':'V_OUT = 1 V*(1 + R_FBT/R_FBB) with 10 kohm from VSEL to AGND; VSEL at VCC 5 V, VSEL at AGND 3.3 V, FB then goes to the output'}))
F['lm60440'] = fam(family='LM60430/LM60440',
 parts={f'LM604{i}0{c}RPKR':dict(pkg=None,pkgname='WQFN-HR-13 (RPK0013A)',body=[3,2,1],nolands=_corner,pins='PGND VIN SW BOOT VCC AGND FB PG EN VIN PGND SW PGND',f=str(i),m=k,
   rows=f'iout_max_A|5|0//{i}|1|recommended operating conditions\ncurrent_limit_A|6|{hs}|1|high side|type:peak (high-side switch)\ncurrent_limit_valley_A|6|{ls}|1|low side\nclock_kHz|7|{r}',equations=dict(clock_setting=fixed(f'Fixed {k}','p. 3 device comparison table')))
   for i,hs,ls in ((4,'4.7/5.5/6','4/4.5/4.9'),(3,'3.85/4.5/5.05','2.9/3.5/4.1')) for c,k,r in (('A','400 kHz','340/400/460|1|'),('D','1 MHz','0.85/1/1.15|1000|'))},
 summary='3.8-36 V input, {f} A synchronous step-down converter, {m}, output of 1 to 24 V, 1 V reference, 24 uA quiescent current, 3x2 mm QFN-13',
 rows=f"""vin_V|5|3.8//36|1|recommended operating conditions
vin_abs_max_V|5|-0.3//38|1|VIN to PGND
vout_V|5|1//24|1|recommended operating conditions
tj_max_C|5|-40//150|1|absolute maximum ratings
{theta(6,'54 37.8 15.3 0.8 15.2 24.2')}
quiescent_uA|6|/24/34|1|not switching
shutdown_uA|6|/5/10|1|
reference_V|6|0.985/1/1.015|1|
switch_high_side_mohm|7|/76/146|1|
switch_low_side_mohm|7|/51/96|1|
on_time_min_ns|7|/55/80|1|
off_time_min_ns|7|/50/70|1|""",
 equations=dict(output_setting=divider(1.0,'p. 18 eq. 3',5,24.9)))
# --- batch 32: PMBus converters, triple step-down converters, LM20xxx and small step-up converters
PACKAGE['RVF'] = ('RVF0040A','LQFN-CLIP-40 (RVF0040A)',[7,5,1.52],[*[[str(1+i),-2.4,round(-2.75+.5*i,3),.6,.25] for i in range(12)],*[[str(13+i),round(-1.75+.5*i,3),3.4,.25,.6] for i in range(8)],
 *[[str(21+i),2.4,round(2.75-.5*i,3),.6,.25] for i in range(12)],*[[str(33+i),round(1.75-.5*i,3),-3.4,.25,.6] for i in range(8)],['41',0,0,3.3,5.3]],'0.6 0.25 0.5 4.8 6.8 3.3 5.3')
PACKAGE['RHL24'] = ('RHL0024A','VQFN-24 (RHL0024A)',[5.5,3.5,1],[['1',-.75,-2.65,.24,.6],*[[str(2+i),-1.65,round(-2.25+.5*i,3),.6,.24] for i in range(10)],['12',-.75,2.65,.24,.6],['13',.75,2.65,.24,.6],
 *[[str(14+i),1.65,round(2.25-.5*i,3),.6,.24] for i in range(10)],['24',.75,-2.65,.24,.6],['25',0,0,2.05,4.05]],'0.6 0.24 0.5 3.3 5.3 1.5 2.05 4.05')
PACKAGE['RGV'] = ('RGV0016A','VQFN-16 (RGV0016A)',[4,4,1],quad(16,3.65,.65,.75,.305,2.16),'0.75 0.305 0.65 3.65 2.16')
F['tps546d24a'] = fam(family='TPS546D24A',pad='PGND',
 parts={'TPS546D24ARVFR':dict(pkg='RVF',pins='PGD/RST_B PMB_DATA PMB_CLK BP1V5 DRTN SMB_ALRT BOOT SW SW SW SW SW PGND PGND PGND PGND PGND PGND PGND PGND PVIN PVIN PVIN PVIN PVIN AVIN EN/UVLO VDD5 MSEL2 VSEL ADRSEL MSEL1 VOSNS GOSNS/SLAVE VSHARE NC AGND SYNC BCX_CLK BCX_DAT EP',rows='')},
 summary='2.95-16 V input, 40 A synchronous step-down converter with PMBus, up to four stacked for one output, 225 kHz to 1.5 MHz by pin strap or register, output 0.25 to 6 V by pin strap or register, average current mode control with selectable compensation, telemetry, 7x5 mm LQFN-40',
 rows="""vin_V|6|2.95/12/16|1|PVIN, recommended operating conditions
vin_abs_max_V|6|-0.3//16|1|PVIN; 19 V under 2 ms
sw_abs_max_V|6|-1//19.5|1|SW
iout_max_A|1|//40|1|front page|text
tj_max_C|6|-40//150|1|recommended operating conditions
theta_ja_K_W|6|/28.9/|1|JEDEC board
theta_ja_evm_K_W|6|/8.1/|1|evaluation board
theta_jc_top_K_W|6|/18.9/|1|
theta_jb_K_W|6|/4.1/|1|
psi_jt_K_W|6|/1.3/|1|
psi_jb_K_W|6|/4.1/|1|
theta_jc_bottom_K_W|7|/1.0/|1|
quiescent_uA|7|/12.5/17|1000|into AVIN, not switching
uvlo_rising_V|7|/2.5/2.7|1|AVIN, PMBus start; the converter starts at 2.75 V on PVIN by default
reference_V|8|/0.4/|1|default; 0.25 to 0.75 V by register
clock_kHz|8|500/550/600|1|default setting
clock_range_kHz|8|225//1500|1|adjustment range
switch_high_side_mohm|10|/4.5/|1|BOOT to SW 4.5 V, 25 C
switch_low_side_mohm|10|/0.9/|1|VDD5 4.5 V, 25 C
current_limit_A|11|/52/|1|low side, default; 8 to 62 A by register|type:output overcurrent
tsd_C|13|150/170/|1|bandgap shutdown; the programmable limit is 150 by default""",
 equations=dict(clock_setting=dict(expr='Divider at MSEL1 or register 33h; no divider with 7 to 25 as resistor code: 550 kHz; divider code 0 or 1 275 kHz, 2 or 3 325, 4 or 5 450, 6 or 7 550, 8 or 9 650, 10 or 11 900 kHz',src='ds',loc='p. 39 MSEL1 table',set_by='register',check='code 4: 450 kHz'),
  output_setting=noset('VSEL pin strap at start or VOUT_COMMAND over PMBus; no external divider','p. 27 setting the output voltage','factory default 0.8 V')),
 gaps=[NO_ON])
F['tps40400'] = fam(family='TPS40400',pad='SGND',
 parts={'TPS40400RHLR':dict(pkg='RHL24',pins='CLK CNTL PGOOD SYNC TRACK COMP FB DIFFO VSNS+ VSNS- ISNS- ISNS+ BP3 BP6 GND LDRV SW BOOT HDRV VDD ADDR0 ADDR1 SMBALRT DATA EP',rows='')},
 summary='3-20 V input synchronous step-down controller with PMBus for external N-channel transistors, 200 kHz to 2 MHz by a register, voltage mode control with input feed-forward, 0.6 V reference adjustable from 0.45 to 0.75 V, output and current telemetry, QFN-24',
 rows="""vin_V|5|3//20|1|recommended operating conditions
vin_abs_max_V|4|-0.3//22|1|VDD
sw_abs_max_V|4|-5//27|1|SW
tj_max_C|5|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/31.1/|1|
quiescent_uA|5|/6/15|1000|switching, no driver load
reference_V|5|594/600/606|0.001|default
clock_kHz|5|480/600/720|1|default
clock_range_kHz|5|200//2000|1|nominal range
drv_high_pull_up_ohm|9|/1.25/2.5|1|HDRV
drv_high_pull_down_ohm|9|/1.3/2.6|1|HDRV
drv_low_pull_up_ohm|9|/1.25/2.5|1|LDRV
drv_low_pull_down_ohm|9|/0.8/1.5|1|LDRV
uvlo_rising_V|7|2.475/2.75/3.025|1|VDD, default
tsd_C|8|135/145/155|1|""",
 equations=dict(clock_setting=dict(expr='Register FREQUENCY_SWITCH (33h), 200 kHz to 2 MHz, 600 kHz by default',src='ds',loc='p. 24 and p. 33',set_by='register',check='default: 600 kHz'),
  output_setting=divider(.6,'p. 63 eq. 53',1.2,10,'R1','R_BIAS')),gaps=[_fet,NO_ON])
F['tps65265'] = fam(family='TPS65265',pad='AGND',
 parts={'TPS65265RHBR':dict(pkg='RHBE',pins='V7V PGOOD EN1 EN2 EN3 FB2 COMP2 MODE BST2 PGND2 LX2 PVIN2 PVIN3 LX3 PGND3 BST3 SEQ_DLY COMP3 FB3 ROSC AGND FB1 COMP1 PG_DLY BST1 PGND1 PGND1 LX1 LX1 PVIN1 PVIN1 PSM EP',rows='')},
 summary='4.5-17 V input, three synchronous step-down converters of 5, 3 and 2 A with integrated switches, 250 kHz to 2.3 MHz by a resistor, peak current mode, 0.6 V reference, automatic power sequence, QFN-32',
 rows="""vin_V|5|4.5//17|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|PVIN1, PVIN2, PVIN3
sw_abs_max_V|5|-1.0//19|1|LX1, LX2, LX3
iout_max_A|1|//5|1|buck 1, continuous; buck 2 3 A, buck 3 2 A|text
tj_max_C|5|-40//125|1|recommended operating conditions
"""+theta(5,'32 24.2 6.4 0.2 6.4 1.3')+"""
quiescent_uA|6|550/680/800|1|all three on, not switching; 350 typ with one
shutdown_uA|6|9/11.5/14|1|all off
uvlo_rising_V|6|3.6/3.8/4|1|
uvlo_falling_V|6|3.0/3.2/3.4|1|
reference_V|6|0.592/0.6/0.608|1|
clock_kHz|7|580/610/640|1|R_OSC 82.5 kohm
clock_range_kHz|7|250//2300|1|by the resistor at ROSC
on_time_min_ns|6|/75/120|1|100 mA load
gm_uS|6|174/350/530|1|error amplifier
current_limit_A|6|6.0/8.0/9.6|1|buck 1|type:peak
current_limit_2_A|6|3.85/5.2/6.65|1|buck 2, peak
current_limit_3_A|6|2.6/3.6/4.45|1|buck 3, peak
switch_high_side_mohm|6|/39/|1|buck 1, VIN 12 V; buck 2 52, buck 3 70
switch_low_side_mohm|6|/25/|1|buck 1, VIN 12 V; buck 2 43, buck 3 65
tsd_C|7|/160/|1|""",
 equations=dict(clock_setting=dict(expr='f = 30975*R_OSC^-0.889 kHz with R_OSC in kohm, from ROSC to ground',src='ds',loc='p. 23 eq. 8',set_by='resistor',check=f'82.5 kohm: {30975*82.5**-.889:.0f} kHz (computed)'),output_setting=divider(.6,'p. 13 figure 8-1',1.2,10)),
 gaps=[('vout_V','the sheet gives no output voltage range')])
F['tps65262'] = fam(family='TPS65262',pad='EP',
 parts={'TPS65262RHBR':dict(pkg='RHBE',pins='LVIN2 LOUT2 LFB2 LEN2 PGOOD MODE FB2 EN2 BST2 LX2 PGND2 VIN2 VIN3 PGND3 LX3 BST3 EN3 FB3 AGND V7V COMP1 SS1 FB1 EN1 BST1 LX1 PGND1 VIN1 LEN1 LFB1 LOUT1 LVIN1 EP',rows='')},
 summary='4.5-18 V input, three synchronous step-down converters of 3, 1 and 1 A with integrated switches and two adjustable linear regulators of 200 and 100 mA, 600 kHz, peak current mode, 0.6 V reference, automatic power sequence, QFN-32',
 rows="""vin_V|5|4.5//18|1|recommended operating conditions
vin_abs_max_V|5|-0.3//20|1|VIN1, VIN2, VIN3, LVIN1, LVIN2
iout_max_A|1|//3|1|buck 1, continuous; buck 2 and 3 1 A each|text
tj_max_C|5|-40//125|1|absolute maximum ratings
"""+theta(5,'32 24.2 6.4 0.2 6.4 -')+"""
theta_jc_bottom_K_W|6|/1.3/|1|
quiescent_uA|7|/790/|1|three converters on, not switching, regulators off; 340 with buck 1 alone
shutdown_uA|7|/12/|1|all off
uvlo_rising_V|7|4/4.25/4.5|1|
uvlo_falling_V|7|3.5/3.75/4|1|
reference_V|7|0.594/0.6/0.606|1|TJ -40 to 125 C
clock_kHz|8|570/600/630|1|
on_time_min_ns|7|/80/100|1|
soft_start_current_uA|7|4.3/5/6|1|SS1; 1 ms fixed for buck 2 and 3
gm_uS|7|/300/|1|error amplifier
current_limit_A|7|4.4/5.1/6.06|1|buck 1|type:peak
current_limit_23_A|7|1.8/2.4/3|1|buck 2 and buck 3, peak
switch_high_side_mohm|7|/100/|1|buck 1, VIN 12 V; buck 2 and 3 195
switch_low_side_mohm|7|/65/|1|buck 1, VIN 12 V; buck 2 and 3 145
ldo_vin_V|8|1.3//18|1|LVIN1; LVIN2 the same
ldo_vout_V|8|1//5.5|1|LOUT1 at 200 mA; LOUT2 at 100 mA
ldo_reference_V|8|0.594/0.6/0.606|1|LFB1 and LFB2
ldo_current_limit_mA|8|240/330/|1|LOUT1; LOUT2 120 min, 180 typ
ldo_dropout_mV|8|/120/|1|LOUT1 at 200 mA, LOUT2 at 100 mA
tsd_C|8|/160/|1|""",
 equations=dict(clock_setting=fixed('Fixed 600 kHz','p. 8 oscillator'),output_setting=divider(.6,'p. 14 eq. 1',1.2,10)),
 gaps=[('vout_V','the sheet gives no output voltage range for the converters')])
F['tps65281'] = fam(family='TPS65281',pad='EP',
 parts={'TPS65281RGVR':dict(pkg='RGV',pins='SS COMP ROSC RLIM EN_SW nFAULT AGND SW_OUT SW_IN FB LX BST PGND VIN V7V EN EP',m='latches off on overcurrent',rows=''),
  'TPS65281-1RGVR':dict(pkg='RGV',pins='SS COMP ROSC RLIM EN_SW nFAULT AGND SW_OUT SW_IN FB LX BST PGND VIN V7V EN EP',m='limits the current and recovers',rows='')},
 summary='4.5-18 V input, 3 A synchronous step-down converter with a 2.5-6 V power distribution switch for a USB port, 300 kHz to 1.4 MHz by a resistor, 0.8 V reference, switch current limit by a resistor, the switch {m}, QFN-16 4x4',
 rows="""vin_V|8|4.5//18|1|input voltage range
vin_abs_max_V|7|-0.3//18|1|VIN|text
iout_max_A|1|//3|1|front page|text
tj_max_C|7|-40//125|1|absolute maximum ratings|text
"""+theta(7,'36.5 42.7 14.7 0.5 14.8 3.3')+"""
quiescent_uA|8|/0.8/|1000|not switching, EN_SW low
shutdown_uA|8|/7/20|1|
uvlo_rising_V|8|4.10/4.30/4.50|1|
uvlo_falling_V|8|3.85/4.10/4.35|1|
reference_V|8|0.784/0.8/0.816|1|TJ -40 to 125 C
clock_kHz|8|/510/|1|R_OSC 51 kohm; 600 with ROSC open or at V7V, 270 at ground
clock_range_kHz|8|300//1400|1|by the resistor at ROSC
soft_start_current_uA|8|/4.7/|1|
gm_uS|8|/500/|1|error amplifier
current_limit_A|8|/4/|1|converter|type:peak
usb_switch_vin_V|8|2.5//6|1|SW_IN
usb_switch_limit_A|8|1.18/1.26/1.34|1|R_LIM 20 kohm; 1.2 typ with RLIM open or at SW_IN
tsd_C|9|/160/|1|""",
 equations=dict(clock_setting=dict(expr='f_SW(kHz) = 10*R_OSC(kohm); ROSC open or at V7V 600 kHz, at ground 270 kHz in the table and 300 in the text',src='ds',loc='p. 20 eq. 5',set_by='resistor',check='51 kohm: 510 kHz'),
  output_setting=dict(expr='R2 = R1*0.8/(V_OUT - 0.8), R1 (40.2 kohm) from the output to FB, R2 to ground',src='ds',loc='p. 20 eq. 4',check='5 V: 7.66 kohm (computed), the application circuit has 7.68')),
 gaps=[NO_ON,('vout_V','the sheet gives no output voltage range')])
_p203 = '{a} FB PGOOD COMP VIN VIN SW SW GND GND GND AGND SW SW VIN VIN BOOT VCC EN {b} EP'
for _s,_n,_b,_ss,_ck in (('lm20333','LM20333','SYNC','2/4.5/7','clock_kHz|3|160/200/240|1|SYNC at ground\noff_time_min_ns|4|/170/|1|3 A load'),('lm20343','LM20343','RT','2/5/7','clock_kHz|4|675/750/825|1|R_RT 49.9 kohm\nclock_249k_kHz|4|225/250/325|1|R_RT 249 kohm\nduty_max_pct|4|/80/|1|3 A load')):
    F[_s] = fam(family=_n,pad='GND',parts={_n+'MHX/NOPB':dict(pkg='PWP20',pins=_p203.format(a='SS/TRK',b=_b),rows='')},
     summary='4.5-36 V input, 3 A synchronous step-down converter with integrated 130 and 110 mohm switches, peak current mode control with external compensation, 0.8 V reference, tracking soft start, '+('200 kHz or synchronized to 250 kHz to 1.5 MHz' if _b=='SYNC' else '250 kHz to 1 MHz by a resistor')+', HTSSOP-20',
     rows=f"""vin_V|3|4.5//36|1|operating ratings|text
vin_abs_max_V|3|-0.3//38|1|VIN to GND|text
sw_abs_max_V|3|-0.5//38|1|SW to GND|text
iout_max_A|1|//3|1|front page|text
tj_max_C|3|-40//125|1|operating ratings|text
theta_ja_K_W|4|/27/|1|no airflow, four-layer test board
theta_jc_K_W|4|/5.6/|1|
quiescent_uA|3|/2.3/3|1000|
shutdown_uA|3|/150/180|1|
uvlo_rising_V|3|4/4.25/4.5|1|
reference_V|3|0.788/0.8/0.812|1|
switch_high_side_mohm|3|/130/225|1|3 A
switch_low_side_mohm|3|/110/190|1|3 A
soft_start_current_uA|3|{_ss}|1|
{_ck}
gm_uS|4|450/515/600|1|error amplifier
current_limit_A|4|4.3/5.2/6.0|1|high side|type:peak (high-side switch)
tsd_C|4|/170/|1|""",
     literal={} if _b=='SYNC' else span(250,1000,'by the resistor at RT','p. 10 operation description'),
     equations=dict(clock_setting=fixed('Fixed 200 kHz with SYNC at ground; SYNC takes 250 kHz to 1.5 MHz','p. 3 oscillator') if _b=='SYNC' else dict(expr='R_RT(kohm) = 78000/f_SW(kHz) - 55',src='ds',loc='p. 14 eq. 7',set_by='resistor',check='750 kHz: 49 kohm (computed), the table has 49.9'),
      output_setting=divider(.8,'p. 14 table 1' if _b=='SYNC' else 'p. 14 output voltage equation',3.3,10.2,'R_FB1','R_FB2')),gaps=[NO_ON,('vout_V','the sheet gives no output voltage range')])
F['lm21212-1'] = fam(family='LM21212-1',
 parts={'LM21212MHX-1/NOPB':dict(pkg=None,pkgname='HTSSOP-20 (PWP0020AA)',body=[6.5,4.4,1.1],pins='SYNC SS/TRK EN AVIN PVIN PVIN PVIN PGND PGND PGND SW SW SW SW SW SW PGOOD COMP FB AGND EP',rows='')},
 summary='2.95-5.5 V input, 12 A synchronous step-down converter with integrated 7 and 4.3 mohm switches, 1 MHz or synchronized to 300 kHz to 1.5 MHz, voltage mode control with external compensation, 0.6 V reference, tracking soft start, HTSSOP-20',
 rows="""vin_V|4|2.95//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|PVIN, AVIN
iout_max_A|1|//12|1|front page|text
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/24/|1|four-layer test board
quiescent_uA|5|/1.5/3|1000|
shutdown_uA|5|/50/70|1|
tsd_C|6|/165/|1|10 C hysteresis
uvlo_rising_V|5|2.45/2.70/2.95|1|AVIN
reference_V|5|/0.6/|1|1 % tolerance
switch_high_side_mohm|5|/7/9|1|12 A
switch_low_side_mohm|5|/4.3/6|1|12 A
current_limit_A|5|15/17/19|1|high side|type:peak (high-side switch)
current_limit_valley_A|5|/12/|1|low side
soft_start_current_uA|5|1.3/1.9/2.5|1|
clock_kHz|5|950/1000/1050|1|no signal at SYNC
sync_range_kHz|5|300//1500|1|
on_time_min_ns|5|/140/|1|""",
 equations=dict(clock_setting=fixed('Fixed 1 MHz; SYNC takes 300 kHz to 1.5 MHz','p. 5 oscillator'),output_setting=divider(.6,'p. 16 output voltage',1.2,10,'R_FB1','R_FB2')),gaps=[('vout_V','the sheet gives no output voltage range')])
F['tps61130'] = fam(family='TPS6113x',
 parts={'TPS61130PWR':dict(pkg='PW16',pins='SWP SWN PGND VBAT LBI SKIPEN EN LDOEN LDOIN LDOOUT LDOSENSE GND LBO PGOOD FB VOUT',f='TSSOP-16',rows=theta(4,'100.5 35.9 45.4 2.6 44.8 -')),
  'TPS61130RSAR':dict(pkg='RSA',pins='PGND VBAT LBI SKIPEN EN LDOEN LDOIN LDOOUT LDOSENSE GND LBO PGOOD FB VOUT SWP SWN EP',f='QFN-16 4x4',rows=theta(4,'33.9 36.3 11 0.5 11 2.2'))},
 summary='1.8-6.5 V input synchronous converter for SEPIC and flyback circuits, 1.3 A switch limit, output 2.5 to 5.5 V above or below the input, 500 kHz, 0.5 V reference, with an adjustable 200 mA linear regulator, low battery comparator, {f}',
 rows="""vin_V|5|1.8//6.5|1|
vout_V|5|2.5//5.5|1|adjustable range
vin_abs_max_V|4|-0.3//7|1|VBAT, LDOIN, EN
tj_abs_max_C|4|-40//150|1|operating virtual junction temperature
uvlo_rising_V|11|/1.6/|1|VBAT, about; the same going down|text
sw_abs_max_V|4|-0.3//12|1|SWN
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/10/25|1|into VBAT, no load, linear regulator off; 10 typ into VOUT besides
shutdown_uA|5|/0.2/1|1|
reference_V|5|485/500/515|0.001|
clock_kHz|5|400/500/600|1|
current_limit_A|5|1100/1300/1600|0.001|SWN, output 3.3 V|type:switch
switch_low_side_mohm|5|/200/350|1|SWN, output 3.3 V
switch_high_side_mohm|5|/250/500|1|SWP, output 3.3 V
ldo_vin_V|5|1.8//7|1|LDOIN
ldo_vout_V|5|0.9//5.5|1|adjustable range
ldo_iout_max_mA|5|200/320/|1|
tsd_C|6|/140/|1|""",
 equations=dict(clock_setting=fixed('Fixed 500 kHz','p. 5 oscillator frequency'),output_setting=divider(.5,'p. 14 eq. 1',3.3,180,'R3','R6')),gaps=[NO_ON])
F['tps60110'] = fam(family='TPS60110',pad='EP',
 parts={'TPS60110PWPR':dict(pkg=None,pkgname='HTSSOP-20 with pad (PWP, R-PDSO-G20)',body=[6.5,4.4,1.2],lands=dual(20,5.6,.65,1.6,.3,pad=(3.4,6.5)),landsloc='p. 27 land pattern data',vout=5.0,
   pins='GND SYNC ENABLE FB OUT C1+ IN C1- PGND PGND PGND PGND C2- IN C2+ OUT SKIP COM CLK GND EP',rows='')},
 summary='2.7-5.4 V input, 5 V output, 300 mA regulated charge pump, two push-pull stages with two flying capacitors, 300 kHz or an external clock, pulse skipping by a pin, HTSSOP-20',
 rows="""vin_V|4|2.7//5.4|1|
vin_abs_max_V|3|-0.3//5.5|1|IN, OUT and the logic pins|text
tj_abs_max_C|3|//150|1|maximum junction temperature|text
output_V|4|4.8/5/5.2|1|VIN 3 to 5 V, up to 300 mA
iout_max_A|4|300//|0.001|VIN above 3 V; 150 mA from 2.7 V
theta_ja_K_W|3|/33/|1|pad soldered with thermal vias|text
quiescent_uA|4|/60/90|1|SKIP high, VIN 3.6 V, no load
shutdown_uA|4|/0.05/1|1|VIN 3.6 V
clock_kHz|4|200/300/400|1|internal, VIN 3.6 V
clock_external_kHz|4|400/600/800|1|at CLK with SYNC at IN; the pump runs at half of it""",
 equations=dict(clock_setting=fixed('Fixed 300 kHz; or half the external clock at CLK','p. 4 switching frequency'),output_setting=noset('Fixed output, 5 V','p. 4 output voltage','5 V')),
 gaps=[NO_ON,NO_REF,('current_limit_A','the sheet gives only the current into a shorted output, 150 mA typ'),('tj_max_C','no recommended junction maximum')])
for _s,_n,_sw,_l,_rows in (('lm2705','LM2705',150,'p. 3 pin functions, FB',"""vin_V|5|2.2//7|1|TJ -40 to 125 C
vin_abs_max_V|4|//7.5|1|VIN
uvlo_rising_V|5|/1.8/|1|on and off threshold
sw_abs_max_V|4|//21|1|SW
"""+theta(4,'164.9 116.8 27.8 13.6 27.3 -')+"""
tj_max_C|4|-40//125|1|recommended operating conditions
quiescent_uA|5|/40/70|1|idle, FB 1.3 V; 235 typ while switching
shutdown_uA|5|/0.01/2.5|1|
reference_V|5|1.189/1.237/1.269|1|TJ -40 to 125 C
current_limit_A|5|100/150/180|0.001|limits over TJ -40 to 125 C|type:switch
switch_low_side_mohm|5|/0.7/1.6|1000|
switch_off_time_ns|5|/400/|1|"""),
 ('lm2703','LM2703',350,'p. 2 eq. 1',"""vin_V|3|2.2//7|1|operating conditions|text
vin_abs_max_V|3|//7.5|1|VIN|text
sw_abs_max_V|3|//22.5|1|SW|text
tj_max_C|3|-40//125|1|operating conditions|text
quiescent_uA|3|/40/70|1|idle, FB 1.3 V; 235 typ while switching
shutdown_uA|3|/0.01/2.5|1|
reference_V|3|1.189/1.237/1.269|1|
current_limit_A|3|260/350/400|0.001|minimum over temperature, 275 at 25 C|type:switch
switch_low_side_mohm|3|/0.7/1.6|1000|
switch_off_time_ns|3|/400/|1|
uvlo_rising_V|4|/1.8/|1|on and off threshold
theta_ja_K_W|4|/220/|1|""")):
    F[_s] = fam(family=_n,parts={f'{_n}MFX-ADJ/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',rows='')},
     summary=f'2.2-7 V input step-up converter with an integrated 0.7 ohm switch, {_sw} mA peak current, output up to {20 if _sw==150 else 21} V, on and off control with a 400 ns off-time, 1.237 V reference, 40 uA idle current, SOT-23-5',
     rows=_rows,equations=dict(clock_setting=dict(expr='No clock: the switch turns off at the peak current and stays off for 400 ns',src='ds',loc='switch off time and current limit',set_by='none',check='f stays below 1/(t_on + 400 ns); no frequency is printed'),output_setting=divider(1.237,_l,20,33)),
     gaps=[NO_ON,('clock_kHz','the switch turns off at the current limit and stays off for 400 ns; there is no clock'),('vout_V','the sheet gives only an upper end on the front page')])
# --- batch 33: power modules, and the TPS6287x stackable converters
PACKAGE['SIU8'] = ('SIU0008A','uSIP-8 (SIU0008A)',[2.6,2.0,1.2],[*[[str(1+i),-.6,round(-.9+.6*i,3),.53,.26] for i in range(4)],*[[str(5+i),.6,round(.9-.6*i,3),.53,.26] for i in range(4)]],'0.53 0.26 0.6 1.2')
PACKAGE['SIP8A'] = ('SIP0008A','uSIP-8 (SIP0008A)',[2.9,2.3,1],[[f'{r}{c}',float(c-2),round(.8*(i-1),3),.3,.3] for i,r in enumerate('ABC') for c in (1,2,3) if (r,c)!=('B',3)],'0.3 1 0.8')
PACKAGE['RDL'] = ('RDL0020A','B3QFN-20 (RDL0020A)',[5.5,5,4.1],[['1',-2.0,-2.175,1.4,.5],*[[str(2+i),-2.25,round(-1.25+.5*i,3),.9,.25] for i in range(6)],['8',-2.0,2.125,1.4,.5],['9',2.0,2.125,1.4,.5],
 *[[str(10+i),2.25,round(1.25-.5*i,3),.9,.25] for i in range(6)],['16',2.0,-2.175,1.4,.5],['17',0,-1.613,1.58,.875],['18',0,-.538,1.58,.875],['19',0,.538,1.58,.875],['20',0,1.613,1.58,.875]],'1.4 0.5 0.9 0.25 4 4.5 0.925 0.875 1.075 0.538 1.58')
PACKAGE['RDA'] = ('RDA0015A','B3QFN-15 (RDA0015A)',[5.5,5,4.1],[['1',-2.0,-2.145,1.4,.5],*[[str(2+i),-2.35,round(-1.17+.65*i,3),.7,.35] for i in range(5)],['7',-2.0,2.155,1.4,.5],['8',2.0,2.155,1.4,.5],
 *[[str(9+i),2.35,round(1.43-.65*i,3),.7,.35] for i in range(5)],['14',2.0,-2.145,1.4,.5],['15',0,0,2.5,2.5]],'1.4 0.5 0.7 0.35 4 4.7 0.65 1.43 0.975 0.725 2.5')
_smd = 'large solder mask defined lands with notched edges; not transcribed, see the drawing in the sheet'
_rdn = dict(pkg=None,pkgname='QFN-FCMOD-11 (RDN0011A)',body=[4.5,3.5,2.1],nolands=_smd)
F['tpsm365r6'] = fam(family='TPSM365R3/TPSM365R6',
 parts={**{f'TPSM365R{i}{f}RDNR':dict(_rdn,pins='PGOOD EN VIN VOUT SW SW BOOT VCC FB GND RT',f=str(c),m='forced PWM' if f else 'pulse skipping at light load',out='output of 1 to 13 V by a divider, 200 kHz to 2.2 MHz by a resistor',
    rows=f'reference_V|10|0.985/1/1.01|1|\nquiescent_uA|8|11/17/24|1|VIN 13.5 V, not switching\nclock_kHz|9|0.93/1/1.05|1000|RT at VCC; 2.2 MHz typ with RT at ground\n'+_l) for i,c,_l in ((3,.3,'iout_max_A|7|0//0.3|1|recommended operating conditions\ncurrent_limit_A|8|0.42/0.5/0.575|1|high side|type:peak (high-side switch)\ncurrent_limit_valley_A|8|0.27/0.35/0.42|1|low side'),(6,.6,'iout_max_A|7|0//0.6|1|recommended operating conditions\ncurrent_limit_A|8|0.87/1/1.11|1|high side|type:peak (high-side switch)\ncurrent_limit_valley_A|8|0.6/0.7/0.8|1|low side')) for f in ('','F')},
  **{f'TPSM365R6V{v}RDNR':dict(_rdn,pins='PGOOD EN VIN VOUT SW SW BOOT VCC BIAS GND MODE/SYNC',f='0.6',m='pulse skipping or forced PWM by a pin',out=f'{v:g}{".3" if v==3 else ""} V output, 1 MHz with synchronization',vout=3.3 if v==3 else 5.0,
    rows=f'output_V|4|/{"3.3" if v==3 else 5}/|1|fixed\nquiescent_uA|8|0.25/0.672/1.05|1|into VIN at 13.5 V, not switching, BIAS at 5.25 V\nclock_kHz|4|/1/|1000|\niout_max_A|7|0//0.6|1|recommended operating conditions\ncurrent_limit_A|8|0.87/1/1.11|1|high side|type:peak (high-side switch)\ncurrent_limit_valley_A|8|0.6/0.7/0.8|1|low side',
    equations=dict(clock_setting=fixed('Fixed 1 MHz; MODE/SYNC takes 200 kHz to 2.2 MHz','p. 4 device comparison table'),output_setting=noset(f'Fixed output, {"3.3" if v==3 else 5} V','p. 4 device comparison table',f'{"3.3" if v==3 else 5} V')),literal={}) for v in (3,5)}},
 summary='3.6-65 V input, {f} A step-down module with integrated inductor, {out}, {m}, spread spectrum, 4.5x3.5 mm QFN-11',
 rows=f"""vin_V|7|3.6//65|1|recommended operating conditions; runs down to 3 V once started
vin_abs_max_V|6|-0.3//70|1|VIN to GND
tj_max_C|7|-40//125|1|recommended operating conditions
{theta(7,'56.3 53.9 17.3 10.7 17.2 -')}
shutdown_uA|8|/0.5/1.3|1|VIN 13.5 V
uvlo_rising_V|8|/3.4/3.6|1|VIN
switch_high_side_mohm|9|/560/920|1|0.3 A
switch_low_side_mohm|9|/280/480|1|0.3 A
on_time_min_ns|9|40/57/86|1|VIN 24 V, 0.6 A
off_time_min_ns|9|40/58/77|1|
tsd_C|12|158/168/180|1|""",
 literal=dict(clock_range_kHz=dict(min=200,max=2200,cond='by the resistor at RT, or a clock at MODE/SYNC',src='ds',loc='p. 7 recommended operating conditions',method='text')),
 equations=dict(clock_setting=dict(expr='R_T(kohm) = 18286/f_SW(kHz)^1.021; RT at VCC 1 MHz, at ground 2.2 MHz',src='ds',loc='p. 25 eq. 7',set_by='resistor',check=f'400 kHz: {18286/400**1.021:.1f} kohm (computed), the table has 39.2'),
  output_setting=divider(1.0,'p. 19 eq. 1',5,10,'R_FBT','R_FBB')),gaps=[NO_REF])
F['tpsm33625'] = fam(family='TPSM33615/TPSM33625',
 parts={f'TPSM336{i}5{f}RDNR':dict(_rdn,pins='PGOOD EN VIN VOUT SW SW BOOT VCC FB GND '+('MODE/SYNC' if f else 'RT'),f=str(c),m='1 MHz with synchronization, light load mode by a pin' if f else '200 kHz to 2.2 MHz by a resistor, pulse skipping at light load',
   rows=_l+('\nclock_kHz|4|/1/|1000|' if f else '\nclock_kHz|9|2000/2200/2300|1|RT at ground'),**({'equations':dict(clock_setting=fixed('Fixed 1 MHz; MODE/SYNC takes 200 to 2500 kHz','p. 4 device comparison table'))} if f else {})) for i,c,_l in (
    (1,1.5,'iout_max_A|7|0//1.5|1|recommended operating conditions\ncurrent_limit_A|8|2.58/3/3.42|1|high side, duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|8|1.44/1.75/2.06|1|low side'),
    (2,2.5,'iout_max_A|7|0//2.5|1|recommended operating conditions\ncurrent_limit_A|8|4.2/4.9/5.5|1|high side, duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|8|2.38/2.9/3.42|1|low side')) for f in ('','F')},
 summary='3-36 V input, {f} A step-down module with integrated inductor, output of 1 to 15 V, {m}, 1 V reference, spread spectrum, 4.5x3.5 mm QFN-11',
 rows="""vin_V|7|3//36|1|recommended operating conditions, once started
vin_abs_max_V|6|-0.3//40|1|VIN to GND
vout_V|7|1//15|1|recommended operating conditions
tj_max_C|7|-40//125|1|recommended operating conditions
theta_ja_K_W|7|/22/|1|evaluation board
theta_jc_top_K_W|7|/52.1/|1|
theta_jb_K_W|7|/16.6/|1|
psi_jt_K_W|7|/8.1/|1|
psi_jb_K_W|7|/16.3/|1|
quiescent_uA|8|/1.2/|1|into VIN, not switching, 25 C
shutdown_uA|8|/0.3/|1|25 C
uvlo_rising_V|8|3.2/3.35/3.5|1|
reference_V|8|/1.0/|1|25 C; 1 % over the input range
tsd_C|10|158/168/186|1|""",
 literal=dict(clock_range_kHz=dict(min=200,max=2200,cond='by the resistor at RT; 200 to 2500 kHz by a clock at MODE/SYNC',src='ds',loc='p. 7 recommended operating conditions',method='text')),
 equations=dict(clock_setting=dict(expr='R_RT(kohm) = 18286/f_SW(kHz)^1.021; RT at ground 2.2 MHz',src='ds',loc='p. 20 eq. 9',set_by='resistor',check=f'1000 kHz: {18286/1000**1.021:.1f} kohm (computed)'),output_setting=divider(1.0,'p. 14 eq. 2',5,10,'R_FBT','R_FBB')),
 gaps=[NO_ON])
F['tpsm83100'] = fam(family='TPSM8310x',
 parts={f'TPSM8310{s}SIUR':dict(pkg='SIU8',pins='VIN GND GND VOUT FB GND MODE EN',m=m,rows='') for s,m in (('0','no output discharge'),('1','output discharge while off'),('1L','output discharge while off, no fast ramp'))},
 summary='1.6-5.5 V input buck-boost module with integrated inductor, output of 1.2 to 5.5 V by a divider, 2 MHz, 3 A switch limit, light load mode by a pin, {m}, 2.0x2.6 mm uSIP-8',
 rows=f"""vin_V|4|1.6//5.5|1|recommended operating conditions; 1.65 V to start
vin_abs_max_V|4|-0.3//6.0|1|VIN, VOUT, EN, FB, MODE
vout_V|4|1.2//5.5|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/100/|1|standard board; 48.9 on the evaluation board
theta_jc_top_K_W|4|/42.2/|1|
theta_jb_K_W|4|/33.2/|1|
psi_jb_K_W|4|/32.2/|1|
quiescent_uA|5|/8/|1|into VOUT, VIN 2.2 V, output 3.3 V; 0.15 into VIN
shutdown_uA|5|/0.5/0.9|1|25 C
uvlo_rising_V|5|1.5/1.55/1.599|1|
switch_high_side_mohm|5|/45/|1|Q1, VIN to the inductor; Q4, the inductor to VOUT, 85
switch_low_side_mohm|5|/50/|1|Q2 and Q3
current_limit_A|5|2.6/3/3.35|1|Q1, output sourcing current|type:peak (high-side switch)
reference_V|5|495/500/505|0.001|
tsd_C|5|/160/|1|
soft_start_ms|5|6.42/7.55/8.68|1|
clock_kHz|5|1.8/2/2.2|1000|""",
 equations=dict(clock_setting=fixed('Fixed 2 MHz','p. 5 switching frequency'),output_setting=divider(.5,'p. 8 eq. 1',3.3,91,'R1','R2')),gaps=[NO_ON])
F['tpsm861253'] = fam(family='TPSM86125x',
 parts={**{f'TPSM86125{d}RDXR':dict(pkg=None,pkgname='QFN-FCMOD-7 (RDX0007A)',body=[4,3.3,2.1],nolands=_smd,pins='VIN SW VOUT PGND PG EN FB',out='adjustable output up to '+str(v)+' V',m=m,
    rows=f'vout_V|3|0.6//{v}|1|family devices table\nreference_V|5|591/600/609|0.001|TJ -40 to 125 C\ncurrent_limit_A|5|1.5/2.3/3.1|1|low side|type:valley (low-side switch)\nquiescent_uA|5|/{q}/|1|no load, not switching') for d,v,m,q in ((2,10,'pulse skipping at light load',100),(7,5.5,'forced continuous conduction',370))},
  'TPSM861253RDXR':dict(pkg=None,pkgname='QFN-FCMOD-7 (RDX0007A)',body=[4,3.3,2.1],nolands=_smd,pins='VIN SW VOUT PGND PG EN VOS',vout=3.3,out='3.3 V output',m='forced continuous conduction',
    rows='output_V|5|3.25/3.3/3.35|1|TJ -40 to 125 C\ncurrent_limit_A|6|1.5/2.3/2.9|1|low side|type:valley (low-side switch)\nquiescent_uA|5|/370/|1|no load, not switching',equations=dict(output_setting=noset('Fixed output, 3.3 V; VOS goes to the output','p. 3 family devices','3.3 V')))},
 summary='3-17 V input, 1 A step-down module with integrated inductor, {out}, 1.4 MHz, {m}, adaptive on-time control without compensation parts, 4x3.3 mm QFN-7',
 rows=f"""vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN
iout_max_A|4|0//1|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
{theta(5,'61.3 60.8 20.0 7.5 19.2 -')}
shutdown_uA|5|/2/|1|
uvlo_rising_V|5|2.8/2.9/3.0|1|
switch_high_side_mohm|5|/55/|1|VIN 5 V and above
switch_low_side_mohm|5|/24/|1|VIN 5 V and above
clock_kHz|5|/1.4/|1000|output 3.3 V; rises to 2 MHz with outputs above 3.6 V
on_time_min_ns|5|/60/|1|
off_time_min_ns|5|/110/|1|
tsd_C|6|/155/|1|""",
 equations=dict(clock_setting=fixed('Fixed 1.4 MHz; 2 MHz with an output above 3.6 V and a duty cycle under 0.62','p. 13 frequency table'),output_setting=divider(.6,'p. 16 eq. 2',3.3,30,'R_FBT','R_FBB')),gaps=[NO_REF])
F['tpsm84209'] = fam(family='TPSM84209',
 parts={'TPSM84209RKHR':dict(pkg=None,pkgname='QFN-9 (RKH0009A)',body=[4.5,4,2.1],nolands=_smd,pins='FB VIN VOUT SW SW DNC DNC GND EN',rows='')},
 summary='4.5-28 V input, 2.5 A step-down module with integrated inductor, output of 1.2 to 6 V by a divider, 750 kHz, pulse skipping at light load, 4.5x4 mm QFN-9',
 rows="""vin_V|4|4.5//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|VIN
vout_V|4|1.2//6|1|recommended operating conditions
iout_max_A|4|0//2.5|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/32.7/|1|test board of the sheet
psi_jt_K_W|5|/2.2/|1|
psi_jb_K_W|5|/17/|1|
shutdown_uA|5|/2/|1|
uvlo_rising_V|5|3.8/4.1/4.4|1|
reference_V|5|0.581/0.596/0.611|1|25 C, 0.2 A
current_limit_A|5|/4.8/|1|output overcurrent threshold|type:output overcurrent
soft_start_ms|6|/5/|1|
clock_kHz|6|578/750/923|1|
tsd_C|6|/165/|1|""",
 equations=dict(clock_setting=fixed('Fixed 750 kHz','p. 6 switching frequency'),output_setting=divider(.6,'p. 11 eq. 1',3.3,2.21,'R_FBT','R_FBB')),
 gaps=[NO_ON,('quiescent_uA','the sheet gives only the shutdown current')])
F['tpsm84205'] = fam(family='TPSM842xx',
 parts={f'TPSM842{d}EAB':dict(pkg=None,pkgname='TO-220 footprint, 3 pins (EAB0003A)',body=[11.1,10,7.8],nolands='through-hole: three 0.635 mm square pins 2.54 mm apart, plated holes of at least 1.01 mm, 1.71 mm lands; the record holds surface lands only',pins='VIN GND VOUT',vout=v,out=f'{v:g} V output',m=f'{lo}',
   rows=f'vin_V|4|{lo}//28|1|recommended operating conditions\noutput_V|5|/{pv}/|1|3 % set-point tolerance at 25 C',equations=dict(output_setting=noset(f'Fixed output, {v:g} V','p. 5 output voltage',f'{v:g} V'))) for d,v,lo,pv in (('03',3.3,'4.5','3.3'),('05',5.0,'7','5.0'),('12',12.0,'14.5','12.0'))},
 summary='{m}-28 V input, 1.5 A step-down module with integrated inductor and capacitors on a three-pin through-hole board in the TO-220 footprint, {out}, 400 kHz, pulse skipping at light load',
 rows="""vin_abs_max_V|4|-0.3//30|1|input
iout_max_A|4|0//1.5|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/56/|1|test board of the sheet
psi_jt_K_W|5|/0.9/|1|
psi_jb_K_W|5|/1.7/|1|
uvlo_rising_V|5|/4.1/4.4|1|
current_limit_A|5|/3.1/|1|output overcurrent threshold|type:output overcurrent
soft_start_ms|6|/5/|1|
clock_kHz|6|290/400/510|1|
tsd_C|6|/165/|1|""",
 equations=dict(clock_setting=fixed('Fixed 400 kHz','p. 6 switching frequency')),gaps=[NO_ON,NO_REF,('quiescent_uA','the sheet gives no supply current')])
F['tpsm63606'] = fam(family='TPSM63606',
 parts={f'TPSM63606{s}RDLR':dict(pkg='RDL',pins='VIN1 SW CBOOT RBOOT VLDOIN AGND VCC VOUT1 VOUT2 FB AGND RT PG EN/SYNC NC VIN2 PGND PGND PGND PGND',m=m,rows='') for s,m in (('',''),('S',', spread spectrum'))},
 summary='3-36 V input, 6 A step-down module with integrated inductor, output of 1 to 16 V, 200 kHz to 2.2 MHz by a resistor or a clock, 1 V reference, adjustable switch node rise time{m}, 5.5x5 mm QFN-20',
 rows="""vin_V|6|3//36|1|recommended operating conditions; 3.95 V to start
vin_abs_max_V|5|-0.3//42|1|VIN1, VIN2
vout_V|6|1//16|1|recommended operating conditions
iout_max_A|6|0//6|1|recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/33.1/|1|test board of the sheet; 22.6 on the evaluation board
psi_jt_K_W|6|/1/|1|
psi_jb_K_W|6|/12.3/|1|
quiescent_uA|7|/7/|1|into VIN, not switching, 25 C; 25 typ into VLDOIN
shutdown_uA|7|/1/|1|25 C
uvlo_rising_V|7|/3.6/|1|VCC
reference_V|7|/1.0/|1|25 C; 1 % over the input range
current_limit_A|7|8.3/9.3/10.3|1|high side, duty cycle near 0|type:peak (high-side switch)
current_limit_valley_A|7|6.5/7.1/7.7|1|low side
clock_kHz|8|1980/2200/2420|1|R_RT 5.76 kohm; 180 to 220 at 66.5 kohm
clock_range_kHz|8|200//2200|1|by the resistor at RT or a clock
on_time_min_ns|8|/55/70|1|
off_time_min_ns|8|/65/85|1|
tsd_C|8|158/168/180|1|""",
 equations=dict(clock_setting=dict(expr='R_RT(kohm) = 13.46/f_SW(MHz) - 0.44',src='ds',loc='p. 17 eq. 5',set_by='resistor',check='200 kHz: 66.86 kohm (computed), the table has 66.5'),output_setting=divider(1.0,'p. 15 eq. 1',5,10,'R_FBT','R_FBB')),
 gaps=[])
F['tpsm53604'] = fam(family='TPSM53604',
 parts={'TPSM53604RDAR':dict(pkg='RDA',pins='VIN EN NC DNC DNC PGOOD VOUT VOUT FB NC NC AGND V5V VIN PGND',note='The exposed pad has two 1.5 mm wide extensions, 4.6 mm over all, that the land pattern here leaves out',rows='')},
 summary='3.8-36 V input, 4 A step-down module with integrated inductor, output of 1 to 7 V by a divider, 1.4 MHz, 1 V reference, 24 uA quiescent current, 5.5x5 mm QFN-15',
 rows="""vin_V|4|3.8//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN to PGND
vout_V|4|1//7|1|recommended operating conditions
iout_max_A|4|0//4|1|recommended operating conditions
tj_max_C|4|-40//150|1|absolute maximum ratings
theta_ja_K_W|5|/19.5/|1|test board of the sheet
psi_jt_K_W|5|/1.0/|1|
psi_jb_K_W|5|/5.5/|1|
tsd_C|5|/165/|1|
quiescent_uA|5|/24/|1|not switching
shutdown_uA|5|/5/10|1|
uvlo_rising_V|5|/3.55/|1|VIN
reference_V|5|0.985/1/1.015|1|
current_limit_A|5|/5.5/|1|output overcurrent threshold|type:output overcurrent
clock_kHz|6|/1.4/|1000|2 A, 25 C""",
 equations=dict(clock_setting=fixed('Fixed 1.4 MHz','p. 6 switching frequency'),output_setting=divider(1.0,'p. 12 eq. 1',5,2.49,'R_FBT','R_FBB')),gaps=[NO_ON])
F['tps82671'] = fam(family='TPS8267x',
 parts={f'TPS8267{d}SIPR':dict(pkg='SIP8A',balls='A1=VOUT A2=VIN A3=VIN B1=MODE B2=EN C1=GND C2=GND C3=GND',vout=v,out=f'{v} V output',rows=f'output_V|4|/{v}/|1|fixed; tolerance -2 % and +3 to +4 % in pulse frequency mode, 2 % in PWM',
   equations=dict(output_setting=noset(f'Fixed output, {v} V','p. 4 device comparison table',f'{v} V'))) for d,v in (('1',1.8),('2',1.5),('3',1.26),('5',1.2),('6',1.1))},
 summary='2.3-4.8 V input, 600 mA step-down module with integrated inductor and capacitors, {out}, 5.5 MHz, light load mode by a pin, 2.9x2.3 mm uSIP-8, 1 mm high',
 rows="""vin_V|6|2.3//4.8|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|VIN
iout_max_A|6|0//600|0.001|recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|6|/125/|1|to the top; 70 to the bottom
quiescent_uA|6|/17/40|1|not switching; 5.8 mA typ in PWM operation
shutdown_uA|6|/0.5/5|1|
uvlo_rising_V|6|/2.05/2.1|1|
current_limit_A|7|/1100/|0.001|peak input current|type:peak (high-side switch)
clock_kHz|7|4.9/5.45/6.0|1000|PWM operation
tsd_C|7|/140/|1|""",
 equations=dict(clock_setting=fixed('Fixed 5.5 MHz, spread','p. 7 oscillator')),gaps=[NO_ON,NO_REF])
F['tps62870'] = fam(family='TPS6287x',pad='EP',
 parts={f'TPS6287{d}Z0WRXSR':dict(pkg=None,pkgname='VQFN-FCRLF-16 (RXS0016A)',body=[3.55,2.55,1.05],nolands='the ground and input lands are notched and overlap the thermal pad; not transcribed, see the drawing in the sheet',f=str(i),
   pins='COMP GOSNS VOSNS EN VIN GND SW GND VIN PG MODE/SYNC SDA SCL SYNC_OUT VSEL FSEL EP',rows=f'iout_max_A|8|//{i}|1|recommended operating conditions\ncurrent_limit_A|11|{l}|1|high side, DC|type:peak (high-side switch)') for d,i,l in ((0,6,'9/12/14'),(1,9,'12/16/18'),(2,12,'15/20/22'),(3,15,'18/24/26'))},
 summary='2.7-6 V input, {f} A stackable synchronous step-down converter with I2C, output of 0.4 to 3.35 V in register steps with four start values by a pin, 1.5, 2.25, 2.5 or 3 MHz by a resistor, fixed frequency control with differential sensing, wettable flanks, QFN-16',
 rows="""vin_V|8|2.7//6|1|recommended operating conditions
vin_abs_max_V|8|-0.3//6.5|1|VIN
tj_max_C|9|-40//125|1|recommended operating conditions
"""+theta(9,'43.2 19.2 7.7 0.5 7.7 6.3')+"""
quiescent_uA|9|/1.75/3|1000|no load, not switching, 25 C
shutdown_uA|9|/16.5/40|1|standby, EN low, 25 C
uvlo_rising_V|9|2.5/2.6/2.7|1|
clock_kHz|11|2.025/2.25/2.475|1000|6.2 kohm from FSEL to GND
switch_high_side_mohm|11|/7/16|1|VIN 3.3 V
switch_low_side_mohm|11|/4.1/9.4|1|VIN 3.3 V
tsd_C|10|/170/|1|""",
 literal=span(1500,3000,'four values by the resistor at FSEL','p. 22 frequency options'),
 equations=dict(clock_setting=dict(expr='FSEL at ground 1.5 MHz, 6.2 kohm to ground 2.25 MHz, 47 kohm to VIN 2.5 MHz, at VIN 3 MHz',src='ds',loc='p. 22 frequency options',set_by='resistor',check='47 kohm to VIN: 2.5 MHz'),
  output_setting=noset('VSEL sets the start voltage and the address: 6.2 kohm to GND 0.800 V, GND 0.750 V, VIN 0.875 V, 47 kohm to VIN 0.800 V; then the output register, 0.4 to 1.675 V in 5 mV steps by default','p. 5 device options, p. 23 table 7-3','code 0x50 (80): 0.8 V')),
 gaps=[NO_ON,('reference_V','the output is set in a register, there is no divider'),('vout_V','the table ends the range at 3.35 V or VIN - 1.4 V, whichever is lower')])
# --- batch 34: more chargers, regulated charge pumps, the LM27xx controllers, LM34910, the automotive LM536xx step-down converters
PACKAGE['DRCU'] = ('DRC0010U','VSON-10 (DRC0010U)',[3,3,1],dual(10,2.8,.5,.6,.25,pad=(1.65,2.4)),'0.6 0.25 2.8 0.5 1.65 2.4')
F['bq25171-q1'] = fam(family='BQ25171-Q1',cls='charger',linear=True,pad='GND',
 parts={'BQ25171QWDRCRQ1':dict(pkg='DRCU',pins='IN ISET CE TS GND CHM_TMR STAT1 STAT2 VSET OUT EP',rows='')},
 summary='800 mA linear charger for one or two lithium cells or one to six NiMH cells, 3-18 V input, 40 V input rating, automotive; charge voltage, chemistry with timer and current each set by a resistor',
 rows='''vin_V|4|3.0//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//40|1|IN
vin_ovp_V|6|18.1/18.4/18.7|1|IN rising
uvlo_rising_V|6|3.05/3.09/3.15|1|IN rising, voltage to start charging
icharge_max_A|7|10//800|0.001|charge current regulation range
prog_gain_V|7|270/300/330|1|charge current times RISET, 10 to 800 mA
rprog_kohm|4|0.375//30|1|RISET, recommended operating conditions
iprecharge_ratio|7|/20/|0.01|of the charge current
iterm_ratio|7|/10/|0.01|of the charge current
vprecharge_V|7|2.7/2.8/3.0|1|per cell, lithium-ion setting; 2.0 typ for LiFePO4
recharge_drop_V|7|75/100/125|0.001|per cell, lithium-ion setting; 200 mV typ for LiFePO4
rds_on_mohm|7|/845/1350|1|IN above 5 V, TJ -40 to 125 C
iout_limit_A|7|0.9/1/1.1|1|output current limit threshold
quiescent_uA|6|/0.45/0.6|1000|IN 5 V, OUT 3.8 V, charge enabled, 0 A
shutdown_uA|6|/2/4|1|IN 5 V, CE high, no battery
battery_leakage_uA|6|/0.350/0.6|1|OUT 4.2 V, charge disabled, 25 C
tj_reg_C|8|/125/|1|
tsd_C|8|/150/|1|falls back at 135 C
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'60.3 73.1 34.2 6.0 34.2 16.7'),
 literal=dict(vreg_V=dict(min=3.5,max=8.4,cond='lithium settings: 3.50, 3.60, 3.70, 3.80, 3.90, 4.05, 4.10, 4.20, 4.35, 7.00, 7.20, 7.40, 8.20 and 8.40 V by the resistor at VSET; accuracy 0.8 % over temperature',src='ds',loc='p. 18 table 7-2, p. 6 charge voltage accuracy',method='table')),
 equations=dict(clock_setting=NO_CLOCK,
  charge_current=noset('I_CHG = K_ISET/R_ISET, K_ISET = 300 A*ohm','p. 7 charge current setting factor','R_ISET 600 ohm: 0.5 A, as in the accuracy rows'),
  charge_voltage=noset('Resistor from VSET to ground read once at start-up: 18 kohm 4.20 V, 15 kohm 4.35 V, 24 kohm 4.10 V, 82 kohm 3.60 V, 3.6 kohm 8.40 V (lithium settings of CHM_TMR)','p. 18 table 7-2','18 kohm: one cell at 4.20 V')),
 gaps=[NO_CURVE])
F['bq24298'] = fam(family='bq24298',cls='charger',
 parts={'BQ24298RTWR':dict(pkg=None,pkgname='WQFN-24 (RTW)',body=[4,4,.8],nolands='the sheet holds no land pattern',pins='VBUS PSEL PG STAT SCL SDA INT OTG CE ILIM TS QON BAT BAT SYS SYS PGND PGND SW SW BTST REGN PMID VBUS EP',rows='')},
 summary='3.9-6.2 V input, 3 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches, 5 V boost up to 1.5 A out of the battery, input source selection by a pin, set over I2C',
 rows='''vin_V|6|3.9//6.2|1|recommended operating conditions
vin_abs_max_V|5|-2//15|1|VBUS, converter not switching
sw_abs_max_V|5|-2//7|1|SW
uvlo_rising_V|6|3.6//|1|VBUS rising, for active I2C, no battery
isys_max_A|6|//3.5|1|SYS, recommended operating conditions
vreg_V|33|3.504//4.400|1|register range; accuracy 0.5 % at 4.112 and 4.208 V|text
icharge_max_A|6|//3|1|recommended operating conditions; register range 512 to 3008 mA
iterm_A|7|/256/|0.001|ITERM set to 256 mA; accuracy 20 %
vprecharge_V|7|2.8/3.0/3.1|1|precharge to fast charge, REG04[1] = 1
recharge_drop_V|7|/100/|0.001|below the regulated voltage, REG04[0] = 0
quiescent_uA|6|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|6|/5/|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|6|/32/55|1|no VBUS or high-impedance mode, battery switch on, -40 to 85 C
rds_on_in_mohm|7|/28/41|1|reverse blocking switch, VBUS to PMID
switch_high_side_mohm|7|/39/58|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|7|/61/90|1|SW to PGND, TJ -40 to 125 C
rds_on_bat_mohm|7|/24/35|1|SYS to BAT, TJ -20 to 125 C
ilim_gain_V|7|395/435/475|1|input current limit times RILIM
current_limit_A|8|5.3/7.5/|1|cycle-by-cycle|type:peak (high-side switch)
clock_kHz|8|1300/1500/1700|1|
vin_ovp_V|6|6.2//6.6|1|VBUS rising
tj_reg_C|8|/120/|1|REG06[1:0] = 11, junction temperature regulation
tsd_C|8|/160/|1|30 C hysteresis
tj_max_C|8|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(6,'32.2 29.8 9.1 0.3 9.1 2.2'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz typ; no setting pin','p. 8 PWM switching frequency'),
  charge_current=noset('I_CHG = 512 mA + 64 mA*n, n the six bits REG02[7:2], up to 3008 mA (I2C register); input current limit 435 V/R_ILIM at most','p. 32 charge current control register, p. 7 K_ILIM','n = 24 (default 011000): 2048 mA')),
 gaps=[*BY_REGISTER])
_yff42 = dict(pkg=None,pkgname='DSBGA-42 (YFF0042)',body=[2.822,2.528,.625],lands=[[f'{"ABCDEFG"[r]}{c+1}',round(-1+.4*c,3),round(-1.2+.4*r,3),.23,.23] for r in range(7) for c in range(6)],landsloc='p. 60 land pattern YFF0042')
_g898 = lambda c3,d3,b5:grid([('BAT','A1,B1,C1,D1,E1'),('SYS','A2,B2,C2,D2,E2'),('BATSEN','F1'),('STAT','G1'),('INT','F2'),('ILIM','G2'),('SCL','A3'),('SDA','B3'),(c3,'C3'),(d3,'D3'),('VBUS','E3,F3,G3'),('TS','A4'),('CE','B4'),('OTG','C4'),('PMID','D4,E4,F4,G4'),('REGN','A5'),(b5,'B5'),('SW','C5,D5,E5,F5,G5'),('BTST','A6'),('QON','B6'),('PGND','C6,D6,E6,F6,G6')])
F['bq25898'] = fam(family='bq25898 and bq25898D',cls='charger',
 parts={'BQ25898YFFR':dict(_yff42,balls=_g898('PSEL','PG','VOK'),m='source selection by a pin',rows=''),
  'BQ25898DYFFR':dict(_yff42,balls=_g898('D+','D-','DSEL'),m='detection and high-voltage adapter handshake at D+ and D-',rows='')},
 summary='3.9-14 V input, 4 A switching charger for one lithium cell, 1.5 MHz, power path with integrated switches and a 5 mohm battery switch, 4.55-5.55 V 2.4 A boost out of the battery, {m}, set over I2C',
 rows='''vin_V|8|3.9//14|1|recommended operating conditions
vin_abs_max_V|7|-2//22|1|VBUS, converter not switching
sw_abs_max_V|7|-3//16|1|SW
vin_ovp_V|9|13.9//14.6|1|VBUS rising
uvlo_rising_V|8|3.6//|1|VBUS, for active I2C, no battery
iin_max_A|8|//3.25|1|recommended operating conditions
vreg_V|9|3.840//4.608|1|register range in 16 mV steps; accuracy 0.5 % at 4.208 and 4.352 V
icharge_max_A|8|//4|1|recommended operating conditions; register range 0 to 4032 mA in 64 mA steps
iprecharge_A|9|64//1024|0.001|register range
iterm_A|9|64//1024|0.001|register range
vprecharge_V|9|2.8/3.0/3.15|1|precharge to fast charge, REG06[1] = 1
recharge_drop_V|10|/100/|0.001|below the regulated voltage, REG06[0] = 0; 200 mV with 1
quiescent_uA|8|/1.5/3|1000|into VBUS, converter not switching
battery_leakage_uA|8|//5|1|VBUS below the lockout, VBAT 4.2 V, between BAT and VBUS
battery_standby_uA|8|/32/60|1|no VBUS, high-impedance mode, battery switch on, TJ below 85 C
rds_on_in_mohm|9|/28/47|1|reverse blocking switch, VBUS to PMID, TJ -40 to 125 C
switch_high_side_mohm|9|/24/40|1|PMID to SW, TJ -40 to 125 C
switch_low_side_mohm|9|/12/21|1|SW to GND, TJ -40 to 125 C
rds_on_bat_mohm|10|/5/10|1|SYS to BAT, TJ -40 to 125 C
ilim_gain_V|10|290/320/350|1|input current limit times RILIM, 1.5 A
clock_kHz|13|1320/1500/1680|1|digital clock; the PWM frequency row prints the same limits without a typical value
boost_vout_V|11|4.55//5.55|1|register range in 64 mV steps
tj_reg_C|11|/120/|1|REG08[1:0] = 11, junction temperature regulation
tsd_C|11|/160/|1|30 C hysteresis
tj_max_C|8|//125|1|upper end of the characterised range, table heading; no recommended value printed|text
'''+theta(8,'53.5 0.2 8.2 0.9 8.2 -'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1.5 MHz nominal; no setting pin','p. 13 and p. 11'),
  charge_current=noset('I_CHG = 64 mA*n, n the seven bits REG04[6:0] (I2C register), up to 4032 mA; input current limit 320 V/R_ILIM at most','p. 9 fast charge current, p. 10 K_ILIM, p. 38 REG04','n = 63: 4032 mA')),
 gaps=[*BY_REGISTER,('current_limit_A','the sheet gives no peak limit of the converter switches')])
F['bq21080'] = fam(family='BQ21080',cls='charger',linear=True,
 parts={'BQ21080YBGR':dict(pkg=None,pkgname='DSBGA-8 (YBG)',body=[1.6,1.1,.5],nolands='the sheet holds no package drawing',balls='A1=INT A2=IN B1=SCL B2=SYS C1=SDA C2=BAT D1=TS/MR D2=GND',note='Body length and width from the front page; the height is the 0.5 mm of the YBG0008-C01 drawing of the BQ25180 in the same package.',rows='')},
 summary='800 mA linear charger for one lithium cell with power path, 3.5-4.65 V set over I2C, 25 V input rating, 4 uA battery quiescent current, ship mode',
 rows='''vin_V|6|3//5.5|1|input voltage operating range
vin_abs_max_V|5|-0.3//25|1|IN
uvlo_rising_V|6|//3|1|IN rising
charge_enable_vin_V|6|/3/3.15|1|IN rising, voltage to start charging
vreg_V|7|3.5//4.65|1|register range in 10 mV steps; accuracy 0.5 %
icharge_max_A|7|5//800|0.001|charge current regulation range
iprecharge_ratio|7|/20/|0.01|of the charge current
vprecharge_V|7|2.9/3/3.1|1|battery rising, VLOWVSEL at 3.0 V
recharge_drop_V|8|75/100/130|0.001|below the regulated voltage, VRCH = 0; 200 mV typ with 1
rds_on_bat_mohm|7|/55/110|1|battery switch, 500 mA
rds_on_in_mohm|7|/270/350|1|input switch, 1 A
quiescent_uA|6|/0.75/2|1000|VIN 5 V, charge enabled at 0 mA, SYS at 4.5 V
battery_leakage_uA|6|/4/7.5|1|no input, VBAT 3.6 V, push button function on, TJ 0 to 85 C
battery_ship_nA|6|/30/|1|ship mode, VBAT 3.6 V
tj_reg_C|8|/100/|1|THERM_REG = 00
tsd_C|8|/150/|1|falls back at 135 C
tj_max_C|6|-40//125|1|recommended operating conditions
theta_ja_K_W|5|/65/|1|evaluation board
theta_jb_K_W|5|/30.3/|1|board not stated in the sheet''',
 equations=dict(clock_setting=NO_CLOCK,
  charge_current=noset('I_CHG set in a register (I2C), 5 to 800 mA','p. 7 charge current regulation range','register at 630 mA: 567 to 693 mA')),
 literal=dict(rds_on_mohm=dict(typ=325,max=460,cond='input switch 270 typ, 350 max plus battery switch 55 typ, 110 max',src='ds',loc='p. 7 on-resistance',method='computed')),
 gaps=[('prog_gain_V','the charge current is set in a register, not by a resistor'),('iterm_ratio','set in a register; the table prints only the accuracy'),NO_CURVE])
base.DRAWN['DQC0010A']['bq25060'] = 25
F['bq25060'] = fam(family='bq25060',cls='charger',linear=True,pad='VSS',
 parts={'BQ25060DQCR':dict(pkg='DQC',pins='IN ISET VSS LDO NC BAT EN CHG BGATE OUT EP',rows='')},
 summary='1 A linear charger for one lithium cell, 4.2 V, power path through an external battery transistor, 4.9 V 60 mA output, 30 V input rating',
 rows='''vin_V|2|4.4//10.2|1|IN operating voltage range, recommended
vin_abs_max_V|2|-0.3//30|1|IN|text
uvlo_rising_V|2|3.25/3.40/3.55|1|VIN 0 to 4 V
vreg_V|3|4.179/4.200/4.221|1|TA 25 C; 4.16 minimum from 0 to 125 C
icharge_max_A|3|100//1000|0.001|programmable range, RISET 1 to 10 kohm
prog_gain_V|3|900/1000/1100|1|input current limit or fast charge current times RISET
rprog_kohm|2|1//10|1|RISET, recommended operating conditions
vprecharge_V|3|2.4/2.5/2.6|1|power path control off, BGATE at VSS; 2.9 typ with it
iprecharge_A|3|41.5/45/48.5|0.001|BGATE at VSS; 37 mA typ with the battery transistor
iterm_ratio|3|7.5/10.5/13.5|0.01|of the input current limit, 100 mA to 1 A
quiescent_uA|3|//3|1000|VIN 6 V, no load
battery_leakage_uA|3|//6|1|VIN 0 V, TJ 85 C
vin_dpm_V|3|4.2/4.30/4.4|1|the charge current falls to hold the input here
ldo_V|4|4.7/4.9/5.1|1|VIN 5.5 V, 0 to 50 mA
tj_reg_C|4|/125/|1|
tsd_C|4|/155/|1|TJ rising
tj_max_C|2|0//125|1|recommended operating conditions
theta_ja_K_W|2|/58.7/|1|JEDEC board with a 2 by 3 via matrix under the pad|text''',
 literal=dict(rds_on_mohm=dict(typ=667,max=1200,cond='500 mV typ, 900 max from IN to OUT at 0.75 A',src='ds',loc='p. 3 dropout',method='computed'),
  recharge_drop_V=dict(min=.065,typ=.1,max=.13,cond='below the regulated voltage',src='ds',loc='p. 3 recharge detection threshold',method='text')),
 equations=dict(clock_setting=NO_CLOCK,
  charge_current=noset('I_IN,LIM = K_ISET/R_ISET, K_ISET = 1000 A*ohm, EN at VSS; 467 mA typ with EN open','p. 17 eq. 5','R_ISET 2 kohm: 0.5 A')),
 gaps=[('iprecharge_ratio','a fixed current, see iprecharge_A'),NO_CURVE])
F['reg710-33'] = fam(family='REG710, REG71050 and REG71055',pad='net not named in the pin table',
 parts={f'REG710NA-{v:g}/{q}':dict(pkg='DBV6',vout=v,m=f'{v:g} V',i=0,pins='VOUT GND EN CPUMP- VIN CPUMP+',rows=f'output_V|5|{o}|1|10 mA from {w} V, 30 mA from {x} V input\nvin_V|4|{w}//5.5|1|tested start-up\n'+theta(4,'184.4 124.6 30.6 22.1 30.1'))
  for v,q,o,w,x in ((5,'3K','4.7/5/5.3','2.7','3'),(3.3,'3K','3.1/3.3/3.5','1.8','2.2'),(3,'3K','2.82/3/3.18','1.8','2.2'),(2.7,'250','2.54/2.7/2.86','1.8','2'),(2.5,'250','2.35/2.5/2.65','1.8','2'))}
 |{f'REG710{n}DDCR':dict(pkg='DDC',vout=v,m=f'{v:g} V',pins='VOUT GND EN CPUMP- VIN CPUMP+',rows=f'output_V|5|{o}|1|10 mA from {w} V, 30 mA from {x} V input\nvin_V|4|{w}//5.5|1|tested start-up\n'+theta(4,'204.6 50.5 54.3 0.8 52.8'))
  for n,v,o,w,x in (('50',5,'4.7/5/5.3','2.7','3'),('55',5.5,'5.2/5.5/5.8','3','3.25'))}
 |{'REG71050DRVR':dict(pkg='DRV',vout=5,m='5 V',pins='CPUMP+ VIN CPUMP- GND EN VOUT EP',rows='output_V|5|4.7/5/5.3|1|10 mA from 2.7 V, 30 mA from 3 V input\nvin_V|4|2.7//5.5|1|tested start-up\n'+theta(4,'119.1 110.5 88.7 7.7 89 61.8'))},
 summary='Regulated charge pump that steps down or up, {m} fixed output, 30 mA from an input up to 5.5 V, 1 MHz with pulse skipping, one flying capacitor',
 rows="""vin_abs_max_V|3|-0.3//6|1|
iout_max_A|5|30//|0.001|nominal output current, 25 C
quiescent_uA|4|/65/100|1|no load, 25 C
shutdown_uA|4|/0.01/1|1|25 C
clock_kHz|4|/1/|1000|during an active period
current_limit_A|5|/100/|0.001|short-circuit output current|type:output overcurrent
output_ripple_mV|5|/35/|1|peak to peak, 30 mA, 25 C
tsd_C|5|/160/|1|recovers at 140 C""",
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1 MHz; the output is regulated by skipped cycles; no setting pin','p. 4 oscillator frequency'),output_setting=noset('Fixed output of the version, 2.5, 2.7, 3, 3.3, 5 or 5.5 V','p. 5 output voltage','REG710-3.3: 3.3 V')),
 gaps=[NO_ON,NO_REF,('tj_max_C','no recommended junction maximum; the ambient range is -40 to 85 C')])
F['reg711-33'] = fam(family='REG711',
 parts={f'REG711EA-{v:g}/{q}':dict(pkg=None,pkgname='VSSOP-8 (DGK)',body=[3,3,1.1],note='Body from the DGK0008A drawing that other TI sheets carry for this package; this sheet holds no drawing.',nolands='the sheet holds no package drawing',vout=v,m=f'{v:g} V',pins='NC EN VIN GND PGND CPUMP- CPUMP+ VOUT',rows=f'output_V|2|{o}|1|15 mA from {w} V, 50 mA from {x} V input\nvin_V|2|{w}//5.5|1|guaranteed start-up')
  for v,q,o,w,x in ((5,'2K5','4.75/5.0/5.25','2.7','3.0'),(3.3,'250','3.14/3.3/3.46','1.8','2.2'),(3,'2K5','2.85/3.0/3.15','1.8','2.2'),(2.5,'2K5','2.38/2.5/2.62','1.8','2.0'))},
 summary='Regulated charge pump that steps down or up, {m} fixed output, 50 mA from an input up to 5.5 V, 1 MHz with pulse skipping, one flying capacitor, MSOP-8',
 rows="""vin_abs_max_V|3|-0.3//5.5|1||text
iout_max_A|2|50//|0.001|nominal output current
quiescent_uA|2|/60/100|1|no load
shutdown_uA|2|/0.01/2|1|VIN 1.8 to 5.5 V
clock_kHz|2|/1.0/|1000|during an active period
current_limit_A|2|/80/|0.001|short-circuit output current|type:output overcurrent
output_ripple_mV|2|/40/|1|peak to peak, 50 mA
tsd_C|2|/160/|1|recovers at 140 C
theta_ja_K_W|2|/150/|1|MSOP-8""",
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 1 MHz; the output is regulated by skipped cycles; no setting pin','p. 2 oscillator frequency'),output_setting=noset('Fixed output of the version, 2.5, 2.7, 3, 3.3 or 5 V','p. 2 output voltage','REG711-3.3: 3.3 V')),
 gaps=[NO_ON,NO_REF,('tj_max_C','no recommended junction maximum; the specified ambient range is -40 to 85 C')])
F['tps60240'] = fam(family='TPS6024x',
 parts={f'TPS6024{i}DGK{q}':dict(pkg=None,pkgname='VSSOP-8 (DGK)',body=[3,3,1.1],note='Body from the DGK0008A drawing that other TI sheets carry for this package; this sheet holds no drawing.',nolands='the sheet holds no land pattern',vout=v,m=f'{v:g} V',pins='VOUT EN C2- GND C1- VIN C1+ C2+',rows=f'output_V|5|{o}|1|{w} to 5.5 V input, up to 25 mA\nvin_V|4|{lo}//5.5|1|recommended operating conditions')
  for i,q,v,o,w,lo in ((0,'R',3.3,'3.2175/3.3/3.3825','2.4','1.8'),(1,'R',5,'4.875/5/5.125','3','2.7'),(2,'T',2.7,'2.6325/2.7/2.7675','2.3','1.8'),(3,'R',3,'2.925/3/3.075','2.3','1.8'))},
 summary='Low-noise regulated charge pump that steps down or up, {m} fixed output, 25 mA from an input up to 5.5 V, 170 uV rms output noise, 160 kHz, two flying capacitors',
 rows="""vin_abs_max_V|4|-0.3//6|1|
iout_max_A|4|/25/|0.001|recommended operating conditions
quiescent_uA|5|/250/400|1|no load, VIN 3 V
shutdown_uA|5|/0.1/1|1|
clock_kHz|5|100/160/300|1|internal clock
current_limit_A|5|//80|0.001|short-circuit output current|type:output overcurrent
tsd_C|5|/160/|1|recovers at 140 C
"""+theta(4,'174 66 95 8.8 94 -'),
 equations=dict(clock_setting=fixed('Fixed internal clock, 160 kHz typ; no setting pin','p. 5 internal clock source'),output_setting=noset('Fixed output of the version, 2.7, 3, 3.3 or 5 V','p. 5 output voltage','TPS60240: 3.3 V')),
 gaps=[NO_ON,NO_REF,('tj_max_C','only the absolute maximum, 125 C, is printed')])
F['lm2770'] = fam(family='LM2770',pad='GND',
 parts={'LM2770SD-1215/NOPB':dict(pkg=None,pkgname='WSON-10 (DSC0010A)',body=[3,3,.8],lands=dual(10,2.8,.5,.6,.25,pad=(1.6,2)),landsloc='p. 19 recommended land pattern DSC0010A',vout=1.5,pins='VSEL EN C2+ GND C2- VOUT C1- C1+ VIN SLEEP EP',rows='')},
 summary='2.7-5.5 V input, 250 mA step-down charge pump with several gains, output 1.5 or 1.2 V by a pin, 700 kHz, 20 mA linear regulator for the sleep mode, WSON-10',
 rows="""vin_V|3|2.7//5.5|1|operating ratings|text
vin_abs_max_V|3|-0.3//6.0|1|VIN|text
output_V|4|1.420/1.495/1.570|1|VSEL high, 150 mA, VIN 3 to 4.5 V, limits over temperature
output_low_V|4|1.140/1.205/1.270|1|VSEL low, 150 mA, limits over temperature
iout_max_A|3|0//250|0.001|operating ratings|text
quiescent_uA|5|/55/75|1|no load, SLEEP low; 50 typ, 65 max in the sleep mode
shutdown_uA|5|/0.1/0.5|1|EN low
clock_kHz|5|475/700/925|1|VIN 2.7 to 5.5 V
current_limit_A|11|/400/|0.001|into an output below 165 mV|type:output overcurrent ; text
tsd_C|11|/150/|1|recovers at 140 C|text
tj_max_C|3|-30//105|1|operating ratings|text
theta_ja_K_W|3|/55/|1|WSON-10, depends on the board|text""",
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 700 kHz typ (475 to 925 kHz); no setting pin','p. 5 switching frequency'),output_setting=noset('Fixed outputs: VSEL high gives 1.5 V, low 1.2 V','p. 4 output voltage','VSEL at 1.8 V: 1.495 V typ')),
 gaps=[NO_ON,NO_REF])
_p27 = 'BOOT LG PGND SGND VCC PWGD ISEN EAO SS/TRACK FB FREQ SD PGND HG'
F['lm2727'] = fam(family='LM2727 and LM2737',
 parts={f'LM27{n}MTCX/NOPB':dict(pkg='PW14',pins=_p27.replace('SS/TRACK','SS'),m=m,rows='') for n,m in (('27','latches off after an overvoltage or undervoltage'),('37','does not latch off after an overvoltage or undervoltage'))},
 summary='2.2-16 V power input, 5 V supply, synchronous step-down controller for external N-channel transistors, 50 kHz to 2 MHz by a resistor, voltage mode with external compensation, 0.6 V reference, current limit by the low-side transistor, power good, {m}, TSSOP-14',
 rows="""vin_V|3|4.5//5.5|1|VCC, the control supply; the power input is separate|text
vin_abs_max_V|3|//7|1|VCC|text
vin_power_V|1|2.2//16|1|front page|text
tj_max_C|3|-40//125|1|operating ratings|text
theta_ja_K_W|3|/155/|1|operating ratings|text
reference_V|3|0.589/0.6/0.609|1|VCC 4.5 to 5.5 V, -40 to 125 C
uvlo_rising_V|3|/4.2/|1|VCC
uvlo_falling_V|3|/3.6/|1|VCC
quiescent_uA|3|1/1.5/2|1000|SD 5 V, FB 0.55 V, 600 kHz
shutdown_uA|3|0.15/0.4/0.7|1000|SD at 0 V
limit_current_uA|3|28/50/65|1|ISEN, trip point, -40 to 125 C
soft_start_current_uA|3|5/11/15|1|-40 to 125 C
clock_kHz|4|490/600/700|1|RFADJ 42.2 kohm, -40 to 125 C
drv_high_pull_up_ohm|4|/3/|1|HG, 350 mA
drv_high_pull_down_ohm|4|/2/|1|HG, 350 mA
duty_max_pct|4|/90/|1|300 kHz; 88 at 600 kHz
error_amp_gbw_MHz|4|/5/|1|""",
 literal=span(50,2000,'by the resistor at FREQ, 590 to 11.3 kohm','p. 4 oscillator'),
 equations=dict(clock_setting=_dcr('RFADJ = (20500/f)^1.0526 (kohm, kHz), from FREQ to ground','p. 10 eq. 3',f'300 kHz: {(20500/300)**1.0526:.1f} kohm (computed); the table prints 300 kHz at 88.7 kohm'),
  output_setting=divider(.6,'p. 10 eq. 2',1.2,10,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr='A resistor from ISEN to the switch node; 50 uA through it equals the drop of the low-side transistor at the limit: R_CS = R_DS(on)*I_LIM/50 uA',src='ds',loc='p. 11 current limit, p. 3 ISEN',check='10 mohm, 15 A: 3 kohm (computed)')),
 gaps=[_fet,NO_ON,('vout_V','0.6 V and up; no upper figure in the tables')])
_c27 = 'R_CS = R_DS(on),hot*I_LIM/25 uA, 1 kohm or more, from ISEN to the switch node; 25 uA is the least trip current, 40 uA typ would trip at the wanted limit only on a typical part'
def _r2747(ref,q,p):
    return f"""vin_V|3|3//6|1|VCC, the control supply; the power input is separate|text
vin_abs_max_V|3|-0.3//7|1|VCC|text
vin_power_V|{p}|1//14|1|rail of the power transistors|text
tj_max_C|3|-40//125|1|operating ratings|text
theta_ja_K_W|3|/155/|1|operating ratings|text
reference_V|{q[0]}|{ref}|1|VCC 3 to 6 V, over temperature
quiescent_uA|{q[0]}|{q[1]}|1000|VCC 3.3 V, 600 kHz
shutdown_uA|{q[0]}|/1/3|1|VCC 3.3 V, SD at 0 V
uvlo_rising_V|{q[0]}|/2.79/|1|VCC
uvlo_falling_V|{q[0]}|/2.42/|1|VCC
clock_kHz|4|475/600/725|1|RFADJ 42.2 kohm
limit_current_uA|{q[0]}|25/40/55|1|ISEN, trip point
soft_start_current_uA|{q[0]}|7/10/14|1|SS/TRACK
drv_high_pull_up_ohm|4|/2.7/|1|HG, 350 mA
drv_high_pull_down_ohm|4|/0.8/|1|HG, 350 mA
duty_max_pct|4|/86/|1|300 kHz; 78 at 600 kHz, 67 at 1 MHz
error_amp_gbw_MHz|{q[0]}|/9/|1|"""
_e27 = lambda pt,pc,pi:dict(clock_setting=_dcr('A resistor from FREQ to ground, printed as points and a curve: 750 kohm 50 kHz, 150 kohm 200 kHz, 100 kohm 300 kHz, 42.2 kohm 600 kHz, 18.7 kohm 1 MHz',pt,'100 kohm: 300 kHz'),
  output_setting=divider(.6,pc,1.2,10,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr=_c27,src='ds',loc=pi,check='10 mohm hot, 15 A: 6 kohm, as in the example of the LM2747 sheet'))
_s27 = '1-14 V power input, 3-6 V supply, synchronous step-down controller for external N-channel transistors, 50 kHz to 1 MHz by a resistor, voltage mode with external compensation, 0.6 V reference, current limit by the low-side transistor, tracking, power good, '
F['lm2747'] = fam(family='LM2747',parts={'LM2747MTCX/NOPB':dict(pkg='PW14',pins=_p27.replace('FREQ','FREQ/SYNC'),rows='sync_range_kHz|4|250//1000|1|external clock, coupled by a capacitor')},
 summary=_s27+'synchronisation, 1 % reference, TSSOP-14',rows=_r2747('0.594/0.6/0.606',('4','1.1/1.7/2.3'),3),
 literal=span(50,1000,'by the resistor at FREQ/SYNC, 750 to 18.7 kohm','p. 4 oscillator'),
 equations=_e27('p. 4 oscillator, p. 3 pin description','p. 10 eq. 2','p. 17 eq. 8'),
 gaps=[_fet,NO_ON,('vout_V','0.6 V and up; no upper figure in the tables')])
F['lm2745'] = fam(family='LM2745 and LM2748',
 parts={'LM2745MTCX/NOPB':dict(pkg='PW14',m='synchronisation',pins=_p27.replace('FREQ','FREQ/SYNC'),rows=_r2747('0.591/0.6/0.609',('3','1.1/1.7/2.3'),3)+'\nsync_range_kHz|4|250//1000|1|external clock, coupled by a capacitor'),
  'LM2748MTCX/NOPB':dict(pkg='PW14',m='no synchronisation',pins=_p27,rows=_r2747('0.591/0.6/0.609',('3','1.0/1.5/2.1'),3))},
 summary=_s27+'{m}, 1.5 % reference, TSSOP-14',rows='',
 literal=span(50,1000,'by the resistor at FREQ, 750 to 18.7 kohm','p. 4 oscillator'),
 equations=_e27('p. 4 oscillator, p. 2 pin description','p. 9','p. 16'),
 gaps=[_fet,NO_ON,('vout_V','0.6 V and up; no upper figure in the tables')])
F['lm27403'] = fam(family='LM27403',pad='EP',
 parts={'LM27403SQX/NOPB':dict(pkg='RTW',pins='SS/TRACK RS FB COMP FADJ SYNC UVLO/EN OTP D+ D- PGOOD VIN GND VDD LG SW HG CBOOT NC NC NC NC CS+ CS- EP',rows='')},
 summary='3-20 V input, synchronous step-down controller for external N-channel transistors, 200 kHz to 1.2 MHz by a resistor, voltage mode with external compensation, inductor current sensing with temperature compensation by a remote transistor, 0.6 V reference, remote sense, WQFN-24',
 rows="""vin_V|5|3.0//20|1|recommended operating conditions; 3 to 5.5 V with VIN tied to VDD
vin_abs_max_V|5|-0.3//22|1|VIN
tj_max_C|5|-40//125|1|recommended operating conditions
reference_V|6|594/600/606|0.001|FB
quiescent_uA|6|/3.5/5.0|1000|not switching
shutdown_uA|6|/25/45|1|UVLO/EN at 0 V
uvlo_rising_V|6|2.6/2.7/2.8|1|VIN and VDD rising
clock_kHz|6|435/500/555|1|RFADJ 20 kohm
on_time_min_ns|6|/30/|1|500 kHz
off_time_min_ns|6|110/150/190|1|500 kHz
duty_max_pct|6|90/93/|1|500 kHz
vdd_V|6|4.2/4.7/5.3|1|25 mA
limit_current_uA|7|9.3/9.9/10.5|1|CS-, 25 C; rises with the sensed inductor temperature
drv_high_pull_up_ohm|7|/1.5/|1|HG
drv_high_pull_down_ohm|7|/1.0/|1|HG
drv_low_pull_up_ohm|7|/1.5/|1|LG
drv_low_pull_down_ohm|7|/0.9/|1|LG
drv_dead_time_ns|7|/15/|1|
soft_start_current_uA|7|1.0/3.0/5.0|1|SS/TRACK
en_threshold_V|7|1.11/1.15/1.18|1|UVLO/EN rising
error_amp_gbw_MHz|6|/6/|1|
tsd_C|8|/150/|1|
"""+theta(6,'32.7 31.2 11.2 0.2 11.2 1.4'),
 literal=span(200,1200,'by the resistor at FADJ or an external clock at SYNC','p. 18 frequency adjust, p. 19'),
 equations=dict(clock_setting=_dcr('RFADJ = 10000/(f^0.99 - 100) - 7 (kohm, kHz), from FADJ to ground','p. 18 eq. 3',f'500 kHz: {10000/(500**.99-100)-7:.1f} kohm (computed), 20 kohm in table 1'),
  output_setting=divider(.6,'p. 16 reference, p. 27',1.2,20,'R_FB1','R_FB2'),
  current_limit_setting=dict(expr='R_ISET = R_dcr*(I_OCP + dI_L/2)/I_CS, I_CS = 9.9 uA, from CS- to the output',src='ds',loc='p. 22 eq. 8',check='1.1 mohm, 28.5 A, no ripple: 3.17 kohm (computed)')),
 gaps=[('current_limit_A','set by the resistor at CS- and the inductor resistance; see equations.current_limit_setting'),('vout_V','0.6 V to more than 90 % of the input (p. 16)')])
F['lm34910'] = fam(family='LM34910',pad='EP',
 parts={'LM34910SDX/NOPB':dict(pkg='DPR',pins='SW BST ISEN SGND RTN FB SS RON/SD VCC VIN EP',rows='')},
 summary='8-36 V input, 1.25 A step-down converter with an integrated 0.45 ohm, 40 V switch and an external diode, constant on-time without loop compensation, on-time by a resistor, valley current limit, external soft start, 2.5 V reference, WSON-10',
 rows='''vin_V|3|8.0//36|1|operating ratings|text
vin_abs_max_V|3|//40|1|VIN to GND|text
iout_max_A|1|/1.25/|1|front page|text
tj_max_C|3|-40//125|1|operating ratings|text
quiescent_uA|3|/0.63/1|1000|not switching, FB at 3 V
shutdown_uA|3|/80/250|1|RON/SD at 0 V
switch_high_side_mohm|3|/0.45/0.95|1000|200 mA
soft_start_current_uA|3|/11.5/|1|
uvlo_rising_V|3|/5.8/|1|VCC rising; 150 mV hysteresis
vcc_V|3|6.6/7/7.4|1|start-up regulator
current_limit_A|4|1/1.25/1.5|1|current out of ISEN|type:valley
reference_V|4|2.440/2.5/2.550|1|
off_time_min_ns|4|/280/|1|
on_time_min_ns|8|200//|1|to be kept at the highest input voltage; sets the highest frequency|text
tsd_C|4|/175/|1|20 C hysteresis''',
 equations=cot('f = V_OUT/(1.3e-10*R_ON) (Hz, V, ohm), R_ON from VIN to RON/SD, in continuous conduction; t_ON = 1.3e-10*R_ON/V_IN','p. 6 eq. 1, p. 8 eq. 5',5,200,5/(1.3e-10*2e5)/1e3,divider(2.5,'p. 7 eq. 4',5,2.5)),
 gaps=[('clock_kHz','the resistor and the output voltage set it (equations.clock_setting); the table has no value'),('clock_range_kHz','no range in the sheet; the shortest on-time of 200 ns limits it'),('theta_ja_K_W','not in the data sheet'),('vout_V','2.5 V and up; no upper figure in the tables')])
_rnl = [['1',-1.9,-2,.6,.4],['2',-1.9,-1.425,.6,.25],['3',-1.9,-.575,.6,.25],['4',-1.7,.25,1,.4],['5',-1.9,1.175,.6,.25],['6',-1.9,1.675,.6,.25],['7',-1.9,2.175,.6,.25],
 ['8',-1,1.875,.4,1.65],['9',0,1.125,.4,3.15],['10',1,1.875,.4,1.65],['11',1.9,2.175,.6,.25],['12',1.9,1.675,.6,.25],['13',1.9,1.175,.6,.25],['14',1.7,.25,1,.4],['15',1.9,-.575,.6,.25],['16',1.9,-1.425,.6,.25],['17',1.9,-2,.6,.4],
 *[[str(18+i),1-.5*i,-2.325,.25,.75] for i in range(5)]]
_v53 = {0:('adjustable output','reference_V|8|0.99/1/1.01|1|TJ -40 to 125 C\nvout_V|6|3.3//10|1|recommended operating conditions',None),
 3.3:('3.3 V fixed output','output_V|9|3.24/3.3/3.35|1|VIN 3.9 to 36 V, 3.5 A',3.3),5:('5 V fixed output','output_V|9|4.925/5/5.08|1|VIN 5.6 to 36 V, 3.5 A',5)}
_fx = noset('Fixed output of the version, 3.3 or 5 V, FB to the output','p. 3 device comparison','LM536x5 suffix 5 or L: 5 V, 3 or N: 3.3 V')
F['lm53635-q1'] = fam(family='LM53625-Q1 and LM53635-Q1',
 parts={f'LM536{n}5{s}QRNLRQ1':dict(pkg=None,pkgname='VQFN-HR-22 (RNL0022B)',body=[5,4,.9],lands=_rnl,landsloc='p. 54 land pattern RNL0022B',m=f'{i} A',f=_v53[v][0]+(', spread spectrum' if ss else ''),**({'vout':v} if v else {}),
   pins='VCC CBOOT SYNC PVIN1 PGND1 PGND1 PGND1 PGND1 SW PGND2 PGND2 PGND2 PGND2 PVIN2 AVIN FPWM NC EN RESET AGND FB BIAS',
   rows=_v53[v][1]+f'\niout_max_A|6|//{i}|1|recommended operating conditions\ncurrent_limit_A|8|{h}|1||type:peak (high-side switch)\ncurrent_limit_valley_A|8|{l}|1||type:valley (low-side switch)',
   equations=dict(output_setting=_fx if v else divider(1,'p. 28 eq. 3',5,12.5,'R_FBT','R_FBB')))
  for n,i,h,l in ((2,2.5,'3.5/5/6.5','2.5/3.5/4.1'),(3,3.5,'4.5/6/7.5','3.5/4.5/5.1')) for s,v,ss in (('A',0,0),('3',3.3,0),('5',5,0),('M',0,1),('N',3.3,1),('L',5,1))},
 summary='3.9-36 V input (3.55 V typ to start), {m} synchronous step-down converter with integrated 60/40 mohm switches, 2.1 MHz fixed frequency, {f}, 6 uA quiescent current, synchronisation, reset output, automotive, VQFN-22',
 rows='''vin_V|6|3.9//36|1|recommended operating conditions, after start-up
vin_abs_max_V|5|-0.3//40|1|AVIN and PVIN
tj_max_C|6|-40//150|1|recommended for 408 hours; 125 C for 1000 hours
tsd_C|19|/165/|1|about; starts again at about 150 C|text
uvlo_rising_V|7|3.2/3.55/3.95|1|minimum input voltage to operate
uvlo_falling_V|7|2.95/3.25/3.55|1|minimum input voltage to operate
quiescent_uA|7|/6/|1|not switching, BIAS at 5 V
shutdown_uA|7|/2/|1|EN low, 25 C; 5 max at 150 C
clock_kHz|7|1.85/2.1/2.35|1000|VIN 13.5 V, PWM operation
sync_range_kHz|7|1.9/2.1/2.3|1000|
on_time_min_ns|9|/65/84|1|VIN 18 V, 1 A
switch_high_side_mohm|8|/60/130|1|VIN 13 V, 1 A
switch_low_side_mohm|8|/40/80|1|VIN 13 V, 1 A
en_threshold_V|8|1.7//2|1|EN rising
duty_max_pct|8|/80/|1|2.1 MHz; 98 in dropout
'''+theta(6,'29.4 14.2 5.4 1.2 5.4 2.4'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.1 MHz typ; an external clock at SYNC overrides it; no setting pin','p. 7 switching frequency')),
 gaps=[NO_REF])
_v60 = {0:('adjustable output','reference_V|8|0.985/1/1.015|1|over temperature\nvout_V|5|3.3//6|1|recommended operating conditions'),
 3.3:('3.3 V fixed output','output_V|8|3.23/3.3/3.37|1|VIN 4.0 to 36 V, full load'),5:('5 V fixed output','output_V|8|4.9/5/5.1|1|VIN 5.8 to 36 V, full load')}
F['lm53601-q1'] = fam(family='LM53600-Q1 and LM53601-Q1',pad='GND',
 parts={f'LM5360{n}{s}QDSXRQ1':dict(pkg=None,pkgname='WSON-10 (DSX0010)',body=[3,3,.8],lands=dual(10,2.8,.5,.6,.25,pad=(1.65,2.4)),landsloc='p. 43 land pattern DSX0010A, the same in the DSX0010C and DSX0010D drawings; four tabs 0.25 by 0.5 mm at the ends of the pad are left out',m=m,f=_v60[v][0]+(', spread spectrum' if ss else ''),**({'vout':v} if v else {}),
   pins='SW BOOT VCC FB '+('AGND' if v else 'BIAS')+' RESET EN VIN SYNC/MODE GND EP',
   rows=_v60[v][1]+f'\niout_max_A|5|0//{i}|0.001|recommended operating conditions\ncurrent_limit_A|7|{h}|1|duty cycle near 0|type:peak (high-side switch)\ncurrent_limit_valley_A|7|{l}|1||type:valley (low-side switch)',
   equations=dict(output_setting=_fx if v else divider(1,'p. 22 eq. 2',5,25,'R_FBT','R_FBB')))
  for n,m,i,h,l in ((0,'650 mA',650,'1.0/1.35/1.65','0.65/0.78/0.93'),(1,'1 A',1000,'1.5/1.83/2.1','1.0/1.2/1.43')) for s,v,ss in (('A',0,0),('3',3.3,0),('5',5,0),('M',0,1),('N',3.3,1),('L',5,1))},
 summary='3.8-36 V input, {m} synchronous step-down converter with integrated 220/200 mohm switches, 2.1 MHz fixed frequency that folds back at high input, {f}, 6.5 uA quiescent current, synchronisation, reset output, automotive, WSON-10',
 rows='''vin_V|5|3.8//36|1|recommended operating conditions, after start-up
vin_abs_max_V|5|-0.3//42|1|VIN to GND
tj_max_C|5|-40//150|1|recommended operating conditions
uvlo_rising_V|6|3.2/3.6/3.75|1|minimum input voltage to operate
quiescent_uA|6|/6.5/|1|not switching, BIAS at 5 V
shutdown_uA|6|/1.8/|1|EN at 0 V, 25 C; 3 max at 85 C
clock_kHz|7|1.89/2.1/2.4|1000|VIN 13.5 V, PWM operation
sync_range_kHz|7|1.9/2.1/2.3|1000|VIN from 1 V above the output to 18 V
on_time_min_ns|9|/50/80.5|1|VIN 18 V, 500 mA
off_time_min_ns|9|/90/125|1|500 mA
switch_high_side_mohm|7|/220/|1|
switch_low_side_mohm|7|/200/|1|
en_threshold_V|7|1.7//2.0|1|EN rising
duty_max_pct|8|/76/|1|2.1 MHz; 96 in frequency foldback
tsd_C|8|151/167/185|1|rising
'''+theta(6,'46.2 31.5 20.9 0.3 21.0 4.1'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 2.1 MHz typ, lower at a high input voltage; an external clock at SYNC/MODE overrides it; no setting pin','p. 7 switching frequency')),
 gaps=[NO_REF])


# Rows read on the rendered page or its text because the column check of the shared code cannot place them: ranges and tables without the headings
# MIN, TYP and MAX, limits on lines of their own, a number that stands twice.
base.READ.update({
 'bq24210':'recharge_drop_V', 'bq25300':'sw_abs_max_V', 'bq25303j':'sw_abs_max_V', 'bq25570':'vbat_uv_V', 'bq25618':'inductor_uH', 'bq25628e':'icharge_max_A',
 'bq25896':'icharge_max_A', 'lm20133':'tj_max_C vin_V vin_abs_max_V', 'lm22672':'sync_range_kHz', 'lm22677':'sync_range_kHz', 'lm22680':'sync_range_kHz',
 'lm25011':'current_sense_threshold_mV', 'lm2651':'iout_max_A',
 'lm2653':'clock_kHz current_limit_A duty_max_pct iout_max_A quiescent_uA reference_V shutdown_uA soft_start_current_uA switch_high_side_mohm switch_low_side_mohm tj_max_C uvlo_rising_V vin_V vin_abs_max_V',
 'lm2662':'clock_range_kHz', 'lm2670':'iout_max_A', 'lm2671':'iout_max_A sync_range_kHz', 'lm2672':'iout_max_A sync_range_kHz', 'lm2673':'iout_max_A',
 'lm2677':'iout_max_A', 'lm2700':'sw_abs_max_V tj_abs_max_C tj_max_C vin_abs_max_V vout_V',
 'lm2705':'current_limit_A quiescent_uA reference_V shutdown_uA switch_low_side_mohm vin_V',
 'lm2727':'clock_kHz drv_high_pull_down_ohm drv_high_pull_up_ohm duty_max_pct', 'lm27761':'vout_magnitude_V', 'lm27762':'reference_negative_magnitude_V',
 'lm2832':'sw_abs_max_V tj_max_C vin_V vin_abs_max_V', 'lm2833':'sw_abs_max_V tj_max_C vin_V vin_abs_max_V', 'lm2852':'shutdown_uA', 'lm3102':'quiescent_uA reference_V',
 'lm3224':'sw_abs_max_V tj_abs_max_C tj_max_C vin_abs_max_V',
 'lm3477':'clock_kHz current_sense_threshold_mV duty_max_pct ea_gm_uS on_time_min_ns quiescent_uA reference_V short_circuit_threshold_mV shutdown_uA tj_max_C uvlo_rising_V vin_V vin_abs_max_V',
 'lm3670':'vout_V', 'lm43603':'clock_range_kHz', 'lm4510':'vin_V', 'lm46002':'clock_range_kHz', 'lm5000':'clock_range_kHz tj_abs_max_C', 'lm5166':'output_V',
 'lmc7660':'output_resistance_ohm quiescent_uA tj_max_C', 'lmz10501':'vref_out_V vout_V', 'lmz12003':'iout_max_A', 'lmz14203':'iout_max_A', 'lmz14203h':'iout_max_A',
 'lmz22005':'iout_max_A', 'lmz31506':'clock_range_kHz reference_V', 'lmz31704':'reference_V', 'lmz34002':'clock_range_kHz reference_V', 'lmz35003':'reference_V',
 'lmzm23601':'output_V', 'tlv61048':'clock_range_kHz', 'tlv62090':'vout_V', 'tps40007':'vin_abs_max_V', 'tps51125a':'vout_V', 'tps51200':'iout_max_A',
 'tps51218':'clock_range_kHz tj_max_C', 'tps51225':'tj_max_C', 'tps51363':'clock_kHz vout_V', 'tps53313':'clock_kHz', 'tps53319':'reference_V vdd_V',
 'tps53355':'limit_set_current_uA', 'tps55165-q1':'clock_kHz', 'tps55288':'clock_range_kHz', 'tps55289':'clock_range_kHz', 'tps60403':'flying_capacitor_uF',
 'tps61016':'vin_V', 'tps61026':'output_V', 'tps61045':'off_time_min_ns', 'tps61087':'en_high_V', 'tps61378-q1':'clock_range_kHz', 'tps62056':'output_V',
 'tps62095':'iout_max_A', 'tps62097':'clock_kHz iout_max_A output_V', 'tps62135':'shutdown_uA soft_start_current_uA tsd_C uvlo_falling_V uvlo_rising_V',
 'tps62136':'shutdown_uA soft_start_current_uA tsd_C uvlo_falling_V uvlo_rising_V', 'tps62291':'output_V', 'tps82140':'on_time_min_ns', 'tps82150':'on_time_min_ns',
 'tps82671':'output_V', 'tps82740b':'clock_kHz', 'tpsm33625':'clock_kHz', 'tpsm365r6':'clock_kHz output_V', 'tpsm82913':'clock_range_kHz', 'tpsm84205':'output_V',
 'tpsm84424':'current_limit_A', 'tpsm84824':'current_limit_A', 'tpsm861253':'vout_V'})


# --- facts of the table or the text that the rows above leave out
for _s,_x in {'lm5088':'on_time_min_ns|6|/55/|1|HG, VIN 60 V','lmr14010a':'on_time_min_ns|5|/95/|1|by design','tlv61046a':'on_time_min_ns|5|/150/250|1|',
  'tps55165-q1':'on_time_min_ns|11|/55/65|1|step-down operation; step-up is not given','tps563252':'on_time_min_ns|5|/60/|1|','tps61378-q1':'on_time_min_ns|7|/70/|1|',
  'tps61090':'theta_ja_K_W|20|/38.1/|1|exposed pad soldered, optimised board; the sheet does not describe the board|text',
  'tps54350':'switch_high_side_mohm|4|/100/200|1|VIN 12 V, BOOT 8 V above PH, 0.5 A, from VIN to PH',
  'lm25145':'tsd_C|9|/175/|1|TJ rising, 20 C hysteresis','lm25148':'tsd_C|8|/175/|1|TJ rising, 15 C hysteresis','lm5148':'tsd_C|9|/175/|1|TJ rising, 15 C hysteresis',
  'lm2750':'tsd_C|4|/150/|1|note to the ratings; it restarts at 130|text','lm4510':'tsd_C|4|/150/|1|note to the ratings|text','lm2775':'tsd_C|10|/150/|1|it restarts at 130|text',
  'lm2776':'tsd_C|9|/150/|1|it restarts at 130|text','lm27761':'tsd_C|10|/150/|1|it restarts at 130|text','lm27762':'tsd_C|10|/150/|1|it restarts at 130|text',
  'lm3224':'tsd_C|11|/140/|1|die temperature|text','lmr12010':'tsd_C|14|/165/|1||text','tps61045':'tsd_C|10|/160/|1||text'}.items():
    F[_s]['rows'] = F[_s]['rows'].rstrip()+'\n'+_x

F['tps53311']['gaps'] = [*F['tps53311']['gaps'],('switch_high_side_mohm','the tables give no resistance; the front page prints 24 mohm with 3.3 V input and 19 mohm with 5 V, without naming the switch')]

# --- one meaning per key
# Operating junction limits of sheets that print one besides the absolute maximum: {sheet: row}.
# Land patterns of rectangles in several sizes, read from the outlines of the drawing in the sheet and checked against its printed dimensions:
# drawing: ({sheet: page}, which outlines, 'x,y,width,height' in mm of land 1, 2, ... from the middle of the package).
LANDS = {
 'RYQ0021A':({'tps55289': 45},'',
  '-2.4,-.75,.6,.25 -2.4,-.25,.6,.25 -2.4,.25,.6,.25 -2.4,.75,.6,.25 -2.04,1.375,.25,.65 -1.54,1.4,.25,.6 -1.04,0,.25,3.4 -.54,0,.25,3.4 0,0,.25,3.4 .54,0,.25,3.4 1.04,0,.25,3.4 1.54,1.4,.25,.6 2.04,1.375,.25,.65 2.4,.75,.6,.25 2.4,.25,.6,.25 2.4,-.25,.6,.25 2.4,-.75,.6,.25 2.04,-1.375,.25,.65 1.54,-1.4,.25,.6 -1.54,-1.4,.25,.6 -2.04,-1.375,.25,.65'),
 'RNN0018A':({'tps56c215': 37, 'tps568215': 33},'',
  '-1.65,-.925,.6,.25 -1.375,-.35,1.15,.4 -1.375,.3,1.15,.25 -1.375,.85,1.15,.25 -1.375,1.4,1.15,.25 -.3,.65,.3,2.6 .3,.65,.3,2.6 1.375,1.4,1.15,.25 1.375,.85,1.15,.25 1.375,.3,1.15,.25 1.375,-.35,1.15,.4 1.65,-.925,.6,.25 1.25,-1.65,.25,.6 .75,-1.65,.25,.6 .25,-1.65,.25,.6 -.25,-1.65,.25,.6 -.75,-1.65,.25,.6 -1.25,-1.65,.25,.6'),
 'RDL0020A':({'tpsm63604': 39},'',
  '-2,-2.15,1.4,.5 -2.25,-1.225,.9,.25 -2.25,-.725,.9,.25 -2.25,-.225,.9,.25 -2.25,.275,.9,.25 -2.25,.775,.9,.25 -2.25,1.275,.9,.25 -2,2.15,1.4,.5 2,2.15,1.4,.5 2.25,1.275,.9,.25 2.25,.775,.9,.25 2.25,.275,.9,.25 2.25,-.225,.9,.25 2.25,-.725,.9,.25 2.25,-1.225,.9,.25 2,-2.15,1.4,.5 0,-1.613,1.575,.875 0,-.538,1.575,.875 0,.538,1.575,.875 0,1.613,1.575,.875'),
 'SIT0015A':({'tpsm843620': 38},'',
  '-1.335,-1.5,.625,.3 -1.4,-1,.5,.25 -1.4,-.5,.5,.25 -1.4,0,.5,.25 -1.4,.5,.5,.25 -1.4,1,.5,.25 -1.335,1.5,.625,.3 0,1.4,1.65,.475 1.335,1.5,.625,.3 1.35,.5,.6,1.25 1.4,-.5,.5,.25 1.4,-1,.5,.25 1.335,-1.5,.625,.3 0,-1.405,1.65,.49 0,.01,1.65,1.935'),
 'MOP0024A':({'tpsm82480': 29},'',
  '-3.275,-1.475,1.25,.55 -3.275,0,1.25,1.9 -3.275,1.475,1.25,.55 -1.875,1.475,1,.55 -1,1.475,.25,.55 -.5,1.475,.25,.55 0,1.475,.25,.55 .5,1.475,.25,.55 1,1.475,.25,.55 1.875,1.475,1,.55 3.275,1.475,1.25,.55 3.275,0,1.25,1.9 3.275,-1.475,1.25,.55 1.875,-1.475,1,.55 1,-1.475,.25,.55 .5,-1.475,.25,.55 0,-1.475,.25,.55 -.5,-1.475,.25,.55 -1,-1.475,.25,.55 -1.875,-1.475,1,.55 -1.275,-.675,2.2,.55 1.275,-.675,2.2,.55 1.275,.675,2.2,.55 -1.275,.675,2.2,.55'),
 'VCA0013A':({'tpsm82810': 31, 'tpsm82816': 35},'',
  '-1.2,-.76,.35,1.38 -1.2,.92,.35,1.06 -.575,1.084,.25,.75 0,1.084,.25,.75 .575,1.084,.25,.75 1.2,.92,.35,1.06 1.1,0,.55,.25 1.2,-.92,.35,1.06 .575,-1.084,.25,.75 0,-1.084,.25,.75 -.575,-1.084,.25,.75 0,.36,1.2,.25 0,-.36,1.2,.25'),
 'RKG0041A':({'lmz35003': 35, 'lmz34002': 36},'',
  '-4.025,-4.975,1.35,1.45 -4.35,-3.6,.7,.6 -4.35,-2.7,.7,.6 -4.35,-1.8,.7,.6 -4.35,-.9,.7,.6 -4.35,0,.7,.6 -4.35,.9,.7,.6 -4.35,1.8,.7,.6 -4.35,2.7,.7,.6 -4.35,3.6,.7,.6 -4.025,4.975,1.35,1.45 -2.7,5.35,.6,.7 -1.8,5.35,.6,.7 -.9,5.35,.6,.7 0,5.35,.6,.7 .9,5.35,.6,.7 1.8,5.35,.6,.7 2.7,5.35,.6,.7 4.025,4.975,1.35,1.45 4.35,3.6,.7,.6 4.35,2.7,.7,.6 4.35,1.8,.7,.6 4.35,.9,.7,.6 4.35,0,.7,.6 4.35,-.9,.7,.6 4.35,-1.8,.7,.6 4.35,-2.7,.7,.6 4.35,-3.6,.7,.6 4.025,-4.975,1.35,1.45 2.7,-5.35,.6,.7 1.8,-5.35,.6,.7 .9,-5.35,.6,.7 0,-5.35,.6,.7 -.9,-5.35,.6,.7 -1.8,-5.35,.6,.7 -2.7,-5.35,.6,.7 -.24,-3.3,1,2.15 -1.295,.11,3,2.1 -1.295,3.59,3,2.1 2.34,4.07,1.3,1.14 2.66,1.325,1.94,2.95'),
 'MOL0059A':({'tpsm846c23': 90},'',
  '-6.025,-6.675,2.85,2.55 -7.2,-4.8,.5,.4 -7.2,-4,.5,.4 -7.2,-3.2,.5,.4 -7.2,-2.4,.5,.4 -7.2,-1.6,.5,.4 -7.2,-.8,.5,.4 -7.2,0,.5,.4 -7.2,.8,.5,.4 -7.2,1.6,.5,.4 -7.2,2.4,.5,.4 -7.2,3.2,.5,.4 -7.2,4,.5,.4 -7.2,4.8,.5,.4 -6.025,6.675,2.85,2.55 -4,7.7,.4,.5 -3.2,7.7,.4,.5 -2.4,7.7,.4,.5 -1.6,7.7,.4,.5 -.8,7.7,.4,.5 0,7.7,.4,.5 .8,7.7,.4,.5 1.6,7.7,.4,.5 2.4,7.7,.4,.5 3.2,7.7,.4,.5 4,7.7,.4,.5 6.025,6.675,2.85,2.55 7.2,4.8,.5,.4 7.2,4,.5,.4 7.2,3.2,.5,.4 7.2,2.4,.5,.4 7.2,1.6,.5,.4 7.2,.8,.5,.4 7.2,0,.5,.4 7.2,-.8,.5,.4 7.2,-1.6,.5,.4 7.2,-2.4,.5,.4 7.2,-3.2,.5,.4 7.2,-4,.5,.4 7.2,-4.8,.5,.4 6.025,-6.675,2.85,2.55 4,-7.7,.4,.5 3.2,-7.7,.4,.5 2.4,-7.7,.4,.5 1.6,-7.7,.4,.5 .8,-7.7,.4,.5 0,-7.7,.4,.5 -.8,-7.7,.4,.5 -1.6,-7.7,.4,.5 -2.4,-7.7,.4,.5 -3.2,-7.7,.4,.5 -4,-7.7,.4,.5 1.31,-5.1,1.24,4.27 3.6,-5.45,1.1,3.3 5.6,-3.7,2,2.6 5.5,0,2.2,3.2 2.9,0,2.2,3.2 .3,0,2.2,3.2 -2.3,0,2.2,3.2'),
 'SIL0014B':({'tpsm82810': 34},'',
  '-1,-1.675,1.4,1 -1.325,-.65,.75,.25 -1.325,0,.75,.25 -1.325,.65,.75,.25 -1,1.675,1.4,1 1,1.675,1.4,1 1.325,.65,.75,.25 1.325,0,.75,.25 1.325,-.65,.75,.25 1,-1.675,1.4,1 -.45,-.575,.3,.8 -.45,.575,.3,.8 .45,.575,.3,.8 .45,-.575,.3,.8'),
 'SIE0014A':({'tpsm82816': 32},'',
  '-1,-1.675,1.4,1 -1.325,-.65,.75,.25 -1.325,0,.75,.25 -1.325,.65,.75,.25 -1,1.675,1.4,1 1,1.675,1.4,1 1.325,.65,.75,.25 1.325,0,.75,.25 1.325,-.65,.75,.25 1,-1.675,1.4,1 -.45,-.575,.3,.8 -.45,.575,.3,.8 .45,.575,.3,.8 .45,-.575,.3,.8'),
 'MOL0024A':({'tpsm84824': 32, 'tpsm84424': 32},'',
  '-3.3,-3.05,1.2,1.7 -3.3,-1.625,1.2,.35 -3.3,-.975,1.2,.35 -3.3,-.325,1.2,.35 -3.3,.325,1.2,.35 -3.3,.975,1.2,.35 -3.3,1.625,1.2,.35 -3.3,3.05,1.2,1.7 -2.075,3.3,.35,1.2 -1.425,3.3,.35,1.2 -.15,2.15,1.3,3.5 1.6,2.15,1.3,3.5 3.3,3.05,1.2,1.7 3.3,1.625,1.2,.35 3.3,.975,1.2,.35 3.3,.325,1.2,.35 3.3,-.325,1.2,.35 3.3,-.975,1.2,.35 3.3,-1.625,1.2,.35 3.3,-3.05,1.2,1.7 1.6,-2.15,1.3,3.5 -.15,-2.15,1.3,3.5 -1.425,-3.3,.35,1.2 -2.075,-3.3,.35,1.2')}
for _drawing,(_sheets,_which,_text) in LANDS.items():
    for _slug,_page in _sheets.items():
        for _p in F[_slug]['parts'].values():
            if _drawing in _p.get('pkgname',''):
                _p.update(lands=[[str(i+1),*map(float,b.split(','))] for i,b in enumerate(_text.split())],landsloc=f'p. {_page} {_drawing} land pattern{_which}')
for _p in F['tps55289']['parts'].values():                                      # the middle bar is 0.33 mm wide over 2.35 mm of its length
    _p['lands'].append(['9',0,0,.33,2.35])
# What the lands of a drawing are: copper, or openings of the solder mask under whose edge the copper runs on by at least the margin.
# {drawing: (all lands or {mask-defined lands}, margin, note)}
_KEEP = 'package.lands_mm: the drawing prints '
LANDS_ARE = {'SIL0008C':('mask_opening',.05,''),'SIL0008D':('mask_opening',.05,''),'MOP0024A':('mask_opening',.05,''),'SIT0015A':('mask_opening',.05,''),
 'SIL0010C':('mask_opening',.05,_KEEP+'a copper keep-out between the lands of the pins and the pad, as an outline without a size of its own'),
 'SIS0011A':('mask_opening',.05,'package.lands_mm: the drawing is titled solder mask defined, and its details also show the other form, copper of this size in an opening 0.07 mm larger all round'),
 'RNN0018A':('mask_opening',.05,'package.lands_mm: the drawing is titled solder mask defined, and its details prefer the other form, copper of this size in an opening at most 0.05 mm larger all round'),
 'MOL0024A':('mask_opening',.05,_KEEP+'a copper keep-out of 1.8 x 5.3 mm between lands 1 to 8 and lands 11 and 22'),
 'MOL0059A':('mask_opening',.07,_KEEP+'four copper keep-outs of 0.5 x 0.85 mm with centres at (-3.575, -6.4), (-1.125, -6.4), (-3.575, -4.9) and (-0.1, -4.775) mm in the axes of lands_mm'),
 'VCA0013A':({'1','2','6','8','12','13'},.05,''),'SIL0014B':({'1','5','6','10','11','12','13','14'},.05,''),'SIE0014A':({'1','5','6','10','11','12','13','14'},.05,''),
 'RKG0041A':({'37'},.05,''),
 'PWP0016A':('copper',None,'package.lands_mm: land 17 is the copper of the pad, 3.4 x 5.0 mm; the mask opens 3.3 x 3.3 mm of it, and the sheet lets the copper vary with the creepage distance')}
LANDS_ARE_IN = {'lm20133'}                                                     # of the sheets with PWP0016A
for _slug,_page in (('lm21215',40),('lm21212-1',37)):                             # the pad reaches 2.645 mm from the middle towards pins 10 and 11, 1.905 mm the other way
    for _p in F[_slug]['parts'].values():
        _p.update(lands=dual(20,5.94,.65,1.78,.42)+[['21',0,.37,3.32,4.55]],landsloc=f'p. {_page} PWP0020AA land pattern, turned to pin 1 upper left')
F['lmr24220']['parts']['LMR24220TL/NOPB'].update(landsloc='p. 26 YPA0028 land pattern, turned to ball A1 upper left; the lands are 0.250 to 0.275 mm round, the middle is recorded',
 lands=[[f'{r}{c+1}',round((c-1.5)*.5,3),round(-1.464+.5*i,3),.2625,.2625] for i,r in enumerate('ABCDEFG') for c in range(4)])


_JUNCTION = 'front page, operating junction temperature range|text'
OPERATING = {'lm5012':'6|-40//150|1|recommended operating conditions','lm5013':'6|-40//150|1|recommended operating conditions',
 'lm5163':'4|-40//150|1|recommended operating junction temperature range, table heading|text','lm5168':f'1|-40//150|1|{_JUNCTION}','lm60440':f'1|-40//150|1|{_JUNCTION}',
 'lm63635-q1':'6|-40//150|1|recommended junction temperature range, table heading|text','lm73605':'6|-40//125|1|recommended operating junction temperature range, table heading|text',
 'lm76003':'6|-40//125|1|recommended operating junction temperature range, table heading|text','lmr36520':'5|-40//125|1|recommended operating junction temperature range, table heading|text',
 'lmzm33606':f'1|-40//125|1|{_JUNCTION}','tps65262':'5|-40//125|1|recommended operating conditions','tps65263':'6|-40//125|1|recommended operating conditions',
 'tpsm82810':'5|-40//125|1|recommended operating conditions','tpsm82864a':'5|-40//125|1|recommended operating conditions','tpsm53603':f'1|-40//125|1|{_JUNCTION}',
 'tpsm53604':f'1|-40//125|1|{_JUNCTION}','tpsm84424':'1|-40//150|1|front page, operating junction temperature range; the recommended conditions give only the ambient range, -40 to 105 C, and 150 C is also the absolute maximum|text','tpsm84824':'1|-40//150|1|front page, operating junction temperature range; the recommended conditions give only the ambient range, -40 to 105 C, and 150 C is also the absolute maximum|text','tps54319':f'1|-40//150|1|{_JUNCTION}',
 'tps562209':'4|-40//150|1|recommended operating conditions, table heading|text'}
NAMES = dict(theta_jc_bot_K_W='theta_jc_K_W',theta_jc_bottom_K_W='theta_jc_K_W',ta_max_C='ambient_max_C',current_limit_neg_A='current_limit_negative_A',duty_max_ratio='duty_max_pct',duty_min_ratio='duty_min_pct',
 soft_start_current_uA='soft_start_uA',error_amp_gm_uS='ea_gm_uS',gm_uS='ea_gm_uS',error_amp_gbw_MHz='ea_gbw_MHz',clock_sync_kHz='sync_range_kHz',limit_current_uA='limit_set_current_uA',
 drv_dead_time_ns='dead_time_ns',drv_high_pull_up_ohm='gate_high_pullup_ohm',drv_high_pull_down_ohm='gate_high_pulldown_ohm',drv_low_pull_up_ohm='gate_low_pullup_ohm',
 drv_low_pull_down_ohm='gate_low_pulldown_ohm',drv_pull_up_ohm='gate_pullup_ohm',drv_pull_down_ohm='gate_pulldown_ohm',drv_high_source_A='gate_high_source_A',drv_high_sink_A='gate_high_sink_A',
 drv_low_source_A='gate_low_source_A',drv_low_sink_A='gate_low_sink_A',rds_high_mohm='switch_high_side_mohm',rds_low_mohm='switch_low_side_mohm')
# What the exposed pad joins, as the sheet words it outside its pin table; the others name no net.
JOINS = {'lm25010':'ground plane','lm5010a':'ground plane','lm34910':'ground plane','lm25011':'GND','lm25017':'RTN','lm25019':'RTN','lm5018':'RTN','lm5019':'RTN','lm25119':'AGND and PGND','lm25575':'GND','lm5575':'GND',
 'lm25576':'GND','lm5576':'GND','lm27403':'GND','lm5008a':'ground plane','lm5009a':'ground plane','lm5012':'GND','lm5013':'GND','lm5163':'GND','lm5168':'GND','lm5140-q1':'AGND and PGND','lm5156':'GND','lm5161':'AGND',
 'lm5170':'ground plane','lm5177':'AGND','lm5190':'AGND and PGND','tps53313':'PGND','tps54350':'PGND and AGND','tps60110':'PGND','tps61090':'PGND','tps61093':'ground plane','tps61161':'analog ground plane',
 'tps61165':'analog ground plane','tps61240':'ground plane','tps61291':'GND','tps62870':'GND','tps65262':'ground plane','tps65281':'ground plane'}
NOT_JOINED_INSIDE = {'lm25119','lm5012','lm5013','lm5163','lm5168','lm5170','lm5009a','lm5008a','tps61291','tps65262','tps65281'}


# The board of the thermal figures as the table heads its column or row, where the shared code finds no board in the sheet.
_BOARDS = {'JEDEC board, by the heading of the table':"""bq24800 bq25170 bq25171-q1 bq25172 bq25173 bq25300 bq25302 bq25303j bq25306 bq25611d bq25616 bq25618 bq25720 bq25730 bq25756 bq25886 bq25887
  tlv62595 tps51386 tps543620 tps546d24a tps548a28 tps62825 tps62870 tpsm82864a""",
 'JEDEC 51-7 board, by the heading of the table':'tps62866 tpsm82822','JEDEC 51-5 board, by the heading of the table':'tps82085 tps82140 tps82150','JEDEC 51-5 board with thermal vias, by the heading of the table':'tpsm82480',
 'standard board, by the words of the table; the board is not described':'tps55288 tps55289 tps61033 tps61288 tps61299 tps54160a tps54260 tps54340 tps54540',
 'soldered to a 3 inch x 3 inch board with 2 oz copper on 4 layers, still air':'lm27341 lm2738 lm2831 lmr14010a lmr14203'}
BOARD = {s:words for words,sheets in _BOARDS.items() for s in sheets.split()}
TYPES = {**{k:'output overcurrent' for k in ('bq25170','bq25172','bq25173','tps51100','tps51200','tps51206')},**{k:'valley (low side)' for k in ('tps54394','tps56528','tps56628')},'tps54386':'peak (high-side switch)'}


# Where a sheet disagrees with itself: the key the reader meets first, and both statements. The record writes them as `ambiguities`.
DISAGREE = {
 'lm20242':'clock_kHz: the table has 750 kHz at 49.9 kohm (p. 4), equation 8 gives 53.3 kohm for it (p. 16); they disagree by 7 %',
 'lm2727':'clock_kHz: the table has 300 kHz at 88.7 kohm, equation 3 gives 85.3 kohm for it (p. 10); they disagree by 4 %',
 'tpsm846c23':'clock_kHz: the table has 300 kHz at 68.1 kohm (p. 9), equation 3 gives 65.8 kohm for it at 12 V (p. 22); they disagree by 3 %',
 'lm2743':'limit_set_current_uA: the text above equation 9 asks for the least value, 25 uA, and the equation prints 40 uA (p. 16); they contradict each other, and current_limit_setting follows the text',
 **{k:'on_time_min_ns: equation 1 gives the frequency with K = 9e-11 (p. 10), equation 3 the on-time with 1e-10 (p. 11); they disagree by 11 %' for k in ('lm25017','lm25019','lm5018','lm5019')},
 'lm3150':'clock_setting: for 3.3 V, 500 kHz equations 1 and 2 give 66 kohm (p. 9), the design procedure 56.2 kohm (p. 16, eq. 26 to 31); they disagree by 17 %',
 'tps54260':'enable_uvlo_divider: the table (p. 5) and the text (p. 14) have 2.9 and 0.9 uA, figures 27 and 28 print 3.35 and 1.18 uA (p. 15); they disagree, and the example of the sheet, 124 and 30.1 kohm for 6.0 and 5.5 V (p. 35), fits neither pair',
 'lm5170':'clock_10k_kHz: the table has 375 kHz typ at 10 kohm (p. 9), equation 17 gives 400 kHz (p. 27); they disagree by 6 %',
 'tps65251':'clock_range_kHz: for 800 kHz the text asks for 230 kohm, equation 1 above it gives 223.5 kohm (p. 12); they disagree by 3 %',
 'tps65270':'clock_range_kHz: for 800 kHz the text asks for 300 kohm, equation 1 gives 309 kohm (p. 10); they disagree by 3 %',
 'tps65281':'clock_kHz: with ROSC at ground the table has 270 kHz (p. 8), the text 300 kHz; they disagree',
 'tps54327':'clock_kHz: the front page and p. 8 have 700 kHz, section 7.4.1 has 650 kHz; they disagree',
 'tlv61046a':'clock_kHz: the table has 1050 kHz typ (p. 5), the front page and the text 1.0 MHz; they disagree by 5 %',
 'tpsm84209':'reference_V: the table has 0.596 V typ (p. 5), the equation of the output voltage calculates with 0.6 V; they disagree by 0.7 %',
 'lm2673':'current_limit_A: the table has 6.3 A typ at 5.6 kohm, the equation in its note gives 6.63 A (p. 6); they disagree by 5 %',
 'lm2653':'tj_abs_max_C: the absolute maximum ratings print a junction range of -40 to 125 C and, below, a maximum junction temperature of 150 C (p. 2); they contradict each other',
 'tps65135':'theta_ja_K_W: the junction-to-board (4.3), characterisation (16.9) and bottom (16.8 K/W) rows of the thermal table contradict each other; only junction to ambient and to case top are recorded'}


def one_meaning(rec,pdf):
    """Names and places of the facts by the rules the batches share: pad resistance, junction limits, short-circuit current, exposed pad."""
    params,gaps,notes = rec['params'],rec.setdefault('gaps',[]),rec.setdefault('notes',[])
    place = lambda k,page:f'p. {page} '+('Absolute Maximum Ratings' if 'abs_max' in k else 'Specifications')
    if x := params.get('theta_jc_K_W'):                                            # the rows say `bot` or `bottom` where the sheet does
        x['cond'] = '; '.join(filter(None,[x['cond'],'junction to case, face not stated']))
    for old,new in NAMES.items():
        if old in params:
            if new in params:
                raise ValueError(f'{old} and {new}')
            x = params[old]
            if old.endswith('_ratio') and new.endswith('_pct'):
                x.update({k:round(100*x[k],6) for k in ('min','typ','max') if k in x})
            rec['params'] = params = {new if k==old else k:v for k,v in params.items()}
            put = lambda s:re.sub(rf'\b{old}\b',new,s) if isinstance(s,str) else s
            for d in (*params.values(),*rec['equations'].values(),*gaps):
                d.update({k:put(v) for k,v in d.items()})
            notes[:] = map(put,notes)
    if pdf.stem in BOARD:
        for k,x in params.items():
            if k.startswith(('theta_j','psi')) and 'evm' not in k:
                x['cond'] = re.sub(r'board not stated (in the sheet|beside the value)|JEDEC board$',BOARD[pdf.stem],x['cond'])
    if 'current_limit_A' in params and pdf.stem in TYPES:
        params['current_limit_A'].setdefault('type',TYPES[pdf.stem])
    x = params.get('en_threshold_V')
    if x and re.search('rising',x['cond']) and 'falling' not in x['cond'] and 'en_rising_V' not in params and re.match('EN|VEN|UVLO/EN',x['cond']):
        rec['params'] = params = {'en_rising_V' if k=='en_threshold_V' else k:v for k,v in params.items()}
    x = params.get('tj_max_C')
    if x and re.search('absolute maximum|TJmax',x['cond']) and not re.match('recommended',x['cond']):
        page = re.match(r'p\. (\d+)',x['loc'])[1]
        x['cond'] = re.sub(r'(absolute maximum)( ratings)?( table)?(; no recommended value (is )?printed)?',r'\1',x['cond'])
        x['loc'] = place('tj_abs_max_C',page)
        x.pop('method',None)
        if 'tj_abs_max_C' in params:
            raise ValueError('two absolute junction limits')
        rec['params'] = params = {'tj_abs_max_C' if k=='tj_max_C' else k:v for k,v in params.items()}
        if pdf.stem in OPERATING:
            params.update(base.sheet(pdf,'tj_max_C|'+OPERATING[pdf.stem]))
        else:
            gaps.append(dict(key='tj_max_C',reason='only the absolute maximum is printed, see tj_abs_max_C'))
    x = params.get('current_limit_A')
    if x and re.search(r'short-circuit output current|shorted to ground|into output below|output below 165 mV',x['cond']):
        rec['params'] = params = {'current_short_A' if k=='current_limit_A' else k:v for k,v in params.items()}
        x.pop('type',None)
        gaps.append(dict(key='current_limit_A',reason='only the current into a shorted output is printed, see current_short_A'))
    pins = rec['package'].get('pins',{})
    for k,v in pins.items():
        if re.match(r'EP \(|net not named|connect to the ground plane|not connected \(',v):
            net = JOINS.get(pdf.stem)
            pins[k] = f'{net} (exposed pad)' if net else 'exposed pad'
            if not net:
                notes.append('The sheet names no net for the exposed pad.')
            elif pdf.stem in NOT_JOINED_INSIDE:
                notes.append(f'The exposed pad has no connection inside the part; the sheet tells the board to join it to {net}.')
            break
    return rec


# Soft start and undervoltage lockout by parts at a pin. The formulas were read on the rendered pages.
def _ramp(v,i,loc,k=1,more=''):
    """t = k*C*v/i: the current i (uA) charges the capacitor by v volts; the checks take 10 nF."""
    return dict(expr=f't_SS = C_SS*{v:g} V/{i:g} uA'.replace(' V/',f' V*{k:g}/' if k!=1 else ' V/')+', C_SS from the soft-start pin to ground'+more,src='ds',loc=loc,check=f'10 nF: {k*10*v/i:.3g} ms (computed)',method='text')
_1090 = '; the sheet counts from 10 to 90 %'
def _boost_ramp(v,i,loc,more=''):
    return dict(expr=f't_SS = C_SS*{v:g} V/{i:g} uA*(1 - V_IN/V_OUT), C_SS from SS to ground'+more,src='ds',loc=loc,check=f'10 nF, V_IN 3 V, V_OUT 5 V: {10*v/i*.4:.3g} ms (computed)',method='text')
def _simple_ramp(i,vd,loc):
    return dict(expr=f'C_SS = {i:g} uA*t_SS/(0.63 V + 2.6 V*(V_OUT + V_D)/V_IN), V_D the drop of the diode, {vd:g} V',src='ds',loc=loc,check=f'10 ms, V_IN 24 V, V_OUT 5 V: {i*10/(.63+2.6*(5+vd)/24):.1f} nF (computed)',method='text')
def _internal(loc): return dict(expr='t_SS (ms) = 1024/f_SW (kHz) from 10 to 90 %, by an internal counter; no setting pin',src='ds',loc=loc,check='400 kHz: 2.56 ms (computed)',method='text')
def _cpt(expr,loc,check): return dict(expr=expr,src='ds',loc=loc,check=check,method='text')
SOFT_START = {
 **{k:_ramp(1.25,2.5,f'p. {p}') for k,p in {'tlv62130':'16 eq. 10','tlv62150':'16 eq. 10','tps82150':'12 eq. 7','tps82140':'12 eq. 7','lmz21700':'11 eq. 1'}.items()},
 'lmz21701':_ramp(1.25,2.9,'p. 11 eq. 1'),'tps62136':_ramp(.7,2.5,'p. 15 eq. 12'),'tps62135':_ramp(.7,2.5,'p. 15 eq. 12'),'tps62184':_ramp(1.25,5,'p. 16 eq. 14'),'tps62180':_ramp(1.25,5,'p. 18 eq. 14'),
 'tps62097':_ramp(.8,7.5,'p. 10 eq. 3'),'tlv62090':_ramp(1.25,7.5,'p. 10 eq. 1'),'tps62095':_ramp(1.25,7.5,'p. 8 eq. 3'),'tps62903':_ramp(.6,2.5,'p. 20 eq. 14'),
 'tps65261':_ramp(.6,5,'p. 16 eq. 8',more='; each converter has its own pin'),'tps65263':_ramp(.6,5,'p. 18 eq. 4',more='; each converter has its own pin'),'tps65262':_ramp(.6,5,'p. 16 eq. 4',more='; buck 1 only, bucks 2 and 3 take a fixed 1 ms'),
 'tps65251':_ramp(.8,5,'p. 20 eq. 24'),'tps65281':_ramp(.8,4.7,'p. 20 eq. 6'),'tps65270':_ramp(.8,5,'p. 10 eq. 2'),
 'tps54260':_ramp(.8,2,'p. 16 eq. 6',.8,_1090),'tps54160a':_ramp(.8,2,'p. 18 eq. 6',.8,_1090),'tps54060a':_ramp(.8,2,'p. 16 eq. 6',.8,_1090),
 'tps54320':_ramp(.8,2.3,'p. 14 eq. 4',more=_1090),'tps54622':_ramp(.6,2.3,'p. 15 eq. 4',more=_1090),'tps54821':_ramp(.6,2.3,'p. 15 eq. 5',more=_1090),
 'tps54226':_ramp(.765,2,'p. 7 eq. 2'),'tps54228':_ramp(.765,2,'p. 9 eq. 2',1.1),'tps54327':_ramp(.765,2,'p. 8 eq. 1',1.1),'tps54427':_ramp(.765,6,'p. 9 eq. 1',1.1),'tps54627':_ramp(.765,6,'p. 9 eq. 1',1.1),'tps54329':_ramp(.765,6,'p. 7 eq. 1',1.1),
 'tps54478':_cpt('C_SS (nF) = 3*t_SS (ms), from SS/TR to ground','p. 14 eq. 4','5 ms: 15 nF (computed)'),'tps54418':_ramp(.8,1.8,'p. 14 eq. 4'),'tps54319':_ramp(.827,2.2,'p. 12 eq. 4'),
 'tps54540':_internal('p. 15 eq. 6'),'tps54340':_internal('p. 15 eq. 6'),
 'tps51386':_ramp(.6,5,'p. 11 eq. 2',1.4),'tps568230':_ramp(.6,5,'p. 14 eq. 2',more='; 1.3 ms at least, by the internal ramp'),'tps51396a':_ramp(.6,5,'p. 13 eq. 2',more='; 1.3 ms at least, by the internal ramp'),
 'tps56c215':_ramp(.6,6,'p. 18 eq. 3'),'tps568215':_ramp(.6,6,'p. 16 eq. 3'),'tps56121':_ramp(.6,10,'p. 12 eq. 1'),'tps40345':_ramp(.6,10,'p. 10 eq. 1'),'tps548a28':_ramp(.6,36,'p. 16 eq. 2',more='; 1.5 ms typ at least, by the internal ramp'),
 'tps40055':_ramp(.7,2.35,'p. 11 eq. 6'),'tps40077':_ramp(.7,12,'p. 18 eq. 12'),'tps40170':_cpt('C_SS (nF) = t_SS (ms)/0.09, from SS to ground','p. 19 eq. 10','4 ms: 44 nF, as on p. 34'),
 'tps51363':_cpt('t_SS = C_SLEW*V_OUT/10 uA, C_SLEW from SLEW to ground','p. 17 eq. 4','10 nF, V_OUT 1.2 V: 1.2 ms (computed)'),
 'tps61093':_ramp(.5,5,'p. 11 eq. 2'),'tps61230':_boost_ramp(1,5,'p. 9 eq. 1'),
 **{k:_boost_ramp(1,10,p,'; without the bracket as SEPIC') for k,p in {'lm5158':'p. 17 eq. 3 and 4','lm5156':'p. 17 eq. 3 and 4'}.items()},
 'tpsm82816':_ramp(.6,10,'p. 16 eq. 8'),'tpsm82480':_ramp(.6,5.25,'p. 15 eq. 6'),'tpsm265r1':_cpt('C_SS (nF) = 8.1*t_SS (ms), from SS to ground','p. 17 eq. 4','5 ms: 40.5 nF (computed)'),
 'lmzm33606':_ramp(1,2,'p. 24 eq. 6'),'lm73605':_ramp(1,2,'p. 18 eq. 12'),'lm76003':_ramp(1,2,'p. 17 eq. 5'),'lm43603':_ramp(1,2,'p. 30 eq. 23',more='; 4.1 ms at least'),'lm46002':_ramp(1,2.2,'p. 30 eq. 23',more='; 4.1 ms at least'),
 'lmz22005':_ramp(.796,50,'p. 21 eq. 6'),'lmz14203h':_ramp(.8,8,'p. 17 eq. 4'),'lmz14203':_ramp(.8,8,'p. 14 eq. 4'),'lmz12003':_ramp(.8,8,'p. 13 eq. 4'),'lmr24220':_ramp(.8,8,'p. 12 eq. 7'),
 'lmr14050':_ramp(.75,3,'p. 20 eq. 15'),'lmr14020':_ramp(.75,3,'p. 20 eq. 15'),
 **{k:_ramp(1.225,10,f'p. {p}') for k,p in {'lm5576':'21 eq. 14','lm5575':'20 eq. 11','lm5574':'20 eq. 12','lm25576':'21 eq. 10','lm25575':'18 eq. 10','lm25574':'21 eq. 10','lm5005':'21 eq. 14'}.items()},
 'lm5177':_ramp(1,10,'p. 27 eq. 14'),'lm5118':_ramp(1.23,10,'p. 31 eq. 35'),'lm25118':_ramp(1.23,10,'p. 30 eq. 42'),'lm5117':_ramp(.8,10,'p. 17 eq. 8'),'lm25117':_ramp(.8,10,'p. 17 eq. 8'),
 'lm5088':_ramp(1.205,11,'p. 26 eq. 19'),'lm25088':_ramp(1.205,11,'p. 24 eq. 19'),'lm25116':_ramp(1.215,10,'p. 26 eq. 23'),'lm25145':_ramp(.8,10,'p. 21 eq. 4'),'lm34936':_ramp(.8,5,'p. 16 eq. 3'),
 'lm5176':_ramp(.8,5,'p. 16 eq. 3'),'lm5143':_cpt('C_SS (nF) = 35*t_SS (ms), from SS to ground','p. 23 eq. 4','2 ms: 70 nF (computed; the examples take 68 nF)'),'lm5161':_ramp(2,10,'p. 20 eq. 16'),
 **{k:_ramp(.8,10,'p. 26 eq. 31',more='; each channel has its own pin') for k in ('lm25119','lm5119')},'lm25010':_ramp(2.5,11.5,'p. 16 eq. 23'),'lm5010a':_ramp(2.5,11.5,'p. 18 eq. 22'),
 'lm34910':_ramp(2.5,11.5,'p. 11 eq. 16'),'lm25011':_ramp(2.51,10,'p. 19 eq. 21'),'lm3224':_ramp(1.24,11,'p. 11 eq. 3'),'lm3102':_ramp(.8,8,'p. 18 eq. 11'),'lm3100':_ramp(.8,8,'p. 15 eq. 13'),'lm3150':_ramp(.6,7.7,'p. 12 eq. 11'),
 'lm2854':_ramp(.8,2,'p. 13 eq. 4'),'lm26400y':_ramp(.6,16,'p. 13 eq. 4'),'lm27403':_ramp(.6,3,'p. 23 eq. 9',more='; 1.28 ms at least, by the internal ramp'),
 **{k:_cpt('C_SS (uF) = t_SS (ms)/60, from SS/TRACK to ground',f'p. {p}, soft start','6 ms: 0.1 uF (computed)') for k,p in {'lm2743':10,'lm2745':9,'lm2747':10}.items()},
 'lm2727':_cpt('C_SS = t_SS/2.5e5 (F, s), from SS to ground','p. 10 eq. 1','3 ms: 12 nF, as printed'),
 **{k:_cpt('t_SS = 26e3*C_SS (s, F), C_SS from SS to ground, about; 500 us without it',p,'100 nF: 2.6 ms (computed)') for k,p in {'lm22672':'p. 10 eq. 3','lm22680':'p. 9 eq. 3'}.items()},
 'lm2673':_simple_ramp(3.7,.5,'p. 13 eq. 1'),'lm2672':_simple_ramp(4.5,.4,'p. 18 eq. 1'),'lm2671':_simple_ramp(4.5,.4,'p. 19 eq. 1'),
 **{k:_cpt('t_SS = C_SS*0.6 V/2 uA + C_SS*(2 V - 0.6 V)/10 uA, C_SS from SD(SS) to ground',p,'10 nF: 4.4 ms (computed)') for k,p in {'lm2653':'p. 10 eq. 5','lm2651':'p. 14 eq. 5'}.items()},
 'lm20343':_ramp(.8,4.5,'p. 16 eq. 9'),'lm20333':_ramp(.8,4.5,'p. 17 eq. 8'),
 **{k:_ramp(.8,5,f'p. {p}') for k,p in {'lm20242':'18 eq. 12','lm20146':'19 eq. 12','lm20143':'21 eq. 11','lm20136':'20 eq. 11','lm20133':'18 eq. 11'}.items()},
 'lm21215':_ramp(.6,1.9,'p. 17 eq. 4, with the current of the table on p. 5'),'lm21212-1':_ramp(.6,1.9,'p. 18 eq. 4, with the current of the table on p. 5')}


def _uv(expr,loc,check): return dict(expr=expr,src='ds',loc=loc,check=check,method='text')
def _two_level(rise,fall,ip,ih,loc,on=8,off=7,second=None):
    """The enable pin sources ip (uA) and ih more above the threshold; second: the whole current above it where the sheet prints that."""
    r1 = (on*fall/rise-off)/(ip*(1-fall/rise)+ih)*1e3
    top = second or round(ip+ih,3)
    r2 = r1*fall/(off-fall+r1*top/1e3)
    return _uv(f'R1 = (V_START*{fall:g}/{rise:g} - V_STOP)/({ip:g} uA*(1 - {fall:g}/{rise:g}) + {ih:g} uA), R2 = R1*{fall:g} V/(V_STOP - {fall:g} V + R1*{top:g} uA), R1 from the input to EN, R2 from EN to ground',
               loc,f'on at {on:g} V, off at {off:g} V: {r1:.4g} and {r2:.3g} kohm (computed)')
def _one_level(ven,i1,ih,loc,on=8,off=7,names=('R1','R2'),pin='EN'):
    r1 = (on-off)/ih*1e3
    return _uv(f'{names[0]} = (V_START - V_STOP)/{ih:g} uA, {names[1]} = {ven:g} V/((V_START - {ven:g} V)/{names[0]} + {i1:g} uA), {names[0]} from the input to {pin}, {names[1]} from {pin} to ground',
               loc,f'on at {on:g} V, off at {off:g} V: {r1:.4g} and {ven/((on-ven)/r1+i1/1e3):.3g} kohm (computed)')
def _ratio(ven,loc,off='',on=6,rb=100,check=None):
    return _uv(f'R_ENT = R_ENB*(V_ON/{ven:g} V - 1), R_ENT from the input to EN, R_ENB from EN to ground'+(f'; V_OFF = {off}' if off else ''),loc,check or f'on at {on:g} V with R_ENB {rb:g} kohm: {rb*(on/ven-1):.4g} kohm (computed)')
_hys20 = lambda loc:_uv('R_UV2 = V_HYS/20 uA from the input to UVLO, R_UV1 = 1.25 V*R_UV2/(V_START - 1.25 V) from UVLO to ground',loc,f'on at 14 V with 2 V of hysteresis: 100 and {1.25*100/12.75:.2g} kohm (computed)')
UVLO_DIVIDER = {
 'tps54821':_two_level(1.21,1.17,1.15,3.3,'p. 13 eq. 2 and 3'),'tps54335a':_two_level(1.21,1.17,1.15,3.3,'p. 13 eq. 2 and 3'),'tps54622':_two_level(1.21,1.17,1.15,3.4,'p. 15 eq. 2 and 3'),
 'tps54478':_two_level(1.30,1.21,.64,2.76,'p. 14 eq. 2 and 3',3.2,2.8),'tps65261':_two_level(1.2,1.15,3.6,3,'p. 15 eq. 6 and 7'),'tps65262':_two_level(1.2,1.15,3.6,3,'p. 15 eq. 2 and 3'),
 'tps65263':_two_level(1.2,1.15,3.8,3,'p. 17 eq. 2 and 3'),'tps56c215':_two_level(1.225,1.104,1.91,2.287,'p. 19 eq. 4 and 5',second=4.197),'tps568215':_two_level(1.225,1.104,1.91,2.287,'p. 16 eq. 4 and 5',second=4.197),
 'tps54418':_uv('R1 = (0.944*V_START - V_STOP)/2.59 uA, R2 = 1.18 V*R1/(V_STOP - 1.18 V + R1*3.2 uA), R1 from the input to EN, R2 from EN to ground','p. 14 eq. 2 and 3',f'on at 3.2 V, off at 2.8 V: {(.944*3.2-2.8)/2.59e-3:.3g} and {1.18*(r:=(.944*3.2-2.8)/2.59e-3)/(1.62+r*3.2e-3):.3g} kohm (computed)'),
 'tps54319':_uv('R1 = (0.944*V_START - V_STOP)/3.47 uA, R2 = 1.18 V*R1/(V_STOP - 1.18 V + R1*4.6 uA), R1 from the input to EN, R2 from EN to ground','p. 12 eq. 2 and 3',f'on at 3.2 V, off at 2.8 V: {(.944*3.2-2.8)/3.47e-3:.3g} and {1.18*(r:=(.944*3.2-2.8)/3.47e-3)/(1.62+r*4.6e-3):.3g} kohm (computed)'),
 'tps54160a':_one_level(1.25,.9,2.9,'p. 16 eq. 2 and 3'),'tps54060a':_one_level(1.25,.9,2.9,'p. 14 eq. 2 and 3'),'tps54260':_one_level(1.25,.9,2.9,'p. 15 eq. 2 and 3, with the currents of p. 5 and p. 14'),
 **{k:_one_level(1.2,1.2,3.4,'p. 15 eq. 4 and 5, with the currents of p. 6',names=('R_UVLO1','R_UVLO2')) for k in ('tps54540','tps54340')},
 'lmz35003':_one_level(1.25,.9,2.9,'p. 15 eq. 2 and 3',names=('R_UVLO1','R_UVLO2'),pin='INH/UVLO'),
 'lmz34002':_uv('R_UVLO1 = 0.5 V/2.9 uA = 172 kohm, R_UVLO2 = 1.25 V/((V_ON - 1.25 V)/R_UVLO1 + 0.9 uA), from the input to INH/UVLO and from INH/UVLO to ground','p. 18 eq. 2 and 3',f'on at 8 V: {1.25/(6.75/(.5/2.9e-3)+.9e-3):.3g} kohm (computed)'),
 'tps40170':_uv('R1 = (V_ON - V_OFF)/5 uA from the input to UVLO, R2 = R1*0.9 V/(V_ON - 0.9 V) from UVLO to ground','p. 13 eq. 1 and 2',f'on at 8 V, off at 7 V: 200 and {200*.9/7.1:.3g} kohm (computed)'),
 'lm27403':_uv('R_UV1 = (V_ON*0.985/1.15 - V_OFF)/(10.5 uA - 1.8 uA*0.985/1.15) from the input to UVLO/EN, R_UV2 = R_UV1*1.15 V/(V_ON - 1.15 V + R_UV1*1.8 uA) from UVLO/EN to ground','p. 18 eq. 1 and 2, with the typical values of p. 7',
   f'on at 8 V, off at 6.5 V: {(r:=(8*.985/1.15-6.5)/(10.5-1.8*.985/1.15)*1e3):.3g} and {r*1.15/(6.85+r*1.8e-3):.3g} kohm (computed)'),
 'lm5117':_hys20('p. 15 eq. 1'),'lm25117':_hys20('p. 15 eq. 1 and 2'),
 'lm5006':_uv('R_UV2 = (V_UVH - V_UVL)/5 uA from the input to UV, R_UV1 = 2.5 V*R_UV2/(V_UVL - 2.5 V) from UV to ground','p. 17 eq. 13 and 14','15 and 14 V: 200 and 43.5 kohm, as printed'),
 'lm5005':_uv('R_UV1 = (V_IN(off)*1.225/1.125 - V_IN(on))/5 uA from the input to SD, R_UV2 = R_UV1*1.225 V/(V_IN(on) - 1.225 V + 5 uA*R_UV1) from SD to ground','p. 17 eq. 7 and 8',
   f'on at 8 V, off at 7.5 V: {(r:=(7.5*1.225/1.125-8)/5*1e3):.3g} and {r*1.225/(6.775+r*5e-3):.3g} kohm (computed)'),
 'lm5161':_uv('V_IN(HYS) = 20 uA*R_UV2, V_IN(rising) = 1.24 V*(1 + R_UV2/R_UV1), R_UV2 from the input to EN/UVLO, R_UV1 from EN/UVLO to ground','p. 20 eq. 17 and 18, with the threshold of p. 6',f'15 V with 1.5 V of hysteresis: 75 and {75/(15/1.24-1):.3g} kohm (computed; the sheet has 6.81)'),
 'lm5002':_uv('R1 = (V_PWR - 1.26 V)/I_DIVIDER from the input to EN, R2 = 1.26 V/(I_DIVIDER + 6 uA) from EN to ground, I_DIVIDER chosen freely','p. 14 eq. 2 and 3',f'8 V, 100 uA: 67.4 and {1.26/.106:.3g} kohm (computed)'),
 'lm5168':_uv('R_UV2 = R_UV1*1.5 V/(V_ON - 1.5 V), R_UV1 from the input to EN/UVLO, R_UV2 from EN/UVLO to ground; V_OFF = 1.4 V*(1 + R_UV1/R_UV2)','p. 14 eq. 3 and 4, with the thresholds of p. 6',f'on at 15 V with R_UV1 100 kohm: {150/13.5:.3g} kohm, off at 14 V (computed)'),
 'lm3489':_uv('V_IN(UVLO) = 1.5 V*(1 + R4/R3), R4 from the input to EN, R3 from EN to ground; hysteresis 0.13 V*(1 + R4/R3)','p. 14 eq. 7 and 8, with the threshold of p. 5','R4 300 kohm, R3 100 kohm: 6 V, 0.52 V of hysteresis (computed)'),
 'tpsm365r6':_ratio(1.263,'p. 23 eq. 5 and 6, with the thresholds of p. 8','V_ON*(1 - 0.35/1.263)'),'lm62460':_ratio(1.263,'p. 15 eq. 2, with the threshold of p. 6'),'lm62440-q1':_ratio(1.263,'p. 37 eq. 12, with the thresholds of p. 6','V_ON*(1 - 0.28)'),
 'lmr51610':_ratio(1.227,'p. 20 eq. 14',on=6,rb=200),'lm43603':_ratio(2.2,'p. 31 eq. 25 and 26','1.9 V*(1 + R_ENT/R_ENB)',5,1000,'on at 5 V with R_ENB 1 Mohm: 1.27 Mohm, off at 4.3 V, as printed'),
 'lm46002':_ratio(2.1,'p. 30 eq. 25 and 26','1.8 V*(1 + R_ENT/R_ENB)',5,1000,'on at 5 V with R_ENB 1 Mohm: 1.38 Mohm, off at 4.3 V, as printed'),
 'lm76003':_ratio(1.218,'p. 30 eq. 29 and 30','0.99 V*(1 + R_ENT/R_ENB)',5,100,f'on at 5 V with R_ENB 100 kohm: {100*(5/1.218-1):.4g} kohm (computed; the sheet has 315)'),
 'lm73605':_ratio(1.196,'p. 16 eq. 10, with the threshold of p. 6'),'lmz14203':_ratio(1.18,'p. 14 eq. 1',check='68.1 and 11.8 kohm: 8 V, as printed'),'lmz14203h':_ratio(1.18,'p. 17 eq. 1'),'lmz12003':_ratio(1.18,'p. 12 eq. 1'),
 'lmz22005':_ratio(1.279,'p. 19 eq. 1',check=f'42.2 and 12.7 kohm: {1.279*(1+42.2/12.7):.2f} V (computed; the sheet has 5.46)'),'tpsm64404':_ratio(1.25,'p. 16 eq. 1, with the threshold of p. 8'),
 'tpsm33625':_ratio(1.23,'p. 18 eq. 7 and 8, with the thresholds of p. 8','V_ON*(1 - 0.353/1.23)'),'lmr43620':_ratio(1.23,'p. 33 eq. 10 and 11, with the thresholds of p. 6','V_ON*(1 - 0.35/1.23)'),
 'lmr38020':_ratio(1.25,'p. 22 eq. 13 and 14, with the thresholds of p. 5','1.1 V*V_ON/1.25 V'),'lm63635-q1':_ratio(1.5,'p. 29 eq. 12, with the thresholds of p. 8','0.94 V*V_ON/1.5 V'),'tpsm63610':_ratio(1.263,'p. 17 eq. 6, with the threshold of p. 6')}
_hys20b = lambda note:_uv('R_UV2 = V_HYS/20 uA from the input to UVLO, V_IN(rising) = 1.225 V*(1 + R_UV2/R_UV1), R_UV1 from UVLO to ground','p. 18 eq. 18 and 19',note)
UVLO_DIVIDER |= {
 **{k:_hys20b(f'12 V with 2.5 V of hysteresis: 125 and {125/(12/1.225-1):.3g} kohm (computed; the sheet has {14.5 if k=="lm5019" else 14.53} kohm)') for k in ('lm5018','lm5019','lm25017','lm25019')},
 **{k:_uv('R_ENT = R_ENB*(V_OFF/1.6 V - 1), R_ENT from the input to EN, R_ENB (20 kohm) from EN to ground; V_ON = V_OFF*2.2/1.6','p. 9 eq. 1 and 2, with the falling threshold and the hysteresis of p. 5','off at 8 V: 80 kohm, on at 11 V (computed)')
    for k in ('lm22672','lm22674','lm22675','lm22677','lm22678','lm22680')},
 'tps54320':_two_level(1.21,1.17,1.15,2.25,'p. 13 eq. 2, p. 14 eq. 3'),'tps65265':_two_level(1.15,1.12,2.9,3.1,'p. 16 eq. 3, p. 17 eq. 4'),
 'lmr51420':_ratio(1.23,'p. 19 eq. 16 and 17','1.1 V*(1 + R_ENT/R_ENB)',6,200,'on at 6 V with R_ENB 200 kohm: 775.6 kohm, off at 5.3 V, as printed'),
 'lm2854':_ratio(1.23,'p. 15 eq. 10',check='on at 3.69 V with R_ENB 10 kohm: 20 kohm, as printed'),'lm21305':_ratio(1.2,'p. 15 eq. 2'),'tpsm63603':_ratio(1.263,'p. 19 eq. 6'),
 'lm5170':_uv('V_ON = 2.5 V*(1 + R_UVLO1/R_UVLO2), V_HYS = 25 uA*R_UVLO1, R_UVLO1 from the rail to UVLO, R_UVLO2 from UVLO to ground','p. 38 eq. 21 and 22','on at 10 V with 2 V of hysteresis: 80 and 26.7 kohm (computed)'),
 'lm25145':_uv('R_UV1 = (V_IN(on) - V_IN(off))/10 uA from the input to EN/UVLO, R_UV2 = R_UV1*1.2 V/(V_IN(on) - 1.2 V) from EN/UVLO to ground','p. 18 eq. 1 and 2, with the current of p. 8',f'on at 8 V, off at 7 V: 100 and {120/6.8:.3g} kohm (computed)'),
 'tpsm265r1':_uv('V_IN(on) = 1.212 V*(1 + R_UV1/R_UV2), V_IN(off) = 1.144 V*(1 + R_UV1/(R_UV2 + R_HYS)), R_UV1 from the input to EN, R_UV2 from EN to HYS, R_HYS from HYS to ground','p. 19 eq. 6 and 7','100 and 21 kohm, R_HYS 0: 7 V, as printed'),
 'lm5166':_uv('V_IN(on) = 1.22 V*(1 + R_UV1/R_UV2), V_IN(off) = 1.144 V*(1 + R_UV1/(R_UV2 + R_HYS)), R_UV1 from the input to EN, R_UV2 from EN to HYS, R_HYS from HYS to ground','p. 22 eq. 16 and 17',f'100, 21 and 0 kohm: on at {1.22*(1+100/21):.3g} V, off at {1.144*(1+100/21):.3g} V (computed)')}
UVLO_PIN = {'lm5018','lm5019','lm25017','lm25019','lm5170','lm25145','lmz35003','lmz34002','tps40170','lm27403','lm5117','lm25117','lm5006','lm5161','lm5168'}             # a pin named for it; the others use the enable pin

# Formulas the sheets print and the records do not hold yet, so that their absence is not taken for `none printed`.
NOT_STORED = {
 'soft-start time':{'lm5165':'p. 18 eq. 8','lm5166':'p. 23 eq. 18','lm5121':'p. 18 eq. 11','tps62901':'p. 20 eq. 14','tps62993-q1':'p. 27 eq. 18','tpsm82913':'p. 24 eq. 7 and 8','tps54j060':'p. 12 eq. 2'},
 'undervoltage-lockout divider':{'lm5165':'p. 17, input UVLO','lm5148':'p. 17 eq. 2 and 3','lm5149':'p. 17 eq. 2 and 3','lm25148':'p. 16 eq. 1 and 2','lm25149':'p. 17 eq. 1 and 2','lm5156':'p. 14 eq. 1 and 2','lm5158':'p. 15 eq. 1 and 2',
  'lm5176':'p. 16 eq. 1 and 2','lm34936':'p. 16 eq. 1 and 2','tps55288':'p. 16 eq. 1 and 2','tps55289':'p. 16 eq. 1 and 2','tps61230':'p. 10 eq. 3','lmr51450':'p. 23 eq. 15 and 16','lmr23610':'p. 21 eq. 20 and 21',
  'tps543620':'p. 11 eq. 1 and 2','tpsm843620':'p. 12 eq. 1 and 2','lmzm23601':'p. 26 eq. 3'}}


def record(mpn,cache,_record=base.record):
    base.FAULTS.clear()
    rec = _record(mpn,cache)
    file,f = next((k,f) for k,f in F.items() if mpn in f['parts'])
    one_meaning(rec,cache/(file+'.pdf'))
    package = rec.get('package') or {}
    if 'lands_mm' in package and (drawing := next((d for d in LANDS_ARE if d in package['name']),None)) and (drawing!='PWP0016A' or file in LANDS_ARE_IN):
        kind,margin,note = LANDS_ARE[drawing]
        package['lands_are'] = kind if isinstance(kind,str) else {str(x[0]):'mask_opening' if str(x[0]) in kind else 'copper' for x in package['lands_mm']}
        if margin:
            package['mask_margin_mm'] = margin
        if note:
            rec['notes'] = [*rec.get('notes',[]),note]
    if file in SOFT_START:
        e = rec['equations']['soft_start'] = dict(SOFT_START[file])
        used,table = re.match(r't_SS = C_SS\*\S+ V(?:\*\S+)?/([\d.]+) uA(?! \+)',e['expr']),rec['params'].get('soft_start_uA',{}).get('typ')
        if used and table and abs(table/float(used[1])-1)>.02:                # the formula rounds the current, or takes another than the table
            e['expr'] += f'; the table of characteristics has {table:g} uA typ'
    if file in UVLO_DIVIDER:
        rec['equations']['uvlo_divider' if file in UVLO_PIN else 'enable_uvlo_divider'] = dict(UVLO_DIVIDER[file])
    for what,places in NOT_STORED.items():
        if file in places:
            rec['notes'] = [*rec.get('notes',[]),f'The sheet prints a formula for the {what} ({places[file]}); it is not stored in this record']
    if file in DISAGREE:
        if DISAGREE[file].split(':')[0] not in {*rec['params'],*rec['equations']}:
            raise ValueError(f'no {DISAGREE[file].split(":")[0]}')
        rec['notes'] = [*rec.get('notes',[]),DISAGREE[file]]
    if base.FAULTS:
        raise ValueError('; '.join(' '.join(f) for f in base.FAULTS))
    rec['class'] = f.get('cls',rec['class'])
    head,_,name = rec['summary'].rstrip('.').rpartition(', ')          # the shared code adds the package name
    head,_,case = head.rpartition(', ')
    if head and re.fullmatch(r'(HV|HT|V|H|W|T)?S(OP|SOP|OIC|ON|OT-\d+)(-\d+)?( thin)?|V?QFN-\d+|.* DSBGA-?\d*',case) and case.split('-')[0] in name.upper():
        rec['summary'] = f'{head}, {name}.'
    if f.get('linear'):
        del rec['equations']['clock_setting']
    also = f.get('also',())
    rec['variants'] += [dict(mpn=m,note='own record') for m in also]
    return {k:v for k,v in rec.items() if v!=[]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    for name,f in F.items():
        if 'lib' not in f:
            f.setdefault('lock_note',NOT_READ)
        PADS[name] = f.get('pad','GND')
    base.F.clear()
    base.F.update(F)
    bad = 0
    for mpn in [m for f in F.values() for m in f['parts']] if a.mpn==['all'] else a.mpn:
        try:
            rec = record(mpn,a.cache)
        except (ValueError,StopIteration) as e:
            print(f'{mpn}: {type(e).__name__} {e}')
            bad = 1
            continue
        partlib.write(partlib.ROOT/rec['class']/partlib.filename(mpn),output_totals.add(rec))
    return bad


if __name__=='__main__':
    sys.exit(main())
