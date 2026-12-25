# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of gate drivers (class gate_driver): low side, half bridge with a bootstrap supply, isolated.

    partgen_driver.py CACHE MPN... | all [--show]          rowgen.py describes the entries

rise_time_ns, fall_time_ns and, unless their condition says otherwise, the delays hold at switching_load_nF and switching_supply_V; the
condition of rise and fall names the span of the edge ("10 to 90 %"). rout_* are output voltage over current near the rail, so a
pull-up with a parallel N-channel transistor is stronger in the middle of the edge than rout_high_ohm says.
"""
import re
import sys

import rowgen

F = {}
NODEAD = 'The two inputs are independent: no dead time and no interlock in the driver.'
PMOS = 'rout_high_ohm is the P-channel transistor of the pull-up alone; an N-channel transistor beside it helps during the edge, which the peak current and the rise time show.'
HYBRID = 'The output is a MOS pair in parallel with a bipolar pair: rout_high_ohm and rout_low_ohm hold near the rails, the bipolar pair gives the peak current.'
START = 'The table gives only the current below the lockout, startup_uA; the operating current is a figure.'


def less(on,hys,page,name='VDD'):
    """A falling threshold from the rising one and the hysteresis."""
    return {'uvlo_falling_V' if name=='VDD' else 'boot_uvlo_falling_V':(dict(typ=rowgen.sig(on-hys,4)),f'{name} rising threshold less the hysteresis, typical values',f'p. {page} electrical characteristics')}


# --- low side, Texas Instruments
def ucc2751(startup,uvlo_page,fall_low,delay_low,theta,theta_page,ec,sw,vin,abs_page,roc):
    return f'''supply_V|{roc}|4.5/12/18|1|recommended operating conditions
supply_abs_max_V|{abs_page}|-0.3//20|1|VDD
input_abs_max_V|{abs_page}|{vin}//20|1|IN+, IN-; not limited by VDD
uvlo_rising_V|{ec}|3.70/4.20/4.65|1|-40 to 140 C
uvlo_falling_V|{ec}|3.45/3.9/4.35|1|minimum operating voltage after start
startup_uA|{ec}|25/75/145|1|VDD 3.4 V, IN+ and IN- at the same level
input_high_V|{ec}|/2.2/2.4|1|
input_low_V|{ec}|1.0/1.2/|1|
source_current_A|{ec}|/4/|1|peak, 0.22 uF, 1 kHz; by design
sink_current_A|{ec}|/4/|1|peak, 0.22 uF, 1 kHz; by design
rout_high_ohm|{ec}|/5.0/7.5|1|VDD 12 V, 10 mA; P-channel part of the pull-up
rout_low_ohm|{ec}|/0.5/1.0|1|VDD 12 V, 10 mA
rise_time_ns|{sw}|/8/12|1|VDD 12 V, 1.8 nF, 10 to 90 %
fall_time_ns|{sw}|/7/11|1|VDD 12 V, 1.8 nF, 90 to 10 %
rise_time_4V5_ns|{sw}|/16/22|1|VDD 4.5 V, 1.8 nF, 10 to 90 %
propagation_delay_on_ns|{sw}|4/13/23|1|IN+, VDD 12 V, 1.8 nF, 5 V input
propagation_delay_off_ns|{sw}|4/13/23|1|IN+, VDD 12 V, 1.8 nF, 5 V input
switching_load_nF|{sw}|/1.8/|1|load of the rise, fall and delay times
switching_supply_V|{sw}|/12/|1|VDD of the rise, fall and delay times
channels_count|1|/1/|1|one output
tj_max_C|{roc}|-40//140|1|recommended operating junction temperature
tj_abs_max_C|{abs_page}|-40//150|1|absolute maximum
theta_ja_K_W|{theta_page}|/{theta}/|1|DBV, JEDEC board'''


F['ti/ucc27517'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2751x, low-side driver',summary='single 4 A / 4 A low-side gate driver, inverting and non-inverting input, 4.5 to 18 V',
 rows=ucc2751(6,6,7,26,'217.6',5,6,7,'-0.3',5,5)+'\ntheta_jc_top_K_W|5|/85.8/|1|DBV\ntheta_jb_K_W|5|/44.0/|1|DBV',
 gaps=dict(quiescent_uA=START),notes=[PMOS],parts={'UCC27517DBVR':dict(pkg='DBV5',pins='VDD GND IN+ IN- OUT')})
F['ti/ucc27517a'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2751x, low-side driver',summary='single 4 A / 4 A low-side gate driver, inverting and non-inverting input that stand -5 V, 4.5 to 18 V',
 rows=ucc2751(6,6,7,26,'217.6',5,6,7,'-6',4,5)+'\ntheta_jc_top_K_W|5|/85.8/|1|DBV\ntheta_jb_K_W|5|/44/|1|DBV',
 gaps=dict(quiescent_uA=START),notes=[PMOS],parts={'UCC27517ADBVR':dict(pkg='DBV5',pins='VDD GND IN+ IN- OUT')})
F['ti/ucc27511a'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2751x, low-side driver',summary='single 4 A source / 8 A sink low-side gate driver with split outputs, 4.5 to 18 V',
 rows='''supply_V|4|4.5/12/18|1|recommended operating conditions
supply_abs_max_V|4|-0.3//20|1|VDD
input_abs_max_V|4|-6//20|1|IN+, IN-; not limited by VDD
uvlo_rising_V|5|3.7/4.2/4.65|1|-40 to 140 C
uvlo_falling_V|5|3.45/3.9/4.35|1|minimum operating voltage after start
startup_uA|5|25/75/145|1|VDD 3.4 V, IN+ and IN- at the same level
input_high_V|5|/2.2/2.4|1|
input_low_V|5|1.0/1.2/|1|
source_current_A|5|/4/|1|OUTH, peak, 0.22 uF, 1 kHz; by design
sink_current_A|5|/8/|1|OUTL, peak, 0.22 uF, 1 kHz; by design
rout_high_ohm|6|/5/7.5|1|OUTH, VDD 12 V, 10 mA; P-channel part of the pull-up
rout_low_ohm|6|/0.375/0.65|1|OUTL, VDD 12 V, 10 mA
rise_time_ns|7|/8/12|1|VDD 12 V, 1.8 nF, OUTH and OUTL tied, 10 to 90 %
fall_time_ns|7|/7/11|1|VDD 12 V, 1.8 nF, OUTH and OUTL tied, 90 to 10 %
rise_time_4V5_ns|7|/16/22|1|VDD 4.5 V, 1.8 nF, 10 to 90 %
propagation_delay_on_ns|7|4/13/23|1|IN+, VDD 12 V, 1.8 nF, 5 V input
propagation_delay_off_ns|7|4/13/23|1|IN+, VDD 12 V, 1.8 nF, 5 V input
switching_load_nF|7|/1.8/|1|load of the rise, fall and delay times
switching_supply_V|7|/12/|1|VDD of the rise, fall and delay times
channels_count|1|/1/|1|one output, split into OUTH and OUTL
tj_max_C|4|-40//140|1|recommended operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum
theta_ja_K_W|5|/217.8/|1|DBV, JEDEC board
theta_jc_top_K_W|5|/97.6/|1|DBV
theta_jb_K_W|5|/72.2/|1|DBV''',
 gaps=dict(quiescent_uA=START),notes=[PMOS],parts={'UCC27511ADBVR':dict(pkg='DBV6',pins='VDD OUTH OUTL GND IN- IN+')})


def dgn24(s,r,ec,o,sw,t):
    """UCC27524 and UCC27524A: the packages of the newer die. t = (theta ja, jc, jb) and the package."""
    return f'''supply_V|{r}|4.5/12/18|1|recommended operating conditions
supply_abs_max_V|{r}|-0.3//20|1|VDD
input_abs_max_V|{r}|-5//20|1|INA, INB, ENA, ENB; not limited by VDD
uvlo_rising_V|{ec}|3.8/4.1/4.4|1|
uvlo_falling_V|{ec}|3.5/3.8/4.1|1|
quiescent_uA|{ec}|/0.7/1.0|1000|both inputs 0 V, enabled; 0.6 typ with the inputs high
startup_uA|{ec}|/300/450|1|VDD 3.4 V
input_high_V|{s}|1.8/2/2.3|1|
input_low_V|{s}|0.8/1/1.2|1|
source_current_A|{o}|/5/|1|peak, VDD 12 V, 0.1 uF, 1 kHz; not tested in production
sink_current_A|{o}|/5/|1|peak, VDD 12 V, 0.1 uF, 1 kHz; not tested in production
rout_high_ohm|{o}|/5/8.5|1|50 mA; P-channel part of the pull-up
rout_low_ohm|{o}|/0.6/1.1|1|50 mA
rise_time_ns|{sw}|/6/10|1|1.8 nF, 20 to 80 %
fall_time_ns|{sw}|/10/14|1|1.8 nF, 90 to 10 %
propagation_delay_on_ns|{sw}|/17/27|1|1.8 nF, input threshold to 10 % of the output, TJ 125 C
propagation_delay_off_ns|{sw}|/17/27|1|1.8 nF, input threshold to 90 % of the output, TJ 125 C
delay_matching_ns|{sw}|/1/2|1|INA and INB tied
pulse_min_ns|{sw}|/10/15|1|1.8 nF, output above 1.5 V
switching_load_nF|{sw}|/1.8/|1|load of the rise, fall and delay times
switching_supply_V|{sw}|/12/|1|VDD of the rise, fall and delay times
channels_count|{ec}|/2/|1|outputs OUTA and OUTB|~
tj_max_C|{r}|-40//140|1|recommended operating junction temperature
tj_abs_max_C|{r}|-40//150|1|absolute maximum
'''+t


THETA24 = {k:(lambda p,v=v,k=k:f'theta_ja_K_W|{p}|/{v[0]}/|1|{k}, JEDEC board\ntheta_jc_top_K_W|{p}|/{v[1]}/|1|{k}\ntheta_jb_K_W|{p}|/{v[2]}/|1|{k}') for k,v in
           {'DGN':('48.9','71.8','22.3'),'D':('126.4','67.0','69.9'),'DSD':('46.7','46.7','22.4')}.items()}


def old24(ec,o,sw,where):
    """The older die of UCC27524 (DSD package) and UCC27524A (D package)."""
    return f'''uvlo_rising_V|{ec}|3.7/4.2/4.65|1|-40 to 140 C
uvlo_falling_V|{ec}|3.4/3.9/4.4|1|minimum operating voltage after start
quiescent_uA|||
startup_uA|{ec}|25/75/145|1|VDD 3.4 V, inputs low; 110 typ with both high
input_high_V|{o}|1.9/2.1/2.3|1|
input_low_V|{o}|1/1.2/1.4|1|
source_current_A|{o}|/5/|1|peak, 0.22 uF, 1 kHz; not tested in production
sink_current_A|{o}|/5/|1|peak, 0.22 uF, 1 kHz; not tested in production
rout_high_ohm|{o}|2.5/5/7.5|1|10 mA; P-channel part of the pull-up
rout_low_ohm|{o}|0.15/0.5/1|1|10 mA
rise_time_ns|{sw}|/7/18|1|1.8 nF
fall_time_ns|{sw}|/6/10|1|1.8 nF
propagation_delay_on_ns|{sw}|6/13/23|1|1.8 nF, 5 V input
propagation_delay_off_ns|{sw}|6/13/23|1|1.8 nF, 5 V input
delay_matching_ns|{sw}|/1/4|1|INA and INB tied, 50 % of the outputs
pulse_min_ns|{sw}|/15/25|1|{where}
'''


PIN24 = 'ENA INA GND INB OUTB VDD OUTA ENB'
SPLIT24 = ('variant','uvlo_rising_V source_current_A rise_time_ns propagation_delay_on_ns','The sheet gives different values for {}: the packages hold different dies.','the values of the package of this part')
F['ti/ucc27524'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2752x, dual low-side driver',summary='dual 5 A non-inverting low-side gate driver with enable, 4.5 to 18 V',rows=dgn24(6,5,6,7,8,''),notes=[PMOS],
 ambiguities=[(SPLIT24[0],SPLIT24[1],SPLIT24[2].format('the DSD package and for D and DGN'),SPLIT24[3])],
 parts={'UCC27524DR':dict(pkg='D8',pins=PIN24,rows=THETA24['D'](6)),'UCC27524DGNR':dict(pkg='DGN',pins=PIN24,rows=THETA24['DGN'](6)),
        'UCC27524DSDR':dict(pkg='DSD',pins=PIN24,rows=old24(6,7,8,'DSD')+'input_abs_max_V|5|-0.3//20|1|INA, INB, ENA, ENB\n'+THETA24['DSD'](6),gaps=dict(quiescent_uA=START))})
F['ti/ucc27524a'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2752x, dual low-side driver',summary='dual 5 A non-inverting low-side gate driver with enable, inputs that stand -5 V, 4.5 to 18 V',rows=dgn24(5,4,5,6,7,''),notes=[PMOS],
 ambiguities=[(SPLIT24[0],SPLIT24[1],SPLIT24[2].format('the D and the DGN package'),SPLIT24[3])],
 parts={'UCC27524ADGNR':dict(pkg='DGN',pins=PIN24,rows=THETA24['DGN'](5)),'UCC27524ADR':dict(pkg='D8',pins=PIN24,rows=old24(5,6,7,'D')+THETA24['D'](5),gaps=dict(quiescent_uA=START))})
def delays(page,load,rising,falling,inverts,which=''):
    """Turn-on and turn-off, named after the output, from the sheet's two rows, named after the input (Figure 7-1, 6-1 and 6-2 draw both)."""
    a,b = (('falling',falling),('rising',rising)) if inverts else (('rising',rising),('falling',falling))
    return f'propagation_delay_on_ns|{page}|/{a[1]}|1|{load}, input {a[0]}{which}\npropagation_delay_off_ns|{page}|/{b[1]}|1|{load}, input {b[0]}{which}\n'


MIXED = 'propagation_delay_inverting_on_ns|6|/35/50|1|1.8 nF, input falling to the output rising of the inverting channel A\npropagation_delay_inverting_off_ns|6|/25/40|1|1.8 nF, input rising to the output falling of the inverting channel A\n'
F['ti/ucc27322'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2732x, low-side driver',summary='single 9 A {what} low-side gate driver with enable, 4.5 to 15 V, no undervoltage lockout stated',
 rows='''supply_V|6|4.5//15|1|recommended operating conditions
supply_abs_max_V|6|-0.3//16|1|VDD
input_high_V|7|1.6/2.2/2.5|1|
input_low_V|7|0.8/1.2/1.5|1|
source_current_A|7|/9/|1|peak, VDD 14 V; not tested in production
sink_current_A|7|/9/|1|peak, VDD 14 V; not tested in production
rout_high_ohm|7|/0.6/1.5|1|10 mA; the MOS transistor of the pull-up alone
rout_low_ohm|7|/0.4/1|1|10 mA
rise_time_ns|8|/20/70|1|10 nF, 20 to 80 %
fall_time_ns|8|/20/30|1|10 nF, 80 to 20 %
switching_load_nF|8|/10/|1|load of the rise, fall and delay times
channels_count|1|/1/|1|one output on two pins|~
tj_abs_max_C|6|-55//150|1|absolute maximum operating junction temperature''',
 gaps=dict(uvlo_rising_V='The sheet states no undervoltage lockout threshold.',uvlo_falling_V='The sheet states no undervoltage lockout threshold.',switching_supply_V='The switching times are stated for the whole range, VDD 4.5 to 15 V.',
           tj_max_C='Only the absolute maximum of 150 C is given for the junction; the UCC2732x are specified for -40 to 105 C ambient.'),notes=[HYBRID],
 parts={f'UCC2732{n}{p}':dict(what=w,pkg=k,pins='VDD IN ENBL AGND PGND OUT OUT VDD',rows=delays(8,'10 nF','25/70','35/70',n==1)+f'quiescent_uA|7|/{q}|1|input low, enabled, VDD 15 V; {h} with the input high\n'+t)
        for n,w,q,h in ((1,'inverting','370/550','the same'),(2,'non-inverting','75/125','675 typ, 1000 max'))
        for p,k,t in (('DR','D8','theta_ja_K_W|6|/56.6/|1|D, JEDEC board\ntheta_jc_top_K_W|6|/52.8/|1|D\ntheta_jb_K_W|6|/32.6/|1|D'),
                      ('DGNR','DGN','theta_ja_K_W|6|/56.7/|1|DGN, JEDEC board\ntheta_jc_top_K_W|6|/52.9/|1|DGN\ntheta_jb_K_W|6|/32.7/|1|DGN\ntheta_jc_bot_K_W|6|/5.9/|1|DGN'))})
F['ti/ucc27424'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2742x, dual low-side driver',summary='dual 4 A {what} low-side gate driver with enable, 4 to 15 V, no undervoltage lockout stated',
 rows='''supply_V|5|4//15|1|recommended operating conditions
supply_abs_max_V|5|-0.3//16|1|VDD
input_high_V|6|1.6/2.2/2.5|1|
input_low_V|6|0.8/1.2/1.5|1|
source_current_A|6|/4/|1|peak, VDD 14 V; not tested in production
sink_current_A|6|/4/|1|peak, VDD 14 V; not tested in production
rout_high_ohm|6|/1.2/2.5|1|10 mA; the MOS transistor of the pull-up alone
rout_low_ohm|6|/0.7/1.2|1|10 mA
rise_time_ns|6|/20/40|1|1.8 nF
fall_time_ns|6|/15/40|1|1.8 nF
delay_matching_ns|13|/1/|1|between the channels, typical; description|text
switching_load_nF|6|/1.8/|1|load of the rise, fall and delay times
channels_count|5|/2/|1|outputs OUTA and OUTB|~
tj_max_C|5|-40//125|1|recommended operating junction temperature
tj_abs_max_C|5|-55//150|1|absolute maximum''',
 gaps=dict(uvlo_rising_V='The sheet states no undervoltage lockout threshold.',uvlo_falling_V='The sheet states no undervoltage lockout threshold.',switching_supply_V='The switching times are stated for the whole range, VDD 4.5 to 15 V.',),notes=[HYBRID],
 parts={f'UCC2742{n}{p}':dict(what=w,pkg=k,pins='ENBA INA GND INB OUTB VDD OUTA ENBB',rows=delays(6,'1.8 nF','25/40','35/50',n==3,' of the non-inverting channel B' if n==5 else '')+(MIXED if n==5 else '')+f'quiescent_uA|6|/{q}|1|{c}, VDD 15 V, both enabled\n'+t)
        for n,w,q,c in ((3,'inverting','600/900','both inputs high'),(4,'non-inverting','300/450','both inputs low'),(5,'inverting (A) and non-inverting (B)','450/700','INA high, INB low'))
        for p,k,t in (('DR','D8','theta_ja_K_W|5|/107.3/|1|D, JEDEC board\ntheta_jc_top_K_W|5|/52.2/|1|D\ntheta_jb_K_W|5|/47.3/|1|D'),
                      ('DGNR','DGN','theta_ja_K_W|5|/56.6/|1|DGN, JEDEC board\ntheta_jc_top_K_W|5|/52.8/|1|DGN\ntheta_jb_K_W|5|/32.6/|1|DGN\ntheta_jc_bot_K_W|5|/5.9/|1|DGN'))})


# --- half bridge with a bootstrap supply, Texas Instruments, 100 V
def hb27(r,ec,o,sw,s,v):
    """UCC27200A to UCC27301A. Pages of the operating conditions, table, output rows, switching and supply rows; v: the values that differ."""
    return f'''supply_V|{r}|{v['vdd']}/12/17|1|recommended operating conditions
supply_abs_max_V|{v.get('abs',r)}|-0.3//20|1|VDD
uvlo_rising_V|{s}|{v['on']}|1|VDD
uvlo_hysteresis_V|{s}|/{v['hys']}/|1|VDD
boot_uvlo_rising_V|{s}|{v['bon']}|1|HB to HS
boot_uvlo_hysteresis_V|{s}|/{v['bhys']}/|1|HB to HS
quiescent_uA|{s}|/{v['iq']}|1000|VDD, both inputs low
boot_quiescent_uA|{s}|/{v['ihb']}|1000|HB to HS, both inputs low
boot_leakage_uA|{s}|/0.0005/1|1|HB to VSS, HS and HB at {v['leak']} V
hs_max_V|{r}|-1//{v['hs']}|1|HS, recommended operating conditions
hs_abs_max_V|{v.get('abs',r)}|-1//{v['hsabs']}|1|HS, DC
boot_abs_max_V|{v.get('abs',r)}|-0.3//120|1|HB to VSS
boot_supply_V|{r}|8//17|1|HB to HS; HB at most {v.get('hbtop','115')} V to VSS|~
dvdt_immunity_V_ns|{r}|//50|1|highest slew rate allowed on HS
boot_diode_vf_V|{ec}|{v['vfi']}|1|on-chip bootstrap diode, 100 mA; 0.65 V typ at 100 uA
boot_diode_ohm|{ec}|{v['rd']}|1|on-chip bootstrap diode, dynamic
source_current_A|{o}|/{v['src']}/|1|peak, output at 0 V, 12 V supply; not tested in production
sink_current_A|{o}|/{v['snk']}/|1|peak, output at 12 V; not tested in production
rout_high_ohm|{o}|/{v['voh']}|10|LO and HO, drop at 100 mA over the current
rout_low_ohm|{o}|/{v['vol']}|10|LO and HO, drop at 100 mA over the current
propagation_delay_on_ns|{sw}|{v['ton']}|1|LI to LO and HI to HO, no load
propagation_delay_off_ns|{sw}|{v['toff']}|1|LI to LO and HI to HO, no load
delay_matching_ns|{sw}|{v['match']}|1|between LO and HO
rise_time_ns|{sw}|/{v['tr']}/|1|1 nF, 10 to 90 %
fall_time_ns|{sw}|/{v['tf']}/|1|1 nF, 90 to 10 %
pulse_min_ns|{sw}|/{v['pw']}/|1|input pulse that changes the output
switching_load_nF|{sw}|/1000/|0.001|load of the rise and fall times
switching_supply_V|{sw}|/12/|1|VDD and HB to HS of the switching times
channels_count|1|/2/|1|low side and high side|~
tj_max_C|{r}|-40//150|1|recommended operating junction temperature'''


def off27(on,hys,bon,bhys,p):
    return {**less(on,hys,p),**less(bon,bhys,p,'HB to HS')}


V11 = dict(vdd='8',on='6.2/7/7.8',hys='0.5',bon='5.6/6.7/7.9',bhys='1.1',iq='0.11/0.19',ihb='0.065/0.12',leak='105',hs='105',hsabs='115',vfi='/0.9/1.05',rd='0.3/0.55/0.85',src='3.7',snk='4.5',voh='0.11/0.29',vol='0.07/0.19',
           ton='10/20/42',toff='10/19/30',match='/4/17',tr='7.2',tf='5.5',pw='40')
V00 = dict(vdd='8',on='6.2/7.1/7.8',hys='0.5',bon='5.8/6.7/7.2',bhys='0.4',iq='0.11/0.8',ihb='0.065/0.8',leak='105',hs='105',hsabs='120',vfi='/0.85/1.1',rd='/0.65/1',src='3',snk='3',voh='0.13/0.42',vol='0.1/0.4',
           ton='/22/50',toff='/22/50',match='/1/7',tr='8',tf='7',pw='50')
HB = 'Texas Instruments UCC272xx/UCC273xx, half-bridge driver with bootstrap diode'
HB8,HB10 = 'VDD HB HO HS HI LI VSS LO','VDD HB HO HS NC NC HI LI VSS LO'
SUBSTRATE = 'thermal pad, connected to VSS'
F['ti/ucc27211a'] = dict(maker='Texas Instruments',family=HB,summary='3.7 A source / 4.5 A sink half-bridge driver, 120 V boot, 8 V lockout version, on-chip bootstrap diode, TTL inputs',rows=hb27(4,5,5,6,5,V11),
 calc=off27(7,.5,6.7,1.1,5),gaps=dict(dead_time_ns=NODEAD),pad=SUBSTRATE,
 parts={'UCC27211ADRMR':dict(pkg='DRM',pins=HB8,rows='theta_ja_K_W|4|/46.2/|1|DRM, JEDEC board\ntheta_jc_top_K_W|4|/41.1/|1|DRM\ntheta_jb_K_W|4|/21.3/|1|DRM\ntheta_jc_bot_K_W|5|/9.1/|1|DRM')})
F['ti/ucc27212'] = dict(maker='Texas Instruments',family=HB,summary='3.7 A source / 4.5 A sink half-bridge driver, 120 V boot, 5 V lockout version, on-chip bootstrap diode, TTL inputs',
 rows=hb27(4,5,5,6,5,dict(V11,vdd='7',on='4.9/5.7/6.4',hys='0.4',bon='4.35/5.3/6.3',bhys='0.3',leak='100',hs='100',hsabs='100'))+'\nboot_supply_V|4|8.0///|1|HB to HS; HB at most 115 V to VSS',
 calc=off27(5.7,.4,5.3,.3,5),gaps=dict(dead_time_ns=NODEAD),pad=SUBSTRATE,
 parts={'UCC27212DPRR':dict(pkg='DPR',pins=HB10,rows='theta_ja_K_W|4|/46.1/|1|DPR, JEDEC board\ntheta_jc_top_K_W|4|/36.7/|1|DPR\ntheta_jb_K_W|4|/22.1/|1|DPR\ntheta_jc_bot_K_W|5|/9/|1|DPR')})
F['ti/ucc27201a'] = dict(maker='Texas Instruments',family=HB,summary='3 A half-bridge driver, 120 V boot, 8 V lockout, on-chip bootstrap diode, {what} inputs',rows=hb27(5,6,6,7,6,V00),
 calc=off27(7.1,.5,6.7,.4,6),gaps=dict(dead_time_ns=NODEAD),pad=SUBSTRATE,
 parts={f'UCC2720{n}A{c}':dict(what=w,pkg=k,pins=p,rows=t) for n,w in ((0,'CMOS'),(1,'TTL')) for c,k,p,t in (
  ('DR','D8',HB8,'theta_ja_K_W|5|/112.5/|1|D, JEDEC board\ntheta_jc_top_K_W|5|/52.1/|1|D\ntheta_jb_K_W|5|/59.6/|1|D'),
  ('DDAR','DDA8',HB8,'theta_ja_K_W|5|/44.8/|1|DDA, JEDEC board\ntheta_jc_top_K_W|5|/68.5/|1|DDA\ntheta_jb_K_W|5|/20/|1|DDA\ntheta_jc_bot_K_W|6|/8.4/|1|DDA'),
  ('DRMR','DRM',HB8,'theta_ja_K_W|5|/46.2/|1|DRM, JEDEC board\ntheta_jc_top_K_W|5|/41.1/|1|DRM\ntheta_jb_K_W|5|/21.3/|1|DRM\ntheta_jc_bot_K_W|6|/9.1/|1|DRM'))})
F['ti/ucc27301a'] = dict(maker='Texas Instruments',family=HB,summary='3.7 A source / 4.5 A sink half-bridge driver with interlock{what}, 120 V boot, 8 V lockout, on-chip bootstrap diode, TTL inputs',
 rows=hb27(5,6,7,7,6,dict(V11,hsabs='120'))+'\nrout_low_ohm|7|/0.07/0.19|10|HO (and LO, p. 6), drop at 100 mA over the current',
 calc=off27(7,.5,6.7,1.1,6),gaps=dict(dead_time_ns='The interlock turns both outputs off while both inputs are high; it adds no dead time.'),pad=SUBSTRATE,
 parts={'UCC27301ADR':dict(what='',pkg='D8',pins=HB8,rows='theta_ja_K_W|5|/112.5/|1|D, JEDEC board\ntheta_jc_top_K_W|5|/52.1/|1|D\ntheta_jb_K_W|5|/59.6/|1|D'),
        'UCC27301ADRCR':dict(what=' and enable',pkg='DRC',pins='VDD NC HB HO HS EN HI LI VSS LO',rows='theta_ja_K_W|5|/51.9/|1|DRC, JEDEC board\ntheta_jc_top_K_W|5|/58.3/|1|DRC\ntheta_jb_K_W|5|/24.6/|1|DRC\ntheta_jc_bot_K_W|6|/9.2/|1|DRC')})


def hb28(r,th,ec,o,sw,v):
    return f'''supply_V|{r}|{v['vdd']}/12/16|1|recommended operating conditions
supply_abs_max_V|{r}|-0.3//20|1|VDD
uvlo_rising_V|{ec}|{v['on']}|1|VDD
uvlo_falling_V|{ec}|{v['off']}|1|VDD
boot_uvlo_rising_V|{ec}|{v['bon']}|1|HB to HS
boot_uvlo_falling_V|{ec}|{v['boff']}|1|HB to HS
quiescent_uA|{ec}|/{v['iq']}|1000|VDD, both inputs low
boot_quiescent_uA|{ec}|/0.2/0.4|1000|HB to HS, both inputs low
boot_leakage_uA|{ec}|/5.0/50|1|HB to VSS, HS and HB at 100 V
hs_max_V|{r}|-8//100|1|HS, recommended operating conditions; -12 V for less than 100 ns
hs_abs_max_V|{r}|-10//100|1|HS, DC
boot_abs_max_V|{r}|-0.3//120|1|HB to VSS
boot_supply_V|{r}|{v['vdd']}//16|1|HB to HS
dvdt_immunity_V_ns|{r}|//50|1|highest slew rate allowed on HS
source_current_A|{o}|/3.0/|1|peak, output at 0 V, 12 V supply; not tested in production
sink_current_A|{o}|/3.0/|1|peak, output at 12 V; not tested in production
rout_high_ohm|{o}|/0.13/0.42|10|LO, drop at 100 mA over the current
rout_low_ohm|{o}|/0.085/0.4|10|LO, drop at 100 mA over the current; HO 0.1 V typ
propagation_delay_on_ns|{sw}|/16/30|1|LI to LO and HI to HO, no load
propagation_delay_off_ns|{sw}|/16/30|1|LI to LO and HI to HO, no load
delay_matching_ns|{sw}|/1/7|1|between LO and HO
rise_time_ns|{sw}|/12/|1|1.8 nF, 10 to 90 %
fall_time_ns|{sw}|/10/|1|1.8 nF, 90 to 10 %
pulse_min_ns|{sw}|/20/|1|input pulse that changes the output
switching_load_nF|{sw}|/1800/|0.001|load of the rise and fall times
switching_supply_V|{sw}|/12/|1|VDD and HB to HS of the switching times
channels_count|1|/2/|1|low side and high side|~
tj_max_C|{r}|-40//140|1|recommended operating junction temperature
tj_abs_max_C|{r}|-40//150|1|absolute maximum'''


V82 = dict(vdd='5.5',on='4.7/5.0/5.4',off='4.2/4.5/4.9',bon='3.3/3.7/4.4',boff='3.0/3.3/4.1',iq='0.3/0.4')
DIODE28 = '\nboot_diode_vf_V|6|/{}/1.0|1|on-chip bootstrap diode, 80 mA\nboot_diode_ohm|6|/1.5/2.5|1|on-chip bootstrap diode, dynamic, 80 to 100 mA'
DRC28 = 'VDD NC HB HO HS EN HI LI VSS LO'
F['ti/ucc27282'] = dict(maker='Texas Instruments',family=HB,summary='3 A half-bridge driver with interlock{what}, 120 V boot, 5 V lockout, on-chip bootstrap diode, TTL inputs',rows=hb28(4,5,5,6,6,V82)+DIODE28.format('0.88'),
 gaps=dict(dead_time_ns='The interlock turns both outputs off while both inputs are high; it adds no dead time.'),pad=SUBSTRATE,
 parts={'UCC27282DR':dict(what='',pkg='D8',pins=HB8,rows='theta_ja_K_W|5|/118.3/|1|D, JEDEC board\ntheta_jc_top_K_W|5|/53.6/|1|D\ntheta_jb_K_W|5|/63.1/|1|D'),
        'UCC27282DRCR':dict(what=' and enable',pkg='DRC',pins=DRC28,rows='theta_ja_K_W|5|/47.3/|1|DRC, JEDEC board\ntheta_jc_top_K_W|5|/50.3/|1|DRC\ntheta_jb_K_W|5|/21.3/|1|DRC\ntheta_jc_bot_K_W|5|/4.4/|1|DRC')})
F['ti/ucc27284'] = dict(maker='Texas Instruments',family=HB,summary='3 A half-bridge driver{what}, 120 V boot, 5 V lockout, on-chip bootstrap diode, TTL inputs',
 rows=hb28(4,5,5,6,6,dict(V82,bon='3.3/3.7/4.7',boff='3.0/3.3/4.4'))+DIODE28.format('0.85'),gaps=dict(dead_time_ns=NODEAD),pad=SUBSTRATE,
 parts={'UCC27284DRMR':dict(what='',pkg='DRM',pins=HB8,rows='theta_ja_K_W|5|/43.3/|1|DRM, JEDEC board\ntheta_jc_top_K_W|5|/37.7/|1|DRM\ntheta_jb_K_W|5|/19.2/|1|DRM\ntheta_jc_bot_K_W|5|/6.3/|1|DRM'),
        'UCC27284DRCR':dict(what=' with enable',pkg='DRC',pins=DRC28,rows='theta_ja_K_W|5|/47.3/|1|DRC, JEDEC board\ntheta_jc_top_K_W|5|/50.3/|1|DRC\ntheta_jb_K_W|5|/21.3/|1|DRC\ntheta_jc_bot_K_W|5|/4.4/|1|DRC')})
F['ti/ucc27288'] = dict(maker='Texas Instruments',family='Texas Instruments UCC272xx/UCC273xx, half-bridge driver for an external bootstrap diode',summary='3 A half-bridge driver for an external bootstrap diode, 120 V boot, 8 V lockout version, TTL inputs',
 rows=hb28(4,5,5,5,6,dict(vdd='8',on='6.5/7.0/7.8',off='5.7/6.5/7.3',bon='5.5/6.3/7.1',boff='5.0/5.8/6.6',iq='0.36/0.45')),gaps=dict(dead_time_ns=NODEAD),
 parts={'UCC27288DR':dict(pkg='D8',pins=HB8,rows='theta_ja_K_W|5|/118.3/|1|D, JEDEC board\ntheta_jc_top_K_W|5|/53.6/|1|D\ntheta_jb_K_W|5|/63.1/|1|D')})

# --- half bridge, 600 V
F['ti/ucc27712'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2771x, 600 V half-bridge driver',summary='1.8 A source / 2.8 A sink half-bridge driver with interlock and dead time, 600 V, for an external bootstrap diode, TTL inputs',
 rows='''supply_V|4|10//17|1|MOSFETs, recommended operating conditions; to 20 V for IGBTs
supply_abs_max_V|4|-0.3//24|1|VDD
uvlo_rising_V|5|8.0/8.9/9.8|1|VDD
uvlo_falling_V|5|7.5/8.4/9.3|1|VDD
boot_uvlo_rising_V|5|7.2/8.2/9.2|1|HB to HS
boot_uvlo_falling_V|5|6.4/7.3/8.3|1|HB to HS
quiescent_uA|5|/190/320|1|VDD to COM, inputs static
boot_quiescent_uA|5|/65/100|1|HB to HS, inputs static
boot_leakage_uA|5|//20|1|HB and HS at 600 V
hs_max_V|4|-11//600|1|HS, recommended operating conditions
boot_abs_max_V|4|-0.3//700|1|HB to COM
boot_supply_V|4|10//17|1|HB to HS, MOSFETs; to 20 V for IGBTs
dvdt_immunity_V_ns|4|-50//50|1|slew rate allowed on HS
input_high_V|5|1.6/2.0/2.4|1|
input_low_V|5|0.8/1.2/1.5|1|
source_current_A|5|/1.8/|1|peak, output at 0 V, pulse below 10 us
sink_current_A|5|/2.8/|1|peak, output at 15 V, pulse below 10 us
rout_high_ohm|5|/3.0/6.8|1|20 mA
rout_low_ohm|5|/1.5/4|1|20 mA
propagation_delay_on_ns|6|/100/160|1|without the dead time
propagation_delay_off_ns|6|/100/160|1|
delay_matching_ns|6|/12/30|1|turn-off of LO and HO; 5 typ at turn-on
rise_time_ns|6|/16/50|1|1 nF, 10 to 90 %
fall_time_ns|6|/10/30|1|1 nF, 90 to 10 %
dead_time_ns|6|100/150/200|1|internal, fixed
pulse_min_ns|6|/25/45|1|on pulse; 35 typ for an off pulse
switching_load_nF|6|/1000/|0.001|load of the rise and fall times
switching_supply_V|5|/15/|1|supply of the output tests|~
channels_count|1|/2/|1|low side and high side|~
tj_abs_max_C|4|-40//150|1|absolute maximum
theta_ja_K_W|5|/108.3/|1|D, JEDEC board
theta_jc_top_K_W|5|/61.5/|1|D
theta_jb_K_W|5|/57.9/|1|D''',
 gaps=dict(tj_max_C='The operating range is given for the ambient, -40 to 125 C; the junction has an absolute maximum of 150 C.'),
 parts={'UCC27712DR':dict(pkg='D8',pins='LI HI VDD COM LO HS HO HB')})
F['ti/ucc27714'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2771x, 600 V half-bridge driver',summary='4 A half-bridge driver with enable, 600 V, for an external bootstrap diode, TTL inputs',
 rows='''supply_V|5|10//17|1|recommended operating conditions
supply_abs_max_V|4|-0.3//20|1|VDD
uvlo_rising_V|6|8.4/9.1/9.8|1|VDD
uvlo_falling_V|6|7.9/8.6/9.3|1|VDD
boot_uvlo_rising_V|6|7.7/8.3/9.0|1|HB to HS
boot_uvlo_falling_V|6|6.7/7.25/8.05|1|HB to HS
quiescent_uA|6|/750/1050|1|VDD to VSS and COM, inputs static
boot_quiescent_uA|6|/120/300|1|HB to HS, inputs static
boot_leakage_uA|6|//20|1|HB and HS at 600 V
hs_max_V|5|-8//600|1|HS, recommended operating conditions
boot_abs_max_V|4|-0.3//640|1|HB
boot_supply_V|5|10//17|1|HB to HS
dvdt_immunity_V_ns|4|-50//50|1|slew rate allowed on HS
input_high_V|6|1.7/2.3/2.7|1|
input_low_V|6|1.2/1.6/2.1|1|
source_current_A|6|/4/|1|peak, output at 0 V, pulse below 10 us
sink_current_A|6|/4/|1|peak, output at 15 V, pulse below 10 us
rout_high_ohm|6|/3.75/5.8|1|20 mA; P-channel part of the pull-up
rout_low_ohm|6|//1.45|1|20 mA
propagation_delay_on_ns|7|/90/125|1|HS at 0 or 600 V
propagation_delay_off_ns|7|/90/125|1|HS at 0 or 600 V
delay_matching_ns|7|//20|1|turn-on and turn-off, HS at 0 V
rise_time_ns|7|/15/30|1|1 nF, 10 to 90 %
fall_time_ns|7|/15/30|1|1 nF, 90 to 10 %
pulse_min_ns|7|/40/100|1|
switching_load_nF|7|/1000/|0.001|load of the rise and fall times
switching_supply_V|6|/15/|1|supply of the output tests|~
channels_count|1|/2/|1|low side and high side|~
tj_max_C|5|-40//125|1|recommended operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum
theta_ja_K_W|5|/72.3/|1|D, JEDEC board
theta_jc_top_K_W|5|/31.8/|1|D
theta_jb_K_W|5|/26.5/|1|D''',
 gaps=dict(dead_time_ns=NODEAD),notes=[PMOS],
 parts={'UCC27714DR':dict(pkg='D14',pins='HI LI VSS EN/NC COM LO VDD NC NC NC HS HO HB NC')})


def lm51(r,ab,s,u,o,sw,v):
    """LM5100 to LM5109. Pages of the operating conditions, ratings, supply rows, lockout rows, output rows and switching; v: the values that differ."""
    return f"""supply_V|{r}|{v.get('vdd','8//14')}|1|recommended operating conditions
supply_abs_max_V|{ab}|-0.3//18|1|VDD
uvlo_rising_V|{u}|{v.get('on','6.0/6.9/7.4')}|1|VDD{v.get('apart','')}
uvlo_hysteresis_V|{u}|/0.5/|1|VDD
boot_uvlo_rising_V|{u}|{v.get('bon','5.7/6.6/7.1')}|1|HB to HS{v.get('apart','')}
boot_uvlo_hysteresis_V|{u}|/0.4/|1|HB to HS
quiescent_uA|{s}|/{v['iq']}|1000|VDD, inputs low
boot_quiescent_uA|{s}|/0.06/0.2|1000|HB to HS, inputs low
boot_leakage_uA|{s}|/{v.get('leak','0.1/10')}|1|HB to VSS, HS and HB at {v.get('hs','100')} V{v.get('far','')}
hs_max_V|{r}|{v.get('neg','-1')}//{v.get('hs','100')}|1|HS, recommended operating conditions
hs_abs_max_V|{ab}|{v.get('hsneg','-5')}//{v.get('hs','100')}|1|HS
boot_abs_max_V|{ab}|//{v.get('hb','118')}|1|HB to VSS
boot_supply_V|{r}|8//14|1|HB to HS
dvdt_immunity_V_ns|{r}|//50|1|highest slew rate allowed on HS
source_current_A|{o}|/{v['src']}/|1|peak, output at 0 V, 12 V supply
sink_current_A|{o}|/{v['snk']}/|1|peak, output at 12 V
rout_high_ohm|{o}|/{v['voh']}|10|LO and HO, drop at 100 mA over the current
rout_low_ohm|{o}|/{v['vol']}|10|LO and HO, drop at 100 mA over the current
propagation_delay_off_ns|{sw}|/{v['toff']}|1|no load
rise_time_ns|{sw}|/{v['tr']}/|1|1 nF; the span of the edge is not stated
fall_time_ns|{sw}|/{v.get('tf',v['tr'])}/|1|1 nF; the span of the edge is not stated
switching_load_nF|{sw}|/1000/|0.001|load of the rise and fall times
channels_count|1|/2/|1|low side and high side|~
tj_max_C|{r}|-40//125|1|recommended operating junction temperature
tj_abs_max_C|{ab}|//150|1|absolute maximum"""+(f"""
boot_diode_vf_V|{v.get('dp',u)}|/{v['vf']}|1|on-chip bootstrap diode, 100 mA
boot_diode_ohm|{v.get('dr',v.get('dp',u))}|/{v['rd']}|1|on-chip bootstrap diode, dynamic, 100 mA""" if 'vf' in v else '')


def theta(page,name,ja,jct=None,jb=None,jcb=None):
    return '\n'.join(f'theta_{k}_K_W|{page}|/{v}/|1|{name}{", JEDEC board" if k=="ja" else ""}' for k,v in (('ja',ja),('jc_top',jct),('jb',jb),('jc_bot',jcb)) if v)


def on_delay(page,ton,match=None):
    return f'\npropagation_delay_on_ns|{page}|{ton}|1|no load'+(f'\ndelay_matching_ns|{page}|{match}|1|between LO and HO' if match else '')


LM = 'Texas Instruments LM51xx, half-bridge driver'
HS21 = {'hs_max_V':(dict(min=-1,max=93),'SH, DC, recommended operating conditions: BST at most 105 V, less a supply of 12 V','p. 4 recommended operating conditions')}
SUPPLY12 = {'switching_supply_V':(dict(typ=12),'VDD and HB to HS of the switching times, from the heading of the table','switching characteristics heading')}
NOMATCH = dict(delay_matching_ns='Not stated.')
F['ti/lm5106'] = dict(maker='Texas Instruments',family=LM,summary='1.2 A source / 1.8 A sink half-bridge driver with one input and a dead time set by a resistor, 118 V boot, 8 V lockout version, for an external bootstrap diode',
 rows=lm51(4,4,5,5,5,6,dict(iq='0.34/0.6',on='6.2/6.9/7.6',bon='5.9/6.6/7.3',src='1.2',snk='1.8',voh='0.5/0.85',vol='0.21/0.4',toff='32/56',tr='15',tf='10',hsneg=''))
 +'\npropagation_delay_on_ns|6|85/115/160|1|RDT 10 k; 520 typ at 100 k; includes the dead time\ndead_time_ns|6|/86/|1|RDT 10 k; 510 typ at 100 k',
 calc={**off27(6.9,.5,6.6,.4,5),**SUPPLY12},gaps=NOMATCH,pad='exposed pad, no electrical contact inside; connect to the system ground plane',
 parts={'LM5106MM/NOPB':dict(pkg='DGS',pins='VDD HB HO HS NC RDT EN IN VSS LO',rows=theta(5,'DGS','165.3','58.9','54.4')),
        'LM5106SD/NOPB':dict(pkg='DPR',pins='VDD HB HO HS NC RDT EN IN VSS LO',rows=theta(5,'DPR','37.9','38.1','14.9','4.4'))})
F['ti/lm5105'] = dict(maker='Texas Instruments',family=LM,summary='1.8 A source / 1.6 A sink half-bridge driver with one input and a dead time set by a resistor, 118 V boot, 8 V lockout version, on-chip bootstrap diode',
 rows=lm51(4,4,5,5,5,6,dict(iq='0.34/0.6',on='6/6.9/7.4',leak='0.05/10',src='1.8',snk='1.6',voh='0.35/0.55',vol='0.25/0.4',toff='26/56',tr='15',vf='0.85/1.1',rd='0.8/1.5'))
 +'\npropagation_delay_on_ns|6|75/105/150|1|RDT 10 k; 595 typ at 100 k; includes the dead time\ndead_time_ns|6|/80/|1|RDT 10 k; 570 typ at 100 k\ndead_time_matching_ns|6|/50/|1|RDT 100 k',
 calc={**off27(6.9,.5,6.6,.4,5),**SUPPLY12},gaps=NOMATCH,pad='thermal pad, connected to VSS',
 parts={'LM5105SD/NOPB':dict(pkg='DPR',pins='VDD HB HO HS NC RDT EN IN VSS LO',rows=theta(5,'DPR','37.8','36.2','14.9','4.4'))})
F['ti/lm5102'] = dict(maker='Texas Instruments',family=LM,summary='1.6 A source / 1.8 A sink half-bridge driver, a resistor for the turn-on delay of each side, 118 V boot, 8 V lockout version, on-chip bootstrap diode',
 rows=lm51(4,4,5,5,6,6,dict(vdd='9//14',iq='0.4/0.6',leak='0.05/10',far='|~',apart='|~',src='1.6',snk='1.8',voh='0.35/0.55',vol='0.25/0.4',toff='27/56',tr='15',hsneg='-1',vf='0.85/1.1',rd='0.8/1.5',dp=5,dr=6))
 +'\npropagation_delay_on_ns|5|75/105/150|1|RT 10 k; 630 typ at 100 k',
 calc={**off27(6.9,.5,6.6,.4,5),**SUPPLY12},gaps=dict(NOMATCH,dead_time_ns='No fixed dead time: the turn-on delays set by RT1 and RT2 make it.'),pad='thermal pad, connected to VSS',
 parts={'LM5102MM/NOPB':dict(pkg='DGS',pins='VDD HB HO HS RT1 RT2 HI LI VSS LO',rows=theta(4,'DGS','165.3','58.9','54.4')),
        'LM5102SD/NOPB':dict(pkg='DPR',pins='VDD HB HO HS RT1 RT2 HI LI VSS LO',rows=theta(4,'DPR','37.9','38.1','14.9','4.4'))})
F['ti/lm5104'] = dict(maker='Texas Instruments',family=LM,summary='1.6 A source / 1.8 A sink half-bridge driver with one input and an adaptive dead time, 118 V boot, 8 V lockout version, on-chip bootstrap diode',
 rows=lm51(4,4,5,5,5,6,dict(vdd='9//14',iq='0.4/0.6',leak='0.05/10',src='1.6',snk='1.8',voh='0.35/0.55',vol='0.25/0.4',toff='25/56',tr='15',hsneg='-1',vf='0.85/1.1',rd='0.8/1.5'))
 +'\ndead_time_ns|5|58/90/130|1|delay timer after the other output has fallen, RT 10 k; 200 typ at 100 k',
 calc={**off27(6.9,.5,6.6,.4,5),**SUPPLY12},gaps=dict(NOMATCH,propagation_delay_on_ns='The sheet gives no turn-on delay from the input: it is the turn-off delay plus the dead time.'),pad='thermal pad, connected to VSS',
 parts={'LM5104M/NOPB':dict(pkg='D8',pins='VDD HB HO HS RT IN VSS LO',rows=theta(4,'D','114.5','61.1','55.6')),
        'LM5104SD/NOPB':dict(pkg='DPR',pins='VDD HB HO HS NC NC RT IN VSS LO',rows=theta(4,'DPR','37.9','38.1','14.9','4.4'))})
F['ti/lm5107'] = dict(maker='Texas Instruments',family=LM,summary='1.3 A source / 1.4 A sink half-bridge driver, 118 V boot, 8 V lockout version, on-chip bootstrap diode, TTL inputs',
 rows=lm51(4,3,5,5,5,6,dict(iq='0.3/0.6',on='6/6.9/7.4',src='1.3',snk='1.4',voh='0.45/0.75',vol='0.28/0.45',toff='27/56',tr='15',vf='0.82/1.1',rd='0.8/1.5'))+on_delay(6,'/29/56','/2/15'),
 calc={**off27(6.9,.5,6.6,.4,5),**SUPPLY12},gaps=dict(dead_time_ns=NODEAD),pad='thermal pad, connected to VSS',
 parts={'LM5107MA/NOPB':dict(pkg='D8',pins='VDD HI LI VSS LO HS HO HB',rows=theta(4,'D','109.6','51.7','50.4')),
        'LM5107SD/NOPB':dict(pkg='NGT',pins='VDD HI LI VSS LO HS HO HB',rows=theta(4,'NGT','38.9','37.5','15.9','5'))})
F['ti/lm5109b'] = dict(maker='Texas Instruments',family=LM,summary='1 A half-bridge driver, 108 V boot, 8 V lockout version, for an external bootstrap diode, TTL inputs',
 rows=lm51(4,4,5,5,5,6,dict(iq='0.3/0.6',on='6.0/6.7/7.4',hs='90',hb='108',src='1',snk='1',voh='0.72/1.2',vol='0.38/0.65',toff='30/56',tr='15'))+on_delay(6,'/32/56','/2/15'),
 calc={**off27(6.7,.5,6.6,.4,5),**SUPPLY12},gaps=dict(dead_time_ns=NODEAD),pad='thermal pad, connected to VSS',
 parts={'LM5109BMA/NOPB':dict(pkg='D8',pins='VDD HI LI VSS LO HS HO HB',rows=theta(5,'D','117.6','64.9','58.1')),
        'LM5109BSD/NOPB':dict(pkg='NGT',pins='VDD HI LI VSS LO HS HO HB',rows=theta(5,'NGT','42.3','34.0','19.3','8.1'))})
A5,B5,C5 = (dict(src='3',snk='3',voh='0.24/0.45',vol='0.12/0.25'),dict(src='2',snk='2',voh='0.28/0.60',vol='0.16/0.4'),dict(src='1',snk='1',voh='0.6/1.10',vol='0.28/0.65'))
F['ti/lm5101a'] = dict(maker='Texas Instruments',family=LM,summary='{what} inputs, 118 V boot, 8 V lockout version, on-chip bootstrap diode',rows='',calc={**off27(6.9,.5,6.6,.4,7),**SUPPLY12},gaps=dict(dead_time_ns=NODEAD),pad='thermal pad, connected to VSS',
 parts={f'LM510{n}{g}{c}/NOPB':dict(what=f'{v["src"]} A half-bridge driver with {w}',pkg=k,pins=p,
         rows=lm51(5,5,6,7,7,8,dict(v,vdd='9//14',on='6/6.9/7.4',iq=('0.1/0.2','0.25/0.4')[n],toff=('20/45','22/56')[n],tr='8',vf='0.8/1',rd='1.0/1.65',hsneg='-5',apart='|~'))
         +on_delay(8,('/20/45','/26/56')[n],('/1/10','/4/10')[n])+f'\npulse_min_ns|8|/50/|1|input pulse that changes the output\ntheta_ja_K_W|6|/{t}/|1|{k}, board not stated')
  for n,w in ((0,'CMOS'),(1,'TTL')) for g,v,c,k,p,t in (
   ('A',A5,'M','D8','VDD HB HO HS HI LI VSS LO','170'),('A',A5,'MR','DDA8','VDD HB HO HS HI LI VSS LO','40'),('A',A5,'SD','DPR','VDD HB HO HS NC NC HI LI VSS LO','40'),
   ('B',B5,'MA','D8','VDD HB HO HS HI LI VSS LO','170'),('B',B5,'SD','DPR','VDD HB HO HS NC NC HI LI VSS LO','40'))})
F['ti/lm5101a']['parts'].update({'LM5101CMA/NOPB':dict(F['ti/lm5101a']['parts']['LM5101BMA/NOPB'],what='1 A half-bridge driver with TTL')})
F['ti/lm5101a']['parts']['LM5101CMA/NOPB']['rows'] += '\nsource_current_A|7|/1/|1|peak, output at 0 V, 12 V supply\nsink_current_A|7|/1/|1|peak, output at 12 V\nrout_high_ohm|7|/0.6/1.10|10|LO and HO, drop at 100 mA over the current\nrout_low_ohm|7|/0.28/0.65|10|LO and HO, drop at 100 mA over the current'


def gan(r,ab,ec,sw,v):
    """LM5113-Q1 and LMG1205: 5 V drivers of enhancement-mode GaN transistors."""
    return f"""supply_V|{r}|4.5//5.5|1|recommended operating conditions
supply_abs_max_V|{ab}|-0.3//7|1|VDD
uvlo_rising_V|{ec}|3.2/3.8/4.5|1|VDD
uvlo_hysteresis_V|{ec}|/0.2/|1|VDD
boot_uvlo_rising_V|{ec}|2.5/3.2/3.9|1|HB to HS
boot_uvlo_hysteresis_V|{ec}|/0.2/|1|HB to HS
quiescent_uA|{ec}|/{v['iq']}|1000|VDD, both inputs 0 V
boot_quiescent_uA|{ec}|/{v['ihb']}|1000|HB to HS, both inputs 0 V
boot_leakage_uA|{ec}|/{v['leak']}|1|HB to VSS, HS at {v['hs']} V
hs_max_V|{r}|-5//90|1|HS, recommended operating conditions
boot_supply_V|{r}|4//5.5|1|HB to HS
{v['clamp']}dvdt_immunity_V_ns|{r}|//50|1|highest slew rate allowed on HS
boot_diode_vf_V|{ec}|/{v['vf']}/1|1|on-chip bootstrap diode, 100 mA
boot_diode_ohm|{ec}|/1.85/{v['rd']}|1|on-chip bootstrap diode, dynamic, 100 mA
source_current_A|{v['o']}|/1.2/|1|peak, output at 0 V, 5 V supply
sink_current_A|{v['o']}|/5/|1|peak, output at 5 V
rout_high_ohm|{v['o']}|/0.21/0.31|10|LOH and HOH, drop at 100 mA over the current
rout_low_ohm|{v['o']}|/0.06/{v['vol']}|10|LOL and HOL, drop at 100 mA over the current
propagation_delay_off_ns|{sw}|/{v['toff']}|1|no load
propagation_delay_on_ns|{sw}|/{v['ton']}|1|no load
delay_matching_ns|{sw}|/1.5/8|1|between the low and the high side
rise_time_ns|{sw}|/7/|1|1 nF, 0.5 to 4.5 V
fall_time_ns|{sw}|/3.5/|1|1 nF, 4.5 to 0.5 V
switching_load_nF|{sw}|/1000/|0.001|load of the rise and fall times
channels_count|1|/2/|1|low side and high side|~
tj_max_C|{r}|-40//125|1|recommended operating junction temperature
tj_abs_max_C|{ab}|//150|1|absolute maximum"""


SUPPLY5 = {'switching_supply_V':(dict(typ=5),'VDD and HB to HS of the switching times, from the heading of the table','switching characteristics heading')}
F['ti/lm5113-q1'] = dict(maker='Texas Instruments',family='Texas Instruments LM5113, half-bridge driver for GaN transistors',summary='1.2 A source / 5 A sink half-bridge driver with split outputs for enhancement-mode GaN transistors, 100 V boot, 5 V supply, on-chip bootstrap diode, automotive',
 rows=gan(4,4,5,6,dict(o=6,vol='0.10',rd='3.60',vf='0.90',iq='0.07/0.1',ihb='0.08/0.1',leak='0.1/10',hs='90',toff='26.5/45',ton='28/45',clamp='boot_clamp_V|5|4.7/5.2/5.45|1|the on-chip clamp limits HB to HS to protect the gate of the upper transistor\n'))+'\n'+theta(4,'DPR','37.5','35.8','14.7','4.1'),
 calc={**off27(3.8,.2,3.2,.2,5),**SUPPLY5},gaps=dict(dead_time_ns=NODEAD),pad='thermal pad, connected to VSS',
 parts={'LM5113QDPRRQ1':dict(pkg='DPR',pins='VDD HB HOH HOL HS HI LI VSS LOL LOH')})
F['ti/lmg1205'] = dict(maker='Texas Instruments',family='Texas Instruments LMG1205, half-bridge driver for GaN transistors',summary='1.2 A source / 5 A sink half-bridge driver with split outputs for enhancement-mode GaN transistors, 100 V boot, 5 V supply, on-chip bootstrap diode',
 rows=gan(4,4,6,7,dict(o=7,vol='0.1',rd='3.6',vf='0.9',iq='0.09/0.12',ihb='0.10/0.12',leak='0.1/8',hs='80',toff='33.5/50',ton='35/50',clamp='boot_clamp_V|6|4.5/5/5.25|1|the on-chip clamp limits HB to HS to protect the gate of the upper transistor\n'))+'\n'+theta(4,'YFX','76.8','0.6','12.0'),
 calc={**off27(3.8,.2,3.2,.2,6),**SUPPLY5},gaps=dict(dead_time_ns=NODEAD),
 parts={'LMG1205YFXR':dict(pins='A1=LOL A2=VSS A3=VDD A4=LI B1=LOH B4=HI C1=HS C4=VDD D1=HOL D2=HOH D3=HB D4=HS',pkg=dict(name='DSBGA-12 (YFX0012)',body_mm=[1.73,1.88,.675],loc='p. 24 YFX0012 land pattern',numbers='0.4 0.225',
  lands_mm=[[r+c,rowgen.sig((int(c)-2.5)*.4,4),rowgen.sig(('ABCD'.index(r)-1.5)*.4,4),.225,.225] for r,c in ('A1','A2','A3','A4','B1','B4','C1','C4','D1','D2','D3','D4')]))})
F['ti/ucc27710'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2771x, 600 V half-bridge driver',summary='0.5 A source / 1.0 A sink half-bridge driver with interlock and dead time, 600 V, for an external bootstrap diode, TTL inputs',
 rows=F['ti/ucc27712']['rows']+"""
source_current_A|5|/0.5/|1|peak, output at 0 V, pulse below 10 us
sink_current_A|5|/1.0/|1|peak, output at 15 V, pulse below 10 us
rout_high_ohm|5|/10/18|1|20 mA
rout_low_ohm|5|/3.0/5.5|1|20 mA
propagation_delay_on_ns|6|100/140/190|1|without the dead time
propagation_delay_off_ns|6|100/140/190|1|
delay_matching_ns|6|/8/30|1|turn-off of LO and HO
rise_time_ns|6|/35/75|1|1 nF, 10 to 90 %
fall_time_ns|6|/16/35|1|1 nF, 90 to 10 %
dead_time_ns|6|95/150/200|1|internal, fixed
pulse_min_ns|6|/40/60|1|on pulse""",
 gaps=F['ti/ucc27712']['gaps'],parts={'UCC27710DR':dict(pkg='D8',pins='VDD HI LI COM LO HS HO HB')})


def lm21(slew,v):
    """LM2005 to LM2105, 107 V. v: thresholds of the 5 V or the 8 V version, delay page."""
    return f"""supply_V|4|{v['vdd']}/12/18|1|recommended operating conditions
supply_abs_max_V|4|-0.3//19.5|1|GVDD
uvlo_rising_V|5|/{v['on']}|1|GVDD, -40 to 125 C
uvlo_falling_V|5|{v['off']}/|1|GVDD, -40 to 125 C
boot_uvlo_rising_V|5|/{v['bon']}|1|BST to SH, -40 to 125 C
boot_uvlo_falling_V|5|{v['boff']}/|1|BST to SH, -40 to 125 C
quiescent_uA|5|/430/|1|GVDD, outputs off
boot_quiescent_uA|5|/{v['ihb']}/|1|BST to SH, outputs off
boot_leakage_uA|5|/33.3/|1|BST to GND, SH and BST at 95 V
hs_abs_max_V|4|-1//95|1|SH, DC
boot_abs_max_V|4|//107|1|BST to GND
dvdt_immunity_V_ns|4|//{slew}|1|highest slew rate allowed on SH
input_high_V|5|/1.45/2|1|
input_low_V|5|0.8/{v.get('vil','1.3')}/|1|
source_current_A|5|/0.5/|1|peak, output at 0 V, 12 V supply; not tested in production
sink_current_A|5|/0.8/|1|peak, output at 12 V; not tested in production
rout_high_ohm|5|/0.8/|10|GL and GH, drop at 100 mA over the current
rout_low_ohm|5|/0.25/|10|GL and GH, drop at 100 mA over the current
propagation_delay_off_ns|6|/115/|1|no load, 50 % of the input to 90 % of the output
rise_time_ns|6|/28/|1|1 nF; the span of the edge is not stated
fall_time_ns|6|/18/|1|1 nF; the span of the edge is not stated
switching_load_nF|6|/1000/|0.001|load of the rise and fall times
channels_count|1|/2/|1|low side and high side|~
tj_max_C|4|-40//125|1|recommended operating junction temperature"""


V21 = {5:dict(vdd='5',on='4.6/4.8',off='4/4.3',bon='4.25/4.7',boff='3.4/4',ihb='130'),8:dict(vdd='9',on='8.15/8.75',off='6.75/7.7',bon='7.6/8.5',boff='6.25/7.15',ihb='150')}
D21 = '\nboot_diode_vf_V|5|/2.1/|1|on-chip bootstrap diode, 100 mA\nboot_diode_ohm|5|/12.5/|1|on-chip bootstrap diode, dynamic, 80 to 100 mA'
ON21 = '\npropagation_delay_on_ns|6|/115/|1|no load, 50 % of the input to 10 % of the output\ndelay_matching_ns|6|//30|1|between GL and GH, turn-on and turn-off'
P21 = 'GVDD INH INL GND GL SH GH BST'
L21 = 'Texas Instruments LM21xx, 107 V half-bridge driver'
BOOT21 = 'BST to SH: the sheet gives only the lowest voltage, SH + {} V; the highest is the rating of 19.5 V.'
for file,uv,slew,diode,what in (('lm2105',5,'2',D21,'5 V lockout version, on-chip bootstrap diode'),('lm2101',8,'50','','8 V lockout version, for an external bootstrap diode'),('lm2005',8,'2',D21,'8 V lockout version, on-chip bootstrap diode')):
    F['ti/'+file] = dict(maker='Texas Instruments',family=L21,summary=f'0.5 A source / 0.8 A sink half-bridge driver, 107 V boot, {what}, TTL inputs',rows=lm21(slew,V21[uv])+diode+ON21,calc={**SUPPLY12,**HS21},
     gaps=dict(dead_time_ns=NODEAD,boot_supply_V=BOOT21.format({5:'5.0',8:'9'}[uv])),pad='thermal pad, connected to GND',
     parts={file.upper()+'DR':dict(pkg='D8',pins=P21,rows=theta(4,'D','133.2','75.2','76.7')),file.upper()+'DSGR':dict(pkg='DSG',pins=P21,rows=theta(4,'DSG','78.2','97.7','44.6')+'\ntheta_jc_bot_K_W|5|/9.9/|1|DSG')})
F['ti/lm2103'] = dict(maker='Texas Instruments',family=L21,summary='0.5 A source / 0.8 A sink half-bridge driver with inverted low-side input, interlock and dead time, 107 V boot, 8 V lockout version, for an external bootstrap diode',
 rows=lm21('50',dict(V21[8],vil='1.35'))+'\npropagation_delay_on_ns|6|/115/|1|no load, 50 % of the input to 10 % of the output\ndead_time_ns|6|/475/|1|internal, fixed\n'+theta(4,'D','133.2','75.2','76.7'),calc={**SUPPLY12,**HS21},
 gaps=dict(NOMATCH,boot_supply_V=BOOT21.format('9')),parts={'LM2103DR':dict(pkg='D8',pins='GVDD INH INL GND GL SH GH BST')})
F['ti/lm2104'] = dict(maker='Texas Instruments',family=L21,summary='0.5 A source / 0.8 A sink half-bridge driver with one input, shutdown and dead time, 107 V boot, 8 V lockout version, for an external bootstrap diode',
 rows=lm21('50',V21[8])+'\npropagation_delay_on_ns|6|/600/|1|no load, 50 % of the input to 10 % of the output; includes the dead time\ndead_time_ns|6|/475/|1|internal, fixed\n'+theta(4,'D','133.2','75.2','76.7'),calc={**SUPPLY12,**HS21},
 gaps=dict(NOMATCH,boot_supply_V=BOOT21.format('9')),parts={'LM2104DR':dict(pkg='D8',pins='GVDD IN SD GND GL SH GH BST')})

# --- low side, Texas Instruments, more
F['ti/lm5114'] = dict(ambiguities=[('document','tj_max_C','The recommended operating conditions on page 4 print a lowest junction temperature of 40 C, page 1 and the table on page 5 a range of -40 to 125 C.','-40 C; the minus sign is missing on page 4')],maker='Texas Instruments',family='Texas Instruments LM5114, low-side driver',summary='single 1.3 A source / 7.6 A sink low-side gate driver with split outputs, {what} inputs, 4 to 12.6 V',
 rows="""supply_V|4|4//12.6|1|recommended operating conditions
supply_abs_max_V|4|-0.3//14|1|VDD
uvlo_rising_V|5|3.25/3.6/4.00|1|-40 to 125 C
uvlo_hysteresis_V|5|/0.4/|1|
quiescent_uA|5|/0.95/1.9|1000|IN and INB at VDD|~
source_current_A|6|||
sink_current_A|5|/7.6/|1|N_OUT, peak, 10 nF
source_current_A|5|/1.3/|1|P_OUT, peak, 10 nF
rout_high_ohm|5|/2.00/3.00|1|P_OUT, SOT-23, VDD 10 V, 50 mA, 25 C; 2.85 typ at 125 C
rout_low_ohm|5|/0.23/0.26|1|N_OUT, SOT-23, VDD 10 V, 100 mA, 25 C; 0.38 typ at 125 C
rise_time_ns|6|/8/|1|VDD 10 V, 1 nF; 82 typ at 10 nF; the span of the edge is not stated
fall_time_ns|6|/3.2/|1|VDD 10 V, 1 nF; 12.5 typ at 10 nF; the span of the edge is not stated
switching_load_nF|6|/1000/|0.001|load of the rise, fall and delay times
switching_supply_V|6|/10/|1|VDD of the rise, fall and delay times|~
channels_count|1|/1/|1|one output, split into P_OUT and N_OUT|~
tj_max_C|5|-40//125|1|operating junction temperature range of the table
tj_abs_max_C|4|//150|1|absolute maximum
"""+theta(4,'DBV','108.1','54.2','24.9'),calc=less(3.6,.4,5),
 parts={'LM5114AMF/NOPB':dict(what='CMOS',pkg='DBV6',pins='VDD P_OUT N_OUT VSS INB IN',rows='propagation_delay_on_ns|6|5/12/30|1|VDD 10 V, 1 nF|~\npropagation_delay_off_ns|6|5/12/30|1|VDD 10 V, 1 nF|~'),
        'LM5114BMF/NOPB':dict(what='TTL',pkg='DBV6',pins='VDD P_OUT N_OUT VSS INB IN',rows='propagation_delay_on_ns|6|6/12/25|1|VDD 10 V, 1 nF|~\npropagation_delay_off_ns|6|6/12/25|1|VDD 10 V, 1 nF|~')})
F['ti/ucc27611'] = dict(maker='Texas Instruments',family='Texas Instruments UCC27611, low-side driver for GaN transistors',summary='single 4 A source / 6 A sink low-side gate driver with split outputs and a 5 V regulated output stage for GaN transistors, 4 to 18 V',
 rows="""supply_V|4|4/12/18|1|recommended operating conditions
supply_abs_max_V|3|-0.3//20|1|VDD
input_abs_max_V|3|-0.3//20|1|IN+, IN-
uvlo_rising_V|5|3.55/3.8/4.15|1|
uvlo_falling_V|5|3.3/3.55/3.9|1|
gate_supply_V|5|4.75/5/5.15|1|VREF, on-chip regulator of the output stage
input_high_V|5|1.85/2.05/2.25|1|IN+
input_low_V|5|0.9/1.1/1.3|1|IN+
source_current_A|5|/4/|1|OUTH, peak, 0.22 uF, 1 kHz; by design
sink_current_A|5|/6/|1|OUTL, peak, 0.22 uF, 1 kHz; by design
rout_high_ohm|5|/1/2|1|OUTH, 25 C, 25 to 50 mA; the maximum at 50 mA, -40 to 140 C|~
rout_low_ohm|5|/0.35/1.5|1|OUTL, 25 C, 25 to 50 mA; the maximum at 50 mA, -40 to 140 C|~
rise_time_ns|5|/5/|1|1 nF; the span of the edge is not stated
fall_time_ns|5|/5/|1|1 nF; the span of the edge is not stated
propagation_delay_on_ns|5|/14/25|1|1 nF
propagation_delay_off_ns|5|/14/25|1|1 nF
switching_load_nF|5|/1/|1|load of the rise, fall and delay times
switching_supply_V|5|/12/|1|VDD of the switching times; the output swings to VREF|~
channels_count|1|/1/|1|one output, split into OUTH and OUTL|~
tj_max_C|4|-40//140|1|recommended operating junction temperature
tj_abs_max_C|3|-40//150|1|absolute maximum
"""+theta(4,'DRV','80.3','11.9','49.7','18.8'),gaps=dict(quiescent_uA='The table gives only the current at start-up, with VDD 3 V.'),
 pad='GND PAD',parts={'UCC27611DRVR':dict(pkg='DRV',pins='VDD IN- IN+ OUTL OUTH VREF')})
F['ti/ucc27614'] = dict(maker='Texas Instruments',family='Texas Instruments UCC2761x, low-side driver',summary='single 10 A low-side gate driver, inputs that stand -10 V, 4.5 to 26 V',
 rows="""supply_V|4|4.5/12/26|1|recommended operating conditions
supply_abs_max_V|4|-0.3//30|1|VDD
input_abs_max_V|4|-10//30|1|
uvlo_rising_V|5|3.8/4.1/4.4|1|
uvlo_falling_V|5|3.5/3.8/4.1|1|
quiescent_uA|5|/0.71/1.0|1000|inputs 0 V, enabled; 0.64 typ with the input high
startup_uA|5|/305/500|1|VDD 3.4 V
input_high_V|5|1.8/2/2.3|1|
input_low_V|5|0.8/1/1.2|1|
source_current_A|5|/10/|1|peak, 0.1 uF, 1 kHz; not tested in production
sink_current_A|5|/10/|1|peak, 0.1 uF, 1 kHz; not tested in production
rout_high_ohm|5|/2.5/4.5|1|50 mA; P-channel part of the pull-up
rout_low_ohm|5|/0.34/0.55|1|50 mA
rise_time_ns|6|/4.5/6|1|1.8 nF, 20 to 80 %
fall_time_ns|6|/4/5.5|1|1.8 nF, 90 to 10 %
propagation_delay_on_ns|6|/17.5/27|1|1.8 nF, input threshold to 10 % of the output, TJ 125 C
propagation_delay_off_ns|6|/17.5/27|1|1.8 nF, input threshold to 90 % of the output, TJ 125 C
pulse_min_ns|6|/9/15|1|1.8 nF, output above 1.5 V
switching_load_nF|6|/1.8/|1|load of the rise, fall and delay times
switching_supply_V|6|/12/|1|VDD of the rise, fall and delay times|~
channels_count|1|/1/|1|one output on two pins|~
tj_max_C|4|-40//150|1|recommended operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum""",notes=[PMOS],pad='thermal pad, to connect to GND',
 parts={'UCC27614DR':dict(pkg='D8',pins='VDD IN EN GND GND OUT OUT VDD',rows=theta(4,'D','126.4','67.0','69.9')),
        'UCC27614DSGR':dict(pkg='DSG',pins='IN+ GND GND OUT OUT VDD VDD IN-',rows=theta(4,'DSG','67.9','81.1','33.4','12.2'))})
F['ti/lm5110'] = dict(maker='Texas Instruments',family='Texas Instruments LM511x, low-side driver',summary='dual 3 A source / 5 A sink {what} low-side gate driver with shutdown and a separate input reference, 3.5 to 14 V',
 rows="""supply_V|4|3.5//14|1|VCC to VEE, recommended operating conditions
supply_abs_max_V|4|-0.3//15|1|VCC to VEE
uvlo_rising_V|5|2.3/2.9/3.5|1|VCC to IN_REF
uvlo_hysteresis_V|5|/230/|0.001|
input_high_V|5|2.2//|1|
input_low_V|5|//0.8|1|
source_current_A|5|/3/|1|peak, output at half the supply, 200 ns
sink_current_A|5|/5/|1|peak, output at half the supply, 200 ns
rout_high_ohm|5|/30/50|1|10 mA; the MOS part of the output alone
rout_low_ohm|5|/1.4/2.5|1|10 mA; the MOS part of the output alone
rise_time_ns|5|/14/25|1|2 nF; the span of the edge is not stated
fall_time_ns|5|/12/25|1|2 nF; the span of the edge is not stated
propagation_delay_on_ns|5|/25/40|1|2 nF
propagation_delay_off_ns|5|/25/40|1|2 nF
switching_load_nF|5|/2/|1|load of the rise, fall and delay times
switching_supply_V|5|/12/|1|VCC of the switching times|~
shutdown_uA|5|/18/25|1|nSHDN 0 V
channels_count|1|/2/|1|outputs OUT_A and OUT_B|~
tj_max_C|4|-40//126|1|recommended operating junction temperature
tj_abs_max_C|4|//150|1|absolute maximum|~
"""+theta(4,'D','114','56.6','55.2'),calc=less(2.9,.23,5),gaps=NOMATCH,notes=['The output is a MOS pair in parallel with a bipolar pair: rout_high_ohm and rout_low_ohm hold near the rails, the bipolar pair gives the peak current.'],
 parts={f'LM5110-{n}M/NOPB':dict(printed=f'LM5110-{n}M',what=w,pkg='D8',pins='IN_REF IN_A VEE IN_B OUT_B VCC OUT_A SHDN',rows=f'quiescent_uA|5|/1/2|1000|{c}|~')
        for n,w,c in ((1,'non-inverting','both inputs 0 V'),(2,'inverting','both inputs at VCC'),(3,'inverting (A) and non-inverting (B)','IN_A at VCC, IN_B 0 V'))})

# --- isolated, Texas Instruments
def iso(p,v):
    """Pages p = operating conditions, ratings, supplies, output, dead time, switching, isolation, CMTI."""
    return f"""supply_V|{p['r']}|{v['vdd']}|1|VDD to VSS, output side, recommended operating conditions
supply_abs_max_V|{p['ab']}|{v.get('vlo','-0.3')}//{v['vabs']}|1|VDD to VSS, output side
input_supply_V|{p['r']}|{v['vcci']}|1|VCCI, input side, recommended operating conditions
uvlo_rising_V|{p['s']}|{v['on']}|1|VDD
uvlo_falling_V|{p['s']}|{v['off']}|1|VDD
input_uvlo_rising_V|{p['s']}|2.55/2.7/2.85|1|VCCI
input_uvlo_falling_V|{p['s']}|2.35/2.5/2.65|1|VCCI
quiescent_uA|{p['s']}|/{v['iq']}|1000|VDD, one channel, input 0 V
input_quiescent_uA|{p['s']}|/{v['iqi']}|1000|VCCI, inputs 0 V
input_high_V|{p['s']}|{v['vih']}|1|
input_low_V|{p['s']}|{v['vil']}|1|
source_current_A|{p['o']}|{v.get('src','/4/')}|1|peak, bench measurement, 1 kHz
sink_current_A|{p['o']}|{v.get('snk','/6/')}|1|peak, bench measurement, 1 kHz
rout_high_ohm|{p.get('oh',p['o'])}|/5/|1|{v['io']}; P-channel part of the pull-up
rout_low_ohm|{p.get('oh',p['o'])}|/{v.get('rol','0.55/')}|1|{v['io']}
propagation_delay_on_ns|{p['sw']}|{v['tpd']}|1|no load
propagation_delay_off_ns|{p['sw']}|{v['tpd']}|1|no load
rise_time_ns|{p['sw']}|/{v['tr']}|1|1.8 nF{v.get('edge',', 20 to 80 %')}
fall_time_ns|{p['sw']}|/{v['tf']}|1|1.8 nF{v.get('edgef',', 90 to 10 %')}
switching_load_nF|{p['sw']}|/1.8/|1|load of the rise and fall times
switching_supply_V|{p['sw']}|/12/|1|VDD of the rise and fall times|~
dvdt_immunity_V_ns|{p['cm']}|{v.get('cmti','125')}//|1|common-mode transient immunity
isolation_kV|{p['i']}|/{v['iso']}/|0.001|rms, 60 s, UL 1577
isolation_working_V|{p.get('iw',p['i'])}|/{v['work']}/|1|rms, sine wave
isolation_surge_kV|{p.get('iw',p['i'])}|/{v['surge']}/|0.001|peak
creepage_mm|{p.get('iw',p['i'])}|{v['cr']}//|1|clearance and creepage of the package; the land pattern may give less
channels_count|1|/{v.get('n',2)}/|1|isolated outputs|~
tj_max_C|{p['r']}|-40//{v.get('tj','150')}|1|recommended operating junction temperature
tj_abs_max_C|{p['ab']}|-40//150|1|absolute maximum"""


U5,U8 = dict(vdd='6.5//25',on='5.7/6.0/6.3',off='5.4/5.7/6.0'),dict(vdd='9.2//25',on='7.7/8.5/8.9',off='7.2/7.9/8.4')
ISO = 'Texas Instruments UCC21xxx, isolated dual driver'
ISOPIN = 'INA INB VCCI GND {} {} NC VCCI VSSB OUTB VDDB NC NC VSSA OUTA VDDA'
DT520 = 'dead_time_ns|{}|80/100/120|1|RDT 10 k; none with DT tied to VCCI, 500 typ at 50 k'
SKEW = 'delay_matching_ns|{}|//{}|1|between the channels, TJ -10 to 150 C{}'
NOHB = 'Each channel is isolated from the other and from the input, so either can be the high side.'
V520 = dict(vabs='30',vcci='3//18',iq='1.0/2.5',iqi='1.4/2.0',vih='1.2/1.8/2',vil='0.8/1/1.2',io='10 mA',tpd='26/33/45',tr='6/16',tf='7/12',iso='5700',work='1500',surge='10000',cr='8')
P520 = dict(r=5,ab=5,s=8,o=9,sw=9,i=7,cm=9)
DT520E = {'dead_time':('dead_time_ns = 10*rdt_kohm','p. 9 dead time and overlap programming','20 k gives 200 ns, 50 k 500 ns, the typical values of the table')}
F['ti/ucc21520'] = dict(maker='Texas Instruments',family=ISO,summary='isolated dual 4 A source / 6 A sink gate driver with programmable dead time, 5.7 kV rms, {what} V lockout version',rows=iso(P520,dict(V520,**U8))+'\n'+DT520.format(9)+'\n'+SKEW.format(9,5,'')+'\npulse_min_ns|9|//20|1|\n'+theta(5,'DW','69.8','33.1','36.9'),
 notes=[PMOS,NOHB],equations=DT520E,parts={'UCC21520DWR':dict(what='8',pkg='DW16',pins=ISOPIN.format('DISABLE','DT')),'UCC21520ADWR':dict(what='5',pkg='DW16',pins=ISOPIN.format('DISABLE','DT'),rows='\n'.join(iso(P520,dict(V520,**U5)).split('\n')[:5]))})
V540 = dict(V520,iqi='1.5/2.0',tr='5/16',tf='6/12',edge='; the span of the edge is a figure',edgef='; the span of the edge is a figure',work='1000')
P540 = dict(r=6,ab=6,s=10,o=10,sw=11,i=8,iw=7,cm=12)
F['ti/ucc21540'] = dict(maker='Texas Instruments',family=ISO,summary='isolated dual {what}, 5.7 kV rms, {uv} V lockout version',rows='',notes=[PMOS,NOHB],parts={})
for name,uv,what,dt,extra in (('UCC21540','8','4 A source / 6 A sink gate driver with programmable dead time',1,{}),('UCC21540A','5','4 A source / 6 A sink gate driver with programmable dead time',1,{}),
  ('UCC21541','8','1.5 A source / 2.5 A sink gate driver with programmable dead time',1,dict(src='1/1.5/',snk='1.5/2.5/',rol='1.3/2.6',tr='8/20',tf='9/15')),('UCC21542','8','4 A source / 6 A sink gate driver without dead time',0,{}),('UCC21542A','5','4 A source / 6 A sink gate driver without dead time',0,{})):
    for c,k,t in (('DWR','DW16',('69.8','33.1','36.9')),('DWKR','DWK',('74.1','34.1','32.8'))):
        if (name,c) in (('UCC21541','DWKR'),('UCC21542A','DWR')):
            continue
        pins = ISOPIN.format('DIS','DT' if dt else 'NC')
        if k=='DWK':
            pins = pins.replace('VDDB NC NC VSSA','VDDB - - VSSA')
        F['ti/ucc21540']['parts'][name+c] = dict(what=what+f', 5.7 kV rms, {uv} V lockout version',pkg=k,pins=pins,rows=iso(P540,dict(V540,**{'8':U8,'5':U5}[uv],**extra))+'\n'+(DT520.format(11)+'\n' if dt else '')+SKEW.format(11,5,'')+'\npulse_min_ns|11|//20|1|\n'+theta(7,k,*t),
          equations={'dead_time':('dead_time_ns = 10*rdt_kohm','p. 11 dead time and overlap programming','20 k gives 200 ns, 50 k 500 ns, the typical values of the table')} if dt else {})
F['ti/ucc21540']['summary'] = 'isolated dual {what}'
V222 = dict(V520,vcci='3.0//5.5',iq='1.2/2',iqi='1.4/2',vih='/2/2.3',vil='0.8/1/',io='50 mA',tr='8/',tf='8/',edgef=', 90 to 10 %',iso='3000',work='850',surge='6500',cr='4')
SO16 = dict(name='SOIC-16 (D0016A)',body_mm=[9.9,3.9,1.75],loc='p. 47 D (R-PDSO-G16) outline drawing',nolands='the data sheet prints an outline drawing but no land pattern')
for file,vers in (('ucc21222',{'UCC21222DR':U8}),('ucc21330',{'UCC21330ADR':U5,'UCC21330BDR':U8,'UCC21330CDR':dict(vdd='13.5//25',on='11.7/12.5/13.3',off='10.7/11.5/12.3')})):
    F['ti/'+file] = dict(maker='Texas Instruments',family=ISO,summary='isolated dual 4 A source / 6 A sink gate driver with programmable dead time, 3 kV rms, {what} V lockout version',rows='',notes=[PMOS,NOHB],
     equations={'dead_time':('dead_time_ns = 8.6*rdt_kohm+13','p. 9 dead time and overlap programming','10 k gives 99 ns, 20 k 185 ns, 50 k 443 ns, the typical values of the table')},
     parts={m:dict(what={'6.5':'5','9.2':'8','13':'12'}[u['vdd'].split('//')[0].replace('13.5','13')],pkg=SO16,pins=ISOPIN.format('DIS','DT'),
       rows=iso(dict(r=4,ab=4,s=8,o=8,oh=8 if file=='ucc21222' else 9,sw=9,i=6,cm=9),dict(V222,**u))+'\ndead_time_ns|9|86/99/112|1|RDT 10 k; none with DT open\n'+SKEW.format(9,5,'')+'\npulse_min_ns|9|4/12/30|1|\n'+theta(4,'D','80.2','36.6','45')) for m,u in vers.items()})
F['ti/ucc5304'] = dict(maker='Texas Instruments',family='Texas Instruments UCC53xx, isolated single driver',summary='isolated single 4 A source / 6 A sink gate driver, 5 kV rms, 5 V lockout version',
 rows=iso(dict(r=4,ab=4,s=8,o=8,sw=9,i=6,cm=9),dict(V520,vdd='6.0//18',vlo='-0.5',vabs='20',vcci='3//5.5',on='5.0/5.5/5.9',off='4.7/5.2/5.6',iq='1.0/1.8',iqi='1.5/2.0',vih='1.6/1.8/2',vil='0.8/1/1.25',tpd='/28/40',tr='5/16',tf='6/12',
  edge='; the span of the edge is a figure',edgef='; the span of the edge is a figure',cmti='100',iso='5000',work='1060',surge='8000',cr='8.5',n=1,tj='130'))+'\npulse_min_ns|9|/10/20|1|\n'+theta(5,'DWV','108.5','52.0','58.6'),
 notes=[PMOS],parts={'UCC5304DWVR':dict(pkg='DWV',pins='IN VCCI VCCI GND VSS VSS OUT VDD')})


def iso53(v,i):
    return f"""supply_V|6|{v['vcc']}//33|1|VCC2 to VEE2, output side, recommended operating conditions
supply_abs_max_V|6|-0.3//35|1|VCC2 to VEE2, output side
input_supply_V|6|3//15|1|VCC1, input side, recommended operating conditions
uvlo_rising_V|11|{v['on']}|1|VCC2
uvlo_falling_V|11|{v['off']}|1|VCC2
input_uvlo_rising_V|11|/2.6/2.8|1|VCC1
input_uvlo_falling_V|11|2.4/2.5/|1|VCC1
quiescent_uA|11|/1.1/1.8|1000|VCC2
input_quiescent_uA|11|/1.67/2.4|1000|VCC1
source_current_A|12|{v['src']}/|1|peak
sink_current_A|12|{v['snk']}/|1|peak
rout_high_ohm|11|/100/240|0.05|drop at 20 mA over the current
rout_low_ohm|11|/{v['vol']}|0.05|drop at 20 mA over the current
propagation_delay_on_ns|13|/{v['ton']}|1|100 pF
propagation_delay_off_ns|13|/{v['toff']}|1|100 pF
rise_time_ns|13|/{v['tr']}|1|1 nF; the span of the edge is a figure
fall_time_ns|13|/{v['tf']}|1|1 nF; the span of the edge is a figure
switching_load_nF|13|/1/|1|load of the rise and fall times
switching_supply_V|13|/15/|1|VCC2 of the switching times|~
dvdt_immunity_V_ns|13|100/120/|1|common-mode transient immunity
channels_count|1|/1/|1|one isolated output|~
tj_abs_max_C|6|-40//150|1|absolute maximum
"""+{'D':"""isolation_kV|8|/3000/|0.001|rms, 60 s, UL 1577
isolation_working_V|8|/700/|1|rms, sine wave
isolation_surge_kV|8|/4242/|0.001|peak
creepage_mm|8|4//|1|clearance and creepage of the package
"""+theta(7,'D','109.5','43.1','51.2'),'DWV':"""isolation_kV|9|/5000/|0.001|rms, 60 s, UL 1577
isolation_working_V|9|/1500/|1|rms, sine wave
isolation_surge_kV|9|/8000/|0.001|peak
creepage_mm|9|8.5//|1|clearance and creepage of the package
"""+theta(7,'DWV','119.8','64.1','65.4')}[i]


U12,U8S = dict(vcc='13.2',on='/12/13',off='10.3/11/'),dict(vcc='9.5',on='/8.7/9.4',off='7.3/8.0/')
S53 = {'10M':dict(U12,src='2.4/4.3',snk='1.1/2.2',vol='17/26',ton='60/75',toff='60/75',tr='12/28',tf='10/26'),'20':dict(U12,src='2.4/4.3',snk='2.2/4.4',vol='9.4/13',ton='60/72',toff='60/75',tr='12/28',tf='10/25'),
       '50M':dict(U12,src='5/10',snk='5/10',vol='5/7',ton='65/100',toff='65/100',tr='10/26',tf='10/22'),'50S':dict(U8S,src='5/8.5',snk='5/10',vol='5/7',ton='65/100',toff='65/100',tr='10/26',tf='10/22'),
       '90':dict(U12,src='10/17',snk='10/17',vol='2/3',ton='65/100',toff='65/100',tr='10/26',tf='10/22')}
VAR53 = {'S':('split outputs','VCC1 IN+ IN- GND1 VCC2 OUTH OUTL VEE2'),'M':('Miller clamp','VCC1 IN+ IN- GND1 VCC2 OUT CLAMP VEE2'),'E':('lockout referred to GND2 for a negative supply','VCC1 IN+ IN- GND1 VCC2 OUT GND2 VEE2')}
F['ti/ucc5350'] = dict(maker='Texas Instruments',family='Texas Instruments UCC53x0, isolated single driver',summary='isolated single gate driver, {what}',rows='',gaps=dict(tj_max_C='The operating range is given for the ambient, -40 to 125 C; the junction has an absolute maximum of 150 C.'),
 notes=['rout_high_ohm is the drop at 20 mA over the current: near the rail only the P-channel part of the pull-up conducts, and the peak current shows the whole of it.'],
 parts={f'UCC53{m}{p}':dict(what=f'{S53[k]["src"].split("/")[1]} A source / {S53[k]["snk"].split("/")[1]} A sink, {VAR53[m[2]][0]}, {iso_} kV rms, {uv} V lockout version',pkg={'DR':'D8','DWVR':'DWV'}[p],pins=VAR53[m[2]][1],rows=iso53(S53[k],p[:-1]))
  for m,k,p,iso_,uv in (('10MC','10M','DR','3',12),('10MC','10M','DWVR','5',12),('20SC','20','DR','3',12),('20SC','20','DWVR','5',12),('20EC','20','DR','3',12),('50MC','50M','DR','3',12),('50MC','50M','DWVR','5',12),
   ('50SB','50S','DR','3',8),('90SC','90','DR','3',12),('90EC','90','DR','3',12),('90EC','90','DWVR','5',12))})
F['ti/ucc23513'] = dict(maker='Texas Instruments',family='Texas Instruments UCC235xx, isolated single driver with an opto-compatible input',summary='isolated single 4.5 A source / 5.3 A sink gate driver with an opto-compatible input, 5.7 kV rms, {what} V lockout version',
 rows="""supply_abs_max_V|4|-0.3//35|1|VCC to VEE
input_current_mA|4|7//16|1|forward current of the input for the on state
input_threshold_mA|7|1.5/2.8/4|1|forward current that turns the output on
input_vf_V|7|1.8/2.1/2.4|1|10 mA
quiescent_uA|7|//2.2|1000|output high; 2 mA with it low
source_current_A|7|3/4.5/|1|peak, VCC 15 V, 0.18 uF
sink_current_A|7|3.5/5.3/|1|peak, VCC 15 V, 0.18 uF
rout_high_ohm|7|0.07/0.18/0.36|50|drop at 20 mA over the current
rise_time_ns|7|//28|1|1 nF; the span of the edge is a figure
fall_time_ns|7|//25|1|1 nF; the span of the edge is a figure
propagation_delay_on_ns|7|/70/105|1|1 nF, VCC 15 V
propagation_delay_off_ns|7|/70/105|1|1 nF, VCC 15 V
switching_load_nF|7|/1/|1|load of the switching times
switching_supply_V|7|/15/|1|VCC of the delays|~
dvdt_immunity_V_ns|8|150//|1|common-mode transient immunity, 25 C
isolation_kV|6|/5700/|0.001|rms, 60 s, UL 1577
isolation_working_V|5|/1500/|1|rms, sine wave
isolation_surge_kV|5|/8000/|0.001|peak
creepage_mm|5|8.5//|1|clearance and creepage of the package
channels_count|1|/1/|1|one isolated output|~
tj_max_C|4|-40//150|1|recommended operating junction temperature
tj_abs_max_C|4|-40//150|1|absolute maximum
"""+theta(5,'DWY','126','66.1','62.8'),gaps=dict(input_supply_V='The input is a diode: it needs no supply.',rout_low_ohm='The drop at 20 mA, 25 mV, is printed as a limit, not as a typical value.'),
 parts={'UCC23513DWYR':dict(what='12',pkg='DWY',pins='ANODE NC CATHODE VEE VOUT VCC',rows='supply_V|4|14//33|1|recommended operating conditions\nuvlo_rising_V|7|11/12.5/13.5|1|\nuvlo_falling_V|7|10/11.5/12.5|1|'),
        'UCC23513BDWYR':dict(what='8',pkg='DWY',pins='ANODE NC CATHODE VEE VOUT VCC',rows='supply_V|4|10//33|1|recommended operating conditions\nuvlo_rising_V|7|7.8/8.5/9.2|1|\nuvlo_falling_V|7|7.05/7.75/8.45|1|')})


# --- onsemi
def so8on(page):
    return dict(name='SOIC-8 (CASE 751-07)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.5,1.27,1.52,.6),numbers='1.52 7.0 4.0 0.6 1.270',loc=f'p. {page} CASE 751-07 soldering footprint')


SOEG = dict(name='SOIC-8 (CASE 751EG)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.6,1.27,1.75,.65))


def hv(p,v):
    """600 V class half-bridge drivers of onsemi. Pages p = ratings r, limits l, table t, times d."""
    return f"""supply_V|{p.get('sp',p['l'])}|{v['vcc']}|1|{v.get('scond','recommended operating conditions')}
supply_abs_max_V|{p['r']}|-0.3//{v['abs']}|1|VCC
uvlo_rising_V|{p['t']}|{v['on']}|1|VCC
{'uvlo_falling_V|'+str(p['t'])+'|'+v['off']+'|1|VCC' if 'off' in v else ''}
boot_uvlo_rising_V|{p['t']}|{v.get('bon',v['on'])}|1|boot to bridge
{'boot_uvlo_falling_V|'+str(p['t'])+'|'+v.get('boff',v['off'])+'|1|boot to bridge' if 'off' in v else ''}
quiescent_uA|{p['t']}|{v['iq']}|{v.get('ma',1)}|VCC, both inputs low
boot_quiescent_uA|{p['t']}|{v['ihb']}|{v.get('ma',1)}|boot to bridge, both inputs low
boot_leakage_uA|{p['t']}|{v['leak']}|1|boot and bridge at {v.get('hvtest','600')} V
hs_max_V|{p['l']}|{v['hs']}|1|bridge pin, {v.get('hscond','recommended operating conditions')}
{v.get('boot','')}
dvdt_immunity_V_ns|{p['r']}|//50|1|slew rate allowed on the bridge pin
{'input_high_V|'+str(p['t'])+'|'+v['vih']+'|1|' if 'vih' in v else ''}
{'input_low_V|'+str(p['t'])+'|'+v['vil']+'|1|' if 'vil' in v else ''}
source_current_A|{p.get('o',p['t'])}|{v['src']}|{v.get('ima',1)}|peak, output at 0 V{v.get('pw',', pulse of 10 us')}
sink_current_A|{p.get('o',p['t'])}|{v['snk']}|{v.get('ima',1)}|peak, output at the supply{v.get('pw',', pulse of 10 us')}
{v['rout']}
propagation_delay_on_ns|{p['d']}|{v['ton']}|1|{v.get('dcond','1 nF, bridge at 0 V')}
propagation_delay_off_ns|{p['d']}|{v['toff']}|1|{v.get('dcond','1 nF, bridge at 0 V')}
delay_matching_ns|{p['d']}|{v['match']}|1|between the high and the low side, 25 C
rise_time_ns|{p.get('e',p['d'])}|{v['tr']}|1|1 nF{v.get('span',', 10 to 90 %')}
fall_time_ns|{p.get('e',p['d'])}|{v['tf']}|1|1 nF{v.get('spanf',', 90 to 10 %')}
switching_load_nF|{p.get('e',p['d'])}|/{v.get('cl','1')}/|{v.get('clf',1)}|load of the switching times
switching_supply_V|{p.get('e',p['t'])}|/{v.get('vt','15')}/|1|VCC and boot to bridge of the tables|~
channels_count|{p.get('c',1)}|/{v.get('n','2')}/|1|low side and high side|~
{v.get('more','')}""".replace('\n\n','\n').replace('\n\n','\n').replace('\n\n','\n')


ONHB = 'onsemi {}, {} V half-bridge driver'
JON = 'The sheet gives a maximum junction temperature of 150 C among the ratings and no operating range for the junction.'
SUP = '10//20'
R510 = 'rout_high_ohm|{0}|/30/60|1|25 C typical\nrout_low_ohm|{0}|/10/20|1|25 C typical'
V510 = dict(vcc='10//20',scond='"gate drive supply range", features on page 1',abs='20',on='8.0/8.9/9.9',off='7.3/8.2/9.1',iq='/200/',ihb='/50/',leak='/5/40',hs='-1//600',hscond='maximum ratings; the sheet has no operating range',vih='2.3//',vil='//0.8',
            src='/250/',snk='/500/',ima=.001,rout='',ton='/100/170',toff='/100/170',match='/20/35',tr='/85/160',tf='/35/75')
BOOTGAP = dict(boot_supply_V='The sheet gives the gate drive supply range for VCC only; boot to bridge is rated to 20 V.')
for file,rev,name,t,l,land,parts in (('ncp5106','February, 2025 - Rev. 10','NCP5106',5,4,20,(('NCP5106ADR2G','two independent inputs','VCC IN_HI IN_LO GND DRV_LO BRIDGE DRV_HI VBOOT',''),('NCP5106BDR2G','two inputs, interlock and a fixed dead time','VCC IN_HI IN_LO GND DRV_LO BRIDGE DRV_HI VBOOT','dead_time_ns|5|65/100/190|1|internal, fixed'))),
   ('ncp5304','December, 2024 - Rev. 8','NCP5304',4,3,16,(('NCP5304DR2G','two inputs, interlock and a fixed dead time','IN_LO IN_HI VCC GND DRV_LO BRIDGE DRV_HI VBOOT','dead_time_ns|4|65/100/190|1|internal, fixed'),)),
   ('ncp5104','February, 2025 - Rev. 8','NCP5104',4,3,15,(('NCP5104DR2G','one input, shutdown and a fixed dead time','VCC IN SD GND DRV_LO BRIDGE DRV_HI VBOOT','dead_time_ns|4|400/520/650|1|internal, fixed\npropagation_delay_on_ns|4|/620/800|1|1 nF, includes the dead time\nuvlo_rising_V|4|8.0/8.9/9.8|1|VCC\nuvlo_falling_V|4|7.3/8.2/9.0|1|VCC\nboot_uvlo_rising_V|4|8.0/8.9/9.8|1|boot to bridge\nboot_uvlo_falling_V|4|7.3/8.2/9.0|1|boot to bridge\ndelay_matching_ns|4|/10/45|1|between the high and the low side, 25 C'),))):
    F['onsemi/'+file+'-d'] = dict(maker='onsemi',family=ONHB.format(name,600),revision=rev,summary='250 mA source / 500 mA sink half-bridge driver, {what}, 600 V, for an external bootstrap diode',
     rows=hv(dict(sp=1,r=l,l=l,t=t,d=t),dict(V510,rout=R510.format(t)))+f'\ntj_abs_max_C|{l}|//150|1|maximum operating junction temperature\ntheta_ja_K_W|{l}|/178/|1|SO-8, board not stated',gaps=dict(BOOTGAP,tj_max_C=JON),
     parts={m:dict(what=w,printed=m,pkg=so8on(land),pins=pins,rows=r,gaps={} if 'dead_time' in r else dict(dead_time_ns=NODEAD)) for m,w,pins,r in parts})
F['onsemi/ncp5181-d'] = dict(maker='onsemi',family=ONHB.format('NCP5181',600),revision='May, 2024 - Rev. 9',summary='1.4 A source / 2.2 A sink half-bridge driver, two independent inputs, 600 V, for an external bootstrap diode',
 rows=hv(dict(sp=1,r=3,l=3,t=4,d=4),dict(V510,on='7.9/8.9/9.8',off='7.3/8.2/9.0',iq='/215/',ihb='/35/',leak='/0.5/40',src='/1.4/',snk='/2.2/',ima=1,rout='rout_high_ohm|4|/5/12|1|25 C typical\nrout_low_ohm|4|/2/8|1|25 C typical',tr='/40/60',tf='/20/40'))
 +'\ntj_abs_max_C|3|//150|1|maximum operating junction temperature\ntheta_ja_K_W|3|/178/|1|SO-8, board not stated\npulse_min_ns|4|//100|1|input pulse that changes the output',gaps=dict(BOOTGAP,tj_max_C=JON,dead_time_ns=NODEAD),
 parts={'NCP5181DR2G':dict(pkg=so8on(12),pins='IN_HI IN_LO GND DRV_LO VCC BRIDGE DRV_HI VBOOT')})
F['onsemi/ncp5183-d'] = dict(maker='onsemi',family=ONHB.format('NCP5183',600),revision='March, 2023 - Rev. 3',summary='4.3 A half-bridge driver, two independent inputs, 600 V, for an external bootstrap diode',
 rows=hv(dict(r=3,l=3,t=4,d=4,e=5),dict(vcc='10//17',abs='18',on='7.8/8.8/9.8',off='7.2/8.3/9.1',iq='/95/160',ihb='/65/100',leak='//50',hs='-1//580',boot='boot_supply_V|3|10//17|1|boot to bridge, recommended operating conditions',src='/4.3/',snk='/4.3/',
  rout='rout_high_ohm|4|/1.7/|1|\nrout_low_ohm|4|/1.1/|1|',ton='/120/200',toff='/120/200',dcond='no load',match='/0/50',tr='/12/40',tf='/12/40'))
 +'\ntj_max_C|3|-40//125|1|recommended operating junction temperature\ntj_abs_max_C|3|//150|1|absolute maximum\ntheta_ja_K_W|3|/183/|1|SO8, 645 mm2 of 1 oz copper',gaps=dict(dead_time_ns=NODEAD),
 parts={'NCP5183DR2G':dict(pkg=so8on(16),pins='HIN LIN GND DRVL VCC HB DRVH VB')})
F['onsemi/ncp51530-d'] = dict(maker='onsemi',family=ONHB.format('NCP51530',700),revision='Rev. 6',summary='3.5 A source / 3 A sink half-bridge driver, two independent inputs{what}, 700 V, for an external bootstrap diode',
 rows=hv(dict(r=5,l=6,t=6,d=7,c=2),dict(vcc='10//17',abs='20',on='8.6/9.1/9.6',bon='8/8.5/9',iq='/0.15/0.25',ihb='/0.1/0.15',ma=1000,leak='/6/11',hvtest='700',hs='-1//700',boot='boot_supply_V|6|10//17|1|boot to bridge, recommended operating conditions',vih='2.3/2.7/3.1',vil='1/1.4/1.8',
  src='/3.5/',snk='',pw='',rout='sink_current_A|7|/3.0/|1|peak, output at the supply\nrout_high_ohm|6|/0.150/|10|drop at 100 mA over the current\nrout_low_ohm|6|/0.125/|10|drop at 100 mA over the current',ton='/60/100',toff='/60/100',dcond='no load',match='//7',tr='/8/15',tf='/8/15',span='; the span of the edge is a figure',spanf='; the span of the edge is a figure',cl='1000',clf=.001,vt='12'))
 +'\ntj_max_C|6|-40//125|1|recommended operating junction temperature\ntj_abs_max_C|5|//150|1|absolute maximum\ntheta_ja_K_W|6|/183/|1|SOIC8, 50 mm2 of 1 oz copper',calc=off27(9.1,.5,8.5,.5,6),gaps=dict(dead_time_ns=NODEAD),
 parts={'NCP51530ADR2G':dict(what=' with a noise filter',pkg=so8on(28),pins='HIN LIN GND LO VCC HB HO VB'),
        'NCP51530BDR2G':dict(what='',pkg=so8on(28),pins='HIN LIN GND LO VCC HB HO VB',rows='propagation_delay_on_ns|7|/25/40|1|no load\npropagation_delay_off_ns|7|/25/40|1|no load')})
F['onsemi/fan7382-d'] = dict(maker='onsemi',family=ONHB.format('FAN7382',600),revision='February, 2022 - Rev. 2',summary='350 mA source / 650 mA sink half-bridge driver, two independent inputs, 600 V, for an external bootstrap diode',
 rows=hv(dict(r=4,l=4,t=5,d=5),dict(vcc='10//20',abs='25',on='8.2/9.2/10.0',off='7.6/8.7/9.6',iq='/70/180',ihb='/45/120',leak='//50',hs='//600',boot='boot_supply_V|4|10//20|1|VB to VS, recommended operating conditions',vih='2.9//',vil='//0.8',
  src='250/350/',snk='500/650/',ima=.001,pw=', pulse below 10 us',rout='rout_high_ohm|5|//1.0|50|drop at 20 mA over the current; only the maximum is given\nrout_low_ohm|5|//0.6|50|drop at 20 mA over the current; only the maximum is given',
  ton='100/170/300',toff='100/200/300',match='//50',tr='20/60/140',tf='/30/80',span=', 25 C, 10 to 90 %',spanf=', 25 C, 90 to 10 %',cl='1000',clf=.001,vt='15.0'))
 +'\ntj_abs_max_C|4|//150|1|absolute maximum\ntheta_ja_K_W|4|//200|1|SOIC8, 76.2 x 114.3 mm FR-4 board',gaps=dict(dead_time_ns=NODEAD,tj_max_C='The operating range is given for the ambient, -40 to 125 C; the junction has an absolute maximum of 150 C.'),
 parts={'FAN7382MX':dict(pkg=dict(SOEG,loc='p. 13 CASE 751EG land pattern recommendation, a drawing without text'),pins='VCC HIN LIN COM LO VS HO VB')})
F['onsemi/fan7390-d'] = dict(maker='onsemi',family=ONHB.format('FAN7390',600),revision='March, 2026 - Rev. 3',summary='4.5 A half-bridge driver, two independent inputs, 600 V, for an external bootstrap diode',
 rows=hv(dict(r=5,l=5,t=6,d=6),dict(vcc='10//22',abs='25.0',on='8.0/8.8/9.8',off='7.4/8.3/9.0',iq='/75/110',ihb='/45/80',leak='//50',hs='//600',boot='boot_supply_V|5|10//22|1|VB to VS, recommended operating conditions',vih='2.5//',vil='//1.2',src='3.5/4.5/',snk='3.5/4.5/',pw=', pulse below 10 us; characterized, not tested',rout='',
  ton='/140/220',toff='/140/220',match='/0/50',tr='/25/50',tf='/20/45',span='; the span of the edge is a figure',spanf='; the span of the edge is a figure',cl='1000',clf=.001,vt='15.0'))
 +'\ntj_abs_max_C|5|//150|1|absolute maximum\ntheta_ja_K_W|5|//200|1|8-SOP, 76.2 x 114.3 mm FR-4 board',gaps=dict(dead_time_ns=NODEAD,tj_max_C='The operating range is given for the ambient, -40 to 125 C; the junction has an absolute maximum of 150 C.',
  rout_high_ohm='The output voltages are given without load.',rout_low_ohm='The output voltages are given without load.'),
 parts={'FAN7390MX':dict(pkg=dict(SOEG,loc='p. 14 CASE 751EG land pattern recommendation, a drawing without text'),pins='HIN LIN COM LO VDD VS HO VB')})
F['onsemi/ncp81074-d'] = dict(maker='onsemi',family='onsemi NCP81074, low-side driver',revision='November, 2023 - Rev. 5',summary='single 10 A low-side gate driver with split outputs, {what} input thresholds, 4.5 to 20 V',
 rows="""supply_V|4|4.5//20|1|recommended operating conditions
supply_abs_max_V|3|-0.3//24|1|VDD
input_abs_max_V|3|-6//24|1|IN+, IN-
uvlo_rising_V|4|3.7/3.9/4.1|1|
uvlo_falling_V|4|3.4/3.6/3.8|1|
quiescent_uA|4|/1.2/2|1000|not switching
source_current_A|4|/10/|1|peak, output at 0 V, 200 ns; 7 A with it at 5 V
sink_current_A|4|/10/|1|peak, output at VDD, 200 ns; 7 A with it at 5 V
rout_high_ohm|4|/0.4/0.8|1|10 mA
rout_low_ohm|4|/0.4/0.8|1|10 mA
propagation_delay_on_ns|4|/15/27|1|1.8 nF
propagation_delay_off_ns|5|/15/27|1|1.8 nF
rise_time_ns|5|/4/7|1|1.8 nF; the span of the edge is a figure
fall_time_ns|5|/4/7|1|1.8 nF; the span of the edge is a figure
switching_load_nF|5|/1.8/|1|load of the switching times
switching_supply_V|5|/12/|1|VDD of the typical values|~
channels_count|1|/1/|1|one output, split into OUTH and OUTL|~
tj_max_C|4|-40//140|1|recommended operating junction temperature
tj_abs_max_C|3|-40//150|1|absolute maximum
theta_ja_K_W|4|/115/|1|SOIC-8, board not stated
theta_jc_top_K_W|4|/50/|1|SOIC-8, "Theta JC"\"""",
 parts={'NCP81074ADR2G':dict(what='fixed',pkg=so8on(12),pins='IN+ GND GND OUTL OUTH VDD VDD IN-',rows='input_high_V|4|1.9/2.1/2.3|1|\ninput_low_V|4|1.1/1.3/1.5|1|'),
        'NCP81074BDR2G':dict(what='supply-proportional',pkg=so8on(12),pins='IN+ GND GND OUTL OUTH VDD VDD IN-')})
WB = dict(name='SOIC-16 wide (CASE 751G)',body_mm=[10.3,7.5,2.65],lands_mm=rowgen.dual(16,9.38,1.27,1.62,.58),loc='p. 31 CASE 751G recommended mounting footprint, a drawing without text')
F['onsemi/ncp51561-d'] = dict(maker='onsemi',family='onsemi NCP51561, isolated dual driver',revision='October, 2022 - Rev. 3',summary='isolated dual 4.5 A source / 9 A sink gate driver with programmable dead time, 5 kV rms, {what}',
 rows="""input_supply_V|8|3.0//5.0|1|VDD, input side, recommended operating conditions
supply_abs_max_V|7|-0.3//33|1|output side
input_uvlo_rising_V|9|2.7/2.8/2.9|1|VDD
input_uvlo_falling_V|9|2.6/2.7/2.8|1|VDD
input_quiescent_uA|9|500/780/1000|1|VDD, inputs low, enabled; 7 to 16 mA with both inputs high
quiescent_uA|9|200/280/500|1|VCC, one channel, input low
input_high_V|9|1.4/1.6/1.8|1|
input_low_V|9|0.9/1.1/1.3|1|
source_current_A|10|2.6/4.5/|1|peak, VCC 12 V, pulse below 5 us; bench test
sink_current_A|10|7.0/9.0/|1|peak, VCC 12 V, pulse below 5 us; bench test
rout_high_ohm|10|/1.4/2.7|1|100 mA
rout_low_ohm|10|/0.5/1.0|1|100 mA
propagation_delay_on_ns|10|22/36/55|1|VCC 12 V, no load
propagation_delay_off_ns|10|22/36/55|1|VCC 12 V, no load
delay_matching_ns|10|-5//5|1|between the channels|~
dead_time_ns|10|145/200/255|1|RDT 20 k; 1000 typ at 100 k, 10 typ with DT open, overlap allowed with DT at VDD
rise_time_ns|10|/9/16|1|VCC 12 V, 1.8 nF; the span of the edge is a figure
fall_time_ns|10|/8/16|1|VCC 12 V, 1.8 nF; the span of the edge is a figure
switching_load_nF|10|/1.8/|1|load of the rise and fall times
switching_supply_V|10|/12/|1|VCC of the rise, fall and delay times
pulse_min_ns|11|/15/30|1|
dvdt_immunity_V_ns|11|200//|1|common-mode transient immunity
isolation_kV|6|/5000/|0.001|rms, 60 s, UL 1577
creepage_mm|6|8.0//|1|clearance and creepage of the package
channels_count|1|/2/|1|isolated outputs|~
tj_max_C|8|-40//125|1|recommended operating junction temperature
tj_abs_max_C|7|-40//150|1|absolute maximum
theta_ja_K_W|8|/81/|1|100 mm2 of 2 oz copper on one layer; 120 with 1 oz""",notes=[NOHB,'The input ANB makes OUTB the complement of OUTA from INA alone.'],
 equations={'dead_time':('dead_time_ns = 10*rdt_kohm','p. 5 pin description, DT','20 k gives 200 ns and 100 k 1000 ns, the typical values of the table')},
 parts={f'NCP51561{u}{e}DWR2G':dict(what=f'{v} V lockout version, {w} input',pkg=WB,pins=f'INA INB VDD GND {p} DT ANB VDD VSSB OUTB VCCB NC NC VSSA OUTA VCCA',rows=f'supply_V|8|{lo}//30|1|output side, recommended operating conditions\nuvlo_rising_V|9|{on}|1|\nuvlo_falling_V|9|{off}|1|')
  for u,v,lo,on,off in (('B',8,'9.5','8.3/8.7/9.2','7.8/8.2/8.7'),('D',17,'18.5','16/17/18','15/16/17')) for e,w,p in (('A','enable','ENA'),('B','disable','DIS'))})


# --- 200 and 600 V half-bridge drivers of Infineon (International Rectifier) and Diodes: tables with a symbol in front and three cells a row
IRSO8 = dict(name='SOIC-8 (MS-012AA)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,4.68,1.27,1.78,.72))
IRSO14 = dict(name='SOIC-14 (MS-012AB)',body_mm=[8.65,3.9,1.75],nolands='the data sheet gives no land pattern for this package')
IRSO16 = dict(name='SOIC-16 wide (MS-013AA)',body_mm=[10.3,7.5,2.65],nolands='the data sheet gives no land pattern for this package')
SO8STD = dict(name='SOIC-8 (SO-8 Standard)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,4.995,1.27,1.505,.802),numbers='1.27 0.802 1.505 6.50')
SO8TH = dict(name='SOIC-8 (SO-8 Type TH)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.2,1.27,2.2,.6),numbers='1.27 5.20 0.60 2.20')
SO14TH = dict(name='SOIC-14 (SO-14 Type TH)',body_mm=[8.61,3.94,1.73],lands_mm=rowgen.dual(14,5.2,1.27,2.2,.6),numbers='1.27 5.20 0.60 2.20')
TSOT25TH = dict(name='SOT-23-5 thin (TSOT25 Type TH)',body_mm=[2.9,1.6,1.1],lands_mm=rowgen.dual(5,2.199,.95,1,.7,left=3),numbers='0.950 0.700 1.000 3.199')
NOLOAD = 'The sheet gives the output drops at no load, from which no resistance follows; the peak currents are given.'
JTA = 'The sheet gives a maximum junction temperature of 150 C among the ratings and an operating range for the ambient only.'
EDGE = '; the sheet draws the span of the edge in its timing figure'
SYM = {'uvlo_rising_V':r'\bV?CCUV[+]','uvlo_falling_V':r'\bV?CCUV-','boot_uvlo_rising_V':r'\bV?BSUV[+]','boot_uvlo_falling_V':r'\bV?BSUV-','quiescent_uA':r'\bI(QCC or CCQ1?)\b',
       'boot_quiescent_uA':r'\bI(QBS or BSQ)\b','boot_leakage_uA':r'\bILK\b','input_high_V':r'\bVIH\b','input_low_V':r'\bVIL\b','source_current_A':r'\bIO[+]','sink_current_A':r'\bIO-',
       'propagation_delay_on_ns':r'\bt(ON or on)\b','propagation_delay_off_ns':r'\bt(OFF or off)\b','rise_time_ns':r'\bt[Rr]\b','fall_time_ns':r'\bt[Ff]\b','delay_matching_ns':r'\b(MT or tDM( ON)?)\b',
       'dead_time_ns':r'\b(DT or tDT LO-HO.*tDT)\b'}


def ir(r,l,t,d,ma=1,ima=.001,abs_='25',hs='-5//600',theta='//200',drop=None,own={},dt=False,boot=True,vih=True,what='SO-8, board mounted, still air',load='/1000/',off='',pw='10 us'):
    """Pages r = ratings, l = limits, t = static table, d = times. drop = (mA of VOH or None, mA of VOL); own replaces the cells of a key."""
    hv = hs.split('/')[-1]
    cond = {'uvlo_rising_V':'VCC','uvlo_falling_V':'VCC','boot_uvlo_rising_V':'boot to bridge','boot_uvlo_falling_V':'boot to bridge','quiescent_uA':'VCC, inputs at 0 V or high',
            'boot_quiescent_uA':'boot to bridge, inputs at 0 V or high','boot_leakage_uA':f'boot and bridge at {hv} V','input_high_V':'','input_low_V':'','source_current_A':'peak, output at 0 V, pulse of '+pw,
            'sink_current_A':'peak, output at 15 V, pulse of '+pw,'propagation_delay_on_ns':'1 nF, bridge at 0 V'+(', includes the dead time' if dt else ''),'propagation_delay_off_ns':f'1 nF, bridge at {off or hv} V',
            'rise_time_ns':'1 nF'+EDGE,'fall_time_ns':'1 nF'+EDGE,'delay_matching_ns':'between the high and the low side','dead_time_ns':'internal, fixed'}
    out = [f"""supply_V|{l}|10//20|1|recommended operating conditions
supply_abs_max_V|{r}|-0.3//{abs_}|1|VCC
boot_supply_V|{l}|10//20|1|boot to bridge, recommended operating conditions
hs_max_V|{l}|{hs}|1|bridge pin, recommended operating conditions
dvdt_immunity_V_ns|{r}|//50|1|slew rate allowed on the bridge pin
tj_abs_max_C|{r}|//150|1|maximum junction temperature
theta_ja_K_W|{r}|{theta}|1|{what}
switching_load_nF|{d}|{load}|0.001|load of the switching times
switching_supply_V|{d}|/15/|1|VCC and boot to bridge of the tables"""]
    for k,sym in SYM.items():
        if k=='dead_time_ns' and not dt or k.startswith('boot_uvlo') and not boot or k.startswith('input') and not vih:
            continue
        page = d if k.endswith('_ns') else t
        f = ma if k=='quiescent_uA' else ima if k.endswith('_A') else 1
        out.append(f"{k}|{page}|{own.get(k,'='+sym)}|{f}|{cond[k]}")
    for k,sym,i in ('rout_high_ohm','VOH',0),('rout_low_ohm','VOL',1):
        if drop and drop[i]:
            out.append(rf"{k}|{t}|{own.get(k,'='+chr(92)+'b'+sym+chr(92)+'b')}|{rowgen.sig(1000/drop[i],4)}|drop at {drop[i]} mA over the current")
    return '\n'.join(out)


HOLO = dict(channels_count=(dict(typ=2),'the outputs LO and HO of the pin table, counted','pin table'))
IRFAM = 'Infineon {}, {} V half-bridge driver'
VCCONLY = dict(boot_uvlo_rising_V='The boot supply has no lockout in the tables.')
UV2 = dict(uvlo_rising_V='8/8.9/9.8',uvlo_falling_V='7.4/8.2/9',boot_uvlo_rising_V='8/8.9/9.8',boot_uvlo_falling_V='7.4/8.2/9')
P3 = 'VCC HIN LIN COM LO VS HO VB'
TWO = '{} source / {} sink half-bridge driver, {}, {} V, for an external bootstrap diode'
for file,rev,rows_,summary,land,pins,mpn,more in (
 ('irs2104','Data Sheet No.PD60267',ir(2,2,3,3,drop=(2,2),dt=True,boot=False),TWO.format('290 mA','600 mA','one input, shutdown and a fixed dead time',600),13,'VCC IN SD COM LO VS HO VB','IRS2104STRPbF',VCCONLY),
 ('irs2101','Data Sheet No. PD60250',ir(2,2,3,3,drop=(2,2),boot=False),TWO.format('290 mA','600 mA','two independent inputs',600),13,P3,'IRS2101STRPbF',dict(VCCONLY,dead_time_ns=NODEAD)),
 ('irs2103','Data Sheet No. PD60263',ir(2,2,3,3,drop=(2,2),dt=True,boot=False),TWO.format('290 mA','600 mA','two inputs with the low side inverted, interlock and a fixed dead time',600),12,P3,'IRS2103STRPbF',VCCONLY),
 ('irs2304','Data Sheet No. PD60277',ir(2,2,3,3,off='0 or 600',drop=(2,2),dt=True,own=UV2),TWO.format('290 mA','600 mA','two inputs, interlock and a fixed dead time',600),18,'LIN HIN VCC COM LO VS HO VB','IRS2304STRPbF',{}),
 ('irs2184','Data Sheet No. PD60252',ir(2,3,4,3,off='0 or 600',ma=1000,ima=1,abs_='20',hs='-8//600',drop=(None,20),dt=True,own=dict(UV2,uvlo_falling_V='7.4/8.2/9.0',boot_uvlo_falling_V='7.4/8.2/9.0',delay_matching_ns=r'=MTon\b',dead_time_ns='280/400/520',uvlo_rising_V='8.0/8.9/9.8',boot_uvlo_rising_V='8.0/8.9/9.8')),
   TWO.format('1.9 A','2.3 A','one input, shutdown and a fixed dead time',600),26,'IN SD COM LO VCC VS HO VB','IRS2184STRPbF',dict(rout_high_ohm=NOLOAD)),
 ('irs2186','April 30, 2015',ir(4,4,5,5,off='0 or 600',ima=1,abs_='20',drop=(None,20),own=dict(UV2,source_current_A='2/4/',sink_current_A='2/4/')),TWO.format('4 A','4 A','two independent inputs',600),21,'HIN LIN COM LO VCC VS HO VB','IRS2186STRPBF',dict(rout_high_ohm=NOLOAD,dead_time_ns=NODEAD)),
 ('irs2011','October 28, 2015',ir(3,3,4,4,ima=1,abs_='20',hs='-5//200',drop=(None,20),own=dict(delay_matching_ns='//20',source_current_A='/1.0/',sink_current_A='/1.0/')),
   TWO.format('1 A','1 A','two independent inputs',200),19,'VCC VB HO VS HIN LIN COM LO','IRS2011STRPBF',dict(rout_high_ohm=NOLOAD,dead_time_ns=NODEAD)),
):
    hvolt = '200' if file=='irs2011' else '600'
    F['infineon/'+file] = dict(maker='Infineon Technologies',family=IRFAM.format(file.upper(),hvolt),revision=rev,summary=summary,rows=rows_,calc=HOLO,gaps=dict(more,tj_max_C=JTA),
     parts={mpn:dict(pkg=dict(IRSO8,loc=f'p. {land} case outline and footprint, 0.72 x 1.78 mm lands over 6.46 mm'),pins=pins)})
F['infineon/irs2184']['parts']['IRS21844STRPbF'] = dict(pkg=dict(IRSO14,loc='p. 27 case outline'),pins='IN SD VSS DT COM LO VCC NC NC NC VS HO VB NC',rows='theta_ja_K_W|2|//120|1|14-lead SOIC, board mounted, still air\ndead_time_ns|3|280/400/520|1|DT tied to VSS',
 notes=['A resistor from DT to VSS lengthens the dead time, to 5 us (4 to 6 us) at 200 kohm.'],family=IRFAM.format('IRS21844',600))
F['infineon/irs2186']['parts']['IRS21864STRPBF'] = dict(pkg=dict(IRSO14,loc='p. 22 package details'),pins='HIN LIN VSS NC COM LO VCC NC NC NC VS HO VB NC',rows='theta_ja_K_W|4|//120|1|14-lead SOIC, board mounted, still air',family=IRFAM.format('IRS21864',600))
V2110 = dict(supply_V='10//20',boot_uvlo_rising_V='7.5/8.6/9.7',boot_uvlo_falling_V='7.0/8.2/9.4',uvlo_rising_V='7.4/8.5/9.6',uvlo_falling_V='7.0/8.2/9.4')
LOGIC = '\nlogic_supply_V|2|3//20|1|VDD to VSS, recommended operating conditions'
P2110 = 'LO COM VCC NC NC VS VB HO NC NC VDD HIN SD LIN VSS NC'
CMOSIN = ['The input thresholds follow the logic supply: 9.5 V and 6.0 V at VDD 15 V; a figure gives them for lower VDD.']
F['infineon/ir2110'] = dict(maker='Infineon Technologies',family=IRFAM.format('IR2110',500),revision='Data Sheet No. PD60147 rev.V',summary='2.5 A half-bridge driver, two independent inputs, shutdown and a separate logic supply, 500 V, for an external bootstrap diode',
 rows=ir(2,2,3,3,ima=1,hs='-4//500',theta='//100',what='16-lead SOIC, board mounted, still air',vih=False,own=dict(V2110,quiescent_uA='/180/340',boot_quiescent_uA='/125/230',boot_leakage_uA='//50',source_current_A='2.0/2.5/',sink_current_A='2.0/2.5/',
  propagation_delay_on_ns='/120/150',propagation_delay_off_ns='/94/125',rise_time_ns='/25/35',fall_time_ns='/17/25',delay_matching_ns='//10'))+LOGIC,calc=HOLO,notes=CMOSIN,
 gaps=dict(tj_max_C=JTA,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD,dead_time_ns=NODEAD),parts={'IR2110SPbF':dict(pkg=dict(IRSO16,loc='p. 16 case outline'),pins=P2110)})
JD2 = 'SO-8, two-layer JEDEC board'
DFAM = 'Diodes {}, {} V half-bridge driver'
D2 = dict(drop=(2,2))
ONE = 'one input, shutdown and a fixed dead time'
IND = 'two independent inputs'
for file,rev,rows_,summary,pkg,land,pins,mpn,more in (
 ('DGD2104M','DS39214 Rev. 5 - 2',ir(3,3,4,4,abs_='24',what=JD2,theta='/200/',dt=True,**D2),('290 mA','600 mA',ONE,600),SO8STD,10,'VCC IN SD COM LO VS HO VB','DGD2104MS8-13',{}),
 ('DGD2101M','DS39633 Rev. 2 - 2',ir(3,3,4,4,abs_='24',what=JD2,theta='/200/',boot=False,own=dict(source_current_A='130/290/',sink_current_A='270/600/'),vih=False,**D2),('290 mA','600 mA',IND,600),SO8TH,10,P3,'DGD2101MS8-13',dict(VCCONLY,dead_time_ns=NODEAD)),
 ('DGD2103M','DS39296 Rev. 4 - 2',ir(3,3,4,4,abs_='24',what=JD2,theta='/200/',dt=True,**D2),('290 mA','600 mA','two inputs with the low side inverted, interlock and a fixed dead time',600),SO8STD,10,P3,'DGD2103MS8-13',{}),
 ('DGD2106M','DS39673 Rev. 7 - 2',ir(3,3,4,4,off='0 or 600',abs_='24',what=JD2,theta='/200/',**D2),('290 mA','600 mA',IND,600),SO8STD,10,P3,'DGD2106MS8-13',dict(dead_time_ns=NODEAD)),
 ('DGD2181M','DS41248 Rev. 2 - 2',ir(3,3,4,4,off='0 or 600',abs_='24',what=JD2,theta='/200/',ima=1,drop=(None,20)),('1.9 A','2.3 A',IND,600),SO8TH,10,'HIN LIN COM LO VCC VS HO VB','DGD2181MS8-13',dict(rout_high_ohm=NOLOAD,dead_time_ns=NODEAD)),
 ('DGD2184M','DS40286 Rev. 4 - 2',ir(3,3,4,4,off='0 or 600',abs_='24',what=JD2,theta='/200/',ima=1,ma=1000,drop=(None,20),dt=True,own=dict(delay_matching_ns=r'=\btDMON\b')),('1.9 A','2.3 A',ONE,600),SO8TH,11,'IN SD COM LO VCC VS HO VB','DGD2184MS8-13',dict(rout_high_ohm=NOLOAD)),
 ('DGD2190M','DS39672 Rev. 4 - 2',ir(3,3,4,4,off='0',pw='10 ms as printed',abs_='24',what=JD2,theta='/200/',ima=1),('4.5 A','4.5 A',IND,600),SO8TH,10,'HIN LIN COM LO VCC VS HO VB','DGD2190MS8-13',dict(rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD,dead_time_ns=NODEAD)),
 ('DGD2304','DS38409 Rev. 6 - 2',ir(3,3,4,4,off='0 or 600',abs_='24',what=JD2,theta='/55/',dt=True,**D2),('290 mA','600 mA','two inputs, interlock and a fixed dead time',600),SO8STD,10,'LIN HIN VCC COM LO VS HO VB','DGD2304S8-13',{}),
 ('DGD2005','DS40881 Rev. 5 - 2',ir(3,3,4,4,off='0 or 200',abs_='24',what=JD2,theta='/200/',hs='-5//200',own=dict(source_current_A='130/290/',sink_current_A='270/600/'),**D2),('290 mA','600 mA',IND,200),SO8STD,10,P3,'DGD2005S8-13',dict(dead_time_ns=NODEAD)),
 ('DGD21814M','DS41249 Rev. 2 - 2',ir(3,3,4,4,off='0 or 600',abs_='24',ima=1,theta='/120/',what='SO-14, two-layer JEDEC board',drop=(None,20),load='/1,000/'),('1.9 A','2.3 A',IND+' and a separate logic ground',600),SO14TH,10,'HIN LIN VSS NC COM LO VCC NC NC NC VS HO VB NC','DGD21814MS14-13',dict(rout_high_ohm=NOLOAD,dead_time_ns=NODEAD)),
):
    F['diodes/'+file] = dict(maker='Diodes Incorporated',family=DFAM.format(file,summary[3]),revision=rev,summary=TWO.format(*summary),rows=rows_,calc=HOLO,
     gaps=dict(more,tj_max_C=JTA),parts={mpn:dict(pkg=dict(pkg,loc=f'p. {land} suggested pad layout'),pins=pins)})


# --- EiceDRIVER, Infineon
def edn1(up,uv):
    return f"""supply_V|11|4.5//20|1|operating range; the lockout sets the lower end
supply_abs_max_V|9|-0.3//22|1|VDD to GND
uvlo_rising_V|{up}|{uv[0]}|1|VDD
uvlo_falling_V|12|{uv[1]}|1|VDD
input_threshold_rising_V|12|/1.7/|1|difference of the two input resistors' far ends, any VDD
input_threshold_falling_V|12|/1.5/|1|difference of the two input resistors' far ends, any VDD
quiescent_uA|11|/0.9/|1000|VDD 12 V, output low; 1.1 mA with the output high
source_current_A|13|/4.0/|1|OUT_SRC, peak, VDD 12 V
sink_current_A|13|/8.0/|1|OUT_SNK, peak, VDD 12 V
rout_high_ohm|13|/0.85/|1|OUT_SRC, 50 mA
rout_low_ohm|13|/0.35/|1|OUT_SNK, 50 mA
propagation_delay_on_ns|13|38/45/55|1|200 pF
propagation_delay_off_ns|13|38/45/55|1|200 pF
rise_time_ns|13|/6.5/15|1|1.8 nF
fall_time_ns|13|/4.5/15|1|1.8 nF
pulse_min_ns|13|/25/|1|input pulse
switching_load_nF|13|/1.8/|1|load of the rise and fall times
switching_supply_V|11|/12/|1|VDD of the tables, unless stated otherwise
tj_max_C|11|-40//150|1|operating range; use above 125 C may shorten the life
tj_abs_max_C|9|-40//150|1|absolute maximum
theta_ja_K_W|10|/165.1/|1|SOT23-6
theta_jc_top_K_W|10|/79.9/|1|SOT23-6
theta_jb_K_W|10|/65.2/|1|SOT23-6"""


ISOT6 = dict(name='SOT-23-6 (PG-SOT23-6)',body_mm=[2.9,1.6,1.45],lands_mm=rowgen.dual(6,2.4,.95,.8,.5),loc='p. 25 Figure 16, footprint, a drawing without text')
IDSO8 = dict(name='SOIC-8 (PG-DSO-8)',body_mm=[4.93,3.94,1.73],lands_mm=rowgen.dual(8,5.53,1.27,1.47,.65),loc='p. 26 Figure 21, footprint, a drawing without text')
IDSO8N = dict(name='SOIC-8 (DSO-8 narrow body)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.69,1.27,1.31,.65),loc='p. 16 Figure 10, footprint F1, F2, F3 at the middle of their limits')
ONECH = dict(channels_count=(dict(typ=1),'one output, split into source and sink pins','pin table'))
F['infineon/1edn7550b'] = dict(maker='Infineon Technologies',family='Infineon EiceDRIVER 1EDNx550, single-channel driver with true differential inputs',revision='2026-01-08',calc=ONECH,
 summary='4 A source / 8 A sink gate driver with differential inputs that stand a ground shift, split outputs, {what} lockout, 4.5 to 20 V',rows=edn1(11,('3.9/4.2/4.5','6.6/7.0/')),
 notes=['Resistors in series with IN+ and IN- set the common-mode range; the thresholds hold for the voltage difference before them.'],
 parts={f'1EDN{n}550BXTSA1':dict(what=w,pkg=ISOT6,pins='IN- GND IN+ VDD OUT_SRC OUT_SNK',rows=f'uvlo_rising_V|{pg}|{a}|1|VDD\nuvlo_falling_V|{pg2}|{b}|1|VDD') for n,w,pg,pg2,a,b in
  (('7','4.2 V',11,11,'3.9/4.2/4.5','3.6/3.9/'),('8','8 V',11,12,'7.4/8.0/8.6','6.6/7.0/'),('6','12.2 V',12,12,'11.7/12.2/12.7','11.0/11.5/'),('9','14.9 V',12,12,'14.4/14.9/15.4','13.9/14.4/'))})
F['infineon/2edn7524f'] = dict(maker='Infineon Technologies',family='Infineon EiceDRIVER 2EDN752x/852x, dual low-side driver',revision='2025-03-18',calc=dict(channels_count=(dict(typ=2),'outputs OUTA and OUTB, counted','pin table')),
 summary='dual 5 A {what} lockout, 4.5 to 20 V',rows="""supply_V|14|4.5//20|1|operating range; the lockout sets the lower end
supply_abs_max_V|13|-0.3//22|1|VDD
input_abs_max_V|13|-10//22|1|INA, INB, ENA, ENB; not limited by VDD
input_high_V|15|1.98/2.1/2.2|1|
input_low_V|15|0.95/1.02/1.1|1|
quiescent_uA|15|0.3/0.48/0.7|1000|VDD 12 V, outputs low; 0.7 mA typ with the outputs high
source_current_A|16|/5.0/|1|peak
sink_current_A|16|/5.0/|1|peak
rout_high_ohm|16|0.35/0.7/1.2|1|50 mA
rout_low_ohm|16|0.28/0.55/1.0|1|50 mA
propagation_delay_on_ns|16|15/17/23|1|1.8 nF, VDD 12 V
propagation_delay_off_ns|16|15/19/23|1|1.8 nF, VDD 12 V
delay_matching_ns|16|//2|1|between the channels of one part
rise_time_ns|16|/5.3/10|1|1.8 nF, VDD 12 V, 10 to 90 %
fall_time_ns|16|/4.5/10|1|1.8 nF, VDD 12 V, 90 to 10 %
pulse_min_ns|16|//15|1|1.8 nF, input pulse that changes the output|~
switching_load_nF|16|/1.8/|1|load of the rise, fall and delay times
switching_supply_V|16|/12/|1|VDD of the switching times
tj_max_C|14|-40//150|1|operating range
tj_abs_max_C|13|-40//150|1|absolute maximum
theta_ja_K_W|13|/125/|1|DSO-8, 25 C ambient
theta_jc_top_K_W|13|/66/|1|DSO-8
theta_jb_K_W|13|/62/|1|DSO-8""",
 parts={f'2EDN{n}F':dict(what=w,pkg=IDSO8,pins='ENA INA GND INB OUTB VDD OUTA ENB',rows=f'uvlo_rising_V|15|{a}|1|VDD\nuvlo_falling_V|15|{b}|1|VDD') for n,w,a,b in
  (('7524','non-inverting low-side gate driver with enable, 4.2 V','3.9/4.2/4.5','3.6/3.9/4.2'),('7523','inverting low-side gate driver with enable, 4.2 V','3.9/4.2/4.5','3.6/3.9/4.2'),
   ('8524','non-inverting low-side gate driver with enable, 8 V','7.4/8.0/8.6','6.5/7.0/7.5'),('8523','inverting low-side gate driver with enable, 8 V','7.4/8.0/8.6','6.5/7.0/7.5'))})
F['infineon/1edi60n12af'] = dict(maker='Infineon Technologies',family='Infineon EiceDRIVER 1EDI Compact, single-channel isolated driver',revision='2023-06-23',calc=ONECH,
 summary='{what}, split outputs, functional isolation to 1200 V',rows="""supply_V|11|13//35|1|VCC2 to GND2, output side, operating parameters
supply_abs_max_V|10|-0.3//40|1|VCC2 to GND2, output side
input_supply_V|11|3.1//17|1|VCC1, input side, operating parameters
input_uvlo_rising_V|11|/2.85/3.1|1|VCC1
input_uvlo_falling_V|11|2.55/2.75/|1|VCC1
input_high_V|13|3.5//|1|VCC1 5 V; 0.7 of VCC1
input_low_V|13|//1.5|1|VCC1 5 V; 0.3 of VCC1
quiescent_uA|12|/1.2/2.0|1000|VCC2 15 V, output high
input_quiescent_uA|12|/0.65/1.0|1000|VCC1 5 V, output high
rise_time_ns|15|/10/20|1|1 nF, 20 to 80 %
fall_time_ns|15|/9/19|1|1 nF, 80 to 20 %
switching_load_nF|15|/1/|1|load of the rise and fall times
switching_supply_V|14|/15/|1|VCC2 of the switching times
dvdt_immunity_V_ns|11|//100|1|common-mode transient, 1000 V
isolation_kV|10|//1200|0.001|voltage between GND2 and GND1, rating; functional isolation without a safety approval
creepage_mm|1|/4/|1|creepage of the package, from page 1
tj_abs_max_C|10|-40//150|1|absolute maximum
theta_ja_K_W|10|//165|1|output side, 85 C ambient; 145 K/W on the input side""",
 gaps=dict(tj_max_C='The operating range is given for the ambient, -40 to 125 C; the junction has an absolute maximum of 150 C.',rout_high_ohm='The sheet gives peak currents and no resistance or drop.',rout_low_ohm='The sheet gives peak currents and no resistance or drop.'),
 parts={f'1EDI{a}{k}12AF':dict(what=f'{w} isolated gate driver, {("120","300")[k=="I"]} ns delay, {("9.1","12")[k=="I"]} V lockout',pkg=IDSO8N,pins='VCC1 IN+ IN- GND1 VCC2 OUT+ OUT- GND2',rows=f'source_current_A|13|{so}/|1|peak, VCC2 15 V; by design\nsink_current_A|13|{si}/|1|peak, VCC2 15 V; by design\n'+
    (('uvlo_rising_V|12|/9.1/10.0|1|VCC2\nuvlo_falling_V|12|8.0/8.5/|1|VCC2\npropagation_delay_on_ns|14|95/120/142|1|100 pF, 25 C\npropagation_delay_off_ns|14|105/125/150|1|100 pF, 25 C\npulse_min_ns|15|30/40/|1|pulses shorter than this are suppressed'),
     ('uvlo_rising_V|11|/12.0/12.7|1|VCC2\nuvlo_falling_V|11|10.5/11.1/|1|VCC2\npropagation_delay_on_ns|14|270/300/330|1|100 pF, 25 C\npropagation_delay_off_ns|14|270/300/330|1|100 pF, 25 C\npulse_min_ns|14|230/240/|1|pulses shorter than this are suppressed'))[k=='I'])
   for a,k,w,so,si in (('20','N','4 A source / 3.5 A sink','2.0/4.0','2.0/3.5'),('60','N','10 A source / 9.4 A sink','6.0/10.0','6.0/9.4'),('20','I','4 A source / 3.5 A sink','2.0/4.0','2.0/3.5'),('60','I','10 A source / 9.4 A sink','6.0/10.0','6.0/9.4'))})


F['lcsc/C2960'] = dict(maker='Infineon Technologies',family=IRFAM.format('IR2104',600),revision='Data Sheet No. PD60046-S',summary=TWO.format('210 mA','360 mA',ONE,600),calc=HOLO,
 rows=ir(2,2,3,3,dt=True,boot=False),gaps=dict(VCCONLY,tj_max_C=JTA,rout_high_ohm=NOLOAD,rout_low_ohm=NOLOAD),
 parts={'IR2104STRPBF':dict(printed='IR2104S',pkg=dict(IRSO8,loc='p. 13 case outline and footprint, 0.72 x 1.78 mm lands over 6.46 mm'),pins='VCC IN SD COM LO VS HO VB')})
NOUV = dict(uvlo_rising_V='The sheet states no undervoltage lockout.',uvlo_falling_V='The sheet states no undervoltage lockout.')


def dgd0(v,ic,il,th):
    return f"""supply_V|{v}|4.5//18|1|recommended operating conditions
supply_abs_max_V|3|-0.3//22|1|VCC
input_high_V|4|{ic}
input_low_V|4|{il}
quiescent_uA|4|=\\bICCQ\\b|1|VCC, input at 0 V or high
source_current_A|4|=\\bIO[+]|1|peak
sink_current_A|4|=\\bIO-|1|peak
propagation_delay_on_ns|4|=\\btON\\b|1|{th}
propagation_delay_off_ns|4|=\\btOFF\\b|1|{th}
rise_time_ns|4|=\\bt[Rr]\\b|1|1 nF
fall_time_ns|4|=\\bt[Ff]\\b|1|1 nF
switching_load_nF|4|/1000/|0.001|load of the rise and fall times
tj_abs_max_C|3|//150|1|maximum among the ratings"""


F['diodes/DGD0227'] = dict(maker='Diodes Incorporated',family='Diodes DGD0227, dual low-side driver',revision='DS40227 Rev. 2 - 2',summary='dual 4 A non-inverting low-side gate driver, 4.5 to 18 V, no undervoltage lockout stated',
 calc=dict(channels_count=(dict(typ=2),'outputs OUTA and OUTB, counted','pin table')),gaps=dict(NOUV,tj_max_C=JTA,delay_matching_ns='The sheet calls the delays well matched and gives no value.'),
 rows=dgd0(4,'2.4//|1|','//0.7|1|','1 nF, VCC 14 V')+"""
rout_high_ohm|4|=\\bROH\\b|1|10 mA, VCC 14 V
rout_low_ohm|4|=\\bROL\\b|1|10 mA, VCC 14 V
switching_supply_V|4|/14/|1|VCC of the switching times
theta_ja_K_W|3|/200/|1|SO-8, two-layer JEDEC board""",notes=['The same table prints drops of 30 mV and 16 mV typ at 10 mA, twice what the output resistances give; the resistances are recorded.'],
 parts={'DGD0227S8-13':dict(pkg=dict(SO8TH,loc='p. 9 suggested pad layout'),pins='NC INA COM INB OUTB VCC OUTA NC')})
F['diodes/DGD0211C'] = dict(maker='Diodes Incorporated',family='Diodes DGD0211C, single low-side driver',revision='DS42459 Rev. 3 - 2',summary='single 1.9 A source / 1.8 A sink low-side gate driver, inverting and non-inverting input, 4.5 to 18 V, no undervoltage lockout stated',
 calc=dict(channels_count=(dict(typ=1),'one output','pin table')),gaps=dict(NOUV,tj_max_C=JTA,rout_high_ohm='A drop of 25 mV typ is printed without its current.',rout_low_ohm='A drop of 25 mV typ is printed without its current.'),
 rows=dgd0(3,'2.4//|1|the input switches at 1.6 V typ','//0.8|1|the input switches at 1.3 V typ','VCC 12 V')+"""
switching_supply_V|4|/12/|1|VCC of the switching times
theta_ja_K_W|3|/188/|1|TSOT25, two-layer JEDEC board""",
 parts={'DGD0211CWT-7':dict(pkg=dict(TSOT25TH,loc='p. 9 suggested pad layout'),pins='VCC COM IN IN* OUT')})


for m in ('2EDN7523F','2EDN8523F'):                      # the table names the edge of the input; Figure 7 draws the inverted output
    F['infineon/2edn7524f']['parts'][m]['rows'] = '\n'.join([*filter(None,[F['infineon/2edn7524f']['parts'][m].get('rows')]),'propagation_delay_on_ns|16|15/19/23|1|1.8 nF, VDD 12 V, input falling','propagation_delay_off_ns|16|15/17/23|1|1.8 nF, VDD 12 V, input rising'])
for f,row in (('infineon/irs2184','delay_matching_off_ns|3|=MToff\\b|1|turn-off of the high and the low side'),('diodes/DGD2184M','delay_matching_off_ns|4|=\\btDMOFF\\b|1|turn-off of the high and the low side')):
    F[f]['rows'] = re.sub(r'(?m)^(delay_matching_ns\|.*\|)between the high and the low side$',r'\1turn-on of the high and the low side',F[f]['rows'])+'\n'+row


def edges(rows):
    """Every propagation delay is named after the edge of the output: say so in its condition."""
    for k,e in ('on','rising'),('off','falling'):
        rows = re.sub(rf'(?m)^(propagation_delay_{k}_ns\|[^|\n]*\|[^|\n]*\|[^|\n]*\|)([^|\n]*)',lambda m:m[1]+m[2]+', '*bool(m[2])+f'to the output {e}',rows)
    return rows


for f in F.values():
    f['rows'] = edges(f['rows'])
    done = set()
    for q in f['parts'].values():
        if 'rows' in q and id(q) not in done:
            q['rows'] = edges(q['rows'])
            done.add(id(q))


# unencrypted models of Texas Instruments: literature number, title, parts, what ngspice made of them
MODELS = """
SLUM491|UCC27517 Unencrypted PSpice Transient Model|UCC27517A?D|in ngspice at 12 V with 1.8 nF the output has moved 10 % after 12.5 ns (rising) and 13.4 ns (falling)
SLVMCJ5|UCC27511A PSpice Transient Model|UCC27511A|in ngspice at 12 V with 1.8 nF the output has moved 10 % after 12.0 ns (rising) and 12.3 ns (falling)
SLUM510|UCC27524 Unencrypted PSpice Transient Model|UCC27524|in ngspice at 12 V with 1.8 nF the output has moved 10 % after 12.2 ns (rising) and 12.6 ns (falling)
SLUM505|UCC27321 Unencrypted PSpice Transient Model|UCC27321|in ngspice at 14 V with 10 nF the inverting output has moved 10 % after 22.9 ns (falling) and 34.3 ns (rising)
SLUM506|UCC27322 Unencrypted PSpice Transient Model|UCC27322|in ngspice at 14 V with 10 nF the output has moved 10 % after 22.7 ns (rising) and 33.8 ns (falling)
SLUM507|UCC27423 Unencrypted PSpice Transient Model|UCC27423|in ngspice at 14 V with 1.8 nF the inverting output has moved 10 % after 23.4 ns (falling) and 34.7 ns (rising)
SLUM508|UCC27424 Unencrypted PSpice Transient Model|UCC27424|in ngspice at 14 V with 1.8 nF the output has moved 10 % after 24.0 ns (rising) and 31.6 ns (falling)
SLUM509|UCC27425 Unencrypted PSpice Transient Model|UCC27425|in ngspice at 14 V with 1.8 nF the inverting output has moved 10 % after 23.6 ns (falling) and 34.7 ns (rising)
SLUM523|UCC27200 and UCC27200A Unencrypted PSpice Transient Model|UCC27200|shows no output edge in ngspice
SLUM502|UCC27201 and UCC27201A Unencrypted PSpice Transient Model|UCC27201|in ngspice at 12 V with 1 nF the output has moved 10 % after 21.6 ns (rising) and 21.5 ns (falling)
SLUM504|UCC27211 Unencrypted PSpice Transient Model|UCC27211A|in ngspice at 12 V with 1 nF the output has moved 10 % after 27.5 ns (rising) and 25.4 ns (falling)
SLUM587|UCC27212 Unencrypted PSpice Transient Model|UCC27212|stops at an unknown subcircuit in ngspice
SLUM893|UCC27301AQDDARQ1 PSpice Model|UCC27301A|in ngspice at 12 V with 1 nF the output has moved 10 % after 14.2 ns (rising) and 15.0 ns (falling)
SLUM720|UCC27282 Unencrypted PSpice Transient|UCC27282|in ngspice at 12 V with 1 nF the output has moved 10 % after 16.3 ns (rising) and 15.2 ns (falling)
SLUM885|UCC27614 Unencrypted PSpice Model|UCC27614|in ngspice at 12 V with 1.8 nF the rising output has moved 10 % after 17.6 ns; no falling edge came
SLUM487|UCC27611 Unencrypted PSpice Transient Model (Rev. B)|UCC27611|in ngspice at 5 V with 1 nF the output has moved 10 % after 12.3 ns (rising) and 12.2 ns (falling)
SLUM634|UCC27710 Unencrypted PSpice Transient Model|UCC27710|did not finish in 300 s in ngspice
SLUM637|UCC27712 Unencrypted PSpice Transient Model|UCC27712|did not finish in 300 s in ngspice
SLUM636|UCC27714 Unencrypted PSpice Transient Model|UCC27714|in ngspice at 15 V with 1 nF the falling output has moved 10 % after 87.5 ns
SNOM570|LM5100A Unencrypted PSpice Transient Model|LM5100A|shows no output edge in ngspice
SNOM571|LM5100B Unencrypted PSpice Transient Model|LM5100B|shows no output edge in ngspice
SNOM567|LM5101A Unencrypted PSpice Transient Model|LM5101A|in ngspice at 12 V with 1 nF the output has moved 10 % after 22.4 ns (rising) and 19.4 ns (falling)
SNOM568|LM5101B Unencrypted PSpice Transient Model|LM5101B|in ngspice at 12 V with 1 nF the output has moved 10 % after 22.6 ns (rising) and 19.8 ns (falling)
SNOM569|LM5101C Unencrypted PSpice Transient Model|LM5101C|in ngspice at 12 V with 1 nF the output has moved 10 % after 20.8 ns (rising) and 18.0 ns (falling)
SNVMAC6|LM5104 Unencrypted PSpice Transient Model|LM5104|in ngspice at 12 V with 1 nF the falling output has moved 10 % after 26.3 ns
SNVMAC7|LM5105 Unencrypted PSpice Transient Model|LM5105|in ngspice at 12 V with 1 nF the falling output has moved 10 % after 27.3 ns
SNVMAC8|LM5106 Unencrypted PSpice Transient Model (Rev. A)|LM5106|in ngspice at 12 V with 1 nF the falling output has moved 10 % after 33.2 ns
SNVMAM8|LM5109B Unencrypted PSpice Transient Model|LM5109B|in ngspice at 12 V with 1 nF the output has moved 10 % after 34.1 ns (rising) and 31.3 ns (falling)
SNVMAD0|LM5110_1M Unencrypted PSpice Transient Model|LM5110-1|in ngspice at 12 V with 2 nF the output has moved 10 % after 24.6 ns (rising) and 23.3 ns (falling)
SNVMAC9|LM5110_2M Unencrypted PSpice Transient Model|LM5110-2|in ngspice at 12 V with 2 nF the output has moved 10 % after 24.9 ns (rising) and 23.5 ns (falling)
SNVMAD1|LM5110_3M Unencrypted PSpice Transient Model|LM5110-3|in ngspice at 12 V with 2 nF the output has moved 10 % after 25.1 ns (rising) and 23.7 ns (falling)
SNVJ002|LM5113 Unencrypted Spice Transient Model (Rev. B)|LM5113|in ngspice at 5 V with 1 nF the output has moved 10 % after 32.0 ns (rising) and 34.8 ns (falling)
SNVMAD7|LM5114A Unencrypted PSpice Transient Model|LM5114A|shows no output edge in ngspice
SNVMAD8|LM5114B Unencrypted PSpice Transient Model|LM5114B|in ngspice at 12 V with 1 nF the output has moved 10 % after 13.4 ns (rising) and 13.3 ns (falling)
SNVMCD4|LM2005 PSpice Model|LM2005|switches once only in ngspice
SNVMCE4|LM2101 PSpice Model (Rev. A)|LM2101|stops at an error in ngspice
SNVMCE3|LM2103 PSpice Transient Model (Rev. A)|LM2103|stops at an error in ngspice
SNVMCE2|LM2104 PSpice Transient Model (Rev. A)|LM2104|shows no output edge in ngspice
SNVMCD8|LM2105 PSpice Model (LM2105DR) (Rev. A)|LM2105|stops at an error in ngspice
SLUM623|UCC21222-Q1 Unencrypted PSpice Transient Model|UCC21222|shows no output edge in ngspice
SLUM543|UCC21520 Unencrypted PSpice Transient Model|UCC21520|shows no output edge in ngspice
SLUM656|UCC21540 PSpice Transient Model|UCC21540D|shows no output edge in ngspice
SLUM693|UCC21540A PSPICE MODEL|UCC21540A|shows no output edge in ngspice
SLUM657|UCC21541 PSpice Transient Model|UCC21541|shows no output edge in ngspice
SLUM667|UCC23513 Unencrypted PSpice Transient Model|UCC23513|not simulated
SLLM352|UCC5310MCD Unencrypted PSpice Transient Model (Rev. A)|UCC5310MC|shows no output edge in ngspice
SLLM355|UCC5320ECD Unencrypted PSpice Transient Model|UCC5320EC|not simulated
SLLM350|UCC5320SCD Unencrypted PSpice Transient Model (Rev. A)|UCC5320SC|not simulated
SLLM367|UCC5350MCD Unencrypted PSpice Transient Model (Rev. A)|UCC5350MC|not simulated
SLLM378|UCC5350SBD Unencrypted PSpice Transient Model|UCC5350SB|not simulated
SLLM369|UCC5390ECD Unencrypted PSpice Transient Model|UCC5390EC|not simulated
SLLM371|UCC5390SCD Unencrypted PSpice Transient Model|UCC5390SC|not simulated"""
rowgen.link(F,MODELS)


if __name__=='__main__':
    sys.exit(rowgen.main('gate_driver',F,__doc__))
