#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Write the records of supply-voltage supervisors and reset chips (class `supervisor`): python partgen_supervisor.py CACHE all

The threshold, the time-out and the output of every part are decoded from its order code by the functions below, each from the tables of its own data sheet;
test_supervisor.py reads the codes a second time from the printed order lists. See rowgen for the form of the tables."""
import sys

import rowgen

rowgen.PADS['DBZ'] = ('DBZ0003A','SOT-23-3 (DBZ0003A)',[2.92,1.3,1.12],[['1',-1.05,-.95,1.3,.6],['2',-1.05,.95,1.3,.6],['3',1.05,0,1.3,.6]],'1.3 0.6 2.1 0.95')
rowgen.PADS['DBV3'] = ('DBV0003A','SOT-23-3 (DBV0003A)',[2.9,1.6,1.45],[['1',-1.3,-.95,1.1,.6],['2',-1.3,.95,1.1,.6],['3',1.3,0,1.1,.6]],'1.1 0.6 2.6 0.95')
output = lambda stage,active='low',pin='RESET':[dict(pin=pin,stage=stage,active=active)]
OPEN,PUSH,HIGH = output('open drain'),output('push-pull'),output('push-pull','high')
what = lambda v,out,time:f"{v} V, {out[0]['stage']}, active {out[0]['active']}, {time}"
COLD = '-40 to 85 C ambient'
NO_DIP = 'The sheet prints a delay to the output, no curve and no duration of a dip that is ignored.'


def three(x,y,w,h):
    """Lands of a three-pin package as seen from above, pins 1 and 2 on the left."""
    return [['1',-x,-y,w,h],['2',-x,y,w,h],['3',x,0,w,h]]


def threshold(page,typ,normal,room=None,hot=None,where=COLD,ends=85,to='85 to 105 C ambient',loc='reset threshold'):
    """(rows, calc) of a threshold: normal, room and hot are printed limits 'min/typ/max'; the tolerance is their largest distance from typ."""
    out = f'threshold_V|{page}|{normal}|1|falling supply, {where}\n'
    if room:
        out += f'threshold_25C_V|{page}|{room}|1|falling supply, 25 C\n'
    calc = {}
    if hot:
        out += f'threshold_hot_V|{page}|{hot}|1|falling supply, {to}\n'
        calc['threshold_to_C'] = (dict(max=ends),'above it threshold_hot_V holds',f'p. {page} {loc}')
    calc['threshold_tolerance_pct'] = off(typ,normal,where,page,loc)
    return out,calc


def off(typ,limits,where,page,loc='reset threshold'):
    a,b = float(limits.split('/')[0]),float(limits.split('/')[-1])
    return dict(max=float(f'{100*max(float(typ)-a,b-float(typ))/float(typ):.3g}')),f'the limits of the threshold from its typical {typ} V, {where}',f'p. {page} {loc}'


F = {}
# onsemi: MAX809 and MAX810 (push-pull), MAX803 and NCP803 (open drain)
ON = {'463':('4.63','4.50//4.75','4.56/4.63/4.70','4.40//4.86'),'438':('4.38','4.27//4.49','4.31/4.38/4.45','4.16//4.60'),
      '400':('4.00','3.90//4.10','3.94/4.00/4.06','3.80//4.20'),'308':('3.08','3.00//3.16','3.04/3.08/3.11','2.92//3.24'),
      '293':('2.93','2.85//3.00','2.89/2.93/2.96','2.78//3.08'),'263':('2.63','2.56//2.70','2.59/2.63/2.66','2.49//2.77'),
      '232':('2.32','2.25//2.38','2.28/2.32/2.35','2.21//2.45'),'160':('1.60','1.56//1.64','1.58/1.60/1.62','1.52//1.68'),
      '120':('1.20','1.17//1.23','1.18/1.20/1.22','1.14//1.26'),'490':('4.90','4.78//5.02','4.83/4.9/4.97','4.66//5.14'),
      '455':('4.55','4.43//4.67','4.48/4.55/4.62','4.32//4.78')}
ON803 = {**ON,'463':('4.63','4.51//4.75','4.56/4.63/4.70','4.40//4.88'),'308':('3.08','3.00//3.15','3.04/3.08/3.11','2.92//3.23'),
         '263':('2.63','2.55//2.70','2.59/2.63/2.66','2.50//2.76'),'232':('2.32','2.26//2.38','2.29/2.32/2.35','2.20//2.45')}
LETTER = dict(L='463',M='438',J='400',T='308',S='293',R='263',H='455')
ON_TIME = {'D1':'1.0//3.3','D2':'20//66','D3':'100//330','':'140//460'}
SOT23_ON = dict(name='SOT-23 (CASE 318)',body_mm=[2.9,1.3,1.11],lands_mm=three(.975,.95,.95,.56))
SC70_ON = dict(name='SC-70 (CASE 419)',body_mm=[2,1.24,1],lands_mm=three(.95,.65,.9,.7))
ON_VOL = {'120':None,'160':'0.5','232':'1.2','263':'1.2','293':'1.2','308':'1.2','400':'1.2','438':'3.2','463':'3.2','455':'3.2','490':'3.2'}
NO_HYST = 'The sheet names no hysteresis.'


def on(mpn,table,page,curves,pages):
    """MAX809 L TRG and MAX803 SQ 463 [D2] T1G: a letter or the threshold in 10 mV, then the time-out."""
    base,rest = mpn[:6],mpn[6:]
    code,time = (LETTER[rest[0]],'') if rest[1:]=='TRG' else (rest[2:5],rest[5:-3])
    typ,normal,room,hot = table[code]
    car = mpn.startswith('NCV')
    rows,calc = threshold(page,typ,normal,room,hot,to='85 to 125 C ambient' if car else '85 to 105 C ambient')
    t = ON_TIME[time]
    out = OPEN if base.endswith('803') else HIGH if base.endswith('810') else PUSH
    rows += f'reset_timeout_ms|{5 if page==4 else 3}|{t}|1|{COLD[:3]} to 105 C ambient; the sheet gives no typical value'
    sink = ON_VOL[code]
    if sink:
        side = 'above' if out is HIGH else 'below'
        rows += f"\noutput_low_V|{5 if page==4 else 4}|//0.3|1|{sink} mA, supply 0.2 V {side} the threshold"
    small = rest[:2]=='SQ'
    q = dict(rows=rows,calc=calc,outputs=out,pins='GND RESET VCC',what=what(typ,out,t.replace('//',' to ')+' ms'),pkg=dict(SC70_ON if small else SOT23_ON,loc=pages[small]))
    q['calc']['theta_ja_K_W'] = (dict(typ=314 if small else 301),'10 mm2 of 1 oz copper',f'p. {page-1} maximum ratings')
    q['calc']['ambient_max_C'] = (dict(min=-40,max=125 if car else 105),'range of the characteristics'+(' for the NCV type (note 4)' if car else ''),f'p. {page} electrical characteristics')
    q['gaps'] = {}
    if not sink:
        q['gaps']['output_low_V'] = 'The conditions of the sheet begin at a threshold of 1.6 V.'
    if code in curves:
        p,i,at,fig = curves[code]
        q['figures'] = [(p,i,at,'glitch_vs_overdrive','overdrive_mV','duration_us',1,1,f'typical, 25 C, threshold {typ} V; longest dip that gives no reset',f'Figure {fig}')]
    else:
        q['gaps']['glitch_vs_overdrive'] = f"Figure {curves['fig']} draws thresholds of {curves['of']} only; the text gives one point, glitch_us."
        at = 9 if page==4 else 8
        q['rows'] += f'\nglitch_us|{at}|/5.0/|1|text: a shorter dip gives no reset as a rule|text\nglitch_at_mV|{at}|/100/|1|depth below the threshold, text|text'
    return q


ON_ROWS = '''vin_V|{0}|1.2//5.5|1|-40 to 105 C ambient; from 1.0 V at 0 to 70 C
valid_output_V|{3}|1.0//|1|text: the output is valid down to this supply|text
vin_abs_max_V|{1}|//6.0|1|absolute maximum
supply_A|{0}|/0.5/|1e-6|3.3 V, -40 to 85 C ambient
supply_max_A|{0}|//2.5|1e-6|5.5 V, 85 to 105 C ambient; 1.8 uA to 85 C
trip_delay_us|{2}|/10/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|{2}|/100/|1|depth below the threshold of trip_delay_us
tj_max_C|{1}|-40//125|1|operating junction temperature'''
F['onsemi/max809s'] = dict(maker='onsemi',family='MAX809S, MAX810S',summary='Reset chip for one supply, {what}',revision='Rev. 30',rows=ON_ROWS.format(4,3,5,9),
 gaps=dict(hysteresis_mV=NO_HYST),notes=['Order list pp. 10-12: MAX809STRG, MAX809SQ308T1G and NCV809SN293D2T1G stand as current; the types under DISCONTINUED are no longer made (note 9).'],
 parts={m:on(m,ON,4,{'490':(9,0,(81.08,86.85),16),'293':(9,0,(110.2,51.55),16),'120':(9,0,(111.2,24.75),16),'fig':16,'of':'4.9, 2.93 and 1.2 V'},('p. 14 CASE 318 soldering footprint','p. 16 CASE 419 soldering footprint'))
        for m in 'MAX809STRG MAX809SQ308T1G NCV809SN293D2T1G MAX809LTRG MAX809MTRG MAX809JTRG MAX809TTRG MAX809RTRG MAX809HTRG MAX809SN490T1G MAX809SN232T1G MAX809SN160T1G '
                 'MAX809SN120T1G MAX809SN293D1T1G MAX809SN293D3T1G MAX810LTRG MAX810MTRG MAX810TTRG MAX810STRG MAX810RTRG'.split()})
F['onsemi/max803'] = dict(maker='onsemi',family='MAX803, NCP803, NCV803',summary='Reset chip for one supply, {what}',revision='Rev. 13',
 rows=ON_ROWS.format(3,2,3,8)+'\nopen_drain_leakage_uA|4|//1|1|supply above the threshold',gaps=dict(hysteresis_mV=NO_HYST),
 notes=['Order list p. 9: NCV803SQ308D2T1G stands as current; the types under DISCONTINUED are no longer made (note 7).'],
 parts={m:on(m,ON803,3,{'463':(8,0,(107.2,47.61),13),'120':(8,0,(116.5,15.43),13),'fig':13,'of':'4.63 and 1.2 V'},('p. 12 CASE 318 mounting footprint','p. 14 CASE 419 soldering footprint'))
        for m in 'NCV803SQ308D2T1G MAX803SQ308T1G NCP803SN308T1G NCP803SN293T1G NCP803SN293D1T1G NCP803SN293D2T1G NCP803SN293D3T1G NCP803SN263T1G NCP803SN463T1G NCP803SN400T1G '
                 'NCP803SN232T1G NCP803SN160T1G NCP803SN120T1G MAX803SQ438T1G'.split()})

# Diodes: copies of the maker's sheets kept by LCSC. Thresholds are printed at 25 C only, with a typical temperature coefficient
TEMPCO = 'The sheet gives limits at 25 C (threshold_25C_V) and a typical temperature coefficient (tempco_ppm_C), no limits over temperature.'
SOT23_DI = dict(name='SOT-23',body_mm=[2.9,1.3,1.1],lands_mm=three(1,.95,.9,.8))
AP = {'23':'2.21/2.25/2.30','26':'2.59/2.63/2.67','29':'2.89/2.93/2.97','31':'3.04/3.08/3.13','40':'3.94/4.00/4.06','44':'4.31/4.38/4.45','46':'4.56/4.63/4.70'}
AP_TIME = {'':'140/240/280','05':'20/50/70','00':'1/1.7/3.3'}


def apx803s(mpn):
    """APX803S [05|00] - 29 SA - 7: time-out, threshold in 0.1 V, SA or SR pin order."""
    time,code,order = mpn[7:].split('-')[0],mpn.split('-')[1][:2],mpn.split('-')[1][2:]
    v = AP[code].split('/')[1]
    return dict(rows=f'threshold_25C_V|3|{AP[code]}|1|falling supply, 25 C\nreset_timeout_ms|3|{AP_TIME[time]}|1|supply from 1.02 x threshold',printed=mpn[:7]+time+'-'+code+order,
                calc=dict(threshold_tolerance_pct=off(v,AP[code],'25 C',3)),what=what(v,OPEN,AP_TIME[time].split('/')[1]+' ms'),pins='GND RESET VCC' if order=='SA' else 'RESET GND VCC')


F['lcsc/C143831'] = dict(maker='Diodes Incorporated',family='APX803S',summary='Reset chip for one supply, {what}',revision='DS39161 Rev. 2 - 2',outputs=OPEN,pkg=dict(SOT23_DI,loc='p. 8 suggested pad layout'),
 rows='''tempco_ppm_C|3|/30/|1|of the threshold, -40 to 85 C ambient
vin_V|3|1.0//5.5|1|recommended, 25 C
vin_abs_max_V|2|//6.0|1|absolute maximum
valid_output_V|5|1//|1|text: the output is a logic low above this supply|text
output_low_V|3|//0.3|1|1.2 mA, supply 0.2 V below the threshold
open_drain_leakage_uA|3|//1|1|supply 0.2 V above the threshold
supply_A|3|/10/|1e-6|supply 0.2 V above the threshold
supply_max_A|3|//15|1e-6|supply 0.2 V above the threshold
trip_delay_us|3|/20/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|3|/100/|1|depth below the threshold of trip_delay_us
ambient_max_C|3|-40//85|1|recommended
theta_ja_K_W|2|/232/|1|junction to ambient, board not stated
theta_jc_K_W|2|/87/|1|junction to case, face not stated
tj_abs_max_C|2|//150|1|absolute maximum''',
 gaps=dict(threshold_V=TEMPCO,hysteresis_mV='The sheet draws a rising and a falling threshold over temperature (p. 4, APX803S-29) without printing a value for their distance.',
           tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',glitch_vs_overdrive=NO_DIP),
 parts={m:apx803s(m) for m in [f'APX803S-{c}SA-7' for c in AP]+['APX803S-29SR-7','APX803S-31SR-7','APX803S-46SR-7','APX803S05-29SA-7','APX803S05-31SA-7','APX803S00-29SA-7','APX803S00-31SA-7','APX803S05-44SA-7']})
AP3 = {**AP,'26':'2.59/2.63/2.66','29':'2.89/2.93/2.96'}


def apx803(mpn):
    """APX803 [D] - 29 SA G - 7: D the short time-out, threshold in 0.1 V."""
    code,short = mpn.split('-')[1][:2],mpn[6]=='D'
    v = AP3[code].split('/')[1]
    time = '1//3.3' if short else '140/200/280'
    return dict(rows=f'threshold_25C_V|4|{AP3[code]}|1|falling supply, 25 C\nreset_timeout_ms|4|{time}|1|0 to 85 C ambient',printed=mpn[:7+short]+code,
                calc=dict(threshold_tolerance_pct=off(v,AP3[code],'25 C',4)),what=what(v,OPEN,'1 to 3.3 ms' if short else '200 ms'),pins='GND RESET VCC')


F['leftovers/apx803'] = dict(maker='Diodes Incorporated',family='APX803',summary='Reset chip for one supply, {what}',revision='DS32131 Rev. 3 - 3',outputs=OPEN,pkg=dict(SOT23_DI,loc='p. 10 suggested pad layout'),
 rows='''hysteresis_mV|4|/40/|1|rising less falling threshold
tempco_ppm_C|4|/30/|1|of the threshold
vin_V|3|1.1//5.5|1|recommended
vin_abs_max_V|3|//6.0|1|absolute maximum
valid_output_V|7|1//|1|text: the output is a logic low above this supply|text
output_low_V|4|//0.3|1|1.2 mA, supply 0.2 V below the threshold
open_drain_leakage_uA|4|//1|1|supply 0.2 V above the threshold
supply_A|4|/30/|1e-6|supply 0.2 V above the threshold
supply_max_A|4|//40|1e-6|supply 0.2 V above the threshold, -40 to 85 C ambient
trip_delay_us|4|/20/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|4|/100/|1|depth below the threshold of trip_delay_us
ambient_max_C|3|-40//85|1|recommended
tj_max_C|3|-40//105|1|operating junction temperature
theta_ja_K_W|4|/201/|1|FR-4, 2 oz copper, minimum pads
theta_jc_K_W|4|/56/|1|junction to case, face not stated''',
 gaps=dict(threshold_V=TEMPCO,glitch_vs_overdrive=NO_DIP),notes=["The sheet marks the family NOT RECOMMENDED FOR NEW DESIGN and names APX803S in its place."],
 parts={m:apx803(m) for m in [f'APX803-{c}SAG-7' for c in AP3]+['APX803D-29SAG-7']})
AP8 = {**AP,'23':'2.22/2.25/2.28','29':'2.89/2.93/2.98','31':'3.03/3.08/3.13'}


def apx811(mpn):
    """APX811 - 29 U G - 7: 811 active low, 812 active high, threshold in 0.1 V."""
    limits = AP8[mpn[7:9]]
    v,out = limits.split('/')[1],PUSH if mpn[5]=='1' else HIGH
    return dict(rows=f"threshold_25C_V|4|{limits}|1|falling supply, 25 C\noutput_low_V|4|//0.4|1|3.2 mA, supply 0.2 V {'below' if out is PUSH else 'above'} the threshold|~",printed=mpn[:6]+'-XXUG-7',outputs=out,
                calc=dict(threshold_tolerance_pct=off(v,limits,'25 C',4)),what=what(v,out,'200 ms')+', manual reset')


F['lcsc/C110471'] = dict(maker='Diodes Incorporated',family='APX811, APX812',summary='Reset chip for one supply, {what}',revision='APX811/812 Rev. 2',
 pkg=dict(name='SOT-143',body_mm=[2.9,1.3,1.1],loc='p. 9 package information SOT143',nolands='The sheet names the pad layout document AP02001 of the maker and prints no land pattern.'),
 rows='''reset_timeout_ms|5|140/200/280|1|supply 0.2 V above the threshold, 25 C|~
vin_V|3|1.1//5.5|1|recommended
vin_abs_max_V|3|//7|1|absolute maximum
valid_output_V|7|1//|1|text: the output is valid above this supply|text
supply_A|4|/30/|1e-6|supply 0.2 V above the threshold
supply_max_A|4|//40|1e-6|supply 0.2 V above the threshold, -40 to 85 C ambient
trip_delay_us|4|/20/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|4|/100/|1|depth below the threshold of trip_delay_us
trip_delay_max_us|5|//25|1|supply from 0.2 V above to 0.2 V below the threshold, 25 C
mr_low_ratio|4|//0.3|1|of the supply: test condition of the pulse width
mr_high_ratio|4|0.7//|1|of the supply: test condition of the pulse width
mr_pulse_ns|4|100//|1|supply 0.2 V above the threshold
ambient_max_C|3|-40//85|1|recommended
theta_ja_K_W|4|/240/|1|FR-4 of 1 x 1 inch, 2 oz copper
theta_jc_K_W|4|/71/|1|junction to case, face not stated''',
 gaps=dict(threshold_V=TEMPCO.replace(' and a typical temperature coefficient (tempco_ppm_C)',''),hysteresis_mV=NO_HYST,tj_max_C='The sheet prints an ambient range, no junction temperature.',glitch_vs_overdrive=NO_DIP),
 parts={m:dict(apx811(m),pins='GND RESET MR VCC') for m in [f'APX811-{c}UG-7' for c in AP8]+[f'APX812-{c}UG-7' for c in ('46','44','31','29','26')]})

# Texas Instruments
G08 = dict(zip('01 09 12 125 15 18 19 25 30 33 50'.split(),'0.405 0.84 1.12 1.16 1.40 1.67 1.77 2.33 2.79 3.07 4.65'.split()))


def band(typ,pct,where,place):
    """threshold_V computed from the typical value and the printed accuracy."""
    v = float(typ)
    return dict(min=float(f'{v*(1-pct/100):.4g}'),typ=v,max=float(f'{v*(1+pct/100):.4g}')),f'falling, {where}; typical value and accuracy of {pct:g} %',place


def tps3808(mpn):
    """TPS3808 G 33 DBV R: threshold for a rail in 0.1 V, G01 adjustable."""
    code = mpn[8:-4]
    v,adjust = G08[code],code=='01'
    pct = 1.5 if not adjust and float(v)<=3.3 else 2
    q = dict(rows=f'threshold_tolerance_pct|6|/1/{pct:g}|1|-40 to 125 C junction|~' if pct==2 else 'threshold_tolerance_pct|6|/0.5/1.5|1|-40 to 125 C junction|~',
             calc=dict(threshold_V=band(v,pct,'-40 to 125 C junction','p. 3 table 4-1 and p. 6 accuracy')),what=what('adjustable, 0.405' if adjust else v,OPEN,'20 ms, 300 ms or set by a capacitor')+', manual reset')
    q['rows'] += '\nhysteresis_pct|6|/1.5/3|1|of the threshold' if adjust else '\nhysteresis_pct|6|/1/2.5|1|of the threshold'
    q['rows'] += '\nsense_current_nA|6|-25//25|1|sense pin at the threshold' if adjust else '\nsense_current_nA|6|/1.7/|1000|sense pin at 6.5 V'
    if adjust:
        q['equations'] = dict(threshold_setting=('VIT_rail = (1 + R1/R2)*VIT; VIT = 0.405 V','p. 11 figure 7-1','R1 from the rail to SENSE, R2 from SENSE to ground; 1 nF at SENSE in the figure'))
    return q


F['ti/tps3808'] = dict(maker='Texas Instruments',family='TPS3808',summary='Supervisor with a sense pin, {what}',outputs=OPEN,pkg='DBV6',pins='RESET GND MR CT SENSE VDD',
 rows='''reset_timeout_ms|7|12/20/28|1|CT open
reset_timeout_long_ms|7|180/300/420|1|CT to VDD through 40 to 200 kohm
vin_V|6|1.7//6.5|1|-40 to 125 C junction; from 1.65 V at 0 to 85 C
vin_abs_max_V|5|//7|1|absolute maximum
valid_output_V|6|//0.8|1|15 uA; the output is low from this supply on
output_low_V|6|//0.4|1|1 mA, supply 1.8 to 6.5 V
open_drain_leakage_uA|6|//300|0.001|6.5 V
supply_A|6|/2.4/5|1e-6|3.3 V, output released, CT and MR open|~
supply_max_A|6|//6|1e-6|6.5 V, output released, CT and MR open|~
reset_pulse_us|7|/20/|1|sense pin from 1.05 to 0.95 x threshold
trip_delay_us|7|/20/|1|sense pin from 1.05 to 0.95 x threshold
sense_V|5|0//6.5|1|recommended
sense_abs_max_V|5|//7|1|absolute maximum|~
mr_low_ratio|6|//0.3|1|of the supply
mr_high_ratio|6|0.7//|1|of the supply
mr_pulse_ns|7|/0.001/|1000|
mr_pullup_kohm|6|70/90/|1|
theta_ja_K_W|5|/180.9/|1|
theta_jc_top_K_W|5|/117.8/|1|
tj_abs_max_C|5|-40//150|1|absolute maximum; the sheet takes the junction as warm as the air'''.replace('mr_pulse_ns|7|/0.001/|1000|','mr_pulse_ns|7|/0.001/|1000|MR from 0.7 to 0.3 x supply'),
 calc=dict(reset_pulse_at_pct=(dict(typ=5),'0.95 x threshold','p. 7 switching characteristics'),tj_max_C=(dict(min=-40,max=125),'range of the characteristics','p. 6 electrical characteristics')),
 figures=[(15,0,(20,3.47),'glitch_vs_overdrive','overdrive_pct','duration_us',1,1,'typical, 25 C, 3.3 V; a longer dip at the sense pin resets','Figure 8-2',dict(strokes=.8))],
 equations=dict(timeout_setting=('CT_nF = (tD_s - 0.5e-3)*175','p. 11 equation 1','CT of 100 pF or more; 180 nF gives 1.03 s typical in the table of p. 7')),
 gaps=dict(ambient_max_C='The sheet gives the range for the junction and takes the ambient as equal to it.'),
 parts={m:tps3808(m) for m in [f'TPS3808G{c}DBVR' for c in G08]})
G39 = {'A09':('0.874/0.9/0.914',54),'G12':('1.073/1.1/1.117',11),'E16':('1.482/1.52/1.543',15),'G18':('1.628/1.67/1.695',17),'G25':('2.267/2.325/2.360',23),
       'L30':('2.564/2.63/2.669',26),'K33':('2.857/2.93/2.974',29),'G33':('3.003/3.08/3.126',31),'K50':('4.271/4.38/4.446',44)}
DQN = dict(name='X2SON-4 (DQN0004A)',body_mm=[1,1,.4],loc='p. 33 land pattern DQN0004A',
           nolands='p. 33: four lands with a cut corner around a pad turned by 45 degrees; rectangles along the axes do not describe it.')


def tps3839(mpn):
    """TPS3839 K33 DBZ R, TPS3831 (with manual reset) K33 DQN R."""
    limits,h = G39[mpn[7:10]]
    v,mr = limits.split('/')[1],mpn[6]=='1'
    q = dict(rows=f'threshold_V|7|{limits}|1|falling supply, {COLD}\nhysteresis_mV|7|/{h}/|1|',calc=dict(threshold_tolerance_pct=off(v,limits,COLD,7,'negative-going threshold')),what=what(v,PUSH,'200 ms')+', manual reset'*mr)
    q['rows'] = q['rows'].replace(f'/{h}/|1|',f'/{h}/|1|25 C')
    if mpn[10:13]=='DBZ':
        q.update(pkg='DBZ',pins='GND RESET VDD')
        q['rows'] += '\ntheta_ja_K_W|6|/346.6/|1|DBZ\ntheta_jc_top_K_W|6|/124.4/|1|DBZ'
    else:
        q.update(pkg=DQN,pins='1=RESET;2=MR;3=GND;4=VDD;PAD=thermal pad' if mr else '1=RESET;2=GND;3=GND;4=VDD;PAD=thermal pad')
        q['rows'] += '\ntheta_ja_K_W|6|/216.1/|1|DQN\ntheta_jc_top_K_W|6|/161.7/|1|DQN\ntheta_jc_K_W|6|/123.0/|1|DQN, to the pad'
    if mr:
        q['rows'] += '\nmr_low_ratio|7|//0.3|1|of the supply; p. 7 prints it under MIN, the text of p. 12 calls 0.3 x supply a logic low\nmr_high_ratio|7|0.7//|1|of the supply; p. 7 prints it under MAX\nmr_pullup_kohm|7|10/20/30|1|to the supply\nmr_delay_ns|8|/46/|1|from MR low to the output low'
        q['gaps'] = dict(mr_pulse_ns='The sheet gives the delay from MR to the output (mr_delay_ns), no shortest pulse.')
    return q


F['ti/tps3839'] = dict(maker='Texas Instruments',family='TPS3831, TPS3839',summary='Supervisor with 150 nA supply current, {what}',outputs=PUSH,
 rows='''reset_timeout_ms|8|120/200/350|1|-40 to 85 C ambient
vin_V|6|0.9//6.5|1|recommended
vin_abs_max_V|6|//7|1|absolute maximum
valid_output_V|7|//0.6|1|1 uA|~
output_low_V|7|//0.4|1|2 mA, 2.8 to 6.5 V
supply_A|7|/150/500|1e-9|output not connected
supply_max_A|7|//500|1e-9|output not connected
trip_delay_us|8|/20/|1|falling supply; depth not stated
ambient_max_C|6|-40//85|1|operating ambient temperature''',
 figures=[(12,0,(16,25),'glitch_vs_overdrive','overdrive_pct','duration_us',1,1,'typical; a dip above the line resets. The line rises again from 5 %: a deeper dip needs longer','Figure 13')],
 gaps=dict(tj_max_C='The sheet prints an ambient range and takes the junction as equal to it.'),
 parts={m:tps3839(m) for m in [f'TPS3839{c}DBZR' for c in G39]+['TPS3831G33DQNR','TPS3831K33DQNR']})


def tps3840(mpn):
    """TPS3840 PL 30 DBV R: output, threshold in 0.1 V."""
    kind,v = mpn[7:9],f'{int(mpn[9:11])/10:.1f}'
    out = dict(PL=PUSH,PH=HIGH,DL=OPEN)[kind]
    q = dict(calc=dict(threshold_V=band(v,1.5,'-40 to 125 C','p. 30 table 9-2 and p. 6 accuracy' if float(v)<=4.2 else 'p. 31 table 9-2 and p. 6 accuracy')),what=what(v,out,'50 us or set by a capacitor')+', manual reset',outputs=out)
    q['rows'] = ('hysteresis_mV|6|75/100/125|1|threshold of 1.6 to 3.0 V' if float(v)<=3 else 'hysteresis_mV|6|175/200/225|1|threshold of 3.1 to 4.9 V')
    q['rows'] += '\nvalid_output_V|6|//{}|0.001|{}'.format(*dict(PL=(300,'200 nA; output low from this supply on'),PH=(950,'500 nA; output high from this supply on'),DL=(950,'5.6 uA; output low from this supply on'))[kind])
    if kind=='DL':
        q['rows'] += '\nopen_drain_leakage_uA|7|//90|0.001|5.5 V'
    if mpn[7:11]=='PL28':
        q['figures'] = [(14,5,(47.5,15.02),'glitch_vs_overdrive','overdrive_pct','duration_us',1,1,'typical, 25 C; longest dip that gives no reset','Figure 6-32')]
        q['ambiguities'] = [('figure','glitch_us glitch_vs_overdrive','the table prints 10 us at 5 % below the threshold, Figure 6-32 about 19 us','both as printed; the evaluator takes the curve')]
    else:
        q['gaps'] = dict(glitch_vs_overdrive='Figure 6-32 is measured on TPS3840PL28 alone; the table gives one point, glitch_us.')
    return q


F['ti/tps3840'] = dict(maker='Texas Instruments',family='TPS3840',summary='Supervisor for supplies to 10 V with 300 nA supply current, {what}',pkg='DBV5',pins='RESET VDD GND MR CT',
 rows='''threshold_tolerance_pct|6|/1/1.5|1|-40 to 125 C
reset_timeout_ms|7|//50|0.001|CT open
reset_timeout_10nF_ms|7|/6.2/|1|10 nF at CT
vin_V|6|1.5//10|1|-40 to 125 C
vin_abs_max_V|5|//12|1|absolute maximum
output_low_V|6|//200|0.001|2 mA, supply 1.5 to 5 V
supply_A|6|/300/700|1e-9|supply above the threshold and hysteresis, -40 to 125 C
supply_max_A|6|//700|1e-9|supply above the threshold and hysteresis, -40 to 125 C
glitch_us|7|/10/|1|longest dip that gives no reset
glitch_at_pct|7|/5/|1|depth below the threshold
trip_delay_us|7|/15/30|1|to 10 % below the threshold
startup_delay_us|7|100/220/350|1|from a supply below 1.5 V to the release, CT open; a capacitor at CT adds its time-out
mr_low_V|6|//600|0.001|
mr_high_ratio|6|0.7//|1|of the supply
mr_pulse_ns|7|/300/|1|
mr_pullup_kohm|6|/100/|1|
timeout_resistance_kohm|6|350/500/650|1|inside the CT pin
tj_max_C|5|-40//125|1|recommended
tj_abs_max_C|5|//150|1|absolute maximum
theta_ja_K_W|5|/187.5/|1|
theta_jc_top_K_W|5|/109.2/|1|'''.replace('0.001|\n','0.001|supply 1.5 to 10 V\n').replace('/300/|1|\n','/300/|1|supply 1.5 to 10 V\n').replace('/100/|1|\n','/100/|1|to the supply\n').replace('/187.5/|1|','/187.5/|1|DBV').replace('/109.2/|1|','/109.2/|1|DBV'),
 equations=dict(timeout_setting=('tD_s = 618937*CT_F + 50e-6','p. 18 equation 4','10 nF gives 6.24 ms (table: 6.2 ms); limits: tD_min = 1.022*RCT_min*CT_min, tD_max = 1.347*RCT_max*CT_max plus the time without a capacitor (equations 6 and 7); 10 uF at most')),
 gaps=dict(ambient_max_C='The sheet gives the range for the junction and takes it as equal to the ambient.'),
 parts={m:tps3840(m) for m in [f'TPS3840{c}DBVR' for c in 'PL16 PL18 PL25 PL27 PL28 PL29 PL30 PL31 PL43 PL45 DL16 DL20 DL25 DL27 DL28 DL29 DL30 DL31 DL44 DL45 PH27 PH30 PH45'.split()]})
E03 = {'17':'1.7','18':'1.8','22':'2.25','24':'2.4','26':'2.64','29':'2.93','30':'3.08','42':'4.2','43':'4.38','45':'4.55','46':'4.63'}
E03_TIME = {'A':('130/200/270','1','200 ms'),'B':('/40/80','0.001','40 us'),'C':('6.5/10/13.5','1','10 ms'),'D':('33/50/67','1','50 ms'),'F':('260/400/540','1','400 ms')}


def tlv803e(mpn):
    """TLV803 E A 29 [R|V] DBZ R: output, time-out, threshold, pin order."""
    out = {'3':OPEN,'9':PUSH}.get(mpn[5]) or HIGH
    v,(t,f,said),order = E03[mpn[8:10]],E03_TIME[mpn[7]],mpn[10:-4]
    q = dict(calc=dict(threshold_V=band(v,2,'-40 to 125 C ambient','p. 26 table 12-1 and p. 8 accuracy')),outputs=out,what=what(v,out,said),
             pins={'':'GND RESET VDD','R':'RESET GND VDD','V':'RESET VDD GND'}[order],rows=f'reset_timeout_ms|9|{t}|{f}|from 10 % below to 10 % above the threshold')
    q['rows'] += '\nvalid_output_V|8|//{}|0.001|15 uA'.format(900 if out is HIGH else 700)
    q['rows'] += '\noutput_low_V|8|//300|0.001|'+('2 mA, 6 V' if out is HIGH else '0.5 mA, supply 1.7 V' if float(v)<3.3 else '2 mA, supply 3.3 V')+'\nopen_drain_leakage_uA|8|/100/350|0.001|6 V'*(out is OPEN)
    curve = {'TLV803EA29':(14,6,(30,5.001),'Figure 7-26'),'TLV809EA29':(15,0,(30,5.3),'Figure 7-27')}.get(mpn[:10])
    if curve:
        q['figures'] = [(*curve[:3],'glitch_vs_overdrive','overdrive_pct','duration_us',1,1,'typical, 25 C; longest dip that gives no reset',curve[3])]
        q['ambiguities'] = [('figure','glitch_us glitch_vs_overdrive','the table prints 10 us at 5 % below the threshold, the figure 12 to 13 us','both as printed; the evaluator takes the curve')]
    else:
        q['gaps'] = dict(glitch_vs_overdrive='Figures 7-26 and 7-27 are of TLV803EA29 and TLV809EA29 alone; the table gives one point, glitch_us.')
    return q


F['ti/tlv803e'] = dict(maker='Texas Instruments',family='TLV803E, TLV809E, TLV810E',summary='Reset chip for one supply, {what}',pkg='DBZ',
 rows='''threshold_tolerance_pct|8|/0.5/2|1|-40 to 125 C ambient
hysteresis_pct|8|0.9/1.2/1.5|1|of the threshold
vin_V|8|1.7//6|1|-40 to 125 C ambient
vin_abs_max_V|6|//6.5|1|absolute maximum
supply_A|8|/0.25/1|1e-6|3.3 V, above the threshold
supply_max_A|8|//1.2|1e-6|6 V, above the threshold
glitch_us|9|/10/|1|longest dip that gives no reset
glitch_at_pct|9|/5/|1|depth below the threshold
trip_delay_us|9|/30/50|1|from 30 % above to 10 % below the threshold
tj_max_C|6|-40//125|1|recommended
ambient_max_C|6|-40//125|1|absolute maximum
theta_ja_K_W|7|/254.8/|1|DBZ
theta_jc_top_K_W|7|/150.5/|1|DBZ''',
 parts={m:tlv803e(m) for m in 'TLV803EA22DBZR TLV803EA26DBZR TLV803EA29DBZR TLV803EA29RDBZR TLV803EA29VDBZR TLV803EA30DBZR TLV803EA42RDBZR TLV803EA43DBZR TLV803EB29DBZR TLV803EC29DBZR TLV803EC30DBZR '
        'TLV803EC43DBZR TLV803ED29DBZR TLV803EF26DBZR TLV803EF29DBZR TLV809EA17DBZR TLV809EA22DBZR TLV809EA26DBZR TLV809EA29DBZR TLV809EA30DBZR TLV809EA43DBZR TLV809EA45DBZR TLV809EA46DBZR TLV809EC26DBZR '
        'TLV809ED29DBZR TLV809EF30DBZR TLV810EA29DBZR'.split()})
OLD = {'Z':('2.20/2.25/2.30',30),'R':('2.58/2.64/2.70',35),'S':('2.87/2.93/2.99',40),'M':('4.28/4.38/4.48',60)}


def tlv803(mpn):
    limits,h = OLD[mpn[6]]
    v = limits.split('/')[1]
    return dict(rows=f'threshold_V|6|{limits}|1|falling supply, -40 to 125 C junction\nhysteresis_mV|6|/{h}/|1|25 C',calc=dict(threshold_tolerance_pct=off(v,limits,'-40 to 125 C junction',6)),what=what(v,OPEN,'200 ms'),
                pins={'0':'GND RESET VDD','5':'RESET GND VDD','6':'RESET VDD GND'}[mpn[4]])


F['ti/tlv803'] = dict(maker='Texas Instruments',family='TLV803, TLV853, TLV863',summary='Reset chip for one supply, {what}',outputs=OPEN,pkg='DBZ',
 rows='''reset_timeout_ms|6|120/200/280|1|supply 0.2 V above the threshold
vin_V|5|1.1//6|1|recommended
vin_abs_max_V|5|//6.5|1|absolute maximum
valid_output_V|6|1.1//|1|50 uA; the lowest supply at which the output is valid
output_low_V|6|//0.4|1|2 mA, 3.3 V
open_drain_leakage_uA|6|//350|0.001|6 V
supply_A|6|/9/15|1e-6|2 V, output unconnected
supply_max_A|6|/20/30|1e-6|6 V, output unconnected
reset_pulse_us|6|/10/|1|supply from 1.08 to 0.92 x threshold
tj_max_C|5|-40//125|1|recommended
theta_ja_K_W|5|/328.5/|1|DBZ
theta_jc_top_K_W|5|/135.4/|1|DBZ''',
 calc=dict(reset_pulse_at_pct=(dict(typ=8),'0.92 x threshold','p. 6 switching characteristics')),
 gaps=dict(ambient_max_C='The sheet gives the range for the junction.',trip_delay_us='The sheet gives the shortest dip that resets (reset_pulse_us), no delay to the output.',
           glitch_vs_overdrive='The sheet draws no curve; it gives one point, reset_pulse_us.'),
 parts={m:tlv803(m) for m in 'TLV803ZDBZR TLV803RDBZR TLV803SDBZR TLV803MDBZR TLV853MDBZR TLV863MDBZR'.split()})
OLD9 = {'J25':('2.20/2.25/2.30',30),'L30':('2.58/2.64/2.70',35),'K33':('2.87/2.93/2.99',40),'I50':('4.45/4.55/4.65',60)}


def tlv809(mpn):
    limits,h = OLD9[mpn[6:9]]
    v = limits.split('/')[1]
    small = mpn[9:12]=='DBZ'
    return dict(rows=f"threshold_V|6|{limits}|1|falling supply, {COLD}\nhysteresis_mV|6|/{h}/|1|-40 to 85 C ambient\ntheta_ja_K_W|5|/{'286.9' if small else '242.1'}/|1|{mpn[9:12]}\ntheta_jc_top_K_W|5|/{'105.6' if small else '213.0'}/|1|{mpn[9:12]}",
                calc=dict(threshold_tolerance_pct=off(v,limits,COLD,6)),what=what(v,PUSH,'200 ms'),pkg='DBZ' if small else 'DBV3')


F['ti/tlv809'] = dict(maker='Texas Instruments',family='TLV809',summary='Reset chip for one supply, {what}',outputs=PUSH,pins='GND RESET VDD',
 rows='''reset_timeout_ms|6|120/200/280|1|supply 0.2 V above the threshold, 25 C
vin_V|5|2//6|1|recommended
vin_abs_max_V|5|//6.5|1|absolute maximum
valid_output_V|6|1.1//|1|50 uA; the lowest supply at which the output is valid
output_low_V|6|//0.4|1|2 mA, 3.3 V
supply_A|6|/9/12|1e-6|2 V, output unconnected
supply_max_A|6|/20/25|1e-6|6 V, output unconnected
reset_pulse_us|6|10//|1|supply from 0.2 V above to 0.2 V below the threshold
trip_delay_us|6|/10/|1|from 0.2 V above to 0.2 V below the threshold, 25 C
ambient_max_C|5|-40//85|1|recommended''',
 calc=dict(reset_pulse_at_mV=(dict(typ=200),'0.2 V below the threshold','p. 6 timing requirements')),
 gaps=dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',glitch_vs_overdrive='The sheet draws no curve; it gives one point, reset_pulse_us.'),
 parts={m:tlv809(m) for m in [f'TLV809{c}DBZR' for c in OLD9]+['TLV809K33DBVR']})
W20 = {'25':('2.20/2.25/2.30',30),'30':('2.57/2.63/2.69',30),'33':('2.86/2.93/3.00',30),'50':('4.46/4.55/4.64',50)}
W20_PINS = {'3820':'RESET GND MR WDI VDD','3823':'RESET GND MR WDI VDD','3828':'RESET GND MR WDI VDD','3824':'RESET GND RESET_HIGH WDI VDD','3825':'RESET GND RESET_HIGH MR VDD'}


def tps382(mpn):
    """TPS3823 [A] - 33 DBV R."""
    kind,auto = mpn[3:7],mpn[7]=='A'
    limits,h = ('2.83/2.93/3.00',30) if auto else W20[mpn.split('-')[1][:2]]
    v,where = limits.split('/')[1],'-40 to 125 C ambient' if auto else COLD
    p,out = 7 if auto else 6,OPEN if kind=='3828' else PUSH
    slow = kind=='3820'
    q = dict(outputs=out+(output('push-pull','high','RESET_HIGH') if kind in ('3824','3825') else []),calc=dict(threshold_tolerance_pct=off(v,limits,where,p)),pins=W20_PINS[kind],
             what=what(v,out,'25 ms' if slow else '200 ms')+dict(zip(('3824','3825'),(', active high output, watchdog',', active high output, manual reset'))).get(kind,', manual reset, watchdog'))
    q['rows'] = f"""threshold_V|{p}|{limits}|1|falling supply, {where}
hysteresis_mV|{p}|/{h}/|1|{where}|~
reset_timeout_ms|8|{'15/25/37' if slow else '120/200/300'}|1|supply 0.2 V above the threshold, 25 C
valid_output_V|{p}|//0.9|1|20 uA|~
output_low_V|{p}|{'//0.45|1|1.2 mA' if auto else '//0.4|1|3 mA' if v=='4.55' else '//0.4|1|1.2 mA' if v!='2.25' else '//0.4|1|1 mA'}, supply 0.2 V below the threshold|~
ambient_max_C|5|-40//{125 if auto else 85}|1|recommended"""
    q['gaps'] = {}
    if 'MR' in q['pins']:
        q['rows'] += '\nmr_low_ratio|5|//0.3|1|of the supply\nmr_high_ratio|5|0.7//|1|of the supply\nmr_pullup_kohm|7|/90/|1|to the supply\nmr_pulse_ns|8|1//|1000|supply 0.2 V above the threshold'
    if 'WDI' in q['pins']:
        q['rows'] += f"\nwatchdog_timeout_ms|8|{'112/200/300|1' if slow else '0.9/1.6/2.5|1000'}|supply 0.2 V above the threshold, 25 C|~\nwatchdog_pulse_ns|8|100//|1|at WDI"
    if out is OPEN:
        q['gaps']['open_drain_leakage_uA'] = 'The sheet prints no leakage current of the open-drain output.'
    return q


F['ti/tps3820'] = dict(maker='Texas Instruments',family='TPS3820, TPS3823, TPS3824, TPS3825, TPS3828',summary='Reset chip for one supply, {what}',pkg='DBV5',
 rows='''vin_V|5|1.1//5.5|1|recommended
vin_abs_max_V|5|//6|1|absolute maximum
supply_A|7|/15/25|1e-6|WDI, MR and outputs unconnected
supply_max_A|7|//25|1e-6|WDI, MR and outputs unconnected
reset_pulse_us|8|6//|1|supply from 0.2 V above to 0.2 V below the threshold, 25 C
trip_delay_us|8|//25|1|from 0.2 V above to 0.2 V below the threshold, 25 C
theta_ja_K_W|5|/185/|1|DBV
theta_jc_top_K_W|5|/83.3/|1|DBV''',
 calc=dict(reset_pulse_at_mV=(dict(typ=200),'0.2 V below the threshold','p. 8 timing requirements')),
 gaps=dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',glitch_vs_overdrive='The sheet draws no curve; it gives one point, reset_pulse_us.'),
 parts={m:tps382(m) for m in 'TPS3820-33DBVR TPS3820-50DBVR TPS3823-25DBVR TPS3823-30DBVR TPS3823-33DBVR TPS3823-50DBVR TPS3823A-33DBVR TPS3824-25DBVR TPS3824-30DBVR TPS3824-33DBVR TPS3824-50DBVR '
        'TPS3825-33DBVR TPS3825-50DBVR TPS3828-33DBVR TPS3828-50DBVR'.split()})


def tlv840(mpn):
    """TLV840 MA DL 30 DBV R: pins (N none, C time-out, M manual reset and time-out), time-out, output, threshold in 0.1 V."""
    feature,time,kind,v = mpn[6],mpn[7],mpn[8:10],f'{int(mpn[10:12])/10:.1f}'
    pct,out = 2.5 if float(v)<1.75 else 2,dict(DL=OPEN,PL=PUSH)[kind]
    if time!='A':
        raise ValueError(f'{mpn}: the sheet gives limits of the time-out for the option A alone')
    q = dict(calc=dict(threshold_V=band(v,pct,'-40 to 125 C ambient','p. 20 table 12-1 and p. 6 accuracy')),outputs=out,what=what(v,out,'40 us' if feature=='N' else '40 us or set by a capacitor')+', manual reset'*(feature=='M'),
             pins='RESET VDD GND '+dict(N='NC NC',C='NC CT',M='MR CT')[feature],printed='TLV840'+mpn[6:12]+'DBVR')
    q['rows'] = f"threshold_tolerance_pct|6|/0.5/{pct:g}|1|-40 to 125 C ambient, threshold {'0.8 to 1.7' if pct==2.5 else '1.8 to 5.4'} V"
    q['rows'] += '\noutput_low_V|6|//300|0.001|'+('15 uA, supply 0.7 V' if float(v)<=1.5 else '0.5 mA, supply 1.5 V' if float(v)<=3.3 else '2 mA, supply 3.3 V')+'|~'
    q['rows'] += '\nopen_drain_leakage_uA|6|/10/350|0.001|6 V'*(kind=='DL')
    if feature!='N':
        q['equations'] = dict(timeout_setting=('tD_s = 618937*CT_F + 80e-6','p. 10 equation 3','10 nF gives 6.27 ms (table: 6.2 ms); the sheet writes the capacitor in farads here and in microfarads beside equation 4'))
        q['rows'] += '\nreset_timeout_10nF_ms|7|/6.2/|1|10 nF at CT\ntimeout_resistance_kohm|6|/500/|1|inside the CT pin'
    if feature=='M':
        q['rows'] += '\nmr_low_ratio|6|//0.3|1|of the supply\nmr_high_ratio|6|0.7//|1|of the supply\nmr_pullup_kohm|6|/100/|1|to the supply\nmr_pulse_ns|7|/500/|1|supply 0.7 to 6 V'
    return q


F['ti/tlv840'] = dict(maker='Texas Instruments',family='TLV840',summary='Supervisor with 120 nA supply current, {what}',pkg='DBV5',
 rows='''hysteresis_pct|6|2.5/5/7|1|of the threshold
reset_timeout_ms|7|/40/80|0.001|option A; CT open or absent
vin_V|6|0.7//6|1|-40 to 125 C ambient
vin_abs_max_V|5|//6.5|1|absolute maximum
valid_output_V|6|//700|0.001|15 uA|~
supply_A|6|/0.15/1.2|1e-6|6 V, -40 to 125 C ambient
supply_max_A|6|//1.2|1e-6|6 V, -40 to 125 C ambient
glitch_us|7|/10/|1|longest dip that gives no reset
glitch_at_pct|7|/5/|1|depth below the threshold
trip_delay_us|7|/30/50|1|from 10 % above to 10 % below the threshold
ambient_max_C|5|-40//125|1|recommended
theta_ja_K_W|5|/193.5/|1|DBV
theta_jc_top_K_W|5|/117.9/|1|DBV''',
 gaps=dict(tj_max_C='The sheet gives an ambient range and takes the junction as equal to it.',glitch_vs_overdrive='The sheet draws no curve of the threshold; it gives one point, glitch_us.'),
 parts={m:tlv840(m) for m in [f'TLV840{c}DBVR' for c in 'MADL08 MADL10 MADL13 MADL29 MADL30 MADL52 CADL11 CADL14 CADL28 CADL29 CADL40 NADL20 NADL33 NADL46 NAPL50'.split()]})
LM = {'4.63':('4.50//4.75','4.56/4.63/4.70','4.40//4.86'),'4.38':('4.25//4.50','4.31/4.38/4.45','4.16//4.56'),'3.08':('3.00//3.15','3.04/3.08/3.11','2.92//3.23'),
      '2.93':('2.85//3.00','2.89/2.93/2.96','2.78//3.08'),'2.63':('2.55//2.70','2.59/2.63/2.66','2.50//2.76')}


def lm809(mpn):
    v = mpn.split('-')[1][:4]
    out,big = PUSH if mpn[4]=='9' else HIGH,v[0]=='4'
    rows,calc = threshold(5,v,*LM[v])
    return dict(rows=rows+f"output_low_V|5|{'//0.4|1|3.2' if big else '//0.3|1|1.2'} mA, supply at the {'highest' if out is HIGH else 'lowest'} threshold\n"
                +('supply_A|4|/18/60|1e-6' if big else 'supply_A|4|/15/50|1e-6')+f"|supply below {'5.5' if big else '3.6'} V, {COLD}"+('\nvalid_output_V|5|1.8//|1|0.15 mA; supply above 1.8 V' if out is HIGH else '')+('\nglitch_us|8|/20/|1|text, for thresholds of 4.63 and 4.38 V: a shorter dip gives no reset as a rule|text\nglitch_at_mV|8|/100/|1|depth below the threshold, text|text' if big else ''),calc=calc,outputs=out,what=what(v,out,'240 ms'))


F['ti/lm809'] = dict(maker='Texas Instruments',family='LM809, LM810',summary='Reset chip for one supply, {what}',pkg='DBZ',pins='GND RESET VCC',
 rows='''reset_timeout_ms|5|140/240/560|1|-40 to 85 C ambient
reset_timeout_hot_ms|5|100//840|1|85 to 105 C ambient
tempco_ppm_C|5|/30/|1|of the threshold
vin_V|4|1.2//5.5|1|-40 to 105 C ambient; from 1.0 V at 0 to 70 C
vin_abs_max_V|4|//6|1|absolute maximum
valid_output_V|5|1//|1|50 uA; supply above 1 V|~
supply_max_A|4|//100|1e-6|85 to 105 C ambient
trip_delay_us|5|/20/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|5|/100/|1|depth below the threshold of trip_delay_us
ambient_max_C|4|-40//105|1|absolute maximum; the characteristics reach as far
tj_abs_max_C|4|//125|1|absolute maximum
theta_ja_K_W|4|/252.0/|1|DBZ
theta_jc_top_K_W|4|/113.3/|1|DBZ''',
 calc=dict(reset_timeout_to_C=(dict(max=85),'above it reset_timeout_hot_ms holds','p. 5 reset timeout period')),
 gaps=dict(hysteresis_mV=NO_HYST,tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',glitch_vs_overdrive='Figure 8 (p. 8) is a picture without readable lines.'),
 parts={m:lm809(m) for m in 'LM809M3X-4.63/NOPB LM809M3X-4.38/NOPB LM809M3X-3.08/NOPB LM809M3X-2.93/NOPB LM809M3X-2.63/NOPB LM810M3X-4.63/NOPB'.split()})


# STMicroelectronics: a copy of the maker's sheet kept by LCSC
STM = {'L':('4.50//4.75','4.56/4.63/4.70'),'M':('4.25//4.50','4.31/4.38/4.45'),'T':('3.00//3.15','3.04/3.08/3.11'),'S':('2.85//3.00','2.89/2.93/2.96'),'R':('2.55//2.70','2.59/2.63/2.66')}


def stm(mpn):
    """STM809 S WX 6 F: threshold letter, SOT23-3; STM811 S W1 6 F: SOT143-4 with a manual reset."""
    limits,room = STM[mpn[6]]
    v,big,mr = room.split('/')[1],mpn[6] in 'LM',mpn[5]=='1'
    rows,calc = threshold(14,v,limits,room)
    rows += f"trip_delay_us|14|/{40 if big else 20}/|1|supply from the threshold to 100 mV below it\noutput_low_V|14|{'//0.4|1|3.2' if big else '//0.3|1|1.2'} mA, supply at the lowest threshold"
    if mr:
        rows += '\nmr_pulse_ns|15|10//|1000|\nmr_pullup_kohm|15|10/20/30|1|to the supply'.replace('1000|\n','1000|-40 to 85 C ambient\n')
        rows += '\nmr_low_V|14|//0.8|1|supply above the highest threshold\nmr_high_V|14|2.2//|1|supply above the highest threshold' if big else '\nmr_low_ratio|14|//0.25|1|of the supply\nmr_high_ratio|14|0.7//|1|of the supply'
    rows += '\nsupply_A|14|/7/15|1e-6|supply below 5.5 V\nsupply_max_A|14|//15|1e-6|supply below 5.5 V' if big else '\nsupply_A|14|/5.5/10|1e-6|supply below 3.6 V\nsupply_max_A|14|//10|1e-6|supply below 3.6 V'
    at = [(2.23,111.37),(7.06,64.15),(14.14,51.72),(31.62,38.67),(70.71,25.77),(141.29,13.1),(447.22,6.47)] if big else [(2.2,399.89),(6.82,151.47),(14.01,89.18),(31.55,55.66),(70.65,32.91),(141.16,18.48),(447.22,11.27)]
    return dict(rows=rows,calc=calc,what=what(v,PUSH,'210 ms')+', manual reset'*mr,printed='STM8XX'+mpn[6],pins='VSS RST MR VCC' if mr else 'VSS RST VCC',outputs=output('push-pull',pin='RST'),
                pkg=dict(name='SOT143-4',body_mm=[2.92,1.3,1.12],loc='p. 17 table 7',nolands='The sheet gives the outline, no land pattern.') if mr else
                dict(name='SOT23-3',body_mm=[2.92,1.3,1.12],loc='p. 16 table 6',nolands='The sheet gives the outline, no land pattern.'),
                figures=[(11,1,at,'glitch_vs_overdrive','overdrive_mV','duration_us',1,1,'typical, 25 C; longest dip that gives no reset',f"Figure 12, line {'L/M' if big else 'R/S/T'}",dict(crossing=True,tol=.03))])


F['lcsc/C81522'] = dict(maker='STMicroelectronics',family='STM809, STM811',summary='Reset chip for one supply, {what}',revision='Doc ID 9873 Rev 5',
 rows='''reset_timeout_ms|15|140/210/280|1|-40 to 85 C ambient
vin_V|14|1.2//5.5|1|-40 to 85 C ambient; from 1.0 V at 0 to 70 C
vin_abs_max_V|12|//7.0|1|absolute maximum
valid_output_V|14|1.0//|1|50 uA; supply above 1.0 V
trip_delay_at_mV|14|/100/|1|depth below the threshold of trip_delay_us
ambient_max_C|13|-40//85|1|operating''',
 gaps=dict(hysteresis_mV=NO_HYST,tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet gives a power dissipation of 320 mW, no thermal resistance.'),
 parts={m:stm(m) for m in [f'STM809{c}WX6F' for c in STM]+[f'STM811{c}W16F' for c in STM]})

# Microchip: copies of the maker's sheets kept by LCSC
M13 = {'270':'2.55/2.625/2.7','300':'2.85/2.925/3.0','315':'3.0/3.075/3.15','450':'4.25/4.375/4.50','460':'4.35/4.475/4.60','475':'4.50/4.625/4.75','485':'4.60/4.725/4.85'}
SOT23_MC = dict(name='SOT-23 (TT)',body_mm=[2.92,1.3,1.12],loc='p. 8 drawing C04-104',nolands='The sheet gives the outline, no land pattern.')


def mcp130(mpn):
    """MCP130 T - 475 I / TT: the number is close to the upper limit of the threshold, not the typical value."""
    code = mpn.split('-')[1][:3]
    v,out = M13[code].split('/')[1],output('open drain with pull-up' if mpn[4]=='3' else 'open drain',pin='RST')
    q = dict(rows=f"threshold_V|2|{M13[code]}|1|falling supply, {COLD}\noutput_low_V|2|{'//0.4|1|3.2' if int(code)<400 else '//0.6|1|8.5'} mA, supply at the lowest threshold|~",outputs=out,
             calc=dict(threshold_tolerance_pct=off(v,M13[code],COLD,2,'VDD trip point')),what=what(v,out,'350 ms'),printed='MCP1X0-'+code)
    q['rows'] += '\noutput_pullup_kohm|2|/5/|1|inside, to the supply' if mpn[4]=='3' else '\nopen_drain_leakage_uA|2|/1/|1|'+COLD
    return q


F['lcsc/C625194'] = dict(maker='Microchip',family='MCP120, MCP130',summary='Reset chip for one supply, {what}',revision='DS11184D',pins='RST VDD VSS',pkg=SOT23_MC,
 rows='''hysteresis_mV|2|/50/|1|25 C, 5.0 V
reset_timeout_ms|2|150/350/700|1|-40 to 85 C ambient
vin_V|2|1.0//5.5|1|-40 to 85 C ambient
vin_abs_max_V|2|//7.0|1|absolute maximum
valid_output_V|2|1.0//|1|supply for a defined output
supply_A|2|/45/60|1e-6|5.5 V, no load
supply_max_A|2|//60|1e-6|5.5 V, no load
trip_delay_us|2|/10/|1|from 250 mV above the highest to 250 mV below the lowest threshold
ambient_max_C|2|-40//85|1|industrial range''',
 gaps=dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet prints no thermal resistance.',glitch_vs_overdrive='Figure 2-2 (p. 4) names no threshold voltage and is a small sketch without grid lines to read it by.'),
 parts={m:mcp130(m) for m in 'MCP130T-270I/TT MCP130T-300I/TT MCP130T-315I/TT MCP130T-450I/TT MCP130T-460I/TT MCP130T-475I/TT MCP130T-485I/TT MCP120T-300I/TT MCP120T-315I/TT MCP120T-450I/TT MCP120T-475I/TT'.split()})
M11 = {'195':('1.853/1.900/1.948','1.872/1.900/1.929','0.019//0.114'),'240':('2.262/2.320/2.378','2.285/2.320/2.355','0.023//0.139'),'270':('2.564/2.630/2.696','2.591/2.630/2.670','0.026//0.158'),
       '290':('2.828/2.900/2.973','2.857/2.900/2.944','0.029//0.174'),'300':('2.857/2.930/3.003','2.886/2.930/2.974','0.029//0.176'),'315':('3.003/3.080/3.157','3.034/3.080/3.126','0.031//0.185'),
       '450':('4.271/4.380/4.490','4.314/4.380/4.446','0.044//0.263'),'475':('4.514/4.630/4.746','4.561/4.630/4.700','0.046//0.278')}
SC70_MC = dict(name='SC-70 (LB)',body_mm=[2,1.25,1.1],lands_mm=three(1.1,.65,.85,.5),loc='p. 20 land pattern C04-2060B')
BELOW_MIN = 'typical, 25 C; the depth counts from the lowest threshold'


def mcp11(mpn,page,curves,out,said,pkg,fig):
    """MCP112T - 300 E / TT: the number is a nominal rail limit; the threshold is that of the table."""
    code = mpn.split('-')[1][:3]
    normal,room,h = M11[code]
    v,where = room.split('/')[1],COLD if code=='195' else '-40 to 125 C ambient'
    rows,calc = threshold(page,v,normal,room,where=where,loc='VDD trip point')
    q = dict(rows=rows+f'hysteresis_mV|{page+(page==2)}|{h}|1000|25 C\nambient_max_C|{page+(2 if page==2 else 1)}|-40//{85 if code=="195" else 125}|1|specified range',calc=calc,outputs=out,what=what(v,out,said),printed='MCP1XX-'+code,
             pkg=pkg)
    at = curves.get(mpn[:6]+'-'+code)
    if at:
        q['figures'] = [(*at[:3],'glitch_vs_overdrive','overdrive_mV','duration_us',1000,1,BELOW_MIN,fig)]
    else:
        q['gaps'] = dict(glitch_vs_overdrive=f"{fig} is measured on {', '.join(curves)} alone.")
    return q


IDD_1 = '; the sheet prints the typical value as below 1 uA'
OD11,PP11 = output('open drain',pin='VOUT'),output('push-pull',pin='VOUT')
LEAK = 'open_drain_leakage_uA|{}|/0.1/|1|25 C'
CUR11 = {'MCP111-195':(7,5,(.001,544.9)),'MCP112-300':(7,5,(.001,342.8)),'MCP112-475':(7,5,(.001,279.9))}
F['lcsc/C625163'] = dict(maker='Microchip',family='MCP111, MCP112',summary='Voltage detector without a time-out, {what}',revision='DS20001889F',pins='VOUT VSS VDD',
 rows=f'''reset_timeout_ms|4|/90/|0.001|no time-out: the delay from the rising supply to the output
vin_V|2|1.0//5.5|1|-40 to 125 C ambient
vin_abs_max_V|2|//7.0|1|absolute maximum
valid_output_V|2|1.0//|1|10 uA, output below 0.2 V
output_low_V|3|//0.4|1|0.5 mA, supply at the lowest threshold
supply_A|2|//1.75|1e-6|1 to 5.5 V{IDD_1}
supply_max_A|2|//1.75|1e-6|1 to 5.5 V
trip_delay_us|4|/130/|1|from 250 mV above the highest to 250 mV below the lowest threshold
tj_abs_max_C|4|//150|1|maximum junction temperature with power applied
theta_ja_K_W|4|/340/|1|SC-70''',
 gaps=dict(tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).'),
 parts={m:mcp11(m,2,CUR11,OD11 if m[5]=='1' else PP11,'no time-out',SC70_MC,'Figure 2-18')
        for m in 'MCP111T-195I/LB MCP111T-240E/LB MCP111T-270E/LB MCP111T-290E/LB MCP111T-300E/LB MCP111T-315E/LB MCP111T-450E/LB MCP111T-475E/LB MCP112T-290E/LB MCP112T-300E/LB MCP112T-315E/LB MCP112T-475E/LB'.split()})
for _m,_q in F['lcsc/C625163']['parts'].items():
    if _m[5]=='1':
        _q['rows'] += '\n'+LEAK.format(3)
CUR12 = {'MCP121-450':(11,1,(.001,1237)),'MCP102-195':(11,1,(.001,632.2)),'MCP131-315':(11,1,(.001,155.5))}
OUT12 = {'02':output('push-pull',pin='RST'),'03':output('push-pull',pin='RST'),'21':output('open drain',pin='RST'),'31':output('open drain with pull-up',pin='RST')}
F['lcsc/C220766'] = dict(maker='Microchip',family='MCP102, MCP103, MCP121, MCP131',summary='Reset chip for one supply, {what}',revision='DS20001906D',
 rows=f'''reset_timeout_ms|5|80/120/180|1|-40 to 125 C ambient
vin_V|3|1.0//5.5|1|-40 to 125 C ambient
vin_abs_max_V|3|//7.0|1|absolute maximum
valid_output_V|3|1.0//|1|10 uA, output below 0.2 V
output_low_V|4|//0.4|1|0.5 mA, supply at the lowest threshold
supply_A|3|//1.75|1e-6|time-out not running{IDD_1}
trip_delay_us|5|/130/|1|from 250 mV above the highest to 250 mV below the lowest threshold
tj_abs_max_C|5|//150|1|maximum junction temperature with power applied
theta_ja_K_W|5|/308/|1|SOT-23''',
 gaps=dict(tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).'),
 parts={m:mcp11(m,4,CUR12,OUT12[m[4:6]],'120 ms',dict(SOT23_MC,loc='p. 19 drawing C04-104B'),'Figure 2-32')
        for m in 'MCP121T-240E/TT MCP121T-270E/TT MCP121T-300E/TT MCP121T-315E/TT MCP121T-450E/TT MCP121T-475E/TT MCP131T-300E/TT MCP131T-315E/TT MCP131T-475E/TT MCP102T-195I/TT MCP102T-300E/TT '
                 'MCP102T-315E/TT MCP103T-270E/TT MCP103T-300E/TT MCP103T-315E/TT MCP103T-475E/TT'.split()})
for _m,_q in F['lcsc/C220766']['parts'].items():
    _q['pins'] = 'VSS RST VDD' if _m[4:6]=='03' else 'RST VDD VSS'
    _q['rows'] += '\n'+LEAK.format(4) if _m[4:6]=='21' else '\noutput_pullup_kohm|4|/95/|1|inside, to the supply, 5.5 V' if _m[4:6]=='31' else ''
    _q['rows'] += '\nsupply_max_A|3|//90|1e-6|time-out running, with the current of the inner pull-up' if _m[4:6]=='31' else '\nsupply_max_A|3|//20.0|1e-6|time-out running'
MIC = {'46':(3,'4.50/4.63/4.75','4.44//4.82'),'44':(3,'4.25/4.38/4.50','4.20//4.56'),'41':(3,'4.00/4.10/4.20','3.97//4.24'),'40':(4,'3.89/4.00/4.10','3.80//4.20'),'31':(4,'3.00/3.08/3.15','2.95//3.21'),
       '30':(4,'2.93/3.00/3.08','2.90//3.11'),'29':(4,'2.82/2.93/3.00','2.81//3.05'),'26':(4,'2.55/2.63/2.70','2.50//2.76')}
MIC_TIME = {'D2':('20/35/44','16//48'),'D3':('140/230/360','112//420'),'D4':('1120/1800/2400','900//3200')}


def mic803(mpn):
    """MIC803 - 29 D3 V M3 - TR: threshold in 0.1 V, shortest time-out, SOT-23 (M3) or SC-70 (C3)."""
    code,t,small = mpn[7:9],mpn[9:11],mpn[12:14]=='C3'
    page,normal,hot = MIC[code]
    v = normal.split('/')[1]
    rows,calc = threshold(page,v,normal,None,hot,where='-40 to 85 C junction',to='-40 to 125 C junction',loc='voltage threshold')
    calc['reset_timeout_to_C'] = (dict(max=85),'above it reset_timeout_hot_ms holds; junction','p. 4 reset timeout period')
    rows += f"reset_timeout_ms|4|{MIC_TIME[t][0]}|1|-40 to 85 C junction\nreset_timeout_hot_ms|4|{MIC_TIME[t][1]}|1|-40 to 125 C junction"
    rows += f"\noutput_low_V|4|{'//0.4|1|3.2 mA, supply of 4.0 V or more' if code[0]=='4' else '//0.3|1|1.2 mA, supply of 2.5 V or more'}\ntheta_ja_K_W|5|/{260 if small else 203}/|1|{'SC-70' if small else 'SOT-23'}"
    if code[0]=='4':
        rows += '\nsupply_A|3|/5.5/15|1e-6|5.5 V, no load, -40 to 85 C junction'
    else:
        rows += '\nsupply_A|3|/4.5/10|1e-6|3.6 V, no load, -40 to 85 C junction'
    q = dict(rows=rows,calc=calc,what=what(v,OPEN,MIC_TIME[t][0].split('/')[1]+' ms'),printed=mpn[:-3],
             pkg=dict(name='SC-70',body_mm=[2.25,1.35,1.1],lands_mm=three(.95,.65,.75,.4),loc='p. 12 land pattern SC70-3LD-PL-1') if small else
             dict(name='SOT-23',body_mm=[2.92,1.3,1.11],lands_mm=three(1.145,.96,.76,.76),loc='p. 13 land pattern SOT23-3LD-PL-1'))
    if code=='29':
        q['figures'] = [(6,5,(400,8.35),'glitch_vs_overdrive','overdrive_mV','duration_us',1,1,'typical, 25 C, threshold 2.93 V; longest dip that gives no reset. The line rises again from 300 mV','Figure 2-6',dict(strokes=.8))]
    else:
        q['gaps'] = dict(glitch_vs_overdrive='Figure 2-6 is drawn for a threshold of 2.93 V alone.')
    return q


F['lcsc/C626164'] = dict(maker='Microchip',family='MIC803',summary='Reset chip for one supply, {what}',revision='DS20006456A',outputs=OPEN,pins='GND RESET VCC',
 rows='''vin_V|3|1.2//5.5|1|-40 to 125 C junction; from 1.0 V to 85 C
vin_abs_max_V|3|//6.0|1|absolute maximum|~
valid_output_V|4|1.0//|1|50 uA; supply of 1.0 V or more
open_drain_leakage_uA|4|//1|1|output released
supply_max_A|3|//18|1e-6|5.5 V, no load, 85 to 125 C junction
trip_delay_us|4|/15/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|4|/100/|1|depth below the threshold of trip_delay_us
tj_max_C|5|-40//125|1|operating
tj_abs_max_C|5|//150|1|maximum''',
 gaps=dict(hysteresis_mV=NO_HYST,ambient_max_C='The sheet gives the range for the junction.'),
 parts={m:mic803(m) for m in [f'MIC803-{c}D3VM3-TR' for c in MIC]+['MIC803-40D3VC3-TR','MIC803-29D2VC3-TR','MIC803-29D3VC3-TR','MIC803-31D2VM3-TR','MIC803-29D4VM3-TR']})

# makers sold by LCSC: SG Micro, 3PEAK, Consonance
SG = {'L':('4.40//4.86','4.537/4.63/4.723'),'M':('4.16//4.56','4.292/4.38/4.468'),'J':('3.8//4.2','3.92/4.00/4.08'),'T':('2.92//3.23','3.003/3.08/3.157'),'S':('2.78//3.08','2.857/2.93/3.003'),
      'R':('2.50//2.76','2.564/2.63/2.696'),'Z':('2.22//2.42','2.262/2.32/2.378'),'X':('1.55//1.71','1.589/1.63/1.671')}


def sgm(mpn):
    """SGM809 - S X N3 [L] / TR: threshold letter, SOT-23-3 or with L SOT-23."""
    limits,room = SG[mpn[7]]
    v,big,where = room.split('/')[1],mpn[7] in 'LMJ','-40 to 125 C ambient'
    out = {'3':OPEN,'9':PUSH,'0':HIGH}[mpn[5]]
    rows,calc = threshold(5,v,limits,room,where=where)
    high = out is HIGH
    rows += f"output_low_V|5|{'//0.4|1|3.2' if big else '//0.3|1|1.2'} mA, supply at the {'highest' if high else 'lowest'} threshold\n"
    rows += 'supply_A|5|/17/30|1e-6|supply below 5.5 V, 25 C\nsupply_max_A|5|//50|1e-6|supply below 5.5 V' if big else 'supply_A|5|/13/25|1e-6|supply below 3.6 V, 25 C\nsupply_max_A|5|//45|1e-6|supply below 3.6 V'
    rows += f', {where}\nvalid_output_V|5|{"1.8//|1|0.15 mA" if high else "1.0//|1|50 uA"}; supply above this'+'\nopen_drain_leakage_uA|5|//1|1|output released'*(out is OPEN)
    q = dict(rows=rows,calc=calc,outputs=out,what=what(v,out,'240 ms'))
    if mpn[7]!='X':
        q['figures'] = [(6,5,(2.425,246.7) if big else (2.419,226.1),'glitch_vs_overdrive','overdrive_mV','duration_us',1,1,'typical, 25 C; longest dip that gives no reset',f"longest transient without a reset, line {'L/M/J' if big else 'R/S/T/Z'}")]
    else:
        q['gaps'] = dict(glitch_vs_overdrive='The figure on p. 6 names the thresholds L, M, J, R, S, T and Z, not X.')
    return q


F['lcsc/C99577'] = dict(maker='SG Micro',family='SGM803, SGM809, SGM810',summary='Reset chip for one supply, {what}',revision='REV. E. 2',pins='GND RESET VCC',
 pkg=dict(name='SOT-23-3',body_mm=[2.92,1.6,1.25],lands_mm=three(1.295,.95,.99,.69),loc='p. 10 recommended land pattern'),
 rows='''reset_timeout_ms|5|150/240/560|1|-40 to 85 C ambient
reset_timeout_hot_ms|5|100//840|1|-40 to 125 C ambient
tempco_ppm_C|5|/30/|1|of the threshold
vin_V|5|1.2//5.5|1|-40 to 125 C ambient; from 1.0 V at 0 to 70 C
vin_abs_max_V|4|//6|1|absolute maximum
trip_delay_us|5|/20/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|5|/100/|1|depth below the threshold of trip_delay_us
ambient_max_C|4|-40//125|1|operating
tj_abs_max_C|4|//150|1|absolute maximum
theta_ja_K_W|4|/250/|1|SOT-23-3''',
 calc=dict(reset_timeout_to_C=(dict(max=85),'above it reset_timeout_hot_ms holds','p. 5 reset timeout period')),
 gaps=dict(hysteresis_mV=NO_HYST,tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).'),
 parts={m:sgm(m) for m in [f'SGM809-{c}XN3/TR' for c in SG]+[f'SGM803-{c}XN3/TR' for c in SG]+['SGM810-SXN3/TR','SGM810-TXN3/TR','SGM810-LXN3/TR']})
TPV = {'V':'1.51/1.58/1.63','W':'1.62/1.67/1.71','Y':'2.12/2.19/2.25','Z':'2.25/2.32/2.38','R':'2.55/2.63/2.70','S':'2.85/2.93/3.00','T':'3.00/3.08/3.15','M':'4.25/4.38/4.5','L':'4.5/4.63/4.75'}


def tpv(mpn):
    """TPV809 S - 3S TR: threshold letter, SOT-23; TPV811 S - 5 TR: SOT-23-5 with a manual reset."""
    limits,out = TPV[mpn[6]],OPEN if mpn[5]=='3' else PUSH
    v,where = limits.split('/')[1],'-40 to 125 C ambient'
    q = dict(rows=f'threshold_V|8|{limits}|1|falling supply, {where}',what=what(v,out,'200 ms')+', manual reset'*(mpn[5]=='1'),outputs=out,gaps={},
             calc=dict(threshold_tolerance_pct=off(v,limits,where,8),hysteresis_mV=(dict(typ=float(f'{2*float(v):.3g}')),'printed as 2 x VTH in mV','p. 8 reset threshold hysteresis')))
    if mpn[6] in 'MLRST' and mpn[5]!='1':
        q['rows'] += '\noutput_low_V|8|'+('//0.4|1|3.2' if mpn[6] in 'ML' else '//0.3|1|1.2')+' mA, supply at the threshold|~'
    else:
        q['rows'] += '\noutput_low_V|8|//0.3|1|50 uA, supply of 1 V or more|~'
    if out is OPEN:
        q['gaps']['open_drain_leakage_uA'] = 'The sheet prints no leakage current of the open-drain output.'
    return q


TPV_ROWS = '''reset_timeout_ms|8|140/200/280|1|-40 to 125 C ambient
tempco_ppm_C|8|/60/|1|of the threshold
vin_V|8|1//5.5|1|-40 to 125 C ambient
vin_abs_max_V|7|//6|1|absolute maximum
valid_output_V|8|1//|1|50 uA; supply of 1 V or more|~
supply_A|8|/6/15|1e-6|5 V
supply_max_A|8|//15|1e-6|5 V
trip_delay_us|8|/20/|1|100 mV below the threshold
trip_delay_at_mV|8|/100/|1|depth below the threshold of trip_delay_us
ambient_max_C|7|-40//125|1|operating
tj_abs_max_C|7|//150|1|absolute maximum'''
TPV_GAPS = dict(glitch_vs_overdrive=NO_DIP,tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',theta_ja_K_W='The sheet prints no thermal resistance.')
F['lcsc/C2842356'] = dict(maker='3PEAK',family='TPV803, TPV809, TPV810',summary='Reset chip for one supply, {what}',revision='Rev.1.1',rows=TPV_ROWS,gaps=TPV_GAPS,pins='GND RESET VCC',
 pkg=dict(name='SOT-23',body_mm=[2.9,1.3,1.15],loc='p. 12 package outline SOT-23',nolands='The sheet gives the outline, no land pattern.'),
 parts={m:tpv(m) for m in [f'TPV809{c}-3STR' for c in TPV]+['TPV803R-3STR','TPV803S-3STR','TPV803T-3STR','TPV803M-3STR','TPV803L-3STR']})
F['lcsc/C400850'] = dict(maker='3PEAK',family='TPV811, TPV812',summary='Reset chip for one supply, {what}',revision='2018/9/1 1.0',rows=TPV_ROWS+'\nmr_pulse_ns|4|1//|1000|text: a low level of at least 1 us|text\nmr_low_ratio|8|//0.3|1|of the supply\nmr_high_ratio|8|0.7//|1|of the supply\nmr_pullup_kohm|8|/50/|1|to the supply',
 gaps=TPV_GAPS,pins='GND NC RESET MR VCC',
 pkg=dict(name='SOT-23-5',body_mm=[2.92,1.6,1.25],loc='p. 12 package outline SOT-23-5',nolands='The sheet gives the outline, no land pattern.'),
 parts={m:tpv(m) for m in [f'TPV811{c}-5TR' for c in 'LMTSR']})
CN = {'L':'4.51/4.63/4.75','M':'4.25/4.38/4.5','J':'3.89/4.00/4.11','T':'3.0/3.08/3.15','S':'2.86/2.93/3.0','R':'2.56/2.63/2.7'}


def cn(mpn):
    """CN809 S: threshold letter; 803 open drain, 809 push-pull, 810 active high."""
    limits,out = CN[mpn[5]],{'3':OPEN,'9':PUSH,'0':HIGH}[mpn[4]]
    v = limits.split('/')[1]
    q = dict(rows=f'threshold_V|4|{limits}|1|falling supply, {COLD}\noutput_low_V|4|//0.3|1|3.2 mA, supply 3 V',calc=dict(threshold_tolerance_pct=off(v,limits,COLD,4)),outputs=out,what=what(v,out,'240 ms'))
    if out is OPEN:
        q['gaps'] = dict(open_drain_leakage_uA='The sheet prints no leakage current of the open-drain output.')
    return q


F['lcsc/C246392'] = dict(maker='Consonance',family='CN803, CN809, CN810',summary='Reset chip for one supply, {what}',revision='Rev 0',pins='GND RESET VCC',
 rows='''reset_timeout_ms|4|140/240/400|1|-40 to 85 C ambient
hysteresis_pct|4|/0.013/|100|of the threshold
vin_V|4|1.15//5.5|1|-40 to 85 C ambient|~
vin_abs_max_V|3|//6.0|1|absolute maximum
valid_output_V|5|1.15//|1|text: the output is valid down to this supply|text
supply_A|4|/3.2/6|1e-6|3 V
supply_max_A|4|/4.0/7.5|1e-6|5 V
glitch_us|5|/10/|1|text: a shorter dip gives no reset as a rule|text
glitch_at_mV|5|/100/|1|depth below the threshold, text|text
trip_delay_us|4|/20/|1|supply from 0.1 V above to 0.1 V below the threshold
ambient_max_C|3|-40//85|1|operating
tj_abs_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/300/|1|the sheet says thermal resistance, without its two ends''',
 gaps=dict(tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',glitch_vs_overdrive='The sheet draws no curve; it gives one point in its text, glitch_us.'),
 pkg=dict(name='SOT23-3',body_mm=[2.9,1.3,1.15],loc='p. 7 package outline',nolands='The sheet gives the outline, no land pattern.'),
 parts={m:cn(m) for m in 'CN809L CN809M CN809J CN809T CN809S CN809R CN803S CN803R CN810L CN810M CN810T CN810S CN810R'.split()})


# onsemi: CAT811, and the voltage detectors NCP300 to NCP303
F['onsemi/cat811'] = dict(maker='onsemi',family='CAT811',summary='Reset chip for one supply, {what}',revision='Rev. 4',outputs=PUSH,pins='GND RESET MR VCC',
 rows="""reset_timeout_ms|3|140/240/400|1|-40 to 85 C ambient
vin_V|3|1.2//5.5|1|-40 to 85 C ambient; from 1.0 V at 0 to 70 C
vin_abs_max_V|3|//6.0|1|absolute maximum, any pin
valid_output_V|6|//1.0|1|text: below 1.0 V the state of the output needs a pull-down resistor|text
trip_delay_us|3|/20/|1|supply from the threshold to 100 mV below it
trip_delay_at_mV|3|/100/|1|depth below the threshold of trip_delay_us
glitch_us|6|/4/|1|text: a shorter dip gives no reset as a rule|text
glitch_at_mV|6|/100/|1|depth below the threshold, text|text
tempco_ppm_C|3|/30/|1|of the threshold
mr_pulse_ns|4|10//|1000|-40 to 85 C ambient
mr_pullup_kohm|4|10/20/75|1|to the supply
ambient_max_C|3|-40//85|1|operating""",
 gaps=dict(hysteresis_mV=NO_HYST,tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet gives a power dissipation of 320 mW and its derating of 4 mW/C, no thermal resistance.',
           glitch_vs_overdrive='Figure 7 draws the types Z and M only; the text gives one point, glitch_us.'),
 pkg=dict(name='SOT-143-4 (CASE 527AF)',body_mm=[2.9,1.3,1.22],loc='p. 9 CASE 527AF',nolands='The sheet gives the outline, no land pattern.'),
 parts={f'CAT811{c}TBI-GT3':dict(what=what(v,PUSH,'240 ms')+', manual reset',calc=dict(threshold_tolerance_pct=off(v,limits,COLD,3)),printed=f'CAT811{c}TBI',
         rows=f"threshold_V|3|{limits}|1|falling supply, {COLD}|~\nthreshold_25C_V|3|{room}|1|falling supply, 25 C\noutput_low_V|4|{'//0.4|1|3.2' if c=='L' else '//0.3|1|1.2'} mA, supply at the lowest threshold\n"
              +('supply_A|3|/8/20|1e-6|supply below 5.5 V\nsupply_max_A|3|//20|1e-6|supply below 5.5 V\nmr_low_V|4|//0.8|1|supply above the highest threshold\nmr_high_V|4|2.3//|1|supply above the highest threshold' if c=='L' else
                'supply_A|3|/6/15|1e-6|supply below 3.6 V\nsupply_max_A|3|//15|1e-6|supply below 3.6 V\nmr_low_ratio|4|//0.25|1|of the supply\nmr_high_ratio|4|0.7//|1|of the supply'))
        for c,v,limits,room in (('L','4.63','4.50//4.75','4.56/4.63/4.70'),('T','3.08','3.00//3.15','3.04/3.08/3.11'),('S','2.93','2.85//3.00','2.89/2.93/2.96'))})
# threshold: limits over temperature, at 25 C, hysteresis, supply current 2 V above the threshold (V, typ/max); then of NCP300 the pages of threshold, minimum supply, output
# current and delays with the delays typ fall and rise; of NCP302 the pages of threshold and minimum supply
N30 = {'20':('1.94//2.06','1.96/2.00/2.04','0.06/0.10/0.14','4.0','0.48/1.3',(4,4,4,4),(55,108),(4,4)),'22':('2.134//2.266','2.156/2.2/2.244','0.066/0.110/0.154','4.2','0.48/1.3',(4,4,4,5),(55,108),None),
       '27':('2.619//2.781','2.646/2.700/2.754','0.081/0.135/0.189','4.7','0.50/1.3',(5,5,5,5),(55,115),(4,4)),'28':('2.716//2.884','2.744/2.8/2.856','0.084/0.14/0.196','4.8','0.5/1.3',(5,5,5,6),(55,115),None),
       '30':('2.91//3.09','2.94/3.00/3.06','0.09/0.15/0.21','5.0','0.50/1.3',(6,6,6,6),(49,115),(5,5)),'45':('4.365//4.635','4.410/4.500/4.590','0.135/0.225/0.315','6.5','0.52/1.4',(6,7,7,7),(49,130),(5,6))}
TSOP5 = dict(name='TSOP-5 (CASE 483)',body_mm=[3,1.5,1.1],lands_mm=[['1',-1.2,-.95,1,.7],['2',-1.2,0,1,.7],['3',-1.2,.95,1,.7],['4',1.2,.95,1,.7],['5',1.2,-.95,1,.7]])


def ncp30(mpn):
    """NCP303 L SN 27 T1G: 0 or 2 push-pull, 1 or 3 open drain; L active low; threshold in 0.1 V. 2 and 3 have a capacitor pin for the time-out."""
    kind,code = mpn[5],mpn[9:11]
    limits,room,hyst,high,supply,pages,(fall,rise),delayed = N30[code]
    v,out,late = f'{int(code)/10:.1f}',PUSH if kind in '02' else OPEN,kind in '23'
    a,b,c,d = (*delayed,delayed[1],None) if late else pages
    where = '-40 to 125 C ambient'
    q = dict(outputs=out,what=what(v,out,'time-out set by a capacitor' if late else 'released at once'),calc=dict(threshold_tolerance_pct=off(room.split('/')[1],limits,where,a,'detector threshold')),gaps={},
             pkg=dict(TSOP5,loc='p. 25 CASE 483'))
    q['rows'] = f"""threshold_V|{a}|{limits}|1|falling supply, {where}
threshold_25C_V|{a}|{room}|1|falling supply, 25 C
hysteresis_mV|{a}|{hyst}|1000|{where}
supply_A|{a}|/{supply}|1e-6|{high} V
supply_max_A|{a}|//{supply.split('/')[1]}|1e-6|{high} V
vin_V|{b}|0.80//10|1|{where}|~
valid_output_V|{b}|/0.65/0.80|1|minimum operating voltage, {where}
output_low_V|{c}|//0.50|1|1.0 mA, supply 1.5 V"""
    if not late:
        q['rows'] += f"""
trip_delay_us|{d}|/{fall}/|1|supply from 2 V above the release to 0.7 V
reset_timeout_ms|{d}|/{'' if out is OPEN else rise}/300|0.001|no timer: the delay of the release, supply from 0.7 V to 2 V above the release
glitch_us|15|/5.0/|1|text: a shorter dip gives no reset as a rule|text
glitch_at_mV|15|/100/|1|depth below the threshold, text|text"""
    if out is OPEN:
        q['gaps']['open_drain_leakage_uA'] = 'The sheet prints no leakage current of the open-drain output.'
    return q


N30_ROWS = """vin_abs_max_V|2|//12|1|absolute maximum
theta_ja_K_W|2|/250/|1|the sheet names no board
tj_abs_max_C|2|//150|1|absolute maximum
ambient_max_C|2|-40//125|1|types of 1.2 V and more"""
F['onsemi/ncp300'] = dict(maker='onsemi',family='NCP300, NCP301, NCV300, NCV301',summary='Voltage detector with 0.5 uA supply current, {what}',revision='Rev. 31',rows=N30_ROWS,pins='RESET VIN GND NC NC',
 gaps=dict(tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',glitch_vs_overdrive='Figure 23 draws thresholds of 4.9, 3.1 and 1.6 V only and prints no unit at its axes; the text gives one point, glitch_us.'),
 notes=['Order list pp. 21-23: NCV300LSN28T1G, NCV301LSN22T1G and NCV301LSN28T1G stand as current; the NCP types are under DISCONTINUED, not recommended for new designs.'],
 parts={m:ncp30(m) for m in 'NCV300LSN28T1G NCV301LSN22T1G NCV301LSN28T1G NCP300LSN27T1G NCP300LSN30T1G NCP300LSN45T1G NCP301LSN27T1G NCP301LSN30T1G NCP301LSN45T1G'.split()})
F['onsemi/ncp302'] = dict(maker='onsemi',family='NCP302, NCP303, NCV303',summary='Voltage detector with 0.5 uA supply current, {what}',revision='Rev. 28',rows=N30_ROWS+'\ntimeout_resistance_kohm|5|0.5/1.0/2.0|1000|inside the CD pin, to the supply',pins='RESET VIN GND NC CT',
 equations=dict(timeout_setting=('tD_s = RD_ohm*CD_F','p. 21 text','typical, RD 1 MOhm inside the chip (0.5 to 2 MOhm); the output releases when the CD pin passes 0.675 of the supply')),
 gaps=dict(tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',reset_timeout_ms='A capacitor at the CD pin sets it (equations.timeout_setting); the tables give no value and Figures 30 to 32 draw it over the capacitor.',
           trip_delay_us='The sheet gives the delay of the falling supply as curves over the capacitor (Figures 30 to 32), no table value.',glitch_vs_overdrive='The sheet says nothing about short dips.'),
 notes=['The sheet calls the capacitor pin CD.','Order list pp. 22-24: the NCV303 types stand as current; the NCP types are under DISCONTINUED, not recommended for new designs.'],
 parts={m:ncp30(m) for m in 'NCV303LSN20T1G NCV303LSN27T1G NCV303LSN30T1G NCV303LSN45T1G NCP302LSN27T1G NCP302LSN30T1G NCP302LSN45T1G NCP303LSN20T1G NCP303LSN27T1G NCP303LSN30T1G NCP303LSN45T1G'.split()})
T09 = {'J25':('2.2/2.25/2.3',30),'L30':('2.58/2.64/2.7',35),'K33':('2.87/2.93/2.99',40),'I50':('4.45/4.55/4.65',60)}
F['ti/tps3809'] = dict(maker='Texas Instruments',family='TPS3809',summary='Reset chip for one supply, {what}',outputs=PUSH,pins='GND RESET VDD',pkg='DBV3',
 rows="""reset_timeout_ms|6|120/200/280|1|supply 0.2 V above the threshold, 25 C
vin_V|5|2//6|1|recommended
vin_abs_max_V|5|//6.5|1|absolute maximum
valid_output_V|5|1.1//|1|50 uA; the lowest supply at which the output is valid
output_low_V|5|//0.4|1|2 mA, 3.3 V
supply_A|6|/9/12|1e-6|2 V, output unconnected
supply_max_A|6|/20/25|1e-6|6 V, output unconnected
reset_pulse_us|6|10//|1|supply from 0.2 V above to 0.2 V below the threshold, 25 C
trip_delay_us|6|/10/|1|from 0.2 V above to 0.2 V below the threshold, 25 C|~
ambient_max_C|5|-40//85|1|recommended""",
 calc=dict(reset_pulse_at_mV=(dict(typ=200),'0.2 V below the threshold','p. 6 timing requirements')),
 gaps=dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet gives a power dissipation of 437 mW at 25 C and its derating, no thermal resistance.',
           glitch_vs_overdrive='The sheet draws no curve; it gives one point, reset_pulse_us.'),
 parts={f'TPS3809{c}DBVR':dict(rows=f'threshold_V|5|{t}|1|falling supply, {COLD}\nhysteresis_mV|5|/{h}/|1|{COLD}',calc=dict(threshold_tolerance_pct=off(t.split('/')[1],t,COLD,5)),what=what(t.split('/')[1],PUSH,'200 ms'))
        for c,(t,h) in T09.items()})
T36 = {'E18':('1.66/1.71/1.74',30),'J25':('2.18/2.25/2.29',30),'H30':('2.70/2.79/2.85',40),'L30':('2.56/2.64/2.69',40),'K33':('2.84/2.93/2.99',40)}


def tps3836(mpn):
    """TPS3836 K33 DBV R: 6 push-pull, 7 active high, 8 open drain."""
    t,h = T36[mpn[7:10]]
    v,out = t.split('/')[1],{'6':PUSH,'7':HIGH,'8':OPEN}[mpn[6]]
    q = dict(rows=f'threshold_V|5|{t}|1|falling supply, {COLD}\nhysteresis_mV|5|/{h}/|1|{COLD}',calc=dict(threshold_tolerance_pct=off(v,t,COLD,5)),outputs=out,what=what(v,out,'10 or 200 ms')+', manual reset')
    q['rows'] += '\nsupply_A|6|/220/400|1e-9|supply below 3 V and above the threshold' if mpn[7:10] in ('E18','J25') else '\nsupply_A|6|/250/450|1e-9|supply above 3 V and above the threshold; 220 nA typ, 400 nA max below 3 V'
    if out is OPEN:
        q['rows'] += '\nopen_drain_leakage_uA|6|//25|0.001|supply 0.2 V above the threshold, output at the supply'
    return q


F['ti/tps3836'] = dict(maker='Texas Instruments',family='TPS3836, TPS3837, TPS3838',summary='Reset chip with 220 nA supply current, {what}',pkg='DBV5',pins='CT GND MR RESET VDD',
 rows="""reset_timeout_ms|6|100/200/300|1|CT at the supply; supply 0.2 V above the threshold, 25 C
reset_timeout_ct_gnd_ms|6|5/10/15|1|CT at ground; supply 0.2 V above the threshold, 25 C
vin_V|4|1.6//6|1|recommended
vin_abs_max_V|4|//7|1|absolute maximum
valid_output_V|5|1.1//|1|50 uA; the lowest supply at which the output is active|~
output_low_V|5|//0.4|1|2 mA, 3.3 V|~
supply_max_A|6|/10/15|1e-6|below the threshold, output active
reset_pulse_us|6|/6/|1|supply from 0.2 V above to 0.2 V below the threshold, 25 C
trip_delay_us|6|/10/|1|from 0.2 V above to 0.2 V below the threshold, 25 C|~
mr_low_ratio|5|//0.3|1|of the supply
mr_high_ratio|4|0.7//|1|of the supply
mr_pulse_ns|6|/1/|1000|supply 0.2 V above the threshold, 25 C|~
mr_pullup_kohm|6|/30/|1|to the supply
ambient_max_C|5|-40//85|1|recommended
theta_ja_K_W|5|/153.6/|1|DBV
theta_jc_top_K_W|5|/108.1/|1|DBV""",
 calc=dict(reset_pulse_at_mV=(dict(typ=200),'0.2 V below the threshold','p. 6 timing requirements')),
 gaps={'tj_max_C':'The sheet gives an ambient range, no junction temperature.','equations.timeout_setting':'CT takes no capacitor: at the supply it selects 200 ms, at ground 10 ms.',
       'glitch_vs_overdrive':'Figure 6 does not name the threshold it was drawn for and is labelled in ms where the table has us; the table gives one point, reset_pulse_us.'},
 parts={m:tps3836(m) for m in 'TPS3836E18DBVR TPS3836J25DBVR TPS3836H30DBVR TPS3836L30DBVR TPS3836K33DBVR TPS3837J25DBVR TPS3837L30DBVR TPS3837K33DBVR TPS3838E18DBVR TPS3838J25DBVR TPS3838L30DBVR TPS3838K33DBVR'.split()})
F['ti/tl7705a'] = dict(maker='Texas Instruments',family='TL7705A, TL7709A, TL7712A',summary='Bipolar supervisor with a sense pin, {what}',pkg='D8',pins='REF RESIN CT GND RESET RESET_HIGH SENSE VCC',
 outputs=output('open drain')+output('open emitter','high','RESET_HIGH'),
 rows="""reset_timeout_ms|5|0.65/1.2/2.6|1|0.1 uF at CT; the time-out follows equations.timeout_setting
vin_V|4|3.5//18|1|recommended
vin_abs_max_V|4|//20|1|absolute maximum
valid_output_V|9|/2.5/3|1|text: below it the outputs are undefined|text
output_low_V|5|//0.4|1|16 mA
open_drain_leakage_uA|5|//50|1|18 V at the open collector
supply_A|5|/1.8/3|0.001|inputs and outputs open
supply_max_A|5|//3|0.001|inputs and outputs open
reset_pulse_us|5|2//|1|sense pin from 200 mV above to 200 mV below the threshold
reset_pulse_at_mV|5|/200/|1|depth below the threshold of reset_pulse_us|~
sense_abs_max_V|4|//20|1|absolute maximum
resin_low_V|4|//0.6|1|a low level at RESIN resets
resin_high_V|4|2//|1|
tj_abs_max_C|4|//150|1|absolute maximum
theta_ja_K_W|5|/97/|1|D""",
 equations=dict(timeout_setting=('td_s = 1.3e4*CT_F','p. 9 text','0.1 uF gives 1.3 ms, as p. 10 says')),
 gaps=dict(threshold_V='The sheet gives limits at 25 C only (threshold_25C_V).',tj_max_C='The sheet prints the absolute maximum only (tj_abs_max_C).',sense_current_nA='The sheet prints an input current of the TL7702A alone; here a divider of about 18 to 43 kOhm loads the pin.',
           trip_delay_us='The sheet gives a delay from RESIN, none from SENSE.',glitch_vs_overdrive='The sheet draws no curve; it gives one point, reset_pulse_us.'),
 ambiguities=[('document','valid_output_V vin_V','The lowest supply: outputs defined from 3 V, typically 2.5 V (p. 9); function guaranteed from 3.6 V (p. 9); on the way up the reset output becomes active near 3.6 V, on the way down it holds to 2 V (p. 8 and Figure 1); recommended supply from 3.5 V (p. 4).',
               'valid_output_V 2.5 V typical and 3 V, vin_V from 3.5 V'),],
 notes=['The sheet calls pin 5 RESET with a bar (open collector, active low) and pin 6 RESET (open emitter, active high).'],
 parts={m:dict(rows=f"threshold_25C_V|5|{t}|1|falling voltage at SENSE, 25 C|~\nhysteresis_mV|5|/{h}/|1|25 C|~\nambient_max_C|4|{'0//70' if m[7]=='C' else '-40//85'}|1|recommended\nsense_V|4|0//{s}|1|recommended|~",
                    calc=dict(threshold_tolerance_pct=off(t.split('/')[1],t,'25 C',5)),what=f"{t.split('/')[1]} V, open collector active low and open emitter active high, time-out set by a capacitor")
        for m,t,h,s in (('TL7705ACDR','4.5/4.55/4.6',15,10),('TL7705AIDR','4.5/4.55/4.6',15,10),('TL7709ACDR','7.5/7.6/7.7',20,15),('TL7712ACDR','10.6/10.8/11',35,20))})


for _f in F.values():                          # what a sheet says once holds for each of its parts
    for _q in _f['parts'].values():
        for _k in 'pins','pkg':
            _q.setdefault(_k,_f.get(_k))
    rowgen.share(_f)


if __name__=='__main__':
    sys.exit(rowgen.main('supervisor',F,__doc__))
