# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of IGBTs with their diode, and of IGBT modules (class igbt).

    partgen_igbt.py CACHE MPN... | all [--show]          rowgen.py describes the entries

A line of a sheet here is  name|page|min/typ/max[|factor[|condition]] ; an empty condition is the usual one of that fact (COND), with the test
current {A}, voltage {V}, gate resistor {R}, diode current {D}, diode test {Q} and hot temperature {H} of the sheet filled in; a last field ~ as in rowgen.
"""
import sys

import rowgen

F = {}
VF = ('diode_vf_vs_if','if_A','vf_V',1,1)
SAT = ('vce_sat_vs_ic','ic_A','vce_V',1,1)
OPEN = dict(tol=.03,crossing=True)
HOLE = 'Through hole: the sheet gives no hole pattern.'
GCE = 'G C E'
UNREAD = 'Figure {} could not be read from the page.'
SW = 'inductive load, {V} V, {A} A, VGE 15 V, RG {R} ohm, {T}'
COND = {
 'vces_max_V':'absolute maximum, 25 C','vge_max_V':'absolute maximum, ±','vge_transient_max_V':'absolute maximum, ±, transient','ic_25C_A':'TC 25 C','ic_max_A':'TC 100 C',
 'icm_A':'pulsed, limited by the junction temperature','if_25C_A':'diode, TC 25 C','if_max_A':'diode, TC 100 C','pd_W':'TC 25 C','pd_100C_W':'TC 100 C','tj_max_C':'operating junction temperature',
 'theta_jc_K_W':'junction to case, IGBT','diode_theta_jc_K_W':'junction to case, diode','theta_ja_K_W':'junction to ambient','vge_th_V':'25 C','vce_sat_V':'VGE 15 V, {A} A, 25 C',
 'vce_sat_hot':'VGE 15 V, {A} A, {H} C','vce_sat_at_A':'','cies_pF':'{C} V, 1 MHz','coes_pF':'{C} V, 1 MHz','cres_pF':'{C} V, 1 MHz','qg_nC':'{G}, VGE 0 to 15 V',
 'eon_mJ':SW+', with diode recovery','eoff_mJ':SW,'switching_at_A':'','switching_at_V':'','rg_test_ohm':'gate resistor of the switching test','diode_vf_V':'{D} A, 25 C','diode_vf_hot':'{D} A, {H} C',
 'diode_vf_at_A':'','diode_trr_ns':'{Q}, {T}','diode_qrr_nC':'{Q}, {T}','diode_erec_mJ':'recovery loss in the diode, {Q}, {T}','short_circuit_us':'withstand time'}


def table(text,**v):
    """The rowgen rows of the short lines."""
    out = []
    for l in text.split('\n'):
        name,page,values,*rest = l.split('|')
        far = '|~' if rest and rest[-1]=='~' else ''
        rest = [r for r in rest if r!='~']
        hot = next((p for p in name.split('_') if p in (f"{v.get('H')}C",f"{v.get('S')}C")),None)
        base = name.replace('_'+hot,'') if hot else name
        kind = COND.get(base[:-2]+'_hot' if hot and base in ('vce_sat_V','diode_vf_V') else base,'')
        said = rest[1] if len(rest)>1 else kind.format(**{'A':'','V':'','R':'','D':'','Q':'','C':'','G':'','H':'',**v,'T':hot.replace('C',' C') if hot else '25 C',**({'H':hot[:-1]} if hot else {})})
        out.append('|'.join([name,page,values,(rest or ['1'])[0] or '1',said])+far)
    return '\n'.join(out)


def sheet(file,maker,family,revision,summary,text,figures=(),gaps=None,parts=None,pkg=None,extra=None,q=None,**more):
    v,gaps = q or {},dict(gaps or {})
    if 'diode_erec' not in text:
        gaps.setdefault('diode_erec_mJ','The sheet gives no recovery energy of the diode.')
    F[file] = dict(maker=maker,family=family,revision=revision,rows=table(text,**v),figures=list(figures),gaps=gaps,summary=summary,pkg=pkg,
                   parts={m:dict(p,pins=p.get('pins',GCE),**({'rows':table(p['more'],**v)} if 'more' in p else {})) for m,p in parts.items()},
                   calc=dict(switches_count=(dict(typ=v.get('n',1)),'counted in the circuit diagram',f"p. {v.get('last',1)} circuit diagram")),**more)


def body(name,size,page,why=HOLE):
    return dict(name=name,body_mm=size,loc=f'p. {page} package outline',nolands=why)


def sat(page,i,at,cond,title,opt=None,hot=''):
    return (page,i,at,SAT[0]+hot,*SAT[1:],cond+', VGE 15 V',title,dict(opt or {},swap=True))


def vf(page,i,at,cond,title,opt=None,hot=''):
    return (page,i,at,VF[0]+hot,*VF[1:],cond,title,dict(opt or {},swap=True))


def loss(page,i,on,off,cond,title,opt=None,hot='',y=1):
    return [(page,i,at,k+hot,'ic_A',k[:-6]+'_mJ',1,y,cond,title,*([opt] if opt else [])) for k,at in (('eon_vs_ic',on),('eoff_vs_ic',off)) if at]


# --- onsemi (Fairchild)
ON = 'onsemi'
CK,CH = [15.62,4.7,20.57],[15.62,4.7,20.57]
sheet('onsemi/fgh60n60smd-d',ON,'onsemi FGHxxN60SMD, field stop IGBT with diode','September, 2024 − Rev. 4','field stop IGBT with diode, 600 V, 60 A',"""vces_max_V|2|//600
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//120
ic_max_A|2|//60
icm_A|2|//180
if_25C_A|2|//60
if_max_A|2|//30
pd_W|2|//600
pd_100C_W|2|//300
tj_max_C|2|//175
theta_jc_K_W|2|//0.25
diode_theta_jc_K_W|2|//1.1
theta_ja_K_W|2|//40
vge_th_V|3|3.5/4.5/6.0||VCE = VGE, 250 µA
vce_sat_V|3|/1.9/2.5
vce_sat_175C_V|3|/2.1/
vce_sat_at_A|3|/60/
cies_pF|3|/2915/
coes_pF|3|/270/
cres_pF|3|/85/
eon_mJ|3|/1.26/1.94
eoff_mJ|3|/0.45/0.6
eon_175C_mJ|3|/2.1/
eoff_175C_mJ|3|/0.78/
switching_at_A|3|/60/
switching_at_V|3|/400/
rg_test_ohm|3|/3/
qg_nC|3|/189/284
diode_vf_V|4|/2.1/2.7
diode_vf_175C_V|4|/1.7/
diode_vf_at_A|4|/30/
diode_trr_ns|4|/30/39
diode_trr_175C_ns|4|/72/
diode_qrr_nC|4|/44/62
diode_qrr_175C_nC|4|/238/
diode_erec_175C_mJ|4|/79/|0.001""",
      [sat(5,2,(1.984,68.27),'25 C','Figure 3',OPEN),*loss(7,4,(60.02,1.165),(67.1,.4801),'400 V, VGE 15 V, RG 3 ohm, 25 C','Figure 17',OPEN),vf(8,2,(2.502,50.38),'25 C','Figure 21',OPEN)],
      {'short_circuit_us':'The sheet gives no short-circuit withstand time.'},{'FGH60N60SMD':{}},body('TO-247-3 short lead (case 340CK)',CK,10),
      q=dict(A=60,V=400,R=3,D=30,H=175,C=30,G='400 V, 60 A',Q='30 A, 200 A/µs'))
sheet('onsemi/fgh40n60smd-d',ON,'onsemi FGHxxN60SMD, field stop IGBT with diode','April, 2026 − Rev. 4','field stop IGBT with diode, 600 V, 40 A',"""vces_max_V|2|//600
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//80
ic_max_A|2|//40
icm_A|2|//120
if_25C_A|2|//40
if_max_A|2|//20
pd_W|2|//349
pd_100C_W|2|//174
tj_max_C|2|//175
theta_jc_K_W|2|//0.43
diode_theta_jc_K_W|2|//1.5
theta_ja_K_W|2|//40
vge_th_V|2|3.5/4.5/6.0||VCE = VGE, 250 µA
vce_sat_V|2|/1.9/2.5
vce_sat_175C_V|2|/2.1/
vce_sat_at_A|2|/40/
cies_pF|3|/1880/
coes_pF|3|/180/
cres_pF|3|/50/
eon_mJ|3|/0.87/1.30
eoff_mJ|3|/0.26/0.34
eon_175C_mJ|3|/0.97/
eoff_175C_mJ|3|/0.60/
switching_at_A|3|/40/
switching_at_V|3|/400/
rg_test_ohm|3|/6/
qg_nC|3|/119/180
diode_vf_V|3|/2.3/2.8
diode_vf_175C_V|3|/1.67/
diode_vf_at_A|3|/20/
diode_trr_ns|3|/36/
diode_trr_175C_ns|3|/110/
diode_qrr_nC|3|/46.8/
diode_qrr_175C_nC|3|/445/
diode_erec_175C_mJ|3|/48.9/|0.001""",
      [sat(4,2,(1.804,35.5),'25 C','Figure 3',OPEN),*loss(6,1,(49.98,1.183),[(23.86,.1548),(27.7,.1645),(35.62,.2129),(60.65,.6354)],'400 V, VGE 15 V, RG 6 ohm, 25 C','Figure 14',OPEN)],
      {'short_circuit_us':'The sheet gives no short-circuit withstand time.','diode_vf_vs_if':UNREAD.format('17 (p. 7)')},{'FGH40N60SMD':{}},body('TO-247-3 short lead (case 340CK)',CK,9),
      q=dict(A=40,V=400,R=6,D=20,H=175,C=30,G='400 V, 40 A',Q='20 A, 200 A/µs'),
      notes=['The text layer of the sheet spells the unit of the recovery energy J; the rendered page shows µJ, which the record takes.'])
sheet('onsemi/fgh50t65sqd-d',ON,'onsemi FGH50T65SQD, field stop 4 IGBT with diode','September, 2024 − Rev. 4','field stop 4 IGBT with diode, 650 V, 50 A',"""vces_max_V|2|//650
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//100
ic_max_A|2|//50
icm_A|2|//200
if_25C_A|2|//50
if_max_A|2|//30
pd_W|2|//268
pd_100C_W|2|//134
tj_max_C|2|//175
theta_jc_K_W|2|//0.56
diode_theta_jc_K_W|2|//1.25
theta_ja_K_W|2|//40
vge_th_V|3|2.6/4.5/6.4||VCE = VGE
vce_sat_V|3|/1.6/2.1||VGE 15 V, 50 A, 25 C
vce_sat_175C_V|3|/1.92/||VGE 15 V, 50 A, 175 C
vce_sat_at_A|3|/50/
cies_pF|3|/3275/
coes_pF|3|/84/
cres_pF|3|/12/
eon_mJ|3|/410/|0.001
eoff_mJ|3|/88/|0.001
eon_175C_mJ|4|/641/|0.001
eoff_175C_mJ|4|/203/|0.001
switching_at_A|3|/25/
switching_at_V|3|/400/
rg_test_ohm|3|/4.7/
qg_nC|4|/99/
diode_vf_V|4|/2.2/2.6
diode_vf_175C_V|4|/1.9/
diode_vf_at_A|4|/30/
diode_trr_ns|4|/31/
diode_trr_175C_ns|4|/207/
diode_qrr_nC|4|/48/
diode_qrr_175C_nC|4|/820/
diode_erec_175C_mJ|4|/40/|0.001""",
      [sat(5,2,(1.707,70.04),'25 C','Figure 3',OPEN),*loss(7,1,(51.43,1290),(52.08,423.6),'400 V, VGE 15 V, RG 4.7 ohm, 25 C','Figure 14',OPEN,y=.001)],
      {'short_circuit_us':'The sheet gives no short-circuit withstand time.','diode_vf_vs_if':UNREAD.format('17 (p. 7)')},{'FGH50T65SQD-F155':{}},body('TO-247-3 (case 340CH)',CH,9),
      q=dict(A=25,V=400,R=4.7,D=30,H=175,C=30,G='400 V, 50 A',Q='30 A, 200 A/µs'),
      notes=['The text layer of the sheet spells the unit of the energies mJ; the rendered page shows µJ, which the record takes.'])
sheet('onsemi/ngtb40n120fl3w-d',ON,'onsemi NGTB40N120FL3W, ultra field stop trench IGBT with diode','August, 2023 − Rev. 6','ultra field stop IGBT with diode, 1200 V, 40 A',"""vces_max_V|1|//1200
vge_max_V|1|//20
vge_transient_max_V|1|//30
ic_25C_A|1|//80
ic_max_A|1|//40
icm_A|1|//160
if_25C_A|1|//80
if_max_A|1|//40
pd_W|1|//454
pd_100C_W|1|//227
tj_max_C|1|//175
theta_jc_K_W|2|//0.33
diode_theta_jc_K_W|2|//0.61
theta_ja_K_W|2|//40
vge_th_V|2|4.5/5.5/6.5||VCE = VGE, 400 µA
vce_sat_V|2|/1.7/1.95
vce_sat_175C_V|2|/2.3/
vce_sat_at_A|2|/40/
cies_pF|2|/4912/
coes_pF|2|/140/
cres_pF|2|/80/
eon_mJ|2|/1.6/
eoff_mJ|2|/1.1/
eon_175C_mJ|2|/2.2/
eoff_175C_mJ|2|/1.7/
switching_at_A|2|/40/
switching_at_V|2|/600/
rg_test_ohm|2|/10/
qg_nC|2|/212/
diode_vf_V|2|/3.0/3.4
diode_vf_175C_V|2|/2.8/
diode_vf_at_A|2|/40/
diode_trr_ns|2|/86/
diode_trr_125C_ns|3|/136/
diode_qrr_nC|2|/0.56/|1000
diode_qrr_125C_nC|3|/1.47/|1000""",
      [vf(5,1,(2.434,25.12),'25 C','Figure 8',OPEN),*loss(5,5,(49.99,2.79),(49.99,2.098),'600 V, VGE 15 V, RG 10 ohm, 175 C','Figure 12',OPEN,'_175C')],
      {'short_circuit_us':'The sheet gives no short-circuit withstand time.','vce_sat_vs_ic':'Figures 1 to 4 (p. 4) draw the curves of nine gate voltages too close together to tell the one of 15 V.','eon_vs_ic':'Figure 12 (p. 5) is at 175 C: eon_vs_ic_175C.','eoff_vs_ic':'Figure 12 (p. 5) is at 175 C: eoff_vs_ic_175C.'},
      {'NGTB40N120FL3WG':{}},body('TO-247-3 (case 340AM)',[16.0,5.0,21.0],11),q=dict(A=40,V=600,R=10,D=40,H=175,S=125,C=20,G='600 V, 40 A',Q='40 A, 600 V, 500 A/µs'))
sheet('lcsc/C444004',ON,'onsemi FGA60N65SMD, field stop IGBT with diode','Rev. C2','field stop IGBT with diode, 650 V, 60 A',"""vces_max_V|3|//650
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//120
ic_max_A|2|//60
icm_A|2|//180
if_25C_A|2|//60
if_max_A|2|//30
pd_W|2|//600
pd_100C_W|2|//300
tj_max_C|2|//175
theta_jc_K_W|3|//0.25
diode_theta_jc_K_W|3|//1.1
theta_ja_K_W|3|//40
vge_th_V|3|3.5/4.5/6.0||VCE = VGE, 250 µA
vce_sat_V|3|/1.9/2.5
vce_sat_175C_V|3|/2.1/
vce_sat_at_A|3|/60/
cies_pF|3|/2915/
coes_pF|3|/270/
cres_pF|3|/85/
eon_mJ|3|/1.54/2.31
eoff_mJ|3|/0.45/0.60
eon_175C_mJ|3|/2.08/
eoff_175C_mJ|3|/0.78/
switching_at_A|3|/60/
switching_at_V|3|/400/
rg_test_ohm|3|/3/
qg_nC|4|/189/284
diode_vf_V|4|/2.1/2.6
diode_vf_175C_V|4|/1.7/
diode_vf_at_A|4|/30/
diode_trr_ns|4|/47/
diode_trr_175C_ns|4|/212/
diode_qrr_nC|4|/87/
diode_qrr_175C_nC|4|/933/
diode_erec_175C_mJ|4|/127/|0.001""",
      [sat(5,2,(1.869,59.07),'25 C','Figure 3',OPEN),*loss(7,1,(60,1.396),(65.7,.46),'400 V, VGE 15 V, RG 3 ohm, 25 C','Figure 14',OPEN)],
      {'short_circuit_us':'The sheet gives no short-circuit withstand time.','diode_vf_vs_if':UNREAD.format('17 (p. 8)')},{'FGA60N65SMD':{}},body('TO-3P-3 (TO-3PN)',[15.6,4.8,19.9],9),
      q=dict(A=60,V=400,R=3,D=30,H=175,C=30,G='400 V, 60 A',Q='30 A, 200 A/µs'))
IGN = {k:'The sheet gives no switching energy: an ignition IGBT, rated for the energy of one clamped pulse (escis_mJ).' for k in ('eon_mJ','eoff_mJ','eon_vs_ic','eoff_vs_ic','switching_at_A','switching_at_V','rg_test_ohm')}
NODIODE = {k:'No diode from emitter to collector: the reverse breakdown is 30 V at least.' for k in ('diode_vf_V','diode_vf_at_A','diode_qrr_nC','diode_trr_ns','diode_theta_jc_K_W','diode_vf_vs_if','diode_erec_mJ')}
sheet('lcsc/C603080',ON,'onsemi EcoSPARK ISL9V3040, ignition IGBT with a gate-collector clamp','August, 2019 − Rev. 1','ignition IGBT clamped at 400 V, logic level gate, 17 A, {what}',"""vces_max_V|1|//400||collector to emitter with the gate resistor inside, 1 mA; the clamp conducts from 370 V on
vge_max_V|1|//10
ic_25C_A|1|//21||VGE 4.0 V, TC 25 C
ic_max_A|1|//17||VGE 4.0 V, TC 110 C
escis_mJ|1|//300||one self-clamped pulse, 14.2 A, 3 mH, TJ 25 C
escis_150C_mJ|1|//170||one self-clamped pulse, 10.6 A, 3 mH, TJ 150 C
pd_W|1|//150
tj_max_C|1|//175
theta_jc_K_W|2|//1
bv_ces_V|2|390/420/450||10 mA, VGE 0 V, RGE 0, -40 to 150 C
bv_ecs_V|2|30//||75 mA, reverse, VGE 0 V, 25 C
vge_th_V|2|1.3//2.2||VCE = VGE, 1 mA, 25 C
vge_th_150C_V|2|0.75//1.8||VCE = VGE, 1 mA, 150 C
vce_sat_V|2|/1.25/1.65||VGE 4 V, 6 A, 25 C
vce_sat_150C_V|2|/1.58/1.80||VGE 4.5 V, 10 A, 150 C
vce_sat_at_A|2|/6/||the value at 25 C; the one at 150 C holds at 10 A
qg_nC|2|/17/||10 A, 12 V, VGE 5 V
rg_int_ohm|2|/70/||in series with the gate""",(),
      {**IGN,**NODIODE,'icm_A':'The sheet gives no pulsed current.','vce_sat_vs_ic':UNREAD.format('5 (p. 3)'),'short_circuit_us':'The sheet gives no short-circuit withstand time.',
       **{k:UNREAD.format('13 (p. 5), the only source of the capacitances,') for k in ('cies_pF','coes_pF','cres_pF')}},
      {'ISL9V3040D3ST-F085C':dict(what='DPAK',printed='ISL9V3040D3ST',pins='1=G;2=C;3=E;4=C (tab)',pkg=dict(name='TO-252 (DPAK, onsemi CASE 369AS)',body_mm=[6.54,6.1,2.39],loc='p. 7 land pattern recommendation',
         lands_mm=[[1,-2.28,3.2,1.25,2.85],[3,2.28,3.2,1.25,2.85],[4,0,-3.2,5.55,6.5]])),
       'ISL9V3040S3ST-F085C':dict(what='D2PAK',printed='ISL9V3040S3ST',pins='1=G;2=C;3=E;4=C (tab)',pkg=dict(name='TO-263 (D2PAK-3, onsemi CASE 418AJ)',body_mm=[10.16,9.02,4.83],loc='p. 8 mounting footprint',
         lands_mm=[[1,-2.54,6.147,1.6,4.293],[3,2.54,6.147,1.6,4.293],[4,0,-3.645,11.074,9.296]]))})

# --- Infineon
IN = 'Infineon'
L = 'linear!'


def ax(title,x,y):
    """Axis ends read off a figure whose labels carry units."""
    return dict(OPEN,ends={title:((L,0,x),(L,0,y))})


TO247,TO220 = [15.92,5.02,20.95],[10.03,4.44,15.38]
sheet('lcsc/C467845',IN,'Infineon TRENCHSTOP IKx15N60T, trench field stop IGBT with diode','Rev. 2.5 11.05.2015','trench field stop IGBT with diode, 600 V, 15 A',"""vces_max_V|1|//600
vge_max_V|1|//20
ic_25C_A|1|//26
ic_max_A|1|//23
icm_A|1|//45
if_25C_A|1|//26
if_max_A|1|//23
pd_W|1|//130
tj_max_C|1|//175
short_circuit_us|1|5//||permitted for VGE 15 V, VCC up to 400 V, start at up to 150 C
theta_jc_K_W|2|//1.15
diode_theta_jc_K_W|2|//1.9
theta_ja_K_W|2|//62
vge_th_V|2|4.1/4.9/5.7||VCE = VGE, 210 µA
vce_sat_V|2|/1.5/2.05
vce_sat_175C_V|2|/1.9/
vce_sat_at_A|2|/15/
cies_pF|2|/860/
coes_pF|2|/55/
cres_pF|2|/24/
eon_mJ|3|/0.22/
eoff_mJ|3|/0.35/
eon_175C_mJ|3|/0.34/
eoff_175C_mJ|3|/0.47/
switching_at_A|3|/15/
switching_at_V|3|/400/
rg_test_ohm|3|/15/
qg_nC|2|/87/
diode_vf_V|2|/1.65/2.05
diode_vf_175C_V|2|/1.6/
diode_vf_at_A|2|/15/
diode_trr_ns|3|/34/
diode_trr_175C_ns|3|/140/
diode_qrr_nC|3|/0.24/|1000
diode_qrr_175C_nC|3|/1.0/|1000""",
      [sat(5,0,(1.79,23.45),'25 C','Figure 5',ax('Figure 5',4,42.5)),sat(5,1,(2.55,22.71),'175 C','Figure 6',ax('Figure 6',4,42.5),'_175C'),vf(10,2,(1.932,22.02),'25 C','Figure 27',ax('Figure 27',3,45)),
       *loss(7,0,(12.75,.2936),(12.75,.4174),'400 V, VGE 0/15 V, RG 15 ohm, 175 C','Figure 13',ax('Figure 13',30,1.7),'_175C')],
      {'eon_vs_ic':'Figure 13 (p. 7) is at 175 C: eon_vs_ic_175C.','eoff_vs_ic':'Figure 13 (p. 7) is at 175 C: eoff_vs_ic_175C.'},{'IKP15N60T':{}},body('TO-220-3 (PG-TO220-3)',TO220,11),
      q=dict(A=15,V=400,R=15,D=15,H=175,C=25,G='480 V, 15 A',Q='15 A, 400 V, 825 A/µs'))
sheet('lcsc/C111026',IN,'Infineon TRENCHSTOP 2 IKW25N120T2, trench field stop IGBT with diode','Rev. 2.2 12.06.2013','trench field stop IGBT with diode, 1200 V, 25 A',"""vces_max_V|1|//1200
vge_max_V|1|//20
ic_25C_A|1|//50||TC 25 C, junction at 150 C
ic_max_A|1|//25||TC 110 C, junction at 150 C
icm_A|1|//100
if_25C_A|1|//40||diode, TC 25 C, junction at 150 C
if_max_A|1|//25||diode, TC 110 C, junction at 150 C
pd_W|1|//349
tj_max_C|1|//175
short_circuit_us|1|10//||permitted for VGE 15 V, VCC up to 600 V, start at up to 175 C
theta_jc_K_W|2|//0.43
diode_theta_jc_K_W|2|//0.81
theta_ja_K_W|2|//40
vge_th_V|2|5.2/5.8/6.4||VCE = VGE, 1.0 mA
vce_sat_V|2|/1.7/2.2
vce_sat_150C_V|2|/2.1/
vce_sat_175C_V|2|/2.2/
vce_sat_at_A|2|/25/
cies_pF|3|/1600/
coes_pF|3|/155/
cres_pF|3|/90/
eon_mJ|3|/1.55/
eoff_mJ|3|/1.35/
eon_175C_mJ|4|/2.25/
eoff_175C_mJ|4|/2.05/
switching_at_A|3|/25/
switching_at_V|7|/600/||caption of Figures 9 to 11, as the table on p. 3
rg_test_ohm|7|/16.4/||caption of Figure 9, as the table on p. 3
qg_nC|3|/120/
diode_vf_V|2|/1.65/2.2
diode_vf_150C_V|2|/1.7/
diode_vf_175C_V|2|/1.65/
diode_vf_at_A|2|/25/
diode_trr_ns|3|/195/
diode_trr_175C_ns|4|/290/||25 A, 600 V, 1000 A/µs, 175 C
diode_qrr_nC|3|/2.05/|1000
diode_qrr_175C_nC|4|/3.65/|1000|25 A, 600 V, 1000 A/µs, 175 C""",
      [sat(6,0,(2.279,45.23),'25 C','Figure 5',ax('Figure 5',5,100)),sat(6,1,(2.621,32.82),'175 C','Figure 6',ax('Figure 6',5,100),'_175C'),
       *loss(8,0,(27.3,2.456),(24.71,2.098),'600 V, VGE 0/15 V, RG 16.4 ohm, 175 C','Figure 13',ax('Figure 13',50,15),'_175C'),
       vf(12,0,(2.151,49.4),'25 C','Figure 27',ax('Figure 27',4,100)),vf(12,0,(2.381,47.8),'175 C','Figure 27',ax('Figure 27',4,100),'_175C')],
      {'eon_vs_ic':'Figure 13 (p. 8) is at 175 C: eon_vs_ic_175C.','eoff_vs_ic':'Figure 13 (p. 8) is at 175 C: eoff_vs_ic_175C.'},{'IKW25N120T2':{}},body('TO-247-3 (PG-TO247-3)',TO247,13),
      q=dict(A=25,V=600,R=16.4,D=25,H=175,S=150,C=25,G='960 V, 25 A',Q='25 A, 600 V, 1050 A/µs'))
for file,mpn,rev,what,text,q,pk,gaps in (
 ('lcsc/C454249',None,'Rev. 2.1, 2015-05-06','TRENCHSTOP 5 IKx40N65H5, high speed IGBT with fast diode|IGBT with fast diode, 650 V, 40 A, fifth generation high speed',"""vces_max_V|4|//650
vge_max_V|4|//20
vge_transient_max_V|4|//30
ic_25C_A|4|//74.0
ic_max_A|4|//46.0
icm_A|4|//120.0
if_25C_A|4|//36.0
if_max_A|4|//21.0
pd_W|4|//250.0
pd_100C_W|4|//125.0
tj_max_C|4|//175
theta_jc_K_W|4|//0.60
diode_theta_jc_K_W|4|//1.80
vge_th_V|5|3.2/4.0/4.8||VCE = VGE
vce_sat_V|5|/1.65/2.10||VGE 15 V, 40 A, 25 C
vce_sat_125C_V|5|/1.85/||VGE 15 V, 40 A, 125 C
vce_sat_175C_V|5|/1.95/||VGE 15 V, 40 A, 175 C
vce_sat_at_A|5|/40/
cies_pF|5|/2500/
coes_pF|5|/50/
cres_pF|5|/9/
eon_mJ|5|/0.39/
eoff_mJ|5|/0.12/
eon_150C_mJ|6|/0.54/
eoff_150C_mJ|6|/0.22/
switching_at_A|5|/20/
switching_at_V|5|/400/
rg_test_ohm|5|/15.0/
qg_nC|5|/95.0/
diode_vf_V|5|/1.45/1.80
diode_vf_175C_V|5|/1.40/
diode_vf_at_A|5|/20/
diode_trr_ns|6|/62/
diode_trr_150C_ns|7|/90/
diode_qrr_nC|6|/0.45/|1000
diode_qrr_150C_nC|7|/1.00/|1000""",dict(A=20,V=400,R=15,D=20,H=175,S=150,C=25,G='520 V, 40 A',Q='20 A, 400 V, 1000 A/µs'),
  None,{'short_circuit_us':'The sheet gives no short-circuit withstand time.'}),
 ('lcsc/C94637','IKW40N120H3','Rev. 2.1, 2014-11-26','IKW40N120H3, third generation high speed IGBT with diode|IGBT with diode, 1200 V, 40 A, third generation high speed',"""vces_max_V|4|//1200
vge_max_V|4|//20
ic_25C_A|4|//80
ic_max_A|4|//40
icm_A|4|//160.0
if_25C_A|4|//40.0
if_max_A|4|//20.0
pd_W|4|//483.0
pd_100C_W|4|//220.0
tj_max_C|4|//175
short_circuit_us|4|10//||permitted for VGE 15 V, VCC up to 600 V, start at up to 175 C
theta_jc_K_W|4|//0.31
diode_theta_jc_K_W|4|//1.11
vge_th_V|5|5.0/5.8/6.5||VCE = VGE
vce_sat_V|5|/2.05/2.40
vce_sat_125C_V|5|/2.50/||VGE 15 V, 40 A, 125 C
vce_sat_175C_V|5|/2.70/
vce_sat_at_A|5|/40/
cies_pF|5|/2330/
coes_pF|5|/185/
cres_pF|5|/130/
eon_mJ|6|/3.20/
eoff_mJ|6|/1.20/
eon_175C_mJ|6|/4.40/
eoff_175C_mJ|6|/2.60/
switching_at_A|6|/40/
switching_at_V|6|/600/
rg_test_ohm|6|/12.0/
qg_nC|5|/185/
diode_vf_V|5|/2.40/3.05
diode_vf_175C_V|5|/2.60/
diode_vf_at_A|5|/40/
diode_trr_ns|6|/355/
diode_trr_175C_ns|6|/639/
diode_qrr_nC|6|/1.90/|1000
diode_qrr_175C_nC|6|/4.30/|1000""",dict(A=40,V=600,R=12,D=40,H=175,C=25,G='960 V, 40 A',Q='40 A, 600 V, 500 A/µs'),14,{}),
 ('lcsc/C536128','IHW40N135R5','2019-09-20','IHW40N135R5, reverse conducting IGBT for resonant switching|reverse conducting IGBT, 1350 V, 40 A, for resonant switching',"""vces_max_V|3|//1350
vge_max_V|3|//20
vge_transient_max_V|3|//25
ic_25C_A|3|//80.0
ic_max_A|3|//40.0
icm_A|3|//120.0
if_25C_A|3|//80.0
if_max_A|3|//40.0
pd_W|3|//394.0
pd_100C_W|3|//197.0
tj_max_C|3|//175
theta_jc_K_W|3|//0.38
diode_theta_jc_K_W|3|//0.38
theta_ja_K_W|3|//40
vge_th_V|4|5.1/5.8/6.4||VCE = VGE, 1.00 mA
vce_sat_V|4|/1.65/1.95
vce_sat_125C_V|4|/1.95/||VGE 15 V, 40 A, 125 C
vce_sat_175C_V|4|/2.05/
vce_sat_at_A|4|/40.0/
cies_pF|4|/2360/
coes_pF|4|/70/
cres_pF|4|/60/
eoff_mJ|4|/2.00/||hard switching, inductive load, 600 V, 40 A, VGE 0/15 V, RG 10 ohm, 25 C
eoff_soft_mJ|4|/0.30/||soft switching at 200 V/µs, 600 V, 40 A, 25 C
eoff_175C_mJ|5|/3.70/||hard switching, inductive load, 600 V, 40 A, VGE 0/15 V, RG 10 ohm, 175 C
eoff_soft_175C_mJ|5|/0.85/||soft switching at 200 V/µs, 600 V, 40 A, 175 C
switching_at_A|4|/40.0/
switching_at_V|4|/600/
rg_test_ohm|4|/10.0/
qg_nC|4|/305.0/
diode_vf_V|4|/1.95/2.15
diode_vf_125C_V|4|/2.30/||40 A, 125 C
diode_vf_175C_V|4|/2.40/
diode_vf_at_A|4|/40.0/""",dict(A=40,V=600,R=10,D=40,H=175,C=25,G='1080 V, 40 A'),12,
  {'short_circuit_us':'The sheet gives no short-circuit withstand time.','eon_mJ':'The sheet gives no turn-on energy: the part is meant to turn on at zero voltage.','eon_vs_ic':'The sheet gives no turn-on energy.',
   'diode_qrr_nC':'The sheet gives no recovery charge.','diode_trr_ns':'The sheet gives no recovery time.'})):
    fam,summary = what.split('|')
    lost = {k:'The curves of this sheet could not be read from the page.' for k in ('vce_sat_vs_ic','eon_vs_ic','eoff_vs_ic','diode_vf_vs_if')}
    sheet(file,IN,'Infineon '+fam,rev,summary,text,(),{**lost,**gaps},{mpn:{}} if mpn else {'IKW40N65H5':dict(pkg=body('TO-247-3 (PG-TO247-3)',TO247,16)),'IKP40N65H5':dict(pkg=body('TO-220-3 (PG-TO220-3)',TO220,15))},
          body('TO-247-3 (PG-TO247-3)',TO247,pk),q=q)


def module(file,mpn,family,revision,summary,text,pins,pkg,q,**more):
    lost = {'coes_pF':'The sheet gives no output capacitance.','diode_trr_ns':'The sheet gives no recovery time.',
            **{k:'The figures of the module were not read.' for k in ('vce_sat_vs_ic','eon_vs_ic','eoff_vs_ic','diode_vf_vs_if')}}
    sheet(file,IN,family,revision,summary,text,(),lost,{mpn:dict(pins=pins)},pkg,q=dict(q,n=2,last=pkg['loc'].split()[1]),**more)


MODULE = """vces_max_V|{i}|//1200
vge_max_V|{i}|//20
ic_25C_A|{i}|//{ic25}
ic_max_A|{i}|//{ic}||TC 100 C, junction at 175 C
icm_A|{i}|//{icm}||repetitive peak, 1 ms
if_max_A|{d}|//{ic}||diode, DC, case temperature not stated
pd_W|{i}|//{pd}||TC 25 C, one switch, junction at 175 C
tj_max_C|{d}|//150||under switching conditions; the sheet allows 175 C for the current ratings
theta_jc_K_W|{i}|//{jc}||junction to case, one IGBT
diode_theta_jc_K_W|{d}|//{djc}||junction to case, one diode
short_circuit_us|{i}|10//||permitted for VGE up to 15 V, VCC {vsc} V, 150 C
vge_th_V|{i}|5.2/5.8/6.4||VCE = VGE, 25 C
vce_sat_V|{i}|/{sat}|1
vce_sat_125C_V|{i}|/{sat125}/
vce_sat_150C_V|{i}|/{sat150}/
vce_sat_at_A|{i}|/{ic}/
cies_pF|{i}|/{cies}/|1000
cres_pF|{i}|/{cres}/|1000
eon_mJ|{i}|/{on}/
eoff_mJ|{i}|/{off}/
eon_125C_mJ|{i}|/{on125}/
eoff_125C_mJ|{i}|/{off125}/
eon_150C_mJ|{i}|/{on150}/
eoff_150C_mJ|{i}|/{off150}/
switching_at_A|{i}|/{ic}/
switching_at_V|{i}|/600/
rg_test_ohm|{i}|/{rg}/
rg_int_ohm|{i}|/{rint}/
qg_nC|{i}|/{qg}/|1000|VGE -15 to 15 V
diode_vf_V|{d}|/{vf}
diode_vf_150C_V|{d}|/1.65/
diode_vf_at_A|{d}|/{ic}/
diode_qrr_nC|{d}|/{qrr}/|1000
diode_qrr_125C_nC|{d}|/{qrr125}/|1000
diode_qrr_150C_nC|{d}|/{qrr150}/|1000
diode_erec_mJ|{d}|/{erec}/
diode_erec_125C_mJ|{d}|/{erec125}/
diode_erec_150C_mJ|{d}|/{erec150}/"""
SCREW = 'The power terminals are screwed: a bus bar or a board with rings, no land pattern in the sheet.'
module('lcsc/C541002','FF200R12KT4','Infineon 62 mm C-series, trench field stop IGBT4 half bridge','revision: 2.0','half bridge module of two IGBT4 with diodes, 1200 V, 200 A',
       MODULE.format(i=1,d=2,vsc=900,ic25=320,ic=200,icm=400,pd=1100,jc='0.135',djc='0.20',sat='1.75/2.15',sat125='2.05',sat150='2.10',cies='14.0',cres='0.50',on='10.0',off='14.0',on125='15.0',off125='20.0',
                     on150='17.0',off150='23.0',rg='2.4',rint='3.8',qg='1.80',vf='1.65/2.15',qrr='20.0',qrr125='32.0',qrr150='45.0',erec='9.00',erec125='16.0',erec150='17.5'),
       '1=E1C2;2=E2;3=C1;4=G1;5=E1 (sense);6=G2;7=E2 (sense)',body('62 mm module',[106.4,61.4,31.4],7,SCREW),dict(A=200,V=600,R=2.4,D=200,H=150,S=125,C=25,Q='200 A, 600 V, 4000 A/µs'),
       notes=['Switch 1 is the upper one, between terminals 3 and 1; switch 2 the lower one, between 1 and 2.','eon_mJ is at VGE ±15 V.','The sheet is marked Preliminary Data.'])
module('lcsc/C541072','FF450R12ME4','Infineon EconoDUAL 3, trench field stop IGBT4 half bridge','revision: 3.1','half bridge module of two IGBT4 with diodes and a thermistor, 1200 V, 450 A',
       MODULE.format(i=2,d=3,vsc=800,ic25=675,ic=450,icm=900,pd=2250,jc='0.066',djc='0.10',sat='1.75/2.10',sat125='2.00',sat150='2.05',cies='28.0',cres='1.55',on='15.0',off='38.0',on125='26.0',off125='55.5',
                     on150='28.5',off150='61.5',rg='1.3',rint='1.7',qg='3.30',vf='1.65/2.10',qrr='48.0',qrr125='92.0',qrr150='105',erec='26.5',erec125='48.5',erec150='55.0'),
       '1=G2;2=E2 (sense);3=E2;4=C1;5=NTC;6=NTC;7=G1;8=E1 (sense);9=C1 (sense);10=E1C2;11=E1C2',body('EconoDUAL 3 module',[152.1,62,20.8],8,SCREW),
       dict(A=450,V=600,R=1.3,D=450,H=150,S=125,C=25,Q='450 A, 600 V, 7000 A/µs'),
       notes=['Switch 1 is the upper one, between terminals 4 and 10/11; switch 2 the lower one, between 10/11 and 3.','eon_mJ is at VGE ±15 V.','The thermistor between 5 and 6: 5 kohm at 25 C, B25/50 3375 K (p. 3).'])

# --- STMicroelectronics
ST = 'STMicroelectronics'
STFP = """ic_25C_A|3|//16|1|TC 25 C|~
ic_max_A|3|//10|1|TC 100 C|~
pd_W|3|//32
theta_jc_K_W|3|//3.9
diode_theta_jc_K_W|3|//5.6
v_isolation_V|3|//2500||leads to heat sink, 1 s, RMS"""
STP = """ic_25C_A|3|//35|1|TC 25 C|~
ic_max_A|3|//20|1|TC 100 C|~
pd_W|3|//125
theta_jc_K_W|3|//1
diode_theta_jc_K_W|3|//3"""
sheet('lcsc/C314017',ST,'STMicroelectronics PowerMESH STGx19NC60KD, short-circuit rugged IGBT with diode','DocID14701 Rev 4','short-circuit rugged IGBT with diode, 600 V, {what}',"""vces_max_V|3|//600
vge_max_V|3|//20
icm_A|3|//75
if_25C_A|3|//20||diode, RMS forward current, TC 25 C
tj_max_C|3|//150
theta_ja_K_W|3|//62.5
short_circuit_us|3|10//||300 V, VGE 12 V, RG 10 ohm, 125 C
vge_th_V|4|4.5//6.5||VCE = VGE, 250 µA
vce_sat_V|4|/2.0/2.75
vce_sat_125C_V|4|/1.65/
vce_sat_at_A|4|/12/
cies_pF|4|/1170/
coes_pF|4|/127/
cres_pF|4|/28/
eon_mJ|5|/165/|0.001
eoff_mJ|5|/255/|0.001
eon_125C_mJ|5|/250/|0.001
eoff_125C_mJ|5|/445/|0.001
switching_at_A|5|/12/
switching_at_V|5|/480/
rg_test_ohm|5|/10/
qg_nC|4|/55/
diode_vf_V|6|/1.9/
diode_vf_125C_V|6|/1.6/
diode_vf_at_A|6|/12/
diode_trr_ns|6|/31/
diode_trr_125C_ns|6|/50/
diode_qrr_nC|6|/30/
diode_qrr_125C_nC|6|/70/""",(),
      {'vce_sat_vs_ic':UNREAD.format('8 (p. 8)'),'eon_vs_ic':UNREAD.format('12 (p. 8)'),'eoff_vs_ic':UNREAD.format('12 (p. 8)'),'diode_vf_vs_if':UNREAD.format('14 (p. 9)')},
      {'STGB19NC60KDT4':dict(what='20 A, D2PAK',more=STP,pins='1=G;2=C;3=E;4=C (tab)',pkg=dict(name='TO-263 (D2PAK type B)',body_mm=[10.35,8.8,4.56],loc='p. 16 recommended footprint',
          lands_mm=[[1,-2.54,6.7,1.6,3.5],[3,2.54,6.7,1.6,3.5],[4,0,-3.575,12.2,9.75]])),
       'STGP19NC60KD':dict(what='20 A, TO-220',more=STP,pkg=body('TO-220-3 (type A)',[10.2,4.5,15.5],24)),
       'STGF19NC60KD':dict(what='10 A, insulated TO-220FP',more=STFP,pkg=body('TO-220FP-3',[10.2,4.5,16.15],22))},
      q=dict(A=12,V=480,R=10,D=12,H=125,C=25,G='480 V, 12 A',Q='12 A, 40 V, 100 A/µs'))
FP = lambda t,y,x=30,y0=0:dict(OPEN,ends={t:((L,0,x),(L,y0,y))})
sheet('lcsc/C2935300',ST,'STMicroelectronics STGF15M65DF2, trench gate field stop IGBT, M series, with diode','DocID028488 Rev 3','trench field stop IGBT with diode, 650 V, 15 A, insulated TO-220FP',"""vces_max_V|3|//650
vge_max_V|3|//20
ic_25C_A|3|//30
ic_max_A|3|//15
icm_A|3|//60
if_25C_A|3|//30
if_max_A|3|//15
pd_W|3|//31
tj_max_C|3|//175
theta_jc_K_W|3|//4.8
diode_theta_jc_K_W|3|//6.25
theta_ja_K_W|3|//62.5
v_isolation_V|3|//2.5|1000|leads to heat sink, 1 s, RMS
short_circuit_us|5|6//||VCC up to 400 V, VGE 15 V, start at 150 C
vge_th_V|4|5/6/7||VCE = VGE, 25 C
vce_sat_V|4|/1.55/2.0
vce_sat_125C_V|4|/1.9/||VGE 15 V, 15 A, 125 C
vce_sat_175C_V|4|/2.1/
vce_sat_at_A|4|/15/
cies_pF|4|/1250/
coes_pF|4|/80/
cres_pF|4|/25/
eon_mJ|5|/0.09/
eoff_mJ|5|/0.45/
eon_175C_mJ|5|/0.22/
eoff_175C_mJ|5|/0.61/
switching_at_A|5|/15/
switching_at_V|5|/400/
rg_test_ohm|5|/12/
qg_nC|4|/45/
diode_vf_V|4|/1.7/2.6
diode_vf_125C_V|4|/1.5/||15 A, 125 C
diode_vf_175C_V|4|/1.4/
diode_vf_at_A|4|/15/
diode_trr_ns|5|/142/
diode_trr_175C_ns|5|/241/
diode_qrr_nC|5|/525/
diode_qrr_175C_nC|5|/1690/
diode_erec_mJ|5|/64/|0.001
diode_erec_175C_mJ|5|/176/|0.001""",
      [(6,5,(11.18,1.399),*SAT,'25 C, VGE 15 V','Figure 7',FP('Rev 3',3.4,y0=.6)),(6,5,(11.12,1.747),SAT[0]+'_175C',*SAT[1:],'175 C, VGE 15 V','Figure 7',FP('Rev 3',3.4,y0=.6)),
       (7,3,(9.08,1.48),*VF,'25 C','Figure 11',dict(FP('Figure 13',2.8),low=.1)),*loss(8,2,(14.98,.2192),(14.98,.6128),'400 V, VGE 15 V, RG 12 ohm, 175 C','Figure 16',FP('Figure 18',1.6),'_175C')],
      {'eon_vs_ic':'Figure 16 (p. 8) is at 175 C: eon_vs_ic_175C.','eoff_vs_ic':'Figure 16 (p. 8) is at 175 C: eoff_vs_ic_175C.'},{'STGF15M65DF2':{}},body('TO-220FP-3',[10.2,4.5,16.15],15),
      q=dict(A=15,V=400,R=12,D=15,H=175,S=125,C=25,G='520 V, 15 A',Q='15 A, 400 V, 1000 A/µs'))

# --- KEC, Toshiba, Silan, CR Micro
sheet('lcsc/C51434888','KEC','KEC KGF60N65KDFA, field stop trench IGBT with diode','November 29, 2024 Rev.0','field stop trench IGBT with diode, 650 V, 60 A',"""vces_max_V|2|//650
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//120
ic_max_A|2|//60
icm_A|2|//240
if_25C_A|2|//120
if_max_A|2|//60
pd_W|2|//384.6
pd_100C_W|2|//192.3
tj_max_C|2|//175
short_circuit_us|2|5//||400 V, VGE 15 V, start at 25 C
theta_jc_K_W|2|//0.39
diode_theta_jc_K_W|2|//0.63
theta_ja_K_W|2|//40
vge_th_V|3|4.5/5.48/6.5||VCE = VGE, 6 mA
vce_sat_V|3|1.5/1.74/2.0
vce_sat_175C_V|3|/2.16/
vce_sat_at_A|3|/60/
cies_pF|3|/2874/
coes_pF|3|/195/
cres_pF|3|/33/
eon_mJ|3|/2.7/
eoff_mJ|3|/1.3/
eon_175C_mJ|3|/2.8/
eoff_175C_mJ|3|/1.8/
switching_at_A|3|/60/
switching_at_V|3|/400/
rg_test_ohm|3|/10/
qg_nC|3|/106/
diode_vf_V|4|1.4/1.55/1.9
diode_vf_175C_V|4|/1.56/
diode_vf_at_A|4|/60/
diode_trr_ns|4|/137/
diode_trr_175C_ns|4|/213/
diode_qrr_nC|4|/1.9/|1000
diode_qrr_175C_nC|4|/4.2/|1000
diode_erec_mJ|4|/375/|0.001
diode_erec_175C_mJ|4|/1001/|0.001""",
      [sat(5,3,(1.294,20.65),'25 C','Fig 4',OPEN),sat(5,3,(2.346,68.43),'175 C','Fig 4',OPEN,'_175C'),*loss(7,3,(68.71,3.356),(61.43,1.391),'400 V, VGE 15 V, RG 10 ohm, 25 C','Fig 16',OPEN),
       vf(7,4,(1.61,65.67),'25 C','Fig 17',OPEN)],{},{'KGF60N65KDFA':{}},body('TO-247-3',[15.9,5.0,20.85],12),
      q=dict(A=60,V=400,R=10,D=60,H=175,C=25,G='400 V, 60 A',Q='60 A, 400 V, 500 A/µs'))
sheet('lcsc/C400994','KEC','KEC KGF50N60KDA, field stop trench IGBT with diode','Revision No : 3','field stop trench IGBT with diode, 600 V, 50 A',"""vces_max_V|1|//600
vge_max_V|1|//20
ic_25C_A|1|//100
ic_max_A|1|//50
icm_A|1|//150
if_max_A|1|//50
pd_W|1|//277
pd_100C_W|1|//111
tj_max_C|1|//150
theta_jc_K_W|1|//0.45
diode_theta_jc_K_W|1|//1.0
theta_ja_K_W|1|//40
short_circuit_us|2|10//||300 V, VGE 15 V, TC 100 C
vge_th_V|2|4.5/5.5/7||VCE = VGE, 5 mA
vce_sat_V|2|/1.65/2.1
vce_sat_125C_V|2|/1.9/
vce_sat_at_A|2|/50/
cies_pF|2|/4000/5200
coes_pF|2|/250/
cres_pF|2|/150/
eon_mJ|2|/1.25/1.65
eoff_mJ|2|/0.95/1.25
eon_125C_mJ|2|/1.25/
eoff_125C_mJ|2|/1.15/
switching_at_A|2|/50/
switching_at_V|2|/300/
rg_test_ohm|2|/10/
qg_nC|2|/200/
diode_vf_V|3|/1.8/2.5
diode_vf_125C_V|3|/1.9/
diode_vf_at_A|3|/50/
diode_trr_ns|3|/100/
diode_trr_125C_ns|3|/175/
diode_qrr_nC|3|/1.1/|1000
diode_qrr_125C_nC|3|/2.3/|1000""",(),{k:'The axes of the curves (p. 4 to 7) could not be read from the page.' for k in ('vce_sat_vs_ic','eon_vs_ic','eoff_vs_ic','diode_vf_vs_if')},
      {'KGF50N60KDA':{}},body('TO-247-3',[15.9,5.0,20.85],1),q=dict(A=50,V=300,R=10,D=50,H=125,C=30,G='300 V, 50 A',Q='50 A, 300 V, 600 A/µs'))
sheet('lcsc/C2880445','Toshiba','Toshiba GT50JR22, reverse conducting IGBT for current resonance','Rev.2.0','reverse conducting IGBT for current resonance, 600 V, 44 A',"""vces_max_V|2|//600
vge_max_V|2|//25
ic_25C_A|2|//50
ic_max_A|2|//44
icm_A|2|//100||1 ms
if_25C_A|2|//40||DC, TC not stated
pd_W|2|//230
pd_100C_W|2|//115
tj_max_C|2|//175
theta_jc_K_W|2|//0.65
vge_th_V|3|4.5//7.5||cut-off voltage at 50 mA, VCE 5 V
vce_sat_V|3|/1.55/2.2
vce_sat_at_A|3|/50/
cies_pF|3|/2700/
diode_vf_V|3|/2.1/
diode_vf_at_A|3|/15/
diode_trr_ns|3|/0.35/|1000""",(),
      {**{k:'The sheet gives no switching energy: the part is meant for resonant circuits; its switching times hold for a resistive load.' for k in ('eon_mJ','eoff_mJ','eon_vs_ic','eoff_vs_ic','switching_at_A','switching_at_V','rg_test_ohm')},
       'qg_nC':'Only in a figure.','coes_pF':'Only in a figure.','cres_pF':'Only in a figure.','short_circuit_us':'The sheet gives no short-circuit withstand time.','diode_qrr_nC':'The sheet gives no recovery charge.',
       'diode_theta_jc_K_W':'The sheet gives one thermal resistance, for the collector dissipation.','vce_sat_vs_ic':'The curves could not be read from the page.','diode_vf_vs_if':'The curves could not be read from the page.'},
      {'GT50JR22':{}},body('TO-3P-3 (TO-3P(N), 2-16C1S)',[15.5,4.5,20],6),q=dict(A=50,D=15,C=10,Q='15 A, 20 A/µs'))
sheet('lcsc/C2761787','Hangzhou Silan Microelectronics','Silan SGT50T65FD1, field stop IV IGBT with diode','版本号：1.2','field stop IGBT with diode, 650 V, 50 A',"""vces_max_V|2|//650
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//100
ic_max_A|2|//50
icm_A|2|//150
if_25C_A|2|//25||diode, TC 25 C
pd_W|2|//235
tj_max_C|2|//150
theta_jc_K_W|2|//0.53
diode_theta_jc_K_W|2|//1.48
vge_th_V|3|4.0/5.0/6.5||VCE = VGE, 250 µA
vce_sat_V|3|/2/
vce_sat_125C_V|3|/2.2/
vce_sat_at_A|3|/50/
cies_pF|3|/4500/
coes_pF|3|/100/
cres_pF|3|/42/
eon_mJ|3|/2.8/
eoff_mJ|3|/1.0/
switching_at_A|3|/50/
switching_at_V|3|/400/
rg_test_ohm|3|/10/
qg_nC|3|/148/
diode_vf_V|3|/1.95/
diode_vf_125C_V|3|/1.7/
diode_vf_at_A|3|/25/
diode_trr_ns|3|/33/
diode_qrr_nC|3|/65/""",
      [sat(4,2,(1.957,46.64),'25 C','Figure 3',OPEN),sat(4,2,(2.179,46.17),'125 C','Figure 3',OPEN,'_125C'),*loss(6,2,(52.13,3240),(50.37,1086),'400 V, VGE 15 V, RG 10 ohm, 25 C','Figure 15',OPEN,y=.001),
       vf(6,3,(1.677,13.97),'25 C','Figure 16',OPEN),vf(6,3,(1.454,14.44),'125 C','Figure 16',OPEN,'_125C')],
      {'short_circuit_us':'The sheet gives no short-circuit withstand time.'},
      {'SGT50T65FD1P7':dict(pkg=body('TO-247-3',[15.8,5.0,21.0],8)),'SGT50T65FD1PN':dict(pkg=body('TO-3P-3',[15.5,4.8,20.25],8))},q=dict(A=50,V=400,R=10,D=25,H=125,C=30,G='400 V, 50 A',Q='25 A, 200 A/µs'))
sheet('lcsc/C3975126','China Resources Microelectronics','CR Micro CRG75T65AK5HD, trench field stop IGBT with diode','2022V02','trench field stop IGBT with diode, 650 V, 75 A',"""vces_max_V|2|//650
vge_max_V|2|//20
vge_transient_max_V|2|//30
ic_25C_A|2|//90||TC 25 C, limited by the bond wires
ic_max_A|2|//75
icm_A|2|//300
if_25C_A|2|//90
if_max_A|2|//75
pd_W|2|//468
pd_100C_W|2|//234
tj_max_C|2|//175
theta_jc_K_W|2|//0.32
diode_theta_jc_K_W|2|//0.4
theta_ja_K_W|2|//40
vge_th_V|2|3.5//6.5||VCE = VGE, 250 µA
vce_sat_V|2|/1.65/2.1
vce_sat_150C_V|2|/2.2/
vce_sat_at_A|2|/75/
cies_pF|3|/5477/
coes_pF|3|/278/
cres_pF|3|/30/
eon_mJ|3|/4.95/
eoff_mJ|3|/2.17/
eon_150C_mJ|3|/5.08/
eoff_150C_mJ|3|/2.30/
switching_at_A|3|/75/
switching_at_V|3|/400/
rg_test_ohm|3|/10/
qg_nC|3|/173/
diode_vf_V|3|/1.65/2.30
diode_vf_150C_V|3|/1.50/
diode_vf_at_A|3|/75/
diode_trr_ns|3|/59/
diode_qrr_nC|3|/224.6/""",(),{'short_circuit_us':'The sheet gives no short-circuit withstand time.',
       **{k:'The curves (p. 4 to 6) could not be read from the page.' for k in ('vce_sat_vs_ic','eon_vs_ic','eoff_vs_ic','diode_vf_vs_if')}},
      {'CRG75T65AK5HD':{}},body('TO-247-3',[15.8,4.9,20.95],8),q=dict(A=75,V=400,R=10,D=75,H=150,C=30,G='520 V, 75 A',Q='75 A, 200 A/µs'),
      notes=['Footnote a4 (p. 3): in overload the junction may work at up to 175 C, with a duty below 20 % and for 60 s at most. The rating table prints -40 to 175 C without this limit.'])

if __name__=='__main__':
    sys.exit(rowgen.main('igbt',F,__doc__))
