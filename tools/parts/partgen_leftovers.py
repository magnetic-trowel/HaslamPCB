# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of parts that the census of public boards names and no other generator covers: optocouplers, references, load switches, chargers, linear regulators, charge pumps.

    partgen_leftovers.py CLASS CACHE MPN... | all [--show]          rowgen.py describes the entries

The helpers of partgen_opto.py are used as they are. An optocoupler with a triac output has the pins MAIN1 and MAIN2; input_threshold_mA is
the largest input current that every part needs to turn on. A relay with a MOSFET output has the pins DRAIN1 and DRAIN2, the two ends of
the switch; its iout_max_A and off_state_max_V hold for either polarity, and its resistance is rds_on_ohm.
"""
import sys

import figcurves
import partgen_charger
import partgen_regulator
import partgen_switcher
import rowgen
from partgen_loadswitch import tab
from partgen_reference import series
from partgen_opto import CI,CT,FOUR,G646,LO,NOCREEP,drawn,grades,output,pack,ratings

SHEETS = {'optocoupler':{},'reference':{},'load_switch':{}}
F = SHEETS['optocoupler']
VF = 'input_vf_vs_current'


TRACES = []                                                                    # (curve of the record, trace it was thinned from)


def traced(key,trace,cond,loc):
    """A curve of a figure that is a bitmap: trace 'x:y ...', close enough for straight lines. The record keeps the points between which
    library.interpolate, linear in x or in its logarithm, stays within 1 % of the trace, 0.4 % for a forward voltage. The axes of the key are those
    of partgen_opto; VF is the forward voltage of the input."""
    x = 'temperature_C' if 'temperature' in key else 'input_mA'
    y = 'input_vf_V' if key==VF else 'ctr_pct' if loc.endswith('%') else 'ctr_ratio'
    trace = [[float(v) for v in p.split(':')] for p in trace.split()]
    c = dict(x=x,y=y,points=(figcurves.either if trace[0][0]>0 else figcurves.chords)(trace,lambda v:v*(.004 if key==VF else .01)),cond=cond,loc=loc.rstrip('% '),method='digitized',
             uncertainty='traced on the page drawn at 400 dpi, axes set by the printed grid; reading error about 1 to 2 % of the axis')
    TRACES.append((c,trace))
    return {key:c}


HOLE = 'Through hole: the sheet gives no hole pattern.'


def bare(package):
    """A height without the gap to the board. body_mm of the other through-hole packages has the greatest seated height."""
    return dict(package,loc=package['loc']+'; height of the body only, no seated height is printed')


VFC = (VF,'input_mA','input_vf_V',1,1,'25 C')
TRIAC = 'ANODE CATHODE NC MAIN2 SUBSTRATE MAIN1'

# --- Lite-On
F['leftovers/4n35-lo'] = dict(maker=LO,family='Lite-On 4N35 / 4N37, phototransistor optocoupler with base pin',revision='October 17 2011',summary='optocoupler with phototransistor and base pin, {what} kV, 30 V, current transfer ratio above 100 %',
 rows="""channels_count|7|/1/|1|one channel|~
input_abs_max_mA|7|//60|1|absolute maximum, continuous
input_reverse_max_V|7|//6|1|absolute maximum
vceo_V|7|//30|1|absolute maximum|~
collector_max_mA|7|//100|1|absolute maximum
ambient_max_C|7|-55//100|1|operating temperature|~
ctr_pct|8|100//|1|IF 10 mA, VCE 10 V, 25 C|~
ctr_at_mA|8|/10/|1|
input_vf_V|8|/1.2/1.5|1|IF 10 mA
input_capacitance_pF|8|/50/|1|1 kHz
dark_current_nA|8|//50|1|VCE 10 V, no input current, 25 C|~
vce_sat_V|8|//0.3|1|IF 50 mA, IC 2 mA|~
isolation_capacitance_pF|8|/1/2.5|1|1 MHz
turn_on_us|8|/3/10|1|VCC 10 V, IC 2 mA, 100 ohm|~
turn_off_us|8|/3/10|1|VCC 10 V, IC 2 mA, 100 ohm|~
switching_load_ohm|8|/100/|1||~""",
 gaps={'creepage_mm':NOCREEP,'rise_time_us':'The sheet gives turn-on and turn-off times.','fall_time_us':'The sheet gives turn-on and turn-off times.',
       'bandwidth_kHz':'Figure 10, the frequency response (p. 10), is a bitmap and is not read.'},
 curves={**traced('ctr_vs_current','0.111:10.32 0.124:11.93 0.137:13.55 0.153:15.24 0.17:16.96 0.189:18.66 0.21:20.53 0.233:22.44 0.259:24.37 0.288:26.47 0.32:28.81 0.356:31.26 0.395:33.96 0.543:42.83 '
          '0.671:49.5 0.746:52.99 0.829:56.63 0.922:60.38 1.02:64.29 1.14:68.26 1.27:72.29 1.41:76.28 1.56:80.29 1.74:84.19 1.93:88.35 2.15:92.35 2.39:96.32 2.65:100.2 '
          '2.95:104.1 3.28:107.7 3.64:111.4 4.05:115 4.5:118.5 5.01:121.9 5.56:125.2 6.18:128.4 7.64:134.7 8.49:137.7 9.44:140.3 10.5:142.7 11.7:144.5 13:145.8 '
          '14.4:146.4 16:146 17.8:144.9 22:140.8 32:129.2 38:122.3 42:118.2 46:114.3','VCE 10 V, base open, 25 C','p. 9 Figure 4 %'),
         **traced('ctr_vs_temperature','-22.9:1.082 -20.8:1.085 -18.7:1.088 -16.7:1.089 -14.6:1.09 -12.5:1.091 -10.4:1.09 -8.33:1.089 -6.25:1.088 -4.17:1.086 -2.08:1.083 2.08:1.076 4.17:1.072 6.25:1.068 '
          '8.33:1.063 10.4:1.057 12.5:1.051 14.6:1.045 16.7:1.038 18.8:1.029 20.8:1.021 22.9:1.012 27.1:0.9955 29.2:0.9873 31.3:0.9791 33.3:0.9702 35.4:0.9616 37.5:0.9531 '
          '39.6:0.9446 41.7:0.9369 43.7:0.929 45.8:0.9208 47.9:0.9123 52.1:0.8959 54.2:0.8879 56.3:0.8799 58.3:0.8706 60.4:0.8625 62.5:0.854 64.6:0.8455 66.7:0.8371 68.8:0.828 '
          '70.8:0.8188 72.9:0.8092 77.1:0.7908 79.2:0.7811 81.3:0.7713 83.3:0.7615 85.4:0.7514 87.5:0.7411 89.6:0.7308 91.7:0.7203 93.8:0.7097 95.8:0.6991 97.9:0.6891','IF 10 mA, VCE 10 V, relative to 25 C','p. 9 Figure 6'),
         **traced(VF,'1.07:0.996 1.2:1.003 1.35:1.009 1.51:1.014 1.7:1.022 1.91:1.027 2.15:1.034 2.42:1.04 2.72:1.046 3.05:1.052 3.43:1.058 3.86:1.065 4.34:1.071 4.88:1.077 '
          '5.48:1.085 6.16:1.091 6.92:1.103 7.78:1.115 8.75:1.125 9.84:1.137 11.1:1.149 12.4:1.16 14:1.172 15.7:1.183 17.7:1.199 19.8:1.216 22.3:1.236 25.1:1.256 '
          '28.2:1.273 31.7:1.291 35.6:1.312 40:1.327 45:1.345','25 C','p. 9 Figure 3')},
 parts={f'{n}{s}':dict(what=k,rows=f'isolation_kV|7|{v}//|0.001|rms, one minute|~',pins='ANODE CATHODE NC EMITTER COLLECTOR BASE',pkg=p)
        for n,k,v in (('4N35','3.55','3550'),('4N37','1.5','1500'))
        for s,p in (('',bare(drawn('DIP-6 (4N35)',[7.3,6.5,4.0],3,HOLE))),('S-TA1',bare(pack('DIP-6 gull wing (4N35S)',[7.3,6.5,4.0],9,2.54,1.3,1.5,6,'',11,'recommended foot print'))))})
F['leftovers/moc3021-lo'] = dict(maker=LO,family='Lite-On MOC302X, random-phase triac driver optocoupler',revision='BNS-OD-FC002/A4',summary='optocoupler with random-phase triac output, 400 V, 5 kV, on at {what} mA',
 rows="""channels_count|2|/1/|1|one channel|~
input_abs_max_mA|5|//50|1|absolute maximum, continuous
input_reverse_max_V|5|//6|1|absolute maximum
tj_abs_max_C|5|//125|1|both chips, absolute maximum
off_state_max_V|5|//400|1|peak, either direction, absolute maximum
isolation_kV|5|5000//|0.001|rms, one minute|~
ambient_max_C|5|-40//100|1|operating temperature|~
input_vf_V|6|/1.15/1.5|1|IF 20 mA
on_state_V|6|/1.7/3.0|1|100 mA peak, either direction
holding_uA|6|/200/|1|either direction
dvdt_off_state_V_us|6|1000//|1|static; 240 Vrms""",
 gaps={'creepage_mm':NOCREEP,'isolation_capacitance_pF':'The sheet gives none.'},
 curves=traced(VF,'1.08:1.077 1.24:1.085 1.42:1.091 1.64:1.097 1.88:1.101 2.16:1.106 2.49:1.111 2.86:1.117 3.29:1.123 3.78:1.129 4.34:1.137 4.99:1.146 5.74:1.155 6.59:1.165 '
          '7.58:1.177 8.71:1.189 10:1.202 11.5:1.216 13.2:1.23 15.2:1.245 17.5:1.262 20.1:1.279 23.1:1.297 26.6:1.316 30.5:1.337 35.1:1.359 40.3:1.383 46.3:1.41 '
          '53.3:1.44 61.2:1.474 70.4:1.512 80.9:1.555 93:1.605','20 C; above the 1.15 V that the table gives as typical at 20 mA','p. 7 Figure 4'),
 parts={f'MOC302{n}{s}':dict(what=v,printed=f'MOC302{n}',pins=TRIAC,pkg=p,rows=f'input_threshold_mA|6|//{v}|1|main terminal voltage 3 V, 25 C|~')
        for n,v in (('0','30'),('1','15'),('2','10'),('3','5'))
        for s,p in (('',bare(drawn('DIP-6 (MOC302X)',[7.3,6.5,4.0],3,HOLE))),('S-TA1',bare(pack('DIP-6 gull wing (MOC302XS)',[7.3,6.5,4.0],9,2.54,1.3,1.5,6,'',11,'recommended foot print'))))})

# --- Toshiba
DIPS = {'TLP627':('DIP-4 (11-5B2)',4.58,FOUR,'one channel','1','60'),'TLP627-2':('DIP-8 (11-10C4)',9.66,' '.join(['ANODE CATHODE']*2+['EMITTER COLLECTOR']*2),'two channels','2','50'),
        'TLP627-4':('DIP-16 (11-20A3)',19.82,' '.join(['ANODE CATHODE']*4+['EMITTER COLLECTOR']*4),'four channels','4','50')}
F['leftovers/tlp627'] = dict(maker='Toshiba',family='Toshiba TLP627, photodarlington optocoupler',revision='2017-05-16',summary='optocoupler with photodarlington, 5 kV, 300 V, current transfer ratio above 1000 %, {what}',
 rows=output(3,'1000/4000/',sat='/1.0',satcond='IF 1 mA, IC 10 mA',dark='10/200',darkcond='VCE 200 V',cond='VCE 1 V, 25 C',at='1').replace('|//10/200|','|/10/200|')+"""
input_reverse_max_V|2|//5|1|absolute maximum
vceo_V|2|//300|1|absolute maximum
collector_max_mA|2|//150|1|absolute maximum
ambient_max_C|2|-55//100|1|operating temperature|~
isolation_kV|3|5000//|0.001|rms, one minute|~
input_vf_V|3|1.0/1.15/1.3|1|IF 10 mA
input_capacitance_pF|3|/30/|1|1 MHz
isolation_capacitance_pF|3|/0.8/|1|1 MHz
rise_time_us|4|/40/|1|VCC 10 V, IC 10 mA, 100 ohm|~
fall_time_us|4|/15/|1|VCC 10 V, IC 10 mA, 100 ohm|~
switching_load_ohm|4|/100/|1||~""",
 gaps={'creepage_mm':NOCREEP,'bandwidth_kHz':'The sheet gives switching times only.'},
 curves={**traced('ctr_vs_current','0.45:2672 0.487:2805 0.527:2926 0.57:3046 0.616:3156 0.666:3235 0.721:3287 0.78:3308 0.843:3312 0.912:3286 1.07:3180 1.15:3110 1.25:3043 1.35:2972 '
          '1.46:2883 1.58:2783 1.71:2687 1.85:2585 2.16:2395 2.34:2298 2.53:2203 2.74:2109 2.96:2020 3.2:1929 3.47:1845 3.75:1761 4.39:1599 4.74:1526 '
          '5.13:1456 5.55:1390 6.49:1262 7.6:1144 8.22:1090 8.89:1030 9.62:982.2 10.4:933.8 11.2:884.3 12.2:839.8 13.2:802.1 14.2:761.3 15.4:725.2 16.7:687.6 '
          '18:654.9 19.5:622.5 21.1:588.5 22.8:559.9 24.7:534.9 26.7:505.2 28.9:479.7 31.2:458 33.8:432.5 36.5:410.4 39.5:390.3 42.7:370.9 46.2:350.9','VCE 1 V, 25 C','p. 6 figure IC/IF - IF %'),
         **traced('ctr_vs_temperature','-27.8:0.7971 -25.7:0.8084 -23.5:0.8195 -21.3:0.8324 -19.2:0.8478 -17:0.8617 -14.8:0.8749 -10.5:0.899 -8.33:0.9103 -6.17:0.9212 -4:0.9316 -1.83:0.9413 2.5:0.9585 4.67:0.9642 '
          '17.7:0.9925 22:0.9977 24.2:0.9991 26.3:1.001 28.5:0.9999 30.7:0.9963 32.8:0.9938 37.2:0.9859 39.3:0.9801 41.5:0.9743 43.7:0.9683 45.8:0.9614 48:0.955 52.3:0.9402 '
          '54.5:0.932 56.7:0.9236 58.8:0.9154 61:0.9069 63.2:0.8983 65.3:0.8891 67.5:0.8793 71.8:0.8595 74:0.8498 76.2:0.84 78.3:0.83 80.5:0.8193 82.7:0.8089 84.8:0.7993 '
          '89.2:0.7786 91.3:0.7685 93.5:0.7577 95.7:0.7476 97.8:0.7378','IF 1 mA, VCE 1 V, relative to 25 C','p. 7 figure normalized IC - Ta'),
         **traced(VF,'0.123:0.9329 0.148:0.9461 0.178:0.9579 0.214:0.9685 0.257:0.9783 0.309:0.9875 0.372:0.9961 0.448:1.004 0.538:1.012 0.647:1.02 0.778:1.028 0.936:1.036 1.13:1.044 1.35:1.052 '
          '1.63:1.06 1.96:1.069 2.35:1.077 2.83:1.086 3.41:1.095 4.1:1.104 4.93:1.113 5.92:1.123 7.12:1.133 8.57:1.144 10.3:1.155 12.4:1.167 14.9:1.179 17.9:1.193 '
          '21.6:1.208 25.9:1.224 31.2:1.242 37.5:1.262 45.1:1.284','25 C','p. 5 figure IF - VF')},
 notes=['Marked as not recommended for new design in the sheet of 2017-05-16.'],
 parts={m:dict(what=t,rows=f'channels_count|1|/{n}/|1|{t}|~\ninput_abs_max_mA|2|//{i}|1|absolute maximum, continuous|~',pins=pins,pkg=bare(drawn(name,[max(long,6.4),min(long,6.4),3.8],1,HOLE))) for m,(name,long,pins,t,n,i) in DIPS.items()})

LTV = dict(zip('124',(('one channel',FOUR,4.6,3,'-55//110','L:50/100 A:80/160 B:130/260 C:200/400 D:300/600'),
                      ('two channels',DIPS['TLP627-2'][2],9.68,4,'-30//100','B:130/260 C:200/400 BC:130/400 CD:200/600'),('four channels',DIPS['TLP627-4'][2],19.84,5,'-30//100','BC:130/400 CD:200/600'))))


def ltv8x6(n):
    what,pins,length,p,t,ranks = LTV[n]
    own = f'channels_count|{p}|/{n}/|1|{what}, pin diagram|~;text\nambient_max_C|9|{t}|1|operating temperature|~'
    return {m+s+x:dict(q,printed=m+s,what=f"{what}, {q['what']}",pins=pins,pkg=k,rows=own+'\n'+q['rows'])
            for m in [f'LTV-8{n}6'] for s,k in (('',bare(drawn(f'DIP-{4*int(n)} (LTV-8{n}6)',[max(length,6.5),min(length,6.5),4.0],p,HOLE))),('S',bare(pack(f'DIP-{4*int(n)} gull wing (LTV-8{n}6S)',[max(length,6.5),min(length,6.5),4.0],9,2.54,1.3,1.5,4*int(n),'',16,'recommended foot print'))))
            for x,q in grades(11,':50/600 '+ranks,lambda g:g and '-'+g,lambda r,g:f'ctr_pct|11|{r}|1|IF 5 mA, VCE 5 V, 25 C|~').items()}


F['leftovers/ltv-846'] = dict(maker=LO,family='Lite-On LTV-8x6, phototransistor optocoupler, one, two and four channels',revision='BNC-OD-FC002/A4',summary='optocoupler with phototransistor, 5 kV, 80 V, {what}',
 rows="""input_abs_max_mA|9|//50|1|absolute maximum, continuous
input_reverse_max_V|9|//6|1|absolute maximum
vceo_V|9|//80|1|absolute maximum|~
collector_max_mA|9|//50|1|absolute maximum
tj_abs_max_C|9|//125|1|input side, absolute maximum
isolation_kV|9|5000//|0.001|rms, one minute|~
input_vf_V|10|/1.2/1.4|1|IF 20 mA
input_capacitance_pF|10|/30/250|1|1 kHz
dark_current_nA|10|//100|1|VCE 20 V, no input current, 25 C|~
ctr_at_mA|10|/5/|1|
vce_sat_V|10|/0.1/0.2|1|IF 20 mA, IC 1 mA|~
isolation_capacitance_pF|10|/0.6/1|1|1 MHz
bandwidth_kHz|10|/80/|1|VCE 5 V, IC 2 mA, 100 ohm, -3 dB|~
rise_time_us|10|/4/18|1|VCE 2 V, IC 2 mA, 100 ohm|~
fall_time_us|10|/3/18|1|VCE 2 V, IC 2 mA, 100 ohm|~
switching_load_ohm|10|/100/|1||~""",
 gaps={'creepage_mm':NOCREEP},
 curves={**traced('ctr_vs_current','0.111:0.09463 0.123:0.1045 0.136:0.1151 0.151:0.1265 0.168:0.1389 0.186:0.1523 0.206:0.1668 0.229:0.1825 0.254:0.1994 0.282:0.2167 0.312:0.2355 0.347:0.255 0.384:0.2763 0.426:0.2985 '
          '0.473:0.3215 0.524:0.3452 0.582:0.3694 0.645:0.3952 0.716:0.4213 0.794:0.4499 0.88:0.4784 0.976:0.508 1.08:0.5365 1.2:0.5649 1.33:0.5946 1.48:0.6258 1.64:0.6593 1.82:0.6912 '
          '2.02:0.7243 2.24:0.7553 2.48:0.7879 2.75:0.8205 3.05:0.8546 3.38:0.8862 3.75:0.9184 4.16:0.9484 4.62:0.9764 5.12:1.004 5.68:1.031 6.3:1.059 6.99:1.083 7.75:1.109 '
          '8.6:1.129 9.53:1.151 10.6:1.171 11.7:1.186 13:1.191 14.4:1.184 16:1.165 17.7:1.131 19.7:1.091 21.8:1.046 24.2:0.9991 26.9:0.947 29.8:0.8954 33:0.8377 '
          '36.6:0.7799 40.6:0.7217 45.1:0.6646 50:0.6104','VCE 5 V, 25 C, relative to IF 5 mA','p. 12 Figure 5'),
         **traced('ctr_vs_temperature','-55:0.9247 -52.2:0.9312 -49.3:0.9382 -46.5:0.9453 -43.7:0.9524 -40.8:0.9596 -38:0.9672 -35.2:0.9749 -32.3:0.9826 -29.5:0.9902 -26.7:0.9975 -23.8:1.004 -21:1.011 -18.2:1.018 '
          '-15.3:1.025 -12.5:1.031 -9.67:1.038 -6.83:1.043 -4:1.048 -1.17:1.051 1.67:1.054 4.5:1.056 7.33:1.056 10.2:1.053 15.8:1.038 18.7:1.027 21.5:1.014 24.3:1.002 '
          '27.2:0.9905 30:0.9782 32.8:0.9655 35.7:0.9525 38.5:0.939 41.3:0.9254 44.2:0.9113 47:0.8969 49.8:0.8825 52.7:0.8682 55.5:0.8538 58.3:0.8395 61.2:0.8251 64:0.8108 '
          '66.8:0.7965 69.7:0.782 72.5:0.7676 75.3:0.7527 78.2:0.7375 81:0.7229 83.8:0.7088 86.7:0.694 89.5:0.6793 92.3:0.6642 95.2:0.6489 98:0.6337 101:0.6186 104:0.6035 '
          '106:0.5888 109:0.5739 112:0.5593 115:0.5444','IF 5 mA, VCE 5 V, relative to 25 C','p. 13 Figure 7'),
         **traced(VF,'0.111:0.9806 0.135:0.9897 0.163:0.9986 0.197:1.007 0.238:1.016 0.288:1.025 0.348:1.033 0.42:1.042 0.508:1.05 0.615:1.059 0.743:1.067 0.899:1.075 1.09:1.083 1.31:1.092 '
          '1.59:1.1 1.92:1.108 2.32:1.117 2.81:1.126 3.4:1.135 4.11:1.144 4.96:1.154 6:1.165 7.26:1.176 8.78:1.188 10.6:1.201 12.8:1.215 15.5:1.231 18.8:1.248 '
          '22.7:1.267 27.4:1.288 33.2:1.311 40.1:1.337 48.5:1.366','25 C','p. 12 Figure 4')},
 parts={**ltv8x6('1'),**ltv8x6('2'),**ltv8x6('4')})
F['leftovers/tlp183'] = dict(maker='Toshiba',family='Toshiba TLP183, phototransistor optocoupler for a small input current',revision='Rev.8.0',summary='optocoupler with phototransistor, 3.75 kV, 80 V, current transfer ratio {what} at 5 mA',
 rows=ratings(2,50,5,80,50,('-55','125'),3750)+"""
creepage_mm|2|5.0//|1|
tj_abs_max_C|2|//135|1|both chips, absolute maximum
input_vf_V|3|1.1/1.25/1.4|1|IF 10 mA
input_capacitance_pF|3|/30/|1|1 MHz
dark_current_nA|3|/0.01/0.08|1000|VCE 48 V, no input current, 25 C|~
ctr_at_mA|3|/5/|1|
vce_sat_V|3|//0.3|1|IF 8 mA, IC 2.4 mA|~
isolation_capacitance_pF|4|/0.8/|1|1 MHz
rise_time_us|4|/2/|1|VCC 10 V, IC 2 mA, 100 ohm|~
fall_time_us|4|/3/|1|VCC 10 V, IC 2 mA, 100 ohm|~
switching_load_ohm|4|/100/|1||~
turn_off_us|4|/35/|1|saturated: 1.9 kohm, VCC 5 V, IF 16 mA|~""",
 gaps={'bandwidth_kHz':'The sheet gives switching times only.'},
 curves={**traced('ctr_vs_current','0.11:146.4 0.144:155.4 0.19:161.7 0.251:167.6 0.275:168.4 0.331:172.6 0.363:175.5 0.436:179.4 0.478:181.1 0.524:182.4 0.63:185.3 0.691:186.7 0.83:189.2 0.91:190.2 '
          '1.09:192.3 1.32:194.3 1.58:195.9 1.73:196.7 2.08:197.8 2.28:198.2 2.75:199.3 4.35:201.4 5.23:202.4 5.73:202.8 6.89:203.2 7.56:203.3 8.29:203.5 10.9:203.5 '
          '13.1:203.2 14.4:202.7 17.3:201.2 19:200.4 20.8:199 25:194.9','VCE 5 V, 25 C, one typical part','p. 6 Fig. 11.12 %'),
         **traced('ctr_vs_temperature','-55:0.566 -48.5:0.606 -39:0.669 -28.5:0.75 -8.6:0.852 5:0.913 15:0.969 25:1 45:1.04 75:1.06 91:1.06 101:1.03 111:1 125:0.951','collector current at IF 5 mA and VCE 5 V, relative to 25 C','p. 7 Fig. 11.13'),
         **traced(VF,'0.12:1.063 0.144:1.068 0.174:1.073 0.209:1.079 0.252:1.085 0.303:1.091 0.365:1.098 0.439:1.105 0.528:1.111 0.636:1.118 0.765:1.126 0.92:1.133 1.11:1.14 1.33:1.148 '
          '1.6:1.156 1.93:1.164 2.32:1.173 2.8:1.182 3.37:1.191 4.05:1.202 4.87:1.213 5.87:1.225 7.06:1.238 8.5:1.252 10.2:1.267 12.3:1.284 14.8:1.302 17.8:1.323 '
          '21.5:1.345 25.8:1.369 31.1:1.396 37.4:1.426 45:1.458','25 C','p. 5 Fig. 11.4')},
 parts=grades(3,':50/600 Y:50/150 GR:100/300 GB:100/600 BL:200/600',lambda g:f'TLP183({g},E' if g else 'TLP183',lambda r,g:f'ctr_pct|3|{r}|1|IF 5 mA, VCE 5 V, 25 C|~',printed='TLP183',pins='ANODE - CATHODE EMITTER - COLLECTOR',
              pkg=dict(name='SOP-4 (11-4M1S, SO6 outline, 4 pins)',body_mm=[4.55,3.7,2.2],lands_mm=[x for x in rowgen.dual(6,6.3,1.27,1.2,.8) if str(x[0]) not in '25'],loc='p. 9 land pattern')))

# --- onsemi
F['leftovers/moc3021m'] = dict(maker='onsemi',family='onsemi MOC301XM / MOC302XM, random-phase triac driver optocoupler',revision='June, 2023 − Rev. 3',summary='optocoupler with random-phase triac output, 4.17 kV, {what} mA',
 rows="""channels_count|1|/1/|1|one channel|~
creepage_mm|2|7//|1|external creepage
isolation_working_V|2|/850/|1|peak
input_abs_max_mA|3|//60|1|absolute maximum, continuous
input_reverse_max_V|3|//3|1|absolute maximum
ambient_max_C|3|-40//85|1|operating temperature|~
tj_abs_max_C|3|-40//100|1|absolute maximum|~
input_vf_V|4|/1.15/1.50|1|IF 10 mA
on_state_V|4|/1.8/3.0|1|100 mA peak, either direction
holding_uA|4|/100/|1|either direction
dvdt_off_state_V_us|4|1000//|1|at the rated peak voltage
isolation_kV|4|4170//|0.001|rms, one minute|~""",
 gaps={'isolation_capacitance_pF':'The sheet gives none.'},figures=[(5,0,(1.0,1.07),*VFC,'Figure 2',dict(within=.004))],
 parts={f'MOC30{n}{s}M':dict(what=f'{vdrm} V, on at {v}',printed=f'MOC30{n}M',pins=TRIAC,pkg=p,rows=f'input_threshold_mA|4|//{v}|1|main terminal voltage 3 V, 25 C|~\noff_state_max_V|3|//{vdrm}|1|peak, absolute maximum|~')
        for n,v in (('10','15'),('11','10'),('12','5'),('20','30'),('21','15'),('22','10'),('23','5')) for vdrm in ['250' if n<'20' else '400']
        for s,p in (('',drawn('DIP-6 (CASE 646BX)',[8.51,6.35,5.08],9,HOLE)),('SR2',G646))})
F['leftovers/moc3063m'] = dict(maker='onsemi',family='onsemi MOC306XM / MOC316XM, zero-cross triac driver optocoupler',revision='September, 2022 − Rev. 3',summary='optocoupler with zero-cross triac output, 4.17 kV, 600 V, on at {what} mA',
 rows="""channels_count|1|/1/|1|one channel|~
creepage_mm|2|7//|1|external creepage
isolation_working_V|2|/850/|1|peak
input_abs_max_mA|2|//60|1|absolute maximum, continuous
input_reverse_max_V|2|//6|1|absolute maximum
ambient_max_C|2|-40//85|1|operating temperature|~
tj_abs_max_C|2|-40//100|1|absolute maximum|~
off_state_max_V|2|//600|1|peak, absolute maximum
input_vf_V|3|/1.3/1.5|1|IF 30 mA
on_state_V|3|/1.8/3.0|1|100 mA peak, either direction
holding_uA|3|/500/|1|either direction
isolation_kV|3|4170//|0.001|rms, one minute|~
isolation_capacitance_pF|3|/0.2/|1|1 MHz""",
 figures=[(4,0,(0.1,0.972),*VFC,'Figure 1',dict(within=.004))],
 notes=['The output turns on only while the voltage across it is below the inhibit voltage: typical 12 V, at most 20 V (MOC306XM) or 15 V (MOC316XM) (p. 3).'],
 parts={f'MOC3{n}{s}M':dict(what=v,printed=f'MOC3{n}M',pins=TRIAC,pkg=p,rows=f'input_threshold_mA|3|//{v}|1|main terminal voltage 3 V, 25 C|~\ndvdt_off_state_V_us|3|{d}|1|static, no input current|~')
        for n,v,d in (('061','15','600/1500/'),('062','10','600/1500/'),('063','5','600/1500/'),('162','10','1000//'),('163','5','1000//'))
        for s,p in (('',drawn('DIP-6 (CASE 646BX)',[8.51,6.35,5.08],9,HOLE)),('SR2',G646))})
F['leftovers/moc3043m'] = dict(maker='onsemi',family='onsemi MOC303XM / MOC304XM, zero-cross triac driver optocoupler',revision='September, 2022 − Rev. 4',summary='optocoupler with zero-cross triac output, 4.17 kV, {what} mA',
 rows="""channels_count|1|/1/|1|one channel|~
creepage_mm|2|7//|1|external creepage
isolation_working_V|2|/850/|1|peak
input_abs_max_mA|2|//60|1|absolute maximum, continuous
input_reverse_max_V|2|//6|1|absolute maximum
ambient_max_C|2|-40//85|1|operating temperature|~
tj_abs_max_C|2|-40//100|1|absolute maximum|~
input_vf_V|3|/1.25/1.50|1|IF 30 mA
on_state_V|3|/1.8/3.0|1|100 mA peak, either direction
holding_uA|3|/400/|1|either direction
dvdt_off_state_V_us|3|1000/2000/|1|static, no input current
isolation_kV|3|4170//|0.001|rms, one minute|~""",
 gaps={'isolation_capacitance_pF':'The sheet gives none.'},
 figures=[(4,0,(0.1,0.963),*VFC,'Figure 1',dict(within=.004))],
 notes=['The output turns on only while the voltage across it is below the inhibit voltage of at most 20 V (p. 3).'],
 parts={f'MOC30{n}{s}M':dict(what=f'{vdrm} V, on at {v}',printed=f'MOC30{n}M',pins=TRIAC,pkg=p,rows=f'input_threshold_mA|3|//{v}|1|main terminal voltage 3 V, 25 C|~\noff_state_max_V|2|//{vdrm}|1|peak, absolute maximum|~')
        for n,v in (('31','15'),('32','10'),('33','5'),('41','15'),('42','10'),('43','5')) for vdrm in ['250' if n<'40' else '400']
        for s,p in (('',drawn('DIP-6 (CASE 646BX)',[8.51,6.35,5.08],9,HOLE)),('SR2',G646))})
F['leftovers/h11aa1'] = dict(maker='onsemi',family='onsemi H11AA1M / H11AA4M, phototransistor optocoupler with an input for both polarities',revision='September, 2026 - Rev. 2',summary='optocoupler with an input for both polarities and phototransistor with base pin, 4.17 kV, 30 V, current transfer ratio above {what} %',
 rows="""channels_count|1|/1/|1|one channel|~
creepage_mm|2|7//|1|external creepage
isolation_working_V|2|/850/|1|peak
input_abs_max_mA|2|//60|1|absolute maximum, continuous
collector_max_mA|2|//50|1|absolute maximum
ambient_max_C|2|-40//100|1|operating temperature|~
tj_abs_max_C|2|-40//125|1|absolute maximum|~
input_vf_V|3|/1.17/1.50|1|IF 10 mA, either polarity
input_capacitance_pF|3|/80/|1|1 MHz
vceo_V|3|//30|1|smallest breakdown voltage at 1 mA|~
ctr_at_mA|3|/10/|1||~
ctr_symmetry_ratio|3|0.33//3.00|1|ratio of the two polarities, IF 10 mA, VCE 10 V
vce_sat_V|3|//0.40|1|IF 10 mA, IC 0.5 mA
dark_current_nA|3|/1/50|1|VCE 10 V, no input current|~
isolation_kV|3|4170//|0.001|rms, one minute|~
isolation_capacitance_pF|3|/0.7/|1|1 MHz""",
 gaps={'rise_time_us':'Only figure 7 (p. 5) gives the switching speed.','fall_time_us':'Only figure 7 (p. 5) gives the switching speed.','switching_load_ohm':'Only figure 7 (p. 5) gives the switching speed.','bandwidth_kHz':'The sheet gives none.'},
 figures=[(4,1,(10,1.0),*CI,'ctr_ratio',1,1,'VCE 5 V, 25 C, relative to IF 10 mA','Figure 2',dict(within=.01)),(4,2,[(-8.654,1.0333),(68.08,.8461)],*CT,'ctr_ratio',1,1,'IF 10 mA, VCE 5 V, relative to 25 C','Figure 3',dict(within=.01)),
          (4,0,[(1.137,4.69),(1.282,44.2)],*VFC,'Figure 1, positive half',dict(flip=True,within=.004))],
 notes=['Two diodes in inverse parallel join pins 1 and 2; the part has no reverse voltage rating of the input.'],
 parts={f'H11AA{n}{s}M':dict(what=c,printed=f'H11AA{n}M',pins='AC1 AC2 NC EMITTER COLLECTOR BASE',pkg=p,rows=f'ctr_pct|3|{c}//|1|IF 10 mA of either polarity, VCE 10 V, 25 C|~')
        for n,c in (('1','20'),('4','100')) for s,p in (('',drawn('DIP-6 (CASE 646BX)',[8.51,6.35,5.08],8,HOLE)),('SR2',dict(G646,loc='p. 9 CASE 646BY mounting footprint')))})
# --- Broadcom
F['leftovers/acpl-217'] = dict(maker='Broadcom',family='Broadcom ACPL-217, phototransistor optocoupler',revision='AV02-0470EN-DS104',summary='optocoupler with phototransistor, 3.75 kV, 80 V, half-pitch package, current transfer ratio {what}',
 rows=ratings(3,50,6,80,50,('-55','110'),3750)+"""
input_vf_V|4|/1.2/1.4|1|IF 20 mA
input_capacitance_pF|4|/30/|1|1 MHz
dark_current_nA|4|//100|1|VCE 48 V, no input current|~
ctr_at_mA|4|/5/|1|
ctr_sat_pct|4|/100/|1|IF 1 mA, VCE 0.4 V
vce_sat_V|4|//0.4|1|IF 8 mA, IC 2.4 mA
isolation_capacitance_pF|4|/0.6/1|1|1 MHz
bandwidth_kHz|4|/80/|1|VCC 5 V, IC 2 mA, 100 ohm, -3 dB
rise_time_us|4|/2/|1|VCC 10 V, IC 2 mA, 100 ohm
fall_time_us|4|/3/|1|VCC 10 V, IC 2 mA, 100 ohm
switching_load_ohm|4|/100/|1|
turn_off_us|4|/40/|1|saturated: 1.9 kohm, VCC 5 V, IF 16 mA
dvdt_immunity_V_ns|4|/10/|1|1.5 kV peak, 470 ohm, no input current""",
 gaps={'creepage_mm':NOCREEP},
 figures=[(6,4,(.05,174),*CI,'ctr_pct',1000,1,'VCE 5 V, 25 C','Figure 13',dict(within=.01)),(7,0,(34.4,5.88),*CT,'ctr_pct',1,20,'collector current at IF 5 mA over 5 mA, one typical part','Figure 15',dict(within=.01)),
          (5,3,(1.17,12),*VFC,'Figure 6',dict(flip=True,within=.004))],
 parts=grades(2,'0:50/600 A:80/160 B:130/260 C:200/400 D:300/600',lambda g:f'ACPL-217-50{g}E',lambda r,g:f'ctr_pct|2|{r}|1|IF 5 mA, VCE 5 V, 25 C|~',printed='ACPL-217',pins=FOUR,
              pkg=drawn('SO-4 (1.27 mm pitch)',[4.4,2.6,2.2],2,'The sheet gives no land pattern.')))


# --- relays with a MOSFET output: two transistors in series that block and carry either polarity
F['leftovers/assr-1218'] = dict(maker='Broadcom',family='Broadcom ASSR-12xx, solid state relay with MOSFET output',revision='AV02-0173EN',summary='solid state relay, 60 V, 0.2 A of either polarity, on at 3 mA, 3.75 kV',
 rows="""channels_count|1|/1/|1|single channel, normally off|~
creepage_mm|9|4.9//|1|external tracking
input_abs_max_mA|9|//25|1|absolute maximum, average
input_reverse_max_V|9|//5|1|absolute maximum
tj_abs_max_C|9|//125|1|absolute maximum
iout_max_A|10|//0.20|1|absolute maximum, average, 25 C ambient; less when warmer: figure 1 (p. 12)
off_state_max_V|10|//60|1|either polarity, absolute maximum
input_threshold_mA|10|//3|1|recommended smallest input current; the sheet advises 5 mA over temperature|~
ambient_max_C|10|-40//85|1|operating temperature|~
isolation_kV|11|3750//|0.001|rms, one minute|~
isolation_capacitance_pF|11|/0.4/|1|1 MHz|~
off_leakage_uA|11|//1|1|60 V, input at 0.8 V
input_vf_V|11|1.1/1.3/1.6|1|IF 5 mA
rds_on_ohm|11|/0.2/10|1|IF 5 mA, 200 mA, pulse, 25 C
turn_on_us|11|/0.13/5.0|1000|IF 5 mA, 200 mA
turn_off_us|11|/0.06/5.0|1000|IF 5 mA, 200 mA""",
 gaps={'output_capacitance_pF':'The sheet gives none.'},
 curves=traced(VF,'0.7:1.164 0.787:1.167 0.884:1.17 0.994:1.173 1.12:1.176 1.26:1.18 1.41:1.183 1.59:1.187 1.78:1.19 2:1.194 2.25:1.198 2.53:1.201 2.85:1.205 3.2:1.209 '
          '3.6:1.213 4.04:1.217 4.54:1.221 5.11:1.226 5.74:1.23 6.45:1.234 7.25:1.239 8.15:1.244 9.16:1.249 10.3:1.254 11.6:1.259 13:1.265 14.6:1.271 16.4:1.277 '
          '18.5:1.283 20.8:1.29 23.3:1.297 26.2:1.305 29.5:1.313','25 C','p. 13 Figure 7'),
 ambiguities=[('document','rds_on_ohm','The table on p. 11 gives 0.2 ohm typical, the feature list on p. 1 gives 1 ohm typical for either polarity.','the table')],
 parts={f'ASSR-1218-{n}03E':dict(printed='ASSR-1218',pins='ANODE CATHODE DRAIN2 DRAIN1',pkg=pack('SO-4 (ASSR-1218)',[4.4,4.3,2.2],6.0,2.54,1.2,.8,4,'',4,'land pattern recommendation')) for n in '05'})
F['leftovers/cpc1017'] = dict(maker='Littelfuse',family='Littelfuse (IXYS) CPC1017N, solid state relay with MOSFET output',revision='DS-CPC1017N-R10',summary='solid state relay, 60 V, 0.1 A of either polarity, on at 1 mA, 1.5 kV',
 rows="""channels_count|1|/1/|1|single pole, normally open|~;text
off_state_max_V|2|//60|1|peak, absolute maximum
input_reverse_max_V|2|//5|1|absolute maximum
input_abs_max_mA|2|//50|1|absolute maximum
isolation_kV|2|1500//|0.001|rms
ambient_max_C|2|-40//85|1|operating temperature|~
iout_max_A|2|//100|0.001|rms or DC, input 2 mA, 25 C; 80 mA at 80 C
rds_on_ohm|2|//16|1|100 mA, within 1 s of turning on, 25 C
off_leakage_uA|2|//1|1|60 V
turn_on_us|2|//10|1000|IF 5 mA, 10 V|~
turn_off_us|2|//10|1000|IF 5 mA, 10 V|~
output_capacitance_pF|2|/5/|1|50 V, no input current, 1 MHz
input_threshold_mA|2|/0.4/1|1|to carry 100 mA; the sheet advises 3 mA above 60 C|~
input_vf_V|2|0.9/1.2/1.5|1|IF 5 mA
isolation_capacitance_pF|2|/1/|1|1 MHz""",
 gaps={'creepage_mm':NOCREEP},
 parts={'CPC1017N':dict(pins='ANODE CATHODE DRAIN2 DRAIN1',pkg=pack('SOP-4 (CPC1017N)',[4.089,3.81,2.055],5.5,2.54,1.45,.55,4,'',6,'recommended PCB land pattern'),variants=[('CPC1017NTR','on tape and reel')])})
def relay(volts,amps,on,kv,**k):
    return dict(summary=f'solid state relay, {volts} V, {amps} A of either polarity, on at {on} mA, {kv} kV',**k)


SO6 = drawn('SOP-4 (11-4M1S, SO6 outline, 4 pins)',[4.55,3.7,2.2],10,'The sheet gives no land pattern.')
for file,mpn,rev,volts,ma,page,rows in (
    ('TLP172GM','TLP172GM(TPL,E','Rev.6.0','350','110',14,"""off_leakage_uA|5|/0.001/1|1|350 V
output_capacitance_pF|5|/30/|1|0 V, 1 MHz|~
input_threshold_mA|5|/0.8/3|1|to carry 110 mA; the sheet recommends 5 mA or more|~
rds_on_ohm|5|/35/50|1|110 mA, input 5 mA, 25 C|~
rds_on_1s_ohm|5|/22/35|1|110 mA, input 5 mA, within 1 s, 25 C
turn_on_us|5|/0.5/1|1000|input 5 mA, 20 V, 200 ohm|~
turn_off_us|5|/0.1/0.5|1000|input 5 mA, 20 V, 200 ohm|~"""),
    ('TLP172AM','TLP172AM(TPL,E','Rev.9.0','60','500',10,"""off_leakage_uA|5|/0.0001/1|1|60 V
output_capacitance_pF|5|/20/|1|0 V, 1 MHz|~
input_threshold_mA|5|/1/3|1|to carry 500 mA; the sheet recommends 5 mA or more|~
rds_on_ohm|5|/1/2|1|500 mA, input 5 mA, 25 C|~
turn_on_us|5|/0.6/2|1000|input 5 mA, 20 V, 200 ohm|~
turn_off_us|5|/0.1/0.5|1000|input 5 mA, 20 V, 200 ohm|~""")):
    F['leftovers/'+file] = relay(volts,int(ma)/1000,3,3.75,maker='Toshiba',family=f'Toshiba {file}, photorelay with MOSFET output',revision=rev,
     rows=f"""channels_count|1|/1/|1|one normally open switch|~
creepage_mm|1|5.0//|1|
input_abs_max_mA|3|//30|1|absolute maximum, 25 C ambient; 0.3 mA less per K above
input_reverse_max_V|3|//6|1|absolute maximum
off_state_max_V|3|//{volts}|1|either polarity, absolute maximum
iout_max_A|3|//{ma}|0.001|absolute maximum, 25 C ambient; {'1.1' if ma=='110' else '5.0'} mA less per K above
tj_abs_max_C|3|//125|1|absolute maximum|~
ambient_max_C|3|-40//110|1|operating temperature|~
input_vf_V|5|1.1/1.27/1.4|1|IF 10 mA
input_capacitance_pF|5|/30/|1|1 MHz|~
isolation_capacitance_pF|5|/0.8/|1|1 MHz|~
isolation_kV|5|3750//|0.001|rms, one minute|~
"""+rows,
     curves=traced(VF,'0.11:1.082 0.131:1.087 0.155:1.093 0.184:1.098 0.219:1.104 0.26:1.109 0.309:1.115 0.367:1.121 0.436:1.127 0.519:1.133 0.616:1.139 0.732:1.145 0.869:1.152 1.03:1.158 '
          '1.23:1.165 1.46:1.172 1.73:1.179 2.06:1.186 2.44:1.193 2.9:1.201 3.45:1.209 4.1:1.217 4.87:1.225 5.79:1.234 6.87:1.244 8.17:1.254 9.7:1.265 11.5:1.276 '
          '13.7:1.289 16.3:1.303 19.3:1.318 23:1.335 27.3:1.353','25 C','p. 6 Fig. 14.1.3'),
     parts={mpn:dict(printed=file,pins='1=ANODE 3=CATHODE 4=DRAIN1 6=DRAIN2',pkg=dict(SO6,loc=f'p. {page} package outline'))})
SOP4 = dict(rows=6.0,pitch=2.54,long=1.2,wide=.8,pins=4,numbers='')
F['leftovers/G3VM-61VY4'] = dict(maker='Omron',family='Omron G3VM-61VY4 / G3VM-351VY1, MOS FET relay',revision='K347-E1-01',summary='solid state relay, {what} of either polarity, on at 1 mA, 3.75 kV',
 rows="""channels_count|1|/1/|1|one normally open switch|~;text
input_abs_max_mA|2|//30|1|absolute maximum, 25 C ambient; 0.3 mA less per K above
input_reverse_max_V|2|//6|1|absolute maximum
tj_abs_max_C|2|//125|1|absolute maximum|~
ambient_max_C|2|-40//85|1|operating temperature|~
input_vf_V|2|1.1/1.27/1.4|1|IF 10 mA|~
input_capacitance_pF|2|/30/|1|1 MHz|~
isolation_capacitance_pF|2|/0.8/|1|1 MHz|~
creepage_mm|3|5.0//|1|""",
 calc={'isolation_kV':(dict(min=3.75),'3,750 V rms, one minute','p. 2')},
 curves=traced(VF,'0.11:1.086 0.131:1.092 0.156:1.098 0.186:1.105 0.222:1.111 0.264:1.118 0.315:1.125 0.375:1.132 0.447:1.139 0.533:1.146 0.635:1.153 0.756:1.16 0.901:1.167 1.07:1.174 '
          '1.28:1.181 1.52:1.188 1.82:1.195 2.16:1.202 2.58:1.209 3.07:1.217 3.66:1.224 4.36:1.232 5.2:1.241 6.2:1.249 7.38:1.259 8.8:1.269 10.5:1.28 12.5:1.292 '
          '14.9:1.305 17.7:1.32 21.1:1.336 25.2:1.353 30:1.373','25 C, average','p. 4 figure IF - VF'),
 notes=['The sheet recommends an input current of 2 mA (p. 3).'],
 parts={m:dict(what=w,calc={'off_leakage_uA':(dict(typ=leak,max=1),f'{leak*1000:.0f} nA typical, 1,000 nA at most, {volts} V','p. 2')},printed=m,pins='ANODE CATHODE DRAIN2 DRAIN1',pkg=dict(pack('SOP-4 (Omron special SOP 4-pin)',[4.55,3.7,2.3],page=6,what='actual mounting pad dimensions, the smaller one of the two row distances 6 to 6.3 mm',**SOP4)),rows=r) for m,w,leak,volts,r in (
        ('G3VM-61VY4','60 V, 0.7 A',0.002,60,"""off_state_max_V|2|//60|1|either polarity, absolute maximum|~
iout_max_A|2|//700|0.001|absolute maximum, continuous, to 50 C ambient; 8.3 mA less per K above|~
input_threshold_mA|2|/0.1/1|1|to carry the rated current|~
rds_on_ohm|2|/0.15/0.3|1|700 mA, input 2 mA, 25 C|~
output_capacitance_pF|2|/100/|1|0 V, 1 MHz|~
turn_on_us|2|/3/6|1000|input 2 mA, 20 V, 200 ohm|~
turn_off_us|2|/0.4/1|1000|input 2 mA, 20 V, 200 ohm|~"""),
        ('G3VM-351VY1','350 V, 0.11 A',0.001,350,"""off_state_max_V|2|//350|1|either polarity, absolute maximum|~
iout_max_A|2|//110|0.001|absolute maximum, continuous, 25 C ambient; 1.1 mA less per K above|~
input_threshold_mA|2|/0.2/1|1|to carry the rated current|~
rds_on_ohm|2|/28/50|1|110 mA, input 2 mA, 25 C; 22 ohm, at most 35 ohm within 1 s|~
output_capacitance_pF|2|/30/|1|0 V, 1 MHz|~
turn_on_us|2|/1/2|1000|input 2 mA, 20 V, 200 ohm|~
turn_off_us|2|/0.5/1|1000|input 2 mA, 20 V, 200 ohm|~"""))})
F['leftovers/KAQY214S'] = dict(maker='Cosmo',family='Cosmo KAQY214, solid state relay with MOSFET output',revision='69M00005.6',summary='solid state relay, 400 V, 0.13 A of either polarity, on at 3 mA, {what} kV',
 rows="""channels_count|1|/1/|1|one normally open switch|~
input_abs_max_mA|3|//50|1|absolute maximum, continuous
input_reverse_max_V|3|//5|1|absolute maximum
off_state_max_V|3|//400|1|absolute maximum
iout_max_A|3|//130|0.001|absolute maximum, continuous, 25 C ambient; less when warmer: figure 1 (p. 5)
ambient_max_C|3|-40//85|1|operating temperature|~
tj_abs_max_C|3|//100|1|absolute maximum
input_vf_V|3|/1.2/1.5|1|IF 10 mA
input_threshold_mA|3|//3.0|1|to carry 100 mA at 20 V; the sheet asks for 5 mA or more (p. 7)
off_leakage_uA|3|/0.2/1.0|1|400 V, no input current
isolation_capacitance_pF|3|/6/|1|1 MHz
rds_on_ohm|3|/20/30|1|100 mA, input 10 mA, 25 C
turn_on_us|3|/0.3/1.0|1000|input 10 mA, 20 V, 100 mA
turn_off_us|3|/0.1/1.0|1000|input 10 mA, 20 V, 100 mA""",
 gaps={'creepage_mm':NOCREEP,'output_capacitance_pF':'Only figure 12 (p. 6) gives it.'},
 parts={m:dict(what=v,pins='ANODE CATHODE DRAIN2 DRAIN1',pkg=p,rows=f'isolation_kV|3|{int(float(v)*1000)}//|0.001|rms|~') for m,v,p in (
        ('KAQY214','5',bare(drawn('DIP-4 (KAQY214)',[6.5,4.6,3.7],2,HOLE))),('KAQY214S','1.5',drawn('SOP-4 (KAQY214S)',[4.4,3.9,2.5],2,'The sheet gives no land pattern.')))})
GJ = dict(maker='Supsic',gaps={'creepage_mm':NOCREEP,'tj_max_C':'The sheet gives none.'})
F['leftovers/GAQY212GSX'] = relay(60,1.0,2,2.5,family='Supsic GAQY212GSX, solid state relay with MOSFET output',revision='Rev 1, Dec, 2016 (in the page footers, which are drawings)',undated=True,**GJ,
 rows="""channels_count|1|/1/|1|one normally open switch|~
input_abs_max_mA|2|//50|1|absolute maximum, continuous
input_reverse_max_V|2|//5|1|absolute maximum
off_state_max_V|2|//60|1|AC peak or DC, absolute maximum
iout_max_A|2|//1.0|1|absolute maximum, 25 C ambient; less when warmer: first figure of p. 3
isolation_kV|2|2500//|0.001|rms, one minute
ambient_max_C|2|-40//85|1|operating temperature|~
input_vf_V|2|/1.32/1.46|1|IF 10 mA
input_threshold_mA|2|/0.8/2.0|1|the sheet recommends 5 to 30 mA
rds_on_ohm|2|/0.18/0.35|1|1 A, input 5 mA, within 1 s, 25 C
off_leakage_uA|2|//0.1|1|60 V|~
output_capacitance_pF|2|/68/|1|0 V, 1 MHz
turn_on_us|2|/0.35/0.5|1000|input 5 mA, 1 A
turn_off_us|2|/0.1/0.3|1000|input 5 mA, 1 A|~
isolation_capacitance_pF|2|/0.8/1.5|1|1 MHz""",
 parts={'GAQY212GSX':dict(pins='ANODE CATHODE DRAIN2 DRAIN1',pkg=pack('SOP-4 (GAQY212GSX)',[4.4,4.3,2.2],page=4,what='recommended mounting pad',**SOP4))})
F['leftovers/GAQY252G3S'] = relay(60,2.5,3,3.75,family='Supsic GAQY252G3S, solid state relay with MOSFET output',revision='Rev. 1.2',**GJ,
 rows="""channels_count|1|/1/|1|one normally open switch|~
input_abs_max_mA|2|//50|1|absolute maximum, continuous
input_reverse_max_V|2|//5|1|absolute maximum
off_state_max_V|2|//60|1|AC peak or DC, absolute maximum
iout_max_A|2|//2.5|1|absolute maximum, 25 C ambient; less when warmer: first figure of p. 4
isolation_kV|2|3750//|0.001|rms, one minute
ambient_max_C|2|-40//85|1|operating temperature|~
input_vf_V|2|/1.2/1.4|1|IF 10 mA
input_threshold_mA|2|/0.5/3.0|1|the sheet recommends 5 to 30 mA
rds_on_ohm|2|/0.06/0.1|1|100 mA, input 5 mA, within 1 s, 25 C
off_leakage_uA|2|//1.0|1|60 V
output_capacitance_pF|2|/150/|1|0 V, 1 MHz
turn_on_us|2|/1.5/3.0|1000|input 5 mA, 100 mA
turn_off_us|2|/0.1/0.3|1000|input 5 mA, 100 mA
isolation_capacitance_pF|2|/0.8/1.5|1|1 MHz""",
 parts={'GAQY252G3S':dict(pins='ANODE CATHODE DRAIN2 DRAIN1',pkg=pack('SOP-4 (GAQY252G3S)',[4.4,4.3,2.2],page=5,what='recommended mounting pad',**SOP4))})


F = SHEETS['reference']
# --- Analog Devices (Linear Technology) and Renesas references
MS8 = dict(name='MSOP-8 (MS8, 05-08-1660)',body_mm=[3,3,1.1],lands_mm=rowgen.dual(8,4.211,.65,.889,.42),loc='p. 23 recommended solder pad layout')

LS8 = drawn('LCC-8 (LS8, 05-08-1852)',[5,5,1.55],24,'Pad 8 of the land pattern (2.50 mm long from 0.5 mm off the centre) does not fit the overall 5.80 mm; the others are drawn on p. 24.')


def ltc6655(v,g,ls=False):
    pct,tc = {'B':(.025,'1/2'),'C':(.05,'2.5/5')}[g]
    f = float(v)
    return series(v,4,pct,f'{pct:g} %, {tc[-1]} ppm/C, 5 mA',f"""reference_V|4|/{v if '.' in v else v+'.000'}/|1|25 C|~
tempco_ppm_C|4|/{tc}|1|-40 to 125 C
line_regulation_ppm_V|4|/5/25|1|VOUT + 0.5 V to 13.2 V, 25 C; 40 maximum from -40 to 125 C
load_regulation_ppm_mA|4|/3/15|1|sourcing 5 mA; typical at 25 C, maximum from -40 to 125 C|~
load_regulation_sink_ppm_mA|4|/{'20/45' if ls else '10/30'}|1|sinking 5 mA; typical at 25 C, maximum from -40 to 125 C|~
iout_max_mA|4|//5|1|sourcing and sinking, in the conditions of the operating voltage|~
vin_abs_max_V|2|//13.2|1|absolute maximum
theta_ja_K_W|2|/{'120/|1|LS8' if ls else '300/|1|MS8'} package
tj_abs_max_C|2|//150|1|absolute maximum
quiescent_uA|5|/5/7|1000|no load, 25 C
quiescent_hot_uA|5|//7.5|1000|no load, -40 to 125 C
shutdown_uA|5|//20|1|SHDN at ground, -40 to 125 C
current_short_mA|5|/20/|1|to ground or to VIN
en_high_V|5|2.0//|1|
en_low_V|5|//0.8|1|
noise_uV|5|/0.67/|{f}|rms, 10 Hz to 1 kHz; printed as 0.67 ppm
noise_pp_uV|5|/0.25/|{f}|peak to peak, 0.1 to 10 Hz; printed as 0.25 ppm
turn_on_us|5|/400/|1|to 0.1 %, 2.7 uF""",(.5,3 if f<=2.5 else 0),13.2,'p. 4 operating voltage',at='5 mA',pkg=LS8 if ls else MS8,pins='SHDN VIN GND GND GND VOUT_S VOUT_F GND',
      calc=dict(load_capacitance_uF=(dict(min=2.7,max=100),'required, of low series resistance','p. 11 applications information'),
                **({} if f<=2.5 else dict(dropout_mV=(dict(max=500),'5 mA; 200 mV without load','p. 4 operating voltage')))),
      gaps={'reference_vs_temperature':'The figures (p. 6 to 8) show three single parts of three voltages.',**({'dropout_mV':'The supply of 3 V at least is set by the inner circuit; the sheet gives no dropout for this voltage.'} if f<=2.5 else {})})


F['leftovers/ltc6655'] = dict(maker='Analog Devices',family='Analog Devices LTC6655, low-noise buried-zener series reference',revision='6655fe',summary='series reference with shutdown, 0.67 ppm rms noise, {what}',rows='',
 notes=['Pins 3, 5 and 8 are to be tied to ground at pin 4.'],
 parts={**{f'LTC6655{g}HMS8-{v}#PBF':dict(ltc6655(v,g),printed=f'LTC6655{g}HMS8-{v}') for v in ('1.25','2.048','2.5','3','3.3','4.096','5') for g in 'BC'},
        **{f'LTC6655{g}HLS8-{v}#PBF':dict(ltc6655(v,g,True),printed=f'LTC6655{g}HLS8-{v}') for v in ('2.5','4.096','5') for g in 'BC'}})

P3064 = dict(name='SOT-23 (P3.064A)',body_mm=[2.92,1.3,1.12],lands_mm=[['1',-.95,1.075,.6,1.25],['2',.95,1.075,.6,1.25],['3',0,-1.075,.6,1.25]],loc='p. 22 recommended land pattern')
#        order code: volts, page, %, input, top, mA, IQ, line, load, sink, short, turn-on ms, noise pp, noise rms
ISL = {'DIH309Z':('0.9',3,.7,'2.0','5.5','10','0.35','30','6','23','30','1','40','10'),'DIH310Z':('1.024',4,.7,'2.7','5.5','7','0.31','80','25','50','50','4','30','52'),
       'DIH312Z':('1.25',4,.6,'2.7','5.5','7','0.31','80','25','50','50','4','30','52'),'CIH315Z':('1.5',5,.5,'2.7','5.5','7','0.31','80','10','50','50','4','30','52'),
       'CIH320Z':('2.048',5,.3,'2.7','5.5','7','0.31','80','25','50','50','4','30','52'),'CIH325Z':('2.5',6,.3,'2.7','5.5','7','0.31','80','25','50','50','4','30','52'),
       'CIH330Z':('3.0',6,.2,'3.2','5.5','7','0.31','80','25','50','50','4','30','52'),'CIH333Z':('3.3',7,.2,'3.5','5.5','10','0.31','80','25','50','50','4','30','52'),
       'CIH341Z':('4.096',7,.2,'4.5','8.0','10','0.5','80','10','20','80','4','30','52'),'CIH350Z':('5.0',8,.2,'5.5','8.0','10','0.5','80','10','20','80','4','30','52')}


def isl21080(k):
    v,p,pct,lo,hi,ma,iq,line,load,sink,short,ton,pp,rms = ISL[k]
    f = 1/float(v)
    return dict(what=f'{v} V, {pct:g} %',printed=f'ISL21080{k}-TK',pkg=P3064,pins='VIN VOUT GND',rows=f"""reference_V|{p}|/{v}/|1|no load
tolerance_pct|{p}|//{pct}|1|initial accuracy, 25 C
tempco_ppm_C|{p}|//50|1|box method, -40 to 85 C
vin_V|{p}|{lo}//{hi}|1|-40 to 85 C
quiescent_uA|{p}|/{iq}/1.5|1|maximum from -40 to 85 C
line_regulation_ppm_V|{p}|/{line}/350|{f}|printed as {line} typical and 350 uV/V
load_regulation_ppm_mA|{p}|/{load}/100|{f}|sourcing 0 to {ma} mA; printed as {load} typical and 100 uV/mA
load_regulation_sink_ppm_mA|{p}|/{sink}/350|{f}|sinking 0 to {ma} mA; printed as {sink} typical and 350 uV/mA
iout_max_mA|{p}|//{ma}|1|the range of the load regulation, sourcing and sinking
current_short_mA|{p}|/{short}/|1|25 C, output at ground
turn_on_us|{p}|/{ton}/|1000|to 0.1 %, no load
noise_pp_uV|{p}|/{pp}/|1|peak to peak, 0.1 to 10 Hz
noise_uV|{p}|/{rms}/|1|rms, 10 Hz to 1 kHz
vin_abs_max_V|3|//{'10' if hi=='8.0' else '6.5'}|1|absolute maximum""")


F['leftovers/isl21080'] = dict(maker='Renesas',family='Renesas ISL21080, nanopower floating-gate series reference',revision='FN6934 Rev.7.00',summary='series reference with 0.31 uA supply, {what}, 50 ppm/C, -40 to 85 C',
 rows="""theta_ja_K_W|3|/275/|1|board of high thermal conductivity
theta_jc_top_K_W|3|/110/|1|
tj_abs_max_C|3|//107|1|absolute maximum""",
 gaps={'dropout_mV':'Given as figures only; the smallest input is in vin_V.','load_capacitance_uF':'The sheet gives no range: 1 nF lowers the noise, 0.1 uF makes the amplifier less stable (p. 17).','reference_vs_temperature':'The figures show three single parts.'},
 notes=['X-ray inspection after assembly may shift the output (p. 15).'],
 parts={f'ISL21080{k}-TK':isl21080(k) for k in ISL})


# --- onsemi NCP51460 and Texas Instruments REF102
F['leftovers/ncp51460'] = dict(maker='onsemi',family='onsemi NCP51460, micropower series reference',revision='January, 2026 - Rev. 2',summary='series reference, {what}, 28 V input, 20 mA, 0 to 100 C',rows='',
 gaps={'reference_vs_temperature':'The figures (p. 3) show single parts.'},
 notes=['The output takes no load capacitance or up to 100 uF; ceramic capacitors ring least with 2 ohm in series (p. 8 and 9).'],
 parts={'NCP51460SN33T1G':dict(what='3.3 V, 1 %',pins='VIN VOUT GND',
        pkg=dict(name='SOT-23 (CASE 318)',body_mm=[2.9,1.3,1.11],lands_mm=[['1',-.95,.975,.56,.95],['2',.95,.975,.56,.95],['3',0,-.975,.56,.95]],loc='p. 12 recommended mounting footprint'),
        calc=dict(tolerance_pct=(dict(max=1),'0 to 100 C, with the drift','p. 3 electrical characteristics'),vin_V=(dict(min=4.2,max=28),'the output voltage and 0.9 V at least','p. 2 operating ranges'),
                  load_capacitance_uF=(dict(min=0,max=100),'25 C; aluminium, ceramic and tantalum','p. 9 output decoupling capacitor')),
        rows="""reference_V|3|3.267/3.3/3.333|1|no load, 0 to 100 C
tempco_ppm_C|3|/18/|1|0 to 100 C
line_regulation_ppm_V|3|/150/500|1|VOUT + 0.9 V to VOUT + 2.5 V; 65 typical and 130 maximum from there to VOUT + 20 V
load_regulation_ppm_mA|3|/120/300|1|sourcing 0 to 20 mA; 150 typical to 10 mA, 1100 typical and 4000 maximum to 0.1 mA
dropout_mV|3|/0.9/1.4|1000|10 mA, output 2 % low; 0.65 V typical and 0.9 V maximum without load
quiescent_uA|3|/140/200|1|no load, 25 C
quiescent_hot_uA|3|//220|1|no load, 0 to 100 C
iout_max_mA|1|//20|1|sourcing
current_short_mA|3|/80/|1|output at ground, 25 C
noise_pp_uV|3|/12/|1|peak to peak, 0.1 to 10 Hz
noise_uV|3|/18/|1|rms, 10 Hz to 1 kHz
vin_abs_max_V|2|-15//30|1|absolute maximum
theta_ja_K_W|2|/246/|1|50 mm2 of 1 oz copper on FR4
tj_abs_max_C|2|//150|1|absolute maximum""")})


F['ti/ref102'] = dict(maker='Texas Instruments',family='REF102, precision buried-zener series reference',summary='series reference, {what}, 1.4 mA, -25 to 85 C',
 rows="""noise_pp_uV|3|/5/|1|peak to peak, 0.1 to 10 Hz
iout_max_mA|3|//10|1|sourcing; sinks 5 mA
quiescent_uA|3|//1.4|1000|no load, 25 C
turn_on_us|3|/15/|1|to 0.1 %, noise reduction pin open
vin_V|3|11.4//36|1|
vin_abs_max_V|2|//40|1|absolute maximum""",
 calc=dict(load_capacitance_uF=(dict(max=.001),'1000 pF, largest capacitive load','p. 3 electrical characteristics'),dropout_mV=(dict(max=1400),'the smallest input of 11.4 V less the output of 10 V','p. 3 input voltage range')),
 gaps={'reference_vs_temperature':'The sheet has no such figure.','tj_max_C':'The sheet gives the ambient range only (-25 to 85 C).','theta_ja_K_W':'Not in the data sheet.','noise_uV':'Only the noise from 0.1 to 10 Hz is given.'},
 parts={f'REF102{g}U':dict(what=f'10 V, {pct:g} %, {tc} ppm/C',pkg='D8',pins='NC V+ NC COM TRIM VOUT NC NR',calc=dict(tolerance_pct=(dict(max=pct),'initial accuracy, 25 C','p. 3 electrical characteristics')),
        rows=f"""reference_V|3|{lo}/10/{hi}|1|no load, 25 C
tempco_ppm_C|3|//{tc}|1|box method, -25 to 85 C
line_regulation_ppm_V|3|//{line}|1|11.4 to 36 V
load_regulation_ppm_mA|3|//{load}|1|sourcing 0 to 10 mA
load_regulation_sink_ppm_mA|3|//{2*load}|1|sinking 0 to 5 mA""") for g,pct,tc,lo,hi,line,load in (('A',.1,'10','9.99','10.01',2,20),('B',.05,'5','9.995','10.005',1,10),('C',.025,'2.5','9.9975','10.0025',1,10))})


# --- Texas Instruments LM4041-N, fixed 1.225 V (the part of the name says 1.2)
#       page, noise page, tolerance %, error at 25 C, over the range mV | smallest current uA, over the range | drift limit | change to 1 mA, over the range | change 1 to 12 mA, over the range | impedance
L4041 = {'A':(7,7,'0.1','1.2','9.2','45/60','65','100','0.7/1.5','2','4/6','8','0.5/1.5'),'B':(7,7,'0.2','2.4','10.4','45/60','65','100','0.7/1.5','2','4/6','8','0.5/1.5'),
         'C':(8,9,'0.5','6','14','45/60','65','100','0.7/1.5','2','2.5/6','8','0.5/1.5'),'D':(8,9,'1.0','12','24','/65','70','150','/2','2.5','/8','10','/2'),
         'E':(8,9,'2.0','25','36','/65','70','150','/2','2.5','/8','10','/2')}


def lm4041(g):
    p,q,pct,err,hot,imin,iminh,tc,low,lowh,high,highh,z = L4041[g]
    return dict(what=f'{float(pct):g} %',printed=f'LM4041{g}IM3',pkg='DBZ',pins='CATHODE;ANODE;open or to ANODE',rows=f"""reference_V|{p}|/1.225/|1|100 uA, 25 C
tolerance_pct|{p}|//{pct}|1|initial tolerance of the grade, 25 C
reference_error_mV|{p}|//{err}|1|largest deviation either way, 100 uA, 25 C
reference_error_hot_mV|{p}|//{hot}|1|largest deviation either way, 100 uA, -40 to 85 C
tempco_ppm_C|{p}|/15/{tc}|1|either sign, 1 mA; typical at 25 C, limit of the average from -40 to 85 C|~
cathode_min_mA|{p}|/{imin}|0.001|25 C
cathode_min_hot_mA|{p}|//{iminh}|0.001|-40 to 85 C
current_regulation_low_mV|{p}|/{low}|1|change from the smallest current to 1 mA, 25 C|~
current_regulation_low_hot_mV|{p}|//{lowh}|1|the same from -40 to 85 C
current_regulation_high_mV|{p}|/{high}|1|change from 1 to 12 mA, 25 C|~
current_regulation_high_hot_mV|{p}|//{highh}|1|the same from -40 to 85 C
dynamic_impedance_ohm|{p}|/{z}|1|1 mA, 120 Hz, 25 C
noise_uV|{q}|/20/|1|rms, 10 Hz to 10 kHz, 100 uA""")


F['ti/lm4041-n'] = dict(maker='Texas Instruments',family='Texas Instruments LM4041-N, precision shunt reference',summary='fixed 1.225 V shunt reference to 12 mA, {what}, -40 to 85 C',
 rows="""cathode_max_mA|5|//12000|0.001|recommended operating conditions
cathode_abs_max_mA|5|//20|1|absolute maximum reverse current
tj_max_C|5|//125|1|used by the sheet to derate the dissipation|text
theta_ja_K_W|6|/291.9/|1|SOT-23
theta_jc_top_K_W|6|/114.3/|1|SOT-23
theta_jb_K_W|6|/62.3/|1|SOT-23""",
 gaps={'load_capacitance_uF':'The sheet says that no capacitor is needed and any capacitive load is tolerated (p. 1), without a number.','reference_vs_temperature':'The figure (typical characteristics) is not read.','impedance_vs_frequency':'The figures (typical characteristics) are not read.'},
 parts={f'LM4041{g}IM3-1.2/NOPB':lm4041(g) for g in 'ABCDE'})

F = SHEETS['load_switch']
# --- WCH
SOT = '9.1 package table; the sheet draws no land pattern'
F['lcsc/C5456874'] = dict(maker='WCH',family='WCH CH213, ideal diode with current limit',revision='V1.1',summary='ideal diode, 2.2 to 5.5 V, 0.5 A, 160 mOhm, with fixed current limit and reverse blocking{what}',
 rows="""vin_V|3|2.2//5.5|1|the higher one of input and output
vin_abs_max_V|3|-6.5//6.5|1|input; the output -0.5 to 6.5 V
iout_max_A|3|/500/900|0.001|range of the diode current at 5 V, rated 500 mA
rds_on_mohm|3|120/160/240|1|5 V, 500 mA, 25 C
vin_at_V|3|/5.0/|1|input of rds_on_mohm|~
rds_on_3V_mohm|3|170/230/340|1|3 V, 300 mA, 25 C
quiescent_uA|3|/3.6/10|1|5 V, on, 25 C
shutdown_uA|3|/2.7/10|1|out of the output, 5 V, diode off (output above the input)
reverse_leakage_uA|3|/0/3|1|from output to input with the diode off, 5 V
diode_on_threshold_mV|3|/14/|1|input to output
current_limit_A|3|1.05/1.3/1.6|1|5 V, 25 C
current_short_A|3|180/250/330|0.001|5 V, output at ground
limit_response_us|3|/10/60|1|1 uF
turn_on_us|3|/600/1200|1|5 V, 1 uF
tsd_C|3|/130/|1|rising
tsd_falling_C|3|/100/|1|falling""",
 gaps=dict(tj_max_C='The sheet gives the ambient range (-40 to 85 C) and the shutdown temperature only.',rise_time_us='The sheet gives the turn-on time only (600 us).',discharge_ohm='The sheet describes no output discharge.',
           rds_on_vs_temperature='The sheet gives no resistance against temperature.'),
 curves=tab(3,'3:230 5:160','typical, 300 mA at 3 V, 500 mA at 5 V, 25 C'),
 parts={'CH213K':dict(what='',pins='GND VOUT VIN',pkg=drawn('SOT-23-3',[2.9,1.6,1.35],8,SOT),rows='channels_count|1|/1/|1|one diode|~\ntheta_ja_K_W|3|/220/|1|SOT23, board not named'),
        'CH213B':dict(what=', two diodes',pins='VIN1 GND VIN2 VOUT2 VOUT1',pkg=drawn('SOT-23-5 (called SOT23-6)',[2.9,1.6,1.35],9,'9.2 package table; the sheet draws no land pattern'),
                      rows='channels_count|2|/2/|1|two diodes with a common ground|~;text\ntheta_ja_K_W|3|/220/|1|SOT23, board not named',notes=['Currents and resistance are of one diode: the sheet calls the part two CH213K with a common ground.']),
        'CH213L':dict(what='',pins='1=NC 2=GND 3=VIN 4=VOUT 5=NC 6=NC 0=GND',pkg=dict(name='DFN-6 with pad (2 x 2 mm)',body_mm=[2,2,.8],loc='p. 10 drawing, the greatest height of the higher one of the two',nolands='The drawing on p. 10 gives no land pattern.'),
                      rows='channels_count|1|/1/|1|one diode|~\ntheta_ja_K_W|3|/140/|1|DFN6, board not named',notes=['Pin 0 is the pad under the package.'])})
F['lcsc/C7462749'] = dict(maker='WCH',family='WCH CH217, USB power switch with adjustable current limit',revision='V1.3',summary='2.7 to 5.5 V, 70 mOhm power switch with adjustable current limit from {what}',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|3|2.7//5.5|1|
vin_abs_max_V|2|-0.4//6|1|VIN, VOUT
iout_max_A|1|//2.7|1|the highest current the sheet names, set with ISET
rds_on_mohm|3|40/70/110|1|VIN 5 V, 500 mA, 25 C
vin_at_V|3|/5.0/|1|input of rds_on_mohm|~
quiescent_uA|3|30/75/180|1|VIN 5 V, on, 30 kohm at ISET, 25 C
shutdown_uA|3|/0.1/3|1|VIN 5 V, 25 C
en_high_V|3|1.6//|1|
en_low_V|3|//0.7|1|
current_limit_A|3|1.7/2.0/2.4|1|30 kohm at ISET
current_short_fraction|3|40/54/65|0.01|output at ground, of the current limit
uvlo_rising_V|3|1.9/2.35/2.7|1|
uvlo_falling_V|3|1.7/2.15/2.5|1|
flag_delay_us|3|4/7/11|1000|from the fault to FLAG#
tsd_C|3|/145/|1|rising
theta_ja_K_W|3|/220/|1|SOT23-6, board not named""",
 gaps=dict(tj_max_C='The sheet gives the ambient range (-40 to 85 C) and the shutdown temperature only.',rise_time_us='The sheet gives none.',discharge_ohm='The output is discharged when the switch is off (p. 2); the sheet gives no resistance.',
           reverse_leakage_uA='The sheet says that no reverse current flows when off (p. 1), without a number.',rds_on_vs_vin='The sheet gives one value.',rds_on_vs_temperature='The sheet gives no resistance against temperature.'),
 equations={'current_limit_setting':('Iset (A) = 60/Rset (kohm), Rset 22 kohm or more','p. 2 current limit','30 kohm gives 2 A, as in the table')},
 parts={f'CH217{m}':dict(what=w,pins=f'VOUT GND FLAG# {en} ISET VIN',pkg=drawn('SOT-23-6',[2.9,1.6,1.35],5,SOT),rows=f'tsd_falling_C|3|/{t}/|1|falling\ncurrent_limit_set_A|2|{lo}//|0.001|lowest setting; the highest is 2.7 A')
        for m,w,en,lo,t in (('A','0.1 to 2.7 A, enabled by a low level','EN#','100','105'),('S','0.1 to 2.7 A','EN','100','105'),('K','0.4 to 2.7 A, enabled by a low level','EN#','400','130'))})


F['ti/tpd3s014'] = dict(maker='Texas Instruments',family='Texas Instruments TPD3S0x4, USB power switch with line protection',summary='5 V, {what} current-limited switch for a USB host port, with ESD diodes for both data lines',
 rows="""channels_count|1|/1/|1|one switch|~
vin_V|4|4.5//5.5|1|recommended
vin_abs_max_V|4|-0.3//6|1|VIN, VOUT, EN, D1, D2
vin_at_V|5|/5/|1|input of rds_on_mohm|~
quiescent_uA|6|/66/94|1|on, no load, -40 to 125 C
shutdown_uA|6|/0.02/10|1|off, no load, -40 to 125 C
reverse_leakage_uA|6|/0.2/20|1|from output at 5.5 V, input at 0 V, -40 to 125 C
en_high_V|4|2//|1|
en_low_V|4|//0.7|1|
rise_time_us|6|0.4/0.64/0.9|1000|VIN 5 V, 1 uF, 100 ohm
fall_time_us|6|0.25/0.4/0.8|1000|VIN 5 V, 1 uF, 100 ohm
turn_on_us|6|1/1.6/2.2|1000|VIN 5 V, 1 uF, 100 ohm
turn_off_us|6|1.7/2.1/2.7|1000|VIN 5 V, 1 uF, 100 ohm
limit_response_us|6|/2/|1|half load to a short of 50 mohm; for reference only
discharge_ohm|6|300/456/800|1|VIN 5 V, VOUT 5 V, off
uvlo_rising_V|6|3.5/3.77/4|1|
tsd_C|6|/155/|1|not in current limit; 135 C in current limit
tj_max_C|4|-40//125|1|operating range
theta_ja_K_W|5|/185.8/|1|JEDEC; 120.3 K/W on the board of the thermal section
cj_pF|5|/1.4/|1|D1 or D2 to ground, 2.5 V, 1 MHz
esd_contact_kV|4|/12000/|0.001|IEC 61000-4-2, OUT, D1, D2, either polarity""",
 gaps=dict(rds_on_vs_vin='The sheet gives the resistance at 5 V only.',rds_on_vs_temperature='The sheet draws no resistance against temperature; the table gives the maximum from -40 to 125 C.'),
 notes=['The switch blocks reverse current while it is off.'],
 parts={f'TPD3S0{n}4DBVR':dict(what=f'{i} A',printed=f'TPD3S0{n}4',pins='EN GND IN OUT D1 D2',pkg=pack('SOT-23-6 (DBV0006A)',[2.9,1.6,1.45],2.6,.95,1.1,.6,6,'',29,'land pattern example'),
        rows=f'iout_max_A|4|//{i}|1|recommended, continuous\nrds_on_mohm|5|{r}|1|25 C\nrds_on_hot_mohm|6|//{h}|1|-40 to 125 C|~\ncurrent_limit_A|6|{l}|1|-40 to 125 C') for n,i,r,h,l in (('1','0.5','/97/110','154','0.65/0.85/1.05'),('4','1.5','/74/91','121','1.60/2.15/2.70'))})


# --- Microchip MCP73812, by the rules of partgen_charger.py
partgen_charger.F = {'C144308':dict(maker='Microchip',family='MCP73811, MCP73812',revision='DS22036B',summary='500 mA linear charger for one lithium cell, {what}',
 parts={'MCP73812T-420I/OT':dict(what='4.2 V, charge enable input, no termination, no preconditioning',pins='CE VSS VBAT VDD PROG',package=dict(name='SOT-23-5',body_mm=[2.9,1.55,1.45],loc='p. 15; body p. 16, middle of the limits and greatest height'),rows="""vin_V|3|3.75//6|1|recommended supply
vin_abs_max_V|3|//7.0|1|VDD
vreg_V|3|/4.20/|1|10 mA, supply 1 V above; tolerance 1 % from -5 to 55 C
icharge_10k_A|3|/100/|.001|RPROG 10 k; tolerance 10 % from -5 to 55 C
icharge_2k_A|3|/500/|.001|RPROG 2 k; tolerance 10 % from -5 to 55 C
icharge_max_A|3|/500/|.001|RPROG 2 k, the lowest allowed value; tolerance 10 %
rds_on_mohm|3|/400/|1|VDD 3.75 V, 105 C
quiescent_uA|3|/1000/1500|1|charging, without the charge current
standby_uA|3|/50/100|1|charge enable low
battery_leakage_uA|3|/0.5/2|1|out of the battery, VDD 100 mV below it
en_high_V|4|2//|1|charge enable
en_low_V|4|//0.8|1|charge enable
rprog_kohm|4|2//20|1|allowed range
tsd_C|4|/150/|1|hysteresis 10 K
tj_max_C|4|-40//125|1|operating range
theta_ja_K_W|4|/230/|1|SOT-23-5, 4-layer JC51-7 board
prog_gain_V|10|/1000/|1|charge current times RPROG""")},
 current=('I_CHARGE = 1000 V/R_PROG','p. 12 equation 5-1','R_PROG 2 kohm: 500 mA, as in the table'),
 figure=(7,2,(25.016,505.49),2.0,'Fig. 2-14'),
 gaps=dict(uvlo_rising_V='the part has no undervoltage lockout (p. 10); it starts with the supply 150 mV above the battery',iprecharge_ratio='the part has no preconditioning (p. 10)',vprecharge_V='the part has no preconditioning (p. 10)',
           iterm_ratio='the charge does not end by itself (p. 10): the enable input ends it',recharge_drop_V='the charge does not end by itself (p. 10)',tj_reg_C='no single temperature: the current falls gradually, see icharge_vs_tj'),
 notes=['The charge does not end by itself: a controller has to take the enable input low.'])}


# --- linear regulators, by the rules of partgen_regulator.py
def regulators():
    fam,dual = partgen_regulator.fam,rowgen.dual
    partgen_regulator.F.clear()
    fam(file='C3743833',maker='Torex Semiconductor',family='XC6222',rev='ETR03044-009b',pins='VIN VSS CE NC VOUT',pkg=('SOT-25',3,None,'the sheet links the land pattern and does not print it'),
     summary='700 mA CMOS low-dropout regulator with enable, reverse blocking and output discharge, {out}, 1.7-6 V input, 100 uA quiescent current',
     rows='''vin_V|4|1.7//6.0|1|
vin_abs_max_V|3|-0.3//6.5|1|VIN
iout_max_A|4|700//|0.001|VIN 1 V above the output, 2.5 V below 1.5 V
line_regulation_mV_V|4|/0.01/0.1|10*V|30 mA, VIN to 6 V|%/V
quiescent_uA|4|/100/220|1|no load
psrr@1000|4|/65/|1|30 mA, VIN 1 V above the output, 0.5 Vpp
current_limit_A|4|720/950/|0.001|VIN 1 V above the output, 2.5 V below 1.5 V
current_short_A|4|/55/|0.001|output at ground
en_high_V|4|1.2//6.0|1|CE high
en_low_V|4|//0.3|1|CE low
reverse_leakage_uA|4|/0.01/1.5|1|from output to input, VIN 0 V
discharge_ohm|4|370/530/690|1|VIN 6 V, output 4 V, CE low
thermal_shutdown_C|4|/150/|1|temperature rising''',
     gaps=dict(theta_ja_K_W='the sheet gives power dissipation ratings per package and links the thermal data',cout_esr_mohm='the sheet states no limit; it asks for a ceramic capacitor (p. 1)'),
     parts=[dict(mpn=f'XC6222B{round(v*10):02}1MR-G',v=v,printed='XC6222',rows=f"""vout_V|{p}|{v*k-e:.4f}/{v:.2f}/{v*(2-k)+e:.4f}|1|10 mA, VIN 1 V above the output
load_regulation_mV_A|{p}|/{load}|1/.2999|0.1 to 300 mA|mV
dropout@0.3|{p}|/{drop}|1|output 2 % low
cout_min_uF|8|{c}//|1|ceramic""") for v,p,load,drop,c in ((1.2,6,'30/60','420/570','6.8'),(1.5,6,'30/60','280/410','6.8'),(1.8,6,'30/60','220/350','6.8'),(2.5,6,'35/70','160/260','2.2'),(2.8,6,'35/70','160/260','2.2'),
        (3.0,7,'43/85','120/200','2.2'),(3.3,7,'43/85','120/200','2.2'),(4.2,7,'50/100','120/200','2.2'),(5.0,7,'50/100','120/200','2.2')) for k,e in [(.99,0) if v>2 else (1,.02)]],
     notes=['Type B: CE active high without a pull-down, output discharge through the internal switch. The dropout columns of p. 7 are headed MIN and MAX, those of p. 6 TYP and MAX; both are read as typical and maximum (p. 1 names 120 mV at 3.0 V).'])
    fam(file='C670492',maker='Analog Devices',family='LT3094',rev='Rev. B',polarity='N',pins='IN IN EN/UV PG PGFB ILIM VIOC SET GND OUTS OUT OUT IN',
     summary='500 mA low-noise, high-PSRR negative low-dropout regulator set by one resistor, {out} to -19.5 V, input to -20 V, needs a 10 uF ceramic output capacitor',
     rows='''vin_V|4|2.3//20|1|magnitude, 500 mA, over the full operating temperature range
vin_abs_max_V|3|//22|1|magnitude, IN pin
vout_V|1|0//19.5|1|magnitude
set_current_uA|4|98/100/102|1|SET pin, over input, output, load and the full operating temperature range
offset_mV|4|//2|1|VOUT less VSET, either way, over the full operating temperature range
iout_max_A|4|//500|0.001|test range of the output voltage
line_regulation_mV_V|4|/0.1/6|0.001|of the offset; the SET current adds 0.5 typ, 5 max nA/V times the SET resistor|uV/V
load_regulation_mV_A|4|/0.03/0.5|1/.499|1 to 500 mA, of the offset|mV
dropout@0.05|4|/185/275|1|output 1 % low, typical at 25 C, max over temperature
dropout@0.1|4|/185/280|1|output 1 % low, typical at 25 C, max over temperature
dropout@0.5|4|/235/410|1|output 1 % low, typical at 25 C, max over temperature
ground@0.00001|4|/2.35/|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.001|4|/2.4/4|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.05|4|/3.1/5.5|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.1|4|/3.8/6.5|1000|VIN at the nominal output voltage, the worst case|mA
ground@0.5|4|/12/23|1000|VIN at the nominal output voltage, the worst case|mA
psrr@120|5|/108/|1|500 mA, VIN - VOUT 2 V, output beyond -1.5 V, 10 uF, CSET 4.7 uF
psrr@10000|5|/94/|1|500 mA, VIN - VOUT 2 V, output beyond -1.5 V, 10 uF, CSET 0.47 uF
psrr@100000|5|/75/|1|500 mA, VIN - VOUT 2 V, output beyond -1.5 V, 10 uF, CSET 0.47 uF
psrr@1000000|5|/74/|1|500 mA, VIN - VOUT 2 V, output beyond -1.5 V, 10 uF, CSET 0.47 uF
psrr@10000000|5|/28/|1|500 mA, VIN - VOUT 2 V, output beyond -1.5 V, 10 uF, CSET 0.47 uF
current_short_A|5|550/750/|0.001|VIN -2.3 V, output shorted; 85 mA typ at VIN -20 V
shutdown_uA|5|/3/8|1|VIN -6 V, EN/UV at ground, 25 C
en_high_V|5|1.20/1.26/1.35|1|magnitude, EN/UV trip point, rising; below ground 1.20 to 1.33 V; hysteresis 0.2 V
thermal_shutdown_C|6|/167/|1|temperature rising
cout_min_uF|18|10//|1|minimum output capacitor, ceramic, with less than 1.5 nH of series inductance
cout_esr_mohm|18|//30|1|below, for stability''',
     notes=['EN/UV works with either sign: on beyond 1.26 V above or below ground.','A resistor from ILIM to ground sets the current limit: 3.75 A*kohm / R (p. 5).'],
     parts=[dict(mpn=f'LT3094{g}{p}#PBF',pkg=k,body=b,equations=dict(output_setting=dict(expr='V_OUT = -I_SET*R_SET, I_SET 100 uA, R_SET from SET to ground',loc='p. 17',check='R_SET 33.2 kohm: 100 uA * 33.2 kohm = 3.32 V (computed); table 1 gives it for -3.3 V')),
                 rows=f'tj_max_C|3|{"-55" if g=="MP" else "-40"}//{"125" if g in "EI" else "150"}|1|operating junction temperature, {g} grade\ntheta_ja_K_W|3|/{ja}/|1|{p} package\ntheta_jc_K_W|3|/{jc}/|1|{p} package')
            for p,gs,ja,jc,b,k in (('DD','E I H MP','34','5.5',[3,3,.8],('DFN-12 3x3 (DD, 05-08-1725)',31,dual(12,2.8,.45,.7,.25,pad=(1.65,2.38)),'0.70 3.50 2.38 2.10 1.65 0.25 0.45')),
                                 ('MSE','E I H','33','8',[4.039,3,1.1],('MSOP-12 with pad (MSE, 05-08-1666)',32,dual(12,4.211,.65,.889,.42,pad=(1.651,2.845)),'2.845 1.651 0.889 5.10 0.42 0.65'))) for g in gs.split()])
    fam(file='C136154',maker='STMicroelectronics',family='STLQ015',rev='DocID17285 Rev 6',pins='IN GND EN NC OUT',pkg=('SOT-23-5 (SOT23-5L)',13,dual(5,2.3,.95,1.2,.6,left=3),''),body=[2.95,1.6,1.45],
     summary='150 mA low-dropout regulator with 1 uA quiescent current and enable, {out}, 1.5-5.5 V input',
     rows='''vin_V|7|1.55//5.5|1|150 mA, over temperature; from 1.5 V without load
vin_abs_max_V|6|-0.3//7|1|VIN
vout_V|7|±2%|1|1 mA, 25 C; 3 % over temperature
iout_max_A|1|150//|0.001|guaranteed output current
line_regulation_mV_V|7|/0.01/|10*V|1 mA, VIN to 5.5 V|%/V
load_regulation_mV_A|7|/0.002/|10*V*1000|1 to 150 mA|%/mA
ground@0|7|/1.0/1.7|1|25 C
ground@0.15|7|/1.4/2.4|1|over temperature
psrr@1000|7|/40/|1|version of 0.8 V, 10 mA
psrr@10000|7|/30/|1|version of 0.8 V, 1 mA
psrr@100000|7|/15/|1|version of 0.8 V, 1 mA
shutdown_uA|7|/1/200|0.001|over temperature|nA
current_short_A|7|250/350/|0.001|output at ground
en_high_V|7|0.7//|1|
en_low_V|7|//0.4|1|
tj_abs_max_C|6|//150|1|absolute maximum
theta_ja_K_W|6|/255/|1|board not named
theta_jc_K_W|6|/81/|1|junction to case, face not stated
thermal_shutdown_C|8|/170/|1|temperature rising
cout_min_uF|8|0.47//10|1|range of the output capacitance
cout_esr_mohm|8|0.056//6|1000|for stability|ohm''',gaps=dict(tj_max_C='the sheet gives the absolute maximum only: tj_abs_max_C'),
     parts=[dict(mpn=f'STLQ015M{round(v*10)}R',v=v,**(dict(rows='dropout@0.15|7|/112/300|1|output 100 mV low; typical at 25 C, maximum over temperature') if v>=1.5 else dict(gaps=dict(dropout_mV='the dropout of the table does not hold below 1.5 V (p. 8 note 1)'))))
            for v in (1.2,1.5,1.8,2.1,2.5,2.8,3.0,3.1,3.3)])


# --- charge-pump inverters ICL7660 and its second sources, class controller, by the rules of partgen_switcher.py
SO8 = dict(name='SOIC-8 (M8.15)',body_mm=[4.9,3.9,1.75],lands_mm=partgen_switcher.dual(8,1.27,5.2,2.2,.6),loc='p. 13 M8.15 typical recommended land pattern; pins from p. 1')
DIP = 'Through hole: the sheet gives no hole pattern.'


def pump(mpn,file,maker,rev,volts,rows,package,half,rout,first='NC',**k):
    """half: the page on which the sheet says that the switches run at half the oscillator frequency, None when it does not say."""
    partgen_switcher.part(mpn,file,maker,rev,f'{volts} V input unregulated charge-pump inverter, 20 mA, 10 kHz oscillator, {package["name"]}',f'{first} CAP+ GND CAP- VOUT LV OSC V+',package,rows,
        (f'Fixed internal oscillator, 10 kHz typical{", divided by two" if half else ""}; a capacitor at OSC lowers it',f'p. {rout[0]} oscillator frequency'+(f', p. {half}' if half else ''),'No setting pin.'),
        ('V_OUT = -(V+) + I_L*R_OUT, unregulated',f'p. {rout[0]} output source resistance',f'V+ 5 V, 20 mA in {rout[1]} ohm: {-5+.02*rout[1]:.1f} V (computed)'),'V+ 5 V, 25 C',set_by='fixed',nomodel='The data sheet names no SPICE model; none was looked up.',
        derived=dict(clock_kHz=dict(typ=5,cond='output switches, half of the oscillator frequency',src='ds',loc=f'p. {rout[0]} oscillator frequency; p. {half}, divided by two',method='computed')) if half else {},
        why=dict(on_time_min_ns='The sheet gives none: a pump without regulation runs at a constant duty.',reference_V='The output is not set by a divider.',current_limit_A='A charge pump without a stated current limit.',**k.pop('why',{})),**k)


def pumps():
    partgen_switcher.F.clear()
    REN = 'Renesas'
    for m in 'ICL7660SCBAZ ICL7660SIBAZ ICL7660SCPAZ ICL7660SIPAZ ICL7660ACBAZA ICL7660AIBAZA ICL7660ACPAZ'.split():
        dip = 'PAZ' in m
        pump(m,'leftovers/icl7660s',REN,'FN3179','1.5-12',f"""vin 3 3.0//12 LV open, 1.5 to 3.5 V with LV at ground
vabs 3 //13.0
iq 3 /80/160 no load, 25 C, 180 max over temperature
output_resistance_ohm 3 /60/100 20 mA, 25 C, 120 max over temperature
oscillator_kHz 3 5/10/ OSC open{', BOOST open or at ground, 35 kHz typical with BOOST at V+' if 'S' in m else ''}\nja 3 /{110 if dip else 160}/ board of low thermal conductivity\njt 3 /{59 if dip else 48}/""",
             dict(name='PDIP-8 (E8.3)',body_mm=[9.6,6.6,5.33],loc='p. 12 E8.3, middle of the limits and greatest height; pins from p. 1') if dip else SO8,10,(3,60),'BOOST' if 'S' in m else 'NC',family='ICL7660S, ICL7660A',**(dict(no_lands=DIP) if dip else {}),
             why=dict(tj_max_C=f'The sheet gives the ambient range only ({"0 to 70" if m[8]=="C" else "-40 to 85"} C).'))
    for m in 'ICL7660CBAZ ICL7660CBAZA ICL7660CPAZ'.split():
        dip = 'PAZ' in m
        pump(m,'leftovers/icl7660',REN,'FN3072','1.5-10',f"""vin 3 3.0//10.0 LV open, 1.5 to 3.5 V with LV at ground
vabs 3 //10.5
iq 3 /170/500 no load, 25 C
output_resistance_ohm 3 /55/100 20 mA, 25 C, 120 max from 0 to 70 C
oscillator_kHz 3 /10/ OSC open"""+f'\nja 3 /{110 if dip else 160}/ evaluation board',
             dict(name='PDIP-8 (E8.3)',loc='pins from p. 1') if dip else dict(name='SOIC-8 (M8.15)',loc='pins from p. 1'),9,(3,55),family='ICL7660, ICL7660A',no_lands=DIP if dip else 'This sheet names the drawing M8.15 and does not print it.',
             why=dict(tj_max_C='The sheet gives the ambient range only (0 to 70 C).'))
    for m in 'TL7660CDR TL7660IDR TL7660CDGKR TL7660IDGKR TL7660CP TL7660IP'.split():
        name,ja,pk = ('PDIP-8 (P)',85,None) if m.endswith('P') else ('VSSOP-8 (DGK0008A)',172,'DGK') if 'DGK' in m else ('SOIC-8 (D0008A)',97,'D8')
        pump(m,'ti/tl7660','Texas Instruments','SCAS794','1.5-10',f"""vin 3 3//10 LV open, 1.5 to 3.5 V with LV at ground
vabs 2 //10.5
iq 3 /45/110 no load, 25 C, {120 if m[6]=='C' else 135} max over temperature
output_resistance_ohm 3 /45/70 20 mA, 25 C, {85 if m[6]=='C' else 135} max over temperature
oscillator_kHz 3 /10/ OSC open\ntja 2 //150\nja 2 /{ja}/ JESD 51-7""",
             dict(name=name,body_mm=rowgen.PACKAGE[pk][2],lands_mm=rowgen.PACKAGE[pk][3],loc=f'p. {dict(D8=20,DGK=24)[pk]} {rowgen.PACKAGE[pk][0]} land pattern; pins from p. 1') if pk else dict(name=name,loc='pins from p. 1'),2,(3,45),family='TL7660',
             **({} if pk else dict(no_lands=DIP)),why=dict(tj_max_C=f'The sheet gives the ambient range (-40 to {85 if m[6]=="C" else 125} C) and the absolute maximum of 150 C.'))
    for m,name,body in (('ICL7660N','DIP-8',[9.25,6.4,3.55]),('ICL7660M/TR','SOP-8',[5,3.9,1.55]),('ICL7660MM/TR','MSOP-8',[3,3,.9]),('ICL7660DQ3/TR','DFN-8 3x3',[3,3,.95])):
        pump(m,'C356724','HGSEMI','VER:V1.4','1.5-8',"""vin 4 3//8 LV open, 1.5 to 3.5 V with LV at ground
vabs 4 //9
iq 4 /65/175 no load
output_resistance_ohm 4 /55/100 20 mA, oscillator at 5 kHz, V+ 5 V, LV open
oscillator_kHz 4 /10/ 1 pF at OSC, V+ 5 V, LV at ground""",
             dict(name=name,body_mm=body,loc='pins from p. 3, body from p. 8 and 9'+('; height of the body only, no seated height is printed' if name=='DIP-8' else '')),None,(4,55),family='ICL7660 (HGSEMI)',**(dict(no_lands=DIP) if name=='DIP-8' else {}),
             why=dict(tj_max_C='The sheet gives the ambient range only (-25 to 60 C).',theta_ja_K_W='Not in the data sheet.',clock_kHz='The sheet gives the oscillator frequency (10 kHz) and does not say whether the switches run at half of it.'),
             notes=['Page 1 names 9 V as the highest input, the table on p. 4 names 8 V and the ratings name 9 V: 8 V is taken.']+(['The drawing on p. 9 shows an exposed pad; neither it nor the pin table on p. 3 gives the pad a name or a net.'] if 'DFN' in name else []),
             **(dict(pads={'EP':'exposed pad'}) if 'DFN' in name else {}))


NOTJ = 'The sheet gives the absolute maximum only: tj_abs_max_C.'
for f in [f for F in SHEETS.values() for f in F.values()]:
    for q in f['parts'].values():
        if 'tj_abs_max_C|' in f['rows']+q.get('rows',''):
            q['gaps'] = dict(q.get('gaps',{}),tj_max_C=NOTJ)

if __name__=='__main__':
    if sys.argv[1:2]==['controller']:
        pumps()
        sys.exit(partgen_switcher.main(sys.argv[2:]))
    if sys.argv[1:2]==['regulator']:
        regulators()
        sys.exit(partgen_regulator.main(sys.argv[2:]))
    if sys.argv[1:2]==['charger']:
        sys.exit(partgen_charger.main(sys.argv[2:]))
    if len(sys.argv)<2 or sys.argv[1] not in SHEETS:
        sys.exit(__doc__)
    sys.exit(rowgen.main(sys.argv[1],SHEETS[sys.argv[1]],__doc__,sys.argv[2:]))
