# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The case outlines of the onsemi sheets that partgen_onsemi.py reads: every drawing was looked at, in the issue named.

Lands and body are typed from the drawing: top view, x right, y down, origin at the middle of the land pattern, pins from 1
along the bottom from the left. `body_mm` is [longer side, shorter side, height]: the sides nominal, or the middle of the
limits where no nominal is printed, the height always the printed maximum. A through-hole case stands: [width, thickness, height]. The pin functions are those of the MOSFETs of the generator's list, compared with p. 1 of each family."""
r = lambda v:round(v,4)
SSSG = {'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'}
PAD = {**SSSG,'9':'D (exposed drain pad)'}
DDGS = {'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'}
GSD = {'1':'G','2':'S','3':'D'}
GDS = {'1':'G','2':'D','3':'S'}


def fingers(pitch,w,total,lead,top,body,wide):
    """Four leads along the bottom; a drain land whose four fingers `top` long rise from a body `body` high and `wide` wide."""
    x = [r((k-1.5)*pitch) for k in range(4)]
    return ([[k+1,x[k],r(total/2-lead/2),w,lead] for k in range(4)]+[[5+k,x[3-k],r(-total/2+top/2),w,top] for k in range(4)]
            +[[9,0,r(-total/2+top+body/2),wide,body]])


def rows(n,pitch,w,h,total):
    """Two rows of n lands, `total` over both."""
    x = [r((k-(n-1)/2)*pitch) for k in range(n)]
    return [[k+1,x[k],r((total-h)/2),w,h] for k in range(n)]+[[n+1+k,x[n-1-k],r(-(total-h)/2),w,h] for k in range(n)]


def side(rows_):
    """The same pattern with pin 1 at the top left, as three-by-three micro packages are drawn."""
    return [[p,r(-y),r(x),h,w] for p,x,y,w,h in rows_]


SMALL33 = dict(pins=PAD,lands_mm=fingers(.65,.42,3.5,.7,.45,1.7,2.37))
TRIPLE = lambda x,y,w,h,w3,h3:[[1,-x,y,w,h],[2,x,y,w,h],[3,0,-y,w3,h3]]
DPAK = dict(pins={**GDS,'4':'D (tab)'})
MICRO = {**DDGS,'7':'D (exposed drain pad)','8':'S (exposed source pad)'}
CASES = {
 '488AA':dict(issue='N',name='DFN5 5 x 6 mm (SO-8FL, onsemi CASE 488AA)',body_mm=[6.15,5.15,1.1],pins={'1':'S','2':'S','3':'S','4':'G','5':'D (exposed pad and drain leads)'},
    lands_mm=[*[[k+1,r(-1.905+1.27*k),2.7475,.75,1.0] for k in range(4)],[5,0,-.745,4.56,4.055],[5,0,.4055,5.55,.905],[5,-1.905,-3.01,.75,.475],[5,1.905,-3.01,.75,.475]],
    loc='recommended soldering footprint: leads 0.750 x 1.000 at 1.270, drain land 4.560 wide and 4.530 high with 0.495 wings and two ears, 0.965 between them; the drain land is the union of four rectangles. Body E x D nominal, height A maximum'),
 '506EZ':dict(issue='D O',name='DFN5 5 x 6 mm (SO-8FL, onsemi CASE 506EZ)',body_mm=[6.15,5.15,1.1],pins={'1':'S','2':'S','3':'S','4':'G','5':'D (exposed pad and drain leads)'},
    lands_mm=[*[[k+1,r(-1.905+1.27*k),2.75,.75,1.0] for k in range(4)],[5,0,-.86,4.56,4.28],[5,0,.405,5.56,.91],[5,-1.905,-3.125,.75,.25],[5,1.905,-3.125,.75,.25]],
    loc='recommended mounting footprint: leads 0.75 x 1.00 at 1.27, drain land 4.56 wide and 4.53 high with 0.50 wings 0.91 high and two ears 0.25 high, 0.97 between them; the drain land is the union of four rectangles. Body E x D nominal, height A maximum'),
 '483AF':dict(issue='A',name='PQFN8 5 x 6 mm (Power 56, onsemi CASE 483AF)',body_mm=[6.0,5.0,1.1],pins=PAD,lands_mm=fingers(1.27,.61,6.61,1.27,1.14,3.49,4.42),
    loc='land pattern recommendation: leads 0.61 x 1.27 at 1.27, 6.61 over all; drain land 4.63 high: fingers 1.14, body 3.49 x 4.42. Body E x D nominal, height A maximum'),
 '483AE':dict(issue='C',name='PQFN8 5 x 6 mm (Power 56, onsemi CASE 483AE)',body_mm=[6.15,5.0,1.1],pins=PAD,
    lands_mm=[*fingers(1.27,.61,6.61,1.27,.77,3.75,3.91)[:4],*[[5+k,r(1.905-1.27*k),-2.67,.61,1.27] for k in range(4)],[9,0,-.66,3.91,3.75]],
    loc='land pattern recommendation: leads 0.61 x 1.27 at 1.27, 6.61 over all; drain land 4.52 high: body 3.75 x 3.91, its four fingers 1.27 long and reaching into it. Body E x D nominal, height A maximum'),
 '483AG':dict(issue='A',name='PQFN8 5 x 6 mm (Power 56, onsemi CASE 483AG)',body_mm=[6.0,5.0,1.1],pins=PAD,lands_mm=fingers(1.27,.61,6.61,1.27,1.14,3.65,4.42),
    loc='land pattern recommendation: leads 0.61 x 1.27 at 1.27, 6.61 over all; drain land 4.79 high: fingers 1.14, body 3.65 x 4.42. Body E x D nominal, height A maximum'),
 '511AB':dict(issue='D',name='WDFN8 3.3 x 3.3 mm (u8FL, onsemi CASE 511AB)',body_mm=[3.3,3.3,0.8],pins=PAD,
    lands_mm=[*[[k+1,r(-.975+.65*k),1.47,.42,.66] for k in range(4)],[9,0,-.65,2.37,2.3],[9,0,.035,3.46,.57]],
    loc='soldering footprint: leads 0.42 x 0.66 at 0.65, 3.60 over all; drain land 2.37 x 2.30 with its fingers, and the side tabs 3.46 wide and 0.57 high. Body D x E nominal, height A maximum'),
 '511DR':dict(issue='B',name='WDFN8 3.3 x 3.3 mm (Power 33, onsemi CASE 511DR)',body_mm=[3.3,3.3,0.8],**SMALL33,loc='recommended land pattern: leads 0.42 x 0.70 at 0.65, 0.65 to the drain land; drain land 2.15 high: fingers 0.45, body 1.70 x 2.37. Body D x E nominal, height A maximum'),
 '511DH':dict(issue='A',name='WDFN8 3.3 x 3.3 mm (Power 33, onsemi CASE 511DH)',body_mm=[3.3,3.3,0.8],**SMALL33,loc='recommended mounting footprint: leads 0.42 x 0.70 at 0.65, 0.65 to the drain land; drain land 2.15 high: fingers 0.45, body 1.70 x 2.37. Body D x E nominal, height A maximum'),
 '483AK':dict(issue='B',name='PQFN8 3.3 x 3.3 mm (Power 33, onsemi CASE 483AK)',body_mm=[3.3,3.3,1.1],**SMALL33,loc='land pattern recommendation: leads at least 0.42 x 0.70 at 0.65, 0.65 to the drain land; drain land at least 2.15 high: fingers 0.45, body 1.70 x 2.37. Body D x E nominal, height A maximum'),
 '483AW':dict(issue='C',name='WDFN8 3.3 x 3.3 mm (Power 33, onsemi CASE 483AW)',body_mm=[3.3,3.3,0.8],**SMALL33,loc='recommended mounting footprint: leads at least 0.42 x 0.70 at 0.65, 0.65 to the drain land; drain land at least 2.15 high: fingers 0.45, body 2.37 wide. Body D x E nominal, height A maximum'),
 '511CZ':dict(issue='O',name='WDFN6 2 x 2 mm (MicroFET, onsemi CASE 511CZ)',body_mm=[2.0,2.0,0.8],pins=MICRO,lands_mm=[*rows(3,.65,.4,.47,2.3),[7,-.3,0,1.0,1.05],[8,.65,0,.4,.66]],
    loc='recommended land pattern option 2: leads 0.40 x 0.47 at 0.65, 2.30 over all, drain pad 1.00 x 1.05 with its edge 0.20 beyond the middle, source pad 0.40 x 0.66. Option 1 leaves the source pad out. Body nominal, height maximum'),
 '506DT':dict(issue='O',name='DFN6 2 x 2 mm (MicroFET, onsemi CASE 506DT)',body_mm=[2.05,2.05,0.85],pins=MICRO,lands_mm=[*rows(3,.65,.4,.475,2.3),[7,-.3,0,1.0,1.05],[8,.65,0,.4,.66]],
    loc='recommended land pattern: leads 0.40 x 0.475 at 0.65, 2.30 over all, drain pad 1.00 x 1.05 with its edge 0.20 beyond the middle, source pad 0.40 x 0.66. Body nominal, height maximum'),
 '517DV':dict(issue='B',name='UDFN6 1.6 x 1.6 mm (MicroFET, onsemi CASE 517DV)',body_mm=[1.6,1.6,0.55],pins={**DDGS,'7':'D (exposed drain pad)','8':'S (exposed source pad)'},
    lands_mm=[[7,-.25,0,.8,1.9],[3,.5,.75,.3,.4],[4,.5,-.75,.3,.4],[8,.5,0,.2,.62]],note='The land numbered 7, under the drain pad, also takes pins 1, 2, 5 and 6. Option 1 of the drawing leaves the source pad without a land. No vias or traces under the exposed source pad (note 3 of the drawing).',
    loc='recommended mounting footprint option 2: drain land 0.80 x 1.90 from 0.65 left to 0.15 right of the middle, gate and source lands 0.30 x 0.40 at 0.50, 1.90 over all, source pad land 0.20 x 0.62 from 0.40 right of the middle. Body D x E nominal, height A maximum'),
 '506AP':dict(issue='B',name='WDFN6 2 x 2 mm (onsemi CASE 506AP)',body_mm=[2.0,2.0,0.8],pins=MICRO,lands_mm=[*side(rows(3,.65,.35,.43,2.3)),[7,0,-.285,1.1,1.25],[8,0,.775,.66,.35]],
    loc='soldermask defined mounting footprint, drawn with pins 1-3 down the left side: leads 0.43 x 0.35 at 0.65, 2.30 over all, drain pad 1.10 x 1.25 ending 0.34 below the middle, source pad 0.66 x 0.35 from 0.60 below it. Body D x E, middle of the limits, height A maximum'),
 '517BG':dict(issue='A',name='UDFN6 2 x 2 mm (onsemi CASE 517BG)',body_mm=[2.0,2.0,0.55],pins=MICRO,lands_mm=[*side(rows(3,.65,.35,.43,2.3)),[7,0,-.285,1.1,1.25],[8,0,.775,.66,.35]],
    loc='recommended mounting footprint, drawn with pins 1-3 down the left side: leads 0.43 x 0.35 at 0.65, 2.30 over all, drain pad 1.10 x 1.25 ending 0.34 below the middle, source pad 0.66 x 0.35 from 0.60 below it. Body D x E, middle of the limits, height A maximum'),
 '751EB':dict(issue='A',name='SO-8 (SOIC-8, onsemi CASE 751EB)',body_mm=[4.9,3.9,1.75],pins=SSSG,lands_mm=rows(4,1.27,.65,1.75,7.35),loc='land pattern recommendation: pads 0.65 x 1.75 at 1.27, rows 5.60 apart. Body nominal, height maximum'),
 '419BL':dict(issue='A',name='TSOT-23-6 (SuperSOT-6, onsemi CASE 419BL)',body_mm=[2.95,1.5,1.1],pins=DDGS,lands_mm=rows(3,.95,.7,1.0,3.6),loc='land pattern recommendation: pads at least 0.70 x 1.00 at 0.95, rows 2.60 apart. Body D x E1 nominal, height A maximum'),
 '318G':dict(issue='W',name='TSOP-6 (onsemi CASE 318G)',body_mm=[3.0,1.5,1.1],pins=DDGS,lands_mm=rows(3,.95,.6,.95,3.2),loc='recommended mounting footprint: pads 0.60 x 0.95 at 0.95, 3.20 over both rows. Body D x E1 nominal, height A maximum'),
 '318':dict(issue='AV',name='SOT-23-3 (TO-236, onsemi CASE 318)',body_mm=[2.9,1.3,1.11],pins=GSD,lands_mm=TRIPLE(.95,.975,.56,.95,.56,.95),loc='recommended mounting footprint: pads 0.56 x 0.95 at 0.95, 2.90 over both rows. Body nominal, height maximum'),
 '419':dict(issue='R',name='SC-70 (SOT-323, onsemi CASE 419)',body_mm=[2.0,1.24,1.0],pins=GSD,lands_mm=TRIPLE(.65,.95,.7,.9,.7,.9),loc='soldering footprint: pads 0.70 x 0.90, columns 1.30 apart, rows 1.90 apart. Body D x E nominal, height A maximum'),
 '318D':dict(issue='J',name='SC-59 (onsemi CASE 318D)',body_mm=[2.9,1.5,1.3],pins=GSD,lands_mm=TRIPLE(.95,1.2,.8,1.0,.8,1.0),loc='recommended mounting footprint: pads 0.80 x 1.00, columns 1.90 apart, rows 2.40 apart. Body D x E1 nominal, height A maximum'),
 '527AG':dict(issue='A',name='SOT-23-3 (SuperSOT-3, onsemi CASE 527AG)',body_mm=[2.92,1.4,1.12],pins=GSD,lands_mm=TRIPLE(.95,1.1,1.0,1.4,1.0,1.4),loc='land pattern recommendation: pads 1.00 x 1.40, columns 1.90 apart, rows 2.20 apart. Body D x E1 nominal, height A maximum'),
 '369AS':dict(issue='C',name='TO-252 (DPAK, onsemi CASE 369AS)',body_mm=[6.54,6.1,2.39],**DPAK,lands_mm=[[1,-2.286,4.1125,1.25,2.85],[3,2.286,4.1125,1.25,2.85],[4,0,-2.2875,5.55,6.5]],
    loc='recommended mounting footprint: tab at least 5.55 x 6.50, leads at least 1.25 x 2.85, 4.572 apart and 6.40 from the middle of the tab. Lead 2 is cut short and has no land. Body E x D nominal, height A maximum'),
 '369C':dict(issue='L',name='TO-252 (DPAK, onsemi CASE 369C)',body_mm=[6.54,6.1,2.38],**DPAK,lands_mm=[[1,-2.285,4.39,1.6,3.0],[3,2.285,4.39,1.6,3.0],[4,0,-2.79,5.8,6.2]],
    loc='recommended mounting footprint: tab 5.80 x 6.20, leads 1.60 x 3.00, 6.17 over both, 2.58 between tab and leads. Lead 2 is cut short and has no land. Body E x D nominal, height A maximum'),
 '369AA':dict(issue='C',name='TO-252 (DPAK, onsemi CASE 369AA)',body_mm=[6.54,6.1,2.38],**DPAK,lands_mm=[[1,-2.285,4.39,1.6,3.0],[3,2.285,4.39,1.6,3.0],[4,0,-2.79,5.8,6.2]],
    loc='recommended mounting footprint: tab 5.80 x 6.20, leads 1.60 x 3.00, 6.17 over both, 2.58 between tab and leads. Lead 2 is cut short and has no land. Body E x D nominal, height A maximum'),
 '318H':dict(issue='B',name='SOT-223 (onsemi CASE 318H)',body_mm=[6.5,3.5,1.8],pins={**GDS,'4':'D (tab)'},lands_mm=[[1,-2.3,3.15,1.5,2.0],[2,0,3.15,1.5,2.0],[3,2.3,3.15,1.5,2.0],[4,0,-3.15,3.8,2.0]],
    loc='recommended mounting footprint: leads 1.50 x 2.00 at 2.30, tab 3.80 x 2.00, 8.30 over all. Body D x E1 nominal, height maximum'),
 '340AT':dict(issue='B',name='TO-220-3 (onsemi CASE 340AT)',body_mm=[10.16,4.7,16.3],pins=GDS,note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.',loc='width E, middle of the limits, thickness A and height D (without the leads), maximum; leads in line at 2.54'),
 '418AJ':dict(issue='F',name='TO-263 (D2PAK-3, onsemi CASE 418AJ)',body_mm=[10.16,9.02,4.83],pins={**GDS,'4':'D (tab)'},lands_mm=[[1,-2.54,6.147,1.6,4.293],[3,2.54,6.147,1.6,4.293],[4,0,-3.645,11.074,9.296]],
    loc='recommended mounting footprint, printed in inches: tab 0.436 x 0.366, leads 0.063 x 0.169 at twice 0.100, 0.653 over all. Lead 2 is cut short and has no land. Body E x D, middle of the limits, height A maximum'),
 '340CX':dict(issue='A',name='TO-247-3 (onsemi CASE 340CX)',body_mm=[15.62,4.82,20.82],pins=GDS,note='Through-hole. The sheet gives no hole or land pattern, so none is stored. The tab is the drain.',loc='width E nominal, thickness A and height D (without the leads), maximum; leads in line at 5.56'),
 '463':dict(issue='H',name='SC-75 (SOT-416, onsemi CASE 463)',body_mm=[1.6,0.8,0.9],pins=GSD,lands_mm=TRIPLE(.5,.6475,.356,.508,.356,.508),loc='recommended mounting footprint: pads 0.356 x 0.508, columns 1.000 apart, 1.803 over both rows. Body D x E1 nominal, height A maximum'),
 '631AA':dict(issue='F',name='SOT-723 (onsemi CASE 631AA)',body_mm=[1.2,0.8,0.55],pins=GSD,lands_mm=TRIPLE(.4,.49,.27,.52,.36,.52),loc='recommended mounting footprint (drawn upside down against the top view): pads 0.27 x 0.52 and 0.36 x 0.52, columns 0.80 apart, 1.50 over both rows. Body D x E nominal, height A maximum'),
 '506CB':dict(issue='A',name='SOT-883 (XDFN3 1.0 x 0.6 mm, onsemi CASE 506CB)',body_mm=[1.01,0.61,0.44],pins=GSD,lands_mm=[[1,-.335,-.175,.43,.2],[2,-.335,.175,.43,.2],[3,.345,0,.41,.55]],
    loc='recommended solder footprint, pin 1 at the top left: pads 0.43 x 0.20 and 0.41 x 0.55, 1.10 over all. Body D x E, middle of the limits, height A maximum'),
 '419B':dict(issue='Z',name='SC-88 (SOT-363, onsemi CASE 419B)',body_mm=[2.0,1.25,1.1],pins=DDGS,lands_mm=rows(3,.65,.3,.66,2.5),loc='recommended mounting footprint: pads 0.30 x 0.66 at 0.65, 2.50 over both rows. Body nominal, height maximum'),
}
