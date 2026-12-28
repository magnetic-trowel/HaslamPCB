# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of the parts library (class `diode`) from the series sheets of rectifier and small-signal makers, a few parts of each series.

    python partgen_diode_series.py CACHE_DIR PART [PART ...] | all [--out records/diode] [--jobs N]

The reading, the figures and the checks are those of partgen_onsemi_diode.py; this file holds the declarations only. CACHE_DIR/<folder>
holds each sheet as `<file>.pdf` with its address in `<file>.pdf.url`; nothing is downloaded and nothing from the cache is committed.
"""
import re
import sys

import partgen_fet
import partgen_onsemi_diode as base
from partgen_onsemi_diode import AXIAL,CATHODE1,KA,two

LIN,LOG = (lambda a,b:('linear!',a,b)),(lambda a,b:('log!',a,b))
base.SHEETS.clear()
base.STRICT = True
series = base.series


def axial(name,body,lead,loc):
    return dict(name=name,body_mm=body,pins=KA,loc=loc,note=AXIAL.format(lead)+' '+CATHODE1)


# Taiwan Semiconductor: ratings on p. 1, tables on p. 2, figures on p. 3
SMA_T = two('SMA (DO-214AC, Taiwan Semiconductor)',[4.6,2.83,2.5],3.93,1.52,1.68,'p. 5 package outline DO-214AC, maxima; suggested pad layout: pads 1.52 x 1.68 mm, centres 3.93 mm, 5.45 mm over both',note=CATHODE1)
SMA_N = two('SMA (DO-214AC, Taiwan Semiconductor)',[4.6,2.83,2.5],4.,1.6,1.9,'p. 5 package outline DO-214AC, maxima; suggested pad layout: pads 1.60 x 1.90 mm, centres 4.00 mm',note=CATHODE1)
SMB_T = two('SMB (DO-214AA, Taiwan Semiconductor)',[4.6,3.95,2.65],4.3,2.5,2.3,'p. 5 package outline DO-214AA, maxima; suggested pad layout: pads 2.50 x 2.30 mm, centres 4.30 mm, 6.80 mm over both',note=CATHODE1)
SMB_N = two('SMB (DO-214AA, Taiwan Semiconductor)',[4.6,3.95,2.65],4.2,2.,2.6,'p. 5 package outline DO-214AA, maxima; suggested pad layout: pads 2.00 x 2.60 mm, centres 4.20 mm',note=CATHODE1)
SMC_T = two('SMC (DO-214AB, Taiwan Semiconductor)',[7.11,6.22,2.62],6.9,2.5,3.3,'p. 5 package outline DO-214AB, maxima; suggested pad layout: pads 2.50 x 3.30 mm, centres 6.90 mm, 9.40 mm over both',note=CATHODE1)
SMC_N = two('SMC (DO-214AB, Taiwan Semiconductor)',[7.15,6.25,2.65],6.8,2.,3.6,'p. 5 package outline DO-214AB, maxima; suggested pad layout: pads 2.00 x 3.60 mm, centres 6.80 mm',note=CATHODE1)
DO41_T = lambda page:axial('DO-41 axial (DO-204AL, Taiwan Semiconductor)',[5.2,2.7,2.7],'0.71-0.86 mm',f'p. {page} package outline DO-204AL')
DO15_T = axial('DO-15 axial (DO-204AC, Taiwan Semiconductor)',[7.6,3.6,3.6],'0.70-0.90 mm','p. 5 package outline DO-204AC')
DO201_T = lambda page:axial('DO-201AD axial (Taiwan Semiconductor)',[9.5,5.6,5.6],'1.20-1.30 mm',f'p. {page} package outline DO-201AD')
on_page = lambda package,page:{**package,'loc':package['loc'].replace('p. 5',f'p. {page}')}
FWD,REV,CAP,SURGE = 'Fig.{} Typical Forward Characteristics','Fig.{} Typical Reverse Characteristics','Fig.2 Typical Junction Capacitance','Fig.{} Maximum Non-Repetitive Forward Surge Current'


def tsc(parts,file,revision,package,amps,surge,theta,ir,cj,vf,irt,what,family,tj='-55//150',axis='lead',trr=None,hot=125,irunit=1,hotunit=1,figunit=1,cjn=1,place=None,page=3,cjpage=None,vfn=4,irn=3,ends=None,rows='',**k):
    """parts: {mpn: (volts, VF max, {own fields})}. theta: ((key, K/W, words), ...). ir: (at 25 C, at `hot`). vf: temperatures of the forward figure,
    hottest first, or the number of parts' curves it holds at 25 C (then `at` in the part's own fields is the place from the lowest voltage up). irt: the reverse ones, lowest curve first."""
    cap = lambda c:'^^'+c.split()[0]          # the figure's number; the captions of a row share one line of text
    ends = ends or ENDS[file.removesuffix('_SER')]
    fwd,rev = FWD.format(vfn),REV.format(irn)
    for mpn,(volts,drop,own) in parts.items():
        own = dict(own)
        g = lambda key,usual:own.pop(key,usual)
        i25,ihot = g('leak',ir) or (None,None)
        time,at,reverse,cp,cpl = g('trr',trr),g('at',place),g('irt',irt),g('cj',cj),g('cjp',None)
        out = [f'vrrm_V|1|//{volts}|1|repetitive peak',f'if_avg_A|1|//{amps}|1|forward current; derated with the {axis} temperature in Fig. 1',f'ifsm_A|1|//{g("surge",surge)}|1|8.3 ms half sine on rated load',f'tj_max_C|1|{g("tj",tj)}|1|junction temperature',
            *(f'{a}|2|/{b}/|1|{c}' for a,b,c in theta),f'vf_V|2|//{drop}|1|IF {amps} A, 25 C, pulse 0.3 ms',
            *([f'ir_uA|2|//{i25}|{irunit}|VR {volts} V, 25 C, pulse 30 ms'] if i25 else [])]
        if ihot:
            out.append(f'ir_{hot}C_uA|2|//{ihot}|{hotunit}|VR {volts} V, {hot} C, pulse 30 ms')
        if cp:
            out.append(f'cj_pF|2|/{cp}/|1|VR 4.0 V, 1 MHz')
        if time:
            out.append(f'trr_ns|2|{time}|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A')
        single = isinstance(vf,int)
        names = {cap(c):c for c in (fwd,rev,CAP)}
        d = dict(maker='Taiwan Semiconductor',folder='tsc',file=file,revision=revision,package=package,rows='\n'.join(out+rows.splitlines()),ambient=dict(vf='TA' if single or vf==[25] else 'TJ',ir='TJ',cj='TA'),percent=True,labels=names,
            vf=(page,cap(fwd),[25] if single else vf,1,ends[0]),ir=(page,cap(rev),reverse,figunit,ends[1]),cj=(cjpage or page,cap(CAP),ends[2]),cj_count=cjn,fit=(float(amps)/10,float(amps)),
            what=f'{volts} V {amps} A {what} in {package["name"].split(" (")[0]}',family=f'Taiwan Semiconductor {family}',model_why='The sheet names no SPICE model; the maker\'s model pages were not searched for it.')
        if single:
            d['vf_place'] = (vf,at)
        if cjn>1:
            d['cj_place'] = cpl
        series({mpn:own},**{**d,**k})

def axes(v0,v1,r0,r1,x0,c0,c1,p0=10,top=10,flat=False):
    """Axis ends of the three figures: forward voltage; leakage from p0 to 100 % of the rating; capacitance from x0 to 100 V, on a linear axis if `flat`."""
    return (LIN(v0,v1),LOG(.1,top)),(LIN(p0,100),LOG(r0,r1)),(LOG(x0,100),(LIN if flat else LOG)(c0,c1))


ENDS = dict(S1A=axes(.6,1.6,.001,10,.1,1,100),S2A=axes(.4,1.4,.001,100,.1,1,100,p0=0),S3A=axes(.6,1.4,.1,100,.1,10,100),RS1A=axes(.2,2.2,.001,1000,1,1,100),RS2A=axes(.2,2.2,.001,1000,1,10,100),RS3A=axes(.2,2.2,.001,1000,1,10,1000),
    US1A=axes(.6,1.8,.1,100,.1,1,100),ES1A=axes(.6,2.,.001,10,.1,1,100),ES2A=axes(.4,1.8,.1,1000,.1,0,60,p0=20,top=100,flat=True),ES3A=axes(.4,1.8,.1,1000,1,0,90,flat=True),FR101G=axes(.8,1.6,.1,100,1,1,100),
    **{'1N4001G':axes(.7,1.5,.01,100,1,1,100),'1N5400G':axes(.6,1.3,.001,10,1,1,100),'1N5817':axes(0,1.2,.1,100,.1,1,1000),'1N5820':axes(.2,.7,.001,10,.1,10,1000)},UF4001=axes(.6,1.8,.1,1000,.1,1,100),UF1A=axes(.5,1.9,.01,1000,.1,1,100),
    HER101G=axes(.4,1.6,.1,100,1,1,100),HER301G=axes(.4,1.5,.01,100,1,1,1000),MUR420=axes(.3,1.6,.001,100,.1,10,1000),MUR160=axes(.5,2.1,.01,100,.1,1,100))
JL = lambda v,words='junction to lead':('theta_K_W',v,words)
JA = lambda v,words='junction to ambient':('theta_ja_K_W',v,words)
ONLY = lambda v:(('theta_K_W',v,'junction to ambient; the sheet gives no junction-to-lead value'),('theta_ja_K_W',v,'junction to ambient'))
ROW3 = [25,75,125]
GLASS = ', glass passivated chip junction'
MERGED = lambda what:f'The forward figure draws 25 C only, one curve for each group of voltages, grouped as in the table: {what}.'

for _m,_v,_l,_a in (('S1B',100,'27','75'),('S1D',200,'27','75'),('S1K',800,'30','85')):
    tsc({_m:(_v,'1.1',{'surge':40})},'S1A_SER','Version S2102',SMA_T,1,40,(JL(_l),JA(_a)),(1,50),12,[25],ROW3,'standard rectifier','S1A to S1M, surface mount rectifier'+GLASS,tj='-55//175',trr='/1500/')
tsc({'S2D':(200,'1.15',{}),'S2G':(400,'1.15',{}),'S2J':(600,'1.15',{}),'S2M':(1000,'1.15',{})},'S2A_SER','Version N2102',SMB_T,2,50,(JL(16),JA(53)),(1,125),30,[125,25],ROW3,'standard rectifier','S2A to S2V, surface mount rectifier'+GLASS,trr='/1500/')
tsc({'S3D':(200,'1.15',{}),'S3G':(400,'1.15',{}),'S3J':(600,'1.15',{}),'S3M':(1000,'1.15',{})},'S3A_SER','Version O2301',SMC_N,3,100,(JL(13),JA(47)),(10,250),60,[25],[25,125],'standard rectifier','S3A to S3M, surface mount rectifier'+GLASS,trr='/1500/')
FAST = [175,150,125,25,-55]
for _n,_a,_i,_s,_p,_t,_ir,_cj,_rev in (('RS1',1,30,'M2304',SMA_N,(30,105),(5,50),10,'RS1A_SER'),('RS2',2,50,'L2304',SMB_N,(18,55),(5,50),50,'RS2A_SER'),('RS3',3,100,'M2304',SMC_N,(15,50),(10,250),None,'RS3A_SER')):
    tsc({f'{_n}D':(200,'1.3',{'trr':'//150'}),f'{_n}G':(400,'1.3',{'trr':'//150'}),f'{_n}J':(600,'1.3',{'trr':'//250'}),f'{_n}M':(1000,'1.3',{'trr':'//500'})},_rev,'Version '+_s,_p,_a,_i,(JL(_t[0]),JA(_t[1])),_ir,_cj,FAST,[25,125,150,175],
        'fast rectifier',f'{_n}A to {_n}M, fast surface mount rectifier'+GLASS,tj='-55//175')
tsc({'US1D':(200,'1.0',dict(at=0,trr='//50',cj=15,cjp=1)),'US1G':(400,'1.0',dict(at=0,trr='//50',cj=15,cjp=1)),'US1J':(600,'1.7',dict(at=1,trr='//75',cj=10,cjp=0)),'US1M':(1000,'1.7',dict(at=1,trr='//75',cj=10,cjp=0))},
    'US1A_SER','Version N2102',SMA_T,1,30,(JL(27),JA(75)),(5,150),15,2,[25,125],'high-efficiency rectifier','US1A to US1M, high efficient surface mount rectifier'+GLASS,cjn=2,notes=[MERGED('US1A to US1G, US1J to US1M')])
tsc({'ES1F':(300,'1.30',dict(at=1,cjp=1)),'ES1H':(500,'1.70',dict(at=2,cjp=1))},'ES1A_SER','Version O2112',SMA_T,1,30,(JL(35),JA(85)),(5,100),18,3,ROW3,'super fast rectifier','ES1A to ES1J, super fast surface mount rectifier'+GLASS,trr='//35',cjn=2,
    notes=[MERGED('ES1A to ES1D, ES1F and ES1G, ES1H and ES1J')])
tsc({'ES2D':(200,'0.95',dict(at=0,cj=25,cjp=1)),'ES2G':(400,'1.30',dict(at=1,cj=20,cjp=0)),'ES2J':(600,'1.70',dict(at=2,cj=20,cjp=0))},'ES2A_SER','Version L2102',SMB_T,2,50,(JL(20),JA(75)),(10,350),25,3,ROW3,'super fast rectifier','ES2A to ES2J, super fast surface mount rectifier'+GLASS,
    trr='//35',cjn=2,notes=[MERGED('ES2A to ES2D, ES2F and ES2G, ES2H and ES2J')])
tsc({'ES3D':(200,'0.95',dict(at=0,cj=45,cjp=1)),'ES3G':(400,'1.30',dict(at=1,cj=30,cjp=0)),'ES3J':(600,'1.70',dict(at=2,cj=30,cjp=0))},'ES3A_SER','Version N2102',SMC_T,3,100,(JL(12),JA(47)),(10,500),45,3,ROW3,'super fast rectifier','ES3A to ES3J, super fast surface mount rectifier'+GLASS,
    hot=100,trr='//35',cjn=2,notes=[MERGED('ES3A to ES3D, ES3F and ES3G, ES3H and ES3J')])
tsc({'1N4002G A0G':(100,'1',{}),'1N4004G A0G':(400,'1',{}),'1N4007G A0G':(1000,'1',{})},'1N4001G_SER','Version P2104',DO41_T(4),1,30,ONLY(80),(5,100),10,[25],ROW3,'standard rectifier','1N4001G to 1N4007G, standard rectifier'+GLASS,axis='ambient',
    notes=['A0G is the packing code for an ammo box; the sheet lists the type itself, 1N400xG, for tape and reel.'])
tsc({'1N5401G':(100,'1.1',dict(at=1)),'1N5404G':(400,'1.0',dict(at=0)),'1N5408G':(1000,'1.0',dict(at=0))},'1N5400G_SER','Version K2105',DO201_T(4),3,125,(('theta_K_W',15,'junction to case'),JA(45)),(5,100),25,2,ROW3,'standard rectifier','1N5400G to 1N5408G, standard rectifier'+GLASS,
    axis='ambient',notes=[MERGED('1N5400G and 1N5401G, 1N5402G to 1N5408G')])
tsc({'UF4002':(100,'1.0',dict(at=0,trr='//50',irt=[25,None,125,None])),'UF4004':(400,'1.0',dict(at=0,trr='//50',irt=[25,None,125,None])),'UF4007':(1000,'1.7',dict(at=1,trr='//75',irt=[None,25,None,125]))},'UF4001_SER','Version P2104',DO41_T(5),1,30,(JL(15),JA(60)),(5,150),17,2,None,'high-efficiency rectifier',
    'UF4001 to UF4007, high efficient rectifier'+GLASS,cjn=1,notes=[MERGED('UF4001 to UF4004, UF4005 to UF4007')]+['The leakage figure draws the same two groups, the second dashed.'])
_low,_high = dict(irt=[25,None,100,125,None,None]),dict(irt=[None,25,None,None,100,125])
tsc({'UF1D':(200,'1.0',dict(at=0,cjp=0,trr='//50',**_low)),'UF1G':(400,'1.0',dict(at=0,cjp=0,trr='//50',**_low)),'UF1M':(1000,'1.7',dict(at=1,cjp=1,trr='//75',**_high))},'UF1A_SER','Version G2104',DO41_T(5),1,30,(JL(15),JA(60)),(5,150),17,2,None,'high-efficiency rectifier','UF1A to UF1M, high efficient rectifier'+GLASS,
    axis='ambient',cjn=2,notes=[MERGED('UF1A to UF1G, UF1J to UF1M'),'The leakage figure draws the same two groups, the second dashed.'])
CASE = lambda v:('theta_K_W',v,'junction to case')
tsc({'HER103G':(200,'1.0',dict(at=0,cj=15,cjp=1,trr='//50')),'HER105G':(400,'1.3',dict(at=1,cj=15,cjp=1,trr='//50')),'HER108G':(1000,'1.7',dict(at=2,cj=10,cjp=0,trr='//75'))},'HER101G_SER','Version L2104',DO41_T(5),1,30,(CASE(15),JA(60)),(5,150),15,3,[25,75,100],'high-efficiency rectifier',
    'HER101G to HER108G, high efficient rectifier'+GLASS,axis='ambient',cjn=2,notes=[MERGED('HER101G to HER104G, HER105G, HER106G to HER108G')])
tsc({'HER303G':(200,'1.0',dict(at=0,cj=60,cjp=1,trr='//50')),'HER305G':(400,'1.3',dict(at=1,cj=60,cjp=1,trr='//50')),'HER308G':(1000,'1.7',dict(at=2,cj=35,cjp=0,trr='//75'))},'HER301G_SER','Version I2105',DO201_T(5),3,125,(JL(10),JA(35)),(10,200),60,3,ROW3,'high-efficiency rectifier',
    'HER301G to HER308G, high efficient rectifier'+GLASS,axis='case',cjn=2,notes=[MERGED('HER301G to HER304G, HER305G, HER306G to HER308G')])
tsc({'MUR420':(200,'0.89',dict(at=0,leak=(5,150),trr='//25')),'MUR440':(400,'1.28',dict(at=1,trr='//50')),'MUR460':(600,'1.28',dict(at=1,trr='//50'))},'MUR420_SER','Version J2105',DO201_T(5),4,125,(JL(15),JA(28)),(10,250),65,2,[25,100],'ultrafast rectifier',
    'MUR420 to MUR460, high efficient rectifier'+GLASS,tj='-55//175',axis='ambient',notes=[MERGED('MUR420, MUR440 and MUR460')])
tsc({'MUR160':(600,'1.25',dict(at=0,cj=27,cjp=1,trr='//50',tj='-55//175',own='1.05')),'MUR190':(900,'1.70',dict(at=1,cj=15,cjp=0,trr='//75',tj='-55//150',own='1.50'))},'MUR160_SER','Version L2107',DO15_T,1,35,ONLY(50),(5,150),27,2,[25,125],'ultrafast rectifier',
    'MUR160 and MUR190, high efficient rectifier'+GLASS,cjn=2,rows='vf_150C_V|2|//{own}|1|IF 1 A, 150 C, pulse 0.3 ms',notes=['The forward figure draws 25 C only, one curve for each type.'])
tsc({'FR104G':(400,'1.3',dict(trr='//150')),'FR105G':(600,'1.3',dict(trr='//250')),'FR107G':(1000,'1.3',dict(trr='//500'))},'FR101G_SER','Version H2104',DO41_T(5),1,30,ONLY(70),(5,100),10,[25],ROW3,'fast rectifier','FR101G to FR107G, fast rectifier'+GLASS,axis='ambient')
tsc({'1N5817':(20,'0.45',dict(at=0)),'1N5818':(30,'0.55',dict(at=1)),'1N5819':(40,'0.60',dict(at=1))},'1N5817_SER','Version H2104',DO41_T(5),1,30,(CASE(45),JA(100)),(1,10),55,2,[25,125],'Schottky rectifier','1N5817 to 1N5819, Schottky barrier rectifier',tj='-55//125',hot=100,irunit=1000,hotunit=1000,figunit=1000,
    rows='dv_dt_V_us|1|//10,000|1|critical rate of rise of the reverse voltage',notes=[MERGED('1N5817, 1N5818 and 1N5819')])
tsc({'1N5820':(20,'0.475',dict(at=0)),'1N5821':(30,'0.500',dict(at=1)),'1N5822':(40,'0.525',dict(at=1))},'1N5820_SER','Version I2105',DO201_T(5),3,70,ONLY(40),(500,10),200,2,ROW3,'Schottky rectifier','1N5820 to 1N5822, Schottky barrier rectifier',tj='-55//125',hot=100,hotunit=1000,figunit=1000,
    notes=[MERGED('1N5820, 1N5821 and 1N5822')])

FIVE,FOUR = [150,125,100,25,-55],[25,100,125,150]
for _m,_v,_f,_page,_fig,_hot,_r,_cj,_ax in (('SS19',90,'0.80',5,8,'0.70',100,0,(.3,1.5,.01,1000)),('SS115',150,'0.95',5,10,'0.85',100,1,(.2,1.2,.001,1000))):
    tsc({_m:(_v,_f,dict(cjp=_cj))},'SS12_SER','Version R2305',on_page(SMA_N,7),1,40,(JL(28),JA(88)),(_r,2),None,FIVE,FOUR,'Schottky rectifier','SS12 to SS115, Schottky barrier surface mount rectifier',hotunit=1000,cjn=4,page=_page,cjpage=4,vfn=_fig,irn=_fig-1,ends=axes(*_ax,.1,1,1000),
        rows=f'vf_100C_V|2|//{_hot}|1|IF 1 A, 100 C, pulse 0.3 ms\ndv_dt_V_us|1|//10,000|1|critical rate of rise of the reverse voltage')
for _m,_v,_f,_page,_fig,_hot,_r,_h,_cj,_ax in (('SS25',50,'0.70',4,6,'0.65',400,(100,5),2,(.1,.8,.1,1e5)),('SS29',90,'0.85',5,8,'0.70',100,None,1,(.2,1.1,.01,1e4)),('SS215',150,'0.95',5,10,'0.80',100,None,0,(.2,1.6,.001,1000))):
    tsc({_m:(_v,_f,dict(cjp=_cj))},'SS22_SER','Version N2306',on_page(SMB_N,6),2,50,(JL(24),JA(70)),(_r,_h and _h[1]),None,FIVE,FOUR,'Schottky rectifier','SS22 to SS215, Schottky barrier surface mount rectifier',hot=100,hotunit=1000,cjn=4,page=_page,cjpage=4,vfn=_fig,irn=_fig-1,
        ends=axes(*_ax,.1,1,1000),rows=f'vf_100C_V|2|//{_hot}|1|IF 2 A, 100 C, pulse 0.3 ms\ndv_dt_V_us|1|//10,000|1|critical rate of rise of the reverse voltage')
for _m,_v,_f,_fig,_hot,_cj,_ax in (('SS39',90,'0.85',8,'0.70',1,(.2,1.,.001,1000)),('SS315',150,'0.95',10,'0.80',0,(.1,2.,.001,1e4)),('SS320',200,'0.95',10,'0.80',0,(.1,2.,.001,1e4))):
    tsc({_m:(_v,_f,dict(cjp=_cj))},'SS32_SER','Version Q2412',on_page(SMC_N,7),3,75,(JL(13,'junction to lead, 16 x 16 mm copper pads'),JA(52,'junction to ambient, 16 x 16 mm copper pads')),None,None,FIVE,FOUR,'Schottky rectifier','SS32 to SS320, Schottky barrier surface mount rectifier',
        cjn=4,page=5,cjpage=4,vfn=_fig,irn=_fig-1,ends=axes(*_ax,.1,10,1000),rows=f'vf_100C_V|2|//{_hot}|1|IF 3 A, 100 C, pulse 0.3 ms\nir_uA|3|//0.1|1000|VR {_v} V, 25 C, pulse 30 ms (printed in mA)\nir_125C_uA|3|//0.5|1000|VR {_v} V, 125 C, pulse 30 ms (printed in mA)\ndv_dt_V_us|1|//10,000|1|critical rate of rise of the reverse voltage',
        notes=['The thermal table has a second line named junction to lead, with the symbol of junction to case, at 14 K/W.'])

tsc({'SSL32':(20,'0.41',dict(leak=(200,50))),'SSL33':(30,'0.41',dict(leak=(200,50))),'SSL34':(40,'0.41',dict(leak=(500,100)))},'SSL32_SER','Version K2310',SMC_N,3,100,(JL(13,'junction to lead, 16 x 16 mm copper pads'),JA(53,'junction to ambient, 16 x 16 mm copper pads'),('theta_jc_K_W',15,'junction to case, 16 x 16 mm copper pads')),
    None,None,[125,100,25,-55],[25,100,125],'low-VF Schottky rectifier','SSL32 to SSL34, Schottky barrier surface mount rectifier',tj='-55//125',hot=100,hotunit=1000,figunit=1000,ends=axes(.1,.7,.001,100,.1,10,1000))

# Taiwan Semiconductor small-signal diodes
ONE = 'Top view, y down, origin at the pattern centre.'
TWIN = ' Two diodes: every rating and curve in this record is for one of them.'
SINGLE = ('A (anode)','not connected','K (cathode)')
SERIAL = ('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)')
COMMON_K = ('A1 (anode 1)','A2 (anode 2)','K (common cathode)')
COMMON_A = ('K1 (cathode 1)','K2 (cathode 2)','A (common anode)')


def sot23(page,pins,old=False,numbers=True):
    x,y,w,h = (.98,1.05,.85,1.) if old else (.95,1.,.85,.85)
    return dict(name='SOT-23 (TO-236, Taiwan Semiconductor)',body_mm=[3.04,1.4,1.12 if old else 1.15],pins=dict(zip('123',pins)),lands_mm=[[1,-x,y,w,h],[2,x,y,w,h],[3,0,-y,w,h]],
        loc=f'p. {page} package outline SOT-23, maxima; suggested pad layout: pads {w:g} x {h:g} mm, rows {2*y:g} mm apart, {x:g} mm to the centre line',
        note=ONE+('' if pins is SINGLE else TWIN)+('' if numbers else ' Pin numbers assigned here as usual for SOT-23; the sheet draws the circuit in the outline and prints no numbers.'))


SOD123_T = two('SOD-123 (Taiwan Semiconductor)',[2.85,1.8,1.35],3.3,.9,1.,'p. 4 package outline SOD-123, maxima; suggested pad layout: pads 0.90 x 1.00 mm, centres 3.30 mm; pin numbers p. 1')
SOD123_O = two('SOD-123 (Taiwan Semiconductor)',[2.85,1.7,1.4],3.15,.9,.95,'p. 4 package outline SOD-123, maxima (height is the sum of A2 1.30 and stand-off A1 0.10); suggested pad layout: pads 0.90 x 0.95 mm, gap 2.25 mm, 4.05 mm over both',note=CATHODE1)
SOD123F_T = two('SOD-123F (Taiwan Semiconductor)',[2.7,1.7,1.15],2.86,1.34,1.8,'p. 3 package outline SOD-123F, maxima; suggested pad layout: pads 1.34 x 1.80 mm, centres 2.86 mm, 4.20 mm over both',note=CATHODE1)


def small(parts,file,revision,rows,family,caps,vf,ir=None,cj=None,volts=0,amb='TA',**k):
    '''parts: {mpn: (package, what, {own columns and fields})}; caps: the captions as printed.'''
    names = {'^^'+(c.split()[0] if c.split()[0]!='Fig.' else ' '.join(c.split()[:2])):c for c in caps}
    for mpn,(package,what,own) in parts.items():
        d = dict(maker='Taiwan Semiconductor',folder='tsc',file=file,revision=revision,package=package,rows=rows,ambient=amb,labels=names,vf=vf,what=what,family=f'Taiwan Semiconductor {family}',model_why='The sheet names no SPICE model; the maker\'s model pages were not searched for it.')
        d.update({a:b for a,b in (('ir',ir),('cj',cj)) if b})
        series({mpn:own},**{**d,**k})


NO_IR = 'The sheet draws leakage over junction temperature at one voltage only (Fig. {}), not over reverse voltage.'
small({f'BAT54{a} RFG':(sot23(4,p),f'30 V 200 mA {w} in SOT-23',{}) for a,p,w in (('',SINGLE,'Schottky diode'),('A',COMMON_A,'dual common-anode Schottky diode'),('C',COMMON_K,'dual common-cathode Schottky diode'),('S',SERIAL,'dual series Schottky diode'))},'BAT54_SER','Version H2606',
    '''vrrm_V|1|//30|1|repetitive peak
if_avg_A|1|//200|0.001|forward current; no half-wave average rating is given
ifrm_A|1|//300|0.001|tp up to 1 s, duty up to 0.5
ifsm_A|1|//600|0.001|t below 1.0 s
pd_W|1|//200|0.001|25 C ambient
tj_max_C|1|-55//125|1|junction temperature
theta_K_W|2|/500/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|/500/|1|junction to ambient
vf_V|2|//1.00|1|IF 100 mA, 25 C, pulse 0.3 ms
vf_30mA_V|2|//0.50|1|IF 30 mA, 25 C, pulse 0.3 ms
vf_10mA_V|2|//0.40|1|IF 10 mA, 25 C, pulse 0.3 ms
vf_1mA_V|2|//0.32|1|IF 1 mA, 25 C, pulse 0.3 ms
vf_0A1m_V|2|//0.24|1|IF 0.1 mA, 25 C, pulse 0.3 ms
v_br_V|2|30//|1|IR 100 uA
ir_uA|2|//2|1|VR 25 V, 25 C, pulse 30 ms
cj_pF|2|//10|1|VR 1 V, 1 MHz
trr_ns|2|//5|1|IF = IR = 10 mA, to 1 mA, 100 ohm''','BAT54, BAT54A, BAT54C, BAT54S, Schottky barrier diode',('Fig.1 Typical Forward Characteristics','Fig.2 Typical Reverse Characteristics','Fig.4 Typical Junction Capacitance'),
    (3,'^^Fig.1',[125,25,-40],1e-3,(LIN(0,1.6),LOG(.1,1000))),(3,'^^Fig.2',[25,75,125],1,(LIN(0,30),LOG(.01,1000))),(3,'^^Fig.4',(LIN(0,28),LIN(0,14))),fit=(.01,.1),amb=dict(vf='',ir='',cj='TA'))
small({'BAS16 RFG':(sot23(4,SINGLE,True,False),'75 V 150 mA switching diode in SOT-23',{})},'BAS16_SER','Version F2001','''vrrm_V|1|//75|1|repetitive peak
if_avg_A|1|//150|0.001|forward current; no half-wave average rating is given
ifsm_A|1|//2|1|t = 0.001 s
tj_max_C|1|-65//150|1|junction temperature
theta_K_W|2|/375/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|/375/|1|junction to ambient
vf_V|2|//1.250|1|IF 150 mA, 25 C, pulse 0.3 ms
vf_50mA_V|2|//1.000|1|IF 50 mA, 25 C, pulse 0.3 ms
vf_10mA_V|2|//0.855|1|IF 10 mA, 25 C, pulse 0.3 ms
vf_1mA_V|2|//0.715|1|IF 1.0 mA, 25 C, pulse 0.3 ms
ir_uA|2|//1|1|VR 75 V, 25 C, pulse 30 ms
cj_pF|2|//2|1|VR 0 V, 1 MHz
trr_ns|2|//4|1|IF 10 mA, IR 60 mA, to 10 % of IR, 100 ohm''','BAS16, switching diode',('Fig.1 Typical Forward Characteristics','Fig.2 Reverse Current VS. Reverse Voltage','Fig.4 Typical Junction Capacitance'),
    (3,'^^Fig.1',[25],1e-3,(LIN(0,1.6),LOG(.01,100))),(3,'^^Fig.2',[25],1e-3,(LIN(0,120),LOG(1,1000))),(3,'^^Fig.4',(LIN(0,40),LIN(.8,1.4))),fit=(.005,.08))
small({f'{m} RFG':(sot23(4,p,True,False),f'70 V 200 mA dual {w} switching diode in SOT-23',dict(ct=c)) for m,p,w,c in (('BAW56',COMMON_A,'common-anode','2'),('BAV70',COMMON_K,'common-cathode','2'),('BAV99',SERIAL,'series','1.5'))},'BAW56_SER','Version I2001','''vrrm_V|1|//70|1|repetitive peak
if_avg_A|1|//200|0.001|forward current; no half-wave average rating is given
ifrm_A|1|//450|0.001|repetitive peak
ifsm_A|1|//0.5|1|1 s
ifsm_1us_A|1|//2|1|1 us
pd_W|1|//225|0.001|25 C ambient
tj_max_C|1|-55//150|1|junction temperature
theta_K_W|2|/556/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|/556/|1|junction to ambient
vf_V|2|//1.25|1|IF 150 mA, 25 C, pulse 0.3 ms
vf_50mA_V|2|//1.00|1|IF 50 mA, 25 C, pulse 0.3 ms
v_br_V|2|70//|1|IR 100 uA
ir_uA|2|//2.5|1|VR 70 V, 25 C, pulse 30 ms
cj_pF|2|//{ct}|1|VR 1 V, 1 MHz
trr_ns|2|//6|1|IF = IR = 10 mA, to 1 mA, 100 ohm''','BAW56, BAV70, BAV99, switching diode',('Fig.1 Typical Forward Characteristics',),(3,'^^Fig.1',[25],1e-3,(LIN(0,2),LOG(.01,1000))),fit=(.01,.15),
    ir_why=NO_IR.format(2),cj_why='The sheet has no capacitance figure, one table value at 1 V only.')
small({f'BAS21{a} RFG':(sot23(4,p,True,False),f'250 V 200 mA {w} in SOT-23',{}) for a,p,w in (('',SINGLE,'high-voltage switching diode'),('S',SERIAL,'dual series high-voltage switching diode'))},'BAS21_SER','Version E2001','''vrrm_V|1|//250|1|repetitive peak
if_avg_A|1|//200|0.001|forward current; no half-wave average rating is given
ifrm_A|1|//625|0.001|repetitive peak
ifsm_A|1|//1|1|t = 8.3 ms
pd_W|1|//225|0.001|25 C ambient
tj_max_C|1|-55//150|1|junction temperature
theta_K_W|2|/500/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|/500/|1|junction to ambient
vf_V|2|//1.25|1|IF 200 mA, 25 C, pulse 0.3 ms
vf_100mA_V|2|//1.00|1|IF 100 mA, 25 C, pulse 0.3 ms
v_br_V|2|250//|1|IR 100 uA
ir_uA|2|//0.1|1|VR 200 V, 25 C, pulse 30 ms
cj_pF|2|//5|1|VR 1 V, 1 MHz
trr_ns|2|//50|1|IF = IR = 30 mA, to 1 mA, 100 ohm''','BAS21, BAS21A, BAS21C, BAS21S, switching diode',('Fig.1 Typical Forward Characteristics',),(3,'^^Fig.1',[25],1e-3,(LIN(0,2.1),LOG(.01,1000))),fit=(.02,.2),drawn=dict(vf_vs_if='the line of the figure has a corner at 1.0 V, 0.22 A'),
    ir_why=NO_IR.format(2),cj_why='The sheet has no capacitance figure, one table value at 1 V only.')
small({'BAV21W RHG':(SOD123F_T,'250 V 200 mA high-voltage switching diode in SOD-123F',{})},'BAV19W_SER','Version E15, document DS_S1501003','''vrrm_V|1|//250|1|repetitive peak
if_avg_A|1|//200|0.001|mean forward current
ifrm_A|1|//625|0.001|repetitive peak
ifsm_A|1|//1|1|1 s
ifsm_1us_A|1|//4|1|1 us
pd_W|1|//410|0.001|25 C ambient
tj_max_C|1|-65//150|1|junction and storage
theta_K_W|1|//375|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|//375|1|junction to ambient
vf_V|1|//1.25|1|IF 200 mA, 25 C
vf_100mA_V|1|//1|1|IF 100 mA, 25 C
v_br_V|1|250//|1|IR 100 uA
ir_uA|1|//100|0.001|VR 200 V, 25 C
cj_pF|1|//5|1|VR 0 V, 1 MHz
trr_ns|1|//50|1|IF = IR = 30 mA, to 3 mA, 100 ohm''','BAV19W, BAV20W, BAV21W, high-voltage switching diode',('Fig. 2 Typical Forward Characteristics',),(2,'^^Fig. 2',[25],1e-3,(LIN(0,2),LOG(.01,1000))),fit=(.02,.2),
    ir_why=NO_IR.format(3),cj_why='The sheet has no capacitance figure, one table value at 0 V only.')
_BAT4 = '''vrrm_V|1|//30|1|repetitive peak and DC blocking
if_avg_A|1|//200|0.001|forward current; no half-wave average rating is given
ifrm_A|1|//500|0.001|repetitive peak
ifsm_A|1|//4|1|t below 1.0 ms
pd_W|1|//200|0.001|25 C ambient, FR-4, standard footprint
tj_max_C|1|-55//125|1|junction temperature
theta_K_W|2|//500|1|junction to ambient, FR-4, standard footprint; no junction-to-lead value
theta_ja_K_W|2|//500|1|junction to ambient, FR-4, standard footprint
vf_V|2|//1.00|1|IF 200 mA, 25 C, pulse 0.3 ms
{low}
ir_uA|2|//500|0.001|VR 25 V, 25 C, pulse 30 ms
cj_pF|2|//10|1|VR 1 V, 1 MHz
trr_ns|2|//5|1|IF = IR = 10 mA, to 1 mA, 100 ohm'''
small({f'{m} RHG':(SOD123_T,'30 V 200 mA Schottky diode in SOD-123',dict(low='\n'.join(f'vf_{i}mA_V|2|//{v}|1|IF {i} mA, 25 C, pulse 0.3 ms' for i,v in low))) for m,low in (('BAT42W',((10,'0.40'),(50,'0.65'))),('BAT43W',((2,'0.33'),(15,'0.45'))))},'BAT42W_SER','Version H2606',_BAT4,
    'BAT42W, BAT43W, Schottky barrier diode',('Fig.2 Typical Junction Capacitance','Fig.3 Typical Reverse Characteristics','Fig.4 Typical Forward Characteristics'),(3,'^^Fig.4',[125,85,25,-55],1e-3,(LIN(0,.8),LOG(.1,1000))),(3,'^^Fig.3',[25,75,85,125],1,(LIN(0,30),LOG(.01,1000))),
    (3,'^^Fig.2',(LIN(0,30),LIN(0,20))),fit=(.02,.2),amb=dict(vf='TJ',ir='TJ',cj='TA'),shared='both types share one forward figure')
QUAD = lambda n:((f'{n}',SINGLE,'Schottky diode'),(f'{n}-04',SERIAL,'dual series Schottky diode'),(f'{n}-05',COMMON_K,'dual common-cathode Schottky diode'),(f'{n}-06',COMMON_A,'dual common-anode Schottky diode'))
small({f'{m} RFG':(sot23(5,p),f'40 V 200 mA {w} in SOT-23',{}) for m,p,w in QUAD('BAS40')},'BAS40_SER','Version I2606','''vrrm_V|1|//40|1|repetitive peak
if_avg_A|1|//200|0.001|forward current
ifsm_A|1|//0.6|1|t = 8.3 ms
tj_max_C|1|-65//125|1|junction temperature
theta_K_W|1|/357/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|/357/|1|junction to ambient
vf_V|2|//1.00|1|IF 40 mA, 25 C, pulse 0.3 ms
vf_1mA_V|2|//0.38|1|IF 1 mA, 25 C, pulse 0.3 ms
v_br_V|2|40//|1|IR 10 uA
ir_uA|2|//0.2|1|VR 30 V, 25 C, pulse 30 ms
cj_pF|2|//5.0|1|VR 1 V, 1 MHz
trr_ns|2|//5.0|1|IF = IR = 10 mA, to 1 mA, 100 ohm''','BAS40, BAS40-04, BAS40-05, BAS40-06, Schottky barrier diode',('Fig.3 Typical Forward Characteristics','Fig.4 Typical Reverse Characteristics','Fig. 5 Typical Total Capacitance VS. Reverse Voltage'),
    (3,'^^Fig.3',[125,70,25,0,-40],1,(LIN(0,1.3),LOG(1e-4,1))),(3,'^^Fig.4',[-40,0,25,70,125],1e-3,(LIN(0,40),LOG(.1,1e4))),(4,'^^Fig. 5',(LIN(0,20),LIN(0,4.5))),fit=(.004,.04))
small({f'{m} RFG':(sot23(5,p),f'70 V 70 mA {w} in SOT-23',{}) for m,p,w in QUAD('BAS70')},'BAS70_SER','Version G2606','''vrrm_V|1|//70|1|repetitive peak and DC blocking
if_avg_A|1|//70|0.001|forward current; no half-wave average rating is given
ifsm_A|1|//100|0.001|t = 1 s
pd_W|1|//200|0.001|25 C ambient
tj_max_C|1|-55//125|1|junction temperature
theta_K_W|2|/625/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|/625/|1|junction to ambient
vf_V|2|//1.00|1|IF 15 mA, 25 C, pulse 0.3 ms
vf_1mA_V|2|//0.41|1|IF 1 mA, 25 C, pulse 0.3 ms
v_br_V|2|70//|1|IR 10 uA
ir_uA|2|//100|0.001|VR 50 V, 25 C, pulse 30 ms
cj_pF|2|//2|1|VR 0 V, 1 MHz
trr_ns|2|//5|1|IF = IR = 10 mA, to 1 mA, 100 ohm''','BAS70, BAS70-04, BAS70-05, BAS70-06, Schottky barrier diode',('Fig.3 Typical Forward Characteristics','Fig.4 Typical Reverse Characteristics','Fig. 5 Typical Total Capacitance VS. Reverse Voltage'),
    (3,'^^Fig.3',[125,75,25,0,-40],1e-3,(LIN(0,1.6),LOG(.1,100))),(3,'^^Fig.4',[-40,0,25,70,125],1e-3,(LIN(0,70),LOG(.1,1e4))),(4,'^^Fig. 5',(LIN(0,20),LIN(0,2.2))),fit=(.0015,.015))
small({f'{m} RHG':(SOD123_O,f'{v} V 500 mA Schottky diode in SOD-123',dict(v=v,extra=extra,vf_place=(3,at))) for m,v,at,extra in (
        ('B0520LW',20,0,'vf_V|2|//0.385|1|IF 500 mA, 25 C\nvf_100mA_V|2|//0.300|1|IF 100 mA, 25 C\nir_uA|2|//250|1|VR 20 V, 25 C\nir_10V_uA|2|//75|1|VR 10 V, 25 C'),
        ('B0530W',30,1,'vf_V|2|//0.430|1|IF 500 mA, 25 C\nvf_100mA_V|2|//0.375|1|IF 100 mA, 25 C\nir_uA|2|//130|1|VR 30 V, 25 C\nir_15V_uA|2|//20|1|VR 15 V, 25 C'),
        ('B0540W',40,2,'vf_V|2|//0.510|1|IF 500 mA, 25 C\nvf_1000mA_V|2|//0.620|1|IF 1000 mA, 25 C\nir_uA|2|//20|1|VR 40 V, 25 C\nir_20V_uA|2|//10|1|VR 20 V, 25 C'))},'B0520LW_SER','Version J2112','''vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//500|0.001|forward current; derated with the lead temperature in Fig. 2
ifsm_A|1|//5.5|1|8.3 ms half sine on rated load
pd_W|1|//410|0.001|25 C ambient
tj_max_C|1|-55//125|1|junction temperature
theta_K_W|2|/244/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|2|/244/|1|junction to ambient
cj_pF|2|//170|1|VR 0 V, 1 MHz; the column is headed value
{extra}''','B0520LW, B0530W, B0540W, Schottky barrier diode',('Fig.1 Forward Characteristics','Fig.4 Typical Capacitance vs. Reverse Voltage'),(3,'^^Fig.1',[25],1,(LIN(.1,.7),LOG(.01,1))),None,(3,'^^Fig.4',(LIN(0,25),LOG(1,1000))),fit=(.05,.5),
    ir_why='The sheet draws no leakage curve, only table limits at 25 C.',notes=['The forward figure draws 25 C only, one curve for each type.'])
small({f'SD103{a}W RHG':(SOD123_T,f'{v} V 350 mA Schottky diode in SOD-123',dict(v=v,vt=t)) for a,v,t in (('A',40,30),('B',30,20),('C',20,10))},'SD103AW_SER','Version E2606','''vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//350|0.001|mean forward current, TL 100 C
ifrm_A|1|//1.5|1|repetitive peak, t up to 1.0 s
pd_W|1|//400|0.001|25 C ambient, 10 x 5 mm copper pads
tj_max_C|2|-55//125|1|junction temperature
theta_K_W|2|//300|1|junction to ambient, 10 x 5 mm copper pads; no junction-to-lead value
theta_ja_K_W|2|//300|1|junction to ambient, 10 x 5 mm copper pads
vf_V|2|//0.60|1|IF 200 mA, 25 C, pulse 0.3 ms
vf_20mA_V|2|//0.37|1|IF 20 mA, 25 C, pulse 0.3 ms
v_br_V|2|{v}//|1|IR 10 uA
ir_uA|2|//5|1|VR {vt} V, 25 C, pulse 30 ms
cj_pF|2|/50/|1|VR 0 V, 1 MHz''','SD103AW, SD103BW, SD103CW, Schottky barrier diode',('Fig.2 Typical Junction Capacitance','Fig.3 Typical Reverse Characteristics','Fig.4 Typical Forward Characteristics'),(3,'^^Fig.4',[125,85,25,-55],1e-3,(LIN(0,.8),LOG(.1,1000))),(3,'^^Fig.3',[25,75,85,125],1,(LIN(0,40),LOG(.01,1e4))),
    (3,'^^Fig.2',(LIN(0,40),LOG(1,100))),fit=(.035,.35),amb=dict(vf='TJ',ir='TJ',cj='TA'),why=dict(ifsm_A='The sheet gives a repetitive surge of 1.5 A for up to 1 s and no non-repetitive rating.'))

# Panjit: table on p. 1, figures on p. 2; the captions of some sheets are drawn, not written: the plot is then named by a point inside it
NUMBERED = 'Pin 1 is the cathode, pin 2 the anode, as numbered in the circuit drawing on p. 1; the colour band marks the cathode.'
SMA_P = lambda p:two('SMA (DO-214AC, Panjit)',[4.6,2.9,2.44],3.73,2.07,2.06,f'p. 1 outline drawing, maxima; p. {p} mounting pad layout: pads 2.07 x 2.06 mm, gap 1.66 mm, 5.80 mm over both',note=NUMBERED)
SMB_P = lambda p:two('SMB (DO-214AA, Panjit)',[4.7,3.94,2.44],4.05,2.29,2.72,f'p. 1 outline drawing, maxima; p. {p} mounting pad layout: pads 2.29 x 2.72 mm, gap 1.76 mm, 6.34 mm over both',note=NUMBERED)
SMC_P = two('SMC (DO-214AB, Panjit)',[7.11,6.22,2.62],6.87,3.03,3.82,'p. 1 outline drawing, maxima; p. 3 mounting pad layout: pads 3.03 x 3.82 mm, gap 3.84 mm, 9.90 mm over both',note=NUMBERED)
SOD123_P = two('SOD-123 (Panjit)',[2.8,1.8,1.35],3.28,.97,1.22,'p. 1 outline drawing, maxima; p. 3 mounting pad layout: pads 0.97 x 1.22 mm, gap 2.31 mm, 4.25 mm over both',note=NUMBERED)
SOD323_P = two('SOD-323 (Panjit)',[1.95,1.35,.9],2.17,.73,.5,'p. 1 outline drawing, maxima; p. 3 mounting pad layout: pads 0.73 x 0.50 mm, centres 2.17 mm, 2.90 mm over both',note=NUMBERED)


def sot(pins,small=False,numbers=True):
    name,body,x,y,w,h = ('SOT-323',[2.2,1.35,1.1],.65,.925,.65,.8) if small else ('SOT-23',[3.04,1.4,1.1],.95,1.,.8,.9)
    return dict(name=f'{name} (Panjit)',body_mm=body,pins=dict(zip('123',pins)),lands_mm=[[1,-x,y,w,h],[2,x,y,w,h],[3,0,-y,w,h]],
        loc=f'p. 1 outline drawing, maxima; p. 3 mounting pad layout: pads {w:g} x {h:g} mm, rows {2*y:g} mm apart, {x:g} mm to the centre line; circuit drawings on p. 1',
        note=ONE+('' if 'not connected' in pins else TWIN)+('' if numbers else ' Pin numbers assigned here as usual for SOT-23; the sheet draws the circuit in the outline (top view) and prints no numbers.'))


def declared(pdf,rows,_plain=base.declared):
    """A table row checked against the page as usual; in the Panjit sheets, whose letters are set apart, against the page without the single spaces too."""
    out = {}
    for row in rows.splitlines():
        try:
            out.update(_plain(pdf,row))
        except ValueError:
            if pdf.parent.name!='panjit':
                raise
            keep = partgen_fet.text
            partgen_fet.text = lambda *a:re.sub(r'(?<=\S) (?=\S)','',keep(*a))
            try:
                out.update(_plain(pdf,row))
            finally:
                partgen_fet.text = keep
    return out


base.declared = declared


def panjit(parts,file,revision,vf,ir,cj,rows,family,names,**k):
    """parts: {mpn: (package, what, {own columns and fields})}; vf, ir, cj: (caption or point, temperatures, factor, ends); names: the captions as printed."""
    fields = dict(vf=vf and (2,*vf),ir=ir and (2,*ir),cj=cj and (2,*cj),labels={at:n for at,n in zip([q[0] for q in (vf,ir,cj) if q],names)})
    for mpn,(package,what,own) in parts.items():
        own = dict(own)
        extra = {a:own.pop(a) for a in ('extra',) if a in own}
        d = dict(maker='Panjit',folder='panjit',file=file,revision=revision,package=package,rows=rows+extra.get('extra',''),ambient=dict(vf='TJ',ir='TJ',cj='TJ'),what=what,family=f'Panjit {family}',model_why='The sheet names no SPICE model; the maker\'s model pages were not searched for it.')
        series({mpn:own},**{**d,**{a:b for a,b in fields.items() if b},**k})


_RECT = """vrrm_V|1|//{{v}}|1|recurrent peak
if_avg_A|1|//{amps}|1|average forward current{at}; derated with the lead temperature in Fig. 1
ifsm_A|1|//{surge}|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating junction and storage temperature
vf_V|1|//{vf}|1|IF {amps} A, 25 C
ir_uA|1|//1|1|rated VR, 25 C
"""
PCT = lambda lo,hi:(LIN(0,140),LOG(lo,hi))
JUNC = (LOG(.1,100),LOG(1,100))
GP = ', glass passivated junction'
STEEP = 'The leakage figure draws the curves straight up at 100 % of the rated voltage, into each other; they are kept to 95 % of it.'
UNEVEN = 'The grid of the capacitance figure is drawn unevenly, its lines up to 3 % of the axis off a logarithmic scale; the curve is read between the ends of the axes, good to about 7 %.'
_HOT = lambda v:f'ir_125C_uA|1|//{v}|1|rated VR, 125 C\n'
_TRR = 'trr_ns|1|//{t}|1|IF 0.5 A, IR 1 A, recovered to 0.25 A\n'
panjit({'S1A':(SMB_P(3),'50 V 1 A standard rectifier in SMB',dict(v=50))},'S1A_SER','REV.07, May 2, 2018',('Fig.2',[25],1,(LIN(.6,2),LOG(.1,100))),('Fig.3-TYPICAL',[25,100,125],1,PCT(.01,100)),('Fig.5',JUNC),
    _RECT.format(amps=1,at=', TL 100 C',surge=30,vf='1.1')+_HOT(50)+'cj_pF|1|/12/|1|VR 4 V, 1 MHz\ntheta_K_W|1|/30/|1|junction to lead, 8 mm2 land areas, 0.013 mm thick\n','S1A to S1M, surface mount rectifier'+GP,
    ('Fig.2 TYPICAL INSTANTANEOUS FORWARD CHARACTERISTICS','Fig.3-TYPICAL REVERSE CHARACTERISTIC','Fig.5 TYPICAL JUNCTION CAPACITANCE'),percent=True,fit=(.1,1),boxed={'Fig.5':((111.97,591.76,241.81,717.41),.9)},ir_to=.95,notes=[UNEVEN,STEEP])
panjit({f'S2{a}':(SMB_P(4),f'{v} V 2 A standard rectifier in SMB',dict(v=v)) for a,v in (('A',50),('B',100),('K',800))},'S2A_SER','REV.08, March 26, 2025',((437,437),[25],1,(LIN(0,1.2),LOG(.001,10))),('Fig.3-TYPICAL',[25,100,125],1,PCT(.01,100)),('Fig.5',JUNC),
    _RECT.format(amps=2,at='',surge=60,vf='1.1')+_HOT(125)+'ifsm_1ms_A|1|//130|1|1 ms square wave, one non-repetitive cycle\ncj_pF|1|//30|1|VR 4 V, 1 MHz\ntheta_K_W|1|/16/|1|junction to lead, 8 x 8 mm pads\n','S2A to S2M, surface mount rectifier'+GP,
    ('FIG.2 TYPICAL FORWARD CHARACTERISTICS','Fig.3-TYPICAL REVERSE CHARACTERISTIC','Fig.5 TYPICAL JUNCTION CAPACITANCE'),percent=True,fit=(.2,2),ambient=dict(vf='TA',ir='TJ',cj='TJ'),ir_to=.95,boxed={(437,437):((372.10,375.85,499.0,498.9),.85),'Fig.5':((110.79,572.66,243.52,701.07),.9)},notes=['The sheet prints Fig. 2 under two figures; the forward one is meant.',UNEVEN,STEEP])
panjit({f'S3{a}':(SMC_P,f'{v} V 3 A standard rectifier in SMC',dict(v=v)) for a,v in (('A',50),('B',100),('K',800))},'S3A_SER','REV.10S, May 23, 2022',((430,252),[25],1,(LIN(.6,2),LOG(.1,100))),((186,429),[25,100,125],1,PCT(.01,100)),((177,644),JUNC),
    _RECT.format(amps=3,at=', TL 75 C',surge=200,vf='1.2')+_HOT(250)+'cj_pF|1|//53|1|VR 4 V, 1 MHz\ntheta_K_W|1|/10/|1|junction to lead, FR-4, one-sided copper, 100 cm2 pad area\ntheta_ja_K_W|1|/40/|1|junction to ambient, FR-4, one-sided copper, 100 cm2 pad area\n','S3A to S3M, surface mount rectifier'+GP,
    ('Fig.2 TYPICAL INSTANTANEOUS FORWARD CHARACTERISTICS','Fig.3-TYPICAL REVERSE CHARACTERISTIC','Fig.5 TYPICAL JUNCTION CAPACITANCE'),percent=True,fit=(.3,3),boxed={(177,644):((114.38,583.12,243.0,708.28),1.5,True)},ir_to=.95,vf_joint=(23.1,25.7),notes=[UNEVEN,STEEP])
panjit({f'RS1{a}':(SMA_P(3),f'{v} V 1 A fast rectifier in SMA',dict(v=v,t=t)) for a,v,t in (('A',50,150),('B',100,150),('K',800,500))},'RS1A_SER','REV.09S, March 28, 2018',((188,431),[25],1,(LIN(.3,1.7),LOG(.001,10))),((185,655),[25,100,150],1,PCT(.1,1000)),((429,429),JUNC),
    _RECT.format(amps=1,at='',surge=30,vf='1.3')+_HOT(150)+_TRR+'cj_pF|1|//12|1|VR 4 V, 1 MHz\ntheta_K_W|1|/32/|1|junction to lead, 8 mm2 land areas, 0.013 mm thick\ntheta_ja_K_W|1|/100/|1|junction to ambient, 8 mm2 land areas, 0.013 mm thick\n','RS1A to RS1M, surface mount fast recovery rectifier'+GP,
    ('Fig.3-TYPICAL INSTANTANEOUS FORWARD CHARACTERISTICS','Fig.5-TYPICAL REVERSE CHARACTERISTIC','Fig.4 TYPICAL JUNCTION CAPACITANCE'),percent=True,fit=(.1,1),ir_to=.95,cj_joint=(5.9,6.5),notes=[STEEP])
panjit({f'US1{a}':(SMA_P(3),f'{v} V 1 A ultrafast rectifier in SMA',dict(v=v,t=t,drop=d,vf_place=(3,at))) for a,v,t,d,at in (('A',50,50,1,0),('B',100,50,1,0),('K',800,100,'1.7',2))},'US1A_SER','REV.10, August 13, 2026',('Fig.3',[25],1,(LIN(.6,1.8),LOG(.01,10))),('Fig.4-TYPICAL',[25,100,150],1,PCT(.1,1000)),('Fig.5',JUNC),
    _RECT.format(amps=1,at='',surge=30,vf='{drop}')+_HOT(100)+_TRR+'cj_pF|1|/17/|1|VR 4 V, 1 MHz\ntheta_K_W|1|/30/|1|junction to lead, 8 mm2 land areas, 0.013 mm thick\ntheta_jc_K_W|1|/28/|1|junction to case, 100 cm2 FR4 board\n','US1A to US1M, surface mount ultrafast rectifier'+GP,
    ('Fig.3 FORWARD CHARACTERISTICS','Fig.4-TYPICAL REVERSE CHARACTERISTIC','Fig.5 TYPICAL JUNCTION CAPACITANCE'),percent=True,fit=(.1,1),ambient=dict(vf='TA',ir='TJ',cj='TJ'),boxed={'Fig.3':((116,367.2,260,515.3),.9)},ir_to=.95,notes=[MERGED('50 to 200 V, 400 V, 600 to 1000 V'),STEEP])
panjit({'ES2C':(SMA_P(4),'150 V 2 A superfast rectifier in SMA',dict(v=150,drop='0.95'))},'ES2A_SER','REV.03S, February 25, 2019',('Fig.6',[150,125,75,25],1,(LIN(0,1),LOG(.001,10))),('Fig.3',[25,75,125,150],1,(LIN(40,200),LOG(.001,10))),('Fig.2',(LOG(1,100),LOG(1,100))),
    _RECT.format(amps=2,at='',surge=50,vf='{drop}').replace('the lead','the case')+_TRR.format(t=35)+'cj_pF|1|/25/|1|VR 4 V, 1 MHz\ntheta_K_W|1|/30/|1|junction to case, FR4, one-sided copper, 100 cm2 pad area; no junction-to-lead value\ntheta_ja_K_W|1|/150/|1|junction to ambient, FR4, one-sided copper, mini pad\n',
    'ES2A to ES2J, surface mount superfast rectifier'+GP,('Fig.6 Typical Forward Characteristics','Fig.3 Typical Reverse Characteristics','Fig.2 Typical Junction Capacitance'),fit=(.2,2),shared='Fig. 3 and Fig. 6 are drawn for the 50 to 200 V types together')
panjit({f'SK3{n}':(SMC_P,f'{n}0 V 3 A Schottky rectifier in SMC',dict(v=n*10,drop=d,leak=l,tj=t,vf_place=(2,at),ir=(2,(190,434),temps,1000,(LIN(0,100),LOG(.001,10))))) for n,d,l,t,at,temps in (
        (2,'0.5','0.2',125,0,[25,75,100]),(3,'0.5','0.2',125,0,[25,75,100]),(4,'0.5','0.2',150,0,[25,75,100]))},'SK32_SER','REV.09S, April 19, 2018',((427,233),[25],1,(LIN(.2,1.1),LOG(.1,50))),((190,434),None,1000,None),None,
    """vrrm_V|1|//{v}|1|recurrent peak
if_avg_A|1|//3|1|average forward current; derated with the lead temperature in Fig. 1
ifsm_A|1|//100|1|8.3 ms half sine on rated load
tj_max_C|1|-55//{tj}|1|operating junction temperature
vf_V|1|//{drop}|1|IF 3 A, 25 C, pulse 300 us, 1 % duty
ir_uA|1|//{leak}|1000|rated VR, 25 C
ir_100C_uA|1|//20|1000|rated VR, 100 C
theta_K_W|1|/15/|1|junction to lead, FR4, one-sided copper, 100 cm2 pad area
theta_ja_K_W|1|/110/|1|junction to ambient, FR4, one-sided copper, mini pad
""",'SK32 to SK36, surface mount Schottky barrier rectifier',('Fig.2- TYPICAL INSTANTANEOUS FORWARD CHARACTERISTICS','Fig.3- TYPICAL REVERSE CHARACTERISTICS'),percent=True,fit=(.3,3),ir_to=.95,boxed={(190,434):((125.8,359.6,257.4,512.3),.75)},cj_why='The sheet gives neither a capacitance value nor a capacitance figure.',
    notes=['The forward figure draws 25 C only, one curve for 20 to 40 V and one for 50 to 60 V; the leakage figure draws the same two groups, the second dashed.',STEEP])

# the figures of the three BAT54 sheets are the same pictures (the capacitance one redrawn, equal within a line's width); curves traced by dark pixels, the forward curves of 75 and 100 C up to where they run into the others
BAT54_EYE = {'Fig.4':(('linear','log',(0,1,1e-4,1)),[
    [(.0645,1.07e-4),(.0792,1.71e-4),(.0938,2.72e-4),(.1115,4.34e-4),(.1276,6.93e-4),(.1437,1.105e-3),(.1613,1.764e-3),(.1819,2.81e-3),(.2024,4.49e-3),(.2229,7.16e-3),(.2449,.01143),(.2742,.01823),(.3094,.02909),(.3504,.04642),(.3783,.05863),(.4136,.0741),(.4517,.0935),(.4957,.1182),(.5397,.1492),(.5821,.1885),(.6203,.2381),(.6584,.3008),(.7024,.3928)],
    [(.1056,1.07e-4),(.1203,1.71e-4),(.1349,2.72e-4),(.1525,4.34e-4),(.1672,6.93e-4),(.1848,1.105e-3),(.2024,1.764e-3),(.22,2.81e-3),(.2376,4.49e-3),(.2552,7.16e-3),(.2771,.01143),(.3035,.01823),(.3343,.02909),(.3725,.04642),(.398,.05863)],
    [(.1437,1.07e-4),(.1584,1.71e-4),(.1731,2.72e-4),(.1877,4.34e-4),(.2024,6.93e-4),(.217,1.105e-3),(.2346,1.764e-3),(.2507,2.81e-3),(.2669,4.49e-3),(.2845,7.16e-3),(.305,.01143),(.3285,.01823),(.3563,.02909),(.3915,.04642),(.4135,.05863)],
    [(.2317,1.07e-4),(.2434,1.71e-4),(.2552,2.72e-4),(.2698,4.34e-4),(.2816,6.93e-4),(.2933,1.105e-3),(.308,1.764e-3),(.324,2.81e-3),(.3373,4.49e-3),(.3519,7.16e-3),(.3666,.01143),(.3871,.01823),(.4091,.02909),(.4355,.04642),(.4546,.05863),(.478,.0741),(.5044,.0935),(.5365,.1182),(.5746,.1492),(.6225,.1885),(.68,.2381),(.745,.3008),(.827,.3928)]]),
    'Fig.3':(('linear','log',(20,100,.01,100)),[[(20.5,.0339),(29.9,.04),(40.2,.0488),(50.3,.0557),(60.1,.0646),(70.2,.0725),(80.1,.0841),(90.2,.0976),(99.5,.111)],[(20.5,1.78),(29.9,2.03),(40.2,2.36),(50.3,2.69),(60.1,2.97),(70.2,3.34),(80.1,3.68),(90.2,4.07),(99.5,4.64)],
        [(20.5,8.41),(29.9,9.6),(40.2,10.95),(50.3,12.1),(60.1,13.4),(70.2,14.7),(80.1,16.),(90.2,18.),(99.5,19.8)],[(20.5,38.4),(29.9,43.8),(40.2,49.2),(50.3,55.2),(60.1,60.),(70.2,65.1),(80.1,71.9),(90.2,79.4),(99.5,87.6)]]),
    'Fig.2':(('linear','linear',(0,30,0,15)),[[(.07,9.3),(.1,8.19),(.206,7.45),(.343,6.71),(.48,6.23),(.616,5.9),(.89,5.35),(1.23,4.86),(1.64,4.37),(2.26,3.85),(2.95,3.42),(3.63,3.07),(4.52,2.79),(5.69,2.5),(6.71,2.29),(8.08,2.13),(11.5,1.89),(13.6,1.81),(16.3,1.74),(19.,1.67),(21.8,1.61),(25.9,1.54),(29.8,1.48)]])}
BAT54_P = dict(vf=('Fig.4',[125,100,75,25],1,(LIN(0,1),LOG(1e-4,1))),ir=('Fig.3',[25,75,100,125],1,(LIN(20,100),LOG(.01,100))),cj=('Fig.2',(LIN(0,30),LIN(0,15))),eye=BAT54_EYE,names=('Fig.4 Typical Forward Characteristics','Fig.3 Typical Reverse Characteristics','Fig.2 Typical Junction Capacitance'),percent=True,fit=(.01,.1))
_BAT54 = """vrrm_V|1|//30|1|peak repetitive
if_avg_A|1|//0.2|1|average forward current{at}; derated with the ambient temperature in Fig. 1
ifsm_A|1|//{surge}|1|1 s
tj_max_C|1|-55//125|1|operating junction and storage temperature
vf_V|1|//0.6|1|IF 100 mA, 25 C
vf_1mA_V|1|//0.32|1|IF 1 mA, 25 C
ir_uA|1|//2|1|VR 25 V, 25 C
cj_pF|1|//10|1|VR 1 V; the sheet does not say whether typical or maximum
theta_K_W|1|/{ja}/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|/{ja}/|1|junction to ambient
"""
_KIND = (('',SINGLE,'Schottky diode'),('A',COMMON_A,'dual common-anode Schottky diode'),('C',COMMON_K,'dual common-cathode Schottky diode'),('S',SERIAL,'dual series Schottky diode'))
panjit({f'BAT54{a}':(sot(p),f'30 V 200 mA {w} in SOT-23',{}) for a,p,w in _KIND},'BAT54_SER','REV.10S, September 4, 2017',rows=_BAT54.format(at=', TA 75 C',surge='0.6',ja=500)+'ifrm_A|1|//300|0.001|repetitive peak, tp 8.3 ms, 50 % duty\npd_W|1|//225|0.001|25 C ambient\nvf_0A1m_V|1|/0.22/|1|IF 0.1 mA, 25 C\n',family='BAT54 series, surface mount Schottky barrier',**BAT54_P)
panjit({f'BAT54{a}W':(sot(p,True),f'30 V 200 mA {w} in SOT-323',{}) for a,p,w in _KIND},'BAT54W_SER','REV.10S, September 21, 2016',rows=_BAT54.format(at='',surge='0.6',ja=635)+'pd_W|1|//200|0.001|25 C ambient\n',family='BAT54W series, surface mount Schottky barrier',**BAT54_P)
panjit({'BAT54WS':(SOD323_P,'30 V 200 mA Schottky diode in SOD-323',{})},'BAT54WS_SER','REV.12S, November 1, 2016',rows=_BAT54.format(at=', TA 75 C',surge=1,ja=500),family='BAT54WS, surface mount Schottky barrier',**BAT54_P)
panjit({f'SD103{a}W':(SOD123_P,f'{v} V 350 mA Schottky diode in SOD-123',dict(v=v,vt=t)) for a,v,t in (('A',40,30),('B',30,20),('C',20,10))},'SD103AW_SER','REV.04, April 28, 2016',('Fig.4',[125,100,75,25],1e-3,(LIN(0,1.2),LOG(.1,1000))),('Fig.3',[25,75,100,125],1,(LIN(4,40),LOG(1,1e4))),((428,250),(LIN(0,40),LOG(.1,100))),
    """vrrm_V|1|//{v}|1|recurrent peak
if_avg_A|1|//0.35|1|average forward current, TA 75 C; derated with the ambient temperature in Fig. 1
ifsm_A|1|//2|1|10 us
tj_max_C|1|-55//125|1|operating junction and storage temperature
vf_V|1|//0.6|1|IF 200 mA, 25 C
vf_20mA_V|1|//0.37|1|IF 20 mA, 25 C
ir_uA|1|//5|1|VR {vt} V, 25 C
cj_pF|1|/50/|1|VR 0 V
theta_K_W|1|//300|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|//300|1|junction to ambient
""",'SD103AW to SD103CW, surface mount Schottky barrier',('Fig.4 Typical Forward Characteristics','Fig.3 Typical Reverse Characteristics','Fig.2 TYPICAL JUNCTION CAPACITANCE'),fit=(.035,.35),boxed={(428,250):((355.6,194,499.9,328),.9)},shared='the figures are drawn for the three types together',cut=.35,
    doubts=[dict(kind='figure',keys=['vf_vs_if','vf_vs_if_75C','vf_vs_if_100C','vf_vs_if_125C'],says='The four forward curves run together from about 0.15 to 0.35 A and are drawn in pieces that end there; at 0.6 A four ends lie from 0.80 to 0.90 V and nothing in the figure says which is which.',
        used='the curves up to 0.35 A; from 0.15 A on any of them may be off by up to 0.02 V.')])

SW_VF,SW_IR,SW_CJ = (LIN(.2,1.4),LOG(.1,1000)),(LIN(0,100),LOG(.001,10)),(LIN(0,8),LIN(0,4))
SW_NAMES = ('FIG. 1-TYPICAL FORWARD CHARACTERISTIC','FIG. 2-TYPICAL REVERSE CHARACTERISTICS','FIG. 3 TYPICAL JUNCTION CAPACITANCE')
_SW = """vrrm_V|1|//{v}|1|peak reverse voltage; the sheet rates the reverse voltage at {vr} V
if_avg_A|1|//{io}|0.001|average rectified current, half wave, resistive load, 50 Hz or more
ifsm_A|1|//{peak}|1|1 us
pd_W|1|//{pd}|0.001|25 C ambient
tj_max_C|1|-55//150|1|junction temperature
"""
_RR = ', IF 10 mA to IR 1 mA, VR 6 V, 100 ohm'
panjit({m:(sot(SINGLE),f'{v} V {io} mA {w} in SOT-23',dict(v=v,vr=vr,io=io,peak=s,vm=vm,im=im,c=c,t=t)) for m,v,vr,io,s,vm,im,c,t,w in (('BAS16',100,75,250,2,'0.855',10,2,6,'switching diode'),('BAS19',120,100,200,'2.5','1.0',100,'1.5',50,'switching diode'),
        ('BAS20',200,150,200,'2.5','1.0',100,'1.5',50,'high-voltage switching diode'),('BAS21',250,200,200,'2.5','1.0',100,'1.5',50,'high-voltage switching diode'))},'BAS16_SER','REV.05S, September 27, 2018',((205,247),[25],1e-3,(LIN(0,2),LOG(.01,1000))),((472,243),[25,75,125],1,SW_IR),((205,518),SW_CJ),
    _SW.replace('{pd}','350')+"""vf_V|1|//{vm}|1|IF {im} mA, 25 C
ir_uA|1|//1|1|VR {vr} V, 25 C
cj_pF|1|/{c}/|1|VR 0 V, 1 MHz
trr_ns|1|//{t}|1|IF 10 mA to IR 1 mA, VR 6 V, 100 ohm
theta_K_W|1|/357/|1|junction to ambient, FR-4, one-sided copper, 100 cm2 pad area; no junction-to-lead value
theta_ja_K_W|1|/357/|1|junction to ambient, FR-4, one-sided copper, 100 cm2 pad area
""",'BAS16 to BAS21, surface mount switching diode',SW_NAMES,fit=(.02,.2),shared='the figures are drawn for the four types together')
_SW2 = """vf_V|1|//1.25|1|IF 150 mA, 25 C
vf_50mA_V|1|//1.0|1|IF 50 mA, 25 C
vf_10mA_V|1|//0.855|1|IF 10 mA, 25 C
vf_1mA_V|1|//0.715|1|IF 1 mA, 25 C
ir_uA|1|//2.5|1|VR 75 V, 25 C
"""
panjit({'BAL99':(sot(('not connected','K (cathode)','A (anode)'),numbers=False),'100 V 150 mA switching diode in SOT-23',dict(v=100,vr=75,io=150,peak='4.0',pd=250))},'BAW56_SER','REV.03S, July 19, 2017',((182,230),[25],1e-3,SW_VF),((426,229),[25,75,125],1,SW_IR),((184,476),SW_CJ),
    _SW+_SW2+"""ir_25V_uA|1|//0.03|1|VR 25 V, 25 C
cj_pF|1|//1.5|1|VR 0 V, 1 MHz
trr_ns|1|//4.0|1|IF 10 mA to IR 1 mA, VR 6 V, 100 ohm
theta_K_W|1|/205/|1|junction to case; no junction-to-lead value
theta_ja_K_W|1|/360/|1|junction to ambient
""",'BAW56, BAV70, BAV99, BAL99, surface mount switching diode',SW_NAMES,fit=(.01,.15))
panjit({m:(sot(SINGLE,numbers=False),'100 V 150 mA switching diode in SOT-23',dict(v=100,vr=75,io=150,peak=4,pd=250,c=c,extra=x)) for m,c,x in (('MMBD4148','1.5',_SW2+'ir_20V_uA|1|//0.025|1|VR 20 V, 25 C\n'),('MMBD4448','4.0','vf_V|1|//1.0|1|IF 100 mA, 25 C\nvf_5mA_V|1|//0.72|1|IF 5 mA, 25 C\nir_uA|1|//2.5|1|VR 75 V, 25 C\n'))},
    'MMBD4148_SER','REV.04, June 19, 2025',('FIG. 1-TYPICAL',[25],1e-3,SW_VF),('FIG. 2-TYPICAL',[25,75,125],1,SW_IR),None,_SW.replace('average rectified current, half wave, resistive load, 50 Hz or more','average forward current, TA 25 C')+"""cj_pF|1|//{c}|1|VR 0 V, 1 MHz; the sheet does not say whether typical or maximum
trr_ns|1|//4.0|1|IF 10 mA to IR 1 mA, VR 6 V, 100 ohm
theta_K_W|1|/357/|1|junction to ambient; no junction-to-lead value
theta_ja_K_W|1|/357/|1|junction to ambient
""",'MMBD4148, MMBD4448, surface mount switching diode',SW_NAMES,fit=(.01,.15),cj_why='The sheet has no capacitance figure, one table value at 0 V only.',shared='the figures are drawn for the two types together')
panjit({'1N4148W':(SOD123_P,'100 V 200 mA switching diode in SOD-123',dict(v=100,vr=75,io=200,peak=4,pd=410))},'1N4148W_SER','REV.05S, September 18, 2019',('Fig.1',[150,125,75,25],1,(LIN(.4,1.2),LOG(.01,1))),((431,237),[25,75,125],1,SW_IR),((186,485),SW_CJ),
    _SW.replace('average rectified current, half wave, resistive load, 50 Hz or more','average forward current, TA 25 C')+_SW2.replace('1.0|','1|')+"""ir_20V_uA|1|//0.025|1|VR 20 V, 25 C
cj_pF|1|//1.5|1|VR 0 V, 1 MHz; the sheet does not say whether typical or maximum
trr_ns|1|//4|1|IF 10 mA to IR 1 mA, VR 6 V, 100 ohm
theta_K_W|1|/329/|1|junction to lead, FR4, one-sided copper, 100 cm2 pad area
theta_jc_K_W|1|/257/|1|junction to case, FR4, one-sided copper, 100 cm2 pad area
theta_ja_K_W|1|/450/|1|junction to ambient
""",'1N4148W, surface mount switching diode',('Fig.1 Typical Forward Characteristics','FIG. 2 TYPICAL REVERSE CHARACTERISTICS','FIG. 3 TYPICAL JUNCTION CAPACITANCE'),fit=(.015,.15))

# Sheets of further makers, read from the copies at LCSC (folder `lcsc`, the file is LCSC's part code)
def sheet(maker,parts,file,revision,vf,ir,cj,rows,family,names,folder='lcsc',amb='TJ',**k):
    """parts: {mpn: (package, what, {own columns and fields})}; vf, ir, cj: (page, caption or point, temperatures, factor, ends), cj without temperatures and factor;
    names: the captions as printed, for vf, ir and cj in this order, without the missing figures."""
    figures = [(key,q) for key,q in (('vf',vf),('ir',ir),('cj',cj)) if q]
    for mpn,(package,what,own) in parts.items():
        d = dict(maker=maker,folder=folder,file=file,revision=revision,package=package,rows=rows,ambient=amb,what=what,family=f'{maker} {family}',labels={q[1]:n for (_,q),n in zip(figures,names)},
            model_why='The sheet names no SPICE model; the maker\'s model pages were not searched for it.',**dict(figures))
        series({mpn:own},**{**d,**k})


# forward curves drawn in pieces: their vertices, joined piece to piece by place and direction, in axis units; the Toshiba figures and Fig. 4 of the BAV99 sheet are bitmaps, traced between the grid lines up to where the curves run together
BAT54D_EYE = {'Figure 1':(('linear','log',(0,1,1e-4,1)),[
    [(.07253,.0001002),(.08505,.0001677),(.09757,.0002804),(.11,.0004692),(.1227,.0007843),(.1373,.001306),(.1541,.002161),(.1735,.003548),(.1966,.005746),(.2228,.009175),(.253,.01435),(.2884,.02172),(.3278,.03182),(.3703,.04526),(.416,.06218),(.4628,.08423),(.5107,.1124),(.5593,.1487),(.6082,.1955),(.6575,.2558),(.708,.328),(.7585,.4201),(.8094,.5346),(.8609,.6732)],
    [(.1614,.0001654),(.1761,.0002852),(.1901,.000493),(.2057,.0008489),(.22,.001467),(.2351,.002528),(.2537,.004319),(.2755,.007298),(.3027,.01207),(.3344,.01951),(.3707,.03067),(.4116,.04656),(.4563,.06821),(.5037,.0972),(.5542,.1334),(.6053,.1816),(.6584,.2396),(.7132,.3069),(.7698,.3787),(.8272,.4585),(.8868,.5137),(.9458,.5876)],
    [(.2146,.0001013),(.2289,.0001651),(.2416,.000271),(.2533,.0004457),(.2663,.0007311),(.2809,.001195),(.2924,.001849),(.3084,.003009),(.3243,.0049),(.3418,.007942),(.3612,.01279),(.3808,.02054),(.4085,.03168),(.4399,.04805),(.4767,.06912),(.5185,.09606),(.555,.1278),(.5965,.162),(.6308,.1953),(.6797,.2479),(.7303,.3038),(.7814,.362),(.8336,.4292),(.8849,.514)],
    [(.2771,.0001603),(.2873,.000269),(.302,.0004458),(.3122,.0007076),(.3238,.001188),(.3365,.00199),(.349,.003135),(.3649,.005213),(.3816,.008645),(.4002,.01413),(.4221,.02304),(.4444,.03733),(.4773,.05732),(.5144,.08431),(.5518,.1139),(.5929,.1449),(.6378,.1974),(.687,.2598),(.7379,.3227),(.7907,.3896),(.8447,.4668),(.8983,.5544),(.9519,.6662)],
    [(.3447,.0001002),(.3545,.0001668),(.3648,.0002774),(.3732,.0004625),(.3825,.0007702),(.3914,.001283),(.4005,.002138),(.4102,.003558),(.4212,.005908),(.4323,.00981),(.4452,.01623),(.4602,.02671),(.4794,.0434),(.5077,.06757),(.5474,.09741),(.5899,.1365),(.636,.1834),(.6847,.237),(.736,.2927),(.7884,.3531),(.8411,.4214),(.895,.4883),(.949,.5632)],
    ])}
BAT54D_EYE['Figure 2'] = ('linear','log',(0,30,.001,100)),[
    [(1.246,.006647),(2.375,.008613),(3.523,.01108),(4.7,.01395),(5.9,.01726),(7.119,.02098),(8.346,.02535),(9.531,.03116),(10.75,.03597),(11.99,.043),(13.25,.05038),(14.51,.0585),(15.78,.06685),(17.02,.07538),(18.32,.08228),(19.63,.08905),(20.94,.09496),(22.25,.09877),(23.57,.102),(24.87,.1071),(26.17,.1046),(27.47,.1069),(28.76,.1095),(30.05,.1176)],
    [(1.246,.04446),(2.447,.05163),(3.652,.06042),(4.88,.06874),(6.088,.07694),(7.333,.08521),(8.587,.0927),(9.839,.09964),(11.08,.1092),(12.33,.1176),(13.59,.1265),(14.86,.1342),(16.12,.143),(17.39,.1509),(18.62,.1593),(19.89,.1683),(21.15,.1757),(22.42,.1834),(23.69,.1927),(24.96,.2014),(26.23,.2089),(27.5,.2167),(28.77,.2249),(30.01,.2428)],
    [(1.204,1.646),(2.435,1.827),(3.694,1.941),(4.948,2.091),(6.204,2.24),(7.456,2.338),(8.69,2.582),(9.946,2.762),(11.2,2.967),(12.46,3.154),(13.72,3.37),(14.97,3.464),(16.19,3.805),(17.46,3.962),(18.72,4.157),(19.99,4.312),(21.25,4.47),(22.52,4.637),(23.74,4.761),(25.01,4.915),(26.27,5.099),(27.54,5.278),(28.8,5.498),(30.05,5.93)],
    [(1.204,23.85),(2.407,27.79),(3.594,32.12),(4.824,36.73),(6.047,39.95),(7.312,42.91),(8.581,45.63),(9.853,47.95),(11.1,49.7),(12.38,51.38),(13.66,52.27),(14.93,51.89),(16.19,54.3),(17.46,55.57),(18.74,56.85),(20.02,58.72),(21.29,60.61),(22.55,62.66),(23.82,65.27),(25.09,68.55),(26.36,71.8),(27.64,75.33),(28.91,79.88),(30.17,81.89)]]
BAT54D_EYE['Figure 3'] = ('linear','linear',(0,30,0,12)),[
    [(0,10.73),(.2963,10.03),(.6935,9.312),(1.159,8.606),(1.678,7.912),(2.114,7.214),(2.668,6.526),(3.307,5.92),(4.116,5.268),(5.317,4.742),(6.881,4.397),(8.55,4.099),(10.27,3.847),(12.02,3.629),(13.78,3.431),(15.56,3.264),(17.32,3.115),(19.12,2.978),(20.93,2.862),(22.73,2.747),(24.55,2.659),(26.37,2.573),(28.19,2.495),(30.0,2.469)]]
BAV99D_EYE = {(460,177):(('linear','log',(0,1.5,.001,1)),[
    [(.3684,.001007),(.3835,.001363),(.4043,.001837),(.4261,.002473),(.4488,.003323),(.4723,.00446),(.4967,.005976),(.522,.007995),(.5482,.01068),(.576,.01421),(.6019,.01826),(.6322,.02418),(.6636,.03193),(.697,.04195),(.7314,.05498),(.7684,.0715),(.8063,.09277),(.8441,.1193),(.8892,.1491),(.9351,.1841),(.9846,.226),(1.016,.2575),(1.042,.2852),(1.07,.3129),(1.099,.3397),(1.108,.356)],
    [(.5167,.001007),(.5338,.001345),(.5547,.001785),(.565,.002388),(.5836,.003187),(.6012,.004262),(.623,.005656),(.6372,.007257),(.6574,.00967),(.6774,.01288),(.6993,.017),(.7207,.02261),(.7437,.03),(.7684,.03967),(.7965,.05209),(.8289,.0677),(.8648,.08679),(.9001,.1112),(.9372,.1425),(.9796,.1792),(1.029,.2166),(1.06,.2465),(1.08,.2665),(1.104,.2939),(1.13,.322),(1.148,.356)],
    [(.5968,.001016),(.6059,.001314),(.6177,.001687),(.6296,.00218),(.642,.002817),(.6552,.003636),(.6686,.004692),(.6823,.006054),(.6968,.007802),(.7118,.01005),(.7284,.01292),(.7455,.01659),(.7645,.02124),(.7853,.02712),(.8087,.03444),(.8347,.0435),(.8643,.05374),(.8897,.06781),(.9178,.08519),(.9483,.1063),(.9726,.1269),(1.007,.156),(1.044,.1908),(1.08,.2332),(1.102,.2516),(1.127,.2775),(1.154,.3042),(1.18,.3323),(1.188,.3495)],
    [(.6736,.001329),(.6875,.001769),(.701,.002356),(.7146,.003138),(.7274,.004161),(.7397,.005548),(.753,.007391),(.7661,.009841),(.783,.01298),(.7997,.01722),(.8173,.02283),(.8382,.03011),(.8572,.03975),(.8856,.05139),(.9143,.06673),(.9472,.08577),(.9813,.109),(1.018,.1386),(1.056,.1751),(1.095,.2207),(1.12,.2461),(1.145,.2713),(1.171,.2971),(1.19,.3165),(1.21,.3463)],
    [(.74,.001299),(.7493,.001692),(.7586,.002205),(.7695,.002849),(.7757,.003711),(.7854,.004834),(.7954,.006296),(.8069,.008187),(.8206,.01055),(.8365,.01366),(.8546,.01762),(.8734,.02271),(.8949,.02913),(.9181,.03724),(.9415,.0476),(.9679,.06043),(.9954,.07614),(1.023,.09629),(1.054,.1208),(1.086,.1511),(1.12,.188),(1.151,.2349),(1.192,.2776),(1.214,.3072),(1.236,.3358),(1.246,.3495)],
    ])}
DIOTEC_EYE = {(458,430):(('linear','log',(.2,2.2,.001,10)),[
    [(.5388,.001026),(.5623,.001499),(.576,.002224),(.5907,.003298),(.6062,.004889),(.6216,.007248),(.6387,.01073),(.6562,.01589),(.6736,.02353),(.6923,.03482),(.711,.05151),(.7299,.0762),(.75,.1126),(.7704,.1664),(.7915,.2457),(.8137,.3626),(.8388,.5336),(.8646,.7848),(.894,1.15),(.9261,1.679),(.9675,2.339),(1.02,3.303),(1.078,4.589),(1.14,6.261)],
    [(.5661,.001026),(.6031,.001481),(.6307,.002181),(.6594,.003209),(.6886,.004719),(.7179,.00694),(.7479,.0102),(.7781,.01498),(.8085,.022),(.8411,.03222),(.8737,.04719),(.9064,.06911),(.9395,.1012),(.9725,.1481),(1.007,.2165),(1.043,.3158),(1.079,.4605),(1.115,.6707),(1.156,.972),(1.198,1.404),(1.244,1.95),(1.301,2.733),(1.364,3.77),(1.425,5.164)],
    [(.6467,.001037),(.6997,.001472),(.744,.002146),(.7889,.003125),(.8344,.004548),(.8798,.006619),(.9263,.009615),(.9731,.01396),(1.02,.02026),(1.067,.02938),(1.115,.04259),(1.163,.06174),(1.211,.08926),(1.261,.1289),(1.311,.1859),(1.363,.2675),(1.414,.3846),(1.467,.5516),(1.522,.7886),(1.578,1.122),(1.636,1.587),(1.705,2.139),(1.776,2.921),(1.845,3.981)],
    ])}
SL1_EYE = {(300,350):(('linear','log',(.4,1.8,.01,100)),[
    [(.6922,.01012),(.7268,.01459),(.755,.02157),(.7832,.03189),(.812,.04708),(.8409,.0695),(.8698,.1026),(.9002,.1509),(.9309,.2219),(.9621,.3258),(.9943,.4772),(1.028,.6971),(1.062,1.015),(1.098,1.475),(1.135,2.132),(1.174,3.065),(1.215,4.375),(1.258,6.201),(1.304,8.683),(1.354,11.98),(1.409,16.12),(1.469,21.07),(1.535,26.14),(1.605,31.04)],
    [(.7774,.01049),(.8092,.01503),(.8344,.02206),(.8597,.03238),(.8858,.04744),(.9121,.06949),(.9384,.1018),(.9655,.1488),(.9931,.2174),(1.021,.3171),(1.051,.4611),(1.081,.6692),(1.113,.9681),(1.146,1.397),(1.181,2.004),(1.217,2.866),(1.256,4.058),(1.296,5.729),(1.341,7.962),(1.388,10.92),(1.439,14.74),(1.495,19.33),(1.557,24.39),(1.62,30.31)],
    ])}
ES1W_EYE = {'^^Fig.4':(('linear','log',(0,2.5,.001,10)),[
    [(.3673,.001004),(.3872,.001639),(.407,.002676),(.4295,.004355),(.4535,.007075),(.4785,.01148),(.5095,.01844),(.5406,.02963),(.577,.04709),(.6175,.0742),(.6581,.1169),(.7083,.1792),(.76,.2737),(.8122,.417),(.8753,.6092),(.9385,.8901),(1.002,1.298),(1.076,1.795),(1.149,2.482),(1.223,3.432),(1.303,4.542),(1.385,5.908),(1.467,7.685),(1.549,9.997)],
    [(.4275,.001004),(.4559,.001716),(.4843,.002934),(.5175,.004978),(.5516,.008434),(.5909,.01414),(.6344,.02351),(.6796,.0389),(.7351,.06261),(.7906,.1008),(.8534,.1578),(.9218,.2422),(.9902,.3718),(1.068,.5447),(1.148,.7875),(1.228,1.138),(1.315,1.575),(1.405,2.131),(1.495,2.883),(1.586,3.872),(1.683,4.908),(1.78,6.221),(1.877,7.886),(1.974,9.997)],
    [(.5384,.001024),(.58,.001785),(.6216,.00311),(.6716,.005315),(.7227,.009065),(.7803,.01516),(.8422,.02505),(.9059,.0411),(.9793,.06497),(1.053,.1027),(1.132,.1579),(1.217,.236),(1.302,.3527),(1.393,.5058),(1.488,.7079),(1.582,.9908),(1.681,1.34),(1.784,1.747),(1.887,2.276),(1.99,2.966),(2.098,3.607),(2.207,4.374),(2.316,5.304),(2.425,6.432)],
    ])}
CUS_EYE = {'Fig. 8.1':(('linear','log',(0,.5,.001,1000)),[
    [(0.005621,0.4234),(0.007381,0.5745),(0.00952,0.7796),(0.01272,1.092),(0.01697,1.555),(0.02297,2.324),(0.03006,3.418),(0.03937,5.189),(0.05084,8.269),(0.05961,11.22),(0.07042,15.98),(0.08325,23.87),(0.1067,45.39),(0.1255,72.33),(0.1486,120.9),(0.1672,172.2),(0.1863,237.5),(0.2109,338.1),(0.2367,458.8),(0.2574,565.4)],
    [(0.008865,0.2055),(0.01114,0.2788),(0.01448,0.3845),(0.01833,0.5217),(0.02425,0.7796),(0.03043,1.075),(0.03715,1.482),(0.04552,2.145),(0.05438,3.054),(0.06434,4.419),(0.07548,6.498),(0.09137,11.04),(0.1114,20.99),(0.1229,29.42),(0.1369,43.26),(0.1516,64.63),(0.172,108.1),(0.1913,164.1),(0.2249,338.1)],
    [(0.007638,0.04257),(0.009993,0.05965),(0.01337,0.08631),(0.01722,0.1171),(0.02204,0.1668),(0.02854,0.2452),(0.03605,0.3606),(0.04509,0.5475),(0.05426,0.8181),(0.06231,1.11),(0.07143,1.581),(0.08198,2.324),(0.09271,3.418),(0.1076,5.807),(0.1217,9.403),(0.1351,14.74),(0.1469,21.68),(0.1589,31.88),(0.1768,55.04),(0.1929,86.31),(0.2126,142),(0.2394,253.2),(0.2658,397)],
    [(0.007683,0.008269),(0.01022,0.01216),(0.01385,0.01759),(0.01857,0.02629),(0.0244,0.03928),(0.0298,0.0533),(0.03844,0.08493),(0.04627,0.1229),(0.05471,0.1778),(0.06434,0.2657),(0.1077,1.482),(0.1175,2.111),(0.1272,3.054),(0.1371,4.419),(0.1478,6.603),(0.1624,11.22),(0.1726,16.24),(0.183,23.49),(0.1935,33.99),(0.2081,55.04),(0.2296,106.4),(0.2414,149),(0.255,208.8),(0.2701,292.6),(0.3001,497.2)],
    [(0.007683,0.001184),(0.009878,0.001686),(0.01326,0.002439),(0.01748,0.003529),(0.02322,0.005359),(0.03034,0.008269),(0.03563,0.01122),(0.04205,0.01572),(0.04998,0.02275),(0.05792,0.03292),(0.06646,0.0484),(0.0764,0.07469),(0.08798,0.1229),(0.1007,0.2088),(0.1335,0.8181),(0.1408,1.11),(0.1496,1.581),(0.1594,2.362),(0.1692,3.529),(0.1803,5.534),(0.1921,8.818),(0.207,15.98),(0.2172,23.87),(0.227,34.54),(0.2386,53.3),(0.25,79.65),(0.2606,113.4),(0.2787,195.8),(0.2935,292.6),(0.312,437.2),(0.3247,547.5)],
    [(0.03416,0.001075),(0.04027,0.001531),(0.04745,0.002215),(0.05474,0.003205),(0.06214,0.004637),(0.07081,0.006929),(0.0819,0.01177),(0.08924,0.0165),(0.1064,0.03625),(0.1153,0.05504),(0.1247,0.08493),(0.1351,0.1353),(0.1424,0.1896),(0.1748,0.8181),(0.184,1.242),(0.1918,1.769),(0.1999,2.519),(0.2092,3.886),(0.2183,5.807),(0.2275,8.677),(0.2342,11.77),(0.2421,16.5),(0.2506,23.87),(0.2592,34.54),(0.2736,62.59),(0.2872,108.1),(0.3063,212.2),(0.3194,312),(0.3338,451.5),(0.3554,685.6)]]),
    'Fig. 9.1':(('linear','log',(0,.5,.001,1000)),[
    [(0.006494,0.02208),(0.008603,0.03183),(0.0119,0.0447),(0.01528,0.06277),(0.0221,0.1058),(0.02772,0.1448),(0.03611,0.2199),(0.04382,0.3087),(0.05196,0.4224),(0.06939,0.855),(0.07962,1.265),(0.09063,1.731),(0.09792,2.368),(0.1085,3.239),(0.1298,6.387),(0.152,12.59),(0.1618,17.69),(0.1742,25.49),(0.1836,34.88),(0.1996,52.97),(0.2123,74.38),(0.2298,110),(0.2447,154.5),(0.2644,222.8),(0.2844,312.8),(0.2944,356.4)],
    [(0.01074,0.008402),(0.01507,0.01211),(0.01898,0.01746),(0.02547,0.02516),(0.03062,0.03627),(0.04143,0.06115),(0.04872,0.08587),(0.05861,0.1238),(0.06757,0.1784),(0.07706,0.2572),(0.09034,0.4224),(0.1009,0.6249),(0.1105,0.8776),(0.1198,1.265),(0.1302,1.731),(0.1492,3.325),(0.1568,4.548),(0.1685,6.556),(0.1892,13.27),(0.1981,18.15),(0.2113,26.86),(0.2327,52.97),(0.2651,125.4)],
    [(0.009797,0.001249),(0.01503,0.002105),(0.02039,0.003034),(0.02586,0.004374),(0.0349,0.007183),(0.04244,0.01063),(0.051,0.01614),(0.05968,0.02327),(0.06816,0.03354),(0.08033,0.05508),(0.09842,0.1115),(0.1094,0.165),(0.1179,0.2317),(0.1253,0.3169),(0.1339,0.4336),(0.1434,0.6249),(0.1568,1.081),(0.1675,1.559),(0.1763,2.189),(0.1877,3.325),(0.2108,7.668),(0.2238,12.59),(0.2335,18.15),(0.2439,25.49),(0.2523,34.88),(0.2663,52.97),(0.2771,76.35),(0.2898,107.2),(0.3002,146.7),(0.3178,217),(0.335,312.8),(0.3559,439.3),(0.3724,570.4)],
    [(0.03945,0.001125),(0.04724,0.001579),(0.05438,0.002277),(0.06296,0.003281),(0.06995,0.00473),(0.08461,0.008624),(0.09767,0.01492),(0.1074,0.02267),(0.1152,0.03267),(0.1235,0.04588),(0.1308,0.06277),(0.1437,0.1058),(0.1536,0.165),(0.1622,0.2317),(0.1704,0.3253),(0.1865,0.6415),(0.1987,1.081),(0.2126,1.776),(0.2282,3.413),(0.2382,5.32),(0.2506,8.738),(0.2625,13.62),(0.2742,22.37),(0.2851,33.98),(0.3084,74.38),(0.3199,107.2),(0.3303,150.6),(0.345,217),(0.3606,312.8),(0.3778,427.9),(0.4003,633.2)],
    [(0.09163,0.001125),(0.1,0.001621),(0.1084,0.002462),(0.1151,0.003368),(0.1225,0.00473),(0.1356,0.008402),(0.1429,0.0118),(0.1501,0.01701),(0.1593,0.02516),(0.1652,0.03442),(0.1754,0.05228),(0.1919,0.1144),(0.1988,0.1607),(0.2065,0.2317),(0.2144,0.3339),(0.2251,0.5343),(0.2323,0.731),(0.2408,1.081),(0.2481,1.48),(0.2557,2.133),(0.2664,3.325),(0.2759,5.32),(0.2836,7.278),(0.2918,10.77),(0.2994,14.73),(0.3105,23.57),(0.3197,34.88),(0.3321,55.81),(0.3398,76.35),(0.3493,107.2),(0.3577,146.7),(0.3732,222.8),(0.3865,312.8),(0.401,427.9),(0.4237,649.9)]]),
    'Fig. 8.2':(('linear','log',(0,30,1e-4,100)),[
    [(0.83,0.000453),(1.21,0.000479),(1.68,0.000523),(2.4,0.000589),(3.1,0.000645),(4,0.000703),(5.94,0.000791),(8.5,0.000856),(13,0.00097),(17,0.001023),(19,0.001054),(23,0.001166),(26,0.00126),(28,0.001345),(29.6,0.001386)],
    [(0.8,0.00467),(1.21,0.00497),(1.68,0.0055),(2.17,0.00613),(3,0.00697),(3.95,0.00784),(9.4,0.00998),(12,0.0104),(17,0.0115),(21,0.01236),(24,0.01297),(27,0.01376),(29.6,0.01478)],
    [(1.01,0.0391),(1.37,0.0423),(2.02,0.0479),(2.53,0.0518),(3.56,0.0589),(4.21,0.0624),(6.09,0.0695),(7.5,0.0728),(12,0.0791),(17,0.0854),(19,0.087),(28,0.1039),(29.6,0.1064)],
    [(0.83,0.242),(1.24,0.255),(1.83,0.287),(2.3,0.308),(3.05,0.337),(4.54,0.384),(5.5,0.405),(6.5,0.42),(9.4,0.452),(13,0.485),(17,0.518),(18,0.53),(23,0.583),(24,0.597),(29,0.673),(29.6,0.681)],
    [(0.8,1.2),(1.24,1.25),(1.83,1.35),(2.5,1.47),(3.33,1.62),(4.36,1.81),(5.47,1.95),(6.5,2.05),(8.5,2.16),(12,2.35),(16,2.58),(18,2.71),(21,2.94),(24,3.23),(26,3.51),(28,3.89),(29.6,4.15)]]),
    'Fig. 9.2':(('linear','log',(0,30,1,1000)),[
    [(0.87,3.55),(1.28,3.66),(1.73,3.87),(2.44,4.13),(3.2,4.38),(5.4,4.93),(6.75,5.19),(9.53,5.56),(12.3,6.02),(14.5,6.25),(18.1,6.89),(20.5,7.26),(23.5,7.82),(25,8.2),(27.3,8.72),(28.7,9.16),(29.6,9.4)],
    [(0.87,24.3),(1.23,25.2),(1.86,27.7),(2.53,29.5),(3.34,31),(5.36,33.5),(7.6,35.2),(9,37),(11.4,39.1),(13.3,41.3),(16,42.3),(18,44.8),(21,48.4),(23,50.3),(26,54.5),(28,58),(29.6,60.3)],
    [(0.87,132),(1.28,135),(1.86,145),(2.49,153),(3.25,161),(4.78,171),(6.4,182),(9.5,198),(11.2,204),(14.8,223),(16.4,232),(18.8,241),(21.2,253),(23.5,267),(25.1,277),(27.3,298),(28.9,315),(29.6,323)]]),
    'Fig. 8.3':(('linear','linear',(0,30,0,200)),[
    [(0.04845,136.9),(0.2786,118.6),(0.3149,115.9),(0.3489,113.4),(0.3658,110.9),(0.4022,108.4),(0.4433,105.9),(0.4845,103.4),(0.5531,99.49),(0.594,97.4),(0.739,91),(0.964,84.7),(1.205,79.2),(1.53,72.8),(1.93,66.2),(2.52,58.5),(3.19,52.1),(4,45.7),(5.56,35.7),(6.17,32.2),(6.78,29),(7.39,26.4),(8,24.4),(8.62,23),(10.4,20.2),(12.9,18.05),(14.1,17.3),(15.5,16.64),(17.3,15.95),(19.8,15.16),(23,14.48),(25.5,13.9),(27.7,13.56),(29.85,13.33)]]),
    'Fig. 9.3':(('linear','log',(0,30,1,1000)),[
    [(0.0704,172.5),(0.1057,167.8),(0.366,135),(0.451,127.8),(0.564,119.4),(0.69,111.5),(0.844,102.8),(1.04,94.7),(1.25,87.3),(1.44,81.5),(2.03,70.5),(2.75,59.9),(3.29,54.6),(4.15,48.5),(4.74,44.5),(5.87,38.7),(7.22,34.7),(8,32.6),(9.43,30.5),(11.8,27.6),(12.7,26.5),(14.2,25.1),(16,23.5),(18,22.5),(21,21.2),(24,20.3),(28,19),(29.6,18.1)]])}
BAT760D_EYE = {'Figure 1.':(('linear','log',(0,1400,1e-4,100)),[
    [(.8015,.0001003),(1.272,.0002017),(2.435,.0004056),(4.404,.0008154),(8.136,.001638),(15.6,.003279),(25.42,.006546),(41.96,.01288),(63.07,.02502),(89.03,.04767),(124.2,.08666),(164.5,.1521),(214.8,.243),(270.2,.3645),(328.0,.5272),(389.9,.7034),(453.2,.9117),(516.1,1.189),(578.7,1.564),(641.5,2.051),(704.9,2.641),(769.0,3.344),(833.9,4.13),(899.4,5.001)],
    [(1.665,.0001003),(3.164,.0002055),(6.054,.0004208),(11.07,.0008604),(19.82,.001753),(33.64,.00354),(49.42,.007119),(71.54,.01404),(96.96,.02739),(126.1,.05256),(160.5,.09805),(201.6,.1749),(253.7,.2821),(309.6,.4335),(369.9,.6219),(434.4,.8204),(500.0,1.05),(565.5,1.347),(630.9,1.734),(696.8,2.204),(763.2,2.76),(830.0,3.4),(897.4,4.123),(964.7,5.001)],
    [(4.809,.0001003),(9.981,.0002273),(19.02,.0005134),(33.66,.001149),(52.95,.002546),(75.15,.005595),(99.18,.01222),(128.8,.02616),(160.9,.05542),(199.3,.1136),(247.4,.2179),(306.9,.3762),(372.3,.6014),(444.7,.8495),(520.0,1.116),(595.9,1.442),(672.1,1.85),(749.7,2.241),(827.9,2.659),(906.4,3.091),(985.4,3.488),(1065.0,3.895),(1144.0,4.403),(1223.0,5.001)],
    [(9.556,.0001003),(19.45,.0002403),(34.51,.0005714),(55.27,.001341),(79.12,.003123),(104.7,.007231),(133.3,.01657),(163.4,.03776),(199.6,.08382),(244.2,.1774),(304.1,.3327),(371.0,.575),(447.5,.8552),(528.1,1.151),(609.8,1.503),(692.3,1.908),(776.4,2.265),(860.8,2.638),(945.5,3.024),(1031.0,3.386),(1116.0,3.736),(1201.0,4.121),(1286.0,4.542),(1371.0,5.001)],
    [(15.38,.0001003),(29.47,.0002465),(48.61,.0005997),(72.18,.001443),(97.54,.003453),(124.3,.008229),(153.6,.01944),(185.1,.04553),(223.4,.1035),(272.7,.2199),(335.8,.4166),(408.7,.6967),(489.6,1.01),(573.7,1.352),(658.7,1.755),(745.5,2.119),(832.9,2.479),(920.6,2.856),(1009.0,3.219),(1097.0,3.557),(1185.0,3.895),(1273.0,4.253),(1362.0,4.614),(1450.0,5.001)],
    [(90.2,.0001003),(111.3,.0002324),(133.0,.0005375),(155.0,.001242),(177.1,.002871),(199.4,.006628),(223.1,.01525),(247.6,.03497),(276.3,.07909),(311.5,.1739),(360.9,.3514),(420.2,.6495),(492.3,1.018),(569.9,1.437),(650.2,1.884),(732.6,2.281),(815.6,2.698),(899.0,3.109),(982.8,3.488),(1067.0,3.836),(1151.0,4.154),(1235.0,4.435),(1320.0,4.707),(1404.0,5.001)],
    [(132.6,.0001003),(151.3,.0002188),(170.1,.0004772),(189.0,.00104),(208.0,.002267),(227.1,.004939),(247.0,.01074),(267.6,.0233),(289.9,.05032),(316.3,.1071),(350.0,.2209),(394.6,.427),(450.3,.7469),(516.7,1.137),(587.7,1.594),(662.1,2.04),(738.1,2.468),(814.7,2.914),(891.8,3.336),(969.4,3.724),(1047.0,4.078),(1125.0,4.39),(1203.0,4.683),(1281.0,5.001)],
    [(236.4,.0001003),(249.2,.0001945),(262.1,.000377),(274.9,.0007307),(287.9,.001416),(300.8,.002744),(313.9,.005316),(327.3,.01029),(341.2,.0199),(355.6,.03845),(371.9,.07392),(390.7,.1411),(415.8,.2631),(446.7,.4774),(487.5,.8081),(538.4,1.235),(594.4,1.759),(655.5,2.256),(717.9,2.785),(781.6,3.294),(846.1,3.754),(911.0,4.189),(976.2,4.584),(1041.0,5.001)]])}
SL54F_EYE = {(171,443):(('linear','log',(0,1.8,.1,30)),[
    [(.1551,.1006),(.1614,.1341),(.1677,.1787),(.174,.2381),(.1829,.3169),(.1946,.4209),(.2064,.5591),(.2207,.7406),(.2398,.9759),(.259,1.286),(.2829,1.681),(.3113,2.181),(.3397,2.829),(.3771,3.583),(.4154,4.528),(.4573,5.647),(.5048,6.89),(.5523,8.407),(.6054,9.945),(.6599,11.68),(.7146,13.69),(.7736,15.52),(.8327,17.6),(.8917,19.96)]])}
BAV99D_EYE['Figure 4.'] = ('linear','linear',(0,40,0,1)),[[(.27,.769),(.48,.754),(.7,.743),(.91,.735),(1.23,.725),(1.56,.718),(2.09,.709),(2.63,.702),(3.38,.693),(4.77,.678),(6.38,.667),(9.06,.653),(12.3,.642),(13.9,.637),(17.6,.623),(21.9,.612),(26.2,.604),(28.4,.601),(33.7,.593),(38,.587),(39.6,.584)]]

PIECES = 'The curves of the leakage and capacitance figures are drawn in pieces that miss each other by up to 7 % at the joints.'
VI,DI,MDD = 'Vishay','Diodes Incorporated','MDD (Microdiode)'
FIG = lambda *n:tuple(f'Fig. {i}' for i in n)
sheet(VI,{f'S1{a}-E3/61T':(base.VG_SMA,f'{v} V 1 A standard rectifier in SMA',dict(v=v,s=s,leak=l,jl=jl,ja=ja)) for a,v,s,l,jl,ja in (('B',100,40,'1.0',27,75),('J',600,40,'1.0',27,75),('M',1000,30,'5.0',30,85))},'C96405','88711, 16-Feb-16',
    (3,'Fig. 3',[25],1,(LIN(.4,2),LOG(.01,100))),(3,'Fig. 4',[25,75,125],1,(LIN(0,100),LOG(.001,10))),(3,'Fig. 5',(LOG(.01,100),LOG(1,100))),"""vrrm_V|1|//{v}|1|recurrent peak
if_avg_A|1|//1.0|1|average forward rectified current; derated with the lead temperature in Fig. 1
ifsm_A|1|//{s}|1|8.3 ms half sine on rated load
eas_J|1|//5|0.001|non-repetitive avalanche, 25 C, IAS 1 A, L 10 mH
tj_max_C|1|-55//150|1|operating junction and storage temperature
vf_V|2|//1.1|1|IF 1.0 A, 25 C
ir_uA|2|//{leak}|1|rated VR, 25 C
ir_125C_uA|2|//50|1|rated VR, 125 C
trr_ns|2|/1.8/|1000|IF 0.5 A, IR 1.0 A, recovered to 0.25 A
cj_pF|2|/12/|1|VR 4.0 V, 1 MHz
theta_K_W|2|/{jl}/|1|junction to lead, 5.0 x 5.0 mm copper pads
theta_ja_K_W|2|/{ja}/|1|junction to ambient, 5.0 x 5.0 mm copper pads""",'S1A to S1M, surface mount glass passivated rectifier',('Fig. 3 - Typical Instantaneous Forward Characteristics','Fig. 4 - Typical Reverse Leakage Characteristics','Fig. 5 - Typical Junction Capacitance'),percent=True,fit=(.1,1))
for _n,_a,_ct,_tl,_cj,_f,_rev,_pg,_th,_vf,_ir,_cjx in ((5,'5.0',5,75,40,'C17563407','88931, 15-Apr-2020',4,'theta_K_W|2|/10/|1|junction to lead, 8.0 x 8.0 mm copper pads',[(150,125,25,-40),(LIN(.2,1.4),LOG(.01,100))],[(-40,25,125,150),(LIN(0,100),LOG(.001,1000))],(LOG(.1,100),LOG(10,100))),
        (3,'3.0','2.5',103,60,'C2981055','88713, 25-Feb-2020',3,'theta_K_W|2|/13/|1|junction to lead, 8.0 x 8.0 mm copper pads\ntheta_ja_K_W|2|/47/|1|junction to ambient, 8.0 x 8.0 mm copper pads',[(25,-40),(LIN(.6,1.3),LOG(.01,100))],[(-40,25,150),(LIN(10,100),LOG(1e-4,1000))],(LOG(1,100),LOG(10,100)))):
    sheet(VI,{f'S{_n}{a}-E3/57T':({**base.VG_SMC,'loc':base.VG_SMC['loc'].replace('p. 4',f'p. {_pg}')},f'{v} V {_n} A standard rectifier in SMC',dict(v=v)) for a,v in (('G',400),('M',1000))},_f,_rev,(3,'Fig. 3',list(_vf[0]),1,_vf[1]),(3,'Fig. 4',list(_ir[0]),1,_ir[1]),(3,'Fig. 5',_cjx),f"""vrrm_V|1|//{{v}}|1|repetitive peak
if_avg_A|1|//{_a}|1|average forward rectified current, TL {_tl} C
ifsm_A|1|//100|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating junction and storage temperature
vf_V|2|//1.15|1|IF {_ct} A, 25 C
ir_uA|2|//10|1|rated VR, 25 C
ir_125C_uA|2|//250|1|rated VR, 125 C
trr_ns|2|/2.5/|1000|IF 0.5 A, IR 1.0 A, recovered to 0.25 A
cj_pF|2|/{_cj}/|1|VR 4.0 V, 1 MHz
{_th}""",f'S{_n}A to S{_n}M, surface-mount glass passivated rectifier',('Fig. 3 - Typical Instantaneous Forward Characteristics','Fig. 4 - Typical Reverse Characteristics','Fig. 5 - Typical Junction Capacitance'),percent=True,fit=(_n/10,_n))
DO41_V = axial('DO-41 axial (DO-204AL, Vishay)',[5.2,2.7,2.7],'0.71-0.86 mm','p. 4 package outline DO-204AL')
for _m,_v,_d,_t,_vf,_ir in (('UF4004-E3/54',400,'1.0',50,(3,'Fig. 3',[150,125,100,25],1,(LIN(.2,1.6),LOG(.01,100))),(3,'Fig. 5',[25,100,125,150],1,(LIN(0,100),LOG(.001,100)))),
        ('UF4007-E3/54',1000,'1.7',75,(3,'Fig. 4',[150,125,100,25],1,(LIN(.2,1.8),LOG(.01,10))),(3,'Fig. 6',[25,100,125,150],1,(LIN(0,100),LOG(.001,100))))):
    sheet(VI,{_m:(DO41_V,f'{_v} V 1 A ultrafast rectifier in DO-41',dict(v=_v,d=_d,t=_t))},'C241900','88755, 15-Aug-13',_vf,_ir,(3,'Fig. 7',(LOG(.1,100),LOG(1,100))),"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//1.0|1|average forward rectified current, 9.5 mm leads at TA 55 C
ifsm_A|1|//30|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating junction and storage temperature
vf_V|2|//{d}|1|IF 1.0 A, 25 C, pulse 0.3 ms
ir_uA|2|//10|1|rated VR, 25 C
ir_100C_uA|2|//50|1|rated VR, 100 C
trr_ns|2|//{t}|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A
cj_pF|2|/17/|1|VR 4.0 V, 1 MHz
theta_K_W|2|/15/|1|junction to lead, 9.5 mm leads
theta_ja_K_W|2|/60/|1|junction to ambient, 9.5 mm leads""",'UF4001 to UF4007, ultrafast plastic rectifier',(('Fig. 3 - Typical Instantaneous Forward Characteristics','Fig. 5 - Typical Instantaneous Forward Characteristics') if _v==400 else ('Fig. 4 - Typical Reverse Leakage Characteristics','Fig. 6 - Typical Reverse Leakage Characteristics'))+('Fig. 7 - Typical Junction Capacitance',),percent=True,fit=(.1,1),
        notes=['The captions of Fig. 4 and Fig. 5 are exchanged in the sheet: by its axes Fig. 4 is the forward figure of UF4005 to UF4007 and Fig. 5 the leakage figure of UF4001 to UF4004.'])
SOD323_V = two('SOD-323 (Vishay)',[1.95,1.5,1.15],2.4,.8,.6,'p. 4 package dimensions, maxima; foot print recommendation: pads 0.8 x 0.6 mm, gap 1.6 mm',note=CATHODE1)
sheet(VI,{'1N4148WS-G3-08':(SOD323_V,'75 V 150 mA switching diode in SOD-323',{})},'C3313072','85413 Rev. 1.4, 31-Jan-18',(2,'Fig. 1',[100,25],1e-3,(LIN(0,2),LOG(.01,1000))),None,None,"""vrrm_V|1|//100|1|repetitive peak; the sheet rates the reverse voltage at 75 V
if_avg_A|1|//150|0.001|average rectified current, half wave, resistive load, 50 Hz or more
ifsm_A|1|//350|0.001|t < 1 s, TJ 25 C
pd_W|1|//200|0.001|25 C ambient
tj_max_C|1|-55//150|1|operating temperature
vf_V|2|//1|1|IF 10 mA, 25 C
vf_100mA_V|2|//1.2|1|IF 100 mA, 25 C
ir_uA|2|//5|1|VR 75 V, 25 C
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C
ir_100V_uA|2|//100|1|VR 100 V, 25 C
ir_20V_150C_uA|2|//50|1|VR 20 V, TJ 150 C
cj_pF|2|//4|1|VR 0 V
trr_ns|2|//4|1|IF 10 mA, IR 1 mA, VR 6 V, 100 ohm
theta_K_W|1|//650|1|junction to ambient, electrodes kept at ambient temperature; no junction-to-lead value
theta_ja_K_W|1|//650|1|junction to ambient, electrodes kept at ambient temperature""",'1N4148WS-G, small-signal fast switching diode',('Fig. 1 - Forward Characteristics',),fit=(.01,.1),
    ir_why='The sheet draws leakage over junction temperature at 20 V only (Fig. 5), not over reverse voltage.',cj_why='The sheet draws only the relative capacitance over reverse voltage (Fig. 4).')

DO41_D = axial('DO-41 axial (Diotec)',[5.2,2.8,2.8],'0.70-0.84 mm','p. 1 outline drawing: length 5.1 +0.1/-0.5, diameter 2.6 +/-0.2, leads 0.77 +/-0.07 mm')
sheet('Diotec',{f'UF400{n}':(DO41_D,f'{v} V 1 A ultrafast rectifier in DO-41',dict(v=v,d=d,t=t,vf_place=(3,at))) for n,v,d,t,at in ((1,50,'1.0',50,0),(3,200,'1.0',50,0),(5,600,'1.7',75,2))},'C255781','Version 2017-03-23',(2,(458,430),[25],1,(LIN(.2,2.2),LOG(.001,10))),None,None,"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//1|1|average forward rectified current, TA 50 C, leads at ambient temperature 10 mm from the case
ifrm_A|1|//10|1|repetitive peak, f > 15 Hz, TA 50 C
ifsm_A|1|//33|1|60 Hz half sine (8.3 ms)
ifsm_10ms_A|1|//30|1|50 Hz half sine (10 ms)
tj_max_C|1|-50//175|1|junction temperature
vf_V|2|//{d}|1|IF 1 A, 25 C
ir_uA|2|//5|1|rated VR, 25 C
ir_100C_uA|2|//50|1|rated VR, 100 C
trr_ns|2|//{t}|1|IF 0.5 A through IR 1 A to 0.25 A
cj_pF|2|/15/|1|VR 4 V
theta_K_W|2|//15|1|junction to leads
theta_ja_K_W|2|//45|1|junction to ambient, leads at ambient temperature 10 mm from the case""",'UF4001 to UF4007, ultrafast recovery rectifier',('Forward characteristics (typical values)',),fit=(.1,1),
    eye=DIOTEC_EYE,joined=[(458,430)],ir_why='The sheet has no leakage figure, only table limits at 25 C and 100 C.',cj_why='The sheet has no capacitance figure, one table value at 4 V only.',notes=[MERGED('UF4001 to UF4003, UF4004, UF4005 to UF4007')])

# Diodes Incorporated
SW = """vf_V|2|//1.25|1|IF 150 mA, 25 C
vf_50mA_V|2|//1.0|1|IF 50 mA, 25 C
vf_10mA_V|2|//0.855|1|IF 10 mA, 25 C
vf_1mA_V|2|//0.715|1|IF 1.0 mA, 25 C
"""
_PULSE = lambda l:f"""ifsm_A|2|//1.0|1|t = 1.0 s
ifsm_1us_A|2|//2.0|1|t = 1.0 us
tj_max_C|2|-55//150|1|operating and storage temperature
{SW}ir_uA|2|//{l}|1|VR 75 V, 25 C
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C
ir_25V_150C_uA|2|//30|1|VR 25 V, TJ 150 C
ir_150C_uA|2|//50|1|VR 75 V, TJ 150 C
cj_pF|2|//2.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//4.0|1|IF = IR = 10 mA, to 1 mA, 100 ohm
"""
SOT23_D = lambda pins,top='1.10',how='K1':dict(name='SOT-23 (Diodes Incorporated)',body_mm=[2.9,1.3,float(top)],pins=dict(zip('123',pins)),lands_mm=[[1,-.95,1.,.8,.9],[2,.95,1.,.8,.9],[3,0,-1.,.8,.9]],
    loc=f'p. 4 package outline SOT23: 2.90 x 1.30 mm typical, height {how} {top} mm maximum; suggested pad layout: pads X 0.8 x Y 0.9 mm, rows C 2.0 mm apart, X1 1.35 mm from the centre line to the outer edge',
    note=ONE+('' if pins is SINGLE else TWIN)+' Pin numbers assigned here as usual for SOT-23; the sheet draws the circuit in the outline (top view) and prints no numbers.')
SOD323_D = two('SOD-323 (Diodes Incorporated)',[1.7,1.3,1.2],2.11,.59,.45,'package outline SOD323: 1.70 x 1.30 mm typical, height is the sum of A2 1.10 and stand-off A1 0.10 maximum; suggested pad layout: pads 0.590 x 0.450 mm, 2.700 mm over both',note=CATHODE1)
sheet(DI,{'1N4148W-7-F':(base.DI_123,'100 V 300 mA switching diode in SOD-123',{})},'C83528','DS30086 Rev. 31-2, September 2024',(3,'Figure 2',[150,75,25,0,-40],1,(LIN(0,1.5),LOG(.001,1))),(3,'Figure 3',[-40,0,25,75,125,150],1e-3,(LIN(0,100),LOG(.1,1e4))),(3,(452,411),(LIN(0,40),LIN(0,1.6))),
    """vrrm_V|2|//100|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//300|0.001|forward continuous current; no half-wave average rating is given
"""+_PULSE('1.0')+"""pd_W|2|//400|0.001|25 C ambient, FR-4, 3 oz copper, 2 x 2 inch terminal pads
v_br_V|2|100//|1|IR 1.0 uA
theta_K_W|2|//315|1|junction to ambient, FR-4, 3 oz copper, 2 x 2 inch terminal pads; no junction-to-lead value
theta_ja_K_W|2|//315|1|junction to ambient, FR-4, 3 oz copper, 2 x 2 inch terminal pads""",'BAV16W/1N4148W, surface mount fast switching diode',('Figure 2 Typical Forward Characteristics','Figure 3 Typical Reverse Characteristics','Figure 4 Typical Total Capacitance'),amb='TA',notes=[PIECES],fit=(.015,.15),
    tail={0:(.318,[(.3188,1.189),(.3333,1.201),(.3397,1.213)]),-40:(.28,[(.3182,1.209),(.3249,1.221),(.3371,1.234),(.3491,1.245)])})
sheet(DI,{'BAV99-7-F':(SOT23_D(SERIAL),'75 V 300 mA dual series switching diode in SOT-23',{})},'C106919','DS12007 Rev. 28-2, November 2024',(3,(460,177),[150,75,25,0,-40],1,(LIN(0,1.5),LOG(.001,1))),(3,(198,423),[-40,0,25,75,125,150],1e-3,(LIN(0,100),LOG(.1,1e4))),(3,'Figure 4.',(LIN(0,40),LIN(0,1))),
    """vrrm_V|2|//75|1|peak repetitive, working peak and DC blocking; non-repetitive peak 100 V
if_avg_A|2|//300|0.001|forward continuous current; no half-wave average rating is given
"""+_PULSE('2.5')+"""pd_W|2|//350|0.001|25 C ambient, 1 x 1 inch pads, 2 oz copper
v_br_V|2|75//|1|IR 2.5 uA
theta_K_W|2|//357|1|junction to ambient, 1 x 1 inch pads, 2 oz copper; no junction-to-lead value
theta_ja_K_W|2|//357|1|junction to ambient, 1 x 1 inch pads, 2 oz copper""",'BAV99, dual surface mount switching diode',('Figure 2. Forward Characteristics, Per Element','Figure 3. Typical Reverse Characteristics, Per Element','Figure 4. Typical Total Capacitance, Per Element'),amb='TA',eye=BAV99D_EYE,joined=[(460,177)],fit=(.015,.15),drawn=dict(ir_vs_vr_m40C='the lowest line of the figure is uneven'),notes=[PIECES,'The caption of the forward figure does not say typical; the same figure is headed typical in the maker\'s 1N4148W sheet.'])
sheet(DI,{f'BAT54{a}-7-F':(SOT23_D(p,'1.15','A'),f'30 V 200 mA {w} in SOT-23',{}) for a,p,w in _KIND},'C83574','DS11005 Rev. 34-2, November 2023',(3,'Figure 1',[125,75,25,0,-40],1,(LIN(0,1),LOG(1e-4,1))),(3,'Figure 2',[0,25,75,125],1,(LIN(0,30),LOG(.001,100))),(3,'Figure 3',(LIN(0,30),LIN(0,12))),"""vrrm_V|2|//30|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//200|0.001|average rectified output current, FR-4, recommended pads
ifrm_A|2|//300|0.001|repetitive peak
ifsm_A|2|//600|0.001|t < 1.0 s
pd_W|2|//200|0.001|25 C ambient, FR-4, recommended pads
tj_max_C|2|-65//150|1|operating and storage temperature
v_br_V|2|30//|1|IR 100 uA
vf_V|2|//800|0.001|IF 100 mA, 25 C
vf_30mA_V|2|//500|0.001|IF 30 mA, 25 C
vf_10mA_V|2|//400|0.001|IF 10 mA, 25 C
vf_1mA_V|2|//320|0.001|IF 1 mA, 25 C
vf_0A1m_V|2|//240|0.001|IF 0.1 mA, 25 C
ir_uA|2|//2.0|1|VR 25 V, 25 C
cj_pF|2|//10|1|VR 1.0 V, 1.0 MHz
trr_ns|2|//5.0|1|IF = IR = 10 mA, to 1.0 mA, 100 ohm
theta_K_W|2|/180/|1|junction to case, polyimide board; no junction-to-lead value
theta_ja_K_W|2|/500/|1|junction to ambient, FR-4, recommended pads""",'BAT54, BAT54A, BAT54C, BAT54S, surface mount Schottky barrier diode',('Figure 1 Typical Forward Characteristics','Figure 2 Typical Reverse Characteristics','Figure 3 Total Capacitance vs. Reverse Voltage'),amb='TA',eye=BAT54D_EYE,joined=['Figure 1','Figure 2','Figure 3'],notes=[PIECES],fit=(.01,.1))
sheet(DI,{'BAT760-7':(SOD323_D,'30 V 1 A Schottky rectifier in SOD-323',{})},'C124187','DS30498 Rev. 10-2, June 2023',(3,'Figure 1.',[150,125,100,85,75,25,0,-55],1,(LIN(0,1400),LOG(1e-4,100))),(3,'Figure 2.',[0,25,75,85,100,125,150],1,(LIN(0,30),LOG(.1,1e6))),(3,'Figure 3.',(LIN(0,40),LOG(1,1000))),"""vrrm_V|2|//30|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1|1|average rectified output current
ifsm_A|2|//5.5|1|8.3 ms half sine on rated load
pd_W|2|//250|0.001|25 C ambient
tj_max_C|2|-65//150|1|operating and storage temperature
v_br_V|2|30//|1|IR 500 uA
vf_V|2|/495/550|0.001|IF 1 A, 25 C
vf_100mA_V|2|/320/350|0.001|IF 100 mA, 25 C
vf_10mA_V|2|/245/270|0.001|IF 10 mA, 25 C
ir_uA|2|/5.0/50|1|VR 15 V, 25 C
ir_8V_uA|2|/3.5/20|1|VR 8 V, 25 C
ir_5V_uA|2|/3.0/10|1|VR 5 V, 25 C
cj_pF|2|/25/|1|VR 5 V, 1 MHz
theta_K_W|2|/500/|1|junction to ambient, FR-4, recommended pads; no junction-to-lead value
theta_ja_K_W|2|/500/|1|junction to ambient, FR-4, recommended pads""",'BAT760, surface mount Schottky barrier rectifier',('Figure 1. Typical Forward Characteristics','Figure 2. Typical Reverse Characteristics','Figure 3. Typical Junction Capacitance'),amb='TA',vscale=1e-3,eye=BAT760D_EYE,joined=['Figure 1.'],fit=(.1,1))
SOD523_D = dict(name='SOD-523 (Diodes Incorporated)',body_mm=[1.3,.9,.7],pins=KA,loc='p. 1 outline SOD-523, maxima of B, D and G; the sheet draws no pad layout',note=CATHODE1)
sheet(DI,{'SDM03U40-7':(SOD523_D,'40 V 30 mA Schottky diode in SOD-523',{})},'C151333','DS30392 Rev. 1-2',(2,'Fig. 2',[125,75,25],1,(LIN(0,1.4),LOG(1e-6,1))),(2,'Fig. 3',[-25,25,75,125],1e6,(LIN(0,35),LOG(1e-9,1e-4))),(2,'Fig. 4',(LIN(0,25),LOG(.1,100))),"""vrrm_V|1|//40|1|peak reverse voltage; the DC rating is 30 V
if_avg_A|1|//30|0.001|average rectified current
ifsm_A|1|//200|0.001|8.3 ms half sine on rated load
pd_W|1|//150|0.001|25 C ambient, FR-4, recommended pads
tj_max_C|1|-40//125|1|operating and storage temperature
v_br_V|1|40//|1|IR 10 uA
vf_V|1|/290/370|0.001|IF 1 mA, 25 C
ir_uA|1|//0.5|1|VR 30 V, 25 C
cj_pF|1|/2/|1|VR 1 V, 1.0 MHz
theta_K_W|1|//667|1|junction to ambient, FR-4, recommended pads; no junction-to-lead value
theta_ja_K_W|1|//667|1|junction to ambient, FR-4, recommended pads""",'SDM03U40, surface mount Schottky barrier diode',('Fig. 2 Typical Forward Characteristics','Fig. 3 Typical Reverse Characteristics','Fig. 4 Total Capacitance vs. DC Voltage'),amb='TA',fit=(.003,.03),model_why='The sheet names a SPICE model SDM03U40; the maker\'s site is closed to automatic downloads.')
sheet(DI,{f'SD103{a}WS-7-F':(SOD323_D,f'{v} V 350 mA Schottky diode in SOD-323',dict(v=v,vt=t)) for a,v,t in (('A',40,30),('B',30,20),('C',20,10))},'C154860','DS30101 Rev. 22-2, May 2024',(2,'Fig. 1',[125,75,25,0,-40],1,(LIN(0,600),LOG(1e-4,1))),(2,'Fig. 2',[-40,0,25,75,125],1,(LIN(0,40),LOG(.01,1000))),(3,'Fig. 3',(LIN(0,40),LIN(0,30))),"""vrrm_V|2|//{v}|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//350|0.001|forward continuous current; no half-wave average rating is given
ifsm_A|2|//1.5|1|8.3 ms half sine
pd_W|2|//200|0.001|25 C ambient
tj_max_C|2|-65//125|1|operating and storage temperature
v_br_V|2|{v}//|1|IR 100 uA
vf_V|2|//0.60|1|IF 200 mA, 25 C
vf_20mA_V|2|//0.37|1|IF 20 mA, 25 C
ir_uA|2|//5.0|1|VR {vt} V, 25 C
cj_pF|2|/35/|1|VR 0 V, 1.0 MHz
trr_ns|2|/6/|1|IF = IR = 10 mA, to 1 mA, 100 ohm
theta_K_W|2|//625|1|junction to ambient, alumina board, 25 mm2 of 2 oz copper; no junction-to-lead value
theta_ja_K_W|2|//625|1|junction to ambient, alumina board, 25 mm2 of 2 oz copper""",'SD103AWS to SD103CWS, surface mount Schottky barrier diode',('Fig. 1 Typical Forward Characteristics','Fig. 2 Typical Reverse Characteristics','Fig. 3 Total Capacitance vs. Reverse Voltage'),amb='TA',vscale=1e-3,fit=(.035,.35),notes=[PIECES],shared='the figures are drawn for the three types together')

# Makers that print the small rectifier table of the SOD-123FL and SMAF houses
_TYP = 'cj_pF|1|/{cj}/|1|VR 4 V, 1 MHz\n'
SOD323_M = two('SOD-323 (MDD)',[1.8,1.45,1.1],2.6,1.2,1.2,'p. 1 outline drawing, maxima; p. 3 mounting pad layout: pads 1.2 x 1.2 mm, gap 1.4 mm, 3.8 mm over both',note=CATHODE1)
sheet(MDD,{f'1N400{n}WS':(SOD323_M,f'{v} V 1 A standard rectifier in SOD-323',dict(v=v)) for n,v in ((4,400),(7,1000))},'C193404','1N4001WS THRU 1N4007WS, Rev:2024A2',(2,'^^Fig.3',[150,100,25],1,(LIN(.5,1.1),LOG(.1,1))),(2,'^^Fig.2',[25,75,125,150],1,(LIN(0,900),LOG(.01,100))),(2,'^^Fig.4',(LOG(.1,100),LOG(1,100))),"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//1.0|1|average forward rectified current; derated with the lead temperature in Fig. 1
ifsm_A|1|//25|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating junction temperature
vf_V|1|//1.1|1|IF 1.0 A, 25 C
ir_uA|1|//5|1|rated VR, 25 C
ir_125C_uA|1|//50|1|rated VR, 125 C
cj_pF|1|/5/|1|VR 4.0 V, 1.0 MHz
theta_K_W|1|/55.0/|1|junction to ambient, 5 x 5 cm copper pads; no junction-to-lead value
theta_ja_K_W|1|/55.0/|1|junction to ambient, 5 x 5 cm copper pads""",'1N4001WS to 1N4007WS, surface mount general-purpose silicon rectifier',('Fig.3 Typical Forward Characteristic','Fig.2 Typical Instaneous Reverse Characteristics','Fig.4 Typical Junction Capacitance'),fit=(.1,1),notes=['The leakage figure is marked 1N4007W.'])
SMAF_M = two('SMAF (MDD)',[3.7,2.7,1.2],3.8,1.6,1.8,'p. 1 outline drawing, maxima; p. 3 mounting pad layout: pads 1.6 x 1.8 mm, gap 2.2 mm, 5.4 mm over both',note=CATHODE1)
sheet(MDD,{'SL54F':(SMAF_M,'40 V 5 A low-VF Schottky rectifier in SMAF',{})},'C113939','SL54F, Rev:2024A2',(2,(171,443),[25],1,(LIN(0,1.8),LOG(.1,30))),(2,'^^Fig.2',[25,75,100],1,(LIN(0,100),LOG(1,1e4))),(2,'^^Fig.4',(LOG(.1,100),LOG(10,1000))),"""vrrm_V|1|//40|1|repetitive peak
if_avg_A|1|//5.0|1|average forward rectified current; derated with the lead temperature in Fig. 1
ifsm_A|1|//150|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating junction temperature
vf_V|1|//0.45|1|IF 5.0 A, 25 C
ir_uA|1|//1.0|1000|rated VR, 25 C
ir_125C_uA|1|//50|1000|rated VR, 125 C
cj_pF|1|/800/|1|VR 4.0 V, 1.0 MHz
theta_K_W|1|/45.0/|1|junction to ambient, 5.0 x 5.0 cm copper pads; no junction-to-lead value
theta_ja_K_W|1|/45.0/|1|junction to ambient, 5.0 x 5.0 cm copper pads""",'SL54F, low forward voltage Schottky barrier diode',('Fig.3 Typical Forward Characteristic','Fig.2 Typical Reverse Characteristics','Fig.4 Typical Junction Capacitance'),percent=True,eye=SL54F_EYE,joined=[(171,443)],fit=(.5,5))
FL = lambda who:two(f'SOD-123FL ({who})',[2.9,1.9,1.1],3.2,1.2,1.2,'p. 3 package outline, maxima; recommended mounting pad size: pads 1.2 x 1.2 mm, gap 2.0 mm; pin numbers p. 1')
sheet('Jingdao Microelectronics',{f'ES1{a}W':(FL('Jingdao'),f'{v} V 1 A superfast rectifier in SOD-123FL',dict(v=v,d=d,vf_place=(3,at))) for a,v,d,at in (('D',200,1,0),('G',400,'1.25',1),('J',600,'1.68',2))},'C108815','SOD123FL-E-ES1AW~ES1JW-1A600V, 2016.01',(2,'^^Fig.4',[25],1,(LIN(0,2.5),LOG(.001,10))),(2,'^^Fig.3',[25,75,125],1,(LIN(0,100),LOG(.1,300))),(2,'^^Fig.5',(LOG(.1,100),LOG(1,100))),"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//1|1|average forward rectified current, TC 125 C
ifsm_A|1|//30|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating and storage temperature
vf_V|1|//{d}|1|IF 1 A, 25 C
ir_uA|1|//5|1|rated VR, 25 C
ir_125C_uA|1|//100|1|rated VR, 125 C
cj_pF|1|/15/|1|VR 4 V, 1 MHz
trr_ns|1|//35|1|IF 0.5 A, IR 1 A, recovered to 0.25 A
theta_K_W|1|/85/|1|junction to ambient, 5 x 5 cm copper pads; no junction-to-lead value
theta_ja_K_W|1|/85/|1|junction to ambient, 5 x 5 cm copper pads""",'ES1AW to ES1JW, surface mount superfast recovery rectifier',('Fig.4 Typical Forward Characteristics','Fig.3 Typical Reverse Characteristics','Fig.5 Typical Junction Capacitance'),percent=True,eye=ES1W_EYE,joined=['^^Fig.4'],fit=(.1,1),notes=[MERGED('ES1AW to ES1DW, ES1EW and ES1GW, ES1JW')])
sheet('SHIKUES',{f'RB060M-{v}G':(FL('SHIKUES'),f'{v} V 2 A Schottky rectifier in SOD-123FL',dict(v=v,d=d,c=c,vf_place=(2,at),cj_count=2,cj_place=1-at,ir=(2,'^^Fig.2',[None,25,None,75,None,100] if at==0 else [25,None,75,None,100,None],1,(LIN(0,100),LOG(1,1e4))),labels={'^^Fig.3':'Fig.3 Typical Forward Characteristic','^^Fig.2':'Fig.2 Typical Reverse Characteristics','^^Fig.4':'Fig.4 Typical Junction Capacitance'})) for v,d,c,at in ((30,'0.55',220,0),(40,'0.55',220,0),(60,'0.70',80,1))},'C115330','REV.08',(2,'^^Fig.3',[25],1,(LIN(0,1.8),LOG(.1,30))),None,(2,'^^Fig.4',(LOG(.1,100),LOG(10,500))),"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//2.0|1|average forward rectified current; derated with temperature in Fig. 1
ifsm_A|1|//50|1|8.3 ms half sine on rated load
tj_max_C|1|-55//125|1|operating junction temperature
vf_V|1|//{d}|1|IF 2 A, 25 C
ir_uA|1|//0.5|1000|rated VR, 25 C
ir_100C_uA|1|//5|1000|rated VR, 100 C
cj_pF|1|/{c}/|1|VR 4 V, 1 MHz
theta_K_W|1|/80/|1|junction to ambient, 5 x 5 mm copper pads; no junction-to-lead value
theta_ja_K_W|1|/80/|1|junction to ambient, 5 x 5 mm copper pads""",'RB060M-30G to RB060M-60G, surface mount Schottky barrier rectifier',('Fig.3 Typical Forward Characteristic','Fig.4 Typical Junction Capacitance'),fit=(.2,2),percent=True,notes=[MERGED('RB060M-30G and RB060M-40G, RB060M-60G')])
SMB_MCC = two('SMB (DO-214AA, Micro Commercial)',[4.85,3.94,2.62],3.96,1.27,2.11,'p. 1 dimensions H, J, A, maxima; suggested solder pad layout: pads 1.27 x 2.11 mm, gap 2.69 mm',note=CATHODE1)
sheet('Micro Commercial Components',{f'SK3{n}B-L-TP':(SMB_MCC,f'{n}0 V 3 A Schottky rectifier in SMB',dict(v=n*10,d=d,tj=tj,vf=(2,f'^^Fig. {f}',[125,75,25],1,(LIN(0,1),LOG(.01,10))),ir=ir,labels={f'^^Fig. {f}':f'Fig. {f} - Typical Instantaneous Forward Characteristics',ir[1]:f'{ir[1][2:]} - Typical Reverse Leakage Characteristics'})) for n,d,tj,f,ir in (
        (4,'0.5',125,3,(2,'^^Fig. 6',[25,75,125],1,(LIN(20,100),LOG(1,1e4)))),(6,'0.75',150,4,(3,'^^Fig. 7',[25,75,125],1,(LIN(20,100),LOG(1,1e4)))),(10,'0.85',150,5,(3,'^^Fig. 8',[25,75,125],1,(LIN(20,100),LOG(.01,1000)))))},'C139945','Rev.3-1-01012019',None,None,None,"""vrrm_V|1|//{v}|1|recurrent peak
if_avg_A|1|//3.0|1|average forward current; derated with the lead temperature in Fig. 1
ifsm_A|1|//100|1|8.3 ms half sine
tj_max_C|1|-55//{tj}|1|operating junction temperature
vf_V|1|//{d}|1|IF 3.0 A, 25 C, pulse
ir_uA|1|//0.1|1000|rated VR, 25 C
ir_100C_uA|1|//10|1000|rated VR, 100 C
theta_K_W|1|//10|1|junction to lead""",'SK32B-L to SK310B-L, 3 A Schottky rectifier',(),percent=True,fit=(.3,3),cj_why='The sheet gives neither a capacitance value nor a capacitance figure.')
USC = two('SOD-323 (USC, Toshiba)',[1.9,1.45,1.1],2.3,.8,.9,'p. 4 package dimensions, maxima; p. 2 land pattern: pads 0.8 x 0.9 mm, centres 2.3 mm; pin numbers p. 1')
NO_THETA = dict(theta_why='The sheet gives no thermal resistance, only the average current on the board named with it.')
sheet('Toshiba',{'CUS10S30':(USC,'30 V 1 A Schottky diode in SOD-323',{})},'C146335','Rev.2.0, 2014-04-07',(3,'Fig. 8.1',[100,75,50,25,0,-25],1e-3,(LIN(0,.5),LOG(.001,1000))),(3,'Fig. 8.2',[-25,0,25,50,75],1000,(LIN(0,30),LOG(1e-4,100))),(3,'Fig. 8.3',(LIN(0,30),LIN(0,200))),"""vrrm_V|1|//30|1|peak reverse voltage; the DC rating is 20 V
if_avg_A|1|//1.0|1|average rectified current, FR4 board 25.4 x 25.4 mm, 645 mm2 copper pad
ifsm_A|1|//5|1|10 ms pulse
tj_max_C|1|//125|1|junction temperature
vf_V|2|/0.37/0.45|1|IF 1 A, 25 C, pulse
vf_500mA_V|2|/0.31/|1|IF 0.5 A, 25 C, pulse
vf_100mA_V|2|/0.23/|1|IF 0.1 A, 25 C, pulse
ir_uA|2|/0.2/0.5|1000|VR 30 V, 25 C, pulse
cj_pF|2|/135/|1|VR 0 V, 1 MHz""",'CUS10S30, Schottky barrier diode, silicon epitaxial',('Fig. 8.1 IF - VF','Fig. 8.2 IR - VR','Fig. 8.3 Ct - VR'),amb='TA',eye=CUS_EYE,fit=(.05,.45),**NO_THETA)
sheet('Toshiba',{'CUS08F30':(USC,'30 V 800 mA Schottky diode in SOD-323',{})},'C150183','Rev.5.0, 2014-04-14',(3,'Fig. 9.1',[75,50,25,0,-25],1e-3,(LIN(0,.5),LOG(.001,1000))),(3,'Fig. 9.2',[25,50,75],1,(LIN(0,30),LOG(1,1000))),(3,'Fig. 9.3',(LIN(0,30),LOG(1,1000))),"""vrrm_V|1|//30|1|reverse voltage
if_avg_A|1|//800|0.001|average rectified current, ceramic board 25 x 25 mm, 2 x 2 mm pads
ifsm_A|1|//5|1|10 ms pulse
tj_max_C|1|//125|1|junction temperature
vf_V|2|/0.40/0.45|1|IF 800 mA, 25 C
vf_100mA_V|2|/0.28/|1|IF 100 mA, 25 C
vf_10mA_V|2|/0.22/|1|IF 10 mA, 25 C
ir_uA|2|//50|1|VR 30 V, 25 C
cj_pF|2|/170/|1|VR 0 V, 1 MHz""",'CUS08F30, Schottky barrier diode, silicon epitaxial',('Fig. 9.1 IF - VF','Fig. 9.2 IR - VR','Fig. 9.3 Ct - VR'),amb='TA',eye=CUS_EYE,fit=(.04,.35),**NO_THETA)

# Standard-recovery rectifiers of further makers
sheet('Jingdao Microelectronics',{f'1N400{n}W':(FL('Jingdao'),f'{v} V 1 A standard rectifier in SOD-123FL',dict(v=v)) for n,v in ((4,400),(7,1000))},'C437593','SOD123FL-A-1N4001W~1N4007W-1A1KV, 2016.01',(2,'^^Fig.3',[150,100,25],1,(LIN(.5,1.1),LOG(.1,1))),(2,'^^Fig.2',[25,75,125,150],1,(LIN(0,900),LOG(.01,100))),(2,'^^Fig.4',(LOG(.1,100),LOG(1,100))),"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//1|1|average forward rectified current, TC 125 C
ifsm_A|1|//30|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating and storage temperature
vf_V|1|//1.1|1|IF 1 A, 25 C
ir_uA|1|//5|1|rated VR, 25 C
ir_125C_uA|1|//50|1|rated VR, 125 C
cj_pF|1|/8/|1|VR 4 V, 1 MHz
theta_K_W|1|/90/|1|junction to ambient, 5 x 5 cm copper pads; no junction-to-lead value
theta_ja_K_W|1|/90/|1|junction to ambient, 5 x 5 cm copper pads""",'1N4001W to 1N4007W, surface mount general-purpose silicon rectifier',('Fig.3 Typical Forward Characteristic','Fig.2 Typical Instaneous Reverse Characteristics','Fig.4 Typical Junction Capacitance'),fit=(.1,1),notes=['The leakage figure is marked 1N4007W.'])
SMB_MDD = base.pads('SMB (DO-214AA, MDD)',[4.375,3.625,2.45],2.8,2.4,4.6,'p. 1 body, middles of the printed limits, height the maximum (2.00-2.45 mm)')
for _names,_pk,_i,_s,_c,_ja,_f,_rev,_fam,_vf,_more in (({'M4':400,'M7':1000},base.MDD_SMA,'1','30',15,'75','C95872','M1 THRU M7, Rev:2025A5','M1 to M7',([125,100,25],1,(LIN(.6,1.1),LOG(.1,1))),''),
        ({'S3GB':400,'S3MB':1000},SMB_MDD,'3.0','90',35,'48','C47524','S3AB THRU S3MB, Rev:2024A3','S3AB to S3MB',([25],1,(LIN(.4,1.8),LOG(.1,10))),'theta_jc_K_W|1|/16/|1|junction to case, 5 x 5 cm copper pads\n')):
    sheet(MDD,{m:(_pk,f'{v} V {float(_i):g} A standard rectifier in {_pk["name"][:3]}',dict(v=v)) for m,v in _names.items()},_f,_rev,(2,'^^Fig.3',*_vf),(2,'^^Fig.2',[25,75,100,125,150],1,(LIN(0,900),LOG(.01,100))),(2,'^^Fig.4',(LOG(.1,100),LOG(1,100))),f"""vrrm_V|1|//{{v}}|1|repetitive peak
if_avg_A|1|//{_i}|1|average forward rectified current; derated with the case temperature in Fig. 1
ifsm_A|1|//{_s}|1|8.3 ms half sine on rated load
tj_max_C|1|-55//150|1|operating junction and storage temperature
vf_V|1|//1.1|1|IF {_i} A, 25 C
ir_uA|1|//5|1|rated VR, 25 C
ir_125C_uA|1|//{50 if _i=="1" else 100}|1|rated VR, 125 C
cj_pF|1|/{_c}/|1|VR 4.0 V, 1 MHz
{_more}theta_K_W|1|/{_ja}/|1|junction to ambient, copper pads printed as 2.0 x 2.0 inch; no junction-to-lead value
theta_ja_K_W|1|/{_ja}/|1|junction to ambient, copper pads printed as 2.0 x 2.0 inch""",f'{_fam}, surface mount general rectifier',('Fig.3 Typical Forward Characteristic','Fig.2 Typical Instaneous Reverse Characteristics','Fig.4 Typical Junction Capacitance'),fit=(float(_i)/10,float(_i)))
SOD123FL_D = dict(name='SOD-123FL (Diotec)',body_mm=[3.,2.,1.3],pins=KA,loc='p. 2 dimensions: length 2.8 +/-0.2, width 1.8 +/-0.2, height 1.3 +0/-0.4 mm; the sheet draws no pad layout',note=CATHODE1)
sheet('Diotec',{f'SL1{a}':(SOD123FL_D,f'{v} V 1 A standard rectifier in SOD-123FL',dict(v=v)) for a,v in (('G',400),('M',1000))},'C5148432','Version 2023-08-21',(2,(300,350),[125,25],1,(LIN(.4,1.8),LOG(.01,100))),(2,(140,560),[25,100,125],1,(LIN(0,120),LOG(.01,100))),None,"""vrrm_V|1|//{v}|1|repetitive peak
if_avg_A|1|//1|1|average forward rectified current, TA 50 C, 25 mm2 copper pad for each terminal
ifrm_A|1|//5|1|repetitive peak, f > 15 Hz
ifsm_A|1|//30|1|60 Hz half sine (8.3 ms)
ifsm_10ms_A|1|//27|1|50 Hz half sine (10 ms)
tj_max_C|1|-50//150|1|junction temperature
vf_V|2|//1.1|1|IF 1 A, 25 C
ir_uA|2|//1|1|rated VR, 25 C
ir_125C_uA|2|//50|1|rated VR, 125 C
trr_ns|2|/1000/|1|IF 0.5 A through IR 1 A to 0.25 A
cj_pF|2|/4/|1|VR 4 V
theta_K_W|2|/30/|1|junction to terminal
theta_ja_K_W|2|/95/|1|junction to ambient, 25 mm2 copper pad for each terminal""",'SL1A to SL1M, standard recovery rectifier',('Forward characteristics (typical values)','Typ. instantaneous leakage current vs. rev. voltage'),percent=True,eye=SL1_EYE,joined=[(300,350)],fit=(.1,1),cj_why='The sheet has no capacitance figure, one table value at 4 V only.',
    notes=['The forward figure is marked 30a-(1a-1.2v); its typical 25 C curve gives 1.11 V at 1 A, above the 1.1 V maximum of the table.'])
sheet(DI,{'S1MWFM-7':(two('SOD-123F (Type B, Diodes Incorporated)',[2.8,1.9,1.15],2.9,1.,1.5,'p. 4 package outline SOD123F (Type B), maxima; suggested pad layout: pads 1.00 x 1.50 mm, gap 1.90 mm, 3.90 mm over both',note=CATHODE1),'1000 V 1 A standard rectifier in SOD-123F',{})},'C19950440','DS44803 Rev. 2-2, October 2022',(3,'Figure 2',[150,125,85,25,0,-55],1e-3,(LIN(0,1200),LOG(.01,1000))),(3,'Figure 3',[0,25,85,125,150],1e-3,(LIN(0,1000),LOG(1,1e5))),(3,'Figure 4',(LIN(0,40),LIN(0,12))),"""vrrm_V|2|//1000|1|repetitive peak, working peak and DC blocking
if_avg_A|2|//1.0|1|average rectified output current, TT 100 C
ifsm_A|2|//30|1|8.3 ms half sine on rated load
tj_max_C|2|-55//150|1|operating and storage temperature
v_br_V|2|1000//|1|IR 5 uA
vf_V|2|/0.96/1.1|1|IF 1.0 A, 25 C
vf_125C_V|2|/0.85/1.0|1|IF 1.0 A, TJ 125 C
ir_uA|2|/0.25/5.0|1|VR 1000 V, 25 C
ir_125C_uA|2|/12/100|1|VR 1000 V, TJ 125 C
trr_ns|2|/1.5/3.0|1000|IF 0.5 A, IR 1.0 A, recovered to 0.25 A
cj_pF|2|/4/|1|VR 4.0 V, 1.0 MHz
theta_K_W|2|/8/|1|junction to case, 1 x 1 inch FR-4 board, 2 oz copper, pads of 0.2 x 0.25 inch; no junction-to-lead value
theta_ja_K_W|2|/56/|1|junction to ambient, 1 x 1 inch FR-4 board, 2 oz copper, pads of 0.2 x 0.25 inch""",'S1MWFM, surface mount glass passivated rectifier',('Figure 2 Typical Forward Characteristics','Figure 3 Typical Reverse Characteristics','Figure 4 Typical Total Capacitance'),vscale=1e-3,fit=(.1,1))

# onsemi, from its own site (folder `onsemi`)
ON = 'onsemi'
ONS = dict(folder='onsemi',model_why='The sheet names no SPICE model; onsemi\'s library was not searched for it.')
FN = lambda *names:tuple(names)
sheet(ON,{f'MRA400{n}T3G':(base.SMA,f'{v} V 1 A standard rectifier in SMA',dict(v=v)) for n,v in ((4,400),(7,1000))},'mra4003t3','Rev. 12, August 2021',(2,'Figure 1.',[150,100,25,-40],1,(LIN(.4,1.2),LOG(.01,10))),(2,'Figure 2.',[25,100,150],1e6,(LIN(0,400),LOG(1e-9,1e-4))),(3,'Figure 5.',(LIN(0,200),LOG(1,100))),"""vrrm_V|2|//{v}|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1|1|average rectified forward current, rated VR, TL 150 C
ifrm_A|2|//2|1|repetitive peak, rated VR, 20 kHz square wave, TL 150 C
ifsm_A|2|//30|1|half wave, single phase, 60 Hz, on rated load
tj_max_C|2|-55//150|1|junction operating temperature
vf_V|2|//1.1|1|IF 1 A, 25 C, pulse 0.25 ms
vf_2A_V|2|//1.18|1|IF 2 A, 25 C, pulse 0.25 ms
vf_100C_V|2|//1.04|1|IF 1 A, 100 C, pulse 0.25 ms
vf_2A_100C_V|2|//1.12|1|IF 2 A, 100 C, pulse 0.25 ms
ir_uA|2|//10|1|rated VR, 25 C
ir_100C_uA|2|//50|1|rated VR, 100 C
theta_K_W|2|/16.2/|1|junction to lead, minimum pad
theta_ja_K_W|2|/88.3/|1|junction to ambient, 1 inch pad""",'MRA4003T3G to MRA4007T3G, surface mount standard recovery power rectifier',FN('Figure 1. Typical Forward Voltage','Figure 2. Typical Reverse Current','Figure 5. Capacitance'),fit=(.1,1),**ONS)
sheet(ON,{f'1N493{n}G':(base.DO41,f'{v} V 1 A fast rectifier in DO-41',dict(v=v)) for n,v in ((4,100),(6,400),(7,600))},'1n4933','Rev. 14, November 2023',(2,'Figure 1.',[150,125,100,25],1,(LIN(.4,1.4),LOG(.1,10))),(2,'Figure 2.',[25,100,125,150],1e6,(LIN(0,600),LOG(1e-8,1e-3))),(3,'Figure 3.',(LIN(0,200),LOG(1,10))),"""vrrm_V|2|//{v}|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//1.0|1|average rectified forward current, TA 75 C
ifsm_A|2|//30|1|on rated load
tj_max_C|2|-65//150|1|operating junction and storage temperature
vf_V|2|/1.05/1.2|1|IF 1.0 A, 25 C
vf_150C_V|2|/1.0/1.2|1|IF 3.14 A, TJ 150 C
ir_uA|2|/1.0/5.0|1|rated VR, 25 C
ir_100C_uA|2|/50/100|1|rated VR, 100 C
trr_ns|2|/150/200|1|IF 1.0 A to VR 30 V
irrm_A|2|/1.0/2.0|1|IF 1.0 A to VR 30 V
theta_K_W|2|//65|1|junction to ambient, typical printed circuit board mounting; no junction-to-lead value
theta_ja_K_W|2|//65|1|junction to ambient, typical printed circuit board mounting""",'1N4933 to 1N4937, axial-lead fast recovery rectifier, glass passivated',FN('Figure 1. Typical Forward Voltage','Figure 2. Typical Reverse Current','Figure 3. Typical Capacitance'),amb=dict(vf='TC',ir='TC',cj='TJ'),fit=(.2,2),**ONS)
_MUR = """vrrm_V|2|//{v}|1|peak repetitive, working peak and DC blocking
if_avg_A|2|//4.0|1|average rectified forward current, square wave, TA {ta} C, mounting method 3
ifsm_A|2|//{s}|1|half wave, single phase, 60 Hz, on rated load
tj_max_C|2|//175|1|operating junction and storage temperature; the lower limit is printed *65
vf_V|2|//{d}|1|IF 4.0 A, 25 C, pulse
vf_3A_V|2|//{d3}|1|IF 3.0 A, 25 C, pulse
vf_150C_V|2|//{dh}|1|IF 3.0 A, TJ 150 C, pulse
ir_uA|2|//{l}|1|rated VR, 25 C, pulse
ir_150C_uA|2|//{lh}|1|rated VR, TJ 150 C, pulse
trr_ns|2|//{t}|1|IF 0.5 A, IR 1.0 A, recovered to 0.25 A
trr_1A_ns|2|//{t1}|1|IF 1.0 A, 50 A/us
theta_K_W|2|//6.6|1|junction to case body; no junction-to-lead value
theta_ja_K_W|7|/28/|1|junction to ambient, 0.5 inch leads, 1.5 x 1.5 inch copper (mounting method 3)"""
sheet(ON,{f'MUR4{n}G':(base.DO201,f'{v} V 4 A ultrafast rectifier in DO-201AD',dict(v=v)) for n,v in ((10,100),(20,200))},'mur420','Rev. 17, October 2025',(4,'Figure 1.',[175,100,25],1,(LIN(.2,1.2),LOG(.1,100))),(4,'Figure 2.',[25,100,175],1,(LIN(0,200),LOG(.001,100))),(4,'Figure 5.',(LIN(0,50),LOG(20,200))),
    _MUR.replace('{v}','{{v}}').format(ta=80,s=125,d='0.89',d3='0.88',dh='0.71',l=5,lh=150,t=25,t1=35),'MUR405 to MUR460, switch-mode power rectifier, ultrafast',FN('Figure 1. Typical Forward Voltage','Figure 2. Typical Reverse Current','Figure 5. Typical Capacitance'),fit=(.4,4),**ONS)
sheet(ON,{'MUR460G':(base.DO201,'600 V 4 A ultrafast rectifier in DO-201AD',dict(v=600))},'mur420','Rev. 17, October 2025',(5,'Figure 6.',[175,100,25],1,(LIN(.3,2.3),LOG(.02,20))),(5,'Figure 7.',[25,100,175],1,(LIN(0,700),LOG(.00448,437))),(5,'Figure 10.',(LIN(0,50),LOG(4,40))),
    _MUR.replace('{v}','{{v}}').format(ta=40,s=110,d='1.28',d3='1.25',dh='1.05',l=10,lh=250,t=50,t1=75),'MUR405 to MUR460, switch-mode power rectifier, ultrafast',FN('Figure 6. Typical Forward Voltage','Figure 7. Typical Reverse Current','Figure 10. Typical Capacitance'),remarks=dict.fromkeys(('ir_vs_vr','ir_vs_vr_100C','ir_vs_vr_175C'),'The grid lines of the figure lie 6 to 20 % below their places on an axis from 0.004 to 400 uA, the numbers at its two ends; read by all grid lines, which are uneven by 5 %.'),fit=(.4,4),**ONS)
sheet(ON,{'MMSD4148T1G':(base.S425,'100 V 200 mA switching diode in SOD-123',{})},'mmsd4148t1','Rev. 14, November 2025',(3,'Figure 2.',[85,25,-40],1e-3,(LIN(.2,1.2),LOG(.1,100))),(3,'Figure 3.',[25,55,85,125,150],1,(LIN(0,50),LOG(.001,10))),(3,'Figure 4.',(LIN(0,8),LIN(.52,.68))),"""vrrm_V|1|//100|1|continuous reverse voltage
if_avg_A|1|//200|0.001|forward current; no half-wave average rating is given
ifrm_A|1|//0.5|1|repetitive peak, 1 s pulse wave, duty 66 %
ifsm_A|1|//1.0|1|t < 1 s; the footnote calls the surge row typical values
ifsm_1us_A|1|//2.0|1|t = 1 us; the footnote calls the surge row typical values
pd_W|1|//425|0.001|25 C ambient, FR-5, 1 oz copper, 1 inch pad
tj_max_C|1|-55//150|1|operating and storage junction temperature
v_br_V|2|100//|1|IR 100 uA
vf_V|2|//1000|0.001|IF 10 mA, 25 C
ir_uA|2|//5.0|1|VR 75 V, 25 C
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C
cj_pF|2|//4.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//4.0|1|IF = IR = 10 mA
theta_K_W|1|//290|1|junction to ambient, FR-5, 1 oz copper, 1 inch pad; no junction-to-lead value
theta_ja_K_W|1|//290|1|junction to ambient, FR-5, 1 oz copper, 1 inch pad""",'MMSD4148, switching diode',FN('Figure 2. Forward Voltage','Figure 3. Leakage Current','Figure 4. Capacitance'),amb='TA',fit=(.005,.05),**ONS)
# Fig. 4 of MMSD301: the lines for 85 C and -40 C meet at 16 mA, 0.6 V. As drawn they touch and part again (as in Fig. 8 of its sister MMSD701, and the label -40 C stands by the
# line that ends at 1.64 V), but only crossing lines have a slope dV/dlog(I) that rises with current, as in every diode. The curves therefore stop where they meet.
MMSD301 = dict(cut={85:.0158,25:.0395,-40:.0158},doubts=[dict(kind='figure',keys=['vf_vs_if','vf_vs_if_85C','vf_vs_if_m40C'],
    says='The three forward curves meet between 16 and 40 mA and part again to 1.05, 1.41 and 1.64 V at 0.2 A. As the lines are drawn, 85 C goes to 1.05 V and -40 C to 1.64 V; by their slope they cross and it is the other way round.',
    used='85 C and -40 C up to 16 mA, 25 C up to 40 mA; above, the sheet does not settle which line is which.'),dict(kind='figure',keys=['vf_vs_if'],says='The arrow of the label 25 C points at the line on the right, which at 1 mA has 0.46 V.',
    used='25 C is the middle line: it has the 0.38 V at 1 mA and 0.52 V at 10 mA that the table calls typical.')])
for _m,_p,_a,_cv,_own,_vf,_ir,_cj in (('MMSD301T1G',3,(1,3,4),15,dict(v=30,c0='0.9/1.5',vr=25,l='13/200',v1='0.38/0.45',v10='0.52/0.6'),(1,LIN(.2,2),LOG(1e-4,.2)),(LIN(0,30),LOG(.001,10)),(LIN(0,30),LIN(0,2.8))),
        ('MMSD701T1G',4,(5,7,8),20,dict(v=70,c0='0.5/1.0',vr=35,l='9.0/200',v1='0.42/0.5',v10='0.7/1.0'),(1e-3,LIN(0,2),LOG(.1,100)),(LIN(5,70),LOG(.001,10)),(LIN(0,50),LIN(0,2)))):
    sheet(ON,{_m:(base.S425,f'{_own["v"]} V 200 mA Schottky diode in SOD-123',_own)},'mmsd301t1','Rev. 8, January 2025',(_p,f'Figure {_a[2]}.',[85,25,-40],_vf[0],_vf[1:]),(_p,f'Figure {_a[1]}.',[25,75,100],1,_ir),(_p,f'Figure {_a[0]}.',_cj),f"""vrrm_V|1|//{{v}}|1|reverse voltage
if_avg_A|1|//200|0.001|continuous forward current; no half-wave average rating is given
pd_W|1|//225|0.001|25 C ambient
tj_max_C|1|-55//125|1|junction temperature
v_br_V|2|{{v}}//|1|IR 10 uA
vf_V|2|/{{v10}}|1|IF 10 mA, 25 C
vf_1mA_V|2|/{{v1}}|1|IF 1.0 mA, 25 C
ir_uA|2|/{{l}}|0.001|VR {{vr}} V, 25 C
cj_pF|2|/{{c0}}|1|VR {_cv} V, 1.0 MHz
cj_0V_pF|2|/{{c0}}|1|VR 0 V, 1.0 MHz""",'MMSD301, MMSD701, silicon hot-carrier diode, Schottky barrier',FN(f'Figure {_a[2]}. Forward Voltage',f'Figure {_a[1]}. Reverse Leakage',f'Figure {_a[0]}. Total Capacitance'),amb='TA',fit=(.002,.02),
        why=dict(ifsm_A='The sheet gives no surge current.'),theta_why='The sheet gives no thermal resistance, only 225 mW at 25 C ambient.',**({} if _m!='MMSD301T1G' else MMSD301),**ONS)
SOD923 = two('SOD-923 (onsemi CASE 514AB)',[.85,.65,.4],.84,.36,.25,'p. 3 case outline 514AB, maxima; recommended mounting footprint: pads 0.36 x 0.25 mm, 1.20 mm over both')
sheet(ON,{'NSR0240P2T5G':(SOD923,'40 V 200 mA Schottky diode in SOD-923',{})},'nsr0240p2','Rev. 5, July 2024',(2,'Figure 1.',[150,125,85,25,-40],1e-3,(LIN(0,.6),LOG(.001,1000))),(2,'Figure 2.',[-40,25,75,85,125,150],1e6,(LIN(0,45),LOG(1e-10,1e-2))),(2,'Figure 3.',(LIN(0,45),LIN(0,14))),"""vrrm_V|1|//40|1|reverse voltage
if_avg_A|1|//200|0.001|DC forward current; no half-wave average rating is given
ifsm_A|1|//2.0|1|non-repetitive peak
pd_W|2|//240|0.001|25 C ambient, FR-4, 10 mm2 of 1 oz copper
tj_max_C|2|-55//150|1|junction and storage temperature
vf_V|2|/0.54/0.60|1|IF 200 mA, 25 C
vf_100mA_V|2|/0.46/0.50|1|IF 100 mA, 25 C
vf_10mA_V|2|/0.34/0.365|1|IF 10 mA, 25 C
ir_uA|2|/0.8/5.0|1|VR 40 V, 25 C
ir_25V_uA|2|/0.2/0.55|1|VR 25 V, 25 C
cj_pF|2|/7.0/|1|VR 1.0 V, 1 MHz
theta_K_W|2|//520|1|junction to ambient, FR-4, 10 mm2 of 1 oz copper; no junction-to-lead value
theta_ja_K_W|2|//520|1|junction to ambient, FR-4, 10 mm2 of 1 oz copper
theta_ja_inch_K_W|2|//175|1|junction to ambient, FR-4, 1 square inch of 1 oz copper""",'NSR0240P2, Schottky barrier diode',FN('Figure 1. Forward Voltage','Figure 2. Leakage Current','Figure 3. Total Capacitance'),amb=dict(vf='T',ir='T',cj='TA'),fit=(.02,.2),**ONS)
sheet(ON,{'NSR0140P2T5G':(SOD923,'40 V 70 mA Schottky diode in SOD-923',{})},'nsr0140p2','Rev. 6, July 2024',(2,'Figure 1.',[150,125,85,25,-40,-55],1e-3,(LIN(0,.5),LOG(.1,10))),(2,'Figure 2.',[25,85,125,150],1,(LIN(0,35),LOG(.001,1000))),(2,'Figure 3.',(LIN(0,18),LIN(0,3))),"""vrrm_V|1|//40|1|repetitive peak; the continuous rating is 30 V
if_avg_A|1|//70|0.001|continuous forward current; no half-wave average rating is given
ifsm_A|1|//500|0.001|non-repetitive peak
pd_W|1|//100|0.001|25 C ambient, FR-5, minimum pad
tj_max_C|1|-55//125|1|junction and storage temperature
v_br_V|2|30//|1|IR 10 uA
vf_V|2|/0.28/0.35|1|IF 1.0 mA, 25 C
ir_uA|2|/300/500|0.001|VR 30 V, 25 C
cj_pF|2|/2.0/2.5|1|VR 1.0 V, 1.0 MHz
theta_K_W|1|//1000|1|junction to ambient, FR-5, minimum pad; no junction-to-lead value
theta_ja_K_W|1|//1000|1|junction to ambient, FR-5, minimum pad""",'NSR0140P2, Schottky barrier diode',FN('Figure 1. Typical Forward Voltage','Figure 2. Reverse Current versus Reverse Voltage','Figure 3. Typical Capacitance'),amb=dict(vf='T',ir='TA',cj='T'),fit=(.0008,.008),**ONS)
DSN2 = dict(name='DSN2 (0402, onsemi CASE 152AC)',body_mm=[1.,.6,.31],pins=KA,lands_mm=[[1,-.365,0,.47,.6],[2,.3,0,.6,.6]],loc='p. 4 case outline 152AC: 1.00 x 0.60 mm, height the maximum; recommended solder footprint: pin 1 0.47 x 0.60 mm, pin 2 0.60 x 0.60 mm, 1.20 mm over both; pin numbers p. 1',note='Top view, y down, origin at the middle of the 1.20 mm the lands span.')
sheet(ON,{'NSR05F40NXT5G':(DSN2,'40 V 500 mA Schottky diode in 0402 chip-scale DSN2',{})},'nsr05f40','Rev. 8, August 2024',(3,'Figure 1.',[150,125,75,25,-25],1,(LIN(0,.6),LOG(.001,1))),(3,'Figure 2.',[-25,25,75,125,150],1,(LIN(0,40),LOG(.001,1e5))),(3,'Figure 3.',(LIN(0,40),LIN(0,120))),"""vrrm_V|1|//40|1|reverse voltage
if_avg_A|1|//500|0.001|DC forward current; no half-wave average rating is given
ifsm_A|1|//10|1|60 Hz, 1 cycle
ifrm_A|1|//4.0|1|repetitive peak, 1 s pulse wave, duty 66 %
pd_W|2|//521|0.001|25 C ambient, FR-4, 50 mm2 of 1 oz copper
tj_max_C|2|-40//150|1|junction operating temperature
vf_V|2|/0.420/0.460|1|IF 500 mA, 25 C
vf_100mA_V|2|/0.340/0.360|1|IF 100 mA, 25 C
ir_uA|2|//75|1|VR 40 V, 25 C
ir_10V_uA|2|//15|1|VR 10 V, 25 C
cj_pF|2|/70/80|1|VR 1 V, 1 MHz
cj_10V_pF|2|/27/35|1|VR 10 V, 1 MHz
theta_K_W|2|//240|1|junction to ambient, FR-4, 50 mm2 of 1 oz copper; no junction-to-lead value
theta_ja_K_W|2|//240|1|junction to ambient, FR-4, 50 mm2 of 1 oz copper
theta_ja_inch_K_W|2|//94|1|junction to ambient, FR-4, 1 square inch of 1 oz copper""",'NSR05F40NXT5G, Schottky barrier diode',FN('Figure 1. Forward Voltage','Figure 2. Leakage Current','Figure 3. Total Capacitance'),amb=dict(vf='T',ir='T',cj='TA'),fit=(.05,.5),**ONS)
SOD123_F = two('SOD-123 (Fairchild MA02A)',[2.85,1.8,1.28],3.27,.88,1.02,'p. 5 package drawing MA02A, maxima; land pattern recommendation: pads 0.88 mm min x 1.02 mm min, centres 3.27 mm',note=CATHODE1)
sheet(ON,{'MBR0540':(SOD123_F,'40 V 500 mA Schottky rectifier in SOD-123',{})},'mbr0540','Fairchild MBR0540 Rev. 1.1.0, October 2014',(4,'Figure 1.',[125,100,75,25,-40,-65],1e-3,(LIN(0,1.2),LOG(50,5000))),(4,'Figure 2.',[-65,-40,25,75,100,125],1,(LIN(0,50),LOG(1e-5,1e5))),(4,'Figure 3.',(LIN(0,40),LIN(0,200))),"""vrrm_V|2|//40|1|repetitive reverse voltage
if_avg_A|2|//500|0.001|average rectified forward current
ifsm_A|2|//5.5|1|half wave, single phase, 60 Hz, on rated load
tj_max_C|2|-65//125|1|operating junction temperature
vf_V|3|//510|0.001|IF 500 mA, 25 C
vf_100C_V|3|//460|0.001|IF 500 mA, 100 C
vf_1A_V|3|//620|0.001|IF 1.0 A, 25 C
vf_1A_100C_V|3|//610|0.001|IF 1.0 A, 100 C
ir_uA|3|//20|1|VR 40 V, 25 C
ir_20V_uA|3|//10|1|VR 20 V, 25 C
ir_100C_uA|3|//13|1000|VR 40 V, 100 C
ir_20V_100C_uA|3|//5.0|1000|VR 20 V, 100 C
theta_K_W|3|//118|1|junction to lead, FR-4
theta_ja_K_W|3|//206|1|junction to ambient, FR4, 1.0 x 0.5 inch copper for each lead""",'Fairchild MBR0540, Schottky rectifier',FN('Figure 1. Forward Current vs. Forward Voltage','Figure 2. Reverse Current vs. Reverse Voltage','Figure 3. Total Capacitance'),amb='TA',fit=(.05,.5),**ONS)

# onsemi small-signal types, one template: every forward, reverse and capacitance figure is drawn at TA
def sot323(*pins):
    return dict(name='SOT-323 (SC-70, onsemi CASE 419)',body_mm=[2.,1.24,1.],pins=dict(zip('123',pins)),lands_mm=[[1,-.65,.95,.7,.9],[2,.65,.95,.7,.9],[3,0,-.95,.7,.9]],
        loc='case outline 419 "Soldering footprint": pads 0.70 x 0.90 mm, pins 1 and 2 at 0.65 mm each side of the middle, rows 1.90 mm apart. Body D x E nominal, height the maximum (nominal 0.90)',
        note='Top view, y down, origin at the pattern centre. Two diodes: every rating and curve in this record is for one of them.')
ANODE1, SERIES = ('A (anode)','not connected','K (cathode)'), ('A1 (anode of diode 1)','K2 (cathode of diode 2)','K1 A2 (cathode of diode 1, anode of diode 2)')
ONE_DIODE = {**base.sot23(*ANODE1),'note':'Top view, y down, origin at the pattern centre.'}
def signal(mpn,package,what,file,revision,vf,ir,cj,rows,family,names=('Forward Voltage','Leakage Current','Capacitance'),n=2,page=3,**k):
    sheet(ON,{mpn:(package,what,{})},file,revision,(page,f'Figure {n}.',*vf),(page,f'Figure {n+1}.',*ir),(page,f'Figure {n+2}.',cj),rows,family,
        FN(*(f'Figure {n+i}. {t}' for i,t in enumerate(names))),amb='TA',**{'fit':(.005,.05),**ONS,**k})
SW_VF, SW_IR, SW_CJ = ([85,25,-40],1e-3,(LIN(.2,1.2),LOG(.1,100))), ([25,55,85,125,150],1,(LIN(0,50),LOG(.001,10))), (LIN(0,8),LIN(.52,.68))
SW4 = """vf_1mA_V|2|//715|0.001|IF 1.0 mA, 25 C
vf_10mA_V|2|//855|0.001|IF 10 mA, 25 C
vf_50mA_V|2|//1000|0.001|IF 50 mA, 25 C
vf_V|2|//1250|0.001|IF 150 mA, 25 C
"""
def cold(theta,pd,board='FR-5',tj='-55//150',p=1,on=None):
    return f"""pd_W|{p}|//{pd}|0.001|25 C ambient{", "+board if on is None else on}
tj_max_C|{p}|{tj}|1|junction and storage temperature
theta_K_W|{p}|//{theta}|1|junction to ambient, {board}; no junction-to-lead value
theta_ja_K_W|{p}|//{theta}|1|junction to ambient, {board}"""
HALF = 'no half-wave average rating is given'
signal('BAS16HT1G',base.S477,'100 V 200 mA switching diode in SOD-323','bas16ht1','Rev. 14, July 2024',SW_VF,SW_IR,SW_CJ,f"""vrrm_V|1|//100|1|continuous reverse voltage
if_avg_A|1|//200|0.001|peak forward current; {HALF}
ifrm_A|1|//1.0|1|repetitive peak, square wave, 40 kHz, 200 ns
ifsm_A|1|//1.8|1|non-repetitive peak surge, 60 Hz
ifsm_1us_A|1|//36.0|1|square wave, t = 1 us, TJ 25 C before
ifsm_1ms_A|1|//3.0|1|square wave, t = 1 ms, TJ 25 C before
ifsm_1s_A|1|//1.0|1|square wave, t = 1 s, TJ 25 C before
v_br_V|2|100//|1|IBR 100 uA
"""+SW4+"""ir_uA|2|//1.0|1|VR 100 V, 25 C
ir_75V_150C_uA|2|//50|1|VR 75 V, TJ 150 C
ir_25V_150C_uA|2|//30|1|VR 25 V, TJ 150 C
cj_pF|2|//2.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//6.0|1|IF = IR = 10 mA, RL 50 ohm
vfr_V|2|//1.75|1|forward recovery, IF 10 mA, tr 20 ns
qrr_nC|2|//45|0.001|stored charge QS, IF 10 mA to VR 5.0 V, RL 500 ohm
"""+cold(635,200,'FR-4, minimum pad'),'BAS16H, switching diode')
signal('BAS19LT1G',ONE_DIODE,'120 V 200 mA high-voltage switching diode in SOT-23','bas19lt1','Rev. 22, September 2026',([150,125,85,55,25,-40,-55],1e-3,(LIN(.2,1),LOG(.1,100))),([25,55,85,125,150],1,(LIN(20,260),LOG(.001,10))),(LIN(0,8),LIN(.4,1.6)),f"""vrrm_V|1|//120|1|repetitive peak
if_avg_A|1|//200|0.001|continuous forward current; {HALF}
ifrm_A|1|//0.6|1|repetitive peak, pulse train 1 s on, 0.5 s off
ifsm_A|1|//2|1|half cycle, sine wave, 60 Hz
pd_W|2|//225|0.001|25 C ambient, FR-5
tj_max_C|1|-55//150|1|junction and storage temperature
v_br_V|2|120//|1|IBR 100 uA
vf_V|2|//1.0|1|IF 100 mA, 25 C
vf_200mA_V|2|//1.25|1|IF 200 mA, 25 C
ir_uA|2|//0.1|1|VR 100 V, 25 C
ir_150C_uA|2|//100|1|VR 100 V, TJ 150 C
cj_pF|2|//5.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//50|1|IF = IR = 30 mA, IR(REC) 3.0 mA, RL 100 ohm
theta_K_W|2|//556|1|junction to ambient, SOT-23, FR-5; no junction-to-lead value
theta_ja_K_W|2|//556|1|junction to ambient, SOT-23, FR-5""",'BAS19L, BAS20L, BAS21L, high-voltage switching diode',('VF vs. IF','IR vs. VR','Capacitance'),notes=['The curves are drawn once for BAS19L to BAS21L; the reverse curves run to 260 V, beyond the 120 V this type is rated for.'])
SB_F, SB_R = [150,125,85,25,-40,-55], [25,85,125,150]
signal('BAS40-04LT1G',base.sot23(*SERIES),'40 V 120 mA series pair of Schottky diodes in SOT-23','bas40-04lt1','Rev. 15, September 2026',(SB_F,1e-3,(LIN(0,.8),LOG(.1,100))),(SB_R,1,(LIN(0,25),LOG(.001,100))),(LIN(0,40),LIN(0,3.5)),f"""vrrm_V|1|//40|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//120|0.001|continuous forward current; {HALF}
ifsm_A|1|//600|0.001|single pulse up to 10 ms
ifsm_1s_A|1|//200|0.001|single pulse up to 1 s
v_br_V|2|40//|1|IR 10 uA
vf_1mA_V|2|//380|0.001|IF 1.0 mA, 25 C
vf_10mA_V|2|//500|0.001|IF 10 mA, 25 C
vf_V|2|//1.0|1|IF 40 mA, 25 C
ir_uA|2|//1.0|1|VR 25 V, 25 C
cj_pF|2|//5.0|1|VR 1.0 V, 1.0 MHz
"""+cold(508,225,'FR-4, minimum pad',on='; the board is not named')+"""
theta_ja_inch_K_W|1|//311|1|junction to ambient, FR-4, 1.0 x 1.0 inch pad""",'BAS40-04L, dual series Schottky barrier diode',('Typical Forward Voltage','Reverse Current versus Reverse Voltage','Typical Capacitance'),n=1,page=2,fit=(.004,.04))
signal('BAT54XV2T1G',base.S502,'30 V 200 mA Schottky diode in SOD-523','bat54xv2t1','Rev. 13, December 2022',(SB_F,1e-3,(LIN(0,.6),LOG(.1,100))),(SB_R,1,(LIN(0,30),LOG(.01,1000))),(LIN(0,30),LIN(0,14)),f"""vrrm_V|1|//30|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|DC forward current; {HALF}
ifrm_A|1|//300|0.001|repetitive peak, 1 s pulse wave, duty 66 %
ifsm_A|1|//600|0.001|non-repetitive peak, tp < 10 ms
v_br_V|2|30//|1|IR 10 uA
vf_0m1_V|2|/0.22/0.24|1|IF 0.1 mA, 25 C
vf_1mA_V|2|/0.28/0.32|1|IF 1.0 mA, 25 C
vf_10mA_V|2|/0.35/0.40|1|IF 10 mA, 25 C
vf_30mA_V|2|/0.39/0.50|1|IF 30 mA, 25 C
vf_V|2|/0.46/0.80|1|IF 100 mA, 25 C
ir_uA|2|/0.3/2.0|1|VR 25 V, 25 C
cj_pF|2|/7.6/10|1|VR 1.0 V, 1.0 MHz
trr_ns|2|//5.0|1|IF = IR = 10 mA, IR(REC) 1.0 mA
"""+cold(635,200,'FR-4, minimum pad','-55//125'),'BAT54XV2, Schottky barrier diode, silicon hot-carrier',('Forward Voltage','Leakage Current','Total Capacitance'),fit=(.01,.1))
signal('BAV70WT1G',sot323('A1 (anode of diode 1)','A2 (anode of diode 2)','K1 K2 (common cathode)'),'100 V 200 mA common-cathode pair of switching diodes in SOT-323','bav70wt1','Rev. 10, May 2023',SW_VF,SW_IR,(LIN(0,8),LIN(.6,1)),f"""vrrm_V|1|//100|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; {HALF}
ifrm_A|1|//0.7|1|repetitive peak, 1 s pulse wave, duty 66 %
ifsm_A|1|//2.0|1|60 Hz, 1 cycle
v_br_V|2|100//|1|IR 100 uA
"""+SW4+"""ir_uA|2|//1.0|1|VR 100 V, 25 C
ir_50V_uA|2|//100|0.001|VR 50 V, 25 C
cj_pF|2|//1.5|1|VR 0 V, 1.0 MHz
trr_ns|2|//6.0|1|IF = IR = 10 mA, RL 100 ohm, IR(REC) 1.0 mA
vfr_V|2|//1.75|1|forward recovery, IF 10 mA, tr 20 ns
"""+cold(625,200),'BAV70W, dual switching diode, common cathode',n=3,page=4)
signal('BAV99WT1G',sot323(*SERIES),'100 V 215 mA series pair of switching diodes in SOT-323','bav99wt1','Rev. 11, February 2022',([150,25,-55],1e-3,(LIN(0,1.2),LOG(.1,1000))),SW_IR,SW_CJ,"""vrrm_V|1|//100|1|repetitive peak
if_dc_A|1|//215|0.001|forward current
if_avg_A|1|//715|0.001|average rectified, averaged over any 20 ms, FR-5; the DC rating is 215 mA
ifrm_A|1|//450|0.001|repetitive peak
ifsm_A|1|//2.0|1|t = 1.0 us
ifsm_1ms_A|1|//1.0|1|t = 1.0 ms
ifsm_1s_A|1|//0.5|1|t = 1.0 s
v_br_V|2|100//|1|IR 100 uA
"""+SW4+"""ir_uA|2|//1.0|1|VR 100 V, 25 C
ir_25V_150C_uA|2|//30|1|VR 25 V, TJ 150 C
ir_70V_150C_uA|2|//50|1|VR 70 V, TJ 150 C
cj_pF|2|//1.5|1|VR 0 V, 1.0 MHz
trr_ns|2|//6.0|1|IF = IR = 10 mA, iR(REC) 1.0 mA, RL 100 ohm
vfr_V|2|//1.75|1|forward recovery, IF 10 mA, tr 20 ns
"""+cold(625,200,tj='-65//150',p=2),'BAV99W, dual series switching diode')
signal('BAW56LT1G',base.sot23('K1 (cathode of diode 1)','K2 (cathode of diode 2)','A1 A2 (common anode)'),'70 V 200 mA common-anode pair of switching diodes in SOT-23','baw56lt1','Rev. 13, September 2026',SW_VF,SW_IR,(LIN(0,8),LIN(.75,1.75)),f"""vrrm_V|1|//70|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; {HALF}
ifrm_A|1|//500|0.001|repetitive peak, 1 s pulse wave, duty 66 %
ifsm_A|1|//2.0|1|60 Hz, 1 cycle
ifsm_1us_A|1|//4.0|1|square wave, t = 1 us, TJ 25 C
v_br_V|2|70//|1|IR 100 uA
"""+SW4+"""ir_uA|2|//2.5|1|VR 70 V, 25 C
ir_25V_150C_uA|2|//30|1|VR 25 V, TJ 150 C
ir_70V_150C_uA|2|//50|1|VR 70 V, TJ 150 C
cj_pF|2|//2.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//6.0|1|IF = IR = 10 mA, IR(REC) 1.0 mA, RL 100 ohm
"""+cold(556,225),'BAW56L, dual switching diode, common anode')
signal('MMBD914LT1G',ONE_DIODE,'100 V 200 mA high-speed switching diode in SOT-23','mmbd914lt1','Rev. 12, September 2026',SW_VF,SW_IR,SW_CJ,f"""vrrm_V|1|//100|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; {HALF}
ifsm_A|1|//1.0|1|non-repetitive peak, t = 1 s
ifsm_1us_A|1|//2.0|1|non-repetitive peak, t = 1 us
v_br_V|2|100//|1|IR 100 uA
vf_V|2|//1.0|1|IF 10 mA, 25 C
ir_uA|2|//5.0|1|VR 75 V, 25 C
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C
cj_pF|2|//4.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//4.0|1|IF = IR = 10 mA
"""+cold(556,225),'MMBD914L, high-speed switching diode')
signal('MMBD7000LT1G',base.sot23(*SERIES),'100 V 200 mA series pair of switching diodes in SOT-23','mmbd7000lt1','Rev. 10, October 2026',SW_VF,SW_IR,SW_CJ,f"""vrrm_V|1|//100|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|forward current; {HALF}
ifrm_A|1|//0.5|1|repetitive peak, 1 s pulse wave, duty 66 %
ifsm_A|1|//1.6|1|60 Hz, 1 cycle
v_br_V|2|100//|1|IR 100 uA
vf_1mA_V|2|0.55//0.7|1|IF 1.0 mA, 25 C
vf_10mA_V|2|0.67//0.82|1|IF 10 mA, 25 C
vf_V|2|0.75//1.1|1|IF 100 mA, 25 C
ir_uA|2|//3.0|1|VR 100 V, 25 C
ir_50V_uA|2|//1.0|1|VR 50 V, 25 C
ir_50V_125C_uA|2|//100|1|VR 50 V, 125 C
cj_pF|2|//1.5|1|VR 0 V
trr_ns|2|//4.0|1|IF = IR = 10 mA
"""+cold(556,225),'MMBD7000L, dual switching diode')
signal('MMSD914T1G',base.S425,'100 V 200 mA switching diode in SOD-123','mmsd914t1','Rev. 12, January 2025',SW_VF,SW_IR,SW_CJ,f"""vrrm_V|1|//100|1|continuous reverse voltage
if_avg_A|1|//200|0.001|peak forward current; {HALF}
ifsm_A|1|//1.0|1|pulse width 1 s
ifsm_1us_A|1|//2.0|1|pulse width 1 us
v_br_V|2|100//|1|IBR 100 uA
vf_V|2|//1000|0.001|IF 10 mA, 25 C
ir_uA|2|//5.0|1|VR 75 V, 25 C
ir_20V_uA|2|//25|0.001|VR 20 V, 25 C
cj_pF|2|//4.0|1|VR 0 V, 1.0 MHz
trr_ns|2|//4.0|1|IF = IR = 10 mA
"""+cold(290,425,'FR-5, 1 oz copper, 1 inch pad'),'MMSD914, switching diode')
signal('RB520S30T1G',base.S502,'30 V 200 mA Schottky diode in SOD-523','rb520s30t1','Rev. 12, October 2024',(SB_F,1e-3,(LIN(0,.6),LOG(.1,200))),(SB_R,1,(LIN(0,30),LOG(.001,1000))),(LIN(0,30),LIN(0,14)),f"""vrrm_V|1|//30|1|reverse voltage; the sheet gives no separate repetitive rating
if_avg_A|1|//200|0.001|DC forward current; {HALF}
ifrm_A|1|//300|0.001|repetitive peak, 1 s pulse wave, duty 66 %
ifsm_A|1|//600|0.001|non-repetitive peak, tp < 10 ms
vf_V|1|//0.60|1|IF 200 mA, 25 C
ir_uA|1|//1.0|1|VR 10 V, 25 C
"""+cold(635,200,'FR-5, minimum pad'),'RB520S30, Schottky barrier diode',('Forward Voltage','Leakage Current','Total Capacitance'),page=2,fit=(.02,.2))
for _m,_p,_f,_r,_n,_pg in (('RB751S40T1G',base.S502,'rb751s40t1','Rev. 9, July 2024',1,2),('RB751V40T1G',base.S477,'rb751v40t1','Rev. 7, October 2026',2,3)):
    signal(_m,_p,f'40 V 30 mA Schottky diode in {_p["name"].split()[0]}',_f,_r,(SB_F,1e-3,(LIN(0,.5),LOG(.1,10))),(SB_R,1,(LIN(0,35),LOG(.001,1000))),(LIN(0,18),LIN(0,3)),f"""vrrm_V|1|//40|1|peak reverse voltage; the continuous rating is 30 V
if_avg_A|1|//30|0.001|DC forward current; {HALF}
ifsm_A|1|//500|0.001|peak forward surge; the sheet gives no pulse condition
v_br_V|2|30//|1|IR 10 uA
vf_V|2|/0.28/0.37|1|IF 1.0 mA, 25 C
ir_uA|2|/300/500|0.001|VR 30 V, 25 C
cj_pF|2|/2.0/2.5|1|VR 1.0 V, 1.0 MHz
"""+cold(635,200,'FR-5, minimum pad'),f'{_m[:-3]}, Schottky barrier diode',('Typical Forward Voltage','Reverse Current versus Reverse Voltage','Typical Capacitance'),n=_n,page=_pg,fit=(.001,.01))

# onsemi axial Schottky rectifiers
sheet(ON,{'MBR1100G':(base.DO41,'100 V 1 A Schottky rectifier in DO-41',{})},'mbr1100','Rev. 8, November 2024',(2,'Figure 1.',[150,100,25],1,(LIN(0,1.4),LOG(.02,20))),(2,'Figure 2.',[25,100,125,150],1,(LIN(0,100),LOG(.01,1000))),(3,'Figure 5. Typical',(LIN(0,100),LOG(15,150))),"""vrrm_V|1|//100|1|peak repetitive, working peak and DC blocking
if_avg_A|1|//1.0|1|average rectified forward current, TA 120 C, 50 K/W to ambient
ifrm_A|1|//2.0|1|repetitive peak, TA 110 C, 50 K/W to ambient
ifsm_A|1|//50|1|half wave, single phase, 60 Hz, on rated load
tj_max_C|1|-65//175|1|operating and storage junction temperature
vf_V|2|//0.79|1|IF 1 A, TL 25 C, pulse 300 us
vf_100C_V|2|//0.69|1|IF 1 A, TL 100 C, pulse 300 us
ir_uA|2|//0.5|1000|rated VR, TL 25 C, pulse 300 us
ir_100C_uA|2|//5.0|1000|rated VR, TL 100 C, pulse 300 us
theta_K_W|3|/50/|1|junction to ambient, 1.5 x 1.5 inch copper, 3/8 inch leads (mounting method 3); no junction-to-lead value
theta_jc_K_W|3|/36/46|1|junction to case
theta_ja_K_W|3|/50/|1|junction to ambient, 1.5 x 1.5 inch copper, 3/8 inch leads (mounting method 3)""",'MBR1100, axial-lead Schottky barrier rectifier',FN('Figure 1. Typical Forward Voltage','Figure 2. Typical Reverse Current','Figure 5. Typical Capacitance'),fit=(.1,1),**ONS)
sheet(ON,{f'MBR1{n}0G':(base.DO41,f'{n}0 V 1 A Schottky rectifier in DO-41',dict(v=n*10)) for n in (5,6)},'mbr150','Rev. 9, June 2025',(2,'Figure 1.',[150,100,25],1,(LIN(.2,1.6),LOG(.01,10))),(2,'Figure 2.',[25,75,100,125,150],1000,(LIN(0,70),LOG(.001,10))),(3,'Figure 6.',(LIN(0,100),LOG(20,200))),"""vrrm_V|1|//{v}|1|peak repetitive, working peak and DC blocking
if_avg_A|1|//1.0|1|average rectified forward current, TL 90 C; TA 55 C at 80 K/W to ambient
ifsm_A|1|//25|1|half wave, single phase, 60 Hz, one cycle, on rated load, TL 70 C
tj_max_C|1|-65//150|1|operating and storage junction temperature, reverse voltage applied
vf_V|2|//0.750|1|IF 1.0 A, TL 25 C, pulse 300 us
vf_100mA_V|2|//0.550|1|IF 0.1 A, TL 25 C, pulse 300 us
vf_3A_V|2|//1.000|1|IF 3.0 A, TL 25 C, pulse 300 us
ir_uA|2|//0.5|1000|rated VR, TL 25 C, pulse 300 us
ir_100C_uA|2|//5.0|1000|rated VR, TL 100 C, pulse 300 us
theta_K_W|1|//80|1|junction to ambient, printed circuit board; Figure 5 draws junction to lead over the lead length
theta_ja_K_W|1|//80|1|junction to ambient, printed circuit board""",'MBR150, MBR160, axial-lead Schottky barrier rectifier',FN('Figure 1. Typical Forward Voltage','Figure 2. Typical Reverse Current','Figure 6. Typical Capacitance'),fit=(.1,1),notes=['The sheet draws the reverse curves for the highest voltage of the group, 60 V.'],**ONS)

# Nexperia: the sheets follow one template, read by diode_tables.nexperia
for _d in (base.nexperia('BAS40-05,215','C85391',base.nx3('SOT-23',*base.CATHODES),'common-cathode pair of Schottky diodes in SOT-23',part='BAS40-05',folder='lcsc'),
        base.nexperia('BAV70,215','C2501',base.nx3('SOT-23',*base.CATHODES),'common-cathode pair of switching diodes in SOT-23','switching diode',part='BAV70',folder='lcsc',rows='''if_avg_A|3|//215|0.001|forward current, one diode loaded; no average rating is given
if_both_A|3|//125|0.001|forward current, both diodes loaded'''),
        base.nexperia('PMEG4005CT,215','C552889',base.nx3('SOT-23',*base.CATHODES),'common-cathode pair of Schottky rectifiers in SOT-23',part='PMEG4005CT',folder='lcsc')):
    base.SHEETS.update(_d)

base.PARTS.clear()
for _name,_f in base.SHEETS.items():
    base.PARTS[_name] = (_f,_f.get('columns',{}))

if __name__=='__main__':
    base.__doc__ = __doc__
    sys.exit(base.main())
