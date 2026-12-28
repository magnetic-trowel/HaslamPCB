# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The data sheets partgen_bulkcap.py reads: one entry of SERIES per series. Fields: see partgen_bulkcap.record."""
import math
import re

from partgen_bulkcap import code, sig

AL,POLY,HYB = 'aluminium electrolytic','aluminium polymer','aluminium hybrid'
SERIES = {}


def steps(*table):
    """Function of a rating from [(largest capacitance, value)]."""
    return lambda r:next(f for top,f in table if r['cap']<=top)


def freq(*f):
    return lambda *v:dict(zip(f,v))


LYTIC = freq(120,1000,10000,100000)
f40,f50,f60,f75,f85 = LYTIC(.4,.75,.9,1.),LYTIC(.5,.85,.94,1.),LYTIC(.6,.87,.95,1.),LYTIC(.75,.9,.95,1.),LYTIC(.85,.95,.98,1.)

# ---- Nippon Chemi-Con: catalogue sheets E1001 ----
NCC = 'https://www.chemi-con.co.jp/products/relatedfiles/capacitor/catalog/'
CODES = dict(id='codes',file='ncc/pns.pdf',url=NCC+'al-pns_all-e.pdf',revision='Chemi-Con part numbering system (product code guide)',expect='Long Lead LL')
# size code: D, L, seat A = B, tolerance of L
NCC_CAN = {'E61':(5,5.8,5.3,.3),'F55':(6.3,5.2,6.6,.3),'F61':(6.3,5.8,6.6,.3),'F80':(6.3,7.7,6.6,.3),'HA0':(8,10.,8.3,.5),'JA0':(10,10.,10.3,.5),'KE0':(12.5,13.5,13.,.5),'KG5':(12.5,16.,13.,.5),
           'LH0':(16,16.5,17.,.5),'LN0':(16,21.5,17.,.5),'MH0':(18,16.5,19.,.5),'MN0':(18,21.5,19.,.5),'F46':(6.3,4.5,6.6,None),'H70':(8,6.7,8.3,.3),'HC0':(8,12.,8.3,.5),'J80':(10,7.7,10.3,.3),
           'JC0':(10,12.2,10.3,.5),'JH0':(10,16.5,10.3,.5)}



def ncc(series,smd):
    def decode(r):
        pn = r['pn'].replace(' ','')
        volts,cap = pn[4:7],pn[10:13]
        V = float(volts.replace('R','.')) if 'R' in volts else float(volts[:2])*10**int(volts[2])
        if code(cap)!=r['cap']:
            raise ValueError(f"{pn}: {r['cap']} uF printed")
        r |= dict(V=V,shown=pn)
        if smd:
            D,L,_,_ = NCC_CAN[r['size']]
            assert pn[14:17]==r['size']
            r |= dict(D=float(D),L=float(L),pn=pn.replace('□','A'))
            if '□' in pn:
                r['variants'] = [pn.replace('□','G')+' (vibration resistant terminals)']
        else:
            r['pn'] = pn.replace('□□','LL')
        return r
    a = 'A' if smd=='polymer' or series[0]=='P' else 'E'
    pn = rf'{a}{series} ?[\dR]{{3}} ?'+(r'(?:□|A) ?RA ?' if smd else 'E ?□□ ?')+r'[\dR]{3} ?M\w{3}[A-Z]'
    return decode,pn


def ncc_can(r):
    _,_,seat,t = NCC_CAN[r['size']]
    return (seat,.2,.1) if t is None else (seat,t,t)


def add_ncc(series,smd,row,sizes='',expect=(),**k):
    decode,pn = ncc(series,smd)
    name = f"ncc/{series}{'RA' if smd else 'LL'}-e.pdf"
    e = [f"{c} {NCC_CAN[c][0]:g} {NCC_CAN[c][1]:.1f} {NCC_CAN[c][2]:.1f} {NCC_CAN[c][2]:.1f}" for c in sizes.split()]
    base = dict(maker='Nippon Chemi-Con',name=series,file=name,url=NCC+name[4:-3]+'PDF',revision=r'CAT\. No\. E1001\w+( Ver\.\d)? \d{4}',spec='p. 1 "Specifications"',row=row+f' (?P<pn>{pn})',part=pn,decode=decode,last=4,
                factors_loc=k.pop('fpage','p. 2')+' "Rated ripple current multipliers"',expect=[*expect,*e],at=105)
    if smd:
        base |= dict(mount='smd',can=ncc_can,mark=', side of the black mark on the can')
    else:
        base |= dict(mount='radial',anode='; the longer lead is the anode',more=[CODES],wider=lambda r:.5,notes=['The table prints the part number without the lead code; LL (long straight leads, bulk) is taken from the maker\'s part numbering system.'])
    SERIES[series] = base|k


by_V = lambda volts,*sets:lambda r:dict(zip(volts,sets[0] if len(sets)==1 or r['D']<=10 else sets[1]))[r['V']]
V9 = (6.3,10.,16.,25.,35.,50.,63.,80.,100.)
LEAK = dict(leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C')
OVER = dict(tan_top=1000,tan_rule='When nominal capacitance exceeds 1000 uF, add 0.02 to the value above for each 1000 uF increase')
OVER_X = 'When nominal capacitance exceeds 1000µF, add 0.02 to the value above for each 1000µF increase.'
LEAK_X = 'I=0.01CV or 3µA, whichever is greater'
Q = r'(?<![\d.])(?P<cap>[\d.]+) (?P<size>[A-Z]\w\w) '
NCC_F = ['0.40 0.75 0.90 1.00','0.50 0.85 0.94 1.00','0.60 0.87 0.95 1.00','0.75 0.90 0.95 1.00','0.85 0.95 0.98 1.00']
SMD_LIFE = 'rated voltage at 105 °C'
add_ncc('MZA',True,Q+r'(?P<z>[\d.]+) (?:–|(?P<z_cold>[\d.]+)) (?P<ripple>\d+)','E61 F61 F80 HA0 JA0 KE0 KG5 LH0 LN0 MH0 MN0',tech=AL,kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),
        cold=('impedance_100kHz_m40C_mohm','100 kHz, -40 °C'),tan=by_V(V9,(.26,.19,.16,.14,.12,.1,.08,.08,None),(None,None,None,.16,.14,.12,.12,.1,.1)),**OVER,**LEAK,life=lambda r:2000 if r['D']<=10 else 5000,life_cond=SMD_LIFE,
        factors=lambda r:steps((4.7,LYTIC(.35,.7,.9,1.)),(100,f40),(470,f50),(1500,f60))(r) if r['D']<=10 else steps((200,f40),(620,f50),(1800,f60),(3000,f75),(3900,f85))(r),ratio=lambda r:{25:2,40:3,55:4 if r['V']<=16 else 3},
        expect=[OVER_X,LEAK_X,'E61 to JA0 0.26 0.19 0.16 0.14 0.12 0.10 0.08 0.08 -','KE0 to MN0 - - - 0.16 0.14 0.12 0.12 0.10 0.10','E61 to JA0 : 2000 hours','KE0 to MN0 : 5000 hours','Z(-25℃)/Z(+20℃) 2 2 2 2 2 2 2 2 2','Z(-40℃)/Z(+20℃) 3 3 3 3 3 3 3 3 3',
                'Z(-55℃)/Z(+20℃) 4 4 4 3 3 3 3 3 3','3.3, 4.7 0.35 0.70 0.90 1.00','10 to 100 0.40 0.75 0.90 1.00','220 to 470 0.50 0.85 0.94 1.00','680 to 1500 0.60','110 to 200 0.40','220 to 620 0.50','680 to 1800 0.60','2400 to 3000 0.75','3900 0.85'])
add_ncc('MVY',True,Q+r'(?P<z>[\d.]+) (?P<ripple>\d+)','F55 F61 F80 HA0 JA0 KE0 KG5 LH0 LN0 MH0 MN0',tech=AL,kind='aluminium electrolytic can, surface mount, low impedance',temp=lambda r:(-55 if r['V']<=63 else -40,105),
        tan=lambda r:dict(zip(V9,(.24,.2,.16,.14,.12,.12) if r['L']<8 else (.28,.24,.2,.16,.14,.12) if r['D']<=10 else (.26,.22,.18,.16,.14,.12,.14,.1,.1)))[r['V']],**OVER,**LEAK,life=lambda r:1000 if r['L']<8 else 2000 if r['D']<=10 else 5000,life_cond=SMD_LIFE,
        factors=steps((100,f40),(470,f50),(1500,f60),(3300,f75),(8200,f85)),ratio=lambda r:{40:dict(zip(V9,(3,2,2,2,2,2) if r['D']<=10 else (10,8,6,4,3,3,3,3,3)))[r['V']]},
        expect=['When nominal capacitance exceeds','for each 1000µF increase.',LEAK_X,'F55 to F80 0.24 0.20 0.16 0.14 0.12 0.12 - - -','HA0 & JA0 0.28 0.24 0.20 0.16 0.14 0.12 - - -','KE0 to MN0 0.26 0.22 0.18 0.16 0.14 0.12 0.14 0.10 0.10','F55 to F80 : 1000 hours','HA0 & JA0 : 2000 hours','KE0 to MN0 : 5000 hours',
                'F55 to JA0 3 2 2 2 2 2 - - -','KE0 to MN0 10 8 6 4 3 3 3 3 3','-55 to +105℃ (6.3 to 63Vdc) -40 to +105℃ (80 & 100Vdc)','10 to 100 0.40 0.75 0.90 1.00 47 to 100 0.40 0.75 0.90 1.00','F55 to JA0 220 to 470 0.50 0.85 0.94 1.00 220 to 470 0.50','680 to 1500 0.60 0.87 0.95 1.00 KE0 to MN0 1000 0.60','2200 to 3300 0.75','4700 to 8200 0.85'])
add_ncc('MVE',True,Q+r'(?P<tan>0\.\d+) (?P<ripple>\d+)','F55 F80 HA0 JA0 KE0 KG5 LH0 LN0 MH0 MN0',tech=AL,kind='aluminium electrolytic can, surface mount, general purpose',temp=(-40,105),ripple_Hz=120,
        no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',leak=lambda r:(.01,3.) if r['D']<=10 else (.03,4.),
        leak_rule=lambda r:'I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C' if r['D']<=10 else 'I = 0.03 CV or 4 uA, whichever is greater, after 1 minute, 20 °C',life=lambda r:1000 if r['L']<8 else 2000,life_cond=SMD_LIFE,
        factors=lambda r:(steps((10,LYTIC(1.,1.3,1.4,1.5)),(1500,LYTIC(1.,1.05,1.08,1.08))) if r['D']<=10 else steps((68,LYTIC(1.,1.5,1.75,1.8)),(1000,LYTIC(1.,1.3,1.4,1.5)),(6800,LYTIC(1.,1.05,1.08,1.08))))(r),fpage='p. 1',
        ratio=lambda r:{t:dict(zip((6.3,10.,16.,25.,35.,50.,63.,100.),v))[r['V']] for t,v in (((25,(4,3,2,2,2,2,2,3)),(40,(12,8,6,4,3,3,3,4))) if r['D']<=10 else ((25,(5,4,3,2,2,2,2,2)),(40,(10,8,6,4,3,3,3,3))))},
        expect=['F55 to JA0 I=0.01CV or 3µA, whichever is greater (2 minutes)','KE0 to MN0 I=0.03CV or 4µA, whichever is greater (1 minute)','Size code F55 to F80 HA0 to MN0 Time 1000 hours 2000 hours','4.7 to 10 1.00 1.30 1.40 1.50','22 to 1500 1.00 1.05 1.08 1.08','47, 68 1.00 1.50 1.75 1.80','100 to 1000 1.00 1.30 1.40 1.50',
                '2200 to 6800 1.00 1.05 1.08 1.08','Z(-25℃)/Z(+20℃) 4 3 2 2 2 2 2 3','Z(-40℃)/Z(+20℃) 12 8 6 4 3 3 3 4','Z(-25℃)/Z(+20℃) 5 4 3 2 2 2 2 2','Z(-40℃)/Z(+20℃) 10 8 6 4 3 3 3 3','-40 to +105℃'])
V6 = V9[:6]
add_ncc('MZJ',True,Q+r'(?P<esr>[\d.]+) (?P<ripple>\d+)','F61 F80 HA0 JA0 KE0 KG5 LH0 LN0',tech=AL,kind='aluminium electrolytic can, surface mount, low ESR',temp=(-55,105),esr_unit=1e3,
        tan=by_V(V6,(.26,.19,.16,.14,.12,.12)),**OVER,**LEAK,life=lambda r:2000 if r['D']<=10 else 5000,life_cond=SMD_LIFE,surge=lambda r:dict(zip(V6,(7.2,12,18,29,40,58)))[r['V']],surge_cond='surge voltage test, 15 to 35 °C',
        factors=lambda r:(steps((150,f40),(560,f50),(1800,f60)) if r['D']<=10 else steps((470,f50),(1800,f60),(3300,f75),(10000,f85)))(r),ratio=lambda r:{25:2,40:3,55:4 if r['V']<=16 else 3},
        expect=[OVER_X,LEAK_X,'tanδ(Max.) 0.26 0.19 0.16 0.14 0.12 0.12','E61 to JA0：2000 hours KE0 to LN0：5000 hours','Surge voltage (Vdc) 7.2 12 18 29 40 58','E61 5 5.8 5.3 5.3 5.9','Z(-25℃)/Z(+20℃) 2 2 2 2 2 2','Z(-40℃)/Z(+20℃) 3 3 3 3 3 3','Z(-55℃)/Z(+20℃) 4 4 4 3 3 3',
                '22 to 150 0.40 0.75 0.90 1.00','220 to 560 0.50 0.85 0.94 1.00','390 to 470 0.50 0.85 0.94 1.00','680 to 1800 0.60 0.87 0.95 1.00','2200 to 3300 0.75 0.90 0.95 1.00','3900 to 10000 0.85 0.95 0.98 1.00'])
SURGE8 = {2.5:2.9,4.:4.6,6.3:7.2,10.:12.,16.:18.,20.:23.,23.:23.,25.:29.,35.:40.}
NCC_P = dict(temp=(-55,105),tan_by_V=False,esr_cond='100 kHz to 300 kHz, 20 °C',ratio={25:1.15,55:1.25},ratio_at='100 kHz',surge=lambda r:SURGE8[r['V']],surge_cond='surge voltage test at 105 °C',life_cond=SMD_LIFE)
POLY_F = freq(120,1000,10000,50000,100000)
for name,top,fpage,x in (('PXA',.12,'p. 2',['2.5 to 25Vdc','Surge voltage (Vdc) 2.9 4.6 7.2 12 18 23 23 29','HC0 8 12.0 8.3 8.3','E61 5 5.8 5.3 5.3']),('PXG',.12,'p. 2',['16 to 25Vdc','Surge voltage (Vdc) 18 23 29','F80 6.3 7.7 6.6 6.6','E61 5 5.8 5.3 5.3','JH0 10 16.5 10.3 10.3'])):
    add_ncc(name,'polymer',Q+(r'(?P<lc>[\d.]+) (?P<esr>[\d.]+) (?P<ripple>\d+)'),'F61 H70 J80 JC0' if name=='PXA' else 'F46 F61 H70 J80 JC0',tech=POLY,kind='conductive polymer aluminium solid can, surface mount',tan=top,**NCC_P,fpage=fpage,
            leak_rule='after 2 minutes, 20 °C (before a doubt: after 120 minutes at the rated voltage and 105 °C)',life=lambda r:3000 if r['size']=='F46' else 15000,factors=POLY_F(.05,.3,.55,.7,1.),
            expect=['-55 to +105℃',f'{top} max.','Z(-25℃)/Z(+20℃)≦1.15','Z(-55℃)/Z(+20℃)≦1.25','15000 hours','(F46 : 3000 hours) at 105℃','SMD type 0.05 0.30 0.55 0.70 1.00',*x])
# radial leads
R = r'(?<![\d.])(?P<cap>[\d.]+) (?P<D>[\d.]+)×(?P<L>[\d.]+) '
RAD = dict(tech=AL,pitch=lambda r:dict(((5,2.),(6.3,2.5),(8,3.5),(10,5.),(12.5,5.),(16,7.5),(18,7.5)))[r['D']],longer=lambda r:1.5)
RAD_Z = dict(cold=('impedance_100kHz_m10C_mohm','100 kHz, -10 °C'),life_cond='DC voltage with the rated ripple current at 105 °C, their peak not above the rated voltage')
for name,volts,tan,life,ratio,low,facts,fpage,x in (
        ('KZE',V9,(.22,.19,.16,.14,.12,.1,.09,.09,.08),lambda r:4000 if r['D']==10 else 5000,{25:2,40:3},-40,((180,f40),(560,f50),(1800,f60),(3900,f75),(99999,f85)),'p. 1',
         ['φ10 : 4000hours φ12.5 toφ18 : 5000hours','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.09 0.08','2max.','3max.','F 5.0 7.5','47 to 180 0.40','220 to 560 0.50','680 to 1800 0.60','2200 to 3900 0.75','4700 to 0.85']),
        ('KZH',V9[:5],(.22,.19,.16,.14,.12),6000,{25:2,40:3},-40,((560,f50),(1800,f60),(3900,f75),(8200,f85)),'p. 2',
         ['for 6000 hours at 105℃','0.22 0.19 0.16 0.14 0.12','2max.','3max.','F 5.0 5.0 7.5','330 to 560 0.50','680 to 1800 0.60','2200 to 3900 0.75','4700 to 8200 0.85']),
        ('KYB',V9,(.22,.19,.16,.14,.12,.1,.09,.09,.08),lambda r:8000 if r['V']<=10 else 10000,lambda r:{25:dict(zip(V9,(4,3,2,2,2,2,2,2,2)))[r['V']],40:dict(zip(V9,(8,6,4,3,3,3,3,3,3)))[r['V']]},-40,((180,f40),(560,f50),(1800,f60),(3900,f75),(99999,f85)),'p. 3',
         ['6.3 to 10Vdc 16 to 100Vdc','8000hours 10000hours','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.09 0.08','Z(-25℃)/Z(+20℃) 4 3 2 2 2 2 2 2 2','Z(-40℃)/Z(+20℃) 8 6 4 3 3 3 3 3 3','F 5.0 5.0 7.5 7.5','56 to 180 0.40','220 to 560 0.50','680 to 1800 0.60','2200 to 3900 0.75','4700 to 0.85']),
        ('LXZ',V9[:7],(.22,.19,.16,.14,.12,.1,.08),lambda r:{10:5000,12.5:7000}.get(r['D'],8000),None,-55,((180,f40),(560,f50),(1800,f60),(3900,f75),(18000,f85)),'p. 3',
         ['φ10 : 5000hoursφ12.5 : 7000hours φ16 & 18 : 8000hours','0.22 0.19 0.16 0.14 0.12 0.10 0.08','F 5.0 5.0 7.5 7.5','100 to 180 0.40','220 to 560 0.50','680 to 1800 0.60','2200 to 3900 0.75','4700 to 18000 0.85'])):
    add_ncc(name,False,R+r'(?P<z>[\d.]+) (?P<z_cold>[\d.]+) (?P<ripple>\d+)',**RAD,**RAD_Z,**LEAK,**OVER,kind='aluminium electrolytic, radial leads, low impedance',tan=by_V(volts,tan),life=life,temp=(low,105),ratio=ratio,factors=steps(*facts),fpage=fpage,
            pages=(2,3) if name in ('KYB','LXZ') else (2,),expect=[f'{low} to +105℃',LEAK_X,OVER_X,"φD+0.5max.","L+1.5max.",*x,*NCC_F[4-len(facts)+1:]])
KMG_F = freq(50,120,300,1000,10000,100000)
add_ncc('KMG',False,R+r'(?P<tan>0\.\d+) (?P<ripple>\d+)',**RAD,kind='aluminium electrolytic, radial leads, general purpose',ripple_Hz=120,temp=(-55,105),leak=(.03,4.),leak_rule='I = 0.03 CV or 4 uA, whichever is greater, after 1 minute, 20 °C',
        no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',life=lambda r:1000 if r['D']<12.5 else 2000,life_cond=RAD_Z['life_cond'],pages=(2,),fpage='p. 3',
        factors=steps((4.7,KMG_F(.65,1.,1.35,1.75,2.3,2.5)),(47,KMG_F(.75,1.,1.25,1.5,1.75,1.8)),(1000,KMG_F(.8,1.,1.15,1.3,1.4,1.5)),(1e5,KMG_F(.85,1.,1.03,1.05,1.08,1.08))),
        ratio=lambda r:{25:dict(zip((6.3,10.,16.,25.,35.,50.,63.,100.),(5,4,3,2,2,2,2,2)))[r['V']],40:dict(zip((6.3,10.,16.,25.,35.,50.,63.,100.),(12,10,8,5,4,3,3,3)))[r['V']]},
        expect=['-55 to +105℃(6.3 to 100Vdc)','I=0.03CV or 4µA, whichever is greater.','for 1000 hours (2000 hours to meet','160Vdc and larger, 2) :φ12.5 and larger) at 105℃','Z(-25℃)/Z(+20℃) 5 4 3 2 2 2 2 2 3 6 6','Z(-40℃)/Z(+20℃) 12 10 8 5 4 3 3 3 4 6 -','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5','φD+0.5max','L+1.5max',
                '1.0 to 4.7 0.65 1.00 1.35 1.75 2.30 2.50','10 to 47 0.75 1.00 1.25 1.50 1.75 1.80','100 to 1000 0.80 1.00 1.15 1.30 1.40 1.50','2200 to 0.85 1.00 1.03 1.05 1.08 1.08'])
for name,top,life,longer,x in (('PSC',.1,15000,lambda r:1. if r['L']==8 else 1.5,['for 15000 hours','F 3.5 3.5 5.0 5.0','L+1.0max. L+1.5max.','Surge voltage (Vdc) 2.9 4.6 7.2 12 18']),
                               ('PSG',.12,lambda r:20000 if r['V']==16 else 15000,lambda r:1.2 if r['shown'] in ('APSG160E□□271MF08J','APSG160E□□331MF08J') else 1. if r['L']<=8 else 1.5,['for 20000 hours (20 to 35V : 15000 hours) at 105℃','F 2.5 3.5 5.0','Surge voltage (Vdc) 18 23 29 40','L+1.0max. (Note1) L+1.5max.','L+1.2 max. for 16V270μF'])):
    add_ncc(name,False,R+r'(?P<esr>[\d.]+) (?P<ripple>\d+)',**(RAD|dict(tech=POLY,longer=longer)),kind='conductive polymer aluminium solid, radial leads',tan=top,**NCC_P,life=life,leak=(.2,500.),pages=(2,),
            leak_rule='I = 0.2 CV or 500 uA, whichever is greater, after 2 minutes, 20 °C',factors=POLY_F(.1,.35,.6,.8,1.),expect=['-55 to +105℃',f'{top:.2f} max.','I=0.2CV or 500µA, whichever is greater','Z(-25℃)/Z(+20℃)≦1.15','Z(-55℃)/Z(+20℃)≦1.25','φD+0.5max.','Radial lead type 0.10 0.35 0.60 0.80 1.00',*x])
for k in ('MZA','MVY','MVE','MZJ','PXA','PXG'):
    SERIES[k]['pages'] = (2,)

# ---- Lelon: catalogue sheets, copies hosted by LCSC ----
LCSC = 'https://datasheet.lcsc.com/datasheet/pdf/'
VC = {4.:'0G',6.3:'0J',10.:'1A',16.:'1C',25.:'1E',35.:'1V',50.:'1H',63.:'1J',80.:'1K',100.:'2A'}
VAR = '6.3 10 16 25 35 50 63 80 100'


def cap_code(c):
    """4.7 -> '4R7', 100 -> '101'."""
    if c<10:
        return f'{c:.1f}'.replace('.','R')
    n = len(f'{c:.0f}')-2
    return f'{c/10**n:.0f}{n}'


def lelon(series,mid,sizes,suffix=''):
    def decode(r):
        size = sizes.get((r['D'],r['L'])) if isinstance(sizes,dict) else sizes(r['D'],r['L'])
        return dict(r,pn=f"{series}{cap_code(r['cap'])}M{VC[r['V']]}{mid}-{size}") if size else dict(r,pn=f"{series} {r['V']:g} V {r['cap']:g} uF {r['D']:g}x{r['L']:g}",nameless=True)
    return decode


LEL_SMD = {(4.,5.7):'0406',(5.,5.7):'0506',(6.3,5.7):'0606',(4.,5.8):'0406',(5.,5.8):'0506',(6.3,5.8):'0606',(6.3,7.7):'0607',(8.,10.):'0810',(10.,10.):'1010'}
LEL_CAN = {(8.,6.5):8.3,(4.,5.7):4.3,(5.,5.7):5.3,(6.3,5.7):6.6,(4.,5.8):4.3,(5.,5.8):5.3,(6.3,5.8):6.6,(6.3,7.7):6.6,(8.,10.):8.3,(10.,10.):10.3}
lel_can = lambda r:(LEL_CAN[r['D'],r['L']],*((.5,.5) if r['D']>=8 else (.3,.3)))
lel_radial = lambda D,L:f'{int(D):02d}{int(L):02d}' if D!=12.5 and (D,L)!=(10.,12.5) else None
named = lambda r:'nameless' not in r
LEL = dict(maker='Lelon',keep=named,spec='p. 1 "Specifications"',dims='p. 1 "Diagram of Dimensions"',factors_loc='p. 1 "Ripple Current and Frequency Multipliers"',revision=r'\(Cat\. ?2025E3\)',at=105,
           notes=['The part number is put together from the numbering of the series (capacitance code, M, voltage code, package, size code of whole millimetres); the table lists no part numbers.'])
LEL_S = LEL|dict(mount='smd',can=lel_can,mark=', side of the black mark on the can',tech=AL)
LEL_LEAK = dict(leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C')
LEL_OVER = dict(tan_top=1000,tan_rule='When the capacitance exceeds 1000 uF, 0.02 shall be added every 1000 uF increase')
LEL_X = ['When the capacitance exceeds 1000µF, 0.02 shall be added every 1000µF increase.','I = 0.01CV or 3 (µA) whichever is greater (after 2 minutes)']
at_V = lambda volts,vals:lambda r:dict(zip(volts,vals))[r['V']]
SMD_VOLTS = (6.3,10.,16.,25.,35.,50.)
SERIES['VZH'] = LEL_S|LEL_LEAK|LEL_OVER|dict(name='VZH',file='l/lel-VZH.pdf',url=LCSC+'9c518b974023d2e931e6999e9308d994.pdf',kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),decode=lelon('VZH','TR',LEL_SMD),cell=('z','ripple'),
    matrix=[dict(page=2,heads=SMD_VOLTS,shape='{:g}V',left=88,cap_right=67,end=585),dict(page=3,heads=V9[6:],shape='{:g}V',left=90,cap_right=68,end=316)],
    tan=at_V(V9,(.3,.26,.22,.16,.13,.1,.08,.08,.07)),life=lambda r:5000 if r['D']>=8 else 2000,life_cond=SMD_LIFE,factors=lambda r:freq(50,120,1000,10000)(.6,.7,.85,1.),
    ratio=lambda r:{25:at_V(V9,(4,3,2,2,2,2,2,2,2))(r),55:at_V(V9,(8,5,4,3,3,3,3,3,3))(r)},
    expect=[*LEL_X,'Tanδ (max.) 0.30 0.26 0.22 0.16 0.13 0.10 0.08 0.08 0.07','2000 Hrs for φD ≦ 6.3mm & 8×6.5L & 10φ×7.7L','5000 Hrs for φD ≧ 8mm','Multiplier 0.60 0.70 0.85 1.0','-55℃ ~ +105℃','(-25℃) / Z(+20℃) 4 3 2 2 2 2 2 2 2','Z(-55℃) / Z(+20℃) 8 5 4 3 3 3 3 3 3',
            '4 5.7 ± 0.3 4.3 4.3','5 5.7 ± 0.3 5.3 5.3','6.3 5.7 ± 0.3 6.6 6.6','6.3 7.7 ± 0.3 6.6 6.6','8 10 ± 0.5 8.3 8.3','10 10 ± 0.5 10.3 10.3','at 100k Hz, 20℃','Ripple Current: mA/rms at 100k Hz, 105℃'],limit='; the column does not say max., read as the limit')
V8 = (6.3,10.,16.,25.,35.,50.,63.,100.)
SERIES['VEJ'] = LEL_S|dict(name='VEJ',file='l/lel-VEJ.pdf',url=LCSC+'5b4e26d071080c3c77f4a525e7e5d72e.pdf',kind='aluminium electrolytic can, surface mount, general purpose',temp=(-55,105),decode=lelon('VEJ','TR',LEL_SMD),cell=('ripple',),
    matrix=[dict(page=2,heads=V8,shape='{:g}V',left=93,cap_right=72,end=515)],**LEL_OVER,leak=lambda r:(.01,3.),leak_rule=LEL_LEAK['leak_rule'],
    tan=at_V(V8,(.45,.35,.28,.18,.16,.14,.12,.12)),life=2000,life_cond=SMD_LIFE,ripple_Hz=120,factors=steps((1000,freq(50,120,1000,10000)(.8,1.,1.25,1.4)),(8200,freq(50,120,1000,10000)(.85,1.,1.15,1.25))),
    ratio=lambda r:{25:at_V(V8,(4,4,3,2,2,2,2,3))(r),55:at_V(V8,(12,8,6,4,3,3,3,4))(r)},no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',
    expect=['When the capacitance exceeds 1000µF, 0.02 shall be added','I = 0.01CV or 3µA','4 ~ 10φ 0.45 0.35 0.28 0.18 0.16 0.14 0.12 0.12','≦ 1000 0.80 1.00 1.25 1.40','1000 ＜ C ≦ 8200 0.85 1.00 1.15 1.25','φD＜12.5 4 4 3 2 2 2 2 3','φD＜12.5 12 8 6 4 3 3 3 4','Test Time 2000 Hrs','-55℃ ~ +105℃',
            '4 5.7 ± 0.3 4.3 4.3','5 5.7 ± 0.3 5.3 5.3','6.3 5.7 ± 0.3 6.6 6.6','6.3 7.7 ± 0.3 6.6 6.6','8 10 ± 0.5 8.3 8.3','10 10 ± 0.5 10.3 10.3','Ripple Current: mA/rms at 120 Hz, 105℃'])
SERIES['VEJ']['keep'] = lambda r:named(r) and r['D']<=10
SERIES['VZT'] = LEL_S|LEL_LEAK|LEL_OVER|dict(name='VZT',file='l/lel-VZT.pdf',url=LCSC+'2c1c1cb8ce3f4010e4090b2ad439611d.pdf',revision=None,kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),decode=lelon('VZT','TR',LEL_SMD),cell=('z','ripple'),
    case=r'(?P<D>\d+(?:\.\d+)?)[×xX*](?P<L>\d+(?:\.\d+)?)\*?',matrix=[dict(page=2,heads=SMD_VOLTS,shape='{:g}V',left=88,cap_right=67,end=348)],
    tan=at_V(SMD_VOLTS,(.26,.19,.16,.14,.12,.1)),life=2000,life_cond=SMD_LIFE,factors=steps((470,freq(50,120,1000,10000)(.5,.65,.85,1.)),(2200,freq(50,120,1000,10000)(.55,.7,.9,1.))),
    ratio=lambda r:{25:at_V(SMD_VOLTS,(4,3,2,2,2,2))(r),55:at_V(SMD_VOLTS,(8,5,4,3,3,3))(r)},limit='; the column does not say max., read as the limit',
    expect=[*LEL_X,'Tanδ (max.) 0.26 0.19 0.16 0.14 0.12 0.10','Test Time 2000 Hrs','≦ 470 0.50 0.65 0.85 1.00','470 < C ≦ 2200 0.55 0.70 0.90 1.00','(-25℃) / Z(+20℃) 4 3 2 2 2 2','Z(-55℃) / Z(+20℃) 8 5 4 3 3 3','-55℃ ~ +105℃','4 5.8 ± 0.3 4.3 4.3','5 5.8 ± 0.3 5.3 5.3','6.3 5.8 ± 0.3 6.6 6.6','6.3 7.7 ± 0.3 6.6 6.6',
            '8 10 ± 0.5 8.3 8.3','10 10 ± 0.5 10.3 10.3','VZT 152 M 0J TR - 0810'])
SERIES['LEL_VZS'] = LEL_S|LEL_LEAK|LEL_OVER|dict(name='VZS',file='l/lel-VZS.pdf',url=LCSC+'b1dddcba296caa88a48798cbebb5d827.pdf',kind='aluminium electrolytic can, surface mount, very low impedance',temp=(-55,105),decode=lelon('VZS','TR',LEL_SMD),cell=('z','ripple'),
    matrix=[dict(page=2,heads=SMD_VOLTS,shape='{:g}V',left=86,cap_right=67,end=340)],tan=at_V(SMD_VOLTS,(.3,.26,.22,.16,.13,.1)),life=2000,life_cond=SMD_LIFE,factors=lambda r:freq(50,120,1000,10000)(.6,.7,.85,1.),limit='; the column does not say max., read as the limit',
    ratio=lambda r:{25:at_V(SMD_VOLTS,(4,3,2,2,2,2))(r),55:at_V(SMD_VOLTS,(8,5,4,3,3,3))(r)},
    expect=['When the capacitance exceeds 1000µF, 0.02 shall be added every 1000µF increase.','I = 0.01CV or 3 (µA) whichever is greater (after 2 minutes)','Tanδ (max.) 0.30 0.26 0.22 0.16 0.13 0.10','Test Time 2000 Hrs','Multiplier 0.60 0.70 0.85 1.0','(-25℃) / Z(+20℃) 4 3 2 2 2 2','Z(-55℃) / Z(+20℃) 8 5 4 3 3 3','-55℃ ~ +105℃',
            '5 5.8 ± 0.3 5.3 5.3','6.3 5.8 ± 0.3 6.6 6.6','6.3 7.7 ± 0.3 6.6 6.6','8 10 ± 0.5 8.3 8.3','10 10 ± 0.5 10.3 10.3'])
LEL_R = LEL|LEL_LEAK|LEL_OVER|dict(mount='radial',tech=AL,anode='; the longer lead is the anode',pitch=RAD['pitch'],longer=lambda r:1.5 if r['L']<20 else 2.,wider=.5,kind='aluminium electrolytic, radial leads, low impedance',cell=('z','z_cold','ripple'),
    cold=RAD_Z['cold'],life_cond='rated voltage with the rated ripple current at 105 °C')
LEL_RX = ['When the capacitance exceeds 1000µF, 0.02 shall be added every 1000µF increase.','I = 0.01CV or 3 (µA) whichever is greater (after 2 minutes)','P 2.0 2.5 3.5 5.0 5.0 7.5 7.5','L<20: 1.5, L≧20: 2.0','β 0.5']
for name,code_,volts,tan,life,low,pages,facts,x in (
        ('RXW','0fed8d2cbabc0c83adf8eea72c9dcc8d',V8,(.22,.19,.16,.14,.12,.1,.09,.08),lambda r:4000 if r['D']<=6.3 else {8:5000,10:6000}.get(r['D'],7000),lambda r:-40 if r['V']==100 else -55,((2,V8[:4]),(3,V8[4:])),
         ((33,LYTIC(.42,.7,.9,1.)),(270,LYTIC(.5,.73,.92,1.)),(680,LYTIC(.55,.77,.94,1.)),(1800,LYTIC(.6,.8,.96,1.)),(15000,LYTIC(.7,.85,.98,1.))),
         ['Tanδ (max.) 0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','4000 Hrs for φD ≦ 6.3 mm; 5000 Hrs for φD = 8 mm;','6000 Hrs for φD = 10 mm; 7000 Hrs for φD ≧ 12.5 mm','6.3 ~ 63V 100V','-55℃ ~ +105℃ -40℃ ~ +105℃','39 ~ 270 0.5 0.73 0.92 1.0','330 ~ 680 0.55 0.77 0.94 1.0','820 ~ 1800 0.6 0.80 0.96 1.0',
          'Z(-55℃/-40℃) / Z(+20℃) 3 3 3 3 3 3 3 3','RXW 471 M 0J BK - 0811']),
        ('RZW','6454e8de3a70e4ad1e5234831db592b8',V9[:7],(.22,.19,.16,.14,.12,.1,.09),lambda r:(4000 if r['D']<=6.3 else 6000 if r['D']<=10 else 8000) if r['V']<=10 else (5000 if r['D']<=6.3 else 7000 if r['D']<=10 else 10000),-55,((2,V9[:4]),(3,V9[4:7])),
         ((33,LYTIC(.42,.7,.9,1.)),(270,LYTIC(.5,.73,.92,1.)),(680,LYTIC(.55,.77,.94,1.)),(1800,LYTIC(.6,.8,.96,1.)),(18000,LYTIC(.7,.85,.98,1.))),
         ['Tanδ (max.) 0.22 0.19 0.16 0.14 0.12 0.10 0.09','4000 Hrs for φD = 5 ~ 6.3 mm; 6.3 ~ 10V 6000 Hrs for φD = 8 ~ 10 mm;','5000 Hrs for φD = 5 ~ 6.3 mm; 16 ~ 63V 7000 Hrs for φD = 8 ~ 10 mm;','-55℃ ~ +105℃','39 ~ 270 0.50 0.73 0.92 1.0','330 ~ 680 0.55 0.77 0.94 1.0','820 ~ 1800 0.6 0.80 0.96 1.0',
          'Z(-55℃) / Z(+20℃) 3 3 3 3 3 3 3','RZW 471 M 1C BK - 0815'])):
    SERIES[name] = LEL_R|dict(name=name,file=f'l/lel-{name}.pdf',url=LCSC+code_+'.pdf',decode=lelon(name,'BK',lel_radial),matrix=[dict(page=p,heads=h,shape='{:g}V',left=86,cap_right=82,end=790) for p,h in pages],temp=low if callable(low) else (low,105),
                             tan=at_V(volts,tan),life=life,factors=steps(*facts),ratio=(lambda r:{40 if r['V']==100 else 55:3}) if name=='RXW' else {55:3},expect=[*LEL_RX,*x])
SERIES['RXW']['temp'] = lambda r:(-40 if r['V']==100 else -55,105)

# ---- SamYoung: catalogue sheets, copies hosted by LCSC ----
SAM_CAN = {'D55':(4,5.2,4.3,(1.,2.6,1.6)),'D56':(4,5.3,4.3,(1.,2.6,1.6)),'D61':(4,5.8,4.3,(1.,2.6,1.6)),'E55':(5,5.2,5.3,(1.4,3.,1.6)),'E56':(5,5.3,5.3,(1.4,3.,1.6)),'E61':(5,5.8,5.3,(1.4,3.,1.6)),'F55':(6.3,5.2,6.6,(1.9,3.5,1.6)),
           'F60':(6.3,5.7,6.6,(1.9,3.5,1.6)),'F80':(6.3,7.7,6.6,(1.9,3.5,1.6)),'H63':(8,6.3,8.3,(2.3,4.5,1.6)),'H10':(8,10,8.3,(3.1,4.2,2.2)),'J85':(10,8.5,10.3,(4.5,4.4,2.2)),'J10':(10,10,10.3,(4.5,4.4,2.2)),'K14':(12.5,13.5,13.,(4.,5.7,2.5)),
           'L17':(16,16.5,17.,(6.,6.9,2.5)),'M17':(18,16.5,19.,(6.,7.9,2.5)),'M22':(18,21.5,19.,(6.,7.9,2.5)),'L22':(16,21.5,17.,(6.,6.9,2.5))}


def samyoung(series):
    def decode(r):
        D,L,_,_ = SAM_CAN[r['size']]
        c = f"{r['cap']:g}".replace('.','R') if r['cap']<1000 else None
        return dict(r,D=float(D),L=float(L),pn=f"{series}{r['V']:g}VC{c}M{r['size']}TP" if c else f"{series} {r['V']:g} V {r['cap']:g} uF {r['size']}",**({} if c else dict(nameless=True)))
    return decode


SAM = dict(maker='SamYoung Electronics',at=105,glue=1.6,keep=named,spec='p. 1 "Specifications"',revision=None,leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',tech=AL,
           notes=['The part number is put together from the numbering rule on p. 1 (series, voltage, lead type VC, capacitance, tolerance M, case code, taping TP); the table lists no part numbers.'])
SAM_S = SAM|dict(mount='smd',can=lambda r:(SAM_CAN[r['size']][2],*((.5,.5) if r['D']>=8 else (.3,.3))),land=lambda r:SAM_CAN[r['size']][3],land_loc='p. 2 "Recommended solder land on PC board"',dims='p. 2 "Dimensions"',mark=', side of the black mark on the can',case=r'(?P<size>[DEFHJKLM]\d\d)',
                 factors_loc='p. 1 "Rated ripple current multipliers"')


def sam_table(codes,P):
    return [f"{c} {SAM_CAN[c][0]:g} {SAM_CAN[c][1]:g} {SAM_CAN[c][2]:.1f} {SAM_CAN[c][2]:.1f}" for c in codes.split()]


SERIES['BXJ'] = SAM_S|dict(name='BXJ',file='l/sam-BXJ.pdf',url=LCSC+'b63653180ba59f524f72326ac780d66f.pdf',kind='aluminium electrolytic can, surface mount, low impedance',temp=lambda r:(-55 if r['V']<=50 else -40,105),decode=samyoung('BXJ'),cell=('z','ripple'),
    matrix=[dict(page=2,heads=V8,left=90,cap_right=88,end=777)],tan=at_V(V8,(.26,.19,.16,.14,.12,.12,.12,.12)),life=lambda r:5000 if r['size'] in ('H10','J10','K14') else 2000,life_cond=SMD_LIFE,
    factors=lambda r:(steps((100,f40),(470,f50),(2000,f60)) if r['size']=='K14' else steps((4.7,LYTIC(.35,.7,.9,1.)),(100,f40),(470,f50),(1500,f60)))(r),ratio=lambda r:{25:at_V(V8,(3,2,2,2,2,2,3,3))(r),55 if r['V']<=50 else 40:at_V(V8,(5,4,4,3,3,3,4,4))(r)},
    expect=['I=0.01CV(μA) or 3 μA, whichever is greater.','(at 20℃, 2 minutes)','Tanδ(Max.) 0.26 0.19 0.16 0.14 0.12 0.12 0.12 0.12','D56~H63, J85 : 105℃, 2000 hours, H10 ~ K14 : 105℃, 5000 hours.','6.3 ~ 50V DC 63 ~ 100V DC','-55 ~ +105℃ -40 ~ +105℃','Z(-25℃)/Z(+20℃) 3 2 2 2 2 2 3 3','Z(-55℃)/Z(+20℃) 5 4 4 3 3 3 ※4 ※4',
            '4.7 0.35 0.70 0.90 1.00','10 ~ 100 0.40 0.75 0.90 1.00','220 ~ 470 0.50 0.85 0.94 1.00','47 ~ 100 0.40 0.75 0.90 1.00','330 ~ 470 0.50 0.85 0.94 1.00','Impedance (Ωmax./20℃, 100kHz)','Rated Ripple Current (mArms/105℃, 100kHz)','F60 6.3 5.7 6.6 6.6 7.2 0.5~0.8 1.9 1.9 3.5 1.6','H10 8 10 8.3 8.3 9.0 0.7~1.1 3.1 3.1 4.2 2.2',
            'J10 10 10 10.3 10.3 11.0 0.7~1.1 4.5 4.5 4.4 2.2','K14 12.5 13.5 13.0 13.0 13.7 1.0~1.3 4.2 4.0 5.7 2.5','H63 8 6.3 8.3 8.3 9.0 0.5~0.8 2.3 2.3 4.5 1.6',*sam_table('D61 E56 E61 F55 F80 J85',2)])
SERIES['BDS'] = SAM_S|dict(name='BDS (MVK)',file='l/sam-MVK.pdf',url=LCSC+'e3f27eaccdd577634c80414eca91e06d.pdf',kind='aluminium electrolytic can, surface mount, general purpose',temp=(-40,105),decode=samyoung('BDS'),cell=('ripple',),ripple_Hz=120,
    matrix=[dict(page=2,heads=V8,left=88,cap_right=86,end=679)],tan=lambda r:at_V(V8,(.3,.24,.2,.16,.14,.12,.12,.12) if r['D']<=6.3 else (.4,.3,.26,.16,.14,.12,.12,.12))(r),life=lambda r:1000 if r['D']<=6.3 else 2000,life_cond=SMD_LIFE,same_line=1.5,apart=1.,
    factors=lambda r:(steps((1,LYTIC(1.,1.5,1.75,1.8)),(10,LYTIC(1.,1.3,1.4,1.5)),(1500,LYTIC(1.,1.05,1.08,1.08))) if r['D']<=10 else steps((4.7,LYTIC(1.,1.75,2.3,2.5)),(68,LYTIC(1.,1.5,1.75,1.8)),(1000,LYTIC(1.,1.3,1.4,1.5)),(6800,LYTIC(1.,1.05,1.08,1.08))))(r),
    ratio=lambda r:{25:at_V(V8,(4,3,2,2,2,3,3,3))(r),40:at_V(V8,(10,8,6,4,3,4,4,4))(r)},no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',
    expect=['0.01CV (㎂) or 3㎂ , whichever is greater.','(at 20℃, 2 minutes)','Ø4~Ø6.3 0.30 0.24 0.20 0.16 0.14 0.12','Ø8~Ø18 0.40 0.30 0.26 0.16 0.14 0.12','Ø4~Ø6.3:105℃, 1000 hours, Ø8~Ø18:105℃, 2000 hours.','-40 ~ +105℃','Z(-25℃)/Z(+20℃) 4 3 2 2 2 3','Z(-40℃)/Z(+20℃) 10 8 6 4 3 4','0.1 ~ 1.0 1.00 1.50 1.75 1.80',
            '2.2 ~ 10 1.00 1.30 1.40 1.50','22 ~ 1500 1.00 1.05 1.08 1.08','3.3 ~ 4.7 1.00 1.75 2.30 2.50','10 ~ 68 1.00 1.50 1.75 1.80','100 ~ 1000 1.00 1.30 1.40 1.50','1500 ~ 6800 1.00 1.05 1.08 1.08','Rated Ripple Current(mArms/105℃, 120Hz)','F55 6.3 5.2 6.6 6.6 7.2 0.5~0.8 1.9 1.9 3.5 1.6','H10 8 10 8.3 8.3 9.0 0.7~1.1 3.1 3.1 4.2 2.2',
            'L17 16 16.5 17.0 17.0 18.0 1.0~1.3 6.5 6.0 6.9 2.5','M17 18 16.5 19.0 19.0 20.0 1.0~1.3 6.5 6.0 7.9 2.5',*sam_table('D55 E55 F80 H63 J10 K14 M22',2)])
SERIES['BXA'] = SAM_S|dict(name='BXA',file='l/sam-BXA.pdf',url=LCSC+'997ede70b17edcd394ffe40c28112fea.pdf',kind='aluminium electrolytic can, surface mount, low impedance',temp=(-55,105),decode=samyoung('BXA'),cell=('z','ripple'),
    matrix=[dict(page=2,heads=SMD_VOLTS,left=110,cap_right=95,end=735)],tan=lambda r:at_V(SMD_VOLTS,(.28,.24,.2,.16,.14,.12) if r['L']>=10 else (.24,.2,.16,.14,.12,.12))(r),life=lambda r:1000 if r['D']<=6.3 else 2000,life_cond=SMD_LIFE,
    factors=steps((4.7,LYTIC(.35,.7,.9,1.)),(100,f40),(470,f50),(1500,f60)),ratio=lambda r:{25:at_V(SMD_VOLTS,(3,2,2,2,2,2))(r),55:at_V(SMD_VOLTS,(5,4,4,3,3,3))(r)},
    expect=['I=0.01CV(μA) or 3 μA, whichever is greater.','(at 20℃, 2 minutes)','D56~H63 0.24 0.20 0.16 0.14 0.12 0.12','H10~J10 0.28 0.24 0.20 0.16 0.14 0.12','Z(-25℃)/Z(20℃) 3 2 2 2 2 2','Z(-55℃)/Z(20℃) 5 4 4 3 3 3','Ø4~Ø6.3 : 105℃, 1000 hours','Ø10 : 105℃, 2000 hours','2.2 ~ 4.7 0.35 0.70 0.90 1.00',
            '10 ~ 100 0.40 0.75 0.90 1.00','220 ~ 470 0.50 0.85 0.94 1.00','1000 ~ 1500 0.60 0.87 0.95 1.00','D56 4 5.3 4.3 4.3 5.1 0.5~0.8 1.0 1.0 2.6 1.6','E56 5 5.3 5.3 5.3 5.9 0.5~0.8 1.4 1.4 3.0 1.6','F60 6.3 5.7 6.6 6.6 7.2 0.5~0.8 1.9 1.9 3.5 1.6','F80 6.3 7.7 6.6 6.6 7.2 0.5~0.8 1.9 1.9 3.5 1.6',
            'H63 8 6.3 8.3 8.3 9.0 0.5~0.8 2.3 2.3 4.5 1.6','H10 8 10 8.3 8.3 9.0 0.7~1.1 3.1 3.1 4.2 2.2','J10 10 10 10.3 10.3 11.0 0.7~1.1 4.5 4.5 4.4 2.2','(Ωmax./20℃, 100kHz)','(mArms/105℃, 100kHz)'])
SAM_R = SAM|dict(mount='radial',pitch=RAD['pitch'],wider=.5,cold=RAD_Z['cold'],cell=('cap','z','z_cold','ripple'),life_cond='rated voltage with the rated ripple current at 105 °C',kind='aluminium electrolytic, radial leads, low impedance',apart=4.,
                 notes=['The sheet lists no order numbers and no numbering rule; the name is written as the distributor that hosts the sheet writes it (series, voltage, capacitance, tolerance M, diameter * length), with x for the sign *.'])
del SAM_R['keep']
SERIES['NXA'] = SAM_R|LEL_OVER|dict(name='NXA',file='l/sam-NXA.pdf',url='https://datasheet.lcsc.com/datasheet/pdf/4ddb6cb01a6c187fbabbdfb3f1448885.pdf',temp=(-40,105),decode=lambda r:dict(r,pn=f"NXA{r['V']:g}V{r['cap']:g}M{r['D']:g}x{r['L']:g}"),anode='; the longer lead is the anode',longer=lambda r:1.5 if r['D']<=8 or r['L']==12 else 2.,dims='p. 1 "Dimensions of NXA series"',
    matrix=[dict(page=2,by_size=1,heads=V9[:3],left=98,cap_right=97,end=410),dict(page=2,by_size=1,heads=V9[3:6],top=415,left=98,cap_right=97,end=805),dict(page=3,by_size=1,heads=V9[6:],left=98,cap_right=97,end=472)],
    tan=at_V(V9,(.22,.19,.16,.14,.12,.1,.09,.09,.08)),life=lambda r:(4000 if r['D']<=6.3 else 6000 if r['D']<=10 else 8000) if r['V']<=10 else (5000 if r['D']<=6.3 else 7000 if r['D']<=10 else 10000),factors_loc='p. 3 "Rated ripple current multipliers"',
    factors=steps((180,f40),(560,f50),(1800,f60),(3900,f75),(18000,f85)),ratio=lambda r:{25:at_V(V9,(4,3,2,2,2,2,2,2,2))(r),40:at_V(V9,(8,6,4,3,3,3,3,3,3))(r)},keep=lambda r:r['V']<100,
    expect=['I=0.01CV(μA) or 3 μA, whichever is greater.','(at 20℃, 2 minutes)','Tan δ(Max.) 0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.09 0.08','Z(-25℃)/Z(+20℃) 4 3 2 2 2 2 2 2 2','Z(-40℃)/Z(+20℃) 8 6 4 3 3 3 3 3 3','6.3~10(V) 4000 hours 6000 hours 8000 hours','16~100(V) 5000 hours 7000 hours 10000 hours','-40 ~ +105℃',
            'F 2.0 2.5 3.5 5.0 5.0 7.5 7.5','ØD+0.5 max.','L+1.5 max. L+2.0 max.','1 ~ 180 0.40 0.75 0.90 0.95 1.00','220 ~ 560 0.50 0.85 0.94 0.96 1.00','680 ~ 1800 0.60 0.87 0.95 0.97 1.00','2200 ~ 3900 0.75 0.90 0.95 0.97 1.00','4700 ~ 18000 0.85 0.95 0.98 0.99 1.00','Rated Ripple Current (mArms/105℃, 100kHz)','Impedance (Ωmax./100kHz)'])
SERIES['NXH'] = SAM_R|LEL_OVER|dict(name='NXH',file='l/sam-NXH.pdf',url='https://datasheet.lcsc.com/datasheet/pdf/6c5a545c4b6661d96b20cb6da9306521.pdf',revision=r'296-028 DATE: 2014\.01\.13',spec='p. 2 "Specifications of NXH Series"',dims='p. 2 "A. Diagram of dimension"',temp=(-40,105),decode=lambda r:dict(r,pn=f"NXH{r['V']:g}V{r['cap']:g}M{r['D']:g}x{r['L']:g}"),
    longer=lambda r:1.5 if r['D']<=8 else 2.,matrix=[dict(page=3,by_size=1,heads=V9[:3],left=92,cap_right=91,end=362),dict(page=3,by_size=1,heads=V9[3:6],top=365,left=92,cap_right=91,end=740)],cell=('cap','z','ripple'),
    tan=at_V(V9[:6],(.22,.19,.16,.14,.12,.1)),life=lambda r:6000 if r['D']<=6.3 else 8000 if r['D']==8 else 10000,ratio={25:2,40:3},keep=lambda r:(r['V'],r['cap'])!=(50,27),   # the row of 27 uF stands nearer to the size below its own
    expect=['After 2 minutes: 0.01CV ( μA ) or 3 μA,whichever is greater','TANδ(Max) 0.22 0.19 0.16 0.14 0.12 0.10','Z(-25 ℃) / Z(20℃) 2','Z(-40 ℃) / Z(20℃) 3','Φ5, 6.3 6000 hours','Φ8 8000 hours','Φ10 ~ 10000 hours','- 40 ~ + 105 ℃','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5',"When ΦD≤8,ΦD'≤ΦD+0.5,and L'≤L+1.5","When ΦD＞8,ΦD'≤ΦD+0.5,and L'≤L+2.0",
            'Permissible Ripple Current (mArms / 105℃,100KHz)','Ω max. / 20℃, 100KHz'])

NXB_X = lambda x,d=0:dict(zip(('size','cap','z','z_cold','ripple'),(x,*(x+d+q for q in (43,73,110,153)))))
SERIES['NXB'] = SAM_R|LEL_OVER|dict(name='NXB',file='l/sam-NXB.pdf',url=LCSC+'7b43c46bee982bce8a0f69c757d99e40.pdf',temp=(-40,105),decode=lambda r:dict(r,pn=f"NXB{r['V']:g}V{r['cap']:g}M{r['D']:g}x{r['L']:g}"),anode='; the longer lead is the anode',longer=lambda r:1.5 if r['D']<=8 or r['L']==12 else 2.,dims='p. 1 "Dimensions of NXB series"',
    ruled=[*(dict(page=2,V=V,top=t,end=e,cols=NXB_X(82,d)) for vv,t,e in ((V9[:3],122,412),(V9[3:6],446,810)) for V,d in zip(vv,(0,149,302))),dict(page=3,V=63.,top=136,end=290,cols=NXB_X(77)),*(dict(page=3,V=V,top=333,end=485,cols=NXB_X(77,d)) for V,d in ((100.,0),(120.,147)))],
    tan=at_V((*V9[:7],100.,120.),(.22,.19,.16,.14,.12,.1,.09,.08,.08)),life=lambda r:{5:2000,6.3:2000,8:3000,10:4000}.get(r['D'],5000),factors_loc='p. 3 "Ripple current multipliers"',factors=steps((180,f40),(560,f50),(1800,f60),(3900,f75),(8200,f85)),ratio={25:2,40:3},
    expect=['I=0.01CV(μA) or 3 μA, whichever is greater.','(at 20℃, 2 minutes)','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08 0.08','Z(-25℃)/Z(20℃) 2','Z(-40℃)/Z(20℃) 3','Ø5, 6.3 2000 hours','Ø8 3000 hours','Ø10 4000 hours','Ø12.5 ~ 5000 hours','-40 ~ +105℃','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5','ØD+0.5 max.','L+1.5 max. L+2.0 max.',
            '1 ~ 180 0.40 0.75 0.90 0.95 1.00','220 ~ 560 0.50 0.85 0.94 0.96 1.00','680 ~ 1800 0.60 0.87 0.95 0.97 1.00','2200 ~ 3900 0.75 0.90 0.95 0.97 1.00','4700 ~ 8200 0.85 0.95 0.98 0.99 1.00','(mArms/105℃, 100kHz)','(Ωmax./100kHz)'])

# ---- Rubycon: series sheets of the catalogue ----
RUB_CAN = {(4.,6.1):(4.3,0.),(5.,6.1):(5.3,0.),(6.3,6.1):(6.6,0.),(6.3,8.):(6.6,0.),(8.,10.5):(8.3,0.),(10.,10.5):(10.3,0.),(12.5,13.5):(13.,.5),(12.5,16.):(13.,.5),(16.,16.5):(17.,.5),(16.,21.5):(17.,.5),(18.,16.5):(19.,.5),(18.,21.5):(19.,.5)}
RUB = dict(maker='Rubycon',tech=AL,spec='p. 1 "Specifications"',leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',factors_loc='p. 1 "Multiplier for ripple current"',tan_top=1000,
           tan_rule='When capacitance is over 1000 uF, tan delta shall be added 0.02 to the listed value with increase of every 1000 uF',cell=('ripple','z','z_cold'),
           notes=['The part number is put together from the scheme on p. 1 (voltage, series, capacitance, tolerance M, no option code, size); the table lists no part numbers.'])
RUB_X = ['μA whichever is greater.','tanδ shall be added 0.02 to the listed value']


def rubycon(series,volts,panels,**k):
    smd = series[-1]=='V'
    decode = lambda r:dict(r,pn=f"{r['V']:g}{series}{r['cap']:g}M{r['D']:g}X{r['L']:g}")
    base = dict(name=series,file=f'ele/r-{series}.pdf',url=f'https://www.rubycon.co.jp/wp-content/uploads/catalog-aluminum/{series}.pdf',decode=decode,stack=[dict(zip(('page','lo','cap','hi','top','end'),p)) for p in panels],
                dims='p. 2 "Dimensions"',**(dict(mount='smd',can=lambda r:(RUB_CAN[r['D'],r['L']][0],None,RUB_CAN[r['D'],r['L']][1]),mark=', side of the black mark on the can') if smd else
                dict(mount='radial',pitch=RAD['pitch'],anode='; the longer lead is the anode',longer=lambda r:1.5 if r['L']<=16 else 2.,wider=.5,cold=RAD_Z['cold'])))
    k['expect'] = RUB_X[:1 if series=='ZLJ' else 2]+k['expect']+([] if not smd else [f'{d:g} {l:g} {RUB_CAN[d,l][0]:g} {RUB_CAN[d,l][0]:g}' for d,l in k.pop('sizes')])
    SERIES[series] = RUB|base|k


V8R = (6.3,10.,16.,25.,35.,50.,63.,100.)
RUB_TAN = (.22,.19,.16,.14,.12,.1,.09,.08)
RUB_F = steps((33,LYTIC(.42,.7,.9,1.)),(270,LYTIC(.5,.73,.92,1.)),(680,LYTIC(.55,.77,.94,1.)),(1800,LYTIC(.6,.8,.96,1.)),(22000,LYTIC(.7,.85,.98,1.)))
RUB_LIFE = 'rated voltage with the rated ripple current at 105 °C'
rub_ratio = lambda volts,**rows_:lambda r:{int(t[1:]):at_V(volts,v)(r) for t,v in rows_.items()}
RUB_R = dict(at=105,temp=(-40,105),life_cond=RUB_LIFE,kind='aluminium electrolytic, radial leads, low impedance')
rubycon('YXJ',V8R,[(2,50,85,290,238,795),(2,310,348,545,238,795)],**RUB_R|dict(kind='aluminium electrolytic, radial leads, long life'),tan=at_V(V8R,RUB_TAN),keep=lambda r:(r['V'],r['cap'])!=(50,3.3),
        life=lambda r:{5:4000,6.3:6000,8:6000}.get(r['D'],8000) if r['V']<=10 else {5:5000,6.3:7000,8:7000}.get(r['D'],10000),ratio=rub_ratio(V8R,t25=(4,3,2,2,2,2,2,2),t40=(8,6,4,3,3,3,3,3)),
        factors=steps((1,LYTIC(.35,.6,.8,1.)),(10,LYTIC(.42,.6,.8,1.)),(47,LYTIC(.55,.75,.9,1.)),(330,LYTIC(.7,.85,.95,1.)),(1800,LYTIC(.75,.9,.98,1.)),(22000,LYTIC(.8,.95,1.,1.))),
        expect=['tanδ 0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','φD=5 4000 5000','φD=6.3,8 6000 7000','φD≧10 8000 10000','Z(-25℃) / Z(+20℃) 4 3 2 2 2 2 2 2','Z(-40℃) / Z(+20℃) 8 6 4 3 3 3 3 3','22〜47μF 0.55 0.75 0.90 1.00','100〜330μF 0.70 0.85 0.95 1.00',
                '470〜1800μF 0.75 0.90 0.98 1.00','2200〜22000μF 0.80 0.95 1.00 1.00','F 2.0 2.5 3.5 5.0 7.5','L≦16: α=1.5, L≧20: α=2.0','−40 〜 ＋105℃','(mA rms/ 105℃, 100kHz)'])
rubycon('YXS',V9[:6],[(2,50,85,300,250,820),(2,312,346,545,250,820),(3,50,85,300,110,820),(3,312,346,545,110,820)],**RUB_R,tan=at_V(V9[:6],RUB_TAN[:6]),ratio=rub_ratio(V9[:6],t25=(4,3,2,2,2,2),t40=(8,6,4,3,3,3)),factors=RUB_F,
        life=lambda r:3000 if r['D']==5 else 4000 if (r['D'],r['L']) in ((6.3,11),(8,11.5)) else 5000 if (r['D'],r['L']) in ((8,16),(8,20),(10,12.5)) else 6000,
        expect=['tanδ 0.22 0.19 0.16 0.14 0.12 0.10','5×11 3000','6.3×11, 8×11.5 4000','8×16, 8×20, 10×12.5 5000','φ10 L≧16, φD≧12.5 6000','Z(-25℃)/Z(+20℃) 4 3 2 2 2 2','Z(-40℃)/Z(+20℃) 8 6 4 3 3 3','22～33μF 0.42 0.70 0.90 1.00','47～270μF 0.50 0.73 0.92 1.00',
                '0.55 0.77 0.94 1.00','820～1800μF 0.60 0.80 0.96 1.00','2200～22000μF 0.70 0.85 0.98 1.00','F 2.0 2.5 3.5 5.0 7.5','L≦16 : α=1.5 L≧20 : α=2.0','-40～+105℃'])
rubycon('ZLJ',V9,[(2,50,80,300,250,780),(2,310,342,545,250,780),(3,50,80,300,120,792),(3,310,342,545,120,792)],**RUB_R,tan=at_V((*V9,120.),(.22,.19,.16,.14,.12,.1,.09,.08,.08,.08)),ratio={25:2,40:3},factors=RUB_F,
        life=lambda r:10000 if r['D']>=12.5 or (r['D']==10 and r['L']>=16) else 9000 if (r['D'],r['L'])==(10,12.5) else ({6.3:9000}.get(r['V'],10000 if r['V']<=50 else 9000) if r['L']>=16 else (8000 if r['V']<10 or r['V']>50 else 9000)) if r['D']==8 else (7000 if 10<=r['V']<=50 else 6000),
        expect=['1000uFを超えるものは1000uF増す毎に上記の表に0.02を加えた値とする。','tanδ 0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08 0.08 0.08','φD≦6.3 6000 7000 6000 -','8X11.5 8000 9000 8000 -','10X12.5 9000 9000 9000 -','8X16, 8X20 9000 10000 9000 9000','φD≧12.5 10000','6.3Vdc 10～50Vdc 63～100Vdc 120Vdc','Z(-25℃)/Z(+20℃) 2 2 2 2 2 2 2 2 2 3','Z(-40℃)/Z(+20℃) 3 3 3 3 3 3 3 3 3 4',
                '8.2～33μF 0.42 0.70 0.90 1.00','47～270μF 0.50 0.73 0.92 1.00','330～680μF 0.55 0.77 0.94 1.00','820～1800μF 0.60 0.80 0.96 1.00','2200～8200μF 0.70 0.85 0.98 1.00','F 2.0 2.5 3.5 5.0 7.5','L≦16 : α=1.5 L≧20 : α=2.0','-40～+105℃'])
RUB_S = dict(at=105,cell=('ripple','z'),kind='aluminium electrolytic can, surface mount, low impedance',life_cond=SMD_LIFE)
rubycon('TPV',V9[:6],[(2,50,90,300,285,712),(2,310,350,545,285,712)],**RUB_S|dict(cell=('ripple','esr'),kind='aluminium electrolytic can, surface mount, low ESR'),esr_unit=1e3,temp=(-55,105),tan=at_V(V9[:6],(.26,.19,.16,.14,.12,.1)),life=2000,ratio=rub_ratio(V9[:6],t25=(2,)*6,t40=(3,)*6,t55=(4,4,4,3,3,3)),
        factors=steps((150,LYTIC(.44,.8,.95,1.)),(2200,LYTIC(.6,.85,.95,1.))),sizes=[(6.3,6.1),(6.3,8.),(8.,10.5),(10.,10.5)],
        expect=['tanδ 0.26 0.19 0.16 0.14 0.12 0.10','rated voltage 2000 hours at 105℃','47～150μF 0.44 0.80 0.95 1.00','220～2200μF 0.60 0.85 0.95 1.00','（-55℃）/Z（20℃） 4 4 4 3 3 3','（-40℃）/Z（20℃） 3 3 3 3 3 3','（-25℃）/Z（20℃） 2 2 2 2 2 2','-55～+105℃','ESR(Ω MAX/20℃,100kHz)'])
rubycon('TRV',V9[:6],[(2,50,90,300,270,792),(2,310,350,545,270,792)],**RUB_S,temp=(-40,105),tan=lambda r:at_V(V9[:6],(.32,.28,.26,.16,.14,.14))(r) if r['D']<=10 else 0,keep=lambda r:r['D']<=10,life=lambda r:(5000 if r['L']==6.1 else 6000) if r['D']==6.3 else 8000,ratio=rub_ratio(V9[:6],t40=(4,4,4,4,3,3)),
        factors=steps((33,LYTIC(.45,.75,.9,1.)),(100,LYTIC(.5,.8,.95,1.)),(8200,LYTIC(.6,.85,.95,1.))),sizes=[(6.3,6.1),(6.3,8.),(8.,10.5),(10.,10.5)],
        expect=['φ6.3～10 0.32 0.28 0.26 0.16 0.14 0.14','L=6.1 5000','L=8 6000','φD=8,10 8000','10～33μF 0.45 0.75 0.90 1.00','47～100μF 0.50 0.80 0.95 1.00','220～8200μF 0.60 0.85 0.95 1.00','（-40℃）/Z（20℃） 4 4 4 4 3 3','-40～+105℃','Impedance(Ω MAX/20℃, 100kHz)'])
rubycon('TZV',V9[:6],[],**RUB_S|dict(life_cond='rated voltage with the rated ripple current at 105 °C'),ruled=[dict(page=2,V=V,top=t,end=e,times='ġ',cols=dict(zip(('cap','size','ripple','z'),x))) for V,t,e,x in zip(V9[:6],(354,504,588,354,470,671),(504,588,790,470,671,807),((113,160,216,264),)*3+((373,420,475,525),)*3)],file='l/rub-TZV.pdf',url=LCSC+'7ad4d795c2ea4484992ab96fd5e1bc73.pdf',temp=(-55,105),tan=at_V(V9[:6],(.26,.19,.16,.14,.12,.1)),life=2000,ratio=rub_ratio(V9[:6],t25=(2,)*6,t40=(3,)*6,t55=(4,4,4,3,3,3)),
        factors=steps((4.7,LYTIC(.3,.6,.8,1.)),(47,LYTIC(.32,.75,.9,1.)),(100,LYTIC(.5,.8,.95,1.)),(1000,LYTIC(.6,.85,.95,1.))),sizes=[(4.,6.1),(5.,6.1),(6.3,6.1),(6.3,8.),(8.,10.5),(10.,10.5)],
        expect=['0.01CV or 3µA whichever is greater. (After 2 minutes application of rated voltage)','0.26 0.19 0.16 0.14 0.12 0.10','with rated ripple current for 2000 hours at 105','4.7µF 0.30 0.60 0.80 1.00','47µF 0.32 0.75 0.90 1.00','100µF 0.50 0.80 0.95 1.00','1000µF 0.60 0.85 0.95 1.00','100kHz)'])
SERIES['TZV']['expect'] = [e for e in SERIES['TZV']['expect'] if e not in RUB_X]
del SERIES['TZV']['stack'],SERIES['TZV']['tan_top'],SERIES['TZV']['tan_rule']          # nothing on it on this sheet, whose capacitances end at 1000 uF
F5 = freq(50,120,500,1000,10000)
rubycon('SEV',V8R,[(2,50,95,295,280,745),(2,310,360,545,280,745)],**RUB_S|dict(at=85,cell=('ripple',),kind='aluminium electrolytic can, surface mount, general purpose',life_cond='rated voltage with the rated ripple current at 85 °C'),ripple_Hz=120,temp=(-40,85),life=2000,
        tan=lambda r:at_V(V8R,(.35,.26,.2,.16,.14,.12,.12,.1) if r['D']<=12.5 else (.48,.34,.24,.18,.14,.12,.12,.1))(r),ratio=rub_ratio(V8R,t25=(4,3,2,2,2,2,2,2),t40=(8,8,4,4,3,3,5,5)),no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',
        factors=steps((47,F5(.8,1.,1.2,1.3,1.5)),(1000,F5(.8,1.,1.1,1.15,1.2)),(10000,F5(.8,1.,1.05,1.1,1.15))),sizes=[(6.3,8.),(8.,10.5),(10.,10.5),(12.5,13.5),(16.,16.5),(18.,21.5)],
        expect=['φ6.3~12.5 0.35 0.26 0.20 0.16 0.14 0.12 0.12 0.10','φ16, φ18 0.48 0.34 0.24 0.18 0.14 0.12 0.12 0.10','for 2000 hours at 85℃','Z(-25℃) / Z(+20℃) 4 3 2 2 2 2 2 2','Z(-40℃) / Z(+20℃) 8 8 4 4 3 3 5 5','10〜47μF 0.80 1.00 1.20 1.30 1.50','100〜1000μF 0.80 1.00 1.10 1.15 1.20',
                '2200〜10000μF 0.80 1.00 1.05 1.10 1.15','−40 〜 ＋85℃','(mA rms / 85℃, 120Hz)'])
V7T = (16.,25.,35.,50.,63.,80.,100.)
rubycon('TGV',V7T,[(2,50,86,290,275,790),(2,310,348,545,275,790)],**RUB_S|dict(at=125,cell=('ripple','esr','esr_cold'),kind='aluminium electrolytic can, surface mount, low ESR, 125 °C',life_cond='rated voltage at 125 °C'),esr_unit=1e3,cold=('esr_100kHz_m40C_mohm','100 kHz, -40 °C'),temp=(-40,125),
        tan=lambda r:at_V(V7T,(.23,.18,.16,.14,None) if r['D']<=10 else (.18,.16,.14,.12,.14,.12,.1))(r),life=lambda r:(3000 if r['D']<=10 else 5000) if r['V']<=50 else 3000 if r['D']<=12.5 else 4000,ratio={40:3},
        factors=steps((33,LYTIC(.45,.75,.9,1.)),(180,LYTIC(.5,.8,.95,1.)),(3300,LYTIC(.6,.85,.95,1.))),sizes=[(8.,10.5),(10.,10.5),(12.5,13.5),(12.5,16.),(16.,16.5),(16.,21.5),(18.,16.5),(18.,21.5)],
        expect=['φ8~10 0.23 0.18 0.16 0.14 − − −','φ12.5~18 0.18 0.16 0.14 0.12 0.14 0.12 0.10','φD≦10 3000 −','φD=12.5 3000','φD≧16 4000','16~50Vdc 63~100Vdc','Z(-40℃) / Z(+20℃) 3 3 3 3 3 3 3','47〜180μF 0.50 0.80 0.95 1.00','220〜3300μF 0.60 0.85 0.95 1.00','33μF 0.45 0.75 0.90 1.00','−40 〜 ＋125℃','(mA rms/ 125℃, 100kHz)'])
V7X = (10.,16.,25.,35.,50.,63.)
F60 = freq(50,120,1000,10000,100000)
rubycon('RX30',V7X,[(2,50,95,288,222,755)],at=130,temp=(-40,130),cell=('ripple','z'),kind='aluminium electrolytic, radial leads, 130 °C',life_cond='rated voltage with the rated ripple current at 130 °C',tan=at_V(V7X,(.2,.16,.14,.12,.1,.09)),life=lambda r:2000 if r['D']<=10 else 4000,longer=2.,
        ratio=rub_ratio(V7X,t25=(3,2,2,2,2,2),t40=(6,4,3,3,3,3)),factors=steps((4.7,F60(.35,.42,.6,.8,1.)),(33,F60(.45,.55,.75,.9,1.)),(330,F60(.6,.7,.85,.95,1.)),(1500,F60(.65,.75,.9,.98,1.)),(4700,F60(.75,.8,.95,1.,1.))),keep=lambda r:r['D']<=10 or r['D']>=16,
        expect=['tanδ 0.20 0.16 0.14 0.12 0.10 0.09 0.08 0.15 0.20','φD=8, 10 2000 2000','φD≧12.5 4000 −','Z(-25℃) / Z(+20℃) 3 2 2 2 2 2 2 3 6','Z(-40℃) / Z(+20℃) 6 4 3 3 3 3 3 − −','10〜33μF 0.45 0.55 0.75 0.90 1.00','47〜330μF 0.60 0.70 0.85 0.95 1.00','470〜1500μF 0.65 0.75 0.90 0.98 1.00',
                '2200〜4700μF 0.75 0.80 0.95 1.00 1.00','F 2.5 3.5 5.0 7.5','β 0.5 1.0','−40 〜 ＋130℃','(mA rms/ 130℃, 100kHz)'])
SERIES['RX30'] |= dict(wider=lambda r:.5 if r['D']<=10 else 1.)

# ---- Nichicon: catalogue sheets CAT.8100 ----
NCHV = {'0E':2.5,'0G':4.,'0J':6.3,'1A':10.,'1C':16.,'1D':20.,'1E':25.,'1V':35.,'1H':50.,'1J':63.,'1K':80.,'2A':100.,'2B':125.}
NCH = dict(maker='Nichicon',spec='p. 1 "Specifications"',revision=r'CAT\.8100\w',factors_loc='p. 1 "Frequency coefficient of rated ripple current"',keep=named)
NCH_SEAT = {4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3,12.5:13.6,16.:17.1,18.:19.1}
NCH_PL = {5.5:5.4,6.:5.9,7.:6.9,8.:7.9,10.:9.9,12.:11.9,12.7:12.6}     # length L of a nominal length, polymer types
num_ = r'\d+(?:\.\d+)?'


def nichicon(series,pages,cells,code='',keep=None,**k):
    """cells: names of the numbers after capacitance and size; code: what stands for the empty squares of the printed part number (standard type, then its variant)."""
    def decode(r):
        shown = r['pn']
        r = {a:b for a,b in r.items() if b!='－'}
        parts = [re.sub('□+',c,shown) for c in (code(r) if callable(code) else code.split(','))]
        V = NCHV.get(shown[3:5])
        if V is None or keep and not keep(r|{'V':V}):
            return None
        L = NCH_PL[r['L']] if series[:2]=='PC' else 10.3 if series[:2]=='GY' and r['L']==10 else r['L']
        return dict(r,V=V,L=L,shown=shown,pn=parts[0],**({'variants':[p+' (vibration resistant terminals)' for p in parts[1:]]} if '□' in shown and parts[1:] else {}))
    pn = rf'{series}\d[A-Z][\dR]{{3}}M[A-Z□]{{2,3}}(?:\d(?:[GM]S|GB)?)?'
    row = rf'(?P<cap>{num_})(?: ?[▲△])? (?P<D>{num_}) ?× ?(?P<L>{num_}) '+''.join(rf'(?P<{c}>{num_}|－) ' for c in cells.split())+rf'(?P<pn>{pn})(?!\w)'
    smd = k.get('mount')=='smd'
    base = dict(name=series,file=f'ele/n-{series.lower()}.pdf',url=f'https://www.nichicon.co.jp/english/series_items/catalog_pdf/e-{series.lower()}.pdf',pages=pages,row=row,part=pn,decode=decode,dims='p. 1 "Dimensions"',
                **(dict(mark=', side of the black mark on the can') if smd else dict(mount='radial',pitch=RAD['pitch'],longer=lambda r:1.5 if r['L']<20 else 2.,wider=.5,anode='; the longer lead is the anode')))
    SERIES[series] = NCH|base|k


NCH_PC = dict(mount='smd',tech=POLY,esr_unit=1.,kind='conductive polymer aluminium solid electrolytic can, surface mount',can=lambda r:(NCH_SEAT[r['D']],.4,.1),leak_rule="after 2 minutes' application of the rated voltage, 20 °C",ratio={55:1.25},ratio_at='100 kHz',tan_by_V=False,
              factors=lambda r:LYTIC(.05,.3,.7,1.),dims='p. 1 "Dimensions", columns L and C',
              surge=at_V((2.5,4.,6.3,10.,16.,20.,25.,35.,50.,63.,80.,100.),(2.8,4.6,7.2,11.5,18.4,23.,28.7,40.2,57.5,72.4,92.,115.)),surge_cond='surge voltage',surge_loc='')
PC_X = ['Coefficient 0.05 0.30 0.70 1.00','L +0.1','Z(– 55°C) / Z(+20°C) 1.25','C±0.2']
nichicon('PCF',(2,3),'tan lc esr ripple',**NCH_PC,at=105,temp=(-55,105),life=2000,life_cond=SMD_LIFE,expect=[*PC_X,'applied for 2000 hours at 105°C','– 55 to +105°C','L 5.9 5.4 5.9 6.9 11.9 7.9 9.9 12.6','C 5.3 6.6 6.6 8.3 8.3 10.3 10.3 10.3'])
nichicon('PCJ',(2,),'tan lc esr ripple',**NCH_PC,at=105,temp=(-55,105),life=2000,life_cond=SMD_LIFE,expect=[*PC_X,'applied for 2000 hours at 105°C','– 55 to +105°C','L 5.9 5.9 7.9 6.9 7.9 9.9 11.9 7.9 9.9 12.6','C 5.3 6.6 6.6 8.3 8.3 8.3 8.3 10.3 10.3 10.3'])
nichicon('PCV',(2,3),'tan lc esr ripple',**NCH_PC,at=105,temp=(-55,105),life=3000,life_cond=SMD_LIFE,expect=[*PC_X,'applied for 3000 hours at 105°C','– 55 to +105°C','L 5.9 6.9 9.9 11.9 7.9 9.9 12.6','C 6.6 8.3 8.3 8.3 10.3 10.3 10.3'])
nichicon('PCR',(2,),'tan lc esr esr_aged ripple',**NCH_PC|dict(surge=at_V((16.,20.,25.,35.,50.,63.,80.),(20.,25.,31.,43.,63.,79.,100.))),at=125,temp=(-55,125),life=4000,life_cond='rated voltage at 125 °C',expect=['Coefficient 0.05 0.30 0.70 1.00','-0.4','Z(– 55°C) / Z(+20°C) 1.25','C±0.2','applied for 4000 hours at 125°C','– 55 to +125°C','L 6.9 9.9 11.9 7.9 9.9 12.6','8.3 8.3 8.3 10.3 10.3 10.3'],
         aged=('esr_aged','ESR after the endurance test','{:g} mohm at 100 kHz, -40 °C'))
NCH_GY = dict(mount='smd',tech=HYB,esr_unit=1.,kind='conductive polymer hybrid aluminium electrolytic can, surface mount',can=lambda r:(NCH_SEAT[r['D']],*((.3,.3) if r['D']==6.3 else (.5,.5))),leak_rule="after 2 minutes' application of the rated voltage, 20 °C",ratio={25:2.,55:2.5},ratio_at='100 kHz',
              tan_by_V=False,factors=lambda r:LYTIC(.15,.4,.75,1.),dims='p. 1 "Dimensions", columns C and L and the tolerance on the drawing')
GY_X = ['Coefficient 0.15 0.40 0.75 1.00','Z(– 25°C) / Z(+20°C) 2','Z(– 55°C) / Z(+20°C) 2.5 (100kHz)','L ±0.3','L ±0.5']
nichicon('GYC',(2,),'tan lc esr ripple_125 ripple','Q,W',keep=lambda r:'N□' not in r['pn'],**NCH_GY,at=135,temp=(-55,135),life=lambda r:2000 if r['D']==6.3 else 4000,life_cond='DC bias plus the rated ripple current at 125 °C or 135 °C, the peak not above the rated voltage',more_ripple={'ripple_125':(100000,125)},
         expect=[*GY_X,'applied for 4000 hours (2000 hours for φD = 6.3) at 125°C or','– 55 to +135°C','L 5.8 7.7 10.3 10.3 12.5 16.5','C 6.6 6.6 8.3 10.3 10.3 10.3','Standard CQ'])
nichicon('GYE',(2,),'tan lc esr ripple','Q,W',**NCH_GY,at=125,temp=(-55,125),life=4000,life_cond='DC bias plus the rated ripple current at 125 °C, the peak not above the rated voltage',expect=[*GY_X[:4],'ripple current is applied for 4000 hours at 125°C','– 55 to +125°C','5.8 7.7 10.3 10.3'])
UU = (6.3,10.,16.,25.,35.,50.,63.,100.)
F300 = freq(50,120,300,1000,10000)
nichicon('UUX',(2,3),'tan lc ripple',mount='smd',tech=AL,kind='aluminium electrolytic can, surface mount, wide temperature range',tan_by_V=False,can=lambda r:(NCH_SEAT[r['D']],*((.5,.5) if r['L']==10 else (.3,.3))),at=105,ripple_Hz=120,temp=(-55,105),leak_rule="after 1 minute's application of the rated voltage, 20 °C",
         life=2000,life_cond=SMD_LIFE,ratio=lambda r:{55:at_V(UU,(4,4,3,3,3,2,3,4))(r)},no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',factors=steps((47,F300(.8,1.,1.15,1.4,1.67)),(1000,F300(.85,1.,1.08,1.2,1.3))),keep=lambda r:r['V']<=100,
         expect=['Z(–55°C) / Z(+20°C) 4 4 3 3 3 2 3 4','applied for 2000 hours (160 to 400V : 3000hours) at 105°C','–55 to +105°C (6.3 to 100V)','L 7.7 6.2 10 10','C 6.6 8.3 8.3 10.3','L±0.3','L±0.5','（105℃/120Hz）'])
nichicon('UCZ',(2,3),'tan lc esr esr_cold esr_aged ripple',lambda r:('CL','CS') if r['D']<=10 else ('NJ','NS'),mount='smd',tech=AL,revision=r'Jun\. 2024',esr_unit=1e3,cold=('esr_100kHz_m40C_mohm','100 kHz, -40 °C'),kind='aluminium electrolytic can, surface mount, low ESR, 125 °C',can=lambda r:(NCH_SEAT[r['D']],*((.5,.5) if r['D'] in (8,10) else (.3,.3) if r['D']<8 else (1.,1.))),
         at=125,temp=(-40,125),leak_rule="after 2 minutes' application of the rated voltage, 20 °C",tan_by_V=False,life=lambda r:(1000 if r['L']==5.8 else 2000) if r['D']==6.3 else 3000 if r['D']<=12.5 else 3500 if r['L']==16.5 else 4000,life_cond='rated voltage at 125 °C',factors=lambda r:F300(.35,.5,.64,.83,1.),
         ratio=lambda r:{40:at_V((10.,16.,25.,35.,50.,63.,80.,100.),(12,8,6,4,4,3,3,3))(r)},aged=('esr_aged','ESR after the endurance test','{:g} ohm at 100 kHz, -40 °C'),dims='p. 1 "Dimensions" of the standard type',
         expect=['Endurance time 1000hrs. 2000hrs. 3000hrs. 3500hrs. 4000hrs.','φ6.3 × 5.8L φ6.3 × 7.7L φ8 to φ12.5 φ16,18 × 16.5L φ16,18 × 21.5L'.replace(' × ','×'),'Z(–40°C) / Z(+20°C) 12 8 6 4 4 3 3 3','–40 to +125°C','C 6.6 6.6 8.3 10.3 13.6 17.1 19.1','L 5.8 7.7 10 10 13.5 16.5, 21.5 16.5, 21.5','CL (φ10 or less)','（125℃/100kHz）'])
NCH_U = dict(tech=AL,tan_by_V=False,cold=RAD_Z['cold'],at=105,kind='aluminium electrolytic, radial leads, low impedance',life_cond='DC bias plus the rated ripple current at 105 °C, the peak not above the rated voltage',dims='p. 1 "Radial Lead Type"')
U_X = ['φD+0.5max.','P±0.5','(L < 20) 1.5','2.0 P 3.5 5.0 5.0 7.5 7.5']
nichicon('UPW',(2,3,4,5),'tan lc z z_cold ripple',**NCH_U,temp=(-55,105),leak_rule="after 1 minute's application of the rated voltage, 20 °C",life=lambda r:{8:3000,10:5000,12.5:7000}.get(r['D'],8000),ratio={55:3},
         factors=steps((47,F300(.2,.3,.5,.8,1.)),(330,F300(.55,.65,.75,.85,1.)),(1000,F300(.7,.75,.8,.9,1.)),(15000,F300(.8,.85,.9,.95,1.))),expect=[*U_X[:3],'2.0 P 3.5 5.0 5.0 7.5 7.5','3000hrs. 5000hrs. 7000hrs. 8000hrs.','Z(–55˚C) / Z(+20˚C) 3 3 3 3','0.20 0.30 0.50 0.80 1.00','0.55 0.65 0.75 0.85 1.00','0.70 0.75 0.80 0.90 1.00','0.80 0.85 0.90 0.95 1.00','–55 to +105˚C'])
nichicon('UHE',(2,3,4,5,6),'tan lc z z_cold ripple',**NCH_U,temp=(-40,105),leak_rule="after 2 minutes' application of the rated voltage, 20 °C",life=lambda r:(6000 if r['V']<=10 else 7000) if r['D']<=10 else 8000 if r['V']<=10 else 10000,ratio=lambda r:{25:at_V(UU,(4,3,2,2,2,2,2,2))(r),40:at_V(UU,(8,6,4,3,3,3,3,3))(r)},
         factors=steps((27,F300(.45,.55,.7,.9,1.)),(330,F300(.6,.7,.85,.95,1.)),(1000,F300(.65,.75,.9,.98,1.)),(18000,F300(.75,.8,.95,1.,1.))),expect=[*U_X,'6.3 to 10V 6000 hours 8000 hours','16 to 100V 7000 hours 10000 hours','Z(–25˚C) / Z(+20˚C) 4 3 2 2 2 2 2 2','Z(–40˚C) / Z(+20˚C) 8 6 4 3 3 3 3 3','39 to 330 0.60 0.70 0.85 0.95 1.00','390 to 1000 0.65 0.75 0.90 0.98 1.00','1200 to 18000 0.75 0.80 0.95 1.00 1.00','–40 to +105˚C'])
nichicon('UHW',(2,3,4,5,6),'tan lc z z_cold ripple',**NCH_U,temp=(-40,105),leak_rule="after 2 minutes' application of the rated voltage, 20 °C",life=lambda r:(lambda k:(8000,9000,10000)[k] if r['V']<10 else (9000,10000,10000)[k] if r['V']<=50 else (10000,11000,12000)[k])(2 if r['D']>=10 else 0 if r['L']==11.5 else 1),ratio={25:2,40:3},
         factors=steps((33,LYTIC(.4,.7,.9,1.)),(180,f40),(560,f50),(1800,f60),(3900,f75),(15000,f85)),expect=['φD+ 0.5max.','P±0.5','(L < 20) 1.5','2.0 P 3.5 5.0 5.0 7.5 7.5','6.3V 8000 hours 9000 hours 10000 hours','10 to 50V 9000 hours 10000 hours 10000 hours','63 to 100V 10000 hours 11000 hours 12000 hours','Case size 8×11.5 8×15',
         'Z(–25˚C) / Z(+20˚C) 2 2 2 2 2 2 2 2 2','Z(–40˚C) / Z(+20˚C) 3 3 3 3 3 3 3 3 3','47 to 180 0.40 0.75 0.90 1.00','220 to 560 0.50 0.85 0.94 1.00','680 to 1800 0.60 0.87 0.95 1.00','2200 to 3900 0.75 0.90 0.95 1.00','4700 to 15000 0.85 0.95 0.98 1.00','–40 to +105˚C'])
nichicon('UVR',(2,3,4),'tan lc1 lc ripple',**NCH_U|dict(at=85,kind='aluminium electrolytic, radial leads, general purpose',life_cond='rated voltage at 85 °C'),ripple_Hz=120,temp=(-40,85),leak_rule="after 2 minutes' application of the rated voltage, 20 °C",life=2000,ratio=lambda r:{25:at_V(UU,(5,4,3,2,2,2,2,2))(r),40:at_V(UU,(12,10,8,5,4,3,3,3))(r)},
         no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',factors=steps((47,F300(.75,1.,1.35,1.57,2.)),(470,F300(.8,1.,1.23,1.34,1.5)),(22000,F300(.85,1.,1.1,1.13,1.15))),keep=lambda r:r['V']<=100,
         expect=['φD+0.5max.','P±0.5','P 3.5 5.0 5.0 7.5 7.5','voltage is applied for 2000 hours at 85°C','5 4 3 2 2 2 2 2','Z(–40˚C) / Z(+20˚C) 12 10 8 5 4 3 3 3','0.75 1.00 1.35 1.57 2.00','0.80 1.00 1.23 1.34 1.50','0.85 1.00 1.10 1.13 1.15','–40 to +85˚C (6.3V to 400V)','（85℃/120Hz）'])

# ---- Panasonic: series sheets ----
PAN = 'https://industrial.panasonic.com/cdbs/www-data/pdf/'
PANV = {'2':2.,'2R5':2.5,'4':4.,'6':6.3,'10':10.,'16':16.,'20':20.,'25':25.,'32':32.,'35':35.,'50':50.,'63':63.}
CODEV = NCHV|{'0D':2.}
PAN_ = dict(maker='Panasonic',manufacturer='Panasonic Industry',at=105,revision=r'\d\d-(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)-2\d',spec='p. 1 "Specifications"')


def panasonic_polymer(series,file,cells,life,**k):
    """SVP* (surface mount) and SEP* (radial) sheets of the OS-CON range; the row gives the size, the ripple current, the ESR, tan delta, the leakage and the number."""
    pn = rf'(?<![\w.])\d+(?:R5)?{series}\d+M\w{{0,2}}'

    def decode(r):
        v,c = re.match(rf'(\w+?){series}(\d+)M',r['pn']).groups()
        return dict(r,V=PANV[v],cap=float(c),shown=r['pn'])
    smd = series[1]=='V'
    row = rf'(?P<D>{num_}) (?P<L>{num_}) (?:[A-Z]\d+ )?'+''.join(rf'(?P<{c}>{num_}) ' for c in cells.split())+rf'(?P<pn>{pn})'
    base = dict(name=series+' (OS-CON)',file=f'pan/{file}.pdf',url=PAN+f'AAB8000/{file}.pdf',pages=(2,),row=row,part=pn,decode=decode,last=3,tech=POLY,temp=(-55,105),life=life,life_cond=SMD_LIFE,esr_unit=1.,tan_by_V=False,leak_rule='after 2 minutes, 20 °C',
                dims='p. 1 "Dimensions"',factors=lambda r:LYTIC(.05,.3,.7,1.),factors_loc='"Frequency correction factor for ripple current" after the ratings table',kind=f"conductive polymer aluminium solid {'can, surface mount' if smd else 'capacitor, radial leads'}",
                **(dict(mount='smd',can=lambda r:(NCH_SEAT[r['D']],*((.5,.5) if (r['D'],r['L'])==(8,10) else (.4,.1))),mark=', side of the black mark on the can') if smd else
                   dict(mount='radial',pitch=RAD['pitch'],longer=0.,wider=.5,anode='; L is a maximum; the longer lead is the anode')))
    k['expect'] = ['Coefficient 0.05 0.3 0.7 1','Ripple current (100 kHz / +105 ',f'105 {"℃" if series in ("SVPC","SVPT") else "°C"} {life} h, rated voltage applied','After 2 minutes',*k['expect']]
    SERIES[series] = PAN_|base|k


panasonic_polymer('SVPC','AAB8000C256','ripple esr esr300 tan lc',2000,expect=['–55 ℃ to +105 ℃','C6 6.3 5.9 6.6 6.6 7.3','E12 8.0 11.9 8.3 8.3','F12 10.0 12.6 10.3 10.3','B6 5.0 5.9 5.3 5.3','øD±0.5 L +0.1 W±0.2'],keep=lambda r:r['pn'] not in ('10SVPC330M','16SVPC150M'))
panasonic_polymer('SVPE','AAB8000C179','ripple esr esr300 tan lc',2000,expect=['–55 °C to +105 °C','C6 6.3 5.9 6.6 6.6 7.3','F12 10.0 12.6 10.3 10.3','B6 5.0 5.9 5.3 5.3','L -0.4 W±0.2'],keep=lambda r:r['pn'] not in ('2SVPE1200M','16SVPE180M'))
panasonic_polymer('SVPT','AAB8000C268','ripple esr tan lc',20000,expect=['–55 ℃ to +105 ℃','C65 6.3 6.4 6.6 6.6 7.3','E7 8.0 6.9 8.3 8.3','F12 10.0 12.6 10.3 10.3','L -0.4 W±0.2'],keep=lambda r:(r['D'],r['L'])!=(10,10),esr_cond='100 kHz to 300 kHz, 20 °C')
panasonic_polymer('SEPC','AAB8000C247','ripple esr tan lc',5000,expect=['–55 °C to +105 °C','L max. F±0.5','E7 8.0 7.0 3.5','C6 6.3 6.0 2.5','F13 10.0 13.0 5.0','B9 5.0 9.0 2.0','ESR (100 kHz to 300 kHz / +20 °C)','This series is not a recommended product. Not recommended for new design.'],esr_cond='100 kHz to 300 kHz, 20 °C',
                  notes=['Not recommended for new design: p. 1 banner "This series is not a recommended product. Not recommended for new design."'])
PAN_CAN = {(4.,5.8):('B',4.3,(1.,2.5,1.6)),(5.,5.8):('C',5.3,(1.5,2.8,1.6)),(6.3,5.8):('D',6.6,(1.8,3.2,1.6)),(6.3,7.7):('D8',6.6,(1.8,3.2,1.6)),(8.,6.2):('E',8.3,(2.2,4.,1.6)),(8.,10.2):('F',8.3,(3.1,4.,2.)),(10.,10.2):('G',10.3,(4.6,4.1,2.)),
           (12.5,13.5):('H13',13.5,(3.9,6.2,2.)),(16.,16.5):('J16',17.,(6.,6.9,2.5)),(18.,16.5):('K16',19.,(6.,7.9,2.5))}
PAN_LAND = ['F (ø8x10.2L) 3.1 4.0 2.0','G (ø10x10.2L) 4.6 4.1 2.0','E (ø8x6.2L) 2.2 4.0 1.6']
PAN_SMD = PAN_|dict(mount='smd',can=lambda r:(PAN_CAN[r['D'],r['L']][1],*((.5,.5) if r['D']>10 else (.3,.3))),land=lambda r:PAN_CAN[r['D'],r['L']][2],land_loc='"Table of board land size", standard products',dims='p. 1 "Dimensions"',mark=', side of the black mark on the can',tan_by_V=False,
                    factors_loc='p. 1 "Frequency correction factor for ripple current"')


def pan_number(series):
    """The number codes voltage and capacitance: 'EEETG1A221UP' -> 10 V, 220 uF; short form 'EEEFPA221XAP' -> A is 1A."""
    def decode(r):
        m = re.match(rf'EE\w{series}(0J|1[ACEVHJK]|2A|[JACEVHK])([\dR]{{3}})',r['pn'])
        v = m[1] if len(m[1])==2 else ('0' if m[1]=='J' else '1')+m[1]
        return dict(r,V=CODEV[v],cap=code(m[2]),shown=r['pn'],variants=[r['pn2']+' (vibration-proof)'] if 'pn2' in r else None)
    return decode


num3 = r'[\d.]+'
SERIES['TG'] = PAN_SMD|dict(name='TG',file='pan/ABA0000C1187.pdf',url=PAN+'RDE0000/ABA0000C1187.pdf',pages=(4,5,6,7,8,9),part=r'EE[EV]TG\d[A-Z][\dR]{3}\w{1,2}',row=rf'(?P<D>{num3}) (?P<L>{num3}) \(?[A-Z]\d*\)? (?P<ripple>\d+) (?P<esr>{num3}) (?P<tan>0\.\d+) (?P<pn>EE[EV]TG\d[A-Z][\dR]{{3}}\w{{1,2}})',
    decode=pan_number('TG'),tech=AL,kind='aluminium electrolytic can, surface mount, low ESR, 125 °C',at=125,temp=(-40,125),esr_unit=1e3,leak=(.01,0.),leak_rule='I <= 0.01 CV, after 2 minutes',life=lambda r:1000 if r['L']==6.2 else 2000,life_cond='rated voltage at 125 °C',factors=lambda r:LYTIC(.65,.85,.95,1.),
    ratio=lambda r:{25:3 if r['V']==10 else 2,40:at_V((10.,16.,25.,35.,50.,63.,80.,100.),(6,4,4,3,3,3,3,3))(r)},expect=['I ≤ 0.01 CV（μA） After 2 minutes','Correction factor 0.65 0.85 0.95 1.00','1000 hours (ø8×6.2), 2000 hours (ø8×10.2 ≤)','Z (–25 °C) / Z (+20 °C) 3 2 2 2 2 2 2 2','Z (–40 °C) / Z (+20 °C) 6 4 4 3 3 3 3 3',
            'F 8.0 10.2±0.3 8.3 10.0 max.','G 10.0 10.2±0.3 10.3 12.0 max.','H13 12.5 13.5±0.5 13.5','J16 16.0 16.5±0.5 17.0','K16 18.0 16.5±0.5 19.0','H13 (ø12.5) 3.9 6.2 2.0','J16 (ø16) 6.0 6.9 2.5',*PAN_LAND,'–40 °C to +125 °C'])
SERIES['FP'] = PAN_SMD|dict(name='FP',file='pan/ABA0000C1184.pdf',url=PAN+'RDE0000/ABA0000C1184.pdf',pages=(4,5,6,7,8,9),part=r'(?<!\w )EEEFP\w+A[RP]\b',row=rf'(?P<D>{num3}) (?P<L>{num3}) (?:{num3}|ー) \(?[A-Z]\d*\)? (?P<ripple>\d+) (?P<esr>{num3}) (?P<tan>0\.\d+) (?P<pn>EEEFP\w+A[RP])(?: (?P<pn2>EEEFP\w+AV))?',
    decode=pan_number('FP'),tech=AL,kind='aluminium electrolytic can, surface mount, low ESR',temp=(-55,105),esr_unit=1e3,leak=(.01,3.),leak_rule='I <= 0.01 CV or 3 uA, whichever is greater, 2 minutes after reaching the rated voltage, 20 °C',life=2000,life_cond=SMD_LIFE,factors=steps((470,LYTIC(.65,.85,.95,1.)),(1800,LYTIC(.7,.9,.95,1.))),
    ratio=lambda r:{25:2,40:3,55:4 if r['V']<=16 else 3},expect=['I ≤ 0.01 CV or 3 (μA), whichever is greater, 2 minutes after reaching rated voltage','10 to 470 0.65 0.85 0.95 1.00','560 to 1800 0.70 0.90 0.95 1.00','2000 hours at +105 °C','Z (–25 °C) / Z (+20 °C) 2 2 2 2 2 2','Z (–40 °C) / Z (+20 °C) 3 3 3 3 3 3','Z (–55 °C) / Z (+20 °C) 4 4 4 3 3 3',
            'F 8.0 10.2±0.3 8.3 10.0 max.','G 10.0 10.2±0.3 10.3 12.0 max.','D8 (ø6.3x7.7L) 1.8 3.2 1.6','D (ø6.3) 1.8 3.2 1.6',*PAN_LAND,'–55 °C to +105 °C'])
SERIES['ZT'] = PAN_SMD|dict(name='ZT',file='pan/ast-ind-139043.pdf',url='https://industrial.panasonic.com/cdbs/www-data/pdf/RDD0000/ast-ind-139043.pdf',pages=(2,),part=r'EEHZT\d[A-Z]\d{3}P',row=rf'(?<![\d.])(?P<cap>\d+) (?P<D>{num3}) (?P<L>{num3}) {num3} [FG] (?P<ripple>\d+) (?P<ripple_135>\d+) (?P<esr>{num3}) (?P<tan>0\.\d+) (?P<pn>EEHZT\d[A-Z]\d{{3}}P) (?P<pn2>EEHZT\d[A-Z]\d{{3}}V)',
    decode=pan_number('ZT'),tech=HYB,kind='conductive polymer hybrid aluminium electrolytic can, surface mount',at=125,more_ripple={'ripple_135':(100000,135)},temp=(-55,135),esr_unit=1.,leak=(.01,0.),leak_rule='I <= 0.01 CV, 2 minutes after reaching the rated voltage, 20 °C',life=4000,
    life_cond='DC bias plus the rated ripple current at 125 °C or 135 °C, the peak not above the rated voltage',surge=lambda r:round(1.25*r['V'],2),surge_cond='1.25 x rated voltage, 15 to 35 °C',surge_method='computed',factors=steps((46.9,LYTIC(.1,.3,.6,1.)),(149,LYTIC(.15,.4,.7,1.)),(999,LYTIC(.15,.45,.75,1.))),
    factors_loc='"Frequency correction factor for ripple current" after the ratings table',expect=['+125 °C ± 2 °C, 4000 h','+135 °C ± 2 °C, 4000 h','I ≤ 0.01 CV (μA), 2 minutes after reaching rated voltage','Rated voltage×1.25 (15 °C to 35 °C)'.replace(' × ','×'),'F 8.0 10.2±0.3 8.3','G 10.0 10.2±0.3 10.3',
            'C < 47 μF 0.10 0.10 0.15 0.20','47 μF ≤ C < 150 μF 0.15 0.20 0.25 0.30','C < 47 μF 0.30 0.40 0.45 0.50','47 μF ≤ C < 150 μF 0.40 0.45 0.55 0.60','150 μF ≤ C 0.45 0.50 0.60 0.65','C < 47 μF 0.60 0.65 0.70 0.75','47 μF ≤ C < 150 μF 0.70 0.75 0.80 0.80','150 μF ≤ C 0.75 0.80 0.85 0.85','150 μF ≤ C 0.15 0.25 0.25 0.30','–55 °C to +135 °C'])
FMF = freq(60,120,1000,10000,100000)
for name,file,facts,x in (('FM','ABA0000C1018',((33,FMF(.45,.55,.75,.9,1.)),(330,FMF(.6,.7,.85,.95,1.)),(1000,FMF(.65,.75,.9,.98,1.)),(6800,FMF(.75,.8,.95,1.,1.))),['2.2 to 33 0.45 0.55 0.75 0.90 1.00','1200 to 6800 0.75 0.80 0.95 1.00 1.00','(tan δ) 0.22 0.19 0.16 0.14 0.12 0.10']),
                          ('FS','ABA0000C1255',((33,FMF(.45,.55,.75,.9,1.)),(330,FMF(.6,.7,.85,.95,1.)),(1000,FMF(.65,.75,.9,.98,1.)),(10000,FMF(.75,.8,.95,1.,1.))),['27 to 33 0.45 0.55 0.75 0.90 1.00','1200 to 10000 0.75 0.80 0.95 1.00 1.00','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08 0.08'])):
    pn = rf'EEU{name}\d[A-Z][\dR]{{3}}[A-Z]{{0,2}}'
    SERIES[name] = PAN_|dict(name=name+' (type A)',notes=['P. 1: "This Series is no longer available for purchase in the country of Japan."'] if name=='FM' else [],file=f'pan/{file}.pdf',url=PAN+f'RDF0000/{file}.pdf',pages=(2,3,4,5,6),part=pn,row=rf'(?P<D>{num3}) (?P<L>{num3}) (?P<ripple>\d+) (?P<z>0\.\d+) (?P<life>\d+) 0\.\d (?P<F>{num3}) (?:\S+ ){{0,2}}?(?P<pn>{pn})',decode=pan_number(name),tech=AL,
        kind='aluminium electrolytic, radial leads, low impedance',temp=(-40,105),mount='radial',pitch=lambda r:r['F'],longer=lambda r:1.5 if r['L']<=16 else 2.,wider=.5,anode='; the longer lead is the anode',dims='p. 1 "Dimensions"',leak=(.01,0.),leak_rule='I <= 0.01 CV, 2 minutes after reaching the rated voltage, 20 °C',
        tan=at_V(V9,(.22,.19,.16,.14,.12,.1,.09,.08,.08)),tan_top=999,tan_rule='For capacitance value >= 1000 uF, add 0.02 per every 1000 uF',life_cond='rated voltage with the rated ripple current at 105 °C',factors=steps(*facts),factors_loc='p. 1 "Frequency correction factor for ripple current"',
        expect=['I ≤ 0.01 CV (μA)','47 to 330 0.60 0.70 0.85 0.95 1.00','390 to 1000 0.65 0.75 0.90 0.98 1.00','add 0.02 per every 1000 μF','L ≤ 16：L±1.5','L ≥ 20：L±2.0','F±0.5','øD±0.5','–40 °C to +105 °C',*x])


def sp_cap(series,file,url,last_C,life,**k):
    """Chip sheets of the SP-Cap range; the row gives the size, the ripple current at 45 °C, the ESR and the number (its code gives voltage and capacitance)."""
    pn = rf'EEF{series}0[DEGJ]\d{{3}}\w{{1,2}}'

    def decode(r):
        m = re.match(rf'EEF{series}(0[DEGJ])(\d{{3}})',r['pn'])
        return dict(r,V=CODEV[m[1]],cap=code(m[2]),D=r['W'],shown=r['pn'])
    num = r'\d+(?:\.\d+)?'
    SERIES[series] = PAN_|dict(name=series+' (SP-Cap)',file=f'pan/{file}.pdf',url=PAN+url,pages=(2,),last=2,part=pn,row=rf'(?P<L>{num}) (?P<W>{num}) (?P<H>{num}) (?P<ripple>{num}) (?P<esr>{num}) (?P<pn>{pn})',decode=decode,tech=POLY,kind='conductive polymer aluminium chip',
        mount='chip',chip='2917 (7343 metric)',chip_tol=(.2,.2,.1),terminals='terminals 2.4 mm wide, 1.3 mm long',at=45,ripple_at={85:.7,last_C:.25},ripple_at_loc='p. 2 "Temperature coefficient of ripple current"',esr_unit=1.,tan_by_V=False,temp=(-55,last_C),
        leak=(.1,0.),leak_rule='I = 0.1 CV after 2 minutes, 20 °C',surge=lambda r:sig(1.25*r['V']),surge_cond='1.25 x rated voltage, 15 to 35 °C',surge_method='computed',life=life,**k)


sp_cap('CX','ABE0000C49','ABE0000/ABE0000C49.pdf',105,2000,tan=.06,mark=', end of the polarity bar',life_cond='rated voltage at 105 °C',
       expect=['+105 °C 2000 h, rated voltage applied','≤ 0.06 (120 Hz','I ≤ 0.1 CV(μA) [2.0 V to 6.3 V, 2 min]','Rated voltage×1.25 [2.0 V to 16 V]','CX 7.3 4.3 2.4 1.9 1.3','2.0 V to 6.3 V Coefficient 1.0 0.7 0.25','Ripple current (100 kHz / +45 °C)','2 to 6.3 V : On sale'])
sp_cap('KX','ast-ind-217184','ABE0000/ast-ind-217184.pdf',125,5500,tan=.1,mark=', end of the + mark',rated_cond='rated voltage, up to 105 °C',derated={2.:1.6,2.5:2.,4.:3.2,6.3:5.},derated_cond='category voltage at 125 °C',life_cond='category voltage at 125 °C',
       expect=['+125 °C 5500 h, category voltage applied','≤ 0.1 (120 Hz','I ≤ 0.1 CV (μA) 2 minutes','Rated voltage×1.25 (15 °C to 35 °C)','Category voltage range 1.6 V, 2.0 V, 3.2 V, 5.0 V','2.0 V to 6.3 V Coefficient 1.0 0.7 0.25','Ripple current (100 kHz / +45 °C)'])


# ---- Vishay BCcomponents: order codes in the table, typical impedance curves for some ratings ----
VIF = lambda *k:dict(zip((100,300,1000,3000,10000,30000,100000),k))
VI_ = dict(maker='Vishay',manufacturer='Vishay BCcomponents',at=105,small_Hz=100,esr_unit=1.,tech=AL,tan_by_V=False,temp=(-55,105),leak=(.01,0.),ratio=None)
MF = {'MF1':VIF(.7,.8,.88,.92,.96,.99,1.),'MF2':VIF(.83,.9,.95,.98,.99,1.,1.),'MF3':VIF(.63,.72,.8,.88,.92,.98,1.),'MF4':VIF(.69,.79,.87,.92,.96,.99,1.),
      'MF5':VIF(.5,.61,.72,.81,.88,.94,1.),'MF6':VIF(.6,.71,.8,.88,.93,.96,1.),'MF7':VIF(.35,.51,.66,.76,.85,.92,1.),'MF8':VIF(.5,.64,.74,.83,.9,.95,1.)}
RVI_V = {'4':10.,'5':16.,'6':25.,'0':35.,'1':50.,'8':63.,'9':100.}


def rvi(r):
    """The digit after the packaging digit gives the voltage: 5 4 391 is 390 uF, 10 V; 18 mm cans carry 9, the voltage digit, the capacitance and the packaging digit."""
    r['cap'] = float(str(r['cap']).replace(' ',''))
    c = r['code']
    return dict(r,V=RVI_V[c[1]],pn=f'MAL2136{c}E3',shown=f'MAL2136{c}E3',variants=[f"MAL2136{r['cut']}E3 (cut leads)"]+([f"MAL2136{r['taped']}E3 (taped)"] if 'taped' in r else []))


def by_leakage(r):
    """The voltage comes from a digit of the order code; the printed leakage current, 0.01 CV, has to agree."""
    if abs(r['lc']-.01*r['cap']*r['V'])>max(1.,.06*r['lc']):
        raise ValueError(f"{r['pn']}: {r['lc']:g} uA is not 0.01 x {r['cap']:g} uF x {r['V']:g} V")
    return r


RVI_LIFE = {(10,12):4000,(10,16):6000,(10,20):6000,(12.5,20):7000,(12.5,25):8000,(16,20):7000,(18,20):7000}
SERIES['136RVI'] = VI_|dict(name='136 RVI',file='l/vis-136RVI.pdf',url=LCSC+'fa9a28446bf419aa49ee2502ebe9cb46.pdf',kind='aluminium electrolytic, radial leads, very low impedance',mount='radial',revision='16-Mar-2021',pages=(4,5,6),
    part=r'\d{5}E3 \d{5}E3',row=rf'(?P<cap>10 000|\d+) (?P<D>{num_}) x (?P<L>{num_}) (?P<ripple>\d+) (?P<lc>\d+) (?P<tan>0\.\d+) (?P<z>\d+) (?P<z_cold>\d+) (?P<cap_code>MF\d) (?P<size>\d{{5}})E3 (?P<V_code>\d{{5}})E3 (?:-|(?P<pn>\d{{5}})E3)',
    decode=lambda r:by_leakage(rvi({k:v for k,v in r.items() if k not in ('size','V_code','pn')}|dict(code=r['size'],cut=r['V_code'],**({'taped':r['pn']} if 'pn' in r else {})))),
    cold=('impedance_100kHz_m10C_mohm','100 kHz, -10 °C'),table='Table 2',spec='p. 6 "Additional electrical data" and p. 1',surge=lambda r:sig(1.15*r['V']),surge_cond='1.15 x rated voltage',surge_method='computed',esl=lambda r:16. if r['D']==10 else 18.,esl_said=('20 °C, for this can diameter','p. 6 "Additional electrical data"'),
    leak_rule="after 2 minutes at the rated voltage, 20 °C",life=lambda r:3000 if r['L']<=20 else 5000,life_cond='rated voltage at 105 °C',life_loc='p. 9 Table 3',factors=lambda r:MF[r['cap_code']],factors_loc='p. 10 Table 4',pitch=lambda r:5. if r['D']<=12.5 else 7.5,longer=lambda r:1.5 if r['L']<20 else 2. if r['L']<30 else 2.5,wider=.5,dims='p. 3 Table 1',
    notes=[lambda r:f"Useful life at 105 °C with the rated ripple current: {RVI_LIFE.get((r['D'],r['L']),10000)} h (p. 9 Table 3)."],curves='the sheet gives typical curves of impedance over frequency for other ratings only (p. 8 and 9).',
    z_figs=[(8,'Fig. 10',(440,200),(10,1e5,.01,100),[(470,16,10,16),(680,10,10,16),(1000,10,10,20),(2200,10,12.5,25),(10000,10,18,35),(4700,16,16,35)]),
            (8,'Fig. 11',(170,470),(10,1e5,.01,100),[(220,25,10,12),(220,35,10,16),(330,35,10,20),(470,25,10,20),(470,35,12.5,20),(1000,25,12.5,25),(1200,35,16,25),(2200,35,16,35),(3300,25,16,35)]),
            (8,'Fig. 12',(440,470),(10,1e5,.01,100),[(100,50,10,12),(680,50,16,20),(470,50,12.5,25),(1000,50,16,31),(2200,50,18,35)]),
            (9,'Fig. 13',(300,200),(10,1e5,.01,100),[(47,63,10,12),(68,63,10,16),(100,63,10,20),(220,63,12.5,20),(270,63,12.5,25),(470,63,16,25),(680,63,16,31)])],
    expect=['Us ≤ 1.15 x UR','Typ. 16 nH','Typ. 18 nH','-55 °C to +105 °C','10 x 12 14 0.6 10.5 13.5 5.0 ± 0.5','16 x 31 20 0.8 16.5 33.5 7.5 ± 0.5','18 x 35 22 0.8 18.5 37.5 7.5 ± 0.5','10 x 20 16 3000 6 000','12.5 x 25 18 5000 8000','18 x 20 1820 3000 7000',
            'MF1 0.70 0.80 0.88 0.92 0.96 0.99 1.00','MF2 0.83 0.90 0.95 0.98 0.99 1.00 1.00','MF3 0.63 0.72 0.80 0.88 0.92 0.98 1.00','MF4 0.69 0.79 0.87 0.92 0.96 0.99 1.00','MF5 0.50 0.61 0.72 0.81 0.88 0.94 1.00','MF6 0.60 0.71 0.80 0.88 0.93 0.96 1.00','MF7 0.35 0.51 0.66 0.76 0.85 0.92 1.00','MF8 0.50 0.64 0.74 0.83 0.90 0.95 1.00'])

CRZ_V = {'3':6.3,'4':10.,'5':16.,'6':25.,'0':35.,'1':50.,'8':63.,'7':80.,'9':100.}
CRZ_H = {(8,10):(8.5,10.5),(10,10):(10.5,10.5),(10,12):(10.5,12.5),(10,14):(10.5,14.3),(12.5,13):(12.9,14.),(12.5,16):(12.9,16.5),(16,16):(16.6,17.5),(16,21):(16.6,22.),(18,16):(19.,17.5),(18,21):(19.,22.)}
CRZ_LAND = {8:(3.,4.4,2.5),10:(4.,4.4,2.5),16:(4.7,7.8,9.6),18:(4.7,8.8,9.6)}
CRZ_LIFE = {'L1':(2000,2500),'L2':(2000,3000),'L3':(3000,5000),'L4':(5000,6000),'L5':(6500,7500),'L6':(8000,10000)}


def crz(r):
    a,b = r['size'],r['pn']           # code for the standard and for the JEDEC reflow profile, '-' where there is none
    c = b if b!='-' else a
    pn = f'MAL2150{c}'
    return by_leakage(dict(r,cap=float(str(r['cap']).replace(' ','')),V=CRZ_V[c[2]],pn=pn,shown=pn,cap_code=r['cap_code'],**({'variants':[f'MAL2150{a} (for the standard reflow profile)']} if a!='-' and b!='-' else {'variants':None})))


SERIES['150CRZ'] = VI_|dict(name='150 CRZ',file='l/vis-150CRZ.pdf',url=LCSC+'e15752b2416475a842ded48bb32e9eb9.pdf',kind='aluminium electrolytic can, surface mount, very low impedance',mount='smd',revision='12-Dec-16',pages=(7,8,9),
    part=r'9\d{4}E3 -|- 9\d{4}E3|9\d{4}E3 9\d{4}E3',row=rf'(?P<cap>10 000|{num_}) (?P<D>{num_}) x {num_} x (?P<L>\d+) (?P<ripple>\d+) (?P<lc>\d+) (?P<tan>0\.\d+) (?P<z>0\.\d+) (?P<z_cold>\d\.\d+) (?P<cap_code>L\d) (?P<size>-|\d{{5}}E3) (?P<pn>-|\d{{5}}E3)',decode=crz,
    esr_unit=1e3,cold=('impedance_100kHz_m40C_mohm','100 kHz, -40 °C'),table='Table 6',spec='p. 9 Table 7 and p. 1',temp=lambda r:(-55 if r['V']<=63 else -40,105),surge=lambda r:sig(1.1*r['V']),surge_cond='1.1 x rated voltage, for short periods',surge_method='computed',
    esl=lambda r:6. if r['D']==8 else 8. if r['D']==10 else 11.,esl_said=('20 °C, for this can diameter','p. 9 Table 7'),leak_rule="after 2 minutes at the rated voltage, 20 °C",life=lambda r:CRZ_LIFE[r['cap_code']][0],life_cond='rated voltage at 105 °C',life_loc='p. 11 Table 8',
    factors=lambda r:VIF(.7 if r['V']<=25 else .65 if r['V']==35 else .6,.8 if r['V']<=35 else .75,.85,.93,.95,.97,1.),factors_loc='p. 12 Table 9',dims='p. 3 Table 1',can=lambda r:(CRZ_H[r['D'],r['L']][0],None,sig(CRZ_H[r['D'],r['L']][1]-r['L'])),mark=', side of the black mark on the can',land=lambda r:CRZ_LAND.get(r['D']),no_land='p. 4 Table 3 gives four lands for the four pins of this can, not stored',land_loc='p. 4 Table 3',
    notes=[lambda r:f"Useful life at 105 °C with the rated ripple current: {CRZ_LIFE[r['cap_code']][1]} h (p. 11 Table 8).",lambda r:'The 12.5 mm can stands on four pins; p. 4 Table 3 gives its four lands.' if r['D']==12.5 else 'The can stands on six pins; the land pattern has one wide land per side (p. 4 Fig. 3).' if r['D']>=16 else '',
           lambda r:'Fig. 14 on p. 11 draws the typical impedance of this rating at 100 kHz above the limit of the table (about 0.9 ohm against 0.8 ohm); the curve is left out.' if r['V']==100 and r['cap'] in (4.7,10,22,33) else ''],curves='no curve of impedance over frequency is stored for this part.',keep=lambda r:not (r['D']==12.5 and '215097' in r['pn']),
    z_figs=[(11,'Fig. 12',(150,150),(10,1e5,.01,100),[(220,25,8,10),(330,25,10,10),(470,25,10,14),(680,25,12.5,13),(1000,25,12.5,16),(1500,25,16,16),(3300,25,18,21)]),
            (11,'Fig. 13',(450,150),(10,1e5,.01,1000),[(47,63,8,10),(68,63,10,10),(100,63,10,14),(150,63,12.5,13),(220,63,12.5,16),(330,63,16,16),(680,63,18,21)])],
    expect=['Typ. 6 nH','Typ. 8 nH','Typ. 11 nH','6.3 V to 63 V: -55 °C to +105 °C','80 V to 100 V: -40 °C to +105 °C','L1 2000 2500 125 000','L2 2000 3000','L3 3000 5000','L4 5000 6000','L5 6500 7500','L6 8000 10 000','25 0.70 0.80 0.85 0.93 0.95 0.97 1.00','35 0.65 0.80 0.85','50 0.60 0.75 0.85','100 0.60 0.75 0.85 0.93 0.95 0.97 1.00',
            '8 x 8 x 10 0810 8.5 8.5 10.5','10 x 10 x 14 1014 10.5 10.5 14.3','12.5 x 12.5 x 13 1213 12.9 12.9 14.0','16 x 16 x 21 1621 16.6 16.6 22.0','18 x 18 x 16 1816 19.0 19.0 17.5','0810 4.4 2.5 3.0','1010 4.4 2.5 4.0','1616 7.8 9.6 4.7','1821 8.8 9.6 4.7'])

CTI_LIFE = {'L1':(1000,1500),'L2':(1500,2000),'L3':(2000,2500),'L4':(2500,3000),'L5':(3000,4000),'L6':(4000,5000),'L7':(5000,6000)}
CTI_F = lambda *k:dict(zip((50,100,300,1000,3000,10000,30000,100000),(*k,.9,.95,.97,1.)))


def cti(r):
    pn = f"MAL2146{r['pn']}"
    return by_leakage(dict(r,cap=float(r['cap']),V=CRZ_V[r['pn'][2]],pn=pn,shown=pn))


SERIES['146CTI'] = VI_|dict(name='146 CTI',file='l/vis-146CTI.pdf',url=LCSC+'98e7925fda75993f74108769c25ed89b.pdf',kind='aluminium electrolytic can, surface mount, low impedance, 125 °C',mount='smd',at=125,temp=(-55,125),revision='05-Dec-16',pages=(6,7),
    part=r'99\d{3}E3(?!0)',row=rf'(?P<cap>\d+) (?P<D>{num_}) x {num_} x (?P<L>\d+) (?P<ripple>\d+) (?P<lc>\d+) (?P<tan>0\.\d+) (?P<z>\d\.\d+) (?P<z_cold>\d\.\d+) (?P<cap_code>L\d) (?P<pn>\d{{5}}E3)',decode=cti,
    esr_unit=1e3,cold=('impedance_100kHz_m40C_mohm','100 kHz, -40 °C'),table='Table 5',spec='p. 7 Table 6 and p. 1',surge=lambda r:sig(1.15*r['V']),surge_cond='1.15 x rated voltage, for short periods',surge_method='computed',
    esl=lambda r:6. if r['D']==8 else 8. if r['D']==10 else 11.,esl_said=('20 °C, for this can diameter','p. 7 Table 6'),leak_rule="after 2 minutes at the rated voltage, 20 °C",life=lambda r:CTI_LIFE[r['cap_code']][0],life_cond='rated voltage at 125 °C',life_loc='p. 9 Table 7',
    factors=lambda r:CTI_F(.6,.7,.8,.85) if r['V']<=25 else CTI_F(.45,.65,.8,.85) if r['V']==35 else CTI_F(.4,.6,.75,.82),factors_loc='p. 10 Table 8',dims='p. 3 Table 1',can=SERIES['150CRZ']['can'],mark=SERIES['150CRZ']['mark'],land=SERIES['150CRZ']['land'],no_land=SERIES['150CRZ']['no_land'],land_loc='p. 4 Table 3',
    notes=[lambda r:f"Useful life at 125 °C with the rated ripple current: {CTI_LIFE[r['cap_code']][1]} h (p. 9 Table 7).",SERIES['150CRZ']['notes'][1],
           lambda r:'Fig. 10 on p. 8 draws this rating with 0.30 ohm at 100 kHz, above the 0.23 ohm of the table; the curve is left out.' if (r['cap'],r['V'],r['L'])==(220,100,21) else ''],curves='the sheet gives typical curves of impedance over frequency for other ratings only (p. 8).',
    z_figs=[(8,'Fig. 8',(450,400),(10,1e5,.01,100),[(220,25,10,10),(330,25,10,12),(470,25,12.5,13),(680,25,12.5,16),(1500,25,16,16),(2700,25,18,21)]),
            (8,'Fig. 9',(180,610),(10,1e5,.01,1000),[(68,63,10,10),(100,63,10,12),(150,63,12.5,13),(220,63,12.5,16),(470,63,16,16),(1000,63,18,21)]),
            (8,'Fig. 10',(450,610),(10,1e5,.1,10000),[(10,100,10,10),(47,100,10,12),(68,100,12.5,13),(100,100,12.5,16),(150,100,16,16),(220,100,16,None),(330,100,18,21)])],
    expect=['Typ. 6 nH','Typ. 8 nH','Typ. 11 nH','Category temperature range -55 °C to +125 °C','L1 1000 1500','L2 1500 2000','L3 2000 2500','L4 2500 3000','L5 3000 4000','L6 4000 5000','L7 5000 6000','25 0.60 0.70 0.80 0.85 0.90 0.95 0.97 1.00','35 0.45 0.65 0.80 0.85 0.90 0.95 0.97 1.00','50 0.40 0.60 0.75 0.82 0.90 0.95 0.97 1.00','100 0.40 0.60 0.75 0.82 0.90 0.95 0.97 1.00',
            '8 x 8 x 10 0810 8.5 8.5 10.5','12.5 x 12.5 x 13 1213 12.9 12.9 14.0','16 x 16 x 21 1621 16.6 16.6 22.0','18 x 18 x 16 1816 19.0 19.0 17.5','0810 4.4 2.5 3.0','1010 4.4 2.5 4.0','1616 7.8 9.6 4.7','1821 8.8 9.6 4.7'])

# ---- more Lelon sheets, read by their ruled cells ----
F6 = freq(60,120,500,1000,10000,100000)
RXK_V = (6.3,10.,16.,25.,35.,50.,63.)
SERIES['RXK'] = LEL_R|dict(name='RXK',file='l/lel-RXK.pdf',url=LCSC+'ea2c230dca84f77eb7a234fcd83c6c66.pdf',temp=(-55,105),decode=lelon('RXK','BK',lel_radial),kind='aluminium electrolytic, radial leads, low ESR',
    ruled=[dict(page=p,top=148,end=735 if p<4 else 505,V=V,cols=dict(cap=66,size=108+153.1*i,z=140+153.1*i,z_cold=168+153.1*i,ripple=222+153.1*i)) for p,vs in ((2,RXK_V[:3]),(3,RXK_V[3:6]),(4,RXK_V[6:])) for i,V in enumerate(vs)],
    tan=at_V(RXK_V,(.22,.19,.16,.14,.12,.1,.09)),life=lambda r:2000 if r['D']<=6.3 else {8:3000,10:4000}.get(r['D'],5000),ratio=lambda r:{55:4 if r['V']<=10 else 3},factors=steps((33,F6(.4,.55,.65,.8,.9,1.)),(330,F6(.6,.7,.8,.9,.95,1.)),(1000,F6(.65,.8,.85,.98,1.,1.)),(15000,F6(.8,.9,.95,.98,1.,1.))),
    expect=[*LEL_RX,'Tanδ (max.) 0.22 0.19 0.16 0.14 0.12 0.10 0.09','Z(-55℃) / Z(+20℃) 4 4 3 3 3 3 3','2000 Hrs for φD ≦ 6.3 mm; 3000 Hrs for φD = 8 mm;','4000 Hrs for φD = 10 mm;','5000 Hrs for φD ≧ 12.5 mm','≦ 33 0.40 0.55 0.65 0.80 0.90 1.00','39 ~ 330 0.60 0.70 0.80 0.90 0.95 1.00','390 ~ 1000 0.65 0.80 0.85 0.98 1.00 1.00','1200 ≦ 0.80 0.90 0.95 0.98 1.00 1.00','-55℃ ~ +105℃'])


ORK_V = {2.9:(2.5,'0E'),4.6:(4.,'0G'),7.2:(6.3,'0J'),12.9:(10.,'1A'),18.:(16.,'1C'),23.:(20.,'1D'),29.:(25.,'1E'),40.:(35.,'1V')}          # by the surge voltage


def ork(r):
    V,c = ORK_V[r['surge']]
    return dict(r,V=V,pn=f"ORK{cap_code(r['cap'])}M{c}BK-{int(r['D']):02d}{int(r['L']):02d}")


SERIES['OCRK'] = LEL|dict(name='OCRK',file='l/lel-ORK.pdf',url=LCSC+'e1d7ce431f4e8593f02bc4426b1861d1.pdf',tech=POLY,kind='conductive polymer aluminium solid capacitor, radial leads',mount='radial',temp=(-55,105),decode=ork,table='"Standard Ratings"',
    ruled=[dict(page=2,top=228,end=505,cols=dict(surge=110,cap=172,size=210,tan=269,lc=317,esr=390,ripple=503))],esr_unit=1.,esr_cond='100 kHz to 300 kHz, 20 °C',surge=lambda r:r['surge'],surge_cond='surge voltage',surge_loc='p. 2 "Standard Ratings"',
    leak_rule='rated voltage, after 2 minutes, 20 °C',life=5000,life_cond='rated voltage at 105 °C',factors=lambda r:LYTIC(.05,.3,.7,1.),factors_loc='p. 1 "Ripple Current and Frequency Multipliers"',pitch=lambda r:{6.3:2.5,8:3.5,10:5.}[r['D']],longer=1.,wider=.5,anode='; the longer lead is the anode',
    expect=['-55℃ ~ +105℃','Multiplier 0.05 0.3 0.7 1.0','P 2.5 3.5 5.0','α 1.0','β 0.5','Test Time 5000 Hrs','2.5V (0E) 2.9','4V (0G) 4.6','6.3V (0J) 7.2','10V (1A) 12.9','16V (1C) 18.0','20V (1D) 23.0','25V (1E) 29.0','35V (1V) 40.0'])


# ---- Jianghai Europe: single sheets of the 2026 catalogue, decimal commas, the whole order code in the row ----
JH_V = {'0D':2.,'0E':2.5,'0G':4.,'0J':6.3,'0K':8.,'1A':10.,'1C':16.,'1D':20.,'1E':25.,'1F':32.,'1V':35.,'1G':40.,'1H':50.,'1J':63.,'1K':80.,'2A':100.}
big = r'\d{1,3} \d{3}(?!\.)|(?!0)\d+(?:\.\d+)?'          # thousands are set apart by a space
JH_PITCH = {5:'20',6.3:'25',8:'35',10:'50',12.5:'50',16:'75',18:'75'}
JH_LAND = {4:(1.,2.6,1.6),5:(1.4,3.,1.6),6.3:(2.1,3.5,1.6),8:(3.,3.9,2.2),10:(4.,4.5,2.5),12.5:(5.,5.5,3.),16:(7.,6.5,3.),18:(7.,7.5,3.)}
JH_LAND_P = {6.3:(1.9,3.5,1.6),8:(3.1,4.2,2.2),10:(4.5,4.4,2.2)}


def jianghai(r):
    raw = r['pn'].replace(' ','')
    m = re.match(r'(?:EC|PC|PH)[VRP](\d[A-Z])[A-Z][A-Z0-9](?:(?<=V[TZ])[A-Z0-9])?([\dR]{3})M',raw)
    if m[1] not in JH_V:
        return None          # above 100 V
    r |= dict(V=JH_V[m[1]],cap=code(m[2]))
    for k in ('lc','ripple','ripple2'):
        if k in r:
            r[k] = float(str(r[k]).replace(' ',''))
    if raw.startswith('ECR'):
        pn = raw.replace('◊◊∆∆','LL'+JH_PITCH[r['D']])
        r['variants'] = [raw.replace('◊◊∆∆','CC'+JH_PITCH[r['D']])+' (leads cut to 4.5 mm)']
    elif '◊◊' in raw:
        pn = raw.replace('◊◊','LL')
        r['variants'] = [raw.replace('◊◊','CE')+' (leads cut to 3.5 mm)']
    else:
        pn = re.sub('V1.?E3$','V1XE3',raw).replace('W◊E3','WXE3')
        if pn!=raw:
            r['variants'] = [pn[:-3]+'GE3 (vibration improved design)']
    if 'esr120' in r:          # the ESR at 120 Hz must be tan/(2 pi f C), up to the rounding of the printed value
        ohm = r['tan']/(2*math.pi*120*r['cap']*1e-6)
        printed = r['esr120']/(1e3 if raw[5:8] in ('VZL','VZS') else 1.)
        if abs(printed-ohm)>max(.2*ohm,.1 if raw[5:7]=='VT' else 0.):
            raise ValueError(f"{raw}: ESR {printed:g} ohm and tan {r['tan']:g} at 120 Hz do not fit {r['cap']:g} uF")
    if raw.startswith('EC') and int(re.search(r'(\d\d)\d\d(?:V1.*)?$',raw)[1])!=int(r['D']):
        raise ValueError(f"{raw}: diameter {r['D']:g} printed")
    return dict(r,pn=pn,shown=raw)


def jh(key,file,cols,pages,**k):
    """Entry of one sheet; cols: the names of the numbers between capacitance and size, from left to right."""
    kinds = dict(esr120=num_,z=num_+'|-',z_cold=num_,esr=num_,tan=r'0\.\d+',lc=big,ripple=big,ripple2=big)
    row = ' '.join(rf'(?P<{c}>{kinds[c]})' for c in cols.split())+rf' (?P<D>{num_}) ?x ?(?P<L>{num_}) ?'
    name = file.split('_',1)[1].replace('_',' ')
    part = r'(?:EC|PC|PH)[VRP][0-9O][A-Z][A-Z0-9]{2,3}[\dRI]{3}\w'
    SERIES[key] = dict(maker='Jianghai',comma=True,name=f"{file[:2]} {name.split()[0]}",file=f'jh/{file}.pdf',url=f'https://jianghai-europe.com/wp-content/uploads/JE26_{file}.pdf',revision=r'v2026\.\d',pages=pages,part=part,
        row=row+r'(?P<pn>(?:EC|PC|PH)[VRP]\d[A-Z][A-Z0-9]{2,3}[\dR]{3}M(?:[^\sx]*E3|0[68]\d\dV1 E3|1\d\d\dV1 E3|[^\s]*? ?\d{4}))(?!\S)',decode=jianghai,spec='p. 2 "Characteristics"',factors_loc='p. 2 "Multiplier for ripple current"',life_loc='p. 2 lifetime table',ratio_at='120 Hz')|k


JH_SMD = dict(mount='smd',tech=AL,temp=(-55,105),at=105,leak_rule='after 2 minutes, 20 °C',life_cond='rated voltage at 105 °C, no ripple current',surge=at_V((6.3,10.,16.,25.,35.,50.,63.,80.,100.),(7.3,11.5,18.4,29.,40.,58.,73.,92.,115.)),surge_cond='surge voltage, printed in brackets below the rated voltage',
    can=lambda r:({4:4.3,5:5.3,6.3:6.6,8:8.3,10:10.3,12.5:13.,16:17.,18:19.}[r['D']],.5,.5),land=lambda r:JH_LAND[r['D']])
JH_SMD_SAYS = ['-55 ~ +105','4 1.0 2.6 1.6','6.3 2.1 3.5 1.6','8 3.0 3.9 2.2','10 4.0 4.5 2.5','12.5 5.0 5.5 3.0','16 7.0 6.5 3.0','18 7.0 7.5 3.0','0605 6.3 5.4 6.6 6.6','0810 8.0 10.2 8.3 8.3','1010 10.0 10.2 10.3 10.3','1213 12.5 13.5 13.0 13.0','1616 16.0 16.5 17.0 17.0','1816 18.0 16.5 19.0 19.0','(7.3)','(11.5)','(18.4)','(29)','(40)','(58)','(73)']
JH_9 = (6.3,10.,16.,25.,35.,50.,63.,80.,100.)
F_JH = freq(50,120,1000,10000)
jh('VTD','CD_VTD_VTD','esr120 tan lc ripple',(3,),**JH_SMD|dict(kind='aluminium electrolytic can, surface mount',ripple_Hz=120,no_esr='the sheet gives the ESR at 120 Hz only',life=2000,
    factors=lambda r:F_JH(.8,1.,1.05,1.08) if r['D']<=10 else F_JH(.8,1.,1.25,1.4) if r['cap']<1000 else F_JH(.8,1.,1.15,1.25) if r['cap']<=4700 else F_JH(.7,1.,1.05,1.08),
    ratio=lambda r:dict(zip((25,40,55),((4,8 if r['D']<=10 else 10,12 if r['D']<=10 else 10),(3,6 if r['D']<=10 else 8,8),(2,4 if r['D']<=10 else 6,6),(2,4 if r['D']<=10 else 5,4 if r['D']<=10 else 5),(2,3 if r['D']<=10 else 4,3 if r['D']<=10 else 4),(2,3,3),(2,3,3),None,(2,3,3))[JH_9.index(r['V'])])),
    dims='p. 5 "Dimensions for SMT type standard"',land_loc='p. 6 "Recommended soldering pad dimensions"',expect=[*JH_SMD_SAYS,'Ø ≤10 0.8 1 1.05 1.08','<1 000 Ø >10 0.8 1 1.25 1.40','1 000~4 700 Ø >10 0.8 1 1.15 1.25','>4 700 Ø >10 0.7 1 1.05 1.08','Lifetime 2 000h 1 000h 30sec','Ø ≤10 8 6 4 4 3 3 3 3','Ø >10 10 8 6 5 4 3 3 3','Ø ≤10 12 8 6 4 3 3 3 3']))
Z_JH = lambda r:dict(zip((25,40,55),((4,6,8),(3,4,5),(2,3,4))[JH_9.index(r['V'])] if r['V']<25 else (2,3,3)))
Z_JH_SAYS = ['Z -25°C/ +20°C 4 3 2 2 2 2 2 2 2','Z -40°C/ +20°C 6 4 3 3 3 3 3 3 3','Z -55°C/ +20°C 8 5 4 3 3 3 3 3 3']
for key,cols,pages,unit,kind,life,facts,says in (
        ('VZ2','esr120 z tan lc ripple',(3,4),1e3,'low impedance',2000,(f40,f50,f60),['1~180 0.4 0.75 0.90 1.0','220~560 0.5 0.85 0.94 1.0','≥680 0.6 0.87 0.95 1.0','Lifetime 2 000h 1 000h 30sec']),
        ('VZL','esr120 z tan lc ripple',(3,4),1.,'low impedance, long life',lambda r:3000 if r['D']==6.3 and r['L']<=6 else 5000,(f40,f50,f60),['22~180 0.40 0.75 0.90 1.0','220~560 0.50 0.85 0.94 1.0','≥680 0.60 0.87 0.95 1.0']),
        ('VZS','esr120 z tan lc ripple',(3,),1.,'low impedance, small',2000,(f40,f50,f60),['10~180 0.40 0.75 0.90 1.00','220~560 0.50 0.85 0.94 1.00','≥680 0.60 0.87 0.95 1.00','Lifetime 2 000h 1 000h 30sec'])):
    d = 5 if len(pages)==1 else 6
    jh(key,f'CD_{key}_{key}',cols,pages,**JH_SMD|dict(kind=f'aluminium electrolytic can, surface mount, {kind}',esr_unit=unit,esr120_unit=unit,life=life,factors=steps((180,facts[0]),(560,facts[1]),(1e6,facts[2])),ratio=Z_JH,
        dims=f'p. {d} "Dimensions for SMT type standard"',land_loc=f'p. {d+1} "Recommended soldering pad dimensions"',expect=[*JH_SMD_SAYS,*Z_JH_SAYS,*says]))

JH_RAD = dict(mount='radial',tech=AL,at=105,esr_unit=1e3,cold=('impedance_100kHz_m10C_mohm','100 kHz, -10 °C'),leak_rule='after 2 minutes at the rated voltage, 20 °C',life_cond='rated voltage with the rated ripple current at 105 °C',surge_cond='surge voltage, printed in brackets below the rated voltage',
    pitch=lambda r:float(JH_PITCH[r['D']])/10,longer=lambda r:1.5 if r['D']<=8 else 2.,wider=.5,anode='; the longer lead is the anode')
JH_RAD_SAYS = ['F 1.0 1.5 2.0 2.5 3.5 2.0 2.5 3.5 5.0 7.5 10.0 12.5','Max 1.0 1.5 2.0 2.5','(13)','(20)','(44)','(63)','(79)','(125)']
JH_SURGE = lambda first,at80=None:at_V(JH_9,(first,13.,20.,32.,44.,63.,79.,at80,125.))
facts_287 = (LYTIC(.4,.68,.83,1.),LYTIC(.5,.76,.87,1.),LYTIC(.7,.85,.93,1.),LYTIC(.8,.93,.98,1.),LYTIC(.9,.95,1.,1.))


def jh_radial(key,file,pages,d,says,cols='esr120 z z_cold tan lc ripple',**k):
    jh(key,file,cols,pages,**JH_RAD|dict(dims=f'p. {d} "Dimensions for loose, long-lead type"',expect=[*(e for e in JH_RAD_SAYS if key!='CD28L' or e!='(125)'),*says])|k)


jh_radial('CD287','CD_287_GC',(3,4,5,6),8,['-55 ~ +105','(7.2)','Z -55°C / Z +20°C 3','Ø ≤ 6.3 : 2 000h','Ø 8~10 : 3 000h','Ø ≥ 12.5 : 5 000h','0.47 ~ 4.7 0.40 0.68 0.83 1.00','5.6 ~ 47 0.50 0.76 0.87 1.00','56 ~ 270 0.70 0.85 0.93 1.00','330 ~ 1 000 0.80 0.93 0.98 1.00','1 200 ~ 15 000 0.90 0.95 1.00 1.00'],
    kind='aluminium electrolytic, radial leads, low impedance',temp=(-55,105),surge=JH_SURGE(7.2),life=lambda r:2000 if r['D']<=6.3 else 3000 if r['D']<=10 else 5000,ratio={55:3},factors=steps(*zip((4.7,47,270,1000,1e6),facts_287)))
jh_radial('CD284','CD_284_XY',(3,4,5),7,['-40 ~ +105','(7.9)','(100)','Z -40°C / Z +20°C 12 10 8 6 4 3','Ø ≤ 6.3 : 2 000h','Ø 8 : 3 000h','Ø 10 : 4 000h','Ø ≥ 12.5 : 5 000h','6.8 ~ 33 0.42 0.70 0.90 1.00','39 ~ 270 0.50 0.73 0.92 1.00','330 ~ 680 0.55 0.88 0.98 1.00','820 ~ 1 800 0.66 0.90 0.99 1.00','2 200 ~ 6 800 0.70 0.92 1.00 1.00'],
    kind='aluminium electrolytic, radial leads, very low impedance',temp=(-40,105),surge=JH_SURGE(7.9,100.),ratio=lambda r:{25:{6.3:4,10:3}.get(r['V'],2),40:{6.3:12,10:10,16:8,25:6,35:4}.get(r['V'],3)},life=lambda r:2000 if r['D']<=6.3 else {8:3000,10:4000}.get(r['D'],5000),
    factors=steps((33,LYTIC(.42,.7,.9,1.)),(270,LYTIC(.5,.73,.92,1.)),(680,LYTIC(.55,.88,.98,1.)),(1800,LYTIC(.66,.9,.99,1.)),(1e6,LYTIC(.7,.92,1.,1.))))
jh_radial('CD28L','CD_28L_QL',(3,4,5),8,['-55 ~ +105','(7.2)','Z -55°C / Z +20°C 3','Ø ≤ 6.3 : 02 000h','Ø 8 : 03 000h','Ø 10 : 05 000h','Ø 12.5 : 07 000h','Ø ≥ 16 : 08 000h','12 ~ 180 0.40 0.75 0.90 1.00','220 ~ 560 0.50 0.83 0.93 1.00','680 ~ 1 800 0.60 0.86 0.95 1.00','2 200 ~ 3 900 0.75 0.90 0.97 1.00','4 700 ~ 18 000 0.85 0.95 0.98 1.00'],
    kind='aluminium electrolytic, radial leads, low impedance, small, long life',temp=(-55,105),surge=JH_SURGE(7.2),life=lambda r:2000 if r['D']<=6.3 else {8:3000,10:5000,12.5:7000}.get(r['D'],8000),ratio={55:3},
    factors=steps((180,LYTIC(.4,.75,.9,1.)),(560,LYTIC(.5,.83,.93,1.)),(1800,LYTIC(.6,.86,.95,1.)),(3900,LYTIC(.75,.9,.97,1.)),(1e6,LYTIC(.85,.95,.98,1.))),
    curves='the sheet draws the ratio of the impedance to that at 100 kHz over frequency for 25 V 1000 uF and 63 V 220 uF (p. 6), without the size and without the impedance itself; no curve is stored.')
F_263 = freq(50,120,1000,10000,100000)
jh_radial('CD269L','CD_269L_HL',(3,),5,['-40 ~ +125','Z -25°C / Z +20°C 3 2','Z -40°C / Z +20°C 6 4','After 1 minute at 20°C','Ø8 : 2 000h','Ø 10 : 3 000h','Ø ≥ 12.5 : 5 000h','1 ~ 4.7 0.35 0.42 0.60 0.80 1.00','10 ~ 33 0.45 0.55 0.75 0.90 1.00','47 ~ 330 0.60 0.70 0.85 0.95 1.00','470 ~ 1 500 0.65 0.75 0.90 0.98 1.00','2 200 ~ 4 700 0.75 0.80 0.95 1.00 1.00'],
    kind='aluminium electrolytic, radial leads, low impedance, 125 °C',temp=(-40,125),at=125,surge=JH_SURGE(None),leak_rule='after 1 minute at the rated voltage, 20 °C',life_cond='rated voltage with the rated ripple current at 125 °C',life=lambda r:{8:2000,10:3000}.get(r['D'],5000),ratio=lambda r:{25:3,40:6} if r['V']==10 else {25:2,40:4},
    factors=steps((4.7,F_263(.35,.42,.6,.8,1.)),(33,F_263(.45,.55,.75,.9,1.)),(330,F_263(.6,.7,.85,.95,1.)),(1500,F_263(.65,.75,.9,.98,1.)),(1e6,F_263(.75,.8,.95,1.,1.))))
jh_radial('CD263','CD_263_BK',(3,4),7,['-40 ~ +105','(7.2)','After 2 minutes at 20°C application of rated voltage','0.47 ~ 4.7 0.32 0.40 0.70 0.80 1.00','10 ~ 47 0.40 0.50 0.80 0.90 1.00','6.3 ~ 100 100 ~ 220 0.56 0.70 0.90 0.90 1.00','330 ~ 1 000 0.64 0.80 0.90 1.00 1.00','2 200 ~ 15 000 0.72 0.90 1.00 1.00 1.00','Lifetime 3 000h > 100 000h 2 000h 2 000h 1 000h'],cols='esr120 z tan lc ripple',
    kind='aluminium electrolytic, radial leads',temp=(-40,105),surge=JH_SURGE(7.2),life=2000,keep=lambda r:(r['cap'],r['V'],r['D'])!=(470,16,8),     # 0.66 ohm at 100 kHz there, above its own 0.46 ohm at 120 Hz and the 0.39 ohm of 330 uF in the same can
    notes=[lambda r:'The sheet prints an impedance at 100 kHz above the ESR at 120 Hz.' if r['z']>r['esr120'] else None],ratio=lambda r:{25:{6.3:4,10:3}.get(r['V'],2),40:{6.3:8,10:6,16:4}.get(r['V'],3)},
    factors=steps((4.7,F_263(.32,.4,.7,.8,1.)),(47,F_263(.4,.5,.8,.9,1.)),(220,F_263(.56,.7,.9,.9,1.)),(1000,F_263(.64,.8,.9,1.,1.)),(1e6,F_263(.72,.9,1.,1.,1.))))
jh_radial('CD110','CD_110_PT',(3,4),6,['-40 ~ +85','(7.2)','6.3 ~ 16 - 0.80 1.00 1.10 1.20 1.20','≤ 1 000 0.80 1.00 1.50 1.70 1.70','> 1 000 0.80 1.00 1.20 1.30 1.30','≤ 1 000 0.80 1.00 1.60 1.90 1.90','Lifetime 2 000h 2 000h 1 000h'],cols='esr120 tan lc ripple',
    kind='aluminium electrolytic, radial leads, 85 °C',temp=(-40,85),at=85,ripple_Hz=120,no_esr='the sheet gives the ESR at 120 Hz only',leak_rule='after 1 minute at the rated voltage, 20 °C',life_cond='rated voltage with the rated ripple current at 85 °C',surge=JH_SURGE(7.2),life=2000,ratio=lambda r:{25:{6.3:4,10:3}.get(r['V'],2),40:{6.3:8,10:6,16:4}.get(r['V'],3)},
    factors=lambda r:F_263(.8,1.,1.1,1.2,1.2) if r['V']<=16 else F_263(.8,1.,1.2,1.3,1.3) if r['cap']*r['V']>1000 else F_263(.8,1.,1.5,1.7,1.7) if r['V']<=35 else F_263(.8,1.,1.6,1.9,1.9))

JH_POLY = dict(tech=POLY,temp=(-55,105),at=105,leak_rule='after 2 minutes, 20 °C',surge=lambda r:sig(1.15*r['V']),surge_cond='1.15 x rated voltage',surge_method='computed',factors=LYTIC(.05,.3,.7,1.),ripple_note=' (100 kHz to 500 kHz)',ratio={55:1.25},ratio_at='a frequency the sheet does not give')
JH_POLY_SAYS = ['U R * 1.15','≤ 1.25','Factor 0.05 0.30 0.70 1.00']
JH_POLY_R = JH_POLY|dict(mount='radial',pitch=lambda r:float(JH_PITCH[r['D']])/10,longer=lambda r:1. if r['L']<7 else 2.,wider=.5,anode='; the longer lead is the anode')
JH_POLY_S = JH_POLY|dict(mount='smd',can=lambda r:({6.3:6.6,8:8.3,10:10.3}[r['D']],.5,.5),land=lambda r:JH_LAND_P[r['D']],dims='p. 5 "Dimensions for SMT type"',land_loc='p. 5 "Recommended soldering pad dimensions"')
JH_LAND_SAYS = ['1.9 3.5 1.6','3.1 4.2 2.2','4.5 4.4 2.2','10.0 10.3 10.3']
for key,file,pages,hours,x in (('HCN','PC_HCN_CN',(3,),2000,{}),('HEN','PC_HEN_EN',(3,),2000,{}),('HPF','PC_HPF_PF',(3,4,5),3000,{}),
        ('HGN','PC_HGN_GN',(3,),1000,dict(cols='esr tan lc ripple ripple2',temp=(-55,125),more_ripple={'ripple2':(100000,125)}))):
    cols = x.pop('cols','esr tan lc ripple')
    top = x.get('temp',(-55,105))[1]
    jh(key,file,cols,pages,**JH_POLY_R|dict(kind='conductive polymer aluminium solid capacitor, radial leads'+(f', {top} °C' if top>105 else ''),life=hours,life_cond=f'rated voltage at {top} °C, no ripple current',dims=f'p. {pages[-1]+2} "Dimensions for loose, long-lead type"',
        expect=[*JH_POLY_SAYS,f'-55 ~ +{top}',f'Lifetime {hours//1000} 000h 1 000h 10sec','F 2.0 2.5 3.5 2.0 2.5 3.5 5.0'])|x)
for key,file,hours,top in (('HVC','PC_HVC_VC',2000,105),('HVF','PC_HVF_VF',3000,105),('HVM','PC_HVM_VM',2000,105),('HVK','PC_HVK_VK',2000,125)):
    jh(key,file,'esr tan lc ripple',(3,),**JH_POLY_S|dict(kind='conductive polymer aluminium solid capacitor, surface mount'+(f', {top} °C' if top>105 else ''),temp=(-55,top),at=top,life=hours,life_cond=f'rated voltage at {top} °C, no ripple current',
        expect=[*JH_LAND_SAYS,*JH_POLY_SAYS[:2],'1.00',f'-55 ~ +{top}',f'Lifetime {hours//1000} 000h 1 000h 5sec']))
F_HYB = freq(120,1000,5000,10000,20000,30000,100000)
HYB_F = lambda top:lambda r:next((f for lo,hi,f in ((33,33,F_HYB(.07,.3,.5,.6,.7,.75,1.)),(47,top,F_HYB(.1,.4,.6,.7,.8,.8,1.)),(220,390,F_HYB(.13,.45,.65,.75,.85,.85,1.))) if lo<=r['cap']<=hi),None)
F_VD = F_HYB(.15,.45,.65,.75,.85,.85,1.)
F_LD = lambda r:F_VD if 180<=r['cap']<=820 else None          # the table has no row for smaller ones
for key,file,hours,top,facts,x in (('LB','PH_LB_LB',4000,125,HYB_F(150),['47~150 0.10 0.40 0.60 0.70 0.80 0.80 1.00']),('LD','PH_LD_LD',4000,125,F_LD,['180~820 0.15 0.45 0.65 0.75 0.85 0.85 1.00']),('LE','PH_LE_LE',10000,105,HYB_F(180),['47~180 0.10 0.40 0.60 0.70 0.80 0.80 1.00']),
        ('VA','PH_VA_VA',5000,105,HYB_F(180),['47~180 0.10 0.40 0.60 0.70 0.80 0.80 1.00']),('VD','PH_VD_VD',4000,125,lambda r:F_VD if 150<=r['cap']<=560 else None,['150~560 0.15 0.45 0.65 0.75 0.85 0.85 1.00']),('VF','PH_VF_VF',4000,135,HYB_F(180),['47~180 0.10 0.40 0.60 0.70 0.80 0.80 1.00'])):
    smd = key[0]=='V'
    jh(key,file,'esr tan lc ripple',(3,),**(JH_POLY_S if smd else JH_POLY_R|dict(longer=1.5,dims='p. 5 "Dimensions for loose, long-lead type"'))|dict(tech=HYB,kind='conductive polymer hybrid aluminium electrolytic, '+('surface mount' if smd else 'radial leads')+(f', {top} °C' if top>105 else ''),
        temp=(-55,top),at=top,life=hours,life_cond=f'rated voltage with the rated ripple current at {top} °C',factors=facts,ratio={25:1.5,55:2.},
        notes=[lambda r,facts=facts:None if facts(r) else f"The table of ripple factors (p. 2) has no row for {r['cap']:g} uF, so none is given for this part."],
        expect=[*(JH_LAND_SAYS if smd else ['F 3.5 5.0','aMax 1.5']),'U R * 1.15',f'-55 ~ +{top}',f'{hours//1000} 000h','≤ 2.0','≤ 1.5',*x,*(['33 0.07 0.30 0.50 0.60 0.70 0.75 1.00','220~390 0.13 0.45 0.65 0.75 0.85 0.85 1.00'] if key[1]!='D' else [])]))


def mlpc(r):
    m = re.match(r'PCP(\d[A-Z])PA([\dR]{3})M',r['pn'])
    return dict(r,V=JH_V[m[1]],cap=code(m[2]),D=7.3,L=7.3,W=4.3,ripple=float(str(r['ripple']).replace(' ','')),shown=r['pn'])


jh('HPA','PC_HPA_PA','esr tan lc ripple',(3,4,5),**JH_POLY|dict(mount='chip',chip='2917 (7343 metric)',chip_tol=((.1,.3),(.1,.3),(.1,.3)),terminals='terminals 2.4 mm wide, 1.3 mm long',row=rf'(?P<esr>{num_}) (?P<tan>0\.\d+) (?P<lc>{big}) (?P<ripple>{big}) [VDEB] 7\.3 ?x ?4\.3 ?x ?(?P<H>{num_}) (?P<pn>PCP\d[A-Z]PA[\dR]{{3}}M\d\d[VDEB]E3)',
    decode=mlpc,kind='conductive polymer aluminium chip capacitor (multilayer)',at=45,ripple_note='',ripple_at={85:.7,105:.25},ripple_at_loc='p. 2 "Multiplier for ripple current"',surge=lambda r:sig(1.25*r['V']),surge_cond='1.25 x rated voltage',factors=None,life=2000,life_cond='rated voltage at 105 °C',dims='p. 2 "Dimensions"',
    land=(4.,2.4,2.8),land_loc='p. 6 "Recommended soldering pad dimensions" (8.8 mm overall)',expect=['-55 ~ +105','U R * 1.25','MULTIPLIER 1.0 0.7 0.25','+0.3/-0.1 +0.3/-0.1 +0.3/-0.1','Type V 7.3 4.3 1.9 1.3 2.4','e = 2 000h']))


# ---- AISHI: one catalogue of 238 pages (page n of the file is printed n-1); the part number in every row ----
AIS_V = NCHV|{'0B':2.,'0C':6.8,'0A':7.5,'0Q':7.,'1T':12.,'1B':80.,'1K':100.}
AIS_D = {'C':4.,'D':5.,'B':5.5,'E':6.3,'F':8.,'G':10.,'W':12.5,'L':16.,'M':18.}
AIS_L = {'4R':4.5,'9R':9.5,'AR':10.5,'BR':11.5,'CR':12.5,'1B':12.5}
AIS_CAN = {'D80':(5.,7.7),'E80':(6.3,7.7),'E83':(6.3,8.),'EB0':(6.3,10.5),'FB0':(8.,10.5),'FD0':(8.,12.5),'FE0':(8.,13.5),'FG0':(8.,15.5),'G80':(10.,7.7),'GB0':(10.,10.5),'GD0':(10.,12.5),'GE0':(10.,13.5),'GH0':(10.,16.5),'WE0':(12.5,13.5),
    'WG5':(12.5,16.),'WM5':(12.5,21.),'LH0':(16.,16.5),'LN0':(16.,21.5),'MH0':(18.,16.5),'MN0':(18.,21.5)}
AIS_F = steps((219,LYTIC(.4,.75,.9,1.)),(679,LYTIC(.5,.85,.94,1.)),(2199,LYTIC(.6,.87,.95,1.)),(4699,LYTIC(.75,.9,.95,1.)),(1e6,LYTIC(.85,.95,.98,1.)))
AIS_F_SAYS = ['Cap.<220 0.40 0.75 0.90 1.00','220≤Cap.<680 0.50 0.85 0.94 1.00','680≤Cap.<2200 0.60 0.87 0.95 1.00','2200≤Cap.<4700 0.75 0.90 0.95 1.00','Cap.≥4700 0.85 0.95 0.98 1.00']


def aishi(volts=(),tans=()):
    """Decoder of a row: the size printed must be the one of the size code, tan the one of the voltage in the number."""
    def f(r):
        m = re.match(r'[ESH][A-Z]\w(\d[A-Z])M([\dR]{3})(\w)(\w\w)',r['pn'])
        if m[1][0]=='2':
            return None          # above 100 V
        if m[1] not in AIS_V or r['pn'][1]!='M' and m[3] not in AIS_D:
            raise ValueError(f"{r['pn']}: voltage {m[1]} or diameter {m[3]} is not in the numbering tables")
        r |= dict(V=AIS_V[m[1]],cap=code(m[2]),shown=r['pn'])
        if r['pn'][1]=='M':
            if m[3]+m[4] not in AIS_CAN:
                raise ValueError(f"{r['pn']}: size {m[3]+m[4]} is not in the dimension table")
            r['D'],r['L'] = AIS_CAN[m[3]+m[4]]
        elif (AIS_D[m[3]],AIS_L.get(m[4]) or float(m[4]))!=(r['D'],r['L']):
            raise ValueError(f"{r['pn']}: size {r['D']:g}x{r['L']:g} printed")
        if tans and r['V']<=100:
            t = dict(zip(volts,tans))[r['V']]+.02*max(math.ceil(r['cap']/1000)-1,0)
            if abs(r['tan']-t)>.021:
                raise ValueError(f"{r['pn']}: tan {r['tan']:g} printed, {t:g} expected")
        if isinstance(r.get('lc'),str):
            r['lc'] = float(r['lc'].replace(' ',''))
        if 'lc' in r and abs(r['lc']-(want:=min(max(.2*r['cap']*r['V'],500.),5000.) if r['pn'][0]=='S' else .01*r['cap']*r['V']))>max(.06*want,.6):
            raise ValueError(f"{r['pn']}: leakage {r['lc']:g} uA printed, {want:g} expected")
        return r
    return f


def ais(key,name,p,pages,**k):
    """Entry of one series: p, the page of its specifications; pages, those of its ratings."""
    SERIES[key] = dict(maker='AISHI',manufacturer='Hunan Aihua Group',name=name,file='l/ais-ERJ.pdf',url=LCSC+'b847f68fc1e9bdd624e23bc167ce158b.pdf',doc='AISHI catalogue "Aluminum Electrolytic Capacitors", 238 pages, without a printed date (page n of the file is printed n-1)',
        first=p,last=p,pages=pages,spec=f'p. {p} "Specifications"',dims=f'p. {p} "Dimensions"',factors_loc=f'p. {p} "Rated ripple current multipliers"')|k


AIS_P = dict(tech=POLY,esr_unit=1.,row=rf'(?P<D>{num_}) ?× ?(?P<L>{num_}) (?P<esr>{num_}) (?P<ripple>\d+) (?P<lc>\d+(?:\. ?\d+)?) (?P<pn>[SH][A-Z]{{2}}\d[A-Z]M\w{{6}}[OE]00RAXXX)',part=r'(?:S[PV]|H[DS])[A-Z]\d[A-Z]M',decode=aishi(),ratio={55:1.25},ratio_at='100 kHz',leak_rule='after 2 minutes, 20 °C',
    surge=lambda r:{2.5:2.9,6.3:7.2,6.8:7.8,7.:8.1,7.5:8.6,10.:11.5,12.:13.8,16.:18.4,20.:23.,25.:28.8,35.:40.3,50.:57.5,63.:72.5,80.:92.,100.:115.}[r['V']],surge_cond='surge voltage SV, printed in brackets below the rated voltage',
    notes=['XXX in the part number is the special code, which the catalogue leaves open.'])
AIS_PR = AIS_P|dict(mount='radial',kind='conductive polymer aluminium solid capacitor, radial leads',pitch=lambda r:{5.:2.,5.5:2.5,6.3:2.5,8.:3.5,10.:5.}[r['D']],longer=1.,wider=.5)
AIS_PR_SAYS = ['0.2CV or 500','Z(-55°C)/Z(+20°C)≤1.25','F 2.0 2.5 2.5 3.5 5.0','L+1.0max. L-0.5~+1']
AIS_PT = lambda low:lambda r:.08 if r['V']<=7.5 else .15 if r['V']==100 else .12
for key,p,pages,top,hours,says in (('PZ',24,(25,26,27,28),105,2000,['Rated Voltage(V dc ) 6.3 6.8 7.5 10 16 25 35 50 63 100','0.08 0.12 0.15']),('PV',33,(34,),125,2000,['Rated Voltage(V dc ) 35 50 63 80 100','0.12 0.15']),
        ('PT',39,(40,41,42),125,2000,['Rated Voltage(V dc ) 6.3 6.8 7.5 10 16 25','0.08 0.12']),('PK',43,(44,),135,1000,['Rated Voltage(V dc ) 6.3 6.8 7.5 10 16 20 25','0.08 0.12'])):
    ais('AIS_'+key,key,p,pages,**AIS_PR|dict(temp=(-55,top),at=top,life=hours,life_cond=f'rated voltage at {top} °C, no ripple current',tan=lambda r:.08 if r['V']<=7.5 else .15 if r['V']==100 else .12,
        expect=[*AIS_PR_SAYS,*says,f'-55~+{top}°C',f'After applying rated voltage for {hours//1000},000 hours at {top}°C'.replace(',000','000')]))
AIS_PS = AIS_P|dict(mount='smd',kind='conductive polymer aluminium solid capacitor, surface mount',can=lambda r:({6.3:6.6,8.:8.3,10.:10.3}[r['D']],*((.5,.5) if r['D']==6.3 else (.3,.3))),tan=lambda r:.08 if r['V']<=6.3 else .12,tol=20)
AIS_PS_SAYS = ['Z(-55°C)/Z(+20°C)≤1.25','A±0.2 6.6 8.3 10.3','0.08 0.12','Rated Voltage(V dc ) 2.5 6.3 10 16 25 35 50 63']
for key,p,pages,top,says in (('VZ',60,(61,62),105,['L\' L±0.5 L±0.3 L±0.3']),('VT',67,(68,),125,['L\' L±0.5 L±0.3'])):
    ais('AIS_'+key,key,p,pages,**AIS_PS|dict(temp=(-55,top),at=top,life=2000,life_cond=f'rated voltage at {top} °C, no ripple current',expect=[*AIS_PS_SAYS,*says,f'-55~+{top}°C',f'After applying rated voltage for 2000 hours at {top}°C']))
AIS_H = dict(tech=HYB,temp=(-55,125),at=125,life=4000,life_cond='rated voltage with the rated ripple current at 125 °C',tan=.12,tan_by_V=False,ratio={55:2.},factors=LYTIC(.05,.3,.7,1.))
AIS_H_SAYS = ['-55~+125°C','LC=0.01CV or 3','25 35 50 63 80','0.12','Z(-55°C)/Z(+20°C)≤2.0','with rated ripple current for 4000 hours at 125°C']
ais('AIS_DA','DA',69,(70,),**AIS_PR|AIS_H|dict(kind='conductive polymer hybrid aluminium electrolytic, radial leads, 125 °C',factors_loc='p. 70 "Frequency Coefficient of Rated Ripple Current"',expect=[*AIS_H_SAYS,'F 2.5 3.5 5.0','L +1.0max. L -0.5~+1']))
ais('AIS_SA','SA',71,(72,),**AIS_PS|AIS_H|dict(kind='conductive polymer hybrid aluminium electrolytic, surface mount, 125 °C',factors_loc='p. 72 "Frequency Coefficient of Rated Ripple Current"',can=lambda r:({6.3:6.6,8.:8.3,10.:10.3}[r['D']],*((.3,.3) if r['D']==6.3 else (.5,.5))),expect=[*AIS_H_SAYS,'6.6 8.3 10.3','L±0.3 L±0.5']))


def ais_chip(r):
    m = re.match(r'SA1(\d[A-Z])M([\dR]{3})A19R(\w\w)',r['pn'])
    r |= dict(V=12.5 if m[1]=='1T' else AIS_V[m[1]],cap=code(m[2]),D=7.3,L=7.3,W=4.3,H=1.9,shown=r['pn'])
    if m[3]!=('A2' if r['esr']==120 else f"{int(r['esr']):02d}") or abs(r['lc']-.1*r['cap']*r['V'])>.6:
        raise ValueError(f"{r['pn']}: ESR {r['esr']:g} mohm, leakage {r['lc']:g} uA printed")
    return r


ais('AIS_A1','A1',20,(21,),**AIS_P|dict(surge_loc='',mount='chip',chip='2917 (7343 metric)',chip_tol=(.3,.2,.1),esr_cond='100 kHz to 300 kHz, 20 °C',terminals='terminals 2.4 mm wide, 1.3 mm long',row=rf'7\.3×4\.3×1\.9 (?P<esr>{num_}) (?P<ripple>\d+) (?P<lc>{num_}) (?P<pn>SA1\d[A-Z]M[\dR]{{3}}A19R\w\wXXX)',part=r'SA1\d[A-Z]M',decode=ais_chip,
    kind='conductive polymer aluminium chip capacitor (multilayer)',temp=(-55,105),at=105,ripple_note=' (20 °C to 105 °C)',tan=lambda r:.1 if r['V']==25 else .06,life=2000,life_cond='rated voltage with the rated ripple current at 105 °C',
    notes=[*AIS_P['notes'],lambda r:'The surge voltage of 2.5 V equals the rated voltage, as printed; every other rating of the table has 1.14 to 1.15 times the rated voltage, so this is likely a misprint.' if r['V']==2.5 else None],
    surge=lambda r:{2.:2.3,2.5:2.5,4.:4.6,6.3:7.2,7.5:8.6,10.:11.5,12.5:14.4,16.:18.4,25.:28.8}[r['V']],expect=['I≤0.1CV','2 2.5 4 6.3 7.5 10 12.5 16 25','0.06 0.10','L±0.3(mm) W±0.2(mm) T±0.1(mm)','7.3x4.3x1.9 7.3 4.3 1.9 2.4 1.3','with rated ripple current for 2000 hours at 105°C']))

AIS_R = dict(mount='radial',tech=AL,at=105,temp=(-40,105),kind='aluminium electrolytic, radial leads, low impedance',row=rf'(?P<D>{num_})×(?P<L>{num_}) (?P<tan>0\.\d+) (?P<z>{num_}) (?P<ripple>\d+) (?P<pn>ER[A-Z]\d[A-Z]M\w{{6}}OT)',part=r'E[RW][A-Z]\d[A-Z]M?',leak=(.01,3.),
    leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',life_cond='rated voltage with the rated ripple current at 105 °C',pitch=lambda r:{5.:2.,6.3:2.5,8.:3.5,10.:5.,12.5:5.,16.:7.5,18.:7.5}[r['D']],longer=2.,wider=.5,factors=AIS_F,
    notes=['The last letter of the part number is the sleeve: T for PET, C for PVC.'])
AIS_R_SAYS = ['0.01CV or 3','L+2max.','D+0.5max.','DC voltage plus']
at_most = lambda *t:lambda r:next(h for d,h in t if r['D']<=d)
X8 = (6.3,10.,16.,25.,35.,50.,63.,100.)
X9 = (6.3,10.,16.,25.,35.,50.,63.,80.,100.)
cold = lambda a,b:lambda r:{25:a.get(r['V'],a[0]),40:b.get(r['V'],b[0])}
for key,p,pages,volts,tans,ratio,life,facts,says in (
        ('RR',124,(125,),X9[:6],(.22,.18,.14,.12,.1,.08),{25:2},2000,AIS_F,['0.22 0.18 0.14 0.12 0.10 0.08','applied for 2000 hours at 105','F 2.0 2.5 3.5 5.0 5.0 7.5']),
        ('RE',126,(127,128),X8,(.22,.19,.16,.14,.12,.1,.09,.08),cold({6.3:4,10.:3,0:2},{6.3:8,10.:6,16.:4,0:3}),at_most((6.3,2000),(10,3000),(18,4000)),AIS_F,['0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','ØD≤6.3 2000','ØD=8&10 3000','ØD≥12.5 4000','F 2.0 2.5 3.5 5.0 5.0']),
        ('RF',129,(130,131),X9,(.15,.14,.12,.1,.1,.08,.08,.08,.08),cold({6.3:5,10.:4,0:3},{6.3:10,10.:8,16.:5,0:4}),at_most((6.3,3000),(8,4000),(10,5000),(18,6000)),AIS_F,['0.15 0.14 0.12 0.10 0.10 0.08 0.08 0.08 0.08 0.12','ØD≤6.3 3000','ØD=8 4000','ØD=10 5000','ØD≥12.5 6000','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5']),
        ('RS',132,(133,134,135),X9,(.22,.19,.16,.14,.12,.1,.09,.08,.08),cold({6.3:4,10.:3,0:2},{6.3:8,10.:6,16.:4,0:3}),lambda r:at_most((6.3,(4000,5000)),(10,(6000,7000)),(18,(8000,10000)))(r)[r['V']>10],AIS_F,['0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08 0.08 0.12','ØD≤6.3 4000 5000','ØD=8&10 6000 7000','ØD≥12.5 8000 10000','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5']),
        ('RZ',139,(140,),X9[:6],(.22,.19,.16,.14,.12,.1),cold({0:2},{6.3:6,10.:4,0:3}),at_most((6.3,6000),(8,8000),(18,10000)),AIS_F,['0.22 0.19 0.16 0.14 0.12 0.10','ØD≤6.3 6000','ØD=8 8000','ØD≥10 10000','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5']),
        ('RJ',141,(142,143),X9[1:],(.19,.16,.14,.12,.1,.09,.09,.08),cold({0:2},{10.:4,0:3}),at_most((6.3,8000),(10,10000),(18,12000)),steps((46,LYTIC(.42,.7,.9,1.)),(329,LYTIC(.5,.73,.92,1.)),(819,LYTIC(.55,.77,.94,1.)),(2199,LYTIC(.6,.8,.96,1.)),(1e6,LYTIC(.7,.85,.98,1.))),
            ['0.19 0.16 0.14 0.12 0.10 0.09 0.09 0.08 0.12','ØD≤6.3 8000','ØD=8&10 10000','ØD≥12.5 12000','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5','Cap.<47 0.42 0.70 0.90 1.00','47≤Cap.<330 0.50 0.73 0.92 1.00','330≤Cap.<820 0.55 0.77 0.94 1.00','820≤Cap.<2200 0.60 0.80 0.96 1.00','Cap.≥2200 0.70 0.85 0.98 1.00'])):
    ais('AIS_'+key,key,p,pages,**AIS_R|dict(decode=aishi(volts,tans),ratio=ratio,life=life,factors=facts,expect=[*AIS_R_SAYS,*says,*(AIS_F_SAYS if facts is AIS_F else [])]))
F_WK = lambda *k:dict(zip((50,120,300,1000,10000,100000),k))
ais('AIS_WK','WK',91,(92,93),**AIS_R|dict(wanted=[(16.,100.),(16.,470.),(25.,220.),(35.,100.),(50.,47.),(50.,100.)],kind='aluminium electrolytic, radial leads, 85 °C',row=rf'(?P<D>{num_})×(?P<L>{num_}) (?P<tan>0\.\d+) (?P<ripple>{num_}) (?P<pn>EWK\d[A-Z]M?\w{{5,6}}OT)',decode=lambda r:aishi(X8,(.24,.2,.16,.14,.12,.1,.09,.08))(r) if re.match(r'EWK\d[A-Z]M',r['pn']) else None,
    at=85,temp=(-40,85),ripple_Hz=120,no_esr='the catalogue gives neither ESR nor impedance of this series',life=2000,life_cond='rated voltage with the rated ripple current at 85 °C',ratio=cold({6.3:5,10.:4,16.:3,0:2},{6.3:12,10.:10,16.:8,25.:5,35.:4,0:3}),
    factors=steps((9.9,F_WK(.65,1.,1.35,1.75,2.3,2.5)),(99,F_WK(.75,1.,1.25,1.5,1.75,1.8)),(1000,F_WK(.8,1.,1.15,1.3,1.4,1.5)),(1e6,F_WK(.85,1.,1.03,1.05,1.08,1.08))),
    expect=[*AIS_R_SAYS,'0.24 0.20 0.16 0.14 0.12 0.10 0.09 0.08','ripple current is applied for 2000 hours at 85','F 2.0 2.5 3.5 5.0 5.0 7.5 7.5','Cap.<10 0.65 1.00 1.35 1.75 2.30 2.50','10≤Cap.<100 0.75 1.00 1.25 1.50 1.75 1.80','100≤Cap.≤1000 0.80 1.00 1.15 1.30 1.40 1.50','Cap.>1000 0.85 1.00 1.03 1.05 1.08 1.08','Z(-40°C)/Z(+20°C) 12 10 8 5 4 3']))

AIS_W = [(16.,100.),(16.,470.),(25.,220.),(35.,100.),(50.,47.),(50.,100.)]
AIS_M = dict(mount='smd',tech=AL,wanted=AIS_W,row=r'(?P<ripple>\d+) (?P<pn>EM[A-Z]\d[A-Z]M\w{6}D00T)',part=r'EM[A-Z]\d[A-Z]M',decode=aishi(),no_esr='the catalogue gives neither ESR nor impedance of this series',tan_by_V=True,life_cond='rated voltage at 105 °C, no ripple current',
    can=lambda r:({5.:5.3,6.3:6.6,8.:8.3,10.:10.3,12.5:13.,16.:17.,18.:19.}[r['D']],.5,.5 if (r['D'],r['L'])!=(10.,7.7) else 1.3),notes=['The last letter of the part number is the sleeve: T for PET, C for PVC.'],factors=LYTIC(.5,.8,.9,1.))
AIS_M_SAYS = ['E83 6.3 8.0 6.6 6.6','FB0 8 10.5 8.3 8.3','GB0 10 10.5 10.3 10.3','WE0 12.5 13.5 13.0 13.0','L±0.5']
ais('AIS_MK','MK',73,(74,),**AIS_M|dict(at=105,temp=(-40,105),kind='aluminium electrolytic can, surface mount',keep=lambda r:not(r['shown'][9:12]=='E83' and r['V']<=16),leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',life=2000,
    tan=lambda r:at_V(X9,((.3,.24,.2) if r['shown'][9:12] in ('D80','E80') else (.4,.3,.26))+(.16,.14,.12,.12,.12,.12))(r),ratio=lambda r:dict(zip((25,40),{6.3:(4,10),10.:(3,8),16.:(2,6),25.:(2,4)}.get(r['V'],(2,3)))),
    expect=[*AIS_M_SAYS,'D80 5 7.7 5.3 5.3','D80~E80 0.30 0.24 0.20 0.16 0.14 0.12 0.12 0.12 0.12','EB0~WM5 0.40 0.30 0.26 0.16 0.14 0.12 0.12 0.12 0.12','Z(-25°C)/Z(+20°C) 4 3 2 2 2 2 2 2 2','Z(-40°C)/Z(+20°C) 10 8 6 4 3 3 3 3 3','Load Life 2000 hours','6.3~450 0.50 0.80 0.90 1.00']))
ais('AIS_MA','MA',77,(78,),**AIS_M|dict(at=105,temp=(-40,105),kind='aluminium electrolytic can, surface mount, long life',leak=(.03,4.),leak_rule='I = 0.03 CV or 4 uA, whichever is greater, after 2 minutes, 20 °C',life=10000,tan=at_V(X9[2:],(.26,.16,.14,.14,.2,.2,.2)),
    ratio=lambda r:{25:2,40:{16.:6,25.:4}.get(r['V'],3)},expect=[*AIS_M_SAYS,'0.03CV or 4','0.26 0.16 0.14 0.14 0.20 0.20 0.20','Z(-25°C)/Z(+20°C) 2 2 2 2 2 2 2','Z(-40°C)/Z(+20°C) 6 4 3 3 3 3 3','10000 hours at 105°C','16~450 0.50 0.80 0.90 1.00']))
F_MH = steps((219,LYTIC(.4,.75,.9,1.)),(679,LYTIC(.5,.85,.94,1.)),(2199,LYTIC(.6,.87,.95,1.)),(3299,LYTIC(.75,.9,.95,1.)),(1e6,LYTIC(.85,.95,.98,1.)))
big_can = lambda r:r['D']>10
ais('AIS_MH','MH',79,(80,),**AIS_M|dict(at=130,temp=(-40,130),kind='aluminium electrolytic can, surface mount, 130 °C',life_cond='rated voltage at 130 °C, no ripple current',leak=lambda r:(.03,4.) if big_can(r) else (.01,3.),
    leak_rule=lambda r:f"I = {'0.03 CV or 4' if big_can(r) else '0.01 CV or 3'} uA, whichever is greater, after 2 minutes, 20 °C",life=lambda r:5000 if big_can(r) else 1000 if r['D']<8 else 2000,tan_top=1000,tan_rule='When nominal capacitance exceeds 1000 uF, add 0.02 to the value above for each 1000 uF increase',
    tan=at_V(X9[1:],(.24,.2,.16,.14,.14,.12,.12,.1)),factors=F_MH,ratio=lambda r:dict(zip((25,40),({10.:(4,8),16.:(3,6),25.:(2,4)} if big_can(r) else {10.:(3,6),16.:(2,4),25.:(2,4)}).get(r['V'],(2,3)))),
    expect=[*AIS_M_SAYS,'0.24 0.20 0.16 0.14 0.14 0.12 0.12 0.10','6 4 4 3 3 3 3 3','8 6 4 3 3 3 3 3','E80~EB0(10~100V dc ): 1000 hours','FB0~GH0(10~100V dc ): 2000 hours','WE0~MN0(10~100V dc ): 5000 hours']))

# ---- Lelon VEU and OCVZ (part numbers put together as in the entries above) ----
VEU_V = (6.3,10.,16.,25.,35.,50.,63.,80.)
SERIES['VEU'] = LEL_S|LEL_LEAK|dict(name='VEU',file='l/lel-VEU.pdf',url=LCSC+'f0959cb92bca77eaa8bf7955e5f26099.pdf',kind='aluminium electrolytic can, surface mount, long life',temp=(-55,105),decode=lelon('VEU','TR',LEL_SMD),cell=('ripple',),
    matrix=[dict(page=2,heads=VEU_V,shape='{:g}V',left=95,cap_right=66,end=436)],tan=at_V(VEU_V,(.3,.24,.2,.16,.13,.12,.09,.08)),life=3000,life_cond=SMD_LIFE,ripple_Hz=120,factors=lambda r:freq(50,120,1000,10000)(.7,1.,1.3,1.4),
    ratio=lambda r:{25:at_V(VEU_V,(4,3,2,2,2,2,2,2))(r),55:at_V(VEU_V,(10,7,5,3,3,3,3,3))(r)},no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',
    expect=['Tanδ (max.) 0.30 0.24 0.20 0.16 0.13 0.12 0.09 0.08 0.07','I = 0.01CV or 3 (µA)','≦ 1000 0.70 1.00 1.30 1.40','Z(+20℃) 4 3 2 2 2 2 2 2 2','Z(+20℃) 10 7 5 3 3 3 3 3 3','3000 Hrs for φD ≦ 10 mm','-55℃ ~ +105℃','4 5.7 ± 0.3 4.3 4.3','5 5.7 ± 0.3 5.3 5.3','6.3 5.7 ± 0.3 6.6 6.6','6.3 7.7 ± 0.3 6.6 6.6','8 10 ± 0.5 8.3 8.3','10 10 ± 0.5 10.3 10.3','Ripple Current: mA/rms at 120 Hz, 105℃'])
SERIES['VEU']['keep'] = lambda r:named(r) and r['D']<=10
OVZ_SIZE = {(5.,5.7):('0506',5.3,.3,.3),(6.3,5.9):('0606',6.6,.3,.1),(8.,10.):('0810',8.3,.5,.5),(8.,12.):('0812',8.3,.5,.5),(10.,7.7):('1008',10.3,.3,.3),(10.,9.9):('1010',10.3,.3,.1),(10.,12.6):('1013',10.3,.4,.1)}


def ovz(r):
    V,c = (ORK_V|{12.:(10.,'1A')})[r['surge']]
    size = OVZ_SIZE.get((r['D'],r['L']))
    return dict(r,V=V,pn=f"OVZ{cap_code(r['cap'])}M{c}TR-{size[0]}") if size else None          # the code of the other sizes is not certain


OVZ_COLS = dict(surge=116,cap=170,size=220,tan=269,lc=317,esr=390,ripple=503)
SERIES['OCVZ'] = LEL|dict(name='OCVZ',file='l/lel-OVZ.pdf',url=LCSC+'2b83c2a5e52de86d639a83cf96df4ce5.pdf',tech=POLY,kind='conductive polymer aluminium solid capacitor, surface mount',mount='smd',mark=', side of the black mark on the can',temp=(-55,105),decode=ovz,table='"Standard Ratings"',
    ruled=[dict(page=2,top=116,end=702,cols=OVZ_COLS),dict(page=3,top=115,end=492,cols=OVZ_COLS)],esr_unit=1.,esr_cond='100 kHz to 300 kHz, 20 °C',surge=lambda r:r['surge'],surge_cond='surge voltage',surge_loc='"Standard Ratings"',can=lambda r:OVZ_SIZE[r['D'],r['L']][1:],
    leak_rule='rated voltage, after 2 minutes, 20 °C',life=2000,life_cond='rated voltage at 105 °C',factors=lambda r:LYTIC(.05,.3,.7,1.),
    expect=['-55℃ ~ +105℃','Multiplier 0.05 0.3 0.7 1.0','Test Time 2000 Hrs','5 5.7 ± 0.3 5.3 5.3','6.3 5.9 +0.1/-0.3 6.6 6.6','8 10.0 ± 0.5 8.3 8.3','8 12.0 ± 0.5 8.3 8.3','10 7.7 ± 0.3 10.3 10.3','10 9.9 +0.1/-0.3 10.3 10.3','10 12.6 +0.1/-0.4 10.3 10.3',
        '2.5V (0E) 2.9','4V (0G) 4.6','6.3V (0J) 7.2','10V (1A) 12.0','16V (1C) 18.0','20V (1D) 23.0','25V (1E) 29.0','35V (1V) 40.0','OVZ 821 M 0J TR - 1008'])


# ---- JARSON: the part number in every row ----
JAR_L = {5.7:'06',6.5:'06',7.7:'07',10.5:'10',13.:'13',13.5:'13',16.:'16'}


def jarson(r):
    m = re.match(r'(?:FZ|XT|LZ)(\d[A-Z])([\dR]{3})M(\d{4})$',r['pn'])
    if not m:
        raise ValueError(f"{r['pn']}: not the numbering of the sheet")
    r |= dict(V=NCHV[m[1]],cap=code(m[2]),shown=r['pn'])
    if m[3]!=f"{math.ceil(r['D']-.3):02d}{JAR_L[r['L']]}":
        raise ValueError(f"{r['pn']}: size {r['D']:g}x{r['L']:g} printed")
    if r.get('before') not in (None,r['cap'],r['V']):
        raise ValueError(f"{r['pn']}: {r['before']:g} uF printed")
    return r


JAR_V = (6.3,10.,16.,25.,35.,50.,63.,80.,100.)
JAR_X = ['4 5.7±0.3 4.3 4.3','5 5.7±0.3 5.3 5.3','6.3 5.7±0.3 6.6 6.6','6.3 7.7±0.3 6.6 6.6','8 6.5±0.5 8.3 8.3','8 10.5±0.5 8.3 8.3','10 7.7±0.3 10.3 10.3','10 10.5±0.5 10.3 10.3','10 13±0.5 10.3 10.3','12.5 13.5±0.5 13.0 13.0','12.5 16±0.5 13.0 13.0','0.01 CV']
F_JAR = freq(50,120,1000,10000)
JAR = dict(maker='JARSON',at=105,temp=(-55,105),mount='smd',tech=AL,spec='p. 1 "Specifications"',dims='p. 1 "Dimensions"',factors_loc='p. 1 "Frequency correction factor for ripple current"',decode=jarson,part=r'(?:FZ|XT|LZ)\d[A-Z][\dR]{3}M\d{4}',pages=(2,3),life_cond=SMD_LIFE,
    can=lambda r:({4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3,12.5:13.}[r['D']],*((.3,.3) if r['L'] in (5.7,7.7) else (.5,.5))),leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C')
JAR_ROW = lambda z:rf'(?:(?<![\d.])(?P<before>{num_}) )?(?<![\d.])(?P<D>4|5|6\.3|8|10|12\.5) (?P<L>5\.7|6\.5|7\.7|10\.5|13|13\.5|16) (?P<ripple>\d+) {z}(?P<tan>0\.\d+) (?P<pn>(?:FZ|XT|LZ)\d[A-Z]\w+)'
JAR_LIMIT = '; the column does not say max., read as the limit'
SERIES['JAR_FZ'] = JAR|dict(pages=(1,2),name='FZ',file='l/jar-FZ.pdf',url=LCSC+'ce0cb8c144924447ff9770ca6a12b48a.pdf',kind='aluminium electrolytic can, surface mount, very low impedance',row=JAR_ROW(f'(?P<z>{num_}) '),limit=JAR_LIMIT,
    life=lambda r:2000 if r['L']==5.7 else 3000 if (r['D'],r['L']) in ((6.3,7.7),(8.,6.5),(10.,7.7)) else 5000,factors=lambda r:F_JAR(.6,.7,.85,1.),ratio=lambda r:{25:at_V(JAR_V,(4,3,2,2,2,2,2,2,2))(r),55:at_V(JAR_V,(8,5,4,3,3,3,3,3,3))(r)},
    expect=[*JAR_X,'Correction Factor 0.6 0.7 0.85 1.0','4 3 2 2 2 2 2 2 2','8 5 4 3 3 3 3 3 3','5.7Lmm：2000H','10φx7.7L：3000H','8mm：5000H'])
SERIES['JAR_LZ'] = JAR|dict(name='LZ',file='l/jar-LZ.pdf',url=LCSC+'e1782a238e3535d7d8b0ebf8098e7f4e.pdf',revision=r'CAT\.2024D1',kind='aluminium electrolytic can, surface mount, low impedance',row=JAR_ROW(f'(?P<z>{num_}) '),limit=JAR_LIMIT,
    life=2000,factors=lambda r:F_JAR(.6,.75,.9,1.),ratio=lambda r:{25:at_V(JAR_V,(4,3,2,2,2,2,0,0,0))(r),55:at_V(JAR_V,(10,7,5,3,3,3,0,0,0))(r)},expect=[*JAR_X,'0.6 0.75 0.9 1.0','4 3 2 2 2 2','10 7 5 3 3 3','额定工作电压 2000 小时'])
XT_V = (6.3,10.,16.,25.,35.,50.,63.,100.)
SERIES['JAR_XT'] = JAR|dict(pages=(1,2),name='XT',file='l/jar-XT.pdf',url=LCSC+'0635969071324d00cc955780c6017a7c.pdf',kind='aluminium electrolytic can, surface mount, general purpose',row=JAR_ROW(''),ripple_Hz=120,no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',
    life=2000,factors=steps((1000,F_JAR(.7,1.,1.2,1.3)),(1e6,F_JAR(.8,1.,1.1,1.2))),ratio=lambda r:{25:at_V(XT_V,(4,4,3,2,2,2,2,3))(r),55:at_V(XT_V,(12,8,6,4,3,3,3,4))(r)},expect=[*JAR_X,'1000μF 0.7 1.0 1.2 1.3','1000μF 0.8 1.0 1.1 1.2','4 4 3 2 2 2 2 3','12 8 6 4 3 3 3 4','voltage for 2000 hours'])


# ---- SAMXON (Man Yue): one catalogue of 195 pages (page n of the file is printed n-2); voltages across, ruled cells merged over the rows ----
SX_D = {4.:'C',5.:'D',6.3:'E',8.:'F',10.:'G',12.5:'I',16.:'K',18.:'L'}
SX_L = {7.:'07',11.:'11',12.:'12',12.5:'1B',16.:'16',20.:'20',25.:'25',30.:'30',35.:'35',40.:'40'}
SX_LS = {5.4:'54',7.7:'77',10.2:'T2',10.5:'1K'}
SX_X = {(3,'z'):(72,121,((171,206,240),(304,339,373),(437,472,505))),(2,'z'):(71,121,((183,240,294),(381,438,492))),(1,'z'):(75,131,((228,347,462),)),(4,'r'):(71,121,((173,None,213),(272,None,313),(371,None,412),(470,None,511)))}


def sx_panels(*panels,xs=None):
    """(page, top, end, voltages) -> the panels of the ruled reader: one per voltage, all with the capacitance and its code at the left."""
    out = []
    for page,top,end,volts,*own in panels:
        cap,code_x,cols = own[0] if own else SX_X[len(volts),'z']
        for V,(size,z,ripple) in zip(volts,cols):
            out.append(dict(page=page,top=top,end=end,V=V,cols=dict(cap=cap,pf=code_x,size=size,**({'z':z} if z else {}),ripple=ripple)))
    return out


def samxon(key):
    def f(r):
        pf = f"{int(r['pf'])}"
        if abs(float(pf[:2])*10**int(pf[2])*1e-6/r['cap']-1)>1e-6:
            raise ValueError(f"{r['cap']:g} uF stands beside the code {pf}")
        smd = key[0]=='V'
        length = (SX_LS if smd else SX_L).get(r['L'])
        if length is None or r['D'] not in SX_D:
            return None          # the length has no code in the numbering table
        c = {v:k for k,v in NCHV.items()}[r['V']]
        return dict(r,pn=f"{'' if smd else 'E'}{key}{pf}M{c}{SX_D[r['D']]}{length}{'TR' if smd else 'RR'}")
    return f


def bands(*table):
    """Ripple factors by capacitance; None between the ranges the sheet names."""
    return lambda r:next((f for lo,hi,f in table if lo<=r['cap']<=hi),None)


def sx(key,p,panels,says,**k):
    SERIES['SX_'+key] = dict(maker='SAMXON',manufacturer='Man Yue',name=key,file='l/man-EGT.pdf',url=LCSC+'3d8fe1f76744aa579617f8d60853bfaa.pdf',doc='SAMXON Aluminum Electrolytic Capacitors 2017-2018 (catalogue, 195 pages; page n of the file is printed n-2)',first=p,last=p,ruled=sx_panels(*panels),
        decode=samxon(key),tech=AL,at=105,temp=(-40,105),spec=f'p. {p} "Specifications"',dims=f'p. {p}, the dimension drawing',factors_loc=f'p. {p} "Ripple current multiplier"',leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',expect=['0.01CV or 3','±20% at 120Hz',*says],
        notes=['The part number is put together from the numbering of the series (p. 17 and its own page): capacitance code in pF, M, voltage code, case size, '+('TR for tape' if key[0]=='V' else 'RR for bulk')+'; the table lists no part numbers.'])|k


SX_R = dict(mount='radial',kind='aluminium electrolytic, radial leads, low impedance',tan_top=1000,tan_rule='For capacitance value >1000 uF, add 0.02 per another 1000 uF',life_cond='rated voltage with the rated ripple current at 105 °C',pitch=lambda r:{5.:2.,6.3:2.5,8.:3.5,10.:5.,12.5:5.,16.:7.5,18.:7.5}[r['D']],
    longer=lambda r:2. if r['L']>=20 else 1.5,wider=.5,anode='; the longer lead is the anode')
SX_SAYS = ['add 0.02 per another 1000μF','(L <20) 1.5 (L ≥20) 2.0','(D <20) 0.5']
F100 = freq(50,120,300,1000,100000)
sx('GT',42,((43,148,418,V9[:3]),(43,477,736,V9[3:6]),(44,148,418,(63.,100.))),[*SX_SAYS,'0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','Z-25˚C / Z+20˚C 4 3 2 2 2 2 2 2','Z-40˚C / Z+20˚C 8 6 4 3 3 3 3 3','ΦD 5~6.3 8~10 12.5','6.3~10WV 4000h 6000h 8000h','16~100WV 5000h 7000h 10000h','F 2.5 3.5 3.5 5.0 5.0','15~33 0.45 0.55 0.70 0.90 1.00','39~330 0.60 0.70 0.85 0.95 1.00','390~1000 0.65 0.75 0.90 0.98 1.00','1200~3900 0.75 0.80 0.95 1.00 1.00'],
    **SX_R|dict(tan=at_V(X8,(.22,.19,.16,.14,.12,.1,.09,.08)),ratio=cold({6.3:4,10.:3,0:2},{6.3:8,10.:6,16.:4,0:3}),life=lambda r:at_most((6.3,(4000,5000)),(10,(6000,7000)),(18,(8000,10000)))(r)[r['V']>10],
        factors=bands((15,33,F100(.45,.55,.7,.9,1.)),(39,330,F100(.6,.7,.85,.95,1.)),(390,1000,F100(.65,.75,.9,.98,1.)),(1200,3900,F100(.75,.8,.95,1.,1.)))))
sx('GK',45,((46,148,369,V9[:3]),(46,427,557,(25.,))),[*SX_SAYS,'0.22 0.19 0.16 0.14','Z-25˚C / Z+20˚C 2 2 2 2','ΦD: 6.3 8 10 12.5','2000h 3000h 4000h 5000h','F 2.5 3.5 3.5 5.0 5.0','100~180 0.40 0.75 0.90 1.00','220~560 0.50 0.85 0.94 1.00','680~1800 0.60 0.87 0.95 1.00','2200~3900 0.75 0.90 0.95 1.00'],
    **SX_R|dict(kind='aluminium electrolytic, radial leads, very low impedance',tan=at_V(X8[:4],(.22,.19,.16,.14)),ratio={25:2},life=at_most((6.3,2000),(8,3000),(10,4000),(18,5000)),
        factors=bands((100,180,LYTIC(.4,.75,.9,1.)),(220,560,LYTIC(.5,.85,.94,1.)),(680,1800,LYTIC(.6,.87,.95,1.)),(2200,3900,LYTIC(.75,.9,.95,1.)))))
sx('SH',47,((48,146,458,V9[:3]),(48,515,740,V9[3:6])),[*SX_SAYS,'0.22 0.19 0.16 0.14 0.12 0.10','Z-25˚C / Z+20˚C 2 2 2 2 2 2','ΦD 6.3 8~16','5000h 6000h','F 2.5 3.5 3.5 5.0 5.0 7.5','100~180 0.40 0.75 0.90 1.00','220~560 0.50 0.85 0.94 1.00','680~1800 0.60 0.87 0.95 1.00','2200~3900 0.75 0.90 0.95 1.00','4700~8200 0.85 0.95 0.98 1.00'],
    **SX_R|dict(kind='aluminium electrolytic, radial leads, very low impedance',tan=at_V(X8[:6],(.22,.19,.16,.14,.12,.1)),ratio={25:2},life=at_most((6.3,5000),(16,6000)),
        factors=bands((100,180,LYTIC(.4,.75,.9,1.)),(220,560,LYTIC(.5,.85,.94,1.)),(680,1800,LYTIC(.6,.87,.95,1.)),(2200,3900,LYTIC(.75,.9,.95,1.)),(4700,8200,LYTIC(.85,.95,.98,1.)))))


def sk_life(r):
    k = (r['V']>6.3)+(r['V']>50)          # 6.3 V, 10 to 50 V, 63 to 100 V
    return 10000 if r['D']>10 or r['D']==10 and r['L']>=16 else (6000,7000,6000)[k] if r['D']<=6.3 else (8000,9000,8000)[k] if (r['D'],r['L'])==(8.,12.) else 9000 if r['D']==10 else (9000,10000,9000)[k]


sx('SK',49,((50,148,431,V9[:3]),(51,148,469,V9[3:6]),(52,148,533,V9[6:])),[*SX_SAYS[1:],'For capacitance ＞1000μF, add 0.02 per another 1000μF','0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08 0.08','Z-25˚C / Z+20˚C 2 2 2 2 2 2 2 2 2','6.3V 10~50V 63~100V','≤6.3 6000h 7000h 6000h','8 x 12 8000h 9000h 8000h','10 x 12.5 9000h 9000h 9000h','8 x 16, 8 x 20 9000h 10000h 9000h','F 2.0 2.5 3.5 3.5 5.0 5.0 7.5 7.5',
    '33~270 0.50 0.73 0.92 1.00','330~680 0.55 0.77 0.94 1.00','820~1800 0.60 0.80 0.96 1.00','2200~8200 0.70 0.85 0.98 1.00'],**SX_R|dict(kind='aluminium electrolytic, radial leads, very low impedance, long life',tan=at_V(X9,(.22,.19,.16,.14,.12,.1,.09,.08,.08)),ratio={25:2},life=sk_life,
        factors=bands((33,270,LYTIC(.5,.73,.92,1.)),(330,680,LYTIC(.55,.77,.94,1.)),(820,1800,LYTIC(.6,.8,.96,1.)),(2200,8200,LYTIC(.7,.85,.98,1.)))))
sx('RS',53,((54,148,596,V9[:3]),(55,148,545,V9[3:6]),(56,148,380,(63.,100.))),[*SX_SAYS,'0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','Z-25˚C / Z+20˚C 4 3 3 3 3 3 2 2','Z-40˚C / Z+20˚C 8 6 4 4 3 3 3 3','ΦD 6.3 8 10 12.5','3000h 4000h 5000h 7000h','F 2.5 3.5 3.5 5.0 5.0'],
    **SX_R|dict(factors=bands((0,180,f40),(220,560,f50),(680,1800,f60),(2200,3900,f75)),factors_loc='p. 56 "Ripple current multiplier"',tan=at_V(X8,(.22,.19,.16,.14,.12,.1,.09,.08)),ratio=lambda r:{25:at_V(X8,(4,3,3,3,3,3,2,2))(r),40:at_V(X8,(8,6,4,4,3,3,3,3))(r)},life=at_most((6.3,3000),(8,4000),(10,5000),(12.5,7000)),keep=lambda r:r['D']<=12.5))
sx('GY',57,((58,148,303,V9[:3]),(58,357,589,V9[3:6]),(58,640,744,(63.,100.))),[*SX_SAYS,'0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','Z-25˚C / Z+20˚C 4 3 2 2 2 2 2 2','Z-40˚C / Z+20˚C 8 6 4 3 3 3 3 3','ΦD 5~6.3 8~10 12.5~','6.3~10WV 4000h 6000h 8000h','16~100WV 5000h 7000h 10000h','F 2.5 3.5 3.5 5.0 5.0 7.5 7.5','3.3~10 0.42 0.60 0.80 1.00','22~33 0.55 0.75 0.90 1.00','47~330 0.70 0.85 0.95 1.00','470~1000 0.75 0.90 0.98 1.00','2200~15000 0.80 0.95 1.00 1.00'],
    **SX_R|dict(keep=lambda r:r['D']>5,tan=at_V(X8,(.22,.19,.16,.14,.12,.1,.09,.08)),ratio=cold({6.3:4,10.:3,0:2},{6.3:8,10.:6,16.:4,0:3}),life=lambda r:at_most((6.3,(4000,5000)),(10,(6000,7000)),(18,(8000,10000)))(r)[r['V']>10],
        factors=bands((3.3,10,LYTIC(.42,.6,.8,1.)),(22,33,LYTIC(.55,.75,.9,1.)),(47,330,LYTIC(.7,.85,.95,1.)),(470,1000,LYTIC(.75,.9,.98,1.)),(2200,15000,LYTIC(.8,.95,1.,1.)))))
SX_RA2 = (73,122,((185,242,296),(383,441,494)))
sx('RA',76,((77,148,227,(10.,16.),SX_RA2),(77,291,388,(25.,35.),SX_RA2),(77,447,602,(50.,63.,100.))),[*SX_SAYS[1:],'For capacitance ＞1000μF, add 0.02 per another 1000μF','-40 to +130˚C','0.20 0.16 0.14 0.12 0.10 0.09 0.15','Z-25˚C / Z+20˚C 3 2 2 2 2 2 2 3','Z-40˚C / Z+20˚C 6 4 3 3 3 3 3','ΦD 6.3 8-10 ≥12.5','1000h 2000h 4000h','F 2.5 3.5 3.5 5.0 5.0 7.5 7.5',
    '4.7 0.42 0.60 0.80 1.00','10~33 0.55 0.75 0.90 1.00','47~330 0.70 0.85 0.95 1.00','470~1500 0.75 0.90 0.98 1.00','2200~4700 0.80 0.95 1.00 1.00'],**SX_R|dict(kind='aluminium electrolytic, radial leads, 130 °C',temp=(-40,130),at=130,life_cond='rated voltage with the rated ripple current at 130 °C',
        tan=lambda r:{10.:.2,16.:.16,25.:.14,35.:.12,50.:.1,63.:.09}[r['V']],keep=lambda r:r['V']<=63,ratio=lambda r:{25:3 if r['V']==10 else 2,40:{10.:6,16.:4}.get(r['V'],3)},life=at_most((6.3,1000),(10,2000),(18,4000)),
        factors=bands((4.7,4.7,LYTIC(.42,.6,.8,1.)),(10,33,LYTIC(.55,.75,.9,1.)),(47,330,LYTIC(.7,.85,.95,1.)),(470,1500,LYTIC(.75,.9,.98,1.)),(2200,4700,LYTIC(.8,.95,1.,1.)))))
SX_S = dict(mount='smd',temp=(-55,105),life=2000,life_cond=SMD_LIFE,can=lambda r:({4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3}[r['D']],*((.2,.2) if r['L']==5.4 else (.3,.3))),mark=', side of the black mark on the can')
sx('VTD',185,((186,287,430,(6.3,10.,16.,25.),SX_X[4,'r']),(186,478,684,(35.,50.,63.,100.),SX_X[4,'r'])),['0.26 0.20 0.16 0.14 0.12 0.12 0.12 0.12','Z-25˚C / Z+20˚C 4 3 2 2 2 2 3 3','Z-40˚C / Z+20˚C 8 6 4 4 3 3 4 4','Test time : 2000 hours','–55 to +105˚C','Φ6.3 x 7.7 Φ8 x 6.2 Φ8 x 10.2 Φ10 x 10.2','B 6.6 8.3 8.3 10.3','L 7.7 6.2 10.2 10.2'],
    **SX_S|dict(kind='aluminium electrolytic can, surface mount, general purpose',ripple_Hz=120,no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',tan=at_V(X8,(.26,.2,.16,.14,.12,.12,.12,.12)),ratio=lambda r:{25:at_V(X8,(4,3,2,2,2,2,3,3))(r),40:at_V(X8,(8,6,4,4,3,3,4,4))(r)},
        can=lambda r:({6.3:6.6,8.:8.3,10.:10.3}[r['D']],*((.2,.2) if r['L']==7.7 else (.3,.3)))))
SX_Z5 = (67,99,((133,156,185),(218,241,270),(303,326,355),(388,411,440),(473,496,525)))
SX_Z4 = (72,114,((154,182,216),(256,283,317),(358,386,420),(460,488,522)))
sx('VZ2',189,((190,304,489,V9[:5],SX_Z5),(190,555,748,V9[5:],SX_Z4)),['0.22 0.19 0.16 0.14 0.12 0.10 0.08 0.08 0.08','Z-25˚C / Z+20˚C 2 2 2 2 2 2 2 2 2','Z-40˚C / Z+20˚C 3 3 3 3 3 3 3 3 3','Z-55˚C / Z+20˚C 4 4 4 3 3 3 3 3 3','Test time : 2000 hours','–55 to +105˚C','Φ4 x 5.4 Φ5 x 5.4 Φ6.3 x 5.4 Φ6.3 x 7.7 Φ8 x 6.2 Φ8 x 10.2 Φ10 x 10.2','B 4.3 5.3 6.6 6.6 8.3 8.3 10.3','L 5.4 5.4 5.4 7.7 6.2 10.2 10.2'],
    **SX_S|dict(kind='aluminium electrolytic can, surface mount, low impedance',tan=at_V(X9,(.22,.19,.16,.14,.12,.1,.08,.08,.08)),ratio=lambda r:{25:2,40:3,55:4 if r['V']<=16 else 3}))

# ---- CapXon: series sheet, copy hosted by LCSC. The four diameters whose code is seen on part names of the maker. ----
CPX_D = {5.:'C',6.3:'E',8.:'F',10.:'G'}


def capxon(series):
    def f(r):
        if r['D'] not in CPX_D or r['V']<10 or r['cap']>1000:
            return None
        return dict(r,pn=f"{series}{cap_code(r['cap'])}M{r['V']:03g}{CPX_D[r['D']]}{round(r['L']*10)}A")
    return f


CPX_V = V9[:7]+(100.,)
CPX_F = freq(50,120,400,1000,10000,50000)
SERIES['CPX_KF'] = dict(maker='CapXon',name='KF',file='l/cap-KF.pdf',url=LCSC+'9577a7ce058325e18fe4d0322334b8c3.pdf',decode=capxon('KF'),mount='radial',tech=AL,kind='aluminium electrolytic, radial leads, low impedance',at=105,temp=(-40,105),
    ruled=[dict(page=p,V=V,top=t,end=e,cols=dict(cap=65,size=114+d,ripple=165+d,z=217+d)) for p,vv,t,e in ((2,V9[:3],170,566),(3,V9[3:6],170,530),(4,(63.,100.),152,461)) for V,d in zip(vv,(0,155,310))],
    tan=at_V(CPX_V,(.18,.16,.14,.12,.1,.09,.08,.08)),leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',life=lambda r:3000 if r['D']<=6.3 else 4000 if r['D']==8 else 5000,life_cond='rated voltage at 105 °C',
    ratio=lambda r:{25:at_V(CPX_V,(4,3,3,3,3,3,2,2))(r),40:at_V(CPX_V,(8,6,4,3,3,3,3,3))(r)},factors=steps((10,CPX_F(.47,.59,.76,.85,.97,1.)),(100,CPX_F(.52,.62,.8,.89,.97,1.)),(1000,CPX_F(.58,.72,.84,.9,.98,1.))),factors_loc='p. 1 "Multiplier for Ripple Current vs. Frequency"',
    pitch=lambda r:{5.:2.,6.3:2.5,8.:3.5,10.:5.}[r['D']],longer=1.5,wider=.5,anode='; the longer lead is the anode',spec='p. 1 "Specifications"',dims='p. 1 "Diagram of Dimensions"',
    notes=['The sheet lists no order numbers and no numbering rule; the name is written the way the distributor that hosts the sheet writes the parts of this maker (series, capacitance code, M, voltage, C, E, F or G for 5, 6.3, 8 or 10 mm, length in 0.1 mm, A).'],
    expect=['I≦0.01 CV or 3 (μA)','After 2 minutes whichever is greater','D.F. (%)max. 18 16 14 12 10 9 8 8','Z+20℃ 4 3 3 3 3 3 2 2','Z+20℃ 8 6 4 3 3 3 3 3','5 - 6.3 φ 3000','8 φ 4000','≧ 10 φ 5000','CAP≦10 0.47 0.59 0.76 0.85 0.97 1','0.52 0.62 0.80 0.89 0.97 1','0.58 0.72 0.84 0.90 0.98 1','F 2.0 2.5 3.5 5.0 5.0','at 105℃ 100KHz','Max Impedance (Ω) at 20℃ 100KHz','±20%(120Hz,+20℃)','-40 to +105℃'])

# ---- Ymin: catalogue pages drawn without text, read by eye; copies hosted by LCSC ----
YM_D = {5.:'B',6.3:'C',8.:'D',10.:'E'}
YM_SURGE = {6.3:7.2,10.:11.5,12.:13.8,16.:18.4,25.:28.8,35.:41.,50.:58.,63.:73.,80.:92.}
YM_CAN = {5.:5.3,6.3:6.6,8.:8.3,10.:10.3}


def ymin(series,tail):
    """The numbering table on p. 1: series, diameter, length in 0.1 mm, voltage, capacitance, M, lead form and finish."""
    def f(r):
        if 'lc' in r and abs(r['lc']/min(max(.2*r['cap']*r['V'],300 if series[0]=='N' else 500),7500)-1)>.01:
            raise ValueError(f"{r['V']:g} V {r['cap']:g} uF: {r['lc']:g} uA is not 0.2 CV")
        return dict(r,pn=f"{series}{YM_D[r['D']]}{round(r['L']*10):03d}{ {12.:'1B'}.get(r['V']) or {v:k for k,v in NCHV.items()}[r['V']]}{cap_code(r['cap'])}M{tail}")
    return f


YM_F = freq(120,500,1000,5000,10000,20000,40000,100000,200000,500000)
YM = dict(maker='Ymin',esr_unit=1.,cell=('tan','esr','ripple'),surge=lambda r:YM_SURGE[r['V']],surge_cond='surge voltage, printed in brackets beside the rated voltage',surge_loc=None,spec='p. 2, table of the main data',dims='p. 2, dimension drawing and its table',factors_loc='p. 2, frequency factors',
    can=lambda r:(YM_CAN[r['D']],.5,.5),mark=', side of the mark on the can')
YM_NOTE = 'The pages of the sheet are drawings without text; the ratings were read by eye.'
YM_H = YM|dict(mount='smd',tech=HYB,leak=(.01,0.),leak_rule='I <= 0.01 CV, rated voltage applied for 2 minutes, 20 °C',ratio={25:2.,55:2.5},ratio_at='100 kHz',
    factors=lambda r:YM_F(.12,.2,.35,.5,.65,.7,.8,1.,1.,1.05) if r['cap']<47 else YM_F(.15,.3,.45,.6,.75,.8,.85,1.,1.,1.) if r['cap']<120 else YM_F(.15,.3,.45,.65,.8,.85,.85,1.,1.,1.),notes=[YM_NOTE])
YM_P = YM|dict(tech=POLY,cell=('lc','tan','esr','ripple'),leak_rule='rated voltage applied for 2 minutes, 20 °C',at=105,temp=(-55,105),life=5000,life_cond='rated voltage at 105 °C',factors=freq(120,1000,10000,100000,500000)(.05,.3,.7,1.,1.),
    notes=[YM_NOTE,'The part number is put together from the numbering table on p. 1; TM is the coated and printed can.'])
for name,code_,sha,top,life,by_eye in (
        ('VHT','28f45849447dd4b41acc4af8ed52d3da','05bba8be71017a5281a40aaf223c1c0ea048045673a3d2231492407781da3f80',125,4000,{
            3:'10 220 6.3x5.8 0.16 45 950; 10 470 6.3x7.7 0.16 27 1450; 16 100 6.3x5.8 0.16 45 950; 16 270 8x10.5 0.16 22 1700; 16 470 10x10.5 0.16 18 3000; 25 100 6.3x7.7 0.14 30 1400; 25 220 8x10.5 0.14 27 1600; 25 330 10x10.5 0.14 20 2800; 25 1000 10x17 0.14 12 4100',
            4:'35 47 6.3x5.8 0.12 60 900; 35 100 6.3x7.7 0.12 35 1400; 35 220 8x10.5 0.12 27 1600; 35 470 10x10.5 0.12 20 2800; 35 680 10x13 0.12 16 3000; 50 47 8x10.5 0.10 30 1250; 50 100 10x10.5 0.10 25 1600'}),
        ('VHU','6329738dc72ae2dc74b29135da33f854','19c2588032958fc79cbaf8134c3d8357b355ac4397ebce8a5a56ce455e473e72',135,4000,{
            3:'16 82 6.3x5.8 0.14 60 1050; 16 1000 10x10.5 0.14 20 2000; 25 100 6.3x7.7 0.14 40 1200; 25 220 8x10.5 0.14 22 1600; 25 470 10x10.5 0.14 20 2000; 25 1000 10x17 0.14 16 2850; 35 150 8x10.5 0.12 22 1600; 35 220 8x10.5 0.12 22 1600; 35 330 10x10.5 0.12 20 2000; '
              '35 470 10x13 0.12 17 2400; 50 68 8x10.5 0.10 30 1250; 50 100 10x10.5 0.10 25 1600; 50 220 10x17 0.10 19 2550'}),
        ('VGY','e75541c581de908d58d9846169f5b215','4e4615d3c70e046fe53f923ec5ae59f702f45e36504b75c416c95ce69cc3b06f',105,10000,{
            3:'10 100 6.3x5.8 0.16 45 1600; 16 100 6.3x7.7 0.16 27 2200; 16 270 8x10.5 0.16 22 2500; 16 470 10x10.5 0.16 18 2600; 25 47 6.3x5.8 0.14 50 1300; 25 100 6.3x7.7 0.14 30 2000; 25 220 8x10.5 0.14 27 2300; 25 330 10x10.5 0.14 20 2500; 35 47 6.3x5.8 0.12 60 1300; '
              '35 100 6.3x7.7 0.12 35 2000; 35 150 8x10.5 0.12 27 2300; 35 270 10x10.5 0.12 20 2500',
            4:'50 22 6.3x5.8 0.10 80 1100; 50 47 8x10.5 0.10 30 1800; 50 100 10x10.5 0.10 28 2000; 63 33 8x10.5 0.08 40 1600; 63 100 10x13 0.08 20 2600; 80 39 10x10.5 0.08 35 1700'}),
        ('VHX','04eb96b57d77c9a9dc03b7d75e9a22f3','e7a4f6128f31f45c5bb2dc0bc5f504616e7bcf4108ee6454827ace678d85ecee',105,lambda r:2000 if r['D']<=6.3 else 5000,{
            3:'16 100 6.3x5.8 0.16 45 1600; 16 270 6.3x7.7 0.16 27 2200; 16 470 8x10.5 0.16 22 2500; 16 1000 10x13 0.16 15 3200; 25 150 6.3x7.7 0.14 30 2000; 25 330 8x10.5 0.14 27 2300; 25 680 10x10.5 0.14 20 2500; 25 1000 10x13 0.14 16 3000; 35 68 6.3x7.7 0.12 35 2000; 35 100 6.3x5.8 0.12 60 1300',
            4:'35 330 8x10.5 0.12 27 2300; 35 470 10x10.5 0.12 20 2500; 50 56 6.3x7.7 0.10 40 1800; 50 100 8x10.5 0.10 30 2100; 50 220 10x10.5 0.10 25 2300; 63 100 10x10.5 0.08 30 2100; 80 33 8x10.5 0.08 45 1600'})):
    SERIES['YM_'+name] = YM_H|dict(name=name,file=f'l/ymi-{name}.pdf',url=LCSC+code_+'.pdf',seen=sha,by_eye=by_eye,decode=ymin(name,'VCG'),at=top,temp=(-55,top),life=life,life_cond=f'rated voltage with the rated ripple current at {top} °C',
        kind='conductive polymer hybrid aluminium electrolytic can, surface mount'+(f', {top} °C' if top>105 else ''))
SERIES['YM_VPL'] = YM_P|dict(name='VPL',file='l/ymi-VPL.pdf',url=LCSC+'aa4d3db842ca5c9da2e69017b8152d25.pdf',seen='301440266bd7ae05a096dfc64166b6df1f2448c19dbc7fb1cba0497b611c0c78',decode=ymin('VPL','VTM'),mount='smd',kind='conductive polymer aluminium solid can, surface mount',by_eye={
    3:'6.3 220 5x5.8 500 0.08 20 2400; 6.3 330 6.3x5.8 500 0.08 18 2800; 6.3 470 6.3x7.7 592 0.08 8 4800; 6.3 820 8x7.7 1033 0.08 12 4200; 6.3 1000 8x9 1260 0.08 8 5600; 6.3 1500 10x10.5 1890 0.09 8 6300',
    5:'10 2200 10x12.5 4400 0.10 8 6400; 12 270 6.3x7.7 648 0.08 16 3200; 12 1000 8x12.5 2400 0.08 10 5200; 16 100 6.3x5.8 500 0.08 30 2100; 16 220 6.3x7.7 704 0.08 20 2850',
    7:'25 220 8x7.7 1100 0.08 30 2550; 25 330 8x10 1650 0.08 16 4000; 25 330 10x8.5 1650 0.08 16 4100; 25 560 10x10.5 2800 0.08 16 4500; 35 47 6.3x5.8 500 0.12 60 1650; 35 82 8x12.5 574 0.12 30 3200'})
SERIES['YM_NPL'] = YM_P|dict(name='NPL',file='l/ymi-NPL.pdf',url=LCSC+'5caacc2bd9a6bef993df50cd1a5e2d66.pdf',seen='988f49b4f18af09981fb9f218da1601f66074af12d339b546a333277c5ea95db',decode=ymin('NPL','JTM'),mount='radial',kind='conductive polymer aluminium solid capacitor, radial leads',
    pitch=lambda r:{5.:2.,6.3:2.5,8.:3.5,10.:5.}[r['D']],longer=1.,wider=.5,by_eye={
    3:'6.3 330 6.3x5.7 416 0.08 18 2800; 6.3 470 6.3x7 592 0.08 8 4800; 6.3 560 8x8 706 0.08 8 5600; 6.3 820 8x8 1033 0.08 8 5600; 6.3 1000 8x8 1260 0.08 8 5600; 6.3 1500 10x12 1890 0.09 8 6500',
    6:'16 100 6.3x7 320 0.08 20 2850; 16 270 6.3x8 864 0.08 15 3500; 16 470 8x8 1504 0.08 20 3300; 16 560 8x9 1792 0.08 12 4700; 16 1000 10x9 3200 0.08 12 5200',
    7:'25 100 6.3x5.7 500 0.08 40 1900; 25 220 6.3x8 1100 0.08 16 3500; 25 330 8x9 1650 0.08 16 4000; 25 470 10x12 2350 0.08 16 4700; 25 820 10x12 4100 0.08 16 4700'})

# ---- Vishay 180 CPS: solid polymer, order codes in the table ----
CPS_V = {'70':35.,'73':6.3,'74':10.,'75':16.,'76':25.,'77':4.}
CPS_CAN = {(5.3,5.7):(5.,5.5,6.),(6.6,5.9):(6.3,6.8,6.),(6.6,7.7):(6.3,6.8,8.),(8.4,6.7):(8.,8.6,7.),(8.4,12.):(8.,8.6,12.5),(10.4,7.7):(10.,10.6,8.),(10.4,12.6):(10.,10.6,12.7)}


def cps(r):
    """MAL2180 97 and three digits: the voltage, then the rating; 20 V (9720x) and 2.5 V (9725x, 9726x) share the first digit. The leakage current is 0.2 CV, 0.3 CV for the 6.6 x 7.7 mm can, or a floor by can size."""
    c = r['pn']
    V = CPS_V.get(c[1:3]) or {'0':20.,'5':2.5,'6':2.5}[c[3]]
    cv = .2*r['cap']*V
    if min(abs(r['lc']/cv-1),abs(r['lc']/cv-1.5))>.01 and not (r['lc'] in (300.,500.,600.) and r['lc']>.9*cv):
        raise ValueError(f"{c}: {r['lc']:g} uA is neither 0.2 nor 0.3 x {r['cap']:g} uF x {V:g} V nor a floor above it")
    return dict(r,V=V,D=CPS_CAN[r['D'],r['L']][0],seat=CPS_CAN[r['D'],r['L']][1:],pn=f'MAL2180{c}',shown=f'MAL2180{c}')


SERIES['180CPS'] = VI_|dict(wanted=[(2.5,560),(4,560),(6.3,330),(6.3,820),(10,150),(16,100),(16,330),(20,390),(25,180),(25,330),(35,22),(35,82),(35,120)],least=17,name='180 CPS',tech=POLY,file='l/vis-180.pdf',url=LCSC+'69d464fa815f4580a6093da513aaf0ab.pdf',kind='conductive polymer aluminium solid can, surface mount',mount='smd',revision='15-Jul-16',pages=(5,6),
    part=r'97\d{3}E3',row=rf'(?P<cap>\d+) (?P<D>{num_}) x {num_} x (?P<L>{num_}) (?P<ripple>\d+) (?P<lc>\d+) (?P<tan>0\.\d+) (?P<z>0\.\d+) (?P<pn>97\d{{3}}E3)',decode=cps,
    esr_unit=1e3,table='Table 5',spec='p. 6 Table 6 and p. 1',surge=lambda r:sig(1.15*r['V']),surge_cond='1.15 x rated voltage, for short periods',surge_method='computed',leak_rule='after 2 minutes at the rated voltage, 20 °C',
    life=2000,life_cond='rated voltage at 105 °C',life_loc='p. 6 Table 7',dims='p. 3 Table 1',can=lambda r:(r['seat'][0],None,sig(r['seat'][1]-r['L'])),mark=', side of the bar on the can',
    no_land='the lands of the sheet are not stored: p. 3 Fig. 3 calls the length of a land a and the gap c, and the values of p. 4 Table 3 only fit the cans when a is the gap and c the width; ',
    notes=['Useful life at 105 °C: 2500 h; endurance 6000 h at 95 °C, 20000 h at 85 °C (p. 6 Table 7).'],
    expect=['Surge voltage for short periods IEC 60384-18','180 CPS 0506 - 1013 2500 2000 6000 20 000 63 000','5.3 x 5.3 x 5.7 0506 5.5 5.5 6.0 5.0','6.6 x 6.6 x 5.9 0606 6.8 6.8 6.0 6.3','6.6 x 6.6 x 7.7 0608 6.8 6.8 8.0 6.3','8.4 x 8.4 x 6.7 0807 8.6 8.6 7.0 8.0','8.4 x 8.4 x 12 0812 8.6 8.6 12.5 8.0','10.4 x 10.4 x 7.7 1008 10.6 10.6 8.0 10','10.4 x 10.4 x 12.6 1013 10.6 10.6 12.7 10','CR Rated capacitance at 100 Hz, tolerance ± 20 %','L0: base lifetime specified at maximum operating temperature with applied the DC voltage'])

# ---- Changzhou Huawei ("Chang"): sheets hosted by LCSC, which writes one order number of each series; only the size of that number is taken ----
CHG = dict(maker='Changzhou Huawei',manufacturer='Changzhou Huawei Electronics',tech=AL,at=105,life_cond='rated voltage at 105 °C',spec='p. 1 table of the performance characteristics')


def chang(D,L,shape):
    def f(r):
        if (r['D'],r['L'])!=(D,L):
            return None
        return dict(r,pn=shape.format(V={v:k for k,v in NCHV.items()}[r['V']],cap=cap_code(r['cap'])))
    return f


def chang_note(pn,size):
    return f'The sheet has no numbering rule. The name follows the one order number the distributor that hosts the sheet writes for this can, {pn}, with the codes of voltage and capacitance changed; so only the {size} mm cans of the table are stored.'


VB_V = (6.3,10.,16.,25.,35.,50.)
SERIES['CHG_VB'] = CHG|dict(name='VB',file='l/hua-VB.pdf',url=LCSC+'a92e5f1ba719fe4409654ca6eb1f8dad.pdf',kind='aluminium electrolytic can, surface mount, low impedance',mount='smd',temp=(-55,105),decode=chang(6.3,7.7,'VB{V}{cap}ME077000CE0'),
    ruled=[dict(page=2,top=462,end=692,V=V,cols=dict(cap=44,size=x,z=y,ripple=w)) for V,x,y,w in zip(VB_V,(74,160,245,331,416,497),(106,192,277,363,448,532),(133,218,303,389,472,561))],
    tan=at_V(VB_V,(.26,.2,.16,.14,.12,.12)),leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',life=2000,ratio=lambda r:{25:3 if r['V']==6.3 else 2,40:at_V(VB_V,(5,4,4,3,3,3))(r)},factors=freq(50,120,300,1000,10000)(.35,.5,.64,.83,1.),factors_loc='p. 2 "Frequency coefficient of ripple current" (10 kHz and above)',
    can=lambda r:(6.6,.3,.3),mark=', side of the black mark on the can',dims='p. 2 "Dimensions"',notes=[chang_note('VB1V101ME077000CE0','6.3 x 7.7')],
    expect=['UR (V) 6.3 10 16 25 35 50','tgδ 0.26 0.20 0.16 0.14 0.12 0.12','application of rated voltage at 105℃','Z(-25℃)/Z(+20℃) 3 2 2 2 2 2','Z(-40℃)/Z(+20℃) 5 4 4 3 3 3','0.35 0.50 0.64 0.83 1.00','B 4.3 5.3 6.6 6.6 8.3 10.3','L 5.4 5.4 5.4 7.7 10.5 10.5','(105℃, 100kHz)','-55℃ ~+105℃','±20%（20℃，120Hz）'])
GF_X = ((121,162,200),(243,284,320),(361,402,440),(480,521,559))
GF_Y = ((118,160,198),(240,281,320),(362,403,442),(483,525,564))
SERIES['CHG_GF'] = CHG|dict(name='GF',file='l/hua-GF.pdf',url=LCSC+'3ddfa539caac9fcd0376e6eeab548276.pdf',kind='aluminium electrolytic, radial leads, low ESR',mount='radial',temp=(-40,105),decode=chang(8.,11.5,'GF{V}{cap}MF115A00CV0'),
    ruled=[dict(page=p,top=t,end=e,V=V,cols=dict(cap=c,size=x,esr=y,ripple=w)) for p,t,e,vs,X,c in ((2,256,770,(6.3,10.,16.,25.),GF_X,42),(3,592,785,(35.,50.,63.,100.),GF_Y,38),(4,50,310,(35.,50.,63.,100.),GF_Y,38)) for V,(x,y,w) in zip(vs,X)],esr_unit=1e3,
    tan=at_V(X8,(.22,.19,.16,.14,.12,.1,.09,.08)),leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',life=3000,ratio=lambda r:{25:at_V(X8,(4,3,2,2,2,2,2,2))(r),40:at_V(X8,(8,6,6,4,3,3,3,3))(r)},
    factors=steps((180,freq(120,1000,10000,100000)(.4,.75,.9,1.)),(560,freq(120,1000,10000,100000)(.5,.85,.94,1.)),(1800,freq(120,1000,10000,100000)(.6,.87,.95,1.))),factors_loc='p. 2 "Frequency coefficient"',pitch=3.5,pitch_tol=None,longer=1.5,wider=.5,anode='; the longer lead is the anode',dims='p. 1 "Case size"',
    notes=[chang_note('GF1C471MF115A00CV0','8 x 11.5'),'The sheet prints "11.50Hz" as the frequency of the dissipation factor and of the impedance ratio; taken as 120 Hz, the frequency it gives for the capacitance.'],
    expect=['tgδ 0.22 0.19 0.16 0.14 0.12 0.10 0.09 0.08','4 3 2 2 2 2 2 2 3 5 6','8 6 6 4 3 3 3 3','Load life 2000h 3000h 4000h','F 2.0 2.5 3.5 5.0 5.0 7.5','~180 0.40 0.75 0.90 1.00','220~560 0.50 0.85 0.94 1.00','680~1800 0.60 0.87 0.95 1.00','(120Hz, +20°C)','φD×L(mm)','at 105℃ 100KHz','at 20℃ 100KHz'])

# ---- product sheets of a single part: its row is typed here, and every number of it is looked up in the text of the sheet ----
def one(pn):
    return lambda r:dict(r,pn=pn,shown=pn)


OCS = 'aluminium electrolytic can, surface mount'
ACM = dict(maker='ACMECON',mount='smd',tech=AL,at=105,temp=(-55,105),surge_cond='surge voltage',leak_rule='after 2 minutes, 20 °C',life_cond='rated voltage at 105 °C',ratio={25:2.,55:3.},spec='p. 1 "Performance"',table='"Performance"',factors_loc='p. 1 "Ripple Current and Frequency Multipliers"',dims='p. 1 "Dimension & Marking"',
    can=lambda r:({8.:8.3,10.:10.3}[r['D']],.5,.5),mark=', side of the black mark on the can')
for key,series,pn,url,sha,row,more in (
        ('ACM_GVZ','GVZ','GVZ1J107M1010CN','f328252c0543108f350f79b123c7b432','0f8188aa65e405cf0ccb10bb4cf3a1ec0b77b1527b2794298d1f0d188a72f8b6','63 100 10x10.5 63 0.10 0.25 450',
         dict(cell=('lc','tan','z','ripple'),kind=OCS+', low impedance',surge=72.5,life=3000,factors=freq(120,1000,10000,100000)(.65,.85,.95,1.),expect=['72.5 VDC','ILC≤ 63 uA','≤ 0.10','≤ 0.25','450 mA (100kHz, 105℃)','(100kHz, 20℃)','0.65 0.85 0.95 1.00','10.3 10.3 11 10.0 4.7 10.5 ±0.5','3,000 Hrs at 105℃; VR'.replace(',',''),'Z(-25℃)/ Z(+20℃) 2','Z(-55℃)/ Z(+20℃) 3'])),
        ('ACM_GVE','GVE','GVE1J107M1010CN','e1b3f33bea088d9c15508da25fce47eb','8f94b9828705e3d890fc0dabbaaff265363a7894e559a92f2b54458fc1438bb3','63 100 10x10.5 63 0.12 0.35 400',
         dict(cell=('lc','tan','z','ripple'),kind=OCS+', low impedance',surge=72.5,life=3000,factors=freq(120,1000,10000,100000)(.65,.85,.95,1.),expect=['72.5 VDC','ILC≤ 63 uA','≤ 0.12','≤ 0.35','400 mA (100kHz, 105℃)','(100kHz, 20℃)','0.65 0.85 0.95 1.00','10.3 10.3 11 10.0 4.7 10.5 ±0.5','3000 Hrs at 105℃; VR','Z(-25℃)/ Z(+20℃) 2','Z(-55℃)/ Z(+20℃) 3'])),
        ('ACM_GVT','GVT','GVT1V227M0810CN','a406d157bf55296cca209a72a938697f','100039da3e9d9cff6df767b334ae35812a8cdd05a8436a3f530150c09c9b6c7b','35 220 8x10.5 77 0.16 190',
         dict(cell=('lc','tan','ripple'),kind=OCS+', general purpose',surge=40.3,life=2000,ripple_Hz=120,no_esr='the sheet gives no ESR and no impedance in ohm, only impedance ratios at low temperature',factors=freq(50,120,1000,10000)(.8,1.,1.2,1.3),expect=['40.3 VDC','ILC≤ 77 uA','≤ 0.16','190 mA (120Hz, 105℃)','0.80 1.00 1.20 1.30','8.3 8.3 9 8.0 3.1 10.5 ±0.5','2000 Hrs at 105℃; VR','Z(-25℃)/ Z(+20℃) 2','Z(-55℃)/ Z(+20℃) 3']))):
    SERIES[key] = ACM|dict(name=series,file=f"l/{key.lower().replace('_','-').replace(series.lower(),series)}.pdf",url=LCSC+url+'.pdf',seen=sha,by_eye={1:row},decode=one(pn),last=1,revision=r'20\d\d-\d\d-\d\d')|more|dict(expect=[pn,*more['expect']])
SERIES['KNS_RX'] = dict(revision=r'2022/5/24',maker='KNSCHA',name='RX',file='l/kns-RX.pdf',url=LCSC+'1d2aed6e1b087bc89e7967c5b536767f.pdf',seen='7de711f0047da903de5715ea96eabbd4c3f174b6e5dfcfdaf48050b907cc4f5a',by_eye={4:'25 220 6.3x7.7 55 0.14 0.26 600'},cell=('lc','tan','z','ripple'),decode=one('RX220UF25V90RV0108'),
    mount='smd',tech=AL,kind=OCS+', low impedance',at=105,temp=(-55,105),surge=28.8,surge_cond='surge voltage',leak_rule='after 2 minutes, 20 °C',life=2000,life_cond='rated voltage at 105 °C',ratio={25:2.,55:3.},factors=freq(50,120,1000,10000)(.5,.65,.9,1.),factors_loc='p. 4 "Ripple Current and Frequency Multipliers" (10 kHz and above)',
    spec='p. 4 "Performance"',table='"Performance"',dims='p. 4 "Product Dimensions"',can=lambda r:(6.6,.3,.3),mark=', side of the black mark on the can',
    expect=['ＲＸ２2０ＵＦ２５Ｖ９０ＲＶ０１０８','28.8VDC','ILEAK ≤ 55µA','≤ 0.14 (120Hz,20℃)','≤ 0.26Ω (100KHz,20℃)','600 mA (100KHz,105℃)','0.50 0.65 0.90 1.00','Z(-25℃) / Z(+20℃) 2','Z(-55℃) / Z(+20℃) 3','L 7.7±0.3','A 6.6','2000 Hrs at 105℃; VR','220 µF (120Hz,20℃)'])
SERIES['TAI_VVD'] = dict(revision=r'2023\.11\.24',maker='Taiyo Yuden',name='VVD',file='l/tai-RAV.pdf',url=LCSC+'88ac69941dcc9e208afb9147f351c0d3.pdf',seen='2daece0d3e8857acb06be2c472450ad6c5fb3efcd4c2d32fe5f452a0927c1616',by_eye={1:'35 220 8x10 77 0.12 0.16 600'},cell=('lc','tan','esr','ripple'),esr_unit=1e3,decode=one('RAVVD221M1GEH0002U'),
    mount='smd',tech=AL,kind=OCS+', low ESR, automotive',at=105,temp=(-55,105),leak_rule='after 2 minutes; the sheet writes "(min)" beside this value',small='measuring frequency and temperature not given',ratio_at='a frequency the sheet does not give',life=5000,life_cond='105 °C; the sheet names no voltage or ripple current',ratio={25:2.,40:3.,55:3.},spec='p. 1 "Products characteristics table"',table='"Products characteristics table"',dims='p. 1 "External Dimensions"',
    can=lambda r:(None,.5,.5),mark=', side of the black mark on the can',notes=['Previous part number: RVD-35V221MG10UQ-R2, of ELNA, whose name the drawing carries (p. 1).','The sheet gives neither frequency nor temperature for the capacitance and the dissipation factor, and no frequency for the impedance ratio.'],
    expect=['RAVVD221M1GEH0002U (Previous PN: RVD-35V221MG10UQ-R2)','220 uF ± 20 %','35 V','tanδ (max) 0.12','-55 to +105 ℃','77 uA at 2 min','600 mArms at 100k Hz / 105 ℃','0.16 Ω at 100k Hz / 20 ℃','5000 hr at 105 ℃','10 ±0.5 mm'])
TOP = dict(revision=r'20\d\d\.\d\d\.\d\d',maker='TOPAZCON',mount='radial',tech=AL,at=105,temp=(-40,105),cell=('lc','tan','z','ripple'),surge=40.,surge_cond='surge voltage',leak_rule='after 2 minutes, 20 °C',life_cond='load life at 105 °C',spec='p. 3 "Characteristics"',table='"Characteristics"',factors_loc='p. 3 "Rated ripple current multipliers"',dims='p. 3 "Dimensions"',longer=2.,wider=.5,anode='; the longer lead is the anode')
SERIES['TOP_LJ'] = TOP|dict(name='LJ',file='l/top-ELJ.pdf',url=LCSC+'fa88407480a9c14d29f67613089d342e.pdf',seen='8437e6e02941ab0a993bb77e7e50155b39dc0c819070f3b231620a93747112da',by_eye={3:'35 100 6.3x11 35 0.12 0.4 355'},decode=one('ELJ1V101M061100Y'),kind='aluminium electrolytic, radial leads, low impedance, long life',life=5000,pitch=2.5,factors=freq(120,1000,10000,100000)(.4,.75,.9,1.),
    expect=['ELJ1V101M061100Y','LJ 100 20 35 40 105 6.3 11 35 0.12 355 0.4 5000','6.3 11 2.5 0.50 -1/+2','0.40 0.75 0.90 1.00','at 20℃,100K Hz','105 ℃ ,100K Hz','at 20℃, 120 Hz','-40 ℃ / 105 ℃'])
SERIES['TOP_LF'] = TOP|dict(name='LF',file='l/top-ELF.pdf',url=LCSC+'42f258d478e4737ebc70d402e9dcfa2f.pdf',seen='d824b45fdecbb894b1300f72b555eb5459ef54902ab80d11b59266b144feaf4f',by_eye={3:'35 470 8x16 164.5 0.12 0.13 1280'},decode=one('ELF1V471M081600I'),kind='aluminium electrolytic, radial leads, low impedance',life=3000,pitch=3.5,factors=freq(120,1000,10000,100000)(.5,.85,.94,1.),
    expect=['ELF1V471M081600I','LF 470 20 35 40 105 8 16 164.5 0.12 1280 0.13 3000','8 16 3.5 0.60 -1/+2','0.50 0.85 0.94 1.00','at 20℃,100K Hz','105 ℃ ,100K Hz'])
SERIES['SUS_CD'] = dict(doc="Su'scon CD series approval sheet, version A00; it prints SEP.18.2026 as date of issue, 2026.09.21 as first release and 2023-02-24 on the stamps",maker="Su'scon",name='CD',file='l/sus-CD.pdf',url=LCSC+'a84fee71468221268df16868b0368073.pdf',seen='acd827e4c1e1e44edc0ea29d3167e3565d10b6709be0f2ad7ea7abdba75b2762',by_eye={5:'35 220 8x10 77 0.13 0.170 450'},cell=('lc','tan','z','ripple'),z_cond='100 kHz, 25 °C',decode=one('CD035M221F10PC97V00A'),
    mount='smd',tech=AL,kind=OCS+', low impedance, automotive',at=105,temp=(-55,105),surge=40.3,surge_cond='surge voltage',leak_rule='after 2 minutes at the rated voltage, 20 °C',life=3000,life_cond='rated voltage at 105 °C',ratio={25:2.,55:3.},factors=freq(120,1000,10000,100000)(.6,.85,.95,1.),factors_loc='p. 5 "Frequency Coefficient of Permissible Ripple Current"',
    spec='p. 5 "Specification"',table='"Electric Characteristics"',dims='p. 5 "Dimensions"',can=lambda r:(8.3,.5,.5),mark=', side of the black mark on the can',
    expect=['SEP.18.2026','2026.09.21','2023-02-24','CD035M221F10PC97V00A 220 ±20 35 40.3 105 8*10 77 13 450 0.170 3000','tan δ （MAX) 0.30 0.26 0.22 0.16 0.13','Z(-25℃)/Z(20℃） 4 3 2 2 2','Z(-55℃)/Z(20℃） 8 5 4 3 3','>150 0.60 0.85 0.95 1.00','B 4.3 5.3 6.6 6.6 8.3 8.3','at 20℃, 120 Hz','at 105℃, 100K Hz','suffix code "A" is specially offered for automotive'])

# ---- APAQ AP-CON: two-page series sheets, copies hosted by LCSC. The approval sheets of the maker (AR5K, AREP, AV5K, AVCA) forbid use of their contents and are not used. ----
APQ_V = {'2R5':2.5,'6R3':6.3,'7R3':7.5,'120':12.,'160':16.,'250':25.,'350':35.,'500':50.,'630':63.,'800':80.,'101':100.}
APQ_SURGE = {2.5:2.9,6.3:7.2,7.5:8.6,12.:13.8,16.:18.4,25.:28.8,35.:40.3,50.:57.5,63.:72.5,80.:92.,100.:115.}
APQ_R = {'05X7':(5.,7.),'05X8':(5.,8.),'05A0':(5.,10.),'05A1':(5.,11.),'06X6':(6.3,6.),'06X8':(6.3,8.),'06A0':(6.3,10.),'06A1':(6.3,11.),'06A4':(6.3,14.),'08X8':(8.,8.),'08A2':(8.,12.),'08A6':(8.,16.),'10A2':(10.,12.)}
APQ_S = {'0506':(5.,5.8,5.3,.2),'0645':(6.3,4.3,6.6,.2),'0606':(6.3,5.8,6.6,.2),'0610':(6.3,9.7,6.6,.3),'0807':(8.,6.8,8.3,.2),'0810':(8.,9.7,8.3,.3),'0812':(8.,12.,8.3,.5),'1012':(10.,12.3,10.3,.2)}


def apaq(sizes):
    def f(r):
        m = re.fullmatch(r'(\w{3})A[VR]\w\w(\d{3})M(\w{4})',r['pn'])
        if m[3]!=r['size'] or abs(code(m[2])/r['cap']-1)>.02:
            raise ValueError(f"{r['pn']} beside {r['cap']:g} uF, size {r['size']}")
        if r['size'] not in sizes:
            raise ValueError(f"{r['pn']}: size {r['size']} is not in the table of dimensions")
        return dict(r,V=APQ_V[m[1]],D=sizes[r['size']][0],L=sizes[r['size']][1],shown=r['pn'])
    return f


APQ = dict(maker='APAQ',tech=POLY,at=105,temp=(-55,105),pages=(2,),part=r'\d\w\dA[VR]\w\w\d{3}M',row=r'(?P<cap>\d+) (?P<size>\d\d\w\d) (?P<lc>\d+) (?P<esr>\d+) (?P<ripple>\d+) (?P<pn>\w+)',esr_unit=1.,esr_cond='100 kHz to 300 kHz, 20 °C',
    leak_rule='after 2 minutes, 20 °C',life_cond='rated voltage at 105 °C',surge=lambda r:APQ_SURGE[r['V']],surge_cond='surge voltage at 105 °C, printed in brackets below the rated voltage',surge_loc='p. 2 ratings table',dims='p. 1 "Dimensions and Marking"',spec='p. 1 "Specification"')
APQ_SMD = dict(mount='smd',kind='conductive polymer aluminium solid can, surface mount',tan=.12,tan_by_V=False,can=lambda r:(APQ_S[r['size']][2],APQ_S[r['size']][3],APQ_S[r['size']][3]),mark=', side of the bar on the can',decode=apaq(APQ_S))
APQ_SAYS = ['Rated voltage X 1.15 (at 105°C)','(at 20°C after 2 mins.)','±20% (M)']
SERIES['APQ_AVEA'] = APQ|APQ_SMD|dict(name='AVEA',file='l/apq-AVEA.pdf',url=LCSC+'0dba2b74cd5de128cd271d225077de32.pdf',life=2000,expect=[*APQ_SAYS,'0.12 max. (at 20°C 120Hz)','105°C, 2000hrs, rated voltage applied','0506 5.0 5.8 0.2 0.00~0.20 5.3','0645 6.3 4.3 0.2','0606 6.3 5.8 0.2 0.00~0.20 6.6','0610 6.3 9.7 0.3','0807 8.0 6.8 0.2 0.00~0.20 8.3','0810 8.0 9.7 0.3'])
SERIES['APQ_AVHA'] = APQ|APQ_SMD|dict(name='AVHA',file='l/apq-AVHA.pdf',url=LCSC+'1c28e1bd0d0e5df45017228e20eacc98.pdf',life=5000,wanted=[(25,100),(25,330),(25,470),(35,47),(35,150),(35,330),(50,47),(50,120),(50,220),(63,47),(63,68),(80,22),(80,47),(100,22),(100,47)],least=15,
    expect=[*APQ_SAYS,'0.12 max. (at 20°C 120Hz)','105°C, 5000hrs, rated voltage applied','0606 6.3 5.8 ±0.2 0.00~0.20 6.6','0807 8.0 6.8 ±0.2 0.00~0.20 8.3','0810 8.0 9.7 ±0.3','0812 8.0 12.0 ±0.5','1012 10.0 12.3 ±0.2 0.00~0.20 10.3'])
SERIES['APQ_ARCP'] = APQ|dict(name='ARCP',file='l/apq-ARCP.pdf',url=LCSC+'e3f421af17b6fcb9a445d88559a7a696.pdf',life=2000,mount='radial',kind='conductive polymer aluminium solid capacitor, radial leads',tan=.1,tan_by_V=False,decode=apaq(APQ_R),
    pitch=lambda r:{5.:2.,6.3:2.5,8.:3.5,10.:5.}[r['D']],pitch_tol=.4,longer=1.,wider=.5,anode='; the longer lead is the anode',wanted=[(6.3,470),(6.3,820),(6.3,1500),(7.5,680),(7.5,1500),(12,470),(12,820),(16,150),(16,470),(16,680),(25,390),(25,680),(35,100),(35,150),(35,220)],least=15,
    expect=[*APQ_SAYS,'0.1 max. (at 20°C 120Hz)','105℃, 2000hrs, rated voltage applied','05X7 5.0 7.0 -0.5~1.0 0.5 2.0','05A0 5.0 10.0','05A1 5.0 11.0','06X6 6.3 6.0 -0.5~1.0 0.45 2.5','06A0 6.3 10.0','06A1 6.3 11.0','06A4 6.3 14.0','08X8 8.0 8.0 -0.5~1.0 0.6 3.5','08A2 8.0 12.0','08A6 8.0 16.0','10A2 10.0 12.0 -0.5~1.0 0.6 5.0'])

# ---- CapXon catalogue 2018/2019 (copy hosted by LCSC): polymer and hybrid series. Numbering p. 9; only voltages, cans and lengths that have a code there. ----
CPC = LCSC+'cf62fbdab226addcdfca99329b30d1c4.pdf'
CPC_V = {'6.3':'6R3','10':'010','16':'016','25':'025','35':'035','50':'050','63':'063','80':'080','100':'100'}
CPC_D = {4.:'B',5.:'C',6.3:'E',8.:'F',10.:'G'}
CPC_CAN = {4.:4.3,5.:5.3,6.3:6.5,8.:8.3,10.:10.3}
CPC_LAND = {4.:(1.,2.6,1.6),5.:(1.4,3.,1.6),6.3:(2.1,3.5,1.6),8.:(2.8,4.2,1.9),10.:(4.3,4.4,1.9)}
CPC_SURGE = {16.:20.,25.:32.,35.:44.,50.:63.,63.:79.,80.:100.,100.:125.}
CPC_X = dict(V=58,cap=100,size=155,lc=216,tan=288,esr=362,ripple=478)


def cpc(series,sizes,kind='P',pct=False):
    def f(r):
        V = r['V'].split()[0]
        if V not in CPC_V:                     # 2.5, 4, 20 and 40 V have no code on the numbering page
            return None
        if (r['D'],r['L']) not in sizes:
            raise ValueError(f"{V} V {r['cap']:g} uF: size {r['D']:g}x{r['L']:g} is not in the table of dimensions, or its row there contradicts itself")
        return dict(r,V=float(V),**({'tan':r['tan']/100} if pct else {}),pn=f"{series}{cap_code(r['cap'])}M{CPC_V[V]}{CPC_D[r['D']]}{round(r['L']*10):03d}{kind}")
    return f


def capxon_cat(name,page,tables,sizes,said,cols=CPC_X,pct=False,first_top=130,**kw):
    """page: PDF page of the specifications; sizes: {(D, L): greatest surplus length} of a radial series, or the list of the cans of an SMD series."""
    smd = not isinstance(sizes,dict)
    dims = dict(mount='smd',can=lambda r:(CPC_CAN[r['D']],.3,.3),land=lambda r:CPC_LAND[r['D']],land_loc=f'p. {page} "Recommended land pattern"') if smd else dict(
        mount='radial',pitch=lambda r:{4.:1.5,5.:2.,6.3:2.5,8.:3.5,10.:5.}[r['D']],longer=lambda r:sizes[r['D'],r['L']],wider=.5,anode='; the longer lead is the anode')
    SERIES['CPX_'+name] = dict(maker='CapXon',name=name,file='l/cpx-KZ.pdf',url=CPC,doc=f'CapXon catalogue 2018/2019, printed in May 2018, series {name}',first=page,last=tables[-1],decode=cpc(name,sizes,pct=pct),at=105,temp=(-55,105),esr_unit=1.,tech=POLY,
        ruled=[dict(page=p,top=first_top if p!=page else 700,end=805,cols=cols,stop='Current(mA,rms)at') for p in tables],leak_rule='rated voltage applied for 2 minutes, 20 °C',life=2000,life_cond='rated voltage at 105 °C',factors=freq(120,1000,10000,100000)(.05,.3,.7,1.),
        factors_loc=f'p. {page}, frequency coefficient of the ripple current, each from this frequency up to the next, the last up to 300 kHz',spec=f'p. {page} "Specifications"',dims=f'p. {page} "Diagram of Dimensions"',
        notes=['The part number is put together from the numbering page of the catalogue (p. 9); P is its code for polymer types.'],expect=['0.05 0.3 0.7 1','±20%',*said])|dims|kw


CPC_L = {(8.,8.):1.,(8.,11.5):1.5,(10.,12.5):1.5}
CPC_LS = ['8x8 8.0 1.0 3.5 0.6','8x11.5 8.0 1.5 3.5 0.6','10x12.5 10.0 1.5 5.0 0.6','105℃，2000h，at rated voltage','at 105℃,100KHz']
RADIAL_P = 'conductive polymer aluminium solid capacitor, radial leads'
SMD_P = 'conductive polymer aluminium solid can, surface mount'
capxon_cat('PL',45,(46,47),CPC_L,CPC_LS,kind=RADIAL_P)
capxon_cat('PS',48,(49,50,51),CPC_L,CPC_LS,kind=RADIAL_P)
capxon_cat('PU',52,(53,54),CPC_L,CPC_LS,kind=RADIAL_P)
capxon_cat('PX',55,(56,57),{(4.,5.):1.,(4.,7.):1.,(5.,5.):1.,(5.,7.):1.,(5.,8.):1.,(5.,9.):1.,(6.3,5.2):1.,(6.3,7.):1.,(6.3,9.):1.,(6.3,11.):1.},['4x5 / 4x7 4.0 1.0 1.5','5x5 / 5x7 5.0 1.0 2.0','5x8 / 5x9 5.0 1.0 2.0','6.3x5.2 / 6.3x7 6.3 1.0 2.5','6.3x9 6.3 1.0 2.5','6.3x11 6.3 1.0 2.5','105℃，2000h，at rated voltage'],kind=RADIAL_P+', low profile')
capxon_cat('PE',58,(58,),{(6.3,8.):1.},['6.3x8 6.3 1.0 2.5 0.6','105℃，2000h，at rated voltage','at 105℃,100KHz'],pct=True,cols=dict(V=59,cap=112,size=180,lc=245,tan=328,esr=407,ripple=490),kind=RADIAL_P)
capxon_cat('PW',59,(60,61),{(8.,7.):1.,(10.,7.):1.5,(10.,10.):1.5},['8x7 8.0 1.0 3.5 0.6','10x7 10.0 1.5 5.0 0.6','10x10 10.0 1.5 5.0 0.6','105℃，2000h，at rated voltage'],kind=RADIAL_P+', low profile')
capxon_cat('PH',62,(63,64),{(6.3,8.):1.,(8.,8.):1.,(8.,9.):1.5,(8.,11.5):1.5,(10.,10.):1.5,(10.,12.5):1.5},['6.3x8 6.3 1.0 2.5 0.6','8x8 8.0 1.0 3.5 0.6','8x9/8x11.5 8.0 1.5 3.5 0.6','10x10 10.0 1.5 5.0 0.6','10x12.5 10.0 1.5 5.0 0.6','105℃，2000h，at rated voltage'],kind=RADIAL_P+', high voltage')
CPC_125 = dict(at=125,temp=(-55,125),life_cond='rated voltage at 125 °C',more_ripple={'ripple_105':(100000,105)},cols=dict(V=57,cap=95,size=145,lc=198,tan=260,esr=328,ripple=410,ripple_105=505))
capxon_cat('PT',65,(66,67),{(6.3,5.2):1.,(6.3,11.):1.5,(8.,7.):1.,(8.,8.):1.,(8.,11.5):1.5,(10.,8.):1.,(10.,10.):1.5,(10.,12.5):1.5},['6.3x5.2 6.3 1 2.5 0.45','6.3x11 6.3 1.5 2.5','8x7 8.0 1.0 3.5','8x8 8.0 1.0 3.5','8x11.5 8.0 1.5 3.5','10x8 10.0 1.0 5.0','10x10 10.0 1.5 5.0','10x12.5 10.0 1.5 5.0','125℃，2000h，at rated voltage','at 125℃,100KHz'],kind=RADIAL_P+', 125 °C',pitch_tol=None,**CPC_125)
capxon_cat('PF',68,(69,70),{(4.,5.):1.,(5.,8.):1.,(5.,9.):1.,(6.3,5.2):1.,(6.3,8.):1.5,(6.3,11.):1.5,(8.,7.):1.,(8.,8.):1.,(8.,11.5):1.5,(10.,12.5):1.5},['4x5 4.0 1.0 1.5','5x8/5x9 5.0 1.0 2.0','6.3x5.2 6.3 1.0 2.5','6.3x8 6.3 1.5 2.5','6.3x11 6.3 1.5 2.5','8x7/8x8 8.0 1.0 3.5','8x11.5 8.0 1.5 3.5','10x12.5 10.0 1.5 5.0','105℃，5000h，at rated voltage'],life=5000,pitch_tol=None,kind=RADIAL_P+', long life')
capxon_cat('PM',71,(72,73,74),[(4.,5.5),(5.,5.5),(5.,5.8),(6.3,5.8),(6.3,7.7)],['4x5.5 1.0 2.6 1.6','5x5.8 1.4 3.0 1.6','6.3x7.7 2.1 3.5 1.6','4x5.5 4.3 4.3 5.1','5x5.5 5.3 5.3 5.9','6.3x7.7 6.5 6.5 7.2','105℃，2000h，at rated voltage'],kind=SMD_P)
capxon_cat('PD',75,(76,77),[(8.,11.7),(10.,12.4)],['8x11.7 2.8 4.2 1.9','10x12.4 4.3 4.4 1.9','8x11.7 8.3 8.3 9.0','10x12.4 10.3 10.3 11.0','105℃，2000h，at rated voltage'],kind=SMD_P)
capxon_cat('PV',78,(79,80),[(8.,7.7),(8.,8.7),(8.,10.5),(10.,8.7),(10.,10.5)],['8x7.7 2.8 4.2 1.9','8x10.5 2.8 4.2 1.9','10x8.7 4.3 4.4 1.9','10x10.5 4.3 4.4 1.9','8x7.7 8.3 8.3 9.0','10x8.7 10.3 10.3 11.0','105℃，2000h，at rated voltage'],kind=SMD_P)
CPC_SM = [(6.3,5.8),(6.3,7.7),(8.,7.7),(8.,8.7),(8.,11.7),(10.,8.7),(10.,10.5),(10.,12.4)]
CPC_SMS = ['6.3x5.8 2.1 3.5 1.6','6.3x7.7 2.1 3.5 1.6','8x7.7 2.8 4.2 1.9','8x11.7 2.8 4.2 1.9','10x8.7 4.3 4.4 1.9','10x12.4 4.3 4.4 1.9','6.3x5.8 6.5 6.5 7.2','8x7.7 8.3 8.3 9.0','8x11.7 8.3 8.3 9.0','10x10.5 10.3 10.3 11.0','10x12.4 10.3 10.3 11.0']
capxon_cat('PR',81,(82,83),CPC_SM,[*CPC_SMS,'105℃，5000h，at rated voltage'],life=5000,kind=SMD_P+', long life')
capxon_cat('PG',84,(85,86),CPC_SM,[*CPC_SMS,'125℃，2000h，at rated voltage','at 125℃,100KHz'],kind=SMD_P+', 125 °C',**CPC_125)
CPC_H = dict(tech=HYB,surge=lambda r:CPC_SURGE[r['V']],surge_cond='surge voltage',factors=freq(120,1000,10000,100000)(.1,.3,.6,1.))
CPC_HR = {(6.3,8.):1.,(8.,9.):1.5,(10.,10.):1.5,(10.,12.5):1.5}
CPC_HS = ['0.1 0.3 0.6 1.0','6.3x8 6.3 1.0 2.5 0.6','8x9 8.0 1.5 3.5 0.6','10x10 10.0 1.5 5.0 0.6','10x12.5 10.0 1.5 5.0 0.6','0.01CV or 3 µA, whichever is greater']
capxon_cat('AS',87,(88,),CPC_HR,[],**CPC_H|dict(kind='conductive polymer hybrid aluminium electrolytic, radial leads, long life',life=lambda r:(3000 if r['V']==16 else 5000) if r['D']==6.3 else 7000 if r['V']==16 else 10000,life_cond='rated voltage with the rated ripple current at 105 °C',
    expect=[*CPC_HS,'16V φ6.3: 3000hours,D≧φ8: 7000hours','≧25V φ6.3: 5000hours,D≧φ8: 10000hours','20 32 44 50 63 79 100 125']))
capxon_cat('AT',89,(90,),CPC_HR,[],**CPC_H|dict(kind='conductive polymer hybrid aluminium electrolytic, radial leads, 125 °C',at=125,temp=(-55,125),life=lambda r:2000 if r['D']==6.3 else 2500 if r['V']==16 else 3000,life_cond='rated voltage with the rated ripple current at 125 °C',
    expect=[*CPC_HS,'Endurance Range: 125℃ 2000 hours to 3000 hours','16V φ6.3: 2000hours,D≧φ8: 2500hours','≧25V φ6.3: 2000hours,D≧φ8: 3000hours','20 32 44 50','at 125℃,100KHz']))
SERIES['CPX_AT']['notes'] = [*SERIES['CPX_AT']['notes'],'The endurance row of p. 89 prints 105 °C, the features on the same page 125 °C for the same hours; 125 °C is taken, the temperature of the rated ripple current.']
CPC_HSM = ['0.1 0.3 0.6 1.0','5x5.8 1.4 3.0 1.6','6.3x5.8 2.1 3.5 1.6','6.3x7.7 2.1 3.5 1.6','8x10.5 2.8 4.2 1.9','10x10.5 4.3 4.4 1.9','5x5.8 5.3 5.3 5.9','6.3x7.7 6.5 6.5 7.2','8x10.5 8.3 8.3 9.0','10x10.5 10.3 10.3 11.0','32 44 63 79 100','0.01CV or 3 µA, whichever is greater']
CPC_HZ = [(5.,5.8),(6.3,5.8),(6.3,7.7),(8.,10.5),(10.,10.5)]
capxon_cat('AA',91,(92,),CPC_HZ,[],**CPC_H|dict(kind='conductive polymer hybrid aluminium electrolytic can, surface mount, long life',life=10000,life_cond='rated voltage with the rated ripple current at 105 °C',expect=[*CPC_HSM,'Endurance : 105℃ 10000 hours','Test 10000 hours','at 105℃,100KHz']))
capxon_cat('AC',93,(94,),CPC_HZ,[],**CPC_H|dict(kind='conductive polymer hybrid aluminium electrolytic can, surface mount, 125 °C',at=125,temp=(-55,125),life=4000,life_cond='rated voltage with the rated ripple current at 125 °C',expect=[*CPC_HSM,'Endurance : 125℃ 4000 hours','Test 4000 hours','at 125℃,100KHz']))
SERIES['CPX_AC']['notes'] = [*SERIES['CPX_AC']['notes'],'The specifications on p. 93 print an operating range up to 105 °C, the features, the endurance and the ripple current on the same pages 125 °C, the list of the products on p. 3 up to 125 °C; 125 °C is taken.']

# ---- CapXon catalogue, aluminium electrolytics: two panels side by side, every row prints voltage, capacitance, size, ripple current and ESR at 100 kHz ----
CPE_D = CPC_D|{13.:'I',16.:'J',18.:'K'}
CPE_VOLTS = {float(k):v for k,v in CPC_V.items()}
CPE_PITCH = {4.:1.5,5.:2.,6.3:2.5,8.:3.5,10.:5.,13.:5.,16.:7.5,18.:7.5}
CPE_SEAT = {4.:4.3,5.:5.3,6.3:6.6,8.:8.3,10.:10.3,12.5:13.,16.:17.,18.:19.}
CPE_ROW = r'(?<![\d.])(?P<V>6\.3|\d+) (?P<cap>[\d.]+) (?P<D>[\d.]+)x(?P<L>[\d.]+) (?P<ripple>\d+) (?P<esr>[\d.]+)(?= |$)'
CPE_F = freq(50,120,400,1000,10000,50000)
CPE_F4 = ((0,10,CPE_F(.47,.59,.76,.85,.97,1.)),(10.1,100,CPE_F(.52,.65,.8,.89,.97,1.)),(100.1,1000,CPE_F(.58,.72,.84,.9,.98,1.)),(1000.1,1e5,CPE_F(.63,.78,.87,.91,.98,1.)))
CPE_NUMBER = 'The part number is put together from the numbering page of the catalogue (p. 9); A is its code for a type without lead treatment.'
CPE_F4S = ['CAP≦10 0.47 0.59 0.76 0.85 0.97 1','10＜CAP≦100 0.52 0.65 0.80 0.89 0.97 1','100＜CAP≦1000 0.58 0.72 0.84 0.90 0.98 1','1000＜CAP 0.63 0.78 0.87 0.91 0.98 1']


def cpe_longer(r):
    """The letter alpha of the drawing, the greatest surplus length."""
    D,L = r['D'],r['L']
    return 1.5 if D<16 or 25<=L<=(35.5 if D==16 else 31.5) else 2.


def capxon_lytic(name,page,tables,said,**kw):
    smd = kw.get('mount')=='smd'

    def number_(r):
        if r['V'] not in CPE_VOLTS or r['D'] not in (CPE_D|{12.5:'Z'} if smd else CPE_D):
            raise ValueError(f"{r['V']:g} V {r['cap']:g} uF {r['D']:g}x{r['L']:g}: no code on the numbering page")
        return dict(r,pn=f"{name}{cap_code(r['cap'])}M{CPE_VOLTS[r['V']]}{(CPE_D|{12.5:'Z'})[r['D']]}{round(r['L']*10):03d}A")
    dims = dict(can=lambda r:(CPE_SEAT[r['D']],*((.5,.5) if r['D']>=16 else (.2,.2) if (r['D'],r['L'])==(6.3,5.5) else (None,0.))),mark=', side of the black mark on the can',
        land=lambda r:{4.:(1.,2.6,1.6),5.:(1.4,3.,1.6),6.3:(2.1,3.5,1.6),8.:(2.1,4.5,1.6) if r['L']<=6.5 else (2.8,4.2,1.9),10.:(4.3,4.4,1.9),12.5:(4.3,5.8,2.5),16.:(6.,6.5,3.5),18.:(6.,7.5,3.5)}[r['D']],land_loc=f'p. {tables[0]} "Recommended land pattern"') if smd else dict(
        pitch=lambda r:CPE_PITCH[r['D']],longer=cpe_longer,wider=.5,anode='; the longer lead is the anode')
    SERIES['CPX_'+name] = dict(maker='CapXon',name=name,file='l/cpx-KZ.pdf',url=CPC,doc=f'CapXon catalogue 2018/2019, printed in May 2018, series {name}',first=page,last=tables[-1],mount='radial',tech=AL,kind='aluminium electrolytic, radial leads, low impedance',
        decode=number_,pages=tables,row=CPE_ROW,part=r'\d+x\d+',at=105,temp=(-55,105),esr_unit=1e3,leak=(.01,3.),leak_rule='I = 0.01 CV or 3 uA, whichever is greater, after 2 minutes, 20 °C',life_cond='rated voltage at 105 °C',tan_top=1000,tan_rule='For capacitance >1000 uF, add 2% per another 1000 uF',
        factors=bands(*CPE_F4),factors_loc=f'p. {page} "Multiplier for Ripple Current vs. Frequency"',spec=f'p. {page} "Specifications"',dims=f'p. {page} "Diagram of Dimensions"',
        notes=[CPE_NUMBER],expect=['±20%',*said])|dims|kw


def cpe_cold(volts,**rows):
    """Impedance ratios by voltage; above 1000 uF the sheet adds to them, so none is given there."""
    return lambda r:{int(t[1:]):dict(zip(volts,v))[r['V']] for t,v in rows.items()} if r['cap']<=1000 else {}


CPE_P = ['F 2.0 2.5 3.5 5.0 5.0 7.5 7.5']
LONG = 'aluminium electrolytic, radial leads, low impedance, long life'
V7 = V9[:7]
V6 = V9[:6]
capxon_lytic('GL',175,(176,177),[*CPE_P,*CPE_F4S,'20 18 16 14 12 10 9','4 3 2 2 1.5 1.5 1.5','6 4 3 3 2 2 2','8 6 5 5 4 4 4','2000','3000','6000','-55 to +105℃'],kind=LONG,tan=at_V(V7,(.2,.18,.16,.14,.12,.1,.09)),ratio=cpe_cold(V7,t25=(4,3,2,2,1.5,1.5,1.5),t40=(6,4,3,3,2,2,2),t55=(8,6,5,5,4,4,4)),life=at_most((6.3,2000),(8,3000),(18,6000)))
capxon_lytic('KZ',183,(184,185),[*CPE_P,*CPE_F4S,'18 16 14 12 10 9','4 3 3 3 3 3','8 6 4 3 3 3','-40 to +105℃'],temp=(-40,105),tan=at_V(V6,(.18,.16,.14,.12,.1,.09)),ratio=cpe_cold(V6,t25=(4,3,3,3,3,3),t40=(8,6,4,3,3,3)),life=at_most((6.3,1000),(18,2000)))
capxon_lytic('GF',186,(187,188),[*CPE_P,*CPE_F4S,'16 14 12 10 9 8 8 8','4 3 3 3 3 3 2 2','8 6 4 3 3 3 3 3','-55 to +105℃','5-6.3φ 2000','8φ 3000','≧10φ 5000'],tan=at_V(X8,(.16,.14,.12,.1,.09,.08,.08,.08)),ratio=cpe_cold(X8,t25=(4,3,3,3,3,3,2,2),t40=(8,6,4,3,3,3,3,3)),life=at_most((6.3,2000),(8,3000),(18,5000)))
capxon_lytic('LZ',189,(190,),['14 12 10 9','4 3 2 2','6 4 3 3','-40 ~ +105℃','0.40 0.75 0.93 1','0.50 0.85 0.95 1','0.55 0.90 0.98 1'],kind='aluminium electrolytic, radial leads, very low impedance',temp=(-40,105),tan=at_V(V9[:4],(.14,.12,.1,.09)),ratio=cpe_cold(V9[:4],t25=(4,3,2,2),t40=(6,4,3,3)),life=2000,longer=1.5,
    notes=[CPE_NUMBER,lambda r:'The table prints the ESR of the parts up to 16 V in steps of 0.01 ohm only (0.01 to 0.04 ohm), so a value may be rounded by up to 5 mohm.' if r['V']<=16 else None],
    factors=bands((100,330,LYTIC(.4,.75,.93,1.)),(390,1000,LYTIC(.5,.85,.95,1.)),(1200,3300,LYTIC(.55,.9,.98,1.))))
CPE_GH = freq(120,400,1000,10000,100000)
capxon_lytic('GH',191,(192,193,194,195),[*CPE_P,'22 19 16 14 12 10','4 3 2 2 1.5 1.5','6 4 3 3 2 2','8 6 5 5 4 4','-55 to +105℃','5000','7000','10000','0.40 0.52 0.60 0.92 1','0.67 0.80 0.83 0.94 1','0.75 0.84 0.88 0.95 1','0.82 0.87 0.92 0.95 1'],kind=LONG,keep=lambda r:r['V']<=50 and r['pn']!='GH470M050E110A',     # that row prints 0.060 ohm at 0.303 A, a tenth of its neighbours
    tan=at_V(V6,(.22,.19,.16,.14,.12,.1)),ratio=cpe_cold(V6,t25=(4,3,2,2,1.5,1.5),t40=(6,4,3,3,2,2),t55=(8,6,5,5,4,4)),life=at_most((6.3,5000),(10,7000),(18,10000)),
    factors=bands((0,10,CPE_GH(.4,.52,.6,.92,1.)),(10.1,100,CPE_GH(.67,.8,.83,.94,1.)),(100.1,1000,CPE_GH(.75,.84,.88,.95,1.)),(1000.1,1e5,CPE_GH(.82,.87,.92,.95,1.))))
capxon_lytic('FH',199,(200,201,202),[*CPE_P,'22 19 16 14 12 10 9 8','4 3 2 2 2 2 2 2','8 6 4 3 3 3 3 3','-40 to +105℃','0.52 0.62 0.80 0.89 0.97 1','0.63 0.78 0.87 0.91 0.98 1'],kind=LONG,temp=(-40,105),tan=at_V(X8,(.22,.19,.16,.14,.12,.1,.09,.08)),ratio=lambda r:{25:at_V(X8,(4,3,2,2,2,2,2,2))(r),40:at_V(X8,(8,6,4,3,3,3,3,3))(r)},life=lambda r:at_most((6.3,(4000,5000)),(10,(6000,7000)),(18,(8000,10000)))(r)[r['V']>10],
    factors=bands(CPE_F4[0],(10.1,100,CPE_F(.52,.62,.8,.89,.97,1.)),*CPE_F4[2:]))
capxon_lytic('ZH',203,(204,205),['22 19 16 14 12 10 9 8 8','2 2 2 2 2 2 2 2 2','3 3 3 3 3 3 3 3 3','-40 to +105℃','6000','8000','10000','0.42 0.70 0.90 1','0.50 0.73 0.92 1','0.55 0.77 0.94 1','0.60 0.80 0.96 1','0.70 0.85 0.98 1'],kind='aluminium electrolytic, radial leads, very low impedance, long life',temp=(-40,105),tan=at_V(V9,(.22,.19,.16,.14,.12,.1,.09,.08,.08)),ratio=lambda r:{25:2,40:3} if r['cap']<=1000 else {},life=at_most((6.3,6000),(8,8000),(18,10000)),keep=lambda r:r['D']!=6.3,
    factors=bands((8.2,33,LYTIC(.42,.7,.9,1.)),(47,270,LYTIC(.5,.73,.92,1.)),(330,680,LYTIC(.55,.77,.94,1.)),(820,1800,LYTIC(.6,.8,.96,1.)),(2200,8200,LYTIC(.7,.85,.98,1.))))
CPE_LOW = dict(pitch=lambda r:CPE_PITCH[r['D']] if r['D']<=8 else None,no_pitch='the table of the lead pitch ends at 8 mm diameter',life_cond='rated voltage at 105 °C',ratio={25:2,55:3},factors=bands(CPE_F4[0],(10.1,100,CPE_F4[1][2]),(220.1,1e4,CPE_F4[2][2])))
CPE_LOWN = [CPE_NUMBER,lambda r:'The ranges of the ripple factors overlap from 100 to 220 uF (10 < C <= 220, 100 < C), so none is given for this part.' if 100<r['cap']<=220 else None]
CPE_LOWS = ['F 1.5±0.5 2.0±0.5 2.5±0.5 3.5±0.5','0.52 0.65 0.80 0.89 0.97 1','0.58 0.72 0.84 0.90 0.98 1','-55 to +105℃']
capxon_lytic('SY',152,(153,),[*CPE_LOWS,'18 16 14 12 12 10','2 2 2 2 2 2','3 3 3 3 3 3','2000Hrs','0.47 0.59 0.76 0.85 0.97 1'],**CPE_LOW,notes=CPE_LOWN,kind='aluminium electrolytic, radial leads, low impedance, 7 mm high',tan=at_V(V6,(.18,.16,.14,.12,.12,.1)),life=2000,longer=1.)
capxon_lytic('SZ',150,(151,),[*CPE_LOWS,'18 16 14 12 12','2 2 2 2 2','3 3 3 3 3','1000Hrs','0.47 0.59 0.76 0.85 0.91 1','(L=9, L+1.5)'],**CPE_LOW|dict(factors=bands((0,10,CPE_F(.47,.59,.76,.85,.91,1.)),(10.1,100,CPE_F4[1][2]),(220.1,1e4,CPE_F4[2][2]))),notes=CPE_LOWN,kind='aluminium electrolytic, radial leads, low impedance, 7 to 9 mm high',tan=at_V(V9[:5],(.18,.16,.14,.12,.12)),life=1000,longer=lambda r:1.5 if r['L']==9 else 1.)
CPE_FS = freq(50,120,500,1000,10000,50000)
CPE_S = dict(mount='smd',factors=bands((0,10,CPE_FS(.47,.59,.76,.85,.97,1.)),(10.1,1e5,CPE_FS(.52,.65,.8,.89,.97,1.))),tan_top=1e9)
CPE_SS = ['0.47 0.59 0.76 0.85 0.97 1','0.52 0.65 0.80 0.89 0.97 1','-55~ +105℃','60(50) 120 500 1K 10K 50K-100K','I≦0.01 CV or 3 (μA)','6.3xall 2.1 3.5 1.6','8xL(height ≤6.5) 2.1 4.5 1.6','8xL(height>6.5) 2.8 4.2 1.9','10xall 4.3 4.4 1.9','12.5xall 4.3 5.8 2.5','16xall 6 6.5 3.5']
capxon_lytic('ZV',113,(114,115),[*CPE_SS,'26 19 16 14 14 12','4 3 2 2 2 2','8 6 4 3 3 3','2000'],**CPE_S,kind='aluminium electrolytic can, surface mount, low impedance',keep=lambda r:r['V']!=35,tan=at_V(V6,(.26,.19,.16,.14,.14,.12)),ratio=cpe_cold(V6,t25=(4,3,2,2,2,2),t40=(8,6,4,3,3,3)),life=2000)
capxon_lytic('DV',116,(117,118),[*CPE_SS,'24 19 16 14 14 12 10 9 8','2 2 2 2 2 2 2 2 2','8 6 4 4 3 3 3 3 3','2000 Hrs (φ12.5~16:5000H)'],**CPE_S,kind='aluminium electrolytic can, surface mount, low impedance',tan=at_V(V9,(.24,.19,.16,.14,.14,.12,.1,.09,.08)),ratio=lambda r:{25:2,40:at_V(V9,(8,6,4,4,3,3,3,3,3))(r)},life=lambda r:2000 if r['D']<=10 else 5000)

# ---- KYOCERA AVX: one sheet per series, every rating with its number, the case dimensions on p. 1 ----
AVX_CASE = {'0405':(4.,5.4,4.3),'0505':(5.,5.4,5.3),'0605':(6.3,5.4,6.6),'0607':(6.3,7.7,6.6),'0810':(8.,10.5,8.3),'1010':(10.,10.5,10.3),'1213':(12.5,13.5,13.),'1216':(12.5,16.5,13.),'1616':(16.,16.5,17.),
            '0507':(5.,7.,5.3),'0506':(5.,6.,5.3),'0604':(6.3,4.5,6.6),'0606':(6.3,6.,6.6),'0608':(6.3,8.,6.6),'0609':(6.3,9.3,6.6),'0677':(6.3,7.7,6.6),'0807':(8.,7.,8.3),'0809':(8.,9.5,8.3),'0812':(8.,12.,8.3),
            '1012':(10.,12.5,10.3),'1016':(10.,16.5,10.3),'1621':(16.,21.5,17.),'1816':(18.,16.5,19.),'1821':(18.,21.5,19.)}
AVX_BULK = 'The table prints * for the packaging code; B (bulk pack), without a lead code (standard long leads), is taken from p. 1 "How to order".'
AVX_CELLS = dict(lc=num_,df=num_,esr=num_,z=num_,ripple=r'\d+',life=r'\d+')


def avx(series,cells,pages,p_spec,p_qual,case=None,**k):
    """One sheet: cells are the columns between the rated voltage and the moisture sensitivity level; case: where this sheet's sizes differ from AVX_CASE."""
    smd,sizes = series[0]=='A',AVX_CASE|(case or {})

    def decode(r):
        m = re.fullmatch(rf'{series}(\d{{4}})([\dR]{{3}})M(\d{{3}})([R*B])',r['pn'])
        if not m or m[1]!=r['size'] or abs(code(m[2])/r['cap']-1)>.01 or int(r['V'])!=int(m[3]):
            raise ValueError(f"{r['pn']}: the number does not fit the row")
        D,L,_ = sizes[m[1]]
        return dict(r,D=D,L=L,tan=sig(r['df']/100),shown=r['pn'],pn=r['pn'].replace('*','B'))
    dL,foot = k.pop('dL',.5),k.pop('leak_foot',None)
    said = [f"The leakage current is given after {foot[0]} minutes in the qualification table and after {foot[1]} minutes in the footnote of the ratings table; the time of the qualification table is taken."] if foot else []
    k['notes'] = [*(() if smd else (AVX_BULK,)),*k.get('notes',()),*said]
    if foot:
        k['expect'] = [*k['expect'],f'After {foot[0]} minutes at rated',f'DCL is measured at rated voltage after {foot[1]} minutes']
    SERIES['AVX_'+series] = dict(maker='KYOCERA AVX',name=series,file=f'l/avx-{series}.pdf',revision=r'TDS-ALUM-\d{4} \| Rev \d+',
        url='https://datasheets.kyocera-avx.com/'+('kyocera-avx-' if k.pop('long',False) else '')+series.lower()+'-series.pdf',
        pages=pages,part=rf'{series}\d{{4}}[\dR]{{3}}M',row=rf'(?P<pn>{series}\w+[R*B]) (?P<size>\d{{4}}) (?P<cap>{num_}) (?P<V>{num_}) '+' '.join(rf'(?P<{c}>{AVX_CELLS[c]})' for c in cells.split())+(r'(?!\S)' if series=='APC' else r' 1(?!\S)'),decode=decode,
        spec=f'p. {p_spec} "Technical specifications", p. {p_qual} "Qualification table"',dims='p. 1 "Case dimensions"',factors_loc=k.pop('fac_loc',f'p. {p_qual} "Frequency coefficient of permissible ripple current"'),
        small='120 Hz, 25 °C',leak_rule='after 2 minutes at the rated voltage, 25 °C',esr_cond='100 kHz, 25 °C',z_cond='100 kHz, 25 °C',
        **(dict(mount='smd',can=lambda r:(sizes[r['size']][2],*(2*[dL(r) if callable(dL) else dL])),mark=', side of the black band on the can') if smd else
           dict(mount='radial',pitch=RAD['pitch'],longer=1.5,wider=.5,anode='; the longer lead is the anode')))|k


AVX_AE = dict(tech=AL,life_cond='rated voltage at 125 °C',at=125)
AVX_F = freq(120,1000,10000,100000)
AVX_H = dict(tech=HYB,esr_unit=1.,factors=bands((4.71,33,AVX_F(.05,.32,.67,1.)),(33.01,1e6,AVX_F(.1,.35,.7,1.))))
AVX_P = dict(tech=POLY,esr_unit=1.,at=105,factors=lambda r:AVX_F(.05,.3,.7,1.),surge=lambda r:sig(1.15*r['V']),surge_method='computed',temp=(-55,105))
AVX_HS,AVX_PS = ['4.7 < C ≦ 33 0.05 0.32 0.67 1.00','33 < C 0.10 0.35 0.70 1.00'],['0.05 0.30 0.70 1.00','Rated voltage x 1.15']
avx('AEA','lc df ripple z',(2,3,4),1,5,leak_foot=(2,5),case={'1010':(10.,10.,10.3)},long=True,fac_loc='p. 4 "Frequency coefficient of permissible ripple current"',**AVX_AE|dict(at=105,life_cond='rated voltage at 105 °C'),kind='aluminium electrolytic can, surface mount, low impedance',
    keep=lambda r:r['V']<=100,temp=(-55,105),life=5000,ratio=rub_ratio(V9,t25=(4,3,2,2,2,2,2,2,2),t55=(8,5,4,3,3,3,3,3,3)),factors=lambda r:AVX_F(.35,.7,.9,1.) if r['cap']<=33 else AVX_F(.4,.85,.92,1.) if r['cap']<=150 else AVX_F(.6,.85,.95,1.),
    expect=['≦ 33 0.35 0.70 0.90 1.00','33 - 150 0.40 0.85 0.92 1.00','> 150 0.60 0.85 0.95 1.00','Z(-25°C) / Z(+20°C) 4 3 2 2 2 2 2 2 2 6','Z(-55°C) / Z(+20°C) 8 5 4 3 3 3 3 3 3 -','Lifetime (h) 5000h 2000h'])
avx('AEC','lc df esr ripple life',(2,3),2,3,leak_foot=(2,5),case={'0608':(6.3,7.7,6.6),'0810':(8.,10.,8.3),'1010':(10.,10.,10.3),'1216':(12.5,16.,13.)},long=True,**AVX_AE,esr_unit=1e3,kind='aluminium electrolytic can, surface mount, low ESR, 125 °C',dL=lambda r:1. if r['D']==18 else .5,
    temp=(-40,125),ratio=lambda r:{25:5 if r['V']<=16 else 2,40:16 if r['V']<10 else 8 if r['V']<=16 else 4 if r['V']==25 else 3},factors=lambda r:AVX_F(.6,.85,.93,1.),
    expect=['0.60 0.85 0.93 1.00','Rated Voltage (V) 6.3 10-16 25 35-100','Z(-25°C)/Z(+20°C) 5 5 2 2','Z(-40°C)/Z(+20°C) 16 8 4 3','@100kHz (Ω)','D=6.3-10: 2000 hours; D=12.5:','3000 hours, D=16-18: 5000 hours at 125°C'])
AVX_EV = AVX_AE|dict(esr_unit=1.,esr_cond='100 kHz, 20 °C',dL=lambda r:.5 if r['D']<=10 else 1.,case={'1213':(12.5,13.5,13.5)})
avx('AEVA','lc df ripple esr life',(2,3),2,3,leak_foot=(3,2),long=True,**AVX_EV,kind='aluminium electrolytic can, surface mount, vibration proof, 125 °C',leak_rule='after 3 minutes at the rated voltage, 25 °C',temp=(-55,125),ratio=rub_ratio((6.3,10.,16.,25.,35.,50.,63.,100.),t25=(4,3,2,2,2,2,2,2),t55=(8,6,4,3,3,3,3,3)),
    factors=lambda r:AVX_F(.5,.8,.9,1.) if r['cap']<=22 else AVX_F(.65,.85,.92,1.) if r['cap']<=150 else AVX_F(.7,.85,.95,1.),
    expect=['C ≤ 22 0.50 0.80 0.90 1.00','22 < C ≤ 150 0.65 0.85 0.92 1.00','150 < C 0.70 0.85 0.95 1.00','Z(-25°C)/Z(+20°C) 4 3 2 2 2 2 2 2','Z(-55°C)/Z(+20°C) 8 6 4 3 3 3 3 3','6.3V-50V 2000 hours, 63V-100V 1500 hours','ambient temperature of +20°C','After 3 minutes'])
avx('AEVB','lc df ripple esr life',(2,),1,3,long=True,fac_loc='p. 2 "Frequency coefficient of permissible ripple current"',**AVX_EV,kind='aluminium electrolytic can, surface mount, vibration proof, 125 °C',temp=(-40,125),ratio=lambda r:{25:5 if r['V']==16 else 2,40:{16:8,25:4}.get(r['V'],3)},factors=lambda r:AVX_F(.6,.85,.93,1.),
    notes=['The category temperature range is that of p. 1, -40 to +125 °C; the head of the qualification table on p. 3 says -55 to +125 °C.'],expect=['-40ºC to +125°C','Temperature range -55ºC to +125ºC','0.60 0.85 0.93 1.00','Rated Voltage (V) 16 25 35 50','Z(-25°C)/Z(+20°C) 5 2 2 2','Z(-40°C)/Z(+20°C) 8 4 3 3','ambient temperature of +20°C'])
avx('AHA','lc df esr ripple life',(2,3),1,3,leak_foot=(2,5),long=True,**AVX_H,at=105,life_cond='rated voltage at 105 °C',temp=(-55,105),kind='conductive polymer hybrid aluminium electrolytic can, surface mount',expect=[*AVX_HS,'(mA)/105°C','Φ6.3 = 5000hrs, D≥ Φ8 = 10,000hrs'.replace('10,000','10000')])
avx('AHD','lc df esr ripple life',(2,3),1,3,leak_foot=(2,5),case={'0608':(6.3,7.7,6.6)},long=True,**AVX_H,dL=.3,at=135,life_cond='rated voltage at 135 °C',temp=(-55,135),kind='conductive polymer hybrid aluminium electrolytic can, surface mount, 135 °C',expect=[*AVX_HS,'(mA)/135°C','-55ºC to + 135°C','L±0.30'])
POLY_S = 'conductive polymer aluminium solid can, surface mount'
avx('APA','lc df esr ripple',(2,3,4),1,4,leak_foot=(2,5),long=True,**AVX_P,surge_cond='1.15 x rated voltage, 105 °C',life=5000,life_cond='rated voltage at 105 °C',kind=POLY_S,expect=[*AVX_PS,'applied for 5000 hours at 105°C','(mA)/105°C'])
avx('APB','lc df esr ripple',(2,),1,3,leak_foot=(2,5),fac_loc='p. 3 "Frequency coefficient of permissible ripple current"',**AVX_P|dict(temp=(-55,125)),surge_cond='1.15 x rated voltage, 125 °C',life=2000,life_cond='rated voltage at 125 °C',kind=POLY_S+', 125 °C',expect=[*AVX_PS,'voltage is applied for 2000 hours at 125°C','(mA)/105°C','At 125°C Rated voltage'])
avx('APC','lc df esr ripple',(2,3),1,3,leak_foot=(2,5),case={'0608':(6.3,7.7,6.6),'0609':(6.3,9.5,6.6)},long=True,**AVX_P,surge_cond='1.15 x rated voltage, 105 °C',life=15000,life_cond='rated voltage at 105 °C',kind=POLY_S+', long life',expect=[*AVX_PS,'applied for 15000 hours at 105°C','(mA)/105°C'])
avx('APE','lc df esr ripple',(2,),1,3,leak_foot=(2,5),long=True,fac_loc='p. 2 "Frequency coefficient of permissible ripple current"',**AVX_P,surge_cond='1.15 x rated voltage, 105 °C',life=20000,life_cond='rated voltage at 105 °C',kind=POLY_S+', long life',expect=[*AVX_PS,'applied for 20000 hours at 105°C','(mA)/105°C'])
avx('RHA','lc df esr ripple',(2,3),1,3,case={'0607':(6.3,7.2,0),'0809':(8.,9.5,0),'1009':(10.,9.5,0),'1011':(10.,11.5,0)},**AVX_H,at=105,surge=lambda r:sig(1.15*r['V']),surge_method='computed',surge_cond='1.15 x rated voltage, 15 °C to 35 °C',life=lambda r:5000 if r['D']==6.3 else 10000,life_cond='rated voltage at 105 °C',temp=(-55,105),
    kind='conductive polymer hybrid aluminium electrolytic, radial leads',expect=[*AVX_HS,'Rated voltage x 1.15','L±1.50','Φ6.3=5000hrs, D≧Φ8=10000hrs','B = Bulk Pack'])
avx('RPA','lc df esr ripple',(2,3),1,3,case={'0606':(6.3,6.,0),'0608':(6.3,8.,0),'0609':(6.3,9.,0),'0808':(8.,8.,0),'0812':(8.,12.,0),'1010':(10.,10.,0),'1012':(10.,12.,0),'1018':(10.,18.,0)},**{a:b for a,b in AVX_P.items() if a[:5]!='surge'},life=5000,life_cond='rated voltage at 105 °C',
    kind='conductive polymer aluminium solid capacitor, radial leads',expect=[AVX_PS[0],'L±1.50','applied for 5000 hours at 105°C','B = Bulk Pack'])
