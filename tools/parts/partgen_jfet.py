# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of junction FETs (class jfet).

    partgen_jfet.py CACHE MPN... | all [--show]          rowgen.py describes the entries

A line of a sheet here is  name|page|min/typ/max|condition[|factor] ; an empty condition is the usual one of that fact (COND). Values are magnitudes.
"""
import sys

import rowgen

F = {}
COND = {'vgd_max_V':'absolute maximum, gate to drain and source, reverse','ig_max_mA':'absolute maximum, forward gate current','id_max_mA':'absolute maximum',
        'pd_W':'ambient 25 C','tj_max_C':'absolute maximum','theta_ja_K_W':'junction to ambient'}
MILLI = {'pd_W':'0.001'}
NOHOLE = 'Through hole: the sheet gives no hole pattern.'
NOFIG = 'The drain current figures could not be read from the page.'
NONE = 'The sheet has no such figure.'
NOISE = 'The sheet gives no noise voltage density.'
RDS = 'The sheet gives no on resistance.'
GFS = 'The sheet gives no transconductance at 1 kHz.'
THETA = 'The sheet gives no thermal resistance to ambient.'
NOLAND = 'The sheet draws the case without a land pattern.'
DSG,SDG = 'D S G','S D G'
TOP = 'Top view, y down, origin at the pattern centre.'


def table(text):
    out = []
    for l in text.split('\n'):
        name,page,values,*rest = l.split('|')
        cond,factor = (rest+['',''])[:2]
        out.append('|'.join([name,page,values,factor or MILLI.get(name,'1'),cond or COND.get(name,'')]))
    return '\n'.join(out)


def sheet(file,maker,family,revision,summary,text,parts,pkg,pins,figures=(),polarity='N',**gaps):
    F[file] = dict(maker=maker,family=family,revision=revision,rows=table(text),figures=list(figures),gaps=gaps,summary=summary,pkg=pkg,polarity=polarity,
                   parts={m:dict({'pins':pins,'figures':p.pop('fig',[])},**({'rows':table(p.pop('more'))} if 'more' in p else {}),**p) for m,p in parts.items()})


def on318(page):
    return dict(name='SOT-23-3 (TO-236-3, onsemi CASE 318)',body_mm=[2.9,1.3,1.11],lands_mm=[[1,-.95,.975,.56,.95],[2,.95,.975,.56,.95],[3,0,-.975,.56,.95]],
                loc=f'p. {page} case outline 318 "Recommended mounting footprint": pads 0.56 x 0.95 mm, pitch 0.95, 2.90 mm over the pad rows. Body nominal, height maximum',note=TOP)


def wide(name,body,page):
    return dict(name=name,body_mm=body,lands_mm=[[1,-.95,1.1,1.0,1.4],[2,.95,1.1,1.0,1.4],[3,0,-1.1,1.0,1.4]],
                loc=f'p. {page} Figure 17 land pattern: pads 1.00 x 1.40 mm, 1.90 between the outer two, rows 2.20 apart. Body nominal, height maximum',note=TOP)


def sc59(page):
    return dict(name='SC-59 (CP3, onsemi CASE 318BJ)',body_mm=[2.9,1.5,1.35],lands_mm=[[1,-.95,1.2,.8,1.0],[2,.95,1.2,.8,1.0],[3,0,-1.2,.8,1.0]],
                loc=f'p. {page} case outline 318BJ "Recommended soldering footprint": pads 0.80 x 1.00 mm, pitch 0.95, 3.40 mm over the pad rows. Body the middle of the limits, height maximum',note=TOP)


def bare(name,body,page,why=NOLAND):
    return dict(name=name,body_mm=body,loc=f'p. {page} package outline, body the middle of the limits, height maximum',nolands=why)


def plain(name,page,why='The sheet names the case and draws no outline.'):
    return dict(name=name,loc=f'p. {page} ordering information',nolands=why)


def transfer(page,i,at,cond,title,sx=-1,sy=1,**opt):
    return (page,i,at,'id_vs_vgs','vgs_V','id_mA',sx,sy,cond,title,dict(zero=True,**({'high':0} if sx<0 else {}),**opt))


def output(page,i,at,cond,title,sign=1,**opt):
    return (page,i,at,'id_vs_vds','vds_V','id_mA',sign,sign,cond,title,dict(zero=True,**opt))


# --- onsemi
ON = 'onsemi'
sheet('onsemi/mmbfj113-d',ON,'onsemi MMBFJ111 to 113 and J111 to 113, N-channel JFET switch','March, 2023 − Rev. 5','N-channel JFET switch, 35 V',"""vgd_max_V|1|//35
ig_max_mA|1|//50
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 15 V reverse, VDS 0
crss_pF|2|//5.0|drain-gate off capacitance, VDS 0, VGS -10 V, 1 MHz""",
 {'MMBFJ111':dict(more='pd_W|1|//350\ntheta_ja_K_W|1|//357\nvgs_off_V|2|3.0//10|VDS 5 V, ID 1 µA\nidss_mA|2|20//|VDS 15 V\nrds_on_ohm|2|//30|VGS 0, VDS up to 0.1 V',
    gaps=dict(id_vs_vgs='The curves are of parts with a cut-off voltage up to 3.0 V, the low limit of this type.',id_vs_vds='The curves are of a part with a cut-off voltage of 2.0 V, below this type.')),
  'MMBFJ112':dict(more='pd_W|1|//350\ntheta_ja_K_W|1|//357\nvgs_off_V|2|1.0//5.0|VDS 5 V, ID 1 µA\nidss_mA|2|5.0//|VDS 15 V\nrds_on_ohm|2|//50|VGS 0, VDS up to 0.1 V',
    fig=[transfer(3,2,(-.2342,32.08),'VDS 15 V, 25 C, a part with VGS(off) 3.0 V','Figure 3')]),
  'MMBFJ113':dict(more='pd_W|1|//350\ntheta_ja_K_W|1|//357\nvgs_off_V|2|0.5//3.0|VDS 5 V, ID 1 µA\nidss_mA|2|2.0//|VDS 15 V\nrds_on_ohm|2|//100|VGS 0, VDS up to 0.1 V',
    fig=[transfer(3,2,(-.6103,8.197),'VDS 15 V, 25 C, a part with VGS(off) 2.0 V','Figure 3')]),
  'J113':dict(more='pd_W|1|//625\ntheta_ja_K_W|1|//200\nvgs_off_V|2|0.5//3.0|VDS 5 V, ID 1 µA\nidss_mA|2|2.0//|VDS 15 V\nrds_on_ohm|2|//100|VGS 0, VDS up to 0.1 V',
    fig=[transfer(3,2,(-.6103,8.197),'VDS 15 V, 25 C, a part with VGS(off) 2.0 V','Figure 3')],pkg=bare('TO-92-3 (onsemi CASE 135AN)',[4.76,3.62,5.33],7,NOHOLE))},
 on318(9),DSG,gfs_S='The sheet gives the transconductance only in figures.',ciss_pF='The sheet gives the drain-gate and source-gate capacitances, 28 pF together on and 5 pF each off, all maxima.',
 noise_nV_rtHz='Only in Figure 12.',id_vs_vds='Figure 1 is cut at 10 mA, below the curve at VGS 0.')
sheet('lcsc/C464218',ON,'onsemi MMBFJ108 and J109, N-channel JFET switch','October-2017, Rev. 3','N-channel JFET switch, 25 V, 8 ohm',"""vgd_max_V|1|//25
ig_max_mA|1|//10
tj_max_C|1|//150
pd_W|2|//350
theta_ja_K_W|2|//357
igss_nA|2|//3.0|VGS 15 V reverse, VDS 0
vgs_off_V|2|3.0//10.0|VDS 15 V, ID 10 nA
idss_mA|2|80//|VDS 15 V
rds_on_ohm|2|//8.0|VGS 0, VDS up to 0.1 V
crss_pF|2|//15|drain-gate off capacitance, VDS 0, VGS -10 V, 1 MHz""",{'MMBFJ108':{}},wide('SOT-23-3 (SuperSOT-3, Fairchild MA03B)',[2.92,1.4,1.12],7),DSG,
 [output(3,0,(.4632,69.03),'VGS 0, 25 C, a part with VGS(off) 5.0 V; the frame ends at 100 mA','Figure 3')],
 gfs_S='The sheet gives the transconductance only in a figure.',ciss_pF='The sheet gives the drain-gate and source-gate capacitances, 85 pF together on and 15 pF each off, all maxima.',
 noise_nV_rtHz='Only in Figure 8.',id_vs_vgs=NONE)
sheet('onsemi/mmbf4391lt1-d',ON,'onsemi MMBF4391 to 4393, N-channel JFET switch','July, 2025 − Rev. 14','N-channel JFET switch, 30 V',"""vgd_max_V|1|//30
ig_max_mA|1|//50
pd_W|1|//225
theta_ja_K_W|1|//556
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 15 V reverse, VDS 0
ciss_pF|2|//14|VDS 0, VGS -15 V, 1 MHz
crss_pF|2|//3.5|VDS 0, VGS -12 V, 1 MHz""",
 {'MMBF4391LT1G':dict(more='vgs_off_V|2|4.0//10|VDS 15 V, ID 10 nA\nidss_mA|2|50//150|VDS 15 V\nrds_on_ohm|2|//30|VGS 0, ID 1 mA'),
  'MMBF4392LT1G':dict(more='vgs_off_V|2|2.0//5.0|VDS 15 V, ID 10 nA\nidss_mA|2|25//75|VDS 15 V\nrds_on_ohm|2|//60|VGS 0, ID 1 mA'),
  'MMBF4393LT1G':dict(more='vgs_off_V|2|0.5//3.0|VDS 15 V, ID 10 nA\nidss_mA|2|5.0//30|VDS 15 V\nrds_on_ohm|2|//100|VGS 0, ID 1 mA')},on318(7),DSG,
 gfs_S='The sheet gives the transconductance only over the current, in Figure 6.',noise_nV_rtHz=NOISE,id_vs_vgs=NONE,id_vs_vds=NONE)
sheet('onsemi/mmbf5457-d',ON,'onsemi MMBF5457, general purpose N-channel JFET','January, 2023 − Rev. 1','general purpose N-channel JFET, 25 V',"""vgd_max_V|1|//25
ig_max_mA|1|//10
tj_max_C|1|//150
pd_W|1|//350
theta_ja_K_W|1|//556
igss_nA|2|//1.0|VGS 15 V reverse, VDS 0
vgs_off_V|2|0.5//6.0|VDS 15 V, ID 10 nA
idss_mA|2|1.0/3.0/5.0|VDS 15 V
gfs_S|2|1000//5000|VDS 15 V, VGS 0, 1 kHz|1e-6
ciss_pF|2|/4.5/7.0|VDS 15 V, VGS 0, 1 MHz
crss_pF|2|/1.5/3.0|VDS 15 V, VGS 0, 1 MHz""",{'MMBF5457':{}},on318(6),DSG,rds_on_ohm=RDS,noise_nV_rtHz=NOISE,id_vs_vgs=NOFIG,id_vs_vds=NOFIG)
sheet('onsemi/mmbfj310-d',ON,'onsemi MMBFJ309 and MMBFJ310, N-channel RF JFET','Rev. 1.5','N-channel RF JFET, 25 V',"""vgd_max_V|2|//25
ig_max_mA|2|//10
tj_max_C|2|//150
pd_W|2|//350
theta_ja_K_W|2|//357
igss_nA|3|//1.0|VGS 15 V reverse, VDS 0
crss_pF|3|/2.0/2.5|drain-gate capacitance, VDS 0, VGS -10 V, 1 MHz
noise_nV_rtHz|3|/6.0/|VDS 10 V, ID 10 mA, 100 Hz""",
 {'MMBFJ309':dict(more='vgs_off_V|3|1.0//4.0|VDS 10 V, ID 1 nA\nidss_mA|3|12//30|VDS 10 V\ngfs_S|3|10000//20000|VDS 10 V, ID 10 mA, 1 kHz|1e-6'),
  'MMBFJ310':dict(more='vgs_off_V|3|2.0//6.5|VDS 10 V, ID 1 nA\nidss_mA|3|24//60|VDS 10 V\ngfs_S|3|8000//18000|VDS 10 V, ID 10 mA, 1 kHz|1e-6')},
 wide('SOT-23-3 (TO-236, Fairchild MA03D)',[2.92,1.3,1.2],7),DSG,
 rds_on_ohm=RDS,ciss_pF='The sheet gives the drain-gate and the source-gate capacitance, 4.1 pF typical and 5.0 pF maximum at VGS -10 V.',id_vs_vgs=NOFIG,id_vs_vds=NOFIG)
sheet('onsemi/mmbfj175lt1-d',ON,'onsemi MMBFJ175, P-channel JFET switch','October, 2024 − Rev. 8','P-channel JFET switch, 25 V',"""vgd_max_V|1|//25
pd_W|1|//225
theta_ja_K_W|1|//556
tj_max_C|1|//150
igss_nA|1|//1.0|VGS 20 V reverse, VDS 0
vgs_off_V|1|3.0//6.0|VDS 15 V, ID 10 nA
idss_mA|1|7.0//60|VDS 15 V
rds_on_ohm|1|//125|ID 500 µA
ciss_pF|1|//11|VDS 0, VGS 10 V, 1 MHz
crss_pF|1|//5.5|VDS 0, VGS 10 V, 1 MHz""",{'MMBFJ175LT1G':{}},on318(2),DSG,(),'P',ig_max_mA='The sheet gives no limit of the gate current.',gfs_S=GFS,noise_nV_rtHz=NOISE,id_vs_vgs=NONE,id_vs_vds=NONE)
sheet('onsemi/mmbfj177lt1-d',ON,'onsemi MMBFJ177, P-channel JFET switch','October, 2024 − Rev. 9','P-channel JFET switch, 25 V',"""vgd_max_V|1|//25
pd_W|1|//225
theta_ja_K_W|1|//556
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 20 V reverse, VDS 0
vgs_off_V|2|0.8//2.5|VDS 15 V, ID 10 nA
idss_mA|2|1.5//20|VDS 15 V
rds_on_ohm|2|//300|ID 500 µA
ciss_pF|2|//11|VDS 0, VGS 10 V, 1 MHz
crss_pF|2|//5.5|VDS 0, VGS 10 V, 1 MHz""",{'MMBFJ177LT1G':{}},on318(3),DSG,[output(2,0,(-6.238,-7.364),'VGS 0, 25 C','Figure 1',-1)],'P',
 ig_max_mA='The sheet gives no limit of the gate current.',gfs_S=GFS,noise_nV_rtHz=NOISE,id_vs_vgs=NONE)
sheet('onsemi/mmbfj270-d',ON,'onsemi MMBFJ270, P-channel JFET switch','May, 2022 − Rev. 2','P-channel JFET switch, 30 V',"""vgd_max_V|1|//30
ig_max_mA|1|//50
pd_W|1|//225
theta_ja_K_W|1|//556
tj_max_C|1|//150
igss_nA|2|//200|VGS 20 V reverse, VDS 0|0.001
vgs_off_V|2|0.5//2.0|VDS 15 V, ID 1 nA
idss_mA|2|2.0//15|VDS 15 V
gfs_S|2|6000//15000|VDS 15 V, VGS 0, 1 kHz|1e-6""",{'MMBFJ270':{}},on318(4),DSG,
 [transfer(3,3,(1.26,3.883),'VDS 15 V, 25 C, a part with VGS(off) 2.5 V, above the 2.0 V of the table','Figure 4',1)],'P',rds_on_ohm='Only in Figure 2.',
 ciss_pF='The sheet gives no capacitance.',crss_pF='The sheet gives no capacitance.',noise_nV_rtHz=NOISE,id_vs_vds='Figure 1 is of a part with a cut-off voltage of 4.5 V, above this type.')
sheet('onsemi/mmbf4117-d',ON,'onsemi MMBF4117, low current N-channel JFET','February 2022 − Rev. 2','low leakage N-channel JFET, 40 V, IDSS below 0.1 mA',"""vgd_max_V|1|//40
ig_max_mA|1|//50
pd_W|1|//225
theta_ja_K_W|1|//556
tj_max_C|1|//150
igss_nA|1|//10|VGS 20 V reverse, VDS 0|0.001
vgs_off_V|1|0.6//1.8|VDS 10 V, ID 1 nA
idss_mA|1|30//90|VDS 10 V|0.001
gfs_S|1|70//210|VDS 10 V, VGS 0, 1 kHz|1e-6
ciss_pF|1|//3.0|VDS 10 V, VGS 0, 1 kHz as printed
crss_pF|1|//1.5|VDS 10 V, VGS 0, 1 MHz""",{'MMBF4117':{}},on318(4),SDG,
 [(2,3,(-.2132,41.33),'id_vs_vgs','vgs_V','id_mA',-1,.001,'VDS 10 V, 25 C, a part with VGS(off) 1 V','Figure 4',dict(zero=True,high=0)),
  (3,1,(3.516,55.79),'id_vs_vds','vds_V','id_mA',1,.001,'VGS 0, 25 C, a part with VGS(off) 0.8 V','Figure 8',dict(zero=True))],rds_on_ohm=RDS,noise_nV_rtHz='Only in Figure 12.')
F['onsemi/mmbf4117-d']['ambiguities'] = [('condition','ciss_pF','The table prints 1.0 kHz for the input capacitance and 1.0 MHz for the reverse transfer capacitance on the next line; one of them may be a misprint.','each as printed')]
sheet('onsemi/mmbf4416a-d',ON,'onsemi MMBF4416A, N-channel RF JFET','August, 2022 − Rev. 2','N-channel RF JFET, 35 V',"""vgd_max_V|1|//35
ig_max_mA|1|//10
pd_W|2|//225
theta_ja_K_W|2|//556
tj_max_C|1|//150
igss_nA|2|//100|VGS 20 V reverse, VDS 0|0.001
vgs_off_V|2|2.5//6.0|VDS 15 V, ID 1 nA
idss_mA|2|5//15|VDS 15 V (the sheet prints VGS = 15 V)
gfs_S|2|4500//7500|VDS 15 V, VGS 0, 1 kHz|1e-6
ciss_pF|2|//4.0|VDS 15 V, VGS 0, 1 MHz
crss_pF|2|//0.8|VDS 15 V, VGS 0, 1 MHz""",{'MMBF4416A':{}},plain('SOT-23-3 (onsemi CASE 318BM)',1),DSG,rds_on_ohm=RDS,noise_nV_rtHz=NOISE,id_vs_vgs=NONE,id_vs_vds=NONE)
sheet('onsemi/mmbf5103-d',ON,'onsemi MMBF5103, N-channel JFET switch','January, 2022 − Rev. 2','N-channel JFET switch, 40 V',"""vgd_max_V|1|//40
ig_max_mA|1|//50
pd_W|1|//350
theta_ja_K_W|1|//357
tj_max_C|1|//150
igss_nA|1|//200|VGS 15 V reverse, VDS 0|0.001
vgs_off_V|1|1.2//2.7|VDS 20 V, ID 1 nA
idss_mA|1|10//40|VDS 15 V
ciss_pF|1|//16|VDS 15 V, VGS 0, 1 MHz
crss_pF|1|//6|VGS -15 V, 1 MHz; the sheet names no VDS""",{'MMBF5103':{}},on318(2),DSG,rds_on_ohm=RDS,gfs_S=GFS,noise_nV_rtHz=NOISE,id_vs_vgs=NONE,id_vs_vds=NONE)
sheet('onsemi/mmbf5486-d',ON,'onsemi MMBF5484 to 5486, N-channel RF JFET','January, 2026 − Rev. 4','N-channel RF JFET, 25 V',"""vgd_max_V|1|//25
ig_max_mA|1|//10
pd_W|1|//225
theta_ja_K_W|1|//556
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 20 V reverse, VDS 0
ciss_pF|2|//5.0|VDS 15 V, VGS 0, 1 MHz
crss_pF|2|//1.0|VDS 15 V, VGS 0, 1 MHz""",
 {'MMBF5484':dict(more='vgs_off_V|2|0.3//3.0|VDS 15 V, ID 10 nA\nidss_mA|2|1.0//5.0|VDS 15 V\ngfs_S|2|3000//6000|VDS 15 V, VGS 0, 1 kHz|1e-6'),
  'MMBF5485':dict(more='vgs_off_V|2|0.5//4.0|VDS 15 V, ID 10 nA\nidss_mA|2|4.0//10|VDS 15 V\ngfs_S|2|3500//7000|VDS 15 V, VGS 0, 1 kHz|1e-6')},on318(8),DSG,
 rds_on_ohm=RDS,noise_nV_rtHz=NOISE,id_vs_vgs=NOFIG,id_vs_vds=NOFIG)
AM = dict(rds_on_ohm=RDS,noise_nV_rtHz='The sheet gives a noise figure in dB, no voltage density.',theta_ja_K_W=THETA)
sheet('onsemi/cph3910-d',ON,'onsemi CPH3910, low noise N-channel RF JFET','February, 2022 − Rev. 2','low noise N-channel RF JFET, 25 V, 40 mS',"""vgd_max_V|1|//25
ig_max_mA|1|//10
id_max_mA|1|//50
pd_W|1|//400
tj_max_C|1|//150
igss_nA|1|//1.0|VGS 10 V reverse, VDS 0
vgs_off_V|1|0.6/1.2/1.8|VDS 5 V, ID 100 µA
idss_mA|1|20//40|VDS 5 V
gfs_S|1|30/40/|VDS 5 V, VGS 0, 1 kHz|0.001
ciss_pF|1|/6.0/|VDS 5 V, VGS 0, 1 MHz
crss_pF|1|/2.3/|VDS 5 V, VGS 0, 1 MHz""",{'CPH3910-TL-E':{}},bare('SOT-23-3 (CPH3, onsemi CASE 318BA)',[2.9,1.6,.95],4),SDG,
 [transfer(2,2,(-.06004,27.28),'VDS 5 V, a part with IDSS 30 mA','Figure 3'),output(2,1,(4.502,29.17),'VGS 0, 25 C','Figure 2')],**AM)
sheet('onsemi/nsvj2394sa3-d',ON,'onsemi NSVJ2394SA3, low noise N-channel RF JFET','March, 2024 − Rev. 1','low noise N-channel RF JFET for vehicles, 15 V, 38 mS',"""vgd_max_V|1|//15
ig_max_mA|1|//10
id_max_mA|1|//50
pd_W|1|//200
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 10 V reverse, VDS 0
vgs_off_V|2|0.3/0.7/1.5|VDS 5 V, ID 100 µA
idss_mA|2|10//32|VDS 5 V
gfs_S|2|20/38/|VDS 5 V, VGS 0, 1 kHz|0.001
ciss_pF|2|/10/|VDS 5 V, VGS 0, 1 MHz
crss_pF|2|/2.9/|VDS 5 V, VGS 0, 1 MHz""",{'NSVJ2394SA3T1G':{}},sc59(5),SDG,
 [transfer(3,2,(-.2367,7.923),'VDS 5 V, a part with IDSS 15 mA','Figure 3'),output(3,0,(1.023,13.7),'VGS 0, 25 C','Figure 1')],**AM)
sheet('onsemi/2sk932-d',ON,'onsemi 2SK932, low noise N-channel RF JFET','December, 2022 − Rev. 4','low noise N-channel RF JFET, 15 V, 50 mS',"""vgd_max_V|1|//15
ig_max_mA|1|//10
id_max_mA|1|//50
pd_W|1|//200
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 10 V reverse, VDS 0
vgs_off_V|2|0.2/0.6/1.4|VDS 5 V, ID 100 µA
gfs_S|2|25/50/|VDS 5 V, VGS 0, 1 kHz|0.001
ciss_pF|2|/10/|VDS 5 V, VGS 0, 1 MHz
crss_pF|2|/3.0/|VDS 5 V, VGS 0, 1 MHz""",
 {'2SK932-23-TB-E':dict(more='idss_mA|2|10.0//17.0|VDS 5 V, rank 23',fig=[output(3,1,(4.478,13.),'VGS 0, 25 C','Figure 2')]),
  '2SK932-24-TB-E':dict(more='idss_mA|2|14.5//24.0|VDS 5 V, rank 24',gaps=dict(id_vs_vds='The curves are of a part with an IDSS below 14 mA, under this rank.'))},sc59(5),SDG,
 [transfer(3,2,(-.2215,6.874),'VDS 5 V, a part with IDSS 15 mA','Figure 3')],**AM)
sheet('onsemi/2sk3557-d',ON,'onsemi 2SK3557, low noise N-channel RF JFET','September, 2024 − Rev. 3','low noise N-channel RF JFET, 15 V, 35 mS',"""vgd_max_V|1|//15
ig_max_mA|1|//10
id_max_mA|1|//50
pd_W|1|//200
tj_max_C|1|//150
igss_nA|2|//1.0|VGS 10 V reverse, VDS 0
vgs_off_V|2|0.3/0.7/1.5|VDS 5 V, ID 100 µA
gfs_S|2|24/35/|VDS 5 V, VGS 0, 1 kHz|0.001
ciss_pF|2|/10.0/|VDS 5 V, VGS 0, 1 MHz
crss_pF|2|/2.9/|VDS 5 V, VGS 0, 1 MHz""",
 {'2SK3557-6-TB-E':dict(more='idss_mA|2|10.0//20.0|VDS 5 V, rank 6',fig=[transfer(3,2,(-.2804,6.743),'VDS 5 V, a part with IDSS 15 mA','Figure 3'),output(3,0,(1.023,13.7),'VGS 0, 25 C','Figure 1')]),
  '2SK3557-7-TB-E':dict(more='idss_mA|2|16.0//32.0|VDS 5 V, rank 7',fig=[transfer(3,2,(-.4049,5.993),'VDS 5 V, a part with IDSS 20 mA','Figure 3')],
     gaps=dict(id_vs_vds='The curves are of a part with an IDSS of about 15 mA, below this rank.'))},sc59(6),SDG,**AM)
BF = bare('TO-92-3 (TO-226, onsemi CASE 29-11)',[4.83,3.69,5.33],7,NOHOLE)
sheet('onsemi/bf245a-d',ON,'onsemi BF245, N-channel VHF and UHF JFET','June, 2001 – Rev. 0','N-channel VHF JFET, 30 V',"""vgd_max_V|2|//30
ig_max_mA|2|//10
id_max_mA|2|//100
pd_W|2|//350
tj_max_C|2|//150
igss_nA|2|//5.0|VGS 20 V reverse, VDS 0
vgs_off_V|2|0.5//8.0|VDS 15 V, ID 10 nA, all groups together
gfs_S|3|3.0//6.5|VDS 15 V, VGS 0, 1 kHz|0.001
ciss_pF|3|/3.0/|VDS 20 V, VGS -1 V
crss_pF|3|/0.7/|VDS 20 V, VGS -1 V, 1 MHz""",
 {'BF245A':dict(more='idss_mA|2|2.0//6.5|VDS 15 V, group A\nvgs_200uA_V|2|0.4//2.2|gate voltage at VDS 15 V, ID 200 µA'),
  'BF245B':dict(more='idss_mA|2|6.0//15|VDS 15 V, group B\nvgs_200uA_V|2|1.6//3.8|gate voltage at VDS 15 V, ID 200 µA')},BF,'G S D',
 rds_on_ohm=RDS,noise_nV_rtHz=NOISE,theta_ja_K_W=THETA,id_vs_vgs=NONE,id_vs_vds=NONE)

# --- NXP
NXP = 'NXP'
SOT23 = lambda page:bare('SOT-23-3 (TO-236AB, NXP SOT23)',[2.9,1.3,1.1],page)
sheet('nxp/BF862',NXP,'NXP BF862, low noise N-channel JFET','2000 Jan 05','low noise N-channel JFET, 20 V, 45 mS, 0.8 nV/√Hz',"""vgd_max_V|3|//20
ig_max_mA|3|//10
id_max_mA|3|//40
pd_W|3|//300|soldering point of the gate up to 90 C
tj_max_C|3|//150
theta_js_K_W|3|/200/|junction to the soldering point of the gate lead
igss_nA|4|//1|VGS 15 V reverse, VDS 0
vgs_off_V|4|0.3/0.8/1.2|VDS 8 V, ID 1 µA
idss_mA|4|10//25|VDS 8 V
gfs_S|4|35/45/|VDS 8 V, VGS 0|0.001
ciss_pF|4|/10/|VDS 8 V, VGS 0, 1 MHz
crss_pF|4|/1.9/|VDS 8 V, VGS 0, 1 MHz
noise_nV_rtHz|4|/0.8/|VDS 8 V, VGS 0, 100 kHz""",{'BF862':{}},SOT23(8),SDG,
 [transfer(6,0,(-.2376,8.786),'VDS 8 V, 25 C, typical part','Fig. 7'),output(6,1,(3.727,16.39),'VGS 0, 25 C','Fig. 8')],
 rds_on_ohm=RDS,theta_ja_K_W='The sheet gives the thermal resistance to the soldering point of the gate lead.')
sheet('nxp/BF545',NXP,'NXP BF545, N-channel JFET','Rev. 4 — 15 September 2011','N-channel JFET, 30 V',"""vgd_max_V|3|//30
ig_max_mA|3|//10
pd_W|3|//250|ambient up to 25 C, on a printed board
tj_max_C|3|//150
theta_ja_K_W|3|/500/|junction to ambient, on a printed board
igss_nA|4|/0.5/1000|VGS 20 V reverse, VDS 0|0.001
gfs_S|4|3//6.5|VDS 15 V, VGS 0|0.001
ciss_pF|5|/3/|VDS 15 V, VGS 0, 1 MHz
crss_pF|5|/0.9/|VDS 15 V, VGS 0, 1 MHz""",
 {'BF545A':dict(more='vgs_off_V|4|0.4//2.2|VDS 15 V, ID 200 µA\nidss_mA|4|2//6.5|VDS 15 V',
    fig=[transfer(6,3,(-.7811,1.657),'VDS 15 V, 25 C','Fig 7'),output(6,2,(5.966,4.23),'VGS 0, 25 C','Fig 6')]),
  'BF545B':dict(more='vgs_off_V|4|1.6//3.8|VDS 15 V, ID 200 µA\nidss_mA|4|6//15|VDS 15 V',
    fig=[transfer(7,1,(-1.869,4.247),'VDS 15 V, 25 C','Fig 9'),output(7,0,(5.404,11.75),'VGS 0, 25 C','Fig 8')])},SOT23(12),SDG,
 rds_on_ohm='Only over the cut-off voltage, in Fig 5.',noise_nV_rtHz='Only in a figure.')
sheet('nxp/PMBFJ308',NXP,'NXP PMBFJ308 to 310, N-channel RF JFET','Rev. 4 — 20 September 2011','N-channel RF JFET, 25 V',"""vgd_max_V|3|//25
ig_max_mA|3|//50
pd_W|3|//250|ambient up to 25 C, on a printed board
tj_max_C|3|//150
theta_ja_K_W|3|/500/|junction to ambient, on a printed board
igss_nA|4|//1|VGS 15 V reverse, VDS 0
gfs_S|4|10//|VDS 10 V, ID 10 mA|0.001
rds_on_ohm|4|/50/|VGS 0, VDS 0.1 V
ciss_pF|4|/6/|VDS 10 V, VGS 0
crss_pF|4|/1.3/2.5|VDS 0, VGS -10 V, 1 MHz
noise_nV_rtHz|4|/6/|VDS 10 V, ID 10 mA, 100 Hz""",
 {'PMBFJ308':dict(more='vgs_off_V|4|1//6.5|VDS 10 V, ID 1 µA\nidss_mA|4|12//60|VDS 10 V',
    fig=[transfer(6,1,(-.5005,5.97),'VDS 10 V, 25 C','Fig 7'),output(6,0,(5.902,12.92),'VGS 0, 25 C','Fig 6')]),
  'PMBFJ309':dict(more='vgs_off_V|4|1//4|VDS 10 V, ID 1 µA\nidss_mA|4|12//30|VDS 10 V',
    fig=[transfer(6,3,(-.5836,6.959),'VDS 10 V, 25 C','Fig 9'),output(6,2,(3.852,14.87),'VGS 0, 25 C','Fig 8')]),
  'PMBFJ310':dict(more='vgs_off_V|4|2//6.5|VDS 10 V, ID 1 µA\nidss_mA|4|24//60|VDS 10 V',
    fig=[transfer(7,1,(-1.204,15.59),'VDS 10 V, 25 C','Fig 11'),output(7,0,(5.31,34.81),'VGS 0, 25 C','Fig 10')])},SOT23(11),SDG)
sheet('nxp/PMBFJ111',NXP,'NXP PMBFJ111 to 113, N-channel JFET switch','Rev. 4 — 20 September 2011','N-channel JFET switch, 40 V',"""vgd_max_V|2|//40
ig_max_mA|2|//50
pd_W|2|//300|ambient up to 25 C, on a ceramic substrate
tj_max_C|2|//150
theta_ja_K_W|2|/430/|junction to ambient, on a ceramic substrate
igss_nA|3|//1|VGS 15 V reverse, VDS 0
ciss_pF|3|/22/28|VDS 0, VGS 0, 1 MHz
ciss_10V_pF|3|/6/|VDS 0, VGS -10 V, 1 MHz
crss_pF|3|/3/|the sheet states no test condition""",
 {'PMBFJ111':dict(more='vgs_off_V|3|3//10|VDS 5 V, ID 1 µA\nidss_mA|3|20//|VDS 15 V\nrds_on_ohm|3|//30|VGS 0, VDS 0.1 V'),
  'PMBFJ112':dict(more='vgs_off_V|3|1//5|VDS 5 V, ID 1 µA\nidss_mA|3|5//|VDS 15 V\nrds_on_ohm|3|//50|VGS 0, VDS 0.1 V'),
  'PMBFJ113':dict(more='vgs_off_V|3|0.5//3|VDS 5 V, ID 1 µA\nidss_mA|3|2//|VDS 15 V\nrds_on_ohm|3|//100|VGS 0, VDS 0.1 V')},SOT23(5),DSG,
 gfs_S='The sheet gives no transconductance.',noise_nV_rtHz=NOISE,id_vs_vgs=NONE,id_vs_vds=NONE)

# --- Toshiba
TOS = 'Toshiba'
IMAGE = 'The figures are pictures, not lines that can be read.'
NF = dict(rds_on_ohm=RDS,noise_nV_rtHz='The sheet gives a noise figure in dB, no voltage density.',theta_ja_K_W=THETA,id_vs_vgs=IMAGE,id_vs_vds=IMAGE)
MINI = bare('SC-59 (TO-236MOD, Toshiba S-MINI)',[2.9,1.5,1.3],1)
sheet('lcsc/C2999170',TOS,'Toshiba 2SK208, N-channel JFET for audio and impedance conversion','2014-03-01','N-channel JFET, 50 V',"""vgd_max_V|1|//50
ig_max_mA|1|//10
pd_W|1|//100
tj_max_C|1|//125
igss_nA|1|//1.0|VGS 30 V reverse, VDS 0
vgs_off_V|1|0.4//5.0|VDS 10 V, ID 0.1 µA
gfs_S|1|1.2//|VDS 10 V, VGS 0, 1 kHz|0.001
ciss_pF|1|/8.2/|VDS 10 V, VGS 0, 1 MHz
crss_pF|1|/2.6/|VGD -10 V, ID 0, 1 MHz""",
 {'2SK208-'+g:dict(more=f'idss_mA|1|{r}|VDS 10 V, group {g}',printed='2SK208') for g,r in (('Y','1.2//3.0'),('GR','2.6//6.5'))},MINI,SDG,**NF)
sheet('lcsc/C17194931',TOS,'Toshiba 2SK209, low noise N-channel JFET for audio','2014-03-01','low noise N-channel JFET, 50 V, 15 mS',"""vgd_max_V|1|//50
ig_max_mA|1|//10
pd_W|1|//150
tj_max_C|1|//125
igss_nA|1|//1.0|VGS 30 V reverse, VDS 0
vgs_off_V|1|0.2//1.5|VDS 10 V, ID 0.1 µA
gfs_S|1|4.0/15/|VDS 10 V, VGS 0, 1 kHz|0.001
ciss_pF|1|/13/|VDS 10 V, VGS 0, 1 MHz
crss_pF|1|/3/|VDG 10 V, ID 0, 1 MHz""",
 {'2SK209-'+g:dict(more=f'idss_mA|1|{r}|VDS 10 V, group {g}',printed='2SK209') for g,r in (('GR','2.6//6.5'),('BL','6.0//14'))},bare('SC-59 (TO-236, Toshiba S-MINI)',[2.9,1.5,1.3],1),SDG,**NF)

# --- UTC
sheet('lcsc/C171542','UTC (Unisonic)','UTC 2SK508, N-channel RF JFET','QW-R206-101.C','N-channel RF JFET, 15 V',"""vgd_max_V|2|//15
ig_max_mA|2|//5
id_max_mA|2|//50
pd_W|2|//200
tj_max_C|2|//150
igss_nA|2|//1.0|VGS 10 V reverse, VDS 0
vgs_off_V|2|0.6/1.4/3.5|VDS 5 V, ID 10 µA
gfs_S|2|14/26/|VDS 5 V, VGS 0, 1 kHz|0.001
ciss_pF|2|/4.8/|VDS 5 V, ID 10 mA, 1 MHz
crss_pF|2|/1.6/|VDS 5 V, ID 10 mA, 1 MHz""",
 {'2SK508G-K51-AE3-R':dict(more='idss_mA|2|10//20|VDS 5 V, group K51',printed='2SK508G-xxx-AE3-R',gaps=dict(id_vs_vds='The curves are of a part with an IDSS of 36 mA, above this group.')),
  '2SK508G-K53-AE3-R':dict(more='idss_mA|2|25//50|VDS 5 V, group K53',printed='2SK508G-xxx-AE3-R',fig=[output(3,1,(6.16,33.03),'VGS 0; the drawn curve starts at 1.9 V','Drain Current vs. Drain-Source Voltage')])},
 plain('SOT-23-3 (TO-236, UTC)',1),SDG,rds_on_ohm=RDS,noise_nV_rtHz=NOISE,theta_ja_K_W=THETA,id_vs_vgs=NONE)

# --- Texas Instruments
sheet('lcsc/C2940502','Texas Instruments','Texas Instruments JFE150, ultra-low noise N-channel JFET','ZHCSLR8A','ultra-low noise N-channel JFET with clamp diodes at the gate, 40 V, 68 mS',"""vgd_max_V|4|//40
ig_max_mA|4|//20
id_max_mA|4|//50
tj_max_C|4|//150
theta_ja_K_W|4|/197.1/
igss_nA|5|/0.2/10|gate current at VDS 2 V, VGS -0.7 V, clamps at 5 V and -5 V|0.001
vgs_off_V|5|0.9/1.2/1.5|VDS 10 V, ID 0.1 µA
idss_mA|5|24/35/46|VDS 10 V
gfs_S|5|55/68/80|VDS 10 V, VGS 0|0.001
ciss_pF|5|/24/|VDS 5 V
crss_pF|5|/7/|VDS 0
noise_nV_rtHz|5|/0.9/|VDS 5 V, ID 2 mA, 1 kHz""",{'JFE150DCKR':{}},
 dict(name='SC70-5 (SOT-353, TI DCK0005A)',body_mm=[2.0,1.25,1.1],lands_mm=[[1,-1.1,-.65,.9,.4],[2,-1.1,0,.9,.4],[3,-1.1,.65,.9,.4],[4,1.1,.65,.9,.4],[5,1.1,-.65,.9,.4]],
      loc='p. 24 land pattern data: pads 0.4 x 0.9 mm, pitch 0.65, rows 2.2 mm apart. Body the middle of the limits, height maximum (p. 23)',note=TOP),'VCH VCL G S D',
 rds_on_ohm=RDS,pd_W='The sheet limits the junction temperature, not the power.',id_vs_vgs=NOFIG,id_vs_vds=NOFIG)

if __name__=='__main__':
    sys.exit(rowgen.main('jfet',F,__doc__))
