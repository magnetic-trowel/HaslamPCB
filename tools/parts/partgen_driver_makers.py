# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of gate drivers (class gate_driver) of Microchip, ST, Fortior, EG Micro, Renesas, ROHM, Broadcom, Toshiba, Skyworks and others.

    partgen_driver_makers.py CACHE MPN... | all [--show]          rowgen.py describes the entries, partgen_driver.py what the values mean

Delays are named after the edge of the output, also where the sheet names them after the edge of the input.
"""
import re
import sys

import rowgen
from partgen_driver import HOLO,IRFAM,IRSO8,JTA,NODEAD,ONE,P3,TWO,UV2,VCCONLY,edges,ir,less

F = {}
NOUV = {k:'The sheet states no undervoltage lockout.' for k in ('uvlo_rising_V','uvlo_falling_V')}
NOBUV = 'The sheet states no lockout of the boot supply.'
NOMATCH = 'The sheet gives no matching of the channels.'
NOTJ = 'The sheet gives no junction temperature.'
NOTHETA = 'The sheet gives no thermal resistance.'
NOLOAD = 'The sheet gives no output resistance and no output drop at a stated current.'
SO8 = lambda loc,l=4.9,w=3.9,h=1.75:dict(name='SOIC-8',body_mm=[l,w,h],loc=loc)

# --- Microchip, low side: one table at 25 C on the page `ec`, the thermal data on the next
MICROCHIP_NOTE = 'No undervoltage lockout: below 4.5 V the output follows the input with less and less drive, and the transistor may be left half on.'


def microchip(ec,load,vmax='22',out='|/7/9|1|10 mA, VDD 18 V, both transistors',peak='1.5',tr='',tf='',d1='',d2='',on='',off='',theta='155',fig=9,inverting=False,channels=2,at=', 25 C'):
    rise,fall = (d2,d1) if inverting else (d1,d2)
    edge = lambda k:f'VDD 18 V, {load} pF, input {k}{at}'
    high,low = out if isinstance(out,tuple) else (out,out)
    return f"""supply_V|{ec}|4.5//18|1|operating range of the table
supply_abs_max_V|{ec}|//{vmax}|1|VDD
input_high_V|{ec}|2.4//|1|
input_low_V|{ec}|//0.8|1|
source_current_A|{ec}|/{peak}/|1|peak, VDD 18 V
sink_current_A|{ec}|/{peak}/|1|peak, VDD 18 V
rout_high_ohm|{ec}{high}
rout_low_ohm|{ec}{low}
rise_time_ns|{ec}|{tr}|1|VDD 18 V, {load} pF, 10 to 90 %{at}
fall_time_ns|{ec}|{tf}|1|VDD 18 V, {load} pF, 90 to 10 %{at}
propagation_delay_on_ns|{ec}|{rise}|1|{edge('falling' if inverting else 'rising')}
propagation_delay_off_ns|{ec}|{fall}|1|{edge('rising' if inverting else 'falling')}
quiescent_uA|{ec}|{off}|1000|inputs at 0 V
quiescent_on_uA|{ec}|{on}|1000|inputs at 3 V
switching_load_nF|{fig}|/{load}/|0.001|load of the switching times
switching_supply_V|{fig}|/18/|1|VDD of the switching times
tj_abs_max_C|{ec+1}|//150|1|maximum junction temperature
theta_ja_K_W|{ec+1}|/{theta}/|1|"""


def count(n,where='p. 1 package types'):
    return dict(channels_count=(dict(typ=n),'outputs of the pin table, counted',where))


TJ150 = dict(tj_max_C='The sheet gives a maximum junction temperature of 150 C and an operating range for the ambient only.')
IN2 = 'NC INA GND INB {} VDD {} NC'
DUAL = 'dual {} {} low-side gate driver, 4.5 to 18 V, no undervoltage lockout'
OA = SO8('p. 14 8-Lead Plastic Small Outline (OA), nominal length and width, maximum height')
for mpn,inv,pins in (('TC4426AEOA','inverting',('OUTB*','OUTA*')),('TC4427AEOA','non-inverting',('OUTB','OUTA')),('TC4428AEOA','inverting and non-inverting',('OUTB','OUTA*'))):
    F.setdefault('lcsc/C18690',dict(maker='Microchip Technology',family='Microchip TC4426A, TC4427A, TC4428A, dual low-side driver',revision='DS21423F',summary='{what}',calc=count(2),gaps=dict(NOUV,**TJ150,delay_matching_ns=NOMATCH),
        notes=[MICROCHIP_NOTE,NODEAD],rows='',parts={}))['parts'][mpn] = dict(printed=mpn[:7],pkg=OA,pins=IN2.format(*pins),what=DUAL.format('1.5 A',inv),
        rows=microchip(3,1000,tr='/25/35',tf='/25/35',d1='/30/35',d2='/30/35',on='/1.0/2.0',off='/0.1/0.2',inverting=inv=='inverting')+'SO-8',
        notes=['The delays named rising and falling are those of the non-inverting channel B; both delays are the same in the table.'] if ' and ' in inv else [])
OA22 = dict(name='SOIC-8',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.4,1.27,1.55,.6),numbers='',loc='p. 21 recommended land pattern C04-2057A: rows 5.40 mm apart, pads 0.60 x 1.55 mm; p. 20 body nominal, height maximum')
for mpn,inv,pins in (('TC4426EOA','inverting',('OUTB*','OUTA*')),('TC4427EOA','non-inverting',('OUTB','OUTA')),('TC4428EOA','inverting and non-inverting',('OUTB','OUTA*'))):
    F.setdefault('lcsc/C636891',dict(maker='Microchip Technology',family='Microchip TC4426, TC4427, TC4428, dual low-side driver',revision='DS20001422G',summary='{what}',calc=count(2),gaps=dict(NOUV,**TJ150,delay_matching_ns=NOMATCH),
        notes=[MICROCHIP_NOTE,NODEAD],rows='',parts={}))['parts'][mpn] = dict(printed=mpn[:6],pkg=OA22,pins=IN2.format(*pins),what=DUAL.format('1.5 A',inv),
        rows=microchip(3,1000,out='|/7/10|1|10 mA, VDD 18 V, both transistors',tr='/19/30',tf='/19/30',d1='/20/30',d2='/40/50',on='//4.5',off='//0.4',fig=10,inverting=inv=='inverting')+'SO-8',
        notes=['The delays are those of the non-inverting channel B; on the inverting channel A they change places.'] if ' and ' in inv else [])
OA24 = SO8('p. 14 8-Lead Plastic Small Outline (OA), nominal length and width, maximum height')
for mpn,inv,pins in (('TC4423AVOA','inverting',('OUTB*','OUTA*')),('TC4424AVOA','non-inverting',('OUTB','OUTA')),('TC4425AVOA','inverting and non-inverting',('OUTB','OUTA*'))):
    F.setdefault('lcsc/C44150',dict(maker='Microchip Technology',family='Microchip TC4423A, TC4424A, TC4425A, dual low-side driver',revision='DS21998B',summary='{what}',calc=count(2),gaps=dict(NOUV,**TJ150,delay_matching_ns=NOMATCH),
        notes=[MICROCHIP_NOTE,NODEAD],rows='',parts={}))['parts'][mpn] = dict(printed=mpn[:7],pkg=OA24,pins=IN2.format(*pins),what=DUAL.format('3 A (4.5 A peak typical)',inv),
        rows=microchip(3,1800,vmax='20',out=('|/2.2/3.0|1|10 mA, VDD 18 V','|/2.8/3.5|1|10 mA, VDD 18 V'),peak='4.5',tr='/12/21',tf='/12/21',d1='/40/48',d2='/41/48',on='/1.0/2.0',off='/0.15/0.25',theta='163',fig=10,inverting=inv=='inverting')+'SO-8',
        notes=['The delays are those of the non-inverting channel B; on the inverting channel A they change places.'] if ' and ' in inv else [])
OA20 = SO8('p. 16 8-Lead Plastic Small Outline (OA), nominal length and width, maximum height')
for mpn,inv,o in (('TC4420EOA','non-inverting','OUT'),('TC4429EOA','inverting','OUT*')):
    F.setdefault('lcsc/C48733',dict(maker='Microchip Technology',family='Microchip TC4420, TC4429, single low-side driver',revision='DS21419D',summary='{what}',calc=count(1),gaps=dict(NOUV,**TJ150),notes=[MICROCHIP_NOTE,'Pins 1 and 8 (VDD), 4 and 5 (GND) and 6 and 7 (output) are pairs; the sheet asks for both of each to be connected.'],rows='',parts={}))['parts'][mpn] = dict(
        printed=mpn[:6],pkg=OA20,pins=f'VDD IN NC GND GND {o} {o} VDD',what=f'single 6 A {inv} low-side gate driver, 4.5 to 18 V, no undervoltage lockout',
        rows=microchip(3,2500,vmax='20',out=('|/2.1/2.8|1|10 mA, VDD 18 V','|/1.5/2.5|1|10 mA, VDD 18 V'),peak='6.0',tr='/25/35',tf='/25/35',d1='/55/75',d2='/55/75',on='/0.45/1.5',off='',inverting=inv=='inverting').replace('/2500/|0.001','/2,500/|0.001')+'SO-8\nquiescent_uA|3|/55/150|1|input at 0 V')
SOT5 = dict(name='SOT-23-5',body_mm=[2.9,1.55,1.45],loc='p. 14 5-lead SOT-23 (OT) C04-091B: middles of the printed limits (2.70 to 3.10, 1.30 to 1.80 mm), height maximum')
for mpn,inv,pins in (('MCP1415T-E/OT','inverting','NC VDD IN GND OUT*'),('MCP1416T-E/OT','non-inverting','NC VDD IN GND OUT'),('MCP1415RT-E/OT','inverting','NC GND IN OUT* VDD'),('MCP1416RT-E/OT','non-inverting','NC GND IN OUT VDD')):
    F.setdefault('lcsc/C83775',dict(maker='Microchip Technology',family='Microchip MCP1415, MCP1416, single low-side driver',revision='DS22092C',summary='{what}',calc=count(1),gaps=dict(NOUV,**TJ150),notes=[MICROCHIP_NOTE,'The parts with R in the number have supply, ground and output on other pins.'],rows='',parts={}))['parts'][mpn] = dict(
        pkg=SOT5,pins=pins,what=f'single 1.5 A {inv} low-side gate driver, 4.5 to 18 V, no undervoltage lockout',
        rows=microchip(3,1000,vmax='20',out=('|/6/7.5|1|10 mA, VDD 18 V','|/4/5.5|1|10 mA, VDD 18 V'),tr='/20/25',tf='/20/25',d1='/41/50',d2='/48/55',on='/0.65/1.1',off='/0.1/0.15',theta='256',fig=11,inverting=inv=='inverting')+'SOT-23-5')
MIC8 = dict(name='SOIC-8',body_mm=[4.93,3.94,1.73],lands_mm=rowgen.dual(8,5.5,1.27,2.2,.7),loc='p. 11 8-lead SOICN outline and land pattern: rows 5.50 mm apart, pads 0.70 x 2.20 mm; body nominal, height maximum')
MIC26 = """supply_V|3|4.5//18|1|operating ratings
supply_abs_max_V|3|//22|1|VS
input_high_V|3|2.4//|1|25 C; the input switches at 1.4 V typ
input_low_V|3|//0.8|1|25 C; the input switches at 1.1 V typ
source_current_A|3|/1.5/|1|peak
sink_current_A|3|/1.5/|1|peak
rout_high_ohm|3|/6/10|1|10 mA, VS 18 V, both transistors
rout_low_ohm|3|/6/10|1|10 mA, VS 18 V, both transistors
rise_time_ns|3|/18/30|1|VS 18 V, 1 nF, 10 to 90 %, 25 C
fall_time_ns|3|/15/20|1|VS 18 V, 1 nF, 90 to 10 %, 25 C
quiescent_uA|4|/0.18/0.4|1000|both inputs at 0 V, 25 C
quiescent_on_uA|4|0.6/1.4/4.5|1000|both inputs at 3 V, 25 C
switching_load_nF|5|/1000/|0.001|load of the switching times
switching_supply_V|5|/18/|1|VS of the switching times
tj_abs_max_C|4|//150|1|maximum junction temperature
tj_max_C|4|-40//85|1|operating range of the Y grade
theta_ja_K_W|4|/120/|1|SOIC-8
theta_jc_K_W|4|/75/|1|SOIC-8
propagation_delay_{0}_ns|3|/17/30|1|VS 18 V, 1 nF, input rising, 25 C
propagation_delay_{1}_ns|3|/23/50|1|VS 18 V, 1 nF, input falling, 25 C"""
for mpn,inv,pins in (('MIC4426YM','inverting',('OUTB*','OUTA*')),('MIC4427YM','non-inverting',('OUTB','OUTA')),('MIC4428YM','inverting and non-inverting',('OUTB','OUTA*'))):
    F.setdefault('lcsc/C637538',dict(maker='Microchip Technology',family='Microchip (Micrel) MIC4426, MIC4427, MIC4428, dual low-side driver',revision='DS20006202A',summary='{what}',calc=count(2),gaps=dict(NOUV,delay_matching_ns=NOMATCH),notes=[MICROCHIP_NOTE,NODEAD],rows='',parts={}))['parts'][mpn] = dict(
        printed=mpn[:7],pkg=MIC8,pins=IN2.format(*pins),what=DUAL.format('1.5 A',inv),rows=MIC26.format(*(('off','on') if inv=='inverting' else ('on','off'))),
        notes=['The delays are those of the non-inverting channel B; on the inverting channel A they change places.'] if ' and ' in inv else [])
SOT143 = dict(name='SOT-143-4',body_mm=[2.92,1.30,1.12],lands_mm=[[1,-.75,1.1,1.2,1.44],[2,.95,1.1,1.0,1.44],[3,.95,-1.1,1.0,1.44],[4,-.95,-1.1,1.0,1.44]],loc='p. 16 outline and land pattern: rows 2.20 mm apart, pads 1.44 mm long, the one of pin 1 1.20 mm wide, the others 1.00 mm; middles 1.70 and 1.90 mm apart; height maximum')
F['lcsc/C515508'] = dict(maker='Microchip Technology',family='Microchip (Micrel) MIC4416, MIC4417, single low-side driver',revision='DS20006077A',summary='single 1.2 A {what} low-side gate driver in a four-lead package, 4.5 to 18 V, no undervoltage lockout',calc=count(1),gaps=NOUV,notes=[MICROCHIP_NOTE],
 rows="""supply_V|3|4.5//18|1|operating ratings
supply_abs_max_V|3|//20|1|VS
input_abs_max_V|3|-20//20|1|CTL
input_high_V|4|2.4//|1|
input_low_V|4|//0.8|1|
source_current_A|1|/1.2/|1|nominal peak|text
sink_current_A|1|/1.2/|1|nominal peak|text
rout_high_ohm|4|/3.5/10|1|10 mA, VS 18 V
rout_low_ohm|4|/3.5/10|1|10 mA, VS 18 V
rout_high_5V_ohm|4|/7.6/|1|10 mA, VS 5 V
rout_low_5V_ohm|4|/7.8/|1|10 mA, VS 5 V
rise_time_ns|4|/14/40|1|VS 18 V, 1 nF, 10 to 90 %
fall_time_ns|4|/16/40|1|VS 18 V, 1 nF, 90 to 10 %
rise_time_5V_ns|4|/24/|1|VS 5 V, 1 nF, 10 to 90 %
fall_time_5V_ns|4|/28/|1|VS 5 V, 1 nF, 90 to 10 %
quiescent_uA|4|/50/200|1|CTL at 0 V
quiescent_on_uA|4|/370/1500|1|CTL at 5 V
switching_load_nF|4|/1000/|0.001|load of the switching times
switching_supply_V|4|/18/|1|VS of the switching times
tj_max_C|5|-40//125|1|junction temperature range
tj_abs_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/220/|1|soldered to 0.25 square inch of copper|~""",
 parts={'MIC4416YM4-TR':dict(printed='MIC4416',what='non-inverting',pkg=SOT143,pins='GND G VS CTL',rows='propagation_delay_on_ns|4|/33/60|1|VS 18 V, 1 nF, CTL rising\npropagation_delay_off_ns|4|/23/40|1|VS 18 V, 1 nF, CTL falling'),
        'MIC4417YM4-TR':dict(printed='MIC4417',what='inverting',pkg=SOT143,pins='GND G* VS CTL',rows='propagation_delay_on_ns|4|/23/40|1|VS 18 V, 1 nF, CTL falling\npropagation_delay_off_ns|4|/33/60|1|VS 18 V, 1 nF, CTL rising')})


# --- ST half-bridge drivers
F['lcsc/C155554'] = dict(maker='STMicroelectronics',family='ST L6387E, 600 V half-bridge driver',revision='DocID13990 Rev 4',calc=count(2,'p. 5 pin description'),
 summary='400 mA source / 650 mA sink half-bridge driver with interlock, no dead time of its own, 580 V, bootstrap switch on chip',
 notes=['The two inputs lock each other out when both are high; there is no dead time in the driver.'],
 gaps=dict(delay_matching_ns=NOMATCH,dead_time_ns='The driver has an interlock and no dead time.',boot_uvlo_rising_V=NOBUV,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD),
 rows="""supply_V|4|//17|1|recommended operating conditions; the lockout sets the lower end
supply_abs_max_V|4|-0.3//18|1|VCC
boot_supply_V|4|//17|1|boot to bridge, recommended operating conditions
hs_max_V|4|-3//580|1|bridge pin, while boot to bridge stays below 18 V
dvdt_immunity_V_ns|4|//50|1|slew rate allowed on the bridge pin
uvlo_rising_V|6|5.5/6/6.5|1|VCC
uvlo_falling_V|6|5/5.5/6|1|VCC
quiescent_uA|6|/250/320|1|VCC 15 V
startup_uA|6|/150/220|1|VCC up to 5 V
boot_quiescent_uA|6|//100|1|boot to bridge, high output on
boot_leakage_uA|6|//10|1|boot and bridge at 600 V
boot_switch_ohm|6|/125/|1|bootstrap switch on chip, VCC 12.5 V or more
source_current_A|6|300/400/|0.001|short circuit, pulse shorter than 10 us
sink_current_A|6|450/650/|0.001|short circuit, pulse shorter than 10 us
propagation_delay_on_ns|6|/110/|1|bridge at 0 V
propagation_delay_off_ns|6|/105/|1|bridge at 0 V
rise_time_ns|6|/50/|1|1 nF
fall_time_ns|6|/30/|1|1 nF
switching_load_nF|6|/1000/|0.001|load of the rise and fall times
switching_supply_V|6|/15/|1|VCC of the tables
input_high_V|7|3.6//|1|
input_low_V|7|//1.5|1|
tj_max_C|4|-45//125|1|recommended operating junction temperature|~
tj_abs_max_C|4|//150|1|absolute maximum
theta_ja_K_W|4|/150/|1|SO-8""",
 parts={'L6387ED':dict(printed='L6387E',pkg=SO8('p. 15 SO-8 mechanical data, typical length and width, maximum height'),pins='LIN HIN VCC GND LVG OUT HVG VBOOT')})
F['lcsc/C23921'] = dict(maker='STMicroelectronics',family='ST L6388E, 600 V half-bridge driver',revision='Doc ID 13991 Rev 3',calc=count(2,'p. 4 pin description'),
 summary='400 mA source / 650 mA sink half-bridge driver with interlock and dead time, 580 V, bootstrap switch on chip',gaps=dict(delay_matching_ns=NOMATCH,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD),
 rows="""supply_V|3|//17|1|recommended operating conditions; the lockout sets the lower end
supply_abs_max_V|3|-0.3//18|1|VCC
boot_supply_V|3|//17|1|boot to bridge, recommended operating conditions
hs_max_V|3|-3//580|1|bridge pin, while boot to bridge stays below 18 V
dvdt_immunity_V_ns|3|//50|1|slew rate allowed on the bridge pin
uvlo_rising_V|5|9.1/9.6/10.1|1|VCC
uvlo_falling_V|5|7.9/8.3/8.8|1|VCC
boot_uvlo_rising_V|5|8.5/9.5/10.5|1|boot to bridge
boot_uvlo_falling_V|5|7.2/8.2/9.2|1|boot to bridge
quiescent_uA|5|/350/450|1|VCC 15 V
startup_uA|5|/250/330|1|VCC up to 9 V
boot_quiescent_uA|5|//250|1|boot to bridge, high output on
boot_leakage_uA|5|//10|1|boot and bridge at 600 V
boot_switch_ohm|5|/125/|1|bootstrap switch on chip, VCC 12.5 V or more
source_current_A|6|300/400/|0.001|short circuit, pulse shorter than 10 us
sink_current_A|6|500/650/|0.001|short circuit, pulse shorter than 10 us
propagation_delay_on_ns|5|/225/300|1|bridge at 0 V
propagation_delay_off_ns|5|/160/220|1|bridge at 0 V
rise_time_ns|5|/70/100|1|1 nF
fall_time_ns|5|/40/80|1|1 nF
dead_time_ns|5|220/320/420|1|internal, fixed
switching_load_nF|5|/1000/|0.001|load of the rise and fall times
switching_supply_V|5|/15/|1|VCC of the tables
input_high_V|6|1.8//|1|
input_low_V|6|//1.1|1|
tj_max_C|3|-45//125|1|recommended operating junction temperature|~
tj_abs_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/150/|1|SO-8""",
 parts={'L6388ED013TR':dict(pkg=SO8('p. 15 SO-8 mechanical data, typical length and width, maximum height'),pins='LIN HIN VCC GND LVG OUT HVG VBOOT')})


# --- Fortior and EG Micro
THREE = '{} source / {} sink three-phase half-bridge driver, {}, {} V, for external bootstrap diodes'
F['lcsc/C328453'] = dict(maker='Fortior Technology',family='Fortior FD6288, 250 V three-phase half-bridge driver',revision='V1.6',summary=THREE.format('1.5 A','1.8 A','three high-side and three low-side inputs with interlock and dead time',250),
 calc=count(6,'p. 6 and 7 pin description'),gaps=dict(tj_max_C='The sheet gives a maximum junction temperature of 150 C among the ratings and an operating range for the ambient only.'),
 rows="""supply_V|10|5.0//20|1|recommended operating conditions
supply_abs_max_V|10|-0.3//25|1|VCC
boot_supply_V|10|5.0//20|1|boot to bridge, recommended operating conditions
hs_max_V|10|-4//250|1|bridge pin, recommended operating conditions|~
dvdt_immunity_V_ns|10|//50|1|slew rate allowed on the bridge pin
uvlo_rising_V|11|4.2/4.6/5.0|1|VCC
uvlo_falling_V|11|3.9/4.3/4.7|1|VCC
boot_uvlo_rising_V|11|4.2/4.6/5.0|1|boot to bridge
boot_uvlo_falling_V|11|3.9/4.3/4.7|1|boot to bridge
quiescent_uA|11|/330/500|1|VCC, inputs at 0 V or 5 V
boot_quiescent_uA|11|/180/270|1|boot to bridge, inputs at 0 V or 5 V
boot_leakage_uA|11|/0.1/5.0|1|boot and bridge at 250 V
input_high_V|11|2.7//|1|
input_low_V|11|//0.8|1|
source_current_A|11|1.1/1.5/1.9|1|short circuit, output at 0 V, pulse up to 10 us
sink_current_A|11|1.3/1.8/2.3|1|short circuit, output at 15 V, pulse up to 10 us
rout_high_ohm|11|/0.6/0.9|10|drop at 100 mA over the current
rout_low_ohm|11|/0.3/0.45|10|drop at 100 mA over the current
propagation_delay_on_ns|12|/300/450|1|includes the dead time
propagation_delay_off_ns|12|/100/160|1|
rise_time_ns|12|/12/25|1|1 nF, 10 to 90 %
fall_time_ns|12|/12/25|1|1 nF, 90 to 10 %
delay_matching_ns|12|//30|1|between the high and the low side
dead_time_ns|12|100/200/300|1|internal, fixed
switching_load_nF|12|/1000/|0.001|load of the rise and fall times
switching_supply_V|12|/15/|1|VCC and boot to bridge of the tables
tj_abs_max_C|10|//150|1|absolute maximum""",
 notes=['The ratings print the thermal resistance as a limit.'],
 parts={'FD6288Q':dict(pkg=dict(name='QFN-24',body_mm=[4,4,.8],loc='p. 9 QFN24L outline, nominal length and width, maximum height'),pins='LIN1 LIN2 LIN3 VCC NC COM NC NC LO3 LO2 LO1 VS3 HO3 VB3 VS2 HO2 VB2 VS1 HO1 VB1 NC HIN1 HIN2 HIN3',rows='theta_ja_K_W|10|//42|1|QFN24'),
        'FD6288T':dict(pkg=dict(name='TSSOP-20',body_mm=[6.5,4.4,1.2],loc='p. 8 TSSOP20 outline, nominal length and width, maximum height'),pins='HIN1 HIN2 HIN3 LIN1 LIN2 LIN3 VCC COM LO3 LO2 LO1 VS3 HO3 VB3 VS2 HO2 VB2 VS1 HO1 VB1',rows='theta_ja_K_W|10|//100|1|TSSOP20')})
EGGAPS = dict(tj_max_C=NOTJ,theta_ja_K_W=NOTHETA,delay_matching_ns=NOMATCH,dvdt_immunity_V_ns='The sheet gives no slew rate of the bridge pin.')
EG8 = lambda p:dict(name='SOIC-8 (SOP8)',body_mm=[5.0,3.9,1.75],loc=f'p. {p} SOP8 outline, nominal length and width, height 1.55 plus 0.20 mm')
EGQ = 'The sheet gives no quiescent current of the boot supply.'


HV = 'the ratings limit the boot pin to this value and the bridge pin to the boot pin; no operating range is printed'
F['lcsc/C190343'] = dict(maker='EG Micro',family='EG Micro EG2133, 300 V three-phase half-bridge driver',revision='EG2133 芯片数据手册 V1.0',summary=THREE.format('1.2 A','1.4 A','three high-side inputs and three inverted low-side inputs with interlock and dead time',300),
 calc=count(6,'p. 5 and 6 pin description'),gaps=dict(NOUV,**EGGAPS,boot_supply_V='The sheet prints the absolute limit of 25 V between the boot and bridge pins only.'),
 rows=f"""supply_V|8|4.5/12/20|1|
supply_abs_max_V|7|-0.3//25|1|VCC
hs_max_V|7|//300|1|{HV}
quiescent_uA|8|/0.1/10|1|VCC, inputs at 0 V or 5 V|~
quiescent_open_uA|8|//300|1|VCC 12 V, inputs open
boot_quiescent_uA|8|/0.1/10|1|boot to bridge, inputs at 0 V or 5 V|~
boot_leakage_uA|8|/0.1/1|1|boot and bridge at 300 V
input_high_V|8|2.5//|1|
input_low_V|8|//1.0|1|
source_current_A|9|/1.2/|1|output at 0 V, pulse up to 10 us
sink_current_A|9|/1.4/|1|output at 12 V, pulse up to 10 us
rout_high_ohm|9|/0.7/1.0|10|drop at 100 mA over the current
rout_low_ohm|9|/0.3/0.45|10|drop at 100 mA over the current
propagation_delay_on_ns|9|/300/400|1|low side
propagation_delay_off_ns|9|/100/200|1|low side
propagation_delay_high_on_ns|9|/220/400|1|high side
propagation_delay_high_off_ns|9|/200/400|1|high side
rise_time_ns|9|/25/200|1|1 nF, 10 to 90 %
fall_time_ns|9|/20/100|1|1 nF, 90 to 10 %
dead_time_ns|9|50/100/300|1|internal, fixed, no load
switching_load_nF|8|/1/|1|load of the switching times (CL=1nF)|~
switching_supply_V|8|/12/|1|VCC of the switching times|~""",
 notes=['The table prints the quiescent current of VCC twice: 300 uA at most with open inputs, 0.1 uA typical and 10 uA at most with driven inputs.','The table prints the output drops in amperes; they are read as volts.'],
 parts={'EG2133':dict(pkg=dict(name='TSSOP-20',body_mm=[6.5,4.4,1.2],loc='p. 12 TSSOP20 outline, middles of the printed limits, maximum height'),pins='HIN1 HIN2 HIN3 LIN1* LIN2* LIN3* VCC GND LO3 LO2 LO1 VS3 HO3 VB3 VS2 HO2 VB2 VS1 HO1 VB1')})
EGIN = dict(EGGAPS,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD,boot_quiescent_uA=EGQ,boot_leakage_uA='The sheet gives no leakage of the boot pin.')
EG2A = """supply_V|8|2.8/12/20|1|
supply_abs_max_V|7|-0.3//20|1|VCC
hs_max_V|7|//600|1|{HV}
quiescent_uA|8|//{q}|1|VCC 12 V, inputs open
input_high_V|8|2.5//|1|
input_low_V|8|//1.0|1|
source_current_A|8|1.8/2/|1|output at 0 V, pulse up to 10 us
sink_current_A|8|2/2.5/|1|output at 12 V, pulse up to 10 us
propagation_delay_on_ns|8|/280/400|1|low side
propagation_delay_off_ns|8|/125/300|1|low side
propagation_delay_high_on_ns|8|/250/400|1|high side
propagation_delay_high_off_ns|8|/180/400|1|high side
rise_time_ns|8|/120/200|1|10 nF, 10 to 90 %
fall_time_ns|8|/80/100|1|10 nF, 90 to 10 %
dead_time_ns|8|50/100/300|1|internal, fixed, no load
switching_load_nF|8|/10/|1|load of the switching times (CL=10nF)|~
switching_supply_V|8|/12/|1|VCC of the switching times|~"""
EG2N = ['Page 10 repeats the rise and fall times as 110 and 50 ns; the table is recorded.']
B20 = dict(boot_supply_V='The sheet prints the absolute limit of 20 V between the boot and bridge pins only.')
F['lcsc/C186697'] = dict(maker='EG Micro',family='EG Micro EG2104, 600 V half-bridge driver',revision='EG2104 芯片数据手册 V1.1',summary='2 A source / 2.5 A sink half-bridge driver, one input, shutdown and a fixed dead time, 600 V, for an external bootstrap diode, no undervoltage lockout stated',
 calc=count(2,'p. 5 pin description'),gaps=dict(NOUV,**EGIN,**B20),rows=EG2A.format(HV=HV,q=1),notes=EG2N,parts={'EG2104':dict(pkg=EG8(12),pins='VCC IN SD* GND LO VS HO VB')})
F['lcsc/C480666'] = dict(maker='EG Micro',family='EG Micro EG3113, 600 V half-bridge driver',revision='EG3113 芯片数据手册 V1.2',summary='2 A source / 2.5 A sink half-bridge driver, high-side input and inverted low-side input with interlock and dead time, 600 V, for an external bootstrap diode, no undervoltage lockout stated',
 calc=count(2,'p. 5 pin description'),gaps=dict(NOUV,**EGIN,**B20),rows=EG2A.format(HV=HV,q=30),notes=EG2N,parts={'EG3113':dict(pkg=EG8(12),pins='VCC HIN LIN* GND LO VS HO VB')})
F['lcsc/C480660'] = dict(maker='EG Micro',family='EG Micro EG2132, 300 V half-bridge driver',revision='EG2132 芯片数据手册 V1.1',summary='1 A source / 1.5 A sink half-bridge driver, two inputs with interlock and dead time, 300 V, for an external bootstrap diode',
 calc=count(2,'p. 5 pin description'),gaps=dict(EGIN,boot_supply_V='The sheet prints the absolute limit of 25 V between the boot and bridge pins only.'),
 rows=f"""supply_V|10|9//20|1|recommended|text
supply_abs_max_V|7|-0.3//25|1|VCC
hs_max_V|7|//300|1|{HV}
uvlo_rising_V|8|/7.1/|1|VCC
uvlo_falling_V|8|/6.8/|1|VCC
boot_uvlo_rising_V|8|/6.2/|1|boot to bridge
boot_uvlo_falling_V|8|/6.0/|1|boot to bridge
quiescent_uA|8|/100/|1|VCC 15 V, inputs open
input_high_V|8|2.8//|1|
input_low_V|8|//1.5|1|
source_current_A|8|0.7/1.0/|1|output at 0 V, pulse up to 10 us
sink_current_A|9|1/1.5/|1|output at 12 V, pulse up to 10 us
propagation_delay_on_ns|8|/410/610|1|low side
propagation_delay_off_ns|8|/140/260|1|low side
propagation_delay_high_on_ns|8|/400/600|1|high side
propagation_delay_high_off_ns|8|/150/270|1|high side
rise_time_ns|8|/180/300|1|10 nF, 10 to 90 %
fall_time_ns|10|/100/|1|10 nF, 90 to 10 %|text
dead_time_ns|8|/250/|1|internal, fixed, no load
switching_load_nF|8|/10/|1|load of the switching times (CL=10nF)|~
switching_supply_V|8|/15/|1|VCC of the switching times|~""",
 ambiguities=[('document','fall_time_ns','The table on page 8 prints a fall time of 70 ns typ and 150 ns max, the text on page 10 100 ns. At 10 nF and 15 V an output of 1.5 A needs 80 ns from 90 to 10 %, so 70 ns contradicts the peak current of the same table.','100 ns, the text')],parts={'EG2132':dict(pkg=EG8(12),pins='VCC HIN LIN GND LO VS HO VB')})

# --- older half-bridge drivers of International Rectifier and Infineon that boards still name
UVM = dict(UV2,uvlo_rising_V='8.0/8.9/9.8',uvlo_falling_V='7.4/8.2/9.0',boot_uvlo_rising_V='8.0/8.9/9.8',boot_uvlo_falling_V='7.4/8.2/9.0')
IRN = dict(tj_max_C=JTA,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD)
for file,name,rev,rows_,summary,land,parts_,more in (
 ('lcsc/C2956','IR2101','Data Sheet No. PD60043 Rev.O',ir(2,2,3,3,boot=False,own=dict(input_high_V='3//',input_low_V='//0.8')),('210 mA','360 mA','two independent inputs',600),13,{'IR2101STRPBF':('IR2101(S)',P3)},dict(IRN,**VCCONLY,dead_time_ns=NODEAD)),
 ('lcsc/C2957','IR2103','Data Sheet No. PD60045-N',ir(2,2,3,3,dt=True,boot=False),('210 mA','360 mA','two inputs with the low side inverted, interlock and a fixed dead time',600),12,{'IR2103STRPBF':('IR2103(S)','VCC HIN LIN* COM LO VS HO VB')},dict(IRN,**VCCONLY)),
 ('lcsc/C386354','IR2106','Data Sheet No. PD60162 Rev. W',ir(2,3,4,3,drop=(20,20),off='0 or 600',own=UVM),('200 mA','350 mA','two independent inputs',600),21,{'IR2106STRPBF':('IR2106(4)(S)',P3)},dict(tj_max_C=JTA,dead_time_ns=NODEAD)),
 ('lcsc/C538264','IRS21091','Data Sheet No. PD60311',ir(2,3,4,3,drop=(2,2),off='0 or 600',dt=True,own=dict(UVM,dead_time_ns='400/540/680',quiescent_uA='0.4/1.0/1.6',input_high_V='2.5//',input_low_V='//0.8')).replace('/1.6|1|','/1.6|1000|'),('290 mA','600 mA','one input, one pin for shutdown and dead time',600),18,
  {'IRS21091STRPBF':('IRS21091(S)PbF','VCC IN DT/SD COM LO VS HO VB')},dict(tj_max_C=JTA))):
    F[file] = dict(maker='Infineon Technologies',family=IRFAM.format(name,600),revision=rev,summary=TWO.format(*summary),rows=rows_,calc=HOLO,gaps=more,
     parts={m:dict(printed=q,pins=pins,pkg=dict(IRSO8,loc=f'p. {land} case outline and footprint, 0.72 x 1.78 mm lands over 6.46 mm')) for m,(q,pins) in parts_.items()})
F['lcsc/C2956']['notes'] = ['The drawing of the leads on page 5 prints a bar over HIN and LIN of the IR2101S; the lead definitions and page 1 say in phase.']
F['lcsc/C538264']['notes'] = ['A resistor from DT/SD to COM lengthens the dead time, to 5 us (4 to 6 us) at 200 kohm; above 13 V (11.5 to 14.5 V) the pin shuts the driver down.']
CS27 = """supply_V|2|10//20|1|VCC, logic and input, recommended operating conditions
supply_abs_max_V|2|-0.3//25|1|VCC
hs_max_V|2|-5//600|1|source pin VS, recommended operating conditions|~
dvdt_immunity_V_ns|2|//50|1|slew rate allowed on the source pin
quiescent_uA|3|/60/120|1|VCC, input at 0 V or 5 V
boot_quiescent_uA|3|/200/400|1|boot to source, input at 0 V or 5 V
boot_leakage_uA|3|//50|1|boot and source at 600 V
input_high_V|3|3.0//|1|
input_low_V|3|//0.8|1|
source_current_A|3|200/250/|0.001|peak, output at 0 V, pulse of 10 us
sink_current_A|3|420/500/|0.001|peak, output at 15 V, pulse of 10 us
propagation_delay_on_ns|3|/200/250|1|1 nF, source at 0 V
propagation_delay_off_ns|3|/150/200|1|1 nF, source at 600 V
rise_time_ns|3|/80/130|1|1 nF, 10 to 90 %
fall_time_ns|3|/40/65|1|1 nF, 90 to 10 %
cs_blanking_ns|3|500/700/900|1|start-up blanking of the current sense input
cs_delay_ns|3|/240/360|1|current sense to the output falling
fault_low_ohm|3|/125/|1|FAULT output, on
switching_load_nF|3|/1000/|0.001|load of the switching times
switching_supply_V|3|/15/|1|VCC and boot to source of the tables
tj_abs_max_C|2|//150|1|maximum junction temperature
theta_ja_K_W|2|//200|1|SO-8, board mounted, still air"""
F['infineon/ir2127'] = dict(maker='Infineon Technologies',family='Infineon IR2127, 600 V high-side or low-side driver with current sense',revision='Data Sheet No. PD60143-O',
 summary='250 mA source / 500 mA sink single floating gate driver with current sense and fault output, 600 V, {what}, for an external bootstrap diode',calc=dict(channels_count=(dict(typ=1),'one output','p. 5 lead definitions')),
 rows=CS27,gaps=dict(IRN,uvlo_rising_V='VCC feeds the input side only and has no lockout in the tables; the lockout stands on the boot supply.',uvlo_falling_V='VCC feeds the input side only and has no lockout in the tables; the lockout stands on the boot supply.',dead_time_ns='A single output: no dead time in the driver.'),
 notes=['The output is supplied from the boot pin alone; with the source pin on ground the part is a low-side driver.'],
 parts={m:dict(printed=q,what=w,pins=f'VCC {i} FAULT* COM VS CS HO VB',pkg=dict(IRSO8,loc='p. 15 case outline and footprint, 0.72 x 1.78 mm lands over 6.46 mm'),rows=r) for m,q,w,i,r in (
  ('IR2127SPBF','IR2127(S)','lockout for 12 V drive, input in phase','IN','boot_supply_V|2|12//20|1|boot to source, recommended operating conditions\nboot_uvlo_rising_V|3|8.8/10.3/11.8|1|boot to source\nboot_uvlo_falling_V|3|7.5/9.0/10.6|1|boot to source\ncs_threshold_V|3|180/250/320|0.001|current sense input rising'),
  ('IR2128SPBF','IR2128(S)','lockout for 12 V drive, inverted input','IN*','boot_supply_V|2|12//20|1|boot to source, recommended operating conditions\nboot_uvlo_rising_V|3|8.8/10.3/11.8|1|boot to source\nboot_uvlo_falling_V|3|7.5/9.0/10.6|1|boot to source\ncs_threshold_V|3|180/250/320|0.001|current sense input rising'),
  ('IR21271SPBF','IR21271(S)','lockout for 9 V drive, input in phase','IN','boot_supply_V|2|9//20|1|boot to source, recommended operating conditions\nboot_uvlo_rising_V|3|6.3/7.2/8.2|1|boot to source\nboot_uvlo_falling_V|3|6.0/6.8/7.7|1|boot to source\ncs_threshold_V|3|/1.8/|1|current sense input rising'))})

# --- Renesas (Intersil): 100 V half-bridge drivers with the bootstrap diode on the chip
RN = 'Renesas Electronics'
M815 = lambda p:dict(name='SOIC-8',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.2,1.27,2.2,.6),loc=f'p. {p} M8.15 outline and land pattern: rows 5.20 mm apart, pads 0.60 x 2.20 mm; body middles of the printed limits, height maximum')
L10 = lambda p:dict(name='TDFN-10-EP',body_mm=[4,4,.8],lands_mm=rowgen.dual(10,3.8,.8,.6,.3,pad=(2.6,3.0)),loc=f'p. {p} L10.4x4 outline and land pattern: rows 3.80 mm apart, pads 0.30 x 0.60 mm, middle pad 3.00 x 2.60 mm; height 0.75 plus the general tolerance of 0.05 mm')
L84 = lambda p:dict(name='DFN-8-EP',body_mm=[4,4,1.0],lands_mm=rowgen.dual(8,3.8,.8,.6,.3,pad=(2.5,3.45)),loc=f'p. {p} L8.4x4 outline and land pattern: rows 3.80 mm apart, pads 0.30 x 0.60 mm, middle pad 3.45 x 2.50 mm; height maximum')
EPF = 'exposed pad, isolated from the other pins; connect to ground or leave open'
RNBOOT = 'HB to HS, recommended operating conditions, with HB at most VDD + 100 V'


def rn100(a,b,v):
    """HIP2100 to ISL2111 and HIP2120: pages of the ratings with the supply rows and of the rest; v: the values that differ."""
    return f"""supply_V|{a}|{v['vdd']}//14|1|recommended operating conditions{v.get('roc','')}
supply_abs_max_V|{a}|-0.3//18|1|VDD{v.get('abs','')}
hs_max_V|{a}|-1//100|1|HS, recommended operating conditions
hs_transient_max_V|{a}|-5//105|1|HS, repetitive transient, recommended operating conditions
hs_abs_max_V|{a}|-1//110|1|HS, continuous
boot_abs_max_V|{a}|//118|1|HB to VSS
boot_supply_V|{a}|{v['hb']}//14|1|{RNBOOT}{v.get('roc','')}
dvdt_immunity_V_ns|{a}|//50|1|highest slew rate allowed on HS
boot_quiescent_uA|{a}|/{v['ihb']}|{v.get('ihbx','1000')}|HB, inputs low, 25 C
boot_leakage_uA|{a}|/0.05/{v['leak']}|1|HB to VSS, HS and HB at 114 V, 25 C
uvlo_rising_V|{v.get('u',b)}|{v['on']}|1|VDD, 25 C
uvlo_hysteresis_V|{b if v.get('hyspage') else v.get('u',b)}|/{v['hys']}/|1|VDD
boot_uvlo_rising_V|{v.get('ub',b)}|{v['bon']}|1|HB to HS, 25 C
boot_uvlo_hysteresis_V|{v.get('ub',b)}|/{v['bhys']}/|1|HB to HS
source_current_A|{b}|/{v['src']}/|1|peak, output at 0 V
sink_current_A|{b}|/{v['snk']}/|1|peak, output at 12 V
rout_high_ohm|{b}|/{v['voh']}|10|LO and HO, drop at 100 mA over the current, 25 C
rout_low_ohm|{b}|/{v['vol']}|10|LO and HO, drop at 100 mA over the current, 25 C
switching_load_nF|{b}|/{v.get('cl','1/|1')}|load of the rise and fall times
tj_abs_max_C|{a}|-55//150|1|junction temperature range of the ratings
boot_diode_vf_V|{b}|/{v['vf']}|1|on-chip bootstrap diode, 100 mA, 25 C
boot_diode_ohm|{b}|/{v['rd']}|1|on-chip bootstrap diode, dynamic, 100 mA, 25 C"""


def rnsw(p,lon,loff,hon,hoff,match,tr,tf,edge):
    return f"""
propagation_delay_on_ns|{p}|{lon}|1|low side, no load, 25 C
propagation_delay_off_ns|{p}|{loff}|1|low side, no load, 25 C
propagation_delay_high_on_ns|{p}|{hon}|1|high side, no load, 25 C
propagation_delay_high_off_ns|{p}|{hoff}|1|high side, no load, 25 C
delay_matching_ns|{p}|{match}
rise_time_ns|{p}|{tr}|1|1 nF; {edge}
fall_time_ns|{p}|{tf}|1|1 nF; {edge}"""


def rncalc(on,hys,bon,bhys,p,head='VDD and HB to HS of the tables, from their heading'):
    return {**less(on,hys,p),**less(bon,bhys,p,'HB'),'switching_supply_V':(dict(typ=12),head,f'p. {p} switching specifications heading'),**HOLO}


TJR = dict(tj_max_C='The sheet gives a junction range of -55 to 150 C among the ratings and tables from -40 to 125 C, no recommended junction temperature.')
HB8 = 'VDD HB HO HS HI LI VSS LO'
HIP = dict(vdd='9',hb='8',on='7/7.3/7.8',hys='0.5',bon='6.5/6.9/7.5',bhys='0.4',src='2',snk='2',voh='0.25/0.3',vol='0.25/0.3',vf='0.7/0.8',rd='0.8/1',ihb='0.1/0.15',cl='1000/|0.001')
NOSPAN = 'the span of the edge is not stated'
for file,mpn,rev,what,v,sw,rows_,page in (
 ('hip2100','HIP2100IBZ','FN4022 Rev.16.00','CMOS inputs',dict(HIP,leak='1',u=5,ub=5),('/20/35',)*4+('/2/8|1|between the turn-on of one side and the turn-off of the other, 25 C',),'quiescent_uA|5|/0.1/0.15|1000|VDD, inputs low, 25 C\ninput_low_V|5|4/5.4/|1|25 C\ninput_high_V|5|/5.8/7|1|25 C\ntheta_ja_K_W|5|/95/|1|SOIC, test board of high conductivity|~\ntheta_jc_K_W|5|/50/|1|SOIC|~',11),
 ('hip2101','HIP2101IBZ','FN9025 Rev.10.00','TTL inputs',dict(HIP,leak='1.5',roc='|~',vf='0.7/0.92',u=5,ub=5),('/25/43',)*4+('/2/13|1|between the turn-on of one side and the turn-off of the other, 25 C',),'quiescent_uA|5|/0.3/0.45|1000|VDD, inputs low, 25 C\ninput_low_V|5|0.8//|1|25 C; 1.65 typ for both edges\ninput_high_V|5|//2.2|1|25 C; 1.65 typ for both edges\ntheta_ja_K_W|5|/95/|1|SOIC, test board of high conductivity|~',13)):
    F['renesas/'+file] = dict(maker=RN,family=f'Renesas (Intersil) {file.upper()}, 100 V half-bridge driver',revision=rev,summary=f'2 A half-bridge driver with {what}, 100 V, 8 V lockout version, on-chip bootstrap diode',
     rows=rn100(5,6,v)+rnsw(6,*sw,'/10/','/10/',NOSPAN)+'\n'+rows_,calc=rncalc(7.3,.5,6.9,.4,6),gaps=dict(TJR,dead_time_ns=NODEAD),notes=['Above 14 V on VDD the highest voltage on HS falls; a figure of the sheet gives the derating.'],parts={mpn:dict(printed=mpn[:7],pkg=M815(page),pins=HB8)})
ISL = dict(vdd='8',hb='7',on='6.1/6.6/7.1',hys='0.6',bon='5.5/6.1/6.8',bhys='0.6',src='3',snk='4',voh='0.16/0.23',vol='0.1/0.18',vf='0.7/0.9',rd='0.7/1',ihb='0.10/0.15',leak='1.50',abs='; the sheet prints the lower limit without its sign|~')
SKEW = '1/{}/|1|between the turn-off of one side and the turn-on of the other, 25 C'
ISLQ = {'ISL2110':'quiescent_uA|6|/0.10/0.25|1000|VDD, inputs low, 25 C\ninput_low_V|6|3.7/4.4/|1|25 C\ninput_high_V|6|/6.6/7.4|1|25 C','ISL2111':'quiescent_uA|6|/0.30/0.45|1000|VDD, inputs low, 25 C\ninput_low_V|6|1.4//|1|25 C; 1.8 typ for both edges\ninput_high_V|6|//2.2|1|25 C; 1.8 typ for both edges'}
F['renesas/isl2110-isl2111'] = dict(maker=RN,family='Renesas (Intersil) ISL2110, ISL2111, 100 V half-bridge driver',revision='FN6295 Rev.8.01',summary='3 A source / 4 A sink half-bridge driver with {what}, 100 V, 7 V lockout version, on-chip bootstrap diode',
 rows=rn100(6,7,ISL)+rnsw(7,'/39/50','/32/50','/38/50','/32/50',SKEW.format(8),'/9/','/7.5/','10 to 90 %'),calc=rncalc(6.6,.6,6.1,.6,7),gaps=dict(TJR,dead_time_ns=NODEAD),pad=EPF,
 notes=['Above 14 V on VDD the highest voltage on HS falls; a figure of the sheet gives the derating.'],
 parts={'ISL2110ABZ':dict(printed='ISL2110',what='CMOS inputs',pkg=M815(15),pins=HB8,rows=ISLQ['ISL2110']+'\ntheta_ja_K_W|6|/95/|1|SOIC, test board of high conductivity|~\ntheta_jc_top_K_W|6|/46/|1|SOIC|~'),
        'ISL2111ABZ':dict(printed='ISL2111',what='TTL inputs',pkg=M815(15),pins=HB8,rows=ISLQ['ISL2111']+'\ntheta_ja_K_W|6|/95/|1|SOIC, test board of high conductivity|~\ntheta_jc_top_K_W|6|/46/|1|SOIC|~'),
        'ISL2111BR4Z':dict(printed='ISL2111',what='TTL inputs',pkg=L84(16),pins=HB8,rows=ISLQ['ISL2111']+'\ntheta_ja_K_W|6|/40/|1|DFN-8, test board of high conductivity with vias|~\ntheta_jc_bot_K_W|6|/4.0/|1|DFN-8|~')})
F['renesas/isl2100a-isl2101a'] = dict(maker=RN,family='Renesas (Intersil) ISL2100A, ISL2101A, 100 V half-bridge driver',revision='FN6294 Rev 4.2',summary='2 A half-bridge driver with TTL inputs, 100 V, 8 V lockout version, on-chip bootstrap diode',
 rows=rn100(4,5,dict(ISL,vdd='9',hb='8',on='6.8/7.3/7.8',u=4,hyspage=1,bon='6.2/6.9/7.5',src='2',snk='2',voh='0.25/0.3',vol='0.25/0.3',rd='0.8/1',ihb='0.1/0.15',leak='1',abs='')).replace('tj_abs_max_C|4|-55//150|1|junction temperature range of the ratings\n','')+rnsw(5,'/39/50','/34/50','/39/50','/31/50',SKEW.format(8),'/10/','/10/','10 to 90 %')
 +'\nquiescent_uA|4|/0.3/0.45|1000|VDD, inputs low, 25 C\ninput_low_V|4|1.4//|1|25 C; 1.8 typ for both edges\ninput_high_V|4|//2.2|1|25 C; 1.8 typ for both edges\ntheta_ja_K_W|4|/107/|1|SOIC, test board of high conductivity|~\ntheta_jc_top_K_W|4|/50/|1|SOIC|~',calc=rncalc(7.3,.6,6.9,.6,5),
 gaps=dict(dead_time_ns=NODEAD,tj_max_C='The sheet gives no junction temperature; its tables run from -40 to 125 C.'),parts={'ISL2101AABZ':dict(printed='ISL2101A',pkg=M815(11),pins=HB8)})
F['renesas/hip2120-hip2121'] = dict(maker=RN,family='Renesas (Intersil) HIP2120, HIP2121, 100 V half-bridge driver',revision='FN7668 Rev 0.00',summary='2 A half-bridge driver with one {what} input, enable and a dead time set by a resistor, 100 V, 8 V lockout version, on-chip bootstrap diode',
 rows=rn100(5,6,dict(ISL,hb='8',on='6.8/7.3/7.8',bon='6.2/6.9/7.5',src='2',snk='2',voh='0.25/0.4',vol='0.25/0.4',rd='0.8/1',ihb='65/115',ihbx='1',leak='1.5',abs=''))+"""
quiescent_uA|5|/470/850|1|VDD, 80 kohm on RDT, 25 C
propagation_delay_off_ns|6|/32/50|1|low side, no load, 25 C|~
propagation_delay_high_off_ns|6|/32/50|1|high side, no load, 25 C|~
dead_time_ns|6|15/35/50|1|HO falling to LO rising, 80 kohm on RDT, 25 C; 25 typ from LO falling to HO rising|~
dead_time_max_ns|6|150/220/300|1|8 kohm on RDT, both edges, 25 C|~
rise_time_ns|6|/10/|1|1 nF; 10 to 90 %|~
fall_time_ns|6|/10/|1|1 nF; 90 to 10 %|~
theta_ja_K_W|5|/42/|1|TDFN-10, test board of high conductivity with vias|~
theta_jc_bot_K_W|5|/4/|1|TDFN-10|~""",calc=rncalc(7.3,.6,6.9,.6,6),pad=EPF,
 gaps=dict(TJR,delay_matching_ns=NOMATCH,propagation_delay_on_ns='The sheet gives no turn-on delay from the input: it is the turn-off delay of the other side plus the dead time.'),
 parts={m:dict(printed=m[:7],what=w,pkg=L10(16),pins='VDD HB HO HS NC RDT EN PWM VSS LO',rows=r) for m,w,r in (('HIP2120FRTAZ','CMOS','input_low_V|5|3.7/4.4/|1|25 C|~\ninput_high_V|5|/6.54/7.93|1|25 C|~'),('HIP2121FRTAZ','TTL','input_low_V|5|1.4//|1|25 C; 1.8 typ for both edges|~\ninput_high_V|5|//2.2|1|25 C; 1.8 typ for both edges|~'))})
H22 = """supply_V|7|6//18|1|recommended operating conditions
supply_abs_max_V|6|-0.3//20|1|VDD
hs_max_V|7|//100|1|HS, continuous, recommended operating conditions; the lower limit is the greater of -10 V and VDD - 20 V|~
hs_abs_max_V|6|//120|1|HS, continuous|~
boot_abs_max_V|6|//120|1|HB to VSS
boot_supply_V|7|//18|1|HB to HS, recommended operating conditions; the lower limit is VDD - 1 V
dvdt_immunity_V_ns|7|//50|1|highest slew rate allowed on HS
tj_max_C|7|-40//125|1|temperature of the recommended operating conditions
tj_abs_max_C|6|//150|1|maximum junction temperature
uvlo_rising_V|8|5.3/5.6/5.9|1|VDD
uvlo_falling_V|8|4.75/5.1/5.35|1|VDD
boot_uvlo_rising_V|9|4.8/5.1/5.4|1|HB to HS
boot_uvlo_falling_V|9|4.25/4.6/4.85|1|HB to HS
source_current_A|9|/3/|1|peak, output at 0 V, 12 V supply; not tested in production
sink_current_A|9|/4/|1|peak, output at 12 V; not tested in production
rout_high_ohm|9|/0.16/0.27|10|LO and HO, drop at 100 mA over the current
rout_low_ohm|9|/0.1/0.17|10|LO and HO, drop at 100 mA over the current
boot_diode_vf_V|9|/0.85/1|1|on-chip bootstrap diode, 100 mA
boot_diode_ohm|9|/0.5/0.9|1|on-chip bootstrap diode, dynamic, 80 to 100 mA
boot_diode_trr_ns|9|/50/|1|on-chip bootstrap diode, from 100 mA to 100 V
rise_time_ns|11|/20/|1|1 nF, 10 to 90 %, 12 V supply|~
fall_time_ns|11|/20/|1|1 nF, 90 to 10 %, 12 V supply|~
switching_load_nF|11|/1/|1|load of the rise and fall times|~
switching_supply_V|11|/12/|1|VDD and HB to HS of the rise and fall times|~
boot_quiescent_uA|7|/370/475|1|HB to HS, high side on"""
SOT22 = '\ntheta_ja_K_W|6|/102/|1|SOIC, test board of high conductivity\ntheta_jc_top_K_W|6|/50/|1|SOIC'
DFN22 = '\ntheta_ja_K_W|6|/40/|1|DFN, test board of high conductivity with vias\ntheta_jc_bot_K_W|6|/2.5/|1|DFN'
H11 = H22+"""
quiescent_uA|7|/390/628|1|VDD, inputs low
boot_leakage_uA|7|/29/47|1|HB to VSS, HS and HB at 100 V, inputs low
input_low_V|8|1.29/1.4/1.47|1|
input_high_V|8|1.84/2.1/2.35|1|
propagation_delay_on_ns|9|/15/30|1|low side, 12 V supply, no load
propagation_delay_off_ns|9|/15/30|1|low side, 12 V supply, no load
propagation_delay_high_on_ns|10|/15/30|1|high side, 12 V supply, no load
propagation_delay_high_off_ns|10|/15/30|1|high side, 12 V supply, no load
delay_matching_ns|10|-6/1.5/6|1|between the turn-off of one side and the turn-on of the other"""
H10 = H22+"""
quiescent_uA|7|/455/700|1|VDD, input in the middle state, 1 kohm or 100 kohm on RDT; 800 typ at 10 kohm|~
boot_leakage_uA|7|/28/52|1|HB to VSS, HS and HB at 100 V, input in the middle state|~
propagation_delay_off_ns|10|/30/43|1|low side, 12 V supply, 1 kohm on RDT|~
propagation_delay_high_off_ns|10|/30/40|1|high side, 12 V supply, 1 kohm on RDT|~
delay_matching_ns|10|-10/2/10|1|between the turn-off of both sides, 1 kohm on RDT|~
dead_time_ns|10|5/11/18|1|1 kohm on RDT, both edges|~
dead_time_10k_ns|10|30/36/45|1|10 kohm on RDT, both edges|~
dead_time_100k_ns|10|300/360/425|1|100 kohm on RDT, both edges|~"""
F['renesas/hip2210-hip2211'] = dict(maker=RN,family='Renesas HIP2210, HIP2211, 100 V half-bridge driver',revision='FN9347 Rev.1.02',summary='3 A source / 4 A sink half-bridge driver with {what}, 100 V, 6 V lockout version, on-chip bootstrap diode',calc=HOLO,rows='',pad='exposed pad, isolated from the other pins; the sheet asks for it on the ground plane',
 parts={'HIP2210FRTZ':dict(printed='HIP2210',what='one three-level input, enable and a dead time set by a resistor',pkg=L10(25),pins='VDD HB HO HS VREF RDT EN PWM VSS LO',rows=H10+DFN22,gaps=dict(propagation_delay_on_ns='The table gives the turn-on delay from the middle state only (60 ns typ); from the other state it is the turn-off delay plus the dead time.')),
        'HIP2211FBZ':dict(printed='HIP2211',what='two TTL inputs',pkg=M815(26),pins=HB8,rows=H11+SOT22,gaps=dict(dead_time_ns=NODEAD)),
        'HIP2211FRTZ':dict(printed='HIP2211',what='two TTL inputs',pkg=L10(25),pins='VDD HB HO HS NC NC HI LI VSS LO',rows=H11+DFN22,gaps=dict(dead_time_ns=NODEAD)),
        'HIP2211FR8Z':dict(printed='HIP2211',what='two TTL inputs',pkg=L84(27),pins=HB8,rows=H11+DFN22,gaps=dict(dead_time_ns=NODEAD))})
H34 = """hs_max_V|9|//40|1|HS, continuous, recommended operating conditions; -10 to 50 V in transients
hs_abs_max_V|8|-10//60|1|HS
boot_abs_max_V|8|//66|1|HB to VSS
boot_supply_V|9|-0.3//14|1|HB to HS, recommended operating conditions
tj_max_C|9|-40//125|1|recommended operating junction temperature
tj_abs_max_C|9|-40//150|1|maximum operating junction temperature
boot_quiescent_uA|10|/135/160|1|HB to HS, high side on|~
boot_leakage_uA|10|/120/145|1|HB to VSS at 60 V, HS at 50 V, inputs low; the table calls it the quiescent current from HB to VSS|~
uvlo_falling_V|10|3.98/4.2/4.36|1|VDD, limits from -40 to 125 C|~
uvlo_hysteresis_V|10|0.267/0.34/0.37|1|VDD, limits from -40 to 125 C|~
input_low_V|10|1.18/1.44/1.63|1|VDD 12 V, limits from -40 to 125 C|~
input_high_V|10|1.73/2.06/2.4|1|VDD 12 V, limits from -40 to 125 C|~
boot_switch_ohm|10|2.42/8.2/15|1|transistor on the chip that charges the boot capacitor while LO is on, 100 mA|~
source_current_A|10|/1/|1|peak, 12 V supply, 1 nF|~
sink_current_A|10|/2/|1|peak, 12 V supply, 1 nF|~
rout_high_ohm|10|2.3/6.47/15|1|limits from -40 to 125 C|~
rout_low_ohm|10|0.61/2.68/11|1|limits from -40 to 125 C|~
propagation_delay_on_ns|11|7/21/32|1|low side, 12 V supply|~
propagation_delay_off_ns|11|13/27/39|1|low side, 12 V supply|~
propagation_delay_high_on_ns|11|9/23/35|1|high side, 12 V supply|~
propagation_delay_high_off_ns|11|10/23/35|1|high side, 12 V supply|~
delay_matching_ns|12|-8/-2.5/3|1|HO rising against LO falling; -4.2 typ for LO rising against HO falling|~
rise_time_ns|12|7/20.5/35|1|low side, 12 V supply, 1 nF, 10 to 90 %|~
fall_time_ns|12|3/17/30|1|low side, 12 V supply, 1 nF, 90 to 10 %|~
switching_load_nF|12|/1/|1|load of the rise and fall times|~
switching_supply_V|12|/12/|1|VDD of the switching times|~"""
R34 = dict(uvlo_rising_V=(dict(typ=4.54),'VDD falling threshold plus the hysteresis, typical values','p. 10 DC electrical specifications'),**HOLO)
F['renesas/hip2103-hip2104'] = dict(maker=RN,family='Renesas (Intersil) HIP2103, HIP2104, 60 V half-bridge driver',revision='FN8276 Rev.2.0',summary='1 A source / 2 A sink half-bridge driver, {what}, 40 V bridge (50 V in transients), 4 V lockout version, boot transistor on the chip',calc=R34,rows=H34,pad='exposed pad, to connect to VSS',
 gaps=dict(boot_uvlo_rising_V='The table gives no lockout of the boot supply.',dvdt_immunity_V_ns='The sheet gives no slew rate of HS.',dead_time_ns=NODEAD),
 notes=['Both inputs high set the sleep mode after 9 to 27 us; the part does not see it as a fault.'],
 parts={'HIP2103FRTAAZ':dict(printed='HIP2103',what='two TTL inputs, sleep mode',pins='VDD HI LI VSS LO HS HO HB',pkg=dict(name='TDFN-8-EP',body_mm=[3,3,.8],lands_mm=rowgen.dual(8,2.9,.65,.5,.3,pad=(1.5,2.3)),loc='p. 28 L8.3x3A outline and land pattern: rows 2.90 mm apart, pads 0.30 x 0.50 mm, middle pad 2.30 x 1.50 mm; height maximum'),
          rows='supply_V|9|4.5//14|1|recommended operating conditions\nsupply_abs_max_V|8|-0.3//16|1|VDD\nsleep_uA|10|/9.4/20|1|both inputs high for longer than the delay|~\noperating_10kHz_uA|10|/661/825|1|10 kHz, half duty, no load|~\ntheta_ja_K_W|8|/46/|1|DFN-8, test board of high conductivity with vias\ntheta_jc_bot_K_W|8|/7/|1|DFN-8',
          gaps=dict(quiescent_uA='The table gives the current in sleep mode and at 10 and 20 kHz only.')),
        'HIP2104FRAANZ':dict(printed='HIP2104',what='two TTL inputs, regulators for 12 V and 3.3 V on the chip',pins='VDen VCen VCC VDD HI LI VSS LO HS HO HB VBAT',pkg=dict(name='DFN-12-EP',body_mm=[4,4,1.0],lands_mm=rowgen.dual(12,3.75,.5,.65,.25,pad=(1.58,2.8)),loc='p. 29 L12.4x4A outline and land pattern: rows 3.75 mm apart, pads 0.25 x 0.65 mm, middle pad 2.80 x 1.58 mm; height maximum'),
          calc=dict(supply_V=(dict(min=11.4,typ=12.,max=12.6),'VDD, made by the regulator on the chip: 12 V nominal, -5 to +5 % over line, load and temperature; it sags below about 13 V on VBAT','p. 9 DC electrical specifications, linear bias supplies')),
          rows='regulator_input_V|9|5.0//50|1|VBAT, recommended operating conditions; the least value keeps the lockout from acting, 12 V on VDD needs about 13 V\nregulator_input_abs_max_V|8|-0.3//60|1|VBAT\nshutdown_uA|10|/4.8/15|1|VBAT 50 V, both enables low|~\noperating_10kHz_uA|10|/661/825|1|10 kHz, half duty, no load|~\ntheta_ja_K_W|8|/44/|1|DFN-12, test board of high conductivity with vias\ntheta_jc_bot_K_W|8|/7/|1|DFN-12',
          gaps=dict(quiescent_uA='The table gives the current in shutdown and at 10 and 20 kHz only.',supply_abs_max_V='The sheet prints the rating of VDD for the HIP2103 only; on the HIP2104 VDD is an output.'),
          notes=['The output stage runs on VDD, the 12 V of the regulator on the chip, not on VBAT: the regulator burns (VBAT - VDD) times the drive current, and it stops at 80 to 245 mA (75 mA rated).'])})
# full-bridge and three-phase drivers
BIP = 'rout_high_ohm and rout_low_ohm are the output drop over the test current; the drop holds a threshold, so at other currents they do not scale.'
F['renesas/hip4081a'] = dict(maker=RN,family='Renesas (Intersil) HIP4081A, 80 V full-bridge driver',revision='FN3659 Rev 8.00',summary='2.6 A source / 2.4 A sink full-bridge driver, four inputs, two resistors for the turn-on delays, 80 V, charge pumps for the high sides, for external bootstrap diodes',
 calc=dict(count(4,'p. 1 pinout')),notes=[BIP,'The low input of a half-bridge overrides its high input. The supply has two pins: VDD for the logic and high sides, VCC for the low gates.'],
 gaps=dict(boot_uvlo_rising_V=NOBUV,delay_matching_ns=NOMATCH,boot_quiescent_uA='On-chip charge pumps feed the boot pins; the table gives what they deliver, charge_pump_uA.',dead_time_ns='The resistors on HDEL and LDEL set the turn-on delays; the dead time over the resistor is a figure.'),
 rows="""supply_V|4|9.5//15|1|VDD and VCC, operating conditions
supply_abs_max_V|4|-0.3//16|1|VDD and VCC
hs_max_V|4|//80|1|AHS and BHS, absolute maximum from 25 to 125 C; 70 V from -55 C
boot_supply_V|4|5//15|1|boot to source pin, operating conditions
boot_leakage_uA|4|/0.02/1.0|1|source pin at 80 V, boot at 93 V, 25 C|~
dvdt_immunity_V_ns|4|//20|1|phase slew rate of the ratings
quiescent_uA|4|8.5/10.5/14.5|1000|VDD, inputs at 0 V, 25 C
quiescent_vcc_uA|4|/0.1/10|1|VCC, inputs at 0 V, 25 C
charge_pump_uA|4|11/30/50|1|delivered at each boot pin at 10 V, inputs at 0 V, 25 C; printed as negative|~
input_high_V|4|2.5//|1|25 C
input_low_V|4|//1.0|1|25 C
uvlo_rising_V|5|8.1/8.8/9.4|1|25 C
uvlo_falling_V|5|7.6/8.3/8.9|1|25 C
source_current_A|4|1.7/2.6/3.8|1|peak, output at 0 V, 25 C
sink_current_A|5|1.7/2.4/3.3|1|peak, output at 12 V, 25 C
rout_high_ohm|4|0.8/0.95/1.1|10|drop at 100 mA over the current, 25 C
rout_low_ohm|4|0.7/0.85/1.0|10|drop at 100 mA over the current, 25 C
propagation_delay_on_ns|5|/45/70|1|low side, 10 kohm on HDEL and LDEL, 25 C|~
propagation_delay_off_ns|5|/30/60|1|low side, 25 C|~
propagation_delay_high_on_ns|5|/60/90|1|high side, 10 kohm on HDEL and LDEL, 25 C|~
propagation_delay_high_off_ns|5|/35/70|1|high side, 25 C|~
rise_time_ns|5|/10/25|1|1 nF, 25 C; the span of the edge is not stated
fall_time_ns|5|/10/25|1|1 nF, 25 C; the span of the edge is not stated
switching_load_nF|5|/1000/|0.001|load of the switching times|~
switching_supply_V|5|/12/|1|VDD, VCC and boot to source pin of the tables|~
tj_max_C|4|//125|1|operating maximum junction temperature
theta_ja_K_W|4|/85/|1|SOIC, evaluation board, free air""",
 parts={'HIP4081AIBZ':dict(printed='HIP4081A',pins='BHB BHI DIS VSS BLI ALI AHI HDEL LDEL AHB AHO AHS ALO ALS VCC VDD BLS BLO BHS BHO',pkg=dict(name='SOIC-20W',body_mm=[12.8,7.5,2.65],lands_mm=rowgen.dual(20,9.4,1.27,2.0,.6),loc='p. 17 M20.3 outline and land pattern: rows 9.40 mm apart, pads 0.60 x 2.00 mm; body middles of the printed limits, height maximum'))})
F['renesas/hip4082'] = dict(maker=RN,family='Renesas (Intersil) HIP4082, 80 V full-bridge driver',revision='FN3676 Rev 5.00',summary='1.4 A source / 1.3 A sink full-bridge driver, four inputs, a dead time set by a resistor, 80 V, for external bootstrap diodes',
 calc=count(4,'p. 2 pinout'),notes=[BIP,'The low input of a half-bridge overrides its high input.'],gaps=dict(delay_matching_ns=NOMATCH),
 rows="""supply_V|5|8.5//15|1|operating conditions
supply_abs_max_V|5|-0.3//16|1|VDD
hs_max_V|5|//80|1|AHS and BHS, absolute maximum from 25 to 150 C; 70 V from -55 C
boot_supply_V|5|7.5//|1|boot to source pin, operating conditions; at most VDD
boot_quiescent_uA|5|65/145/240|1|high side on, 25 C
boot_quiescent_off_uA|5|0.5/1.0/1.5|1000|high side off, 25 C
boot_leakage_uA|5|//1.0|1|source pin at 80 V, boot at 96 V, 25 C
dvdt_immunity_V_ns|5|//20|1|phase slew rate of the ratings
quiescent_uA|5|1.2/2.3/3.5|1000|inputs at 0 V, 100 kohm on DEL, 25 C
input_high_V|5|2.5//|1|25 C
input_low_V|5|//1.0|1|25 C
uvlo_rising_V|5|6.8/7.6/8.25|1|25 C
uvlo_falling_V|5|6.5/7.1/7.8|1|25 C
boot_uvlo_rising_V|5|5/6.0/7|1|boot to source pin, 25 C; the sheet does not say which edge
source_current_A|6|1.1/1.4/2.5|1|peak, output at 0 V, 25 C
sink_current_A|6|1.0/1.3/2.3|1|peak, output at 12 V, 25 C
rout_high_ohm|6|/0.7/1.2|20|drop at 50 mA over the current, 25 C
rout_low_ohm|6|/0.65/1.1|20|drop at 50 mA over the current, 25 C
propagation_delay_on_ns|6|/40/85|1|low side, 25 C|~
propagation_delay_off_ns|6|/25/50|1|low side, 25 C|~
propagation_delay_high_on_ns|6|/75/110|1|high side, 25 C|~
propagation_delay_high_off_ns|6|/55/80|1|high side, 25 C|~
dead_time_ns|5|0.27/0.5/0.75|1000|10 kohm on DEL, 25 C
dead_time_100k_ns|5|2.5/4.5/8.0|1000|100 kohm on DEL, 25 C
rise_time_ns|6|/9/20|1|1 nF, 25 C; the span of the edge is not stated
fall_time_ns|6|/9/20|1|1 nF, 25 C; the span of the edge is not stated
switching_load_nF|6|/1000/|0.001|load of the switching times|~
switching_supply_V|6|/12/|1|VDD and boot to source pin of the tables|~
tj_max_C|5|//150|1|operating maximum junction temperature
theta_ja_K_W|5|/115/|1|SOIC""",
 parts={'HIP4082IBZ':dict(printed='HIP4082',pins='BHB BHI BLI ALI DEL VSS AHI DIS AHB AHO AHS VDD ALO BLO BHS BHO',pkg=dict(name='SOIC-16',body_mm=[9.9,3.9,1.75],loc='p. 14 M16.15 outline, middles of the printed limits, maximum height'))})
H86 = """supply_V|5|7//15|1|recommended operating conditions
supply_abs_max_V|5|-0.3//16|1|VDD
hs_max_V|5|0//80|1|source pins, recommended operating conditions
hs_abs_max_V|5|-6//85|1|source pins, -6 V in transients
boot_supply_V|5|7//15|1|boot to source pin equal to VDD, recommended operating conditions|~
boot_leakage_uA|5|7/30/45|1|source pin at 80 V, boot at 93 V, 25 C
dvdt_immunity_V_ns|5|//20|1|phase slew rate of the ratings
uvlo_rising_V|5|6.2/7.1/8.0|1|UVLO pin open, 25 C; a resistor on the pin moves it
uvlo_falling_V|5|5.75/6.6/7.5|1|UVLO pin open, 25 C
input_high_V|6|2.5//|1|25 C
input_low_V|6|//1.0|1|25 C
source_current_A|6|0.3/0.5/0.7|1|peak, output at 0 V, 25 C
rout_low_ohm|6|/100/|0.0333333333|drop at 30 mA over the current, 25 C
propagation_delay_on_ns|6|/45/82|1|low side, no load, 25 C|~
propagation_delay_off_ns|6|/30/55|1|low side, no load, 25 C|~
propagation_delay_high_on_ns|6|/65/110|1|high side, no load, 25 C|~
propagation_delay_high_off_ns|6|/75/110|1|high side, no load, 25 C|~
dead_time_ns|6|0.38/0.5/0.75|1000|10 kohm on RDEL, 25 C|~
dead_time_100k_ns|6|3/4.5/7.2|1000|100 kohm on RDEL, 25 C|~
rise_time_ns|6|/20/40|1|1 nF, 25 C; the span of the edge is not stated
fall_time_ns|6|/10/20|1|1 nF, 25 C; the span of the edge is not stated
switching_load_nF|6|/1000/|0.001|load of the switching times|~
switching_supply_V|6|/12/|1|VDD and boot to source pin of the tables|~
tj_max_C|5|-40//150|1|recommended operating junction temperature"""
F['renesas/hip4086-hip4086a'] = dict(maker=RN,family='Renesas (Intersil) HIP4086, HIP4086A, 80 V three-phase driver',revision='FN4220 Rev 1.00',summary='0.5 A three-phase half-bridge driver, three high-side inputs (inverted) and three low-side inputs, a dead time set by a resistor, 80 V, {what}, for external bootstrap diodes',
 calc=count(6,'p. 3 pin configuration'),rows=H86,gaps=dict(boot_uvlo_rising_V=NOBUV,delay_matching_ns='The sheet gives the matching of the dead times, 7 % typ, none of the delays.',sink_current_A='The table gives the turn-on current only.',rout_high_ohm='The table gives the drop of the low level only.'),
 notes=['The low input of a phase overrides its high input, unless RDEL is tied to ground: then the dead time is off and both transistors can be on together.'],
 parts={'HIP4086ABZ':dict(printed='HIP4086',what='charge pumps for the high sides',rows='quiescent_uA|5|2.7/3.4/5.1|1000|inputs at 5 V, 25 C|~\nboot_quiescent_uA|5|/40/110|1|high side on, 25 C|~\nboot_quiescent_off_uA|5|0.6/0.8/1.3|1000|high side off, 25 C|~\ntheta_ja_K_W|5|/75/|1|SOIC, test board of low conductivity\ntheta_jc_top_K_W|5|/22/|1|SOIC'),
        'HIP4086AABZ':dict(printed='HIP4086A',what='without charge pumps',rows='quiescent_uA|5|2.3/2.8/3.1|1000|inputs at 5 V, 25 C|~\nboot_quiescent_uA|5|/90/115|1|high side on, 25 C|~\nboot_quiescent_off_uA|5|0.8/1.0/1.2|1000|high side off, 25 C|~\ntheta_ja_K_W|5|/51/|1|SOIC, test board of high conductivity\ntheta_jc_top_K_W|5|/22/|1|SOIC')})
for q in F['renesas/hip4086-hip4086a']['parts'].values():
    q.update(pins='BHB BHI* BLI ALI AHI* VSS RDEL UVLO RFSH DIS CLI CHI* CHB CHO CHS AHB AHO AHS CLO VDD ALO BLO BHS BHO',
     pkg=dict(name='SOIC-24W',body_mm=[15.4,7.5,2.65],lands_mm=rowgen.dual(24,9.373,1.27,1.981,.533),loc='p. 16 M24.3 outline and land pattern: rows 9.373 mm apart, pads 0.533 x 1.981 mm; body middles of the printed limits, height maximum'))
SOE = lambda p:dict(name='SOIC-8',body_mm=[4.9,3.91,1.73],loc=f'p. {p} MDP0027 table, SO-8: 0.193 x 0.154 in, height 0.068 in maximum')
ELG = dict(NOUV,theta_ja_K_W='The sheet gives a power dissipation of 570 mW for the SOIC at 25 C ambient and no thermal resistance.')
F['renesas/el7104'] = dict(maker=RN,family='Renesas (Intersil, Elantec) EL7104, single low-side driver',revision='FN7113 Rev 2.00',summary='single 4 A non-inverting low-side gate driver with apart pull-up and pull-down outputs, 4.5 to 16 V, no undervoltage lockout',calc=count(1,'p. 1 pinout, one output split in two pins'),gaps=ELG,notes=['No undervoltage lockout.'],
 rows="""supply_V|2|4.5//16|1|operating voltage
supply_abs_max_V|2|//16.5|1|V+
input_high_V|2|2.4//|1|
input_low_V|2|//0.8|1|
source_current_A|2|/4.0/|1|peak
sink_current_A|2|/4.0/|1|peak
rout_high_ohm|2|/1.5/4|1|100 mA
rout_low_ohm|2|/2/4|1|100 mA
quiescent_uA|2|/4.5/7.5|1000|input at V+; the table gives no value for the input at 0 V
rise_time_ns|2|/10/20|1|15 V supply, 2 nF, 10 to 90 %|~
fall_time_ns|2|/15/20|1|15 V supply, 2 nF, 90 to 10 %|~
propagation_delay_on_ns|2|/18/25|1|15 V supply, 2 nF
propagation_delay_off_ns|2|/18/25|1|15 V supply, 2 nF
switching_load_nF|2|/2000/|0.001|load of the switching times|~
switching_supply_V|2|/15/|1|supply of the switching times|~
tj_max_C|2|//125|1|operating junction temperature""",parts={'EL7104CSZ':dict(printed='EL7104',pins='V+ IN NC GND GND N_OUT P_OUT V+',pkg=SOE(6))})
E72 = """supply_V|3|4.5//15|1|operating voltage
supply_abs_max_V|3|//16.5|1|V+
input_high_V|3|2.4//|1|
input_low_V|3|//0.8|1|
source_current_A|3|/2/|1|peak
sink_current_A|3|/2/|1|peak
rout_high_ohm|3|/3/6|1|100 mA
rout_low_ohm|3|/4/6|1|100 mA
rise_time_ns|3|/10/20|1|15 V supply, 1 nF, 10 to 90 %|~
fall_time_ns|3|/13/20|1|15 V supply, 1 nF, 90 to 10 %|~
switching_load_nF|3|/1000/|0.001|load of the switching times|~
switching_supply_V|3|/15/|1|supply of the switching times|~
tj_max_C|3|//125|1|operating junction temperature
"""
D1,D2 = '/18/25|1|15 V supply, 1 nF, input rising','/20/25|1|15 V supply, 1 nF, input falling'
F['renesas/el7202-el7212-el7222'] = dict(maker=RN,family='Renesas (Intersil, Elantec) EL7202, EL7212, EL7222, dual low-side driver',revision='FN7282 Rev 2.00',summary='dual 2 A {what} low-side gate driver, 4.5 to 15 V, no undervoltage lockout',calc=count(2,'p. 1 pinouts'),gaps=dict(ELG,delay_matching_ns=NOMATCH),notes=['No undervoltage lockout.'],rows=E72,
 parts={m:dict(printed=m[:6],what=w,pins=f'NC INA GND INB {b} V+ {a} NC',pkg=SOE(8),notes=n,rows=f'quiescent_uA|3|/{q}|1000|inputs high; the table gives no value for low inputs|~\npropagation_delay_on_ns|3|{on}\npropagation_delay_off_ns|3|{off}') for m,w,a,b,q,on,off,n in (
  ('EL7202CSZ','non-inverting','OUTA','OUTB','4.5/7.5',D1,D2,[]),('EL7212CSZ','inverting','OUTA*','OUTB*','1/2.5',D2,D1,[]),
  ('EL7222CSZ','inverting and non-inverting','OUTA*','OUTB','2.5/5.0',D1,D2,['The delays are those of the non-inverting channel B; on the inverting channel A they change places.']))})


# --- drivers with isolation: capacitive or transformer coupling, logic input
SOP16 = lambda loc:dict(name='SOIC-16',body_mm=[9.9,3.9,1.75],lands_mm=rowgen.dual(16,5.4,1.27,1.55,.6),loc=loc)
ISONOTE = 'Each channel is isolated from the other and from the input, so either can be the high side.'
CMTI = 'common-mode transient immunity'
NOSKEW = 'The sheet gives the pulse-width distortion of one channel and no matching of the two.'
SI27 = """input_supply_V|21|2.5//5.5|1|VDDI, input side
supply_V|21|4.2//30|1|output side, the range of the table; the lockout of the version sets the lower end
input_quiescent_uA|21|/7.9/10.0|1000|VDDI side
quiescent_uA|21|/2.5/4.0|1000|each output supply
rout_high_ohm|21|/2.7/|1|
rout_low_ohm|21|/1.0/|1|
source_current_A|21|/1.8/|1|peak, 15 V supply, pulse under 250 ns
sink_current_A|21|/4.0/|1|peak, 15 V supply, pulse under 250 ns
input_uvlo_rising_V|21|1.85/2.2/2.45|1|VDDI
input_uvlo_falling_V|21|1.75/2.1/2.35|1|VDDI
input_high_V|22|2.0//|1|
input_low_V|22|//0.8|1|
rise_time_ns|22|4/10.5/16|1|200 pF; the span of the edge is not stated
fall_time_ns|23|5.5/13.3/18|1|200 pF; the span of the edge is not stated
switching_load_nF|22|/200/|0.001|load of the switching times
switching_supply_V|22|/15/|1|output supply of the typical values|~
dvdt_immunity_V_ns|23|150/300/400|1|common-mode transient immunity, low-jitter option, 1500 V|~
input_abs_max_V|20|-0.6//6.0|1|VDDI
supply_abs_max_V|20|-0.6//36|1|output supply
tj_max_C|20|//150|1|absolute maximum; the sheet gives no operating junction range
isolation_kV|28|/2.5/|1|rms, 60 s, UL 1577
isolation_working_V|28|/630/|1|peak, basic insulation
creepage_mm|28|3.9//|1|nominal clearance and creepage of the package
propagation_delay_off_ns|22|20/30/60|1|200 pF"""
UV27 = {'G':('3 V','2.7/3.5/4.0','2.5/3.0/3.8'),'A':('5 V','4.9/5.5/6.3','4.6/5.2/5.9'),'B':('8 V','7.2/8.3/9.5','6.7/7.8/8.9'),'D':('12 V','11/12.2/13.5','9.6/10.8/12.1')}
F['skyworks/Si827x'] = dict(maker='Skyworks Solutions',family='Skyworks (Silicon Labs) Si827x, isolated gate driver',revision='206327E',summary='isolated {what}, 1.8 A source and 4 A sink, 2.5 kV rms, low jitter',rows=SI27,
 notes=['The versions with a D after the lockout letter and the number have a deglitch filter: longer delays and 200 V/ns minimum transient immunity.'],parts={})
HB27 = 'dead_time_ns|22|10/20/30|1|6 kohm on DT, version 1 of the range (10 to 200 ns)|~\ndead_time_100k_ns|22|150/210/260|1|100 kohm on DT, version 1 of the range (10 to 200 ns)|~\npropagation_delay_on_ns|22|30/45/75|1|200 pF|~'
for mpn in 'Si8271GB-IS Si8271AB-IS Si8271BB-IS Si8271DB-IS Si8273AB-IS1 Si8273BB-IS1 Si8273DB-IS1 Si8274GB1-IS1 Si8274AB1-IS1 Si8274BB1-IS1 Si8275GB-IS1 Si8275AB-IS1 Si8275BB-IS1 Si8275DB-IS1'.split():
    one,pwm,dual = mpn[5]=='1',mpn[5]=='4',mpn[5]=='5'
    uv,up,down = UV27[mpn[6]]
    F['skyworks/Si827x']['parts'][mpn] = dict(what=('single gate driver with separate source and sink outputs' if one else 'half-bridge driver with one PWM input and programmable dead time' if pwm else 'dual gate driver, two independent inputs' if dual else 'high-side and low-side driver, two inputs with overlap protection')+f', {uv} lockout version',
        pkg=dict(name='SOIC-8',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.4,1.27,1.55,.6),loc='p. 32 outline, p. 36 land pattern: rows 5.40 mm apart, pads 0.60 x 1.55 mm; height maximum') if one else SOP16('p. 31 outline, p. 35 land pattern: rows 5.40 mm apart, pads 0.60 x 1.55 mm; height maximum'),
        pins='VI VDDI GNDI EN GND VO- VO+ VDD' if one else ('PWM NC VDDI GNDI EN DT' if pwm else 'VIA VIB VDDI GNDI EN NC')+' NC VDDI GNDB VOB VDDB NC NC GNDA VOA VDDA',
        calc=count(1 if one else 2,'pin descriptions'),notes=[] if one else [ISONOTE],
        gaps={} if one else dict(delay_matching_ns=NOSKEW,**({} if pwm else dict(dead_time_ns=NODEAD if dual else 'No dead time in the driver: the overlap protection only keeps the two outputs from being high together.'))),
        rows=f"uvlo_rising_V|21|{up}|1|{uv} version\nuvlo_falling_V|21|{down}|1|{uv} version\ntheta_ja_K_W|26|/{'115' if one else '104'}/|1|{'SOIC-8' if one else 'narrow SOIC-16'}\n"+(HB27 if pwm else 'propagation_delay_on_ns|22|20/30/60|1|200 pF'))

SI23 = """input_supply_V|25|4.5//5.5|1|VDDI, input side
supply_V|25|6.5//24|1|output side
quiescent_uA|25|//3.0|1000|each output supply
input_high_V|25|2.0//|1|
input_low_V|25|//0.8|1|
sink_current_A|25|/4.0/|1|pulsed short-circuit current
source_current_A|25|/2.0/|1|pulsed short-circuit current
rout_low_ohm|26|/1.0/|1|
rout_high_ohm|26|/2.7/|1|
input_uvlo_rising_V|26|3.60/4.0/4.45|1|VDDI
input_uvlo_falling_V|26|3.30/3.70/4.15|1|VDDI
propagation_delay_on_ns|26|/30/45|1|200 pF
propagation_delay_off_ns|26|/30/45|1|200 pF
rise_time_ns|27|//12|1|200 pF; the span of the edge is not stated
fall_time_ns|27|//12|1|200 pF; the span of the edge is not stated
switching_load_nF|27|/200/|0.001|load of the switching times
switching_supply_V|27|/12/|1|output supply of the tables|~
dvdt_immunity_V_ns|27|20/45/|1|common-mode transient immunity, 1500 V
input_abs_max_V|33|-0.6//6.0|1|VDDI
supply_abs_max_V|33|-0.6//30|1|output supply
tj_max_C|25|-40//150|1|junction temperature of the heading of the table"""
DT23 = 'dead_time_ns|27|55/70/75|1|6 kohm on DT|~\ndead_time_100k_ns|27|730/900/1170|1|100 kohm on DT|~'
F['lcsc/C430242'] = dict(maker='Skyworks Solutions',family='Skyworks (Silicon Labs) Si823x, isolated gate driver',revision='Rev. 2.14',summary='isolated {what}, 2 A source and 4 A sink',calc=count(2,'pin descriptions'),rows=SI23,notes=[ISONOTE],parts={})
for mpn in 'Si8233AB-D-IS1 Si8233BB-D-IS1 Si8233BD-D-IS Si8234BB-D-IS1 Si8234BD-D-IS Si8235AB-D-IS1 Si8235BB-D-IS1 Si8235BD-D-IS'.split():
    kind,five,wide = mpn[5],mpn[6]=='A',mpn[7]=='D'
    F['lcsc/C430242']['parts'][mpn] = dict(what={'3':'high-side and low-side driver, two inputs with overlap protection and dead time','4':'half-bridge driver with one PWM input and dead time','5':'dual gate driver, two independent inputs'}[kind]+f", {'5 V' if five else '8 V'} lockout version, {'5' if wide else '2.5'} kV rms",
        pins={'3':'VIA VIB VDDI GNDI DISABLE DT','4':'PWM NC VDDI GNDI DISABLE DT','5':'VIA VIB VDDI GNDI DISABLE NC'}[kind]+' NC VDDI GNDB VOB VDDB NC NC GNDA VOA VDDA',
        pkg=dict(name='SOIC-16W',body_mm=[10.3,7.5,2.65],lands_mm=rowgen.dual(16,9.4,1.27,1.9,.6),loc='p. 42 outline, p. 49 land pattern: rows 9.40 mm apart, pads 0.60 x 1.90 mm; height maximum') if wide else SOP16('narrow-body outline and land pattern: rows 5.40 mm apart, pads 0.60 x 1.55 mm; height maximum'),
        gaps=dict(delay_matching_ns=NOSKEW,**(dict(dead_time_ns=NODEAD) if kind=='5' else {})),
        notes=[] if kind=='5' else ['With DT open or tied to VDDI the dead time is 0.4 ns typ: only the overlap protection is left.'],
        rows=f"input_quiescent_uA|25|/{'3.5/5' if kind=='4' else '2/3'}|1000|VDDI side\nuvlo_rising_V|26|{'5.20/5.80/6.30' if five else '7.50/8.60/9.40'}|1|\nuvlo_falling_V|26|{'4.90/5.52/6.0' if five else '7.20/8.10/8.70'}|1|\n"
             f"theta_ja_K_W|32|/{'100' if wide else '105'}/|1|{'wide' if wide else 'narrow'} SOIC-16\nisolation_kV|30|/{'5' if wide else '2.5'}/|1|rms, 60 s, UL 1577|~\ncreepage_mm|30|{'8.0' if wide else '4.01'}//|1|clearance and creepage of the package|~\nisolation_working_V|31|/{'891' if wide else '560'}/|1|peak"+('' if kind=='5' else '\n'+DT23))

GAP = """input_supply_V|4|3.1//5.5|1|VDD, input side, recommended operating conditions
supply_abs_max_V|4|-0.3//28|1|VH
input_abs_max_V|4|-0.3//6.5|1|VDD
tj_max_C|4|-40//125|1|operating junction temperature, recommended operating conditions
tj_abs_max_C|4|-40//150|1|absolute maximum
propagation_delay_on_ns|5|50/75/90|1|
propagation_delay_off_ns|5|50/75/90|1|
rise_time_ns|5|/30/|1|4.7 nF, 10 to 90 %
fall_time_ns|5|/30/|1|4.7 nF, 90 to 10 %
switching_load_nF|5|/4.7/|1|load of the edges
quiescent_uA|5|/1.3/1.8|1000|VH
input_quiescent_uA|5|/1{z}/1.3|1000|VDD
source_current_A|5|/4/|1|short-circuit current; 3 to 5 A over temperature
sink_current_A|6|/4/|1|short-circuit current; 3 A or more over temperature
dvdt_immunity_V_ns|5|100//|1|common-mode transient immunity, 1500 V
"""
GAPIN = dict(count(1,'p. 3 pin description'),input_high_V=(dict(min=3.5),'0.70 x VDD at VDD 5 V','p. 5 electrical characteristics'),input_low_V=(dict(max=1.45),'0.29 x VDD at VDD 5 V','p. 5 electrical characteristics'))
GAPIO = {'split':('VDD IN+ IN- GND VH GON GOFF GNDISO','separate source and sink outputs',[]),'clamp':('VDD IN+ IN- GND VH GOUT CLAMP GNDISO','one output and a Miller clamp',['CLAMP turns on when the gate is below 2 V typ and then sinks 4 A typ beside the output.'])}
F['lcsc/C2971268'] = dict(maker='STMicroelectronics',family='ST STGAP2S, isolated single gate driver',revision='DS12541 - Rev 3',summary='isolated single 4 A gate driver, {what}, 1700 V peak working, 9 V lockout, 4 mm creepage',calc=GAPIN,parts={},
 rows=GAP.format(z='')+"""supply_V|4|9.6//26|1|VH, recommended operating conditions
uvlo_rising_V|5|8.6/9.1/9.6|1|VH
uvlo_falling_V|5|7.9/8.4/8.9|1|VH
switching_supply_V|5|/15/|1|VH of the table
rout_high_ohm|6|/1.125/1.5|1|100 mA
rout_low_ohm|6|/0.96/1.2|1|100 mA
theta_ja_K_W|4|/123/|1|SO-8
isolation_kV|7|/2828/|0.001|rms, 60 s, UL 1577
isolation_working_V|4|//1700|1|DC or peak
isolation_surge_kV|7|/4800/|0.001|peak
creepage_mm|6|4//|1|clearance and creepage of the package""")
for mpn,k in (('STGAP2SMTR','split'),('STGAP2SCMTR','clamp')):
    F['lcsc/C2971268']['parts'][mpn] = dict(pins=GAPIO[k][0],what=GAPIO[k][1],notes=GAPIO[k][2],pkg=dict(name='SOIC-8',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.3,1.27,1.4,.6),loc='p. 16 outline, p. 17 land pattern: gap 3.9 mm, overall 6.7 mm, pads 0.6 x 1.4 mm; height maximum'))
F['lcsc/C5267669'] = dict(maker='STMicroelectronics',family='ST STGAP2SICS, isolated single gate driver for silicon carbide MOSFETs',revision='DS13402 - Rev 4',summary='isolated single 4 A gate driver for SiC MOSFETs, {what}, 1200 V peak working, 15.5 V lockout, 8 mm creepage',calc=GAPIN,parts={},
 rows=GAP.format(z='.0')+"""supply_V|4|//26|1|VH, recommended operating conditions; from the maximum rising lockout threshold, 16.4 V
uvlo_rising_V|5|14.6/15.5/16.4|1|VH
uvlo_falling_V|5|13.9/14.8/15.7|1|VH
switching_supply_V|5|/18/|1|VH of the table
rout_high_ohm|6|/1.25/1.5|1|100 mA
rout_low_ohm|6|/1.0/1.2|1|100 mA
theta_ja_K_W|4|/120/|1|SO-8W
isolation_kV|7|/3535/|0.001|rms, 60 s, UL 1577
isolation_working_V|7|/1200/|1|peak
isolation_surge_kV|7|/6000/|0.001|peak
creepage_mm|7|8//|1|clearance and creepage of the package""")
for mpn,k in (('STGAP2SICSTR','split'),('STGAP2SICSCTR','clamp')):
    F['lcsc/C5267669']['parts'][mpn] = dict(pins=GAPIO[k][0],what=GAPIO[k][1],notes=GAPIO[k][2],pkg=dict(name='SOIC-8W',body_mm=[7.49,5.85,2.64],lands_mm=rowgen.dual(8,9.5,1.27,1.5,.6),loc='p. 15 outline, middles of the printed limits, height maximum; p. 16 land pattern: gap 8.00 mm, overall 11.00 mm, pads 0.6 x 1.5 mm'))
SILM = """input_supply_V|10|3//18|1|VDDI, input side, recommended operating conditions
input_abs_max_V|10|-0.3//20|1|VDDI
supply_abs_max_V|10|-0.3//35|1|output supply
tj_max_C|10|-40//150|1|recommended operating conditions
theta_ja_K_W|10|/130/|1|
theta_jc_top_K_W|10|/42/|1|
creepage_mm|11|3.5//|1|clearance and creepage of the package
isolation_kV|11|/2500/|0.001|rms, 60 s, UL 1577, certification pending
isolation_working_V|11|/560/|1|rms, sine wave
isolation_surge_kV|11|/3500/|0.001|peak
input_uvlo_rising_V|13|2.5/2.7/2.9|1|VDDI
input_uvlo_falling_V|13|2.3/2.5/2.7|1|VDDI
input_quiescent_uA|13|1.4/2/2.6|1000|inputs at 0 V
quiescent_uA|13|/1.4/2.1|1000|each output supply, inputs at 0 V
input_high_V|13|/1.7/2.1|1|threshold of the rising input
input_low_V|13|0.8/1.1/|1|threshold of the falling input
source_current_A|14|/10/|1|peak
sink_current_A|14|/10/|1|peak
rout_high_ohm|14|/8/15|0.05|drop at 20 mA over the current
rout_low_ohm|14|/8/15|0.05|drop at 20 mA over the current
propagation_delay_on_ns|14|/80/130|1|1 nF
propagation_delay_off_ns|14|/80/130|1|1 nF
delay_matching_ns|14|//40|1|between the two outputs
rise_time_ns|14|/15/|1|1 nF; the span of the edge is not stated
fall_time_ns|14|/15/|1|1 nF; the span of the edge is not stated
switching_load_nF|14|/1/|1|load of the switching times
switching_supply_V|14|/15/|1|output supply of the table|~
dvdt_immunity_V_ns|14|150/200/|1|common-mode transient immunity, 1000 V, 25 C
"""
UVSI = {'G':('3.5 V','4//30','3.2/3.5/3.8','2.7/3/3.3'),'A':('5.5 V','6//30','5.1/5.5/5.9','4.6/5/5.4'),'B':('8.5 V','9.1//30','8/8.5/9','7/7.5/8'),'D':('12.5 V','13.5//30','11.5/12.5/13.5','10.5/11.5/12.5')}
F['lcsc/C22435418'] = dict(maker='Sillumin Semiconductor',family='Sillumin SiLM826x, isolated dual gate driver',revision='Rev1.0, Nov 2024',summary='isolated {what}, 10 A peak, 2.5 kV rms, 5 x 5 mm LGA',calc=count(2,'pin description'),rows=SILM,notes=[ISONOTE,'The certifications of the isolation are pending in this revision of the sheet.','The sheet gives no land pattern.'],parts={})
for mpn in 'SiLM8263AAHB-DG SiLM8263BAHB-DG SiLM8264BAHB-DG SiLM8265AAHB-DG SiLM8265BAHB-DG'.split():
    k,uv = mpn[7],UVSI[mpn[8]]
    F['lcsc/C22435418']['parts'][mpn] = dict(what={'3':'high-side and low-side driver, two inputs, programmable dead time','4':'half-bridge driver with one PWM input and programmable dead time','5':'dual gate driver, two independent inputs'}[k]+f', {uv[0]} lockout version',
        pins='GNDI '+('PWM NC' if k=='4' else 'VIA VIB')+' VDDI DIS '+('NC' if k=='5' else 'DT')+' VDDI GNDB VOB VDDB GNDA VOA VDDA',pkg=dict(name='LGA-13',body_mm=[5,5,.87],loc='p. 20 outline, height maximum'),gaps=dict(dead_time_ns=NODEAD) if k=='5' else {},
        rows=f'supply_V|10|{uv[1]}|1|output side, recommended operating conditions\nuvlo_rising_V|13|{uv[2]}|1|\nuvlo_falling_V|13|{uv[3]}|1|'+('' if k=='5' else '\ndead_time_ns|14|160/200/250|1|20 kohm on DT'))


# --- drivers with isolation: a light-emitting diode as the input
def ohms(drop,amps):
    """Output resistance from the current min/typ at a stated drop: the least current gives the greatest resistance."""
    low,typ = map(float,amps.split('/')[:2])
    return dict(typ=round(drop/typ,2),max=round(drop/low,2))


def opto(iso,ratings,dc,ac,vcc,current,th,vf,uv,delay,edges_,load,cm,rg,iq,peak,pp,at):
    """Rows of an optocoupled driver; iso, ratings, dc, ac: pages; at: conditions of the peak currents, the forward voltage and the edges."""
    return f"""supply_V|{pp}|{vcc[0]}|1|output side, recommended operating conditions
supply_abs_max_V|{ratings}|//{vcc[1]}|1|output side
input_current_mA|{pp}|{current}|1|forward current of the input for the on state
input_threshold_mA|{dc}|{th}|1|forward current that turns the output on
input_vf_V|{dc}|{vf}|1|10 mA{at[1]}
quiescent_uA|{dc}|{iq}|1000|
source_current_A|{dc}|{peak[0]}|1|{at[0]}
sink_current_A|{dc}|{peak[1]}|1|{at[0]}
uvlo_rising_V|{dc}|{uv[0]}|1|
uvlo_falling_V|{dc}|{uv[1]}|1|
propagation_delay_on_ns|{ac}|{delay[0]}
propagation_delay_off_ns|{ac}|{delay[1]}
rise_time_ns|{ac}|/{edges_[0]}/|1|{at[2]}
fall_time_ns|{ac}|/{edges_[1]}/|1|{at[2]}
switching_load_nF|{ac}|/{load}/|1|load of the switching times, behind {rg} ohm
switching_supply_V|{ac}|/30/|1|output supply of the switching times|~
dvdt_immunity_V_ns|{ac}|{cm}|1|common-mode transient immunity, 25 C
isolation_kV|{iso}|0.001|rms, 60 s, UL 1577
"""


OPTOIN = dict(input_supply_V='The input is a diode: it needs no supply.')
SPAN = 'the span of the edge is not stated'
RAIL = 'The gate resistor of the switching times is in series with the output, so the delays hold for the gate, not for the pin alone.'
def so6(name,wide):
    return dict(name='SOIC-6W',body_mm=[6.81,4.58,3.61],lands_mm=rowgen.dual(6,*((10.745,1.27,1.905,.76) if wide else (8.54,1.27,2.16,.76))),
        loc=f"p. {name} stretched SO-6, {'8' if wide else '7'} mm clearance: land pattern overall {'12.65' if wide else '10.7'} mm, pads 0.76 x {'1.905' if wide else '2.16'} mm; height: body 3.307 mm and standoff 0.30 mm, both maximum")
O6 = 'ANODE NC CATHODE VEE VOUT VCC'
F['lcsc/C194137'] = dict(maker='Broadcom',family='Broadcom (Avago) ACPL-P314, ACPL-W314, optocoupled gate driver',revision='AV02-0158EN',summary='isolated single 0.6 A gate driver with a light-emitting diode as input, no lockout stated, {what}',calc=count(1,'pin configuration'),
 gaps=dict(OPTOIN,**NOUV),notes=[RAIL,BIP],
 rows='\n'.join(l for l in opto('9|{iso}',7,8,9,('10//30','35'),'8//12','//7','1.2/1.5/1.8',('',''),('0.1/0.2/0.7|1000|','0.1/0.3/0.7|1000|'),('50','50'),3,'25//','47','/1.2/3',('0.4/0.5/','0.4/0.5/'),7,('peak, 10 V of drop, pulse 10 ms','','30 V supply; '+SPAN)).splitlines() if 'uvlo' not in l)+"""
tj_max_C|16|//125|1|limit of the thermal model for both chips
theta_ja_K_W|16|/159/|1|output IC to ambient, its own power alone, high-conductivity JEDEC board, 228 K/W on the low one; the diode adds 76 to 79 K/W|~
rout_high_ohm|8|/1.8/4|10|drop at 100 mA over the current|~
rout_low_ohm|8|/0.4/1|10|drop at 100 mA over the current
creepage_mm|6|{creep}//|1|clearance and creepage of the package""",
 parts={'ACPL-P314-500E':dict(printed='ACPL-P314',what='3.75 kV rms',pins=O6,pkg=so6(3,False)),'ACPL-W314-500E':dict(printed='ACPL-W314',what='5 kV rms',pins=O6,pkg=so6(4,True))})
SO16A = dict(name='SOIC-16W',body_mm=[10.312,7.493,3.632],lands_mm=rowgen.dual(16,9.47,1.27,2.16,.64),loc='p. 3 outline, height 3.505 +0.127 mm; land pattern overall 11.63 mm, pads 0.64 x 2.16 mm')
for file,mpn,rev,vmax,pk,rg,cg,cl,imm in (('C93224','ACPL-331J-500E','AV02-0119EN','35',('0.3/0.75/','0.3/0.75/','1.0'),'20',5,'0.21/0.7/','15/25/'),('C691931','ACPL-333J-500E','AV02-1087EN','33',('0.5/1.5/','0.5/1.5/','2.0'),'10',10,'0.35/1.1/','15/25/')):
    F['lcsc/'+file] = dict(maker='Broadcom',family='Broadcom (Avago) ACPL-331J, ACPL-333J, optocoupled gate driver with desaturation detection',revision=rev,
     summary='isolated single gate driver with a light-emitting diode as input, desaturation detection, fault feedback and Miller clamp, 11.6 V lockout, 5 kV rms, {what}',calc=dict(count(1,'p. 2 pin description'),rout_high_ohm=(ohms(4,pk[0]),'4 V of drop over the peak current there; at 650 uA the high level is 2.0 V typ under the supply','p. 6 electrical characteristics')),
     gaps=dict(input_supply_V='The drive input is a diode. VCC1 supplies the fault output only; its operating range is not in the table (absolute maximum 7 V).',theta_ja_K_W='The sheet gives 30 K/W from the output IC to the VEE pins and reckons with 50 K/W from there to ambient, to be halved or doubled by the board and the air flow: no value of the part.'),
     notes=[RAIL,'The input diode has two anode pins (6, 7) and two cathode pins (5, 8); VEE is on pins 9 and 12.'],
     rows=opto('8|/5000/',5,6,7,('15//30',vmax),'8//12','/2.0/6','1.2/1.6/1.95',('10.5/11.6/12.5','9.2/10.3/11.1'),('100/180/250|1|10 mA','100/180/250|1|10 mA'),('50','50'),cg,imm,rg,'/2.5/5',pk[:2],5,(f'peak, 4 V of drop at the high and 2.5 V at the low level; {pk[2]} A or more at 15 V of drop','','30 V supply; '+SPAN))+f"""rout_low_ohm|6|/0.17/0.5|10|drop at 100 mA over the current
desat_threshold_V|6|6/6.5/7.5|1|DESAT to VE
clamp_threshold_V|6|/2.0/|1|Miller clamp pin to VEE
clamp_current_A|6|{cl}|1|Miller clamp, 2.5 V of drop
tj_max_C|5|//125|1|output IC, absolute maximum
theta_jb_K_W|8|/30/|1|output IC to pins 9 and 10
creepage_mm|5|8.3//|1|clearance and creepage of the package""",
     parts={mpn:dict(printed=mpn[:9],what=f'{pk[2]} A minimum',pins='VS VCC1 FAULT* VS CATHODE ANODE ANODE CATHODE VEE VCLAMP VOUT VEE VCC2 DESAT VLED VE',pkg=SO16A)})
F['lcsc/C843785'] = dict(maker='Toshiba',family='Toshiba TLP5754, optocoupled gate driver',revision='Rev.9.0',summary='isolated single 4 A rail-to-rail gate driver with a light-emitting diode as input, 12.7 V lockout, 5 kV rms',
 calc=dict(count(1,'pin assignment'),rout_high_ohm=(dict(typ=1,max=3),'drop from 15 V to 14.9 V typ, 14.7 V min at 100 mA over the current','p. 4 electrical characteristics')),gaps=dict(OPTOIN,theta_ja_K_W=NOTHETA),notes=[RAIL,'Order codes: TLP5754(E in tubes, TLP5754(TP,E on tape; (LF4) has longer leads and lands.'],
 rows=opto('5|/5000/',3,4,5,('15//30','35'),'6//15','/1.4/4','1.45/1.55/1.70',('12.1/12.7/13.5','11.1/11.7/12.4'),('50//150|1|','50//150|1|'),('15','8'),25,'35/40/','10','/1.8/3.0',('3.0//','3.0//'),4,('peak, 7 V of drop, 15 V supply',', 25 C','30 V supply; '+SPAN))+"""rout_low_ohm|4|/0.07/0.2|10|drop at 100 mA over the current
tj_max_C|3|//125|1|detector, absolute maximum
creepage_mm|3|8.0//|1|clearance and creepage of the package""",
 parts={'TLP5754(TP,E':dict(pins='ANODE NC CATHODE GND VO VCC',pkg=dict(name='SOIC-6W',body_mm=[7.5,3.84,2.3],lands_mm=rowgen.dual(6,9.5,1.27,1.3,.8),loc='p. 16 SO6L outline, p. 12 land pattern of the standard leads: rows 9.5 mm apart, pads 0.8 x 1.3 mm; p. 3 height maximum'))})
SMD8 = lambda p,q:dict(name='SMD-8',body_mm=[9.66,6.4,4.25],lands_mm=rowgen.dual(8,8.7,2.54,1.6,1.5),loc=f'p. {p} land pattern of (LF1), (TP1): rows 8.7 mm apart, pads 1.5 x 1.6 mm; p. {q} outline 11-10C401S, height 4.0 +0.25 mm')
F['lcsc/C99497'] = dict(maker='Toshiba',family='Toshiba TLP352, optocoupled gate driver',revision='Rev.7.0',summary='isolated single 2.5 A gate driver with a light-emitting diode as input, 12.5 V lockout, 3.75 kV rms',calc=dict(count(1,'pin assignment'),**{k:(ohms(d,'1.0/1.6/'),f'{d} V of drop over the peak current there','p. 5 electrical characteristics') for k,d in (('rout_high_ohm',3.5),('rout_low_ohm',2.5))}),
 gaps=dict(OPTOIN,theta_ja_K_W=NOTHETA,tj_max_C='The sheet gives an operating ambient range of -40 to 125 C and no junction temperature.'),notes=[RAIL,'This record describes the surface-mount leads; the same number without an option has through-hole leads.'],
 rows=opto('6|/3750/',4,5,6,('15//30','35'),'6.5//10','/1.0/5','1.4/1.55/1.7',('11.0/12.5/13.5','9.5/11.0/12.0'),('50/130/200|1|','50/130/200|1|'),('15','8'),10,'20/25/','20','/1.5/3.0',('2.0//','2.0//'),5,('peak, 7 V of drop',', 25 C','30 V supply; '+SPAN))+"""creepage_mm|3|7.0//|1|clearance and creepage of the package""",parts={'TLP352(TP1,F)':dict(printed='TLP352',pins='NC ANODE CATHODE NC GND VO NC VCC',pkg=SMD8(12,17))})
F['lcsc/C2916312'] = dict(maker='Lite-On',family='Lite-On LTV-155E, optocoupled gate driver',revision='BNC-OD-FC002/A4',summary='isolated single 1 A gate driver with a light-emitting diode as input, 7.8 V lockout, 3.75 kV rms, five-lead SO-6',calc=count(1,'pin configuration'),gaps=dict(OPTOIN,theta_ja_K_W=NOTHETA),
 notes=[RAIL,'The sheet writes tPHL beside the delay to the high output level and tPLH beside the one to the low level; the record follows the words.'],
 rows=opto('8|/3750/',5,6,7,('10//30','35'),'7//16','/1.9/5','1.2/1.37/1.8',('/7.8/','/6.7/'),('50/120/200|1|','50/110/200|1|'),('35','35'),3,'35/50/','47','/2.1/3.0',('0.8//','0.8//'),5,('peak, 3 V of drop','','20 to 80 %'))+"""rout_high_ohm|6|/0.35/0.6|10|drop at 100 mA over the current|~
rout_low_ohm|6|/0.25/0.4|10|drop at 100 mA over the current|~
tj_max_C|5|//125|1|output IC, absolute maximum""",
 parts={'LTV-155E':dict(pins='ANODE - CATHODE GND VO VCC',pkg=dict(name='SOIC-5',body_mm=[4.4,3.6,2.7],lands_mm=[l for l in rowgen.dual(6,6.25,1.27,1.5,.8) if l[0]!='2'],loc='p. 3 outline: body 2.30 +0.2 mm on a standoff of 0.10 +0.1 mm, both maximum; land pattern overall 7.75 mm, gap 4.75 mm, pads 0.80 x 1.50 mm'))})
for f,k in (('C194137','P314'),('C194137','W314')):
    F['lcsc/'+f]['parts'][f'ACPL-{k}-500E']['rows'] = f"isolation_kV|9|{'3750' if k[0]=='P' else '5000'}//|0.001|rms, 60 s, UL 1577\ncreepage_mm|6|{'7.0' if k[0]=='P' else '8.0'}//|1|clearance of the package, the lesser of clearance and creepage"


# --- more optocoupled drivers, and the ST and Microchip parts beside those above ------------------------------------------------------
PICO = 'VS VCC1 FAULT* VS CATHODE ANODE ANODE CATHODE VEE VCLAMP VOUT VEE VCC2 DESAT VLED VE'
F['lcsc/C2677121'] = dict(maker='STMicroelectronics',family='ST L6389E, 600 V half-bridge driver',revision='DocID029702 Rev 1',calc=count(2,'p. 5 pin description'),
 summary='400 mA source / 650 mA sink half-bridge driver with interlock and a long dead time, 580 V, bootstrap switch on chip',gaps=dict(delay_matching_ns=NOMATCH,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD),
 rows="""supply_V|4|//17|1|recommended operating conditions; the lockout sets the lower end|~
supply_abs_max_V|4|-0.3//18|1|VCC
boot_supply_V|4|//17|1|boot to bridge, recommended operating conditions|~
hs_max_V|4|-3//580|1|bridge pin, while boot to bridge stays below 18 V
dvdt_immunity_V_ns|4|//50|1|slew rate allowed on the bridge pin
uvlo_rising_V|6|9.1/9.6/10.1|1|VCC
uvlo_falling_V|6|7.9/8.3/8.8|1|VCC
boot_uvlo_rising_V|6|8.5/9.5/10.5|1|boot to bridge
boot_uvlo_falling_V|6|7.2/8.2/9.2|1|boot to bridge
quiescent_uA|6|/350/450|1|VCC 15 V
startup_uA|6|/250/330|1|VCC up to 9 V
boot_quiescent_uA|6|//250|1|boot to bridge, high output on
boot_leakage_uA|6|//10|1|boot and bridge at 600 V
boot_switch_ohm|6|/125/|1|bootstrap switch on chip, VCC 12.5 V or more
source_current_A|6|300/400/|0.001|short circuit, pulse shorter than 10 us
sink_current_A|6|500/650/|0.001|short circuit, pulse shorter than 10 us
propagation_delay_on_ns|6|/225/300|1|bridge at 0 V
propagation_delay_off_ns|6|/160/220|1|bridge at 0 V
rise_time_ns|6|/70/100|1|1 nF
fall_time_ns|6|/40/80|1|1 nF
dead_time_ns|6|325/470/615|1|internal, fixed
switching_load_nF|6|/1000/|0.001|load of the rise and fall times
switching_supply_V|6|/15/|1|VCC of the tables
input_high_V|7|1.8//|1|
input_low_V|7|//1.1|1|
tj_max_C|4|-45//125|1|recommended operating junction temperature
tj_abs_max_C|4|//150|1|absolute maximum|~
theta_ja_K_W|4|/150/|1|SO-8""",
 parts={'L6389ED':dict(printed='L6389E',pkg=SO8('p. 15 SO-8 package information, typical length and width, maximum height'),pins='LIN HIN VCC GND LVG OUT HVG VBOOT')})
for file,name,mpn,rev,amps,high,low,d1,d2 in (('C627002','MCP14A0304','MCP14A0304-E/MS','DS20006046A','3','/2.4/4','/1.6/3','/17/23','/21/26'),('C635867','MCP14A0454','MCP14A0454-E/MS','DS20005985A','4.5','/1.7/2.7','/1.3/2.3','/16/23','/19/26')):
    F['lcsc/'+file] = dict(maker='Microchip Technology',family=f'Microchip {name[:-1]}3, {name}, {name[:-1]}5, dual low-side driver with enable',revision=rev,summary=f'dual {amps} A non-inverting low-side gate driver with enable inputs, 4.5 to 18 V, thresholds for 1.8 V logic and up, no undervoltage lockout',
     calc=count(2),gaps=dict(NOUV,**TJ150,delay_matching_ns=NOMATCH),notes=[MICROCHIP_NOTE,'The enable pins have pull-ups on chip: an open pin leaves its output enabled.'],
     rows=f"""supply_V|4|4.5//18|1|operating range of the table
supply_abs_max_V|3|//20|1|VDD
input_high_V|4|2.0//|1|the typical rising threshold is 1.6 V
input_low_V|4|//0.8|1|the typical falling threshold is 1.3 V
input_hysteresis_V|4|/0.3/|1|
source_current_A|4|/{amps}/|1|peak, VDD 18 V
sink_current_A|4|/{amps}/|1|peak, VDD 18 V
rout_high_ohm|4|{high}|1|10 mA, VDD 18 V
rout_low_ohm|4|{low}|1|10 mA, VDD 18 V
rise_time_ns|4|/12/17|1|VDD 18 V, 1800 pF, 25 C
fall_time_ns|4|/12/17|1|VDD 18 V, 1800 pF, 25 C
propagation_delay_on_ns|4|{d1}|1|VDD 18 V, input 5 V, 1800 pF, 25 C
propagation_delay_off_ns|4|{d2}|1|VDD 18 V, input 5 V, 1800 pF, 25 C
quiescent_uA|4|/620/900|1|inputs and enables at 0 V
switching_load_nF|4|/1800/|0.001|load of the switching times
switching_supply_V|4|/18/|1|VDD of the switching times
tj_abs_max_C|6|//150|1|maximum junction temperature
theta_ja_K_W|6|/158/|1|MSOP-8, four-layer board of JESD 51-7""",
     parts={mpn:dict(printed=name,pins='ENA INA GND INB OUTB VDD OUTA ENB',pkg=dict(name='MSOP-8',body_mm=[3.0,3.0,1.1],lands_mm=rowgen.dual(8,4.4,.65,1.45,.45),loc='MSOP (MS) drawings C04-111C and C04-2111A: rows 4.40 mm apart, pads 0.45 x 1.45 mm, 5.85 mm over all'))})
F['lcsc/C5003'] = dict(maker='Toshiba',family='Toshiba TLP350, optocoupled gate driver',revision='Rev.1.0',summary='isolated single 2.5 A gate driver with a light-emitting diode as input, 12.5 V lockout, 3.75 kV rms',
 calc=dict(count(1,'p. 2 pin assignment'),rout_high_ohm=(ohms(3.5,'1.0/2.5'),'3.5 V of drop over the peak current there','p. 5 electrical characteristics'),rout_low_ohm=(ohms(2.5,'1.0/2.5'),'2.5 V of drop over the peak current there','p. 5 electrical characteristics')),
 gaps=dict(OPTOIN,theta_ja_K_W=NOTHETA),notes=[RAIL,'The maker marks this sheet: not recommended for new design.','This record describes the surface-mount leads; the same number without an option has through-hole leads.'],
 rows=opto('4|/3750/',4,5,6,('15//30','35'),'7.5//10','/1.2/5','/1.6/1.8',('11.0/12.5/13.5','9.5/11.0/12.0'),('50/150/500|1|','50/150/500|1|'),('15','8'),10,'15//','20','/1.5/2.0',('1.0/2.5/','1.0/2.5/'),5,('peak, 3.5 V of drop at the high and 2.5 V at the low level, 30 V supply',', 25 C','30 V supply; '+SPAN))+"""tj_max_C|4|//125|1|detector, absolute maximum
creepage_mm|3|7.0//|1|clearance and creepage of the package""",parts={'TLP350(TP1,F)':dict(printed='TLP350',pins='NC ANODE CATHODE NC GND VO NC VCC',pkg=SMD8(13,18))})
F['lcsc/C150122'] = dict(maker='Toshiba',family='Toshiba TLP152, optocoupled gate driver',revision='Rev.6.0',summary='isolated single 2.5 A gate driver with a light-emitting diode as input, 8.7 V lockout for supplies from 10 V, 3.75 kV rms, five-lead SO-6',
 calc=dict(count(1,'p. 2 pin assignment'),rout_high_ohm=(ohms(4,'1.0/2.2'),'4 V of drop over the peak current there; at 100 mA the high level is 1.5 V typ under a supply of 10 V','p. 4 electrical characteristics')),gaps=dict(OPTOIN,theta_ja_K_W=NOTHETA,tj_max_C='The sheet gives an operating ambient range of -40 to 100 C and no junction temperature.'),notes=[RAIL],
 rows=opto('4|3750//',3,4,5,('10//30','35'),'10//15','/1.5/7.5','1.40/1.57/1.80',('7.8/8.7/9.7','7.5/8.4/9.4'),('50/95/170|1|','50/110/190|1|'),('18','22'),10,'20//','20','/1.9/3.0',('1.0/2.2/','1.0/2.4/'),4,('peak, 15 V supply, 4 V of drop at the high and 2 V at the low level',', 25 C','30 V supply; '+SPAN)).replace('input_current_mA|4','input_current_mA|3')+"""rout_low_ohm|4|/0.1/1.0|10|drop at 100 mA over the current, VCC 10 V
creepage_mm|2|5.0//|1|clearance and creepage of the package""",
 parts={'TLP152(TPL,E':dict(printed='TLP152',pins='ANODE - CATHODE GND VO VCC',pkg=dict(name='SOIC-5',body_mm=[4.55,3.7,2.3],lands_mm=[l for l in rowgen.dual(6,6.3,1.27,1.2,.8) if l[0]!='2'],loc='p. 13 outline 11-4L1S: body 2.1 +0.1 mm on a standoff of 0.1 mm; p. 8 land pattern: rows 6.3 mm apart, pads 0.8 x 1.2 mm'))})
F['lcsc/C396025'] = dict(maker='Toshiba',family='Toshiba TLP5214A, optocoupled gate driver with desaturation detection',revision='2017-03-09',summary='isolated single 4 A gate driver with a light-emitting diode as input, desaturation detection, soft turn-off, fault feedback and Miller clamp, 11.6 V lockout, 5 kV rms',
 calc=dict(count(1,'p. 2 pin configuration'),rout_high_ohm=(dict(typ=1,max=3),'drop from the supply of 0.1 V typ and 0.3 V max at 100 mA over the current','p. 5 electrical characteristics')),gaps=dict(theta_ja_K_W=NOTHETA,tj_max_C='The sheet gives an operating ambient range of -40 to 110 C and no junction temperature.'),
 notes=[RAIL,'VCC1 supplies the fault output only; the drive input is a diode with two anode pins (6, 7) and two cathode pins (5, 8). VEE is on pins 9 and 12.'],
 rows=opto('6|5000//',3,5,7,('15//30','35'),'7.5//10','/0.8/6','1.4//1.7',('10.5/11.6/13.5','9.2/10.3/11.1'),('50/85/150|1|','50/90/150|1|'),('32','18'),25,'35//','10','/2.4/3.8',('1.2/4.0/','1.2/3.5/'),4,('peak, 4 V of drop at the high and 2.5 V at the low level; 3 A or more at 7 V of drop',', 25 C','30 V supply, 10 to 90 %'))+"""input_supply_V|4|3.3//5.5|1|VCC1, supply of the fault output
rout_low_ohm|5|/0.1/0.2|10|drop at 100 mA over the current
desat_threshold_V|5|5.9/6.5/7.5|1|DESAT to VE
desat_blanking_ns|7|/1.1/|1000|leading edge
clamp_threshold_V|5|/2.5/|1|Miller clamp pin to VEE
clamp_current_A|5|0.56/1.8/|1|Miller clamp, 2.5 V of drop
creepage_mm|1|8.0//|1|clearance and creepage of the package""",
 parts={'TLP5214A(TP,E':dict(printed='TLP5214A',pins=PICO,pkg=dict(name='SOIC-16W',body_mm=[10.3,7.5,2.3],lands_mm=rowgen.dual(16,9.5,1.27,1.3,.8),loc='p. 1 outline 11-10M1 and greatest height; p. 17 land pattern: rows 9.5 mm apart, pads 0.8 x 1.3 mm'))})
F['lcsc/C908115'] = dict(F['lcsc/C93224'],family='Broadcom (Avago) ACPL-330J, optocoupled gate driver with desaturation detection and automatic fault reset',revision='AV02-1280EN',gaps=dict(theta_ja_K_W=F['lcsc/C93224']['gaps']['theta_ja_K_W']),
 notes=[*F['lcsc/C93224']['notes'],'VCC1 supplies the fault output only.'],rows=F['lcsc/C93224']['rows'].replace('supply_abs_max_V|5|//35','supply_abs_max_V|5|//33')+'\ninput_supply_V|2|3.3//5.5|1|VCC1, supply of the fault output',
 parts={'ACPL-330J-500E':dict(printed='ACPL-330J',what='1.0 A minimum',pins=PICO,pkg=SO16A)})
GULL = lambda loc,l,w,h,span,pad,widths:dict(name='SMD-8',body_mm=[l,w,h],lands_mm=[[n,x,y,a,widths[str(n) in '2367']] for n,x,y,a,b in rowgen.dual(8,span-pad,2.54,pad,1.0)],loc=loc)
F['lcsc/C49269355'] = dict(maker='Broadcom',family='Broadcom (Avago) HCPL-3120, HCNW3120, optocoupled gate driver',revision='AV02-0161EN',summary='isolated single 2.5 A gate driver with a light-emitting diode as input, 12.3 V lockout, {what}',
 calc=dict(count(1,'p. 2 functional diagram'),rout_high_ohm=(ohms(4,'0.5/1.5'),'4 V of drop over the peak current there; at 100 mA the high level is 3 V typ under the supply','p. 14 electrical specifications')),gaps=OPTOIN,
 notes=[RAIL,'This record describes the gull-wing surface-mount leads; the same number with -000E has through-hole leads.'],
 rows=opto('3|{iso}',13,14,15,('15//30','35'),'{on}//16','/2.3/{th}','{vf}',('11.0/12.3/13.5','9.5/10.7/12.0'),('0.10/0.30/0.50|1000|','0.10/0.30/0.50|1000|'),('0.1','0.1'),10,'25/35/','10','/2.5/5.0',('0.5/1.5/','0.5/2.0/'),13,('peak, 4 V of drop at the high and 2.5 V at the low level; 2 A or more at 15 V of drop','','30 V supply; '+SPAN)).replace('/0.1/|1|30 V','/0.1/|1000|30 V')+"""tj_max_C|25|//125|1|limit of the thermal model for the diode and the output IC
theta_ja_K_W|25|/194/|1|output IC to ambient, its own power alone, with 83 K/W from case to ambient measured in still air on a board of 2.5 x 2.5 inch with small traces; the diode adds 140 K/W|~
rout_low_ohm|14|/0.1/0.5|10|drop at 100 mA over the current
creepage_mm|11|{gap}//|1|clearance of the package, the lesser of clearance and creepage""",
 parts={'HCPL-3120-500E':dict(printed='HCPL-3120',what='3.75 kV rms',pins='NC ANODE CATHODE NC VEE VO VO VCC',pkg=GULL('p. 5 gull-wing outline (height: body 3.56 +0.13 mm over the seating plane by 0.635 +0.13 mm) and land pattern: 10.9 mm over all, pads 2.0 mm long, 1.016 mm wide at the corners and 1.27 mm inside, at the lead pitch of 2.54 mm',9.65,6.35,4.46,10.9,2.0,{False:1.016,True:1.27}),
   rows="""isolation_kV|3|3750//|0.001|rms, 60 s, UL 1577
input_current_mA|13|7//16|1|forward current of the input for the on state
input_threshold_mA|14|/2.3/5.0|1|forward current that turns the output on
input_vf_V|14|1.2/1.5/1.8|1|10 mA
creepage_mm|11|7.1//|1|clearance of the package, the lesser of clearance and creepage"""),
  'HCNW3120-500E':dict(printed='HCNW3120',what='5 kV rms, 9.6 mm clearance',pins='NC ANODE CATHODE NC VEE NC VO VCC',pkg=GULL('p. 9 gull-wing outline (height: body 4.00 mm maximum over the seating plane by 0.75 +0.25 mm) and land pattern: 13.56 mm over all, pads 1.3 x 2.29 mm at the lead pitch of 2.54 mm',11.15,9.0,5.0,13.56,2.29,{False:1.3,True:1.3}),
   rows="""isolation_kV|3|5000//|0.001|rms, 60 s, UL 1577
input_current_mA|13|10//16|1|forward current of the input for the on state|~
input_threshold_mA|14|/2.3/8.0|1|forward current that turns the output on
input_vf_V|14|/1.6/1.95|1|10 mA
creepage_mm|11|9.6//|1|clearance of the package, the lesser of clearance and creepage""")})

F['lcsc/C27553'] = dict(maker='Broadcom',family='Broadcom (Avago) HCPL-316J, optocoupled gate driver with desaturation detection and logic inputs',revision='AV02-0717EN',summary='isolated single 2.5 A gate driver with inverting and non-inverting logic inputs, desaturation detection, soft turn-off, fault output and reset, 12.3 V lockout, 5 kV rms',
 calc=dict(count(1,'p. 4 pin descriptions'),rout_high_ohm=(ohms(4,'0.5/1.5'),'4 V of drop over the peak current there; at 100 mA the high level is 2.5 V typ under the supply','p. 9 electrical specifications')),gaps=dict(theta_ja_K_W='The sheet gives 30 K/W from the output IC to pins 9 and 10 and reckons with 50 K/W from there to ambient on a good board, 100 K/W on the worst: no value of the part.'),
 notes=[RAIL,'The output pulls up through a Darlington stage: the high level stays 2 to 3 V under VC.','A fault is latched until RESET is pulled low.'],
 rows="""input_supply_V|8|4.5//5.5|1|VCC1, input side
supply_V|8|15//30|1|output side, recommended operating conditions
supply_abs_max_V|8|-0.5//35|1|output side
input_quiescent_uA|9|/17/22|1000|VCC1 5.5 V, output high; 11 mA max with the output low
quiescent_uA|9|/2.5/5|1000|output side
input_high_V|9|2.0//|1|
input_low_V|9|//0.8|1|
source_current_A|9|0.5/1.5/|1|peak, 4 V of drop; 2 A or more at 15 V
sink_current_A|9|0.5/2.3/|1|peak, 2.5 V of drop; 2 A or more at 15 V
rout_low_ohm|9|/0.17/0.5|10|drop at 100 mA over the current
uvlo_rising_V|9|11.6/12.3/13.5|1|
uvlo_falling_V|9|/11.1/12.4|1|
desat_threshold_V|9|6.5/7.0/7.5|1|DESAT to VE
propagation_delay_on_ns|10|0.10/0.30/0.50|1000|
propagation_delay_off_ns|10|0.10/0.32/0.50|1000|
rise_time_ns|10|/0.1/|1000|30 V supply, 10 to 90 %
fall_time_ns|10|/0.1/|1000|30 V supply, 90 to 10 %
switching_load_nF|10|/10/|1|load of the switching times, behind 10 ohm
switching_supply_V|10|/30/|1|output supply of the switching times|~
dvdt_immunity_V_ns|10|15/30/|1|common-mode transient immunity, 25 C
isolation_kV|5|5000//|0.001|rms, 60 s, UL 1577
tj_max_C|8|//125|1|output IC, absolute maximum
creepage_mm|8|8.3//|1|clearance and creepage of the package""",
 parts={'HCPL-316J-500E':dict(printed='HCPL-316J',pins='VIN+ VIN- VCC1 GND1 RESET* FAULT* VLED1+ VLED1- VEE VEE VOUT VC VCC2 DESAT VLED2+ VE',pkg=dict(SO16A,loc=SO16A['loc'].replace('p. 3','p. 5')))})


# --- ROHM: 600 V half bridge, 1200 V half bridge with a transformer on chip, isolated singles, 100 V half bridge, low side ------------
RO = 'ROHM Semiconductor'
RSOP8 = dict(name='SOIC-8',body_mm=[5.0,4.4,1.71],loc='p. 1 greatest height and p. {} outline of SOP8 (EX112-5001-1), nominal length and width; no land pattern in the sheet')
TJ150_ROHM = dict(tj_max_C='The sheet gives a greatest junction temperature of 150 C and an operating range for the ambient only.')
RINT = 'The driver has an interlock (both inputs high: both outputs low) and no dead time.'
for file,rev,amps,vmax,absmax,hsabs,low,drop,ton,toff,tr,tf,dead,page in (('bs2101f','2.JUN.2016 Rev.002',('60//','130//'),18,20,620,'1.0',('//2.8','//1.2'),'120/220/320','130/220/330','60/200/300','20/100/170','',18),
        ('bs2103f','2.JUN.2016 Rev.003',('60//','130//'),18,20,620,'1.0',('//2.8','//1.2'),'120/220/320','130/220/330','60/200/300','20/100/170','80/160/240',19),
        ('bs2114f','26.Jan.2017 Rev.001',('/500/','/500/'),20,25,625,'0.8',('//0.5','//0.5'),'150/250/370','150/250/370','/30/70','/30/70','80/160/240',18)):
    ROHMMPN = file.upper()+'-E2'
    F[f'rohm/{file}-e'] = dict(maker=RO,family=f'ROHM {file.upper()}, 600 V half-bridge driver',revision=rev,calc=count(2,'p. 2 pin description'),
     summary=f"{amps[0].strip('/')} mA source / {amps[1].strip('/')} mA sink ({'minimum' if amps[0].endswith('//') else 'typical'}) high-side and low-side driver, 600 V, 8.9 V lockout on both supplies, {'interlock and 160 ns of dead time' if dead else 'independent inputs'}",
     gaps=TJ150_ROHM if dead else dict(TJ150_ROHM,dead_time_ns=NODEAD,delay_matching_ns='The electrical table gives no matching; the first page names 50 ns at most.'),
     notes=['A bootstrap diode is needed outside.'],
     rows=f"""supply_V|4|10//{vmax}|1|recommended operating ratings
supply_abs_max_V|3|-0.3//{absmax}|1|VCC
boot_supply_V|4|10//{vmax}|1|VB to VS, recommended operating ratings
hs_max_V|4|//600|1|VS, recommended operating ratings
boot_abs_max_V|3|-0.3//{hsabs}|1|VB to COM
dvdt_immunity_V_ns|3|//50|1|slew rate allowed on VS
uvlo_rising_V|5|8/8.9/9.8|1|VCC|~
uvlo_falling_V|5|7.4/8.2/9|1|VCC|~
boot_uvlo_rising_V|5|8/8.9/9.8|1|VB to VS|~
boot_uvlo_falling_V|5|7.4/8.2/9|1|VB to VS|~
boot_leakage_uA|5|//50|1|VB and VS at 600 V
boot_quiescent_uA|5|20/60/150|1|input at 0 V or 5 V
quiescent_uA|5|50/120/240|1|input at 0 V or 5 V
input_high_V|5|2.6//|1|
input_low_V|5|//{low}|1|
rout_high_ohm|5|{drop[0]}|50|drop from the supply at 20 mA over the current|~
rout_low_ohm|5|{drop[1]}|50|drop at 20 mA over the current|~
source_current_A|5|{amps[0]}|0.001|output at 0 V, pulse of 10 us at most|~
sink_current_A|5|{amps[1]}|0.001|output at 15 V, pulse of 10 us at most|~
propagation_delay_on_ns|5|{ton}|1|VS at 0 V
propagation_delay_off_ns|5|{toff}|1|VS at 0 V or 600 V
rise_time_ns|5|{tr}|1|1 nF
fall_time_ns|5|{tf}|1|1 nF
"""+(f"""dead_time_ns|5|{dead}|1|internal, fixed
delay_matching_ns|5|//50|1|high side against low side, turn-on and turn-off
""" if dead else '')+"""switching_load_nF|5|/1000/|0.001|load of the switching times
switching_supply_V|5|/15/|1|VCC and VB to VS of the tables
tj_abs_max_C|3|//150|1|
theta_ja_K_W|3|/109.8/|1|four-layer board of JESD 51-7; 197.4 K/W on one layer""",
     parts={ROHMMPN:dict(printed=file.upper(),pins='LIN HIN VCC COM LO VS HO VB',pkg=dict(RSOP8,loc=RSOP8['loc'].format(page)))})
for file,rev,p,clamp,vccb,vcca,pins,pkgpage in (('bm60212fv-c','18.Jan.2018 Rev.001',(9,8,10),True,'0.54/0.85/1.35','0.49/0.73/1.15','NC GND2 NC MCA OUTAL OUTAH VCCA NC GND2 NC GND1 ENA INA INB VREG VCCB OUTBH OUTBL MCB GND1',22),
        ('bm60213fv-c','26.Oct.2018 Rev.001',(8,7,9),False,'0.60/1.00/1.60','0.30/0.57/0.97','NC GND2 NC NC OUTAL OUTAH VCCA NC GND2 NC GND1 ENA INA INB VREG VCCB OUTBH OUTBL PGND GND1',21)):
    rec_,ab,el = p
    F[f'rohm/{file}-e'] = dict(maker=RO,family=f'ROHM {file.upper()}, 1200 V half-bridge driver with a transformer on chip',revision=rev,calc=count(2,'p. 3 pin descriptions'),
     summary=f"4.5 A source / 3.9 A sink high-side and low-side driver, 1200 V, separate turn-on and turn-off pins, {'Miller clamps, ' if clamp else ''}9.5 V lockout, enable",
     gaps=dict(TJ150_ROHM,dead_time_ns=RINT,boot_leakage_uA='The sheet gives no leakage of the high side.',switching_supply_V='The switching times are given for the whole range of 10 to 24 V.'),
     notes=['The low side shares its ground with the inputs: only the high side floats, and the sheet gives no isolation rating.','A bootstrap diode for 1200 V is needed outside, or a floating supply.','VREG is the supply of the input side, made on chip; it needs its capacitor.'],
     rows=f"""supply_V|{rec_}|10/15/24|1|VCCB, recommended operating conditions
supply_abs_max_V|{ab}|-0.3//30.0|1|VCCB to GND1
boot_supply_V|{rec_}|10/15/24|1|VCCA to GND2, recommended operating conditions
hs_max_V|{rec_}|//1200|1|GND2, recommended operating conditions
boot_abs_max_V|{ab}|-0.3//1230|1|VCCA to GND1
uvlo_rising_V|{el}|9.0/9.5/10.0|1|VCCB
uvlo_falling_V|{el}|8.0/8.5/9.0|1|VCCB
boot_uvlo_rising_V|{el}|9.0/9.5/10.0|1|VCCA to GND2
boot_uvlo_falling_V|{el}|8.0/8.5/9.0|1|VCCA to GND2
quiescent_uA|{el}|{vccb}|1000|VCCB, low output off
boot_quiescent_uA|{el}|{vcca}|1000|VCCA, high output off
input_high_V|{el}|2.0//|1|
input_low_V|{el}|//0.8|1|
source_current_A|{el}|3.0/4.5/|1|guaranteed by design
sink_current_A|{el}|3.0/3.9/|1|guaranteed by design
rout_high_ohm|{el}|0.4/0.9/2.0|1|40 mA
rout_low_ohm|{el}|0.2/0.6/1.3|1|40 mA
propagation_delay_on_ns|{el}|35/55/75|1|
propagation_delay_off_ns|{el}|35/55/75|1|
delay_matching_ns|{el}|//25|1|high side against low side, turn-on and turn-off
pulse_min_ns|{el}|//60|1|shortest input pulse that passes
rise_time_ns|{el}|/50/|1|10 nF, 10 to 90 %
fall_time_ns|{el}|/50/|1|10 nF, 90 to 10 %
switching_load_nF|{el}|/10/|1|load of the rise and fall times
dvdt_immunity_V_ns|{el}|100//|1|common-mode transient immunity, guaranteed by design
"""+(f'clamp_threshold_V|{el}|1.8/2.0/2.2|1|Miller clamp pins to the ground of their side\n' if clamp else '')+f"""tj_abs_max_C|{ab}|//150|1|
theta_ja_K_W|{rec_}|/80.6/|1|four-layer board of JESD 51; 151.5 K/W on one layer""",
     parts={file.upper()+'E2':dict(printed=file.upper()[:7],pins=pins,pkg=dict(name='SSOP-20W',body_mm=[6.5,6.1,2.01],loc=f'p. 1 greatest height and p. {pkgpage} outline of SSOP-B20W (B0745), pitch 0.65 mm; no land pattern in the sheet'))})
for file,vcc2,uv,extra,pkgpage in (('bm61s41rfv-c','16//24',('14.6/15.0/15.4','14.1/14.5/14.9'),'',23),('bm61s40rfv-c','16//20',('14.6/15.0/15.4','14.1/14.5/14.9'),' and an overvoltage cut-off at 21.5 V',24),('bm61m41rfv-c','9//24',('7.4/7.8/8.2','7.0/7.4/7.8'),'',23)):
    F[f'rohm/{file}-e'] = dict(maker=RO,family=f'ROHM {file.upper()}, isolated single gate driver',revision='30.Mar.2020 Rev.002' if '61s' in file else '30.Mar.2020 Rev.003',calc=count(1,'p. 3 pin descriptions'),
     summary=f"isolated single 4 A gate driver with Miller clamp{extra}, {'for silicon carbide MOSFETs, ' if '61s' in file else ''}{uv[0].split('/')[1]} V lockout, 3.75 kV rms",
     gaps=dict(TJ150_ROHM,switching_supply_V='The switching times are given for the whole range of the output supply.'),
     notes=['INA is the non-inverting and INB the inverting input: the output is high with INA high and INB low.','The table counts the lockout from the side of the lockout: its OFF voltage is the rising threshold of the supply, its ON voltage the falling one.'],
     rows=f"""supply_V|9|{vcc2}|1|VCC2, recommended operating conditions
supply_abs_max_V|8|-0.3//30.0|1|VCC2 to GND2
input_supply_V|9|4.5//5.5|1|VCC1, recommended operating conditions
input_abs_max_V|8|-0.3//7.0|1|VCC1 to GND1
input_quiescent_uA|11|0.2/0.4/1.0|1000|VCC1, output low
quiescent_uA|11|0.30/0.70/1.20|1000|VCC2, output low
quiescent_on_uA|11|0.22/0.52/0.90|1000|VCC2, output high
input_high_V|11|2.0//|1|
input_low_V|11|//0.8|1|
pulse_min_ns|11|60//|1|shortest input pulse that passes
rout_high_ohm|11|0.3/0.67/1.5|1|40 mA
rout_low_ohm|11|0.15/0.45/0.98|1|40 mA
source_current_A|11|4.0//|1|VCC2 18 V, guaranteed by design|~
sink_current_A|11|4.0//|1|VCC2 18 V, guaranteed by design|~
propagation_delay_on_ns|11|45/55/65|1|
propagation_delay_off_ns|11|45/55/65|1|
rise_time_ns|11|/15/|1|2 nF, 10 to 90 %
fall_time_ns|11|/15/|1|2 nF, 90 to 10 %
switching_load_nF|11|/2/|1|load of the rise and fall times
clamp_threshold_V|11|1.8/2/2.2|1|Miller clamp pin to GND2; the clamp has the resistance of the sink transistor
dvdt_immunity_V_ns|11|100//|1|common-mode transient immunity, guaranteed by design
uvlo_rising_V|11|{uv[0]}|1|VCC2
uvlo_falling_V|11|{uv[1]}|1|VCC2
input_uvlo_rising_V|11|3.95/4.2/4.45|1|VCC1
input_uvlo_falling_V|11|3.75/4.0/4.25|1|VCC1
isolation_kV|9|3750//|0.001|rms, 60 s, UL 1577
isolation_surge_kV|9|6000//|0.001|peak, surge isolation voltage
creepage_mm|9|8.1//|1|clearance and creepage of the package
tj_abs_max_C|8|//150|1|
theta_ja_K_W|8|/108.9/|1|output side, four-layer board of JESD 51; input side 101.8 K/W""",
     parts={file.upper()+'E2':dict(printed=file.upper()[:8],pins='GND2 MC OUT VCC2 GND2 GND1 VCC1 INA INB GND1',pkg=dict(name='SSOP-10W',body_mm=[8.0,3.5,1.9],loc=f'p. {pkgpage} outline of SSOP-B10W (EX078-5002), pitch 0.65 mm, rows 10.2 mm over the leads; no land pattern in the sheet'))})
F['rohm/bd2310g-e'] = dict(maker=RO,family='ROHM BD2310G, single low-side driver with a logic supply pin',revision='26.Mar.2020 Rev.001',calc=count(1,'p. 2 pin descriptions'),
 summary='single 4 A low-side gate driver, 4.5 to 18 V, input thresholds that follow a logic supply of 2.0 to 5.5 V, 3.8 V lockout',
 gaps=dict(TJ150_ROHM,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD),notes=['The input thresholds are shares of the logic supply VREF: high from 0.6 VREF at most, low from 0.2 VREF at least.','The lockout is far below the threshold of most transistors: it does not protect a gate that needs 8 V.'],
 rows="""supply_V|4|4.5/12/18|1|recommended operating conditions
supply_abs_max_V|3|-0.3//20|1|VCC
logic_supply_V|4|2.0/3.3/5.5|1|VREF, recommended operating conditions
quiescent_uA|4|/35/70|1|input low
uvlo_rising_V|4|3.1/3.8/4.5|1|
uvlo_falling_V|4|2.9/3.6/4.3|1|
source_current_A|4|/4/|1|short circuit, pulse of 1 us at most|~
sink_current_A|4|/4/|1|short circuit, pulse of 1 us at most|~
propagation_delay_on_ns|4|/15/30|1|
propagation_delay_off_ns|4|/15/30|1|
rise_time_ns|4|/10/20|1|1 nF
fall_time_ns|4|/10/20|1|1 nF
pulse_min_ns|4|//50|1|shortest input pulse that passes
switching_load_nF|4|/1000/|0.001|load of the rise and fall times
switching_supply_V|4|/12/|1|VCC of the table
tj_abs_max_C|3|//150|1|
theta_ja_K_W|3|/185.4/|1|four-layer board of JESD 51-7; 376.5 K/W on one layer""",
 parts={'BD2310G-TR':dict(printed='BD2310G',pins='VCC GND IN VREF OUT',pkg=dict(name='SOT-23-5',body_mm=[2.9,1.6,1.25],loc='p. 14 outline of SSOP5 (EX106-5001-2), pitch 0.95 mm; no land pattern in the sheet'))})
F['rohm/bd2320efj-la-e'] = dict(maker=RO,family='ROHM BD2320EFJ-LA, 100 V half-bridge driver',revision='29.Mar.2022 Rev.002',calc=dict(count(2,'p. 2 pin description')),
 summary='3.5 A source / 4.5 A sink high-side and low-side driver, 100 V, independent inputs, 6.0 V lockout, bootstrap diode on chip',gaps=dict(TJ150_ROHM,dead_time_ns=NODEAD),
 notes=['VB may not pass 100 V, so the bridge voltage must stay below that by the boot supply.'],
 rows="""supply_V|3|7.5//14.5|1|recommended operating conditions
supply_abs_max_V|3|-0.3//15|1|VCC
boot_supply_V|3|7.0//14.5|1|VB to VS, recommended operating conditions
boot_abs_max_V|3|-0.3//100|1|VB to GND
hs_max_V|3|-7.0//95|1|VS, recommended operating conditions
hs_abs_max_V|3|-15//100|1|VS
dvdt_immunity_V_ns|3|//50|1|slew rate allowed on VB and VS
boot_leakage_uA|4|/0/10|1|VB and VS at 100 V
quiescent_uA|4|60/120/240|1|both inputs low
boot_quiescent_uA|4|40/80/160|1|both inputs low
uvlo_rising_V|4|4.6/6.0/7.4|1|VCC
uvlo_falling_V|4|4.2/5.5/6.8|1|VCC
boot_uvlo_rising_V|4|4.1/5.4/6.7|1|VB to VS
boot_uvlo_falling_V|4|3.7/4.9/6.1|1|VB to VS
input_high_V|4|1.50/2.15/2.80|1|
input_low_V|4|0.80/1.25/1.70|1|
rout_high_ohm|4|/16/|0.1|drop at 10 mA over the current|~
rout_low_ohm|4|/8/|0.1|drop at 10 mA over the current|~
source_current_A|4|/3.5/|1|output at 0 V, not tested on every part|~
sink_current_A|4|/4.5/|1|output at 12 V, not tested on every part|~
boot_diode_vf_V|4|0.95/1.90/3.80|1|100 mA; 0.53 V typ at 100 uA
boot_diode_ohm|4|5.0/10.0/20.0|1|80 to 100 mA
propagation_delay_on_ns|5|10/27/50|1|
propagation_delay_off_ns|5|10/29/50|1|
rise_time_ns|5|/8/|1|1 nF
fall_time_ns|5|/6/|1|1 nF
delay_matching_ns|5|/2.0/12|1|one side turning off against the other turning on|~
switching_load_nF|5|/1/|1|load of the rise and fall times
switching_supply_V|5|/12.0/|1|VCC and VB to VS of the table|~
tj_abs_max_C|3|//150|1|
theta_ja_K_W|3|/45.2/|1|four-layer board of JESD 51 with thermal vias; 206.4 K/W on one layer""",
 parts={'BD2320EFJ-LAE2':dict(printed='BD2320EFJ-LA',pins='VCC VB HO VS HIN LIN GND LO EP',pkg=dict(name='SOIC-8EP',body_mm=[4.9,3.9,1.0],loc='p. 17 outline of HTSOP-J8 (EX169-5002-2), pitch 1.27 mm, pad on the underside 3.2 x 2.4 mm, joined to GND; no land pattern in the sheet'))})


# --- Infineon: isolated duals of two generations, and the dual low side beside those of partgen_driver ---------------------------------
IF = 'Infineon Technologies'
W16 = dict(name='SOIC-16W',body_mm=[10.3,7.5,2.65],lands_mm=rowgen.dual(16,10,1.27,1.8,.65))
N16 = dict(name='SOIC-16',body_mm=[10.0,4.0,1.75],lands_mm=rowgen.dual(16,5.7,1.27,1.31,.65))
W14 = dict(name='SOIC-14W',body_mm=[10.3,7.5,2.65],lands_mm=[[str(int(l[0])-2*(int(l[0])>13)),*l[1:]] for l in rowgen.dual(16,10,1.27,1.8,.65) if l[0] not in ('12','13')])
L13 = dict(name='LGA-13',body_mm=[5.0,5.0,1.01],lands_mm=[[str(int(l[0])-(int(l[0])>11)),*l[1:]] for l in rowgen.dual(14,4.1,.65,.75,.35) if l[0]!='11'])
I16 = 'INA INB VDDI GNDI DISABLE NC NC SLDON GNDB OUTB VDDB NC NC GNDA OUTA VDDA'
EDI4 = 'uvlo_rising_V|15|4.0/4.2/4.4|1|VDDA, VDDB\nuvlo_falling_V|15|/3.9/|1|VDDA, VDDB'
EDI8 = 'uvlo_rising_V|15|7.6/8.0/8.4|1|VDDA, VDDB\nuvlo_falling_V|15|/7.0/|1|VDDA, VDDB'
EDI13 = 'uvlo_rising_V|15|13.0/13.7/14.2|1|VDDA, VDDB\nuvlo_falling_V|15|/12.9/|1|VDDA, VDDB'
FUNC = '\nisolation_kV|{0}|1500//|0.001|DC, 10 ms, production test: functional isolation, not a safety barrier\nisolation_working_V|{0}|{1}//|1|rms\ncreepage_mm|{0}|{2}//|1|clearance and creepage of the package, input to output'
REIN = '\nisolation_kV|22|5700//|0.001|rms, 60 s, UL 1577\nisolation_working_V|21|1420//|1|DC; 1420 V peak repetitive\nisolation_surge_kV|21|6250//|0.001|peak, tested at 1.6 times\ncreepage_mm|21|8.0//|1|clearance and creepage of the package, input to output'
RTH = '\ntheta_ja_K_W|13|/{}/|1|simulated on the four-layer board of JESD 51-7\ntheta_jc_top_K_W|13|/{}/|1|\ntheta_jb_K_W|13|/{}/|1|'
WFOOT = 'p. 32 outline and p. 33 land pattern of PG-DSO-16-30: rows 10.0 mm apart, pads 0.65 x 1.8 mm'
NFOOT = 'p. 31 outline and land pattern of PG-DSO-16-11: rows 5.70 mm apart, pads 0.65 x 1.31 mm; the lands printed beside the outline are the same for the whole DSO-16'
F['infineon/2edf7275k'] = dict(maker=IF,family='Infineon EiceDRIVER 2EDi (2EDF, 2EDS), isolated dual gate driver',revision='Rev. 2.8',calc=dict(count(2,'p. 7 pin description')),summary='isolated dual 4 A source / 8 A sink gate driver, {what}',
 notes=['The input side runs from 3.0 to 3.5 V; for a higher supply the regulator on chip is switched on with SLDON at the input ground, and a resistor in series with VDDI carries the difference.','The drivers have no interlock and no dead time.'],
 rows="""input_supply_V|14|3.0//3.5|1|VDDI without the regulator on chip
input_abs_max_V|12|-0.3//4.0|1|VDDI
input_quiescent_uA|14|/1.4/|1000|no switching
input_uvlo_rising_V|14|2.75/2.85/2.95|1|VDDI
input_uvlo_falling_V|14|/2.70/|1|VDDI
input_high_V|15|1.65/2.0/2.35|1|
input_low_V|15|/1.2/|1|
supply_abs_max_V|12|-0.3//22|1|VDDA, VDDB; the raised 2 beside it is a footnote|~
rout_high_ohm|16|0.42/0.85/1.6|1|50 mA
rout_low_ohm|16|0.18/0.35/0.75|1|50 mA
source_current_A|16|/4/|1|peak, by design; limited near 5.2 A
sink_current_A|16|/8/|1|peak, by design; limited near 10.2 A
propagation_delay_on_ns|16|31/37/44|1|1.8 nF
propagation_delay_off_ns|16|31/37/44|1|1.8 nF
delay_matching_ns|16|//3|1|between the channels, turn-on, inputs joined
rise_time_ns|16|/6.5/|1|1.8 nF; 12 ns at most by design
fall_time_ns|17|/4.5/|1|1.8 nF; 8 ns at most by design
pulse_min_ns|17|/18/|1|shortest input pulse that passes
switching_load_nF|16|/1.8/|1|load of the switching times
switching_supply_V|14|/12/|1|VDDA and VDDB of the tables
dvdt_immunity_V_ns|4|150//|1|common-mode transient immunity named in the description; the ratings table prints 400 V/ns in the column for the minimum
tj_max_C|14|-40//150|1|operating range; use above 125 C may shorten the life|~""",
 parts={'2EDF7275KXUMA2':dict(printed='2EDF7275K',what='functional isolation, 4.2 V lockout, LGA-13 of 5 x 5 mm',pins='GNDI INA INB SLDON DISABLE NC VDDI GNDB OUTB VDDB GNDA OUTA VDDA',pkg=dict(L13,loc='p. 34 outline and land pattern of PG-TFLGA-13-4: rows 4.10 mm apart, pads 0.35 x 0.75 mm; the row of pins 8 to 13 has a gap in the middle'),rows=EDI4+FUNC.format(18,460,3.4)+RTH.format(134,55,73)+'\nsupply_V|14|4.5//20|1|VDDA, VDDB; the lockout sets the lower end|~\nquiescent_uA|14|/0.6/|1000|for each output side, output low'),
  '2EDF7275FXUMA2':dict(printed='2EDF7275F',what='functional isolation, 4.2 V lockout, narrow SO-16',pins=I16,pkg=dict(N16,loc=NFOOT),rows=EDI4+FUNC.format(19,510,'4.0')+RTH.format(51,25,36)+'\nsupply_V|14|4.5//20|1|VDDA, VDDB; the lockout sets the lower end|~\nquiescent_uA|14|/0.6/|1000|for each output side, output low'),
  '2EDF8275FXUMA1':dict(printed='2EDF8275F',what='functional isolation, 8 V lockout, narrow SO-16',pins=I16,pkg=dict(N16,loc=NFOOT),rows=EDI8+FUNC.format(19,510,'4.0')+RTH.format(51,25,36)+'\nsupply_V|14|//20|1|VDDA, VDDB; the lockout sets the lower end|~\nquiescent_uA|14|/0.6/|1000|for each output side, output low'),
  '2EDF9275FXUMA1':dict(printed='2EDF9275F',what='functional isolation, 13.7 V lockout for silicon carbide MOSFETs, narrow SO-16',pins=I16,pkg=dict(N16,loc=NFOOT),rows=EDI13+FUNC.format(19,510,'4.0')+RTH.format(51,25,36)+'\nsupply_V|14|//20|1|VDDA, VDDB; the lockout sets the lower end|~\nquiescent_uA|14|/0.7/|1000|for each output side at 15 V, output low'),
  '2EDS8265HXUMA2':dict(printed='2EDS8265H',what='reinforced isolation of 5.7 kV rms, 8 V lockout, wide SO-16',pins=I16,pkg=dict(W16,loc=WFOOT),rows=EDI8+REIN+RTH.format(59,32,33)+'\nsupply_V|14|//20|1|VDDA, VDDB; the lockout sets the lower end|~\nquiescent_uA|14|/0.6/|1000|for each output side, output low'),
  '2EDS9265HXUMA1':dict(printed='2EDS9265H',what='reinforced isolation of 5.7 kV rms, 13.7 V lockout for silicon carbide MOSFETs, wide SO-16',pins=I16,pkg=dict(W16,loc=WFOOT),rows=EDI13+REIN+RTH.format(59,32,33)+'\nsupply_V|14|//20|1|VDDA, VDDB; the lockout sets the lower end|~\nquiescent_uA|14|/0.7/|1000|for each output side at 15 V, output low')})
G2 = 'INA INB VDDI GNDI DISABLE DTC NC VDDI GNDB OUTB VDDB {}GNDA OUTA VDDA'
UV = {4:('4.5','/4.2/4.4','3.7/3.9/'),8:('8.5','/8.0/8.5','6.6/7.0/'),15:('15.6','/14.9/15.5','13.7/14.4/')}
def iso2(ab,th,op,sup,uvin,uv,logic,dt,out,dyn,iso,vmax,vdd,high,low,theta):
    lo,on,off = UV[vdd]
    return f"""input_supply_V|{op}|3//17|1|VDDI
input_abs_max_V|{ab}|-0.3//18|1|VDDI
input_quiescent_uA|{sup}|/1.67/2.12|1000|no switching
input_uvlo_rising_V|{uvin}|/2.85/2.95|1|VDDI
input_uvlo_falling_V|{uvin}|2.55/2.7/|1|VDDI
input_high_V|{logic}|/2.0/2.36|1|
input_low_V|{logic}|0.9/1.2/|1|
supply_V|{op}|{lo}//{vmax}|1|VDDA, VDDB
supply_abs_max_V|{ab}|-0.3//22|1|VDDA, VDDB|~
quiescent_uA|{sup}|/0.62/0.86|1000|for each output side, output low, 12 V
quiescent_on_uA|{sup}|/0.76/1.0|1000|for each output side, output high, 12 V
uvlo_rising_V|{uv}|{on}|1|VDDA, VDDB
uvlo_falling_V|{uv}|{off}|1|VDDA, VDDB
dead_time_10k_ns|{dt}|85/100/115|1|10 kohm from STP/DTC to the input ground
dead_time_100k_ns|{dt}|800/950/1100|1|100 kohm from STP/DTC to the input ground, by design
source_current_A|{out}|/5/|1|peak, 22 nF, by design
sink_current_A|{out}|/9/|1|peak, 22 nF, by design
rout_high_ohm|{out}|{high}|1|50 mA
rout_low_ohm|{out}|{low}|1|50 mA
propagation_delay_on_ns|{dyn}|33/38/47|1|
propagation_delay_off_ns|{dyn}|30/36/46|1|
rise_time_ns|{dyn+(vmax==20)}|/7.5/14|1|1.8 nF, by design
fall_time_ns|{dyn+(vmax==20)}|/6/11|1|1.8 nF, by design
delay_matching_ns|{dyn}|-4//4|1|between the channels, turn-on; -5.5 to 3 ns at turn-off
pulse_min_ns|{dyn+(vmax==20)}|10/17/25|1|shortest input pulse that passes
switching_load_nF|{dyn+(vmax==20)}|/1.8/|1|load of the rise and fall times
switching_supply_V|{sup}|/12/|1|VDDA and VDDB of the tables
dvdt_immunity_V_ns|1|150//|1|common-mode transient immunity of the feature list
tj_max_C|{op}|-40//150|1|operating range; use above 125 C may shorten the life|~
theta_ja_K_W|{th}|/{theta[0]}/|1|four-layer board of JESD 51-7, ambient 25 C
theta_jc_top_K_W|{th}|/{theta[1]}/|1|
theta_jb_K_W|{th}|/27/|1|
"""+iso
DTC = ['STP/DTC open or high: the outputs may overlap. Tied to the input ground: they may not. A resistor from 1 to 100 kohm sets the dead time, 10 ns for each kohm.','The sheet gives 38 ns of delay without a load; the edges are for 1.8 nF.']
ISOR = 'isolation_kV|18|5700//|0.001|rms, 60 s, UL 1577\nisolation_working_V|18|1767//|1|DC; 1767 V peak repetitive\nisolation_surge_kV|18|6875//|0.001|peak, tested at 1.6 times for reinforced isolation\ncreepage_mm|17|8//|1|clearance and creepage of the package, input to output'
ISOB = 'isolation_kV|16|3000//|0.001|rms, 60 s, UL 1577\nisolation_surge_kV|16|6000//|0.001|peak\ncreepage_mm|16|4//|1|clearance and creepage of the package, input to output'
RG2 = lambda v:iso2(10,11,12,12,13,14 if v==15 else 13,14,15,15,16,ISOR,21,v,'0.6/0.95/1.5','0.24/0.39/0.62',(69,46))
BG2 = lambda v:iso2(9,10,11,11,12,13 if v==15 else 12,13,13,14,14,ISOB,20,v,'0.7/1.08/1.8','0.30/0.51/0.85',(67,32))
F['infineon/2edr8259h'] = dict(maker=IF,family='Infineon EiceDRIVER 2EDR8259H, 2EDRx259X, isolated dual gate driver',revision='Rev. 1.7',calc=count(2,'p. 3 pin description'),summary='isolated dual 5 A source / 9 A sink gate driver with adjustable dead time and overlap protection, {what}, reinforced isolation of 5.7 kV rms, 8 mm creepage',notes=DTC,rows='',
 parts={'2EDR8259HXUMA1':dict(printed='2EDR8259H',what='8 V lockout',pins=G2.format('NC NC '),rows=RG2(8),pkg=dict(W16,loc='p. 31 outline and p. 32 land pattern of DSO16-300mil: rows 10 mm apart, pads 0.65 x 1.8 mm')),
  **{f'2EDR{v}259XXUMA1':dict(printed=f'2EDR{v}259X',what=f'{w} lockout, 14 leads on the 16-lead outline',pins=G2.format(''),rows=RG2(u),pkg=dict(W14,loc='p. 33 outline and land pattern of DSO14-300mil: rows 10 mm apart, pads 0.65 x 1.8 mm, two leads left out between the output sides')) for v,u,w in ((7,4,'4.2 V'),(9,15,'14.9 V'))}})
F['infineon/2edb8259f'] = dict(maker=IF,family='Infineon EiceDRIVER 2EDB8259F, 2EDBx259Y, isolated dual gate driver',revision='Rev. 1.4',calc=count(2,'p. 3 pin description'),summary='isolated dual 5 A source / 9 A sink gate driver with adjustable dead time and overlap protection, {what}, basic isolation of 3 kV rms, 4 mm creepage',notes=DTC,rows='',
 parts={'2EDB8259FXUMA1':dict(printed='2EDB8259F',what='8 V lockout',pins=G2.format('NC NC '),rows=BG2(8),pkg=dict(N16,loc='p. 27 outline and p. 28 land pattern of DSO16-150mil: rows 5.70 mm apart, pads 0.65 x 1.31 mm'))})
S6 = dict(name='SOT-23-6',body_mm=[2.9,1.6,1.45],lands_mm=rowgen.dual(6,2.4,.95,.8,.5),loc='p. 38 outline (height 1.25 +0.2 mm) and land pattern of PG-SOT23-6: rows 2.4 mm apart, pads 0.5 x 0.8 mm')
S8 = dict(name='SOIC-8',body_mm=[4.93,3.94,1.73],lands_mm=rowgen.dual(8,5.53,1.27,1.47,.65),loc='p. 33 outline and land pattern of PG-DSO-8: rows 5.53 mm apart, pads 0.65 x 1.47 mm')
def edn(low,theta):
    return ('uvlo_rising_V|18|/4.2/4.5|1|\nuvlo_falling_V|18|3.6/3.9/|1|\nsupply_V|18|4.5//20|1|the lockout sets the lower end|~' if low else 'uvlo_rising_V|18|/8.0/8.6|1|\nuvlo_falling_V|18|6.5/7.0/|1|\nsupply_V|18|//20|1|the lockout sets the lower end|~')+f"""
theta_ja_K_W|{theta[0]}|/{theta[1]}/|1|simulated on the four-layer board of JESD 51-7
theta_jc_top_K_W|{theta[0]+(theta[1]==163)}|/{theta[2]}/|1|
theta_jb_K_W|{theta[0]+(theta[1]==163)}|/{theta[3]}/|1|"""
F['infineon/2edn7534f'] = dict(maker=IF,family='Infineon EiceDRIVER 2EDN753x, 2EDN853x, dual low-side driver',revision='Rev.1.1',calc=count(2,'p. 6 pin configuration'),summary='dual 5 A non-inverting low-side gate driver, {what}, inputs that bear -12 V',
 notes=['Below the lockout the outputs are held low from 1.2 V of supply upwards.'],
 rows="""supply_abs_max_V|15|-0.3//22|1|VDD
quiescent_uA|18|0.3/0.5/0.7|1000|output low, 12 V
quiescent_on_uA|18|0.5/0.9/1.2|1000|output high, 12 V
input_high_V|19|1.9/2.1/2.3|1|
input_low_V|19|1.0/1.2/1.4|1|
rout_high_ohm|19|0.4/0.8/1.4|1|50 mA
rout_low_ohm|19|0.35/0.6/1.2|1|50 mA
source_current_A|19|/5.0/|1|peak, by design
sink_current_A|19|/5.0/|1|peak, by design
propagation_delay_on_ns|20|15/19/25|1|1.8 nF, 12 V
propagation_delay_off_ns|20|15/19/25|1|1.8 nF, 12 V
delay_matching_ns|20|//2|1|between the channels
rise_time_ns|20|/8.6/15|1|1.8 nF, 12 V
fall_time_ns|20|/6/13|1|1.8 nF, 12 V
pulse_min_ns|20|//15|1|shortest input pulse that passes
switching_load_nF|20|/1.8/|1|load of the switching times
switching_supply_V|20|/12/|1|VDD of the switching times
tj_max_C|18|-40//150|1|operating range; use above 125 C may shorten the life|~""",
 parts={'2EDN7534FXTMA1':dict(printed='2EDN7534F',what='4.2 V lockout, enable inputs, SO-8',pins='ENA INA GND INB OUTB VDD OUTA ENB',rows=edn(True,(16,111,66,59)),pkg=S8),
  '2EDN8534FXTMA1':dict(printed='2EDN8534F',what='8 V lockout, enable inputs, SO-8',pins='ENA INA GND INB OUTB VDD OUTA ENB',rows=edn(False,(16,111,66,59)),pkg=S8),
  '2EDN7534BXTSA1':dict(printed='2EDN7534B',what='4.2 V lockout, SOT-23-6',pins='OUTB GND OUTA INA INB VDD',rows=edn(True,(16,163,69,36)),pkg=S6)})


# --- three-phase drivers of International Rectifier, more of EG Micro, and two small low-side drivers -----------------------------------
IR36 = """boot_abs_max_V|2|-0.3//625|1|VB to COM
supply_abs_max_V|2|-0.3//25|1|VCC
hs_max_V|2|//600|1|VS, recommended operating conditions
dvdt_immunity_V_ns|2|//50|1|slew rate allowed on VS
theta_ja_K_W|2|//78|1|28-lead SOIC
tj_abs_max_C|2|//150|1|
rout_high_ohm|3|/0.9/1.4|50|drop from the supply at 20 mA over the current|~
rout_low_ohm|3|/0.4/0.6|50|drop at 20 mA over the current|~
input_low_V|3|//0.8|1|
boot_leakage_uA|4|//50|1|VB and VS at 600 V|~
boot_quiescent_uA|4|/70/120|1|for each phase, input at 0 V or 5 V
quiescent_uA|4|/1.6/2.3|1000|VCC, input at 0 V or 5 V
source_current_A|4|120/200/|0.001|short circuit, output at 0 V, pulse of 10 us at most|~
sink_current_A|4|250/350/|0.001|short circuit, output at 15 V, pulse of 10 us at most|~
fault_low_ohm|4|/50/100|1|FAULT output, on
propagation_delay_on_ns|5|300/425/550|1|
propagation_delay_off_ns|5|250/400/550|1|
rise_time_ns|5|/125/190|1|1 nF
fall_time_ns|5|/50/75|1|1 nF
cs_delay_ns|5|500/750/1000|1|ITRIP to the outputs going low
cs_blanking_ns|5|100/150/|1|ITRIP
dead_time_ns|5|220/290/360|1|internal, fixed
delay_matching_ns|5|/40/75|1|turn-on and turn-off
switching_load_nF|5|/1000/|0.001|load of the switching times
switching_supply_V|5|/15/|1|VCC and boot supplies of the tables"""
F['lcsc/C2980'] = dict(maker=IF,family='Infineon (International Rectifier) IR2136, IR21362, IR21363, IR21368, 600 V three-phase driver',revision='PD60166 revU',calc=count(6,'p. 9 and 10 lead definitions and assignments'),
 summary='200 mA source / 350 mA sink three-phase driver, 600 V, {what}, overcurrent trip with fault output and timed restart',gaps=dict(tj_max_C=JTA),rows=IR36,
 notes=['The inputs marked with * are active low.','All inputs are clamped on chip at 5.2 V.','Three bootstrap diodes are needed outside.','A trip or a low VCC turns all six outputs off; the delay to the restart is set by the resistor and capacitor on RCIN.'],
 parts={m+'STRPBF':dict(printed=m,what=what,pins=f"VCC HIN1{h} HIN2{h} HIN3{h} LIN1* LIN2* LIN3* FAULT* ITRIP EN RCIN VSS COM LO3 LO2 LO1 NC VS3 HO3 VB3 NC VS2 HO2 VB2 NC VS1 HO1 VB1",pkg=dict(name='SOIC-28W',body_mm=[17.9,7.5,2.65],loc='p. 34 outline of the 28-lead wide SOIC (01-6013, MS-013AE), middles of the printed limits, maximum height; no land pattern in the sheet'),
   notes=extra,rows=f"""supply_V|2|{lo}//20|1|VCC, recommended operating conditions|~
boot_supply_V|2|{lo}//20|1|VB to VS, recommended operating conditions
input_high_V|3|{ih}//|1||~
cs_threshold_V|3|{trip}|1|ITRIP rising
uvlo_rising_V|3|{on}|1|VCC
uvlo_falling_V|4|{off}|1|VCC
boot_uvlo_rising_V|3|{on}|1|VB to VS
boot_uvlo_falling_V|4|{off}|1|VB to VS""") for m,h,what,lo,ih,trip,on,off,extra in (
   ('IR2136','*','8.9 V lockout, all inputs active low, trip at 0.46 V','10','3.0','0.37/0.46/0.55','8.0/8.9/9.8','7.4/8.2/9.0',['The table of operating conditions names this part in two rows, from 10 V with the IR21368 and from 12 V with the IR21363; the first page and the lockout give 10 V.']),
   ('IR21362','','10.4 V lockout, high-side inputs active high, trip at 0.46 V','11.5','3.0','0.37/0.46/0.55','9.6/10.4/11.2','8.6/9.4/10.2',[]),
   ('IR21363','*','11.1 V lockout, all inputs active low, trip at 0.46 V','12','3.0','0.37/0.46/0.55','10.6/11.1/11.6','10.4/10.9/11.4',[]),
   ('IR21368','*','8.9 V lockout, all inputs active low with a lower threshold, trip at 4.3 V','10','2.5','3.85/4.30/4.75','8.0/8.9/9.8','7.4/8.2/9.0',[]))})
F['lcsc/C111908'] = dict(maker='EG Micro',family='EG Micro EG3112, 600 V half-bridge driver',revision='EG3112 芯片数据手册 V1.1',summary='2 A source / 2.5 A sink half-bridge driver, two inputs with interlock and dead time, 600 V, for an external bootstrap diode, no undervoltage lockout stated',
 calc=count(2,'p. 5 pin description'),gaps=dict(NOUV,**EGIN,**B20),rows=EG2A.format(HV=HV,q=5),notes=EG2N,parts={'EG3112':dict(pkg=EG8(12),pins='VCC HIN LIN GND LO VS HO VB')})
F['lcsc/C2929093'] = dict(maker='EG Micro',family='EG Micro EG2183D, 600 V half-bridge driver',revision='EG2183D MOS 驱动芯片数据手册 V1.0',summary='2 A source / 2.5 A sink half-bridge driver, high-side input and inverted low-side input with interlock and dead time, 600 V, 6.8 V lockout on both supplies, for an external bootstrap diode',
 calc=count(2,'p. 5 pin description'),gaps=dict(EGIN,**B20),notes=['The table prints 6.4 V both as the typical and as the greatest falling threshold of VCC; the pattern of the other rows (1 V each way) points to 7.4 V. Only the smallest and the typical value are recorded.'],
 rows=f"""supply_V|8|8/15/20|1|
supply_abs_max_V|7|-0.3//20|1|VCC
hs_max_V|7|//600|1|{HV}
uvlo_rising_V|8|5.8/6.8/7.8|1|VCC
uvlo_falling_V|8|5.4/6.4/|1|VCC
boot_uvlo_rising_V|8|5.5/6.5/7.5|1|boot to bridge
boot_uvlo_falling_V|8|5.2/6.2/7.2|1|boot to bridge
quiescent_uA|8|/300/600|1|VCC 15 V, inputs open
input_high_V|8|2.5//|1|
input_low_V|8|//1.0|1|
source_current_A|8|1.8/2/|1|output at 0 V, pulse up to 10 us
sink_current_A|9|2/2.5/|1|output at 12 V, pulse up to 10 us
propagation_delay_on_ns|8|/700/850|1|both sides
propagation_delay_off_ns|8|/280/430|1|both sides
rise_time_ns|8|/120/200|1|10 nF, 10 to 90 %
fall_time_ns|8|/80/100|1|10 nF, 90 to 10 %
dead_time_ns|8|300/400/500|1|internal, fixed, no load
switching_load_nF|8|/10/|1|load of the switching times (CL=10nF)|~
switching_supply_V|8|/15/|1|VCC of the switching times|~""",parts={'EG2183D':dict(pkg=EG8(12),pins='HIN LIN* GND LO VCC VS HO VB')})
F['lcsc/C480661'] = dict(F['lcsc/C190343'],family='EG Micro EG2134, 300 V three-phase half-bridge driver',revision='EG2134 芯片数据手册 V1.0',summary=THREE.format('1.2 A','1.4 A','three high-side and three low-side inputs, all active high, with interlock and dead time',300),
 calc=count(6,'p. 5 and 6 pin description'),rows='',notes=F['lcsc/C190343']['notes'][1:]+['The pin table calls the low-side inputs active low; its own lines below, the feature list and the truth table on p. 12 say active high.','The pin table lists LO1, LO2, LO3 for pins 9, 10, 11; the pin drawing has LO3, LO2, LO1 there and is recorded, as for the EG2133.'],
 parts={'EG2134':dict(pkg=dict(name='TSSOP-20',body_mm=[6.5,4.4,1.2],loc='p. 13 TSSOP20 outline, middles of the printed limits, maximum height'),pins='HIN1 HIN2 HIN3 LIN1 LIN2 LIN3 VCC GND LO3 LO2 LO1 VS3 HO3 VB3 VS2 HO2 VB2 VS1 HO1 VB1')})
def shift(rows):
    """The rows of the EG2133 on the pages of the EG2134, one further on each."""
    out = []
    for l in rows.splitlines():
        c = l.split('|')
        if c[0]!='quiescent_open_uA':
            c[1] = str(int(c[1])+1)
            out.append('|'.join(c))
    return '\n'.join(out)
F['lcsc/C480661']['rows'] = shift(F['lcsc/C190343']['rows'])+'\nquiescent_open_uA|9|/1/5|1|VCC 12 V, inputs open'
F['ti/lmg1020'] = dict(maker='Texas Instruments',family='Texas Instruments LMG1020, single low-side driver for GaN transistors',summary='single 7 A source / 5 A sink low-side driver with split outputs for enhancement-mode GaN transistors, 5 V supply, pulses down to 1 ns, inverting and non-inverting input, 0.8 x 1.2 mm chip package',
 calc=dict(count(1,'p. 3 pin functions'),uvlo_falling_V=(dict(typ=4.105),'rising threshold of 4.19 V typ less the hysteresis of 85 mV typ','p. 5 electrical characteristics')),
 notes=['The supply may not pass 5.4 V in use and 5.75 V at all, as fits a GaN gate.'],
 rows="""supply_V|4|4.75/5/5.4|1|recommended operating conditions
supply_abs_max_V|4|//5.75|1|VDD
quiescent_uA|5|/75/|1|both inputs at 0 V
uvlo_rising_V|5|4.06/4.19/4.33|1|
uvlo_hysteresis_V|5|/85/|0.001|
input_threshold_rising_V|5|1.7//2.6|1|
input_threshold_falling_V|5|1.1//1.8|1|
rout_high_ohm|5|/50/|0.01|drop from the supply at 100 mA over the current
rout_low_ohm|5|/36/|0.01|drop at 100 mA over the current
source_current_A|5|/7/|1|output at 0 V, by design
sink_current_A|5|/5/|1|output at 5 V, by design|~
propagation_delay_on_ns|6|1.5/2.5/4.1|1|100 pF
propagation_delay_off_ns|6|1.8/2.6/4.3|1|100 pF
rise_time_ns|6|/375/|0.001|100 pF, no resistor, 20 to 80 %
fall_time_ns|6|/350/|0.001|100 pF, no resistor, 80 to 20 %, by design
pulse_min_ns|6|/1/|1|100 pF, no resistor, by design|~
switching_load_nF|6|/100/|0.001|load of the switching times
switching_supply_V|6|/5/|1|VDD of the table|~
tj_max_C|4|-40//125|1|recommended operating conditions
theta_ja_K_W|4|/133.6/|1|
theta_jc_top_K_W|4|/1.7/|1|
theta_jb_K_W|4|/38.1/|1|""",
 parts={'LMG1020YFFR':dict(printed='LMG1020',pins='A1=VDD A2=OUTH B1=GND B2=OUTL C1=IN+ C2=IN-',pkg=dict(name='DSBGA-6 (YFF0006)',body_mm=[1.255,.855,.625],loc='p. 22 YFF0006 outline, middles of the printed limits, maximum height; p. 23 land pattern, pads 0.23 mm wide',
  lands_mm=[[r+str(c),(c-1.5)*.4,round(('ABC'.index(r)-1)*.4,4),.23,.23] for r in 'ABC' for c in (1,2)]))})
F['onsemi/fan3111c-d'] = dict(maker='onsemi',family='onsemi (Fairchild) FAN3111C, FAN3111E, single low-side driver',revision='Rev. 4',summary='single 1.4 A low-side gate driver, 4.5 to 18 V, {what}, SOT-23-5, no undervoltage lockout',gaps=dict(NOUV,**TJ150),
 calc=count(1,'p. 2 pin definitions'),notes=['At half the supply the driver gives 0.9 A and takes 1.1 A.'],
 rows="""supply_V|4|4.5//18.0|1|recommended operating conditions
supply_abs_max_V|4|-0.3//20.0|1|VDD
quiescent_uA|4|/5/10|1|inputs open
source_current_A|5|/1.4/|1|peak, 47 nF, not tested in production
sink_current_A|5|/1.4/|1|peak, 47 nF, not tested in production
rise_time_ns|5|/9/18|1|470 pF, 10 to 90 %
fall_time_ns|5|/8/17|1|470 pF, 90 to 10 %
propagation_delay_on_ns|5|/15/30|1|input edge of 1 V/ns
propagation_delay_off_ns|5|/15/30|1|input edge of 1 V/ns
switching_load_nF|5|/470/|0.001|load of the rise and fall times
switching_supply_V|5|/12/|1|VDD of the table
tj_abs_max_C|4|//150|1|
theta_ja_K_W|2|/161/|1|four-layer board of JESD 51-7
theta_jc_top_K_W|2|/102/|1|to the top of the package held at one temperature""",
 parts={f'FAN3111{v}SX':dict(what=what,pins=f'VDD GND IN+ {pin} OUT',notes=[note],gaps=dict(rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD),pkg=dict(name='SOT-23-5',body_mm=[2.9,1.6,1.45],lands_mm=[['5' if l[0]=='6' else l[0],*l[1:]] for l in rowgen.dual(6,2.6,.95,1.1,.6) if l[0]!='5'],loc='p. 17 case 527AH outline and land pattern: rows 2.6 mm apart, pads 0.6 x 1.1 mm'),rows=extra)
  for v,pin,what,note,extra in (('C','IN-','inverting and non-inverting input with thresholds that follow the supply','Input thresholds are shares of VDD: low from 30 % (38 % typ), high up to 70 % (55 % typ).',''),
   ('E','XREF','input thresholds that follow a reference pin of 2 to 5 V','Input thresholds are shares of XREF: low from 25 % (30 % typ), high up to 60 % (50 % typ).','logic_supply_V|4|2.0//5.0|1|XREF, recommended operating conditions'))})


F['infineon/irs2003'] = dict(maker='Infineon Technologies',family=IRFAM.format('IRS2003',200),revision='Data Sheet No. PD60269',summary=TWO.format('290 mA','600 mA','two inputs with the low side inverted, interlock and a fixed dead time',200),
 rows=ir(2,2,3,3,drop=(2,2),hs='-5//200',dt=True,boot=False),calc=HOLO,gaps=dict(VCCONLY,tj_max_C=JTA),notes=['The sheet marks the part as not recommended for new designs and names the IRS2007STRPBF instead.'],
 parts={'IRS2003STRPbF':dict(printed='IRS2003STRPbF',pins='VCC HIN LIN* COM LO VS HO VB',pkg=dict(IRSO8,loc='p. 12 case outline and footprint, 0.72 x 1.78 mm lands over 6.46 mm'))})

F['lcsc/C538240'] = dict(maker='Infineon Technologies',family=IRFAM.format('IRS2007',200),revision='April 23, 2020',summary=TWO.format('290 mA','600 mA','two inputs with the low side inverted, lockout on both supplies, interlock and a fixed dead time',200),
 rows=ir(3,3,4,4,drop=(2,2),hs='-8//200',off='0 or 200',dt=True,own=dict(UV2,uvlo_rising_V='8.0/8.9/9.8',boot_uvlo_rising_V='8.0/8.9/9.8',delay_matching_ns='//50',source_current_A='200/290/',sink_current_A='420/600/')).replace(', includes the dead time','').replace('inputs at 0 V or high','inputs in the off state'),calc=HOLO,gaps=dict(tj_max_C=JTA),
 parts={'IRS2007STRPBF':dict(printed='IRS2007STRPBF',pins='VCC HIN LIN* COM LO VS HO VB',pkg=dict(IRSO8,loc='p. 14 case outline and footprint, 0.72 x 1.78 mm lands over 6.46 mm'))})
F['lcsc/C17190273'] = dict(maker='Analog Devices',family='Analog Devices ADuM4135, isolated single gate driver with desaturation detection',revision='Rev. E',summary='isolated single gate driver, 4.6 A at 2 ohm, with separate turn-on and turn-off pins, desaturation detection, soft shutdown, Miller clamp, fault and ready outputs and negative supply, 11.7 V lockout, 5 kV rms',
 calc=count(1,'p. 8 pin function descriptions'),gaps=dict(TJ150,input_high_V='Given as 0.7 x VDD1 up to 5 V and 3.5 V above.',input_low_V='Given as 0.29 x VDD1 up to 5 V and 1.5 V above.'),
 notes=['VSS2 may lie down to 15 V under GND2, with 30 V at most between VDD2 and VSS2.','The input thresholds follow the input supply: 0.7 x VDD1 at least for high and 0.29 x VDD1 at most for low up to 5 V, 3.5 V and 1.5 V above.','The first page and the table give 13 A and 14 A into a short without a gate resistor, typical and without a pulse length.'],
 rows="""supply_V|3|12.25//30|1|VDD2 to GND2; VDD2 to VSS2 30 V at most
supply_abs_max_V|7|-0.3//35|1|VDD2 to GND2 and to VSS2
input_supply_V|3|2.5//6|1|VDD1
input_abs_max_V|7|-0.3//6.5|1|VDD1
uvlo_rising_V|3|/11.67/12.25|1|VDD2
uvlo_falling_V|3|10.4/11.27/|1|VDD2
input_uvlo_rising_V|3|/2.439/2.5|1|VDD1
input_uvlo_falling_V|3|2.3/2.342/|1|VDD1
quiescent_uA|3|/3.62/4.95|1000|VDD2, ready high
input_quiescent_uA|3|/1.95/3.0|1000|VDD1, output low
source_current_A|4|/13/|1|VDD2 15 V, no gate resistor
sink_current_A|4|/14/|1|VDD2 15 V, no gate resistor
rout_high_ohm|3|/471/975|0.001|250 mA
rout_low_ohm|3|/315/625|0.001|250 mA
clamp_threshold_V|3|1.75/2/2.25|1|Miller clamp, relative to VSS2
desat_threshold_V|3|8.73/9.2/9.61|1|DESAT pin
desat_current_uA|3|440/537/600|1|DESAT pin
desat_blanking_ns|4|213/370/529|1|masking after turn-on
propagation_delay_on_ns|4|40/55/70|1|2 nF, VDD2 15 V, gate resistors 3.9 ohm
propagation_delay_off_ns|4|40/55/70|1|2 nF, VDD2 15 V, gate resistors 3.9 ohm
rise_time_ns|4|11/16/22.9|1|2 nF, VDD2 15 V, gate resistors 3.9 ohm, 10 to 90 %
fall_time_ns|4|11/16/22.9|1|2 nF, VDD2 15 V, gate resistors 3.9 ohm, 90 to 10 %
pulse_min_ns|4|50//|1|shortest input pulse with the times given
switching_load_nF|4|/2/|1|load of the switching times
switching_supply_V|4|/15/|1|VDD2 of the switching times
dvdt_immunity_V_ns|4|100//|1|common-mode transient immunity, static and dynamic, at 1500 V
isolation_kV|5|5000//|0.001|rms, 60 s, UL 1577
theta_ja_K_W|4|/75.4/|1|4-layer board
tj_abs_max_C|6|//150|1|safety limit of the junction temperature""",
 parts={'ADUM4135WBRWZ-RL':dict(printed='ADUM4135WBRWZ-RL',pins='VSS1 VI+ VI- READY FAULT* RESET* VDD1 VSS1 VSS2 DESAT GND2 VOUT_OFF VDD2 VOUT_ON GATE_SENSE VSS2',pkg=dict(name='SOIC-16W',body_mm=[10.3,7.5,2.65],loc='p. 17 outline RW-16, length and width in the middle of the limits, height maximum; no land pattern in the sheet')),
  'ADUM4135BRWZ-RL':dict(printed='ADUM4135BRWZ-RL',pins='VSS1 VI+ VI- READY FAULT* RESET* VDD1 VSS1 VSS2 DESAT GND2 VOUT_OFF VDD2 VOUT_ON GATE_SENSE VSS2',pkg=dict(name='SOIC-16W',body_mm=[10.3,7.5,2.65],loc='p. 17 outline RW-16, length and width in the middle of the limits, height maximum; no land pattern in the sheet'))})

# --- TI drivers that boards name and the library lacked -------------------------------------------------------------------------------
TX = 'Texas Instruments'
F['ti/drv8300'] = dict(maker=TX,family='Texas Instruments DRV8300, 100 V three-phase driver',revision='SLVSFG5D',summary='750 mA source / 1.5 A sink three-phase half-bridge driver, 100 V, 4.6 V lockout, {what}',calc=count(6,'p. 4 and 5 pin functions'),
 notes=['The phase pins may swing down to -22 V for 2 us.'],
 rows="""supply_V|6|5//20|1|GVDD, recommended operating conditions
supply_abs_max_V|6|-0.3//21.5|1|GVDD
boot_supply_V|6|5//20|1|BSTx to SHx, recommended operating conditions
boot_abs_max_V|6|-0.3//125|1|BSTx to ground; BSTx to SHx 21.5 V at most
hs_max_V|6|-2//85|1|SHx, recommended operating conditions
hs_abs_max_V|6|-22//110|1|SHx
uvlo_rising_V|8|4.45/4.6/4.7|1|GVDD
uvlo_falling_V|8|4.2/4.35/4.4|1|GVDD
boot_uvlo_rising_V|9|3.6/4.2/4.8|1|BSTx to SHx
boot_uvlo_falling_V|9|3.5/4/4.5|1|BSTx to SHx
quiescent_uA|7|400/800/1400|1|GVDD, all inputs at 0 V
boot_quiescent_uA|7|30/85/150|1|BSTx, high side on
boot_leakage_uA|7|2/4/7|1|BSTx and SHx at 85 V, GVDD at 0 V
input_high_V|7|2.0//|1|
input_low_V|7|//0.8|1|
rout_high_ohm|8|0.3/0.6/1.2|10|drop at 100 mA over the current, GVDD 12 V
rout_low_ohm|8|0/0.15/0.35|10|drop at 100 mA over the current, GVDD 12 V
source_current_A|8|400/750/1200|0.001|peak, 12 V across the upper transistor
sink_current_A|8|850/1500/2100|0.001|peak
propagation_delay_on_ns|8|70/125/180|1|no load, supply above 8 V
propagation_delay_off_ns|8|70/125/180|1|no load, supply above 8 V
delay_matching_ns|8|-30/4/30|1|between the high and the low side of a phase; printed as +/-4 typ|~
rise_time_ns|8|10/24/50|1|1 nF, 10 to 90 %
fall_time_ns|8|5/12/30|1|1 nF, 90 to 10 %
pulse_min_ns|8|40/70/150|1|shortest input pulse that changes the output
switching_load_nF|8|/1000/|0.001|load of the rise and fall times
switching_supply_V|8|8//|1|least supply of the switching times, greater 20 V
tj_max_C|7|-40//150|1|operating junction temperature""",
 parts={**{m:dict(printed=m,what=w+', dead time set by a resistor, polarity of the low-side inputs chosen by a pin',pkg=dict(name='VQFN-24 (RGE0024B)',body_mm=[4,4,1],lands_mm=rowgen.quad(24,3.8,.5,.6,.25,2.45),loc='p. 32 outline, p. 33 RGE0024B land pattern'),pins='INLA INLB INLC GVDD MODE GND NC NC GLC GLB GLA SHC GHC BSTC SHB GHB BSTB SHA GHA BSTA DT INHA INHB INHC EP',rows=r+"""
dead_time_ns|8|150/215/280|1|DT open; 2 us with 400 kohm to ground
theta_ja_K_W|7|/49.3/|1|RGE, JEDEC board
theta_jc_bot_K_W|7|/11.5/|1|RGE""") for m,w,r in (('DRV8300DRGER','bootstrap diodes on chip','dvdt_immunity_V_ns|6|//2|1|slew rate allowed on SHx, recommended operating conditions'),('DRV8300NRGER','for external bootstrap diodes','dvdt_immunity_V_ns|6|//50|1|slew rate allowed on SHx, recommended operating conditions'))},
  **{m:dict(printed=m,what=w+', fixed dead time',pkg=dict(name='TSSOP-20 (PW0020A)',body_mm=[6.5,4.4,1.2],lands_mm=rowgen.dual(20,5.8,.65,1.5,.45),loc='p. 28 outline, p. 29 PW0020A land pattern'),pins='INHA INHB INHC INLA INLB INLC GVDD GND GLC GLB GLA SHC GHC BSTC SHB GHB BSTB SHA GHA BSTA',rows=r+"""
theta_ja_K_W|7|/97.4/|1|PW, JEDEC board""",gaps=dict(dead_time_ns='The table gives the dead time by the DT pin, which this package lacks; the first page says a fixed 200 ns.')) for m,w,r in (('DRV8300DPWR','bootstrap diodes on chip','dvdt_immunity_V_ns|6|//2|1|slew rate allowed on SHx, recommended operating conditions'),('DRV8300NPWR','for external bootstrap diodes','dvdt_immunity_V_ns|6|//50|1|slew rate allowed on SHx, recommended operating conditions'))}})
F['ti/ucc27735'] = dict(maker=TX,family='Texas Instruments UCC27734, UCC27735, 700 V half-bridge driver',revision='SLUSEX2A',summary='3.5 A source / 4 A sink half-bridge driver, two inputs with interlock, 600 V, 9 V lockout{what}',calc=count(2,'p. 4 pin functions'),
 gaps=dict(dead_time_ns=RINT),
 rows="""boot_supply_V|5|10//21|1|HB to HS, recommended operating conditions
supply_V|5|10//21|1|VDD, recommended operating conditions
supply_abs_max_V|5|-0.3//23|1|VDD
hs_max_V|5|//600|1|HS, recommended operating conditions; 650 V for less than 100 ns
hs_abs_max_V|5|-18//700|1|HS, HB to HS 15 V
dvdt_immunity_V_ns|5|-200//200|1|slew rate allowed on HS
uvlo_rising_V|6|8.3/9.0/9.7|1|VDD
uvlo_falling_V|6|7.8/8.5/9.2|1|VDD
boot_uvlo_rising_V|6|7.6/8.3/9.0|1|HB to HS
boot_uvlo_falling_V|6|7.1/7.8/8.5|1|HB to HS
quiescent_uA|6|/150/300|1|VDD, inputs at 0 or 5 V
boot_quiescent_uA|6|/85/180|1|HB to HS, input at 0 or 5 V
boot_leakage_uA|6|/0.1/25|1|HB and HS at 700 V
input_high_V|6|1.7/2.1/2.5|1|
input_low_V|6|0.7/1.0/1.3|1|
rout_high_ohm|7|/12.6/25|1|20 mA
rout_low_ohm|7|/1/2|1|20 mA
source_current_A|7|/3.5/|1|peak, pulse below 10 us, by design
sink_current_A|7|/4/|1|peak, pulse below 10 us, by design
propagation_delay_on_ns|7|/32/49|1|no load
propagation_delay_off_ns|7|/32/49|1|no load
delay_matching_ns|7|//6|1|turn-off of one side against turn-on of the other
rise_time_ns|8|/7/|1|1 nF, 10 to 90 %
fall_time_ns|8|/6/|1|1 nF, 90 to 10 %
pulse_min_ns|8|/11/20|1|on pulse
switching_load_nF|8|/1000/|0.001|load of the rise and fall times
switching_supply_V|8|/15/|1|supply of the tables
tj_max_C|6|-40//150|1|operating junction temperature""",
 parts={'UCC27734DR':dict(printed='UCC27734DR',what='',pkg='D8',pins='HI LI COM LO VDD HS HO HB',rows='theta_ja_K_W|6|/112.2/|1|D, JEDEC board\ntheta_jc_top_K_W|6|/52.1/|1|D\ntheta_jb_K_W|6|/60.8/|1|D'),
  'UCC27735DR':dict(printed='UCC27735DR',what=', enable pin and separate logic ground',pkg='D14',pins='HI LI VSS EN/NC COM LO VDD NC NC NC HS HO HB NC',rows='theta_ja_K_W|6|/80.6/|1|D, JEDEC board\ntheta_jc_top_K_W|6|/41.4/|1|D\ntheta_jb_K_W|6|/40.1/|1|D')})
F['ti/ucc44273'] = dict(maker=TX,family='Texas Instruments UCC44273, single low-side driver',revision='SLUSFA6',summary='4 A single low-side driver, non-inverting, 4.2 V lockout',calc=count(1,'p. 3 pin functions'),
 gaps=dict(quiescent_uA='The table gives only the current below the lockout, startup_uA; the operating current is a figure.'),notes=['The output resistance at high is that of the P-channel transistor alone, measured at DC; an N-channel transistor helps during the edge.','Pins 3 and 4 are one output.'],
 rows="""supply_V|4|4.5/12/18|1|recommended operating conditions
supply_abs_max_V|4|-0.3//20|1|
uvlo_rising_V|5|3.70/4.20/4.65|1|-40 to 140 C
uvlo_falling_V|5|3.45/3.9/4.35|1|
startup_uA|5|40/100/160|1|VDD 3.4 V, input at VDD
input_high_V|5|/2.2/2.4|1|
input_low_V|5|1.0/1.2/|1|
source_current_A|5|/4/|1|peak, 0.22 uF; printed as +/-4|~
sink_current_A|5|/4/|1|peak, 0.22 uF; printed as +/-4|~
rout_high_ohm|5|/5.0/7.5|1|VDD 12 V, 10 mA
rout_low_ohm|5|/0.5/1.0|1|VDD 12 V, 10 mA
propagation_delay_on_ns|6|4/13/23|1|1.8 nF, VDD 12 V
propagation_delay_off_ns|6|4/13/23|1|1.8 nF, VDD 12 V
rise_time_ns|6|/8/12|1|1.8 nF, VDD 12 V, 10 to 90 %
fall_time_ns|6|/7/11|1|1.8 nF, VDD 12 V, 90 to 10 %
switching_load_nF|6|/1.8/|1|load of the switching times
switching_supply_V|6|/12/|1|supply of the switching times|~
tj_max_C|4|-40//140|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum
theta_ja_K_W|4|/197.9/|1|DBV, JEDEC board
theta_jc_top_K_W|4|/132.6/|1|DBV
theta_jb_K_W|4|/92.6/|1|DBV""",parts={'UCC44273DBVR':dict(printed='UCC44273DBVR',pkg='DBV5',pins='IN GND OUT OUT VDD')})
F['ti/ucc37324'] = dict(maker=TX,family='Texas Instruments UCC27324, UCC37324, dual low-side driver',revision='SLUS492K',summary='4 A dual low-side driver, non-inverting, without a lockout{what}',calc=count(2,'p. 4 pin functions'),
 gaps=dict(uvlo_rising_V='The sheet gives no undervoltage lockout.',uvlo_falling_V='The sheet gives no undervoltage lockout.',delay_matching_ns='Not in the tables.',switching_supply_V='The switching times are given for the whole range of the supply.'),
 notes=['The output resistance at high is that of the P-channel transistor alone, measured at DC; an N-channel transistor helps during the edge.','The inputs must not be left open.'],
 rows="""supply_V|5|4.5//15|1|recommended operating conditions
supply_abs_max_V|5|-0.3//16|1|
quiescent_uA|6|/300/450|1|one input high; 2 typ and 50 max with both low
input_high_V|6|1.6/2.2/2.5|1|
input_low_V|6|0.8/1.2/1.5|1|
source_current_A|6|/4/|1|peak, VDD 14 V, not tested
sink_current_A|6|/4/|1|peak, VDD 14 V, not tested
rout_high_ohm|6|/0.6/1.5|1|10 mA
rout_low_ohm|6|/0.4/1|1|10 mA
propagation_delay_on_ns|6|/25/40|1|1.8 nF
propagation_delay_off_ns|6|/35/35|1|1.8 nF; the sheet prints 35 ns both as typical and as maximum
rise_time_ns|6|/20/40|1|1.8 nF
fall_time_ns|6|/15/40|1|1.8 nF
switching_load_nF|6|/1.8/|1|load of the switching times
tj_abs_max_C|5|-55//150|1|absolute maximum
theta_ja_K_W|5|/107.3/|1|D, JEDEC board
theta_jc_top_K_W|5|/52.2/|1|D
theta_jb_K_W|5|/47.3/|1|D""",
 parts={'UCC27324DR':dict(printed='UCC27324DR',what='',pkg='D8',pins='NC INA GND INB OUTB VDD OUTA NC',rows='tj_max_C|5|-40//125|1|operating junction temperature'),'UCC37324DR':dict(printed='UCC37324DR',what=', 0 to 70 C',pkg='D8',pins='NC INA GND INB OUTB VDD OUTA NC',rows='tj_max_C|5|0//70|1|operating junction temperature')})

# --- ROHM, isolated singles with short-circuit protection and a negative supply ---------------------------------------------------------
PD20 = dict(theta_ja_K_W=(dict(typ=105.3),'from the derating of 9.5 mW/K on a glass-epoxy board of 70 x 70 x 1.6 mm','p. 11 absolute maximum ratings'))
PROT = """input_supply_V|11|4.5//5.5|1|VCC1, recommended operating ratings
input_abs_max_V|11|-0.3//7.0|1|VCC1
supply_abs_max_V|11|-0.3//30.0|1|VCC2 to GND2; 36 V at most between VCC2 and VEE2
rout_high_ohm|12|0.7/1.8/4.0|1|40 mA
rout_low_ohm|12|0.4/0.9/2.0|1|40 mA
source_current_A|12|3.0/4.5/|1|VCC2 18 V, by design
sink_current_A|12|3.0/4.5/|1|VCC2 18 V, by design; one row of the table for both directions
clamp_threshold_V|12|1.8/2/2.2|1|OUT2 turns the external clamp transistor on, relative to VEE2
dvdt_immunity_V_ns|12|100//|1|common-mode transient immunity, by design
switching_load_nF|12|/10/|1|load of the rise and fall times
isolation_kV|11|2500//|0.001|rms, 60 s, UL 1577
tj_abs_max_C|11|//150|1|"""
PNOTE = ['Short circuits are sensed through SCPIN with a threshold of 0.7 V, either at a sense emitter or, through a divider, as desaturation; the output then turns off softly through PROOUT.','OUT2 drives the gate of an external clamp transistor from VREG (10 V over VEE2).','VEE2 may lie down to 12 V under GND2, with 32 V at most between VCC2 and VEE2.']
B20W = lambda p:dict(name='SSOP-20W',body_mm=[6.5,6.1,2.01],loc=f'p. 1 greatest height and p. {p} outline of SSOP-B20W, pitch 0.65 mm; no land pattern in the sheet')
PGAP = dict(TJ150_ROHM,switching_supply_V='The switching times are given for the whole range of the output supply.')
F['rohm/bm6101fv-c-e'] = dict(maker=RO,family='ROHM BM6101FV-C, isolated single gate driver with short-circuit protection',revision='25.Dec.2015 Rev.003',summary='isolated single 4.5 A gate driver with short-circuit and overtemperature sensing, soft turn-off, clamp drive, fault output and negative supply, 12.5 V lockout, 2.5 kV rms',
 calc=dict(count(1,'p. 2 pin description'),**PD20,input_high_V=(dict(min=3.5),'0.7 x VCC1 at VCC1 5 V','p. 12 electrical characteristics'),input_low_V=(dict(max=1.5),'0.3 x VCC1 at VCC1 5 V','p. 12 electrical characteristics')),gaps=PGAP,notes=PNOTE+['INB chooses whether the output follows INA or is its inverse.'],
 rows=PROT+"""
supply_V|11|14//24|1|VCC2 to GND2, recommended operating ratings
quiescent_uA|12|2.1/3.5/4.9|1000|VCC2 18 V, output low
quiescent_on_uA|12|1.4/2.4/3.4|1000|VCC2 18 V, output high
input_quiescent_uA|12|0.20/0.45/0.70|1000|VCC1, output low
propagation_delay_on_ns|12|180/265/350|1|
propagation_delay_off_ns|12|180/265/350|1|
rise_time_ns|12|/50/100|1|10 nF, 10 to 90 %
fall_time_ns|12|/50/100|1|10 nF, 90 to 10 %
pulse_min_ns|12|80/130/180|1|input mask time: shorter pulses are dropped
input_uvlo_rising_V|12|4.05/4.25/4.45|1|VCC1
input_uvlo_falling_V|12|3.95/4.15/4.35|1|VCC1
uvlo_rising_V|12|11.5/12.5/13.5|1|VCC2
uvlo_falling_V|12|10.5/11.5/12.5|1|VCC2
cs_threshold_V|12|0.665/0.700/0.735|1|SCPIN to GND2
cs_blanking_ns|12|0.55/0.8/1.05|1000|SCPIN""",
 parts={'BM6101FV-CE2':dict(printed='BM6101FV-C',pins='VTSIN VEE2 GND2 SCPIN OUT2 VREG VCC2 OUT1 VEE2 PROOUT GND1 NC INB FLTRLS VCC1 FLT INA ENA TEST GND1',pkg=B20W(30))})
F['rohm/bm6104fv-c-e'] = dict(maker=RO,family='ROHM BM6104FV-C, isolated single gate driver with short-circuit protection',revision='25.Dec.2015 Rev.004',summary='isolated single 4.5 A gate driver with separate turn-on and turn-off pins, short-circuit sensing, soft turn-off, clamp drive, fault output, output state feedback and negative supply, 9.55 V lockout, 2.5 kV rms',
 calc=dict(count(1,'p. 2 pin descriptions'),**PD20),gaps=PGAP,notes=PNOTE+['INA is the non-inverting and INB the inverting input; the delays are those of INA, by INB they are 10 ns longer at turn-on and shorter at turn-off.'],
 rows=PROT+"""
supply_V|11|10//24|1|VCC2 to GND2, recommended operating ratings
quiescent_uA|12|1.6/2.2/2.8|1000|VCC2 18 V, output low
quiescent_on_uA|12|1.3/1.9/2.5|1000|VCC2 18 V, output high
input_quiescent_uA|12|0.38/0.51/0.64|1000|VCC1, output low
input_high_V|12|2.0//|1|
input_low_V|12|//0.8|1|
propagation_delay_on_ns|12|90/115/150|1|INA
propagation_delay_off_ns|12|90/115/150|1|INA
rise_time_ns|12|/50/|1|10 nF, 10 to 90 %
fall_time_ns|12|/50/|1|10 nF, 90 to 10 %
pulse_min_ns|12|//90|1|input mask time: shorter pulses may be dropped
input_uvlo_rising_V|13|3.35/3.50/3.65|1|VCC1
input_uvlo_falling_V|13|3.25/3.40/3.55|1|VCC1
uvlo_rising_V|13|8.95/9.55/10.15|1|VCC2
uvlo_falling_V|13|8.45/9.05/9.65|1|VCC2
cs_threshold_V|13|0.665/0.700/0.735|1|SCPIN to GND2
cs_blanking_ns|13|0.55/0.8/1.05|1000|SCPIN""",
 parts={'BM6104FV-CE2':dict(printed='BM6104FV-C',pins='SCPIN VEE2 GND2 OUT2 VREG VCC2 OUT1H OUT1L VEE2 PROOUT GND1 OSFB INB FLTRLS VCC1 FLT INA ENA TEST GND1',pkg=B20W(34))})


for f in F.values():
    f['rows'] = edges(f['rows'])
    for q in {id(q):q for q in f['parts'].values()}.values():
        q['rows'] = edges(q.get('rows',''))


def rated(rows):
    """An isolation rating stands in typ whatever the maker prints, as in the drivers of partgen_driver.py."""
    return re.sub(r'(?m)^(isolation_(?:kV|surge_kV|working_V)\|[^|\n]*\|)/*([\d.]+|\{\w+\})/*\|',r'\1/\2/|',rows)


for f in F.values():
    f['rows'] = rated(f['rows']).replace('/{iso}/','{iso}')
    for q in {id(q):q for q in f['parts'].values()}.values():
        q['rows'] = rated(q['rows'])
        if 'iso' in q:
            q['iso'] = '/'+q['iso'].strip('/')+'/'


if __name__=='__main__':
    sys.exit(rowgen.main('gate_driver',F,__doc__))
