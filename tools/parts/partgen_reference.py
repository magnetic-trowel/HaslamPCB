# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of voltage references (class reference): adjustable and fixed shunt references, series references.

    partgen_reference.py CACHE MPN... | all [--show]          rowgen.py describes the entries

reference_V is the value at 25 C between the reference pin and the anode, or the output; tolerance_pct the largest deviation of its
limits from the nominal value. reference_deviation_mV is the difference between the largest and the smallest value over the temperature
range. Stability of a shunt with a capacitor: stable_current_vs_load_* gives, for one cathode voltage, the cathode current above which
the part is stable against load capacitance; outside the capacitances of the curve it is stable at any current, and a value at the top of
the figure means that no stable current is shown.
"""
import sys

import rowgen

F = {}
TI = 'Texas Instruments'
VT = ('reference_vs_temperature','temperature_C','reference_V')
GAIN = ('gain_vs_frequency','frequency_Hz','gain_dB')
PHASE = ('phase_vs_frequency','frequency_Hz','phase_deg')
Z = ('impedance_vs_frequency','frequency_Hz','impedance_ohm')
STABLE = 'The sheet gives curves, not one range: '
rowgen.PADS['DBZ'] = ('DBZ0003A','SOT-23-3 (DBZ0003A)',[2.92,1.3,1.12],[['1',-1.05,-.95,1.3,.6],['2',-1.05,.95,1.3,.6],['3',1.05,0,1.3,.6]],'1.3 0.6 2.1 0.95')


def lp(page):
    return dict(name='TO-92 (LP0003A)',body_mm=[4.83,3.68,5.34],loc=f'p. {page} package outline LP0003A',nolands=f'Through hole: p. {page+1} gives the hole pattern.')


def fig(kind,page,index,x,y,cond,title,*opt,sx=1,sy=1):
    return (page,index,(x,y),*kind,sx,sy,cond,title,*opt)


def stable(name,page,index,points,cond,title,*opt,sx=1,sy=1):
    return (page,index,points,'stable_current_vs_load_'+name,'load_uF','cathode_mA',sx,sy,cond,title,*opt)


def spread(row,factor=1):
    """tolerance_pct from the limits of a row min/typ/max."""
    lo,typ,hi = (float(v) for v in row.split('/'))
    return dict(max=round(max(typ-lo,hi-typ)/typ*100,3))


def theta(page,pkg,ja,jt=None,jb=None):
    return f'\ntheta_ja_K_W|{page}|/{ja}/|1|{pkg}, JEDEC board'+''.join(f'\n{k}|{page}|/{v}/|1|{pkg}' for k,v in (('theta_jc_top_K_W',jt),('theta_jb_K_W',jb)) if v)


RANGE = {'C':'0 to 70 C','I':'-40 to 85 C','Q':'-40 to 125 C'}
NOZ = 'The figure is a picture, not a vector drawing.'

# --- Texas Instruments TL431, TL432: 2.495 V adjustable shunt references
P431 = {('TL431','DBZ'):'CATHODE REF ANODE',('TL432','DBZ'):'REF CATHODE ANODE',('TL431','DBV'):'NC;substrate, to ANODE or open;CATHODE;REF;ANODE',
        ('TL432','DBV'):'NC ANODE NC CATHODE REF',('TL431','DCK'):'CATHODE;to ANODE or open;REF;NC;NC;ANODE',('TL431','D'):'CATHODE ANODE ANODE NC NC ANODE ANODE REF',
        ('TL431','PW'):'CATHODE NC NC NC NC ANODE NC REF',('TL431','LP'):'CATHODE ANODE REF'}
THETA431 = {'DBZ':('206','76'),'DBV':('206','131'),'DCK':('259','87'),'D':('97','39'),'PW':('149','65'),'LP':('140','55')}
G431 = {'C':(6,'0.4//1','0.4/1.2'),'I':(7,'0.4//1','0.8/2.5'),'Q':(8,'0.4//1','0.8/2.5'),'AC':(9,'0.4//0.6','0.8/1.2'),'AI':(10,'0.4//0.7','0.8/2.5'),'AQ':(11,'0.4//0.7','0.8/2.5'),
        'BC':(12,'0.4//0.6','0.8/1.2'),'BI':(13,'0.4//0.7','0.8/2.5'),'BQ':(14,'0.4//0.7','0.8/2.5')}
V431 = {'':'2440/2495/2550','A':'2470/2495/2520','B':'2483/2495/2507'}


def p431(mpn):
    base,rest = mpn[:5],mpn[5:]
    grade = next(g for g in ('AC','AI','AQ','BC','BI','BQ','C','I','Q') if rest.startswith(g))
    pkg = next(p for p in ('DBZ','DBV','DCK','D','PW','LP') if rest[len(grade):].startswith(p))
    page,imin,idev = G431[grade]
    v,t = V431[grade[:-1]],grade[-1]
    low = pkg=='DBZ' or base=='TL432'
    dev = '6/16' if grade=='BC' else '14/34' if grade in ('BI','BQ','Q','AQ') else {'C':('4/25','6/16'),'I':('5/50','14/34')}[t][low]
    b = pkg in ('DBZ','DBV','DCK') or base=='TL432' or t=='Q' or grade[0]=='B'
    pg,ix,right,name = (18,1,[(3.975,19.77),(5.2,5.)],'Figure 6-18') if b else (17,3,[(1.58,24.63)],'Figure 6-16')
    o = dict(tol=.012,strokes=1.)
    what = 'typical limit, 25 C, 150 ohm to the supply, '
    return dict(pkg={'D':'D8','PW':'PW8','DBV':'DBV5','DCK':'DCK6','LP':lp(78)}.get(pkg,pkg),pins=P431[base,pkg],what=f"{ {'':2,'A':1,'B':.5}[grade[:-1]]:g} %, {RANGE[t]}",
      rows=f"""reference_V|{page}|{v}|0.001|VKA = Vref, 10 mA, 25 C
reference_deviation_mV|{page}|/{dev}|1|largest less smallest value over {RANGE[t]}, 10 mA
reference_input_deviation_uA|{page}|/{idev}|1|over {RANGE[t]}, 10 mA
cathode_min_mA|{page}|/{imin.replace('//','/')}|1|VKA = Vref
reference_vs_cathode_mV_V|{page}|-2.7/-1.4/|1|cathode from Vref to 10 V, 10 mA; min is the largest magnitude
reference_vs_cathode_high_mV_V|{page}|-2/-1/|1|cathode from 10 to 36 V, 10 mA; min is the largest magnitude
reference_input_uA|{page}|/2/4|1|10 mA, R1 10 kohm
off_current_uA|{page}|/0.1/{1 if len(grade)==1 else 0.5}|1|VKA 36 V, Vref 0
dynamic_impedance_ohm|{page}|/0.2/0.5|1|1 to 100 mA, up to 1 kHz"""+theta(5,pkg,*THETA431[pkg]),
      calc=dict(tolerance_pct=(spread(v),'of the limits at 25 C',f'p. {page} electrical characteristics')),
      gaps=dict(load_capacitance_uF=STABLE+f'stable_current_vs_load_* ({name}).'),
      figures=[stable('vka_vref',pg,ix,[(.0205,28.41),*right],what+'cathode at Vref',name+', curve A',dict(o,within=.01)),stable('vka5V',pg,ix,[(.0344,29.91),(1.154,37.83)],what+'cathode at 5 V',name+', curve B',dict(o,within=.01)),
               stable('vka10V',pg,ix,[(.0734,13.5),(.1755,39.33),(.2684,51.7),(.4844,36.9)],what+'cathode at 10 V',name+', curve C',o),
               stable('vka15V',pg,ix,[(.0982,6.75),(.184,19.79),(.3173,15.2),(.486,4.13)],what+'cathode at 15 V',name+', curve D',o)])


rowgen.PADS['PW8'] = ('PW0008A','TSSOP-8 (PW0008A)',[4.4,3,1.2],rowgen.dual(8,5.8,.65,1.5,.45),'1.5 0.45 0.65 5.8')
OUT431 = 'VKA = Vref*(1 + R1/R2) + Iref*R1, R1 from the cathode to REF, R2 from REF to the anode'
F['ti/tl431'] = dict(maker=TI,family='Texas Instruments TL431, adjustable shunt reference',summary='2.495 V adjustable shunt reference to 36 V and 100 mA, {what}',
 rows="""cathode_max_V|5|//36|1|recommended operating conditions
cathode_abs_max_V|5|//37|1|absolute maximum
cathode_max_mA|5|//100|1|recommended operating conditions
cathode_abs_max_mA|5|//150|1|absolute maximum, continuous
tj_max_C|5|//150|1|absolute maximum""",
 equations={'output_setting':(OUT431,'p. 19 parameter measurement information','R1 = R2 = 10 kohm: 2*2.495 + 2 uA * 10 kohm = 5.01 V')},
 gaps=dict(phase_vs_frequency='The sheet draws the gain only.'),
 figures=[fig(VT,15,1,46.22,2493,'cathode at Vref, 10 mA, the part of 2495 mV; x = free-air temperature','Figure 6-1',sy=1e-3),
          fig(GAIN,16,5,59.94,35.47,'typical, 10 mA, 25 C, in the test circuit of Figure 6-11','Figure 6-10',dict(tol=.012),sx=1e3),
          fig(Z,17,1,174.6,.4587,'typical, 10 mA, 25 C','Figure 6-12',dict(tol=.012,within=.01),sx=1e3)],
 parts={m:p431(m) for m in 'TL431CDBZR TL431IDBZR TL431QDBZR TL431ACDBZR TL431AIDBZR TL431AQDBZR TL431BCDBZR TL431BIDBZR TL431BQDBZR TL432CDBZR TL432IDBZR TL432ACDBZR TL432AIDBZR TL432AQDBZR TL432BCDBZR TL432BIDBZR TL432BQDBZR '
        'TL431IDBVR TL431AIDBVR TL431BIDBVR TL431BQDBVR TL432AIDBVR TL431AIDCKR TL431BIDCKR TL431BQDCKR TL431CDR TL431IDR TL431ACDR TL431AIDR TL431BCDR TL431BIDR TL431BQDR TL431ACPWR '
        'TL431CLPR TL431ILPR TL431ACLPR TL431AILPR TL431BCLPR TL431BILPR'.split()})


# --- its later kin: TL431LI, ATL431LI, ATL431 (2.5 V), TLV431, TLVH431 (1.24 V)
def adjustable(mpn,base,grades,pkgs,pins,volts,rows,page=None,cond='1 mA',**extra):
    """One part of an adjustable family: MPN = base + grade + package + R; rows(grade letter for accuracy, temperature letter, package)."""
    rest = mpn[len(base):]
    grade = next(g for g in grades if rest.startswith(g))
    pkg = next(p for p in pkgs if rest[len(grade):].startswith(p))
    acc,t = grade[:-1],grade[-1]
    v,pct,pg = volts[acc]
    return dict(pkg=pkgs[pkg],pins=pins[pkg],what=f'{pct} %, {RANGE[t]}',
                rows=f'reference_V|{pg}|{v}|{0.001 if float(v[:4])>9 else 1}|VKA = Vref, {cond}, 25 C\n'+rows(acc,t,pkg),
                calc=dict(tolerance_pct=(spread(v),'of the limits at 25 C',f'p. {pg} electrical characteristics')),**extra)


GR = ('AC','AI','AQ','BC','BI','BQ','C','I','Q')
C1,C2 = 'CATHODE REF ANODE','REF CATHODE ANODE'


DQN = dict(name='X2SON-4 (DQN0004A)',body_mm=[1,1,.4],loc='p. 38 package outline DQN0004A',
           nolands='p. 39: four lands of 0.36 x 0.21 mm with a cut corner, 0.86 and 0.65 mm apart centre to centre, around a pad of 0.48 mm square turned by 45 degrees; rectangles along the axes do not describe it.')


def li(base,dev,v,imin):
    def rows(acc,t,pkg):
        return f"""reference_deviation_mV|5|/{dev[t]}|1|largest less smallest value over {RANGE[t]}, 1 mA
cathode_min_mA|5|{imin}|VKA = Vref"""+(theta(4,'DBZ','371.7','145.9','104.7') if pkg=='DBZ' else theta(4,'DQN','173.7','185.5','119.9')+'\ntheta_jc_bot_K_W|4|/93.0/|1|DQN')
    return lambda mpn:adjustable(mpn,mpn[:len(base)],GR,{'DBZ':'DBZ','DQN':DQN},{'DBZ':C2 if '432' in mpn else C1,'DQN':'1=ANODE 2=NC 3=CATHODE 4=REF 5=PAD'},v,rows)


def LI(name,v,first,low,figures):
    return dict(maker=TI,summary=f'{v} V adjustable shunt reference to 36 V and 15 mA with a small reference input current, '+'{what}',
 rows=f"""reference_input_deviation_uA|5|/0.1/0.3|1|over the temperature range, 1 mA
reference_vs_cathode_mV_V|5|-2.7/-1.4/|1|cathode from Vref to 10 V, 1 mA; min is the largest magnitude
reference_vs_cathode_high_mV_V|5|-2/-1/|1|cathode from 10 to 36 V, 1 mA; min is the largest magnitude
reference_input_uA|5|/0.2/0.4|1|1 mA, R1 10 kohm
off_current_uA|5|/0.1/1|1|VKA 36 V, Vref 0
dynamic_impedance_ohm|5|/0.3/0.65|1|1 to 15 mA
cathode_max_V|4|//36|1|recommended operating conditions
cathode_abs_max_V|4|//37|1|absolute maximum
cathode_max_mA|4|//15|1|recommended operating conditions
cathode_abs_max_mA|4|//18|1|absolute maximum, continuous
tj_max_C|4|-40//150|1|absolute maximum""",
 equations={'output_setting':(OUT431,'p. 9 parameter measurement information',f'R1 = R2 = 10 kohm: 2*{v} + 0.2 uA * 10 kohm = {2*float(v)+.002:.3f} V')},
 gaps=dict(load_capacitance_uF=STABLE+f'stable_current_vs_load_* ({first}{low}).'),figures=figures)


def curves_li(page_t,at_t,gate,phase,z,frame,fz,stab,title,g,h,at_z):
    o = lambda ends:dict(tol=.012,ends={ends[0]:ends[1]})
    x = ('log!',100,1e7)
    return [fig(VT,6,0,*at_t,'cathode at Vref, 1 mA; x = free-air temperature','Figure 1',sy=1e-3 if at_t[1]>9 else 1),
            fig(GAIN,7,0,*gate,'typical, 10 mA, 25 C',g,o(((7,*frame),(x,('linear!',0,75))))),
            fig(PHASE,7,0,*phase,'typical, 10 mA, 25 C; the right-hand scale',g,o(((7,*frame),(x,('linear!',0,200))))),
            fig(Z,7,2,*z,f'typical, {at_z}, 25 C',h,o(((7,*fz),(('log!',1e3,2e6),('log!',.1,100))))),
            *[stable(n,8,0,[at],f'typical limit, 25 C, 150 ohm to the supply, cathode at {w}',f'{title}, curve {c}',dict(tol=.012)) for n,w,c,at in stab]]


F['ti/tl431li'] = dict(LI('TL431LI','2.495','Figure 12','',curves_li(6,(39.74,2.4974),(2.505e5,25.8),(1.344e5,72.35),(9.598e4,.9366),(177,177),(188,383),
      [('vka_vref','Vref','A',(.1124,7.475)),('vka5V','5 V','B',(.1,4.102)),('vka10V','10 V','C',(.1,2.001))],'Figure 12','Figure 6','Figure 8','10 mA')),
 family='Texas Instruments TL431LI, adjustable shunt reference',
 parts={m:li('TL431LI',{'C':'2.5/11','I':'6/17','Q':'10/27'},{'A':('2470/2495/2520',1,5),'B':('2483/2495/2507',.5,5)},'//1|1')(m) for m in
        'TL431LIACDBZR TL431LIAIDBZR TL431LIAQDBZR TL431LIBCDBZR TL431LIBIDBZR TL431LIBQDBZR TL432LIACDBZR TL432LIAIDBZR TL432LIAQDBZR TL432LIBCDBZR TL432LIBIDBZR TL432LIBQDBZR'.split()})
F['ti/atl431li'] = dict(LI('ATL431LI','2.5','Figure 13 above 1 mA; the curves of Figure 15 go on below 1 mA nearly straight down','',curves_li(6,(41.49,2.501),(2.387e5,26.34),(1.209e5,74.7),(9.903e4,.9589),(177,157),(188,370),
      [('vka_vref','Vref','A',(.119,7.454)),('vka5V','5 V','B',(.1,4.103)),('vka10V','10 V','C',(.1,1.999))],'Figure 13','Figure 7','Figure 9','1 mA')),
 family='Texas Instruments ATL431LI, adjustable shunt reference',
 parts={m:li('ATL431LI',{'I':'6/17','Q':'10/27'},{'A':('2475/2500/2525',1,5),'B':('2487/2500/2512',.5,5)},'/65/80|0.001')(m) for m in
        'ATL431LIAIDBZR ATL431LIAQDBZR ATL431LIBIDBZR ATL431LIBQDBZR ATL432LIAIDBZR ATL432LIAQDBZR ATL432LIBIDBZR ATL432LIBQDBZR ATL431LIAIDQNR ATL431LIAQDQNR ATL431LIBIDQNR ATL431LIBQDQNR'.split()})

DEVA = {'I':'5/15','Q':'6/34'}
F['ti/atl431'] = dict(maker=TI,family='Texas Instruments ATL431, adjustable shunt reference',summary='2.5 V adjustable shunt reference to 36 V, regulating from 35 uA to 100 mA, {what}',
 rows="""reference_input_deviation_uA|4|/20/50|0.001|over the temperature range, 1 mA
cathode_min_mA|4|/20/35|0.001|VKA = Vref
reference_vs_cathode_mV_V|4|-2.7/-0.4/|1|cathode from Vref to 10 V, 1 mA; min is the largest magnitude
reference_vs_cathode_high_mV_V|4|-2/-0.1/|1|cathode from 10 to 36 V, 1 mA; min is the largest magnitude
reference_input_uA|4|/30/150|0.001|1 mA, R1 10 kohm
off_current_uA|4|/0.05/0.2|1|VKA 36 V, Vref 0
dynamic_impedance_ohm|4|/0.05/0.3|1|1 to 100 mA, up to 1 kHz
cathode_max_V|3|//36|1|recommended operating conditions
cathode_abs_max_V|3|//40|1|absolute maximum
cathode_max_mA|3|//100|1|recommended operating conditions
cathode_abs_max_mA|3|//150|1|absolute maximum, continuous
tj_max_C|3|-40//150|1|absolute maximum"""+theta(4,'DBZ','331.8','106.5','64.6'),
 equations={'output_setting':(OUT431,'p. 9 parameter measurement information','R1 = R2 = 100 kohm: 2*2.5 + 30 nA * 100 kohm = 5.003 V')},
 gaps=dict(load_capacitance_uF='The sheet draws stable and unstable areas over capacitance and cathode current (Figures 5-14 to 5-21, ESR below 20 mohm), some with an unstable band between two stable areas; at a cathode voltage of 15 V all of the area is stable.',
           gain_vs_frequency='The lines of Figure 5-10 could not be read from the page: they are not drawn as lines.',phase_vs_frequency='The lines of Figure 5-10 could not be read from the page: they are not drawn as lines.'),
 figures=[fig(VT,5,1,25,2500,'cathode at Vref, 1 mA, the part of 2500 mV; x = free-air temperature','Figure 5-1',sy=1e-3),fig(Z,6,5,1.122e4,.3484,'typical, in the test circuit of Figure 6-5','Figure 5-11')],
 parts={m:adjustable(m,m[:6],GR,{'DBZ':'DBZ'},{'DBZ':C2 if '432' in m else C1},{'A':('2475/2500/2525',1,4),'B':('2487/2500/2512',.5,4)},
        lambda a,t,p:f'reference_deviation_mV|4|/{DEVA[t]}|1|largest less smallest value over {RANGE[t]}, 1 mA|~') for m in
        'ATL431AIDBZR ATL431AQDBZR ATL431BIDBZR ATL431BQDBZR ATL432AIDBZR ATL432AQDBZR ATL432BIDBZR ATL432BQDBZR'.split()})

V124 = lambda p:{'':('1.222/1.24/1.258',1.5,p),'A':('1.228/1.24/1.252',1,p+1),'B':('1.234/1.24/1.246',.5,p+2)}
FULL = {'C':('1.21//1.27','1.221//1.259','1.227//1.253'),'I':('1.202//1.278','1.215//1.265','1.224//1.259'),'Q':('1.194//1.286','1.209//1.271','1.221//1.265')}
DEV124,IDEV124 = {'C':'4/12','I':'6/20','Q':'11/31'},{'C':'0.05/0.3','I':'0.1/0.4','Q':'0.15/0.5'}


def lv(first,top,iref,th,zmax,vtop,imin):
    def rows(acc,t,pkg):
        p = first+' AB'.index(acc or ' ')
        return f"""reference_full_V|{p}|{FULL[t][' AB'.index(acc or ' ')]}|1|VKA = Vref, 10 mA, over {RANGE[t]}
reference_deviation_mV|{p}|/{DEV124[t]}|1|largest less smallest value over {RANGE[t]}, 10 mA
reference_input_deviation_uA|{p}|/{IDEV124[t]}|1|over {RANGE[t]}, 10 mA
cathode_min_mA|{p}|/{imin(acc,t)}|0.001|VKA = Vref
reference_vs_cathode_mV_V|{p}|-2.7/-1.5/|1|cathode from Vref to {vtop} V, 10 mA; min is the largest magnitude
reference_input_uA|{p}|/{iref(acc)}/0.5|1|10 mA, R1 10 kohm
off_current_uA|{p}|/{'0.001' if vtop==6 else '0.02'}/0.1|1|VKA {vtop} V, Vref 0
dynamic_impedance_ohm|{p}|/0.25/0.4|1|0.1 to {zmax} mA, up to 1 kHz"""+theta(first-1,pkg,*THETA431[pkg])
    return rows


PKG431 = {'DBZ':'DBZ','DBV':'DBV5','DCK':'DCK6','D':'D8'}
P124 = {'DBZ':C2,'DBV':P431['TL431','DBV'],'DCK':P431['TL431','DCK'],'D':P431['TL431','D'],'LP':P431['TL431','LP']}
TLV = lv(5,20,lambda a:'0.1' if a=='B' else '0.15',None,15,6,lambda a,t:'55/100' if a=='B' or t=='Q' else '55/80')
F['ti/tlv431'] = dict(maker=TI,family='Texas Instruments TLV431, adjustable shunt reference',summary='1.24 V adjustable shunt reference to 6 V and 15 mA, {what}',
 rows="""cathode_max_V|4|//6|1|recommended operating conditions
cathode_abs_max_V|4|//7|1|absolute maximum
cathode_max_mA|4|//15|1|recommended operating conditions
cathode_abs_max_mA|4|//20|1|absolute maximum, continuous
tj_max_C|4|//150|1|absolute maximum""",
 equations={'output_setting':(OUT431,'p. 17 Figure 6-2','R1 = R2 = 10 kohm: 2*1.24 + 0.15 uA * 10 kohm = 2.4815 V')},
 gaps=dict(load_capacitance_uF='The sheet draws stability boundaries (Figure 5-18) and the phase margin against capacitance (Figures 5-19 to 5-21) as pictures.',
           **{k:f'{a} is a picture, not a vector drawing.' for k,a in (('reference_vs_temperature','Figure 5-1'),('gain_vs_frequency','Figure 5-14'),('phase_vs_frequency','Figure 5-14'),('impedance_vs_frequency','Figure 5-15'))}),
 parts={m:adjustable(m,'TLV431',GR,dict(PKG431,LP=lp(49)),P124,V124(5),TLV,cond='10 mA') for m in
        'TLV431CDBZR TLV431IDBZR TLV431ACDBZR TLV431AIDBZR TLV431BCDBZR TLV431BIDBZR TLV431BQDBZR TLV431CDBVR TLV431IDBVR TLV431ACDBVR TLV431AIDBVR TLV431BCDBVR TLV431BIDBVR TLV431BQDBVR TLV431AIDR TLV431AILPR TLV431BILPR'.split()})
TLVH = lv(6,80,lambda a:'0.1',None,70,18,lambda a,t:'60/100')
F['ti/tlvh431'] = dict(maker=TI,family='Texas Instruments TLVH431, adjustable shunt reference',summary='1.24 V adjustable shunt reference to 18 V and 70 mA, {what}',
 rows="""cathode_max_V|5|//18|1|recommended operating conditions
cathode_abs_max_V|5|//20|1|absolute maximum
cathode_max_mA|5|//70|1|recommended operating conditions
cathode_abs_max_mA|5|//80|1|absolute maximum
tj_max_C|5|//150|1|absolute maximum""",
 equations={'output_setting':(OUT431,'p. 12 Figure 6-2','R1 = R2 = 10 kohm: 2*1.24 + 0.1 uA * 10 kohm = 2.481 V')},
 gaps=dict(load_capacitance_uF='The sheet draws the phase margin against capacitance for six cathode currents (Figures 5-15 to 5-17) as small pictures and names no limit.',
           gain_vs_frequency='Figure 5-11 is a picture, not a vector drawing.',phase_vs_frequency='Figure 5-11 is a picture, not a vector drawing.',impedance_vs_frequency='The sheet has no figure of the impedance against frequency.'),
 figures=[fig(VT,9,1,28.42,1.244,'cathode at Vref, 10 mA; x = junction temperature','Figure 5-1',dict(tol=.02))],
 parts={m:adjustable(m,m[:7],GR,dict(PKG431,LP=lp(49)),dict(P124,DBZ=C1) if '432' in m else P124,V124(6),TLVH,cond='10 mA') for m in
        'TLVH431IDBZR TLVH431QDBZR TLVH431AIDBZR TLVH431AQDBZR TLVH431BIDBZR TLVH431BQDBZR TLVH432IDBZR TLVH432AIDBZR TLVH432AQDBZR TLVH432BIDBZR TLVH432BQDBZR TLVH431IDBVR TLVH431AIDBVR TLVH431BIDBVR TLVH431BQDBVR '
        'TLVH431AIDCKR TLVH431BIDCKR TLVH431BQDCKR TLVH431AILPR TLVH431BILPR'.split()})


# --- Texas Instruments LM4040: fixed shunt references
# page, the two grades, voltage and temperature code, voltage | error at 25 C, mV | over the range | smallest current, uA | over the range | drift at 10 mA |
# at 1 mA | its limit | change to 1 mA, mV | over the range | change 1 to 15 mA, mV | over the range | impedance, ohm | noise, uV
T4040 = """6 AB 20I 2.048 | 2 4.1 | 15 17 | 45/75 45/75 | 80 80 | 20 | 15 | 100 100 | 0.3/0.8 0.3/0.8 | 1 1 | 2.5/6 2.5/6 | 8 8 | 0.3/0.8 0.3/0.8/Ω | 35
7 CD 20I 2.048 | 10 20 | 23 40 | 45/75 45/75 | 80 80 | 20 | 15 | 100 150 | 0.3/0.8 0.3/1 | 1 1.2 | 2.5/6 2.5/8 | 8 10 | 0.3/0.9 0.3/1.1/Ω | 35
8 CD 20Q 2.048 | 10 20 | 30 50 | 45/75 45/75 | 80 80 | 20 | 15 | 100 150 | 0.3/0.8 0.3/1 | 1 1.2 | 2.5/6 2.5/8 | 8 10 | 0.3/0.9 0.3/1.1/Ω | 35
9 AB 25I 2.5 | 2.5 5 | 19 21 | 45/75 45/75 | 80 80 | 20 | 15 | 100 100 | 0.3/0.8 0.3/0.8 | 1 1 | 2.5/6 2.5/6 | 8 8 | 0.3/0.8 0.3/0.8/Ω | 35
10 CD 25I 2.5 | 12 25 | 29 49 | 45/75 45/75 | 80 80 | 20 | 15 | 100 150 | 0.3/0.8 0.3/1 | 1 1.2 | 2.5/6 2.5/8 | 8 10 | 0.3/0.9 0.3/1.1/Ω | 35
11 CD 25Q 2.5 | 12 25 | 38 63 | 45/75 45/75 | 80 80 | 20 | 15 | 100 150 | 0.3/0.8 0.3/1 | 1 1.2 | 2.5/6 2.5/8 | 8 10 | 0.3/0.9 0.3/1.1/Ω | 35
12 AB 30I 3 | 3 6 | 22 26 | 47/77 47/77 | 82 82 | 20 | 15 | 100 100 | 0.6/0.8 0.6/0.8 | 1.1 1.1 | 2.7/6 2.7/6 | 9 9 | 0.4/0.9 0.4/0.9/Ω | 35
13 CD 30I 3 | 15 30 | 34 59 | 45/77 45/77 | 82 82 | 20 | 15 | 100 150 | 0.4/0.8 1.4/1 | 1.1 1.3 | 2.7/6 2.7/8 | 9 11 | 0.4/0.9 0.4/1.2/Ω | 35
14 CD 30Q 3 | 15 30 | 45 75 | 47/77 47/77 | 82 82 | 20 | 15 | 100 150 | 0.4/0.8 0.4/1.1 | 1.1 1.3 | 2.7/6 2.7/8 | 9 11 | 0.4/0.9 0.4/1.2/Ω | 35
15 AB 41I 4.096 | 4.1 8.2 | 31 35 | 50/83 50/83 | 88 88 | 30 | 20 | 100 100 | 0.5/0.9 0.5/0.9 | 1.2 1.2 | 3/7 3/7 | 10 10 | 0.5/1 0.5/1/Ω | 80
16 CD 41I 4.096 | 20 41 | 47 81 | 50/83 50/83 | 88 88 | 30 | 20 | 100 150 | 0.5/0.9 0.5/1.2 | 1.2 1.5 | 3/7 3/9 | 10 13 | 0.5/1 0.5/1.3/Ω | 80
17 AB 50I 5 | 5 10 | 38 43 | 65/89 65/89 | 95 95 | 30 | 20 | 100 100 | 0.5/1 0.5/1 | 1.4 1.4 | 3.5/8 3.5/8 | 12 12 | 0.5/1.1 0.5/1.1/Ω | 80
18 CD 50I 5 | 25 50 | 58 99 | 65/89 65/89 | 95 95 | 30 | 20 | 100 150 | 0.5/1 0.5/1.3 | 1.4 1.8 | 3.5/8 3.5/10 | 12 15 | 0.5/1.1 0.5/1.5/Ω | 80
19 CD 50Q 5 | 25 50 | 75 125 | 65/89 65/89 | 95 95 | 30 | 20 | 100 150 | 0.5/1 0.5/1 | 1.4 1.8 | 3.5/8 3.5/8 | 12 12 | 0.5/1.1 0.5/1.1/Ω | 80
20 AB 82I 8.192 | 8.2 16 | 61 70 | 67/106 67/106 | 110 110 | 40 | 20 | 100 100 | 0.6/1.3 0.6/1.6 | 2.5 2.5 | 7/10 7/10 | 18 18 | 0.6/1.5 0.6/1.5/Ω | 130
21 CD 82I 8.192 | 41 82 | 94 162 | 67/106 67/111 | 110 115 | 40 | 20 | 100 150 | 0.6/1.3 0.6/1.7 | 2.5 3 | 7/10 7/15 | 18 24 | 0.6/1.5 0.6/1.9/Ω | 130
22 AB 10I 10 | 10 20 | 75 85 | 75/120 75/120 | 125 125 | 40 | 20 | 100 100 | 0.8/1.5 0.8/1.5 | 3.8 3.8 | 8/14 8/14 | 24 24 | 0.7/1.7 0.7/1.7/Ω | 180
23 CD 10I 10 | 50 100 | 115 198 | 75/120 75/130 | 125 135 | 40 | 20 | 100 150 | 0.8/1.5 0.8/2 | 3.8 4 | 8/14 8/18 | 24 29 | 0.7/1.7 0.7/2.3/Ω | 180"""


def table4040():
    for line in T4040.split('\n'):
        head,*cells = line.split(' | ')
        page,grades,code,v = head.split()
        for i,g in enumerate(grades):
            yield g+code,dict(page=int(page),v=v,row=[(c.split()*2)[i] for c in cells])


D4040 = dict(table4040())
P4040 = {'DBZ':'CATHODE;ANODE;open or to ANODE','DCK':'ANODE;open or to ANODE;CATHODE;NC;NC','LP':'open or to ANODE;CATHODE;ANODE'}


def p4040(mpn):
    code,pkg = mpn[6:-4],mpn[-4:-1]
    if mpn.endswith('LPR'):
        code,pkg = mpn[6:-3],'LP'
    d = D4040[code]
    p,v = d['page'],d['v']
    err,hot,imin,iminh,tc10,tc1,tch,low,lowh,high,highh,z,noise = d['row']
    test = 150 if float(v)>8 else 100
    span = RANGE[code[-1]]
    odd = low.split('/')[0] if float(low.split('/')[0])>float(low.split('/')[1]) else None
    f = float(v)==2.5
    o = lambda x,y:dict(tol=.02,ends={(24,x,y):(('log!',100,1e6),('log!',.1,1000))})
    return dict(pkg={'DCK':'DCK','LP':lp(59)}.get(pkg,pkg),pins=P4040[pkg],what=f'{v} V, { {"A":0.1,"B":0.2,"C":0.5,"D":1}[code[0]]:g} %, {span}',
      rows=f"""reference_V|{p}|/{v}/|1|{test} uA, 25 C
reference_error_mV|{p}|//{err}|1|largest deviation either way, {test} uA, 25 C
reference_error_hot_mV|{p}|//{hot}|1|largest deviation either way, {test} uA, over {span}
tempco_ppm_C|{p}|/{tc1}/{tch}|1|either sign, 1 mA; typical at 25 C, limit of the average over {span}|~
cathode_min_mA|{p}|/{imin}|0.001|25 C
cathode_min_hot_mA|{p}|//{iminh}|0.001|over {span}
current_regulation_low_mV|{p}|{'//'+low.split('/')[1] if odd else '/'+low}|1|change from the smallest current to 1 mA, 25 C
current_regulation_low_hot_mV|{p}|//{lowh}|1|the same over {span}
current_regulation_high_mV|{p}|/{high}|1|change from 1 to 15 mA, 25 C
current_regulation_high_hot_mV|{p}|//{highh}|1|the same over {span}
dynamic_impedance_ohm|{p}|/{z}|1|1 mA, 120 Hz, 25 C
noise_uV|{p}|/{noise}/|1|rms, 10 Hz to 10 kHz, {test} uA"""+(theta(5,pkg,'206' if pkg=='DBZ' else '252') if pkg!='LP' else ''),
      calc=dict(tolerance_pct=(dict(max=round(float(err)/float(v)/10,3)),'largest deviation at 25 C over the nominal value',f'p. {p} electrical characteristics'),
                load_capacitance_uF=(dict(min=0),'stable without a capacitor and with any','p. 25 overview')),
      gaps={**({} if f else dict(impedance_vs_frequency='Figures 6-2 and 6-3 are of the 2.5 V part.')),**(dict(theta_ja_K_W='The thermal table has no column for this package.') if pkg=='LP' else {}),
            'reference_vs_temperature':'Figure 6-1 draws the drift of three samples of the 2.5 V part in percent.'},
      notes=[f'The sheet prints a typical change of {odd} mV up to 1 mA, above its own limit of {low.split("/")[1]} mV; only the limit is recorded.'] if odd else [],
      figures=[fig(Z,24,3,1.33e5,31.2,'typical, 1 mA, no capacitor, 25 C','Figure 6-3',o(193,356)),
               fig(('impedance_vs_frequency_150uA',*Z[1:]),24,2,7.288e4,273.7,'typical, 150 uA, no capacitor, 25 C','Figure 6-2',o(443,169))] if f else [])


F['ti/lm4040'] = dict(maker=TI,family='Texas Instruments LM4040, precision shunt reference',summary='fixed shunt reference to 15 mA, {what}',
 rows="""cathode_max_mA|5|//15|1|recommended operating conditions
cathode_abs_max_mA|5|//25|1|absolute maximum, continuous
tj_max_C|5|//150|1|absolute maximum""",
 parts={m:p4040(m) for m in [f'LM4040{g}{v}IDBZR' for v in (20,25,30,41,50,82,10) for g in 'ABCD']+[f'LM4040{g}{v}IDCKR' for v in (25,30,41,50) for g in 'CD']
        +[f'LM4040{g}{v}QDBZR' for v in (20,25,30,50) for g in 'CD']+['LM4040C25ILPR','LM4040C50ILPR']})


# --- Texas Instruments LM385, LM336: fixed shunt references
P385 = {'D':'NC NC NC ANODE NC NC NC CATHODE','PW':'NC NC NC ANODE NC NC NC CATHODE','LP':'ANODE CATHODE NC'}
T385 = {'1-2':(5,'1.235',{'LM285':('1.223/1.235/1.247','/8/10','0.2/0.6','12'),'LM385':('1.21/1.235/1.26','/8/15','0.4/1','20'),'LM385B':('1.223/1.235/1.247','/8/15','0.4/1','20')},'60',{'D':('97',),'LP':('140',),'PW':('149',)}),
        '2-5':(5,'2.5',{'LM285':('2.462/2.5/2.538','/8/20','0.2/0.6','10'),'LM385':('2.425/2.5/2.575','/8/20','0.4/1','20'),'LM385B':('2.462/2.5/2.538','/8/20','0.4/1','20')},'120',{'D':('112','58.5','52.1'),'LP':('157','80.3'),'PW':('168.3','53.7','96.4')})}


def p385(mpn):
    base = next(b for b in ('LM385B','LM385','LM285') if mpn.startswith(b))
    code = mpn[-3:]
    pkg = mpn[len(base):-4].rstrip('R')
    page,v,grades,noise,th = T385[code]
    limits,imin,z,change = grades[base]
    lowest = {'1-2':10 if base=='LM285' else 15,'2-5':20}[code]
    span = '-40 to 85 C' if base=='LM285' else '0 to 70 C'
    low = '2' if code=='2-5' and base!='LM285' else '1'
    return dict(pkg={'D':'D8','PW':'PW8','LP':lp(20)}[pkg],pins=P385[pkg],what=f'{spread(limits)["max"]:.2g} %, {span}',
      rows=f"""reference_V|{page}|{limits}|1|{lowest} uA to 20 mA, 25 C
tempco_ppm_C|{page}|/20/|1|average, either sign, over {span}|~
cathode_min_mA|{page}|{imin}|0.001|over {span}|~
current_regulation_low_mV|{page}|//{low}|1|change from {lowest} uA to 1 mA, 25 C|~
current_regulation_low_hot_mV|{page}|//{'2' if low=='2' else '1.5'}|1|the same over {span}|~
current_regulation_high_mV|{page}|//{change}|1|change from {'1 mA' if code=='2-5' else f'{lowest} uA'} to 20 mA, 25 C|~
current_regulation_high_hot_mV|{page}|//30|1|the same over {span}|~
dynamic_impedance_ohm|{page}|/{z}|1|100 uA{', 25 Hz' if code=='1-2' else ''}, 25 C|~
dynamic_impedance_hot_ohm|{page}|//1.5|1|the same over {span}|~
noise_uV|{page}|/{noise}/|1|broadband, 10 Hz to 10 kHz, 100 uA, 25 C|~"""+theta(4,pkg,*th[pkg]),
      calc=dict(tolerance_pct=(spread(limits),'of the limits at 25 C',f'p. {page} electrical characteristics')))


for code,file,v in (('1-2','lm385-1.2','1.235'),('2-5','lm385-2.5','2.5')):
    F['ti/'+file] = dict(maker=TI,family='Texas Instruments LM385, micropower shunt reference',summary=v+' V fixed shunt reference to 20 mA, {what}',
     rows="""cathode_max_mA|4|//20|1|recommended operating conditions
cathode_abs_max_mA|4|//30|1|absolute maximum
tj_max_C|4|//150|1|absolute maximum""",
     calc=dict(load_capacitance_uF=(dict(min=0),'the loop is stable with all capacitive loads',f"p. {7 if code=='1-2' else 8} feature description")),
     gaps=dict(reference_vs_temperature='Figure 4 is a picture, not a vector drawing.',**({} if code=='2-5' else dict(impedance_vs_frequency='The sheet has no figure of the impedance against frequency.'))),
     figures=[] if code=='1-2' else [(6,4,[(.2289,6.086),(34.03,315.1)],*Z,1e3,1,'typical, 100 uA, 25 C','Figure 6',dict(tol=.02,ends={(6,440,590):(('log!',.01,1000),('log!',.1,1e4))}))],
     parts={m:p385(m) for m in [f'{b}{code}' for b in ('LM285DR-' if code=='1-2' else 'LM285D-','LM385DR-','LM385BDR-' if code=='1-2' else 'LM385BD-','LM385BLPR-','LM385LPR-','LM385BPWR-','LM385PWR-')]})


def p336(mpn):
    base = next(b for b in ('LM336B','LM336','LM236') if mpn.startswith(b))
    pkg = mpn[len(base):-5]
    v = {'LM236':'2.44/2.49/2.54','LM336':'2.39/2.49/2.59','LM336B':'2.44/2.49/2.54'}[base]
    span,dev,ch,chh,z,zh = ('-25 to 85 C','3.5/9','2.6/6','3/10','0.2/0.6','0.4/1') if base=='LM236' else ('0 to 70 C','1.8/6','2.6/10','3/12','0.2/1','0.4/1.4')
    return dict(pkg={'D':'D8','LP':lp(14)}[pkg],pins={'D':'NC NC NC ANODE ADJ NC NC CATHODE','LP':'ANODE CATHODE ADJ'}[pkg],what=f'{spread(v)["max"]:.2g} %, {span}',
      rows=f"""reference_V|3|{v}|1|1 mA, 25 C
reference_deviation_mV|3|/{dev}|1|change over {span}, 1 mA, adjusted to 2.490 V
current_regulation_high_mV|3|/{ch}|1|change from 0.4 to 10 mA, 25 C
current_regulation_high_hot_mV|3|/{chh}|1|the same over {span}
dynamic_impedance_ohm|3|/{z}|1|1 mA, 1 kHz, 25 C
dynamic_impedance_hot_ohm|3|/{zh}|1|the same over {span}
theta_ja_K_W|2|/{dict(D=97,LP=140)[pkg]}/|1|{pkg}, JESD 51-7|~""",
      calc=dict(tolerance_pct=(spread(v),'of the limits at 25 C','p. 3 electrical characteristics')))


F['ti/lm336-2.5'] = dict(maker=TI,family='Texas Instruments LM336, shunt reference with trim pin',summary='2.49 V shunt reference from 0.4 to 10 mA with a trim pin, {what}',
 rows="""cathode_min_mA|1|//400|0.001|lower end of the operating current, features|~
cathode_max_mA|1|//10|1|upper end of the operating current, features|~
cathode_abs_max_mA|2|//20|1|absolute maximum
tj_max_C|2|//150|1|absolute maximum|~""",
 gaps=dict(load_capacitance_uF='The sheet does not say with which capacitance the part is stable.',reference_vs_temperature='The sheet has no such figure.'),
 figures=[fig(Z,4,2,5.37,.688,'typical, 1 mA, -55 to 125 C','Figure 3',dict(tol=.02,crossing=True,ends={(4,297,528):(('log!',.01,100),('log!',.1,100))}),sx=1e3)],
 parts={m:p336(m) for m in 'LM236DR-2-5 LM336DR-2-5 LM336BDR-2-5 LM336LPR-2-5 LM336BLPR-2-5'.split()})


# --- Texas Instruments series references
VE = ('reference_error_vs_temperature','temperature_C','error_pct')
PSRR = ('psrr_vs_frequency','frequency_Hz','psrr_dB')
DROP = ('dropout_vs_current','current_mA','dropout_mV')
rowgen.PADS['DCK3'] = ('DCK0003A','SC70-3 (DCK0003A)',[2,1.25,1.1],[['1',-1.1,-.65,.95,.4],['2',-1.1,.65,.95,.4],['3',1.1,0,.95,.4]],'0.95 0.4 1.3 0.65 2.2')
rowgen.PADS['DDC5'] = ('DDC0005A','SOT-23-5 thin (DDC0005A)',[2.9,1.6,1.1],rowgen.dual(5,2.7,.95,1.1,.6,left=3),'1.1 0.6 2.7 0.95')
NOPP = 'The sheet gives the noise of 0.1 to 10 Hz only (noise_pp_uV).'


def series(v,page,pct,what,rows,head,top,where,at='no load',**extra):
    """head: headroom in V over the output without load; top: highest input, V."""
    low = max(round(float(v)+head[0],3),head[1])
    calc = dict(tolerance_pct=(dict(max=pct),'initial accuracy, 25 C',f'p. {page} electrical characteristics'),
                vin_V=(dict(min=low,max=top),f'{at}; the output voltage and {head[0]:g} V'+(f', at least {head[1]:g} V' if head[1] else ''),where))
    calc.update(extra.pop('calc',{}))
    return dict(what=f'{v} V, {what}',rows=rows,calc=calc,**extra)


V30 = {'12':('1.25','1.2475/1.25/1.2525','42','60/190'),'20':('2.048','2.044/2.048/2.052','65','110/290'),'25':('2.5','2.495/2.5/2.505','80','120/325'),'30':('3','2.994/3/','94','120/375'),
       '33':('3.3','3.294/3.3/3.306','105','130/400'),'40':('4.096','4.088/4.096/4.104','128','160/410')}
V30E = {'12':(5,'1.25','1.24875/1.25/1.25125','31','4/100','10'),'16':(5,'1.65','1.64835/1.65/1.65165','35','10/110','13'),'18':(5,'1.8','1.7982/1.8/1.8018','37','11/125','14'),
        '20':(5,'2.048','2.045952/2.048/2.050048','40','12/150','16'),'25':(5,'2.5','2.4975/2.5/2.5025','46','13/200','20'),'30':(6,'3.0','2.997/3/3.003','51','16/240','24'),
        '33':(6,'3.3','3.2967/3.3/3.3033','54','18/260','26'),'40':(6,'4.096','4.091904/4.096/4.100096','62','29/300','33'),'45':(6,'4.5','4.4955/4.5/4.5045','66','41/350','36'),'50':(6,'5','4.995/5/5.005','70','87/600','40')}


def p30(k):
    v,row,noise,line = V30[k]
    f = 1/float(v)
    return series(v,8,.2,'0.2 %, 75 ppm/C, 25 mA',f"""reference_V|8|{row}|1|VIN 5 V, no load, 25 C
noise_uV|8|/{noise}/|1|rms, 10 Hz to 10 kHz
line_regulation_ppm_V|8|/{line}|{f}|printed as {line.replace('/',' typical and ')} uV/V, input to 5.5 V, 25 C
tempco_ppm_C|9|/35/75|1|box method, -40 to 125 C; 20 and 50 from 0 to 70 C
dropout_mV|9|/1/50|1|no load
quiescent_uA|9|/42/50|1|25 C
quiescent_hot_uA|9|//59|1|-40 to 125 C
current_short_mA|9|/45/|1|25 C
iout_max_mA|4|//25|1|recommended operating conditions|~
vin_abs_max_V|4|//7|1|absolute maximum"""+theta(5,'DBZ','297.3','128.5','91.7'),(.05,1.8 if k=='12' else 0),5.5,'p. 4 recommended operating conditions',pkg='DBZ',pins='IN OUT GND',
      calc=dict(load_capacitance_uF=(dict(min=0,max=10),'no capacitor needed; care with little series resistance and much capacitance, 10 uF or less','p. 23 application information')),
      gaps={'load_regulation_ppm_mA':'Printed as 3 typical and 100 maximum "ppm" for 0 to 25 mA with an input of VREF + 500 mV; whether it is per mA is not said.','reference_vs_temperature':'Figure 6-32 (of the 2.5 V part) could not be read from the page.'},
      notes=['The table prints a largest output of 3.06 V; the initial accuracy of 0.2 % gives 3.006 V.'] if k=='30' else [],
      figures=[fig(PSRR,16,1,30.18,72.97,'typical, VIN 5 V, 25 C','Figure 6-38',dict(tol=.012,within=.01))] if k=='25' else [])


def p30e(k):
    page,v,row,noise,line,pp = V30E[k]
    f = 1/float(v)
    return series(v,page,.1,'0.1 %, 15 ppm/C, 10 mA',f"""reference_V|{page}|{row}|1|VIN = VOUT + 300 mV, no load, 25 C
noise_uV|{page}|/{noise}/|1|rms, 10 Hz to 10 kHz
noise_pp_uV|{page}|/{pp}/|1|peak to peak, 0.1 to 10 Hz
line_regulation_ppm_V|{page}|/{line}|{f}|printed as {line.replace('/',' typical and ')} uV/V, input to 5.75 V
tempco_ppm_C|7|/5/15|1|box method, -40 to 125 C; 20 maximum from -40 to 85 C
load_regulation_ppm_mA|7|/3/15|1|sourcing 0 to 10 mA, VIN = VOUT + 500 mV
load_regulation_sink_ppm_mA|7|/3/150|1|sinking 0 to 10 mA, VIN = VOUT + 500 mV
dropout_mV|7|/20/200|1|no load
quiescent_uA|7|/27/|1|25 C
quiescent_hot_uA|7|//37|1|-40 to 125 C
current_short_mA|7|/35/|1|25 C
load_capacitance_uF|7|0.1//22|1|-40 to 125 C, series resistance 10 to 500 mohm|~
iout_max_mA|4|-10//10|1|recommended operating conditions; negative: into the output
vin_abs_max_V|4|//6|1|absolute maximum"""+theta(5,'DBZ','218.5','120.6','48.7'),(.2,1.8 if k in ('12','16') else 0),5.75,'p. 4 recommended operating conditions',pkg='DBZ',pins='IN OUT GND',
      gaps={'reference_vs_temperature':'No figure of the output voltage against temperature for this version could be read from the sheet.'},
      notes=['The description says that the REF30 needs no load capacitor; the table of this version gives a stable range of 0.1 to 22 uF.'])


F['ti/ref30'] = dict(maker=TI,family='Texas Instruments REF30, series voltage reference',summary='series voltage reference, {what}',rows='tj_max_C|4|//150|1|absolute maximum',
 parts={**{f'REF30{k}AIDBZR':p30(k) for k in V30},**{f'REF30{k}EAIDBZR':p30e(k) for k in V30E}})

V31 = {'12':('1.25','1.2475/1.25/1.2525','24','17'),'20':('2.048','2.0439/2.048/2.0521','39','27'),'25':('2.5','2.495/2.5/2.505','48','33'),'30':('3','2.994/3/3.006','57','39'),
       '33':('3.3','3.2934/3.3/3.3066','63','43'),'40':('4.096','4.0878/4.096/4.1042','78','53')}


def p31(k):
    v,row,noise,pp = V31[k]
    f = 1/float(v)
    return series(v,6,.2,'0.2 %, 20 ppm/C, 10 mA',f"""reference_V|6|{row}|1|VIN 5 V, no load, 25 C
noise_uV|6|/{noise}/|1|rms, 10 Hz to 10 kHz
noise_pp_uV|6|/{pp}/|1|peak to peak, 0.1 to 10 Hz
load_regulation_ppm_mA|6|/10/30|{f}|sourcing 0 to 10 mA, VIN = VREF + 250 mV; printed as 10 typical and 30 maximum uV/mA
load_regulation_sink_ppm_mA|6|/20/50|{f}|sinking 0 to 10 mA, VIN = VREF + 100 mV; printed as 20 typical and 50 maximum uV/mA""",(.05,1.8 if k=='12' else 0),5.5,'p. 7 power supply',
      pkg='DBZ',pins='IN OUT GND',gaps={'reference_vs_temperature':'Figure 6-3 (of the 2.5 V part) could not be read from the page.'},
      figures=[fig(PSRR,9,1,44.89,82.6,'typical, VIN 5 V, 25 C','Figure 6-7',dict(tol=.012,within=.01)),fig(DROP,8,1,9.976,100.1,'typical, 25 C; a negative current flows into the output','Figure 6-4',dict(tol=.012))] if k=='25' else [])


F['ti/ref31'] = dict(maker=TI,family='Texas Instruments REF31, series voltage reference',summary='series voltage reference, {what}',
 rows="""tempco_ppm_C|6|/10/20|1|box method, -40 to 125 C; 15 maximum from 0 to 70 C
line_regulation_ppm_V|6|/20/65|1|input VREF + 0.05 V to 5.5 V
dropout_mV|6|/5/50|1|no load, -40 to 125 C
iout_max_mA|6|-10//10|1|negative: into the output
current_short_mA|6|/50/|1|sourcing; 40 sinking
quiescent_uA|7|/100/115|1|25 C
quiescent_hot_uA|7|/115/135|1|-40 to 125 C
vin_abs_max_V|5|//7|1|absolute maximum
tj_max_C|5|//150|1|absolute maximum"""+theta(5,'DBZ','292.9','124.4','89'),
 calc=dict(load_capacitance_uF=(dict(min=0),'no load capacitor needed, stable with any','p. 18 application information')),
 parts={f'REF31{k}AIDBZR':p31(k) for k in V31})

V33 = {'12':('1.25','35'),'18':('1.8','50'),'20':('2.048','55'),'25':('2.5','70'),'30':('3.0','84'),'33':('3.3','92')}


def p33(k,pkg):
    v,pp = V33[k]
    return series(v,6,.15,'0.15 %, 30 ppm/C, 5 mA, 5 uA supply',f"""reference_V|6|/{v}/|1|VIN 5 V, no load, 25 C
noise_pp_uV|6|/{pp}/|1|peak to peak, 0.1 to 10 Hz"""+theta(5,pkg,*{'DBZ':('313.1','144.0','109.3'),'DCK':('279.7','136.3','56.9')}[pkg]),(.2,1.7 if k=='12' else 0),5.5,'p. 5 recommended operating conditions',
      pkg={'DCK':'DCK3'}.get(pkg,pkg),pins='IN OUT GND',gaps={'noise_uV':NOPP,'reference_vs_temperature':'Figure 6-3 (of the 2.5 V part) gives the change in percent'+(': reference_error_vs_temperature.' if k=='25' else '.')},
      figures=[fig(VE,8,1,78.79,.02245,'typical, VIN 5 V, no load','Figure 6-3',dict(tol=.012))] if k=='25' else [])


F['ti/ref33'] = dict(maker=TI,family='Texas Instruments REF33, micropower series voltage reference',summary='series voltage reference, {what}',
 rows="""tempco_ppm_C|6|/8/30|1|-40 to 125 C
line_regulation_ppm_V|6|-50/6/50|1|input VOUT + 200 mV to 5.5 V, 25 C
load_regulation_ppm_mA|6|-50/6/50|1|5 mA either way, VIN = VOUT + 200 mV, 25 C
dropout_mV|6|/110/160|1|5 mA either way, 25 C
iout_max_mA|5|-5//5|1|recommended operating conditions; negative: into the output
current_short_mA|6|/35/|1|either way
load_capacitance_uF|7|0.1//10|1|
quiescent_uA|7|/3.9/5|1|25 C
quiescent_hot_uA|7|/4.8/8.5|1|-40 to 125 C
vin_abs_max_V|5|//7.5|1|absolute maximum
tj_max_C|5|//150|1|absolute maximum|~""",
 parts={**{f'REF33{k}AIDBZR':p33(k,'DBZ') for k in V33},**{f'REF33{k}AIDCKR':p33(k,'DCK') for k in V33}})

V34 = {'25':('2.5','40/70'),'30':('3.0','43/75'),'33':('3.3','48/84'),'40':('4.096','60/98'),'50':('5.0','70/140')}


def p34(k,t):
    v,sink = V34[k]
    return series(v,6,.05,'0.05 %, 6 ppm/C, 10 mA'+(', pin-out without enable' if t else ''),f"""reference_V|6|/{v}/|1|no load, 25 C
load_regulation_sink_ppm_mA|6|/{sink}|1|sinking 0 to 10 mA, VIN = VOUT + dropout, 25 C""",(.1,0),12,'p. 5 recommended operating conditions; the dropout is on p. 7',
      pkg='DBV6',pins='NC GND NC IN NC VOUT' if t else 'GND_F GND_S EN IN OUT_S OUT_F')


F['ti/ref34'] = dict(maker=TI,family='Texas Instruments REF34, low-drift series voltage reference',summary='series voltage reference, {what}',
 rows="""tempco_ppm_C|6|/2.5/6|1|-40 to 125 C
line_regulation_ppm_V|6|/2/15|1|input VOUT + dropout to 12 V
load_regulation_ppm_mA|6|/20/30|1|sourcing 0 to 10 mA, VIN = VOUT + dropout, 25 C
noise_uV|6|/24/|1|rms, 10 Hz to 10 kHz
load_capacitance_uF|6|0.1//10|1|-40 to 125 C
iout_max_mA|6|-10//10|1|negative: into the output
current_short_mA|6|/18/22|1|output at ground, 25 C
quiescent_uA|7|/72/95|1|enabled, maximum over -40 to 125 C
shutdown_uA|7|/2.5/3|1|maximum over -40 to 125 C
en_high_V|7|1.6//|1|
en_low_V|7|//0.5|1|
dropout_mV|7|/50/100|1|no load
dropout_full_mV|7|//500|1|10 mA
vin_abs_max_V|5|-0.3//13|1|absolute maximum"""+theta(5,'DBV','122.6','80.2','42'),
 gaps=dict(tj_max_C='The ratings name an ambient range of -55 to 150 C and no junction temperature.',reference_vs_temperature='The sheet gives the change in percent: reference_error_vs_temperature.'),
 figures=[fig(VE,8,3,45.01,-.00058,'typical, VIN 12 V, no load, 10 uF; the output voltage is not named','Figure 6-3',dict(tol=.012))],
 parts={**{f'REF34{k}IDBVR':p34(k,0) for k in V34},**{f'REF34{k}TIDBVR':dict(p34(k,1)) for k in V34}})
for m,q in F['ti/ref34']['parts'].items():
    if 'TI' in m:                                                                              # no enable pin
        q['rows'] += '\nen_high_V|7||1|\nen_low_V|7||1|\nshutdown_uA|7||1|'

V35 = {'102':'1.024','120':'1.2','125':'1.25','160':'1.6','170':'1.7','180':'1.8','205':'2.048','250':'2.5','300':'3.0','330':'3.3','360':'3.6','409':'4.096','500':'5.0'}


def p35(k):
    v = V35[k]
    hi = float(v)>=2.5
    f = float(v)
    return series(v,5,.05,'0.05 %, 12 ppm/C, 10 mA, 0.65 uA supply',f"""line_regulation_ppm_V|5|/40/{120 if hi else 160}|1|input VREF + dropout to 6 V, -40 to 105 C
noise_uV|5|/0.7/|{f}|rms, 10 Hz to 1 kHz, 1 uF; printed as 0.7 ppm
noise_pp_uV|5|/{'3.8' if hi else '3.3'}/|{f}|peak to peak, 0.1 to 10 Hz; printed as {'3.8' if hi else '3.3'} ppm""",(.25,0),6,'p. 5 power supply and dropout',at='10 mA',calc=dict(reference_V=(dict(typ=f),'25 C','p. 3 device comparison')),pkg='DBV6',pins='GND GND EN VIN NR VREF')


F['ti/ref35'] = dict(maker=TI,family='Texas Instruments REF35, nanopower series voltage reference',summary='series voltage reference, {what}',
 rows="""tempco_ppm_C|5|//12|1|-40 to 105 C
load_regulation_ppm_mA|5|/20/60|1|sourcing 0 to 10 mA, VIN = VREF + dropout
load_regulation_sink_ppm_mA|5|/40/350|1|sinking 0 to 5 mA, VIN = VREF + dropout
quiescent_uA|5|/0.65/0.9|1|enabled, 25 C
quiescent_hot_uA|5|//2.6|1|enabled, -40 to 125 C
shutdown_uA|5|//0.1|1|25 C; 0.5 to 125 C
dropout_mV|5|//250|1|10 mA; 120 at 5 mA
current_short_mA|5|/33/|1|sourcing, 25 C; 21 sinking
load_capacitance_uF|6|0.1//10|1|
iout_max_mA|4|-5//10|1|recommended operating conditions; negative: into the output
vin_abs_max_V|4|-0.3//6.5|1|absolute maximum"""+theta(4,'DBV','164.4','102.5','59.6'),
 gaps=dict(tj_max_C='The ratings name an ambient range of -55 to 125 C and no junction temperature.',reference_vs_temperature='Figure 6-1 draws the change in ppm of the 1.25, 2.5 and 5 V parts and could not be read from the page.'),
 parts={f'REF35{k}QDBVR':p35(k) for k in V35})

V50 = {'20':'2.048','25':'2.5','30':'3.0','40':'4.096','45':'4.5','50':'5','10':'10'}


def p50(m):
    k = m[5:7]
    v = V50[k]
    f = float(v)
    low = (.2,2.7 if k=='20' else 0)
    if 'E' in m[7:]:
        return series(v,9,.025,'0.025 %, 2.5 ppm/C, 10 mA, input to 42 V',f"""reference_V|9|/{v}/|1|no load, 25 C
tempco_ppm_C|9|//2.5|1|-40 to 125 C
noise_uV|9|/0.8/|{f}|rms, 10 Hz to 1 kHz; printed as 0.8 uV/V
line_regulation_ppm_V|9|/1/3|1|input VOUT + 0.2 V to 42 V, 25 C
load_regulation_ppm_mA|9|/5/25|1|10 mA either way, VIN = VOUT + 0.75 V, 25 C
load_regulation_hot_ppm_mA|9|//35|1|10 mA, VIN = VOUT + 0.75 V, -40 to 125 C
current_short_mA|9|/21/|1|output at ground
load_capacitance_uF|9|1//100|1|-40 to 125 C
quiescent_uA|9|/340/|1|25 C
quiescent_hot_uA|9|//480|1|-40 to 125 C
shutdown_uA|9|/10/|1|enable pin at 0 V
vin_abs_max_V|5|-0.3//48|1|absolute maximum"""+theta(6,'D','120','52','66'),low,42,'p. 5 recommended operating conditions',pkg='D8',pins='EN VIN TEMP GND NR VOUT NC DNC')
    grade = 'A' if m[7]=='A' else 'I'
    pkg = 'DGK' if 'DGK' in m else 'D'
    return series(v,7,.1 if grade=='A' else .05,('0.1 %, 8' if grade=='A' else '0.05 %, 3')+' ppm/C, 10 mA',f"""reference_V|7|/{v}/|1|no load, 25 C
tempco_ppm_C|7|/{'3/8' if grade=='A' else '2.5/3'}|1|-40 to 125 C
noise_uV|7|/0.9/|{f}|rms, 10 Hz to 1 kHz; printed as 0.9 uV/V
line_regulation_ppm_V|7|/1/3|1|input VOUT + 0.2 V to 18 V, 25 C
load_regulation_ppm_mA|7|/20/30|1|10 mA either way, VIN = VOUT + 0.75 V, 25 C
load_regulation_hot_ppm_mA|7|//50|1|10 mA, VIN = VOUT + 0.75 V, -40 to 125 C
current_short_mA|7|/25/|1|output at ground
quiescent_uA|8|/0.8/1|1000|25 C
quiescent_hot_uA|8|//1.2|1000|-40 to 125 C
load_capacitance_uF|26|1//50|1|REF50xxI and REF50xxAI, series resistance at most 1.5 ohm
vin_abs_max_V|5|-0.3//18|1|absolute maximum"""+theta(6,pkg,*{'D':('115','63.4','57.1'),'DGK':('160.9','53.9','82.9')}[pkg]),low,18,'p. 5 recommended operating conditions',pkg={'D':'D8','DGK':'DGK'}[pkg],pins='DNC VIN TEMP GND TRIM/NR VOUT NC DNC')


rowgen.PADS['DGK'] = ('DGK0008A','VSSOP-8 (DGK0008A)',[3,3,1.1],rowgen.dual(8,4.4,.65,1.4,.45),'1.4 0.45 0.65 4.4')
F['ti/ref50'] = dict(maker=TI,family='Texas Instruments REF50, low-noise series voltage reference',summary='series voltage reference, {what}',
 rows="""iout_max_mA|5|-10//10|1|recommended operating conditions; negative: into the output
tj_max_C|5|//150|1|absolute maximum""",
 calc=dict(dropout_mV=(dict(max=200),'headroom named for operation without load; Figure 6-6 shows more with load','p. 26 low dropout voltage')),
 gaps=dict(reference_vs_temperature='Figure 6-4 gives the change in percent and could not be read from the page.'),
 parts={m:p50(m) for m in [f'REF50{k}{g}DR' for k in ('25','30','40','45','50','20','10') for g in ('AI','I') if (k,g)!=('10','I')]+[f'REF50{k}AIDGKR' for k in V50]+[f'REF50{k}EIDR' for k in ('25','30','40','45','50')]})

F['ti/ref20'] = dict(maker=TI,family='Texas Instruments REF20, dual-output series voltage reference',summary='series voltage reference with a second output of half the voltage, {what}',
 rows="""tempco_ppm_C|6|/3/8|1|either sign, -40 to 125 C
line_regulation_ppm_V|6|/3/35|1|input VREF + 0.02 V to 5.5 V
load_regulation_ppm_mA|6|/8/20|1|sourcing 0 to 20 mA, input VREF + 0.6 V to 5.5 V|~
quiescent_uA|6|/360/430|1|enabled, 25 C
quiescent_hot_uA|6|//460|1|enabled, -40 to 125 C
shutdown_uA|6|/3.3/5|1|25 C; 9 to 125 C
dropout_mV|6|/10/20|1|no load
dropout_full_mV|6|//600|1|20 mA
iout_max_mA|6|//20|1|current of the load regulation test, either way
current_short_mA|6|/50/|1|
load_capacitance_uF|6|0//10|1|
en_low_V|6|0//0.7|1|
vin_abs_max_V|5|-0.3//6|1|absolute maximum
tj_max_C|5|//150|1|absolute maximum"""+theta(5,'DDC','193.6','40.2','34.5'),
 gaps=dict(reference_vs_temperature='Figure 6-10 (of the 2.5 V part) gives the change in percent and could not be read from the page.',noise_uV='The sheet gives 12 ppm peak to peak from 0.1 to 10 Hz and 0.25 ppm/sqrt(Hz) at 100 Hz, no rms value.'),
 notes=['VBIAS gives half the voltage of VREF with the same specifications. The enable pin turns the part on from VIN - 0.7 V.'],
 parts={f'REF20{k}AIDDCR':series(v,6,.05,'0.05 %, 8 ppm/C, 20 mA','',(.02,0),5.5,'p. 5 recommended operating conditions',calc=dict(reference_V=(dict(typ=float(v)),'25 C','p. 3 device comparison')),pkg='DDC5',pins='VBIAS GND EN VIN VREF')
        for k,v in {'25':'2.5','30':'3.0','33':'3.3','41':'4.096'}.items()})


# --- Diodes Incorporated
DIO = 'Diodes Incorporated'


def dsot23(page):
    """X1 = 1.35 of the drawing runs from the centre line to the outer edge of a lead's land 0.8 wide: centres at 0.95."""
    return dict(name='SOT-23-3 (SOT23)',body_mm=[2.9,1.3,1.1],lands_mm=[['1',-1,-.95,.9,.8],['2',-1,.95,.9,.8],['3',1,0,.9,.8]],numbers='2.0 0.8 1.35 0.9 2.9',loc=f'p. {page} suggested pad layout')


# page, voltage | error at 25 C of B C D, mV | -40 to 125 C | smallest current 25 C typ, B C D | -40 to 125 C | drift 1 mA | change to 1 mA typ, B C D | 1 to 15 mA typ, B C D | impedance typ, B C D | noise
D40 = {'25':(2,'2.5','5 12 25','30 38 63','45 60 60 65','68 68 73','15 100 100 150','0.3 0.8 0.8 1.0','2.5 6.0 6.0 8.0','0.3 0.8 0.9 1.1','35'),
       '30':(3,'3.0','6 15 30','37 45 75','47 62 62 67','70 70 75','15 100 100 150','0.4 0.8 0.8 1.0','2.7 6.0 6.0 8.0','0.4 0.9 0.9 1.2','35'),
       '33':(3,'3.3','6.6 16.5 33','40 50 83','47 62 62 67','70 70 75','15 100 100 150','0.4 0.8 0.8 1','2.7 6 6 8','0.4 0.9 0.9 1.2','35'),
       '41':(4,'4.096','8.2 20 41','49 60 102','50 83 83 83','88 88 88','20 100 100 150','0.5 0.9 0.9 1.2','3 7 7 9','0.5 1 1 1.3','64'),
       '50':(4,'5.0','10 25 50','60 75 125','54 74 74 79','83 83 88','20 100 100 150','0.5 1.0 1.0 1.3','3.5 8.0 8.0 10.0','0.5 1.1 1.1 1.5','80')}


def d40(code,g):
    p,v,err,hot,imin,iminh,tc,low,high,z,noise = D40[code]
    one = lambda x:x.split()['BCD'.index(g)]
    two = lambda x:x.split()[0]+'/'+x.split()[1+'BCD'.index(g)]
    e = float(one(err))
    return dict(pkg=dsot23(15),pins='CATHODE;ANODE;open or to ANODE',what=f'{v} V, { {"B":0.2,"C":0.5,"D":1}[g]:g} %',
      rows=f"""reference_V|{p}|/{v}/|1|100 uA, 25 C
reference_error_mV|{p}|//{one(err)}|1|largest deviation either way, 100 uA, 25 C|~
reference_error_hot_mV|{p}|//{one(hot)}|1|largest deviation either way, 100 uA, over -40 to 125 C|~
cathode_min_mA|{p}|/{two(imin)}|0.001|25 C
cathode_min_hot_mA|{p}|//{one(iminh)}|0.001|over -40 to 125 C|~
tempco_ppm_C|{p}|/{two(tc)}|1|either sign, 1 mA; typical at 25 C, limit of the average over -40 to 125 C|~
current_regulation_low_mV|{p}|/{two(low)}|1|change from the smallest current to 1 mA, 25 C|~
current_regulation_high_mV|{p}|/{two(high)}|1|change from 1 to 15 mA, 25 C|~
dynamic_impedance_ohm|{p}|/{two(z)}|1|1 mA, 120 Hz
noise_uV|{p}|/{noise}/|1|rms, 10 Hz to 10 kHz, 100 uA""",
      calc=dict(tolerance_pct=(dict(max=round(e/float(v)/10,3)),'largest deviation at 25 C over the nominal value',f'p. {p} electrical characteristics')))


F['diodes/LM4040'] = dict(maker=DIO,family='Diodes LM4040, precision shunt reference',revision='DS33195 Rev. 9 - 2',summary='fixed shunt reference to 15 mA, {what}, -40 to 125 C',
 rows="""cathode_max_mA|2|//15|1|recommended operating conditions
cathode_abs_max_mA|2|//20|1|absolute maximum, continuous
tj_max_C|2|-40//150|1|absolute maximum
theta_ja_K_W|2|/380/|1|SOT23""",
 calc=dict(load_capacitance_uF=(dict(min=0),'no output capacitor required, tolerant of capacitive loads','p. 1 description and features')),
 gaps=dict(reference_vs_temperature='The figures of the change in percent (p. 5 and 6) are pictures.',impedance_vs_frequency='The figures of the impedance (p. 8) are pictures.'),
 parts={f'LM4040{g}{c}FTA':d40(c,g) for c in D40 for g in 'BCD'})

DV = {'A':('1.228/1.24/1.252','1.209//1.271',1),'B':('1.234/1.24/1.246','1.221//1.265',.5),'T':('1.2375/1.24/1.2425','1.224//1.255',.2)}
DVPKG = {'FTA':(dsot23(15),'REF CATHODE ANODE','380'),
         'E5TA':(dict(name='SOT-23-5 (SOT25)',body_mm=[3,1.6,1.15],lands_mm=rowgen.dual(5,2.4,.95,.8,.55,left=3),numbers='0.55 0.80 2.40 0.95 3.20 1.60',loc='p. 15 suggested pad layout'),'NC;open or to ANODE;CATHODE;REF;ANODE','250'),
         'H6TA':(dict(name='SOT-363 (SOT363)',body_mm=[2.15,1.3,1],lands_mm=rowgen.dual(6,1.9,.65,.6,.42),numbers='0.650 1.300 0.420 0.600 2.500',loc='p. 15 suggested pad layout'),'CATHODE;open or to ANODE;REF;NC;open or to ANODE;ANODE','380')}
F['diodes/TLV431'] = dict(maker=DIO,family='Diodes TLV431, low-voltage adjustable shunt reference',revision='DS32088 Rev. 9 - 2',summary='1.24 V adjustable shunt reference to 18 V and 15 mA, {what} %, -40 to 125 C',
 rows="""reference_deviation_mV|3|/11/31|1|largest less smallest value over -40 to 125 C, 10 mA|~
reference_input_uA|3|/0.15/0.5|1|10 mA, R1 10 kohm
reference_input_deviation_uA|3|/0.15/0.5|1|over -40 to 125 C, 10 mA|~
cathode_min_mA|3|/55/80|0.001|VKA = Vref, to 85 C; 100 uA to 125 C|~
reference_vs_cathode_mV_V|3|-2.7/-1.5/|1|cathode from Vref to 6 or 18 V, 10 mA; min is the largest magnitude|~
off_current_uA|3|/0.001/0.1|1|VKA 18 V, Vref 0
dynamic_impedance_ohm|3|/0.25/0.4|1|0.1 to 15 mA, below 1 kHz|~
cathode_max_V|2|//18|1|recommended operating conditions
cathode_abs_max_V|2|//20|1|absolute maximum
cathode_max_mA|2|//15|1|recommended operating conditions
cathode_abs_max_mA|2|//20|1|absolute maximum, continuous
tj_max_C|2|-40//150|1|absolute maximum""",
 gaps=dict(load_capacitance_uF='The stability boundary on p. 7 is a picture: it shows an unstable region at small cathode currents for some load capacitors.',reference_vs_temperature='The figure on p. 4 is a picture.',
          **{k:'The figure on p. 6 is a picture.' for k in ('impedance_vs_frequency','gain_vs_frequency','phase_vs_frequency')}),
 equations={'output_setting':('VKA = Vref*(1 + R1/R2), R1 from the cathode to REF, R2 from REF to the anode','p. 8 application notes','R1 = R2: 2*1.24 = 2.48 V, without the reference input current')},
 parts={f'TLV431{g}{k}':dict(pkg=DVPKG[k][0],pins=DVPKG[k][1],what=f'{DV[g][2]:g}',rows=f'reference_V|3|{DV[g][0]}|1|VKA = Vref, 10 mA, 25 C\nreference_full_V|3|{DV[g][1]}|1|VKA = Vref, 10 mA, over -40 to 125 C\ntheta_ja_K_W|2|/{DVPKG[k][2]}/|1|{k[:-2]}',
          calc=dict(tolerance_pct=(spread(DV[g][0]),'of the limits at 25 C','p. 3 electrical characteristics')))
        for g in DV for k in DVPKG if g!='T' or k=='FTA'})

# --- onsemi
ONLP = dict(name='TO-92 (CASE 29-10)',body_mm=[4.9,3.9,8],loc='p. 16 CASE 29-10',nolands='Through hole: the sheet gives no hole pattern.')
ONSO = dict(name='SOIC-8 (CASE 751-07)',body_mm=[4.9,3.9,1.75],lands_mm=rowgen.dual(8,5.5,1.27,1.52,.6),numbers='1.52 7.0 4.0 0.6 1.270',loc='p. 20 CASE 751-07 soldering footprint')
# grade: page, voltage, over temperature, deviation, reference input current, its deviation, off current, impedance, temperature range
ON431 = {'AI':(4,'2.47/2.495/2.52','2.44//2.55','7.0/30','1.8/4.0','0.8/2.5','20/1000','0.22/0.5','I'),'AC':(4,'2.47/2.495/2.52','2.453//2.537','3.0/17','1.8/4.0','0.4/1.2','20/1000','0.22/0.5','C'),
         'BI':(4,'2.485/2.495/2.505','2.475//2.515','3.0/17','1.1/2.0','0.8/2.5','0.23/500','0.14/0.3','I'),'I':(3,'2.44/2.495/2.55','2.41//2.58','7.0/30','1.8/4.0','0.8/2.5','20/1000','0.22/0.5','I')}
ON431['BC'] = ON431['BI'][:-1]+('C',)
ON431['BV'] = ON431['BI'][:-1]+('Q',)


def on431(mpn):
    g = next(g for g in ('AI','AC','BI','BC','BV','I') if mpn[5:].startswith(g))
    p,v,full,dev,i,di,off,z,t = ON431[g]
    lp = 'LP' in mpn
    return dict(pkg=ONLP if lp else ONSO,pins='REF ANODE CATHODE' if lp else 'CATHODE ANODE ANODE NC NC ANODE ANODE REF',what=f'{ {"A":1.0,"B":0.4,"I":2.2}[g[0]]:g} %, {RANGE[t]}',
      rows=f"""reference_V|{p}|{v}|1|VKA = Vref, 10 mA, 25 C
reference_full_V|{p}|{full}|1|VKA = Vref, 10 mA, over {RANGE[t]}|~
reference_deviation_mV|{p}|/{dev}|1|largest less smallest value over {RANGE[t]}, 10 mA|~
reference_vs_cathode_mV_V|{p}|-2.7/-1.4/|1|cathode from Vref to 10 V, 10 mA; min is the largest magnitude|~
reference_vs_cathode_high_mV_V|{p}|-2.0/-1.0/|1|cathode from 10 to 36 V, 10 mA; min is the largest magnitude|~
reference_input_uA|{p}|/{i}|1|10 mA, R1 10 kohm|~
reference_input_deviation_uA|{p}|/{di}|1|over {RANGE[t]}, 10 mA|~
cathode_min_mA|{p}|/0.5/1.0|1|VKA = Vref|~
off_current_uA|{p}|/{off}|0.001|VKA 36 V, Vref 0|~
dynamic_impedance_ohm|{p}|/{z}|1|1 to 100 mA, up to 1 kHz|~""",
      calc=dict(tolerance_pct=(spread(v),'of the limits at 25 C',f'p. {p} electrical characteristics')))


O15 = dict(ends={(7,400,130):(('log!',.001,100),('linear!',0,140))})
F['onsemi/tl431-d'] = dict(maker='onsemi',family='onsemi TL431, adjustable shunt reference',revision='November, 2025 - Rev. 45',summary='2.495 V adjustable shunt reference to 36 V and 100 mA, {what}',
 rows="""cathode_max_V|2|//36|1|recommended operating conditions
cathode_max_mA|2|//100|1|recommended operating conditions
cathode_abs_max_V|2|//37|1|absolute maximum
cathode_abs_max_mA|2|//150|1|absolute maximum, continuous|~
tj_max_C|2|//150|1|absolute maximum
theta_ja_K_W|3|/178/|1|D and LP packages
theta_jc_K_W|3|/83/|1|D and LP packages""",
 gaps=dict(load_capacitance_uF='The sheet gives curves, not one range: stable_current_vs_load_* (Figure 15).',phase_vs_frequency='Figure 12 gives the gain only.'),
 equations={'output_setting':('VKA = Vref*(1 + R1/R2) + Iref*R1, R1 from the cathode to REF, R2 from REF to the anode','p. 5 Figure 2','R1 = R2 = 10 kohm: 2*2.495 + 1.8 uA * 10 kohm = 5.008 V')},
 notes=['Figure 15 also draws the limits for a cathode at 5 and 10 V; their right-hand sides could not be read from the page. Both lie inside the region of the cathode at Vref.'],
 figures=[(5,2,[(-30,2490),(60,2496)],'reference_vs_temperature','temperature_C','reference_V',1,.001,'typical, 10 mA, cathode at Vref','Figure 6',dict(tol=.012)),
          (6,4,[(1.54,54.09),(5.4,53),(10.8,52),(33.4,41),(94.1,26.52),(330,9.05),(1304,-4.99)],'gain_vs_frequency','frequency_Hz','gain_dB',1000,1,'typical, 10 mA, 25 C, 15 kohm and 9 uF at the input, 230 ohm load','Figure 12',dict(tol=.012,strokes=1.,within=.01)),
          (6,2,[(4e3,.2306),(2.311e4,.2347),(4.6e4,.2773),(7.2e4,.4396),(1.3e5,.995),(3e5,3.41),(7.6e5,9.35),(1.3e6,9.41),(2.3e6,9.504),(2.72e6,10.256),(2.86e6,13.08)],'impedance_vs_frequency','frequency_Hz','impedance_ohm',1,1,'typical, 1 to 100 mA, 25 C','Figure 10',dict(strokes=1.,within=.01,ends={(6,150,380):(('log!',1e3,1e7),('log!',.1,100))})),
          stable('vka_vref',7,1,[(.0318,17.03),(6.131,36.91)],'typical limit, 25 C, 150 ohm to the supply, cathode at Vref','Figure 15, curve A',O15),
          stable('vka15V',7,1,(.6474,82.61),'typical limit, 25 C, 150 ohm to the supply, cathode at 15 V','Figure 15, curve D',O15)],
 parts={m:on431(m) for m in ('TL431ACDR2G','TL431BCDR2G','TL431AIDR2G','TL431BIDR2G','TL431IDR2G','TL431BVDR2G','TL431BCLPRAG','TL431AILPRAG','TL431BILPRAG','TL431ILPRAG','TL431BVLPRAG')})
rowgen.share(F['onsemi/tl431-d'])


if __name__=='__main__':
    sys.exit(rowgen.main('reference',F,__doc__))
