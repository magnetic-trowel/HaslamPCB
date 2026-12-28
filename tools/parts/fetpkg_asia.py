# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Packages of the low-cost makers' MOSFET sheets in tools/parts/fets (the rules of fetpkg.py hold: one constant, one drawing).

Dimension tables give minimum and maximum: length and width are the middles, the height is the maximum.
"""
from fetpkg import DUAL6, DUAL8, DUAL8_PAD, END, GDS, G_D_S, G_S_D, NO_HOLES, NO_LANDS, S3_G_D4, S3_G_D4_PAD, rows, tabbed, three  # noqa: F401
from partgen_fet import AOS_PACKAGE, PKG_AOS, dfn

# UMW (UTD Semiconductor): "Package Outline Dimensions" tables, no land pattern; pins from the table and view on p. 1
UMW_SOT23 = dict(name='SOT-23 (UMW)',body_mm=[2.92,1.3,1.1],pins=G_S_D,caption='SOT-23 Package Outline',no_lands=NO_LANDS,
    loc='outline SOT-23: middles of A 2.80-3.04 (length), B 1.20-1.40 (width), height C is the 1.10 maximum; leads G/2 0.90-1.00 from the middle; pins from the table on p. 1')
UMW_SO8 = dict(name='SO-8 (SOP-8, UMW)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,caption='SOP-8 Package Outline',no_lands=NO_LANDS,
    loc='outline SOP-8: middles of D 4.70-5.10, E1 3.80-4.00, height A is the 1.75 maximum, e 1.24-1.30; pins from the table on p. 1')
UMW_SO8_DUAL = {**UMW_SO8,'pins':DUAL8}
UMW_DPAK = dict(name='TO-252 (DPAK, UMW)',body_mm=[6.54,6.095,2.39],pins=G_D_S,caption='TO-252 Package Outline',no_lands=NO_LANDS,
    loc='outline TO-252: middles of D 6.35-6.73, E1 5.97-6.22, height A2 is the 2.39 maximum, e 2.286; pins from the table and view on p. 1, the tab is the drain')

# Alpha & Omega: the sheets print no outline, their package drawings are separate documents (AOS_PACKAGE in partgen_fet.py); `caption` is the package name on p. 1
AOS_PACKAGE_MORE = {
    'TSSOP8':('packaging_information/TSSOP8.pdf','PO-00003, Version H','0.325 0.40 0.65 3.000 4.400 1.200',dict(name='TSSOP-8 (AOS PO-00003)',body_mm=[4.4,3.0,1.2],
        lands_mm=[[i+1,-0.975+0.65*i,3.0,0.4,1.0] for i in range(4)]+[[8-i,-0.975+0.65*i,-3.0,0.4,1.0] for i in range(4)],
        loc='PO-00003 "Recommended land pattern": pads 0.40 x 1.00 mm, pitch 0.65, rows 6.00 apart. Body D x E nominal, height A maximum. Origin at the package centre, y down, pins 1-4 along the bottom from the left')),
    'SC70':('packaging_information/SC70.pdf','PO-00012, Version H','0.60 1.95 0.65 2.100 1.300 1.100',dict(name='SC-70 (SOT-323, AOS PO-00012)',body_mm=[2.1,1.3,1.1],
        lands_mm=[[1,-0.65,0.975,0.6,0.6],[2,0.65,0.975,0.6,0.6],[3,0.0,-0.975,0.6,0.6]],
        note='The sheet prints no pin numbers: its view puts G at the pin-1 corner, S beside it and D alone on the opposite side, the usual SOT-323 1 = G, 2 = S, 3 = D.',
        loc='PO-00012 "Recommended land pattern": pads 0.60 x 0.60 mm, two at +/-0.65 and one on the centre line, rows 1.95 apart. Body D x E1 nominal, height A maximum. Origin at the package centre, y down, drain pad up as in the top view of the sheet'))}


def aos(size,caption,pins):
    address,revision,words,package = {**AOS_PACKAGE,**AOS_PACKAGE_MORE}[size]
    return {**package,'pins':pins,'caption':caption,'drawing':('aos/pkg/'+address.split('/')[-1],PKG_AOS+address,revision,words),'loc':package['loc']+'; pins from the view on p. 1 of the data sheet'}


AOS_SO8_DUAL = aos('SO8','SOIC-?8',{'1':'S2','2':'G2','3':'S1','4':'G1','5':'D1','6':'D1','7':'D2','8':'D2'})
AOS_TSOP6 = aos('TSOP6','TSOP-?6',{'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'})
AOS_TSOP6_DUAL = aos('TSOP6','TSOP-?6',{'1':'G1','2':'S2','3':'G2','4':'D2','5':'S1','6':'D1'})
AOS_SO8 = aos('SO8','SO(IC)?-?8',{'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'})
AOS_SOT23 = aos('AO3400A','SOT-?23',{'1':'G','2':'S','3':'D'})
AOS_SC70 = aos('SC70','SC-?70',{'1':'G','2':'S','3':'D'})
AOS_DFN33 = aos('DFN3x3','DFN ?3x3',{'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D','9':'D (exposed drain pad)'})
AOS_TSSOP8_DUAL = aos('TSSOP8','TSSOP-?8',{'1':'D1/D2','2':'S1','3':'S1','4':'G1','5':'G2','6':'S2','7':'S2','8':'D1/D2'})
AOS_DPAK = aos('TO252','TO-?252',{'1':'G','2':'D','3':'S','4':'D (tab)'})

# onsemi: the mechanical case outline at the end of the sheet
ON_318 = dict(name='SOT-23 (TO-236-3, onsemi CASE 318)',body_mm=[2.9,1.3,1.11],pins=G_S_D,lands_mm=three(1.9,1.95,.56,.95),caption='CASE 318',
    loc='case outline 318 "Recommended mounting footprint": pads 0.56 x 0.95 mm, pitch 0.95, 2.90 over the pad rows. Body: nominal D 2.90, E 1.30, height A is the 1.11 maximum; pins from p. 1'+END)
ON_527AG = dict(name='SOT-23 (SuperSOT-3, onsemi CASE 527AG)',body_mm=[2.92,1.4,1.12],pins=G_S_D,lands_mm=three(1.9,2.2,1.,1.4),caption='CASE 527AG',
    loc='case outline 527AG "Land pattern recommendation": pads 1.00 x 1.40 mm, columns 1.90 and rows 2.20 apart. Body: nominal D 2.92, E1 1.40, height A is the 1.12 maximum; pins from p. 1'+END)
ON_419 = dict(name='SOT-323 (SC-70, onsemi CASE 419)',body_mm=[2.,1.24,1.],pins=G_S_D,lands_mm=three(1.3,1.9,.7,.9),caption='CASE 419',
    loc='case outline 419 "Soldering footprint": pads 0.70 x 0.90 mm, two at +/-0.65, rows 1.90 apart. Body: nominal D 2.00, E 1.24, height A is the 1.00 maximum; pins from p. 1'+END)
ON_419B_DUAL = dict(name='SOT-363 (SC-88, onsemi CASE 419B-02)',body_mm=[2.,1.25,1.1],pins=DUAL6,lands_mm=rows(3,.65,1.84,.3,.66),caption='CASE 419B',
    loc='case outline 419B-02 "Recommended mounting footprint": pads 0.30 x 0.66 mm, pitch 0.65, 2.50 over the pad rows. Body: D 2.00, E1 1.25, height A is the 1.10 maximum; pins from p. 1'+END)
ON_419B_DUAL_B = {**ON_419B_DUAL,'pins':{'1':'S2','2':'G2','3':'D1','4':'S1','5':'G1','6':'D2'}}
ON_463A_DUAL = dict(name='SOT-563 (onsemi CASE 463A)',body_mm=[1.6,1.2,.6],pins=DUAL6,lands_mm=rows(3,.5,1.35,.3,.45),caption='CASE 463A',
    loc='case outline 463A "Soldering footprint": pads 0.30 x 0.45 mm, pitch 0.50, rows 1.35 apart. Body: nominal D 1.60, E 1.20, height A is the 0.60 maximum; pins from p. 1'+END)
ON_751EB = dict(name='SO-8 (SOIC-8, onsemi CASE 751EB)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.6,.65,1.75),caption='CASE 751EB',
    loc='case outline 751EB "Land pattern recommendation": pads 0.65 x 1.75 mm, pitch 1.27, rows 5.60 apart. Body nominal 4.90 x 3.90, height 1.75 maximum; pins from p. 1'+END)
ON_751EB_DUAL = {**ON_751EB,'pins':DUAL8}
ON_751EB_DUAL_B = {**ON_751EB,'pins':{'1':'S2','2':'G2','3':'S1','4':'G1','5':'D1','6':'D1','7':'D2','8':'D2'}}
FSC_WHY = dict(no_body='The sheet has no outline drawing.',no_lands='The sheet has no outline drawing and no land pattern.')
FSC_SSOT3 = dict(name='SOT-23 (SuperSOT-3, onsemi)',pins=G_S_D,caption='SOT.?-3',loc='pins from the view',**FSC_WHY)
FSC_SO8_DUAL = dict(name='SO-8 (onsemi)',pins=DUAL8,caption='SO-?8',loc='pins from the view',**FSC_WHY)
FSC_SO8_DUAL_B = {**FSC_SO8_DUAL,'pins':ON_751EB_DUAL_B['pins']}

# JieJie: package information page with a footprint in the JMSx sheets, an outline only in the JMTx sheets
JJ_PDFN56 = dict(name='PDFN56-8 (PDFN5x6, JieJie)',body_mm=[5.75,5.1,1.2],pins=S3_G_D4_PAD,lands_mm=dfn(1.27,.61,.61,6.61,1.27,.93,3.574,4.3),caption='PDFN5x6 Package Information',
    loc='"Recommended footprint": leads 0.61 x 1.27 mm at 1.27, 6.61 over all; drain land 4.30 wide, 3.574 high and 4.504 with its four fingers. Body: middles of D 4.80-5.40, E1 5.55-5.95 (E 5.90-6.30 over the leads), height A is the 1.20 maximum; pins from the view on p. 1'+END)
JJ_PDFN56_8L = {**JJ_PDFN56,'name':'PDFN56-8 (PDFN5x6-8L, JieJie)','body_mm':[5.6,5.2,1.1],'caption':'PDFN5[xX]6-8L Package Information',
    'loc':'"Recommended soldering footprint": leads 0.61 x 1.27 mm at 1.27, 6.61 over all; drain land 4.30 wide, 3.574 high and 4.504 with its four fingers. Body: nominal D 5.20, E1 5.60 (E 6.15 over the leads), height A is the 1.10 maximum; pins from the view on p. 1'+END}
JJ_PDFN33 = dict(name='PDFN33-8 (PDFN3x3-8L, JieJie)',body_mm=[3.275,3.11,.85],pins=S3_G_D4_PAD,lands_mm=dfn(.65,.4,.4,3.7,.675,.515,1.93,2.49),caption='PDFN3x3 Package Information',
    loc='"Recommended footprint": leads 0.40 x 0.675 mm at 0.65, 3.70 over all; drain land 2.49 wide, 1.93 high without its four fingers 0.515 long. Body: middles of D 3.15-3.40, E1 3.00-3.22 (E 3.20-3.45 over the leads), height A is the 0.85 maximum; pins from the view on p. 1'+END)
JJ_SO8 = dict(name='SO-8 (SOP-8, JieJie)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,caption=r'Package Mechanical Data ?\(SOP-8',no_lands=NO_LANDS,
    loc='outline SOP-8: nominal D 4.90, E1 3.90, height A is the 1.75 maximum; read from the drawing, its numbers are not in the text layer; pins from the view on p. 1')
JJ_PDFN56_T = dict(name='PDFN56-8 (PDFN5x6-8L, JieJie)',body_mm=[5.6,5.05,1.1],pins=S3_G_D4_PAD,caption='Package Mechanical Data-PDFN5x6-8L',no_lands=NO_LANDS,
    loc='outline PDFN5x6-8L: nominal D 5.05, E 5.60 (E1 6.15 over the leads), height A is the 1.10 maximum; read from the drawing, its numbers are not in the text layer; pins from the view on p. 1')
JJ_PDFN33_T = dict(name='PDFN33-8 (PDFN3x3-8L, JieJie)',body_mm=[3.05,3.05,.8],pins=S3_G_D4_PAD,caption='Package Mechanical Data- ?PDFN3x3-8L',no_lands=NO_LANDS,
    loc='outline PDFN3x3-8L: nominal D 3.05, E 3.05 (E1 3.30 over the leads), height A is the 0.80 maximum; read from the drawing, its numbers are not in the text layer; pins from the view on p. 1')

# LRC (Leshan Radio Company): outline tables and "Soldering Footprint" in every sheet
LRC_SOT23 = dict(name='SOT-23 (TO-236AB, LRC)',body_mm=[2.9,1.3,1.11],pins=G_S_D,lands_mm=three(1.9,2.,.8,.9),caption='SOLDERING +FOOTPRINT',
    loc='"Soldering footprint": pads 0.80 x 0.90 mm, two at +/-0.95, rows 2.00 apart. Body: nominal D 2.90, E 1.30, height A is the 1.11 maximum; pins from the symbol on p. 1'+END)
LRC_SOT23_INCH = {**LRC_SOT23,'body_mm':[2.92,1.3,1.11],'caption':'0.0472',
    'loc':'solder footprint: pads 0.80 x 0.90 mm, two at +/-0.95, rows 2.00 apart. Body: middles of A 2.80-3.04, B 1.20-1.40, height C is the 1.11 maximum; pins from the symbol on p. 1'+END}
LRC_SC70 = dict(name='SC-70 (SOT-323, LRC)',body_mm=[2.1,1.24,1.],pins=G_S_D,lands_mm=three(1.3,1.9,.7,.9),caption='SOLDERING +FOOTPRINT',
    loc='"Soldering footprint": pads 0.70 x 0.90 mm, two at +/-0.65, rows 1.90 apart. Body: nominal D 2.10, E 1.24, height A is the 1.00 maximum; pins from the symbol on p. 1'+END)
LRC_SC70_B = {**LRC_SC70,'body_mm':[2.05,1.3,1.],'loc':LRC_SC70['loc'].replace('D 2.10, E 1.24','D 2.05, E 1.30')}
LRC_SC88_DUAL = dict(name='SC-88 (SOT-363, LRC)',body_mm=[2.,1.25,1.1],pins=DUAL6,lands_mm=rows(3,.65,1.84,.3,.66),caption='SOLDERING +FOOTPRINT',
    loc='"Soldering footprint": pads 0.30 x 0.66 mm, pitch 0.65, 2.50 over the pads (rows 1.84 apart). Body: nominal D 2.00, E1 1.25, height A is the 1.10 maximum; pins from the circuit on p. 1'+END)
LRC_SC89 = dict(name='SC-89 (LRC)',body_mm=[1.6,.85,.8],pins=G_S_D,lands_mm=three(1.,1.1,.53,.53),caption='SOLDERING +FOOTPRINT',
    loc='"Soldering footprint": pads H 0.53 x 0.53 mm, two at +/-0.50 (G), rows 1.10 apart (L). Body: nominal A 1.60, B 0.85, height C is the 0.80 maximum; pins named on p. 1'+END)
LRC_SOT883 = dict(name='SOT-883 (DFN1006-3, LRC)',body_mm=[1.,.6,.53],pins={'G':'G','S':'S','D':'D'},caption='SOLDERING +FOOTPRINT',
    no_lands='The solder footprint gives pads of 0.40 x 0.20 and 0.40 x 0.55 mm with 0.70 between their columns, but not the distance between the two small pads.',
    loc='outline SOT883: D 1.00, E 0.60 typical, height A is the 0.53 maximum; the sheet names the pads in the picture and circuit on p. 1 and numbers none')

# Slkor: every sheet draws its own outline; a land pattern only where noted
SL_SOT23 = dict(name='SOT-23 (Slkor)',body_mm=[2.9,1.3,1.15],pins=G_S_D,caption='SOT-23 +Package [Ii]nformation',no_lands=NO_LANDS,
    loc='outline SOT-23: middles of D 2.80-3.00, E 1.20-1.40, height A is the 1.15 maximum; pins from the view on p. 1')
SL_SOT23_PADS = {**{k:v for k,v in SL_SOT23.items() if k!='no_lands'},'lands_mm':three(1.9,2.02,.6,.8),'caption':'SOT-23 Suggested Pad Layout',
    'loc':'"SOT-23 Suggested Pad Layout": pads 0.60 x 0.80 mm, columns 1.90 apart, rows 2.02 apart. Body: middles of D 2.80-3.00, E 1.20-1.40, height A is the 1.15 maximum; pins from the view on p. 1'+END}
SL_SOT23_3L = dict(name='SOT-23 (SOT-23-3L, Slkor)',body_mm=[2.92,1.6,1.25],pins=G_S_D,caption='SOT-23-3L Package information',no_lands=NO_LANDS,
    loc='outline SOT-23-3L: middles of D 2.82-3.02, E1 1.50-1.70, height A is the 1.25 maximum; pins from the view on p. 1')
SL_SOT523 = dict(name='SOT-523 (Slkor)',body_mm=[1.6,.8,.9],pins=G_S_D,caption='SOT-523 Package information',no_lands=NO_LANDS,
    loc='outline SOT-523: middles of D 1.50-1.70, E 0.70-0.90, height A is the 0.90 maximum; pins from the view on p. 1')
SL_SOT223 = dict(name='SOT-223 (Slkor)',body_mm=[6.5,3.5,1.8],pins=G_D_S,lands_mm=tabbed(4.6,6.15,.75,1.6,(3.4,1.6),True),caption='SOT-223 +Package information',
    loc='"SOT-223 Suggested Pad Layout": tab 3.40 x 1.60 mm, leads 0.75 x 1.60 mm at 2.30 pitch, rows 6.15 apart, 7.75 over all. Body: outline SOT-223: middles of D 6.30-6.70, E1 3.30-3.70, height A is the 1.80 maximum; pins from the view on p. 1, the tab is the drain')
SL_DPAK = dict(name='TO-252 (DPAK, Slkor)',body_mm=[6.6,6.1,2.4],pins=G_D_S,caption='TO-252 +Package information',no_lands=NO_LANDS,
    loc='outline TO-252: middles of D 6.50-6.70, E 6.00-6.20, height A is the 2.40 maximum; pins from the view on p. 1, the tab is the drain')
SL_DPAK_TOL = {**SL_DPAK,'body_mm':[6.6,6.1,2.5],'caption':'TO-252 OUTLINE','loc':'outline TO-252: 6.60 +/- 0.20 long, 6.10 +/- 0.20 wide, height 2.30 + 0.20; pins from the view on p. 1, the tab is the drain'}
SL_DPAK_ABC = {**SL_DPAK,'body_mm':[6.5,6.05,2.4],'caption':'TO-252 Package Dimensions','loc':'outline TO-252: middles of A 6.40-6.60, B 5.90-6.20, height E is the 2.40 maximum; pins from the view on p. 1, the tab is the drain'}
SL_DPAK_LAND = dict(name='TO-252 (DPAK, Slkor)',body_mm=[6.54,5.775,2.39],pins=G_D_S,lands_mm=tabbed(4.572,6.6,1.5,3.,(6.25,6.8)),caption='RECOMMENDED LAND PATTERN',
    loc='"Recommended land pattern" TO-252-3: tab at least 6.25 x 6.80 mm, leads at least 1.50 x 3.00 mm at 4.572, 6.60 between tab and lead centres. Body: middles of E 6.35-6.73, D 5.33-6.22, height A is the 2.39 maximum; pins from the view on p. 1'+END)
SL_DPAK_DPAK = {**SL_DPAK,'body_mm':[6.6,6.1,2.35],'caption':'TO-252 +DPAK','loc':'outline TO-252: middles of D 6.55-6.65, E 6.05-6.15, height A is the 2.35 maximum; pins from the view on p. 1, the tab is the drain'}
SL_SO8 = dict(name='SO-8 (SOP-8, Slkor)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,caption='SOP-8 +Package information',no_lands=NO_LANDS,
    loc='outline SOP-8: middles of D 4.70-5.10, E 3.80-4.00, height A is the 1.75 maximum; pins from the view on p. 1')
SL_SO8_PADS = dict(name='SO-8 (SOP-8, Slkor)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.,.8,1.5),caption='SOP-8 +Package information',
    loc='"Suggested Solder Pad Layout": pads 0.80 x 1.50 mm, pitch 1.27, 6.50 over the pads (rows 5.00 apart). Body: middles of F 4.80-5.00, J 3.80-4.00, height A is the 1.75 maximum; pins from the view on p. 1'+END)
SL_PDFN56 = dict(name='PDFN56-8 (PDFN5x6-8L, Slkor)',body_mm=[5.75,5.,1.05],pins=S3_G_D4_PAD,caption='PDFN5X6-8L Package information',no_lands=NO_LANDS,
    loc='outline PDFN5X6-8L: middles of D 4.95-5.05 and E2 5.70-5.80 (E 5.95-6.05 over the leads), height A is the 1.05 maximum; pins from the view on p. 1')
SL_PDFN33 = dict(name='PDFN33-8 (PDFN3x3-8L, Slkor)',body_mm=[3.1,3.,.85],pins=S3_G_D4_PAD,caption='PDFN3X3-8L Package information',no_lands=NO_LANDS,
    loc='outline PDFN3X3-8L: 3.10 +/- 0.05 x 3.00 +/- 0.05 (3.30 over the leads), height 0.80 + 0.05; pins from the view on p. 1')
SL_PDFN3333 = dict(name='PDFN33-8 (PDFN3333-8L, Slkor)',body_mm=[3.15,3.,.9],pins=S3_G_D4_PAD,caption='PDFN3333-8L',no_lands=NO_LANDS,
    loc='outline PDFN3333-8L: typical D1 3.15, E1 3.00 (E 3.30 over the leads), height A is the 0.90 maximum; pins from the view on p. 1')
SL_DFN3030 = dict(name='DFN3030-8 (DFN3030, Slkor)',body_mm=[3.,3.,.85],pins=S3_G_D4_PAD,caption='DFN3030',no_lands='The "PCB layout footprints" drawing is not dimensioned clearly enough to place the drain pad.',
    loc='outline DFN3030: typical D 3.00, E 3.00, height A is the 0.85 maximum; pins from the view on p. 1')
SL_DPAK_B = {**SL_DPAK,'no_lands':'The suggested pad layout is a small bitmap whose dimensions cannot be read with certainty.','loc':'outline TO-252: nominal D 6.60, E1 6.10, height A2 is the 2.40 maximum; pins from the view on p. 1, the tab is the drain'}

# Infineon and International Rectifier sheets: the outline of each sheet; the PQFN sheets refer to application note AN-1136 for the footprint
AN1154 = 'The sheet refers to application note AN-1154 for the footprint.'
AN1136 = 'The sheet refers to application note AN-1136 for the footprint.'
IR_SO8 = dict(name='SO-8 (MS-012AA, International Rectifier)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,4.68,.72,1.78),caption='SO-8 +Package (Outline|Details)',
    loc='"Footprint": pads 0.72 x 1.78 mm, pitch 1.27, 6.46 over the pads (rows 4.68 apart). Body: middles of D 4.80-5.00, E 3.80-4.00, height A is the 1.75 maximum; pins from the view on p. 1'+END)
IR_SO8_DUAL = {**IR_SO8,'pins':DUAL8}
IR_DPAK = dict(name='TO-252 (D-Pak, TO-252AA, International Rectifier)',body_mm=[6.54,6.095,2.39],pins=G_D_S,caption=r'D-Pak \(TO-252AA\) Package Outline',no_lands=NO_LANDS,
    loc='D-Pak outline: middles of E 6.35-6.73, D 5.97-6.22, height A is the 2.39 maximum, e 2.29; lead assignments HEXFET 1 gate, 2 drain, 3 source, 4 drain')
IR_TO220 = dict(name='TO-220AB (International Rectifier)',body_mm=[10.16,4.83,16.51],pins=GDS,caption='TO-220AB Package Outline',no_lands=NO_HOLES,
    loc='TO-220AB outline: middle of E 9.65-10.67, thickness A 4.83 and height D 16.51 without the leads are the maxima; leads in line at 2.54 mm; lead assignments HEXFET 1 gate, 2 drain, 3 source; the tab is the drain')
IR_SOT23 = dict(name='SOT-23 (Micro3, TO-236AB, International Rectifier)',body_mm=[2.92,1.3,1.12],pins=G_S_D,lands_mm=three(1.9,1.77,.802,.972),caption=r'Micro3 \(SOT-23\) Package Outline',
    loc='"Recommended Footprint": pads 0.802 x 0.972 mm, two at +/-0.95, 2.742 over the pad rows. Body: middles of D 2.80-3.04, E1 1.20-1.40, height A is the 1.12 maximum; pins from the view on p. 1'+END)
IR_D2PAK = dict(name='TO-263 (D2Pak, TO-263AB, International Rectifier)',body_mm=[10.16,9.015,4.83],pins=G_D_S,caption=r'D ?2 ?Pak \(TO-263AB\) Package Outline',no_lands=NO_LANDS,
    loc='D2Pak outline: middles of E 9.65-10.67, D 8.38-9.65, height A is the 4.83 maximum, e 2.54; lead assignments HEXFET 1 gate, 2 and 4 drain, 3 source')
IR_PQFN22 = dict(name='PQFN 2 x 2 mm (6 leads, International Rectifier)',body_mm=[2.,2.,1.],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D','7':'D (pad)','8':'S (pad)'},caption='PQFN .*Package Details',no_lands=AN1154,
    loc='PQFN 2x2 outline: nominal D 2.00, E 2.00, height A is the 1.00 maximum; pins and the two pads from the view on p. 1')
IR_PQFN56_BG = dict(name='PQFN 5 x 6 mm (8 leads, International Rectifier outline B or G)',body_mm=[6.,5.,1.05],pins=S3_G_D4_PAD,caption='PQFN 5x6 Outline "?“?B',no_lands=AN1136,
    loc='two outlines: B with D 5.00, E 6.00, A at most 0.90 (length and width used here) and G with D 5.15, E 6.15, A at most 1.05 (height used here); pins from the view on p. 1')
IR_PQFN56_E = dict(name='PQFN 5 x 6 mm (8 leads, International Rectifier outline E)',body_mm=[6.02,4.98,1.17],pins=S3_G_D4_PAD,caption='PQFN 5x6 Outline "?“?E',no_lands=AN1154,
    loc='outline E: nominal D 4.98, E 6.02, height A is the 1.17 maximum; pins from the view on p. 1')
IR_PQFN22_N = {**IR_PQFN22,'no_lands':NO_LANDS}
IR_PQFN56_E2 = {**IR_PQFN56_E,'no_lands':AN1136}
INF_SOT23 = dict(name='SOT-23 (PG-SOT23, Infineon)',body_mm=[2.9,1.3,1.1],pins=G_S_D,lands_mm=three(2.,2.,.8,.9),caption='Footprint',
    loc='"Footprint": pads 0.8 x 0.9 mm, 1.2 between the two small-pitch pads and 1.1 between the rows (centres 2.0 apart both ways). Body 2.9 x 1.3, height 1.1 maximum; read from the drawing, its numbers are not in the text layer; gate 1, source 2, drain 3 from p. 1'+END)
INF_SOT323 = dict(name='SOT-323 (PG-SOT323, Infineon)',body_mm=[2.,1.25,1.],pins=G_S_D,lands_mm=three(1.3,1.6,.6,.8),caption='Footprint',
    loc='"Footprint", reflow soldering: pads 0.6 x 0.8 mm, two at +/-0.65, rows 1.6 apart. Body 2.0 x 1.25, height 0.9 + 0.1; read from the drawing, its numbers are not in the text layer; gate 1, source 2, drain 3 from p. 1'+END)
INF_TSOP6_DUAL = dict(name='TSOP-6 (PG-TSOP-6, Infineon)',body_mm=[2.9,1.6,1.1],pins={'1':'G1','2':'S2','3':'G2','4':'D2','5':'S1','6':'D1'},lands_mm=rows(3,.95,2.4,.5,.5),caption='Footprint',
    loc='"Footprint": pads 0.5 mm wide, pitch 0.95, 1.9 between and 2.9 over the rows. Body 2.9 x 1.6, height 1.1 maximum; read from the drawing, its numbers are not in the text layer; pins from the circuit on p. 1'+END)
INF_SOT363_DUAL = dict(name='SOT-363 (PG-SOT-363, Infineon)',body_mm=[2.,1.25,1.],pins=DUAL6,lands_mm=rows(3,.65,1.6,.3,.7),caption='Reflow soldering',
    loc='"Reflow soldering" footprint: pads 0.3 x 0.7 mm, pitch 0.65, rows 1.6 apart. Body 2.0 x 1.25, height 0.9 + 0.1; read from the drawing, its numbers are not in the text layer; pins from the circuit on p. 1'+END)
INF_DSO8 = dict(name='SO-8 (PG-DSO-8, Infineon)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.69,.65,1.31),caption='PG-DSO-8: Outline',
    loc='"Footprint": pads F2 0.55-0.75 x F3 1.21-1.41 mm (middles), pitch 1.27, rows F1 5.59-5.79 apart. Body: middles of D 4.80-5.00, E1 3.80-4.00, height A is the 1.75 maximum; read from the drawing, its numbers are not in the text layer; pins from the view on p. 1'+END)
INF_DSO8_DUAL = {**INF_DSO8,'pins':DUAL8}
INF_TDSON8 = dict(name='SON 5 x 6 mm (PG-TDSON-8-5, SuperSO8, Infineon)',body_mm=[5.9,5.15,1.1],pins=S3_G_D4_PAD,caption='PG-TDSON-8-5: Outline',no_lands=NO_LANDS,
    loc='outline PG-TDSON-8-5: middles of D1 4.95-5.35, E1 5.70-6.10 (E 5.95-6.35 over the leads), height A is the 1.10 maximum; read from the drawing, its numbers are not in the text layer; pins from the view on p. 1')
INF_TDSON8_A = dict(name='SON 5 x 6 mm (PG-TDSON-8, SuperSO8, Infineon)',body_mm=[5.9,5.075,1.2],pins=S3_G_D4_PAD,caption='Package.Outlines',no_lands=NO_LANDS,
    loc='outline PG-TDSON-8 (Z8B00003332): middles of D 4.80-5.35, E 5.70-6.10 (E1 5.90-6.42 over the leads), height A is the 1.20 maximum; pins from the view on p. 1')
INF_TSDSON8 = dict(name='SON 3.3 x 3.3 mm (PG-TSDSON-8, S3O8, Infineon)',body_mm=[3.3,3.3,1.1],pins=S3_G_D4_PAD,
    lands_mm=[[k+1,-1.5,round((k-1.5)*.65,3),.8,.31] for k in range(4)]+[[8-k,1.575,round((k-1.5)*.65,3),.65,.34] for k in range(4)]+[[9,.395,0,1.71,2.29]],caption='PG-TSDSON-8',
    loc='footprint of the outline drawing: F1 3.80 over the pads, drain land F7 2.36 x F2 2.29 with fingers F5 0.65 x F4 0.34, leads F6 0.80 x F3 0.31, pitch 0.65; pad 9 is the drain land without the fingers. Body: middles of D and E 3.20-3.40, height A is the 1.10 maximum; '
        'read from the drawing, its numbers are not in the text layer; pins from the view on p. 1'+END)

# MDD (Microdiode): "Package Outline Dimensions" of every sheet, a "Suggested Pad Layout" in some; pins from p. 1
MDD_SOT23 = dict(name='SOT-23 (MDD)',body_mm=[2.9,1.4,1.4],pins=G_S_D,lands_mm=three(1.9,2.,.8,.9),caption='Suggested Pad Layout',
    loc='"Suggested Pad Layout": pads 0.8 x 0.9 mm, two at +/-0.95, rows 2.0 apart. Body: middles of D 2.70-3.10, E 1.15-1.65, height A is the 1.40 maximum; pins from the view on p. 1'+END)
MDD_SOT323 = dict(name='SOT-323 (MDD)',body_mm=[2.,1.25,1.1],pins=G_S_D,caption='SOT-323 Package Outline Dimensions',no_lands=NO_LANDS,
    loc='outline SOT-323: nominal D 2.00, E1 1.25, height A is the 1.10 maximum; pins from the view on p. 1')
MDD_SOT723 = dict(name='SOT-723 (MDD)',body_mm=[1.2,.8,.39],pins=G_S_D,caption='SOT-? ?723 Package Outline Dimensions',no_lands=NO_LANDS,
    loc='outline SOT-723: middles of D 1.15-1.25 and C 0.75-0.85, height E is the 0.39 maximum; pins from the view on p. 1')
MDD_DPAK = dict(name='TO-252 (DPAK, MDD)',body_mm=[6.5,6.1,2.5],pins=G_D_S,lands_mm=tabbed(4.57,6.625,1.2,2.,(5.8,5.85)),caption='Suggested Pad Layout',
    loc='"Suggested Pad Layout": tab 5.80 x 5.85 mm, leads 1.20 x 2.00 mm at 4.57, 3.70 from the lower edge of the tab to the lead centres. Body: middles of A 6.3-6.7, D 5.9-6.3, height C is the 2.5 maximum; pins from the view on p. 1'+END)
MDD_DPAK_OUTLINE = {**{k:v for k,v in MDD_DPAK.items() if k!='lands_mm'},'caption':'TO-? ?252 Package Outline Dimensions','no_lands':NO_LANDS,
    'loc':'outline TO-252: middles of A 6.3-6.7, D 5.9-6.3, height C is the 2.5 maximum; pins from the view on p. 1'}
MDD_PDFN33 = dict(name='PDFN33-8 (PDFN3x3-8L, MDD)',body_mm=[3.15,3.,.9],pins=S3_G_D4_PAD,caption=r'PDFN3\*3-? ?8L Package Outline Dimensions',no_lands=NO_LANDS,
    loc='outline PDFN3*3-8L: nominal D1 3.15, E1 3.00 (E 3.30 over the leads), height A is the 0.90 maximum; pins from the view on p. 1')
MDD_PDFN56 = dict(name='PDFN56-8 (PDFN5x6-8L, MDD)',body_mm=[5.75,4.9,1.],pins=S3_G_D4_PAD,caption=r'PDFN5\*6-? ?8L Package Outline Dimensions',no_lands=NO_LANDS,
    loc='outline PDFN5*6-8L: typical B1 4.90, A2 5.75 (A 6.00 over the leads), height C is the 1.00 maximum; pins from the view on p. 1')
MDD_DPAK_4N65 = dict(name='TO-252 (DPAK, MDD 4N65 sheet)',body_mm=[6.6,6.1,2.38],pins=G_D_S,caption='Mechanical Dimensions for TO-252',no_lands=NO_LANDS,
    loc='"Mechanical Dimensions for TO-252": nominal E 6.60, D 6.10, height A is the 2.38 maximum; pins from the view on p. 1')
MDD_PDFN56_L = dict(name='PDFN56-8 (PDFN5x6, MDD, leads L 0.40)',body_mm=[5.75,4.9,1.],pins=S3_G_D4_PAD,caption=r'PDFN5\*6 Package Outline Dimensions',no_lands=NO_LANDS,
    loc='outline PDFN5*6: typical B1 4.90, A2 5.75 (A 6.00 over the leads), height C is the 1.00 maximum; pins from the view on p. 1')

# Hottech: "Package Outline Dimensions" and "Suggested Pad Layout" in the newer sheets; the older "Semiconductor" sheets have no drawing
HT_SOT23 = dict(name='SOT-23 (Hottech)',body_mm=[2.9,1.3,1.15],pins=G_S_D,lands_mm=three(1.9,2.02,.6,.8),caption='(?i)SOT-23 +Package Outline Dimensions',
    loc='"SOT-23 Suggested Pad Layout": pads 0.6 x 0.8 mm, two at +/-0.95, rows 2.02 apart. Body: middles of the length and width of the outline table, height is its 1.15 maximum; pins from the view on p. 1'+END)
HT_SOT23_6_8205 = dict(name='SOT-23-6 (Hottech)',body_mm=[2.92,1.6,1.25],pins={'1':'S1','2':'D','3':'S2','4':'G2','5':'D','6':'G1'},lands_mm=rows(3,.95,2.4,.7,1.),caption='SOT-23-6 Package Outline Dimensions',
    loc='"SOT-23-6 Suggested Pad Layout": pads 0.70 x 1.00 mm, pitch 0.95, rows 2.40 apart. Body 2.92 x 1.60, height is the 1.25 maximum; pins from the view on p. 1, where 2 and 5 are both drains'+END)
HT_SOT363_DUAL = dict(name='SOT-363 (Hottech)',body_mm=[2.1,1.25,1.1],pins=DUAL6,lands_mm=rows(3,.65,1.94,.4,.8),caption='SOT-363 +Package Outline Dimensions',
    loc='"Suggested Pad Layout": pads 0.4 x 0.8 mm, pitch 0.65, rows 1.94 apart. Body: middles of the length and width of the outline table, height is its 1.10 maximum; pins from the circuit on p. 1'+END)
HT_SO8_4953 = dict(name='SO-8 (SOP-8, Hottech)',body_mm=[4.9,3.9,1.75],pins={'1':'S2','2':'G2','3':'S1','4':'G1','5':'D1','6':'D1','7':'D2','8':'D2'},lands_mm=rows(4,1.27,5.2,.6,2.2),caption='SOP-8 Package Outline Dimensions',
    loc='"SOP-8 Suggested Pad Layout": pads 0.60 x 2.20 mm, pitch 1.27, rows 5.20 apart. Body: middles of the length and width of the outline table, height is its 1.75 maximum; pins from the view on p. 1, which numbers the channels from the right'+END)
HT_DPAK = dict(name='TO-252 (DPAK, Hottech)',body_mm=[6.6,6.1,2.38],pins=G_D_S,lands_mm=tabbed(4.57,6.625,1.2,2.,(5.8,5.85)),caption='(?i)TO-252 +Package Outline',
    loc='"Suggested Pad Layout": tab 5.80 x 5.85 mm, leads 1.20 x 2.00 mm at 4.57. Body: middles of the length and width of the outline table, height is its 2.38 maximum; pins from the view on p. 1'+END)
HT_PDFN56 = dict(name='PDFN56-8 (PDFN5x6, Hottech)',body_mm=[5.75,4.9,1.],pins=S3_G_D4_PAD,lands_mm=[*[[i+1,round(-1.905+1.27*i,3),2.7,.8,1.] for i in range(4)],*[[5+i,round(1.905-1.27*i,3),-2.775,.8,.85] for i in range(4)],[9,0,-.525,4.6,3.65]],caption=r'MOSFET \(N-CHANNEL\)',
    loc='"Suggested Pad Layout": leads 0.80 x 1.00 mm, pitch 1.27, 0.90 to the drain land of 4.60 x 4.50 with its four fingers of 0.80 x 0.85 (pads 5 to 8 here), 6.40 over all. Body: middles of D2 4.824-4.976, E2 5.674-5.826 (E 6.05 over the leads), height A is the 1.00 maximum; the drawing is a picture without text; pins from the view on p. 1'+END)

# Winsok: some sheets have an outline ("Packaging information"), most have the pin view on p. 1 only
NO_BODY = 'The sheet has no outline drawing and gives no body dimensions.'
_WS = dict(caption='Pin +Configuration',no_body=NO_BODY,no_lands='The sheet has no outline drawing and no land pattern.')
WS_SOT23 = dict(name='SOT-23 (SOT-23-3L, Winsok)',pins=G_S_D,**_WS,loc='"SOT-23-3L Pin Configuration": the view names the three leads without numbers; numbered here as usual for the case')
WS_SOT323 = dict(name='SOT-323 (Winsok)',pins=G_S_D,**_WS,loc='"SOT-323 Pin Configuration": the view names the three leads without numbers; numbered here as usual for the case')
WS_SO8_DUAL = dict(name='SO-8 (SOP-8, Winsok)',pins=DUAL8,**_WS,loc='"SOP-8 Pin Configuration", numbered view')
WS_DPAK = dict(name='TO-252 (DPAK, Winsok)',pins=G_D_S,**_WS,loc='"TO-252 Pin Configuration": the view names the leads without numbers; numbered here as usual for the case, the tab is the drain')
WS_DFN56 = dict(name='DFN 5x6 mm, 8 leads with a drain pad (Winsok)',pins=S3_G_D4_PAD,**_WS,loc='"DFN5X6-8 Pin Configuration": the view names the leads without numbers; numbered here as usual for the case')
WS_SO8_DUAL_OUTLINE = dict(name='SO-8 (SOP-8L, Winsok)',body_mm=[4.9,3.9,1.75],pins=DUAL8,caption='Packaging information',no_lands=NO_LANDS,
    loc='"Packaging information", SOP-8L: middles of D 4.80-5.00, E1 3.80-4.00, height A is the 1.75 maximum, e 1.27; pins from the numbered circuit on p. 1')
WS_DFN33 = dict(name='DFN 3.3 x 3.3 mm, 8 leads with a drain pad (DFN3x3-8L, Winsok)',body_mm=[3.1,3.05,.9],pins=S3_G_D4_PAD,caption='Packaging information',no_lands=NO_LANDS,
    loc='"Packaging information", DFN3x3-8L: typical D 3.10, E2 3.05 (E 3.30 over the leads), height A is the 0.90 maximum, e 0.65; pins from the numbered circuit on p. 1')
WS_DFN56_OUTLINE = dict(name='DFN 5x6 mm, 8 leads with a drain pad (DFN5x6-8L, Winsok)',body_mm=[5.75,5.05,1.2],pins=S3_G_D4_PAD,caption='Packaging information',no_lands=NO_LANDS,
    loc='"Packaging information", DFN5x6-8L: nominal D 5.05, E1 5.75 (E 6.15 over the leads), height A is the 1.20 maximum, e 1.27; pins from the numbered circuit on p. 1')
WS_DFN56_LAND = dict(name='DFN 5x6 mm, 8 leads with a drain pad (DFN5x6A-8_EP, Winsok)',body_mm=[5.65,5.05,1.2],pins=S3_G_D4_PAD,caption='RECOMMENDED LAND PATTERN',
    lands_mm=[*[[i+1,round(-1.905+1.27*i,3),2.695,.5,.71] for i in range(4)],*[[5+i,round(1.905-1.27*i,3),-2.745,.5,.61] for i in range(4)],[9,0,-.64,4.6,3.6]],
    loc='"Recommended land pattern": leads 0.5 x 0.71 mm, pitch 1.27, 1.18 to the drain land of 4.6 x 3.6 with four fingers of 0.5 x 0.61 on it, 6.1 over all. Body: middles of D 4.80-5.30, E1 5.50-5.80 (E 6.05 over the leads), height A is the 1.20 maximum; pins from p. 1'+END)

# Will Semiconductor: "Package outline dimensions" with minimum, typical and maximum
_WL = dict(caption='(?i)Package Outline Dimension',no_lands=NO_LANDS)
WL_SOT323_10 = dict(name='SOT-323 (Will Semiconductor, 1.00 high)',body_mm=[2.,1.25,1.],pins=G_S_D,**_WL,loc='outline SOT-323: typical D 2.00, E1 1.25, height A is the 1.00 maximum (the next page has a second SOT-323 drawing without this table); pins from the view on p. 1')
WL_SOT323_10L = {**{k:v for k,v in WL_SOT323_10.items() if k!='no_lands'},'lands_mm':three(1.3,1.9,.7,.9),
    'loc':WL_SOT323_10['loc'].split(' (the next')[0]+'; pins from the view on p. 1; "Recommend PCB Layout" on p. 10: lands 0.7 x 0.9 mm, rows 1.9 apart, 2.8 over all, 1.0 from the middle to the outer edge of a lead land'}
WL_SOT323 = dict(name='SOT-323 (Will Semiconductor)',body_mm=[2.1,1.25,1.1],pins=G_S_D,**_WL,loc='outline SOT-323: typical D 2.10, E 1.25, height A is the 1.10 maximum; pins from the view on p. 1')
WL_SOT23_3 = dict(name='SOT-23-3 (Will Semiconductor)',body_mm=[2.92,1.6,1.25],pins=G_S_D,**_WL,loc='outline SOT-23-3: middles of D 2.82-3.02, E 1.50-1.70, height A is the 1.25 maximum; pins from the view on p. 1')
WL_SOT23 = dict(name='SOT-23 (Will Semiconductor)',body_mm=[2.9,1.3,1.15],pins=G_S_D,**_WL,loc='outline SOT-23: middles of D 2.80-3.00, E 1.20-1.40, height A is the 1.15 maximum; pins from the view on p. 1')
WL_SOT23_13 = dict(name='SOT-23 (Will Semiconductor, 1.30 high)',body_mm=[2.9,1.33,1.3],pins=G_S_D,**_WL,loc='outline SOT-23: typical D 2.90, E 1.33, height A is the 1.30 maximum; pins from the view on p. 1')
WL_SO8 = dict(name='SO-8 (SOP-8L, Will Semiconductor)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,**_WL,loc='outline SOP-8L: typical D 4.90, E 3.90, height A is the 1.75 maximum, e 1.27; pins from the view on p. 1')
WL_PDFN3333 = dict(name='PDFN 3.3 x 3.3 mm, 8 leads with a drain pad (PDFN3333-8L, Will Semiconductor)',body_mm=[3.15,3.,.9],pins=S3_G_D4_PAD,**_WL,loc='outline PDFN3333-8L: typical D1 3.15, E1 3.00 (3.30 x 3.30 over the leads), height A is the 0.90 maximum; pins from the view on p. 1')
WL_PDFN56 = dict(name='PDFN 5x6 mm, 8 leads with a drain pad (PDFN5x6-8L, Will Semiconductor)',body_mm=[5.625,5.05,1.],pins=S3_G_D4_PAD,caption='PACKAGE OUTLINE DIMENSIONS',no_lands='The land pattern is drawn (6.61 over all, drain land 4.1 x 3.81 with four fingers), but the length of the lead pads is not dimensioned.',
    loc='outline PDFN5x6-8L: middles of D 4.80-5.30, E1 5.45-5.80 (E 6.03 over the leads), height A is the 1.00 maximum; pins from the view on p. 1')
WL_PDFN33 = dict(name='PDFN 3x3 mm, 8 leads with a drain pad (PDFN3x3-8L, Will Semiconductor)',body_mm=[3.,3.,.9],pins=S3_G_D4_PAD,caption='PACKAGE OUTLINE DIMENSIONS',
    lands_mm=[*[[i+1,round(-.975+.65*i,3),1.475,.4,.6] for i in range(4)],*[[5+i,round(.975-.65*i,3),-1.65,.4,.25] for i in range(4)],[9,0,-.535,2.8,1.98]],
    loc='"Recommended land pattern": leads 0.4 x 0.6 mm, pitch 0.65, 0.72 to the drain land of 2.8 x 1.98 with four fingers of 0.4 x 0.25 on it (pads 5 to 8 here), 3.55 over all. Body: typical D 3.00, E 3.00 (E1 3.20 over the leads), height A is the 0.90 maximum; pins from the view on p. 1'+END)
WL_DFN33 = dict(name='DFN 3x3 mm, 8 leads with a drain pad (DFN3x3-8L, Will Semiconductor)',body_mm=[3.,3.,.8],pins=S3_G_D4_PAD,caption='RECOMMENDED LAND PATTERN',
    lands_mm=[*[[i+1,round(-.975+.65*i,3),1.55,.31,.9] for i in range(4)],*[[5+i,round(.975-.65*i,3),-1.55,.31,.9] for i in range(4)],[9,0,-.175,2.45,1.85]],
    loc='"Recommended land pattern": leads 0.31 x 0.9 mm, pitch 0.65; drain land 2.45 x 1.85, 0.35 from the source and gate leads, touching the drain leads. Body from the outline on the page before: typical D 3.00, E 3.00, height A is the 0.80 maximum; pins from the view on p. 1'+END)
WL_DFN1006 = dict(name='DFN1006-3 (DFN1006-3L, Will Semiconductor)',body_mm=[1.,.6,.4],pins=G_S_D,lands_mm=three(.45,.7,.25,.45,(.7,.45)),caption='(?i)Package outline dimensions',
    loc='"Recommend land pattern": pads 1 and 2 0.45 x 0.25 mm with 0.20 between them, pad 3 0.45 x 0.70, 0.25 to it. Body 1.00 x 0.60, height 0.39 + 0.01; pins from the drawing and the view on p. 1'+END)

# Goford: outline drawings with a dimension table on the last page, no land pattern; pins from the drawing or view on p. 1
GF_DPAK = dict(name='TO-252 (DPAK, Goford)',body_mm=[6.6,6.1,2.4],pins=G_D_S,caption='TO-252 Package Information',no_lands=NO_LANDS,
    loc='outline TO-252: E 6.6 long, D 6.1 wide, height A is the 2.4 maximum, e 2.286; pins from the view on p. 1, the tab is the drain')
GF_D2PAK = dict(name='TO-263 (D2PAK, Goford)',body_mm=[10.,9.2,4.65],pins=G_D_S,caption='TO-263 +Package Information',no_lands=NO_LANDS,
    loc='outline TO-263: E 10.0 long, D 9.2 wide, height A is the 4.65 maximum, e 2.54; pins from the view on p. 1, the tab is the drain')
GF_D2PAK_A1 = {**GF_D2PAK,'body_mm':[10.,9.1,4.62],'caption':'TO-263 Package information','loc':'outline TO-263: A1 10.0 long, D 9.1 wide, height A is the 4.62 maximum, D2 2.54; pins from the view on p. 1, the tab is the drain'}
GF_SO8 = dict(name='SO-8 (SOP-8, Goford)',body_mm=[4.9,3.88,1.7],pins=S3_G_D4,caption='SOP-8 Package Information',no_lands=NO_LANDS,
    loc='outline SOP-8: A1 4.90 long, C 3.88 wide, height D2 is the 1.70 maximum, B 1.27; pins from the pin assignment on p. 1')
GF_SOT23 = dict(name='SOT-23 (Goford)',body_mm=[2.9,1.3,1.15],pins=G_S_D,caption='SOT-23 +Package Information',no_lands=NO_LANDS,
    loc='outline SOT-23: middles of D 2.80-3.00, E 1.20-1.40, height A is the 1.15 maximum; pins from the view on p. 1')
GF_SOT23_3L = dict(name='SOT-23 (SOT-23-3L, Goford)',body_mm=[2.9,1.6,1.2],pins=G_S_D,caption='SOT-23-3L Package Information',no_lands=NO_LANDS,
    loc='outline SOT-23-3L: A 2.90 long, B 1.60 wide, height C is the 1.20 maximum; pins from the pin assignment on p. 1')
GF_DFN56 = dict(name='DFN56-8 (DFN5X6-8L, Goford)',body_mm=[5.75,5.1,1.17],pins=S3_G_D4_PAD,caption='DFN5X6-8L +Package Information',no_lands=NO_LANDS,
    loc='outline DFN5X6-8L: middles of E1 5.65-5.85, D 4.80-5.40, height A is the 1.17 maximum, e 1.27; pins from the pin assignment on p. 1')
GF_DFN33 = dict(name='DFN33-8 (DFN3x3-8L, Goford)',body_mm=[3.15,3.05,.85],pins=S3_G_D4_PAD,caption='DFN3[xX]3-8L +Package Information',no_lands=NO_LANDS,
    loc='outline DFN3x3-8L: D1 3.15 long, E1 3.05 wide, height A is the 0.85 maximum, e 0.65; pins from the pin assignment on p. 1')

# CR Micro (China Resources Microelectronics): the outlines on p. 8 of each sheet; the pins stand beside the views on p. 1
CR_DFN56 = dict(name='DFN56-8 (DFN5X6, CR Micro)',body_mm=[5.86,5.1,1.2],pins=S3_G_D4_PAD,caption='Package Outline: DFN5X6',no_lands=NO_LANDS,
    loc='outline DFN5X6: middles of E 5.66-6.06, D 4.80-5.40, height A is the 1.20 maximum, e 1.27; pins from the views on p. 1')
CR_DPAK = dict(name='TO-252 (DPAK, TO-252-3L, CR Micro)',body_mm=[6.6,6.05,2.45],pins=G_D_S,lands_mm=tabbed(4.572,6.6,1.5,3.,(6.25,6.8)),caption='Package Outline: TO-252-3L',front='TO-252',
    loc='outline TO-252-3L: middles of E 6.30-6.90, D 5.80-6.30, height A is the 2.45 maximum, e 2.29; recommended land pattern; pins from the views on p. 1, the tab is the drain')
CR_DPAK_B = dict(name='TO-252 (DPAK, TO-252-3L, CR Micro)',body_mm=[6.6,6.,2.6],pins=G_D_S,caption='Package Outline: TO-252-3L',front='TO-252',no_lands=NO_LANDS,
    loc='outline TO-252-3L: middles of E 6.3-6.9, D 5.7-6.3, height A is the 2.6 maximum, e 2.286; pins from the views on p. 1, the tab is the drain')
