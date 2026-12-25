#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of Texas Instruments switching regulators from the data sheet and the vendor's PSpice model.

    python partgen_ti_switcher.py CACHE all|MPN...

CACHE holds `<file>.pdf` for each data sheet and `models/<literature number>.zip` for each model.
The tables are declared below. Every data-sheet number must be printed on the page it names, and every
model value names the text of the library it was read from; a value that is not there stops the run.
Row: `key|page|min/typ/max|factor|condition[|flags]`; flags, split by ` ; `: `text` (running text, not a
table), `type:...`, `note:...`. Model row: `key|value|condition|library text[|computed]`, where the
library text `ron:NAME=VALUE` means the on resistance of the VSWITCH model NAME.
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import declared,sig,text

DS = 'https://www.ti.com/lit/ds/symlink/{}.pdf'
ZIP = 'https://www.ti.com/lit/zip/{}'


def column(first,x,pitch,n,w,h,up=False):
    """n lands in one column; pin numbers go down the page, or up it on the right-hand side."""
    ys = [(i-(n-1)/2)*pitch for i in range(n)]
    return [[str(first+i),x,sig(-y if up else y,4)+0.,w,h] for i,y in enumerate(ys)]


def dual(n,span,pitch,w,h,left=None,pad=None):
    left = left or n//2
    out = column(1,-span/2,pitch,left,w,h)
    if n==5:
        out += [['4',span/2,pitch,w,h],['5',span/2,-pitch,w,h]]
    else:
        out += column(left+1,span/2,pitch,n-left,w,h,up=True)
    return out+([[str(n+1),0,0,*pad]] if pad else [])


def quad(n,span,pitch,w,h,pad):
    """Lands of a leadless package with n/4 lands a side, pin 1 at the top of the left side, counted anticlockwise.
    w is the length of a land across its side, h its width along it; pad the square middle pad."""
    m = n//4
    at = [round(pitch*(i-(m-1)/2),4) for i in range(m)]
    c = span/2
    out = [[str(i+1),-c,y,w,h] for i,y in enumerate(at)]+[[str(m+i+1),x,c,h,w] for i,x in enumerate(at)]
    out += [[str(2*m+i+1),c,-y,w,h] for i,y in enumerate(at)]+[[str(3*m+i+1),-x,-c,h,w] for i,x in enumerate(at)]
    return out+[[str(n+1),0,0,pad,pad]]


RHL = [['1',-.75,-1.65,.24,.6],*column(2,-1.65,.5,5,.6,.24),['7',-.75,1.65,.24,.6],['8',.75,1.65,.24,.6],
       *column(9,1.65,.5,5,.6,.24,up=True),['14',.75,-1.65,.24,.6],['15',0,0,2.05,2.05]]
RGX = [[str(i+1),0,(i-1)*.5,2.4,.25] for i in range(3)]+[[str(4+i),-.75+.5*i,1.4,.25,.6] for i in range(4)]+[[str(8+i),.75-.5*i,-1.4,.25,.6] for i in range(4)]
KTT = [['1',6.545,3.4,2.16,1.07],['2',6.545,1.7,2.16,1.07],['3',6.545,0,2.16,1.07],['4',6.545,-1.7,2.16,1.07],['5',6.545,-3.4,2.16,1.07],
       ['TAB',-6.67,0,1.91,10.8],['TAB',-3.175,0,5.08,8.33]]
RNX = [[str(i+1),-.9,y,.6,.25] for i,y in enumerate((-1.125,-.475,.175,.675))]+[[str(5+i),-.5+.5*i,1.4,.25,.6] for i in range(3)]+[
       [str(8+i),.9,y,.6,.25] for i,y in enumerate((.675,.175,-.475,-1.125))]+[['12',0,-.788,.25,1.825]]
RGT = [*column(1,-1.4,.5,4,.6,.24),*[[str(5+i),-.75+.5*i,1.4,.24,.6] for i in range(4)],*column(9,1.4,.5,4,.6,.24,up=True),*[[str(13+i),.75-.5*i,-1.4,.24,.6] for i in range(4)],['17',0,0,1.68,1.68]]
# drawing: package name, body, lands, numbers the land drawing must print
PACKAGE = {
 'DSQ':('DSQ0010A','WSON-10 (DSQ0010A)',[2,2,.8],dual(10,1.9,.4,.5,.2,pad=(.9,1.5)),'0.5 0.2 1.9 0.4 0.9 1.5'),
 'DLH':('DLH0010A','WSON-10 (DLH0010A)',[2.2,2,.8],dual(10,2.1,.4,.5,.2,pad=(.9,1.5)),'0.5 0.2 2.1 0.4 0.9 1.5'),
 'RGT':('RGT0016C','VQFN-16 (RGT0016C)',[3,3,1],RGT,'0.6 0.24 2.8 0.5 1.68'),
 'DBV5':('DBV0005A','SOT-23-5 (DBV0005A)',[2.9,1.6,1.45],dual(5,2.6,.95,1.1,.6,left=3),'1.1 0.6 2.6 0.95'),
 'DBV6':('DBV0006A','SOT-23-6 (DBV0006A)',[2.9,1.6,1.45],dual(6,2.6,.95,1.1,.6),'1.1 0.6 2.6 0.95'),
 'DDC':('DDC0006A','SOT-23-THIN-6 (DDC0006A)',[2.9,1.6,1.1],dual(6,2.7,.95,1.1,.6),'1.1 0.6 2.7 0.95'),
 'DRL':('DRL0006A','SOT-563-6 (DRL0006A)',[1.6,1.2,.6],dual(6,1.48,.5,.67,.3),'0.67 0.3 1.48 0.5'),
 'DCK':('DCK0005A','SC70-5 (DCK0005A)',[2.0,1.25,1.1],dual(5,2.2,.65,.95,.4,left=3),'0.95 0.4 2.2 0.65'),
 'DCK6':('DCK0006A','SC70-6 (DCK0006A)',[2.0,1.25,1.1],dual(6,2.2,.65,.9,.4),'0.9 0.4 2.2 0.65'),
 'DDA8':('DDA0008B','HSOIC-8 with pad (DDA0008B)',[4.9,3.9,1.7],dual(8,5.4,1.27,1.55,.6,pad=(2.95,4.9)),'1.55 0.6 5.4 1.27 2.95 4.9'),
 'RNX':('RNX0012B','VQFN-HR-12 (RNX0012B)',[3,2,.9],RNX,'0.6 0.25 1.8 1.125 0.675 0.5 0.65 1.825 0.788 1.4'),
 'DRC':('DRC0010J','VSON-10 (DRC0010J)',[3,3,1],dual(10,2.8,.5,.6,.24,pad=(1.65,2.4)),'0.6 0.24 2.8 0.5 1.65 2.4'),
 'DSK':('DSK0010A','WSON-10 (DSK0010A)',[2.5,2.5,.8],dual(10,2.3,.5,.6,.25,pad=(1.2,2)),'0.6 0.25 2.3 0.5 1.2 2'),
 'DRV':('DRV0006A','WSON-6 (DRV0006A)',[2,2,.8],dual(6,1.95,.65,.45,.3,pad=(1,1.6)),'0.45 0.3 0.65 1.95 1 1.6'),
 'DPR':('DPR0010A','WSON-10 (DPR0010A)',[4,4,.8],dual(10,3.8,.8,.6,.3,pad=(2.6,3)),'0.6 0.3 3.8 0.8 2.6 3'),
 'DLC':('DLC0008B','VQFN-8 (DLC0008B)',[2,1.5,1],dual(8,1.3,.5,.6,.25),'0.6 0.25 1.3 0.5'),
 'RHL':('RHL0014A','VQFN-14 (RHL0014A)',[3.5,3.5,1],RHL,'0.6 0.24 3.3 0.5 2.05 1.5'),
 'RGX':('RGX0011A','VQFN-11 (RGX0011A)',[3,2,1],RGX,'0.6 0.25 2.4 0.5 2.8'),
 'NGU':('NGU0008B','WSON-8 (NGU0008B)',[4,4,.8],dual(8,3.8,.8,.6,.3,pad=(1.98,3)),'0.6 0.3 3.8 0.8 1.98 3'),
'D8':('D0008A','SOIC-8 (D0008A)',[4.9,3.9,1.75],dual(8,5.4,1.27,1.55,.6),'1.55 0.6 5.4 1.27'),
 'SIL':('SIL0008D','MicroSiP-8 (SIL0008D)',[3,2.8,1.53],dual(8,2.1,.65,.5,.4,pad=(1.1,1.9)),'0.5 0.4 2.1 0.65 1.1 1.9'),
 'RSA':('RSA0016B','VQFN-16 (RSA0016B)',[4,4,1],quad(16,3.8,.65,.6,.31,2.7),'0.6 0.31 0.65 3.8 2.7'),
 'PWP16':('PWP0016A','HTSSOP-16 with pad (PWP0016A)',[5,4.4,1.2],dual(16,5.8,.65,1.5,.45,pad=(3.4,5)),'1.5 0.45 5.8 0.65 3.4 5'),
 'DRL8':('DRL0008A','SOT-5X3-8 (DRL0008A)',[2.1,1.2,.6],dual(8,1.48,.5,.67,.3),'0.67 0.3 1.48 0.5'),
 'DDA8J':('DDA0008J','HSOIC-8 with pad (DDA0008J)',[4.9,3.9,1.7],dual(8,5.4,1.27,1.55,.6,pad=(2.95,4.9)),'1.55 0.6 5.4 1.27 2.95 4.9'),
 'RQF':('RQF0009A','VQFN-HR-9 (RQF0009A)',[2,1.5,1],[[1,-.925,-.5,.55,.25],[2,-.925,0,.55,.25],[3,-.925,.5,.55,.25],[4,-.25,.45,.25,1],[5,.925,.5,.55,.25],[6,.925,0,.55,.25],[7,.925,-.5,.55,.25],[8,.25,-.3,.25,1.3],[9,-.25,-.675,.25,.55]],'1.85 0.55 0.25 0.5 0.675 0.3 0.45 1.3 1'),
 'KTT':('KTT0005B','TO-263-5 (KTT0005B)',[10.16,8.64,4.57],KTT,''),
}
JEDEC = 'JEDEC board'


def divide(vref,top,bottom):
    return vref*(1+top/bottom)


def check_top(vref,vout,bottom,name='R1',low='R2'):
    return f'V_OUT {vout:g} V with {low} {bottom:g} kohm: {name} = {bottom*(vout/vref-1):.4g} kohm (computed)'


def tlv_off(cap,vin,vout):
    """Off time (ns) of the TLV6256x/TPS62A0x models: ramp capacitor, divider and current limits of MinToff."""
    ivin,ivout = vin*259.68/(1038+259.68)/648.68e3,vout*519.2/(2076+519.2)/324.36e3
    return cap*(ivin-.5*ivout)*648.68e3/min(max((.5129*vin-.0214)*1e-6,0),max(8.7002*ivout-1e-7,0))*1e9


OFFTEXT = 'C_U10_C8 0 U10_TOFF_CAP {}p'
def off_equation(cap,vin,vout,ds,lib):
    t = tlv_off(cap*1e-12,vin,vout)
    f = (1-vout/vin)/t*1e6
    return dict(expr=f't_off = {cap}p*0.2001*(V_IN - V_OUT)/min(0.5129u*V_IN - 0.0214u, 8.7002*0.6168u*V_OUT - 0.1u) (A, F, V, s): the low side stays on this long, then the peak-current comparator ends the on time; f = (1 - V_OUT/V_IN)/t_off',
                src='model',loc=lib+' MinToff: C_U10_C8, E_U10_ABM1-ABM4, G_U10_ABM2I4',method='model',
                check=f'V_IN {vin:g} V, V_OUT {vout:g} V: t_off {t:.0f} ns, f {f:.0f} kHz before the comparator, latch and driver delays of the model, which lengthen both phases; data sheet {ds} (computed).')


def fam(**k):
    return k


TLV_NOTE = 'no minimum on time in the data sheet: the off time is timed and the on time ends at the peak current; in light load the part skips pulses'
STOCK = dict(key='stock',reason='not looked up: the distributor listings this library used before are not open to automated requests')
PFM_IQ = dict(quiescent_uA='the data sheet prints it for the PFM versions only; this version runs in forced PWM and draws its switching current at no load')
F = {}
F['tlv62569'] = fam(
 family='TLV62569/TLV62569P (one data sheet); 1-A sister part TLV62568',lib='SLVMBW3',lib_title='TLV62569 PSpice transient model',
 parts={'TLV62569DBVR':dict(pkg='DBV5',pins='EN GND SW VIN FB',rows='''current_limit_A|5|3//|1|high side, VIN 5 V, TJ 25 C|type:peak (high side) ; note:minimum only
soft_start_ms|4|/800/|0.001|DBV version
theta_ja_K_W|4|/188.2/|1|JEDEC board
theta_jc_top_K_W|4|/137.5/|1|JEDEC board
theta_jb_K_W|4|/41.2/|1|JEDEC board
psi_jt_K_W|4|/31.4/|1|JEDEC board
psi_jb_K_W|4|/40.6/|1|JEDEC board'''),
  'TLV62569DRLR':dict(pkg='DRL',pins='FB GND VIN SW EN NC',rows='''current_limit_A|5|2.5//|1|high side, VIN 5 V, TJ 25 C|type:peak (high side) ; note:minimum only; the SOT-23 versions have 3 A
soft_start_ms|4|/900/|0.001|DRL version
theta_ja_K_W|4|/146.3/|1|JEDEC board
theta_jc_top_K_W|4|/51.0/|1|JEDEC board
theta_jb_K_W|4|/27.0/|1|JEDEC board
psi_jt_K_W|4|/2.2/|1|JEDEC board
psi_jb_K_W|4|/27.6/|1|JEDEC board''')},
 summary='2.5-5.5 V input, 2 A synchronous step-down converter with integrated 100/60 mohm switches, 1.5 MHz adaptive off time with peak current control, pulse skipping at light load, 0.6 V reference, internal compensation',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6|1|VIN, EN, PG
vout_V|4|0.6///|1|up to VIN
iout_max_A|4|//2|1|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|3|-40//150|1|junction temperature
quiescent_uA|4|/35/|1|not switching, VIN 5 V, TJ 25 C
shutdown_uA|4|/0.1/2|1|EN 0 V
uvlo_falling_V|4|/2.3/2.45|1|VIN falling
uvlo_hysteresis_mV|4|/100/|1|VIN rising
tsd_C|4|/150/|1|junction temperature rising
en_high_V|4|/0.95/1.2|1|VIN 2.5 to 5.5 V
en_low_V|4|0.4/0.85/|1|VIN 2.5 to 5.5 V
reference_V|4|0.588/0.6/0.612|1|VIN 5 V, TJ 25 C
switch_high_side_mohm|5|/100/|1|VIN 5 V, TJ 25 C
switch_low_side_mohm|5|/60/|1|VIN 5 V, TJ 25 C
clock_kHz|5|/1.5/|1000|VOUT 2.5 V, VIN 5 V|note:typical only; set by the adaptive off time, not by an oscillator''',
 model='''model_reference_V|0.6|reference after soft start|LIMIT(V(U3_N16639490), 0, 0.6)
model_current_limit_A|3.5|COMP clamp 1.2225 V on the peak-current command, which is itself limited to 3.5 A|LIMIT(((V(COMP)-0.61)/3.5k)*20000,0,3.5)
model_current_sense_gain_A_V|5.714|COMP to peak switch current, zero at COMP 0.61 V: 20000/3.5k|LIMIT(((V(COMP)-0.61)/3.5k)*20000,0,3.5)|computed
model_ea_gm_uS|40|output limited to +/-2 uA|LIMIT((V(INT_REF) - V(FB))*40u, -2u,2u)
model_comp_rc_kohm|90|in series with model_comp_cc_pF from COMP to ground|R_U4_Rc1 0 U4_N167762860 90k
model_comp_cc_pF|40|in series with model_comp_rc_kohm|C_U4_Cc1 U4_N167762860 COMP 40p
model_comp_cp_pF|0.75|COMP to ground|C_U4_Cc2 0 COMP 750f
model_comp_clamp_V|1.2225|upper clamp of COMP|V_U4_V6 U4_N7407271 0 1.2225
model_uvlo_rising_V|2.45|0.1 V hysteresis|(V(U30_UVLO_OUT) * -100m + 2.45)
model_en_rising_V|0.9|0.1 V hysteresis|(V(U30_EN_LOGIC) * -0.1) + 0.9
model_ss_current_uA|1.1|into 0.828 nF; SS_TR reaches the 0.6 V reference shape at 0.8 V|G_U3_ABMII1''',
 partly_closed=True,
 libcheck=OFFTEXT.format('1.35'),
 equations=dict(clock_setting=dict(expr='No setting pin: adaptive off time for 1.5 MHz typ (V_OUT 2.5 V); see off_time for the law the vendor model uses',src='ds',loc='p. 5 fSW; p. 6 overview',method='text'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2); R2 at most 200 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 9 setting the output voltage',check=check_top(.6,1.8,100)),
  off_time=lambda lib:off_equation(1.35,5,2.5,'1.5 MHz typ',lib)),
 gaps=[('on_time_min_ns',TLV_NOTE)],parts_note='typical application 2.2 uH, 10 uF output, 4.7 uF input',
 ext='''inductor_uH|9|/2.2/|1|typical application|text
cout_uF|9|/10/|1|typical application|text
cin_uF|9|/4.7/|1|typical application|text''')
F['tlv62568'] = fam(
 family='TLV62568/TLV62568P (one data sheet); 2-A sister part TLV62569',lib='SLVMBV4',lib_title='TLV62568 PSpice transient model',
 parts={'TLV62568DBVR':dict(pkg='DBV5',pins='EN GND SW VIN FB',rows='''soft_start_ms|5|/700/|0.001|DBV version
theta_ja_K_W|4|/191.6/|1|JEDEC board
theta_jc_top_K_W|4|/141.4/|1|JEDEC board
theta_jb_K_W|4|/44.5/|1|JEDEC board
psi_jt_K_W|4|/34.5/|1|JEDEC board
psi_jb_K_W|4|/43.9/|1|JEDEC board'''),
  'TLV62568DRLR':dict(pkg='DRL',pins='FB GND VIN SW EN NC',rows='''soft_start_ms|5|/900/|0.001|DRL version
theta_ja_K_W|4|/149.8/|1|JEDEC board
theta_jc_top_K_W|4|/45.7/|1|JEDEC board
theta_jb_K_W|4|/31.1/|1|JEDEC board
psi_jt_K_W|4|/1.3/|1|JEDEC board
psi_jb_K_W|4|/31.7/|1|JEDEC board''')},
 summary='2.5-5.5 V input, 1 A synchronous step-down converter with integrated 150/100 mohm switches, 1.5 MHz adaptive off time with peak current control, pulse skipping at light load, 0.6 V reference, internal compensation',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, EN, PG
vout_V|4|0.6///|1|up to VIN
iout_max_A|4|//1|1|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
quiescent_uA|5|/35/|1|not switching, VIN 5 V, TJ 25 C
shutdown_uA|5|/0.1/2|1|EN 0 V
uvlo_falling_V|5|/2.3/2.45|1|VIN falling
uvlo_hysteresis_mV|5|/100/|1|VIN rising
tsd_C|5|/150/|1|junction temperature rising
en_high_V|5|/0.95/1.2|1|VIN 2.5 to 5.5 V
en_low_V|5|0.4/0.85/|1|VIN 2.5 to 5.5 V
reference_V|5|0.588/0.6/0.612|1|VIN 5 V, TJ 25 C
switch_high_side_mohm|5|/150/|1|VIN 5 V, TJ 25 C
switch_low_side_mohm|5|/100/|1|VIN 5 V, TJ 25 C
current_limit_A|5|1.5//|1|high side, VIN 5 V, TJ 25 C|type:peak (high side) ; note:minimum only
clock_kHz|5|/1.5/|1000|VOUT 1.8 V, VIN 5 V|note:typical only; set by the adaptive off time, not by an oscillator''',
 model='''model_reference_V|0.6|reference after soft start|LIMIT(V(U3_N16639490), 0, 0.6)
model_current_limit_A|2|the peak-current command stops at 2 A; the 1.2 V COMP clamp alone would allow 2.36 A|LIMIT(((V(COMP)-0.61)/2.5k)*10000,0,2)
model_current_sense_gain_A_V|4|COMP to peak switch current, zero at COMP 0.61 V: 10000/2.5k|LIMIT(((V(COMP)-0.61)/2.5k)*10000,0,2)|computed
model_ea_gm_uS|40|output limited to +/-2 uA|LIMIT((V(INT_REF) - V(FB))*40u, -2u,2u)
model_comp_rc_kohm|200|in series with model_comp_cc_pF from COMP to ground|R_U4_Rc1 0 U4_N167721960 200k
model_comp_cc_pF|40|in series with model_comp_rc_kohm|C_U4_Cc1 U4_N167721960 COMP 40p
model_comp_cp_pF|0.5|COMP to ground|C_U4_Cc2 0 COMP 500f
model_comp_clamp_V|1.2|upper clamp of COMP|V_U4_V6 U4_N7407271 0 1.2
model_uvlo_rising_V|2.45|0.1 V hysteresis|(V(U30_UVLO_OUT) * -100m + 2.45)
model_en_rising_V|0.9|0.1 V hysteresis|(V(U30_EN_LOGIC) * -0.1) + 0.9
model_ss_current_uA|1.1|into 1 nF; SS_TR reaches the 0.6 V reference shape at 0.8 V|G_U3_ABMII1''',
 partly_closed=True,
 libcheck=OFFTEXT.format('1.46'),
 equations=dict(clock_setting=dict(expr='No setting pin: adaptive off time for 1.5 MHz typ (V_OUT 1.8 V); see off_time for the law the vendor model uses',src='ds',loc='p. 5 fSW; p. 6 overview',method='text'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2); R2 at most 200 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 9-10 setting the output voltage',check=check_top(.6,1.8,100)),
  off_time=lambda lib:off_equation(1.46,5,1.8,'1.5 MHz typ',lib)),
 gaps=[('on_time_min_ns',TLV_NOTE)],
 ext='''inductor_uH|9|/2.2/|1|typical application|text
cout_uF|9|/10/|1|typical application|text
cin_uF|9|/4.7/|1|typical application|text''')
F['tlv62565'] = fam(
 family='TLV62565/TLV62566 (one data sheet; the TLV62566 has PG in place of EN)',locked=['SLVMA94'],
 parts={'TLV62565DBVR':dict(pkg='DBV5',pins='EN GND SW VIN FB',rows='')},
 summary='2.7-5.5 V input, 1.5 A synchronous step-down converter with integrated 173/105 mohm switches, 1.5 MHz constant on time with valley current control, pulse skipping at light load, 0.6 V reference, internal compensation',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN, EN, PG
vout_V|5|0.6///|1|up to DMAX x VIN
tj_max_C|4|-40//150|1|absolute maximum junction temperature; the sheet recommends TA -40 to 85 C and gives no recommended TJ
theta_ja_K_W|4|/208.3/|1|JEDEC board
theta_jc_top_K_W|4|/73.7/|1|JEDEC board
theta_jb_K_W|4|/36.1/|1|JEDEC board
psi_jt_K_W|4|/2.3/|1|JEDEC board
psi_jb_K_W|4|/35.3/|1|JEDEC board
quiescent_uA|5|/50/|1|IOUT 0, not switching, VIN 3.6 V
shutdown_uA|5|/0.1/1|1|EN low
uvlo_falling_V|5|/2.2/2.3|1|VIN falling
uvlo_hysteresis_mV|5|/200/|1|VIN rising
tsd_C|5|/150/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling
en_high_V|5|1.2//|1|minimum high-level input, VIN 2.7 to 5.5 V
en_low_V|5|//0.4|1|maximum low-level input, VIN 2.7 to 5.5 V
reference_V|5|0.588/0.6/0.612|1|PWM operation, TA -40 to 85 C
fb_bias_nA|5|/10/100|1|VFB 0.6 V
switch_high_side_mohm|5|/173/|1|ISW 500 mA, VIN 3.6 V
switch_low_side_mohm|5|/105/|1|ISW 500 mA, VIN 3.6 V
current_limit_A|5|1.5/1.7/|1|low side, VIN 3.6 V|type:valley (low side) ; note:the control loop limits the valley; the high side also stops at current_limit_peak_A
current_limit_peak_A|5|1.8/2.0/|1|high side, VIN 3.6 V|type:peak (high side)
duty_max_pct|5|/95/|1|maximum duty cycle
off_time_min_ns|5|/40/|1|minimum off time
clock_kHz|5|/1.5/|1000|VIN 3.6 V|note:typical only; set by the on time''',
 equations=dict(clock_setting=dict(expr='No setting pin: 1.5 MHz typ from an on time that follows the input and output voltage',src='ds',loc='p. 5 fSW; p. 7 overview',method='text'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground; 120 kohm gives 5 uA in the divider)',src='ds',loc='p. 12 setting the output voltage',check=check_top(.6,1.8,120))),
 gaps=[('on_time_min_ns','no minimum on time in the data sheet; at 1.5 MHz the nominal on time is V_OUT/V_IN x 667 ns')],
 ext='')
F['tps62a02'] = fam(
 family='TPS62A01/TPS62A02 (1 A/2 A); suffix A: forced PWM, N: output sense pin; one data sheet',lib='SLUM827',lib_title='TPS62A02 PSpice transient model',
 parts={'TPS62A02DRLR':dict(pkg='DRL',pins='GND SW VIN EN FB PG',rows='''current_limit_valley_A|5|/4.2/|1|low side, DRL version|type:valley (low side)
theta_ja_K_W|4|/157.3/|1|JEDEC board
theta_jc_top_K_W|4|/92.2/|1|JEDEC board
theta_jb_K_W|4|/45.6/|1|JEDEC board
psi_jt_K_W|4|/4.0/|1|JEDEC board
psi_jb_K_W|5|/45.0/|1|JEDEC board''',mode='power save mode at light load'),
  'TPS62A02ADRLR':dict(pkg='DRL',pins='GND SW VIN EN FB PG',rows='''current_limit_valley_A|5|/4.2/|1|low side, DRL version|type:valley (low side)
theta_ja_K_W|4|/157.3/|1|JEDEC board
theta_jc_top_K_W|4|/92.2/|1|JEDEC board
theta_jb_K_W|4|/45.6/|1|JEDEC board
psi_jt_K_W|4|/4.0/|1|JEDEC board
psi_jb_K_W|5|/45.0/|1|JEDEC board''',mode='forced PWM (A version)')},
 summary='2.5-5.5 V input, 2 A synchronous step-down converter with integrated 100/67 mohm switches, 2.4 MHz adaptive off time with peak current control, {mode}, 0.6 V reference, internal compensation, power good',
 rows='''vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.5|1|VIN, EN, PG
vout_V|4|0.6///|1|up to VIN
iout_max_A|4|//2|1|TPS62A02; continuous 2 A below VIN 3.3 V or above TA 85 C may reach thermal shutdown
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
quiescent_uA|5|/23/|1|not switching, EN high, VFB 610 mV
shutdown_uA|5|/0.01/2|1|EN low
uvlo_rising_V|5|2.3/2.4/2.5|1|VIN rising
uvlo_falling_V|5|2.2/2.3/2.4|1|VIN falling
en_high_V|5|1.2//|1|EN rising
en_low_V|5|//0.4|1|EN falling
reference_V|5|591/600/609|0.001|PWM mode, TJ -40 to 125 C
fb_leakage_nA|5|//100|1|VFB 0.6 V
clock_kHz|5|/2400/|1|PWM operation, VIN 5 V, VOUT 1.8 V|note:typical only; set by the adaptive off time, not by an oscillator
soft_start_ms|5|//1|1|EN high to VFB 0.56 V
switch_high_side_mohm|5|/100/|1|VIN 5 V
switch_low_side_mohm|5|/67/|1|VIN 5 V
current_limit_A|5|2.7/3.4/|1|TPS62A02|type:peak (high side)
tsd_C|6|/170/|1|junction temperature rising
tsd_hysteresis_C|6|/20/|1|junction temperature falling''',
 model='''model_reference_V|0.6|reference after soft start|E_U3_E11 INT_REF 0 U3_N16785317 0 600m
model_current_limit_A|3.074|COMP clamp 1.148 V: (1.148 - 0.61) x 5.714 A/V; 0.90 A in hiccup (0.7675 V)|IF(V(HICCUP)<0.5,1.148,0.7675)|computed
model_current_sense_gain_A_V|5.714|COMP to peak switch current, zero at COMP 0.61 V: 20000/3.5k|LIMIT(((V(COMP)-0.61)/3.5k)*20000,0,3.5)|computed
model_ea_gm_uS|40|output limited to +/-2 uA|LIMIT((V(INT_REF) - V(FB))*40u, -2u,2u)
model_comp_rc_kohm|200|in series with model_comp_cc_pF from COMP to ground|R_U4_Rc1 0 U4_N167721961 200k
model_comp_cc_pF|40|in series with model_comp_rc_kohm|C_U4_Cc1 COMP U4_N167721961 40p
model_comp_cp_pF|0.5|COMP to ground|C_U4_Cc2 COMP 0 500f
model_comp_clamp_V|1.148|upper clamp of COMP|IF(V(HICCUP)<0.5,1.148,0.7675)
model_uvlo_rising_V|2.45|0.1 V hysteresis|(V(UVLO_OUT) * -100m) + 2.45
model_en_rising_V|0.9|0.1 V hysteresis|(V(U30_EN_LOGIC_IN) * -0.1) + 0.9
model_ss_current_uA|1|into 1 nF: 1 ms to 1 V, which scales to the 0.6 V reference|G_U3_ABMII2
model_switch_high_side_mohm|100|high-side switch|ron:_U7_S32=100m
model_switch_low_side_mohm|67|low-side switch|ron:_U7_S31=67m''',
 libcheck=OFFTEXT.format('0.8'),
 equations=dict(clock_setting=dict(expr='No setting pin: adaptive off time for 2.4 MHz typ (V_IN 5 V, V_OUT 1.8 V); see off_time for the law the vendor model uses',src='ds',loc='p. 5 fSW; p. 8 overview',method='text'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2); R2 at most 100 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 12 setting the output voltage',check=check_top(.6,1.8,100)),
  off_time=lambda lib:off_equation(.8,5,1.8,'2.4 MHz typ',lib)),
 gaps=[('on_time_min_ns',TLV_NOTE.replace('; in light load the part skips pulses',''))],
 notes=['Current limit: 32 high-side trips in a row start hiccup, with about 100 us off (p. 9).'],
 ext='''inductor_uH|4|/1.0/|1|effective inductance, recommended operating conditions
cout_uF|4|10//|1|VOUT 1.8 V or more; 22 uF from 1.2 V, 44 uF below 1.2 V''')
F['lm3671'] = fam(
 family='LM3671 (fixed 1.1 to 3.3 V and adjustable versions, one data sheet)',locked=['SNVM066'],lock_note='TINA-TI model only; no PSpice library',
 parts={'LM3671MF-3.3/NOPB':dict(pkg='DBV5',pins='VIN GND EN FB SW',vout=3.3,rows=''),
        'LM3671MF-ADJ/NOPB':dict(pkg='DBV5',pins='VIN GND EN FB SW',rows='')},
 summary='2.7-5.5 V input, 600 mA synchronous step-down converter with integrated 380/250 mohm switches, 2 MHz fixed-frequency PWM with voltage feed-forward and PFM at light load, {out}, internal compensation',
 rows='''vin_V|5|2.7//5.5|1|recommended operating conditions; above VOUT plus the dropout for outputs from 1.8 V
vin_abs_max_V|4|-0.2//6|1|VIN
iout_max_A|5|0//600|0.001|recommended load current
tj_max_C|5|-40//125|1|operating junction temperature (also the absolute maximum)
theta_ja_K_W|5|/165.7/|1|4-layer board
theta_jc_top_K_W|5|/116.6/|1|JEDEC board
theta_jb_K_W|5|/26.8/|1|JEDEC board
psi_jt_K_W|5|/13.3/|1|JEDEC board
psi_jb_K_W|5|/26.3/|1|JEDEC board
quiescent_uA|6|/16/35|1|no load, not switching (PFM); max over -40 to 125 C
shutdown_uA|6|/0.01/1|1|EN 0 V; max over -40 to 125 C
reference_V|6|/0.5/|1|internal reference; feedback accuracy +/-4 % in PWM over -40 to 125 C
switch_high_side_mohm|6|/380/500|1|VIN = VGS 3.6 V
switch_low_side_mohm|6|/250/400|1|VIN = VGS 3.6 V
current_limit_A|6|830/1020/1150|0.001|open loop; limits over -40 to 125 C|type:peak (high side)
en_high_V|6|1//|1|minimum high-level input
en_low_V|6|//0.4|1|maximum low-level input
clock_kHz|6|1.6/2/2.6|1000|PWM mode; limits over -40 to 125 C
tsd_C|6|/150/|1|disengages at 130 C''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 2 MHz typ (1.6 to 2.6 MHz); no setting pin',src='ds',loc='p. 6 oscillator frequency',method='table'),
  output_setting=dict(expr='Adjustable version: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground). Fixed versions: FB goes to V_OUT, the divider is inside',src='ds',loc='p. 3 FB pin; p. 6 VREF',check=check_top(.5,1.5,200))),
 gaps=[('on_time_min_ns','not in the data sheet')],
 ext='')
LM2596_ROWS = '''vin_V|5|4.5//40|1|operating conditions
vin_abs_max_V|5|//45|1|supply voltage
iout_max_A|6|//3|1|system test range 0.2 to 3 A
tj_max_C|5|-40//125|1|operating temperature
tj_abs_max_C|5|//150|1|junction temperature
theta_ja_K_W|5|/50/|1|TO-263 tab on 0.5 in2 of 1 oz copper; see theta_ja_3in2_K_W
theta_ja_3in2_K_W|5|/30/|1|TO-263 with the larger copper area of note 6
theta_jc_top_K_W|5|/2/|1|JEDEC
quiescent_uA|7|/5/10|1000|not switching (feedback above its threshold), TJ 25 C
shutdown_uA|7|/80/200|1|ON/OFF 5 V, TJ 25 C; 250 uA max over temperature
switch_vce_sat_V|7|/1.16/1.4|1|IOUT 3 A, TJ 25 C; 1.5 V max over temperature|note:bipolar output stage: a voltage drop, not a resistance
current_limit_A|7|3.6/4.5/6.9|1|TJ 25 C; 3.4 to 7.5 A over temperature|type:peak (switch), pulse by pulse
clock_kHz|7|127/150/173|1|TJ 25 C; 110 to 173 kHz over temperature|note:falls in current limit
duty_max_pct|7|/100/|1|switch always on
switch_leakage_uA|7|//50|1|output 0 V, VIN 40 V
en_low_V|7|0.6/1.3/|1|ON/OFF low = regulator on; limit over temperature
en_high_V|7|/1.3/2|1|ON/OFF high = regulator off; limit over temperature'''
LM2596_MODEL = r'''model_current_limit_A|4.55|pulse limit: 0.20 V across 0.044 ohm|re:V_U2_V1 \S+ \S+ 0.20\b|computed
model_current_limit_second_A|5.0|second comparator, 0.22 V across 0.044 ohm; raises the clock-capacitor current|re:V_U2_V2 \S+ \S+ 0.22\b|computed
model_ea_gm_uS|380|output limited to +/-20 uA|*380u, 20u, -20u)
model_ea_ro_Mohm|0.65|error-amplifier output resistance|R_U1_R7 0 U1_ERROR_AMP_OUT 650k
model_comp_rc_kohm|15|in series with model_comp_cc_nF|re:R_U1_R6 \S+ U1_ERROR_AMP_OUT 15k
model_comp_cc_nF|4|in series with model_comp_rc_kohm|re:C_U1_C3 \S+ 0 4n
model_comp_cp_pF|15|error-amplifier output to ground|C_U1_C2 U1_ERROR_AMP_OUT 0 15p
model_reference_V|1.235|reference after soft start|re:E_U1_ABM2 U1_VREF 0 VALUE \{ IF\(\S+<1.235'''
TO263 = 'VIN;OUTPUT (switch);GROUND;FEEDBACK;ON/OFF'
F['lm2596'] = fam(
 family='LM2596 (fixed 3.3, 5, 12 V and adjustable, one data sheet)',lib='SNVMA65',lib_title='LM2596 3.3-V PSpice transient model',locked=['SNVMA66'],
 libs={'5.0':('SNVMA62','LM2596 5-V PSpice transient model'),'12':('SNVMA63','LM2596 12-V PSpice transient model')},
 parts={'LM2596S-3.3/NOPB':dict(pkg='KTT',pins=TO263,vout=3.3,rows='output_V|6|3.168/3.3/3.432|1|VIN 4.75 to 40 V, load 0.2 to 3 A, TJ 25 C; 3.135 to 3.465 V over temperature',model=r'model_feedback_top_kohm|4.2|FEEDBACK to the error amplifier input, 2.5 kohm to ground|R_RFB2 FB_INT FB 4.2k'),
  'LM2596S-5.0/NOPB':dict(pkg='KTT',pins=TO263,vout=5,lib='5.0',rows='output_V|6|4.8/5/5.2|1|VIN 7 to 40 V, load 0.2 to 3 A, TJ 25 C; 4.75 to 5.25 V over temperature',model=r'model_feedback_top_kohm|7.63|FEEDBACK to the error amplifier input, 2.5 kohm to ground|re:R_RFB2 FB FB_INT 7.63k'),
  'LM2596S-12/NOPB':dict(pkg='KTT',pins=TO263,vout=12,lib='12',rows='output_V|6|11.52/12/12.48|1|VIN 15 to 40 V, load 0.2 to 3 A, TJ 25 C; 11.4 to 12.6 V over temperature',model=r'model_feedback_top_kohm|21|FEEDBACK to the error amplifier input, 2.4 kohm to ground|re:R_RFB2 FB FB_INT 21k'),
  'LM2596S-ADJ/NOPB':dict(pkg='KTT',pins=TO263,rows='fb_bias_nA|7|/10/50|1|VFB 1.3 V, TJ 25 C; 100 nA max over temperature',model='',note='The vendor model of the adjustable version is encrypted; the model values are those of the 3.3 V version, which shares the control circuit.')},
 summary='4.5-40 V input, 3 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 150 kHz fixed frequency, voltage-mode control with internal compensation, {out}, ON/OFF pin',
 rows=LM2596_ROWS+'\nreference_V|6|1.193/1.23/1.267|1|adjustable version, VIN 4.5 to 40 V, TJ 25 C; 1.18 to 1.28 V over temperature',model=LM2596_MODEL,
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 150 kHz typ (127 to 173 kHz at 25 C); no setting pin',src='ds',loc='p. 7 oscillator frequency',method='table'),
  output_setting=dict(expr='Adjustable version: V_OUT = 1.23 V*(1 + R2/R1) (R1 from FEEDBACK to ground, about 1 kohm; R2 from V_OUT). Fixed versions: FEEDBACK goes to V_OUT',src='ds',loc='adjustable-output design procedure',check=check_top(1.23,5,1,'R2','R1'))),
 gaps=[('on_time_min_ns','the sheet gives a minimum duty of 0 % and no minimum on time')],
 ext='')
TO220 = dict(pkg=None,pkgname='TO-220-5',nolands='through-hole package: the sheet gives no land pattern for it')
def through_hole(f,rows,drop,**k):
    """The versions of a TO-263 family in TO-220: the same chip, its own thermal rows."""
    for m,p in list(f['parts'].items()):
        q = dict(p,**{**TO220,**k},dropmodel=drop,rows='\n'.join(filter(None,[p['rows'],rows])))
        f['parts'][m.replace('S-','T-')] = q
through_hole(F['lm2596'],'theta_ja_K_W|5|/50/|1|TO-220 upright, no heat sink, on about 1 in2 of 1 oz copper\ntheta_jc_top_K_W|5|/2/|1|TO-220',['theta_ja_3in2_K_W'],body=[14.99,10.16,4.57])

LM2576_MODEL = r'''model_current_limit_A|5.8|0.058 V across 0.01 ohm|V_U_V2 VIN1 U_N16793849 0.058|computed
model_switch_drop_V|0.735|constant part of the output-stage drop|re:V_V2 \S+ OUT 0.735
model_switch_resistance_mohm|225.5|on resistance 0.2155 ohm plus the 0.01 ohm sense resistor; with model_switch_drop_V 1.41 V at 3 A|ron:_S1=0.2155|computed
model_reference_V|1.23|reference|V_V1 REF 0 1.23
model_ea_gain_V_V|50|closed loop of the error amplifier: 30k over 600 ohm, pole of 2.229 kohm and 1 uF inside the loop|R_EA_R2 EA_N00234 EA_N00312 30k|computed
model_foldback_fb_V|0.58|below this feedback voltage the oscillator runs at 17.602/83.33 of its rate|IF(V(FB1)<0.58,17.602m,83.33m)'''
F['lm2576'] = fam(
 family='LM2576/LM2576HV (fixed 3.3, 5, 12, 15 V and adjustable; the HV version takes 60 V)',lib='SNVMB27',lib_title='LM2576 PSpice transient model',locked=['SNVMB28'],
 parts={'LM2576S-3.3/NOPB':dict(pkg='KTT',pins=TO263,vout=3.3,rows='output_V|5|3.168/3.3/3.432|1|VIN 6 to 40 V, load 0.5 to 3 A, TJ 25 C; 3.135 to 3.465 V over temperature'),
  'LM2576S-5.0/NOPB':dict(pkg='KTT',pins=TO263,vout=5,rows='output_V|5|4.8/5/5.2|1|VIN 8 to 40 V, load 0.5 to 3 A, TJ 25 C; 4.75 to 5.25 V over temperature'),
  'LM2576S-12/NOPB':dict(pkg='KTT',pins=TO263,vout=12,rows='output_V|5|11.52/12/12.48|1|VIN 15 to 40 V, load 0.5 to 3 A, TJ 25 C; 11.4 to 12.6 V over temperature'),
  'LM2576S-ADJ/NOPB':dict(pkg='KTT',pins=TO263,rows='')},
 summary='up to 40 V input, 3 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 52 kHz fixed frequency, voltage-mode control with internal compensation, {out}, ON/OFF pin',
 rows='''vin_V|4|//40|1|recommended operating conditions; the minimum follows the output (6 V for 3.3 V, 8 V for 5 V, 15 V for 12 V)
vin_abs_max_V|4|//45|1|supply voltage
iout_max_A|5|//3|1|system test range 0.5 to 3 A
tj_max_C|4|-40//125|1|recommended operating temperature
tj_abs_max_C|4|//150|1|junction temperature
theta_ja_K_W|4|/42.6/|1|TO-263
theta_jc_top_K_W|4|/43.3/|1|TO-263
theta_jb_K_W|4|/22.4/|1|TO-263
theta_jc_bot_K_W|4|/0.4/|1|TO-263
reference_V|6|1.193/1.23/1.267|1|adjustable version, VIN 8 to 40 V, load 0.5 to 3 A, TJ 25 C; 1.18 to 1.28 V over temperature
clock_kHz|6|47/52/58|1|TJ 25 C; 42 to 63 kHz over temperature|note:about 11 kHz in current limit or short circuit
switch_vce_sat_V|7|/1.4/1.8|1|IOUT 3 A, TJ 25 C; 2 V max over temperature|note:bipolar output stage: a voltage drop, not a resistance
duty_max_pct|7|93/98/|1|switch on
current_limit_A|7|4.2/5.8/6.9|1|TJ 25 C; 3.5 to 7.5 A over temperature|type:peak (switch), pulse by pulse
quiescent_uA|7|/5/10|1000|not switching
shutdown_uA|7|/50/200|1|ON/OFF 5 V''',model=LM2576_MODEL,
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 52 kHz typ (47 to 58 kHz at 25 C); no setting pin',src='ds',loc='p. 6 oscillator frequency',method='table'),
  output_setting=dict(expr='Adjustable version: V_OUT = 1.23 V*(1 + R2/R1) (R1 from FEEDBACK to ground, 1 to 5 kohm; R2 from V_OUT). Fixed versions: FEEDBACK goes to V_OUT',src='ds',loc='p. 22 design procedure',check=check_top(1.23,10,1,'R2','R1')+'; the sheet finds 7.13 kohm')),
 gaps=[('on_time_min_ns','the sheet gives a minimum duty of about 5 % (2 % in the 11 kHz short-circuit mode) and no minimum on time'),('vin_V.min','depends on the output version; see the condition')],
 ext='')
LMR = r'''model_ea_ro_Mohm|{ro}|COMP to ground|re:R_U\d_R294 0 COMP {ro}Meg
model_comp_rc_kohm|{rc}|in series with model_comp_cc_pF from COMP to ground|re:R_U\d_R4 \S+ COMP {rc}k
model_comp_cc_pF|180|in series with model_comp_rc_kohm|re:C_U\d_C5 0 \S+ 180p
model_comp_cp_pF|{cp}|COMP to ground|re:C_U\d_C172 0 COMP {cp}p
model_current_sense_gain_A_V|2.499|COMP to peak switch current: 3 x 10 x 8.33k/100k|((V(COMP) /100k) - 5u)*3|computed
model_current_limit_A|1.2|144 uA x 8.33 kohm|* 10) -9u,11u,144u)|computed
model_en_rising_V|{en}|SHDN|IF(V(SHDN) <{en},0,1)
model_uvlo_rising_V|3.6|0.3 V hysteresis|re:V_U1\d_V64 \S+ 0 3.6
model_boot_uvlo_V|3.0|CB to SW|IF((V(CB) - V(SW)) < 3.0,0,1)
model_ss_current_uA|2|into 9.8 nF: 3.75 ms to the 0.765 V reference|IF(V(U4_N7406804) > 0.5,2u,0)
model_switch_high_side_mohm|900|high-side switch|ron:{sw}=900m'''
def lmr(**k):
    return re.sub(r'\{(\w+)\}',lambda m:k[m[1]],LMR)


through_hole(F['lm2576'],'theta_ja_K_W|4|/32.4/|1|TO-220\ntheta_jc_top_K_W|4|/41.2/|1|TO-220\ntheta_jb_K_W|4|/17.6/|1|TO-220\ntheta_jc_bot_K_W|4|/0.4/|1|TO-220',[],body=[16.51,10.67,4.83],nolands='through-hole package: pads 1.45 x 2 mm with 1.2 mm holes at 1.7 mm pitch (p. 42 KC0005A)')

F['lmr16006'] = fam(
 family='LMR16006X (700 kHz) and LMR16006Y (2.1 MHz), one data sheet',lib='SNVM690',lib_title='LMR16006X PSpice transient model',libs={'Y':('SNVM691','LMR16006Y PSpice transient model')},
 parts={'LMR16006XDDCR':dict(pkg='DDC',pins='CB GND FB SHDN VIN SW',rows='clock_kHz|5|595/700/805|1|X version\nduty_max_pct|5|/96/|1|X version',f='700 kHz',model=lmr(ro='125.3',rc='270',cp='0.909',en='1.25',sw='_U8_S30')),
  'LMR16006YDDCR':dict(pkg='DDC',pins='CB GND FB SHDN VIN SW',lib='Y',rows='clock_kHz|5|1785/2100/2415|1|Y version\nduty_max_pct|5|/97/|1|Y version',f='2.1 MHz',model=lmr(ro='125',rc='150',cp='1.15749',en='2.5',sw='_U14_S30'),note='The vendor model of the Y version enables at SHDN 2.5 V; the data sheet gives 1.25 V for both versions.')},
 summary='4-60 V input, 600 mA non-synchronous (external Schottky) step-down converter with an integrated 0.9 ohm high-side switch, {f} fixed-frequency peak current mode, 0.765 V reference, internal compensation and soft start',
 rows='''vin_V|5|4//60|1|operating input voltage
vin_abs_max_V|4|-0.3//65|1|VIN
sw_abs_max_V|4|-0.3//65|1|SW; -2 V below 30 ns
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/102/|1|3 in x 3 in, 4 layers, 2 oz copper
theta_jc_top_K_W|4|/36.9/|1|3 in x 3 in, 4 layers, 2 oz copper
theta_jb_K_W|4|/28.4/|1|3 in x 3 in, 4 layers, 2 oz copper
quiescent_uA|5|/28/|1|no load, VIN 12 V, not switching
shutdown_uA|5|/1/3|1|SHDN 0 V
uvlo_rising_V|5|//4|1|VIN rising
uvlo_falling_V|5|3//|1|VIN falling
en_rising_V|5|1.05/1.25/1.38|1|SHDN rising
en_pullup_uA|5|/1/|1|SHDN 0.9 V
en_hysteresis_current_uA|5|/3/|1|added above the threshold
switch_high_side_mohm|5|/900/|1|VIN 12 V, CB to SW 5.8 V
reference_V|5|0.747/0.765/0.782|1|TJ -40 to 125 C
current_limit_A|5|/1200/1700|0.001|VIN 12 V, TJ 25 C typ; max over temperature|type:peak (high side)
on_time_min_ns|5|/80/|1|fSW 2.1 MHz|note:guaranteed by design; typical only
tsd_C|5|/170/|1|junction temperature rising
tsd_hysteresis_C|5|/10/|1|junction temperature falling''',
 equations=dict(clock_setting=dict(expr='Fixed by the version: X 700 kHz (595 to 805), Y 2.1 MHz (1785 to 2415); no setting pin. The model lowers the frequency with the feedback voltage in overload',src='ds',loc='p. 5 fSW',method='table'),
  output_setting=dict(expr='V_OUT = 0.765 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 9 setting the output voltage; p. 3 FB pin',check=check_top(.765,3.3,10))),
 ext='')
F['tps62175'] = fam(
 family='TPS62175 (adjustable) and TPS62177 (fixed 3.3 V), one data sheet',lib='SLVM636',lib_title='TPS62175 PSpice transient model',
 parts={'TPS62175DQCR':dict(pkg=None,pkgname='WSON-10 (DQC), 2 x 3 mm, exposed pad',body=[3,2,.8],pins='PGND VIN EN NC FB AGND PG SLEEP SW VOS EP',rows='')},
 summary='4.75-28 V input, 500 mA synchronous step-down converter with integrated 850/320 mohm switches, 1 MHz on time that follows VOUT/VIN (DCS-Control), power save and 4.8 uA sleep mode, 0.8 V reference, internal compensation',
 rows='''vin_V|4|4.75//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|VIN
vout_V|5|1//6|1|adjustable version
tj_max_C|4|-40//125|1|operating junction temperature
theta_ja_K_W|4|/61.6/|1|JEDEC board
theta_jc_top_K_W|4|/65.5/|1|JEDEC board
theta_jb_K_W|4|/22.5/|1|JEDEC board
theta_jc_bot_K_W|4|/5.3/|1|JEDEC board
quiescent_uA|5|/22/36|1|EN and SLEEP high, no load, not switching
quiescent_sleep_uA|5|/4.8/10|1|SLEEP low, no load, not switching
shutdown_uA|5|/1.5/5|1|EN low
uvlo_rising_V|5|4.5/4.6/4.7|1|VIN rising
uvlo_falling_V|5|/2.9/|1|VIN falling
tsd_C|5|/150/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling
en_high_V|5|0.9//|1|minimum high-level input
en_low_V|5|//0.3|1|maximum low-level input
switch_high_side_mohm|5|/850/1430|1|VIN 6 V or more
switch_low_side_mohm|5|/320/530|1|VIN 6 V or more
current_limit_A|5|800/1000/1200|0.001|normal operation|type:peak (high side)
current_limit_startup_A|5|450/525/600|0.001|start-up|type:peak (high side)
reference_V|5|/0.8/|1|internal reference; output accuracy +/-1.8 % in PWM
fb_leakage_nA|5|/1/100|1|VFB 0.8 V''',
 model='''on_time_min_ns|90.6|one-shot of 638.3 pF charged to 667 mV by 4.7 mA|I_U2_U2_I1 U2_U2_N19572 U2_U2_N19824 DC 4.7m|computed
model_off_time_min_ns|50|one-shot of 480 fF charged to 667 mV by 6.4 uA|I_U2_U30_I1 U2_U30_N11301 U2_U30_N10915 DC 6.4u|computed
model_switch_high_side_mohm|700|high-side switch|ron:_U2_U7_S3=700m
model_switch_low_side_mohm|300|low-side switch|ron:_U2_U7_S4=300m
model_uvlo_rising_V|4.6|1.7 V hysteresis|(V(U2_U5_N06443) + 4.6)
model_en_threshold_V|0.895|EN and SLEEP|IF((V(EN)-V(PGND)) > 0.895,1,0)''',
 clock=dict(typ=1000,cond='nominal: the on time is V_OUT/V_IN x 1 us in PWM; lower in power save mode',src='ds',loc='p. 10 text',method='computed',note='no tolerance in the data sheet; the electrical table has no switching frequency'),
 equations=dict(clock_setting=dict(expr='t_on = V_OUT/V_IN x 1 us, so 1 MHz in PWM; no setting pin',src='ds',loc='p. 10',method='text',check='V_IN 12 V, V_OUT 3.3 V: t_on 275 ns. Model: 630 kohm x 5.77 pF x V_OUT/4 / V_IN = 909 ns x V_OUT/V_IN, 250 ns (computed).'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 14 setting the output voltage',check=check_top(.8,3.3,100))),
 nolands='the data sheet has no land drawing of the DQC package',
 ext='''inductor_uH|5|/10/|1|condition of the output accuracy and the typical application
cout_uF|6|/22/|1|VOUT 2.5 V or more''')
F['tps61169'] = fam(
 family='TPS61169',lib='SNVMAV9',lib_title='TPS61169 PSpice transient model (Rev. A)',
 parts={'TPS61169DCKR':dict(pkg='DCK',pins='SW GND FB CTRL VIN',rows='')},
 summary='2.7-5.5 V input, up to 38 V output non-synchronous (external Schottky) step-up (boost) white-LED driver with an integrated 40 V, 0.35 ohm switch, 1.2 MHz peak current mode, 204 mV feedback, PWM dimming',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN, CTRL, FB
sw_abs_max_V|4|-0.3//40|1|SW
vout_V|4|//38|1|from VIN up
inductor_uH|4|4.7//10|1|recommended operating conditions
cin_uF|4|1//|1|recommended operating conditions
cout_uF|4|1//10|1|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/263.8/|1|JEDEC high-K board
theta_jc_top_K_W|4|/76.1/|1|JEDEC
theta_jb_K_W|4|/51.4/|1|JEDEC
quiescent_uA|5|/0.3/0.45|1000|enabled, switching at 1.2 MHz, no load|note:switching; the sheet gives no non-switching value
shutdown_uA|5|/1/2|1|CTRL low
uvlo_rising_V|5|//2.6|1|VIN rising
uvlo_falling_V|5|/2/2.3|1|VIN falling
uvlo_hysteresis_mV|5|/200/|1|
en_high_V|5|1.2//|1|CTRL minimum high-level input
en_low_V|5|//0.4|1|CTRL maximum low-level input
reference_V|5|188/204/220|0.001|duty 100 %, TA 25 C or more
fb_bias_uA|5|//2.5|1|VFB 204 mV
switch_low_side_mohm|5|/0.35/0.7|1000|internal 40 V NMOS
clock_kHz|5|0.75/1.2/1.5|1000|VIN 3 V
current_limit_A|5|1.2/1.8/2.4|1|D = DMAX, TA up to 85 C|type:peak
current_limit_startup_A|5|/0.72/|1|first 6.5 ms|type:peak
ovp_V|5|36/37.5/39|1|at SW
tsd_C|5|/160/|1|junction temperature rising
tsd_hysteresis_C|5|/15/|1|junction temperature falling''',
 model=r'''model_switch_low_side_mohm|350|power switch; 20 mohm sense in series|Ron=350m
model_clock_kHz|1233.8|period 0.8105 us|GND PULSE 0 1 0 1n 1n 40n 0.8105u|computed
model_current_limit_A|1.8|0.72 A until the 6.5 ms timer ends|ilim=1.8
model_ovp_V|37.5|at SW|ovp_threshold=37.5
model_uvlo_rising_V|2.0|0.2 V hysteresis|undervoltage_lockout_threshold=2
model_ea_gain_V_V|350|then 4 kohm into 15.86 uF in series with 40 ohm: pole 2.5 Hz, zero 251 Hz|re:E_E1 \S+ GND \S+ FB 350''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 1.2 MHz typ (0.75 to 1.5 MHz); no setting pin',src='ds',loc='p. 5 switching frequency',method='table'),
  output_setting=dict(expr='I_LED = 0.204 V/R_SET at 100 % CTRL duty; V_FB = Duty x 204 mV (5 to 100 kHz on CTRL)',src='ds',loc='p. 9',check=f'20 mA: R_SET = {.204/.02:.3g} ohm (computed)')),
 gaps=[('on_time_min_ns','not in the data sheet')],
 ext='')
F['tps61200'] = fam(
 family='TPS61200 (adjustable), TPS61201 (3.3 V), TPS61202 (5 V), one data sheet',
 parts={'TPS61200DRCR':dict(pkg='DRC',pins='VAUX VOUT L PGND VIN EN UVLO PS GND FB EP',rows='')},
 summary='0.3-5.5 V input, 1.8-5.5 V output synchronous step-up (boost) converter with integrated 150/180 mohm switches, average current mode, down mode when VIN is above VOUT, starts from 0.5 V, 0.5 V feedback',
 rows='''vin_V|5|0.3//5.5|1|recommended operating conditions; 0.5 V to start
vin_startup_V|6|//0.5|1|minimum input voltage at start-up
vin_abs_max_V|5|-0.3//7|1|all pins
vout_V|6|1.8//5.5|1|adjustable version
tj_max_C|5|-40//125|1|operating junction temperature
tj_abs_max_C|5|-40//150|1|junction temperature
theta_ja_K_W|5|/41.2/|1|JEDEC board, DRC
theta_jc_top_K_W|5|/62.8/|1|JEDEC board, DRC
theta_jb_K_W|5|/16.6/|1|JEDEC board, DRC
theta_jc_bot_K_W|5|/4.1/|1|JEDEC board, DRC
reference_V|6|495/500/505|0.001|adjustable version
clock_kHz|6|1250//1650|1|oscillator; no typical value printed
current_limit_A|6|1200/1350/1500|0.001|VOUT 3.3 V|type:average (inductor)
switch_high_side_mohm|6|/180/|1|rectifying switch L to VOUT, VOUT 3.3 V
switch_low_side_mohm|6|/150/|1|main switch L to PGND, VOUT 3.3 V
quiescent_uA|6|/50/70|1|into VOUT, IO 0, VEN = VIN 1.2 V, VOUT = VAUX 3.3 V, PS low|note:VIN takes 1 uA typ (2 max) and VAUX 4 uA typ (6 max) more
shutdown_uA|6|/0.5/1.5|1|into VIN, EN 0 V, VIN 1.2 V; VAUX takes 1 uA typ (2 max) more
uvlo_falling_V|6|235/250/265|0.001|at the UVLO pin
uvlo_rising_V|6|330/350/370|0.001|at the UVLO pin
en_high_V|6|1.2//|1|VIN above 1.5 V; 0.8 x VIN from 0.8 to 1.5 V, 0.9 x VIN below
en_low_V|6|//0.4|1|VIN above 1.5 V; 0.2 x VIN from 0.8 to 1.5 V, 0.1 x VIN below
ovp_V|6|5.5//7|1|output overvoltage protection
tsd_C|6|/140/|1|junction temperature rising
tsd_hysteresis_C|6|/20/|1|junction temperature falling''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 1250 to 1650 kHz; no setting pin',src='ds',loc='p. 6 oscillator frequency',method='table'),
  output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 15 programming the output voltage',check=check_top(.5,3.3,180)),
  inductor_min=dict(expr='L_min = V_IN x 0.5 us/A (H, V)',src='ds',loc='p. 16 inductor selection',check=f'V_IN 2.4 V: {2.4*.5:.3g} uH; 2.2 uH in the typical application (computed)')),
 gaps=[('on_time_min_ns','not in the data sheet'),('spice_model','the product page lists no simulation model')],
 ext='''inductor_uH|15|1.5//4.7|1|recommended range; 2.2 uH in the typical application|text
cin_uF|16|/4.7/|1|typical application|text''')
F['tps62148'] = fam(
 family='TPS62147 and TPS62148 (one data sheet)',lib='SLVMCK3',lib_title='TPS62148 PSpice transient model',
 parts={'TPS62148RGXR':dict(pkg='RGX',pins='VIN SW GND AGND FB VOS PG EN SS/TR MODE FSEL',rows='')},
 summary='3-17 V input, 2 A synchronous step-down converter with integrated 100/39 mohm switches, 1.25 or 2.5 MHz on time that follows VOUT/VIN (DCS-Control), PFM/PWM or forced PWM, 0.7 V reference, internal compensation',
 rows='''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
sw_abs_max_V|4|-2//25.5|1|SW below 10 ns; VIN + 0.3 V steady
vout_V|4|0.7//12|1|recommended operating conditions
inductor_uH|4|0.6/1/2.9|1|effective, 2.5 MHz; 1.5 or 2.2 uH at 1.25 MHz
cout_uF|4|6/22/200|1|effective, 2.5 MHz; 12 to 200 uF, 47 typ, at 1.25 MHz
cin_uF|4|3/10/|1|effective
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/38.4/|1|JEDEC board
theta_jc_top_K_W|4|/2.0/|1|JEDEC board
theta_jb_K_W|4|/7.6/|1|JEDEC board
theta_jc_bot_K_W|5|/3.2/|1|JEDEC board
quiescent_uA|5|/18/46|1|EN high, no load, not switching
shutdown_uA|5|/1/8|1|EN 0 V; max at TJ 85 C
uvlo_rising_V|5|2.8/2.9/3.0|1|VIN rising
uvlo_falling_V|5|2.5/2.6/2.7|1|VIN falling
tsd_C|5|/160/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling
en_rising_V|5|0.77/0.8/0.83|1|EN rising
en_falling_V|5|0.67/0.7/0.73|1|EN falling
soft_start_uA|5|/2.5/|1|SS/TR source current, +/-0.2 uA
switch_high_side_mohm|6|/100/180|1|VIN 4 V or more
switch_low_side_mohm|6|/39/67|1|VIN 4 V or more
current_limit_A|6|2.8/3.5/4.2|1|high side, DC value|type:peak (high side)
current_limit_valley_A|6|2.8/3.5/4.2|1|low side, DC value|type:valley (low side)
current_limit_negative_A|6|/1.5/|1|forced PWM
reference_V|6|/0.7/|1|+/-1 % in PWM with VIN at least VOUT + 1 V
fb_leakage_nA|6|/1/70|1|VFB 0.7 V
clock_range_kHz|3|1.25//2.5|1000|the two settings of the FSEL pin|text
on_time_min_ns|12|/50/|1|minimum on time|text
off_time_min_ns|13|/80/|1|minimum off time|text''',
 clock=dict(typ=2500,cond='FSEL high; 1250 kHz with FSEL low; PWM operation',src='ds',loc='p. 3 FSEL pin; p. 12 text',method='text',note='nominal: the on time is V_OUT/V_IN x 400 ns (800 ns); no tolerance in the data sheet'),
 model='''model_current_limit_A|3.6|high side|V_U5_V2 U5_N16802246 0 3.6
model_current_limit_valley_A|3.6|low side|V_U5_V3 U5_N16783160 0 3.6
model_ss_current_uA|2.5|SS/TR source current|G_U11_ABMII1
model_en_rising_V|0.8|0.1 V hysteresis|V_U4_V4 U4_N99602 0 0.8
model_uvlo_rising_V|2.9|2.6 V falling|V_U4_V8 U4_N100537 0 2.9''',
 partly_closed=True,
 equations=dict(clock_setting=dict(set_by='pin',expr='t_on = V_OUT/V_IN x 400 ns with FSEL high (2.5 MHz), x 800 ns with FSEL low (1.25 MHz)',src='ds',loc='p. 12',method='text',check=f'V_IN 12 V, V_OUT 3.3 V, FSEL high: t_on = {3.3/12*400:.0f} ns. Model: 4 pF x 800 kohm x V_OUT/8/V_IN = 400 ns x V_OUT/V_IN, 8 pF for FSEL low (computed).'),
  output_setting=dict(expr='V_OUT = 0.7 V*(1 + R1/R2); R2 at most 400 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 15 setting the output voltage',check=check_top(.7,3.3,100))),
 ext='')
F['lmr62014'] = fam(
 family='LMR62014 (SIMPLE SWITCHER boost)',lib='SNVM948',lib_title='LMR62014 PSpice transient model',
 parts={'LMR62014XMF/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',rows='')},
 summary='2.7-14 V input, up to 20 V output non-synchronous (external Schottky) step-up (boost) converter with an integrated 0.26 ohm switch, 1.6 MHz fixed-frequency peak current mode, 1.23 V reference, internal compensation',
 rows='''vin_V|4|2.7//14|1|input voltage
vin_abs_max_V|3|-0.4//14.5|1|input supply
sw_abs_max_V|3|-0.4//22|1|SW
tj_max_C|3|-40//125|1|operating junction temperature
theta_ja_K_W|3|/265/|1|SOT-23
current_limit_A|4|1.8/2/|1|TJ 25 C; 1.4 A min over temperature|type:peak (switch) ; note:falls with duty cycle (typical characteristics)
switch_low_side_mohm|4|/260/400|1|ISW 100 mA, VIN 5 V, TJ 25 C; 500 mohm max over temperature
switch_low_side_vin3v3_mohm|4|/300/450|1|ISW 100 mA, VIN 3.3 V, TJ 25 C; 550 mohm max over temperature
en_high_V|4|1.5//|1|device on
en_low_V|4|//0.50|1|device off
reference_V|4|1.205/1.230/1.255|1|VIN 3 V
fb_bias_nA|4|/60/500|1|VFB 1.23 V
quiescent_uA|4|/400/500|1|not switching, SHDN 5 V; 2 mA typ (3 max) switching
shutdown_uA|4|/0.024/1|1|SHDN 0 V
clock_kHz|4|1/1.6/1.85|1000|limits over temperature
duty_max_pct|4|86/93/|1|limits over temperature''',
 model='''model_switch_low_side_mohm|260|power switch; 33 mohm sense in series|S_VSWITCH_1 VSWITCH (RON=260m
model_current_limit_A|2|switch current|IF(I(VRSENSE) > 2 , 5 , 0)
model_clock_kHz|1600|period 625 ns|PULSE 5 0 0 .001U .001U 581.25E-9 625E-9|computed
model_duty_max_pct|93|581.25 ns of 625 ns|PULSE 5 0 0 .001U .001U 581.25E-9 625E-9|computed
model_reference_V|1.23|SHDN above 1.5 V|IF(V(SHDN) > 1.5 & V(Vin) > 1.23 , 1.23 , 0)
model_ea_gm_uS|83.33|100u x 250/300, output limited to +/-300 uA|E3 19 0 BG FDBACK {100u*250/300}|computed
model_ea_ro_Mohm|1|error-amplifier output resistance; 270 pF in parallel|Rm Vc1 0 1Meg
model_comp_rc_kohm|1500|in series with model_comp_cc_nF|R5 3 0 1500k
model_comp_cc_nF|1.75|in series with model_comp_rc_kohm|C3 Vc1 3 1.75n''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 1.6 MHz typ (1 to 1.85 MHz); no setting pin',src='ds',loc='p. 4 switching frequency',method='table'),
  output_setting=dict(expr='V_OUT = 1.23 V*(1 + R1/R2), R2 = 13.3 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 11 setting the output voltage',check=check_top(1.23,12,13.3))),
 gaps=[('on_time_min_ns','not in the data sheet'),('vout_V','the electrical table gives test points only; the switch allows 20 V (feature list)')],
 ext='')
F['tps560430'] = fam(
 family='TPS560430 (X 1.1 MHz, Y 2.1 MHz; F forced PWM; 3 fixed 3.3 V), one data sheet',locked=['SLUM621','SLUM625','SLUM631','SLUM635','SLUM639'],
 parts={'TPS560430XDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',rows='reference_V|5|0.985/1.00/1.015|1|TJ -40 to 125 C',f='pulse skipping at light load, 1.0 V reference'),
  'TPS560430X3FDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',vout=3.3,rows='output_V|5|3.25/3.3/3.35|1|fixed output, TJ -40 to 125 C\ncurrent_limit_negative_A|5|-0.7/-0.5/-0.3|1|forced PWM version',f='forced PWM, 3.3 V fixed output',leave=PFM_IQ)},
 summary='4-36 V input, 600 mA synchronous step-down converter with integrated 450/240 mohm switches, 1.1 MHz fixed-frequency peak current mode, {f}, internal compensation and soft start, hiccup',
 rows='''vin_V|4|4//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN
iout_max_A|4|0//600|0.001|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/173/|1|JEDEC board
theta_jc_top_K_W|4|/116/|1|JEDEC board
theta_jc_bot_K_W|4|/31/|1|JEDEC board
uvlo_rising_V|5|3.55/3.75/4.00|1|VIN rising
uvlo_falling_V|5|3.25/3.45/3.65|1|VIN falling
quiescent_uA|5|/80/120|1|PFM version, EN 3.3 V, VFB 1.1 V, not switching
shutdown_uA|5|/3/10|1|EN 0 V
en_rising_V|5|1.1/1.23/1.36|1|EN rising
en_falling_V|5|0.95/1.1/1.22|1|EN falling
current_limit_A|5|0.8/1.1/1.4|1|inductor current|type:peak (high side)
current_limit_valley_A|5|0.62/0.8/0.98|1|inductor current|type:valley (low side)
hiccup_fb_pct|5|/40/|1|of the reference
switch_high_side_mohm|5|/450/|1|TJ 25 C, VIN 12 V
switch_low_side_mohm|5|/240/|1|TJ 25 C, VIN 12 V
tsd_C|5|/170/|1|junction temperature rising
tsd_hysteresis_C|5|/12/|1|junction temperature falling
soft_start_ms|6|/1.8/|1|10 to 90 % of the reference, VIN 12 V
hiccup_off_ms|6|/135/|1|VIN 12 V
on_time_min_ns|6|/60/|1|IOUT 600 mA
off_time_min_ns|6|/100/|1|IOUT 600 mA
on_time_max_us|6|/7.5/|1|
clock_kHz|6|0.935/1.1/1.265|1000|X version''',
 equations=dict(clock_setting=dict(expr='Fixed by the version: X 1.1 MHz (0.935 to 1.265), Y 2.1 MHz (1.785 to 2.415); no setting pin',src='ds',loc='p. 6 oscillator frequency',method='table'),
  output_setting=dict(expr='Adjustable version: V_OUT = 1.0 V*(1 + R_FBT/R_FBB) (R_FBT from V_OUT to FB, R_FBB from FB to ground). 3.3 V version: FB goes to V_OUT',src='ds',loc='p. 11 and p. 17 output voltage setting',check=check_top(1.0,5,22.1,'R_FBT','R_FBB')+'; the sheet finds 88.4 kohm')),
 gaps=[('reference_V','3.3 V version: the divider is inside; the adjustable version regulates to 1.0 V')],
 ext='bst_cap_nF|3|/100/|1|CB to SW|text')
F['tps63001'] = fam(
 family='TPS63000 (adjustable), TPS63001 (3.3 V), TPS63002 (5 V), one data sheet',lib='SLIM105',lib_title='TPS63001 PSpice transient model',
 parts={'TPS63001DRCR':dict(pkg='DRC',pins='VOUT L2 PGND L1 VIN EN PS/SYNC VINA GND FB EP',vout=3.3,rows='',model='''model_feedback_top_kohm|840|FB (= VOUT) to the internal feedback node|R1fb FB FBint 840k
model_feedback_bottom_kohm|150|internal feedback node to ground; with 840 kohm 3.3 V at 0.5 V|R2FB FBint 0 150k'''),
  'TPS63000DRCR':dict(pkg='DRC',pins='VOUT L2 PGND L1 VIN EN PS/SYNC VINA GND FB EP',rows='vout_V|5|1.2//5.5|1|adjustable version',model='',note='Model values are from the vendor model of the TPS63001 (3.3 V version), which shares the control circuit; the TPS63000 has no internal divider.')},
 summary='1.8-5.5 V input synchronous buck-boost converter with four integrated 100 mohm switches, 1.8 A switch current, average current mode at 1.25-1.5 MHz, power save mode, {out}, internal compensation',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions; 1.9 V to start
vin_startup_V|5|1.9//5.5|1|input voltage range for start-up
vin_abs_max_V|4|-0.3//7|1|all pins
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/46.8/|1|JEDEC board
theta_jc_top_K_W|4|/62.5/|1|JEDEC board
theta_jb_K_W|4|/21.4/|1|JEDEC board
theta_jc_bot_K_W|4|/4.1/|1|JEDEC board
reference_V|5|495/500/505|0.001|TPS63000 feedback voltage, PS/SYNC = VIN
clock_kHz|5|1250//1500|1|oscillator; no typical value printed; 1250 to 1800 kHz with an external clock
current_limit_A|5|1600/1800/2000|0.001|VIN 3.6 V, TA 25 C|type:average (inductor)
switch_high_side_mohm|5|/100/|1|VIN 3.6 V
switch_low_side_mohm|5|/100/|1|VIN 3.6 V
quiescent_uA|5|/40/50|1|into VINA, no load, VIN 3.6 V, VOUT 3.3 V|note:VIN takes 1 uA typ (1.5 max) more
shutdown_uA|5|/0.1/1|1|EN 0 V, VIN 3.6 V
uvlo_falling_V|5|1.5/1.7/1.8|1|VINA falling
en_high_V|5|1.2//|1|minimum high-level input
en_low_V|5|//0.4|1|maximum low-level input
tsd_C|5|/140/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling''',
 model='''model_switch_high_side_mohm|60|input and output high-side switches|drivefet3 PARAMS: PARAMS: TH=0.5 RH=0.06 RL=0.06
model_switch_low_side_mohm|60|both low-side switches|drivefet3 PARAMS: PARAMS: TH=0.5 RH=0.06 RL=0.06
model_clock_kHz|1334|1.334 mA into 1 nF to 1 V, before a 20 ns reset pulse|I_U1111_I1 0 U1111_N138794 DC 1.334m|computed
model_reference_V|0.5|reference|V_U5_V1 VREF 0 0.5
model_current_limit_A|1.58|average current command for VOUT 1.2 V or more; 0.74 A at VOUT 0|(-10,0.74, 0,0.74, 1.2,1.58, 10, 1.58)
model_uvlo_rising_V|1.8|0.2 V hysteresis at VINA|X_U5_U2 VINA U5_N6053135 COMP_HYS2 PARAMS: TH=1.8 HYS=0.2
model_voltage_loop_r_kohm|500|in series with 100 pF at the voltage error amplifier, whose gm is 8 uS per volt of output|R_U4_RZV U4_N134364 U4_VVA 500k
model_current_loop_r_kohm|250|in series with 20 pF at the 16 uS current error amplifier|R_U4_RZI U4_N138646 VCA 250K''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 1250 to 1500 kHz; 1250 to 1800 kHz from a clock on PS/SYNC',src='ds',loc='p. 5 oscillator frequency',method='table'),
  output_setting=dict(expr='TPS63000: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground), feed-forward C = 2.2 us/R1 across R1. TPS63001/2: FB goes to V_OUT',src='ds',loc='p. 11 programming the output voltage',check=check_top(.5,3.3,200))),
 gaps=[('on_time_min_ns','not in the data sheet')],
 ext='''cin_uF|12|4.7//|1|input capacitor|text
cout_uF|12|15//|1|output capacitor|text''')
F['tps54620'] = fam(
 family='TPS54620',lib='SLIM101',lib_title='TPS54620 PSpice transient model',
 parts={'TPS54620RHLR':dict(pkg='RHL',pins='RT/CLK GND GND PVIN PVIN VIN VSENSE COMP SS/TR EN PH PH BOOT PWRGD EP',rows=''),
  'TPS54620RGYR':dict(pkg=None,pkgname='VQFN-14 (RGY), 3.5 x 3.5 mm, exposed pad',body=[3.5,3.5,1],pins='RT/CLK GND GND PVIN PVIN VIN VSENSE COMP SS/TR EN PH PH BOOT PWRGD EP',rows='',nolands='the data sheet has the land drawing of the RHL package only; both have the same pinout')},
 summary='4.5-17 V input (PVIN 1.6-17 V), 6 A synchronous step-down converter with integrated 26/19 mohm switches, 200 kHz to 1.6 MHz peak current mode set by a resistor or a clock, external compensation, 0.8 V reference',
 rows='''vin_V|5|4.5//17|1|VIN pin, recommended operating conditions
pvin_V|5|1.6//17|1|power stage input
vin_abs_max_V|5|-0.3//20|1|VIN and PVIN
sw_abs_max_V|5|-1//20|1|PH; -3 V for 10 ns
iout_max_A|5|0//6|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
theta_ja_K_W|6|/40.1/|1|JEDEC board
theta_jc_top_K_W|6|/34.4/|1|JEDEC board
theta_jb_K_W|6|/11.4/|1|JEDEC board
theta_jc_bot_K_W|6|/1.8/|1|JEDEC board
uvlo_rising_V|6|/4/4.5|1|VIN rising
uvlo_hysteresis_mV|6|/150/|1|
shutdown_uA|6|/2/5|1|EN 0 V
quiescent_uA|6|/600/800|1|VSENSE 810 mV, not switching
en_rising_V|6|/1.21/1.26|1|EN rising
en_falling_V|6|1.10/1.17/|1|EN falling
en_pullup_uA|6|/1.15/|1|EN 1.1 V
en_hysteresis_current_uA|6|/3.4/|1|added above the threshold (EN 1.3 V)
reference_V|6|0.792/0.8/0.808|1|IOUT 0 to 6 A
switch_high_side_mohm|6|/26/40|1|BOOT-PH 6 V
switch_high_side_boot3V_mohm|6|/32/60|1|BOOT-PH 3 V
switch_low_side_mohm|6|/19/30|1|VIN 12 V
ea_gm_uS|6|/1300/|1|ICOMP within +/-2 uA, COMP 1 V
ea_gain_V_V|6|1000/3100/|1|VSENSE 0.8 V
ea_source_uA|6|/110/|1|source and sink, COMP 1 V, 100 mV overdrive
comp_start_V|6|/0.25/|1|start switching threshold
current_sense_gain_A_V|6|/16/|1|COMP to switch current
current_limit_A|6|8/11/|1|high side|type:peak (high side)
current_limit_valley_A|6|7/10/|1|low side, sourcing|type:valley (low side)
current_limit_negative_A|6|/2.3/|1|low side, sinking
tsd_C|7|160/175/|1|junction temperature rising
tsd_hysteresis_C|7|/10/|1|junction temperature falling
clock_kHz|7|400/480/560|1|RT 100 kohm; 200 to 1600 kHz settable
clock_range_kHz|7|200//1600|1|RT or clock mode
on_time_min_ns|7|/94/135|1|90 to 90 % of VIN, 25 C, IPH 2 A
off_time_min_ns|7|/0/|1|BOOT-PH 3 V or more
boot_uvlo_V|7|/2.1/3|1|BOOT-PH
soft_start_uA|7|/2.3/|1|SS/TR charge current''',
 model='''model_ea_gm_uS|1300|output limited to +/-110 uA|*1300u, -110u,110u)
model_ea_ro_Mohm|2.384|COMP to ground|R_U5_R4 0 COMP 2.384MEG
model_comp_cp_pF|20.64|COMP to ground|C_U5_C5 0 COMP 20.64p
model_current_sense_gain_A_V|16|COMP to peak switch current, zero at COMP 0.25 V: 1/62.5k x 1e6|(((V(COMP) -0.25)/62.5k)-V(ISLOPE))*1000000|computed
model_current_limit_A|11|high side|V_U6_V80 U6_N16589002 0 11
model_current_limit_valley_A|10|low side|V_U6_V81 U6_N16589086 0 10
model_en_rising_V|1.21|0.04 V hysteresis; 1.15 uA pull-up, 3.4 uA more when enabled|V_U1_V2 U1_N16623972 0 1.21Vdc
model_uvlo_rising_V|3.85|0.15 V hysteresis|V_U11_V64 U11_N6045018 0 3.85
model_boot_uvlo_V|2.1|BOOT to PH|IF((V(BOOT) - V(PH)) < 2.1,0,1)
model_ss_current_uA|2.3|SS/TR charge current|IF(V(U4_N16572832) > 0.5,2.3u,0)
model_switch_high_side_mohm|32|high-side switch: the BOOT-PH 3 V value of the data sheet|ron:_U8_S30=32m
model_switch_low_side_mohm|19|low-side switch|ron:_U8_S31=19m''',
 equations=dict(clock_setting=dict(expr='R_RT (kohm) = 48000*f_SW(kHz)^-0.997 - 2',src='ds',loc='p. 19',check=f'f 480 kHz: R_RT = {48000*480**-.997-2:.1f} kohm; the electrical table gives 480 kHz at 100 kohm (computed)'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R_top/R_bottom) (R_top from V_OUT to VSENSE)',src='ds',loc='p. 22 output voltage feedback resistors',check=check_top(.8,3.3,10,'R_top','R_bottom')),
  soft_start=dict(expr='t_SS(ms) = C_SS(nF)*V_ref(0.8 V)/I_SS(2.3 uA)',src='ds',loc='p. 15',check=f'10 nF: {10*.8/2.3:.2f} ms (computed)')),
 ext='')
F['tps62823'] = fam(
 family='TPS62821 (1 A), TPS62822 (2 A), TPS62823 (3 A), one data sheet',lib='SLVMCK4',lib_title='TPS62823 PSpice transient model',
 parts={'TPS62823DLCR':dict(pkg='DLC',pins='EN FB AGND NC PGND SW VIN PG',rows='''iout_max_A|4|//3|1|TPS62823
switch_high_side_mohm|5|/26/|1|TPS62823
current_limit_A|5|3.7/4.3/5.0|1|TPS62823|type:peak (high side)''',f='3 A',r='26/25'),
  'TPS62821DLCR':dict(pkg='DLC',pins='EN FB AGND NC PGND SW VIN PG',rows='''iout_max_A|4|//1|1|TPS62821
switch_high_side_mohm|5|/35/|1|TPS62821
current_limit_A|5|1.7/2.1/2.4|1|TPS62821|type:peak (high side)''',f='1 A',r='35/25',dropmodel=['model_switch_high_side_mohm','model_current_limit_A'],note='Model values are from the vendor model of the TPS62823; its high-side resistance and current limit belong to the 3 A part and are left out here.')},
 summary='2.4-5.5 V input, {f} synchronous step-down converter with integrated {r} mohm switches, 2.2 MHz on time that follows VOUT/VIN (DCS-Control), power save mode, 0.6 V reference, internal compensation, 100 % duty',
 rows='''vin_V|4|2.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, FB, EN, PG
vout_V|4|0.6//4|1|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/114.1/|1|JEDEC board
theta_ja_evm_K_W|4|/69.9/|1|evaluation board
theta_jc_top_K_W|4|/90.2/|1|JEDEC board
theta_jb_K_W|4|/43.4/|1|JEDEC board
quiescent_uA|5|/4/10|1|EN high, no load, not switching
shutdown_uA|5|/0.05/0.5|1|EN low, TJ -40 to 85 C
uvlo_falling_V|5|2.1/2.2/2.3|1|VIN falling
uvlo_hysteresis_mV|5|/160/|1|
tsd_C|5|/150/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling
en_high_V|5|1.0//|1|minimum high-level input
en_low_V|5|//0.4|1|maximum low-level input
soft_start_ms|5|/1.25/|1|EN high to 95 % of VOUT
clock_kHz|5|/2.2/|1000|PWM operation|note:typical only; set by the on time
switch_low_side_mohm|5|/25/|1|all versions
reference_V|5|594/600/606|0.001|PWM mode
fb_leakage_nA|5|/10/50|1|VFB 0.6 V''',
 model='''model_switch_high_side_mohm|26|high-side switch|ron:_U13_S3=26m
model_switch_low_side_mohm|25|low-side switch|ron:_U13_S4=25m
model_current_limit_A|4.3|high side|CL=4.3
model_uvlo_rising_V|2.36|0.16 V hysteresis|+ 2.36)
model_en_rising_V|0.9|0.2 V hysteresis|)+0.9)
model_ss_current_uA|7.5|into 7.5 nF: 1 ms to 1 V, which scales to the 0.6 V reference|)*7.5u''',
 equations=dict(clock_setting=dict(expr='t_on = V_OUT/V_IN x 450 ns, so 2.2 MHz in PWM; no setting pin',src='ds',loc='p. 9',method='text',check='V_IN 5 V, V_OUT 1.8 V: t_on 162 ns. Model: 2.88 pF x 950 kohm x max(V_OUT/6, 0.04 V)/V_IN = 456 ns x V_OUT/V_IN, at least 21.9 ns at 5 V (computed).'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2); R2 at most 120 kohm, feed-forward C = 12 us/R2 across R1 (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 11 setting the output voltage',check=check_top(.6,1.8,100)+'; feed-forward 120 pF')),
 gaps=[('on_time_min_ns','the sheet states no minimum on time; the vendor model has a floor of 109 ns x V/V_IN (21.9 ns at 5 V)')],
 ext='''inductor_uH|12|/0.47/|1|typical application|text''')
F['tps54561'] = fam(
 family='TPS54561',lib='SLVMCU3',lib_title='TPS54561 PSpice transient model',locked=['SLVM982'],
 parts={'TPS54561DPRR':dict(pkg='DPR',pins='BOOT VIN EN SS/TR RT/CLK FB COMP GND SW PWRGD EP',rows='')},
 summary='4.5-60 V input, 5 A non-synchronous (external Schottky) step-down converter with an integrated 87 mohm high-side switch, 100 kHz to 2.5 MHz peak current mode set by a resistor or a clock, external compensation, 0.8 V reference',
 rows='''vin_V|5|4.5//60|1|recommended operating conditions
vin_abs_max_V|5|-0.3//65|1|VIN
sw_abs_max_V|5|-0.6//65|1|SW; -7 to 67 V for 5 ns
vout_V|5|0.8//58.8|1|recommended operating conditions
iout_max_A|5|0//5|1|recommended operating conditions
tj_max_C|5|-40//150|1|recommended operating conditions
theta_ja_K_W|5|/35.1/|1|JEDEC board
theta_jc_top_K_W|5|/34.1/|1|JEDEC board
theta_jb_K_W|5|/12.3/|1|JEDEC board
theta_jc_bot_K_W|6|/2.2/|1|JEDEC board
uvlo_rising_V|7|4.1/4.3/4.48|1|VIN rising
uvlo_hysteresis_mV|7|/325/|1|
shutdown_uA|7|/2.25/4.5|1|EN 0 V, 25 C
quiescent_uA|7|/152/200|1|FB 0.9 V, TA 25 C, not switching
en_rising_V|7|1.1/1.2/1.3|1|rising and falling; the hysteresis is a current
en_pullup_uA|7|0.58/1.2/1.8|1|50 mV below the threshold
en_hysteresis_current_uA|7|2.2/3.4/4.5|1|added above the threshold
reference_V|7|0.792/0.8/0.808|1|
switch_high_side_mohm|7|/87/185|1|VIN 12 V, BOOT-SW 6 V
fb_bias_nA|7|/50/|1|error amplifier input current
ea_gm_uS|7|/350/|1|ICOMP within +/-2 uA, COMP 1 V; 77 uS in soft start
ea_gain_V_V|7|/10,000/|1|FB 0.8 V
ea_source_uA|7|/30/|1|source and sink, COMP 1 V, 100 mV overdrive
current_sense_gain_A_V|7|/17/|1|COMP to switch current
current_limit_A|7|6.3/7.5/8.8|1|all VIN and temperatures, open loop|type:peak (high side) ; note:measured open loop; the comparator delay is 60 ns
current_limit_delay_ns|7|/60/|1|
soft_start_uA|7|/1.7/|1|SS/TR 0.4 V
tsd_C|7|/176/|1|junction temperature rising
tsd_hysteresis_C|7|/12/|1|junction temperature falling
clock_kHz|8|450/500/550|1|RT 200 kohm
clock_range_kHz|21|100//2500|1|set by the RT resistor or a clock
on_time_min_ns|21|/135/|1|minimum controllable on time|text''',
 model='''model_ea_gm_uS|350|output limited to +/-30 uA; 77 uS in soft start|350u, 350u,V(U5_N16512904))
model_ea_ro_Mohm|8.572|COMP to ground|R_U5_R4 0 COMP 8.572Meg
model_current_sense_gain_A_V|14.95|COMP to peak switch current: 3 x 5 x 122.549k/123k|{((V(COMP) /123k) - 4u)*3}|computed
model_current_limit_A|7.5|61.2 uA x 122.549 kohm|* 5) -14.4u,-1.22u,61.2u)|computed
model_pulse_skip_comp_V|0.65|below this COMP voltage the part skips pulses|IF(V(COMP)<(0.65 ),1,0)
model_en_rising_V|1.2|1.2 uA pull-up, 3.4 uA more when enabled|IF(V(EN) < 1.2,0,1)
model_uvlo_rising_V|4.3|VIN|V_U11_V64 U11_N6045018 0 4.3
model_boot_uvlo_V|2.1|BOOT to SW|IF((V(BOOT) - V(PH)) < 2.1,0,1)
model_ss_current_uA|1.7|SS/TR charge current|1.7u+49.3u*MODE
model_switch_high_side_mohm|87|high-side switch|ron:_U8_S30=87m''',
 equations=dict(clock_setting=dict(expr='R_RT (kohm) = 101756/f_SW(kHz)^1.008; f_SW (kHz) = 92417/R_RT(kohm)^0.991',src='ds',loc='p. 21',check=f'R_RT 200 kohm: f = {92417/200**.991:.0f} kHz; the electrical table gives 500 kHz (computed). The model uses the same constants.'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R_top/R_bottom) (R_top from V_OUT to FB)',src='ds',loc='adjusting the output voltage; p. 7 voltage reference',check=check_top(.8,5,10,'R_top','R_bottom'))),
 ext='')
F['tps56339'] = fam(
 family='TPS56339',locked=['SLVMD41'],
 parts={'TPS56339DDCR':dict(pkg='DDC',pins='GND SW VIN FB EN BOOT',rows='')},
 summary='4.5-24 V input, 3 A synchronous step-down converter with integrated 70/35 mohm switches, 500 kHz adaptive on time (AECOT), pulse skipping at light load, 0.802 V reference, internal compensation and 5 ms soft start, hiccup',
 rows='''vin_V|4|4.5//24|1|recommended operating conditions
vin_abs_max_V|4|-0.3//26|1|VIN
sw_abs_max_V|4|-0.3//26|1|SW; -3 V for 10 ns
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/119.1/|1|JEDEC board
theta_jc_top_K_W|4|/58.1/|1|JEDEC board
theta_jb_K_W|4|/36.7/|1|JEDEC board
psi_jt_K_W|5|/9.4/|1|JEDEC board
psi_jb_K_W|5|/36.2/|1|JEDEC board
quiescent_uA|5|/98/|1|VFB 1.2 V, VIN 12 V, not switching
shutdown_uA|5|/3/|1|VIN 12 V, EN 0 V
uvlo_rising_V|5|3.9/4.2/4.4|1|VIN rising
uvlo_falling_V|5|3.5/3.7/3.9|1|VIN falling
en_rising_V|5|/1.18/1.28|1|EN rising
en_falling_V|5|1.08/1.12/|1|EN falling
en_pullup_uA|5|/1.2/|1|EN 1.0 V
en_hysteresis_current_uA|5|/3.1/|1|EN 1.5 V
reference_V|5|0.782/0.802/0.822|1|TJ -40 to 125 C; 0.790 to 0.814 V at 25 C
switch_high_side_mohm|5|/70/|1|TJ 25 C, BOOT-SW 5 V
switch_low_side_mohm|5|/35/|1|TJ 25 C, VIN 12 V
current_limit_A|5|3.9/4.7/5.4|1|high side|type:peak (high side)
current_limit_valley_A|5|2.7/3.6/4.7|1|low side, VIN 12 V|type:valley (low side)
hiccup_fb_pct|5|/62.5/|1|output undervoltage, falling
boot_uvlo_V|5|/2.2/|1|BOOT-SW
clock_kHz|5|420/500/600|1|
tsd_C|5|/160/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling
on_time_min_ns|6|/55/|1|note 1: not production tested
on_time_max_us|6|/5/|1|
off_time_min_ns|6|/115/|1|
soft_start_ms|6|/5/|1|internal
hiccup_off_ms|6|/38/|1|time before restart''',
 equations=dict(clock_setting=dict(expr='No setting pin: 500 kHz typ (420 to 600 kHz) from an on time that follows V_OUT/V_IN',src='ds',loc='p. 5 fSW',method='table'),
  output_setting=dict(expr='V_OUT = 0.802 V*(1 + R6/R7) (R6 from V_OUT to FB, R7 from FB to ground)',src='ds',loc='p. 17 table of components',check=f'R6 52.3 kohm, R7 10 kohm (5 V row): V_OUT = {divide(.802,52.3,10):.3f} V (computed)')),
 ext='''bst_cap_nF|3|/0.1/|1000|BOOT to SW, with 30 ohm in series|text
inductor_5V_uH|17|/5.6/|1|5 V output|text''')
F['lmr51430'] = fam(
 family='LMR51430 (X 500 kHz, Y 1.1 MHz; F forced PWM), one data sheet',
 parts={'LMR51430XDDCR':dict(pkg='DDC',pins='GND SW VIN FB EN CB',rows='clock_kHz|5|450/500/560|1|CCM, 500 kHz version\ninductor_5V_uH|16|/6.8/|1|5 V output at 500 kHz|text',f='500 kHz',m='PFM at light load'),
  'LMR51430YDDCR':dict(pkg='DDC',pins='GND SW VIN FB EN CB',rows='clock_kHz|5|0.95/1.1/1.25|1000|CCM, 1.1 MHz version\ninductor_5V_uH|16|/3.3/|1|5 V output at 1.1 MHz|text',f='1.1 MHz',m='PFM at light load'),
  'LMR51430YFDDCR':dict(pkg='DDC',pins='GND SW VIN FB EN CB',rows='clock_kHz|5|0.95/1.1/1.25|1000|CCM, 1.1 MHz version\ncurrent_limit_negative_A|6|/1.6/|1|low side, sinking, forced PWM version\ninductor_5V_uH|16|/3.3/|1|5 V output at 1.1 MHz|text',f='1.1 MHz',m='forced PWM',leave=PFM_IQ)},
 summary='4.5-36 V input, 3 A synchronous step-down converter with integrated 120/70 mohm switches, {f} fixed-frequency peak current mode, {m}, 0.6 V reference, internal compensation and 4 ms soft start, hiccup',
 rows='''vin_V|4|4.5//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN
sw_abs_max_V|4|-0.3//38|1|SW; -3 V for 20 ns
iout_max_A|4|//3|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
theta_ja_K_W|5|/107.8/|1|JEDEC board; 80 K/W with a 2-layer board per the sheet
theta_jc_top_K_W|5|/52.4/|1|JEDEC board
theta_jb_K_W|5|/23.3/|1|JEDEC board
quiescent_uA|5|/40/65|1|EN 3 V, PFM versions, not switching
shutdown_uA|5|/3/15|1|EN 0 V
uvlo_rising_V|5|/3.89/4.5|1|VIN rising
uvlo_falling_V|5|3.35/3.58/|1|VIN falling
en_rising_V|5|1.1/1.227/1.36|1|EN rising
en_falling_V|5|0.95/1.08/1.22|1|EN falling
reference_V|5|0.591/0.6/0.609|1|TJ -40 to 150 C
fb_leakage_nA|5|/0.8/50|1|VFB 1.2 V
soft_start_ms|5|3.2/4.0/5.4|1|internal
switch_high_side_mohm|5|/0.12/|1000|TJ 25 C
switch_low_side_mohm|5|/0.07/|1000|TJ 25 C
on_time_min_ns|5|/70/|1|VIN 12 V, IOUT 3 A
on_time_max_us|5|/6.76/|1|VIN 12 V, IOUT 3 A
off_time_min_ns|5|/150/|1|VIN 4.5 V
current_limit_A|5|3.67/4.76/6.68|1|high side|type:peak (high side)
current_limit_valley_A|6|2.75/3.5/4.2|1|low side|type:valley (low side)
hiccup_fb_V|6|/0.24/|1|short-circuit trip at FB
dead_time_ns|6|/6.5/|1|switch voltage dead time
tsd_C|6|/163/|1|junction temperature rising
tsd_hysteresis_C|6|/22/|1|junction temperature falling''',
 equations=dict(clock_setting=dict(expr='Fixed by the version: X 500 kHz (450 to 560), Y 1.1 MHz (0.95 to 1.25); no setting pin',src='ds',loc='p. 5 switching frequency',method='table'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R_FBT/R_FBB) (R_FBT from V_OUT to FB, R_FBB from FB to ground)',src='ds',loc='p. 11 setting the output voltage; p. 16 table',check=f'R_FBT 100 kohm, R_FBB 13.7 kohm (5 V row): V_OUT = {divide(.6,100,13.7):.3f} V (computed)')),
 gaps=[('spice_model','the product page lists no simulation model')],
 ext='bst_cap_nF|3|/100/|1|CB to SW|text')
F['tps563201'] = fam(
 family='TPS563201 (pulse skipping) and TPS563208 (forced continuous), one data sheet',lib='SLVMBD1',lib_title='TPS563201 PSpice transient model',
 parts={'TPS563201DDCR':dict(pkg='DDC',pins='GND SW VIN VFB EN VBST',rows='')},
 summary='4.5-17 V input, 3 A synchronous step-down converter with integrated 95/57 mohm switches, 580 kHz adaptive on time (D-CAP2), pulse skipping at light load, 0.768 V reference, internal ripple injection and 1 ms soft start, hiccup',
 rows='''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN, EN
sw_abs_max_V|4|-2//19|1|SW; -3.5 to 21 V for 10 ns
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|5|/92.6/|1|JEDEC board
theta_jc_top_K_W|5|/48.5/|1|JEDEC board
theta_jb_K_W|5|/15.5/|1|JEDEC board
quiescent_uA|6|/120/200|1|TPS563201, EN 5 V, VFB 0.9 V, not switching
shutdown_uA|6|/8/20|1|EN 0 V
en_high_V|6|1.6//|1|minimum high-level input
en_low_V|6|//0.8|1|maximum low-level input
reference_V|6|749/768/787|0.001|VO 1.05 V, continuous mode; 774 mV typ at light load
switch_high_side_mohm|6|/95/|1|TA 25 C, VBST-SW 5 V
switch_low_side_mohm|6|/57/|1|TA 25 C
current_limit_A|6|3.3/4.2/5.1|1|DC output current, VOUT 1.05 V, L 1.5 uH|type:valley (low side) ; note:the comparator limits the valley of the inductor current; the table states the DC load current at the limit
tsd_C|6|/172/|1|shutdown temperature
tsd_hysteresis_C|6|/37/|1|
off_time_min_ns|6|/220/310|1|VFB 0.5 V
soft_start_ms|6|/1.0/|1|internal
clock_kHz|6|/580/|1|VIN 12 V, VO 3.3 V, IO 1 A|note:typical only; set by the on time
hiccup_fb_pct|6|/65/|1|output undervoltage, falling
hiccup_off_ms|6|/10/|1|time before restart
uvlo_rising_V|6|/3.8/4.3|1|VIN rising
uvlo_falling_V|6|3.3/3.4/|1|VIN falling''',
 model='''model_reference_V|0.762|reference after soft start|if(V(U1_SS)>0.762, 0.762, V(U1_SS))
model_current_limit_valley_A|4.2|0.231 V across the 55 mohm low-side sense|V_U5_U10_V1 U5_U10_OCLTHR GND -0.231|computed
model_off_time_min_ns|240|one-shot|X_U5_U13_U12 U5_U13_N16272912 U5_U13_N16272106 one_shot PARAMS: T=240
model_switch_high_side_mohm|95|high-side switch|ron:_U5_U21_S17=95m
model_switch_low_side_mohm|55|low-side switch|ron:_U5_U21_S18=55m''',
 equations=dict(clock_setting=dict(expr='No setting pin: 580 kHz typ (V_IN 12 V, V_O 3.3 V) from an on time that follows V_O/V_IN',src='ds',loc='p. 6 switching frequency',method='table'),
  on_time=dict(expr='t_on = 5.9 pF x 0.3077 x V_OUT/(1.18 uS x V_IN) = 1538 ns x V_OUT/V_IN',src='model',loc='TPS563201_TRANS.LIB C_U5_U13_C5, G_U5_U13_ABM2I3, divider R_U5_U18_R37/R39',method='model',check=f'V_IN 12 V, V_OUT 3.3 V: t_on {1538*3.3/12:.0f} ns, {1e6/1538:.0f} kHz before the drops of the switches raise it; data sheet 580 kHz (computed)'),
  output_setting=dict(expr='V_OUT = 0.768 V*(1 + R1/R2) (R1 from V_OUT to VFB, R2 from VFB to ground)',src='ds',loc='p. 14; table p. 15',check=f'R1 33.2 kohm, R2 10 kohm (3.3 V row): V_OUT = {divide(.768,33.2,10):.3f} V (computed)')),
 gaps=[('on_time_min_ns','not in the data sheet; the on time is 1538 ns x V_OUT/V_IN in the vendor model')],
 ext='''inductor_3V3_uH|15|/2.2/|1|3.3 V output|text
bst_cap_nF|3|/0.1/|1000|VBST to SW|text''')
T61322 = '''model_current_limit_A|{ilim}|0.85 of this until the output is up|ILIMIT={ilim}
model_current_hysteresis_A|{hys}|ripple of the inductor current the comparator allows|COMP_CURR_HYSTER={hysm}
model_switch_low_side_mohm|{ls}|main switch|RDSON_LOW={ls}
model_switch_high_side_mohm|{hs}|rectifier|RDSON_HI={hs}'''
F['tps61322'] = fam(
 family='TPS61322 (2.2 V), TPS613221A (3.3 V), TPS613222A (5 V), TPS613223A (2 V), TPS613226A (3.6 V), one data sheet',lib='SLVMCM9',lib_title='TPS613222A PSpice transient model',libs={'221':('SLVMCM8','TPS613221A PSpice transient model')},
 parts={'TPS613222ADBVR':dict(pkg='DBV5',pins='SW GND NC VOUT NC',vout=5,rows='''output_V|5|4.85/5.0/5.15|1|VIN below VOUT, TJ -40 to 125 C
switch_low_side_mohm|5|/150/|1|main switch
switch_high_side_mohm|5|/750/|1|rectifier
current_limit_A|5|1.10/1.80/2.50|1|VIN 0.9 V up, TJ -40 to 125 C|type:peak''',f='5 V',r='150/750'),
  'TPS613221ADBVR':dict(pkg='DBV5',pins='SW GND NC VOUT NC',vout=3.3,lib='221',rows='''output_V|5|3.2/3.3/3.4|1|VIN below VOUT, TJ -40 to 125 C
switch_low_side_mohm|5|/200/|1|main switch
switch_high_side_mohm|5|/1000/|1|rectifier
current_limit_A|5|0.75/1.20/1.60|1|TJ -40 to 125 C|type:peak''',f='3.3 V',r='200/1000')},
 summary='0.9-5.5 V input, {f} fixed output synchronous step-up (boost) converter with integrated {r} mohm switches, hysteretic current mode, no enable pin, 6.5 uA quiescent current from the output',
 rows='''vin_V|4|0.9//5.5|1|recommended operating conditions; the input is the inductor side of SW
vin_abs_max_V|4|-0.3//6.0|1|SW, VOUT
vout_V|4|1.8//5.5|1|output range of the family
inductor_uH|4|0.7/2.2/13|1|effective
cout_uF|4|4.7/16/100|1|effective
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/189.7/|1|JEDEC board, DBV
theta_jc_top_K_W|4|/109.4/|1|JEDEC board, DBV
theta_jb_K_W|4|/56.5/|1|JEDEC board, DBV
vin_startup_V|5|/0.83/0.87|1|load 250 ohm or more, TJ -40 to 85 C
quiescent_uA|5|/6.5/10|1|into VOUT, VOUT 1.2 x its target
tsd_C|5|/150/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|''',
 equations=dict(clock_setting=dict(expr='No clock: hysteretic. The inductor current swings by a fixed ripple dI (200 mA typ in the text), f = V_IN*(V_OUT - V_IN)/(V_OUT*L*dI); bursts at light load',src='ds',loc='functional description, boost controller operation',method='text',check=f'V_IN 2.4 V, V_OUT 5 V, L 2.2 uH, dI 0.2 A: {2.4*2.6/(5*2.2e-6*.2)/1e6:.2f} MHz before the switch and comparator delays (computed)'),
  output_setting=dict(expr='Fixed by the version: 5 V (222A), 3.3 V (221A), 3.6 V (226A), 2.2 V, 2 V (223A)',src='ds',loc='p. 5 output voltage',method='table',check='The model sets its divider for the output: 2.48 Mohm x (5/1.24 - 1) = 7.52 Mohm over 2.48 Mohm at 1.24 V gives 5.00 V (computed)')),
 gaps=[('clock_kHz','hysteretic control has no clock; see clock_setting'),('reference_V','fixed output; the internal reference is not in the data sheet (the vendor model uses 1.24 V)'),('on_time_min_ns','not in the data sheet')],
 ext='')
F['tps61322']['parts']['TPS613222ADBVR']['model'] = T61322.format(ilim='1.8',hys='0.34',hysm='340m',ls='150',hs='750')
F['tps61322']['parts']['TPS613221ADBVR']['model'] = T61322.format(ilim='0.9',hys='0.17',hysm='170m',ls='200',hs='1000')
F['tps63031'] = fam(
 family='TPS63030 (adjustable), TPS63031 (3.3 V), one data sheet',lib='SLVMBA5',lib_title='TPS63031 PSpice transient model',
 parts={'TPS63031DSKR':dict(pkg='DSK',pins='VOUT L2 PGND L1 VIN EN PS/SYNC VINA GND FB EP',vout=3.3,rows='output_V|5|3.267/3.3/3.333|1|PS/SYNC = VIN',model='''model_feedback_top_kohm|1008|FB (= VOUT) to the internal feedback node|R_R1 FB_INT FB 1008K
model_feedback_bottom_kohm|180|internal feedback node to ground; with 1008 kohm 3.3 V at 0.5 V|R_R2 0 FB_INT 180K'''),
  'TPS63030DSKR':dict(pkg='DSK',pins='VOUT L2 PGND L1 VIN EN PS/SYNC VINA GND FB EP',rows='vout_V|5|1.2//5.5|1|adjustable version',model='',note='Model values are from the vendor model of the TPS63031 (3.3 V version), which shares the control circuit; the TPS63030 has no internal divider.')},
 summary='1.8-5.5 V input synchronous buck-boost converter with four integrated 200 mohm switches, 1 A average switch current, average current mode at 2.4 MHz, power save mode, {out}, internal compensation',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions; 1.8 V typ, 2.0 V max to start
vin_startup_V|5|1.6/1.8/2.0|1|minimum input voltage for start-up
vin_abs_max_V|4|-0.3//7|1|all pins
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/60.7/|1|JEDEC board
theta_jb_K_W|4|/26/|1|JEDEC board
theta_jc_bot_K_W|4|/6.3/|1|JEDEC board
reference_V|5|495/500/505|0.001|TPS63030 feedback voltage, PS/SYNC = VIN
clock_kHz|5|2200/2400/2600|1|oscillator, also the range for an external clock
current_limit_A|5|900/1000/1300|0.001|VIN = VINA = 3.6 V, TA 25 C|type:average (inductor)
switch_high_side_mohm|5|/200/|1|VIN 3.6 V
switch_low_side_mohm|5|/200/|1|VIN 3.6 V
quiescent_uA|5|/25/35|1|into VIN and VINA, no load, 3.6 V|note:VOUT takes 4 uA typ (6 max) more
shutdown_uA|5|/0.1/0.9|1|EN 0 V, VIN 3.6 V
uvlo_falling_V|5|1.4/1.5/1.6|1|VINA falling
en_high_V|5|1.2//|1|minimum high-level input
en_low_V|5|//0.4|1|maximum low-level input
tsd_C|5|/140/|1|junction temperature rising
tsd_hysteresis_C|5|/20/|1|junction temperature falling''',
 model='''model_clock_kHz|2398|417 ns ramp period|V_U2_V10 U2_N16693861 0 PULSE 0 1 0 1n 1n 22n 417n|computed
model_reference_V|0.5|reference|E_U5_ABM15 VREF 0 VALUE { IF(V(U5_N16833115)>0.5, 0.5, V(U5_N16833115)) }
model_switch_high_side_mohm|200|power switches|ron:_U3_S2=200m
model_switch_low_side_mohm|200|power switches|ron:_U3_S4=200m
model_voltage_loop_r_kohm|500|in series with 40 pF at the voltage error amplifier, whose gm is 10 uS per volt of output, limited to 2 uA|R_U4_RZV U4_N134364 VVA 500k
model_current_loop_r_kohm|250|in series with 20 pF at the 10 uS current error amplifier|R_U4_RZI U4_N138646 U4_N138578 250k''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 2200 to 2600 kHz, 2400 typ; the same range from a clock on PS/SYNC',src='ds',loc='p. 5 oscillator frequency',method='table'),
  output_setting=dict(expr='TPS63030: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground, below 500 kohm). TPS63031: FB goes to V_OUT',src='ds',loc='p. 11 programming the output voltage',check=check_top(.5,3.3,180))),
 gaps=[('on_time_min_ns','not in the data sheet')])
LMR544 = {'10':('LMR54410','1','1.25/1.6/1.9','.9/1.1/1.3','1 A'),'06':('LMR54406','0.6','.85/1.1/1.3','.65/0.8/.95','600 mA')}
F['lmr54406'] = fam(
 family='LMR54410 (1 A), LMR54406 (0.6 A), F suffix forced PWM, one data sheet',locked=['SLUM800','SLUM802'],
 parts={f'LMR544{n}{s}DBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',f=('forced PWM' if s else 'pulse skipping at light load')+f', {i} output',
   rows=f'iout_max_A|4|0//{o}|1|recommended operating conditions\ncurrent_limit_A|5|{hs}|1|inductor current|type:peak (high side)\ncurrent_limit_valley_A|5|{ls}|1|inductor current|type:valley (low side)',leave=PFM_IQ if s else {})
  for n,(m,o,hs,ls,i) in LMR544.items() for s in ('','F')},
 summary='4-36 V input synchronous step-down converter with integrated 450/240 mohm switches, 1.1 MHz fixed-frequency peak current mode, {f}, 0.8 V reference, internal compensation and soft start',
 rows='''vin_V|4|4//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//45|1|VIN; above 36 V short transients only (footnote on p. 4)
vout_V|4|0.8//28|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|5|/173/|1|JEDEC board; about 80 on a two-layer board
theta_jc_top_K_W|5|/116/|1|JEDEC board
theta_jb_K_W|5|/31/|1|JEDEC board
uvlo_rising_V|5|3.55/3.75/4|1|VIN rising
uvlo_falling_V|5|3.25/3.45/3.65|1|VIN falling
quiescent_uA|5|/80/120|1|PFM version, EN 3.3 V, VFB 1.1 V, not switching
shutdown_uA|5|/3/10|1|EN 0 V
en_rising_V|5|1.1/1.23/1.36|1|EN rising
en_falling_V|5|0.95/1.1/1.22|1|EN falling
reference_V|5|0.79/0.8/0.81|1|feedback voltage
clock_kHz|5|0.935/1.1/1.265|1000|
switch_high_side_mohm|5|/450/|1|TJ 25 C, VIN 12 V
switch_low_side_mohm|5|/240/|1|TJ 25 C, VIN 12 V
tj_max_C|6|-40//150|1|the range the electrical limits hold over; the recommended operating table gives none
tsd_C|6|/170/|1|junction temperature rising
on_time_min_ns|7|/60/|1|IOUT 1 A
off_time_min_ns|7|/110/|1|IOUT 1 A
on_time_max_us|7|/7.5/|1|
soft_start_ms|7|/1.8/|1|internal
hiccup_fb_pct|7|/0.325/|125|FB voltage that trips the hiccup, of the 0.8 V reference
hiccup_off_ms|16|/135/|1|hiccup period|text''',
 equations=dict(clock_setting=dict(expr='Fixed 1.1 MHz (0.935 to 1.265), no setting pin',src='ds',loc='p. 5 internal oscillator frequency',method='table'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R_FBT/R_FBB) (R_FBT from V_OUT to FB, R_FBB from FB to ground)',src='ds',loc='p. 14 output voltage setting',check=check_top(.8,5,22.1,'R_FBT','R_FBB')+'; the table on p. 19 has 118 kohm')),
 ext='''inductor_3V3_uH|19|/10/|1|3.3 V output
inductor_5V_uH|19|/15/|1|5 V output
bst_cap_nF|22|/0.1/|1000|CB to SW|text''')
F['tps564247'] = fam(
 family='TPS564242 (Eco-mode), TPS564247 (forced continuous), one data sheet',locked=['SLUM814'],
 parts={f'TPS56424{n}DRLR':dict(pkg='DRL',pins='VIN SW GND AGND EN FB',f=f,rows=q) for n,f,q in (('2','pulse skipping at light load','quiescent_uA|5|/120/|1|Eco-mode version, EN 5 V, VFB 0.65 V, not switching'),('7','forced continuous conduction','quiescent_uA|5|/400/|1|forced continuous version, EN 5 V, VFB 0.65 V, not switching'))},
 summary='3-16 V input, 4 A synchronous step-down converter with integrated 28.8/15.4 mohm switches, 1.2 MHz adaptive on time (D-CAP3), {f}, 0.6 V reference, internal ripple injection and 1.4 ms soft start, hiccup',
 rows='''vin_V|4|3//16|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN
sw_abs_max_V|4|-2//18|1|SW; -6.5 to 20 V below 20 ns
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/131.1/|1|JEDEC board; 58 on the evaluation board
theta_jc_top_K_W|4|/45.6/|1|JEDEC board
theta_jb_K_W|4|/16.4/|1|JEDEC board
shutdown_uA|5|/2/|1|EN 0 V
iout_max_A|1|//4|1|title; the operating table on p. 4 prints 6 A, the valley limit is 4.5 A at least|text
uvlo_rising_V|5|2.75/2.92/3|1|VIN rising
uvlo_falling_V|5|2.6/2.72/2.9|1|VIN falling
reference_V|5|591/600/609|0.001|TJ -40 to 125 C; 594 to 606 mV at 25 C
switch_high_side_mohm|5|/28.8/|1|TJ 25 C, VIN at least 5 V; 30.5 at 3 V
switch_low_side_mohm|5|/15.4/|1|TJ 25 C, VIN at least 5 V; 16.3 at 3 V
current_limit_A|5|4.5/6/7.5|1|valley current set point|type:valley (low side)
current_limit_negative_A|5|1.5/2.5/3.5|1|negative current threshold, magnitude as printed
clock_kHz|5|/1200/|1|TJ 25 C, VOUT 3.3 V
on_time_min_ns|5|/50/|1|TJ 25 C
off_time_min_ns|5|/100/|1|VFB 0.5 V
en_rising_V|5|1.07/1.18/1.33|1|EN rising
en_falling_V|5|0.95/1/1.2|1|EN falling
soft_start_ms|5|/1.39/|1|internal
hiccup_fb_pct|5|55/60/65|1|output undervoltage trip
hiccup_off_ms|5|/13/|1|undervoltage detect to restart
tsd_C|5|/155/|1|junction temperature rising
tsd_hysteresis_C|6|/20/|1|junction temperature falling''',
 equations=dict(clock_setting=dict(expr='No setting pin: 1200 kHz typ at V_OUT 3.3 V from an on time that follows V_OUT/V_IN',src='ds',loc='p. 5 switching frequency',method='table'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground), feed-forward capacitor 10 to 470 pF across R1 from 1.8 V up',src='ds',loc='table 8-2, p. 16',check=f'R1 135 kohm, R2 30 kohm (3.3 V row): V_OUT = {divide(.6,135,30):.3f} V (computed)')),
 ext='''inductor_3V3_uH|16|1.2/1.5/4.7|1|3.3 V output
inductor_5V_uH|16|1.5/1.8/4.7|1|5 V output
cout_uF|16|22/44/100|1|table 8-2''')
F['tps560200'] = fam(
 family='TPS560200',lib='SLVMBA4',lib_title='TPS560200 PSpice transient model',
 parts={'TPS560200DBVR':dict(pkg='DBV5',pins='EN GND PH VIN VSENSE',rows='iout_max_A|1|//500|0.001|title|text')},
 summary='4.5-17 V input, 500 mA synchronous step-down converter with integrated 950/330 mohm switches, 600 kHz adaptive on time (D-CAP2), pulse skipping at light load, 0.8 V reference, 2 ms internal soft start, hiccup',
 rows='''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
sw_abs_max_V|4|-0.6//20|1|PH; -2 to 20 V for 10 ns
tj_max_C|4|-40//125|1|operating junction temperature
theta_ja_K_W|4|/166.8/|1|JEDEC board
theta_jc_top_K_W|4|/100/|1|JEDEC board
theta_jb_K_W|4|/75.5/|1|JEDEC board
uvlo_rising_V|4|3.9/4.35/4.5|1|VIN rising; hysteresis 200 mV
shutdown_uA|5|2.0/3.7/9|1|EN 0 V, VIN 12 V
quiescent_uA|5|35/60/95|1|VSENSE 850 mV, VIN 12 V, not switching
en_rising_V|5|/1.16/1.29|1|EN rising
en_falling_V|5|1.05/1.13/|1|EN falling
soft_start_ms|5|/2/|1|VSENSE from 0 to 0.8 V
reference_V|5|0.789/0.800/0.811|1|VIN 12 V, continuous mode; 0.804 V typ when skipping pulses
switch_high_side_mohm|5|0.50/0.95/1.50|1000|VIN 12 V
switch_low_side_mohm|5|0.20/0.33/0.55|1000|VIN 12 V
current_limit_A|5|550/650/775|0.001|10 uH, VOUT 1.05 V|type:valley (low side)
on_time_ns|5|130/165/200|1|VIN 12 V, VOUT 1.05 V test
off_time_min_ns|5|/250/400|1|25 C, VSENSE 0.5 V
hiccup_fb_pct|5|56/63/69|1|output undervoltage, falling
hiccup_off_ms|5|/15/|1|
tsd_C|5|/170/|1|shutdown temperature
tsd_hysteresis_C|5|/10/|1|
clock_kHz|11|/600/|1|the value the design equations use''',
 model='''model_reference_V|0.795|reference after soft start|if(V(U1_SS)>0.795, 0.795, V(U1_SS))
model_current_limit_valley_A|0.65|0.2145 V across the 330 mohm low-side switch|V_U5_U28_V87 U5_U28_OCLTHR GND -0.2145|computed
model_uvlo_rising_V|4.35|input|V_u6_V3 u6_N15420180 0 4.35''',
 equations=dict(clock_setting=dict(expr='No setting pin: 600 kHz for design, from an on time that follows V_O/V_IN',src='ds',loc='p. 11 inductor ripple current',method='table'),
  on_time=dict(expr='t_on = 9 pF x 0.25 x V_OUT/(1.208 uS x V_IN) = 1863 ns x V_OUT/V_IN',src='model',loc='TPS560200_TRANS.LIB C_U5_U27_C5, G_U5_U27_ABM2I3, 0.25 from the filtered PH divider R_U5_U18_R40/R39 and E_U5_U18_E11',method='model',check=f'V_IN 12 V, V_OUT 1.05 V: t_on {1863*1.05/12:.0f} ns; the data sheet has 165 ns typ at 12 V (computed)'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2) (R1 from V_OUT to VSENSE, R2 from VSENSE to ground)',src='ds',loc='table 2, p. 11',check=f'R1 61.9 kohm, R2 20 kohm (3.3 V row): V_OUT = {divide(.8,61.9,20):.3f} V (computed)')),
 gaps=[('on_time_min_ns','not in the data sheet, which gives the on time at 12 V input')],
 ext='''inductor_3V3_uH|11|/10/|1|3.3 V output
cout_uF|11|/10/|2|two 10 uF parts''')
F['tps61099'] = fam(
 family='TPS61099 (adjustable) and the fixed TPS610992 to TPS610997, one data sheet',
 lib='SLVMBL7',lib_title='TPS61099 PSpice transient model',libs={'995':('SLVMCO7','TPS610995 PSpice transient model')},
 parts={'TPS61099DRVR':dict(pkg='DRV',pins='GND VOUT FB EN SW VIN EP',rows='vout_V|4|1.8//5.5|1|adjustable version\nreference_V|5|0.98/1.00/1.02|1|PWM; 1.03 V typ in PFM'),
  'TPS610995DRVR':dict(pkg='DRV',pins='GND VOUT FB EN SW VIN EP',vout=3.6,lib='995',rows='output_V|5|3.53/3.6/3.67|1|PWM; 3.71 V typ in PFM',note='FB goes to ground on the fixed version.')},
 summary='0.7-5.5 V input synchronous step-up converter with integrated 250/300 mohm switches, 1 A valley current limit with a 0.35 A current ripple, {out}, 1 uA quiescent current, pass-through when the input is higher than the output',
 rows='''vin_V|4|0.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6.0|1|VIN, SW, VOUT, FB, EN
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/71.7/|1|DRV, JEDEC board
theta_jc_top_K_W|4|/83.0/|1|DRV, JEDEC board
theta_jb_K_W|4|/33.9/|1|DRV, JEDEC board
theta_jc_bot_K_W|4|/14.4/|1|DRV, JEDEC board
uvlo_rising_V|5|/0.6/0.7|1|VIN rising; hysteresis 200 mV
quiescent_uA|5|/0.6/1.5|1|into VOUT, no load, not switching|note:VIN takes 0.4 uA typ (1.1 max) more
shutdown_uA|5|/0.5/1.6|1|VIN 3.7 V, VOUT 0 V
ovp_V|5|5.6/5.8/6.0|1|VOUT rising
switch_low_side_mohm|5|/250/|1|VOUT 5.0 V; 300 at 3.3 V, 400 at 1.8 V
switch_high_side_mohm|5|/300/350|1|VOUT 5.0 V; 350 typ at 3.3 V, 500 typ at 1.8 V
current_ripple_A|5|/350/|0.001|VOUT 5.0 V; 300 mA at 3.3 V, 250 mA at 1.8 V
current_limit_A|5|0.8/1/1.25|1|VOUT at least 2.5 V; 0.75 A typ below|type:valley (rectifier)
en_high_V|6|//1.2|1|threshold, at most; VIN above 1.5 V; 0.8 x VIN below
en_low_V|6|0.4//|1|threshold, at least; VIN above 1.5 V; 0.2 x VIN below
tsd_C|6|/150/|1|junction temperature rising
tsd_hysteresis_C|6|/25/|1|junction temperature falling''',
 model='''model_reference_V|1.0|soft-started reference|E_u2_ABM23 u2_VSS 0 VALUE { IF(V(u2_PG11)<0.5,
model_error_amp_gm_uS|7.5|transconductance to 23.5 pF with a series resistor, clamped to -0.5 and 5 uA|G_u2_ABM2I1 0 u2_ERR_AMP_1 VALUE { LIMIT((V(u2_REF)-V(u2_FB_1))*7.5u,-500n,5u) }
model_switch_low_side_mohm|250|one switch for every output voltage|ron:_u3_S4=250m
model_switch_high_side_mohm|300|rectifier switch|ron:_u3_S3=300m''',
 equations=dict(clock_setting=dict(expr='No clock: hysteretic current control. The inductor current swings by the ripple set inside (0.35 A at 5 V out, 0.3 A at 3.3 V, 0.25 A at 1.8 V), so f = V_IN*(1 - V_IN/V_OUT)/(L*dI)',src='ds',loc='p. 5 inductor current ripple',check=f'V_IN 3.7 V, V_OUT 5 V, L 2.2 uH, 0.35 A: {3.7*(1-3.7/5)/(2.2e-6*.35)/1e6:.2f} MHz (computed)'),
  output_setting=dict(expr='TPS61099: V_OUT = 1.0 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='feedback reference voltage, p. 5',check=check_top(1.0,5,100))),
 gaps=[('reference_V','fixed output: the divider is inside; the adjustable version regulates to 1.00 V'),('clock_kHz','there is no clock: the current ripple and the inductor set the frequency (equations.clock_setting)'),('on_time_min_ns','not in the data sheet')],
 ext='''inductor_uH|4|0.7/2.2/2.86|1|recommended operating conditions
cin_uF|4|1.0/10/|1|input capacitor
cout_uF|4|10/20/100|1|output capacitor''')


RNXPINS = 'PGND VIN NC BOOT VCC AGND FB PG EN VIN PGND SW'
F['lmr33620'] = fam(
 family='LMR33620 (400 kHz A, 1.4 MHz B, 2.1 MHz C)',
 libs=dict(A=('SNVMBH7','LMR33620A PSpice transient model'),B=('SNVMBH4','LMR33620B PSpice transient model'),C=('SNVMBG9','LMR33620C PSpice transient model')),
 lib='SNVMBH7',lib_title='LMR33620A PSpice transient model',
 parts={f'LMR33620{v}{k}R':dict(pkg=pkg,pins=pins,lib=v,f=ft,rows=clk+'\n'+more,model=f'model_clock_kHz|{mf}|oscillator|freq={mf}k\nmodel_error_amp_gm_uS|7|output limited to 3 uA each way|V({"U1_N16804021" if v=="B" else "U1_N16786757"}))*7u, -3u,3u)')
  for v,ft,mf,clocks in (('A','400 kHz','400','340/400/460'),('B','1.4 MHz','1400','1.2/1.4/1.6'),('C','2.1 MHz','2100',None))
  for k,pkg,pins,more in (
   ('DDA','DDA8','PGND VIN EN PG FB VCC BOOT SW EP','''theta_ja_K_W|6|/42.9/|1|DDA, JEDEC board
theta_jc_top_K_W|6|/54/|1|DDA, JEDEC board
theta_jb_K_W|6|/13.6/|1|DDA, JEDEC board
theta_jc_bot_K_W|6|/4.3/|1|DDA, JEDEC board
switch_high_side_mohm|7|/95/160|1|DDA
switch_low_side_mohm|7|/66/110|1|DDA
on_time_min_ns|7|/75/108|1|DDA
off_time_min_ns|7|/50/85|1|DDA'''),
   ('RNX','RNX',RNXPINS,'''theta_ja_K_W|6|/72.5/|1|RNX, JEDEC board
theta_jc_top_K_W|6|/35.9/|1|RNX, JEDEC board
theta_jb_K_W|6|/23.3/|1|RNX, JEDEC board
switch_high_side_mohm|7|/75/145|1|RNX
switch_low_side_mohm|7|/50/95|1|RNX
on_time_min_ns|7|/68/80|1|RNX
off_time_min_ns|7|/52/70|1|RNX'''))
  for clk in ['clock_kHz|7|'+(clocks or ('1.8/2.1/2.4' if k=='DDA' else '1.8/2.1/2.3'))+('|1' if v=='A' else '|1000')+f'|version {v}'+(f', {k}' if v=='C' else '')]},
 summary='3.8-36 V input, 2 A synchronous step-down converter with integrated high-side and low-side switches, fixed {f} clock, peak-current control with internal compensation, light-load pulse skipping, {out}',
 rows='''vin_V|5|3.8//36|1|recommended operating conditions
vin_abs_max_V|5|//38|1|VIN to PGND
vout_V|5|1//24|1|recommended operating conditions
iout_max_A|5|//2|1|recommended operating conditions
tj_max_C|6|-40//125|1|range over which the limits hold
tj_abs_max_C|5|-40//150|1|junction temperature
reference_V|6|0.985/1/1.015|1|FB, PWM
quiescent_uA|6|/24/34|1|not switching, FB 1.2 V
shutdown_uA|6|/5/10|1|EN 0 V
en_threshold_V|6|1.2/1.231/1.26|1|rising; hysteresis 100 mV
current_limit_A|6|2.9/3.5/4|1|high side, 12 V input|type:peak (high side)
current_limit_low_side_A|6|1.95/2.45/2.9|1|low side: the next on time waits until the current is below it|type:valley (low side)
current_peak_min_A|7|/0.54/|1|smallest peak current in light load
on_time_max_us|7|/7/9|1|longest on time in dropout
soft_start_ms|7|2.9/4/6|1|internal
hiccup_ms|8|/94/|1|between bursts while the output is shorted
tsd_C|8|/165/|1|recovery at 148''',
 model='''model_reference_V|1|voltage reference|vref=1
model_switch_high_side_mohm|95|also in the RNX version, which the sheet gives as 75|rdshs=95m
model_switch_low_side_mohm|66|also in the RNX version, which the sheet gives as 50|rdsls=66m
model_current_limit_A|3.5|high side, peak|imaxpk=3.5
model_current_peak_min_A|0.65|smallest peak current; the sheet says 0.54|iminpk=0.65
model_current_limit_low_side_A|2.45|low side, valley|imaxvy=2.45''',
 equations=dict(clock_setting=dict(expr='Fixed by the version letter: A 400 kHz, B 1.4 MHz, C 2.1 MHz. The clock slows down when the on or off time would go below its minimum',src='ds',loc='p. 7 oscillator'),
  output_setting=dict(expr='V_OUT = V_REF*(1 + RFBT/RFBB) (RFBT from the output to FB, RFBB from FB to ground)',src='ds',loc='p. 20 output voltage',check=check_top(1,5,24.9,'RFBT','RFBB')+'; the sheet lists 100 kohm with 24.9 kohm')),
 gaps=[('compensation','internal; the model has it as a netlist, the sheet does not give it')])

F['lmr36006'] = fam(
 family='LMR36006 (1 MHz B, 2.1 MHz C)',
 libs=dict(B=('SNVMBI7','LMR36006B PSpice transient model'),C=('SNVMBQ1','LMR36006C PSpice transient model')),
 lib='SNVMBI7',lib_title='LMR36006B PSpice transient model',
 parts={'LMR36006BRNXR':dict(pkg='RNX',pins=RNXPINS,lib='B',f='1 MHz',rows='clock_kHz|7|0.85/1/1.15|1000|version B',model='model_clock_kHz|1000|oscillator|freq=1000k'),
  'LMR36006CRNXR':dict(pkg='RNX',pins=RNXPINS,lib='C',f='2.1 MHz',rows='clock_kHz|7|1.95/2.1/2.35|1000|version C',model='model_clock_kHz|2100|oscillator|freq=2100k')},
 summary='4.2-60 V input, 0.6 A synchronous step-down converter with integrated high-side and low-side switches, fixed {f} clock, peak-current control with internal compensation, {out}',
 rows='''vin_V|5|4.2//60|1|recommended operating conditions
vin_abs_max_V|5|//66|1|VIN to PGND
iout_max_A|5|//0.6|1|recommended operating conditions
tj_max_C|6|-40//150|1|range over which the limits hold
tj_abs_max_C|5|-40//150|1|junction temperature
theta_ja_K_W|6|/72.5/|1|JEDEC board
theta_jc_top_K_W|6|/35.9/|1|JEDEC board
theta_jb_K_W|6|/23.3/|1|JEDEC board
reference_V|6|0.985/1/1.015|1|FB, PWM
quiescent_uA|6|18/26/36|1|not switching
shutdown_uA|6|/5/|1|EN 0 V
en_threshold_V|6|1.157/1.231/1.3|1|rising; hysteresis 110 mV
current_limit_A|6|0.8/1/1.2|1|high side|type:peak (high side)
current_limit_low_side_A|6|0.6/0.8/0.95|1|low side: the next on time waits until the current is below it|type:valley (low side)
current_peak_min_A|6|/0.18/|1|smallest peak current in light load
switch_high_side_mohm|7|/225/435|1|
switch_low_side_mohm|7|/150/280|1|
on_time_min_ns|7|/55/83|1|
off_time_min_ns|7|/53/73|1|
on_time_max_us|7|/7/12|1|longest on time in dropout
soft_start_ms|7|3/4.5/6|1|internal
hiccup_ms|15|/94/|1|between bursts while the output is shorted|text''',
 model='''model_reference_V|1|voltage reference|vref=1
model_switch_high_side_mohm|225||rdshs=225m
model_switch_low_side_mohm|150||rdsls=150m
model_current_limit_A|1|high side, peak|imaxpk=1
model_current_peak_min_A|0.21|smallest peak current; the sheet says 0.18|iminpk=0.21
model_current_limit_low_side_A|0.8|low side, valley|imaxvy=0.8
model_error_amp_gm_uS|10|output limited to 3 uA each way|V(U1_N16823182))*10u, -3u,3u)''',
 equations=dict(clock_setting=dict(expr='Fixed by the version letter: B 1 MHz, C 2.1 MHz. The clock slows down when the on or off time would go below its minimum',src='ds',loc='p. 7 oscillator'),
  output_setting=dict(expr='V_OUT = V_REF*(1 + RFBT/RFBB) (RFBT from the output to FB, RFBB from FB to ground)',src='ds',loc='p. 22 output voltage',check=check_top(1,5,24.9,'RFBT','RFBB')+'; the sheet lists 100 kohm with 24.9 kohm')),
 gaps=[('compensation','internal; the model has it as a netlist, the sheet does not give it')])

F['tps61220'] = fam(
 family='TPS61220 (adjustable), TPS61221 (3.3 V), TPS61222 (5 V)',lib='SLVMAK1',lib_title='TPS61220 PSpice transient model',
 parts={'TPS61220DCKR':dict(pkg='DCK6',pins='VIN FB GND VOUT L EN',rows='vout_V|4|1.8//6.0|1|adjustable version\nreference_V|4|483/500/513|0.001|FB'),
  'TPS61221DCKR':dict(pkg='DCK6',pins='VIN FB GND VOUT L EN',vout=3.3,rows='output_V|4|3.20/3.30/3.41|1|fixed',note='FB goes to VOUT on the fixed versions. The vendor model is of the adjustable TPS61220.'),
  'TPS61222DCKR':dict(pkg='DCK6',pins='VIN FB GND VOUT L EN',vout=5.0,rows='output_V|4|4.82/5.00/5.13|1|fixed',note='FB goes to VOUT on the fixed versions. The vendor model is of the adjustable TPS61220.')},
 summary='0.7-5.5 V input synchronous step-up converter with integrated switches, hysteretic 200 mA current ripple, {out}, 5.5 uA quiescent current',
 rows='''vin_V|4|0.7//5.5|1|recommended operating conditions
vin_abs_max_V|3|//7.5|1|VIN, L, VOUT, EN, FB
tj_max_C|4|-40//125|1|operating junction temperature
theta_ja_K_W|4|/231.2/|1|JEDEC board
theta_jc_top_K_W|4|/61.8/|1|JEDEC board
theta_jb_K_W|4|/78.8/|1|JEDEC board
current_ripple_A|4|/200/|0.001|inductor current ripple
current_limit_A|4|200/400/|0.001|VOUT 3.3 V, VIN 1.2 V; min 240 mA at 25 C|type:peak (low side)
switch_high_side_mohm|4|/1000/|1|VOUT 3.3 V; 700 at 5 V
switch_low_side_mohm|4|/600/|1|VOUT 3.3 V; 550 at 5 V
quiescent_uA|4|/5/7.5|1|into VOUT, not switching; VIN takes 0.5 typ, 0.9 max more
shutdown_uA|4|/0.2/0.5|1|EN 0 V
en_high_V|4|1.2//|1|VIN above 1.5 V
en_low_V|4|//0.4|1|VIN above 1.5 V
uvlo_falling_V|5|/0.5/0.7|1|VIN falling
ovp_V|5|6.0//7.5|1|VOUT
tsd_C|5|/140/|1|hysteresis 20''',
 model='''model_reference_V|0.5|soft-started reference|E_U2_ABM12 U2_N17638741 0 VALUE { if(V(ENCIR) >0.5, 500m, 0)
model_switch_low_side_mohm|600|one switch for every output voltage|ron:_S18=0.6
model_switch_high_side_mohm|1000|rectifier switch|ron:_S17=1''',
 equations=dict(clock_setting=dict(expr='No clock: hysteretic current control. The inductor current swings by 200 mA, so f = V_IN*(1 - V_IN/V_OUT)/(L*0.2 A) in continuous conduction',src='ds',loc='p. 4 inductor current ripple',check=f'V_IN 1.2 V, V_OUT 3.3 V, L 4.7 uH: {1.2*(1-1.2/3.3)/(4.7e-6*.2)/1e3:.0f} kHz (computed)'),
  output_setting=dict(expr='TPS61220: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='feedback voltage, p. 4',check=check_top(.5,3.3,180))),
 gaps=[('reference_V','fixed output: the divider is inside; the adjustable version regulates to 0.5 V'),('clock_kHz','there is no clock: the 200 mA ripple and the inductor set the frequency (equations.clock_setting)'),('on_time_min_ns','not in the data sheet')])

F['tps62203'] = fam(
 family='TPS62200 (adjustable) and the fixed TPS62201 to TPS62208',
 lib='SLVM371',lib_title='TPS62203 PSpice transient model',
 parts={f'TPS6220{d}DBVR':dict(pkg='DBV5',pins='VI GND EN FB SW',rows='' if v else 'vout_V|5|0.7//|1|up to VI',**(dict(vout=v) if v else {}),
   **({} if d=='3' else dict(note='The vendor model is of the 3.3 V TPS62203: its divider is not for this part.')))
  for d,v in (('0',None),('1',1.5),('2',1.8),('3',3.3),('4',1.6),('5',2.5),('7',1.2),('8',1.875))},
 summary='2.5-6 V input, 300 mA synchronous step-down converter with integrated switches, 1 MHz voltage-mode clock, power save mode at light load, 100 % duty cycle, {out}',
 rows='''vin_V|5|2.5//6|1|input voltage
vin_abs_max_V|3|//7.0|1|supply voltage
iout_max_A|4|//300|0.001|recommended operating conditions
tj_max_C|4|//125|1|operating junction temperature
tj_abs_max_C|3|-40//150|1|operating junction temperature
theta_ja_K_W|4|/220/|1|JEDEC board
theta_jc_top_K_W|4|/125/|1|JEDEC board
theta_jb_K_W|4|/36/|1|JEDEC board
reference_V|5|/0.5/|1|internal reference; output within 3 % over line and load
output_accuracy_pct|5|-3//3|1|0 to 300 mA, over the input range of the version
clock_kHz|5|650/1000/1500|1|PWM
quiescent_uA|5|/15/30|1|no load, not switching
shutdown_uA|5|/0.1/1|1|EN at ground
uvlo_V|5|1.5//2|1|undervoltage lockout threshold
en_high_V|5|1.3//|1|
en_low_V|5|//0.4|1|
switch_high_side_mohm|5|/530/690|1|VIN 3.6 V; 670 typ, 850 max at 2.5 V
switch_low_side_mohm|5|/430/540|1|VIN 3.6 V; 530 typ, 660 max at 2.5 V
current_limit_A|5|380/480/670|0.001|2.5 to 6 V input|type:peak (high side)''',
 model='''model_reference_V|0.5|reference|vref=0.5 rlower=150k rupper=840k
model_current_limit_A|0.48|after soft start, which steps through 61, 120 and 240 mA|V(U4_FULL_CL) > 0.5, 480m
model_divider_top_kohm|840|the divider in the 3.3 V TPS62203|rupper=840k
model_divider_bottom_kohm|150|the divider in the 3.3 V TPS62203|rlower=150k''',
 equations=dict(clock_setting=dict(expr='Fixed 1 MHz clock in PWM; pulses are skipped in power save mode',src='ds',loc='p. 5 oscillator'),
  output_setting=dict(expr='TPS62200: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground); the fixed versions connect FB to the output',src='ds',loc='reference voltage, p. 5',check=check_top(.5,1.8,100)+f'; the TPS62203 model has 840k over 150k: {divide(.5,840,150):.2f} V')),
 gaps=[('on_time_min_ns','not in the data sheet')],notes=['The switch resistances of the vendor model are not one VSWITCH value, so no model_switch_ value is recorded.'])

F['tps62840'] = fam(
 family='TPS62840',lib='SLUM691',lib_title='TPS62840 PSpice transient model',
 parts={'TPS62840DLCR':dict(pkg='DLC',pins='GND VIN MODE EN VSET STOP SW VOS',rows='')},
 summary='1.8-6.5 V input, 750 mA synchronous step-down converter with integrated switches and 60 nA operating current, 1.8 MHz PWM, power save mode at light load, output set to 1.8-3.3 V by one resistor',
 rows='''vin_V|6|1.8//6.5|1|recommended operating conditions
vin_abs_max_V|6|-0.3//7|1|VIN
tj_max_C|6|-40//125|1|operating junction temperature
tj_abs_max_C|6|-40//150|1|operating junction temperature
theta_ja_K_W|6|/105.6/|1|DLC, JEDEC board
theta_jc_top_K_W|6|/75.7/|1|DLC, JEDEC board
theta_jb_K_W|6|/31.9/|1|DLC, JEDEC board
inductor_uH|6|1.51/2.2/2.9|1|effective inductance
cout_uF|6|3/10/40|1|effective output capacitance
cin_uF|6|1/4.7/|1|effective input capacitance
vout_V|13|1.8//3.3|1|sixteen steps of 0.1 V, by the resistor at VSET
output_accuracy_pct|8|-1.5/0/1.5|1|PWM, no load, 1.8 V and above
quiescent_uA|7|/36/100|0.001|into VIN, 25 C, not switching; VOS takes 56 nA typ, 120 max
input_current_no_load_uA|7|/60/|0.001|switching, no load, VOUT 1.8 V
shutdown_uA|7|/25/300|0.001|EN at ground, -40 to 85 C
uvlo_rising_V|7|/1.72/1.8|1|VIN rising
uvlo_falling_V|7|/1.45/1.75|1|VIN falling
en_high_V|7|1.1//|1|EN, MODE, STOP
en_low_V|7|//0.4|1|EN, MODE, STOP
switch_high_side_mohm|8|/430/600|1|VIN 3.6 V, 200 mA; 340 typ, 465 max at 5 V
switch_low_side_mohm|8|/170/240|1|VIN 3.6 V, 200 mA; 135 typ, 180 max at 5 V
current_limit_A|8|1.0/1.2/1.4|1|static; the comparator adds 50 ns of delay|type:peak (high side)
current_limit_low_side_A|8|/1.0/|1|low side|type:valley (low side)
current_limit_negative_A|8|/533/|0.001|PWM mode, low side
clock_kHz|8|/1.8/|1000|VIN 3.6 V, VOUT 1.8 V, MODE high, no load
soft_start_us|8|/120/|1|no load
start_delay_us|8|//200|1|from EN high to the first switching
discharge_current_mA|8|16/35/44|1|EN at ground, into VOS
tsd_C|8|/160/|1|hysteresis 5''',
 model='''model_switch_high_side_mohm|452|VIN 3.6 V, from the table 961 at 1.8 V to 367 at 5 V|(3.6, 452m)(5, 367m)
model_switch_low_side_mohm|181|VIN 3.6 V, from the table 534 at 1.8 V to 149 at 5 V|(3.6, 181m)(5, 149m)
model_current_limit_negative_A|0.68|the sheet says 0.533|V_U21_V5 U21_LS_NEG_CURR_LIM 0 -680m''',
 equations=dict(clock_setting=dict(set_by='fixed',expr='About 1.8 MHz in PWM, set inside; at light load with MODE low the part sends single pulses',src='ds',loc='p. 8 switching frequency'),
  output_setting=dict(expr='A resistor from VSET to ground, read once at start: V_OUT = 1.8 V + 0.1 V*n with n = 0 to 15 for 0, 0.909, 1.74, 2.87, 4.32, 6.04, 8.45, 11.5, 15.8, 21.5, 28.7, 38.3, 52.3, 71.5, 102, 267 kohm (1 %)',src='ds',loc='p. 13 Table 1',check='2.5 V is n = 7: 11.5 kohm')),
 gaps=[('reference_V','the output is set by a resistor code read at start; there is no feedback pin'),('on_time_min_ns','not in the data sheet')])

F['tps631000'] = fam(
 family='TPS631000',locked=['SLVMDV2'],
 parts={'TPS631000DRLR':dict(pkg='DRL8',pins='VOUT LX2 LX1 VIN EN MODE GND FB',rows='')},
 summary='1.6-5.5 V input synchronous buck-boost converter with four integrated 45/50/50/85 mohm switches, 3 A peak switch current, peak-current control at 2 MHz, power save mode, {out} 1.2-5.3 V, internal compensation',
 rows='''vin_V|4|1.6//5.5|1|recommended operating conditions
vout_V|4|1.2//5.3|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, LX1, LX2, VOUT, EN, FB, MODE
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/132.7/|1|JEDEC board
theta_jc_top_K_W|4|/43.8/|1|JEDEC board
theta_jb_K_W|4|/27.3/|1|JEDEC board
reference_V|5|495/500/505|0.001|feedback pin
clock_kHz|5|1.8/2/2.2|1000|switching frequency
current_limit_A|5|2.6/3/3.35|1|Q1, VO 3.3 V, output sourcing current|type:peak (switch), pulse by pulse
switch_high_side_mohm|5|/45/|1|Q1, VIN to LX1, VIN 3.8 V, VO 3.3 V
switch_low_side_mohm|5|/50/|1|Q2, LX1 to ground
switch_boost_low_side_mohm|5|/50/|1|Q3, LX2 to ground
switch_boost_high_side_mohm|5|/85/|1|Q4, LX2 to VOUT
quiescent_uA|5|/8/|1|into VOUT, VIN 2.2 V, VO 3.3 V, not switching|note:VIN takes 0.15 uA typ (6.1 max) more
shutdown_uA|5|/0.5/0.9|1|EN 0 V, VIN 3.8 V, TJ 25 C
uvlo_rising_V|5|1.5/1.55/1.599|1|VIN rising
uvlo_falling_V|5|1.4/1.45/1.499|1|VIN falling, during start-up
en_high_V|5|0.77/0.98/1.2|1|rising threshold of EN and MODE
en_low_V|5|0.5/0.66/0.76|1|falling threshold of EN and MODE
pfm_entry_mA|5|/145/|1|load current at which the power save mode starts, load falling
soft_start_ms|5|6.42/7.55/8.68|1|ramp of the output voltage
output_ovp_V|5|5.55/5.75/5.95|1|rising threshold
inductor_uH|4|0.7/1/1.3|1|recommended operating conditions
cout_min_uF|4|10.4/16.9/330|1|effective, VO 1.2 to 3.6 V; 7.95 uF min from 3.6 to 5.3 V''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 1.8 to 2.2 MHz, 2 typ; no setting pin',src='ds',loc='p. 5 switching frequency',method='table'),
  output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground',src='ds',loc='eq. 1, eq. 4 and table 7-5',check=check_top(.5,3.3,91)+'; the table of the sheet has 511 kohm')),
 gaps=[('on_time_min_ns','not in the data sheet')])
F['tps5450'] = fam(
 family='TPS5450',
 parts={'TPS5450DDAR':dict(pkg='DDA8J',pins='BOOT NC NC VSENSE ENA GND VIN PH EP',rows='')},
 summary='5.5-36 V input, 5 A non-synchronous (external Schottky) step-down converter with an integrated 110 mohm switch, 500 kHz fixed frequency, voltage-mode control with input feed-forward and internal type III compensation, {out}',
 rows='''vin_V|4|5.5//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//40|1|VIN
iout_max_A|6|0//5|1|test range of the reference
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/42.3/|1|standard board; 30 on the custom board of note 4
theta_jc_top_K_W|4|/46.4/|1|JEDEC board
theta_jb_K_W|4|/20.8/|1|JEDEC board
theta_jc_bot_K_W|4|/0.8/|1|JEDEC board
reference_V|6|1.196/1.221/1.245|1|0 to 5 A, over temperature; 1.202 to 1.239 V at 25 C
clock_kHz|6|400/500/600|1|free-running
on_time_min_ns|6|/150/200|1|minimum controllable on time
duty_max_pct|6|87/89/|1|maximum duty cycle
current_limit_A|6|6.0/7.5/9.0|1|over temperature|type:peak (switch), hiccup after it
hiccup_ms|6|13/16/20|1|current limit hiccup time
switch_high_side_mohm|6|/110/230|1|VIN 10 to 36 V; 150 typ at 5.5 V
quiescent_uA|6|/3/4.4|1000|VSENSE 2 V, not switching
shutdown_uA|6|/18/50|1|ENA 0 V
uvlo_rising_V|6|/5.3/5.5|1|start threshold; hysteresis 0.33 V
en_high_V|6|//1.3|1|start threshold
en_low_V|6|0.5//|1|stop threshold
soft_start_ms|6|6.6/8/10|1|internal, 0 to 100 %
tsd_C|6|135/162/|1|thermal shutdown
comp_fp0_Hz|17|/2165/|1|integrator of the internal type III network, eq. 15
comp_fz1_Hz|17|/2170/|1|first zero, eq. 15
comp_fz2_Hz|17|/2590/|1|second zero, eq. 15
comp_fp1_Hz|17|/24/|1000|first pole, eq. 15
comp_fp2_Hz|17|/54/|1000|second pole, eq. 15
comp_fp3_Hz|17|/440/|1000|third pole, eq. 15''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 500 kHz typ, 400 to 600 kHz; no setting pin',src='ds',loc='p. 6 oscillator',method='table'),
  output_setting=dict(expr='V_OUT = 1.221 V*(1 + R1/R2), R1 = 10 kohm from V_OUT to VSENSE, R2 from VSENSE to ground',src='ds',loc='p. 13 output voltage setpoint, eq. 2',check='V_OUT 5 V, R1 10 kohm: R2 = 3.23 kohm (computed); the text takes 3.16 kohm')),
 gaps=[('spice_model','the product page offers no model of this part'),('model_values','the product page offers no model of this part')])
F['tps566231'] = fam(
 family='TPS566231, TPS566238 (forced PWM), P versions with power good in place of the soft-start pin, one data sheet',locked=['SLUM729','SLUM730','SLUM773'],
 parts={'TPS566231RQFR':dict(pkg='RQF',pins='VCC FB EN PGND VIN VIN BST SW SS',mode='pulse skipping at light load',rows='quiescent_uA|5|25/50/75|1|EN 5 V, not switching, no load\nsoft_start_current_uA|6|5/6.5/8.5|1|out of SS'),
  'TPS566231PRQFR':dict(pkg='RQF',pins='VCC FB EN PGND VIN VIN BST SW PG',mode='pulse skipping at light load, power good',rows='quiescent_uA|5|25/50/75|1|EN 5 V, not switching, no load\nsoft_start_ms|6|0.93/1.9/2.9|1|internal'),
  'TPS566238PRQFR':dict(pkg='RQF',pins='VCC FB EN PGND VIN VIN BST SW PG',mode='forced PWM at light load, power good',rows='quiescent_uA|5|275/375/475|1|EN 5 V, not switching, no load\nsoft_start_ms|6|0.93/1.9/2.9|1|internal')},
 summary='3-18 V input, 6 A synchronous step-down converter with integrated 20.8/10.6 mohm switches, D-CAP3 constant on-time control at 600 kHz, {mode}, {out}',
 rows='''vin_V|4|3//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
iout_max_A|4|0//6|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|5|/89.6/|1|JEDEC board; 44 on the maker's evaluation board
theta_jc_top_K_W|5|/72.2/|1|JEDEC board
theta_jb_K_W|5|/25/|1|JEDEC board
shutdown_uA|5|/3.2/5|1|EN 0 V
uvlo_rising_V|5|2.62/2.74/2.86|1|VIN rising
uvlo_falling_V|5|2.44/2.54/2.64|1|VIN falling
reference_V|5|591/600/609|0.001|TJ -40 to 125 C; 594 to 606 mV at 25 C
switch_high_side_mohm|5|/20.8/|1|VIN 5 V and up, TJ 25 C; 25.8 at 3 V
switch_low_side_mohm|5|/10.6/|1|VIN 5 V and up, TJ 25 C; 13 at 3 V
current_limit_A|5|6.1/7.4/8.9|1|over temperature|type:valley (low-side switch)
current_limit_negative_A|5|2/3.4/5.3|1|magnitude
clock_kHz|5|/600/|1|VOUT 1.0 V, TJ 25 C, continuous conduction
on_time_min_ns|5|/50/90|1|by design, TJ 25 C
off_time_min_ns|5|/100/|1|VFB 0.5 V, by design
en_high_V|6|1.13/1.19/1.25|1|EN rising
en_low_V|6|1.01/1.08/1.16|1|EN falling
en_pullup_uA|6|/2/|1|EN 1.0 V
lx_discharge_ohm|6|/114/|1|EN 0 V, output 0.5 V
vcc_V|5|4.7/5/5.2|1|VIN 12 V
tsd_C|6|/160/|1|by design''',
 equations=dict(clock_setting=dict(expr='Fixed 600 kHz (adaptive on time, D-CAP3); no setting pin',src='ds',loc='p. 5 switching frequency',method='table'),
  output_setting=dict(expr='V_OUT = 0.6 V*(1 + R_UPPER/R_LOWER), R_UPPER from V_OUT to FB, R_LOWER from FB to ground',src='ds',loc='p. 16 eq. 4',check=check_top(.6,3.3,10,'R_UPPER','R_LOWER'))))
F['tps53353'] = fam(
 family='TPS53353',lib='SLUM387',lib_title='TPS53353 PSpice transient model',
 parts={'TPS53353DQPR':dict(pkg=None,pkgname='LSON-CLIP-22 (DQP), 6 x 5 mm, thermal pad',body=[6,5,1.5],lands=dual(22,4.95,.5,.85,.28,pad=(3.24,5.48)),landsloc='p. 37-39, DQP drawings (images, read by eye): 0.85 x 0.28 mm lands, 0.5 mm pitch, 5.8 mm over the ends, pad 3.24 x 5.48 mm',
  pins='VFB;EN;PGOOD;VBST;N/C;LL;LL;LL;LL;LL;LL;VIN;VIN;VIN;VIN;VIN;VIN;VREG;VDD;MODE;TRIP;RF;GND (pad)',rows='')},
 summary='1.5-15 V input (4.5-25 V control supply), 20 A synchronous step-down converter with integrated 5.5/2.2 mohm switches, D-CAP adaptive on-time control at 250-970 kHz, pulse skipping or forced continuous conduction, {out}',
 rows='''vin_V|4|1.5//15|1|recommended operating conditions, power input
vdd_V|4|4.5//25|1|recommended operating conditions, control supply
vin_abs_max_V|4|-0.3//25|1|VIN
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|5|/27.2/|1|JEDEC board
theta_jc_top_K_W|5|/17.1/|1|JEDEC board
theta_jb_K_W|5|/5.9/|1|JEDEC board
theta_jc_bot_K_W|5|/1.2/|1|JEDEC board
quiescent_uA|5|/420/590|1|into VDD, EN 5 V, VFB 0.630 V, no load, TA 25 C
shutdown_uA|5|//10|1|into VDD, EN 0 V, TA 25 C
reference_V|5|0.594/0.6/0.606|1|TA -40 to 85 C; 0.597 to 0.603 V at 25 C
vreg_V|5|4.77/5/5.36|1|0 to 30 mA
off_time_min_ns|5|150/260/400|1|TA 25 C
on_time_min_ns|5|/35/|1|VIN 17 V, VOUT 0.6 V, 39 kohm at RF, by design
switch_high_side_mohm|6|/5.5/|1|TA 25 C
switch_low_side_mohm|6|/2.2/|1|TA 25 C; also the current sense
clock_kHz|6|450/500/550|1|RF open; 250 (0 ohm to GND) to 970 kHz (0 ohm to VREG), see clock_setting
clock_range_kHz|6|250//970|1|the settings of RF, typical values
trip_current_uA|6|9.4/10/10.6|1|out of TRIP, 25 C; +4700 ppm/C
trip_range_V|6|0.4//1.2|1|voltage at TRIP
ocl_threshold_mV|6|32/37.5/43|1|valley, across the low-side switch, TRIP 1.2 V; 12.5 typ at 0.4 V
en_high_V|6|1.8//|1|enabled
en_low_V|6|//0.6|1|disabled
zero_cross_adjust_mV|6|3//15|1|range of the automatic zero crossing adjustment''',
 model='''model_reference_V|0.6|reference|.PARAM  vref=0.6
model_switch_high_side_mohm|5|high-side switch|ron:_U8_S1=5m
model_switch_low_side_mohm|1.5|low-side switch|ron:_U8_S2=1.5m
model_ramp_top_mV|3.5|internal ramp at the comparator, upper end|LIMIT((V(U3_RMPIN)-0.007),-7m,3.5m)
model_ramp_bottom_mV|-7|internal ramp at the comparator, lower end|LIMIT((V(U3_RMPIN)-0.007),-7m,3.5m)
model_en_threshold_V|1.8|EN|if(V(EN)>1.8,1,0)''',
 equations=dict(clock_setting=dict(set_by='resistor',expr='RF to GND: 0 ohm 250 kHz, 187 kohm 300 kHz, 619 kohm 400 kHz; open 500 kHz; RF to VREG: 866 kohm 650 kHz, 309 kohm 750 kHz, 124 kohm 850 kHz, 0 ohm 970 kHz (typical)',src='ds',loc='p. 6 switching frequency',method='table'),
  output_setting=dict(expr='R1 = (V_OUT - I_ripple*ESR/2 - 0.6 V)/0.6 V*R2, R1 from V_OUT to VFB, R2 from VFB to ground, 1 to 20 kohm; the valley of the ripple is regulated',src='ds',loc='eq. 11',check='V_OUT 1.2 V, no ripple, R2 10 kohm: R1 = 10 kohm (computed)'),
  current_limit_setting=dict(expr='I_OCP = V_TRIP/(32*R_DS(on),low) + I_ripple/2, V_TRIP = R_TRIP*10 uA, at most 1.2 V',src='ds',loc='p. 16 eq. 1 and 2',check='V_TRIP 1.2 V, 2.2 mohm: 1.2/(32*0.0022) = 17.0 A in the valley (computed); the low-side resistance rises with temperature like the TRIP current')),
 gaps=[('current_limit_A','set by the resistor at TRIP; see current_limit_setting')])

PWPT = 'theta_ja_K_W|4|/46.9/|1|PWP, JEDEC board\ntheta_jc_top_K_W|4|/25.8/|1|PWP, JEDEC board\ntheta_jb_K_W|4|/19.4/|1|PWP, JEDEC board\ntheta_jc_bot_K_W|4|/2.2/|1|PWP, JEDEC board'
RSAT = 'theta_ja_K_W|4|/35.5/|1|RSA, JEDEC board\ntheta_jc_top_K_W|4|/36.7/|1|RSA, JEDEC board\ntheta_jb_K_W|4|/12.9/|1|RSA, JEDEC board\ntheta_jc_bot_K_W|4|/3.8/|1|RSA, JEDEC board'
TPS6103 = [(0,dict(rows=PWPT+'\nreference_V|5|490/500/510|0.001|FB\nvout_V|5|1.8//5.5|1|adjustable range')),(1,dict(vout=3.3,rows=PWPT)),(2,dict(vout=5.0,rows=PWPT))]

LM2675 = '''vin_abs_max_V|5|//45|1|supply voltage
iout_max_A|7|//1|1|load range of the output specification
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|//150|1|junction temperature
theta_ja_K_W|5|/105/|1|SOIC-8 with about 1 in2 of copper
clock_kHz|7|225/260/275|1|typical at 25 C, limits -40 to 125 C
current_limit_A|7|1.2/1.55/2.2|1|-40 to 125 C; 1.25 to 2.1 at 25 C|type:peak (switch), pulse by pulse
switch_high_side_mohm|7|/0.25/0.5|1000|1 A, limit at -40 to 125 C; 0.3 max at 25 C
quiescent_uA|7|/2.5/3.6|1000|not switching
shutdown_uA|7|/50/150|1|ON/OFF 0 V
en_high_V|7|/1.4/2|1|ON/OFF, limit for on over temperature
en_low_V|7|0.8//|1|ON/OFF, limit for off over temperature
enable_pullup_uA|7|7/20/37|1|out of ON/OFF at 0 V'''
F['lm2675'] = fam(
 family='LM2675',lib='SNVM876',lib_title='LM2675-ADJ PSpice transient model',locked=['SNVM533'],
 parts={**{f'LM2675M-{o}/NOPB':dict(pkg='D8',pins='CB NC NC FB ON/OFF GND VIN VSW',dropmodel=['model_reference_V'],note='Model values are of the ADJ version; the fixed ones differ by the divider inside.',vout=v,rows=rows) for o,v,rows in (
   ('3.3',3.3,'vin_V|6|8//40|1|full load; 6.5 V and up for 0.5 A\nvout_V|6|3.201/3.3/3.399|1|-40 to 125 C; 3.251 to 3.35 at 25 C'),
   ('5.0',5.0,'vin_V|6|8//40|1|full load; 6.5 V and up for 0.5 A\nvout_V|6|4.85/5/5.15|1|-40 to 125 C; 4.925 to 5.075 at 25 C'),
   ('12',12.0,'vin_V|6|15//40|1|full load\nvout_V|6|11.64/12/12.36|1|-40 to 125 C; 11.82 to 12.18 at 25 C'))},
  'LM2675M-ADJ/NOPB':dict(pkg='D8',pins='CB NC NC FB ON/OFF GND VIN VSW',rows='vin_V|7|8//40|1|full load; 6.5 V and up for 0.5 A\nreference_V|7|1.174/1.21/1.246|1|-40 to 125 C; 1.192 to 1.228 at 25 C')},
 summary='8-40 V input, 1 A non-synchronous (external Schottky) step-down converter with an integrated 0.25 ohm high-side switch, 260 kHz fixed frequency, internal voltage-mode compensation, {out}',
 rows=LM2675,
 model='''model_reference_V|1.215|reference|IF(V(ILIM_OR_ONOFF,GND) > 1.4 , 1.215 , 0)
model_current_limit_A|1.55|peak switch current|IF( I(VSENSE) > 1.55 , 5 , 0)
model_ea_gm_mS|0.48|error amplifier|GM1 GND 15 EA1 REFV 4.8E-4
model_comp_r_kohm|15|in series with model_comp_c_nF at the amplifier output|R5 17 18 15K
model_comp_c_nF|10|in series with model_comp_r_kohm|C1 18 GND 10NF
model_comp_cp_pF|105|across model_comp_r_kohm|C6 17 18 105P
model_ea_ro_kohm|300|amplifier output to ground|R10 17 GND 300K
model_ea_gain_ratio|0.8|from the compensation node to the comparator|E1 ErrOut Gnd 17 Gnd 0.8
model_startup_V|7.9|the model does not run below this input|IF((V(VIN,GND) > 7.90
model_switch_drain_mohm|70.5|drain resistance of the switch; the channel comes on top|RD  10  1  70.5M''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 260 kHz typ, 225 to 275 kHz; no setting pin',src='ds',loc='p. 7 oscillator frequency',method='table'),
  output_setting=dict(expr='ADJ: V_OUT = 1.21 V*(1 + R2/R1), R1 from FB to ground, 240 ohm to 1.5 kohm, R2 from V_OUT to FB; fixed versions: FB to the output capacitor',src='ds',loc='section 7.2.2.2.1, eq. 3',check='R1 1 kohm, R2 15.4 kohm: 1.21*16.4 = 19.8 V (computed); the example of the sheet asks for 20 V')),
 gaps=[('on_time_min_ns','not in the data sheet'),('reference_V','fixed output version: the divider is inside; the adjustable version has 1.21 V')],
 notes=['LM2675MX is the same part on a reel.'])
F['tps82130'] = fam(
 family='TPS82130',lib='SLVMBG8',lib_title='TPS82130 PSpice transient model',
 parts={'TPS82130SILR':dict(pkg='SIL',pins='EN VIN GND VOUT VOUT FB PG SS/TR GND',rows='')},
 summary='3-17 V input, 3 A synchronous step-down power module with the 1 uH inductor and 90/40 mohm switches inside, DCS-Control at 2 MHz with power save mode, internal compensation, {out} 0.9-6 V',
 rows='''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
vout_V|4|0.9//6|1|recommended operating conditions
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//125|1|absolute maximum module temperature, inductor included; 110 for 100 000 h
theta_ja_K_W|4|/58.2/|1|JEDEC board; 46.1 on the maker's evaluation board
theta_jc_top_K_W|4|/9.4/|1|JEDEC board
theta_jb_K_W|4|/14.4/|1|JEDEC board
theta_jc_bot_K_W|4|/21.3/|1|JEDEC board
reference_V|5|785/800/815|0.001|PWM; up to 823 mV in power save mode with 22 uF
clock_kHz|5|/2.0/|1000|1 A, VOUT 1.8 V
on_time_min_ns|8|/80/|1|approximately, by which low outputs lower the frequency
current_limit_A|5|3.6/4.2/4.9|1|VIN 6 V, TA 25 C|type:peak (high-side switch)
switch_high_side_mohm|5|/90/170|1|VIN 6 V and up; 120 typ at 3 V
switch_low_side_mohm|5|/40/70|1|VIN 6 V and up; 50 typ at 3 V
dropout_resistance_mohm|5|/125/|1|100 % duty, VIN 6 V and up, inductor included; 160 at 3 V
inductor_uH|7|/1/|1|inside the module
quiescent_uA|5|/20/35|1|no load, not switching
shutdown_uA|5|/1.5/7.4|1|EN low
uvlo_rising_V|5|2.8/2.9/3.0|1|VIN rising
uvlo_falling_V|5|2.6/2.7/2.8|1|VIN falling
en_high_V|5|0.9//|1|EN, guaranteed on; 0.65 typ
en_low_V|5|//0.3|1|EN, guaranteed off; 0.45 typ
soft_start_current_uA|5|2.1/2.5/2.8|1|out of SS/TR
tsd_C|5|/160/|1|temperature rising''',
 model='''model_inductor_uH|1|power inductor|L_L2         SW N303031  1u
model_inductor_dcr_mohm|10.8|in series with the inductor|R_R6         N303031 VOS  10.8m
model_switch_high_side_mohm|115|high-side switch|ron:_U7_S1=115m
model_switch_low_side_mohm|52|low-side switch|ron:_U7_S2=52m
model_current_limit_A|4.2|high side; 2.5 while the limit is latched|IF(V(U5_CL_MASK) > 0.5, 2.5, 4.2)
model_current_limit_valley_A|3.2|low side|E_U5_ABM4         U5_N20257 0 VALUE { 3.2    }
model_diode_drop_mV|545|body diodes|V_U7_V1         U7_N14956521 SW 545m
model_uvlo_rising_V|2.9|0.2 V hysteresis|(V(U5_N06443) + 2.9)
model_ss_current_uA|2.5|out of SS/TR|V(U11_N220353)*2.5u''',
 equations=dict(clock_setting=dict(expr='t_ON = 500 ns*V_OUT/V_IN, f = V_OUT/(V_IN*t_ON) = 2 MHz in continuous conduction; no setting pin',src='ds',loc='p. 7 eq. 1',check='V_OUT 1.8 V, V_IN 12 V: t_ON = 75 ns (computed), at the 80 ns minimum'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2), R1 from V_OUT to FB, R2 from FB to ground, at most 100 kohm',src='ds',loc='eq. 6',check=check_top(.8,3.3,100))))
F['lm5017'] = fam(
 family='LM5017',lib='SNVMAM1',lib_title='LM5017 PSpice transient model',locked=['SNVM020'],
 parts={'LM5017MRX/NOPB':dict(pkg='DDA8',pins='RTN VIN UVLO RON FB VCC BST SW EP',rows='theta_ja_K_W|4|/41.1/|1|DDA, JEDEC board\ntheta_jc_top_K_W|4|/37.3/|1|DDA, JEDEC board\ntheta_jb_K_W|4|/30.6/|1|DDA, JEDEC board\ntheta_jc_bot_K_W|4|/2.4/|1|DDA, JEDEC board'),
  'LM5017SD/NOPB':dict(pkg='NGU',pins='RTN VIN UVLO RON FB VCC BST SW EP',rows='theta_ja_K_W|4|/41.3/|1|NGU, JEDEC board\ntheta_jc_top_K_W|4|/34.7/|1|NGU, JEDEC board\ntheta_jb_K_W|4|/19.1/|1|NGU, JEDEC board\ntheta_jc_bot_K_W|4|/3.2/|1|NGU, JEDEC board')},
 summary='7.5-100 V input, 600 mA synchronous step-down (buck or fly-buck) converter with integrated 0.8/0.45 ohm switches, constant on-time control with the frequency set by a resistor, always in continuous conduction, needs feedback ripple, {out}',
 rows='''vin_V|4|7.5//100|1|recommended operating conditions
vin_abs_max_V|4|-0.3//100|1|VIN, UVLO, RON
iout_max_A|1|//600|0.001|rated output current
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|junction temperature
reference_V|5|1.2/1.225/1.25|1|FB, on trip point
on_time_ns|5|188/250/336|1|VIN 48 V, 100 kohm at RON
on_time_min_ns|3|100//|1|recommended smallest programmed on time, at the highest input
off_time_min_ns|6|/144/|1|FB 0 V
current_limit_A|5|0.7/1.02/1.3|1|-40 to 125 C|type:peak (high-side switch), then an off time that depends on FB and VIN
current_limit_delay_ns|5|/150/|1|time to switch off
current_limit_off_time_us|5|/2.5/|1|FB 1 V, VIN 48 V; 12 at FB 0.1 V
switch_high_side_mohm|5|/0.8/1.8|1000|0.2 A
switch_low_side_mohm|5|/0.45/1|1000|0.2 A
quiescent_uA|5|/1.75/|1000|not switching, FB 3 V
shutdown_uA|5|/50/225|1|UVLO 0 V
vcc_V|5|6.25/7.6/8.55|1|VIN 48 V, 20 mA
vcc_uvlo_V|5|4.15/4.5/4.9|1|VCC rising, 0.3 V hysteresis
uvlo_threshold_V|5|1.19/1.225/1.26|1|UVLO pin rising
uvlo_hyst_uA|5|10/20/29|1|into the divider at UVLO, magnitude
output_ovp_V|5|/1.62/|1|FB, switch off
tsd_C|5|/165/|1|20 C hysteresis''',
 model='''model_reference_V|1.225|reference|.PARAM  vref=1.225
model_on_time_factor_s_V_ohm|1e-10|t_ON = this x R_ON/V_IN: 10 pF charged to VREF by 0.1 x VREF x the current of R_ON|0.1*VREF*I(V_U5_VF1)|computed
model_switch_high_side_mohm|1000|high-side switch|ron:_U1_S5=1.0
model_switch_low_side_mohm|600|low-side switch|ron:_U1_S9=0.6
model_current_limit_A|1|high side|IF(V(U1_N211031, 0)>1.00,5,0)''',
 equations=dict(clock_setting=dict(set_by='resistor',expr='f_SW = V_OUT/(9e-11*R_ON); t_ON = 1e-10*R_ON/V_IN, at least 100 ns at the highest input',src='ds',loc='eq. 1, 3 and 12',check='V_OUT 10 V, f 225 kHz: R_ON = 10/(9e-11*225e3) = 494 kohm (computed); the sheet has 493 kohm and takes 499 kohm'),
  output_setting=dict(expr='V_OUT = 1.225 V*(1 + R_FB2/R_FB1), R_FB2 from V_OUT to FB, R_FB1 from FB to ground; the valley of the ripple at FB is regulated',src='ds',loc='eq. 2',check='R_FB2 6.98 kohm, R_FB1 1 kohm: 1.225*7.98 = 9.78 V (computed); the sheet uses them for 10 V')),
 gaps=[('clock_kHz','set by the resistor at RON; see clock_setting'),('clock_range_kHz','the data sheet prints only the upper end, 1 MHz (p. 1)')])
F['tps61030'] = fam(
 family='TPS61030',lib='SLIM126',lib_title='TPS61030 PSpice transient model',
 parts={**{f'TPS6103{d}PWPR':dict(pkg='PWP16',pins='SW SW PGND PGND PGND VBAT LBI SYNC EN LBO GND FB VOUT VOUT VOUT NC PGND',**x) for d,x in TPS6103},
  **{f'TPS6103{d}RSAR':dict(pkg='RSA',pins='VOUT NC SW SW PGND PGND PGND VBAT LBI SYNC EN LBO GND FB VOUT VOUT PGND',**{**x,'rows':x['rows'].replace(PWPT,RSAT)}) for d,x in TPS6103 if d<2}},
 summary='1.8-5.5 V input synchronous step-up (boost) converter with integrated 55/55 mohm switches, 4 A peak switch current, 600 kHz fixed frequency with optional power save mode, internal compensation, {out}',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions, VBAT
vin_abs_max_V|4|-0.3//7|1|SW, VOUT, VBAT, EN, FB, SYNC
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
clock_kHz|5|500/600/700|1|oscillator; synchronization 500 to 700
current_limit_A|5|3600/4000/4500|0.001|VOUT 5 V|type:peak (low-side switch); 0.4 times this at start-up
switch_low_side_mohm|5|/55/|1|VOUT 5 V
switch_high_side_mohm|5|/55/|1|rectifier switch, VOUT 5 V
quiescent_uA|5|/10/25|1|into VBAT, no load, 1.8 V to 5 V|note:VOUT takes 10 uA typ (20 max) more
shutdown_uA|5|/0.1/1|1|EN 0 V, VBAT 2.4 V
uvlo_falling_V|5|/1.5/|1|at LBI's supply, voltage falling
tsd_C|5|/140/|1|20 C hysteresis''',
 model='''model_current_limit_A|4|peak switch current|PARAMS: Isw=4000m
model_switch_low_side_mohm|55|sense and switch resistance|.Param RswN = 55m''',
 equations=dict(clock_setting=dict(expr='Fixed internal oscillator, 600 kHz typ, 500 to 700 kHz; a clock of 500 to 700 kHz at SYNC takes over',src='ds',loc='p. 5 oscillator frequency',method='table'),
  output_setting=dict(expr='TPS61030: V_OUT = 0.5 V*(1 + R3/R4), R3 from V_OUT to FB, R4 from FB to ground, 180 kohm (below 500 kohm); TPS61031 3.3 V and TPS61032 5 V: FB to V_OUT',src='ds',loc='eq. 1 of the application section',check=check_top(.5,3.3,180,'R3','R4')+'; the sheet takes 1 Mohm')),
 gaps=[('on_time_min_ns','not in the data sheet'),('reference_V','fixed output version: the divider is inside; the adjustable version has 0.5 V')])



def squash(s):
    return re.sub(r'\s+','',s).lower()


def library(path):
    """The text of the top-level model library in a TI model archive, and its name."""
    with zipfile.ZipFile(path) as z:
        for i in z.infolist():
            if i.filename.lower().endswith('.lib'):
                raw = z.read(i)
                if b'.subckt' in raw.lower() and b'$cdnencstart' not in raw.lower():
                    return re.sub(r'\r?\n\+ ?',' ',raw.decode('latin1')).replace('\r',''),i.filename.split('/')[-1]
    raise ValueError(f'{path}: no readable library')


def section(key,page):
    return f'p. {page} '+('Absolute Maximum Ratings' if 'abs_max' in key else 'Thermal Information' if key.startswith(('theta','psi')) else 'Specifications')


def sheet(pdf,rows):
    out = {}
    for line in filter(None,rows.splitlines()):
        base,flags = line.split('|')[:5],line.split('|')[5:]
        base[2] = '/'.join((base[2]+'//').split('/')[:3])
        out.update(declared(pdf,'|'.join(base)))
        p = out[base[0]]
        p['loc'] = section(base[0],base[1])
        for f in (flags[0].split(' ; ') if flags else []):
            k,_,v = f.partition(':')
            if k=='text':
                p.update(method='text',loc=f'p. {base[1]} text')
            else:
                p[k] = v
    return out


def model_params(lib,name,rows):
    flat,out = squash(lib),{}
    for line in filter(None,rows.splitlines()):
        key,value,cond,snippet,*how = line.split('|')
        if snippet.startswith('ron:'):
            m,r = snippet[4:].split('=')
            if not re.search(rf'(?i)\.model\s+{re.escape(m)}\s+vswitch[^\n]*\bron\s*=\s*{re.escape(r)}\b',lib):
                raise ValueError(f'{key}: no {snippet} in {name}')
            where = f'.MODEL {m} Ron={r}'
        elif snippet.startswith('re:'):
            m = re.search(snippet[3:].replace(' ',r'\s+'),lib)
            if not m:
                raise ValueError(f'{key}: {snippet} matches nothing in {name}')
            where = re.sub(r'\s+',' ',m[0])
        else:
            if squash(snippet) not in flat:
                raise ValueError(f'{key}: "{snippet}" is not in {name}')
            where = snippet
        out[key] = dict(typ=float(value),cond=cond,src='model',loc=f'{name}: {where}',method='computed' if how else 'model')
    return out


def clock_check(params,summary,vout):
    """One worked example of the switch on time at the nominal frequency."""
    c = params['clock_kHz']
    f = c.get('typ',(c.get('min',0)+c.get('max',0))/2)
    of = f'{f:g} kHz'+('' if 'typ' in c else ' (middle of the range)')
    low = params['vin_V']['max']<=7
    if 'step-up' in summary:
        vin,vout = (3.6,12) if '38 V' in summary else (2.4,3.3) if low else (5,12)
        duty,law = 1-vin/vout,'1 - V_IN/V_OUT'
    elif 'buck-boost' in summary:
        return f'{of}: period {1e6/f:.0f} ns (computed)'
    else:
        vin,vout = (5,vout or 1.8) if low else (12,vout or 3.3) if (vout or 0)<12 else (24,vout)
        duty,law = vout/vin,'V_OUT/V_IN'
    return f'{of}, V_IN {vin:g} V, V_OUT {vout:g} V: on time ({law})/f = {duty/f*1e6:.0f} ns without the switch and diode drops (computed)'


def record(mpn,cache):
    file,f = next((k,v) for k,v in F.items() if mpn in v['parts'])
    p = f['parts'][mpn]
    pdf = cache/(file+'.pdf')
    date = lambda x:datetime.date.fromtimestamp(x.stat().st_mtime).isoformat()
    first = text(pdf,1)
    rev = re.search(r'\b(S[LN]\w{5,7})\s*-\s*([A-Z]+ \d{4})(?:\s*-\s*REVISED ([A-Z]+ \d{4}))?',first)
    source = lambda i,kind,url,r,path,**k:dict(id=i,kind=kind,url=url,revision=r,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),**k)
    sources = [source('ds','datasheet',DS.format(file),rev[0].replace('  ',' ') if rev else 'revision not printed on page 1',pdf)]
    params = sheet(pdf,'\n'.join([f['rows'],p['rows'],f.get('ext','')]))
    if 'clock' in f:
        params['clock_kHz'] = f['clock']
    models,notes,libname = [],[],None
    if 'lib' in f:
        number,title = f['libs'][p['lib']] if 'lib' in p else (f['lib'],f['lib_title'])
        path = cache/'models'/(number+'.zip')
        lib,libname = library(path)
        sources.append(source('model','model',ZIP.format(number),f'{number} "{title}"',path,note=f'{libname}, plain text netlist'))
        models.append(dict(url=ZIP.format(number),kind='spice',note=f'{title}, {libname}; readable, values in the model_ parameters'))
        params.update(model_params(lib,libname,'\n'.join([f.get('model',''),p.get('model','')])))
        if 'libcheck' in f and squash(f['libcheck']) not in squash(lib):
            raise ValueError(f'{mpn}: {f["libcheck"]}')
        if f.get('partly_closed'):
            notes.append('The vendor model sets the switch resistances by partly closing VSWITCH elements with a control voltage that follows VIN; that gives a value only inside PSpice, so no model_switch_ value is recorded. Use the data-sheet resistances.')
        for k in p.get('dropmodel',[]):
            del params[k]
    for number in f.get('locked',[]):
        models.append(dict(url=ZIP.format(number),kind='spice',note=f.get('lock_note','encrypted PSpice library: it runs in PSpice, its values cannot be read')))
    equations = {k:(e(libname) if callable(e) else dict(e)) for k,e in f['equations'].items()}
    if 'check' not in equations['clock_setting']:
        equations['clock_setting']['check'] = clock_check(params,f['summary'],p.get('vout'))
    for k in p.get('leave',{}):                                           # a row of the family table that is not of this version
        del params[k]
    gaps = [dict(key=k,reason=r) for k,r in [*f.get('gaps',[]),*p.get('leave',{}).items()] if k not in params]+[STOCK]
    if 'lib' not in f and 'spice_model' not in [g['key'] for g in gaps]:
        gaps.append(dict(key='model_values',reason=f.get('lock_note','the vendor model is encrypted, so no value could be read from it')))
    pins = p['pins'].split(';') if ';' in p['pins'] else p['pins'].split()
    if p['pkg']:
        drawing,name,body,lands,numbers = PACKAGE[p['pkg']]
        total = int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True).stdout)[1])
        if drawing=='KTT0005B':
            page = {'lm2576':44,'lm2596':45}[file]
        else:
            page = next(i for i in range(total,0,-1) if drawing in (t:=text(pdf,i)) and 'LAND PATTERN EXAMPLE' in t and 'BOARD LAYOUT' in t)
            printed = text(pdf,page)
            for n in numbers.split():
                if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)',printed):
                    raise ValueError(f'{mpn}: {n} is not on the land drawing, p. {page}')
        package = dict(name=name,body_mm=body,pins={str(i+1):x for i,x in enumerate(pins)},lands_mm=lands,src='ds',loc=f'p. {page} {drawing} land pattern')
        if drawing=='KTT0005B':
            package['pins']['TAB'] = 'GROUND'
    else:
        package = dict(name=p['pkgname'],body_mm=p['body'],pins={str(i+1):x for i,x in enumerate(pins)},src='ds',loc=p.get('landsloc','pin functions table'))
        if 'lands' in p:
            package['lands_mm'] = p['lands']
        else:
            gaps.append(dict(key='package.lands_mm',reason=p.get('nolands',f.get('nolands'))))
    out = f"{p['vout']:g} V fixed output" if 'vout' in p else 'adjustable output'
    summary = f"{mpn.split('/')[0]}: "+f['summary'].format(out=out,mode=p.get('mode',''),f=p.get('f',''),r=p.get('r',''),m=p.get('m',''))+f", {package['name']}."
    notes += f.get('notes',[])+([p['note']] if 'note' in p else [])
    variants = [dict(mpn=m,note='this record' if m==mpn else 'own record') for m in f['parts']]
    rec = dict(schema='haslam.part/1',mpn=mpn,manufacturer='Texas Instruments',**{'class':'controller'},status='research record',summary=summary,family=f['family'],variants=variants,
               sources=sources,params=params,equations=equations,models=models,gaps=gaps,notes=notes,package=package)
    return {k:v for k,v in rec.items() if v!=[]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_args(argv)
    every = [m for f in F.values() for m in f['parts']]
    bad = 0
    for mpn in every if a.mpn==['all'] else a.mpn:
        try:
            rec = record(mpn,a.cache)
        except (ValueError,StopIteration) as e:
            print(f'{mpn}: {type(e).__name__} {e}'); bad = 1
            continue
        path = partlib.ROOT/'controller'/partlib.filename(mpn)
        partlib.write(path,rec)
    return bad


if __name__=='__main__':
    sys.exit(main())
