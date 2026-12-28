# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of NTC thermistors: sensing (class ntc) and inrush limiting (class inrush_limiter).

    partgen_ntc.py CACHE MPN... | all [--show]          rowgen.py describes the entries

A line of a table is copied as it is printed; `order` names its columns, and the generator looks the line up again. Resistance against temperature is read
from the table on the pages named: column n of the numbers after the temperature.
"""
import argparse
import re
import sys
from pathlib import Path

import rowgen

NTC,ICL = {},{}
LINES,TABLES = {},[]                                          # file: [(page, line)];  (part, file, first page, last page, column, numbers in a group)
TOP = 'Top view, y down, origin at the pattern centre.'
STEP = 5
CENTRE = 'zero power, centre value'


def case(name,body,page,pads=None,numbers=None,note='',why='The sheet gives no land pattern.',size='largest body',land=None):
    """Pads: length along the part, width across it, gap, mm; land: their page if it is another one."""
    if not pads:
        return dict(name=name,**(dict(body_mm=body) if body else {}),loc=f'p. {page} dimensions, {size}',nolands=why)
    length,width,gap = map(float,pads.split())
    x = round((gap+length)/2,4)
    return dict(name=name,body_mm=body,lands_mm=[[1,-x,0,length,width],[2,x,0,length,width]],numbers=pads if numbers is None else numbers,note=TOP+note,
                loc=f'p. {land or page} recommended pads, length, width and gap {pads} mm; body p. {page}, {size}')


def spread(rows):
    """Lines name|page|values[|condition[|factor[|flags]]] to those of rowgen."""
    out = []
    for l in filter(None,rows.split('\n')):
        name,page,values,cond,factor,*flags = (l.split('|')+['','',''])[:5]+l.split('|')[5:]
        out.append('|'.join([name,page,values,factor or '1',cond or COND.get(name,''),*flags]))
    return '\n'.join(out)


COND = {'resistance_ohm':'25 C, zero power','resistance_tolerance_pct':'25 C','dissipation_mW_K':'in air','pd_W':'25 C','temperature_min_C':'operating','temperature_max_C':'operating',
        'b25_50_K':'25 to 50 C','b25_85_K':'25 to 85 C','time_constant_s':'','imax_A':'continuous, r.m.s., 25 C','r_hot_ohm':'at imax_A, 25 C'}


def sheet(F,file,maker,family,revision,summary,text,parts,**k):
    """A part: (what, rows, package, table or None, options, printed lines as (page, line))."""
    F[file] = dict(maker=maker,family=family,revision=revision,summary=summary+', {what}',rows=spread(text),parts={},**k)
    for mpn,(what,rows,pkg,rt,*more) in parts.items():
        options,*lines = more or [{}]
        q = F[file]['parts'][mpn] = dict(dict(pins='1 2',rows=spread(rows),pkg=pkg,what=what,printed=mpn),**options)
        LINES.setdefault(file,[]).extend(lines)
        if rt:
            TABLES.append((q,file,*rt))


S = 'NTC thermistor for sensing, chip'
B50,B85 = 'b25_50_K','b25_85_K'
# --- Murata. A line: resistance, tolerance, B25/50, tolerance, B25/80, B25/85, B25/100, current for 0.1 K, power, dissipation
def murata(page,line):
    name,r,tol,b,btol,_,b85,_,_,power,diss = line.replace('±','').replace('%','').split()
    return (f'{r}ohm, B {b} K',f'resistance_ohm|{page}|/{r[:-1]}/||1000\nresistance_tolerance_pct|{page}|±//{tol}\nb25_50_K|{page}|/{b}/\nb_tolerance_pct|{page}|±//{btol}|b25_50_K\n'
            f'b25_85_K|{page}|/{b85}/\npd_W|{page}|//{power}|25 C, warms it to 125 C|0.001\ndissipation_mW_K|{page}|/{diss}/',(page,line))


P = {'18':case('0603',[1.75,.95,.95],12,'0.65 0.7 0.7','0.6-0.7 0.6-0.8',' The sheet gives ranges, 0.6-0.7, 0.6-0.8 and 0.6-0.8 mm for reflow; these are their middles.',land=15),
     '15':case('0402',[1.05,.55,.55],10,'0.45 0.5 0.4','0.4-0.5 0.5 0.4',' The sheet gives 0.4-0.5 mm for the length; this is its middle.',land=15)}


def ncp(page,line,rt):
    what,rows,printed = murata(page,line)
    return what,rows,P[line[3:5]],rt,{},printed


sheet(NTC,'lcsc/C13564','Murata','Murata NCP, chip NTC thermistor','R44E-15',S,'temperature_min_C|11|-40//\ntemperature_max_C|11|//125',{
 'NCP18XH103F03RB':ncp(12,'NCP18XH103F03RB 10k ±1% 3380 ±1% 3428 3434 3455 0.31 100 1',(17,17,8,8,1)),
 'NCP15XH103F03RC':ncp(10,'NCP15XH103F03RC 10k ±1% 3380 ±1% 3428 3434 3455 0.31 100 1',(17,17,8,8,1)),
 'NCP15WB473F03RC':ncp(11,'NCP15WB473F03RC 47k ±1% 4050 ±1% 4101 4108 4131 0.14 100 1',(18,18,4,8,1)),
 'NCP15WF104F03RC':ncp(11,'NCP15WF104F03RC 100k ±1% 4250 ±1% 4303 4311 4334 0.10 100 1',(18,18,3,8,2))},gaps=dict(time_constant_s='The catalogue gives no time constant.'))
NCU = 'resistance_ohm|2|/10/||1000\nresistance_tolerance_pct|2|±//1\nb25_50_K|2|/{0}/\nb_tolerance_pct|2|±//1|b25_50_K\nb25_85_K|2|/{1}/\ndissipation_mW_K|2|/1/|25 C\ntemperature_max_C|2|//150'
GAP = dict(time_constant_s='The sheet gives no time constant.',pd_W='The sheet gives no power.',resistance_vs_temperature='The sheet has the curve as a picture only.')
sheet(NTC,'lcsc/C333993','Murata','Murata NCU15, chip NTC thermistor for cars','2018/12/04',S,NCU.format(3380,3434)+'\ntemperature_min_C|2|-40//',{
 'NCU15XH103F6SRC':('10 kohm, B 3380 K','',case('0402',None,2,why='The product page gives no drawing with numbers.',size='1.0 x 0.5 mm, no height'),None)},gaps=GAP)
sheet(NTC,'lcsc/C162670','Murata','Murata NCU18, chip NTC thermistor for cars','2026/2/24',S,NCU.format('3,380','3,434').replace('|2|','|3|')+'\ntemperature_min_C|3|-55//',{
 'NCU18XH103F6SRB':('10 kohm, B 3380 K','',case('0603',None,2,why='The product page gives no drawing with numbers.',size='1.6 x 0.8 mm'),None)},gaps=GAP)
# --- APV
apv = lambda page,line:(lambda n,r,b,b85,i,p,d,t:(f'{r} kohm, B {b} K',f'resistance_ohm|{page}|/{r}/||1000\nb25_50_K|{page}|/{b}/\nb25_85_K|{page}|/{b85}/\npd_W|{page}|//{p}|25 C|0.001\n'
    f'dissipation_mW_K|{page}|/{d}/|25 C\ntime_constant_s|{page}|//{t[1:]}'))(*line.split())
TOL = 'resistance_tolerance_pct|1|±//1|25 C, code F\nb_tolerance_pct|1|±//1|b25_50_K\ntemperature_min_C|1|-40//\ntemperature_max_C|1|//125'
A16 = case('0603',[1.75,.95,.95],2,'0.65 0.7 0.7','0.6-0.7 0.6-0.8',' The sheet gives ranges, 0.6-0.7, 0.6-0.8 and 0.6-0.8 mm; these are their middles.')
A10 = case('0402',[1.15,.65,.65],2,'0.45 0.5 0.4','0.4-0.5 0.5 0.4',' The sheet gives 0.4-0.5 mm for the length; this is its middle.')
x = 'ANTC1608-103□3380FB 10 3380 3435 0.31 100 1 <5','ANTC1608-103□3950FB 10 3950 3990 0.31 100 1 <5','ANTC1005-104□4250FB 100 4250 4310 0.10 100 1 <3'
sheet(NTC,'lcsc/C52155402','APV','APV ANTC, chip NTC thermistor','2026-06-21',S,TOL,{
 'ANTC1608-103F3380FB':(*apv(4,x[0]),A16,(10,10,4,6,1),{'printed':'ANTC1608-103'},(4,x[0])),
 'ANTC1608-103F3950FB':(*apv(5,x[1]),A16,(10,10,5,6,1),{'printed':'ANTC1608-103'},(5,x[1])),
 'ANTC1005-104F4250FB':(*apv(3,x[2]),A10,(12,12,1,6,1),{'printed':'ANTC1005-104'},(3,x[2]))})
# --- KUU, R+O: tables of 1 K with least, centre and highest resistance
sheet(NTC,'lcsc/C2892549','KUU','KUU KNTC0805, chip NTC thermistor','Test Procedures',S,"""resistance_ohm|1|/10/||1000
resistance_tolerance_pct|1|±//1
b25_50_K|1|/3950/
b_tolerance_pct|1|±//1|b25_50_K
b25_85_K|1|/3987/
dissipation_mW_K|1|/2.0/|25 C
time_constant_s|1|//5
pd_W|1|//100|25 C|0.001
temperature_min_C|1|-40//
temperature_max_C|1|//125""",{'KNTC0805/10KF3950':('10 kohm, B 3950 K','',case('0805',[2.2,1.45,1.05],1,'0.65 1.1 1.05','0.6-0.7 1.0-1.2 1.0-1.1',' The sheet gives ranges, 0.6-0.7, 1.0-1.2 and 1.0-1.1 mm; these are their middles.'),(9,12,2,5,1))},undated=True)
sheet(NTC,'lcsc/C49247666','R+O','R+O HNTC0603, chip NTC thermistor','Rev:1.0',S,"""resistance_ohm|2|/10/||1000
resistance_tolerance_pct|2|±//1
b25_50_K|2|/3950/
b_tolerance_pct|2|±//1|b25_50_K
dissipation_mW_K|2|/1.0/|25 C
time_constant_s|2|//5.0
pd_W|2|//100|25 C|0.001
temperature_min_C|2|-40//
temperature_max_C|2|//125""",{'HNTC0603-103F3950FB':('10 kohm, B 3950 K','',case('0603',[1.75,.95,.95],4),(5,8,2,5,1))},gaps=dict(b25_85_K='The sheet gives B between 25 and 50 C only.'))
# --- Vishay
V6 = case('0603',[1.75,.95,.95],2,'0.8 1.0 0.8','0.8 1.0 2.4')
V8 = case('0805',[2.2,1.4,.95],2,'1.0 1.3 1.0','1.0 1.3 3.0')
vis = lambda r,b,stem,tol='F',btol=1,pkg=V6:(f'{int(r.replace(" ",""))//1000} kohm, B25/85 {b} K',f'b25_85_K|1|/{b}/\nresistance_tolerance_pct|1|±//{dict(F=1,J=5)[tol]}|25 C, code {tol}\nb_tolerance_pct|1|±//{btol}|b25_85_K',
    pkg,None,{'printed':stem,'calc':{'resistance_ohm':(dict(typ=int(r.replace(' ',''))),COND['resistance_ohm'],'p. 1 ordering table, printed with a space')}},
    (1,f'{r} 1, 2, 3, 5 {b} {btol}'))
sheet(NTC,'lcsc/C554013','Vishay','Vishay NTCS0603E3, glass protected chip NTC thermistor','21-Sep-2021',S,"""dissipation_mW_K|1|/3.0/
time_constant_s|1|/8/
pd_W|1|//125|25 C|0.001
temperature_min_C|1|-40//|operating, zero power
temperature_max_C|1|//150|operating, zero power""",{'NTCS0603E3103FMT':vis('10 000','3610','NTCS0603E3103*MT'),'NTCS0603E3103FLT':vis('10 000','3435','NTCS0603E3103*LT'),
 'NTCS0603E3104FXT':vis('100 000','4100','NTCS0603E3104*XT')},gaps=(VG := dict(b25_50_K='The sheet gives B between 25 and 85 C only.',resistance_vs_temperature='The sheet refers to a calculator on the web site of the maker.')))
sheet(NTC,'lcsc/C3153983','Vishay','Vishay NTCS0805E3, glass protected chip NTC thermistor','21-Sep-2021',S,"""dissipation_mW_K|1|/3.5/
time_constant_s|1|/10/
pd_W|1|//210|25 C|0.001
temperature_min_C|1|-40//|operating, zero power
temperature_max_C|1|//150|operating, zero power""",{'NTCS0805E3103JMT':vis('10 000','3570','NTCS0805E3103*MT','J',3,V8),'NTCS0805E3103FHT':vis('10 000','3940','NTCS0805E3103*HT','F',1,V8)},gaps=VG)
# --- TDK
sheet(NTC,'lcsc/C406719','TDK','TDK NTCG16, chip NTC thermistor','NTCG163JF103FT1S',S,"""resistance_ohm|1|/10/||1000
resistance_tolerance_pct|1|±//1
b25_85_K|1|/3435/
b_tolerance_pct|1|±//1|b25_85_K
pd_W|1|//100|25 C, still air|0.001
temperature_min_C|1|-40//
temperature_max_C|1|//150""",{'NTCG163JF103FT1S':('10 kohm, B25/85 3435 K','',case('0603',[1.7,.9,.9],1),(1,1,2,4,1))},undated=True,
 gaps=dict(b25_50_K='The sheet gives B between 25 and 85 C only.',dissipation_mW_K='The sheet gives no dissipation constant.',time_constant_s='The sheet gives no time constant.'))
tdk = lambda page,line:(lambda n,r,tol,b,_,b85,__,btol,i:(f"{int(r.replace(',',''))//1000} kohm, B {b} K",f'resistance_ohm|{page}|/{r}/\nresistance_tolerance_pct|{page}|±//{tol[1:-1]}\n'
    f'b25_50_K|{page}|/{b}/\nb25_85_K|{page}|/{b85}/'))(*line.split())
x = 'NTCG103JF103FT1S 10,000 ±1% 3380 3422 3435 3453 ±1% 0.31','NTCG104EF104FT1SX 100,000 ±1% 4250 4293 4308 4327 ±1% 0.10'
T10 = case('0402',[1.05,.55,.55],7,'0.4 0.5 0.4','0.35 0.45 0.3 0.5',' The sheet gives ranges, 0.35 to 0.45, 0.4 to 0.6 and 0.3 to 0.5 mm; these are their middles.')
sheet(NTC,'lcsc/C5121989','TDK','TDK NTCG10, chip NTC thermistor for cars','June 2022',S,'pd_W|5|//125|25 C, 150 C type|0.001\ndissipation_mW_K|5|/1/|25 C\ntemperature_min_C|7|-40//\ntemperature_max_C|7|//150',{
 'NTCG103JF103FT1S':(*tdk(7,x[0]),T10,None,{'rows':spread(tdk(7,x[0])[1]+'\nb_tolerance_pct|7|±//1|b25_85_K')},(7,x[0])),
 'NTCG104EF104FT1SX':(*tdk(7,x[1]),T10,None,{'rows':spread(tdk(7,x[1])[1]+'\nb_tolerance_pct|7|±//1|b25_50_K')},(7,x[1]))},
 gaps=dict(time_constant_s='The catalogue gives no time constant.',resistance_vs_temperature='The catalogue refers to tables on the web site of the maker.'))
# --- Panasonic: the table holds ratios to the resistance at 25 C
pan = lambda page,r,b50,b85,which,tol,btol,watt,mw,col:(f'{r} kohm, '+(f'B25/85 {b85} K' if which==B85 else f'B {b50} K'),
    f'resistance_ohm|{page}|/{r}/||1000\nresistance_tolerance_pct|1|±//{tol}|25 C, by its code\nb25_50_K|{page}|/{b50}/|'+('25 to 50 C, for reference' if which==B85 else '')+
    f'\nb25_85_K|{page}|/{b85}/|'+('25 to 85 C, for reference' if which==B50 else '')+f'\nb_tolerance_pct|{page}|±//{btol}|{which}\npd_W|2|//{watt}|25 C|0.001\ndissipation_mW_K|2|/{mw}/|glass epoxy board, 1.6 mm',
    None,(5,5,col,11,1,float(r)))
def panasonic(size,*a,printed):
    what,rows,_,rt = pan(*a)
    return what,rows,case(*size),rt,{'printed':printed}


J0,J1 = ('0402',None,2,None,None,'','The sheet gives a range of sizes only.','size column, no height'),('0603',None,2,None,None,'','The sheet gives a range of sizes only.','size column, no height')
sheet(NTC,'panasonic/ertj','Panasonic','Panasonic ERTJ, multilayer chip NTC thermistor','5-Jun-26',S,'temperature_min_C|2|-40//\ntemperature_max_C|2|//125',{
 'ERTJ1VG103FA':panasonic(J1,2,'10','3380','3435',B85,1,1,100,3,3,printed='ERTJ1VG103'),
 'ERTJ0EG103FA':panasonic(J0,2,'10','3380','3435',B85,1,1,66,2,3,printed='ERTJ0EG103'),
 'ERTJ1VR103J':panasonic(J1,4,'10','4250','4300',B50,5,2,100,3,6,printed='ERTJ1VR103')},notes=['The maker no longer recommends this series for new designs.'],
 gaps=dict(time_constant_s='The sheet gives no time constant.'))

# --- inrush limiters
L = 'NTC thermistor for inrush current, leaded disc'
LEAD = 'Leaded part: the sheet gives pitch and diameter of the leads, no holes.'
CLIMATE = {'temperature_min_C':(dict(min=-55),'climatic category 55/170/21','p. 2 general technical data, the first number of the category')}


def mains(page,*pairs):
    return {'cload_vs_voltage':dict(x='V_V',y='cload_uF',points=[[v,float(c)] for v,c in pairs],cond='largest capacitance to charge at this r.m.s. mains voltage',method='table',
                                    loc=f'p. {page} table')}


ruilon = lambda line,temp:(lambda n,r,i,hot,d,tau,c,b:(f'{r} ohm, {i} A',f"resistance_ohm|PG|/{r}/\nimax_A|PG|//{i}\nr_hot_ohm|PG|/{hot}/\ndissipation_mW_K|PG|/{d[1:]}/\ntime_constant_s|PG|/{tau[1:]}/\n"
    f"cload_max_uF|PG|//{c.split('/')[0]}|at cload_at_V\nb25_50_K|PG|/{b}/\ntemperature_max_C|PG|//{temp}"))(*line.split())
def disc(page,line,temp,pitch,d,t):
    what,rows = ruilon(line,temp)
    c240,c120 = line.split()[6].split('/')
    return what,rows.replace('|PG|',f'|{page}|'),case(f'Radial, {pitch} mm pitch',None,6,why=LEAD,size=f'disc of {d} mm and thickness {t} mm at most, no height'),None,{'curves':mains(page,(120,c120),(240,c240))},(page,line)


sheet(ICL,'lcsc/C53820','RUILON','RUILON NTC, inrush current limiter','A8/2024-11-07',L,'resistance_tolerance_pct|5|±//20\ncload_at_V|2|/240/|AC\ntemperature_min_C|2|-40//',{
 'NTC5D-7':disc(2,'NTC5D-7 5 2 0.28 ≈9 ≈30 100/390 2700',150,'5.0',9,5),'NTC5D-9':disc(2,'NTC5D-9 5 3 0.21 ≈11 ≈35 220/820 2700',175,'7.5',11,5.5),
 'NTC10D-11':disc(2,'NTC10D-11 10 3 0.28 ≈14 ≈50 220/820 2800',175,'7.5',13,6),'NTC10D-20':disc(3,'NTC10D-20 10 6 0.162 ≈24 ≈113 820/3300 2950',200,'10.0',22.5,7)})
sheet(ICL,'lcsc/C261461','STE','STE MF, inrush current limiter, silicone coated','2018-04-29',L,'resistance_tolerance_pct|2|±//20|25 C, code M\ntemperature_min_C|4|-40//\ntemperature_max_C|4|//175',{
 'MF0908002M4BP0CST0':('8 ohm, 2 A','resistance_ohm|4|/8/\nimax_A|4|//2\nr_hot_ohm|4|/0.400/\ndissipation_mW_K|4|11//\ntime_constant_s|4|//32',
  case('Radial, 5.0 mm pitch',None,8,why=LEAD,size='disc of 11.0 mm and thickness 6.0 mm at most'),None,{'printed':'8D-9'})},
 gaps=dict(cload_max_uF='The sheet gives no capacitance.',cload_at_V='The sheet gives no capacitance.'),
 notes=['The part number is formed by the code on p. 2: 9 mm disc, 8 ohm, 2 A. The table names it 8D-9.'])
# TDK Electronics (EPCOS): current, capacitance at 230 and 110 V AC, hot resistance
def epcos(file,series,revision,power,diss,tau,heat,pitch,body,dim,page,rows,warm,volt=(230,110),general=2,size='largest body'):
    text = (f'resistance_tolerance_pct|{general}|±//20\npd_W|{general}|//{power}\ndissipation_mW_K|{general}|/{diss}/\ntime_constant_s|{general}|/{tau}/|cooling\n'
            f'temperature_max_C|{general}|//170|climatic category\ncload_at_V|{page}|/{volt[0]}/|AC')
    parts = {}
    for mpn,line in rows.items():
        r,i,c1,c2,*_,hot,code = line.split()
        parts[mpn] = (f'{r} ohm, {i} A',f'resistance_ohm|{page}|/{r}/\nimax_A|{page}|//{i}|continuous, r.m.s., {warm}\ncload_max_uF|{page}|//{c1}|at cload_at_V\nr_hot_ohm|{page}|/{hot}/',
                      case(f'Radial, {pitch} mm pitch',body,dim,why=LEAD,size=size),None,{'printed':code.rstrip('*'),'calc':CLIMATE,'curves':mains(page,(volt[1],c2),(volt[0],c1))},(page,line))
    sheet(ICL,file,'TDK Electronics',f'TDK Electronics {series}, inrush current limiter',revision,L,text,parts)


AIR = '0 to 65 C'
epcos('lcsc/C3760689','B57153 (S153)','2021-04-22','1.4','8','30','240','5.0',[8.5,5.,13.],3,3,{'B57153S0479M000':'4.7 3 100 400 0.154 B57153S0479M0**','B57153S0100M000':'10 2 100 400 0.340 B57153S0100M0**'},AIR)
epcos('lcsc/C125457','B57235 (S235)','2021-04-08','1.8','9','60','540','5.0',[9.5,6.,14.],3,3,{'B57235S0509M000':'5 4.2 200 800 0.110 B57235S0509M0**','B57235S0100M000':'10 3 200 800 0.206 B57235S0100M0**'},AIR)
epcos('lcsc/C125458','B57236 (S236)','2021-04-22','2.1','10','70','700','5.0',[11.5,5.,16.],3,4,{'B57236S0100M000':'10 3.5 300 1200 0.180 B57236S0100M0**','B57236S0250M000':'25 2.5 300 1200 0.357 B57236S0250M0**'},AIR)
epcos('lcsc/C125461','B57237 (S237)','November 2015','3.1','17','90','1530','7.5',[15.,7.,22.],2,3,{'B57237S0109M000':'1 9 700 2800 0.038 B57237S0109M0**','B57237S0100M000':'10 3.7 700 2800 0.223 B57237S0100M0**'},'0 to 25 C')
epcos('lcsc/C125467','B57364 (S364)','2021-04-22','5.1','24','100','2400','7.5',[21.,7.,28.],3,4,{'B57364S0109M000':'1 16 1000 4000 0.021 B57364S0109M0**','B57364S0100M000':'10 7.5 1000 4000 0.098 B57364S0100M0**'},AIR)
epcos('lcsc/C3761173','B57464 (S464)','2021-04-22','6.7','30','130','3900','7.5',[27.,7.,32.],3,4,{'B57464S0109M000':'1 20 2500 10000 0.018 B57464S0109M000','B57464S0509M000':'5 9.5 2500 10000 0.071 B57464S0509M000'},AIR)
# cload of the P27 series: at 280, 240 and 120 V AC; the record takes 240 V
sheet(ICL,'lcsc/C3760805','TDK Electronics','TDK Electronics B57127 (P27), inrush current limiter','2021-04-08',L,"""resistance_tolerance_pct|2|±//20
pd_W|2|//10.0
dissipation_mW_K|2|/50/
time_constant_s|2|/200/|cooling
temperature_max_C|2|//170|climatic category
cload_at_V|3|/240/|AC
cload_max_uF|3|//3500|at cload_at_V
energy_J|3|//200""",{m:(f'{r} ohm, {i} A',f'resistance_ohm|3|/{r}/\nimax_A|3|//{i}|continuous, r.m.s., 0 to 25 C\nr_hot_ohm|3|/{hot}/',case('Radial, 7.5 mm pitch',[31.,7.,39.],3,why=LEAD),None,{'printed':m,'calc':CLIMATE,
 'curves':mains(3,(120,16000),(240,3500),(280,1300))},
 (3,f'{r} {i} 1300 3500 16000 200 {hot} {m}')) for m,r,i,hot in (('B57127P0209M301','2','16','0.022'),('B57127P0100M301','10','9','0.058'))})
# Amphenol: X and Y of R = X I^Y, resistance at 25, 50, 75 and 100 % of the largest current
def amphenol(line,size):
    n,r,i,c120,c240,joule,x,y,span,r1,r2,r3,r4,d,tau,_ = line.split()
    points = [[round(float(i)*k/4,4),float(v)] for k,v in enumerate((r1,r2,r3,r4),1)]
    return (f'{r} ohm, {i} A',f'resistance_ohm|3|/{r}/\nimax_A|3|//{i}|still air at 25 C\nr_hot_ohm|3|/{r4}/\ncload_max_uF|3|//{c240}|at cload_at_V\nenergy_J|3|//{joule}\ndissipation_mW_K|3|/{d}/\ntime_constant_s|3|/{tau}/',
            case('Radial disc',None,3,why='The sheet gives only diameter and thickness of the disc.',size='disc of '+size),None,
            {'curves':{**mains(3,(120,c120),(240,c240)),'imax_vs_temperature':dict(x='T_C',y='imax_A',points=[[t,round(float(i)*(1.1425-.0057*t)**.5,3)] for t in range(25,176,10)],
             cond='still air at this temperature: imax_A times sqrt(1.1425 - 0.0057 T)',method='computed',loc='p. 2 equation for elevated ambient temperatures'),'resistance_vs_current':dict(x='I_A',y='resistance_ohm',points=points,cond='25 C, settled',method='computed',loc='p. 3 resistance at 25, 50, 75 and 100 % of the largest current')}},(3,line))


sheet(ICL,'lcsc/C3762063','Amphenol','Amphenol Thermometrics CL, inrush current limiter','10/2022',L,'resistance_tolerance_pct|3|±//25\ncload_at_V|3|/240/|AC\ntemperature_min_C|1|-50//\ntemperature_max_C|1|//175',{
 'CL-30':amphenol('CL-30 2.5 8 6000 1500 43.20 0.81 -1.25 2.5<1<8 0.34 0.14 0.09 0.06 25 100 128','19.56 x 5.59 mm'),
 'CL-60':amphenol('CL-60 10 5 5000 1250 36.00 1.45 -1.3 1.2<1<5 1.08 0.44 0.26 0.18 25 100 32','19.56 x 5.59 mm'),
 'CL-70':amphenol('CL-70 16 4 5000 1250 36.00 1.55 -1.26 1<1<4 1.55 0.65 0.39 0.27 25 100 20','19.56 x 5.59 mm'),
 'CL-110':amphenol('CL-110 10 3.2 600 150 4.32 0.83 -1.29 0.7<1<3.2 1.11 0.45 0.27 0.19 8 30 32','10.16 x 4.32 mm')})


def prepare(cache,names):
    """Fill the curves from the tables, and look the printed lines up again. Returns 1 when one is not there."""
    bad = 0
    page = lambda file,n:rowgen.text(cache/(file+'.pdf'),n)
    plain = lambda s:re.sub(r'\s+',' ',s)
    for file,lines in LINES.items():
        q = (NTC.get(file) or ICL[file])['parts']
        if names==['all'] or file in names or set(names)&set(q):
            for n,line in lines:
                if plain(line) not in plain(page(file,n)).replace('＜','<'):
                    print(f'{file} p. {n}: not printed: {line}')
                    bad = 1
    for q,file,first,last,column,group,block,*ratio in TABLES:
        if not (names==['all'] or any(NTC[file]['parts'].get(m) is q for m in names) or file in names):
            continue
        points,seen,before = {},0,None
        for n in range(first,last+1):
            for l in page(file,n).split('\n'):
                t = l.strip().replace('Y','-').replace(',','').split()
                width = group+(0 if ratio else 1) if group==4 else group+1
                if group==4:                                        # temperature, least, nominal and highest, three times in a line
                    width = 4
                rows = [t[i:i+width] for i in range(0,len(t),width)] if t and (group==4 or len(t)==width or group==5) else []
                for r in rows[:1] if group==5 else rows:
                    if len(r)<min(width,4) or not re.fullmatch(r'-?\d+(\.0)?',r[0]) or not all(re.fullmatch(r'-?[\d.]+%?',x) for x in r):
                        continue
                    deg = float(r[0])
                    if group not in (4,5):                          # a second block of the page starts again at the lowest temperature
                        seen += before is None or deg<before
                        before = deg
                        if seen!=block:
                            continue
                    if deg%STEP==0:
                        points[deg] = float(r[column])
        if len(points)<30:
            raise ValueError(f'{file} p. {first}: {len(points)} rows of the table')
        loc = f'p. {first}' if first==last else f'pp. {first}-{last}'
        if ratio:
            points = {t:round(r*ratio[0],6) for t,r in points.items()}
        q['curves'] = {'resistance_vs_temperature':dict(x='T_C',y='resistance_kohm',points=[[t,points[t]] for t in sorted(points)],cond=CENTRE,method='computed' if ratio else 'table',
                                                       loc=loc+(' ratio to the resistance at 25 C' if ratio else ' resistance-temperature table'))}
    return bad


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_known_args()[0]
    bad = prepare(a.cache,a.mpn)
    return max(bad,*(rowgen.main(kind,F,__doc__) for kind,F in (('ntc',NTC),('inrush_limiter',ICL))))


if __name__=='__main__':
    sys.exit(main())
