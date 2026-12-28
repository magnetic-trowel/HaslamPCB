# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of protectors for one lithium cell (class battery_protector), with external MOSFETs or with the switch inside.

    partgen_battery.py CACHE MPN... | all [--show]          rowgen.py describes the entries

Several makers sell a DW01A with thresholds and delays of their own: one record each, the maker in brackets behind the marking, as the makers
give no other order code. Voltages of the sense pin hold against ground; that of a charge current is negative as printed. powerdown_uA is what
the part draws after an overdischarge, cond names the state. A sheet that prints a nominal value and its tolerance apart gives the limits by
calculation (within(); both numbers are looked for on their pages).
"""
import re
import sys

import rowgen
from partgen_fet import sig,text

F = {}
SOT = 'SOT-23-6'
ZERO = 'the data sheet gives none'
NOCHG = {'charge_overcurrent_V':'The data sheet gives no protection against a charge overcurrent; charger_detect_V is the level at which it sees a charger after an overdischarge.',
         'charge_overcurrent_delay_ms':'The data sheet gives no protection against a charge overcurrent.'}
NOSUP = {'supply_V':'The data sheet gives no operating range, only the absolute maximum vbat_abs_max_V and the thresholds.'}
TWIN = 'Other makers sell a DW01A with other thresholds, delays and currents: a board that names only DW01A leaves the maker open.'


def within(typ,tol,cond,loc):
    """A calculated entry: a nominal value and its tolerance as printed on the page of loc, '50 mV' of a voltage or '30 %'."""
    t,(d,unit) = float(typ),tol.split()
    d = float(d)*(1e-3 if unit=='mV' else t/100)
    return dict(min=sig(t-d,6),typ=t,max=sig(t+d,6)),f'{cond}; {typ} with a tolerance of {tol}, limits calculated',loc


# --- Fortune Semiconductor
FORTUNE = '''vbat_abs_max_V|6|-0.3//10|1|VCC to GND
sense_below_supply_max_V|6|//24|1|VCC less CS; CS at most 0.3 V above VCC
ambient_max_C|6|-40//85|1|operating temperature
quiescent_uA|{p}|/3.0/6.0|1|VCC 3.9 V
{pd}
overcharge_V|{p}|{oc}|1|cell voltage rising, 25 C
overcharge_release_V|{p}|{ocr}|1|cell voltage falling, 25 C
overdischarge_V|{p}|{od}|1|cell voltage falling, 25 C
overdischarge_release_V|{p}|{odr}|1|cell voltage rising, 25 C
discharge_overcurrent_V|{p}|120/150/180|0.001|CS to GND, 25 C|~
short_circuit_V|{p}|1.00/1.35/1.70|1|CS to GND, VCC 3.6 V, 25 C|~
overcharge_delay_ms|{p}|/{t}|1|25 C
overdischarge_delay_ms|{p}|/40/100|1|VCC 3.6 V to 2.0 V, 25 C
discharge_overcurrent_delay_ms|{p}|/10/20|1|VCC 3.6 V, 25 C
short_circuit_delay_us|{p}|/5/50|1|VCC 3.6 V, 25 C
charger_detect_V|{p}|-1.2/-0.7/-0.2|1|CS to GND, 25 C
'''
STOPS = 'powerdown_uA|{p}|//0.1|1|VCC 2.0 V, power-down after an overdischarge'
RUNS = 'powerdown_uA|{p}|/1.5/{x}|1|VCC 2.0 V, after an overdischarge; the part keeps running and recovers by itself'
OUTLINE = lambda page:dict(name=SOT,body_mm=[2.9,1.6,1.45],loc=f'p. {page} package outline, nominal length and width, largest height')
FPIN = 'OD CS OC TD VCC GND'
V = {'DW01+G':(7,'4.25/4.30/4.35','4.05/4.10/4.15','2.30/2.40/2.50','2.90/3.00/3.10',False),'DW01-G':(8,'4.20/4.25/4.30','4.00/4.05/4.10','2.30/2.40/2.50','2.90/3.00/3.10',False),
     'DW01A-G':(9,'4.25/4.30/4.35','4.05/4.10/4.15','2.30/2.40/2.50','2.90/3.00/3.10',True),'DW01B-G':(10,'4.25/4.30/4.35','4.05/4.10/4.15','2.30/2.40/2.50','2.90/3.00/3.10',False),
     'DW01C-G':(11,'4.20/4.25/4.30','4.00/4.05/4.10','2.28/2.38/2.48','2.880/2.980/3.080',True),'DW01E-G':(12,'4.23/4.28/4.33','4.03/4.08/4.13','2.30/2.40/2.50','2.90/3.00/3.10',True),
     'DW01F-G':(13,'4.30/4.35/4.40','4.10/4.15/4.20','2.30/2.40/2.50','2.90/3.00/3.10',True)}


def fortune(m):
    p,oc,ocr,od,odr,runs = V[m]
    zero = f'\ncharge_0V_start_V|{p}|1.5//|1|VCC to CS, charging of a cell at 0 V is allowed|~' if m=='DW01B-G' else f'\ncharge_0V_inhibit_V|{p}|//1.5|1|cell voltage; no charging of a cell below it|~'
    rows = FORTUNE.format(p=p,oc=oc,ocr=ocr,od=od,odr=odr,t='80/200',pd=(RUNS if runs else STOPS).format(p=p,x='3.5'))+zero
    return dict(rows=rows,pins=FPIN,what=f"overcharge {oc.split('/')[1]} V, overdischarge {od.split('/')[1]} V, "+
                ('recovers from an overdischarge by itself' if runs else 'powers down after an overdischarge')+(', charges a cell at 0 V' if m=='DW01B-G' else ''))


F['lcsc/C14213'] = dict(maker='Fortune Semiconductor',family='Fortune DW01x, protector of one lithium cell for external MOSFETs',revision='Rev. 1.7',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',rows='',pkg=OUTLINE(19),gaps={**NOCHG,**NOSUP},notes=[TWIN,'The sheet carries the watermark "For Reference Only".'],
 parts={m:fortune(m) for m in V})
F['chips/FS312F-G-DS-12_EN'] = dict(maker='Fortune Semiconductor',family='Fortune FS312, protector of one lithium cell for external MOSFETs',revision='FS312F-G-DS-12_EN',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',pkg=OUTLINE(13),gaps={**NOCHG,**NOSUP},notes=['The sheet carries the watermark "For Reference Only".'],
 rows=FORTUNE.format(p=7,oc='4.225/4.25/4.275',ocr='4.095/4.145/4.195',od='2.82/2.90/2.98',odr='2.92/3.00/3.08',t='200/300',pd=STOPS.format(p=7)),
 parts={'FS312F-G':dict(pins=FPIN,what='overcharge 4.25 V, overdischarge 2.9 V, powers down after an overdischarge')})

# --- other makers of a DW01
F['lcsc/C351410'] = dict(maker='PUOLOP',family='PUOLOP DW01A, protector of one lithium cell for external MOSFETs',revision='Rev B',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',pkg=dict(name=SOT,loc='p. 2 top view'),notes=[TWIN],
 gaps={**NOCHG,**NOSUP,'charge_overcurrent_V':'The data sheet gives no protection against a charge overcurrent.','package.body_mm':'The data sheet has no package drawing.'},
 rows='''vbat_abs_max_V|3|//10|1|VDD to VSS; the sheet prints "0.3 to 10"
sense_below_supply_max_V|3|//24|1|VDD less VM; VM at most 0.3 V above VDD
ambient_max_C|3|-40//85|1|operating temperature
quiescent_uA|4|/3.0/6.0|1|VCC 3.6 V
powerdown_uA|4|//4|1|VCC 1.8 V; the part recovers from an overdischarge by itself
charge_0V_start_V|4|1.2//|1|charger voltage that starts to charge a cell at 0 V|~
overcharge_V|4|4.25/4.30/4.35|1|cell voltage rising, 25 C
overcharge_release_V|4|4.05/4.10/4.15|1|cell voltage falling, 25 C
overdischarge_V|4|2.40/2.50/2.60|1|cell voltage falling, 25 C
overdischarge_release_V|4|2.80/2.90/3.00|1|cell voltage rising, 25 C
discharge_overcurrent_V|4|130/150/170|0.001|VM to GND, 25 C
short_circuit_V|4|0.82/1.36/1.75|1|VM to GND, 25 C
overcharge_delay_ms|4|/110/200|1|25 C
overdischarge_delay_ms|4|/55/200|1|VCC 3.6 V to 2.4 V, 25 C
discharge_overcurrent_delay_ms|4|/7/20|1|25 C
short_circuit_delay_us|4|/400/600|1|25 C''',
 parts={'DW01A(PUOLOP)':dict(printed='DW01A',pins='OD VM OC TD VCC GND',what='overcharge 4.3 V, overdischarge 2.5 V, recovers from an overdischarge by itself, charges a cell at 0 V')})
F['lcsc/C2927799'] = dict(maker='YONGYUTAI',family='YONGYUTAI DW01A, protector of one lithium cell for external MOSFETs',revision='Rev.-2.0',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',notes=[TWIN],
 pkg=dict(name='SOT-23-6 (SOT-23-6L)',body_mm=[2.9,1.6,1.35],loc='p. 12 package outline, nominal length and width, largest height'),
 rows='''supply_V|10|1.0//5.5|1|operating range
vbat_abs_max_V|9|-0.3//8.0|1|VDD to GND
sense_below_supply_max_V|9|//20|1|VDD less VM; VM at most 0.3 V above VDD
ambient_max_C|9|-40//85|1|recommended operating conditions
tj_abs_max_C|9|-40//125|1|range of the junction temperature in the absolute maximum ratings
theta_ja_K_W|9|/200/|1|SOT23-6L, board not stated
theta_jc_K_W|9|/32/|1|SOT23-6L, junction to case, face not stated
quiescent_uA|10|1/2.3/5|1|VDD 3.6 V, VM 0 V
powerdown_uA|10|0.4/0.7/1.0|1|VDD 2.0 V, VM open, after an overdischarge
overcharge_V|10|4.250/4.300/4.350|1|VDD 3.6 V to 4.5 V, 25 C
overcharge_release_V|10|4.050/4.100/4.150|1|VDD 4.5 V to 3.6 V, 25 C
overdischarge_V|10|2.370/2.400/2.430|1|VDD 3.6 V to 2.0 V, 25 C
overdischarge_release_V|10|2.925/3.000/3.075|1|VDD 2.0 V to 3.6 V, 25 C
discharge_overcurrent_V|10|130/160/190|0.001|VDD 3.6 V, VM 0 V to 0.3 V, 25 C
short_circuit_V|10|/1.25/|1|VDD 3.6 V, VM 0 V to 1.6 V, 25 C
charge_overcurrent_V|10|-200/-170/-140|0.001|VDD 3.6 V, VM 0 V to -0.3 V, 25 C
charger_detect_V|10|/-170/|0.001|VDD 2.6 V, VM 0 V to -0.3 V, 25 C
charge_0V_start_V|10|1.2//|1|VDD 0 V, VDD to VM; charges a cell at 0 V
overcharge_delay_ms|10|40/80/120|1|VDD 3.6 V to 4.5 V, 25 C
overcharge_release_delay_ms|10|2.8/5.5/8.2|1|VDD 4.5 V to 3.6 V, 25 C
overdischarge_delay_ms|10|20/40/60|1|VDD 3.6 V to 2.0 V, 25 C
overdischarge_release_delay_ms|10|2.8/5.5/8.2|1|VDD 2.0 V to 3.6 V, 25 C
charge_overcurrent_delay_ms|10|1.2/2.5/3.8|1|VM 0 V to -0.3 V, 25 C
discharge_overcurrent_delay_ms|10|4.7/9.5/14.3|1|VM 0 V to 0.3 V, 25 C
short_circuit_delay_us|10|80/160/260|1|VM 0 V to 1.6 V, 25 C''',
 ambiguities=[('document','discharge_overcurrent_V short_circuit_V','The features on p. 1 give 170 mV +-30 mV and 1.25 V +-0.25 V; the table on p. 10 gives 130, 160 and 190 mV and 1.25 V typical without limits.','The table.')],
 parts={'DW01A(YONGYUTAI)':dict(printed='DW01A',pins='DO VM CO NC VDD GND',what='overcharge 4.3 V, overdischarge 2.4 V, charge overcurrent protection, charges a cell at 0 V')})
F['lcsc/C686633'] = dict(maker='PJSEMI',family='PJSEMI DW01, protector of one lithium cell for external MOSFETs',revision='Revision:1.0 May-2019',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',notes=[TWIN],
 pkg=dict(name=SOT,body_mm=[2.92,1.6,1.26],loc='p. 10 package outline, nominal length and width, largest height'),
 rows='''supply_V|4|2/3.6/5|1|operating voltage
vbat_abs_max_V|4|-0.3//10|1|VCC to GND
sense_below_supply_max_V|4|//14|1|VCC less CS; CS at most 0.3 V above VCC
ambient_max_C|4|-40//85|1|operating temperature
quiescent_uA|4|1.8/3.0/6.0|1|VCC 3.9 V
powerdown_uA|4|/0.1/0.6|1|VCC 2.0 V, power-down current
self_recovery_uA|4|/2.0/3.0|1|VCC 2.0 V, overdischarge self-restoring current
overcharge_V|4|4.25/4.30/4.35|1|cell voltage rising, 25 C
overcharge_release_V|4|4.05/4.10/4.15|1|cell voltage falling, 25 C
overdischarge_V|4|2.30/2.40/2.50|1|cell voltage falling, 25 C
overdischarge_release_V|4|2.90/3.00/3.10|1|cell voltage rising, 25 C
discharge_overcurrent_V|4|120/150/180|0.001|CS to GND, 25 C
short_circuit_V|4|0.70/1.00/1.30|1|CS to GND, VCC 3.6 V, 25 C
charge_overcurrent_V|4|-1.2/-0.7/-0.2|1|CS to GND, 25 C
charger_detect_V|4|-1.2/-0.7/-0.2|1|CS to GND, 25 C
charge_0V_start_V|4|1.2//|1|charger voltage that starts to charge a cell at 0 V|~
overcharge_delay_ms|4|/100/200|1|25 C
overdischarge_delay_ms|4|/50/100|1|VCC 3.6 V to 2.0 V, 25 C
discharge_overcurrent_delay_ms|4|/10/20|1|VCC 3.6 V, 25 C
short_circuit_delay_us|4|/50/400|1|VCC 3.6 V, 25 C
charge_overcurrent_delay_ms|4|/10/20|1|VCC 3.6 V, CS -1.2 V, 25 C''',
 ambiguities=[('document','powerdown_uA self_recovery_uA','The table gives a power-down current (0.1 uA) and an overdischarge self-restoring current (2.0 uA), both at 2.0 V; p. 3 lists the DW01 with the self-recovery function, p. 5 says it powers down to 0.1 uA.','Both are kept; a part that recovers by itself draws the larger.'),
              ('document','short_circuit_V overdischarge_delay_ms','The text on p. 5 gives a second overcurrent level of 1.35 V and an overdischarge delay of 10 ms; the table on p. 4 gives 1.00 V and 50 ms.','The table.')],
 parts={'DW01(PJSEMI)':dict(printed='DW01',pins='OD CS OC TD VCC GND',what='overcharge 4.3 V, overdischarge 2.4 V, charges a cell at 0 V')})
F['lcsc/C86873'] = dict(maker='Winsok Semiconductor',family='Winsok WSTDW01, protector of one lithium cell for external MOSFETs',revision='WSTDW01 data sheet, undated',undated=True,
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',notes=[TWIN],pkg=dict(name=SOT,loc='p. 2 top view'),
 gaps={**NOCHG,**NOSUP,'package.body_mm':'The data sheet has no package drawing.'},
 rows='''vbat_abs_max_V|4|-0.3//10|1|VDD to VSS
sense_below_supply_max_V|4|//26|1|VDD less CS; CS at most 0.3 V above VDD
ambient_max_C|4|-40//85|1|operating temperature
quiescent_uA|4|/3.0/6.0|1|VCC 3.9 V
powerdown_uA|4|//0.1|1|VCC 2.0 V, power-down current
overcharge_V|4|4.25/4.30/4.35|1|cell voltage rising, 25 C
overcharge_release_V|4|4.05/4.10/4.15|1|cell voltage falling, 25 C
overdischarge_V|4|2.30/2.40/2.50|1|cell voltage falling, 25 C
overdischarge_release_V|4|2.90/3.00/3.10|1|cell voltage rising, 25 C
discharge_overcurrent_V|4|120/150/180|0.001|CS to GND, 25 C
short_circuit_V|4|1.25/1.35/1.45|1|CS to GND, VCC 3.6 V, 25 C
charger_detect_V|4|-1.2/-0.7/-0.2|1|CS to GND, 25 C
overcharge_delay_ms|4|/80/200|1|25 C
overdischarge_delay_ms|4|/20/60|1|VCC 3.6 V to 2.0 V, 25 C
discharge_overcurrent_delay_ms|4|/10/20|1|VCC 3.6 V, 25 C
short_circuit_delay_us|4|/5/50|1|VCC 3.6 V, 25 C''',
 parts={'WSTDW01':dict(pins='OD CS OC TD VCC GND',what='overcharge 4.3 V, overdischarge 2.4 V')})
P1 = lambda typ,tol,cond:within(typ,tol,cond+', 25 C','p. 1 features')
F['lcsc/C42380662'] = dict(maker='Slkor',family='Slkor DW01A, protector of one lithium cell for external MOSFETs',revision='Rev.2 -- 16 December 2022',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',notes=[TWIN],
 pkg=dict(name=SOT,body_mm=[2.92,1.6,1.45],loc='p. 11 package dimensions, middle of the length and width given, largest body thickness 1.30 with the largest standoff 0.15'),
 gaps=NOCHG,
 rows='''supply_V|3|1.5//10|1|power supply, -40 to 85 C
vbat_abs_max_V|3|-0.3//10|1|VDD
sense_below_supply_max_V|3|//35|1|VDD less VM; VM at most 0.3 V above VDD|~
ambient_max_C|3|-40//85|1|operating temperature
tj_abs_max_C|3|//150|1|absolute maximum junction temperature
pd_W|3|//625|0.001|25 C
quiescent_uA|4|/2.0/6.0|1|VDD 3.9 V
powerdown_uA|4|/0.7/1.0|1|VDD 2.0 V, low power mode after an overdischarge|~
short_circuit_V|3|0.82/1.36/1.75|1|VM to VSS, 25 C
short_circuit_delay_us|4|200/400/600|1|25 C
charger_detect_V|4|-0.86/-0.5/-0.27|1|VDD 3.0 V, 25 C; the sheet prints -0.27 under minimum and -0.86 under maximum|~
charge_0V_start_V|4|1.2//|1|charger voltage that starts to charge a cell at 0 V|~
overcurrent_release_delay_ms|3|1.20/1.80/2.40|1|25 C''',
 calc={'overcharge_V':P1('4.3','50 mV','cell voltage rising'),'overcharge_release_V':P1('4.1','50 mV','cell voltage falling'),
       'overdischarge_V':P1('2.5','75 mV','cell voltage falling'),'overdischarge_release_V':P1('2.9','75 mV','cell voltage rising'),
       'discharge_overcurrent_V':P1('0.15','20 mV','VM to VSS'),
       'overcharge_delay_ms':P1('110','30 %','VDD 3.6 V to 4.4 V'),'overdischarge_delay_ms':P1('55','30 %','VDD 3.6 V to 2.4 V'),
       'discharge_overcurrent_delay_ms':P1('7','30 %','discharge overcurrent')},
 parts={'DW01A(Slkor)':dict(printed='DW01A',pins='DO VM CO NC VDD VSS',what='overcharge 4.3 V, overdischarge 2.5 V, charges a cell at 0 V')})
P2 = lambda typ,tol,cond:within(typ,tol,cond+', VDD 3.6 V, 25 C','p. 2 electrical characteristics')
F['lcsc/C18164398'] = dict(maker='HL Microelectronics',family='HL DW01A, protector of one lithium cell for external MOSFETs',revision='Version 2.1',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',notes=[TWIN],
 pkg=dict(name=SOT,body_mm=[2.92,1.6,1.45],loc='p. 3 package outline, middle of the length and width given, largest height'),
 gaps={**{k:'The data sheet gives no protection against a charge overcurrent.' for k in NOCHG},**NOSUP,'short_circuit_delay_us':'The data sheet gives the short-circuit level only.',
       'quiescent_uA':'The data sheet gives no supply current.','powerdown_uA':'The data sheet names a low power mode without its current.'},
 rows='''vbat_abs_max_V|2|-0.3//9|1|VDD to VSS
sense_below_supply_max_V|2|//25|1|VDD less VM; VM at most 0.3 V above VDD
ambient_max_C|2|-40//85|1|operating temperature
tj_abs_max_C|2|//150|1|absolute maximum junction temperature
pd_W|2|//625|0.001|absolute maximum
short_circuit_V|1|/1.44/|1|VM to VSS''',
 calc={'overcharge_V':P2('4.3','50 mV','cell voltage rising'),'overcharge_release_V':P2('4.1','50 mV','cell voltage falling'),
       'overdischarge_V':P2('2.5','75 mV','cell voltage falling'),'overdischarge_release_V':P2('2.9','75 mV','cell voltage rising'),
       'discharge_overcurrent_V':P2('0.15','20 mV','VM to VSS'),'overcharge_delay_ms':P2('110','30 %','overcharge'),
       'overdischarge_delay_ms':P2('55','30 %','overdischarge'),'discharge_overcurrent_delay_ms':P2('7','30 %','discharge overcurrent')},
 parts={'DW01A(HL)':dict(printed='HLDW01A',pins='DOUT VM COUT NC VDD VSS',what='overcharge 4.3 V, overdischarge 2.5 V, charges a cell at 0 V')})

# --- Texas Instruments BQ297xx: thresholds by part number (p. 3), accuracies for all (p. 6)
rowgen.PADS['DSE'] = ('DSE0006A','WSON-6 (DSE0006A), 1.5 x 1.5 mm',[1.5,1.5,.8],
                      [['1',-.55,-.5,.8,.25],['2',-.6,0,.7,.25],['3',-.6,.5,.7,.25],['4',.6,.5,.7,.25],['5',.6,0,.7,.25],['6',.6,-.5,.7,.25]],'0.8 0.7 0.25 0.5 1.2')
BQ = ('00 01 02 03 04 05 06 07 16 17 18 23 28 29 32 33 37 40').split()


def bq(row):
    """The entries of a part from its row of the device comparison table."""
    ov,tov,uv,tuv,occ,tocc,ocd,tocd,sc,tsc = row
    def at(typ,tol,cond,scale=1.,relative=False):
        t = float(typ)*scale
        d = abs(t)*tol/100 if relative else tol
        return dict(min=sig(t-d,6),typ=sig(t,6),max=sig(t+d,6)),cond,'p. 3 device comparison table with the accuracy of p. 6'
    typ = lambda v,cond,loc:(dict(typ=sig(v,6)),cond,loc)
    return {'overcharge_V':at(ov,.01,'cell voltage rising, 25 C; 20 mV either way from 0 to 60 C'),
            'overcharge_release_V':typ(float(ov)-.1,'overcharge_V less the hysteresis of 100 mV (80 to 120 mV), 25 C','p. 3 and p. 6'),
            'overdischarge_V':at(uv,.05,'cell voltage falling, 25 C'),
            'overdischarge_release_V':typ(float(uv)+.1,'overdischarge_V plus the hysteresis of 100 mV (50 to 150 mV), 25 C','p. 3 and p. 6'),
            'charge_overcurrent_V':at(occ,.01,'V- to VSS, 25 C'),'charge_overcurrent_over_temp_V':at(occ,.015,'V- to VSS, -40 to 85 C'),
            'discharge_overcurrent_V':at(ocd,.01,'V- to VSS, 25 C'),'discharge_overcurrent_over_temp_V':at(ocd,.015,'V- to VSS, -40 to 85 C'),
            'short_circuit_V':at(sc,.1,'V- to VSS, 25 C'),
            'overcharge_delay_ms':at(tov,20,'20 % either way',1e3,True),'overdischarge_delay_ms':at(tuv,20,'20 % either way',1.,True),
            'charge_overcurrent_delay_ms':at(tocc,20,'20 % either way',1.,True),'discharge_overcurrent_delay_ms':at(tocd,20,'20 % either way',1.,True),
            'short_circuit_delay_us':at(tsc,50,'50 % either way',1.,True)}


F['ti/bq2970'] = dict(maker='Texas Instruments',family='Texas Instruments BQ297xx, protector of one lithium cell for external MOSFETs',revision='SLUSBU9I – MARCH 2014 – REVISED AUGUST 2024',
 summary='single-cell lithium battery protector for two external N-channel MOSFETs, {what}',
 rows='''supply_V|5|1.5//8|1|BAT to VSS, device operating range|~
vbat_abs_max_V|4|-0.3//12|1|BAT
sense_below_supply_max_V|4|//28|1|BAT less V-; V- at most 0.3 V above BAT
ambient_max_C|5|-40//85|1|recommended operating conditions
quiescent_uA|5|/4/5.5|1|BAT 3.8 V, V- 0 V
powerdown_uA|5|//0.1|1|BAT = V- = 1.5 V
overcharge_hysteresis_V|6|/100/|0.001|25 C; 20 mV either way
overdischarge_hysteresis_V|6|/100/|0.001|25 C; 50 mV either way|~
theta_ja_K_W|5|/190.5/|1|DSE, JEDEC high-K board
theta_jc_top_K_W|5|/94.9/|1|DSE, junction to the top of the case
theta_jb_K_W|5|/149.3/|1|DSE, junction to board''',
 ambiguities=[('document','short_circuit_V','The thresholds by part number (p. 3, p. 6) are 0.3 to 0.6 V; the DC table on p. 5 besides names a short detection voltage of VBAT - 1 V (typical, VBAT 3.8 V, 2.2 kohm at V-).','The threshold of the part number.'),
              ('document','theta_ja_K_W','p. 5 prints 250 C/W in the recommended operating conditions and 190.5 C/W in the thermal table.','The thermal table.')],
 parts={f'BQ297{n}DSER':dict(printed=f'BQ297{n}DSER',pkg='DSE',pins='NC COUT DOUT VSS BAT V-') for n in BQ})

# --- the switch inside
F['lcsc/C79928'] = dict(maker='XySemi',family='XySemi XB8089, protector of one lithium cell with the switch inside',revision='REV0.7',
 summary='single-cell lithium battery protector with a 20 mohm switch inside, {what}',
 rows='''vbat_abs_max_V|2|-0.3//6|1|VDD
sense_abs_max_V|2|-6//10|1|VM
ambient_max_C|2|-40//85|1|operating ambient temperature
tj_abs_max_C|3|//125|1|absolute maximum junction temperature
pd_W|3|//0.625|1|25 C
theta_ja_K_W|3|/250/|1|board not stated
theta_jc_K_W|3|/130/|1|junction to case, face not stated
quiescent_uA|3|/6/12|1|VDD 3.6 V, VM 0 V|~
powerdown_uA|3|/3/6|1|VDD 2.0 V, VM open|~
overcharge_V|3|4.2/4.25/4.3|1|25 C
overcharge_release_V|3|4.05/4.10/4.15|1|25 C
overdischarge_V|3|2.4/2.5/2.6|1|25 C
overdischarge_release_V|3|2.9/3.0/3.1|1|25 C
discharge_overcurrent_A|3|/10/|1|VDD 3.6 V, 25 C, by design
discharge_overcurrent_2_A|3|/15/|1|VDD 3.6 V, 25 C, by design; a second, faster level
short_circuit_A|3|/40/|1|VDD 3.6 V, 25 C, by design
rds_on_mohm|3|/20/|1|VDD 3.6 V, 1 A, by design
tsd_C|4|/120/|1|rising, by design
tsd_falling_C|4|/100/|1|falling, by design
overcharge_delay_ms|4|/130/200|1|25 C
overdischarge_delay_ms|4|/40/60|1|25 C
discharge_overcurrent_delay_ms|4|/10/|1|VDD 3.6 V, by design
discharge_overcurrent_2_delay_ms|4|/0.4/|1|VDD 3.6 V, by design
short_circuit_delay_us|4|/75/|1|VDD 3.6 V, by design''',
 gaps={**NOSUP,'tj_max_C':'The sheet gives the absolute maximum only: tj_abs_max_C.','charge_overcurrent_A':'The features name an overcharge current protection, the tables give no value.',
       'charge_overcurrent_delay_ms':'The features name an overcharge current protection, the tables give no value.'},
 parts={'XB8089D':dict(pkg=dict(name='SOP-8 with pad (SOP8-PP)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.4,1.27,1.6,.61,pad=(2.62,3.51)),loc='p. 11 recommended land pattern; outline: middle of the length and width given, largest height'),pins='1=VM 2=VM 3=VM 4=VM 5=GND 6=VDD 7=GND 8=GND 9=GND',what='overcharge 4.25 V, overdischarge 2.5 V, 10 A')})


def main(argv=None):
    from pathlib import Path
    args = sys.argv[1:] if argv is None else argv
    cache = Path(args[0])
    # the comparison table of the BQ297xx, and every number of a calculated entry on its page
    page = text(cache/'ti/bq2970.pdf',3)
    for n in BQ:
        row = re.search(rf'BQ297{n}((?:\s+[-–]?[\d.]+){{10}})\s*$',page,re.M)[1].replace('–','-').split()
        F['ti/bq2970']['parts'][f'BQ297{n}DSER'].update(calc=bq(row),what=f'overcharge {row[0]} V, overdischarge {row[2]} V, discharge overcurrent {float(row[6])*1e3:g} mV')
    for f in ('lcsc/C42380662','lcsc/C18164398'):
        for k,(v,cond,loc) in F[f]['calc'].items():
            body = text(cache/(f+'.pdf'),int(re.search(r'\d+',loc)[0]))
            typ,tol = re.search(r'; ([\d.]+) with a tolerance of ([\d.]+)',cond).groups()
            if not re.search(rowgen.number(typ)+r'|(?<![\d.])'+re.escape(typ)+r'(?=V|ms)',body) or not rowgen.found(body,[typ,tol]):
                raise ValueError(f'{f} {k}: {typ} and {tol} do not stand together')
    return rowgen.main('battery_protector',F,__doc__,args)


if __name__=='__main__':
    sys.exit(main())
