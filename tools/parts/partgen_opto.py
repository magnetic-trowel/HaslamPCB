# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of optocouplers (class optocoupler): phototransistors and darlingtons for feedback and signals, logic outputs.

    partgen_opto.py CACHE MPN... | all [--show]          rowgen.py describes the entries

ctr_pct is the range of the grade at ctr_at_mA and 25 C. A curve relative to the value at ctr_at_mA and 25 C has the axis ctr_ratio.
"""
import sys

import rowgen

F = {}
FOUR = 'ANODE CATHODE EMITTER COLLECTOR'
NOCREEP = 'The sheet gives no creepage distance.'
UNREAD = '{} could not be read from the page.'
CI = ('ctr_vs_current','input_mA')
CT = ('ctr_vs_temperature','temperature_C')


def pack(name,body,rows,pitch,long,wide,pins,numbers,page,what='pad layout'):
    """rows: distance of the two rows of lands, centre to centre; long: along the leads."""
    return dict(name=name,body_mm=body,lands_mm=rowgen.dual(pins,rows,pitch,long,wide),numbers=numbers,loc=f'p. {page} {what}')


def drawn(name,body,page,why):
    return dict(name=name,body_mm=body,loc=f'p. {page} package outline',nolands=why)


def output(p,ctr,sat='0.1/0.2',satcond='IF 20 mA, IC 1 mA',v=35,dark='100',darkcond='VCE 20 V',cond='VCE 5 V, 25 C',at='5'):
    """The common rows of a transistor output on page p."""
    return f"""ctr_pct|{p}|{ctr}|1|IF {at} mA, {cond}|~
ctr_at_mA|{p}|/{at}/|1|
vce_sat_V|{p}|/{sat}|1|{satcond}|~
dark_current_nA|{p}|//{dark}|1|{darkcond}, no input current|~"""


def ratings(p,i,vr,vceo,ic,t,iso):
    return f"""channels_count|1|/1/|1|one channel|~
input_abs_max_mA|{p}|//{i}|1|absolute maximum, continuous
input_reverse_max_V|{p}|//{vr}|1|absolute maximum
vceo_V|{p}|//{vceo}|1|absolute maximum|~
collector_max_mA|{p}|//{ic}|1|absolute maximum
ambient_max_C|{p}|{t[0]}//{t[1]}|1|operating temperature|~
isolation_kV|{p}|{iso if '//' in str(iso) else f'/{iso}/'}|0.001|rms, one minute"""


def grades(p,table,name,rows=lambda g:'',what=lambda g:'',**extra):
    """One part per grade: name(grade) = order code; table 'A:80/160 ...'."""
    out = {}
    for t in table.split():
        g,r = t.split(':')
        lo,hi = r.split('/')
        out[name(g)] = dict(what=f'{lo} to {hi} %'+what(g),rows=rows(f'{lo}//{hi}',g),**extra)
    return out


# --- Everlight
EV = 'Everlight Electronics'
S1 = pack('DIP-4 gull wing (option S1)',[4.58,6.5,3.6],9.39,2.54,1.68,1.71,4,'',9)


def el817(ctr,g=''):
    return output(3,ctr)


F['lcsc/C106900'] = dict(maker=EV,family='Everlight EL817, phototransistor optocoupler',revision='DPC-0000046 Rev.20',summary='optocoupler with phototransistor, 5 kV, 35 V, current transfer ratio {what}',
 rows=ratings(2,60,6,35,50,('-55','110'),5000)+"""
creepage_mm|1|7.62//|1|"> 7.62 mm"
input_vf_V|3|/1.2/1.4|1|IF 20 mA
input_capacitance_pF|3|/30/250|1|1 kHz
isolation_capacitance_pF|3|/0.6/1.0|1|1 MHz
bandwidth_kHz|3|/80/|1|VCE 5 V, IC 2 mA, 100 ohm, -3 dB
rise_time_us|3|//18|1|VCE 2 V, IC 2 mA, 100 ohm|~
fall_time_us|3|//18|1|VCE 2 V, IC 2 mA, 100 ohm|~
switching_load_ohm|3|/100/|1|""",
 gaps={'ctr_vs_current':'Figure 2 (relative, p. 4) is a picture.','ctr_vs_temperature':'Figure 3 (relative, p. 4) is a picture.'},
 parts={**grades(3,'A:80/160 B:130/260 C:200/400 D:300/600 X:100/200 Y:150/300',lambda g:f'EL817S1({g})(TU)',el817,printed='EL817',pkg=S1,pins=FOUR),
        **grades(3,'A:80/160 B:130/260 C:200/400 D:300/600',lambda g:f'EL817({g})',el817,printed='EL817',pkg=drawn('DIP-4 (EL817)',[4.58,6.5,4.5],7,'Through hole: the sheet gives no hole pattern.'),pins=FOUR)})

F['lcsc/C6649'] = dict(maker=EV,family='Everlight EL357N, phototransistor optocoupler',revision='DPC-0000014 Rev. 10',summary='optocoupler with phototransistor, 3.75 kV, 80 V, current transfer ratio {what}',
 rows=ratings(2,50,6,80,50,('-55','110'),3750)+"""
input_vf_V|3|/1.2/1.4|1|IF 20 mA
input_capacitance_pF|3|/30/250|1|1 kHz
isolation_capacitance_pF|3|/0.6/1.0|1|1 MHz
rise_time_us|3|//18|1|VCE 2 V, IC 2 mA, 100 ohm|~
fall_time_us|3|//18|1|VCE 2 V, IC 2 mA, 100 ohm|~
switching_load_ohm|3|/100/|1|""",
 gaps={'creepage_mm':NOCREEP,'bandwidth_kHz':'The sheet gives switching times only.','ctr_vs_current':UNREAD.format('Figure 3 (relative, p. 4)')},
 figures=[(4,3,(13.06,1.03),*CT,'ctr_ratio',1,1,'collector current at IF 5 mA and VCE 5 V relative to its value at 25 C','Figure 4',dict(tol=.012))],
 parts=grades(3,'A:80/160 B:130/260 C:200/400 D:300/600 E:100/200 F:150/300',lambda g:f'EL357N({g})(TA)-G',lambda r,g:output(3,r),printed='EL357N',
              pkg=pack('SOP-4 (2.54 mm pitch)',[4.1,4.4,2],6.35,2.54,1.5,.6,4,'',7),pins=FOUR))

# --- Lite-On
LO = 'Lite-On Technology'
RANK = 'A:80/160 B:130/260 C:200/400 D:300/600'


def lite(p,tr='4/18',tf='3/18',cond='VCE 2 V, IC 2 mA, 100 ohm'):
    return f"""
input_vf_V|{p}|/1.2/1.4|1|IF 20 mA
input_capacitance_pF|{p}|/30/250|1|1 kHz
isolation_capacitance_pF|{p}|/0.6/1|1|1 MHz
rise_time_us|{p}|/{tr}|1|{cond}|~
fall_time_us|{p}|/{tf}|1|{cond}|~
switching_load_ohm|{p}|/100/|1||~"""


LS4 = pack('DIP-4 gull wing (LTV-817S)',[4.6,6.5,3.85],9,2.54,1.3,1.5,4,'',13,'recommended foot print')
F['lcsc/C109227'] = dict(maker=LO,family='Lite-On LTV-817, phototransistor optocoupler',revision='Rev.-, September 25, 2013',summary='optocoupler with phototransistor, 5 kV, 35 V, current transfer ratio {what}',
 rows=ratings(8,50,6,35,50,('-30','110'),'5,000')+lite(9)+'\nbandwidth_kHz|9|/80/|1|VCE 5 V, IC 2 mA, 100 ohm, -3 dB',
 gaps={'creepage_mm':NOCREEP,'ctr_vs_current':UNREAD.format('Figure 5 (p. 11)'),'ctr_vs_temperature':UNREAD.format('Figure 7 (relative, p. 12)')},
 parts={**grades(10,RANK,lambda g:f'LTV-817S-TA1-{g}',lambda r,g:output(9,'##').replace('ctr_pct|9|##','ctr_pct|10|'+r),printed='LTV-817S',pkg=LS4,pins=FOUR),
        **grades(10,RANK,lambda g:f'LTV-817-{g}',lambda r,g:output(9,'##').replace('ctr_pct|9|##','ctr_pct|10|'+r),printed='LTV-817',pkg=drawn('DIP-4 (LTV-817)',[4.6,6.5,4],3,'Through hole: the sheet gives no hole pattern.'),pins=FOUR)})

F['lcsc/C33068'] = dict(maker=LO,family='Lite-On LTV-357T, phototransistor optocoupler',revision='BNC-OD-FC002/A4',summary='optocoupler with phototransistor, 3.75 kV, 35 V, current transfer ratio {what}',
 rows=ratings(5,50,6,35,50,('-55','110'),3750)+lite(6)+'\ntj_max_C|5|//125|1|both chips, absolute maximum',
 gaps={'creepage_mm':NOCREEP,'bandwidth_kHz':UNREAD.format('Figure 11, the frequency response (p. 9),'),'ctr_vs_current':UNREAD.format('The figure on p. 8'),'ctr_vs_temperature':UNREAD.format('Figure 7 (relative, p. 9)')},
 parts=grades(7,RANK,lambda g:f'LTV-357T-TP-{g}-G',lambda r,g:output(6,'##',sat='/0.2').replace('ctr_pct|6|##','ctr_pct|7|'+r),printed='LTV-357T',
              pkg=pack('SOP-4 (2.54 mm pitch)',[3.85,4.4,2.1],6.5,2.54,1,.8,4,'',12,'recommended foot print'),pins=FOUR))
F['lcsc/C115450'] = dict(maker=LO,family='Lite-On LTV-217, phototransistor optocoupler',revision='Rev.-, July 16, 2012',summary='optocoupler with phototransistor, 3 kV, 70 V, half-pitch package, current transfer ratio {what}',
 rows=ratings(5,50,6,70,50,('-55','110'),3000)+lite(6,'2/18','3/18','VCE 10 V, IC 2 mA, 100 ohm'),
 gaps={'creepage_mm':NOCREEP,'bandwidth_kHz':UNREAD.format('Figure 17, the frequency response (p. 10),'),'ctr_vs_current':'Figure 12 (p. 9) could be read from the page up to 2.5 mA only.'},
 notes=['The breakdown voltage of the collector is 80 V at 0.1 mA in the table; the rating is 70 V.'],
 figures=[(10,1,[(-12.51,5.103),(12.48,6.198),(37.49,5.966),(62.47,5.351),(87.48,4.708)],*CT,'ctr_pct',1,20,'collector current at IF 5 mA over 5 mA, one typical part','Figure 14')],
 parts=grades(7,RANK,lambda g:f'LTV-217-{g}-G',lambda r,g:output(6,'##',sat='/0.4',satcond='IF 8 mA, IC 2.4 mA',darkcond='VCE 50 V').replace('ctr_pct|6|##','ctr_pct|7|'+r),printed='LTV-217',
              pkg=drawn('SSOP-4 (1.27 mm pitch)',[2.6,4.4,2.1],3,'The sheet gives no land pattern.'),pins=FOUR))
F['lcsc/C10800'] = dict(maker=LO,family='Lite-On LTV-352T, photodarlington optocoupler',revision='BNC-OD-FC002/A4',summary='optocoupler with photodarlington, 3.75 kV, 300 V, current transfer ratio above {what}',
 rows=ratings(5,50,6,300,150,('-55','110'),3750)+'\n'+output(6,'1000/5000',sat='/1.2',satcond='IF 20 mA, IC 100 mA',dark='200',darkcond='VCE 200 V',cond='VCE 2 V, 25 C',at='1')+"""
input_vf_V|6|/1.2/1.4|1|IF 10 mA
input_capacitance_pF|6|/30/250|1|1 kHz
isolation_capacitance_pF|6|/0.6/1|1|1 MHz
bandwidth_kHz|6|1/7/|1|VCE 2 V, IC 20 mA, 100 ohm, -3 dB
rise_time_us|6|/100/300|1|VCE 2 V, IC 20 mA, 100 ohm|~
fall_time_us|6|/20/100|1|VCE 2 V, IC 20 mA, 100 ohm|~
switching_load_ohm|6|/100/|1||~
tj_max_C|5|//125|1|both chips, absolute maximum""",
 gaps={'creepage_mm':NOCREEP,'ctr_vs_current':UNREAD.format('The figure on p. 7'),'ctr_vs_temperature':UNREAD.format('The figure on p. 7')},
 parts={'LTV-352T':dict(what='1000 %',pkg=pack('SOP-4 (2.54 mm pitch)',[3.85,4.4,2.1],6.5,2.54,1,.8,4,'',11,'recommended foot print'),pins=FOUR)})

# --- UMW, Sharp, Toshiba
F['lcsc/C3008369'] = dict(maker='UMW',family='UMW PC817, phototransistor optocoupler',revision='Apr.2025',summary='optocoupler with phototransistor, 5 kV, 35 V, current transfer ratio {what}',
 rows=ratings(2,50,6,35,50,('-30','100'),'5,000').replace('isolation_kV|2|','isolation_kV|1|')+lite(3).replace('|1 MHz','|1 kHz')+'\nbandwidth_kHz|3|/80/|1|VCE 5 V, IC 2 mA, 100 ohm, -3 dB',
 gaps={'creepage_mm':NOCREEP,'ctr_vs_current':UNREAD.format('The figure on p. 5 or 6'),'ctr_vs_temperature':UNREAD.format('Figure 7 (relative, p. 6)')},
 ambiguities=[('document','isolation_kV','Page 1 names an insulation voltage of 5,000 Vrms; the table of the maximum ratings on page 2 prints 500 Vrms, beside a transient voltage of 6000 V.','5 kV, page 1')],
 parts=grades(4,'B:130/260 C:200/400 D:300/600',lambda g:f'UMW PC817{g}-S',lambda r,g:output(3,'##').replace('ctr_pct|3|##','ctr_pct|4|'+r),printed='PC817',
              pkg=drawn('SOP-4 (2.54 mm pitch, PC817-S)',[4.58,6.4,3.98],8,'The sheet gives no land pattern.'),pins=FOUR))

F['lcsc/C66405'] = dict(maker='Sharp',family='Sharp PC817, phototransistor optocoupler',revision='PC817X*CSP9F',summary='optocoupler with phototransistor, 5 kV, 80 V, current transfer ratio {what}',
 rows=ratings(6,50,6,80,50,('-30','100'),5).replace('channels_count|1|','channels_count|5|').replace('|0.001|','|1|')+lite(6)+'\nbandwidth_kHz|6|/80/|1|VCE 5 V, IC 2 mA, 100 ohm, -3 dB|~\n'+output(6,'##',darkcond='VCE 50 V').split('\n',1)[1],
 gaps={'creepage_mm':NOCREEP,'ctr_vs_current':'This sheet has no such figure.','ctr_vs_temperature':'This sheet has no such figure.'},
 parts={f'PC817X{k}CSP9F':dict(what=f'{lo} to {hi} %',rows=f'ctr_pct|3|{a}//{b}|20|IF 5 mA, VCE 5 V, 25 C; printed as a collector current of {a} to {b} mA|~',pkg=drawn('DIP-4 gull wing (PC817X)',[4.6,6.5,3.5],5,'The sheet gives no land pattern.'),pins=FOUR)
        for k,a,b,lo,hi in (('N','2.5','30',50,600),('1','4.0','8.0',80,160),('2','6.5','13',130,260),('3','10','20',200,400),('4','15','30',300,600))})
SO16 = dict(name='SOP-16 (SO16, 11-11F1)',body_mm=[10.3,4.55,2.1],lands_mm=rowgen.dual(16,6.3,1.27,1.2,.8),loc='p. 9 Fig. 13.1 land pattern')
F['lcsc/C60900'] = dict(maker='Toshiba',family='Toshiba TLP291, phototransistor optocoupler',revision='Rev.5.0',summary='four optocouplers with phototransistor, 2.5 kV, 80 V, current transfer ratio {what}',
 rows=ratings(2,50,5,80,50,('-55','110'),2500).replace('|/1/|1|one channel','|/4/|1|four channels')+"""
creepage_mm|2|5.0//|1|
tj_max_C|2|//125|1|both chips, absolute maximum
input_vf_V|3|1.1/1.20/1.4|1|IF 10 mA
input_capacitance_pF|3|/30/|1|1 MHz
isolation_capacitance_pF|3|/0.8/|1|1 MHz
ctr_at_mA|3|/5/|1|
dark_current_nA|3|/0.01/0.1|1000|VCE 48 V, 25 C; 50 uA at 85 C|~
vce_sat_V|3|//0.4|1|IF 8 mA, IC 2.4 mA|~
rise_time_us|4|/2/|1|VCC 10 V, IC 2 mA, 100 ohm|~
fall_time_us|4|/3/|1|VCC 10 V, IC 2 mA, 100 ohm|~
turn_off_us|4|/60/|1|saturated: 1.9 kohm, VCC 5 V, IF 16 mA|~
switching_load_ohm|4|/100/|1|""",
 gaps={'bandwidth_kHz':'The sheet gives switching times only.','ctr_vs_current':'Fig. 11.11 (p. 6) is a picture.','ctr_vs_temperature':'Fig. 11.13 (collector current, p. 7) is a picture.'},
 parts={m:dict(what=f'{r[0]} to {r[1]} %',printed='TLP291-4',rows=f'ctr_pct|3|{r[0]}//{r[1]}|1|IF 5 mA, VCE 5 V, 25 C|~\nctr_sat_pct|3|{r[2]}|1|IF 1 mA, VCE 0.4 V|~',pkg=SO16,pins=' '.join(['ANODE CATHODE']*4+['EMITTER COLLECTOR']*4))
        for m,r in {'TLP291-4(TP,E)':('50','400','/60/'),'TLP291-4(GB-TP,E)':('100','400','30//')}.items()})

# --- onsemi
G646 = pack('DIP-6 gull wing (CASE 646BY)',[8.51,6.35,4.8],9.02,2.54,1.52,1.78,6,'',10,'CASE 646BY mounting footprint')
CNY = {'1':'40//80','2':'63//125','3':'100//200','4':'160//320'}


def cny(m,ctr,at='VCE 5 V, 25 C'):
    base = m.startswith('CNY17') and m[5]!='F'
    lo,hi = ctr.split('//')
    return dict(what=f'{lo} to {hi} %',printed='CNY17'+m[5:7]+'M' if m.startswith('CNY17F') else m[:6]+'M' if base else 'MOC8106M',pkg=G646,pins='ANODE CATHODE NC EMITTER COLLECTOR '+('BASE' if base else 'NC'),
        rows=f'ctr_pct|4|{ctr}|1|IF 10 mA, {at}|~\nvce_sat_V|4|//0.4|1|'+('IF 5 mA, IC 0.5 mA|~' if m.startswith('MOC') else 'IF 10 mA, IC 2.5 mA|~')+
             ('' if m.startswith('MOC') else '\nrise_time_us|5|//4.0|1|IF 10 mA, VCC 5 V, 75 ohm|~\nfall_time_us|5|//3.5|1|IF 10 mA, VCC 5 V, 75 ohm|~\nswitching_load_ohm|5|/75/|1||~'),
        gaps=dict(rise_time_us='The table gives turn_on_us and turn_off_us for this part.',fall_time_us='The table gives turn_on_us and turn_off_us for this part.',switching_load_ohm='100 ohm holds for turn_on_us and turn_off_us.') if m.startswith('MOC') else {})


F['onsemi/cny17f4m-d'] = dict(maker='onsemi',family='onsemi CNY17, phototransistor optocoupler',revision='December, 2022 − Rev. 3',summary='optocoupler with phototransistor, 4.17 kV, 70 V, current transfer ratio {what}',
 rows=ratings(3,60,6,70,50,('-40','100'),'4170//').replace('isolation_kV|3|','isolation_kV|5|')+"""
tj_max_C|3|-40//125|1|absolute maximum|~
creepage_mm|2|7//|1|external creepage and clearance
isolation_working_V|2|/850/|1|peak
input_vf_V|4|1.0/1.15/1.50|1|IF 10 mA
input_capacitance_pF|4|/18/|1|1 MHz
isolation_capacitance_pF|5|/0.2/|1|1 MHz
ctr_at_mA|4|/10/|1|
dark_current_nA|4|/1/50|1|VCE 10 V, no input current
turn_on_us|5|/2.0/10.0|1|not saturated: IC 2 mA, VCC 10 V, 100 ohm
turn_off_us|5|/3.0/10.0|1|not saturated: IC 2 mA, VCC 10 V, 100 ohm""",
 gaps={'bandwidth_kHz':'The sheet gives switching times only.'},
 figures=[(6,0,(6.0,1.077),*CI,'ctr_ratio',1,1,'relative to IF 10 mA, VCE 5 V, 25 C','Figure 2',dict(tol=.012)),(6,1,(39.79,.95),*CT,'ctr_ratio',1,1,'IF 10 mA, relative to 25 C','Figure 3',dict(tol=.012))],
 parts={**{f'CNY17{k}SR2M':cny(f'CNY17{k}SR2M',CNY[k]) for k in CNY},**{f'CNY17F{k}SR2M':cny(f'CNY17F{k}SR2M',CNY[k]) for k in CNY},'MOC8106SR2M':cny('MOC8106SR2M','50//150','VCE 10 V, 25 C')})

F['onsemi/h11a1m-d'] = dict(maker='onsemi',family='onsemi H11A, phototransistor optocoupler',revision='November, 2021 − Rev. 2',summary='optocoupler with phototransistor and base pin, 4.17 kV, 30 V, current transfer ratio above {what}',
 rows=ratings(3,60,6,30,50,('-40','100'),'4170//').replace('isolation_kV|3|','isolation_kV|4|').replace('collector_max_mA|3|//50|1|absolute maximum\n','')+"""
tj_max_C|3|-40//125|1|absolute maximum|~
creepage_mm|2|7//|1|external creepage and clearance
isolation_working_V|2|/850/|1|peak
input_vf_V|4|/1.18/1.50|1|IF 10 mA
isolation_capacitance_pF|4|/0.2/|1|1 MHz
ctr_pct|4|50//|1|IF 10 mA, VCE 10 V, 25 C
ctr_at_mA|4|/10/|1|
vce_sat_V|4|//0.4|1|IF 10 mA, IC 0.5 mA
dark_current_nA|4|/1/50|1|VCE 10 V, no input current
turn_on_us|4|/2/|1|not saturated: IF 10 mA, VCC 10 V, 100 ohm
turn_off_us|4|/2/|1|IF 10 mA, VCC 10 V, 100 ohm""",
 gaps={'collector_max_mA':'The sheet gives no collector current rating.','bandwidth_kHz':'The sheet gives switching times only.','rise_time_us':'The sheet gives turn_on_us and turn_off_us.','fall_time_us':'The sheet gives turn_on_us and turn_off_us.','switching_load_ohm':'100 ohm holds for turn_on_us and turn_off_us.'},
 figures=[(5,1,(7.082,1.075),*CI,'ctr_ratio',1,1,'VCE 5 V, relative to IF 10 mA, 25 C','Figure 2',dict(tol=.012)),(5,2,(9.621,1.03),*CT,'ctr_ratio',1,1,'IF 10 mA, VCE 5 V, relative to 25 C','Figure 3',dict(tol=.012))],
 parts={'H11A1SR2M':dict(what='50 %',pkg=dict(G646,loc='p. 9 CASE 646BY mounting footprint'),pins='ANODE CATHODE NC EMITTER COLLECTOR BASE')})

G709 = pack('DIP-4 gull wing (CASE 709AH)',[4.6,6.5,3.85],9.2,2.54,1.3,1.5,4,'',11,'CASE 709AH land pattern')
F['onsemi/fod814-d'] = dict(maker='onsemi',family='onsemi FOD817, phototransistor optocoupler',revision='November, 2024 − Rev. 10',summary='optocoupler with phototransistor, 5 kV, 70 V, current transfer ratio {what}',
 rows=ratings(3,50,6,70,50,('-55','110'),'5000//').replace('ambient_max_C|3|','ambient_max_C|2|').replace('isolation_kV|3|','isolation_kV|4|')+"""
tj_max_C|2|-55//125|1|absolute maximum|~
theta_jc_K_W|2|/210/|1|
creepage_mm|2|7//|1|external creepage and clearance
isolation_working_V|2|/850/|1|peak
input_vf_V|3|/1.2/1.4|1|IF 20 mA
input_capacitance_pF|3|/30/250|1|1 kHz
isolation_capacitance_pF|4|/0.6/1.0|1|1 MHz
rise_time_us|4|/4/18|1|VCE 2 V, IC 2 mA, 100 ohm|~
fall_time_us|4|/3/18|1|VCE 2 V, IC 2 mA, 100 ohm|~
switching_load_ohm|4|/100/|1||~""",
 gaps={'bandwidth_kHz':'The table gives the cut-off frequency of the FOD814 only.'},
 figures=[(5,3,(9.052,125),*CI,'ctr_pct',1,1,'VCE 5 V, 25 C, one typical part','Figure 8',dict(tol=.012)),(6,0,(3.451,102.4),*CT,'ctr_ratio',1,.01,'IF 5 mA, VCE 5 V, relative to 25 C','Figure 11',dict(tol=.012))],
 parts={**grades(3,RANK,lambda g:f'FOD817{g}SD',lambda r,g:output(3,r),printed='FOD817',pkg=G709,pins=FOUR),
        **grades(3,'B:130/260 C:200/400',lambda g:f'FOD817{g}',lambda r,g:output(3,r),printed='FOD817',pkg=drawn('DIP-4 (CASE 646CA)',[4.6,6.5,4.6],9,'Through hole: the sheet gives no hole pattern.'),pins=FOUR)})

M8801 = {'A':('80/120/160','35//230','65/108/150','/0.17/0.40','0.3'),'B':('130/195/260','65//360','90/168/245','/0.17/0.40','0.45'),'C':('200/300/400','100//560','140/238/380','/0.18/0.40','0.75')}
MFP4 = pack('SSOP-4 (1.27 mm pitch, CASE 100AL)',[2.5,4.4,2.39],6.35,1.27,1.52,.61,4,'7.87 4.83 1.52 0.61 1.27',10,'CASE 100AL land pattern')
F['onsemi/fodm8801a-d'] = dict(maker='onsemi',family='onsemi FODM8801, high-temperature phototransistor optocoupler',revision='December, 2022 − Rev. 7',summary='optocoupler with phototransistor to 125 C, 3.75 kV, 75 V, half-pitch package, current transfer ratio {what}',
 rows=ratings(2,20,6,75,30,('-40','125'),'3,750//').replace('isolation_kV|2|','isolation_kV|3|')+"""
tj_max_C|2|-40//140|1|absolute maximum
creepage_mm|2|5//|1|external creepage and clearance
isolation_working_V|2|/565/|1|peak
input_vf_V|3|1.00/1.35/1.80|1|IF 1 mA, -40 to 125 C
input_capacitance_pF|3|/30/|1|1 MHz
isolation_capacitance_pF|3|/0.3/0.5|1|1 MHz
ctr_at_mA|4|/1.0/|1||~
dark_current_nA|3|//100|1|VCE 75 V, 25 C, no input current; 50 uA at 50 V over temperature
turn_on_us|5|1/6/20|1|saturated: IF 1.6 mA, VCC 5 V, 750 ohm|~
turn_off_us|5|1/6/20|1|saturated: IF 1.6 mA, VCC 5 V, 750 ohm; 40 at 4.7 kohm|~
rise_time_us|5|/5/|1|IF 1.6 mA, VCC 5 V, 750 ohm|~
fall_time_us|5|/5.5/|1|IF 1.6 mA, VCC 5 V, 750 ohm|~
switching_load_ohm|5|/0.75/|1000||~
dvdt_immunity_V_ns|5|/20/|1|4.7 kohm, 1000 V|~""",
 gaps={'bandwidth_kHz':'The sheet gives switching times only.'},
 figures=[(6,3,(9.806,.7701),*CI,'ctr_ratio',1,1,'relative to IF 1 mA, VCE 5 V, 25 C','Figure 4',dict(ends={(6,440,400):(('log!',.1,100),('log!',.1,10))})),
          (6,5,(116.1,.8658),*CT,'ctr_ratio',1,1,'IF 1 mA, VCE 5 V, relative to 25 C','Figure 6',dict(tol=.012))],
 parts={f'FODM8801{g}R2':dict(what=f'{a.split("/")[0]} to {a.split("/")[2]} % at 1 mA',printed=f'FODM8801{g}',pkg=MFP4,pins=FOUR,rows=f"""ctr_pct|4|{a}|1|IF 1 mA, VCE 5 V, 25 C|~
ctr_hot_pct|4|{b}|1|IF 1 mA, VCE 5 V, -40 to 125 C|~
ctr_sat_pct|4|{c}|1|IF 1 mA, VCE 0.4 V, 25 C|~
vce_sat_V|4|{d}|1|IF 1 mA, IC {e} mA|~""") for g,(a,b,c,d,e) in M8801.items()})

# --- logic outputs
SMD8 = pack('DIP-8 gull wing (option S1)',[9.76,6.6,3.6],9.24,2.54,1.83,1.71,8,'',12)
SMD6 = pack('DIP-6 gull wing (option S1)',[7.12,6.5,3.6],9.24,2.54,1.83,1.71,6,'',8)
F['lcsc/C110020'] = dict(maker=EV,family='Everlight 6N137 / EL26xx, logic gate optocoupler',revision='DPC-0000120 Rev.8',summary='optocoupler with enable and open-collector logic output, 10 MBd, 5 kV{what}',
 rows="""channels_count|1|/1/|1|one channel|~
input_abs_max_mA|2|//50|1|absolute maximum, continuous
input_reverse_max_V|2|//5|1|absolute maximum
isolation_kV|2|/5000/|0.001|rms, one minute
ambient_max_C|2|-40//85|1|operating temperature|~
supply_abs_max_V|2|//7.0|1|absolute maximum
output_max_mA|2|//50|1|absolute maximum
input_vf_V|3|/1.4/1.8|1|IF 10 mA, -40 to 85 C
input_capacitance_pF|3|/60/|1|1 MHz
input_threshold_mA|3|/2.5/5|1|VCC 5.5 V, output 0.6 V at 13 mA|~
output_low_V|3|/0.35/0.6|1|IF 5 mA, 13 mA|~
quiescent_uA|3|/9/13|1000|output low, VCC 5.5 V
en_high_V|3|2.0//|1|
en_low_V|3|//0.8|1|
propagation_delay_on_ns|4|/40/75|1|to the output low: IF 7.5 mA, VCC 5 V, 350 ohm, 15 pF, 25 C
propagation_delay_off_ns|4|/35/75|1|to the output high: IF 7.5 mA, VCC 5 V, 350 ohm, 15 pF, 25 C
rise_time_ns|4|/40/|1|350 ohm, 15 pF|~
fall_time_ns|4|/10/|1|350 ohm, 15 pF|~
switching_load_ohm|4|/350/|1||~""",
 gaps={'creepage_mm':NOCREEP,'isolation_capacitance_pF':'The sheet gives none.','supply_V':'The sheet gives no operating range; the tables hold at 5 and 5.5 V.'},
 ambiguities=[('document','propagation_delay_on_ns propagation_delay_off_ns','The table on page 4 gives 35 ns typ in the row "to output High level", under the symbol TPHL, and 40 ns in the row "to output Low level", under TPLH. By the words of the rows and their notes 5 and 6 the output falls after 40 ns and rises after 35 ns; by the symbols it falls after 35 ns and rises after 40 ns. The maximum is 75 ns either way.','the words and the notes: 40 ns to the output low, 35 ns to the output high')],
 parts={m:dict(what=w,printed=pr,pkg=SMD8,pins='NC ANODE CATHODE NC GND VOUT VE VCC',rows=f'dvdt_immunity_V_ns|4|{k}//|0.001|output high; RL 350 ohm, 25 C|~' if k else '',gaps={} if k else {'dvdt_immunity_V_ns':'The table has a dash for the 6N137.'})
        for m,w,pr,k in (('6N137S1(TA)','','6N137',''),('EL2601S1(TA)',', 5 kV/us','EL2601','5,000'),('EL2611S1(TA)',', 10 kV/us','EL2611','10,000'))})
for q in F['lcsc/C110020']['parts'].values():                                                     # printed with a thousands comma
    if q['rows']:
        v = q.pop('rows').split('|')[2][:-2]
        q['calc'] = dict(dvdt_immunity_V_ns=(dict(min=float(v.replace(',',''))/1000),f'output high or low, 350 ohm, 25 C, common mode of {"50" if v=="5,000" else "400"} V peak to peak; printed as {v} V/us','p. 4 switching characteristics'))
S38 = pack('DIP-8 gull wing (6N138S)',[9.68,6.5,3.85],9,2.54,1.3,1.5,8,'',15,'recommended foot print')
F['lcsc/C571211'] = dict(maker=LO,family='Lite-On 6N138, photodarlington logic optocoupler',revision='BNS-OD-FC002/A4',summary='optocoupler with split darlington output for low input current, 5 kV, current transfer ratio {what}',
 rows="""channels_count|1|/1/|1|one channel|~
input_abs_max_mA|6|//20|1|absolute maximum, average
input_reverse_max_V|6|//5|1|absolute maximum
isolation_kV|6|/5000/|0.001|rms
ambient_max_C|6|-40//85|1|operating temperature|~
output_max_mA|6|//50|1|absolute maximum
input_vf_V|7|/1.1/1.7|1|IF 1.6 mA
input_capacitance_pF|7|/60/|1|1 MHz
quiescent_uA|7|/0.4/1.5|1000|output low, IF 1.6 mA, VCC 18 V
dvdt_immunity_V_ns|8|1/10/|1|10 V, 2.2 kohm, output high and low|~""",
 gaps={'creepage_mm':NOCREEP,'isolation_capacitance_pF':'The sheet gives none.','input_threshold_mA':'A darlington without threshold: ctr_pct at ctr_at_mA is guaranteed.'},
 parts={f'{m}S-TA1-L':dict(what=w,printed=m,pkg=S38,pins='NC ANODE CATHODE NC GND VO VB VCC',rows=x,calc=dict(supply_V=(dict(min=4.5,max=5.5),'the range the tables hold for; the absolute maximum is '+v+' V','p. 7 note below the table')))
        for m,w,v,x in (('6N138','300 to 2600 % at 1.6 mA','7','''ctr_pct|7|300/1600/2600|1|IF 1.6 mA, output 0.4 V, VCC 4.5 V, 25 C|~
ctr_at_mA|7|/1.6/|1||~
supply_abs_max_V|6|//7|1|absolute maximum|~
output_low_V|7|/0.1/0.4|1|IF 1.6 mA, 4.8 mA, VCC 4.5 V|~
propagation_delay_on_ns|8|/1.6/10|1000|tPHL: IF 1.6 mA, 2.2 kohm|~
propagation_delay_off_ns|8|/10/35|1000|tPLH: IF 1.6 mA, 2.2 kohm|~
switching_load_ohm|8|/2.2/|1000||~'''),('6N139','400 to 5000 % at 0.5 mA','18','''ctr_pct|7|400/2000/5000|1|IF 0.5 mA, output 0.4 V, VCC 4.5 V, 25 C|~
ctr_at_mA|7|/0.5/|1||~
supply_abs_max_V|6|//18|1|absolute maximum|~
output_low_V|7|/0.1/0.4|1|IF 0.5 mA, 2 mA, VCC 4.5 V|~
propagation_delay_on_ns|8|/5/25|1000|tPHL: IF 0.5 mA, 4.7 kohm; 0.1 typ, 1 max at 12 mA, 270 ohm|~
propagation_delay_off_ns|8|/18/60|1000|tPLH: IF 0.5 mA, 4.7 kohm; 2 typ, 7 max at 12 mA, 270 ohm|~
switching_load_ohm|8|/4.7/|1000||~'''))})
F['lcsc/C78589'] = dict(maker=EV,family='Everlight H11L, Schmitt trigger optocoupler',revision='DPC-0000022 Rev.7',summary='optocoupler with Schmitt trigger and open-collector output, 1 MHz, 5 kV, on at {what} mA',
 rows="""channels_count|1|/1/|1|one channel|~
input_abs_max_mA|2|//60|1|absolute maximum, continuous
input_reverse_max_V|2|//6|1|absolute maximum
isolation_kV|2|/5000/|0.001|rms, one minute
ambient_max_C|2|-55//100|1|operating temperature|~
output_max_mA|2|//50|1|absolute maximum
supply_abs_max_V|2|//16|1|allowed range
supply_V|3|3//15|1|
input_vf_V|3|/1.15/1.5|1|IF 10 mA
input_capacitance_pF|3|//100|1|1 MHz
input_off_mA|3|/1/|1|VCC 5 V, 270 ohm|~
quiescent_uA|3|/1.6/5|1000|IF 10 mA, VCC 5 V
output_low_V|3|//0.4|1|VCC 5 V, 270 ohm, IF at the largest turn-on current|~
propagation_delay_on_ns|3|//4|1000|turn-on time; VCC 5 V, 270 ohm|~
propagation_delay_off_ns|3|//4|1000|turn-off time; VCC 5 V, 270 ohm|~
switching_load_ohm|3|/270/|1||~""",
 gaps={'creepage_mm':NOCREEP,'isolation_capacitance_pF':'The sheet gives none.','dvdt_immunity_V_ns':'The sheet gives none.'},
 parts={f'H11L{k}S1(TA)':dict(what=v,printed=f'H11L{k}',pkg=SMD6,pins='ANODE CATHODE NC VO GND VCC',rows=f'input_threshold_mA|3|//{v}|1|VCC 5 V, 270 ohm|~') for k,v in (('1','1.6'),('2','10'),('3','5'))})
F['lcsc/C899473'] = dict(maker='onsemi',family='onsemi H11L, Schmitt trigger optocoupler',revision='June, 2020 − Rev. 3',summary='optocoupler with Schmitt trigger and open-collector output, 1 MHz, 4.17 kV, on at {what} mA',
 rows="""channels_count|1|/1/|1|one channel|~
input_abs_max_mA|2|//30|1|absolute maximum, continuous
input_reverse_max_V|2|//6|1|absolute maximum
output_max_mA|2|//50|1|absolute maximum
supply_abs_max_V|2|//16|1|allowed range
isolation_kV|3|/4170/|0.001|rms, one minute
isolation_working_V|2|/850/|1|peak
creepage_mm|2|7//|1|external creepage and clearance
ambient_max_C|2|-40//85|1|operating temperature|~
tj_max_C|2|-40//125|1|absolute maximum|~
supply_V|3|3//15|1|
input_vf_V|3|/1.2/1.5|1|IF 10 mA
input_capacitance_pF|3|//100|1|1 MHz
isolation_capacitance_pF|3|/0.4/0.6|1|1 MHz
input_off_mA|3|0.3/1.0/|1|VCC 5 V, 270 ohm|~
quiescent_uA|3|/1.6/5.0|1000|IF 10 mA, VCC 5 V
output_low_V|3|/0.2/0.4|1|VCC 5 V, 270 ohm, IF at the largest turn-on current|~
propagation_delay_on_ns|3|/1.0/4.0|1000|turn-on time; VCC 5 V, 270 ohm|~
propagation_delay_off_ns|3|/1.2/4.0|1000|turn-off time; VCC 5 V, 270 ohm|~
switching_load_ohm|3|/270/|1||~""",
 gaps={'dvdt_immunity_V_ns':'The sheet gives none.'},
 parts={f'H11L{k}SR2M':dict(what=v,printed=f'H11L{k}M',pkg=dict(G646,loc='p. 7 CASE 646BY mounting footprint'),pins='ANODE CATHODE NC VO GND VCC',rows=f'input_threshold_mA|3|//{v}|1|VCC 5 V, 270 ohm|~') for k,v in (('1','1.6'),('2','10.0'),('3','5.0'))})
F['lcsc/C107626'] = dict(maker='Toshiba',family='Toshiba TLP2361, high-speed logic optocoupler',revision='Rev.5.0',summary='optocoupler with totem-pole logic output, 15 MBd, 3.75 kV, 2.7 to 5.5 V, on at 1.6 mA',
 rows="""channels_count|1|/1/|1|one channel|~
input_abs_max_mA|3|//10|1|absolute maximum, continuous
input_reverse_max_V|3|//5|1|absolute maximum
output_max_mA|3|//10|1|absolute maximum
supply_abs_max_V|3|//6|1|absolute maximum
ambient_max_C|3|-40//125|1|operating temperature|~
isolation_kV|3|/3750/|0.001|rms, one minute
supply_V|3|2.7//5.5|1|recommended operating conditions
input_vf_V|4|1.35/1.50/1.65|1|IF 2 mA
input_capacitance_pF|4|/20/|1|1 MHz
input_threshold_mA|4|/0.5/1.6|1|-40 to 125 C; 1.3 to 105 C|~
output_low_V|4|/0.12/0.4|1|IF 2 mA, 3.2 mA
quiescent_uA|4|/0.65/1.0|1000|output low, IF 2 mA|~
creepage_mm|2|5.0//|1|
isolation_capacitance_pF|4|/0.8/|1|1 MHz
propagation_delay_on_ns|5|/49/80|1|high to low: IF 2 mA, input resistance 1.68 kohm, 15 pF|~
propagation_delay_off_ns|5|/39/80|1|low to high: IF 2 mA, input resistance 1.68 kohm, 15 pF|~
dvdt_immunity_V_ns|5|20/25/|1|1000 V, 25 C|~""",
 gaps={'switching_load_ohm':'A totem-pole output: the delays hold with 15 pF.'},
 parts={'TLP2361(TPL,E':dict(printed='TLP2361',pkg=dict(name='SOP-6 (SO6, 5 pins, 11-4L1S)',body_mm=[3.7,4.55,2.1],lands_mm=[x for x in rowgen.dual(6,6.3,1.27,1.2,.8) if str(x[0])!='2'],loc='p. 11 land pattern'),pins='ANODE - CATHODE GND VO VCC')})


if __name__=='__main__':
    sys.exit(rowgen.main('optocoupler',F,__doc__))
