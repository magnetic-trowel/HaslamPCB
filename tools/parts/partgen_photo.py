# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of photodiodes and phototransistors (classes photodiode and phototransistor).

    partgen_photo.py CACHE MPN... | all [--show]        rowgen.py describes the entries

A sheet states the photocurrent at an irradiance of one wavelength, at an illuminance of a lamp, or both; the condition names the lamp and the bias.
"""
import sys

import rowgen
from haslam.parts import library as partlib

D,T = {},{}
TOP = 'Top view, y down, origin at the pattern centre.'
NOTJ = dict(tj_max_C='The sheet rates only the absolute maximum: tj_abs_max_C.')
UNNUMBERED = 'The sheet does not number the terminals'


def case(name,body,page,pads=None,numbers='',text='',size='nominal body, maximum height'):
    if pads is None:
        return dict(name=name,body_mm=body,loc=f'p. {page} dimensions; {size}',nolands=text)
    return dict(name=name,body_mm=body,lands_mm=pads,numbers=numbers,note=TOP,loc=f'p. {page} land pattern {text} mm; {size}')


def pair(length,width,gap):
    x = round((gap+length)/2,4)
    return [[1,-x,0,length,width],[2,x,0,length,width]]


def dark(index,cond,title='Reverse Dark Current vs. Ambient Temperature',**k):
    return (2,index,None,'dark_current_vs_temperature','T_C','dark_current_nA',1,1,cond,title,dict(k))


def junction(page,index,title='Diode Capacitance vs. Reverse Voltage',at=None,**k):
    return (page,index,at,'cj_vs_vr','vr_V','cj_pF',1,1,'1 MHz, dark',title,dict(dict(log=True,begin=.01),**k))


def spectrum(page,index,at=None,**k):
    return (page,index,at,'sensitivity_vs_wavelength','wavelength_nm','sensitivity_ratio',1,1,'relative to the peak','Relative Spectral Sensitivity vs. Wavelength',dict(k))


def vishay(F,file,mpn,family,revision,what,rows,pkg,pins,figures,gaps=(),notes=()):
    """rows: those of the class, then the ones every sheet has: peak, half angle, power, junction, thermal resistance, ambient range."""
    F['lcsc/'+file] = dict(maker='Vishay',family=f'Vishay {family}',revision=revision,summary=('photodiode' if F is D else 'phototransistor')+', {what}',pkg=pkg,rows='',
        parts={mpn:dict(what=what,rows='\n'.join(x.strip() for x in rows.strip().splitlines()),pins=pins,figures=figures,gaps=dict(NOTJ,**dict(gaps)),notes=list(notes))})


def common(peak,angle,power,tj,theta,low,high,pd_at='25 C',board='',R=1):
    return '\n'.join(filter(None,(f'wavelength_peak_nm|2|/{peak}/|1|',f'half_angle_deg|2|/{angle}/|1|from the axis to half the sensitivity',f'pd_W|1|//{power}|0.001|{pd_at}' if power else '',
        f'tj_abs_max_C|{R}|//{tj}|1|',f'theta_ja_K_W|{R}|//{theta}|1|{board}',f'temperature_min_C|{R}|{low}//|1|operating',f'temperature_max_C|{R}|//{high}|1|operating')))


def radiant(value,nm,cond='VR = 5 V',mw='1'):
    return f'photocurrent_uA|2|{value}|1|{cond}, 25 C\nphotocurrent_at_mW_cm2|2|/{mw}/|1|of photocurrent_uA\nphotocurrent_at_nm|2|/{nm}/|1|of photocurrent_uA'


def visible(value,lx,cond='VR = 5 V',factor=1):
    return f'photocurrent_visible_uA|2|{value}|1|{cond}, standard illuminant A, 25 C\nphotocurrent_visible_at_lx|2|/{lx}/|{factor}|of photocurrent_visible_uA'


def switching(rise,cond):
    return f'rise_time_ns|2|/{rise[0]}/|1|{cond}\nfall_time_ns|2|/{rise[-1]}/|1|{cond}'


def diode(vr,darkness,cj,at='VR = 10 V, 25 C'):
    return f'dark_current_nA|2|{darkness}|1|{at}\nvr_max_V|1|//{vr}|1|\ncj_pF|2|/{cj}/|1|VR = 0 V, 1 MHz, dark'


LEADS = [UNNUMBERED+': 1 is the cathode here.']
vishay(D,'C85128','BPW34','BPW34','Rev. 2.1, 23-Aug-11','silicon PIN, 7.5 mm2, visible and near infrared','\n'.join((diode(60,'/2/30',70),radiant('40/50/',950),visible('/75/',1,factor=1000),
       switching([100],'VR = 10 V, 1 kohm, 820 nm'),common(900,65,215,100,350,-40,100,board='copper wire of 0.14 mm2'))),
       case('DIP-2, clear, 5.08 mm pitch',[5.4,4.3,3.2],1,text='Leaded part: the sheet gives the leads, 5.1 mm over all, and no pads.',size='nominal'),'1=K 2=A',
       [dark(0,'VR = 10 V',strokes=.4,chain=False),junction(3,1),spectrum(3,3,[(401.29,.043),(735.97,.763),(917.3,1.),(1012.57,.703),(1098.85,.143)])],notes=LEADS+['BPW34S is the same part packed in tubes.'])
vishay(D,'C5224049','VEMD5080X01','VEMD5080X01','Rev. 1.2, 10-Mar-2021','silicon PIN, visible and near infrared','\n'.join((diode(20,'/0.2/10',80),radiant('33/45/53',950),switching([70],'VR = 10 V, 1 kohm, 830 nm'),
       common(950,65,215,110,350,-40,110))),
       case('5040 (5.0 x 4.0 mm), 4 pads and an exposed pad',[5.,4.,1.],4,text='The sheet draws four pads of 1.55 x 1 mm but does not say from which side, so they are not numbered here.'),'1=K 2=K 3=A 4=NC EP=K',
       [dark(0,'VR = 10 V'),junction(3,3),spectrum(3,1)],notes=[UNNUMBERED+': 1 and 2 are the two cathodes, 3 the anode, 4 the one without connection, EP the pad below, also the cathode.'])
SMALL = lambda page:case('0805 (2012 metric)',[2.,1.25,.95],page,pair(1.,1.45,.6),'','two of 1 x 1.45, 0.6 apart, of a drawing without text, the cathode at the right in the view from the top')
vishay(D,'C144925','VEMD1060X01','VEMD1060X01','Rev. 1.1, 30-Jun-16','silicon PIN, 0805, visible and near infrared','\n'.join((diode(20,'/0.01/5',3.8),radiant('1.4/1.8/3',950),switching([60,80],'VR = 5 V, 50 ohm, 830 nm'),
       common(820,70,215,110,270,-40,110,board='EIA/JESD 51'))),SMALL(4),'1=A 2=K',[dark(0,'VR = 10 V'),junction(3,3),spectrum(3,1)],notes=[UNNUMBERED+': 1 is the anode here.'])
vishay(D,'C499517','TEMD6200FX01','TEMD6200FX01','Rev. 1.5, 08-Apr-14','ambient light sensor, 0805, close to the response of the eye','\n'.join((diode(16,'/0.1/5',60),radiant('/1/',550),visible('0.03/0.04/0.09',100,cond='bias not stated'),
       switching([150],'VR = 5 V, 50 ohm, white LED TLMW3300'),common(540,60,100,100,270,-40,100,pd_at='up to 55 C'))),SMALL(4),'1=A 2=K',
       [dark(0,'VR = 5 V',strokes=.6,chain=False),(2,1,None,'cj_vs_vr','vr_V','cj_pF',1,1,'1 MHz, dark','Diode Capacitance vs. Reverse Voltage',dict(low=0))],
       gaps=dict(sensitivity_vs_wavelength='The figure of the sheet draws the part and the eye over each other: it was not read.'),notes=[UNNUMBERED+': 1 is the anode here.'])
vishay(D,'C107245','TEMD5080X01','TEMD5080X01','Rev. 1.3, 23-Aug-11','silicon PIN, 5 x 4.24 mm, near ultraviolet to near infrared','\n'.join((diode(25,'/2/10',90),radiant('/60/',950),visible('/8.5/',100),switching([40],'VR = 5 V, 50 ohm, 850 nm'),
       common(940,65,215,100,350,-40,100))),
       case('5042 (5.0 x 4.24 mm), 2 pads',[5.15,4.39,1.22],4,pair(.75,4.55,3.7),'','two of 0.75 x 4.55, 3.7 apart, of a drawing without text',size='largest body'),'1=K 2=A',
       [dark(0,'VR = 10 V',strokes=.4,chain=False),junction(3,1),spectrum(3,2,strokes=.4,chain=False)],notes=[UNNUMBERED+': 1 is the cathode here, at the bar of the diode symbol on the top.'])
vishay(D,'C511402','VEMD8080','VEMD8080','Rev. 1.0, 24-Apr-2018','silicon PIN, 4.8 x 2.5 mm, visible and near infrared','\n'.join((diode(20,'/0.2/10',47),radiant('23/28/33',850),switching([70],'VR = 10 V, 1 kohm, 830 nm'),
       common(850,65,None,85,350,-40,85))),
       case('4825 (4.8 x 2.5 mm), 8 pads',[4.8,2.5,.53],4,[[n+1,x,1.19,.54,.55] for n,x in enumerate((-2.,-.69,.69,2.))]+[[n+5,x,-1.19,.54,.55] for n,x in enumerate((2.,.69,-.69,-2.))],'0.54 0.55 1.31 1.38 2.38',
            '0.54 x 0.55, pitch 1.31, 1.38 and 1.31, rows 2.38 apart, numbered as in the pinning from the top'),'K K K K A K K K',[dark(0,'VR = 10 V'),junction(3,2),spectrum(3,1)],
       gaps=dict(pd_W='The sheet rates no power.'))
OPTO = 'The figures of the sheet have axes that the figure reader does not know: they were not read.'
def osram(file,mpn,printed,revision,what,rows,body,height,page):
    D['lcsc/'+file] = dict(maker='OSRAM',family=f'OSRAM {printed}',revision=revision,summary='photodiode, {what}',rows='',
        pkg=case('SMT-DIL, clear, 2 leads',[body[0],body[1],height],page,[[1,3.05,0,1.4,2.],[2,-3.05,0,1.4,1.2]],'','1.4 x 2 (cathode) and 1.4 x 1.2, 4.7 apart, of a drawing without text',size='largest body without the leads'),
        parts={mpn:dict(what=what,printed=printed,rows=rows,pins='1=K 2=A',figures=[],notes=[UNNUMBERED+': 1 is the cathode here, the wide lead.'],
               gaps=dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet prints no thermal resistance.',
                         **{k:OPTO for k in ('cj_vs_vr','dark_current_vs_temperature','sensitivity_vs_wavelength')}))})


def silicon(light,darkness,vr,c,peak,rise,cond,bias):
    return (f'photocurrent_visible_uA|1|{light}|1|VR = 5 V, standard illuminant A, 25 C\nphotocurrent_visible_at_lx|1|/1000/|1|of photocurrent_visible_uA\ndark_current_nA|3|{darkness}|1|VR = {bias} V, 25 C|~\n'
            f'vr_max_V|2|//{vr}|1|\npd_W|2|//150|0.001|25 C\ntemperature_min_C|2|-40//|1|operating\ntemperature_max_C|2|//100|1|operating\ncj_pF|3|/{c}/|1|VR = 0 V, 1 MHz, dark\nwavelength_peak_nm|3|/{peak}/|1|\n'
            f'half_angle_deg|3|/60/|1|from the axis to half the sensitivity\nrise_time_ns|3|/{rise}/|1000|{cond}\nfall_time_ns|3|/{rise}/|1000|{cond}')


osram('C67891','BPW34S-Z','BPW 34 S-Z','Version 1.6 | 2019-12-05','silicon PIN, 7.02 mm2, visible and near infrared',silicon('55/80/','/2/30',32,72,920,'0.02','VR = 5 V, 50 ohm, 850 nm',10),[4.5,4.],1.2,8)
osram('C2900227','SFH2440','SFH 2440','Version 1.3 | 2021-06-08','ambient light sensor, 7.02 mm2, close to the response of the eye',silicon('7.20/9.4/','/1/10',16,135,620,'0.09','VR = 5 V, 50 ohm, 550 nm',5),[4.5,4.],1.2,8)


def transistor(vceo,veco,ic,darkness,at,sat,satcond,R=1):
    return f'vceo_V|{R}|//{vceo}|1|\nveco_V|{R}|//{veco}|1|\ncollector_max_mA|{R}|//{ic}|1|\ndark_current_nA|{R if R>1 else 2}|{darkness}|1|{at}\nvce_sat_V|{R if R>1 else 2}|{sat}|1|{satcond}'


SLOW = dict(rise_time_us='The sheet prints no switching time.')
LOGDARK = dict(dark_current_vs_temperature='The axis of the figure is printed in powers of ten that the figure reader does not know: it was not read.')
vishay(T,'C94098','TEMT6000X01','TEMT6000','Rev. 1.9, 23-Aug-11','ambient light sensor, 1206, close to the response of the eye','\n'.join((transistor(6,1.5,20,'/3/50','VCE = 5 V, 25 C','/0.1/','20 lx of standard illuminant A, 1.2 uA'),
       'cce_pF|2|/16/|1|VCE = 0 V, 1 MHz, dark',visible('3.5/10/16',20,cond='VCE = 5 V'),common(570,60,None,100,450,-40,100,board='pads of 4 x 4 mm',R=2),'pd_W|1|//100|0.001|25 C')),
       case('4020 (4.0 x 2.0 mm), 3 pads',[4.15,2.15,1.2],4,[[1,1.225,0,1.1,1.],[2,-1.225,-.55,1.1,.8],[3,-1.225,.55,1.1,.8]],'','1.1 x 1 (collector) and two of 1.1 x 0.8 with 0.3 between them, 2.45 between the rows, of a drawing without text',size='largest body'),
       '1=COLLECTOR 2=EMITTER 3=EMITTER',[spectrum(3,3)],gaps=dict(SLOW,**LOGDARK),notes=[UNNUMBERED+': 1 is the collector, 2 and 3 the two pads of the emitter.','At 100 lx the sheet gives 50 uA typically.'])
vishay(T,'C132178','TEPT4400','TEPT4400','Rev. 1.8, 30-Jun-16','ambient light sensor, 3 mm round, close to the response of the eye','\n'.join((transistor(6,1.5,20,'/3/50','VCE = 5 V, 25 C','/0.1/','20 lx of standard illuminant A, 1.2 uA'),
       'cce_pF|2|/16/|1|VCE = 0 V, 1 MHz, dark',visible('15//70',20,cond='VCE = 5 V'),common(570,30,100,100,300,-40,85,pd_at='up to 55 C',board='JESD 51'))),
       case('Radial, 3 mm round, 2.54 mm pitch',[3.35,3.35,4.5],4,text='Leaded part: the sheet gives the leads and no pads.',size='width over the rim, height without the leads, both largest'),'1=COLLECTOR 2=EMITTER',[spectrum(3,5)],gaps=dict(SLOW,**LOGDARK),
       notes=[UNNUMBERED+': 1 is the collector here.','At 100 lx the sheet gives 200 uA typically. Parts come in three groups of photocurrent at 20 lx that cannot be ordered: 15 to 28.4, 23.5 to 44.6 and 36.9 to 70 uA.'])
for mpn,issue,what,on,pkg,pins in (
 ('PT19-21C/L41/TR8','DPT-0000292','0603, clear, near infrared','0.3/0.6/',case('0603 (1608 metric)',[1.6,.8,1.],2,pair(.8,.8,.4),'','two of 0.8 x 0.8, 2.0 over all, of a drawing that is a picture'),'1=EMITTER 2=COLLECTOR'),
 ('PT11-21C/L41/TR8','DPT-0000288','1206 with a lens, clear, near infrared','0.3/0.8/',case('1206 (3015 metric)',[3.,1.5,1.6],2,pair(.9,1.3,1.6),'','two of 0.9 x 1.3, 1.6 apart, of a drawing that is a picture'),'1=COLLECTOR 2=EMITTER')):
    T['everlight/'+issue] = dict(maker='Everlight',family='Everlight '+mpn.split('/')[0],revision=issue,summary='phototransistor, {what}',pkg=pkg,rows='',parts={mpn:dict(what=what,pins=pins,figures=[],rows=
        transistor(30,5,20,'//100','VCE = 20 V, 25 C','//0.4','2 mA, 1 mW/cm2',R=3)+f'\npd_W|3|//75|0.001|25 C|~\ntemperature_min_C|3|-25//|1|operating\ntemperature_max_C|3|//85|1|operating\nwavelength_peak_nm|3|/940/|1|\n'
        f'photocurrent_uA|3|{on}|1000|VCE = 5 V, 25 C\nphotocurrent_at_mW_cm2|3|/1/|1|of photocurrent_uA',
        gaps=dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet prints no thermal resistance.',photocurrent_at_nm='The sheet does not name the wavelength of its test; the peak is at 940 nm.',cce_pF='The sheet prints no capacitance.',half_angle_deg='The sheet prints no angle.',
                  rise_time_us='The sheet prints no switching time.',**{k:'The figure of the sheet is a picture, or there is none: it was not read.' for k in ('dark_current_vs_temperature','sensitivity_vs_wavelength')}))})

NOLIGHT = dict(tj_max_C='The sheet gives an ambient range, no junction temperature.',theta_ja_K_W='The sheet prints no thermal resistance.',cce_pF='The sheet prints no capacitance.',half_angle_deg='The sheet prints no angle.',
               dark_current_vs_temperature='The sheet has no figure of the dark current.')
def everlight_diode(mpn,revision,what,pkg,pins,rows,figures,gaps,notes):
    D['everlight/'+mpn.replace('/','-')] = dict(maker='Everlight',family='Everlight '+mpn.split('/')[0],revision=revision,summary='photodiode, {what}',rows='',pkg=pkg,parts={mpn:dict(what=what,pins=pins,rows=rows,figures=figures,notes=notes,
        gaps=dict(tj_max_C=NOLIGHT['tj_max_C'],theta_ja_K_W=NOLIGHT['theta_ja_K_W'],dark_current_vs_temperature='The figure reader does not follow the axis of the figure: it was not read.',cj_vs_vr='The figure reader does not follow the axis of the figure: it was not read.',**gaps))})


FULL = 'from the axis to half the sensitivity: half of the full angle that the sheet prints'
everlight_diode('PD15-22B/TR8','DPD-0000195 Rev.4','silicon PIN, 3.2 x 2.7 mm, black, near infrared',case('3227 (3.2 x 2.7 mm), 4 pads',[3.2,2.7,1.2],2,[[1,-1.65,.7,1.2,1.],[2,1.65,.7,1.2,1.],[3,1.65,-.7,1.2,1.],[4,-1.65,-.7,1.2,1.]],'',
    'four of 1.2 x 1, 2.1 between the columns and 1.4 between the centres of the rows, of a drawing without text; the numbers stand in the view from below'),'1=K 2=A 3=A 4=K',
    'dark_current_nA|3|//10|1|VR = 10 V, 25 C\nvr_max_V|2|//32|1|\npd_W|2|//150|0.001|25 C\ntemperature_min_C|2|-40//|1|operating\ntemperature_max_C|2|//85|1|operating\nwavelength_peak_nm|3|/940/|1|\nhalf_angle_deg|3|/130/|0.5|'+FULL+
    '\nphotocurrent_uA|3|4.2/6.5/|1|VR = 5 V, 25 C\nphotocurrent_at_mW_cm2|3|/1/|1|of photocurrent_uA\nphotocurrent_at_nm|3|/875/|1|of photocurrent_uA\nrise_time_ns|3|/10/|1|VR = 5 V, 1 kohm\nfall_time_ns|3|/10/|1|VR = 5 V, 1 kohm',[],
    dict(cj_pF='The sheet gives the capacitance only in a figure that was not read.',sensitivity_vs_wavelength='The figure of the sheet is a picture: it was not read.'),['Pins 1 and 4 are the cathode at one end, 2 and 3 the anode at the other.'])
everlight_diode('PD333-3B/H0/L2','DPD-0000063 Rev.4','silicon PIN, 5 mm round, black, near infrared',case('Radial, 5 mm round, 2.54 mm pitch',[6.2,6.2,8.9],6,text='Leaded part: the sheet draws leads at 2.54 mm pitch, no pads.',size='width over the rim and height without leads, maximum'),'1=A 2=K',
    'dark_current_nA|3|/5/30|1|VR = 10 V, 25 C\nvr_max_V|2|//32|1|\npd_W|2|//150|0.001|25 C\ntemperature_min_C|2|-25//|1|operating\ntemperature_max_C|2|//85|1|operating\nwavelength_peak_nm|3|/940/|1|\nhalf_angle_deg|3|/80/|0.5|'+FULL+
    '\nphotocurrent_uA|3|25/35/|1|VR = 5 V, 25 C\nphotocurrent_at_mW_cm2|3|/1/|1|of photocurrent_uA\nphotocurrent_at_nm|3|/940/|1|of photocurrent_uA\nrise_time_ns|3|/45/|1|VR = 10 V, 100 ohm\nfall_time_ns|3|/45/|1|VR = 10 V, 100 ohm',
    [(4,1,[(730.77,0),(1179.03,.0018)],'sensitivity_vs_wavelength','wavelength_nm','sensitivity_ratio',1,1,'relative to the peak','Spectral Sensitivity',{})],
    dict(cj_pF='The sheet gives no value without bias: 18 pF typically at 5 V.'),['The anode is the longer lead.'])
PT = dict(maker='Everlight',summary='phototransistor, {what}',rows='')
T['everlight/PT15-21C-TR8'] = dict(PT,family='Everlight PT15-21C',revision='DPT-0000294. Rev:5',pkg=case('1206 (3216 metric)',[3.2,1.5,1.3],2,pair(1.,1.5,1.6),'','two of 1 x 1.5, 2.6 between the centres, of a drawing that is a picture'),
    parts={'PT15-21C/TR8':dict(what='1206, flat, clear, visible and near infrared',pins='1=EMITTER 2=COLLECTOR',figures=[(4,0,[(400.04,.1035),(1091.95,.2003)],'sensitivity_vs_wavelength','wavelength_nm','sensitivity_ratio',1,1,'relative to the peak','Fig. 1 Spectral Sensitivity',{})],rows=transistor(30,5,20,'//100','VCE = 20 V, 25 C','//0.4','2 mA, 1 mW/cm2',R=3)+
        '\npd_W|3|//75|0.001|25 C|~\ntemperature_min_C|3|-40//|1|operating\ntemperature_max_C|3|//85|1|operating\nwavelength_peak_nm|3|/940/|1|\nphotocurrent_uA|3|0.1/0.3/|1000|VCE = 5 V, 25 C\nphotocurrent_at_mW_cm2|3|/1/|1|of photocurrent_uA',
        gaps=dict(NOLIGHT,photocurrent_at_nm='The sheet does not name the wavelength of its test.',rise_time_us='The sheet prints no switching time.'),
        notes=['The table puts the peak at 940 nm, the figure at about 900 nm.'])})
T['everlight/PT12-21B-TR8'] = dict(PT,family='Everlight PT12-21B',revision='DPT-0000044. Rev:6',pkg=case('1208 side view, 3.0 x 2.0 mm',[3.,2.,1.1],2,text='The sheet proposes three pads for the part on its side and does not say which side is up, so the end that is the collector is open.',size='nominal over the lens, maximum height'),
    parts={'PT12-21B/TR8':dict(what='light from the side, black, near infrared',pins='1=EMITTER 2=COLLECTOR',rows=transistor(30,5,50,'//100','VCE = 20 V, 25 C','//0.4','2 mA, 1 mW/cm2',R=3)+
        '\npd_W|3|//75|0.001|25 C|~\ntemperature_min_C|3|-25//|1|operating\ntemperature_max_C|3|//85|1|operating\nwavelength_peak_nm|3|/940/|1|\nphotocurrent_uA|3|0.30//|1000|VCE = 5 V, 25 C\nphotocurrent_at_mW_cm2|3|/1/|1|of photocurrent_uA',
        gaps=dict(NOLIGHT,photocurrent_at_nm='The sheet does not name the wavelength of its test.',rise_time_us='The sheet prints no switching time.',sensitivity_vs_wavelength='The figure of the sheet is a picture, not a drawing: it was not read.'))})
T['everlight/ALS-PT19-315C-L177-TR8_V8'] = dict(PT,family='Everlight ALS-PT19-315C',revision='DLS-0000039 Rev.8',pkg=case('0603 (1.7 x 0.8 mm)',[1.7,.8,.7],2,pair(.8,.8,.7),'','two of 0.8 x 0.8, 1.5 between the centres, of a drawing that is a picture'),
    parts={'ALS-PT19-315C/L177/TR8':dict(what='ambient light sensor, 0603, close to the response of the eye',pins='1=COLLECTOR 2=EMITTER',
        figures=[(5,0,None,'sensitivity_vs_wavelength','wavelength_nm','sensitivity_ratio',1,.01,'relative to the peak','Fig. 3 Spectral Response',{})],
        rows='vceo_V|3|//6.0|1|rated as the supply voltage|~\nveco_V|3|//0.5|1|rated as the negative limit of the supply voltage|~\ndark_current_nA|4|//0.1|1000|VCE = 10 V, 25 C\nvce_sat_V|4|//0.4|1|1000 lx\n'
             'photocurrent_visible_uA|4|140/520/|1|VCE = 5 V, standard illuminant A, 25 C\nphotocurrent_visible_at_lx|4|/1000/|1|of photocurrent_visible_uA\nwavelength_peak_nm|4|/630/|1|\n'
             'rise_time_us|4|/0.11/|1000|VCC = 5 V, 7.5 kohm\nfall_time_us|4|/0.22/|1000|VCC = 5 V, 7.5 kohm\ntemperature_min_C|3|-40//|1|operating\ntemperature_max_C|3|//85|1|operating',
        gaps=dict(NOLIGHT,pd_W='The sheet rates no power.',collector_max_mA='The sheet rates no current.'),
        notes=['Under white light of 6500 K the sheet gives 5 uA at least and 15 uA typically at 100 lx, 50 and 150 uA at 1000 lx.','The sheet asks for a supply of 2.5 to 5.5 V; its dark current is that at 10 V, beyond its own limit.'])})


def repeats(records):
    """{(MPN, curve): MPN that stands for it}: one maker prints one figure in the sheets of several parts. Two curves are the same drawing when they agree
    within the reading error, 1 % of the largest value or of the value on a logarithmic axis, at both ends and at 21 points between."""
    out,heads = {},[]
    for r in records:
        for k,c in r.get('curves',{}).items():
            scale = k=='dark_current_vs_temperature'
            def equal(q):
                a,b = c['points'],q['curves'][k]['points']
                if r['manufacturer']!=q['manufacturer'] or c['cond']!=q['curves'][k]['cond'] or max(abs(a[i][0]-b[i][0]) for i in (0,-1))>.01*(a[-1][0]-a[0][0]):
                    return False
                lo,hi = max(a[0][0],b[0][0]),min(a[-1][0],b[-1][0])
                read = lambda x,part:partlib.interpolate(part,k,x,logy=scale)
                return all(abs(read(x,r)-read(x,q))<=.01*(read(x,q)*2 if scale else max(p[1] for p in b)) for x in (lo+(hi-lo)*n/22 for n in range(23)))
            head = next((q for q,name in heads if name==k and equal(q)),None)
            if head:
                out[r['mpn'],k] = head['mpn']
            else:
                heads.append((r,k))
    return out


def mark():
    """Write same_as into the curves that repeat another, so that a fit counts a drawing once."""
    paths = {p:partlib.load(p) for kind in partlib.PHOTO_PINS for p in sorted((partlib.ROOT/kind).glob('*.json'))}
    found = repeats(paths.values())
    for p,r in paths.items():
        old = {k:c.pop('same_as',None) for k,c in r.get('curves',{}).items()}
        for k,c in r.get('curves',{}).items():
            if (r['mpn'],k) in found:
                c['same_as'] = found[r['mpn'],k]
        if any(old[k]!=c.get('same_as') for k,c in r.get('curves',{}).items()):
            partlib.write(p,r)


for sheet in (*D.values(),*T.values()):
    sheet['ratings'] = ('pd_W','vr_max_V','vceo_V','veco_V','collector_max_mA','temperature_min_C','temperature_max_C')


if __name__=='__main__':
    status = rowgen.main('photodiode',D,__doc__) or rowgen.main('phototransistor',T,__doc__)
    if '--show' not in sys.argv:
        mark()
    sys.exit(status)
