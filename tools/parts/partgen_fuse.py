# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of fuses that open once (class fuse) and of resettable fuses (class resettable_fuse).

    partgen_fuse.py CACHE MPN... | all [--show]          rowgen.py describes the entries

A resettable fuse is one line of its sheet's table, copied as it is printed; `order` names its columns. The generator looks the line up again in the sheet.
"""
import argparse
import re
import sys
from pathlib import Path

import rowgen

FUSE,PTC = {},{}
LINES = {}                                                                     # file: [(page, line)]
TOP = 'Top view, y down, origin at the pattern centre.'
NOLAND = 'The sheet gives no land pattern.'
LEADED = 'Leaded part: the sheet gives lead pitch and diameter, no holes.'
# when a sheet measures the highest resistance of a resettable fuse
SOLDERED,TRIPPED,EITHER,UNSAID = '1 h after reflow soldering','1 h after a trip','1 h after a trip or after soldering','the sheet does not say when it is measured'
PICTURE = 'The figure is a picture without lines to read.'


def lands(length,width,gap):
    x = round((gap+length)/2,4)
    return [[1,-x,0,length,width],[2,x,0,length,width]]


def case(name,body,page,pads=None,numbers=None,note='',size='largest body',why=NOLAND):
    """Pads: length along the part, width across it, gap between them, mm. numbers: the printed ones if these three were worked out from others."""
    if not pads:
        return dict(name=name,body_mm=body,loc=f'p. {page} dimensions, {size}',nolands=why)
    return dict(name=name,body_mm=body,lands_mm=lands(*map(float,pads.split())),numbers=pads if numbers is None else numbers,note=TOP+note,
                loc=f'p. {page} recommended pads, length, width and gap {pads} mm; {size}')


# --- resettable fuses. Columns: V rated voltage, F largest fault current, H hold, T trip, R least resistance new, Q most new, R1 (written 1) afterwards, under the condition r1, A and S test current
# and longest time, P power tripped, - a column left out
KEYS = {'V':('rated_V','//{}','1','DC'),'F':('fault_max_A','//{}','1','at the rated voltage'),'H':('ihold_A','/{}/','1','{t} C, still air'),'T':('itrip_A','/{}/','1','{t} C, still air'),
        'R':('resistance_mohm','{}//','1000','new part, {t} C'),'1':('r1_mohm','//{}','1000','{r1}, {t} C'),'A':('trip_at_A','/{}/','1','{t} C'),
        'S':('trip_s','//{}','1','at trip_at_A, {t} C'),'P':('pd_W','/{}/','1','tripped, {t} C, still air')}
STEPS = (-40,-20,0,23,40,50,60,70,85)


def ptc(file,maker,family,revision,order,page,t,parts,derating=None,limits=None,steps=STEPS,r1=EITHER,**k):
    """A part: (printed line, printed derating line or None, package, options); derating: page of the hold current table; limits: page of -40 and 85 C."""
    env = f'\ntemperature_min_C|{limits}|-40//|1|operating\ntemperature_max_C|{limits}|//85|1|operating' if limits else ''
    PTC[file] = dict(maker=maker,family=family,revision=revision,summary='resettable fuse, polymer PTC, {what}',rows=env,parts={},**k)
    for mpn,(line,hot,pkg,*more) in parts.items():
        more = dict(more[0]) if more else {}
        sheet = more.pop('page',page)
        LINES.setdefault(file,[]).append((sheet,line))
        name,*cells = line.split()
        v = {c:x for c,x in zip(order,cells[-len(order):]) if c!='-'}
        rows = []
        for c,x in v.items():
            if c!='Q':
                (key,where,factor,cond),flag = KEYS[c],''
                if c=='R' and 'Q' in v:
                    where,x,flag = '{}//{}',(x,v['Q']),'|~'
                rows.append('|'.join([key,str(sheet),where.format(*(x if isinstance(x,tuple) else (x,))),factor,cond.format(t=t,r1=r1)])+flag)
        q = dict(pins='1 2',rows='\n'.join(rows),pkg=pkg,what=f"{float(v['H']):g} A hold, {float(v['V']):g} V",printed=name,**more)
        if hot:
            LINES[file].append((derating,hot))
            numbers = [float(x) for x in hot.split()[1:] if x!='/']
            if ' / ' in hot:
                numbers = numbers[::2]
            q['curves'] = {'ihold_vs_temperature':dict(x='T_C',y='ihold_A',points=[[a,b] for a,b in zip(steps,numbers)],cond='still air',method='table',loc=f'p. {derating} thermal derating table')}
            assert len(numbers)==len(steps)
        PTC[file]['parts'][mpn] = q


def bel(file,family,revision,size,pads,percent,parts,limits=1):
    """Bel states the derating in percent of the hold current: percent is (printed line, its values)."""
    hold = lambda line:float(line.split()[1])
    ptc(file,'Bel Fuse',family,revision,'HTVFPASR1',1,23,{m:(line,None,case(size,body,3,pads),dict(curves={'ihold_vs_temperature':dict(x='T_C',y='ihold_A',
        points=[[t,round(hold(line)*p/100,5)] for t,p in zip((-40,-20,0,23,30,40,50,60,70,85),percent[1])],cond='still air',method='computed',
        loc='p. 3 temperature derating table, percent of the hold current')})) for m,(line,body) in parts.items()},limits=limits,gaps=dict(time_vs_current=PICTURE))
    LINES[file].append((3,percent[0]))


def frame(page,x,y,across,up):
    """Axis ends in A and s where the labels stand off the decades of the grid; x, y: a point inside the frame, in points of the page."""
    return dict(ends={(page,x,y):(('log',*across),('log',*up))})


def trip(page,index,at,cond='typical, 23 C',**k):
    return dict(figures=[(page,index,at,'time_vs_current','I_A','time_s',1,1,cond,'Typical Time to Trip at 23 C',dict(tol=.03,crossing=True,**k))])


NOREAD = dict(gaps=dict(time_vs_current='Its curve in the figure runs into that of the next part; they were not told apart.'))
B = 'Bourns'
ptc('bourns/mfmsmf',B,'Bourns MF-MSMF, 1812 resettable fuse','REV. BE, 09/26','VFHTR1ASP',1,23,{
 'MF-MSMF010-2':('MF-MSMF010 60 40 0.10 0.30 0.70 15 0.5 1.5 0.8','MF-MSMF010 0.16 0.14 0.12 0.10 0.08 0.07 0.06 0.05 0.03',case('1812',[4.73,3.41,1.1],7,'1.5 3.2 2.7'),NOREAD),
 'MF-MSMF020-2':('MF-MSMF020 30 80 0.20 0.40 0.40 6.0 6.0 0.06 0.8','MF-MSMF020 0.30 0.27 0.23 0.20 0.17 0.15 0.13 0.12 0.09',case('1812',[4.73,3.41,1.1],7,'1.5 3.2 2.7'),trip(7,0,(.9249,1))),
 'MF-MSMF050-2':('MF-MSMF050 15 100 0.50 1.00 0.15 1.0 8.0 0.15 0.8','MF-MSMF050 0.77 0.68 0.59 0.50 0.44 0.40 0.37 0.33 0.29',case('1812',[4.73,3.41,.85],7,'1.5 3.2 2.7'),trip(7,0,(2.409,1))),
 'MF-MSMF110/16-2':('MF-MSMF110/16 16 100 1.10 2.20 0.04 0.21 8.0 0.3 0.8','MF-MSMF110/16 1.59 1.43 1.26 1.10 0.95 0.87 0.80 0.71 0.60',case('1812',[4.73,3.41,.85],7,'1.5 3.2 2.7'),trip(7,1,(3.539,1)))},9,3,r1=UNSAID)
ptc('bourns/mfnsmf',B,'Bourns MF-NSMF, 1206 resettable fuse','REV. AF, 09/26','VFHTR1ASP',1,23,{
 'MF-NSMF012-2':('MF-NSMF012 30 10 0.12 0.29 1.35 8.5 1.0 0.2 0.6','MF-NSMF012 0.19 0.17 0.15 0.12 0.11 0.10 0.09 0.08 0.07',case('1206',[3.4,1.8,1.1],8,'1.0 1.6 2.0'),trip(4,0,(.3484,1))),
 'MF-NSMF050-2':('MF-NSMF050 13.2 100 0.50 1.00 0.15 0.70 8.0 0.10 0.6','MF-NSMF050 0.76 0.68 0.59 0.50 0.44 0.40 0.35 0.32 0.26',case('1206',[3.4,1.8,.85],8,'1.0 1.6 2.0'),trip(4,0,(1.272,1))),
 'MF-NSMF110-2':('MF-NSMF110 6 100 1.10 2.20 0.06 0.20 8.0 0.10 0.6','MF-NSMF110 1.64 1.46 1.30 1.10 0.92 0.83 0.80 0.65 0.52',case('1206',[3.4,1.8,.7],8,'1.0 1.6 2.0'),dict(trip(4,0,(2.591,1)),page=2)),
 'MF-NSMF200-2':('MF-NSMF200 6 100 2.00 4.00 0.02 0.085 8.0 1.0 0.7','MF-NSMF200 2.88 2.61 2.28 2.00 1.80 1.66 1.51 1.39 1.19',case('1206',[3.5,1.8,1.6],8,'1.0 1.6 2.0'),dict(trip(4,0,(4.904,1)),page=2))},3,2,r1=SOLDERED)
F4 = dict(gaps=dict(time_vs_current='The axes of the figure could not be read.'))
ptc('bourns/mffsmf',B,'Bourns MF-FSMF, 0603 resettable fuse','REV. K, 09/26','VFHTR1ASP',1,23,{
 'MF-FSMF010X-2':('MF-FSMF010X 15 40 0.10 0.30 0.90 6.00 0.50 1.0 0.5','MF-FSMF010X 0.13 0.12 0.11 0.10 0.08 0.07 0.06 0.05 0.03',case('0603',[1.85,1.05,.65],2,'0.70 1.00 1.00'),F4),
 'MF-FSMF050X-2':('MF-FSMF050X 6 40 0.50 1.00 0.10 0.80 8.00 0.1 0.5','MF-FSMF050X 0.67 0.59 0.54 0.50 0.41 0.37 0.34 0.29 0.20',case('0603',[1.85,1.05,1.],2,'0.70 1.00 1.00'),F4)},2,1,r1=UNSAID)
PS = frame(3,352,309,(.1,100),(1e-4,10))
ptc('bourns/mfpsmf',B,'Bourns MF-PSMF, 0805 resettable fuse','REV. Q 09/26','VFHTR1ASP',1,23,{
 'MF-PSMF020X-2':('MF-PSMF020X 9 40 0.20 0.50 0.65 3.5 8.0 0.02 0.5','MF-PSMF020X 0.28 0.25 0.23 0.20 0.17 0.14 0.12 0.10 0.07',case('0805',[2.3,1.5,.85],2,'1.00 1.50 1.20'),trip(3,0,(.6595,1.016),**PS)),
 'MF-PSMF050X-2':('MF-PSMF050X 6 40 0.50 1.00 0.15 0.9 8.0 0.1 0.5','MF-PSMF050X 0.68 0.62 0.55 0.50 0.40 0.37 0.33 0.29 0.23',case('0805',[2.3,1.5,.85],2,'1.00 1.50 1.20'),trip(3,0,(1.866,.1015),**PS)),
 'MF-PSMF110X-2':('MF-PSMF110X 6 40 1.10 2.20 0.06 0.21 8.0 0.3 0.6','MF-PSMF110X 1.45 1.35 1.20 1.10 0.92 0.84 0.75 0.65 0.52',case('0805',[2.3,1.5,1.25],2,'1.00 1.50 1.20'),trip(3,0,(2.85,1.016),**PS))},2,1,r1=UNSAID)
radial = lambda pitch,body,page:case(f'Radial, {pitch} mm pitch',body,page,why=LEADED)
LOW,HIGH = frame(5,182,341,(.1,100),(.001,1000)),frame(5,184,617,(1,100),(.001,1000))
ptc('bourns/mfr',B,'Bourns MF-R, radial leaded resettable fuse','REV. AR, 09/26','VFHTRQ1ASP',1,23,{
 'MF-R010':('MF-R010 60 40 0.10 0.20 2.50 4.50 7.50 0.5 4.0 0.38','MF-R010 0.16 / 0.32 0.14 / 0.28 0.12 / 0.24 0.10 / 0.20 0.08 / 0.16 0.07 / 0.14 0.06 / 0.12 0.05 / 0.10 0.04 / 0.08',radial(5.1,[7.4,3.1,12.7],3),trip(5,0,(.2032,72.29),**LOW)),
 'MF-R050':('MF-R050 60 40 0.50 1.00 0.41 0.77 1.17 2.5 4.0 0.75','MF-R050 0.78 / 1.56 0.68 / 1.36 0.60 / 1.20 0.50 / 1.00 0.41 / 0.82 0.36 / 0.72 0.32 / 0.64 0.27 / 0.54 0.20 / 0.40',radial(5.1,[7.9,3.1,13.7],3),trip(5,0,(1.212,17.98),**LOW)),
 'MF-R110':('MF-R110 30 40 1.10 2.20 0.10 0.18 0.27 5.5 6.6 0.70','MF-R110 1.60 / 3.20 1.43 / 2.86 1.27 / 2.54 1.10 / 2.20 0.91 / 1.82 0.85 / 1.70 0.75 / 1.50 0.67 / 1.34 0.57 / 1.14',radial(5.1,[8.9,3.1,14.],3),trip(5,1,(8.376,.9152),**HIGH)),
 'MF-R250':('MF-R250 30 40 2.50 5.00 0.025 0.048 0.07 12.5 10.3 1.20','MF-R250 3.63 / 7.26 3.25 / 6.50 2.88 / 5.76 2.50 / 5.00 2.08 / 4.16 1.93 / 3.86 1.70 / 3.40 1.53 / 3.06 1.30 / 2.60',radial(5.1,[12.,3.,18.3],3),trip(5,1,(22.18,.9152),**HIGH))},4,2,r1=TRIPPED)
bel('bel/0zcg','Bel Fuse 0ZCG, 1812 resettable fuse','Rev. 0ZCG Apr2026','1812','1.78 3.50 3.45',('0030 thru 0300 143% 129% 116% 100% 94% 86% 77% 69% 61% 48%',(143,129,116,100,94,86,77,69,61,48)),{
 '0ZCG0050FF2C':('0ZCG0050FF2C 0.50 1.00 16 100 0.8 8.0 0.150 0.150 1.000',[4.73,3.41,.65]),
 '0ZCG0110FF2C':('0ZCG0110FF2C 1.10 2.20 8 100 0.8 8.0 0.300 0.040 0.210',[4.73,3.41,.55])})
bel('bel/0zch','Bel Fuse 0ZCH, 1210 resettable fuse','Rev. 0ZCH Sep2025','1210','1.00 2.80 2.00',('0020 thru 0200 144% 130% 116% 100% 94% 86% 78% 69% 61% 48%',(144,130,116,100,94,86,78,69,61,48)),{
 '0ZCH0050FF2G':('0ZCH0050FF2G 0.50 1.00 16 100 0.60 8.00 0.10 0.250 0.900',[3.43,2.8,.75]),
 '0ZCH0110AF2E':('0ZCH0110AF2E 1.10 2.20 16 100 0.80 8.00 0.30 0.060 0.210',[3.43,2.8,1.])})
bel('bel/0zcj','Bel Fuse 0ZCJ, 1206 resettable fuse','Rev. 0ZCJ Sep2025','1206','1.00 1.90 2.00',('0012 thru 0200 145% 131% 116% 100% 94% 86% 77% 69% 60% 48%',(145,131,116,100,94,86,77,69,60,48)),{
 '0ZCJ0020FF2E':('0ZCJ0020FF2E 0.20 0.40 30 10 0.4 8.00 0.10 0.600 2.500',[3.5,1.8,.75]),
 '0ZCJ0050FF2G':('0ZCJ0050FF2G 0.50 1.00 8 100 0.4 8.00 0.10 0.150 0.700',[3.5,1.8,.55]),
 '0ZCJ0110AF2C':('0ZCJ0110AF2C 1.10 2.20 16 100 0.8 8.00 0.30 0.040 0.180',[3.5,1.8,1.4])})
bel('bel/0zck','Bel Fuse 0ZCK, 0805 resettable fuse','Rev. 0ZCK Sep2025','0805','1.00 1.50 1.20',('0020 thru 0110 134% 123% 113% 100% 92% 81% 78% 75% 64% 49%',(134,123,113,100,92,81,78,75,64,49)),{
 '0ZCK0050FF2E':('0ZCK0050FF2E 0.50 1.00 6 100 0.5 8.00 0.10 0.150 0.850',[2.3,1.5,1.25]),
 '0ZCK0110FF2E':('0ZCK0110FF2E 1.10 2.20 6 100 0.6 8.00 0.20 0.050 0.200',[2.3,1.5,1.8])})
bel('bel/0zcm','Bel Fuse 0ZCM, 0603 resettable fuse','Rev. 0ZCM Apr2020','0603','0.60 0.80 0.80',('0ZCM 163% 143% 123% 100% 95% 88% 80% 72% 66% 56%',(163,143,123,100,95,88,80,72,66,56)),{
 '0ZCM0001FF2G':('0ZCM0001FF2G 0.01 0.03 60 40 0.5 0.20 1.00 15.00 100.00',[1.8,1.,.85]),
 '0ZCM0002FF2G':('0ZCM0002FF2G 0.02 0.06 60 40 0.5 0.20 1.00 12.00 70.00',[1.8,1.,.85])})
bel('bel/0zrr','Bel Fuse 0ZRR, radial leaded resettable fuse','Rev. 0ZRR Apr2023','x','1 1 1',('0017 thru 0375 150% 134% 117% 100% 94% 87% 75% 63% 53% 38%',(150,134,117,100,94,87,75,63,53,38)),{
 '0ZRR0050FF1E':('0ZRR0050FF1E 0.50 1.00 60 40 0.77 2.50 4.0 0.50 1.17',[7.9,3.1,13.7])})
PTC['bel/0zrr']['parts']['0ZRR0050FF1E']['pkg'] = radial(5.1,[7.9,3.1,13.7],3)
LF = 'Littelfuse'
OVER = dict(time_vs_current='The curves of the figure are not told apart by a readable label.')
ptc('lcsc/C151160',LF,'Littelfuse 1206L, PolyFuse resettable fuse','Revised: 03/22/17','-HTVFPASR1',1,20,{
 '1206L012WR':('1206L012 A 0.125 0.29 30 100 0.6 1.00 0.20 1.500 6.000','1206L012 0.18 0.16 0.14 0.125 0.10 0.09 0.08 0.07 0.05',case('1206',[3.4,1.8,1.45],4,'1.00 1.80 1.80')),
 '1206L050YR':('1206L050 F 0.50 1.00 6 100 0.6 8.00 0.10 0.150 0.700','1206L050 0.71 0.64 0.57 0.50 0.42 0.39 0.35 0.31 0.25',case('1206',[3.4,1.8,.75],4,'1.00 1.80 1.80')),
 '1206L110THYR':('1206L110TH H 1.10 2.20 8 100 0.8 8.00 0.10 0.040 0.210','1206L110TH 1.64 1.46 1.30 1.10 0.92 0.83 0.80 0.65 0.52',case('1206',[3.4,1.8,.6],4,'1.00 1.80 1.80'))},2,3,(-40,-20,0,20,40,50,60,70,85),gaps=OVER)
ptc('lcsc/C151170',LF,'Littelfuse 1812L, PolyFuse resettable fuse','Revised: 07/21/17','-HTVFPASR1',1,20,{
 '1812L075/33DR':('1812L075/33 LF075-33 0.75 1.50 33 20 0.8 8.00 0.20 0.110 0.400','1812L075/33 1.10 1.00 0.88 0.75 0.66 0.60 0.56 0.47 0.36',case('1812',[4.73,3.41,1.55],5,'1.78 3.15 3.45')),
 '1812L110PR':('1812L110 1 LF110 1.10 2.20 8 100 0.8 8.00 0.30 0.040 0.210','1812L110 1.59 1.43 1.26 1.10 0.95 0.87 0.80 0.71 0.60',case('1812',[4.73,3.41,.71],5,'1.78 3.15 3.45'))},2,3,(-40,-20,0,20,40,50,60,70,85),gaps=OVER)


def polyswitch(file,mpn,name,size,revision,body,volt,amp,rows,hold,what):
    """One part a sheet: hold and trip current at 0, 20 and 60 C."""
    PTC[file] = dict(maker=LF,family=f'Littelfuse {name}, PolySwitch resettable fuse',revision=revision,summary='resettable fuse, polymer PTC, {what}',rows='',
        parts={mpn:dict(pins='1 2',printed=mpn[:-2],what=what,rows=f'rated_V|1|//{volt}|1|DC\nfault_max_A|1|//{amp}|1|at the rated voltage\n'+rows,pkg=case(size,body,1),
        curves={'ihold_vs_temperature':dict(x='T_C',y='ihold_A',points=[[0,hold[0]],[20,hold[1]],[60,hold[2]]],cond='on the test board of the sheet',method='table',loc='p. 1 performance ratings')},
        gaps=dict(time_vs_current='The sheet has no such figure.',temperature_min_C='The sheet gives no operating range.',temperature_max_C='The sheet gives no operating range.'))})


BOARD = '20 C, test board of 0.030 in, 1.5 oz copper'
polyswitch('lcsc/C2649901','miniSMDC050F-2','miniSMDC050F','1812','JULY 26,2016',[4.73,3.41,.62],24,100,f"""ihold_A|1|/0.50/|1|{BOARD}
itrip_A|1|/1.00/|1|{BOARD}
trip_at_A|1|/8/|1|20 C
trip_s|1|//0.15|1|at trip_at_A, {BOARD}
resistance_mohm|1|0.15//|1000|new part, 20 C
r1_mohm|1|//1.00|1000|{SOLDERED}, 20 C
pd_W|1|//0.8|1|tripped, 20 C, 24 V, maximum""",(.55,.5,.35),'0.5 A hold, 24 V')
polyswitch('lcsc/C2153917','microSMD005F-2','microSMD005F','1210','JULY 26, 2016',[3.43,2.8,.85],30,10,f"""ihold_A|1|/0.05/|1|{BOARD}
itrip_A|1|/0.15/|1|{BOARD}
trip_at_A|1|/0.25/|1|20 C
trip_s|1|//1.5|1|at trip_at_A, {BOARD}
resistance_mohm|1|3.6//|1000|new part, 20 C
r1_mohm|1|//50.0|1000|{SOLDERED}, 20 C
pd_W|1|//1.0|1|tripped, 20 C, 30 V, maximum""",(.06,.05,.03),'0.05 A hold, 30 V')
R = 'RUILON'
R25 = (-40,-20,0,25,40,50,60,70,85)
ptc('lcsc/C21000',R,'RUILON SMD1812, 1812 resettable fuse','A6/2025-04-01','-HTVASFPR1',4,25,{
 'SMD1812P050TF':('SMD1812P050TF R050 0.5 1.0 15 8 0.15 30 0.8 0.15 1.0','SMD1812P050TF 0.59 0.57 0.55 0.50 0.45 0.43 0.35 0.30 0.23',case('1812',[4.73,3.41,1.],8,'1.78 3.45 3.2','')),
 'SMD1812P110TF/33':('SMD1812P110TF/33 R110 1.1 2.2 33 8 0.3 35 0.8 0.05 0.25','SMD1812P110TF/33 1.60 1.45 1.28 1.10 0.92 0.83 0.71 0.66 0.52',case('1812',[4.73,3.41,1.3],8,'1.78 3.45 3.2',''))},6,3,R25,r1=SOLDERED,gaps=OVER)
ptc('lcsc/C20984',R,'RUILON SMD1206, 1206 resettable fuse','A6/2026-03-09','-HTVASFPR1',2,25,{
 'SMD1206P020TF':('SMD1206P020TF R2 0.20 0.46 24 8.00 0.08 10 0.6 0.35 2.7','SMD1206P020TF 0.30 0.26 0.23 0.20 0.17 0.15 0.14 0.12 0.11',case('1206',[3.6,1.9,1.],6,'1.0 1.9 2.0','')),
 'SMD1206P050TF':('SMD1206P050TF R5 0.50 1.00 6 8.00 0.10 35 0.6 0.15 0.7','SMD1206P050TF 0.71 0.64 0.57 0.50 0.42 0.39 0.35 0.31 0.25',case('1206',[3.6,1.9,.8],6,'1.0 1.9 2.0',''))},4,1,R25,r1=SOLDERED,gaps=OVER)
ptc('lcsc/C20975',R,'RUILON SMD0805, 0805 resettable fuse','A5/2024-2-21','-HTVASFPR1',2,25,{
 'SMD0805P050TF':('SMD0805P050TF 5 0.50 1.00 6 8 0.10 30 0.5 0.10 0.85','SMD0805P050TF 0.68 0.62 0.55 0.50 0.40 0.37 0.33 0.29 0.23',case('0805',[2.2,1.5,1.1],5,'1.0 1.5 1.2')),
 'SMD0805P110TF':('SMD0805P110TF 0 1.10 2.20 6 8 0.30 35 0.6 0.035 0.21','SMD0805P110TF 1.45 1.35 1.20 1.10 0.92 0.84 0.75 0.65 0.52',case('0805',[2.2,1.5,1.3],5,'1.0 1.5 1.2'))},3,1,R25,r1=SOLDERED,gaps=OVER)
NOTAB = 'The sheet gives it as a figure in percent only, not as a table.'
ptc('lcsc/C21035',R,'RUILON RL250, radial leaded resettable fuse for 250 V','A3/2025-12-05','HTVFPASR1',2,25,{
 'RL250-120':('RL250-120 0.12 0.24 250 1 2.0 3 1.0 5 18',None,radial(5.1,[7.1,4.5,12.6],4)),
 'RL250-180':('RL250-180 0.18 0.50 250 3 3 3 1.0 0.8 6',None,radial(5.1,[10.2,4.5,14.5],4),dict(notes=['Its trip current is 2.8 times the hold current; the other ratings of the series print twice.']))},r1=SOLDERED,
 gaps=dict(time_vs_current='The sheet has no such figure.',ihold_vs_temperature=NOTAB,temperature_min_C='The sheet states no operating range.',temperature_max_C='The sheet states no operating range.'))
ptc('lcsc/C7542972','LUTE','LUTE 1812L, 1812 resettable fuse','Revision 2020','-HTVFPASR1',3,25,{
 '1812L075/33GR':('1812L075/33GR 075 0.75 1.50 33 40 1.2 8.00 0.20 0.090 0.450','1812L075 1.10 0.99 0.87 0.75 0.63 0.57 0.49 0.45 0.35',case('1812',[4.73,3.41,1.1],5,'1.78 3.15 3.45')),
 '1812L110/33GR':('1812L110/33GR 110 1.10 2.20 33 40 1.2 8.00 0.30 0.045 0.250','1812L110 1.60 1.45 1.28 1.10 0.92 0.83 0.71 0.66 0.52',case('1812',[4.73,3.41,1.3],5,'1.78 3.15 3.45'))},8,8,R25,gaps=OVER)

# --- fuses that open once


def table(text):
    return '\n'.join(l for l in text.split('\n') if '|//|' not in l)          # a line without a value: `seen` has it


def fuse(file,maker,family,revision,summary,text,parts,**k):
    """text and a part's rows: name|page|min/typ/max|factor|condition. A part: (rated current, voltage, rows, package, options)."""
    FUSE[file] = dict(maker=maker,family=family,revision=revision,summary=f'{summary}, {{what}}',rows=text,parts={},**k)
    for mpn,(amp,volt,rows,pkg,*more) in parts.items():
        FUSE[file]['parts'][mpn] = dict(dict(pins='1 2',rows=table(rows),pkg=pkg,what=f'{amp:g} A, {volt} V',printed=mpn),**(more[0] if more else {}))


def melt(page,index,at,title,cond='average, 25 C',**k):
    return dict(figures=[(page,index,at,'time_vs_current','I_A','time_s',1,1,cond,title,dict(tol=.03,crossing=True,**k))])


NODROP = dict(drop_mV='The sheet gives no voltage drop at the rated current.')
COLD = 'cold, at a tenth of the rated current or less, 25 C'
AT = 'percent of the rated current, opens within open_s'
OPEN = lambda page,pct,s,cond='longest, 25 C':f'open_at_pct|{page}|/{pct}/|1|{AT}\nopen_s|{page}|//{s}|1|at open_at_pct, {cond}'
TEMPS = lambda page,lo,hi:dict(temperature_min_C=(dict(min=lo),'operating',f'p. {page} product characteristics'),temperature_max_C=(dict(max=hi),'operating',f'p. {page} product characteristics'))
RANGE = lambda page,lo,hi:f'\ntemperature_min_C|{page}|{lo}//|1|operating\ntemperature_max_C|{page}|//{hi}|1|operating'
sf = lambda amp,ohm,v,i2t:f'rated_current_A|1|/{amp}/|1|25 C\nresistance_mohm|1|/{ohm}/|1000|{COLD}, within 25 %\nrated_V|1|//{v}|1|DC\nbreaking_A|1|//50|1|DC, {v} V\ni2t_A2s|1|/{i2t}/|1|melting, at 10 times the rated current'
P = case('1206',[3.2,1.65,.7],2,'1.25 1.65 2.2','2.2 1.65 4.7')
SF = 'Average Pre-Arcing Time vs. Current Curves'
fuse('bourns/sf-1206f',B,'Bourns SF-1206F, SinglFuse thin film chip fuse','REV. J 04/21','fuse, fast acting, thin film chip',OPEN(1,200,60)+RANGE(1,-20,105),{
 'SF-1206F050-2':(.5,63,sf('0.50','0.517',63,'0.011'),P,melt(2,0,(2.064,.004208),SF)),'SF-1206F100-2':(1,63,sf('1.00','0.132',63,'0.034'),P,melt(2,0,(3.885,.006948),SF)),
 'SF-1206F200-2':(2,63,sf('2.00','0.0405',63,'0.181'),P,melt(2,0,(8.143,.004483),SF)),'SF-1206F400-2':(4,32,sf('4.00','0.016',32,'0.954'),P,melt(2,0,(17.07,.004639),SF))},gaps=NODROP)
hh = lambda amp,ohm,cut,i2t:sf(amp,ohm,24,i2t).replace('//50|1|DC',f'//{cut}|1|DC')
P = case('1206',[3.4,1.8,1.17],3,'1.45 1.80 1.50','1.50 1.80 4.40')
fuse('bourns/sf-1206hh-m',B,'Bourns SF-1206HH-M, SinglFuse multilayer chip fuse for high current','REV. 10/26','fuse, high inrush, multilayer chip',OPEN(1,350,5)+RANGE(2,-55,125),{
 'SF-1206HH10M-2':(10,24,hh('10.0','0.0045',150,'12.1'),P),'SF-1206HH20M-2':(20,24,hh('20.0','0.0020',200,'64.6'),P),'SF-1206HH30M-2':(30,24,hh('30.0','0.0012',300,'273'),P)},
 gaps=dict(NODROP,time_vs_current='The axes of the figure could not be read.'))
BEL = dict(time_vs_current=PICTURE)
bl = lambda amp,ohm,volt,i2t,v,cut,ac,over='':f'rated_current_A|2|/{amp[:-1]}/|1|25 C\nresistance_mohm|2|/{ohm}/|1000|cold, nominal\ndrop_mV|2|{volt}|1000|at the rated current\ni2t_A2s|2|/{i2t}/|1|melting, nominal, {over}\nrated_V|1|//{v}|1|DC{ac[0]}\nbreaking_A|1|//{cut}|1|DC, {v} V{ac[1]}'
AC,ten = ('; AC 125 V','; AC 100 A at 125 V'),'at 10 times the rated current'
P = case('1206',[3.4,1.78,.78],4,'1.14 1.78 1.52','',' Pads for reflow; the sheet has others for wave soldering.')
fuse('bel/c1q','Bel Fuse','Bel Fuse C1Q, 1206 very fast acting chip fuse','Rev. C1Q May2025','fuse, very fast acting, ceramic chip',OPEN(1,200,5)+RANGE(3,-55,125),{
 '0685-1000-01':(1,63,bl('1A','0.124','/0.156/','0.00096',63,50,AC,ten),P,{'printed':'C1Q 1'}),'0685-2000-01':(2,63,bl('2A','0.054','/0.140/','0.005',63,50,AC,ten),P,{'printed':'C1Q 2'}),
 '0685-5000-01':(5,63,bl('5A','0.022','/0.154/','0.075',63,50,AC,ten),P,{'printed':'C1Q 5'})},gaps=BEL,notes=['Named C1Q and its ampere rating in the table of the sheet; the part number is formed by its ordering information (p. 4).'])
P = case('0603',[1.75,.97,.56],4,'0.76 1.09 0.76','',' Pads for reflow; the sheet has others for wave soldering.')
AC = ('; AC 32 V','; AC 35 A at 32 V')
fuse('bel/c2q','Bel Fuse','Bel Fuse C2Q, 0603 very fast acting chip fuse','Rev. C2Q Feb2025','fuse, very fast acting, ceramic chip',OPEN(1,200,5)+RANGE(3,-55,125),{
 '0686-1000-01':(1,63,bl('1A','0.122','/0.154/','0.0010',63,50,AC,ten),P,{'printed':'C2Q 1'}),'0686-2000-01':(2,63,bl('2A','0.053','/0.133/','0.0063',63,50,AC,ten),P,{'printed':'C2Q 2'})},
 gaps=BEL,notes=['Named C2Q and its ampere rating in the table of the sheet; the part number is formed by its ordering information (p. 4).'])
P = case('1206',[3.4,1.78,.83],4,'1.14 1.78 1.52','',' Pads for reflow; the sheet has others for wave soldering.')
AC = (' and AC',' and AC')
fuse('bel/c1t','Bel Fuse','Bel Fuse C1T, 1206 slow blow chip fuse','Rev. C1T Feb2025','fuse, slow blow, ceramic chip',OPEN(1,200,120)+RANGE(3,-55,125),{
 '0685T1000-01':(1,63,bl('1A','0.460','//0.597','0.12',63,50,AC,ten),P,{'printed':'0685T1000'}),'0685T2000-01':(2,63,bl('2A','0.110','//0.325','0.63',63,50,AC,ten),P,{'printed':'0685T2000'}),
 '0685T4000-01':(4,63,bl('4A','0.030','//0.195','2.56',63,50,AC,ten),P,{'printed':'0685T4000'})},gaps=BEL)
lf = lambda page,amp,ohm,v,i2t,cut,ac,over:f'rated_current_A|{page}|/{amp}/|1|25 C\nresistance_mohm|{page}|/{ohm}/|1000|{COLD}\nrated_V|{page}|//{v}|1|DC{ac}\nbreaking_A|{page}|//{cut}|1|DC, {v} V{ac}\ni2t_A2s|{page}|/{i2t}/|1|melting, nominal{over}'
P = case('1206',[3.302,1.651,.66],3,'1.14 2.03 1.52',None,' Pads for reflow; the sheet has others for wave soldering.')
TC = 'Average Time Current Curves'
fuse('lcsc/C3105',LF,'Littelfuse 466, 1206 very fast acting thin film fuse','July 7, 2009','fuse, very fast acting, thin film chip',OPEN(1,200,5),{
 '0466001.NRHF':(1,63,lf(1,'1.00','0.076',63,'0.0423',50,' and AC',''),P,dict(melt(2,1,(1.679,1),TC),printed='001.',seen=dict(TEMPS(3,-55,90),drop_mV=(dict(typ=89.94),'at the rated current','p. 1 electrical specifications by item')))),
 '0466002.NRHF':(2,63,lf(1,'2.00','0.031',63,'0.2326',50,' and AC','')+'\ndrop_mV|1|/78.73/|1|at the rated current',P,dict(melt(2,1,(3.564,1),TC),printed='002.')),
 '0466005.NRHF':(5,32,lf(1,'5.00','0.011',32,'1.600',50,' and AC','')+'\ndrop_mV|1|/73.75/|1|at the rated current',P,dict(melt(2,1,(11.08,1),TC),printed='005.',notes=['The average curve opens after 12 s at twice the rated current, the table of the sheet says 5 s at most.']))},seen=TEMPS(3,-55,90))
P = case('2410',[6.1,2.69,2.69],3,'1.96 3.15 2.95',size='nominal body, no tolerance given')
ITEM = 'p. 1 electrical specifications by item'
slo = lambda mohm,i2t:dict(TEMPS(3,-55,125),resistance_mohm=(dict(typ=mohm),'cold, nominal',ITEM),i2t_A2s=(dict(typ=i2t),'melting, nominal',ITEM),rated_V=(dict(max=125),'DC and AC',ITEM),
                           breaking_A=(dict(max=50),'DC, 125 V and AC',ITEM))
fuse('lcsc/C142852',LF,'Littelfuse 452/454, NANO2 Slo-Blo fuse','November 4, 2008','fuse, slow blow, ceramic body with caps',OPEN(1,200,60),{
 '0452002.MRL':(2,125,'rated_current_A|1|/2.00/|1|25 C',P,dict(melt(2,1,(6.136,1),TC),printed='452/454',seen=slo(62.5,8.2))),
 '0452005.MRL':(5,125,'',P,dict(melt(2,1,(13.15,1),TC),printed='452/454',seen=dict(slo(13.6,53.72),rated_current_A=(dict(typ=5.),'25 C',ITEM))))},gaps=NODROP)
P = case('2410',[6.1,2.69,2.69],4,'1.96 3.15 2.95',size='nominal body, no tolerance given')
fuse('lcsc/C48467',LF,'Littelfuse 451/453, NANO2 very fast acting fuse','July 13, 2010','fuse, very fast acting, ceramic body with caps',OPEN(1,200,5)+RANGE(4,-55,125),{
 '0451001.MRL':(1,125,lf(2,'1.00','0.1530',125,'0.459','',' and AC',', taken at 8 ms'),P,dict(melt(3,1,(1.523,1),TC),printed='001.')),
 '0451002.MRL':(2,125,lf(2,'2.00','0.0367',125,'0.530','',' and AC',', taken at 8 ms'),P,dict(melt(3,1,(2.99,1),TC),printed='002.')),
 '0451005.MRL':(5,125,lf(2,'5.00','0.0125',125,'5.566','',' and AC',', taken at 8 ms'),P,dict(melt(3,1,(8.02,1),TC),printed='005.')),
 '0451010.MRL':(10,125,lf(2,'10.0','0.0056',125,'26.46','',' and AC',', taken at 8 ms'),P,dict(melt(3,1,(16.28,1),TC),printed='010.'))},gaps=NODROP,seen=dict(breaking_A=(dict(max=50),'DC, 125 V','p. 2 electrical specifications by item')))
P = case('Axial',[7.11,2.8,2.8],4,size='length and largest diameter of the body',why='Axial leaded part: the sheet gives the wire diameter, no holes.')
ax = lambda amp,ohm,i2t,volt:lf(2,amp,ohm,125,i2t,300,'','').replace('300|1|DC, 125 V','300|1|DC, 125 V; AC 50 A at 125 V').replace('125|1|DC','125|1|DC and AC')+f'\ndrop_mV|2|/{volt}/|1000|at the rated current'
fuse('lcsc/C178921',LF,'Littelfuse 251/253, PICO II very fast acting fuse','10/10/16','fuse, very fast acting, axial leads',OPEN(1,200,1)+RANGE(4,-55,125),{
 '0251001.NRT1L':(1,125,ax('1.00','0.128','0.256','0.194'),P,dict(melt(3,1,(2.242,.06287),TC),printed='251001.')),
 '0251002.NRT1L':(2,125,ax('2.00','0.0473','0.405','0.141'),P,dict(melt(3,1,(2.836,1),TC),printed='251002.')),
 '0251005.NRT1L':(5,125,ax('5.00','0.0158','4.14','0.11'),P,dict(melt(3,1,(7.625,1),TC),printed='251005.'))})
PAN = dict(NODROP,i2t_A2s='The sheet gives no melting integral.')
pan = lambda amp,r,cut:f'rated_current_A|2|/{amp}/|1|25 C\nresistance_mohm|2|//{r}|1|cold, 25 C\nrated_V|2|//32|1|DC\nbreaking_A|2|//{cut}|1|DC, 32 V'
FC = 'Fusing Characteristics (25 °C typical)'
RD = case('0402',[1.1,.6,.49],1,size='largest body',why='The sheet gives ranges for the pads (p. 3: gap 0.5 to 0.6, outside 1.4 to 1.6, width 0.4 to 0.6 mm), no pattern.')
RE = case('0603',[1.75,.95,.64],1,size='largest body',why='The sheet gives ranges for the pads (p. 3: gap 0.7 to 0.9, outside 2.0 to 2.2, width 0.8 to 1.0 mm), no pattern.')
UN = dict(gaps=dict(time_vs_current='The curves of this size could not be read from the figure.'))
fuse('lcsc/C424347','Panasonic','Panasonic ERBR, micro chip fuse','Jan. 2019','fuse, fast acting, thin film chip',OPEN(2,200,5)+RANGE(2,-40,125),{
 'ERBRD1R00X':(1,32,pan('1.0','125',35),RD,dict(melt(3,0,(1.854,1),FC,'typical, 25 C'),printed='1R00')),'ERBRD2R00X':(2,32,pan('2.0','53',35),RD,dict(melt(3,0,(3.74,1),FC,'typical, 25 C'),printed='2R00')),
 'ERBRE1R00V':(1,32,pan('1.0','125',50),RE,dict(UN,printed='1R00')),'ERBRE2R00V':(2,32,pan('2.0','51',50),RE,dict(UN,printed='2R00')),'ERBRE5R00V':(5,32,pan('5.0','19',50),RE,dict(UN,printed='5R00'))},gaps=PAN)
P = case('2410',[6.3,2.6,2.6],4,'2.5 3.0 3.0')
jd = lambda amp,r,i2t,v,cut,ac:f'rated_current_A|3|/{amp}/|1|25 C\nresistance_mohm|3|/{r}/|1|cold, nominal\ni2t_A2s|3|/{i2t}/|1|melting, nominal\nrated_V|3|//{v}|1|the sheet does not say AC or DC\nbreaking_A|3|//{cut}|1|{v} V{ac}'
fuse('lcsc/C136391','JDT Fuse','JDT JFC2410TS, 2410 time lag fuse','01/17/22','fuse, time lag, ceramic body with caps',OPEN(2,200,60)+RANGE(4,-55,125),{
 'JFC2410-1100TS':(1,250,jd('1.00','126','4.059',250,50,'; 100 A at 125 V'),P,melt(5,1,(6.888,.09721),'Average Time-Current Curve')),
 'JFC2410-1200TS':(2,250,jd('2.00','35.6','13.365',250,50,'; 100 A at 125 V'),P,dict(melt(5,1,(3.792,10),'Average Time-Current Curve'),
    ambiguities=[('figure','i2t_A2s time_vs_current','The table prints a melting integral of 13.365 A²s; the average curve gives about 9.4 A²s at 6 ms.','each as its place in the sheet gives it')])),
 'JFC2410-2100TS':(10,125,jd('10.0','6.48','130.218',125,100,''),P,melt(5,1,(17.84,10),'Average Time-Current Curve'))},gaps=NODROP)
P = case('2410',[6.3,2.6,2.6],3,'2.5 3.0 3.0','')
lt = lambda amp,r,mv,i2t,v,cut,page,ac:f'rated_current_A|{page}|/{amp}/|1|25 C\nresistance_mohm|{page}|{r[0]}//{r[1]}|1|cold\ndrop_mV|{page}|{mv[0]}//{mv[1]}|1|at the rated current\ni2t_A2s|{page}|/{i2t}/|1|melting\nrated_V|{page}|//{v}|1|DC and AC\nbreaking_A|{page}|//{cut}|1|{v} V{ac}'
fuse('lcsc/C54824494','LUTE','LUTE LTC2410TSK, 2410 time lag fuse','Revision 2020','fuse, time lag, ceramic body with caps',OPEN(1,200,120)+RANGE(1,-55,125),{
 'LTC2410-1100TSK':(1,250,lt('1.00',(75,99),(90,142),'2.27',250,50,2,'; 100 A at 125 V'),P),'LTC2410-1200TSK':(2,250,lt('2.00',('25','41.5'),(72,110),'9.2',250,50,2,'; 100 A at 125 V'),P),
 'LTC2410-2100TSK':(10,125,lt('10.0',('4.0','5.3'),(51,66),'130',125,100,3,''),P)},gaps=dict(time_vs_current='The axes of the figure could not be read.'))
bh = lambda amp,r,mv,i2t,v,cut:f'rated_current_A|2|/{amp}/|1|25 C\nresistance_mohm|2|/{r}/|1|{COLD}\ndrop_mV|2|/{mv}/|1|at the rated current\ni2t_A2s|2|/{i2t}/|1|melting, at 10 times the rated current\nrated_V|2|//{v}|1|DC\nbreaking_A|2|//{cut}|1|DC, {v} V'
P = case('1206',[3.4,1.8,.8],3,'1.52 2.03 1.52','')
fuse('lcsc/C41367222','BHFUSE','BHFUSE BSMD1206CT, 1206 time lag chip fuse','Revision 2025','fuse, time lag, ceramic chip',RANGE(4,-55,150).strip(),{
 'BSMD1206C-1100T':(1,72,bh('1.0','441','457','0.12',72,50)+'\n'+OPEN(1,'2.5','60').replace('/2.5/|1','/2.5/|100'),P)},gaps=dict(time_vs_current=PICTURE))


def check_lines(cache,names):
    """The table lines above, against the pages: a wrong digit or column stops here."""
    bad = 0
    for file,lines in LINES.items():
        q = PTC[file]['parts']
        if names==['all'] or file in names or set(names)&set(q):
            for page,line in lines:
                text = re.sub(r'\s+',' ',rowgen.text(cache/(file+'.pdf'),page))
                if re.sub(r'\s+',' ',line) not in text:
                    print(f'{file} p. {page}: not printed: {line}')
                    bad = 1
    return bad


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='+')
    a = ap.parse_known_args()[0]
    bad = check_lines(a.cache,a.mpn)
    return max(bad,*(rowgen.main(kind,F,__doc__) for kind,F in (('fuse',FUSE),('resettable_fuse',PTC))))


if __name__=='__main__':
    sys.exit(main())
