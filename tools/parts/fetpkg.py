# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Packages of the MOSFET sheets in tools/parts/fets: body, pins and land pattern, each read from the drawing of the named maker.

Every constant is one drawing. Lands are [pin, x, y, w, h] in mm, top view, y down, origin at the pattern centre.
`caption` is the text that must stand on the drawing page, so that a sheet with another drawing cannot take the wrong one;
`front` must stand on p. 1, for drawings whose own text is a picture.
`body_mm` is [longer side, shorter side, height]; length and width are middles or nominal, the height is the maximum of the drawing. A through-hole case
stands: width, thickness, height with its tab.
"""
END = '; origin at the pattern centre, y down'
G_S_D = {'1':'G','2':'S','3':'D'}
G_D_S = {'1':'G','2':'D','3':'S','4':'D (tab)'}
S3_G_D4 = {'1':'S','2':'S','3':'S','4':'G','5':'D','6':'D','7':'D','8':'D'}
S3_G_D4_PAD = {**S3_G_D4,'9':'D (pad)'}
DUAL6 = {'1':'S1','2':'G1','3':'D2','4':'S2','5':'G2','6':'D1'}
DUAL8 = {'1':'S1','2':'G1','3':'S2','4':'G2','5':'D2','6':'D2','7':'D1','8':'D1'}
DUAL8_PAD = {**DUAL8,'9':'D1 (pad)','10':'D2 (pad)'}


def three(col,row,w,h,top=None):
    """Two pads below, the third in the middle above. `row` is the distance of the row centres."""
    tw,th = top or (w,h)
    return [[1,-col/2,row/2,w,h],[2,col/2,row/2,w,h],[3,0,-row/2,tw,th]]


def rows(n,pitch,row,w,h):
    """2 x n pads: 1 to n along the bottom from the left, the rest back along the top."""
    x = [round((i-(n-1)/2)*pitch,4) for i in range(n)]
    return [[i+1,a,row/2,w,h] for i,a in enumerate(x)]+[[n+1+i,a,-row/2,w,h] for i,a in enumerate(x[::-1])]


def tabbed(col,down,w,h,tab,middle=False):
    """Leads 1 and 3 (and 2) below, the tab as pin 4 above; `down` from the tab centre to the lead centres. Centred over all."""
    top,bottom = -tab[1]/2,down+h/2
    c = (top+bottom)/2
    lead = lambda n,x:[n,round(x,4),round(down-c,4),w,h]
    return [lead(1,-col/2),*([lead(2,0)] if middle else []),lead(3,col/2),[4,0,round(-c,4),*tab]]


PJ_SOT23 = dict(name='SOT-23 (Panjit)',body_mm=[2.92, 1.3, 1.1],pins=G_S_D,lands_mm=three(1.9,2.,.8,.9),caption='(?i)Mounting Pad Layout',
    loc='"Mounting Pad Layout": pads 0.80 x 0.90 mm (minimum), columns 1.90 apart, rows 2.00 apart, 2.70 over the pads. Body (p. 1): middles of 2.80-3.04 x 1.20-1.40 x 0.90-1.10'+END)
PJ_SOT23_1 = {**PJ_SOT23,'lands_mm':three(1.9,2.4,.8,1.),'loc':'"Mounting Pad Layout" SOT-23-1: pads 0.80 x 1.00 mm, columns 1.90 apart, rows 2.40 apart. Body (p. 1, SOT-23): middles of 2.80-3.04 x 1.20-1.40 x 0.90-1.10'+END}
PJ_SOT523 = dict(name='SOT-523 (Panjit)',body_mm=[1.6, 1.2, 0.6],pins=G_S_D,lands_mm=three(1.,1.45,.4,.55),caption='(?i)Mounting Pad Layout',
    loc='"Mounting Pad Layout": pads 0.40 x 0.55 mm, columns 1.00 apart, rows 1.45 apart, 2.00 over all. Body (p. 1): middles of 1.50-1.70 x 1.10-1.30 x 0.50-0.60, leads included 1.50-1.70 across'+END)
PJ_SOT563_DUAL = dict(name='SOT-563 (Panjit)',body_mm=[1.6, 1.2, 0.6],pins=DUAL6,lands_mm=rows(3,.5,1.45,.34,.55),caption='(?i)Mounting Pad Layout',
    loc='"Mounting Pad Layout": pads 0.34 x 0.55 mm, pitch 0.50, rows 1.45 apart, 2.00 over all. Body (p. 1): middles of 1.50-1.70 x 1.10-1.30 x 0.50-0.60'+END)
PJ_SOT363_DUAL = dict(name='SOT-363 (Panjit)',body_mm=[2.05,1.25,1.1],pins=DUAL6,lands_mm=rows(3,.65,1.84,.45,.66),caption='(?i)Mounting Pad Layout',
    loc='"Mounting Pad Layout": pads 0.45 x 0.66 mm, pitch 0.65, rows 1.84 apart, 2.50 over all. Body (p. 1): middles of 1.90-2.20 x 1.15-1.35, height is the 1.10 maximum'+END)
PJ_SOT23_6 = dict(name='SOT-23-6 (SOT-23 6L, Panjit)',body_mm=[2.9,1.6,1.45],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'},lands_mm=rows(3,.95,2.25,.6,.95),caption='(?i)Mounting Pad Layout',
    loc='"Mounting Pad Layout": pads 0.60 x 0.95 mm, pitch 0.95, rows 2.25 apart, 3.20 over all. Body (p. 1): middles of 2.80-3.00 x 1.50-1.70, height is the 1.45 maximum'+END)
PJ_SOP8 = dict(name='SOP-8 (Panjit)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.74,.8,2.2),caption='SOP-8 Pad Layout',
    loc='"SOP-8 Pad Layout": pads 0.80 x 2.20 mm, pitch 1.27, rows 5.74 apart. Body: middles of 4.80-5.00 x 3.80-4.00, height is the 1.75 maximum'+END)
PJ_DPAK = dict(name='TO-252AA (DPAK, Panjit)',body_mm=[6.54, 6.095, 2.39],pins=G_D_S,lands_mm=tabbed(4.58,6.6,1.5,3.,(6.25,6.8)),caption='(?i)Mounting Pad Layout|TO-252AA Pad Lay',
    loc='"Mounting Pad Layout": tab 6.25 x 6.80 mm, leads 1.50 x 3.00 mm (minima), 4.58 apart, 6.60 from the tab centre. Lead 2 is cut short and has no land. Body: middles of 6.35-6.73 x 5.97-6.22 x 2.18-2.39'+END)
PJ_SOT223 = dict(name='SOT-223 (Panjit)',body_mm=[6.5, 3.5, 1.8],pins=G_D_S,lands_mm=tabbed(4.6,5.979,.81,1.12,(3.1,1.12),True),caption='(?i)Pad Layout',
    loc='"SOT-223 Pad Layout": tab 3.10 x 1.12 mm, leads 0.81 x 1.12 mm at 2.30 pitch, rows 5.979 apart. Body: middles of 6.30-6.70 x 3.30-3.70 x 1.50-1.80'+END)
PJ_DFN2020 = dict(name='DFN2020B-6L (Panjit)',body_mm=[2.0, 2.0, 0.8],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D','7':'D (pad)','8':'S (pad)'},caption='DFN2020B-6L Pad Layout',
    loc='body: middles of 1.90-2.10 x 1.90-2.10 x 0.70-0.80; pins from the top view on p. 1',no_lands='The pad layout drawing gives no width for the source pad and the drain pad.')
PJ_DFN3333 = dict(name='DFN3333-8 (DFN3333-8L, Panjit)',body_mm=[3.1, 3.1, 0.8],pins=S3_G_D4_PAD,caption='DFN3333-8L Pad Layout',
    lands_mm=[[i+1,round(-.975+.65*i,3),1.475,.4,.6] for i in range(4)]+[[5+i,round(.975-.65*i,3),-1.65,.4,.25] for i in range(4)]+[[9,0,-.35,2.8,2.35]],
    loc='"DFN3333-8L Pad Layout", turned to the top view of p. 1: leads 0.40 x 0.60 mm at 0.65 pitch, drain pad 2.80 x 2.35 mm with four fingers 0.40 x 0.25 mm, 3.55 over all. Body: middles of 3.00-3.20 x 3.00-3.20 x 0.70-0.80, leads out to 3.30'+END)
PJ_DFN5060 = dict(name='DFN5060-8 (DFN5060-8L, Panjit)',body_mm=[5.75, 4.9, 1.1],pins=S3_G_D4_PAD,caption='DFN5060-8L (?i:Pad La[ty]out)',
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.67,.61,1.27] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.795,.61,1.02] for i in range(4)]+[[9,0,-.535,3.91,3.5]],
    loc='"DFN5060-8L Pad Layout": leads 0.61 x 1.27 mm at 1.27 pitch, 6.61 over all, drain copper 3.91 wide and 4.52 long with its fingers. The fingers are stored 1.02 long (6.61 - 4.32 - 1.27) and the pad below them; the drawn pad '
        'reaches a little further up between the fingers, by a length that is not printed. Body: middles of 4.80-5.00 x 5.70-5.80 x 0.90-1.10, 6.00 over the leads'+END)
PJ_DFN5060B_DUAL = dict(name='DFN5060-8 dual (DFN5060B-8L, Panjit)',body_mm=[5.8, 4.95, 1.05],pins=DUAL8_PAD,caption='DFN5060B-8L Pad Layout',
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.67,.61,1.27] for i in range(4)]+[[5,1.905,-2.795,.61,1.02],[6,.635,-2.95,.61,.71],[7,-.635,-2.95,.61,.71],[8,-1.905,-2.795,.61,1.02],[9,-1.1275,-.69,1.655,3.81],[10,1.1275,-.69,1.655,3.81]],
    loc='"DFN5060B-8L Pad Layout": leads 0.61 x 1.27 mm at 1.27 pitch, 6.61 over all; two drain pads 3.81 long, 3.91 over both with 0.60 between them, copper 4.52 long with the fingers, the outer fingers 1.02 (6.61 - 4.32 - 1.27). Finger width taken as the leads\' 0.61. '
        'Body: middles of 4.80-5.10 x 5.70-5.90 x 0.85-1.05'+END)
PJ_TO220F = dict(name='TO-220F (ITO-220AB-F, Panjit)',body_mm=[10.16, 4.7, 16.07],pins={'1':'G','2':'D','3':'S'},caption='ITO-220AB-F',
    loc='outline drawing: 9.96-10.36 wide, 4.50-4.90 thick, 15.67-16.07 high (middles); leads in line at 2.54 mm (2.34-2.74), 0.70-0.90 x 0.45-0.70 mm',
    no_lands='The sheet gives no hole or land pattern.',note='Through-hole, isolated tab.')

# Magnachip: dimension tables with minimum and maximum, middles taken
NO_LANDS = 'The sheet gives no land pattern.'
NO_HOLES = 'The sheet gives no hole or land pattern.'
GDS = {'1':'G','2':'D','3':'S'}
MC_DPAK = dict(name='TO-252 (DPAK, Magnachip)',body_mm=[6.54, 6.1, 2.39],pins=G_D_S,caption='(?i)TO-?252|DPAK',no_lands=NO_LANDS,
    loc='outline TO-252: E 6.35-6.73, D 5.97-6.10-6.22, A 2.18-2.39 mm; leads 2.286 apart, b 0.64-0.89. The drawing numbers the leads 1 to 3 and the tab 4; p. 1 names gate, source and tab')
MC_DPAK_2L = dict(name='TO-252 (DPAK, 2 leads, Magnachip)',body_mm=[6.6, 6.1, 2.38],pins=G_D_S,caption='(?i)TO-?252',no_lands=NO_LANDS,
    loc='outline "2 Leads, DPAK (TO252)": E 6.60, D 6.10, A 2.30 mm nominal; leads 2.286 apart, b 0.76. The drawing numbers the leads 1 to 3 and the tab 4; p. 1 names gate, source and tab')
MC_D2PAK = dict(name='TO-263 (D2PAK, Magnachip)',body_mm=[10.16, 9.017, 4.826],pins=G_D_S,caption='TO-263',no_lands=NO_LANDS,
    loc='outline TO-263: E 9.652-10.668, D 8.382-9.652, A 4.064-4.826 mm; leads 2.54 apart, b 0.508-0.99. The numbers are those of the other TO-263 records; p. 1 names gate, source and tab by place')
MC_IPAK = dict(name='TO-251 (IPAK, Magnachip)',body_mm=[6.54, 2.285, 6.223],pins=GDS,caption='TO251',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO251(3L): E 6.35-6.73, D 5.97-6.223, A 2.18-2.39 mm; leads in line at 2.286 mm, b 0.64-0.89 x c 0.40-0.61. Leads named on p. 1 by place, from the left')
MC_TO220F = dict(name='TO-220F (Magnachip)',body_mm=[10.155, 4.715, 16.13],pins=GDS,caption='TO-220F',no_lands=NO_HOLES,note='Through-hole, full-pack body.',
    loc='outline TO-220F: E 9.60-10.71, A 4.50-4.93, D 15.47-16.13 mm; leads in line at 2.54 mm, b 0.63-0.91 x C 0.33-0.63. Leads named on p. 1 by place, from the left')
MC_TO220FT = dict(name='TO-220FT (Magnachip)',body_mm=[10.16, 4.6, 16.37],pins=GDS,caption='TO-220FT',no_lands=NO_HOLES,note='Through-hole, full-pack body.',
    loc='outline TO-220FT(3L): E 9.66-10.66, A 4.30-4.90, D 14.70-16.37 mm; leads in line at 2.54 mm, b 0.54-0.86 x c 0.45-0.79. Leads named on p. 1 by place, from the left')
MC_TO220 = dict(name='TO-220 (Magnachip)',body_mm=[10.16, 4.195, 16.51],pins=GDS,caption='TO-220',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-220: E 9.65-10.67, A 3.56-4.83, D 14.22-16.51 mm; leads in line at 2.54 mm, b 0.38-1.02 x c 0.36-0.61. Leads named on p. 1 by place, from the left')
MC_TO220_NONAMES = {**{k:v for k,v in MC_TO220.items() if k!='pins'},'no_pins':'The sheet names no lead: p. 1 shows the package without names and the drawing has none.','loc':MC_TO220['loc'].split('. Leads named')[0]}
MC_SO8 = dict(name='SOIC-8 (SOIC-8L, Magnachip)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,caption='SOIC',no_lands=NO_LANDS,
    loc='outline SOIC-8L: D 4.9, E 3.9, leads 1.27 apart, height is the 1.75 maximum; pins from the picture on p. 1')
MC_SO8_DUAL = {**MC_SO8,'pins':DUAL8}
MC_PDFN56 = dict(name='PDFN56-8 (PowerDFN56 5x6 mm, Magnachip)',body_mm=[5.8, 4.8, 1.1],pins=S3_G_D4_PAD,caption='(?i)DFN56',
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.67,.61,1.27] for i in range(4)]+[[5,1.905,-2.795,.61,1.02],[6,.635,-2.95,.61,.71],[7,-.635,-2.95,.61,.71],[8,-1.905,-2.795,.61,1.02],[9,0,-.69,3.91,3.81]],
    loc='"Land Pattern": leads 0.61 x 1.27 mm at 1.27 pitch, 6.61 over all; drain pad 3.91 x 3.81 mm, copper 4.52 long with the fingers, the outer fingers 1.02 (6.61 - 4.32 - 1.27). Body: middles of D1 4.50-5.10, E1 5.50-6.10, A 0.90-1.10'+END)
MC_PDFN56_M = dict(name='PDFN56-8 (PowerDFN56 5x6 mm, source leads 1 to 3 joined, Magnachip)',body_mm=[6.0, 5.0, 1.1],pins=S3_G_D4_PAD,caption='(?i)DFN56',no_lands=NO_LANDS,
    loc='outline PDFN56: E1 6.00, D1 5.00 nominal, A 0.90-1.10 mm; leads 1.27 apart, b 0.33-0.49; leads 1 to 3 are one piece under the body. Pins named on p. 1')
MC_PDFN33 = dict(name='PDFN33-8 (PowerDFN33 3.3x3.3 mm, Magnachip)',body_mm=[3.1, 3.1, 0.8],pins=S3_G_D4_PAD,caption='(?i)DFN33',lands_mm=PJ_DFN3333['lands_mm'],
    loc='"Land Pattern (Only for Reference)": leads 0.40 x 0.60 mm at 0.65 pitch, drain pad 2.80 x 2.35 mm with fingers 0.40 x 0.25 mm, 3.55 over all. Body: middles of D1 3.00-3.20, E1 3.00-3.20, A 0.70-0.80'+END)
MC_PDFN33_OUTLINE = {**{k:v for k,v in MC_PDFN33.items() if k!='lands_mm'},'no_lands':NO_LANDS,'loc':'outline PowerDFN33: middles of D1 3.00-3.20, E1 3.00-3.20, A 0.70-0.80; leads 0.65 apart'}

# ROHM: dimension tables with minimum and maximum, middles taken; pin names from "Inner circuit" on p. 1
PAD_ROHM = '. The drain pad is one piece with leads 5 to 8; the sheet gives it no number, it is called 9 here'
TAB_ROHM = '. The sheet gives the tab the number (2) of the cut middle lead; it is called 4 here'
NO_ROHM = 'The sheet draws the terminal position areas only and says that they are not a pattern of soldering pads.'
RO_DPAK = dict(name='TO-252 (DPAK, ROHM)',body_mm=[6.6, 6.2, 2.3],pins=G_D_S,caption='Dimensions',front='TO-252',no_lands=NO_ROHM,loc='outline TO-252: D 6.40-6.80, E 6.00-6.40, A 2.10-2.30 mm; leads 2.30 apart'+TAB_ROHM)
RO_DPAK_TL1 = {**RO_DPAK,'body_mm':[6.6, 6.2, 2.4],'loc':'outline TO-252: D 6.40-6.80, E 6.00-6.40, A 2.20-2.40 mm; leads 2.30 apart'+TAB_ROHM}
RO_TO220FM = dict(name='TO-220FM (ROHM)',body_mm=[10.1, 4.8, 16.27],pins=GDS,caption='Dimensions',front='TO-220FM',no_lands=NO_HOLES,note='Through-hole, full-pack body. The sheet has a second outline for the packing code C7 without G: body 9.90-10.30 x 4.40-4.80 x 14.80-15.40 mm.',
    loc='outline TO-220FM, packing code C7 G: D 9.90-10.30, E 4.60-5.00, A 15.67-16.27 mm; leads in line at 2.54 mm, b 0.70-0.95 x c 0.45-0.65')
RO_EMT3F = dict(name='SOT-416FL (SC-89, EMT3F, ROHM)',body_mm=[1.6, 0.86, 0.85],pins=G_S_D,caption='Dimensions',front='EMT3F',no_lands=NO_ROHM,loc='outline EMT3F: D 1.50-1.70, E 0.76-0.96, A 0.65-0.85 mm; leads 1.00 apart')
RO_UMT3F = dict(name='SOT-323FL (SC-85, UMT3F, ROHM)',body_mm=[2.0, 1.25, 1.05],pins=G_S_D,caption='Dimensions',front='UMT3F',no_lands=NO_ROHM,loc='outline UMT3F: D 1.90-2.10, E 1.15-1.35, A 0.85-1.05 mm; leads 1.30 apart')
RO_TUMT3 = dict(name='SOT-323T (TUMT3, ROHM)',body_mm=[2.,1.7,.85],pins=G_S_D,caption='Dimensions',front='TUMT3',no_lands=NO_ROHM,loc='outline TUMT3: D 1.90-2.10, E 1.60-1.80 mm, height is the 0.85 maximum; leads 1.30 apart')
RO_TSMT3 = dict(name='SOT-346T (SC-96, TSMT3, ROHM)',body_mm=[2.9,1.65,1.],pins=G_S_D,caption='Dimensions',front='TSMT3',no_lands=NO_ROHM,loc='outline TSMT3: D 2.80-3.00, E 1.50-1.80 mm, height is the 1.00 maximum; leads 1.90 apart')
RO_TSMT6 = dict(name='SOT-457T (SC-95, TSMT6, ROHM)',body_mm=[2.9,1.65,1.],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'},caption='Dimensions',front='TSMT6',no_lands=NO_ROHM,loc='outline TSMT6: D 2.80-3.00, E 1.50-1.80 mm, height is the 1.00 maximum; leads 0.95 apart')
RO_TSMT8 = dict(name='TSMT8 (ROHM)',body_mm=[3.0, 2.4, 0.85],pins=S3_G_D4,caption='Dimensions',front='TSMT8',no_lands=NO_ROHM,loc='outline TSMT8: D 2.90-3.10, E 2.30-2.50, A 0.75-0.85 mm; leads 0.65 apart')
RO_HSMT8 = dict(name='HSMT8 (3.3x3.3 mm, ROHM)',body_mm=[3.2, 3.0, 0.9],pins=S3_G_D4_PAD,caption='Dimensions',front='HSMT8',no_lands=NO_ROHM,loc='outline HSMT8: D 3.10-3.30, E 2.90-3.10, A 0.70-0.90 mm; leads 0.65 apart'+PAD_ROHM)
RO_HSMT8_TB1 = dict(name='HSMT8 (TB1, 3.3x3.3 mm, ROHM)',body_mm=[3.1, 3.1, 0.8],pins=S3_G_D4_PAD,caption='Dimensions',front='HSMT8',
    lands_mm=[[i+1,round(-.975+.65*i,3),1.55,.43,.6] for i in range(4)]+[[5+i,round(.975-.65*i,3),-1.625,.43,.45] for i in range(4)]+[[9,0,-.4,3.,2.]],
    loc='"Refarenced footprint dimensions": leads 0.43 x 0.60 mm at 0.65 pitch, 3.70 over all; drain copper 3.00 wide, 2.45 long with its fingers of 0.45. Body: middles of E1 3.00-3.20, D1 3.00-3.20, A 0.70-0.80'+END)
RO_HSOP8 = dict(name='HSOP8 (5x6 mm, ROHM)',body_mm=[5.7, 4.9, 1.1],pins=S3_G_D4_PAD,caption='Dimensions',front='HSOP8',no_lands=NO_ROHM,loc='outline HSOP8 (5 x 6): D 4.80-5.00, E 5.60-5.80, A 0.90-1.10 mm; leads 1.27 apart'+PAD_ROHM)
RO_HSOP8_TB1 = {**RO_HSOP8,'name':'HSOP8 (TB1, 5x6 mm, ROHM)','body_mm':[5.75, 4.9, 1.1],'loc':'outline HSOP8 (TB1): D 4.80-5.00, E 5.70-5.80, A 0.90-1.10 mm; leads 1.27 apart'+PAD_ROHM}
RO_SOP8 = dict(name='SOP-8 (SOP8, ROHM)',body_mm=[5.,3.9,1.75],pins=S3_G_D4,caption='Dimensions',front='SOP8',no_lands='The sheet draws the terminal position areas only.',loc='outline SOP8: D 4.80-5.20, E 3.75-4.05 mm, height is the 1.75 maximum; leads 1.27 apart')

# JSCJ: "Package Outline Dimensions" with minimum and maximum (middles taken, height the maximum) and "Suggested Pad Layout" on one page
CJ_SOT23 = dict(name='SOT-23 (JSCJ)',body_mm=[2.9,1.3,1.15],pins=G_S_D,lands_mm=three(1.9,2.02,.6,.8),caption='SOT-23 Suggested Pad Layout',
    loc='"SOT-23 Suggested Pad Layout": pads 0.60 x 0.80 mm, columns 1.90 apart, rows 2.02 apart. Body: middles of D 2.80-3.00, E 1.20-1.40, height is the 1.15 maximum; pins named on p. 1'+END)
CJ_SOT23_3L = dict(name='SOT-23 (SOT-23-3L, JSCJ)',body_mm=[2.92,1.6,1.25],pins=G_S_D,lands_mm=three(1.9,2.4,.8,1.),caption='(?i)Dimensions In Millimeter',front='SOT-23-3L',
    loc='"SOT-23-3L Suggested Pad Layout": pads 0.80 x 1.00 mm, columns 1.90 apart, rows 2.40 apart. Body: middles of D 2.82-3.02, E1 1.50-1.70, height is the 1.25 maximum; pins named on p. 1'+END)
CJ_SOT23_6L = dict(name='SOT-23-6 (SOT-23-6L, JSCJ)',body_mm=[2.92,1.6,1.25],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'},lands_mm=rows(3,.95,2.4,.7,1.),caption='(?i)Dimensions In Millimeter',front='SOT-23-6L',
    loc='"SOT-23-6L Suggested Pad Layout": pads 0.70 x 1.00 mm, pitch 0.95, rows 2.40 apart. Body: middles of D 2.82-3.02, E1 1.50-1.70, height is the 1.25 maximum; pins from the circuit on p. 1'+END)
CJ_SOT363_DUAL = dict(name='SOT-363 (JSCJ)',body_mm=[2.1,1.25,1.1],pins=DUAL6,lands_mm=rows(3,.65,1.94,.4,.8),caption='(?i)Dimensions In Millimeter',front='SOT-363',
    loc='"SOT-363 Suggested Pad Layout": pads 0.40 x 0.80 mm, pitch 0.65, rows 1.94 apart. Body: middles of D 2.00-2.20, E 1.15-1.35, height is the 1.10 maximum; pins from the circuit on p. 1'+END)
CJ_SOT323 = dict(name='SOT-323 (JSCJ)',body_mm=[2.1,1.25,1.1],pins=G_S_D,lands_mm=three(1.3,2.2,.5,.8),caption='(?i)Dimensions In Millimeter',front='SOT-323',
    loc='"SOT-323 Suggested Pad Layout", turned by 180 degrees: pads 0.50 x 0.80 mm, columns 1.30 apart, rows 2.20 apart. Body: middles of D 2.00-2.20, E 1.15-1.35, height is the 1.10 maximum; pins named on p. 1'+END)
CJ_SOT523 = dict(name='SOT-523 (JSCJ)',body_mm=[1.6,.8,.9],pins=G_S_D,lands_mm=three(1.,1.24,.4,.6,(.5,.6)),caption='(?i)Dimensions In Millimeter',front='SOT-523',
    loc='"SOT-523 Suggested Pad Layout", turned by 180 degrees: two pads 0.40 x 0.60 mm 1.00 apart, the third 0.50 x 0.60 mm, rows 1.24 apart. Body: middles of D 1.50-1.70, E 0.70-0.90, height is the 0.90 maximum; pins named on p. 1'+END)
CJ_SOT723 = dict(name='SOT-723 (JSCJ)',body_mm=[1.2,.8,.5],pins=G_S_D,lands_mm=three(.8,1.,.32,.3,(.42,.3)),caption='(?i)Dimensions In Millimeter',front='SOT-723',
    loc='"SOT-723 Suggested Pad Layout": two pads 0.32 x 0.30 mm 0.80 apart, the third 0.42 x 0.30 mm, rows 1.00 apart. Body: middles of D 1.15-1.25, E1 0.75-0.85, height is the 0.50 maximum; pins named on p. 1'+END)
CJ_SOT89 = dict(name='SOT-89 (SOT-89-3L, JSCJ)',body_mm=[4.5,2.45,1.6],pins={'1':'G','2':'D','3':'S'},caption='SOT-89-3L Suggested Pad Layout',no_lands='The pad layout gives no width for the middle lead, which is one land with the tab.',
    loc='outline SOT-89-3L: middles of D 4.40-4.60, E 2.30-2.60, height is the 1.60 maximum; pins named on p. 1')
CJ_DFN1006 = dict(name='DFN1006-3 (DFN1006-3L, JSCJ)',body_mm=[1.,.6,.55],pins={'G':'G','S':'S','D':'D'},lands_mm=[['D',-.3,0,.5,.6],['S',.35,-.2,.5,.2],['G',.35,.2,.5,.2]],caption='DFN1006-3L Package Outline',
    loc='"DFN1006-3L Suggested Pad Layout": drain pad 0.50 x 0.60 mm, gate and source pads 0.50 x 0.20 mm with 0.20 between them, 0.65 from the drain pad. The sheet names the pads in the top view of p. 1 and numbers none. Body: middles of D 0.95-1.05, E 0.55-0.65, height is the 0.55 maximum; origin at the body centre, y down')
CJ_DFN2020 = dict(name='DFN2020-6 (DFNWB2x2-6L-J, JSCJ)',body_mm=[2.,2.,.8],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D','7':'D (pad)','8':'S (pad)'},caption='DFNWB2×2-6L-J Suggested Pad Layout',
    lands_mm=rows(3,.65,1.85,.4,.45)+[[7,-.3,0,1.,1.05],[8,.65,0,.4,.66]],
    loc='"DFNWB2x2-6L-J Suggested Pad Layout": leads 0.40 x 0.45 mm at 0.65 pitch, 2.30 over all; drain pad 1.00 x 1.05 mm, its right edge on the edge of the middle leads; source pad 0.40 x 0.66 mm in line with leads 3 and 4. Body: middles of 1.90-2.10, height is the 0.80 maximum; pins from the circuit on p. 1; origin at the middle of the leads, y down')
CJ_PDFN33 = dict(name='PDFN33-8 (PDFNWB3.3x3.3-8L, JSCJ)',body_mm=[3.05,3.05,.9],pins=S3_G_D4_PAD,caption='(?i)PDFNWB3.3×3.3-8L Suggested Pad Layout',
    lands_mm=[[i+1,round(-.975+.65*i,3),1.45,.45,.56] for i in range(4)]+[[9,0,-.55,2.75,2.5]],
    loc='"PDFNWB3.3x3.3-8L Suggested Pad Layout": leads 0.45 x 0.56 mm at 0.65 pitch, 1.45 from the origin; drain pad 2.75 x 2.50 mm, 0.47 from the leads, pins 5 to 8 lie on it. Body: middles of D 2.90-3.20, E 2.90-3.20, height is the 0.90 maximum; pins from the circuit on p. 1; origin as in the drawing, y down')
CJ_PDFN56 = dict(name='PDFN56-8 (PDFNWB5x6-8L, JSCJ)',body_mm=[5.75, 4.9, 1.1],pins=S3_G_D4_PAD,caption='(?i)PDFNWB5×6-8L Suggested Pad Layout',
    lands_mm=[[i+1,round(-1.905+1.27*i,3),2.7,.8,1.] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.775,.8,.85] for i in range(4)]+[[9,0,-.525,4.61,3.65]],
    loc='"PDFNWB5x6-8L Suggested Pad Layout": leads 0.80 x 1.00 mm at 1.27 pitch, 0.90 from the drain copper of 4.61 x 4.50 mm, which ends in four fingers of 0.80 x 0.85 mm. Body: middles of D1 4.80-5.00, E1 5.65-5.85, height is the 1.10 maximum; pins from the circuit on p. 1; origin as in the drawing, y down')
CJ_PDFN56_B = {**CJ_PDFN56,'caption':'PDFNWB5.6-8L Suggested Pad Layout',
    'lands_mm':[[i+1,round(-1.905+1.27*i,3),2.675,.53,.85] for i in range(4)]+[[5+i,round(1.905-1.27*i,3),-2.775,.52,.65] for i in range(4)]+[[9,0,-.58,4.34,3.74]],
    'loc':'"PDFNWB5x6-8L Suggested Pad Layout": leads 0.53 x 0.85 mm at 1.27 pitch, drain copper 4.34 x 4.39 mm with three slots 0.75 x 0.65 mm between its fingers, 6.20 over all. Body: middles of D1 4.80-5.00, E1 5.65-5.85, height is the 1.10 maximum; pins from the circuit on p. 1'+END}
CJ_SO8 = dict(name='SO-8 (SOP8, JSCJ)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.2,.6,2.2),caption='SOP8 Suggested Pad Layout',
    loc='"SOP8 Suggested Pad Layout": pads 0.60 x 2.20 mm, pitch 1.27, rows 5.20 apart, 7.40 over all. Body: middles of D 4.70-5.10, E1 3.80-4.00, height is the 1.75 maximum; pins from the circuit on p. 1'+END)
CJ_SO8_DUAL = {**CJ_SO8,'pins':DUAL8}
CJ_SO8_DUAL_21 = {**CJ_SO8,'pins':{'1':'S2','2':'G2','3':'S1','4':'G1','5':'D1','6':'D1','7':'D2','8':'D2'}}
CJ_DPAK = dict(name='TO-252 (DPAK, TO-252-2L, JSCJ)',body_mm=[6.6,6.1,2.4],pins=G_D_S,lands_mm=tabbed(4.57,6.625,1.2,2.,(5.8,5.85)),caption='TO-252-2L Suggested Pad Layout',
    loc='"TO-252-2L Suggested Pad Layout": tab 5.80 x 5.85 mm, leads 1.20 x 2.00 mm, 4.57 apart, their centres 3.70 below the tab. Lead 2 is cut short and has no land. Body: middles of D 6.50-6.70, E 6.00-6.20, height is the 2.40 maximum; pins named on p. 1'+END)
CJ_D2PAK = dict(name='TO-263 (D2PAK, TO-263-2L-B, JSCJ)',body_mm=[10.015,9.2,4.6],pins=G_D_S,lands_mm=[[1,-2.54,6.875,1.2,3.],[3,2.54,6.875,1.2,3.],[4,0,-6.875,10.54,3.],[4,0,-2.625,8.4,5.5]],caption='TO-263-2L Suggested Pad Layout',
    loc='"TO-263-2L Suggested Pad Layout": tab copper 10.54 x 3.00 mm above 8.40 x 5.50 mm, leads 1.20 x 3.00 mm, 5.08 apart, 5.25 below the tab. Lead 2 is cut short and has no land. Body: middles of E 9.88-10.15, D 9.10-9.30, height is the 4.60 maximum; pins named on p. 1'+END)
CJ_SOT223 = dict(name='SOT-223 (JSCJ)',body_mm=[6.5,3.5,1.8],pins=G_D_S,lands_mm=tabbed(4.6,6.15,.75,1.6,(3.4,1.6),True),caption='SOT-223 Suggested Pad Layout',
    loc='"SOT-223 Suggested Pad Layout": tab 3.40 x 1.60 mm, leads 0.75 x 1.60 mm at 2.30 pitch, rows 6.15 apart, 7.75 over all. Body: middles of D 6.30-6.70, E1 3.30-3.70, height is the 1.80 maximum; pins named on p. 1'+END)
CJ_TOLL = dict(name='TOLL-8 (TOLL-8L, JSCJ)',body_mm=[10.43, 9.9, 2.4],pins={'1':'G',**{str(i):'S' for i in range(2,9)},'9':'D','10':'D','11':'D (pad)'},caption='TOLL-8L Suggested Pad Layout',
    lands_mm=[[i+1,round(-4.2+1.2*i,2),5.19,.8,2.8] for i in range(8)]+[[11,0,-2.59,10.2,8.]],
    loc='"TOLL-8L Suggested Pad Layout": leads 0.80 x 2.80 mm at 1.20 pitch, 5.19 from the origin; drain copper 10.20 x 8.00 mm, 2.38 above the leads, narrowed to 8.90 mm in its middle (stored as one rectangle), pins 9 to 11 lie on it. Body: middles of E 9.70-10.10, D 10.28-10.58, height is the 2.40 maximum; pins from the circuit on p. 1; origin as in the drawing, y down')
CJ_TO220 = dict(name='TO-220 (TO-220-3L, JSCJ)',body_mm=[10.16, 4.57, 15.35],pins={'1':'G','2':'D','3':'S'},caption='TO-220-3L Package Outline',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-220-3L: D 10.01-10.31, A 4.47-4.67, E1 + F 14.65-15.35 mm; leads in line at 2.54 mm, b 0.71-0.91 x c 0.31-0.53; pins named on p. 1')
CJ_TO220F = dict(name='TO-220F (JSCJ)',body_mm=[10.16, 4.5, 15.2],pins={'1':'G','2':'D','3':'S'},caption='TO-220F Package Outline',no_lands=NO_HOLES,note='Through-hole, full-pack body.',
    loc='outline TO-220F: D 9.96-10.36, A 4.30-4.70, E 14.80-15.20 mm; leads in line at 2.54 mm, b 0.50-0.75 x c 0.50-0.75; pins named on p. 1')
CJ_TO220F_B = {**CJ_TO220F,'name':'TO-220F (TO-220F-B, JSCJ)','caption':'TO-220F-B Package Outline','loc':'outline TO-220F-B: D 9.96-10.36, A 4.30-4.70, E 14.80-15.20 mm; leads in line at 2.54 mm, b 0.71-0.91 x c 0.50-0.75; pins named on p. 1'}
CJ_TO247 = dict(name='TO-247 (TO-247-A, JSCJ)',body_mm=[15.8, 5.0, 21.1],pins={'1':'G','2':'D','3':'S'},caption='TO-247-A Package Outline',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-247-A: E 15.70-15.90, A 4.90-5.10, D 20.90-21.10 mm; leads in line at 5.44 mm, b 1.15-1.25 x c 0.55-0.65; pins named on p. 1')

# Nexperia: the reflow footprint of the sheet, solder lands; the body is the middle of the outline limits one page before
SOT23_NX = 'D 2.8-3.0, E 1.2-1.4, A 0.9-1.1 mm'
NX_SOT23 = dict(name='SOT23 (TO-236AB, Nexperia)',body_mm=[2.9, 1.3, 1.1],pins=G_S_D,lands_mm=three(1.9,2.,.6,.7),caption='(?i)Reflow soldering footprint',front='SOT23',
    loc='reflow soldering footprint SOT23: solder lands 0.60 x 0.70 mm, columns 1.90 apart, rows 2.00 apart. Body: middles of the outline '+SOT23_NX+END)
NX_SOT23_OUTLINE = {**{k:v for k,v in NX_SOT23.items() if k!='lands_mm'},'caption':'SOT23','no_lands':NO_LANDS,'loc':'outline SOT23: middles of '+SOT23_NX}
NX_SOT363_DUAL = dict(name='SOT363 (SC-88, Nexperia)',body_mm=[2.0, 1.25, 1.1],pins=DUAL6,caption='(?i)Reflow soldering footprint',front='SOT363',
    lands_mm=[[n,x,y,.4 if x==0 else .6,.6] for n,x,y in ((1,-.75,.9),(2,0,.9),(3,.75,.9),(4,.75,-.9),(5,0,-.9),(6,-.75,-.9))],
    loc='reflow soldering footprint SOT363: solder lands 0.60 x 0.60 mm at the corners and 0.40 x 0.60 mm in the middle, corner lands 1.50 apart, rows 1.80 apart. Body: middles of the outline D 1.8-2.2, E 1.15-1.35, A 0.8-1.1 mm'+END)
NX_SOT883 = dict(name='SOT883 (DFN1006-3, Nexperia)',body_mm=[1.,.6,.5],pins=G_S_D,caption='(?i)Reflow soldering footprint',front='SOT883',
    lands_mm=[[1,-.35,-.225,.4,.25],[2,-.35,.225,.4,.25],[3,.35,0,.4,.7]],
    loc='reflow soldering footprint SOT883: solder lands 0.40 x 0.25 mm for gate and source, 0.45 apart, 0.40 x 0.70 mm for the drain, 0.70 from them. Body: outline 1.0 x 0.6 mm, height is the 0.50 maximum'+END)
NX_SOT1216_DUAL = dict(name='SOT1216 (DFN1010B-6, Nexperia)',body_mm=[1.1,1.,.37],pins={**DUAL6,'7':'D1 (pad)','8':'D2 (pad)'},caption='(?i)Reflow soldering footprint',front='SOT1216',
    lands_mm=rows(3,.35,.85,.2,.35),
    loc='reflow soldering footprint SOT1216: six solder lands 0.20 x 0.35 mm at 0.35 pitch, rows 0.85 apart; it draws no land for the two drain pads under the body. Body: outline D 1.1, E 1.0 mm, height is the 0.37 maximum'+END)
NX_SOT1118_DUAL = dict(name='SOT1118 (DFN2020-6, HUSON6, Nexperia)',body_mm=[2.,2.,.65],pins={**DUAL6,'7':'D1 (pad)','8':'D2 (pad)'},caption='(?i)Reflow soldering footprint',front='SOT1118',
    lands_mm=[*rows(3,.65,1.75,.35,.3),[7,-.49,0,.72,1.05],[8,.49,0,.72,1.05]],
    loc='reflow soldering footprint SOT1118: solder lands 0.35 x 0.30 mm at 0.65 pitch, rows 1.75 apart, two drain lands 0.72 x 1.05 mm, 0.98 apart. Body: middles of the outline 1.9-2.1 x 1.9-2.1 mm, height is the 0.65 maximum'+END)
NX_SOT666_DUAL = dict(name='SOT-666 (SOT666, Nexperia)',body_mm=[1.6, 1.2, 0.6],pins=DUAL6,caption='(?i)Reflow soldering footprint',front='SOT666',
    lands_mm=[[1,-.5375,.85,.375,.5],[2,0,.925,.3,.65],[3,.5375,.85,.375,.5],[4,.5375,-.85,.375,.5],[5,0,-.925,.3,.65],[6,-.5375,-.85,.375,.5]],
    loc='reflow soldering footprint SOT666: solder lands 0.375 x 0.50 mm at the corners, 1.075 apart, 0.30 x 0.65 mm in the middle, inner edges in line, corner rows 1.70 apart. Body: middles of the outline D 1.5-1.7, E 1.1-1.3, A 0.5-0.6 mm'+END)
NX_SOT1205_DUAL = dict(name='LFPAK56D (SOT1205, dual LFPAK, Nexperia)',body_mm=[5.125, 4.575, 1.05],pins=DUAL8,caption='(?i)Footprint information for reflow soldering of LFPAK56D',front='SOT1205|LFPAK56D',
    lands_mm=[*([i+1,round(-1.905+1.27*i,3),3.275,.7,1.15] for i in range(4)),*([5+i,round(1.905-1.27*i,3),-2.6,.7,1.2] for i in range(4)),[6,1.27,.05,1.97,4.1],[7,-1.27,.05,1.97,4.1]],
    loc='footprint for reflow soldering SOT1205: leads 0.70 x 1.15 mm at 1.27 pitch, 2.70 to 3.85 from the origin of the drawing; drain copper of each transistor 1.97 wide, 0.57 apart, from 2.00 above to 2.10 below it, with two fingers 0.70 wide up to 3.20. Body: middles of the outline E 4.95-5.30, D 4.45-4.70, A 1.02-1.05 mm; y down')
NX_SOT1215 = dict(name='DFN1010D-3 (SOT1215, Nexperia)',body_mm=[1.1, 1.0, 0.4],pins={'1':'G','2':'S','3':'D','4':'D (pad)'},caption='(?i)Footprint information for reflow soldering',front='SOT1215',
    lands_mm=three(.75,.9,.35,.4,(.4,.4)),
    loc='reflow soldering footprint SOT1215: solder lands 0.35 x 0.40 mm for gate and source, 0.75 apart, 0.40 x 0.40 mm for the drain, 1.30 over all; it draws no land for the drain pad 4 under the body. Body: nominal D 1.10, E 1.00, A 0.37 mm'+END)
NX_SOT883B = dict(name='SOT883B (DFN1006B-3, Nexperia)',body_mm=[1.0, 0.6, 0.4],pins=G_S_D,caption='(?i)Reflow soldering footprint',front='SOT883B',
    lands_mm=NX_SOT883['lands_mm'],loc='reflow soldering footprint SOT883B: solder lands 0.40 x 0.25 mm for gate and source, 0.45 apart, 0.40 x 0.70 mm for the drain, centres 0.70 apart. Body: middles of the outline 0.95-1.05 x 0.55-0.65 x 0.34-0.40 mm'+END)
LFPAK_BODY = 'outline SOT669: E 4.8-5.0, D 3.8-4.1, A 1.01-1.20 mm (middles), H 5.8-6.2 over leads and drain tab'
S3_G_MB = {'1':'S','2':'S','3':'S','4':'G','mb':'D (mounting base)'}
NX_SOT669 = dict(name='LFPAK56 (SOT669, Power-SO8, Nexperia)',body_mm=[4.9, 3.95, 1.2],pins=S3_G_MB,caption='(?i)Footprint information for reflow soldering',front='SOT669|LFPAK',
    lands_mm=[*([i+1,round(-1.905+1.27*i,3),2.725,.7,1.15] for i in range(4)),['mb',0,-1.2,4.2,4.6],['mb',0,-2.75,4.7,1.5]],
    loc='footprint for reflow soldering SOT669: leads 0.70 x 1.15 mm at 1.27 pitch, 2.15 to 3.30 from the origin of the drawing; drain copper 4.20 wide from 3.50 above to 1.10 below it, 4.70 wide over the upper 1.50 (3.50 - 2.00). Body: '+LFPAK_BODY+'; y down')
NX_SOT669_OUTLINE = {**{k:v for k,v in NX_SOT669.items() if k!='lands_mm'},'caption':'SOT669','no_lands':NO_LANDS,'loc':LFPAK_BODY}

# Diodes Incorporated
DI_SOT23_BODY = 'Body: 2.90 x 1.30 mm typical, height 1.00-1.03 typical, 1.15 maximum (A)'
DI_SOT23 = dict(name='SOT23 (Diodes Incorporated)',body_mm=[2.9, 1.3, 1.15],pins=G_S_D,lands_mm=three(1.9,2.,.8,.9),caption='(?i)Suggested Pad Layout',front='SOT-?23',
    loc='"Suggested Pad Layout": pads 0.80 x 0.90 mm, columns 1.90 apart, rows 2.00 apart, 2.90 over all. '+DI_SOT23_BODY+'. The sheet names the leads by place; the numbers are those of the other SOT-23 records'+END)
DI_SOT23_OLD = {**DI_SOT23,'body_mm':[2.9,1.3,1.1],'loc':DI_SOT23['loc'].replace('1.15 maximum (A)','1.10 maximum (K1)')}
DI_SOT23_K = {**DI_SOT23,'body_mm':[2.9,1.3,1.2],'loc':DI_SOT23['loc'].replace('1.15 maximum (A)','maximum 1.10 (K) over a standoff of 0.10 (J)')}
DI_SC59 = dict(name='SC-59 (Diodes Incorporated)',body_mm=[3.0, 1.6, 1.4],pins=G_S_D,lands_mm=three(1.9,2.4,.8,1.),caption='(?i)Suggested Pad Layout',front='SC-?59',
    loc='"Suggested Pad Layout": pads 0.80 x 1.00 mm, columns 1.90 apart (outer edges 1.35 from the middle), rows 2.40 apart, 3.40 over all. Body: 3.00 x 1.60 mm typical, height maximum 1.30 (K) over a standoff of 0.10 (J). The sheet names the leads by place; the numbers are those of the other SOT-23 records'+END)
DI_SOT523 = dict(name='SOT523 (Diodes Incorporated)',body_mm=[1.6, 0.8, 0.9],pins=G_S_D,lands_mm=three(1.,1.29,.4,.51),caption='(?i)Suggested Pad Layout',front='SOT-?523',
    loc='"Suggested Pad Layout": pads 0.40 x 0.51 mm, columns 1.00 apart, rows 1.29 apart, 1.80 over all. Body: 1.60 x 0.80 x 0.75 mm typical, height maximum 0.80 over a standoff of 0.10. The sheet names the leads by place; the numbers are those of the other SOT-523 records'+END)
DI_SOT323 = dict(name='SOT323 (Diodes Incorporated)',body_mm=[2.0, 1.25, 1.1],pins=G_S_D,lands_mm=three(1.3,1.9,.47,.6),caption='(?i)Suggested Pad Layout',front='SOT-?323',
    loc='"Suggested Pad Layout": pads 0.47 x 0.60 mm, columns 1.30 apart, rows 1.90 apart, 2.50 over all. Body: middles of the outline, height maximum 1.00 (A2) over a standoff of 0.10 (A1). The sheet names the leads by place; the numbers are those of the other SOT-323 records'+END)
DI_SOT363_DUAL = dict(name='SOT363 (Diodes Incorporated)',body_mm=[2.0, 1.25, 1.1],pins=DUAL6,lands_mm=rows(3,.65,1.9,.42,.6),caption='(?i)Suggested Pad Layout',front='SOT-?363',
    loc='"Suggested Pad Layout": pads 0.42 x 0.60 mm, pitch 0.65, rows 1.90 apart, 2.50 over all. Body: middles of the outline, height maximum 1.00 (A2) over a standoff of 0.10 (A1). The sheet names the leads by place and the case is the same turned by 180 degrees; counted from the source S1'+END)
DI_SOT26_DUAL = dict(name='SOT-26 (SOT23-6, Diodes Incorporated)',body_mm=[3.0, 1.6, 1.4],pins={'1':'G1','2':'S2','3':'G2','4':'D2','5':'S1','6':'D1'},lands_mm=rows(3,.95,2.4,.55,.8),caption='(?i)Suggested Pad Layout',front='SOT-?26',
    loc='"Suggested Pad Layout": pads 0.55 x 0.80 mm, pitch 0.95, rows 2.40 apart, 3.20 over all. Body: 3.00 x 1.60 x 1.10 mm typical, height maximum 1.30 (K) over a standoff of 0.10 (J). Leads counted from the dot at G1 in the top view of p. 1'+END)
DI_SO8_DUAL = dict(name='SO-8 (Diodes Incorporated)',body_mm=[4.9,3.9,1.75],pins=DUAL8,lands_mm=rows(4,1.27,5.4,.6,1.55),caption='(?i)Suggested Pad Layout',front='SO-?8',
    loc='"Suggested Pad Layout": pads 0.60 x 1.55 mm, pitch 1.27, rows 5.40 apart. Body: middles of the outline, height is the 1.75 maximum'+END)

# Vishay: package information and "recommended minimum pads" printed behind the data sheet
VI_SOT23 = dict(name='SOT-23 (TO-236, Vishay)',body_mm=[2.92, 1.3, 1.12],pins=G_S_D,lands_mm=three(1.9,1.968,.559,.724),caption='RECOMMENDED MINIMUM PADS FOR SOT-23',
    loc='"RECOMMENDED MINIMUM PADS FOR SOT-23": pads 0.559 x 0.724 mm, 2.459 over the lower pair, 2.692 over all. Body: middles of the package drawing D 2.80-3.04, E1 1.20-1.40, A 0.89-1.12 mm'+END)
VI_SOT23_OUTLINE = {**{k:v for k,v in VI_SOT23.items() if k!='lands_mm'},'caption':'SOT-23','no_lands':NO_LANDS,'loc':'package drawing SOT-23: middles of D 2.80-3.04, E1 1.20-1.40, A 0.89-1.12 mm'}
VI_1212_8 = dict(name='PowerPAK 1212-8 (Vishay)',body_mm=[3.3, 3.3, 1.12],pins=S3_G_D4_PAD,caption='RECOMMENDED MINIMUM PADS FOR PowerPAK. 1212-8 Single',
    lands_mm=[*([i+1,-1.435,round(-.99+.66*i,3),.99,.405] for i in range(4)),*([5+i,1.55,round(.99-.66*i,3),.76,.405] for i in range(4)),[9,.5575,0,1.725,2.235]],
    loc='"RECOMMENDED MINIMUM PADS FOR PowerPAK 1212-8 Single": source and gate lands 0.990 x 0.405 mm at 0.660 pitch, drain lands 0.760 x 0.405 mm running into the drain pad of 1.725 x 2.235 mm, 3.86 over all. Body: nominal E 3.30, D 3.30, A 1.04 mm. As drawn: leads 1 to 4 on the left'+END)
VI_1212_8S = {**VI_1212_8,'name':'PowerPAK 1212-8S (Vishay)','body_mm':[3.3, 3.3, 0.83],
    'loc':VI_1212_8['loc'].replace('nominal E 3.30, D 3.30, A 1.04 mm','E 3.30, D 3.30, A 0.83 mm maximum (Case Outline for PowerPAK 1212-8S)').replace('1.725 x','1.725 x')+'. The land pattern in the sheet is headed 1212-8, not 1212-8S'}
VI_1212_8_DUAL = dict(name='PowerPAK 1212-8 dual (Vishay)',body_mm=[3.3, 3.3, 1.12],pins=DUAL8_PAD,caption='RECOMMENDED MINIMUM PADS FOR PowerPAK. 1212-8 Dual',
    lands_mm=[*VI_1212_8['lands_mm'][:8],[9,.5575,-.622,1.725,.99],[10,.5575,.622,1.725,.99]],
    loc='"RECOMMENDED MINIMUM PADS FOR PowerPAK 1212-8 Dual": source and gate lands 0.990 x 0.405 mm at 0.660 pitch, 0.635 from two drain pads of 1.725 x 0.990 mm, 0.010 in = 0.254 mm apart as drawn (the drawing converts it to 0.225 mm); drain lands 0.760 x 0.405 mm running into them, 3.86 over all. Body: nominal E 3.30, D 3.30, A 1.04 mm. As drawn: leads 1 to 4 on the left'+END)
VI_SO8PP = dict(name='PowerPAK SO-8 (Vishay)',body_mm=[6.15, 5.15, 1.12],pins=S3_G_D4_PAD,caption='RECOMMENDED MINIMUM PADS FOR PowerPAK. SO-8 Single',
    lands_mm=[*([i+1,-2.67,round(-1.905+1.27*i,3),1.27,.61] for i in range(4)),*([5+i,2.795,round(1.905-1.27*i,3),1.02,.61] for i in range(4)),[9,.69,0,3.81,3.91]],
    loc='"RECOMMENDED MINIMUM PADS FOR PowerPAK SO-8 Single": source and gate lands 1.27 x 0.61 mm at 1.27 pitch, 0.82 from the drain pad of 3.81 x 3.91 mm, drain lands 1.02 x 0.61 mm running into it, 6.61 over all. Body: nominal E 6.15, D 5.15, A 1.04 mm. As drawn: leads 1 to 4 on the left'+END)
VI_SO8 = dict(name='SO-8 (Vishay)',body_mm=[4.9, 3.9, 1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.054,.559,1.194),caption='RECOMMENDED MINIMUM PADS FOR SO-8',
    loc='"RECOMMENDED MINIMUM PADS FOR SO-8": pads 0.559 x 1.194 mm, pitch 1.270, 6.248 over all. Body: middles of the package drawing D 4.80-5.00, E 3.80-4.00, A 1.35-1.75 mm'+END)
VI_SO8_DUAL = {**VI_SO8,'pins':DUAL8}
VI_SC89_DUAL = dict(name='SOT-563 (SC-89-6, Vishay)',body_mm=[1.6, 1.2, 0.6],pins=DUAL6,lands_mm=rows(3,.5,1.274,.3,.478),caption='RECOMMENDED MINIMUM PADS FOR SC-89',
    loc='"RECOMMENDED MINIMUM PADS FOR SC-89: 6-Lead": pads 0.300 x 0.478 mm, pitch 0.500, 1.752 over all. Body: middles of the package drawing'+END)
VI_SC70_DUAL = dict(name='PowerPAK SC-70-6L dual (Vishay)',body_mm=[2.05, 2.05, 0.8],pins={**DUAL6,'7':'D1 (pad)','8':'D2 (pad)'},caption='(?i)PowerPAK.{0,3} SC-?70-6L dual',
    lands_mm=[*rows(3,.65,1.825,.3,.325),[7,-.3865,0,.613,.95],[8,.3865,0,.613,.95]],
    loc='recommended pad layout for PowerPAK SC70-6L dual: leads 0.300 x 0.325 mm at 0.650 pitch, rows 1.825 apart, two drain pads 0.613 x 0.950 mm, 0.773 apart. Body: nominal 2.05 x 2.05 x 0.75 mm. The pad of D1 lies beside leads 1 and 6'+END)
VI_DPAK = dict(name='TO-252 (DPAK, Vishay)',body_mm=[6.54, 6.095, 2.38],pins=G_D_S,lands_mm=tabbed(4.572,6.435,1.397,2.286,(5.69,6.18)),caption='RECOMMENDED MINIMUM PADS FOR DPAK',
    loc='"RECOMMENDED MINIMUM PADS FOR DPAK (TO-252)": tab 5.690 x 6.180 mm, leads 1.397 x 2.286 mm, 4.572 apart, 10.668 over all. Lead 2 has no land. Body: middles of the package drawing'+END)
VI_SO8PP_DUAL = dict(name='PowerPAK SO-8 dual (Vishay)',body_mm=[6.15, 5.15, 1.12],pins=DUAL8_PAD,caption='RECOMMENDED MINIMUM PADS FOR PowerPAK. SO-8 Dual',
    lands_mm=[*([i+1,-2.67,round(-1.905+1.27*i,3),1.27,.61] for i in range(4)),*([5+i,2.795,round(1.905-1.27*i,3),1.02,.61] for i in range(4)),[9,.69,-1.13,3.81,1.65],[10,.69,1.13,3.81,1.65]],
    loc='"RECOMMENDED MINIMUM PADS FOR PowerPAK SO-8 Dual": source and gate lands 1.27 x 0.61 mm at 1.27 pitch, 0.82 from two drain pads of 3.81 x 1.65 mm, 0.61 apart; drain lands 1.02 x 0.61 mm running into them, 6.61 over all. Body: nominal E 6.15, D 5.15, A 1.04 mm. As drawn: leads 1 to 4 on the left'+END)
VI_SO8L_DUAL = dict(name='PowerPAK SO-8L dual (Vishay)',body_mm=[6.15, 5.13, 1.14],pins={'1':'S1','2':'G1','3':'S2','4':'G2','D1':'D1 (pad)','D2':'D2 (pad)'},caption='RECOMMENDED MINIMUM PAD FOR PowerPAK. SO-8L DUAL',
    lands_mm=[*([i+1,round(-1.905+1.27*i,3),2.715,.41,.72] for i in range(4)),*([n,s*x,y,w,h] for n,s in (('D1',-1),('D2',1)) for x,y,w,h in ((1.115,-1.08,1.73,3.99),(2.215,-2.87,.47,.41),(2.2725,0,.585,.51)))],
    loc='"RECOMMENDED MINIMUM PAD FOR PowerPAK SO-8L DUAL": leads 0.41 x 0.72 mm at 1.27 pitch, lower edge 3.075 from the origin of the drawing; two drain pads of 1.73 x 3.99 mm, 0.50 apart, each with an ear of 0.47 x 0.41 mm at the upper outer corner and one of 0.585 x 0.51 mm at the height of the origin (three rectangles of one name). The drain pads have no number in the sheet. D1 lies over leads 1 and 2 (bottom view on p. 1). Body: nominal E 6.15 over the leads, D 5.13, height is the 1.14 maximum'+END)
VI_SC70 = dict(name='PowerPAK SC-70-6L (Vishay)',body_mm=[2.05, 2.05, 0.8],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D','7':'D (pad)','8':'S (pad)'},caption='(?i)RECOMMENDED PAD LAYOUT FOR PowerPAK.{0,3} SC70-6L Single',
    lands_mm=[*rows(3,.65,1.85,.3,.35),[7,-.325,0,.95,1.5],[8,.6675,-.04,.235,.87]],
    loc='"RECOMMENDED PAD LAYOUT FOR PowerPAK SC70-6L Single": leads 0.300 x 0.350 mm at 0.650 pitch, 2.200 over all, drain pad 0.950 x 1.500 mm in one piece with leads 1, 2, 5 and 6, source pad 0.235 x 0.870 mm. Body: nominal D 2.05, E 2.05, A 0.75 mm'+END)
VI_CHIPFET_DUAL = dict(name='1206-8 ChipFET (Vishay)',body_mm=[3.05, 1.65, 1.1],pins=DUAL8,lands_mm=rows(4,.65,1.473,.406,.559),caption='RECOMMENDED MINIMUM PADS FOR 1206-8 ChipFET',
    loc='"RECOMMENDED MINIMUM PADS FOR 1206-8 ChipFET": pads 0.406 x 0.559 mm, pitch 0.650, 2.032 over all. Body: nominal D 3.05, E1 1.65, A 1.00-1.10 mm'+END)
VI_SOT363_DUAL = dict(name='SOT-363 (SC-70 6 leads, Vishay)',body_mm=[2.0, 1.25, 1.1],pins=DUAL6,lands_mm=rows(3,.648,1.79,.406,.648),caption='RECOMMENDED MINIMUM PADS FOR SC-70: 6-Lead',
    loc='"RECOMMENDED MINIMUM PADS FOR SC-70: 6-Lead": pads 0.406 x 0.648 mm, pitch 0.648, 2.438 over all. Body: nominal D 2.00, E1 1.25, A 0.90-1.10 mm'+END)
VI_TO247 = dict(name='TO-247 (TO-247AC, Vishay)',body_mm=[15.7, 5.02, 20.7],pins=G_D_S,caption='TO-247AC .High Voltage',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-247AC version 1 (facility code 9): nominal E 15.70, A 5.02, D 20.55 mm; leads 5.46 apart, b 1.20 mm; lead assignment printed with version 2')
VI_TO220F = dict(name='TO-220F (TO-220 FULLPAK, Vishay)',body_mm=[10.1, 4.7, 15.97],pins=GDS,caption='TO-220 FULLPAK .High Voltage',no_lands=NO_HOLES,note='Through-hole, full-pack body.',
    loc='outline TO-220 FULLPAK option 1 (facility code 9): nominal E 10.10, A 4.70, D 15.87 mm; leads 2.54 apart, b 0.80 mm; leads named on p. 1')
DI_SO8B_DUAL = dict(name='SO-8 (Diodes Incorporated)',body_mm=[4.9, 3.85, 1.5],pins=DUAL8,lands_mm=rows(4,1.27,4.995,.802,1.505),caption='(?i)Suggested Pad Layout',front='SO-?8',
    loc='"Suggested Pad Layout": pads 0.802 x 1.505 mm, pitch 1.27, 4.612 over a row, 6.50 over both rows. Body: 4.90 x 3.85 x 1.45 mm typical, A 1.40-1.50'+END)
DI_DFN2020_DUAL = dict(name='U-DFN2020-6 (Type B, Diodes Incorporated)',body_mm=[2.0, 2.0, 0.605],pins={**DUAL6,'7':'D1 (pad)','8':'D2 (pad)'},caption='(?i)Suggested Pad Layout',front='DFN2020-6',
    lands_mm=[*rows(3,.65,1.8,.35,.5),[7,-.525,0,.6,1.],[8,.525,0,.6,1.]],
    loc='"Suggested Pad Layout": pads 0.35 x 0.50 mm, pitch 0.65, 2.30 over both rows, two drain pads of 0.60 x 1.00 mm 0.45 apart. Body: typical values. Pins from the bottom view of p. 1: the pad of D1 lies between leads 1 and 6'+END)
DI_DFN1310_DUAL = dict(name='X2-DFN1310-6 (Diodes Incorporated)',body_mm=[1.3,1.,.4],pins=DUAL6,caption='(?i)Suggested Pad Layout',front='DFN1310-6',
    no_lands='The pad drawing places its lands by offsets from the centre lines that were not resolved into positions.',loc='outline X2-DFN1310-6: D 1.30, E 1.00 mm typical, height is the 0.40 maximum; pins from the internal schematic of p. 1')
DI_PDI3333 = dict(name='PowerDI3333-8 (Diodes Incorporated)',body_mm=[3.3, 3.3, 0.85],pins=S3_G_D4_PAD,caption='(?i)Suggested Pad Layout',front='PowerDI.? ?3333-8',
    lands_mm=[*([i+1,round(-.975+.65*i,3),1.5,.42,.7] for i in range(4)),*([5+i,round(.975-.65*i,3),-1.58,.42,.54] for i in range(4)),[9,0,-.455,2.37,1.71]],
    loc='"Suggested Pad Layout": source and gate pads 0.42 x 0.70 mm at 0.65 pitch, drain area 2.37 x 2.25 mm with its outer 0.54 cut into four fingers of 0.42 mm, 3.70 over all. Body: typical values'+END)

# STMicroelectronics: outline tables with minimum and maximum (middles taken), recommended footprints; leads from the internal schematic of p. 1
_ST_DPAK = 'Body: middles of E 6.40-6.60, D 6.00-6.20, A 2.20-2.40 mm; leads 2.28 apart. Lead 2 is cut short and has no land'
ST_DPAK = dict(name='TO-252 (DPAK, STMicroelectronics)',body_mm=[6.5, 6.1, 2.4],pins=G_D_S,lands_mm=tabbed(4.572,6.5,1.5,2.9,(6.3,6.5)),caption='DPAK .TO-252.( type (A|C2))? (recommended )?footprint',
    loc='recommended footprint: tab 6.3 x 6.5 mm, leads 1.5 x 2.9 mm, 4.572 apart, 1.8 (minimum) from the tab, 11.2 over all. '+_ST_DPAK+END)
ST_DPAK_L = dict(name='TO-252 (DPAK, STMicroelectronics)',body_mm=[6.5, 6.1, 2.4],pins=G_D_S,lands_mm=tabbed(4.572,6.25,1.5,2.8,(6.3,6.1)),caption='DPAK footprint',
    loc='"DPAK footprint" (Rev. L): tab 6.3 x 6.1 mm, leads 1.5 x 2.8 mm, 4.572 apart, 10.7 over all. '+_ST_DPAK+END)
ST_DPAK_OLD = dict(name='TO-252 (DPAK, STMicroelectronics)',body_mm=[6.5, 6.1, 2.4],pins=G_D_S,lands_mm=tabbed(4.6,6.65,1.6,3.,(6.7,6.7)),caption='DPAK FOOTPRINT',
    loc='"DPAK FOOTPRINT": tab 6.7 x 6.7 mm, leads 1.6 x 3.0 mm, 2.3 to each side of the middle, 1.8 from the tab. '+_ST_DPAK+END)
ST_D2PAK = dict(name='TO-263 (D2PAK, STMicroelectronics)',body_mm=[10.2, 9.15, 4.6],pins=G_D_S,lands_mm=tabbed(5.08,10.275,1.6,3.5,(12.2,9.75)),caption='D2PAK FOOTPRINT',
    loc='"D2PAK FOOTPRINT": tab 12.2 x 9.75 mm, leads 1.6 x 3.5 mm, 5.08 apart, 16.9 over all. Body: middles of E 10.0-10.4, D 8.95-9.35, A 4.4-4.6 mm. Lead 2 is cut short and has no land'+END)
ST_SOT223 = dict(name='SOT-223 (STMicroelectronics)',body_mm=[6.5,3.5,1.8],pins=G_D_S,lands_mm=tabbed(4.6,6.4,1.2,1.5,(3.3,1.5),True),caption='SOT-223 recommended footprint',
    loc='"SOT-223 recommended footprint": tab 3.3 x 1.5 mm, leads 1.2 x 1.5 mm at 2.3 pitch, rows 6.4 apart. Body: typical D 6.5, E 3.5 mm, height is the 1.8 maximum'+END)
ST_SOT223_OUTLINE = {**{k:v for k,v in ST_SOT223.items() if k!='lands_mm'},'caption':'(?i)SOT-223 mechanical data','no_lands':NO_LANDS,'loc':'outline SOT-223: typical D 6.50, E 3.50 mm, height is the 1.80 maximum; leads 2.30 apart, b 0.70, tab 3.00 wide'}
ST_TO220 = dict(name='TO-220 (STMicroelectronics)',body_mm=[10.2, 4.5, 15.75],pins=G_D_S,caption='TO-220 MECHANICAL DATA',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-220: 10.0-10.4 wide, 4.40-4.60 thick, 15.25-15.75 high with the tab (middles); leads in line at 2.55 mm (2.40-2.70), 0.61-0.88 x 0.49-0.70 mm')
ST_TO220FP = dict(name='TO-220F (TO-220FP, STMicroelectronics)',body_mm=[10.2, 4.5, 16.4],pins=GDS,caption='TO-220FP (drawing|package outline)',no_lands=NO_HOLES,note='Through-hole, full-pack body.',
    loc='outline TO-220FP: middles of H 10.0-10.4, A 4.4-4.6, L6 15.9-16.4 mm; leads in line at 2.55 mm (G1 2.4-2.7), F 0.75-1.00 x E 0.45-0.70 mm')
ST_TO247 = dict(name='TO-247 (STMicroelectronics)',body_mm=[15.6, 5.0, 20.15],pins=G_D_S,caption='(?i)TO-247 (package outline|mechanical data)',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-247: middles of E 15.45-15.75, A 4.85-5.15, D 19.85-20.15 mm; leads 5.45 apart, b 1.0-1.4 x c 0.40-0.80 mm')
ST_TO3PF = dict(name='TO-3PF (STMicroelectronics)',body_mm=[15.5, 5.5, 24.7],pins=GDS,caption='TO-3PF drawing',no_lands=NO_HOLES,note='Through-hole, full-pack body.',
    loc='outline TO-3PF: middles of H 15.30-15.70, A 5.30-5.70, L6 24.30-24.70 mm; leads 5.45 apart, F 0.65-0.95 x E 0.80-1.10 mm')
_ST_FINGERS = 'The two middle fingers are stored as wide as a lead'
ST_FLAT56 = dict(name='PowerFLAT 5x6 (STMicroelectronics)',body_mm=[6.15, 5.2, 1.0],pins=S3_G_D4_PAD,caption='PowerFLAT.{0,3} 5x6 recommended footprint',
    lands_mm=[*([i+1,round(-1.905+1.27*i,3),2.725,.65,1.15] for i in range(4)),[5,1.9375,-3.025,.725,.55],[6,.625,-3.025,.65,.55],[7,-.625,-3.025,.65,.55],[8,-1.9375,-3.025,.725,.55],[9,0,-.7,4.6,4.1]],
    loc='recommended footprint: leads 0.65 x 1.15 mm at 1.27 pitch, 0.80 to the drain pad of 4.60 x 4.10 mm, 6.60 over all with the drain fingers (0.55 long, cuts between 1.90 and 3.15 over the middle). '+_ST_FINGERS+'. Body (type C): typical D 5.20, E 6.15, A 0.80-1.00 mm'+END)
ST_FLAT56_SR = dict(name='PowerFLAT 5x6 (type S-R, STMicroelectronics)',body_mm=[6.15, 5.2, 1.0],pins=S3_G_D4_PAD,caption='Recommended footprint',
    lands_mm=[*([i+1,round(-1.905+1.27*i,3),2.675,.65,1.25] for i in range(4)),[5,1.9,-3.025,.65,.55],[6,.625,-3.025,.65,.55],[7,-.625,-3.025,.65,.55],[8,-1.9,-3.025,.65,.55],[9,0,-.8,4.45,3.9]],
    loc='"Recommended footprint": leads 0.65 x 1.25 mm at 1.27 pitch, 0.90 to the drain pad of 4.45 x 3.90 mm, 6.60 over all with the drain fingers (0.55 long, cuts between 1.90 and 3.15 over the middle). '+_ST_FINGERS+'. Body (type S-R): typical D 5.20, E 6.15, A 0.80-1.00 mm'+END)
DUAL8_21 = {'1':'S2','2':'G2','3':'S1','4':'G1','5':'D1','6':'D1','7':'D2','8':'D2','9':'D2 (pad)','10':'D1 (pad)'}  # transistor 2 at leads 1 and 2, over pad 7-8
def _st_islands(wide,ears=False):
    """Double-island PowerFLAT: four leads, two drain pads 0.40 mm apart, a finger of the pad for each of leads 5 to 8, and the ears of the wettable-flank pattern."""
    pad,out = round(wide/2-.2,3),round(wide/2-1.575,3)
    side = lambda s,lead: [[lead,round(s*(1.575+out/2),4),-3.025,out,.55],[lead+(1 if s>0 else -1),s*.575,-3.025,.75,.55]]
    lands = [*([i+1,round(-1.905+1.27*i,3),2.675,.65,1.25] for i in range(4)),*side(1,5),*side(-1,8)[::-1],[9,-round(.2+pad/2,4),-.8,pad,3.9],[10,round(.2+pad/2,4),-.8,pad,3.9]]
    if ears:
        w = round(2.7-wide/2,3)
        lands += [[k,s*round(wide/2+w/2,4),y,w,.8] for k,s in ((9,-1),(10,1)) for y in (-1.89,.56)]
    return lands
def _st_dual(kind,wide,body,ears=False,pins=DUAL8_21):
    return dict(name='PowerFLAT 5x6 dual (double island'+kind+', STMicroelectronics)',body_mm=[body,5.2,1.],pins=pins,caption='PowerFLAT.{0,3} 5x6 double island recommended footprint',lands_mm=_st_islands(wide,ears),
        loc=f'"double island recommended footprint": leads 0.65 x 1.25 mm at 1.27 pitch, 0.90 to the two drain pads, which are {wide:.2f} mm over both with 0.40 between them and 3.90 high; 6.60 over all with the drain fingers (0.55 long, cuts between 1.90 and 3.15 over the middle)'
        +('; on each side two ears 0.80 high, the first 0.46 below the fingers and 1.65 between them, 5.40 over all, stored as further rectangles of pads 9 and 10' if ears else '')
        +f'. Body: typical D 5.20, E {body:.2f}, A 0.80-1.00 mm; pins from the circuit on p. 1'+END)
ST_FLAT56_DUAL = _st_dual('',4.6,6.15)
ST_FLAT56_DUAL_R = _st_dual('',4.45,6.15)
ST_FLAT56_DUAL_WF = _st_dual(' WF',4.6,6.4,True)
ST_FLAT56_DUAL_WF_R = _st_dual(' WF',4.45,6.4,True)
ST_FLAT56_DUAL_WF_PLAIN = _st_dual(' WF',4.6,6.4)
ST_FLAT56_DUAL_WF_PLAIN_12 = _st_dual(' WF',4.6,6.4,pins=DUAL8_PAD)
ST_SO8_DUAL = dict(name='SO-8 (STMicroelectronics)',body_mm=[4.9,3.9,1.75],pins=DUAL8,lands_mm=rows(4,1.27,5.3,.6,1.4),caption='SO-8 recommended footprint',
    loc='"SO-8 recommended footprint": pads 0.6 mm wide at 1.27 pitch, rows 3.9 apart inside and 6.7 over all. Body: typical D 4.90, E1 3.90 mm, height is the 1.75 maximum; pins from the circuit on p. 1'+END)
ST_SO8_DUAL_OUTLINE = dict(name='SO-8 (STMicroelectronics)',body_mm=[4.9,3.9,1.75],pins=DUAL8,caption='SO-8 MECHANICAL DATA',no_lands=NO_LANDS,
    loc='outline SO-8: middles of D 4.8-5.0, F 3.8-4.0 mm, height is the 1.75 maximum; leads 1.27 apart; pins from the circuit on p. 1')

# Taiwan Semiconductor: outline and suggested pad layout on the last page but one, circuit with the pin numbers on p. 1
TS_SOP8 = dict(name='SOP-8 (Taiwan Semiconductor)',body_mm=[4.85, 3.9, 1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.0545,.559,1.194),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*SOP-8',front='SOP-8',
    loc='"Suggested pad layout" SOP-8: pads 0.559 x 1.194 mm at 1.270 pitch, 3.861 between the rows, 6.248 over all. Body: 4.85 +-0.15, 3.9 +-0.20, height 1.55 +-0.2; pins from the circuit on p. 1'+END)
TS_SOP8_D = dict(name='SOP-8 (Taiwan Semiconductor)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.05,.6,1.25),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*SOP-8',front='SOP-8',
    loc='"Suggested pad layout" SOP-8: 4.41 over four pads at 1.27 pitch with 0.67 between them (0.60 wide), 3.80 between the rows, 6.30 over all. Body: 4.90 +-0.10, 3.90 +-0.10, height is the 1.75 maximum; pins from the circuit on p. 1'+END)
TS_SOT23 = dict(name='SOT-23 (Taiwan Semiconductor)',body_mm=[2.9, 1.3, 1.05],pins=G_S_D,lands_mm=three(1.9,2.,.8,.9),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*SOT-23',front='SOT-23',
    loc='"Suggested pad layout" SOT-23: pads 0.80 x 0.90 mm, two at 0.95 to each side of the middle, rows 2.00 apart. Body: 2.90 +-0.10, 1.30 +-0.10, height 0.95 as printed; pins from p. 1'+END)
TS_SOT23_A = dict(name='SOT-23 (Taiwan Semiconductor)',body_mm=[2.9, 1.6, 1.3],pins=G_S_D,lands_mm=three(1.9,1.97,.56,.725),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*SOT-23',front='SOT-23',
    loc='"Suggested pad layout" SOT-23: pads 0.56 x 0.725 mm, 1.34 between and 2.46 over the lower two, 1.245 between the rows, 2.69 over all. Body: 2.9 +-0.20, 1.6 +-0.20, height 1.1 +-0.20; pins from the circuit on p. 1'+END)
TS_SOT23_J = dict(name='SOT-23 (Taiwan Semiconductor)',body_mm=[2.92,1.6,1.25],pins=G_S_D,lands_mm=three(1.9,2.35,.85,.85),caption='HQ2SD07-SOT23-025',front='SOT-23',
    loc='"Suggested pad layout" SOT-23: pads 0.85 x 0.85 mm, two at 0.95 to each side of the middle, rows 2.35 apart. Body: 2.92 +-0.12, 1.60 (+0.10, -0.40), height is the 1.25 maximum; pins from the circuit on p. 1'+END)
TS_SOT26 = dict(name='SOT-26 (Taiwan Semiconductor)',body_mm=[2.9, 1.5, 1.2],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D'},lands_mm=rows(3,.95,2.4,.8,1.),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*SOT-26',front='SOT-26',
    loc='"Suggested pad layout" SOT-26: pads 0.80 x 1.00 mm at 0.95 pitch, rows 2.40 apart, 3.40 over all. Body: 2.90, 1.50, height 1.10 +-0.10; pins from the circuit on p. 1'+END)
def _ts56(finger,over,lead,ear,total,gap,long,split=None):
    """5 x 6 mm pattern: four leads, the drain pad 3.91 wide, wider for the last `ear` below the fingers of leads 5 to 8."""
    top,root = -total/2,-total/2+long
    bottom = total/2-1.27-gap; r = lambda v:round(v,4)
    lands = [*([i+1,r(-1.905+1.27*i),r(total/2-.635),lead,1.27] for i in range(4)),*([5+i,r(1.905-1.27*i),r(top+long/2),lead,long] for i in range(4))]
    for pad,s in ([(9,0)] if split is None else [(9,-1),(10,1)]):
        for w,y0,y1 in ((3.91,root,bottom),(over,root,root+ear)):
            x0,x1 = (-w/2,w/2) if not s else (split/2,w/2)
            lands.append([pad,r((s or 1)*(x0+x1)/2),r((y0+y1)/2),r(x1-x0),r(y1-y0)])
    return lands
_TS56 = 'leads {} x 1.27 mm at 1.27 pitch, 0.82 to the drain pad, which is 4.52 high with its fingers (3.81 without), 3.91 wide and {} wide over the fingers and the last 0.31 below them; 6.61 over all. The fingers are stored as wide as the leads'
TS_PDFN56 = dict(name='PDFN56 (Taiwan Semiconductor)',body_mm=[5.75, 4.9, 1.1],pins=S3_G_D4_PAD,lands_mm=_ts56(None,4.42,.61,.31,6.61,.82,.71),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*PDFN56',front='PDFN56',
    loc='"Suggested pad layout" PDFN56: '+_TS56.format('0.61','4.42')+'. Body: 4.9 +-0.1, 5.75 +-0.05 (6.0 with the leads), height 1.0 +-0.1; pins from the circuit on p. 1'+END)
TS_PDFN56_75 = dict(name='PDFN56 (Taiwan Semiconductor)',body_mm=[5.75, 4.9, 1.1],pins=S3_G_D4_PAD,lands_mm=_ts56(None,4.56,.75,.31,6.61,.82,.71),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*PDFN56',front='PDFN56',
    loc='"Suggested pad layout" PDFN56: '+_TS56.format('0.75','4.56')+'. Body: 4.90 +-0.10, 5.75 +-0.05 (6.00 with the leads), height 1.00 +-0.10; pins from the circuit on p. 1'+END)
TS_PDFN56_DUAL = dict(name='PDFN56 dual (Taiwan Semiconductor)',body_mm=[5.75, 4.9, 1.1],pins=DUAL8_PAD,lands_mm=_ts56(None,4.56,.75,.31,6.61,.82,.71,.52),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*PDFN56 Dual',front='PDFN56 Dual',
    loc='"Suggested pad layout" PDFN56 Dual: '+_TS56.format('0.75','4.56')+', and the pad is cut in two by a slot of 0.52. Body: 4.90 +-0.10, 5.75 (6.00 with the leads), height 1.00 +-0.10; pins from the circuits on p. 1'+END)
TS_PDFN56U = dict(name='PDFN56 (PDFN56U, wettable flanks, Taiwan Semiconductor)',body_mm=[5.75, 4.9, 1.1],pins=S3_G_D4_PAD,lands_mm=_ts56(None,4.56,.75,.3,6.8,.92,.8),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*PDFN56U',front='PDFN56U',
    loc='"Suggested pad layout" PDFN56U: leads 0.75 x 1.27 mm at 1.27 pitch, 0.92 to the drain pad, which is 4.60 high with its fingers (3.80 without), 3.91 wide and 4.56 wide over the fingers and the last 0.30 below them; 6.80 over all. The fingers are stored as wide as the leads. Body: middles of 4.80-5.00, 5.70-5.80 (6.25-6.45 with the leads), 0.90-1.10; pins from the circuit on p. 1'+END)
TS_PDFN56_B = dict(name='PDFN56 (Taiwan Semiconductor)',body_mm=[5.75, 4.9, 1.1],pins=S3_G_D4_PAD,caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*PDFN56',front='PDFN56',
    lands_mm=[*([i+1,round(-1.905+1.27*i,3),2.67,.6,1.27] for i in range(4)),*([5+i,round(1.905-1.27*i,3),-2.95,.6,.71] for i in range(4)),[9,0,-.69,4.52,3.81]],
    note='The sheet draws two outlines, 5.20 x 5.70 x 1.10 mm and 4.90 x 5.75 x 1.00 mm, with one pad layout; the second is stored.',
    loc='"Suggested pad layout" PDFN56: leads 0.60 x 1.27 mm at 1.27 pitch, 0.82 to the drain pad of 4.52 x 4.52 mm with its fingers of 0.71. The fingers are stored as wide as the leads. Body: the second outline, 4.90 +-0.10, 5.75 +-0.05 (6.00 with the leads), height 1.00 +-0.10; pins from the circuit on p. 1'+END)
TS_SOT223 = dict(name='SOT-223 (Taiwan Semiconductor)',body_mm=[6.5, 3.5, 1.8],pins=G_D_S,lands_mm=[[1,-2.3,3.2,1.2,1.6],[2,0,3.2,1.2,1.6],[3,2.3,3.2,1.2,1.6],[4,0,-3.2,3.4,1.6]],caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*SOT-223',front='SOT-223',
    loc='"Suggested pad layout" SOT-223: tab 3.40 x 1.60 mm, leads 1.20 x 1.60 mm at 2.30 pitch, rows 6.40 apart, 8.00 over all. Body: 6.50 +-0.10, 3.50 +-0.10, height 1.60 +-0.10 above the standoff; pins from the circuit on p. 1'+END)
TS_DPAK = dict(name='TO-252 (DPAK, Taiwan Semiconductor)',body_mm=[6.6, 6.1, 2.4],pins=G_D_S,lands_mm=tabbed(4.57,6.435,1.4,2.29,(5.69,6.18)),caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*TO-252 \(DPAK\)',front='DPAK',
    loc='"Suggested pad layout" TO-252: tab 5.69 x 6.18 mm, leads 1.40 x 2.29 mm, 4.57 apart, 2.20 from the tab, 10.67 over all. Body: 6.60 +-0.20, 6.10 +-0.10, height 2.30 +-0.10; pins from the circuit on p. 1. Lead 2 is cut short and has no land'+END)
TS_IPAK = dict(name='TO-251 (IPAK, Taiwan Semiconductor)',body_mm=[6.6, 2.3, 6.22],pins=G_D_S,caption=r'PACKAGE OUTLINE DIMENSIONS[\s\S]*TO-251 \(IPAK\)',front='IPAK',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-251 (IPAK): body 6.60 wide, 6.10 +-0.12 high without the tab, 2.30 thick; leads in line at 2.29 mm; pins from the circuit on p. 1')
TS_IPAK_B = {**{k:v for k,v in TS_IPAK.items() if k!='body_mm'},'note':'Through-hole. The drawing gives no thickness of the body.','loc':'outline TO-251 (IPAK): body 6.60 wide, 6.10 high without the tab; leads in line at 2.28 mm; pins from the circuit on p. 1'}

# Micro Commercial: outline table, land pattern (where there is one) and circuit all on p. 1; minimum and maximum (middles taken, height the maximum)
MCC_ = 'DIMENSIONS'
DUAL6_21 = {'1':'S2','2':'G2','3':'D1','4':'S1','5':'G1','6':'D2'}
MCC_SOT23 = dict(name='SOT-23 (MCC)',body_mm=[2.92,1.3,1.1],pins=G_S_D,lands_mm=three(1.9,2.,.8,.9),caption=MCC_,front='SOT-23',
    loc='"Suggested Solder Pad Layout": pads 0.800 x 0.900 mm, columns 1.90 apart, rows 2.000 apart. Body: middles of A 2.80-3.04, C 1.20-1.40, height is the 1.10 maximum; pins named beside the circuit'+END)
MCC_SOT723 = dict(name='SOT-723 (MCC)',body_mm=[1.2,.8,.54],pins=G_S_D,lands_mm=three(.8,1.,.32,.3,(.42,.3)),caption=MCC_,
    loc='"Suggested Solder Pad Layout": two pads 0.32 x 0.30 mm 0.80 apart, the third 0.42 x 0.30 mm, rows 1.00 apart. Body: middles of A 1.10-1.30, C 0.70-0.90, height is the 0.54 maximum; pins named beside the circuit'+END)
MCC_SOT363_DUAL = dict(name='SOT-363 (MCC)',body_mm=[2.,1.25,1.1],pins=DUAL6,lands_mm=rows(3,.65,1.94,.4,.8),caption=MCC_,
    loc='"Suggested Solder Pad Layout": pads 0.40 x 0.80 mm, pitch 0.65, rows 1.94 apart. Body: middles of H 1.80-2.20, B 1.15-1.35, height is the 1.10 maximum; pins from the circuit'+END)
MCC_SOT363_DUAL_21 = {**MCC_SOT363_DUAL,'pins':DUAL6_21}
MCC_SOT563_DUAL = dict(name='SOT-563 (MCC)',body_mm=[1.6,1.2,.65],pins=DUAL6,caption=MCC_,no_lands=NO_LANDS,
    loc='outline SOT-563: middles of H 1.50-1.70, B 1.10-1.30, height is the 0.65 maximum; leads 0.50 apart; pins from the circuit')
MCC_SOT563_DUAL_21 = {**MCC_SOT563_DUAL,'pins':DUAL6_21}
MCC_SO8 = dict(name='SOP-8 (MCC)',body_mm=[4.9,3.9,1.75],pins=S3_G_D4,lands_mm=rows(4,1.27,5.,.8,1.5),caption=MCC_,front='SOP-8',
    loc='"Suggested Solder Pad Layout": pads 0.80 x 1.50 mm, pitch 1.27, 4.61 over a row, 6.50 over both rows. Body: middles of F 4.70-5.10, J 3.80-4.00, height is the 1.75 maximum; pins from the circuit'+END)
MCC_SO8_DUAL = {**MCC_SO8,'pins':DUAL8}
MCC_DFN2020_DUAL = dict(name='DFN2020-6 (DFN2020-6L, MCC)',body_mm=[2.,2.,.85],pins=DUAL6,caption=MCC_,front='DFN2020-6L',no_lands=NO_LANDS,
    note='The two exposed pads have no number and no name in the sheet.',loc='outline DFN2020-6L: middles of D and E 1.950-2.050, height is the 0.850 maximum; leads 0.650 apart, two pads underneath; pins from the circuit')
MCC_DFN3333 = dict(name='DFN3333-8 (DFN3333, MCC)',body_mm=[3.25,3.25,.85],pins=S3_G_D4_PAD,caption=MCC_,front='DFN3333',no_lands=NO_LANDS,
    loc='outline DFN3333: middles of A and B 3.20-3.30, height is the 0.85 maximum; leads 0.65 apart, pad one piece with leads 5 to 8; pins from the circuit')
MCC_DFN5060 = dict(name='DFN5060-8 (DFN5060, MCC)',body_mm=[5.855, 5.1, 1.2],pins=S3_G_D4_PAD,caption=MCC_,front='DFN5060',no_lands=NO_LANDS,
    loc='outline DFN5060: middles of G 4.80-5.40, H 5.65-6.06, height is the 1.20 maximum; leads 1.17-1.37 apart, pad one piece with leads 5 to 8; pins from the circuit')
MCC_DFN5060_DUAL = dict(name='DFN5060-8 dual (DFN5060-8D, MCC)',body_mm=[6.0, 5.0, 0.9],pins=DUAL8_PAD,caption=MCC_,front='DFN5060-8D',no_lands=NO_LANDS,
    loc='outline DFN5060-8D: middles of D 4.90-5.10, E 5.90-6.10, height is the 0.90 maximum; leads 1.27 apart, each drain pad one piece with its two leads; pins from the circuit')
MCC_DPAK = dict(name='TO-252 (DPAK, MCC)',body_mm=[6.6,6.1,2.4],pins=G_D_S,caption=MCC_,no_lands=NO_LANDS,
    loc='outline DPAK: middles of E 6.50-6.70, H 6.00-6.20, height is the 2.40 maximum; leads 2.18-2.39 apart; pins named beside the circuit')
MCC_DPAK_CODED = {**MCC_DPAK,'caption':'Planar Power'}  # MCU05N60A: the words of the drawing are stored in a private code, so another line names the page


# IXYS
_IXT = '; the tab is lead 4, drain'
IX_TO247 = dict(name='TO-247 (IXYS)',body_mm=[15.94, 5.02, 21.34],pins=G_D_S,caption=r'TO-247 (\(IXFH\) )?Outline',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-247: middles of E 15.75-16.13, A 4.83-5.21, D 20.80-21.34 mm; leads 5.45 apart, b 1.14-1.40 x C 0.61-0.80 mm'+_IXT)
IX_TO247_A = {**IX_TO247,'body_mm':[15.86, 5.0, 21.45],'loc':'outline TO-247: middles of E 15.48-16.24, A 4.70-5.30, D 20.79-21.45 mm; leads 5.45 apart, b 0.99-1.40 x c 0.38-0.89 mm'+_IXT}
IX_TO247_B = {**IX_TO247,'body_mm':[16.005, 5.0, 21.46],'caption':r'TO-247 \(IX[TF]H\) Outline','loc':'outline TO-247: middles of E 15.75-16.26, A 4.7-5.3, D 20.80-21.46 mm; leads 5.20-5.72 apart, b 1.0-1.4 x C 0.4-0.8 mm; the drain is lead 2 and the tab'}
IX_PLUS247 = dict(name='PLUS247 (IXYS)',body_mm=[15.94, 5.02, 21.34],pins=G_D_S,caption='PLUS ?247.{0,4} Outline',no_lands=NO_HOLES,note='Through-hole, a TO-247 body without the screw hole.',
    loc='outline PLUS 247: middles of E 15.75-16.13, A 4.83-5.21, D 20.80-21.34 mm; leads 5.45 apart, b 1.14-1.40 x C 0.61-0.80 mm; p. 1 names the tab drain')
IX_TO264 = dict(name='TO-264 (IXYS)',body_mm=[20.0, 5.0, 26.3],pins=G_D_S,caption='TO-264 Outline',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-264: middles of E 19.70-20.30, A 4.70-5.30, D 25.70-26.30 mm; leads 5.46 apart, b 0.90-1.25 x c 0.50-0.85 mm'+_IXT)
IX_TO264AA = {**IX_TO264,'name':'TO-264 (TO-264AA, IXYS)','body_mm':[19.885, 4.975, 26.16],'caption':'TO-264 AA Outline','loc':'outline TO-264 AA: middles of E 19.81-19.96, A 4.82-5.13, D 25.91-26.16 mm; leads 5.46 apart, b 1.12-1.42 x c 0.53-0.83 mm'+_IXT}
IX_TO3P = dict(name='TO-3P (IXYS)',body_mm=[15.65, 4.8, 20.3],pins=G_D_S,caption=r'TO-3P \(IXTQ\) Outline',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-3P: middles of E 15.50-15.80, A 4.70-4.90, D 19.80-20.30 mm; leads 5.45 apart, b 0.90-1.15 x c 0.55-0.80 mm; the drain is lead 2 and the tab')
IX_TO220 = dict(name='TO-220 (IXYS)',body_mm=[10.0, 4.5, 15.9],pins=G_D_S,caption='TO-220 Outline',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-220: middles of E 9.70-10.30, A 4.30-4.70, D 14.90-15.90 mm; leads 2.54 apart, b 0.60-1.00 x c 0.35-0.65 mm'+_IXT)
IX_TO263HV = dict(name='TO-263 (TO-263AB VHV, IXYS)',body_mm=[10.0, 9.2, 4.7],pins={'1':'G','2':'S','3':'D'},caption=r'TO-263AB \(VHV\) Outline',no_lands=NO_LANDS,note='Two leads only: the source is lead 2 and the tab, lead 3, is the drain, unlike the usual TO-263.',
    loc='outline TO-263AB (VHV): middles of E 9.80-10.20, D 9.00-9.40, A 4.30-4.70 mm; leads 5.08 apart, b 0.70-0.90 mm, overall H 15.00-15.60 mm')
IX_SOT227 = dict(name='SOT-227B (miniBLOC, IXYS)',body_mm=[38.115, 25.285, 12.22],pins={'G':'G','S1':'S','S2':'S','D':'D'},caption='SOT-227 ?B.{0,9} Outline',no_lands='The package has screw terminals; the sheet prints no board drawing.',note='Isolated module with four M4 screw terminals. The sheet gives them no numbers; seen on p. 1 the gate and one source are side by side, the drain and the other source opposite. S1 and S2 are names given here to the two source terminals.',
    loc='outline SOT-227B: middles of H 38.00-38.23, N 25.15-25.42, J 11.68-12.22 mm; terminals named on p. 1')
IX_TO3P_A = {**IX_TO3P,'body_mm':[15.65, 4.8, 20.1],'caption':'TO-3P Outline','loc':'outline TO-3P: middles of E 15.50-15.80, A 4.70-4.90, D 19.80-20.10 mm; leads 5.45 apart, b 0.90-1.15 x c 0.55-0.80 mm'+_IXT}
IX_TO263_A = dict(name='TO-263 (IXYS)',body_mm=[10.03, 9.145, 4.83],pins=G_D_S,caption='TO-263 Outline',no_lands=NO_LANDS,
    loc='outline TO-263: middles of E 9.65-10.41, D 8.64-9.65, A 4.06-4.83 mm; leads 2.54 apart, b 0.51-0.99 mm; lead 2 is cut short'+_IXT)
IX_TO263 = dict(name='TO-263 (IXYS)',body_mm=[10.03, 9.015, 4.7],pins=G_D_S,lands_mm=[[1,-2.54,6.8,1.6,3.],[3,2.54,6.8,1.6,3.],[4,0,-3.95,11.,8.7]],caption='TO-263 Outline',
    loc='land drawing in the TO-263 outline, inches with rounded millimetres in brackets: tab copper 11.0 x 8.7 mm, leads 1.6 x 3.0 mm at 2.5 mm (e 2.54) from the middle, 16.6 mm overall; the 5.0 mm printed for the gap leaves 0.1 mm of rounding. Lead 2 is cut short and has no land. Body: middles of E 9.65-10.41, D 8.63-9.40, A 4.30-4.70 mm'+_IXT)
_TB = dict(no_lands=NO_LANDS)
TB_SOT23F = dict(name='SOT-23F (Toshiba)',body_mm=[2.9, 1.8, 0.88],pins=G_S_D,caption=r'Nickname: SOT-23F|SOT-23F[\s\S]*TOSHIBA\s+2-3Z1A',**_TB,loc='outline SOT-23F: 2.9 +-0.2 x 1.8 +-0.1, height 0.8 mm, 2.4 +-0.1 over the flat leads; leads 1 and 2 at 0.95 to each side of the middle, b 0.42 mm; pins from p. 1')
TB_VESM = dict(name='VESM (Toshiba 2-1L1B)',body_mm=[1.2, 0.8, 0.55],pins=G_S_D,caption=r'TOSHIBA\s+2-1L1B',**_TB,loc='outline VESM: 1.2 +-0.05 x 0.8 +-0.05 x 0.5 +-0.05, 1.2 over the leads; leads 1 and 2 at 0.4 to each side of the middle, b 0.22, lead 3 0.32 mm wide; pins under the drawing')
TB_SOT23 = dict(name='SOT-23 (SOT23, Toshiba)',body_mm=[2.9, 1.3, 1.0],pins=G_S_D,caption=r'Nickname: SOT23',**_TB,loc='outline SOT23: 2.9 +-0.1 x 1.3 +-0.1, height 0.9 +-0.1, 2.4 +-0.2 over the leads; leads 1 and 2 1.9 apart, b 0.4 mm; pins from p. 1')
TB_SOT23_A = {**TB_SOT23,'caption':'Package Dimensions'}
TB_USM = dict(name='SC-70 (USM, Toshiba)',body_mm=[2.0, 1.25, 1.0],pins=G_S_D,caption=r'Nickname: USM|JEITA\s+SC-70',**_TB,loc='outline USM: 2.0 +-0.2 x 1.25 +-0.1 x 0.90 +-0.1, 2.1 +-0.1 over the leads; leads 1 and 2 1.3 apart, b 0.3 mm; pins from p. 1')
TB_CST3C = dict(name='CST3C (Toshiba)',body_mm=[0.8, 0.6, 0.4],pins=G_S_D,caption=r'Nickname: CST3C',**_TB,loc='outline CST3C: 0.6 +-0.05 x 0.8 +-0.05, height 0.38 mm, no leads; pads 1 and 2 0.35 apart, 0.15 x 0.2 mm, pad 3 0.5 x 0.2 mm, rows 0.5 apart; pins from p. 1')
TB_SOPADV = dict(name='SOP-8 Advance (Toshiba 2-5Q1S)',body_mm=[5.0, 5.0, 1.0],pins=S3_G_D4_PAD,caption=r'Nickname: SOP Advance',**_TB,loc='outline 2-5Q1S: 5.0 +-0.2 x 5.0 +-0.2 x 0.95 +-0.05, 6.0 +-0.3 over the leads; leads at 1.27 pitch, b 0.4; drain pad 4.25 wide, 3.5 high below the body. The sheet numbers the leads only, 9 is given here to the pad; pins from p. 1')
TB_SOPADV_2 = {**TB_SOPADV,'note':'The sheet offers a second body, SOP Advance(N), 2-5W1A, as well; the first one is stored.'}
TB_TSONADV = dict(name='TSON8 Advance (Toshiba 2-3X1S)',body_mm=[3.1, 3.1, 0.9],pins=S3_G_D4_PAD,caption=r'Nickname: TSON Advance',**_TB,loc='outline 2-3X1S: 3.1 +-0.1 x 3.1 +-0.1 x 0.85 +-0.05, 3.3 +-0.3 over the leads; leads at 0.65 pitch, b 0.32; drain pad 2.49 wide, 2.1 high below the body. The sheet numbers the leads only, 9 is given here to the pad; pins from p. 1')
TB_TO220SIS = dict(name='TO-220SIS (Toshiba 2-10U1S)',body_mm=[10.0, 4.5, 15.3],pins=GDS,caption=r'Nickname: TO-220SIS',no_lands=NO_HOLES,note='Through-hole, full-pack body.',loc='outline TO-220SIS: 10 +-0.3 wide, 4.5 +-0.2 thick, 15 +-0.3 high; leads in line at 2.54 mm, 0.69 x 0.64 mm; pins from p. 1')
TB_ES6_DUAL = dict(name='ES6 dual (Toshiba)',body_mm=[1.6, 1.2, 0.6],pins=DUAL6,caption=r'Nickname: ES6|TOSHIBA\s+2-2N1D',**_TB,loc='outline ES6: 1.6 +-0.05 x 1.2 +-0.05 x 0.55 +-0.05, 1.6 +-0.05 over the leads; leads at 0.5 pitch, b 0.2 mm; pins from p. 1')
TB_US6_DUAL = dict(name='US6 dual (Toshiba)',body_mm=[2.0, 1.25, 1.0],pins=DUAL6,caption=r'Nickname: US6|TOSHIBA\s+2-2J1C',**_TB,loc='outline US6: 2.0 +-0.2 x 1.25 +-0.1 x 0.9 +-0.1, 2.1 +-0.1 over the leads; leads at 0.65 pitch, b 0.2 mm; pins from p. 1')
TB_UF6_DUAL = dict(name='UF6 dual (Toshiba)',body_mm=[2.0, 1.7, 0.75],pins=DUAL6,caption=r'Nickname: UF6|TOSHIBA\s+2-2T1B',**_TB,loc='outline UF6: 2.0 +-0.1 x 1.7 +-0.1 x 0.7 +-0.05, 2.1 +-0.1 over the leads; leads at 0.65 pitch, b 0.3 mm; pins from p. 1')
TB_UDFN6B = dict(name='UDFN6 (UDFN6B, Toshiba 2-2AA1A)',body_mm=[2.0, 2.0, 0.8],pins={'1':'D','2':'D','3':'G','4':'S','5':'D','6':'D','7':'D (pad)','8':'S (pad)'},caption=r'Nickname: UDFN6B',**_TB,loc='outline 2-2AA1A: 2.0 +-0.1 x 2.0 +-0.1 x 0.75 +-0.05; leads at 0.65 pitch, rows 1.72 apart, 0.275 long; drain pad 0.95 x 1.15 mm beside leads 1, 2, 5 and 6, source pad 0.3 x 0.75 mm between leads 3 and 4. The sheet numbers the leads only, 7 and 8 are given here to the pads; pins from p. 1')
TB_UDFN6_DUAL = dict(name='UDFN6 dual (Toshiba)',body_mm=[2.0, 2.0, 0.8],pins={**DUAL6,'7':'D1 (pad)','8':'D2 (pad)'},caption=r'Nickname: UDFN6',**_TB,loc='outline UDFN6: 2.0 +-0.1 x 2.0 +-0.1 x 0.75 +-0.05; leads at 0.65 pitch, rows 1.72 apart, two drain pads 0.95 apart. The sheet numbers the leads only, 7 and 8 are given here to the pads; pins from p. 1')
TB_TSOP6F_DUAL = dict(name='TSOP6F dual (Toshiba 2-3AC1A)',body_mm=[2.9, 2.2, 0.88],pins=DUAL6,caption=r'Nickname: TSOP6F',**_TB,loc='outline TSOP6F: 2.9 +-0.2 x 2.2 +-0.1, height 0.80 mm, 2.8 +-0.1 over the flat leads; leads at 0.95 pitch, b 0.42 mm; pins from p. 1')
RE_LFPAK = dict(name='LFPAK (SC-100, PTZZ0005DA-A, Renesas)',body_mm=[4.9, 3.95, 1.1],pins={'1':'S','2':'S','3':'S','4':'G','5':'D (tab)'},caption='PTZZ0005DA-A',front='LFPAK',no_lands=NO_LANDS,
    loc='outline LFPAK: body 4.9 (5.3 maximum with the tab side) x 3.95, height 1.1 mm maximum, 6.1 over leads and tab, leads 1.27 apart; the pins are named on p. 1')
RE_HSON = dict(name='HSON-8 (5 x 6 mm, Renesas)',body_mm=[5.4, 5.0, 1.45],pins=S3_G_D4_PAD,caption='8-pin HSON',front='8-pin HSON',no_lands=NO_LANDS,
    loc='outline 8-pin HSON: moulded body 5.4 x 5.0, height 1.45 mm maximum, 6.0 over leads, 5.15 over the wider side, leads 1.27 apart, drain pad 3.18 x 3.8 joined to leads 5 to 8 (unnumbered on the drawing, 9 here)')
RE_D2PAK = dict(name='TO-263 (D2PAK, MP-25ZP, Renesas)',body_mm=[10.0, 9.15, 4.65],pins=G_D_S,caption='Package Dimensions',front='MP-25ZP',no_lands=NO_LANDS,
    loc='outline MP-25ZP: body 10.0 x 9.15, height 4.45 + 0.2 mm, 15.25 over leads and tab, leads 2.54 apart; the pins are named on p. 1')
RE_DPAK = dict(name='TO-252 (DPAK, MP-3ZK, Renesas)',body_mm=[6.5, 6.1, 2.4],pins=G_D_S,caption='Package Dimensions',front='MP-3ZK',no_lands=NO_LANDS,
    loc='outline MP-3ZK: body 6.5 x 6.1, height 2.3 + 0.1 mm, 10.4 over leads and tab, leads 2.3 apart; the pins are named on p. 1')
TS_SOP8_M = dict(name='SOP-8 (Taiwan Semiconductor)',body_mm=[4.85, 3.9, 1.75],pins=S3_G_D4,caption='SOP-8 Mechanical Drawing',front='SOP-8',no_lands=NO_LANDS,
    loc='SOP-8 mechanical drawing: body 4.85 x 3.9, height 1.55 + 0.2 mm, 6.0 over leads, leads 1.27 apart; the pins are named on p. 1')
TS_SOT23_M = {**{k:v for k,v in TS_SOT23.items()},'body_mm':[2.9, 1.5, 1.1],'caption':'SOT-23 Mechanical Drawing','front':'SOT-23',
    'loc':'suggested pad layout: pads 0.80 x 0.90 mm, 0.95 from the middle, rows 2.00 apart. Mechanical drawing: body 2.90 x 1.50, height 1.00 + 0.10 mm; the pins are named on p. 1'}
VI_SOT23_BARE = dict(name='SOT-23 (TO-236, Vishay)',pins=G_S_D,caption='SOT-23',no_lands='The sheet has no package drawing and no land pattern.',loc='pins from the drawing of the case; the sheet has no package drawing, so no body size')
VI_TO220_BARE = dict(name='TO-220AB (Vishay)',pins=G_D_S,caption='TO-220AB',no_lands='The sheet has no package drawing and no hole pattern.',loc='names the case and draws gate, drain and source; the sheet has no package drawing, so no body size')
RE_TO3PFM = dict(name='TO-3PFM (SC-93, PRSS0003ZA-A, Renesas)',body_mm=[15.6, 5.5, 19.9],pins=GDS,caption='TO-3PFM',front='TO-3PFM',no_lands=NO_HOLES,
    loc='outline TO-3PFM: body 15.6 wide, 5.5 thick, 19.9 mm high as printed (+-0.3; so the height is not a maximum), leads 5.45 apart, 21.0 long; insulated case; the pins are named on p. 1')
RE_D2PAK7 = dict(name='TO-263-7 (MP-25ZU, PRSS0008DC-A, Renesas)',body_mm=[10.0, 9.15, 4.65],pins={'1':'G','2':'D','3':'S','4':'S','5':'S','6':'S','7':'S','8':'D (tab)'},caption='Package Dimensions',front='MP-25ZU',no_lands=NO_LANDS,
    loc='outline MP-25ZU: body 10.0 x 9.15, height 4.45 + 0.2 mm, 11.85 over leads and tab, leads 1.27 apart, tab 8.4 x 6.9; the pins are named on p. 1')
TS_DPAK_M = dict(name='TO-252 (DPAK, Taiwan Semiconductor)',body_mm=[6.5, 5.8, 2.5],pins=G_D_S,caption='TO-252 Mechanical Drawing',no_lands=NO_LANDS,
    loc='"TO-252 Mechanical Drawing": body 6.50 +-0.20, 5.8 +-0.50, height 2.30 +-0.20; leads 2.3 apart, 0.85 +-0.20 wide, lead 2 cut short; pins named on p. 1')
CJ_TO220_CB = dict(name='TO-220 (TO-220-3L-CB, JSCJ)',body_mm=[9.975, 4.5, 15.9],pins={'1':'G','2':'D','3':'S'},caption='',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-220-3L-CB (its page has no text layer, read by eye): E 9.80-10.15, A 4.40-4.60, D + D1 15.50-15.90 mm; leads in line at 2.54 mm, b 0.75-0.85 x c 0.45-0.55; pins named on p. 1')
VI_TO220_1 = dict(name='TO-220AB (TO-220-1, Vishay)',body_mm=[10.24, 4.445, 15.85],pins=GDS,caption='TO-220-1',no_lands=NO_HOLES,note='Through-hole.',
    loc='outline TO-220-1: E 9.96-10.52, A 4.24-4.65, D 14.33-15.85 mm; leads in line at 2.54 mm, b 0.69-1.02 x c 0.36-0.61; pins drawn on p. 1')
