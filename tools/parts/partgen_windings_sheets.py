# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What partgen_windings.py reads from each data sheet of a part with several windings. Pins, dots, bodies and lands were read from the rendered drawings."""
import re
from math import sqrt

S = {}
SUM,EACH,ONE,UNSAID = 'sum of the windings','each winding','one winding','not stated'
OF_SHEET = 'The data sheet does not give it.'


def four(w,h,dx,dy,order):
    """Four equal pads at (±dx, ±dy), top view; order: the pins at top left, top right, bottom right, bottom left."""
    return [[p,x,y,w,h] for p,(x,y) in zip(order.split(),((-dx,-dy),(dx,-dy),(dx,dy),(-dx,dy)))]


def pair(a,b,loc,dots='printed',names=('l1','l2'),**more):
    """Two equal windings; a and b are `start finish`."""
    return dict(rows=[[n,*x.split(),1] for n,x in zip(names,(a,b))],measured=[names[0]],dots=dots,loc=loc,**more)


# ---------------------------------------------------------------- coupled inductors

NO_LOSS = 'The data sheet gives no core loss; Coilcraft offers an online calculator only.'


def coilcraft(series,page,cols,volts,tmax,revision,body,loc,windings,suffix,part=None,lands=None,nolands=None,numbers='',ambient='-40//85',at_isat='30 % drop',**more):
    s = dict(kind='coupled_inductor',maker='Coilcraft',family=f'Coilcraft {series}, shielded, ferrite core, coupled inductor 1:1',
        summary=f'Coupled inductor with two equal windings, shielded, ferrite ({series})',file='coilcraft/'+series.lower(),revision=revision,page=page,cols=cols,
        part=part or rf'{series}-\d{{3}}[NMK][LRE](?=_|$)',mpn='{}'+suffix,drop=30,rise=40,
        rows=f"""isolation_kV|3|{volts}|.001|Vrms, one minute, winding to winding
temperature_max_C|3|//{tmax}|1|part temperature, ambient plus temperature rise
ambient_temperature_C|3|{ambient}|1|with the Irms current that gives 40 C rise""",
        cond=dict(inductance_uH='each winding, 100 kHz, 0.1 Vrms, 0 Adc, 25 C',dcr_mohm='each winding, 25 C',srf_MHz='typical; with the windings in parallel the same value',
            coupling_ratio='typical',leakage_inductance_uH='typical, L1 with L2 shorted',isat_10pct_A='DC, 25 C, 10 % inductance drop',isat_20pct_A='DC, 25 C, 20 % inductance drop',
            isat_30pct_A='DC, 25 C, 30 % inductance drop',irms_A='equal current in both windings, 40 C rise from 25 C ambient; reference only',
            irms_one_winding_A='current in one winding only, 40 C rise from 25 C ambient; reference only'),
        type=dict(isat=SUM,irms_A=EACH,irms_one_winding_A=ONE),windings=windings,
        package=dict(name=f'{series[3:7]} ({body[0]:g} x {body[1]:g} mm, {series})',body_mm=list(body),loc=loc,numbers=numbers,**(dict(lands_mm=lands) if lands else dict(nolands=nolands))),
        derive=lambda P:P.setdefault('isat_A',dict(P['isat_30pct_A'],cond=P['isat_30pct_A']['cond']+'; same value as isat_30pct_A')),
        gaps=dict(loss_model=NO_LOSS),drawn_at=2 if series=='MSD1583' else 3)
    s.update(more)
    return s


SIX = 'inductance_uH:typ {}dcr_mohm:max:1000 srf_MHz:typ coupling_ratio:typ leakage_inductance_uH:typ isat_10pct_A:typ isat_20pct_A:typ isat_30pct_A:typ irms_A:typ irms_one_winding_A:typ'
CORNERS = 'The land pattern has four corner pads with their corners cut at 45 degrees (outer size {} mm); rectangles do not describe them. See the drawing.'
MSD = lambda page:pair('1 3','2 4',f'p. {page} schematic: L1 between 1 and 3, L2 between 2 and 4, dots at 1 and 2')
LPD = pair('1 2','4 3','p. 1 schematic: L1 between 1 and 2, L2 between 4 and 3, dots at 1 and 4')
S['msd7342'] = coilcraft('MSD7342',2,SIX.format(''),200,125,'Document 621-1 Revised 02/16/22',(7.5,7.5,4.6),
    'p. 1 drawing: body 7.5 x 7.5 mm max, height 4.6 mm max; land pattern: pads 1.10 x 2.1 mm, 2.8 mm over a pair, 3.3 mm between the rows',MSD(1),'C',
    lands=four(1.1,2.1,.85,2.7,'2 1 4 3'),numbers='7.5 4.6 2.8 2.1 3.3 1.10',tol=20)
S['msd1260'] = coilcraft('MSD1260',2,'inductance_uH:typ tol dcr_mohm:max:1000 srf_MHz:typ coupling_ratio:typ leakage_inductance_uH:typ isat_30pct_A:typ irms_A:typ irms_one_winding_A:typ',500,125,
    'Document 528-1 Revised 04/10/23',(12.3,12.3,6.2),'p. 1 drawing: body 12.3 x 12.3 mm max, height 6.0 +-0.2 mm (body_mm holds the maximum); land pattern: pads 2.0 x 4.0 mm, 5.5 mm over a pair, 4.5 mm between the rows',
    MSD(1),'D',lands=four(2.,4.,1.75,4.25,'2 1 4 3'),numbers='12.3 6.0 5.5 4.0 4.5 2.0')
S['msd1260t'] = coilcraft('MSD1260T',2,SIX.format('tol '),500,165,'Document 703-1 Revised 08/09/24',(12.3,12.3,6.2),
    'p. 1 drawing: body 12.3 x 12.3 mm max, height 6.0 +-0.2 mm (body_mm holds the maximum); land pattern: pads 2.0 x 4.0 mm, 5.5 mm over a pair, 4.5 mm between the rows',
    MSD(1),'D',lands=four(2.,4.,1.75,4.25,'2 1 4 3'),numbers='12.3 6.0 5.5 4.0 4.5 2.0',ambient='-40//125')
S['msd1278h'] = coilcraft('MSD1278H',2,SIX.format('tol '),500,165,'Document 1681-1 Revised 01/05/24',(12.3,12.3,8.05),
    'p. 1 drawing: body 12.3 x 12.3 mm max, height 8.05 mm max; land pattern: pads 2.0 x 4.0 mm, 5.5 mm over a pair, 4.5 mm between the rows',
    MSD(1),'',part=r'MSD1278H-\d{3}[MK]ED$',lands=four(2.,4.,1.75,4.25,'2 1 4 3'),ambient='-40//125')
S['msd1583'] = coilcraft('MSD1583',2,SIX.format('tol dcr_mohm:typ:1000 '),500,125,'Document 889-1 Revised 07/09/26',(15.,15.,8.6),
    'p. 1 drawing: body 15.0 +-0.5 x 15.0 +-0.5 mm (nominal), height 8.60 mm max; land pattern: pads 2.3 x 4.2 mm, centres 3.7 mm apart in a pair, 7.9 mm between the rows',
    MSD(1),'D',lands=four(2.3,4.2,1.85,6.05,'2 1 4 3'),numbers='15.0 8.60 3.7 4.2 7.9 2.3')
S['lpd5030'] = coilcraft('LPD5030',2,SIX.format('tol '),100,125,'Document 757-1 Revised 12/30/21',(4.8,4.8,3.13),
    'p. 1 drawing: case 4.80 +-0.076 x 4.80 +-0.076 x 2.90 +-0.10 mm without the terminations, which add up to 0.13 mm (body_mm: length and width of the case, height the maximum with both)',
    LPD,'C',nolands=CORNERS.format('5.00 x 5.00'))
S['lpd3015'] = coilcraft('LPD3015',2,SIX.format(''),100,125,'Document 661-1 Revised 12/22/21',(3.,3.,1.63),
    'p. 1 drawing: case 3.00 +-0.076 x 3.00 +-0.076 x 1.4 +-0.1 mm without the terminations, which add up to 0.13 mm (body_mm: length and width of the case, height the maximum with both)',
    LPD,'C',nolands=CORNERS.format('3.30 x 3.30'),tol=20)
S['lpd4012'] = coilcraft('LPD4012',2,SIX.format('tol '),100,125,'Document 580-1 Revised 09/15/21',(3.94,3.94,1.33),
    'p. 1 drawing: case 3.94 +-0.076 x 3.94 +-0.076 x 1.10 +-0.10 mm without the terminations, which add up to 0.13 mm (body_mm: length and width of the case, height the maximum with both)',
    LPD,'C',nolands=CORNERS.format('4.40 x 4.40'))
# the page of the isolation voltage, the temperature limit and its value
for k,volts,hot,limit in (('msd1260t',2,2,165),('msd1278h',2,2,165),('lpd5030',2,2,125),('lpd3015',2,2,125),('lpd4012',1,1,165)):
    S[k]['rows'] = re.sub(r'(isolation_kV)\|3',rf'\1|{volts}',re.sub(r'\|3\|//\d+',f'|{hot}|//{limit}',re.sub(r'(ambient_temperature_C)\|3\|-40//\d+',rf'\1|{hot}|-40//{85 if limit==125 else 125}',S[k]['rows'])))
S['msd1260']['gaps'] = dict(loss_model=NO_LOSS,inductance_vs_current='The sheet draws it on p. 3 and it was not digitized; the one point of the table is isat_A at isat_drop_pct.')


def both_ways(P):
    """Values of one winding from the ratings with the windings in parallel and in series."""
    q = P['inductance_parallel_uH']
    P['inductance_uH'] = dict(typ=q['typ'],cond='each winding; '+q['cond'],src='ds',loc=q['loc'],method='computed',
        note='The value with both windings in parallel, (L+M)/2, which a winding has at full coupling. The sheet gives no coupling; at a coupling of 0.97 a winding has 1.5 % more.')
    q = P['dcr_series_mohm']
    P['dcr_mohm'] = dict({k:round(v/2,4) for k,v in q.items() if k in ('typ','max')},cond='each winding; '+q['cond'],src='ds',loc=q['loc'],method='computed',note='half of the value with both windings in series')
    P['irms_A'] = dict(P['irms_series_A'],cond='the same current in both windings (series rating); '+P['irms_series_A']['cond'])
    P['isat_A'] = dict(P['isat_parallel_A'],cond='current into both windings in parallel; '+P['isat_parallel_A']['cond'])


BOTH = 'inductance_parallel_uH:typ {t}dcr_parallel_mohm:max:1000 irms_parallel_A:{r} isat_parallel_A:{r} inductance_series_uH:typ {t}dcr_series_mohm:max:1000 irms_series_A:{r} isat_series_A:{r}'
TWO_WAYS = lambda test,rise,drop,t='25 C':dict(inductance_parallel_uH=f'windings in parallel, {test}',inductance_series_uH=f'windings in series, {test}',dcr_parallel_mohm=f'windings in parallel, {t}',
    dcr_series_mohm=f'windings in series, {t}',irms_parallel_A=rise,irms_series_A=rise,isat_parallel_A=drop,isat_series_A=drop)
WAYS = dict(isat_A=SUM,irms_A=EACH,isat_parallel_A=SUM,irms_parallel_A=SUM,isat_series_A=EACH,irms_series_A=EACH)
NOT_BOURNS = dict(leakage_inductance_uH='The data sheet gives neither leakage inductance nor coupling.',srf_MHz=OF_SHEET,loss_model='The data sheet gives no core loss.',
    inductance_vs_current='The data sheet has no figure of it; the one point it gives is isat_A at isat_drop_pct.')
S12 = lambda page,how='':pair('1 3','2 4',f'p. {page} schematic: N1 between 1 and 3, N2 between 2 and 4, dots at 1 and 2{how}',names=('n1','n2'))


def bourns(series,revision,body,lands,loc,numbers,hipot,tmax,tol=False,rise='40 C rise',**more):
    return dict(dict(kind='coupled_inductor',maker='Bourns',family=f'Bourns {series}, shielded, ferrite core, dual-winding inductor',summary=f'Coupled inductor with two equal windings, shielded, ferrite ({series})',
        file='bourns/'+series.lower(),revision=revision,page=1,part=rf'{series}-(\d{{3}}|R\d\d|\dR\d)[MY]$',size=.08,cols=BOTH.format(t='tol ' if tol else '',r='typ'),drop=30,rise=40,
        rows=f"""isolation_kV|1|{hipot[0]}|.001|{hipot[1]}|~
temperature_max_C|1|//{tmax}|1|operating temperature, temperature rise included""",
        cond=TWO_WAYS('100 kHz, 0.25 V, 25 C','40 C temperature rise','30 % inductance drop, 25 C'),type=WAYS,derive=both_ways,windings=S12(1),
        package=dict(name=f'{series[3:7]} ({body[0]:g} x {body[1]:g} mm, {series})',body_mm=list(body),lands_mm=lands,loc=loc,numbers=numbers),gaps=NOT_BOURNS),**more)


BIG = four(2.15,4.5,1.715,4.25,'1 2 3 4')
BIG_LOC = 'land pattern: pads 2.15 x 4.50 mm, 1.28 mm between the two of a pair, 13.00 mm over both rows'
SMALL = four(1.4,3.,.9,2.45,'1 2 3 4')
S['srf1260a'] = bourns('SRF1260A','REV. 09/25',(12.5,12.5,6.2),BIG,'p. 1 drawing: body 12.50 x 12.50 mm max, height 6.00 +-0.2 mm (body_mm holds the maximum); '+BIG_LOC,'12.50 6.00 2.15 4.50 1.28 13.00',
    ('500','Vrms (500 Vac, 60 Hz, 3 mA, 1 s), N1 to N2'),125,tol=True)
S['srf1280a'] = bourns('SRF1280A','REV. 09/25',(12.5,12.5,8.),BIG,'p. 1 drawing: body 12.50 x 12.50 mm max, height 8.00 mm max; '+BIG_LOC,'12.50 8.00 2.15 4.50 1.28 13.00',
    ('500','Vrms (500 Vac, 60 Hz, 3 mA, 1 s), N1 to N2'),150,tol=True)
S['srf0703'] = bourns('SRF0703','REV. 06/19',(7.6,7.6,3.6),SMALL,'p. 1 drawing: body 7.6 x 7.6 mm max, height 3.4 +-0.2 mm (body_mm holds the maximum); land pattern: pads 1.4 x 3.0 mm, 0.4 mm between the two of a pair, 7.9 mm over both rows',
    '7.6 3.4 1.4 3.0 0.4 7.9',('500','Vrms, 3 mA, 3 s'),125,tol=False)
S['srf0703'].update(tol=20,windings=S12(2))
S['srf1280a']['gaps'] = dict(NOT_BOURNS,inductance_vs_current='The sheet draws it on p. 2 for example values and it was not digitized; the point of the table is isat_A at isat_drop_pct.')
S['srf0703']['fix'] = [(r' (Model|Value).*','')]

VT_DRQ = dict(volt_time_10pct_core_loss_V_us='across each winding (the parallel rating), 100 kHz, that gives a core loss of 10 % of the total losses for 40 C rise')
NOT_DRQ = dict(inductance_vs_current='The sheet draws it on p. 9 in percent of the inductance over percent of Isat, one line for each size; it was not digitized. The point of the table is isat_A at isat_drop_pct.',
    loss_model='The sheet gives one point, volt_time_10pct_core_loss_V_us, and a chart of the derating of Irms for core loss (p. 9), no fit.',leakage_inductance_uH='The data sheet gives neither leakage inductance nor coupling.',srf_MHz=OF_SHEET)
for size,page,draw,body,lands,loc in (
    ('73',2,6,(7.6,7.6,3.55),four(1.73,1.,3.085,.7,'1 4 3 2'),'body 7.6 x 7.6 mm max, height 3.55 mm max; land pattern: pads 1.73 x 1.00 mm, 0.40 mm between the two of a pair, 7.9 mm over both columns'),
    ('74',3,6,(7.6,7.6,4.45),four(1.73,1.,3.085,.7,'1 4 3 2'),'body 7.6 x 7.6 mm max, height 4.45 mm max; land pattern: pads 1.73 x 1.00 mm, 0.40 mm between the two of a pair, 7.9 mm over both columns'),
    ('125',4,7,(12.5,12.5,6.),four(3.85,2.5,4.975,1.5,'1 4 3 2'),'body 12.5 x 12.5 mm max, height 6.00 mm max; land pattern: pads 3.85 x 2.50 mm, 0.50 mm between the two of a pair, 13.80 mm over both columns'),
    ('127',5,7,(12.5,12.5,8.),four(3.85,2.5,4.975,1.5,'1 4 3 2'),'body 12.5 x 12.5 mm max, height 8.0 mm max; land pattern: pads 3.85 x 2.50 mm, 0.50 mm between the two of a pair, 13.80 mm over both columns')):
    S['drq'+size] = dict(kind='coupled_inductor',maker='Eaton',family=f'Eaton Coiltronics DRQ{size}, shielded drum core, ferrite, dual-winding inductor',
        summary=f'Coupled inductor with two equal windings, shielded drum core, ferrite (DRQ{size})',file='lcsc/C3273462',revision='Effective September 2017',page=page,part=rf'DRQ{size}-\w{{3}}-R$',
        cols='- '+BOTH.format(t='',r='typ').replace('inductance_parallel_uH:typ dcr_parallel_mohm:max:1000 irms_parallel_A:typ isat_parallel_A:typ','inductance_parallel_uH:typ irms_parallel_A:typ isat_parallel_A:typ dcr_parallel_mohm:typ:1000 volt_time_10pct_core_loss_V_us:typ')
             .replace('inductance_series_uH:typ dcr_series_mohm:max:1000 irms_series_A:typ isat_series_A:typ','inductance_series_uH:typ irms_series_A:typ isat_series_A:typ dcr_series_mohm:typ:1000 -'),
        tol=20,drop=30,rise=40,rows="""isolation_kV|1|200|.001|Vrms (200 Vac), between the windings
temperature_max_C|1|//125|1|operating temperature, ambient plus self-heating""",
        cond=dict(TWO_WAYS('100 kHz, 0.25 Vrms, 0 Adc','approximately 40 C temperature rise, without core loss','peak current, approximately 30 % roll-off, 20 C','20 C'),**VT_DRQ),type=WAYS,derive=both_ways,
        windings=pair('1 3','2 4',f'p. {draw} DRQ{size} schematic: L1 between 1 and 3, L2 between 2 and 4, dots at 1 and 2'),
        package=dict(name=f'{size} ({body[0]:g} x {body[1]:g} mm, DRQ{size})',body_mm=list(body),lands_mm=lands,loc=f'p. {draw} DRQ{size} drawing: '+loc),gaps=NOT_DRQ)
S['drq125']['also'] = ('-330-','-100-','-220-','-470-')
S['drq127']['also'] = ('-8R2-','-100-','-220-','-470-')


def of_one(P):
    """TDK rates the total current, I1^2+I2^2 = IR^2: with equal currents each winding carries IR/sqrt(2)."""
    q = P['irms_one_winding_A']
    P['irms_A'] = dict({k:round(v/sqrt(2),4) for k,v in q.items() if k in ('typ','max')},cond='equal current in both windings, 40 K rise',src='ds',loc=q['loc'],method='computed',note='IR/sqrt(2), from the rule of the sheet I1^2 + I2^2 = IR^2')
    P['isat_A'] = dict(P['isat_10pct_A'],cond=P['isat_10pct_A']['cond']+'; same value as isat_10pct_A')


UNDOTTED = 'The data sheet marks no dots. The starts are taken as 1 and 2, where the windings begin side by side in the circuit diagram: check the polarity on a sample.'
TDK = dict(kind='coupled_inductor',maker='TDK (EPCOS)',tol=20,drop=10,rise=40,type=dict(isat=SUM,irms_A=EACH,irms_one_winding_A=ONE),derive=of_one,
    cond=dict(inductance_uH='each winding, 0.1 MHz, 0.1 V, 20 C',leakage_inductance_uH='typical, L1 with L2 shorted, 100 kHz, 0.1 V, 20 C',coupling_ratio='typical',dcr_mohm='each winding, 20 C',
        isat_10pct_A='DC in one winding, or in both together in parallel; inductance drop approximately 10 %',irms_one_winding_A='DC, 40 K rise; the total of both windings, I1^2 + I2^2 = IR^2'))
S['b82477d4'] = dict(TDK,family='TDK (EPCOS) B82477D4, shielded, ferrite core, double choke',summary='Coupled inductor with two equal windings, shielded, ferrite (B82477D4)',file='tdke/b82477d4',revision='Release 2024-02',
    page=6,at='p. 6 characteristics and ordering codes',cols='inductance_uH:typ leakage_inductance_uH:typ coupling_ratio:typ:.01 isat_10pct_A:typ isat_10pct_A:min irms_one_winding_A:max dcr_mohm:max dcr_mohm:typ',
    table={'B82477D4202M000':'2.0 0.20 94.9 15 13 5.75 20 16.5','B82477D4302M000':'3.0 0.25 95.7 12 10.25 5.50 22 18.1','B82477D4472M000':'4.7 0.25 97.3 10 8.75 5.00 26 23.2',
           'B82477D4682M000':'6.8 0.25 98.1 8.25 7.25 4.15 35 28.5','B82477D4103M000':'10 0.25 98.7 6.50 5.75 3.75 42 35.5','B82477D4153M000':'15 0.30 99.0 5.50 4.80 3.25 60 52.5',
           'B82477D4223M000':'22 0.30 99.3 4.50 4.00 2.80 78 69.5','B82477D4333M000':'33 0.35 99.5 3.80 3.30 2.30 110 96.4','B82477D4473M000':'47 0.45 99.5 3.30 3.10 1.85 145 115',
           'B82477D4683M000':'68 0.50 99.6 2.50 2.30 1.55 215 190','B82477D4104M000':'100 0.60 99.7 2.20 2.00 1.35 280 267'},
    rows='temperature_max_C|5|-55//150|1|operating temperature range',
    windings=pair('1 3','2 4','p. 4 circuit diagram: windings between 1 and 3 and between 2 and 4, no dots',dots='not printed'),
    package=dict(name='1285 (12.5 x 12.5 mm, B82477D4)',body_mm=[12.5,12.5,8.5],lands_mm=four(2.3,3.1,1.75,4.95,'4 3 2 1'),
        loc='p. 4 drawing (a picture, read by eye): body 12.5 x 12.5 mm max, height 8.5 mm max; layout: 5.8 mm over a pair with 1.2 mm between, 13 mm over both rows with 6.8 mm between, so pads 2.3 x 3.1 mm. '
            'The pin numbers stand on the view from below; lands_mm is seen from above'),
    gaps={'windings.dots':UNDOTTED,'isolation_kV':'The data sheet gives no test voltage between the windings.','srf_MHz':OF_SHEET,'loss_model':'The data sheet gives no core loss.',
          'inductance_vs_current':'The data sheet has no figure of it; the one point it gives is isat_A at 10 % drop.'},
    notes=['The maker withdraws this order code (last orders 2027-04-15) in favour of the one that ends in M900.'])
S['b82477d6'] = dict(TDK,family='TDK (EPCOS) B82477D6, shielded, ferrite core, double choke',summary='Coupled inductor with two equal windings, shielded, ferrite (B82477D6)',file='tdke/b82477d6',revision='June 2026',
    page=5,at='p. 5 characteristics and ordering codes',cols='inductance_uH:typ coupling_ratio:typ:.01 isat_10pct_A:typ isat_10pct_A:min irms_one_winding_A:max dcr_mohm:max:1000 dcr_mohm:typ:1000',
    table={'B82477D6392M603':'3.9 97 16.1 14.0 7.05 0.018 0.0139','B82477D6682M603':'6.8 98 11.8 10.0 6.40 0.021 0.0170','B82477D6103M603':'10 98 9.9 8.40 5.65 0.027 0.0225','B82477D6153M603':'15 99 8.7 7.5 4.92 0.035 0.0296',
           'B82477D6223M603':'22 99 7.2 6.2 3.85 0.053 0.0450','B82477D6333M603':'33 99 5.6 4.7 3.22 0.075 0.0605','B82477D6473M603':'47 99 4.7 4.0 2.83 0.094 0.0818'},
    rows="""temperature_max_C|4|-55//150|1|operating temperature range
isolation_kV|4|500|.001|Vdc or Vrms, the sheet says only 500 V: 0.4 s for every part, 3 s at qualification; functional""",
    windings=pair('1 3','2 4','p. 3 circuit diagram: windings between 1 and 3 and between 2 and 4, no dots',dots='not printed'),
    package=dict(name='12105 (12.5 x 12.5 mm, B82477D6)',body_mm=[12.5,12.5,10.5],lands_mm=four(2.3,3.1,1.75,4.95,'4 3 2 1'),
        loc='p. 3 drawing (a picture, read by eye): body 12.5 x 12.5 mm max, height 10.5 mm max; layout: 5.8 mm over a pair with 1.2 mm between, 13 mm over both rows with 6.8 mm between, so pads 2.3 x 3.1 mm. '
            'The pin numbers stand on the view from below, the mark of pin 1 at bottom left on the view from above; lands_mm is seen from above'),
    gaps={'windings.dots':UNDOTTED,'srf_MHz':OF_SHEET,'loss_model':'The data sheet gives no core loss.','inductance_vs_current':'The data sheet has no figure of it; the one point it gives is isat_A at 10 % drop.'})
S['b82477d6']['cond'] = dict(TDK['cond'],inductance_uH='each winding, 0.1 MHz, 0.1 V, room temperature',dcr_mohm='each winding, room temperature')


# ---------------------------------------------------------------- transformers

def rowpads(w,h,x,ys,left,right):
    """Pads of two columns at ±x, top view; pin numbers from top to bottom."""
    return [[p,-x,y,w,h] for p,y in zip(left.split(),ys)]+[[p,x,y,w,h] for p,y in zip(right.split(),ys)]


def even(n,pitch):
    return [round((i-(n-1)/2)*pitch,3) for i in range(n)]


def wound(rows,measured,loc,dots='printed',parallel=''):
    """rows: `name start finish turns` separated by commas; parallel: groups the sheet connects in parallel, likewise."""
    return dict(rows=[[n,a,b,float(t)] for n,a,b,t in (r.split() for r in rows.split(','))],measured=measured.split(),dots=dots,loc=loc,**(dict(parallel=[g.split() for g in parallel.split(',')]) if parallel else {}))


COIL_GAPS = dict(isolation_capacitance_pF=OF_SHEET,leakage_inductance_uH=OF_SHEET)
RATIO = [(r'\b1 ?: ?(?=[\d.])','')]
LPR = lambda note:lambda part,turns:wound(f'primary 1 2 1,secondary 4 3 {turns[0]}','primary',note)
S['lpr4012'] = dict(kind='transformer',maker='Coilcraft',family='Coilcraft LPR4012, shielded, ferrite core, step-up and flyback transformer',summary='Step-up and flyback transformer, shielded, ferrite (LPR4012)',
    file='coilcraft/lpr4012',revision='Document 713-2 Revised 12/13/21',page=1,part=r'LPR4012-\d{3}[A-Z]MR(?=_)',mpn='{}C',fix=[*RATIO,(' C$','')],tol=20,drop=30,rise=40,
    cols='magnetizing_inductance_uH:typ turns dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 srf_MHz:typ isat_10pct_A:typ isat_20pct_A:typ isat_30pct_A:typ irms_20K_A:typ irms_A:typ',
    rows="""coupling_ratio|1|/0.95/|1|the k of the features list, for the series
isolation_kV|2|100|.001|Vrms, one minute, winding to winding
temperature_max_C|2|//125|1|part temperature, ambient plus temperature rise""",
    cond=dict(magnetizing_inductance_uH='primary L1, 100 kHz, 0.1 Vrms, 0 Adc',dcr_primary_mohm='L1, 25 C',dcr_secondary_mohm='L2, 25 C',srf_MHz='typical',isat_10pct_A='DC in L1, 25 C, 10 % inductance drop',
        isat_20pct_A='DC in L1, 25 C, 20 % inductance drop',isat_30pct_A='DC in L1, 25 C, 30 % inductance drop',irms_20K_A='current in L1, 20 C rise from 25 C ambient; reference only',
        irms_A='current in L1, 40 C rise from 25 C ambient; reference only'),
    type=dict(isat=ONE,irms=ONE),derive=S['msd7342']['derive'],windings=LPR('p. 2 schematic: L1 between 1 and 2, L2 between 4 and 3, dots at 1 and 4; ratio L1 : L2 of the table'),
    package=dict(name='4012 (3.94 x 3.94 mm, LPR4012)',body_mm=[3.94,3.94,1.33],nolands=CORNERS.format('4.40 x 4.40'),
        loc='p. 2 drawing: case 3.94 +-0.076 x 3.94 +-0.076 x 1.10 +-0.10 mm without the terminations, which add up to 0.13 mm (body_mm: length and width of the case, height the maximum with both)'),
    gaps=dict(COIL_GAPS,leakage_inductance_uH='The sheet gives only a coupling for the series: coupling_ratio.'))
S['lpr6235'] = dict(S['lpr4012'],family='Coilcraft LPR6235, shielded, ferrite core, step-up and flyback transformer',summary='Step-up transformer for energy harvesting and flyback transformer, shielded, ferrite (LPR6235)',
    file='coilcraft/lpr6235',revision='Document 752R-2 Revised 12/13/21',part=r'LPR6235-\d{3}[A-Z]MR(?=_)',drop=10,rise=None,
    cols='turns magnetizing_inductance_uH:typ dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 srf_MHz:typ:.001 isat_A:typ',derive=lambda P:None,
    rows="""coupling_ratio|1|/0.95/|1|the k of the features list, for the series
isolation_kV|2|300|.001|Vrms, one minute, winding to winding
temperature_max_C|2|//85|1|ambient temperature; no limit of the part itself is given""",
    cond=dict(S['lpr4012']['cond'],isat_A='DC in L1, 10 % inductance drop',magnetizing_inductance_uH='primary L1, 0.1 Vrms, 0 Adc, 10 kHz (100 kHz for LPR6235-253LMR)'),
    windings=LPR('p. 2 schematic: L1 between 1 and 2, L2 between 4 and 3, dots at 1 and 4; ratio L1 : L2 of the table'),
    package=dict(name='6235 (6.00 x 6.00 mm, LPR6235)',body_mm=[6.,6.,3.63],nolands=CORNERS.format('6.60 x 6.60'),
        loc='p. 2 drawing: case 6.00 +-0.08 x 6.00 +-0.08 x 3.50 mm max without the terminations, which add up to 0.13 mm (body_mm: length and width of the case, height the maximum with both)'))


def poe(size,body,x,n,sec,gap,over,watts):
    names = [str(i+1) for i in range(2*n)]
    return dict(kind='transformer',maker='Coilcraft',family=f'Coilcraft {size}, ferrite core, flyback transformer for PoE',summary=f'Flyback transformer for PoE, {watts} W, 36 to 72 V in, bias winding ({size})',
        file='coilcraft/poe_ep',revision='Document 460-1 Revised 11/04/20',page=1,part=size+r'-\d\dL(?=_)',mpn='{}D',fix=[(r' [\d.]+ V, .*',''),*RATIO],drop=10,
        cols='- magnetizing_inductance_uH:typ magnetizing_inductance_at_isat_uH:min dcr_primary_mohm:max:1000 dcr_bias_mohm:max:1000 dcr_secondary1_mohm+dcr_secondary2_mohm:max:1000 leakage_inductance_uH:max turns turns isat_A:min',
        tol=10,rows="""isolation_kV|1|1500|.001|Vrms, one minute, primary and bias to secondary; 500 Vrms between the other windings
temperature_max_C|1|//125|1|part temperature, ambient plus temperature rise""",
        cond=dict(magnetizing_inductance_uH='primary, 250 kHz, 0.1 Vrms, 0 Adc, 25 C',magnetizing_inductance_at_isat_uH='primary, at the peak current Ipk (isat_A)',dcr_primary_mohm='25 C',dcr_bias_mohm='25 C',
            dcr_secondary1_mohm='one of the two windings that go in parallel, 25 C',dcr_secondary2_mohm='one of the two windings that go in parallel, 25 C',
            leakage_inductance_uH='pins 3 to 4, all other pins shorted',isat_A='Ipk of the primary at the least input voltage; the inductance there is at least 90 % of the value without current'),
        type=dict(isat=ONE),windings=lambda part,t:wound(f'primary 3 4 1,bias 2 1 {t[1]},secondary1 {sec[0]} {t[0]},secondary2 {sec[1]} {t[0]}','primary',
            f'p. 1 schematic: primary 3 to 4, bias 2 to 1, secondaries {sec[0].replace(" "," to ")} and {sec[1].replace(" "," to ")}, dots at 3, 2, {sec[0].split()[0]} and {sec[1].split()[0]}; ratios with the secondaries in parallel, which goes for each',parallel='secondary1 secondary2'),
        package=dict(name=f'EP ({body[0]:g} x {body[1]:g} mm, {size})',body_mm=list(body),numbers='',
            lands_mm=rowpads(2.03,1.27,x,even(n,2.5),' '.join(names[:n][::-1]),' '.join(names[n:])),
            pins={p:'not used' for p in names if p not in ' '.join(('3 4 2 1',*sec)).split()},
            loc=f'p. 2 drawing: bobbin {body[0]:g} mm max x {body[1]:g} mm, height {body[2]:g} mm max, {over:g} mm max over the leads; land pattern: pads 2.03 x 1.27 mm, pitch 2.50 mm, {gap:g} mm between the columns, pin 1 at bottom left. '
                'The other numbers follow from the view from below, 1 to '+f'{n} in one column'),
        gaps=dict(isolation_capacitance_pF=OF_SHEET),
        notes=['Both secondaries are meant to be connected in parallel on the board; the resistance of the pair is half of one.'])


S['poe13p'] = poe('POE13P',(13.46,13.,12.7),8.51,5,('8 10','7 9'),14.99,17.75,13)
S['poe70p'] = poe('POE70P',(12.7,10.5,11.),6.855,4,('6 8','5 7'),11.68,15.24,7)
S['poe30p'] = poe('POE30P',(10.92,8.6,9.02),5.715,4,('6 8','5 7'),9.4,13.21,3)


def whole_primary(P):
    """The sheet measures one half of the primary, the leakage across both."""
    q = P.pop('half_uH')
    P['magnetizing_inductance_uH'] = dict(min=round(4*q['min'],4),cond='both halves of the primary in series; '+q['cond'],src='ds',loc=q['loc'],method='computed',note=f"4 times the {q['min']:g} uH of one half, pins 4 to 3")


S['da2303'] = dict(kind='transformer',maker='Coilcraft',family='Coilcraft DA230x, ferrite core, push-pull transformer',summary='Push-pull transformer for the SN6501 and isolated RS-485 transceivers, center-tapped windings, 7.2 W at 150 kHz, ferrite (DA230x)',
    file='coilcraft/da2303',revision='Document 550 Revised 03/11/22',page=1,part=r'DA230[34]-AL(?=_)',mpn='{}D',fix=[(r'^ *[\d.]+ V to \d V',''),*RATIO],
    cols='half_uH:min dcr_primary_a_mohm+dcr_primary_b_mohm:max:1000 dcr_secondary_a_mohm+dcr_secondary_b_mohm:max:1000 leakage_inductance_uH:max volt_time_V_us:max - turns',derive=whole_primary,
    rows="""isolation_kV|1|2500|.001|Vrms, one minute, between the windings
temperature_max_C|1|//125|1|ambient temperature; no limit of the part itself is given""",
    cond=dict(half_uH='500 kHz, 0.5 Vrms, 0 Adc, 25 C',leakage_inductance_uH='both halves of the primary in series, secondaries shorted',volt_time_V_us='primary, pins 4 to 1 with 2 and 3 connected; the sheet does not say minimum or maximum',
        **{f'dcr_{n}_mohm':'25 C' for n in ('primary_a','primary_b','secondary_a','secondary_b')}),
    windings=lambda part,t:wound(f'primary_a 4 3 .5,primary_b 2 1 .5,secondary_a 8 7 {t[0]/2:g},secondary_b 6 5 {t[0]/2:g}','primary_a primary_b',
        'p. 1 schematic: primary 4 to 3 and 2 to 1, secondary 8 to 7 and 6 to 5, dots at 4, 2, 8 and 6. The halves are joined on the board: 3 with 2, 7 with 6'),
    package=dict(name='SMT-8 (10.30 x 8.1 mm, DA230x)',body_mm=[10.3,8.1,5.97],lands_mm=rowpads(1.7,1.6,5.4,even(4,2.),'1 2 3 4','8 7 6 5'),
        loc='p. 1 drawing: 10.30 mm max x 8.1 +-0.1 mm, height 5.97 mm max, 12.07 mm max over the leads; land pattern: pads 1.70 x 1.60 mm, pitch 2.00 mm, 9.10 mm between the columns'),
    gaps=dict(isolation_capacitance_pF=OF_SHEET))
SD = {'SD250-1L':'1 1.5 4.0 0.4 375 50 0.75','SD250-2L':'1.5 1.5 4.0 0.4 375 50 2.5','SD250-3L':'1 1.5 4.0 0.4 375 50 0.75','SD250-4L':'1.5 1.5 4.0 0.4 375 50 2.5'}
S['sd250'] = dict(kind='transformer',maker='Coilcraft',family='Coilcraft SD250, base and gate drive transformer',summary='Gate drive transformer, 10 to 250 kHz, through hole (SD250)',file='coilcraft/sd250',revision='Document 130-1 Revised 07/17/23',
    page=1,at='p. 1 table',table=SD,cols='turns magnetizing_inductance_uH:min:1000 leakage_inductance_uH:max dcr_primary_mohm:typ:1000 volt_time_V_us:max isolation_capacitance_pF:max dcr_secondary_mohm:max:1000',
    rows="""isolation_kV|1|3750|.001|Vrms, one minute, primary to secondary; 1500 Vrms between secondaries
temperature_max_C|1|//85|1|operating temperature range""",
    cond=dict(magnetizing_inductance_uH='primary, 1 Vrms, 15.75 kHz, 25 C',leakage_inductance_uH='primary, 1 Vrms, 15.75 kHz',dcr_primary_mohm='25 C; no limit is named',dcr_secondary_mohm='each secondary, 25 C',
        volt_time_V_us='primary; the sheet does not say minimum or maximum',isolation_capacitance_pF='primary to secondary'),
    derive=lambda P:None,
    windings=lambda part,t:wound('primary 1 5 1,'+(f'secondary 10 6 {t[0]:g}' if part[6] in '12' else f'secondary1 7 6 {t[0]:g},secondary2 10 9 {t[0]:g}'),'primary',
        'p. 1 schematic: primary 1 to 5, '+('secondary 10 to 6, dots at 1 and 10' if part[6] in '12' else 'secondaries 7 to 6 and 10 to 9, dots at 1, 7 and 10')),
    package=dict(name='THT-5 (27.94 x 27.94 mm, SD250)',body_mm=[27.94,27.94,24.13],nolands='Through-hole pins; the sheet draws holes of 1.12 mm (1 and 5 are 19.05 mm apart, 15.75 mm from the row 6, 7, 9, 10 at 0, 5.08, 15.24 and 20.32 mm) and no pad size.',
        loc='p. 1 drawing: 27.94 mm max x 27.94 mm max with the pins, height 24.13 mm max without them'),gaps={})
S['sd250-34'] = dict(S['sd250'],table={k:v for k,v in SD.items() if k[6] in '34'},cols=S['sd250']['cols'].replace('dcr_secondary_mohm','dcr_secondary1_mohm+dcr_secondary2_mohm'),
    cond=dict(S['sd250']['cond'],dcr_secondary1_mohm='each secondary, 25 C',dcr_secondary2_mohm='each secondary, 25 C'))
S['sd250']['table'] = {k:v for k,v in SD.items() if k[6] in '12'}
ZA = lambda name,lands,**kw:dict(kind='transformer',maker='Coilcraft',family=f'Coilcraft {name}, ferrite core, flyback transformer for the ADP1032 and ADP1034',summary=f'Flyback transformer for the ADP1032 and ADP1034, 4.5 to 60 V in, 6 to 28 V out ({name})',
    file='coilcraft/za9384',revision='Document 1588-1 Revised 05/26/22',page=1,fix=[('^ *4.5 - 60 ',''),*RATIO,(r' 6 - 28 V.*','')],drop=30,tol=10,
    cols='magnetizing_inductance_uH:typ magnetizing_inductance_at_0A4_uH:min isat_A:typ leakage_inductance_uH:max dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 turns isolation_kV:min:.001',
    rows='temperature_max_C|1|//125|1|maximum part temperature',type=dict(isat=ONE),
    cond=dict(magnetizing_inductance_uH='primary, 100 kHz, 0.1 Vrms, 0 Adc, 25 C',magnetizing_inductance_at_0A4_uH='primary, 100 kHz, 0.1 Vrms, 0.4 Adc',isat_A='DC in the primary, 30 % inductance drop',leakage_inductance_uH='primary, secondary shorted',
        dcr_primary_mohm='25 C',dcr_secondary_mohm='25 C',isolation_kV='Vrms, one minute, between the windings'),
    gaps=dict(isolation_capacitance_pF=OF_SHEET),**kw)
NUMBERLESS = 'The sheet prints no pin numbers on the outline or the land pattern (only a dot at pin 1): {}'
S['za9384'] = ZA('ZA9384-AL',None,part='ZA9384-ALD$',windings=wound('primary 4 2 1,secondary 10 6 1','primary','p. 1 schematic: primary 4 to 2, secondary 10 to 6, dots at 4 and 10'),
    package=dict(name='SMT-10 (15.3 x 14.6 mm, ZA9384-AL)',body_mm=[15.3,14.6,6.7],nolands=NUMBERLESS.format('two columns of five pads of 2.5 x 1.75 mm at a pitch of 2.5 mm, 13.0 mm between the columns.'),
        loc='p. 2 drawing: 15.3 mm max x 14.6 mm over the feet (reference), 16.5 mm max over the leads, height 6.7 mm max'))
S['za9644'] = ZA('ZA9644-AE',None,part='ZA9644-AED$',windings=wound('primary 1 4 1,secondary 8 5 1','primary','p. 1 schematic: primary 1 to 4, secondary 8 to 5, dots at 1 and 8'),
    package=dict(name='EP7 SMT-8 (10.92 x 9.25 mm, ZA9644-AE)',body_mm=[10.92,9.25,10.],nolands=NUMBERLESS.format('two columns of four pads of 2.45 x 1.60 mm at a pitch of 2.5 mm, 4.9 mm between the columns.'),
        loc='p. 2 drawing: 10.92 x 9.25 mm max, height 10.0 mm max'))
PL_ROWS = {'100':'4 4 120.0 0.35 12.0 12.0 4.0','101':'9 - 152.0 0.35 32.8 - 4.0','104':'6 6 270.0 0.45 28.0 28.0 4.0','105':'4 4 120.0 0.35 12.0 12.0 0.5','106':'9 - 152.0 0.35 32.8 - 0.5','109':'6 6 270.0 0.60 28.0 28.0 0.5',
           '110':'4 4 120.0 0.35 12.0 12.0 1.0','111':'9 - 152.0 0.35 32.8 - 1.0','112':'5 5 188.0 0.35 20.8 20.8 1.0','114':'6 6 270.0 0.45 28.0 28.0 1.0'}


def planar(name,schematics):
    """PL140 parts of one kind of secondary: four turns in series, two single turns, or two turns and one."""
    first,second = schematics
    sec = {'A':'secondary_a 6 7 1,secondary_b 7 8 1,secondary_c 8 9 1,secondary_d 9 10 1','C':'secondary1 6 7 1,secondary2 9 10 1','E':'secondary1_a 6 7 1,secondary1_b 7 8 1,secondary2 9 10 1'}[first]
    keys = 'dcr_secondary_mohm' if first=='A' else 'dcr_secondary1_mohm+dcr_secondary2_mohm'
    out = {}
    for split in (True,False):
        letter = first if split else second
        pri = 'dcr_primary_a_mohm:max dcr_primary_b_mohm:max ' if split else 'dcr_primary_mohm:max - '
        used = [p for r in sec.split(',') for p in r.split()[1:3]]+(['2','3','4'] if split else ['2','4'])
        out['pl140'+letter.lower()] = dict(kind='transformer',maker='Coilcraft',family='Coilcraft PL140, planar, ferrite core, forward and bridge transformer, 140 W',summary='Planar transformer, 140 W, 200 to 500 kHz, for 48 V in (PL140)',
            file='coilcraft/pl140',revision='Document 417-1 Revised 05/02/22',page=1,at='p. 1 table',mpn='{}D',printed=lambda p:p+'_',
            table={f'PL140-{n}L':c for n,c in PL_ROWS.items() if n in {'A':'100 104','C':'105 109','E':'110 112 114'}[first].split()} if split else {f'PL140-{n}L':c for n,c in PL_ROWS.items() if n=={'A':'101','C':'106','E':'111'}[first]},
            cols='turns turns magnetizing_inductance_uH:min leakage_inductance_uH:max '+pri+keys+':max',
            rows="""isolation_kV|1|1500|.001|Vdc, primary to secondary
temperature_max_C|2|//125|1|maximum part temperature, ambient plus temperature rise""",
            cond=dict(magnetizing_inductance_uH='pins 2 to 4, 200 kHz, 0.1 Vrms, 0 Adc, 25 C',leakage_inductance_uH='pins 2 to 4, 100 kHz, 0.1 Vrms, 0 Adc, all secondary pins shorted',dcr_primary_a_mohm='pins 2 to 3, 25 C',
                dcr_primary_b_mohm='pins 3 to 4, 25 C',dcr_primary_mohm='pins 2 to 4, 25 C',dcr_secondary_mohm='pins 6 to 10, 25 C',dcr_secondary1_mohm='pins 6 to '+('7' if first=='C' else '8')+', 25 C',dcr_secondary2_mohm='pins 9 to 10, 25 C'),
            windings=lambda part,t,split=split,letter=letter:wound((f'primary_a 2 3 {t[0]:g},primary_b 3 4 {t[1]:g},' if split else f'primary 2 4 {t[0]:g},')+sec,'primary_a primary_b' if split else 'primary',
                f'p. 1 schematic {letter}: dots at the upper end of every winding (2, '+('3, ' if split else '')+'6 and on). Pins 1 and 5 belong to an auxiliary winding that these parts do not have'),
            package=dict(name='planar SMT (20.57 x 23.37 mm with the leads, PL140)',nobody='The sheet gives 23.37 mm max over the terminals x 20.57 mm max and a height of 9.14 mm max, no length of the body without the terminals.',loc='p. 2 drawing: 23.37 mm max over the terminals x 20.57 mm max, height 9.14 mm max; land pattern: round pads 2.03 mm (primary, pitch 2.41 mm) and 2.79 mm (secondary, pitch 3.18 mm), columns 20.32 mm apart',
                lands_mm=[[p,-10.16,y,2.03,2.03] for p,y in zip('12345',even(5,2.41)) if p in used]+[[p,10.16,y,2.79,2.79] for p,y in zip('10 9 8 7 6'.split(),even(5,3.18)) if p in used]),
            gaps=dict(isolation_capacitance_pF=OF_SHEET,volt_time_V_us='The data sheet gives neither a volt-time product nor a saturation current.'))
    return out


for pair_of in ('AB','CD','EF'):
    S.update(planar('PL140',pair_of))

SM8 = lambda part,t:wound(f'primary_a 1 2 {t[0]/2:g},primary_b 2 3 {t[0]/2:g},secondary_a 6 5 {t[1]/2:g},secondary_b 5 4 {t[1]/2:g}','primary_a primary_b',
    'p. 1 schematic: primary 1 to 3 with the tap 2, secondary 6 to 4 with the tap 5, dots at 1, 2, 6 and 5; ratio P(1-3) : S(6-4) of the table')
PUSH = 'Push-pull transformer for the SN6501 and SN6505B, reinforced insulation, toroid core, ferrite'
S['hctsm8'] = dict(kind='transformer',maker='Bourns',family='Bourns HCTSM8, toroid, ferrite core, push-pull transformer, 8 mm clearance and creepage',summary=PUSH+' (HCTSM8)',file='bourns/hctsm8',revision='REV. 07/08/25',
    page=1,part=r'HCTSM8\d{4}[ABC]AL$',mpn='{}-E',size=.15,x=(0,385),near=.3,fix=[(r'(\d+) ?: ?(\d+)',r'\1 \2'),(r' 3$| ?✓','')],pick=11,
    cols='magnetizing_inductance_uH:min leakage_inductance_uH:max turns turns dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000',
    rows="""isolation_kV|1|5|1|Vdc, 60 s, primary to secondary|~
volt_time_V_us|1|11|1|primary, pins 1 to 3, the minimum of the volt-time constant|~
rated_current_A|1|//350|.001|AC|~
""",
    derive=lambda P:P.update(temperature_max_C=dict(max=125.,cond='operating temperature, temperature rise included',src='ds',loc='p. 1 general specifications')),
    cond=dict(magnetizing_inductance_uH='pins 1 to 3, 100 kHz, 1 V, 25 C',leakage_inductance_uH='pins 1 to 3, 100 kHz, 0.1 V, all secondary pins shorted',dcr_primary_mohm='pins 1 to 3, 25 C',dcr_secondary_mohm='pins 6 to 4, 25 C'),
    windings=SM8,package=dict(name='SMT-6 (12.3 x 10.8 mm, HCTSM8)',body_mm=[12.3,10.8,7.],lands_mm=rowpads(1.9,1.14,5.655,even(3,3.05),'1 2 3','6 5 4'),numbers='12.3 10.8 6.5 1.9 1.14 3.05 11.31',
        loc='p. 1 drawing: body 12.3 +-0.5 x 10.8 +-0.4 mm (nominal), height 6.5 +-0.5 mm (body_mm holds the maximum), 15.2 mm over the leads; layout: pads 1.9 x 1.14 mm, pitch 3.05 mm, columns 11.31 mm apart, centre to centre'),
    gaps=dict(isolation_capacitance_pF=OF_SHEET))


def one(part,file,page,cells,cols,rows,cond,windings,package,summary,family,revision,**more):
    """A sheet of a single part."""
    return dict(dict(kind='transformer',maker='Bourns',family=family,summary=summary,file=file,revision=revision,page=page,at=f'p. {page} specifications',table={part:cells},cols=cols,rows=rows,cond=cond,windings=windings,package=package,
        gaps=dict(isolation_capacitance_pF=OF_SHEET)),**more)


HALVES = 'dcr_primary_a_mohm+dcr_primary_b_mohm:max:1000 dcr_secondary_a_mohm+dcr_secondary_b_mohm:max:1000'
AT25 = {f'dcr_{n}_mohm':'25 C' for n in ('primary','secondary','primary_a','primary_b','secondary_a','secondary_b','secondary1','secondary2')}
NO_VT = 'The data sheet gives neither a volt-time product nor a saturation current.'
S['hctsm100308bal'] = one('HCTSM100308BAL','bourns/hctsm100308bal',1,'300 0.7 0.2 0.45','magnetizing_inductance_uH:min leakage_inductance_uH:max '+HALVES,
    """isolation_kV|1|4000|.001|Vdc, 1 mA, 60 s, primary to secondary|~
temperature_max_C|1|//125|1|operating temperature|~""",dict(AT25,magnetizing_inductance_uH='primary, 100 kHz, 1 V; the pins are not named, taken as 1 to 4 with 2 and 3 joined, as for the leakage',
        leakage_inductance_uH='100 kHz, 0.1 V, pins 2 and 3 joined, secondary pins shorted'),
    wound('primary_a 1 3 .19,primary_b 2 4 .19,secondary_a 8 6 .5,secondary_b 7 5 .5','primary_a primary_b','p. 1 schematic: primary 1 to 3 and 2 to 4, secondary 8 to 6 and 7 to 5, dots at 1, 2, 8 and 7; ratio (1-4) : (8-5) 0.38 +-5 %'),
    dict(name='SMT-8 (11.0 x 10.8 mm, HCTSM10)',body_mm=[11.,10.8,8.],lands_mm=rowpads(2.,1.,6.4,even(4,2.5),'1 2 3 4','8 7 6 5'),numbers='11.0 10.8 7.5 2.5',
        loc='p. 2 drawing: base 11.0 mm (reference) x 10.8 +-0.4 mm, height 7.5 +-0.5 mm (body_mm holds the maximum), 15.7 mm over the leads; layout: pads 2 x 1 mm, pitch 2.5 mm, 10.8 mm between the columns'),
    PUSH+' (HCTSM100308BAL)','Bourns HCTSM100308BAL, toroid, ferrite core, push-pull transformer, 10 mm clearance and creepage','REV. 01/26',mpn='{}-E',gaps=dict(isolation_capacitance_pF=OF_SHEET,volt_time_V_us=NO_VT))
S['hctsm100304fl'] = one('HCTSM100304FL','bourns/hctsm100304fl',1,'400 700 2.0 0.50 0.50','magnetizing_inductance_uH:min magnetizing_inductance_uH:typ leakage_inductance_uH:max '+HALVES,
    """isolation_kV|1|4200|.001|Vrms (4200 VAC, 5 mA, 60 s)|~
volt_time_V_us|1|/11/|1|volt second product, typical; the winding is not named|~
temperature_max_C|1|//125|1|operating temperature, temperature rise included|~""",dict(AT25,magnetizing_inductance_uH='pins 1 to 4 with 2 and 3 joined, 100 kHz, 1 V',leakage_inductance_uH='pins 1 to 4 with 2 and 3 joined, 100 kHz, 0.1 V, pins 5 to 8 shorted'),
    wound('primary_a 1 2 .5,primary_b 3 4 .5,secondary_a 8 7 .6665,secondary_b 6 5 .6665','primary_a primary_b','p. 1 schematic: NP1 1 to 2, NP2 3 to 4, NS1 8 to 7, NS2 6 to 5, dots at 1, 3, 8 and 6; ratio NS : NP 1.333 +-3 %'),
    dict(S['hctsm100308bal']['package'],loc=S['hctsm100308bal']['package']['loc'].replace('p. 2','p. 1')),
    PUSH+' (HCTSM100304FL)','Bourns HCTSM100304FL, toroid, ferrite core, push-pull transformer, 10 mm clearance and creepage','REV. 08/25',mpn='{}-E')
S['hctsm110103hal'] = one('HCTSM110103HAL','bourns/hctsm110103hal',1,'80 6.0 0.18 0.80','magnetizing_inductance_uH:min leakage_inductance_uH:max '+HALVES,
    """isolation_kV|1|5000|.001|Vrms (5000 VAC, 1 mA, 60 s)|~
temperature_max_C|1|//125|1|operating temperature, temperature rise included|~""",dict(AT25,magnetizing_inductance_uH='primary with pins 2 and 3 joined, 100 kHz, 1 V',leakage_inductance_uH='primary, 100 kHz, 0.1 V'),
    wound('primary_a 1 2 .5,primary_b 3 4 .5,secondary_a 8 7 1.5,secondary_b 6 5 1.5','primary_a primary_b','p. 1 schematic: NP1 1 to 2, NP2 3 to 4, NS1 8 to 7, NS2 6 to 5, dots at 1, 3, 8 and 6; ratio NS : NP 3.0 +-3 %'),
    dict(name='SMT-8 (14.6 x 13.5 mm, HCTSM11)',body_mm=[14.6,13.5,10.1],lands_mm=[[p,-8.1,y,2.,1.2] for p,y in zip('1234',(-4.5,-1.5,1.5,4.5))]+[[p,8.1,y,2.,1.2] for p,y in zip('8765',(-5.,-3.,3.,5.))],numbers='14.6 13.5 9.6 14.2 18.2 1.2',
        loc='p. 1 drawing: base 14.6 +0.3/-0.2 x 13.5 +-0.3 mm, height 9.6 +-0.5 mm (body_mm holds the maximum), 19.6 mm over the leads; layout: pads 2 x 1.2 mm, 14.2 mm between the columns, left at a pitch of 3 mm, right 2, 6 and 2 mm'),
    PUSH+' (HCTSM110103HAL)','Bourns HCTSM110103HAL, toroid, ferrite core, push-pull transformer, 11 mm clearance and creepage','REV. 04/26',mpn='{}-E',gaps=dict(isolation_capacitance_pF=OF_SHEET,volt_time_V_us=NO_VT))
S['hctsm151207fal'] = one('HCTSM151207FAL','bourns/hctsm151207fal',1,'400 70 1.5 1.0','magnetizing_inductance_uH:min leakage_inductance_uH:max dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000',
    """isolation_kV|1|7640|.001|Vdc, 1 mA, 2 s, primary to secondary|~
temperature_max_C|1|//125|1|operating temperature|~""",dict(magnetizing_inductance_uH='pins 1 to 3, 100 kHz, 1 V, 0 A DC',leakage_inductance_uH='pins 1 to 3, 100 kHz, 0.1 V, pins 4, 5 and 6 shorted',dcr_primary_mohm='pins 1 to 3',dcr_secondary_mohm='pins 6 to 4'),
    wound('primary_a 1 2 .5,primary_b 2 3 .5,secondary_a 6 5 .2915,secondary_b 5 4 .2915','primary_a primary_b','p. 1 schematic: primary 1 to 3 with the tap 2, secondary 6 to 4 with the tap 5, dots at 1, 2, 6 and 5; ratio (6-4) : (1-3) 0.583 +-5 %'),
    dict(name='SMT-6 (15.9 x 15.0 mm, HCTSM15)',body_mm=[15.9,15.,10.1],lands_mm=rowpads(2.2,1.25,8.7,even(3,4.5),'4 5 6','3 2 1'),numbers='15.9 15.0 9.6 2.2 1.25 4.5 15.2 19.6',
        loc='p. 2 drawing: base 15.9 +0.3/-0.2 x 15.0 +-0.5 mm, height 9.6 +-0.5 mm (body_mm holds the maximum), 21.3 mm over the leads; layout with pin numbers: pads 2.2 x 1.25 mm, pitch 4.5 mm, 15.2 mm between the columns'),
    PUSH+' (HCTSM151207FAL)','Bourns HCTSM151207FAL, toroid, ferrite core, push-pull transformer, 15 mm clearance and creepage','REV. 01/26',mpn='{}-E',gaps=dict(isolation_capacitance_pF=OF_SHEET,volt_time_V_us=NO_VT),
    ambiguities=[('document','isolation_kV','The specification table and the overview say 7640 VDC, the features say 7640 VAC for the same 1 mA and 2 s.','The table: Vdc.')])
S['pfbr45-st'] = one('PFBR45-ST13150S','bourns/pfb',1,'1 1.5 2 215 105 115 30','magnetizing_inductance_uH:typ:1000 leakage_inductance_uH:typ leakage_inductance_uH:max dcr_primary_mohm:max dcr_secondary1_mohm:max dcr_secondary2_mohm:max isolation_capacitance_pF:max',
    """isolation_kV|1|2000|.001|Vrms (2000 Vac, 1 s, 1 mA), pins 1 to 8 with 6 and 7 joined|~
temperature_max_C|1|//125|1|operating temperature, self temperature rise included|~""",dict(AT25,magnetizing_inductance_uH='pins 1 to 4, 100 kHz, 1 V, +35/-30 %, 25 C',leakage_inductance_uH='pins 1 to 4, 100 kHz, 1 V, all secondary pins shorted',
        isolation_capacitance_pF='primary to secondaries, 50 kHz'),
    wound('primary 1 4 2,secondary1 8 6 1,secondary2 7 5 1','primary','p. 1 schematic: primary 1 to 4, secondary 1 from 8 to 6, secondary 2 from 7 to 5, dots at 1, 8 and 7; ratios (1-4) : (8-6) and (1-4) : (7-5) 2 : 1 +-3 %'),
    dict(name='EP13 SMT-8 (14 x 13.9 mm, PFBR45-ST13)',body_mm=[14.,13.9,13.5],lands_mm=[[p,x,6.55,1.3,2.5] for p,x in zip('1234',even(4,2.5))]+[[p,x,-6.55,1.3,2.5] for p,x in zip('8765',even(4,2.5))],numbers='14 13.9 13.5 1.3 15.6 10.6 2.5',
        pins={'2':'not connected in the schematic','3':'not connected in the schematic'},
        loc='p. 2 drawing: 14 x 13.9 mm max, height 13.5 mm max, 15.4 mm max over the leads; layout with pin numbers: pads 1.3 mm wide, pitch 2.5 mm, 15.6 mm over both rows and 10.6 mm between them, so 2.5 mm long'),
    'Flyback transformer of a power-line modem supply, 0.45 W, 15 V, ferrite (PFBR45-ST)','Bourns PFBR45-ST, EP13, ferrite core, transformer for ST8500 power-line modems','REV. 05/22',gaps=dict(volt_time_V_us='The data sheet gives a volt-time product for PFBR45-SP13150S only, and no saturation current.'),
    derive=lambda P:P.update(magnetizing_inductance_tolerance_pct=dict(min=-30,max=35,cond='pins 1 to 4, 100 kHz, 1 V',src='ds',loc='p. 1 specifications')))
S['pfbr45-sp'] = one('PFBR45-SP13150S','bourns/pfb',1,'1.15 1.3 500 350 30 11','magnetizing_inductance_uH:typ:1000 leakage_inductance_uH:max dcr_primary_mohm:max dcr_secondary_mohm:max isolation_capacitance_pF:max volt_time_V_us:max',
    """isolation_kV|1|4500|.001|Vrms (4500 Vac, 1 s, 1 mA), pins 9 to 1 with 2 and 4 joined; 625 Vac between the secondaries|~
temperature_max_C|1|//125|1|operating temperature, self temperature rise included|~""",dict(AT25,magnetizing_inductance_uH='pins 9 to 6, 100 kHz, 1 V, 25 C',leakage_inductance_uH='pins 9 to 6, 100 kHz, 1 V, all secondary pins shorted',
        dcr_secondary_mohm='both secondaries in series, pins 1 to 5 with 2 and 4 joined, 25 C',isolation_capacitance_pF='primary to secondaries, 50 kHz',volt_time_V_us='the sheet does not say minimum or maximum, nor the winding'),
    wound('primary 9 6 2,secondary_a 1 4 1,secondary_b 2 5 1','primary','p. 1 schematic: primary 9 to 6, secondary 1 from 1 to 4, secondary 2 from 2 to 5, dots at 9, 1 and 2; ratios (9-6) : (1-4) and (9-6) : (2-5) 2 : 1 +-3 %. '
        'The primary also has a tap, pin 8, of which the sheet gives no turns'),
    dict(name='EP13 SMT-9 (24.7 x 14.5 mm with the leads, PFBR45-SP13)',nobody='The sheet gives 24.7 +-0.5 mm over the leads x 14.5 mm max and a height of 12.7 mm max, no length of the body without the leads.',lands_mm=[[p,x,11.825,1.2,2.05] for p,x in zip('12345',even(5,2.7))]+[[p,x,-11.825,1.2,2.05] for p,x in zip('9876',even(4,3.5))],numbers='24.7 14.5 12.7 25.7 21.6 10.5 3.5 2.7 1.2',
        pins={'3':'not connected in the schematic','7':'not connected in the schematic','8':'primary tap'},
        loc='p. 2 drawing: 24.7 +-0.5 mm over the leads x 14.5 mm max, height 12.7 mm max; layout: pads 1.2 mm wide, 25.7 mm over both rows and 21.6 mm between them, so 2.05 mm long; five pads at a pitch of 2.7 mm, four at 3.5 mm'),
    'Flyback transformer of a power-line modem supply, reinforced insulation, 0.45 W, 15 V, ferrite (PFBR45-SP)','Bourns PFBR45-SP, EP13, ferrite core, transformer for ST8500 power-line modems','REV. 05/22',tol=30,gaps={})

PULSE = dict(kind='transformer',maker='Pulse',file='lcsc/C6730198',revision='SPM2007_61 (01/20)',page=1,at='p. 1 table',
    cols='volt_time_V_us:max magnetizing_inductance_uH:min leakage_inductance_uH:max dcr_primary_mohm:max:1000 ',
    cond=dict(volt_time_V_us='primary, unipolar drive, to 2200 gauss; twice this for bipolar drive',magnetizing_inductance_uH='primary, 25 C',leakage_inductance_uH='primary, all secondaries shorted',dcr_primary_mohm='25 C',
        dcr_secondary_mohm='25 C',dcr_secondary1_mohm='each secondary, 25 C',dcr_secondary2_mohm='each secondary, 25 C'),gaps=dict(isolation_capacitance_pF=OF_SHEET))
RECT = lambda pads:[[p,x,y,1.52,1.27] for p,x,y in pads]


def pulse(name,cells,two,kv,windings,package):
    S[name.lower()] = dict(PULSE,family=f'Pulse {name}, gate drive transformer',summary=f'Gate drive transformer, from 50 kHz ({name})',table={name:cells},cols=PULSE['cols']+('dcr_secondary1_mohm+dcr_secondary2_mohm' if two else 'dcr_secondary_mohm')+':max:1000',
        rows=f"""isolation_kV|1|{kv[0]}|.001|{kv[1]}, primary to secondary
temperature_max_C|1|//130|1|temperature of the part, ambient plus rise""",windings=windings,package=package)


P0544 = dict(name='SMT (9.02 x 8.64 mm with the leads, Pulse)',nobody='The sheet gives 8.64 mm max over the leads x 9.02 mm max and a height of 7.62 mm max, no length of the body without the leads.',lands_mm=[[p,x,y,1.52,1.27] for p,x,y in (('8',-3.81,-3.49),('6',1.27,-3.49),('5',3.81,-3.49),('1',-3.81,3.49),('3',1.27,3.49),('4',3.81,3.49))],
    loc='p. 3 drawing: 9.02 x 8.64 mm max with the leads, height 7.62 mm max; pad layout with pin numbers: pads 1.52 x 1.27 mm, at 0, 5.08 and 7.62 mm along the row, 5.71 mm between the rows')
P0184 = dict(P0544,lands_mm=[r for r in P0544['lands_mm'] if r[0] not in '36'],loc=P0544['loc']+'; for PA0184NL without the pads 3 and 6')
WIND3 = 'p. {} schematic: primary {} to {}, secondaries {} to {} and {} to {}, dots at {}, {} and {}'
two = lambda page,a,b,c,d,e,f,n=(1,1,1):wound(f'primary {a} {b} {n[0]},secondary1 {c} {d} {n[1]},secondary2 {e} {f} {n[2]}','primary',WIND3.format(page,a,b,c,d,e,f,a,c,e)+'; ratio of the table')
pulse('PA0264NL','12.7 1140 0.65 0.75 0.75',True,(1000,'Vrms'),two(2,1,6,2,5,3,4),dict(name='SMT-6 (8.64 x 6.73 mm with the leads, PA0264)',nobody='The sheet gives 8.64 mm max over the leads x 6.73 mm max and a height of 3.56 mm max, no length of the body without the leads.',lands_mm=rowpads(1.27,1.78,3.43,even(3,2.54),'1 2 3','6 5 4'),
    loc='p. 2 drawing: 8.64 mm max over the leads x 6.73 mm max, height 3.56 mm max; pad layout: pads 1.78 mm high at a pitch of 2.54 mm, 8.13 mm over both columns and 5.59 mm between them, so 1.27 mm wide'))
pulse('P0926NL','23.8 300 0.50 2.00 2.00',True,(1500,'Vdc'),two(2,1,6,2,5,3,4),dict(name='SMT-6 (8.00 x 6.60 mm with the leads, P0926)',nobody='The sheet gives 8.00 mm max over the leads x 6.60 mm max and a height of 5.33 mm max, no length of the body without the leads.',lands_mm=rowpads(1.27,1.27,3.555,even(3,1.85),'1 2 3','6 5 4'),
    loc='p. 2 drawing: 8.00 mm max over the leads x 6.60 mm max, height 5.33 mm max; pad layout with pin numbers: pads 1.27 x 1.27 mm with 0.58 mm between them (pitch 1.85 mm), 8.38 mm over both columns'))
pulse('P0544NL','45.1 3300 0.80 1.25 1.25',True,(1500,'Vdc'),two(3,1,8,3,6,4,5),P0544)
pulse('PA0184NL','27.2 1200 0.50 0.91 0.91',False,(1500,'Vrms'),wound('primary 1 8 1,secondary 4 5 1','primary','p. 3 schematic: primary 1 to 8, secondary 4 to 5, dots at 1 and 4'),P0184)
pulse('PA0297NL','27.2 1200 0.60 0.91 0.46',True,(1500,'Vrms'),two(3,1,8,3,6,4,5,(2,1,1)),P0544)
pulse('PA0510NL','27.2 1200 0.68 0.91 0.380',True,(1500,'Vrms'),two(3,1,8,3,6,4,5,(2.5,1,1)),P0544)
PA0173 = dict(name='SMT-6 (8.64 x 8.38 mm, PA0173)',body_mm=[8.64,8.38,4.06],lands_mm=[[p,x,y,1.27,1.78] for x,ps in ((-4.825,'123'),(4.825,'654')) for p,y in zip(ps,(-3.175,.635,3.175))],
    loc='p. 4 drawing: body 8.64 x 8.38 mm, height 4.06 mm max, 11.68 mm over the leads; pad layout: pads 1.78 mm high, 10.92 mm over both columns and 8.38 mm between them, so 1.27 mm wide; pins 1 and 3 are 6.35 mm apart, 2 and 3 2.54 mm')
pulse('PA0173NL','17.2 980 0.75 0.62 0.88',True,(1500,'Vrms'),two(4,1,6,2,5,3,4),PA0173)
pulse('PA0185NL','17.2 980 0.75 0.88 0.62',False,(1500,'Vrms'),wound('primary 1 3 1,secondary 6 4 1','primary','p. 4 schematic: primary 1 to 3, secondary 6 to 4, dots at 1 and 6'),
    dict(PA0173,pins={'2':'not connected in the schematic','5':'not connected in the schematic'}))
pulse('PA2777NL','9.3 335.2 0.36 0.70 0.70',False,(1500,'Vrms'),wound('primary 1 4 1,secondary 8 7 1','primary','p. 5 schematic: primary 1 to 4, secondary 8 to 7, dots at 1 and 8'),
    dict(name='SMT-8 (7.4 x 6.3 mm with the leads, PA2777)',nobody='The sheet gives 7.4 mm max over the leads x 6.3 mm max and a height of 5.9 mm max, no length of the body without the leads.',lands_mm=[[p,x,3.11,.76,1.52] for p,x in zip('1234',even(4,1.27))]+[[p,x,-3.11,.76,1.52] for p,x in zip('8765',even(4,1.27))],
        pins={p:'not connected in the schematic' for p in '2356'},loc='p. 5 drawing: 7.4 mm max over the leads x 6.3 mm max, height 5.9 mm max; land pattern: pads 0.76 x 1.52 mm, pitch 1.27 mm, rows 6.22 mm apart'))


# transformers that the application notes of flyback controllers and push-pull drivers name


def side_by_side(**pairs):
    """Resistance of each of n equal windings from the printed one of all n in parallel: primary=2 gives primary1, primary2."""
    def derive(P):
        for name,n in pairs.items():
            q = P.pop(f'dcr_{name}_mohm',None)
            for i in range(1,n+1) if q else ():
                P[f'dcr_{name}{i}_mohm'] = dict(max=round(q['max']*n,3),cond='one of the windings that go in parallel, '+q['cond'],src='ds',loc=q['loc'],method='computed',
                    note=f"{n} times the {q['max']:g} mohm of the table, which is with the {n} windings in parallel as the sheet has them connected on the board")
        if 'at_peak' in P:
            P['isat_A'] = P.pop('at_peak')
    return derive


def catalogue(names,use,file,revision,cols,table,windings,package,isolation,limit,cond,**more):
    return dict(dict(kind='transformer',maker='Coilcraft',family=f'Coilcraft {names}, ferrite core, {use}',summary=f'{use[0].upper()+use[1:]}, ferrite ({names})',file='coilcraft/'+file,revision=revision,page=1,cols=cols,table=table,windings=windings,
        package=package,rows=f"isolation_kV|1|{isolation}|.001|Vrms, one minute, primary to secondary\n"+limit,type=dict(isat=ONE),
        cond=dict(dict(leakage_inductance_uH='primary, all secondaries shorted',dcr_primary_mohm='25 C',dcr_secondary_mohm='25 C',dcr_secondary1_mohm='25 C',dcr_secondary2_mohm='25 C',isat_A='DC in the primary, 30 % inductance drop'),**cond),
        gaps=dict(isolation_capacitance_pF=OF_SHEET),tol=10),**more)


HOT125 = 'temperature_max_C|1|//125|1|part temperature, ambient plus temperature rise'
AMBIENT = 'temperature_max_C|1|//{}|1|ambient temperature; no limit of the part itself is given'
FLY = 'flyback transformer for controllers without optocoupler'
YA8 = dict(name='SMT-8 (9.3 x 10.2 mm with the leads, YA8779)',nobody='The sheet gives 9.3 mm max over the leads x 10.2 mm max and a height of 10.6 mm max, no length of the body without the leads.',lands_mm=rowpads(1.9,1.6,4.05,even(4,2.49),'1 2 3 4','8 7 6 5'),pins={'2':'not connected in the schematic','3':'not connected in the schematic'},
    loc='p. 2 drawing: 9.3 mm max over the leads x 10.2 mm max, height 10.6 mm max; land pattern: pads 1.9 x 1.60 mm, 6.2 mm between the columns, pitch 2.49 mm; pins as in the view from above')
YA8_COND = dict(magnetizing_inductance_uH='primary, 300 kHz, 0.1 Vrms, 0 Adc, 25 C',magnetizing_inductance_at_2A_uH='primary, 300 kHz, 0.1 Vrms, 2 Adc',at_peak='DC in the primary at which the inductance of magnetizing_inductance_at_2A_uH is guaranteed')
S['ya8779'] = catalogue('YA8779',FLY+' (LM5180, LT830x)','ya8779','Document 1508-1 Revised 06/14/22','magnetizing_inductance_uH:typ magnetizing_inductance_at_2A_uH:min dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 leakage_inductance_uH:max turns at_peak:min',
    {'YA8779-BLD':'30 24 0.140 0.013 0.380 0.330 2'},lambda part,t:wound(f'primary 4 1 1,secondary1 8 6 {t[0]},secondary2 7 5 {t[0]}','primary','p. 2 schematic YA8779: primary 4 to 1, secondaries 8 to 6 and 7 to 5, dots at 4, 8 and 7',parallel='secondary1 secondary2'),
    YA8,1500,HOT125,YA8_COND,derive=side_by_side(secondary=2),drop=20)
S['ya8916'] = dict(S['ya8779'],family=S['ya8779']['family'].replace('YA8779','YA8916 and YA8864'),summary=S['ya8779']['summary'].replace('YA8779','YA8916, YA8864, two outputs'),drop=10,
    cols='magnetizing_inductance_uH:typ magnetizing_inductance_at_2A_uH:min dcr_primary_mohm:max:1000 dcr_secondary1_mohm:max:1000 dcr_secondary2_mohm:max:1000 leakage_inductance_uH:max turns turns at_peak:min',
    table={'YA8916-BLD':'30 27 0.360 0.695 0.392 0.565 1 0.52 2','YA8864-BLD':'30 27 0.180 0.680 0.180 0.295 1.5 0.40 2'},
    windings=lambda part,t:wound(f'primary 4 1 1,secondary1 8 7 {t[0]},secondary2 6 5 {t[1]}','primary',f'p. 2 schematic {part[:6]}: primary 4 to 1, secondaries 8 to 7 and 6 to 5, dots at 4, 8 and 6'))
S['ua825x'] = catalogue('UA825x','push-pull transformer for the SN6501 and SN6505B, center-tapped windings','ua825x','Document 1610-1 Revised 09/30/24',
    '- magnetizing_inductance_uH:min leakage_inductance_uH:max dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 turns volt_time_V_us:max',
    {f'UA825{n}-AED':v for n,v in ((1,'3.3 1050 0.35 0.306 0.334 1.13 10.4'),(2,'5.0 900 0.35 0.320 0.360 1.076 11.5'),(3,'3.3 900 1.2 0.320 0.550 1.693 11.5'),(4,'3.3 900 1.0 0.320 0.440 1.308 11.5'),(5,'3.3 900 1.7 0.320 0.670 2.0 11.5'))},
    lambda part,t:wound(f'primary_a 1 2 .5,primary_b 2 3 .5,secondary_a 6 5 {t[0]/2:g},secondary_b 5 4 {t[0]/2:g}','primary_a primary_b','p. 1 schematic: primary 1 to 3 with tap 2, secondary 6 to 4 with tap 5, dots at 1, 2, 6 and 5'),
    dict(name='SMT-6 (10.0 x 6.8 mm with the leads, UA825x)',nobody='The sheet gives 10.0 mm max over the leads x 6.8 mm max and a height of 4.3 mm max, no length of the body without the leads.',lands_mm=rowpads(1.125,.96,4.5625,even(3,2.54),'1 2 3','6 5 4'),
        loc='p. 1 drawing: 10.0 mm max over the leads x 6.8 mm max, height 4.3 mm max; land pattern: 10.25 mm over all, 8.0 mm between the columns, pads 0.96 mm high, pitch 2.54 mm; pin 1 at the dot, the others as in the schematic, counted round the body'),
    2500,'temperature_max_C|1|//165|1|part temperature, ambient plus temperature rise',dict(magnetizing_inductance_uH='primary, pins 1 to 3, 10 kHz, 0.05 Vrms, 0 Adc, 25 C',leakage_inductance_uH='pins 1 to 3, 100 kHz, 0.1 Vrms, secondary pins shorted',
        dcr_primary_mohm='pins 1 to 3, 25 C',dcr_secondary_mohm='pins 6 to 4, 25 C',volt_time_V_us='primary, pins 1 to 3; the sheet does not say minimum or maximum'),tol=None)
YA917 = dict(name='SMT-10 (17.7 x 13.7 mm with the leads, YA917x)',nobody='The sheet gives 17.7 mm max over the leads x 13.7 mm max and a height of 12.7 mm max, no length of the body without the leads.',lands_mm=rowpads(1.55,1.27,8.27,even(5,2.5),'1 2 3 4 5','10 9 8 7 6'),
    loc='p. 2 drawing: 17.7 mm max over the leads x 13.7 mm max, height 12.7 mm max; land pattern: pads 1.55 x 1.27 mm, 14.99 mm between the columns, pitch 2.50 mm; pins as in the view from above')
UNPLUGGED = lambda pins:{p:'not connected in the schematic' for p in pins.split()}
JOINED = 'The two primary windings go in parallel on the board; the sheet does not say so of the resistance, which is read as that of the pair.'
for key,parts,sec,joined,idle in (('ya9171',{'YA9171-CED':'1.5 24 0.009 0.014 0.082 1.00','YA9174-CED':'8.5 10 0.036 0.012 0.277 0.38'},'secondary1 10 7 {0},secondary2 9 6 {0}',dict(primary=2,secondary=2),'3 8'),
        ('ya9172',{'YA9172-CED':'1.5 24 0.009 0.062 0.068 2.28','YA9173-CED':'1.5 24 0.009 0.193 0.092 4.43','YA9175-CED':'8.5 10 0.036 0.053 0.300 0.92','YA9176-CED':'8.5 10 0.036 0.158 0.197 1.77'},'secondary 9 7 {0}',dict(primary=2),'3 6 8 10')):
    S[key] = catalogue('YA917x',FLY+', 24 W','ya917x','Document 1532 Revised 06/14/22','magnetizing_inductance_uH:typ primary_current_A:max dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 leakage_inductance_uH:max turns',parts,
        lambda part,t,sec=sec:wound('primary1 1 4 1,primary2 2 5 1,'+sec.format(t[0]),'primary1','p. 1 schematic: primaries 1 to 4 and 2 to 5, '+' and '.join(' to '.join(r.split()[1:3]) for r in sec.split(','))+' for the secondary, dots at the first pin of each',parallel='primary1 primary2'+(',secondary1 secondary2' if 'secondary2' in sec else '')),
        dict(YA917,pins=UNPLUGGED(idle)),1500,HOT125,dict(magnetizing_inductance_uH='primary, 100 kHz, 0.1 Vrms, 0 Adc, 25 C',primary_current_A='called Isat by the sheet, which does not say at what inductance drop'),derive=side_by_side(**joined),notes=[JOINED],
        gaps=dict(isolation_capacitance_pF=OF_SHEET,volt_time_V_us='The sheet gives no volt-time product, and its saturation current without the inductance drop it stands for: primary_current_A.'))
YA912 = dict(name='SMT-8 (13.21 x 10.92 mm with the leads, YA912x)',nobody='The sheet gives 13.21 mm max over the leads x 10.92 mm max and a height of 10.0 mm max, no length of the body without the leads.',lands_mm=rowpads(2.03,1.27,5.715,even(4,2.5),'1 2 3 4','8 7 6 5'),
    loc='p. 2 drawing: 13.21 mm max over the leads x 10.92 mm max, height 10.0 mm max; land pattern: pads 2.03 x 1.27 mm, 9.40 mm between the columns, 13.46 mm over all, pitch 2.50 mm; pins as in the view from above')
for key,parts,sec,joined,idle in (('ya9123',{'YA9123-BED':'8 5.9 0.025 0.024 0.124 0.751','YA9126-BED':'40 2.3 0.095 0.020 0.460 0.313'},'secondary1 8 6 {0},secondary2 7 5 {0}',dict(primary=2,secondary=2),''),
        ('ya9124',{'YA9124-BED':'8 5.9 0.025 0.125 0.124 1.625','YA9125-BED':'8 5.9 0.025 0.306 0.100 3.125','YA9127-BED':'40 2.3 0.095 0.090 0.353 0.750','YA9128-BED':'40 2.3 0.095 0.260 0.350 1.375'},'secondary 8 5 {0}',dict(primary=2),'6 7')):
    S[key] = catalogue('YA912x',FLY+', 6 W','ya912x','Document 1594-1 Revised 06/14/22','magnetizing_inductance_uH:typ isat_A:typ dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 leakage_inductance_uH:max turns',parts,
        lambda part,t,sec=sec:wound('primary1 1 3 1,primary2 2 4 1,'+sec.format(t[0]),'primary1','p. 1 schematic: primaries 1 to 3 and 2 to 4, '+' and '.join(' to '.join(r.split()[1:3]) for r in sec.split(','))+' for the secondary, dots at the first pin of each',parallel='primary1 primary2'+(',secondary1 secondary2' if 'secondary2' in sec else '')),
        dict(YA912,pins=UNPLUGGED(idle)),1500,HOT125,dict(magnetizing_inductance_uH='primary, 150 kHz, 0.1 Vrms, 0 Adc, 25 C'),derive=side_by_side(**joined),notes=[JOINED],drop=30)
S['zc14xx'] = catalogue('ZC14xx and ZC16xx',FLY+' (MAX17690)','zc14xx','Document 1748 Revised 06/28/23','magnetizing_inductance_uH:typ - isat_A:typ dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 leakage_inductance_uH:max turns',
    {'ZC1493-AED':'16.45 125 2.4 0.077 0.026 0.296 0.419','ZC1495-AED':'16.45 125 2.4 0.088 0.177 0.24 1','ZC1610-AED':'16.45 150 2.4 0.088 0.500 0.24 1.75','ZC1494-AED':'65.78 130 1.5 0.396 0.036 1.2 0.218',
     'ZC1496-AED':'65.78 130 1.5 0.396 0.178 1.2 0.502','ZC1658-AED':'65.80 150 1.5 0.396 0.570 1.2 0.857'},
    lambda part,t:wound(f'primary1 4 2 1,primary2 3 1 1,secondary 8 5 {t[0]:g}','primary1','p. 1 schematic: primaries 4 to 2 and 3 to 1, secondary 8 to 5, dots at 4, 3 and 8',parallel='primary1 primary2'),
    dict(S['da2303']['package'],name='SMT-8 (10.30 x 8.1 mm, ZC14xx)',pins=UNPLUGGED('6 7'),
        loc='p. 2 drawing: 10.30 mm max x 8.1 +-0.1 mm, height 5.97 mm max, 12.07 mm max over the leads; land pattern: pads 1.70 x 1.60 mm, pitch 2.00 mm, 9.10 mm between the columns, pin 1 at top left'),
    1500,'temperature_max_C|1|//125|1|part temperature, temperature rise included',dict(magnetizing_inductance_uH='primary, 125 to 150 kHz as the table lists for each part, 0.1 Vrms, 0 Adc, 25 C'),derive=side_by_side(primary=2),notes=[JOINED],drop=30)
DA = {'DA2032-AL':((21.97,17.2,8.89),(3.43,1.79,10.155),2.5,'16.88'),'DA2033-AL':((24.13,18.,9.78),(3.3,1.79,11.15),2.54,'19.0'),'DA2034-AL':((30.,20.57,11.43),(3.3,1.27,13.46),3.,'23.62')}


def da203(part):
    body,pads,pitch,gap = DA[part]
    return dict(name=f'SMT-12 ({body[0]:g} x {body[1]:g} mm with the leads, {part})',nobody=f'The sheet gives {body[0]:g} mm max over the leads x {body[1]:g} mm max and a height of {body[2]:g} mm max, no length of the body without the leads.',lands_mm=rowpads(*pads,even(6,pitch),'1 2 3 4 5 6','12 11 10 9 8 7'),pins=UNPLUGGED('2 11'),
        loc=f'p. 2 drawing {part}: {body[0]:g} mm max over the leads x {body[1]:g} mm max, height {body[2]:g} mm max; land pattern: pads {pads[0]:g} x {pads[1]:g} mm, {gap} mm between the columns, pitch {pitch:g} mm; pins as in the view from above')


S['da2032'] = catalogue('DA203x','flyback transformer for capacitor chargers (LT3750, LT3751)','da2032','Document 510-1 Revised 03/07/25',
    'magnetizing_inductance_uH:typ magnetizing_inductance_at_isat_uH:min dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 leakage_inductance_uH:max isat_A:min isolation_capacitance_pF:typ turns',
    {'DA2032-AL':'10.0 9.0 0.013 1.60 0.150 3.0 67 10','DA2033-AL':'10.0 9.0 0.015 1.10 0.144 5.0 76 10','DA2034-AL':'10.0 9.0 0.018 1.75 0.250 10.0 128 10'},
    lambda part,t:wound('primary1 10 3 1,primary2 9 4 1,primary3 8 5 1,primary4 7 6 1,secondary 1 12 10','primary1','p. 1 schematic: primaries 10 to 3, 9 to 4, 8 to 5 and 7 to 6, secondary 1 to 12, dots at 10, 9, 8, 7 and 1',parallel='primary1 primary2 primary3 primary4'),
    da203,1500,AMBIENT.format(125),dict(magnetizing_inductance_uH='primary, 100 kHz, 0.1 Vrms, 0 Adc, 25 C',magnetizing_inductance_at_isat_uH='primary, at the peak current Ipk (isat_A)',
        isat_A='Ipk of the primary at the least input voltage; the inductance there is at least 90 % of the value without current',isolation_capacitance_pF='pin 3 to pin 1 with all other pins shorted, 100 kHz, 0.1 Vrms'),
    mpn='{}D',derive=side_by_side(primary=4),drop=10,gaps={},notes=['The isolation to the core is 750 Vrms (p. 1).'])
S['na6223'] = catalogue('NA6223','flyback transformer for PoE, 10 W (TPS23753A), with bias and gate windings','na6223','Document 1139 Revised 12/02/20',
    'magnetizing_inductance_uH:typ magnetizing_inductance_at_isat_uH:min dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 dcr_bias_mohm:max:1000 dcr_sync_mohm:max:1000 leakage_inductance_uH:max turns turns turns isat_A:min',
    {'NA6223-AL':'180 162 0.330 0.0135 0.230 0.190 1.20 0.167 0.361 0.167 1.1'},
    lambda part,t:wound(f'primary 2 1 1,secondary 10 7 {t[0]},bias 3 4 {t[1]},sync 7 6 {t[2]}','primary','p. 1 schematic: primary 2 to 1 (two windings joined at 5), secondary 10 to 7, bias 3 to 4, synchronous-rectifier winding 7 to 6, dots at 2, 5, 10, 3 and 7'),
    dict(name='SMT-10 (13.46 x 13.00 mm, NA6223)',body_mm=[13.46,13.,12.7],lands_mm=rowpads(2.03,1.27,8.51,even(5,2.5),'5 4 3 2 1','6 7 8 9 10'),
        pins={'5':'primary tap, joins the windings W1B and W1A; the sheet does not say how the turns divide','7':'secondary end, sync start (dot)','8':'not connected in the schematic','9':'not connected in the schematic'},
        loc='p. 1 drawing: body 13.46 mm max x 13.00 mm, 17.75 mm max over the leads, height 12.70 mm max; land pattern: pads 2.03 x 1.27 mm, 14.99 mm between the columns, pitch 2.50 mm, pin 1 at bottom left; pins as in the view from above'),
    1500,AMBIENT.format(85),dict(magnetizing_inductance_uH='primary, 1 kHz, 0.5 Vrms, 0 Adc, 25 C',magnetizing_inductance_at_isat_uH='primary, at the peak current Ipk (isat_A)',dcr_primary_mohm='pins 1 to 2, 25 C',dcr_bias_mohm='25 C',dcr_sync_mohm='25 C',
        leakage_inductance_uH='pins 1 to 2, all other windings shorted',isat_A='peak current of the primary at the least input voltage; the inductance there is at least 90 % of the value without current'),mpn='{}D',drop=10)
S['na6223']['rows'] = S['na6223']['rows'].replace('Vrms, one minute, primary to secondary','Vrms, primary and bias to secondary and sync; no time is given')
S['ja4635'] = catalogue('JA4635 and KA4823','flyback transformer for a grid-connected solar microinverter (AN1338)','ja4635','Document 901 Revised 11/18/21',
    'magnetizing_inductance_uH:typ dcr_primary_mohm:max:1000 dcr_secondary_mohm:max:1000 srf_MHz:typ:.001 leakage_inductance_uH:max turns isat_A:typ',{'JA4635-AL':'28 0.008 0.106 640 0.138 6 10.5','KA4823-CL':'28 0.008 0.472 360 0.115 12 10.5'},
    lambda part,t:wound(f'primary 1 10 1,secondary1 9 4 {t[0]:g},secondary2 7 6 {t[0]:g}','primary','p. 1 schematic: primary 1, 2, 3 to 10, 11, 12, secondaries 9 to 4 and 7 to 6, dots at 1, 9 and 7'),
    dict(name='THT-10 (45.72 x 45.72 mm, JA4635)',body_mm=[45.72,45.72,30.48],nolands='Through-hole part, pins of 0.60 mm square in holes of 1.20 mm; the board layout is drawn on a 2.54 mm grid turned by 45 degrees, without dimensions.',
        pins={'2':'primary start, to be joined with 1','3':'primary start, to be joined with 1','11':'primary end, to be joined with 10','12':'primary end, to be joined with 10'},loc='p. 1 drawing: 45.72 x 45.72 mm max, height 30.48 mm max'),
    3000,AMBIENT.format(85),dict(magnetizing_inductance_uH='primary, 150 kHz, 0.1 Vrms, 0 Adc, 25 C',srf_MHz='typical',isat_A='DC in the primary, 10 % inductance drop, typical',leakage_inductance_uH='the three windings of the primary in parallel, secondaries shorted'),
    derive=side_by_side(secondary=2),drop=10)


# ---------------------------------------------------------------- common-mode chokes

HERE = 'The data sheet has no figure of it.'
NO_LEAK = 'The data sheet gives no leakage (stray) inductance.'
MODES = ('common_mode_impedance_vs_frequency','differential_mode_impedance_vs_frequency')
SAID = 'each winding, 25 C'
WHERE_DCR = 'The table gives the DC resistance without saying of what; read as that of each winding, an assumption.'
A14 = lambda page,how='':pair('1 4','2 3',f'p. {page} schematic: N1 between 1 and 4, N2 between 2 and 3, dots at 1 and 2{how}',names=('n1','n2'))
A12 = lambda page,how='':pair('1 2','4 3',f'p. {page} schematic: N1 between 1 and 2, N2 between 4 and 3, dots at 1 and 4{how}',names=('n1','n2'))
Z100,LCM,DCR,AMP = 'common_mode_impedance_100MHz_ohm','common_mode_inductance_uH','dcr_mohm','rated_current_A'


def choke(maker,series,use,file,revision,cols,windings,package,rows,cond,page=1,curves=None,gaps=(),**more):
    """cond: those of the current and of what the table lists; the DC resistance is always that of each winding."""
    why = dict(gaps)
    if not curves:
        for m in MODES:
            why.setdefault(m,HERE)
    s = dict(kind='common_mode_choke',maker=maker,family=f'{maker} {series}, {use}',summary=f'Common-mode choke, two equal windings, {use} ({series})',file=file,revision=revision,page=page,
        cols=cols,windings=windings,package=package,rows=rows,cond={DCR:SAID,**cond},gaps=why,**({'curves':curves} if curves else {}))
    s.update(more)
    return s


def bourns_cm(series,revision,cols,windings,body,lands,loc,volts,hipot,tmax,cond,use='wire-wound, ferrite core',code=None,part=None,curves=None,tmin=-40,**more):
    rows = f"rated_V|1|//{volts}|1|Vdc|~\ntemperature_max_C|1|//{tmax}|1|operating temperature, temperature rise included|~\nambient_temperature_C|1|{tmin}//{tmax}|1|operating range, temperature rise included|~"
    gaps = more.pop('gaps',{})
    if hipot:
        rows += f"\nisolation_kV|1|{hipot[0]}|.001|{hipot[1]}, withstanding voltage|~"
    else:
        gaps['isolation_kV'] = 'The data sheet gives an insulation resistance but no withstanding voltage.'
    package = dict(name=f'{code or series[3:7]} ({body[0]:g} x {body[1]:g} mm, {series})',body_mm=list(body),loc=loc,**(dict(nolands=lands) if isinstance(lands,str) else dict(lands_mm=lands)))
    package.update(more.pop('package',{}))
    return choke('Bourns',series,use,'bourns/'+series.lower(),revision,cols,windings,package,rows,cond,curves=curves,part=part or rf'{series}-\w{{3,4}}$',notes=more.pop('notes',[WHERE_DCR]),
        gaps={'leakage_inductance_uH':NO_LEAK,**gaps},**more)


def drawn(page,**k):
    """The figure under the part number, on the page or on the first of several {page: numbers} that names it."""
    def of(part):
        p = page if isinstance(page,int) else next(q for q,names in page.items() if any(n in part for n in names.split()))
        return dict(page=p,title=part.split('-')[-1],**k)
    return of


ZTYP = dict([(Z100,'100 MHz, 25 C')])
S['srf0504'] = bourns_cm('SRF0504','REV. 01/17','common_mode_inductance_uH:typ common_mode_impedance_100MHz_ohm:typ ztol dcr_mohm:max rated_current_A:max:.001',A12(1),(5.,5.,4.8),
    four(1.6,2.3,1.2,1.65,'4 3 2 1'),'p. 1 drawing: body 5.00 +-0.2 x 4.80 +-0.2 mm (3.50 +-0.2 mm for -402Y), nominal in body_mm, height 4.8 mm max for -191Y and -351Y, 4.7 mm max for the others; land pattern: pads 1.60 x 2.30 mm, 0.80 mm and 1.00 mm between them; pins numbered in the view from below',
    50,('125','Vdc'),125,{LCM:'each winding, 100 kHz, 0.1 V, reference value',Z100:'100 MHz, 20 C',AMP:'20 C rise'},part=r'SRF0504-\d{3}Y',fix=((r'%',''),),notes=[],
    curves=drawn({2:'191Y 351Y 102Y 152Y',3:'302Y 402Y'},only='common'),gaps={MODES[1]:'The sheet draws one curve for each part, the common-mode impedance.'})
for n,(sel,volts,pg) in enumerate((('121|251|501|102','1000','1000 Vrms for 120 to 1000 uH'),('202|302|402|472|502','300','300 Vrms for 2000 to 5000 uH'))):
    S['srf1006'+'ab'[n]] = bourns_cm('SRF1006','REV. 05/26','common_mode_inductance_uH:typ tol dcr_mohm:max:1000 - rated_current_A:max',A12(1),(10.,8.7,6.5),four(2.7,2.7,3.81,3.11,'4 3 2 1'),
        'p. 1 drawing: body 10.00 +-0.30 x 8.70 +-0.30 mm (nominal in body_mm), height 6.50 mm max; land pattern: pads 2.70 x 2.70 mm, 10.32 x 8.92 mm over all',50,(volts,'Vrms, one minute'),105,{LCM:'each winding, 25 C',AMP:'DC'},
        part=rf'SRF1006-(?:{sel})Y$',gaps={m:'The sheet draws it on p. 2 for all parts together, in curves without colour that are not digitized.' for m in MODES})
S['srf0905'] = bourns_cm('SRF0905','REV. 04/21','common_mode_inductance_uH:typ tol dcr_mohm:max:1000 - rated_current_A:max',A14(1),(9.2,6.,5.3),four(2.,1.2,3.75,1.27,'1 4 3 2'),
    'p. 1 drawing: body 9.20 x 6.00 mm, height 5.00 +-0.30 mm (body_mm holds the maximum); land pattern: pads 2.0 x 1.2 mm, 9.5 mm over all, pitch 2.54 mm; pins numbered in the view from below',
    80,('500','Vrms, 60 Hz, 3 s'),105,{LCM:'each winding, 25 C',AMP:'DC, 45 C rise'})
S['srf1206a'] = bourns_cm('SRF1206A','REV. 07/25','common_mode_impedance_100MHz_ohm:min common_mode_impedance_100MHz_ohm:typ common_mode_inductance_uH:typ dcr_mohm:max rated_current_A:max',A14(2),(12.,11.,6.),
    four(3.2,2.7,5.4,2.6,'1 4 3 2'),'p. 1 drawing: body 12.00 +-0.3 x 11.00 +-0.3 mm (nominal in body_mm), height 6.00 mm max; land pattern: pads 3.20 x 2.70 mm, 14.00 mm over all, 7.60 mm between, pitch 5.20 mm',
    80,('500','Vrms, one second'),125,{**ZTYP,LCM:'each winding, reference value',AMP:'DC'},use='shielded, ferrite, for power lines',curves=drawn(2,y=(.1,10000)))
S['srf7035a'] = bourns_cm('SRF7035A','10/21','common_mode_impedance_100MHz_ohm:min common_mode_impedance_100MHz_ohm:typ common_mode_inductance_uH:typ dcr_mohm:max rated_current_A:max',A14(1),(7.,6.,3.5),
    four(2.5,1.3,3.25,1.7,'1 4 3 2'),'p. 1 drawing: body 7.00 +-0.2 x 6.00 +-0.2 mm (nominal in body_mm), height 3.50 mm max; land pattern: 9.00 mm over all, 4.00 mm between the columns, 4.70 mm over the rows, pads 1.30 mm high',
    80,('500','Vrms, one second'),125,{**ZTYP,LCM:'each winding, reference value',AMP:'DC, 40 C rise'},use='shielded, ferrite, for power lines',curves=drawn({2:'301Y 701Y 102Y 132Y',3:'302Y'}))
S['srf9045a'] = bourns_cm('SRF9045A','REV. 05/23','common_mode_impedance_100MHz_ohm:min common_mode_impedance_100MHz_ohm:typ common_mode_inductance_uH:typ dcr_mohm:max rated_current_A:max',A14(1),(9.,7.,4.5),
    four(2.5,1.5,4.25,1.75,'1 4 3 2'),'p. 1 drawing: body 9.00 +-0.2 x 7.00 +-0.2 mm (nominal in body_mm), height 4.50 mm max; land pattern: 11.00 mm over all, 6.00 mm between the columns, pitch 3.50 mm, pads 1.50 mm high',
    80,('500','Vrms, one second'),125,{**ZTYP,LCM:'each winding, reference value',AMP:'DC, 40 C rise'},use='shielded, ferrite, for power lines',curves=lambda part:dict(page=2,index=0))
S['srf0602'] = bourns_cm('SRF0602','REV. 06/13','common_mode_inductance_uH:typ tol leakage_inductance_uH:max dcr_mohm:max:1000 rated_current_A:max:.001',A14(1),(6.5,3.6,1.8),four(1.5,1.,2.55,1.25,'1 4 3 2'),
    'p. 1 drawing: 6.50 mm max over the leads x 3.60 mm, height 1.65 +-0.15 mm (body_mm holds the maximum); land pattern: pads 1.5 x 1.0 mm, 6.6 mm over all, pitch 2.5 mm',
    50,('250','Vrms, one minute'),105,{LCM:'each winding',AMP:'DC','leakage_inductance_uH':'maximum of the table'},
    gaps={MODES[0]:'The sheet draws it on p. 2 for all parts together, in black curves that cross each other; not digitized.',MODES[1]:'The sheet draws the common-mode impedance only.'})
CHIP = 'wire-wound chip, ferrite'
for k,rev,cols,order,pads,dcr in (('SRF2012A','REV. 08/20','common_mode_impedance_100MHz_ohm:typ ztol - dcr_mohm:max:1000 rated_current_A:max:.001','1 2 3 4','',''),
        ('SRF2012AA','REV. 11/26','common_mode_impedance_100MHz_ohm:typ ztol dcr_mohm:typ:1000 dcr_mohm:max:1000 rated_current_A:max:.001','4 3 2 1','','')):
    S[k.lower()] = bourns_cm(k,rev,cols,A12(1),(2.,1.2,1.4),four(.75,.4,.925,.425,order),
        'p. 1 drawing: 2.0 +-0.2 x 1.2 +-0.2 mm, height 1.2 +-0.2 mm (body_mm holds the maximum); land pattern with pin numbers: 2.6 mm over all, 1.1 mm between the columns, 1.25 mm over the rows, 0.45 mm between them',
        100,('250','Vdc, 3 s' if k=='SRF2012A' else 'Vdc'),125,{Z100:'100 MHz'+(', 1 V' if k=='SRF2012AA' else ''),AMP:'20 C rise'},use=CHIP+', for USB 2.0 and display lines',code='0805',tmin=-55,fix=((r'%',''),),
        part=rf'{k[:7]}{"" if k=="SRF2012A" else "A"}-\d{{3}}YA$',also=('900YA','121YA'),
        curves=drawn({2:'300YA 670YA 900YA 121YA 161YA 181YA 201YA 221YA',3:'261YA 301YA 361YA 371YA 501YA 671YA 901YA'}))
S['srf2012a']['notes'] = [WHERE_DCR,'The sheet names the series SRF2012A and prints the order codes as SRF2012-201YA; SRF2012A-201YA is a part of the series SRF2012AA, qualified to AEC-Q200.']
S['srf2012a']['ambiguities'] = [('figure','','The land pattern numbers the pads as the view of the part from below does (1 at the top left), which cannot both be the view from above.',
    'The numbers of the land pattern. The other reading only exchanges the two equal windings.')]
S['srf3216a'] = bourns_cm('SRF3216A','REV. 06/24','common_mode_impedance_100MHz_ohm:typ ztol dcr_mohm:typ:1000 dcr_mohm:max:1000 rated_current_A:max:.001',A12(1),(3.2,1.6,2.2),four(.9,.6,1.4,.5,'4 3 2 1'),
    'p. 1 drawing: 3.2 x 1.6 mm, height 2.0 +-0.2 mm (body_mm holds the maximum); land pattern with pin numbers: 3.7 mm over all, 1.9 mm between the columns, 1.6 mm over the rows, 0.4 mm between them',
    100,('250','Vdc'),125,{Z100:'100 MHz',AMP:'20 C rise'},use=CHIP+', for data and power lines',code='1206',tmin=-55,
    curves=lambda part:dict(drawn({2:'900Y 121Y 161Y 221Y 261Y 361Y',3:'601Y 102Y 222Y'})(part),**(dict(near=150,cond='typical; the straight part below 100 MHz was not read') if '161Y' in part else {})))
S['srf4532'] = bourns_cm('SRF4532','REV. 02/20','common_mode_inductance_uH:typ - - - common_mode_impedance_10MHz_ohm:min common_mode_impedance_10MHz_ohm:typ dcr_mohm:max:1000 rated_current_A:max:.001',A12(1),(4.5,3.2,3.),
    'The land pattern has four pads with cut corners, 5.2 x 3.6 mm over all; rectangles do not describe them.','p. 1 drawing: 4.5 x 3.2 mm, height 2.8 +-0.2 mm (body_mm holds the maximum)',
    50,('125','Vdc'),125,{LCM:'each winding','common_mode_impedance_10MHz_ohm':'10 MHz',AMP:'DC'},use=CHIP,code='1812',tol=(-30,50),part=r'SRF4532-\w{4}Y?$|SRF4532-\d{3}Y$',curves=drawn(2))
S['srf4530a'] = bourns_cm('SRF4530A','08/24','common_mode_inductance_uH:typ - - - leakage_inductance_uH:typ common_mode_impedance_10MHz_ohm:min:1000 common_mode_impedance_10MHz_ohm:typ:1000 dcr_mohm:max:1000 rated_current_A:max',A14(1),(4.5,3.2,3.),four(1.45,.9,2.225,1.25,'1 4 3 2'),
    'p. 1 drawing: 4.5 x 3.2 x 3.00 mm max; land pattern: 5.90 mm over all, 3.00 mm between the columns, 3.40 mm over the rows, 1.60 mm between them; pins numbered in the view from below',
    50,None,150,{LCM:'each winding, 100 kHz, 0.1 V','leakage_inductance_uH':'100 kHz, 0.1 V','common_mode_impedance_10MHz_ohm':'10 MHz',AMP:'DC, 40 C rise'},use=CHIP+', for CAN bus',code='1812',tmin=-55,tol=(-30,50),fix=((r'\(\.\d+\)',''),),curves=drawn(2))
FD = {LCM:'each winding, 100 kHz, 0.1 V','leakage_inductance_uH':'100 kHz, 0.1 V','isolation_capacitance_pF':'between pins 1 and 4, the starts of the two windings, 100 kHz, 0.1 V','common_mode_impedance_10MHz_ohm':'10 MHz'}
CHIP1210 = lambda body,gap,h:(body,four(.65,h,1.525,round((2.8-h)/2,3),'4 3 2 1'),
    f'p. 1 drawing: {body[0]:g} +-0.2 x 2.5 +-0.2 mm, height 2.5 mm max; land pattern: 3.7 mm over all, 2.4 mm between the columns, 2.8 mm over the rows, {gap} mm between them; pins numbered in the view from below')
for k,rev,cols,body,h,gap,tmax,tmin,rise,tol,use in (
        ('SRF3225TAC','REV. 07/25','LCM:typ - - - leakage_inductance_uH:max dcr_mohm:max:1000 rated_current_A:max isolation_capacitance_pF:typ isolation_capacitance_pF:max Z10:typ Z10:min',3.2,.8,1.2,150,-55,20,(-30,50),'CAN FD bus'),
        ('SRF3225TAFD','06/21','LCM:typ - - - leakage_inductance_uH:typ leakage_inductance_uH:max dcr_mohm:max:1000 rated_current_A:max isolation_capacitance_pF:typ isolation_capacitance_pF:max Z10:typ Z10:min',3.3,1.1,.6,125,-40,40,(-30,50),'CAN FD bus'),
        ('SRF3225TABM','06/21','LCM:typ - leakage_inductance_uH:typ dcr_mohm:max:1000 rated_current_A:typ:.001 isolation_capacitance_pF:max Z10:typ Z10:min',3.3,1.1,.6,125,-40,40,(-10,30),'100Base-T1 Ethernet')):
    b,l,where = CHIP1210((body,2.5,2.5),gap,h)
    S[k.lower()] = bourns_cm(k,rev,cols.replace('LCM',LCM).replace('Z10','common_mode_impedance_10MHz_ohm'),A12(1),b,l,where,80,None,tmax,{**FD,AMP:f'DC, {rise} C rise'},use=CHIP+', for '+use,code='1210',tmin=tmin,tol=tol,
        curves=drawn(2) if k=='SRF3225TAC' else lambda part:dict(page=2,index=0))


def coilcraft_cm(series,file,revision,part,cols,windings,package,volts,rows,cond,use,**more):
    rows = f"isolation_kV|1|{volts}|.001|Vrms, one minute, winding to winding\n"+rows
    return choke('Coilcraft',series,use,'coilcraft/'+file,revision,cols,windings,package,rows,cond,part=part,
        gaps={'rated_V':'The data sheet rates the isolation between the windings but no working voltage.','leakage_inductance_uH':NO_LEAK,**more.pop('gaps',{})},**more)


def beside(page,index,x,y,shown,scale=1,**k):
    """Several parts in one figure, `shown` from the lowest common-mode curve to the highest; None for the others."""
    return lambda part:next((dict(page=page,index=index,x=x,y=y,order=[n for n in shown],scale=scale,**k) for n in shown if n==part),None)


USB = '- common_mode_impedance_peak_ohm:typ:1000 - common_mode_impedance_peak_MHz:typ:1000 - differential_mode_cutoff_MHz:typ:1000 - - - common_mode_inductance_uH:min:.001 dcr_mohm:max:1000 - rated_current_A:max:.001'
HOT = lambda t,amb:f"temperature_max_C|1|//{t}|1|part temperature, ambient plus temperature rise\nambient_temperature_C|1|-40//{amb}|1|with rated current"
USB_COND = {'common_mode_impedance_peak_ohm':'typical highest common-mode impedance','common_mode_impedance_peak_MHz':'where the common-mode impedance is highest','differential_mode_cutoff_MHz':'where the differential attenuation is 3 dB',
    LCM:'each winding, 100 MHz',AMP:'in each winding, 20 C rise from 25 C ambient'}
VIEW = 'pins numbered in the land pattern'
ONLY_FIVE = 'The figure on p. 2 draws only some of the values of the series, not this one.'
for size,doc,pads,body,dims,top,shown in (
        ('0603','Document 406-1 Revised 09/10/24',(.58,.30,.67,.275),(1.52,.76,1.17),'1.52 +-0.076 x 0.76 +-0.076 mm, height 1.07 +-0.10 mm (body_mm holds the maximum); land pattern: pads 0.58 x 0.30 mm, 0.76 mm and 0.25 mm between them',1000,'251 601 951 142 222'),
        ('0805','Document 306-1 Revised 12/01/21',(.76,.51,.835,.435),(2.03,1.27,1.65),'2.03 +-0.10 x 1.27 +-0.10 mm, height 1.65 mm max; land pattern: pads 0.76 x 0.51 mm, 0.91 mm and 0.36 mm between them',10000,'421 901 262 502 902'),
        ('1206','Document 386-1 Revised 12/01/21',(.97,.66,1.3,.52),(3.2,1.6,1.93),'3.20 +-0.10 x 1.60 mm, height 1.83 +-0.10 mm (body_mm holds the maximum); land pattern: pads 0.97 x 0.66 mm, 1.63 mm and 0.38 mm between them',10000,'371 172 372 672 223')):
    S[size+'usb'] = coilcraft_cm(size+'USB',size+'usb',doc,rf'{size}USB-\d{{3}}ML(?=_)',USB[2:],A12(1),dict(name=f'{size} ({body[0]:g} x {body[1]:g} mm, {size}USB)',body_mm=list(body),lands_mm=four(*pads,'2 1 4 3'),loc=f'p. 1 drawing: {dims}; '+VIEW),
        250,HOT(105,85),USB_COND,'wire-wound chip, ferrite, for USB 2.0 lines',mpn='{}C',curves=beside(2,1,(1,10000),(.1,top),[f'{size}USB-{n}ML' for n in shown.split()]),also=[f'-{n}ML' for n in shown.split()],
        near=.3)
S['ze2401'] = coilcraft_cm('ZE2401','ze2401','Document 1270B-1 Revised 08/23/23',r'ZE2401-AE(?=_)',USB[2:],A12(1),
    dict(name='0805 (2.03 x 1.27 mm, ZE2401)',body_mm=[2.03,1.27,1.4],lands_mm=four(.76,.51,.835,.435,'2 1 4 3'),loc='p. 1 drawing: 2.03 +-0.10 x 1.27 +-0.10 mm, height 1.40 mm max; land pattern: pads 0.76 x 0.51 mm, 0.91 mm and 0.36 mm between them; '+VIEW),
    250,HOT(140,125),{**USB_COND,AMP:'in each winding, 15 C rise from 25 C ambient'},'wire-wound chip, ferrite, low profile, for USB and FPD-Link lines',mpn='{}C',curves=lambda part:dict(page=2,index=1,x=(.1,10000),y=(.1,1000)))
for size,doc,tol,body,pads,dims in (('1812','Document 1201-1 Revised 03/22/24',30,(4.95,3.18,3.),(1.,1.15,1.84,.865),'4.95 x 3.18 x 3.0 mm max; land pattern: pads 1.00 x 1.15 mm, centres 3.68 x 1.73 mm apart'),
        ('1210','Document 1524-1 Revised 03/22/24',(-30,50),(3.25,2.67,2.8),(.74,1.32,1.41,.785),'3.25 x 2.67 x 2.8 mm max; land pattern: pads 0.74 x 1.32 mm, centres 2.82 x 1.57 mm apart')):
    S[size+'can'] = coilcraft_cm(size+'CAN',size+'can',doc,rf'{size}CAN-\d{{3}}NR(?=_)','common_mode_inductance_uH:typ dcr_mohm:max:1000 - rated_current_A:max:.001',A12(1),
        dict(name=f'{size} ({body[0]:g} x {body[1]:g} mm, {size}CAN)',body_mm=list(body),lands_mm=four(*pads,'4 3 2 1'),loc=f'p. 1 drawing: {dims}; '+VIEW),250,HOT(150,125),
        {LCM:'each winding, 100 kHz, 0.1 Vrms, 0 Adc, 25 C',AMP:'the same current in both windings, 25 C rise from 125 C ambient'},'wire-wound chip, ferrite, for CAN bus',mpn='{}C',tol=tol,
        curves=beside(2,1,(1,10000),(.001,100),[f'{size}CAN-{n}NR' for n in ('113','223','513','104')],1000))
S['pfd3215'] = coilcraft_cm('PFD3215','pfd3215_cm','Document 982C-1 Revised 03/25/22',r'PFD3215-\d{3}ME(?=_)',
    'common_mode_impedance_peak_ohm:typ:1000 - common_mode_impedance_peak_MHz:typ - differential_mode_cutoff_MHz:typ common_mode_inductance_uH:min common_mode_inductance_uH:typ dcr_mohm:max:1000 - rated_current_A:max',A12(1),
    dict(name='1210 (3.32 x 2.33 mm, PFD3215)',body_mm=[3.32,2.33,1.5],lands_mm=four(.61,.711,1.425,.7365,'4 3 2 1'),loc='p. 1 drawing: 3.32 x 2.33 x 1.5 mm max; land pattern: pads 0.610 x 0.711 mm, 2.24 mm and 0.762 mm between them; '+VIEW),
    250,HOT(125,85),{**USB_COND,LCM:'each winding, 25 C',AMP:'in each winding, 40 C rise from 25 C ambient'},'low profile, shielded, ferrite, for data and power lines',mpn='{}C',
    curves=beside(2,1,(1,10000),(1,100000),[f'PFD3215-{n}ME' for n in ('102','182','332','682','103')]),also=[])
for k in ('0805usb','1206usb','pfd3215'):
    S[k]['partial'] = ONLY_FIVE
SIZES = (('1305',2,(13.,13.,5.6),(4.45,1.52,4.19,5.205),'1 3 4 2',pair('1 2','3 4','p. 2 schematic: 1 to 2 and 3 to 4, dots at 1 and 3',names=('n1','n2')),'4.45 x 1.52 mm, centres 8.38 x 10.41 mm apart'),
    ('1609',3,(16.38,14.22,8.9),(4.45,1.52,4.32,6.73),'2 1 4 3',A12(3),'4.45 x 1.52 mm, centres 8.64 x 13.46 mm apart'),
    ('1910',4,(19.56,17.75,9.9),(4.45,1.52,5.65,8.38),'2 1 4 3',A12(4),'4.45 x 1.52 mm, centres 11.30 x 16.76 mm apart'),
    ('3113',5,(31.,26.,13.),(3.94,10.16,13.97,7.62),'1 4 3 2',A12(5),'3.94 x 10.16 mm, centres 27.94 x 15.24 mm apart'))
for size,p,body,pads,order,w,dims in SIZES:
    S['cma'+size] = coilcraft_cm('CMA'+size,'cma','Document 1832-1 Revised 11/19/26',rf'CMA{size}-\d{{3}}LD$',
        'common_mode_impedance_peak_ohm:typ:1000 - common_mode_impedance_peak_MHz:typ - common_mode_inductance_uH:min:1000 common_mode_inductance_uH:typ:1000 rated_current_A:max dcr_mohm:max - - - - -',w,
        dict(name=f'{size} ({body[0]:g} x {body[1]:g} mm, CMA{size})',body_mm=list(body),lands_mm=four(*pads,order),loc=f'p. {p} drawing: {body[0]:g} x {body[1]:g} x {body[2]:g} mm max; land pattern: pads {dims}; pins as in the view from above'),
        1500,HOT(155,125),{**USB_COND,LCM:'each winding, 10 kHz, 5 mV, 0 Adc, 25 C',AMP:'both windings in series, 40 C rise from 25 C ambient'},'surface-mount toroid, ferrite, for power lines',
        curves=beside(p,0,(.1,1000),(.01,100),[f'CMA{size}-{n}LD' for n in ('513','104','224','474','105','225')],1000,only='common',near=.2),
        gaps={MODES[1]:'The sheet draws the attenuation in differential mode, not the impedance.'})


def cmt_size(part):
    """Body and hole pattern of a CMT choke from the table on p. 3 and 4 of its sheet, in mm: height, length, width, X, Y."""
    from pathlib import Path
    import sys
    from partgen_fet import text
    cache = next(Path(a) for a in sys.argv[1:] if Path(a).is_dir())
    p = 3 if part[3] in '12' else 4
    v = [float(x.replace(',','.')) for x in re.findall(r'/(\d+[,.]\d+)',next(l for l in text(cache/'coilcraft/cmt.pdf',p).splitlines() if l.split()[:1]==[part]))]
    return p,v


def cmt(part):
    p,(h,l,w,x,y,lead,hole) = cmt_size(part)
    return dict(name=f'{part[:4]} (through-hole toroid, {l:g} x {w:g} mm)',body_mm=[l,w,h],loc=f'p. {p} drawing and table, row {part}: length {l:g}, width {w:g}, height {h:g} mm max without the leads',
        nolands=f'Through-hole part. Leads of {lead:g} mm in holes of {hole:g} mm; pins 1 and 2 (and 4 and 3) are {x:g} mm apart, 1 and 4 (and 2 and 3) {y:g} mm (p. {p}).')


for n,p in ((1,1),(2,2),(3,2),(4,2)):
    S[f'cmt{n}'] = coilcraft_cm('CMT','cmt','Document 326-1 Revised 11/04/26',rf'CMT{n}-[\d.]+-\d+L$',
        'common_mode_impedance_peak_ohm:typ:1000 - common_mode_impedance_peak_MHz:typ - common_mode_inductance_uH:min:1000 dcr_mohm:max:1000 leakage_inductance_uH:max - rated_current_A:max',A14(3 if n<3 else 4),cmt,
        1250,'ambient_temperature_C|1|-40//85|1|operating range',{**USB_COND,LCM:'each winding, 15.75 kHz, 0.1 Vrms, 0 Adc','leakage_inductance_uH':'between pins 1 and 4 with 2 and 3 shorted',AMP:'rms, in each winding'},
        'through-hole toroid, ferrite, for mains and power lines',page=p,pick=5,gaps=dict(temperature_max_C='The data sheet limits the ambient to 85 C with an insulation system of class B and names no part temperature.'))
    S[f'cmt{n}']['gaps'].pop('leakage_inductance_uH')
S['dlw21sn'] = choke('Murata','DLW21SN_SQ2','wire-wound chip, ferrite, for USB 2.0 lines','lcsc/C97856','SpecNo.JEFL243C-0003V-01','common_mode_impedance_100MHz_ohm:typ ztol rated_current_A:max:.001 dcr_mohm:max:1000',
    pair('1 2','4 3','p. 1 equivalent circuit: 1 to 2 and 4 to 3, dots at 1 and 4 and "No polarity"',names=('n1','n2')),
    dict(name='0805 (2 x 1.2 mm, DLW21SN)',body_mm=[2.,1.2,1.4],lands_mm=four(.9,.4,.85,.4,'4 3 2 1'),loc='p. 1 drawing: 2.0 +-0.2 x 1.2 +-0.2 mm, height 1.2 +-0.2 mm (body_mm holds the maximum), pins numbered in the view from below; p. 7 land pattern: 2.6 x 1.2 mm over all, 0.8 mm and 0.4 mm between the pads'),
    """rated_V|1|//50|1|Vdc
isolation_kV|1|125|.001|Vdc, 1 to 5 s, withstanding voltage between the windings|~
temperature_max_C|1|//85|1|operating temperature
ambient_temperature_C|1|-40//85|1|operating range""",{Z100:'100 MHz, 25 C',AMP:'in each winding'},
    table={f'DLW21SN{a}SQ2L':b for a,b in (('371','370 25 280 0.45'),('261','260 25 300 0.40'),('181','180 25 330 0.35'),('121','120 25 370 0.30'),('900','90 25 330 0.35'),('670','67 25 400 0.25'))},
    gaps={'leakage_inductance_uH':NO_LEAK,**{m:'The sheet draws it on p. 4 for all parts together, in black curves crossed by the lines of their labels; not digitized.' for m in MODES}})
LINES = [f'ACT45B-{n}-2P-TL003' for n in ('110','220','510','101')]
S['act45b'] = choke('TDK','ACT45B','wire-wound chip, ferrite, for CAN bus','lcsc/C76584','20221024','common_mode_impedance_10MHz_ohm:min common_mode_impedance_10MHz_ohm:typ common_mode_inductance_uH:typ leakage_inductance_uH:typ dcr_mohm:max:1000 rated_current_A:max',
    pair('1 4','2 3','p. 3 circuit diagram: 1 to 4 and 2 to 3, "no polarity"; the two run side by side, so 1 and 2 are the starts for common-mode current',dots='by function',names=('n1','n2')),
    dict(name='1812 (4.5 x 3.2 mm, ACT45B)',body_mm=[4.5,3.2,3.],lands_mm=four(1.35,.9,2.275,1.25,'1 4 3 2'),loc='p. 3 drawing: 4.5 +-0.2 x 3.2 +-0.2 mm, height 2.8 +-0.2 mm (body_mm holds the maximum), pins numbered in the view from above; land pattern: 5.9 x 3.4 mm over all, 3.2 mm and 1.6 mm between the pads'),
    """rated_V|1|//50|1|Vdc
temperature_max_C|3|//150|1|operating temperature
ambient_temperature_C|3|-40//150|1|operating range|~""",{'common_mode_impedance_10MHz_ohm':'10 MHz',LCM:'each winding, 100 kHz','leakage_inductance_uH':'stray inductance, 100 kHz',AMP:'DC'},notes=[WHERE_DCR],
    table=dict(zip(LINES,('300 600 11 0.05 0.6 0.25','500 1200 22 0.08 1.0 0.2','1000 2800 51 0.15 1.0 0.2','2000 5800 100 0.20 2.0 0.15'))),
    curves=lambda part:dict(page=2,index=0,x=(1,1000),y=(10,100000),order=LINES,rank=True),gaps=dict(isolation_kV='The data sheet gives an insulation resistance at the rated voltage but no withstanding voltage.'))
SAME = pair('1 4','2 3','p. 3 circuit diagram: 1 to 4 and 2 to 3, "no polarity"; the two run side by side, so 1 and 2 are the starts for common-mode current',dots='by function',names=('n1','n2'))


def tdk_line(series,use,file,cols,table,body,name,pads,loc,volts,t,cond,curves,notes=(),gaps=(),revision='20221024',**more):
    return choke('TDK',series,use,file,revision,cols,SAME,dict(name=name,body_mm=body,lands_mm=four(*pads,'1 4 3 2'),loc='p. 3 drawing: '+loc+'; pins numbered in the view from above'),
        f"rated_V|1|//{volts}|1|Vdc|~\ntemperature_max_C|1|//{t}|1|operating temperature",cond,table=table,curves=curves,notes=list(notes),
        gaps={'isolation_kV':'The data sheet gives an insulation resistance at the rated voltage but no withstanding voltage.',**dict(gaps)},**more)


NAMED = lambda form,names:[form.format(n) for n in names.split()]
Q = NAMED('ACM7060-{}-2PL-TL01','301 701')
S['acm7060'] = tdk_line('ACM7060','wire-wound, ferrite, for power lines','lcsc/C76580','common_mode_impedance_100MHz_ohm:min common_mode_impedance_100MHz_ohm:typ dcr_mohm:max rated_current_A:max',dict(zip(Q,('225 300 10 5','500 700 15 4'))),
    [7.,6.,3.5],'7060 (7 x 6 mm, ACM7060)',(2.5,1.5,3.25,1.5),'7.0 +-0.2 x 6.0 +-0.2 mm, height 3.5 mm max; land pattern: 9.0 x 4.5 mm over all, 4.0 mm and 1.5 mm between the pads',80,85,{Z100:'100 MHz',DCR:'each winding ("1 line"), 25 C',AMP:'DC'},
    lambda part,q=Q:dict(page=2,index=0,x=(1,1000),y=(1,10000),order=q,rank=True),gaps={'leakage_inductance_uH':NO_LEAK},revision='20241101')
Q = NAMED('ACM2012-{}-2P-T002','900 121 201 361 202')
S['acm2012'] = tdk_line('ACM2012',CHIP+', for USB 2.0 and other data lines','lcsc/C19972','common_mode_impedance_100MHz_ohm:min common_mode_impedance_100MHz_ohm:typ dcr_mohm:max:1000 - rated_current_A:max',
    dict(zip(Q,('65 90 0.19 50 0.4','90 120 0.22 50 0.37','150 200 0.25 50 0.35','270 360 0.5 50 0.22','1500 2000 2.5 50 0.15'))),
    [2.,1.2,1.3],'0805 (2 x 1.2 mm, ACM2012)',(.75,.4,.925,.4),'2.0 +-0.2 x 1.2 +-0.2 mm, height 1.2 +-0.1 mm (body_mm holds the maximum); land pattern: 2.6 x 1.2 mm over all, 1.1 mm and 0.4 mm between the pads',50,85,{Z100:'100 MHz',DCR:'each winding ("per 1 line"), 25 C',AMP:'DC'},
    lambda part,q=Q:dict(page=2,index=0,x=(1,1800),y=(1,10000),order=q,below=[q[i] for i in (0,2,1,3,4)],rank=True),['The maker does not recommend these parts for new designs (p. 1).'],{'leakage_inductance_uH':NO_LEAK},revision='20220113')
Q = NAMED('ACT1210-{}-2P-TL00','110 220 510 101')
ACT = dict(body=[3.2,2.5,2.5],pads=(1.05,.6,1.525,.5),loc='3.2 +-0.2 x 2.5 +-0.2 mm, 3.9 mm max over the terminals, height 2.5 mm max; land pattern: 4.1 x 1.6 mm over all, 2.0 mm and 0.4 mm between the pads',volts=80)
S['act1210'] = tdk_line('ACT1210',CHIP+', for CAN bus and FlexRay','lcsc/C95572','common_mode_impedance_10MHz_ohm:min common_mode_impedance_10MHz_ohm:typ common_mode_inductance_uH:typ leakage_inductance_uH:typ dcr_mohm:max:1000 rated_current_A:max:.001',
    dict(zip(Q,('300 550 11 0.05 0.4 300','500 1100 22 0.06 0.5 250','1000 2600 51 0.09 0.7 200','2200 5100 100 0.13 1.5 150'))),name='1210 (3.2 x 2.5 mm, ACT1210)',t=150,tol=(-30,50),notes=[WHERE_DCR],
    cond={'common_mode_impedance_10MHz_ohm':'10 MHz, 100 mV',LCM:'each winding, 100 kHz, 100 mV','leakage_inductance_uH':'stray inductance, 100 kHz, 100 mV',AMP:'DC, up to 125 C ambient; less above'},
    curves=lambda part,q=Q:dict(page=2,index=0,x=(1,1000),y=(1,100000),order=q,rank=True),**ACT)
S['act1210l'] = tdk_line('ACT1210L',CHIP+', for automotive Ethernet','lcsc/C131444','common_mode_inductance_uH:typ dcr_mohm:max:1000 - rated_current_A:max:.001 -',{'ACT1210L-201-2P-TL00':'200 5.5 10 70 80'},name='1210 (3.2 x 2.5 mm, ACT1210L)',t=125,tol=(-10,30),notes=[WHERE_DCR],
    cond={LCM:'each winding, 100 kHz',AMP:'DC'},gaps={'leakage_inductance_uH':NO_LEAK},curves=lambda part:dict(page=2,index=0,x=(1,1000),y=(1,100000)),**ACT)
S['b82792c0'] = choke('TDK','B82792C0','ring core, ferrite, for data and signal lines','tdke/b82792c0','April 2008','common_mode_inductance_uH:typ:1000 leakage_inductance_uH:typ:.001 rated_current_A:max:.001 dcr_mohm:typ isolation_kV:min:.001',
    pair('1 8','4 5','p. 3 pin configuration: 1 to 8 and 4 to 5; no dots are drawn, the two run side by side for common-mode current',dots='by function',names=('n1','n2')),
    dict(name='SMD-8 (11.5 x 10.5 mm, B82792C0)',body_mm=[11.5,10.5,7.3],lands_mm=[[p,x,y,3.,1.6] for q,x in (('1234',-6),('8765',6)) for p,y in zip(q,even(4,2.5))],pins={p:'not connected in the drawing' for p in '2367'},
        loc='p. 3 drawing: body 11.5 x 10.5 x 7.3 mm max, 14 mm over the leads, pins numbered in the view from below; layout: pads 1.6 mm high, 15 mm over all, 9 mm between the columns, pitch 2.5 mm'),
    """rated_V|4|//80|1|Vdc; 42 Vac at 50/60 Hz
temperature_max_C|4|//125|1|upper temperature of the climatic category 40/125/56""",{LCM:'each winding, 10 kHz, 50 mV, 20 C','leakage_inductance_uH':'stray inductance, 10 kHz, 50 mV, 20 C',DCR:'each winding, 20 C',AMP:'50 Hz, at 60 C ambient',
        'isolation_kV':'Vdc, 2 s, test voltage'},page=4,tol=(-30,50),
    table={f'B82792C0{a}N365':b for a,b in (('475','4.7 240 600 400 750'),('685','6.8 300 600 500 750'),('106','10 350 500 1100 750'),('226','22 700 200 1600 750'),('336','33 850 100 2000 750'),('506','50 1100 100 2600 750'))},
    gaps={m:'The sheet draws the insertion loss in 50 ohm, not the impedance.' for m in MODES})
Q = NAMED('ACT45C-{}-2P-TL000','110 220 510 101')
S['act45c'] = tdk_line('ACT45C',CHIP+', for CAN bus','lcsc/C404371','common_mode_impedance_10MHz_ohm:min common_mode_impedance_10MHz_ohm:typ common_mode_inductance_uH:typ leakage_inductance_uH:typ dcr_mohm:max:1000 rated_current_A:max',
    dict(zip(Q,('300 600 11 0.05 0.6 0.25','500 1200 22 0.08 1.0 0.20','1000 2800 51 0.15 1.0 0.20','2000 5800 100 0.20 2.0 0.15'))),
    [4.5,3.2,3.],'1812 (4.5 x 3.2 mm, ACT45C)',(1.35,.9,2.275,1.25),'4.5 +-0.2 x 3.2 +-0.2 mm, height 2.8 +-0.2 mm (body_mm holds the maximum); land pattern: 5.9 x 3.4 mm over all, 3.2 mm and 1.6 mm between the pads',50,125,
    {'common_mode_impedance_10MHz_ohm':'10 MHz',LCM:'each winding, 100 kHz','leakage_inductance_uH':'stray inductance, 100 kHz',AMP:'DC'},lambda part,q=Q:dict(page=2,index=0,x=(1,1000),y=(10,100000),order=q,rank=True),[WHERE_DCR],revision='20221124')
MURATA = 'p. {} equivalent circuit: 1 to 2 and 4 to 3, dots at 1 and 4 and "No polarity"'
S['dlw32sh'] = choke('Murata','DLW32SH_XK2','wire-wound chip, ferrite, for CAN bus and other automotive lines','lcsc/C171005','JEFL243C-9119-01','common_mode_inductance_uH:typ rated_V:max isolation_kV:min:.001 rated_current_A:max:.001 dcr_mohm:max:1000',
    pair('1 2','4 3',MURATA.format(1),names=('n1','n2')),
    dict(name='1210 (3.2 x 2.5 mm, DLW32SH)',body_mm=[3.2,2.5,2.5],lands_mm=four(1.05,.6,1.525,.5,'4 3 2 1'),loc='p. 1 drawing: 3.2 +-0.2 x 2.5 +-0.2 mm, height 2.35 +-0.15 mm (body_mm holds the maximum), pins numbered in the view from below; p. 7 land pattern: 4.1 x 1.6 mm over all, 2 mm and 0.4 mm between the pads'),
    'temperature_max_C|1|//125|1|operating temperature|~',{LCM:'both windings in parallel (p. 3 item 9.1), which at full coupling is the inductance of each; 0.1 MHz','rated_V':'Vdc','isolation_kV':'Vdc, 1 to 5 s, withstanding voltage',AMP:'in each winding',DCR:'each winding (p. 3 item 9.4)'},tol=(-30,50),
    table={f'DLW32SH{a}XK2L':b for a,b in (('110','11 80 200 300 0.4'),('220','22 80 200 250 0.5'),('510','51 80 200 200 0.7'),('101','100 80 200 150 1.5'))},gaps={'leakage_inductance_uH':NO_LEAK})
S['dlw43sh'] = choke('Murata','DLW43SH_XK2','wire-wound chip, ferrite, for CAN bus and FlexRay','lcsc/C91595','2016/12/21','common_mode_inductance_uH:typ rated_V:max isolation_kV:min:.001 rated_current_A:max:.001 dcr_mohm:max:1000',
    pair('1 2','4 3',MURATA.format(3),names=('n1','n2')),
    dict(name='1812 (4.5 x 3.2 mm, DLW43SH)',body_mm=[4.5,3.2,2.8],nolands='The sheet draws no land pattern.',loc='p. 1 drawing and p. 2 table: 4.5 +-0.2 x 3.2 +-0.2 mm, height 2.6 +-0.2 mm (body_mm holds the maximum)'),
    'temperature_max_C|2|//125|1|operating temperature|~',{LCM:'each winding, 1 MHz','rated_V':'Vdc','isolation_kV':'Vdc, withstanding voltage',AMP:'in each winding',DCR:'each winding'},page=2,tol=(-30,50),notes=[WHERE_DCR],at='p. 2 table',
    mpn='{}L',table={'DLW43SH510XK2':'51 50 125 230.0 1.0'},gaps={'leakage_inductance_uH':NO_LEAK,**{m:'The sheet draws it on p. 3 as a bitmap, not as a vector figure; not digitized.' for m in MODES}})
ZDM = 'differential_mode_impedance_100MHz_ohm'
# case: name, body (the longer side first, height maximum), pad width and height, centre offsets, the sizes as printed
EXC = {'X4C':('0202',(.65,.5,.35),(.225,.3,.225,.275),'0.65 +-0.05 x 0.50 +-0.05 mm, height 0.30 +-0.05 mm','0.80 to 0.90 x 0.60 to 0.75 mm over all, pads 0.30 mm long and 0.20 to 0.25 mm wide, middle of the ranges'),
    '14C':('0302',(.85,.65,.5),(.3,.3,.25,.3),'0.85 +-0.05 x 0.65 +-0.05 mm, height 0.45 +-0.05 mm','0.80 to 1.00 x 0.80 mm over all, pads 0.25 to 0.35 mm long and 0.30 mm wide, middle of the ranges'),
    '24C':('0504',(1.25,1.,.6),(.35,.55,.3,.625),'1.25 +-0.15 x 1.00 +-0.15 mm, height 0.50 +-0.10 mm','1.60 to 2.00 x 0.95 mm over all, pads 0.45 to 0.65 mm long and 0.35 mm wide, middle of the ranges'),
    '34C':('0805',(2.,1.25,.6),(.4,.75,.4,.925),'2.00 +-0.15 x 1.25 +-0.15 mm, height 0.50 +-0.10 mm','2.60 x 1.20 mm over all, pads 0.75 mm long and 0.40 mm wide')}


def panasonic(letters,page,revision,table,cols=f'{Z100}:typ ztol {ZDM}:max rated_V:max rated_current_A:max:.001 dcr_mohm:max:1000',spread='',curves=None,gaps=(),dcr='each winding',**more):
    code,body,pads,size,land = EXC[letters[:3]]
    return choke('Panasonic','EXC'+letters,'multilayer chip, ferrite, for high-speed differential data lines','lcsc/C178761',revision,cols,
        pair('1 4','2 3',f'p. {page-1} circuit configuration: 1 to 4 and 2 to 3, "No Polarity"; the two run side by side, so 1 and 2 are the starts for common-mode current',dots='by function',names=('n1','n2')),
        dict(name=f'{code} ({body[0]:g} x {body[1]:g} mm, EXC{letters})',body_mm=list(body),lands_mm=four(*pads,'4 3 2 1'),loc=f'p. {page-1} drawing: {size} (body_mm holds the maximum); p. 40 land pattern: {land}; pins as in the circuit configuration'),
        f'temperature_max_C|{page}|//85|1|category temperature|~',{Z100:'100 MHz'+spread,ZDM:'100 MHz','rated_V':'Vdc',AMP:'DC',DCR:dcr,'isolation_kV':'Vdc, withstanding voltage'},page=page,table={'EXC'+letters[:3]+k:v for k,v in table.items()},
        curves=curves or drawn(page,near=100),notes=[WHERE_DCR,'The sheet gives the pin numbers for reference only; the part is symmetrical and has no polarity.'],
        gaps={LCM:'The data sheet gives the impedance only.','leakage_inductance_uH':NO_LEAK,**({} if letters[:3]=='34C' else {'isolation_kV':'The data sheet gives no withstanding voltage.'}),**dict(gaps)},**more)


def x4ch(P):
    z = P[Z100]
    by = 5 if z['typ']==12 else .3*z['typ']
    z.update(min=z['typ']-by,max=z['typ']+by)


def undrawn(why):
    """No curves, for the reason why."""
    return dict(curves=lambda part:None,partial=why)


NO_ZDM = f'{Z100}:typ ztol rated_V:max rated_current_A:max:.001 dcr_mohm:max:1000'
WIDE = 'each winding, +-30 %'
S['excx4ch'] = panasonic('X4CH',7,'00 Feb. 2016',{'H120X':'12 5 100 2.0','H350X':'35 5 100 2.7'},cols=f'{Z100}:typ rated_V:max rated_current_A:max:.001 dcr_mohm:max:1000',spread='; limits from the tolerance, +-5 ohm of EXCX4CH120X and +-30 % of EXCX4CH350X',derive=x4ch)
S['excx4ce'] = panasonic('X4CE',9,'03 Oct. 2015',{'E600U':'60 ±20% 18 5 100 2.4','E900U':'90 ±20% 20 5 100 3.0'},cols=f'{Z100}:typ ztol {ZDM}:max rated_V:max rated_current_A:max:.001 dcr_mohm:typ:1000',dcr=WIDE)
S['excx4ct'] = panasonic('X4CT',11,'00 Sep. 2015',{'T650X':'65 ±20% 10 100 2.7','T900X':'90 ±20% 10 100 3.0'},cols=NO_ZDM.replace('dcr_mohm:max','dcr_mohm:typ'),dcr=WIDE)
S['exc14ch'] = panasonic('14CH',13,'00 Sep. 2015',{'H120U':'12 ±25% 10 5 100 1.0','H350U':'35 ±30% 15 5 100 1.5'})
S['exc14cg'] = panasonic('14CG',15,'04 Jun. 2015',{'G120U':'12 ±30% 10 5 130 2.0','G350U':'35 ±30% 15 5 100 2.0','G430U':'43 ±25% 15 5 100 2.7'})
S['exc14ce'] = panasonic('14CE',15,'04 Jun. 2015',{'E650U':'65 ±20% 20 5 130 2.5','E900U':'90 ±20% 20 5 130 2.5','E121U':'120 ±20% 20 5 100 3.8'},
    curves=lambda part:None if '900U' in part else drawn(15,near=100)(part),
    partial='The figure printed for this part on p. 15 is the one of EXC14CE650U, line for line: 66 ohm at 100 MHz, outside the 90 ohm +-20 % of the table. Not taken.')
S['exc14ct'] = panasonic('14CT',18,'00 Mar. 2015',{'T500U':'50 ±25% 17 5 100 2.3','T900U':'90 ±20% 20 5 100 3.3'},cols=f'{Z100}:typ ztol {ZDM}:max rated_V:max rated_current_A:max:.001 dcr_mohm:typ:1000',dcr=WIDE)
S['exc14cx'] = panasonic('14CX',20,'02 Sep. 2015',{'X280U':'28 ±25% 25 5 100 3.0','X400U':'40 ±25% 30 5 100 4.0'})
S['exc24ch'] = panasonic('24CH',24,'03 Mar. 2015',{'H500U':'50 ±25% 13 10 5 160 1.5','H900U':'90 ±20% 15 6 5 130 2.5'},cols=f'{Z100}:typ ztol {ZDM}:max differential_mode_cutoff_MHz:typ:1000 rated_V:max rated_current_A:max:.001 dcr_mohm:max:1000',
    **undrawn('The sheet draws it on p. 24 for both parts together, in four curves of one colour that cross each other; not digitized.'))
S['exc24ch']['cond']['differential_mode_cutoff_MHz'] = 'cutoff frequency of the table'
S['exc24cg'] = panasonic('24CG',26,'05 Jan. 2016',{'G240U':'24 ±25% 15 5 160 1.5','G360U':'36 ±25% 15 5 130 1.7','G900U':'90 ±25% 20 5 100 3.0'})
S['exc24ce'] = panasonic('24CE',28,'03 Mar. 2015',{'E360UP':'36 ±25% 20 5 200 1.0','E900U':'90 ±25% 15 5 160 1.75','E121U':'120 ±25% 18 5 140 2.2','E201U':'200 ±25% 20 5 130 2.7'})
S['exc24cf'] = panasonic('24CF',28,'03 Mar. 2015',{'F900U':'90 ±25% 20 5 130 2.5'})
S['exc34ce'] = panasonic('34CE',30,'02 Mar. 2015',{'E670U':'67 ±25% 250 5 125 0.8','E900U':'90 ±25% 250 5 125 0.8','E121U':'120 ±25% 200 5 125 1.0','E201U':'200 ±25% 200 5 125 1.0'},
    cols=f'{Z100}:typ ztol rated_current_A:max:.001 rated_V:max isolation_kV:min:.001 dcr_mohm:max:1000',**undrawn('The sheet draws it on p. 30, in a grid without the closed frame the curve reader needs; not digitized.'))
S['exc34cg'] = panasonic('34CG',30,'02 Mar. 2015',{'G900U':'90 ±25% 100 5 125 3.0'},cols=f'{Z100}:typ ztol rated_current_A:max:.001 rated_V:max isolation_kV:min:.001 dcr_mohm:max:1000')
# where the table ends on the page, and what else stands on its lines
for k,x in (('srf0504',380),('srf2012a',380),('srf2012aa',380),('srf3216a',380),('srf4532',380),('srf1206a',380),('srf7035a',380),('srf9045a',380),('srf0602',312),('srf1006a',275),('srf1006b',275),('srf0905',283),('srf4530a',380)):
    S[k]['x'] = (0,x)
S['srf2012aa']['size'] = .08
S['srf2012aa']['also'] = ('900YA','121YA','181YA','371YA')

SAYS_EACH = ('srf1006a','srf1006b','srf0905','srf0602','srf1206a','srf7035a','srf9045a')          # their tables print the DC resistance of each winding
for k in SAYS_EACH:
    S[k]['notes'] = [n for n in S[k].get('notes',[]) if n!=WHERE_DCR]
S['srf0504']['package'] = lambda part,q=S['srf0504']['package']:dict(q,name=q['name'].replace('5 x 5 mm','5 x 3.5 mm' if '402' in part else '5 x 4.8 mm'),
    body_mm=[5.,3.5 if '402' in part else 4.8,4.8 if part[8:11] in ('191','351') else 4.7])
BLACK = 'The sheet draws it on p. 2 for all parts together, in black curves that cross each other; not digitized.'
ONLY_COMMON = 'The sheet draws the common-mode impedance only.'
for k in ('srf1006a','srf1006b','srf0905'):
    S[k]['gaps'].update({MODES[0]:BLACK,MODES[1]:ONLY_COMMON})
BANDS = {'SRF1006':{'121':(200,10,200),'251':(400,5,100),'501':(800,2,50),'102':(1400,1,40),'202':(2000,.5,15),'302':(3000,.5,10),'402':(4000,.5,5),'472':(6200,.6,3),'502':(5000,.5,3)},
    'SRF0905':{'100':(200,20,300),'250':(600,20,150),'400':(800,20,100),'500':(1500,20,100),'251':(600,3,20),'471':(1000,2,20),'501':(1000,1,20),'102':(1500,1,15),'202':(3000,1,5),'472':(4000,.3,3),'652':(5000,.3,2)},
    'SRF0602':{'100':(600,35,570),'470':(140,4,1600),'820':(220,3,850),'101':(260,3,660),'181':(500,3,250),'221':(600,3,210),'331':(900,3,120)}}
TEST = {'SRF1006':lambda n:'100 kHz, 0.1 V','SRF0602':lambda n:'10 kHz, 2 mV','SRF0905':lambda n:'1 kHz, 0.1 V' if n in ('100','250','400','500') else '100 kHz, 5 mV'}


def banded(part,P):
    """The least impedance over a band of frequency and the test of the inductance, which differ from part to part; returns ambiguities."""
    series,n = part[:7],part[8:11]
    z,a,b = BANDS[series][n]
    P['common_mode_impedance_band_ohm'] = dict(min=float(z),cond=f'least value from {a:g} to {b:g} MHz, 25 C',src='ds',loc=P['dcr_mohm']['loc'])
    P[LCM]['cond'] = 'each winding, '+TEST[series](n)+', 25 C'
    if part=='SRF0602-820Y':
        return [('document','dcr_mohm','The table prints 0.02 ohm for SRF0602-820Y, a tenth of the 0.16 to 0.30 ohm of all other values of the series; probably a misprint.','The printed value: do not rely on it.')]


for k in ('srf1006a','srf1006b','srf0905','srf0602'):
    S[k]['facts'] = banded
for k,cond in (('srf1006a','DC, 45 C rise'),('srf1006b','DC, 45 C rise'),('srf0602','DC, 20 C rise'),('srf1206a','DC, 40 C rise at most'),('srf7035a','rms, 40 C rise'),('srf9045a','rms, 40 C rise'),('srf4530a','rms, 40 C rise')):
    S[k]['cond'][AMP] = cond
for k in ('srf1206a','srf7035a','srf9045a'):
    S[k]['cond'][LCM] = 'each winding, reference value, 100 kHz, 0.1 V, 25 C'
S['srf4532']['facts'] = lambda part,P:P[AMP].update(cond=f"DC, {40 if '1R0' in part else 30} C rise")
S['pfd3215']['cond'][LCM] = 'each winding, 100 kHz, 0.1 Vrms, 25 C'
S['b82792c0'].setdefault('notes',[]).append('With the rated current as DC bias the inductance falls by less than 10 % at 20 C (p. 4).')
OVER_I = 'The sheet draws the inductance over the primary current on p. {}; it was not digitized.'
for k,p in (('ya9171',2),('ya9172',2),('ya9123',2),('ya9124',2),('zc14xx',2),('za9384',1),('za9644',1)):
    S[k]['notes'] = [*S[k].get('notes',[]),OVER_I.format(p)]
for k in ('ya9171','ya9172'):
    S[k]['gaps']['volt_time_V_us'] = 'The sheet gives no volt-time product, and names no inductance drop for its saturation current: primary_current_A. The drop can be read from the figure of inductance over current on p. 2, which was not digitized.'
    S[k]['cond']['primary_current_A'] = 'called Isat by the sheet, which names no inductance drop; see the figure of inductance over current on p. 2'
