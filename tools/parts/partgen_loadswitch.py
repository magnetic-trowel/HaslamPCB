# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of switches between a supply and its load (class load_switch): load switches, USB power switches, eFuses, ideal diodes, power multiplexers.

    partgen_loadswitch.py CACHE MPN... | all [--show]          rowgen.py describes the entries

rds_on_mohm is the resistance at 25 C, vin_at_V and the current its condition names; rds_on_hot_mohm the maximum at the hot end.
rds_on_vs_vin comes from a figure or from the rows of the table (method table). reverse_leakage_uA is the current into the output
with the switch off and the output above the input; a part whose body diode conducts then has a gap. switch_leakage_uA is the input
current with the switch off of a part whose supply is another pin.
"""
import sys

import rowgen

F = {}
TI = 'Texas Instruments'
NOLIM = 'The data sheet describes no current limit; the pulsed current rating is all it gives.'
BODY = 'No reverse blocking: the body diode of the switch conducts from the output to the input.'
NORCB = 'The data sheet does not mention reverse current.'
NODIS = 'This version has no output discharge.'
RT = ('rds_on_vs_temperature','temperature_C','rds_on_mohm')
RV = ('rds_on_vs_vin','vin_V','rds_on_mohm')


def fig(kind,page,index,x,y,cond,title,*opt,sy=1):
    return (page,index,(x,y),*kind,1,sy,cond,title,*opt)


def tab(page,points,cond,name='rds_on_vs_vin',x='vin_V',y='rds_on_mohm'):
    """A curve from table rows: '1.8:105 3.6:90 5:89'."""
    return {name:dict(x=x,y=y,points=[[float(v) for v in p.split(':')] for p in points.split()],cond=cond,method='table',loc=f'p. {page} electrical characteristics')}


def ti(theta,page,pkg,jt=None,jb=None,jc=None):
    return f'theta_ja_K_W|{page}|/{theta}/|1|{pkg}, JEDEC board'+''.join(f'\n{k}|{page}|/{v}/|1|{pkg}' for k,v in (('theta_jc_top_K_W',jt),('theta_jb_K_W',jb),('theta_jc_bot_K_W',jc)) if v)


# --- Texas Instruments, one channel
rowgen.PADS['YFP4'] = ('YFP0004','DSBGA-4 (YFP0004)',[.78,.78,.5],[['A1',-.2,-.2,.23,.23],['A2',.2,-.2,.23,.23],['B1',-.2,.2,.23,.23],['B2',.2,.2,.23,.23]],'0.4 0.23')

F['ti/tps22919'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1.6 to 5.5 V, 1.5 A load switch with controlled rise, short-circuit limit and discharge pin',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|1.6//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON, QOD
iout_max_A|4|//1.5|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|2 ms, 2 % duty cycle
en_high_V|4|1//|1|
en_low_V|4|//0.35|1|
rds_on_mohm|5|/89/125|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//200|1|VIN 5 V, 200 mA, -40 to 125 C
rds_on_1V8_mohm|5|/105/300|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/8/15|1|enabled, output open, 25 C; 20 max to 125 C
shutdown_uA|5|/2/20|0.001|25 C; 800 nA max to 125 C
current_limit_A|5|/3/|1|output less than 1.5 V below the input
current_short_A|5|30/500/900|0.001|output below the short detection threshold
short_threshold_V|5|0.3/0.36/0.46|1|VIN - VOUT
tsd_C|5|/180/|1|rising
tsd_falling_C|5|/145/|1|falling
discharge_ohm|5|/24/|1|QOD pin, -40 to 125 C
rise_time_us|5|/1280/|1|VIN 5 V, 0.1 uF, 100 ohm
rise_time_1V8_us|5|/750/|1|VIN 1.8 V, 0.1 uF, 100 ohm
turn_on_us|5|/1950/|1|VIN 5 V, 0.1 uF, 100 ohm
turn_off_us|5|/6/|1|0.1 uF, 100 ohm
slew_rate_V_us|5|/3.2/|0.001|VIN 5 V, 0.1 uF, 100 ohm
'''+ti('210.7',4,'DCK','142.0','69.0'),
 gaps=dict(tj_max_C='"Internally limited": the tables run to 125 C, the shutdown is at 180 C.',reverse_leakage_uA=NORCB),
 curves=tab(5,'1.8:105 3.6:90 5:89','typical, 200 mA, 25 C'),
 figures=[fig(RT,7,2,-39.589,68.429,'typical, VIN 5 V, 200 mA; x = junction temperature','Figure 3') ],
 parts={'TPS22919DCKR':dict(pkg='DCK6',pins='IN GND ON NC QOD VOUT')})

F['ti/tps22917'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1 to 5.5 V, 2 A, 80 mOhm P-channel load switch with reverse blocking, adjustable rise and discharge pin{what}',
 rows='''channels_count|1|/1/|1|one switch
vin_V|5|1//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|VIN, VOUT, VON, QOD
iout_max_A|5|//2|1|absolute maximum continuous current
iout_pulse_A|5|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|5|1//|1|
en_low_V|5|//0.35|1|
rds_on_mohm|6|/80/100|1|VIN 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//140|1|VIN 5 V, 200 mA, -40 to 125 C
rds_on_1V8_mohm|6|/120/150|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|6|/0.5/1.0|1|enabled, output open, -40 to 85 C; 1.2 max to 125 C
reverse_threshold_A|6|/0.5/1|1|current from output to input that turns the switch off, enabled
reverse_leakage_uA|6|//1|1|input current, output above the input, -40 to 105 C
discharge_ohm|6|/150/|1|QOD pin
rise_time_us|7|/55/|1|VIN 5 V, CT open, 1 uF, 10 ohm
rise_time_1V8_us|7|/100/|1|VIN 1.8 V, CT open, 1 uF, 10 ohm
turn_on_us|7|/100/|1|VIN 5 V, CT open, 1 uF, 10 ohm
tj_max_C|5|//125|1|absolute maximum
'''+ti('183',5,'DBV','152','34'),
 gaps=dict(current_limit_A=NOLIM),
 equations={'rise_time_setting':('tr = CT*1.8 us/pF at VIN 5 V, 1.6 at 3.6 V, 1.2 at 1.8 V, 0.95 at 1.2 V, 0.6 at 1 V, for CT of 100 pF or more (200 pF at 1.2 V, 400 pF at 1 V); CT goes from the pin to VIN','p. 7 switching characteristics','CT 1000 pF at 5 V: 1800 us; the slew rate row gives 2300/1000 = 2.3 mV/us, 1740 us for 10 to 90 %')},
 curves=tab(6,'1:220 1.2:170 1.8:120 3.6:90 5:80','typical, 200 mA, 25 C'),
 figures=[fig(RT,8,3,85,81.94,'typical, VIN 5 V; x = junction temperature','Figure 7-3')],
 parts={'TPS22917DBVR':dict(pkg='DBV6',pins='VIN GND ON CT QOD VOUT',rows='shutdown_uA|6|/10/100|0.001|output at ground, -40 to 85 C; 250 nA max to 105 C'),
        'TPS22917LDBVR':dict(pkg='DBV6',pins='VIN GND ON CT QOD VOUT',what=', enabled by a low level',rows='shutdown_uA|6|/175/300|0.001|output at ground, -40 to 85 C; 400 nA max to 105 C',printed='TPS22917L',
          notes=['The L version is on while ON is low: en_low_V enables it and en_high_V disables it.'])})

F['ti/tps22918'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1 to 5.5 V, 2 A, 52 mOhm load switch with adjustable rise and discharge pin',
 rows='''channels_count|1|/1/|1|one switch
vin_V|1|1//5.5|1|features
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON
iout_max_A|4|//2|1|absolute maximum continuous current at 70 C ambient
iout_pulse_A|4|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|4|1//|1|
en_low_V|4|//0.5|1|
rds_on_mohm|5|/52/59|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//79|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|5|/55/65|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/8.7/16|1|VIN 5 V, -40 to 105 C
shutdown_uA|5|/0.5/4.5|1|VIN 5 V, -40 to 105 C
discharge_ohm|5|/24/|1|VIN 5 V, 25 C; 30 max to 105 C, 45 typ at 1.8 V
rise_time_us|6|/2540/|1|VIN 5 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
rise_time_1V8_us|6|/960/|1|VIN 1.8 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|6|/1950/|1|VIN 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_off_us|6|/2/|1|VIN 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_max_C|4|//125|1|absolute maximum
'''+ti('183.2',4,'DBV','151.6','34.1'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.55*CT + 30, us/V with CT in pF; rise time 10 to 90 % = SR*VIN; not for CT = 0','p. 14 adjustable rise time, equation 3','CT 1000 pF at 5 V: 580*5 = 2900 us; the switching table measures 2540 us')},
 figures=[fig(RT,7,2,85,64.19,'typical, VIN 5 V, 200 mA','Figure 3'),fig(RV,7,3,3.3,52.39,'typical, 200 mA, 25 C','Figure 4')],
 parts={'TPS22918DBVR':dict(pkg='DBV6',pins='VIN GND ON CT QOD VOUT')})

F['ti/tps22810'] = dict(maker=TI,family='Texas Instruments TPS22810, load switch',summary='2.7 to 18 V, {what} A, 79 mOhm load switch with adjustable rise, lockout and discharge pin',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|2.7//18|1|recommended operating conditions
vin_abs_max_V|4|-0.3//20|1|VIN, EN/UVLO
rds_on_mohm|6|/79/86|1|VIN 12 V, 200 mA, 25 C
vin_at_V|6|/12/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//115|1|VIN 12 V, 200 mA, -40 to 105 C
quiescent_uA|5|/62/80|1|VIN 12 V, -40 to 85 C; 85 max to 105 C
shutdown_uA|5|/0.5/2.3|1|VIN 12 V, -40 to 85 C; 3.8 max to 105 C
uvlo_rising_V|5|2/2.54/2.62|1|VIN
en_rising_V|5|1.13/1.23/1.3|1|EN/UVLO
en_falling_V|5|1.08/1.13/1.18|1|EN/UVLO
discharge_ohm|6|/265/350|1|QOD pin, VIN 12 V, -40 to 105 C
tsd_C|6|/160/|1|VIN 18 V
tsd_hysteresis_C|6|/30/|1|VIN 18 V|~
rise_time_us|7|/460/|1|VIN 12 V, CT 2200 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|7|/380/|1|VIN 12 V, CT 2200 pF, 0.1 uF, 10 ohm
turn_off_us|7|/3.3/|1|VIN 12 V, CT 2200 pF, 0.1 uF, 10 ohm
tj_max_C|4|//150|1|absolute maximum''',
 gaps=dict(current_limit_A='The data sheet describes no current limit.',reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 46.62/CT, V/us with CT in pF; rise time 10 to 90 % = 0.8*VIN/SR; for CT of 1 nF or more','p. 16 adjustable rise time, equation 3','CT 2200 pF: 0.0212 V/us, 453 us at 12 V; the switching table measures 460 us')},
 figures=[fig(RT,8,2,-39.63,66.79,'typical, VIN 3.3 V, 200 mA; the curves from 5 V up lie 1.6 mOhm lower','Figure 3'),fig(RV,8,3,9.001,83.02,'typical, 200 mA, 25 C','Figure 4')],
 parts={'TPS22810DBVR':dict(pkg='DBV6',pins='VIN GND EN/UVLO CT QOD VOUT',what='2',rows='iout_max_A|4|//2|1|recommended, 65 C ambient\n'+ti('182',4,'DBV','127.2','16.9')),
        'TPS22810DRVR':dict(pkg='DRV',pins='VOUT QOD CT GND EN/UVLO VIN',what='3',rows='iout_max_A|4|//3|1|recommended, 65 C ambient\n'+ti('74.6',4,'DRV','80.3','44.3'))})


def nmos_bias(page_r,ec,sw,vin,ron,hot,iq,isd,leak,dis,rise,on,theta,vih,roc,abs_page):
    """TPS22965 and TPS22975: 6 A N-channel switches with a bias pin, values at VBIAS 5 V."""
    return f'''channels_count|1|/1/|1|one switch
vin_V|{roc}|{vin}//5.7|1|recommended operating conditions: at most VBIAS, 5.7 V at its highest|~
vbias_V|{roc}|2.5//5.7|1|supply of the control circuit
vin_abs_max_V|{abs_page}|-0.3//6|1|VIN, VOUT, VBIAS, VON
iout_max_A|{abs_page}|//6|1|absolute maximum continuous current
iout_pulse_A|{abs_page}|//8|1|below 300 us, 2 % duty cycle
en_high_V|{roc}|{vih}//|1|
en_low_V|{roc}|//0.5|1|
rds_on_mohm|{ec}|{ron}|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C
vin_at_V|{ec}|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|{ec}|//{hot}|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|{ec}|{iq}|1|into VBIAS at 5 V, -40 to 105 C
shutdown_uA|{ec}|//{isd}|1|into VBIAS at 5 V, -40 to 105 C
switch_leakage_uA|{ec}|{leak}
rise_time_us|{sw}|/{rise}/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm, 10 to 90 %
turn_on_us|{sw}|/{on}/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_max_C|{abs_page}|//125|1|absolute maximum
'''+ti(*theta)


DSG = 'VIN VIN ON VBIAS GND CT VOUT VOUT'
F['ti/tps22975'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.6 to 5.5 V, 6 A, 16 mOhm N-channel load switch with bias pin and adjustable rise, {what}',
 rows=nmos_bias(5,5,7,'0.6','/16/19','25','/37/45','2.3','/0.005/5|1|into VIN at 5 V, switch off, -40 to 85 C; 10 max to 105 C',None,'1750','1450',('74.8',5,'DSG','81','44.7','16.4'),'1.05',4,4)+'\ntsd_C|5|/160/|1|rising\ntsd_hysteresis_C|5|/20/|1|',
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.43*CT + 26, us/V with CT in pF at VBIAS 5 V; rise time 10 to 90 % = SR*VIN; for CT of 100 pF or more','p. 15 adjustable rise time, equation 1','CT 1000 pF at 5 V: 456*5 = 2280 us; the switching table measures 1750 us')},
 figures=[fig(RT,8,4,84.99,18.66,'typical, VIN 5 V, VBIAS 5 V, 200 mA; x = ambient temperature','Figure 5'),fig(RV,9,0,2.5,15.49,'typical, VBIAS 5 V, 200 mA, 25 C','Figure 7')],
 parts={'TPS22975DSGR':dict(pkg='DSG',pins=DSG,what='with output discharge',rows='discharge_ohm|5|/230/300|1|VIN 5 V, -40 to 105 C'),
        'TPS22975NDSGR':dict(pkg='DSG',pins=DSG,what='without output discharge',gaps=dict(discharge_ohm=NODIS))})
F['ti/tps22965'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='0.8 to 5.5 V, 6 A, 16 mOhm N-channel load switch with bias pin and adjustable rise, {what}',
 rows=nmos_bias(6,6,8,'0.8','/16/21','25','/50/75','2','/0.005/5|1|into VIN at 5 V, switch off, -40 to 105 C',None,'1985','1600',('72.3',6,'DSG','96.1','42.1','13.2'),'1.1',5,5),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.38*CT + 34, us/V with CT in pF at VBIAS 5 V; rise time 10 to 90 % = SR*VIN; not for CT = 0','p. 17 adjustable rise time, equation 1','CT 1000 pF at 5 V: 414*5 = 2070 us; the switching table measures 1985 us')},
 curves=tab(6,'0.8:16 1.2:16 1.5:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C'),
 figures=[fig(RT,9,5,28.48,16.26,'typical, VIN 5 V, VBIAS 5 V, 200 mA','Figure 6; the curves of 0.8 to 5 V coincide')],
 parts={'TPS22965DSGR':dict(pkg='DSG',pins=DSG,what='with output discharge',rows='discharge_ohm|6|/225/300|1|VIN 5 V, 15 mA, -40 to 105 C'),
        'TPS22965NDSGR':dict(pkg='DSG',pins=DSG,what='without output discharge',gaps=dict(discharge_ohm=NODIS))})

F['ti/tps22948'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='2.5 to 5.5 V load switch with 240 mA current limit, reverse blocking and fault output',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|2.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON, VFLT
iout_max_A|4|//130|0.001|recommended output current
en_high_V|4|1//|1|
en_low_V|4|//0.35|1|
rds_on_mohm|5|/300/350|1|50 mA, 25 C; no input voltage named, the table holds at 5 V
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//500|1|50 mA, -40 to 125 C
quiescent_uA|5|/50/85|1|enabled, output open, -40 to 125 C
shutdown_uA|5|/0.3/5|1|output at ground, -40 to 125 C
current_limit_A|5|130/240/350|0.001|-40 to 125 C
limit_response_us|5|/2/|1|hard short
reverse_threshold_mV|5|/60/|1|VOUT - VIN that turns the switch off; 44 mV release
reverse_response_us|5|/3/|1|VOUT 1 V above VIN
tsd_C|5|130/150/170|1|rising
tsd_falling_C|5|100/120/140|1|falling
rise_time_us|5|/600/|1|5 V, 18 nF, 100 ohm
turn_on_us|5|/820/|1|5 V, 18 nF, 100 ohm
turn_off_us|5|/15/|1|5 V, 18 nF, 100 ohm
slew_rate_V_us|5|/6.6/|0.001|5 V, 18 nF, 100 ohm
'''+ti('213.5',4,'DCK','148.8','66.9'),
 gaps=dict(tj_max_C='"Internally limited": the tables run to 125 C, the shutdown is at 150 C.',discharge_ohm='The data sheet describes no output discharge.',
           reverse_leakage_uA='The table gives the input current with the output 1 V above it, 15 uA typical, not what the output takes.',
           rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',rds_on_vs_temperature='No figure; the table has 350 mOhm max at 25 C, 450 to 85 C and 500 to 125 C.'),
 parts={'TPS22948DCKR':dict(pkg='DCK6',pins='IN GND ON NC FLT OUT')})

F['ti/tps22916'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1 to 5.5 V, 2 A, 60 mOhm P-channel load switch with reverse blocking, {what}',
 rows='''channels_count|1|/1/|1|one switch
vin_V|4|1//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON
iout_max_A|4|//2|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|4|1//|1|
en_low_V|4|//0.35|1|
rds_on_mohm|5|/60/80|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//120|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|5|/100/125|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/0.5/1.0|1|enabled, output open, -40 to 85 C
reverse_threshold_A|5|/500/|0.001|current from output to input that turns the switch off, enabled
reverse_leakage_uA|5|//300|0.001|input current, output above the input, -40 to 85 C
tj_max_C|4|//125|1|absolute maximum
'''+ti('193',4,'YFP','2.3','36'),
 gaps=dict(current_limit_A=NOLIM),
 figures=[fig(RT,8,1,85.01,65.53,'typical, VIN 5 V; x = junction temperature','Figure 6-1'),fig(RV,8,2,3,70.43,'typical, 25 C','Figure 6-2')],
 parts={f'TPS22916{v}YFPR':dict(pkg='YFP4',pins='A1=VOUT A2=VIN B1=GND B2=ON',
          what=('fast' if 'B' in v else 'slow')+' rise, '+('no discharge' if 'N' in v else 'output discharge')+(', enabled by a low level' if 'L' in v else ''),
          rows=('shutdown_uA|5|/100/300|0.001|output at ground, -40 to 85 C' if 'L' in v else 'shutdown_uA|5|/10/100|0.001|output at ground, -40 to 85 C')
             +('' if 'N' in v else '\ndischarge_ohm|5|/150/|1|disabled')
             +('\nrise_time_us|6|/70/|1|VIN 5 V, 0.1 uF, 10 ohm\nrise_time_1V8_us|6|/130/|1|VIN 1.8 V, 0.1 uF, 10 ohm\nturn_on_us|6|/115/|1|VIN 5 V, 0.1 uF, 10 ohm' if 'B' in v else
               '\nrise_time_us|7|/800/|1|VIN 5 V, 0.1 uF, 10 ohm\nrise_time_1V8_us|7|/1400/|1|VIN 1.8 V, 0.1 uF, 10 ohm\nturn_on_us|7|/1400/|1|VIN 5 V, 0.1 uF, 10 ohm'),
          gaps=dict(discharge_ohm=NODIS) if 'N' in v else {},
          notes=['The L version is on while ON is low: en_low_V enables it and en_high_V disables it.'] if 'L' in v else [])
        for v in ('B','C','CN','BL','CL','CNL')})

rowgen.PADS.update({
 'DQC':('DQC0010A','WSON-10 (DQC0010A)',[3,2,.8],rowgen.dual(10,1.9,.5,.5,.25,pad=(.84,2.4)),'0.5 0.25 1.9 0.84 2.4'),
 'DRL8':('DRL0008A','SOT-563-8 (DRL0008A)',[2.1,1.2,.6],rowgen.dual(8,1.48,.5,.67,.3),'0.67 0.3 0.5 1.48'),
 'DRB':('DRB0008B','VSON-8 (DRB0008B)',[3,3,1],rowgen.dual(8,2.8,.65,.6,.3,pad=(1.65,2.4)),'0.6 0.3 0.65 2.8 1.65 2.4'),
 'PW8':('PW0008A','TSSOP-8 (PW0008A)',[3,4.4,1.2],rowgen.dual(8,5.8,.65,1.5,.45),'1.5 0.45 0.65 5.8'),
 'RUX':('RUX0012A','VQFN-HR-12 (RUX0012A)',[2,2.5,1],[['1',-.675,-.35,1.05,.4],['2',-.675,.35,1.05,.4],['3',-.75,1.15,.2,.6],['4',-.25,1.15,.2,.6],['5',.25,1.15,.2,.6],
        ['6',.75,1.15,.2,.6],['7',.675,.35,1.05,.4],['8',.675,-.35,1.05,.4],['9',.75,-1.15,.2,.6],['10',.25,-1.15,.2,.6],['11',-.25,-1.15,.2,.6],['12',-.75,-1.15,.2,.6]],'1.05 0.4 1.35 0.7 2.3 0.5 0.2 0.6')})
YZV4 = dict(name='DSBGA-4 (YZV)',body_mm=[.888,.888,.5],nolands='the drawing gives the ball pitch, 0.5 mm, and no lands',loc='p. 36 YZV outline (drawing)')
DPU = lambda p:dict(name='WSON-14 (DPU)',body_mm=[3,2,.8],lands_mm=rowgen.dual(14,2.05,.4,.75,.2,pad=(.9,2.5)),loc=f'p. {p} DPU land pattern (drawing)')

F['ti/tps22913'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1.4 to 5.5 V, 2 A, 60 mOhm load switch with reverse protection and lockout, {what}',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VON
iout_max_A|4|//2|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|4|1.1//|1|
en_low_V|4|//0.4|1|VIN 1.4 to 3.6 V; 0.6 max above
rds_on_mohm|5|/60/80|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//110|1|VIN 5 V, 200 mA, -40 to 85 C
rds_on_1V8_mohm|5|/74.2/100|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/2/10|1|VIN 5.25 V, -40 to 85 C
shutdown_uA|5|/1.2/10|1|VIN 5.25 V, output at ground, -40 to 85 C
uvlo_rising_V|5|//1.2|1|
uvlo_falling_V|5|0.50//|1|
reverse_response_us|5|/10/|1|VIN 5 V
reverse_leakage_uA|5|/0.3/|1|after a reverse current event, 25 C
tj_max_C|4|//125|1|absolute maximum
"""+ti('189.1',4,'YZV','1.9','36.8'),
 gaps=dict(current_limit_A=NOLIM),
 curves=tab(5,'1.5:83.9 1.8:74.2 2.5:63.4 3.3:60.7 4.2:60 5:60 5.25:60','typical, 200 mA, 25 C'),
 figures=[fig(RT,7,5,-39.9,45.87,'typical, VIN 3.3 V; the curves from 4.2 V up lie within 1 mOhm','Figure 6')],
 parts={m:dict(pkg=YZV4,pins='A1=VOUT A2=VIN B1=GND B2=ON',what=w,rows=f'reverse_threshold_mV|5|/{v}/|1|VOUT - VIN that turns the switch off\nrise_time_us|6|/{r}/|1|VIN 5 V, 0.1 uF, 10 ohm\nturn_on_us|6|/{n}/|1|VIN 5 V, 0.1 uF, 10 ohm'+('\ndischarge_ohm|5|/153/200|1|VIN 3.3 V, 30 mA, 25 C' if '3' in m[7:] else ''),
              gaps={} if '3' in m[7:] else dict(discharge_ohm=NODIS),notes=['The switch is on while ON is low: en_low_V enables it and en_high_V disables it.'] if 'low level' in w else [])
        for m,w,v,r,n in (('TPS22910AYZVR','1 us rise, enabled by a low level','44','1','2'),('TPS22912CYZVR','slow rise','54','912','840'),
                          ('TPS22913BYZVR','fast rise, output discharge','44','82','76'),('TPS22913CYZVR','slow rise, output discharge','44','838','770'))})
F['ti/tps22929d'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='1.4 to 5.5 V, 2 A, 115 mOhm load switch with reverse protection, lockout, slow rise and output discharge',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, VON
iout_max_A|3|//2|1|absolute maximum continuous current
pd_W|3|//463|0.001|25 C ambient; 185 mW at 85 C
en_high_V|4|1.1//|1|
en_low_V|4|//0.4|1|VIN 1.4 to 3.6 V; 0.6 max above
rds_on_mohm|5|/115/150|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//175|1|VIN 5 V, 200 mA, -40 to 85 C
quiescent_uA|5|/2.2/10|1|VIN 5.25 V, -40 to 85 C
shutdown_uA|5|/0.8/10|1|VIN 5.25 V, output at ground, -40 to 85 C
uvlo_rising_V|5|//1.4|1|
uvlo_falling_V|5|0.50//|1|
reverse_threshold_mV|5|/77/|1|VOUT - VIN that turns the switch off
reverse_response_us|5|/10/|1|VIN 5 V
discharge_ohm|5|/150/200|1|VIN 3.3 V, 30 mA, 25 C
rise_time_us|6|/3660/|1|VIN 5 V, 0.1 uF, 10 ohm
turn_on_us|6|/3315/|1|VIN 5 V, 0.1 uF, 10 ohm
tj_max_C|3|//125|1|absolute maximum
"""+ti('216',4,'DBV','209','131'),
 gaps=dict(current_limit_A='The data sheet describes no current limit.',reverse_leakage_uA='The table gives the threshold and the delay of the reverse protection and no leakage current.',
           rds_on_vs_temperature='Figure 5 has it; the figure reader found no grid to calibrate it by.'),
 figures=[fig(RV,7,0,3.3,113.8,'typical, 25 C','Figure 1')],
 parts={'TPS22929DDBVR':dict(pkg='DBV6',pins='VOUT GND ON VIN GND VIN')})

F['ti/tps22953'] = dict(maker=TI,family='Texas Instruments TPS2295x, load switch',summary='0.7 to 5.7 V, 5 A, 14 mOhm N-channel load switch with bias pin, accurate enable, sense input and power good, {what}',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|0.7//5.7|1|recommended operating conditions: at most VBIAS, 5.7 V at its highest|~
vbias_V|4|2.5//5.7|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, EN, SNS, PG
iout_max_A|4|//5|1|absolute maximum continuous current at 70 C ambient
iout_pulse_A|4|//7|1|below 300 us, 2 % duty cycle
en_rising_V|5|650/700/750|0.001|
en_falling_V|5|560/600/640|0.001|
rds_on_mohm|6|/14/20|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C
vin_at_V|6|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|6|//24|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
quiescent_uA|6|/34/45|1|into BIAS at 5 V, -40 to 85 C; 50 max to 105 C
shutdown_uA|6|/5/7|1|into BIAS at 5 V, -40 to 85 C; 8 max to 105 C
switch_leakage_uA|6|/0.02/4|1|into IN at 5 V, switch off, -40 to 85 C; 13 max to 105 C
tsd_C|5|130/150/170|1|rising
tsd_hysteresis_C|5|/20/|1|
rise_time_us|9|/1492/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_on_us|9|/1265/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
tj_max_C|4|-40//125|1|recommended operating junction temperature""",
 gaps=dict(current_limit_A=NOLIM),
 equations={'rise_time_setting':('SR = 0.35*CT + 20, us/V with CT in pF; rise time 10 to 90 % = 0.8*SR*VIN','p. 27 adjustable rise time, equation 4','CT 1000 pF at 5 V: 370*5*0.8 = 1480 us; the switching table measures 1492 us')},
 figures=[fig(RV,12,4,3,13.44,'typical, VBIAS 5 V, 25 C','Figure 11'),fig(RT,12,1,24.99,14.28,'typical, VIN 3.3 V, VBIAS 3.3 V','Figure 8')],
 parts={f'TPS2295{v}{k}R':dict(pkg=k,pins='IN IN BIAS EN GND CT PG SNS OUT OUT',what='output discharge' if v=='4' else 'reverse blocking when off',
          rows=(ti('65.2',5,'DQC','73.9','25.5','8.5') if k=='DQC' else ti('63.5',5,'DSQ','81.6','34.1','7.9'))+
               ('\ndischarge_ohm|6|/15/28|1|VIN 5 V, 25 C; 30 max to 105 C' if v=='4' else '\nreverse_leakage_uA|5|/0.01/2|1|input current, VOUT 5 V, VIN and EN 0 V, 25 C; 11 max to 105 C'),
          gaps=dict(reverse_leakage_uA='The comparison table lists no reverse blocking for the TPS22954.') if v=='4' else dict(discharge_ohm='The TPS22953 has no output discharge.'))
        for v in '34' for k in ('DQC','DSQ')})


def dual_bias(ec,vin,vih,vbias,ron,hot,isd,leak,theta,roc=4):
    """TPS22966 and TPS22976: two 6 A N-channel switches, values at VBIAS 5 V."""
    return f"""channels_count|1|/2/|1|two switches
vin_V|{roc}|{vin}//{vbias}|1|recommended operating conditions: at most VBIAS, {vbias} V at its highest|~
vbias_V|{roc}|2.5//{vbias}|1|supply of the control circuit
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, VBIAS, VON
iout_max_A|4|//6|1|absolute maximum continuous current of one switch
iout_pulse_A|4|//8|1|one switch, below 300 us
en_high_V|{roc}|{vih}//|1|
en_low_V|{roc}|//0.5|1|
rds_on_mohm|{ec}|{ron}|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch
vin_at_V|{ec}|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|{ec}|//{hot}|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 105 C
shutdown_uA|5|{isd}|1|into VBIAS at 5 V, -40 to 105 C
switch_leakage_uA|5|{leak}
tj_max_C|4|//125|1|absolute maximum
theta_ja_K_W|4|/{theta[0]}/|1|DPU, JEDEC board
theta_jc_top_K_W|4|/{theta[1]}/|1|DPU
theta_jb_K_W|4|/{theta[2]}/|1|DPU
theta_jc_bot_K_W|5|/{theta[3]}/|1|DPU"""


DPUPINS = 'VIN1 VIN1 ON1 VBIAS ON2 VIN2 VIN2 VOUT2 VOUT2 CT2 GND CT1 VOUT1 VOUT1'
F['ti/tps22966'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='two 0.8 to 5.5 V, 6 A, 16 mOhm N-channel load switches with bias pin, adjustable rise and output discharge',
 rows=dual_bias(5,'0.8','1.2','5.5','/16/19','23','//2','/0.5/8|1|into one VIN at 5 V, switch off, -40 to 105 C',('52.3','45.9','11.5','6.9'))+"""
quiescent_uA|5|/80/120|1|into VBIAS at 5 V, both switches on, -40 to 105 C
discharge_ohm|5|/220/300|1|VIN 5 V, 15 mA, -40 to 85 C; 330 max to 105 C
rise_time_us|7|/1720/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm
turn_on_us|7|/1310/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm""",
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 equations={'rise_time_setting':('SR = 0.32*CT + 13.7, us/V with CT in pF; rise time = SR*VIN','p. 19 adjustable rise time, equation 4','CT 1000 pF at 5 V: 333.7*5 = 1670 us; the switching table measures 1720 us')},
 curves=tab(5,'0.8:16 1.2:16 1.5:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C'),
 figures=[fig(RT,8,4,29.75,20.95,'typical, VIN 2.5 V, VBIAS 2.5 V; the figure at VBIAS 5 V shows one line','Figure 5')],
 parts={'TPS22966DPUR':dict(pkg=DPU(29),pins=DPUPINS)})
FIG76 = [fig(RT,13,6,85.02,16.45,'typical, VIN 5 V, VBIAS 5 V, 200 mA','Figure 6-12'),fig(RV,14,2,3.3,13.7,'typical, VBIAS 5 V, 200 mA, 25 C','Figure 6-14')]
F['ti/tps22976'] = dict(maker=TI,family='Texas Instruments TPS229xx, load switch',summary='two 0.6 to 5.7 V, 6 A, {what}',
 rows=dual_bias(6,'0.6','1.2','5.7','/14/18','23','/1.37/2.3','/0.005/5.5|1|into one VIN at 5 V, switch off, -40 to 85 C; 11.3 max to 105 C',('50.8','52.3','18.4','6.5'))+'\ntsd_C|6|/160/|1|rising\ntsd_hysteresis_C|6|/20/|1|',
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=BODY),
 parts={'TPS22976DPUR':dict(pkg=DPU(38),pins=DPUPINS,what='16 mOhm N-channel load switches with bias pin, adjustable rise and output discharge',
          rows='rds_on_mohm|6|/16/18|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch\nquiescent_uA|5|/37/49|1|into VBIAS at 5 V, both switches on, -40 to 85 C\ndischarge_ohm|6|/230/280|1|VIN 5 V, -40 to 105 C\nrise_time_us|8|/1770/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm\nturn_on_us|8|/2390/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm',
          curves=tab(6,'1.05:16 1.2:16 1.8:16 3.3:16 5:16','typical, VBIAS 5 V, 200 mA, 25 C; the row at 0.6 V prints 14 mOhm'),gaps=dict(rds_on_vs_temperature='Figure 6-9 has it; the figure reader found no curve in the drawing.'),equations={'rise_time_setting':('SR = 0.42*CT + 66, us/V with CT in pF; rise time = SR*VIN','p. 28 adjustable rise time, equation 4','CT 1000 pF at 5 V: 486*5 = 2430 us; the switching table measures 1770 us')}),
        'TPS22976ADPUR':dict(pkg=DPU(38),figures=FIG76,pins=DPUPINS,what='14 mOhm N-channel load switches with bias pin, fast adjustable rise and output discharge',
          rows='quiescent_uA|5|/85/106|1|into VBIAS at 5 V, both switches on, -40 to 85 C\ndischarge_ohm|6|/230/280|1|VIN 5 V, -40 to 105 C\nrise_time_us|10|/263/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm\nturn_on_us|10|/350/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm',
          equations={'rise_time_setting':('SR = 0.0606*CT + 22, us/V with CT in pF; rise time = SR*VIN','p. 28 adjustable rise time, equation 5','CT 1000 pF at 5 V: 82.6*5 = 413 us; the switching table measures 263 us')}),
        'TPS22976NDPUR':dict(pkg=DPU(38),figures=FIG76,pins=DPUPINS,what='14 mOhm N-channel load switches with bias pin and adjustable rise, no output discharge',gaps=dict(discharge_ohm=NODIS),
          rows='quiescent_uA|5|/37/48|1|into VBIAS at 5 V, both switches on, -40 to 85 C\nrise_time_us|10|/1770/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm\nturn_on_us|10|/2390/|1|VIN 5 V, VBIAS 5 V, CT 1000 pF, 0.1 uF, 10 ohm',
          equations={'rise_time_setting':('SR = 0.42*CT + 66, us/V with CT in pF; rise time = SR*VIN','p. 28 adjustable rise time, equation 4','CT 1000 pF at 5 V: 486*5 = 2430 us; the switching table measures 1770 us')})})

# --- Texas Instruments, power multiplexers and ideal diodes
NOTEMP = 'No figure against temperature: the figures against the input voltage have curves at -40, 25, 85 and 105 C, of which rds_on_vs_vin and rds_on_vs_vin_105C are two.'


def drl8(prot,tsd_page):
    """TPS2116 and LM66200, one die with two ways to select the input."""
    return f"""channels_count|1|/2/|1|two inputs, one output|~
vin_V|4|1.6//5.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//6|1|VIN1, VIN2, VOUT
iout_max_A|4|//2.5|1|absolute maximum current
iout_pulse_A|4|//4|1|1 ms, 2 % duty cycle
rds_on_mohm|{prot}|/37/46|1|VIN 5 V, 200 mA, 25 C, one path
vin_at_V|{prot}|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|{prot}|//60|1|VIN 5 V, 200 mA, -40 to 105 C
rds_on_1V8_mohm|{prot}|/41/51|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/1.32/|1|into VIN1 while it feeds the output, 25 C; 4.4 max to 105 C
shutdown_uA|5|/0.1/|1|into VIN1, both paths off, output at ground, 25 C; 2.9 max to 105 C
reverse_threshold_A|6|/1.4/4|1|current from output to input that turns the path off
reverse_threshold_mV|6|/42/70|1|VOUT - VIN, rising
reverse_response_us|6|/2/|1|VOUT 1 V above the selected input
tsd_C|6|/170/|1|
tsd_hysteresis_C|{tsd_page}|/20/|1|
switchover_us|{tsd_page if tsd_page>6 else 6}|/8/|1|VIN 5 V, 10 ohm, 10 uF
rise_time_us|{tsd_page if tsd_page>6 else 6}|/1.7/|1000|soft start, VIN 5 V, 100 ohm, 10 uF
"""+ti('111.5',4,'DRL','19.4','35.8')


RV105 = ('rds_on_vs_vin_105C',*RV[1:])
RL = ('reverse_leakage_vs_vout','vout_V','reverse_leakage_uA')
RL105 = ('reverse_leakage_vs_vout_105C',*RL[1:])
F['ti/tps2116'] = dict(maker=TI,family='Texas Instruments TPS211x, power multiplexer',summary='1.6 to 5.5 V, 2.5 A, 37 mOhm two-input power multiplexer with priority and manual selection',
 rows=drl8(6,7)+"""
reverse_leakage_uA|6|/0.01/|1|into the output, VOUT 5.5 V, one input at ground, 25 C; 0.25 max at 105 C
pr1_reference_V|6|0.92/1/1.08|1|comparator of PR1""",
 gaps=dict(tj_max_C='"Internally limited": recommended up to 105 C ambient, the shutdown is at 170 C.',current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature=NOTEMP),
 figures=[fig(RV,9,1,3.3,40.06,'typical, channel 1, 25 C','Figure 6-8'),fig(RV105,9,1,3.3,45.95,'typical, channel 1, 105 C','Figure 6-8')],
 parts={'TPS2116DRLR':dict(pkg='DRL8',pins='GND VOUT VIN1 PR1 MODE VIN2 VOUT ST')})
F['ti/lm66200'] = dict(maker=TI,family='Texas Instruments LM66xxx, ideal diode',summary='1.6 to 5.5 V, 2.5 A, 37 mOhm dual ideal diode, the higher input feeds the output',
 rows=drl8(5,6)+'\nen_threshold_V|5|0.8/1/1.2|1|ON pin, low enables',
 gaps=dict(tj_max_C='"Internally limited": recommended up to 125 C ambient, the shutdown is at 170 C.',current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',
           rds_on_vs_temperature=NOTEMP),
 calc={'reverse_leakage_uA':(dict(typ=.009,method='digitized',uncertainty='about 0.0015 uA, 0.5 % of the full scale of the figure'),'into the output, VOUT 5.5 V, VINx at ground, 25 C; 0.24 typ at 105 C','p. 8 Figure 6-7')},
 figures=[(8,1,[(5.489,9.002)],*RL,1,.001,'typical, into the output, VINx at ground, 25 C','Figure 6-7'),fig(RL105,8,1,3.3,150,'typical, into the output, VINx at ground, 105 C','Figure 6-7',sy=.001),
  fig(RV,7,5,3.3,40.06,'typical, channel 1, 25 C','Figure 6-5'),fig(RV105,7,5,3.3,45.95,'typical, channel 1, 105 C','Figure 6-5')],
 parts={'LM66200DRLR':dict(pkg='DRL8',pins='GND VOUT VIN1 ON GND VIN2 VOUT ST')})
F['ti/lm66100'] = dict(maker=TI,family='Texas Instruments LM66xxx, ideal diode',summary='1.5 to 5.5 V, 1.5 A, 79 mOhm ideal diode with reverse polarity protection; the input is compared with the CE pin',
 rows="""channels_count|1|/1/|1|one switch
vin_V|4|1.5//5.5|1|recommended operating conditions
vin_abs_max_V|4|-6//6|1|VIN; the other pins -0.3 to 6 V
iout_max_A|4|//1.5|1|absolute maximum continuous current
iout_pulse_A|4|//2.5|1|up to 120 ms, 2 % duty cycle
rds_on_mohm|5|/79/95|1|VIN 5 V, 200 mA, 25 C
vin_at_V|5|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|5|//120|1|VIN 5 V, 200 mA, -40 to 125 C
rds_on_1V8_mohm|5|/141/180|1|VIN 1.8 V, 200 mA, 25 C
quiescent_uA|5|/0.15/0.3|1|VIN 3.6 V, on, 25 C
shutdown_uA|5|/0.12/0.3|1|VIN 3.6 V, CE above VIN, 25 C
reverse_leakage_uA|5|/0.2/0.5|1|output to input, VOUT up to 5.5 V above VIN, 25 C; 8 max to 105 C
reverse_threshold_A|5|/0.5/1|1|CE tied to VOUT
ce_on_mV|5|-250/-150/-80|1|CE - VIN
ce_off_mV|5|0/35/80|1|CE - VIN
body_diode_vf_V|5|0.1/0.5/1.1|1|10 mA, switch off
turn_on_us|5|/27/|1|VIN 5 V, 100 nF, 1 kohm
tj_max_C|4|-40//125|1|absolute maximum
"""+ti('192',4,'DCK','124','52'),
 gaps=dict(current_limit_A='The data sheet describes no current limit.',discharge_ohm='The data sheet describes no output discharge.',rise_time_us='The switching table has the turn-on time and no rise time.'),
 curves=tab(5,'1.8:141 3.6:91 5:79','typical, 200 mA, 25 C'),
 figures=[fig(RT,6,3,85.01,93.49,'typical, VIN 5 V, 200 mA; x = junction temperature','Figure 4')],
 parts={'LM66100DCKR':dict(pkg='DCK6',pins='VIN GND CE NC ST VOUT')})
F['ti/tps2121'] = dict(maker=TI,family='Texas Instruments TPS212x, power multiplexer',summary='2.8 to 22 V, 4.5 A, 56 mOhm two-input power multiplexer with adjustable current limit and soft start',
 rows="""channels_count|1|/2/|1|two inputs, one output|~
vin_V|6|2.8//22|1|recommended operating conditions
vin_abs_max_V|6|-0.3//24|1|IN1, IN2, OUT
iout_max_A|6|//4.5|1|recommended continuous input current
rds_on_mohm|7|/56/70|1|input of 5 V or more, 200 mA, 25 C, one path
vin_at_V|7|/5.0/|1|lowest input of rds_on_mohm
rds_on_hot_mohm|7|//100|1|input of 5 V or more, 200 mA, -40 to 125 C
quiescent_uA|7|/300/400|1|into the input that feeds the output, -40 to 125 C
standby_uA|7|0/15/25|1|into the other input, 25 C
uvlo_rising_V|7|2.5/2.65/2.8|1|
uvlo_falling_V|7|2.4/2.55/2.7|1|
reverse_leakage_uA|7|-1//1|1|input to output, 5 V or less between them, 25 C; -80 to 80 to 125 C|~
switchover_us|7|/100/|1|
switchover_fast_us|7|/5/|1|CP2 at or above its reference
current_limit_A|8|4/4.5/5|1|RILM 22.1 kohm, -40 to 125 C
current_limit_set_A|8|1.5//5.2|1|typical limits of the table, RILM 80 to 18.7 kohm|~
limit_response_us|8|/250/|1|steady state
reverse_threshold_A|8|0.2/1/2|1|current from output to input that turns the path off
reverse_response_us|8|/10/|1|
tsd_C|8|/160/|1|rising
tj_max_C|6|-40//125|1|recommended operating junction temperature
theta_ja_K_W|6|/72.2/|1|RUX, JEDEC board
theta_jc_top_K_W|7|/38.5/|1|RUX
theta_jb_K_W|7|/15.4/|1|RUX""",
 gaps=dict(shutdown_uA='The table has the quiescent and the standby current and no current with both paths off.',discharge_ohm='The data sheet describes no output discharge.',
           rise_time_us='Set by the soft-start capacitor: equations.rise_time_setting.',rds_on_vs_temperature='No figure against temperature: Figure 7-5 against the input voltage has curves at -40, 25, 85 and 125 C, of which rds_on_vs_vin and rds_on_vs_vin_125C are two.'),
 equations={'current_limit_setting':('ILM = 65.2/RILM^0.861, A with RILM in kohm, 18 to 100 kohm','p. 13 current limit, equation 2','RILM 22.1 kohm gives 4.54 A; the table has 4.5 A'),
            'rise_time_setting':('slew rate 780 V/s at VIN 5 V, 800 at 12 V and 880 at 20 V with CSS 100 nF; 88, 92 and 92 with 1 uF; 8.8, 9.6 and 10.4 with 10 uF','p. 13 table 9-1','CSS 100 nF at 12 V: 12/800 = 15 ms')},
 figures=[fig(RV,9,5,12,56.13,'typical, 200 mA, 25 C','Figure 7-5'),fig(('rds_on_vs_vin_125C',*RV[1:]),9,5,12,77.05,'typical, 200 mA, 125 C','Figure 7-5')],
 parts={'TPS2121RUXR':dict(pkg='RUX',pins='OUT IN2 CP2 OV2 OV1 PR1 IN1 OUT ST ILIM SS GND')})
DER = lambda k,mw:dict(theta_ja_K_W=(dict(typ=rowgen.sig(1000/mw,3)),f'{k}, 1 over the printed derating factor of {mw} mW/C','p. 3 dissipation ratings'))
F['ti/tps2115a'] = dict(maker=TI,family='Texas Instruments TPS211x, power multiplexer',summary='2.8 to 5.5 V, {what} two-input power multiplexer with adjustable current limit and automatic or manual selection',revision='MARCH 2004',
 rows="""channels_count|1|/2/|1|two inputs, one output|~
vin_V|3|2.8//5.5|1|recommended; one input may be as low as 1.5 V while the other is at 2.8 V or more
vin_abs_max_V|2|-0.3//6|1|IN1, IN2, D0, D1, ILIM
vin_at_V|3|/5.0/|1|input of rds_on_mohm
en_high_V|4|2//|1|D0, D1
en_low_V|4|//0.7|1|D0, D1
quiescent_uA|4|/55/90|1|into IN1 at 5.5 V, IN2 at 3.3 V, IN1 on
shutdown_uA|4|/0.5/2|1|into IN1 at 5.5 V, IN2 at 3.3 V, both off
switch_leakage_uA|4|/0.1/5|1|IN1 to the shorted output, both off, 25 C
reverse_leakage_uA|4|/0.3/5|1|output at 5.5 V to an input at ground, both off, 25 C
uvlo_rising_V|4|/2.58/2.8|1|internal supply, the higher input
uvlo_falling_V|4|2.4/2.53/|1|internal supply, the higher input
reverse_threshold_mV|5|80/100/120|1|VOUT - VIN below which the switch closes
tsd_C|5|135//|1|in current limit
tsd_hysteresis_C|5|/10/|1|
switchover_us|5|/40/60|1|10 uF, 500 mA, 125 C
tj_max_C|2|-40//125|1|absolute maximum""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={'TPS2114APWR':dict(pkg='PW8',pins='STAT D0 D1 ILIM GND IN2 OUT IN1',what='0.75 A, 120 mOhm',calc=DER('PW',3.9),
          rows='iout_max_A|2|//0.9|1|absolute maximum continuous current\nrds_on_mohm|3|/120/140|1|both inputs 5 V, 500 mA, 25 C, one path\nrds_on_hot_mohm|3|//220|1|both inputs 5 V, 500 mA, 125 C\ncurrent_limit_A|4|0.51/0.63/0.80|1|RILIM 400 ohm\ncurrent_limit_set_A|2|0.31//0.75|1|adjustment range\nrise_time_us|5|0.5/1.0/1.5|1000|5 V, 1 uF, 500 mA, 25 C, from enable',
          figures=[fig(RT,14,0,24.5,118.8,'typical; x = junction temperature','Figure 8'),fig(RV,14,1,4.631,117.9,'typical','Figure 9')],equations={'current_limit_setting':('IL = 250/RILIM, A with RILIM in ohm','p. 17 current limiting','RILIM 400 ohm gives 0.625 A; the table has 0.63 A')}),
        **{f'TPS2115A{k}R':dict(pkg=a,pins='STAT D0 D1 ILIM GND IN2 OUT IN1',what=w,calc=DER(k,mw),
          rows=f'iout_max_A|2|//{i}|1|absolute maximum continuous current\nrds_on_mohm|3|/84/110|1|both inputs 5 V, 500 mA, 25 C, one path\nrds_on_hot_mohm|3|//150|1|both inputs 5 V, 500 mA, 125 C\ncurrent_limit_A|4|0.95/1.25/1.56|1|RILIM 400 ohm\ncurrent_limit_set_A|3|0.63//{l}|1|recommended adjustment range\nrise_time_us|5|1/1.8/3|1000|5 V, 1 uF, 500 mA, 25 C, from enable',
          figures=[fig(RT,14,0,35.1,87.62,'typical; x = junction temperature','Figure 8'),fig(RV,14,1,4.389,83.86,'typical','Figure 9')],equations={'current_limit_setting':('IL = 500/RILIM, A with RILIM in ohm','p. 17 current limiting','RILIM 400 ohm gives 1.25 A, as in the table')})
          for k,a,w,mw,i,l in (('PW','PW8','1.25 A, 84 mOhm',3.9,'1.5','1.25'),('DRB','DRB','2 A, 84 mOhm',25.0,'2.5','2'))}})

F['ti/tps2553'] = dict(maker=TI,family='Texas Instruments TPS255x, USB power switch',summary='2.5 to 6.5 V, 1.5 A power distribution switch with adjustable current limit, reverse protection and output discharge, {what}',
 rows="""channels_count|7|/1/|1|one switch|~
vin_V|5|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//7|1|IN, OUT, EN, ILIM, FAULT; -7 to 7 V from IN to OUT
iout_max_A|5|//1.5|1|recommended, TJ up to 105 C; 1.2 A up to 125 C
en_high_V|5|1.1//|1|
en_low_V|5|//0.66|1|
quiescent_uA|7|/120/150|1|VIN 6.5 V, RILIM 20 kohm, no load
shutdown_uA|7|/0.1/1|1|VIN 6.5 V, no load
current_limit_A|7|1215/1295/1375|0.001|RILIM 20 kohm, 25 C
current_limit_set_A|7|75//1700|0.001|typical limits of the table, ILIM tied to IN to RILIM 15 kohm|~
limit_response_us|7|/2/|1|VIN 5 V, short circuit
reverse_threshold_mV|7|95/135/190|1|VOUT - VIN
reverse_response_us|7|3/5/7|1000|VIN 5 V
reverse_leakage_uA|7|/0.01/1|1|VOUT 6.5 V, VIN 0 V, 25 C
uvlo_rising_V|7|/2.35/2.45|1|
uvlo_hysteresis_mV|7|/25/|1|25 C
fault_delay_ms|7|3/7.5/11|1|overcurrent
tsd_C|7|155//|1|
tsd_limit_C|7|135//|1|while limiting the current
tsd_hysteresis_C|7|/10/|1|
discharge_ohm|7|/33/|1|VIN 3.3 V, 1 mA, 25 C
rise_time_us|6|/1.1/1.5|1000|VIN 6.5 V, 1 uF, 100 ohm
turn_on_us|6|//3|1000|1 uF, 100 ohm
tj_max_C|6|-40//125|1|recommended, up to 1.2 A""",
 gaps=dict(vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 6.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',
           rds_on_vs_temperature='Figure 6-16 has curves of both packages; its axis labels are drawn, not printed, and could not be read.'),
 equations={'current_limit_setting':('IOS(nom) = 23950/RILIM^0.977, min 25230/RILIM^1.016, max 22980/RILIM^0.94, mA with RILIM in kohm','p. 17 equation 2, p. 20 equation 7','RILIM 20 kohm gives 1283 mA nominal; the table has 1295')},
 parts={m:dict(pkg=k,printed=m,what=w,pins='IN GND EN FAULT ILIM OUT' if k=='DBV6' else 'OUT ILIM FAULT EN GND IN',
          rows=('rds_on_mohm|6|/85/95|1|25 C\nrds_on_hot_mohm|6|//135|1|-40 to 125 C\n'+ti('182.6',6,'DBV','122.2','29.4')) if k=='DBV6' else
               ('rds_on_mohm|6|/100/115|1|25 C\nrds_on_hot_mohm|6|//150|1|-40 to 125 C\n'+ti('72',6,'DRV','85.3','41.3','11.1')),
          notes=['The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'] if 'low' in w else [])
        for m,k,w in (('TPS2553DBVR','DBV6','enabled by a high level'),('TPS2552DBVR','DBV6','enabled by a low level'),('TPS2553DRVR','DRV','enabled by a high level'),('TPS2552DRVR','DRV','enabled by a low level'),
                      ('TPS2553DBVR-1','DBV6','enabled by a high level, latches off after an overload'),('TPS2553DRVR-1','DRV','enabled by a high level, latches off after an overload'))})

# --- Texas Instruments, USB power switches with a fixed limit
rowgen.PADS['DGNK'] = ('DGN0008K',"HVSSOP-8 with pad (DGN0008K)",[3,3,1.1],rowgen.dual(8,4.4,.65,1.4,.45,pad=(2,3)),'1.4 0.45 0.65 4.4 2 3')
rowgen.PADS['DGK'] = ('DGK0008A','VSSOP-8 (DGK0008A)',[3,3,1.1],rowgen.dual(8,4.4,.65,1.4,.45),'1.4 0.45 0.65 4.4')
LOW = 'The switch is on while EN is low: en_low_V enables it and en_high_V disables it.'
C20 = {'0.5':dict(DBV='/97/110',hotDBV='154',ilim='0.67/0.85/1.01',tr='0.4/0.55/0.7',ton='1/1.4/1.8',th=('224.9','95.2','51.4')),
       '1':dict(DBV='/96/110',hotDBV='154',DGN='/86/100',hotDGN='140',ilim='1.3/1.55/1.8',ilim2='1.18/1.53/1.88',tr='0.4/0.55/0.7',ton='1/1.4/1.8',th=('224.9','95.2','51.4'),thn=('72.1','87.3','42.2','39.2')),
       '1.5':dict(DBV='/76/91',hotDBV='121',DGN='/69/84',hotDGN='112',ilim='1.7/2.15/2.5',ilim2='1.71/2.23/2.75',tr='0.5/0.7/1',ton='1.2/1.7/2.2',th=('220.4','89.7','46.9'),thn=('67.1','80.8','37.2','32.1')),
       '2':dict(DGN='/72/84',hotDGN='112',DGK='/72/84',hotDGK='112',ilim='2.35/2.9/3.4',tr='0.5/0.7/1',ton='1.2/1.7/2.2',thn=('67.1','80.8','37.2','32.1'),thk=('205.5','94.3','126.9'))}


def tps20xxc(amp,low,quiet,pkg):
    """One device of the comparison table on p. 3: rated current, enable level, no output discharge (-2), package."""
    c = C20[amp]
    th = {'DBV':c.get('th'),'DGN':c.get('thn'),'DGK':c.get('thk')}[pkg]
    slow = 'the 1.5 A and 2 A' if amp in ('1.5','2') else 'the 0.5 A and 1 A'
    return dict(pkg={'DBV':'DBV5'}.get(pkg,pkg),pins='OUT GND FLT EN IN' if pkg=='DBV' else 'GND IN IN EN FLT OUT OUT OUT',what=f'{amp} A power switch with fixed current limit, enabled by a {"low" if low else "high"} level, {"no " if quiet else ""}output discharge',
      rows=f"""iout_max_A|5|//{amp}|1|recommended continuous current
rds_on_mohm|7|{c[pkg]}|1|VIN 5 V, 25 C
rds_on_hot_mohm|8|//{c['hot'+pkg]}|1|VIN 4.5 to 5.5 V, -40 to 125 C
current_limit_A|7|{c['ilim2' if quiet else 'ilim']}|1|VIN 5 V, 25 C
rise_time_us|9|{c['tr']}|1000|VIN 5 V, 1 uF, 100 ohm
turn_on_us|9|{c['ton']}|1000|VIN 5 V, 1 uF, 100 ohm
"""+('' if quiet else 'discharge_ohm|7|400/470/600|1|VIN and VOUT 5 V, disabled, 25 C\n')+ti(th[0],6,pkg,th[1],th[2],th[3] if len(th)>3 else None),
      gaps=dict(discharge_ohm=NODIS) if quiet else {},notes=[LOW] if low else [],
      figures=[fig(RT,12,6,-39.99,75.88 if amp in ('0.5','1') else 53.61,f'typical, VIN 5 V, {slow} devices; x = junction temperature','Figure 6-18',dict(crossing=True))])


F['ti/tps2051c'] = dict(maker=TI,family='Texas Instruments TPS20xxC, USB power switch',summary='4.5 to 5.5 V, {what}',
 rows="""channels_count|3|/1/|1|one switch|~
vin_V|5|4.5//5.5|1|recommended operating conditions
vin_abs_max_V|5|-0.3//6|1|IN, OUT, EN, FLT; -6 to 6 V from IN to OUT
en_high_V|5|2//|1|
en_low_V|5|//0.7|1|
vin_at_V|7|/5/|1|input of rds_on_mohm
quiescent_uA|7|/60/70|1|VIN 5 V, no load, 25 C; 90 max to 125 C
shutdown_uA|7|/0.01/1|1|VIN 5 V, no load, 25 C; 10 max to 125 C
reverse_leakage_uA|7|/0.1/1|1|into the output, VOUT 5 V, VIN 0 V, 25 C; 20 max to 125 C
limit_response_us|8|/2/|1|VIN 5 V, 50 mOhm short; reference only
uvlo_rising_V|8|3.5/3.75/4|1|
uvlo_hysteresis_V|8|/0.14/|1|
fault_delay_ms|8|6/9/12|1|
tsd_C|8|155//|1|not in current limit
tsd_limit_C|8|135//|1|in current limit
tsd_hysteresis_C|8|/20/|1|
tj_max_C|5|-40//125|1|recommended operating junction temperature""",
 gaps=dict(rds_on_vs_vin='The table and the figures give no resistance against the input voltage; the range is 4.5 to 5.5 V.'),
 parts={f'TPS{n}C{k}R{s}':tps20xxc(a,low,bool(s),k) for n,a,low,s,ks in (('2041','0.5',1,'',('DBV',)),('2051','0.5',0,'',('DBV',)),('2061','1',1,'',('DBV','DGN')),('2065','1',0,'',('DBV','DGN')),
        ('2065','1',0,'-2',('DBV','DGN')),('2068','1.5',1,'',('DGN',)),('2069','1.5',0,'',('DBV','DGN')),('2069','1.5',0,'-2',('DGN',)),('2000','2',1,'',('DGN','DGK')),('2001','2',0,'',('DGN','DGK'))) for k in ks})

F['ti/tps2066'] = dict(maker=TI,family='Texas Instruments TPS206x, USB power switch',summary='2.7 to 5.5 V, {what}',
 rows="""vin_V|6|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|6|-0.3//6|1|IN, OUT, EN
iout_max_A|6|//1|1|recommended continuous current of one switch
vin_at_V|6|/5/|1|input of rds_on_mohm
en_high_V|7|2//|1|
en_low_V|7|//0.8|1|
shutdown_uA|7|/0.5/1|1|VIN 5.5 V, no load, 25 C; 5 max to 125 C
current_limit_A|7|1.1/1.5/1.9|1|VIN 5 V, enabled into a short, 25 C
rise_time_us|7|/0.6/1.5|1000|VIN 5.5 V, 1 uF, 5 ohm, 25 C
turn_on_us|7|//3|1000|100 uF, 5 ohm
uvlo_rising_V|7|2//2.6|1|
uvlo_hysteresis_mV|7|/75/|1|25 C
fault_delay_ms|7|4/8/15|1|
tsd_C|8|135//|1|
tsd_hysteresis_C|8|/10/|1|
tj_max_C|6|-40//125|1|recommended operating junction temperature""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.'),
 parts={f'TPS{n}{k}':dict(pkg=pkg,pins=('OUT GND OC EN IN' if k=='DBVR' else 'GND IN IN EN OC OUT OUT OUT' if ch==1 else 'GND IN EN1 EN2 OC2 OUT2 OUT1 OC1'),
          what=f'1 A {"" if ch==1 else "dual "}power switch with fixed current limit, enabled by a {"low" if low else "high"} level',notes=[LOW] if low else [],
          rows=f'channels_count|1|/{ch}/|1|{"one switch" if ch==1 else "two switches, one input"}|~\n'
               +('quiescent_uA|7|/75/95|1|VIN 5.5 V, no load, -40 to 125 C\nreverse_leakage_uA|7|/0/|1|into the output, VOUT 5.5 V, input at ground, 25 C\n' if ch==1 else 'quiescent_uA|7|/95/120|1|VIN 5.5 V, no load, both on, -40 to 125 C\nreverse_leakage_uA|7|/0.2/|1|into the output, VOUT 5.5 V, input at ground, 25 C\n')
               +('rds_on_mohm|6|/95/140|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\nrds_on_hot_mohm|6|//140|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\n' if k=='DBVR' else 'rds_on_mohm|6|/70/135|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\nrds_on_hot_mohm|6|//135|1|VIN 5 V or 3.3 V, 1 A, -40 to 125 C\n')
               +ti(*{'DR':('119.3',6,'D','67.6','59.6'),'DBVR':('208.6',6,'DBV','122.9','37.8'),'DGNR':('53.6',6,'DGN','58.7','35.5','6.7')}[k]),
          **(dict(figures=[fig(RT,9,4,85,107.6,'typical, DBV package, VIN 2.7 V, 1 A; x = junction temperature','Figure 6-7',dict(crossing=True))],gaps=dict(rds_on_vs_vin='The table gives one row for 3.3 and 5 V.')) if k=='DBVR' else
             dict(curves=tab(6,'2.7:75 3.3:70 5:70','typical, 1 A; the 3.3 and 5 V values are one row'),gaps=dict(rds_on_vs_temperature='Figure 6-7 is of the DBV package.'))))
        for n,ch,low in (('2061',1,1),('2065',1,0),('2062',2,1),('2066',2,0)) for k,pkg in (('DR','D8'),('DGNR','DGNK'),('DBVR','DBV5')) if ch==1 or k!='DBVR'})

F['ti/tps2561'] = dict(maker=TI,family='Texas Instruments TPS256x, USB power switch',summary='2.5 to 6.5 V, 2.5 A dual power distribution switch with adjustable current limit, enabled by a {what} level',
 rows="""channels_count|1|/2/|1|two switches, one input|~
vin_V|4|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|4|-0.3//7|1|IN, EN, ILIM, FAULT; -7 to 7 V from IN to OUT
iout_max_A|4|0//2.5|1|recommended continuous current of one switch
en_high_V|4|1.1//|1|
en_low_V|4|//0.66|1|
rds_on_mohm|5|/44/50|1|one switch, 25 C
rds_on_hot_mohm|5|//70|1|one switch, -40 to 125 C
rise_time_us|5|2/3/4|1000|VIN 6.5 V, 1 uF, 100 ohm
turn_on_us|5|//9|1000|1 uF, 100 ohm
current_limit_A|5|2590/2800/3005|0.001|RILIM 20 kohm, one switch
current_limit_set_A|5|560//2800|0.001|typical limits of the table, RILIM 100 to 20 kohm|~
limit_response_us|5|/3.5/|1|VIN 5 V; reference only
quiescent_uA|6|/100/125|1|VIN 6.5 V, RILIM 20 kohm, no load
shutdown_uA|6|/0.1/2.0|1|VIN 6.5 V, no load
reverse_leakage_uA|6|/0.01/1.0|1|into the output, VOUT 6.5 V, VIN 0 V, 25 C
uvlo_rising_V|6|/2.35/2.45|1|
uvlo_hysteresis_mV|6|/35/|1|25 C
fault_delay_ms|6|6/9/13|1|overcurrent
tsd_C|6|155//|1|
tsd_limit_C|6|135//|1|in current limit
tsd_hysteresis_C|6|/20/|1|
tj_max_C|4|-40//125|1|recommended operating junction temperature
"""+ti('47.8',5,'DRC','66.2','22.4','4.9'),
 gaps=dict(vin_at_V='The table names no input voltage: rds_on_mohm holds over the recommended 2.5 to 6.5 V.',rds_on_vs_vin='The table and the figures give no resistance against the input voltage.',
           rds_on_vs_temperature='Figure 7-9 has it; its curve is drawn in separate pieces the figure reader does not join.',discharge_ohm='The data sheet describes no output discharge.'),
 equations={'current_limit_setting':('IOS(nom) = 56000/RILIM, min 61200/RILIM^1.056, max 52850/RILIM^0.957, mA with RILIM in kohm','p. 14 equation 1','RILIM 20 kohm gives 2800 mA, as in the table')},
 parts={'TPS2560DRCR':dict(pkg='DRC',pins='GND IN IN EN1 EN2 FAULT2 ILIM OUT2 OUT1 FAULT1',what='low',notes=[LOW]),'TPS2561DRCR':dict(pkg='DRC',pins='GND IN IN EN1 EN2 FAULT2 ILIM OUT2 OUT1 FAULT1',what='high')})

# --- Texas Instruments, eFuses
F['ti/tps25200'] = dict(maker=TI,family='Texas Instruments TPS25200, eFuse',summary='2.5 to 6.5 V eFuse, 2.6 A, 60 mOhm, adjustable current limit, output clamp at 5.4 V and input lockout at 7.6 V, stands 20 V',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|2.5//6.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//20|1|IN; the other pins -0.3 to 7 V
iout_max_A|4|//2.6|1|recommended continuous current
rds_on_mohm|4|/60/70|1|VIN 2.5 to 5 V, 2.5 A, 25 C
rds_on_hot_mohm|4|/60/99|1|VIN 2.5 to 5 V, 2.5 A, -40 to 125 C
vin_at_V|4|/5/|1|highest input of rds_on_mohm
en_high_V|4|//1.9|1|largest turn-on threshold
en_low_V|4|0.6//|1|smallest turn-off threshold
discharge_ohm|4|/480/625|1|VOUT 5 V, disabled
current_limit_A|4|2773/2952/3127|0.001|RILIM 33 kohm
quiescent_uA|5|/143/200|1|VIN 5 V, RILIM 33 kohm, no load
shutdown_uA|5|/0.8/5|1|VIN 5 V
reverse_leakage_uA|5|/3/5|1|into the output, VOUT 6.5 V, VIN and EN 0 V, 25 C
vin_ovp_V|5|6.8/7.6/8.45|1|input lockout, rising
clamp_V|5|5.25/5.4/5.55|1|output at VIN 6.5 V, 1 uF, 100 ohm
uvlo_rising_V|5|/2.35/2.45|1|
uvlo_hysteresis_mV|5|/30/|1|reference only
tsd_C|5|155//|1|
tsd_limit_C|5|135//|1|in current limit
tsd_hysteresis_C|5|/20/|1|
rise_time_us|6|/2.05/3.2|1000|1 uF, 100 ohm
turn_on_us|6|/5.12/7.3|1000|VIN 2.5 to 5 V, 1 uF, 100 ohm
limit_response_us|6|/3.5/|1|VIN 5 V; reference only
fault_delay_ms|6|5/8/12|1|overcurrent
tj_max_C|4|-40//125|1|recommended operating junction temperature
"""+ti('66.5',4,'DRV','83.4','36.1','7.6'),
 gaps=dict(rds_on_vs_vin='The table gives one value for inputs of 2.5 to 5 V.'),
 equations={'current_limit_setting':('IOS(nom) = 98322/RILIM^1.003, max 96754/RILIM^0.985 + 30, min 97399/RILIM^1.015 - 30, mA with RILIM in kohm, 33 to 1100 kohm','p. 16 equation 1','RILIM 33 kohm gives 2948 mA, max 3120, min 2771; the table has 2952, 3127 and 2773')},
 figures=[fig(RT,7,4,24.97,59.93,'typical, VIN 5 V; x = junction temperature','Figure 5-4',dict(crossing=True))],
 parts={'TPS25200DRVR':dict(pkg='DRV',pins='OUT ILIM FAULT EN GND IN')})

rowgen.PADS['RPW'] = ('RPW0010A','VQFN-HR-10 (RPW0010A)',[2,2,1],[x for n,a,b in (('1',-1,-1),('4',-1,1),('7',1,1),('10',1,-1)) for x in ([n,.9*a,.7*b,.6,.3],[n,.725*a,.875*b,.25,.65])]
    +[['2',-.9,-.225,.6,.25],['3',-.9,.225,.6,.25],['5',-.25,0,.3,2.4],['6',.25,0,.3,2.4],['8',.9,.225,.6,.25],['9',.9,-.225,.6,.25]],'1.8 1.45 0.475 0.25 0.225 2.4 0.3 0.65 0.6')
rowgen.PADS['DDF'] = ('DDF0008A','SOT-23-8 thin (DDF0008A)',[2.9,1.6,1.1],rowgen.dual(8,2.6,.65,1.05,.45),'1.05 0.45 0.65 2.6')


def tps25947(overvoltage,limit,latch,iq,fault):
    return dict(pkg='RPW',pins='EN/UVLO '+('OVCSEL' if overvoltage=='clamp' else 'OVLO')+' '+('AUXOFF FLT' if fault else 'PG PGTH')+' IN OUT DVDT GND ILM ITIMER',
      what=f'{"output clamp selected by a pin" if overvoltage=="clamp" else "adjustable overvoltage lockout"}, {limit}, {"latches off" if latch else "retries"} after a fault',
      rows=f'quiescent_uA|9|/{iq}/610|1|VIN 12 V, output open, -40 to 125 C\n'+('clamp_V|9|13.0/13.79/14.6|1|output while clamping, OVCSEL 390 kohm to ground, 10 mA; 3.82 typical with the pin at ground, 5.68 open|~' if overvoltage=='clamp' else 'ovlo_rising_V|9|1.183/1.20/1.223|1|at the OVLO pin'))


F['ti/tps25947'] = dict(maker=TI,family='Texas Instruments TPS25947, eFuse',summary='2.7 to 23 V eFuse, 5.5 A, 28 mOhm, reverse current and reverse polarity blocking, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|8|2.7//23|1|recommended operating conditions
vin_abs_max_V|7|//28|1|IN, -40 to 125 C
iout_max_A|8|//5.5|1|recommended continuous current, junction to 125 C
rds_on_mohm|9|/28.2/|1|VIN 12 V, 3 A, 25 C
vin_at_V|9|/12/|1|input of rds_on_mohm
rds_on_hot_mohm|9|//45|1|VIN 2.7 to 23 V, 3 A, -40 to 125 C
shutdown_uA|9|/4.4/28.7|1|EN below its shutdown threshold, -40 to 125 C
uvlo_rising_V|8|2.44/2.53/2.64|1|
uvlo_falling_V|8|2.35/2.42/2.55|1|
en_rising_V|9|1.183/1.20/1.223|1|
en_falling_V|9|1.076/1.09/1.116|1|
current_limit_A|9|5.400/6.068/6.600|1|RILM 549 ohm, -40 to 125 C
current_limit_set_A|9|0.500//6.068|1|typical thresholds of the table, RILM 6.65 kohm to 549 ohm|~
reverse_leakage_uA|10|/4.86/|1|into the output, VOUT 12 V, VIN 0 V|~
reverse_threshold_mV|10|22.3/29.3/36.45|1|output above the input that turns the switch off|~
reverse_response_us|11|/1/|1|output above the input by 1.3 times the threshold|~
rise_time_us|11|/0.35/|1000|VIN 12 V, DVDT open, 1 uF, 100 ohm, 25 C|~
turn_on_us|12|/0.45/|1000|VIN 12 V, DVDT open, 1 uF, 100 ohm, 25 C|~
slew_rate_V_us|11|/28.1/|0.001|VIN 12 V, DVDT open, 25 C|~
tsd_C|10|/154/|1|rising
tsd_hysteresis_C|10|/10/|1|
tj_max_C|8|-40//125|1|recommended operating junction temperature
theta_ja_K_W|8|/41.7/|1|RPW, four-layer board with 8 vias below the device; 74.5 on the JEDEC board""",
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='The sheet draws the resistance against the supply voltage only; the table has the maximum to 125 C.'),
 equations={'current_limit_setting':('RILM (ohm) = 3334/ILIM (A)','p. 30 equation 5','549 ohm gives 6.07 A; the table has 6.068'),
            'rise_time_setting':('CdVdt (pF) = 2000/SR (V/ms)','p. 30 equation 4','1800 pF gives 1.11 V/ms; the table has 1.09 at 12 V')},
 figures=[fig(RV,13,0,5,28.46,'typical, 3 A','Figure 6-2',dict(crossing=True))],
 parts={f'TPS25947{v}{"L" if latch else "A"}RPWR':tps25947(o,l,latch,iq,v=='0') for v,o,l,iq in (('0','lockout','active current limit','428'),('2','clamp','active current limit','426'),('4','lockout','circuit breaker','428')) for latch in (0,1)})


def tps2595(clamp,latch,low=0,qod=0):
    """One row of the device comparison table on p. 3."""
    kind = {'2':'output clamp at 3.6 V','3':'output clamp at 5.45 V','4':'output clamp at 13.55 V','7':'overvoltage lockout at the enable pin' if low else 'no overvoltage clamp'}[clamp]
    return dict(pkg='DSG',pins=f'DVDT {"EN/OVLO" if low else "EN/UVLO"} IN IN OUT {"QOD" if qod else "FLT"} ILM GND',what=f'{kind}, {"latches off" if latch else "retries"} after a thermal shutdown'+(', enabled by a low level' if low else '')+(', output discharge pin' if qod else ''),
      rows=f'vin_V|5|{"3.0" if qod else "2.7"}//18|1|recommended operating conditions; with a clamp the nominal input stays below it\n'
           +('shutdown_uA|7|/45/65|1|EN above 2 V, -40 to 125 C\n' if low else 'shutdown_uA|7|/0.45/2|1|EN below 0.5 V, VIN 5 to 18 V, -40 to 125 C|~\n')
           +('uvlo_rising_V|7|2.7/2.8/2.9|1|\nuvlo_falling_V|7|2.58/2.68/2.78|1|\ndischarge_ohm|8|/19/|1|the QOD pin, tied to the output\n' if qod else 'uvlo_rising_V|7|2.44/2.54/2.64|1|\nuvlo_falling_V|7|2.33/2.43/2.53|1|\n')
           +{'2':'clamp_V|7|3.4/3.6/3.8|1|output while clamping, 10 mA','3':'clamp_V|7|5.2/5.45/5.7|1|output while clamping, 10 mA','4':'clamp_V|7|13/13.55/14.1|1|output while clamping, 10 mA','7':''}[clamp],
      gaps={} if qod else dict(discharge_ohm=NODIS),notes=['The switch is on while EN/OVLO is below en_falling_V.'] if low else [])


F['ti/tps2595'] = dict(maker=TI,family='Texas Instruments TPS2595, eFuse',summary='2.7 to 18 V eFuse, 4 A, 34 mOhm, {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_abs_max_V|5|-0.3//20|1|IN
iout_max_A|5|//4|1|recommended continuous current, junction to 125 C; 5 A to 105 C
rds_on_mohm|7|/34/37|1|VIN 4 to 18 V, 25 C
vin_at_V|7|/4/|1|lowest input of rds_on_mohm
rds_on_hot_mohm|7|//53|1|VIN 4 to 18 V, -40 to 125 C
quiescent_uA|7|/175/250|1|enabled, -40 to 125 C
en_rising_V|8|1.13/1.2/1.27|1|
en_falling_V|8|1.03/1.1/1.17|1|
current_limit_A|7|3.87/4.17/4.42|1|RILM 487 ohm, -40 to 125 C
current_limit_set_A|7|0.49//4.17|1|typical limits of the table, RILM 4420 to 487 ohm|~
limit_response_us|7|/250/|1|20 % above the limit; 5 us into a short
rise_time_us|8|/248/|1|VIN 12 V, DVDT open, 1 uF, 100 ohm, 25 C|~
slew_rate_V_us|8|/38.2/|0.001|VIN 12 V, DVDT open, 25 C|~
tsd_C|8|/157/|1|rising
tsd_hysteresis_C|8|/5/|1|
tj_max_C|5|-40//125|1|recommended operating junction temperature
"""+ti('65.6',6,'DSG','73.3','28.3','9.8'),
 curves=tab(7,'2.7:36 4:34 18:34','typical, 25 C; the table has one value to 4 V and one from 4 to 18 V'),
 gaps=dict(reverse_leakage_uA='The data sheet gives no current with the output above the input; the output rating ends 0.3 V above it.'),
 equations={'current_limit_setting':('RILM (ohm) = 2000/(ILIMIT (A) - 0.04)','p. 21 equation 4','487 ohm gives 4.15 A; the table has 4.17'),
            'rise_time_setting':('CdVdt (pF) = 42000/SR (V/ms)','p. 21 equation 3','3300 pF gives 12.7 V/ms; the table has 12.4 at 12 V')},
 figures=[fig(RT,10,0,84.99,42.51,'typical, VIN 12 V, 0.5 A','Figure 3')],
 parts={f'TPS2595{n}DSGR':tps2595(n[0],n[1]=='0',n[1]=='3',n[1]=='5') for n in '20 21 25 30 31 33 35 40 41 70 71 73'.split()})

# --- Texas Instruments, ideal diode controllers
FET = 'The switch is an external N-channel transistor: its data sheet has this.'
CONTROLLER = dict(iout_max_A=FET,rds_on_mohm=FET,rds_on_vs_vin=FET,rds_on_vs_temperature=FET,current_limit_A='The controller limits no current.',rise_time_us='The controller sets no rise time; the body diode of the transistor conducts first.',discharge_ohm='The data sheet describes no output discharge.')
F['ti/lm74700-q1'] = dict(maker=TI,family='Texas Instruments LM74700-Q1, ideal diode controller',summary='4 to 60 V ideal diode controller for an external N-channel transistor, input down to -65 V, automotive',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|6|4//60|1|operating input voltage
vin_abs_max_V|5|-65//65|1|ANODE
quiescent_uA|6|/80/130|1|-40 to 125 C
shutdown_uA|6|/0.9/1.5|1|EN at ground, -40 to 125 C
en_rising_V|6|1.06/2/2.6|1|
en_falling_V|6|0.5/0.9/1.22|1|
uvlo_rising_V|6|//3.9|1|
uvlo_falling_V|6|2.2/2.8/3.1|1|
forward_regulation_mV|6|13/20/29|1|anode to cathode voltage the gate is regulated to
reverse_threshold_mV|6|2/11/17|1|cathode above the anode that turns the gate off|~
reverse_response_us|7|/0.45/0.75|1|step from 100 to -100 mV|~
reverse_leakage_uA|7|/1.7/2|1|into CATHODE, cathode 100 mV above the anode at 12 V|~
gate_source_mA|6|3/11/|1|anode 100 mV above the cathode, gate at 5 V|~
gate_sink_mA|6|/2370/|1|cathode 20 mV above the anode, gate at 5 V|~
tj_max_C|5|-40//150|1|recommended operating junction temperature""",gaps=CONTROLLER,
 parts={'LM74700QDBVRQ1':dict(pkg='DBV6',pins='VCAP GND EN CATHODE GATE ANODE',rows=ti('189.8',6,'DBV','103.8','45.8')),'LM74700QDDFRQ1':dict(pkg='DDF',pins='EN GND NC VCAP ANODE GATE NC CATHODE',rows=ti('133.8',6,'DDF','72.6','54.5'))})

# --- Diodes Incorporated
DIO = 'Diodes Incorporated'
def dpk(name,page,body,lands,numbers):
    return dict(name=name,body_mm=body,lands_mm=lands,numbers=numbers,loc=f'p. {page} suggested pad layout')
def dsot25(page):
    return dpk('SOT-23-5 (SOT25)',page,[3,1.6,1.15],rowgen.dual(5,2.4,.95,.8,.55,left=3),'0.55 0.80 2.40 0.95 3.20 1.60')
SOTH = 'The body height of 1.15 mm is the typical 1.10 mm of the body and 0.05 mm of standoff.'
F['diodes/AP22811'] = dict(maker=DIO,family='Diodes AP22811, USB power switch',revision='DS39135 Rev. 6 - 2',summary='2.7 to 5.5 V, 2 A, 50 mOhm power switch with fixed current limit and output discharge, enabled by a {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6.0|1|IN
iout_max_A|3|0//2|1|recommended output current
en_high_V|4|1.5//|1|
en_low_V|4|//0.5|1|
rds_on_mohm|4|/50/65|1|VIN 5 V, 1 A, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
quiescent_uA|4|/80/|1|VIN 5 V, output open, 25 C
shutdown_uA|4|/0.1/1|1|VIN 5 V, output open, 25 C
current_limit_A|4|2.2/2.7/3.2|1|VIN 5 V, VOUT 4.5 V, 25 C
current_short_A|4|/0.3/|1|output shorted to ground
rise_time_us|4|1.0/2.1/3.5|1000|VIN 3.3 V, 4.7 uF, 10 ohm
turn_on_us|4|/1.7/|1000|delay, VIN 3.3 V, 4.7 uF, 10 ohm
discharge_ohm|4|/90/130|1|VIN 5 V, disabled, 1 mA
reverse_leakage_uA|4|/0.01/1|1|at IN, VOUT 5 V, VIN 0 V, disabled
reverse_threshold_mV|4|25/50/75|1|output above the input that turns the switch off|~
fault_delay_ms|4|2/6/13|1|
uvlo_rising_V|4|1.6/2.0/2.4|1|
uvlo_hysteresis_mV|4|/180/|1|
tsd_C|4|/140/|1|
tsd_hysteresis_C|4|/35/|1|
tj_max_C|3|//150|1|absolute maximum""",curves=tab(4,'3.3:60 5:50','typical, 1 A, 25 C'),notes=[],
 gaps=dict(rds_on_vs_temperature='Page 10 draws it as one picture with a second figure; the reader takes both for one frame and the numbers are not usable.'),
 parts={f'AP22811{e}{p}':dict(what='low' if e=='B' else 'high',pins=pins,notes=([LOW] if e=='B' else [])+([SOTH] if p[0]=='W' else []),rows=rows,
          pkg=dsot25(16) if p[0]=='W' else dpk('MSOP-8',16,[3,3,1.1],rowgen.dual(8,3.95,.65,1.35,.45),'0.650 0.450 1.350 5.300'))
        for e in 'AB' for p,pins,rows in (('W5-7','OUT GND FLG EN IN','theta_ja_K_W|3|/123/|1|SOT25, four-layer JEDEC board\ntheta_jc_K_W|3|/33/|1|SOT25'),
                                          ('M8-13','GND IN IN EN FLG OUT OUT OUT','theta_ja_K_W|3|/165/|1|MSOP-8, FR-4 board with 2 oz copper\ntheta_jc_K_W|3|/33/|1|MSOP-8'))})

F['diodes/AP22913'] = dict(maker=DIO,family='Diodes AP22913, load switch',revision='DS41203 Rev. 6 - 2',summary='1.4 to 5.5 V, 2 A, {what} mOhm P-channel load switch with reverse blocking and output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|1.4//5.5|1|recommended operating conditions
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, ON
iout_max_A|3|//2|1|absolute maximum continuous current
iout_pulse_A|3|//2.5|1|below 300 us, 2 % duty cycle
en_high_V|3|1.1//|1|
en_low_V|3|//0.6|1|VIN 3.6 to 5.5 V; 0.4 below 3.6 V
vin_at_V|4|/5.0/|1|input of rds_on_mohm
quiescent_uA|4|/1.4/7|1|VIN 5.25 V, no load, -40 to 85 C
shutdown_uA|4|/0.1/1|1|VIN 5.25 V, -40 to 85 C
discharge_ohm|4|/150/200|1|VIN 3.3 V, 30 mA, 25 C
reverse_leakage_uA|4|/0.3/|1|from VIN, VOUT 5.5 V, VIN 0 V|~
reverse_threshold_mV|4|/44/|1|output above the input that turns the switch off
reverse_response_us|4|/10/|1|VIN 5 V
uvlo_rising_V|4|//1.2|1|
uvlo_falling_V|4|0.5//|1|
rise_time_us|5|/660/|1|VIN 5 V, 0.1 uF, 10 ohm|~
turn_on_us|5|/720/|1|VIN 5 V, 0.1 uF, 10 ohm|~
tj_max_C|3|//125|1|absolute maximum""",
 gaps=dict(current_limit_A=NOLIM,rds_on_vs_temperature='Page 6 draws it without naming the package; the picture is an image.'),
 parts={'AP22913CN4-7':dict(what='54',pkg=dpk('DSBGA-4 (X1-WLB0909-4)',16,[.87,.87,.455],[['A1',-.25,-.25,.235,.235],['A2',.25,-.25,.235,.235],['B1',-.25,.25,.235,.235],['B2',.25,.25,.235,.235]],'0.500 0.235 0.250'),pins='A1=VOUT A2=VIN B1=GND B2=ON',
            rows='rds_on_mohm|4|/54/70|1|VIN 5 V, 200 mA, 25 C|~\nrds_on_hot_mohm|4|//95|1|VIN 5 V, 200 mA, -40 to 85 C|~\nrds_on_1V8_mohm|4|/76/100|1|VIN 1.8 V, 200 mA, 25 C|~\ntheta_ja_K_W|3|/136/|1|WLB0909-4, four-layer JEDEC board\ntheta_jc_K_W|3|/31/|1|WLB0909-4',
            curves=tab(4,'1.5:92 1.8:76 2.5:60 3.3:56 4.2:55 5:54','typical, 200 mA, 25 C')),
        'AP22913W6-7':dict(what='84',pkg=dpk('SOT-23-6 (SOT26)',16,[3,1.6,1.15],rowgen.dual(6,2.4,.95,.8,.55),'2.40 0.95 0.55 0.80 3.20 1.60'),pins='VOUT GND ON VIN GND VIN',notes=[SOTH],
            rows='rds_on_mohm|4|/84/100|1|VIN 5 V, 200 mA, 25 C|~\nrds_on_hot_mohm|4|//125|1|VIN 5 V, 200 mA, -40 to 85 C|~\nrds_on_1V8_mohm|4|/106/130|1|VIN 1.8 V, 200 mA, 25 C|~\ntheta_ja_K_W|3|/165/|1|SOT-26, four-layer JEDEC board\ntheta_jc_K_W|3|/30/|1|SOT-26',
            curves=tab(4,'1.5:122 1.8:106 2.5:90 3.3:86 4.2:85 5:84','typical, 200 mA, 25 C'))})

F['diodes/AP22966'] = dict(maker=DIO,family='Diodes AP22966, load switch',revision='DS36217 Rev. 3 - 2',summary='two 0.8 to 5.5 V, 6 A, 17 mOhm N-channel load switches with bias pin, adjustable rise and output discharge',
 rows="""channels_count|1|/2/|1|two switches|~
vin_V|3|0.8//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|3|2.5//5.5|1|supply of the control circuit
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, VBIAS, EN
iout_max_A|3|//6|1|absolute maximum continuous current of one switch
iout_pulse_A|3|//8|1|one switch, below 300 us, 2 % duty cycle
en_high_V|3|1.2//|1|
en_low_V|3|//0.5|1|
rds_on_mohm|4|/17/24|1|VIN 5 V, VBIAS 5 V, 200 mA, 25 C, one switch
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//26|1|VIN 5 V, VBIAS 5 V, 200 mA, -40 to 85 C|~
quiescent_uA|4|/60/110|1|into VBIAS at 5 V, both switches on, no load, -40 to 85 C
shutdown_uA|4|//2|1|into VBIAS at 5 V, both switches off, -40 to 85 C
switch_leakage_uA|4|/0.5/17|1|into VIN at 5 V, one switch off, -40 to 85 C
discharge_ohm|4|/220/300|1|10 mA, 25 C
rise_time_us|5|/1720/|1|VIN 5 V, VBIAS 5 V, 1 nF, 0.1 uF, 10 ohm
turn_on_us|5|/1270/|1|VIN 5 V, VBIAS 5 V, 1 nF, 0.1 uF, 10 ohm
tj_max_C|3|//125|1|absolute maximum
theta_ja_K_W|3|/47/|1|DFN3020, FR-4 board with 2 oz copper
theta_jc_K_W|3|/8/|1|DFN3020""",curves=tab(4,'0.8:17 1.2:17 1.5:17 1.8:17 3.3:17 5:17','typical, VBIAS 5 V, 200 mA, 25 C'),
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB,rds_on_vs_temperature='Page 6 draws it as an image.'),
 equations={'rise_time_setting':('table of rise time against CSS: at VIN 5 V 452 us for 220 pF, 898 for 470, 1609 for 1000, 3453 for 2200, 7202 for 4700, 13673 for 10000; the sheet gives no formula','p. 11 soft-start time','1000 pF gives 1609 us there and 1720 us in the switching table')},
 parts={'AP22966DC8-7':dict(pkg=dpk('DFN-14 (V-DFN3020-14)',13,[2,3,.8],
     [[str(1+i),-.85,y,.5,h] for i,(y,h) in enumerate(((-1.1625,.325),(-.8375,.325),(-.4,.25),(0,.25),(.4,.25),(.8375,.325),(1.1625,.325)))]+[[str(8+i),.85,y,.5,h] for i,(y,h) in enumerate(((1.1625,.325),(.8375,.325),(.4,.25),(0,.25),(-.4,.25),(-.8375,.325),(-1.1625,.325)))]+[['15',0,0,.95,2.55]],
     '0.400 0.600 0.250 0.650 2.550 2.650 0.500 0.950 2.200'),pins='VIN1 VIN1 EN1 VBIAS EN2 VIN2 VIN2 VOUT2 VOUT2 SS2 GND SS1 VOUT1 VOUT1',
     notes=['The land pattern has one land of 0.65 x 0.50 mm for each of the pin pairs 1-2, 6-7, 8-9 and 13-14; it is entered as two lands that touch.'])})

F['diodes/AP22980'] = dict(maker=DIO,family='Diodes AP22980, load switch',revision='DS45227 Rev. 3 - 2',summary='0.285 to 5.5 V, 6 A, 5.1 mOhm N-channel load switch with bias pin, three slew rates and output discharge',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|0.285//5.5|1|recommended operating conditions: at most VBIAS, 5.5 V at its highest|~
vbias_V|3|2.2//5.5|1|supply of the control circuit
vin_abs_max_V|3|-0.3//6|1|VIN, VOUT, VBIAS, EN, SS
iout_max_A|3|//6|1|absolute maximum load current
en_rising_V|4|0.8/0.9/1.0|1|
en_falling_V|4|0.6/0.7/0.8|1|
rds_on_mohm|4|/5.1/|1|VIN 5 V, VBIAS 5.5 V, 200 mA, 25 C|~
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//7.5|1|VIN 5 V, VBIAS 5.5 V, 200 mA, -40 to 105 C|~
quiescent_uA|4|/60/|1|into VBIAS at 5 V, no load
shutdown_uA|4|//3.5|1|into VBIAS, switch off, -40 to 105 C
switch_leakage_uA|4|/0.03/2.0|1|into VIN at 5 V, switch off, -40 to 85 C; 6 max to 105 C
discharge_ohm|4|40/50/60|1|10 mA
tsd_C|4|/150/|1|rising
tsd_hysteresis_C|4|/25/|1|
rise_time_us|5|/350/|1|VIN 5 V, VBIAS 5 V, SS open, 0.1 uF, 100 ohm; 2550 with SS high, 5000 with SS low
turn_on_us|5|/370/|1|VIN 5 V, VBIAS 5 V, SS open, 0.1 uF, 100 ohm
tj_max_C|3|//150|1|absolute maximum
theta_ja_K_W|3|/55/|1|QFN1520, four-layer JEDEC board
theta_jc_top_K_W|3|/7.7/|1|QFN1520""",curves={**tab(4,'0.285:5.2 1.125:5.2 1.8:5.2 3.3:5.2 5:5.1','typical, VBIAS 5.5 V, 200 mA, 25 C'),
  'rds_on_vs_temperature':dict(x='temperature_C',y='rds_on_mohm',points=[[-40,3.96],[-15,4.4],[10,4.84],[25,5.13],[35,5.27],[60,5.7],[85,6.14],[105,6.59]],cond='typical, VIN 5 V, VBIAS 5.5 V; the curves from 0.285 to 5.5 V lie within 0.1 mOhm, the figure names no load current',
   method='digitized',loc='p. 9 Switch On-Resistance vs. Temperature, VBIAS 5.5 V',uncertainty='middle of the line in the image of the figure, scaled on its grid; about 0.05 mOhm')},
 gaps=dict(current_limit_A=NOLIM,reverse_leakage_uA=NORCB),
 equations={'rise_time_setting':('SS is a three-state input: high 2 mV/us, low 1 mV/us, open 16.7 mV/us; no capacitor is allowed at the pin','p. 11 tri-state soft-start time','the switching table on p. 5 has 15 mV/us for the open pin at 3.3 V')},
 parts={'AP22980FCF10-7':dict(pkg=dpk('QFN-10 (W-QFN1520-10)',13,[1.5,2,.75],[['1',-.5625,-.75,.475,.35],['2',-.4375,-.25,.725,.35],['3',-.4375,.25,.725,.35],['4',-.5625,.75,.475,.35],['5',0,.8125,.35,.475],['6',.5625,.75,.475,.35],['7',.4375,.25,.725,.35],['8',.4375,-.25,.725,.35],['9',.5625,-.75,.475,.35],['10',0,-.8125,.35,.475]],
     '0.500 0.350 1.850 2.100 0.475 0.725 1.600'),pins='VBIAS VIN VIN VIN GND VOUT VOUT VOUT SS EN')})

F['diodes/AP2161'] = dict(maker=DIO,family='Diodes AP21x1, USB power switch',revision='DS31564 Rev. 8 - 2',summary='2.7 to 5.5 V, 1 A, 95 mOhm power switch with fixed current limit, enabled by a {what} level',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|recommended operating conditions
vin_abs_max_V|3|//6.5|1|IN
iout_max_A|3|0//1.0|1|recommended output current
en_high_V|3|2.0//|1|
en_low_V|3|//0.8|1|
rds_on_mohm|4|/95/115|1|VIN 5 V, 1 A, 25 C
vin_at_V|4|/5/|1|input of rds_on_mohm
rds_on_hot_mohm|4|//140|1|VIN 5 V, 1 A, -40 to 85 C|~
quiescent_uA|4|/45/70|1|VIN 5 V, no load, 25 C
shutdown_uA|4|/0.5/1|1|VIN 5 V, no load, 25 C
current_limit_A|4|1.1/1.5/1.9|1|VIN 5 V, VOUT 4.6 V, -40 to 85 C
current_short_A|4|/1.2/|1|enabled into a short
current_trigger_A|4|/2.0/|1|slowly rising load
rise_time_us|4|/0.6/1.5|1000|VIN 5 V, 1 uF, 10 ohm
turn_on_us|4|/0.05/|1000|delay, VIN 5 V, 1 uF, 10 ohm
reverse_leakage_uA|4|/1/|1|at IN, VOUT 5 V, VIN 0 V, disabled
fault_delay_ms|4|4/7/15|1|
uvlo_rising_V|4|1.6/1.9/2.5|1|
tsd_C|4|/140/|1|
tsd_hysteresis_C|4|/25/|1|
tj_max_C|3|//150|1|absolute maximum""",curves=tab(4,'3.3:120 5:95','typical, 1 A, 25 C'),
 gaps=dict(discharge_ohm='The data sheet describes no output discharge.',rds_on_vs_temperature='Page 8 draws it, but the scale of its temperature axis is not read reliably.'),
 parts={f'{m}{p}':dict(printed='AP21X1'+p[:-1],what='low' if m=='AP2161' else 'high',notes=([LOW] if m=='AP2161' else [])+([SOTH] if p[0]=='W' else [])+['The sheet prints the order codes as AP21X1.'],pins=pins,pkg=k,rows=f'theta_ja_K_W|4|/{th}/|1|{cond}')
        for m in ('AP2161','AP2171') for p,pins,k,th,cond in (('WG-7','OUT GND FLG EN IN',dsot25(14),'157','SOT25, FR-4 board with 2 oz copper'),
          ('SG-13','GND IN IN EN FLG OUT OUT NC',dpk('SOIC-8 (SO-8)',14,[4.9,3.9,1.75],rowgen.dual(8,5.4,1.27,1.55,.6),'0.60 1.55 5.4 1.27'),'110','SO-8, FR-4 board with 2 oz copper'),
          ('MPG-13','GND IN IN EN FLG OUT OUT NC',dpk('MSOP-8 with pad (MSOP-8EP)',14,[3,3,1.1],rowgen.dual(8,3.95,.65,1.35,.45,pad=(1.7,2)),'0.650 0.450 2.000 1.350 1.700 5.300'),'60','MSOP-8EP, 2 x 2 inch FR-4 board with 2 oz copper'))})

# --- Silergy, Aerosemi
F['silergy/SY6280'] = dict(maker='Silergy',family='Silergy SY6280, load switch',revision='SY6280 Rev. 0.3',summary='2.4 to 5.5 V, 80 mOhm P-channel power switch with adjustable current limit to 2 A, reverse blocking when off and output discharge',
 rows="""channels_count|2|/1/|1|one switch|~
vin_V|3|2.4//5.5|1|
vin_abs_max_V|2|//6|1|all pins
rds_on_mohm|3|/80/|1|VIN 5 V, 25 C
vin_at_V|3|/5/|1|input of rds_on_mohm|~
quiescent_uA|3|/25/|1|VIN 5 V, no load, 25 C
shutdown_uA|3|/0.1/1|1|VIN 5 V, no load, 25 C
en_high_V|3|2.4//|1|VIN 4.2 to 5.5 V; 2 V below 4.2 V
en_low_V|3|//0.8|1|
current_limit_A|3|0.75/1/1.25|1|RSET 6.8 kohm
current_limit_set_A|3|0.13//2|1|range of the setting|~
turn_on_us|3|/120/|1|VIN 5 V, 10 ohm, 1 uF
discharge_ohm|3|/150/|1|
uvlo_rising_V|3|//2.3|1|
uvlo_hysteresis_V|3|/0.1/|1|
tsd_C|3|/130/|1|
tsd_hysteresis_C|3|/20/|1|
tj_max_C|2|-40//125|1|recommended operating junction temperature
theta_ja_K_W|2|/250/|1|SOT23-5, one-layer JEDEC board
theta_jc_K_W|2|/130/|1|SOT23-5, at pin 2""",
 gaps=dict(iout_max_A='The sheet gives no current rating; the current limit can be set to 2 A at most.',rise_time_us='The sheet gives the turn-on time only (120 us).',reverse_leakage_uA='The sheet says that a switched off part blocks the reverse current and gives no value.',
           rds_on_vs_vin='The sheet gives one value.',rds_on_vs_temperature='The sheet gives one value.'),
 equations={'current_limit_setting':('ILIM (A) = 6800/RSET (ohm)','p. 2 pin description','6.8 kohm gives 1 A, as in the table')},
 notes=['The sheet is marked preliminary and has no limits for most rows. An earlier edition (AN_SY6280 Rev. 0.1) gives 200 K/W, a smallest limit of 0.4 A and one enable threshold of 2 V.'],
 parts={'SY6280AAC':dict(pkg=dpk('SOT-23-5 (SOT23-5)',4,[2.95,1.6,1.3],rowgen.dual(5,2.4,.95,.8,.55,left=3),'0.55 2.40 0.80 0.95'),pins='OUT GND ISET EN IN')})
F['lcsc/C89855'] = dict(maker='Aerosemi',family='Aerosemi MT9700, USB power switch',revision='MT9700 Rev1.0',summary='2.4 to 5.5 V, 80 mOhm P-channel power switch with adjustable current limit and reverse blocking when off',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.4//5.5|1|
vin_abs_max_V|2|-0.3//7|1|VIN
iout_max_A|6|//2|1|rating named under power dissipation
rds_on_mohm|3|/80/100|1|VIN 5 V, -40 to 85 C
rds_on_hot_mohm|3|//100|1|VIN 5 V, -40 to 85 C
vin_at_V|3|/5/|1|input of rds_on_mohm|~
quiescent_uA|3|/15/25|1|VIN 5 V, no load, -40 to 85 C
shutdown_uA|3|//1|1|VIN 5.5 V, -40 to 85 C
en_high_V|3|2//|1|
en_low_V|3|//0.8|1|
current_limit_A|3|/1/|1|RSET 6.8 kohm|~
current_limit_set_A|6|600//2000|0.001|table of settings, RSET 11.3 to 3.4 kohm|~
limit_response_us|3|/1/|1|VIN 5 V
uvlo_hysteresis_V|3|/0.1/|1|
tsd_C|3|/150/|1|
tsd_hysteresis_C|3|/20/|1|
tj_max_C|2|//150|1|absolute maximum
theta_ja_K_W|2|/250/|1|SOT23-5
theta_jc_K_W|2|/130/|1|SOT23-5""",
 curves=tab(3,'3:90 5:80','typical'),
 gaps=dict(rise_time_us='The sheet shows the turn-on as an oscilloscope picture without a number.',discharge_ohm='The data sheet describes no output discharge.',reverse_leakage_uA='The sheet says that a switched off part blocks the reverse current and gives no value.',
           rds_on_vs_temperature='The sheet gives no resistance against temperature.'),
 equations={'current_limit_setting':('ISET (A) = 6.8/RSET (kohm)','p. 6 current limit threshold setting','6.8 kohm gives 1 A, as in both tables')},
 parts={'MT9700':dict(pkg=dict(name='SOT-23-5 (SOT23-5)',body_mm=[2.9,1.6,1.35],loc='p. 8 package outline'),pins='VOUT GND SET EN VIN')})


# unencrypted models of Texas Instruments: literature number, title, parts, what ngspice made of them
MODELS = """
SLVMD40|LM66100 Unencrypted PSpice Transient Model Package (Rev. B)|LM66100|not simulated
SLVMDM2|LM66200 Unencrypted PSpice Transient Model Package|LM66200|not simulated
SLVM323|TPS2051C Unencrypted PSpice Transient Model Package (Rev. A)|TPS2051C|not simulated
SLVM320|TPS2065C Unencrypted PSpice Transient Model Package (Rev. A)|TPS2065C[^2]*$|not simulated
SLVMDI4|TPS2116 PSpice Unencrypted Transient Model (Rev. A)|TPS2116|not simulated
SLVMCO8|TPS2121 Unencrypted PSpice Transient Model Package (Rev. A)|TPS2121|not simulated
SLVMBV7|TPS22810 and TPS22810-Q1 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22810|not simulated
SLVM940|TPS22913C Unencrypted PSpice Transient Model Package (Rev. A)|TPS22913C|not simulated
SLVMAH4|TPS22913B Unencrypted PSpice Transient Model Package (Rev. A)|TPS22913B|not simulated
SLVMC59|TPS22916B Unencrypted PSpice Transient Model Package (Rev. B)|TPS22916BY|not simulated
SLVMC60|TPS22916C Unencrypted PSpice Transient Model Package (Rev. B)|TPS22916CY|not simulated
SLVMC64|TPS22916CN Unencrypted PSpice Transient Model Package (Rev. B)|TPS22916CNY|not simulated
SLVMC65|TPS22916CL Unencrypted PSpice Transient Model Package (Rev. C)|TPS22916CLY|not simulated
SLVMCE9|TPS22917 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22917D|not simulated
SLVMBI6|TPS22918 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22918|not simulated
SLVMCW8|TPS22919 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22919|not simulated
SLVM939|TPS22929D Unencrypted PSpice Transient Model Package (Rev. A)|TPS22929D|not simulated
SLVMD59|TPS22948 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22948|not simulated
SLVMAS6|TPS22953 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22953|not simulated
SLVM831|TPS22965 and TPS22965(W)-Q1 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22965D|not simulated
SLVMAU8|TPS22965N, TPS22965N(W)-Q1 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22965N|not simulated
SLVM680|TPS22966 Unencrypted PSpice Transient Model Package (Rev. B)|TPS22966|not simulated
SLVMBP1|TPS22975N Unencrypted PSpice Transient Model Package (Rev. A)|TPS22975N|not simulated
SLVMBV5|TPS22976N Unencrypted PSpice Transient Model Package (Rev. A)|TPS22976N|not simulated
SLVMBV6|TPS22976 Unencrypted PSpice Transient Model Package (Rev. A)|TPS22976D|not simulated
SLVMA73|TPS25200 Unencrypted PSpice Transient Model Package (Rev. A)|TPS25200|not simulated
SLVM425|TPS2553 Unencrypted PSpice Transient Model Package (Rev. B)|TPS2553D.*R$|not simulated
SLVMCB1|TPS259525 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259525|not simulated
SLVMCB2|TPS259573 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259573|not simulated
SLVMCB3|TPS259533 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259533|not simulated
SLVMCB4|TPS259570 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259570|not simulated
SLVMCB5|TPS259521 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259521|not simulated
SLVMCB6|TPS259530 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259530|not simulated
SLVMCB7|TPS259531 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259531|not simulated
SLVMCB8|TPS259535 Unencrypted PSpice Transient Model Package (Rev. B)|TPS259535|not simulated
SLVMCB9|TPS259541 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259541|not simulated
SLVMCC0|TPS259571 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259571|not simulated
SLVMCC1|TPS259540 Unencrypted PSpice Transient Model Package (Rev. B)|TPS259540|not simulated
SLVMCC2|TPS259520 Unencrypted PSpice Transient Model Package (Rev. A)|TPS259520|not simulated"""
rowgen.link(F,MODELS)


if __name__=='__main__':
    sys.exit(rowgen.main('load_switch',F,__doc__))
