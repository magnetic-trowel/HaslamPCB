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
import functools
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import _haslam  # noqa: F401
import check_columns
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


def along_x(n,span,pitch,w,h,pad):
    """Two rows along x: pins 1 to n/2 left to right at the bottom, the rest right to left at the top, and a middle pad."""
    at = [round((i-(n/2-1)/2)*pitch,4) for i in range(n//2)]
    return [[str(i+1),x,span/2,h,w] for i,x in enumerate(at)]+[[str(n//2+i+1),-x,-span/2,h,w] for i,x in enumerate(at)]+[[str(n+1),0,0,*pad]]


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
KTW = [*[[str(i+1),6.2225,round(3.81-1.27*i,4),2.16,.91] for i in range(7)],['TAB',-2.0975,0,10.41,10.8]]
# drawings whose dimensions are lines, not text, with the page of each sheet: read from the rendered page
DRAWN = {'KTT0005B':{'lm2576':44,'lm2596':45,'lm2595':42},'KTW0007B':{'lm2676':38,'lm2678':36,'lm2679':36},'NHM0014A':{'lm2676':39,'lm2678':37,'lm2679':37},
 'NHN0016A':{'lm2674':42,'lm2675':37},'DQC0010A':{'tps62175':32},'DDA (R-PDSO-G8)':{'tps54332':34},'YFP0008':{'tps62743':22},'YZR0005':{'lm3671':36}}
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
 'KTW':('KTW0007B','TO-263-7 (KTW0007B)',[10.16,8.64,4.57],KTW,''),
 'NHM':('NHM0014A','WSON-14 (NHM0014A)',[6,5,1],along_x(14,4.6,.8,.8,.4,(5,3.2)),''),
 'NHN':('NHN0016A','WSON-16 (NHN0016A)',[5,5,.8],along_x(16,4.3,.5,.5,.25,(4,3.2)),''),
 'DQC':('DQC0010A','WSON-10 (DQC0010A)',[3,2,.8],dual(10,1.9,.5,.5,.25,pad=(.84,2.4)),''),
 'DDA8G':('DDA (R-PDSO-G8)','HSOIC-8 with pad (DDA)',[4.9,3.9,1.7],dual(8,5.75,1.27,2.2,.5,pad=(2.94,4.89)),''),
 'YFP8':('YFP0008','DSBGA-8 (YFP0008)',[1.56,.87,.531],[[f'{c}{n}',(n-1.5)*.4,round((i-1.5)*.4,4),.23,.23] for i,c in enumerate('ABCD') for n in (1,2)],''),
 'YZR5':('YZR0005','DSBGA-5 (YZR0005)',[1.38,1.05,.675],[['A1',-.433,.25,.2625,.2625],['A3',-.433,-.25,.2625,.2625],['B2',0,0,.2625,.2625],['C1',.433,.25,.2625,.2625],['C3',.433,-.25,.2625,.2625]],''),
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
psi_jb_K_W|5|/45.0/|1|JEDEC board''',mode='power save mode at light load',f='2 A',r='100/67'),
  'TPS62A02ADRLR':dict(pkg='DRL',pins='GND SW VIN EN FB PG',rows='''current_limit_valley_A|5|/4.2/|1|low side, DRL version|type:valley (low side)
theta_ja_K_W|4|/157.3/|1|JEDEC board
theta_jc_top_K_W|4|/92.2/|1|JEDEC board
theta_jb_K_W|4|/45.6/|1|JEDEC board
psi_jt_K_W|4|/4.0/|1|JEDEC board
psi_jb_K_W|5|/45.0/|1|JEDEC board''',mode='forced PWM (A version)',f='2 A',r='100/67')},
 summary='2.5-5.5 V input, {f} synchronous step-down converter with integrated {r} mohm switches, 2.4 MHz adaptive off time with peak current control, {mode}, 0.6 V reference, internal compensation, power good',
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
on_off_high_V|7|2//|1|pin high: regulator off; limit over temperature; threshold 1.3 V typ
on_off_low_V|7|//0.6|1|pin low: regulator on; limit over temperature; threshold 1.3 V typ'''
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
 summary='up to {m} V input, 3 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 52 kHz fixed frequency, voltage-mode control with internal compensation, {out}, ON/OFF pin',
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
shutdown_uA|7|/50/200|1|ON/OFF 5 V
on_off_high_V|7|2.4//|1|pin high: regulator off; limit over temperature, 2.2 min at 25 C; threshold 1.4 V typ
on_off_low_V|7|//0.8|1|pin low: regulator on; limit over temperature, 1 max at 25 C; threshold 1.2 V typ''',model=LM2576_MODEL,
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
 parts={'TPS62175DQCR':dict(pkg='DQC',pins='PGND VIN EN NC FB AGND PG SLEEP SW VOS EP',rows='')},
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
 model='''model_on_time_min_ns|90.6|one-shot of 638.3 pF charged to 667 mV by 4.7 mA|I_U2_U2_I1 U2_U2_N19572 U2_U2_N19824 DC 4.7m|computed
model_off_time_min_ns|50|one-shot of 480 fF charged to 667 mV by 6.4 uA|I_U2_U30_I1 U2_U30_N11301 U2_U30_N10915 DC 6.4u|computed
model_switch_high_side_mohm|700|high-side switch|ron:_U2_U7_S3=700m
model_switch_low_side_mohm|300|low-side switch|ron:_U2_U7_S4=300m
model_uvlo_rising_V|4.6|1.7 V hysteresis|(V(U2_U5_N06443) + 4.6)
model_en_threshold_V|0.895|EN and SLEEP|IF((V(EN)-V(PGND)) > 0.895,1,0)''',
 clock=dict(typ=1000,cond='nominal: the on time is V_OUT/V_IN x 1 us in PWM; lower in power save mode',src='ds',loc='p. 10 text',method='computed',note='no tolerance in the data sheet; the electrical table has no switching frequency'),
 equations=dict(clock_setting=dict(expr='t_on = V_OUT/V_IN x 1 us, so 1 MHz in PWM; no setting pin',src='ds',loc='p. 10',method='text',check='V_IN 12 V, V_OUT 3.3 V: t_on 275 ns. Model: 630 kohm x 5.77 pF x V_OUT/4 / V_IN = 909 ns x V_OUT/V_IN, 250 ns (computed).'),
  output_setting=dict(expr='V_OUT = 0.8 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 14 setting the output voltage',check=check_top(.8,3.3,100))),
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
  output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground). Fixed versions: FB goes to V_OUT',src='ds',loc='p. 15 programming the output voltage',check=check_top(.5,3.3,180)),
  inductor_min=dict(expr='L_min = V_IN x 0.5 us/A (H, V)',src='ds',loc='p. 16 inductor selection',check=f'V_IN 2.4 V: {2.4*.5:.3g} uH; 2.2 uH in the typical application (computed)')),
 gaps=[('on_time_min_ns','not in the data sheet'),('spice_model','the product page lists no simulation model')],
 ext='''inductor_uH|15|1.5//4.7|1|recommended range; 2.2 uH in the typical application|text
cin_uF|16|/4.7/|1|typical application|text''')
F['tps62148'] = fam(
 family='TPS62147 and TPS62148 (one data sheet)',lib='SLVMCK3',lib_title='TPS62148 PSpice transient model',
 parts={'TPS62148RGXR':dict(pkg='RGX',pins='VIN SW GND AGND FB VOS PG EN SS/TR MODE FSEL',rows='')},
 summary='3-17 V input, 2 A synchronous step-down converter with integrated 100/39 mohm switches, 1.25 or 2.5 MHz on time that follows VOUT/VIN (DCS-Control), PFM/PWM or forced PWM, 0.7 V reference, internal compensation',
 rows='''clock_range_kHz|3|1.25//2.5|1000|the two settings of the FSEL pin
vin_V|4|3//17|1|recommended operating conditions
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
current_limit_negative_A|6|/1.5/|1|magnitude, current sinking into the low side, forced PWM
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
 parts={'TPS560430XDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',rows='reference_V|5|0.985/1.00/1.015|1|TJ -40 to 125 C',f='pulse skipping at light load, 1.0 V reference',m='1.1 MHz'),
  'TPS560430X3FDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',vout=3.3,rows='output_V|5|3.25/3.3/3.35|1|fixed output, TJ -40 to 125 C\ncurrent_limit_negative_A|5|0.3/0.5/0.7|1|magnitude, current sinking into the low side, forced PWM version; printed as negative',f='forced PWM, 3.3 V fixed output',m='1.1 MHz')},
 summary='4-36 V input, 600 mA synchronous step-down converter with integrated 450/240 mohm switches, {m} fixed-frequency peak current mode, {f}, internal compensation and soft start, hiccup',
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
  output_setting=dict(expr='Adjustable version: V_OUT = 1.0 V*(1 + R_FBT/R_FBB) (R_FBT from V_OUT to FB, R_FBB from FB to ground). Fixed 3.3 V version: FB goes to V_OUT',src='ds',loc='p. 11 and p. 17 output voltage setting',check=check_top(1.0,5,22.1,'R_FBT','R_FBB')+'; the sheet finds 88.4 kohm')),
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
  output_setting=dict(expr='TPS63000: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground), feed-forward C = 2.2 us/R1 across R1. Fixed TPS63001/2: FB goes to V_OUT',src='ds',loc='p. 11 programming the output voltage',check=check_top(.5,3.3,200))),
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
current_limit_negative_A|6|/2.3/|1|magnitude, current sinking into the low side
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
  'LMR51430YFDDCR':dict(pkg='DDC',pins='GND SW VIN FB EN CB',rows='clock_kHz|5|0.95/1.1/1.25|1000|CCM, 1.1 MHz version\ncurrent_limit_negative_A|6|/1.6/|1|magnitude, current sinking into the low side, forced PWM version\ninductor_5V_uH|16|/3.3/|1|5 V output at 1.1 MHz|text',f='1.1 MHz',m='forced PWM')},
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
 parts={'TPS563201DDCR':dict(pkg='DDC',pins='GND SW VIN VFB EN VBST',rows='',mode='pulse skipping at light load')},
 summary='4.5-17 V input, 3 A synchronous step-down converter with integrated 95/57 mohm switches, 580 kHz adaptive on time (D-CAP2), {mode}, 0.768 V reference, internal ripple injection and 1 ms soft start, hiccup',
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
 gaps=[('vout_V','fixed output, see output_V; the 1.8 to 5.5 V of the sheet is the range of the family'),('clock_kHz','hysteretic control has no clock; see clock_setting'),('reference_V','fixed output; the internal reference is not in the data sheet (the vendor model uses 1.24 V)'),('on_time_min_ns','not in the data sheet')],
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
  output_setting=dict(expr='TPS63030: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground, below 500 kohm). Fixed TPS63031: FB goes to V_OUT',src='ds',loc='p. 11 programming the output voltage',check=check_top(.5,3.3,180))),
 gaps=[('on_time_min_ns','not in the data sheet')])
LMR544 = {'10':('LMR54410','1','1.25/1.6/1.9','.9/1.1/1.3','1 A'),'06':('LMR54406','0.6','.85/1.1/1.3','.65/0.8/.95','600 mA')}
F['lmr54406'] = fam(
 family='LMR54410 (1 A), LMR54406 (0.6 A), F suffix forced PWM, one data sheet',locked=['SLUM800','SLUM802'],
 parts={f'LMR544{n}{s}DBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',f=('forced PWM' if s else 'pulse skipping at light load')+f', {i} output',
   rows=f'iout_max_A|4|0//{o}|1|recommended operating conditions\ncurrent_limit_A|5|{hs}|1|inductor current|type:peak (high side)\ncurrent_limit_valley_A|5|{ls}|1|inductor current|type:valley (low side)')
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
current_limit_negative_A|5|1.5/2.5/3.5|1|magnitude, current sinking into the low side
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
model_switch_low_side_mohm|300|SW to ground (S3), the same for every output voltage|ron:_u3_S3=300m
model_switch_high_side_mohm|250|rectifier, SW to VOUT (S4)|ron:_u3_S4=250m''',
 equations=dict(clock_setting=dict(expr='No clock: hysteretic current control. The inductor current swings by the ripple set inside (0.35 A at 5 V out, 0.3 A at 3.3 V, 0.25 A at 1.8 V), so f = V_IN*(1 - V_IN/V_OUT)/(L*dI)',src='ds',loc='p. 5 inductor current ripple',check=f'V_IN 3.7 V, V_OUT 5 V, L 2.2 uH, 0.35 A: {3.7*(1-3.7/5)/(2.2e-6*.35)/1e6:.2f} MHz (computed)'),
  output_setting=dict(expr='TPS61099: V_OUT = 1.0 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground). Fixed versions: FB goes to ground, the divider is inside',src='ds',loc='feedback reference voltage, p. 5',check=check_top(1.0,5,100))),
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
  output_setting=dict(expr='TPS61220: V_OUT = 0.5 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground). Fixed versions: FB goes to V_OUT',src='ds',loc='feedback voltage, p. 4',check=check_top(.5,3.3,180))),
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
 parts={'TPS62840DLCR':dict(pkg='DLC',pins='GND VIN MODE EN VSET STOP SW VOS',rows='',f='set to 1.8-3.3 V by one resistor')},
 summary='1.8-6.5 V input, 750 mA synchronous step-down converter with integrated switches and 60 nA operating current, 1.8 MHz PWM, power save mode at light load, output {f}',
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
current_limit_negative_A|8|/533/|0.001|magnitude, current sinking into the low side, PWM mode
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
current_limit_negative_A|5|2/3.4/5.3|1|magnitude, current sinking into the low side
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
   ('3.3',3.3,'vin_V|6|8//40|1|full load; 6.5 V and up for 0.5 A\noutput_V|6|3.201/3.3/3.399|1|-40 to 125 C; 3.251 to 3.35 at 25 C'),
   ('5.0',5.0,'vin_V|6|8//40|1|full load; 6.5 V and up for 0.5 A\noutput_V|6|4.85/5/5.15|1|-40 to 125 C; 4.925 to 5.075 at 25 C'),
   ('12',12.0,'vin_V|6|15//40|1|full load\noutput_V|6|11.64/12/12.36|1|-40 to 125 C; 11.82 to 12.18 at 25 C'))},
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
  output_setting=dict(expr='TPS61030: V_OUT = 0.5 V*(1 + R3/R4), R3 from V_OUT to FB, R4 from FB to ground, 180 kohm (below 500 kohm); fixed TPS61031 (3.3 V) and TPS61032 (5 V): FB to V_OUT',src='ds',loc='eq. 1 of the application section',check=check_top(.5,3.3,180,'R3','R4')+'; the sheet takes 1 Mohm')),
 gaps=[('on_time_min_ns','not in the data sheet'),('reference_V','fixed output version: the divider is inside; the adjustable version has 0.5 V')])


# Second round: shorthand for what most sheets give in the same form.
def theta(page,values,cond='JEDEC board'):
    """Thermal rows from one column of TI's table, in this order; '-' where the sheet has none."""
    keys = ('theta_ja','theta_jc_top','theta_jb','psi_jt','psi_jb','theta_jc_bot')
    return '\n'.join(f'{k}_K_W|{page}|/{v}/|1|{cond}' for k,v in zip(keys,values.split()) if v!='-')


def divider(vref,loc,vout,bottom,top='R1',low='R2',more='',method=None):
    """The feedback divider of an adjustable part, with the resistor for one output voltage as its check."""
    return dict(expr=f'V_OUT = {vref:g} V*(1 + {top}/{low}) ({top} from V_OUT to FB, {low} from FB to ground){more}',src='ds',loc=loc,check=check_top(vref,vout,bottom,top,low),**({'method':method} if method else {}))


def fixed(text,loc):
    return dict(expr=text,src='ds',loc=loc,method='table')


NO_ON = ('on_time_min_ns','not in the data sheet')
NONE_LISTED = 'the product page offers no PSpice model'
DCAP = 'GND SW VIN VFB EN VBST'
F['tps562200'] = fam(
 family='TPS562200/TPS563200 (2 A/3 A, one data sheet)',lib='SLVMA14',lib_title='TPS562200 PSpice transient model',
 parts={'TPS562200DDCR':dict(pkg='DDC',pins=DCAP,rows=theta(6,'89.0 44.5 13.4 2.2 13.2'))},
 summary='4.5-17 V input, 2 A synchronous step-down converter with integrated 122/72 mohm switches, D-CAP2 adaptive on time at 650 kHz, pulse skipping at light load, 0.765 V reference, no external compensation',
 rows='''vin_V|5|4.5//17|1|recommended operating conditions
vin_abs_max_V|5|-0.3//19|1|VIN, EN
sw_abs_max_V|5|-2//19|1|SW, DC; -3.5 to 21 V for 10 ns
vout_V|1|0.76//7|1|adjustable range
iout_max_A|1|//2|1|TPS562200
tj_max_C|5|-40//150|1|absolute maximum junction temperature; the sheet recommends TA -40 to 85 C and gives no recommended TJ
quiescent_uA|7|/230/330|1|not switching, EN 5 V, VFB 0.8 V, TA 25 C
shutdown_uA|7|/3/10|1|EN 0 V, TA 25 C
en_high_V|7|1.6//|1|EN
en_low_V|7|//0.6|1|EN
en_pulldown_kohm|7|225/450/900|1|EN 12 V
reference_V|7|758/765/772|0.001|TA 25 C, VOUT 1.05 V, continuous mode; 772 mV typ in pulse skipping
switch_high_side_mohm|7|/122/|1|TA 25 C, VBST - SW 5.5 V
switch_low_side_mohm|7|/72/|1|TA 25 C
current_limit_A|7|2.5/3.2/4.3|1|DC output current, VOUT 1.05 V, 2.2 uH|type:output current at the valley limit of the low side
tsd_C|7|/155/|1|35 C hysteresis
uvlo_rising_V|7|3.45/3.75/4.05|1|wake up
uvlo_hysteresis_V|7|0.13/0.32/0.55|1|VIN
on_time_ns|7|/150/|1|VIN 12 V, VOUT 1.05 V
off_time_min_ns|7|/260/310|1|TA 25 C, VFB 0.5 V
soft_start_ms|7|0.7/1/1.3|1|internal, TA 25 C
clock_kHz|1|/650/|1|nominal; set by the adaptive on time|text''',
 model='''model_reference_V|0.765|reference|V_U3_V91 U3_N16244001 GND 0.765
model_switch_high_side_mohm|122|high-side switch|ron:_U5_U21_S17=122m
model_switch_low_side_mohm|72|low-side switch|ron:_U5_U21_S18=72m
model_uvlo_rising_V|3.75|0.32 V hysteresis|V_u6_V3 u6_N15420180 0 3.75
model_en_rising_V|1.6|0.6 V falling|V_u6_V1 u6_N16706056 0 1.6
model_ocl_threshold_mV|230.4|magnitude, voltage across the low-side switch in the valley: 3.2 A in 72 mohm; 180 in the other mode of the model|if(V(N16287791)<0.5, -0.2304,-0.18)''',
 equations=dict(clock_setting=fixed('No setting pin: 650 kHz nominal from an on time that follows V_OUT/V_IN','p. 1 features, p. 7 on time'),
  output_setting=divider(.765,'p. 15 eq. 2',1.05,10)),
 gaps=[NO_ON])
F['tps561201'] = fam(
 family='TPS561201/TPS561208 (pulse skipping/continuous mode, one data sheet)',locked=['SLVMC27'],
 parts={'TPS561201DDCR':dict(pkg='DDC',pins=DCAP,mode='pulse skipping at light load',rows=theta(4,'90.8 42.3 16.3 2.6')+'\npsi_jb_K_W|5|/16.3/|1|JEDEC board\nquiescent_uA|5|/380/520|1|not switching, EN 5 V, VFB 0.8 V'),
  'TPS561208DDCR':dict(pkg='DDC',pins=DCAP,mode='forced continuous conduction',rows=theta(4,'90.8 42.3 16.3 2.6')+'\npsi_jb_K_W|5|/16.3/|1|JEDEC board\nquiescent_uA|5|/590/750|1|not switching, EN 5 V, VFB 0.8 V')},
 summary='4.5-17 V input, 1 A synchronous step-down converter with integrated 140/84 mohm switches, D-CAP2 adaptive on time at 580 kHz, {mode}, 0.768 V reference, no external compensation',
 rows='''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN, EN
sw_abs_max_V|4|-2//19|1|SW, DC; -3.5 to 21 V for 10 ns
vout_V|1|0.76//7|1|adjustable range
iout_max_A|1|//1|1|rated output current
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature, absolute maximum
shutdown_uA|5|/1/10|1|EN 0 V
en_high_V|5|1.6//|1|EN
en_low_V|5|//0.8|1|EN
en_pulldown_kohm|5|225/400/900|1|EN 12 V
reference_V|5|749/768/787|0.001|VOUT 1.05 V, continuous mode; 774 mV typ in pulse skipping
switch_high_side_mohm|5|/140/|1|TA 25 C, VBST - SW 5.5 V
switch_low_side_mohm|5|/84/|1|TA 25 C
current_limit_A|5|1.2/1.6/2.0|1|DC output current, VOUT 1.05 V, 2.2 uH|type:output current at the valley limit of the low side
tsd_C|5|/160/|1|25 C hysteresis
off_time_min_ns|5|/220/310|1|VFB 0.5 V
soft_start_ms|5|/1.0/|1|internal
clock_kHz|5|/580/|1|VIN 12 V, VOUT 1.05 V, continuous mode|note:typical only; set by the adaptive on time
uvlo_rising_V|5|/4.0/4.3|1|wake up
uvlo_falling_V|5|3.3/3.6/|1|shut down''',
 equations=dict(clock_setting=fixed('No setting pin: 580 kHz typ from an on time that follows V_OUT/V_IN','p. 5 switching frequency'),
  output_setting=divider(.768,'p. 13 eq. 2',1.05,10)),
 gaps=[NO_ON])
for _name,_mode,_iq,_page,_lib in (('tps565201','pulse skipping at light load','/320/510','p. 13 eq. 2','SLVMC88'),('tps565208','forced continuous conduction','/590/780','p. 13 eq. 1','SLVMC89')):
    F[_name] = fam(
     family='TPS565201/TPS565208 (pulse skipping/continuous mode)',
     parts={_name.upper()+'DDCR':dict(pkg='DDC',pins=DCAP,mode=_mode,rows=theta(4,'95.9 35.6 16.4 1.4 '+('16.5' if _name=='tps565201' else '16.4'))+f'\nquiescent_uA|5|{_iq}|1|not switching, EN 5 V, VFB 1 V')},
     summary='4.5-17 V input, 5 A synchronous step-down converter with integrated 31/16 mohm switches, D-CAP2 adaptive on time at 500 kHz, {mode}, 0.76 V reference, no external compensation',
     rows='''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN, EN
sw_abs_max_V|4|-2//19|1|SW, DC; -3.5 to 21 V for 10 ns
iout_max_A|1|//5|1|rated output current
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature, absolute maximum
shutdown_uA|5|/0.8/5|1|EN 0 V
en_high_V|5|1.6//|1|EN
en_low_V|5|//0.8|1|EN
en_pulldown_kohm|5|120/245/400|1|EN 12 V
reference_V|5|753/760/767|0.001|VFB threshold
switch_high_side_mohm|5|/31/|1|TA 25 C, VBST - SW 5.5 V
switch_low_side_mohm|5|/16/|1|TA 25 C
current_limit_A|5|5.3/6.7/8|1|IOCL|type:valley (low side)
tsd_C|5|/172/|1|38 C hysteresis
off_time_min_ns|5|/236/280|1|VFB 0.61 V
soft_start_ms|5|/1.0/|1|internal
clock_kHz|5|/500/|1|VIN 12 V, VOUT 5 V, continuous mode|note:typical only; set by the adaptive on time
uvlo_rising_V|5|/4.0/4.3|1|wake up
uvlo_falling_V|5|3.3/3.6/|1|shut down''',
     equations=dict(clock_setting=fixed('No setting pin: 500 kHz typ from an on time that follows V_OUT/V_IN','p. 5 switching frequency'),
      output_setting=divider(.76,_page,1.05,10)),
     gaps=[NO_ON],lib=_lib,lib_title=_name.upper()+' PSpice transient model',model='''model_reference_V|0.762|reference after soft start|if(V(U1_SS)>0.762, 0.762, V(U1_SS))
model_switch_high_side_mohm|31|high-side switch|ron:_U5_U21_S17=31m
model_switch_low_side_mohm|16|low-side switch|ron:_U5_U21_S18=16m
model_uvlo_rising_V|4|0.4 V hysteresis|V_u6_V3 u6_N15420180 0 4''')
PACKAGE.update({
 'RGY20':('RGY0020B','VQFN-20 (RGY0020B)',[3.5,4.5,1],[['1',-.75,-2.15,.25,.6],*column(2,-1.65,.5,8,.6,.25),['10',-.75,2.15,.25,.6],['11',.75,2.15,.25,.6],*column(12,1.65,.5,8,.6,.25,up=True),['20',.75,-2.15,.25,.6],['21',0,0,1.7,2.7]],'0.6 0.25 3.3 4.3 0.75 0.5 1.7 2.7'),
 'DNT':('DNT0012B','WSON-12 (DNT0012B)',[4,4,.8],dual(12,3.8,.5,.6,.25,pad=(2.6,3)),'0.6 0.25 3.8 0.5 2.6 3'),
})
_iq = {'TPS564252DRLR':('/100/','pulse skipping at light load'),'TPS564255DRLR':('/370/','out-of-audio mode at light load'),'TPS564257DRLR':('/370/','forced continuous conduction')}
F['tps564257'] = fam(
 family='TPS564252/TPS564255/TPS564257 (light-load modes, one data sheet)',locked=['SLUM857'],
 parts={m:dict(pkg='DRL',pins='VIN SW GND PG EN FB',mode=mode,rows=f'quiescent_uA|5|{iq}|1|no load, not switching, EN 5 V, VFB 0.65 V') for m,(iq,mode) in _iq.items()},
 summary='3-17 V input, 4 A synchronous step-down converter with integrated 55/24.3 mohm switches, D-CAP3 adaptive on time at 600 kHz, {mode}, 0.6 V reference, no external compensation, power good',
 rows='''vin_V|4|3//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN
sw_abs_max_V|4|-2//18|1|SW; -5.5 to 20 V below 20 ns
vout_V|1|0.6//10|1|adjustable range
iout_max_A|4|0//4|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
'''+theta(5,'137.4 58.8 29.8 1.3 29.4')+'''
theta_ja_board_K_W|5|/74/|1|maker's evaluation board, 2 layers of 2 oz, 12 V to 5 V, 4 A
shutdown_uA|5|/2/|1|EN 0 V, no load
uvlo_rising_V|5|2.80/2.92/3.00|1|VIN rising
uvlo_falling_V|5|2.60/2.72/2.80|1|VIN falling
reference_V|5|591/600/609|0.001|TJ -40 to 125 C; 594 to 606 at 25 C
switch_high_side_mohm|5|/55.0/|1|TJ 25 C, VIN 5 V and up; 67.5 at 3 V
switch_low_side_mohm|5|/24.3/|1|TJ 25 C, VIN 5 V and up; 30.2 at 3 V
clock_kHz|5|/600/|1|TJ 25 C, VOUT 3.3 V|note:typical only; set by the adaptive on time
on_time_min_ns|5|/60/|1|TJ 25 C, by design
off_time_min_ns|5|/110/|1|VFB 0.5 V, by design
en_high_V|5|1.15/1.19/1.25|1|EN rising
en_low_V|5|0.90/1.00/1.10|1|EN falling
current_limit_A|6|4.1/5.5/6.7|1|low side|type:valley (low side)
current_limit_negative_A|6|1.7/2.4/2.8|1|magnitude, current sinking into the low side
soft_start_ms|6|/1.6/|1|internal
tsd_C|6|/155/|1|20 C hysteresis''',
 equations=dict(clock_setting=fixed('No setting pin: 600 kHz typ from an on time that follows V_OUT/V_IN','p. 5 switching frequency'),
  output_setting=divider(.6,'p. 16 eq. 3',3.3,10,'R4','R5')))
F['tps564201'] = fam(
 family='TPS564201',locked=['SLVMBK7'],
 parts={'TPS564201DDCR':dict(pkg='DDC',pins=DCAP,rows=theta(4,'86.3 39.4 13.3 1.8 13.3'))},
 summary='4.5-17 V input, 4 A synchronous step-down converter with integrated 50/22 mohm switches, D-CAP2 adaptive on time at 560 kHz, pulse skipping at light load, 0.76 V reference, no external compensation',
 rows='''vin_V|4|4.5//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//19|1|VIN, EN
sw_abs_max_V|4|-2//19|1|SW, DC; -3.5 to 21 V for 10 ns
iout_max_A|1|//4|1|rated output current
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature, absolute maximum
quiescent_uA|5|/400/510|1|not switching, EN 5 V, VFB 1 V
shutdown_uA|5|/0.9/5|1|EN 0 V
en_high_V|5|1.6//|1|EN
en_low_V|5|//0.8|1|EN
en_pulldown_kohm|5|225/425/900|1|EN 12 V
reference_V|5|745/760/775|0.001|VOUT 1.05 V, continuous mode
switch_high_side_mohm|5|/50/|1|TA 25 C, VBST - SW 5.5 V
switch_low_side_mohm|5|/22/|1|TA 25 C
current_limit_A|5|4.2/6/7.7|1|DC output current, VOUT 1.05 V, 1.5 uH|type:output current at the valley limit of the low side
tsd_C|5|/172/|1|38 C hysteresis
off_time_min_ns|5|/220/280|1|VFB 0.68 V
soft_start_ms|5|/1.0/|1|internal
clock_kHz|5|/560/|1|VIN 12 V, VOUT 1.05 V, continuous mode|note:typical only; set by the adaptive on time
uvlo_rising_V|5|/4.0/4.3|1|wake up
uvlo_falling_V|5|3.3/3.6/|1|shut down''',
 equations=dict(clock_setting=fixed('No setting pin: 560 kHz typ from an on time that follows V_OUT/V_IN','p. 5 switching frequency'),
  output_setting=divider(.76,'p. 13 eq. 2',1.05,10)),
 gaps=[NO_ON])
F['tps563300'] = fam(
 family='TPS563300',lock_note=NONE_LISTED,
 parts={'TPS563300DRLR':dict(pkg='DRL8',pins='NC EN VIN GND SW BST NC FB',rows='')},
 summary='3.8-28 V input, 3 A synchronous step-down converter with integrated 76/32 mohm switches, 500 kHz fixed-frequency peak current mode, pulse skipping at light load, 0.8 V reference, internal compensation',
 rows='''vin_V|4|3.8//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//30|1|VIN
sw_abs_max_V|4|-0.3//30|1|SW, DC; -3 to 31 V below 10 ns
vout_V|4|0.8//22|1|recommended operating conditions
iout_max_A|4|0//3|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
'''+theta(5,'112.2 29.1 19.3 1.6 19.2')+'''
theta_ja_board_K_W|5|/60.2/|1|maker's evaluation board, 24 V to 5 V, 3 A
quiescent_uA|5|/20/|1|not switching, EN 5 V, VFB 0.85 V
shutdown_uA|5|/2/|1|EN 0 V
uvlo_rising_V|5|3.4/3.6/3.8|1|VIN rising
uvlo_falling_V|5|3.1/3.3/3.5|1|VIN falling
en_high_V|5|/1.21/1.28|1|EN rising
en_low_V|5|1.1/1.17/|1|EN falling
reference_V|5|784/800/816|0.001|TJ -40 to 150 C; 788 to 812 at 25 C
switch_high_side_mohm|5|/76/|1|TJ 25 C, BST - SW 5 V
switch_low_side_mohm|5|/32/|1|TJ 25 C
current_limit_A|5|4.2/5/5.8|1|high side|type:peak (high side)
current_limit_valley_A|5|2.9/3.8/4.5|1|low side|type:valley (low side)
current_peak_min_A|5|/0.75/|1|smallest peak inductor current, sets pulse skipping
soft_start_ms|5|/2/|1|0 to 100 % of VOUT
tsd_C|6|/165/|1|shutdown temperature
clock_kHz|5|450/500/550|1|center frequency
on_time_min_ns|5|/70/|1|by design''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ, 450 to 550 kHz; no setting pin','p. 5 oscillator frequency'),
  output_setting=divider(.8,'p. 14 eq. 1',3.3,10,'R_FBT','R_FBB')))
F['tps56637'] = fam(
 family='TPS56637',locked=['SLVMD48'],
 parts={'TPS56637RPAR':dict(pkg=None,pkgname='VQFN-HR-10 (RPA0010A)',body=[3,3,1],pins='EN FB AGND PG NC SW BOOT VIN PGND MODE',nolands='irregular lands, drawn on p. 29 (RPA0010A); not transcribed',rows='')},
 summary='4.5-28 V input, 6 A synchronous step-down converter with integrated 26/12 mohm switches, D-CAP3 adaptive on time at 500 kHz, pulse skipping or forced continuous conduction by the MODE pin, 0.6 V reference, no external compensation, power good',
 rows='''vin_V|4|4.5//28|1|recommended operating conditions
vin_abs_max_V|4|-0.3//32|1|VIN
sw_abs_max_V|4|-0.3//32|1|SW
iout_max_A|1|//6|1|rated output current
tj_max_C|4|-40//150|1|absolute maximum junction temperature; the limits of the sheet hold to 150 C
'''+theta(4,'49.1 28.8 16.1 0.8 16.2')+'''
quiescent_uA|5|/140/|1|ULQ mode
shutdown_uA|5|/2/|1|EN 0 V, TJ 25 C
uvlo_rising_V|5|4.0/4.2/4.4|1|wake up
uvlo_falling_V|5|3.6/3.7/3.8|1|shut down
en_high_V|5|/1.18/1.26|1|EN rising
en_low_V|5|1.04/1.12/|1|EN falling
reference_V|5|0.591/0.6/0.609|1|TJ -40 to 150 C, continuous mode; 0.594 to 0.606 at 25 C
switch_high_side_mohm|5|/26/|1|TJ 25 C, BOOT - SW 5 V
switch_low_side_mohm|5|/12/|1|TJ 25 C
current_limit_A|5|6.3/7.5/8.6|1|IOCL|type:valley (low side)
current_limit_negative_A|5|2.3/3/3.7|1|magnitude, reverse current limit in forced continuous conduction
clock_kHz|5|/500/|1|VOUT 5 V, continuous mode|note:typical only; set by the adaptive on time
tsd_C|5|/165/|1|30 C hysteresis
on_time_min_ns|6|/50/|1|by design
off_time_min_ns|6|/200/300|1|VFB 0.5 V
soft_start_ms|6|/2/|1|internal''',
 equations=dict(clock_setting=fixed('No setting pin: 500 kHz typ from an on time that follows V_OUT/V_IN','p. 5 switching frequency'),
  output_setting=divider(.6,'p. 19 eq. 5',5,10,'R6','R7')))
F['tps56c230'] = fam(
 family='TPS56C230',locked=['SLUM698'],
 parts={'TPS56C230RJER':dict(pkg=None,pkgname='VQFN-20 (RJE0020B)',body=[3,3,1],pins='BST VIN VIN VIN VIN SW PGND PGND PGOOD NC SS EN AGND FB MODE NC VCC PGND SW SW',nolands='irregular lands, drawn on p. 25 (RJE0020B); not transcribed',rows='')},
 summary='4.5-18 V input, 12 A synchronous step-down converter with integrated 17/5.9 mohm switches, D-CAP3 adaptive on time at 500 kHz, pulse skipping or forced continuous conduction by the MODE pin, 0.6 V reference, no external compensation, power good',
 rows='''vin_V|4|4.5//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN
sw_abs_max_V|4|-1//20|1|SW
iout_max_A|4|//12|1|recommended operating conditions
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/42.3/|1|JEDEC board
theta_ja_board_K_W|4|/28.2/|1|maker's 4-layer board
theta_jc_top_K_W|4|/26.2/|1|JEDEC board
theta_jb_K_W|4|/13/|1|JEDEC board
psi_jt_K_W|4|/1.3/|1|JEDEC board
psi_jb_K_W|5|/12.4/|1|JEDEC board
theta_jc_bot_K_W|5|/16.1/|1|JEDEC board
quiescent_uA|5|/400/|1|no load, not switching, EN 5 V
shutdown_uA|5|/2/|1|EN 0 V, no load
vcc_V|5|4.85/5/5.15|1|VIN above 5 V
reference_V|5|591/600/609|0.001|TJ -40 to 125 C; 594 to 606 at 25 C
current_limit_negative_A|5|/4/|1|magnitude, negative over current threshold
clock_kHz|5|/500/|1|TJ 25 C|note:typical only; set by the adaptive on time
on_time_min_ns|5|/60/|1|TJ 25 C
off_time_min_ns|5|//180|1|TJ 25 C, VFB 0.5 V
switch_high_side_mohm|5|/17/|1|TJ 25 C
switch_low_side_mohm|5|/5.9/|1|TJ 25 C
soft_start_ms|5|/1.2/|1|SS open
soft_start_current_uA|5|/5/|1|out of SS
current_limit_A|5|13/15/17.5|1|TJ -40 to 125 C; 14 to 16 at 25 C|type:valley (low side)
en_high_V|5|1.2/1.3/1.4|1|EN
en_low_V|5|0.9/1.1/1.2|1|EN
uvlo_rising_V|6|/4.2/4.4|1|wake up
uvlo_falling_V|6|3.6/3.7/|1|shut down
tsd_C|6|/150/|1|20 C hysteresis''',
 equations=dict(clock_setting=fixed('No setting pin: 500 kHz typ from an on time that follows V_OUT/V_IN','p. 5 switching frequency'),
  output_setting=divider(.6,'p. 16 eq. 4',1.2,10,'R_UPPER','R_LOWER')))
F['lm5160'] = fam(
 family='LM5160/LM5160A (A: external bias of VCC allowed; one data sheet)',lib='SNVM965',lib_title='LM5160 unencrypted PSpice transient model',locked=['SNVM692'],
 model='''model_reference_V|2|the soft-start voltage, up to 2 V|E_U5_ABM165 VREF 0 VALUE { IF(V(SS) < 2, V(SS), 2)
model_uvlo_threshold_V|1.24|EN/UVLO rising|V_U4_V84 U4_N16731170 0 1.24
model_uvlo_hyst_uA|20|into the divider above the threshold|VALUE { IF(V(EN_UVLO) > 1.24, 20u, 0 )
model_switch_high_side_mohm|300|high-side switch|ron:_U1_S5=0.3
model_switch_low_side_mohm|150|low-side switch|ron:_U1_S9=0.15''',
 parts={f'LM5160{a}DNTR':dict(pkg='DNT',pins='AGND PGND VIN EN/UVLO RON SS FPWM FB VCC BST SW SW EP',rows=r) for a,r in (('',''),('A','vcc_external_V|5|9//13|1|bias from outside, recommended operating conditions'))},
 summary='4.5-65 V input, 2 A synchronous step-down (buck or fly-buck) converter with integrated 0.29/0.13 ohm switches, adaptive constant on time with the frequency set by a resistor, diode emulation or forced continuous conduction by the FPWM pin, 2 V reference, {out}',
 rows='''vin_V|5|4.5//65|1|recommended operating conditions
vin_abs_max_V|5|-0.3//70|1|VIN, EN/UVLO, RON
sw_abs_max_V|5|-1.5//70|1|SW; -3 V for 20 ns
iout_max_A|5|//2|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|junction temperature
'''+theta(6,'33.4 24.7 11.1 0.2 11.3 1.9')+'''
shutdown_uA|6|/50/90.7|1|VIN 24 V, EN/UVLO 0 V
quiescent_uA|6|/2.3/2.84|1000|VIN 24 V, VFB 3 V, not switching
vcc_V|6|6.47/7.5/8.52|1|VIN 24 V, 20 mA
vcc_uvlo_V|6|/3.98/4.1|1|VCC rising, 185 mV hysteresis
switch_high_side_mohm|6|/0.29/|1000|BST - SW 7 V, 1 A
switch_low_side_mohm|6|/0.13/|1000|1 A
current_limit_A|6|2.125/2.5/2.875|1|high side|type:peak (high side), then an off time that depends on FB and VIN
current_limit_valley_A|6|1.9/2.5/3|1|low side, sourcing|type:valley (low side)
current_limit_off_time_us|6|2.18/3.5/5.12|1|FB 1 V, VIN 24 V; 29 typ at FB 0 V, VIN 65 V
current_limit_negative_A|6|/5.4/|1|magnitude, sinking current limit of the low side
reference_V|6|1.977/2/2.017|1|VIN 24 V
ea_gm_uS|7|/105/|1|error correction amplifier
soft_start_current_uA|7|7.63/10.2/12.5|1|out of SS
uvlo_threshold_V|7|1.213/1.24/1.277|1|EN/UVLO rising
uvlo_hyst_uA|7|15/20/25|1|EN/UVLO 1.4 V
tsd_C|7|/175/|1|20 C hysteresis
off_time_min_ns|7|/170/|1|FB 0 V
on_time_ns|7|312/428/520|1|VIN 24 V, RON 100 kohm
on_time_min_ns|13|150//|1|recommended smallest programmed on time, at the highest input|text
clock_range_kHz|1|//1|1000|adjustable up to this|text''',
 equations=dict(clock_setting=dict(expr='f_SW = V_OUT/(1e-10*R_ON), t_ON = 1e-10*R_ON/V_IN (Hz, V, ohm, s); keep t_ON above 150 ns at the highest input',src='ds',loc='eq. 3, 4 and 12',check='V_OUT 5 V, 300 kHz: R_ON = 5/(300e3*1e-10) = 167 kohm (computed), as in the sheet'),
  output_setting=divider(2,'p. 18 eq. 9',5,2,'R_FB2','R_FB1')),
 gaps=[('clock_kHz','set by the resistor at RON; see clock_setting')])
F['lm5145'] = fam(
 family='LM5145',lib='SNVMB65',lib_title='LM5145 PSpice transient model',
 model='''model_reference_V|0.8|reference|V_U1_V1 U1_N01140 AGND 0.8
model_ea_gain_V_V|10000|error amplifier; 276 ohm and 1 uF behind it make a pole at 577 Hz|E_U1_E5 U1_N16811554 AGND VREF U1_FB_EA 10000
model_uvlo_threshold_V|1.2|EN/UVLO|V_U3_V1 U3_TEST AGND 1.2
model_gate_high_pullup_ohm|1.42|HO to BST|ron:_U4_S6=1.42
model_gate_high_pulldown_ohm|0.85|HO to SW|ron:_U4_S12=0.85
model_gate_low_pullup_ohm|1.42|LO to VCC|ron:_U4_S13=1.42
model_gate_low_pulldown_ohm|0.85|LO to PGND|ron:_U4_S14=0.85''',
 parts={'LM5145RGYR':dict(pkg='RGY20',pins='EN/UVLO RT SS/TRK COMP FB AGND SYNCOUT SYNCIN NC PGOOD ILIM PGND LO VCC EP NC BST HO SW VIN EP',rows='')},
 summary='6-75 V input synchronous step-down controller for two external N-channel MOSFETs, voltage mode with input feedforward, 100 kHz to 1 MHz set by a resistor, 0.8 V reference, external compensation, valley current limit on the low-side switch or a shunt',
 rows='''vin_V|7|6//75|1|recommended operating conditions
vin_abs_max_V|6|-0.3//105|1|VIN
sw_abs_max_V|6|-1//105|1|SW
tj_max_C|7|-40//125|1|recommended operating conditions
tj_abs_max_C|6|//150|1|junction temperature
'''+theta(7,'36.8 28 11.8 0.4 11.7 2.1')+'''
quiescent_uA|8|/1.8/2.1|1000|EN/UVLO 1.5 V, SS 0 V, not switching
shutdown_uA|8|/13.5/16|1|EN/UVLO 0 V
vcc_V|8|7.3/7.5/7.7|1|VIN 9 to 75 V, up to 20 mA
vcc_uvlo_V|8|4.8/4.93/5.2|1|VCC rising, 0.26 V hysteresis
uvlo_threshold_V|8|1.164/1.2/1.236|1|EN/UVLO rising
uvlo_hyst_uA|8|9/10/11|1|EN/UVLO 1.5 V
reference_V|8|792/800/808|0.001|FB connected to COMP
ea_gain_dB|8|/94/|1|DC gain
ea_gbw_MHz|8|/6.5/|1|unity gain bandwidth
soft_start_current_uA|8|8.5/10/12|1|out of SS/TRK
clock_kHz|9|380/400/420|1|RT 25 kohm; 100 typ at 100 kohm, 780 typ at 12.5 kohm
clock_range_kHz|20|100//1000|1|set by the resistor at RT|text
on_time_min_ns|9|/40/60|1|HO, BST - SW 7 V
off_time_min_ns|9|/140/200|1|HO, BST - SW 7 V
dead_time_ns|10|/14/|1|each edge
gate_high_pullup_ohm|10|/1.5/|1|HO to BST, 100 mA
gate_high_pulldown_ohm|10|/0.9/|1|HO to SW, 100 mA
gate_low_pullup_ohm|10|/1.5/|1|LO to VCC, 100 mA
gate_low_pulldown_ohm|10|/0.9/|1|LO to PGND, 100 mA
gate_source_A|10|/2.3/|1|HO, LO
gate_sink_A|10|/3.5/|1|HO, LO
tsd_C|10|/175/|1|20 C hysteresis''',
 equations=dict(clock_setting=dict(expr='R_RT (kohm) = 10^4/F_SW (kHz)',src='ds',loc='p. 20 eq. 3',check='400 kHz: R_RT = 25 kohm (computed); the table of the sheet has 24.9 kohm'),
  output_setting=divider(.8,'p. 19',5,10,'R_FB1','R_FB2')),
 gaps=[('current_limit_A','set by the resistor at ILIM and the low-side switch or shunt outside')])
F['lm61460'] = fam(
 family='LM61460',locked=['SNVMBW2'],
 parts={'LM61460AANRJRR':dict(pkg=None,pkgname='VQFN-HR-14 (RJR0014A)',body=[4,3.5,1],pins='BIAS VCC AGND FB PGOOD RT EN/SYNC VIN1 PGND1 SW PGND2 VIN2 RBOOT CBOOT',nolands='irregular lands, drawn on p. 56 (RJR0014A); not transcribed',rows='')},
 summary='3-36 V input (3.95 V to start), 6 A synchronous step-down converter with integrated 41/21 mohm switches, 200 kHz to 2.2 MHz peak current mode set by a resistor, pulse skipping at light load, 1 V reference, internal compensation, power good',
 rows='''vin_V|4|3//36|1|after start-up; 3.95 V needed to start
vin_abs_max_V|4|-0.3//42|1|VIN1, VIN2
iout_max_A|4|0//6|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
theta_ja_K_W|5|/58.7/|1|JESD 51-7
theta_ja_board_K_W|5|/25/|1|maker's evaluation board
theta_jc_top_K_W|5|/26.1/|1|JEDEC board
theta_jb_K_W|5|/19.2/|1|JEDEC board
psi_jt_K_W|5|/1.4/|1|JEDEC board
psi_jb_K_W|5|/19/|1|JEDEC board
quiescent_uA|5|/9/18|1|into VIN, not switching, VFB + 5 %, BIAS 5 V
shutdown_uA|5|/0.6/6|1|EN 0 V, TJ 25 C
en_high_V|5|/1.263/|1|EN rising, +/-5 %; hysteresis 28 % typ
reference_V|19|/1/|1|FB, +/-1 % (p. 6)|text
clock_kHz|6|0.36/0.4/0.44|1000|RT 33.2 kohm
clock_range_kHz|4|200//2200|1|set by the resistor at RT or a clock
switch_high_side_mohm|6|/41/82|1|high side
switch_low_side_mohm|6|/21/45|1|low side
current_limit_A|6|8.9/10.3/11.5|1|duty cycle near 0; falls with duty cycle|type:peak (high side)
current_limit_valley_A|6|6.1/7.1/8.1|1|low side|type:valley (low side)
on_time_min_ns|7|/55/70|1|VIN 20 V, 2 A
off_time_min_ns|7|/65/85|1|VIN 4 V, 1 A
soft_start_ms|7|3.5/5/7|1|first pulse to 90 % of the reference
tsd_C|7|158/168/180|1|10 C hysteresis''',
 equations=dict(clock_setting=dict(expr='R_RT (kohm) = (1/f_SW (kHz) - 3.3e-5)*1.346e4',src='ds',loc='p. 15 eq. 2',check='400 kHz: (0.0025 - 0.000033)*13460 = 33.2 kohm (computed), as in the table'),
  output_setting=divider(1,'p. 19 and p. 30 eq. 3',3.3,43.2,'R_FBT','R_FBB')))
def nonsync28(p,r,e,iout,th,iq,gcs,skip,lim,f,on,sw='-0.6//30'):
    """Rows of the TPS5423x, TPS54332 and TPS54531 sheets: pages of the absolute, recommended and electrical tables, then what differs."""
    return f'''vin_V|{r}|3.5//28|1|recommended operating conditions
vin_abs_max_V|{p}|-0.3//30|1|VIN
sw_abs_max_V|{p}|{sw}|1|PH
iout_max_A|1|//{iout}|1|rated output current
tj_max_C|{r}|-40//150|1|recommended operating conditions
{th}
uvlo_rising_V|{e}|//3.5|1|VIN rising and falling
shutdown_uA|{e}|/1/4|1|EN 0 V, VIN 12 V, -40 to 85 C
quiescent_uA|{e}|{iq}|1|not switching, VSENSE 0.85 V
en_high_V|{e}|/1.25/1.35|1|EN, rising and falling
en_pullup_uA|{e}|/1/|1|out of EN, 50 mV below the threshold; 4 at 50 mV above
reference_V|{e}|0.772/0.8/0.828|1|VSENSE
switch_high_side_mohm|{e}|/80/150|1|BOOT - PH 6 V, VIN 12 V; 115 typ, 200 max at 3 V, VIN 3.5 V
ea_gm_uS|{e}|/92/|1|COMP 1 V
ea_gain_V_V|{e}|/800/|1|DC gain, by design
comp_to_current_gain_A_V|{e}|/{gcs}/|1|COMP to switch current, VIN 12 V
skip_current_mA|{e}|/{skip}/|1|switch current below which pulses are skipped
current_limit_A|{e}|{lim}|1|VIN 12 V|type:peak (high side)
tsd_C|{e}|/165/|1|junction temperature rising
soft_start_current_uA|{e}|/2/|1|out of SS, 0.4 V
clock_kHz|{e}|{f}|1|VIN 12 V
on_time_min_ns|{e}|{on}|1|VIN 12 V, 25 C
duty_max_pct|{e}|90/93/|1|BOOT - PH 6 V'''


def nonsync28_model(limit,skip,ron,pulse,period):
    return f'''model_reference_V|0.8|reference|0,if(V(VIN)<0.8,V(VIN),0.8))
model_switch_high_side_mohm|80|high-side switch|ron:{ron}=80m
model_current_limit_A|{limit[0]}|peak|{limit[1]}
model_ea_ro_Mohm|8.696|COMP to ground; with 5.4 pF in parallel|GND COMP 8.696Meg
model_ea_current_uA|7|limit of the error amplifier output, each way|,0.000007),-1*max(
model_skip_current_mA|{skip}|pulse-skipping threshold|<0.{skip},0,5))
model_clock_kHz|{sig(1e3/period,5)}|VSENSE above 0.6 V|{pulse}|computed'''


for _n,_i,_s,_r,_zip,_m in (
    ('TPS54231',2,'570 kHz',dict(p=5,r=5,e=6,iout=2,th=theta(5,'116.3 53.7 57.1 12.9 56.5'),iq='/75/110',gcs=9,skip=100,lim='2.3/3.5/5.3',f='400/570/740',on='/105/130'),'SLUM255',
     nonsync28_model((3.5,'V(OC) >3.5,5,0'),100,'_U4_S3','PULSE 0 5 0 20n 20n 1.63u 1.75u',1.75)),
    ('TPS54232',2,'1 MHz',dict(p=5,r=6,e=7,iout=2,th=theta(6,'116.3 53.7 57.1 12.9 56.5'),iq='/85/120',gcs=10,skip=100,lim='2.3/4.9/',f='800/1000/1200',on='/110/135'),None,None),
    ('TPS54332',3.5,'1 MHz',dict(p=4,r=4,e=6,iout=3.5,th=theta(5,'48.7 52.4 25.3 8.4 25.2 2.3'),iq='/82/120',gcs=12,skip=160,lim='4.2/6.5/',f='800/1000/1200',on='/110/135'),'SLVMAS5',
     nonsync28_model((6.5,'I(V_U48_V7) >6.5,1,0'),160,'_U42_S3','PULSE 0 1 0 20n 20n 0.93u 1u',1).replace('model_skip_current_mA|160|pulse-skipping threshold|<0.160,0,5))\n','')),
    ('TPS54531',5,'570 kHz',dict(p=4,r=4,e=5,iout=5,th=theta(5,'55 63.2 31.5 14.9 31.4 8.3'),iq='/110/190',gcs=20,skip=160,lim='6.3/10.5/',f='456/570/684',on='/105/130'),'SLVM872',
     nonsync28_model((8.5,'V(OC) >8.5,5,0'),160,'_U42_S3','PULSE 0 5 0 20n 20n 1.63u 1.75u',1.75))):
    _pins = 'BOOT VIN EN SS VSENSE COMP GND PH'
    F[_n.lower()] = fam(
     family=_n,**(dict(lib=_zip,lib_title=_n+' PSpice transient model',model=_m) if _zip else dict(lock_note=NONE_LISTED)),
     parts={_n+'DR':dict(pkg='D8',pins=_pins,rows='')} if _i==2 else {_n+'DDAR':dict(pins=_pins+' PAD',rows='',**(dict(pkg='DDA8') if _i==5 else dict(pkg='DDA8G')))},
     summary=f'3.5-28 V input, {_i:g} A non-synchronous (external Schottky) step-down converter with an integrated 80 mohm high-side switch, {_s} fixed-frequency peak current mode, pulse skipping at light load, 0.8 V reference, external compensation',
     rows=nonsync28(**_r),
     equations=dict(clock_setting=fixed(f'Fixed internal oscillator, {_s} typ; no setting pin',f'p. {_r["e"]} switching frequency'),
      output_setting=divider(.8,{'TPS54332':'p. 15 eq. 4 and 5','TPS54531':'p. 14 eq. 4 and 5'}.get(_n,'p. 15 eq. 4 and 5'),3.3,3.24,'R5','R6')))
PACKAGE['YFF6'] = ('YFF0006','DSBGA-6 (YFF0006)',[1.23,.88,.625],[[r+c,x,y,.23,.23] for r,y in (('A',-.4),('B',0),('C',.4)) for c,x in (('1',-.2),('2',.2))],'0.23 0.4')
PACKAGE['DBZ'] = ('DBZ0003A','SOT-23-3 (DBZ0003A)',[2.9,1.3,1.12],[['1',-1.05,-.95,1.3,.6],['2',-1.05,.95,1.3,.6],['3',1.05,0,1.3,.6]],'1.3 0.6 0.95 2.1')
PACKAGE['YBG6'] = ('YBG0006','DSBGA-6 (YBG0006)',[1.47,.97,.5],PACKAGE['YFF6'][3],'0.23 0.4')
PACKAGE['DGR8'] = ('DGR0008A','HVSSOP-8 with pad (DGR0008A)',[3,3,1.1],dual(8,4.4,.65,1.45,.3,pad=(2.2,3.1)),'1.45 0.3 4.4 0.65 2.2 3.1')
PACKAGE['DSC'] = ('DSC0010J','WSON-10 (DSC0010J)',[3,3,.8],dual(10,2.8,.5,.6,.24,pad=(1.65,2.4)),'0.6 0.24 2.8 0.5 1.65 2.4')
PACKAGE['DRR12'] = ('DRR0012D','WSON-12 (DRR0012D)',[3,3,.8],dual(12,2.87,.5,.53,.25,pad=(1.7,2.5)),'0.53 0.25 2.87 0.5 1.7 2.5')
F['lmr38010'] = fam(
 family='LMR38010 (S: spread spectrum, F: forced continuous conduction; one data sheet)',lock_note=NONE_LISTED,
 parts={'LMR38010SDDAR':dict(pkg='DDA8',pins='GND EN VIN RT/SYNC FB PG BOOT SW EP',mode='pulse skipping at light load, spread spectrum',rows='quiescent_uA|5|/40/|1|not switching, EN 3.3 V\ncurrent_peak_min_A|5|/0.25/|1|smallest peak inductor current, sets pulse skipping'),
  'LMR38010FDDAR':dict(pkg='DDA8',pins='GND EN VIN RT/SYNC FB PG BOOT SW EP',mode='forced continuous conduction',rows='current_limit_negative_A|5|/0.5/|1|magnitude, current sinking into the low side'),
  'LMR38010FSDDAR':dict(pkg='DDA8',pins='GND EN VIN RT/SYNC FB PG BOOT SW EP',mode='forced continuous conduction, spread spectrum',rows='current_limit_negative_A|5|/0.5/|1|magnitude, current sinking into the low side')},
 summary='4.2-80 V input, 1 A synchronous step-down converter with integrated 303/133 mohm switches, 200 kHz to 2.2 MHz peak current mode set by a resistor, {mode}, 1 V reference, internal compensation, power good',
 rows='''vin_V|4|4.2//80|1|recommended operating conditions; runs down to 3.8 V once started
vin_abs_max_V|4|-0.3//85|1|VIN
sw_abs_max_V|4|-0.3//85|1|SW
vout_V|4|1//75|1|recommended operating conditions
iout_max_A|4|0//1|1|recommended operating conditions
tj_max_C|4|-40//150|1|recommended operating conditions
'''+theta(5,'42.9 54 13.6 4.3 13.8 4.3')+'''
theta_ja_board_K_W|5|/29/|1|maker's evaluation board
shutdown_uA|5|/3/10|1|EN 0 V
en_high_V|5|1.1/1.25/1.4|1|EN rising
en_low_V|5|0.95/1.10/1.22|1|EN falling
reference_V|5|0.985/1/1.015|1|forced continuous conduction; 0.99 to 1.01 at 25 C
current_limit_A|5|1.3/1.6/1.9|1|high side|type:peak (high side)
current_limit_valley_A|5|0.9/1.2/1.5|1|low side|type:valley (low side)
switch_high_side_mohm|5|/303/|1|high side
switch_low_side_mohm|5|/133/|1|low side
on_time_min_ns|5|/80/131|1|VIN 24 V, 1 A
off_time_min_ns|5|/190/300|1|minimum off time
clock_kHz|5|430/525/650|1|RT 49.9 kohm
clock_range_kHz|4|200//2200|1|set by the resistor at RT/SYNC
soft_start_ms|6|/4/|1|internal
tsd_C|6|/163/|1|recovery at 150 C''',
 equations=dict(clock_setting=dict(expr='R_T (kohm) = 30970*f_SW^-1.027 (kHz)',src='ds',loc='p. 11 eq. 2',check=f'400 kHz: R_T = {30970*400**-1.027:.4g} kohm (computed)'),
  output_setting=divider(1,'p. 10 eq. 1',5,24.9,'R_FBT','R_FBB')),
 gaps=[('quiescent_uA','the sheet gives it for the pulse-skipping version only')])
F['tps62913'] = fam(
 family='TPS62912/TPS62913 (2 A/3 A, one data sheet)',locked=['SLVMDF8','SLVMDI9'],
 parts={m:dict(pkg=None,pkgname='VQFN-HR-10 (RPU0010A)',body=[2,2,1],pins='EN/SYNC SW VO PGND PG VIN PSNS NR/SS FB S-CONF',nolands='irregular lands, drawn on p. 39 (RPU0010A); not transcribed',m=a,rows=f'iout_max_A|4|0//{a}|1|recommended operating conditions\ncurrent_limit_A|6|{i}|1|{m[:8]}|type:peak (high side)\ncurrent_limit_valley_A|6|/{v}/|1|{m[:8]}|type:valley (low side)')
        for m,a,i,v in (('TPS62912RPUR',2,'2.9/3.5/4.0','3.4'),('TPS62913RPUR',3,'3.7/4.3/5.1','4.2'))},
 summary='3-17 V input, {m} A low-noise synchronous step-down converter with integrated 57/20 mohm switches, 1 or 2.2 MHz fixed-frequency peak current mode chosen by a resistor, always continuous conduction, compensation inside for a second-stage ferrite bead filter, 0.8 V reference, power good',
 rows='''vin_V|4|3.0//17|1|recommended operating conditions
vin_abs_max_V|4|-0.3//18|1|VIN, EN/SYNC, PG, S-CONF
vout_V|4|0.8//5.5|1|recommended operating conditions
inductor_uH|4|/2.2/4.7|1|2.2 or 4.7 uH, effective value -30 to +20 %
cout_uF|4|40/47/80|1|effective, before the ferrite bead
tj_max_C|4|-40//150|1|recommended operating conditions
'''+theta(5,'87.7 61.9 22.2 1.9 22.2')+'''
theta_ja_board_K_W|5|/56.6/|1|maker's evaluation board
quiescent_uA|5|/5/|1000|no load, switching at 1 MHz|note:the part always switches, so this includes gate drive
shutdown_uA|5|/0.3/70|1|EN 0 V, TJ -40 to 125 C
uvlo_rising_V|5|2.85/2.92/3.0|1|TJ -40 to 125 C, 200 mV hysteresis
tsd_C|5|/170/|1|20 C hysteresis
en_high_V|5|0.97/1.01/1.04|1|EN/SYNC
en_low_V|5|0.87/0.9/0.93|1|EN/SYNC
soft_start_current_uA|5|67.5/75/82.5|1|out of NR/SS
on_time_min_ns|6|/35/70|1|VIN 5 V and up, 1 A
off_time_min_ns|6|/50/60|1|VIN 5 V and up, 1 A
reference_V|6|0.792/0.8/0.812|1|TJ -40 to 150 C; 0.808 max to 125 C
clock_kHz|6|1.98/2.2/2.42|1000|2.2 MHz setting; 0.9/1/1.18 MHz at the 1 MHz setting
clock_range_kHz|21|1//2.2|1000|the two settings of the S-CONF pin|text
switch_high_side_mohm|6|/57/95|1|VIN 5 V and up
switch_low_side_mohm|6|/20/39|1|VIN 5 V and up''',
 equations=dict(clock_setting=dict(expr='Resistor at S-CONF: VIN, 4.87, 6.04, 7.5, 18.2, 27.4 or 34 kohm among others give 2.2 MHz; GND, 9.31, 11.5, 14.3 or 22.1 kohm among others give 1 MHz; the same resistor sets spread spectrum, discharge and synchronization',src='ds',loc='p. 18 table 7-1',method='table'),
  output_setting=divider(.8,'p. 27 eq. 8',1.2,4.99)))
F['tps63900'] = fam(
 family='TPS63900',locked=['SLVMDC0'],
 parts={'TPS63900DSKR':dict(pkg='DSK',pins='EN SEL CFG1 CFG2 CFG3 VOUT LX2 GND LX1 VIN PAD',rows='')},
 summary='1.8-5.5 V input, 0.4 A synchronous buck-boost converter with four integrated switches of 155/110/110/155 mohm, 75 nA quiescent current, bursts of single inductor pulses, output 1.8-5 V and average input current limit chosen by resistors',
 rows='''vin_V|4|1.8//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//5.9|1|every pin
vout_V|4|1.8//5.0|1|recommended operating conditions
iout_max_A|4|//0.4|1|VIN 2 V and up, VOUT 3.6 V
inductor_uH|4|/2.2/|1|recommended operating conditions
cout_uF|4|10//|1|VIN 2.5 to 5 V, VOUT 3.3 V, 0.4 A
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
'''+theta(4,'64.6 62.3 31.1 1.6')+'''
psi_jb_K_W|5|/31.0/|1|JEDEC board
theta_jc_bot_K_W|5|/10.0/|1|JEDEC board
quiescent_uA|5|/0.075/1|1|EN 3 V, no load, not switching, no input current limit
shutdown_uA|5|/60/|0.001|EN 0 V
uvlo_rising_V|5|1.73/1.75/1.77|1|VIN rising, 100 mV hysteresis
en_high_V|5|//1.2|1|EN, SEL; printed under MAX
en_low_V|5|0.4//|1|EN, SEL; printed under MIN
switch_buck_high_mohm|5|/155/|1|Q1, VIN 3 V, VOUT 5 V, 1 A
switch_buck_low_mohm|5|/110/|1|Q2, VIN 3 V, VOUT 3 V, 1 A
switch_boost_low_mohm|5|/110/|1|Q3, VIN 3 V, VOUT 3 V
switch_boost_high_mohm|5|/155/|1|Q4, VIN 5 V, VOUT 3 V
current_limit_A|5|1.33/1.45/1.6|1|Q1, no input current limit set, VIN 1.8 V, VOUT 3.6 V|type:peak
tsd_C|6|140/150/160|1|20 C hysteresis
en_delay_ms|6|//1.5|1|EN to the start of the output ramp''',
 equations=dict(clock_setting=dict(expr='No fixed frequency: bursts whose rate follows the load, see figures 8-3 to 8-5 of the sheet',src='ds',loc='p. 21',method='text',check='at the largest load of a setting the pulses follow each other; no number is given'),
  output_setting=dict(expr='No divider: R_CFG1 and R_CFG2 choose 1.8 to 5 V in 0.1 V steps with SEL high, R_CFG3 the voltage with SEL low',src='ds',loc='p. 14 table 7-2',method='table',check='R_CFG1 36.5 kohm and R_CFG2 0 ohm: 3.3 V without input current limit')),
 gaps=[('clock_kHz','no fixed frequency; the burst rate follows the load'),('reference_V','the divider is inside'),('on_time_min_ns','not in the data sheet')])
F['tps62743'] = fam(
 family='TPS62743/TPS627431 (0.3/0.4 A, different voltage sets, one data sheet)',
 parts={'TPS62743YFPR':dict(pkg='YFP8',balls='A1=SW A2=VIN B1=EN B2=GND C1=VSEL1 C2=VOS D1=VSEL2 D2=VSEL3',m='300 mA',f='1.2/1.5/1.8/2.1/2.5/2.8/3.0/3.3 V',
   rows='iout_max_A|4|//300|0.001|VIN at least 0.7 V above VOUT\nvout_V|6|1.2//3.3|1|8 steps chosen by VSEL1 to VSEL3\ncurrent_limit_A|5|480/600/720|0.001|VIN 3 to 5.5 V; 600 mA typ on the low side too|type:peak (high side)'),
  'TPS627431YFPR':dict(pkg='YFP8',balls='A1=SW A2=VIN B1=EN B2=GND C1=VSEL1 C2=VOS D1=VSEL2 D2=VSEL3',m='400 mA',f='1.3/1.4/1.6/1.7/1.9/2.0/2.9/3.1 V',
   rows='iout_max_A|4|//400|0.001|VIN at least 0.7 V above VOUT and 3 V\nvout_V|3|1.3//3.1|1|8 steps chosen by VSEL1 to VSEL3\ncurrent_limit_A|5|590/650/800|0.001|VIN 3 to 5.5 V; 650 mA typ on the low side too|type:peak (high side)',dropmodel=['model_current_limit_A'],note='Model values are from the vendor model of the TPS62743; its current limit belongs to that part and is left out here.')},
 lib='SLVMAU9',lib_title='TPS62743 PSpice transient model',
 model='''model_current_limit_A|0.6|0.15 A until the soft start has ended|IF (V(CL_SET) > 0.5, 0.6 , 0.15)
model_uvlo_rising_V|2.075|VIN rising|V_U4_V1 U4_N171212 0 2.075''',
 summary='2.15-5.5 V input, {m} synchronous step-down converter with integrated 450/220 mohm switches, 360 nA quiescent current, DCS-Control at 1.2 MHz with power save mode, output {f} chosen by three pins',
 rows='''vin_V|4|2.15//5.5|1|recommended operating conditions; down to 2 V once started
vin_abs_max_V|4|-0.3//6|1|VIN
tj_max_C|4|-40//125|1|recommended operating conditions
'''+theta(5,'103 1.0 20 0.3 20')+'''
quiescent_uA|5|/360/1800|0.001|no load, VOUT 1.8 V, not switching; 460 nA switching
shutdown_uA|5|/70/1000|0.001|EN 0 V
uvlo_rising_V|5|/2.075/2.15|1|VIN rising
uvlo_falling_V|5|/1.925/2|1|VIN falling
en_high_V|5|//1.1|1|threshold, VIN 2.2 to 5.5 V
en_low_V|5|0.4//|1|threshold, VIN 2.2 to 5.5 V
switch_high_side_mohm|5|/0.45/1.12|1000|50 mA
switch_low_side_mohm|5|/0.22/0.65|1000|50 mA
on_time_min_ns|6|/225/|1|VOUT 2 V, no load
off_time_min_ns|6|/50/|1|VIN 2.3 V
soft_start_us|6|/700/1200|1|VIN 2.2 to 5.5 V
clock_kHz|8|/1.2/|1000|PWM mode; varies with input voltage and load|text ; note:typical only''',
 equations=dict(clock_setting=dict(expr='No setting pin: 1.2 MHz typ in PWM mode, proportional to the load in power save mode',src='ds',loc='p. 8',method='text'),
  output_setting=dict(expr='No divider: VSEL3, VSEL2 and VSEL1 as a binary number choose one of eight voltages',src='ds',loc='p. 3 output voltage setting',method='table',check='VSEL3 low, VSEL2 high, VSEL1 low: 1.8 V (TPS62743), 1.6 V (TPS627431)')),
 gaps=[('reference_V','the divider is inside; the output voltage is chosen by VSEL1 to VSEL3')])
F['tlv61070a'] = fam(
 family='TLV61070A',locked=['SLVMDX9'],
 parts={'TLV61070ADBVR':dict(pkg='DBV6',pins='SW GND EN FB VOUT VIN',rows=theta(4,'139.1 34.8 42.5 1.4 40.7')),
  'TLV61070ADDCR':dict(pkg='DDC',pins='SW GND EN FB VOUT VIN',rows='')},
 summary='0.5-5.5 V input (1.3 V to start) synchronous step-up converter to 2.2-5.5 V with integrated 69/89 mohm switches, 2.45 A valley current limit, 1 MHz adaptive off time, pulse skipping at light load, 0.5 V reference, internal compensation',
 rows='''vin_V|4|0.5//5.5|1|recommended operating conditions; 1.3 V to start
vin_abs_max_V|4|-0.3//7|1|VIN, EN, FB, SW, VOUT
sw_abs_max_V|4|-0.3//7|1|SW; -0.7 to 8 V for 10 ns
vout_V|4|2.2//5.5|1|recommended operating conditions
inductor_uH|4|0.7/1.0/6.1|1|effective
cout_uF|4|4/10/1000|1|effective
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|junction temperature
uvlo_rising_V|5|/1.0/1.3|1|VIN rising
uvlo_falling_V|5|/0.4/0.5|1|VIN falling
quiescent_uA|5|/20/30|1|into VOUT, no load, not switching, TJ up to 85 C
quiescent_vin_uA|5|/0.9/3.0|1|into VIN, no load, not switching, TJ up to 85 C
shutdown_uA|5|/0.1/0.2|1|VIN 3.6 V, TJ 25 C
reference_V|5|485/500/515|0.001|PWM mode; 505 mV typ in PFM mode
soft_start_us|5|/750/|1|EN to regulation, VIN 2.5 V, VOUT 5 V
switch_high_side_mohm|5|/89/|1|rectifier, VOUT 5 V
switch_low_side_mohm|5|/69/|1|VOUT 5 V
clock_kHz|5|/1.0/|1000|VIN 3.6 V, VOUT 5 V; 0.55 MHz at VIN 1 V|note:typical only
on_time_min_ns|5|40/96/130|1|minimum on time
off_time_min_ns|5|/80/120|1|minimum off time
current_limit_A|5|1.80/2.45/|1|VIN 3.6 V, VOUT 5 V, TJ -40 to 125 C; 2 A min at 25 C|type:valley (rectifier)
en_high_V|5|//1.2|1|EN
en_low_V|5|0.35/0.42/0.45|1|EN
tsd_C|5|/150/|1|20 C hysteresis''',
 equations=dict(clock_setting=dict(expr='No setting pin: 1 MHz above V_IN 1.5 V, falling to 0.55 MHz at 1 V and below',src='ds',loc='p. 8',method='text'),
  output_setting=divider(.5,'p. 12 eq. 4',5,100)),
 gaps=[('theta_ja_K_W','the thermal table covers the DBV package only')])

YFFROWS = '''theta_ja_K_W|4|/134.4/|1|YFF, JEDEC board
theta_jc_top_K_W|4|/0.9/|1|YFF, JEDEC board
theta_jb_K_W|4|/36.1/|1|YFF, JEDEC board'''
for v,out,acc,pfm in ((None,None,None,None),('2',2.5,'2.45/2.5/2.55','2.58'),('3',3.0,'2.94/3.0/3.06','3.1'),('4',3.3,'3.23/3.30/3.37','3.4'),
                      ('5',3.6,'3.53/3.6/3.67','3.71'),('6',4.5,'4.4/4.5/4.6','4.63'),('7',5,'4.90/5.00/5.10','5.15')):
    part = dict(pkg='YFF6',balls='A1=VIN A2=GND B1=SW B2=VOUT C1=EN C2=FB',droprows=['theta_ja_K_W','theta_jc_top_K_W','theta_jb_K_W','theta_jc_bot_K_W'])
    if v:
        part |= dict(vout=out,rows=YFFROWS+f'\noutput_V|5|{acc}|1|PWM; {pfm} V typ in PFM',note='FB goes to ground on the fixed version.')
        if v in '236':
            part['note'] += ' No model of this version is offered; the model values are from the vendor model of the adjustable TPS61099.'
        else:
            part['lib'] = '99'+v
    else:
        part['rows'] = YFFROWS+'\nvout_V|4|1.8//5.5|1|adjustable version\nreference_V|5|0.98/1.00/1.02|1|PWM; 1.03 V typ in PFM'
    if v=='7':
        part |= dict(dropmodel=['model_error_amp_gm_uS'],model='model_error_amp_gm_uS|7.5|clamped to -0.055 and 5 uA|G_u2_ABM2I1 0 u2_N17390522 VALUE { LIMIT((V(u2_REF)-V(u2_DUMMY1))*7.5u,-55n,5u) }')
    F['tps61099']['parts'][f'TPS61099{v or ""}YFFR'] = part
F['tps61099']['libs'] |= {'994':('SLVMBX3','TPS610994 PSpice transient model'),'997':('SLVMBW2','TPS610997 PSpice transient model')}
F['tps61322']['libs'] |= {'223':('SLVMCO4','TPS613223A PSpice transient model'),'226':('SLVMCM7','TPS613226A PSpice transient model'),'322':('SLVMCF0','TPS61322 PSpice transient model')}
F['tps61322']['parts'] |= {'TPS613223ADBVR':dict(pkg='DBV5',pins='SW GND NC VOUT NC',vout=2,lib='223',f='2 V',r='400/1680',rows='''output_V|5|1.94/2.0/2.06|1|VIN below VOUT, TJ -40 to 125 C
switch_low_side_mohm|5|/400/|1|main switch
switch_high_side_mohm|5|/1680/|1|rectifier
current_limit_A|5|0.42/0.75/1.2|1|TJ -40 to 125 C|type:peak''',model=T61322.format(ilim='0.63',hys='0.2',hysm='200m',ls='400',hs='1680')),
 'TPS613226ADBVR':dict(pkg='DBV5',pins='SW GND NC VOUT NC',vout=3.6,lib='226',f='3.6 V',r='190/950',rows='''output_V|5|3.49/3.6/3.71|1|VIN below VOUT, TJ -40 to 125 C
switch_low_side_mohm|5|/190/|1|main switch
switch_high_side_mohm|5|/950/|1|rectifier
current_limit_A|5|0.75/1.20/1.60|1|TJ -40 to 125 C|type:peak''',model=T61322.format(ilim='0.9',hys='0.2',hysm='200m',ls='190',hs='950')),
 'TPS61322DBZR':dict(pkg='DBZ',pins='GND SW VOUT',vout=2.2,lib='322',f='2.2 V',r='300/1300',droprows=['theta_ja_K_W','theta_jc_top_K_W','theta_jb_K_W'],rows='''output_V|5|2.134/2.2/2.266|1|VIN below VOUT, TJ -40 to 125 C
theta_ja_K_W|4|/322.2/|1|JEDEC board, DBZ
theta_jc_top_K_W|4|/107.0/|1|JEDEC board, DBZ
theta_jb_K_W|4|/65.8/|1|JEDEC board, DBZ
switch_low_side_mohm|5|/300/|1|main switch
switch_high_side_mohm|5|/1300/|1|rectifier
current_limit_A|5|0.50/0.75/1.20|1|TJ -40 to 125 C|type:peak''',model='''model_current_limit_A|0.75|0.85 of this until the output is up|ilimit=0.75
model_switch_low_side_mohm|300|main switch|ron:_u3_S3=300m
model_switch_high_side_mohm|1300|rectifier|ron:_u3_S4=1.3''')}
F['tlv62569']['libs'] = {'p':('SLVMC19','TLV62569P PSpice transient model')}
F['tlv62568']['libs'] = {'p':('SLVMC68','TLV62568P PSpice transient model')}
PMODEL = '''model_uvlo_rising_V|2.45|0.1 V hysteresis|{uv}
model_en_rising_V|0.9|0.1 V hysteresis|({en}) * -0.1) + 0.9'''
for f,th,ss,lim,m in (('tlv62569',('/106.2/ /52.9/ /31.2/ /11.3/ /31.6/','/146.3/ /51.0/ /27.0/ /2.2/ /27.6/'),4,('3//','2.5//'),PMODEL.format(uv='(V(UVLO_OUT) * -100m + 2.45)',en='V(EN_LOGIC')),
                    ('tlv62568',('/121.6/ /69.1/ /45.5/ /22.3/ /46.0/','/149.8/ /45.7/ /31.1/ /1.3/ /31.7/'),5,None,PMODEL.format(uv='((V(UVLO_OUT) * -100m) + 2.45)',en='V(U30_EN_LOGIC_IN')+'''
model_comp_rc_kohm|200|in series with model_comp_cc_pF from COMP to ground|R_U4_Rc1 0 U4_N167721961 200k
model_comp_cc_pF|40|in series with model_comp_rc_kohm|C_U4_Cc1 COMP U4_N167721961 40p
model_comp_cp_pF|0.5|COMP to ground|C_U4_Cc2 COMP 0 500f''')):
    for i,(k,pins) in enumerate((('DDC','EN GND SW VIN PG FB'),('DRL','FB GND VIN SW EN PG'))):
        rows = [f'{q}_K_W|4|{x}|1|{k}, JEDEC board' for q,x in zip(('theta_ja','theta_jc_top','theta_jb','psi_jt','psi_jb'),th[i].split())]
        rows += [f'soft_start_ms|{ss}|/900/|0.001|P{k} version',f'pg_threshold_rising_pct|{ss}|/95/|1|FB rising, of nominal',f'pg_threshold_falling_pct|{ss}|/90/|1|FB falling, of nominal']
        rows += [f'current_limit_A|5|{lim[i]}|1|high side, VIN 5 V, TJ 25 C|type:peak (high side) ; note:minimum only'] if lim else []
        F[f]['parts'][f'{f.upper()}P{k}R'] = dict(pkg=k,pins=pins,lib='p',rows='\n'.join(rows),dropmodel=[r.split('|')[0] for r in m.split('\n')],model=m)
F['tps62823']['parts']['TPS62822DLCR'] = dict(pkg='DLC',pins='EN FB AGND NC PGND SW VIN PG',f='2 A',r='35/25',rows='''iout_max_A|4|//2|1|TPS62822
switch_high_side_mohm|5|/35/|1|TPS62822
current_limit_A|5|2.7/3.3/3.7|1|TPS62822|type:peak (high side)''',dropmodel=['model_switch_high_side_mohm','model_current_limit_A'],note='Model values are from the vendor model of the TPS62823; its high-side resistance and current limit belong to the 3 A part and are left out here.')

_soic = 'SW BOOT VCC FB EN/SYNC AGND VIN PGND EP'
_wson = 'SW SW BOOT VCC FB {} AGND EN/SYNC VIN VIN NC PGND EP'
def simple236(p,hs,ls,dda,clock):
    """The rows of one LMR236xx: p = pages of the absolute limits, table 1, table 2 and timing; clock = its clock rows."""
    a,b,c,t = p
    if dda:
        return theta(b,'42.0 45.8 23.4 5.9 23.4 3.6')+f'''
switch_high_side_mohm|{c}|/185/|1|12 V input, 1 A
switch_low_side_mohm|{c}|/105/|1|12 V input, 1 A
current_limit_A|{c}|{hs}|1|HSOIC|type:peak (high side)
current_limit_low_side_A|{c}|{ls}|1|HSOIC|type:valley (low side)
soft_start_ms|{t}|/2/|1|HSOIC, internal
hiccup_ms|{t}|/5/|1|HSOIC, wait before a retry
'''+clock
    return theta(b,'41.5 39.1 16.3 0.3 16.5 3.4')+f'''
switch_high_side_mohm|{c}|/160/|1|12 V input, 1 A
switch_low_side_mohm|{c}|/95/|1|12 V input, 1 A
current_limit_A|{c}|{hs}|1|WSON|type:peak (high side)
current_limit_low_side_A|{c}|2.9/3.6/4.2|1|WSON|type:valley (low side)
on_time_min_ns|{t}|/60/90|1|WSON
soft_start_ms|{t}|/6/|1|WSON, internal
hiccup_ms|{t}|/10/|1|WSON, wait before a retry
'''+clock
def simple236_model(dda):
    ron,uv,en,lim = (('185m','105m'),(3.699,.4,'699','0.4'),'1.499',5) if dda else (('160m','95m'),(3.599,.3,'599','0.3'),'1.5499',5.5)
    return f'''model_reference_V|1.01|reference|V_U2_V1 U2_N16645822 0 1.01
model_current_limit_A|{lim}|peak command, less the slope compensation|{{ LIMIT ( (( V(COMP)-0.25)*6.7) - V(ISLOPE), {lim},
model_current_sense_gain_A_V|6.7|COMP to peak switch current, zero at COMP 0.25 V|{{ LIMIT ( (( V(COMP)-0.25)*6.7) - V(ISLOPE), {lim},
model_ea_gm_uS|20|output limited to +/-3 uA; 7 uS until the reference is up|(V(VREF) - V(U1_N16743905))*20u,
model_uvlo_rising_V|{uv[0]}|{uv[1]} V hysteresis|V_U7_V4 U7_N16734846 0 3.{uv[2]}
model_en_rising_V|{en}|enable threshold|V_U7_V7 U7_N16735086 0 {en}
model_switch_high_side_mohm|{ron[0][:-1]}|high-side switch|ron:_U4_S1={ron[0]}
model_switch_low_side_mohm|{ron[1][:-1]}|low-side switch|ron:_U4_S2={ron[1]}'''
def simple236_rows(p,i):
    a,b,c,t = p
    return f'''vin_V|{a}|4//36|1|recommended operating conditions
vin_abs_max_V|{a}|-0.3//42|1|VIN to PGND
vout_V|{a}|1//28|1|recommended operating conditions
iout_max_A|{a}|0//{i}|1|recommended operating conditions
tj_max_C|{a}|-40//125|1|operating junction temperature
tj_abs_max_C|{a}|-40//150|1|junction temperature
uvlo_rising_V|{b}|3.3/3.7/3.9|1|VIN rising
uvlo_falling_V|{b}|2.9/3.3/3.5|1|VIN falling
shutdown_uA|{b}|/2/4|1|EN 0 V, VIN 12 V
quiescent_uA|{b}|/75/|1|not switching, VIN 12 V, FB 1.1 V, PFM mode
en_rising_V|{b}|1.4/1.55/1.7|1|0.4 V hysteresis
reference_V|{b}|0.98/1/1.02|1|VIN 4 to 36 V, TJ -40 to 125 C
fb_leakage_nA|{b}|/10/|1|VFB 1 V
vcc_V|{c}|/4.1/|1|internal LDO
tsd_C|{c}|162/170/178|1|15 C hysteresis
off_time_min_ns|{t}|/100/|1|specified by design'''
_neg = '\ncurrent_limit_negative_A|{}|1.3/2/2.7|1|magnitude, current sinking into the low side, forced PWM version; printed as negative'
_pg = '\npg_threshold_low_pct|{0}|92/94/96.5|1|FB falling, of the reference\npg_threshold_high_pct|{0}|104/107/110|1|FB rising, of the reference'
_c30,_c25 = ('clock_kHz|9|340/400/460|1|{}\nclock_range_kHz|9|200//2200|1|'+'{}').format,'clock_kHz|8|1785/2100/2415|1|fixed clock\nclock_range_kHz|8|200//2200|1|clock at EN/SYNC'
_p30,_p25 = (6,7,8,9),(5,6,7,8)
_h30,_h25 = ('3.8/5/6.2','2.9/3.6/4.6'),('3.6/4.8/6.2','2.8/3.5/4.6')
_fix,_rt = _c30('fixed clock','clock at EN/SYNC'),_c30('RT open','resistor at RT, or a clock at EN/SYNC')
_pfm,_fpwm = 'pulse skipping at light load','forced PWM at light load'
F['lmr23630'] = fam(
 family='LMR23630 (A: fixed 400 kHz, F: forced PWM, P: power good; one data sheet)',lib='SNVMAT8',lib_title='LMR23630A PSpice transient model',
 libs={'A':('SNVMAT8','LMR23630A PSpice transient model'),'AF':('SNVMAU1','LMR23630AF PSpice transient model'),'':('SNVMBC1','LMR23630 PSpice transient model'),'F':('SNVMBC4','LMR23630F PSpice transient model'),'AP':('SNVMBC6','LMR23630AP PSpice transient model')},
 locked=['SNVMAT9','SNVMAU0'],
 parts={'LMR23630ADDAR':dict(pkg='DDA8',pins=_soic,lib='A',mode=_pfm,f='400 kHz fixed',r='185/105',rows=simple236(_p30,*_h30,True,_fix),model=simple236_model(True)),
  'LMR23630AFDDAR':dict(pkg='DDA8',pins=_soic,lib='AF',mode=_fpwm,f='400 kHz fixed',r='185/105',rows=simple236(_p30,*_h30,True,_fix)+_neg.format(8),model=simple236_model(True)),
  'LMR23630DRRR':dict(pkg='DRR12',pins=_wson.format('RT'),lib='',mode=_pfm,f='200 kHz to 2.2 MHz',r='160/95',rows=simple236(_p30,'4/5.5/6.6',None,False,_rt),model=simple236_model(False)),
  'LMR23630FDRRR':dict(pkg='DRR12',pins=_wson.format('RT'),lib='F',mode=_fpwm,f='200 kHz to 2.2 MHz',r='160/95',rows=simple236(_p30,'4/5.5/6.6',None,False,_rt)+_neg.format(8),model=simple236_model(False)),
  'LMR23630APDRRR':dict(pkg='DRR12',pins=_wson.format('PGOOD'),lib='AP',mode=_pfm+', power good',f='400 kHz fixed',r='160/95',rows=simple236(_p30,'4/5.5/6.6',None,False,_fix)+_pg.format(8),model=simple236_model(False))},
 summary='4-36 V input, 3 A synchronous step-down converter with integrated {r} mohm switches, {f} clock with synchronisation, peak current mode, {mode}, 1 V reference, internal compensation and soft start',
 rows=simple236_rows(_p30,3),
 equations=dict(clock_setting=dict(expr='RT versions: R_T(kohm) = 40200/f_SW(kHz) - 0.6; RT open, and the A versions: 400 kHz',src='ds',loc='p. 13 eq. 1',check=f'400 kHz: R_T = {40200/400-.6:.1f} kohm; 198 kohm gives {40200/198.6:.0f} kHz against 200 kHz typ in the table (computed). The model has 402 uA/(100 R_T + 0.6) of the same form.'),
  output_setting=divider(1,'p. 13 adjustable output voltage; p. 22',5,22.1,'RFBT','RFBB')),
 gaps=[('on_time_min_ns','given for the WSON package only')],
 ext='''inductor_uH|23|/8.2/|1|design example, 12 V to 5 V, 3 A, 400 kHz|text''')
F['lmr23625'] = fam(
 family='LMR23625 (F: forced PWM, P: power good; one data sheet)',lib='SNVMAU3',lib_title='LMR23625C PSpice transient model',
 libs={'C':('SNVMAU3','LMR23625C PSpice transient model'),'CF':('SNVMAU8','LMR23625CF PSpice transient model'),'CFP':('SNVMBE2','LMR23625CFP PSpice transient model')},
 locked=['SNVMAU2','SNVMAU9'],
 parts={'LMR23625CDDAR':dict(pkg='DDA8',pins=_soic,lib='C',mode=_pfm,r='185/105',rows=simple236(_p25,*_h25,True,_c25),model=simple236_model(True)),
  'LMR23625CFDDAR':dict(pkg='DDA8',pins=_soic,lib='CF',mode=_fpwm,r='185/105',rows=simple236(_p25,*_h25,True,_c25)+_neg.format(7),model=simple236_model(True)),
  'LMR23625CFPDRRR':dict(pkg='DRR12',pins=_wson.format('PGOOD'),lib='CFP',mode=_fpwm+', power good',r='160/95',rows=simple236(_p25,'4.0/5.5/6.6',None,False,_c25)+_neg.format(7)+_pg.format(7),model=simple236_model(False))},
 summary='4-36 V input, 2.5 A synchronous step-down converter with integrated {r} mohm switches, 2.1 MHz fixed clock with synchronisation, peak current mode, {mode}, 1 V reference, internal compensation and soft start',
 rows=simple236_rows(_p25,2.5),
 equations=dict(clock_setting=fixed('No setting pin: 2.1 MHz typ, or a clock of 200 kHz to 2.2 MHz at EN/SYNC','p. 8 switching characteristics'),
  output_setting=divider(1,'p. 12 adjustable output voltage',5,22.1,'RFBT','RFBB')),
 gaps=[('on_time_min_ns','given for the WSON package only')])
F['lmr36015'] = fam(
 family='LMR36015 (A: 400 kHz, B: 1 MHz, FB: 1 MHz forced PWM; one data sheet; the A version has its own, longer record)',lib='SNVMBR2',lib_title='LMR36015B PSpice transient model',
 libs={'B':('SNVMBR2','LMR36015B PSpice transient model'),'FB':('SNVMBQ5','LMR36015FB PSpice transient model')},
 parts={'LMR36015BRNXR':dict(pkg='RNX',pins=RNXPINS,lib='B',mode='pulse skipping at light load',rows='quiescent_uA|6|18/26/36|1|not switching, EN 3.3 V'),
  'LMR36015FBRNXR':dict(pkg='RNX',pins=RNXPINS,lib='FB',mode='forced PWM at light load',rows='current_limit_negative_A|6|0.9/1.4/1.8|1|magnitude, current sinking into the low side, forced PWM version; printed as negative')},
 summary='4.2-60 V input, 1.5 A synchronous step-down converter with integrated 225/150 mohm switches, 1 MHz fixed clock, peak current mode, {mode}, 1 V reference, internal compensation and soft start, power good',
 rows='''vin_V|5|4.2//60|1|recommended operating conditions
vin_abs_max_V|5|-0.3//66|1|VIN to PGND
sw_abs_max_V|5|-0.3//66.3|1|SW to PGND
iout_max_A|5|0//1.5|1|recommended operating conditions
tj_max_C|6|-40//150|1|range over which the limits hold
tj_abs_max_C|5|-40//150|1|junction temperature
'''+theta(6,'72.5 35.9 23.3 0.8 23.5 -')+'''
shutdown_uA|6|/5/|1|EN 0 V
en_rising_V|6|1.157/1.231/1.3|1|110 mV hysteresis
vcc_V|6|4.75/5/5.25|1|VIN 6 to 60 V
uvlo_rising_V|6|3.6/3.8/4.0|1|VCC rising
uvlo_falling_V|6|3.1/3.3/3.5|1|VCC falling
reference_V|6|0.985/1/1.015|1|FB
current_limit_A|6|2/2.4/2.8|1|high side|type:peak (high side)
current_limit_low_side_A|6|1.55/1.8/2.07|1|low side|type:valley (low side)
pg_threshold_high_pct|7|105/107/110|1|FB rising, of the reference
pg_threshold_low_pct|7|90/93/95|1|FB falling, of the reference
clock_kHz|7|0.85/1/1.15|1000|1 MHz version
switch_high_side_mohm|7|/225/435|1|0.5 A
switch_low_side_mohm|7|/150/280|1|0.5 A
on_time_min_ns|7|/55/83|1|
off_time_min_ns|7|/53/73|1|
on_time_max_us|7|/7/12|1|
soft_start_ms|7|3/4.5/6|1|internal
tsd_C|8|/170/|1|recovers at 158 C''',
 equations=dict(clock_setting=fixed('No setting pin: 1 MHz (B, FB), 400 kHz (A)','p. 7 oscillator'),
  output_setting=divider(1,'p. 21 eq. 3',5,24.9,'RFBT','RFBB')),
 model='''model_reference_V|1|voltage reference|vref=1
model_clock_kHz|1000|oscillator|freq=1000k
model_switch_high_side_mohm|225||rdshs=225m
model_switch_low_side_mohm|150||rdsls=150m
model_current_limit_A|2.4|high side, peak|imaxpk=2.4
model_current_peak_min_A|0.48|smallest peak current; the sheet says 0.45|iminpk=0.48''',
 gaps=[('quiescent_uA','the sheet gives it for the pulse-skipping versions only, 26 uA')])

# Further versions of the families above.
_hv = dict(vin='vin_V|4|//60|1|recommended operating conditions; the minimum follows the output',vabs='vin_abs_max_V|4|//63|1|supply voltage')
_out = {'3.3':(3.3,'5|3.168/3.3/3.45|1|VIN 6 to 60 V, load 0.5 to 3 A, TJ 25 C; 3.135 to 3.482 V over temperature'),
 '5.0':(5,'5|4.8/5/5.225|1|VIN 8 to 60 V, load 0.5 to 3 A, TJ 25 C; 4.75 to 5.275 V over temperature|note:the table of the HV version prints 4.75 where the maximum belongs and 5.225 in the row below; read as shifted by one cell'),
 '12':(12,'5|11.52/12/12.54|1|VIN 15 to 60 V, load 0.5 to 3 A, TJ 25 C; 11.4 to 12.66 V over temperature')}
_ref = 'reference_V|6|1.193/1.23/1.273|1|adjustable HV version, VIN 8 to 60 V, load 0.5 to 3 A, TJ 25 C; 1.18 to 1.286 V over temperature'
_kc = {**TO220,'body':[10.67,16.51,4.83],'nolands':'through-hole package: pads 1.45 x 2 mm with 1.2 mm holes at 1.7 mm pitch (p. 42 KC0005A)'}
_kcr = theta(4,'32.4 41.2 17.6 - - 0.4','TO-220')
_note15 = 'The table of the HV version prints 14.25 where the maximum at 25 C belongs and 15.68 in the row below; read as shifted by one cell.'
for _v in ('3.3','5.0','12','ADJ'):
    _hvrows = '\n'.join([_hv['vin'],_hv['vabs'],_ref]+([] if _v=='ADJ' else ['output_V|'+_out[_v][1]]))
    _x = {} if _v=='ADJ' else {'vout':_out[_v][0]}
    F['lm2576']['parts'][f'LM2576HVS-{_v}/NOPB'] = dict(pkg='KTT',pins=TO263,rows=_hvrows,**_x)
    if _v!='3.3':
        F['lm2576']['parts'][f'LM2576HVT-{_v}/NOPB'] = dict(pins=TO263,rows=_hvrows+'\n'+_kcr,**_kc,**_x)
F['lm2576']['parts']['LM2576HVT-15/NOPB'] = dict(pins=TO263,vout=15,rows='\n'.join([_hv['vin'],_hv['vabs'],_ref,'output_V|6|14.4/15/15.68|1|VIN 18 to 60 V, load 0.5 to 3 A, TJ 25 C; 14.25 to 15.83 V over temperature',_kcr]),note=_note15,**_kc)
F['lm2576']['parts']['LM2576T-15/NOPB'] = dict(pins=TO263,vout=15,rows='output_V|6|14.4/15/15.6|1|VIN 18 to 40 V, load 0.5 to 3 A, TJ 25 C; 14.25 to 15.75 V over temperature\n'+_kcr,**_kc)
for _k,_p in F['lm2576']['parts'].items():
    _p['m'] = '60' if 'HV' in _k else '40'
_ir = lambda v:'vin_V|5|2.7//4.5|1|recommended for outputs from 1.1 to below 1.5 V (note 3)' if v<1.5 else 'vin_V|5|2.7//5.5|1|recommended operating conditions'+('' if v<1.8 else '; above VOUT plus the dropout')
for _v in ('1.2','1.25','1.375','1.5','1.6','1.8','1.875','2.5','2.8'):
    F['lm3671']['parts'][f'LM3671MF-{_v}/NOPB'] = dict(pkg='DBV5',pins='VIN GND EN FB SW',vout=float(_v),rows=_ir(float(_v))+f'\noutput_V|25|/{_v}/|1|nominal, from the part number; +/-4 % in PWM over -40 to 125 C (p. 6)|text')
_yzr = theta(5,'181.0 0.9 110.3 7.4 110.3')+'\ntheta_ja_K_W|5|/181.0/|1|4-layer board'
for _v,_p in (('1.2',26),('1.5',27),('1.8',27),('2.5',27),('2.8',27),('3.3',27),('ADJ',27)):
    F['lm3671']['parts'][f'LM3671TL-{_v}/NOPB'] = dict(pkg='YZR5',balls='A1=VIN A3=GND B2=SW C1=EN C3=FB',note='The drawing gives the lands as 0.250 to 0.275 mm round; the middle is recorded.',
        rows='\n'.join(filter(None,[_yzr,'' if _v=='ADJ' else _ir(float(_v))+f'\noutput_V|{_p}|/{_v}/|1|nominal, from the part number; +/-2.5 % in PWM over -40 to 125 C (p. 6)|text'])),**({} if _v=='ADJ' else {'vout':float(_v)}))
F['lm2675']['parts'] |= {k.replace('LM2675M-','LM2675N-'):{**p,'pkg':None,'pkgname':'PDIP-8 (P0008E)','nolands':'through-hole package','rows':p['rows']+'\ntheta_ja_K_W|5|/95/|1|PDIP-8 with about 1 in2 of copper'} for k,p in list(F['lm2675']['parts'].items())}
_nhn = 'CB NC NC NC NC NC NC FB ON/OFF NC GND GND NC VIN VSW VSW EP'
F['lm2675']['parts'] |= {f'LM2675LD-{o}/NOPB':{**F['lm2675']['parts'][f'LM2675M-{o}/NOPB'],'pkg':'NHN','pins':_nhn,'droprows':['theta_ja_K_W']} for o in ('5.0','ADJ')}
F['lm2675']['gaps'] = F['lm2675']['gaps']+[('theta_ja_K_W','the sheet gives none for the WSON package: it depends on the board, see note 3 and AN-1187')]
F['lmr51430']['parts']['LMR51430XFDDCR'] = dict(pkg='DDC',pins='GND SW VIN FB EN CB',rows='clock_kHz|5|450/500/560|1|CCM, 500 kHz version\ncurrent_limit_negative_A|6|/1.6/|1|magnitude, current sinking into the low side, forced PWM version\ninductor_5V_uH|16|/6.8/|1|5 V output at 500 kHz|text',f='500 kHz',m='forced PWM')
F['tlv62565']['parts']['TLV62566DBVR'] = dict(pkg='DBV5',pins='PG GND SW VIN FB',rows='',droprows=['en_high_V','en_low_V','shutdown_uA'],note='No enable pin: the part runs whenever VIN is above the undervoltage threshold; pin 1 is the open-drain power good.')
_y = 'reference_V|5|0.985/1.00/1.015|1|TJ -40 to 125 C'
_n = '\ncurrent_limit_negative_A|5|0.3/0.5/0.7|1|magnitude, current sinking into the low side, forced PWM version; printed as negative'
_c = '\nclock_kHz|6|1.785/2.1/2.415|1000|Y version'
F['tps560430']['parts'] |= {'TPS560430XFDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',m='1.1 MHz',f='forced PWM, 1.0 V reference',rows=_y+_n),
 'TPS560430YDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',m='2.1 MHz',f='pulse skipping at light load, 1.0 V reference',rows=_y+_c),
 'TPS560430YFDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',m='2.1 MHz',f='forced PWM, 1.0 V reference',rows=_y+_c+_n)}
F['tps563201']['parts']['TPS563208DDCR'] = dict(pkg='DDC',pins='GND SW VIN VFB EN VBST',mode='forced continuous conduction',rows='quiescent_uA|6|/350/500|1|TPS563208, EN 5 V, VFB 0.9 V, not switching',note='The vendor model is of the TPS563201, the pulse-skipping version of the same data sheet.')
F['tps566231']['parts']['TPS566238RQFR'] = dict(pkg='RQF',pins='VCC FB EN PGND VIN VIN BST SW SS',mode='forced PWM at light load',rows='quiescent_uA|5|275/375/475|1|EN 5 V, not switching, no load\nsoft_start_current_uA|6|5/6.5/8.5|1|out of SS')
F['tps61030']['parts']['TPS61032RSAR'] = {**F['tps61030']['parts']['TPS61031RSAR'],'vout':5.0}
_fb = dict(pins=F['tps61200']['parts']['TPS61200DRCR']['pins'],note='FB goes to VOUT on the fixed versions.',droprows=['reference_V','vout_V'])
F['tps61200']['gaps'] = F['tps61200']['gaps']+[('reference_V','fixed output version: the divider is inside; the adjustable version has 0.5 V')]
F['tps61200']['parts'] |= {'TPS61201DRCR':dict(_fb,pkg='DRC',vout=3.3,rows='output_V|6|3.27/3.3/3.33|1|VIN below VOUT, PS high'),
 'TPS61202DRCR':dict(_fb,pkg='DRC',vout=5,rows='output_V|6|4.95/5.0/5.05|1|VIN below VOUT, PS high'),
 'TPS61202DSCR':dict(_fb,pkg='DSC',vout=5,rows='output_V|6|4.95/5.0/5.05|1|VIN below VOUT, PS high\n'+theta(5,'40.4 37.8 15.4 - - 2.8','DSC, JEDEC board'))}
F['tps62148']['parts']['TPS62147RGXR'] = dict(F['tps62148']['parts']['TPS62148RGXR'],note='The TPS62147 has hiccup overcurrent protection and no output discharge, the TPS62148 the reverse (p. 3). The vendor model is of the TPS62148.')
F['tps62175']['parts']['TPS62177DQCR'] = dict(F['tps62175']['parts']['TPS62175DQCR'],vout=3.3,droprows=['vout_V','reference_V','fb_leakage_nA'],equations=dict(output_setting=dict(expr='Fixed 3.3 V: the divider is inside and VOS senses the output; FB is best connected to AGND',src='ds',loc='p. 3 device table and pin functions',method='text',check='no resistor')),rows='output_V|6|/3.3/|1|fixed; +/-2 % in PWM, -2 to +2.9 % in power save mode with 22 uF',note='The vendor model is of the adjustable TPS62175.')
F['tps62175']['gaps'] = F['tps62175'].get('gaps',[])+[('on_time_min_ns','not in the data sheet; the vendor model has 90.6 ns, see model_on_time_min_ns'),('reference_V','fixed output version: the divider is inside; the adjustable version has 0.8 V')]
F['tps63001']['parts']['TPS63002DRCR'] = dict(F['tps63001']['parts']['TPS63000DRCR'],vout=5,rows='',note='Model values are from the vendor model of the TPS63001 (3.3 V version), which shares the control circuit; its divider is left out here.')
_dgr = theta(6,'54.4 58.1 25.9 - - 11.7','DGR, JEDEC board')+"""
switch_high_side_mohm|8|/460/630|1|DGR, VIN 3.6 V, 200 mA; 370 typ, 495 max at 5 V
switch_low_side_mohm|8|/200/270|1|DGR, VIN 3.6 V, 200 mA; 165 typ, 210 max at 5 V"""
_ybg = theta(6,'133.4 0.4 39.4','YBG, JEDEC board')
_841 = """vout_V|13|0.8//1.55|1|sixteen steps of 0.05 V, by the resistor at VSET
output_accuracy_pct|8|-2/0/2|1|PWM, no load, 1.55 V and below"""
_842 = 'vout_V|13|1.8//3.6|1|sixteen steps, by the resistor at VSET'
_code = 'for 0, 0.909, 1.74, 2.87, 4.32, 6.04, 8.45, 11.5, 15.8, 21.5, 28.7, 38.3, 52.3, 71.5, 102, 267 kohm (1 %)'
_e841 = dict(output_setting=dict(expr='A resistor from VSET to ground, read once at start: V_OUT = 0.8 V + 0.05 V*n with n = 0 to 15 '+_code,src='ds',loc='p. 13 Table 1',check='1.15 V is n = 7: 11.5 kohm'))
_e842 = dict(output_setting=dict(expr='A resistor from VSET to ground, read once at start: V_OUT = 1.8, 2.0, 2.2, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3.0, 3.1, 3.2, 3.3, 3.4, 3.49, 3.6 V '+_code,src='ds',loc='p. 13 Table 1',method='table',check='3.3 V is the 13th step: 52.3 kohm'))
_e849 = dict(output_setting=dict(expr='Fixed 3.4 V; VSET goes to ground',src='ds',loc='p. 13',method='text',check='no resistor'))
_m840 = 'The vendor model is of the TPS62840 (1.8 to 3.3 V) of the same data sheet.'
F['tps62840']['parts'] |= {
 'TPS62840YBGR':dict(pkg='YBG6',balls='A1=GND A2=VOS B1=VIN B2=SW C1=EN C2=VSET',f='set to 1.8-3.3 V by one resistor',rows=_ybg),
 'TPS62841DLCR':dict(pkg='DLC',pins='GND VIN MODE EN VSET STOP SW VOS',f='set to 0.8-1.55 V by one resistor',rows=_841,equations=_e841,note=_m840),
 'TPS62841YBGR':dict(pkg='YBG6',balls='A1=GND A2=VOS B1=VIN B2=SW C1=EN C2=VSET',f='set to 0.8-1.55 V by one resistor',rows=_841+'\n'+_ybg,equations=_e841,note=_m840),
 'TPS62841DGRR':dict(pkg='DGR8',pins='VOS SW MODE VSET EN VIN NC GND EP',f='set to 0.8-1.55 V by one resistor',rows=_841+'\n'+_dgr,equations=_e841,note=_m840,dropmodel=['model_switch_high_side_mohm','model_switch_low_side_mohm']),
 'TPS62842DGRR':dict(pkg='DGR8',pins='VOS SW MODE VSET EN VIN NC GND EP',f='set to 1.8-3.6 V by one resistor',rows=_842+'\n'+_dgr,equations=_e842,note=_m840,dropmodel=['model_switch_high_side_mohm','model_switch_low_side_mohm']),
 'TPS62849DLCR':dict(pkg='DLC',pins='GND VIN MODE EN VSET STOP SW VOS',vout=3.4,f='3.4 V fixed',droprows=['vout_V'],rows='output_V|13|/3.4/|1|fixed inside|text',equations=_e849,note=_m840)}
_ddc = theta(4,'132.1 74.9 45.5 25.5')+'\npsi_jb_K_W|5|/45.1/|1|JEDEC board'
_a01 = """
iout_max_A|4|//1|1|TPS62A01
current_limit_A|5|1.3/1.8/|1|TPS62A01|type:peak (high side)
current_limit_valley_A|5|/1.8/|1|TPS62A01, low side|type:valley (low side)"""
_a01drl = """
quiescent_uA|5|/20/|1|not switching, EN high, VFB 610 mV
switch_high_side_mohm|5|/180/|1|VIN 5 V
switch_low_side_mohm|5|/120/|1|VIN 5 V"""
_drl = F['tps62a02']['parts']['TPS62A02DRLR']['rows'].split('\n',1)[1]
for _a,_m in (('','power save mode at light load'),('A','forced PWM (A version)')):
    _q = dict(mode=_m)
    _n1 = 'Model values are from the vendor model of the TPS62A02; its current limit belongs to the 2 A part and is left out here.'
    F['tps62a02']['parts'] |= {
     f'TPS62A01{_a}DRLR':dict(_q,pkg='DRL',pins='GND SW VIN EN FB PG',f='1 A',r='180/120',rows=_drl+_a01+_a01drl,note=_n1.replace('current limit belongs to the 2 A part and is','current limit and switch resistances belong to that part and are'),dropmodel=['model_current_limit_A','model_switch_high_side_mohm','model_switch_low_side_mohm']),
     f'TPS62A01{_a}PDDCR':dict(_q,pkg='DDC',pins='EN GND SW VIN PG FB',f='1 A',r='100/67',rows=_ddc+_a01,note=_n1,dropmodel=['model_current_limit_A']),
     f'TPS62A02{_a}PDDCR':dict(_q,pkg='DDC',pins='EN GND SW VIN PG FB',f='2 A',r='100/67',rows=_ddc+'\ncurrent_limit_valley_A|5|/3.15/|1|low side, DDC version|type:valley (low side)'),
     f'TPS62A02N{_a}DRLR':dict(_q,pkg='DRL',note='The N version has an output sense pin in place of power good.',pins='GND SW VIN EN FB OUT',f='2 A',r='100/67',rows='current_limit_valley_A|5|/4.2/|1|low side, DRL version|type:valley (low side)\n'+_drl)}

_dip8 = dict(pkg=None,pkgname='PDIP-8',nolands='through-hole package')
def simple_model(limit,second,sense,ea=True):
    """Rows of the vendor models of the 150 kHz Simple Switchers, which share one control circuit."""
    return f'''model_current_limit_A|{limit}|pulse limit: 0.20 V across {sense} ohm|re:V_U2_V1 \\S+ \\S+ 0\\.20*\\b|computed
model_current_limit_second_A|{second}|second comparator, 0.22 V across {sense} ohm; raises the clock-capacitor current|re:V_U2_V2 \\S+ \\S+ 0\\.22\\b|computed
model_current_sense_mohm|{float(sense)*1000:g}|in series with the switch|re:R_U2_R1 VIN \\S+ {sense}
model_ea_gm_uS|380|output limited to +/-20 uA|*380u, 20u, -20u)
model_ea_ro_Mohm|0.65|error-amplifier output resistance|R_U1_R7 0 U1_ERROR_AMP_OUT 650k
model_comp_rc_kohm|15|in series with model_comp_cc_nF|re:R_U1_R6 \\S+ U1_ERROR_AMP_OUT 15k
model_comp_cc_nF|4|in series with model_comp_rc_kohm|re:C_U1_C3 \\S+ 0 4n
model_comp_cp_pF|15|error-amplifier output to ground|C_U1_C2 U1_ERROR_AMP_OUT 0 15p
model_reference_V|1.23|reference after soft start|re:E_U1_ABM2 U1_VREF 0 VALUE \\{{ IF\\(\\S+<1.23\\b'''
_nofix = ('reference_V','fixed output version: the divider is inside; the adjustable version has 1.23 V')
_noton = ('on_time_min_ns','not in the data sheet')
_vmin = ('vin_V.min','depends on the output version; see the condition of the output voltage')

# LM2574: 52 kHz, 0.5 A
_p74 = {'M':dict(pkg=None,pkgname='SOIC-14 wide (NPA0014B)',body=[8.99,7.5,2.65],nolands='the sheet has only the package outline (p. 40), no land pattern',pins='NC NC FB SIG_GND ON/OFF PWR_GND NC NC NC VIN NC OUTPUT NC NC'),'N':dict(_dip8,pins='FB SIG_GND ON/OFF PWR_GND VIN NC OUTPUT NC')}
_t74 = {'M':theta(4,'77.1 29.2 33.3 2 32.8','SOIC-14, JEDEC board'),'N':theta(4,'60.4 59.9 37.9 17.1 37.7','PDIP-8, JEDEC board')}
_o74 = {('3.3',0):(3.3,'5|3.168/3.3/3.432','4.75 to 40','3.135 to 3.465'),('3.3',1):(3.3,'5|3.168/3.3/3.45','4.75 to 60','3.135 to 3.482'),
 ('5.0',0):(5,'6|4.8/5/5.2','7 to 40','4.75 to 5.25'),('5.0',1):(5,'6|4.8/5/5.225','7 to 60','4.75 to 5.275'),
 ('12',0):(12,'6|11.52/12/12.48','15 to 40','11.4 to 12.6'),('12',1):(12,'6|11.52/12/12.54','15 to 60','11.4 to 12.66'),
 ('15',1):(15,'6|14.4/15/15.68','18 to 60','14.25 to 15.83')}
_r74 = ['reference_V|7|1.193/1.23/1.267|1|adjustable version, VIN 7 to 40 V, 0.1 to 0.5 A, TJ 25 C; 1.18 to 1.28 V over temperature','reference_V|7|1.193/1.23/1.273|1|adjustable HV version, VIN 7 to 60 V, 0.1 to 0.5 A, TJ 25 C; 1.18 to 1.286 V over temperature']
_f74 = {}
for _h in (0,1):
    for _k in 'MN':
        for _v in ('3.3','5.0','12','15','ADJ'):
            if (_v=='15' and not _h) or (_h and _k=='N' and _v=='3.3'):
                continue
            _r = [f'vin_V|4|//{[40,60][_h]}|1|recommended operating conditions; the minimum follows the output',f'vin_abs_max_V|4|//{[45,63][_h]}|1|maximum supply voltage',_t74[_k]]
            _x = {}
            if _v=='ADJ':
                _r.append(_r74[_h])
            else:
                _o = _o74[_v,_h]; _x = dict(vout=_o[0]); _r.append(f'output_V|{_o[1]}|1|VIN {_o[2]} V, load 0.1 to 0.5 A, TJ 25 C; {_o[3]} V over temperature')
            _f74[f'LM2574{"HV" if _h else ""}{_k}-{_v}/NOPB'] = dict(_p74[_k],**_x,m=[40,60][_h],rows='\n'.join(_r))
F['lm2574'] = fam(
 family='LM2574/LM2574HV (fixed 3.3, 5, 12, 15 V and adjustable; the HV version takes 60 V)',lib='SNVMB19',lib_title='LM2574 PSpice transient model',
 parts=_f74,
 summary='up to {m} V input, 0.5 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 52 kHz fixed frequency, voltage-mode control with internal compensation, {out}, ON/OFF pin',
 rows='''iout_max_A|5|//0.5|1|load of the saturation test
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
clock_kHz|5|47/52/58|1|TJ 25 C; 42 to 63 kHz over temperature|note:about 18 kHz with a shorted or overloaded output
switch_vce_sat_V|5|/0.9/1.2|1|IOUT 0.5 A, TJ 25 C; 1.4 V max over temperature|note:bipolar output stage: a voltage drop, not a resistance
duty_max_pct|5|93/98/|1|switch on
current_limit_A|5|0.7/1/1.6|1|TJ 25 C; 0.65 to 1.8 A over temperature|type:peak (switch), pulse by pulse
quiescent_uA|5|/5/10|1000|not switching
shutdown_uA|5|/50/200|1|ON/OFF 5 V
on_off_high_V|5|2.4//|1|pin high: regulator off; limit over temperature, 2.2 min at 25 C; threshold 1.4 V typ
on_off_low_V|5|//0.8|1|pin low: regulator on; limit over temperature, 1 max at 25 C; threshold 1.2 V typ''',
 model='''model_current_limit_A|1|0.01 V across 0.01 ohm|V_U1_V1 VIN1 U1_N16796632 0.01|computed
model_switch_drop_V|0.6468|constant part of the output-stage drop|re:V_V2 \\S+ OUT 0.6468
model_switch_resistance_mohm|535|on resistance 0.525 ohm plus the 0.01 ohm sense resistor|ron:_S1=0.525|computed
model_reference_V|1.23|reference|V_V1 REF 0 1.23
model_ea_gain_V_V|50|closed loop of the error amplifier: 30k over 600 ohm, pole of 2.229 kohm and 1 uF inside the loop|R_EA_R2 EA_N00234 EA_N00312 30k|computed
model_foldback_fb_V|0.58|below this feedback voltage the oscillator runs at 29/83.33 of its rate|IF(V(FB1)<0.58,29m,83.33m)''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 52 kHz typ (47 to 58 kHz at 25 C); no setting pin','p. 5 oscillator frequency'),
  output_setting=dict(expr='Adjustable version: V_OUT = 1.23 V*(1 + R2/R1) (R1 from FB to ground, 1 to 5 kohm; R2 from V_OUT to FB). Fixed versions: FB goes to V_OUT',src='ds',loc='p. 23 eq. 7',check=check_top(1.23,24,1,'R2','R1')+'; the sheet finds 18.51 kohm')),
 gaps=[_noton,_vmin,_nofix])
F['lm2575'] = fam(
 family='LM2575 (the 16-pin PDIP version made to the SLVS569 data sheet; the LM2575-N has its own sheet)',lock_note=NONE_LISTED,
 parts={'LM2575IN':dict(pkg=None,pkgname='PDIP-16',nolands='through-hole package',pins='NC NC OUTPUT NC GND NC FEEDBACK NC ON/OFF NC NC GND GND NC NC VIN',rows='')},
 summary='4.75-40 V input, 1 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 52 kHz fixed frequency, voltage-mode control with internal compensation, adjustable output, ON/OFF pin',
 rows='''vin_V|4|4.75//40|1|recommended operating conditions
vin_abs_max_V|3|-0.3//42|1|VIN
iout_max_A|4|0.2//1|1|load range of the feedback test
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|3|//150|1|maximum junction temperature
theta_ja_K_W|4|/67/|1|PDIP-16
theta_jc_top_K_W|4|/51/|1|PDIP-16
reference_V|4|1.193/1.23/1.267|1|VIN 8 to 40 V, 0.2 to 1 A, 25 C; 1.18 to 1.28 V over temperature
clock_kHz|4|47/52/58|1|25 C; 42 to 63 kHz over temperature|note:falls in current limit or short circuit
switch_vce_sat_V|4|/0.9/1.2|1|IOUT 1 A, 25 C; 1.4 V max over temperature|note:bipolar output stage: a voltage drop, not a resistance
duty_max_pct|4|93/98/|1|switch on
current_limit_A|4|1.7/2.8/3.6|1|25 C; 1.3 to 4 A over temperature|type:peak (switch), pulse by pulse
quiescent_uA|4|/5/10|1000|not switching
shutdown_uA|4|/50/200|1|ON/OFF 5 V
on_off_high_V|5|2.4//|1|pin high: regulator off; limit over temperature, 2.2 min at 25 C; threshold 1.4 V typ
on_off_low_V|5|//0.8|1|pin low: regulator on; limit over temperature, 1 max at 25 C; threshold 1.2 V typ''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 52 kHz typ (47 to 58 kHz at 25 C); no setting pin','p. 4 oscillator frequency'),
  output_setting=dict(expr='V_OUT = 1.23 V*(1 + R2/R1) (R1 from FEEDBACK to ground, R2 from V_OUT to FEEDBACK)',src='ds',loc='p. 9 and p. 12',check=check_top(1.23,5,1,'R2','R1'))),
 gaps=[_noton])

# LM2594 and LM2595: 150 kHz, 0.5 A and 1 A
_v94 = {'3.3':(3.3,'5|3.168/3.3/3.432','4.75','3.135 to 3.465'),'5.0':(5,'5|4.8/5/5.2','7','4.75 to 5.25'),'12':(12,'5|11.52/12/12.48','15','11.4 to 12.6')}
def fixed150(v,top,load,note=''):
    out,row,low,wide = _v94[v]
    return dict(vout=out,rows=f'output_V|{row}|1|VIN {low} to {top} V, load 0.1 to {load} A, TJ 25 C; {wide} V over temperature'+note)
_f94 = {}
for _h in (0,1):
    for _k,_pk,_th in (('M',dict(pkg='D8',pins='NC NC NC Feedback ON/OFF Ground +VIN Output'),'theta_ja_K_W|4|/150/|1|SOIC-8, about 1 in2 of copper at the leads'),('N',dict(_dip8,pins='NC NC NC Feedback ON/OFF Ground +VIN Output'),'theta_ja_K_W|4|/95/|1|PDIP-8, about 1 in2 of copper at the leads')):
        for _v in ('3.3','5.0','12','ADJ'):
            _x = {'rows':''} if _v=='ADJ' else fixed150(_v,[40,60][_h],0.5,'|note:the table prints the 3.3 V limits with MIN and MAX exchanged' if _v=='3.3' else '')
            _x['rows'] = '\n'.join(filter(None,[_x['rows'],_th,f'vin_V|4|4.5//{[40,60][_h]}|1|recommended operating conditions; above the output plus the dropout',f'vin_abs_max_V|4|//{[45,60][_h]}|1|maximum supply voltage','shutdown_uA|6|/'+['85/200|1|ON/OFF 5 V, TJ 25 C; 250 max over temperature','140/250|1|ON/OFF 5 V, TJ 25 C; 300 max over temperature'][_h]]))
            _f94[f'LM2594{"HV" if _h else ""}{_k}-{_v}/NOPB'] = {**_pk,**_x,'m':[40,60][_h]}
_adj150 = dict(expr='Adjustable version: V_OUT = 1.23 V*(1 + R2/R1) (R1 from Feedback to ground, 240 ohm to 1.5 kohm; R2 from V_OUT to Feedback). Fixed versions: Feedback goes to V_OUT',src='ds',check=check_top(1.23,20,1,'R2','R1')+'; the sheet finds 15.26 kohm')
F['lm2594'] = fam(
 family='LM2594/LM2594HV (fixed 3.3, 5, 12 V and adjustable; the HV version takes 60 V)',lib='SNVMA68',lib_title='LM2594-ADJ PSpice transient model',locked=[],
 parts=_f94,
 summary='4.5-{m} V input, 0.5 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 150 kHz fixed frequency, voltage-mode control with internal compensation, {out}, ON/OFF pin',
 rows='''iout_max_A|6|//0.5|1|load of the feedback test
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
reference_V|6|1.193/1.23/1.267|1|adjustable version, TJ 25 C; 1.18 to 1.28 V over temperature
clock_kHz|6|127/150/173|1|TJ 25 C; 110 to 173 kHz over temperature|note:falls in current limit
switch_vce_sat_V|6|/0.9/1.1|1|IOUT 0.5 A, TJ 25 C; 1.2 V max over temperature|note:bipolar output stage: a voltage drop, not a resistance
duty_max_pct|6|/100/|1|switch always on
current_limit_A|6|0.65/0.8/1.3|1|TJ 25 C; 0.58 to 1.4 A over temperature|type:peak (switch), pulse by pulse
quiescent_uA|6|/5/10|1000|not switching
on_off_high_V|6|2//|1|pin high: regulator off; limit over temperature; threshold 1.3 V typ
on_off_low_V|6|//0.6|1|pin low: regulator on; limit over temperature; threshold 1.3 V typ''',
 model=simple_model('0.8','0.88','0.25'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 150 kHz typ (127 to 173 kHz at 25 C); no setting pin','p. 6 oscillator frequency'),output_setting=dict(_adj150,loc='p. 28 eq. 3')),
 gaps=[_noton])
_t95 = {'S':'theta_ja_K_W|4|/50/|1|TO-263 on 0.5 in2 of 1 oz copper; 30 on 2.5 in2, 20 on a double-sided board with 3 in2\ntheta_jc_top_K_W|4|/2/|1|TO-263','T':'theta_ja_K_W|4|/50/|1|TO-220 upright, about 1 in2 of 1 oz copper\ntheta_jc_top_K_W|4|/2/|1|TO-220'}
_p95 = {'S':dict(pkg='KTT'),'T':dict(pkg=None,pkgname='TO-220-5 (NDH0005D)',body=[10.16,14.99,4.57],nolands='through-hole package')}
_f95 = {}
for _k in 'ST':
    for _v in ('3.3','5.0','12','ADJ'):
        _x = {'rows':''} if _v=='ADJ' else fixed150(_v,40,1)
        _f95[f'LM2595{_k}-{_v}/NOPB'] = {**_p95[_k],**_x,'pins':'Output;+VIN;Ground;Feedback;ON/OFF','rows':'\n'.join(filter(None,[_x['rows'],_t95[_k]]))}
F['lm2595'] = fam(
 family='LM2595 (fixed 3.3, 5, 12 V and adjustable)',lib='SNVMAE6',lib_title='LM2595-ADJ PSpice transient model',locked=['SNVMAE5'],
 parts=_f95,
 summary='4.5-40 V input, 1 A non-synchronous (external Schottky) step-down converter with an integrated bipolar switch, 150 kHz fixed frequency, voltage-mode control with internal compensation, {out}, ON/OFF pin',
 rows='''vin_V|4|4.5//40|1|recommended operating conditions; above the output plus the dropout
vin_abs_max_V|4|//45|1|maximum supply voltage
iout_max_A|6|//1|1|load of the feedback test
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|maximum junction temperature
reference_V|6|1.193/1.23/1.267|1|adjustable version, TJ 25 C
clock_kHz|6|127/150/173|1|TJ 25 C; 110 to 173 kHz over temperature|note:falls in current limit
switch_vce_sat_V|6|/1/1.2|1|IOUT 1 A, TJ 25 C; 1.3 V max over temperature|note:bipolar output stage: a voltage drop, not a resistance
duty_max_pct|6|/100/|1|switch always on
current_limit_A|6|1.2/1.5/2.4|1|TJ 25 C; 1.15 to 2.6 A over temperature|type:peak (switch), pulse by pulse
quiescent_uA|6|/5/10|1000|not switching
shutdown_uA|6|/85/200|1|ON/OFF 5 V, TJ 25 C; 250 max over temperature
on_off_high_V|6|2//|1|pin high: regulator off; limit over temperature; threshold 1.3 V typ
on_off_low_V|6|//0.6|1|pin low: regulator on; limit over temperature; threshold 1.3 V typ''',
 model=simple_model('1.504','1.654','0.133'),
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 150 kHz typ (127 to 173 kHz at 25 C); no setting pin','p. 6 oscillator frequency'),output_setting=dict(_adj150,loc='p. 27 eq. 2 and 3')),
 gaps=[_noton])
for _s,_p in (('lmr23630',16),('lmr23625',14)):
    for _q in F[_s]['parts'].values():
        if _q['pkg']=='DDA8':
            _q['rows'] += f'\non_time_min_ns|{_p}|/60/|1|text; the table gives the typical value and the limit of 90 ns for the WSON package only'

# LM2674, LM2676, LM2678, LM2679: 260 kHz, one control circuit with the LM2675
_gm26 = {'3.3':'model_ea_gm_mS|0.48|error amplifier of the 3.3 V version|GM1 GND 15 EA1 REFV 4.8E-4\nmodel_feedback_top_kohm|4.32|FB to the error amplifier, 2.5 kohm to ground|RFB2 FDBACK EA1 4320.0','5.0':'model_ea_gm_mS|0.673|error amplifier, from the comment that lists the versions|5V - 0.673M','12':'model_ea_gm_mS|1.54|error amplifier, from the comment that lists the versions|12V - 1.54M','ADJ':'model_ea_gm_mS|0.673|error amplifier, from the comment that lists the versions|ADJ=0.673M'}
_m26 = '''model_reference_V|1.215|reference|{ref}
model_comp_r_kohm|15|in series with model_comp_c_nF at the amplifier output|R5 17 18 15K
model_comp_c_nF|10|in series with model_comp_r_kohm|C1 18 GND 10NF
model_comp_cp_pF|105|across model_comp_r_kohm|C6 17 18 105P
model_ea_ro_kohm|300|amplifier output to ground|R10 17 GND 300K
model_ea_gain_ratio|0.8|from the compensation node to the comparator|E1 ErrOut Gnd 17 Gnd 0.8
model_startup_V|7.9|the model does not run below this input|{start}
model_switch_drain_mohm|46.5|drain resistance of the switch; the channel comes on top|RD 10 1 46.5M'''
_e26 = lambda page,r2,vo: dict(expr='ADJ: V_OUT = 1.21 V*(1 + R2/R1), R1 (1 kohm recommended) from FB to ground, R2 from V_OUT to FB; fixed versions: FB to the output capacitor',src='ds',loc=f'p. {page}',check=f'R1 1 kohm, R2 {r2} kohm: 1.21*{1+r2:g} = {1.21*(1+r2):.2f} V (computed); the example of the sheet asks for {vo} V')
_c26 = lambda page,lo,hi: fixed(f'Fixed internal oscillator, 260 kHz typ, {lo} to {hi} kHz; no setting pin',f'p. {page} oscillator frequency')
def big26(name,iout,pg,parts,model):
    """The parts of a TO-263, TO-220 and WSON family: pg the page of (3.3, 5, 12 V, ADJ), all others on p. 4 to 6."""
    out = {}
    soft = name=='LM2679'
    pins = {'S':'Switch_output;Input;CB;GND;'+('Current_adjust;FB;SS' if soft else 'NC;FB;ON/OFF')}
    pins['T'] = pins['S']
    pins['SD'] = 'NC;Input;Input;CB;NC;'+('Current_adjust;FB;SS' if soft else 'NC;FB;ON/OFF')+';GND;NC;NC;Switch_output;Switch_output;Switch_output;DAP'
    tp = 5 if soft else 4
    tc = 5 if name!='LM2676' else 4
    th = {'S':f'theta_ja_K_W|{tp}|/35/|1|TO-263 on 0.4896 in2 of 1 oz copper; 56 on 0.136 in2, 26 on 1.0064 in2\ntheta_jc_top_K_W|{tc}|/2/|1|TO-263',
          'T':f'theta_ja_K_W|{tp}|/45/|1|TO-220 upright, leads soldered to about 4 in2 of 1 oz copper; 65 with minimum copper\ntheta_jc_top_K_W|{tc}|/2/|1|TO-220',
          'SD':f'theta_ja_K_W|{tp}|/29/|1|WSON-14 on copper of the size of the pad with 12 vias to a second layer of the same size; 55 without them'}
    pk = {'S':dict(pkg='KTW'),'SD':dict(pkg='NHM'),'T':dict(pkg=None,pkgname='TO-220-7 (NDZ0007B)',nolands='through-hole package')}
    vo = {'3.3':(3.3,'3.234/3.3/3.366','3.201 to 3.399',8),'5.0':(5,'4.9/5/5.1','4.85 to 5.15',8),'12':(12,'11.76/12/12.24','11.64 to 12.36',15)}
    for k,vs in parts.items():
        for v in vs.split():
            q = dict(pk[k],pins=pins[k])
            p = pg['ADJ 3.3 5.0 12'.split().index(v)]
            if v=='ADJ':
                q['rows'] = f'vin_V|4|8//40|1|recommended operating conditions\nreference_V|{p}|1.186/1.21/1.234|1|25 C, 8 to 40 V, 0.1 to {iout} A; 1.174 to 1.246 V from -40 to 125 C\nfb_bias_nA|6|/85/|1|VFB 1.3 V'
            else:
                o,val,wide,low = vo[v]
                q.update(vout=o,rows=f'vin_V|{p}|{low}//40|1|range of the output specification\noutput_V|{p}|{val}|1|25 C, {low} to 40 V, 0.1 to {iout} A; {wide} V from -40 to 125 C')
            q['rows'] += '\n'+th[k]
            q.update(model(v))
            out[f'LM267{name[-1]}{k}-{v}/NOPB'] = q
    return out
def rows26(iout,pk,ron,lim=None):
    return f'''vin_abs_max_V|4|//45|1|input supply voltage
iout_max_A|{pk}|//{iout}|1|load range of the output specification, from 100 mA
tj_max_C|4|-40//125|1|recommended operating conditions
clock_kHz|6|225/260/280|1|typical at 25 C, limits -40 to 125 C
switch_high_side_mohm|6|{ron[0]}|1000|{iout} A, 25 C; {ron[1]} ohm max from -40 to 125 C
quiescent_uA|6|/4.2/6|1000|not switching
duty_max_pct|6|/91/|1|
'''+(lim or '')
_on26 = '''
shutdown_uA|6|/50/100|1|ON/OFF 0 V, 25 C; 150 max from -40 to 125 C
en_high_V|6|/1.4/2|1|ON/OFF, limit for on over temperature
en_low_V|6|0.8//|1|ON/OFF, limit for off over temperature'''
_g26 = [('on_time_min_ns','not in the data sheet'),('reference_V','fixed output version: the divider is inside; the adjustable version has 1.21 V')]
_s26 = '8-40 V input, {} A non-synchronous (external Schottky) step-down converter with an integrated {} ohm high-side switch, 260 kHz fixed frequency, internal voltage-mode compensation, {{out}}, {}'
F['lm2676'] = fam(family='LM2676 (fixed 3.3, 5, 12 V and adjustable)',lock_note=NONE_LISTED,
 parts=big26('LM2676',3,(6,5,5,5),dict(S='ADJ 3.3 5.0 12',T='ADJ 3.3 5.0 12',SD='ADJ 3.3 5.0 12'),lambda v:{}),
 summary=_s26.format(3,'0.15','ON/OFF pin'),
 rows=rows26(3,5,('/0.15/0.17','0.29'),'current_limit_A|6|3.8/4.5/5.25|1|25 C; 3.6 to 5.4 A from -40 to 125 C|type:peak (switch), pulse by pulse')+_on26,
 equations=dict(clock_setting=_c26(6,225,280),output_setting=_e26(23,11.23,14.8)),gaps=_g26,
 notes=['A part number with X after the package letters is the same part on a reel.'])
F['lm2678'] = fam(family='LM2678 (fixed 3.3, 5, 12 V and adjustable)',lib='SNVM880',lib_title='LM2678 PSpice transient model',
 parts=big26('LM2678',5,(6,5,5,5),dict(S='ADJ 3.3 5.0 12',T='ADJ 3.3 5.0 12',SD='ADJ 3.3 5.0 12'),lambda v:dict(model=_gm26[v],**({} if v=='3.3' else dict(note='The vendor model is of the 3.3 V version; its comments give the transconductance of the others.')))),
 summary=_s26.format(5,'0.12','ON/OFF pin'),
 rows=rows26(5,5,('/0.12/0.14','0.225'),'current_limit_A|6|6.1/7/8.3|1|25 C; 5.75 to 8.75 A from -40 to 125 C|type:peak (switch), pulse by pulse')+_on26,
 model=_m26.format(ref='1.215 , 0)',start='V(VINX,GND)>7.90')+'''
model_current_limit_A|7|first limit, ends the pulse|IF(I(VSENSE) > 7 , 5 , 0)
model_current_limit_second_A|8.26|second limit, lowers the oscillator reference|IF(I(VSENSE) > 8.26''',
 equations=dict(clock_setting=_c26(6,225,280),output_setting=_e26(22,11.23,14.8)),gaps=_g26,
 notes=['A part number with X after the package letters is the same part on a reel.'])
F['lm2679'] = fam(family='LM2679 (fixed 3.3, 5, 12 V and adjustable)',lib='SNVM878',lib_title='LM2679-ADJ PSpice transient model',locked=['SNVM485'],
 parts=big26('LM2679',5,(6,5,5,6),dict(S='ADJ 3.3 5.0 12',T='ADJ 3.3 5.0 12',SD='ADJ 3.3 5.0'),lambda v:{} if v=='ADJ' else dict(note='Model values are of the adjustable version; the fixed ones have the divider inside.'+(' The model of the sister part LM2678 lists another transconductance for this output, so it is left out here.' if v!='5.0' else ''),**({} if v=='5.0' else dict(dropmodel=['model_ea_gm_mS'])))),
 summary=_s26.format(5,'0.12','resistor-set current limit and soft-start pin'),
 rows=rows26(5,5,('/0.12/0.14','0.225'),'''current_limit_A|6|5.5/6.3/7.6|1|R_ADJ 5.6 kohm, 25 C; 5.3 to 8.1 A from -40 to 125 C|type:peak (switch), pulse by pulse
current_limit_adjust_V|6|1.181/1.21/1.229|1|Current_adjust pin, 25 C
soft_start_uA|6|/3.7/6.9|1|out of SS; limit from -40 to 125 C
soft_start_threshold_V|6|0.53/0.63/0.74|1|switching starts; limits from -40 to 125 C'''),
 model=_m26.format(ref='IF(V(VIN,GND) > 7.90 , 1.215 , 0)',start='IF(V(VIN,GND) > 7.90 , 5 , 0)')+'''
model_ea_gm_mS|0.673|error amplifier|GM1 GND 15 EA1 REFV 6.73E-4
model_current_limit_cap_A|7.1|the model caps the resistor-set limit here|/ 1.21 > 7.1 , 7.1
model_current_limit_second_ratio|1.18|second limit over the first; lowers the oscillator reference|I(VSENSE) > 1.18*V(CL)''',
 equations=dict(clock_setting=_c26(6,225,280),output_setting=_e26(22,11.23,14.8),
  current_limit_setting=dict(expr='I_CL = 37125/R_ADJ (A, ohm)',src='ds',loc='p. 6 note 1',check='R_ADJ 5.6 kohm: 37125/5600 = 6.63 A (computed); the table gives 6.3 A typ, and the text 4.4 A for 8.25 kohm against 4.5 A by the formula'),
  soft_start=dict(expr='t_SS = C_SS*(V_SST + 2.6 V*(V_OUT + V_SCHOTTKY)/V_IN)/I_SST',src='ds',loc='p. 13 eq. 1',check='50 ms, 3.3 V, 0.5 V, 16 V, 3.7 uA and 0.63 V: C_SS = 0.148 uF (computed), as in the sheet')),gaps=_g26,
 notes=['A part number with X after the package letters is the same part on a reel.'])
_v74 = {'3.3':(3.3,'6|3.251/3.3/3.35','3.201 to 3.399',8),'5.0':(5,'6|4.925/5/5.075','4.85 to 5.15',8),'12':(12,'6|11.82/12/12.18','11.64 to 12.36',15)}
def part74(v):
    if v=='ADJ':
        return dict(rows='vin_V|7|8//40|1|full load; 6.5 V and up for 0.25 A\nreference_V|7|1.192/1.21/1.228|1|25 C, 20 to 500 mA\nfb_bias_nA|7|/85/|1|VFB 1.3 V')
    o,val,wide,low = _v74[v]
    return dict(vout=o,rows=f'vin_V|6|{low}//40|1|full load'+('; 6.5 V and up for 0.25 A' if low==8 else '')+f'\noutput_V|{val}|1|25 C, 20 to 500 mA; {wide} V from -40 to 125 C')
F['lm2674'] = fam(family='LM2674 (fixed 3.3, 5, 12 V and adjustable)',lock_note=NONE_LISTED,
 parts={**{f'LM2674M-{v}/NOPB':{'pkg':'D8','pins':'CB NC NC FB ON/OFF GND VIN VSW',**part74(v)} for v in ('ADJ','3.3','5.0','12')},
  **{f'LM2674N-{v}/NOPB':{'pkg':None,'pkgname':'PDIP-8 (P0008E)','nolands':'through-hole package','pins':'CB NC NC FB ON/OFF GND VIN VSW',**part74(v),'droprows':['theta_ja_K_W'],'pdip':1} for v in ('ADJ','3.3','5.0')},
  **{k:{'pkg':'NHN','pins':_nhn.replace(' EP',' DAP'),**part74(v),'droprows':['theta_ja_K_W']} for k,v in (('LM2674LD-ADJ/NOPB','ADJ'),('LM2674LDX-5.0/NOPB','5.0'))}},
 summary='8-40 V input, 0.5 A non-synchronous (external Schottky) step-down converter with an integrated 0.25 ohm high-side switch, 260 kHz fixed frequency, internal voltage-mode compensation, {out}, ON/OFF pin',
 rows='''vin_abs_max_V|5|//45|1|supply voltage
iout_max_A|6|//500|0.001|load range of the output specification
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|//150|1|junction temperature
theta_ja_K_W|5|/105/|1|SOIC-8 with about 1 in2 of copper
clock_kHz|7|225/260/275|1|typical at 25 C, limits -40 to 125 C
current_limit_A|7|0.62/0.8/1.2|1|25 C; 0.575 to 1.25 A from -40 to 125 C|type:peak (switch), pulse by pulse
switch_high_side_mohm|7|/0.25/0.4|1000|0.5 A, 25 C; 0.6 ohm max from -40 to 125 C
quiescent_uA|7|/2.5/3.6|1000|not switching
shutdown_uA|7|/50/100|1|ON/OFF 0 V, 25 C; 150 max from -40 to 125 C
duty_max_pct|7|/95/|1|
en_high_V|7|/1.4/2|1|ON/OFF, limit for on over temperature
en_low_V|7|0.8//|1|ON/OFF, limit for off over temperature
enable_pullup_uA|7|7/20/37|1|out of ON/OFF at 0 V''',
 equations=dict(clock_setting=_c26(7,225,275),output_setting=dict(expr='ADJ: V_OUT = 1.21 V*(1 + R2/R1), R1 from FB to ground, 240 ohm to 1.5 kohm, R2 from V_OUT to FB; fixed versions: FB to the output capacitor',src='ds',loc='p. 21',check='R1 1 kohm, R2 15.53 kohm: 1.21*16.53 = 20.0 V (computed); the example of the sheet asks for 20 V')),
 gaps=_g26+[('theta_ja_K_W','the sheet gives none for the WSON package: it depends on the board, see AN-1187')],
 notes=['A part number with X after the package letters is the same part on a reel.'])
for _q in F['lm2674']['parts'].values():
    if _q.pop('pdip',0):
        _q['rows'] += '\ntheta_ja_K_W|5|/95/|1|PDIP-8 with about 1 in2 of copper'
# Current-mode PWM controllers of the UC384x line, each with an RC oscillator and a 1 V sense threshold
PACKAGE['DGK'] = ('DGK0008A','VSSOP-8 (DGK0008A)',[3,3,1.1],dual(8,4.4,.65,1.4,.45),'1.4 0.45 4.4 0.65')
PACKAGE['PW8'] = ('PW0008A','TSSOP-8 (PW0008A)',[4.4,3,1.2],dual(8,5.8,.65,1.5,.45),'1.5 0.45 5.8 0.65')
PACKAGE['D14'] = ('D0014A','SOIC-14 (D0014A)',[8.65,3.9,1.75],dual(14,5.4,1.27,1.55,.6),'1.55 0.6 5.4 1.27')
_supply = 'supply pin; the lower end is uvlo_falling_V, and a start resistor lets the converter run from a higher input'
_gpwm = [('current_limit_A','set by the sense resistor outside: 1 V typ over R_CS; see equations.current_limit_setting')]
def pwm_equations(clock,ref,loc,cs):
    return dict(clock_setting=clock,output_setting=dict(expr=f'FB is held at {ref:g} V: V = {ref:g} V*(1 + R_top/R_bottom) for a divider on the output or on an auxiliary winding; with an optocoupler the error amplifier outside sets it',src='ds',loc=loc,method='text',check=f'R_top = R_bottom: {2*ref:g} V (computed)'),
        current_limit_setting=dict(expr='I_peak = V_CS/R_CS, V_CS 1 V typ (0.9 to 1.1 V)',src='ds',loc=cs,check='R_CS 0.1 ohm: 10 A (computed)'))
_s28 = '{m} supply, single-output low-side gate driver controller for flyback, boost, forward and SEPIC converters: fixed-frequency peak-current-mode PWM with a 1 V sense threshold, RC-set clock up to 1 MHz, {f} maximum duty cycle, starts at {r}'
_v28 = {'0':('7 V','96 %','//18','6.5/7/7.5','6.1/6.6/7.1'),'1':('7 V','48 %','//18','6.5/7/7.5','6.1/6.6/7.1'),'2':('14.5 V','96 %','','13.5/14.5/15.5','8/9/10'),'3':('8.4 V','96 %','','7.8/8.4/9','7/7.6/8.2'),
 '4':('14.5 V','48 %','','13.5/14.5/15.5','8/9/10'),'5':('8.4 V','48 %','','7.8/8.4/9','7/7.6/8.2')}
_p28 = {}
for _g,_tj in (('2','tj_max_C|6|-40//125|1|recommended operating conditions'),('3','tj_max_C|6|0//85|1|recommended operating conditions')):
    for _x,(_on,_dm,_,_ur,_uf) in _v28.items():
        for _k,_t in (('DR','128.9 71.7 72.3 23.4 71.5'),('DGKR','176.4 67.3 98.1 11.1 91.5')):
            _m = f'UCC{_g}8C4{_x}{_k}'
            if _g=='3' and _k=='DGKR' and _x not in '34':  # the reel is not recommended for new designs, or not offered
                _m = _m[:-1]
            _p28[_m] = dict(pkg='D8' if _k=='DR' else 'DGK',pins='COMP FB CS RT/CT GND OUT VDD VREF',m='18 V max',f=_dm,r=_on,rows=_tj+f'\nuvlo_rising_V|8|{_ur}|1|start threshold\nuvlo_falling_V|8|{_uf}|1|minimum operating voltage after the start\nduty_max_pct|8|'+('94/96/' if _dm=='96 %' else '47/48/')+'|1|VFB below 2.4 V'+('' if _dm=='96 %' else '|note:the output runs at half the oscillator frequency')+'\n'+theta(7,_t,{'DR':'SOIC-8','DGKR':'VSSOP-8'}[_k]),
                **({} if _x=='3' else dict(note='The vendor model is of the UCC28C43; the versions differ in the start and stop thresholds and in the duty limit, which are left out of the model values.')))
F['ucc28c43'] = fam(family='UCC28C40-45 and UCC38C40-45 (low-power UCx84x)',lib='SLUM521',lib_title='UCC28C43 unencrypted PSpice transient model',locked=['SLUM033'],
 parts=_p28,summary=_s28,
 rows=f'''vin_V|6|//18|1|{_supply}
vin_abs_max_V|5|//20|1|VDD
tj_abs_max_C|5|-55//150|1|operating junction temperature
reference_V|7|2.45/2.5/2.55|1|feedback input over temperature, VCOMP 2.5 V; 2.475 to 2.525 V at 25 C
vref_out_V|7|4.9/5/5.1|1|VREF pin, 1 mA, 25 C; 4.82 to 5.18 V in all
clock_kHz|7|50.5/53/55|1|oscillator, RT 10 kohm and CT 3.3 nF, 25 C
clock_range_kHz|14|//1|1000|oscillator, set by RT and CT; the sheet says above 1 MHz
fb_bias_nA|7|/0.1/2|1000|VFB 5 V
ea_gain_dB|7|65/90/|1|open loop
ea_gbw_MHz|7|1/1.5/|1|
ea_sink_mA|7|2/14/|1|VFB 2.7 V, COMP 1.1 V
ea_source_mA|7|0.5/1/|1|VFB 2.3 V, COMP 5 V
current_sense_threshold_mV|8|0.9/1/1.1|1000|CS, VFB below 2.4 V
current_sense_gain_V_V|8|2.85/3/3.15|1|COMP to CS
comp_offset_V|8|/1.15/|1|COMP to CS, VCS 0 V
cs_to_output_delay_ns|8|/35/70|1|
gate_pulldown_ohm|8|/5.5/15|1|200 mA
gate_pullup_ohm|8|/10/25|1|200 mA
gate_rise_ns|8|/25/50|1|1 nF, 25 C
gate_fall_ns|8|/20/40|1|1 nF, 25 C
startup_current_uA|8|/50/100|1|VDD 0.5 V below the start threshold
quiescent_uA|8|/2.3/3|1000|FB and CS at 0 V''',
 model='''model_clock_discharge_mA|8.4|timing capacitor discharge current|re:GBDISCH RTCT GND .*8.4M
model_current_sense_threshold_mV|1000|limit of the COMP signal at the PWM comparator|IF ( V(11,GND) > 1, 1, V(11,GND) )
model_current_sense_gain_V_V|3|divider of 2 Mohm over 1 Mohm|R4 12 11 2MEG|computed
model_gate_pullup_ohm|10|drain resistance of the upper switch|_NMOS NMOS KP=1 NSUB=1E9 RD=10
model_gate_pulldown_ohm|5.5|drain resistance of the lower switch|_PMOS PMOS KP=1 RD=5.5
model_vref_out_ohm|0.158|series resistance of the 5 V reference|RREG 10 VREF 0.158''',
 equations=pwm_equations(dict(expr='RT from VREF to RT/CT and CT from RT/CT to ground set the oscillator by the curves of Fig. 6-1; the 50 % versions switch at half that rate',src='ds',loc='p. 9 Fig. 6-1, p. 15',method='graph',check='printed points: 10 kohm and 3.3 nF give 53 kHz (p. 7), 15.4 kohm and 1 nF give 110 kHz (p. 15)'),2.5,'p. 15 FB','p. 19 eq. 2'),
 gaps=_gpwm+[('on_time_min_ns','not in the data sheet; the CS to output delay is 35 ns typ')])

_p38 = {}
for _g in '23':
    for _x,_on,_uf,_ufg in (('2',{'2':'15/16/17','3':'14.5/16/17.5'},{'2':'9/10/11','3':'8.5/10/11.5'},0),('3',{'2':'7.8/8.4/9','3':'7.8/8.4/9'},{'2':'7/7.6/8.2','3':'7/7.6/8.2'},0),('4',{'2':'15/16/17','3':'14.5/16/17.5'},{'2':'9/10/11','3':'8.5/10/11.5'},1),('5',{'2':'7.8/8.4/9','3':'7.8/8.4/9'},{'2':'7/7.6/8.2','3':'7/7.6/8.2'},1)):
        for _k,_t,_n in (('D8','117.4 51.5 61 7.8 60.2','SOIC-8'),('D','87.9 42.2 44.7 8.8 44.3','SOIC-14'),('N','74.1 63.4 50.5 34.6 49.2','PDIP-8')):
            _duty = '92/97/100' if not _ufg else '46/48/50' if _g=='2' else '47/48/50'
            if _k=='N' and _x!='4':  # not recommended for new designs
                continue
            _p38[f'UC{_g}84{_x}{_k}'+('TR' if _g+_x+_k in ('23D8','24D','24D8','25D8','33D','33D8','35D8') else '')] = dict(**({'D8':dict(pkg='D8'),'D':dict(pkg='D14'),'N':dict(pkg=None,pkgname='PDIP-8 (P0008E)',nolands='through-hole package')}[_k]),
                pins='COMP NC VFB NC ISENSE NC RT/CT PWRGND GROUND OUTPUT VC VCC NC VREF' if _k=='D' else 'COMP VFB ISENSE RT/CT GROUND OUTPUT VCC VREF',
                m='28 V max',f='48 %' if _ufg else '97 %',r='16 V' if _x in '24' else '8.4 V',
                rows=f'uvlo_rising_V|8|{_on[_g]}|1|turn-on threshold\nuvlo_falling_V|8|{_uf[_g]}|1|turn-off threshold\nduty_max_pct|8|{_duty}|1|'+('|note:the output runs at half the oscillator frequency' if _ufg else '')+'\n'+{'2':'reference_V|7|2.45/2.5/2.55|1|VCOMP 2.5 V, TA -40 to 85 C\nvref_out_V|7|4.95/5/5.05|1|VREF pin, 1 mA, 25 C; 4.9 to 5.1 V in all\nta_operating_C|6|-40//85|1|free air','3':'reference_V|7|2.42/2.5/2.58|1|VCOMP 2.5 V, TA 0 to 70 C\nvref_out_V|7|4.9/5/5.1|1|VREF pin, 1 mA, 25 C; 4.82 to 5.18 V in all\nta_operating_C|6|0//70|1|free air'}[_g]+'\n'+theta(6,_t,_n))
F['uc3842'] = fam(family='UC2842-45 and UC3842-45',lock_note=NONE_LISTED,parts=_p38,
 summary=_s28.replace('up to 1 MHz','up to 500 kHz'),
 rows=f'''vin_V|6|12//28|1|recommended supply at VCC and VC; a start resistor lets the converter run from a higher input
vin_abs_max_V|6|//30|1|VCC from a low-impedance source
tj_max_C|6|//150|1|absolute maximum junction temperature; the sheet recommends a range of ambient temperature only
clock_kHz|7|47/52/57|1|oscillator, RT 10 kohm and CT 3.3 nF, 25 C
clock_range_kHz|6|//500|1|recommended oscillator frequency; 100 kHz typ
ea_gain_dB|7|65/90/|1|open loop
ea_gbw_MHz|7|0.7/1/|1|25 C
ea_sink_mA|7|2/6/|1|VFB 2.7 V, COMP 1.1 V
ea_source_mA|7|0.5/0.8/|1|VFB 2.3 V, COMP 5 V; printed as negative currents
current_sense_threshold_mV|8|0.9/1/1.1|1000|ISENSE, VCOMP 5 V
current_sense_gain_V_V|8|2.85/3/3.15|1|COMP to ISENSE
cs_to_output_delay_ns|8|/150/300|1|ISENSE step from 0 to 2 V
gate_rise_ns|8|/25/150|1|1 nF, 25 C
gate_fall_ns|8|/25/150|1|1 nF, 25 C
startup_current_uA|8|/0.5/1|1000|
quiescent_uA|8|/11/17|1000|VFB and ISENSE at 0 V''',
 equations=pwm_equations(dict(expr='f_OSC = 1.72/(R_RT*C_CT) for R_RT above 5 kohm (Hz, ohm, F); 5 to 100 kohm, 1 to 100 nF; the 50 % versions switch at half that rate',src='ds',loc='p. 13 eq. 3',check='10 kohm, 3.3 nF: 1.72/3.3e-5 = 52.1 kHz (computed); the table gives 52 kHz'),2.5,'p. 7 error amplifier, p. 15','p. 14 eq. 6'),
 gaps=_gpwm+[('on_time_min_ns','not in the data sheet; the ISENSE to output delay is 150 ns typ')],
 notes=['A part number with TR is the same part on a reel.'])

_v13 = {'0':('7.2 V','99 %',5,'6.6/7.2/7.8','6.3/6.9/7.5'),'1':('9.4 V','49 %',5,'8.6/9.4/10.2','6.8/7.4/8'),'2':('12.5 V','99 %',5,'11.5/12.5/13.5','7.6/8.3/9'),'3':('4.1 V','99 %',4,'3.7/4.1/4.5','3.2/3.6/4'),'4':('12.5 V','49 %',5,'11.5/12.5/13.5','7.6/8.3/9'),'5':('4.1 V','49 %',4,'3.7/4.1/4.5','3.2/3.6/4')}
_p13 = {}
for _g,_ta in (('2','ta_operating_C|4|-40//85|1|free air'),('3','ta_operating_C|5|0//70|1|range of the electrical table; the recommended conditions on p. 4 print -40 to 85 C for the whole sheet')):
    for _x,(_on,_dm,_rf,_ur,_uf) in _v13.items():
        for _k,_t,_n in (('D','117.9 60.8 62.2 14.4 61.7','SOIC-8'),('PW','154.4 66.7 94 10.4 93.2','TSSOP-8')):
            _r = _ta+f'\nuvlo_rising_V|6|{_ur}|1|start threshold\nuvlo_falling_V|6|{_uf}|1|stop threshold\nduty_max_pct|5|'+('97/99/100' if _dm=='99 %' else '48/49/50')+'|1|'+('' if _dm=='99 %' else '|note:the output runs at half the oscillator frequency')
            _r += '\nreference_V|5|2.42/2.5/2.56|1|error amplifier input, COMP 2.5 V\nvref_out_V|5|4.925/5/5.075|1|REF pin, 0.2 mA, 25 C\nclock_kHz|5|40/46/52|1|oscillator, RT 100 kohm and CT 330 pF' if _rf==5 else '\nreference_V|5|1.92/2/2.05|1|error amplifier input, COMP 2 V\nvref_out_V|5|3.94/4/4.06|1|REF pin, 0.2 mA, 25 C\nclock_kHz|5|26/31/36|1|oscillator, RT 100 kohm and CT 330 pF'
            _c = ('1.5','0,1,2,4',45.5) if _rf==5 else ('1.0','3,5',30.3)
            if _g=='3' and _k=='PW' and _x in '124':  # obsolete or not recommended for new designs
                continue
            _p13[f'UCC{_g}813{_k}'+('' if _k=='PW' and _x=='2' else 'TR')+f'-{_x}'] = dict(pkg='D8' if _k=='D' else 'PW8',pins='COMP FB CS RC GND OUT VCC REF',m='11 V max',f=_dm,r=_on,rows=_r+'\n'+theta(5,_t,_n),
                equations=pwm_equations(dict(expr=f'f = {_c[0]}/(R*C) for the UCCx813-[{_c[1]}] (Hz, ohm, F); 10 to 200 kohm, 100 to 1000 pF'+('; the 49 % versions switch at half that rate' if _dm=='49 %' else ''),src='ds',loc=f'p. 12 eq. {1 if _rf==5 else 2}',check=f'100 kohm, 330 pF: {_c[0]}/3.3e-5 = {_c[2]} kHz (computed); the table gives {46 if _rf==5 else 31} kHz'),_rf/2,'p. 14 error amplifier','p. 19'),
                **({} if _x=='0' else dict(note='The vendor model is of the UCC2813-0; its comments say that the versions differ in the reference, the thresholds and the duty limit.')))
F['ucc2813-0'] = fam(family='UCC2813-0 to -5 and UCC3813-0 to -5',lib='SLUM512',libfile='uccx813-0.lib',lib_title='UCC2813-0 unencrypted PSpice transient model',locked=['SLUM068'],
 parts=_p13,equations={},summary=_s28,
 rows=f'''vin_V|4|//11|1|{_supply}
vin_abs_max_V|4|//12|1|VCC from a low-impedance source
tj_max_C|4|-55//150|1|absolute maximum junction temperature; the sheet recommends a range of ambient temperature only
clock_range_kHz|4|//1|1000|recommended oscillator frequency
ea_gain_dB|5|60/80/|1|open loop
ea_gbw_MHz|5|/2/|1|
ea_sink_mA|5|0.4//2.5|1|FB 2.7 V, COMP 1.1 V
ea_source_mA|5|0.2/0.5/0.8|1|FB 1.8 V; printed as negative currents
current_sense_threshold_mV|6|0.9/1/1.1|1000|CS, COMP 5 V
short_circuit_sense_mV|6|1.32/1.55/1.7|1000|CS; restarts with a soft start
current_sense_gain_V_V|6|1.1/1.65/1.8|1|COMP to CS
comp_offset_V|6|0.45/0.9/1.35|1|COMP to CS, VCS 0 V
leading_edge_blanking_ns|6|50/100/150|1|CS
gate_rise_ns|6|/41/70|1|1 nF
gate_fall_ns|6|/44/75|1|1 nF
soft_start_ms|6|/4/|1|COMP from 0.5 V to 1 V below REF
startup_current_uA|6|/0.1/0.23|1000|VCC below the start threshold
quiescent_uA|6|/0.5/1.2|1000|FB, CS and RC at 0 V
vcc_clamp_V|6|12/13.5/15|1|internal Zener diode, 10 mA''',
 model='''model_clock_discharge_ohm|125|switch that discharges the timing capacitor|.MODEL SSWITCH VSWITCH RON=125
model_clock_low_V|0.2|lower oscillator threshold|Vosc 20 gnd DC=200m
model_clock_high_V|2.45|upper oscillator threshold|Vrstosc 66 gnd DC=2.45
model_comp_offset_V|0.78|COMP to the PWM comparator|(V(comp)-0.78)*0.6
model_current_sense_gain_V_V|1.667|inverse of the factor 0.6 from COMP to CS|(V(comp)-0.78)*0.6 > 1|computed
model_current_sense_threshold_mV|1000|limit of the COMP signal at the PWM comparator|(V(comp)-0.78)*0.6 > 1 , 1
model_short_circuit_sense_mV|1500|overcurrent comparator|Vcsleb 64 0 DC=1.5
model_leading_edge_blanking_ns|100|CS|T1 3 0 2 0 Z0=1 TD=100n
model_gate_pullup_ohm|10|drain resistance of the upper switch|re:NMOS\\s+KP=1 .*RD=10\\b
model_quiescent_uA|500|running|(500u+I(VR2)) , 100u''',
 gaps=_gpwm+[('on_time_min_ns','no figure: the sheet says that the leading-edge blanking and the CS to OUT delay set it (p. 11)')],
 notes=['A part number with TR is the same part on a reel.'])
# LM2577 and LM2585: 52 and 100 kHz step-up and flyback converters with a 65 V NPN switch
_boost5 = 'COMP;FEEDBACK;GROUND;SWITCH;VIN'
_ndh = dict(pkg=None,pkgname='TO-220-5 (NDH0005D)',body=[10.16,14.99,4.57],nolands='through-hole package',pins=_boost5,landsloc='pin configuration drawing')
F['lm2577'] = fam(family='LM2577-ADJ (LM1577, LM2577 data sheet)',lock_note=NONE_LISTED,
 parts={'LM2577S-ADJ/NOPB':dict(pkg='KTT',pins=_boost5,rows='theta_ja_K_W|8|/37/|1|TO-263 on 1 in2 of copper\ntheta_ja_0p5in2_K_W|8|/50/|1|TO-263 on 0.5 in2 of copper\ntheta_ja_1p6in2_K_W|8|/32/|1|TO-263 on 1.6 in2 of copper or more'),
  'LM2577T-ADJ/NOPB':dict({k:v for k,v in _ndh.items() if k!='body'},pkgname='TO-220-5 (KC0005A, straight leads)',body=[16.51,10.67,4.83],nolands='through-hole package: pads 1.45 x 2 mm with 1.2 mm holes at 1.7 mm pitch (p. 37 KC0005A)',rows='theta_ja_K_W|8|/65/|1|TO-220\ntheta_jc_top_K_W|8|/2/|1|TO-220')},
 summary='3.5-40 V input, non-synchronous step-up (boost), flyback and forward converter with an integrated 3 A, 65 V NPN switch, 52 kHz fixed-frequency current mode, external compensation, soft start, 1.23 V reference',
 rows='''vin_V|3|3.5//40|1|operating supply voltage
vin_abs_max_V|3|//45|1|supply voltage
sw_abs_max_V|3|//65|1|output switch
switch_rating_V|3|//60|1|operating output switch voltage
tj_max_C|3|-40//125|1|operating junction temperature
tj_abs_max_C|3|//150|1|maximum junction temperature
quiescent_uA|7|/7.5/10|1000|switch off, 25 C; 14 mA max over temperature|note:the switch base drive adds to it: 25 mA typ at 2 A and full duty
uvlo_falling_V|7|2.70/2.90/3.10|1|undervoltage lockout, 25 C; 2.65 to 3.15 V over temperature|note:one threshold is given, without a hysteresis
clock_kHz|7|48/52/56|1|25 C; 42 to 62 kHz over temperature
reference_V|7|1.214/1.23/1.246|1|25 C; 1.206 to 1.254 V over temperature
fb_bias_nA|7|/100/300|1|25 C; 800 nA max over temperature
ea_gm_uS|7|2400/3700/4800|1|25 C; 1600 to 5800 uS over temperature
ea_gain_V_V|7|500/800/|1|1 Mohm at COMP, 25 C
ss_current_uA|8|2.5/5/7.5|1|25 C; 1.5 to 9.5 uA over temperature
duty_max_pct|8|93/95/|1|25 C; 90 % min over temperature
current_sense_gain_A_V|8|/12.5/|1|COMP to switch current
switch_vce_sat_V|8|/0.5/0.7|1|2 A, 25 C; 0.9 V max over temperature|note:NPN switch: a voltage drop, not a resistance
switch_leakage_uA|8|/10/300|1|65 V, 25 C
current_limit_A|8|3.7/4.3/5.3|1|25 C; 3 to 6 A over temperature|type:peak (switch)''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 52 kHz typ (48 to 56 kHz at 25 C); no setting pin','p. 7 oscillator frequency'),
  output_setting=dict(expr='V_OUT = 1.23 V*(1 + R1/R2) (R1 from V_OUT to FEEDBACK, R2 from FEEDBACK to ground)',src='ds',loc='p. 20 eq. 13',check=check_top(1.23,12,2))),
 gaps=[_noton,('vout_V','no output range in the sheet: the 60 V switch and the transformer set it')])
_v85 = {'3.3':(3.3,'output_V|5|3.17/3.3/3.43|1|VIN 4 to 12 V, load 0.3 to 1.2 A, 25 C; 3.14 to 3.46 V over temperature\nea_gm_uS|5|/1.193/|1000|\nea_gain_V_V|5|/260/|1|'),
 '5.0':(5,'output_V|6|4.8/5/5.2|1|VIN 4 to 12 V, load 0.3 to 1.1 A, 25 C\nea_gm_uS|6|/0.750/|1000|\nea_gain_V_V|6|/165/|1|'),
 '12':(12,'output_V|6|11.52/12/12.48|1|VIN 4 to 10 V, load 0.2 to 0.8 A, 25 C\nea_gm_uS|6|/0.328/|1000|\nea_gain_V_V|6|/70/|1|'),
 'ADJ':(None,'reference_V|7|1.208/1.23/1.252|1|25 C; 1.205 to 1.255 V over temperature\nfb_bias_nA|7|/125/425|1|25 C; 600 nA max over temperature\nea_gm_uS|7|/3.2/|1000|\nea_gain_V_V|7|/670/|1|')}
_p85 = {}
for _k,_v in _v85.items():
    _x = {} if _v[0] is None else dict(vout=_v[0])
    _p85[f'LM2585S-{_k}/NOPB'] = dict(_x,pkg='KTT',pins=_boost5,rows=_v[1]+'\ntheta_ja_K_W|5|/35/|1|TO-263 on 0.4896 in2 of 1 oz copper; 56 on 0.136 in2, 26 on 1.0064 in2\ntheta_jc_top_K_W|5|/2/|1|TO-263')
    _p85[f'LM2585T-{_k}/NOPB'] = dict(_x,**_ndh,rows=_v[1]+'\ntheta_ja_K_W|5|/65/|1|TO-220 upright, minimum copper; 45 with about 4 in2 of 1 oz copper around the leads\ntheta_jc_top_K_W|5|/2/|1|TO-220')
F['lm2585'] = fam(family='LM2585 (fixed 3.3, 5, 12 V and adjustable)',lock_note=NONE_LISTED,parts=_p85,
 summary='4-40 V input, non-synchronous step-up (boost), flyback and forward converter with an integrated 3 A, 65 V NPN switch, 100 kHz fixed-frequency current mode, external compensation, soft start, {out}',
 rows='''vin_V|4|4//40|1|supply voltage
vin_abs_max_V|4|-0.4//45|1|supply voltage
sw_abs_max_V|4|-0.4//65|1|switch
switch_rating_V|4|0//60|1|operating output switch voltage
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|//150|1|maximum junction temperature
quiescent_uA|8|/11/15.5|1000|switch off, 25 C; 16.5 mA max over temperature
uvlo_falling_V|8|3.05/3.3/3.75|1|undervoltage lockout, over temperature|note:one threshold is given, without a hysteresis
clock_kHz|8|85/100/115|1|25 C; 75 to 125 kHz over temperature
fault_clock_kHz|8|/25/|1|output shorted
ss_current_uA|8|8.0/11.0/17.0|1|25 C; 7 to 19 uA over temperature
duty_max_pct|8|93/98/|1|25 C; 90 % min over temperature
switch_vce_sat_V|8|/0.45/0.65|1|3 A, 25 C; 0.9 V max over temperature|note:NPN switch: a voltage drop, not a resistance
current_limit_A|8|3/4/7|1|over temperature|type:peak (switch)''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 100 kHz typ (85 to 115 kHz at 25 C); no setting pin','p. 8 oscillator frequency'),
  output_setting=dict(expr='Adjustable version: V_OUT = 1.23 V*(1 + R1/R2) (R1 from V_OUT to FEEDBACK, R2 from FEEDBACK to ground, 1 to 5 kohm). Fixed versions: FEEDBACK goes to V_OUT',src='ds',loc='p. 24 eq. 1',check=check_top(1.23,12,2))),
 gaps=[_noton,('reference_V','fixed output version: the divider is inside; the adjustable version has 1.23 V'),('vout_V','no output range in the sheet: the 60 V switch and the transformer set it')])

# LM2734 and LM2736: 20 and 18 V buck converters in SOT-23-6
def buck27(top,ref):
    return dict(expr=f'V_OUT = {ref:g} V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground, 10 kohm is a good value)',src='ds',loc=top,check=check_top(ref,3.3,10))
_c27 = {'X':('1.6 MHz','1.2/1.6/1.9','1000','85/92/','/2/','1.6'),'Y':('550 kHz','0.40/0.55/0.66','1000','90/96/','/1/','0.55')}
_r27 = lambda k:f'clock_kHz|5|{_c27[k][1]}|1000|{k} version, over temperature\nduty_max_pct|5|{_c27[k][3]}|1|{k} version, min over temperature\nduty_min_pct|5|{_c27[k][4]}|1|{k} version'
_s27 = 'non-synchronous (external Schottky) step-down converter with an integrated high-side switch, {f} fixed-frequency peak current mode, internal compensation and soft start, '
_e27 = lambda p:fixed('Fixed by the version: X 1.6 MHz (1.2 to 1.9), Y 550 kHz (400 to 660); no setting pin',f'p. {p} FSW')
F['lm2734'] = fam(family='LM2734X (1.6 MHz) and LM2734Y (550 kHz)',lib='SNVM835',lib_title='LM2734X PSpice transient model',libs={'Y':('SNVM837','LM2734Y PSpice transient model')},
 parts={'LM2734XMK/NOPB':dict(pkg='DDC',pins='BOOST GND FB EN VIN SW',f='1.6 MHz',rows=_r27('X'),model='model_clock_kHz|1630|period 613.5 ns|re:VCLK CLK GND PULSE .* 6.135E-7|computed'),
  'LM2734YMK/NOPB':dict(pkg='DDC',pins='BOOST GND FB EN VIN SW',f='550 kHz',lib='Y',rows=_r27('Y'),model='model_clock_kHz|531.9|period 1.88 us|re:VCLK CLK GND PULSE .* 1.88U|computed')},
 summary='3-20 V input, 1 A '+_s27+'0.8 V reference',
 rows='''tsd_C|9|/165/|1|junction temperature|text
on_time_min_ns|1|/13/|1|on times as low as this, says the text; no row in the table|text
vin_V|4|3//20|1|recommended operating conditions
vin_abs_max_V|4|-0.5//24|1|VIN
sw_abs_max_V|4|-0.5//24|1|SW
tj_max_C|4|-40//125|1|junction temperature
tj_abs_max_C|4|//150|1|junction temperature
reference_V|5|0.784/0.800/0.816|1|FB, over temperature
fb_bias_nA|5|/10/250|1|
uvlo_rising_V|5|/2.74/2.9|1|VIN rising
uvlo_falling_V|5|2/2.3/|1|VIN falling
switch_high_side_mohm|5|/300/600|1|BOOST to SW 3 V
current_limit_A|5|1.2/1.7/2.5|1|BOOST to SW 3 V|type:peak (high side)
quiescent_uA|5|/1.5/2.5|1000|switching
shutdown_uA|5|/30/|0.001|EN 0 V
en_high_V|5|1.8//|1|EN rising
en_low_V|5|//0.4|1|EN falling
'''+theta(4,'158.1 46.5 29.5 0.8 29.2'),
 model='''model_reference_V|0.8|reference|VREF 3 GND DC = 0.8
model_uvlo_rising_V|2.74|threshold 2.52 V plus hysteresis 0.22 V|.MODEL _UVLO vswitch VT=2.52 VH=0.22|computed
model_uvlo_falling_V|2.3|threshold 2.52 V less hysteresis 0.22 V|.MODEL _UVLO vswitch VT=2.52 VH=0.22|computed''',
 equations=dict(clock_setting=_e27(5),output_setting=buck27('p. 18 output voltage',.8)),gaps=[])
F['lm2736'] = fam(family='LM2736X (1.6 MHz) and LM2736Y (550 kHz)',lock_note=NONE_LISTED,
 parts={f'LM2736{k}MK/NOPB':dict(pkg='DDC',pins='BOOST GND FB EN VIN SW',f=_c27[k][0],rows=_r27(k)) for k in 'XY'},
 summary='3-18 V input, 750 mA '+_s27+'1.25 V reference',
 rows='''tsd_C|9|/165/|1|junction temperature|text
on_time_min_ns|1|/13/|1|on times as low as this, says the text; no row in the table|text
vin_V|4|3//18|1|recommended operating conditions
vin_abs_max_V|4|-0.5//22|1|VIN
sw_abs_max_V|4|-0.5//22|1|SW
tj_max_C|4|-40//125|1|junction temperature
tj_abs_max_C|4|//150|1|junction temperature
reference_V|5|1.225/1.250/1.275|1|FB, over temperature
fb_bias_nA|5|/10/250|1|
uvlo_rising_V|5|/2.74/2.9|1|VIN rising
uvlo_falling_V|5|2/2.3/|1|VIN falling
switch_high_side_mohm|5|/350/650|1|BOOST to SW 3 V
current_limit_A|5|1/1.5/2.3|1|BOOST to SW 3 V|type:peak (high side)
quiescent_uA|5|/1.5/2.5|1000|switching
shutdown_uA|5|/30/|0.001|EN 0 V
en_high_V|5|1.8//|1|EN rising
en_low_V|5|//0.4|1|EN falling
'''+theta(4,'158.1 46.5 29.5 0.8 29.2')+'\ntheta_ja_K_W|4|/158.1/|1|3 in x 3 in, 4 layers, 2 oz copper, still air; 204 on 2 layers of 1 oz copper',
 equations=dict(clock_setting=_e27(5),output_setting=buck27('p. 16 eq. 25',1.25)),gaps=[])

# LM2731, LM2733 and LM2735: boost converters with an integrated FET
_e31 = lambda p,hz,y:fixed(f'Fixed by the version: X 1.6 MHz ({hz}), Y {y}; no setting pin',f'p. {p} switching frequency')
def boost27(loc,vout):
    return dict(expr='V_OUT = 1.23 V*(1 + R1/R2), R2 13.3 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc=loc,check=check_top(1.23,vout,13.3))
_m31 = '''model_clock_kHz|{f}|period {t}|VCH Clk_Clk Gnd PULSE 0 5 0 .001U .001U {p}|computed
model_duty_max_pct|{g}|{d}|VMAX_DUTY MAXDUTY 0 PULSE 5 0 0 .001U .001U {q}|computed'''
_vout31 = ('vout_V','no output range as one row in the sheet: the switch rating sets it')
F['lm2731'] = fam(family='LM2731X (1.6 MHz) and LM2731Y (600 kHz)',lib='SNVM883',lib_title='LM2731X PSpice transient model',libs={'Y':('SNVM882','LM2731Y PSpice transient model')},
 parts={'LM2731XMF/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',f='1.6 MHz',rows='clock_kHz|6|1/1.6/1.85|1000|X version; limits over temperature\nduty_max_pct|6|78/86/|1|X version; min over temperature\nquiescent_switching_mA|6|/2/|1|X version, 25 C',model=_m31.format(f=1600,t="625 ns",p="3.125E-9 6.25E-7",g=86,d="537.5 ns of 625 ns",q="537.5E-9 625E-9")),
  'LM2731YMF/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',f='600 kHz',lib='Y',rows='clock_kHz|6|0.4/0.6/0.8|1000|Y version; limits over temperature\nduty_max_pct|6|88/93/|1|Y version; min over temperature\nquiescent_switching_mA|6|/1/2|1|Y version; max over temperature',model=_m31.format(f=599.9,g=93,t='1.667 us',p='0.008335E-6 1.667E-6',d='1.5503 us of 1.667 us',q='1.55031E-6 1.667E-6'))},
 summary='2.7-14 V input, up to 20 V output non-synchronous (external Schottky) step-up (boost) converter with an integrated 0.26 ohm, 22 V switch, {f} fixed-frequency peak current mode, 1.23 V reference, internal compensation',
 rows='''tsd_C|12|/160/|1|junction temperature|text
vin_V|4|2.7//14|1|input supply voltage
vin_abs_max_V|3|-0.4//14.5|1|input supply
sw_abs_max_V|3|-0.4//22|1|SW
switch_rating_V|4|3//20|1|recommended SW voltage
tj_max_C|4|-40//125|1|junction temperature
current_limit_A|5|1.4/2/|1|min over temperature; 1.8 A min at 25 C|type:peak (switch)
switch_low_side_mohm|5|/260/400|1|100 mA, VIN 5 V, 25 C; 500 mohm max over temperature
switch_low_side_vin3v3_mohm|5|/300/450|1|100 mA, VIN 3.3 V, 25 C; 550 mohm max over temperature
en_high_V|5|1.5//|1|SHDN, device on
en_low_V|5|//0.5|1|SHDN, device off
reference_V|5|1.205/1.23/1.255|1|VIN 3 V, limits over temperature
fb_bias_nA|5|/60/500|1|max over temperature
quiescent_uA|6|/400/500|1|not switching, max over temperature
shutdown_uA|6|/0.024/1|1|SHDN 0 V
'''+theta(4,'209.9 122 38.4 12.8 37.5'),
 model='model_switch_low_side_mohm|260|power switch|re:S_VSWITCH_1 VSWITCH \\(RON=260m',
 equations=dict(clock_setting=_e31(6,'1 to 1.85','600 kHz (400 to 800)'),output_setting=boost27('p. 14 eq. 2',12)),gaps=[_noton,_vout31])
F['lm2733'] = fam(family='LM2733X (1.6 MHz) and LM2733Y (600 kHz)',lock_note=NONE_LISTED,
 parts={'LM2733XMF/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',f='1.6 MHz',rows='clock_kHz|5|1.15/1.6/1.85|1000|X version; limits over temperature\nduty_max_pct|5|87/93/|1|X version; min over temperature\nquiescent_switching_mA|4|/2.1/3|1|X version; max over temperature'),
  'LM2733YMF/NOPB':dict(pkg='DBV5',pins='SW GND FB SHDN VIN',f='600 kHz',rows='clock_kHz|5|0.4/0.6/0.8|1000|Y version; limits over temperature\nduty_max_pct|5|93/96/|1|Y version; min over temperature\nquiescent_switching_mA|4|/1.1/2|1|Y version; max over temperature')},
 summary='2.7-14 V input, non-synchronous (external Schottky) step-up (boost) converter with an integrated 0.5 ohm, 40 V switch, {f} fixed-frequency peak current mode, 1.23 V reference, internal compensation',
 rows='''vin_V|4|2.7//14|1|input supply voltage
vin_abs_max_V|3|-0.4//14.5|1|input supply
sw_abs_max_V|3|-0.4//40|1|SW
tj_max_C|4|-40//125|1|junction temperature
current_limit_A|4|1/1.5/|1||type:peak (switch)
switch_low_side_mohm|4|/500/650|1|100 mA
en_high_V|4|1.5//|1|SHDN, device on
en_low_V|4|//0.50|1|SHDN, device off
reference_V|4|1.205/1.23/1.255|1|VIN 3 V, limits over temperature
fb_bias_nA|4|/60/|1|
quiescent_uA|4|/400/500|1|not switching, max over temperature
shutdown_uA|4|/0.024/1|1|SHDN 0 V
'''+theta(4,'210 122 38.4 12.8 37.5'),
 equations=dict(clock_setting=_e31(5,'1.15 to 1.85','600 kHz (400 to 800)'),output_setting=boost27('p. 13 eq. 2',12)),gaps=[_noton,_vout31])
PACKAGE['DGN'] = ('DGN0008A','VSSOP-8 with pad (DGN0008A)',[3,3,1.1],dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 4.4 0.65 2 3')
PACKAGE['NGG'] = ('NGG0006A','WSON-6 (NGG0006A)',[3,3,.8],dual(6,2.8,.95,.6,.35,pad=(1.6,2.1)),'')
DRAWN['NGG0006A'] = {'lm2735':57}
DRAWN['KTT0005B'] |= {'lm2577':39,'lm2585':40}
_k35 = {'MF':(dict(pkg='DBV5',pins='SW GND FB EN VIN'),'1.23/1.255/1.28','164.2 115.3 27 12.8 26.5','170/330'),
 'MY':(dict(pkg='DGN',pins='NC PGND VIN EN FB AGND SW NC EP'),'1.22/1.255/1.29','59 51.2 35.8 2.7 35.6','170/330'),
 'SD':(dict(pkg='NGG',pins='PGND VIN EN FB AGND SW EP'),'1.225/1.255/1.285','54.9 50.9 29.3 0.7 29.4','190/350')}
_v35 = {'X':('1.6 MHz','1200/1600/2000','88/96/','/5/','7/11',{},'model_clock_kHz|1600|period 625 ns|re:VCLK CLK GND PULSE .* 0.625U|computed'),
 'Y':('520 kHz','360/520/680','91/99/','/2/','3.4/7',dict(lib='Y'),'model_clock_kHz|520|period 1.923 us|re:VCLK CLK GND PULSE .* 1.923U|computed')}
_p35 = {}
for _v,(_f,_ck,_dx,_dn,_iq,_l,_md) in _v35.items():
    for _k,(_x,_rf,_t,_rn) in _k35.items():
        _p35[f'LM2735{_v}{_k}/NOPB'] = dict(_x,**_l,f=_f,model=_md,rows=f'reference_V|5|{_rf}|1|TJ -40 to 125 C, this package\nclock_kHz|5|{_ck}|1|{_v} version, limits over temperature\nduty_max_pct|5|{_dx}|1|{_v} version, min over temperature\nduty_min_pct|5|{_dn}|1|{_v} version\nswitch_low_side_mohm|5|/{_rn}|1|this package, max over temperature\nquiescent_uA|5|/{_iq}|1000|switching, {_v} version, max over temperature\n'
            +theta(4,_t,'3 in x 3 in, 4 layers, 2 oz copper')+'\n'+'\n'.join(theta(4,_t).split('\n')[2:])+({'MF':'','MY':'\ntheta_jc_bot_K_W|4|/7.3/|1|','SD':'\ntheta_jc_bot_K_W|4|/9.3/|1|'}[_k]))
F['lm2735'] = fam(family='LM2735X (1.6 MHz) and LM2735Y (520 kHz)',lib='SNVM838',lib_title='LM2735X PSpice transient model',libs={'Y':('SNVM840','LM2735Y PSpice transient model')},
 parts=_p35,summary='2.7-5.5 V input, 3-24 V output non-synchronous (external Schottky) step-up (boost) and SEPIC converter with an integrated 0.17 ohm switch, {f} fixed-frequency peak current mode, 1.255 V reference, internal compensation and soft start',
 rows='''vin_V|4|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.5//7|1|VIN
sw_abs_max_V|4|-0.5//26.5|1|SW
switch_rating_V|4|3//24|1|recommended SW voltage
tj_max_C|4|-40//125|1|junction temperature
tj_abs_max_C|4|//150|1|junction temperature
fb_bias_nA|5|/0.1/1|1000|max over temperature
current_limit_A|5|2.1/3/|1|min over temperature|type:peak (switch)
soft_start_ms|5|/4/|1|
shutdown_uA|5|/80/|0.001|EN 0 V
uvlo_rising_V|5|/2.3/2.65|1|VIN rising, max over temperature
uvlo_falling_V|5|1.7/1.9/|1|VIN falling, min over temperature
en_high_V|6|1.8//|1|
en_low_V|6|//0.4|1|
tsd_C|6|/160/|1|
tsd_hysteresis_C|6|/10/|1|''',
 model='''model_reference_V|1.255|reference|VREF NODE4 GND DC=1.255
model_switch_low_side_mohm|170|power switch|re:RON=170.00M''',
 equations=dict(clock_setting=fixed('Fixed by the version: X 1.6 MHz (1.2 to 2), Y 520 kHz (360 to 680); no setting pin','p. 5 FSW'),
  output_setting=dict(expr='V_OUT = 1.255 V*(1 + R2/R1) (R2 from V_OUT to FB, R1 from FB to ground)',src='ds',loc='p. 17 setting the output voltage',check=check_top(1.255,12,10,'R2','R1'))),
 gaps=[('on_time_min_ns','the sheet gives a minimum duty cycle and no time, see duty_min_pct'),_vout31])

# LM2841 and LM2842: 42 V buck converters in SOT-23-6
_v41 = {'X':('550 kHz','clock_kHz|5|325/550/750|1|X version, VFB 0.5 V; limits over temperature|note:140 kHz typ at VFB 0 V\nduty_max_pct|5|88/94/|1|X version; min over temperature\noff_time_min_ns|5|/110/370|1|X version; max over temperature','model_clock_kHz|550|period 1.818 us|VCLOCK CLOCK 0 PULSE 0 5 0 1N 1N 1.818181818181818E-8 1.818181818181818E-6|computed\nmodel_duty_max_pct|93|1.6909 us of 1.818 us|re:VCLOCK2 Dmax 0 PULSE 0 5 1.6909|computed'),
 'Y':('1.25 MHz','clock_kHz|5|0.95/1.25/1.5|1000|Y version, VFB 0.5 V; limits over temperature|note:350 kHz typ at VFB 0 V\nduty_max_pct|5|81/87/|1|Y version; min over temperature\noff_time_min_ns|5|/104/200|1|Y version; max over temperature','model_clock_kHz|1250|period 800 ns|VCLOCK CLOCK 0 PULSE 0 5 0 1N 1N 8.0E-9 8.0E-7|computed\nmodel_duty_max_pct|93|744 ns of 800 ns|VCLOCK2 Dmax 0 PULSE 0 5 7.44E-7|computed')}
_i41 = {'1':('300 mA','current_limit_A|5|/525/900|0.001|0 % duty cycle, max over temperature|type:peak (high side) ; note:lower at high duty cycle or below 6 V input','model_current_limit_A|0.525|switch current|IF(I(VIL1) > 0.525 , 0 , 5)',{'X':dict(),'Y':dict(lib='1Y')}),
 '2':('600 mA','current_limit_A|5|/1.15/1.7|1|0 % duty cycle, max over temperature|type:peak (high side) ; note:lower at high duty cycle or below 6 V input','model_current_limit_A|1.15|switch current|IF(I(VIL1) > 1.15 , 0 , 5)',{'X':dict(lib='2X'),'Y':dict(lib='2Y')})}
F['lm2841'] = fam(family='LM2841 (300 mA) and LM2842 (600 mA), X 550 kHz and Y 1.25 MHz',lib='SNVM859',lib_title='LM2841X PSpice transient model',
 libs={'1Y':('SNVM856','LM2841Y PSpice transient model'),'2X':('SNVM906','LM2842X PSpice transient model'),'2Y':('SNVM907','LM2842Y PSpice transient model')},
 parts={f'LM284{n}{k}MK-ADJL/NOPB':dict(i[3][k],pkg='DDC',pins='CB GND FB SHDN VIN SW',m=i[0],f=_v41[k][0],rows=i[1]+'\n'+_v41[k][1],model=i[2]+'\n'+_v41[k][2]) for n,i in _i41.items() for k in 'XY'},
 summary='4.5-42 V input, {m} non-synchronous (external Schottky) step-down converter with an integrated 0.9 ohm high-side switch, {f} fixed-frequency peak current mode, 0.765 V reference, internal compensation and soft start',
 rows='''vin_V|4|4.5//42|1|recommended operating conditions
vin_abs_max_V|4|-0.3//45|1|VIN
sw_abs_max_V|4|-0.3//45|1|SW
tj_max_C|4|-40//125|1|operating junction temperature
tj_abs_max_C|4|//150|1|maximum junction temperature
theta_ja_K_W|4|/121/|1|4 layers, JEDEC board, simulated
theta_jc_top_K_W|4|/94/|1|4 layers, JEDEC board, simulated
quiescent_uA|5|/1.3/1.75|1000|on, not switching, max over temperature; 1.35 mA typ switching without load
switch_high_side_mohm|5|/0.9/1.6|1000|with the bond wires, max over temperature
fb_bias_nA|5|/0.1/1|1000|max over temperature
reference_V|5|0.747/0.765/0.782|1|limits over temperature
on_time_min_ns|5|/100/150|1|max over temperature|note:by design and simulation
uvlo_rising_V|6|/3.7/4.4|1|max over temperature
uvlo_falling_V|6|3.25/3.5/|1|min over temperature
en_high_V|6|2.3//|1|SHDN, device on, over temperature
en_low_V|6|//0.3|1|SHDN, device off, over temperature''',
 model='model_reference_V|0.765|at the nominal temperature|re:0\\.765 \\+ ?\\(V\\(TEMP ?\\)/52\\.5\\)',
 equations=dict(clock_setting=fixed('Fixed by the version: X 550 kHz (325 to 750), Y 1.25 MHz (0.95 to 1.5); no setting pin. It falls with the feedback voltage in overload','p. 5 fSW'),
  output_setting=dict(expr='V_OUT = 0.765 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to ground, 100 ohm to 10 kohm)',src='ds',loc='p. 12 eq. 3',check=check_top(.765,3.3,10))))

# LM22676: 3 A, 42 V, 500 kHz
PACKAGE['NDR'] = ('NDR0007A','TO-263-7 thin (NDR0007A)',[10.16,9.85,2.25],[*[[str(i+1),-5.58,round(-3.81+1.27*i,4),2.41,.91] for i in range(7)],['8',3.61,0,6.35,5.59]],'')
DRAWN['NDR0007A'] = {'lm22676':30}
_k76 = {'MR':(dict(pkg='DDA8',pins='BOOT NC NC FB EN GND VIN SW EP'),'theta_ja_K_W|4|/60/|1|HSOIC-8 with pad, board not stated in the sheet\nswitch_high_side_mohm|5|/0.10/0.16|1000|this package, 25 C; 0.2 ohm max over temperature'),
 'TJ':(dict(pkg='NDR',pins='SW VIN BOOT GND NC FB EN EP'),'theta_ja_K_W|4|/22/|1|TO-263-7 thin, board not stated in the sheet\nswitch_high_side_mohm|5|/0.12/0.16|1000|this package, 25 C; 0.22 ohm max over temperature')}
_p76 = {}
for _k,(_x,_r) in _k76.items():
    _p76[f'LM22676{_k}-ADJ/NOPB'] = dict(_x,rows=_r+'\nreference_V|5|1.266/1.285/1.304|1|VIN 4.7 to 42 V, 25 C; 1.259 to 1.311 V over temperature\nfb_bias_nA|5|/230/|1|VFB 1.3 V')
    _p76[f'LM22676{_k}-5.0/NOPB'] = dict(_x,vout=5,lib='5',rows=_r+'\noutput_V|5|4.925/5/5.075|1|FB, VIN 8 to 42 V, 25 C; 4.9 to 5.1 V over temperature')
F['lm22676'] = fam(family='LM22676 (fixed 5 V and adjustable)',lib='SNVM884',lib_title='LM22676-ADJ PSpice transient model',libs={'5':('SNVM819','LM22676-5.0 PSpice transient model')},locked=['SNVM314','SNVM183'],
 parts=_p76,summary='4.5-42 V input, 3 A non-synchronous (external Schottky) step-down converter with an integrated 0.1 ohm high-side switch, 500 kHz fixed-frequency voltage mode with input feed-forward and internal compensation, {out}, enable',
 rows='''vin_V|4|4.5//42|1|recommended operating conditions
vin_abs_max_V|4|//43|1|VIN to GND
sw_abs_max_V|4|-5//|1|SW to GND, DC; -10 V for pulses up to 50 ns; the upper limit is VIN
tj_max_C|4|-40//125|1|junction temperature
tj_abs_max_C|4|//150|1|junction temperature
quiescent_uA|5|/3.4/6|1000|VFB 5 V, max over temperature
shutdown_uA|5|/25/40|1|EN 0 V
current_limit_A|5|3.4/4.2/5.3|1|25 C; 3.35 to 5.5 A over temperature|type:peak (high side)
clock_kHz|5|400/500/600|1|limits over temperature
off_time_min_ns|5|100/200/300|1|limits over temperature
on_time_min_ns|5|/100/|1|
en_falling_V|5|1.3/1.6/1.9|1|limits over temperature
en_hysteresis_V|5|/0.6/|1|
tsd_C|5|/150/|1|''',
 model='''model_reference_V|1.285|reference|VBG BG GND DC=1.285
model_current_limit_A|4.2|switch current|VCL 17 Gnd DC=4.2
model_pwm_delay_ns|30|PWM comparator|XPWMCOMP Ramp 6 RESET COMPWDEL PARAMS: TD=30n''',
 equations=dict(clock_setting=fixed('Fixed internal oscillator, 500 kHz typ (400 to 600 kHz); no setting pin','p. 5 oscillator frequency'),
  output_setting=dict(expr='Adjustable version: V_OUT = 1.285 V*(1 + RFBT/RFBB) (RFBT from V_OUT to FB, RFBB from FB to ground, about 1 kohm). Fixed version: FB goes to V_OUT',src='ds',loc='p. 13 eq. 10',check=check_top(1.285,3.3,1,'RFBT','RFBB'))),
 gaps=[('reference_V','fixed output version: the divider of 7.38 and 2.55 kohm is inside (p. 13)')])
# LM22670 and LM22679: the LM22676 with a clock pin, and with 5 A and an adjustable limit
for _n,_iout,_pages in (('lm22670','3 A',(16,36)),('lm22679','5 A',(14,29))):
    _b = F['lm22676']; _M = _n.upper(); _q = {}
    DRAWN['NDR0007A'][_n] = _pages[1]
    for _m,_x in _b['parts'].items():
        if _n=='lm22679' and 'MR-' in _m:
            continue
        _x = dict(_x)
        _x['pins'] = {'MR':'BOOT NC RT/SYNC FB EN GND VIN SW EP','TJ':'SW VIN BOOT GND RT/SYNC FB EN EP'}[_m[7:9]] if _n=='lm22670' else 'SW VIN BOOT GND IADJ FB SS EP'
        if _n=='lm22679':
            _x['rows'] = _x['rows'].replace('/0.12/0.16|1000|this package, 25 C; 0.22 ohm','/0.10/0.14|1000|25 C; 0.2 ohm')
        _q[_m.replace('LM22676',_M)] = _x
    _j = '; 20 to 30 by the copper area'
    for _x in _q.values():
        _x['rows'] = _x['rows'].replace('|1|HSOIC-8 with pad, board not stated in the sheet','|1|HSOIC-8 with pad on 1 in2 of copper; 42 to 115 by the copper area').replace('|1|TO-263-7 thin, board not stated in the sheet','|1|TO-263-7 thin on 1 in2 of copper'+_j)
    F[_n] = {**_b,'family':f'{_M} (fixed 5 V and adjustable)','parts':_q}
F['lm22670'] |= dict(lib='SNVM809',lib_title='LM22670-ADJ PSpice transient model',libs={'5':('SNVM810','LM22670-5.0 PSpice transient model')},locked=['SNVM231','SNVM151'],
 summary=F['lm22676']['summary'].replace('500 kHz fixed-frequency voltage mode','500 kHz (200 kHz to 1 MHz by a resistor, synchronizable) voltage mode'),
 rows=F['lm22676']['rows'].replace('limits over temperature\noff_time','RT/SYNC open, limits over temperature\noff_time')+'\nsync_range_kHz|5|//1|1000|external clock at RT/SYNC, which has to be above the internal frequency',
 literal=dict(clock_range_kHz=dict(min=200,max=1000,cond='RT/SYNC resistor of 200 to 25 kohm, about +/-25 %',src='ds',loc='p. 10 text',method='text')),
 equations={**F['lm22676']['equations'],'clock_setting':dict(expr='RT/SYNC open: 500 kHz typ. A resistor of 25 to 200 kohm from RT/SYNC to ground sets 1 MHz to 200 kHz by the curve of Fig. 12, about +/-25 %; no formula in the sheet',src='ds',loc='p. 10 switching frequency adjustment',method='graph',check='the text gives 25 kohm for 1 MHz and 200 kohm for 200 kHz: f*R is 25 and 40 GHz ohm, so the curve is no plain 1/R')},
 notes=['The LM22670MR has the resistor pin at 3, the LM22670TJ at 5.'])
F['lm22670']['equations']['output_setting'] = {**F['lm22676']['equations']['output_setting'],'loc':'p. 16 output voltage divider selection'}
F['lm22670']['gaps'] = [('reference_V','fixed output version: the divider of 7.38 and 2.55 kohm is inside (p. 16)')]
F['lm22679'] |= dict(lib='SNVM828',lib_title='LM22679-ADJ PSpice transient model',libs={'5':('SNVM891','LM22679-5.0 PSpice transient model')},locked=['SNVM283','SNVM137'],
 summary=F['lm22676']['summary'].replace('3 A','5 A').replace(', enable',', adjustable current limit and soft start'),
 rows='\n'.join(r for r in F['lm22676']['rows'].split('\n') if r.split('|')[0] not in ('shutdown_uA','en_falling_V','en_hysteresis_V')).replace('3.4/4.2/5.3|1|25 C; 3.35 to 5.5 A over temperature','6.0/7.1/8.4|1|IADJ open, 25 C; 5.75 to 8.75 A over temperature')
  +'\nss_current_uA|5|30/50/70|1|limits over temperature\nsoft_start_us|9|/500/|1|SS open; about 26000 s/F x C_SS with 0.1 to 1 uF|text\niadj_reference_V|5|0.65/0.8/0.9|1|limits over temperature',
 model=F['lm22676']['model'].replace('model_current_limit_A|4.2|switch current|VCL 17 Gnd DC=4.2','model_current_limit_A|7.1|switch current, IADJ open|VCL 17 Gnd DC=7.1'),
 equations={**F['lm22676']['equations'],'output_setting':{**F['lm22676']['equations']['output_setting'],'loc':'p. 14 output voltage divider selection'},
  'current_limit_setting':dict(expr='IADJ open: 7.1 A typ. A resistor from IADJ to ground (0.8 V on the pin) lowers it by the curve of Fig. 7-3, +35/-25 %; no formula in the sheet',src='ds',loc='p. 12 current limit adjustment',method='graph',check='open pin: 7.1 A as in the table on p. 5')},
 gaps=[('reference_V','fixed output version: the divider of 7.38 and 2.55 kohm is inside (p. 14)'),('shutdown_uA','no enable pin'),('uvlo_rising_V','not in the electrical table')])

# LMR50410: the 700 kHz, 1.0 V member of the LMR544xx line
_m504 = '''model_reference_V|1|reference|vref=1.0
model_ea_gm_uS|10|error amplifier|eagain=10u
model_comp_rc_kohm|1060|in series with model_comp_cc_pF|rcomp=1060k
model_comp_cc_pF|25|in series with model_comp_rc_kohm|ccomp=25p
model_clock_kHz|700|oscillator|{f}
model_current_limit_A|{pk}|imaxpk: peak at the largest COMP voltage|imaxpk={pk}
model_current_limit_valley_A|{vy}|imaxvy|imaxvy={vy}
model_current_min_A|0.3|iminpk: smallest peak current|iminpk=0.3
model_switch_high_side_mohm|{hs}|high-side switch|rdshs={hs}m
model_switch_low_side_mohm|{ls}|low-side switch|rdsls={ls}m'''
F['lmr50410'] = {**F['lmr54406'],**dict(family='LMR50410X (light-load PFM) and LMR50410XF (forced PWM)',lib='SLUM724',lib_title='LMR50410X PSpice transient model',libs={'F':('SLUM771','LMR50410XF PSpice transient model')},locked=[],
 parts={'LMR50410XDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',f='pulse skipping at light load',rows='',model=_m504.format(f='freq=700k',pk='1.8',vy='1.3',hs=550,ls=285)),
  'LMR50410XFDBVR':dict(pkg='DBV6',pins='CB GND FB EN VIN SW',f='forced PWM',lib='F',droprows=['quiescent_uA'],rows='current_limit_negative_A|5|/0.6/|1|magnitude, current sinking into the low side, forced PWM version; printed as negative',model=_m504.format(f='frequency=0.7meg',pk='1.6',vy='1.1',hs=450,ls=240))},
 summary='4-36 V input, 1 A synchronous step-down converter with integrated 450/240 mohm switches, 700 kHz fixed-frequency peak current mode, {f}, 1.0 V reference, internal compensation and soft start',
 rows='''vin_V|4|4//36|1|recommended operating conditions
vin_abs_max_V|4|-0.3//38|1|VIN
vout_V|4|1//28|1|recommended operating conditions
iout_max_A|4|0//1|1|recommended operating conditions
tj_max_C|5|-40//150|1|the range the electrical limits hold over; the recommended operating table gives none
tj_abs_max_C|4|-40//150|1|junction temperature
theta_ja_K_W|4|/173/|1|JEDEC board; about 80 on a two-layer board
theta_jc_top_K_W|4|/116/|1|JEDEC board
theta_jb_K_W|4|/31/|1|JEDEC board
psi_jt_K_W|4|/20/|1|JEDEC board
psi_jb_K_W|5|/30/|1|JEDEC board
uvlo_rising_V|5|3.55/3.75/4|1|VIN rising
uvlo_falling_V|5|3.25/3.45/3.65|1|VIN falling
quiescent_uA|5|/80/120|1|PFM version, EN 3.3 V, VFB 1.1 V, not switching
shutdown_uA|5|/3/10|1|EN 0 V
en_rising_V|5|1.1/1.23/1.36|1|EN rising
en_falling_V|5|0.95/1.1/1.22|1|EN falling
reference_V|5|0.99/1/1.01|1|feedback voltage
fb_leakage_nA|5|/0.2/|1|FB 1.2 V
current_limit_A|5|1.25/1.6/1.9|1|VIN 12 V|type:peak (high side)
current_limit_valley_A|5|0.9/1.1/1.3|1|VIN 12 V|type:valley (low side)
switch_high_side_mohm|5|/450/|1|TJ 25 C, VIN 12 V
switch_low_side_mohm|5|/240/|1|TJ 25 C, VIN 12 V
tsd_C|5|/170/|1|junction temperature rising
clock_kHz|6|600/700/800|1|
on_time_min_ns|6|/60/|1|IOUT 1 A
off_time_min_ns|6|/110/|1|IOUT 1 A
on_time_max_us|6|/7.5/|1|
soft_start_ms|6|/1.8/|1|internal
hiccup_off_ms|6|/135/|1|time between the hiccup bursts''',
 equations=dict(clock_setting=fixed('Fixed 700 kHz (600 to 800), no setting pin','p. 6 internal oscillator frequency'),
  output_setting=dict(expr='V_OUT = 1.0 V*(1 + R_FBT/R_FBB) (R_FBT from V_OUT to FB, 10 to 100 kohm; R_FBB from FB to ground)',src='ds',loc='p. 18 eq. 7',check=check_top(1.0,5,22.1,'R_FBT','R_FBB')+'; the sheet has 88.4 kohm')),
 gaps=[('quiescent_uA','the sheet gives it for the PFM version only')],ext='')}

# TPS62150, TPS62160 and TPS62170: 17 V DCS-Control converters of 1, 1 and 0.5 A
PACKAGE['DSG'] = ('DSG0008A','WSON-8 (DSG0008A)',[2,2,.8],dual(8,1.9,.5,.5,.25,pad=(.9,1.6)),'0.5 0.25 1.9 0.9 1.6')
_dcs = 'V_OUT = 0.8 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to AGND, up to 400 kohm); VOS senses the output. Fixed versions: FB open or to AGND, better to AGND'
def dcs17(name,iout,pages,lim,valley,m):
    a,e = pages['abs'],pages['el']
    parts = {}
    for i,v in enumerate((None,1.8,3.3,5.0)):
        parts[f'{name}{i}DSGR'] = dict(**({} if v is None else dict(vout=v)),pkg='DSG',pins='PGND VIN EN AGND FB VOS SW PG EP',
            rows='' if v else f'vout_V|{e}|0.9//6.0|1|adjustable range, VIN above VOUT\nreference_V|{e}|/0.8/|1|FB; the initial accuracy is +/-3 % in PWM\nfb_leakage_nA|{e}|/5/400|1|VFB 1.2 V')
    return dict(family=f'{name}0 (adjustable) and {name}1, {name}2, {name}3 (1.8, 3.3 and 5 V)',parts=parts,
     summary='3-17 V input, '+iout+' synchronous step-down converter with integrated 300/120 mohm switches, 2.25 MHz DCS-Control (constant on time with direct output sensing) with power save mode and 100 % duty cycle, {out}, internal soft start, power good',
     rows=f'''vin_V|{a}|3//17|1|recommended operating conditions
vin_abs_max_V|{a}|-0.3//20|1|VIN
sw_abs_max_V|{a}|-2//24.5|1|SW, AC, less than 10 ns while switching; DC -0.3 V to VIN + 0.3 V
tj_max_C|{a}|-40//125|1|recommended operating conditions
tj_abs_max_C|{a}|-40//150|1|operating junction temperature
quiescent_uA|{e}|/17/30|1|no load, not switching; 25 uA max at TJ -40 to 85 C
shutdown_uA|{e}|/1.5/25|1|EN low; 4 uA max at TJ -40 to 85 C
uvlo_falling_V|{e}|2.6/2.7/2.82|1|VIN falling
uvlo_hysteresis_mV|{e}|/180/|1|
tsd_C|{e}|/160/|1|junction temperature rising
tsd_hysteresis_C|{e}|/20/|1|
en_high_V|{e}|0.9//|1|guaranteed high level; 0.6 V typ
en_low_V|{e}|//0.3|1|guaranteed low level; 0.56 V typ
switch_high_side_mohm|{e}|/300/600|1|VIN 6 V or more
switch_high_side_low_vin_mohm|{e}|/430/|1|VIN 3 V
switch_low_side_mohm|{e}|/120/200|1|VIN 6 V or more
switch_low_side_low_vin_mohm|{e}|/165/|1|VIN 3 V
current_limit_A|{e}|{lim}|1|VIN 12 V, TJ 25 C, static|type:peak (high side) ; note:higher in operation by the propagation delay
current_limit_valley_A|{pages['lim']}|/{valley}/|1|low-side limit below which the high side turns on again|type:valley (low side) ; text
vout_accuracy_pwm_pct|{e}|-3//3|1|initial accuracy, PWM, VIN 1 V above VOUT or more
clock_kHz|{pages['on']}|/2.25/|1000|PWM at nominal conditions; it varies with VIN, VOUT and the inductance|text
on_time_ns|{pages['on']}|/420/|1|times VOUT/VIN|text
on_time_min_ns|{pages['on']}|/80/|1|around 80 ns|text
'''+theta(a,'61.8 61.3 15.5 0.4 15.4 8.6'),
     model=f'''model_current_limit_A|{m[0]}|high side|re:E_U5_ABM6 .*IF\\(V\\(U5_CL_MASK\\) > 0.5, {m[0]}, {m[0]}\\)
model_current_limit_valley_A|{m[1]}|low side|re:E_U5_ABM4 .*IF\\(V\\(VOS\\) < 0.5, {m[1]}, {m[1]}\\)
model_switch_high_side_mohm|370|high-side switch|ron:_U7_S3=370m
model_switch_low_side_mohm|145|low-side switch|ron:_U7_S4=145m
model_reference_V|0.8|1.25 V of the ramp x 0.64|(LIMIT(V(SS_TR), 0, 1.25) )*0.64|computed
model_en_rising_V|0.895|EN|re:E_U4_ABM1 .*V\\(EN\\) > 0.895''',
     equations=dict(clock_setting=dict(expr='DCS-Control: t_ON = V_OUT/V_IN*420 ns, about 2.25 MHz in PWM, no setting pin; the on time is not less than about 80 ns, and below half the ripple current the converter skips pulses',src='ds',loc=f"p. {pages['on']} eq. 3",method='text',check='1/420 ns = 2.38 MHz without losses (computed); the text gives 2.25 MHz typ'),
      output_setting=dict(expr=_dcs,src='ds',loc=f"p. {pages['set']} eq. 6",check=check_top(.8,3.3,400))),
     gaps=[('reference_V','fixed output version: the divider is inside; the adjustable version has 0.8 V')])
F['tps62170'] = fam(lib='SLVM432',lib_title='TPS62170 unencrypted PSpice transient model',locked=[],**dcs17('TPS6217','500 mA',dict(abs=4,el=5,lim=8,on=10,set=13),'0.85/1.05/1.35','0.7',('1.05','0.55')))
F['tps62160'] = fam(lib='SLVM428',lib_title='TPS62160 unencrypted PSpice transient model',locked=[],**dcs17('TPS6216','1 A',dict(abs=5,el=6,lim=9,on=11,set=14),'1.45/1.95/2.45','1.2',('1.6','1.2')))
_f15 = dcs17('TPS6215','1 A',dict(abs=4,el=5,lim=11,on=10,set=13),'1.4/1.7/2.2','1.2',('1.6','1.2'))
_r15 = dict(uvlo_falling_V='uvlo_falling_V|5|2.6/2.7/2.8|1|VIN falling, PWM',uvlo_hysteresis_mV='uvlo_hysteresis_mV|5|/200/|1|',
 en_high_V='en_high_V|5|0.9//|1|guaranteed high level of EN, DEF and FSW; 0.65 V typ',en_low_V='en_low_V|5|//0.3|1|guaranteed low level of EN, DEF and FSW; 0.45 V typ',
 switch_high_side_mohm='switch_high_side_mohm|5|/90/170|1|VIN 6 V or more',switch_high_side_low_vin_mohm='switch_high_side_low_vin_mohm|5|/120/|1|VIN 3 V',
 switch_low_side_mohm='switch_low_side_mohm|5|/40/70|1|VIN 6 V or more',switch_low_side_low_vin_mohm='switch_low_side_low_vin_mohm|5|/50/|1|VIN 3 V',
 quiescent_uA='quiescent_uA|5|/17/30|1|no load, not switching; 25 uA max at TA -40 to 85 C',shutdown_uA='shutdown_uA|5|/1.5/25|1|EN low; 4 uA max at TA -40 to 85 C',
 sw_abs_max_V=None,tj_max_C=None,vout_accuracy_pwm_pct=None,current_limit_A='current_limit_A|5|1.4/1.7/2.2|1|VIN 12 V, TA 25 C, static|type:peak (high side) ; note:higher in operation by the propagation delay',
 clock_kHz='clock_kHz|10|/2.5/|1000|FSW low; 1250 kHz with FSW high; PWM at nominal conditions; it varies with VIN, VOUT and the inductance|text',on_time_ns='on_time_ns|10|/400/|1|times VOUT/VIN, FSW low|text')
_f15['rows'] = '\n'.join(filter(None,(_r15.get(r.split('|')[0],r) for r in _f15['rows'].split('\n') if not r.startswith(('theta','psi')))))+'''
tj_max_C|4|-40//125|1|recommended operating conditions
ss_current_uA|5|2.3/2.5/2.7|1|SS/TR
'''+theta(4,'45 53.6 17.4 1.1 17.4 4.5')
_p15 = 'SW SW SW PG FB AGND FSW DEF SS/TR AVIN PVIN PVIN EN VOS PGND PGND EP'
_adj15 = 'vout_V|5|0.9//6.0|1|adjustable range, VIN above VOUT\nreference_V|5|785.6/800/814.4|0.001|FB, PWM, VIN 1 V above VOUT or more\nfb_leakage_nA|5|/1/100|1|VFB 0.8 V'
F['tps62150'] = fam(lib='SLVM444',lib_title='TPS62150 unencrypted PSpice transient model',locked=[],**{**_f15,
 'family':'TPS62150, TPS62150A (adjustable) and TPS62151, TPS62152, TPS62153 (1.8, 3.3 and 5 V)',
 'parts':{'TPS62150RGTR':dict(pkg='RGT',pins=_p15,rows=_adj15),'TPS62150ARGTR':dict(pkg='RGT',pins=_p15,rows=_adj15,note='The A version pulls PG low while the converter is off; the others leave it open.'),
  **{f'TPS6215{i}RGTR':dict(pkg='RGT',pins=_p15,rows='',vout=v) for i,v in ((1,1.8),(2,3.3),(3,5.0))}},
 'summary':'3-17 V input, 1 A synchronous step-down converter with integrated 90/40 mohm switches, 2.5 or 1.25 MHz DCS-Control (constant on time with direct output sensing) with power save mode and 100 % duty cycle, {out}, soft start and tracking pin, 5 % higher output by a pin, power good',
 'model':_f15['model'].replace('|370|','|115|').replace('=370m','=115m').replace('|145|','|52|').replace('=145m','=52m'),
 'equations':dict(clock_setting=dict(expr='DCS-Control: t_ON = V_OUT/V_IN*400 ns with FSW low (about 2.5 MHz in PWM); FSW high halves the frequency to about 1.25 MHz. The on time is not less than about 80 ns, and below half the ripple current the converter skips pulses',src='ds',loc='p. 10 eq. 1',method='text',check='1/400 ns = 2.5 MHz (computed)'),
  output_setting=dict(expr=_dcs,src='ds',loc='p. 13 eq. 6',check=check_top(.8,3.3,400)),
  soft_start=dict(expr='C_SS = t_SS*2.5 uA/1.25 V',src='ds',loc='p. 15 eq. 10',check='3.3 nF: 1.65 ms (computed)'))})
# TLV62080/TLV62084, TPS62080 and TPS62085: 6 V DCS-Control converters
PACKAGE['RLT'] = ('RLT0007A','VSON-7 (RLT0007A)',[2,2,1],[*[[str(i+1),-.9,round(-.75+.5*i,2),.6,.25] for i in range(4)],['5',.45,.6,1.5,.3],['6',.45,0,1.5,.3],['7',.45,-.6,1.5,.3]],'0.6 0.25 0.5 1.5 0.3 0.9 0.45')
def dcs2(page,scale,loc,f0):
    return dict(expr=f'DCS-Control with a hysteretic voltage loop, nominal {f0} in PWM, no setting pin; the frequency varies with VIN and VOUT, and in light load the converter skips pulses',src='ds',loc=loc,method='text')
_out45 = lambda p,more='':dict(expr='V_OUT = 0.45 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to GND, below 40 kohm); VOS senses the output'+more,src='ds',loc=p,check=check_top(.45,1.2,39.2))
F['tlv62080'] = fam(family='TLV62080 (1.2 A) and TLV62084, TLV62084A (2 A)',lib='SLVM524',lib_title='TLV62080 unencrypted PSpice transient model',
 parts={'TLV62080DSGR':dict(pkg='DSG',pins='EN GND GND FB VOS PG SW VIN EP',m='2.5-6 V',f='1.2 A',rows='vin_V|5|2.5//6|1|recommended operating conditions\niout_max_A|4|//1.2|1|device comparison table\ncurrent_limit_A|6|1.6/2.8/4|1|rising inductor current|type:peak (high side)'),
  **{f'TLV62084{s}DSGR':dict(pkg='DSG',pins='EN GND GND FB VOS PG SW VIN EP',m='2.7-6 V',f='2 A',rows='vin_V|5|2.7//6|1|recommended operating conditions\niout_max_A|4|//2|1|device comparison table\ncurrent_limit_A|6|2.3/2.8/4|1|rising inductor current|type:peak (high side)',note='The vendor model is of the TLV62080; the control circuit and the switches are the same in the data sheet.'+t) for s,t in (('',''),('A',' The A version pulls PG low while it is off; the others leave it open.'))}},
 summary='{m} input, {f} synchronous step-down converter with integrated 120/90 mohm switches, 2 MHz DCS-Control with power save mode, adjustable output, 0.45 V reference, output discharge, power good',
 rows='''vin_abs_max_V|5|-0.3//7|1|VIN
sw_abs_max_V|5|-3.0//10|1|SW, AC, less than 10 ns while switching; DC -0.3 V to VIN + 0.3 V
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating junction temperature
vout_V|6|0.5//4|1|
quiescent_uA|6|/30/|1|no load, not switching
shutdown_uA|6|//1|1|EN low
uvlo_falling_V|6|/1.8/2|1|input voltage falling
uvlo_hysteresis_mV|6|/120/|1|
tsd_C|6|/150/|1|temperature rising
tsd_hysteresis_C|6|/20/|1|
en_high_V|6|1//|1|
en_low_V|6|//0.4|1|
reference_V|6|0.438/0.45/0.462|1|FB, VIN 1 V above VOUT or more
fb_leakage_nA|6|/10/100|1|VFB 0.45 V
switch_high_side_mohm|6|/120/|1|500 mA
switch_low_side_mohm|6|/90/|1|500 mA
clock_kHz|9|/2/|1000|PWM, nominal; it varies with VIN and VOUT|text
'''+theta(5,'59.7 70.1 30.9 1.4 31.5 8.6'),
 model='''model_reference_V|0.45|reference|V_U1_V4 U1_N176121 0 0.45''',
 equations=dict(clock_setting=dcs2(9,2,'p. 9 PWM operation','2 MHz'),output_setting=_out45('p. 15 eq. 3')),gaps=[_noton])
F['tps62080'] = fam(family='TPS62080, TPS62080A (adjustable), TPS62081 (1.8 V) and TPS62082 (3.3 V)',lib='SLVM528',lib_title='TPS62080 PSpice transient model',
 parts={f'TPS6208{s}DSGR':dict(**({} if v is None else dict(vout=v)),pkg='DSG',pins='EN GND MODE FB VOS PG SW VIN EP',rows=r) for s,v,r in (
  ('0',None,'vout_V|5|0.5//4|1|recommended operating conditions\nreference_V|6|0.438/0.45/0.462|1|FB, VIN 1 V above VOUT or more\nfb_leakage_nA|6|/10/100|1|VFB 0.45 V\noutput_discharge_ohm|6|/1/|1000|EN low, VOUT 1.8 V'),
  ('0A',None,'vout_V|5|0.5//4|1|recommended operating conditions\nreference_V|6|0.438/0.45/0.462|1|FB, VIN 1 V above VOUT or more\nfb_leakage_nA|6|/10/100|1|VFB 0.45 V\noutput_discharge_ohm|6|25/40/65|1|EN low, VOUT 1.2 V'),
  ('1',1.8,'vout_accuracy_pct|6|-2.5//2.5|1|no load, VIN 2.3 V or more\noutput_discharge_ohm|6|/1/|1000|EN low, VOUT 1.8 V'),
  ('2',3.3,'vout_accuracy_pct|6|-2.5//2.5|1|no load, VIN 3.6 V or more\noutput_discharge_ohm|6|/1/|1000|EN low, VOUT 1.8 V'))},
 summary='2.3-6 V input, 1.2 A synchronous step-down converter with integrated 95/70 mohm switches, 2 MHz DCS-Control with power save mode and a 6.5 uA snooze mode by a pin, {out}, power good',
 rows='''vin_V|5|2.3//6|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|VIN
sw_abs_max_V|5|-1//7|1|SW
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating junction temperature
quiescent_uA|6|/30/|1|no load, not switching, MODE low
quiescent_snooze_uA|6|/6.5/|1|no load, not switching, MODE high
shutdown_uA|6|//1|1|EN low, TA -40 to 85 C
uvlo_falling_V|6|/1.8/2|1|input voltage falling
uvlo_hysteresis_mV|6|/120/|1|
tsd_C|6|/150/|1|temperature rising
tsd_hysteresis_C|6|/20/|1|
en_high_V|6|1//|1|EN and MODE
en_low_V|6|//0.4|1|EN and MODE
switch_high_side_mohm|6|/95/|1|500 mA
switch_low_side_mohm|6|/70/|1|500 mA
current_limit_A|6|1.6/2.8/4|1|rising inductor current|type:peak (high side)
clock_kHz|8|/2/|1000|PWM, nominal; it varies with VIN and VOUT|text
'''+theta(5,'59.7 70.1 30.9 1.4 31.5 8.6'),
 model='model_reference_V|0.45|reference|V_U1_V4 U1_N176121 0 0.45',
 equations=dict(clock_setting=dcs2(8,2,'p. 8 PWM operation','2 MHz'),output_setting=_out45('p. 13 eq. 2','. Fixed versions: the divider is inside')),
 gaps=[_noton,('reference_V','fixed output version: the divider is inside; the adjustable version has 0.45 V')])
F['tps62085'] = fam(family='TPS62085 (adjustable), TPS62086 (3.3 V) and TPS62087 (1.8 V)',lib='SLVM943',lib_title='TPS62085 unencrypted PSpice transient model',
 parts={'TPS62085RLTR':dict(pkg='RLT',pins='EN PG FB VOS GND SW VIN',rows='vout_V|5|0.8//|1|the upper limit is VIN\nreference_V|5|792/800/808|0.001|FB, PWM, 1 A, VIN 1 V above VOUT or more\nfb_leakage_nA|5|/0.01/0.1|1000|VFB 1 V'),
  **{f'TPS6208{i}RLTR':dict(pkg='RLT',pins='EN PG FB VOS GND SW VIN',vout=v,rows='vout_accuracy_pct|5|-1.0//1.0|1|PWM, 1 A, VIN 1 V above VOUT or more',note='The vendor model is of the adjustable TPS62085.') for i,v in ((6,3.3),(7,1.8))}},
 summary='2.5-6 V input, 3 A synchronous step-down converter with integrated 31/23 mohm switches, 2.4 MHz DCS-Control with power save mode and 100 % duty cycle, {out}, hiccup short-circuit protection, power good',
 rows='''vin_V|4|2.5//6|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|VIN
sw_abs_max_V|4|-3//11|1|SW, AC, less than 100 ns while switching; DC -0.3 V to VIN + 0.3 V
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating junction temperature
quiescent_uA|5|/17/25|1|no load, not switching, TJ -40 to 85 C, VIN 2.5 to 5.5 V
shutdown_uA|5|/0.7/5|1|EN low, TJ -40 to 85 C, VIN 2.5 to 5.5 V
uvlo_falling_V|5|2.1/2.2/2.3|1|VIN falling
uvlo_hysteresis_mV|5|/200/|1|VIN rising
tsd_C|5|/150/|1|TJ rising
tsd_hysteresis_C|5|/20/|1|
en_high_V|5|1.0//|1|
en_low_V|5|//0.4|1|
soft_start_ms|5|/0.8/|1|EN high to 95 % of VOUT
output_discharge_ohm|5|/260/|1|EN low, VOUT 1.8 V
switch_high_side_mohm|5|/31/56|1|500 mA
switch_low_side_mohm|5|/23/45|1|500 mA
current_limit_A|5|3.7/4.6/5.5|1||type:peak (high side)
clock_kHz|5|/2.4/|1000|PWM, 1 A; it varies with VIN and VOUT
on_time_ns|8|/420/|1|times VOUT/VIN|text
'''+theta(4,'107.8 66.2 17.1 2.1 17.1'),
 model='''model_reference_V|0.8|1.25 V of the ramp x 0.64|(LIMIT(V(SS_TR), 0, 1.25) )*0.64|computed
model_current_limit_A|4.6|high side|re:V_Curr_Limit_V5 \\S+ 0 4.6
model_en_rising_V|0.895|EN|re:E_U4_ABM1 .*V\\(EN\\) > 0.895''',
 equations=dict(clock_setting=dict(expr='DCS-Control: t_ON = 420 ns*V_OUT/V_IN, nominal 2.4 MHz in PWM, no setting pin; below half the ripple current the converter skips pulses',src='ds',loc='p. 8 power save mode',method='text',check='1/420 ns = 2.38 MHz (computed); the table gives 2.4 MHz'),
  output_setting=dict(expr='TPS62085: V_OUT = 0.8 V*(1 + R1/R2) (R1 from V_OUT to FB, R2 from FB to GND); VOS senses the output. Fixed versions: FB goes to V_OUT',src='ds',loc='p. 11 eq. 3',check=check_top(.8,1.8,100))),
 gaps=[_noton,('reference_V','fixed output version: the divider is inside; the adjustable version has 0.8 V')])
# LM5175 and LM5116: controllers for external MOSFETs
def frame(nx,ny,sx,sy,pitch,w,h,pad):
    """Lands on four sides, ny on the left and right with centres sx apart, nx at the bottom and top with centres sy apart; pin 1 upper left, counterclockwise."""
    y = lambda i:round((i-(ny-1)/2)*pitch,4)
    x = lambda i:round((i-(nx-1)/2)*pitch,4)
    side = [[-sx/2,y(i),w,h] for i in range(ny)]+[[x(i),sy/2,h,w] for i in range(nx)]+[[sx/2,-y(i),w,h] for i in range(ny)]+[[-x(i),-sy/2,h,w] for i in range(nx)]
    return [[str(i+1),*c] for i,c in enumerate(side)]+[[str(len(side)+1),0,0,*pad]]
PACKAGE['PWP28V'] = ('PWP0028V','HTSSOP-28 with pad (PWP0028V)',[9.7,4.4,1.2],dual(28,5.8,.65,1.5,.45,pad=(3.4,9.7)),'1.5 0.45 5.8 0.65 3.4 9.7')
PACKAGE['RHF'] = ('RHF0028A','VQFN-28 (RHF0028A)',[4,5,1],frame(6,8,3.8,4.8,.5,.6,.24,(2.55,3.55)),'0.6 0.24 3.8 4.8 0.5 2.55 3.55')
PACKAGE['PWP20'] = ('PWP0020A','HTSSOP-20 with pad (PWP0020A)',[6.5,4.4,1.1],dual(20,5.8,.65,1.5,.45,pad=(3.4,6.5)),'1.5 0.45 5.8 0.65 3.4 6.5')
_p5175 = 'EN/UVLO VIN VISNS MODE DITH RT/SYNC SLOPE SS COMP AGND FB VOSNS ISNS(-) ISNS(+) CSG CS PGOOD SW2 HDRV2 BOOT2 LDRV2 PGND VCC BIAS LDRV1 BOOT1 HDRV1 SW1'.split()
F['lm5175'] = fam(family='LM5175',lib='SNVM731',lib_title='LM5175 PSpice transient model',
 parts={'LM5175PWPR':dict(pkg='PWP28V',pins=' '.join(_p5175)+' EP',rows=theta(6,'33.1 17.7 14.9 0.4 14.7 1.1')),
  'LM5175RHFR':dict(pkg='RHF',pins=' '.join(_p5175[3:]+_p5175[:3])+' EP',rows=theta(6,'34.7 26.6 6.3 0.3 6.2 2.0'))},
 summary='3.5-42 V input, 0.8-55 V output synchronous four-switch buck-boost controller for external N-channel MOSFETs, valley current mode in buck and peak current mode in boost operation, 100 to 600 kHz set by a resistor, synchronizable, 0.8 V reference, external compensation, average current limit, hiccup by a pin',
 rows='''vin_V|5|3.5//42|1|recommended operating conditions
vin_abs_max_V|5|-0.3//60|1|VIN
sw_abs_max_V|5|-1//60|1|SW1 and SW2
vout_V|5|0.8//55|1|recommended operating conditions
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating junction temperature
clock_range_kHz|5|100//600|1|recommended operating conditions
quiescent_uA|6|/1.65/4|1000|EN/UVLO 2 V, FB 0.9 V
shutdown_uA|6|/1.4/10|1|EN/UVLO 0 V
vcc_V|6|6.95/7.35/7.88|1|BIAS 0 V, VCC open
vcc_uvlo_V|6|3.11/3.27/3.43|1|VCC rising, 160 mV hysteresis
bias_switchover_V|6|7.25/8/8.75|1|BIAS, VIN 24 V
uvlo_threshold_V|6|1.17/1.23/1.29|1|EN/UVLO rising, operating
uvlo_hyst_uA|6|1.5/3.5/5.5|1|EN/UVLO 2.4 V
uvlo_standby_V|6|0.55/0.79/0.97|1|EN/UVLO rising
soft_start_current_uA|6|4.30/5.65/7.25|1|SS 0 V
reference_V|6|0.788/0.8/0.812|1|FB connected to COMP
fb_bias_nA|6|//100|1|FB in regulation
ea_gm_uS|6|/1.27/|1000|
ea_gbw_MHz|6|/2/|1|unity gain bandwidth
clock_kHz|6|180/200/220|1|RT 133 kohm; 500 typ (430 to 565) at 47 kohm
current_sense_valley_mV|7|53.2/76/98|1|buck operation: valley limit at CS - CSG, VIN 24 V, VOUT 12 V, 25 C
current_sense_threshold_mV|7|119/170/221|1|boost operation: peak limit at CS - CSG, VIN 12 V, VOUT 18 V
current_sense_average_mV|7|43/50/57|1|average loop, ISNS(+) - ISNS(-)
current_sense_gain_V_V|24|/5/|1|CS amplifier|text
ovp_V|8|/0.86/|1|at FB, 21 mV hysteresis
gate_high_pullup_ohm|8|/1.9/|1|HDRV1 and HDRV2, BOOT - SW 7 V
gate_high_pulldown_ohm|8|/1.3/|1|HDRV1 and HDRV2, BOOT - SW 7 V
gate_low_pullup_ohm|8|/2/|1|LDRV1 and LDRV2, 0.1 A
gate_low_pulldown_ohm|8|/1.5/|1|LDRV1 and LDRV2, 0.1 A
gate_source_A|8|/1.8/|1|each driver
gate_sink_A|8|/2.2/|1|each driver
dead_time_ns|8|/55/|1|each edge
tsd_C|8|/165/|1|15 C hysteresis''',
 model='''model_ea_gm_uS|1100|error amplifier, output limited to +/-300 uA|re:LIMIT\\(\\(V\\(BUCK_SS\\) - V\\(FB\\)\\)\\*1.1m, -300u,300u\\)
model_reference_V|0.8|smaller of this and SS less 10 mV|MIN((V(SS)-10m),0.8)
model_oscillator_cap_pF|37|charged by the RT current|re:C_OSC_C79 \\S+ 0 37p''',
 equations=dict(clock_setting=dict(expr='R_T = (1/F_SW - 200 ns)/37 pF',src='ds',loc='p. 16 eq. 5',check='200 kHz: 4.8 us/37 pF = 129.7 kohm (computed); the table gives 133 kohm'),
  output_setting=divider(.8,'p. 21 eq. 12',12,20,'R_FB2','R_FB1'),
  current_limit_setting=dict(expr='boost operation: I_L(peak) = 170 mV/R_SENSE; buck operation: I_L(valley) = 76 mV/R_SENSE; the sheet designs with 70 % of both; average limit 50 mV/R_SNS',src='ds',loc='p. 16 section 8.3.5 and eq. 4, p. 23 eq. 22 and 23',check='8 mohm: 21 A peak in boost and 9.5 A valley in buck operation (computed)'),
  soft_start=dict(expr='t_SS = C_SS*0.8 V/5 uA',src='ds',loc='p. 15 eq. 3',check='0.1 uF: 16 ms, as printed on p. 24')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('on_time_min_ns','not in the data sheet')])
F['lm5116'] = fam(literal=dict(clock_range_kHz=dict(min=50,max=1000,cond='recommended; printed as 50 kHz to 1 MHz',src='ds',loc='p. 3 RT/SYNC pin',method='text')),family='LM5116',lib='SNVM052',lib_title='LM5116 PSpice transient model',
 parts={'LM5116MHX/NOPB':dict(pkg='PWP20',pins='VIN UVLO RT/SYNC EN RAMP AGND SS FB COMP VOUT DEMB CS CSG PGND LO VCC VCCX HB HO SW EP',rows='')},
 summary='6-100 V input synchronous step-down controller for two external N-channel MOSFETs, emulated peak current mode, 50 kHz to 1 MHz set by a resistor, synchronizable, 1.215 V reference, 1.215-80 V output, external compensation, diode emulation, hiccup current limit',
 rows='''vin_V|5|6//100|1|recommended operating conditions
vin_abs_max_V|5|-0.3//100|1|VIN
sw_abs_max_V|5|-3.0//100|1|SW and CS
vout_V|1|1.215//80|1|feature list|text
tj_max_C|5|-40//125|1|recommended operating conditions
tj_abs_max_C|5|//150|1|junction temperature
'''+theta(6,'40.6 20.9 17.7 0.5 17.4 1.7')+'''
quiescent_uA|6|/5/7|1000|VCCX 0 V, VIN 48 V; 1.2 mA typ with VCCX at 5 V
shutdown_uA|6|/1/10|1|EN 0 V, VIN 48 V
vcc_V|6|7.1/7.4/7.7|1|
vcc_uvlo_V|6|4.3/4.5/4.7|1|VCC rising, 0.2 V hysteresis
en_low_V|6|//0.5|1|
en_high_V|6|3.3//|1|
uvlo_threshold_V|7|1.170/1.215/1.262|1|UVLO rising, 0.1 V hysteresis
uvlo_pullup_uA|7|/5.4/|1|UVLO 0 V
soft_start_current_uA|7|8/11/14|1|SS 0 V
reference_V|7|1.195/1.215/1.231|1|FB connected to COMP
fb_bias_nA|7|/15/500|1|FB 2 V
ea_gain_dB|7|/80/|1|DC gain
ea_gbw_MHz|7|/3/|1|unity gain bandwidth
clock_kHz|7|180/200/220|1|RT 16 kohm; 535 typ (480 to 590) at 5 kohm
current_sense_threshold_mV|7|94/110/126|1|CSG - CS, VCCX 0 V, RAMP 0 V; 122 typ (105 to 139) with VCCX at 5 V|note:the limit acts on the sampled low-side current plus the emulated ramp
off_time_min_ns|8|320/450/580|1|forced HO off time
on_time_min_ns|8|/100/|1|HO, VIN 80 V, C_RAMP 50 pF
dead_time_ns|8|/75/|1|LO fall to HO rise, no load; 70 ns HO fall to LO rise
gate_high_source_A|8|/1/|1|HO at 0 V
gate_high_sink_A|8|/2.2/|1|HO at VCC
gate_low_source_A|8|/1.8/|1|LO at 0 V
gate_low_sink_A|8|/3.5/|1|LO at VCC
tsd_C|8|/170/|1|rising, 15 C hysteresis''',
 model='''model_reference_V|1.215|reference|V_V6 VREF AGND 1.215
model_current_limit_ramp_V|1.6|emulated current signal at which the cycle ends|V_VILIM 32 AGND 1.6
model_oscillator_cap_pF|284|in the clock period next to 450 ns|re:\\*284p\\+450n''',
 equations=dict(clock_setting=dict(expr='R_T = (1/f_SW - 450 ns)/284 pF',src='ds',loc='p. 15 eq. 1',check='250 kHz: 3.55 us/284 pF = 12.5 kohm, as printed on p. 23'),
  output_setting=dict(expr='V_OUT = 1.215 V*(1 + R_FB2/R_FB1) (R_FB2 from V_OUT to FB, R_FB1 from FB to ground, 1.21 kohm typ)',src='ds',loc='p. 26 eq. 24',check=check_top(1.215,5,1.21,'R_FB2','R_FB1')+'; the sheet has 3.74 kohm'),
  current_limit_setting=dict(expr='I_LIM = V_CS(TH)/R_S, V_CS(TH) 110 mV typ, for the low-side current sampled before the high-side switch turns on plus the emulated ramp',src='ds',loc='p. 24 eq. 10, p. 17 section 6.3.7',check='10 mohm: 11 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting')])
# LM3481 boost, SEPIC and flyback controller; TPS61070 family of synchronous boosts
PACKAGE['DGS10'] = ('DGS0010A','VSSOP-10 (DGS0010A)',[3,3,1.1],dual(10,4.4,.5,1.45,.3),'1.45 0.3 4.4 0.5')
F['lm3481'] = fam(family='LM3481',lib='SNVM713',lib_title='LM3481 PSpice transient model',libfile='LM3481_TRANS.LIB',
 parts={'LM3481MMX/NOPB':dict(pkg='DGS10',pins='ISEN UVLO COMP FB AGND FA/SYNC/SD PGND DR VCC VIN',rows='')},
 summary='2.97-48 V input low-side controller for an external N-channel MOSFET, for boost, SEPIC and flyback converters, peak current mode, 100 kHz to 1 MHz set by a resistor, synchronizable, 1.275 V reference, external compensation, internal soft start, 1 A driver',
 rows='''vin_V|4|2.97//48|1|recommended operating ratings
vin_abs_max_V|4|-0.4//50|1|VIN
tj_max_C|4|-40//125|1|recommended operating ratings
tj_abs_max_C|4|//150|1|junction temperature
clock_range_kHz|4|100//1000|1|recommended operating ratings
'''+theta(5,'151.0 65.6 83.5 7.5 82.4')+'''
reference_V|5|1.256/1.275/1.294|1|limits over temperature
clock_kHz|5|406/475/550|1|RFA 40 kohm, limits over temperature
duty_max_pct|5|81/85/|1|RFA 40 kohm
on_time_min_ns|5|/250/571|1|363 ns max at 25 C, 571 ns over temperature
quiescent_uA|5|/3.7/5.0|1000|switching; max over temperature
shutdown_uA|5|/9/15|1|FA/SYNC/SD 3 V, VIN 12 V, max over temperature
uvlo_threshold_V|5|1.345/1.430/1.517|1|UVLO falling, limits over temperature
uvlo_hyst_uA|5|3/5/6|1|sourced from UVLO when enabled, limits over temperature
current_sense_threshold_mV|5|100/160/190|1|at zero duty, limits over temperature|note:the compensation ramp, 90 mV typ at full duty, takes from it
current_sense_short_mV|5|157/220/275|1|short-circuit limit, frequency divided by 8, limits over temperature
gate_pullup_ohm|5|/4/|1|DR, 0.2 A, VIN 5 V
gate_pulldown_ohm|5|/2/|1|DR, 0.2 A
gate_drive_V|5|/6/|1|DR swing at VIN 6 V and above; VIN below that
slope_compensation_mV|6|/90/|1|internal compensation ramp
ovp_mV|6|26/85/135|1|above the feedback voltage, limits over temperature
ea_gm_uS|6|216/450/690|1|limits over temperature
ea_gain_V_V|6|35/60/66|1|limits over temperature
ea_source_uA|6|475/640/837|1|FB 0 V, limits over temperature
ea_sink_uA|6|31/65/100|1|FB 1.4 V, limits over temperature
soft_start_ms|6|8.7/15/21.3|1|internal
gate_rise_ns|6|/25/|1|3000 pF, 0 to 3 V
gate_fall_ns|6|/25/|1|3000 pF, 3 to 0 V
tsd_C|6|/165/|1|10 C hysteresis''',
 model='''model_reference_V|1.275|feedback reference|.PARAM vfb=1.275
model_ea_gm_uS|450|error amplifier, output limited to 640 and -65 uA|re:LIMIT\\(\\(\\(V\\(VGM_REF\\)-V\\(FB\\)\\)\\*450u\\),640u,-65u\\)
model_ea_output_kohm|152|error amplifier output resistance|R_R2 AGND COMP 152k
model_current_sense_short_mV|220|short-circuit comparator|re:v\\(COMP_pos\\) > \\.22 - 0\\.01
model_soft_start_ms|15|internal soft start|.PARAM tstart=15m''',
 equations=dict(clock_setting=dict(expr='R_FA = 22000/f_S - 5.74 (R_FA in kohm, f_S in kHz)',src='ds',loc='p. 15 eq. 16',check='475 kHz: 40.6 kohm (computed); the table gives 475 kHz typ at 40 kohm'),
  output_setting=dict(expr='V_OUT = 1.275 V*(1 + R_F1/R_F2) (R_F1 from V_OUT to FB, R_F2 from FB to ground)',src='ds',loc='p. 20 eq. 28',check=check_top(1.275,12,20,'R_F1','R_F2')+'; the 12 V circuit on p. 17 has 169 kohm and 20 kohm'),
  current_limit_setting=dict(expr='I_SW(peak)*R_SEN = V_SENSE - D*V_SL, V_SENSE 160 mV typ, V_SL 90 mV typ; a resistor R_SL from ISEN adds slope and lowers the limit',src='ds',loc='p. 20 eq. 29',check='20 mohm, D 0.5: 115 mV/20 mohm = 5.75 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('vout_V','no range in the sheet: the power stage outside sets it')])
_b107 = '''vin_V|4|0.9//5.5|1|recommended supply at VBAT, after start-up
vin_start_V|5|/1.1/1.2|1|minimum input for start-up, 270 ohm load
vout_V|5|1.8//5.5|1|adjustable
quiescent_uA|5|/19/30|1|from VOUT, no load, VBAT 1.2 V, VOUT 3.3 V, 25 C; 0.5 typ, 1 max more from VBAT
shutdown_uA|5|/0.05/0.5|1|EN 0 V, VBAT 1.2 V, 25 C
en_low_pct|5|//0.2|100|share of VBAT
en_high_pct|5|0.8//|100|share of VBAT'''
_c107 = 'clock_kHz|5|960/1200/1440|1|'
F['tps61070'] = fam(family='TPS61070, TPS61071, TPS61072 and TPS61073 (one data sheet)',lib='SLVMB37',lib_title='TPS61070 PSpice transient model',
 parts={n+'DDCR':dict(pkg='DDC',pins='SW GND EN FB VOUT VBAT',rows=r,f=f,mode=m,**k) for n,r,f,m,k in (
  ('TPS61070',_b107+'\n'+_c107,'1.2 MHz','power save mode at light load',{}),
  ('TPS61071',_b107+'\n'+_c107,'1.2 MHz','fixed frequency at light load',dict(note='Model values are of the sister part TPS61070, which adds the power save mode.')),
  ('TPS61072',_b107+'\nclock_kHz|5|480/600/720|1|','600 kHz','fixed frequency at light load',dict(note='Model values are of the sister part TPS61070, which adds the power save mode and runs at 1200 kHz.')),
  ('TPS61073','''vin_V|4|2.3//5.5|1|recommended supply at VBAT
vout_V|5|2.3//5.5|1|adjustable
quiescent_uA|5|/30/50|1|from VOUT, no load, VBAT 2.4 V, VOUT 5 V, 25 C; 1 typ, 1.5 max more from VBAT
shutdown_uA|5|/0.05/1.5|1|EN 0 V, VBAT 3.6 V, 25 C
en_low_V|5|//0.4|1|
en_high_V|5|1.2//|1|
'''+_c107,'1.2 MHz','power save mode at light load',dict(note='Model values are of the sister part TPS61070, which starts at a lower input and has other enable thresholds.')))},
 summary='{out}, 0.5 V feedback synchronous step-up (boost) converter with integrated 0.48 and 0.6 ohm switches and a 0.6 A switch limit, {f} peak current mode, {mode}, internal compensation, load disconnected in shutdown',
 rows='''vin_abs_max_V|4|-0.3//7|1|SW, VOUT, VBAT, EN, FB
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating
'''+theta(4,'139.1 34.8 42.5 1.4 40.7')+'''
reference_V|5|495/500/505|0.001|feedback voltage
fb_bias_nA|12|/0.01/|1000|typical current into FB|text
current_limit_A|5|500/600/700|0.001|VOUT 3.3 V|type:peak (switch)
switch_low_side_mohm|5|/480/|1|boost switch, VOUT 3.3 V
switch_high_side_mohm|5|/600/|1|rectifying switch, VOUT 3.3 V
uvlo_falling_V|5|/0.8/|1|VBAT falling
tsd_C|5|/140/|1|20 C hysteresis''',
 model='''model_switch_low_side_mohm|480|boost switch|ron:_U5_S1=480m
model_switch_high_side_mohm|600|rectifying switch|ron:_U5_S2=600m''',
 equations=dict(clock_setting=fixed('Fixed inside','p. 5'),output_setting=dict(expr='V_OUT = 0.5 V*(1 + R1/R2), R2 about 180 to 200 kohm (R1 from V_OUT to FB, R2 from FB to ground)',src='ds',loc='p. 12 eq. 1',check=check_top(.5,3.3,180)+'; the sheet chooses 1 Mohm')),
 gaps=[_noton])


# Single numbers that the sheet prints under MIN or MAX, for versions added to families whose shared rows have them in another column.
# Switch-pin limits and rated output currents of the families whose blocks above do not carry them.
_dcac = 'SW, AC, less than 10 ns while switching; DC -0.3 V to VIN + 0.3 V'
_vin3 = 'SW to ground, DC; the upper limit is VIN + 0.3 V'
_neg1 = 'output (switch) to ground, steady state; the sheet prints no upper limit'
_pulse26 = 'switch to ground, DC; -3 V for pulses up to 100 ns, -6 V up to 60 ns, -10 V up to 20 ns; the upper limit is VIN'
_rated = 'rated output current|text'
RATINGS = {
 'tlv62569':f'sw_abs_max_V|3|-3.0//9|1|{_dcac}',
 'tlv62568':f'sw_abs_max_V|4|-3.0//9|1|{_dcac}',
 'tlv62565':f'sw_abs_max_V|4|-0.3//|1|{_vin3}\niout_max_A|1|//1.5|1|{_rated}',
 'tps62a02':f'sw_abs_max_V|4|-3.0//10|1|{_dcac}',
 'lm3671':'sw_abs_max_V|4|-0.2//|1|SW, relative to GND; the upper limit is VIN + 0.2 V',
 'lm2576':f'sw_abs_max_V|4|-1//|1|{_neg1}',
 'lm2574':f'sw_abs_max_V|4|-1//|1|{_neg1}',
 'lm2575':f'sw_abs_max_V|3|-1//|1|{_neg1}',
 'lm2594':f'sw_abs_max_V|4|-1//|1|{_neg1}',
 'lm2595':f'sw_abs_max_V|4|-1//|1|{_neg1}',
 'lm2674':f'sw_abs_max_V|5|-1//|1|{_neg1}',
 'lm2675':f'sw_abs_max_V|5|-1//|1|{_neg1}',
 'lm2676':f'sw_abs_max_V|4|-1//|1|{_pulse26}',
 'lm2678':f'sw_abs_max_V|4|-1//|1|{_pulse26}',
 'lm2679':f'sw_abs_max_V|4|-1//|1|{_pulse26}',
 'tps62175':f'sw_abs_max_V|4|-0.3//|1|{_vin3}\niout_max_A|1|//500|0.001|{_rated}',
 'tps61200':'sw_abs_max_V|5|-0.3//7|1|L',
 'tps560430':'sw_abs_max_V|4|-3.5//38|1|SW, less than 10 ns; DC -0.3 V to VIN + 0.3 V',
 'tps63001':'sw_abs_max_V|4|-0.3//7|1|L1 and L2',
 'tps62823':'sw_abs_max_V|4|-2.5//10|1|SW, AC, less than 10 ns while switching; DC -0.3 V to VIN + 0.3 V, -1 V in current limit',
 'tps61322':'sw_abs_max_V|4|-0.3//6.0|1|SW',
 'tps61099':'sw_abs_max_V|4|-0.3//6.0|1|SW',
 'tps62840':'sw_abs_max_V|6|-2.0//8.5|1|SW, AC, less than 10 ns while switching; DC -0.3 V to VIN + 0.3 V\niout_max_A|1|//750|0.001|'+_rated,
 'tps566231':'sw_abs_max_V|4|-2//20|1|SW; -5.5 to 22 V for 10 ns',
 'tps61030':'sw_abs_max_V|4|-0.3//7|1|SW',
 'lm61460':'sw_abs_max_V|4|-0.3//|1|SW to AGND and PGND; the upper limit is VIN + 0.3 V; 2 V beyond either end is allowed for up to 200 ns',
 'tps62913':'sw_abs_max_V|4|-2.5//21|1|'+_dcac,
 'tps63900':'sw_abs_max_V|4|-0.3//5.9|1|LX1 and LX2',
 'tps62743':f'sw_abs_max_V|4|-0.3//|1|{_vin3}',
 'lmr23630':'sw_abs_max_V|6|-5//42|1|SW to PGND, less than 10 ns; DC -1 V to VIN + 0.3 V',
 'lmr23625':'sw_abs_max_V|5|-5//42|1|SW to PGND, less than 10 ns; DC -1 V to VIN + 0.3 V',
 'lmr50410':'sw_abs_max_V|4|-3.5//38|1|SW, less than 10 ns; DC -0.3 V to VIN + 0.3 V',
 'tps62150':f'sw_abs_max_V|4|-0.3//|1|{_vin3}\niout_max_A|1|//1|1|{_rated}\nclock_range_kHz|1|1.25//2.5|1000|the two typical values, picked by the FSW pin|text',
 'tps61070':'sw_abs_max_V|4|-0.3//7|1|SW',
 'tps563201':f'iout_max_A|1|//3|1|{_rated}',
 'lm2734':f'iout_max_A|1|//1|1|{_rated}',
 'lm2736':f'iout_max_A|1|//750|0.001|{_rated}',
 'lm22676':f'iout_max_A|1|//3|1|{_rated}',
 'lm22670':f'iout_max_A|1|//3|1|{_rated}',
 'lm22679':f'iout_max_A|1|//5|1|{_rated}',
 'tps62170':f'iout_max_A|1|//500|0.001|{_rated}',
 'tps62160':f'iout_max_A|1|//1|1|{_rated}',
 'tps62080':f'iout_max_A|1|//1.2|1|{_rated}',
 'tps62085':f'iout_max_A|1|//3|1|{_rated}',
 'lm5017':'sw_abs_max_V|4|-1.5//|1|SW to RTN; -5 V for 100 ns; the upper limit is VIN + 0.3 V',
 'tps62148':f'iout_max_A|1|//2|1|{_rated}',
 'lm2596':f'sw_abs_max_V|5|-1//|1|{_neg1}',
 'tps63031':'sw_abs_max_V|4|-0.3//7|1|L1 and L2',
 'lmr54406':'sw_abs_max_V|4|-5.0//|1|SW to PGND, less than 10 ns; DC -0.3 V; the upper limit is VIN + 0.3 V',
 'lmr33620':'sw_abs_max_V|5|-3.5//38|1|SW to PGND, less than 100 ns; DC -0.3 V to VIN + 0.3 V',
 'lmr36006':'sw_abs_max_V|5|-0.3//66.3|1|SW to PGND, DC; -3.5 V for less than 10 ns',
 'tps61220':'sw_abs_max_V|3|-0.3//7.5|1|L',
 'tps62203':f'sw_abs_max_V|3|-0.3//|1|{_vin3}',
 'tps631000':'sw_abs_max_V|4|-2.0//7|1|LX1 and LX2, less than 10 ns; DC -0.3 to 6 V',
 'tps5450':'sw_abs_max_V|4|-0.6//40|1|PH, steady state; -1.2 V for less than 10 ns',
 'lmr16006':f'iout_max_A|1|//600|0.001|{_rated}'}
for _f,_rows in RATINGS.items():
    F[_f]['rows'] += '\n'+_rows
for _m,_p in F['lm2841']['parts'].items():
    _p['rows'] += f"\niout_max_A|1|//{300 if '2841' in _m else 600}|0.001|"+_rated


def set_by(expr,pins):
    """What sets the switching frequency, from the clock text of the family block; a wording that says nothing about it is an error."""
    if re.match(r'No (clock|fixed frequency)',expr):
        return 'none'
    if re.search(r'(FSEL|FSW) high',expr):
        return 'pin'
    if expr.startswith('RT versions'):
        return 'resistor' if 'RT' in pins.split() else 'fixed'
    if re.match(r'(Fixed|No |About|DCS-Control|t_o?n = V_OUT/V_IN x (1 us|450))',expr) or 'no setting pin' in expr:
        return 'fixed'
    if re.search(r'R_?[A-Z]|R\*C|[Rr]esistor',expr):
        return 'resistor'
    raise ValueError(f'clock_setting does not say what sets the frequency: {expr}')
# LM5155 and LM5157 wide-input boost, SEPIC and flyback parts; LM5180 PSR flyback; TPS4030x buck controllers
PACKAGE['DSS12'] = ('DSS0012B','WSON-12 (DSS0012B)',[2,3,.8],dual(12,1.9,.5,.5,.25,pad=(1,2.65)),'0.5 0.25 1.9 1 2.65')
PACKAGE['RTE'] = ('RTE0016C','WQFN-16 (RTE0016C)',[3,3,.8],quad(16,2.8,.5,.6,.24,1.68),'0.6 0.24 0.5 2.8 1.68')
_rt5155 = lambda loc,rows:dict(expr='R_T = 2.21e10/f_RT - 955 (ohm, Hz)',src='ds',loc=loc,check=rows)
_vld = lambda loc:dict(expr='V_LOAD = 1 V*(1 + R_FBT/R_FBB) (R_FBT from the output to FB, R_FBB from FB to ground)',src='ds',loc=loc,check=check_top(1.0,24,2,'R_FBT','R_FBB'))
_rows515 = '''clock_range_kHz|6|100//2200|1|typical switching frequency, recommended operating conditions
tj_max_C|6|-40//125|1|recommended operating conditions
'''
F['lm5155'] = fam(family='LM5155 and LM51551 (hiccup mode protection)',lib='SNVMBL2',lib_title='LM5155-Q1 PSpice transient model',libfile='LM5155-Q1_TRANS.LIB',
 parts={'LM5155DSSR':dict(pkg='DSS12',pins='BIAS VCC GATE PGND CS COMP AGND FB SS RT PGOOD UVLO/SYNC EP',mode='no hiccup mode',rows=''),
  'LM51551DSSR':dict(pkg='DSS12',pins='BIAS VCC GATE PGND CS COMP AGND FB SS RT PGOOD UVLO/SYNC EP',mode='hiccup mode overload protection',rows='hiccup_enable_cycles_count|7|/64/|1|overload cycles before hiccup mode',note='Model values are from the vendor model of the LM5155-Q1; the LM51551 adds hiccup mode.')},
 summary='2.97-45 V supply low-side controller for an external N-channel MOSFET, for boost, SEPIC and flyback converters, peak current mode, 100 kHz to 2.2 MHz set by a resistor, synchronizable, 1 V reference, external compensation, {mode}',
 rows='''vin_V|6|2.97//45|1|BIAS, recommended operating conditions
vin_abs_max_V|5|-0.3//50|1|BIAS
tj_abs_max_C|5|-40//150|1|junction temperature
'''+_rows515+theta(6,'63.7 61.0 32.1 2.3 31.9 11.2')+'''
shutdown_uA|6|/2.6/5|1|BIAS 12 V, UVLO 0 V
quiescent_uA|6|/480/540|1|operating, UVLO 2 V, FB at the reference, RT 220 kohm
vcc_V|6|6.5/6.85/7|1|BIAS 8 V, no load
vcc_uvlo_V|6|2.75/2.85/2.95|1|VCC rising, 63 mV hysteresis
vcc_current_limit_mA|6|35/105/|1|BIAS 10 V, VCC 0 V
en_rising_V|6|0.4/0.52/0.7|1|UVLO/SYNC pin, enable threshold
uvlo_threshold_V|7|1.425/1.5/1.575|1|UVLO rising, 50 mV hysteresis
uvlo_hyst_uA|7|4/5/6|1|UVLO 1.6 V
soft_start_current_uA|7|9/10/11|1|
clock_kHz|7|1980/2200/2420|1|RT 9.09 kohm; 100 typ (85 to 115) at 220 kohm
on_time_min_ns|7|/50/|1|RT 9.09 kohm
duty_max_pct|7|80/85/90|1|RT 9.09 kohm; 93 typ (90 to 96) at 220 kohm
current_sense_threshold_mV|7|93/100/107|1|CS to PGND
slope_compensation_uA|7|22.5/30/37.5|1|peak current out of CS, RT 220 kohm
reference_V|7|0.99/1/1.01|1|
ea_gm_uS|7|/2/|1000|
ea_source_uA|7|180//|1|COMP 1.2 V
ovp_pct|7|107/110/113|1|of the reference, FB rising; 105 typ falling
pgood_low_pct|7|87/90/93|1|of the reference, FB falling; 95 typ rising
gate_peak_A|23|/1.5/|1|source and sink|text
tsd_C|7|/175/|1|15 C hysteresis''',
 model='''model_vcc_V|6.85|VCC regulation limit|re:LIMIT\\(V\\(U7_N16821281\\),0,6\\.85\\)
model_uvlo_threshold_V|1.5|UVLO comparator|V_U8_V2 U8_N00098 0 1.5
model_uvlo_hyst_uA|5|switched current at UVLO|re:5u\\*\\{V\\(U8_UVLO_OK\\)\\}''',
 equations=dict(clock_setting=_rt5155('p. 16 eq. 5','2200 kHz: 9.09 kohm (computed), as in the table; the model has f = 1 + I*4.42e10/(1 + 1910*I) with I = 0.5 V/R_T, the same law'),output_setting=_vld('p. 22 eq. 14'),
  current_limit_setting=dict(expr='I_PEAK-CL = (100 mV - 30 uA*R_SL*(f_RT/f_SYNC)*D)/R_S',src='ds',loc='p. 21 eq. 10',check='R_S 8 mohm, R_SL 0: 12.5 A (computed)'),
  soft_start=dict(expr='boost: t_SS = C_SS/10 uA*(1 - V_SUPPLY/V_LOAD)*1 V; SEPIC: t_SS = C_SS/10 uA*1 V',src='ds',loc='p. 16 eq. 3 and 4',check='SEPIC, 0.1 uF: 10 ms (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('vout_V','no range in the sheet: the power stage outside sets it')],
 notes=['The sheet also gives thermal values on the LM5155EVM-BST board: theta_ja 40.8, psi_jt 1.5 and psi_jb 22.5 K/W (p. 6).'])
F['lm5157'] = fam(family='LM5157 (6.5 A) and LM51571 (4.33 A)',lib='SNVMC64',lib_title='LM5157 PSpice transient model',libfile='LM5157_TRANS.lib',
 parts={'LM5157RTER':dict(pkg='RTE',pins='PGND VCC BIAS PGOOD RT UVLO/SYNC/EN AGND COMP FB SS MODE SW SW SW NC PGND EP',r='6.5 A',rows='current_limit_A|8|6.5/7.5/8.5|1|LM5157|type:peak (switch)'),
  'LM51571RTER':dict(pkg='RTE',pins='PGND VCC BIAS PGOOD RT UVLO/SYNC/EN AGND COMP FB SS MODE SW SW SW NC PGND EP',r='4.33 A',rows='current_limit_A|8|4.33/5/5.67|1|LM51571|type:peak (switch)',note='Model values are from the vendor model of the LM5157, which has the higher current limit.')},
 summary='2.9-45 V supply (1.5-45 V boost input) non-synchronous converter with an integrated 45 mohm, 50 V, {r} low-side switch for boost, SEPIC and flyback, peak current mode, 100 kHz to 2.2 MHz set by a resistor, synchronizable, optional spread spectrum and hiccup mode, 1 V reference, external compensation',
 rows='''vin_V|6|2.9//45|1|BIAS, recommended operating conditions
vin_boost_V|6|1.5//45|1|boost converter input with BIAS at 2.9 V or more
vin_abs_max_V|6|-0.3//50|1|BIAS
sw_abs_max_V|6|-0.3//50|1|SW to AGND, DC
vout_V|6|//48|1|boost output, recommended; not below the input
tj_abs_max_C|6|-40//150|1|junction temperature
'''+_rows515+theta(7,'44.4 42.1 17.3 0.8 17.3 6.7')+'''
shutdown_uA|7|/2.6/5|1|BIAS 12 V, UVLO 0 V
quiescent_uA|7|/700/850|1|operating, UVLO 2.0 V, FB at the reference, RT 220 kohm
vcc_V|7|4.66/4.9/5.14|1|BIAS 8 V, 18 mA
vcc_uvlo_V|7|2.75/2.8/2.85|1|VCC rising, 0.1 V hysteresis
en_rising_V|7|0.4/0.52/0.7|1|UVLO/SYNC/EN pin, enable threshold
uvlo_threshold_V|7|1.425/1.5/1.575|1|UVLO rising, 50 mV hysteresis
uvlo_hyst_uA|7|4/5/6|1|UVLO 1.6 V
soft_start_current_uA|7|9/10/11|1|
clock_kHz|8|388/440/492|1|RT 49.3 kohm; 100 typ at 220 kohm, 2200 typ at 9.09 kohm
on_time_min_ns|8|/80/|1|RT 9.09 kohm
duty_max_pct|8|80/85/90|1|RT 9.09 kohm; 93 typ (90 to 96) at 220 kohm
reference_V|8|0.99/1/1.01|1|
ea_gm_uS|8|/2/|1000|
ea_source_uA|8|180//|1|COMP 1.2 V
current_sense_transresistance_ohm|8|/0.095/|1|change of COMP per ampere in the switch
switch_low_side_mohm|8|/45/90|1|BIAS 12 V
switch_low_side_vin3v5_mohm|8|/47/95|1|BIAS 3.5 V
ovp_pct|8|107/110/113|1|of the reference, FB rising; 105 typ falling
pgood_low_pct|8|87/90/93|1|of the reference, FB falling; 95 typ rising
hiccup_enable_cycles_count|8|/64/|1|overload cycles before hiccup mode, when MODE enables it
tsd_C|8|/175/|1|15 C hysteresis''',
 model='''model_switch_low_side_mohm|45|power switch|ron:_S1=45m
model_vcc_V|4.9|VCC regulation limit|re:LIMIT\\(V\\(U7_N16821281\\),0,4\\.9\\)
model_uvlo_threshold_V|1.5|UVLO comparator|V_U8_V2 U8_N00098 0 1.5''',
 equations=dict(clock_setting=_rt5155('p. 18 eq. 5','440 kHz: 49.3 kohm (computed), as in the table; the model has f = 1 + I*4.42e10/(1 + 1910*I) with I = 0.5 V/R_T, the same law'),output_setting=_vld('p. 23 eq. 9')),
 notes=['The sheet also gives thermal values on the LM5157EVM-BST board: theta_ja 32.7, psi_jt 0.6 and psi_jb 14.8 K/W (p. 7).'])
F['lm5180'] = fam(family='LM5180',locked=['SNVMBL6'],
 parts={'LM5180NGUR':dict(pkg='NGU',pins='SW FB VIN EN/UVLO SS/BIAS TC RSET GND EP',rows='')},
 summary='4.5-65 V input primary-side regulated (no optocoupler) flyback converter with an integrated 0.4 ohm, 100 V, 1.5 A switch, variable frequency 12 to 350 kHz with boundary conduction at heavy load, internal compensation',
 rows='''vin_V|5|4.5//65|1|recommended operating conditions
vin_abs_max_V|5|-0.3//70|1|VIN
sw_abs_max_V|5|-1.5//100|1|SW
switch_rating_V|5|//95|1|SW voltage, recommended
tj_max_C|5|-40//150|1|recommended operating conditions
tj_abs_max_C|5|-40//150|1|operating
'''+theta(5,'41.3 34.7 19.1 0.3 19.2 3.2')+'''
shutdown_uA|6|/3/|1|EN/UVLO 0 V
quiescent_uA|6|/260/350|1|active, EN/UVLO 2.5 V, RSET 1.8 V; 25 typ, 40 max with 6 V at SS/BIAS
en_standby_V|6|/0.8/1|1|EN/UVLO rising
uvlo_threshold_V|6|1.45/1.5/1.53|1|EN/UVLO rising, 0.05 V hysteresis
uvlo_hyst_uA|6|4.2/5/5.5|1|EN/UVLO 1.6 V
reference_V|6|1.191/1.21/1.224|1|RSET pin, 12.1 kohm to ground
clock_kHz|6|12//350|1|lowest and highest switching frequency; both are typical values
on_time_min_ns|6|/140/|1|
switch_low_side_mohm|6|/0.4/|1000|100 mA
soft_start_current_uA|6|/5/|1|into an external capacitor
soft_start_ms|6|/6/|1|internal
current_limit_A|6|1.23/1.5/1.73|1||type:peak (switch)
tsd_C|6|/175/|1|6 C hysteresis''',
 equations=dict(clock_setting=dict(expr='No setting pin: the frequency follows the load, 12 kHz at the lightest load to 350 kHz; boundary conduction at heavy load, discontinuous at a fixed 350 kHz in the middle, foldback at light load',src='ds',loc='p. 6 and p. 11',check='350 kHz: period 2.86 us (computed)'),
  output_setting=dict(expr='R_FB = (V_OUT + V_D)*N_PS*R_SET/1.21 V, R_SET 12.1 kohm (R_FB from SW to FB, N_PS turns ratio, V_D drop of the secondary diode)',src='ds',loc='p. 12 eq. 8',check='5 V, V_D 0.3 V, N_PS 3: 159 kohm (computed); the 5 V design on p. 21 uses 158 kohm')),
 gaps=[('vout_V','no range in the sheet: the transformer ratio and R_FB set it')])
_p4030 = 'VDD EN/SS PGOOD COMP FB BOOT HDRV SW LDRV/OC BP GND'
F['tps40303'] = fam(family='TPS40303 (300 kHz), TPS40304 (600 kHz) and TPS40305 (1.2 MHz)',lib='SLIM115',lib_title='TPS40303 PSpice transient model',
 parts={'TPS40303DRCR':dict(pkg='DRC',pins=_p4030,f='300 kHz',rows='clock_kHz|5|270/300/330|1|TPS40303\nduty_max_pct|5|90//|1|TPS40303, FB 0 V'),
  'TPS40304DRCR':dict(pkg='DRC',pins=_p4030,f='600 kHz',rows='clock_kHz|5|540/600/660|1|TPS40304\nduty_max_pct|5|90//|1|TPS40304, FB 0 V',note='Model values are from the vendor model of the TPS40303, which differs in the frequency.'),
  'TPS40305DRCR':dict(pkg='DRC',pins=_p4030,f='1.2 MHz',rows='clock_kHz|5|1.02/1.20/1.38|1000|TPS40305\nduty_max_pct|5|85//|1|TPS40305, FB 0 V',note='Model values are from the vendor model of the TPS40303, which differs in the frequency.')},
 summary='3-20 V input synchronous step-down controller for two external N-channel MOSFETs, voltage mode with input feed-forward, {f} fixed frequency with optional spread spectrum, 0.6 V reference, external compensation, overcurrent sensing across both MOSFETs, hiccup',
 rows='''vin_V|4|3//20|1|VDD, recommended operating conditions
vin_abs_max_V|4|-0.3//22|1|VDD
sw_abs_max_V|4|-3//27|1|SW; -5 V below 100 ns, 10 uJ
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//145|1|operating
'''+theta(4,'44.3 56.1 19.2 0.7 19.4 5.5')+'''
reference_V|5|594/600/606|0.001|TJ -40 to 125 C; 597 to 603 at 25 C
fb_bias_nA|5|//75|1|FB 0.6 V
shutdown_uA|5|/70/100|1|EN/SS below 0.2 V
quiescent_uA|5|/2.5/3.5|1000|not switching, FB 1 V
en_high_V|5|0.55/0.7/1|1|EN/SS
en_low_V|5|0.27/0.3/0.33|1|EN/SS
soft_start_current_uA|5|8/10/12|1|
soft_start_level_V|5|0.4/0.8/1.3|1|
bp_V|5|6.2/6.5/6.8|1|10 mA
on_time_min_ns|5|//70|1|minimum controllable pulse width, by design
dead_time_ns|5|5/25/35|1|HDRV off to LDRV on; 30 max LDRV off to HDRV on
ea_gbw_MHz|5|10/24/|1|
ea_gain_dB|5|60//|1|
gate_high_pullup_ohm|6|0.8/1.5/2.5|1|BOOT - SW 5 V, 100 mA
gate_high_pulldown_ohm|6|0.5/1/2.2|1|BOOT - SW 5 V, 100 mA
gate_low_pullup_ohm|6|0.8/1.5/2.5|1|100 mA
gate_low_pulldown_ohm|6|0.35/0.6/1.2|1|100 mA
current_sense_high_side_mV|6|360/450/580|1|drop across the high-side MOSFET, 25 C, +3000 ppm/C
current_sense_threshold_mV|6|12//300|1|drop across the low-side MOSFET, set by a resistor at LDRV/OC, 25 C, +3000 ppm/C
current_sense_offset_mV|6|-8//8|1|low side, 25 C
oc_set_current_uA|6|9.5/10/10.5|1|out of LDRV/OC during calibration, 25 C
tsd_C|6|/145/|1|20 C hysteresis''',
 model='''model_reference_V|0.6|error amplifier|V_ERROR_AMP_V3 ERROR_AMP_N132124 0 0.6
model_soft_start_current_uA|10|after calibration|re:V\\(ENDRV\\) > 0\\.5, 10u, 0
model_ramp_valley_V|0.65|the ramp rises from here by VDD/6|V_PWMOSC_V3 RAMP_VLY 0 0.65''',
 equations=dict(clock_setting=dict(expr='Fixed by the version: TPS40303 300 kHz (270 to 330), TPS40304 600 kHz (540 to 660), TPS40305 1.2 MHz (1.02 to 1.38); no setting pin',src='ds',loc='p. 5 and p. 11 section 7.3.4'),
  output_setting=dict(expr='R5 = 0.6 V*R4/(V_OUT - 0.6 V), so V_OUT = 0.6 V*(1 + R4/R5) (R4 from V_OUT to FB, 10 to 50 kohm, R5 from FB to ground)',src='ds',loc='p. 18 eq. 18',check='1.8 V with R4 10 kohm: R5 = 5 kohm, as printed'),
  current_limit_setting=dict(expr='R_OCSET = ((I_OUT(max) - I_P-P/2)*R_DS(on) - V_OCLOS)/(2*I_OCSET), I_OUT(max) the trip point; with V_OCLOS -8 mV and I_OCSET 9.5 uA for the lower limit',src='ds',loc='p. 11 eq. 2, p. 18 eq. 16 and 17',check='62.1 mV: 70.1 mV/19 uA = 3.69 kohm, as printed')),
 gaps=[('current_limit_A','set by the MOSFETs and the resistor at LDRV/OC outside; see equations.current_limit_setting'),('vout_V','no range in the sheet')],notes=['The PWM ramp amplitude is VDD/6 typ (VDD/6.6 to VDD/5.4, p. 5).'])
# LM5020 and LM5022 low-side controllers, TPS40200 P-channel buck controller, TPS43060/61 synchronous boost controllers
PACKAGE['DRB'] = ('DRB0008B','VSON-8 (DRB0008B)',[3,3,1],dual(8,2.8,.65,.6,.3,pad=(1.65,2.4)),'0.6 0.3 2.8 0.65 1.65 2.4')
_m5020 = '''model_reference_V|1.25|error amplifier|re:Ereference POS 0 TABLE \\{ V\\(vdd\\) \\} \\( \\(0,0\\) \\(1\\.25,1\\.25\\) \\)
model_current_sense_threshold_mV|500|cycle-by-cycle limit at CS|re:V\\(csramp\\)>0\\.5
model_gate_pullup_ohm|5|driver switch|re:SWdriverH VSWITCH RON=5 
model_gate_pulldown_ohm|2.6|driver switch|re:SWdriverL VSWITCH RON=2\\.6'''
_c5020 = {1:dict(expr='R_T = 1/(F*158e-12) (ohm, Hz), F the output frequency, equal to the oscillator frequency',src='ds',loc='p. 8 eq. 1',check='200 kHz: 31.6 kohm (computed), as in the table'),
 2:dict(expr='R_T = 1/(F*316e-12) (ohm, Hz), F the output frequency, half the oscillator frequency',src='ds',loc='p. 8 eq. 2',check='100 kHz: 31.6 kohm (computed); the table gives 200 kHz for the oscillator there')}
_r5020 = {1:'duty_max_pct|4|75/80/85|1|LM5020-1\nslope_compensation_mV|4|80/105/130|1|LM5020-1 only, rise at CS over the period\nclock_kHz|4|175/200/225|1|RT 31.6 kohm; 630 typ (560 to 700) at 9.76 kohm',
 2:'duty_max_pct|4|/50/|1|LM5020-2\nclock_kHz|4|175/200/225|1|oscillator, RT 31.6 kohm; 630 typ (560 to 700) at 9.76 kohm; the output switches at half of it'}
F['lm5020'] = fam(family='LM5020-1 (80 % duty) and LM5020-2 (50 % duty)',lib='SNVM011',lib_title='LM5020-1 and LM5020-2 PSpice models',
 parts={f'LM5020{_a}-{_n}/NOPB':dict(pkg=_k,pins='VIN FB COMP VCC OUT GND UVLO CS RT/SYNC SS'+_ep,rows=_r5020[_n],libfile=f'LM5020_{_n}.lib',equations=dict(clock_setting=_c5020[_n]),mode={1:'80 % maximum duty, internal slope compensation',2:'50 % maximum duty, no slope compensation'}[_n])
  for _a,_k,_ep in (('MMX','DGS10',''),('SDX','DPR',' EP')) for _n in (1,2)},
 summary='13-90 V input low-side controller for an external N-channel MOSFET, for flyback, forward, boost and SEPIC converters, peak current mode, up to 1 MHz set by a resistor, synchronizable, {mode}, 1.25 V reference, 100 V start-up regulator, 1 A driver',
 rows='''vin_V|3|13//90|1|operating ratings, VIN
vin_abs_max_V|3|-0.3//100|1|VIN
tj_max_C|3|-40//125|1|operating ratings
tj_abs_max_C|3|//150|1|junction temperature
vcc_V|3|7.4/7.7/8.0|1|VCC open
vcc_current_limit_mA|3|15/22/|1|
vcc_uvlo_falling_V|3|5.3/6.0/6.7|1|the rising threshold is 100 to 300 mV below the regulated VCC
shutdown_uA|3|/250/350|1|UVLO 0 V
quiescent_uA|3|/2/3|1000|at VCC, no load on OUT
ea_gbw_MHz|3|/4/|1|
ea_gain_dB|3|/75/|1|
reference_V|3|1.225/1.25/1.275|1|FB connected to COMP
uvlo_threshold_V|3|1.225/1.25/1.275|1|shutdown threshold
uvlo_hyst_uA|3|16/20/24|1|
current_sense_threshold_mV|3|0.45/0.5/0.55|1000|cycle by cycle, at CS
blanking_ns|3|/50/|1|leading edge
soft_start_current_uA|4|7/10/13|1|
gate_peak_A|9|/1/|1|source and sink|text
gate_high_drop_V|4|/0.25/0.75|1|VCC - OUT, 50 mA
gate_low_drop_V|4|/0.25/0.75|1|OUT, 100 mA
gate_rise_ns|4|/18/|1|1 nF
gate_fall_ns|4|/15/|1|1 nF
tsd_C|4|/165/|1|25 C hysteresis''',literal=dict(clock_range_kHz=dict(max=1000,cond='printed as an oscillator frequency range to 1 MHz; no lower end',src='ds',loc='p. 1 text',method='text')),
 model=_m5020,
 equations=dict(output_setting=dict(expr='V_OUT = 1.25 V*(1 + R_top/R_bottom) with the internal amplifier; in isolated converters the error amplifier is on the secondary side and drives COMP',src='ds',loc='p. 2 FB and COMP pins',method='text',check=check_top(1.25,12,10,'R_top','R_bottom')),
  current_limit_setting=dict(expr='I_SW(peak) = 0.5 V/R_CS',src='ds',loc='p. 8 current limit',check='0.235 ohm (2 x 0.47 ohm in parallel, p. 9): 2.1 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('on_time_min_ns','not in the data sheet; CS is blanked for 50 ns typ'),('theta_ja_K_W','no thermal table in the data sheet'),('vout_V','no range in the sheet: the power stage outside sets it')])
F['lm5022'] = fam(family='LM5022',lib='SNVMAF6',lib_title='LM5022 PSpice transient model',locked=['SNVM336'],
 parts={'LM5022MMX/NOPB':dict(pkg='DGS10',pins='VIN FB COMP VCC OUT GND UVLO CS RT/SYNC SS',rows='')},
 summary='6-60 V input low-side controller for an external N-channel MOSFET, for boost, SEPIC and flyback converters, peak current mode, up to 2.2 MHz set by a resistor, synchronizable, 1.25 V reference, external compensation, 1 A driver',
 rows='''vin_V|4|6//60|1|recommended operating conditions
vin_abs_max_V|4|-0.3//65|1|VIN
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|//150|1|junction temperature
'''+theta(4,'161.5 56 81.3 5.7 80')+'''
reference_V|5|1.225/1.25/1.275|1|
vcc_V|5|6.6/7/7.4|1|VIN 10 to 60 V, 1 mA
quiescent_uA|5|/3.5/4|1000|supply current at VCC 10 V, no load on OUT
vcc_current_limit_mA|5|15/35/|1|VCC 0 V
vcc_uvlo_V|5|/5/|1|VCC rising, 300 mV hysteresis
shutdown_uA|5|/350/450|1|UVLO 0 V
ea_gbw_MHz|5|/4/|1|
ea_gain_dB|5|/75/|1|
uvlo_threshold_V|5|1.22/1.25/1.28|1|shutdown threshold
uvlo_hyst_uA|5|16/20/24|1|
current_sense_threshold_mV|5|0.45/0.5/0.55|1000|cycle by cycle, at CS
blanking_ns|5|/65/|1|leading edge
soft_start_current_uA|5|7/10/13|1|
clock_kHz|6|525/600/675|1|RT 27.4 kohm; 200 typ at 84.5 kohm, 990 typ at 16.2 kohm
duty_max_pct|6|90/95/|1|
slope_compensation_mV|6|83/110/137|1|
gate_high_drop_V|6|/0.25/0.75|1|VCC - OUT, 50 mA
gate_low_drop_V|6|/0.25/0.75|1|OUT, 100 mA
gate_rise_ns|6|/18/|1|1 nF
gate_fall_ns|6|/15/|1|1 nF
tsd_C|6|/165/|1|25 C hysteresis''',literal=dict(clock_range_kHz=dict(max=2200,cond='printed as an oscillator frequency range up to 2.2 MHz; no lower end',src='ds',loc='p. 1 text',method='text')),
 model='''model_reference_V|1.25|error amplifier|VDCinp inp 0 1.25
model_current_sense_threshold_mV|500|cycle-by-cycle limit at CS|re:V9 34 GND DC=0\\.5
model_uvlo_hyst_uA|20|switched current at UVLO|re:I3 GND 50 DC=20u
model_soft_start_current_uA|10|soft-start current|re:ISS 53 GND DC=10u''',
 equations=dict(clock_setting=dict(expr='R_T = (1 - 8e-8*f_SW)/(f_SW*5.77e-11) (ohm, Hz)',src='ds',loc='p. 12 eq. 1',check='600 kHz: 27.5 kohm (computed); the table has 27.4 kohm; the model has f = 1/((R_T + 1386)*5.77e-11), the same law'),
  output_setting=dict(expr='V_OUT = 1.25 V*(1 + R_FB2/R_FB1) (R_FB2 from V_OUT to FB, R_FB1 from FB to ground)',src='ds',loc='p. 11 section 7.3.3 and p. 14 figure',method='text',check=check_top(1.25,40,1,'R_FB2','R_FB1')),
  current_limit_setting=dict(expr='R_SNS = L*f_SW*V_CL/((V_O - V_IN)*3*D + L*f_SW*I_LIM), V_CL 0.5 V, L in uH, f_SW in MHz; without the added slope I_LIM = 0.5 V/R_SNS',src='ds',loc='p. 21 eq. 36',check='33 uH, 0.5 MHz, V_O 40 V, V_IN 9 V, D 0.78, 3 A: 0.068 ohm (computed); the sheet goes on with 0.1 ohm')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('on_time_min_ns','not in the data sheet; CS is blanked for 65 ns typ'),('vout_V','no range in the sheet: the power stage outside sets it')])
F['tps40200'] = fam(family='TPS40200',locked=['SLVM070'],
 parts={'TPS40200DR':dict(pkg='D8',pins='RC SS COMP FB GND GDRV ISNS VDD',rows=theta(4,'109.6 54.0 49.6 11.2 49.1')),
  'TPS40200DRBR':dict(pkg='DRB',pins='RC SS COMP FB GND GDRV ISNS VDD EP',rows=theta(4,'44.2 53.6 19.8 1.1 19.9 7.9'))},
 summary='4.5-52 V input non-synchronous step-down controller for an external P-channel MOSFET, voltage mode with input feed-forward, 35 to 500 kHz set by a resistor and a capacitor, synchronizable, 0.696 V reference, external compensation, current limit by a sense resistor with hiccup',
 rows='''vin_V|4|4.5//52|1|recommended operating conditions
vin_abs_max_V|4|-0.3//52|1|VDD and ISNS
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//125|1|operating
reference_V|5|679/696/710|0.001|VDD 4.5 to 52 V, -40 to 125 C; 689 to 702 at 25 C with COMP at FB
gate_source_A|5|125/300/|0.001|driver pull-up
gate_sink_A|5|200/300/|0.001|driver pull-down
gate_drive_V|5|6/8/10|1|VDD - GDRV, VDD 12 to 52 V
quiescent_uA|5|/1.5/3.0|1000|300 kHz, driver not switching
uvlo_rising_V|5|3.8/4.25/4.5|1|-40 to 125 C
uvlo_hysteresis_mV|5|110/200/275|1|
soft_start_charge_kohm|5|65/105/170|1|internal pull-up resistance at SS
current_sense_threshold_mV|5|55/100/140|1|VDD - ISNS, -40 to 125 C
clock_range_kHz|5|35//500|1|by design
clock_kHz|5|255/300/345|1|RC 68.1 kohm and 470 pF; 100 typ at 200 kohm
on_time_min_ns|6|/200/400|1|VDD 12 V; 100 typ, 200 max at 30 V
duty_max_pct|6|90/93/|1|300 kHz, 470 pF
modulator_gain_V_V|6|8/10/12|1|modulator and power stage
fb_bias_nA|6|/100/250|1|
ea_gain_dB|6|60/80/|1|by design
ea_gbw_MHz|6|1.5/3/|1|by design''',literal=dict(vout_V=dict(min=.7,cond='printed as 700 mV to 90 % of VIN',src='ds',loc='p. 1 feature list',method='text')),
 equations=dict(clock_setting=dict(expr='f_SW = 1/(R_RC*C_RC*0.105) (Hz, ohm, F); keep V_IN/R_RC below 750 uA',src='ds',loc='p. 12 eq. 1 and 2',check='68.1 kohm and 470 pF: 298 kHz (computed); the table has 300 kHz typ'),
  output_setting=dict(expr='V_OUT = 0.696 V*(1 + R2/R1) (R2 from V_OUT to FB, R1 from FB to ground)',src='ds',loc='p. 18 eq. 7',check=check_top(.696,5,10,'R2','R1')),
  current_limit_setting=dict(expr='I_OC = 100 mV/R_ILIM*(R_F1 + R_F2)/R_F2, the peak inductor current; without the scaling divider I_OC = 100 mV/R_ILIM',src='ds',loc='p. 15 eq. 3',check='30 mohm: 3.3 A (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('shutdown_uA','not in the data sheet')])
_no43 = dict(pkg=None,pkgname='WQFN-16 with pad (RTE)',pins='RT/CLK SS COMP FB ISNS- ISNS+ VIN LDRV PGND VCC BOOT SW HDRV PGOOD EN AGND PowerPAD',nolands='the data sheet names the package RTE but has no outline or land drawing')
F['tps43060'] = fam(family='TPS43060 (7.5 V gate drive) and TPS43061 (5.5 V gate drive)',lock_note=NONE_LISTED,
 parts={'TPS43060RTER':dict(_no43,mode='7.5 V',rows='''gate_drive_V|5|/7.5/|1|VCC, VIN 12 to 38 V
gate_low_pullup_ohm|6|/2/|1|LDRV, VIN 12 to 40 V; 3 at 4.5 V
gate_low_pulldown_ohm|6|/1.2/|1|LDRV, VIN 12 to 40 V; 2 at 4.5 V
gate_high_pullup_ohm|6|/2/|1|HDRV, VIN 12 to 40 V; 2.8 at 4.5 V
gate_high_pulldown_ohm|6|/1.2/|1|HDRV, VIN 12 to 40 V; 1.9 at 4.5 V'''),
  'TPS43061RTER':dict(_no43,mode='5.5 V',rows='''gate_drive_V|5|/5.5/|1|VCC, VIN 12 to 38 V
gate_low_pullup_ohm|6|/2.5/|1|LDRV, VIN 12 to 40 V; 3 at 4.5 V
gate_low_pulldown_ohm|6|/1.6/|1|LDRV, VIN 12 to 40 V; 2 at 4.5 V
gate_high_pullup_ohm|6|/5/|1|HDRV, VIN 12 to 40 V; 5.5 at 4.5 V
gate_high_pulldown_ohm|6|/3/|1|HDRV, VIN 12 to 40 V; 3.7 at 4.5 V''')},
 summary='4.5-38 V input, up to 58 V output synchronous step-up (boost) controller for two external N-channel MOSFETs, {mode} gate drive, peak current mode, 50 kHz to 1 MHz set by a resistor, synchronizable from 300 kHz, 1.22 V reference, external compensation',
 rows='''vin_V|4|4.5//38|1|recommended operating conditions
vin_abs_max_V|4|-0.3//40|1|VIN, EN, ISNS+ and ISNS-
sw_abs_max_V|4|-0.6//60|1|SW, DC; -2 V for 10 ns
vout_V|4|//58|1|recommended; not below the input
tj_max_C|4|-40//150|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating
'''+theta(4,'65.7 42.3 18 0.9 17.9 22.7')+'''
uvlo_rising_V|5|3.9/4.1/4.3|1|VIN rising
uvlo_falling_V|5|3.7/3.9/4|1|VIN falling
quiescent_uA|5|/600/800|1|not switching, RT 115 kohm, FB 2 V
shutdown_uA|5|/1.5/5|1|EN 0.4 V
en_rising_V|5|1.12/1.21/1.29|1|EN ramping up
en_falling_V|5|1/1.14/1.28|1|EN ramping down
reference_V|5|1.195/1.22/1.244|1|TJ -40 to 150 C; 1.21 to 1.23 at 25 C
fb_bias_nA|5|/20/|1|
ea_gm_uS|5|/1.1/|1000|
ea_output_Mohm|5|/10/|1|
ea_gbw_MHz|5|/2/|1|crossover frequency
current_sense_threshold_mV|5|64/73/82|1|at 0 % duty; 50/61/72 at maximum duty
current_sense_reverse_mV|5|/3.8/|1|
clock_range_kHz|5|50//1000|1|resistor timing
sync_range_kHz|6|300//1000|1|clock at RT/CLK
clock_kHz|5|450/500/550|1|RT 115 kohm; 750 typ at 75 kohm
on_time_min_ns|6|/100/|1|LDRV, 500 kHz
off_time_min_ns|6|/250/|1|LDRV, 500 kHz
dead_time_ns|6|/65/|1|each edge, VIN 12 V; 75 at 4.5 V
soft_start_current_uA|7|/5/|1|SS 0 V
ovp_pct|7|104/107/110|1|of the reference, FB rising
pgood_low_pct|7|86/90/93|1|of the reference, FB falling
tsd_C|7|/165/|1|15 C hysteresis''',
 equations=dict(clock_setting=dict(expr='R_T (kohm) = 57500/f_SW (kHz)',src='ds',loc='p. 12 eq. 1',check='750 kHz: 76.7 kohm, as printed on p. 22'),
  output_setting=dict(expr='V_OUT = 1.22 V*(1 + R_SH/R_SL) (R_SH from V_OUT to FB, R_SL from FB to ground)',src='ds',loc='p. 14 eq. 4, p. 26 eq. 33',check='15 V with R_SL 11 kohm: R_SH = 124.2 kohm, as printed'),
  current_limit_setting=dict(expr='R_SENSE = V_CS(max)/(I_ave(max) + dI_L/2)',src='ds',loc='p. 16 eq. 10, p. 24 eq. 21',check='68 mV, 1.2 x 5.73 A: 9.89 mohm, as printed')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting')])
# UCC28700 and UCC28740 flyback controllers, UCC28910/911 flyback switchers, TPS63700 inverting converter
PACKAGE['D7'] = ('D0007A','SOIC-7 (D0007A, pin 7 missing)',[4.9,3.9,1.75],[x for x in dual(8,5.4,1.27,1.55,.6) if x[0]!='7'],'1.55 0.6 5.4 1.27')
_law = 'the control law moves the frequency between its minimum and maximum with the load'
F['ucc28700'] = fam(family='UCC28700 (cable compensation set by a resistor), UCC28701/702/703 (fixed 0, 150 and 300 mV, thermistor input)',locked=['SLUM455','SLUM617'],
 parts={'UCC28700DBVR':dict(pkg='DBV6',pins='CBC VDD DRV CS GND VS',mode='cable compensation set by a resistor',rows=''),
  **{f'UCC2870{_n}DBVR':dict(pkg='DBV6',pins='NTC VDD DRV CS GND VS',mode=f'{_v} mV cable compensation at 5 V output, thermistor input',rows=f'cable_compensation_mV|3|/{_v}/|1|at 5 V output|text\nntc_threshold_V|6|/0.95/|1|shutdown, NTC falling\nntc_current_uA|6|/105/|1|out of the pin') for _n,_v in ((1,0),(2,150),(3,300))}},
 summary='9-35 V bias supply, primary-side regulated (no optocoupler) flyback controller for an external N-channel MOSFET, constant voltage and constant current output, discontinuous conduction with valley switching, 1 to 130 kHz moved by the control law, {mode}',
 rows='''vin_V|4|9//35|1|recommended, VDD bias supply; the converter runs from the rectified mains through the transformer
vin_abs_max_V|4|//38|1|VDD
tj_max_C|4|-20//125|1|recommended operating conditions
tj_abs_max_C|4|-55//150|1|operating
'''+theta(5,'180 71.2 44.4 5.1 43.8')+'''
quiescent_uA|5|/2.1/2.65|1000|run state, DRV unloaded
quiescent_wait_uA|5|/85/110|1|wait state, DRV unloaded
startup_current_uA|5|/1/1.5|1|VDD 18 V, before start
uvlo_rising_V|5|19/21/23|1|VDD turn-on
uvlo_falling_V|5|7.7/8.1/8.45|1|VDD turn-off
reference_V|5|4.01/4.05/4.09|1|regulating level at VS, no load, TJ 25 C
fb_bias_nA|5|-0.25/0/0.25|1000|VS 4 V
current_sense_threshold_mV|5|715/750/775|1|maximum, at CS, VS 3.7 V
current_sense_min_mV|5|230/250/270|1|at CS, VS 4.35 V (light load)
short_circuit_sense_mV|6|1.4/1.5/1.6|1000|overcurrent threshold at CS
constant_current_sense_mV|5|310/319/329|1|constant-current regulation constant V_CCR
leading_edge_blanking_ns|5|195/235/275|1|CS 1 V
gate_source_A|5|20/25/|0.001|DRV 8 V, VDD 9 V
gate_pulldown_ohm|5|/6/12|1|10 mA
gate_drive_V|5|/14/16|1|DRV clamp, VDD 35 V
ovp_V|6|4.52/4.6/4.68|1|at VS, TJ 25 C
vs_run_current_uA|6|190/220/260|1|out of VS, rising; sets the mains turn-on
vs_stop_current_uA|6|70/80/95|1|out of VS, falling
clock_kHz|6|120/130/140|1|maximum, VS 3.7 V, average level (the frequency is dithered)
clock_min_kHz|6|875/1000/1100|0.001|VS 4.35 V, average level
tsd_C|6|/165/|1|''',
 equations=dict(clock_setting=dict(expr='Fixed limits, 1 to 130 kHz: '+_law+'; the transformer sets where full load sits',src='ds',loc='p. 6 switching characteristics and p. 13',method='text',check='130 kHz: period 7692 ns (computed)'),
  output_setting=dict(expr='R_S2 = R_S1*4.05 V/(N_AS*(V_OCV + V_F) - 4.05 V), R_S1 from the auxiliary winding to VS, R_S2 from VS to ground, N_AS the auxiliary to secondary turns ratio, V_F the output rectifier drop near zero current; R_S1 = V_IN(run)*1.414/(N_PA*220 uA) comes first',src='ds',loc='p. 10 eq. 1 and 2',check='R_S1 100 kohm, N_AS 4, 5 V + 0.3 V: R_S2 = 23.6 kohm (computed)'),
  current_limit_setting=dict(expr='I_PP(max) = 0.75 V/R_CS; for a constant output current I_OCC: R_CS = 0.319 V*N_PS/(2*I_OCC)*eta_XFMR',src='ds',loc='p. 11 section 8.3.1.5 and eq. 3',check='N_PS 14, 1 A, eta 0.9: R_CS = 2.01 ohm, 0.37 A peak (computed)')),
 gaps=[('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('on_time_min_ns','not in the data sheet as one number; CS is blanked for 235 ns typ'),('vout_V','no range in the sheet: the transformer outside sets it'),('shutdown_uA','no enable pin')])
F['ucc28740'] = fam(family='UCC28740',
 parts={'UCC28740DR':dict(pkg='D7',balls='1=VDD 2=VS 3=FB 4=GND 5=CS 6=DRV 8=HV',rows='')},locked=['SLUM672'],lock_note='SIMPLIS schematic file, not a readable netlist',
 summary='9-35 V bias supply, optocoupler-regulated flyback controller for an external N-channel MOSFET, constant voltage through an outside shunt regulator and constant current by primary-side sensing, discontinuous conduction with valley switching, 0.17 to 100 kHz moved by the control law, 700 V start-up switch',
 rows='''vin_V|4|9//35|1|recommended, VDD bias supply; the converter runs from the rectified mains through the transformer
vin_abs_max_V|4|//38|1|VDD
hv_abs_max_V|4|//700|1|HV start-up pin
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-55//150|1|operating
'''+theta(4,'141.5 73.8 89 23.5 88.2')+'''
startup_source_uA|5|100/250/500|1|out of VDD, HV 100 V, VDD 0 V
quiescent_uA|5|/2/2.65|1000|run state, DRV unloaded
quiescent_wait_uA|5|/95/125|1|wait state, DRV unloaded
startup_current_uA|5|/18/30|1|VDD 18 V, before start, HV source off
uvlo_rising_V|5|19/21/23|1|VDD turn-on
uvlo_falling_V|5|7.35/7.75/8.15|1|VDD turn-off
fb_input_max_uA|5|16/23/30|1|FB current for the minimum frequency
fb_input_kohm|5|10/14/18|1|FB input resistance, linearized, TJ 25 C
current_sense_threshold_mV|5|738/773/810|1|maximum, at CS, FB current 0
current_sense_min_mV|5|170/194/215|1|at CS, FB current 35 uA (light load)
short_circuit_sense_mV|5|1.4/1.5/1.6|1000|overcurrent threshold at CS
constant_current_sense_mV|5|318/330/343|1|constant-current regulation constant V_CCR
leading_edge_blanking_ns|5|180/230/280|1|CS 1 V
gate_source_A|5|20/25/|0.001|DRV 8 V, VDD 9 V
gate_pulldown_ohm|5|/6/12|1|10 mA
gate_drive_V|5|/14/16|1|DRV clamp, VDD 35 V
ovp_V|5|4.52/4.6/4.71|1|at VS, TJ 25 C
vs_run_current_uA|5|190/225/275|1|out of VS, rising; sets the mains turn-on
vs_stop_current_uA|5|70/80/100|1|out of VS, falling
clock_kHz|6|91/100/106|1|maximum, FB current 0, average level (the frequency is dithered)
clock_min_kHz|6|140/170/210|0.001|FB current 35 uA, average level
tsd_C|5|/165/|1|''',
 equations=dict(clock_setting=dict(expr='Fixed limits, 0.17 to 100 kHz: '+_law+'; the transformer sets where full load sits',src='ds',loc='p. 6 switching characteristics and p. 10',method='text',check='100 kHz: period 10000 ns (computed)'),
  output_setting=dict(expr='The shunt regulator on the secondary side and its divider set V_OUT; the VS divider sets only the overvoltage trip V_OV: R_S2 = R_S1*4.6 V/(N_AS*(V_OV - V_F) - 4.6 V), with the sign of V_F as printed',src='ds',loc='p. 14 and p. 10 eq. 2',check='R_S1 100 kohm, N_AS 4, V_OV 6 V, V_F 0.3 V: R_S2 = 25.3 kohm (computed)'),
  current_limit_setting=dict(expr='I_PP(max) = 0.773 V/R_CS; for a constant output current I_OCC: R_CS = 0.33 V*N_PS/(2*I_OCC)*eta_XFMR',src='ds',loc='p. 11 eq. 3',check='N_PS 14, 1 A, eta 0.9: R_CS = 2.08 ohm, 0.37 A peak (computed)')),
 gaps=[('reference_V','no voltage reference inside: the shunt regulator on the secondary side holds it'),('current_limit_A','set by the sense resistor outside; see equations.current_limit_setting'),('on_time_min_ns','not in the data sheet as one number; CS is blanked for 230 ns typ'),('vout_V','no range in the sheet: the transformer outside sets it'),('shutdown_uA','no enable pin')])
_r289 = lambda i,r,rh,q,w,f,ocp,sen,ton,lo,hi,irat,pul:f'''current_limit_A|10|{i}|0.001|maximum drain peak, IPK shorted to GND, TJ 25 C|type:peak
switch_low_side_mohm|9|/{r}|1000|power FET, 150 mA, TJ 25 C; {rh} ohm typ/max at 125 C
quiescent_uA|8|1.90/2.35/2.80|1000|VS {q} V, not switching
quiescent_wait_uA|8|/{w}|1|wait state, not switching, TJ 25 C
startup_current_uA|8|/65/{f}|1|before start
current_drain_ocp_A|9|{ocp}|0.001|drain overcurrent, IPK shorted to GND
current_sense_equivalent_V|10|{sen}|1|V_CSTE(max), the peak drain current times R_IPK
on_time_min_ns|10|/{ton}/|1|IPK 0.85 V
clock_min_kHz|10|{lo}|0.001|VS {hi} V
drain_peak_max_A|7|/{irat}/|0.001|recommended maximum drain peak current, printed under NOM
switch_current_abs_max_A|7|//{pul}|0.001|pulsed drain current'''
F['ucc28910'] = fam(family='UCC28910 (600 mA peak) and UCC28911 (700 mA peak)',lock_note=NONE_LISTED,
 parts={'UCC28910DR':dict(pkg='D7',balls='1=GND 2=GND 3=GND 4=IPK 5=VS 6=VDD 8=DRAIN',r='10.5 ohm, 600 mA',f='7.5 W',rows=_r289('582/600/618','10.5/12.0','18.4/21.5','3.9','200/280','90','725/850/925','532/540/548','390','360/420/490','above 4.1','600','950')),
  'UCC28911DR':dict(pkg='D7',balls='1=GND 2=GND 3=GND 4=IPK 5=VS 6=VDD 8=DRAIN',r='6.25 ohm, 700 mA',f='10 W',rows=_r289('680/700/720','6.25/7.2','11.4/13.4','3.75','190/240','80','880/980/1090','620/630/640','420','360/420/500','4.35','700','1200'))},
 summary='Mains flyback switcher with an integrated {r} peak, 700 V power FET and start-up current source, primary-side regulated (no optocoupler), constant voltage and constant current output, discontinuous conduction with valley switching, 0.42 to 115 kHz moved by the control law, up to {f} from 90 to 265 V AC in an open frame',
 rows='''sw_abs_max_V|7|//700|1|DRAIN; the pin also feeds the start-up source
tj_max_C|7|-40//125|1|recommended operating conditions
tj_abs_max_C|7|-55//150|1|operating
'''+theta(8,'102.2 39.1 54.7 5.4 54.7')+'''
uvlo_rising_V|8|9.0/9.5/10.0|1|VDD turn-on
uvlo_falling_V|8|6.0/6.5/7.0|1|VDD turn-off
uvlo_hysteresis_V|8|2.8/3.0/3.2|1|
vdd_clamp_V|9|26/28/30|1|VDD clamp, 2 mA
reference_V|9|4.01/4.05/4.09|1|regulating level at VS, no load, TJ 25 C
fb_bias_nA|9|-0.25/0.00/0.25|1000|VS 4 V
ovp_V|9|4.45/4.60/4.75|1|at VS, TJ 25 C
vs_run_current_uA|9|175/215/260|1|out of VS, rising; sets the mains turn-on
vs_stop_current_uA|9|60/75/100|1|out of VS, falling
on_time_max_us|9|13/18/24|1|at high load
switch_leakage_uA|9|//10|1|400 V and 700 V, TJ 25 C; 20 at 400 V, 125 C
clock_kHz|10|105/115/125|1|maximum
tsd_C|9|/150/|1|50 C hysteresis''',literal=dict(vin_V=dict(min=7,max=26,cond='VDD bias supply, recommended from the turn-off threshold to the clamp voltage; taken here as the highest turn-off (7 V) and the lowest clamp (26 V); the converter runs from the rectified mains',src='ds',loc='p. 7 recommended operating conditions, p. 8 and 9',method='table')),
 equations=dict(clock_setting=dict(expr='Fixed limits, 0.42 to 115 kHz: '+_law+'; the transformer sets where full load sits',src='ds',loc='p. 10 switching characteristics',method='text',check='115 kHz: period 8696 ns (computed)'),
  output_setting=dict(expr='R_S2 = 4.05 V*R_S1*N_PA/((V_OUT + V_F)*N_PS - 4.05 V*N_PA), R_S1 from the auxiliary winding to VS, R_S2 from VS to ground; R_S1 = V_RMS_EN*1.414/(N_PA*210 uA) comes first',src='ds',loc='p. 5 eq. 1 and 2',check='R_S1 100 kohm, N_PS 15, N_PA 4, 5 V + 0.3 V: R_S2 = 25.6 kohm (computed)'),
  current_limit_setting=dict(expr='I_D_PK(max) = V_CSTE(max)/R_IPK, V_CSTE(max) in current_sense_equivalent_V; IPK shorted to GND (below 200 ohm) gives the maximum; R_IPK at least 900 ohm',src='ds',loc='p. 6 eq. 3 and p. 10',check='900 ohm, 540 V: 0.6 A for the UCC28910 (computed)')),
 gaps=[('vout_V','no range in the sheet: the transformer outside sets it'),('vin_abs_max_V','printed as internally limited: VDD is clamped, 10 mA into the clamp'),('iout_max_A','given as an output power, 6 to 12 W by part, mains range and enclosure (p. 3)'),('shutdown_uA','no enable pin')])
F['tps63700'] = fam(family='TPS63700',lock_note=NONE_LISTED,
 parts={'TPS63700DRCR':dict(pkg='DRC',pins='COMP GND VIN EN IN SW PS_GND OUT FB VREF EP',rows='')},
 summary='2.7-5.5 V input, -2 to -15 V output non-synchronous inverting buck-boost converter with an integrated 1 A high-side switch, 1.38 MHz fixed-frequency PWM, external compensation, 1.213 V reference output',
 rows='''vin_V|5|2.7//5.5|1|pins VIN and IN
vin_abs_max_V|4|-0.3//6|1|VIN
vout_V|5|-15//-2|1|adjustable output, below ground
vout_abs_max_V|4|-18//|1|lowest voltage at OUT; at most 24 V between VIN and OUT
iout_max_A|1|//360|0.001|feature list; depends on the input to output voltage ratio|text
tj_max_C|4|-40//125|1|recommended operating conditions
tj_abs_max_C|4|-40//150|1|operating
'''+theta(4,'41.2 62.8 16.6 1.2 16.8 4.1')+'''
quiescent_uA|5|/330/400|1|into VIN, VIN 3.6 V, not switching
quiescent_in_pin_uA|5|/640/750|1|into IN, VOUT -5 V, not switching
shutdown_uA|5|/0.2/1.5|1|EN at GND
uvlo_V|5|2.1/2.35/2.7|1|
en_high_V|5|1.4//|1|
en_low_V|5|//0.4|1|
current_limit_A|5|860/1000/1140|0.001|VIN 2.7 to 5.5 V|type:peak (switch)
switch_high_side_mohm|5|/440/600|1|the inverter switch, IN to SW, VIN 3.6 V; 370 typ, 500 max at 5 V
duty_max_pct|5|/87.5/|1|
duty_min_pct|5|/12.5/|1|
clock_kHz|5|1250/1380/1500|1|
output_accuracy_pct|5|/3/|1|either way, PWM
reference_V|5|1.2/1.213/1.225|1|VREF pin, 10 uA; FB itself regulates to 0 V, -24 to 24 mV
fb_bias_nA|5|/2/|1|
ovp_V|5|/-19/|1|at the output
tsd_C|5|/150/|1|5 C hysteresis''',
 equations=dict(clock_setting=fixed('Fixed, 1.38 MHz typ; no setting pin','p. 5 electrical characteristics'),
  output_setting=dict(expr='V_OUT = -1.213 V*R3/R2 (R3 from V_OUT to FB, R2 from FB to VREF; FB sits at 0 V)',src='ds',loc='p. 10 eq. 1',check='R2 150 kohm, R3 619 kohm: -5.01 V (computed); the sheet gives them for -5 V')),
 gaps=[('on_time_min_ns','given as a 12.5 % minimum duty cycle, not as a time'),('sw_abs_max_V','no row for the SW pin in the ratings; OUT may go to -18 V')])


# What the later review of the version tables asked for: values by output voltage, the nominal output of the fixed versions, and what a version
# may take over from the rows of its family.
def add_rows(names,rows,drop=()):
    for f in F.values():
        for m in f['parts'].keys() & set(names):
            f['parts'][m]['rows'] += '\n'+rows
            f['parts'][m]['droprows'] = [*f['parts'][m].get('droprows',()),*drop]


for _v,_names in ((3.3,['TPS610994YFFR']),(2.5,['TPS610992YFFR']),(3.0,['TPS610993YFFR']),(3.6,['TPS610995YFFR','TPS610995DRVR']),(4.5,['TPS610996YFFR'])):
    if _v==3.3:
        _rows = "switch_low_side_mohm|5|/300/|1|VOUT 3.3 V\nswitch_high_side_mohm|5|/350/450|1|VOUT 3.3 V\ncurrent_ripple_A|5|/300/|0.001|VOUT 3.3 V"
    elif _v<3.3:
        _t = f'{_v:g} V lies between the printed rows for 3.3 and 1.8 V: '
        _rows = f"switch_low_side_mohm|5|300//400|1|{_t}their typical values\nswitch_high_side_mohm|5|350//750|1|{_t}350 typ, 450 max and 500 typ, 750 max\ncurrent_ripple_A|5|250//300|0.001|{_t}their typical values"
    else:
        _t = f'{_v:g} V lies between the printed rows for 5 and 3.3 V: '
        _rows = f"switch_low_side_mohm|5|250//300|1|{_t}their typical values\nswitch_high_side_mohm|5|300//450|1|{_t}300 typ, 350 max and 350 typ, 450 max\ncurrent_ripple_A|5|300//350|0.001|{_t}their typical values"
    add_rows(_names,_rows)
F['tps61099']['summary'] = F['tps61099']['summary'].replace('250/300 mohm switches','switches of 250/300 mohm at 5 V output (300/350 at 3.3 V)').replace('a 0.35 A current ripple','a current ripple of 0.35 A at 5 V output')
for _f,_page in (('tps61030',3),('tps62080',4),('tps62085',3),('tps62150',3),('tps62160',4),('tps62170',3),('tps63001',6),('tps62203',5)):
    for _m,_p in F[_f]['parts'].items():
        if 'vout' in _p:
            _p['rows'] += f"\noutput_V|{_page}|/{_p['vout']:g}/|1|nominal, "+{'tps63001':'from the legends of the typical curves','tps62203':'from the table of fixed versions, which gives the tolerance only'}.get(_f,'from the device table')+'|text'
F['lm3671']['parts']['LM3671MF-3.3/NOPB']['rows'] += '\noutput_V|26|/3.3/|1|nominal, from the part number; +/-4 % in PWM over -40 to 125 C (p. 6)|text'
for _f in ('lm2596','lm2576','lm2594','lm2595','tps63001','tps63031'):
    for _p in F[_f]['parts'].values():
        if 'vout' in _p:
            _p['droprows'] = [*_p.get('droprows',()),'reference_V']
            _p['rows'] = '\n'.join(r for r in _p['rows'].split('\n') if not r.startswith('reference_V'))
    F[_f]['gaps'] = [g for g in F[_f].get('gaps',[]) if g[0]!='reference_V']+[('reference_V','fixed output version: the divider is inside; the adjustable version has '+('0.5 V' if _f[0]=='t' else '1.23 V'))]
_forced = re.compile(r'forced (PWM|continuous)')
for _f in ('tps560430','lmr51430','lmr54406','lmr23630','lmr23625'):
    for _p in F[_f]['parts'].values():
        if any(_forced.search(str(_p.get(k,''))) for k in ('mode','f','m')):
            _p['droprows'] = [*_p.get('droprows',()),'quiescent_uA']
    F[_f]['gaps'] = [*F[_f].get('gaps',[]),*PFM_IQ.items()]
F['tlv62565']['gaps'] = [*F['tlv62565'].get('gaps',[]),('shutdown_uA','no enable pin; the sheet gives the row for the TLV62565')]
F['tps61030']['rows'] += '\nen_low_pct|5|//0.2|100|share of VBAT; EN and SYNC\nen_high_pct|5|0.8//|100|share of VBAT; EN and SYNC'
# Family rows that hold for the fixed-output or forced-PWM versions too, with the reason; record() refuses the others.
SHARED = {'lm3671':{'reference_V':'the sheet gives it as the internal reference of every version'},
 'tps62203':{'reference_V':'the sheet gives it as the internal reference of every version'},
 'tps62a02':{'quiescent_uA':'the sheet names the TPS62A02 and the TPS62A01 in DDC, with and without the A'}}
# Controllers whose output runs at half the oscillator frequency (50 % maximum duty cycle).
for _f in ('ucc28c43','uc3842','ucc2813-0','lm5020'):
    for _n,_p in F[_f]['parts'].items():
        if re.match(r'UCC[23]8C4[145]|UC[23]84[45]|UCC[23]813.*-[145]$|LM5020.*-2/',_n):
            _p['halved'] = True

# What the exposed pad joins, as each sheet says it.
PADS = {'tps62175':'AGND and PGND','tps61200':'PGND','tps63001':'PGND','tps54620':'GND','tps54561':'GND','tps63031':'PGND','tps61099':'GND','lmr33620':'AGND','tps62840':'GND','tps5450':'GND','lm2675':'GND',
 'lm5017':'RTN','lm5160':'AGND','lm5145':'AGND and PGND','tps54332':'GND','tps54531':'GND','lmr38010':'GND','tps63900':'GND','lmr23630':'AGND','lmr23625':'AGND','lm2735':'GND','lm22676':'GND','lm22670':'GND','lm22679':'GND',
 'tps62170':'AGND','tps62160':'AGND','tps62150':'AGND and PGND','tlv62080':'GND','tps62080':'GND','lm5175':'AGND','lm5116':'AGND and PGND','lm5155':'AGND','lm5157':'AGND','lm5180':'GND','tps43060':'AGND','tps63700':'GND',
 'lm5020':'net not named in the sheet','tps40200':'net not named in the sheet'}


def squash(s):
    return re.sub(r'\s+','',s).lower()


def library(path,name=None):
    """The text of the top-level model library in a TI model archive, and its name; name picks one of several libraries."""
    def files(z):
        for i in z.infolist():
            if i.filename.lower().endswith('.zip'):
                yield from files(zipfile.ZipFile(io.BytesIO(z.read(i))))
            elif i.filename.lower().endswith('.lib') and name in (None,i.filename.split('/')[-1]):
                yield i.filename.split('/')[-1],z.read(i)
    with zipfile.ZipFile(path) as z:
        for file,raw in files(z):
            if b'.subckt' in raw.lower() and b'$cdnencstart' not in raw.lower():
                return re.sub(r'\r?\n\+ ?',' ',raw.decode('latin1')).replace('\r',''),file
    raise ValueError(f'{path}: no readable library')


def section(key,page):
    return f'p. {page} '+('Absolute Maximum Ratings' if 'abs_max' in key else 'Thermal Information' if key.startswith(('theta','psi')) else 'Specifications')


def as_printed(value,page):
    """The spelling of a number on the page: 2.9 may stand there as 2.90."""
    on = lambda v:re.search(rf'(?<![\d.]){re.escape(v)}(?!\d|\.\d)',page)
    zeros = ('','0','00') if '.' in value else ('','.0','.00')
    return next((value+z for z in zeros if value and on(value+z)),value)


# Rows whose column the program cannot place, read on the page by eye: {sheet: 'key key'}. FAULTS collects the others, (sheet, key, state, line).
READ,FAULTS = {},[]


@functools.cache
def _table(pdf,page):
    """The words of a page and its table headings [(y, [(limit, word)])] from the top; no limits for a table with one column of values."""
    ws = check_columns.words(pdf,page)
    heads = []
    for w in ws:
        if not re.fullmatch(check_columns.HEAD['min']+'|'+check_columns.HEAD['typ'],w.text.strip('()'),re.I):
            continue
        found = [(k,u) for u in ws if abs(u.y0-w.y0)<4 for k,pattern in check_columns.HEAD.items() if re.fullmatch(pattern,u.text.strip('()'),re.I)]
        if len({k for k,_ in found})>1 and all(u.text.strip('()')[0].isupper() for _,u in found) and sum(abs(u.y0-w.y0)<4 for u in ws)<22 and not any(abs(y-w.y0)<4 for y,h in heads):
            heads.append((w.y0,sorted(found,key=lambda f:f[1].x0)))
    for w in ws:                                                                  # a table with one column of values ends the one above
        if w.text.upper() in ('UNIT','UNITS') and not any(abs(y-w.y0)<14 for y,_ in heads):
            heads.append((w.y0,[]))
    return ws,sorted(heads,key=lambda h:h[0])


def column_of(pdf,page,key,values,cond=''):
    """Where the printed values {limit: text} of a row stand: ('right'|'wrong', the line) or ('unknown', why).

    Every place on the page that holds all the numbers of the row close together is a candidate; those whose line carries the words of the key
    count before the others. The nearest heading above, by either edge or the middle, is the column of a number.
    """
    ws,heads = _table(pdf,page)
    if not heads:
        return 'unknown','no MIN, TYP, MAX heading on the page'
    said = lambda v:{v.lstrip('-+±'),v.lstrip('-+±').replace(',','')}
    signed = any('-' in v for v in values.values())
    def places(v):
        out = []
        for i,w in enumerate(ws):
            if signed and v.lstrip('0.') and ('-' in v)!=(w.text[0]=='-' or i>0 and ws[i-1].text=='-' and abs(ws[i-1].y0-w.y0)<3 and w.x0-ws[i-1].x1<5):
                continue
            m = re.fullmatch(r'[-+±]?\(?([\d.,]*\d)(?:\(\d\))?\)?(?:%|[a-zA-ZΩ°µμ/]{1,3})?',w.text)
            if m and (m[1] in said(v) or m[1].replace(',','') in said(v) or m[1].startswith('.') and '0'+m[1] in said(v)):
                out.append(w)
        return out
    names = [(k,v) for k,v in values.items() if v]
    spots = [places(v) for _,v in names]
    if not all(spots):
        return 'unknown','the number is not a word of its own'
    want = set().union(*(check_columns.tokens(check_columns.SAYS.get(t,t)) for t in key.split('_')[:-1]))
    found = []
    for first in spots[0]:
        group = [first]
        for s in spots[1:]:
            near = [w for w in s if abs(w.y0-first.y0)<30]
            if near:
                group.append(min(near,key=lambda w:(abs(w.y0-first.y0)>3,abs(w.y0-first.y0)>14,abs(w.x0-first.x0))))
        head = next((h for y,h in reversed(heads) if y<first.y0-2 and (not h or h[0][1].x0-40<min(w.x0 for w in group))),None)
        if head==[] and len(group)==len(names)==1 and first.x0>300:
            found.append((0,names[0][0]=='typ','one column of values: '+' '.join(w.text for w in ws if abs(w.y0-first.y0)<4)))
        if len(group)<len(names) or not head:
            continue
        at = []
        pitch = min(b-a for a,b in zip(*(lambda x:(x,x[1:]))(sorted(w.x0 for _,w in head))))
        for w in group:
            off,k = min((min(abs(w.x0-c.x0),abs(w.x1-c.x1),abs(w.x0+w.x1-c.x0-c.x1)/2),k) for k,c in head)
            at.append(k if off<max(.62*pitch,14) else None)
        if None in at:
            continue
        left = head[0][1].x0-4
        line = [w for w in ws if w.x0<left and abs(w.y0-first.y0)<12]
        same = ' '.join(w.text for w in ws if abs(w.y0-first.y0)<4)
        label = check_columns.tokens(' '.join(w.text for w in line))
        score = sum(1 if w in check_columns.GENERIC else 2 for w in want&label)+.7*len(check_columns.tokens(cond)&label)
        score += 7*(max(w.y0 for w in group)-min(w.y0 for w in group)<4 and len(group)>1)-1.5*(max(w.y0 for w in group)-min(w.y0 for w in group)>14)
        turned = values.get('min','').startswith('-') or values.get('max','').startswith('-')
        good = at==[k for k,_ in names] or turned and at==[dict(min='max',max='min',typ='typ')[k] for k,_ in names]
        found.append((score,good,f"{'/'.join(at)}: {same}"))
    if set(k for k,_ in names)=={'min','max'}:                                    # a range in words: -0.3 V to 40 V
        a,b = (re.escape(values[k].lstrip('-')) for k in ('min','max'))
        if m := re.search(rf'(?<![\d.]){a}0* ?(?:V|A|mA|kHz|MHz|°C)? ?to [-+]? ?{b}0*(?!\d|\.\d)[^\n]{{0,8}}',re.sub('[−–‐‑]','-',re.sub(' +',' ',text(pdf,page)))):
            return 'right','in words: '+m[0]
    if not found:
        return 'unknown','the numbers stand under no heading together'
    best = max(f[0] for f in found)
    near = [f for f in found if f[0]>=best-.8]
    good = [f for f in near if f[1]]
    return ('right',good[0][2]) if good else ('wrong',near[0][2])


def sheet(pdf,rows):
    out = {}
    for line in filter(None,rows.splitlines()):
        base,flags = line.split('|')[:5],line.split('|')[5:]
        base[2] = '/'.join(as_printed(v,text(pdf,int(base[1]))) for v in (base[2]+'//').split('/')[:3])
        out.update(declared(pdf,'|'.join(base)))
        if not base[0].startswith(('theta','psi')) and 'text' not in '|'.join(flags).split(' ; ') and base[0] not in READ.get(pdf.stem,'').split():
            state,why = column_of(pdf,int(base[1]),base[0],{k:v for k,v in zip(('min','typ','max'),base[2].split('/')) if v},base[4])
            if state!='right':
                FAULTS.append((pdf.stem,base[0],state,why))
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


@functools.cache
def names_jedec(pdf):
    """Whether the sheet itself says that its thermal metrics belong to a JEDEC board; many only cite TI's application report."""
    whole = subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True,text=True).stdout
    whole = re.sub(r'(?i)Using\s+JEDEC\s+PCB\s+Designs','',whole)
    return bool(re.search(r'(?i)JESD ?-?51|JEDEC[^\n]{0,40}(board|PCB)|(board|PCB)[^\n]{0,40}JEDEC|high-?K',whole))


def record(mpn,cache):
    file,f = next((k,v) for k,v in F.items() if mpn in v['parts'])
    p = f['parts'][mpn]
    pdf = cache/(file+'.pdf')
    date = lambda x:datetime.date.fromtimestamp(x.stat().st_mtime).isoformat()
    first = text(pdf,1)
    rev = re.search(r'\b(S[LN]\w{5,7})\s*-\s*([A-Z]+ \d{4})(?:\s*-\s*REVISED ([A-Z]+ \d{4}))?',first)
    source = lambda i,kind,url,r,path,**k:dict(id=i,kind=kind,url=url,revision=r,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),**k)
    sources = [source('ds','datasheet',DS.format(file),rev[0].replace('  ',' ') if rev else 'revision not printed on page 1',pdf)]
    keep = lambda rows,keys:'\n'.join(r for r in rows.split('\n') if r.split('|')[0] not in keys)
    params = sheet(pdf,'\n'.join([keep(f['rows'],[*p.get('droprows',()),*p.get('dropmodel',())]),p['rows'],f.get('ext','')]))
    for x in params.values():
        if 'JEDEC board' in x.get('cond','') and not names_jedec(pdf):
            x['cond'] = x['cond'].replace('JEDEC board','board not stated in the sheet')
    if 'clock' in f:
        params['clock_kHz'] = f['clock']
    fixed_out,forced = 'vout' in p,any(_forced.search(str(p.get(k,''))) for k in ('mode','f','m'))
    own = {r.split('|')[0] for r in p['rows'].split('\n')}|{*p.get('droprows',())}
    taken = {r.split('|')[0] for r in f['rows'].split('\n')}-own-SHARED.get(file,{}).keys()
    for key in [k for k in ('reference_V','vout_V') if fixed_out]+['quiescent_uA']*forced:
        if key in taken:
            raise ValueError(f'{mpn}: {key} comes from the rows of the family; give the version its own row, drop it, or say in SHARED why it holds')
    if fixed_out and 'output_V' not in params:
        raise ValueError(f'{mpn}: a fixed output needs output_V')
    params.update(f.get('literal',{}))
    if p.get('halved'):
        for a,b in (('clock_kHz','oscillator_kHz'),('clock_range_kHz','oscillator_range_kHz')):
            x = params[b] = params.pop(a)
            params[a] = dict({k:x[k]/2 for k in ('min','typ','max') if k in x},cond=f'the switching frequency of the output, half of {b}',src=x['src'],loc=x['loc'],method='computed')
    more_gaps = []
    if sw := params.get('sw_abs_max_V'):
        above = re.search(r'VIN \+ ([\d.]+) V',sw['cond'])
        level = float(above[1]) if above else 0 if re.search(r'limit is VIN\b',sw['cond']) else None
        if level is not None:
            params['sw_abs_max_above_vin_V'] = dict(max=level,cond='SW above VIN, DC; '+(f'printed as VIN + {level:g} V' if level else 'printed as VIN'),src=sw['src'],loc=sw['loc'])
        if 'max' not in sw:
            params['sw_abs_min_V'] = params.pop('sw_abs_max_V')
            more_gaps.append(dict(key='sw_abs_max_V',reason='printed relative to the input, see sw_abs_max_above_vin_V' if level is not None else 'the sheet prints a lower limit only'))
    models,notes,libname = [],[],None
    if 'lib' in f:
        number,title = f['libs'][p['lib']] if 'lib' in p else (f['lib'],f['lib_title'])
        path = cache/'models'/(number+'.zip')
        lib,libname = library(path,p.get('libfile',f.get('libfile')))
        sources.append(source('model','model',ZIP.format(number),f'{number} "{title}"',path,note=f'{libname}, plain text netlist'))
        models.append(dict(url=ZIP.format(number),kind='spice',note=f'{title}, {libname}; readable, values in the model_ parameters'))
        params.update(model_params(lib,libname,'\n'.join([keep(f.get('model',''),p.get('dropmodel',())),p.get('model','')])))
        if 'libcheck' in f and squash(f['libcheck']) not in squash(lib):
            raise ValueError(f'{mpn}: {f["libcheck"]}')
        if f.get('partly_closed'):
            notes.append('The vendor model sets the switch resistances by partly closing VSWITCH elements with a control voltage that follows VIN; that gives a value only inside PSpice, so no model_switch_ value is recorded. Use the data-sheet resistances.')
    for number in f.get('locked',[]):
        models.append(dict(url=ZIP.format(number),kind='spice',note=f.get('lock_note','encrypted PSpice library: it runs in PSpice, its values cannot be read')))
    equations = {k:(e(libname) if callable(e) else dict(e)) for k,e in {**f['equations'],**p.get('equations',{})}.items()}
    if fixed_out and 'ixed' not in equations['output_setting']['expr']:
        raise ValueError(f'{mpn}: output_setting does not say what the fixed versions do')
    if p.get('halved') and file!='lm5020':
        equations['clock_setting']['expr'] += '. For this version the law gives oscillator_kHz, and clock_kHz is half of it'
    if 'set_by' not in equations['clock_setting']:
        equations['clock_setting']['set_by'] = set_by(equations['clock_setting']['expr'],p.get('pins',''))
    if equations['clock_setting']['set_by'] not in ('fixed','none') and 'clock_range_kHz' not in params and 'clock_range_kHz' not in [k for k,_ in f.get('gaps',[])]:
        raise ValueError(f'{mpn}: the clock can be set, so it needs clock_range_kHz or a gap for it')
    if 'check' not in equations['clock_setting']:
        equations['clock_setting']['check'] = clock_check(params,f['summary'],p.get('vout'))
    gaps = [dict(key=k,reason=r) for k,r in f.get('gaps',[]) if k not in params]+more_gaps+[STOCK]
    if 'lib' not in f and 'spice_model' not in [g['key'] for g in gaps]:
        gaps.append(dict(key='model_values',reason=f.get('lock_note','the vendor model is encrypted, so no value could be read from it')))
    names = p.get('pins','')
    pins = dict(x.split('=') for x in p['balls'].split()) if 'balls' in p else {str(i+1):x for i,x in enumerate(names.split(';') if ';' in names else names.split())}
    if p['pkg']:
        drawing,name,body,lands,numbers = PACKAGE[p['pkg']]
        total = int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True).stdout)[1])
        if file in DRAWN.get(drawing,{}):
            page = DRAWN[drawing][file]
        else:
            page = next(i for i in range(total,0,-1) if drawing in (t:=text(pdf,i)) and 'LAND PATTERN EXAMPLE' in t and 'BOARD LAYOUT' in t)
            printed = text(pdf,page)
            for n in numbers.split():
                if not re.search(rf'(?<![\d.]){re.escape(n)}(?!\d|\.\d)',printed):
                    raise ValueError(f'{mpn}: {n} is not on the land drawing, p. {page}')
        package = dict(name=name,body_mm=body,pins=pins,lands_mm=lands,src='ds',loc=f'p. {page} {drawing} land pattern')
        if any(x[0]=='TAB' for x in lands):
            package['pins']['TAB'] = 'GROUND'
    else:
        package = dict(name=p['pkgname'],**({'body_mm':p['body']} if 'body' in p else {}),pins=pins,src='ds',loc=p.get('landsloc','pin functions table'))
        if 'lands' in p:
            package['lands_mm'] = p['lands']
        else:
            gaps.append(dict(key='package.lands_mm',reason=p.get('nolands',f.get('nolands'))))
    package['pins'] = {k:f'{PADS[file]} (exposed pad)' if v in ('EP','PAD','PowerPAD') else v for k,v in package['pins'].items()}
    if b := package.get('body_mm'):
        package['body_mm'] = [max(b[:2]),min(b[:2]),b[2]]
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
    for f in sorted(set(FAULTS)):
        print('column to look at:',*f)
    return bad


if __name__=='__main__':
    sys.exit(main())
