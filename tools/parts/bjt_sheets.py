# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The data sheets of partgen_bjt_makers.py: what each prints, page by page, in the notation described there."""
from partgen_bjt import lin,log,loose
from partgen_bjt_makers import G

flat = lambda a,b:('linear!',a,b)          # a linear axis whose numbers are drawn as outlines: read from the rendered page
TOP = 'Top view, y down, origin at the pattern centre.'
SHEETS = []
FILLED = dict(rules=True,ribbons=True)       # grid of thin rectangles, curves drawn as outlines
ON3 = 'vbe_sat_vs_ic vbe_on_vs_ic vce_sat_vs_ic'


MAXIMUM,TOLERANCE,NOMAX = 'the height is the largest value of the outline','the height is the nominal value plus its tolerance','the outline prints no largest height'
HEIGHT = {'SOT-223 (Central)':1.8,'SOT-23 (Central)':{**dict.fromkeys(('central/CMPT2222A','central/CMPT491E','central/CMPT6427','central/CMPT918'),1.09),None:1.12},'SOT-363 (Central)':1.1,'SOT-523 (Central)':.78,'SOT-89 (Central)':1.7,        # by case, or by sheet and case where a maker's sheets differ
    'SOT-223 (Diodes SOT223)':{'lcsc/C155501':1.65},'SOT-89 (Diodes SOT89)':1.6,'TO-252 (Diodes DPAK)':2.39,'SOT-23 (Diodes SOT23)':1.1,'SOT-363 (Diodes SOT363)':1.0,'SOT-563 (Diodes SOT563)':.6,
    'SOT-223 (LRC)':1.7,'SOT-23 (LRC, TO-236)':1.11,'SOT-223 (Nexperia SOT223, SC-73)':1.8,'SOT-89 (Nexperia SOT89, SC-62)':1.6,'TO-252 (Nexperia SOT428C, DPAK)':2.38,'SOT-23 (NXP SOT23)':1.1,'SOT-23 (Nexperia SOT23, TO-236AB)':{'lcsc/C133632':1.1},
    'SOT-23 (BORN)':{'lcsc/C266595':1.1,'lcsc/C5439973':None,'lcsc/C20416646':None},'SOT-23 (LGE)':{'lcsc/C402273':None},'SOT-363 (LGE)':{'lcsc/C7544877':None},
    'SOT-23 (Infineon SOT23)':(1.1,TOLERANCE),'SOT-323 (Infineon SOT323)':(1.0,TOLERANCE),'SOT-343 (Infineon SOT343)':(1.0,TOLERANCE),'SOT-363 (Infineon SOT363)':(1.0,TOLERANCE),'SOT-89 (Infineon SOT89)':(1.6,TOLERANCE),
    'SOT-23 (MCC)':{'lcsc/C194252':1.1,'lcsc/C77991':1.1,**dict.fromkeys(('lcsc/C78715','lcsc/C194857','lcsc/C381571','lcsc/C78721','lcsc/C78718'),1.12)},'SOT-363 (MCC)':1.1,'SOT-23 (Taiwan Semiconductor)':{'lcsc/C483928':1.3,'lcsc/C19852805':1.3},
    'SOT-323 (ROHM UMT3, SC-70)':{'lcsc/C703596':None},'SOT-346 (ROHM SMT3, SC-59)':{'lcsc/C703596':None},'SOT-416 (ROHM EMT3, SC-75A)':{'lcsc/C703596':None},'SOT-723 (ROHM VMT3)':{'lcsc/C703596':None},
    'SOT-323FL (ROHM UMT3F, SC-85)':1.05,'SOT-416FL (ROHM EMT3F, SC-89)':.85,'SOT-723 (ROHM VMT3, SC-105AA)':.55,'SOT-89 (ROHM MPT3, SC-62)':{'rohm/2sb1132':(1.7,TOLERANCE),None:1.5},
    'TO-252 (ROHM CPT3, SC-63)':2.5,'TO-252 (ROHM DPAK)':2.3,'TO-263 (ROHM LPTS, SC-83)':4.7,'SOT-363 (Toshiba US6, 1-2T1S)':(1.0,TOLERANCE),'SOT-346 (Toshiba S-MINI, SC-59)':(1.3,TOLERANCE),'SOT-346 (Toshiba S-Mini, 2-3F1S)':(1.3,TOLERANCE),
    'SOT-89 (Kexin)':(1.6,TOLERANCE),'SOT-89 (TWGMC)':(1.6,TOLERANCE),'SOT-89 (Hottech)':1.6,'SOT-89 (JSCJ SOT-89-3L)':1.6,'SOT-89 (LGE SOT-89-3L)':1.6,
    'TO-252 (Blue Rocket)':2.4,'TO-252 (HXY TO-252-2L)':2.4,'TO-252 (JSCJ TO-252-2L)':{'lcsc/C27596':2.38,None:2.4},'TO-252 (MSKSEMI TO-252-2L)':2.4,'TO-252 (SPTECH)':2.4,'TO-252 (ST DPAK)':2.4,
    # through-hole cases, on the side the body lies on or, where it stands, its length
    'TO-126 (JSCJ)':2.9,'TO-126 (OSEN)':(2.6,TOLERANCE),'TO-126 (ST SOT-32)':{'lcsc/C10636':2.7,'lcsc/C27866':2.9,'lcsc/C2842351':2.9,'lcsc/C412184':2.9,'lcsc/C90797':2.9},'TO-126 (Toshiba 2-8U1A, TO-126N)':(3.45,TOLERANCE),
    'TO-126C (JSCJ)':3.4,'TO-126F (Blue Rocket)':3.3,'TO-18 (Central)':5.33,'TO-220 (Blue Rocket)':4.7,'TO-220 (Central)':15.87,'TO-220 (HXY TO-220S)':4.6,'TO-220 (JSMSEMI TO-220C)':4.7,'TO-220 (JSMSEMI)':4.7,'TO-220 (ST)':4.6,
    'TO-220 (Slkor)':4.7,'TO-220-3L (JSCJ)':4.67,'TO-220AB (OSEN)':(4.7,TOLERANCE),'TO-220F (Blue Rocket)':4.7,'TO-220F (ISC TO-220Fa)':4.65,'TO-220F (ISC)':4.6,'TO-220F (Minos)':4.75,'TO-220F (OSEN)':(5.07,TOLERANCE),
    'TO-247 (ST)':5.15,'TO-3 (Central)':11.43,'TO-39 (Central)':6.6,'TO-3P (SPTECH TO-3PN)':4.9,'TO-3P (ST)':5,'TO-3P (Sanken MT-100)':(5,TOLERANCE),'TO-3PF (ST ISOWATT218FX)':5.7,'TO-3PL (Minos, TO-264)':5.2,
    'TO-3PL (OSEN, TO-264)':(6,TOLERANCE),'TO-66 (Central)':8.64,'TO-72 (Central)':5.33,'TO-92 (Blue Rocket)':{'lcsc/C305411':3.8,'lcsc/C328602':3.8,'lcsc/C358533':3.8,'lcsc/C358537':4.7},'TO-92 (Central)':5.33,
    'TO-92 (Diodes E-Line)':4.01,'TO-92 (HXY TO-92-3)':3.7,'TO-92 (Haolin)':4.7,'TO-92 (JSCJ)':4.7,'TO-92 (JSMSEMI)':(4.7,TOLERANCE),
    'TO-92 (LGE)':{'lcsc/C713607':4.19,'lcsc/C713610':4.19,'lcsc/C713614':5.33,'lcsc/C713617':4.19,'lcsc/C717454':4.19},'TO-92L (JSCJ)':8.15,'TO-92MOD (JSCJ)':8.7,'TO-92S (JSCJ)':3.25}


OTHER = 'the row the check found is another one, with the same number'
COLUMNS = {       # {sheet: {key: why check_columns.py is wrong there}}, each looked up on the page
    'panjit/MMBT4403':{'hfe_0A1m_ratio':OTHER+' (30 pF); the gain row prints 30 under MIN'},
    'lcsc/C194857':{'hfe_0A1m_ratio':OTHER+' (fall time 30 ns); the gain row prints 30 under Min'},
    'lcsc/C458177':{'vbe_on_10mA_V':'-760 stands under Max for VBE at 5 V, 10 mA; the row found is VBE(sat), whose -760 is typical'},
    'tsc/BC817-16W_SERIES':{'iebo_nA':OTHER+' (gain 100); the current row prints 100 under MAX'},
    'lcsc/C2975733':{'vi_rev_max_V':OTHER+' (R1 10 k ohm); a rating'},
    'lcsc/C5273242':{'vi_rev_max_V':OTHER+' (R1 10 k ohm); a rating'},
    'lcsc/C609802':{'vce_sat_500mA_V':OTHER+' (VBE(sat) 0.75 typical); the voltage row prints 0.75 under Max'},
    'lcsc/C7528937':{'vbe_sat_V':'the sheet has the names of its two VBE rows swapped (see the notes); 0.7 V typical is the one tested in saturation'},
    'lcsc/C412184':{'vebo_max_V':'the rating is the smallest value of the breakdown row, 9 to 18 V'},
    'lcsc/C551944':{'hfe_5A_ratio':OTHER+' (IEBO 100 nA); the gain row prints 100 under Min'},
}

# {sheet: figures (page, place)} whose curves lie on one another or end at a grid line before the last piece: the pieces are joined by their direction
CHAINED = {'lcsc/C135827':{(5, 2)},'lcsc/C139609':{(6, 4)},'lcsc/C154872':{(3, 2)},'lcsc/C179405':{(5, 1),(6, 1)},'lcsc/C179417':{(4, 1),(5, 1)},'lcsc/C182379':{(7, 1)},'lcsc/C426841':{(6, 1)},'lcsc/C461159':{(6, 2),(6, 4)},'lcsc/C513117':{(6, 2)},'lcsc/C52801':{(6, 1),(8, 1)},'lcsc/C551858':{(7, 1)},'lcsc/C551866':{(8, 1)},'lcsc/C551944':{(7, 3)},'lcsc/C551987':{(9, 1)},'lcsc/C551988':{(7, 2)},'lcsc/C551995':{(9, 2)},'lcsc/C552999':{(6, 2),(6, 4)},'lcsc/C57316':{(7, 1),(8, 1)},'lcsc/C75550':{(6, 1),(6, 3)},'lcsc/C75554':{(5, 2)},'lcsc/C78831':{(3, 2)},'panjit/BC817-16W_SERIES':{(3, 2)},'lcsc/C551856':{(7, 2)}}


def tall(package,file):
    """The package with the largest height its outline allows; length and width stay the middles."""
    h = HEIGHT.get(package['name'],0)
    if isinstance(h,dict):
        h = h.get(file,h.get(None,0))
    if h==0 or 'body_mm' not in package:
        return package
    v,why = h if isinstance(h,tuple) else (h,NOMAX if h is None else MAXIMUM)
    b = package['body_mm']
    return {**package,'body_mm':[*b[:2],b[2] if v is None else v],'loc':package['loc']+'; '+why}


def add(maker,file,revision,package,what,table,figs,parts,polarity='N',gaps='',notes=(),**k):
    """gaps: lines `key key: reason`; those of one part, under its name, are added to the sheet's."""
    reasons = lambda t:{key:r.strip() for l in filter(None,(x.strip() for x in t.splitlines())) for ks,r in [l.split(':',1)] for key in ks.split()}
    why = reasons(gaps)
    if isinstance(parts,str):
        parts = {parts:{}}
    parts = {m:{k:str(v) if isinstance(v,(int,float)) else {**why,**reasons(v)} if k=='gaps' else v for k,v in c.items()} for m,c in parts.items()}
    package = package and tall(package,file)
    joined = lambda fs:[{**f,'chained':True} if (f['page'],f['place']) in CHAINED.get(file,()) else f for f in fs]
    figs,parts = joined(figs),{m:{**c,'figs':joined(c['figs'])} if 'figs' in c else c for m,c in parts.items()}
    parts = {m:{**c,'package':tall(c['package'],file)} if 'package' in c else c for m,c in parts.items()}
    SHEETS.append(dict(maker=maker,file=file,revision=revision,package=package,what=what,rows=table,figs=figs,parts=parts,polarity=polarity,gaps=why,notes=list(notes),columns=COLUMNS.get(file,{}),**k))


def sot23(name,body,pad,rows,pitch,loc,pins='BEC',**k):
    """Pins 1 and 2 on the lower side, 3 above between them; pad (x, y), rows and pitch between pad centres."""
    x,y = pad
    return dict(name=name,body_mm=body,pins=dict(zip('123',pins)),lands_mm=[[1,-pitch/2,rows/2,x,y],[2,pitch/2,rows/2,x,y],[3,0,-rows/2,x,y]],loc=loc,note=TOP,**k)


def six(name,body,pad,rows,pitch,loc,pins,**k):
    """Two transistors: pins 1 to 3 from left to right on the lower side, 4 to 6 back along the upper."""
    x,y = pad
    return dict(name=name,body_mm=body,pins=dict(zip('123456',(p.replace('_',' ') for p in pins.split()))),lands_mm=[[n,(i-1)*pitch,s*rows/2,x,y] for n,i,s in ((1,0,1),(2,1,1),(3,2,1),(4,2,-1),(5,1,-1),(6,0,-1))],loc=loc,note=TOP,**k)


DUAL = 'E1 B1 C2 E2 B2 C1'
NOSW = 'storage_time_ns fall_time_ns: The sheet gives no switching times.\n'

# ---- Panjit: www.panjit.com.tw
def pj23(page,first='p. 1 pin drawing and outline (body middles, height maximum)'):
    return sot23('SOT-23 (Panjit)',[2.92,1.3,1.1],(.8,.9),2.0,1.9,f'p. {page} SOT-23 pad layout: pads 0.80 x 0.90 mm at least, 1.10 mm apart (2.70 over both), rows 2.00 between centres, 1.10 between edges; {first}')
FR5 = 'FR-5 board 1 x 0.75 x 0.062 in'
add('Panjit','panjit/MMBT3904','MMBT3904-REV.00, April 28, 2023',pj23(4),'40 V 200 mA NPN switching transistor in SOT-23',f'''
L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.225 ja //556 tj -55 150 | {FR5}
H 2 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//
S 2 10,1://.2 50,5://.3
B 2 10,1:.65//.85 50,5://.95
C 2 ob 5://4 ib .5://8
W 2 max 35 35 200 50 | VCC 3 V, IC 10 mA, IB 1 mA, VBE printed as 0.5 V | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
icex_nA|2|//50|1|VCE 30 V, VEB 3 V''',
  [G('hfe',3,0,1,'150 100 .',1),G('vbeon',3,1,1,'. 100 150',1),G('vces',3,2,10,'150 .',100),G('vbes',3,3,10,'. 100 150',.1,(log(.01,100),log(.1,1))),G('cap',3,4,'','',.5,(log(.1,100),log(1,10)))],
  'MMBT3904 (Panjit)',gaps='ft_MHz: Not in the table; page 1 names "Transition frequency >300 MHz at IC 10 mA, VCE 20 V, 100 MHz" as a feature.')
add('Panjit','panjit/MMBT3906','MMBT3906-REV.00, April 28, 2023',pj23(4),'40 V 200 mA PNP switching transistor in SOT-23',f'''
L 1 ceo 40 cbo 40 ebo 5 ic 200
T 1 pd //.33 ja //375 tj -55 150 | {FR5}
H 2 V1 .1:60// 1:80// 10*:100//300 50:60// 100:30//
S 2 10,1://.25 50,5://.4
B 2 10,1:.65//.85 50,5://.95
C 2 ob 5://4.5 ib .5://10
F 2 10,20,100:250//
W 2 max 35 35 225 75 | VCC 3 V, IC 10 mA, IB 1 mA, VBE printed as -0.5 V | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
icex_nA|2|//50|1|VCE 30 V, VEB 3 V''',
  [G('hfe',3,0,1,'150 100 .',1),G('vbeon',3,1,1,'. 100 150',1),G('vces',3,2,10,'150 .',100),G('vbes',3,3,10,'. 100 150',.1,(log(.01,100),log(.1,1))),G('cap',3,4,'','',.5,(loose(.1,100),log(1,10)))],
  'MMBT3906 (Panjit)','P')
add('Panjit','panjit/MMBT2222A','MMBT2222A-REV.02S, August 7, 2019',pj23(4),'40 V 600 mA NPN switching transistor in SOT-23',f'''
L 1 ceo 40 cbo 75 ebo 6 ic 600
T 1 pd //.225 ja //556 tj -55 150 | {FR5}
H 2 V10 .1:35// 1:50// 10:75// 150p*:100//300 150p@1:50// 500p:40//
S 2 150p,15://.3 500p,50://1.0
B 2 150p,15:.6//1.2 500p,50://2.0
C 2 ob 10://8 ib .5://25
W 2 max 10 25 225 60 | VCC 3 V (as printed), IC 150 mA, IB 15 mA, VBE -5 V before the pulse | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
icex_nA|2|//10|1|VCE 60 V, VEB 3 V''',
  [G('hfe',3,0,10,'150 100 .',1,(log(.1,1000),flat(0,350)),label='Fig. 3'),G('vbeon',3,1,10,'. 100 150',1,(log(.1,1000),flat(0,.8)),label='Fig. 4'),G('vces',3,2,10,'150 .',200,(log(.1,1000),flat(0,500)),y=1e-3,label='Fig. 5'),
   G('vbes',3,3,10,'. 100 150',1,(log(.1,1000),flat(0,1.2)),label='Fig. 6'),G('cap',3,4,'1 MHz','',.5,(log(.1,100),log(1,100)),label='Fig. 7')],
  'MMBT2222A (Panjit)',gaps='ft_MHz: The sheet gives no transition frequency.')
add('Panjit','panjit/MMBT2907A','MMBT2907A-REV.00, May 31, 2023',pj23(5),'60 V 600 mA PNP switching transistor in SOT-23','''
L 1 ceo 60 cbo 60 ebo 5 ic 600
T 1 pd //.225 ja //556 tj -55 150 | FR-4 board 70 x 60 x 1 mm
H 2 V10 .1:75// 1:100// 10:100// 150*:100//300 500:50//
S 2 150,15://.4 500,50://1.6
B 2 150,15://1.3 500,50://2.6
C 2 ob 10://8 ib 2://30
F 2 50,20,100:200//
I 2 cbo 50://10
W 2 max 10 40 80 30 | VCC 30 V, IC 150 mA, IB 15 mA, VBE printed as -0.5 V | VCC 6 V, IC 150 mA, IB1 = IB2 = 15 mA
icex_nA|2|//50|1|VCE 30 V, VEB 0.5 V''',
  [G('cap',4,2,'','',.5,(log(.1,30),log(2,30)),label='Fig. 7'),G('ft',4,3,20,'.',None,(log(1,1000),log(20,400)),label='Fig. 8'),
   G('vbes',4,4,'IC/IB 10','vbe_sat_vs_ic vce_sat_vs_ic',100,(log(.1,500),lin(0,-1)),label='Fig. 9')],
  'MMBT2907A (Panjit)','P',gaps='hfe_vs_ic: The gain is drawn normalized (Fig. 1), six curves for two voltages and three temperatures; not taken over.\nvbe_on_vs_ic: Drawn in Fig. 9 on top of VBE(sat); not read apart from it.')
add('Panjit','panjit/MMBT5551','REV.01, June 4, 2018',pj23(4),'160 V 600 mA NPN high-voltage transistor in SOT-23','''
L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.25 ja //325 tj -55 150 | FR-4 board, single-sided copper, mini pad
H 2 V5 1:80// 10*:80//250 50:30//
S 2 10,1://.15 50,5://.2
B 2 10,1://1 50,5://1
C 2 ob 10://6 ib .5://30
F 2 10,10,100:100//300
I 2 cbo 120://50 ebo 4://50''',
  [G('vbes',3,0,10,'. 75 125 150',1),G('vces',3,1,10,'150 125 75 .',5),G('vbeon',3,3,5,'. 75 125 150',1),G('cap',3,4,'','',1)],
  'MMBT5551_R1_00001',gaps=NOSW+'hfe_vs_ic: Drawn (Fig. 3) as four curves that run into each other; not told apart, not taken over.')
add('Panjit','panjit/MMBT5401','MMBT5401-REV.04, June 19, 2025',pj23(5),'150 V 600 mA PNP high-voltage transistor in SOT-23','''
L 1 ceo 150 cbo 160 ebo 5 ic 600
T 2 pd //.225 ja //556 tj -55 150 | FR-4 board 70 x 60 x 1 mm; derate 1.8 mW/C
theta_ja_alumina_K_W|2|//417|1|alumina substrate 0.4 x 0.3 x 0.024 in
H 2 V5 1:50// 10*:60//240 50:50//
S 2 10,1://.2 50,5://.5
B 2 10,1://1 50,5://1
C 2 ob 10://6
F 2 10,10,100:100//300
I 2 cbo 120://50''',
  [G('vbes',4,0,'IC/IB 10','vbe_sat_vs_ic vce_sat_vs_ic',1,(log(.1,100),flat(0,1)),label='Figure 4'),G('cap',4,2,'','',1,(log(.2,20),log(1,100)),label='Figure 7')],
  'MMBT5401 (Panjit)','P',gaps='storage_time_ns fall_time_ns: No storage or fall time is specified; the sheet has only typical figures at VCC 30 V and 120 V.\nhfe_vs_ic: Drawn (Figure 1), six curves for two voltages and three temperatures; not taken over.\nvbe_on_vs_ic: The sheet draws VBE(sat) only.')
add('Panjit','panjit/MMBT4401','MMBT4401-REV.06S, December 8, 2020',pj23(4),'40 V 600 mA NPN switching transistor in SOT-23',f'''
L 1 ceo 40 cbo 60 ebo 6 ic 600
T 1 pd //.225 ja //556 tj -55 150 | {FR5}
H 2 V1 .1:20// 1:40// 10:80// 150*:100//300 500@2:40//
S 2 150,15://.4 500,50://.75
B 2 150,15:.75//.95 500,50://1.2
C 2 ob 5://6.5 ib .5://30
F 2 20,10,100:250//
W 2 max 15 20 225 30 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE printed as 2.0 V | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
icex_nA|2|//100|1|VCE 35 V, VEB 0.4 V''',
  [G('vbes',3,0,10,'. 75 125',10,label='Fig. 1'),G('vbeon',3,1,5,'. 75 125',1),G('vces',3,2,10,'125 75 .',400,label='Fig. 3'),G('hfe',3,3,1,'125 75 .',1),G('cap',3,4,'','',1)],
  'MMBT4401 (Panjit)')
add('Panjit','panjit/MMBT4403','MMBT4403-REV.02S, July 17, 2015',pj23(4),'40 V 600 mA PNP switching transistor in SOT-23','''
L 1 ceo 40 cbo 40 ebo 5 ic 600
T 1 pd //.225 ja //556 tj -55 150 | FR-4 board 70 x 60 x 1 mm, minimum pad
H 2 V1 .1:30// 1:60// 10:100// 150@2*:100//300 500@2:20//
S 2 150,15://.4 500,50://.75
B 2 150,15:.75//.95 500,50://1.3
C 2 ob 5://8.5 ib .5://30
F 2 20,10,100:200//
W 2 max 15 20 225 30 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE printed as -2.0 V | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
icex_nA|2|//100|1|VCE 35 V, VEB 0.4 V''',
  [G('hfe',3,0,10,'150 100 .',1),G('vbeon',3,1,'','. 100 150',1),G('vces',3,2,10,'150 .',100,label='Fig. 5'),G('cap',3,3,'','',1,label='Fig. 6')],
  'MMBT4403 (Panjit)','P',notes=['The figure of the base-emitter voltage states no collector voltage.'])
add('Panjit','panjit/MMBTA42','MMBTA42-REV.06S, November 4, 2020',pj23(4),'300 V 500 mA NPN high-voltage transistor in SOT-23','''
L 1 ceo 300 cbo 300 ebo 6 ic 500
T 1 pd //.25 ja //500 tj -55 150 | FR-4 board, single-sided copper, standard footprint
H 2 V10 1:25// 10*:40// 30:40//
S 2 20,2://.5
B 2 20,2://.9
C 2 ob 20://3
F 2 10,20,100:50//
I 2 cbo 200://100 ebo 6://100''',
  [G('hfe',3,0,10,'125 . -55',1,(log(.1,100),flat(0,120)),label='Figure 1'),G('cap',3,1,'1 MHz','',1,(log(.1,1000),log(.1,100)),label='Figure 2')],
  'MMBTA42 (Panjit)',gaps=NOSW+'vce_sat_vs_ic vbe_on_vs_ic: Figure 4 draws nine curves by dash pattern in one frame; they were not told apart.')
add('Panjit','panjit/MMBTA92','MMBTA92-REV.07, November 11, 2025',pj23(4,'p. 1 outline, a picture (body middles, height maximum, as in the SOT-23 sheets of this maker)'),'300 V 500 mA PNP high-voltage transistor in SOT-23','''
L 1 ceo 300 cbo 300 ebo 5 ic 500 icm 600
T 1 pd //.25 tj -55 150 | FR-4 board, 1 inch square copper pad
theta_ja_K_W|2|/500/|1|junction to ambient, FR-4 board, 1 inch square copper pad; printed as typical
H 2 V10 1p:25// 10p*:40// 30p:25//
S 2 20,2://.5
B 2 20,2://.9
C 2 ob 20://6
ft_MHz|2|50//|1|IC 10 mA, VCE 20 V, f 100 MHz
I 2 cbo 200://250 ebo 3://100''',
  [G('vbes',3,0,10,'. 75 125 150',.01,x=1,**FILLED),G('vces',3,1,10,'150 125 75 .',.002,x=1,**FILLED),G('hfe',3,2,10,'150 125 75 .',.002,x=1,**FILLED),G('vbeon',3,3,5,'. 75 125 150',2,**FILLED),G('cap',3,4,'','',1,**FILLED)],
  'MMBTA92 (Panjit)','P',gaps=NOSW)

def pj323(page):
    return sot23('SOT-323 (Panjit)',[2.0,1.25,1.1],(.66,.86),1.85,1.3,f'p. {page} SOT-323 pad layout: pads 0.66 x 0.86 mm, rows 1.85 and pitch 1.30 between centres; p. 1 pin drawing and outline (body middles, height maximum)')
def pj363(page):
    return six('SOT-363 (Panjit), dual',[2.05,1.25,1.1],(.45,.66),1.84,.65,f'p. {page} SOT-363 pad layout: pads 0.45 x 0.66 mm, pitch 0.65, rows 1.84 between centres (2.50 over both); p. 1 circuit and outline (body middles, height maximum)',DUAL)
PJDFN = dict(name='DFN1006-3L (Panjit)',body_mm=[1.0,.6,.55],pins={'1':'B','2':'E','3':'C'},lands_mm=[[1,.35,.225,.45,.25],[2,.35,-.225,.45,.25],[3,-.35,0,.45,.7]],note=TOP,
    loc='last page, DFN1006-3L pad layout: pad 3 0.45 x 0.70 mm, pads 1 and 2 0.45 x 0.25, 0.45 apart, 0.70 between the two columns (1.15 over all); p. 1 pin drawing and outline (body middles, height maximum)')
EACH = ['Two transistors in one package; every value is for one of them unless its condition says otherwise.']
PIC = 'The curves are pictures, which the reader does not take.'
BC8 = """L 1 ceo 45 cbo 50 ebo 5 ic 500 icm 1000
T 1 pd //{pd} ja //{ja} tj -55 150 | FR-5 board, minimum pads
H 2 V1 100*:{h} 500:40//
S 2 500,50://.7
O 2 V1 500://1.2
C 2 ob 10:/7/
F 2 10,5,100:100//
I 2 cbo 20://100 ebo 5://100"""
C8 = 'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\n'
ART = '{w}: the figures of p. 3 carry no letters the reader can read; not taken over.\n'
h16,h25,h40 = '100//250','160//400','250//600'
add('Panjit','panjit/BC817_SERIES','BC817_SERIES-REV.05, November 11, 2025',pj23(3),'45 V 500 mA NPN transistor in SOT-23',BC8+'\ntheta_jl_K_W|1|//220|1|junction to lead',
  [G('cap',2,1,'1 MHz','',1,label='Fig. 4')],{f'BC817-{n} (Panjit)':dict(h=h,pd='.33',ja=375) for n,h in ((16,h16),(25,h25),(40,h40))},
  gaps=NOSW+C8+'hfe_vs_ic: Drawn on p. 2 (Fig. 1 to 3, one per gain group) in a form the reader cannot take apart from the grid.\nvce_sat_vs_ic vbe_on_vs_ic: The sheet draws none.')
add('Panjit','panjit/BC807_SERIES','BC807_SERIES-REV.06, October 22, 2025',pj23(3),'45 V 500 mA PNP transistor in SOT-23',BC8,
  [G('cap',2,4,'1 MHz','',1,label='Fig. 4')],{f'BC807-{n} (Panjit)':dict(h=h,pd='.33',ja=375,figs=[G('hfe',2,i,1,'150 100 .',1,label=f'Fig. {i}'),G('cap',2,4,'1 MHz','',1,label='Fig. 4')]) for n,h,i in ((16,h16,1),(25,h25,2),(40,h40,3))},'P',
  gaps=NOSW+C8+'vce_sat_vs_ic vbe_on_vs_ic: The sheet draws none.')
add('Panjit','panjit/BC817-16W_SERIES','BC817-16W_SERIES-REV.05, October 27, 2025',pj323(4),'45 V 500 mA NPN transistor in SOT-323',BC8+'\nibm_A|1|//200|.001|base current, peak',[],
  {f'BC817-{n}W (Panjit)':dict(h=h,pd='.3',ja=420,figs=[G('hfe',3,i,1,'150 75 .',1),G('cap',3,5,'1 MHz','',1)]) for n,h,i in ((16,h16,2),(25,h25,3),(40,h40,4))},
  gaps=NOSW+C8+'vce_sat_vs_ic: Fig. 2 draws two of its three temperatures apart; not taken over.\nvbe_on_vs_ic: The sheet draws VBE(sat) only.')
add('Panjit','panjit/BC817DS-25','BC817DS-25 REV.00, December 25, 2018',six('SOT-23-6 (Panjit), dual',[2.95,1.6,1.45],(.6,.95),2.25,.95,'p. 4 SOT-23 6L pad layout: pads 0.60 x 0.95 mm, pitch 0.95, rows 2.25 between centres (3.20 over both); p. 1 circuit and outline (body middles, height maximum)',DUAL),
  'two 45 V 500 mA NPN transistors in SOT-23-6',"""L 1 ceo 45 cbo 50 ebo 5 ic 500 icm 1000 ib 100
T 1 pd //.33 ja //378 tj -55 150 | FR4 PCB, 1 inch square copper pad
H 2 V1 100p*:160//400 500p:40//
S 2 500p,50://.7
O 2 V1 500p://1.2
C 2 ob 10:/7/
F 2 10,5,100:100//
I 2 cbo 20://100 ebo 5://100""",[],'BC817DS-25_R1_00001',gaps=NOSW+'cib_pF: Not in the table.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: '+PIC,notes=EACH)
add('Panjit','panjit/BC846BS_BC847AS','BC846BS/BC847AS REV.04, December 18, 2018',pj363(4),'two {ceo} V 100 mA NPN transistors in SOT-363',"""L 1 ceo {ceo} cbo {cbo} ebo 6 ic 100
T 1 pd //.25 tj -55 150
H 2 V5 .01:/{h0}/ 2*:{h}
S 2 10,.5:/.055/.1 100,5:/.2/.3
B 2 10,.5:/.7/ 100,5:/.9/
O 2 V5 2:.58/.66/.7 10://.77
C 2 ob 10://4.5
I 2 cbo 30://15 ebo 5://100""",[],{'BC846BS_R1_00001':dict(ceo=65,cbo=80,h='200/290/450',h0=150,gaps='hfe_vs_ic vbe_on_vs_ic: Drawn once for both types of the sheet, with the gain of the other; not taken over.'),'BC847AS_R1_00001':dict(ceo=45,cbo=50,h='110/180/220',h0=90,figs=[G('hfe',3,1,5,'150 100 .',1,label='Fig. 2'),G('vbeon',3,2,5,'. 100 150',.1,y=1e-3,label='Fig. 3')])},
  gaps=NOSW+"""cib_pF ft_MHz: The table gives neither.
cob_vs_vcb: The axis of Fig. 6 has two letters only; not taken over.
theta_ja_K_W: The sheet gives the power rating only.
vce_sat_vs_ic: The three temperatures of Fig. 4 cross; not taken over.""",notes=EACH+['Figures 2 and 3 are shared by the two types; the gain fits the 110-220 group, so only the BC847AS record takes them.'])
add('Panjit','panjit/BC857BS-AU','BC857BS-AU-REV.07, December 16, 2026',pj363(4),'two 45 V 100 mA PNP transistors in SOT-363',"""L 1 ceo 45 cbo 50 ebo 5 ic 100
T 1 pd //.15 ja //328 tj -55 150 | FR-4 board 70 x 60 x 1 mm
pd_package_W|1|//300|.001|TA 25 C, FR-4 board 70 x 60 x 1 mm, both transistors
H 2 V5 .01:/150/ 2*:220/290/475
S 2 10,.5://.3 100,5://.65
B 2 10,.5:/.7/ 100,5:/.9/
O 2 V5 2:.6//.75 10://.82
C 2 ob 10://4.5
F 2 10,5,100:100//
I 2 cbo 30://15""",[G('norm',3,0,10,'.'),G('ft',3,2,10,'.')],'BC857BS-AU','P',gaps=NOSW+"""cib_pF: Not in the table.
hfe_vs_ic: The sheet draws the gain normalized: hfe_normalized_vs_ic.
cob_vs_vcb vce_sat_vs_ic vbe_on_vs_ic: Drawn on p. 3 without axes the reader can calibrate; not taken over.""",notes=EACH)
add('Panjit','panjit/BC847BFN3','BC847BFN3-REV.00, April 11, 2024',PJDFN,'45 V 100 mA NPN transistor in DFN1006',"""L 1 ceo 45 cbo 50 ebo 6 ic 100
T 1 pd //.25 ja //500 tj -55 150 | FR-4 board 70 x 60 x 1 mm
H 2 V5 2:200//450
S 2 10,.5://.25 100,5://.6
B 2 10,.5:.6//.9 100,5:.8//1.0
O 2 V5 2:.58/.66/.7 10://.77
C 2 ob 10://4.5
F 2 10,5,100:100//
I 2 cbo 30://15""",[G('norm',3,0,10,'.')],'BC847BFN3',gaps=NOSW+"""cib_pF: Not in the table.
hfe_vs_ic: The sheet draws the gain normalized: hfe_normalized_vs_ic.
cob_vs_vcb vce_sat_vs_ic vbe_on_vs_ic: Drawn on p. 3 without axes the reader can calibrate; not taken over.""")
add('Panjit','panjit/BC856X-AU_SERIES','BC856X-AU_SERIES-REV.05S, October 19, 2016',pj23(4),'{ceo} V 100 mA PNP transistor in SOT-23',"""L 1 ceo {ceo} cbo {cbo} ebo 5 ic 100 icm 200
T 1 pd //.33 tj -50 150 | FR-4 board 8 cm2
theta_ja_K_W|1|/375/|1|junction to ambient, FR-4 board 8 cm2; printed as typical
H 2 V5 .01:/{h0}/ 2*:{h}
S 2 10,.5://.3 100,5://.65
B 2 10,.5:/.7/ 100,5:/.9/
O 2 V5 2:.6//.75 10://.82
C 2 ob 10://4.5
F 2 10,5,100:/200/
I 2 cbo 30://15 ebo 5://100""",[],{'BC856A-AU':dict(ceo=65,cbo=80,h='110/180/220',h0=90),'BC856B-AU':dict(ceo=65,cbo=80,h='220/290/475',h0=150),'BC857B-AU':dict(ceo=45,cbo=50,h='220/290/475',h0=150),'BC857C-AU':dict(ceo=45,cbo=50,h='420/520/800',h0=270)},'P',
  gaps=NOSW+'cib_pF: Not in the table.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: Drawn on p. 3 with letters that are outlines, one set for all types; not taken over.')
T3904 = """L 1 ceo 40 cbo 60 ebo 6 ic 200
H 2 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//
S 2 10,1://.2 50,5://.3
B 2 10,1:.65//.85 50,5://.95
C 2 ob 5://4 ib .5://8
W 2 max 35 35 200 50 | VCC 3 V, IC 10 mA, IB 1 mA, VBE printed as 0.5 V | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
icex_nA|2|//50|1|VCE 30 V, VEB 3 V
"""
G3904 = 'ft_MHz: The sheet gives no transition frequency.\ncob_vs_vcb: The capacitance axis of the figure has two letters only; not taken over.\nvce_sat_vs_ic: Two of the three temperatures of the figure run together; not taken over.\n'
F3904 = [G('hfe',3,0,1,'150 100 .',1),G('vbeon',3,1,1,'. 100 150',1)]
FR470 = 'FR-4 board 70 x 60 x 1 mm'
add('Panjit','panjit/MMDT3904','MMDT3904-REV.04S, September 25, 2017',pj363(4),'two 40 V 200 mA NPN switching transistors in SOT-363',T3904+'T 1 pd //.225 ja //625 tj -55 150 | '+FR470,F3904,'MMDT3904 (Panjit)',gaps=G3904,notes=EACH)
add('Panjit','panjit/MMBT3904FN3','MMBT3904FN3-REV.00, June 6, 2023',PJDFN,'40 V 200 mA NPN switching transistor in DFN1006',T3904+'T 1 pd //.25 ja //500 tj -55 150 | '+FR470,F3904,'MMBT3904FN3',gaps=G3904)
add('Panjit','panjit/MMBT3904W','MMBT3904W-REV.02, May 16, 2025',pj323(4),'40 V 200 mA NPN switching transistor in SOT-323',T3904+'T 1 pd //.15 ja //830 tj -55 150 | '+FR5,F3904,'MMBT3904W (Panjit)',gaps=G3904)
add('Panjit','panjit/MMBT5551W','MMBT5551W-REV.00, October 6, 2023',pj323(4),'160 V 600 mA NPN high-voltage transistor in SOT-323',"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.2 ja //625 tj -55 150 | FR-4 board, single-sided copper, mini pad
H 2 V5 1:80// 10*:80//250 50:30//
S 2 10,1://.15 50,5://.2
B 2 10,1://1 50,5://1
C 2 ob 10://6 ib .5://30
F 2 10,10,100:100//300
I 2 cbo 120://50 ebo 4://50""",[G('vbes',3,0,10,'. 75 125 150',1),G('vces',3,1,10,'150 125 75 .',5),G('vbeon',3,3,5,'. 75 125 150',1),G('cap',3,4,'','',1)],'MMBT5551W',
  gaps=NOSW+'hfe_vs_ic: Drawn (Fig. 3) as four curves that run into each other; not taken over.')
add('Panjit','panjit/PBHV8110DA','PBHV8110DA-REV.01, December 4, 2025',pj23(5),'100 V 1 A low-saturation NPN transistor in SOT-23',"""L 1 ceo 100 cbo 120 ebo 6 ic 1000 icm 3000
T 1 pd //1.25 ja //100 tj -55 150 | FR4 PCB, 1 inch square copper pad
H 2 V2 150p*:140//330 500p@5:100//300 1000p@5:40//
S 2 500p,50*:/.117/.35 100p,10:/.038/.12 1000p,100:/.22/.45
B 2 100p,10://1.0 500p,50://1.1
C 2 ob 10://10
ft_MHz|2|100//|1|IC 50 mA, VCE 5 V
I 2 cbo 120://500 ebo 6://500""",[],'PBHV8110DA',gaps=NOSW+'cib_pF: Not in the table.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: '+PIC)

# ---- ROHM: fscdn.rohm.com
NOPADS = 'lands_mm: The sheet draws the areas of the terminals and says that they are not a pattern of soldering pads.\n'
NOTHETA = 'theta_ja_K_W: The sheet gives power ratings only.\n'
RO = NOPADS+NOTHETA
CEB = 'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\n'
NRND = 'The sheet is marked "Not Recommended for New Designs".'
ROLAND = 'each terminal on a reference land'
CER = 'pd_ceramic_W|{0}|//2.0|1|TA 25 C, ceramic board 40 x 40 x 0.7 mm'
def mpt3(page='p. 6'):
    return dict(name='SOT-89 (ROHM MPT3, SC-62)',body_mm=[4.55,2.55,1.45],pins={'1':'B','2':'C','3':'E'},loc=f'p. 1 outline names base, collector, emitter from left to right with the tab up; body D, E, A middles {page} (4.40-4.70, 2.40-2.70, 1.40-1.50)',note='The tab is the collector too.')
def tsmt3(page='p. 6'):
    return dict(name='SOT-346T (ROHM TSMT3, SC-96)',body_mm=[2.9,1.65,1.0],pins={'1':'B','2':'E','3':'C'},loc=f'p. 1 outline and circuit; body D and E middles, A maximum {page} (2.80-3.00, 1.50-1.80, 1.00)',note='Placed as a SOT-23: pins 1 and 2 on one side, 3 opposite.')
def cpt3(page='p. 6'):
    return dict(name='TO-252 (ROHM CPT3, SC-63)',body_mm=[6.5,5.6,2.35],pins={'1':'B','2':'C','3':'E'},loc=f'p. 1 outline names base left, emitter right, collector on the tab; body D, E, A2 middles {page} (6.30-6.70, 5.40-5.80, 2.20-2.50)',note='Pin 2 is cut off; the tab is the collector.')
RODPAK = dict(name='TO-252 (ROHM DPAK)',body_mm=[6.6,6.2,2.2],pins={'1':'B','2':'C','3':'E'},loc='p. 1 inner circuit; body D, E, A middles p. 6 (6.40-6.80, 6.00-6.40, 2.10-2.30)',note='Pin 2 is the tab.')
QR = 'The part is sold in gain groups Q (120 to 270) and R (180 to 390); the limits here span both.'
SW = lambda ic,ib,vcc:f'VCC {vcc} V, IC {ic} A, IB1 = IB2 = {ib} mA'
def rofig(sat,cap=1):
    return [G('hfe',3,2,2,'125 75 . -40',2,label='Fig. 3'),G('vbeon',3,0,2,'125 75 . -40',.731,swap=True,label='Fig. 1'),G('vbes',4,2,sat,'-40 . 75 125',2,label='Fig. 7'),G('cap',5,0,'1 MHz','',cap,label='Fig. 9')]
add('ROHM','rohm/2scr513p','2013.05 Rev.B',mpt3(),'50 V 1 A low-saturation NPN transistor in SOT-89','L 1 ceo 50 cbo 50 ebo 6 ic 1000 icm 2000 | single pulse, 10 ms\nT 1 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(1)+f"""
H 2 V2 50:180//450
S 2 500p,25:/.13/.35
C 2 ob 10:/7/
ft_MHz|2|/360/|1|IE 200 mA, VCE 10 V, f 100 MHz
I 2 cbo 50://1000 ebo 4://1000
t_on_ns|2|/40/|1|{SW(.5,50,10)}
W 2 typ - - 410 75 | - | {SW(.5,50,10)}""",rofig(20),'2SCR513P',gaps=RO+CEB+'vce_sat_vs_ic: Two of the four temperatures of Fig. 5 run together; not taken over.',notes=[NRND])
add('ROHM','rohm/2sar513p','2013.04 Rev.B',mpt3(),'50 V 1 A low-saturation PNP transistor in SOT-89','L 1 ceo 50 cbo 50 ebo 6 ic 1000 icm 2000 | single pulse, 10 ms\nT 1 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(1)+f"""
H 2 V2 50:180//450
S 2 500p,25:/.2/.4
C 2 ob 10:/12/
ft_MHz|2|/400/|1|IE 200 mA, VCE 10 V, f 100 MHz
I 2 cbo 50://1000 ebo 4://1000
t_on_ns|2|/40/|1|{SW(.5,50,10)}
W 2 typ - - 250 35 | - | {SW(.5,50,10)}""",[],'2SAR513P','P',gaps=RO+'cib_pF: Not in the table; a typical curve is drawn on p. 5 and not taken over.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5; not taken over.',notes=[NRND])
add('ROHM','rohm/2scr533p','20150731 Rev.002',mpt3(),'50 V 3 A low-saturation NPN transistor in SOT-89','L 2 ceo 50 cbo 50 ebo 6 ic 3000 icm 6000 | single pulse, 10 ms\nT 2 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(2)+f"""
H 2 V3 50:180//450
S 2 1000p,50:/.13/.35
C 2 ob 10:/13/
ft_MHz|2|/320/|1|IE 500 mA, VCE 10 V, f 100 MHz
I 2 cbo 50://1000 ebo 4://1000
t_on_ns|2|/50/|1|{SW(1.5,150,10)}
W 2 typ - - 450 80 | - | {SW(1.5,150,10)}""",[],'2SCR533P',gaps=RO+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC,notes=[NRND])
add('ROHM','rohm/2sar533p','2013.04 Rev.B',mpt3(),'50 V 3 A low-saturation PNP transistor in SOT-89','L 1 ceo 50 cbo 50 ebo 6 ic 3000 icm 6000 | single pulse, 10 ms\nT 1 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(1)+f"""
H 2 V3 50:180//450
S 2 1000p,50:/.2/.4
C 2 ob 10:/24/
ft_MHz|2|/300/|1|IE 500 mA, VCE 10 V, f 100 MHz
I 2 cbo 50://1000 ebo 4://1000
t_on_ns|2|/45/|1|{SW(1.5,150,10)}
W 2 typ - - 250 35 | - | {SW(1.5,150,10)}""",[],'2SAR533P','P',gaps=RO+'cib_pF: Not in the table; a typical curve is drawn on p. 5 and not taken over.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5; not taken over.',notes=[NRND])
add('ROHM','rohm/2scr543r','20150731 Rev.002',tsmt3(),'50 V 3 A low-saturation NPN transistor in TSMT3','L 2 ceo 50 cbo 50 ebo 6 ic 3000 icm 6000 | single pulse, 10 ms\nT 2 pd //.5 tj -55 150 | '+ROLAND+f"""
pd_ceramic_W|2|//1.0|1|TA 25 C, ceramic board 40 x 40 x 0.7 mm
H 2 V3 100:180//450
S 2 2000,100:/.13/.35
C 2 ob 10:/20/
ft_MHz|2|/300/|1|IE 500 mA, VCE 10 V, f 100 MHz
I 2 cbo 50://1000 ebo 4://1000
t_on_ns|2|/50/|1|{SW(2,200,10)}
W 2 typ - - 450 85 | - | {SW(2,200,10)}""",[],'2SCR543R',gaps=RO+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC)
for f,m,rev,pol,v,i,ip,h,hi,s,sic,sib,c,ft,fi,sw,on,st,fl in (
    ('2scr583d3fratl-e','2SCR583D3FRA','20220315 Rev.001','N',50,7000,14000,'180//450',1000,'/.16/.35',3000,150,65,280,1,(3.5,350,10),50,500,150),
    ('2sar583d3fratl-e','2SAR583D3FRA','20250604 Rev.001','P',50,7000,14000,'180//450',1000,'/.2/.4',3000,150,120,230,1,(3.5,350,10),50,250,80),
    ('2scr586d3fratl-e','2SCR586D3FRA','20220428 Rev.002','N',80,5000,10000,'120//390',500,'/.1/.3',2000,100,50,200,.5,(2.5,250,10),45,700,180),
    ('2sar586d3fratl-e','2SAR586D3FRA','20220428 Rev.002','P',80,5000,10000,'120//390',500,'/.16/.32',2000,100,100,200,.5,(2.5,250,10),40,350,80)):
    add('ROHM','rohm/'+f,rev,RODPAK,f'{v} V {i//1000} A low-saturation {pol}{"PN" if pol=="N" else "NP"} transistor in DPAK',f"""L 2 ceo {v} cbo {v} ebo 6 ic {i} icm {ip} | single pulse, 10 ms
T 2 pw //10 tj -55 150
H 2 V3 {hi}p:{h}
S 2 {sic}{'p' if v==50 else ''},{sib}:{s}
C 2 ob 10:/{c}/
ft_MHz|2|/{ft}/|1|IE {fi} A, VCE 10 V, f 100 MHz
I 2 cbo {v}://1000 ebo 4://1000
t_on_ns|2|/{on}/|1|{SW(*sw)}
W 2 typ - - {st} {fl} | - | {SW(*sw)}""",[],m,pol,gaps=RO+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC)
add('ROHM','rohm/2sa2094','2013.05 Rev.B',tsmt3(),'60 V 2 A low-saturation PNP transistor in TSMT3','L 1 ceo 60 cbo 60 ebo 6 ic 2000 icm 4000 | single pulse, 10 ms\nT 1 pd //.5 tj -55 150 | '+ROLAND+f"""
H 2 V2 100:120//270
S 2 1000,100:/.2/.5
C 2 ob 10:/25/
ft_MHz|2|/300/|1|IE 100 mA, VCE 10 V, f 10 MHz
I 2 cbo 40://1000 ebo 4://1000
t_on_ns|2|/25/|1|{SW(2,200,25)}
W 2 typ - - 100 30 | - | {SW(2,200,25)}""",[],'2SA2094','P',gaps=RO+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5, most of them as pictures; not taken over.')
add('ROHM','rohm/2sc5001','2013.07 Rev.B',cpt3(),'20 V 10 A low-saturation NPN transistor in DPAK',"""L 2 ceo 20 cbo 30 ebo 6 ic 10000 icm 15000 | single pulse, 10 ms
T 2 pw //10 pa //1 tj -55 150 | mounted on a substrate
H 2 V2 500:120//390 4000:82//
S 2 4000,50:/.13/.25
B 2 4000,50:/.9/1.2
C 2 ob 10:/220/
ft_MHz|2|/150/|1|IE 1.5 A, VCE 5 V, f 50 MHz
I 2 cbo 20://1000 ebo 5://1000""",[G('hfe',3,0,2,'125 . -40',.01,x=1,label='Fig. 3')],'2SC5001',gaps=RO+NOSW+'cib_pF: Not in the table.\nvbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5; not taken over.',notes=[NRND,QR])
add('ROHM','rohm/2sb1132','2009.12 Rev.C',{**mpt3('p. 1'),'body_mm':[4.5,2.5,1.5],'loc':'p. 1 pin list and dimensions of the 2SB1132 (MPT3)'},'32 V 1 A PNP transistor in SOT-89','L 2 ceo 32 cbo 40 ebo 5 ic 1000 icm 2000 | single pulse, 100 ms\nT 2 pd //.5 tj -55 150'+"""
pd_ceramic_W|2|//2|1|TA 25 C, ceramic board 40 x 40 x 0.7 mm
H 2 V3 100p:120//390
S 2 500p,50:/.2/.5
C 2 ob 10:/20/30
ft_MHz|2|/150/|1|IE 50 mA, VCE 5 V, f 30 MHz
I 2 cbo 20://500 ebo 4://500""",[],'2SB1132','P',gaps=NOTHETA+NOSW+'lands_mm: The sheet draws no footprint.\ncib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 on axes the reader cannot calibrate; not taken over.',notes=[QR])
add('ROHM','rohm/2sb1260','2013.07 Rev.H',mpt3(),'80 V 1 A PNP transistor in {pk}',"""L 2 ceo 80 cbo 80 ebo 5 ic 1000 icm 2000 | 20 ms, half duty
{T}
H 2 V3 100:120//390
S 2 1000,50://.4
C 2 ob 10:/{cob}/
ft_MHz|2|/100/|1|IE 50 mA, VCE 10 V, f 100 MHz
I 2 cbo 60://1000 ebo 4://1000""",[],{'2SB1260':dict(pk='SOT-89',cob=20,T='T 2 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(2)),'2SB1181':dict(pk='DPAK',cob=25,T='T 2 pw //10 pa //1 tj -55 150 | mounted on a substrate',package=cpt3('p. 7'))},'P',
  gaps=RO+NOSW+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5 on axes the reader cannot calibrate; not taken over.',notes=[NRND,QR])
add('ROHM','rohm/2sd1898','2013.05 Rev.F',mpt3(),'80 V 1 A NPN transistor in {pk}',"""L 2 ceo 80 cbo 120 ebo 5 ic 1000 icm 2000 | 20 ms, half duty
{T}
H 2 V3 500p:120//390
S 2 500,20:/.15/.4
C 2 ob 10:/20/
ft_MHz|2|/100/|1|IE 50 mA, VCE 10 V, f 100 MHz
I 2 cbo 100://1000 ebo 4://1000""",[G('hfe',3,1,3,'100 . -40',2,label='Fig. 3'),G('vbeon',3,0,5,'100 . -40',.7,swap=True,label='Fig. 1'),G('vces',4,0,20,'100 . -40',2,label='Fig. 5'),G('vbes',4,2,20,'-40 . 100',2,label='Fig. 7')],
  {'2SD1898':dict(pk='SOT-89',T='T 2 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(2)),'2SD1733':dict(pk='DPAK',T='T 2 pw //10 pa //1 tj -55 150 | mounted on a substrate',package=cpt3('p. 7'))},
  gaps=RO+NOSW+'cib_pF: Not in the table.\ncob_vs_vcb: Drawn on p. 5; not taken over.',notes=[NRND,QR])
for f,m,pol,s,h,ft,c,rev in (('2sb1698','2SB1698','P','/.2/.37','270//680',280,13,'2013.07 Rev.B'),('2sd2662','2SD2662','N','/.16/.35','270//680',330,11,'2013.07 Rev.C')):
    add('ROHM','rohm/'+f,rev,mpt3(),f'30 V 1.5 A low-saturation {"PNP" if pol=="P" else "NPN"} transistor in SOT-89','L 2 ceo 30 cbo 30 ebo 6 ic 1500 icm 3000 | single pulse, 1 ms\nT 2 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(2)+f"""
H 2 V2 100:{h}
S 2 1000,50:{s}
C 2 ob 10:/{c}/
ft_MHz|2|/{ft}/|1|IE 100 mA, VCE 2 V, f 100 MHz
I 2 cbo 30://100 ebo 6://100""",[],m,pol,gaps=RO+NOSW+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5, most of them as pictures; not taken over.',notes=[NRND])
add('ROHM','rohm/2sb1644jfra','2013.03 Rev.A',dict(name='TO-263 (ROHM LPTS, SC-83)',body_mm=[10.1,9.0,4.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 outline names base left, emitter right, collector on the tab; body D, E, A2 middles p. 6 (9.80-10.40, 8.80-9.20, 4.30-4.70)',note='Pin 2 is cut off; the tab is the collector.'),'80 V 4 A PNP power transistor in D2PAK',f"""L 1 ceo 80 cbo 80 ebo 5 ic 4000 icm 6000 | single pulse, 100 ms
T 1 pw //30 tj -55 150
H 2 V5 1000:100//320
S 2 3000,300://1.5
B 2 3000,300://1.5
C 2 ob 10:/100/
ft_MHz|2|/12/|1|IE 500 mA, VCE 5 V, f 5 MHz
I 2 cbo 80://10000 ebo 4://10000
t_on_ns|2|/160/|1|{SW(2,200,40)}
W 2 typ - - 1000 600 | - | {SW(2,200,40)}""",[],'2SB1644JFRA','P',gaps=RO+'cib_pF: Not in the table.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5 on axes the reader cannot calibrate; not taken over.',notes=[NRND,'The part is sold in gain groups E (100 to 200) and F (160 to 320); the limits here span both.'])
add('ROHM','rohm/2sar293p','2013.04 Rev.B',mpt3(),'30 V 1 A low-saturation PNP transistor in SOT-89','L 1 ceo 30 cbo 30 ebo 6 ic 1000 icm 2000 | single pulse, 10 ms\nT 1 pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(1)+f"""
H 2 V2 100:270//680
S 2 500p,25:/.15/.35
C 2 ob 10:/7/
ft_MHz|2|/320/|1|IE 100 mA, VCE 2 V, f 100 MHz
I 2 cbo 30://100 ebo 6://100
t_on_ns|2|/60/|1|{SW(.5,25,5)}
W 2 typ - - 160 50 | - | {SW(.5,25,5)}""",[],'2SAR293P','P',gaps=RO+'cib_pF: Not in the table; a typical curve is drawn on p. 5 and not taken over.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5 on axes the reader cannot calibrate; not taken over.',notes=[NRND])

# ---- Central Semiconductor: central.aeminc.com
NODRAWN = 'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws no curves.\n'
PICS = f'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: {PIC}\n'
NOLAND = 'lands_mm: The sheet gives the outline only, no footprint.\n'
TOTALS = 'storage_time_ns fall_time_ns: The sheet gives the sums only: t_on_ns, t_off_ns.\n'
NOCAP = 'cib_pF: Not in the table.\n'
def rnd(case,dia,h,page,pins='EBC',**k):
    return dict(name=f'{case} (Central)',body_mm=[dia,dia,h],pins=dict(zip('1234',pins)),loc=f'p. {page} lead code and outline, middles of the diameter and of the height',note='Through-hole; the sheet gives no hole pattern.',**k)
CTO92 = dict(name='TO-92 (Central)',body_mm=[4.83,3.69,4.83],pins={'1':'E','2':'B','3':'C'},loc='p. 2 lead code and outline, middles of A (4.45-5.21), G (3.18-4.19) and B (4.32-5.33)',note='Through-hole; 1, 2, 3 from left to right seen on the flat side with the leads down.')
def cto220(page='2 and 3'):
    return dict(name='TO-220 (Central)',body_mm=[10.31,4.57,15.05],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},loc=f'p. {page} lead code and outline, middles of E (10.01-10.60), A (4.31-4.82) and I (14.23-15.87)',note='Through-hole; the sheet gives no hole pattern.')
C23 = dict(name='SOT-23 (Central)',body_mm=[2.92,1.3,1.0],pins={'1':'B','2':'E','3':'C'},loc='p. 2 lead code and outline, middles of E (2.80-3.05), H (1.19-1.40) and D (0.89-1.12)',note='The outline is drawn with pins 1 and 2 on the upper side.')
C23R3 = {**C23,'loc':C23['loc'].replace('0.89-1.12','0.89-1.09')}        # revision R3 of the outline
C89 = dict(name='SOT-89 (Central)',body_mm=[4.55,2.5,1.55],pins={'1':'E','2':'C','3':'B'},loc='p. 2 lead code and outline, middles of D (4.40-4.70), G (2.29-2.70) and A (1.40-1.70)',
    note='The numbers belong to the bottom view of the sheet: seen from above with the tab up the leads are, from left to right, 3 base, 2 collector, 1 emitter, as in other SOT-89 parts.')
def c223(page):
    return dict(name='SOT-223 (Central)',body_mm=[6.58,3.5,1.65],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.15,1.5,2.0],[2,0,3.15,1.5,2.0],[3,2.3,3.15,1.5,2.0],[4,0,-3.15,3.8,2.0]],note=TOP,
        loc=f'p. {page} mounting pad geometry: leads 1.5 x 2.0 mm, pitch 2.3, tab 3.8 x 2.0, rows 6.3 between centres; p. 2 lead code and outline, middles of G (6.30-6.85), I (3.30-3.70) and B (1.50-1.80)')
def cen(file,rev,package,what,table,parts,polarity='N',gaps='',figs=(),**k):
    if isinstance(parts,str):
        parts = {parts:{}}
    add('Central Semiconductor','central/'+file,rev,package,what,table,list(figs),parts,polarity,gaps,**k)
cen('2N2221','R2 (24-July 2013)',rnd('TO-18',5.58,4.83,2),'30 V 800 mA NPN switching transistor in a TO-18 metal can',"""L 1 ceo 30 cbo 60 ebo 5 ic 800
T 1 pd //.5 pc //1.2 ja //350 jc //146 tj -65 200
{H}
S 1 150,15://.4 500,50://1.6
B 1 150,15:.6//1.3 500,50://2.6
C 1 ob 10,.1://8 ib .5,.1://30
F 1 20,20,100:250//
I 1 cbo 50://10 ebo 3://10""",{'2N2221 (Central)':dict(H='H 2 V10 .1:20// 1:25// 10:35// 150*:40//120 150@1:20// 500:25//'),'2N2222 (Central)':dict(H='H 2 V10 .1:35// 1:50// 10:75// 150*:100//300 150@1:50// 500:40//')},gaps=NOSW+NODRAWN)
cen('2N3903','R3 (7-May 2021)',CTO92,'40 V 200 mA NPN switching transistor in TO-92',"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.625 ja //200 tj -65 150
{H}
S 1 10,1://.2 50,5://.3
B 1 10,1:.65//.85 50,5://.95
C 1 ob 5,.1://4 ib .5,.1://8
F 1 10,20,100:{f}//
icex_nA|1|//50|1|VCE 30 V, VEB 3 V
t_on_ns|1|//70|1|VCC 3 V, IC 10 mA, IB1 1 mA, VBE(off) 0.5 V
t_off_ns|1|//{off}|1|VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",{'2N3903 (Central)':dict(f=250,off=225,H='H 1 V1 .1:20// 1:35// 10*:50//200 50:30// 100:15//'),'2N3904 (Central)':dict(f=300,off=250,H='H 1 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//')},gaps=TOTALS+NODRAWN)
cen('2N4400','R2 (2-December 2014)',CTO92,'40 V 600 mA NPN switching transistor in TO-92',"""L 1 ceo 40 cbo 60 ebo 6 ic 600
T 1 pd //.625 tj -65 150
{H}
S 1 150,15://.4 500,50://.75
B 1 150,15:.75//.95 500,50://1.2
C 1 ob 5,.1://6.5 ib .5,.1://30
F 1 20,10,100:{f}//
icex_nA|1|//100|1|VCE 35 V, VEB 0.4 V
t_on_ns|1|//35|1|VCC 30 V, IC 150 mA, IB1 15 mA, VEB(off) 2 V
t_off_ns|1|//255|1|VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA""",{'2N4400 (Central)':dict(f=200,H='H 1 V1 1:20// 10:40// 150*:50//150 500@2:20//'),'2N4401 (Central)':dict(f=250,H='H 1 V1 .1:20// 1:40// 10:80// 150*:100//300 500@2:40//')},gaps=TOTALS+PICS+NOTHETA)
cen('2N3053','R2 (13-December 2013)',rnd('TO-39',8.96,6.35,2),'{ceo} V 700 mA NPN transistor in a TO-39 metal can',"""L 1 ceo {ceo} cbo {cbo} ebo 5 ic 700
T 1 pw //5 jc //35 tj -65 200
H 1 V10 150*:50//250 150@2.5:25//
S 1 150,15://{s}
B 1 150,15:{b}
O 1 V2.5 150://{o}
C 1 ob 10://15 ib .5://80
F 1 50,10,100:100//
I 1 ebo 4://250""",{'2N3053 (Central)':dict(ceo=40,cbo=60,s=1.4,b='//1.7',o=1.7),'2N3053A (Central)':dict(ceo=60,cbo=80,s=.3,b='.6//1.0',o=1.0)},gaps=NOSW+NODRAWN+'theta_ja_K_W: The sheet gives the resistance to the case only.')
T4 = """L 1 ceo {v} cbo {v} ebo 5 ic %s icm %s ib %s
T 1 pw //%s pa //2 %s tj -65 150
%s
S 1 %s
O 1 V4 %s
F 1 500,10,1:3//
iceo_nA|1|//%s|1e6|VCE {vi} V, base open, 25 C
iebo_nA|1|//1.0|1e6|VEB 5 V, 25 C
t_on_ns|1|/%s/|1000|%s
t_off_ns|1|/%s/|1000|%s"""
TIPV = lambda n:{f'{n}{s} (Central)':dict(v=v,vi=i) for s,v,i in (('',40,30),('A',60,30),('B',80,60),('C',100,60))}
NOCOB = 'cob_pF cib_pF: The sheet gives no capacitances.\n'
for n,rev,pol,on,off in (('TIP41','R1 (13-December 2010)','N',.6,1.0),('TIP42','R2 (22-July 2014)','P',.4,.7)):
    c = 'IC 6 A, IB1 = IB2 = 600 mA, RL 5 ohm'
    cen(n,rev,cto220(),'{v} V 6 A '+pol+('PN' if pol=='N' else 'NP')+' power transistor in TO-220',T4%(6000,10000,2000,65,'','H 1 V4 300:30// 3000*:15//75','6000,600://1.5','6000://2.0',.7,on,c,off,c),TIPV(n),pol,gaps=TOTALS+NODRAWN+NOCOB+NOTHETA)
for n,rev,pol,h in (('TIP31','R1 (24-January 2022)','N',60),('TIP32','R1 (12-June 2014)','P',50)):
    c = 'IC 1 A, IB1 = IB2 = 100 mA, RL 30 ohm'
    cen(n,rev,cto220(),'{v} V 3 A '+pol+('PN' if pol=='N' else 'NP')+' power transistor in TO-220',T4%(3000,5000,1000,40,'ja //62.5 jc //3.13',f'H 1 V4 1000*:25// 3000:10//{h}','3000,375://1.2','3000://1.8',.3,.3,c,1.0,c),TIPV(n),pol,gaps=TOTALS+NODRAWN+NOCOB)
cen('MJE13005','R1',cto220('2'),'400 V 4 A NPN high-voltage switching transistor in TO-220',"""L 1 ceo 400 ebo 9 ic 4000 icm 8000 ib 2000
vcev_max_V|1|//700|1|collector to emitter, base reverse biased by 1.5 V
T 1 pw //75 pa //2 ja //62.5 jc //1.67 tj -65 150
H 1 V5 1000:10//60 2000*:8//40
S 1 2000,500*://.6 1000,200://.5 4000,1000://1.0
B 1 1000,200://1.2 2000,500://1.6
F 2 500,10,1:4//
cob_pF|2|/130/|1|VCB 10 V, IE 0, 100 kHz
icex_nA|1|//1.0|1e6|VCE 700 V, VBE(off) 1.5 V, 25 C
iebo_nA|1|//1.0|1e6|VEB 9 V, 25 C
delay_time_ns|2|//0.1|1000|VCC 125 V, IC 2 A, IB1 = IB2 = 400 mA, resistive load
rise_time_ns|2|//0.7|1000|VCC 125 V, IC 2 A, IB1 = IB2 = 400 mA, resistive load
storage_time_ns|2|//4.0|1000|VCC 125 V, IC 2 A, IB1 = IB2 = 400 mA, resistive load
fall_time_ns|2|//0.9|1000|VCC 125 V, IC 2 A, IB1 = IB2 = 400 mA, resistive load""",'MJE13005 (Central)',gaps=NOCAP+NODRAWN+'vcbo_max_V: The sheet rates the collector against a reverse-biased base (vcev_max_V), not VCBO.')
cen('2N3055','R1 (26-July 2013)',dict(name='TO-3 (Central)',body_mm=[39.23,25.84,8.89],pins={'1':'B','2':'E','3':'C (case)'},loc='p. 2 lead code and outline, middles of A (38.50-39.96), M (25.00-26.67) and C (6.35-11.43)',note='Through-hole and screws; the sheet gives no hole pattern.'),'60 V 15 A {pol} power transistor in TO-3',"""L 1 ceo 60 cbo 100 ebo 7 ic 15000 ib 7000
T 1 pw //115 jc //1.52 tj -65 200
H 1 V4 4000*:20//70 10000:5//
S 1 4000,400://1.1 10000,3300://3.0
O 1 V4 4000://1.5
F 1 500,10,1:2.5//
iceo_nA|1|//0.7|1e6|VCE 30 V, base open, 25 C
iebo_nA|1|//5.0|1e6|VEB 7 V, 25 C""",{'2N3055 (Central)':dict(pol='NPN')},gaps=NOSW+NOCOB+NODRAWN+'theta_ja_K_W: The sheet gives the resistance to the case only.')
SHEETS.append({**SHEETS[-1],'parts':{'MJ2955 (Central)':dict(pol='PNP')},'polarity':'P'})
cen('2N3054','R3 (29-November 2022)',dict(name='TO-66 (Central)',body_mm=[31.5,17.5,7.5],pins={'1':'B','2':'E','3':'C (case)'},loc='p. 4 mechanical drawing, which names base and emitter and gives them no numbers; length and width from the hole distance F and the radii K and L',note='Through-hole and screws; the sheet gives no hole pattern.'),'55 V 4 A NPN power transistor in TO-66',"""L 1 ceo 55 cbo 90 ebo 7 ic 4000 ib 2000
T 1 pw //{pd} jc //{jc} tj -65 200
H 1 V4 500*:25//150 3000:5//
S 1 500,50://1.0 3000,1000://6.0
O 1 V4 500://1.7
F 1 200,10,1:3//
iceo_nA|1|//500|1000|VCE 30 V, base open, 25 C
iebo_nA|1|//1.0|1e6|VEB 7 V, 25 C""",{'2N3054 (Central)':dict(pd=25,jc=7),'2N3054A (Central)':dict(pd=75,jc=2.33)},gaps=NOSW+NOCOB+'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: Drawn on p. 3 as pictures, which the reader does not take.\ncob_vs_vcb: The sheet draws no capacitance.\ntheta_ja_K_W: The sheet gives the resistance to the case only.')
cen('2N4033','R2 (28-June 2022)',rnd('TO-39',8.96,6.35,2),'80 V 1 A PNP transistor in a TO-39 metal can',"""L 1 ceo 80 cbo 80 ebo 5 ic 1000
T 1 pd //1.25 pc //7 ja //140 jc //20 tj -65 200
H 1 V5 .1:75// 100*:100//300 500:70// 1000:25//
S 1 150,15://.15 500,50://.5
B 1 150,15://.9
O 1 V.5 500://1.1
C 1 ob 10://20
ft_MHz|1|100//400|1|IC 50 mA, VCE 10 V
I 1 cbo 60://50 ebo 5://10000
t_on_ns|1|//100|1|IC 500 mA, IB1 50 mA
W 1 max - - 350 50 | - | IC 500 mA, IB1 = IB2 = 50 mA""",'2N4033 (Central)','P',gaps=NOCAP+NODRAWN)
TO72 = rnd('TO-72',5.58,4.83,2,['E','B','C','case'])
cen('2N5179','R1 (8-May 2013)',TO72,'12 V 50 mA 900 MHz NPN radio-frequency transistor in a TO-72 metal can',"""L 1 ceo 12 cbo 20 ebo 2.5 ic 50
T 1 pd //.2 pc //.3 tj -65 200
theta_ja_K_W|1|//0.87|1000|junction to ambient, printed in C/mW
theta_jc_K_W|1|//0.58|1000|junction to case, printed in C/mW
H 1 V1 3:25//250
S 1 10,1://.4
B 1 10,1://1.0
C 1 ob 10://1.0
F 1 5,6,100:900//2000
I 1 cbo 15://20
noise_figure_dB|1|//4.5|1|IC 1.5 mA, VCE 6 V, 200 MHz, 50 ohm source""",'2N5179 (Central)',gaps=NOSW+NOCAP+NODRAWN)
cen('2N918','R1 (11-September 2012)',TO72,'15 V 50 mA 600 MHz NPN radio-frequency transistor in a TO-72 metal can',"""L 1 ceo 15 cbo 30 ebo 3 ic 50
T 1 pd //.2 pc //.3 ja //87.5 jc //58.3 tj -65 200
H 1 V1 3:20//
S 1 10,1://.4
B 1 10,1://1.0
C 1 ob 10://1.7 ib .5://2.0
F 1 4,10,100:600//
I 1 cbo 15://10""",'2N918 (Central)',gaps=NOSW+NODRAWN)
T2222 = """L 1 ceo 40 cbo 75 ebo 6 ic 600
H 1 V10 .1:35// 1:50// 10:75// 150*:100//300 150@1:50// 500:40//
S 1 150,15://.3 500,50://1.0
B 1 150,15:.6//1.2 500,50://2.0
C 1 ob 10://8 ib .5://25
F 1 20,20,100:300//
I 1 cbo 60://10 ebo 3://10
W 2 max 10 25 225 60 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE 0.5 V as printed | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
"""
cen('CXT2222A','R6 (23-February 2010)',C89,'40 V 600 mA NPN switching transistor in SOT-89',T2222+'T 1 pd //1.2 ja //104 tj -65 150','CXT2222A',gaps=NODRAWN+NOLAND,notes=['The file carries an end-of-life notice of 19 February 2025 for every part of this maker in SOT-89.'])
cen('CMPT2222A','R5 (1-February 2010)',C23R3,'40 V 600 mA NPN switching transistor in SOT-23',T2222+'T 1 pd //.35 ja //357 tj -65 150','CMPT2222A',gaps=NODRAWN+NOLAND)
cen('CMPT2907A','R6 (13-February 2020)',C23,'60 V 600 mA PNP switching transistor in SOT-23',"""L 1 ceo 60 cbo 60 ebo 5 ic 600
T 1 pd //.225 ja //556 tj -65 150
H 1 V10 .1:75// 1:100// 10:100// 150*:100//300 500:50//
S 1 150,15://.4 500,50://1.6
B 1 150,15://1.3 500,50://2.6
C 1 ob 10://8 ib 2://30
F 1 50,20,100:200//
I 1 cbo 50://10
W 2 max 10 40 80 30 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE 0.5 V as printed | VCC 6 V, IC 150 mA, IB1 = IB2 = 15 mA""",'CMPT2907A','P',gaps=NODRAWN+NOLAND)
cen('CMPT5401E','R2 (29-April 2022)',C23,'220 V 600 mA PNP high-voltage transistor in SOT-23',"""L 1 ceo 220 cbo 250 ebo 7 ic 600
T 1 pd //.35 ja //357 tj -65 150
H 1 V5 1:100// 10*:100//300 50:75// 150@10:25//
S 1 10,1://.1 50,5://.15
B 1 10,1://1 50,5://1
C 2 ob 10://6
F 2 10,10,100:100//300
I 1 cbo 120://50 ebo 3://50""",'CMPT5401E','P',gaps=NOSW+NOCAP+NODRAWN+NOLAND)
cen('CMPT491E','R4 (27-January 2010)',C23R3,'60 V 1 A low-saturation NPN transistor in SOT-23',"""L 1 ceo 60 cbo 80 ebo 5 ic 1000 icm 2000 ib 200
T 1 pd //.35 ja //357 tj -65 150
H 1 V5 1:200// 500*:200//600 1000:50// 2000:15//
S 1 500,50://.2 1000,100://.4
B 1 1000,100://1.1
O 1 V5 1000://1.0
C 1 ob 10://10
F 1 50,10,100:150//
I 1 cbo 60://100 ebo 4://100""",'CMPT491E',gaps=NOSW+NOCAP+NODRAWN+NOLAND)
cen('CMPT6427','R6 (1-February 2010)',C23R3,'40 V 500 mA NPN Darlington transistor in SOT-23',"""L 1 ceo 40 cbo 40 ebo 12 ic 500
T 1 pd //.35 ja //357 tj -65 150
H 1 V5 10:10000//100000 100*:20000//200000 500:14000//140000
S 1 50,.5*://1.2 500,.5://1.5
B 1 500,.5://2.0
O 1 V5 50://1.75
C 1 ob 10://7 ib .5://15
F 1 10,5,100:130//
I 1 cbo 30://50 ebo 10://50""",'CMPT6427',gaps=NOSW+NODRAWN+NOLAND)
cen('CZT5551','R8 (29-April 2022)',c223(4),'160 V 600 mA NPN high-voltage transistor in SOT-223',"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //2 ja //62.5 tj -65 150
H 1 V5 1:80// 10*:80//250 50:30//
S 1 10,1://.15 50,5://.2
B 1 10,1://1 50,5://1
C 1 ob 10://6 ib .5://20
F 1 10,10,100:100//300
I 1 cbo 120://50 ebo 4://50""",'CZT5551',gaps=NOSW+PICS)
cen('CZT5401','R8 (9-May 2019)',c223(3),'150 V 600 mA PNP high-voltage transistor in SOT-223',"""L 1 ceo 150 cbo 160 ebo 5 ic 600
T 1 pd //2 ja //62.5 tj -65 150
H 1 V5 1:50// 10*:60//240 50:50//
S 1 10,1://.2 50,5://.5
B 1 10,1://1 50,5://1
C 1 ob 10://6
F 1 10,10,100:100//300
I 1 cbo 120://50 ebo 3://50""",'CZT5401','P',gaps=NOSW+NOCAP+NODRAWN)
CU4 = 'FR-4 board, mounting pad copper 4 square inches'
cen('CZT853','R4 (10-May 2019)',c223(3),'100 V 6 A low-saturation NPN transistor in SOT-223',f"""L 1 ceo 100 cbo 200 ebo 6 ic 6000
T 1 pd //3 ja //41.7 tj -65 150 | {CU4}
H 1 V2 10:100// 2000*:100/200/300 4000:50/100/ 10000:20/30/
S 1 2000,100*:/.135/.17 100,5:/.022/.05 5000,500://.34
B 1 5000,500://1.25
C 1 ob 10:/38/
F 1 100,10,50:/190/
I 1 cbo 150://10 ebo 6://10""",'CZT853',gaps=NOSW+NOCAP+NODRAWN)
cen('CZT953','R7 (10-May 2019)',c223(4),'100 V 5 A low-saturation PNP transistor in SOT-223',f"""L 1 ceo 100 cbo 140 ebo 6 ic 5000
T 1 pd //3 ja //41.7 tj -65 150 | {CU4}
H 1 V1 10:100// 1000*:100/200/300 3000:50/70/ 4000:30/45/ 10000:/15/
S 1 2000,200*:/.17/.22 100,10:/.02/.05 1000,100:/.09/.12 4000,400:/.32/.42
B 1 4000,400:/1.0/1.2
C 1 ob 10:/45/
F 1 100,10,50:/150/
I 1 cbo 100://50 ebo 6://10""",'CZT953','P',gaps=NOSW+NOCAP+PICS)
cen('CZT955','R4 (10-May 2019)',c223(4),'140 V 4 A low-saturation PNP transistor in SOT-223',f"""L 1 ceo 140 cbo 180 ebo 7 ic 4000 icm 10000
T 1 pd //3 ja //41.7 tj -65 150 | {CU4}
H 1 V5 10:100/250/ 1000*:100/220/300 3000:35// 10000:/5/
S 1 1000,100*:/.085/.12 100,5:/.04/.06 500,50:/.055/.08 3000,300:/.21/.36
B 1 3000,300:/.96/1.04
O 1 V5 3000:/.83/.93
C 1 ob 10:/33/
F 1 100,10,50:/200/
I 1 cbo 150://20 ebo 6://10
t_on_ns|1|/25/|1|VCC 50 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|1|/410/|1|VCC 50 V, IC 1 A, IB1 = IB2 = 100 mA""",'CZT955','P',gaps=TOTALS+NOCAP+PICS)
cen('CZT3019','R8 (9-May 2019)',c223(3),'80 V 1 A NPN transistor in SOT-223',"""L 1 ceo 80 cbo 140 ebo 7 ic 1000 icm 1500
T 1 pd //2 ja //62.5 tj -65 150
H 1 V10 .1:50// 10:90// 150*:100//300 500:50// 1000:15//
S 1 150,15://.2 500,50://.5
B 1 150,15://1.1
C 1 ob 10://12 ib .5://60
F 1 50,10,20:100//400
I 1 cbo 90://10 ebo 5://10""",'CZT3019',gaps=NOSW+NODRAWN)
cen('CZT4033','R8 (28-June 2022)',c223(3),'80 V 1 A PNP transistor in SOT-223',"""L 1 ceo 80 cbo 80 ebo 5 ic 1000 icm 1500
T 1 pd //2 ja //62.5 tj -65 150
H 1 V5 .1:75// 100*:100//300 500:70// 1000:25//
S 1 150,15://.15 500,50://.5
B 1 150,15://.9 500,50://1.1
C 1 ob 10://20
F 1 50,10,1:100//
I 1 cbo 60://50 ebo 5://10""",'CZT4033','P',gaps=NOSW+NOCAP+NODRAWN)
cen('czt2955_3055','R6 (9-May 2019)',c223(3),'60 V 6 A {pol} power transistor in SOT-223',"""L 1 ceo 60 cbo 100 ebo 7 ic 6000 ib 3000
T 1 pd //2 ja //62.5 tj -65 150
H 1 V4 4000*:20//70 6000:5//
S 1 4000,400://1.1
O 1 V4 4000://1.5
F 1 500,10,1:2.5//
iceo_nA|1|//700|1000|VCE 30 V, base open, 25 C
iebo_nA|1|//5.0|1e6|VEB 7 V, 25 C""",{'CZT3055':dict(pol='NPN')},gaps=NOSW+NOCOB+NODRAWN)
SHEETS.append({**SHEETS[-1],'parts':{'CZT2955':dict(pol='PNP')},'polarity':'P'})
cen('CZT122_27','R6 (7-May 2019)',c223(3),'100 V 5 A {pol} Darlington power transistor in SOT-223',"""L 1 ceo 100 cbo 100 ebo 5 ic 5000 icm 8000 ib 120
T 1 pd //2 ja //62.5 tj -65 150
H 1 V3 500:1000// 3000*:1000//
S 1 3000,12://2 5000,20://4
O 1 V3 3000://2.5
C 1 ob 10://{c}
F 1 3000,4,1:4//
iceo_nA|1|//500|1000|VCE 50 V, base open, 25 C
icbo_nA|1|//200|1000|VCB 100 V, 25 C
iebo_nA|1|//2.0|1e6|VEB 5 V, 25 C""",{'CZT122':dict(pol='NPN',c=200)},gaps=NOSW+NOCAP+NODRAWN)
SHEETS.append({**SHEETS[-1],'parts':{'CZT127':dict(pol='PNP',c='300')},'polarity':'P'})
EOL89 = ['The file carries an end-of-life notice of 19 February 2025 for every part of this maker in SOT-89.']
cen('CMPT918','R5 (27-January 2010)',C23R3,'15 V 50 mA NPN radio-frequency transistor in SOT-23',"""L 1 ceo 15 cbo 30 ebo 3 ic 50
T 1 pd //.35 ja //357 tj -65 150
H 1 V1 3:20//
S 1 10,1://.4
B 1 10,1://1
C 1 ob 10://1.7 ib .5://2
F 1 4,10,100:600//
I 1 cbo 15://10
nf_60MHz_dB|1|//6.0|1|IC 1 mA, VCE 6 V, RS 50 ohm, f 60 MHz""",'CMPT918',gaps=NOSW+NODRAWN+NOLAND)
cen('CXT5551','R7 (29-April 2022)',C89,'160 V 600 mA NPN high-voltage transistor in SOT-89',"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //1.2 ja //104 tj -65 150
H 1 V5 1:80// 10*:80//250 50:30//
S 1 10,1://.15 50,5://.2
B 1 10,1://1 50,5://1
C 1 ob 10://6
F 1 10,10,100:100//300
I 1 cbo 120://50 ebo 4://50""",'CXT5551',gaps=NOSW+NOCAP+NODRAWN+NOLAND,notes=EOL89)
cen('CXT5401','R8 (12-December 2019)',C89,'150 V 600 mA PNP high-voltage transistor in SOT-89',"""L 1 ceo 150 cbo 160 ebo 5 ic 600
T 1 pd //1.2 ja //104 tj -65 150
H 1 V5 1:50// 10*:60//240 50:50//
S 1 10,1://.2 50,5://.5
B 1 10,1://1 50,5://1
C 1 ob 10://6
F 1 10,10,100:100//300
I 1 cbo 120://50 ebo 3://50""",'CXT5401','P',gaps=NOSW+NOCAP+PICS+NOLAND,notes=EOL89)
XTA = """L 1 ceo 300 cbo 300 ebo {e} ic 500
T 1 pd //1.2 ja //104 tj -65 150
H 1 V10 1:25// 10*:40// 30:{h}//
S 1 20,2://.5
B 1 20,2://.9
C 1 ob 20://{c}
F 1 10,20,100:50//
I 1 cbo 200://{i}
iebo_nA|1|//100|1|VEB {ve} V, 25 C"""
for n,p,pol,d in (('CXTA42','N','NPN',dict(e=6,h=40,c=3,i=100,ve=6)),('CXTA92','P','PNP',dict(e=5,h=25,c=6,i=250,ve=3))):
    cen('CXTA42','R7 (23-May 2011)',C89,f'300 V 500 mA {pol} high-voltage transistor in SOT-89',XTA,{n:d},p,gaps=NOSW+NOCAP+NODRAWN+NOLAND,notes=EOL89)
cen('CZT2222A','R7 (9-May 2019)',c223(3),'40 V 600 mA NPN switching transistor in SOT-223',T2222+'T 1 pd //2 ja //62.5 tj -65 150','CZT2222A',gaps=NODRAWN)
cen('CZT2907A','R7 (9-May 2019)',c223(3),'60 V 600 mA PNP switching transistor in SOT-223',"""L 1 ceo 60 cbo 60 ebo 5 ic 600
T 1 pd //2 ja //62.5 tj -65 150
H 1 V10 .1:75// 1:100// 10:100// 150*:100//300 500:50//
S 1 150,15://.4 500,50://1.6
B 1 150,15://1.3 500,50://2.6
C 2 ob 10://8 ib 2://30
F 2 50,20,100:200//
I 1 cbo 50://10
W 2 max 10 40 80 30 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE 0.5 V as printed | VCC 6 V, IC 150 mA, IB1 = IB2 = 15 mA""",'CZT2907A','P',gaps=NODRAWN)
C363 = dict(name='SOT-363 (Central)',body_mm=[2.0,1.25,.95],pins=dict(zip('123456',DUAL.split())),loc='p. 2 lead codes and outline, middles of E (1.80-2.20), J (1.10-1.40) and D (0.80-1.10)')
for n,p,pol,d in (('CMKT3904','N','NPN',dict(cb=60,e=6,s1=.2,s2=.3,h1=40,h2=70,f=300,c=4)),('CMKT3906','P','PNP',dict(cb=40,e=5,s1=.25,s2=.4,h1=60,h2=80,f=250,c=4.5))):
    cen('CMKT3904','R9 (15-September 2022)',C363,f'Two 40 V 200 mA {pol} switching transistors in SOT-363',"""L 1 ceo 40 cbo {cb} ebo {e} ic 200
pd_W|1|//350|.001|TA 25 C, the sheet does not say whether for one transistor or for the package
T 1 ja //357 tj -65 150
H 1 V1 .1:{h1}// 1:{h2}// 10*:100//300 50:60// 100:30//
S 1 10,1://{s1} 50,5://{s2}
B 1 10,1:.65//.85 50,5://.95
C 1 ob 5://{c} ib .5://12
F 1 10,20,100:{f}//
icev_nA|1|//50|1|VCE 30 V, VEB 3 V, 25 C
W 2 max 35 35 170 80 | VCC 3 V, IC 10 mA, IB1 1 mA, VBE 0.5 V as printed | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",{n:d},p,gaps=NODRAWN+NOLAND,notes=EACH)
cen('CMUT5551','R2 (29-April 2022)',dict(name='SOT-523 (Central)',body_mm=[1.6,.88,.68],pins={'1':'B','2':'E','3':'C'},lands_mm=[[1,-.5,.575,.4,.65],[2,.5,.575,.4,.65],[3,0,-.575,.4,.65]],loc='p. 3 mounting pad geometry: pads 0.4 x 0.65, 0.5 to each side of the middle, rows 1.15 apart; p. 2 lead code and outline, middles of E (1.50-1.70), H (0.78-0.98) and A (0.58-0.78)',note='The outline is a bottom view; seen from above with the collector on the upper side, 1 base is left and 2 emitter right. '+TOP),'160 V 600 mA NPN high-voltage transistor in SOT-523',"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.25 ja //500 tj -65 150
H 1 V5 1:80// 10*:80//250 50:30//
S 1 10,1://.15 50,5://.2
B 1 10,1://1 50,5://1
C 1 ob 10://6
F 1 10,10,100:100//300
I 1 cbo 120://50""",'CMUT5551',gaps=NOSW+NOCAP+NODRAWN)
T107 = """L 1 ceo {v} cbo {cb} ebo {e} ic 200
T 1 pd //.6 tj -65 200
theta_jc_K_W|1|//175|1|junction to case, as printed
H 1 V5 2:{h}
S 1 100,5*://.6 10,.5://.25
B 1 10,.5:/.7/.83 100,5:/1.0/1.05
O 1 V5 2:.55//.7 10://.77
C 2 ob 10://4.5
F 2 10,5,100:150//
I 1 cbo {i}://15
nf_1kHz_dB|2|//{nf}|1|IC 0.2 mA, VCE 5 V, Rg 2 k ohm, 200 Hz wide at 1 kHz"""
cen('BC107','R1 (16-August 2012)',rnd('TO-18',5.58,4.83,2),'{v} V 200 mA NPN small-signal transistor in TO-18',T107,
    {f'{n} (Central)':dict(zip('v cb e i nf h'.split(),(*{'7':(45,50,6,45,10),'8':(25,30,5,25,10),'9':(25,30,5,25,'4.0')}[n[4]],dict(A='110//220',B='200//450',C='420//800')[n[5]]))) for n in 'BC107A BC107B BC108B BC108C BC109B BC109C'.split()},
    gaps=NOSW+NOCAP+NODRAWN+NOLAND+'theta_ja_K_W: The sheet gives the resistance to the case only.\n')


# transistors with built-in resistors
IN = 'B (input, through R1)'
R1R2 = {'1':'E','2':IN,'3':'C'}
VI = """vi_off_V|{pg}|//{off}|1|VCE 5 V, IC 100 uA; the part is off at or below this
vi_on_V|{pg}|{on}//|1|VCE {onv} V, IC {onma} mA; the part is on at or above this"""
BIASED = """vebo_max_V: The base is not a pin; the reverse limit of the input is vi_rev_max_V.
vbe_on_V: The base is behind R1; the input voltages are vi_off_V and vi_on_V.
vbe_on_vs_ic: The base is behind R1; the input voltage against current is a figure of the sheet.
cob_pF cib_pF: The sheet gives no capacitances.
"""
WHOLE = 'hFE, the saturation voltage and the input voltages are those of the whole part, its resistors included.'


def rohm3(case,name,body,page):
    return dict(name=f'{case} (ROHM {name})',body_mm=body,pins=R1R2,loc=f'p. 1 inner circuit; p. {page} dimensions, middles of D and E, maximum of A',
        note='The sheet counts the leads clockwise: seen from above with the collector on the upper side, 2 (input) is left and 1 (emitter) right, so the base and emitter lie as in other makers\' parts of this case, under other numbers.')


ROHM3 = {'E':(rohm3('SOT-416','EMT3, SC-75A',[1.6,.8,.8],7),150),'UA':(rohm3('SOT-323','UMT3, SC-70',[2.0,1.25,1.0],9),200),'KA':(rohm3('SOT-346','SMT3, SC-59',[2.9,1.65,1.3],10),200)}


def rohmdig(code,revision,r1,ratio,vin,io,off,on,sat,ii,gi):
    """R1 min/typ/max k ohm; R2/R1 as printed; input forward, reverse; IO mA; VI(off); VI(on) V, at VO, at IO mA; VO(on) at IO, II mA; II max mA at 5 V; GI min at IO mA."""
    pnp = code[2]=='A'
    lo,typ,hi = r1.split('/')
    r2 = f"{float(typ)*float(ratio.split('/')[1]):.2g}".replace('46','47')       # 2.2 k ohm x 21 is sold as 47 k ohm
    kind = 'PNP' if pnp else 'NPN'
    add('ROHM',f'rohm/{code.lower()}ebtl-e',revision,None,f'50 V 100 mA {kind} transistor with built-in {typ} k ohm series and {r2} k ohm base-emitter resistor in '+'{case}',
        f"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|collector current of the built-in transistor
io_max_A|2|//{io}|.001|output current of the whole part
vi_fwd_max_V|2|//{vin[0]}|1|input, forward: across R1 and the base
vi_rev_max_V|2|//{vin[1]}|1|input, reverse: across R1 and R2 or the emitter junction
"""+'pd_W|2|//{pd}|.001|TA 25 C, each terminal on a reference land\n'+f"""T 2 tj - 150
hfe_ratio|2|{gi[0]}//|1|IC {gi[1]} mA, VCE 5 V
vce_sat_V|2|/100/300|.001|IC {sat[0]} mA, IB {sat[1]} mA into the input pin
"""+VI.format(pg=2,off=off,on=on[0],onv=on[1],onma=on[2])+f"""
ii_mA|2|//{ii}|{.001 if ii>=100 else 1}|input current, input 5 V
iceo_nA|2|//500|1|VCE 50 V, input at 0 V
r1_kohm|2|{r1}|1|built in, from the input pin to the base
r2_kohm|1|/{r2}/|1|built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio
r1_r2_ratio|2|{ratio}|inv|R1 divided by R2; the sheet prints R2/R1 {ratio.replace('/',', ')}
ft_MHz|2|/250/|1|IE 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor""",[],
        {code+k:dict(package=p,case=p['name'].split(' (')[0],pd=pd) for k,(p,pd) in ROHM3.items()},'P' if pnp else 'N',
        gaps=BIASED+RO+NOSW+'hfe_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC,notes=[WHOLE],family=f'ROHM digital transistors, {code}: R1 {typ} k ohm, R2 {r2} k ohm')


for args in (('DTC114E','20150827 Rev.003','7/10/13','0.8/1.0/1.2',(40,10),50,.5,('3.0',.3,10),(10,.5),880,(30,5)),
    ('DTA114E','20150527 Rev.004','7/10/13','0.8/1.0/1.2',(40,10),50,.5,('3.0',.3,10),(10,.5),880,(30,5)),
    ('DTC124E','20151008 Rev.002','15.4/22/28.6','0.8/1.0/1.2',(40,10),30,.5,('3.0',.2,5),(10,.5),360,(56,5)),
    ('DTA124E','20150929 Rev.002','15.4/22/28.6','0.8/1.0/1.2',(40,10),30,.5,('3.0',.2,5),(10,.5),360,(56,5)),
    ('DTC143E','20150311 Rev.003','3.29/4.7/6.11','0.8/1.0/1.2',(30,10),100,.5,('3.0',.3,20),(10,.5),1.8,(30,10)),
    ('DTA143E','20150311 Rev.004','3.29/4.7/6.11','0.8/1.0/1.2',(30,10),100,.5,('3.0',.3,20),(10,.5),1.8,(30,10)),
    ('DTC144E','20151008 Rev.002','32.9/47/61.1','0.8/1.0/1.2',(40,10),30,.5,('3.0',.3,2),(10,.5),180,(68,5)),
    ('DTA144E','20151001 Rev.002','32.9/47/61.1','0.8/1.0/1.2',(40,10),30,.5,('3.0',.3,2),(10,.5),180,(68,5)),
    ('DTC114Y','20151008 Rev.002','7/10/13','3.7/4.7/5.7',(40,6),70,.3,('1.4',.3,1),(5,.25),880,(68,5)),
    ('DTA114Y','20150929 Rev.002','7/10/13','3.7/4.7/5.7',(40,6),70,.3,('1.4',.3,1),(5,.25),880,(68,5)),
    ('DTC123J','20150311 Rev.002','1.54/2.2/2.86','17/21/26',(12,5),100,.5,('1.1',.3,5),(5,.25),3.6,(80,10)),
    ('DTA123J','20150311 Rev.002','1.54/2.2/2.86','17/21/26',(12,5),100,.5,('1.1',.3,5),(5,.25),3.6,(80,10)),
    ('DTC113Z','20170609 Rev.001','0.7/1.0/1.3','8/10/12',(10,5),100,.3,('3.0',.3,20),(10,.5),7.2,(33,5)),
    ('DTA143Z','20150929 Rev.002','3.29/4.7/6.11','8/10/12',(30,5),100,.5,('1.3',.3,5),(5,.25),1.8,(80,10))):
    rohmdig(*args)


# Nexperia, sheets as served by LCSC. The axes are written with raised exponents, so their ends are given here from the page.
def n23(outline,land,what='B E C'):
    return sot23('SOT-23 (Nexperia SOT23, TO-236AB)',[2.9,1.3,1.1],(.6,.7),2.0,1.9,f'p. {land} reflow footprint: solder lands 0.6 x 0.7, columns 1.9 and rows 2.0 apart; p. {outline} outline (body middles, height maximum); p. 2 pinning',what.split())


FN = 'FR-4 board, single-sided copper, standard footprint'
def dec(a,b):
    return loose(10.**a,10.**b)
def nfig(what,num,page,place,at_v,up,x=(-1,3),temps=None,at=2,**k):
    """up: (0, top) linear, ('flat', 0, top) the same printed with signs, or ('log', a, b) decades; x likewise with 'lin' for a linear axis; the three temperatures as Nexperia orders them, from the top."""
    temps = temps or ('150 . -55' if what in ('hfe','vces') else '-55 . 150')
    return G(what,page,place,at_v,temps,at,(flat(*x[1:]) if x[0]=='lin' else dec(*x),dec(*up[1:]) if up[0]=='log' else flat(*up[1:]) if up[0]=='flat' else lin(*up)),**{'strokes':.5,'label':f'Fig. {num}',**k})


NOCURVE = 'cob_vs_vcb: The sheet draws no capacitance curve.\n'
def nx(code,revision,package,what,table,parts,polarity='N',figs=(),gaps='',**k):
    add('Nexperia','lcsc/'+code,revision,package,what,table,list(figs),parts,polarity,NOCURVE+gaps,**k)


nx('C131672','1 January 2023',n23(9,10),'50 V 2 A low-saturation NPN transistor in SOT-23',f"""L 3 ceo 50 cbo 50 ebo 5 ic 2000 icm 5000 ib 500 | single pulse, 1 ms or less
T 3 pd //.3 tj - 150 | {FN}
T 4 ja //417 | {FN}
pd_1cm2_W|3|//480|.001|TA 25 C, FR-4 board, single-sided copper, collector pad 1 cm2
theta_ja_1cm2_K_W|4|//260|1|junction to ambient, FR-4 board, single-sided copper, collector pad 1 cm2
pd_6cm2_W|3|//540|.001|TA 25 C, FR-4 board, single-sided copper, collector pad 6 cm2
theta_ja_6cm2_K_W|4|//230|1|junction to ambient, FR-4 board, single-sided copper, collector pad 6 cm2
H 5 V2 100p:300// 500p:300// 1000p*:300// 2000p:200// 3000p:100//
S 5 2000p,200*://.26 500,50://.08 1000,50://.16 2000p,100://.28 3000p,300://.37
r_ce_sat_ohm|5|/100/130|.001|IC 2 A, IB 200 mA, pulsed
B 5 2000p,100://1.1 3000p,300://1.2
O 5 V2 1000p://1.2
F 5 100,5,100:100//
C 5 ob 10://25
I 5 cbo 50://100 ebo 5://100""",'PBSS4350T',figs=[nfig('hfe',2,6,1,2,(0,1000),(-1,4)),nfig('vbeon',3,6,2,2,(0,1200),(-1,4),y=.001),nfig('vbes',4,6,3,10,(100,1300),(-1,4),y=.001),nfig('vces',6,7,1,10,('log',0,3),(-1,4),y=.001)],gaps=NOSW+NOCAP)


T8X7 = f"""L 3 ceo 45 cbo 50 ebo 5 ic 500 icm 1000 | single pulse, 1 ms or less
T 3 pd //.25 tj - 150 | {FN}
T 4 ja //500 | {FN}
pd_1cm2_W|3|//345|.001|TA 25 C, FR-4 board, single-sided copper, collector pad 1 cm2
theta_ja_1cm2_K_W|4|//362|1|junction to ambient, FR-4 board, single-sided copper, collector pad 1 cm2
H 5 V1 100p*:{{h}} 500p:40//
S 5 500p,50://.7
O 5 V1 500p://1.2
F 5 10,5,100:{{f}}//
C 5 ob 10:/{{c}}/
I 5 cbo 20://100 ebo 5://100"""
def g8x7(page,n,top,sat):
    return dict(figs=[nfig('hfe',n,page,1,1,(0,top)),nfig('vbes',n+1,page,2,10,('log',-1,1))]+([nfig('vces',n+2,page,3,10,('log',*sat))] if sat else []))
RUN = 'vce_sat_vs_ic: Two of the three temperatures of the figure run together; not taken over.\n'
VBS = 'vbe_on_vs_ic: The sheet draws the base voltage in saturation only (vbe_sat_vs_ic).\n'
nx('C52801','Rev. 8, 1 July 2022',n23(9,10),'45 V 500 mA NPN general-purpose transistor in SOT-23',T8X7,{
    'BC817-16 (Nexperia)':dict(h='100//250',f=100,c=3,**g8x7(6,4,400,()),gaps=RUN),'BC817-25 (Nexperia)':dict(h='160//400',f=100,c=3,**g8x7(7,8,600,()),gaps=RUN),'BC817-40 (Nexperia)':dict(h='250//600',f=100,c=3,**g8x7(8,12,800,()),gaps=RUN)},gaps=NOSW+NOCAP+VBS)
nx('C57316','Rev. 8, 1 July 2022',n23(9,10),'45 V 500 mA PNP general-purpose transistor in SOT-23',T8X7,{
    'BC807-16 (Nexperia)':dict(h='100//250',f=80,c=5,**g8x7(6,4,300,(-2,0))),'BC807-25 (Nexperia)':dict(h='160//400',f=80,c=5,**g8x7(7,8,600,(-3,0))),'BC807-40 (Nexperia)':dict(h='250//600',f=80,c=5,**g8x7(8,12,800,(-3,0)))},'P',gaps=NOSW+NOCAP+VBS)
nx('C179417','16 February 2024',n23(6,7),'40 V 200 mA NPN switching transistor in SOT-23',f"""L 2 ceo 40 cbo 60 ebo 6 ic 200 icm 200 | single pulse, 1 ms or less
T 2 pd //.25 tj - 150 | {FN}
T 2 ja //500 | {FN}
H 3 V1 .1p:60// 1p:80// 10p*:100//300 50p:60// 100p:30//
S 3 10,1://.2 50,5://.3
B 3 10,1:.65//.85 50,5://.95
C 3 ob 5://4 ib .5://8
F 3 10,20,100:300//
I 3 cbo 30://50 ebo 6://50
W 3 max 35 35 200 50 | IC 10 mA, IB on 1 mA, off -1 mA | IC 10 mA, IB on 1 mA, off -1 mA
nf_dB|3|//5|1|IC 0.1 mA, VCE 5 V, RS 1 k ohm, 10 Hz to 15.7 kHz""",'PMBT3904',figs=[nfig('hfe',1,4,1,1,(0,500)),nfig('vbeon',3,4,3,1,(200,1200),y=.001),nfig('vbes',4,4,4,10,(200,1200),y=.001),nfig('vces',5,5,1,10,('log',1,3),y=.001)])
nx('C8669','5 June 2018',n23(5,6),'40 V 100 mA PNP general-purpose transistor in SOT-23',f"""L 2 ceo 40 cbo 40 ebo 5 ic 100 icm 200
T 2 pd //.25 tj - 150
T 2 ja //500 | FR-4 board
H 3 V1 .1:60// 1:80// 10*:100//300 50p:60// 100p:30//
S 3 10,1://.25 50p,5://.4
B 3 10,1://.85 50p,5://.95
C 3 ob 5,100://4.5 ib .5,100://12
F 3 10,20,100:150//
I 3 cbo 30://50 ebo 5://50
W 3 max 50 50 600 100 | IC 10 mA, IB on 1 mA, off -1 mA | IC 10 mA, IB on 1 mA, off -1 mA
nf_dB|3|//4|1|IC 0.1 mA, VCE 5 V, RS 1 k ohm, 10 Hz to 15.7 kHz""",'PMBS3906','P',figs=[nfig('hfe',1,4,1,5,(0,300),temps='.')],gaps='vce_sat_vs_ic vbe_on_vs_ic: The sheet draws the current gain only.')
nx('C87062','Rev. 12, 1 July 2022',n23(7,8),'65 V 100 mA NPN general-purpose transistor in SOT-23',f"""L 3 ceo 65 cbo 80 ebo 6 ic 100 icm 200 | single pulse, 1 ms or less
T 3 pd //.25 tj - 150 | {FN}
T 3 ja //500 | {FN}
H 4 V5 2:{{h}} .01:/{{l}}/
S 4 10,.5:/.09/.2 100p,5:/.2/.4
B 4 10,.5:/.76/ 100,5:/.9/
O 4 V5 2:.58/.66/.7 10://.77
F 4 10,5,100:100//
C 4 ob 10:/2/3 ib .5:/11/
I 4 cbo 30://15 ebo 5://100
nf_1kHz_dB|4|/2/10|1|IC 200 uA, VCE 5 V, RS 2 k ohm, 200 Hz wide at 1 kHz""",{'BC846A (Nexperia)':dict(h='110/180/220',l=180,figs=[nfig('hfe',2,5,1,5,(0,400)),nfig('vbeon',3,5,2,5,(0,1200),y=.001),nfig('vces',4,5,3,20,('log',1,3),y=.001),nfig('vbes',5,5,4,10,(0,1200),y=.001)]),
    'BC846B (Nexperia)':dict(h='200/290/450',l=290,figs=[nfig('hfe',6,6,1,5,(0,600)),nfig('vbeon',7,6,2,5,(0,1200),(-2,3),y=.001),nfig('vces',8,6,3,20,('log',1,4),y=.001),nfig('vbes',9,6,4,10,(0,1200),y=.001)])},gaps=NOSW)
NLAND89 = 'lands_mm: The collector land of the sheet is one polygon of lead and tab; not taken over as rectangles.\n'
nx('C133632','22 January 2004',sot23('SOT-23 (Nexperia SOT23, TO-236AB)',[2.9,1.3,1.0],(0,0),0,0,'p. 6 outline (middles); p. 3 pinning'),'15 V 200 mA NPN fast switching transistor in SOT-23',"""L 3 ceo 15 cbo 40 ebo 5 ic 200 icm 300
T 3 pd //.25 tj - 150 | FR-4 board
T 4 ja //500 | FR-4 board
H 4 V1 10:40//120 100@2:20//
S 4 10,1://.25
B 4 10,1:.7//.85
C 4 ob 5://4
F 4 10,10,100:500//
I 4 cbo 20://400 ebo 4://100
t_on_ns|4|//10|1|IC 10 mA, IB on 3 mA, off -1.5 mA
t_off_ns|4|//20|1|IC 10 mA, IB on 3 mA, off -1.5 mA
W 4 max 4 6 10 10 | IC 10 mA, IB on 3 mA, off -1.5 mA""",'PMBT2369',gaps=NODRAWN+NOCAP+NOLAND)
SHEETS[-1]['package'].pop('lands_mm')
SHEETS[-1]['package']['note'] = 'Pins 1 and 2 on the lower side, 3 above.'
def N223(land,outline):
    return dict(name='SOT-223 (Nexperia SOT223, SC-73)',body_mm=[6.5,3.5,1.65],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.05,1.3,1.3],[2,0,3.05,1.3,1.3],[3,2.3,3.05,1.3,1.3],[4,0,-3.05,3.6,1.3]],note=TOP,
    loc=f'p. {land} reflow footprint: solder lands 1.3 x 1.3, pitch 2.3, tab 3.6 x 1.3, rows 6.1 apart; p. {outline} outline, middles of D (6.3-6.7), E (3.3-3.7) and A (1.5-1.8); p. 2 pinning')


nx('C49693','26 June 2018',N223(8,7),'50 V 3 A low-saturation NPN transistor in SOT-223',f"""L 3 ceo 50 cbo 60 ebo 6 ic 3000 icm 5000 | single pulse, 1 ms or less
T 3 pd //1.35 tj - 150 | FR-4 board, single-sided copper, collector pad 1 cm2
T 3 ja //92 | FR-4 board, single-sided copper, collector pad 1 cm2
pd_6cm2_W|3|//2|1|TA 25 C, FR-4 board, single-sided copper, collector pad 6 cm2
theta_ja_6cm2_K_W|3|//62.5|1|junction to ambient, FR-4 board, single-sided copper, collector pad 6 cm2
H 4 V2 500p*:200// 1000p:200// 2000p:100//
S 4 2000p,200*://.29 500p,50://.09 1000p,50://.17
B 4 2000p,200://1.2
O 4 V2 1000p://1.1
F 4 100,5,100:100//
C 4 ob 10://30
I 4 cbo 50://100 ebo 5://100""",'PBSS4350Z',figs=[nfig('hfe',1,5,1,2,(0,600),(-1,4)),nfig('vbeon',2,5,2,2,(0,1.2),(-1,4)),nfig('vces',3,5,3,20,('log',0,3),(-1,4),y=.001)],gaps=NOSW+NOCAP)
M89 = dict(name='SOT-89 (Nexperia SOT89, SC-62)',body_mm=[4.5,2.5,1.5],pins={'1':'E','2':'C','3':'B'},note='The numbers of the outline drawing belong to the underside: seen from above with the tab up the leads are, from left to right, 3 base, 2 collector, 1 emitter (simplified outline of the pinning table).')
P3 = """pd_1cm2_W|{pp}|//0.95|1|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|{pt}|//{r1}|1|junction to ambient, FR-4 board, collector pad 1 cm2
pd_6cm2_W|{pp}|//1.35|1|TA 25 C, FR-4 board, collector pad 6 cm2
theta_ja_6cm2_K_W|{pt}|//93|1|junction to ambient, FR-4 board, collector pad 6 cm2
"""
nx('C100026','Rev. 13, 25 October 2023',{**M89,'loc':'p. 8 outline (middles); p. 2 pinning'},'80 V 1 A NPN medium-power transistor in SOT-89',f"""L 3 ceo 80 cbo 100 ebo 5 ic 1000 icm 2000 ib 300 | single pulse, 1 ms or less
T 3 pd //.5 tj - 150 | {FN}
T 4 ja //250 js //16 | {FN}
"""+P3.format(pp=3,pt=4,r1=132)+"""H 6 V2 5p:63// 150*:{h} 500:40//
S 6 500p,50://.5
O 6 V2 500p://1
F 6 50,5,100:100/180/
C 6 ob 10:/6/
I 6 cbo 30://100 ebo 5://100""",{'BCX56-10 (Nexperia)':dict(h='63//160'),'BCX56-16 (Nexperia)':dict(h='100//250')},figs=[],gaps=NOSW+NOCAP+NLAND89+'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: The figures of p. 7 do not say which gain group they show; not taken over.')
nx('C47787','Rev. 9, 19 October 2011',None,'80 V 1 A PNP medium-power transistor in {case}',"""L 4 ceo 80 cbo 100 ebo 5 ic 1000 icm 2000 ib 300 | single pulse, 1 ms or less
T 4 tj - 150
"""+f"pd_W|4|//{{pd}}|1|TA 25 C, {FN}\ntheta_ja_K_W|6|//{{ja}}|1|junction to ambient, {FN}\ntheta_js_K_W|6|//16|1|junction to solder point\n"+P3.format(pp=4,pt=6,r1='{r1}').replace('0.95','{p1}')+"""H 12 V2 5:63// 150*:{h} 500p:40//
S 12 500p,50://.5
O 12 V2 500p://1
F 12 50,5,100:/145/
C 12 ob 10:/15/
I 12 cbo 30://100 ebo 5://100""",{f'{t}-{g} (Nexperia)':dict(c,h=h) for g,h in (('10','63//160'),('16','100//250')) for t,c in (
    ('BCX53',dict(case='SOT-89',pd='0.50',ja=250,r1=132,p1=0.95,package={**M89,'loc':'p. 14 outline Fig 20 (middles); p. 2 pinning'},gaps=NLAND89)),
    ('BCP53',dict(case='SOT-223',pd=.65,ja=192,r1=125,p1='1.00',package=N223(16,14))))},'P',gaps=NOSW+NOCAP+'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: The figures of p. 13 do not say which gain group they show; not taken over.')


def ndig(code,revision,types,pnp,r1,vin,ic,hfe,sat,off,on,iceo,iebo,cob,ft,pages,figs,r2=None,ratio='0.8/1/1.2',vrev=10,at='10,.5',notes=(),vebo=None):
    """types: {type: (package, pd W, junction to ambient)}. on: (min, typ, IC mA). iebo in uA. pages: ratings, thermal, table."""
    lo,typ,hi = r1.split('/')
    a,b,c = pages
    r2 = r2 or typ
    nx(code,revision,None,f"50 V 100 mA {'PNP' if pnp else 'NPN'} transistor with built-in {typ} k ohm series and {r2} k ohm base-emitter resistor in "+'{case}',f"""L {a} ceo 50 cbo 50 ic {ic}
vebo_max_V|{a}|//{vebo or vrev}|1|emitter to input pin, collector open
vi_fwd_max_V|{a}|//{vin}|1|input, forward: across R1 and the base
vi_rev_max_V|{a}|//{vrev}|1|input, reverse: across R1 and R2 or the emitter junction
"""+f"pd_W|{a}|//{{pd}}|.001|TA 25 C, {FN}\ntheta_ja_K_W|{b}|//{{ja}}|1|junction to ambient, {FN}\n"+f"""T {a} tj - 150
H {c} V5 {hfe[1]}:{hfe[0]}//
S {c} {at}://{sat}
vi_off_V|{c}|//{off[0]}|1|VCE 5 V, IC 100 uA; the part is off at or below this
vi_off_typ_V|{c}|/{off[1]}/|1|VCE 5 V, IC 100 uA
vi_on_V|{c}|{on[0]}//|1|VCE 0.3 V, IC {on[2]} mA; the part is on at or above this
vi_on_typ_V|{c}|/{on[1]}/|1|VCE 0.3 V, IC {on[2]} mA
I {c} cbo 50://100
iceo_nA|{c}|//{iceo[0]}|{iceo[1]}|VCE 30 V, input open
iebo_mA|{c}|//{iebo}|.001|VEB 5 V, collector open
r1_kohm|{c}|{r1}|1|built in, from the input pin to the base
r2_kohm|{a-2}|/{r2}/|1|built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio
r1_r2_ratio|{c}|{ratio}|inv|R1 divided by R2; the sheet prints R2/R1 {ratio.replace('/',', ')}
C {c} ob 10://{cob}
F {c} 10,5,100:/{ft}/""",{t:dict(package=p,case=p['name'].split(' (')[0],pd=round(pd*1000),ja=ja) for t,(p,pd,ja) in types.items()},'P' if pnp else 'N',figs,
        gaps=NOSW+NOCAP+BIASED.replace('a figure of the sheet','vi_on_vs_ic'),notes=[WHOLE,'fT is that of the built-in transistor.',*notes],family=f"Nexperia resistor-equipped transistors, {'/'.join(types)}: R1 {typ} k ohm, R2 {r2} k ohm")


def ncase(name,body,pad,rows,pitch,outline,land,pin):
    return sot23(name,body,pad,rows,pitch,f'p. {land} reflow footprint: solder lands {pad[0]} x {pad[1]}, columns {pitch} and rows {rows} apart; p. {outline} outline (body middles, height maximum); p. {pin} pinning',['B (input, through R1)','E','C'])
def n3case(o,l,pin=2,e=0):
    return {'E':(ncase('SOT-416 (Nexperia SOT416, SC-75)',[1.6,.8,.95],(.5,.6),1.3,1.0,o,l-e,pin),.15,830),'T':(ncase('SOT-23 (Nexperia SOT23, TO-236AB)',[2.9,1.3,1.1],(.6,.7),2.0,1.9,o,l+1,pin),.25,500),'U':(ncase('SOT-323 (Nexperia SOT323, SC-70)',[2.0,1.25,1.1],(.6,.55),1.85,1.3,o,l+2,pin),.2,625)}
def ndfigs(hfe,vces,vion,cob,ft,fmin=(0,3),x0=0,top=3,ftop=(1,3),at=10):
    f = lambda what,p,v,y,x,t,**k:nfig(what,p[0],p[1],p[2],v,y,x,t,**k)
    return [f('hfe',hfe,5,('log',*fmin),(-1,2),'100 . -40',at=at),f('vces',vces,20,('log',-2,0),(x0,2),'100 . -40',at=10),f('vion',vion,.3,('log',-1,1),(-1,2),'-40 . 100')]+([f('cap',cob,'1 MHz',(0,top),('lin',0,50),'cob_vs_vcb',at=10)] if cob else [])+([f('ft',ft,5,('log',*ftop),(-1,2),'ft_vs_ic',at=10)] if ft else [])


ndig('C75554','1 July 2022',{'PDTC114ET':(ncase('SOT-23 (Nexperia SOT23, TO-236AB)',[2.9,1.3,1.1],(.6,.7),2.0,1.9,9,10,2),.25,500)},False,'7/10/13',40,100,(30,5),.1,(.8,1.1),(2.5,1.8,10),(100,1),400,2.5,230,(3,4,5),ndfigs((3,5,2),(5,6,1),(6,6,2),(8,6,4),(9,7,1)))
for code,rev,name,pnp,r1,vin,hfe,off,on,iebo,cob,ft,k in (('C75551','Rev. 10, 21 December 2011','PDTA114E',True,'7/10/13',40,(30,5),(.8,1.1),(2.5,1.8,10),400,3,180,dict(top=6)),
    ('C75555','Rev. 10, 8 December 2011','PDTC143E',False,'3.3/4.7/6.1',30,(30,10),(.5,1.1),(2.5,1.9,20),900,2.5,230,{}),
    ('C168868','Rev. 9, 15 November 2011','PDTC144E',False,'33/47/61',40,(80,5),(.8,1.2),(3,1.6,2),90,2.5,230,dict(x0=-1,top=2))):
    ndig(code,rev,{name+s:v for s,v in n3case(10,11).items()},pnp,r1,vin,100,hfe,.15,off,on,(1,1000),iebo,cob,ft,(3,4,7),ndfigs((6,8,0),(7,8,1),(8,8,2),(10,9,0),(11,9,1),**k))


NL666 = 'lands_mm: The sheet dimensions the two middle lands of the footprint without saying where they lie; not taken over.\n'
def n666(o,pins):
    return dict(name='SOT-666 (Nexperia SOT666)',body_mm=[1.6,1.2,.6],pins=dict(zip('123456',pins.split())),loc=f'p. {o} outline (body middles, height maximum); pinning table',note='Pins 1 to 3 from left to right on the lower side, 4 to 6 back along the upper.')
def n363(o,l,pins):
    return dict(name='SOT-363 (Nexperia SOT363, SC-88)',body_mm=[2.0,1.25,1.1],pins=dict(zip('123456',pins.split())),lands_mm=[[n,(i-1)*.75,s*.9,.4 if i==1 else .6,.6] for n,i,s in ((1,0,1),(2,1,1),(3,2,1),(4,2,-1),(5,1,-1),(6,0,-1))],note=TOP,
        loc=f'p. {l} reflow footprint: solder lands 0.6 x 0.6, the middle ones 0.4 x 0.6, outer columns 1.5 and rows 1.8 apart; p. {o} outline (body middles, height maximum); pinning table')
def nmatch(code,rev,parts,pnp,lim,f5,cob_top,tab,sat=None,**k):
    a,b,c,d,e = tab
    nx(code,rev,None,f"Matched pair of 45 V 100 mA {'PNP' if pnp else 'NPN'} transistors in "+'{case}',f"""L {a} ceo 45 cbo 50 ebo {lim['e']} ic 100 icm 200 | single pulse, 1 ms or less
pd_W|{a}|//{{pd}}|.001|per transistor, TA 25 C, {FN}
pd_package_W|{a}|//{{pp}}|.001|package, TA 25 C, {FN}
T {a} tj - 150
theta_ja_K_W|{b}|//{{ja}}|1|per transistor, junction to ambient, {FN}
theta_ja_package_K_W|{c}|//{{jp}}|1|package, junction to ambient, {FN}
H {c} V5 2:200/290/450 .01:/250/
S {c} 10,.5:/.05/.2 100,5:/.2/.4
B {c} 10,.5:/.76/ 100,5:/{lim['bs']}/
O {d} V5 2:{lim['be']} 10://{lim['be10']}
F {e} 10,5,100:100/{lim['f']}/
C {d} ob 10://{lim['c']} ib .5:/{lim['ce']}/
I {c} cbo 30://15 ebo 5://100
hfe_match_ratio|{e}|{lim['m']}/1/|1|smaller over larger gain of the two, IC 2 mA, VCE 5 V
vbe_match_mV|{e}|//2|1|larger minus smaller VBE of the two, IC 2 mA, VCE 5 V
nf_1kHz_dB|{e}|/{lim['nf']}/|1|IC 0.2 mA, VCE 5 V, RS 2 k ohm, 200 Hz wide at 1 kHz""",parts,'P' if pnp else 'N',
        [nfig('hfe',2,f5,2,5,(0,600),(-2,3),'100 . -55'),nfig('vbes',3,f5,3,20,('flat',.1,1.3),temps='-55 . 100'),nfig('vces',4,f5,4,20,('log',-2,1),temps='100 . -55',**({'guide':sat} if sat else {})),nfig('vbeon',5,f5+1,1,5,('flat',.4,1),temps='.'),nfig('ft',6,f5+1,2,5,('log',1,3),(0,2),'ft_vs_ic'),
         nfig('cap',7,f5+1,3,'1 MHz',(0,cob_top),('lin',0,10),'cob_vs_vcb'),nfig('cap',8,f5+1,4,'1 MHz',(5,15),('lin',0,6),'cib_vs_veb')],gaps=NOSW,notes=EACH,**k)


nmatch('C458177','Rev. 06, 28 August 2009',{'BCM857BV':dict(case='SOT-666',pd=200,pp=300,ja=625,jp=416,package=n666(9,DUAL),gaps=NL666),'BCM857BS (Nexperia)':dict(case='SOT-363',pd=200,pp=300,ja=625,jp=416,package=n363(9,11,DUAL)),
    'BCM857DS':dict(case='SOT-457',pd=250,pp=380,ja=500,jp=328,package=six('SOT-457 (Nexperia SOT457, SC-74)',[2.9,1.5,1.1],(.55,.8),2.4,.95,'p. 12 reflow footprint: solder lands 3.20 over all with 1.60 between the rows, 0.55 wide, pitch 0.95; p. 9 outline (body middles, height maximum); p. 3 pinning',DUAL))},
    True,dict(e=5,bs=.92,be='.6/.65/.7',be10=.76,f=175,c=2.2,ce=10,m=.9,nf=3.1),7,8,(4,4,5,5,6),sat=dict(
        vce_sat_vs_ic_100C=[(.1,.0416),(1,.0432),(4,.051),(10,.0648),(30,.1015),(60,.152),(80,.188),(100,.229),(120,.28),(150,.399),(170,.54),(200,.873)],
        vce_sat_vs_ic=[(.1,.0348),(1,.0355),(4,.0414),(10,.0523),(30,.0838),(60,.128),(80,.161),(100,.1992),(120,.2485),(150,.369),(170,.502),(200,.793)],
        vce_sat_vs_ic_m55C=[(.1,.0275),(1,.0281),(4,.0327),(10,.0419),(30,.0704),(60,.1155),(80,.153),(100,.2047),(120,.2884),(150,.532),(170,.826),(200,1.57)]))
PMPIN = 'B1 B2 C2 E2 E1 C1'
for code,n,m in (('C461159','PMP4501',.95),('C552999','PMP4201',.98)):
    nmatch(code,'Rev. 04, 28 August 2009',{n+'V':dict(case='SOT-666',pd=200,pp=300,ja=625,jp=416,package=n666(8,PMPIN),gaps=NL666),n+'Y':dict(case='SOT-363',pd=200,pp=300,ja=625,jp=416,package=n363(8,11,PMPIN))},
        False,dict(e=6,bs=.91,be='.61/.66/.71',be10=.77,f=250,c=1.5,ce=11,m=m,nf=3.3),6,5,(3,4,4,5,5))
ndig('C135827','1 October 2022',{'PUMH11':(n363(7,8,DUAL.replace('B1','B1 (input, through R1)'.replace(' ','_')).replace('B2','B2 (input, through R1)'.replace(' ','_'))),.2,625)},False,'7/10/13',40,100,(30,5),.15,(.8,1.1),(2.5,1.8,10),(1,1000),400,2.5,230,(3,4,5),ndfigs((3,5,2),(4,5,3),(5,6,1),(7,6,3),(8,6,4)))
_s = SHEETS[-1]
_s['package'] = None
for _p in _s['parts'].values():
    _p['package']['pins'] = {k:v.replace('_',' ') for k,v in _p['package']['pins'].items()}
_s['what'] = 'Two '+_s['what'].replace('transistor','transistors')
_s['rows'] = _s['rows'].replace('TA 25 C, FR','per transistor, TA 25 C, FR',1).replace('|junction to ambient','|per transistor, junction to ambient',1)+f"\npd_package_W|3|//300|.001|package, TA 25 C, {FN}\ntheta_ja_package_K_W|4|//417|1|package, junction to ambient, {FN}"
_s['notes'] = EACH+_s['notes']

S89D = dict(name='SOT-89 (Diodes SOT89)',body_mm=[4.5,2.5,1.5],pins={'1':'B','2':'C','3':'E'},
    lands_mm=[[1,-1.5,1.4,.58,1.73],[2,0,1.515,.76,1.5],[2,0,-.75,1.933,3.03],[3,1.5,1.4,.58,1.73]],loc='p. 6 suggested pad layout: outer leads 0.58 x 1.73 at pitch 1.5, middle lead 0.76 x 1.5 joined to the tab land 1.933 x 3.03, 4.53 over all; same page: outline (typical); p. 1 pin-out top view',note='Seen from above with the tab up the leads are, from left to right, base, collector, emitter; the tab is the collector.')
# ---- Diodes Incorporated, sheets as LCSC hands them out
def d23(page,dn=False,name='SOT-23'):
    return sot23(f"{name} (Diodes {'SOT23 Type DN' if dn else 'SOT23'})",[3.0,1.37,1.12] if dn else [2.9,1.3,1.03],(.8,.9),2.0,1.9,
        f'p. {page} suggested pad layout: pads 0.8 x 0.9, rows 2.0 between centres, 2.9 over all, outer edges 1.35 from the middle; same page: outline (body typical, height maximum); p. 1 pin-out top view')
def di(code,revision,package,what,table,parts,polarity='N',figs=(),gaps='',**k):
    add('Diodes Incorporated','lcsc/'+code,revision,package,what,table,list(figs),parts,polarity,gaps=gaps,**k)
D15 = 'FR-4 board 15 x 15 mm, 1 oz copper'
D2 = f"""T 2 pd //.31 ja //403 js //350 tj -55 150 | FR-4 board, minimum recommended pad layout
pd_15mm_W|2|//350|.001|TA 25 C, {D15}
theta_ja_15mm_K_W|2|//357|1|junction to ambient, {D15}"""
RIB = dict(ribbons=True)
di('C94515','DS30041 Rev. 17-2, January 2021',d23(6),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 2 ceo 40 cbo 75 ebo 6 ic 600 icm 800
{D2}
H 4 V10 .1:35// 1:50// 10:75// 150p*:100//300 500p:40// 150p@1:35//
S 4 150p,15://.3 500p,50://1
B 4 150p,15:.6//1.2 500p,50://2
C 4 ob 10://8 ib .5://25
F 4 20,20,100:300//
I 4 cbo 60://10 ebo 5://10
icex_nA|4|//10|1|VCE 60 V, VEB(off) 3 V
W 4 max 10 25 225 60 | VCC 30 V, IC 150 mA, VBE(off) -0.5 V, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
nf_dB|4|//4|1|IC 100 uA, VCE 10 V, RS 1 k ohm, 1 kHz""",'MMBT2222A-7-F',figs=[G('hfe',5,0,1,'125 . -25',2,label='hFE v IC',**RIB),G('vbeon',5,2,5,'-50 . 150',1,label='VBE(on) v IC',**RIB),G('cap',5,3,'','',.5,label='C v VR',**RIB),G('ft',5,4,5,'.',2,label='fT v IC',**RIB)],
   gaps='vce_sat_vs_ic: The temperatures of the three curves could not be told apart with certainty; not taken over.\n')
di('C151826','DS30039 Rev. 19-2, June 2023',d23(6),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 2 ceo 40 cbo 60 ebo 6 ic 600 icm 1000
{D2}
theta_jc_K_W|2|//120|1|junction to case
H 4 V1 .1:20// 1:40// 10:80// 150p*:100//300 500p@2:40//
S 4 150p,15://.4 500p,50://.75
B 4 150p,15:.75//.95 500p,50://1.2
C 4 ob 5://6.5 ib .5://30
F 4 20,10,100:250//
icex_nA|4|//100|1|VCE 35 V, VEB(off) 0.4 V
W 4 max 15 20 225 30 | VCC 30 V, IC 150 mA, VBE(off) 2 V, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA""",'MMBT4401-7-F',figs=[G('hfe',5,0,1,'125 . -25',2,label='DC current gain',**RIB),G('vbeon',5,2,5,'-50 . 150',1,label='base-emitter turn-on voltage',**RIB),G('cap',5,3,'','',.5,label='capacitance',**RIB),G('ft',5,4,5,'.',2,label='gain bandwidth product',**RIB)],
   gaps='vce_sat_vs_ic: The temperatures of the three curves could not be told apart with certainty; not taken over.\n')
def d363(l):
    return six('SOT-363 (Diodes SOT363)',[2.15,1.3,1.0],(.42,.6),1.9,.65,f'p. {l} suggested pad layout: pads 0.42 x 0.60, pitch 0.65, 1.30 between the rows, 2.50 over all; same page: outline (typical); p. 1 pin-out top view',DUAL)
di('C83572','DS30088 Rev. 18-2, April 2016',d363(5),'Two 40 V 200 mA NPN switching transistors in SOT-363',"""L 2 ceo 40 cbo 60 ebo 6 ic 200
T 2 pd //.2 ja //625 tj -55 150 | total device, FR-4 board, minimum recommended pad layout
H 3 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//
S 3 10,1://.2 50,5://.3
B 3 10,1:.65//.85 50,5://.95
C 3 ob 5://4 ib .5://8
F 3 10,20,100:300//
I 3 cbo 50://50 ebo 5://50
icex_nA|3|//50|1|VCE 40 V, VEB(off) 3 V
W 3 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
nf_dB|3|//5|1|IC 100 uA, VCE 5 V, RS 1 k ohm, 1 kHz""",'MMDT3904-7-F',figs=[G('hfe',4,2,1,'125 . -25',2,label='Fig. 3',**RIB),G('vces',4,3,10,'.',100,label='Fig. 4',**RIB),G('cap',4,1,'1 MHz','cob_vs_vcb cib_vs_veb',.5,label='Fig. 2',**RIB),G('vbes',4,0,10,'.',1,label='Fig. 5',**RIB)],gaps=VBS,notes=EACH)
di('C105896','DS37299 Rev. 2-2, June 2023',d363(4),'Matched pair of 45 V 100 mA PNP transistors in SOT-363',"""L 2 ceo 45 cbo 50 ebo 5 ic 100 icm 200
T 2 pd //.2 ja //625 tj -65 150 | total device, FR-4 board, minimum recommended pad layout
H 2 V5 2:220//475
S 2 10,.5://.1 100,5://.4
B 2 10,.5:/.7/
O 2 V5 2:.58/.665/.75
C 2 ob 10:/2/3 ib .5:/11/
F 2 10,5,100:100//
I 2 cbo 30://15 ebo 5://100
hfe_match_ratio|2|.9/1/|1|smaller over larger gain of the two, IC 2 mA, VCE 5 V
vbe_match_mV|2|//2|1|difference of the two VBE, IC 2 mA, VCE 5 V""",'BCM857BS-7-F','P',gaps=NOSW+PICS,notes=EACH)
FM = """T 2 pd //.5 ja //250 {jl} tj -55 150 | """+D15
def fmmt(code,rev,mpn,pnp,v,cb,eb,ce,nif,pg=6,dn=True,gaps='',table='',**k):
    di(code,rev,d23(pg,dn),f"{v} V 1 A {'PNP' if pnp else 'NPN'} transistor in SOT-23",f"""L 2 ceo {v} cbo {cb} ebo {eb} ic 1000 icm 2000 ib 200
{FM.format(jl='js //197')}
{table}""",mpn,'P' if pnp else 'N',gaps=nif+gaps+NOCAP,**k)
FMN = 'storage_time_ns fall_time_ns: The sheet gives no switching times.\n'
fmmt('C110504','DS33092 Rev. 5-2, December 2018','FMMT491ATA',False,40,40,7,30,PICS+FMN,table="""I 4 cbo 30://100 ebo 5://100 ces 30://100
H 4 V5 1:300// 500p*:300//900 1000p:200// 2000p:35//
S 4 500p,50://.3 1000p,100://.5
B 4 1000p,100://1.1
O 4 V5 1000p://1.0
C 4 ob 10://10
F 4 50,10,100:150//""")
fmmt('C460079','DS33105 Rev. 5-2, December 2013','FMMT591ATA',True,40,40,7,30,'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The numbers of the axes are drawn as outlines the reader cannot read; not taken over.\n',dn=False,table="""I 4 cbo 30://100 ebo 5.6://100 ces 30://100
H 4 V5 1:300// 100p*:300//800 500p:250// 1000p:160// 2000p:30//
S 4 100p,1://.2 500p,20://.35 1000p,100://.5
B 4 1000p,100://1.1
O 4 V5 1000p://1.0
C 4 ob 10://10
F 4 50,10,100:150//
W 4 typ 34.9 19.2 249 62 | VCC 10 V, IC 500 mA, IB1 = IB2 = 25 mA""")
fmmt('C435889','DS33093 Rev. 5-2, August 2020','FMMT493TA',False,100,120,7,100,PICS+FMN,table="""I 4 cbo 100://100 ebo 5.6://50 ces 100://100
H 4 V10 1:100// 250p*:100//300 500p:60// 1000p:20//
S 4 500p,50://.3 1000p,100://.6
B 4 1000p,100://1.15
O 4 V10 1000p://1.0
C 4 ob 10://10
F 4 50,10,100:150//""")
fmmt('C500774','DS33106 Rev. 7-2, November 2021','FMMT593TA',True,100,120,7,100,PICS+FMN,table="""I 4 cbo 100://100 ebo 5.6://100 ces 100://100
H 4 V5 1:100// 250p:100// 500p*:100//300 1000p:50//
S 4 250p,25://.2 500p,50://.3
B 4 500p,50://1.1
O 4 V5 1://1.0
C 4 ob 20://10
F 4 50,10,100:50//""",notes=['VBE(on) is printed with a collector current of 1 mA; the sister parts state it at 1 A.'])
di('C24098','DS33149 Rev. 7-2, March 2022',dict(name='SOT-223 (Diodes SOT223 Type DN)',body_mm=[6.5,3.5,1.7],pins={'1':'B','2':'C','3':'E','4':'C'},
    lands_mm=[[1,-2.3,3.2,1.2,1.6],[2,0,3.2,1.2,1.6],[3,2.3,3.2,1.2,1.6],[4,0,-3.2,3.3,1.6]],note=TOP,loc='p. 6 suggested pad layout: leads 1.20 x 1.60 at pitch 2.30, tab 3.30 x 1.60, rows 6.40 between centres, 8.00 over all; same page: outline (body middles, height maximum); p. 1 pin-out top view'),
  '60 V 3 A NPN transistor in SOT-223',"""L 2 ceo 60 cbo 80 ebo 7 ic 3000 icm 6000
T 2 pd //2.0 ja //62.5 js //12.9 tj -55 150 | FR-4 board 25 x 25 mm, 2 oz copper
pd_50mm_W|2|//3.0|1|TA 25 C, FR-4 board 50 x 50 mm, 2 oz copper
theta_ja_50mm_K_W|2|//41.7|1|junction to ambient, FR-4 board 50 x 50 mm, 2 oz copper
I 4 cbo 60://100 ebo 6://20
H 4 V2 50p:70/200/ 500p*:100/200/300 1000p:80/170/ 2000p:40/80/
S 4 1000p,100:/.12/.3 3000p,300:/.43/.6
B 4 1000p,100:/.9/1.25
O 4 V2 1000p:/.8/1.0
C 4 ob 10://30
F 4 100,5,100:140/175/
t_on_ns|4|/45/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|4|/800/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA""",'FZT651TA',gaps=PICS+TOTALS+NOCAP)

# ---- JSCJ (Jiangsu Changjing, formerly Changjiang), sheets as LCSC hands them out
CJ = 'JSCJ'
def cj23(page=None,b='BEC',name='SOT-23 (JSCJ)'):
    """The 2013 sheets end with the curves and have no drawing."""
    if page is None:
        return dict(name=name,pins=dict(zip('123',b)),loc='p. 1 pin drawing',note='The sheet has no outline.')
    return sot23(name,[2.9,1.3,1.15],(.6,.8),2.02,1.9,f'p. {page} suggested pad layout: pads 0.6 x 0.8, 1.9 between the lower two, rows 2.02 apart; p. {page} outline (body middles of D and E, height maximum A); p. 1 pin drawing',b)
def curves(page,order,vce,sat=10,ends={},mv='',first=1):
    """One page of figures in reading order, two temperatures each: hfe vces vbes vbeon (current over voltage; vbe: voltage over current) cap ft; @ the abscissa where the order of the curves is clear; mv: those in millivolts."""
    out = []
    label = dict(hfe='hFE - IC',vces='VCEsat - IC',vbes='VBEsat - IC',vbeon='IC - VBE',vbe='VBE - IC',cap='Cob/Cib - VCB/VEB',ft='fT - IC')
    for n,w in enumerate(order.split(),first):
        what,_,at = w.partition('@')
        if what=='-':
            continue
        k = dict(y=1e-3) if what in mv.split() else {}
        if what=='vbeon':
            k['swap'] = True
        v = vce if not isinstance(vce,dict) else vce.get(what,vce['hfe'])
        cond = '1 MHz' if what=='cap' else (sat if not isinstance(sat,dict) else sat[what]) if what in ('vces','vbes') else v
        temps = dict(hfe='100 .',vces='100 .',vbes='. 100',vbeon='100 .',vbe='. 100',cap='',ft='.')[what]
        out.append(G('vbeon' if what=='vbe' else what,page,n,cond,temps,float(at) if at else None,ends.get(what),label=label[what],**k))
    return out
def cj(code,rev,package,what,table,parts,polarity='N',figs=(),gaps='',maker=CJ,**k):
    add(maker,'lcsc/'+code,rev,package,what,table,list(figs),parts,polarity,gaps=gaps,**k)
NC = NOSW+CEB
AIR = 'the sheet states no board'
cj('C2145','C, Mar 2013',cj23(),'160 V 600 mA NPN high-voltage transistor in SOT-23',f"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V5 1p:80// 10p*:100//300 50p:50//
S 1 10p,1://.15 50p,5://.2
B 1 10p,1://1 50p,5://1
F 1 10,10,100:100//300
C 1 ob 10://6
I 1 cbo 120://50 ebo 4://50""",'MMBT5551 (JSCJ)',figs=curves(2,'hfe@3 vbes@10 vces@50 vbeon@.65 cap ft',dict(hfe=5,ft=10),ends=dict(ft=(loose(1,30),loose(50,150)))),gaps=NC,notes=['Sold in gain groups L (100 to 200) and H (200 to 300) at 10 mA; the limits here span both.'])
TO220J = dict(name='TO-220-3L (JSCJ)',body_mm=[10.16,8.7,4.57],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin drawing; p. 3 outline, middles of D (10.01-10.31), E (8.50-8.90) and A (4.47-4.67)',note='Through-hole; front view, leads down, 1 to 3 from left to right, pitch 2.54. The sheet does not name the metal tab.')
cj('C92310','Rev. 2.1',TO220J,'{v} V 6 A NPN power transistor in TO-220',f"""L 1 ceo {{v}} cbo {{v}} ebo 5 ic 6000
T 1 pd //2 ja //62.5 tj -55 150 | free air, no heat sink
H 1 V4 300:30// 3000*:15//75
S 1 6000,600://1.5
O 1 V4 6000://2
F 1 500,10,1:3//
iebo_nA|1|//1|1000000|VEB 5 V, 25 C""",{f'TIP41{s} (JSCJ)':dict(v=v,i=i) for s,v,i in (('',40,30),('A',60,30),('B',80,60),('C',100,60))},figs=curves(2,'hfe@10 vces@1000 vbes@10 vbeon@.6 cap ft',dict(hfe=4,ft=10)),gaps=NOSW+'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\n',notes=['Not taken: ICBO 0.4 mA at the rated voltage and ICEO 0.7 mA at 30 or 60 V.'])
TO92J = dict(name='TO-92 (JSCJ)',body_mm=[4.5,3.5,4.5],pins={'1':'E','2':'C','3':'B'},lands_mm=[[1,-1.27,0,.8,.7],[2,0,0,.8,.7],[3,1.27,0,.8,.7]],loc='p. 1 pin drawing; p. 4 outline, middles of D (4.3-4.7), A (3.3-3.7) and E (4.3-4.7); p. 4 suggested pad layout: 0.80 x 0.70 at pitch 1.27',note='Through-hole; seen from the flat side with the leads down, 1 to 3 from left to right.')
cj('C2991984','Rev. 2.0',TO92J,'{v} V 1 A NPN transistor in TO-92',"""L 1 ceo {v} cbo {cb} ebo 5 ic 1000
T 1 pd //.83 tj -55 150 | the sheet states no mounting
H 2 V2 5:25// 150*:{h} 500:25//
S 2 500,50://.5
O 2 V2 500://1
F 2 10,5,50:/100/
I 2 cbo 30://100 ebo 5://100""",{'BC635 (JSCJ)':dict(v=45,cb=45,h='40//250'),'BC637-16 (JSCJ)':dict(v=60,cb=60,h='100//250'),'BC639-10 (JSCJ)':dict(v=80,cb=100,h='63//160'),'BC639-16 (JSCJ)':dict(v=80,cb=100,h='100//250')},
   figs=curves(3,'hfe@10 vbes@10 vces@100 ft cap vbeon@600',dict(hfe=2,ft=5),mv='vces vbes vbeon'),gaps=NOTHETA+NOSW+'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\n',
   notes=['The sheet draws one typical set of curves for all its types and gain groups: hfe_vs_ic is not that of one group.'])
cj('C53071','D, Jul 2015',cj23(3),'50 V 2 A NPN low-saturation transistor in SOT-23',"""L 1 ceo 50 cbo 50 ebo 5 ic 2000
T 1 pd //.35 ja //357 tj -55 150 | the sheet states no board
pd_ceramic_W|1|//.625|1|TA 25 C, ceramic substrate 15 x 15 x 0.6 mm
theta_ja_ceramic_K_W|1|//200|1|junction to ambient, ceramic substrate 15 x 15 x 0.6 mm
H 1 V2 10p:200// 200p*:300// 1000p:200// 2000p:100//
S 1 100p,10://.02 1000p*,10://.2
B 1 2000p,50://1
O 1 V2 2000p://1
C 1 ob 10://20
F 1 50,10,100:100//
I 1 cbo 40://100 ebo 4://100
t_on_ns|1|/170/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 10 mA
t_off_ns|1|/750/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 10 mA""",'FMMT619 (JSCJ)',figs=curves(2,'hfe@10 vbes@10 vces@1000 ft cap vbeon@750',dict(hfe=2,ft=10),dict(vbes=40,vces=20),mv='vces vbes vbeon'),gaps=TOTALS+CEB,
   notes=['Not taken: the gain at 6 A (above the rated current) and VCE(sat) 0.22 V at 2 A, whose base current is printed as 0 mA.'])
QRC = 'Sold in gain groups Q (120 to 270) and R (180 to 390); the limits here span both.'
cj('C19267722','Rev. 2.0',cj23(3),'32 V 800 mA NPN transistor in SOT-23',f"""L 1 ceo 32 cbo 40 ebo 5 ic 800
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 1 V3 100:120//390
S 1 500,50://.4
C 1 ob 10:/10/
F 1 50,5,100:/150/
I 1 cbo 20://500 ebo 4://500""",'2SD1781 (JSCJ)',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@.68 cap ft',dict(hfe=3,ft=5),mv='vces vbes'),gaps=NC,notes=[QRC])
cj('C2910179','Rev. 2.0',cj23(2),'80 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 80 cbo 80 ebo 5 ic 500
T 1 pd //.2 tj -55 150 | {AIR}
H 1 V3 100:120//390
S 1 500,50://.5
C 1 ob 10:/7.5/
F 1 50,10,100:/120/
I 1 cbo 50://500 ebo 4://500""",'2SD1782 (JSCJ)',gaps=NODRAWN+NOTHETA+NOSW+NOCAP,notes=[QRC])
cj('C8546','B, Jul 2013',cj23(),'25 V 700 mA NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 30 ebo 5 ic 700
T 1 pd //.2 tj - 150 | {AIR}
H 1 V1 100p:110//400 700p:50//
S 1 700p,70://.6
O 1 V6 10p:.6//.7
cob_pF|1|/12/|1|VCB 6 V, IE 0, 10 MHz
ft_MHz|1|170//|1|IC 10 mA, VCE 6 V
I 1 cbo 30://100 ebo 5://100""",'2SD596 (JSCJ)',figs=curves(2,'hfe@10 vbes@10 vces@300 ft cap vbeon@.7',dict(hfe=1,ft=6,vbeon=6),mv='vces'),gaps=NOTHETA+NC,notes=['Sold in five gain groups DV1 to DV5; the limits here span all of them.'])
cj('C77886','C, Oct 2014',cj23(3),'100 V 1 A NPN transistor in SOT-23',f"""L 1 ceo 100 cbo 120 ebo 5 ic 1000
T 1 pd //.25 ja //500 tj - 150 | {AIR}
H 1 V10 1p:100// 250p*:100//300 500p:60// 1000p:20//
S 1 500p,50://.3 1000p,100://.6
B 1 1000p,100://1.15
O 1 V10 1000p://1
C 1 ob 10://10
F 1 50,10,100:150//
I 1 cbo 100://100 ces 100://100 ebo 4://100""",'FMMT493 (JSCJ)',figs=curves(2,'hfe@10 vbes@10 vces@500 ft vbeon@600',10,mv='vces vbes vbeon'),gaps=NOSW+NOCAP+NOCURVE)
cj('C77885','D, Oct 2014',cj23(3),'60 V 1 A PNP transistor in SOT-23',f"""L 1 ceo 60 cbo 80 ebo 5 ic 1000 icm 2000
T 1 pd //.25 ja //500 tj - 150 | {AIR}
H 1 V5 1:100// 500p*:100//300 1000p:80// 2000p:15//
S 1 500p,50://.3 1000p,100://.6
B 1 1000p,100://1.2
O 1 V5 1000p://1
C 1 ob 10://10
F 1 50,10,100:150//
I 1 cbo 60://100 ebo 4://100""",'FMMT591 (JSCJ)','P',figs=curves(2,'hfe@10 vces@500 vbes@10 vbe@10 cap@1 ft',dict(hfe=5,ft=10),mv='vces vbes vbe',ends=dict(hfe=(loose(1,1000),loose(10,1000)),vces=(loose(.1,1000),loose(1,1000)),vbes=(loose(.1,1000),loose(100,2000)),vbe=(loose(.1,1000),flat(0,1000)),ft=(loose(3,60),loose(10,500)))),gaps=NC)
cj('C686647','Rev. 1.0, February 2019',dict(name='SOT-23 (PJSEMI)',body_mm=[2.9,1.3,1.15],pins=dict(zip('123','BEC')),loc='p. 1 pin drawing; p. 4 outline (D and E typical, A maximum)'),'60 V 1 A NPN transistor in SOT-23',"""L 1 ceo 60 cbo 80 ebo 5 ic 1000 icm 2000
T 1 pd //.5 tj - 150 | the sheet states no board
H 2 V5 1p:100// 500p*:100//300 1000p:80// 2000p:30//
S 2 500p,50://.25 1000p,100://.5
B 2 1000p,100://1.1
O 2 V5 1000p://1
C 2 ob 10://10
F 2 50,10,100:150//
I 2 cbo 60://100 ebo 5.6://100""",'FMMT491 (PJSEMI)',figs=curves(3,'hfe@10 vces@500 vbes@10 vbeon@650 cap ft',5,mv='vces vbes vbeon'),gaps=NOTHETA+NC+NOLAND,maker='PJSEMI')

# ---- Taiwan Semiconductor: www.taiwansemi.com
def ts23(page,case='SOT-23'):
    w = case=='SOT-323'
    return sot23(f'{case} (Taiwan Semiconductor)',[2.0,1.25,1.1] if w else [2.92,1.3,1.15],(.7,.9) if w else (.85,.85),1.9 if w else 2.0,1.3 if w else 1.9,
        f"p. {page} suggested pad layout: pads {'0.70 x 0.90, 0.65' if w else '0.85 x 0.85, 0.95'} from the middle, rows {'1.90' if w else '2.00'}; same page: outline (body middles, height maximum); p. 1 pin configuration")
def tsc(file,rev,package,what,table,parts,figs=(),gaps='',**k):
    add('Taiwan Semiconductor','tsc/'+file+'_SERIES',rev,package,what,table,list(figs),parts,gaps=gaps,**k)
BINS = 'hfe_vs_ic: Drawn once for all gain groups of the sheet, without saying for which; not taken over.\n'
tsc('BC817-16','L2606',ts23(5),'45 V 500 mA NPN transistor in SOT-23',"""L 1 ceo 45 cbo 50 ebo 5 ic 500
T 1 pd //.3 tj -55 150 | the sheet states no board
H 2 V1 100:{h}
S 2 500,50://.7
B 2 500,50://1.2
F 2 10,5,100:100//
I 2 cbo 45://100 ebo 4://100""",{f'BC817-{g} (Taiwan Semiconductor)':dict(h=h) for g,h in (('16','100//250'),('25','160//400'),('40','250//600'))},[G('cap',4,0,'the sheet states no frequency','cob_vs_vcb',5,label='Fig.5')],
   BINS+NOTHETA+NOSW+'vce_sat_vs_ic: The figure states no ratio of the currents; not taken over.\nvbe_on_vs_ic: The figure states no collector voltage; not taken over.\ncob_pF: Not in the table; the typical curve is in cob_vs_vcb.\ncib_pF: Not in the sheet.')
tsc('BC817-25H','A2504',ts23(4),'45 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 45 cbo 50 ebo 5 ic 500
T 1 pd //.3 tj -55 150 | {FN}
theta_ja_K_W|2|/417/|1|junction to ambient, {FN}
H 2 V1 100*:{{h}} 500:40//
S 2 500,50://.7
B 2 500,50://1.2
O 2 V1 500://1.2
C 2 ob 10:/5/
F 2 10,5,100:100//
I 2 cbo 45://100 ebo 4://100""",{f'BC817-{g}H (Taiwan Semiconductor)':dict(h=h) for g,h in (('25','160//400'),('40','250//600'))},
   [G('cap',3,1,'1 MHz','',1,label='Fig.2'),G('hfe',3,2,1,'150 . -55',10,label='Fig.3'),G('vces',3,3,10,'150 . -55',300,label='Fig.4'),G('vbes',3,4,10,'-55 . 150',10,label='Fig.5'),G('vbeon',3,5,1,'-55 . 150',10,label='Fig.6')],
   NOSW+CEB,notes=['The figure of the gain does not say for which gain group it is; it lies within the limits of both.'])
tsc('BC817-16W','F2606',ts23(5,'SOT-323'),'45 V 500 mA NPN transistor in SOT-323',"""L 1 ceo 45 cbo 50 ebo 5 ic 500
T 1 pd //.2 tj -55 150 | the sheet states no board
theta_ja_K_W|1|/625/|1|junction to ambient, the sheet states no board
H 2 V1 100*:{h} 500:40//
S 2 500,50://.7
F 2 10,5,100:100//
I 2 cbo 20://100 ebo 5://100""",{f'BC817-{g}W (Taiwan Semiconductor)':dict(h=h) for g,h in (('16','100//250'),('25','160//400'),('40','250//600'))},
   [G('ft',4,1,5,'.',label='Fig.6'),G('vbes',4,2,10,'150 . -50',.8,swap=True,label='Fig.7')],
   BINS+NOSW+'vce_sat_vs_ic: The labels of the figure give the lowest voltage to the highest temperature, against the maker\'s other sheets of this type; not taken over.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only, as a figure (vbe_sat_vs_ic).\ncob_pF cib_pF cob_vs_vcb: The sheet gives no capacitances.')
T846 = {'846':(80,65,6),'847':(50,45,6),'848':(30,30,5)}
G846 = dict(A='110//220',B='200//450',C='420//800')
tsc('BC846A','J2606',ts23(6),'{v} V 100 mA NPN transistor in SOT-23',"""L 1 ceo {v} cbo {cb}
L {ep} ebo {e}
L 2 ic 100
pd_W|1|//200|.001|TA 25 C, the sheet states no board
T 2 tj -55 150 | -
H 2 V5 2:{h}
S 2 100,5://.5
B 2 100,5://1.1
F 2 10,5,100:100//
I 2 cbo 30://100 ebo 5://100""",{f'BC{t}{g} (Taiwan Semiconductor)':dict(v=T846[t][1],cb=T846[t][0],e=T846[t][2],ep=2 if t=='848' else 1,h=G846[g]) for t,gs in (('846','AB'),('847','ABC'),('848','BC')) for g in gs},
   [G('vbeon',4,3,2,'.',.7,swap=True,label='Fig.4'),G('cap',5,0,'1 MHz','cob_vs_vcb',2,label='Fig.5'),G('ft',5,1,5,'.',label='Fig. 6')],
   BINS+NOTHETA+NOSW+'vce_sat_vs_ic: Named in the title of Fig.3, but only the base voltage is drawn.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\ncob_pF: Not in the table; the typical curve is in cob_vs_vcb.\ncib_pF: Not in the sheet.')

# ---- Infineon: www.infineon.com
def ifx23(page,case='SOT-23',pins='BEC'):
    if case=='SOT-323':
        return sot23('SOT-323 (Infineon SOT323)',[2.0,1.25,.9],(.6,.8),1.6,1.3,f'p. {page} foot print: pads 0.6 x 0.8, 0.65 from the middle, rows 1.6; same page: outline; p. 1 pin configuration',pins)
    return sot23('SOT-23 (Infineon SOT23)',[2.9,1.3,1.0],(.8,.9),2.2,2.0,f'p. {page} foot print: pads 0.8 x 0.9, 1.2 between the lower two, 1.3 between the rows; same page: outline; p. 1 pin configuration',pins)
def ifx(file,rev,package,what,table,parts,figs=(),gaps='',polarity='N',**k):
    add('Infineon',('infineon/' if file[0]!='C' else 'lcsc/')+file,rev,package,what,table,list(figs),parts,polarity,gaps=gaps,**k)
TS_ = 'theta_ja_K_W: The sheet gives the resistance to the soldering point only (theta_js_K_W) and refers to an application note for the rest.\n'
def ig(what,page,place,at_v,temps,at,ex,ey,label,**k):
    return G(what,page,place,at_v,temps,at,(ex,ey),strokes=.5,label=label,**k)
L3 = ('log!',.1,1000)
ifx('bcx41','2011-10-04',ifx23(6),'125 V 800 mA NPN transistor in SOT-23',"""L 1 ceo 125 cbo 125 ebo 5 ic 800 icm 1000 ib 100
pd_W|1|//330|.001|TS 79 C, at the soldering point
T 1 js //215 tj - 150 | soldering point
H 2 V1 .1p:25// 100p*:63// 200p:40//
S 2 300p,30://.9
B 2 300p,30://1.4
F 2 20,5,20:/100/
C 2 ob 10:/12/
I 2 cbo 100://100 ebo 4://100""",'BCX41 (Infineon)',[ig('hfe',3,0,1,'150 . -50',10,L3,('log!',10,1000),'DC current gain'),ig('vces',3,1,10,'-50 . 150',100,flat(0,800),L3,'Collector-emitter saturation voltage',swap=True,y=1e-3),
    ig('vbes',3,2,10,'150 . -50',.8,flat(0,3),L3,'Base-emitter saturation voltage',swap=True),*[ig('vbeon',3,3,1,q,x,flat(0,3),L3,'Collector current',swap=True) for q,x in (('150 .',.6),('-50',.9))],ig('ft',4,1,5,'.',None,('log!',1,1000),('log!',10,1000),'Transition frequency'),
    ig('cap',4,2,'','',5,flat(0,20),flat(0,100),'Collector-base and emitter-base capacitance')],TS_+NOSW+CEB+'vbe_on_V: Not in the table; the typical curves are in vbe_on_vs_ic.')
IA42 = lambda p,at_v,lab:[ig('hfe',p,0,10,'.',None,L3,('log!',1,1000),'DC current gain'),ig('vbeon',p,2,10,'.',None,flat(0,1.5),L3,'Collector current',swap=True),ig('ft',p+1,0,at_v,'.',None,('log!',1,1000),('log!',10,1000),'Transition frequency'),
    ig('cap',p+1,1,'','',5,flat(0,22),flat(0,90),'Collector-base and emitter-base capacitance')]
IAG = TS_+NOSW+CEB+'vce_sat_vs_ic: The sheet draws no saturation voltage.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.'
ifx('smbta42','2011-12-19',ifx23(6),'300 V 500 mA NPN high-voltage transistor in SOT-23',"""L 1 ceo 300 cbo 300 ebo 6 ic 500 ib 100
pd_W|1|//360|.001|TS 74 C, at the soldering point
T 1 js //210 tj - 150 | soldering point
H 2 V10 1p:25// 10p*:40// 30p:40//
S 2 20p,2://.5
B 2 20p,2://.9
ft_MHz|2|50/70/|1|IC 10 mA, printed as "10 MHz"; VCE 20 V, f 100 MHz
C 2 ob 20://3
I 2 cbo 200://100 ebo 5://100""",'SMBTA42 (Infineon)',IA42(3,10,''),IAG,notes=['hfe_vs_ic starts at 55 mA: below, down to 0.1 mA, the figure draws the gain on the grid line of 100.'])
ifx('bfn24','2011-12-19',ifx23(7),'{v} V 200 mA NPN high-voltage transistor in SOT-23',"""L 1 ceo {v} cbo {v} ebo 6 ic 200 icm 500 ib 100
pd_W|1|//360|.001|TS 74 C, at the soldering point
T 1 tj - 150 | soldering point
T 2 js //210 | soldering point
H 2 V10 1p:25// 10p*:40// 30p:{h}//
S 2 20p,2://{s}
B 2 20p,2://.9
F 3 20,10,20:/70/
C 3 ob 30:/1.5/
I 2 cbo {i}://100 ebo 5://100""",{'BFN24 (Infineon)':dict(v=250,h=40,s=.4,i=200),'BFN26 (Infineon)':dict(v=300,h=30,s=.5,i=250)},IA42(4,10,''),IAG)
RFT = """L 1 ceo {v} cbo 20 ces 20 ebo {e} ic {ic} ib {ib}
pd_W|1|//{pd}|.001|TS {ts} C, on the collector lead at the soldering point
T 1 js //{js} tj -55 150 | soldering point
hfe_ratio|2|70/100/140|1|IC {h} mA, VCE 8 V, pulsed
ft_MHz|3|{ft}|1000|IC {f} mA, VCE 8 V, f 500 MHz
cob_pF|3|{cb}|1|collector to base, VCB 10 V, 1 MHz, emitter grounded
cib_pF|3|/{ce}/|1|emitter to base, VEB 0.5 V, 1 MHz, collector grounded
nf_900MHz_dB|3|/{nf}/|1|IC {n}, ZS for least noise, 900 MHz
nf_1800MHz_dB|3|/{nf2}/|1|IC {n}, ZS for least noise, 1.8 GHz
gain_max_900MHz_dB|3|/{g}/|1|largest available power gain, IC {h} mA, VCE 8 V, 900 MHz
gain_max_1800MHz_dB|3|/{g2}/|1|largest available power gain, IC {h} mA, VCE 8 V, 1.8 GHz
I 2 cbo 10://100"""
RFG = TS_+NOSW+NODRAWN+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio vbe_on_V: The sheet of this radio-frequency transistor gives no saturation or base voltage.'
for f,r,m,c in (('bfr193','2014-04-04','BFR193 (Infineon)',dict(v=12,e=2,ic=80,ib=10,pd=580,ts=69,js=140,h=30,ft='6/8/',f=50,cb='/0.66/1',ce=2.25,nf=1,nf2=1.6,n='10 mA, VCE 8 V',g=15,g2=10)),
    ('bfr92p','2013-11-21','BFR92P (Infineon)',dict(v=15,e=2.5,ic=45,ib=4,pd=280,ts=93,js=205,h=15,ft='3.5/5/',f=15,cb='/0.39/0.55',ce=.64,nf=1.4,nf2=2,n='2 mA, VCE 6 V',g=16,g2=10.5)),
    ('C513260','2014-04-03','BFR93A (Infineon)',dict(v=12,e=2,ic=90,ib=9,pd=300,ts=111,js=130,h=30,ft='4.5/6/',f=30,cb='/0.54/0.8',ce=1.9,nf=1.5,nf2=2.6,n='5 mA, VCE 8 V',g=14.5,g2=9.5))):
    ifx(f,r,ifx23(5),f"{c['v']} V {c['ic']} mA NPN radio-frequency transistor in SOT-23",RFT,{m:c},gaps=RFG)
ifx('bfp420','Rev. 3.0, 2024-07-01',dict(name='SOT-343 (Infineon SOT343)',body_mm=[2.0,1.25,.9],pins={'1':'B','2':'E','3':'C','4':'E'},loc='p. 1 pin configuration; p. 16 outline',note='Both emitter leads belong to the same transistor. The sheet refers to a web page for the footprint.'),
  '4.5 V 60 mA NPN radio-frequency transistor in SOT-343',"""L 3 ceo 4.5 cbo 15 ces 15 ebo 1.5 ic 60 ib 9
pd_W|3|//210|.001|TS 98 C, on the emitter lead at the soldering point
T 3 tj - 150 | soldering point
theta_js_K_W|4|/250/|1|junction to soldering point
hfe_ratio|6|60/95/130|1|IC 20 mA, VCE 4 V, pulsed
ft_MHz|6|18/25/|1000|IC 30 mA, VCE 3 V, f 2 GHz
cob_pF|6|/0.15/0.3|1|collector to base, VCB 2 V, VBE 0, 1 MHz, emitter grounded
cib_pF|6|/0.55/|1|emitter to base, VEB 0.5 V, VCB 0, 1 MHz, collector grounded
nf_1800MHz_dB|7|/1.1/|1|IC 5 mA, VCE 2 V, ZS for least noise, 1.8 GHz
I 6 cbo 5://100""",'BFP420',[ig('hfe',8,1,3,'.',None,('log!',.1,100),('log!',10,300),'Figure 6'),ig('vbeon',9,0,3,'.',None,flat(.5,1),('log!',1e-5,100),'Figure 7',swap=True)],
  TS_+NOSW+NOLAND+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio vce_sat_vs_ic: The sheet of this radio-frequency transistor gives no saturation voltage.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\ncob_vs_vcb: Not taken over.')
BCR = dict(zip('123',('B (input, through R1)','E','C')))
def bcr(p):
    return {**p,'pins':BCR if len(p['pins'])==3 else {k:v+(' (input, through R1)' if v[0]=='B' else '') for k,v in p['pins'].items()}}
ifx('bcr133series-ds-en','2007-08-02',None,'50 V 100 mA NPN transistor{two} with built-in 10 k ohm series and 10 k ohm base-emitter resistor in {case}',"""vceo_max_V|2|//50|1|collector to emitter
vcbo_max_V|2|//50|1|collector to base
ic_max_A|2|//100|.001|continuous
vi_fwd_max_V|2|//40|1|input, forward: across R1 and the base
vi_rev_max_V|2|//10|1|input, reverse: across R1 and R2 or the emitter junction
pd_W|2|//{pd}|.001|TS {ts} C, at the soldering point{per}
T 2 js //{js} tj - 150 | soldering point
hfe_ratio|3|30//|1|IC 5 mA, VCE 5 V, pulsed
vce_sat_V|3|//0.3|1|IC 10 mA, IB 0.5 mA into the input pin, pulsed
"""+VI.format(pg=3,off='0.8',on='2.5',onv=.3,onma=2).replace(' or below this',' or below this; printed as a smallest value')+"""; printed as a largest value
vi_off_highest_V|3|//1.5|1|VCE 5 V, IC 100 uA; some parts are off up to this
vi_on_lowest_V|3|1//|1|VCE 0.3 V, IC 2 mA; some parts are on from this
iebo_mA|3|//.75|1|VEB 10 V, through both resistors
icbo_nA|3|//100|1|VCB 40 V, 25 C
r1_kohm|3|7/10/13|1|built in, from the input pin to the base
r2_kohm|1|/10/|1|built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio
r1_r2_ratio|3|0.9/1/1.1|1|R1 divided by R2
ft_MHz|3|/130/|1|IC 10 mA, VCE 5 V, f 100 MHz
cob_pF|3|/3/|1|collector to base, VCB 10 V, 1 MHz""",{'BCR133':dict(package=bcr(ifx23(8)),case='SOT-23',pd=200,ts=102,js=240,two='',per=''),'BCR133W':dict(package=bcr(ifx23(9,'SOT-323')),case='SOT-323',pd=250,ts=124,js=105,two='',per=''),
  'BCR133S':dict(package=bcr(six('SOT-363 (Infineon SOT363)',[2.0,1.25,.9],(.3,.7),1.6,.65,'p. 10 foot print: pads 0.3 x 0.7, pitch 0.65, rows 1.6; same page: outline; p. 1 pin configuration',DUAL)),case='SOT-363',pd=250,ts=115,js=140,two='s',per=', whole package')},
  gaps='vebo_max_V: The base is not a pin; the reverse limit of the input is vi_rev_max_V.\nvbe_on_V: The base is behind R1; the input voltages are vi_off_V and vi_on_V.\nvbe_on_vs_ic: The base is behind R1.\nhfe_vs_ic vce_sat_vs_ic: Five temperatures run together in the figure; not taken over.\ncob_vs_vcb: The sheet draws no capacitance.\ncib_pF: Not in the table.\n'+TS_+NOSW,notes=[WHOLE],family='Infineon digital transistors, BCR133: R1 10 k ohm, R2 10 k ohm')

# ---- more sheets as LCSC hands them out
di('C94514','DS30036 Rev. 26-2, November 2022',d23(6),'40 V 200 mA NPN switching transistor in SOT-23',f"""L 2 ceo 40 cbo 60 ebo 6 ic 200
{D2}
H 4 V1 .1p:40// 1p:70// 10p*:100//300 50p:60// 100p:30//
S 4 10p,1://.2 50p,5://.3
B 4 10p,1:.65//.85 50p,5://.95
C 4 ob 5://4 ib .5://8
F 4 10,20,100:300//
I 4 cbo 48://50 ebo 6://50
icex_nA|4|//50|1|VCE 30 V, VEB(off) 3 V
W 4 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
nf_dB|4|//5|1|IC 100 uA, VCE 5 V, RS 1 k ohm, 1 kHz""",'MMBT3904-7-F',figs=[G('hfe',5,0,1,'125 . -25',2,label='Fig. 1',**RIB),G('vces',5,1,10,'.',100,label='Fig. 2',**RIB)],
  gaps='vbe_on_vs_ic: The sheet draws the base voltage in saturation only; its three curves were not found by the reader.\ncob_vs_vcb: Drawn (Fig. 4); the curves of the two capacitances cross and were read in pieces; not taken over.')
di('C155263','DS30433 Rev. 7-2, March 2015',six('SOT-563 (Diodes SOT563)',[1.6,1.2,.6],(.375,.5),1.7,.5,'p. 4 suggested pad layout: pads 0.375 x 0.5, pitch 0.5, 1.2 between the rows, 2.2 over all; same page: outline (typical, height K 0.60); p. 1 device schematic',DUAL),
  'Two 45 V 100 mA PNP transistors in SOT-563',"""L 2 ceo 45 cbo 50 ebo 5 ic 100
T 2 pd //.15 ja //833 tj -55 150 | whole package, FR-4 board, minimum recommended pad layout
H 2 V5 2p:220/290/475
S 2 10p,.5://.1 100p,5://.4
B 2 10p,.5:/.7/ 100p,5:/.9/
O 2 V5 2p*:.6//.75 10p://.82
C 2 ob 10://4.5
F 2 10,5,100:100//
I 2 cbo 30://15""",'BC857BV-7','P',figs=[G('hfe',3,1,5,'150 . -50',3,label='Fig. 2',**RIB)],gaps=NC.replace(CEB,NOCAP)+NOCURVE+'vbe_on_vs_ic: The sheet draws no base voltage.\nvce_sat_vs_ic: The three temperatures run together in the figure; not taken over.',
  notes=EACH+['The sheet says that the package has no marked polarity: it works in either orientation, the two transistors changing places.'])
add('Toshiba','lcsc/C17563125','2014-03-01',dict(name='SOT-346 (Toshiba S-MINI, SC-59)',body_mm=[2.9,1.5,1.1],pins=dict(zip('123','BEC')),loc='p. 1 drawing: 1 base, 2 emitter, 3 collector; body 2.9 x 1.5 x 1.1'),'30 V 20 mA NPN radio-frequency transistor in SC-59',"""L 1 ceo 30 cbo 40 ebo 4 ic 20 ib 4
T 1 pd //.1 tj -55 125 | the sheet states no board
hfe_ratio|1|40//200|1|IC 1 mA, VCE 6 V; groups R 40-80, O 70-140, Y 100-200
ft_MHz|1|/550/|1|IC 1 mA, VCE 6 V
crss_pF|1|/0.7/|1|reverse transfer capacitance Cre, VCB 6 V, 1 MHz
nf_100MHz_dB|1|/2.5/5|1|IE 1 mA, VCC 6 V, 100 MHz
power_gain_100MHz_dB|1|17/23/|1|circuit of Figure 1, IE 1 mA, VCC 6 V, 100 MHz
I 1 cbo 40://500 ebo 4://500""",[],'2SC2714 (Toshiba)',gaps=PICS+NOTHETA+NOSW+NOLAND+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio vbe_on_V: The sheet of this radio-frequency transistor gives no saturation or base voltage.\ncob_pF cib_pF: The table gives the reverse transfer capacitance only (crss_pF); the y parameters of p. 2 are not taken over.')
add('Amsem','lcsc/C7528935','21-Apr-28',six('SOT-363 (Amsem SOT363-6L)',[2.1,1.25,1.0],(.4,.816),1.94,.65,'p. 3 soldering pattern: pads 0.400 x 0.816, pitch 0.650, rows 1.940; same page: outline (body middles, height maximum); p. 1 equivalent circuit',DUAL),'Two 65 V 100 mA NPN transistors in SOT-363',"""L 1 ceo 65 cbo 80 ebo 6 ic 100
T 1 pd //.2 ja //625 tj -55 150 | the sheet states neither board nor whether for one transistor or both
H 1 V5 2:200//450
S 1 10,.5://.1 100,5://.3
B 1 10,.5:/.75/.85
O 1 V5 2://.7 10://.77
C 1 ob 10:/1.5/
F 1 10,5,100:/100/
I 1 cbo 30://15 ebo 5://100""",[],'BC846BS (Amsem)',gaps=PICS+NOSW+NOCAP,notes=EACH)
def st41(pnp):
    m = 'TIP42C' if pnp else 'TIP41C'
    n,ax = int(pnp),('log',.01,10)
    lim = lambda x,y:tuple(('log!' if g=='log' else 'linear!',a,b) for g,a,b in (x,y))
    figs = [G('hfe',5,2+n,4,'150 . -40',.1,lim(ax,('log',10,1000 if pnp else 100)),label=f'Figure {4+n}',x=1,strokes=.35),G('vces',5,4+n,10,'150 . -40',1,lim(ax,('log',.01,10)),label=f'Figure {6+n}',x=1,strokes=.35),
        G('vbes',6,n,10,'-40 . 150',.1,lim(ax,('lin',.3,1.6 if pnp else 1.4)),label=f'Figure {8+n}',x=1,strokes=.35),G('vbeon',6,2+n,4,'-40 . 150',.1,lim(ax,('lin',.2,1.5) if pnp else ('lin',.3,1.4)),label=f'Figure {10+n}',x=1,strokes=.35),
        G('cap',7,2+n,'1 MHz','',.5,lim(('log',.1,100),('log',1,10000)),label=f'Figure {16+n}',strokes=.35)]
    add('STMicroelectronics','lcsc/C92603','Rev. 2, November 2007',dict(name='TO-220 (ST)',body_mm=[10.2,9.15,4.5],pins={'1':'B','2':'C','3':'E','tab':'C'},loc='p. 1 internal schematic with pin numbers; p. 10 outline: middles of E (10.0-10.4) and A (4.40-4.60), body height D 15.25-15.75 less H1 6.20-6.60',note='Through-hole; front view, leads down, 1 to 3 from left to right, pitch 2.55.'),
        f"100 V 6 A {'PNP' if pnp else 'NPN'} power transistor in TO-220","""L 3 ceo 100 cbo 100 ebo 5 ic 6000 icm 10000 ib 3000
T 3 pw //65 tj - 150
H 4 V4 300p:30// 3000p*:15//75
S 4 6000p,600://1.5
O 4 V4 6000p://2
ices_mA|4|//.4|1|VCE 100 V, base shorted, Tcase 25 C
iebo_mA|4|//1|1|VEB 5 V, Tcase 25 C
iceo_mA|4|//.7|1|VCE 60 V, base open, Tcase 25 C""",figs,m+' (ST)','P' if pnp else 'N',gaps=NOSW.replace('gives no switching times','draws the switching times against the current only (p. 6 and 7)')+'theta_ja_K_W: The sheet gives no thermal resistance.\ncob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\nft_MHz: The sheet gives none.\n',notes=['Sold in gain groups R (15 to 28), O (24 to 44) and Y (42 to 75) at 3 A.'])
st41(False)
st41(True)

# ---- JSCJ again: the small types of the 8050, 8550, 9012 and 9013 series
COBC = NOSW+'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\n'
LHJ = 'Sold in gain groups L (120 to 200), H (200 to 350) and J (300 to 400); the limits here span all of them.'
D = loose
cj('C2146','Rev. 2.0',cj23(3),'25 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //417 tj -55 150 | {AIR}
H 1 V1 50:120//400 500:50//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",'S8050 (JSCJ)',figs=curves(2,'hfe@10 vces@50 vbes@10 vbeon@.6 cap',dict(hfe=1,ft=6),mv='vces'),gaps=COBC,notes=[LHJ])
cj('C2147','B, Jan 2012',cj23(),'25 V 500 mA PNP transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 tj - 150 | {AIR}
H 1 V1 50:120//400 500:50//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ceo 20://100 ebo 3://100""",'S8550 (JSCJ)','P',figs=curves(2,'hfe@10 vbes@10 vces@10 vbeon@700 ft cap@1',dict(hfe=1,ft=6),mv='vces vbes vbeon',
    ends=dict(hfe=(D(1,500),D(10,500)),vbes=(D(1,500),D(400,1200)),vces=(D(1,500),D(10,500)),vbeon=(flat(0,1200),D(1,500)),ft=(D(1,100),D(10,400)),cap=(D(.1,20),D(1,50)))),gaps=NOTHETA+COBC,notes=['Sold in gain groups L (120 to 200) and H (200 to 350); the limits here span both.'])
cj('C107404','C, Oct 2014',cj23(3),'25 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V1 50:120//400 500:40//
S 1 500,50://.6
B 1 500,50://1.2
vbe_on_V|1|//.7|1|IC 10 mA, VCB 1 V as printed
F 1 20,6,30:150//
C 1 ob 6://8
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",'S9013 (JSCJ)',figs=curves(2,'hfe@10 vces@50 vbes@10 vbeon@.6 cap',dict(hfe=1,ft=6),mv='vces'),gaps=NC,notes=[LHJ])
cj('C107405','C, Oct 2014',cj23(3),'25 V 500 mA PNP transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V1 50:120//400
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
C 1 ob 10://5
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",'S9012 (JSCJ)','P',figs=curves(2,'hfe@10 vces@50 vbes@10 cap@1',dict(hfe=1,ft=6),mv='vces',
    ends=dict(hfe=(D(1,500),flat(0,400)),vces=(D(1,500),D(1,1000)),vbes=(D(1,500),flat(0,1.2)),ft=(D(5,100),D(100,500)),cap=(D(.1,20),D(1,100)))),gaps=NC+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only (vbe_sat_vs_ic).',notes=[LHJ])
cj('C2150','Rev. 2.1',cj23(3),'25 V 1.5 A NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 1500
T 1 pd //.3 ja //417 tj -55 150 | {AIR}
H 1 V1 100:120//400 800:40//
S 1 800,80://.5
B 1 800,80://1.2
F 1 50,10,30:100//
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",'SS8050 (JSCJ)',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@.65 cap@1 ft',dict(hfe=1,ft=10),mv='vces',
    ends=dict(hfe=(D(1,1500),D(10,1000)),vces=(D(1,1500),D(1,1000)),vbes=(D(1,1500),flat(.2,1.2)),vbeon=(flat(.2,1.2),D(1,1500)),cap=(D(.1,20),D(1,200)),ft=(D(1,100),D(1,1000)))),gaps=COBC,notes=[LHJ])
cj('C105430','C, Nov 2015',cj23(3),'25 V 1.5 A PNP transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 1500
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V1 100:120//400 800:40//
S 1 800,80://.5
B 1 800,80://1.2
O 1 V1 10://1
C 1 ob 10://20
F 1 50,10,30:100//
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",'SS8550 (JSCJ)','P',figs=curves(2,'hfe@10 vbes@10 vces@100 vbeon@600 cap@1 ft',dict(hfe=1,ft=10),mv='vces vbes vbeon',
    ends=dict(hfe=(D(.1,1000),D(10,500)),vbes=(D(.1,1000),flat(200,1000)),vces=(D(.2,1000),D(1,1000)),vbeon=(flat(200,1000),D(.1,1000)),cap=(D(.2,20),D(1,100)),ft=(D(1,100),D(10,500)))),gaps=NC,notes=[LHJ])
cj('C8518','A, Oct 2010',cj23(),'80 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 80 cbo 80 ebo 4 ic 500
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V1 10*:100//400 100:100//
S 1 100,10://.25
B 1 100,10://1.2
F 1 10,2,100:100//
I 1 cbo 80://100 ces 60://100 ebo 3://100""",'MMBTA06 (JSCJ)',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@.7 cap ft',dict(hfe=1,ft=2)),gaps=COBC)
def cut89(p):
    return dict(lands_mm=[[1,-1.5,3.15,.8,1.4],[2,0,3.15,.9,1.4],[2,0,-1.65,2.6,3.2],[2,0,-1.65,1.4,4.4],[3,1.5,3.15,.8,1.4]]),f'p. {p} suggested pad layout: leads 0.8 (middle 0.9) x 1.4 at pitch 1.5, 1.9 below the tab land of 2.6 x 4.4, whose corners are cut at 45 degrees to 1.4 and 3.2 (here two crossing rectangles, the slanted corners left out)'
J89 = dict(name='SOT-89 (JSCJ SOT-89-3L)',body_mm=[4.5,2.45,1.5],pins={'1':'B','2':'C','3':'E'},**cut89(4)[0],loc='p. 1 pin drawing; p. 4 outline, middles of D (4.4-4.6), E (2.3-2.6) and A (1.4-1.6); '+cut89(4)[1],note='Seen from above with the tab up the leads are, from left to right, base, collector, emitter, as in the parts of other makers, which number them the other way round.')
cj('C24249','E, Nov 2015',J89,'{v} V 1 A PNP medium-power transistor in SOT-89',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 1000
T 1 pd //.5 ja //250 tj - 150 | {AIR}
H 2 V2 5p:63// 150p*:{{h}} 500p:40//
S 2 500p,50://.5
O 2 V2 500p://1
F 2 10,5,100:/50/
I 2 cbo 30://100 ebo 5://100""",{'BCX51-16 (JSCJ)':dict(v=45,cb=45,h='100//250'),'BCX52-16 (JSCJ)':dict(v=60,cb=60,h='100//250'),'BCX53-16 (JSCJ)':dict(v=80,cb=100,h='100//250')},'P',
  figs=curves(3,'hfe@10 vbes@10 vces@300 ft cap@1 vbeon@600',dict(hfe=2,ft=5),mv='vces vbes vbeon',ends=dict(hfe=(D(1,1000),D(10,1000)),vbes=(D(.1,1000),flat(0,1000)),vces=(D(.1,1000),flat(0,400)),ft=(flat(0,100),flat(0,150)),cap=(D(.1,20),D(1,1000)),vbeon=(flat(0,1000),D(.1,1000)))),gaps=COBC)
cj('C713614','20170701-P1',dict(name='TO-92 (LGE)',body_mm=[4.83,3.69,4.83],pins={'1':'C','2':'B','3':'E'},loc='p. 1 pin drawing and outline, middles of 4.45-5.21, 3.18-4.19 and 4.32-5.33',note='Through-hole; in line at pitch 1.27.'),'{v} V 100 mA NPN transistor in TO-92',"""L 1 ceo {v} cbo {cb} ebo 6 ic 100
T 1 pd //.625 tj - 150 | the sheet states no mounting
H 1 V5 2:{h}
S 1 100,5://.3
B 1 100,5://1.1
F 1 10,5,100:150//
I 1 ebo 5://100""",{'BC546B (LGE)':dict(v=65,cb=80,h='200//450'),'BC547B (LGE)':dict(v=45,cb=50,h='200//450'),'BC547C (LGE)':dict(v=45,cb=50,h='420//800'),'BC548B (LGE)':dict(v=30,cb=30,h='200//450')},gaps=PICS+NOTHETA+NOSW+'cob_pF cib_pF: Not in the table; the curves are pictures.\n',maker='LGE')

# ---- JSCJ, two transistors in one case, and more of its small types
J363 = six('SOT-363 (JSCJ)',[2.1,1.25,1.1],(.4,.8),1.94,.65,'p. 3 suggested pad layout: pads 0.4 x 0.8, pitch 0.65, rows 1.94 apart; same page: outline (middles of D and E, maximum of A); p. 1 circuit',DUAL)
TWO = ['The table does not say whether the power is that of one transistor or of the package.']
cj('C2910260','Rev. 2.0',J363,'Two 65 V 100 mA NPN transistors in SOT-363',f"""L 1 ceo 65 cbo 80 ebo 6 ic 100
T 1 pd //.2 tj -55 150 | {AIR}
H 1 V5 2:200//450
S 1 10,.5://.1 100,5://.3
B 1 10,.5:/.77/
ft_MHz|1|100//|1|IC 10 mA (IE as printed), VCB 5 V, f 100 MHz
C 1 ob 10://1.5
I 1 cbo 30://15 ebo 5://500""",'BC846S (JSCJ)',figs=curves(2,'hfe@10 vces@50 vbes@10 vbeon@600 cap@1 ft',dict(hfe=5,ft=5),20,mv='vces vbes vbeon',
    ends=dict(hfe=(D(.1,100),D(10,1000)),vces=(D(.1,100),D(10,1000)),vbes=(D(.1,100),flat(200,1000)),vbeon=(flat(200,1000),D(.1,100)),cap=(D(.1,20),D(.1,100)),ft=(D(1,50),D(10,1000)))),
    gaps=NOTHETA+NC+'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.',notes=TWO+['The typical curve cob_vs_vcb lies at the limit of the table at 10 V.'])
cj('C2910257','Rev. 2.0',J363,'Two 45 V 200 mA PNP transistors in SOT-363',f"""L 1 ceo 45 cbo 50 ebo 5 ic 200
T 1 pd //.3 ja //417 tj -55 150 | {AIR}
H 1 V5 2:125//630
S 1 10,.5://.3 100,5://.65
O 1 V5 2:.6//.75 10://.82
F 1 10,5,100:/200/
C 1 ob 10:/3.5/
nf_dB|1|/2.5/|1|IC 0.2 mA, VCE 5 V, RS 2 k ohm, 200 Hz wide at 1 kHz
I 1 cbo 30://15""",'BC857S (JSCJ)','P',figs=curves(2,'hfe@10 vces@10 vbes@10 vbeon@.65 ft cap@1',dict(hfe=5,ft=5),20,
    ends=dict(hfe=(D(.1,100),D(10,1000)),vces=(D(.1,100),D(.01,1)),vbes=(D(.1,100),D(.1,2)),vbeon=(flat(0,1.2),D(.1,100)),ft=(D(.1,100),D(10,500)),cap=(D(.1,20),D(1,30)))),
    gaps=NC,notes=TWO+['The type is sold in gain groups; the limits here are those of the table.'])
cj('C148119','E, Mar 2016',J363,'Two 50 V 150 mA PNP transistors in SOT-363',f"""L 1 ceo 50 cbo 60 ebo 6 ic 150
T 1 pd //.15 tj - 150 | {AIR}
H 1 V6 1:120//560
S 1 50,5://.5
F 1 2,12,100:/140/
C 1 ob 12://5
I 1 cbo 60://100 ebo 6://100""",'UMT1N (JSCJ)','P',figs=curves(2,'hfe@10 vbes@10 vces@50 vbeon@.6 ft cap@1',dict(hfe=6,ft=12),10,mv='vces vbes',
    ends=dict(hfe=(D(.1,150),D(10,1000)),vces=(D(.1,150),D(10,1000)),vbes=(D(.1,150),flat(400,1000)),vbeon=(flat(0,1.2),D(.1,150)),ft=(D(.5,80),D(1,1000)),cap=(D(.1,20),D(.1,100)))),
    gaps=NOTHETA+NC+'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.',notes=TWO)
NOFIG = 'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws no curves.\n'
cj('C3031877','Rev. 2.0',cj23(2),'150 V 1 A NPN transistor in SOT-23',f"""L 1 ceo 150 cbo 170 ebo 5 ic 1000
T 1 pd //.25 ja //500 tj -55 150 | {AIR}
H 1 V10 1p:100// 250p*:100//300 500p:50// 1000p:10//
S 1 250p,25://.2 500p,50://.3
B 1 500p,50://1
O 1 V10 500p://1
F 1 50,10,100:100//
C 1 ob 10://10
I 1 cbo 150://100 ces 150://100 ebo 4://100""",'FMMT495 (JSCJ)',gaps=NOFIG+NOSW+NOCAP)
cj('C2992001','Rev. 2.0',cj23(3),'100 V 1 A PNP transistor in SOT-23',f"""L 1 ceo 100 cbo 120 ebo 5 ic 1000
T 1 pd //.25 ja //500 tj -55 150 | {AIR}
H 1 V5 1p:100// 250p:100// 500p*:100//300 1000p:50//
S 1 250p,25://.2 500p,50://.3
B 1 500p,50://1.1
O 1 V5 1p://1
F 1 50,10,100:50//
C 1 ob 10:/5/
I 1 cbo 100://100 ces 100://100 ebo 4://100""",'FMMT593 (JSCJ)','P',figs=curves(2,'hfe@10 vbes@10 vces@500 - - ft',dict(hfe=5,ft=10),mv='vces vbes',
    ends=dict(hfe=(D(1,1000),D(10,1000)),vbes=(D(1,1000),flat(200,1000)),vces=(D(1,1000),flat(0,1000)),ft=(flat(0,100),flat(0,120)))),
    gaps=NOSW+'cib_pF: Not in the table.\ncob_vs_vcb: The curve lies at three times the 5 pF of the table; not taken over.\nvbe_on_vs_ic: Drawn on a linear current axis up to 1 A, which hides the small currents; not taken over.')
cj('C193745','B, Oct 2014',cj23(2),'140 V 600 mA NPN high-voltage transistor in SOT-23',f"""L 1 ceo 140 cbo 160 ebo 6 ic 600
T 1 pd //.225 ja //556 tj - 150 | {AIR}
H 1 V5 1:60// 10*:60//250 50:20//
S 1 10,1://.15 50,5://.25
B 1 10,1://1 50,5://1.2
I 1 cbo 100://100 ebo 4://50""",'MMBT5550 (JSCJ)',gaps=NOFIG+NOSW+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nft_MHz cob_pF cib_pF: Not in the table.')
cj('C62673','D, Aug 2015',cj23(3),'60 V 1 A NPN transistor in SOT-23',f"""L 1 ceo 60 cbo 120 ebo 6 ic 1000
T 1 pd //.35 ja //357 tj - 150 | {AIR}
H 1 V2 100:135//600 1000:81//
S 1 1000,50://.3
B 1 1000,50://1.2
O 1 V2 50:.6//.7
F 1 100,2,100:100//
C 1 ob 10://19
I 1 cbo 60://100 ebo 6://100""",'MMBT1616A (JSCJ)',figs=curves(2,'hfe@10 - - ft cap@1 vbeon@600',dict(hfe=2,ft=2),20,mv='vces vbes vbeon',
    ends=dict(hfe=(D(1,1000),D(10,1000)),vbes=(D(.1,1000),flat(0,1000)),ft=(flat(5,100),flat(0,250)),cap=(D(.1,20),D(1,1000)),vbeon=(flat(200,1000),D(.1,1000)))),
    gaps=NC+'vce_sat_vs_ic: The lines of the figure run together with its grid; not taken over.',notes=['Sold in gain groups Y (135 to 270), G (200 to 400) and L (300 to 600); the limits here span all of them.'])
cj('C8538','A, May 2011',cj23(),'30 V 20 mA 550 MHz NPN radio-frequency transistor in SOT-23',f"""L 1 ceo 30 cbo 40 ebo 4 ic 20
T 1 pd //.1 tj - 125 | {AIR}
H 1 V6 1:40//200
ft_MHz|1|/550/|1|IC 1 mA, VCE 6 V
crss_pF|1|/.7/|1|reverse transfer capacitance Cre, VCB 6 V, IE 0, 1 MHz
nf_100MHz_dB|1|/2.5/5|1|IC 1 mA, VCE 6 V, 100 MHz
I 1 cbo 18://500 ebo 4://500""",'2SC2714 (JSCJ)',gaps=NOTHETA+NOFIG+NOSW+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio: The sheet of this radio-frequency transistor gives no saturation voltage.\nvbe_on_V: Not in the table.\ncob_pF cib_pF: The table gives the reverse transfer capacitance only (crss_pF).',notes=['Sold in gain groups R (40 to 80), O (70 to 140) and Y (100 to 200); the limits here span all of them.'])
cj('C2975733','Version 1.0, 2021-07-01',six('SOT-563 (JSCJ)',[1.6,1.2,.6],(.3,.3),1.4,.5,'p. 3 suggested pad layout: pads 0.3 x 0.3, pitch 0.5, rows 1.4 apart; same page: outline (middles of D and E1, maximum of A); p. 1 circuit','E1 B1 C2 E2 B2 C1'.replace('B1','B1_(input,_through_R1)').replace('B2','B2_(input,_through_R1)')),
    'Two 50 V 100 mA NPN transistors with built-in 10 k ohm series and 10 k ohm base-emitter resistor in SOT-563',"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|IC(max) as printed
io_max_A|2|//50|.001|output current of the whole part
vi_fwd_max_V|2|//40|1|input, forward: across R1 and the base
vi_rev_max_V|2|//10|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //.15 tj -55 150 | TA not stated, the sheet states no board
hfe_ratio|2|30//|1|IC 5 mA, VCE 5 V
vce_sat_V|2|//.3|1|IC 10 mA, IB 0.5 mA into the input pin
"""+VI.format(pg=2,off=.5,on='3.0',onv=.3,onma=10)+"""
ii_mA|2|//.88|1|input current, input 5 V
iceo_nA|2|//500|1|VCE 50 V, input at 0 V
r1_kohm|2|7/10/13|1|built in, from the input pin to the base
r2_kohm|2|/10/|1|built in, from the base to the emitter; from r1_kohm and r1_r2_ratio, typical
r1_r2_ratio|2|0.8/1/1.2|inv|R1 divided by R2; the sheet prints R2/R1 0.8, 1, 1.2
ft_MHz|2|/250/|1|IE 5 mA, VCE 10 V, f 100 MHz""",'AD-EMH11',gaps=BIASED+NOTHETA+NOSW+NOFIG,notes=[WHOLE]+TWO,family='JSCJ digital transistors, EMH11: R1 10 k ohm, R2 10 k ohm')

# ---- Nexperia resistor-equipped transistors with unequal resistors, and two more with equal ones
FRONT = 'Page numbers count the notice page the distributor put in front of the sheet: page 2 here is page 1 of 17.'
for code,rev,name,r1,r2,ratio,vin,vrev,hfe,at,sat,off,on,iceo,iebo,cob,x0,top,fig in (
    ('C406040','Rev. 7, 21 December 2011','PDTC123J','1.54/2.20/2.86',47,'17/21/26',12,5,(100,10),'5,.25',.1,(.5,.6),(1.1,.75,5),(1,1000),180,2.5,-1,3,1),
    ('C183011','Rev. 11, 9 December 2011','PDTC143X','3.3/4.7/6.1',10,'1.7/2.1/2.6',20,7,(50,10),'10,.5',.1,(.3,.9),(2.5,1.5,20),(1,1000),600,2.5,0,3,1),
    ('C513115','Rev. 5, 18 November 2011','PDTA114Y','7/10/13',47,'3.7/4.7/5.7',40,6,(100,5),'5,.25',.1,(.5,.7),(1.4,.8,1),(1,1000),150,3,-1,7,2),
    ('C426848','Rev. 5, 21 December 2011','PDTA123J','1.54/2.20/2.86',47,'17/21/26',12,5,(100,10),'5,.25',.1,(.5,.6),(1.1,.75,5),(1,1000),180,3,-1,9,1),
    ('C179407','Rev. 8, 25 November 2011','PDTA124E','15.4/22/28.6',22,'0.8/1/1.2',40,10,(60,5),'10,.5',.15,(.8,1.1),(2.5,1.7,5),(100,1),180,3,-1,6,2),
    ('C75552','Rev. 8, 8 December 2011','PDTA143E','3.3/4.7/6.1',4.7,'0.8/1/1.2',30,10,(30,10),'10,.5',.15,(.5,1.1),(2.5,1.9,20),(1,1000),900,3,0,8,0),
    ('C75553','Rev. 7, 5 December 2011','PDTA143Z','3.3/4.7/6.1',47,'8/10/12',30,5,(100,10),'5,.25',.1,(.5,.6),(1.3,.9,5),(1,1000),170,3,-1,8,0)):
    f = 0 if fig==0 else 1
    pg = ((6,7+f,0),(7,7+f,1),(8,8+f,0),(10,8+f,2),(11,8+f,3)) if fig==2 else ((6,8+f,0),(7,8+f,1),(8,8+f,2),(10,9+f,0),(11,9+f,1))
    ndig(code,rev,{name+t:v for t,v in n3case(10 if fig!=1 else 11,11+f,2+f,name=='PDTA124E').items()},name[3]=='A',r1,vin,100,hfe,sat,off,on,iceo,iebo,cob,180 if name[3]=='A' else 230,(3+f,4+f,7+f),
        ndfigs(*pg,x0=x0,top=top),r2,ratio,vrev,at,[FRONT] if f else [],10 if name[4:]=='123J' else None)

# ---- Diodes Incorporated, further sheets
TOTALS2 = 'storage_time_ns fall_time_ns: The sheet gives the total turn-on and turn-off times only (t_on_ns, t_off_ns).\n'
def zx(vce,sat,hfe,top,volts=(.3,1.6),von=(.3,1.5)):
    A = D(.001,20,)
    return [G('vces',5,1,10,'100 . -55',10,(A,flat(0,.6)),label='VCE(SAT) v IC',x=1),G('hfe',5,2,1,'100 . -55',.1,(A,flat(0,top)),label='hFE v IC, axis of the typical gain',x=1),
        G('vbes',5,3,10,'-55 . 100',.1,(A,flat(*volts)),label='VBE(SAT) v IC',x=1),G('vbeon',5,4,1,'-55 . 100',.1,(A,flat(*von)),label='VBE(ON) v IC',x=1)]
di('C3199883','DS41628 Rev. 1-2, May 2019',d23(6,True),'60 V 5 A low-saturation NPN transistor in SOT-23',"""L 2 ceo 60 cbo 140 ebo 7 ic 5000 icm 12000 ib 1000
vcev_max_V|2|//140|1|collector to emitter, -1 V < VBE < 0.3 V
T 2 pd //1.0 ja //125 tj -55 150 | FR-4 board 18 x 18 mm, 2 oz copper
pd_30mm_W|2|//1.2|1|TA 25 C, 30 x 30 mm, 2 oz copper
theta_ja_30mm_K_W|2|//104|1|junction to ambient, 30 x 30 mm, 2 oz copper
I 4 cbo 110://50 ebo 6://10
H 4 V1 10p:100/220/ 2000p*:100/200/300 5000p:40/65/ 10000p:15/25/
S 4 1000p,100:/.035/.045 100p,5:/.015/.03 1000p,50:/.04/.055 2000p,50:/.085/.11 5000p,250:/.145/.17 6000p,300:/.17/.21
B 4 5000p,250:/.92/1.0
O 4 V1 5000p:/.85/.95
C 4 ob 10:/28/
F 4 100,10,50:/130/
t_on_ns|4|/33/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/668/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'ZXTN2018FQTA',figs=zx(1,10,1,280),gaps=TOTALS2+NOCAP+'cob_vs_vcb: The sheet draws no capacitance.')
di('C326515','DS33660 Rev. 3-2, December 2015',dict(name='SOT-223 (Diodes SOT223)',body_mm=[6.5,3.5,1.65],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.2,1.2,1.6],[2,0,3.2,1.2,1.6],[3,2.3,3.2,1.2,1.6],[4,0,-3.2,3.3,1.6]],note=TOP,
    loc='p. 6 suggested pad layout: leads 1.20 x 1.60 at pitch 2.30, tab 3.30 x 1.60, rows 6.40 between centres, 8.00 over all; same page: outline (body middles, height maximum); p. 1 pin-out top view'),'60 V 6 A low-saturation NPN transistor in SOT-223',"""L 2 ceo 60 cbo 150 ebo 7 ic 6000 icm 20000
T 2 pd //3.0 ja //42 js //8.8 tj -55 150 | FR-4 board 52 x 52 mm, 2 oz copper
pd_25mm_W|2|//1.6|1|TA 25 C, FR-4 board 25 x 25 mm, 1 oz copper
theta_ja_25mm_K_W|2|//78|1|junction to ambient, FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 120://50 ebo 6://10
H 4 V1 10p:100/200/ 2000p*:100/200/300 5000p:55/105/ 10000p:20/40/
S 4 1000p,100:/.045/.06 100p,5:/.02/.03 1000p,50:/.05/.07 2000p,50:/.1/.135 6000p,300:/.21/.26
B 4 6000p,300:/1/1.1
O 4 V1 6000p:/.94/1.05
C 4 ob 10:/31/
F 4 100,10,50:/130/
t_on_ns|4|/42/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/760/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'ZXTN2010GTA',figs=zx(1,10,1,250),gaps=TOTALS2+NOCAP+'cob_vs_vcb: The sheet draws no capacitance.')
AXO = 'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: The numbers of the axes are drawn as outlines the reader cannot read; not taken over.\ncob_vs_vcb: The sheet draws no capacitance.\n'
di('C443628','DS33721 Rev. 7-2, December 2013',d23(6),'40 V 1 A low-saturation PNP transistor in SOT-23',"""L 2 ceo 40 cbo 40 ebo 7 ic 1000 icm 2000 ib 200
T 2 pd //.31 ja //403 js //350 tj -55 150 | FR-4 board, minimum recommended pad layout
pd_15mm_W|2|//350|.001|TA 25 C, FR-4 board 15 x 15 mm, 1 oz copper
theta_ja_15mm_K_W|2|//357|1|junction to ambient, FR-4 board 15 x 15 mm, 1 oz copper
I 4 cbo 30://100 ebo 5.6://100 ces 30://100
H 4 V5 1p:300// 100p*:300//800 500p:250// 1000p:160// 2000p:30//
S 4 1000p,100://.5 100p,1://.2 500p,20://.35
B 4 1000p,100://1.1
O 4 V5 1000p://1.0
C 4 ob 10://10
F 4 50,10,100:150/300/
W 4 typ 34.9 19.2 249 62 | VCC 10 V, IC 500 mA, IB1 = IB2 = 25 mA""",'ZXTP2041FTA','P',gaps=AXO+NOCAP)
di('C5249004','DS33240 Rev. 5-2, December 2014',d23(6),'100 V 1 A low-saturation PNP transistor in SOT-23',"""L 2 ceo 100 cbo 100 ebo 7 ic 1000 icm 2500 ib 500
T 2 pd //.625 ja //200 js //194 tj -55 150 | FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 80://100 ebo 5.6://100 ces 80://100
H 4 V10 10p:300/475/ 100p*:300/450/ 500p:250/375/ 1000p:/250/ 1500p:/30/
S 4 500p,50:/.125/.2 100p,10:/.05/.08 1000p,150:/.21/.33
B 4 1000p,150:/.89/1.0
O 4 V10 1000p:/.71/1.0
C 4 ob 10:/13/20
F 4 50,10,100:150/200/
t_on_ns|4|/50/|1|VCC 50 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|4|/760/|1|VCC 50 V, IC 500 mA, IB1 = IB2 = 50 mA""",'FMMT723TA','P',gaps=PICS+TOTALS2+NOCAP)
di('C156320','DS30373 Rev. 8-2, November 2013',d363(4),'Two 45 V 100 mA PNP transistors in SOT-363',"""L 2 ceo 45 cbo 50 ebo 5 ic 100 icm 200
T 2 pd //.2 ja //625 tj -55 150 | FR-4 board, minimum recommended pad layout
H 2 V5 2p:220//475
S 2 10p,.5://.1 100p,5://.4
B 2 10p,.5:/.7/
O 2 V5 2p:.58/.665/.75
C 2 ob 10:/2/3 ib .5:/11/
F 2 10,5,100:100//
I 2 cbo 30://15 ebo 5://100""",'BC857BS-7-F','P',figs=[G('hfe',3,1,5,'150 . -50',5,(D(1,100),D(1,1000)),label='Fig. 2',**RIB),G('vces',3,2,20,'150 . -50',10,(D(.1,1000),flat(0,.5)),label='Fig. 3',**RIB),G('ft',3,3,5,'.',None,(D(1,100),D(10,1000)),label='Fig. 4',**RIB)],
  gaps=NOSW+'cob_vs_vcb: The sheet draws no capacitance.\nvbe_on_vs_ic: The sheet draws no base voltage.',notes=TWO)
di('C155305','DS30311 Rev. 15-2, June 2022',six('SOT-363 (Diodes SOT363)',[2.15,1.3,1.0],(.42,.6),1.9,.65,'p. 5 suggested pad layout: pads 0.42 x 0.60, pitch 0.65, 1.30 between the rows, 2.50 over all; same page: outline (typical, height maximum A2); p. 1 device schematic and pin-out','B2 B1 C1 E1 E2 C2'),
  'Matched pair of 40 V 200 mA NPN transistors in SOT-363',"""L 2 ceo 40 cbo 60 ebo 6 ic 200
T 2 pd //.2 ja //625 tj -65 150 | total device, FR-4 board, minimum recommended pad layout
icex_nA|3|//50|1|VCE 30 V, VEB(off) 3 V
H 3 V1 .1p:40// 1p:70// 10p*:100//300 50p:60// 100p:30//
S 3 10p,1://.2 50p,5://.3
B 3 10p,1:.65//.85 50p,5://.95
C 3 ob 5://4 ib .5://8
F 3 10,20,100:300//
W 3 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
nf_dB|3|//5|1|IC 100 uA, VCE 5 V, RS 1 k ohm, 1 kHz
hfe_match_pct|3|/1/2|1|difference of the two gains, IC 2 mA, VCE 5 V
vbe_match_mV|3|/1/2|1|difference of the two VBE, IC 2 mA, VCE 5 V""",'DMMT3904W-7-F',gaps='vbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.\nhfe_vs_ic vce_sat_vs_ic cob_vs_vcb: The reader cannot match the axes of these figures with their grids; not taken over.\n')
di('C154733','DS30437 Rev. 7-2, July 2017',six('SOT-26 (Diodes SOT26, SC74R)',[3.0,1.6,1.3],(.55,.8),2.4,.95,'p. 4 suggested pad layout: pads 0.55 x 0.80, pitch 0.95, 1.60 between the rows, 3.20 over all; same page: outline (typical, height maximum A2); p. 1 pin-out top','C1 B1 B2 C2 E2 E1'),
  'Matched pair of 150 V 200 mA PNP high-voltage transistors in SOT-26',"""L 2 ceo 150 cbo 160 ebo 5 ic 200
T 2 pd //.3 ja //417 tj -55 150 | total device, FR-4 board, minimum recommended pad layout
H 2 V5 1p:50// 10p*:60//240 50p:50//
S 2 10p,1://.2 50p,5://.5
B 2 10p,1://1 50p,5://1
C 2 ob 10://6
F 2 10,10,100:100//300
hfe_match_pct|2|/1/2|1|difference of the two gains, IC 10 mA, VCE 5 V
nf_dB|2|//8|1|IC 0.2 mA, VCE 5 V, RS 10 ohm as printed, 1 kHz
I 2 cbo 120://50 ebo 3://50""",'DMMT5401-7-F','P',figs=[G('hfe',3,1,5,'150 . -50',10,(D(1,1000),D(1,10000)),label='Fig. 2',guide=dict(
      hfe_vs_ic_150C=[(1,221),(5,220),(10,217),(13.8,213),(21,209),(33,200),(41,188.8),(44.5,187),(59.9,140.7),(70,115),(80.9,90.7),(85,75.4),(92,57),(97,47.7),(102,39.8),(125,30.8),(152,24),(179,20.2),(209,17)],
      hfe_vs_ic=[(1,144),(10,146.5),(16.6,145),(25,145),(41,141),(60,125),(80,108),(103,91.9),(128.5,60.8),(164,36),(203,19.5)],
      hfe_vs_ic_m50C=[(1,92.5),(40,92.5),(55,93.5),(64,95.5),(80,97),(90,98),(100,94),(110,86),(118,76),(125,69),(132,60),(140,52),(157,42.7),(169,37),(187,31),(209,26.9)]),**RIB),
    G('vces',3,2,10,'150 . -50',10,(D(1,1000),D(.01,10)),label='Fig. 3',guide=dict(
      vce_sat_vs_ic_150C=[(1,.1015),(2,.098),(4.35,.0955),(10,.0957),(21,.107),(30,.118),(43,.1332),(67,.1693),(95.6,.213),(114.5,.2435),(127,.268),(138,.327),(149,.3695),(161.7,.479),(180.5,.6666),(191,.9595),(205,1.381)],
      vce_sat_vs_ic=[(1,.0823),(2,.0797),(5,.0775),(10,.0785),(20,.0865),(32,.0955),(42,.1037),(61,.1093),(76,.118),(91,.1464),(104,.1706),(112,.2),(131,.254),(146,.302),(161,.419),(179,.55),(191.4,.8),(199.5,1.169)],
      vce_sat_vs_ic_m50C=[(1,.0695),(1.8,.066),(3.6,.0638),(7.1,.0624),(9.7,.0655),(13,.069),(29.3,.0799),(53,.0903),(60,.095),(75,.099),(86,.1174),(94,.138),(105,.1661),(116.5,.2),(122,.228),(132,.262),(138,.302),(155,.374),(167.5,.5),(180.8,.617),(188,.79),(195,.94),(199.5,1.247)]),**RIB),
    G('vbeon',3,3,5,'-50 . 150',5,(D(.1,100),flat(.1,1)),label='Fig. 4',**RIB),G('ft',3,4,10,'.',2,(D(1,100),D(1,1000)),label='Fig. 5',**RIB)],gaps=NOSW+NOCAP+'cob_vs_vcb: The sheet draws no capacitance.')
di('C2974178','DS40350 Rev. 1-2, November 2017',d23(6,True),'120 V 1 A NPN transistor in SOT-23',"""L 2 ceo 120 cbo 140 ebo 7 ic 1000 icm 2000 ib 200
T 2 pd //.5 ja //250 js //197 tj -55 150 | FR-4 board 15 x 15 mm, 1 oz copper
I 4 cbo 120://100 ebo 5://100 ces 120://100
H 4 V10 1p:100// 250p*:100//300 500p:60// 1000p:20//
S 4 250p,25://.2 500p,50://.3
B 4 500p,50://1.1
O 4 V10 500p://1.0
C 4 ob 10://10
F 4 10,50,100:100//""",'FMMT494QTA',gaps=PICS+NOSW+NOCAP)
di('C526478','DS37024 Rev. 3-2, November 2020',S89D,'80 V 1 A NPN medium-power transistor in SOT-89',"""L 2 ceo 80 cbo 100 ebo 6 ic 1000 icm 2000 ib 100
T 2 pd //1 ja //125 js //13 tj -55 150 | FR-4 board 15 x 15 mm, 1 oz copper
pd_50mm_W|2|//2.0|1|TA 25 C, FR-4 board 50 x 50 mm, 1 oz copper
theta_ja_50mm_K_W|2|//60|1|junction to ambient, FR-4 board 50 x 50 mm, 1 oz copper
I 4 cbo 30://100 ebo 5://20
H 4 V2 5p:25// 150p*:100//250 500p:25//
S 4 500p,50://.5
O 4 V2 500p://1.0
C 4 ob 10://25
F 4 50,10,100:150//""",'BCX5616QTA',figs=[G('hfe',4,1,2,'150 85 . -55',.01,(D(.001,10),flat(0,250)),label='Fig. 2',x=1,guide=dict(
      hfe_vs_ic_150C=[(.001,242.5),(.005,237.7),(.02,234.8),(.05,230.7),(.08,227),(.0958,223),(.1034,218.7),(.1137,213),(.1195,209),(.1302,199),(.1421,190),(.1664,177),(.1684,172),(.1813,164),(.2031,150),(.2182,141.6),(.2442,128),(.2651,118.5),(.2854,111),(.3141,101),(.3326,96),(.3604,87),(.4374,71.4),(.4836,62),(.5488,55.9),(.5742,52),(.6787,45.5),(.8094,39.3),(.8255,36.7),(.9017,32.6),(1,29.5),(1.1,25),(1.228,22.7)],
      hfe_vs_ic_85C=[(.001,202),(.005,201),(.02,199.5),(.0415,198.7),(.0688,197.6),(.094,195.5),(.1067,194),(.1209,191),(.1334,188.5),(.1454,186.3),(.1522,183.5),(.166,176.5),(.1791,170),(.1881,162),(.2011,157.6),(.2206,148),(.2411,139),(.2661,129.3),(.2848,122.8),(.3076,115.5),(.3327,108.8),(.3625,99.4),(.4032,88),(.4561,76.6),(.5064,68.5),(.5491,62.9),(.6356,55),(.7072,48),(.7548,44.4),(.8253,40),(.9026,36),(1,31.8),(1.1,28.5),(1.2,25.5)],
      hfe_vs_ic=[(.001,154),(.01,153.6),(.04,152.8),(.07,151.3),(.0994,151),(.134,150.4),(.1555,147.5),(.1675,145),(.1828,142),(.1951,140.7),(.2214,134.7),(.2494,128.3),(.2768,124.2),(.3072,118),(.3368,111),(.3625,105),(.3974,98),(.4048,93.3),(.4563,81.9),(.5064,73.5),(.5491,67.9),(.603,64),(.635,59.5),(.6985,52),(.7337,52.5),(.7556,49.8),(.8094,47.7),(.8254,44.9),(.9026,40),(.9669,36),(1.028,33),(1.099,30.3),(1.184,28.3),(1.228,27)],
      hfe_vs_ic_m55C=[(.001,86.3),(.02,86.3),(.05,85.6),(.08,85),(.12,84.5),(.16,83.5),(.21,83),(.26,81.7),(.3,80.7),(.346,77.9),(.4078,71.7),(.449,67.9),(.5079,64),(.5422,60),(.5742,55.7),(.603,54.5),(.6667,50.2),(.7072,46.3),(.77,43),(.8263,41.2),(.882,39.3),(.9028,37),(.96,34),(1.028,30.5),(1.1,28),(1.2,26)]),**RIB),G('vbeon',5,0,2,'-55 . 85 150',.01,(D(.0001,10),flat(0,1.2)),label='Fig. 3',x=1,**RIB),G('vces',5,1,10,'150 85 . -55',1,(D(.0001,10),flat(0,.4)),label='Fig. 4',x=1,start=.0099,**RIB)],
  gaps=NOSW+'cib_pF cob_vs_vcb: Not in the table; the axis of the typical figure ends between two numbers, not taken over.',notes=['The pads of the suggested layout lie inside each other (lead and tab of the collector); not taken over as rectangles.','The curves of vce_sat_vs_ic (p. 5, Fig. 4) are drawn from 0.1 mA, but all four run together near 8 mA and part again to the left without labels; they are taken over from 10 mA.'])
def ddig(code,rev,package,case,n,pd,ja,board,parts,extra='',lead='',tail=''):
    """parts: {type: (R1, R2, forward, reverse input, IO, VI(off), typical, VI(on), typical, at IO, sat, II, gain, at IO)}"""
    for m,(r1,r2,vf,vr,io,off,offt,on,ont,onma,sat,ii,g,gma) in parts.items():
        two = 'Two ' if n==2 else ''
        di(code,rev,package,f"{two}50 V 100 mA NPN transistor{'s' if two else ''} with built-in {r1} k ohm series and {r2} k ohm base-emitter resistor in {case}",f"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|IC (Max) as printed
io_max_A|2|//{io}|.001|output current of the whole part
vi_fwd_max_V|2|//{vf}|1|input, forward: across R1 and the base
vi_rev_max_V|2|//{vr}|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //{pd} ja //{ja} tj -55 150 | {board}
hfe_ratio|{n+1}|{g}//|1|IC {gma} mA, VCE 5 V
vce_sat_V|{n+1}|/.1/.3|1|IC {sat[0]} mA, IB {sat[1]} mA into the input pin
"""+VI.format(pg=n+1,off=off,on=on,onv=.3,onma=onma)+(f"\nvi_off_typ_V|{n+1}|/{offt}/|1|VCE 5 V, IC 100 uA" if offt else '')+(f"\nvi_on_typ_V|{n+1}|/{ont}/|1|VCE 0.3 V, IC {onma} mA" if ont else '')+f"""
ii_mA|{n+1}|//{ii}|1|input current, input 5 V
iceo_nA|{n+1}|//500|1|VCE 50 V, input at 0 V
r1_kohm|1|/{r1}/|1|built in, from the input pin to the base; nominal{extra}
r2_kohm|1|/{r2}/|1|built in, from the base to the emitter; nominal
ft_MHz|{n+1}|/250/|1|IE 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor""",m,
        gaps=BIASED.replace('a figure of the sheet','drawn for other types or not taken over').replace('The sheet gives no capacitances.','Not in the table.')+NOSW+'hfe_vs_ic vce_sat_vs_ic cob_vs_vcb: '+tail,notes=[WHOLE],family=f'Diodes Incorporated digital transistors, {m[:-2]}: R1 {r1} k ohm, R2 {r2} k ohm')
SW = dict(zip('123',('B (input, through R1)','E','C')))
S10,S5 = ('10','0.5'),('5','0.25')
ddig('C260852','DS30329 Rev. 13-2, September 2018',{**d23(4),'pins':SW},'SOT-23',1,.2,625,'FR-4 board, minimum recommended pad layout',{
    'DDTC123ECA-7-F':(2.2,2.2,12,10,100,.5,1.1,3,1.9,20,S10,3.8,20,20),'DDTC143ECA-7-F':(4.7,4.7,30,10,100,.5,1.1,3,1.9,20,S10,1.8,20,10),'DDTC114ECA-7-F':(10,10,40,10,50,.5,1.1,3,1.9,10,S10,.88,30,5),
    'DDTC124ECA-7-F':(22,22,40,10,30,.5,1.1,3,1.9,5,S10,.36,56,5),'DDTC144ECA-7-F':(47,47,40,10,30,.5,1.1,3,1.9,2,S10,.18,68,5),'DDTC115ECA-7-F':(100,100,40,10,20,.5,1.1,3,1.9,1,S5,.15,82,5)},', p. 2: -30 to +30 %',tail='The sheet draws them for DDTC143ECA only, some with axes drawn as outlines; not taken over.')
ddig('C5245746','DS30421 Rev. 5-2, April 2015',six('SOT-563 (Diodes SOT563)',[1.6,1.2,.6],(.375,.5),1.7,.5,'p. 5 suggested pad layout: pads 0.375 x 0.5, pitch 0.5, 1.2 between the rows, 2.2 over all; same page: outline (typical, height K 0.60); p. 1 schematic diagram, top view','E1 B1_(input,_through_R1) C2 E2 B2_(input,_through_R1) C1'),'SOT-563',2,.15,833,'FR-4 board, recommended pad layout; the sheet does not say whether per transistor',{
    'DDC124EH-7':(22,22,40,10,30,.5,1.1,'3.0',1.9,5,S10,.36,56,5),'DDC144EH-7':(47,47,40,10,30,.5,1.1,'3.0',1.9,2,S10,.18,68,5),'DDC143EH-7':(4.7,4.7,30,10,100,.5,1.1,'3.0',1.9,20,S10,1.8,20,10),
    'DDC114YH-7':(10,47,40,6,70,.3,0,1.4,0,1,S5,.88,68,10),'DDC123JH-7':(2.2,47,12,5,100,.5,0,1.1,0,5,S5,3.6,80,10),'DDC114EH-7':(10,10,40,10,50,.5,1.1,'3.0',1.9,10,S10,.88,30,5)},tail='The sheet draws them for DDC143EH only; not taken over.')

# ---- Micro Commercial and KEC
MCC = 'Micro Commercial Components'
def mccfig(vce,top,vb,von,x=.1):
    L = lambda a:D(a,top)
    return [G('hfe',3,1,vce,'125 . -40',5,(L(x),D(10,1000)),label='Fig. 2',strokes=.5),G('vces',3,2,10,'125 . -40',top*.7,(L(1),D(.01,1)),label='Fig. 3',strokes=.5),
        G('vbes',3,3,10,'-40 . 125',10,(L(1),flat(0,vb)),label='Fig. 4',strokes=.5),*[G('vbeon',3,4,vce,q,x,(flat(0,von),D(.1,600 if top==600 else 100)),label='Fig. 5',strokes=.5,swap=True) for q,x in (('125 .',.6 if top==600 else .65),('x -40',.75 if top==600 else .8))]]
add(MCC,'lcsc/C194252','Rev.4-1, 08/26/2023',sot23('SOT-23 (MCC)',[2.92,1.3,1.0],(.8,.9),2.0,1.9,'p. 1 suggested solder pad layout: pads 0.8 x 0.9, 0.95 to each side of the middle, rows 2.0 apart; same page: outline (middles of A, C and H) and internal structure'),
  '40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 75 ebo 6
ic_max_A|1|//0.6|1|continuous
icm_A|1|//1.1|1|pulse of 40 us or less
T 1 pd //.35 ja //357 tj -55 150 | {AIR}
icex_nA|2|//10|1|VCE 60 V, VBE -3 V
H 2 V10 .1:35// 1:50// 10:75// 150*:100//300 500:40//
hfe_150mA_1V_ratio|2|50//|1|IC 150 mA, VCE 1 V
S 2 150,15://.3 500,50://1.0
B 2 150,15:.6//1.2 500,50://2.0
F 2 20,20,100:300//
C 2 ob 10://8 ib .5://45
nf_dB|2|//4|1|IC 100 uA, VCE 10 V, RS 1 k ohm, 1 kHz
W 2 max 10 25 225 60 | VCC 30 V, IC 150 mA, VBE -0.5 V, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA""",mccfig(10,600,1.0,1.0),'MMBT2222A-TP',gaps='cob_vs_vcb: The sheet draws no capacitance.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).')
add(MCC,'lcsc/C3200380','Rev. 4, 06/12/2023',six('SOT-363 (MCC)',[2.0,1.25,.95],(.4,.8),1.94,.65,'p. 1 suggested solder pad layout: pads 0.40 x 0.80, pitch 0.65, rows 1.94 apart; same page: outline (middles of H, B and K) and internal structure','E2 B2 C1 E1 B1 C2'),
  'Two 40 V 200 mA NPN switching transistors in SOT-363',f"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.2 ja //625 tj -55 150 | terminals kept at ambient temperature for the power; {AIR}
I 2 cbo 30://50 ceo 30://50 ebo 5://50
H 2 V1 10*:100//300 50:60//
S 2 50,5://.3
B 2 10,1:.65//.85 50,5://.95
F 2 10,20,100:300//
C 2 ob 5://4.0
W 2 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",mccfig(1,200,1.4,1.2),'MMDT3904-TP',gaps='cob_vs_vcb: The sheet draws no capacitance.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncib_pF: Not in the table.',notes=TWO)
KEC23 = dict(name='SOT-23 (KEC)',body_mm=[2.93,1.3,1.15],pins={'1':'E','2':'B','3':'C'},loc='p. 1 outline (nominal A and B; height middle of N with K) and pin list',note='The sheet counts the leads clockwise: seen from above with the collector on the upper side, 2 (base) is left and 1 (emitter) right, so they lie as in other makers\' SOT-23 parts, under other numbers.')
KA = 'on 99.5 % alumina 10 x 8 x 0.6 mm'
add('KEC','lcsc/C125315','Revision 2, 1999-05-04',{**KEC23,'body_mm':[2.93,1.3,1.3],'loc':'p. 1 outline (nominal A and B, maximum C) and pin list'},'{v} V 600 mA NPN switching transistor in SOT-23',"""L 1 ceo {v} cbo {cb} ebo {eb} ic 600
"""+f"T 1 pd //.35 tj - 150 | {KA}\n"+"""H 2 V10 .1:35// 1:50// 10:75// 150*:100//300 500:{h5}//
S 2 150,15://{s1} 500,50://{s2}
B 2 150,15:{b1} 500,50://{b2}
F 2 20,20,100:{f}//
C 2 ob 10://8 ib .5://{ci}
{more}""",[],{'KTN2222AS':dict(v=40,cb=75,eb=6,h5=40,s1=.3,s2=1,b1='.6//1.2',b2='2.0',f=300,ci=25,more="""I 2 cbo 60://10 ebo 3://10
icex_nA|2|//10|1|VCE 60 V, VEB(off) 3 V
nf_dB|3|//4|1|IC 100 uA, VCE 10 V, RG 1 k ohm, 1 kHz
W 3 max 10 25 225 60 | VCC 30 V, IC 150 mA, VBE(off) -0.5 V, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA""",gaps=''),
    'KTN2222S':dict(v=30,cb=60,eb=5,h5=30,s1=.4,s2=1.6,b1='//1.3',b2=2.6,f=250,ci=30,more='I 2 cbo 50://10',gaps='storage_time_ns fall_time_ns: The sheet gives switching times for KTN2222AS only.\n')},gaps=NOTHETA+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The curves of p. 4 and 5 do not say which of the two types they show; not taken over.')
add('KEC','lcsc/C220515','Revision 3, 2018-04-10',{**KEC23,'body_mm':[2.93,1.3,1.3],'loc':'p. 1 outline (nominal A and B, maximum C) and pin list'},'40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 600
T 1 pd //.35 tj - 150 | {KA}
icex_nA|2|//100|1|VCE 35 V, VEB 0.4 V
I 2 cbo 60://100 ebo 6://100
"""+"""H 2 V1 {h}
hfe_500mA_2V_ratio|2|{h5}//|1|IC 500 mA, VCE 2 V
S 2 150,15://.4 500,50://.75
B 2 150,15:.75//.95 500,50://1.2
F 2 20,10,100:{f}//
C 2 ob 5://6.5""",[],{'KN4400S':dict(h='1:20// 10:40// 150*:50//150',h5=20,f=200),'KN4401S':dict(h='.1:20// 1:40// 10:80// 150*:100//300',h5=40,f=250)},gaps=NOTHETA+NOSW+NOCAP+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The curves of p. 3 do not say which of the two types they show; not taken over.')

# ---- ST, UTC and Toshiba
A3 = D(.01,100)
add('STMicroelectronics','lcsc/C495229','Doc ID 11491 Rev 3, June 2009',dict(name='TO-220 (ST)',body_mm=[10.2,9.1,4.5],pins={'1':'B','2':'C','3':'E','tab':'C'},loc='p. 1 internal schematic with pin numbers; p. 9 outline: middles of E (10-10.4) and A (4.40-4.60), body height D 15.25-15.75 less H1 6.20-6.60',note='Through-hole; front view, leads down, 1 to 3 from left to right.'),
    '400 V 12 A high-voltage NPN switching transistor in TO-220',"""L 3 ceo 400 ebo 12 ic 12000 icm 24000 ib 6000 | pulse under 5 ms
vcev_max_V|3|//700|1|collector to emitter, VBE -1.5 V
T 3 pw //100 jc //1.25 tj - 150 | Tcase 25 C
H 4 V5 5000p:15//39 8000p*:10//30
S 4 5000p,1000://.9 4000p,800://.85 8000p,1600://1.25 12000p,3000://2.5
B 4 5000p,1000://1.2 8000p,1600://1.6
storage_time_ns|4|/1.6/2.5|1000|inductive load 200 uH, VCC 250 V, IC 5 A, IB1 1 A, IB2 -2 A
fall_time_ns|4|/60/110|1|inductive load 200 uH, VCC 250 V, IC 5 A, IB1 1 A, IB2 -2 A
storage_time_125C_ns|4|/2.3/|1000|inductive load 200 uH, VCC 125 V, IC 5 A, IB1 = -IB2 = 1.6 A, 125 C
fall_time_125C_ns|4|/110/|1|inductive load 200 uH, VCC 125 V, IC 5 A, IB1 = -IB2 = 1.6 A, 125 C
icev_nA|4|//10|1000|VCE 700 V, VBE -1.5 V, 25 C
iebo_nA|4|//10|1000|VEB 10 V, 25 C""",[G('hfe',5,3,5,'125 .',.1,(A3,D(1,100)),label='Figure 5',x=1),G('vces',5,4,5,'125 .',1,(A3,D(.01,10)),label='Figure 6',x=1),G('vbes',5,5,5,'. 125',1,(A3,flat(.4,1.4)),label='Figure 7',x=1)],
    'ST13009',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\nft_MHz cob_pF cib_pF: Not in the table.\ncob_vs_vcb: The sheet draws no capacitance.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.',notes=['Sold in gain groups L (15 to 31) and H (26 to 39) at 5 A, either of which may be delivered.'])
add('Unisonic Technologies','lcsc/C171548','QW-R211-013.I, 2016',None,'50 V 2 A NPN low-saturation transistor in {case}',"""L 2 ceo 50 cbo 50 ebo 5 ic 2000 ib 500
icm_A|2|//3|1|pulse of 16 ms or less, duty cycle 50 % or less
T 2 pd //{pd} tj - 150 | the sheet states no board
I 2 cbo 50://1000 ebo 5://1000
H 2 V2 500:70//240 1500:40//
S 2 1000,50://.5
B 2 1000,50://1.2
ft_MHz|2|/100/|1|IC 500 mA, VCE 2 V
C 2 ob 10:/30/
storage_time_ns|1|/1.0/|1000|from the list of features, conditions not stated there
t_on_ns|2|/0.1/|1000|VCC 30 V, 10 ohm load, IB1 = -IB2 = 50 mA""",[],
    {f'{t} (UTC)':dict(package=dict(name=f'{c} (UTC)',pins=dict(zip('123',b)),loc='p. 1 pin assignment',note='The sheet has no outline.'),case=c,pd=pd) for t,c,b,pd in (('2SC2655G-AE3-R','SOT-23','EBC',.35),('2SC2655G-AB3-R','SOT-89','BCE',.5),('2SC2655L-T9N-B','TO-92NL','ECB',.9))},
    gaps=NOTHETA+NOCAP+'fall_time_ns: The table gives the turn-on time only (t_on_ns).\nhfe_vs_ic: The lines of the figure run into its labels; not taken over.\nvce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The scales of the saturation figure are not drawn evenly and the base voltage is drawn on a linear current axis; not taken over. The sheet draws no capacitance.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).',
    notes=['Sold in gain groups O (70 to 140) and Y (120 to 240), whose letter stands in the order code after the G or L; the limits here span both.'])
add('Toshiba','lcsc/C2880440','Rev.6.0, 2021-07-06',dict(name='SOT-346 (Toshiba S-Mini, 2-3F1S)',body_mm=[2.9,1.5,1.1],pins=dict(zip('123','BEC')),loc='p. 1 pin list; p. 6 package dimensions'),'50 V 150 mA NPN transistor in SC-59',"""L 2 ceo 50 cbo 60 ebo 5 ic 150 ib 30
T 2 pd //.2 tj - 150 | FR-4 board 25.4 x 25.4 x 1.6 mm, copper pads 0.8 mm2 x 3
H 3 V6 2:70//700
S 3 100,10:/.1/.25
ft_MHz|3|80//|1|IC 1 mA, VCE 10 V
C 3 ob 10:/2.0/3.5
nf_dB|3|/1.0/10|1|IC 0.1 mA, VCE 6 V, RG 10 k ohm, 1 kHz
I 3 cbo 60://100 ebo 5://100""",[],'2SC2712 (Toshiba)',gaps=PICS+NOTHETA+NOSW+NOLAND+NOCAP+'vbe_on_V: Not in the table; the sheet draws the base voltage only.',notes=['Sold in gain groups O (70 to 140), Y (120 to 240), GR (200 to 400) and BL (350 to 700); the limits here span all of them.','Order codes ending in XGF or XHF are rated for 150 mW and 125 C only.'])
add('Toshiba','lcsc/C17442775','Rev.2.0, 2021-06-30',dict(name='SOT-363 (Toshiba US6, 1-2T1S)',body_mm=[2.0,1.25,.9],pins=dict(zip('123456',DUAL.split())),loc='p. 1 pin list; p. 6 package dimensions (nominal)',note=TOP),'Two 50 V 150 mA PNP transistors in SOT-363',"""L 2 ceo 50 cbo 50 ebo 5 ic 150 ib 30
T 2 pd //.2 tj - 150 | both transistors together, FR-4 board 25.4 x 25.4 x 1.6 mm, copper pads 0.32 mm2 x 6
H 2 V6 2:120//400
S 2 100,10:/.1/.3
ft_MHz|2|80//|1|IC 1 mA, VCE 10 V
C 2 ob 10:/4/7
I 2 cbo 50://100 ebo 5://100""",[],'HN1A01FU','P',gaps=PICS+NOTHETA+NOSW+NOLAND+NOCAP+'vbe_on_V: Not in the table; the sheet draws the base voltage only.',notes=['Sold in gain groups Y (120 to 240) and GR (200 to 400); the limits here span both.','Order codes ending in XGF or XHF are rated for 125 C only.'])

# ---- ROHM, two transistors in one case
CW = 'The sheet counts the leads of this case clockwise seen from above: lower side 3, 2, 1 and upper side 4, 5, 6 from left to right.'
def rohm6(k,page,inp=''):
    name,body,pins,note = {'EMT6':('SOT-563 (ROHM EMT6, SC-107C)',[1.6,1.2,.55],DUAL,TOP),'UMT6':('SOT-363 (ROHM UMT6, SC-88)',[2.0,1.25,1.0],DUAL,TOP),
        'SMT6':('SOT-457 (ROHM SMT6, SC-74)',[2.9,1.65,1.3],'C1 B2 E2 C2 B1 E1',CW),'TUMT6':('TUMT6 (ROHM)',[2.0,1.7,.85],DUAL,TOP)}[k]
    return dict(name=name,body_mm=body,pins={n:p+(inp if p[0]=='B' else '') for n,p in zip('123456',pins.split())},loc=f'p. 1 inner circuit; p. {page} dimensions (middles of D and E, maximum of A)',note=note)
IN1 = ' (input, through R1)'
RL6 = 'lands_mm: The sheet draws the areas where the leads lie and says that they are not a pattern of soldering pads.\n'
def r6(sheet,code,first,inp=''):
    return {t+s:dict(package=rohm6(k,first+i,inp),case=c,pd=pd,notes=[f'One transistor may take {per} mW at most (p. 2).']) for i,(t,s,k,c,pd,per) in enumerate(((f'EM{code}','','EMT6','SOT-563',150,120),(f'UM{code}','N','UMT6','SOT-363',150,120),(f'IM{code}','A','SMT6','SOT-457',300,200)))}
for code,sheet,r1,io,onma,ii,gi in (('H2','C123006','32.9/47/61.1',30,2,180,68),('H11','C510330','7/10/13',50,10,880,30)):
    typ = r1.split('/')[1]
    add('ROHM','lcsc/'+sheet,'20151001 Rev.002',None,f'Two 50 V 100 mA NPN transistors with built-in {typ} k ohm series and {typ} k ohm base-emitter resistor in '+'{case}',f"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|collector current of the built-in transistor
io_max_A|2|//{io}|.001|output current of the whole part
vi_fwd_max_V|2|//40|1|input, forward: across R1 and the base
vi_rev_max_V|2|//10|1|input, reverse: across R1 and R2 or the emitter junction
"""+"""pd_W|2|//{pd}|.001|both transistors together, TA 25 C, each terminal on a reference land
"""+f"""T 2 tj - 150
hfe_ratio|2|{gi}//|1|IC 5 mA, VCE 5 V
vce_sat_V|2|/100/300|.001|IC 10 mA, IB 0.5 mA into the input pin
"""+VI.format(pg=2,off=.5,on='3.0',onv=.3,onma=onma)+f"""
ii_mA|2|//{ii}|.001|input current, input 5 V
iceo_nA|2|//500|1|VCE 50 V, input at 0 V
r1_kohm|2|{r1}|1|built in, from the input pin to the base
r2_kohm|1|/{typ}/|1|built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio
r1_r2_ratio|2|0.8/1.0/1.2|inv|R1 divided by R2; the sheet prints R2/R1 0.8, 1.0, 1.2
ft_MHz|2|/250/|1|IE 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor""",[],r6(sheet,code,5,IN1),gaps=BIASED+NOTHETA+RL6+NOSW+'hfe_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC,notes=[WHOLE],family=f'ROHM digital transistors, two in one case, {code}: R1 {typ} k ohm, R2 {typ} k ohm')
add('ROHM','lcsc/C51585','20150515 Rev.003',None,'Two 50 V 150 mA PNP transistors in {case}',"""L 2 ceo 50 cbo 60 ebo 6 ic 150
pd_W|2|//{pd}|.001|both transistors together, TA 25 C, each terminal on a reference land
T 2 tj - 150
H 2 V6 1:120//560
S 2 50,5://.5
F 2 2,12,100:/140/
C 2 ob 12:/4/5
I 2 cbo 60://100 ebo 6://100""",[],r6('','T1',6),'P',gaps=PICS+NOTHETA+RL6+NOSW+NOCAP+'vbe_on_V: Not in the table.')
add('ROHM','lcsc/C122999','2014.10 Rev.C',None,'Two 20 V 600 mA NPN muting transistors with built-in 4.7 k ohm series resistor in {case}',"""L 2 ceo 20 cbo 20 ebo 12 ic 600
icm_A|2|//1|1|single pulse, 10 ms
pd_W|2|//{pd}|.001|both transistors together, TA 25 C, {board}
T 2 tj - 150
hfe_ratio|2|820//2700|1|IC 50 mA, VCE 5 V
vce_sat_V|2|/40/150|.001|IC 50 mA, IB 2.5 mA
I 2 cbo 20://500 ebo 12://500
r1_kohm|2|3.29/4.7/6.11|1|built in, from the input pin to the base; no base-emitter resistor
ron_typ_ohm|2|/0.55/|1|output ON resistance for small signals, input 5 V, RL 1 k ohm, 1 kHz
ft_MHz|2|/150/|1|IE 50 mA, VCE 10 V, f 100 MHz; of the built-in transistor""",[],{'IMH23':dict(package=rohm6('SMT6',6,IN1),case='SOT-457',pd=300,board='each terminal on a reference footprint')},
    gaps=NOTHETA+RL6+NOSW+'cob_pF cib_pF: The sheet gives no capacitances.\nvbe_on_V vbe_on_vs_ic: The base is behind R1.\nhfe_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC,notes=[WHOLE],family='ROHM digital transistors, two in one case, H23: R1 4.7 k ohm only')

# ---- Infineon and NXP radio-frequency transistors, Infineon digital transistor
RF8 = """L 1 ceo {v} cbo 20 ces 20 ebo 3 ic {ic} ib {ib}
pd_W|1|//{pd}|.001|TS {ts} C, on the collector lead at the soldering point
T 1 js //{js} tj - 150 | soldering point
hfe_ratio|2|70/100/140|1|IC 70 mA, VCE 8 V, pulsed
ft_MHz|3|{ft}|1000|IC 70 mA, VCE 8 V, f 500 MHz
cob_pF|3|{cb}|1|collector to base, VCB 10 V, 1 MHz, emitter grounded
cib_pF|3|/3.9/|1|emitter to base, VEB 0.5 V, 1 MHz, collector grounded
nf_900MHz_dB|3|/1.8/|1|IC 20 mA, VCE {nv} V, ZS for least noise, 900 MHz
nf_1800MHz_dB|3|/3/|1|IC 20 mA, VCE {nv} V, ZS for least noise, 1.8 GHz
I 2 cbo 10://{icbo}"""
ifx('C439780','2013-11-21',ifx23(7),'16 V 210 mA NPN radio-frequency transistor in SOT-23',RF8+'\ngain_max_900MHz_dB|4|/13/|1|largest available power gain, IC 70 mA, VCE 8 V, 900 MHz\ngain_max_1800MHz_dB|4|/8.5/|1|largest available power gain, IC 70 mA, VCE 8 V, 1.8 GHz',
  {'BFR106 (Infineon)':dict(v=16,ic=210,ib=21,pd=700,ts=76,js=105,ft='3.5/5/',cb='/0.85/1.2',nv=8,icbo=30)},gaps=RFG,notes=['The collector to emitter limit is 15 V at -55 C (p. 1).'])
ifx('C150924','2014-04-03',dict(name='SOT-89 (Infineon SOT89)',body_mm=[4.5,2.5,1.5],pins={'1':'B','2':'C','3':'E'},lands_mm=[[1,-1.5,1.75,.8,1.2],[2,0,1.25,.8,2.2],[2,0,-1.1,2.0,2.5],[3,1.5,1.75,.8,1.2]],
  loc='p. 6 foot print: pads 1 and 3 0.8 x 1.2, 0.7 from the 0.8 wide pad 2, which widens to 2.0 x 2.5 under the tab, 1.0 above the outer pads; same page: outline; p. 1 pin configuration',note=TOP),'15 V 120 mA NPN radio-frequency transistor in SOT-89',RF8,
  {'BFQ19S (Infineon)':dict(v=15,ic=120,ib=12,pd=1000,ts=85,js=65,ft='4/5.5/',cb='/1.05/1.35',nv=6,icbo=100)},gaps=RFG)
ifx('C3199325','2013-06-18',six('SOT-363 (Infineon SOT363)',[2.0,1.25,.9],(.3,.7),1.6,.65,'p. 5 foot print: pads 0.3 x 0.7, pitch 0.65, 0.9 between the rows, rows 1.6; same page: outline; p. 1 pin configuration','B1 E1 C2 B2 E2 C1'),
  'Two 12 V 20 mA NPN radio-frequency transistors in SOT-363',"""L 2 ceo 12 cbo 20 ces 20 ebo 2 ic 20 ib 2
pd_W|2|//175|.001|TS 83 C, on the collector lead at the soldering point
T 2 js //380 tj -55 150 | soldering point
hfe_ratio|2|70/100/140|1|IC 5 mA, VCE 8 V, pulsed
ft_MHz|3|6/8/|1000|IC 10 mA, VCE 8 V, f 500 MHz
cob_pF|3|/0.23/0.4|1|collector to base, VCB 10 V, 1 MHz, emitter grounded
cib_pF|3|/0.4/|1|emitter to base, VEB 0.5 V, 1 MHz, collector grounded
nf_900MHz_dB|3|/0.9/|1|IC 2 mA, VCE 8 V, ZS for least noise, 900 MHz
nf_1800MHz_dB|3|/1.2/|1|IC 2 mA, VCE 8 V, ZS for least noise, 1.8 GHz
I 2 cbo 10://100""",'BFS481 (Infineon)',gaps=RFG,notes=EACH[:1]+['The sheet does not say whether the power limit is for one transistor or for both.'])
SIGE = NOSW+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio vce_sat_vs_ic: The sheet of this radio-frequency transistor gives no saturation voltage.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n'
S343 = lambda loc,**k: dict(name='SOT-343 (Infineon SOT343)',body_mm=[2.0,1.25,.9],pins={'1':'B','2':'E','3':'C','4':'E'},loc=loc,**k)
ifx('C151512','Revision 1.1, 2013-08-05',S343('p. 26 foot print: pads 1, 3, 4 0.6 x 0.8, pad 2 0.9 x 0.8, 1.15 between the middles of pads 1 and 2, rows 1.6; same page: outline; p. 8 pins',lands_mm=[[1,-.65,.8,.6,.8],[2,.5,.8,.9,.8],[3,.65,-.8,.6,.8],[4,-.65,-.8,.6,.8]],note='Both emitter leads belong to the same transistor; pin 2 is the wide lead.'),
  '4 V 70 mA NPN SiGe radio-frequency transistor in SOT-343',"""L 9 ceo 4 cbo 13 ces 13 ebo 1.2 ic 70 ib 4
pd_W|9|//240|.001|TS 95 C, on the emitter lead at the soldering point
T 9 tj -55 150 | soldering point
theta_js_K_W|10|/230/|1|junction to soldering point
hfe_ratio|11|160/250/400|1|IC 35 mA, VCE 3 V, pulsed
ft_MHz|11|/45/|1000|IC 35 mA, VCE 3 V, f 1 GHz
cob_pF|11|/0.13/0.2|1|collector to base, VCB 3 V, VBE 0, 1 MHz, emitter grounded
cib_pF|11|/0.65/|1|emitter to base, VEB 0.5 V, VCB 0, 1 MHz, collector grounded
I 11 cbo 5://40""",'BFP760 (Infineon)',[ig('hfe',15,1,3,'.',None,('log!',1,100),('log!',100,1000),'Figure 5-3'),ig('vbeon',16,0,2,'.',None,flat(.5,.85),('log!',1e-4,100),'Figure 5-4',swap=True),ig('cob',20,0,'','cob_vs_vcb',None,flat(0,3),flat(0,.28),'Figure 5-11')],TS_+SIGE,
  notes=['The collector to emitter limit is 3.5 V at -55 C (p. 9).'])
ifx('C672126','Revision 3.0, 2024-07-01',S343('p. 1 pin configuration; p. 19 outline',note='Both emitter leads belong to the same transistor. The sheet refers to a web page for the footprint.'),
  '4.1 V 50 mA NPN SiGe radio-frequency transistor in SOT-343',"""L 3 ceo 4.1 cbo 4.8 ces 4.1 ic 50 ib 6
pd_W|3|//200|.001|TS 88 C, on the emitter lead at the soldering point
T 3 tj - 150 | soldering point
theta_js_K_W|4|/310/|1|junction to soldering point
hfe_ratio|5|110/180/270|1|IC 30 mA, VCE 3 V, pulsed
ft_MHz|5|/45/|1000|IC 30 mA, VCE 3 V, f 1 GHz
cob_pF|5|/0.08/|1|collector to base, VCB 3 V, VBE 0, 1 MHz, emitter grounded
cib_pF|5|/0.7/|1|emitter to base, VEB 0.4 V, VCB 0, 1 MHz, collector grounded
nf_900MHz_dB|7|/0.6/|1|IC 6 mA, VCE 3 V, ZS for least noise, 900 MHz
I 5 cbo 2://500""",'BFP640ESD (Infineon)',[ig('hfe',10,1,3,'.',None,('log!',.1,100),('log!',100,1000),'Figure 4'),ig('vbeon',11,0,2,'.',None,flat(.4,.9),('log!',1e-5,100),'Figure 5',swap=True),ig('cob',14,0,'','cob_vs_vcb',None,flat(0,4),flat(0,.2),'Figure 10')],
  'vebo_max_V: The rating table gives no reverse base voltage, only a base current of -10 mA to 6 mA.\n'+TS_+SIGE,notes=['The collector to emitter limit is 3.6 V at -55 C (p. 3).'])
ifx('C7425478','2011-08-19',None,'50 V 100 mA NPN transistor{two} with built-in 2.2 k ohm series and 47 k ohm base-emitter resistor in {case}',"""vceo_max_V|2|//50|1|collector to emitter
vcbo_max_V|2|//50|1|collector to base
ic_max_A|2|//100|.001|continuous
vi_fwd_max_V|2|//20|1|input, forward: across R1 and the base
vi_rev_max_V|2|//5|1|input, reverse: across R1 and R2 or the emitter junction
pd_W|2|//{pd}|.001|TS {ts} C, at the soldering point{per}
T 2 js //{js} tj - 150 | soldering point
hfe_ratio|3|70//|1|IC 5 mA, VCE 5 V, pulsed
vce_sat_V|3|//0.3|1|IC 10 mA, IB 0.5 mA into the input pin, pulsed
vi_off_V|3|//0.4|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_off_highest_V|3|//0.8|1|VCE 5 V, IC 100 uA; some parts are off up to this
vi_on_V|3|1.1//|1|VCE 0.3 V, IC 2 mA; the part is on at or above this; printed as a largest value
vi_on_lowest_V|3|0.5//|1|VCE 0.3 V, IC 2 mA; some parts are on from this
iebo_uA|3|//164|1|VEB 5 V, through both resistors
icbo_nA|3|//100|1|VCB 40 V
r1_kohm|3|1.5/2.2/2.9|1|built in, from the input pin to the base
r2_kohm|1|/47/|1|built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio
r1_r2_ratio|3|0.042/0.047/0.052|1|R1 divided by R2
ft_MHz|3|/170/|1|IC 10 mA, VCE 5 V, f printed as 1 MHz
cob_pF|3|/2/|1|collector to base, VCB 10 V, 1 MHz""",{'BCR108':dict(package=bcr(ifx23(8)),case='SOT-23',pd=200,ts=102,js=240,two='',per=''),'BCR108W':dict(package=bcr(ifx23(9,'SOT-323')),case='SOT-323',pd=250,ts=124,js=105,two='',per=''),
  'BCR108S':dict(package=bcr(six('SOT-363 (Infineon SOT363)',[2.0,1.25,.9],(.3,.7),1.6,.65,'p. 10 foot print: pads 0.3 x 0.7, pitch 0.65, rows 1.6; same page: outline; p. 1 pin configuration',DUAL)),case='SOT-363',pd=250,ts=115,js=140,two='s',per=', whole package')},
  gaps='vebo_max_V: The base is not a pin; the reverse limit of the input is vi_rev_max_V.\nvbe_on_V: The base is behind R1; the input voltages are vi_off_V and vi_on_V.\nvbe_on_vs_ic: The base is behind R1.\nhfe_vs_ic vce_sat_vs_ic: Five temperatures run together in the figure; not taken over.\ncob_vs_vcb: The sheet draws no capacitance.\ncib_pF: Not in the table.\n'+TS_+NOSW,notes=[WHOLE],family='Infineon digital transistors, BCR108: R1 2.2 k ohm, R2 47 k ohm')
add('NXP','lcsc/C3199902','Rev. 1, 13 January 2014',dict(name='SOT-23 (NXP SOT23)',body_mm=[2.9,1.3,1.0],pins=dict(zip('123','BEC')),loc='p. 2 pin list; p. 18 outline (middles)'),'16 V 80 mA NPN radio-frequency transistor in SOT-23',"""L 3 ceo 16 cbo 30 ebo 3 ic 80
pd_W|3|//450|.001|Tsp 87 C, at the solder point of the collector lead
T 3 tj -40 150 | junction
theta_js_K_W|4|/140/|1|junction to solder point
hfe_ratio|4|60/95/200|1|IC 15 mA, VCE 8 V
ft_MHz|4|/11/|1000|IC 25 mA, VCE 8 V, f 900 MHz
cob_pF|4|/0.74/|1|collector capacitance, VCB 8 V, 1 MHz
cib_pF|4|/0.98/|1|emitter capacitance, VEB 0.5 V, 1 MHz
crss_pF|4|/0.48/|1|feedback capacitance, VCE 8 V, 1 MHz
nf_900MHz_dB|5|/0.6/|1|IC 1 mA, VCE 8 V, source for least noise, 900 MHz
gain_max_900MHz_dB|5|/18/|1|largest power gain, IC 15 mA, VCE 8 V, 900 MHz""",[],'BFU550A (NXP)',gaps=TS_.replace('refers to an application note','leaves the rest to the board').replace(' for the rest','')+NOSW+NOLAND+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio vbe_on_V vce_sat_vs_ic: The sheet of this radio-frequency transistor gives no saturation or base voltage in its tables, and draws no saturation voltage.\nhfe_vs_ic vbe_on_vs_ic cob_vs_vcb: Drawn (Fig. 3 to 5 and 8); not taken over.',
  notes=['The sheet recommends to stay below 12 V collector to emitter, 24 V collector to base, 2 V emitter to base and 50 mA (p. 3); the limits here are the absolute ones.'])

# ---- MDD, LRC, Semtech, Kexin, PJSEMI, YFW and JSCJ
add('MDD','lcsc/C364311','Rev. 2024A2',sot23('SOT-23 (MDD)',[2.9,1.4,1.4],(.8,.9),2.0,1.9,'p. 3 suggested pad layout: pads 0.8 x 0.9, 0.95 from the middle, rows 2.0; p. 3 outline (middles of D and E, height maximum A); p. 1 pin list'),'40 V 200 mA PNP switching transistor in SOT-23',f"""L 1 ceo 40 cbo 40 ebo 5 ic 200
T 1 pd //.2 ja //625 tj - 150 | {AIR}
H 1 V1 10p*:100//300 50p:60//
hfe_100mA_ratio|1|30//|1|IC 100 mA, VCE 2 V
S 1 50p,5://.3
B 1 50p,5://.95
F 1 10,20,100:300//
I 1 cbo 40://100 ebo 5://100
icex_nA|1|//50|1|VCE 30 V, VBE(off) 3 V
W 1 max 35 35 225 75 | VCC 3 V, IC 10 mA, VBE(off) 0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",curves(2,'hfe@3 vces@3 - vbeon@.6 ft',dict(hfe=1,ft=20),mv='vces',ends=dict(hfe=(('log!',.1,200),flat(0,300)),vces=(('log!',1,200),('log!',10,500)),vbeon=(flat(.2,1.2),('log!',.1,100)),ft=(('log!',1,50),('log!',200,600)))),'MMBT3906 (MDD)','P',
  gaps='cob_pF cib_pF: Not in the table; the sheet draws typical curves only.\ncob_vs_vcb: Drawn (p. 2); the reader finds no frame for the figure.',notes=['Sold in gain groups L (100 to 200) and H (200 to 300) at 10 mA; the limits here are those of the whole type.'])
LX = lambda lo:(loose(lo,1),)
LRC23 = sot23('SOT-23 (LRC, TO-236)',[2.9,1.3,1.0],(.8,.9),2.0,1.9,'p. 5 soldering footprint: pads 0.8 x 0.9, 0.95 from the middle, rows 2.0; same page: outline (nominal); p. 1 pin drawing')
add('LRC','lcsc/C383299','Rev. B, Mar 2016',LRC23,'40 V 200 mA NPN switching transistor in SOT-23',"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.225 ja //556 tj -55 150 | FR-5 board 1.0 x 0.75 x 0.062 inch
H 2 V1 .1p:40// 1p:70// 10p*:100//300 50p:60// 100p:30//
S 2 10p,1://.2 50p,5://.3
B 2 10p,1://.85 50p,5://.95
F 2 10,20,100:300//
C 2 ob 5://4 ib .5://8
icex_nA|2|//50|1|VCE 30 V, VEB 3 V
W 2 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",[G('hfe',3,1,1,'150 . -55',3,(loose(.1,200),flat(0,400)),label='DC Current Gain'),
  G('vces',3,2,10,'150 . -55',.4,(loose(.001,1),flat(0,2.5)),label='VCE(sat) vs. IC',x=1),G('vbes',3,3,10,'-55 . 150',.01,(loose(1e-4,1),flat(0,1.4)),label='VBE(sat) vs. IC',x=1),G('vbeon',4,0,1,'-55 . 150',.01,(loose(1e-4,1),flat(0,1.4)),label='VBE(on) vs. IC',x=1)],'LMBT3904LT1G',
  gaps='cob_vs_vcb: Drawn (p. 3); the reader cannot match the axis of the voltage; not taken over.')
add('LRC','lcsc/C5383080','Rev. D, Nov. 2022',six('SOT-363 (LRC SC88)',[2.0,1.25,1.1],(.3,.66),1.84,.65,'p. 5 soldering footprint: pads 0.30 x 0.66, pitch 0.65, 2.50 over all, hence rows 1.84; same page: outline (nominal, height maximum A); p. 1 schematic',DUAL),'Two 65 V 100 mA PNP transistors in SOT-363',"""L 1 ceo 65 cbo 80 ebo 5 ic 100
T 1 pd //.25 ja //500 tj -55 150 | FR-4 board 30 x 25 x 1.6 mm
H 2 V5 .01:/320/ 2*:220/290/475
S 2 10,.5://.3 100,5://.65
B 2 10,.5:/.7/ 100,5:/.9/
O 2 V5 2*:.6//.75 10://.82
C 2 ob 10://4.5
F 2 10,5,100:100//
I 2 cbo 30://15
nf_dB|2|//10|1|IC 0.2 mA, VCE 5 V, RS 2 k ohm, 1 kHz, 200 Hz wide""",[G('hfe',3,0,5,'150 . -55',.002,(loose(1e-4,1),flat(0,600)),label='HFE vs. IC',x=1),G('vbeon',3,3,5,'-55 . 150',.01,(loose(1e-4,1),flat(0,1.2)),label='VBE(on)',x=1),G('vbes',4,0,10,'-55 . 150',.01,(loose(1e-4,1),flat(0,1.2)),label='VBE(sat)',x=1),
  G('cap',4,2,'','',1,(loose(.1,100),flat(0,16)),label='Capacitance')],'LBC856BDW1T1G','P',gaps=NOSW+'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvce_sat_vs_ic: Drawn (p. 4); the labels do not tell which curve belongs to which temperature; not taken over.',
  notes=EACH+['The sheet does not say whether the power limit is for one transistor or for both. It calls the transistor on pins 3, 4 and 5 Q1.'])
SEM = lambda case,p='p. 1 pin list':dict(name=case,pins=dict(zip('123','BEC')),loc=p,note='The sheet has no outline drawing.')
add('Semtech','lcsc/C85076','Rev. 01, 13/09/2016',SEM('SOT-23 (Semtech TO-236)'),'{v} V 500 mA PNP transistor in SOT-23',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 500
T 1 pd //.3 tj - 150 | {AIR}
H 1 V1 100*:{{h}} 500:40//
S 1 500,50://.7
O 1 V1 500://1.2
F 1 10,5,50:80//
C 1 ob 10:/9/
I 1 cbo 20://100 ebo 5://100""",[],{f'{t}-{g} (Semtech)':dict(v=v,cb=cb,h=h) for t,v,cb in (('BC807',45,50),('BC808',25,30)) for g,h in ((16,'100//250'),(25,'160//400'),(40,'250//600'))},'P',gaps=NOFIG+NOTHETA+NOSW+NOCAP+'lands_mm body_mm: The sheet has no drawing.\n')
add('Semtech','lcsc/C2691699','Rev. 01, 25/04/2016',SEM('SOT-323 (Semtech)'),'25 V 50 mA NPN radio-frequency transistor in SOT-323',f"""L 1 ceo 25 cbo 40 ebo 5 ic 50
T 1 pd //.2 tj - 150 | {AIR}
H 1 V6 1:82//180
S 1 10,1://.3
F 1 1,6,100:150/300/
C 1 ob 6:/1.3/2.2
I 1 cbo 24://500 ebo 3://500""",[],'MMBTSC4098W',gaps=NOFIG+NOTHETA+NOSW+NOCAP+'vbe_on_V: Not in the table.\nlands_mm body_mm: The sheet has no drawing.\n')
add('Kexin','lcsc/C489332','undated; copy of LCSC part page C489332',dict(name='SOT-89 (Kexin)',body_mm=[4.5,2.5,1.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 outline and pin list'),'{v} V 1 A NPN transistor in SOT-89',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 1000 icm 1500
ibm_A|1|//0.2|1|peak base current
T 1 pd //1.3 ja //94 js //14 tj - 150 | {AIR}
H 2 V2 5:63// 150*:{{h}} 500:40//
S 2 500,50://.5
O 2 V2 500://1
F 2 10,5,100:/130/
I 2 cbo 30://100 ebo 5://100""",[],{f'{t}{g} (Kexin)':dict(v=v,cb=cb,h=h) for t,v,cb,gs in (('BCX54',45,45,(0,)),('BCX55',60,60,(0,)),('BCX56',80,100,(0,1,2))) for g,h in [(('','63//250'),('-10','63//160'),('-16','100//250'))[i] for i in gs]},
  gaps='hfe_vs_ic: '+PIC+'\nvce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the gain only.\ncob_pF cib_pF: Not in the table.\n'+NOSW+NOLAND)
cj('C686649','Rev. 1.0, Apr-2019',dict(name='SOT-23 (PJSEMI)',body_mm=[2.9,1.3,1.15],pins=dict(zip('123','BEC')),loc='p. 1 pin drawing; p. 4 outline (D and E typical, A maximum)'),'100 V 1 A NPN transistor in SOT-23',f"""L 1 ceo 100 cbo 120 ebo 5 ic 1000
T 1 pd //.25 tj -55 150 | {AIR}
H 2 V10 1:100// 250*:100//300 500:60// 1000:20//
S 2 500,50://.3 1000,100://.6
B 2 1000,100://1.15
F 2 50,10,100:150//
C 2 ob 10://10
vbe_on_V|2|//1|1|IC 1 A, VCE printed as "10 A"
I 2 cbo 100://100 ces 100://100 ebo 4://100""",'FMMT493 (PJSEMI)',figs=curves(3,'hfe@10 vbes@10 vces@500 ft vbeon@650',10,mv='vces vbes vbeon'),gaps=NOTHETA+NOSW+NOCAP+NOLAND+'cob_vs_vcb: The sheet draws no capacitance.\n',maker='PJSEMI')
add('YFW','lcsc/C55073088','Rev. BDZHJ',dict(name='SOT-223 (YFW)',body_mm=[6.5,3.5,1.8],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.2,1.2,1.5],[2,0,3.2,1.2,1.5],[3,2.3,3.2,1.2,1.5],[4,0,-3.2,3.3,1.5]],note=TOP,
    loc='p. 3 recommended mounting pad: pins 1.2 x 1.5 at 2.3 pitch, tab 3.3 x 1.5, 6.4 between the rows; same page: outline (body middles, height maximum A); p. 1 pin list'),'100 V 3 A NPN power transistor in SOT-223',"""L 1 ceo 100 cbo 100 ebo 5 ic 3000 icm 5000
T 1 pd //2 tj - 150 | the sheet states neither the board nor a case temperature
H 1 V4 1000:25// 3000*:10//100
S 1 3000,375://1.2
O 1 V4 3000://1.8
ft_MHz|1|3//|1|IC 500 mA, VCE 10 V; the sheet states no frequency
ices_mA|1|//0.2|1|VCE 100 V, VBE 0
iceo_mA|1|//0.3|1|VCE 60 V
iebo_mA|1|//1|1|VEB 5 V""",[],'CZT31C (YFW)',gaps=PICS+NOTHETA+'storage_time_ns fall_time_ns: Not in the table; typical curves are drawn as pictures on p. 2.\ncob_pF cib_pF: Not in the table; a typical collector capacitance is drawn as a picture on p. 2.\n')
cj('C3031896','Rev. 2.0',cj23(3),'45 V 800 mA NPN transistor in SOT-23',f"""L 1 ceo 45 cbo 75 ebo 5 ic 800
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
hfe_100uA_ratio|1|{{a}}//|1|IC 0.1 mA, VCE 10 V
H 1 V1 10:{{b}}// 100*:{{h}}
hfe_500mA_ratio|1|{{d}}//|1|IC 500 mA, VCE 2 V
S 1 100,10://.3 500,50://.7
B 1 500,50://2
F 1 20,10,100:100//
C 1 ob 10://12 ib .5://80
I 1 cbo 45://20 ebo 4://20
nf_dB|1|//10|1|IC 0.2 mA, VCE 5 V, RS 1 k ohm, 1 kHz, 200 Hz wide""",{f'BCW66{g} (JSCJ)':dict(a=a,b=b,h=h,d=d) for g,a,b,h,d in (('F',35,75,'100//250',35),('G',50,110,'160//400',60),('H',80,180,'250//630',100))},
  figs=curves(2,'hfe@10 vbes@10 vces@500 ft cap',dict(hfe=1,ft=10),mv='vces'),gaps=NOSW+'vbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.\n',notes=['The curves are of the BCW66 without a group; the gain curve is that of a part of group H.'])

# ---- TWGMC, Hottech, JSCJ and Diodes, with the DTC123J and DTC143Z series of JSCJ
add('TWGMC','lcsc/C47283706','Rev. 1.0',dict(name='SOT-223 (TWGMC)',body_mm=[6.5,3.5,1.8],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},loc='p. 1 pin list; p. 3 outline (body middles, height maximum A)',note='The sheet names pin 2 the collector and shows the tab without a name.'),'100 V 3 A NPN transistor in SOT-223',"""L 1 ceo 100 cbo 120 ebo 5 ic 3000 icm 6000
pd_W|1|//2|1|printed "at TC 25 C"; the sheet states no board
T 1 tj - 150 | junction
H 1 V2 50:70// 500*:100//300 1000:55// 2000:25//
S 1 1000,100://.3 2000,200://.5
B 1 1000,100://1.25
O 1 V2 1000://1.0
ft_MHz|1|140//|1|IC 100 mA, VCE 5 V; the sheet states no frequency
C 1 ob 10://30
I 1 cbo 100://100 ebo 4://100""",[],'FZT653 (TWGMC)',gaps=PICS+NOTHETA+NOCAP+'storage_time_ns fall_time_ns: Not in the table; typical curves are drawn as a picture on p. 2.\n'+NOLAND)
add('Hottech','lcsc/C193010','undated; copy of LCSC part page C193010',sot23('SOT-23 (Hottech)',[2.9,1.3,1.15],(.6,.8),2.02,1.9,'p. 3 suggested pad layout: pads 0.6 x 0.8, 1.9 between the lower two, rows 2.02 apart; p. 3 outline (middles of D and E, height maximum A); p. 1 drawing'),'12 V 100 mA NPN radio-frequency transistor in SOT-23',f"""L 1 ceo 12 cbo 20 ebo 3 ic 100
T 1 pd //.2 tj - 150 | {AIR}
H 1 V10 20:50/120/300
ft_MHz|1|/7/|1000|IC 20 mA, VCE 10 V
C 1 ob 10:/0.55/1.0
nf_1GHz_dB|1|/1/2|1|IC 7 mA, VCE 10 V, 1 GHz
gain_1GHz_dB|1|/11.5/|1|insertion power gain, IC 20 mA, VCE 10 V, 1 GHz
I 1 cbo 10://1000 ebo 1://1000""",[],'2SC3356 (Hottech)',gaps=NOTHETA+NOSW+'vce_sat_V vce_sat_at_A vce_sat_beta_ratio vbe_on_V vce_sat_vs_ic vbe_on_vs_ic: The sheet of this radio-frequency transistor gives no saturation or base voltage.\ncib_pF: Not in the table.\nhfe_vs_ic: Drawn (p. 2); not taken over.\ncob_vs_vcb: The sheet draws the feedback capacitance only.\n')
TO92E = dict(name='TO-92 (JSCJ)',body_mm=[4.5,3.5,4.5],pins={'1':'E','2':'B','3':'C'},note='Through-hole; the base is the middle lead.')
cj('C2992009','Rev. 2.0',{**TO92E,'lands_mm':[[1,-1.27,0,.8,.7],[2,0,0,.8,.7],[3,1.27,0,.8,.7]],'loc':'p. 1 pin drawing; p. 4 outline, middles of D (4.3-4.7), A (3.3-3.7) and E (4.3-4.7); p. 4 suggested pad layout: 0.8 x 0.7 at 1.27'},'100 V 1 A NPN transistor in TO-92',f"""L 1 ceo 100 cbo 100 ebo 5 ic 1000
T 1 pd //.625 ja //200 tj -55 150 | the sheet states no mounting
H 2 V1 50p:80// 250p*:50//250 500p:20//
S 2 250p,25://.35 250p,10://.5
O 2 V1 250://1.2
ft_MHz|2|50//|1|IC 50 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10://30
I 2 cbo 100://1000 ebo 5://1000""",'2N6718 (JSCJ)',figs=curves(3,'hfe@30 - - vbeon@600 cap',1,mv='vbeon'),gaps=NC+'vce_sat_vs_ic: Drawn for two ratios and two temperatures in one frame (p. 3); not taken over.\n')
cj('C2991950','Rev. 2.0',cj23(3),'30 V 800 mA NPN transistor in SOT-23',f"""L 1 ceo 30 cbo 35 ebo 5 ic 800
T 1 pd //.2 tj -55 150 | {AIR}
H 1 V1 100:100//320
S 1 500,50://.5
ft_MHz|1|/120/|1|IC 10 mA, VCE 5 V; the sheet states no frequency
C 1 ob 10:/13/
I 1 cbo 35://100 ebo 5://100""",'2SC5344 (JSCJ)',figs=curves(2,'hfe@10 vces@500 vbes@10 vbeon@.6 cap ft',dict(hfe=1,ft=5),mv='vces vbes'),gaps=NOTHETA+NC+'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',notes=['Sold in gain groups O (100 to 200) and Y (160 to 320); the limits here are those of the whole type.'])
cj('C12053','C, Agu 2011',{'name':TO92E['name'],'pins':TO92E['pins'],'loc':'p. 1 pin drawing','note':'Through-hole; the base is the middle lead. The sheet has no outline.'},'25 V 500 mA PNP transistor in TO-92',"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.625 tj - 150 | the sheet states no mounting
H 1 V1 50:64//400
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ebo 5://100
iceo_nA|1|//0.1|1000|VCE 20 V, 25 C""",'S9012 TO-92 (JSCJ)','P',figs=curves(2,'- vbes@10 vces@30 vbeon@650 ft cap',dict(hfe=1,ft=6),mv='vces vbes vbeon',ends=dict(vbes=(('log!',1,500),('log!',400,1200)),vces=(('log!',1,500),('log!',10,500)),vbeon=(flat(0,1200),('log!',1,500)),ft=(('log!',1,100),('log!',10,400)),cap=(('log!',.1,20),('log!',1,50)))),gaps=NOTHETA+NOSW+'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\nhfe_vs_ic: Drawn with broken lines (p. 2), which the reader does not take.\nlands_mm body_mm: The sheet has no outline.\n',
  notes=['Sold in gain groups D to J (64 to 91 up to 300 to 400); the limits here are those of the whole type.'])
JIN = dict(zip('123',('B (input, through R1)','E','C')))
def jdig(p):
    """The six packages of a JSCJ digital transistor sheet; the drawings start on p. 4, one on every second page."""
    q = lambda i:f'p. {4+2*i} suggested pad layout and outline (body middles, height maximum); p. 1 pin lists: IN, GND, OUT'
    def three(name,body,low,top,rows,pitch,i):
        return dict(name=f'{name} (JSCJ)',body_mm=body,pins=JIN,lands_mm=[[1,-pitch/2,rows/2,*low],[2,pitch/2,rows/2,*low],[3,0,-rows/2,*top]],loc=q(i),note=TOP)
    return {'M':three('SOT-723',[1.2,.8,.5],(.32,.3),(.42,.3),1.0,.8,0),'E':three('SOT-523',[1.6,.8,.9],(.4,.6),(.5,.6),1.24,1.0,1),'UA':three('SOT-323',[2.1,1.25,1.1],(.5,.8),(.5,.8),2.2,1.3,2),
        'KA':three('SOT-23',[2.92,1.6,1.25],(.8,1.0),(.8,1.0),2.4,1.9,3)|{'name':'SOT-23-3L (JSCJ)'},'CA':three('SOT-23',[2.9,1.3,1.15],(.6,.8),(.6,.8),2.02,1.9,4),
        'SA':dict(name='TO-92S (JSCJ)',body_mm=[4.0,1.52,3.15],pins={'1':'E','2':'C','3':'B (input, through R1)'},lands_mm=[[1,-1.27,0,.7,.7],[2,0,0,.7,.7],[3,1.27,0,.7,.7]],loc=q(5)+'; body: middles of D, A and E',note='Through-hole; pin 1 is the ground lead, pin 2 the output, pin 3 the input.')}[p]
for code,rev,t,r1,r1r,ratio,inv,vin,on,ii,r2,place in (('C2961240','Rev. 2.1','DTC123J',2.2,'1.54/2.2/2.86','17/21/26','17, 21, 26',12,'1.1',3.6,47,3),('C91691','G, Aug 2017','DTC143Z',4.7,'3.29/4.7/6.11','8/10/12','8, 10, 12',30,'1.3',1.8,47,2)):
    cj(code,rev,None,f'50 V 100 mA NPN transistor with built-in {r1} k ohm series and {r2} k ohm base-emitter resistor in {{case}}',f"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|output current
vi_fwd_max_V|2|//{vin}|1|input, forward: across R1 and the base
vi_rev_max_V|2|//5|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //{{pd}} tj - 150 | the sheet states no board
hfe_ratio|2|80//|1|IC 10 mA, VCE 5 V
vce_sat_V|2|/0.1/0.3|1|IC 5 mA, IB 0.25 mA into the input pin
"""+f"""vi_off_V|2|//0.5|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_on_V|2|{on}//|1|VCE 0.3 V, IC 5 mA; the part is on at or above this; printed as a largest value"""+f"""
ii_mA|2|//{ii}|1|input current, input 5 V
iceo_uA|2|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|2|{r1r}|1|built in, from the input pin to the base
r1_r2_ratio|2|{ratio}|inv|R1 divided by R2; the sheet prints R2/R1 {inv}
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz""",{f'{t}{s} (JSCJ)':dict(package=jdig(s),pd=pd,case=c) for s,pd,c in (('M',.1,'SOT-723'),('E',.15,'SOT-523'),('UA',.2,'SOT-323'),('KA',.2,'SOT-23-3L'),('CA',.2,'SOT-23'),('SA',.3,'TO-92S'))},
      figs=[G('hfe',3,place,5,'100 .',1,(loose(.1,100),loose(1,1000)),label='GI - IO')],gaps=BIASED.replace('cob_pF cib_pF: The sheet gives no capacitances.','cob_pF cib_pF: Not in the table; the output capacitance is drawn on p. 3.')+NOTHETA+NOSW+'vce_sat_vs_ic cob_vs_vcb: Drawn (p. 3); not taken over.\n',
      notes=[WHOLE],family=f'JSCJ digital transistors, {t}: R1 {r1} k ohm, R2 {r2} k ohm')
di('C6623273','DS33136 Rev. 4-2, May 2013',dict(name='TO-92 (Diodes E-Line)',body_mm=[4.57,2.29,3.81],pins={'1':'C','2':'B','3':'E'},loc='p. 1 pin-out, flat face view: C, B, E from left to right; p. 6 outline, middles of D (4.37-4.77), A (2.16-2.41) and E (3.61-4.01)',note='Through-hole at 1.27; the sheet names the leads but does not number them, they are numbered here from left to right in the flat face view.'),'150 V 4 A NPN transistor in E-Line',"""L 2 ceo 150 cbo 250 ebo 6 ic 4000 icm 10000
T 2 pd //1.2 ja //110 tj -55 200 | minimum recommended pad layout, 12 mm lead length
pd_1in2_W|2|//1.58|1|TA 25 C, 2.5 mm lead length, collector lead on 25 x 25 mm of 1 oz copper
theta_jl_K_W|2|//50|1|junction to the collector lead, 2.5 mm from the body
H 4 V5 10p:100/200/ 1000p*:100/200/300 4000p:35/55/ 10000p:/10/
S 4 1000p,100:/.06/.1 100p,5:/.02/.04 500p,50:/.035/.06 4000p,400:/.21/.26
B 4 4000p,400:/.96/1.1
O 4 V5 4000p:/.88/1.0
F 4 100p,10,50:/90/
C 4 ob 20:/22/
W 4 typ x x x x
I 4 cbo 200://50 ebo 6://10""".replace('W 4 typ x x x x\n','t_on_ns|4|/66/|1|IC 1 A, VCC 50 V, IB1 = -IB2 = 100 mA\nt_off_ns|4|/2130/|1|IC 1 A, VCC 50 V, IB1 = -IB2 = 100 mA\n'),'ZTX855',gaps=PICS+NOCAP+'storage_time_ns fall_time_ns: The sheet gives their sum only (t_off_ns).\n'+NOLAND)
cj('C8326','C, Nov 2012',cj23(),'150 V 600 mA PNP high-voltage transistor in SOT-23',f"""L 1 ceo 150 cbo 160 ebo 5 ic 600
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V5 1p:80// 10p*:100//300 50p:50//
S 1 10p,1://.2 50p,5://.5
B 1 10p,1://1 50p,5://1
F 1 10,5,30:100//
I 1 cbo 120://100 ebo 4://100""",'MMBT5401 (JSCJ)','P',figs=curves(2,'hfe@3 vbes@10 vces@100 vbeon@.6 cap ft',dict(hfe=5,ft=5),ends=dict(hfe=(('log!',1,600),flat(0,300)),vbes=(('log!',.1,600),flat(0,1)),vces=(('log!',.1,600),('log!',.01,1)),vbeon=(flat(0,1),('log!',.1,100)),cap=(('log!',.5,10),('log!',1,100)),ft=(flat(0,30),flat(0,300)))),gaps=NOSW+'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',
  notes=['Sold in gain groups L (100 to 200) and H (200 to 300) at 10 mA; the limits here are those of the whole type.'])
cj('C8512','C, Jan 2014',cj23(),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 75 ebo 6 ic 600
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V10 .1:40// 150p*:100//300 500p:42//
S 1 150,15://.3 500p,50://1
B 1 150,15://1.2 500p,50://2.0
F 1 20,20,100:300//
I 1 cbo 60://10 ebo 3://100
icex_nA|1|//0.01|1000|VCE 30 V, VBE(off) 3 V
W 1 max 10 25 225 60 | VCC 30 V, IC 150 mA, VBE(off) -0.5 V, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = -IB2 = 15 mA""",'MMBT2222A (JSCJ)',figs=curves(2,'hfe@10 vces@300 vbes@10 vbeon@.6 cap',10),gaps='cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n')
cj('C20526','Rev. 2.1',cj23(3),'40 V 200 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 1 V1 10*:100//300 50:60// 100:30//
S 1 50,5://.3
B 1 50,5://.95
F 1 10,20,100:300//
I 1 cbo 60://100 ebo 5://100
icex_nA|1|//50|1|VCE 30 V, VEB(off) 3 V
W 1 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",'MMBT3904 (JSCJ)',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@.6 ft',dict(hfe=1,ft=20),mv='vces',ends=dict(vces=(('log!',1,200),('log!',10,600)),vbeon=(flat(.2,1.2),('log!',.1,100)))),gaps='cob_pF cib_pF: Not in the table; the sheet draws typical curves (p. 2).\ncob_vs_vcb: Drawn (p. 2); the reader finds no frame for the figure.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',
  notes=['Sold in gain groups L (100 to 200) and H (200 to 300) at 10 mA; the limits here are those of the whole type.'])
di('C5843388','Issue 1, April 94',dict(name='TO-92 (Zetex E-Line)',pins={'1':'C','2':'B','3':'E'},loc='p. 1 drawing: collector, base, emitter',note='Through-hole; the sheet names the leads but does not number them, the numbers here follow the order C, B, E. It has no outline.'),'300 V 3 A NPN transistor in E-Line',"""L 1 ceo 300 cbo 330 ebo 6 ic 3000 icm 5000
T 1 pd //1.2 tj -55 200 | Tamb 25 C
theta_ja_K_W|1|//150|1|junction to ambient, as printed; the largest dissipation agrees with a lower value
pd_1in2_W|1|//1.58|1|TA 25 C, printed board with at least 1 square inch of copper
theta_jc_K_W|1|//50|1|junction to case
hfe_10mA_ratio|1|100/200/|1|IC 10 mA, VCE 5 V
H 1 V10 500p*:100/200/300 2000p:15/25/
S 1 500p,50:/.05/.1 1000p,100:/.08/.14 2000p,200:/.14/.2 3000p,600:/.17/.25
B 1 2000p,200:/.87/1.0
O 1 V5 2000p:/.81/.95
F 1 100,10,100:/80/
C 1 ob 20:/11/
t_on_ns|1|/100/|1|IC 250 mA, VCC 50 V, IB1 = IB2 = 25 mA
t_off_ns|1|/5300/|1|IC 250 mA, VCC 50 V, IB1 = IB2 = 25 mA
I 1 cbo 300://50 ebo 6://10""",'ZTX857',gaps=PICS+NOCAP+'storage_time_ns fall_time_ns: The sheet gives their sum only (t_off_ns).\nlands_mm body_mm: The sheet has no outline.\n')

# ---- JSMSEMI, and more of JSCJ
add('JSMSEMI','lcsc/C963394','undated; copy of LCSC part page C963394',dict(name='TO-220 (JSMSEMI)',body_mm=[10.0,9.2,4.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list; p. 4 outline: middles of A (9.8-10.2), B1 (9.0-9.4) and C2 (4.3-4.7)',note='Through-hole at 2.54; the sheet does not name the tab.'),'{v} V 6 A NPN power transistor in TO-220',"""vceo_max_V|1|//{v}|1|collector to emitter, base open
vcbo_max_V|1|//{v}|1|collector to base
vebo_max_V|1|//5|1|emitter to base
ic_max_A|1|//6|1|continuous
icm_A|1|//10|1|peak
ib_max_A|1|//2|1|continuous
T 1 pw //65 pa //2 tj - 150 | the sheet states no mounting
hfe_ratio|2|15//75|1|IC 3 A, VCE 4 V
hfe_300mA_ratio|2|30//|1|IC 300 mA, VCE 4 V
S 2 6000,600://1.5
O 2 V4 6000://2
ft_MHz|2|3//|1|IC 500 mA, VCE 10 V; the sheet states no frequency
ices_uA|2|//400|1|VCE {v} V
iebo_mA|2|//1|1|VEB 5 V""",[],{f'TIP41{s} (JSMSEMI)':dict(v=v) for s,v in (('',40),('A',60),('B',80),('C',100))},gaps=PICS+'theta_jc_K_W theta_ja_K_W: The sheet gives power ratings only.\ncob_pF cib_pF: Not in the table.\n'+NOSW+NOLAND)
add('JSMSEMI','lcsc/C916374','undated; copy of LCSC part page C916374',sot23('SOT-23 (JSMSEMI)',[2.9,1.3,1.1],(.8,.9),2.0,1.9,'p. 4 soldering footprint: pads 0.80 x 0.90, 0.95 from the middle, rows 2.00; same page: outline (middles of A and B, height maximum C); p. 1 pin drawing'),'40 V 200 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 200
ibm_A|1|//100|.001|peak base current
T 1 pd //.25 tj - 150 | {AIR}
H 2 V1 .1:60// 1:80// 10*:100//300 50:60// 100:30//
S 2 10,1://.2 50,5://.3
B 2 10,1:.65//.85 50,5://.95
F 2 10,20,100:300//
C 2 ob 5://4 ib .5://8
I 2 cbo 30://50 ebo 6://50
W 2 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",[],'MMBT3904 (JSMSEMI)',gaps=PICS+NOTHETA+'vbe_on_V: Not in the table.\n')
NEG = lambda **k:{w:tuple(('log!',a,b) if g=='log' else flat(a,b) for g,a,b in v) for w,v in k.items()}
cj('C8544','Rev. 2.0',cj23(3),'15 V 50 mA NPN radio-frequency transistor in SOT-23',f"""L 1 ceo 15 cbo 30 ebo 5 ic 50
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 1 V5 1:70//200
S 1 10,1://.5
B 1 10,1://1.4
F 1 5,5,400:/800/
I 1 cbo 12://50 ebo 3://100
iceo_nA|1|//0.1|1000|VCE 12 V, 25 C""",'S9018 (JSCJ)',figs=curves(2,'hfe@3 vbes@10 vces@10 vbeon@.67 cap ft',5,ends=NEG(cap=[('log',.1,20),('log',.1,10)],ft=[('log',1,20),('lin',200,1200)])),gaps=NOSW+'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',
  notes=['Sold in gain groups L (70 to 100) and H (100 to 200); the limits here are those of the whole type.'])
GQRS = ['Sold in gain groups Q (120 to 270), R (180 to 390) and S (270 to 560); the limits here are those of the whole type.']
cj('C8539','A, May 2011',cj23(),'50 V 150 mA PNP transistor in SOT-23',f"""L 1 ceo 50 cbo 60 ebo 6 ic 150
T 1 pd //.2 tj - 150 | {AIR}
H 1 V6 1:120//560
S 1 50,5://.5
F 1 2,12,30:/140/
C 1 ob 12:/4.0/5.0
I 1 cbo 60://100 ebo 6://100""",'2SA1037 (JSCJ)','P',figs=curves(2,'hfe@10 vbes@10 vces@30 vbe@10 cap ft',dict(hfe=6,ft=12),mv='vbes vces vbe vbeon',ends=NEG(hfe=[('log',1,200),('log',10,1000)],vbes=[('log',.1,100),('lin',200,1000)],vces=[('log',1,100),('lin',0,200)],vbe=[('log',.1,100),('lin',200,800)],cap=[('log',.1,20),('log',1,100)],ft=[('log',.3,50),('log',1,1000)])),
  gaps=NOTHETA+NOSW+'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',notes=GQRS)
cj('C62892','C, Oct 2015',six('SOT-363 (JSCJ)',[2.1,1.25,1.1],(.4,.8),1.94,.65,'p. 3 suggested pad layout: pads 0.40 x 0.80, pitch 0.65, rows 1.94; same page: outline (body middles, height maximum); p. 1 circuit',' E1 B1_(input,_through_R1) C2 E2 B2_(input,_through_R1) C1'),'Two 50 V 100 mA NPN transistors with built-in 4.7 k ohm series resistor in SOT-363',f"""L 1 ceo 50 cbo 50 ebo 5 ic 100
T 1 pd //.15 tj - 150 | {AIR}
H 1 V5 1:100//600
S 1 5,.25://.3
F 1 5,10,100:/250/
r1_kohm|1|3.29/4.7/6.11|1|built in, from the input pin to the base; no base-emitter resistor
I 1 cbo 50://500 ebo 4://500""",'UMH3N (JSCJ)',gaps=NOTHETA+NOSW+'cob_pF cib_pF: Not in the table.\nvbe_on_V vbe_on_vs_ic: The base is behind R1.\nhfe_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn (p. 2); not taken over.\n',notes=[WHOLE]+EACH+['The sheet does not say whether the power limit is for one transistor or for both.'],family='JSCJ digital transistors, H3: R1 4.7 k ohm only')
cj('C8540','A, May 2011',cj23(),'50 V 150 mA NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 60 ebo 7 ic 150
T 1 pd //.2 tj - 150 | {AIR}
H 1 V6 1:120//560
S 1 50,5://.4
F 1 2,12,100:/160/
C 1 ob 12:/2.0/3.5
I 1 cbo 60://100 ebo 7://100""",'2SC2412 (JSCJ)',figs=curves(2,'hfe@10 vces@5 vbes@10 vbeon@670 ft cap',dict(hfe=6,ft=12),mv='vbes vces vbeon',ends=NEG(hfe=[('log',.1,150),('log',10,500)],vces=[('log',.1,150),('log',10,300)],vbes=[('log',.1,150),('log',400,1000)],vbeon=[('lin',0,1200),('log',1,150)],ft=[('log',.5,100),('log',10,300)],cap=[('log',.1,20),('log',1,50)])),
  gaps=NOTHETA+NOSW+'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',notes=GQRS)

# ---- Hottech: the sheets look like those of JSCJ, with the conditions behind the values
def hot(code,package,what,table,parts,polarity='N',figs=(),gaps='',**k):
    p = sot23('SOT-23 (Hottech)',[2.9,1.3,1.15],(.6,.8),2.02,1.9,'p. 3 suggested pad layout: pads 0.6 x 0.8, 1.9 between the lower two, rows 2.02 apart; p. 3 outline (middles of D and E, height maximum A); p. 1 drawing')
    add('Hottech','lcsc/'+code,f'undated; copy of LCSC part page {code}',package or p,what,table,list(figs),parts,polarity,gaps=gaps,**k)
CAPFIG = 'cob_pF cib_pF: Not in the table; the typical curves are in cob_vs_vcb and cib_vs_veb.\n'
VBEFIG = 'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n'
LHJ = 'Sold in gain groups {}; the limits here are those of the whole type.'
hot('C181158',None,'25 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V1 50*:120//400 500:50//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ebo 5://100
iceo_nA|1|//0.1|1000|VCE 20 V, 25 C""",'S8050 (Hottech)',figs=curves(2,'hfe@10 vces@300 vbes@10 vbeon@.65 cap',1,mv='vces'),gaps=NOSW+CAPFIG+VBEFIG,notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400)')])
hot('C181136',None,'160 V 600 mA NPN high-voltage transistor in SOT-23',f"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V5 1p:80// 10p*:100//300 50p:50//
S 1 10p,1://.15 50p,5://.2
B 1 10p,1://1 50p,5://1
F 1 10,10,100:100//300
C 1 ob 10://6
I 1 cbo 120://50 ebo 4://50""",'MMBT5551 (Hottech)',figs=curves(2,'hfe@3 vbes@10 vces@50 vbeon@.65 cap ft',dict(hfe=5,ft=10),ends=dict(ft=(loose(1,30),loose(50,150)))),gaps=NC+VBEFIG,notes=[LHJ.format('L (100 to 200) and H (200 to 300)')])
MDD23 = lambda page,what='D and E':sot23('SOT-23 (MDD)',[2.9,1.4,1.4],(.8,.9),2.0,1.9,f'p. {page} suggested pad layout: pads 0.8 x 0.9, 0.95 from the middle, rows 2.0; p. {page} outline (middles of D and E, height maximum A); p. 1 pin list')
add('MDD','lcsc/C408395','Rev. 2024A2',MDD23(3),'40 V 600 mA PNP switching transistor in SOT-23',f"""L 1 ceo 40 cbo 40 ebo 5 ic 600
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V2 150*:100//300
S 1 150,15://.4 500,50://.75
B 1 150,15://.95 500,50://1.3
F 1 20,10,100:200//
I 1 cbo 35://100 ebo 4://100
icex_nA|1|//0.1|1000|VCE 35 V, VBE 0.4 V in reverse
delay_time_ns|1|//15|1|VCC 30 V, VBE(off) 0.5 V, IC 150 mA, IB1 15 mA; the unit is printed "Qs"
rise_time_ns|1|//20|1|VCC 30 V, VBE(off) 0.5 V, IC 150 mA, IB1 15 mA; the unit is printed "Qs"
storage_time_ns|1|//225|1|VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA; the unit is printed "Qs\"""",curves(2,'hfe@3 vces@30 vbes@10 vbeon@.6 cap ft',dict(hfe=2,ft=10),mv='vces',ends=NEG(hfe=[('log',1,600),('log',10,1000)],vces=[('log',1,600),('log',10,700)],vbes=[('log',1,600),('lin',0,1.2)],vbeon=[('lin',0,1.2),('log',.1,600)],cap=[('log',.1,30),('log',1,50)],ft=[('log',1,30),('log',10,600)])),'MMBT4403 (MDD)','P',
  gaps='fall_time_ns: The row is there (p. 1), but its first digit is a character the sheet does not show.\n'+CAPFIG+VBEFIG,notes=['The gain rows at 0.1, 1, 10 and 500 mA are printed with characters the sheet does not show; they are not taken over.'])
L223 = dict(name='SOT-223 (LRC)',body_mm=[6.5,3.5,1.6],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.15,1.2,2.0],[2,0,3.15,1.2,2.0],[3,2.3,3.15,1.2,2.0],[4,0,-3.15,3.8,2.0]],note=TOP,loc='p. 5 soldering footprint: pins 1.20 x 2.00 at 2.30 pitch, tab 3.80 x 2.00, 6.30 between the rows; same page: outline (nominal); p. 1 schematic')
add('LRC','lcsc/C5273335','Rev. A, Feb. 2021',L223,'60 V 6 A low-saturation NPN transistor in SOT-223',"""L 1 ceo 60 cbo 100 ebo 6 ic 6000 icm 12000
T 1 pd //.833 ja //150 tj -55 150 | FR-4 board 30 x 25 x 1.6 mm
H 2 V2 500:150// 1000*:120//360 2000:100// 6000:50//
S 2 1000,100://.06 100,2://.04 2000,200://.1 3000,60://.22 6000,600://.3
B 2 1000,100://.9
F 2 500,10,1:100//
cob_pF|2|/37/|1|VCB 10 V, 1 MHz
cib_pF|2|/400/|1|VEB 5 V, 1 MHz
iceo_nA|2|//10|1000|VCE 60 V, 25 C
I 2 cbo 100://100 ebo 6://100""",[G('hfe',3,0,2,'150 . -55',.05,(loose(.01,100),flat(0,500)),label='HFE vs. IC',x=1),G('vbeon',3,3,2,'-55 . 150',.1,None,label='VBE(on)',x=1),G('vbes',4,1,10,'-55 . 150',.1,None,label='VBE(sat)',x=1)],'LBTN660Z4TZHG',
  gaps=NOSW+VBEFIG+'vce_sat_vs_ic cob_vs_vcb: Drawn (p. 4); not taken over.\n')
add('LRC','lcsc/C79254','Rev. O',{**LRC23,'body_mm':[2.92,1.3,1.0],'loc':'p. 3 footprint: pads 0.8 x 0.9, 0.95 from the middle, rows 2.0; same page: outline (middles) and pin list'},'400 V 200 mA NPN high-voltage transistor in SOT-23',f"""L 1 ceo 400 cbo 400 ebo 5 ic 200
T 1 pd //.35 tj - 150 | {AIR}
H 1 V10 1:50// 10*:80//300 50:40//
S 1 10,1://.2 50,5://.3
B 1 10,1://.9
ft_MHz|1|50//|1|IC 20 mA, VCE 10 V; the sheet states no frequency
iceo_nA|1|//5|1000|VCE 350 V, 25 C
I 1 cbo 400://100 ebo 4://100""",[],'LMBTA44LT1G',
  gaps=NOTHETA+NOSW+'cob_pF cib_pF: Not in the table; the sheet draws a typical output capacitance (p. 2).\nhfe_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn (p. 2); the labels in the figures break the curves; not taken over.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.\n')
add('LRC','lcsc/C5273242','Rev. O',{**LRC23,'body_mm':[2.92,1.3,1.0],'pins':JIN,'loc':'p. 3 footprint: pads 0.8 x 0.9, 0.95 from the middle, rows 2.0; same page: outline (middles); p. 1 circuit'},'50 V 500 mA NPN transistor with built-in 10 k ohm series and 10 k ohm base-emitter resistor in SOT-23',"""vceo_max_V|1|//50|1|supply voltage VCC: collector to emitter
ic_max_A|1|//500|.001|output current
vi_fwd_max_V|1|//40|1|input, forward: across R1 and the base
vi_rev_max_V|1|//10|1|input, reverse: across R1 and R2 or the emitter junction
T 1 pd //.2 tj - 150 | the sheet states no board
hfe_ratio|1|56//|1|IC 50 mA, VCE 5 V
vce_sat_V|1|/0.1/0.3|1|IC 50 mA, IB 2.5 mA into the input pin
"""+VI.format(pg=1,off='0.5',on='3',onv=.3,onma=10)+"""
ii_mA|1|//.88|1|input current, input 5 V
iceo_uA|1|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|1|7/10/13|1|built in, from the input pin to the base
r1_r2_ratio|1|0.8/1/1.2|inv|R1 divided by R2; the sheet prints R2/R1 0.8, 1, 1.2
ft_MHz|1|/200/|1|IE 50 mA, VCE 10 V, f 100 MHz; of the built-in transistor""",[],'LDTD114ELT1G',gaps=BIASED+NOTHETA+NOSW+PICS.replace('vbe_on_vs_ic ',''),notes=[WHOLE],family='LRC digital transistors, 500 mA: R1 10 k ohm, R2 10 k ohm')
add('Semtech','lcsc/C2859173','Rev. 01, 09/04/2021',six('SOT-363 (Semtech)',[2.0,1.25,1.0],(.42,.6),1.9,.65,'p. 9 recommended soldering footprint: pads 0.42 x 0.6, pitch 0.65, 1.3 between the rows, 2.5 over all; same page: outline (body middles, height maximum); p. 1 circuit and pin list','E1 B1_(input,_through_R1) C2 E2 B2_(input,_through_R1) C1'),
  'Two 50 V 100 mA NPN transistors with built-in {r1} k ohm series and {r2} k ohm base-emitter resistor in SOT-363',"""vceo_max_V|1|//50|1|collector to emitter
vcbo_max_V|1|//50|1|collector to base
ic_max_A|1|//100|.001|continuous
vi_rev_max_V|1|//{ve}|1|input, reverse: across R1 and R2 or the emitter junction; printed as VEBO
T 1 pd //.2 ja //625 tj - 150 | FR-4 board, minimum recommended pad layout
hfe_ratio|2|{h}//|1|IC 10 mA, VCE 5 V
vce_sat_V|2|//.3|1|IC 5 mA, IB 0.25 mA into the input pin
vi_off_V|2|//{off}|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_off_highest_V|2|//{off2}|1|VCE 5 V, IC 100 uA; some parts are off up to this
vi_on_V|2|{on}//|1|VCE 0.2 V, IC 5 mA; the part is on at or above this; printed as a largest value
vi_on_lowest_V|2|{on1}//|1|VCE 0.2 V, IC 5 mA; some parts are on from this
iebo_uA|2|{ie}|1|VEB {ve} V, through both resistors
iceo_uA|2|//0.5|1|VCE 50 V, input open
icbo_nA|2|//100|1|VCB 50 V, 25 C
r1_kohm|3|{r1r}|1|built in, from the input pin to the base
r2_kohm|1|/{r2}/|1|built in, from the base to the emitter; nominal, its spread is that of r1_kohm and r1_r2_ratio
r1_r2_ratio|3|{q}|1|R1 divided by R2
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V; the sheet states no frequency""",[],{f'MMDT190{n}DW':dict(r1=r1,r2=r2,ve=ve,h=h,on1=on.split("/")[0],on=on.split("/")[2],off=off.split("/")[0],off2=off.split("/")[2],ie=ie,r1r=r1r,q=q) for n,r1,r2,ve,h,on,off,ie,r1r,q in ((1,4.7,4.7,10,30,'1.1//2','1//1.5','820//1520','3.29/4.7/6.11','0.9/1/1.1'),(2,10,10,10,50,'1.2//2.4','1//1.5','380//710','7/10/13','0.9/1/1.1'),
    (3,22,22,10,70,'1.3//3','1//1.5','170//330','15.4/22/28.6','0.9/1/1.1'),(4,47,47,10,80,'1.5//5','1//1.5','82//150','32.9/47/61.1','0.9/1/1.1'),(5,2.2,47,5,80,'0.6//1.1','0.5//0.8','78//145','1.54/2.2/2.86','0.0421/0.0468/0.0515'),(6,4.7,47,5,80,'0.7//1.3','0.5//0.8','74//138','3.29/4.7/6.11','0.09/0.1/0.11'),
    (7,10,47,6,80,'0.7//1.8','0.5//1','81//150','7/10/13','0.191/0.213/0.232'),(8,22,47,7,80,'1//2.6','0.6//1.16','78//145','15.4/22/28.6','0.421/0.468/0.515'),(9,47,22,15,70,'2.2//5.8','1.5//2.6','167//311','32.9/47/61.1','1.92/2.14/2.35'))},
  gaps=BIASED+NOSW+PICS.replace('vbe_on_vs_ic ',''),notes=[WHOLE]+EACH+['The sheet does not say whether the power limit is for one transistor or for both.'],family='Semtech digital transistors, two in one case')
add('Semtech','lcsc/C2987760','Rev. 01, 25/05/2010',SEM('SOT-23 (Semtech TO-236)'),'{v} V 600 mA PNP switching transistor in SOT-23',f"""L 1 ceo {{v}} cbo 60 ebo 5 ic 600
T 1 pd //.35 tj - 150 | {AIR}
H 2 V10 .1:{{a}}// 1:{{b}}// 10:{{c}}// 150*:100//300 500:{{d}}//
S 2 150,15://.4 500,50://1.6
B 2 150,15://1.3 500,50://2.6
F 2 50,20,100:200//
C 2 ob 10://8
I 2 cbo 50://{{i}}
t_on_ns|2|//45|1|VCC 30 V, IC 150 mA, IB1 15 mA
delay_time_ns|2|//10|1|VCC 30 V, IC 150 mA, IB1 15 mA
rise_time_ns|2|//40|1|VCC 30 V, IC 150 mA, IB1 15 mA
t_off_ns|2|//100|1|VCC 6 V, IC 150 mA, IB1 = IB2 = 15 mA
storage_time_ns|2|//80|1|VCC 6 V, IC 150 mA, IB1 = IB2 = 15 mA
fall_time_ns|2|//30|1|VCC 6 V, IC 150 mA, IB1 = IB2 = 15 mA""",[],{'MMBT2907 (Semtech)':dict(v=40,a=35,b=50,c=75,d=30,i=20),'MMBT2907A (Semtech)':dict(v=60,a=75,b=100,c=100,d=50,i=10)},'P',gaps=PICS+NOTHETA+NOCAP+'vbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 3.\nlands_mm body_mm: The sheet has no outline drawing.\n')
add('HXY','lcsc/C5766308','undated; copy of LCSC part page C5766308',dict(name='SOT-89 (HXY, TO-243AA)',body_mm=[4.5,2.45,1.6],pins={'1':'B','2':'C','3':'E'},loc='p. 1 drawing names B, C, E; p. 4 outline (middles of D and E, height maximum A)',note='The sheet names the leads; they are numbered here from left to right with the tab up.'),'50 V 2 A NPN transistor in SOT-89',f"""L 1 ceo 50 cbo 50 ebo 5 ic 2000
T 1 pd //.5 ja //250 tj - 150 | {AIR}
H 2 V2 500*:70//240 2000:20//
S 2 1000,50://.5
B 2 1000,50://1.2
ft_MHz|2|/120/|1|IC 0.5 A, VCE 2 V; the sheet states no frequency
C 2 ob 10:/30/
I 2 cbo 50://100 ebo 5://100""",curves(3,'vces@300 vbeon@.65 cap',2,20,mv='vces',first=0),'2SC2873 (HXY)',gaps=NC+NOLAND+VBEFIG+'hfe_vs_ic: Drawn (p. 2); not taken over.\n',notes=[LHJ.format('MO (70 to 140) and MY (120 to 240)')])
# ---- FOSAN, TWGMC, BLUE ROCKET, GOODWORK and Zetex
add('FOSAN','lcsc/C2926204','undated; copy of LCSC part page C2926204',dict(name='SOT-23 (FOSAN)',body_mm=[2.9,1.3,1.15],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin drawing names the leads; p. 4 outline (middles of D and E, height maximum A)',note='The sheet names the leads and does not number them; numbered here as usual for this case.'),'25 V 50 mA NPN RF transistor in SOT-23, 650 MHz',f"""L 1 ceo 25 cbo 30 ebo 3 ic 50
T 1 pd //.225 ja //556 tj -55 150 | {AIR}
H 2 V10 4:100//200
S 2 4,.4://.5
O 2 V10 4://.95
ft_MHz|2|650//|1|IC 4 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10://.7
I 2 cbo 25://100 ebo 2://100""",[],'MMBTH10 (FOSAN)',gaps=PICS+NOSW+NOCAP+NOLAND)
add('TWGMC','lcsc/C5204761','undated; copy of LCSC part page C5204761',dict(name='SOT-89 (TWGMC)',body_mm=[4.5,2.5,1.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list; p. 3 outline (nominal)',note='The tab is one piece with pin 2.'),'{v} V 1 A PNP transistor in SOT-89',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 1000
T 1 pd //.5 ja //250 tj - 150 | {AIR}
H 2 V2 5p:63// 150p*:63//250 500p:40//
S 2 500p,50://.5
O 2 V2 500p://1
F 2 10,5,100:/50/
I 2 cbo 30://100 ebo 5://100""",[],{'BCX51 (TWGMC)':dict(v=45,cb=45),'BCX52 (TWGMC)':dict(v=60,cb=60),'BCX53 (TWGMC)':dict(v=80,cb=100)},'P',gaps=NOFIG+NOSW+NOLAND+'cob_pF cib_pF: The sheet gives no capacitances.\n',notes=['Sold in gain groups 10 (63 to 160) and 16 (100 to 250); the limits here are those of the whole type.'])
add('TWGMC','lcsc/C5273798','undated; copy of LCSC part page C5273798',dict(name='SOT-523 (TWGMC)',body_mm=[1.6,.8,.95],pins=JIN,loc='p. 1 pin list; p. 4 outline (middles of D and E, height maximum A)'),'50 V 100 mA NPN transistor with built-in 4.7 k ohm series and 47 k ohm base-emitter resistor in SOT-523',"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|output current
vi_fwd_max_V|2|//30|1|input, forward: across R1 and the base
vi_rev_max_V|2|//5|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //.15 tj -55 150 | the sheet states no board
hfe_ratio|2|80//|1|IC 10 mA, VCE 5 V
vce_sat_V|2|/0.1/0.3|1|IC 5 mA, IB 0.25 mA into the input pin
vi_off_V|2|//0.5|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_on_V|2|1.3//|1|VCE 0.3 V, IC 5 mA; the part is on at or above this; printed as a largest value
ii_mA|2|//1.8|1|input current, input 5 V
iceo_uA|2|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|2|3.29/4.7/6.11|1|built in, from the input pin to the base
r1_r2_ratio|2|8/10/12|inv|R1 divided by R2; the sheet prints R2/R1 8, 10, 12
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz""",[],'DTC143ZE (TWGMC)',gaps=BIASED.replace('cob_pF cib_pF: The sheet gives no capacitances.','cob_pF cib_pF: Not in the table; the output capacitance is drawn on p. 3.')+NOTHETA+NOSW+NOLAND+PICS.replace('vbe_on_vs_ic ',''),notes=[WHOLE,'The same sheet lists the case versions DTC143ZUA, DTC143ZKA and DTC143ZCA without their outlines.'],family='TWGMC digital transistors, DTC143Z: R1 4.7 k ohm, R2 47 k ohm')
BR23 = lambda pins=dict(zip('123','BEC')):dict(name='SOT-23 (BLUE ROCKET)',body_mm=[2.9,1.325,1.3],pins=pins,loc='p. 1 pin list; p. 4 outline (middles of B and A, height maximum C)')
add('BLUE ROCKET','lcsc/C305427','Rev. G, Aug 2018',BR23(),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 2 ceo 40 cbo 75 ebo 6 ic 600
T 2 pd //.35 tj - 150 | {AIR}
H 2 V10 150p*:100//300
S 2 150,15://.3 500,50://1.0
B 2 150,15:.6//1.2 500,50://2.0
F 2 20,20,100:300//
C 2 ob 10://8
I 2 cbo 60://10 ebo 5://100
t_on_ns|2|//35|1|VCC 30 V, IC 150 mA, IB1 15 mA, VBE -0.5 V before
t_off_ns|2|//285|1|VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA""",[],'MMBT2222A (BLUE ROCKET)',gaps=PICS+NOTHETA+NOCAP+NOLAND+'storage_time_ns fall_time_ns: The sheet gives their sum only (t_off_ns).\nvbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 3.\n')
for code,rev,t,r1,r1r,ii,g,sat,off,on in (('C358500','Rev. F, Apr 2017','DTC114EKA',10,'7/10/13',.88,30,'//0.3','0.5','vi_on_V|2|3//|1|VCE 0.3 V, IC 10 mA'),('C22462340','Rev. F, May 2019','DTC124EKA',22,'15.4/22/28.6',.36,56,'/0.1/0.3','0.5','vi_on_V|2|3.0//|1|VCE 0.2 V, IC 5 mA')):
    add('BLUE ROCKET','lcsc/'+code,rev,BR23(JIN),f'50 V 100 mA NPN transistor with built-in {r1} k ohm series and {r1} k ohm base-emitter resistor in SOT-23',f"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|output current, {'peak' if r1==10 else 'collector'}
vi_fwd_max_V|2|//40|1|input, forward: across R1 and the base
vi_rev_max_V|2|//10|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //.2 tj - 150 | the sheet states no board
hfe_ratio|2|{g}//|1|IC 5 mA, VCE 5 V
vce_sat_V|2|{sat}|1|IC 10 mA, IB 0.5 mA into the input pin
vi_off_V|2|//{off}|1|VCE 5 V, IC 100 uA; printed as a largest value
{on}; printed as a smallest value
ii_mA|2|//{ii}|1|input current, input 5 V
iceo_uA|2|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|2|{r1r}|1|built in, from the input pin to the base
r1_r2_ratio|2|0.8/1/1.2|inv|R1 divided by R2; the sheet prints R2/R1 0.8, 1, 1.2
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz""",[],t+' (BLUE ROCKET)',gaps=BIASED+NOTHETA+NOSW+NOLAND+PICS.replace('vbe_on_vs_ic ',''),notes=[WHOLE,f'The sheet limits the output current IO to {50 if r1==10 else 30} mA beside the 100 mA of the collector.'],family=f'BLUE ROCKET digital transistors: R1 {r1} k ohm, R2 {r1} k ohm')
add('GOODWORK','lcsc/C51912407','Rev. 2.0, January 2025',dict(name='SOT-23 (GOODWORK)',body_mm=[2.9,1.3,1.1],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list; p. 4 outline (middles of E and D, height maximum A)'),'50 V 2 A low-saturation NPN transistor in SOT-23',"""L 1 ceo 50 cbo 50 ebo 5 ic 2000 icm 5000
T 1 pd //.3 tj - 150 | first of two printed limits; the sheet does not say what the numbers 1 and 2 mean
pd_2_W|1|//1.2|1|second of two printed limits; the sheet does not say what the numbers 1 and 2 mean
H 2 V2 100:300// 500*:300// 1000p:300// 2000p:200// 3000p:100//
vce_sat_V|2|//280|.001|IC 2 A, IB 100 mA; pulsed
S 2 500,50://.08
B 2 2000p,100://1.1 3000p,300://1.2
O 2 V2 1000p://1.2
F 2 100,5,100:100//
C 2 ob 10://25
I 2 cbo 50://100 ebo 5://100""".replace('vce_sat_V|2|//280|.001|IC 2 A, IB 100 mA; pulsed\nS 2 500,50://.08','S 2 2000p*,100://.28 500,50://.08'),[],'PBSS4350T-GK',gaps=NOTHETA+NOSW+NOCAP+'lands_mm: The pad table on p. 4 prints 1.35 for a distance that the drawing shows from a pad to the middle; it does not say between which edges.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: Drawn (p. 3); not taken over.\n')
add('GOODWORK','lcsc/C51912412','Rev. 2.0, January 2025',dict(name='SOT-223 (GOODWORK)',body_mm=[6.5,3.5,1.8],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.0,1.2,1.7],[2,0,3.0,1.2,1.7],[3,2.3,3.0,1.2,1.7],[4,0,-3.0,3.6,1.7]],note=TOP,loc='p. 4 suggested pad layout: pins 1.2 x 1.7 at 2.3 pitch, tab 3.6 x 1.7, 6.0 between the row middles, 7.7 over all; same page: outline (middles, height maximum A)'),'50 V 3 A low-saturation NPN transistor in SOT-223',"""L 1 ceo 50 cbo 60 ebo 6 ic 3000 icm 5000
T 1 pd //1.35 tj - 150 | the sheet states no board
theta_ja_K_W|2|//92|1|junction to ambient, single-sided board, 1 cm2 of copper at the collector
H 2 V2 500p*:200// 1000p:200// 2000p:100//
S 2 2000p,200://.29 500p,50://.09 1000p,50://.17
B 2 2000p,200://1.2
O 2 V2 1000p://1.1
ft_MHz|2|100//|1|IC 100 mA, VCE 5 V; the sheet states no frequency
C 2 ob 10://30
I 2 cbo 50://100 ebo 5://100""",[],'PBSS4350Z-GK',gaps=PICS+NOSW+NOCAP,notes=['The sheet prints the saturation and base voltages of this NPN part with a minus sign; the size is taken.'])
add('Zetex','lcsc/C155381','Issue 2, March 1994',dict(name='TO-92 (Zetex E-Line)',pins={'1':'C','2':'B','3':'E'},loc='p. 1 (printed 3-179) case drawing names C, B, E',note='Through-hole; the sheet names the leads but does not number them.'),'{v} V 1 A NPN transistor in E-Line',"""L 1 ceo {v} cbo {cb} ebo 5 ic 1000 icm 2000 | pulsed
T 1 pd //1 tj -55 200 | the sheet states no mounting
H 1 V10 150p*:100//300 1000p:/10/
{s}
F 1 50,10,100:100//
C 1 ob 10://15
I 1 cbo {ib}://100 ebo 4://100""",[],{'ZTX454':dict(v=120,cb=140,ib=120,s='S 1 200,20://1.0 150,15://.7\nhfe_200mA_ratio|1|30//|1|IC 200 mA, VCE 1 V; pulsed'),'ZTX455':dict(v=140,cb=160,ib=140,s='S 1 150,15://.7')},gaps=PICS+NOTHETA+NOCAP+'lands_mm body_mm: The sheet gives no dimensions.\nvbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 1.\nstorage_time_ns fall_time_ns: Not in the table; typical curves are drawn as a picture on p. 1.\n')
# ---- Slkor, R+O, YONGYUTAI, UMW and Jingdao
add('Slkor','lcsc/C609802','undated; copy of LCSC part page C609802',dict(name='SOT-23 (Slkor)',body_mm=[2.85,1.295,1.1],pins={'1':'B','2':'E','3':'C'},loc='p. 1 circuit and pin drawing; p. 4 outline (body middles of 2.65-3.05 and 1.19-1.40, height maximum 1.10)'),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 600
T 1 pd //.35 tj -55 150 | {AIR}
H 2 V1 .1:20// 1:40// 10:80// 150*:100//300
hfe_500mA_ratio|2|40//|1|IC 500 mA, VCE 2 V
S 2 150,15://.4 500,50://.75
B 2 150,15:/.75/.95 500,50://1.2
F 2 20,10,100:250//
C 2 ob 5://6.5
I 2 cbo 50://100 ceo 35://100 ebo 5://100""",[],'MMBT4401 (Slkor)',gaps=PICS+NOTHETA+NOSW+'cib_pF: Not in the table; a typical curve is drawn as a picture on p. 3.\nvbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 3.\n'+NOLAND)
add('R+O','lcsc/C20069145','Rev. 2.0',dict(name='SOT-89 (R+O)',body_mm=[4.5,2.5,1.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin table and circuit; p. 3 outline (middles of A and D, height maximum H)',note='The circuit shows the tab as pin 2.'),'50 V 2 A NPN transistor in SOT-89',f"""L 1 ceo 50 cbo 50 ebo 5 ic 2000
T 1 pd //.5 ja //250 tj -55 150 | {AIR}
H 1 V2 500*:70//240 2000:20//
S 1 1000,50://.5
B 1 1000,50://1.2
ft_MHz|2|/120/|1|IC 0.5 A, VCE 2 V; the sheet states no frequency
I 1 cbo 50://100 ebo 5://100""",curves(2,'hfe@10',2,ends=dict(hfe=[('log',1,2000),('log',10,1000)]))+curves(3,'vbeon@.65 cap',2,first=0),'2SC2873 (R+O)',gaps=NOSW+CAPFIG+VBEFIG+'vce_sat_vs_ic: The titles of Fig. 3 and Fig. 4 (p. 2) do not fit their axes: the collector figure runs from 300 to 1000 mV; not taken over.\nlands_mm: The pad layout on p. 3 prints a range for every size and a tab with cut corners; not taken over.\n',notes=[LHJ.format('O (70 to 140) and Y (120 to 240)')])
add('YONGYUTAI','lcsc/C54831185','Rev. 2.0',dict(name='SOT-323 (YONGYUTAI)',pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list',note='The sheet has no outline drawing.'),'160 V 600 mA NPN high-voltage transistor in SOT-323',f"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.2 ja //625 tj - 150 | {AIR}
H 1 V5 1:80// 10*:80//300 50:30//
S 1 10,1://.15 50,5://.2
B 1 10,1://1 50,5://1
F 1 10,10,100:100//300
C 1 ob 10://6
I 1 cbo 120://50 ebo 4://50""",[],'MMBT5551W (YONGYUTAI)',gaps=NOFIG+NOSW+NOCAP+'vbe_on_V: The sheet gives the base voltage in saturation only.\nlands_mm body_mm: The sheet has no outline drawing.\n')
add('UMW','lcsc/C545537','undated; copy of LCSC part page C545537',dict(name='SOT-23 (UMW)',body_mm=[2.9,1.3,1.15],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list; p. 3 outline (middles of D and E, height maximum A)'),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 75 ebo 6 ic 600
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V10 .1:40// 150p*:100//300 500p:42//
S 1 150,15://.3 500p,50://1
B 1 150,15://1.2 500p,50://2.0
F 1 20,20,100:300//
W 1 max 10 25 225 60 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE -0.5 V before | VCC 30 V, IC 150 mA, IB1 = -IB2 = 15 mA
I 1 cbo 60://10 ebo 3://100""",curves(2,'hfe@10 vces@300 vbes@10 vbeon@.6 cap',{'hfe':10,'vbeon':10}),'MMBT2222A (UMW)',gaps=CAPFIG+VBEFIG+NOLAND,notes=['Sold in gain groups L (100 to 200) and H (200 to 300); the limits here are those of the whole type.'])
add('Jingdao','lcsc/C5632440','2020.10',sot23('SOT-23 (Jingdao)',[2.9,1.3,1.1],(.8,.9),2.0,1.9,'p. 3 recommended mounting pad size: pads 0.8 x 0.9, 0.95 from the middle, rows 2.0; same page: outline (middles of E and D, height maximum A); p. 1 pin list'),'160 V 600 mA NPN high-voltage transistor in SOT-23',f"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.3 ja //416 tj -55 150 | {AIR}
H 1 V5 1:80// 10*:100//300 50:50//
S 1 10,1://.15 50,5://.2
B 1 10,1://1 50,5://1
F 1 10,10,100:100//300
C 1 ob 10://6
I 1 cbo 120://50 ebo 4://50""",curves(2,'hfe@1',5,first=2),'MMBT5551 (Jingdao)',gaps=NOSW+NOCAP+'vbe_on_V: Not in the table; the typical curve is drawn on p. 2.\nvce_sat_vs_ic: The axis of Fig. 4 (p. 2) reads V where only mV make sense; not taken over.\nvbe_on_vs_ic cob_vs_vcb: Drawn (p. 2); the lines of the figure are not closed frames for the reader; not taken over.\n',notes=['Sold in gain groups L (100 to 200) and H (200 to 300); the limits here are those of the whole type.'])
# ---- Shikues, KTP, YTL, DOWO and Comchip
add('Shikues','lcsc/C475471','Rev. 08',dict(name='SOT-89 (Shikues)',body_mm=[4.5,2.45,1.6],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},loc='p. 1 pin drawing; p. 3 outline (middles of D and E, height maximum A)'),'25 V 1.5 A NPN transistor in SOT-89',"""L 1 ceo 25 cbo 40 ebo 6 ic 1500
T 1 pd //1 tj - 150 | on a printed circuit board of unstated size
H 1 V1 100*:120//240
S 1 800,80://.5
F 1 50,10,100:/100/
I 1 cbo 35://100""",[],'2SC2873-Y (Shikues)',gaps=PICS+NOTHETA+NOSW+NOLAND+'cob_pF cib_pF: Not in the table; a typical output capacitance is drawn as a picture on p. 2.\nvbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 2.\n',notes=['The gain limits are those of group Y; group O is 70 to 140.','The ratings differ from those of the 2SC2873 of other makers (25 V and 1.5 A here, 50 V and 2 A there).'])
add('KTP','lcsc/C20606365','undated; copy of LCSC part page C20606365',dict(name='TO-220 (KTP)',pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list',note='The sheet has no outline drawing.'),'100 V 6 A NPN power transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 6000 ib 2000
T 1 pw //65 pa //2 tj - 150 | TA 25 C, the sheet states no mounting
H 1 V4 3000*:15//80 300:30//
S 1 6000,600://1.5
O 1 V4 6000://2.0
F 1 500,10,1:3.0//
ices_uA|1|//400|1|VCE 100 V
iebo_mA|1|//1|1|VEB 5 V""",[],'TIP41C (KTP)',gaps=PICS+NOTHETA+NOSW+'cob_pF cib_pF: The sheet gives no capacitances.\nlands_mm body_mm: The sheet has no outline drawing.\n')
add('YTL','lcsc/C53477422','undated; copy of LCSC part page C53477422',six('SOT-363 (YTL)',[2.1,1.25,1.05],(.4,.5),1.9,.65,'p. 3 soldering footprint: pads 0.40 x 0.50, pitch 0.65, 1.90 between the row middles; same page: outline (middles of A and B, height maximum C); p. 1 circuit','E1 B1 C2 E2 B2 C1'),'Two 150 V 600 mA PNP high-voltage transistors in SOT-363',f"""L 1 ceo 150 cbo 160 ebo 5 ic 600
T 1 pd //.2 tj - 150 | {AIR}
H 1 V5 1:50// 10*:60//240 50:50//
S 1 10,1://.2 50,5://.5
B 1 10,1://1 50,5://1
F 1 10,10,100:100//300
C 1 ob 10://6
I 1 cbo 120://50 ebo 3://50""",[],'MMDT5401 (YTL)','P',gaps=PICS.replace('cob_vs_vcb','').rstrip()+'\n'+NOCURVE+NOTHETA+NOSW+NOCAP+'vbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 2.\n',notes=EACH+['The sheet does not say whether the power limit is for one transistor or for both.'])
add('DOWO','lcsc/C49195059','Rev. Z5.02, D240107',dict(name='SOT-223 (DOWO)',body_mm=[6.3,3.5,1.7],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.075,.75,1.6],[2,0,3.075,.75,1.6],[3,2.3,3.075,.75,1.6],[4,0,-3.075,3.4,1.6]],note=TOP,loc='p. 4 mounting pad layout: pins 0.75 x 1.60 at 2.30 pitch, tab 3.40 wide, 4.55 between the rows, 7.75 over all, 6.15 between the row middles; same page: outline (middles of A and B, height maximum C); p. 1 circuit'),'60 V 3 A low-saturation NPN transistor in SOT-223',f"""L 1 ceo 60 cbo 80 ebo 5 ic 3000 icm 6000
T 1 pd //2 ja //62.5 tj -55 150 | {AIR}
H 2 V2 50:75// 500*:75// 1000:75// 2000:40//
S 2 1000,100://.3 3000,300://.6
B 2 1000,100://1.25
O 2 V2 1000://1
C 2 ob 10://30
F 2 100,5,100:140//
t_on_ns|2|/45/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|2|/800/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA
I 2 cbo 80://100 ebo 4://100""",[],'FZT651TA-DW',gaps=PICS.replace(' cob_vs_vcb','')+NOCURVE+NOCAP+'storage_time_ns fall_time_ns: The sheet gives their sum only (t_off_ns).\n')
add('Comchip','lcsc/C5641115','QW-BTR55, Rev. A',sot23('SOT-23 (Comchip)',[2.9,1.3,1.05],(.6,.8),2.02,1.9,'p. 6 suggested pad layout: pads 0.6 x 0.8, 1.9 pitch, rows 2.02; p. 1 outline (body middles, height maximum) and circuit'),'50 V 2 A low-saturation NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 50 ebo 5 ic 2000
T 1 pd //.35 ja //357 tj - 150 | {AIR}
pd_ceramic_W|1|//625|.001|TA 25 C, ceramic substrate 15 x 15 x 0.6 mm
H 2 V2 10p:200// 200p*:300// 1000p:200// 2000p:100// 6000p:/40/
S 2 2000p*,100://.22 100p,10://.02 1000p,10://.2
B 2 2000p,50://1
O 2 V2 2000p://1
C 2 ob 10://20
F 2 50,10,100:100//
t_on_ns|2|/170/|1|VCC 10 V, IC 1 A, IB1 = -IB2 = 10 mA
t_off_ns|2|/750/|1|VCC 10 V, IC 1 A, IB1 = -IB2 = 10 mA
I 2 cbo 40://100 ebo 4://100""",curves(3,'hfe@10 vbes@10 vces@1000 ft cap',{'hfe':2,'ft':10},20,mv='vbes vces',ends=dict(cap=[('log',.1,20),('log',1,1000)]))+[G('vbeon',4,0,2,'100 .',700,y=1e-3,swap=True,label='IC - VBE')],'FMMT619-G',gaps=NOCAP.replace('Not in the table.','Not in the table; the typical curve is in cib_vs_veb.')+'storage_time_ns fall_time_ns: The sheet gives their sum only (t_off_ns).\n')
# ---- Amsem and more of JSMSEMI and Hottech
add('Amsem','lcsc/C7528937','Document 8060628, revision 21-Apr-28',six('SOT-363 (Amsem)',[2.1,1.25,1.0],(.4,.816),1.94,.65,'p. 3 soldering pattern: pads 0.400 x 0.816, pitch 0.650, 1.940 between the row middles; same page: outline (body middles, height maximum A); p. 1 circuit','E1 B1 C2 E2 B2 C1'),'Two 45 V 200 mA NPN transistors in SOT-363',f"""L 1 ceo 45 cbo 50 ebo 6 ic 200
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V5 2p:200//450
S 1 10,.5://.25 100,5://.65
B 1 100,5:/.7/ 10,.5:/.9/
O 1 V5 2:.58/.665/.7
F 1 10,5,100:/200/
C 1 ob 10:/2/
I 1 cbo 30://15 ebo 5://100""",[],'BC847BS (Amsem)',gaps=PICS.replace(' cob_vs_vcb','')+NOCURVE+NOCAP+NOSW,notes=EACH+['The typical base voltages in saturation are printed the wrong way round (0.9 V at 10 mA, 0.7 V at 100 mA); given as printed.'])
add('JSMSEMI','lcsc/C916390','undated; copy of LCSC part page C916390',sot23('SOT-23 (JSMSEMI)',[2.9,1.3,1.1],(.8,.9),2.0,1.9,'p. 4 soldering footprint: pads 0.80 x 0.90, 0.95 from the middle, rows 2.00; same page: outline (middles of A and B, height maximum C); p. 1 pin drawing'),'25 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 tj -55 150 | {AIR}
H 2 V1 50*:120//350 500:50//
S 2 500,50://.6
B 2 500,50://1.2
F 2 20,6,30:150//
I 2 cbo 40://100 ceo 20://100 ebo 5://100""",[],'S8050 (JSMSEMI)',gaps=PICS.replace('vbe_on_vs_ic cob_vs_vcb','').rstrip()+'\nvbe_on_vs_ic cob_vs_vcb: The sheet draws no such curve.\n'+NOTHETA+NOSW+'cob_pF cib_pF: The sheet gives no capacitances.\nvbe_on_V: The sheet gives the base voltage in saturation only.\n',notes=['Sold in gain groups L (120 to 200) and H (200 to 350); the limits here are those of the whole type.'])
hot('C181168',None,'50 V 100 mA NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 60 ebo 5 ic 100
T 1 pd //.2 ja //625 tj - 150 | {AIR}
H 1 V6 1:90/200/600
S 1 100,10://.3
B 1 100,10://1
ft_MHz|1|/250/|1|IC 10 mA, VCE 6 V; the sheet states no frequency
I 1 cbo 60://100 ebo 5://100""",'2SC1623 (Hottech)',gaps=PICS+NOSW+'cob_pF cib_pF: Not in the table; typical curves are drawn as a picture on p. 2.\nvbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 2.\n',notes=[LHJ.format('L4 (90 to 180), L5 (135 to 270), L6 (200 to 400) and L7 (300 to 600)')])
hot('C181151',None,'45 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 45 cbo 50 ebo 5 ic 500
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V1 100*:100//600 500:40//
S 1 500,50://.7
B 1 500,50://1.2
O 1 V1 500://1.2
F 1 10,5,100:100//
C 1 ob 10:/10/
I 1 cbo 45://100 ebo 4://100""",'BC817 (Hottech)',figs=curves(2,'hfe@10 vbes@10 vces@300 vbeon@.6 cap',1),gaps=NC,notes=[LHJ.format('16 (100 to 250), 25 (160 to 400) and 40 (250 to 600)')])
hot('C181163',None,'25 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V1 50*:120//400 500:40//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
C 1 ob 6://8
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",'S9013 (Hottech)',figs=curves(2,'hfe@10 vces@50 vbes@10 vbeon@.65 cap',1,mv='vces'),gaps=NC+VBEFIG,notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400)')])
TO92L = lambda page:dict(name='TO-92L (JSCJ)',body_mm=[4.9,3.9,8.0],pins={'1':'E','2':'C','3':'B'},lands_mm=[[1,-1.27,0,.8,.7],[2,0,0,.8,.7],[3,1.27,0,.8,.7]],loc=f'p. 1 pin list; p. {page} outline, middles of D (4.75-5.05), A (3.75-4.05) and E (7.85-8.15), and suggested pad layout: 0.8 x 0.7 at 1.27',note='Through-hole; the collector is the middle lead.')
cj('C9632','B, Oct 2014',TO92L(3),'50 V 2 A PNP transistor in TO-92L',f"""L 1 ceo 50 cbo 50 ebo 5 ic 2000
T 1 pd //.9 tj - 150 | the sheet states no mounting
H 1 V2 500*:70//240 1500:40//
S 1 1000,50://.5
B 1 1000,50://1.2
ft_MHz|1|/100/|1|IC 500 mA, VCE 2 V; the sheet states no frequency
C 1 ob 10:/40/
I 1 cbo 50://1000 ebo 5://1000
t_on_ns|1|/0.1/|1000|VCC 30 V, IC 1 A, IB1 50 mA
storage_time_ns|1|/1/|1000|VCC 30 V, IC 1 A, IB1 = -IB2 = 50 mA
fall_time_ns|1|/0.1/|1000|VCC 30 V, IC 1 A, IB1 = -IB2 = 50 mA""",'2SA1020 (JSCJ)','P',figs=curves(2,'hfe@50 vces@1500 vbes@50 vbeon@.65 cap',2,20,ends=NEG(hfe=[('log',10,2000),('lin',0,400)],vces=[('log',10,2000),('lin',0,.6)],vbes=[('log',10,2000),('lin',.4,1.4)],vbeon=[('lin',.2,1.2),('log',10,2000)],cap=[('log',.1,20),('log',1,1000)])),gaps=NOTHETA+CEB+VBEFIG,notes=[LHJ.format('O (70 to 140) and Y (120 to 240)')])
cj('C181059','C, Oct 2014',cj23(3),'50 V 150 mA PNP transistor in SOT-23',f"""L 1 ceo 50 cbo 50 ebo 5 ic 150
T 1 pd //.15 ja //833 tj - 150 | {AIR}
H 1 V6 2:70//400
S 1 100,10://.3
ft_MHz|1|80//|1|IC 1 mA, VCE 10 V; the sheet states no frequency
C 1 ob 10://7
noise_figure_dB|1|//10|1|VCE 6 V, IC 0.1 mA, f 1 kHz, source 10 k ohm
I 1 cbo 50://100 ebo 5://100""",'2SA1162 (JSCJ)','P',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@.6 cap ft',dict(hfe=6,ft=10),mv='vces',ends=NEG(hfe=[('log',.1,150),('lin',0,300)],vces=[('log',.3,150),('log',10,500)],vbes=[('log',.2,150),('lin',0,1.2)],vbeon=[('lin',.2,1.0),('log',.1,150)],cap=[('log',.1,20),('log',1,20)],ft=[('log',1,100),('log',100,300)])),gaps=NC+VBEFIG,notes=[LHJ.format('O (70 to 140), Y (120 to 240) and GR (200 to 400)')])
cj('C2910167','Rev. 2.0',cj23(3),'80 V 500 mA PNP transistor in SOT-23',f"""L 1 ceo 80 cbo 80 ebo 5 ic 500
T 1 pd //.2 tj -55 150 | {AIR}
H 1 V3 100:120//390
S 1 500,50://.5
ft_MHz|1|/180/|1|IC 50 mA, VCE 10 V, f 100 MHz
C 1 ob 10:/11/
I 1 cbo 50://500 ebo 4://500""",'2SB1198 (JSCJ)','P',figs=curves(2,'hfe@10 vbes@10 vces@30 vbeon@600 ft cap',dict(hfe=3,ft=10),mv='vbes vces vbeon',ends=NEG(hfe=[('log',1,500),('log',10,500)],vbes=[('log',1,500),('lin',0,1000)],vces=[('log',1,500),('log',10,1000)],vbeon=[('lin',0,1000),('log',1,500)],ft=[('log',3,100),('log',1,1000)],cap=[('log',.1,20),('log',1,1000)])),gaps=NC+NOTHETA+VBEFIG,notes=[LHJ.format('Q (120 to 270) and R (180 to 390)')])
cj('C79053','D, Mar 2016',TO92L(3),'50 V 2 A PNP transistor in TO-92L',f"""L 1 ceo 50 cbo 60 ebo 6 ic 2000
T 1 pd //.75 tj - 150 | the sheet states no mounting
H 1 V2 100*:100//560 1500:40//
S 1 1000,50://.4
B 1 1000,50://1.2
ft_MHz|1|150//|1|IC 50 mA, VCE 10 V; the sheet states no frequency
I 1 cbo 50://100 ebo 4://100""",'2SB892 (JSCJ)','P',figs=curves(2,'hfe@10 vces@500 vbes@10 vbeon@600 cap',2,20,mv='vbes vces vbeon',ends=NEG(hfe=[('log',1,2000),('log',10,1000)],vces=[('log',1,2000),('log',10,400)],vbes=[('log',1,2000),('lin',200,1200)],vbeon=[('lin',200,1200),('log',1,2000)],cap=[('log',.1,20),('log',10,1000)])),gaps=NOTHETA+NOSW+CAPFIG+VBEFIG,notes=[LHJ.format('R (100 to 200), S (140 to 280), T (200 to 400) and U (280 to 560)')])
cj('C2910148','Rev. 2.0',cj23(3),'50 V 200 mA NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 50 ebo 6 ic 200
T 1 pd //.15 tj -55 150 | {AIR}
H 1 V6 1*:150//800 .1:50//
S 1 100,10://.3
B 1 100,10://1
ft_MHz|1|180//|1|IC 10 mA, VCE 6 V; the sheet states no frequency
C 1 ob 6://4
noise_figure_dB|1|//15|1|VCE 6 V, IE 0.1 mA, f 1 kHz, source 2 k ohm
I 1 cbo 50://100 ebo 6://100""",'2SC3052 (JSCJ)',figs=curves(2,'hfe@10 vbes@10 vces@100 ft cap',6,mv='vces',ends=NEG(hfe=[('log',.1,150),('log',10,1000)],vbes=[('log',1,150),('lin',.4,1.0)],vces=[('log',1,150),('lin',0,300)],ft=[('log',1,100),('lin',0,400)],cap=[('log',.1,20),('log',1,20)])),gaps=NC+NOTHETA+'vbe_on_V: The sheet gives the base voltage in saturation only.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only (vbe_sat_vs_ic).\n',notes=[LHJ.format('E (150 to 300), F (250 to 500) and G (400 to 800)')])
cj('C3034826','Rev. 2.0',dict(name='TO-92MOD (JSCJ)',body_mm=[6.0,4.9,8.6],pins={'1':'E','2':'C','3':'B'},lands_mm=[[1,-1.5,0,1.0,.8],[2,0,0,1.0,.8],[3,1.5,0,1.0,.8]],loc='p. 1 pin list; p. 4 outline, middles of D (5.9-6.1), A (4.8-5.0) and E (8.5-8.7), and suggested pad layout: 1.0 x 0.8 at 1.5',note='Through-hole; the collector is the middle lead.'),'{v} V 1 A NPN transistor in TO-92MOD',f"""L 1 ceo {{v}} cbo 120 ebo 5 ic 1000
T 1 pd //.9 tj -55 150 | the sheet states no mounting
H 2 V5 150*:60//320 500:30//
S 2 500,50://1
O 2 V5 150://1.5
ft_MHz|2|/140/|1|IC 150 mA, VCE 5 V; the sheet states no frequency
C 2 ob 10:/12/
I 2 cbo 100://10000 ebo 4://10000""",{'2SD667 (JSCJ)':dict(v=80),'2SD667A (JSCJ)':dict(v=100)},figs=curves(3,'hfe@10 vbes@10 vces@300 ft cap vbeon@600',5,mv='vbes vces vbeon'),gaps=NOTHETA+NC,notes=[LHJ.format('B (60 to 120), C (100 to 200) and D (160 to 320)')])
# ---- more of ROHM: 80 V and 30 V in MPT3, the 2SCR523 and 2SAR523 series
RSW = lambda ic,ib,vcc:f'VCC {vcc} V, IC {ic} A, IB1 = IB2 = {ib} mA'
RCIB = 'cib_pF: Not in the table; a typical curve is drawn on p. 5 and not taken over.\n'
RCURVES = 'hfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn on p. 3 to 5; not taken over.'
for code,rev,mpn,pol,v,ic,icm,ptab,hfe,sat,cob,ft,ftie,ton,ts,tf,sw,nrnd in (('2scr514p','20150731 Rev.002','2SCR514P','N',80,700,1400,2,'H 2 V3 100:120//390','S 2 300p,15:/.1/.3',6,320,200,50,650,100,(.35,35,10),1),('2sar514p','2013.04 Rev.B','2SAR514P','P',80,700,1400,1,'H 2 V3 100:120//390','S 2 300p,15:/.2/.4',10,380,200,50,350,50,(.35,35,10),1),
    ('2scr554p','20150731 Rev.002','2SCR554P','N',80,1500,3000,2,'H 2 V3 100:120//390','S 2 500p,25:/.1/.3',10,300,200,50,600,60,(.7,70,10),1),('2sar542p','2014.02 Rev.C','2SAR542P','P',30,5000,10000,1,'H 2 V2 500:200//500','S 2 2000p,100:/.2/.4',40,240,100,45,200,25,(2.5,250,10),0),('2sar552p','2013.04 Rev.B','2SAR552P','P',30,3000,6000,1,'H 2 V2 500:200//500','S 2 1000p,50:/.2/.4',25,330,100,35,210,15,(1.5,150,10),1)):
    add('ROHM','rohm/'+code,rev,mpt3(),f"{v} V {ic/1000:g} A low-saturation {'PNP' if pol=='P' else 'NPN'} transistor in SOT-89",f'L {ptab} ceo {v} cbo {v} ebo 6 ic {ic} icm {icm} | single pulse, 10 ms\nT {ptab} pd //.5 tj -55 150 | '+ROLAND+'\n'+CER.format(ptab)+f"""
{hfe}
{sat}
C 2 ob 10:/{cob}/
ft_MHz|2|/{ft}/|1|IE {ftie} mA, VCE 10 V, f 100 MHz
I 2 cbo {v}://1000 ebo 4://1000
t_on_ns|2|/{ton}/|1|{RSW(*sw)}
W 2 typ - - {ts} {tf} | - | {RSW(*sw)}""",[],mpn,pol,gaps=RO+RCIB+RCURVES,notes=[NRND]*nrnd+(['The power row of the sheet names the 2SAR533P.'] if mpn=='2SAR542P' else []))
for code,mpn,pol in (('2scr523ebtl-e','2SCR523','N'),('2sar523ebtl-e','2SAR523','P')):
    add('ROHM','rohm/'+code,'20151204 Rev.002',None,f"50 V 100 mA {'PNP' if pol=='P' else 'NPN'} transistor in {{case}}",f"""L 2 ceo 50 cbo 50 ebo 5 ic 100 icm 200 | pulsed
T 2 pd //{{pd}} tj -55 150 | {ROLAND}
H 2 V6 1:120//560
S 2 50,5:{'/.1/.3' if pol=='N' else '/.15/.4'}
C 2 ob 10:/{'1.6' if pol=='N' else '2.0'}/
ft_MHz|2|/{350 if pol=='N' else 300}/|1|IE 10 mA, VCE 10 V, f 100 MHz
I 2 cbo 50://100 ebo 5://100""",[],{mpn+s:dict(case=c,pd=pd,package=dict(name=f'{c} (ROHM {n})',body_mm=b,pins={'1':'B','2':'E','3':'C'},loc=f'p. 1 outline and circuit; body D and E middles, A middle {p}')) for s,c,n,pd,b,p in (('M','SOT-723','VMT3, SC-105AA',.15,[1.2,.8,.5],'p. 6'),('EB','SOT-416FL','EMT3F, SC-89',.15,[1.6,.86,.75],'p. 7'),('UB','SOT-323FL','UMT3F, SC-85',.2,[2.0,1.25,.95],'p. 8'))},pol,
        gaps=RO+NOSW+RCIB+'vbe_on_V: The sheet has no table value; a typical curve is drawn on p. 3.\nhfe_vs_ic vbe_on_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC)
# ---- more of JSCJ: the KTA and KTC types
cj('C41464','B, Oct 2014',TO92L(2),'120 V 800 mA PNP transistor in TO-92L',f"""L 1 ceo 120 cbo 120 ebo 5 ic 800
T 1 pd //1 tj - 150 | the sheet states no mounting
H 1 V5 100:80//240
S 1 500,50://1.0
O 1 V5 500://1.0
ft_MHz|1|/120/|1|IC 100 mA, VCE 5 V; the sheet states no frequency
C 1 ob 10://40
I 1 cbo 120://100 ebo 5://100""",'KTA1023 (JSCJ)','P',gaps=NOFIG+NOTHETA+NOSW+NOCAP,notes=[LHJ.format('O (80 to 160) and Y (120 to 240)')])
cj('C8531','A, May 2011',cj23(),'30 V 800 mA NPN transistor in SOT-23',f"""L 1 ceo 30 cbo 35 ebo 5 ic 800
T 1 pd //.2 tj - 150 | {AIR}
H 1 V1 100:100//320
S 1 500,20://.5
O 1 V1 10:.5//.8
F 1 10,5,100:/120/
C 1 ob 10:/13/
I 1 cbo 30://100 ebo 5://100""",'KTC3265 (JSCJ)',figs=curves(2,'hfe@10 vces@200 vbes@10 vbeon@.65 cap ft',dict(hfe=1,ft=5),25,mv='vces'),gaps=NOTHETA+NC+'lands_mm body_mm: The sheet has no outline drawing.\n',notes=[LHJ.format('O (100 to 200) and Y (160 to 320)')])
cj('C2991985','Rev. 2.0',cj23(2),'30 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 30 cbo 35 ebo 5 ic 500
T 1 pd //.2 tj -55 150 | {AIR}
H 1 V1 100:70//400
S 1 100,10://.25
ft_MHz|1|/300/|1|IC 20 mA, VCE 6 V; the sheet states no frequency
C 1 ob 6:/7/
I 1 cbo 35://100 ebo 5://100""",'KTC3876 (JSCJ)',gaps=NOFIG+NOTHETA+NOSW+NOCAP+'vbe_on_V: The row of the table (1 V maximum) prints 100 mA as a base current; not taken over.\n',notes=[LHJ.format('O (70 to 140), Y (120 to 240) and GR (200 to 400)')])
cj('C2910412','Rev. 2.0',{**TO92E,'pins':{'1':'C','2':'B','3':'E'},'lands_mm':[[1,-1.27,0,.8,.7],[2,0,0,.8,.7],[3,1.27,0,.8,.7]],'loc':'p. 1 pin list; p. 4 outline, middles of D (4.3-4.7), A (3.3-3.7) and E (4.3-4.7), and suggested pad layout: 0.80 x 0.70 at 1.27'},'{v} V 800 mA PNP transistor in TO-92',"""L 1 ceo {v} cbo {cb} ebo 5 ic 800
T 1 pd //.625 tj -55 150 | the sheet states no mounting
H 2 V1 100:100//630 300:40//
S 2 500,50://.7
B 2 500,50://1.2
O 2 V1 300://1.2
F 2 10,5,100:260//
C 2 ob 10:/12/
I 2 cbo {vb}://100 ceo {vc}://200 ebo 4://100""",{'BC327 (JSCJ)':dict(v=45,cb=50,vb=45,vc=40),'BC328 (JSCJ)':dict(v=25,cb=30,vb=25,vc=20)},'P',figs=curves(3,'hfe@20 vces@100 vbes@10 vbeon@.6 ft cap',dict(hfe=1,ft=5),ends=NEG(hfe=[('log',7,800),('log',10,1000)],vces=[('log',.3,800),('log',.01,1)],vbes=[('log',1,800),('log',.1,2)],vbeon=[('lin',0,1.2),('log',.1,800)],ft=[('log',5,100),('log',10,1000)],cap=[('log',.1,20),('log',1,100)])),gaps=NOTHETA+NC,notes=[LHJ.format('16 (100 to 250), 25 (160 to 400) and 40 (250 to 630)')])
cj('C8533','B, Mar 2012',cj23(),'50 V 150 mA NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 60 ebo 5 ic 150
T 1 pd //.2 tj - 150 | {AIR}
H 1 V6 2:130//400
S 1 100,10://.25
B 1 100,10://1
F 1 1,10,30:80//
I 1 cbo 60://100 ceo 50://100 ebo 5://100""",'C1815 (JSCJ)',figs=curves(2,'hfe@10 vces@50 vbes@10 vbeon@650 ft cap',dict(hfe=6,ft=10),mv='vbes vces vbeon',ends=NEG(hfe=[('log',.1,150),('log',10,1000)],vces=[('log',1,150),('log',10,500)],vbes=[('log',.1,150),('log',100,2000)],vbeon=[('lin',0,1200),('log',.1,150)],ft=[('log',.1,100),('log',10,1000)],cap=[('log',.1,20),('log',.1,50)])),gaps=NOTHETA+NOSW+CAPFIG+VBEFIG+'lands_mm body_mm: The sheet has no outline drawing.\n',notes=[LHJ.format('L (130 to 200) and H (200 to 400)')])
cj('C8535','A, May 2011',cj23(),'50 V 150 mA NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 60 ebo 5 ic 150
T 1 pd //.2 tj - 150 | {AIR}
H 1 V6 1*:130//400 .1:40//
S 1 100,10://.3
B 1 100,10://1
F 1 10,6,30:150//
C 1 ob 10://3.0
noise_figure_dB|1|/4/10|1|VCE 6 V, IC 0.1 mA, source 10 k ohm, f 1 kHz
I 1 cbo 60://100 ebo 5://100""",'C945 (JSCJ)',figs=curves(2,'hfe@10 vces@50 vbes@10 cap',6,mv='vbes vces',ends=NEG(hfe=[('log',.7,150),('log',10,1000)],vces=[('log',1,150),('log',10,300)],vbes=[('log',.1,150),('lin',200,1000)],cap=[('log',.1,10),('lin',0,15)])),gaps=NOTHETA+NC+'vbe_on_V: The sheet gives the base voltage in saturation only.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only (vbe_sat_vs_ic).\nlands_mm body_mm: The sheet has no outline drawing.\n',notes=[LHJ.format('L (130 to 200) and H (200 to 400)')])
di('C429857','DS30062 Rev. 6-2',dict(name='SOT-23 (Diodes)',body_mm=[2.9,1.3,1.1],pins={'1':'B','2':'E','3':'C'},loc='p. 1 outline (middles of H 2.80-3.00 and B 1.20-1.40, maximum of K) and drawing of the leads',note='The sheet names the leads and does not number them; numbered here as usual for this case.'),'300 V 500 mA NPN high-voltage transistor in SOT-23',"""L 1 ceo 300 cbo 300 ebo 6 ic 500
T 1 pd //.3 ja //417 tj -55 150 | FR-4 board, 1 x 0.85 inch, suggested pad layout
H 1 V10 1p:25// 10p*:40// 30p:40//
S 1 20p,2://.5
B 1 20p,2://.9
C 1 ob 20://3
F 1 10,20,100:50//
I 1 cbo 200://100 ebo 6://100""",'MMBTA42-7-F',gaps=NOSW+NOCAP+NOCURVE+'vbe_on_V: Not in the table; a typical curve is drawn on p. 2.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: Drawn (p. 2); the gain axis runs to 10000 under the title "normalized", so none of the page was taken over.\n'+NOLAND)
nx('C552244','13 October 2022',ncase('SOT-23 (Nexperia SOT23, TO-236AB)',[2.9,1.3,1.1],(.6,.7),2.0,1.9,9,10,2),'50 V 500 mA NPN transistor with built-in 10 k ohm series and 10 k ohm base-emitter resistor in SOT-23',f"""L 3 ceo 50 cbo 50
ic_max_A|3|//500|.001|output current
vi_fwd_max_V|3|//50|1|input, forward: across R1 and the base
vi_rev_max_V|3|//10|1|input, reverse: across R1 and R2 or the emitter junction
T 3 pd //.32 tj - 175 | {FN}
T 4 ja //470 | {FN}
hfe_ratio|5|70//|1|IC 50 mA, VCE 5 V
vce_sat_V|5|//100|.001|IC 50 mA, IB 2.5 mA into the input pin
vi_off_V|5|//.6|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_off_highest_V|5|/1/1.5|1|VCE 5 V, IC 100 uA; some parts are off up to the largest value
vi_on_V|5|3//|1|VCE 0.3 V, IC 20 mA; the part is on at or above this; printed as a largest value
vi_on_lowest_V|5|1/1.9/|1|VCE 0.3 V, IC 20 mA; some parts are on from the smallest value
iebo_mA|5|//0.4|1|VEB 5 V, through both resistors
iceo_uA|5|//0.5|1|VCE 50 V, input open
icbo_nA|5|//100|1|VCB 50 V, 25 C
r1_kohm|5|7/10/13|1|built in, from the input pin to the base
r1_r2_ratio|5|0.9/1/1.1|inv|R1 divided by R2; the sheet prints R2/R1 0.9, 1, 1.1
C 5 ob 10:/7/
ft_MHz|5|/225/|1|IC 50 mA, VCE 5 V, f 100 MHz; of the built-in transistor""",'PDTD114ET',figs=[nfig('hfe',4,5,2,5,('log',0,3),(-1,3),'100 . -40',at=10),nfig('vces',5,5,3,20,('log',-2,-1),(0,3),'100 . -40',at=10),nfig('cap',9,6,4,'1 MHz',(0,10),('lin',0,50),'cob_vs_vcb',at=10),nfig('ft',10,7,1,5,('log',0,3),(-1,3),'ft_vs_ic',at=10)],
  gaps='vebo_max_V: The base is not a pin; the reverse limit of the input is vi_rev_max_V.\nvbe_on_V: The base is behind R1; the input voltages are vi_off_V and vi_on_V.\nvbe_on_vs_ic: The base is behind R1; the input voltage against current is drawn on p. 6.\n'+NOSW+NOCAP,notes=[WHOLE],family='Nexperia digital transistors, 500 mA: R1 10 k ohm, R2 10 k ohm')
RO3 = {'M':('SOT-723','VMT3, SC-105AA',.15,[1.2,.8,.5]),'EB':('SOT-416FL','EMT3F, SC-89',.15,[1.6,.86,.75]),'UB':('SOT-323FL','UMT3F, SC-85',.2,[2.0,1.25,.95])}
add('ROHM','lcsc/C96459','20160325 Rev.002',None,'50 V 100 mA NPN transistor with built-in 4.7 k ohm series and 47 k ohm base-emitter resistor in {case}',"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|collector current of the built-in transistor
io_max_A|2|//100|.001|output current of the whole part
vi_fwd_max_V|2|//30|1|input, forward: across R1 and the base
vi_rev_max_V|2|//5|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //{pd} tj - 150 | """+ROLAND+"""
hfe_ratio|2|80//|1|IC 5 mA, VCE 10 V
vce_sat_V|2|/50/150|.001|IC 5 mA, IB 0.5 mA into the input pin
"""+VI.format(pg=2,off='0.5',on='1.1',onv=.3,onma=5)+"""
ii_mA|2|//1.8|1|input current, input 5 V
iceo_nA|2|//500|1|VCE 50 V, input at 0 V
r1_kohm|2|3.29/4.7/6.11|1|built in, from the input pin to the base
r1_r2_ratio|2|8/10/12|inv|R1 divided by R2; the sheet prints R2/R1 8, 10, 12
ft_MHz|2|/250/|1|IE 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor""",[],{'DTC043Z'+k:dict(case=c,pd=pd,package=dict(name=f'{c} (ROHM {n})',body_mm=b,pins=JIN,loc=f'p. 1 outline and inner circuit; p. {p} dimensions, middles of D, E and A')) for (k,(c,n,pd,b)),p in zip(RO3.items(),(5,6,7))},
  gaps=BIASED+RO+NOSW+'hfe_vs_ic vce_sat_vs_ic cob_vs_vcb: '+PIC,notes=[WHOLE],family='ROHM digital transistors, DTC043Z: R1 4.7 k ohm, R2 47 k ohm')
add('ROHM','rohm/dtc114tebtl-e','20160129 Rev.003',None,'50 V 100 mA NPN transistor with built-in 10 k ohm series base resistor in {case}',"""L 2 ceo 50 cbo 50 ebo 5 ic 100
T 2 pd //{pd} tj -55 150 | """+ROLAND+"""
H 2 V5 1:100/250/600
S 2 10,1://.3
r1_kohm|2|7/10/13|1|built in, from the input pin to the base; no base-emitter resistor
ft_MHz|2|/250/|1|IE 5 mA, VCE 10 V, f 100 MHz; of the built-in transistor
I 2 cbo 50://500 ebo 4://500""",[],{'DTC114T'+k:dict(case=p['name'].split(' (')[0],pd=pd/1000,package={**p,'loc':f'p. 1 inner circuit; p. {pg} dimensions, middles of D and E, maximum of A'}) for (k,(p,pd)),pg in zip(ROHM3.items(),(6,8,9))},
  gaps=RO+NOSW+'cob_pF cib_pF: The sheet gives no capacitances.\nvbe_on_V: The base is behind R1; the sheet draws the input voltage against current (p. 3).\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: '+PIC+'\n'+NOCURVE,notes=[WHOLE.replace('resistors','resistor')],family='ROHM digital transistors, DTC114T: R1 10 k ohm, no R2')
cj('C3031835','Rev. 2.0',six('SOT-563 (JSCJ)',[1.6,1.2,.6],(.32,.7),1.4,.5,'p. 3 suggested pad layout: pads 0.32 x 0.7, pitch 0.5, rows 1.4 apart; same page: outline (middles of D and E1, maximum of A); p. 1 circuit','E1 B1 C2 E2 B2 C1'),'Two 45 V 100 mA PNP transistors in SOT-563',f"""L 1 ceo 45 cbo 50 ebo 5 ic 100
T 1 pd //.15 ja //833 tj -55 150 | {AIR}
H 1 V5 2:220//475
S 1 10,.5://.1 100,5://.4
B 1 10,.5:/.7/ 100,5:/.9/
O 1 V5 2:.6//.75 10://.82
F 1 10,5,100:100//
C 1 ob 10://4.5
noise_figure_dB|1|//10|1|VCE 5 V, IC 0.2 mA, source 2 k ohm, f 1 kHz, BW 200 Hz
I 1 cbo 30://15""",'BC857BV (JSCJ)','P',figs=curves(2,'hfe@10 vces@10 vbes@10 vbeon@.65 ft cap',5,20,ends=NEG(hfe=[('log',.1,100),('log',10,1000)],vces=[('log',.1,100),('log',.01,1)],vbes=[('log',.1,100),('log',.1,2)],vbeon=[('lin',0,1.2),('log',.1,100)],ft=[('log',.1,100),('log',10,500)],cap=[('log',.1,20),('log',1,30)])),gaps=NC,notes=EACH+['The sheet does not say whether the power limit is for one transistor or for both.'])
JD14 = dict(zip('123',('B (input, through R1)','E','C')))
cj('C13490','F, Sep 2013',None,'50 V 100 mA NPN transistor with built-in 10 k ohm series and 47 k ohm base-emitter resistor in {case}',"""vceo_max_V|2|//50|1|supply voltage VCC: collector to emitter
ic_max_A|2|//100|.001|peak collector current
io_max_A|2|//70|.001|output current of the whole part
vi_fwd_max_V|2|//40|1|input, forward: across R1 and the base
vi_rev_max_V|2|//6|1|input, reverse: across R1 and R2 or the emitter junction
T 2 pd //{pd} tj - 150 | the sheet states no board
hfe_ratio|2|68//|1|IC 5 mA, VCE 5 V
vce_sat_V|2|//0.3|1|IC 5 mA, IB 0.25 mA into the input pin
vi_off_V|2|//0.3|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_on_V|2|1.4//|1|VCE 0.3 V, IC 1 mA; the part is on at or above this; printed as a largest value
ii_mA|2|//0.88|1|input current, input 5 V
iceo_uA|2|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|2|7/10/13|1|built in, from the input pin to the base
r1_r2_ratio|2|3.7/4.7/5.7|inv|R1 divided by R2; the sheet prints R2/R1 3.7, 4.7, 5.7
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz""",{f'DTC114Y{s} (JSCJ)':dict(pd=pd,case=c,package=dict(name=c+' (JSCJ)',pins=JD14 if s!='SA' else {'1':'E','2':'C','3':'B (input, through R1)'},loc='p. 1 pin lists: IN, GND, OUT',note='The sheet has no outline drawing.')) for s,pd,c in (('M',.1,'SOT-723'),('E',.15,'SOT-523'),('UA',.2,'SOT-323'),('KA',.2,'SOT-23-3L'),('CA',.2,'SOT-23'),('SA',.3,'TO-92S'))},
  gaps=BIASED.replace('cob_pF cib_pF: The sheet gives no capacitances.','cob_pF cib_pF: Not in the table; the output capacitance is drawn on p. 3.')+NOTHETA+NOSW+PICS.replace('vbe_on_vs_ic ','')+'lands_mm body_mm: The sheet has no outline drawing.\n',notes=[WHOLE],family='JSCJ digital transistors, DTC114Y: R1 10 k ohm, R2 47 k ohm')
add('ROHM','lcsc/C703596','2009.12 Rev.C',None,'20 V 50 mA NPN RF transistor in {case}, 1.5 GHz',"""L 1 ceo 20 cbo 30 ebo 3 ic 50
T 1 pd //{pd} tj - 150 | the sheet states no board
H 1 V10 10:82//180
S 1 20,4://.5
ft_MHz|1|600/1500/|1|IE 10 mA, VCE 10 V, f 200 MHz
C 1 ob 10:/.9/1.5
noise_figure_dB|1|/4.5/|1|VCE 12 V, IC 2 mA, f 200 MHz, source 50 ohm
rbb_cc_ns|1|/6/13|.001|VCB 10 V, IC 10 mA, f 31.8 MHz; collector-base time constant
I 1 cbo 15://500 ebo 2://500""",[G('hfe',2,0,10,'.',10,label='Fig. 1')],{m:dict(case=c,pd=pd,package=dict(name=f'{c} (ROHM {n})',body_mm=b,pins=pins,loc='p. 1 dimensions, nominal, and pin lists',**({'note':ROHM3['E'][0]['note'].replace('(input) ','')} if pins is REB else {}))) for REB in [{'1':'E','2':'B','3':'C'}] for m,c,n,pd,b,pins in (('2SC5661','SOT-723','VMT3',.15,[1.2,.8,.5],{'1':'B','2':'E','3':'C'}),('2SC4725','SOT-416','EMT3, SC-75A',.15,[1.6,.8,.7],REB),('2SC4082','SOT-323','UMT3, SC-70',.2,[2.0,1.25,.9],REB),('2SC3837K','SOT-346','SMT3, SC-59',.2,[2.9,1.6,1.1],REB))},
  gaps=NOTHETA+NOSW+'cib_pF: The sheet gives none.\nvbe_on_V vbe_on_vs_ic: The sheet gives no base voltage.\nvce_sat_vs_ic cob_vs_vcb: Drawn (p. 2); not taken over.\nlands_mm: The sheet gives the outline only, no footprint.\n',notes=['Sold in the gain groups N and P; the sheet prints the limits of both together.'])
cj('C2144','C, Aug 2012',cj23(),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 600
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V1 150:100//300
S 1 150,15://.4
B 1 150,15://.95
F 1 20,10,100:250//
W 1 max 15 20 225 30 | VCC 30 V, IC 150 mA, IB1 15 mA, VBE -2 V before | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
I 1 cbo 50://100 ceo 30://100 ebo 5://100""",'MMBT4401 (JSCJ)',figs=curves(2,'hfe@10 vbes@10 vces@300 vbeon@600 - cap',1,mv='vbes vces vbeon',ends=NEG(hfe=[('log',1,600),('log',10,1000)],vbes=[('log',.1,600),('lin',0,1000)],vces=[('log',.1,600),('log',10,1000)],vbeon=[('lin',0,1200),('log',.1,600)],cap=[('log',.1,30),('log',1,100)])),gaps=CAPFIG+VBEFIG+'lands_mm body_mm: The sheet has no outline drawing.\n')
add('LGE','lcsc/C402273','20170701-P1',dict(name='SOT-23 (LGE)',body_mm=[2.9,1.3,1.0],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list and outline (middles of A and B, typical C)'),'40 V 100 mA PNP switching transistor in SOT-23',"""L 1 ceo 40 cbo 40 ebo 6 ic 100 icm 200
T 1 pd //.25 tj - 150 | FR-4 board of unstated size
H 2 V1 .1:60// 1:80// 10*:100//300 50:60// 100:30//
S 2 10,1://.2 50,5://.3
B 2 10,1://.85 50,5://.95
C 2 ob 5://4.5 ib .5://10
F 2 10,20,100:250//
noise_figure_dB|2|//4|1|VCE 5 V, IC 0.1 mA, source 1 k ohm, f 10 Hz to 15.7 kHz
W 2 max 35 35 225 75 | IC 10 mA, IB1 1 mA | IC 10 mA, IB1 = IB2 = 1 mA
I 2 cbo 30://50 ebo 6://50""",[],'MMBT3906LT1 (LGE)','P',gaps=NOTHETA+NOLAND+NOCURVE+'vbe_on_V: The sheet gives the base voltage in saturation only.\nhfe_vs_ic: '+PIC+'\nvce_sat_vs_ic vbe_on_vs_ic: The sheet draws the gain only.\n')
add('LGE','lcsc/C7544877','20170701-P1',six('SOT-363 (LGE)',[2.1,1.25,.95],(.4,.5),1.9,.65,'p. 4 soldering footprint: pads 0.40 x 0.50, pitch 0.65, rows 1.90 apart; same page: outline (middles of A and B, typical C); p. 1 circuit','E2 B2 C1 E1 B1 C2'),'Two 40 V 200 mA NPN switching transistors in SOT-363',f"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 2 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//
S 2 10,1://.2 50,5://.3
B 2 10,1:.65//.85 50,5://.95
F 2 10,20,100:300//
C 2 ob 5://4 ib .5://8
noise_figure_dB|2|//5|1|VCE 5 V, IC 0.1 mA, source 1 k ohm, f 1 kHz
W 2 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) -0.5 V, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
icex_nA|2|//50|1|VCE 30 V, VBE 3 V in reverse""",[],'MMDT3904 (LGE)',gaps=NOCURVE+'vbe_on_V: The sheet gives the base voltage in saturation only.\nhfe_vs_ic vce_sat_vs_ic: '+PIC+'\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n',notes=EACH+['The sheet prints no pin numbers; pin 1 is taken at the lower left of its drawing. The circuit is the same turned by half a turn.'])
add('MDD','lcsc/C408397','Rev. 2024A2',MDD23(3),'160 V 600 mA PNP high-voltage transistor in SOT-23',f"""L 1 ceo 160 cbo 160 ebo 5 ic 600
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V5 1p:80// 10p*:100//300 50p:50//
S 1 10,1p://.2 50,5p://.5
B 1 10,1p://1 50,5p://1
F 1 10,5,30:100//
I 1 cbo 120://100 ebo 4://100""",curves(2,'hfe@3 vbes@10 vces@10 vbeon@.6 cap ft',5,first=1,ends=NEG(hfe=[('log',1,600),('lin',0,300)],vbes=[('log',.1,600),('lin',0,1)],vces=[('log',.1,600),('log',.01,1)],vbeon=[('lin',0,1),('log',.1,100)],cap=[('log',.5,10),('log',1,100)],ft=[('lin',0,30),('lin',0,300)])),'MMBT5401 (MDD)','P',gaps=NOSW+CAPFIG+VBEFIG,notes=[LHJ.format('L (100 to 200) and H (200 to 300)')])
add('MDD','lcsc/C51913042','Rev. 2025A0',{**MDD23(4),'pins':JD14,'loc':MDD23(4)['loc'].replace('p. 1 pin','p. 2 pin')},'50 V 100 mA NPN transistor with built-in 4.7 k ohm series and 10 k ohm base-emitter resistor in SOT-23',"""vceo_max_V|1|//50|1|supply voltage VCC: collector to emitter
ic_max_A|1|//100|.001|output current
vi_fwd_max_V|1|//20|1|input, forward: across R1 and the base
vi_rev_max_V|1|//7|1|input, reverse: across R1 and R2 or the emitter junction
T 1 pd //.2 tj -55 150 | the sheet states no board
hfe_ratio|1|30//|1|IC 10 mA, VCE 5 V
vce_sat_V|1|//0.3|1|IC 10 mA, IB 0.5 mA into the input pin
vi_off_V|1|//0.3|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_on_V|1|2.5//|1|VCE 0.3 V, IC 20 mA; the part is on at or above this; printed as a largest value
ii_mA|1|//1.8|1|input current, input 5 V
iceo_uA|1|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|1|3.29/4.7/6.11|1|built in, from the input pin to the base
r1_r2_ratio|1|1.7/2.1/2.6|inv|R1 divided by R2; the sheet prints R2/R1 1.7, 2.1, 2.6
ft_MHz|1|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz""",[],'DTC143XCA (MDD)',gaps=BIASED.replace('cob_pF cib_pF: The sheet gives no capacitances.','cob_pF cib_pF: Not in the table; the output capacitance is drawn on p. 3.')+NOTHETA+NOSW+'hfe_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn (p. 3); not taken over.\n',notes=[WHOLE,'The same sheet lists the case versions DTC143XKA, DTC143XE and DTC143XUA without their outlines.'],family='MDD digital transistors, DTC143X: R1 4.7 k ohm, R2 10 k ohm')
HX6 = lambda page:six('SOT-363 (HXY)',[2.1,1.25,1.1],(.4,.8),1.94,.65,f'p. {page} suggested pad layout: pads 0.40 x 0.80, pitch 0.65, rows 1.94 apart; same page: outline (middles of D and E, maximum of A); p. 1 circuit',DUAL)
add('HXY','lcsc/C42389334','undated; copy of LCSC part page C42389334',HX6(3),'Two 40 V 200 mA NPN switching transistors in SOT-363',f"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 1 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//
S 1 10,1://.2 50,5://.3
B 1 10,1:.65//.85 50,5://.95
F 1 10,20,100:300//
C 1 ob 5://4
noise_figure_dB|1|//5|1|VCE 5 V, IC 0.1 mA, source 1 k ohm, f 1 kHz
W 1 max 35 35 200 50 | VCC 3 V, IC 10 mA, VBE(off) 0.5 V, IB1 = IB2 = 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
icex_nA|1|//50|1|VCE 30 V, VBE 3 V in reverse
I 1 cbo 30://50 ebo 5://50""",[],'HMMDT39047F',gaps=NOCURVE+'cib_pF: The sheet gives none.\nvbe_on_V: Not in the table; the typical curve is a picture (p. 2).\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: '+PIC+'\n',notes=EACH)
add('HXY','lcsc/C42389333','undated; copy of LCSC part page C42389333',HX6(3),'Two 160 V 200 mA NPN high-voltage transistors in SOT-363',f"""L 1 ceo 160 cbo 180 ebo 6 ic 200
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 1 V5 1:50// 10*:100//200 50:50//
S 1 10,1://.2 50,5://.5
B 1 10,1://1 50,5://1
F 1 10,10,100:100//
C 1 ob 10://6
noise_figure_dB|1|//8|1|VCE 5 V, IC 0.2 mA, source 10 ohm, f 1 kHz
I 1 cbo 120://50 ebo 3://50""",curves(2,'hfe@3 vbes@10 vces@50 vbeon@.65 cap',5,ends=NEG(hfe=[('log',1,200),('log',10,500)],vbes=[('log',.1,200),('lin',.2,1)],vces=[('log',1,200),('log',.01,.3)],vbeon=[('lin',.2,1),('log',1,200)],cap=[('log',.1,20),('log',1,100)])),'HMMDT55517F',gaps=NC+VBEFIG,notes=EACH+['The table prints its conditions with minus signs, and breakdown limits of 150 V (VCEO), 160 V (VCBO) and 5 V (VEBO) that are lower than the ratings recorded here; the title and the drawing say NPN. Treat the higher ratings with care.'])
BORN = 'The figures are pictures, which the reader does not take.'
add('BORN','lcsc/C7461209','2022-Jan-1-A',sot23('SOT-23 (BORN)',[2.9,1.3,1.1],(.6,.8),2.0,1.9,'p. 5 pad drawing: pads 0.6 x 0.8, 1.9 apart, rows 2.0; same page: outline (typical D and E1, maximum of A); p. 1 pin drawing'),'50 V 150 mA NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 60 ebo 5 ic 150
T 1 pd //.15 tj -55 150 | {AIR}
H 2 V6 2:70//700
S 2 100,10:/.1/.25
B 2 100,10://1
ft_MHz|2|80//|1|IC 10 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10:/2/3.5
noise_figure_dB|2|/1/10|1|VCE 6 V, IC 0.1 mA, source 10 k ohm, f 1 kHz
I 2 cbo 60://100 ebo 5://100""",[],'2SC2712 (BORN)',gaps=NOTHETA+NOSW+'cib_pF: Not in the table; the typical curve is a picture (p. 4).\nvbe_on_V: Not in the table; the typical curve is a picture (p. 4).\n'+PICS,notes=['Sold in the gain groups O (70 to 140), Y (120 to 240), G (200 to 400) and L (350 to 700); the limits here are those of the whole type.'])
add('BORN','lcsc/C20416646','2022-Jan-1-A',sot23('SOT-23 (BORN)',[2.9,1.3,1.0],(.6,.8),2.02,1.9,'p. 5 pad drawing: pads 0.6 x 0.8, 1.9 apart, rows 2.02; same page: outline (typical D, E1 and A); p. 1 pin drawing'),'50 V 2 A low-saturation NPN transistor in SOT-23',f"""L 1 ceo 50 cbo 50 ebo 5 ic 2000
T 1 pd //.35 ja //357 tj -55 150 | {AIR}
H 2 V2 10:200// 200*:300// 1000:200// 2000:100// 6000:20/40/
S 2 2000,100://.22 100,10://.02 1000,10://.2
B 2 2000,50://1
O 2 V2 2000://1
F 2 50,10,100:100//
C 2 ob 10://20
t_on_ns|2|/170/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 10 mA
t_off_ns|2|/750/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 10 mA
I 2 cbo 40://100 ebo 4://100""",[],'FMMT619 (BORN)',gaps='storage_time_ns fall_time_ns: The sheet gives the turn-off time as one value, t_off_ns.\ncib_pF: Not in the table; the typical curve is a picture (p. 4).\n'+PICS,notes=['The thermal resistance is printed with the unit mW; read as K/W, it agrees with 0.35 W at 150 C.'])
add('BORN','lcsc/C5439973','2022-Jan-1-A',{**sot23('SOT-23 (BORN)',[2.9,1.3,1.0],(.6,.8),2.02,1.9,'p. 3 pad drawing: pads 0.6 x 0.8, 1.9 apart, rows 2.02; same page: outline (typical D, E1 and A); p. 1 pin drawing'),'pins':JD14},'50 V 100 mA NPN transistor with built-in 22 k ohm series and 22 k ohm base-emitter resistor in SOT-23',"""vceo_max_V|1|//50|1|output voltage: collector to emitter
ic_max_A|1|//100|.001|output current
vi_fwd_max_V|1|//40|1|input, forward: across R1 and the base
vi_rev_max_V|1|//10|1|input, reverse: across R1 and R2 or the emitter junction
T 1 pd //.2 tj -55 150 | the sheet states no board
hfe_ratio|2|70//|1|IC 10 mA, VCE 5 V
vce_sat_V|2|//0.3|1|IC 10 mA, IB 0.5 mA into the input pin
vi_off_V|2|//1|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_on_V|2|3//|1|VCE 0.2 V, IC 5 mA; the part is on at or above this; printed as a largest value
ii_mA|2|//0.36|1|input current, input 5 V
iceo_uA|2|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|1|/22/|1|built in, from the input pin to the base; the sheet states no tolerance
r1_r2_ratio|1|/1/|1|R1 divided by R2; from the two values of the table, no tolerance stated
ft_MHz|2|/200/|1|IC 5 mA, VCE 10 V; the sheet states no frequency""",[],'KRC103S (BORN)',gaps=BIASED+NOTHETA+NOSW+'hfe_vs_ic: '+PIC+'\nvce_sat_vs_ic cob_vs_vcb: The sheet draws the input voltages and the gain only.\n',notes=[WHOLE],family='BORN digital transistors, KRC103S: R1 22 k ohm, R2 22 k ohm')
MSK6 = six('SOT-363 (MSKSEMI)',[2.1,1.25,1.1],(.4,.8),1.94,.65,'p. 3 pad drawing: pads 0.40 x 0.80, pitch 0.65, rows 1.94 apart; same page: outline (middles of D and E, maximum of A); p. 2 circuit',DUAL)
add('MSKSEMI','lcsc/C5240630','undated; copy of LCSC part page C5240630',MSK6,'Two 45 V 100 mA NPN transistors in SOT-363',f"""L 2 ceo 45 cbo 50 ebo 6 ic 100
T 2 pd //.2 ja //625 tj - 150 | {AIR}
hfe_ratio|2|110//800|1|IC 2 mA, VCE 5 V; from the smallest limit of group A to the largest of group C
S 2 10,.5://.25 100,5://.65
O 2 V5 2:.58//.7 10://.77
F 2 20,5,100:/200/
C 2 ob 10:/2/
I 2 cbo 30://15 ebo 4://15""",[],'BC847S (MSKSEMI)',gaps=NOSW+'cib_pF: The sheet gives none.\n'+NOFIG+'vbe_sat_V: The sheet gives none.\n',notes=EACH+['Sold in the gain groups A (110 to 220), B (200 to 450) and C (420 to 800); the limits here are those of the whole type.'])
add('MSKSEMI','lcsc/C5240631','undated; copy of LCSC part page C5240631',MSK6,'Two 45 V 200 mA PNP transistors in SOT-363',f"""L 2 ceo 45 cbo 50 ebo 5 ic 200
T 2 pd //.3 ja //417 tj - 150 | {AIR}
H 2 V5 2:125//630
S 2 10,.5://.3 100,5://.65
O 2 V5 2:.6//.75 10://.82
F 2 10,5,100:/200/
C 2 ob 10:/3.5/
noise_figure_dB|2|/2.5/|1|VCE 5 V, IC 0.2 mA, source 2 k ohm, f 1 kHz, BW 200 Hz
I 2 cbo 30://15""",[],'BC857S (MSKSEMI)','P',gaps=NOSW+'cib_pF: The sheet gives none.\n'+NOFIG+'vbe_sat_V: The sheet gives none.\n',notes=EACH)
add('FOSAN','lcsc/C2926205','undated; copy of LCSC part page C2926205',dict(name='SOT-23 (FOSAN)',body_mm=[2.9,1.3,1.15],pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin drawing names B, E, C; p. 4 outline (middles of D and E, height maximum A)',note='The sheet names the leads; they are numbered here as is usual for SOT-23.'),'{v} V 100 mA NPN transistor in SOT-23',f"""L 1 ceo {{v}} cbo {{cb}} ebo {{eb}} ic 100
T 1 pd //.2 ja //625 tj -55 150 | {AIR}
H 2 V5 2:{{h}}
S 2 100,5://.5
B 2 100,5://1.1
ft_MHz|2|100//|1|IC 10 mA, VCE 5 V; the sheet states no frequency
C 2 ob 10:/4.5/
I 2 cbo {{icb}}://100 ebo 5://100""",[],{f'BC84{n}{g} (FOSAN)':dict(v=v,cb=cb,eb=eb,icb=icb,h=h) for n,v,cb,eb,icb in ((6,65,80,6,70),(7,45,50,6,50),(8,30,30,5,30)) for g,h in (('A','110/180/220'),('B','200/290/450'),('C','420/520/800'))},gaps=NOSW+'cib_pF: Not in the table; the typical curve is a picture (p. 3).\n'+NOLAND+PICS+'vbe_on_V: Not in the table; the typical curve is a picture (p. 3).\n')
add('GOODWORK','lcsc/C49274015','Rev. 2.0, January 2025',dict(name='SOT-23 (GOODWORK)',body_mm=[2.9,1.3,1.1],pins=JD14,loc='p. 1 pin list: IN, GND, OUT; p. 4 outline (middles of E and D, height maximum A)'),'50 V 100 mA PNP transistor with built-in 4.7 k ohm series and 47 k ohm base-emitter resistor in SOT-23',"""vceo_max_V|1|//50|1|supply voltage VCC: collector to emitter
ic_max_A|1|//100|.001|output current
vi_fwd_max_V|1|//30|1|input, forward: across R1 and the base
vi_rev_max_V|1|//5|1|input, reverse: across R1 and R2 or the emitter junction
T 1 pd //.2 tj - 150 | the sheet states no board
hfe_ratio|2|80//|1|IC 10 mA, VCE 5 V
vce_sat_V|2|//0.3|1|IC 5 mA, IB 0.25 mA into the input pin
vi_off_V|2|//0.5|1|VCE 5 V, IC 100 uA; the part is off at or below this; printed as a smallest value
vi_on_V|2|1.3//|1|VCE 0.3 V, IC 5 mA; the part is on at or above this; printed as a largest value
ii_mA|2|//1.8|1|input current, input 5 V
iceo_uA|2|//0.5|1|VCE 50 V, input at 0 V
r1_kohm|2|3.29/4.7/6.11|1|built in, from the input pin to the base
r1_r2_ratio|2|8/10/12|inv|R1 divided by R2; the sheet prints R2/R1 8, 10, 12
ft_MHz|2|/250/|1|IC 5 mA, VCE 10 V, f 100 MHz""",[],'DTA143ZCA (GOODWORK)','P',gaps=BIASED.replace('cob_pF cib_pF: The sheet gives no capacitances.','cob_pF cib_pF: Not in the table; the output capacitance is drawn on p. 3.')+NOTHETA+NOSW+'hfe_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn (p. 3); not taken over.\nlands_mm: The pad table (p. 4) gives a side distance of 1.35 mm that does not fit the lead pitch.\n',notes=[WHOLE],family='GOODWORK digital transistors, DTA143Z: R1 4.7 k ohm, R2 47 k ohm')
hot('C5364250',None,'60 V 1 A NPN transistor in SOT-23',f"""L 1 ceo 60 cbo 80 ebo 5 ic 1000 icm 2000
T 1 pd //.25 ja //500 tj - 150 | {AIR}
H 1 V5 1:100// 500*:100//300 1000:80// 2000:30//
S 1 500,50://.3
B 1 1000,100://1.1
O 1 V5 1000://1
F 1 50,10,100:150//
C 1 ob 10://10
I 1 cbo 60://100 ebo 5://100""",'FMMT491 (Hottech)',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@600 cap ft',5,mv='vces vbes vbeon',ends=NEG(hfe=[('log',1,2000),('log',10,1000)],vces=[('log',1,1000),('log',10,1000)],vbes=[('log',1,1000),('lin',200,1200)],vbeon=[('lin',200,1000),('log',1,1000)],cap=[('log',.1,20),('log',1,1000)],ft=[('log',3,60),('log',10,500)])),gaps=NC,notes=['The saturation row at IC 1 A, IB 100 mA is printed without a value.'])
hot('C5364248',None,'80 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 80 cbo 80 ebo 4 ic 500
T 1 pd //.3 ja //416 tj - 150 | {AIR}
H 1 V1 10*:100//400 100:100//
S 1 100,10://.25
B 1 100,10://1.2
F 1 10,2,100:100//
I 1 cbo 80://100 ebo 3://100""",'MMBTA06 (Hottech)',figs=curves(2,'hfe@10 vces@100 vbes@10 vbeon@.65 cap ft',dict(hfe=1,ft=2),ends=NEG(hfe=[('log',1,500),('log',20,500)],vces=[('log',1,500),('log',.01,1)],vbes=[('log',1,500),('log',.1,10)],vbeon=[('lin',0,1.2),('log',.1,100)],cap=[('log',.1,10),('log',1,1000)],ft=[('log',3,70),('log',10,300)])),gaps=NOSW+CAPFIG+VBEFIG)
add('YONGYUTAI','lcsc/C54934400','Rev. 2.0',dict(name='SOT-323 (YONGYUTAI)',pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list',note='The sheet has no outline drawing.'),'32 V 500 mA NPN transistor in SOT-323',f"""L 1 ceo 32 cbo 40 ebo 5 ic 500
T 1 pd //.2 ja //625 tj - 150 | {AIR}
H 1 V3 10p:82//390
S 1 500,50://.4
ft_MHz|1|/250/|1|IC 20 mA, VCE 5 V; the sheet states no frequency
C 1 ob 10:/6/
I 1 cbo 20://1000 ebo 4://1000""",[],'2SC4097W (YONGYUTAI)',gaps=NOSW+'cib_pF: Not in the table; the typical curve is drawn on p. 2.\nhfe_vs_ic vce_sat_vs_ic cob_vs_vcb: Drawn (p. 2); the reader does not find the frames of these figures.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only (p. 2).\nlands_mm body_mm: The sheet has no outline drawing.\n',notes=['Sold in the gain groups P (82 to 180), Q (120 to 270) and R (180 to 390); the limits here are those of the whole type.'])
hot('C181141',dict(name='SOT-23 (Hottech)',pins={'1':'B','2':'E','3':'C'},loc='p. 1 pin list',note='The sheet has no outline drawing.'),'{v} V 100 mA NPN transistor in SOT-23',f"""L 1 ceo {{v}} cbo {{cb}} ebo 6 ic 100
T 1 pd //.2 tj - 150 | {AIR}
H 2 V5 2:{{h}}
S 2 100,5://.5
B 2 100,5://1.1
F 2 10,5,100:100//
C 2 ob 10://4.5
I 2 cbo {{icb}}://100 ceo {{ice}}://100 ebo 5://100""",{f'BC84{n}{g} (Hottech)':dict(v=v,cb=cb,icb=icb,ice=ice,h=h) for n,v,cb,icb,ice,gs in ((6,65,80,70,60,'AB'),(7,45,50,50,45,'ABC'),(8,30,30,30,30,'ABC')) for g,h in (('A','110//220'),('B','200//450'),('C','420//800')) if g in gs},gaps=NOTHETA+NOSW+PICS+'cib_pF: The sheet gives none.\nvbe_on_V: Not in the table; the typical curve is a picture (p. 2).\nlands_mm body_mm: The sheet has no outline drawing.\n')
# ---- power types in through-hole cases: STMicroelectronics
def st32(page,first):
    return dict(name='TO-126 (ST SOT-32)',body_mm=[7.6,10.78,2.65],pins={'1':'B','2':'C','3':'E'},loc=f'p. {page} outline and lead names (middles of E 7.4-7.8, D 10.5-11.05 and A 2.4-2.9); {first}',note='Through-hole; front view, leads down, 3 to 1 from left to right, pitch 2.29.')
def st139(pnp):
    add('STMicroelectronics','lcsc/C27866','Rev 5, May 2008',st32(7,'p. 1 internal schematic with pin numbers'),"{v} V 1.5 A "+('PNP' if pnp else 'NPN')+" transistor in TO-126","""L 3 ceo {v} cbo {v} ebo 5 ic 1500 icm 3000 ib 500
T 3 pw //12.5 pa //1.25 jc //10 ja //100 tj - 150
H 4 V2 5p:25// 150p*:40//250 500p:25//
S 4 500p,50://.5
O 4 V2 500p://1
I 4 cbo 30://100 ebo 5://10000
icbo_125C_uA|4|//10|1|VCB 30 V, Tcase 125 C""",[],{'BD136 (ST)':dict(v=45),'BD140 (ST)':dict(v=80)} if pnp else {'BD135 (ST)':dict(v=45),'BD139 (ST)':dict(v=80)},'P' if pnp else 'N',
    gaps=NOSW+'ft_MHz cob_pF cib_pF: The sheet gives neither a transition frequency nor capacitances.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the safe area and the derating only.\n',notes=['Also sold in the gain groups -10 (63 to 160, the 80 V type only) and -16 (100 to 250) at 150 mA.'])
st139(False)
st139(True)
def st12(pnp):
    n = int(pnp)
    lim = lambda *a:NEG(f=[(g,x,y) for g,x,y in a])['f']
    add('STMicroelectronics','lcsc/C16283','Rev 4, November 2008',dict(name='TO-220 (ST)',body_mm=[10.2,9.1,4.5],pins={'1':'B','2':'C','3':'E','tab':'C'},loc='p. 1 internal schematic with pin numbers; p. 10 outline: middles of E (10-10.40) and A (4.40-4.60), body height D 15.25-15.75 less H1 6.20-6.60',note='Through-hole; front view, leads down, 1 to 3 from left to right.'),"{v} V 5 A "+('PNP' if pnp else 'NPN')+" Darlington transistor in TO-220","""L 3 ceo {v} cbo {v} ebo 5 ic 5000 icm 8000 ib 120
T 3 pw //65 pa //2 jc //1.92 ja //62.5 tj - 150
H 4 V3 500p:1000// 3000p*:1000//
S 4 3000p,12://2 5000p,20://4
O 4 V3 3000p://2.5
icbo_mA|4|//0.2|1|VCB {v} V, Tcase 25 C
iceo_mA|4|//0.5|1|VCE {h} V, base open, Tcase 25 C
iebo_mA|4|//2|1|VEB 5 V, Tcase 25 C
r_base_emitter_1_kohm|1|/{r1}/|1|base to emitter of the driver transistor (Figure 1)
r_base_emitter_2_ohm|1|/{r2}/|1|base to emitter of the output transistor (Figure 1)""",
      [G('hfe',5,2+n,3,'125 . -40',.1,lim(('log',.01,10),('log',10,10000)),label=f'Figure {4+n}',x=1),G('vces',5,4+n,250,'-40 . 125',.3,lim(('log',.1,10),('lin',.2,1.8)),label=f'Figure {6+n}',x=1),G('vbes',6,n,250,'-40 . 125',.3,lim(('log',.1,10),('lin',.5,2.5)),label=f'Figure {8+n}',x=1),G('vbeon',6,2+n,3,'-40 . 125',.3,lim(('log',.1,10),('lin',.5,2.5)),label=f'Figure {10+n}',x=1),G('cap',7,2+n,'0.1 MHz','cob_vs_vcb cib_vs_veb',.02,lim(('log',.01,100),('log',10,1000)),label=f'Figure {16+n}')],
      {f'TIP{(125 if pnp else 120)+i} (ST)':dict(v=v,h=v//2,r1=16 if pnp else 7,r2=60 if pnp else 70) for i,v in enumerate((60,80,100))},'P' if pnp else 'N',gaps=CAPFIG+f'storage_time_ns fall_time_ns: Not in the table; drawn against the current (p. 7, Figure {14+n}).\nft_MHz: The sheet gives none.\n',notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.'])
st12(False)
st12(True)
LIM = lambda x,y:NEG(f=[x,y])['f']
add('STMicroelectronics','lcsc/C90797','Rev 3, October 2007',st32(6,'p. 1 internal schematic with pin numbers'),'30 V 3 A NPN transistor in TO-126',"""L 2 ceo 30 cbo 60 ebo 5 ic 3000 icm 6000 ib 1000
T 2 pw //12.5 jc //10 tj - 150 | Tcase 25 C
H 3 V2 100p*:100//300 1000p:80// 3000p:30//
S 3 1000p,50://.4 2000p,100://.7 3000p,150://1.1
B 3 2000p,100://1.2
ft_MHz|3|/100/|1|IC 100 mA, VCE 10 V; the sheet states no frequency
ices_uA|3|//10|1|VCE 60 V, base shorted
I 3 ceo 30://100000 ebo 5://10000""",[G('hfe',4,1,2,'125 . -40',.06,LIM(('log',.01,10),('log',10,1000)),label='Figure 3',x=1,strokes=.9),G('vces',4,2,20,'125 -40 .',.03,LIM(('log',.01,10),('log',.01,1)),label='Figure 4',x=1,strokes=.9),G('vbes',4,3,20,'-40 . 125',.03,LIM(('log',.01,10),('lin',.4,1.1)),label='Figure 5',x=1,strokes=.9)],'2SD882 (ST)',
    gaps=NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\ncob_vs_vcb: The sheet draws no capacitance.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.\n')
def st35(pnp):
    n = int(pnp)
    add('STMicroelectronics','lcsc/C41363','Rev 5, September 2008',dict(name='TO-247 (ST)',body_mm=[15.6,20.0,5.0],pins={'1':'B','2':'C','3':'E','tab':'C'},loc='p. 1 internal schematic with pin numbers; p. 7 outline (middles of E 15.45-15.75, D 19.85-20.15 and A 4.85-5.15)',note='Through-hole; front view, leads down, 1 to 3 from left to right, pitch 5.45.'),"100 V 25 A "+('PNP' if pnp else 'NPN')+" power transistor in TO-247","""L 2 ceo 100 cbo 100 ebo 5 ic 25000 icm 50000 ib 5000
T 2 pw //125 jc //1 tj - 150 | Tcase 25 C
hfe_1A5_ratio|3|25//|1|IC 1.5 A, VCE 4 V, pulsed
hfe_ratio|3|10//50|1|IC 15 A, VCE 4 V, pulsed
S 3 15000p,1500://1.8 25000p,5000://4
O 3 V4 15000p://2 25000p://4
F 3 1000,10,1:3//
ices_mA|3|//0.7|1|VCE 100 V, base shorted
iceo_mA|3|//1|1|VCE 60 V, base open
iebo_mA|3|//1|1|VEB 5 V""",[G('hfe',4,2+n,4,'125 . -40',.03,LIM(('log',.01,100),('log',10,1000)),label=f'Figure {4+n}',x=1,strokes=.9),G('vbes',5,n,10,'-40 . 125',.03,LIM(('log',.01,100),('lin',0,2)),label=f'Figure {8+n}',x=1,strokes=.9),G('vbeon',5,2+n,4,'-40 . 125',.1,LIM(('log',.01,100),('lin',0,3)),label=f'Figure {10+n}',x=1,strokes=.9)],
      'TIP36C (ST)' if pnp else 'TIP35C (ST)','P' if pnp else 'N',gaps=NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\ncob_vs_vcb: The sheet draws no capacitance.\nvce_sat_vs_ic: Drawn (p. 4), but the reader does not take the grid of that figure.\n',notes=['The largest gain, 50, is printed between the rows of 1.5 A and 15 A.'])
st35(False)
st35(True)
add('Nexperia','lcsc/C5311576','12 September 2019',dict(name='TO-252 (Nexperia SOT428C, DPAK)',body_mm=[6.6,6.1,2.3],pins={'1':'B','2':'C','3':'E','4':'C (mounting base)'},lands_mm=[[1,-2.285,4.8,1.4,2.4],[3,2.285,4.8,1.4,2.4],[4,0,-1.725,5.9,5.75]],note=TOP+' Lead 2 is cropped and has no land.',loc='p. 9 reflow footprint: solder lands 1.4 x 2.4 at 4.57 pitch and 5.9 x 5.75, 2.45 between them, 10.6 over all; p. 8 outline (middles of E 6.47-6.73, D1 5.98-6.22 and A 2.22-2.38); p. 2 pinning'),'80 V 8 A NPN power transistor in DPAK',"""L 2 ceo 80 ebo 6 ic 8000 icm 16000 | single pulse up to 1 ms
T 2 pd //1.75 tj - 150 | FR4 board, single-sided copper, 1 cm2 collector pad
pd_case_W|2|//20|1|mounting base 25 C
theta_jc_K_W|3|//6.25|1|junction to mounting base
theta_ja_K_W|3|//72|1|FR4 board, single-sided copper, 1 cm2 collector pad
H 4 V1 2000*:60// 4000:40//
S 4 8000,400://1
B 4 8000,800://1.5
F 4 500,10,100:/160/
C 4 ob 10:/30/
t_on_ns|4|/300/|1|VCC 12.5 V, IC 5 A; the sheet prints IBon 0.5 mA, IBoff -0.5 mA
storage_time_ns|4|/250/|1|VCC 12.5 V, IC 5 A; the sheet prints IBon 0.5 mA, IBoff -0.5 mA
fall_time_ns|4|/170/|1|VCC 12.5 V, IC 5 A; the sheet prints IBon 0.5 mA, IBoff -0.5 mA
ices_uA|4|//1|1|VCE 64 V, base shorted, 25 C
I 4 ebo 5://1000""",[nfig('hfe',3,4,2,1,(0,400),(1,4),at=20),nfig('vbeon',5,5,1,5,(0,1.2),(0,4),at=10),nfig('vbes',6,5,2,10,(0,1.6),(0,4),at=10),nfig('vces',7,5,3,20,('log',-3,0),(0,4),at=3000),nfig('ft',8,5,4,2,('log',1,3),(1,3),'ft_vs_ic',at=100),nfig('cap',10,6,2,'1 MHz',('log',0,4),(-1,2),'cib_vs_veb cob_vs_vcb',at=1)],'MJD44H11A',
    gaps='vcbo_max_V: The sheet gives the collector to emitter limit only.\ncib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n',notes=['A base current of 0.5 mA cannot switch 5 A at the printed gain; the unit of the switching rows is probably a misprint for A.'])
# ---- JSCJ: power types
J126 = lambda pins:dict(name='TO-126 (JSCJ)',body_mm=[7.6,10.8,2.7],pins=dict(zip('123',pins)),loc='p. 1 pin list; p. 4 outline (middles of D 7.40-7.80, E 10.60-11.00 and A 2.50-2.90)',note='Through-hole; front view, leads down, 1 to 3 from left to right, pitch 2.29.')
cj('C20604','C, Aug 2017',J126('ECB'),'{v} V 1.5 A PNP transistor in TO-126',"""L 1 ceo {v} cbo {v} ebo 5 ic 1500
T 1 pd //1.25 ja //100 tj - 150 | the sheet states no heat sink
H 2 V2 5:25// 150p*:40//250 500p:25//
S 2 500p,50://.5
O 2 V2 500p://1
I 2 cbo 30://100 ebo 5://10000""",{f'BD{n} (JSCJ)':dict(v=v) for n,v in ((136,45),(138,60),(140,80))},'P',figs=curves(3,'hfe@10 vces@100 vbes@10 vbeon@600 cap',2,mv='vces vbes vbeon',ends=NEG(hfe=[('log',1,1500),('lin',0,300)],vces=[('log',1,1500),('log',10,1000)],vbes=[('log',1,1500),('lin',0,1200)],vbeon=[('lin',200,1000),('log',1,1500)],cap=[('log',.1,20),('log',1,10000)])),gaps=NOSW+CAPFIG+'ft_MHz: Not in the table; the typical curve is drawn on p. 3.\n',notes=['Sold in the gain groups 6 (40 to 100), 10 (63 to 160) and 16 (100 to 250) at 150 mA; the limits here are those of the whole type.'])
cj('C55218','Rev. 2.0',J126('BCE'),'400 V 1 A NPN high-voltage switching transistor in TO-126',"""L 1 ceo 400 cbo 600 ebo 6 ic 1000
T 1 pd //1.25 ja //100 tj -55 150 | the sheet states no heat sink
H 2 V10 200p*:20//30
S 2 200,40://.5
B 2 200,40://1.1
F 2 100,10,1:5//
fall_time_ns|2|//0.5|1000|IC 100 mA; the sheet states no circuit
storage_time_ns|2|2//4|1000|IC 100 mA; the sheet states no circuit
I 2 cbo 600://100000 ceo 400://100000
iebo_uA|2|//10|1|VEB 7 V, 25 C""",'MJE13003 (JSCJ)',figs=curves(3,'hfe@10 vces@300 vbes@10 vbeon@.65 cap',10,5,mv='vces',ends=dict(hfe=(loose(.1,1000),loose(1,100)),vces=(loose(5,1000),loose(10,1000)),vbes=(loose(5,1000),loose(.1,10)),vbeon=(flat(0,1.2),loose(.1,1000)),cap=(loose(.1,20),loose(1,5000)))),gaps=CAPFIG+VBEFIG,notes=['The second gain row, 5 at least, is printed at IC 250 uA; it is not taken over.','The emitter leakage is printed at 7 V, above the rating of 6 V.'])
for m in range(6):
    t,pnp = ((60,120),(80,121),(100,122),(60,125),(80,126),(100,127))[m],m>2
    cj('C84073','Rev. 2.0',TO220J,f"{t[0]} V 5 A {'PNP' if pnp else 'NPN'} Darlington transistor in TO-220",f"""L 1 ceo {t[0]} cbo {t[0]} ebo 5 ic 5000
T 1 pd //2 ja //62.5 jc //1.92 tj -55 150 | the sheet states no heat sink
H 1 V3 500:1000// 3000*:1000//12000
S 1 3000,12://2 5000,20://4
O 1 V3 3000://2.5
cob_pF|1|//{300 if pnp else 200}|1|VCB 10 V, IE 0, 0.1 MHz
icbo_mA|1|//0.2|1|VCB {t[0]} V
iceo_mA|1|//0.5|1|VCE {t[0]//2} V, base open
iebo_mA|1|//2|1|VEB 5 V
r_base_emitter_1_kohm|1|/5/|1|base to emitter of the driver transistor
r_base_emitter_2_ohm|1|/210/|1|base to emitter of the output transistor""",f'TIP{t[1]} (JSCJ)','P' if pnp else 'N',figs=[] if pnp else curves(2,'hfe@10 - vbes@300 vbeon@1000 cap',3,250,mv='vbes vbeon',ends=dict(hfe=(loose(1,8000),loose(1,100000)),vbes=(loose(50,5000),flat(0,2000)),vbeon=(flat(0,2000),loose(.1,3000)),cap=(loose(.1,30),flat(0,250))))+[G('vces',2,2,250,'. 100',200,(loose(50,5000),loose(10,4000)),label='VCEsat - IC',y=1e-3)],
      gaps=NOSW+'ft_MHz: The sheet gives none.\ncib_pF: Not in the table'+('' if pnp else '; the typical curve is in cib_vs_veb')+'.\n'+('hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the curves of the TIP122 only.\n' if pnp else ''),notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.']+([] if pnp else ['The sheet draws its curves for the TIP122.']))
J252 = lambda page,a,e,first='p. 1 pin list':dict(name='TO-252 (JSCJ TO-252-2L)',body_mm=[6.6,6.1,a],pins={'1':'B','2':'C (tab)','3':'E'},lands_mm=[[1,-2.285,4.275,1.2,2.0],[2,0,-2.35,5.8,5.85],[3,2.285,4.275,1.2,2.0]],note=TOP,loc=f'p. {page} suggested pad layout: tab 5.80 x 5.85, leads 1.20 x 2.00 at 4.57 pitch, their middles 3.70 below the tab land; same page: outline (middles of D 6.50-6.70, E 6.00-6.20 and A {e}); {first}')
cj('C59488','Rev. 2.2',J252(4,2.3,'2.20-2.40'),'100 V 8 A NPN Darlington transistor in DPAK',f"""L 1 ceo 100 cbo 100 ebo 5 ic 8000
T 1 pd //1.5 tj -55 150 | {AIR}
H 2 V4 4000*:1000//12000 8000:100//
S 2 4000,16://2 8000,80://4
B 2 8000,80://4.5
O 2 V4 4000://2.8
cob_pF|2|//200|1|VCB 10 V, IE 0, 0.1 MHz
icbo_uA|2|//10|1|VCB 100 V, 25 C
iebo_mA|2|//2|1|VEB 5 V, 25 C
r_base_emitter_1_kohm|1|/5/|1|base to emitter of the driver transistor
r_base_emitter_2_ohm|1|/210/|1|base to emitter of the output transistor""",'MJD122 (JSCJ)',figs=[{**g,'x':1} if g['what']!='cap' else g for g in curves(3,'hfe@.3 vces@4 - vbes@.3 vbeon@1.35 cap',4,dict(vces=250,vbes=100),ends=dict(hfe=(loose(.1,8),loose(100,100000)),vces=(loose(.1,8),flat(.4,2)),vbes=(loose(.1,8),flat(1,2)),vbeon=(flat(1,2),loose(.1,8)),cap=(loose(.1,20),loose(10,1000))))],gaps=NOTHETA+NC+'ft_MHz: The sheet gives none.\n',notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.'])
cj('C24627','Rev. 2.0',J252(3,2.3,'2.20-2.40'),'100 V 8 A PNP Darlington transistor in DPAK',f"""L 1 ceo 100 cbo 100 ebo 5 ic 8000
T 1 pd //1.5 tj -55 150 | {AIR}
H 1 V4 4000*:1000//12000 8000:100//
S 1 4000,16://2 8000,80://4
B 1 8000,80://4.5
O 1 V4 4000://2.8
cob_pF|1|//300|1|VCB 10 V, IE 0, 0.1 MHz
icbo_uA|1|//10|1|VCB 100 V, 25 C
iceo_uA|1|//10|1|VCE 50 V, base open, 25 C
iebo_mA|1|//2|1|VEB 5 V, 25 C
r_base_emitter_1_kohm|1|/5/|1|base to emitter of the driver transistor
r_base_emitter_2_ohm|1|/210/|1|base to emitter of the output transistor""",'MJD127 (JSCJ)','P',figs=curves(2,'hfe@10 - vbes@300 vces@300 vbeon@1.25',4,dict(vces=250,vbes=100),ends=NEG(hfe=[('log',1,8000),('log',1,100000)],vbes=[('log',30,8000),('log',.01,10)],vces=[('log',30,8000),('log',.1,10)],vbeon=[('lin',.5,2),('log',30,8000)]))+[G('cap',2,6,'1 MHz','cob_vs_vcb',.2,(loose(.1,20),loose(10,500)),label='Cob - VCB')],gaps=NOTHETA+NOSW+'cib_pF: The sheet gives none.\nft_MHz: The sheet gives none.\n',notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.'])
cj('C27596','D, Nov 2014',J252(2,2.29,'2.20-2.38'),'100 V 3 A NPN transistor in DPAK',f"""L 1 ceo 100 cbo 100 ebo 5 ic 3000
T 1 pd //1.25 tj - 150 | {AIR}
H 1 V4 1000:25// 3000*:15//75
S 1 3000,375://1.2
O 1 V4 3000://1.8
ft_MHz|1|3//|1|IC 500 mA, VCE 10 V; the sheet prints the frequency as 1 kHz
ices_uA|1|//20|1|VCE 100 V, base shorted, 25 C
iceo_uA|1|//50|1|VCE 60 V, base open, 25 C
iebo_mA|1|//1|1|VEB 5 V, 25 C""",'MJD31C (JSCJ)',gaps=NOTHETA+NOSW+NOFIG+'cob_pF cib_pF: The sheet gives no capacitances.\n')
cj('C2961247','Rev. 2.0',J126('ECB'),'60 V 3 A NPN transistor in TO-126',"""L 1 ceo 60 cbo 60 ebo 6 ic 3000
T 1 pd //1.25 ja //100 tj -55 150 | the sheet states no heat sink
H 2 V4 1000p*:40//250 3000p:10//
S 2 3000p,375://1.2
O 2 V4 3000p://1.8
F 2 100,5,10:/30/
icbo_uA|2|//200|1|VCB 60 V, 25 C
iceo_uA|2|//300|1|VCE 60 V, base open, 25 C
iebo_mA|2|//1|1|VEB 6 V, 25 C""",'2SD2136 (JSCJ)',figs=curves(3,'hfe@10 vbes@10 vces@300 vbeon@600',4,8,mv='vces vbes vbeon',ends=dict(hfe=(loose(.4,3000),loose(10,1000)),vbes=(loose(1,3000),flat(200,1200)),vces=(loose(1,3000),loose(1,1000)),vbeon=(flat(0,1000),loose(.1,3000)))),gaps=NOSW+NOCURVE+'cob_pF cib_pF: The sheet gives no capacitances.\n',notes=['Sold in the gain groups P (40 to 90), Q (70 to 150) and R (120 to 250) at 1 A; the limits here are those of the whole type.'])
cj('C2910295','Rev. 2.0',J126('BCE'),'400 V 1.5 A NPN high-voltage switching transistor in TO-126',"""L 1 ceo 400 cbo 700 ebo 9 ic 1500
T 1 pd //1.25 ja //100 tj -55 150 | the sheet states no heat sink
H 2 V5 200*:10//40 1:8// 1500:5//
S 2 1000,200://.5
B 2 1000,250://1.5
storage_time_ns|2|2//4|1000|IC 250 mA in a UI9600 tester; the sheet states no circuit
icbo_uA|2|//10|1|VCB 700 V, 25 C
iceo_uA|2|//50|1|VCE 400 V, base open, 25 C
iebo_uA|2|//10|1|VEB 9 V, 25 C""",'3DD13003N3',figs=[{**g,'x':1} if g['what']!='cap' else g for g in curves(3,'hfe@.1 vces@.5 vbes@.1 cap',5,4,ends=dict(hfe=(loose(.01,1),loose(1,100)),vces=(loose(.02,2),loose(.01,1)),vbes=(loose(.02,2),flat(.4,1.2)),cap=(loose(.1,20),loose(10,10000))))],gaps='ft_MHz: The sheet gives none.\nfall_time_ns: The sheet gives the storage time only.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.\n'+CAPFIG,notes=['Sold in six gain ranges from 10-15 to 35-40 and four ranges of storage time; the limits here are those of the whole type.'])
# ---- SPTECH: the outline is a picture
SPT = dict(name='TO-220 (SPTECH TO-220C)',pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list and front view, 1 to 3 from left to right',note='Through-hole. The outline drawing is a picture and is not taken over.')
SPGAP = 'body_mm: The outline (p. 1) is a picture.\n'+NOFIG
SPT2 = 'undated; copy of LCSC part page '
add('SPTECH','lcsc/C2907744',SPT2+'C2907744',SPT,'60 V 10 A NPN power transistor in TO-220',"""L 1 ceo 60 cbo 70 ebo 5 ic 10000 ib 6000
T 1 pd //2 jc //1.67 tj - 150 | the sheet states no heat sink
H 2 V4 4000*:20//100 10000:5//
S 2 4000,400://1.1 10000,3300://8
O 2 V4 4000://1.8
ft_MHz|2|2//|1|IC 500 mA, VCE 10 V, f 500 kHz
icbo_mA|2|//1|1|VCB 70 V, 25 C
iceo_mA|2|//0.7|1|VCE 30 V, base open, 25 C
iebo_mA|2|//5|1|VEB 5 V, 25 C""",[],'MJE3055 (SPTECH)',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\n')
add('SPTECH','lcsc/C2907602',SPT2+'C2907602',SPT,'400 V 8 A NPN high-voltage switching transistor in TO-220',"""vcev_max_V|1|//700|1|collector to emitter, base reverse-biased
L 1 ceo 400 ebo 9 ic 8000 icm 16000 ib 4000
T 1 pw //80 jc //1.56 ja //62.5 tj - 150
H 2 V5 2000*:8//40 5000:5//30
S 2 2000,400://1 5000,1000://2 8000,2000://3
B 2 2000,400://1.2 5000,1000://1.6
ft_MHz|2|4//|1|IC 500 mA, VCE 10 V; the sheet states no frequency
cob_pF|2|/80/|1|VCB 10 V, IE 0, 0.1 MHz
W 2 max 100 1500 3000 700 | VCC 125 V, IC 5 A, IB1 1 A, resistive load | VCC 125 V, IC 5 A, IB1 = IB2 = 1 A, resistive load
icbo_mA|2|//0.1|1|VCB 700 V, 25 C
iebo_mA|2|//0.1|1|VEB 9 V, 25 C""",[],'MJE13007 (SPTECH)',gaps=SPGAP+'cib_pF: The sheet gives none.\nvbe_on_V: The sheet gives the base voltage in saturation only.\n')
T3P = lambda case:{**SPT,'name':case}
add('SPTECH','lcsc/C480004',SPT2+'C480004',T3P('TO-3PL (SPTECH, TO-264)'),'230 V 15 A PNP audio power transistor in TO-3PL',"""L 1 ceo 230 cbo 230 ebo 5 ic 15000 ib 1500
T 1 pw //150 tj - 150 | TC 25 C
H 2 V5 1000*:55//160 7000:35//
S 2 8000,800://3
O 2 V5 7000://1.5
ft_MHz|2|/30/|1|IC 1 A, VCE 5 V; the sheet states no frequency
C 2 ob 10:/360/
I 2 cbo 230://5000 ebo 5://5000""",[G('hfe',3,3,5,'100 . -25',.05,(('log!',.01,100),('log!',3,500)),label='hFE - IC',x=1)],'2SA1943 (SPTECH)','P',gaps='body_mm: The outline (p. 1) is a picture.\ntheta_ja_K_W: The sheet gives a power rating at the case only.\ncib_pF: The sheet gives none.\n'+NOSW+'vce_sat_vs_ic vbe_on_vs_ic: Drawn (p. 3); not taken over.\ncob_vs_vcb: The sheet gives one value at 10 V only.\n',notes=['Sold in the gain groups R (55 to 110) and O (80 to 160); the limits here are those of the whole type.'])
add('SPTECH','lcsc/C480160',SPT2+'C480160',T3P('TO-3P (SPTECH TO-3PN)'),'100 V 25 A NPN power transistor in TO-3PN',"""L 1 ceo 100 cbo 100 ebo 5 ic 25000 icm 40000 ib 5000
T 1 pw //125 jc //1 tj - 150 | TC 25 C
H 2 V4 1500:25// 15000*:15//75
S 2 15000,1500://1.8 25000,5000://4
O 2 V4 15000://2 25000://4
F 2 1000,10,1:3//
ices_mA|2|//0.7|1|VCE 100 V, base shorted, 25 C
iceo_mA|2|//1|1|VCE 60 V, base open, 25 C
iebo_mA|2|//1|1|VEB 5 V, 25 C""",[],'TIP35C (SPTECH)',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\n')
add('Minos','lcsc/C2920870','undated; copy of LCSC part page C2920870',dict(name='TO-3PL (Minos, TO-264)',body_mm=[20.0,26.0,5.0],pins={'1':'B','2':'C','3':'E'},loc='p. 1 drawing names B, C, E; p. 3 outline (middles of E 19.80-20.20, H 25.80-26.20 and A 4.80-5.20)',note='Through-hole; the sheet names the leads, which are numbered here from left to right in the front view, pitch 5.45.'),'230 V 15 A NPN audio power transistor in TO-3PL',"""L 1 ceo 230 cbo 230 ebo 5 ic 15000 ib 5000
T 1 pw //150 tj - 150 | TC 25 C
theta_jc_K_W|2|/0.68/|1|junction to case, printed as typical
H 2 V4 5000:70//140
S 2 4000,400://.5
F 2 500,10,1:/28/
icbo_uA|2|//500|1|VCB 230 V, 25 C
iebo_uA|2|//500|1|VEB 7 V, 25 C""",[],'2SC5200 (Minos)',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\nvbe_on_V: The sheet gives no base voltage.\nhfe_vs_ic: '+PIC+'\nvce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the gain only.\n'+NOSW,notes=['The emitter leakage is printed at 7 V, above the rating of 5 V.'])
add('Minos','lcsc/C2920869','undated; copy of LCSC part page C2920869',dict(name='TO-3PL (Minos, TO-264)',body_mm=[20.0,26.0,5.0],pins={'1':'B','2':'C','3':'E'},loc='p. 1 drawing names B, C, E; p. 3 outline (middles of E 19.80-20.20, H 25.80-26.20 and A 4.80-5.20)',note='Through-hole; the sheet names the leads, which are numbered here from left to right in the front view, pitch 5.45.'),'230 V 15 A PNP audio power transistor in TO-3PL',"""L 1 ceo 230 cbo 230 ebo 5 ic 15000 ib 5000
T 1 pw //150 tj - 150 | TC 25 C
theta_jc_K_W|2|/0.68/|1|junction to case, printed as typical
H 2 V4 5000:70//140
S 2 4000,400://.5
F 2 500,10,1:/28/
icbo_uA|2|//500|1|VCB 230 V, 25 C
iebo_uA|2|//500|1|VEB 7 V, 25 C""",[],'2SA1943 (Minos)','P',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\nvbe_on_V: The sheet gives no base voltage.\nhfe_vs_ic: '+PIC+'\nvce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the gain only.\n'+NOSW,notes=['The emitter leakage is printed at 7 V, above the rating of 5 V.'])

# ---- power transistors of Toshiba and Unisonic from LCSC
add('Toshiba','lcsc/C559174','2016-01-07',dict(name='TO-3PL (Toshiba 2-21F1A, TO-264)',body_mm=[20.5,26.0,5.2],pins={'1':'B','2':'C','3':'E'},loc='p. 1 drawing and pin list (width and thickness are maxima, height 25.5-26.5)',note='Through-hole; the collector is also the heat sink; 1 to 3 from left to right in the front view, pitch 5.45.'),'230 V 15 A NPN audio power transistor in TO-3PL',"""L 1 ceo 230 cbo 230 ebo 5 ic 15000 ib 1500
T 1 pw //150 tj - 150
H 2 V5 1000*:55//160 7000:35/60/
S 2 8000,800:/.4/3
O 2 V5 7000:/1/1.5
ft_MHz|2|/30/|1|IC 1 A, VCE 5 V; the sheet states no frequency
C 2 ob 10:/200/
I 2 cbo 230://5000 ebo 5://5000""",[G('hfe',3,3,5,'100 . -25',.05,(('log!',.01,100),('log!',1,500)),label='hFE - IC',x=1),G('vbeon',3,1,5,'100 . -25',.8,(flat(0,2),flat(0,20)),label='IC - VBE',x=1,swap=True)],'2SC5200 (Toshiba)',gaps='theta_ja_K_W: The sheet gives a power rating at the case only.\ncib_pF: The sheet gives none.\n'+NOSW+NOCURVE+'vce_sat_vs_ic: Drawn (p. 3), the curves cross and cannot be told apart; not taken over.\n',notes=['Sold in the gain groups R (55 to 110) and O (80 to 160); the limits here are those of the whole type.'])
UTC = 'Unisonic Technologies'
def utc(case,pins,page):
    return dict(name=f'{case} (UTC)',pins=dict(zip('123',pins)),loc=f'p. {page} pin assignment',note='The sheet has no dimensioned outline.')
add(UTC,'lcsc/C73308','QW-R213-016.F, 2011',utc('TO-126','ECB',1),'30 V 3 A PNP transistor in TO-126',"""L 2 ceo 30 cbo 40 ebo 5 ic 3000 icm 7000 ib 600
T 2 pd //1 jc //12.5 tj -55 150 | the sheet states no board
H 2 V2 20:30/200/ 1000p*:100/150/400
S 2 2000p,200:/.3/.5
B 2 2000p,200:/1/2
ft_MHz|2|/80/|1|IC 100 mA, VCE 5 V; the sheet states no frequency
C 2 ob 10:/45/
I 2 cbo 30://1000 ceo 30://1000 ebo 3://1000""",[],'2SB772 (UTC)','P',gaps='theta_ja_K_W: The sheet gives the power at 25 C ambient and the resistance to the case.\nvbe_on_V: The sheet gives the base voltage in saturation only.\ncib_pF: The sheet gives none.\n'+NOSW+'hfe_vs_ic vce_sat_vs_ic: Drawn (p. 4); not taken over.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\ncob_vs_vcb: The exponents printed on the voltage axis (p. 3) fall from left to right; not taken over.\n',notes=['Sold in the gain groups Q (100 to 200), P (160 to 320) and E (200 to 400) at 1 A; the limits here are those of the whole type.','The same sheet covers TO-126C, TO-251, TO-252 and TO-92NL.'])
add(UTC,'lcsc/C71140','QW-R209-003.G, 2015',utc('TO-126','ECB',1),'30 V 3 A NPN transistor in TO-126',"""L 3 ceo 30 cbo 40 ebo 7 ic 3000 icm 7000 ib 600
T 3 pd //1 tj -55 150 | the sheet states no board
H 3 V2 20:30/200/ 1000p*:100/150/400
S 3 2000p,200:/.3/.5
B 3 2000p,200:/1/2
ft_MHz|3|/80/|1|IC 100 mA, VCE 5 V; the sheet states no frequency
C 3 ob 10:/45/
I 3 cbo 30://1000 ebo 3://1000""",[G('hfe',4,4,2,'.',None,(('log!',1,1e4),('log!',1,1e3)),label='DC Current Gain',strokes=.5)],'2SD882 (UTC)',gaps='theta_ja_K_W: The sheet gives the power at 25 C ambient only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\ncib_pF: The sheet gives none.\n'+NOSW+NOCURVE+'vce_sat_vs_ic: Drawn (p. 4) without its current ratio; not taken over.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n',notes=['Sold in the gain groups Q (100 to 200), P (160 to 320) and E (200 to 400) at 1 A; the limits here are those of the whole type.','The same sheet covers TO-126C, TO-126S, TO-251, TO-252 and TO-92NL.'])
add(UTC,'lcsc/C71141','QW-R204-004.T, 2014',utc('TO-126','BCE',2),'400 V 1.5 A NPN high-voltage switching transistor in TO-126',"""L 3 ceo 400 cbo 700 ces 700 ebo 9 ic 1500 icm 3000 ib 750
T 3 pw //20 pa //1.4 tj -55 150
H 4 V5 500p*:14//57 1000p:5//30
S 4 500p,100://.5 1000p,250://1 1500p,500://3
B 4 500p,100://1 1000p,250://1.2
vce_sat_1A_100C_V|4|//1|1|IC 1 A, IB 250 mA, pulsed, TC 100 C
vbe_sat_1A_100C_V|4|//1.1|1|IC 1 A, IB 250 mA, pulsed, TC 100 C
F 4 100,10,1:4/10/
C 4 ob 10,.1:/21/
delay_time_ns|4|/.05/.1|1000|VCC 125 V, IC 1 A, IB1 = IB2 = 0.2 A, resistive load
rise_time_ns|4|/.5/1|1000|VCC 125 V, IC 1 A, IB1 = IB2 = 0.2 A, resistive load
storage_time_ns|4|/2/4|1000|VCC 125 V, IC 1 A, IB1 = IB2 = 0.2 A, resistive load
fall_time_ns|4|/.4/.7|1000|VCC 125 V, IC 1 A, IB1 = IB2 = 0.2 A, resistive load
storage_time_inductive_100C_ns|4|/1.7/4|1000|IC 1 A, clamped at 300 V, IB1 0.2 A, VBE(off) 5 V, TC 100 C
crossover_time_inductive_100C_ns|4|/.29/.75|1000|IC 1 A, clamped at 300 V, IB1 0.2 A, VBE(off) 5 V, TC 100 C
fall_time_inductive_100C_ns|4|/.15/|1000|IC 1 A, clamped at 300 V, IB1 0.2 A, VBE(off) 5 V, TC 100 C
iebo_mA|4|//1|1|VEB 9 V, 25 C""",[],'MJE13003 (UTC)',gaps='theta_ja_K_W: The sheet gives power ratings only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\ncib_pF: The sheet gives none.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The figures of the sheet are not taken over.\n',notes=['Sold in the gain groups A to H between 14 and 57 at 0.5 A; the limits here are those of the whole type.','Some order codes in TO-126C and TO-92 have the leads the other way round (ECB); the pins here are those of TO-126.'])
add(UTC,'lcsc/C171463','QW-R203-005.J, 2016',utc('TO-220','BCE',1),'100 V 5 A PNP Darlington transistor in TO-220',"""L 2 ceo 100 cbo 100 ebo 5 ic 5000 icm 8000
T 2 pw //65 tj -55 150
r_base_emitter_1_kohm|1|/8/|1|base to emitter of the driver transistor, approximate
r_base_emitter_2_ohm|1|/.12/|1000|base to emitter of the output transistor, approximate
H 2 V3 500:1000// 3000*:1000//
S 2 3000,12://2 5000,20://4
O 2 V3 3000://2.5
icbo_uA|2|//200|1|VCB 100 V, 25 C
iceo_uA|2|//500|1|VCE 50 V, base open, 25 C
iebo_mA|2|//2|1|VEB 5 V, 25 C""",[],'TIP127 (UTC)','P',gaps='theta_ja_K_W: The sheet gives power ratings at the case only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n'+NOSW+'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the power derating only.\n',notes=['The same sheet covers TO-220F (34 W), TO-252 (38 W) and TO-126 (36 W, leads E, C, B).'])

# ---- through-hole and power types of Blue Rocket, Semtech, Slkor, HXY and JSMicro
BLUE = 'BLUE ROCKET'
def br(case,pins,body,what):
    return dict(name=f'{case} (Blue Rocket)',body_mm=body,pins=dict(zip('123',pins)),loc=f'p. 1 pin list; p. 4 outline ({what})',note='Through-hole.')
BRGAP = f'theta_ja_K_W: The sheet gives power ratings only.\n'+PICS
BR126 = br('TO-126F','ECB',[8.0,11.0,3.2],'middles of A 7.8-8.2, B 10.8-11.2 and C 3.1-3.3')
for code,mpn,pol,icm,mid,ft,cob,volt in (('C358522','2SD882','N','','/150/','90','45','NPN'),('C305402','2SB772','P',' icm 7000','/220/','80','55','PNP')):
    add(BLUE,'lcsc/'+code,'Rev.F, March 2016',BR126,f'30 V 3 A {volt} transistor in TO-126F',f"""L 2 ceo 30 cbo 40 ebo 5 ic 3000{icm}
T 2 pd //1 pc //10 tj -55 150 | the sheet states no board
H 2 V2 1000*:60/160/400 20:30{mid}
S 2 2000,200:/.3/.5
B 2 2000,200:/1/2
ft_MHz|2|/{ft}/|1|IC 100 mA, VCE 5 V; the sheet states no frequency
C 2 ob 10:/{cob}/
icbo_uA|2|//1|1|VCB 30 V, 25 C
iebo_uA|2|//1|1|VEB 3 V, 25 C""",[],mpn+' (Blue Rocket)',pol,gaps=BRGAP+'cib_pF: Not in the table.\nvbe_on_V: The sheet gives the base voltage in saturation only.\n'+NOSW,notes=['Sold in the gain groups R (60 to 120), Q (100 to 200), P (160 to 320) and E (200 to 400) at 1 A; the limits here are those of the whole type.'])
add(BLUE,'lcsc/C358525','Rev.H, October 2018',br('TO-220','BCE',[10.0,9.2,4.5],'middles of A 9.8-10.2, B1 9.0-9.4 and C2 4.3-4.7'),'100 V 5 A PNP Darlington transistor in TO-220',"""L 2 ceo 100 cbo 100 ebo 5 ic 5000 icm 8000 ib 120
T 2 pw //65 pa //2 tj -55 150
H 2 V3 500:1000// 3000*:1000//
S 2 3000,12://2 5000,20://4
O 2 V3 3000://2.5
C 2 ob 10,.1://300
iceo_mA|2|//2|1|VCE 50 V, base open, 25 C
icbo_mA|2|//1|1|VCB 100 V, 25 C
iebo_mA|2|//2|1|VEB 5 V, 25 C""",[],'TIP127 (Blue Rocket)','P',gaps=BRGAP+'cib_pF ft_MHz: Not in the table.\n'+NOSW)
add(BLUE,'lcsc/C358533','Rev.G, August 2018',br('TO-92','CBE',[4.6,4.5,3.6],'middles of A 4.4-4.8, B 4.3-4.7 and C 3.4-3.8'),'40 V 600 mA NPN transistor in TO-92',"""L 2 ceo 40 cbo 75 ebo 6 ic 600
T 2 pd //.625 tj -55 150 | the sheet states no board
H 2 V10 .1:40// 150p*:100//300 500p:42//
S 2 150,15://.3 500,50://.6
B 2 150,15:/.6/1.2 500,50://1.2
F 2 20,20,100:300//
C 2 ob 10://8
t_on_ns|2|//35|1|VCC 30 V, IC 150 mA, IB1 15 mA, VBE(off) 0.5 V
t_off_ns|2|//285|1|VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
nf_dB|2|//4|1|IC 0.1 mA, VCE 10 V, RS 1 k ohm, 1 kHz
icbo_uA|2|//.01|1|VCB 60 V, 25 C
iebo_uA|2|//.1|1|VEB 5 V, 25 C""",[],'2N2222A (Blue Rocket)',gaps=BRGAP+'cib_pF: Not in the table.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nstorage_time_ns fall_time_ns: The table gives turn-on and turn-off times only (t_on_ns, t_off_ns).\n',notes=['The leads are collector, base, emitter, the other way round than 2N2222A of some makers.'])
SEMT = 'Semtech'
ST92 = dict(name='TO-92 (Semtech)',pins=dict(zip('123','EBC')),loc='p. 1 pin list',note='Through-hole; the sheet has no dimensioned outline and says that other pin orders are made on request.')
SEMGAP = PICS+'theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\n'
add(SEMT,'lcsc/C118536','Rev 02, 12/08/2016',ST92,'{v} V 600 mA NPN transistor in TO-92',"""L 1 ceo {v} cbo {cb} ebo {eb} ic 600
T 1 pd //.625 tj - 150 | the sheet states no board
H 2 V10 .1:35// 1:50// 10:75// 150*:100//300 500:{h5}//
S 2 150,15://{s1} 500,50://{s2}
B 2 150,15:{b1} 500,50://{b2}
F 2 20,20,100:250//
C 2 ob 10://8
I 2 cbo {vi}://10""",[],{'2N2222 (Semtech)':dict(v=30,cb=60,eb=5,h5=30,s1=.4,s2=1.6,b1='//1.3',b2=2.6,vi=50),'2N2222A (Semtech)':dict(v=40,cb=75,eb=6,h5=40,s1=.3,s2=1,b1='.6//1.2',b2=2,vi=60)},gaps=SEMGAP+'cib_pF: Not in the table.\n'+NOSW)
add(SEMT,'lcsc/C118539','Rev 02, 11/08/2016',ST92,'40 V 200 mA PNP transistor in TO-92',"""L 1 ceo 40 cbo 40 ebo 6 ic 200
T 1 pd //.625 tj - 150 | the sheet states no board
H 2 V1 .1:{a}// 1:{b}// 10*:{c} 50:{d}// 100:{e}//
S 2 10,1://.25 50,5://.4
B 2 10,1://.85 50,5://.95
F 2 10,20,100:{f}//
C 2 ob 5,.1://4.5
delay_time_ns|2|//35|1|VCC 3 V, VBE 0.5 V, IC 10 mA, IB1 1 mA
rise_time_ns|2|//35|1|VCC 3 V, VBE 0.5 V, IC 10 mA, IB1 1 mA
storage_time_ns|2|//225|1|VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
fall_time_ns|2|//75|1|VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA
I 2 cbo 30://50 ebo 6://50""",[],{'2N3905 (Semtech)':dict(a=30,b=40,c='50//150',d=30,e=15,f=200),'2N3906 (Semtech)':dict(a=60,b=80,c='100//300',d=60,e=30,f=250)},'P',gaps=SEMGAP+'cib_pF: Not in the table.\n')
T12 = """L 1 ceo {v} cbo {v} ebo 5 ic 5000 icm 8000 ib 120
"""
add('Slkor','lcsc/C458982','undated; copy of LCSC part page C458982',dict(name='TO-220 (Slkor)',body_mm=[10.54,8.64,4.57],pins={'1':'B','2':'C','3':'E'},loc='p. 3 drawing with the leads named B, C, E (width is a maximum; middles of 8.38-8.89 and 4.44-4.70)',note='Through-hole; the sheet names the leads, which are numbered here from left to right in the front view, pitch 2.54.'),'{v} V 5 A NPN Darlington transistor in TO-220',T12+"""T 1 pw //65 pa //2 ja //62.5 jc //1.92 tj -65 150
H 2 V3 500p:1000// 3000p*:1000//
S 2 3000p,12://2 5000p,20://4
O 2 V3 3000p://2.5
ft_MHz|2|4//|1|small-signal gain of 4.0 or more at 1.0 MHz, IC 3 A, VCE 4 V
C 2 ob 10,.1://200
t_on_ns|2|/.4/|1000|IC 3 A, RL 10 ohm, IB1 = IB2 = 12 mA, VEB(off) 5 V
t_off_ns|2|/1.2/|1000|IC 3 A, RL 10 ohm, IB1 = IB2 = 12 mA, VEB(off) 5 V
iceo_mA|2|//.5|1|VCE {h} V, base open, 25 C
icbo_mA|2|//.2|1|VCB {v} V, 25 C
iebo_mA|2|//2|1|VEB 5 V, 25 C""",[],{f'TIP12{i} (Slkor)':dict(v=v,h=v//2) for i,v in enumerate((60,80,100))},gaps='cib_pF: Not in the table.\nstorage_time_ns fall_time_ns: The table gives turn-on and turn-off times only (t_on_ns, t_off_ns).\n'+NOFIG)
add('HXY','lcsc/C41381874','undated; copy of LCSC part page C41381874',dict(name='TO-220 (HXY TO-220S)',body_mm=[10.2,9.1,4.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list; p. 5 outline (middles of E 10-10.40 and A 4.40-4.60, D 15.25-15.75 less H1 6.20-6.60)',note='Through-hole; pitch 2.54.'),'100 V 5 A NPN Darlington transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 5000 icm 8000 ib 120
T 1 pw //65 tj - 150
H 1 V3 500p:1000// 3000p*:1000//
S 1 3000p,12://2 5000p,20://4
O 1 V3 3000p://2.5
iceo_mA|1|//.5|1|VCE 40 V, base open, 25 C
icbo_mA|1|//.2|1|VCB 100 V, 25 C
iebo_mA|1|//2|1|VEB 5 V, 25 C
r_base_emitter_1_kohm|1|/5/|1|base to emitter of the driver transistor
r_base_emitter_2_ohm|1|/210/|1|base to emitter of the output transistor""",[G('hfe',2,2,3,'125 . -40',.1,LIM(('log',.01,10),('log',10,10000)),label='Figure 3',x=1),G('vces',2,3,250,'-40 . 125',.3,LIM(('log',.1,10),('lin',.2,1.8)),label='Figure 4',x=1),G('vbes',2,4,250,'-40 . 125',.3,LIM(('log',.1,10),('lin',.5,2.5)),label='Figure 5',x=1),G('vbeon',2,5,3,'-40 . 125',.3,LIM(('log',.1,10),('lin',.5,2.5)),label='Figure 6',x=1),G('cap',3,2,'0.1 MHz','cob_vs_vcb cib_vs_veb',.02,LIM(('log',.01,100),('log',10,1000)),label='Figure 9')],'TIP122 (HXY)',gaps=CAPFIG+'theta_ja_K_W: The sheet gives a power rating at the case only.\nstorage_time_ns fall_time_ns: Not in the table; drawn against the current (p. 3, Figure 8).\nft_MHz: The sheet gives none.\n')
add('JSMSEMI','lcsc/C7498975','undated; copy of LCSC part page C7498975',dict(name='TO-220 (JSMSEMI TO-220C)',body_mm=[9.97,9.2,4.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list; p. 4 outline (middles of W 9.66-10.28, L 9.00-9.40 and T 4.30-4.70)',note='Through-hole; the collector is connected to the mounting base; pitch 2.54.'),'{v} V 5 A PNP Darlington transistor in TO-220',T12+"""T 1 pw //65 pa //2 tj -65 150
H 2 V3 500:1000// 3000*:1000//
S 2 3000,12://2 5000,20://4
O 2 V3 3000://2.5
C 2 ob 10,.1://300
iceo_mA|2|//.5|1|VCE {h} V, base open, 25 C
icbo_mA|2|//.2|1|VCB {v} V, 25 C
iebo_mA|2|//2|1|VEB 5 V, 25 C""",[],{f'TIP12{i+5} (JSMSEMI)':dict(v=v,h=v//2) for i,v in enumerate((60,80,100))},'P',gaps=PICS+'theta_ja_K_W: The sheet gives power ratings only.\ncib_pF ft_MHz: Not in the table.\n'+NOSW)
HX252 = lambda first:dict(name='TO-252 (HXY TO-252-2L)',body_mm=[6.6,6.1,2.3],pins={'1':'B','2':'C (tab)','3':'E'},loc='p. 3 outline (middles of D 6.50-6.70, E 6.00-6.20 and A 2.20-2.40); '+first)
amp = lambda figs:[{**g,'x':1} if g['what']!='cap' else g for g in figs]
add('HXY','lcsc/C20611969','undated; copy of LCSC part page C20611969',HX252('p. 1 pin list'),'100 V 4 A NPN Darlington transistor in DPAK',"""L 1 ceo 100 cbo 100 ebo 5 ic 4000
T 1 pd //1.5 tj -55 150 | the sheet states no board
H 1 V4 4000*:1000//12000 8000:100//
S 1 4000,16://2 8000,80://4
B 1 8000,80://4.5
O 1 V4 4000://2.8
C 1 ob 10,.1://200
icbo_uA|1|//10|1|VCB 100 V, 25 C
iceo_uA|1|//10|1|VCE 50 V, base open, 25 C
iebo_mA|1|//2|1|VEB 5 V, 25 C
r_base_emitter_1_kohm|1|/5/|1|base to emitter of the driver transistor
r_base_emitter_2_ohm|1|/210/|1|base to emitter of the output transistor""",amp(curves(2,'hfe@.3 vces@4 - vbes@.3 vbeon@1.35 cap',4,dict(vces=250,vbes=100),ends=dict(hfe=(loose(.1,8),loose(100,100000)),vces=(loose(.1,8),flat(.4,2)),vbes=(loose(.1,8),flat(1,2)),vbeon=(flat(1,2),loose(.1,8)),cap=(loose(.1,20),loose(10,1000))))),'MJD122 (HXY)',gaps=NOLAND+NOTHETA+NC+'ft_MHz: The sheet gives none.\n',notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.','A gain and a saturation row are given at 8 A, twice the continuous rating.'])
add('HXY','lcsc/C20616322','undated; copy of LCSC part page C20616322',{**HX252('p. 1 photograph names B, C and E, numbered here in the usual order'),},'100 V 3 A NPN transistor in DPAK',"""L 1 ceo 100 cbo 100 ebo 5 ic 3000
T 1 pd //1.25 tj -55 150 | the sheet states no board
H 1 V4 1000*:25// 3000:15//75
S 1 3000,375://1.2
O 1 V4 3000://1.8
ft_MHz|1|3//|1|IC 500 mA, VCE 10 V, f 1 kHz as printed
ices_uA|1|//20|1|VCE 100 V, base shorted, 25 C
iceo_uA|1|//50|1|VCE 60 V, base open, 25 C
iebo_mA|1|//1|1|VEB 5 V, 25 C""",amp(curves(2,'hfe@.01 vbes@.01 vces@.5',4,8,mv='vces',ends=dict(hfe=(loose(1e-3,3),flat(10,100)),vbes=(loose(1e-4,2),flat(0,1.2)),vces=(loose(1e-4,3),flat(0,400)))))+[G('ft',2,5,'VCE 10 V','.',None,(loose(10,500),flat(0,30)),label='fT - IC'),G('cap',3,0,'1 MHz','',.5,(loose(.1,20),loose(10,2000)),label='Cob/Cib - VCB/VEB')],'MJD31C (HXY)',gaps=NOLAND+NOTHETA+NOSW+CAPFIG+'vbe_on_vs_ic: Drawn (p. 2); the curves do not overlap in voltage, which the reader needs to tell them apart.\n')
add('Haolin','lcsc/C237249','undated; copy of LCSC part page C237249',dict(name='TO-126 (Haolin)',pins=dict(zip('123','BCE')),loc='p. 1 pin list and drawing',note='Through-hole; the sheet has no dimensioned outline.'),'480 V 1 A NPN high-voltage switching transistor in TO-126',"""L 1 ceo 480 cbo 600 ebo 6 ic 1000
T 1 pd //1.25 tj -55 150 | the sheet states no board
H 1 V10 .25:5// 200*:9//40
S 1 200,40://.8
B 1 200,40://1.2
F 1 100,10,1:5//
fall_time_ns|1|//.8|1000|VCC 100 V, IC 1 A, IB1 = -IB2 = 0.2 A
storage_time_ns|1|//3.5|1000|VCC 100 V, IC 1 A, IB1 = -IB2 = 0.2 A
icbo_uA|1|//100|1|VCB 600 V, 25 C
iebo_uA|1|//100|1|VEB 6 V, 25 C""",[],'HR13003',gaps=PICS+'theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF: The sheet gives no capacitances.\n',notes=['Marked MJE13003.','Sold in six gain ranges from 9-15 to 35-40 at 200 mA; the limits here are those of the whole type.'])
add('HXY','lcsc/C20616319','undated; copy of LCSC part page C20616319',dict(name='TO-92 (HXY TO-92-3)',body_mm=[4.5,4.5,3.5],pins=dict(zip('123','EBC')),loc='p. 1 pin list; p. 3 outline (middles of D 4.30-4.70, E 4.30-4.70 and A 3.30-3.70)',note='Through-hole; pitch 1.27.'),'40 V 600 mA NPN transistor in TO-92',"""L 1 ceo 40 cbo 75 ebo 6 ic 600
T 1 pd //.625 ja //200 tj - 150 | the sheet states no board
H 1 V10 .1:40// 150*:100//300 500p:42//
S 1 150p*,15://.3 500p,50://.6
B 1 500p,50://1.2
F 1 20,20,100:300//
W 1 max 10 25 225 60 | VCC 30 V, VEB(off) -0.5 V, IC 150 mA, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA
icex_nA|1|//10|1|VCE 60 V, VEB(off) 3 V, 25 C
I 1 cbo 60://10 ebo 3://100""",curves(2,'hfe@10 vces@300 vbes@10 vbeon@.6 ft',dict(hfe=10,vbeon=10,ft=20),10,ends=dict(hfe=(loose(.1,600),loose(10,1000)),vces=(loose(1,600),flat(0,.5)),vbes=(loose(1,600),flat(0,1.2)),vbeon=(flat(0,1),loose(.1,600)),ft=(loose(1,70),flat(0,300))))+[G('cap',3,0,'1 MHz','',.5,(loose(.1,20),loose(1,100)),label='Cob/Cib - VCB/VEB')],'2N2222A (HXY)',gaps=CAPFIG+'vbe_on_V: The table limits the base voltage in saturation only; drawn (vbe_on_vs_ic).\n')
add('MSKSEMI','lcsc/C3008134','undated; copy of LCSC part page C3008134',dict(name='TO-252 (MSKSEMI TO-252-2L)',body_mm=[6.6,6.1,2.3],pins={'1':'B','2':'C (tab)','3':'E'},loc='p. 2 pin list; p. 4 outline (middles of D 6.50-6.70, E 6.00-6.20 and A 2.20-2.40)'),'30 V 3 A NPN transistor in DPAK',"""L 2 ceo 30 cbo 40 ebo 6 ic 3000
T 2 pd //1.25 tj -55 150 | the sheet states no board
H 2 V2 1000:60//400
S 2 2000,200://.5
B 2 2000,200://1.5
F 2 100,5,10:/90/
icbo_uA|2|//1|1|VCB 40 V, 25 C
iceo_uA|2|//10|1|VCE 30 V, base open, 25 C
iebo_uA|2|//1|1|VEB 6 V, 25 C""",[],'2SD882 (MSKSEMI)',gaps='lands_mm: The pad drawing (p. 4) has lost the width of the tab land.\n'+NOTHETA+NOSW+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF: Not in the table.\n'+PICS)
add('OSEN','lcsc/C20607948','Rev 23.2.10',dict(name='TO-126 (OSEN)',body_mm=[7.6,10.8,2.5],pins=dict(zip('123','BCE')),loc='p. 1 symbol with pin numbers, photograph and outline',note='Through-hole; pitch 2.29.'),'400 V 2 A NPN high-voltage switching transistor in TO-126',"""L 2 ceo 400 cbo 700 ebo 9 ic 2000
T 2 pw //30 jc //4.17 tj - 150
H 3 V5 100p:15//35
S 3 1500p,300://.6
B 3 1500p,300://1.2
F 3 500,10,1:5//
rise_time_ns|3|//1|1000|IC 250 mA, tester UI9600
storage_time_ns|3|2//8|1000|IC 250 mA, tester UI9600
fall_time_ns|3|//1|1000|IC 250 mA, tester UI9600
icbo_uA|3|//10|1|printed as ICBO at VCE 650 V, IB 0, 25 C
iebo_uA|3|//20|1|VEB 9 V, 25 C""",[],'13003 (OSEN)',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOFIG)
def lge92(pins):
    return dict(name='TO-92 (LGE)',body_mm=[4.83,4.83,3.69],pins=dict(zip('123',pins)),loc='p. 1 pin list; same page: outline (middles of 4.45-5.21, 4.32-5.33 and 3.18-4.19)',note='Through-hole; pitch 1.27.')
LGEGAP = PICS+'theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\n'+NOSW
add('LGE','lcsc/C717454','20170701-P1',lge92('EBC'),'25 V 500 mA PNP transistor in TO-92',"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V1 50:85//400 500:50//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ceo 20://100 ebo 3://100""",[],'S8550 (LGE)','P',gaps=LGEGAP+'cob_pF cib_pF: The sheet gives no capacitances.\n',notes=['Sold in the gain groups B (85 to 160), C (120 to 200), D (160 to 300) and D3 (300 to 400) at 50 mA; the limits here are those of the whole type.'])
add('LGE','lcsc/C713617','20170701-P1',lge92('CBE'),'{v} V 100 mA PNP transistor in TO-92',"""L 1 ceo {v} cbo {cb} ebo 5 ic 100
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V5 2:{h}
S 1 100,5://.65
B 1 100,5://1
F 1 10,5,100:150//
I 1 cbo {vcb}://100 ceo {vce}://100 ebo 5://100""",[],{f'{m} (LGE)':dict(v=v,cb=cb,h=h,vcb=vcb,vce=vce) for m,h,(v,cb,vcb,vce) in (('BC556B','180//460',(65,80,70,60)),('BC557A','120//220',(45,50,45,40)),('BC557B','180//460',(45,50,45,40)),('BC557C','420//800',(45,50,45,40)),('BC558B','180//460',(30,30,25,25)))},'P',gaps=LGEGAP+'cob_pF cib_pF: Drawn only (p. 2 and 3), as pictures.\n')
SS85 = f"""L 1 ceo 25 cbo 40 ebo 5 ic 1500
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V1 100*:120//400 800:40//
S 1 800,80://.5
B 1 800,80://1.2
O 1 V1 10://1
F 1 50,10,30:100//
C 1 ob 10://20
I 1 cbo 40://100 ceo 20://100 ebo 5://100"""
SS85FIG = curves(2,'hfe@10 vbes@10 vces@100 vbeon@600 cap ft',dict(hfe=1,vbeon=1,ft=10),10,mv='vbes vces vbeon',ends=dict(hfe=(loose(.1,1000),loose(10,500)),vbes=(loose(.1,1000),flat(200,1000)),vces=(loose(.2,1000),loose(1,1000)),vbeon=(flat(200,1000),loose(.1,1000)),cap=(loose(.2,20),loose(1,100)),ft=(loose(1,100),loose(10,500))))
add('Slkor','lcsc/C444726','undated; copy of LCSC part page C444726',dict(name='SOT-23 (Slkor)',pins=dict(zip('123','BEC')),loc='p. 1 pin list',note='The sheet has no outline.'),'25 V 1.5 A PNP transistor in SOT-23',SS85,SS85FIG,'SS8550 (Slkor)','P',gaps=NOLAND+NOSW+'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\n',notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400) at 100 mA')])
add('Shikues','lcsc/C111766','REV08.2',dict(name='SOT-23 (Shikues)',body_mm=[2.9,1.425,1.4],pins=dict(zip('123','BEC')),loc='p. 1 pin drawing; p. 3 outline (middles of D 2.70-3.10 and E 1.20-1.65, height maximum A)'),'25 V 1.5 A PNP transistor in SOT-23',"""L 1 ceo 25 cbo 40 ebo 6 ic 1500
T 1 pd //.35 tj -55 150 | the sheet states no board
H 1 V1 100*:200//350 800:40//
S 1 800,80://.5
B 1 800,80://1.2
F 1 50,10,30:120//
I 1 cbo 40://100 ebo 6://100""",[],'SS8550 (Shikues)','P',gaps=PICS+NOTHETA+NOSW+NOLAND+'cob_pF cib_pF: Not in the table; a typical output capacitance is drawn as a picture on p. 2.\nvbe_on_V: Not in the table; a typical curve is drawn as a picture on p. 2.\n')
add('High Diode','lcsc/C466626','undated; copy of LCSC part page C466626',sot23('SOT-23 (High Diode)',[2.9,1.425,1.4],(.6,.8),2.02,1.9,'p. 3 suggested pad layout: pads 0.6 x 0.8, 1.9 apart, rows 2.02; same page: outline (middles of D 2.70-3.10 and E 1.20-1.65, maximum of A); p. 1 drawing with the leads lettered B, E, C'),'25 V 500 mA PNP transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 1 V1 50*:120//400 500:50//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ceo 20://100 ebo 3://100""",curves(2,'hfe@10 vbes@10 vces@10 vbeon@700 ft cap',dict(hfe=1,vbeon=1,ft=6),10,mv='vbes vces vbeon',ends=dict(hfe=(loose(1,500),loose(10,500)),vbes=(loose(1,500),loose(400,1200)),vces=(loose(1,500),loose(10,500)),vbeon=(flat(0,1200),loose(1,500)),cap=(loose(.1,20),loose(1,50)),ft=(loose(1,100),loose(10,400)))),'S8550 (High Diode)','P',gaps=NOSW+CAPFIG+VBEFIG,notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400) at 50 mA'),'The axis of the saturation figure is printed in V; its numbers are millivolts.'])
add('BORN','lcsc/C266595','2022-Jan-1-A',sot23('SOT-23 (BORN)',[2.9,1.3,1.0],(.6,.8),2.0,1.9,'p. 4 pad drawing: pads 0.6 x 0.8, 1.9 apart, rows 2.0; same page: outline (typical D, E1 and A); p. 1 pin drawing'),'25 V 1 A PNP transistor in SOT-23',f"""L 1 ceo 25 cbo 40 ebo 5 ic 1000
T 1 pd //.3 ja //417 tj - 150 | {AIR}
H 2 V1 100*:120//400 800:40//
S 2 800,80://.5
B 2 800,80://1.2
O 2 V1 10://1
F 2 50,10,30:100//
C 2 ob 10://20
I 2 cbo 40://100 ebo 5://100""",[],'SS8550 (BORN)','P',gaps=PICS+NOSW+'cib_pF: The sheet gives none.\n',notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400) at 100 mA')])
add('MDD','lcsc/C364314','Rev:2024A3',MDD23(3),'25 V 1.5 A PNP transistor in SOT-23',SS85,SS85FIG,'SS8550 (MDD)','P',gaps=NOSW+'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\n',notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400) at 100 mA')])
add('Minos','lcsc/C19189958','undated; copy of LCSC part page C19189958',dict(name='TO-220 (Minos)',pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list',note='Through-hole; the sheet has no outline.'),'100 V 6 A NPN power transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 6000 ib 2000
T 1 pw //65 pa //2 tj - 150
H 1 V4 300:30// 3000*:15//80
S 1 6000,600://1.5
O 1 V4 6000://2
F 1 500,10,1:3//
iceo_mA|1|//.7|1|VCE 60 V, base open, 25 C
ices_uA|1|//400|1|VCE 100 V, base shorted, 25 C
iebo_mA|1|//1|1|VEB 5 V, 25 C""",[],'MJE3055T (Minos)',gaps=PICS+'theta_ja_K_W: The sheet gives power ratings only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW,notes=['Ratings of this sheet (100 V, 6 A) differ from those of the MJE3055T of other makers, and its safe-area figure is labelled TIP41.'])
for pnp in (False,True):
    add('STMicroelectronics','lcsc/C10634','Rev 4, October 2007',dict(name='TO-220 (ST)',body_mm=[10.2,9.1,4.5],pins={'1':'B','2':'C','3':'E','tab':'C'},loc='p. 1 internal schematic with pin numbers; p. 5 outline: middles of E (10-10.40) and A (4.40-4.60), body height D 15.25-15.75 less H1 6.20-6.60',note='Through-hole; front view, leads down, 1 to 3 from left to right.'),'{v} V 8 A '+('PNP' if pnp else 'NPN')+' Darlington transistor in TO-220',"""L 2 ceo {v} cbo {v} ebo 5 ic 8000 icm 12000
T 2 pw //60 tj - 150
H 3 V3 3000p:750//
S 3 3000p,12://2
B 3 3000p,12://2.5
diode_vf_V|3|/1.8/2.5|1|collector-emitter diode, 3 A, pulsed
icbo_mA|3|//.2|1|VCB {v} V, Tcase 25 C
iceo_mA|3|//.5|1|VCE {h} V, base open, Tcase 25 C
iebo_mA|3|//2|1|VEB 5 V, Tcase 25 C
r_base_emitter_1_kohm|1|/10/|1|base to emitter of the driver transistor (Figure 1)
r_base_emitter_2_ohm|1|/150/|1|base to emitter of the output transistor (Figure 1)""",[],{f'BDX5{4 if pnp else 3}{l} (ST)':dict(v=v,h=v//2) for l,v in (('B',80),('C',100))},'P' if pnp else 'N',gaps='theta_ja_K_W: The sheet gives a power rating at the case only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nft_MHz cob_pF cib_pF: The sheet gives none.\n'+NOSW+NOFIG,notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.','The base current rating is printed as 0.2 mA, which its own saturation row (12 mA) exceeds; not taken over.'])
    add('STMicroelectronics','lcsc/C31254','Doc ID 4132 Rev 8, April 2012',dict(name='TO-247 (ST)',body_mm=[15.6,20.0,5.0],pins={'1':'B','2':'C','3':'E'},loc='p. 1 internal schematic with pin numbers; p. 7 and 8 outline (middles of E 15.45-15.75, D 19.85-20.15 and A 4.85-5.15)',note='Through-hole; front view, leads down, 1 to 3 from left to right, pitch 5.45.'),'100 V 10 A '+('PNP' if pnp else 'NPN')+' Darlington transistor in TO-247',"""L 2 ceo 100 cbo 100 ebo 5 ic 10000 icm 20000 ib 500
T 2 pw //125 jc //1 tj - 150
H 3 V4 5000p:1000// 10000p:500//
S 3 5000p,10://2 10000p,40://3
O 3 V4 10000p://3
"""+f"""t_on_ns|3|/.9/|1000|IC 10 A, RL 3 ohm, IB1 = -IB2 = 40 mA
t_off_ns|3|/4/|1000|IC 10 A, RL 3 ohm, IB1 = -IB2 = 40 mA
icbo_mA|3|//1|1|VCB 100 V, Tcase 25 C
iceo_mA|3|//2|1|VCE 50 V, base open, Tcase 25 C
iebo_mA|3|//2|1|VEB 5 V, Tcase 25 C
r_base_emitter_1_kohm|1|/{8 if pnp else 5}/|1|base to emitter of the driver transistor (Figure 1)
r_base_emitter_2_ohm|1|/{100 if pnp else 60}/|1|base to emitter of the output transistor (Figure 1)""",[],f'TIP14{7 if pnp else 2} (ST)','P' if pnp else 'N',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\nft_MHz cob_pF cib_pF: The sheet gives none.\nstorage_time_ns fall_time_ns: The table gives turn-on and turn-off times only (t_on_ns, t_off_ns).\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the safe operating area only.\n',notes=['Darlington pair with built-in base-emitter resistors and a diode from emitter to collector.'])
def st31(m,code,rev,p,o,outline,hfe3,pol,figs,**k):
    add('STMicroelectronics','lcsc/'+code,rev,dict(name='TO-220 (ST)',body_mm=[10.2,9.1,4.5],pins={'1':'B','2':'C','3':'E','tab':'C'},loc=f'p. 1 internal schematic with pin numbers; p. {outline} outline: middles of E (10-10.40) and A (4.40-4.60), body height D 15.25-15.75 less H1 6.20-6.60',note='Through-hole; front view, leads down, 1 to 3 from left to right.'),f"100 V 3 A {'PNP' if pol=='P' else 'NPN'} power transistor in TO-220",f"""L {p} ceo 100 cbo 100 ebo 5 ic 3000 icm 5000 ib 1000
T {p} pw //40 pa //2 tj - 150
H {o} V4 1000p:25// 3000p*:{hfe3}
S {o} 3000p,375://1.2
O {o} V4 3000p://1.8
ices_mA|{o}|//.2|1|VCE 100 V, base shorted, Tcase 25 C
iceo_mA|{o}|//.3|1|VCE 60 V, base open, Tcase 25 C
iebo_mA|{o}|//1|1|VEB 5 V, Tcase 25 C""",figs,m+' (ST)',pol,gaps='theta_ja_K_W: The sheet gives power ratings only.\nft_MHz cob_pF cib_pF: The sheet gives neither capacitances nor a transition frequency.\n'+NOSW+NOCURVE+k.get('more',''),notes=k['notes'])
AX = ('log',.01,10)
st31('TIP31C','C13506','Rev 1, April 2006',3,4,8,'10//50','N',[G('hfe',5,3,4,'150 . -40',.1,LIM(AX,('log',1,100)),label='Figure 4',x=1,strokes=.45),G('vces',5,4,10,'150 .',.3,LIM(AX,('log',.01,10)),label='Figure 5',x=1,strokes=.45),G('vbes',5,5,10,'-40 . 150',.1,LIM(AX,('lin',.2,1.6)),label='Figure 6',x=1,strokes=.45),G('vbeon',6,0,4,'-40 . 150',.1,LIM(AX,('lin',.2,1.6)),label='Figure 7',x=1,strokes=.45)],notes=['Sold in gain groups R (10 to 24), O (20 to 44) and Y (40 to 50) at 3 A; the limits here span all of them.','The saturation curve at 25 C is drawn as one with that at -40 C.'])
st31('TIP32C','C75057','Rev 2, November 2006',2,3,6,'10//50','P',[G('hfe',4,2,2,'.',None,LIM(AX,('log',1,1000)),label='Figure 3',x=1),G('vces',4,3,20,'.',None,LIM(AX,('log',.01,10)),label='Figure 4',x=1),G('vbes',4,4,20,'.',None,LIM(AX,('lin',.5,1.3)),label='Figure 5',x=1)],more='vbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n',notes=['The curves state no temperature; the characteristics of the sheet hold at a case of 25 C.'])
for m,code,tj,sym in (('SPTECH','C5273060','-65 150',''),('JSMSEMI','C2848354','- 200','icex_mA|2|//1|1|VCE 100 V, VBE(off) 1.5 V, 25 C\n')):
    add(m,'lcsc/'+code,SPT2+code,dict(name=f'TO-3 ({m})',pins={'1':'B','2':'E','3':'C (case)'},loc='p. 1 pin list',note='Through-hole and screws. The outline drawing is a picture and is not taken over.'),'60 V 15 A NPN power transistor in TO-3',f"""L 1 ceo 60 cbo 100 ebo 7 ic 15000 ib 7000
vcer_max_V|1|//70|1|collector to emitter with a base-emitter resistor
T 1 pw //115 jc //1.52 tj {tj}
H 2 V4 4000*:20//70 10000:5//
S 2 4000,400://1.1 10000,3300://3
O 2 V4 4000://1.5
F 2 500,10,1:2.5//
{sym}iceo_mA|2|//.7|1|VCE 30 V, base open, 25 C
iebo_mA|2|//5|1|VEB 7 V, 25 C""",[],f'2N3055 ({m})',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\n')
cj('C78883','C, Nov 2014',TO220J,'60 V 10 A PNP power transistor in TO-220',"""L 1 ceo 60 cbo 70 ebo 5 ic 10000
T 1 pd //2 tj -55 150 | the sheet states no heat sink
H 1 V4 4000p*:20//100 10000p:5//
S 1 4000p,400://1.1 10000p,3300://8
O 1 V4 4000p://1.8
ft_MHz|1|2//|1|IC 500 mA, VCE 10 V; the sheet states no frequency
icbo_mA|1|//1|1|VCB 70 V, 25 C
iebo_mA|1|//5|1|VEB 5 V, 25 C""",'MJE2955 (JSCJ)','P',figs=curves(2,'hfe@100 vces@1000 vbes@100 vbeon@600 cap',4,10,mv='vces vbes vbeon',ends=dict(hfe=(loose(1,1e4),loose(10,1000)),vces=(loose(10,1e4),loose(10,1000)),vbes=(loose(1,1e4),flat(200,1400)),vbeon=(flat(200,1200),loose(.1,1e4)),cap=(loose(.1,30),loose(10,1e4)))),gaps='theta_ja_K_W: The sheet gives a power rating only.\n'+NOSW+CAPFIG)
add('Minos','lcsc/C19189959','undated; copy of LCSC part page C19189959',dict(name='TO-220 (Minos)',pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list',note='Through-hole; the sheet has no outline.'),'100 V 6 A PNP power transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 6000 ib 2000
T 1 pw //65 pa //2 tj - 150
H 1 V4 300:30// 3000*:15//100
S 1 6000,600://1.5
O 1 V4 6000://2
F 1 500,10,1:3//
iceo_mA|1|//.7|1|VCE 60 V, base open, 25 C
ices_uA|1|//400|1|VCE 100 V, base shorted, 25 C
iebo_mA|1|//1|1|VEB 5 V, 25 C""",[],'MJE2955T (Minos)','P',gaps=PICS+'theta_ja_K_W: The sheet gives power ratings only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW,notes=['Ratings of this sheet (100 V, 6 A) differ from those of the MJE2955T of other makers.'])
cj('C2910310','Rev. 2.1',{**TO220J,'loc':TO220J['loc'].replace('p. 3','p. 4')},'100 V 3 A NPN power transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 3000
T 1 pd //2 ja //62.5 tj -55 150 | free air, no heat sink
H 2 V4 1000*:25// 3000:15//75
S 2 3000,375://1.2
O 2 V4 3000://1.8
icbo_uA|2|//200|1|VCB 100 V, 25 C
iceo_mA|2|//.3|1|VCE 60 V, base open, 25 C
iebo_mA|2|//1|1|VEB 5 V, 25 C""",'TIP31C (JSCJ)',figs=amp(curves(3,'hfe@.01 vbes@.01 vces@.5',4,8,mv='vces',ends=dict(hfe=(loose(1e-3,3),flat(10,100)),vbes=(loose(1e-4,2),flat(0,1.2)),vces=(loose(1e-4,3),flat(0,400)))))+[G('ft',3,5,'VCE 10 V','.',None,(loose(10,500),flat(0,30)),label='fT - IC'),G('cap',3,6,'1 MHz','',.5,(loose(.1,20),loose(10,2000)),label='Cob/Cib - VCB/VEB')],gaps=NOSW+CAPFIG+'ft_MHz: The table names the row (IC 0.5 A, VCE 10 V) and leaves its limit empty; the typical curve is in ft_vs_ic.\nvbe_on_vs_ic: Drawn (p. 3); the curves do not overlap in voltage, which the reader needs to tell them apart.\n')
add('Slkor','lcsc/C5375291','undated; copy of LCSC part page C5375291',dict(name='TO-220 (Slkor)',body_mm=[10.0,9.2,4.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list; p. 4 outline (middles of A 9.8-10.2, B1 9.0-9.4 and C2 4.3-4.7)',note='Through-hole; pitch 2.54.'),'{v} V 6 A NPN power transistor in TO-220',"""L 1 ceo {v} cbo {v} ebo 5 ic 6000 icm 10000 ib 2000
T 1 pw //65 pa //2 tj -55 150
H 2 V4 300:30// 3000*:15//75
S 2 6000,600://1.5
O 2 V4 6000://2
ft_MHz|2|3//|1|IC 500 mA, VCE 10 V; the sheet states no frequency
iceo_mA|2|//.7|1|VCE {h} V, base open, 25 C
ices_uA|2|//400|1|VCE {v} V, base shorted, 25 C
iebo_mA|2|//1|1|VEB 5 V, 25 C""",[],{f'TIP41{l} (Slkor)':dict(v=v,h=h) for l,v,h in (('',40,30),('A',60,30),('B',80,60),('C',100,60))},gaps=PICS+'theta_ja_K_W: The sheet gives power ratings only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW)
add(UTC,'lcsc/C93073','QW-R203-008.J, 2016',utc('TO-220','BCE',1),'100 V 6 A NPN power transistor in TO-220',"""L 2 ceo 100 cbo 100 ebo 5 ic 6000 icm 10000 ib 2000
T 2 pw //65 pa //2 tj - 150
H 2 V4 300p:30// 3000p*:15//75
S 2 6000p,600://1.5
O 2 V4 6000p://2
F 2 500,10,1:3//
iceo_mA|2|//.7|1|VCE 60 V, base open, 25 C
ices_uA|2|//400|1|VCE 100 V, base shorted, 25 C
iebo_mA|2|//1|1|VEB 5 V, 25 C""",[],'TIP41C (UTC)',gaps='theta_ja_K_W: The sheet gives power ratings only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW+'hfe_vs_ic vce_sat_vs_ic: Drawn (p. 3), but the grid lines do not stand where a logarithmic scale between the printed ends puts them; not taken over.\ncob_vs_vcb: The sheet draws no capacitance.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n',notes=['Sold in the gain groups A (15 to 30), B (28 to 48) and C (45 to 75) at 3 A.','The same sheet covers TO-220F (22 W) and TO-252 (25 W).'])
add('Minos','lcsc/C5121611','undated; copy of LCSC part page C5121611',dict(name='TO-220 (Minos)',pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list',note='Through-hole; the sheet has no outline.'),'100 V 6 A PNP power transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 6000 ib 2000
T 1 pw //65 pa //2 tj - 150
H 1 V4 300:30// 3000*:15//100
S 1 6000,600://1.5
O 1 V4 6000://2
F 1 500,10,1:3//
iceo_mA|1|//.7|1|VCE 60 V, base open, 25 C
ices_uA|1|//400|1|VCE 100 V, base shorted, 25 C
iebo_mA|1|//1|1|VEB 5 V, 25 C""",[],'TIP42C (Minos)','P',gaps=PICS+'theta_ja_K_W: The sheet gives power ratings only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW)
add(BLUE,'lcsc/C328602','Rev.E, March 2016',br('TO-92','EBC',[4.6,4.5,3.6],'middles of A 4.4-4.8, B 4.3-4.7 and C 3.4-3.8'),'45 V 800 mA NPN transistor in TO-92',"""L 2 ceo 45 cbo 50 ebo 5 ic 800
T 2 pd //.625 tj -55 150 | the sheet states no board
H 2 V1 100*:100//600
S 2 500,50://.7
O 2 V1 300://1.2
F 2 10,5,100:/100/
C 2 ob 10,1:/12/
I 2 cbo 45://100""",[],'BC337 (Blue Rocket)',gaps=BRGAP+'cib_pF: The sheet gives none.\n'+NOSW,notes=['Sold in the gain groups 16 (100 to 250), 25 (160 to 400) and 40 (250 to 600) at 100 mA.','Pin 1 is the emitter on this TO-92(R) part.'])
LGETHROUGH = PICS+'theta_ja_K_W: The sheet gives a power rating only.\ncib_pF: The sheet gives none.\n'+NOSW
add('LGE','lcsc/C713610','20170701-P1',lge92('CBE'),'45 V 800 mA NPN transistor in TO-92',"""L 1 ceo 45 cbo 50 ebo 5 ic 800
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V1 100*:{h} 300:60//
S 1 500,50://.7
B 1 500,50://1.2
O 1 V1 300://1.2
F 1 10,5,100:210//
C 1 ob 10:/15/
I 1 cbo 45://100 ceo 40://200 ebo 4://100""",[],{'BC337-16 (LGE)':dict(h='100//250'),'BC337-25 (LGE)':dict(h='160//400'),'BC337-40 (LGE)':dict(h='250//630')},gaps=LGETHROUGH)
add('LGE','lcsc/C713607','20240307-P1',lge92('CBE'),'45 V 800 mA PNP transistor in TO-92',"""L 1 ceo 45 cbo 50 ebo 5 ic 800
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V1 100*:100//630 300:40//
S 1 500,50://.7
B 1 500,50://1.2
O 1 V1 300://1.2
F 1 10,5,100:260//
C 1 ob 10:/12/
I 1 cbo 45://100 ceo 40://200 ebo 4://100""",[],'BC327 (LGE)','P',gaps=LGETHROUGH,notes=['Sold in the gain groups 16 (100 to 250), 25 (160 to 400) and 40 (250 to 630) at 100 mA.'])
cj('C82791','D, Dec 2015',{**TO92E,'lands_mm':[[1,-1.27,0,.8,.7],[2,0,0,.8,.7],[3,1.27,0,.8,.7]],'loc':'p. 1 pin drawing; p. 3 outline, middles of D (4.3-4.7), A (3.3-3.7) and E (4.3-4.7); p. 3 suggested pad layout: 0.80 x 0.70 at pitch 1.27'},'160 V 600 mA NPN high-voltage transistor in TO-92',f"""L 1 ceo 160 cbo 180 ebo 6 ic 600
T 1 pd //.625 ja //200 tj -55 150 | {AIR}
H 1 V5 1:80// 10*:80//300 50:50//
S 1 10,1://.15 50,5://.2
B 1 10,1://1 50,5://1
F 1 10,10,100:100//300
C 1 ob 10://6 ib .5://20
I 1 cbo 120://50 ebo 4://50""",'2N5551 (JSCJ)',figs=curves(2,'hfe@3 vbes@10 vces@50 vbeon@.65 cap ft',dict(hfe=5,ft=10),ends=dict(ft=(loose(1,30),loose(50,150)))),gaps=NOSW+'vbe_on_V: The table limits the base voltage in saturation only; the typical curve is in vbe_on_vs_ic.\n',notes=['Sold in gain groups 80 to 100, A (100 to 150), B (150 to 200) and C (200 to 300) at 10 mA; the limits here span all.'])
for code,mpns,rev,pol,ebo,ft,rows_ in (('C118542',('2N5550','2N5551'),'Rev 01, 16/08/2016','N',6,300,(dict(v=140,cb=160,a=60,b='60//250',c=20,s1=.15,s2=.25,b2=1.2,i='100://100',e=4),dict(v=160,cb=180,a=80,b='80//250',c=30,s1=.15,s2=.2,b2=1,i='120://50',e=4))),
                                      ('C118543',('2N5400','2N5401'),'Rev 01, 12/08/2016','P',5,400,(dict(v=120,cb=130,a=30,b='40//180',c=40,s1=.2,s2=.5,b2=1,i='100://100',e=3),dict(v=150,cb=160,a=50,b='60//240',c=50,s1=.2,s2=.5,b2=1,i='120://50',e=3)))):
    add(SEMT,'lcsc/'+code,rev,ST92,'{v} V 600 mA '+dict(N='NPN',P='PNP')[pol]+' high-voltage transistor in TO-92',"""L 1 ceo {v} cbo {cb} ebo %d ic 600
T 1 pd //.625 tj -55 150 | the sheet states no board
H 2 V5 1:{a}// 10*:{b} 50:{c}//
S 2 10,1://{s1} 50,5://{s2}
B 2 10,1://1 50,5://{b2}
F 2 10,10,100:100//%d
C 2 ob 10://6
I 2 cbo {i} ebo {e}://50"""%(ebo,ft),[],{f'{m} (Semtech)':r for m,r in zip(mpns,rows_)},pol,gaps=SEMGAP+'cib_pF: Not in the table.\n'+NOSW)
add(UTC,'lcsc/C87880','QW-R201-002.H, 2016',utc('TO-92','EBC',1),'160 V 600 mA NPN high-voltage transistor in TO-92',"""L 2 ceo 160 cbo 180 ebo 6 ic 600
T 2 pd //.625 tj -55 150 | the sheet states no board
H 2 V5 1p:80// 10p*:80/160/400 50p:80//
S 2 10,1://.15 50,5://.2
B 2 10,1://1 50,5://1
F 2 10,10,100:100//300
C 2 ob 10://6
nf_dB|2|//8|1|IC 0.25 mA, VCE 5 V, RS 1 k ohm, 10 Hz to 15.7 kHz
I 2 cbo 120://50 ebo 4://50""",[G('hfe',3,1,5,'.',None,(('log!',.1,1e3),('log!',1,1e3)),label='DC Current Gain',strokes=.6),G('vces',3,3,10,'x .',50,(('log!',.1,1e3),('log!',.01,10)),label='Saturation Voltage',strokes=.6),
 G('ft',3,4,10,'.',None,(('log!',1,1e3),('log!',1,1e3)),label='Current Gain-Bandwidth Product',strokes=.6),G('cap',3,0,'1 MHz','cob_vs_vcb',None,(('log!',1,100),('linear!',0,10)),label='Collector Output Capacitance',x=1,strokes=.6)],'2N5551 (UTC)',gaps='theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncib_pF: The sheet gives none.\nvbe_on_vs_ic: Drawn (p. 3) as current against base voltage; not taken over.\n'+NOSW,notes=['Sold in the gain groups A (80 to 170), B (150 to 240) and C (200 to 400) at 10 mA.','The same sheet covers SOT-89 (0.5 W) and a TO-92 with leads E, C, B.'])
add('SPTECH','lcsc/C480153',SPT2+'C480153',SPT,'150 V 7 A NPN power transistor in TO-220',"""L 1 ceo 150 cbo 300 ebo 6 ic 7000 icm 10000 ib 4000
T 1 pw //75 jc //1.88 ja //70 tj -55 150
H 2 V5 1000*:60/70/120
S 2 5000,800://1
B 2 5000,500://1.2
ft_MHz|2|10/30/|1|IC 0.5 A, VCE 10 V; the sheet states no frequency
fall_time_ns|2|//400|1|IC 5 A, IB1 = -IB2 = 0.8 A
ices_mA|2|//.1|1|VCE 120 V, base shorted, TC 25 C
ices_250V_mA|2|//5|1|VCE 250 V, base shorted, TC 25 C
iebo_mA|2|//1|1|VEB 6 V, TC 25 C""",[],'BU406 (SPTECH)',gaps=SPGAP+'storage_time_ns: The table gives the fall time only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF: The sheet gives no capacitances.\n')
add('Haolin','lcsc/C237266','undated; copy of LCSC part page C237266',dict(name='TO-92 (Haolin)',body_mm=[4.55,3.5,4.5],pins=dict(zip('123','EBC')),loc='p. 1 pin list; p. 2 outline, middles of D (4.4-4.7), A (3.3-3.7) and E (4.3-4.7)',note='Through-hole; pitch 1.27.'),'160 V 600 mA NPN high-voltage transistor in TO-92',"""vceo_max_V|1|//160|1|collector to emitter, base open (breakdown voltage at IC 100 uA)
L 1 cbo 180 ic 600
vebo_max_V|1|//6|1|emitter to base (breakdown voltage at IE 100 uA)
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V5 1:80// 10*:80//250 50:50//
S 1 50,5://.5
B 1 50,5://1
F 1 10,5,30:80//
I 1 cbo 180://100 ebo 4://100""",[],'2N5551 (Haolin)',gaps=NOFIG+'theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW,notes=['Sold in the gain groups A (80 to 160), B (120 to 180) and C (150 to 250) at 10 mA.'])
add('SPTECH','lcsc/C2907743',SPT2+'C2907743',SPT,'400 V 12 A NPN high-voltage switching transistor in TO-220',"""L 1 ceo 400 ebo 9 ic 12000 icm 24000 ib 6000
vcev_max_V|1|//700|1|collector to emitter, base reverse biased
T 1 pw //100 jc //1.25 ja //62.5 tj -65 150
H 2 V5 5000*:8//40 8000:6//30
S 2 5000,1000://1 8000,1600://1.5 12000,3000://3
B 2 5000,1000://1.2 8000,1600://1.6
vce_sat_8A_100C_V|2|//2|1|IC 8 A, IB 1.6 A, TC 100 C
vbe_sat_8A_100C_V|2|//1.5|1|IC 8 A, IB 1.6 A, TC 100 C
ft_MHz|2|4//|1|IC 0.5 A, VCE 10 V; the sheet states no frequency
C 2 ob 10,.1:/180/
delay_time_ns|2|//100|1|VCC 125 V, IC 8 A, IB1 = IB2 = 1.6 A, resistive load
rise_time_ns|2|//1000|1|VCC 125 V, IC 8 A, IB1 = IB2 = 1.6 A, resistive load
storage_time_ns|2|//3000|1|VCC 125 V, IC 8 A, IB1 = IB2 = 1.6 A, resistive load
fall_time_ns|2|//700|1|VCC 125 V, IC 8 A, IB1 = IB2 = 1.6 A, resistive load
icbo_mA|2|//1|1|VCB 700 V, TC 25 C
iebo_mA|2|//1|1|VEB 9 V, TC 25 C""",[],'MJE13009 (SPTECH)',gaps=SPGAP+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncib_pF: The sheet gives none.\n')
add('OSEN','lcsc/C20607950','Rev 20.2.10',dict(name='TO-220AB (OSEN)',body_mm=[10.0,15.5,4.5],pins=dict(zip('123','BCE')),loc='p. 1 symbol with pin numbers, photograph and outline (6.5 tab and 9.0 body high)',note='Through-hole; pitch 2.54.'),'200 V 7 A NPN power transistor in TO-220',"""L 2 ceo 200 cbo 400 ebo 9 ic 7000 ib 4000
T 2 pw //60 jc //2.08 tj -55 150
H 3 V5 2000*:50//85
S 3 5000,1000://1
B 3 2000,400://1.5
F 3 500,10,1:10//
storage_time_ns|3|1//2.5|1000|IC 500 mA; the sheet names the test (UI9600) only
rise_time_ns|3|//1|1000|IC 500 mA; the sheet names the test (UI9600) only
fall_time_ns|3|//1|1000|IC 500 mA; the sheet names the test (UI9600) only
icbo_uA|3|//10|1|VCB 400 V, TC 25 C
iebo_uA|3|//10|1|VEB 9 V, TC 25 C""",[],'BU406 (OSEN)',gaps=NOFIG+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF: The sheet gives no capacitances.\n',notes=['The ratings of this sheet (200 V, 7 A, VEBO 9 V) differ from those of the BU406 of other makers.'])
SPTO3 = dict(name='TO-3 (SPTECH)',pins={'1':'B','2':'E','3':'C (case)'},loc='p. 1 pin list',note='Through-hole and screws. The outline drawing is a picture and is not taken over.')
CASEONLY = 'theta_ja_K_W: The sheet gives the resistance to the case only.\n'
add('SPTECH','lcsc/C480009',SPT2+'C480009',SPTO3,'450 V 15 A NPN high-voltage switching transistor in TO-3',"""L 1 ceo 450 ebo 7 ic 15000 icm 30000 ib 4000
vcex_max_V|1|//1000|1|collector to emitter, VBE -1.5 V
T 1 pw //175 jc //1 tj -65 200
H 2 V5 8000*:8//
S 2 8000,1600://1.5 12000,2400://5
B 2 8000,1600://1.6
vce_sat_8A_100C_V|2|//2|1|IC 8 A, IB 1.6 A, TC 100 C
vbe_sat_8A_100C_V|2|//1.6|1|IC 8 A, IB 1.6 A, TC 100 C
C 2 ob 10://350
iebo_mA|2|//.1|1|VEB 5 V, TC 25 C""",[],'BUX48A (SPTECH)',gaps=SPGAP+NOSW+CASEONLY+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncib_pF ft_MHz: The sheet gives none.\n')
add('SPTECH','lcsc/C2907849',SPT2+'C2907849',SPTO3,'60 V 10 A NPN power transistor in TO-3',"""L 1 ceo 60 cbo 100 ebo 7 ic 10000 ib 7000
T 1 pw //117 jc //1.52 tj -55 200
H 2 V4 4000*:20//70 10000:5//
S 2 4000,400://1.1 10000,3300://3
O 2 V4 4000://1.5
F 2 500,10,1:2//
iceo_mA|2|//.7|1|VCE 30 V, base open, 25 C
iebo_mA|2|//5|1|VEB 7 V, 25 C""",[],'MJ3055 (SPTECH)',gaps=SPGAP+NOSW+CASEONLY+'cob_pF cib_pF: The sheet gives no capacitances.\n')
add('SPTECH','lcsc/C2907842',SPT2+'C2907842',SPTO3,'60 V 15 A NPN power transistor in TO-3',"""L 1 ceo 60 cbo 100 ebo 7 ic 15000 ib 7000
T 1 pw //115 jc //1.52 tj -65 200
H 2 V4 4000*:20//70 10000:5//
hfe_4A_2V_ratio|2|10//70|1|IC 4 A, VCE 2 V
S 2 4000,400://1.1 10000,3300://3 15000,7000://5
O 2 V4 4000://1.8
F 2 1000,4,1:.8//
C 2 ob 10,1://600
iceo_mA|2|//.7|1|VCE 30 V, base open, 25 C
iebo_mA|2|//5|1|VEB 7 V, 25 C
delay_time_ns|2|//500|1|VCC 30 V, IC 4 A, IB1 = -IB2 = 0.4 A
rise_time_ns|2|//4000|1|VCC 30 V, IC 4 A, IB1 = -IB2 = 0.4 A
storage_time_ns|2|//3000|1|VCC 30 V, IC 4 A, IB1 = -IB2 = 0.4 A
fall_time_ns|2|//6000|1|VCC 30 V, IC 4 A, IB1 = -IB2 = 0.4 A""",[],'2N3055A (SPTECH)',gaps=SPGAP+CASEONLY+'cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C2907705',SPT2+'C2907705',SPT,'100 V 8 A PNP Darlington transistor in TO-220',"""L 1 ceo 100 cbo 100 ebo 5 ic 8000 icm 12000 ib 200
T 1 pw //60 jc //1.92 tj -65 150
H 2 V3 3000*:750//
S 2 3000,12://2
B 2 3000,12://2.5
icbo_uA|2|//.2|1000|VCB 100 V, TC 25 C
iceo_uA|2|//.5|1000|VCE 50 V, base open, TC 25 C
iebo_mA|2|//2|1|VEB 5 V, TC 25 C""",[],'BDX54C (SPTECH)','P',gaps=SPGAP+NOSW+CASEONLY+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncob_pF cib_pF ft_MHz: The sheet gives none.\n')
add('Minos','lcsc/C22389980','undated; copy of LCSC part page C22389980',dict(name='TO-247 (Minos)',pins={'1':'B','2':'C','3':'E'},loc='p. 1 pin list',note='Through-hole; the sheet has no outline.'),'100 V 10 A PNP Darlington transistor in TO-247',"""L 1 ceo 100 cbo 100 ebo 5 ic 10000 ib 500
T 1 pw //80 tj -55 150
H 1 V4 5000*:1000// 10000:500//
S 1 5000,10://2 10000,40://3
B 1 10000,40://3.5
O 1 V4 10000://3
delay_time_ns|1|/.15/|1000|VCC 30 V, IC 5 A, IB1 = IB2 = 20 mA
rise_time_ns|1|/.55/|1000|VCC 30 V, IC 5 A, IB1 = IB2 = 20 mA
storage_time_ns|1|/2.5/|1000|VCC 30 V, IC 5 A, IB1 = IB2 = 20 mA
fall_time_ns|1|/2.5/|1000|VCC 30 V, IC 5 A, IB1 = IB2 = 20 mA
iceo_mA|1|//2|1|VCE 50 V, base open, 25 C
icbo_mA|1|//1|1|VCB 100 V, 25 C
iebo_mA|1|//2|1|VEB 5 V, 25 C""",[],'TIP147 (Minos)','P',gaps=NOFIG+'theta_ja_K_W: The sheet gives a power rating at the case only.\ncob_pF cib_pF ft_MHz: The sheet gives none.\n')
add('SPTECH','lcsc/C18547825',SPT2+'C18547825',dict(name='TO-252 (SPTECH)',body_mm=[6.5,5.9,2.25],pins={'1':'B','2':'C (tab)','3':'E'},loc='p. 1 symbol and pin list; p. 3 outline, read from the picture (middles of A 6.40-6.60, D 5.70-6.10 and J 2.10-2.40)'),'80 V 8 A PNP power transistor in DPAK',"""L 1 ceo 80 ebo 5 ic 8000 icm 16000
T 1 pd //1.75 pc //20 jc //6.25 ja //71.4 tj -55 150 | the sheet states no board
H 2 V1 2000*:60// 4000:40//
S 2 8000,400://1
B 2 8000,800://1.5
F 2 500,10,20:/40/
C 2 ob 10,1:/130/
t_on_ns|2|/135/|1|delay and rise, IC 5 A, IB1 = IB2 = 0.5 A, resistive load
storage_time_ns|2|/500/|1|IC 5 A, IB1 = IB2 = 0.5 A, resistive load
fall_time_ns|2|/100/|1|IC 5 A, IB1 = IB2 = 0.5 A, resistive load
iebo_uA|2|//1|1|VEB 5 V, TC 25 C""",[],'MJD45H11 (SPTECH)','P',gaps=NOFIG+NOLAND+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncib_pF: The sheet gives none.\n',notes=['The same sheet covers the part in TO-251.'])
add('JSMSEMI','lcsc/C2931497','undated; copy of LCSC part page C2931497',dict(name='TO-92 (JSMSEMI)',body_mm=[4.55,3.5,4.5],pins=dict(zip('123','EBC')),loc='p. 1 outline and pin list',note='Through-hole; pitch 1.27.'),'25 V 500 mA NPN transistor in TO-92',"""vceo_max_V|1|//25|1|collector to emitter, base open (breakdown voltage at IC 1 mA)
vebo_max_V|1|//5|1|emitter to base (breakdown voltage at IE 100 uA)
L 1 cbo 40
ic_max_A|1|//.5|1|collector current (ICM)
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V1 50*:64//300 500:40//
S 1 500,50://.6
B 1 500,50://1.2
F 1 20,6,30:150//
I 1 cbo 40://100 ebo 5://100""",[G('hfe',2,1,1,'.',None,(('log!',1,1e4),('log!',1,1e3)),label='Figure 2'),G('vces',2,2,10,'x .',100,(('log!',1,1e4),('log!',.01,10)),label='Figure 3'),G('ft',2,3,6,'.',None,(('log!',1,1e4),('log!',1,1e3)),label='Figure 4')],'S9013 (JSMSEMI)',gaps='theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\ncob_vs_vcb: The sheet draws no capacitance.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW,notes=['Sold in the gain groups D (64 to 91), E (78 to 112), F (96 to 135), G (112 to 166), H (144 to 202) and I (190 to 300) at 50 mA.'])
S9013 = f"""L 1 ceo 25 cbo 40 ebo 5 ic 500
T 1 pd //.3 ja //416 tj {{tj}} | {AIR}
H {{p}} V1 50*:120//{{h}} 500:40//
S {{p}} 500,50://.6
B {{p}} 500,50://1.2
F {{p}} 20,6,30:150//
"""
add('Shikues','lcsc/C111269','REV.08',sot23('SOT-23 (Shikues)',[2.9,1.3,1.15],(.6,.8),2.02,1.9,'p. 3 pad drawing: pads 0.60 x 0.80, 1.90 apart, rows 2.02; same page: outline (middles of D and E, height maximum A); p. 1 pin list'),'25 V 500 mA NPN transistor in SOT-23',S9013.format(p=1,h=350,tj='- 150')+"""C 1 ob 10://5
I 1 cbo 40://100 ceo 20://100 ebo 5://100""",[],'S9013 (Shikues)',gaps=PICS+NOSW+'cib_pF: The sheet gives none.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\n',notes=[LHJ.format('L (120 to 200) and H (200 to 350) at 50 mA')])
add('High Diode','lcsc/C466627','undated; copy of LCSC part page C466627',sot23('SOT-23 (High Diode)',[2.9,1.425,1.4],(.6,.8),2.02,1.9,'p. 3 suggested pad layout: pads 0.6 x 0.8, 1.9 apart, rows 2.02; same page: outline (middles of D 2.70-3.10 and E 1.20-1.65, maximum of A); p. 1 drawing with the leads lettered B, E, C'),'25 V 500 mA NPN transistor in SOT-23',S9013.format(p=1,h=400,tj='- 150')+"""O 1 V1 10://.7
C 1 ob 6://8
icbo_uA|1|//.1|1|VCB 40 V
iceo_uA|1|//.1|1|VCE 20 V, base open
iebo_uA|1|//.1|1|VEB 5 V""",curves(2,'hfe@10 vces@100 vbes@10 vbeon@.6 cap',1,10,mv='vces',ends=dict(hfe=(loose(1,500),loose(10,1000)),vces=(loose(1,500),loose(10,500)),vbes=(loose(1,500),flat(0,1.2)),vbeon=(flat(0,1),loose(.1,100)),cap=(loose(.1,20),loose(1,100)))),'S9013 (High Diode)',gaps=NOSW+'cib_pF: Not in the table; the typical curve is in cib_vs_veb.\n',notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400) at 50 mA')])
add('ElecSuper','lcsc/C5249679','Rev-1.1',sot23('SOT-23 (ElecSuper)',[2.9,1.3,1.15],(.6,.8),2.02,1.9,'p. 4 pad drawing: pads 0.60 x 0.80, 1.90 apart, rows 2.02; same page: outline (middles of D and E, height maximum A); p. 1 pin list'),'25 V 500 mA NPN transistor in SOT-23',S9013.format(p=2,h=400,tj='- 150')+"""O 2 V1 10://.7
C 2 ob 6://8
I 2 cbo 40://100 ceo 20://100 ebo 5://100""",[],'S9013 (ElecSuper)',gaps=PICS+NOSW+'cib_pF: Not in the table; the sheet draws a typical curve as a picture (p. 3).\n',notes=[LHJ.format('L (120 to 200), H (200 to 350) and J (300 to 400) at 50 mA')])
add(BLUE,'lcsc/C305411','Rev.E, March 2016',br('TO-92','CBE',[4.6,4.5,3.6],'middles of A 4.4-4.8, B 4.3-4.7 and C 3.4-3.8'),'300 V 500 mA NPN high-voltage transistor in TO-92',"""L 2 ceo 300 cbo 300 ebo 6 ic 500
T 2 pd //.625 pc //1.5 tj -55 150 | the sheet states no board
H 2 V10 1:25// 10*:40// 30:40//
S 2 20,2://.5
B 2 20,2://.9
F 2 10,20,100:50//
C 2 ob 20,1://3
I 2 cbo 200://100 ebo 6://100""",[],'MPSA42 (Blue Rocket)',gaps=BRGAP+'cib_pF: The sheet gives none.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\n'+NOSW)
A92 = """L 1 ceo {v} cbo {v} ebo 5 ic 500
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V10 1%s:25// 10*%s:40// 30%s:25//
S 1 20%s,2://.5
B 1 20%s,2://.9
F 1 10,20,100:50//
C 1 ob 20,1://{c}
"""
THIN = 'hfe_vs_ic cob_vs_vcb: Drawn (p. 2) with lines as thin as those of the grid; not taken over.\n'
add(SEMT,'lcsc/C118558','16/06/2004',ST92,'{v} V 500 mA PNP high-voltage transistor in TO-92',A92.replace('%s','')+"""icbo_uA|1|//.25|1|VCB {cb} V
iebo_uA|1|//.1|1|VEB 3 V""",[],{'MPSA92 (Semtech)':dict(v=300,c=6,cb=200),'MPSA93 (Semtech)':dict(v=200,c=8,cb=160)},'P',gaps=SEMGAP.replace(PICS,'')+NOSW+THIN+'cib_pF: Not in the table; the sheet draws a typical curve (p. 2).\nvce_sat_vs_ic vbe_on_vs_ic: The sheet has no such figure.\n')
add('KEC','lcsc/C112896','Revision No 3, 1999-11-30',dict(name='TO-92 (KEC)',body_mm=[4.7,3.7,4.8],pins=dict(zip('123','EBC')),loc='p. 1 pin list and outline (maxima of A, C and B)',note='Through-hole; pitch 1.27.'),'{v} V 500 mA PNP high-voltage transistor in TO-92',A92.replace('%s','p')+"""icbo_uA|1|//.25|1|VCB {cb} V
iebo_uA|1|//.1|1|VEB 3 V""",[G('hfe',2,0,10,'125 . -55',2,(('log!',1,100),('log!',10,300)),label='hFE - IC'),G('cap',2,2,'','',None,(('log!',.1,1000),('log!',1,100)),label='Cob - VR'),G('vbes',2,4,10,'. x',10,(('log!',1,100),('linear!',0,1)),label='VBE(sat), VCE(sat) - IC'),G('vces',2,4,10,'x .',10,(('log!',1,100),('linear!',0,1)),label='VBE(sat), VCE(sat) - IC')],{'MPSA92 (KEC)':dict(v=300,c=6,cb=300),'MPSA93 (KEC)':dict(v=200,c=8,cb=150)},'P',gaps='theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\ncib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n'+NOSW)
add('EIC','lcsc/C2978815','Rev. 07, 2007-11-05',dict(name='TO-92 (EIC)',pins=dict(zip('123','EBC')),loc='p. 1 pin list',note='Through-hole; the sheet has no dimensioned outline.'),'300 V 500 mA NPN high-voltage transistor in TO-92',"""L 1 ceo 300 cbo 300 ebo 6 ic 500
T 1 pd //.625 tj -55 150 | the sheet states no board
H 1 V10 1:25// 10*:40// 30:40//
S 1 20,2://.5
B 1 20,2://.9
F 1 10,20,100:50//
C 1 ob 20,1://3
icbo_uA|1|//.1|1|VCB 200 V
iebo_uA|1|//.1|1|VEB 6 V""",[],'MPSA42 (EIC)',gaps='theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\n'+NOSW+THIN+'cib_pF: Not in the table; the sheet draws a typical curve (p. 2).\nvce_sat_vs_ic vbe_on_vs_ic: Drawn (p. 2) with nine curves in one frame; not taken over.\n')
TO92P = {**TO92E,'lands_mm':[[1,-1.27,0,.8,.7],[2,0,0,.8,.7],[3,1.27,0,.8,.7]],'loc':'p. 1 pin drawing; p. 3 outline, middles of D (4.3-4.7), A (3.3-3.7) and E (4.3-4.7); p. 3 suggested pad layout: 0.8 x 0.7 at 1.27'}
cj('C28408','E, Jan 2015',TO92P,'305 V 200 mA NPN high-voltage transistor in TO-92',f"""L 1 ceo 305 cbo 310 ebo 5 ic 200 icm 500
T 1 pd //.625 ja //200 jc //83.3 tj -55 150 | {AIR}
H 1 V10 1:60// 10*:80//250 30:75//
S 1 20,2://.2
B 1 20,2://.9
F 1 10,20,30:50//
icbo_uA|1|//.25|1|VCB 200 V
iebo_uA|1|//.1|1|VEB 5 V""",'A42 (JSCJ)',figs=curves(2,'hfe@3 vces@100 vbes@1 cap ft',dict(hfe=10,ft=20),ends=dict(vces=(loose(.1,500),loose(.01,10)),vbes=(loose(.1,1000),loose(.01,100)),cap=(loose(.1,20),loose(1,100)),ft=(loose(.1,100),loose(10,300)))),gaps=NOSW+CAPFIG+'vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n',notes=['Sold in gain groups A (80 to 100), B (100 to 200) and C (200 to 250) at 10 mA.','The sheet prints the thermal resistances in C/mW; 200 C/W is what its 625 mW and 150 C ask for.'])
def cjdar(code,mpn,table,more,top=1e5,ft=300):
    ax = ('log!',1,500)
    cj(code,'Rev. 2.0',{**TO92P,'loc':TO92P['loc'].replace('p. 3','p. 4')},'30 V 500 mA NPN Darlington transistor in TO-92',table,mpn,gaps=NOSW+CAPFIG+more,figs=[
        G('hfe',3,1,5,'100 .',10,(ax,('log!',1e3,top)),label='hFE - IC'),G('vces',3,2,1000,'. 100',10,(ax,('linear!',.4,1)),label='VCEsat - IC'),G('vbes',3,3,1000,'. 100',10,(ax,('linear!',.5,2)),label='VBEsat - IC'),
        *curves(3,'- - - vbeon@1.2 cap ft',5,1000,ends=dict(vbeon=(flat(0,2),loose(1,500)),cap=(loose(.1,20),loose(1,20)),ft=(loose(3,100),loose(10,ft))))])
cjdar('C2992029','MPSA13 (JSCJ)',f"""L 1 ceo 30 cbo 30 ebo 10 ic 500
T 1 pd //.625 ja //200 | {AIR}
H 2 V5 10p:5000// 100p*:10000//
S 2 100p,.1://1.5
O 2 V5 100p://2
F 2 10,5,100:125//""",'tj_max_C: Printed on p. 1 in a damaged font that cannot be checked against the text; not taken over.\n')
cj('C28407','F, May 2015',TO92P,'305 V 200 mA PNP high-voltage transistor in TO-92',f"""L 1 ceo 305 cbo 310 ebo 5 ic 200 icm 500
T 1 pd //.625 ja //200 jc //83.3 tj -55 150 | {AIR}
H 1 V10 1:60// 10*:80//250 80:60//
S 1 20,2://.2
B 1 20,2://.9
F 1 10,20,30:50//
icbo_uA|1|//.25|1|VCB 200 V
iebo_uA|1|//.1|1|VEB 5 V""",'A92 (JSCJ)','P',figs=curves(2,'hfe@3 vces@1 vbes@1 vbeon@600 ft cap',dict(hfe=10,ft=20),mv='vces vbes vbeon',ends=dict(hfe=(loose(.1,300),loose(10,1000)),vces=(loose(.1,50),loose(10,500)),vbes=(loose(.1,100),flat(300,900)),vbeon=(flat(0,1200),loose(.1,100)),cap=(loose(.1,20),loose(1,100)),ft=(loose(.1,100),loose(10,300)))),gaps=NOSW+CAPFIG+VBEFIG,notes=['Sold in gain groups A (80 to 100), B (100 to 200) and C (200 to 250) at 10 mA.','The sheet prints the thermal resistances in C/mW; 200 C/W is what its 625 mW and 150 C ask for.'])
cj('C180418','E, Aug 2017',{**TO92P,'pins':dict(zip('123','CBE'))},'{v} V 100 mA PNP transistor in TO-92',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 100
T 1 pd //.625 ja //200 tj -55 150 | {AIR}
H 2 V5 2*:120//800
S 2 10,.5://.3 100,5://.65
B 2 10,.5://.8 100,5://1
O 2 V5 2*:.55//.7 10://.82
F 2 10,5,100:/150/
C 2 ob 10://6
icbo_uA|2|//.1|1|VCB {{vcb}} V
iceo_uA|2|//.1|1|VCE {{vce}} V, base open
iebo_uA|2|//.1|1|VEB 5 V""",{'BC556 (JSCJ)':dict(v=65,cb=80,vcb=70,vce=60),'BC557 (JSCJ)':dict(v=45,cb=50,vcb=45,vce=40),'BC558 (JSCJ)':dict(v=30,cb=30,vcb=25,vce=25)},'P',gaps=NOSW+NOFIG+'cib_pF: The sheet gives none.\n',notes=['Sold in gain groups A (120 to 220), B (180 to 460) and C (420 to 800) at 2 mA; the limits here are those of the whole type.'])
add('Minos','lcsc/C2920868','undated; copy of LCSC part page C2920868',dict(name='TO-220F (Minos)',body_mm=[10.0,15.8,4.55],pins=dict(zip('123','BCE')),loc='p. 1 drawing with the leads lettered B, C, E; p. 3 outline (middles of E 9.80-10.2, H 15.6-16.0 and A 4.35-4.75)',note='Through-hole; pitch 2.5.'),'230 V 1 A NPN audio driver transistor in TO-220F',"""L 1 ceo 230 cbo 230 ebo 5 ic 1000 ib 200
T 1 pw //50 jc /3/ tj -55 150
H 2 V5 100*:100//300
S 2 500,50://.5
B 2 500,50://1.4
O 2 V5 500://1.5
ft_MHz|2|/40/|1|IC 100 mA, VCE 10 V; the sheet states no frequency
icbo_uA|2|//1|1|VCB 230 V
iebo_uA|2|//1|1|VEB 5 V""",[],'2SC4793 (Minos)',gaps=NOFIG+CASEONLY+'cob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW)
for code,mpn,pol in (('C20607869','2SC4793 (OSEN)','N'),('C20607867','2SA1837 (OSEN)','P')):
    add('OSEN','lcsc/'+code,'Rev 21.2.10',dict(name='TO-220F (OSEN)',body_mm=[10.2,15.5,4.57],pins=dict(zip('123','BCE')),loc='p. 1 symbol with pin numbers and outline',note='Through-hole; pitch 2.54.'),'230 V 1 A '+dict(N='NPN',P='PNP')[pol]+' audio driver transistor in TO-220F',"""L 2 ceo 230 cbo 230 ebo 5 ic 1000 ib 100
T 2 pw //20 tj - 150
H 3 V5 1000*:100//320
S 3 5000,500://1.4
ft_MHz|3|100//|1|IC 0.1 A, VCE 10 V; the sheet states no frequency
iebo_uA|3|//1|1|VEB 5 V""",[],mpn,pol,gaps=NOFIG+'theta_ja_K_W: The sheet gives a power rating at the case only.\nvbe_on_V: The sheet gives no base voltage.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW,notes=['One sheet covers the NPN 2SC4793 and the PNP 2SA1837 with the same figures.','The saturation voltage is stated at 5 A, above the 1 A rating; as printed.'])
add('ISC','lcsc/C5128636','undated; copy of LCSC part page C5128636',dict(name='TO-220F (ISC)',body_mm=[10.05,15.0,4.5],pins=dict(zip('123','BCE')),loc='p. 1 pin list; same page: outline, read from the picture (middles of B 10.00-10.10, A 14.95-15.05 and C 4.40-4.60)',note='Through-hole; pitch 2.55.'),'230 V 1 A PNP audio driver transistor in TO-220F',"""L 1 ceo 230 cbo 230 ebo 5 ic 1000 ib 100
T 1 pd //2 pc //20 tj -55 150 | the sheet states no board
H 2 V5 100*:100//320
S 2 500,50://1.5
O 2 V5 500://1
ft_MHz|2|/70/|1|IC 100 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10,1:/30/
icbo_uA|2|//1|1|VCB 230 V
iebo_uA|2|//1|1|VEB 5 V""",[],'2SA1837 (ISC)','P',gaps=NOFIG+'theta_ja_K_W: The sheet gives power ratings only.\ncib_pF: The sheet gives none.\n'+NOSW)
add(BLUE,'lcsc/C358529','Rev.F, March 2016',br('TO-220F','BCE',[10.0,15.0,4.5],'middles of A 9.7-10.3, B 14.7-15.3 and C 4.3-4.7'),'230 V 1 A PNP audio driver transistor in TO-220F',"""L 2 ceo 230 cbo 230 ebo 5 ic 1000 ib 100
T 2 pd //2 pc //20 tj -55 150 | the sheet states no board
H 2 V5 100*:100//320
S 2 500,50://1.5
O 2 V5 500://1
ft_MHz|2|/70/|1|IC 100 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10,1:/30/
icbo_uA|2|//1|1|VCB 230 V
iebo_uA|2|//1|1|VEB 5 V""",[],'3CA1837 (Blue Rocket)','P',gaps=BRGAP+'cib_pF: The sheet gives none.\n'+NOSW)
cj('C45991','D, Oct 2014',dict(name='TO-126 (JSCJ)',body_mm=[7.6,10.8,2.7],pins=dict(zip('123','ECB')),loc='p. 1 pin list; p. 3 outline (middles of D 7.4-7.8, E 10.6-11.0 and A 2.5-2.9)',note='Through-hole; pitch 2.29.'),'{v} V 2 A NPN power transistor in TO-126',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 2000
T 1 pd //1.25 pc //25 ja //100 jc //5 tj -55 150 | {AIR}
H 1 V2 150*:40// 1000:25//
S 1 1000,100://.6
F 1 250,10,10:3//
icbo_uA|1|//100|1|VCB {{cb}} V
iebo_mA|1|//1|1|VEB 5 V""",{'BD233 (JSCJ)':dict(v=45,cb=45),'BD235 (JSCJ)':dict(v=60,cb=60),'BD237 (JSCJ)':dict(v=80,cb=100)},figs=amp(curves(2,'hfe@.05 vbes@.01 vces@1 vbeon@600',2,10,mv='vbes vces vbeon',ends=dict(hfe=(loose(.01,2),flat(0,300)),vbes=(loose(1e-4,2),flat(0,1000)),vces=(loose(1e-4,2),flat(0,300)),vbeon=(flat(200,1000),loose(1e-4,2))))),gaps=NOSW+'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\ncob_pF cib_pF: The sheet gives no capacitances.\ncob_vs_vcb: The sheet draws no capacitance.\n')
for pol,mpns in (('N',('BD433','BD435','BD437')),('P',('BD434','BD436','BD438'))):
    add('STMicroelectronics','lcsc/C10636','June 1997',dict(name='TO-126 (ST SOT-32)',body_mm=[7.6,10.65,2.55],pins={'1':'B','2':'C','3':'E'},loc='p. 1 internal schematic with pin numbers; p. 3 outline (middles of A 7.4-7.8, B 10.5-10.8 and C 2.4-2.7)',note='Through-hole; pitch 2.2.'),'{v} V 4 A '+dict(N='NPN',P='PNP')[pol]+' power transistor in TO-126',"""L 1 ceo {v} cbo {v} ces {v} ebo 5 ic 4000 icm 7000 ib 1000
T 1 pw //36 tj - 150
T 2 jc //3.5 ja //100
H 2 V1 10@5p:{a} 500p*:85/140/ 2000p:{b}//
S 2 2000p,200:{s}
O 2 V1 10@5p:/.58/ 2000p*://{o}
ft_MHz|2|3//|1|IC 250 mA, VCE 1 V; the sheet states no frequency
icbo_uA|2|//100|1|VCB {v} V, Tcase 25 C
ices_uA|2|//100|1|VCE {v} V, base shorted, Tcase 25 C
iebo_mA|2|//1|1|VEB 5 V, Tcase 25 C""",[],{m+' (ST)':dict(v=v,a=a,b=b,s=s,o=o) for m,(v,a,b,s,o) in zip(mpns,((22,'40/130/',50,'/.2/.5',1.1),(32,'40/130/',50,'/.2/.5',1.1),(45,'30/130/',40,'/.2/.6',1.2)))},pol,gaps=NOFIG+'cob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW)
cj('C44525','C, Oct 2014',dict(name='TO-126 (JSCJ)',body_mm=[7.6,10.8,2.7],pins=dict(zip('123','ECB')),loc='p. 1 pin list; p. 3 outline (middles of D 7.4-7.8, E 10.6-11.0 and A 2.5-2.9)',note='Through-hole; pitch 2.29.'),'{v} V 2 A PNP power transistor in TO-126',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 2000
T 1 pd //1.25 tj -55 150 | {AIR}
H 1 V2 150*:40// 1000:25//
S 1 1000,100://.6
F 1 250,10,10:3//
icbo_uA|1|//100|1|VCB {{cb}} V
iebo_mA|1|//1|1|VEB 5 V""",{'BD234 (JSCJ)':dict(v=45,cb=45),'BD236 (JSCJ)':dict(v=60,cb=60),'BD238 (JSCJ)':dict(v=80,cb=100)},'P',figs=amp(curves(2,'hfe@.05 vbes@.01 vces@1 vbeon@600',2,10,mv='vbes vces vbeon',ends=dict(hfe=(loose(.01,2),flat(0,300)),vbes=(loose(1e-3,2),flat(200,1200)),vces=(loose(1e-3,2),flat(0,300)),vbeon=(flat(200,1000),loose(1e-4,2))))),gaps=NOSW+'theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\ncob_pF cib_pF: The sheet gives no capacitances.\ncob_vs_vcb: The sheet draws no capacitance.\n')
ST10A = ('log!',.01,10)
add('STMicroelectronics','lcsc/C2842351','Doc ID 4189 Rev 3, June 2009',st32(7,'p. 1 internal schematic with pin numbers'),'{v} V 2 A NPN power transistor in TO-126',"""L 2 ceo {v} cbo {cb} ebo 5 ic 2000 icm 6000
vcer_max_V|2|//{cb}|1|collector to emitter, 1 k ohm base to emitter
T 2 pw //25 tj - 150
H 3 V2 150p*:40// 1000p:25//
S 3 1000p,100://.6
O 3 V2 1000p://1.3
iebo_mA|3|//1|1|VEB 5 V, Tcase 25 C""",[G('hfe',4,0,2,'150 . -40',.1,(ST10A,('log!',1,100)),label='Figure 4',x=1,strokes=.4),G('vces',4,2,10,'150 .',1,(ST10A,('log!',.01,10)),label='Figure 6',x=1,strokes=.4),G('vbes',4,3,10,'-40 . 150',.1,(ST10A,('linear!',.2,1.6)),label='Figure 7',x=1,strokes=.4),G('vbeon',4,4,4,'-40 . 150',.1,(ST10A,('linear!',.2,1.6)),label='Figure 8',x=1,strokes=.4)],{'BD235 (ST)':dict(v=60,cb=60),'BD237 (ST)':dict(v=80,cb=100)},gaps='theta_ja_K_W: The sheet gives a power rating at the case only.\nft_MHz: The sheet gives none.\ncob_pF cib_pF: The sheet gives no capacitances.\ncob_vs_vcb: The sheet draws no capacitance.\nstorage_time_ns fall_time_ns: Not in the table; drawn only, as typical times over the collector current in Figures 9 and 10 (p. 4 and 5); not taken over.\n')
J126L = lambda pins:dict(name='TO-126 (JSCJ)',pins=dict(zip('123',pins)),loc='p. 1 pin list',note='Through-hole; the sheet has no dimensioned outline.')
cj('C16056','A, Jun 2011',J126L('ECB'),'{v} V 1.5 A PNP transistor in TO-126',f"""L 1 ceo {{v}} cbo 180 ebo 5 ic 1500
T 1 pd //1 tj -55 150 | {AIR}
H 1 V5 150*:60//{{h}} 500:30//
S 1 500,50://1
O 1 V5 150://1.5
ft_MHz|1|/140/|1|IC 150 mA, VCE 5 V; the sheet states no frequency
C 1 ob 10:/27/
icbo_uA|1|//10|1|VCB 160 V
iebo_uA|1|//10|1|VEB 4 V""",{'2SB649 (JSCJ)':dict(v=120,h=320,notes=['Sold in gain groups B (60 to 120), C (100 to 200) and D (160 to 320) at 150 mA.']),'2SB649A (JSCJ)':dict(v=160,h=200,notes=['Sold in gain groups B (60 to 120) and C (100 to 200) at 150 mA.'])},'P',gaps=NOFIG+NOSW+'theta_ja_K_W: The sheet gives a power rating only.\ncib_pF: The sheet gives none.\n')
cj('C9658','C, Nov 2014',dict(name='TO-126C (JSCJ)',body_mm=[8.0,11.0,3.2],pins=dict(zip('123','ECB')),loc='p. 1 pin list; p. 2 outline (middles of D, E and A)',note='Through-hole; pitch 2.28.'),'{v} V 1.5 A NPN transistor in TO-126C',f"""L 1 ceo {{v}} cbo 180 ebo 5 ic 1500
T 1 pd //1 tj -55 150 | {AIR}
H 1 V5 150*:60//{{h}} 500:30//
S 1 500,50://1
O 1 V5 150://1.5
ft_MHz|1|/140/|1|IC 150 mA, VCE 5 V; the sheet states no frequency
C 1 ob 10:/14/
icbo_uA|1|//10|1|VCB 160 V
iebo_uA|1|//10|1|VEB 4 V""",{'2SD669 (JSCJ)':dict(v=120,h=320,notes=['Sold in gain groups B (60 to 120), C (100 to 200) and D (160 to 320) at 150 mA.']),'2SD669A (JSCJ)':dict(v=160,h=200,notes=['Sold in gain groups B (60 to 120) and C (100 to 200) at 150 mA.'])},gaps=NOFIG+NOSW+'theta_ja_K_W: The sheet gives a power rating only.\ncib_pF: The sheet gives none.\n')
for code,rev,mpn,pol,pg,therm,vcesat,ton,cond,figs,also in (
    ('C5310379','QW-R204-022.E, 2022','2SB1151','P',3,'pd //1.3','/.14/.3','/.15/1 /.78/2.5 /.18/1','the sheet states no conditions',(5,0,4,5),'The same sheet covers SOT-223 (1 W), TO-220 (2 W) and TO-252 (1.3 W).'),
    ('C99957','QW-R204-015.E, 2014','2SD1691','N',2,'pw //20','/.1/.3','/.2/1 /1.1/2.5 /.2/1','VCC 10 V, IB1 = -IB2 = 0.2 A, RL 5 ohm',(3,0,3,5),'The same sheet covers TO-220F1 (23 W), TO-220 (54 W), TO-251 and TO-252 (36 W) and TO-126C (20 W).')):
    a,b,c = ton.split()
    pp,pi,hp,hi = figs
    add(UTC,'lcsc/'+code,rev,utc('TO-126','ECB',1),f"60 V 5 A {dict(N='NPN',P='PNP')[pol]} power transistor in TO-126",f"""L {pg} ceo 60 cbo 60 ebo 7 ic 5000 icm 8000 ib 1000
T {pg} {therm} tj {'-' if pol=='P' else '-55'} 150{' | the sheet states no board' if pol=='P' else ''}
H {pg} V1 100:60// 2000*:160//400 5000@2:50//
S {pg} 2000,200:{vcesat}
B {pg} 2000,200:/.9/1.2
on_time_ns|{pg}|{a}|1000|{cond}
storage_time_ns|{pg}|{b}|1000|{cond}
fall_time_ns|{pg}|{c}|1000|{cond}
icbo_uA|{pg}|//10|1|VCB 50 V
iebo_uA|{pg}|//10|1|VEB 7 V""",[G('vbes',pp,pi,10,'. x',1,(ST10A,ST10A),label='Saturation Voltage',x=1),G('vces',pp,pi,10,'x .',1,(ST10A,ST10A),label='Saturation Voltage',x=1),*([G('hfe',hp,hi,1,'x .',5,(ST10A,('log!',1,1e3)),label='DC Current Gain',x=1)] if pol=='P' else [])],mpn+' (UTC)',pol,gaps='theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\ncob_vs_vcb: The sheet draws no capacitance.\n'+('' if pol=='P' else 'hfe_vs_ic: Drawn (p. 3) for 1 V and 2 V as one line that divides; not taken over.\n'),notes=['Sold in the gain groups O (160 to 320) and Y (200 to 400) at 2 A.',also])
MA3,V12 = ('log!',1,1000),('linear!',0,1.2)
for code,rev,mpn,pol,rows,figs,cap in (
    ('C87884','QW-R204-006.J, 2015','2SB649','P',"""T 3 pd //1 jc //6.25 tj - 150 | the sheet states no board
C 3 ob 10:/27/""",[G('vces',4,3,10,'75 . -25',500,(MA3,V12),label='Collector to Emitter Saturation'),G('vbes',4,4,10,'-25 . 75',30,(MA3,V12),label='Base to Emitter Saturation')],NOSW),
    ('C171543','QW-R204-005.R, 2015','2SD669','N',"""T 3 pd //1.3 jc //6.25 tj - 150 | the sheet states no board
B 4 600p,50://1.2
C 4 ob 10:/14/
rise_time_ns|4|/.5/|1000|VCC 50 V, IC 500 mA, IB1 = IB2 = 10 mA
storage_time_ns|4|/1.5/|1000|VCC 50 V, IC 500 mA, IB1 = IB2 = 10 mA
fall_time_ns|4|/.7/|1000|VCC 50 V, IC 500 mA, IB1 = IB2 = 10 mA""",[G('vces',5,1,10,'75 . -20',500,(MA3,V12),label='Collector to Emitter Saturation'),G('vbes',5,2,10,'-20 . 75',30,(MA3,V12),label='Base to Emitter Saturation')],'')):
    q = 4 if pol=='N' else 3
    add(UTC,'lcsc/'+code,rev,utc('TO-126','ECB',1),f"{{v}} V 1.5 A {dict(N='NPN',P='PNP')[pol]} transistor in TO-126",f"""L 3 ceo {{v}} cbo 180 ebo 5 ic 1500 icm 3000{' ib 500' if pol=='N' else ''}
{rows}
H {q} V5 150p*:60//{{h}} 500p:30//
S {q} 600p,50://1
O {q} V5 150p://1.5
ft_MHz|{q}|/140/|1|IC 150 mA, VCE 5 V; the sheet states no frequency
icbo_uA|{q}|//10|1|VCB 160 V""",figs,{mpn+' (UTC)':dict(v=120,h=320),**({mpn+'A (UTC)':dict(v=160,h=200)} if pol=='P' else {mpn+'A (UTC)':dict(v=160,h=320)})},pol,gaps=cap+'theta_ja_K_W: The sheet gives a power rating and the resistance to the case.\ncib_pF: The sheet gives none.\nhfe_vs_ic: Drawn (p. '+str(q+1 if pol=='P' else 5)+') on a current axis that ends between marks at about 3 A; not taken over.\ncob_vs_vcb: Drawn (p. 5) as one straight line; not taken over.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n',notes=['Sold in gain groups between 60 and 320 (B 60 to 120, C 100 to 200, D 160 to 320) at 150 mA.'] if pol=='N' else ['Sold in the gain groups B (60 to 120), C (100 to 200) and D (160 to 320) at 150 mA; the A type in B and C.'])
STDPAK = lambda page:dict(name='TO-252 (ST DPAK)',body_mm=[6.5,6.1,2.3],pins={'1':'B','2':'C (tab)','3':'E'},loc=f'p. 1 internal schematic with pin numbers; p. {page} outline (middles of E 6.40-6.60, D 6.00-6.20 and A 2.20-2.40)')
ST13 = """H {q} V2 500p*:8//{g} 1000p:5//25
S {q} 500p,100://.5 1000p,250://1 1500p,500://{s}
B {q} 500p,100://1 1000p,250://1.2
rise_time_ns|{q}|//1|1000|VCC 125 V, IC 1 A, IB1 = -IB2 = 0.2 A, 25 us pulses
storage_time_ns|{q}|//4|1000|VCC 125 V, IC 1 A, IB1 = -IB2 = 0.2 A, 25 us pulses
fall_time_ns|{q}|//.7|1000|VCC 125 V, IC 1 A, IB1 = -IB2 = 0.2 A, 25 us pulses
storage_time_inductive_ns|{q}|/.8/|1000|IC 1 A, IB1 0.2 A, VBE -5 V, 50 mH, clamped at 300 V
vebo_max_V|2|//9|1|the sheet rates the breakdown voltage itself, 9 V at least at IE 10 mA"""
STG = 'ft_MHz cob_pF cib_pF: The sheet gives none.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\ncob_vs_vcb: The sheet draws no capacitance.\n'
STX = ('log!',.1,10)
add('STMicroelectronics','lcsc/C222167','September 2001',STDPAK(7),'400 V 1.5 A NPN high-voltage switching transistor in DPAK',"""L 1 ceo 400 ces 700 ic 1500 icm 3000 ib 750
T 1 pw //20 tj - 150
T 2 jc //6.25 ja //100
ices_mA|2|//1|1|VCE 700 V, VBE -1.5 V, 25 C
"""+ST13.format(q=2,g=35,s=3),[G('hfe',3,2,5,'125 .',.03,(ST10A,('linear!',0,50)),label='DC Current Gain',x=1),G('vces',3,4,5,'125 .',.5,(STX,('log!',.01,10)),label='Collector Emitter Saturation Voltage',x=1),G('vbes',3,5,5,'. 125',.5,(STX,('linear!',.7,1.3)),label='Base Emitter Saturation Voltage',x=1)],'STD13003 (ST)',gaps=STG,notes=['Sold in the gain groups A (8 to 20) and B (15 to 35) at 0.5 A; the limits here span both.','The sheet says the leads run the other way round than in other DPAKs of this type.'])
add('STMicroelectronics','lcsc/C412184','DocID13533 Rev 5, June 2013',dict(name='TO-126 (ST SOT-32)',body_mm=[7.6,10.78,2.65],pins={'1':'E','2':'C','3':'B'},loc='p. 1 internal schematic with pin numbers; p. 8 outline (middles of E 7.4-7.8, D 10.5-11.05 and A 2.4-2.9)',note='Through-hole; pitch 2.29.'),'400 V 1.5 A NPN high-voltage switching transistor in TO-126',"""L 2 ceo 400 ces 700 ic 1500 icm 3000 ib 750
T 2 pw //40 jc //3.1 tj -40 150
ices_mA|3|//1|1|VCE 700 V, base shorted, 25 C
"""+ST13.format(q=3,g=20,s=1.5).replace('vebo_max_V|2','vebo_max_V|3'),[G('hfe',4,5,5,'125 .',.03,(ST10A,('log!',1,100)),label='Figure 7',x=1),G('vces',5,0,5,'125 .',.5,(ST10A,('log!',.01,10)),label='Figure 8',x=1),G('vbes',5,1,5,'. 125',.5,(ST10A,('linear!',.5,1.3)),label='Figure 9',x=1)],'ST13003 (ST)',gaps=STG+'theta_ja_K_W: The sheet gives a power rating at the case only.\n')
for m,p in (('MJD340','N'),('MJD350','P')):
    add('STMicroelectronics','lcsc/C67350','September 2003',STDPAK(4),'300 V 500 mA '+dict(N='NPN',P='PNP')[p]+' high-voltage transistor in DPAK',"""L 1 ceo 300 cbo 300 ebo 3 ic 500 icm 750
T 1 pw //15 tj - 150
T 2 jc //8.33 ja //100
H 2 V10 50p*:30//240
icbo_mA|2|//.1|1|VCB 300 V
iebo_mA|2|//.1|1|VEB 3 V""",[],m+' (ST)',p,gaps='vce_sat_V vce_sat_at_A vce_sat_beta_ratio: Not in the table; drawn on p. 3 only.\nvbe_on_V ft_MHz cob_pF cib_pF: The sheet gives none.\n'+NOSW+'hfe_vs_ic vce_sat_vs_ic: Drawn (p. 3) as filled outlines from a scan; not taken over.\nvbe_on_vs_ic cob_vs_vcb: The sheet draws none.\n')
add('SPTECH','lcsc/C2907936',SPT2+'C2907936',SPTO3,'400 V 15 A NPN Darlington transistor in TO-3',"""L 1 ceo 400 cbo 500 ebo 5 ic 15000 icm 30000 ib 1000
T 1 pw //180 jc //.97 tj - 150
H 2 V10 5000*:300//
S 2 8000,100://1.6 10000,250://1.8 12000,300://2
B 2 8000,100://2.2 10000,250://2.5 12000,300://2.7
ices_mA|2|//.1|1|VCE 500 V, base shorted, 25 C
iebo_mA|2|//20|1|VEB 5 V, 25 C""",[],'BU941 (SPTECH)',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n',notes=['A diode from emitter to collector: 2.5 V at 10 A at most (p. 2).'])
add('SPTECH','lcsc/C2907603',SPT2+'C2907603',SPT,'450 V 5 A NPN high-voltage switching transistor in TO-220',"""L 1 ceo 450 cbo 1000 ebo 7 ic 5000 icm 10000 ib 2000
T 1 pw //100 jc //1.25 tj - 150
H 2 V5 5:10//35 500*:10//35
S 2 2500,500://1.5
B 2 2500,500://1.3
on_time_ns|2|//1|1000|IC 2.5 A, IB1 = -IB2 = 0.5 A, resistive load
storage_time_ns|2|//4|1000|IC 2.5 A, IB1 = -IB2 = 0.5 A, resistive load
fall_time_ns|2|//.8|1000|IC 2.5 A, IB1 = -IB2 = 0.5 A, resistive load
ices_mA|2|//1|1|VCE at its rating, base shorted, 25 C""",[],'BUT11A (SPTECH)',gaps=SPGAP+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n')
add('HXY','lcsc/C22396423',SPT2+'C22396423',HX252('p. 1 pin list'),'480 V 1.5 A NPN high-voltage transistor in DPAK',f"""L 1 ceo 480 cbo 700 ebo 9 ic 1500
T 1 pd //1.25 tj -55 150 | {AIR}
H 1 V5 500:20//30 1500:5//
S 1 500,200://.5
B 1 500,200://1.2
ft_MHz|1|5//|1|IC 100 mA, VCE 10 V, 1 MHz
fall_time_ns|1|//.5|1000|VCC 100 V, IC 1 A, IB1 = -IB2 = 0.2 A
storage_time_ns|1|1.5//3.5|1000|IC 250 mA; the sheet states no base currents
icbo_mA|1|//.5|1|VCB 700 V
iceo_mA|1|//.5|1|VCE 400 V, base open
iebo_mA|1|//.5|1|VEB 7 V""",curves(2,'hfe@3 vbes@1 vces@500 vbeon@600',5,4,mv='vbes vces vbeon',ends=dict(hfe=(loose(1,1500),loose(1,100)),vbes=(loose(.1,1500),flat(200,1200)),vces=(loose(1,1500),loose(10,1000)),vbeon=(flat(0,1000),loose(.1,1500)))),'13003 (HXY)',gaps='theta_ja_K_W: The sheet gives a power rating only.\nvbe_on_V: The table gives it at 2 A, above the 1.5 A rating; the typical curve is in vbe_on_vs_ic.\ncob_pF cib_pF: The sheet gives none.\ncob_vs_vcb: The sheet draws no capacitance.\n')
BR252 = dict(name='TO-252 (Blue Rocket)',body_mm=[6.6,6.1,2.3],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},loc='p. 1 pin list; p. 4 outline (middles of D 6.45-6.75, E 5.95-6.25 and A 2.20-2.40)',note='Pin 2 is cropped.')
for code,rev,m,pol,sat in (('C358415','Rev.F, November 2018','MJD340','N','\nS 2 50,5://1\nB 2 50,5://1.2'),('C358416','Rev.E, May 2016','MJD350','P','')):
    add(BLUE,'lcsc/'+code,rev,BR252,'300 V 500 mA '+dict(N='NPN',P='PNP')[pol]+' high-voltage transistor in DPAK',f"""L 2 ceo 300 cbo 300 ebo 5 ic 500
T 2 pd //1.56 pc //15 tj -55 150 | {AIR}
H 2 V10 50:30//240{sat}
icbo_uA|2|//100|1|VCB 300 V""",[],m+' (Blue Rocket)',pol,gaps=BRGAP+('vbe_on_V: The table limits the base voltage in saturation only (vbe_sat_V).\n' if sat else 'vce_sat_V vce_sat_at_A vce_sat_beta_ratio: Not in the table; drawn on p. 3 as a picture.\nvbe_on_V: The sheet gives none.\n')+'ft_MHz cob_pF cib_pF: The sheet gives none.\n'+NOSW)
add(BLUE,'lcsc/C358467','Rev.E, May 2016',BR252,'100 V 6 A PNP power transistor in DPAK',f"""L 2 ceo 100 cbo 100 ebo 5 ic 6000 ib 2000
T 2 pd //1.75 pc //20 tj -55 150 | {AIR}
H 2 V4 3000:15//75 300:30//
S 2 6000,600://1.5
O 2 V6 4000://2
ft_MHz|2|3//|1|IC 500 mA, VCE 10 V; the sheet states no frequency
iceo_uA|2|//50|1|VCE 60 V, base open
ices_uA|2|//10|1|VCE 100 V, base shorted
iebo_mA|2|//.5|1|VEB 5 V""",[],'MJD42C (Blue Rocket)','P',gaps=BRGAP+'cob_pF: Not in the table; drawn on p. 3 as a picture.\ncib_pF: The sheet gives none.\n'+NOSW)
D252 = dict(name='TO-252 (Diodes DPAK)',body_mm=[6.58,6.1,2.29],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.286,4.05,1.06,2.6],[3,2.286,4.05,1.06,2.6],[4,0,-2.5,5.632,5.7]],note=TOP+' The middle lead is cropped and has no land. The sheet names the leads and does not number them; numbered here as usual for the case.',loc='p. 6 suggested pad layout: leads 1.060 x 2.600 at 4.572 between centres, tab 5.632 x 5.700, 10.700 over all; p. 6 outline (typical E, D and A); p. 1 pin-out top view')
di('C443830','DS31609 Rev. 3-2, May 2018',D252,'300 V 500 mA NPN high-voltage transistor in DPAK',"""L 2 ceo 300 cbo 300 ebo 7 ic 500 icm 750
T 2 pd //1.56 pc //15 ja //80 jc //8.33 tj -55 150 | FR-4 board, minimum recommended pads
H 5 V10 50p*:30//240
S 5 100p,10://.5
B 5 100p,10://1
O 5 V5 100p://1
F 5 50,10,10:10//
I 5 cbo 300://100 ebo 5.6://100""",'MJD340 (Diodes)',gaps='cob_pF cib_pF: The sheet gives none.\n'+NOSW+'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: Drawn (p. 3) as filled outlines, not as lines; not taken over.\ncob_vs_vcb: The sheet draws no capacitance.\n')
def n223(land,outline,pinning):
    p = N223(land,outline)
    return {**p,'loc':p['loc'].replace('p. 2 pinning',f'p. {pinning} pinning')}
SP1 = 'printed-circuit board, single-sided copper, collector pad 1 cm2'
nx('C553567','14 July 2023',n223(4,3,1),'300 V 100 mA PNP high-voltage transistor in SOT-223',f"""L 2 ceo 300 cbo 300 ebo 5 ic 100 icm 200
T 2 pd //1.2 ja //104 tj - 150 | {SP1}
theta_jsp_K_W|2|//23|1|junction to solder point
H 3 V10 1p:25// 10p*:40// 30p:25//
S 3 20,2://.5
B 3 20,2://.9
F 3 10,20,100:50//
C 3 ob 20://6
I 3 cbo 200://20 ebo 5://100""",'PZTA92 (Nexperia)','P',gaps=NOFIG+NOSW+'cib_pF: The sheet gives none.\nvbe_on_V: The sheet gives the base voltage in saturation only.\n')
nx('C426881','14 April 1999',{k:v for k,v in {**n223(0,6,3),'loc':'p. 3 pinning; p. 6 outline, middles of D (6.3-6.7), E (3.3-3.7) and A (1.5-1.8)'}.items() if k!='lands_mm'},'40 V 600 mA NPN switching transistor in SOT-223',f"""L 3 ceo 40 cbo 75 ebo 6 ic 600 icm 800
T 3 pd //1.15 tj - 150 | {SP1}
T 4 ja //109 | {SP1}
theta_jsp_K_W|4|//28|1|junction to solder point
H 4 V10 .1:35// 1:50// 10:75// 150p*:100//300 500p:40//
S 4 150,15://.3 500,50://1
B 4 150,15:.6//1.2 500,50://2
F 4 20,20,100:300//
C 4 ob 10://8 ib .5://25
I 4 cbo 60://10 ebo 5://10
W 4 max 10 25 200 60 | IC 150 mA, IB on 15 mA, off -15 mA""",'PZT2222A (Nexperia)',gaps=NOFIG+'vbe_on_V: The sheet gives the base voltage in saturation only.\nlands_mm: The sheet has no footprint.\n')
PCJ = dict(name='SOT-223 (JSCJ)',body_mm=[6.5,3.5,1.8],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.075,.75,1.6],[2,0,3.075,.75,1.6],[3,2.3,3.075,.75,1.6],[4,0,-3.075,3.4,1.6]],note=TOP,loc='p. 3 suggested pad layout: pads 0.750 x 1.600 at 2.300 pitch, tab 3.400 wide, 4.550 between the rows, 7.750 over all; p. 3 outline (middles of D and E1, height maximum A); p. 1 pin list and drawing')
cj('C148121','E, Jan 2017',PCJ,'300 V 200 mA NPN high-voltage transistor in SOT-223',f"""L 1 ceo 300 cbo 300 ebo 6 ic 200 icm 500
T 1 pd //1 tj -55 150 | {AIR}
H 1 V10 1:25// 10*:40// 30:40//
S 1 20,2://.5
B 1 20,2://.9
F 1 10,20,100:50//
C 1 ob 20://3
icbo_uA|1|//.1|1|VCB 200 V
iebo_uA|1|//.1|1|VEB 6 V""",'PZTA42 (JSCJ)',figs=curves(2,'hfe@3 vces@1 vbes@1 vbeon@600 ft cap',dict(hfe=10,ft=20),mv='vces vbes vbeon',ends=dict(hfe=(loose(.1,100),loose(10,1000)),vces=(loose(.1,100),loose(10,500)),vbes=(loose(.1,100),loose(300,900)),vbeon=(flat(0,1200),loose(.1,100)),ft=(loose(.1,100),loose(10,300)),cap=(loose(.1,20),loose(1,100)))),gaps=NOSW+CAPFIG+VBEFIG+'theta_ja_K_W: The sheet gives a power rating only.\n')
nx('C455052','23 February 2018',n223(7,6,2),'80 V 1 A NPN Darlington transistor in SOT-223',f"""L 3 ces 80 cbo 90 ebo 5 ic 1000 icm 2000
T 3 pd //1.25 ja //96 tj - 150 | {SP1}
theta_jsp_K_W|3|//17|1|junction to solder point
H 4 V10 150p*:1000// 500p:2000//
S 4 500,.5://1.3
B 4 500,.5://1.9
F 4 500,5,100:/200/
on_time_ns|4|/500/|1|IC 500 mA, IB on 0.5 mA, off -0.5 mA
off_time_ns|4|/1300/|1|IC 500 mA, IB on 0.5 mA, off -0.5 mA
I 4 ces 80://50 ebo 4://50""",'BSP52 (Nexperia)',figs=[G('hfe',4,1,10,'.',None,(('log!',.1,1000),('linear!',0,5000)),label='DC current gain')],gaps='vceo_max_V: The sheet rates the collector to emitter voltage with the base shorted only (vces_max_V).\ncob_pF cib_pF: The sheet gives none.\nstorage_time_ns fall_time_ns: The sheet gives the turn-off time only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nvce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: The sheet draws the gain only.\n')
di('C155501','DS30481 Rev. 6-2, January 2023',dict(name='SOT-223 (Diodes SOT223)',body_mm=[6.5,3.5,1.6],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},lands_mm=[[1,-2.3,3.2,1.2,1.6],[2,0,3.2,1.2,1.6],[3,2.3,3.2,1.2,1.6],[4,0,-3.2,3.3,1.6]],note=TOP+' The sheet names the leads and does not number them; numbered here as usual for the case.',loc='p. 7 suggested pad layout: pads 1.20 x 1.60 at 2.30 pitch, tab 3.30 x 1.60, rows 6.40 apart, 8.00 over all; p. 7 outline (typical D, E and A); p. 1 pin-out top view'),'40 V 600 mA NPN switching transistor in SOT-223',"""L 2 ceo 40 cbo 75 ebo 6 ic 600
T 2 pd //.83 ja //150 tj -55 150 | single-sided 1.6 mm FR-4 board, minimum recommended pads
theta_jc_K_W|2|//53|1|junction to case
H 4 V10 .1p:35// 1p:50/263/ 10p:75/223/ 150p*:100/229/300 500p:40/67/
S 4 150p,15:/.11/.3 500p,50:/.31/1
B 4 150p,15:.6/.87/1.2 500p,50:/1.04/2
F 4 20,20,100:300//
C 4 ob 10://8 ib .5://25
delay_time_ns|4|/3.9/10|1|VCE 30 V, VEB off 0.5 V, IC 150 mA, IB1 15 mA
rise_time_ns|4|/6.4/25|1|VCE 30 V, VEB off 0.5 V, IC 150 mA, IB1 15 mA
storage_time_ns|4|/188/225|1|VCE 30 V, IC 150 mA, IB1 = -IB2 = 15 mA
fall_time_ns|4|/42/60|1|VCE 30 V, IC 150 mA, IB1 = -IB2 = 15 mA
icbo_nA|4|/2/10|1|VCB 50 V, 25 C
iebo_nA|4|/2/10|1|VEB 3 V, 25 C""",'DZT2222A',gaps=PICS+'vbe_on_V: The sheet gives the base voltage in saturation only; the turn-on voltage is drawn on p. 5.\n',notes=['The typical gain at 0.1 mA is printed as 2.12 beside a minimum of 35 and is not taken over.'])
M23 = sot23('SOT-23 (MCC)',[2.92,1.3,1.0],(.8,.9),2.0,1.9,'p. 1 suggested solder pad layout: pads .800 x .900, .950 to each side of the middle, rows 2.000 apart; same page: outline (middles of A, C and H) and drawing of the leads')
M23['note'] = TOP+' The sheet names the leads and does not number them; numbered here as usual for the case.'
add(MCC,'lcsc/C78715','Revision D, 2018/10/09',M23,'300 V 500 mA NPN high-voltage transistor in SOT-23',"""L 1 ceo 300 cbo 300 ebo 6 ic 500
T 1 pd //.225 ja //556 tj -55 150 | FR-5 board
pd_alumina_W|1|//350|.001|TA 25 C, alumina substrate
theta_ja_alumina_K_W|1|//357|1|junction to ambient, alumina substrate
H 1 V10 1:25// 10*:40// 30:40//
S 1 20,2://.5
B 1 20,2://.9
F 1 10,20,100:50//
C 1 ob 20://3
icbo_uA|1|//.1|1|VCB 200 V
iebo_uA|1|//.1|1|VEB 6 V""",[G('hfe',2,0,10,'125 . -55',1,(('log!',.1,100),('linear!',0,120)),label='Figure 1'),G('cap',2,1,'1 MHz','cib_vs_veb cob_vs_vcb',1,(('log!',.1,1000),('log!',.1,100)),label='Figure 2',x=1)],'MMBTA42-TP',gaps=NOSW+CAPFIG.replace('cob_pF cib_pF','cib_pF')+'vbe_on_V: The sheet limits the base voltage in saturation only.\nvce_sat_vs_ic vbe_on_vs_ic: Drawn on p. 2 as dashed lines that cross in one figure; not taken over.\n')
add(MCC,'lcsc/C194857','Revision C, 2013/05/15',M23,'40 V 600 mA PNP switching transistor in SOT-23',"""L 1 ceo 40 cbo 40 ebo 5 ic 600
T 1 pd //.35 ja //357 tj -55 150 | 15 mm x 15 mm x 1.6 mm FR-4 board, one side covered with 1 oz copper, still air
H 1 V1 .1:30// 1:60// 10:100// 150p@2*:100//300 500p@2:20//
S 1 150p,15://.4 500p,50://.75
B 1 150p,15:.75//.95 500p,50://1.3
F 1 20,10,100:200//
C 1 ob 10://8.5 ib .5://30
icex_uA|1|//.1|1|VCE 30 V, VBE 3 V off
W 1 max 15 20 225 30 | VCC 3 V, VBE 2 V, IC 150 mA, IB1 15 mA | VCC 3 V, IC 150 mA, IB1 = IB2 = 15 mA""",[],'MMBT4403-TP','P',gaps='hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: Drawn (p. 2); the printed axis numbers stand off the grid lines; not taken over.\nvbe_on_V: The sheet limits the base voltage in saturation only.\n',notes=['The supply of the switching test is printed as 3.0 V.'])
for t,g,hh in (('16','100-250','100//250'),('25','160-400','160//400'),('40','250-600','250//600')):
    add(MCC,'lcsc/C381571','Revision C, 2013/06/04',M23,'45 V 500 mA NPN transistor in SOT-23',f"""L 1 ceo 45 ebo 5 ic 500 icm 1000
vcbo_max_V|2|//50|1|breakdown limit at IC 10 uA; not among the ratings
pd_W|1|//300|.001|printed as TS 50 C; ceramic substrate 0.7 mm x 2.5 cm2
T 1 tj -55 150
hfe_ratio|2|{hh}|1|IC 100 mA, VCE 1 V
hfe_500mA_ratio|2|40//|1|IC 500 mA, VCE 1 V
S 2 500,50://.7
B 2 500,50://1.2
O 2 V1 500://1.2
F 2 10,5,100:100//
C 2 ob 10:/10/
icbo_uA|2|//.1|1|VCB 45 V
iebo_uA|2|//.1|1|VEB 4 V""",[],f'BC817-{t}-TP',gaps='theta_ja_K_W: The sheet gives a power rating only.\ncib_pF: The sheet gives none.\n'+NOSW+'hfe_vs_ic vce_sat_vs_ic: Drawn (p. 3) without the gain group they belong to; not taken over.\nvbe_on_vs_ic cob_vs_vcb: The sheet draws none.\n')
for grp,at,hfe,members in (('16',0,'100/160/250',('BC817K-16','BC817K-16W','BC818K-16W')),('25',1,'160/250/400',('BC817K-25','BC817K-25W')),('40',2,'250/350/630',('BC817K-40','BC817K-40W','BC818K-40'))):
    for m in members:
        w,low = m.endswith('W'),'818' in m
        ifx('C3199148','2011-09-19',ifx23(10 if w else 9,'SOT-323' if w else 'SOT-23'),f"{25 if low else 45} V 500 mA NPN transistor in {'SOT-323' if w else 'SOT-23'}",f"""L 2 ceo {25 if low else 45} cbo {30 if low else 50} ebo 5 ic 500 icm 1000 ib 100
pd_W|2|//{250 if w else 500}|.001|TS {130 if w else 115} C, at the soldering point
T 2 js //{80 if w else 70} tj - 150 | soldering point
hfe_ratio|3|{hfe}|1|IC 100 mA, VCE 1 V, pulsed
hfe_500mA_ratio|3|40//|1|IC 500 mA, VCE 1 V, pulsed
S 3 500p,50://.7
B 3 500p,50://1.2
F 4 50,5,100:/170/
C 4 ob 10:/3/ ib .5:/40/
icbo_uA|3|//.1|1|VCB 25 V, 25 C
iebo_nA|3|//100|1|VEB 4 V""",m+' (Infineon)',[ig('hfe',5,at,1,'105 85 65 . -40',.001,('log!',1e-5,1),('log!',10,1000),'DC current gain',x=1,chained=True),ig('vces',5,3,10,'-50 . 150',.2,flat(0,.8),L3,'Collector-emitter saturation voltage',swap=True),
            ig('vbes',6,0,10,'150 . -50',.8,flat(0,4),L3,'Base-emitter saturation voltage',swap=True)]+([] if w else [ig('cap',6,3,'','',5,flat(0,20),flat(0,55),'Collector-base capacitance')]),
            TS_+NOSW+'vbe_on_V: The sheet gives the base voltage in saturation only.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\n'+('cob_vs_vcb: Drawn (p. 6) for the SOT-23 types only.\n' if w else ''))
add('Taiwan Semiconductor','lcsc/C483928','DS_S1501029 Version A15',sot23('SOT-23 (Taiwan Semiconductor)',[2.9,1.3,1.095],(.8,.9),2.0,1.9,'p. 3 suggested pad layout: pads 0.80 x 0.90, outer edges 1.35 from the middle, rows 2.00 apart, 2.90 over all; p. 3 outline (middles of A, B and F); p. 1 pin list'),'40 V 200 mA NPN transistor in SOT-23',"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.3 tj -55 150 | electrodes kept at ambient temperature
H 1 V1 10*:100//400 50:60// 100:30//
S 1 50,5://.3
B 1 50,5://.95
F 1 10,20,100:250//
icbo_uA|1|//.1|1|VCB 60 V
iebo_uA|1|//.1|1|VEB 5 V
icex_nA|1|//50|1|VCE 30 V, VBE 3 V off
W 1 max 35 35 200 50 | VCC 3 V, VBE 0.5 V, IC 10 mA, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",[],'MMBT3904L (Taiwan Semiconductor)',gaps='theta_ja_K_W: The sheet gives a power rating only.\ncob_pF cib_pF: Not in the table; drawn on p. 2.\nvbe_on_V: Not in the table; drawn on p. 2.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic cob_vs_vcb: Drawn (p. 2) on broken frames that could not be read; not taken over.\n')
MX3 = ('log!',1,300)
add(MCC,'lcsc/C77991','Rev.3-1, 01/01/2019',{**M23,'body_mm':[2.92,1.3,1.0]},'40 V 200 mA NPN transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 200
T 1 pd //.35 ja //357 jc //185 tj -55 150 | {AIR}
H 2 V1 .1:40// 1:70// 10*:100//300 50:60// 100:30//
S 2 10,1://.2 50,5://.3
B 2 10,1:.65//.85 50,5://.95
F 2 10,20,100:300//
C 2 ob 5://4 ib .5://8
icbo_nA|2|//50|1|VCB 30 V
icex_nA|2|//50|1|VCE 30 V, VBE 3 V off
nf_dB|2|//5|1|IC 100 uA, VCE 5 V, RS 1 k ohm, 10 Hz to 15.7 kHz
W 2 max 35 35 200 50 | VCC 3 V, VBE 0.5 V, IC 10 mA, IB1 1 mA | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",[G('hfe',3,1,1,'100 .',1,(('log!',.1,100),('linear!',0,400)),label='Fig. 2'),G('vces',3,2,10,'100 .',100,(MX3,('log!',.01,.6)),label='Fig. 4'),G('vbes',3,3,10,'. 100',10,(MX3,('linear!',0,1.2)),label='Fig. 4'),G('vbeon',3,4,1,'100 .',.7,(('linear!',.2,1.2),('log!',.1,100)),label='Fig. 5',swap=True)],'MMBT3904-TP',gaps='vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\ncob_vs_vcb: The sheet draws no capacitance.\n')
MCCOFF = 'vbe_on_V: The sheet limits the base voltage in saturation only.\n'
add(MCC,'lcsc/C78721','Revision D, 2015/05/04',M23,'160 V 600 mA NPN high-voltage transistor in SOT-23',f"""L 1 ceo 160 cbo 180 ebo 6
ic_max_A|1|//.6|1|printed as ICM; the sheet gives no other current rating
T 1 pd //.3 | {AIR}
H 1 V5 1:80// 10*:100//300 50:50//
S 1 50,5://.2
B 1 50,5://1
ft_MHz|1|100//300|1|IC 10 mA, VCE 5 V, f 30 MHz
I 1 cbo 120://50 ebo 4://50""",[],'MMBT5551-TP',gaps=NOFIG+NOSW+MCCOFF+'tj_max_C: Printed in the feature list (p. 1) as operating and storage temperature, 150 C, in a form the text of the sheet runs together.\ntheta_ja_K_W: The sheet gives a power rating only.\ncob_pF cib_pF: The sheet gives none.\n')
add(MCC,'lcsc/C78718','Revision C, 2018/05/10',M23,'40 V 600 mA NPN switching transistor in SOT-23',f"""L 1 ceo 40 cbo 60 ebo 6 ic 600
T 1 pd //.35 ja //357 tj -55 150 | {AIR}
H 1 V1 .1p:20// 1p:40// 10p:80// 150p*:100//300 500p:40//
S 1 150p,15://.4 500p,50://.75
B 1 150p,15:.75//.95 500p,50://1.2
F 1 20,10,100:250//
C 1 ob 5://6.5 ib .5://30
icex_uA|1|//.1|1|VCE 35 V, VBE 0.4 V off
W 1 max 15 20 225 30 | VCC 30 V, VBE 0.2 V, IC 150 mA, IB1 15 mA | VCC 30 V, IC 150 mA, IB1 = IB2 = 15 mA""",[],'MMBT4401-TP',gaps=MCCOFF+'hfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: Drawn (p. 2) on grids that do not stand where the printed logarithmic scale puts them; not taken over.\ncob_vs_vcb: Drawn (p. 3) on such a grid too; not taken over.\n')
T126N = dict(name='TO-126 (Toshiba 2-8U1A, TO-126N)',body_mm=[8.0,11.0,3.25],pins=dict(zip('123','ECB')),loc='p. 1 pin list; p. 6 package dimensions (nominal)',note='Through-hole; pitch 2.3.')
add('Toshiba','lcsc/C5155086','Rev.2.0, 2017-01-09',T126N,'160 V 1.5 A PNP audio transistor in TO-126',f"""L 2 ceo 160 cbo 160 ebo 6 ic 1500 icm 2500 ib 500
T 2 pd //1.5 pc //10 tj -55 150 | {AIR}
H 2 V5 1:80// 100*:140//280
S 2 500,50://.5
B 2 500,50://1.3
ft_MHz|2|/100/|1|IC 100 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10:/17/
I 2 cbo 160://100 ebo 6://100""",[],'TTA004B (Toshiba)','P',gaps=PICS+NOSW+'theta_ja_K_W: The sheet gives power ratings; the resistance over time is drawn on p. 5.\ncib_pF: The sheet gives none.\nvbe_on_V: The sheet limits the base voltage in saturation only; the typical curve is drawn on p. 4.\n')
add('Toshiba','lcsc/C150167','Rev.1.0, 2013-09-11',{**T126N,'loc':T126N['loc'].replace('p. 6','p. 5')},'160 V 1.5 A NPN audio transistor in TO-126',f"""L 1 ceo 160 cbo 160 ebo 6 ic 1500 icm 2500 ib 500
T 1 pd //1.5 pc //10 tj -55 150 | {AIR}
H 2 V5 1:80// 100*:140//280
S 2 500,50://.5
B 2 500,50://1.3
ft_MHz|2|/100/|1|IC 100 mA, VCE 10 V; the sheet states no frequency
C 2 ob 10:/12/
I 2 cbo 160://100 ebo 6://100""",[],'TTC004B (Toshiba)',gaps=PICS+NOSW+'theta_ja_K_W: The sheet gives power ratings; the resistance over time is drawn on p. 4.\ncib_pF: The sheet gives none.\nvbe_on_V: The sheet limits the base voltage in saturation only; the typical curve is drawn on p. 3.\n')
add('Toshiba','lcsc/C5381787','Rev.3.0, 2021-10-06',dict(name='SOT-346 (Toshiba S-Mini, 2-3F1S)',body_mm=[2.9,1.5,1.1],pins=dict(zip('123','BEC')),loc='p. 1 pin list; p. 6 package dimensions'),'50 V 150 mA PNP transistor in SC-59',"""L 2 ceo 50 cbo 50 ebo 5 ic 150 ib 30
T 2 pd //.2 tj - 150 | FR-4 board 25.4 x 25.4 x 1.6 mm, copper pads 0.8 mm2 x 3
H 3 V6 2:70//400
S 3 100,10:/.1/.3
ft_MHz|3|80//|1|IC 1 mA, VCE 10 V; the sheet states no frequency
C 3 ob 10:/4/7
nf_dB|3|/1/10|1|IC 0.1 mA, VCE 6 V, 10 k ohm source, 1 kHz
I 3 cbo 50://100 ebo 5://100""",[],'2SA1162 (Toshiba)','P',gaps=PICS+NOTHETA+NOSW+NOLAND+'cib_pF: The sheet gives none.\nvbe_on_V: Not in the table; the sheet draws the base voltage only.\n',notes=['Sold in gain groups O (70 to 140), Y (120 to 240) and GR (200 to 400); the limits here span all of them.','Order codes ending in XGF or XHF are rated for 150 mW and 125 C only.'])
cjdar('C2992007','MPSA14 (JSCJ)',f"""L 1 ceo 30 cbo 30 ebo 10 ic 500
T 1 pd //.625 ja //200 | {AIR}
H 2 V5 10p:10000// 100p*:20000//
S 2 100p,.1://1.5
O 2 V5 100p://2
F 2 10,5,100:125//""",'tj_max_C: Printed on p. 1 in a damaged font that cannot be checked against the text; not taken over.\n',2e5,200)
add(SEMT,'lcsc/C157665','Rev 01, 27/01/2010',{**ST92,'loc':'p. 1 pin list'},'400 V 300 mA NPN high-voltage transistor in TO-92',f"""L 1 ceo 400 cbo 500 ebo 6 ic 300
T 1 pd //.625 tj -55 150 | {AIR}
H 1 V10 1:40// 10*:50//200 50:45// 100:40//
S 1 1,.1://.4 10*,1://.5 50,5://.75
B 1 10,1://.75
C 1 ob 20://7
I 1 cbo 400://100 ceo 400://500 ebo 4://100""",[],'MPSA44 (Semtech)',gaps=SEMGAP+'storage_time_ns fall_time_ns: Not in the table; drawn on p. 2 as a picture.\nft_MHz: The sheet gives none.\ncib_pF: Not in the table; drawn on p. 2 as a picture.\n')
UV = (('log!',.1,1000),('linear!',0,1))
add(UTC,'lcsc/C127011','QW-R208-006.K, 2014',utc('TO-92','EBC',1),'{v} V 300 mA NPN high-voltage transistor in TO-92',f"""L 3 ceo {{v}} cbo {{cb}} ebo 6 ic 300
T 3 pd //.625 tj - 125 | {AIR}
H 3 V10 1p:40//240 10p*:82//240 50p:45//240 100p:40//240
S 3 1p,.1://.4 10p*,1://.5 50p,5://.75
B 3 10p,1://.75
F 3 10,20,100:50//
C 3 ob 20://7
I 3 cbo {{i}}://100 ceo {{i}}://500 ebo 4://100""",[G('hfe',4,0,10,'.',None,(('log!',1,1e4),('linear!',-40,160)),label='DC Current Gain'),G('vbes',4,4,10,'. x x',100,UV,label='ON Voltage'),G('vbeon',4,4,10,'x . x',100,UV,label='ON Voltage'),G('vces',4,4,10,'x x .',100,UV,label='ON Voltage'),
    G('cap',4,3,'','cib_vs_veb cob_vs_vcb',1,(('log!',.1,1000),('log!',1,1000)),label='Capacitance',x=1)],{'MPSA44 (UTC)':dict(v=400,cb=500,i=400),'MPSA45 (UTC)':dict(v=350,cb=400,i=320)},gaps='theta_ja_K_W: The sheet gives a power rating only.\ncib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\nstorage_time_ns fall_time_ns: Not in the table; drawn on p. 4 for loads of 1 to 100 mA.\n',notes=['The order codes with T92-A have the leads E, C, B; the pins here are those of T92.','The same sheet covers other cases with other power ratings.'])
add(BLUE,'lcsc/C358537','Rev.F, April 2019',br('TO-92','CBE',[4.6,3.6,4.5],'middles of A 4.4-4.8, C 3.4-3.8 and B 4.3-4.7'),'400 V 300 mA NPN high-voltage transistor in TO-92',f"""L 2 ceo 400 cbo 500 ebo 6 ic 300
T 2 pd //.625 pc //1.5 tj -55 150 | {AIR}
H 2 V10 1:40// 10*:50//200 50:45// 100:40//
S 2 1,.1://.4 10*,1://.5 50,5://.75
B 2 10,1://.75
C 2 ob 20://7
I 2 cbo 400://100 ebo 4://100
ices_uA|2|//1|1|VCE 400 V, base shorted""",[],'MPSA44 (Blue Rocket)',gaps=BRGAP+NOSW+'vbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz: Not in the table.\ncib_pF: Not in the table; drawn on p. 3 as a picture.\n')
cj('C2910436','Rev. 2.0',dict(name='TO-92S (JSCJ)',body_mm=[4.0,1.52,3.15],pins=dict(zip('123','ECB')),lands_mm=[[1,-1.27,0,.7,.7],[2,0,0,.7,.7],[3,1.27,0,.7,.7]],loc='p. 1 pin list; p. 4 outline (middles of D, A and E); p. 4 suggested pad layout: 0.7 x 0.7 at pitch 1.27',note='Through-hole; seen from the marked side with the leads down, 1 to 3 from left to right.'),'20 V 3 A low-saturation NPN transistor in TO-92S',f"""L 1 ceo 20 cbo 40 ebo 6 ic 3000
T 1 pd //.3 ja //417 tj -55 150 | {AIR}
H 2 V2 100*:120//560
S 2 2000p,100://.5
F 2 500,2,100:/290/
C 2 ob 10:/25/
icbo_uA|2|//.1|1|VCB 30 V
iebo_uA|2|//.1|1|VEB 5 V""",'2SC4115S (JSCJ)',figs=curves(3,'hfe@10 vbes@10 vces@2000 vbeon@800 cap ft',2,20,mv='vbes vces vbeon',ends=dict(hfe=(loose(1,3000),loose(10,1000)),vbes=(loose(.1,3000),flat(200,1200)),vces=(loose(.1,3000),flat(0,400)),vbeon=(flat(200,1000),flat(0,3000)),cap=(loose(.1,20),loose(1,1000)),ft=(flat(0,100),flat(0,300)))),gaps=NOSW+'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\ncib_pF: Not in the table; the typical curve is in cib_vs_veb.\n',notes=['Sold in gain groups Q (120 to 270), R (180 to 390) and S (270 to 560) at 100 mA.'])
for pol,h,s,ms in (('N',2,5,'44'),('P',3,4,'45')):
    add('STMicroelectronics','lcsc/C10617','Doc ID 4213 Rev 5, October 2009',dict(name='TO-220 (ST)',body_mm=[10.2,9.1,4.5],pins={'1':'B','2':'C','3':'E','tab':'C'},loc='p. 1 internal schematic with pin numbers; p. 6 outline: middles of E (10-10.40) and A (4.40-4.60), body height D 15.25-15.75 less H1 6.20-6.60',note='Through-hole; pitch 2.55.'),'{v} V 10 A '+('NPN' if pol=='N' else 'PNP')+' power transistor in TO-220',"""L 2 ceo {v} ebo 5 ic 10000 icm 20000
T 2 pw //50 ja //62.5 jc //2.5 tj - 150
H 3 V1 2000p*:60// 4000p:40//
S 3 8000p,400://1
B 3 8000p,800://1.5
iebo_uA|3|//100|1|VEB 5 V, Tcase 25 C
ices_uA|3|//10|1|VCE at the VCEO rating, base shorted, Tcase 25 C""",[G('hfe',4,h,1,'125 . -40',.05,(ST10A,('log!',1,1000)),label=f'Figure {h+2}',x=1),G('vces',4,s,10,'.',None,(STX if pol=='N' else ST10A,('log!',.01,10)),label=f'Figure {6 if pol=="N" else 7}',x=1)],{f'D{ms}H8 (ST)':dict(v=60),f'D{ms}H11 (ST)':dict(v=80)},pol,gaps='ft_MHz cob_pF cib_pF: The sheet gives none.\n'+NOSW+'vbe_on_V: The sheet limits the base voltage in saturation only.\nvbe_on_vs_ic cob_vs_vcb: The sheet draws none.\n')
add('SPTECH','lcsc/C480203',SPT2+'C480203',SPT,'80 V 10 A NPN power transistor in TO-220',"""L 1 ceo 80 ebo 5 ic 10000 icm 20000
T 1 pw //50 ja //75 jc //2.5 tj -55 150
H 2 V1 2000*:60// 4000:40//
S 2 8000,400://1
B 2 8000,800://1.5
F 2 500,10,20:/50/
C 2 ob 10:/130/
ices_uA|2|//10|1|VCE at the VCEO rating, base shorted, 25 C
iebo_uA|2|//100|1|VEB 5 V, 25 C""",[],'D44H11 (SPTECH)',gaps=SPGAP+NOSW+'vbe_on_V: The sheet gives the base voltage in saturation only.\ncib_pF: The sheet gives none.\n')
def fzt(page,body,pins=1):
    return dict(name='SOT-223 (Diodes SOT223)',body_mm=body,pins={'1':'B','2':'C','3':'E','4':'C'},
        lands_mm=[[1,-2.3,3.2,1.2,1.6],[2,0,3.2,1.2,1.6],[3,2.3,3.2,1.2,1.6],[4,0,-3.2,3.3,1.6]],note=TOP,loc=f'p. {page} suggested pad layout: leads 1.20 x 1.60 at pitch 2.30, tab 3.30 x 1.60, rows 6.40 between centres, 8.00 over all; same page: outline (body middles, height maximum); p. 1 pin-out top view')
di('C87950','DS33174 Rev. 7-2, February 2020',fzt(6,[6.5,3.5,1.7]),'60 V 6 A low-saturation NPN transistor in SOT-223',"""L 2 ceo 60 cbo 150 ebo 7 ic 6000 icm 20000
T 2 pd //3.0 ja //42 js //8.8 tj -55 150 | FR-4 board 52 x 52 mm, 2 oz copper
pd_25mm_W|2|//1.6|1|TA 25 C, FR-4 board 25 x 25 mm, 1 oz copper
theta_ja_25mm_K_W|2|//78|1|junction to ambient, FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 120://50 ebo 6://10
H 4 V1 10p:100/200/ 2000p*:100/200/300 5000p:75/120/ 10000p:25/50/
S 4 100p,5://.05 1000p,50://.1 2000p,50://.17 6000p,300://.375
B 4 6000p,300://1.2
O 4 V1 6000p://1.15
C 4 ob 10:/45/
F 4 100,10,50:/130/
t_on_ns|4|/45/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/1100/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'FZT851TA',gaps=PICS+TOTALS+NOCAP)
for c,rev,mpn,pol,s1,s2,h3,f,on,off,n in (('C155223','DS33150 Rev. 7-2, January 2018','FZT653TA','N','.13','.23',110,'140/175/',80,1200,''),('C85794','DS33163 Rev. 6-2, June 2015','FZT753TA','P','.17','.30',170,'100/140/',40,600,'')):
    di(c,rev,fzt(6,[6.5,3.5,1.65]),f'100 V 2 A {pol}{"PN" if pol=="N" else "NP"} transistor in SOT-223',f"""L 2 ceo 100 cbo 120 ebo 7 ic 2000 icm 6000
T 2 pd //2.0 ja //62.5 js //12.9 tj -55 150 | FR-4 board 25 x 25 mm, 2 oz copper
pd_50mm_W|2|//3.0|1|TA 25 C, FR-4 board 50 x 50 mm, 2 oz copper
theta_ja_50mm_K_W|2|//41.7|1|junction to ambient, FR-4 board 50 x 50 mm, 2 oz copper
I 4 cbo 100://100 ebo 5.6://100
H 4 V2 50p:70/200/ 500p*:100/200/300 1000p:55/{h3}/ 2000p:25/55/
S 4 1000p,100:/{s1}/.3 2000p,200:/{s2}/.5
B 4 1000p,100:/.9/1.25
O 4 V2 1000p:/.8/1.0
C 4 ob 10://30
F 4 100,5,100:{f}
t_on_ns|4|/{on}/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|4|/{off}/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA""",mpn,pol,figs=[G('hfe',5,0,2,'150 105 85 . -40',12,label='hFE v Ic')] if pol=='N' else [],gaps=(PICS.replace('hfe_vs_ic ','') if pol=='N' else PICS)+TOTALS+NOCAP)
di('C5245658','DS33175 Rev. 6-2, March 2017',fzt(6,[6.5,3.5,1.65]),'100 V 6 A low-saturation NPN transistor in SOT-223',"""L 2 ceo 100 cbo 200 ebo 7 ic 6000 icm 10000
T 2 pd //3.0 ja //42 js //8.8 tj -55 150 | FR-4 board 52 x 52 mm, 2 oz copper
pd_25mm_W|2|//1.6|1|TA 25 C, FR-4 board 25 x 25 mm, 1 oz copper
theta_ja_25mm_K_W|2|//78|1|junction to ambient, FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 150://10 ebo 6://10
H 4 V2 10p:100/200/ 2000p*:100/200/300 4000p:50/100/ 10000p:20/30/
S 4 100p,5:/.014/.05 2000p,100:/.1/.15 5000p,500:/.25/.34
B 4 5000p,500:/1.05/1.25
O 4 V2 5000p:/.9/1.1
C 4 ob 10:/35/
F 4 100,10,50:/130/
t_on_ns|4|/50/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/1650/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'FZT853TA',figs=[G('hfe',5,2,2,'150 100 . -55',.01,(loose(.001,50),flat(0,1.5)),label='hFE v IC, axis of the typical gain (200 x the normalised gain)',x=1,y=200,chained=True),G('vces',5,0,10,'x x x .',.01,(loose(.001,50),loose(.001,.5)),label='VCE(SAT) v IC, IC/IB 10',x=1),G('vbeon',5,4,2,'-55 . 100 150',.01,(loose(.001,20),flat(.1,1.5)),label='VBE(ON) v IC',x=1)],gaps='cob_vs_vcb: The sheet draws no capacitance.\n'+TOTALS+NOCAP)
add('Kexin','lcsc/C499616',SPT2+'C499616',dict(name='SOT-223 (Kexin)',body_mm=[6.5,3.5,1.8],pins={'1':'B','2':'C','3':'E','4':'C'},loc='p. 1 pin list and outline (height maximum)'),'100 V 5 A PNP transistor in SOT-223',"""L 1 ceo 100 cbo 140 ebo 6 ic 5000 icm 10000
T 1 pd //3 tj - 150 | TA 25 C; the sheet states no board
H 2 V1 10p:100// 1000p*:100//300 3000p:50// 4000p:30// 10000p:/15/
S 2 100p,10://.05 1000p,100://.115 2000p,200://.22 4000p,400://.42
B 2 4000p,400://1.17
O 2 V1 4000p://1.16
I 2 cbo 100://50 ebo 6://10
C 2 ob 10:/65/
F 2 100,10,50:/125/
t_on_ns|2|/110/|1|VCC 10 V, IC 2 A, IB1 = IB2 = 200 mA
t_off_ns|2|/460/|1|VCC 10 V, IC 2 A, IB1 = IB2 = 200 mA""",[G('hfe',3,2,1,'100 . -55',.01,(loose(.001,20),flat(0,1.8)),label='hFE v IC, axis of the typical gain (200 x the normalised gain)',x=1,y=200,chained=True),G('vces',3,0,10,'x .',1,(loose(.001,20),flat(0,1.8)),label='VCE(sat) v IC, IC/IB 10',x=1),G('vbeon',3,4,1,'-55 . 100 175',.01,(loose(.001,20),flat(0,1.8)),label='VBE(on) v IC',x=1,strokes=.5)],'FZT953 (Kexin)','P',gaps='cob_vs_vcb: The sheet draws no capacitance.\n'+NOTHETA+TOTALS+NOCAP+NOLAND)
add('STMicroelectronics','lcsc/C2688707','Doc ID 018729 Rev 1, April 2011',dict(name='TO-3P (ST)',body_mm=[15.6,19.9,4.8],pins={'1':'B','2':'C','3':'E'},loc='p. 1 package view and internal schematic with pin numbers; p. 6 table and p. 7 outline (middles of E 15.40-15.80 and A 4.6-5, D typical)',note='Through-hole; pitch 5.45.'),'140 V 12 A NPN audio power transistor in TO-3P',f"""L 2 ceo 140 cbo 200 ebo 6 ic 12000 icm 20000
T 2 pw //100 jc //1.25 tj - 150
H 3 V5 1000p*:60//200 5000p@4:50//
S 3 5000p,500://.5 7000p,700://.7
O 3 V5 5000p://1.3
C 3 ob 10:/150/
ft_MHz|3|/20/|1|IC 0.5 A, VCE 12 V; the sheet states no frequency
t_on_ns|3|/0.22/|1000|VCC 60 V, IC 5 A, IB1 = IB2 = 0.5 A
storage_time_ns|3|/4.3/|1000|VCC 60 V, IC 5 A, IB1 = IB2 = 0.5 A
fall_time_ns|3|/0.5/|1000|VCC 60 V, IC 5 A, IB1 = IB2 = 0.5 A
icbo_uA|3|//.1|1|VCB 200 V, Tcase 25 C
iebo_uA|3|//.1|1|VEB 6 V, Tcase 25 C""",[],'2SD1047 (ST)',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\ncib_pF: Not in the table.\ncob_vs_vcb: The sheet draws no capacitance.\nhfe_vs_ic vce_sat_vs_ic vbe_on_vs_ic: Drawn on p. 4 as single shapes that hold the curves, the grid and the lettering together; not read.\n')
add('Sanken','lcsc/C3201298',SPT2+'C3201298',dict(name='TO-3P (Sanken MT-100)',body_mm=[15.6,19.9,4.8],pins={'1':'B','2':'C','3':'E'},loc='p. 1 external dimensions, leads lettered B, C, E',note='Through-hole; the sheet letters the leads, which are numbered here from left to right in the front view, pitch 5.45.'),'400 V 12 A NPN high-voltage switching transistor in TO-3P',"""L 1 ceo 400 cbo 500 ebo 10 ic 12000 icm 24000 ib 4000
T 1 pw //100 tj -55 150
H 1 V4 7000*:10//30
S 1 7000,1400://.5
B 1 7000,1400://1.3
ft_MHz|1|/10/|1|IC 1 A, VCE 12 V; the sheet states no frequency
C 1 ob 10:/105/
t_on_ns|1|//1.0|1000|VCC 200 V, IC 7 A, IB1 0.7 A, IB2 1.4 A
storage_time_ns|1|//3.0|1000|VCC 200 V, IC 7 A, IB1 0.7 A, IB2 1.4 A
fall_time_ns|1|//0.5|1000|VCC 200 V, IC 7 A, IB1 0.7 A, IB2 1.4 A
icbo_uA|1|//100|1|VCB 500 V, 25 C
iebo_uA|1|//100|1|VEB 10 V, 25 C""",[G('hfe',1,5,4,'125 . -30',.1,label='hFE-IC Characteristics',x=1),G('vbeon',1,4,4,'125 . -55',.9,label='IC-VBE Temperature Characteristics',x=1,swap=True)],'2SC5071 (Sanken)',gaps='theta_ja_K_W: The sheet gives a power rating at the case only.\nvbe_on_V: The table gives the base voltage in saturation only; the typical curve is in vbe_on_vs_ic.\ncib_pF: The sheet gives none.\nvce_sat_vs_ic: The three curves of the figure share one axis with the base voltages and run too close together to be told apart.\ncob_vs_vcb: The sheet draws no capacitance.\n')
add('Minos','lcsc/C5377667','A01, 2018-03-05',dict(name='TO-3PL (Minos, TO-264)',body_mm=[20.0,26.0,5.0],pins={'1':'B','2':'C','3':'E'},loc='p. 1 drawing with the leads lettered B, C, E; p. 3 outline (middles of E 19.8-20.2, H 25.8-26.2 and A 4.80-5.20)',note='Through-hole; the sheet letters the leads, which are numbered here from left to right in the front view, pitch 5.45.'),'250 V 16 A NPN audio power transistor in TO-264',"""L 1 ceo 250 cbo 400 ebo 5 ic 16000 ib 5000
T 1 pw //200 tj -55 150 | TC 25 C
theta_jc_K_W|2|/0.63/|1|junction to case, printed as typical
H 2 V5 8000*:20//80 16000:8//
S 2 8000,800://1.4 16000,3200://4
O 2 V5 8000://2.2
ft_MHz|2|4//|1|IC 1 A, VCE 10 V; the sheet states no frequency
icbo_uA|2|//10|1|VCB 250 V, 25 C
iebo_uA|2|//10|1|VEB 5 V, 25 C""",[],'MJL21194 (Minos)',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOFIG+NOSW)
SPN = dict(SPT,name='TO-3P (SPTECH TO-3PN)',body_mm=[15.6,19.95,4.8],loc='p. 1 pin list and front view, 1 to 3 from left to right; same page: outline, read from the picture (middles of B 15.50-15.70, A 19.60-20.30 and C 4.70-4.90)',note='Through-hole; pitch 5.45.')
add('SPTECH','lcsc/C480012',SPT2+'C480012',SPN,'400 V 16 A NPN high-voltage switching transistor in TO-3PN',"""L 1 ceo 400 cbo 500 ebo 7 ic 16000 ib 5000
T 1 pw //120 jc //1.56 tj -65 150 | TC 25 C
H 2 V5 6000*:10//
S 2 6000,1200://1
B 2 6000,1200://1.5
t_on_ns|2|//0.5|1000|IC 7.5 A, IB1 1.5 A, IB2 3 A, RL 20 ohm
storage_time_ns|2|//1.5|1000|IC 7.5 A, IB1 1.5 A, IB2 3 A, RL 20 ohm
fall_time_ns|2|//0.15|1000|IC 7.5 A, IB1 1.5 A, IB2 3 A, RL 20 ohm
icbo_uA|2|//1.0|1000|VCB 500 V, 25 C
iebo_uA|2|//1.0|1000|VEB 7 V, 25 C""",[],'2SC3320 (SPTECH)',gaps=NOFIG+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C480230',SPT2+'C480230',dict(SPN,body_mm=[15.6,19.85,4.8],loc=SPN['loc'].replace('20.30','20.10')),'140 V 12 A PNP audio power transistor in TO-3PN',"""L 1 ceo 140 cbo 160 ebo 6 ic 12000 icm 15000
T 1 pw //100 tj -40 150 | TC 25 C
H 2 V5 1000*:60//200 6000:20//
S 2 5000,500://2.5
O 2 V5 1000://1.5
ft_MHz|2|/15/|1|IC 1 A, VCE 5 V; the sheet states no frequency
C 2 ob 10:/300/
t_on_ns|2|/0.25/|1000|VCC 20 V, IC 1 A, IB1 = IB2 = 0.1 A, RL 20 ohm
storage_time_ns|2|/1.61/|1000|VCC 20 V, IC 1 A, IB1 = IB2 = 0.1 A, RL 20 ohm
fall_time_ns|2|/0.53/|1000|VCC 20 V, IC 1 A, IB1 = IB2 = 0.1 A, RL 20 ohm
icbo_uA|2|//100|1|VCB 80 V, 25 C
iebo_uA|2|//100|1|VEB 4 V, 25 C""",[],'2SB817 (SPTECH)','P',gaps=NOFIG+'theta_ja_K_W: The sheet gives a power rating at the case only.\ncib_pF: The sheet gives none.\n',notes=['Sold in gain groups D (60 to 120) and E (100 to 200) at 1 A.'])
add('SPTECH','lcsc/C5366586',SPT2+'C5366586',SPT,'250 V 8 A NPN audio driver transistor in TO-220',"""L 1 ceo 250 cbo 250 ebo 5 ic 8000 icm 16000 ib 2000
T 1 pw //50 jc //2.5 ja //62.5 tj -65 150
pd_W|1|//2|1|TA 25 C; the sheet states no board
H 2 V5 500*:50// 1000:50// 2000:10//
S 2 1000,100://.5
O 2 V5 1000://1.0
F 2 500,10,1:30//
icbo_uA|2|//10|1|VCB 150 V, 25 C
iebo_uA|2|//10|1|VEB 5 V, 25 C""",[],'MJE15032G (SPTECH)',gaps=SPGAP+NOSW+'cob_pF cib_pF: The sheet gives none.\n')
SPN2 = dict(SPN,body_mm=[15.6,19.85,4.8],loc=SPN['loc'].replace('20.30','20.10'))
add('SPTECH','lcsc/C480240',SPT2+'C480240',SPN,'700 V 8 A NPN horizontal-deflection transistor in TO-3PN',"""L 1 ceo 700 ces 1500 ebo 7.5 ic 8000 icm 15000 ib 4000
ibm_A|1|//6|1|peak base current
T 1 pw //125 jc //1.0 tj -65 150
H 2 V5 100*:6//26 4500@1:4//
S 2 4500,1100://5.0 4500*,1290://1.0
B 2 4500,1700://1.3
C 2 ob 10:/80/
ices_uA|2|//1.0|1000|VCE 1500 V, base shorted, 25 C
iebo_uA|2|//1.0|1000|VEB 7.5 V, 25 C""",[],'BU2508A (SPTECH)',gaps=NOFIG+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C480155',SPT2+'C480155',SPN2,'700 V 8 A NPN horizontal-deflection transistor in TO-3PN',"""L 1 ceo 700 ces 1500 ebo 5 ic 8000 icm 15000 ib 4000
ibm_A|1|//6|1|peak base current
T 1 pw //125 jc //1.0 tj -65 150
H 2 V5 100*:6//30
S 2 4500p,2000://1.0
B 2 4500p,2000://1.3
F 2 100,5,1:/7/
cob_pF|2|/125/|1|VCB 10 V, IE 0, 0.1 MHz
ices_uA|2|//0.1|1000|VCE 1500 V, base shorted, 25 C
iebo_uA|2|//0.1|1000|VEB 5 V, 25 C""",[],'BU508A (SPTECH)',gaps=NOFIG+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\ncib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C480207',SPT2+'C480207',SPT,'100 V 10 A NPN power transistor in TO-220',"""L 1 ceo 100 cbo 150 ebo 7 ic 10000 icm 20000 ib 3500
T 1 pw //60 tj -55 150
pd_W|1|//1.5|1|TA 25 C; the sheet states no board
H 2 V5 500:40//200 3000*:40//200 5000:20//
S 2 5000,500://.6
B 2 5000,500://1.5
t_on_ns|2|//0.5|1000|VCC 50 V, IC 5 A, IB1 = IB2 = 0.5 A, RL 10 ohm
storage_time_ns|2|//1.5|1000|VCC 50 V, IC 5 A, IB1 = IB2 = 0.5 A, RL 10 ohm
fall_time_ns|2|//0.5|1000|VCC 50 V, IC 5 A, IB1 = IB2 = 0.5 A, RL 10 ohm
icbo_uA|2|//10|1|VCB 100 V, 25 C
iebo_uA|2|//10|1|VEB 5 V, 25 C""",[],'2SC3157 (SPTECH)',gaps=SPGAP+'theta_ja_K_W: The sheet gives power ratings only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n',notes=['Sold in gain groups M (40 to 80), L (60 to 120) and K (100 to 200) at 3 A.'])
add('STMicroelectronics','lcsc/C183002','Rev 2, August 2007',dict(name='TO-3PF (ST ISOWATT218FX)',body_mm=[15.5,26.5,5.5],pins={'1':'B','2':'C','3':'E'},loc='p. 1 package view and internal schematic with pin numbers; p. 9 outline (middles of H 15.30-15.70, L3 26.30-26.70 and A 5.30-5.70)',note='Through-hole; pitch 5.45; insulated tab.'),'700 V 8 A NPN horizontal-deflection transistor in ISOWATT218FX',"""L 3 ceo 700 ces 1500 ebo 9 ic 8000 icm 15000 ib 4000
T 3 pw //50 jc //2.5 tj - 150
H 4 V5 100p*:10//30 4500p:5//
S 4 4500p,1600://1
B 4 4500p,2000://1.1
storage_time_ns|4|/2.5/|1000|inductive load, IC 4.5 A, IB(on) 0.5 A, VBE(off) -2.7 V, 4.5 uH in the base, 16 kHz
fall_time_ns|4|/0.2/|1000|inductive load, IC 4.5 A, IB(on) 0.5 A, VBE(off) -2.7 V, 4.5 uH in the base, 16 kHz
ices_uA|4|//0.2|1000|VCE 1500 V, base shorted, Tcase 25 C
iebo_uA|4|//1|1000|VEB 9 V, Tcase 25 C""",[],'BU508AF',gaps='theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\nhfe_vs_ic vce_sat_vs_ic: Drawn on p. 5 as single shapes that hold the curves, the grid and the lettering together; not read.\nvbe_on_vs_ic: The sheet draws the base voltage in saturation only.\ncob_vs_vcb: The sheet draws no capacitance.\n')
ISF = dict(name='TO-220F (ISC)',body_mm=[10.05,15.0,4.5],pins=dict(zip('123','BCE')),loc='p. 1 pin list; same page: outline, read from the picture (middles of B 10.00-10.10, A 14.95-15.05 and C 4.40-4.60)',note='Through-hole; pitch 2.55.')
add('ISC','lcsc/C5128633',SPT2+'C5128633',dict(ISF,name='TO-220F (ISC TO-220Fa)',body_mm=[9.82,17.0,4.5],loc='p. 1 pin list; same page: outline, read from the picture (middles of B 9.54-10.10, A 16.85-17.15 and C 4.35-4.65)',note='Through-hole; pitch 2.54.'),'50 V 12 A NPN power transistor in TO-220F',"""L 1 ceo 50 cbo 60 ebo 6 ic 12000 icm 30000 ib 2000
T 1 pw //30 tj -55 150
H 2 V1 1000*:70//240 6000:40//
S 2 6000,300://.4
B 2 6000,300://1.2
C 2 ob 10:/180/
ft_MHz|2|/90/|1|IC 1 A, VCE 5 V; the sheet states no frequency
t_on_ns|2|/0.2/|1000|VCC 30 V, IB1 = IB2 = 0.3 A, RL 5 ohm
storage_time_ns|2|/1.0/|1000|VCC 30 V, IB1 = IB2 = 0.3 A, RL 5 ohm
fall_time_ns|2|/0.2/|1000|VCC 30 V, IB1 = IB2 = 0.3 A, RL 5 ohm
icbo_uA|2|//10|1|VCB 60 V, 25 C
iebo_uA|2|//10|1|VEB 6 V, 25 C""",[],'2SC3709A (ISC)',gaps=NOFIG+'theta_ja_K_W: The sheet gives a power rating at the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\ncib_pF: The sheet gives none.\n',notes=['Sold in gain groups O (70 to 140) and Y (120 to 240) at 1 A.'])
add('ISC','lcsc/C491428',SPT2+'C491428',ISF,'60 V 15 A PNP power transistor in TO-220F',"""L 1 ceo 60 cbo 100 ebo 7 ic 15000 icm 30000 ib 7500
T 1 pw //30 tj -55 150
pd_W|1|//2|1|TA 25 C; the sheet states no board
H 2 V2 1500:100// 3000*:100//400 8000:60//
S 2 8000,400://.3 12000,600://.5
B 2 8000,400://1.2 12000,600://1.5
icbo_uA|2|//10|1|VCB 60 V, 25 C
iebo_uA|2|//10|1|VEB 5 V, 25 C""",[],'2SA1744 (ISC)','P',gaps=NOFIG+NOSW+'theta_ja_K_W: The sheet gives power ratings only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n',notes=['Sold in gain groups M (100 to 200), L (150 to 300) and K (200 to 400) at 3 A.'])
add('ISC','lcsc/C5128643',SPT2+'C5128643',ISF,'800 V 3 A NPN high-voltage switching transistor in TO-220F',"""L 1 ceo 800 cbo 900 ebo 10 ic 3000 ib 1000
T 1 pw //40 jc //3.0 tj -55 150
H 2 V5 1000*:10//
S 2 1000,200://1
B 2 1000,200://1.5
t_on_ns|2|//1.0|1000|IC 2 A, IB1 0.4 A, IB2 0.8 A, RL 150 ohm
storage_time_ns|2|//4.0|1000|IC 2 A, IB1 0.4 A, IB2 0.8 A, RL 150 ohm
fall_time_ns|2|//0.8|1000|IC 2 A, IB1 0.4 A, IB2 0.8 A, RL 150 ohm
icbo_uA|2|//1.0|1000|VCB 900 V, 25 C
iebo_uA|2|//1.0|1000|VEB 10 V, 25 C""",[],'2SC3866 (ISC)',gaps=NOFIG+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n')
H89 = dict(J89,name='SOT-89 (Hottech)',loc='p. 1 drawing with the leads lettered; p. 3 outline, middles of D (4.4-4.6), E (2.3-2.6) and A (1.4-1.6); '+cut89(3)[1])
hot('C224202',H89,'80 V 1 A NPN transistor in SOT-89',f"""L 1 ceo 80 cbo 100 ebo 5 ic 1000 ib 100
ibm_A|1|//0.2|1|peak base current
T 1 pd //.5 ja //250 tj -55 150 | {AIR}
H 1 V2 5p:40// 150p*:63//250 500p:25//
S 1 500p,50://.5
O 1 V2 500p://1
F 1 10,5,100:/130/
I 1 cbo 60://100 ebo 5://100""",'BCX56 (Hottech)',figs=curves(2,'hfe@10 vces@30 vbes@10 vbeon@.6 cap',2,mv='vces'),gaps=NOSW+CAPFIG,notes=['Sold in gain groups H (63 to 250), K (63 to 160) and L (100 to 250) at 150 mA.'])
add('LGE','lcsc/C713685','20170701-P1',dict(J89,name='SOT-89 (LGE SOT-89-3L)'),'{v} V 1 A PNP transistor in SOT-89',f"""L 1 ceo {{v}} cbo {{cb}} ebo 5 ic 1000
T 1 pd //.5 ja //250 tj -55 150 | {AIR}
H 2 V2 5p:63// 150p*:63//250 500p:40//
S 2 500p,50://.5
O 2 V2 500p://1
F 2 10,5,100:/50/
I 2 cbo 30://100 ebo 5://100""",curves(3,'hfe@10 vbes@10 vces@10 ft cap vbeon@600',dict(hfe=2,ft=5),mv='vbes vces vbeon',ends=NEG(hfe=[('log',1,1000),('log',10,1000)],vbes=[('log',.1,1000),('lin',0,1000)],vces=[('log',.1,1000),('lin',0,400)],ft=[('lin',0,100),('lin',0,150)],cap=[('log',.1,20),('log',1,1000)],vbeon=[('lin',0,1000),('log',.1,1000)])),{'BCX51 (LGE)':dict(v=45,cb=45),'BCX52 (LGE)':dict(v=60,cb=60),'BCX53 (LGE)':dict(v=80,cb=100)},'P',gaps=NOSW+CAPFIG,notes=['Sold in gain groups 10 (63 to 160) and 16 (100 to 250) at 150 mA.'])
add('SPTECH','lcsc/C480241',SPT2+'C480241',SPT,'400 V 10 A NPN Darlington ignition transistor in TO-220',"""L 1 ceo 400 cbo 500 ebo 5 ic 10000 icm 15000 ib 1000
ibm_A|1|//5|1|peak base current
T 1 pw //125 jc //1.2 tj -65 150
H 2 V10 5000*:300//
S 2 7000*,70://1.6 8000,100://1.8
B 2 7000,70://2.2 8000,100://2.4
diode_vf_V|2|//2.5|1|diode from emitter to collector, IF 10 A
ices_uA|2|//0.1|1000|VCE 500 V, base shorted, 25 C
iebo_uA|2|//20|1000|VEB 5 V, 25 C, through the built-in base-emitter resistors""",[],'BU931T (SPTECH)',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C2907788',SPT2+'C2907788',SPTO3,'250 V 16 A NPN audio power transistor in TO-3',"""L 1 ceo 250 cbo 400 ebo 5 ic 16000 ib 5000
T 1 pw //250 jc //0.7 tj -65 200
H 2 V5 8000*:25//75 16000:8//
S 2 8000,800://1.4 16000,3200://4.0
O 2 V5 8000://2.2
F 2 1000,10,1:4//
iebo_uA|2|//0.1|1000|VEB 5 V, 25 C""",[],'MJ21194 (SPTECH)',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF: The sheet prints 300 pF in the column of the minima; not taken as a minimum or as a maximum.\ncib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C2907733',SPT2+'C2907733',SPT,'60 V 12 A PNP power transistor in TO-220',"""L 1 ceo 60 cbo 60 ces 60 ebo 5 ic 12000 ib 5000
T 1 pw //75 jc //1.67 ja //70 tj -65 150
H 2 V2 500*:40//400 2000:30// 4000@4:20//150 10000@4:5//
S 2 4000,400://1.0
O 2 V4 4000://1.5
ft_MHz|2|3//|1|IC 0.3 A, VCE 3 V; the sheet states no frequency
icbo_uA|2|//0.1|1000|VCB 60 V, 25 C
iebo_uA|2|//1.0|1000|VEB 5 V, 25 C""",[],'BD708 (SPTECH)','P',gaps=SPGAP+NOSW+'cob_pF cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C480234',SPT2+'C480234',SPTO3,'120 V 50 A NPN Darlington power transistor in TO-3',"""L 1 ceo 120 cbo 120 ebo 5 ic 50000 icm 100000 ib 2000
T 1 pw //300 jc //0.584 tj -55 200
H 2 V5 25000*:1000//18000 50000:400//
S 2 25000,250://2.5 50000,500://3.5
B 2 25000,250://3.0 50000,500://4.5
icbo_uA|2|//2.0|1000|VCB 120 V, 25 C
iebo_uA|2|//5.0|1000|VEB 5 V, 25 C""",[],'MJ11032 (SPTECH)',gaps=SPGAP+NOSW+'theta_ja_K_W: The sheet gives the resistance to the case only.\nvbe_on_V: The sheet gives the base voltage in saturation only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C2907716',SPT2+'C2907716',SPT,'100 V 8 A NPN Darlington power transistor in TO-220',"""L 1 ceo 100 cbo 120 ebo 5 ic 8000 icm 12000 ib 300
T 1 pw //62.5 jc //2 ja //62.5 tj -65 150
pd_W|1|//2|1|TA 25 C; the sheet states no board
H 2 V3 3000*:750//
S 2 3000*,12://2.0 5000,50://2.5
B 2 5000,50://3.0
O 2 V3 3000://2.5
icbo_uA|2|//0.2|1000|VCB 100 V, 25 C
iebo_uA|2|//5|1000|VEB 5 V, 25 C""",[],'BD649 (SPTECH)',gaps=SPGAP+NOSW+'ft_MHz cob_pF cib_pF: The sheet gives none.\n')
add('SPTECH','lcsc/C480232',SPT2+'C480232',SPN,'{v} V 25 A PNP power transistor in TO-3PN',"""L 1 ceo {v} ebo 5 ic 25000 icm 40000 ib 5000
vcer_max_V|1|//{r}|1|collector to emitter, 100 ohm base to emitter
T 1 pw //125 jc //1.0 tj -65 150
pd_W|1|//3|1|TA 25 C; the sheet states no board
H 2 V4 1500*:25// 15000:10// 25000:5//
S 2 15000,1500://1.8 25000,5000://4.0
O 2 V4 15000://2.0
t_on_ns|2|/0.2/|1000|IC 5 A, IB1 = IB2 = 0.5 A, VBE(off) -5 V, RL 5 ohm
t_off_ns|2|/0.4/|1000|IC 5 A, IB1 = IB2 = 0.5 A, VBE(off) -5 V, RL 5 ohm
ices_uA|2|//0.7|1000|VCE {r} V, base shorted, 25 C
iebo_uA|2|//1.0|1000|VEB 5 V, 25 C""",[],{'BD250 (SPTECH)':dict(v=45,r=55),'BD250A (SPTECH)':dict(v=60,r=70),'BD250B (SPTECH)':dict(v=80,r=90),'BD250C (SPTECH)':dict(v=100,r=115)},'P',gaps=NOFIG+TOTALS2+'theta_ja_K_W: The sheet gives the resistance to the case and power ratings only.\nft_MHz cob_pF cib_pF: The sheet gives none.\n')
di('C92166','DS33666 Rev. 3-2, October 2014',d23(6),'50 V 5 A low-saturation NPN transistor in SOT-23',"""L 2 ceo 50 cbo 80 ebo 7 ic 5000 icm 12000 ib 1200
vcev_max_V|2|//80|1|collector to emitter, base reverse biased
T 2 pd //1.0 ja //125 js //57 tj -55 150 | FR-4 board 18 x 18 mm, 2 oz copper
pd_30mm_W|2|//1.2|1|TA 25 C, 30 x 30 mm, 2 oz copper
theta_ja_30mm_K_W|2|//104|1|junction to ambient, 30 x 30 mm, 2 oz copper
I 4 cbo 60://20 ebo 6://10
H 4 V2 10p:190/300/ 500p*:200/350/560 2000p:200/340/ 5000p:80/125/
S 4 1000p,100:/.03/.04 100p,5:/.013/.018 2000p,40:/.08/.11 5000p,250:/.135/.17
B 4 5000p,250:/.92/1.0 2000p,40:/.8/.9
O 4 V2 5000p:/.83/.93
C 4 ob 10:/29/
F 4 500,10,50:/125/
W 4 typ 16 27 468 44 | VCC 12 V, IC 2.5 A, IB1 125 mA | VCC 12 V, IC 2.5 A, IB1 = IB2 = 125 mA""",'ZXTN2031FTA',figs=[G('vces',5,1,10,'100 . -55',5,(D(.01,20),flat(0,.6)),label='VCE(SAT) v IC',x=1),G('hfe',5,2,2,'100 . -55',.1,(D(.001,20),flat(0,440)),label='hFE v IC, axis of the typical gain',x=1),G('vbes',5,3,10,'-55 . 100',.1,(D(.001,20),flat(.3,1.2)),label='VBE(SAT) v IC',x=1),G('vbeon',5,4,2,'-55 . 100',.1,(D(.001,20),flat(.3,1.2)),label='VBE(ON) v IC',x=1)],gaps=NOCAP+'cob_vs_vcb: The sheet draws no capacitance.')
di('C116737','DS33088 Rev. 8-2, July 2023',d23(6),'400 V 225 mA NPN high-voltage transistor in SOT-23',f"""L 2 ceo 400 cbo 400 ebo 7 ic 225 icm 1000 ib 200
{FM.format(jl='js //197')}
I 4 cbo 320://100 ebo 5.6://100 ces 320://100
H 4 V10 1p:100// 50p*:100//300 100p:15//
S 4 20p,2://.2 50p,6://.5
B 4 50p,5://.9
O 4 V10 50p://.9
C 4 ob 20://5
F 4 10,20,20:50//
t_on_ns|4|/135/|1|VCE 100 V, IC 50 mA, IB1 5 mA, IB2 10 mA
t_off_ns|4|/2260/|1|VCE 100 V, IC 50 mA, IB1 5 mA, IB2 10 mA""",'FMMT458TA',gaps=PICS+TOTALS+NOCAP)
di('C74079','DS31924 Rev. 5-2, January 2021',d23(6,True),'20 V 1.5 A low-saturation PNP transistor in SOT-23',"""L 2 ceo 20 cbo 20 ebo 7 ic 1500 icm 6000 ib 500
T 2 pd //.625 ja //200 js //194 tj -55 150 | FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 15://100 ebo 4://100 ces 15://100
H 4 V2 10p:300/475/ 100p*:300/450/ 2000p:150/230/ 4000p:35/70/ 6000p:15/30/
S 4 1000p,20:/.13/.2 100p,10:/.016/.04 1500p,50:/.145/.22
B 4 1500p,50:/.87/1.0
O 4 V2 2000p:/.81/1.0
C 4 ob 10:/34/43
F 4 50,10,100:150/180/
t_on_ns|4|/68/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 20 mA
t_off_ns|4|/270/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 20 mA""",'FMMT718TA','P',gaps=PICS+TOTALS+NOCAP)
fmmt('C47296','DS33096 Rev. 5-2, January 2016','FMMT495TA',False,150,170,7,150,PICS+FMN,dn=False,table="""I 4 cbo 150://100 ebo 5://100 ces 150://100
H 4 V10 1p:100// 250p*:100//300 500p:50// 1000p:10//
S 4 250p,25://.2 500p,50://.3
B 4 500p,50://1.0
O 4 V10 500p://1.0
C 4 ob 10://10
F 4 50,10,100:100//""")
di('C445512','DS33701 Rev. 2-2, May 2018',d23(6),'60 V 3.5 A low-saturation NPN transistor in SOT-23',"""L 2 ceo 60 cbo 150 ebo 7 ic 3500 icm 10000 ib 200
vcex_max_V|2|//150|1|collector to emitter, -1 V < VBE < 0.25 V
veco_max_V|2|//6|1|emitter to collector, base open
T 2 pd //.73 ja //171 tj -55 150 | FR-4 board 15 x 15 mm, 1 oz copper
pd_25mm_W|2|//1.05|1|TA 25 C, 25 x 25 mm, 2 oz copper
theta_ja_25mm_K_W|2|//119|1|junction to ambient, 25 x 25 mm, 2 oz copper
pd_50mm_W|2|//1.25|1|TA 25 C, 50 x 50 mm, 2 oz copper
theta_ja_50mm_K_W|2|//100|1|junction to ambient, 50 x 50 mm, 2 oz copper
I 4 cbo 120://50 ebo 5.6://50
H 4 V2 10p*:100/200/300 1000p:90/180/ 3500p:25/40/
S 4 1000p,100:/.05/.065 500p,50:/.033/.04 500p,10:/.073/.095 3500p,350:/.15/.175
C 4 ob 10:/11.5/20
F 4 100,5,100:/185/
t_on_ns|4|/34/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|4|/566/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA""",'ZXTN25060BFHTA',figs=[G('vces',5,1,10,'150 100 . -55',2,(D(.01,10),flat(0,.5)),label='VCE(SAT) v IC',x=1),G('hfe',5,2,2,'150 100 . -55',.1,(D(.001,20),flat(0,1.7)),label='hFE v IC, axis of the typical gain (225 x the normalised gain)',x=1,y=225),G('vbes',5,3,10,'-55 . 100 150',.1,(D(.001,10),flat(.3,1.2)),label='VBE(SAT) v IC',x=1),G('vbeon',5,4,2,'-55 . 100 150',.1,(D(.001,20),flat(.2,1.1)),label='VBE(ON) v IC',x=1)],gaps=TOTALS+NOCAP+'cob_vs_vcb: The sheet draws no capacitance.\nvbe_on_V: The sheet prints 865 mV typical and 950 mV maximum at a collector current of 3.5 mA, which its own curve contradicts (3.5 A is likely meant); not taken. The typical curve is in vbe_on_vs_ic.\n')
di('C5245507','DS33102 Rev. 7-2, January 2016',d23(6),'500 V 150 mA PNP high-voltage transistor in SOT-23',f"""L 2 ceo 500 cbo 500 ebo 7 ic 150 icm 500
{FM.format(jl='js //194')}
I 4 cbo 500://100 ebo 5://100
H 4 V10 1p:100//300 50p*:80//300 100p:/15/
S 4 20p,2://.2 50p,10://.5
B 4 50p,10://.9
O 4 V10 50p://.9
C 4 ob 20://8
F 4 10,20,50:60//
t_on_ns|4|/110/|1|VCE 100 V, IC 50 mA, IB1 5 mA, IB2 10 mA
t_off_ns|4|/1.5/|1000|VCE 100 V, IC 50 mA, IB1 5 mA, IB2 10 mA""",'FMMT560TA','P',gaps=PICS+TOTALS+NOCAP)
di('C47297','DS33110 Rev. 5-2, December 2012',d23(6),'125 V 1 A low-saturation NPN transistor in SOT-23',"""L 2 ceo 125 cbo 125 ebo 7 ic 1000 icm 3000 ib 500
T 2 pd //.625 ja //200 js //194 tj -55 150 | FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 100://100 ebo 6://100 ces 100://100
H 4 V10 10p:200/400/ 200p*:300/450/ 1000p:100/140/ 3000p:/18/
S 4 500p,50:/.07/.15 100p,10:/.026/.05 1000p,50:/.165/.25
B 4 1000p,50:/.85/1.0
O 4 V10 1000p:/.70/1.0
C 4 ob 10:/7/15
F 4 50,10,100:100/155/
t_on_ns|4|/60/|1|VCC 50 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|4|/1300/|1|VCC 50 V, IC 500 mA, IB1 = IB2 = 50 mA""",'FMMT624TA',gaps=PICS+TOTALS+NOCAP)
N89 = lambda outline:{**M89,'loc':f'p. {outline} outline (middles); p. 2 pinning'}
P6 = """pd_6cm2_W|{pp}|//{p6}|1|TA 25 C, FR-4 board, collector pad 6 cm2
theta_ja_6cm2_K_W|{pt}|//{r6}|1|junction to ambient, FR-4 board, collector pad 6 cm2
"""
nx('C551856','14 February 2024',N89(10),'80 V 4 A low-saturation PNP transistor in SOT-89',f"""L 3 ceo 80 cbo 80 ebo 5 ic 4000 icm 8000 | single pulse, 1 ms or less
T 3 pd //.6 tj - 150 | {FN}
T 4 ja //208 js //20 | {FN}
"""+P6.format(pp=3,pt=4,p6=1.65,r6=76)+"""H 6 V2 500p*:200/280/ 1000p:150/240/ 2000p:120/190/ 4000p:60/100/ 5000p:45/70/
S 6 1000p,50:/.07/.1 500p,50:/.036/.05
B 6 1000p,100:/.81/.9 4000p,400:/.93/1.05
O 6 V2 2000p:/.78/.85
F 7 100,10,100:/100/
C 7 ob 10:/65/90
I 6 cbo 80://100 ebo 5://100
W 6 typ 15 85 185 100 | VCC 12.5 V, IC 3 A, IB1 150 mA | VCC 12.5 V, IC 3 A, IB1 = IB2 = 150 mA""",'PBSS305PX','P',figs=[nfig('hfe',5,7,2,2,(0,600),(-1,4),temps='100 . -55'),nfig('vbeon',7,7,4,2,('flat',0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',10,8,2,10,('log',-3,1),(-1,4),temps='x x .')],gaps=NOCAP+NLAND89)
nx('C551858','14 February 2024',N89(10),'100 V 4.5 A low-saturation NPN transistor in SOT-89',f"""L 3 ceo 100 cbo 100 ebo 5 ic 4500 icm 9000 | single pulse, 1 ms or less
T 3 pd //.6 tj - 150 | {FN}
T 4 ja //208 js //20 | {FN}
"""+P6.format(pp=3,pt=4,p6=1.65,r6=76)+"""H 6 V2 500p*:200/330/ 1000p:150/270/ 2000p:100/175/ 4000p:50/85/ 5000p:40/70/
S 6 1000p,50:/.053/.075 500p,50:/.027/.04 4000p,200:/.16/.225
B 6 1000p,100:/.81/.9 4000p,400:/.94/1.05
O 6 V2 2000p:/.78/.85
F 6 100,10,100:/110/
C 6 ob 10:/23/40
I 6 cbo 80://100 ebo 5://100
W 6 typ 15 315 240 290 | VCC 12.5 V, IC 3 A, IB1 150 mA | VCC 12.5 V, IC 3 A, IB1 = IB2 = 150 mA""",'PBSS306NX',figs=[nfig('hfe',5,7,1,2,(0,600),(-1,4),temps='100 . -55'),nfig('vbeon',7,7,3,2,(0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',10,8,2,10,('log',-3,1),(-1,4),temps='x x .')],gaps=NOCAP+NLAND89)
nx('C551995','8 November 2004',N89(12),'80 V 4 A low-saturation PNP transistor in SOT-89',f"""L 4 ceo 80 cbo 80 ebo 5 ic 4000 icm 10000 ib 1000 | 1 ms or less
T 4 pd //.55 tj - 150 | {FN}
T 6 ja //225 js //16 | {FN}
pd_1cm2_W|4|//1|1|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|6|//125|1|junction to ambient, FR-4 board, collector pad 1 cm2
"""+P6.format(pp=4,pt=6,p6=1.4,r6=90)+"""H 8 V2 500*:200/300/ 1000p:180/280/ 2000p:150/240/ 4000p:80/150/
S 8 1000,50:/.07/.105 500,50:/.035/.055 2000,40:/.17/.25 4000p,200:/.22/.34 5000p,500:/.25/.38
B 8 1000,50:/.81/.9 500,50:/.77/.85 4000p,400:/.93/1.0
O 8 V2 2000:/.76/.85
F 8 100,10,100:100/125/
C 8 ob 10:/60/90
I 8 cbo 80://100 ces 60://100 ebo 5://100""",'PBSS5480X','P',figs=[nfig('hfe',8,9,2,2,(0,600),(-1,4),temps='100 . -55'),nfig('vbeon',7,9,1,2,('flat',0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',11,10,1,10,('log',-3,0),(-1,4),temps='x x .')],gaps=NOSW+NOCAP+NLAND89)
P1 = """ic_1cm2_A|{pp}|//{i1}|1|continuous, FR-4 board, collector pad 1 cm2
pd_1cm2_W|{pp}|//{p1}|.001|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|{pt}|//{r1}|1|junction to ambient, FR-4 board, collector pad 1 cm2
"""
nx('C139609','4 October 2023',n23(7,8),'60 V 1 A low-saturation PNP transistor in SOT-23',f"""L 3 ceo 60 cbo 80 ebo 5 ic 900 icm 2000 ib 300 | 1 ms, limited by the junction temperature
T 3 pd //.27 tj - 150 | {FN}
T 4 ja //465 | {FN}
"""+P1.format(pp=3,pt=4,i1=1,p1=400,r1=312)+"""H 5 V5 1:200/350/ 500p*:150/250/ 1000p:100/160/
S 5 500,50:/.12/.175 100,1:/.11/.16 1000p,100:/.22/.33
B 5 1000,50:/.95/1.1
O 5 V5 1000:/.82/.9
F 5 50,10,100:150/220/
C 5 ob 10:/9/15
I 5 cbo 60://100 ces 60://100 ebo 5://100""",'PBSS5160T','P',figs=[nfig('hfe',3,5,2,5,(0,600),(-1,4),temps='100 . -55'),nfig('vbeon',5,6,1,5,('flat',0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',8,6,4,10,('log',-3,0),(-1,4),temps='100 . -55',at=10)],gaps=NOSW+NOCAP)
nx('C426841','1 April 2023',n23(8,9),'60 V 1 A low-saturation NPN transistor in SOT-23',f"""L 3 ceo 60 cbo 80 ebo 5 ic 900 icm 2000 ib 300 | 1 ms, limited by the junction temperature
T 3 pd //.27 tj - 150 | {FN}
T 4 ja //465 | {FN}
"""+P1.format(pp=3,pt=4,i1=1,p1=400,r1=312)+"""H 5 V5 1:250/400/ 500p*:200/350/ 1000p:100/150/
S 5 500,50:/.11/.14 100,1:/.09/.11 1000p,100:/.2/.25
B 5 1000,50:/.95/1.1
O 5 V5 1000:/.82/.9
F 5 50,10,100:150/220/
C 5 ob 10:/5.5/10
I 5 cbo 60://100 ces 60://100 ebo 5://100""",'PBSS4160T',figs=[nfig('hfe',3,5,2,5,(0,800),(-1,4),temps='100 . -55'),nfig('vbeon',4,5,3,5,(0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',5,6,1,10,('log',-3,0),(-1,4),temps='100 . -55',at=100)],gaps=NOSW+NOCAP)
nx('C182379','11 December 2012',N89(10),'60 V 6.2 A low-saturation NPN transistor in SOT-89',f"""L 2 ceo 60 cbo 60 ebo 5 ic 6200 icm 15000 ib 1000 | single pulse, 1 ms or less
T 2 pd //.6 | {FN}
T 3 ja //210 js //20 tj - 150 | {FN}
pd_6cm2_W|2|//1650|.001|TA 25 C, FR-4 board, collector pad 6 cm2
theta_ja_6cm2_K_W|3|//75|1|junction to ambient, FR-4 board, collector pad 6 cm2
H 5 V2 500p*:300/500/ 1000p:300/500/ 2000p:250/450/ 4000p:150/250/ 6000p:75/120/
S 5 1000p,50:/.035/.05
vce_sat_2A_V|6|/95/145|.001|IC 2 A, IB 40 mA, pulsed
vce_sat_4A_V|6|/110/150|.001|IC 4 A, IB 200 mA, pulsed
vce_sat_6A_V|6|/150/210|.001|IC 6 A, IB 300 mA, pulsed
B 6 1000p,100:/.82/.9 4000p,400:/.92/1.05
O 6 V2 2000p:/.75/.85
F 6 100,10,100:/130/
C 6 ob 10:/35/
I 5 cbo 60://100 ces 48://100 ebo 5://100
W 6 typ 35 65 1050 220 | VCC 12.5 V, IC 1 A, IB1 50 mA | VCC 12.5 V, IC 1 A, IB1 = IB2 = 50 mA""",'PBSS4041NX',figs=[nfig('hfe',5,7,1,2,(0,1000),(-1,5),temps='100 . -55'),nfig('vbeon',7,7,3,2,(.2,1.4),(-1,5),temps='-55 . 100'),nfig('vces',10,8,2,10,('log',-3,0),(-1,5),temps='x x .')],gaps=NOCAP+NLAND89)
nx('C75550','28 September 2023',n23(9,10),'100 V 1 A low-saturation NPN transistor in SOT-23',f"""L 2 ceo 100 cbo 120 ebo 5 ic 1000 icm 3000 ib 300 | single pulse, 1 ms or less
T 2 pd //.3 tj - 150 | {FN}
T 3 ja //417 | {FN}
pd_1cm2_W|2|//480|.001|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|3|//260|1|junction to ambient, FR-4 board, collector pad 1 cm2
H 5 V10 1:150// 250*:150//500 500p:100// 1000p:80//
S 5 500,50://.12 100,10://.04 1000p,100://.2
B 5 1000,100://1.05
O 5 V10 1000://.9
F 5 50,10,100:100//
C 5 ob 10://7.5
I 5 cbo 80://100 ces 80://100 ebo 5://100""",'PBSS8110T',figs=[nfig('hfe',4,6,1,10,(0,600),(-1,4),temps='100 . -55'),nfig('vbeon',5,6,2,10,(0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',6,6,3,10,('log',-2,0),(-1,4),temps='100 . -55',at=100)],gaps=NOSW+NOCAP)
VBT = 'vbe_on_V: Not in the table; the typical curve is in vbe_on_vs_ic.\n'
nx('C8670','Rev. 06, 2 March 2010',dict(n23(7,7),lands_mm=None),'40 V 200 mA PNP switching transistor in SOT-23',f"""L 2 ceo 40 cbo 40 ebo 6 ic 200 icm 200
T 2 pd //.25 tj - 150 | FR-4 board
T 3 ja //500 | FR-4 board
H 3 V1 .1:60// 1:80// 10*:100//300 50:60// 100:30//
S 3 10,1://.25 50,5://.4
B 3 10,1://.85 50,5://.95
C 3 ob 5://4.5 ib .5://10
F 3 10,20,100:250//
I 3 cbo 30://50 ebo 6://50
W 3 max 35 35 225 75 | IC 10 mA, IB on 1 mA, off -1 mA | IC 10 mA, IB on 1 mA, off -1 mA
nf_dB|3|//4|1|IC 0.1 mA, VCE 5 V, RS 1 k ohm, 10 Hz to 15.7 kHz""",'PMBT3906','P',figs=[nfig('hfe',1,4,0,1,(0,600)),nfig('vbeon',3,4,2,1,('flat',200,1200),y=.001),nfig('vbes',4,4,3,10,('flat',200,1200),y=.001),nfig('vces',5,5,0,10,('log',1,3),y=.001)],gaps=VBT+NOLAND)
SHEETS[-1]['package'].pop('lands_mm')
SHEETS[-1]['package']['loc'] = 'p. 7 outline (body middles, height maximum); p. 1 pinning'
SHEETS[-1]['package']['note'] = 'Pins 1 and 2 on the lower side, 3 above.'
nx('C23869','27 July 2022',n23(6,7),'40 V 600 mA NPN switching transistor in SOT-23',f"""L 2 ceo 40 cbo 75 ebo 6 ic 600 icm 800
T 2 pd //.25 tj - 150 | {FN}
T 3 ja //500 | {FN}
H 4 V10 .1:35// 1:50// 10:75// 150p*:100//300 500p:40//
S 4 150p,15://.3 500p,50://1
B 4 150p,15:.6//1.2 500p,50://2
C 4 ob 10://8 ib .5://25
F 4 20,20,100:300//
I 4 cbo 60://10 ebo 5://10
W 4 max 15 20 200 60 | IC 150 mA, IB on 15 mA, off -15 mA | IC 150 mA, IB on 15 mA, off -15 mA
nf_dB|4|//4|1|IC 0.1 mA, VCE 5 V, RS 1 k ohm, 1 kHz""",'PMBT2222A',figs=[nfig('hfe',2,5,1,10,(0,1000)),nfig('vbeon',3,5,2,10,('flat',.2,1)),nfig('vbes',4,5,3,10,('flat',.2,1.2)),nfig('vces',5,5,4,10,('log',-2,0),at=.2)],gaps=VBT)
nx('C135818','16 May 2022',N89(8),'50 V 3 A low-saturation NPN transistor in SOT-89',f"""L 2 ceo 50 cbo 50 ebo 5 ic 3000 icm 5000 ib 500 | limited by the junction temperature
T 2 pd //.55 tj - 150 | {FN}
T 3 ja //225 js //16 | {FN}
pd_1cm2_W|2|//1|1|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|3|//125|1|junction to ambient, FR-4 board, collector pad 1 cm2
"""+P6.format(pp=2,pt=3,p6=1.4,r6=90)+"""H 5 V2 100p:300// 500p:300// 1000p*:300//700 2000p:200// 3000p:100//
S 5 500,50://.08 1000,50://.16 2000p,100://.28 3000p,300://.37
B 5 2000,100://1.1 3000p,300://1.2
O 5 V2 1000://1.1
F 5 100,5,100:100//
C 5 ob 10://25
I 5 cbo 50://100 ces 50://100 ebo 5://100""",'PBSS4350X',figs=[nfig('hfe',8,6,4,2,(0,800),(-1,4),temps='100 . -55'),nfig('vbeon',7,6,3,2,(0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',11,7,3,10,('log',-3,0),(-1,4),temps='x x .'),nfig('vbes',12,7,4,20,('flat',.2,1.4),(-1,4),temps='-55 . 100')],gaps=NOSW+NOCAP+NLAND89)
nx('C551866','11 December 2012',N89(10),'20 V 7 A low-saturation NPN transistor in SOT-89',f"""L 2 ceo 20 cbo 20 ebo 5 ic 7000 icm 15000 ib 1000 | single pulse, 1 ms or less
T 2 pd //.6 | {FN}
T 3 tj - 150 ja //210 js //20 | {FN}
"""+P6.format(pp=2,pt=3,p6=1.65,r6=75)+"""H 5 V2 500p*:300/550/ 1000p:300/550/ 2000p:300/500/ 4000p:250/450/ 8000p:100/200/
S 5 1000p,50:/.025/.038
vce_sat_2A_V|6|/.048/.075|1|IC 2 A, IB 40 mA, pulsed
vce_sat_4A_V|6|/.078/.12|1|IC 4 A, IB 200 mA, pulsed
vce_sat_7A_V|6|/.137/.21|1|IC 7 A, IB 350 mA, pulsed
B 6 1000p,100:/.82/.9 4000p,400:/.92/1.05
O 6 V2 2000p:/.74/.85
F 6 100,10,100:/115/
C 6 ob 10:/85/
I 5 cbo 20://100 ces 16://100 ebo 5://100
W 6 typ 40 40 650 75 | VCC 12.5 V, IC 1 A, IB1 50 mA | VCC 12.5 V, IC 1 A, IB1 = IB2 = 50 mA""",'PBSS4021NX',figs=[nfig('hfe',5,7,1,2,(0,1000),(-1,5),temps='100 . -55'),nfig('vbeon',7,7,3,2,(0,1.2),(-1,5),temps='-55 . 100'),nfig('vbes',8,7,4,20,('flat',.2,1.4),(-1,5),temps='-55 . 100'),nfig('vces',9,8,1,20,('log',-3,0),(-1,5),temps='100 . -55',at=8000)],gaps=NOCAP+NLAND89)
nx('C551944','15 April 2020',N89(9),'40 V 4 A low-saturation NPN transistor in SOT-89',f"""L 3 ceo 40 cbo 40 ebo 6 ic 4000 icm 10000 ib 1000 | single pulse, 10 ms or less
T 3 pd //.55 tj - 150 | {FN}
T 4 ja //225 js //16 | {FN}
pd_1cm2_W|3|//1|1|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|4|//125|1|junction to ambient, FR-4 board, collector pad 1 cm2
"""+P6.format(pp=3,pt=4,p6=1.4,r6=90)+"""H 6 V2 500*:300// 1000p:300// 2000p:250// 5000p:100//
S 6 500,5://.09 1000,10://.12 2000p,200://.15 4000p,200://.29 5000p,500://.355
B 6 4000p,200://1.1 5000p,500://1.2
O 6 V2 2000p://1.1
F 6 100,10,100:70//
C 6 ob 10://75
I 6 cbo 30://100 ces 30://100 ebo 5://100""",'PBSS4540X',figs=[nfig('hfe',5,7,1,2,(0,800),(-1,4),temps='100 . -55'),nfig('vbeon',6,7,2,2,(0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',7,7,3,20,('log',-3,0),(-1,4),temps='100 . -55',at=2000),nfig('vbes',9,8,1,20,('log',-1,1),(-1,4),temps='-55 . 100')],gaps=NOSW+NOCAP+NLAND89)
nx('C551988','16 May 2022',N89(8),'50 V 3 A low-saturation PNP transistor in SOT-89',f"""L 2 ceo 50 cbo 50 ebo 5 ic 3000 icm 5000 ib 500 | limited by the junction temperature
T 2 pd //.55 tj - 150 | {FN}
T 3 ja //225 js //16 | {FN}
pd_1cm2_W|2|//1|1|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|3|//125|1|junction to ambient, FR-4 board, collector pad 1 cm2
"""+P6.format(pp=2,pt=3,p6=1.4,r6=90)+"""H 5 V2 100p:200// 500p:200// 1000p*:200//450 2000p:130// 3000p:80//
S 5 500,50://.09 1000,50://.18 2000,100://.32 3000p,300://.39
B 5 2000,100://1.1 3000p,300://1.2
O 5 V2 1000://1.1
F 5 100,5,100:100//
C 5 ob 10://35
I 5 cbo 50://100 ces 50://100 ebo 5://100""",'PBSS5350X','P',figs=[nfig('hfe',8,6,4,2,(0,600),(-1,4),temps='100 . -55'),nfig('vbeon',7,6,3,2,('flat',0,1.2),(-1,4),temps='-55 . 100'),nfig('vces',10,7,2,20,('log',-3,0),(-1,4),temps='100 . -55',at=1000),nfig('vbes',12,7,4,20,('flat',.2,1.2),(-1,4),temps='-55 . 100')],gaps=NOSW+NOCAP+NLAND89)
Z35 = """H 5 V2 500*:200// 1000p:200// 2000p:100//
S 5 500,50://.1 1000,50://.18 2000p,200://.3
B 5 2000p,200://1.2
O 5 V2 1000p://1.1
F 5 100,5,100:100//
C 6 ob 10://40
I 5 cbo 50://100 ebo 5://100"""
nx('C49692','12 October 2023',N223(8,8),'50 V 3 A low-saturation PNP transistor in SOT-223',f"""L 3 ceo 50 cbo 60 ebo 6 ic 3000 icm 5000 | single pulse, 1 ms or less
T 3 pd //.65 tj - 150 | FR-4 board, 35 um single-sided copper, standard footprint
T 4 ja //192 js //16 | FR-4 board, 35 um single-sided copper, standard footprint
pd_1cm2_W|3|//1|1|TA 25 C, FR-4 board, 35 um copper, collector pad 1 cm2
theta_ja_1cm2_K_W|4|//125|1|junction to ambient, FR-4 board, 35 um copper, collector pad 1 cm2
"""+P6.format(pp=3,pt=4,p6=1.35,r6=92)+Z35,'PBSS5350Z','P',figs=[nfig('hfe',5,6,2,2,(0,1000),(-1,4)),nfig('vbeon',6,6,3,2,('flat',0,1.2),(-1,4)),nfig('vces',7,6,4,10,('log',0,3),(-1,4),y=.001,at=1000),nfig('vbes',8,6,5,10,('flat',.2,1.4),(-1,4))],gaps=NOSW+NOCAP)
nx('C551985','1 January 2023',six('SOT-457 (Nexperia SOT457, SC-74, TSOP6)',[2.9,1.5,1.1],(.55,.8),2.4,.95,'p. 6 reflow footprint: solder lands 0.55 x 0.8, pitch 0.95, rows 2.4 apart; p. 5 outline (body middles, height maximum); p. 1 pinning','C C B E C C'),'50 V 3 A low-saturation PNP transistor in SOT-457',"""L 2 ceo 50 cbo 60 ebo 6 ic 3000 icm 5000 
T 2 pd //.6 tj - 150 ja //208 | FR-4 board, single-sided copper, collector pad 1 cm2
"""+P6.format(pp=2,pt=2,p6=.75,r6=160)+Z35.replace('H 5','H 3').replace('S 5','S 3').replace('B 5','B 3').replace('O 5','O 3').replace('F 5 100','F 3 100').replace('C 6','C 3').replace('I 5','I 3'),'PBSS5350D','P',figs=[nfig('hfe',1,3,2,2,(0,1000),(-1,4)),nfig('vbeon',4,4,2,2,('flat',0,1.2),(-1,4)),nfig('vces',6,4,4,10,('log',0,3),(-1,4),y=.001,at=1000),nfig('vbes',5,4,3,10,('flat',.2,1.4),(-1,4))],gaps=NOSW+NOCAP)
nx('C179405','1 January 2023',n23(7,8),'50 V 2 A low-saturation PNP transistor in SOT-23',f"""L 3 ceo 50 cbo 50 ebo 5 ic 2000 icm 5000 ib 500 | single pulse, 1 ms or less
T 3 pd //.3 tj - 150 ja //417 | {FN}
theta_js_K_W|3|/75/|1|junction to solder point
pd_1cm2_W|3|//480|.001|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|3|//260|1|junction to ambient, FR-4 board, collector pad 1 cm2
H 4 V2 100p:200// 500p*:200// 1000p:200// 2000p:130// 3000p:80//
S 4 500p,50://.09 1000p,50://.18 2000p,100://.32 3000p,300://.39
B 4 2000p,100://1.1 3000p,300://1.2
O 4 V2 1000p://1.2
F 4 100,5,100:100//
C 4 ob 10://35
I 4 cbo 50://100 ebo 5://100""",'PBSS5350T','P',figs=[nfig('hfe',1,5,1,2,(0,1000),(-1,4)),nfig('vbeon',2,5,2,2,('flat',0,1200),(-1,4),y=.001),nfig('vbes',3,5,3,10,('flat',100,1300),(-1,4),y=.001),nfig('vces',5,6,1,10,('log',0,3),(-1,4),y=.001,at=1000)],gaps=NOSW+NOCAP)
nx('C513117','14 November 2001',dict(name='SOT-223 (Nexperia SOT223, SC-73)',body_mm=[6.5,3.5,1.65],pins={'1':'B','2':'C','3':'E','4':'C (tab)'},loc='p. 8 outline (middles of D 6.3-6.7, E 3.3-3.7 and A 1.5-1.8); p. 3 pinning'),'40 V 5 A low-saturation NPN transistor in SOT-223',"""L 4 ceo 40 cbo 40 ebo 6 ic 5000 icm 10000
T 4 pd //1.35 tj - 150 ja //92 | board with single-sided copper, collector pad 1 cm2
"""+P6.format(pp=4,pt=4,p6=2,r6=62.5).replace('FR-4 board','board with single-sided copper')+"""H 5 V2 500*:300/500/ 1000p:300/500/ 2000p:250/450/ 5000p:100/300/
S 5 500,5:/.05/.09 1000,10:/.075/.12 2000,200:/.09/.15 5000,500:/.21/.355
B 5 5000,500:/1.1/1.3
O 5 V2 2000:/.8/1.1
F 5 100,10,100:70/130/
C 5 ob 10:/60/75
I 5 cbo 30://100 ebo 5://100""",'PBSS4540Z',figs=[nfig('hfe',2,6,0,2,(0,1000),(0,4)),nfig('vbeon',3,6,1,2,('flat',0,1200),(-1,4),y=.001),nfig('vces',4,6,2,20,('log',0,3),(-1,4),y=.001,at=2000),nfig('vbes',6,7,0,20,('flat',100,1300),(-1,4),y=.001)],gaps=NOSW+NOCAP+NOLAND)
nx('C92221','Rev. 11, 1 July 2022',N223(9,8),'80 V 1 A NPN medium-power transistor in SOT-223',f"""L 3 ceo 80 cbo 100 ebo 5 ic 1000 icm 2000 ib 300 | single pulse, 1 ms or less
T 3 pd //.65 tj - 150 | {FN}
T 4 ja //192 js //16 | {FN}
pd_1cm2_W|3|//1|1|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|4|//125|1|junction to ambient, FR-4 board, collector pad 1 cm2
"""+P6.format(pp=3,pt=4,p6=1.35,r6=93)+"""H 6 V2 5p:63// 150{p}*:{h} 500{p}:40//
S 6 500p,50://.5
O 6 V2 500p://1
F 6 50,5,100:100/180/
C 6 ob 10:/6/
I 6 cbo 30://100 ebo 5://100""",{'BCP56 (Nexperia)':dict(h='63//250',p='p'),'BCP56-10 (Nexperia)':dict(h='63//160',p='p'),'BCP56-16 (Nexperia)':dict(h='100//250',p='')},figs=[nfig('vbeon',7,7,3,2,(0,1.2),(-1,4),temps='-55 . 100')],gaps=NOSW+NOCAP+'hfe_vs_ic: The figure of p. 7 does not say which gain group it shows; not taken over.\nvce_sat_vs_ic: The figure of p. 7 names a collector-emitter voltage of 2 V instead of a gain; not taken over.\n')
T3PL = dict(name='TO-3PL (Toshiba 2-21F1A, TO-264)',body_mm=[20.5,26.0,5.2],pins={'1':'B','2':'C','3':'E'},loc='p. 1 drawing and pin list (width and thickness are maxima, height 25.5-26.5)',note='Through-hole; the collector is also the heat sink; 1 to 3 from left to right in the front view, pitch 5.45.')
for c,m,pol,what,cob,ib in (('C146457','TTC5200','','NPN',145,' ib 1500'),('C282420','TTA1943','P','PNP',240,' ib 1500')):
    add('Toshiba','lcsc/'+c,'2013-11-01',T3PL,f'230 V 15 A {what} audio power transistor in TO-3PL',f"""L 1 ceo 230 cbo 230 ebo 5 ic 15000{ib}
T 1 pw //150 tj - 150
H 2 V5 1000*:80//160 7000:35//
S 2 8000,800://3
O 2 V5 7000://1.5
ft_MHz|2|/30/|1|IC 1 A, VCE 5 V; the sheet states no frequency
C 2 ob 10:/{cob}/
I 2 cbo 230://5000 ebo 5://5000""",[G('hfe',3,1,5,'100 . -55',.05,(('log!',.001,100),('log!',1,1000)),label='hFE - IC',x=1)]+([G('vbeon',3,4,5,'100 . -55',1,(flat(0,2.4),flat(0,16)),label='IC - VBE',x=1,swap=True)] if pol else []),m,*([pol] if pol else []),gaps='theta_ja_K_W: The sheet gives a power rating at the case only.\ncib_pF: The sheet gives none.\n'+NOSW+NOCURVE+'vce_sat_vs_ic: Drawn (p. 3), the curves cross and cannot be told apart; not taken over.\n'+('' if pol else 'vbe_on_vs_ic: Drawn (p. 3), the curves cross and cannot be told apart; not taken over.\n'))
add('Taiwan Semiconductor','lcsc/C19852805','DS_S1502001 Version A15',sot23('SOT-23 (Taiwan Semiconductor)',[2.9,1.3,1.1],(.8,.9),2.0,1.9,'p. 4 suggested pad layout: pads 0.80 x 0.90, outer edges 1.35 from the middle, rows 2.00 apart, 2.90 over all; same page: outline (middles of A 2.70-3.10, B 1.10-1.50 and F 0.89-1.30); p. 1 pin drawing'),'40 V 200 mA PNP small-signal transistor in SOT-23',"""L 1 ceo 40 cbo 40 ebo 5 ic 200
T 1 pd //.35 tj -55 150 ja //357 | electrodes kept at ambient temperature
H 1 V1 .1:60// 1:80// 10*:100//300 50:60// 100:30//
S 1 10,1://.25 50,5://.4
B 1 10,1:.65//.85 50,5://.95
C 1 ob 5://4.5
F 1 10,20,100:250//
I 1 cbo 40://100 ebo 6://50
W 1 max 35 35 225 75 | VCC 3 V, IC 10 mA, IB1 1 mA, VBE(off) 0.5 V | VCC 3 V, IC 10 mA, IB1 = IB2 = 1 mA""",[],'MMBT3906L (Taiwan Semiconductor)','P',gaps=PICS+'cib_pF: Not in the table; the curves are pictures.\nvbe_on_V: The sheet limits the base voltage in saturation only.\n',notes=['The emitter leakage is printed at 6 V, above the rating of 5 V.'])
# ---- E-Line transistors of Zetex (now Diodes) from LCSC
ELINE = dict(name='TO-92 (Zetex E-Line)',pins={'1':'C','2':'B','3':'E'},loc='p. 1 drawing: collector, base, emitter',note='Through-hole; the sheet names the leads but does not number them, the numbers here follow the order C, B, E. It has no outline.')
ELGAP = NOCAP+'lands_mm body_mm: The sheet gives no dimensions.\ncob_vs_vcb: The sheet draws no capacitance.\nstorage_time_ns fall_time_ns: The sheet gives their sum only (t_off_ns)'
ZT85 = """T 1 pd //1.2 tj -55 200 | Tamb 25 C
theta_ja_K_W|1|//150|1|junction to ambient, as printed
pd_1in2_W|1|//1.58|1|TA 25 C, printed board with at least 1 square inch of copper
theta_jc_K_W|1|//50|1|junction to case
F 1 100,10,50:/130/
"""
for c,rev,m,what,t in (('C154872','Issue 2, August 94','ZTX851','60 V 5 A',"""L 1 ceo 60 cbo 150 ebo 6 ic 5000 icm 20000
H 1 V1 10:100/200/ 2000p*:100/200/300 5000p:75/120/ 10000p:25/50/
S 1 2000p,50:/.1/.15 100p,5:/.01/.05 1000p,50:/.05/.1 5000p,200:/.2/.25
B 1 4000p,200:/.92/1.05
O 1 V1 4000p:/.84/.95
C 1 ob 10:/45/
t_on_ns|1|/45/|1|IC 1 A, VCC 10 V, IB1 = IB2 = 100 mA
t_off_ns|1|/1100/|1|IC 1 A, VCC 10 V, IB1 = IB2 = 100 mA
I 1 cbo 120://50 ebo 6://10"""),('C78831','Issue 3, November 1995','ZTX853','100 V 4 A',"""L 1 ceo 100 cbo 200 ebo 6 ic 4000 icm 10000
H 1 V2 10:100/200/ 2000p*:100/200/300 4000p:50/100/ 10000p:20/30/
S 1 2000,100:/.1/.15 100,5:/.014/.05 4000p,400:/.16/.2
B 1 4000p,400:/.96/1.1
O 1 V2 4000p:/.83/.95
C 1 ob 10:/35/
t_on_ns|1|/50/|1|IC 1 A, VCC 10 V, IB1 = IB2 = 100 mA
t_off_ns|1|/1650/|1|IC 1 A, VCC 10 V, IB1 = IB2 = 100 mA
I 1 cbo 150://50 ebo 6://10""")):
    di(c,rev,ELINE,what+' NPN transistor in E-Line',ZT85+t,m,figs=[G('hfe',3,2,1,'x .',3,(('log!',.01,100),flat(0,1.8)),label='hFE v IC, axis of the typical gain',x=1,y=200),G('vbeon',3,4,1,'.',1,(('log!',.001,100),flat(.4,2.2)),label='VBE(on) v IC',x=1),G('vces',3,1,10,'x .',3,(('log!',.01,100),flat(0,.9)),label='VCE(sat) v IC',x=1)],
        gaps=ELGAP+'.',notes=['The base voltage in conduction is printed as 830 to 950 V; the size shows millivolts.'] if m=='ZTX853' else [])
for m,pol,what in (('TTC5200','N','NPN'),('TTA1943','P','PNP')):
    add('OSEN','lcsc/C20607872','Rev 21.2.10',dict(name='TO-3PL (OSEN, TO-264)',body_mm=[20.0,25.45,5.0],pins={'1':'B','2':'C','3':'E'},loc='p. 1 symbol with pin numbers, photograph and outline',note='Through-hole; pin 1 is the left lead in the front view.'),f'230 V 13 A {what} audio power transistor in TO-3PL',"""L 2 ceo 230 cbo 230 ebo 7 ic 13000 ib 1500
T 2 pw //130 tj - 150
H 3 V5 1000p*:80//160
S 3 5000p,500://2
F 3 1000,5,1:10//
I 3 cbo 230://1000 ebo 10://1000""",[],m+' (OSEN)',pol,gaps='theta_ja_K_W: The sheet gives a power rating at the case only.\nvbe_on_V: The sheet gives no base voltage.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW+NOFIG,notes=['The sheet names the two types without signs for the PNP one.','The emitter leakage is printed at 10 V, above the rating of 7 V.'])
add('Minos','lcsc/C5366140','A01, 2018/01/05',dict(name='TO-3PL (Minos, TO-264)',body_mm=[20.0,26.0,5.0],pins={'1':'B','2':'C','3':'E'},loc='p. 1 photograph names B, C, E; p. 3 outline (middles of E 19.80-20.20, H 25.80-26.20 and A 4.80-5.20)',note='Through-hole; the sheet names the leads, which are numbered here from left to right in the front view, pitch 5.45.'),'230 V 15 A NPN audio power transistor in TO-3PL',"""L 1 ceo 230 cbo 230 ebo 5 ic 15000 ib 1500
T 1 pw //150 tj - 150
theta_jc_K_W|2|/0.35/|1|junction to case, printed as typical
H 2 V5 1000*:80//160 7000:35//
S 2 8000,800://3
O 2 V5 7000://1.5
ft_MHz|2|/30/|1|IC 1 A, VCE 5 V; the sheet states no frequency
I 2 cbo 230://10000 ebo 5://10000""",[],'TTC5200 (Minos)',gaps=PICS+'theta_ja_K_W: The sheet gives the resistance to the case only.\ncob_pF cib_pF: The sheet gives no capacitances.\n'+NOSW)
nx('C551987','21 June 2017',n23(10,11),'50 V 2 A low-saturation PNP transistor for 175 C in SOT-23',f"""L 3 ceo 50 cbo 50 ebo 7 ic 2000 icm 5000 ib 500 | single pulse, below 1 ms
T 3 pd //.36 tj - 175 | {FN}
T 4 ja //417 | {FN}
theta_js_K_W|4|/75/|1|junction to solder point
pd_1cm2_W|3|//575|.001|TA 25 C, FR-4 board, collector pad 1 cm2
theta_ja_1cm2_K_W|4|//261|1|junction to ambient, FR-4 board, collector pad 1 cm2
H 7 V2 100p:200// 500p*:200// 1000p:200// 2000p:130// 3000p:80//
S 7 500p,50://.09 1000p,50://.18 2000p,100://.32 3000p,300://.39
B 7 2000p,100://1.1 3000p,300://1.2
O 7 V2 1000p://1.2
F 7 100,5,100:100//
C 7 ob 10://35
I 7 cbo 50://100 ebo 5://100""",'PBSS5350TH','P',figs=[nfig('hfe',7,8,1,2,(0,800),(-1,4),temps='175 150 125 100 85 . -40 -55'),nfig('vbeon',8,8,2,2,('flat',0,1200),(-1,4),y=.001),nfig('vbes',9,8,3,10,('flat',100,1300),(-1,4),y=.001),nfig('vces',11,9,1,10,('log',0,3),(-1,4),y=.001,at=1000)],gaps=NOSW+NOCAP)
di('C122575','DS33661 Rev. 6-2, September 2023',S89D,'60 V 5 A low-saturation NPN transistor in SOT-89',"""L 2 ceo 60 cbo 150 ebo 7 ic 5000 icm 20000 ib 2000
T 2 pd //1.5 ja //83 js //3.23 tj -55 150 | FR-4 board, 25 x 25 mm of 1 oz copper
theta_jc_K_W|2|//5.3|1|junction to case
pd_50mm_W|2|//2.1|1|TA 25 C, FR-4 board, 50 x 50 mm of 1 oz copper
theta_ja_50mm_K_W|2|//60|1|junction to ambient, FR-4 board, 50 x 50 mm of 1 oz copper
I 4 cbo 120://50 ebo 6://10
H 4 V1 10p:100/200/ 2000p*:100/200/300 5000p:55/105/ 10000p:20/40/
S 4 1000p,100:/.035/.055 100p,5:/.017/.03 2000p,50:/.09/.125 6000p,300:/.17/.23
B 4 6000p,300:/.97/1.1
O 4 V1 6000p:/.91/1.05
C 4 ob 10:/31/
F 4 100,10,50:/130/
t_on_ns|4|/42/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/760/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'ZXTN2010ZTA',figs=zx(1,10,1,250),gaps=TOTALS2+NOCAP+'cob_vs_vcb: The sheet draws no capacitance.')
di('C122574','DS33713 Rev. 6-2, January 2023',S89D,'60 V 4.3 A low-saturation PNP transistor in SOT-89',"""L 2 ceo 60 cbo 100 ebo 7 ic 4300 icm 15000 ib 2000
T 2 pd //1 ja //125 js //3.23 tj -55 150 | minimum recommended pad layout
theta_jc_K_W|2|//21|1|junction to case, minimum recommended pad layout
pd_25mm_W|2|//1.5|1|TA 25 C, FR-4 board, 25 x 25 mm of 1 oz copper
theta_ja_25mm_K_W|2|//83|1|junction to ambient, FR-4 board, 25 x 25 mm of 1 oz copper
pd_50mm_W|2|//2.1|1|TA 25 C, FR-4 board, 50 x 50 mm of 1 oz copper
theta_ja_50mm_K_W|2|//60|1|junction to ambient, FR-4 board, 50 x 50 mm of 1 oz copper
I 4 cbo 80://20 ebo 6://10
H 4 V1 10p:100/250/ 2000p*:100/200/300 5000p:45/90/ 10000p:10/25/
S 4 1000p,100:/.05/.065 100p,10:/.014/.02 2000p,200:/.075/.11 5000p,500:/.16/.215
B 4 5000p,500:/.95/1.05
O 4 V1 5000p:/.84/.95
C 4 ob 10:/48/
F 4 100,10,50:/120/
t_on_ns|4|/39/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/370/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'ZXTP2012ZTA','P',gaps=PICS.replace(' cob_vs_vcb','')+NOCURVE+TOTALS2+NOCAP)
di('C460287','DS33662 Rev. 3-2, January 2016',{**fzt(6,[6.5,3.5,1.65])},'100 V 6 A low-saturation NPN transistor in SOT-223',"""L 2 ceo 100 cbo 200 ebo 7 ic 6000 icm 10000
T 2 pd //3.0 ja //42 js //8.8 tj -55 150 | FR-4 board 52 x 52 mm, 2 oz copper
pd_25mm_W|2|//1.6|1|TA 25 C, FR-4 board 25 x 25 mm, 1 oz copper
theta_ja_25mm_K_W|2|//78|1|junction to ambient, FR-4 board 25 x 25 mm, 1 oz copper
I 4 cbo 150://50 ebo 6://10
H 4 V2 10p:100/230/ 2000p*:100/200/300 5000p:30/60/ 10000p:10/20/
S 4 1000p,100:/.05/.065 100p,5:/.021/.035 2000p,100:/.095/.125 5000p,500:/.19/.22
B 4 5000p,500:/1.02/1.12
O 4 V2 5000p:/.92/1
C 4 ob 10:/26/
F 4 100,10,50:/130/
t_on_ns|4|/41/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA
t_off_ns|4|/1010/|1|VCC 10 V, IC 1 A, IB1 = IB2 = 100 mA""",'ZXTN2011GTA',figs=[G('vces',5,1,10,'100 . -55',5,(D(.001,20),flat(0,.6)),label='VCE(SAT) v IC',x=1),G('hfe',5,2,2,'100 . -55',.1,(D(.001,10),flat(0,250)),label='hFE v IC, axis of the typical gain',x=1),
  G('vbes',5,3,10,'-55 . 100',.1,(D(.001,20),flat(.3,1.5)),label='VBE(SAT) v IC',x=1),G('vbeon',5,4,2,'-55 . 100',.1,(D(.001,20),flat(.3,1.5)),label='VBE(ON) v IC',x=1)],gaps=TOTALS2+NOCAP+'cob_vs_vcb: The sheet draws no capacitance.')
di('C156327','DS33184 Rev. 8-2, February 2024',fzt(6,[6.5,3.5,1.7]),'40 V 5 A low-saturation NPN transistor in SOT-223',"""L 2 ceo 40 cbo 150 ebo 7 ic 5000 icm 20000 ib 1000
T 2 pd //3.0 ja //41.7 js //10.9 tj -55 150 | FR-4 board 52 x 52 mm, 2 oz copper
pd_25mm_W|2|//1.6|1|TA 25 C, FR-4 board 25 x 25 mm, 1 oz copper
theta_ja_25mm_K_W|2|//78.1|1|junction to ambient, FR-4 board 25 x 25 mm, 1 oz copper
pd_pads_W|2|//1.2|1|TA 25 C, minimum recommended pad layout
theta_ja_pads_K_W|2|//104|1|junction to ambient, minimum recommended pad layout
I 4 cbo 120://10 ces 120://10 ebo 6://10
H 4 V2 10p:290/440/ 1000p*:270/450/1200 5000p:130/220/ 10000p:40/55/
S 4 1000p,10:/.085/.12 200p,10:/.017/.025 2000p,20:/.14/.18 5000p,100:/.25/.34
B 4 5000p,100:/.98/1.1
O 4 V2 5000p:/.915/1
C 4 ob 10:/27/40
F 4 50,10,100:/155/
t_on_ns|4|/220/|1|VCC 10 V, IC 3 A, IB1 = IB2 = 30 mA
t_off_ns|4|/540/|1|VCC 10 V, IC 3 A, IB1 = IB2 = 30 mA""",'FZT1051ATA',gaps=PICS.replace(' cob_vs_vcb','')+NOCURVE+TOTALS2+NOCAP)
di('C14091','DS33148 Rev. 7-2, January 2022',fzt(6,[6.5,3.5,1.7]),'25 V 3 A low-saturation NPN transistor in SOT-223',"""L 2 ceo 25 cbo 35 ebo 7 ic 3000 icm 8000
T 2 pd //2 ja //62.5 js //12.9 tj -55 150 | FR-4 board, 25 x 25 mm of 2 oz copper
pd_50mm_W|2|//3|1|TA 25 C, FR-4 board, 50 x 50 mm of 2 oz copper
theta_ja_50mm_K_W|2|//41.7|1|junction to ambient, FR-4 board, 50 x 50 mm of 2 oz copper
I 4 cbo 30://100 ebo 4://100
H 4 V2 50p:70/200/ 1000p*:100/200/300 2000p:75/150/ 6000p:15/50/
S 4 1000p,100:/.12/.3 3000p,300:/.4/.6
B 4 1000p,100:/.9/1.25
O 4 V2 1000p:/.8/1
C 4 ob 10:/25/50
F 4 100,5,100:150/240/
t_on_ns|4|/55/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA
t_off_ns|4|/300/|1|VCC 10 V, IC 500 mA, IB1 = IB2 = 50 mA""",'FZT649TA',gaps=PICS.replace(' cob_vs_vcb','')+NOCURVE+TOTALS2+NOCAP)
# ---- BCX51 to BCX56 of Infineon from LCSC
IFX89 = next(p['lands_mm'] for s in SHEETS for p in [s['package'] or {}] if s['file']=='lcsc/C150924')        # the same foot print drawing
for file,rev,parts,pol,what,ft in (('C540891','2011-09-19','BCX54-16 BCX55 BCX55-16 BCX56 BCX56-10 BCX56-16','N','NPN',100),('C533960','2011-07-29','BCX51 BCX51-16 BCX52 BCX52-16 BCX53 BCX53-10 BCX53-16','P','PNP',125)):
    ifx(file,rev,dict(name='SOT-89 (Infineon SOT89)',body_mm=[4.5,2.5,1.5],pins={'1':'B','2':'C','3':'E'},lands_mm=IFX89,loc='p. 7 foot print: pads 1 and 3 0.8 x 1.2, 0.7 from the 0.8 wide pad 2, which widens to 2.0 x 2.5 under the tab, 1.0 above the outer pads; same page: outline; p. 1 pin configuration',note='Seen from above with the tab up the leads are, from left to right, base, collector, emitter; the tab is the collector.'),'{v} V 1 A '+what+' medium-power transistor in SOT-89',f"""L 2 ceo {{v}} cbo {{cb}} ebo 5 ic 1000 icm 1500 ib 100 | 10 ms or less
pd_W|2|//2|1|TS 120 C, at the soldering point
T 2 js //15 tj - 150 | soldering point
H 3 V2 5p:25// 150p*:{{h}} 500p:25//
S 3 500p,50://.5
O 3 V2 500p://1
F 3 50,10,20:/{ft}/
I 3 cbo 30://100""",{m+' (Infineon)':dict(v={'1':45,'4':45,'2':60,'5':60}.get(m[4],80),cb={'1':45,'4':45,'2':60,'5':60}.get(m[4],100),h={'10':'63/100/160','16':'100/160/250'}.get(m[6:],'40//250')) for m in parts.split()},
      [ig('vces',4,1,10,'-50 . 100',.12,flat(0,.8),('log!',1,10000),'Collector-emitter saturation voltage',swap=True),ig('vbes',4,2,10,'100 . -50',.85,flat(0,1.2),('log!',1,10000),'Base-emitter saturation voltage',swap=True),ig('vbeon',4,3,2,'100 . -50',.85,flat(0,1.2),('log!',1,10000),'Collector current',swap=True)],
      TS_+NOSW+'cob_pF cib_pF cob_vs_vcb: The sheet gives no capacitances.\nhfe_vs_ic: The figure of p. 4 does not say which gain group it shows; not taken over.\n',polarity=pol,
      notes=['The curves of vce_sat_vs_ic are drawn from 1 mA; below 10 to 20 mA they turn back to slightly higher voltages, and that part is not taken over.'])
ifx('C539269','2007-04-19',ifx23(5),'30 V 300 mA NPN Darlington transistor in SOT-23',"""L 1 cbo 30 ebo 10 ic 300 icm 500 ib 100
vces_max_V|1|//30|1|collector to emitter, base shorted to the emitter
pd_W|1|//330|.001|TS 81 C, at the soldering point
T 1 js //210 tj - 150 | soldering point
H 2 V5 10p:10000// 100p*:20000//
S 2 100p,.1://1.5
B 2 100p,.1://2
F 2 50,5,20:125//
ccb_pF|2|/3/|1|VCB 10 V, f 100 MHz
I 2 cbo 30://100 ebo 10://100""",'SMBTA14 (Infineon)',[ig('hfe',3,0,5,'125 . -55',10,L3,('log!',1000,1000000),'DC current gain'),ig('vces',3,1,1000,'150 . -50',.95,flat(0,1.5),('log!',1,1000),'Collector-emitter saturation voltage',swap=True),
  ig('vbes',3,2,1000,'150 . -50',1.52,flat(0,3),('log!',1,1000),'Base-emitter saturation voltage',swap=True),ig('ft',4,0,5,'.',None,('log!',1,1000),('log!',10,1000),'Transition frequency'),
  ig('cap',4,1,'','',5,flat(0,22),flat(1,19),'Collector-base and emitter-base capacitance')],TS_+NOSW+'vceo_max_V: The sheet rates the collector to emitter voltage with the base shorted only (vces_max_V).\ncob_pF: The table gives the collector-base capacitance only (ccb_pF); the typical curve is in cob_vs_vcb.\ncib_pF: Not in the table; the typical curve is in cib_vs_veb.\nvbe_on_V vbe_on_vs_ic: The sheet gives the base voltage in saturation only.\n')
