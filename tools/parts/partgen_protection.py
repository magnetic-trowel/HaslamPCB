# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records of the parts library (docs/topics/workflow/adding-parts.md) for ESD and surge protectors from the data sheet and the makers' SPICE models.

    python partgen_protection.py CACHE_DIR PART [PART ...] | all [--out records/protection]

CACHE_DIR/<vishay|st|ti|onsemi> holds the makers' sheets, CACHE_DIR/lcsc copies under their LCSC part code with
the address in `<code>.url`. Nothing is downloaded and nothing from the cache is committed.

Table rows are declared per sheet (partgen_fet.declared: every number must be printed on its page); the Vishay
SMAJ and SMBJ tables are read whole. `clamp` lists the table's points of voltage against pulse current; a vector
figure of the same (figvec.py) replaces them in vclamp_vs_ipp and is compared with them. Pins and the network
between them are declared from the sheet's functional diagram.
"""
import argparse
import datetime
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

import figcurves
import figvec
import modelcheck
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import spicediode
from partgen_fet import declared,text
from partgen_vishay_diode import sig

TLP = '100 ns transmission line pulse'
SURGE = '8/20 us pulse'
HBM = 'MIL-STD-883 method 3015 human body model, 8 kV: 5.33 A peak through its 1.5 kohm'
NC = 'not connected'
VT = (25+spicediode.ZERO_C)/spicediode.Q_K


def grid(pins,dx,pitch,w,h):
    """Lands of a two-row package, pins counted counterclockwise from top left, rows left and right."""
    n = len(pins)//2
    return [[p,(-dx if i<n else dx)/2,((i if i<n else 2*n-1-i)-(n-1)/2)*pitch,w,h] for i,p in enumerate(pins)]


def package(name,body,lands,loc,note='Top view, y down, origin at the pattern centre.'):
    return dict(name=name,**({'body_mm':body} if body else {}),**({'lands_mm':[[k,*(round(v,4) for v in r)] for k,*r in lands]} if lands else {}),loc=loc,note=note)


TWO = lambda pitch,w,h:[[1,-pitch/2,0,w,h],[2,pitch/2,0,w,h]]
SIX = lambda x,p,w,h:grid(range(1,7),x,p,w,h)
SOT23 = lambda y,x,w,h:[[1,-y/2,-x/2,w,h],[2,-y/2,x/2,w,h],[3,y/2,0,w,h]]
P = dict(
 SMA=package('SMA (DO-214AC), Vishay outline',[4.5,2.79,2.29],TWO(3.48,1.8,1.68),'p. 5 Mounting pad layout: pad length 1.52 mm MIN, height 1.68 mm MIN, gap 1.88 mm MAX, 5.28 mm REF over both; body maxima',
    'The layout gives only limits: gap 1.88 mm and 5.28 mm over both give 1.70 mm long pads, centres 3.58 mm apart. Pin 1 is the cathode band; bidirectional types have no band.'),
 SMB=package('SMB (DO-214AA), Vishay outline',[4.57,3.94,2.44],TWO(3.87,1.72,2.18),'p. 5 Mounting pad layout: pad length 1.52 mm MIN, height 2.18 mm MIN, gap 2.159 mm MAX, 5.59 mm REF over both; body maxima',
    'The layout gives only limits: gap 2.159 mm and 5.59 mm over both give 1.72 mm long pads. Pin 1 is the cathode band; bidirectional types have no band.'),
 MDD_SMA=package('SMA (DO-214AC), MDD outline',[4.5,2.8,2.45],TWO(3.93,1.52,1.68),'p. 5 Suggested Pad Layout: pads 1.52 x 1.68 mm, centres 3.93 mm apart, 5.45 mm over both; p. 1 outline: body 3.80-4.50 x 2.30-2.80 x 1.85-2.45 mm, maxima',
    'Pin 1 is the cathode band; bidirectional types have no band.'),
 MDD_SMB=package('SMB (DO-214AA), MDD outline',[4.7,3.95,2.45],TWO(4.6,2.4,2.8),'p. 5 Suggested Pad Layout: pads 2.4 x 2.8 mm, centres 4.6 mm apart, 7.0 mm over both; p. 1 outline: body 4.05-4.70 x 3.30-3.95 x 2.00-2.45 mm, maxima',
    'Pin 1 is the cathode band; bidirectional types have no band.'),
 MDD_SMC=package('SMC (DO-214AB), MDD outline',[7.1,6.25,2.65],TWO(7.9,4.1,4.3),'p. 5 Suggested Pad Layout: pads 4.1 x 4.3 mm, centres 7.9 mm apart, 12.0 mm over both; p. 1 outline: body 6.50-7.10 x 5.60-6.25 x 2.00-2.65 mm, maxima',
    'Pin 1 is the cathode band; bidirectional types have no band.'),
 SMA_ST=package('SMA (DO-214AC), ST outline',[4.6,2.9,2.45],TWO(4.03,1.4,1.64),'p. 7 Figure 13 footprint (IPC 7531): pads 1.40 x 1.64 mm, 2.63 mm between them, 5.43 mm over both; Table 4 body E1 3.95-4.60, D 2.25-2.90, A1 1.90-2.45 mm, maxima',
    'Pin 1 is the cathode band; bidirectional types have no band.'),
 SMB_ST=package('SMB (DO-214AA), ST outline',[4.6,3.95,2.45],TWO(4.22,1.62,2.18),'p. 7 Figure 13 footprint (IPC 7531): pads 1.62 x 2.18 mm, 2.60 mm between them, 5.84 mm over both; Table 4 body E1 4.05-4.60, D 3.30-3.95, A1 1.90-2.45 mm, maxima',
    'Pin 1 is the cathode band; bidirectional types have no band.'),
 SOT236_ST=package('SOT23-6L (ST)',[2.9,1.6,1.45],SIX(2.3,.95,1.2,.6),'p. 13 Figure 19: pads 1.20 x 0.60 mm, pitch 0.95, rows 2.30 mm apart; body middles, height maximum'),
 SOT236_ST4=package('SOT23-6L (ST)',[2.9,1.6,1.45],None,'package drawing; the footprint was not taken over'),
 SOT666=package('SOT-666 (ST)',[1.6,1.2,.62],SIX(1.61,.5,.99,.3),'p. 15 Figure 21: pads 0.99 x 0.30 mm, pitch 0.50, 2.60 mm over both rows; body middles, height maximum'),
 QFN2=package('QFN-2L 1.6 x 1.0 (ST)',[1.6,1.0,.55],TWO(1.25,.55,.8),'p. 10 Figure 14: pads 0.55 x 0.80 mm, gap 0.70, 1.80 mm over both; body nominal'),
 DQA=package('USON-10 (DQA0010A)',[2.5,1.0,.55],[[n,(-1 if n<6 else 1)*.4175,((n-1 if n<6 else 10-n)-2)*.5,.565,.4 if n in (3,8) else .2] for n in range(1,11)],
    'example board layout DQA0010A: pads 0.565 x 0.2 mm (3 and 8: 0.4 mm), pitch 0.5, rows 0.835 mm apart; body nominal, height maximum'),
 DPY=package('X1SON-2 (DPY0002A)',[1.0,.6,.45],TWO(.7,.3,.5),'example board layout DPY0002A: pads 0.3 x 0.5 mm, centres 0.7 mm apart; body nominal, height maximum'),
 DYA=package('SOD-523 (DYA0002A)',[1.2,.8,.77],TWO(1.48,.67,.4),'example board layout DYA0002A: pads 0.67 x 0.4 mm, centres 1.48 mm apart; body nominal, height maximum'),
 DRL6=package('SOT-563 (DRL0006A)',[1.6,1.2,.6],SIX(1.48,.5,.67,.3),'example board layout DRL0006A: pads 0.67 x 0.3 mm, pitch 0.5, rows 1.48 mm apart; body nominal, height maximum'),
 DRL5=package('SOT-553 (DRL0005A)',[1.6,1.2,.6],[[1,-.74,-.5,.67,.3],[2,-.74,0,.67,.3],[3,-.74,.5,.67,.3],[4,.74,.5,.67,.3],[5,.74,-.5,.67,.3]],
    'example board layout DRL0005A: pads 0.67 x 0.3 mm, pitch 0.5, rows 1.48 mm apart; body nominal, height maximum'),
 DCK3=package('SC-70-3 (DCK0003A)',[2.0,1.25,1.1],SOT23(2.2,1.3,.95,.4),'example board layout DCK0003A: pads 0.95 x 0.4 mm, rows 2.2 mm apart; body nominal, height maximum'),
 DCK6=package('SC-70-6 (DCK0006A)',[2.0,1.25,1.1],SIX(2.2,.65,.9,.4),'example board layout DCK0006A: pads 0.9 x 0.4 mm, pitch 0.65, rows 2.2 mm apart; body nominal, height maximum'),
 DBV6=package('SOT-23-6 (DBV0006A)',[2.9,1.6,1.45],SIX(2.6,.95,1.1,.6),'example board layout DBV0006A: pads 1.1 x 0.6 mm, pitch 0.95, rows 2.6 mm apart; body nominal, height maximum'),
 DBZ=package('SOT-23-3 (DBZ0003A)',[2.9,1.3,1.12],SOT23(2.1,1.9,1.3,.6),'example board layout DBZ0003A: pads 1.3 x 0.6 mm, 2X 0.95 mm to the centre line, rows 2.1 mm apart; body nominal, height maximum'),
 DRY=package('USON-6 (DRY0006A)',[1.45,1.0,.6],[[1,-.275,-.5,.35,.2],*[[n,(-.3 if n<4 else .3),((n-1 if n<4 else 6-n)-1)*.5,.3,.2] for n in range(2,7)]],
    'example board layout DRY0006A: pads 0.3 x 0.2 mm (pin 1 0.35 mm), pitch 0.5, rows 0.6 mm apart; body nominal, height maximum'),
 DYF=package('SOD-323 (DYF0002A)',[1.7,1.3,1.0],TWO(2.6,.9,.5),'example board layout DYF0002A: pads 0.9 x 0.5 mm, centres 2.6 mm apart; body middles, height maximum'),
 DBV5=package('SOT-23-5 (DBV0005A)',[2.9,1.6,1.45],[[1,-1.3,-.95,1.1,.6],[2,-1.3,0,1.1,.6],[3,-1.3,.95,1.1,.6],[4,1.3,.95,1.1,.6],[5,1.3,-.95,1.1,.6]],
    'example board layout DBV0005A: pads 1.1 x 0.6 mm, pitch 0.95, rows 2.6 mm apart; body nominal, height maximum'),
 DMX=package('X2SON-3 (DMX0003A)',[1.0,.6,.4],[[1,-.15,0,.2,.2],[2,.15,.34,.2,.2],[3,.15,-.34,.2,.2]],'example board layout DMX0003A: pads 0.2 x 0.2 mm, pins 2 and 3 0.68 mm apart, 0.3 mm from the column of pin 1; body nominal, height maximum'),
 DMY=package('X2SON-3 (DMY0003A)',[1.3,.6,.4],[[1,-.125,0,.2,.2],[2,.125,.5,.2,.2],[3,.125,-.5,.2,.2]],'example board layout DMY0003A: pads 0.2 x 0.2 mm, pins 2 and 3 1 mm apart, 0.25 mm from the column of pin 1; body nominal, height maximum'),
 DXA=package('DFN1110-3 (DXA0003A)',[1.1,1.0,.55],[[1,-.45,-.325,.5,.25],[2,-.45,.325,.5,.25],[3,.2,0,.4,.9],[3,.55,0,.3,.25]],
    'example board layout DXA0003A: pads 1 and 2 0.5 x 0.25 mm, 0.65 mm apart; pad 3 0.4 x 0.9 mm with a 0.3 x 0.25 mm tab, here two rectangles; body nominal, height maximum'),
 DRV=package('WSON-6 (DRV0006A)',[2.0,2.0,.8],SIX(1.95,.65,.45,.3)+[[7,0,0,1.,1.6]],'example board layout DRV0006A: pads 0.45 x 0.3 mm, pitch 0.65, rows 1.95 mm apart, thermal pad 1 x 1.6 mm (7); body nominal, height maximum'),
 DRB=package('VSON-8 (DRB0008A)',[3.0,3.0,1.0],grid(range(1,9),2.8,.65,.6,.31)+[[9,0,0,1.5,1.75]],
    'example board layout DRB0008A: pads 0.6 x 0.31 mm, pitch 0.65, rows 2.8 mm apart, thermal pad 1.5 x 1.75 mm (9 here, without number in the drawing; its four 0.23 mm wide fingers are left out); body nominal, height maximum'),
 YZF=package('DSBGA-4 (YZF0004)',[1.116,1.062,.625],[['A1',-.25,-.25,.245,.245],['A2',.25,-.25,.245,.245],['B1',-.25,.25,.245,.245],['B2',.25,.25,.245,.245]],
    'example board layout YZF0004: round pads of 0.245 mm, pitch 0.5; body E 1.032-1.092, D 1.086-1.146 mm, middles, height maximum'),
 LF23P4=package('SOT-23-3 (Littelfuse)',[2.92,1.3,1.12],SOT23(2.29,1.9,.78,.78),'p. 4 "Recommended pad layout": pads 0.78 x 0.78 mm, 0.95 mm to the centre line, rows 2.29 mm apart; body middles, height maximum'),
 MDD23=package('SOT-23 (MDD)',[2.9,1.4,1.4],SOT23(2.,1.9,.9,.8),'p. 4 "Suggested Pad Layout": pads 0.9 x 0.8 mm, 0.95 mm to the centre line, rows 2.0 mm apart; body middles, height maximum'),
 SEM23=package('SOT-23 (Semtech)',[2.9,1.3,1.12],SOT23(2.2,1.9,1.4,1.),'p. 5 "Land Pattern": pads 1.40 x 1.00 mm, 0.95 mm to the centre line, rows 2.20 mm apart, 3.60 mm over both; body nominal, height maximum'),
 SEM26=package('SOT-23-6 (Semtech SOT-23 6L)',[2.9,1.6,1.45],SIX(2.5,.95,1.1,.6),'p. 7 "Land Pattern": pads 1.10 x 0.60 mm, pitch 0.95, rows 2.50 mm apart, 3.60 mm over both; body nominal, height maximum'),
 SLP2510=package('DFN-10 2.5 x 1.0 (Semtech SLP2510P8)',[2.5,1.0,.65],[[n,0,0,1.55,.4] if n in (3,8) else [n,(-1 if n<6 else 1)*.4375,((n-1 if n<6 else 10-n)-2)*.5,.675,.2] for n in range(1,11)],
    'p. 12 "Land Pattern - SLP2510P8": pads 0.675 x 0.20 mm, pitch 0.50, rows 0.875 mm apart, 1.55 mm over both; pins 3 and 8 share one pad of 1.55 x 0.40 mm across both rows, listed here once for each pin; body nominal, height maximum'),
 DIODES26=package('SOT-23-6 (Diodes SOT26)',[3.0,1.6,1.3],SIX(2.4,.95,.8,.55),'p. 4 "Suggested Pad Layout": pads 0.80 x 0.55 mm, pitch 0.95, rows 2.40 mm apart, 3.20 mm over both; body typical, height maximum'),
 SOT457=package('SOT457 (SC-74, TSOP6, Nexperia)',[2.9,1.5,1.1],SIX(2.4,.95,.8,.55),'Reflow soldering footprint SOT457: solder lands 0.8 x 0.55 mm, pitch 0.95, rows 2.4 mm apart; body middles, height maximum'),
 SOT457X=package('SOT457 (SC-74, TSOP6, Nexperia)',[2.9,1.5,1.1],SIX(2.4,.95,.8,.55),'this sheet draws no footprint; the lands are the reflow soldering footprint SOT457 that the maker prints in the IP4220CZ6 sheet (Rev. 5) for the same package: solder lands 0.8 x 0.55 mm, pitch 0.95, rows 2.4 mm apart; body middles, height maximum'),
 SOD523N=package('SOD523 (SC-79, Nexperia)',[1.2,.8,.65],TWO(1.4,.5,.6),'Reflow soldering footprint SOD523: solder lands 0.5 x 0.6 mm, centres 1.4 mm apart; body middles, height maximum'),
 SOD123W=package('SOD123W (Nexperia)',[2.6,1.7,1.1],TWO(2.8,1.2,1.2),'p. 8 Fig. 6 reflow footprint: solder lands 1.2 x 1.2 mm, centres 2.8 mm apart; body middles, height maximum'),
 SOD128=package('SOD128 (Nexperia)',[3.8,2.5,1.1],TWO(4.4,1.4,2.1),'p. 8 reflow footprint: solder lands 1.4 x 2.1 mm, centres 4.4 mm apart; body middles, height maximum'),
 SOT323N=package('SOT323 (SC-70, Nexperia)',[2.0,1.25,1.1],SOT23(1.85,1.3,.55,.6),'p. 9 Fig. 14 reflow footprint: solder lands 0.55 x 0.6 mm, 1.3 mm apart, rows 1.85 mm apart; body middles, height maximum'),
 SOT353N=package('SOT353 (SC-88A, Nexperia)',[2.0,1.25,1.1],[[1,-.9,-.75,.6,.6],[2,-.9,0,.6,.4],[3,-.9,.75,.6,.6],[4,.9,.75,.6,.6],[5,.9,-.75,.6,.6]],
    'p. 13 Fig. 14 reflow footprint: solder lands 0.6 x 0.6 mm (pin 2: 0.6 x 0.4 mm), 2.40 mm over both rows, 1.20 mm between them, 2.10 mm over pins 1 and 3; body middles, height maximum'),
 SOT323ST=package('SOT-323-3 (ST)',[2.0,1.25,1.1],SOT23(2.,1.3,.7,.42),'p. 9 Figure 16 footprint: pads 0.70 x 0.42 mm, 0.65 mm to the centre line, 1.30 mm between the rows, 2.70 mm over both; body typical, height maximum'),
 PGB0402=package('0402 (Littelfuse PGB1)',[.99,.51,.39],TWO(.96,.58,.56),'p. 2 reflow pads 0.58 x 0.56 mm, gap 0.38 mm, 1.55 mm over both; body nominal, height 0.31 + 0.08 mm','The part is symmetrical; pin 1 is either end.'),
 PGB0603=package('0603 (Littelfuse PGB1)',[1.66,.84,.36],TWO(1.78,1.27,.76),'p. 2 reflow pads 1.27 x 0.76 mm, gap 0.51 mm, 3.05 mm over both; body nominal','The part is symmetrical; pin 1 is either end.'),
 DRT=package('SOT-9X3 (DRT)',[1.0,.8,.5],None,'package table; the sheet has no land pattern for DRT'),
 RVZ=package('USON-14 (RVZ)',[3.5,1.35,.55],None,'package table; no land pattern taken over'),
 DPL=package('X2SON-2 (DPL)',[.6,.3,.3],None,'package table; no land pattern taken over'),
 TSOP6=package('TSOP-6 (onsemi CASE 318G)',[3.0,1.5,1.1],SIX(2.25,.95,.95,.6),'case outline 318G "Recommended mounting footprint": pads 0.95 x 0.60 mm, pitch 0.95, 3.20 mm over both rows; body nominal, height maximum'),
 SOD923=package('SOD-923 (onsemi CASE 514AB)',[.8,.6,.4],TWO(.84,.36,.25),'case outline 514AB "Recommended mounting footprint": pads 0.36 x 0.25 mm, 1.20 mm over both; body nominal, height maximum'),
 SOD523=package('SOD-523 (onsemi CASE 502)',[1.3,.9,.7],TWO(1.32,.48,.4),'case outline 502 "Recommended mounting footprint": pads 0.48 x 0.40 mm, 1.80 mm over both; body maxima'),
 SOT563=package('SOT-563 (onsemi CASE 463A)',[1.6,1.2,.6],None,'case outline 463A; the footprint was not taken over'),
 SC88=package('SC-88 (SOT-363, onsemi CASE 419B)',[2.0,1.25,1.1],SIX(1.84,.65,.66,.3),'case outline 419B "Recommended mounting footprint": pads 0.66 x 0.30 mm, pitch 0.65, 2.50 mm over both rows; body nominal, height maximum'),
 SOT23=package('SOT-23-3 (TO-236-3, onsemi CASE 318)',[2.9,1.3,1.0],SOT23(1.95,1.9,.95,.56),'case outline 318 "Recommended mounting footprint": pads 0.95 x 0.56 mm, pitch 0.95, 2.90 mm over both rows; body nominal'),
 UDFN10=package('UDFN-10 2.5 x 1.0 (onsemi CASE 517BB)',[2.5,1.0,.55],[[n,(-1 if n<6 else 1)*.4,((n-1 if n<6 else 10-n)-2)*.5,.5,.45 if n in (3,8) else .25] for n in range(1,11)],
    'case outline 517BB "Recommended soldering footprint": pads 0.50 x 0.25 mm (3 and 8: 0.45 mm), pitch 0.50, 1.30 mm over both rows; body nominal, height maximum'),
 SOT143=package('SOT143B (Nexperia)',[2.9,1.3,1.1],[[1,-1.0,-.75,.6,.9],[2,-1.0,.95,.6,.5],[3,1.0,.95,.6,.5],[4,1.0,-.95,.6,.5]],
    'p. 8 Fig. 7 reflow footprint: lands 0.6 x 0.5 mm (pin 1: 0.6 x 0.9 mm), rows 2 mm apart, pins 1 and 2 in one row and 3 and 4 in the other, 1.9 mm apart, pin 1 centred 0.75 mm from the middle; body middles, height maximum',
    'Origin at the pattern centre, y down, the figure turned a quarter turn so that pins run counterclockwise from the top left. Pin 1 is the wide lead.'),
 SOT886=package('XSON6 (SOT886, Nexperia)',[1.45,1.0,.5],SIX(.675,.5,.325,.27),'p. 9 Fig. 8 reflow footprint: solder lands 0.325 x 0.27 mm, pitch 0.5, rows 0.675 mm apart; body nominal'),
 SOT1176=package('DFN2510A-10 (SOT1176-1, Nexperia)',[2.5,1.0,.5],[[n,(-1 if n<6 else 1)*.3875,((n-1 if n<6 else 10-n)-2)*.5,.475,.2] for n in range(1,11)],
    'p. 11 Fig. 17 reflow footprint (a generic pattern): solder lands 0.475 x 0.2 mm, pitch 0.5, 1.25 mm over both rows; body nominal'),
 LF143=package('SOT-143 (Littelfuse)',[2.92,1.3,1.22],[[1,-1.1,-.75,1.4,1.1],[2,-1.1,.95,1.4,.9],[3,1.1,.95,1.4,.9],[4,1.1,-.95,1.4,.9]],
    'p. 3 "Recommended pad layout": pads 1.40 mm long, 0.80 to 1.00 mm wide (pin 1: 1.00 to 1.20 mm), middles taken, rows 2.20 mm apart, pins 3 and 4 1.90 mm apart, pins 1 and 2 1.70 mm; body middles, height maximum',
    'Origin at the pattern centre, y down, pins counterclockwise from the top left. Pin 1 is the wide lead.'),
 LF23=package('SOT-23-3 (Littelfuse)',[2.92,1.3,1.12],SOT23(2.29,1.9,.78,.78),'p. 5 "Recommended pad layout": pads 0.78 x 0.78 mm, 0.95 mm to the centre line, rows 2.29 mm apart; body middles, height maximum'),
 LF25=package('SOT-23-5 (Littelfuse)',[2.9,1.6,1.45],[[1,-1.295,-.95,.99,.69],[2,-1.295,0,.99,.69],[3,-1.295,.95,.99,.69],[4,1.295,.95,.99,.69],[5,1.295,-.95,.99,.69]],
    'p. 5 "Recommended pad layout": pads 0.99 x 0.69 mm, pitch 0.95, rows 2.59 mm apart; body middles, height maximum'),
 LF26=package('SOT-23-6 (Littelfuse)',[2.9,1.6,1.45],SIX(2.59,.95,.99,.69),'p. 5 "Recommended pad layout": pads 0.99 x 0.69 mm, pitch 0.95, rows 2.59 mm apart; body middles, height maximum'),
 LFC3=package('SC-70-3 (Littelfuse)',[2.05,1.25,1.1],None,'package outline on p. 4; the sheet prints no pad layout for it'),
 LFC5=package('SC-70-5 (Littelfuse)',[2.05,1.25,1.1],None,'package outline on p. 4; the sheet prints no pad layout for it'),
 LFC6=package('SC-70-6 (Littelfuse)',[2.05,1.25,1.1],SIX(1.6,.65,.9,.35),'p. 4 "Recommended pad layout": pads 0.90 x 0.35 mm, pitch 0.65, rows 1.60 mm apart; body middles, height maximum'),
 LFM8=package('MSOP-8 (Littelfuse)',[3.0,3.0,1.17],[[n,(-1 if n<5 else 1)*2.12,((n-1 if n<5 else 8-n)-1.5)*.65,1.04,.38] for n in range(1,9)],
    'p. 6 "Recommended pad layout": pads 1.04 x 0.38 mm, pitch 0.65, rows 4.24 mm apart; body nominal, height maximum'),
 SOT236_DVI=package('SOT-23-6 (SOT23-6L, ST, JEDEC MO178AB)',[3.05,1.75,1.45],SIX(2.3,.95,1.2,.6),'p. 10 Table 3 body D, E and A maxima; Figure 17 footprint: pads 1.20 x 0.60 mm, pitch 0.95, 1.10 mm between the rows, 3.50 mm over both'),
 SOT236_CM=package('SOT-23-6 (onsemi CASE 527AJ)',[3.0,1.8,1.45],SIX(2.45,.95,.85,.56),'case outline 527AJ: body D, E1 and A maxima; "Recommended soldering footprint": pads 0.85 x 0.56 mm, pitch 0.95, 3.30 mm over both rows'),
 DFN5_AOS=package('DFN-5 1.3 x 0.8 x 0.4 mm (AOS)',[1.4,.9,.43],None,'p. 6 package dimensions D, E and A maxima; the land pattern drawing of that page carries no pin numbers, so no lands are taken over'),
 SOT23_NXPDS=package('SOT23 (TO-236AB, Nexperia)',[3.0,1.4,1.1],None,'package outline figure: body maxima of the printed ranges; the reflow footprint was not taken over'),
 LF_SMC=package('SMC (DO-214AB, Littelfuse)',[7.11,6.22,2.62],TWO(6.6,2.4,3.3),'p. 6 Dimensions: pads J and L 2.40 mm MIN long, I 3.30 mm MIN high, gap K 4.20 mm MAX; body B 6.60-7.11, C 5.59-6.22, D 2.06-2.62 mm, maxima',
    'The layout gives only limits: gap 4.20 mm and pads 2.40 mm long give 9.00 mm over both, centres 6.60 mm apart. Pin 1 is the cathode band; bidirectional types have no band.'),
 BORN523=package('SOD-523 (Born Semiconductor)',[1.3,.9,.7],None,'p. 4 outline drawing, maxima of D, E and A; the sheet has no land pattern'),
 JCET23=package('SOT-23 (JCET)',[3.0,1.4,1.15],SOT23(2.02,1.9,.8,.6),'p. 5 "Suggested Pad Layout" (reference only): pads 0.8 x 0.6 mm, 1.9 mm between the two lower pads, 2.02 mm from them to the single pad; p. 5 outline D, E, A maxima'),
 PROTEK23=package('SOT-23 (ProTek JEDEC)',[3.04,1.4,1.11],None,'p. 5 outline dimensions A, B, C maxima; the pad layout of p. 5 gives ranges only and was not taken over'),
 MDD123=package('SOD-123FL (MDD)',[2.75,1.8,1.175],TWO(3.2,1.2,1.2),'p. 4 "Suggested Pad Layout": pads 1.2 x 1.2 mm, 3.2 mm between centres; p. 1 body, middles'),
 BOURNS23=package('SOT-23 (Bourns)',[2.9,1.3,1.03],SOT23(2.,1.9,.85,.85),'p. 2 "Recommended Footprint": pads 0.85 x 0.85 mm, 0.95 mm to the centre line, rows 2.00 mm apart; body middles'),
 UMW23=package('SOT-23 (UMW)',[2.9,1.43,1.4],None,'package outline on p. 5; no land pattern is printed'),
 SOT363=package('SOT363 (SC-88, Nexperia)',[2.0,1.25,1.1],None,'package outline; the reflow footprint was not taken over'),
 SOD323=package('SOD323 (SC-76, Nexperia)',[1.7,1.25,.95],TWO(2.2,.6,.6),'Reflow soldering footprint for SOD323: solder lands 0.6 x 0.6 mm, centres 2.2 mm apart; body nominal'),
 SOD882=package('DFN1006-2 (SOD882, Nexperia)',[1.0,.6,.48],TWO(.7,.4,.7),'p. 9 Fig. 11 reflow footprint: solder lands 0.4 x 0.7 mm, centres 0.7 mm apart; body nominal'),
 SOT23N=package('SOT23 (Nexperia)',[2.9,1.3,1.0],SOT23(2.,1.9,.7,.6),'Reflow soldering footprint for SOT23: solder lands 0.7 x 0.6 mm, 1.9 mm apart, rows 2 mm apart; body nominal'),
 SOT236P=package('SOT-23-6 (ProTek)',[2.9,1.6,1.45],None,'package drawing; the footprint was not taken over'),
)


def one(cathode='1',anode='2',k='K (cathode)',a='A (anode)'):
    return dict(pins={cathode:k,anode:a},elements=[['avalanche',cathode,anode]],lines=[cathode],reference=anode)


def both(a='1',b='2',na='I/O (either way round)',nb='I/O (either way round)'):
    return dict(pins={a:na,b:nb},elements=[['bidirectional',a,b]],lines=[a],reference=b)


def _named(pins,names,count,nc):
    """The pins in order. A pin is called not connected only where the caller read that in the sheet (`nc`).
    `names` may also name pins which are neither lines nor supplies."""
    pins,nc = pins|(names or {}),nc.split()
    if (twice := set(nc)&set(pins)):
        raise ValueError(f'pins {sorted(twice)} are both named and stated as not connected')
    pins = pins|{k:NC for k in nc}
    if (open_ := [str(k) for k in range(1,(count or len(pins))+1) if str(k) not in pins]) or len(pins) != (count or len(pins)):
        raise ValueError(f'pins {open_} of {count} have no name ({len(pins)} named): state each from the sheet, as nc= if it says not connected')
    return dict(sorted(pins.items(),key=lambda q:int(q[0])))


def lines(io,ground,kind='avalanche',count=None,names=None,nc=''):
    """Each line clamps to the ground pins. Pins of one name are joined by the board."""
    io,ground = io.split(),ground.split()
    pins = {k:(names or {}).get(k,f'I/O {n}') for n,k in enumerate(io,1)}|{k:'GND' for k in ground}
    return dict(pins=_named(pins,names,count,nc),elements=[[kind,k,ground[0]] for k in io],lines=io,reference=ground[0])


def rails(io,ground,supply,count=None,names=None,rail='VCC',nc=''):
    """Steering diodes from ground to each line and from each line to the supply pin, one clamp across the supply.
    Several ground or supply pins carry one name and are joined by the board."""
    io,grounds,supplies = io.split(),ground.split(),supply.split()
    ground,supply = grounds[0],supplies[0]
    seen,elements = set(),[]
    pins = {k:(names or {}).get(k,f'I/O {n}') for n,k in enumerate(io,1)}|{k:'GND' for k in grounds}|{k:rail for k in supplies}
    for k in io:
        if pins[k] in seen:             # the second pin of a line is joined to the first inside
            continue
        seen.add(pins[k])
        elements += [['steering',ground,k],['steering',k,supply]]
    first = [k for i,k in enumerate(io) if pins[k] not in [pins[j] for j in io[:i]]]
    return dict(pins=_named(pins,names,count,nc),elements=elements+[['avalanche',supply,ground]],lines=first,reference=ground,supply=supply)


PARTS = {}
VERTICES = 'line vertices read from the PDF vectors, axis from the grid lines, about 1 % of full scale'


def sheet(maker,file,revision,**common):
    """add(mpn, ...) for the parts of one data sheet."""
    def add(mpn,**k):
        PARTS[mpn] = {**common,**k,'maker':maker,'file':file,'revision':revision}
    return add


# Vishay SMAJ and SMBJ: the table is read whole, one record per type and direction
UNI = '5.0 6.0 6.5 8.5 10 12 13 14 15 16 18 20 22 24 26 28 30 33 36 40 48 51 54 58 60 70'.split()
BI = '5.0 6.5 10 12 15 18 20 24 26 28 30 33 36 40 48 58'.split()
VISHAY = dict(SMAJ=dict(file='smaj50a',doc='88390/smaj50a.pdf',revision='SMAJ5.0A thru SMAJ188CA, Document Number 88390, 09-Jan-2024',package='SMA',tail='-E3/61',watts='400',pd='3.3',ifsm='40',ja='120',jl='30'),
    SMBJ=dict(file='smbj',doc='88392/smbj.pdf',revision='SMBJ5.0A thru SMBJ188A, Document Number 88392, 09-Jan-2024',package='SMB',tail='-E3/52',watts='600',pd='5.0',ifsm='100',ja='100',jl='20'))
for _s,_v in VISHAY.items():
    for _n in UNI:
        PARTS[f"{_s}{_n}A{_v['tail']}"] = dict(series=_s,type=f'{_s}{_n}A',two=False,maker='Vishay',**{k:_v[k] for k in ('file','revision')})
    for _n in BI:
        PARTS[f"{_s}{_n}CA{_v['tail']}"] = dict(series=_s,type=f'{_s}{_n}A',two=True,maker='Vishay',**{k:_v[k] for k in ('file','revision')})

# ST SMAJ and SMBJ Transil: the table is read whole, one record per type and direction
ST_TVS = dict(
    SMAJ=dict(file='C132947',revision='SMAJ, Doc ID 5544 Rev 12, July 2010',watts=400,jl=30,ja=120,package='SMA_ST',case='SMA',
        types='5.0 6.0 6.5 8.5 10 12 13 15 18 20 22 24 26 28 30 33 40 43 48 58 70 85 100 130 154 170 188'),
    SMBJ=dict(file='C133668',revision='SMBJ, Doc ID 5616 Rev 10, October 2010',watts=600,jl=20,ja=100,package='SMB_ST',case='SMB',
        types='5.0 6.0 6.5 8.5 10 12 13 15 16 18 20 22 24 26 28 30 33 36 40 48 58 70 85 100 130 154 170 188'))
ST_DRAWN = '5.0 12 24 40 85 188'.split()        # the types drawn in Figures 5 to 7, from the top curve down
for _s,_v in ST_TVS.items():
    for _n in _v['types'].split():
        for _d,_two in (('A',False),('CA',True)):
            PARTS[f'{_s}{_n}{_d}-TR'] = dict(series='ST'+_s,type=f'{_s}{_n}',two=_two,maker='ST',lcsc=True,file=_v['file'],revision=_v['revision'])

# MDD SMAJ, SMBJ and SMCJ: Electrical Characteristics table (pages 2 and 3), one record per type and direction
MDD_TVS = dict(
    SMAJ=dict(file='C113966',revision='SMAJ5.0(C)A THRU SMAJ440(C)A, Rev:2025A6',watts=400,pd=3.3,ifsm=40,jl=30,ja=120,package='MDD_SMA',case='SMA',esd=True),
    SMBJ=dict(file='C123819',revision='SMBJ5.0(C)A THRU SMBJ440(C)A, Rev:2025A7',watts=600,pd=5.0,ifsm=100,jl=20,ja=100,package='MDD_SMB',case='SMB'),
    SMCJ=dict(file='C2994047',revision='SMCJ5.0(C)A THRU SMCJ440(C)A, Rev:2025A6',watts=1500,pd=6.5,ifsm=200,jl=15,ja=75,package='MDD_SMC',case='SMC'))
# Figure 4 of page 3, typical capacitance over the breakdown voltage, log-log: (x of 1 V, points per decade, y of the top decade,
# points per decade, its exponent), then the line for one way at 0 V, both ways at 0 V, and the two dashed ones at VR
# (which cross, so that it cannot be told which is which): ends in page points, y down. The PDF's axis has no usable grid text.
MDD_CJ = dict(
    SMAJ=((341.45,45.45,625.5,29.45,4),(374.6,643.1,463.9,695.1),(374.6,647.6,463.9,705.1),(374.6,649.8,463.9,727.7),(374.6,652.0,463.9,724.5)),
    SMBJ=((347.4,46.05,616.9,29.83,4),(381.1,629.3,471.6,680.7),(381.1,635.4,470.6,689.9),(381.1,636.6,470.4,711.4),(381.1,638.0,469.5,707.5)),
    SMCJ=((340.95,45.65,625.4,22.86,5),(371.0,647.1,458.7,687.1),(371.0,652.2,459.0,693.5),(371.1,656.1,458.2,709.3),(371.0,654.3,457.5,710.0)))
MDD_TYPES = '5.0 6.0 6.5 7.0 7.5 8.0 8.5 9.0 10 11 12 13 14 15 16 17 18 20 22 24 26 28 30 33 36 40 43 45 48 51 54 58 60 64 70 75 78 85 90 100'.split()
for _s,_v in MDD_TVS.items():
    for _n in MDD_TYPES:
        for _d,_two in (('A',False),('CA',True)):
            PARTS[f'{_s}{_n}{_d}'] = dict(series='MDD'+_s,type=f'{_s}{_n}',two=_two,maker='MDD (Microdiode)',lcsc=True,file=_v['file'],revision=_v['revision'])

# ST
_st = sheet('ST','usblc6-2','DS4260 - Rev 7',what='two-line USB 2.0 ESD protector with supply clamp',rows='''vrwm_V|2|//5.25|1|leakage test voltage, VBUS or I/O to GND
vbr_V|2|6//|1|VBUS to GND, 1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/10/150|1e-3|5.25 V
vf_V|2|//1.1|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|/2.5/3.5|1|I/O to GND, 1.65 V
cj_at_V|2|/1.65/|1|
cj_line_line_pF|2|/1.2/1.7|1|I/O to I/O, 1.65 V
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-40//150|1|operating junction temperature''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12'),(5,'17')],
    cj=(3,1,0,'I/O to GND, 1 MHz, 30 mV rms, typical'),cll=(3,1,1,'I/O to I/O, 1 MHz, 30 mV rms, typical'),
    model=dict(page=11,low=dict(bv=50,cjo=.9,rs=.2,m=.3333,vj=.6),high=dict(bv=50,cjo=2.0,rs=.52,m=.3333,vj=.6),zener=dict(bv=7.3,cjo=40,rs=.84,m=.3333,vj=.6),r_io=.110,r_gnd=.060,l_io=.75,l_gnd=.55),
    gaps=dict(ipp_A='No surge current rating: clamping is specified up to 5 A (8/20 us).',ppk_W='No pulse power rating in the tables.',rdyn_ohm='The text assumes 0.5 ohm for each of the two diodes in its calculation example; not specified.'),
    notes=['Pins 1 and 6 are one line and pins 3 and 4 the other: route the data lines through the package.'])
_two = rails('1 6 3 4','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'},rail='VBUS')
_st('USBLC6-2SC6',package='SOT236_ST',net=_two)
_st('USBLC6-2P6',package='SOT666',net=_two)
sheet('ST','usblc6-4','DocID11068 Rev 7',what='four-line USB 2.0 ESD protector with supply clamp',rows='''vrwm_V|2|//5.25|1|leakage test voltage, VBUS or I/O to GND
vbr_V|2|6//10|1|VBUS to GND, 1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/10/150|1e-3|5.25 V
vf_V|2|//0.86|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|/3/4|1|I/O to GND, 1.65 V
cj_at_V|2|/1.65/|1|
cj_line_line_pF|2|/1.85/2.7|1|I/O to I/O, 1.65 V
ppk_W|1|/130/|1|8/20 us, typical
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-40//125|1|operating junction temperature''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12'),(5,'17')],
    cj=(3,0,0,'I/O to GND, 1 MHz, 30 mV rms, supply open, typical'),cll=(3,0,1,'I/O to I/O, 1 MHz, 30 mV rms, typical'),
    model=dict(page=9,low=dict(bv=50,cjo=2.4,rs=.38,m=.3333,vj=.6,**{'is':55.2e-12,'n':1.62,'ikf':.038,'isr':100e-12}),high=dict(bv=50,cjo=2.4,rs=.63,m=.3333,vj=.6,**{'is':2.27e-15,'n':1.13,'ikf':.018,'isr':100e-12}),
        zener=dict(bv=7.3,cjo=20,rs=.42,m=.3333,vj=.6,**{'is':3.21e-12,'n':1.24,'ikf':2.42,'isr':100e-12}),r_io=.100,r_gnd=.050,l_io=.71,l_gnd=.43),
    gaps=dict(ipp_A='No surge current rating: clamping is specified up to 5 A (8/20 us).',rdyn_ohm='The text assumes 0.5 ohm for the steering diode in its calculation example; not specified.'))('USBLC6-4SC6',package='SOT236_ST4',net=rails('1 3 4 6','2','5',rail='VBUS'))
_esda = sheet('ST','esda25p35-1u1m','DS14419 - Rev 4',package='QFN2',net=one(),what='{vrm} V {ipp} A unidirectional TVS diode',rows='''vrwm_V|{p}|//{vrm}|1|
vbr_V|{p}|{lo}/{typ}/{hi}|1|1 mA
vbr_at_mA|{p}|/1/|1|
ir_uA|{p}|{ir}|1e-3|{vrm} V
vf_V|{p}|/0.75/|1|10 mA
vf_at_A|{p}|/10/|1e-3|
ipp_A|2|//{ipp}|1|8/20 us
rdyn_ohm|{p}|/{rd}/|1|8/20 us
cj_pF|{p}|/{c}/|1|0 V, 1 MHz
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|operating junction temperature''',clampline='{p}',
    gaps=dict(ppk_W='Given for the series only, 700 to 1400 W (8/20 us); Figures 2 and 3 show each type.',cj_vs_vr='The sheet has no capacitance figure.'))
for _m,_p,_vrm,_lo,_t,_h,_ir,_ipp,_rd,_c,_vt,_vm in (('7P60',3,'5.0','6.4','6.8','7.2','//200','60','0.06','450','10.2','11.6'),('7P120',3,'5.5','6.4','6.8','7.2','//1.5e3','120','0.035','800','11.0','11.5'),
        ('8P80',4,'6.3','6.9','7.3','8.0','//1.0e3','80','0.06','480','11.8','13.2'),('15P60',5,'13.2','13.6','14.3','15.3','/1.0/50','57','0.1','335','20.8','22.7'),
        ('20P50',6,'18.0','18.5','19.5','20.5','/1.0/50','40','0.2','240','27.5','31.0'),('25P35',6,'22.0','23.3','24.6','25.8','//200','35','0.45','195','39.0','41.0')):
    _esda(f'ESDA{_m}-1U1M',col=dict(p=_p,vrm=_vrm,lo=_lo,typ=_t,hi=_h,ir=_ir.replace('e3',''),ipp=_ipp,rd=_rd,c=_c),milli=_ir.endswith('e3'),
        clamp=[_p,SURGE+', typical; the first point is VBR at 1 mA','typ',(float(_ipp),_vt)],limit=(_ipp,_vm))

# TI
E05 = '''vrwm_V|7|//5.5|1|leakage below 10 uA
vbr_V|7|6.5//8.5|1|1 mA
vbr_at_mA|7|/1/|1|
ir_uA|7|/0.01/10|1e-3|2.5 V
rdyn_ohm|7|/0.8/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|7|/{neg}/|1|GND to I/O, TLP between 10 and 20 A
theta_ja_K_W|7|/{ja}/|1|
cj_pF|7|/{c}/|1|I/O to GND, 2.5 V, 1 MHz
cj_at_V|7|/2.5/|1|
esd_contact_kV|6|{esd}//|1e-3|IEC 61000-4-2 contact discharge
ipp_A|6|//{ipp}|1|8/20 us
ppk_W|6|//{ppk}|1|8/20 us'''
_no = dict(cj_vs_vr='The sheet has no figure of capacitance against voltage; the table gives one bias.',tj_max_C='Only the ambient temperature range is given (-40 to 125 C).')
_e05 = sheet('TI','tpd4e05u06','SLVSBO7O, December 2012, revised August 2024',rows=E05,clamp=[7,TLP+', I/O to GND, typical','typ',(1,'10'),(5,'14')],negative=[7,TLP+', GND to I/O, typical','typ',(1,'3'),(5,'7')],
    tlp=(9,3,TLP+', I/O to GND, typical'),tln=(9,4,TLP+', GND to I/O, typical'),gaps=_no)
_e05('TPD4E05U06DQAR',package='DQA',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),what='four-line 0.5 pF ESD protector',col=dict(neg='0.8',ja='327',c='0.5',esd='12000',ipp='2.5',ppk='40'))
_e05('TPD1E05U06DPYR',package='DPY',net=one(k='I/O',a='GND'),what='one-line 0.42 pF ESD protector in 0402',col=dict(neg='0.8',ja='697.3',c='0.42',esd='12000',ipp='2.5',ppk='40'))
_e05('TPD1E05U06DYAR',package='DYA',net=one(k='I/O',a='GND'),what='one-line 0.42 pF ESD protector in SOD-523',col=dict(neg='0.7',ja='772.1',c='0.42',esd='12000',ipp='2.5',ppk='40'))
_e05('TPD6E05U06RVZR',package='RVZ',net=lines('14 13 12 11 9 8','5 10',count=14,nc='1 2 3 4 6 7'),what='six-line 0.47 pF ESD protector',col=dict(neg='0.8',ja='197.9',c='0.47',esd='12000',ipp='2.5',ppk='40'))
sheet('TI','tpd4e02b04','SLVSD85B, November 2015, revised July 2016',what='four-line 0.25 pF bidirectional ESD protector for 10 Gb/s lines',rows='''vrwm_V|5|//3.6|1|either polarity, leakage below 10 nA
vbr_V|5|5.5/6.4/7.5|1|1 mA, before the snapback, either polarity
vbr_at_mA|5|/1/|1|
vhold_V|5|/5.8/|1|1 mA, after the snapback
ir_uA|5|//10|1e-3|2.5 V
rdyn_ohm|5|/0.47/|1|either polarity
cj_pF|5|/0.25/0.33|1|0 V, 1 MHz, I/O to GND
cj_line_line_pF|5|/0.13/|1|0 V, 1 MHz
theta_ja_K_W|4|/348.7/|1|
ipp_A|4|//2|1|8/20 us
ppk_W|4|//17|1|8/20 us
esd_contact_kV|4|12000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'6.6'),(5,'8.8')],tlp=(6,0,TLP+', I/O to GND, typical'),
    cj=(6,5,0,'I/O to GND, typical'),gaps=dict(tj_max_C=_no['tj_max_C']),notes=['The line snaps back from VBR to about VHOLD once it triggers: do not put it on a line held above 5.8 V.'])('TPD4E02B04DQAR',package='DQA',net=lines('1 2 4 5','3 8','bidirectional',count=10,nc='6 7 9 10'))
_b04 = sheet('TI','tpd1e0b04','SLVSDG9C, March 2016, revised June 2025',rows='''vrwm_V|5|//3.6|1|either polarity, leakage below 10 nA
vbr_V|5|/6.7/|1|the highest voltage before the snapback, either polarity
vhold_V|5|5/5.7/6.5|1|1 mA, after the snapback
ir_uA|5|//10|1e-3|2.5 V
rdyn_ohm|5|/1/|1|either polarity
cj_pF|5|/{c}/{cm}|1|0 V, 1 MHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//1.7|1|8/20 us
ppk_W|4|//15|1|8/20 us
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'7.2'),(5,'10.1'),(16,'19')],net=both(na='I/O',nb='GND'),
    gaps=dict(tj_max_C=_no['tj_max_C'],vbr_at_mA='VBR is defined as the voltage before the snapback, without a current.'),
    notes=['The part snaps back from VBR to VHOLD once it triggers: do not put it on a line held above 5 V.'])
_b04('TPD1E0B04DPYR',package='DPY',what='one-line 0.15 pF bidirectional ESD protector in 0402',col=dict(c='0.15',cm='0.18',ja='442.6'),
    cj=(7,1,((0.,.145),(1.,.143),(2.,.145),(3.,.146),(3.59,.15)),'I/O to GND, 25 C, typical, Figure 5-7',1.,VERTICES))
_b04('TPD1E0B04DPLR',package='DPL',what='one-line 0.13 pF bidirectional ESD protector in 0201',col=dict(c='0.13',cm='0.15',ja='582'),
    cj=(6,6,((0.,.13),(1.,.137),(2.,.14),(3.,.143),(3.59,.147)),'I/O to GND, 25 C, typical, Figure 5-6',1.,VERTICES))
_u30 = sheet('TI','tpd4eusb30','SLVSAC2G, August 2010, revised June 2021',rows='''vrwm_V|5|//{vrm}|1|
vbr_V|5|{vbr}//|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/0.01/0.1|1|2.5 V
vf_V|5|0.6/0.8/0.95|1|8 mA
vf_at_A|5|/8/|1e-3|
rdyn_ohm|5|/0.6/|1|1 A
cj_pF|5|/{c}/|1|I/O to GND, 2.5 V, 100 kHz
cj_at_V|5|/2.5/|1|
cj_line_line_pF|5|/0.05/|1|2.5 V, 100 kHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//5|1|8/20 us
ppk_W|4|//45|1|8/20 us
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,'pulse shape not stated, maximum','max',(1,'8')],gaps=dict(tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))
_u30('TPD4EUSB30DQAR',package='DQA',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),what='four-line 0.8 pF USB 3.0 ESD protector',cj=(6,1,0,'I/O to GND, DQA package, typical',1e12),col=dict(vrm='5.5',vbr='7',c='0.8',ja='162.2'))
_u30('TPD2EUSB30DRTR',package='DRT',net=lines('1 2','3'),what='two-line 0.7 pF USB 3.0 ESD protector',cj=(6,1,1,'I/O to GND, DRT package, typical',1e12),tlp=(6,4,TLP+', I/O to GND, typical',((1,7.2),(2,7.52),(5,8.79),(8,9.97),(10,10.97))),col=dict(vrm='5.5',vbr='7',c='0.7',ja='610.2'))
_u30('TPD2EUSB30ADRTR',package='DRT',net=lines('1 2','3'),what='two-line 0.7 pF USB 3.0 ESD protector for 3.6 V lines',cj=(6,1,1,'I/O to GND, DRT package, typical',1e12),col=dict(vrm='3.6',vbr='4.5',c='0.7',ja='610.2'))
_e009 = sheet('TI','tpd2e009','SLVS953B, June 2009, revised August 2015',net=lines('1 2','3'),rows='''vrwm_V|4|//5.5|1|
vbr_V|4|7//|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/0.01/0.1|1|2.5 V
vf_V|4|0.6/0.8/0.95|1|8 mA
vf_at_A|4|/8/|1e-3|
rdyn_ohm|4|/1/|1|1 A
cj_pF|4|/{c}/|1|I/O to GND, 2.5 V, 10 MHz
cj_at_V|4|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
ipp_A|3|//5|1|8/20 us
ppk_W|3|//45|1|8/20 us
esd_contact_kV|3|8000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[4,'pulse shape not stated, maximum','max',(1,'8')],tlp=(5,3,TLP+', I/O to GND, typical',((1,7.2),(2,7.52),(5,8.79),(8,9.97),(10,10.93))),gaps=dict(tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))
_e009('TPD2E009DRTR',package='DRT',what='two-line 0.7 pF ESD protector',col=dict(c='0.7',ja='610'),
    cj=(5,0,((0,0.72),(0.5,0.713),(1,0.697),(1.5,0.689),(2,0.698),(2.5,0.698),(3,0.689),(3.5,0.698),(4,0.703),(4.5,0.721),(5,0.779)),'I/O to GND, 25 C, typical, Figure 1, curve DRT',1.,VERTICES))
_e009('TPD2E009DBZR',package='DBZ',what='two-line 0.9 pF ESD protector in SOT-23',col=dict(c='0.9',ja='461.8'),
    cj=(5,0,((0,0.869),(0.5,0.85),(1,0.84),(1.5,0.84),(2,0.83),(2.5,0.82),(3,0.83),(3.5,0.84),(4,0.86),(4.5,0.87),(5,0.919)),'I/O to GND, 25 C, typical, Figure 1, curve DBZ',1.,VERTICES))
_2u06 = sheet('TI','tpd2e2u06','SLLSEG9C, June 2013, revised December 2019',rows='''vrwm_V|4|//5.5|1|leakage below 10 uA
vbr_V|5|6.5//8.5|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|2.5 V
rdyn_ohm|4|/{r}/|1|I/O to GND, TLP between 20 and 30 A
rdyn_negative_ohm|4|/{rn}/|1|GND to I/O, TLP between 20 and 30 A
cj_pF|4|/1.5/1.9|1|2.5 V, 1 MHz
cj_at_V|4|/2.5/|1|
cj_line_line_pF|4|/0.02/0.03|1|2.5 V, 1 MHz
theta_ja_K_W|4|/{ja}/|1|
ipp_A|3|//5.5|1|8/20 us, 25 C
ppk_W|3|//{w}|1|8/20 us, 25 C
esd_contact_kV|1|25//|1|IEC 61000-4-2 contact discharge''',clamp=[4,TLP+', I/O to GND, typical','typ',(1,'9.7'),(5,'12.4')],negative=[4,TLP+', GND to I/O, typical','typ',(1,'1.9'),(5,'4')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),cj=(7,0,0,'I/O to GND, typical'),gaps=dict(tj_max_C=_no['tj_max_C']))
_2u06('TPD2E2U06DCKR',package='DCK3',net=lines('1 2','3'),what='two-line 1.5 pF ESD protector in SC-70',col=dict(r='0.6',rn='0.4',ja='308.3',w='75'))
_2u06('TPD2E2U06DRLR',package='DRL5',net=lines('3 5','4',count=5,nc='1 2'),what='two-line 1.5 pF ESD protector in SOT-553',col=dict(r='0.5',rn='0.25',ja='286.8',w='85'))
_1u06 = sheet('TI','tpd4e1u06','SLVSBQ9E, December 2012, revised October 2026',net=lines('1 6 4 3','2',count=6,nc='5'),rows='''vrwm_V|5|//5.5|1|10 uA
vbr_V|5|6.5//8.5|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|2.5 V
rdyn_ohm|5|/1.0/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.6/|1|GND to I/O, TLP between 10 and 20 A
cj_pF|5|/0.8/1|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//3|1|8/20 us
ppk_W|4|//45|1|8/20 us
esd_contact_kV|4|15000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,SURGE+', I/O to GND, {slot}','{slot}',(1,'11'),(3,'15')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),cj=(7,0,0,'I/O to GND, typical'),gaps=dict(tj_max_C=_no['tj_max_C']))
_1u06('TPD4E1U06DBVR',package='DBV6',what='four-line 0.8 pF ESD protector in SOT-23-6',col=dict(ja='224.3'))
_1u06('TPD4E1U06DCKR',package='DCK6',what='four-line 0.8 pF ESD protector in SC-70-6',col=dict(ja='274.3'))
_b06 = sheet('TI','tpd1e10b06','SLLSEB1G, February 2012, revised August 2024',net=both(),rows='''vrwm_V|5|//5.5|1|either polarity
vbr_V|5|6//|1|1 mA, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|5|//100|1e-3|5 V
rdyn_ohm|5|/0.32/|1|pin 1 to pin 2, TLP between 10 and 20 A
rdyn_negative_ohm|5|/0.38/|1|pin 2 to pin 1, TLP between 10 and 20 A
cj_pF|5|/12/|1|2.5 V, 1 MHz
cj_at_V|5|/2.5/|1|
theta_ja_K_W|4|/{ja}/|1|
ipp_A|4|//6|1|8/20 us, 25 C
ppk_W|4|//90|1|8/20 us, 25 C
esd_contact_kV|4|30000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,SURGE+', pin 1 to pin 2, maximum','max',(1,'10'),(5,'14')],gaps=dict(tj_max_C=_no['tj_max_C']),
    cj=(7,1,((0,16.4),(0.5,15),(1,14.1),(1.5,13.3),(2,12.8),(2.5,12.3),(3,12),(3.5,11.6),(4,11.4),(4.5,11.1),(5,10.9)),'pin 1 to pin 2, typical, Figure 5-8',1.,'read by eye from the picture in the PDF, about 1 % of full scale'))
_b06('TPD1E10B06DPYR',package='DPY',what='one-line 12 pF bidirectional ESD protector in 0402',col=dict(ja='615.5'))
_b06('TPD1E10B06DYAR',package='DYA',what='one-line 12 pF bidirectional ESD protector in SOD-523',col=dict(ja='730.8'))
E001 = '''vrwm_V|5|//5.5|1|highest supply voltage; a line must stay between GND and VCC
vf_V|5|0.65//0.95|1|10 mA
vf_at_A|5|/10/|1e-3|
vbr_V|5|11//|1|10 mA, VCC to GND
vbr_at_mA|5|/10/|1|
ir_uA|5|//1|1e-3|line at GND or VCC
cj_pF|5|/1.5/|1|VCC 5 V, line at VCC/2, 10 MHz
cj_at_V|5|/{vcc}/|.5|half of VCC 5 V
tj_max_C|4|//150|1|
theta_ja_K_W|{t}|/{ja}/|1|
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge'''
_why = 'The maker specifies the clamp as VCC + 25 V at 10 A (HBM), VCC + 60 V at 24 A and VCC + 100 V at 45 A: steering diodes into an external supply, not a clamp between line and ground.'
_d001 = dict(rdyn_ohm='Not in the table.')
E001_CJ = ((0.,1.66),(1.,1.53),(2.,1.49),(2.5,1.49),(3.,1.5),(4.,1.56),(5.,1.73))      # the same curve in all three sheets
E001_AXIS = '; the voltage axis is unequal: 0, 1, 2, 2.5, 3, 4 and 5 V are printed at equal distances, and the points are the vertices of the line at these labels'
sheet('TI','tpd2e001','SLLS684I, July 2006, revised March 2016',what='two-line 1.5 pF ESD protector with supply clamp',cj=(5,0,E001_CJ,'I/O to GND, VCC 5 V, typical, Figure 1'+E001_AXIS,1.,VERTICES),rows=E001,tlp=(5,1,TLP+', I/O to GND, DRS package, VCC open, typical'),tln=(5,2,TLP+', GND to I/O, DRS package, typical'),
    gaps=_d001|dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.'),notes=[_why])('TPD2E001DRLR',package='DRL5',net=rails('3 5','4','1',count=5,nc='2'),col=dict(vcc='5',t=4,ja='257.6'))
sheet('TI','tpd3e001','SLLS683F, July 2006, revised October 2015',what='three-line 1.5 pF ESD protector with supply clamp',cj=(5,0,E001_CJ,'I/O to GND, VCC 5 V, typical, Figure 1'+E001_AXIS,1.,VERTICES),rows=E001+'''
rdyn_ohm|5|/1.2/|1|1 A, I/O to GND
ipp_A|4|//5.5|1|8/20 us; the sheet prints the symbol of power beside it
ppk_W|4|//90|1|8/20 us''',gaps=_d001|dict(vclamp_V=_why,vclamp_at_A=_why,vclamp_vs_ipp='No figure or table of the clamping voltage from line to ground.'),notes=[_why])('TPD3E001DRLR',package='DRL5',net=rails('1 2 4','3','5'),col=dict(vcc='5',t=4,ja='266.3'))
_4e001 = sheet('TI','tpd4e001','SLLS682P, July 2006, revised January 2025',what='four-line 1.5 pF ESD protector with supply clamp',cj=(6,0,E001_CJ,'I/O to GND, VCC 5 V, typical, Figure 5-1'+E001_AXIS,1.,VERTICES),rows=E001+'''
ipp_A|4|//5.5|1|8/20 us, I/O pins
ppk_W|4|//100|1|8/20 us, I/O pins''',clamp=[5,SURGE+', I/O to GND, typical; the first point is the minimum VBR at 10 mA plus a diode drop','typ',(5,'17')],start=('0.65',),gaps=_d001,notes=[_why])
_4e001('TPD4E001DRLR',package='DRL6',net=rails('1 2 4 5','3','6'),col=dict(vcc='5',t=5,ja='226.4'))
_4e001('TPD4E001DBVR',package='DBV6',net=rails('1 3 4 6','2','5'),col=dict(vcc='5',t=5,ja='259.7'))
_4e001('TPD4E001DCKR',package='DCK6',net=rails('1 3 4 6','2','5'),col=dict(vcc='5',t=5,ja='251.1'))
sheet('TI','tpd4e004','SLVS729C, February 2008, revised July 2023',what='four-line 1.6 pF ESD protector with supply clamp',cj=(6,4,((1.,1.67),(1.5,1.61),(2.,1.59),(3.,1.59),(4.,1.59),(4.5,1.64),(5.,1.69)),'I/O to GND, VCC 5 V, typical, Figure 6-4',1.,VERTICES),rows='''vrwm_V|5|//5.5|1|highest supply voltage; a line must stay between GND and VCC
vf_V|5|/0.8/|1|1 mA
vf_at_A|5|/1/|1e-3|
vbr_V|5|6//8|1|10 uA
vbr_at_mA|5|/10/|1e-3|
ir_uA|5|/1/|1e-3|either sign, VCC 5 V
cj_pF|5|/1.6/2|1|VCC 5 V, line at VCC/2, 10 MHz
cj_at_V|5|/{vcc}/|.5|half of VCC 5 V
tj_max_C|4|//150|1|
theta_ja_K_W|4|/414.8/|1|
esd_contact_kV|4|8000//|1e-3|IEC 61000-4-2 contact discharge''',gaps=_d001|dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.',vclamp_V='The sheet gives no clamping voltage.',vclamp_at_A='The sheet gives no clamping voltage.',vclamp_vs_ipp='The sheet gives no clamping voltage.'))('TPD4E004DRYR',package='DRY',net=rails('1 2 4 5','3','6'),col=dict(vcc='5'))

# TI, second round: single lines and arrays of the ESD, ESDS, TSD and TVS families
def _drawn(where,figure,table,read,off=.3):
    """The clamping table and an embedded picture of the same pulse that give different voltages."""
    return [dict(kind='figure',keys=['vclamp_V','vclamp_vs_ipp'],says=f'The table ({where}) gives {table} for the 100 ns transmission line pulse, the curve of the same pulse ({figure}, a picture, read by eye to about {off} V) {read}. The sheet does not say why.',
        used='vclamp_V and vclamp_vs_ipp hold the table, the higher voltages.')]
def ti_gaps(lo=-40,hi=125,**k):
    return dict(tj_max_C=f'Only the ambient temperature range is given ({lo} to {hi} C).',**k)
hold = lambda v,name='VBR':f'The part snaps back from {name} to about {v} V once it triggers: do not put it on a line held above {v} V.'
_3 = '''vrwm_V|5|//3.6|1|{vr}
vbr_V|5|{lo}/{t}/{hi}|1|1 mA, before the snapback{e}
vbr_at_mA|5|/1/|1|
vhold_V|5|/{h}/|1|1 mA, after the snapback{e}
'''
_sh = '''ipp_A|4|//{ipp}|1|8/20 us, 25 C
ppk_W|4|//{w}|1|8/20 us, 25 C
theta_ja_K_W|{tp}|/{ja}/|1|
esd_contact_kV|4|{esd}000//|1e-3|IEC 61000-4-2 contact discharge'''
_321 = _3+'''ir_uA|5|/0.1/10|1e-3|3.6 V
vf_V|5|/0.8/|1|1 mA
vf_at_A|5|/1/|1e-3|
rdyn_ohm|5|/{r}/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|5|/{rn}/|1|GND to I/O, TLP between 10 and 20 A
vclamp_8_20us_V|5|/{vs}/|1|6 A, 8/20 us, I/O to GND
cj_pF|5|/{c}/{cm}|1|0 V, 1 MHz
'''+_sh
_c = dict(vr='leakage below 50 nA',lo='4.5',t='',hi='7.5',e='',h='5.1',tp=4,esd='30')
_g = ti_gaps
_321a = sheet('TI','esd321','SLVSEN8C, July 2018, revised June 2025',rows=_321,clamp=[5,TLP+', I/O to GND, typical','typ',(16,'6.8')],negative=[5,TLP+', GND to I/O, typical','typ',(.001,'0.8'),(16,'4.7')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),cj=(7,1,0,'I/O to GND, 25 C, typical'),gaps=_g(),notes=[hold('5.1')],family='TI ESD321, snapback ESD protection diode')
_321a('ESD321DPYR',package='DPY',net=one(k='I/O',a='GND'),what='one-line 0.9 pF ESD protector in 0402',col=dict(_c,r='0.13',rn='0.2',vs='6.3',c='0.9',cm='1.1',ipp='6',w='40',ja='437.8'))
_321a('ESD321DYAR',package='DYA',net=one('2','1',k='I/O',a='GND'),what='one-line 0.9 pF ESD protector in SOD-523',col=dict(_c,r='0.13',rn='0.2',vs='6.3',c='0.9',cm='1.1',ipp='6',w='40',ja='774.7'))
sheet('TI','esd351','SLVSEO3, July 2018',rows=_321,clamp=[5,TLP+', I/O to GND, typical','typ',(16,'6.5')],negative=[5,TLP+', GND to I/O, typical','typ',(.001,'0.8'),(16,'2.5')],
    tlp=(6,0,TLP+', I/O to GND, typical'),tln=(6,1,TLP+', GND to I/O, typical'),cj=(6,7,0,'I/O to GND, 25 C, typical'),gaps=_g(),notes=[hold('5.1')],family='TI ESD351, snapback ESD protection diode')('ESD351DPYR',package='DPY',
    net=one(k='I/O',a='GND'),what='one-line 1.8 pF ESD protector in 0402',col=dict(_c,r='0.1',rn='0.08',vs='6.1',c='1.8',cm='2.2',ipp='6',w='36',ja='409.4'))
_441 = '''vrwm_V|6|//5.5|1|leakage below 100 nA{e}
vbr_V|6|{b}|1|1 mA{e}
vbr_at_mA|6|/1/|1|
ir_uA|6|/{i}/50|1e-3|5.5 V, either polarity
rdyn_ohm|6|/{r}/|1|I/O to GND, TLP between 10 and 20 A
rdyn_negative_ohm|6|/{rn}/|1|GND to I/O, TLP between 10 and 20 A
vclamp_8_20us_V|6|/{vs}/|1|6 A, 8/20 us, I/O to GND
cj_pF|6|/{c}/|1|0 V, 1 MHz
'''+_sh
_441a = sheet('TI','esd441','SLVSH26C, April 2023, revised August 2026',rows=_441,gaps=_g(-55,150),net=one(k='I/O',a='GND'),family='TI ESD441, snapback ESD protection diode')
_k = dict(b='6/7/8',e='',i='1',c='1',rn='0.16',ipp='6',w='45',tp=5,esd='30')
_441a('ESD441DPLR',package='DPL',what='one-line 1 pF ESD protector in 0201',col=dict(_k,r='0.1',vs='7.6',ja='519.9'),clamp=[6,TLP+', I/O to GND, typical','typ',(1,'6.3'),(5,'6.5'),(16,'7.6')],negative=[6,TLP+', GND to I/O, typical','typ',(16,'3.8')],
    tlp=(7,1,TLP+', I/O to GND, typical'),tln=(7,2,TLP+', GND to I/O, typical'),cj=(7,5,0,'I/O to GND, typical',1e-3))
_441a('ESD441DPYR',package='DPY',what='one-line 1 pF ESD protector in 0402',col=dict(_k,r='0.16',vs='8.6',ja='448.9'),clamp=[6,TLP+', I/O to GND, typical','typ',(1,'7.1'),(5,'7.3'),(16,'8.2')])
PARTS['ESD441DPYR']['gaps'] = _g(-55,150,cj_vs_vr='The capacitance figure is of the 0201 package (DPL).')
PARTS['ESD441DPYR']['notes'] = ['Of the reverse direction the sheet gives one point: 3.8 V at 16 A (100 ns transmission line pulse, GND to I/O).']
_451a = sheet('TI','esd451','SLVSH27B, April 2023, revised December 2025',rows=_441,gaps=_g(-55,150),net=both(),family='TI ESD451, bidirectional snapback ESD protection diode')
_k = dict(b='7/8/9',e=', either polarity',i='5',c='0.5',ipp='6',w='57',tp=4,esd='30')
_451a('ESD451DPLR',package='DPL',what='one-line 0.5 pF bidirectional ESD protector in 0201',col=dict(_k,r='0.19',rn='0.19',vs='9.5',ja='356.9'),clamp=[6,TLP+', either way, typical','typ',(1,'7.6'),(5,'8.2'),(16,'10.4')],
    tlp=(7,1,TLP+', either way, typical'),cj=(7,5,0,'I/O to GND, typical',1e-3))
_451a('ESD451DPYR',package='DPY',what='one-line 0.5 pF bidirectional ESD protector in 0402',col=dict(_k,r='0.24',rn='0.24',vs='10',ja='305.0'),clamp=[6,TLP+', either way, typical','typ',(1,'8.2'),(5,'9.2'),(16,'11.5')])
PARTS['ESD451DPYR']['gaps'] = _g(-55,150,cj_vs_vr='The capacitance figure is of the 0201 package (DPL).')
sheet('TI','esd341','SLVSGV3A, April 2022, revised July 2022',net=both(),rows=_3.replace('|1 mA, after the snapback','|TLP, after the snapback')+'''ir_uA|5|/5/100|1e-3|3.6 V, either polarity
rdyn_ohm|5|/0.25/|1|either polarity, TLP between 10 and 20 A
vclamp_8_20us_V|5|/8.8/|1|5.4 A, 8/20 us, either polarity
cj_pF|5|/0.66/|1|0 V, 1 MHz
tj_max_C|4|-40//125|1|
'''+_sh,clamp=[5,TLP+', either way, typical','typ',(1,'6.3'),(5,'7.4'),(16,'10.2')],cj=(6,5,0,'typical'),notes=[hold('6.2')],family='TI ESD341, bidirectional snapback ESD protection diode')('ESD341DPLR',package='DPL',what='one-line 0.66 pF bidirectional ESD protector in 0201',
    col=dict(vr='either polarity',lo='5',t='6.2',hi='7.2',e=', either polarity',h='6.2',ipp='5.4',w='54',tp=4,ja='356.8',esd='30'))
sheet('TI','esd401','SLVSE49B, July 2017, revised August 2024',net=both(),rows=_3.replace('//3.6','//5.5')+'''ir_uA|5|/0.03/10|1e-3|2.5 V, either polarity
rdyn_ohm|5|/0.7/|1|either polarity, TLP between 10 and 20 A
vclamp_8_20us_V|5|/15/|1|4.5 A, 8/20 us, either polarity
cj_pF|5|/0.77/0.95|1|0 V, 1 MHz
'''+_sh,clamp=[5,TLP+', either way, typical','typ',(1,'11'),(5,'16'),(16,'24')],tlp=(6,1,TLP+', either way, typical'),cj=(6,6,2,'pin 1 to pin 2, 25 C, typical'),gaps=_g(),notes=[hold('8.3')],family='TI ESD401, bidirectional snapback ESD protection diode')('ESD401DPYR',package='DPY',
    what='one-line 0.77 pF bidirectional 5.5 V ESD protector in 0402',col=dict(vr='either polarity, leakage below 10 nA',lo='7.5',t='',hi='9.1',e=', either polarity',h='8.3',ipp='4.5',w='67',tp=4,ja='420',esd='24'))
sheet('TI','esd501','SLVSI68, November 2024',net=both(),rows='''vrwm_V|5|//12|1|either polarity, leakage below 10 nA
vbr_V|5|13.2/15/18|1|1 mA, before the snapback, either polarity
vbr_at_mA|5|/1/|1|
ir_uA|5|/1/10|1e-3|12 V, either polarity
rdyn_ohm|5|/0.6/|1|either polarity, TLP between 10 and 20 A
vclamp_8_20us_V|5|/23/|1|3 A, 8/20 us, either polarity
cj_pF|5|/0.3/0.5|1|0 V, 1 MHz
theta_ja_K_W|5|/284.4/|1|
ipp_A|4|//3|1|8/20 us, 25 C
esd_contact_kV|4|15000//|1e-3|IEC 61000-4-2 contact discharge''',clamp=[5,TLP+', either way, typical','typ',(4,'19.4'),(16,'27')],cj=(6,0,((0.,.245),(5.,.24),(10.,.24),(12.,.236)),'typical; the figure is an embedded picture'),
    gaps=_g(ppk_W='No pulse power rating.'),notes=['Figure 5-2 draws a snapback: the part triggers at about 20 V (2 mA) and holds about 16 V.'],ambiguities=_drawn('p. 5','p. 6 Figure 5-3','19.4 V at 4 A and 27 V at 16 A','16.4 V and 23.4 V',.3),family='TI ESD501, bidirectional snapback ESD protection diode')('ESD501DPYR',package='DPY',what='one-line 0.3 pF bidirectional 12 V ESD protector in 0402')
_204 = _3+'''rdyn_ohm|5|/{r}/|1|either polarity, 100 ns TLP
cj_pF|5|/{c}/{cm}|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|5|/{cl}|1|I/O to I/O, 0 V, 1 MHz
'''+_sh
sheet('TI','esd204','SLVSEE2A, February 2018, revised April 2018',net=lines('1 2 4 5','3 8','bidirectional',count=10,nc='6 7 9 10'),rows=_204+'''
vclamp_8_20us_V|5|/8.5/|1|5.5 A, 8/20 us, either polarity''',clamp=[5,TLP+', I/O to GND, typical','typ',(5,'8.2'),(16,'11.5')],tlp=(6,0,TLP+', I/O to GND, typical'),cj=(6,5,0,'I/O to GND, typical'),
    gaps=_g(ir_uA='The table gives no leakage current; the stand-off voltage is defined at less than 10 nA. Figure 7 draws it against temperature.'),notes=[hold('6.2')],family='TI ESD204, bidirectional snapback ESD protection array')('ESD204DQAR',package='DQA',what='four-line 0.55 pF bidirectional ESD protector for USB 3.x and HDMI 2.0',
    col=dict(vr='either polarity, leakage below 10 nA',lo='5',t='',hi='7.9',e=', either polarity',h='6.2',r='0.3',c='0.55',cm='0.65',cl='0.25/0.35',ipp='5.5',w='50',tp=4,ja='262.1',esd='30'))
sheet('TI','esd224','SLVSEB4A, February 2018, revised March 2018',net=lines('1 2 4 5','3 8','bidirectional',names={k:f'I/O {n} (connector side)' for n,k in enumerate('1245',1)}|{},count=10,nc='6 7 9 10'),rows=_204+'''
ir_uA|5|/0.1/10|1e-3|3.6 V, either polarity
insertion_loss_dB|5|/0.3/|1|DC, connector side to system side''',clamp=[5,TLP+', connector side pin to GND, typical','typ',(1,'7'),(5,'9'),(16,'14')],tlp=(6,0,TLP+', connector side pin to GND, typical'),cj=(6,5,0,'I/O to GND, 25 C, typical'),gaps=_g(),
    notes=[hold('6.3'),'Each line has two pins with a series resistor between them inside the package (functional block diagram, p. 9): connector side pins 1, 2, 4, 5 with the clamp, system side pins 10, 9, 7, 6. The sheet does not give the resistance; the topology holds the clamps at the connector side pins and leaves the resistors out. For 8 kV contact discharge the sheet gives 8 V at 30 ns on the system side.'],
    family='TI ESD224, bidirectional snapback ESD protection array with series resistors')('ESD224DQAR',package='DQA',what='four-line 0.5 pF bidirectional ESD protector with series resistor to the system side',
    col=dict(vr='either polarity, leakage below 10 nA',lo='5',t='',hi='7.9',e=', either polarity',h='6.3',r='0.5',c='0.5',cm='0.6',cl='0.28/',ipp='2',w='17',tp=4,ja='173.4',esd='12'))
PARTS['ESD224DQAR']['net']['pins'] |= {k:f'I/O {n} (system side)' for n,k in zip('1234',('10','9','7','6'))}
_122 = sheet('TI','esd122','SLVSDP5A, June 2017, revised August 2018',net=lines('2 3','1','bidirectional'),rows=_204+'''
ir_uA|5|//10|1e-3|2.5 V, either polarity''',clamp=[5,TLP+', I/O to GND, typical','typ',(1,'6.4'),(5,'8.4')],tlp=(6,0,TLP+', I/O to GND, typical'),cj=(6,5,2,'I/O to GND, 25 C, typical'),gaps=_g(),notes=[hold('5.9')],family='TI ESD122, bidirectional snapback ESD protection array')
_k = dict(vr='either polarity, leakage below 10 nA',lo='5',t='',hi='7.9',e=', either polarity',h='5.9',r='0.5',c='0.2',cm='0.27',cl='0.1/0.14',ipp='2.5',w='20',tp=4,esd='17')
_122('ESD122DMXR',package='DMX',what='two-line 0.2 pF bidirectional ESD protector in 0402',col=dict(_k,ja='617.8'))
_122('ESD122DMYR',package='DMY',what='two-line 0.2 pF bidirectional ESD protector in 0.6 x 1.3 mm',col=dict(_k,ja='717.4'))
_302 = _3+'''ir_uA|5|/{i}/50|1e-3|3.6 V
vf_V|5|/0.8/|1|1 mA
vf_at_A|5|/1/|1e-3|
cj_pF|5|/{c}/{cm}|1|I/O to GND, 0 V, 1 MHz
'''+_sh
_xx = '\ncj_line_line_pF|5|/{cl}|1|I/O to I/O, 0 V, 1 MHz'
_302a = sheet('TI','esds302','SLVSEG8B, May 2018, revised January 2024',package='DBV5',rows=_302+_xx+'\nvclamp_tlp_16A_V|5|/5.8/|1|16 A, 100 ns transmission line pulse, I/O to GND',clamp=[5,SURGE+', I/O to GND, typical','typ',(1,'5.1'),(12,'6')],
    negative=[5,SURGE+', GND to I/O, typical','typ',(1,'1.2'),(12,'3')],cj=(7,4,0,'I/O to GND, 25 C, typical'),gaps=_g(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'),notes=[hold('5')],family='TI ESDS302 / ESDS304, snapback surge and ESD protection array')
_k = dict(vr='leakage below 500 nA',lo='4.5',t='',hi='7.5',e='',h='5',i='3',c='2.3',cm='2.8',cl='1.25/1.5',ipp='12',w='85',tp=4,esd='30')
_302a('ESDS302DBVR',net=lines('4 5','2',count=5,nc='1 3'),what='two-line 2.3 pF surge and ESD protector in SOT-23-5',col=dict(_k,ja='176.2'))
_302a('ESDS304DBVR',net=lines('1 3 4 5','2'),what='four-line 2.3 pF surge and ESD protector in SOT-23-5',col=dict(_k,ja='133.5'))
_312a = sheet('TI','esds312','SLVSEG9C, May 2018, revised February 2024',gaps=_g(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'),notes=[hold('5')],cj=(7,4,0,'I/O to GND, 25 C, typical'),family='TI ESDS311 / ESDS312 / ESDS314, snapback surge and ESD protection device')
_k |= dict(i='5',c='4.5',cm='5.5',cl='2.25/2.75',ipp='25',w='170')
_312a('ESDS311DYFR',package='DYF',net=one(k='I/O',a='GND'),rows=_302+'\nvclamp_tlp_16A_V|5|/6.5/|1|16 A, 100 ns transmission line pulse, I/O to GND',what='one-line 4.5 pF surge and ESD protector in SOD-323',col=dict(_k,ja='739.2'),
    clamp=[5,SURGE+', I/O to GND, typical','typ',(12,'6.3'),(25,'7.7')],negative=[5,SURGE+', GND to I/O, typical','typ',(12,'3'),(25,'4.9')])
for _m,_io,_nc,_n,_ja in (('ESDS312DBVR','4 5','1 3','two','163.9'),('ESDS314DBVR','1 3 4 5','','four','127.6')):
    _312a(_m,package='DBV5',net=lines(_io,'2',count=5,nc=_nc),rows=_302+_xx+'\nvclamp_tlp_16A_V|5|/5.5/|1|16 A, 100 ns transmission line pulse, I/O to GND',what=f'{_n}-line 4.5 pF surge and ESD protector in SOT-23-5',col=dict(_k,ja=_ja),
        clamp=[5,SURGE+', I/O to GND, typical','typ',(1,'5'),(12,'5.6'),(25,'6.5')],negative=[5,SURGE+', GND to I/O, typical','typ',(1,'1'),(12,'2.1'),(25,'3.6')])
# 24 V bidirectional lines for CAN, LIN and supply lines; all of them snap back
_24 = '''vrwm_V|4|//24|1|either polarity
vbr_V|5|25.5//35.5|1|10 mA, before the snapback, either polarity
vbr_at_mA|5|/10/|1|
ir_uA|5|/{ir}/50|1e-3|24 V, either polarity
rdyn_ohm|5|/{r}/|1|either polarity, 100 ns TLP
vclamp_8_20us_V|5|/{vs}/|1|{ipp} A, 8/20 us, I/O to GND
cj_pF|5|/{c}/{cm}|1|0 V, 1 MHz
tj_max_C|4|-55//150|1|
'''+_sh
_both24 = lines('1 2','3','bidirectional')
_24at = lambda v:[5,TLP+', I/O to GND, typical','typ',(16,v)]
_tlp24 = TLP+', I/O to GND, typical'
_752 = sheet('TI','esd752','SLVSJ54A, December 2025, revised December 2025',net=_both24,rows=_24,notes=[hold('30')],family='TI ESD752, bidirectional snapback ESD protection array')
_k = dict(ir='5',vs='37',c='3',cm='5',w='210',tp=4,esd='30')
for _m,_pk,_ja,_at in (('DBZR','DBZ','291.5','SOT-23'),('DCKR','DCK3','283.0','SC-70')):
    _752('ESD752'+_m,package=_pk,what=f'two-line 24 V 3 pF bidirectional ESD and surge protector in {_at}',col=dict(_k,r='0.35',ipp='5.7',ja=_ja),clamp=_24at('35'),tlp=(7,3,_tlp24),tln=(7,4,TLP+', GND to I/O, typical'),
        gaps=dict(cj_vs_vr='The capacitance figure is of the DFN1110-3 package (DXA).'))
_752('ESD752DXAR',package='DXA',what='two-line 24 V 3 pF bidirectional ESD and surge protector in DFN1110-3',col=dict(_k,r='0.43',ipp='4.7',ja='284.2'),clamp=_24at('38'),notes=[hold('32')],cj=(6,0,((0.,2.72),(6.,2.4),(12.,2.18),(18.,2.16),(24.,2.2)),'typical; the figure is an embedded picture'))
_751 = sheet('TI','esd751','SLVSH10C, November 2022, revised December 2022',net=both(),rows=_24.replace('theta_ja_K_W|{tp}','theta_ja_K_W|5'),notes=[hold('28')],family='TI ESD751 / ESD761, bidirectional snapback ESD protection diode')
_k = dict(ir='1',tp=5)
_751('ESD751DYAR',package='DYA',what='one-line 24 V 1.6 pF bidirectional ESD protector in SOD-523',col=dict(_k,r='0.6',vs='36.5',ipp='2.8',c='1.6',cm='2.7',w='102',ja='746.3',esd='22'),clamp=_24at('41.5'),tlp=(6,1,_tlp24),tln=(6,2,TLP+', GND to I/O, typical'),cj=(6,4,0,'typical'))
_751('ESD761DPYR',package='DPY',what='one-line 24 V 1.1 pF bidirectional ESD protector in 0402',col=dict(_k,r='0.53',vs='36.3',ipp='1.8',c='1.1',cm='1.8',w='65',ja='282.3',esd='15'),clamp=_24at('42.5'),notes=[hold('27')],ambiguities=_drawn('p. 5','p. 7 Figure 6-7','42.5 V at 16 A','36.5 V'),
    cj=(7,2,((0.,1.08),(6.,1.1),(12.,1.07),(18.,1.1),(24.,1.1)),'typical; the figure is an embedded picture'))
_762 = sheet('TI','esd762','SLVSGX0D, May 2022, revised April 2026',net=_both24,rows=_24,notes=[hold('30')],family='TI ESD762, bidirectional snapback ESD protection array')
_k = dict(ir='5',vs='36',ipp='2.5',c='1.7',cm='2.8',w='90',tp=4,esd='18')
_762('ESD762DBZR',package='DBZ',what='two-line 24 V 1.7 pF bidirectional ESD protector for CAN FD in SOT-23',col=dict(_k,r='0.57',ja='325.3'),clamp=_24at('38'),gaps=dict(cj_vs_vr='The figure of p. 6 is that of the ESD752, not of this part (ambiguities).'),
    ambiguities=[dict(kind='figure',keys=['vclamp_V','vclamp_vs_ipp','cj_pF'],says='p. 6: the figures of the SOT-23 part are those of the ESD752, not of the ESD762. The transmission line pulse curves are the drawings of the ESD752 sheet (its p. 7) and read 34.5 V (I/O to GND) and 34.9 V (GND to I/O) at 16 A, where the table of the ESD762 (p. 5) gives 38 V and 0.57 ohm and that of the ESD752 35 V; the surge figure (p. 7 Figure 5-7) shows 5.7 A, the rating of the ESD752, where the ESD762 is rated 2.5 A (p. 4); the capacitance curve reads 3.0 pF at 0 V, where the table gives 1.7 pF typical and 2.8 pF at most and the ESD752 has 3 pF typical.',used='The table of the ESD762. No curve of these figures is held.')])
_762('ESD762DXAR',package='DXA',what='two-line 24 V 1.7 pF bidirectional ESD protector for CAN FD in DFN1110-3',col=dict(_k,r='0.68',ja='318.5'),clamp=_24at('42'),notes=[hold('32')],gaps=dict(cj_vs_vr='The capacitance figure is of the SOT-23 package (DBZ).'),ambiguities=_drawn('p. 5','p. 7 Figure 5-10','42 V at 16 A','38 V'))
sheet('TI','esd2canfd24','SLVSH12, November 2022',net=_both24,rows=_24+'\nvhold_V|5|/30/|1|after the snapback, 100 ns TLP',notes=[hold('30')],family='TI ESD2CANFD24, bidirectional snapback ESD protection array')('ESD2CANFD24DBZR',package='DBZ',what='two-line 24 V 2.5 pF bidirectional ESD protector for CAN FD in SOT-23',
    col=dict(ir='5',r='0.45',vs='37',ipp='3.5',c='2.5',cm='4.2',w='133',tp=4,ja='316.3',esd='25'),clamp=_24at('36'),tlp=(6,0,_tlp24),tln=(6,1,TLP+', GND to I/O, typical'),cj=(6,5,0,'I/O to GND, typical'))
sheet('TI','esd1lin24','SLVSH11A, November 2022, revised December 2022',net=both(),rows=_24.replace('vclamp_8_20us_V|5|/{vs}/','vclamp_8_20us_V|5|/{vs}/42').replace('tj_max_C|4|-55//150|1|\n',''),notes=[hold('28')],gaps=_g(-55,150),cj=(6,4,((0.,2.2),(6.,2.24),(12.,2.23),(18.,2.25),(24.,2.26)),'typical; the figure is an embedded picture'),family='TI ESD1LIN24, bidirectional snapback ESD protection diode')('ESD1LIN24DYFR',package='DYF',
    what='one-line 24 V 2.3 pF bidirectional ESD protector for LIN in SOD-323',col=dict(ir='1',r='0.5',vs='37',ipp='4.3',c='2.3',cm='3.8',w='159.1',tp=4,ja='705.4',esd='30'),clamp=_24at('40'),ambiguities=_drawn('p. 5','p. 6 Figure 7-1','40 V at 16 A','35.3 V'))
# TSD: supply and signal lines in SOD-323, C types bidirectional, the others unidirectional
_tsd = '''vrwm_V|{p}|//{v}|1|{pol}
vbr_V|{p}|{b}|1|{at} mA{e}
vbr_at_mA|{p}|/{at}/|1|
ir_uA|{p}|/{i}|1e-3|{v} V
cj_pF|{p}|/{c}|1|0 V, 1 MHz
vclamp_tlp_16A_V|{p}|/{t}/|1|16 A, 100 ns transmission line pulse, I/O to GND
esd_contact_kV|4|30000//|1e-3|IEC 61000-4-2 contact discharge
'''
_vec = 'vertices of the vector drawing, placed between the printed ends of the axes, about 1 % of full scale'
def _tcj(page,figure,points,both='',shared=''):
    return (page,0,points,f'I/O to GND{both}, typical, {figure}'+(f'; {shared}' if shared else ''),1.,_vec)
_CJC = {'05':((.1,4.38),(2,4.32),(4,4.25),(5.5,4.22)),'12':((.1,5.59),(4,5.03),(8,4.64),(12,4.4)),'15':((.1,5.29),(4,5.11),(8,4.93),(12,4.83),(16,4.74),(18,4.73)),'24':((.1,4.23),(1,4.14),(5,3.7),(10,3.48),(20,3.26),(24,3.03)),'36':((.1,4.11),(5,3.52),(10,3.08),(18,2.94),(24,2.6),(36,2.49))}
_CJU = {'03':((.1,4.61),(1,4.78),(2,5.),(3,5.41)),'05':((.1,19.23),(2,19.17),(4,19.11),(5.5,19.04)),'12':((.1,10.39),(2,9.48),(4,8.94),(6,8.71),(8,8.6),(10,8.49),(12,8.42)),'15':((.1,10.48),(2,9.05),(4,8.46),(6,8.11),(8,7.92),(10,7.75),(12,7.63),(14,7.52),(16,7.42),(18,7.36)),
    '24':((.1,9.82),(4,7.55),(8,7.),(12,6.88),(16,6.75),(20,6.64),(24,6.5)),'36':((.1,9.45),(6,6.67),(12,5.84),(18,5.34),(24,5.),(30,4.86),(36,4.32))}
_CJC['18'],_CJU['18'] = _CJC['15'],_CJU['15']
_jc = lambda v:_tcj(12,'Figure 5-8',_CJC[v],', either way','one curve for the 15 V and 18 V types' if v in('15','18') else '')
_ju = lambda v:_tcj(10,'Figure 5-9',_CJU[v],'','one curve for the 15 V and 18 V types' if v in('15','18') else '')
_tc = sheet('TI','tsd05c','SLVSH42C, June 2023, revised October 2024',package='DYF',net=both(),gaps=_g(-55,150),family='TI TSD, bidirectional TVS diode',rows=_tsd+'''rdyn_ohm|{p}|/{r}/|1|either polarity, TLP between 10 and 20 A
ipp_A|3|//{ipp}|1|8/20 us, 25 C
ppk_W|3|//{w}|1|8/20 us, 25 C
theta_ja_K_W|4|/{ja}/|1|''')
_S = SURGE+', either way, '
_tc('TSD05CDYFR',cj=_jc('05'),what='one-line 5.5 V 4 pF bidirectional surge protector in SOD-323',col=dict(p=5,v='5.5',pol='either polarity, leakage below 50 nA',b='7/8/9',at='1',e=', either polarity',i='5/10',c='4/7',t='9.3',r='0.15',ipp='30',w='400',ja='672.0'),clamp=[5,_S+'typical','typ',(24,'10.7'),(30,'11.5')],limit=(30,'15'))
for _v,_pg,_b,_c0,_t,_r,_ipp,_w,_ja,_pts in (('12',6,'13.2/15.6/19','6.5/8','19.4','0.15','15','390','683.8',((1,'18.5'),(5,'21'),(15,'26'))),('15',7,'19/22/25','6.7/9','25','0.2','12','390','683.8',((1,'25.6'),(5,'28'),(12,'33'))),
        ('18',8,'19/22/25','6.7/9','25','0.2','12','390','683.8',((1,'25.6'),(5,'28'),(12,'33'))),('24',9,'25.5/30.5/35.5','4.3/6','36','0.35','9','390','686.1',((1,'34'),(5,'43'),(9,'50'))),
        ('36',10,'37.8/41.2/44.2','4.3/6','56','0.6','6.5','400','686.1',((1,'47'),(5,'64'),(6.5,'71')))):
    _tc(f'TSD{_v}CDYFR',cj=_jc(_v),what='one-line {v} V bidirectional surge protector in SOD-323',col=dict(p=_pg,v=_v,pol='either polarity, leakage below '+('50' if _v=='36' else '10')+' nA',b=_b,at='10',e=', either polarity',i='5/10',c=_c0,t=_t,r=_r,ipp=_ipp,w=_w,ja=_ja),clamp=[_pg,_S+'maxima','max',*_pts])
_tu = sheet('TI','tsd05','SLVSH43C, July 2023, revised May 2025',package='DYF',net=one(k='I/O',a='GND'),gaps=_g(-55,150,rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'),family='TI TSD, unidirectional TVS diode',rows=_tsd+'''vf_V|{p}|/{f}/|1|{fa} mA
vf_at_A|{p}|/{fa}/|1e-3|
ipp_A|4|//{ipp}|1|8/20 us, 25 C
ppk_W|4|//{w}|1|8/20 us, 25 C
theta_ja_K_W|5|/{ja}/|1|''')
_Su,_Sn = SURGE+', I/O to GND, ',SURGE+', GND to I/O, '
_k = dict(e='',pol='leakage below 50 nA',ja='693.9')
_tu('TSD03DYFR',cj=_ju('03'),what='one-line 3.6 V unidirectional surge protector in SOD-323',col=dict(_k|dict(ja='739.2'),p=5,v='3.6',b='4.5//',at='1',i='5/50',c='4.5/',t='6.5',f='0.8',fa='1',ipp='25',w='170'),clamp=[5,_Su+'typical','typ',(12,'6.3'),(25,'7.7')],negative=[5,_Sn+'typical','typ',(.001,'0.8'),(12,'3'),(25,'4.9')])
_tu('TSD05DYFR',cj=_ju('05'),what='one-line 5.5 V 60 A unidirectional surge protector in SOD-323',col=dict(_k|dict(ja='672.0'),p=6,v='5.5',b='6//',at='1',i='5/50',c='19/',t='7.5',f='0.7',fa='1',ipp='60',w='529'),clamp=[6,_Su+'typical','typ',(24,'8'),(60,'9')],limit=(60,'15'),negative=[6,_Sn+'typical','typ',(.001,'0.7'),(60,'5.5')])
for _v,_pg,_b,_t,_fa,_ipp,_w,_pts,_n in (('12',6,'12.7','17','1','18','300',((1,'18'),(5,'19'),(18,'23')),(18,'8')),('15',7,'18.3','23','10','15','300',((1,'25'),(5,'26'),(15,'31')),(15,'7')),('18',7,'18.5','23','10','15','300',((1,'25'),(5,'26'),(15,'31')),(15,'7')),
        ('24',8,'24.8','33','10','9','250',((1,'32'),(5,'36'),(9,'39')),(9,'4')),('36',8,'37.1','53','10','7','300',((1,'44'),(5,'59'),(7,'67')),(7,'4'))):
    _tu(f'TSD{_v}DYFR',cj=_ju(_v),what='one-line {v} V unidirectional surge protector in SOD-323',col=dict(_k,p=_pg,v=_v,b=_b+'//',at='10',i='2/20',c='12/',t=_t,f='0.7',fa=_fa,ipp=_ipp,w=_w),clamp=[_pg,_Su+'maxima','max',*_pts],negative=[_pg,_Sn+'maximum; the first point is the typical forward voltage','max',(float(_fa)/1e3,'0.7'),_n])
# TVS: flat clamps, a regulated MOSFET instead of an avalanche junction
def joined(io,ground,kind,names):
    """One clamp whose terminals are several pins each."""
    io,ground = io.split(),ground.split()
    return dict(pins={k:'IN' for k in io}|{k:'GND' for k in ground}|names,elements=[[kind,io[0],ground[0]]],lines=[io[0]],reference=ground[0])
_flat = 'Flat clamp: a feedback circuit drives a transistor that carries the surge, so the voltage hardly rises with current; an avalanche model fits it only over the points given.'
_fr = '''vrwm_V|{q}|//{v}|1|recommended operating conditions, nominal
vbr_V|{p}|{b}|1|1 mA
vbr_at_mA|{p}|/1/|1|
ir_uA|{p}|/{i}|1e-3|{v} V, 27 C
cj_pF|{p}|{c}|1|{cv} V, 1 MHz
cj_at_V|{cq}|/{cv}/|1|
rdyn_ohm|{p}|/{r}|1e-3|8/20 us, {rc}
ipp_A|{q}|//{ipp}|1|8/20 us
ppk_W|{q}|//{w}|1|8/20 us
theta_ja_K_W|5|/{ja}/|1|
esd_contact_kV|{q}|{esd}//|1|IEC 61000-4-2 contact discharge'''
_fu = _fr+'''
ppk_10_1000us_W|{q}|//{wl}|1|10/1000 us
ipp_10_1000us_A|{q}|//{il}|1|10/1000 us
vf_V|{p}|.25/.5/.65|1|1 mA
vf_at_A|{p}|/1/|1e-3|'''.replace('.25/.5/.65','0.25/0.5/0.65')
_drv = joined('4 5 6','1 2 3','avalanche',{'7':'GND (exposed thermal pad)'})
_nocv = 'Capacitance is drawn against temperature at a few bias voltages (typical characteristics), not against voltage.'
for _v,_rev,_b,_i,_c0,_r,_ipp,_w,_wl,_il,_esd,_i1,_i2,_vt,_vm,_fi in (
        ('05','SLVSED2C, December 2017, revised November 2019','7.5/7.9/8.4','0.07/5.5','/155/','30/50','43','400','180','20','24',24,43,('8.6','9.2'),'9.5',35),('14','SLVSED3A, December 2017, revised March 2018','16.2/16.9/17.8','2.2/16','/120/','30/','43','820','140','8','21',24,43,('17.9','18.4'),'18.8',43),
        ('18','SLVSED4A, December 2017, revised March 2018','19.5/21.3/23.8','1.2/13','/116/','30/','40','960','120','6','18',24,40,('22.5','22.7'),'23.4',40),('22','SLVSED5C, December 2017, revised August 2023','24.6/25.9/27.6','3.5/62','/105/','30/','40','1120','145','5','17',24,40,('27.2','27.6'),'28',40),
        ('27','SLVSED6A, December 2017, revised March 2018','29.3/31.2/33.9','1.8/60','/100/','30/','40','1250','120','4','16',24,40,('32.2','32.5'),'34.1',40),('33','SLVSDO2C, February 2017, revised February 2018','34/35.8/39','19/150','110/130/150','40/60','35','1330','125','3.5','11',15,35,('37','38'),'40',35)):
    _p,_q = (5,4) if _v=='22' else (6,5)
    _new = sheet('TI',f'tvs{_v}00',_rev,rows=_fu,gaps=_g(cj_vs_vr=_nocv),notes=[_flat],family='TI TVSxx00, unidirectional flat-clamp surge protector',clamp=[_p,SURGE+', IN to GND, 27 C, typical','typ',(_i1,_vt[0]),(_i2,_vt[1])],limit=(_i2,_vm),negative=[_p,SURGE+', GND to IN, 27 C, typical','typ',(.001,'0.5'),(_fi,'2')])
    _k = dict(rc='between 15 and 30 A' if _v=='33' else 'between half and full rated current',p=_p,q=_q,v=_v.lstrip('0'),b=_b,i=_i,c=_c0,cv={'33':'12'}.get(_v,_v.lstrip('0')),cq={'33':6}.get(_v,_q),r=_r,ipp=_ipp,w=_w,wl=_wl,il=_il,esd=_esd)
    _new(f'TVS{_v}00DRVR',package='DRV',net=_drv,what='{v} V {ipp} A unidirectional flat-clamp surge protector in 2 x 2 mm SON',col=dict(_k,ja='70.4'))
    if _v=='33':
        _new('TVS3300YZFR',package='YZF',net=joined('B1 B2','A1 A2','avalanche',{}),what='{v} V {ipp} A unidirectional flat-clamp surge protector in 1.1 mm WCSP',col=dict(_k,ja='173.8',wl='150',il='4'))
_drb = joined('1 2 3 4','5 6 7 8','bidirectional',{'9':'exposed thermal pad, must be left floating'})
for _v,_rev,_b,_i,_c0,_r,_ipp,_w,_t,_m in (('07','SLVSEQ1A, September 2018, revised December 2018','9.3/10/','0.25/40','77','120','30','360','11','11.7'),('14','SLVSEQ2B, September 2018, revised November 2021','17.1/17.6/','1.1/30','68','70','30','600','20.5','22.2'),
        ('18','SLVSEQ3B, September 2018, revised May 2022','23.35/24.4/','0.4/25','65','50','30','825','27.4','28.8'),('22','SLVSEQ4A, September 2018, revised December 2018','25.1/26.6/','2/27','62','40','30','850','29.6','30.7'),
        ('27','SLVSEQ5A, September 2018, revised December 2018','29.6/32/','0.8/30','57','40','27','950','34','35.7'),('33','SLVSEG2B, September 2018, revised September 2022','34.4/37.5/','2.5/110','54','35','27','1100','40','42.5')):
    sheet('TI',f'tvs{_v}01',_rev,rows=_fr.replace('nominal','nominal, either polarity').replace('|1 mA','|1 mA, either polarity'),gaps=_g(),notes=[_flat],family='TI TVSxx01, bidirectional flat-clamp surge protector',clamp=[6,SURGE+', either way, 27 C, typical','typ',(float(_ipp),_t)],limit=(27,_m),cj=(7,3 if _v in('14','33') else 2,0,'typical'))(
        f'TVS{_v}01DRBR',package='DRB',net=_drb,what='{v} V {ipp} A bidirectional flat-clamp surge protector in 3 x 3 mm SON',col=dict(rc='between half and full rated current',p=6,q=5,v=_v.lstrip('0'),b=_b,i=_i,c=f'/{_c0}/',cv=_v.lstrip('0'),cq=5,r=_r+'/',ipp=_ipp,w=_w,ja='52' if _v in('22','27','18') else '52.0',esd='8'))
# RS-485 and CAN line protectors
_485 = dict(what='two-line RS-485 surge protector, +12 V and -7 V',net=lines('1 2','3','bidirectional'),lcsc=True)
_712 = '''vrwm_V|2|//12|1|line above GND
vrwm_negative_V|2|//7|1|line below GND; magnitude
vbr_V|2|13.3//|1|1 mA, line above GND
vbr_negative_V|2|7.5//|1|1 mA, line below GND; magnitude
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|12 V, line above GND
ir_negative_uA|2|//20|1|7 V, line below GND
cj_pF|2|//75|1|0 V, 1 MHz, line to GND
ipp_A|2|//{ipp}|1|8/20 us
ppk_W|2|//{w}|1|8/20 us
'''
_712c = 'cj_12V_pF|2|/45/|1|at the stand-off voltage, 1 MHz\n'
_slope = 'Not in the table; the slope of vclamp_vs_ipp gives it.'
_P,_N = SURGE+', line above GND, ',SURGE+', line below GND, '
sheet('Littelfuse','C172881','SM712 Series, Revised: 10/09/17',package='LF23P4',family='Littelfuse SM712, asymmetrical TVS array for RS-485, avalanche diodes',**_485,rows=_712+'''esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
rdyn_ohm|2|/0.5/|1|(VC2 - VC1)/(IPP2 - IPP1)''',col=dict(ipp='19',w='600'),clamp=[2,_P+'maxima','max',(1,'19'),(19,'31')],negative=[2,_N+'maxima','max',(1,'11'),(19,'19')],
    tlp=(2,1,_P+'typical',0),tln=(2,1,_N+'typical',1),cj=(2,0,0,'line to GND, typical'),gaps=dict(tj_max_C='Only an operating temperature is given (-40 to 125 C).'))('SM712-02HTG')
sheet('Semtech','C12067','SM712, Revision 11/17/04',package='SEM23',family='Semtech SM712, asymmetrical TVS array for RS-485, avalanche diodes',**_485,rows=_712+_712c+'''tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',col=dict(ipp='17',w='400'),clamp=[2,_P+'maxima','max',(5,'20'),(17,'26')],negative=[2,_N+'maxima','max',(5,'10'),(17,'12')],
    tlp=(3,3,_P+'typical',0),tln=(3,3,_N+'typical',1),cj=(3,4,0,'line to GND, 1 MHz, typical'),gaps=dict(rdyn_ohm=_slope,esd_contact_kV='The features name IEC 61000-4-2 levels (8 kV contact, 15 kV air); the ratings table has no ESD rating.'))('SM712.TCT')
sheet('MDD (Microdiode)','C502564','SM712, Rev:2024A3',package='MDD23',family='MDD SM712, asymmetrical TVS array for RS-485, avalanche diodes',**_485,rows=_712+_712c+'''esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge, rating''',col=dict(ipp='17',w='400'),clamp=[2,_P+'maxima','max',(5,'20'),(17,'26')],negative=[2,_N+'maxima','max',(5,'12'),(17,'16')],
    cj=(3,0,((0.,73.),(1.,63.),(2.,54.),(3.,50.),(5.,46.),(8.,40.),(12.,36.)),'line to GND, typical; the figure is an embedded picture'),gaps=dict(rdyn_ohm=_slope,tj_max_C='Only an operating temperature is given (-55 to 150 C).'))('SM712(MDD)')
sheet('Littelfuse','C151237','SM24CANB Series, Revision: 10/09/17',lcsc=True,package='LF23P4',net=lines('1 2','3','bidirectional'),what='two-line 24 V bidirectional CAN bus surge protector',family='Littelfuse SM24CANB, bidirectional TVS array for CAN',rows='''vrwm_V|2|//24.0|1|leakage up to 1 uA
vbr_V|2|26.7//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.1|1|24 V
rdyn_ohm|2|/0.6/|1|100 ns TLP
cj_pF|2|/30/|1|0 V, 1 MHz, line to GND
ipp_A|2|//10.0|1|8/20 us
ppk_W|2|//500|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge''',clamp=[2,SURGE+', line to GND, maxima','max',(1,'34.0'),(8,'46.0'),(10,'50')],tlp=(3,0,SURGE+', line to GND, typical',0),cj=(2,1,0,'line to GND, typical'),gaps=dict(tj_max_C='Only an operating temperature is given (-40 to 125 C).'))('SM24CANB-02HTG')
_can = sheet('ST','C1973833','DS12789 - Rev 2, November 2018',lcsc=True,package='SOT323ST',net=lines('1 2','3','bidirectional'),what='two-line {v} V {c} pF bidirectional CAN bus TVS',family='ST ESDCANxx-2BWY, automotive dual-line bidirectional TVS for CAN',rows='''vrwm_V|3|//{v}|1|
vbr_V|3|{lo}//{hi}|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|//{i}|1|{v} V
cj_pF|3|/{c}/{cm}|1|0 V, 1 MHz
ipp_A|2|//{ipp}|1|8/20 us
tj_max_C|2|-55//175|1|operating junction temperature
esd_contact_kV|2|{e}//|1|ISO 10605, 330 pF, 330 ohm, contact discharge''',gaps=dict(ppk_W='The features say up to 170 W (8/20 us) for the series; no value per type.',rdyn_ohm='Not in the table; the TLP figure 14 draws it.'))
for _m,_v,_lo,_hi,_i,_vc,_c0,_cm,_ipp,_e,_pts,_cv in (
        ('02','26.5','28.5','31.7','0.01','44','3','3.5','3.7','30',((.1,30.8),(.2,31.1),(.5,32.2),(1,34.),(2,37.6),(3,41.2),(3.5,42.9)),((0.,2.9),(1.1,2.96),(3.3,2.79),(8.2,2.63),(16.1,2.48),(25.,2.41))),
        ('03','24','26.5','29.7','0.01','41','3','3.5','3.7','30',((.1,28.4),(.2,28.8),(1,31.5),(2,34.9),(3,38.3),(3.5,39.9)),((0.,2.93),(.9,3.02),(3.3,2.85),(8.,2.68),(16.3,2.53),(24.,2.46))),
        ('04','25.5','27.5','30.7','0.05','43','17','19','3.7','30',((.1,30.2),(.2,30.5),(.5,31.4),(1,32.9),(2,35.9),(3,38.9),(3.5,40.4)),((0.,16.3),(2.4,13.1),(5.,11.2),(10.1,9.49),(15.7,8.44),(25.,7.5))),
        ('05','36','39','43.3','0.1','61','3','3.5','3','22',((.1,41.7),(.2,42.2),(.5,43.8),(1,46.4),(2,51.5)),((0.,3.17),(2.9,3.14),(7.9,2.9),(15.9,2.71),(28.1,2.53),(35.3,2.43))),
        ('06','35','38','42.2','0.1','59','13','15','3','22',((.1,41.1),(.2,41.6),(.5,43.1),(1,45.5),(2,50.4),(3,55.1)),((0.,13.),(4.7,9.13),(10.1,7.58),(17.1,6.61),(27.5,5.76),(34.7,5.38)))):
    _can(f'ESDCAN{_m}-2BWY',col=dict(v=_v,lo=_lo,hi=_hi,i=_i,c=_c0,cm=_cm,ipp=_ipp,e=_e),clamp=[3,SURGE+', maximum','max',(3,_vc)],tlp=(4,1,SURGE+', typical',_pts),cj=(4,5,_cv,'1 MHz, 30 mV rms, typical; log scale'))
# Semtech RailClamp and Diodes DT1042: data line arrays
_rc = '''vrwm_V|3|//5|1|
vbr_V|3|6//|1|1 mA, any I/O pin to GND
vbr_at_mA|3|/1/|1|
ir_uA|3|//1|1|5 V
cj_pF|3|//0.8|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|3|/0.30/0.4|1|I/O to I/O, 0 V, 1 MHz
ipp_A|3|//5|1|8/20 us
ppk_W|3|//150|1|8/20 us
esd_contact_kV|3|12//|1|IEC 61000-4-2 contact discharge, rating
tj_max_C|3|-55//125|1|printed as operating temperature, symbol TJ'''
_norm = 'The figure is relative to 0 V, where the table gives a maximum only; relative to it the capacitance falls to about 0.93 at 5 V.'
_524 = dict(lcsc=True,package='SLP2510',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),what='four-line 0.8 pF (maximum) ESD protector with flow-through pin-out for HDMI and DisplayPort',rows=_rc,clamp=[3,SURGE+', any I/O pin to GND, maximum','max',(1,'15')],
    tlp=(4,3,SURGE+', I/O to GND, typical',1),gaps=dict(cj_vs_vr=_norm,rdyn_ohm=_slope),notes=['Pins 6, 7, 9 and 10 have no connection inside: each line runs through the package from pin 1, 2, 4 or 5.'])
_dio = lambda r,c,i,m,v:dict(bv=100,cjo=c,rs=r,m=m,vj=v,**{'is':i,'n':1.1})
sheet('Semtech','C132263','RClamp0522P / RClamp0524P, Revision 03/11/2009 (preliminary)',**_524,family='Semtech RailClamp RClamp0524P, steering diodes with internal TVS',
    model=dict(page=10,low=_dio(.578,.4,1e-14,.01,.7),high=_dio(1.0,.4,1e-14,.01,.7),zener=dict(bv=9.36,cjo=56,rs=2.6,m=.23,vj=.6,**{'is':2e-12,'n':1.1}),r_io=0.,r_gnd=0.,l_io=0.,l_gnd=0.))('RClamp0524P.TCT')
sheet('Semtech','C40960','RClamp0522PA / RClamp0524PA, Revision 3/8/2010 (preliminary)',**_524,family='Semtech RailClamp RClamp0524PA, steering diodes with internal TVS',
    model=dict(page=10,low=_dio(1.5,.25,1e-20,.01,.83),high=_dio(.6,.25,1e-20,.01,.83),zener=dict(bv=8.2,cjo=56,rs=.2,m=.23,vj=.6,**{'is':2e-12,'n':1.1}),r_io=0.,r_gnd=0.,l_io=0.,l_gnd=0.))('RCLAMP0524PATCT')
sheet('Semtech','C132260','RClamp0504S, Revision 01/17/2008',lcsc=True,package='SEM26',net=rails('1 3 4 6','2','5',rail='VCC'),what='four-line 3 pF (maximum) ESD protector with supply clamp',family='Semtech RailClamp RClamp0504S, steering diodes with supply TVS',rows='''vrwm_V|2|//5|1|pin 5 to pin 2
vbr_V|2|6//|1|1 mA, pin 5 to pin 2
vbr_at_mA|2|/1/|1|
ir_uA|2|//3|1|5 V, pin 5 to pin 2
cj_pF|2|//3|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|//1.5|1|I/O to I/O, 0 V, 1 MHz
ipp_A|2|//6|1|8/20 us
ppk_W|2|//150|1|8/20 us
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge, rating
tj_max_C|2|-55//125|1|printed as operating temperature, symbol TJ''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'15'),(6,'25')],tlp=(3,3,SURGE+', I/O to GND, typical',1),gaps=dict(cj_vs_vr='The figure is relative to 0 V, where the table gives a maximum only; relative to it the capacitance falls to about 0.93 at 5 V.',rdyn_ohm=_slope),
    model=dict(page=6,low=dict(bv=100,cjo=1.0,rs=.787,m=.215,vj=.83,**{'is':1.29e-18,'n':1.1}),high=dict(bv=100,cjo=.8,rs=.951,m=.1,vj=.81,**{'is':1.53e-16,'n':1.1}),zener=dict(bv=7.75,cjo=111,rs=.771,m=.313,vj=.59,**{'is':1.78e-10,'n':1.1}),r_io=0.,r_gnd=0.,l_io=0.,l_gnd=.7))('RCLAMP0504S.TCT')
sheet('Diodes Inc.','C460064','DS36292 Rev. 2 - 2, September 2013 (advance information)',lcsc=True,package='DIODES26',net=rails('1 3 4 6','2','5'),what='four-line 0.65 pF ESD protector with supply clamp',family='Diodes DT1042-04SO, steering diodes with snapback supply clamp',rows='''vrwm_V|2|//5.0|1|VCC to VSS
vbr_V|2|6.2//|1|1 mA, VCC to VSS
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.5|1|5 V, any I/O to VSS
ir_supply_uA|2|//1.0|1|5 V, VCC to VSS
vf_V|2|/0.8/1.0|1|15 mA, VSS to VCC
vf_at_A|2|/15/|1e-3|
cj_pF|2|/0.65/0.8|1|I/O to VSS, 2.5 V, VCC = 5 V, 1 MHz
cj_at_V|2|/2.5/|1|
rdyn_ohm|2|/0.25/|1|100 ns TLP, 10 A, I/O to VSS
rdyn_supply_ohm|2|/0.1/|1|100 ns TLP, 10 A, VCC to VSS
vclamp_tlp_10A_V|2|/9/|1|10 A, 100 ns transmission line pulse, I/O to VSS
vclamp_supply_8_20us_V|2|/6.3/|1|9 A, 8/20 us, VCC to VSS
vclamp_supply_tlp_10A_V|2|/6.8/|1|10 A, 100 ns transmission line pulse, VCC to VSS
ipp_A|2|//6|1|8/20 us, I/O to VSS
ppk_W|2|//55|1|8/20 us, I/O to VSS
esd_contact_kV|2|16//|1|IEC 61000-4-2 contact discharge
theta_ja_K_W|2|/417/|1|''',clamp=[2,SURGE+', I/O to VSS, typical','typ',(6,'7.7')],limit=(6,'9'),tlp=(3,2,SURGE+', I/O to VSS, typical',((.5,6.35),(2.,6.76),(4.,7.27),(6.,7.75))),tln=(3,3,SURGE+', VSS to I/O, typical',((.4,1.12),(2.,1.54),(4.,2.05),(6.7,2.75))),
    cj=(4,0,((0.,.6),(1.,.57),(2.5,.55),(4.,.57),(5.,.6)),'I/O to VSS, 1 MHz, typical'),gaps=dict(tj_max_C='Only the operating temperature is given (-55 to 85 C).'),
    notes=['The supply clamp snaps back: Figure 2 draws a trigger voltage of 9 V and a holding voltage of 6.4 V.','The printed pin numbers of the top view: 1 I/O1, 2 VSS, 3 I/O2, 4 I/O3, 5 VCC, 6 I/O4.'])('DT1042-04SO-7')
# Littelfuse PulseGuard: a polymer gap, no junction
for _m,_pk,_vr,_pv,_vc,_c0,_iv in (('PGB1010402KR','PGB0402','12','1000','250',.04,'12'),('PGB1010603MR','PGB0603','24','500','150',.06,'6')):
    _r = lambda s,v,cond:dict({s:v},cond=cond,src='ds',loc='p. 1 electrical characteristics',note='Read from the rendered page: the text layer of this column has no character map.')
    sheet('Littelfuse','C10676','PGB1 Series, Revised: January 11, 2012',lcsc=True,package=_pk,net=both(),what='one-line {vr} V polymer ESD suppressor',family='Littelfuse PulseGuard PGB1, polymer ESD suppressor',rows='''vrwm_V|1|//{vr}|1|rated DC voltage
vpeak_8kV_V|1|/{pv}/|1|first peak, IEC 61000-4-2, 8 kV contact discharge
vclamp_8kV_25ns_V|1|/{vc}/|1|25 ns into the pulse, IEC 61000-4-2, 8 kV contact discharge''',col=dict(vr=_vr,pv=_pv,vc=_vc),read=dict(cj_pF=_r('typ',_c0,'250 MHz'),ir_uA=_r('typ',.001,f'{_iv} V, printed as below 1 nA'),esd_contact_kV=_r('min',8.,'IEC 61000-4-2 contact discharge')),
        gaps=dict(vbr_V='A polymer gap, not a junction: it conducts only after a pulse of hundreds of volts (vpeak_8kV_V); the sheet gives no DC trigger voltage.',vbr_at_mA='See vbr_V.',vclamp_V='The sheet gives the voltage during an 8 kV contact discharge (vclamp_8kV_25ns_V), without the current at that time.',vclamp_at_A='See vclamp_V.',vclamp_vs_ipp='See vclamp_V.',
            ipp_A='No surge rating: for ESD only.',ppk_W='No surge rating: for ESD only.',rdyn_ohm='Not given.',tj_max_C='Only an operating temperature is given (-65 to 125 C).',cj_vs_vr='Capacitance is drawn against frequency only and is flat.'),
        notes=['Do not simulate it as a TVS diode: the element in topology names the connection only. It needs a circuit behind it that stands the first peak.'])(_m)
# Nexperia: quoted type numbers as sold
_nx = dict(lcsc=True)
_ub = '''vrwm_V|4|//{v}|1|
vbr_V|4|{b}|1|{at} mA
vbr_at_mA|4|/{at}/|1|
ir_uA|4|/{i}|{iu}|{v} V
cj_pF|4|/{c}|1|0 V, 1 MHz
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//{w}|1|8/20 us
esd_contact_kV|3|{e}//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction
'''
_rd = 'The table gives the differential resistance at a DC current only; the slope of vclamp_vs_ipp gives the resistance under a pulse.'
_one = dict(_nx,package='SOD523N',net=one(),what='{v} V unidirectional ESD protection diode in SOD523')
_mx = SURGE+', maxima'
for _m,_f,_rev,_k,_cl,_cj,_x in (
        ('PESD3V3S1UB,115','C85377','PESD3V3S1UB, 11 April 2023',dict(v='3.3',b='5.2/5.6/6',at='5',i='0.7/2',iu='1',c='207/300',ipp='18',w='330',e='30'),((1,'7'),(18,'20')),(5,1),'rdif_1mA_ohm|4|//400|1|1 mA'),
        ('PESD5V0S1UB,115','C85390','PESD5V0S1UB, 17 April 2023',dict(v='5',b='6.4/6.8/7.2',at='5',i='0.1/1',iu='1',c='152/200',ipp='15',w='260',e='30'),((1,'9'),(15,'20')),(5,1),'rdif_1mA_ohm|4|//80|1|1 mA'),
        ('PESD24VS1UB,115','C85382','PESD24VS1UB, 29 November 2018',dict(v='24',b='26.5/27/27.5',at='5',i='1/50',iu='1e-3',c='23/50',ipp='3',w='160',e='23'),((1,'36'),(3,'70')),(5,1),'rdif_0p5mA_ohm|4|//300|1|0.5 mA'),
        ('PESD3V3L1UB,115','C552514','PESD3V3L1UB, 6 April 2021',dict(v='3.3',b='5.3/5.6/6',at='5',i='100/300',iu='1e-3',c='34/40',ipp='4.5',w='45',e='30'),((1,'8'),(4.5,'11')),(4,2),'rdif_5mA_ohm|4|//30|1|5 mA\nvf_V|4|//1.2|1|200 mA\nvf_at_A|4|/200/|1e-3|'),
        ('PESD5Z3.3,115','C182940','PESD5Z3.3, 2 May 2024',dict(v='3.3',b='5//',at='1',i='8/50',iu='1e-3',c='172/200',ipp='20',w='260',e='30'),((5,'10'),(20,'18')),(4,4),'rdif_5mA_ohm|4|//10|1|5 mA\nvclamp_5A_typ_V|4|/8/|1|5 A, 8/20 us pulse'),
        ('PESD5Z12,115','C552599','PESD5Z12, 6 April 2021',dict(v='12',b='14.1//',at='1',i='1/10',iu='1e-3',c='35/75',ipp='6',w='200',e='30'),((5,'30'),(6,'35')),(5,1),'rdif_5mA_ohm|4|//40|1|5 mA\nvclamp_5A_typ_V|4|/27/|1|5 A, 8/20 us pulse')):
    sheet('Nexperia',_f,_rev,**_one,rows=_ub+_x,gaps=dict(rdyn_ohm=_rd),clamp=[4,_mx,'max',*_cl],cj=(*_cj,0,'typical'),family='Nexperia PESD, unidirectional ESD protection diode in SOD523')(_m,col=_k)
sheet('Nexperia','C89285','PESD5V0X1UB, 6 April 2021',**dict(_one,what='5.5 V 0.95 pF unidirectional ESD protection diode in SOD523'),rows=_ub.replace('ppk_W|3|//{w}|1|8/20 us\n','').replace('{v} V','5 V')+'rdyn_ohm|4|/0.25/|1|100 ns TLP, 10 A',col=dict(v='5.5',b='5.8/7.5/10',at='10',i='1/100',iu='1e-3',c='0.95/1.1',ipp='1.5',e='8'),clamp=[4,SURGE+', typical','typ',(1.5,'8')],cj=(4,2,((0.,.964),(.5,.907),(1.,.869),(1.5,.844),(2.,.826),(3.,.8),(4.,.782),(5.,.77)),'1 MHz, typical'),
    gaps=dict(ppk_W='No pulse power rating.'),family='Nexperia PESD5V0X1UB, low-capacitance unidirectional ESD protection diode')('PESD5V0X1UB,135')
sheet('Nexperia','C477993','PESD5V0V1BB, 11 April 2023',lcsc=True,package='SOD523N',net=both(),what='5 V 11 pF bidirectional ESD protection diode in SOD523',rows=_ub+'rdyn_ohm|4|/0.2/|1|100 ns TLP, 10 A\nrdif_5mA_ohm|4|//35|1|5 mA',col=dict(v='5',b='5.8/6.8/7.8',at='5',i='1/10',iu='1e-3',c='11/13',ipp='4.8',w='45',e='30'),
    clamp=[4,_mx,'max',(4.8,'12.5')],cj=(5,1,0,'typical'),family='Nexperia PESD5V0V1BB, bidirectional ESD protection diode')('PESD5V0V1BB,115')
sheet('Nexperia','C49338','PESD5V0S2BT, 23 August 2018',lcsc=True,package='SOT23N',net=lines('1 2','3','bidirectional'),what='two-line 5 V 35 pF bidirectional ESD protector in SOT23',rows=_ub+'rdif_1mA_ohm|4|//50|1|1 mA',col=dict(v='5',b='5.5//9.5',at='1',i='5/100',iu='1e-3',c='35/45',ipp='12',w='130',e='30'),
    clamp=[4,_mx,'max',(1,'10'),(12,'14')],cj=(5,1,0,'typical'),gaps=dict(rdyn_ohm=_rd),family='Nexperia PESD5V0S2BT, bidirectional double ESD protection diode')('PESD5V0S2BT,215')
sheet('Nexperia','C552496','PESD2IVN24-U, 29 December 2017',lcsc=True,package='SOT323N',net=lines('1 2','3','bidirectional'),what='two-line 24 V 14 pF bidirectional ESD protector for CAN and LIN in SOT323',rows=_ub.replace('ppk_W|3|//{w}|1|8/20 us\n','')+'''rdyn_ohm|4|/0.2/|1|100 ns TLP, 10 A
vclamp_tlp_16A_V|4|/32/|1|16 A, 100 ns transmission line pulse
vclamp_8_20us_1A_max_V|4|//40|1|1 A, 8/20 us''',col=dict(v='24',b='25.5/30.5/35.5',at='10',i='1/50',iu='1e-3',c='14/17',ipp='3.5',e='30'),clamp=[4,SURGE+', typical','typ',(1,'31'),(3.5,'33')],limit=(3.5,'42'),cj=(4,1,0,'typical'),
    gaps=dict(ppk_W='No pulse power rating.'),notes=['The part clamps close to its breakdown voltage: 31 V at 1 A against 30.5 V at 10 mA, both typical.'],family='Nexperia PESD2IVN24-U, bidirectional ESD protection array for in-vehicle networks')('PESD2IVN24-UX')
sheet('Nexperia','C2594873','PESD2ETH1G-T, 6 October 2022',lcsc=True,package='SOT23N',net=lines('1 2','3','bidirectional'),what='two-line 24 V 1.8 pF bidirectional ESD protector for 100BASE-T1 and 1000BASE-T1',rows='''vrwm_V|4|//24|1|
vtrigger_V|4|100/130/|1|100 ns TLP
vhold_V|4|28//|1|after the snapback, 100 ns TLP
ir_uA|4|/1/100|1e-3|24 V
cj_pF|4|/1.8/2|1|0 V, 1 MHz
rdyn_ohm|4|/0.6/|1|100 ns TLP, 40 A
ipp_A|3|//2.3|1|8/20 us
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction''',tlp=(5,1,TLP+', line to CC, typical'),tln=(5,2,TLP+', CC to line, typical'),gaps=dict(vbr_V='The part snaps back: the sheet gives the trigger voltage (vtrigger_V) and the holding voltage (vhold_V) instead.',vbr_at_mA='See vbr_V.',ppk_W='No pulse power rating.',cj_vs_vr='The sheet has no such figure.'),
    notes=['The trigger voltage is above 100 V on purpose (automotive Ethernet): the circuit behind must stand it for the first nanoseconds.'],family='Nexperia PESD2ETH1G-T, bidirectional snapback ESD protection array for automotive Ethernet')('PESD2ETH1G-TR')
sheet('Nexperia','C552493','PESD2ETH-AD, 14 December 2017',lcsc=True,package='SOT457',net=rails('1 6 3 4','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'}),what='two-line 2 pF ESD protector with supply clamp for automotive Ethernet',rows='''vrwm_V|4|//5.5|1|
vbr_V|4|6//9|1|1 mA, VCC to GND
vbr_at_mA|4|/1/|1|
ir_uA|4|/1/100|1e-3|5.5 V, I/O to GND
vf_V|4|/0.7/|1|1 mA
vf_at_A|4|/1/|1e-3|
cj_pF|4|/2/2.3|1|I/O to GND, 0 V, 1 MHz
cj_supply_pF|4|/20/|1|VCC to GND, 0 V, 1 MHz
rdyn_ohm|4|/0.83/|1|100 ns TLP, 10 A, I/O to GND
vclamp_8_20us_V|4|/12.3/|1|3.5 A, 8/20 us, I/O to GND
ipp_A|3|//3.5|1|8/20 us
esd_contact_kV|3|12//|1|IEC 61000-4-2 contact discharge''',tlp=(4,2,TLP+', I/O to GND, typical'),tln=(5,0,TLP+', GND to I/O, typical'),cj=(4,1,0,'I/O to GND, typical'),gaps=dict(ppk_W='No pulse power rating.',tj_max_C='Only the ambient temperature range is given (-55 to 150 C).'),
    notes=['Pins 1 and 6 are one line and pins 3 and 4 the other: route the data lines through the package.'],family='Nexperia PESD2ETH-AD, rail-to-rail ESD protection diodes with supply clamp')('PESD2ETH-ADX')
sheet('Nexperia','C503418','PUSB3FR4, 12 July 2018',lcsc=True,package='SOT1176',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),what='four-line 0.29 pF ESD protector for USB 3.2, HDMI and DisplayPort',rows='''vrwm_V|3|//3.3|1|input voltage rating
vbr_V|3|5.5/9/|1|1 mA, before the snapback
vbr_at_mA|3|/1/|1|
vhold_V|3|/1.5/|1|1 A, 100 ns TLP, after the snapback
ir_uA|3|/1/100|1e-3|1.5 V
vf_V|3|/0.7/|1|1 mA
vf_at_A|3|/1/|1e-3|
cj_pF|3|/0.29/0.34|1|I/O to GND, 1.5 V, 1 MHz
cj_at_V|3|/1.5/|1|
rdyn_ohm|3|/0.27/|1|100 ns TLP, positive
rdyn_negative_ohm|3|/0.27/|1|100 ns TLP, negative
vclamp_8_20us_V|3|/3/|1|5 A, 8/20 us, I/O to GND
ipp_A|3|//7|1|8/20 us
esd_contact_kV|3|15//|1|IEC 61000-4-2 contact discharge''',tlp=(7,1,TLP+', I/O to GND, typical'),tln=(7,2,TLP+', GND to I/O, typical'),cj=(4,1,((0.,.359),(.5,.312),(1.,.297),(1.5,.29),(2.,.285),(3.,.278),(5.,.271)),'I/O to GND, typical; the figure is relative to 0 V and was scaled to the 0.29 pF typical at 1.5 V of the table'),
    gaps=dict(ppk_W='No pulse power rating.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'),
    notes=['The part snaps back to about 1.5 V once it triggers: do not put it on a line whose DC source can hold it there.'],family='Nexperia PUSB3FR4, snapback ESD protection array')('PUSB3FR4Z')
_tsop = dict(lcsc=True,package='SOT457',net=rails('1 3 4 6','2','5'))
_noc = dict(vclamp_V='The sheet gives no clamping voltage.',vclamp_at_A='The sheet gives no clamping voltage.',vclamp_vs_ipp='The sheet gives no clamping voltage.',rdyn_ohm='Not given.',cj_vs_vr='The sheet draws none.')
sheet('Nexperia','C96236','PRTR5V0U4D, 14 April 2023',**_tsop,what='four-line 1 pF ESD protector with supply clamp',rows='''vrwm_V|3|//5.5|1|input voltage
vbr_V|3|6//9|1|1 mA, VCC to GND
vbr_at_mA|3|/1/|1|
ir_uA|3|//100|1e-3|3 V, I/O to GND
vf_V|3|/0.7/|1|current not given
cj_pF|3|/1/|1|I/O to GND, 0 V, VCC = 3 V, 1 MHz
cj_supply_pF|3|/40/|1|VCC to GND, VCC = 3 V, 1 MHz
esd_contact_kV|3|8//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction''',gaps=dict(_noc,ipp_A='No surge current rating.',ppk_W='No pulse power rating.'),family='Nexperia PRTR5V0U4D, rail-to-rail ESD protection diodes with supply clamp')('PRTR5V0U4D,125')
sheet('Nexperia','C282546','IP4220CZ6, Rev. 5, 8 July 2011',**_tsop,what='four-line 1 pF ESD protector with supply clamp for two USB 2.0 ports',rows='''vrwm_V|2|//5.5|1|input voltage rating
vbr_V|3|6//9|1|1 mA, pin 5 to pin 2
vbr_at_mA|3|/1/|1|
ir_uA|3|//100|1e-3|3 V, I/O to GND
vf_V|3|/0.7/|1|current not given
cj_pF|3|/1.0/|1|I/O to GND, 0 V, VP = 3 V, 1 MHz
cj_supply_pF|3|/40/|1|pin 5 to pin 2, VP = 3 V, 1 MHz
esd_contact_kV|2|8//|1|IEC 61000-4-2 contact discharge''',gaps=dict(_noc,ipp_A='No surge current rating.',ppk_W='No pulse power rating.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'),family='Nexperia IP4220CZ6, rail-to-rail ESD protection diodes with supply clamp')('IP4220CZ6,125')
sheet('Nexperia','C455086','IP4234CZ6, Rev. 3.0, 31 January 2018',**dict(_tsop,package='SOT457X',net=rails('1 3 4 6','2','5',names={'1':'I/O channel 1, first pin','3':'I/O channel 1, second pin','4':'I/O channel 2, second pin','6':'I/O channel 2, first pin'})),what='two-line 3.1 pF ESD protector with series resistor and supply clamp for USB 2.0',rows='''vrwm_V|2|//5.5|1|input voltage rating
vbr_V|3|6//9|1|1 mA, pin 5 to pin 2
vbr_at_mA|3|/1/|1|
ir_uA|3|//100|1e-3|3 V, I/O to GND
vf_V|3|/0.7/|1|current not given
cj_pF|3|/3.1/3.8|1|I/O to GND, 0 V, VCC = 3 V, 1 MHz
cj_supply_pF|3|/40/|1|pin 5 to pin 2, VCC = 3 V, 1 MHz
r_series_ohm|3|/0.5/|1|between the two pins of a channel
ipp_A|2|//15|1|8/20 us, IEC 61000-4-5
ppk_W|2|//100|1|8/20 us
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge''',gaps=dict(_noc,tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'),
    notes=['Pins 1 and 3 are one line and pins 6 and 4 the other, each with 0.5 ohm between its two pins inside the package; the topology has the steering diodes at every pin and leaves the resistor out. Route the data lines through the package.'],family='Nexperia IP4234CZ6, rail-to-rail ESD protection diodes with series resistors')('IP4234CZ6,125')
_ud = sheet('Nexperia','C552526','PESDxS5UD series, Rev. 02, 7 December 2006',lcsc=True,package='SOT457',net=lines('1 3 4 5 6','2'),what='five-line {v} V common-anode ESD protection array in SOT457',family='Nexperia PESDxS5UD, fivefold ESD protection diode array',rows='''vrwm_V|4|//{v}|1|
vbr_V|4|{b}|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/{i}|1e-3|{v} V
cj_pF|5|/{c}|1|0 V, 1 MHz
rdif_5mA_ohm|5|//25|1|5 mA
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//200|1|8/20 us
esd_contact_kV|3|{e}//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction''',gaps=dict(rdyn_ohm=_rd))
for _m,_v,_b,_i,_c0,_ipp,_e,_cl,_cj in (('3V3','3.3','5.3/5.6/5.9','300/800','215/300','20','30',((1,'8'),(20,'12')),(1,0)),('5V0','5','6.4/6.8/7.2','80/200','165/220','20','30',((1,'8'),(20,'13')),(1,1)),('12V','12','12.5/14.5/16','0.05/15','73/100','10','30',((1,'17'),(10,'24')),(2,0)),
        ('15V','15','17/18/19','0.05/15','60/90','6','30',((1,'22'),(6,'33')),(2,1)),('24V','24','25.5/27/29','0.05/15','45/70','4','23',((1,'33'),(4,'52')),(2,2))):
    _ud(f'PESD{_m}S5UD,115',col=dict(v=_v,b=_b,i=_i,c=_c0,ipp=_ipp,e=_e),clamp=[5,_mx,'max',*_cl],cj=(6,*_cj,'typical'))
_ug = sheet('Nexperia','C70500','PESDxL4UF; PESDxL4UG; PESDxL4UW, Rev. 04, 28 February 2008',lcsc=True,package='SOT353N',net=lines('1 3 4 5','2'),what='four-line {v} V common-anode low-capacitance ESD protection array in SOT353',family='Nexperia PESDxL4, low capacitance quadruple ESD protection diode array',rows='''vrwm_V|5|//{v}|1|
vbr_V|5|{b}|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/{i}|1e-3|{v} V
cj_pF|6|/{c}|1|0 V, 1 MHz
rdif_1mA_ohm|6|//{rd}|1|1 mA
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//30|1|8/20 us
esd_contact_kV|4|20//|1|IEC 61000-4-2 contact discharge
tj_max_C|4|//150|1|junction''',gaps=dict(rdyn_ohm=_rd))
_ug('PESD3V3L4UG,115',col=dict(v='3.3',b='5.32/5.6/5.88',i='75/300',c='22/28',ipp='3.0',rd='200'),clamp=[6,_mx,'max',(1,'8'),(3,'12')],cj=(7,3,0,'typical'))
_ug('PESD5V0L4UG,115',col=dict(v='5.0',b='6.46/6.8/7.14',i='5/25',c='16/19',ipp='2.5',rd='100'),clamp=[6,_mx,'max',(1,'10'),(2.5,'13')],cj=(7,3,1,'typical'))
# Nexperia PTVS: 400 W and 600 W (10/1000 us) supply clamps, two tables of one layout
_ptvs = '3.3 5.0 6.0 6.5 7.0 7.5 8.0 8.5 9.0 10 11 12 13 14 15 16 17 18 20 22 24 26 28 30 33 36 40 43 45 48 51 54 58 60 64'.split()
_ptb = dict(zip(_ptvs,('5.20/5.60/6.00 5/600 8.0,6.40/6.70/7.00 5/400 9.2,6.67/7.02/7.37 5/400 10.3,7.22/7.60/7.98 5/250 11.2,7.78/8.20/8.60 3/100 12.0,8.33/8.77/9.21 0.2/50 12.9,8.89/9.36/9.83 0.03/25 13.6,9.44/9.92/10.40 0.01/10 14.4,10.00/10.55/11.10 0.005/5 15.4,'
    '11.10/11.70/12.30 0.005/2.5 17.0,12.20/12.85/13.50 0.005/2.5 18.2,13.30/14.00/14.70 0.005/2.5 19.9,14.40/15.15/15.90 0.001/0.1 21.5,15.60/16.40/17.20 0.001/0.1 23.2,16.70/17.60/18.50 0.001/0.1 24.4,17.80/18.75/19.70 0.001/0.1 26.0,18.90/19.90/20.90 0.001/0.1 27.6,20.00/21.00/22.10 0.001/0.1 29.2,'
    '22.20/23.35/24.50 0.001/0.1 32.4,24.40/25.60/26.90 0.001/0.1 35.5,26.70/28.10/29.50 0.001/0.1 38.9,28.90/30.40/31.90 0.001/0.1 42.1,31.10/32.80/34.40 0.001/0.1 45.4,33.30/35.10/36.80 0.001/0.1 48.4,36.70/38.70/40.60 0.001/0.1 53.3,40.00/42.10/44.20 0.001/0.1 58.1,44.40/46.80/49.10 0.001/0.1 64.5,'
    '47.80/50.30/52.80 0.001/0.1 69.4,50.00/52.65/55.30 0.001/0.1 72.7,53.30/56.10/58.90 0.001/0.1 77.4,56.70/59.70/62.70 0.001/0.1 82.4,60.00/63.15/66.30 0.001/0.1 87.1,64.40/67.80/71.20 0.001/0.1 93.6,66.70/70.20/73.70 0.001/0.1 96.8,71.10/74.85/78.60 0.001/0.1 103.0').split(',')))
_ps = '''vrwm_V|{p}|//{v}|1|
vbr_V|{p}|{b}|1|{at} mA
vbr_at_mA|{p}|/{at}/|1|
ir_uA|{p}|/{i}|1|{v} V
ipp_A|{p}|//{ipp}|1|10/1000 us
ppk_W|{pp}|//{w}|1|10/1000 us
ifsm_A|3|//{ifsm}|1|8.3 ms half sine
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|junction
theta_ja_K_W|{tp}|//{ja}|1|FR4, single-sided copper, standard footprint
theta_jsp_K_W|{tp}|//{jsp}|1|to the solder point'''
_ptv = sheet('Nexperia','C478011','PTVSxS1UR series, Rev. 3, 10 January 2011',lcsc=True,package='SOD123W',net=one(),rows=_ps,what='{v} V {w} W unidirectional TVS diode in SOD123W',family='Nexperia PTVSxS1UR, 400 W unidirectional transient voltage suppressor',gaps=dict(rdyn_ohm=_slope,cj_pF='The sheet gives no capacitance.',cj_vs_vr='The sheet gives no capacitance.'))
_ptp = sheet('Nexperia','C461181','PTVSxP1UP series, Rev. 2, 6 January 2011',lcsc=True,package='SOD128',net=one(),rows=_ps,what='{v} V {w} W unidirectional TVS diode in SOD128',family='Nexperia PTVSxP1UP, 600 W unidirectional transient voltage suppressor',gaps=dict(rdyn_ohm=_slope,cj_pF='No table value, and Figure 4 (p. 6) draws only the 5.0, 12, 24 and 64 V types.',cj_vs_vr='Figure 4 (p. 6) draws only the 5.0, 12, 24 and 64 V types.'))
_ptj = {'5.0':0,'12':1,'24':2,'64':3}
_ips = '43.8 43.5 38.8 35.7 33.3 31.0 29.4 27.8 26.0 23.5 22.0 20.1 18.6 17.2 16.4 15.4 14.5 13.7 12.3 11.3 10.3 9.5 8.8 8.3 7.5 6.9 6.2 5.8 5.5 5.2 4.9 4.6 4.3 4.1 3.9'.split()
_ipp1 = '75.0 65.2 58.3 53.6 50.0 46.5 44.1 41.7 39.0 35.3 33.0 30.2 27.9 25.9 24.6 23.1 21.7 20.5 18.5 16.9 15.4 14.3 13.2 12.4 11.3 10.3 9.3 8.6 8.3 7.8 7.3 6.9 6.4 6.2 5.8'.split()
for _n,_v in enumerate(_ptvs):
    _b,_i,_vc = _ptb[_v].split()
    _t = _v.replace('.','V') if '.' in _v else _v+'V'
    _k = dict(v=_v,b=_b,i=_i,at='10' if _n<5 else '1')
    _ptv(f'PTVS{_t}S1UR,115',col=dict(_k,p=4 if _n<13 else 5,ipp=_ips[_n],w='350' if _n==0 else '400',pp=3,ifsm='50',tp=4,ja='220',jsp='18'),clamp=[4 if _n<13 else 5,'10/1000 us pulse, maximum; the first point is the typical breakdown voltage','max',(float(_ips[_n]),_vc)])
    _ptp(f'PTVS{_t}P1UP,115',col=dict(_k,p=4 if _n<27 else 5,ipp=_ipp1[_n],w='600',pp=3,ifsm='100',tp=3,ja='200',jsp='12'),**(dict(cj=(6,3,_ptj[_v],'1 MHz, 25 C, Figure 4, drawn from 1 V up',1.,'line vertices read from the PDF vectors between the printed ends of the logarithmic axes, about 2 %'),gaps=dict(rdyn_ohm=_slope,cj_pF='No table value; Figure 4 (cj_vs_vr) starts at 1 V.')) if _v in _ptj else {}),clamp=[4 if _n<27 else 5,'10/1000 us pulse, maximum; the first point is the typical breakdown voltage','max',(float(_ipp1[_n]),_vc)])
_9x = sheet('onsemi','esd9x3.3st5g','ESD9X3.3ST5G/D, February 2024, Rev. 10',family='onsemi ESD9X, unidirectional ESD protection diode',package='SOD923',net=one(),what='{v} V unidirectional ESD protection diode in SOD-923',rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//{ir}|1|{v} V
vf_V|2|//1.1|1|10 mA
vf_at_A|2|/10/|1e-3|
cj_pF|2|/{c}/|1|0 V, 1 MHz
ipp_A|2|//{ipp}|1|8/20 us
ppk_W|2|/{w}/|1|8/20 us, printed as typical
pd_W|1|//150|1e-3|FR-5 board, 25 C ambient
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//150|1|''',gaps=dict(rdyn_ohm='Not in the table.',cj_vs_vr='The sheet has no capacitance figure.'))
for _v,_lo,_ir,_ipp,_vm,_w,_c in (('3.3','5.0','2.5','9.8','10.4','102','80'),('5.0','6.2','1.0','8.7','12.3','107','65'),('7.0','7.5','0.1','4.0','25','100','65'),('12','13.5','1.0','5.9','23.7','140','30')):
    _9x(f'ESD9X{_v}ST5G',**({} if _v=='7.0' else dict(library=f'esd9x{_v}st5g')),col=dict(v=_v,lo=_lo,ir=_ir,ipp=_ipp,w=_w,c=_c),clamp=[2,SURGE+', maximum; the first point is the minimum breakdown voltage','max',(float(_ipp),_vm)])

# onsemi
sheet('onsemi','nup2105l','NUP2105L/D, December 2026, Rev. 13',package='SOT23',what='24 V two-line bidirectional CAN bus protector',net=lines('1 2','3','bidirectional',names={'1':'CAN_H (line 1)','2':'CAN_L (line 2)'}),rows='''vrwm_V|2|//24|1|the sheet prints it as a minimum
vbr_V|2|26.2//32|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/1.5/100|1e-3|24 V
rdyn_ohm|2|/1/|1|TLP
cj_pF|2|/26/30|1|line to GND, 0 V, 1 MHz
ipp_A|1|//8.0|1|8/20 us
ppk_W|1|//350|1|8/20 us, per line
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//150|1|''',clamp=[2,SURGE+', typical','typ',(5,'33'),(8,'37')],limit=('8','44'),cj=(3,1,1,'line to GND, 1 MHz, 25 C, typical'),tlp=(4,4,TLP+', typical'),spice='nup2105l')('NUP2105LT1G')
_srv = '''vrwm_V|2|//5.0|1|
vbr_V|2|6.0//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//5.0|1|5 V
cj_pF|2|/3.0/5.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/1.5/3.0|1|I/O to I/O, 0 V, 1 MHz
'''
_srvgap = dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.')
sheet('onsemi','srv05-4','SRV05-4/D, October 2024, Rev. 4',package='TSOP6',what='four-line 3 pF ESD and surge protector with supply clamp',net=rails('1 3 4 6','2','5'),rows=_srv+'''ipp_A|1|//12|1|8/20 us
ppk_W|1|//300|1|8/20 us, pin 5 to pin 2
esd_contact_kV|1|30000//|1e-3|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//125|1|''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12.5'),(5,'17.5')],cj=(4,0,0,'I/O to GND, typical'),cll=(4,0,1,'I/O to I/O, typical'),surge=(4,1,SURGE+', typical'),gaps=_srvgap)('SRV05-4MR6T1G')
sheet('onsemi','nup4201mr6','NUP4201MR6/D, 2009',package='TSOP6',what='four-line 3 pF ESD and surge protector with supply clamp',net=rails('1 3 4 6','2','5'),rows=_srv+'''ipp_A|2|//25|1|8/20 us, pin 5 to pin 2
ppk_W|1|//500|1|8/20 us, pin 5 to pin 2
vclamp_supply_8A_V|2|//20|1|8 A, 8/20 us, pin 5 to pin 2
esd_contact_kV|1|20000//|1e-3|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|''',clamp=[2,SURGE+', any I/O pin; the first point is the minimum VBR at 1 mA, maximum at 1 A','max',(1,'16.6')],cj=(4,1,0,'I/O to GND, typical'),cll=(4,1,1,'I/O to I/O, typical'),
    gaps=_srvgap,supplyfig=(4,2,SURGE+', pin 5 to pin 2, typical'),notes=['The sheet limits a line at 1 A to 16.6 V but the supply pin at 5 A to 12.5 V; its Figure 8 (vclamp_supply_vs_ipp) is of the supply clamp alone.'])('NUP4201MR6T1G')
_4114 = sheet('onsemi','nup4114','NUP4114/D, December 2021, Rev. 8',rows='''vrwm_V|2|//5.5|1|
vbr_V|2|5.5/6.5/|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5.5 V
cj_pF|2|//0.6|1|I/O to GND, 0 V, 1 MHz; the front page calls it typical
cj_line_line_pF|2|//0.3|1|I/O to I/O, 0 V, 1 MHz
vclamp_supply_8A_V|2|/9.2/10|1|8 A, 8/20 us, pin 5 to pin 2
ipp_A|2|//12|1|8/20 us, pin 5 to pin 2
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|''',net=rails('1 3 4 6','2','5'),clamp=[2,SURGE+', I/O to GND, typical at 1 A; the first point is the typical VBR at 1 mA','typ',(1,'8.3')],
    gaps=dict(ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',cj_vs_vr=_no['cj_vs_vr']),notes=['A line is specified at 1 A only; the 5 A and 8 A values are of the supply clamp (pin 5 to pin 2).'])
_4114('NUP4114UPXV6T1G',library='nup4114upxv6t1g',package='SOT563',what='four-line 0.6 pF ESD protector with supply clamp in SOT-563')
_4114('NUP4114HMR6T1G',library='nup4114hmr6t1g',package='TSOP6',what='four-line 0.6 pF ESD protector with supply clamp in TSOP-6')
_9b = sheet('onsemi','esd9b','ESD9B/D, January 2023, Rev. 7',package='SOD923',net=both(),rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//{hi}|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//100|1e-3|{v} V
cj_pF|2|/15/|1|0 V, 1 MHz
pd_W|1|//300|1e-3|FR-5 board, 25 C ambient
theta_ja_K_W|1|//400|1|
esd_contact_kV|1|18//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//150|1|''',gaps=dict(ipp_A='Clamping is specified up to 2 A (8/20 us); no rating.',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',cj_vs_vr='The sheet has no capacitance figure.'))
_9b('ESD9B3.3ST5G',what='3.3 V bidirectional ESD protection diode in SOD-923',col=dict(v='3.3',lo='5.0',hi='7.0'),clamp=[2,SURGE+', maxima','max',(1,'10.5'),(2,'11.5')])
_9b('ESD9B5.0ST5G',what='5 V bidirectional ESD protection diode in SOD-923',col=dict(v='5.0',lo='5.8',hi='7.8'),clamp=[2,SURGE+', maxima','max',(1,'12.5'),(2,'15.0')])
_5z = sheet('onsemi','esd5z2.5t1','ESD5Z2.5T1/D, February 2024, Rev. 16',package='SOD523',net=one(),what='{v} V unidirectional ESD protection diode in SOD-523',rows='''vrwm_V|3|//{v}|1|
vbr_V|3|{lo}//|1|1 mA
vbr_at_mA|3|/1.0/|1|
ir_uA|3|//{ir}|1|{v} V
vf_V|3|//1.1|1|10 mA
vf_at_A|3|/10/|1e-3|
cj_pF|3|/{c}/|1|0 V, 1 MHz
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//{w}|1|8/20 us
pd_W|2|//500|1e-3|FR-4 board, 25 C ambient
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|''',gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet has no capacitance figure.'),notes=['VC is typical at 5 A but a maximum at the rated current, so the slope of vclamp_vs_ipp is on the high side.'])
for _v,_lo,_ir,_v5,_vm,_ipp,_w,_c in (('2.5','4.0','6.0','6.5','10.9','11.0','120','145'),('3.3','5.0','0.05','8.4','14.1','11.2','158','105'),('5.0','6.2','0.05','11.6','18.6','9.4','174','80'),
        ('6.0','6.8','0.01','12.4','20.5','8.8','181','70'),('7.0','7.5','0.01','13.5','22.7','8.8','200','65'),('12','14.1','0.01','17','25','9.6','240','55')):
    _5z(f'ESD5Z{_v}T1G',col=dict(v=_v,lo=_lo,ir=_ir,ipp=_ipp,w=_w,c=_c),clamp=[3,SURGE+', typical at 5 A, maximum at the rated current','mixed',(5,_v5),(float(_ipp),_vm)])
_smf = sheet('onsemi','C15879','SMF05C/D, February 2012, Rev. 4',lcsc=True,package='SC88',net=lines('1 3 4 5 6','2'),what='{v} V five-line common-anode TVS array in SC-88',rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//{hi}|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|/{it}/{im}|1|{v} V
cj_pF|2|/{c}/{cm}|1|line to common anode, 0 V, 1 MHz
ipp_A|2|//{ipp}|1|8/20 us
ppk_W|1|//100|1|8/20 us
esd_contact_kV|1|15000//|1e-3|IEC 61000-4-2 contact discharge
tj_max_C|1|-40//125|1|''',gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'))
for _v,_lo,_hi,_it,_im,_ia,_va,_ib,_vb,_c,_cm in (('5.0','6.2','7.2','0.07','5.0','5','9.8','8.0','12.5','80','130'),('12','13.3','15','0.01','0.1','3','21','6.0','23','40','60'),
        ('15','17','19','0.01','1.0','1','23','5.0','29','33','45'),('24','26.7','32','0.01','1.0','1','40','2.5','44','21','25')):
    _smf(f"SMF{_v.replace('5.0','05')}CT1G",**(dict(library='smf05ct1g') if _v=='5.0' else {}),col=dict(v=_v,lo=_lo,hi=_hi,it=_it,im=_im,ipp=_ib,c=_c,cm=_cm),clamp=[2,SURGE+', maxima','max',(float(_ia),_va),(float(_ib),_vb)],
        cj=(3,3,('5.0','12','15','24').index(_v),'line to common anode, 25 C, typical'))
sheet('onsemi','esd7004','ESD7004/D, as served December 2026',library='esd7004mutag',package='UDFN10',what='four-line 0.4 pF ESD protector for USB 3.0 and HDMI',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.5//|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//1.0|1|5 V
cj_pF|2|/0.4/0.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/0.2/0.3|1|I/O to I/O, 0 V, 1 MHz
esd_contact_kV|1|15//|1|IEC 61000-4-2 contact discharge
tj_max_C|1|-55//125|1|''',clamp=[2,TLP+', I/O to GND, typical','typ',(8,'11.4'),(16,'15.6')],negative=[2,TLP+', GND to I/O, typical','typ',(8,'4.5'),(16,'8.1')],tlp=(4,2,TLP+', I/O to GND, typical'),tln=(4,3,TLP+', GND to I/O, typical'),
    cj=(3,1,((0,.332),(.25,.327),(.5,.32),(.75,.313),(1,.309),(1.5,.306),(2,.305),(2.5,.305),(3,.307),(3.5,.31),(4,.312),(4.5,.314),(5,.321),(5.5,.33),(6,.345)),'I/O to GND, typical',1.,
        'middle of the drawn line, whose ripple of up to 0.009 pF is left out: straight fits over 0.8 V of the vertices read from the PDF vectors, axis from the grid lines; about 1 % of full scale'),gaps=dict(ipp_A='No surge current rating; clamping is limited at 1 A (8/20 us, 10 V).',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'))('ESD7004MUTAG')

# Nexperia
sheet('Nexperia','C12333','PRTR5V0U2X, 1 April 2023',lcsc=True,package='SOT143',what='two-line 1 pF USB 2.0 ESD protector with supply clamp',net=rails('2 3','1','4'),rows='''vrwm_V|3|//5.5|1|
vbr_V|4|6//9|1|VCC to GND
ir_uA|4|/{one}/100|1e-3|3 V; the sheet gives "<1" nA typical
vf_V|4|/0.7/|1|no current given
cj_pF|4|/1/1.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|4|/0.6/|1|I/O to I/O, 0 V, 1 MHz
cj_supply_pF|4|/16/|1|VCC to GND, 0 V, 1 MHz
vclamp_negative_V|4|/4/|1|2.2 A out of the line, 8/20 us; magnitude
esd_contact_kV|3|8//|1|IEC 61000-4-2 contact discharge''',col=dict(one='1'),clamp=[4,SURGE+', I/O to GND, typical at 2.5 A; the first point is the middle of the VBR limits plus the 0.7 V diode drop at 1 mA','typ',(2.5,'17')],start=('0.7',),
    cj=(4,2,((0.,1.173),(.5,1.139),(1.,1.105),(1.5,1.085),(2.,1.072),(2.5,1.058),(4.,1.058),(4.5,1.065),(5.,1.078)),'I/O to GND, 1 MHz, typical'),
    cll=(4,3,((0.,.613),(.5,.598),(1.,.576),(1.5,.564),(2.,.558),(2.5,.551),(3.,.547),(3.5,.544),(4.5,.544),(5.,.551)),'I/O to I/O, 1 MHz, typical'),
    gaps=dict(vbr_at_mA='The sheet gives no test current.',ipp_A='No surge current rating: clamping is given at 2.5 A (8/20 us).',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))('PRTR5V0U2X,215')
sheet('Nexperia','C478118','PRTR5V0U2F_PRTR5V0U2K_2, Rev. 02, 19 February 2009',lcsc=True,package='SOT886',what='two-line 1 pF USB 2.0 ESD protector with supply clamp, each line on two pins',
    net=rails('1 6 3 4','2','5',names={'1':'I/O 1','6':'I/O 1','3':'I/O 2','4':'I/O 2'}),rows='''vrwm_V|5|//5.5|1|
vbr_V|5|6//9|1|VCC to GND
ir_uA|5|//100|1e-3|5 V; the sheet gives "<1" nA typical
vf_V|5|/0.7/|1|1 mA
cj_pF|5|/1.0/1.5|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|5|/0.6/|1|I/O to I/O, 0 V, 1 MHz
cj_supply_pF|5|/16/|1|VCC to GND, 0 V, 1 MHz
esd_contact_kV|3|8//|1|IEC 61000-4-2 contact discharge''',
    cj=(5,0,((0.,1.18),(1.,1.11),(2.,1.07),(3.,1.055),(4.,1.055),(5.,1.075)),'I/O to GND, 1 MHz, typical'),
    cll=(5,1,((0.,.61),(1.,.575),(2.,.555),(3.,.545),(4.,.54),(5.,.55)),'I/O to I/O, 1 MHz, typical'),
    gaps=dict(vbr_at_mA='The sheet gives no test current.',vclamp_V='The sheet gives no clamping voltage; the record of PRTR5V0U2X (SOT143B), a sister part, has one.',vclamp_vs_ipp='The sheet gives no clamping voltage.',vclamp_at_A='No clamping voltage is given.',
        ipp_A='No surge current rating.',ppk_W='No pulse power rating.',rdyn_ohm='Not in the table.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'))('PRTR5V0U2F,115')
sheet('Nexperia','C478121','PUSB3F96, Rev. 3, 29 September 2014',lcsc=True,package='SOT1176',what='four-line 0.5 pF USB 3.0 / HDMI 2.0 ESD protector',net=lines('1 2 4 5','3 8',count=10,nc='6 7 9 10'),rows='''vrwm_V|2|//5.5|1|input voltage rating
vbr_V|3|6//|1|1 mA, before the snapback
vbr_at_mA|3|/1/|1|
ir_uA|3|//1|1|3 V
vf_V|3|/0.7/|1|1 mA
cj_pF|3|/0.5/0.6|1|3.3 V, 1 MHz
cj_at_V|3|/3.3/|1|
rdyn_ohm|3|/0.43/|1|100 ns TLP, positive
rdyn_negative_ohm|3|/0.28/|1|100 ns TLP, negative
esd_contact_kV|2|10//|1|IEC 61000-4-2 contact discharge''',clamp=[3,SURGE+', line to GND, typical','typ',(5.2,'4.6')],negative=[3,SURGE+', GND to line, typical','typ',(4.4,'2.2')],
    cj=(4,1,((0.,.617),(.5,.558),(1.,.529),(1.5,.515),(2.,.51),(2.5,.497),(3.,.497),(3.3,.5),(4.,.505),(4.5,.512),(5.,.525)),'line to GND, typical; the figure is relative to 0 V and was scaled to the 0.5 pF typical at 3.3 V of the table'),
    tlp=(8,2,TLP+', line to GND, typical'),tln=(8,3,TLP+', GND to line, typical'),
    gaps=dict(ipp_A='No surge current rating: clamping is given at 5.2 A (8/20 us).',ppk_W='No pulse power rating.',tj_max_C='Only the ambient temperature range is given (-40 to 85 C).'),
    notes=['The part snaps back to about 2.5 V once it triggers: the sheet warns against a line whose DC source can hold it there.'])('PUSB3F96X')
sheet('UMW','C2687121','PESD1CAN, Feb. 2025',lcsc=True,package='UMW23',what='two-line 24 V bidirectional CAN bus ESD protector',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|3|//24|1|
vbr_V|3|25.5/27.6/30.3|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|/0.1/0.5|1|24 V
cj_pF|3|/12/15|1|0 V, 1 MHz
ipp_A|2|//3|1|8/20 us
ppk_W|2|//200|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//125|1|''',clamp=[3,SURGE+', maximum','max',(3,'70')],gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.'))('PESD1CAN(UMW)')
sheet('Bourns','C404012','CDSOT23-SM712, REV. 01/18',lcsc=True,package='BOURNS23',what='two-line RS-485 surge protector, +12 V and -7 V',net=lines('1 2','3','bidirectional'),rows='''vrwm_V|1|//12.0|1|line above GND
vrwm_negative_V|1|//7.0|1|line below GND; magnitude
vbr_V|1|13.3//|1|1 mA, line above GND
vbr_negative_V|1|7.5//|1|1 mA, line below GND; magnitude
vbr_at_mA|1|/1/|1|
ir_uA|1|//1.0|1|12 V, line above GND
ir_negative_uA|1|//20.0|1|7 V, line below GND
cj_pF|1|/75/|1|0 V, 1 MHz
ipp_A|1|//17|1|8/20 us
ppk_W|1|//400|1|8/20 us
esd_contact_kV|1|30//|1|IEC 61000-4-2 contact discharge; the sheet prints 8 min, 30 max
tj_max_C|1|-55//150|1|operating temperature''',clamp=[1,SURGE+', line above GND, maxima','max',(1,'19'),(5,'20'),(17,'26')],negative=[1,SURGE+', line below GND, maxima','max',(1,'11'),(5,'12'),(17,'14')],
    gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.'))('CDSOT23-SM712')
MDDSMF = '''5.0 5 6.4 7 10 400 9.2 21.7
6.0 6 6.67 7.37 10 400 10.3 19.4
6.5 6.5 7.22 7.98 10 250 11.2 17.9
7.0 7 7.78 8.6 10 100 12 16.7
7.5 7.5 8.33 9.21 1 50 12.9 15.5
8.0 8 8.89 9.83 1 25 13.6 14.7
8.5 8.5 9.44 10.4 1 10 14.4 13.9
9.0 9 10 11.1 1 5 15.4 13
10 10 11.1 12.3 1 2.5 17 11.8
11 11 12.2 13.5 1 2.5 18.2 11
12 12 13.3 14.7 1 2.5 19.9 10.1
13 13 14.4 15.9 1 1 21.5 9.3
14 14 15.6 17.2 1 1 23.2 8.6
15 15 16.7 18.5 1 1 24.4 8.2
16 16 17.8 19.7 1 1 26 7.7
17 17 18.9 20.9 1 1 27.6 7.2
18 18 20 22.1 1 1 29.2 6.8
20 20 22.2 24.5 1 1 32.4 6.2
22 22 24.4 26.9 1 1 35.5 5.6
24 24 26.7 29.5 1 1 38.9 5.1
26 26 28.9 31.9 1 1 42.1 4.8
28 28 31.1 34.4 1 1 45.4 4.4
30 30 33.3 36.8 1 1 48.4 4.1
33 33 36.7 40.6 1 1 53.3 3.8
36 36 40 44.2 1 1 58.1 3.4
40 40 44.4 49.1 1 1 64.5 3.1
43 43 47.8 52.8 1 1 69.4 2.9
45 45 50 55.3 1 1 72.7 2.8
48 48 53.3 58.9 1 1 77.4 2.6
51 51 56.7 62.7 1 1 82.4 2.4
54 54 60 66.3 1 1 87.1 2.3
58 58 64.4 71.2 1 1 93.6 2.1
60 60 66.7 73.7 1 1 96.8 1.8
64 64 71.1 78.6 1 1 103 1.7
70 70 77.8 86 1 1 113 1.5
75 75 83.3 92.1 1 1 121 1.4
78 78 86.7 95.8 1 1 126 1.4
85 85 94.4 104 1 1 137 1.3
90 90 100 111 1 1 146 1.2
100 100 111 123 1 1 162 1.1'''      # type, stand-off V, VBR min and max V, test current mA, leakage uA, clamping V, peak pulse A: Table 1 on p. 2
for _t,_v,_lo,_hi,_it,_ir,_vc,_ipp in map(str.split,MDDSMF.splitlines()):
    for _two in (False,True):
        sheet('MDD (Microdiode)','C193402','SMF5.0(C)A THRU SMF440(C)A, Rev:2025A5',lcsc=True,package='MDD123',net=both() if _two else one(k='K (cathode band)'),what=f"{_v} V 200 W {'bi' if _two else 'uni'}directional TVS diode in SOD-123FL",rows='''vrwm_V|2|//{v}|1|
vbr_V|2|{lo}//{hi}|1|{it} mA
vbr_at_mA|2|/{it}/|1|
ir_uA|2|//{ir}|1|{v} V
ipp_A|2|//{ipp}|1|10/1000 us pulse
ppk_W|1|//200|1|10/1000 us pulse
pd_W|1|//1.0|1|lead at 75 C
theta_ja_K_W|1|/180/|1|
tj_max_C|1|-55//150|1|'''+('' if _two else '\nifsm_A|1|//20|1|8.3 ms half sine wave'),col=dict(v=_v,lo=_lo,hi=_hi,it=_it,ir=_ir,ipp=_ipp),clamp=[2,'10/1000 us pulse, maxima; the first point is the highest VBR at its test current','max',(float(_it)/1e3,_hi),(float(_ipp),_vc)],
            gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives no ESD rating.',cj_pF='The sheet gives no capacitance.',cj_vs_vr='The sheet gives no capacitance.'))(f"SMF{_t}{'C' if _two else ''}A")
sheet('LRC (Leshan Radio)','C383211','LESD5D5.0CT1G, Rev.O',lcsc=True,package='SOD523',net=one(k='K (cathode band)'),what='5 V unidirectional ESD protection diode in SOD-523',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|5.6//7.8|1|1 mA
vbr_at_mA|2|/1.0/|1|
ir_uA|2|//1|1|5 V
vf_V|2|/0.9/|1|10 mA
vclamp_5A_V|2|/11.6/|1|8/20 us, 5 A
ipp_A|2|//9.4|1|8/20 us
ppk_W|2|//174|1|8/20 us at the highest pulse current; p. 1 says 150 W
cj_pF|2|/15/|1|bias not stated
esd_contact_kV|1|//8|1|IEC 61000-4-2 contact discharge
esd_air_kV|1|//15|1|IEC 61000-4-2 air discharge
tj_max_C|1|//150|1|''',clamp=[2,'8/20 us pulse, maxima; the first point is the highest VBR at its test current','max',(1e-3,'7.8'),(9.4,'18.6')],
    gaps=dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.'),notes=['The footprint is that of the same case outline (SC-79, SOD-523) of onsemi; this sheet prints the same pads.'])('LESD5D5.0CT1G')
for _m,_pk,_io,_g,_n,_w in (('SP0502BAHTG','LF23','1 2','3',3,'0.225'),('SP0503BAHTG','LF143','2 3 4','1',4,'0.225'),('SP0504BAHTG','LF25','1 3 4 5','2',5,'0.225'),('SP0505BAHTG','LF26','1 3 4 5 6','2',6,'0.225'),
        ('SP0506BAATG','LFM8','2 3 4 5 6 7','1 8',8,'0.5'),('SP0502BAJTG','LFC3','1 2','3',3,'0.2'),('SP0504BAJTG','LFC5','1 3 4 5','2',5,'0.2'),('SP0505BAJTG','LFC6','1 3 4 5 6','2',6,'0.2')):
    sheet('Littelfuse','C7074','SP05 series, revised 08/12/15',lcsc=True,package=_pk,what={'2':'two','3':'three','4':'four','5':'five','6':'six'}[_m[5]]+'-line 30 pF common-anode TVS diode array',net=lines(_io,_g,count=_n),rows='''vrwm_V|2|//5.5|1|at 1 uA
vbr_V|2|6.0//8.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//100|1e-3|5 V
vf_V|2|0.4/0.8/1.2|1|10 mA; the sheet prints it negative
cj_pF|2|/30/|1|2.5 V, 1 MHz
cj_at_V|2|/2.5/|1|
rdyn_ohm|2|/1.4/|1|reverse conduction
rdyn_negative_ohm|2|/1.0/|1|forward conduction
pd_W|2|//{w}|1|package dissipation
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//125|1|operating temperature''',col=dict(w=_w),clamp=[2,HBM+', typical','typ',(5.33,'12')],negative=[2,HBM+', typical; the first point is the forward voltage at 10 mA','typ',(.01,'0.8'),(5.33,'8')],cj=(2,0,((0.,49.8),(.25,45.5),(.5,42.5),(1.,38.1),(1.5,35.),(2.,32.6),(3.,29.6),(4.,27.2),(5.,25.1)),'25 C, typical'),
        gaps=dict(ipp_A='No surge current rating.',ppk_W='No pulse power rating.'),
        notes=['The clamping voltages are given for 8 kV of the MIL-STD-883 method 3015 human body model without a current. The 5.33 A here is 8 kV over the 1.5 kohm of that model.'])(_m)
_l5 = sheet('Nexperia','C477992','PESDxL5UF/V/Y, Rev. 02, 8 January 2008',lcsc=True,package='SOT363',net=lines('1 3 4 5 6','2',names={k:f'K (cathode of diode {n})' for n,k in enumerate('13456',1)}),what='{v} V five-line common-anode ESD protection array in SOT363',rows='''vrwm_V|5|//{v}|1|
vbr_V|5|{lo}/{t}/{hi}|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|/{it}/{im}|1e-3|{v} V
cj_pF|6|/{c}/{cm}|1|0 V, 1 MHz
ipp_A|4|//2.5|1|8/20 us
ppk_W|4|//25|1|8/20 us
esd_contact_kV|4|20//|1|IEC 61000-4-2 contact discharge
tj_max_C|4|//150|1|''',clamp=[6,SURGE+', maxima','max',(1,'10'),(2.5,'12')],gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'))
_l5('PESD3V3L5UY,115',col=dict(v='3.3',lo='5.3',t='5.6',hi='5.9',it='75',im='300',c='22',cm='28'),cj=(7,3,0,'1 MHz, 25 C, typical'))
_l5('PESD5V0L5UY,115',col=dict(v='5.0',lo='6.4',t='6.8',hi='7.2',it='5',im='25',c='16',cm='19'),cj=(7,3,1,'1 MHz, 25 C, typical'))
RDIF = 'rdif_1mA_ohm'
_g = dict(rdyn_ohm='The table gives the differential resistance at 1 mA only (rdif_1mA_ohm); the slope of vclamp_vs_ipp gives the resistance under a pulse.')
sheet('Nexperia','C19224','PESD5V0S1BA, 26 April 2024',lcsc=True,package='SOD323',net=both(),what='5 V bidirectional ESD protection diode in SOD323',rows='''vrwm_V|4|//5|1|
vbr_V|4|5.5//9.5|1|1 mA
vbr_at_mA|4|/1/|1|
ir_uA|4|/5/100|1e-3|5 V
rdif_1mA_ohm|4|//50|1|1 mA
cj_pF|4|/35/45|1|0 V, 1 MHz
ipp_A|3|//12|1|8/20 us
ppk_W|3|//130|1|8/20 us
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|''',clamp=[4,SURGE+', maxima','max',(1,'10'),(12,'14')],cj=(4,4,0,'1 MHz, 25 C, typical'),gaps=_g)('PESD5V0S1BA,115')
sheet('Nexperia','C85402','PESD5V0S1UL, 15 January 2020',lcsc=True,package='SOD882',net=one(),what='5 V unidirectional ESD protection diode in DFN1006',rows='''vrwm_V|3|//5|1|
vbr_V|3|6.4/6.8/7.2|1|5 mA
vbr_at_mA|3|/5/|1|
ir_uA|3|/0.1/1|1|5 V
rdif_1mA_ohm|3|//80|1|1 mA
cj_pF|3|/152/200|1|0 V, 1 MHz
ipp_A|2|//15|1|8/20 us
ppk_W|2|//150|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|//150|1|''',clamp=[3,SURGE+', maxima','max',(1,'9'),(15,'20')],cj=(4,3,0,'1 MHz, 25 C, typical'),gaps=_g)('PESD5V0S1UL,315')
_l1 = sheet('Nexperia','C51450','PESDxL1BA series, Rev. 02, 20 August 2009',lcsc=True,package='SOD323',net=both(),what='{v} V bidirectional ESD protection diode in SOD323',rows='''vrwm_V|5|//{v}|1|
vbr_V|5|{lo}/{t}/{hi}|1|5 mA
vbr_at_mA|5|/5/|1|
ir_uA|5|{ir}|{u}|{v} V
rdif_1mA_ohm|6|//{r}|1|1 mA
cj_pF|5|/{c}/|1|0 V, 1 MHz
ipp_A|3|//{ipp}|1|8/20 us
ppk_W|3|//{w}|1|8/20 us
esd_contact_kV|3|{esd}//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|''',gaps=_g)
for _m,_v,_lo,_t,_hi,_ir,_u,_r,_c,_ipp,_w,_esd,_v1,_vm,_f in (('3V3L','3.3','5.8','6.4','6.9','/0.09/2',1,'400','101','18','500','30','8','26',(3,0)),('5V0L','5.0','7.0','7.6','8.2','/0.01/1',1,'80','75','15','500','30','10','33',(3,1)),
        ('12VL','12','14.2','15.9','16.7','//50',1e-3,'200','19','5','200','30','20','37',(4,0)),('15VL','15','17.1','18.9','20.3','//50',1e-3,'225','16','5','200','30','25','44',(4,1)),('24VL','24','25.4','27.8','30.3','//50',1e-3,'300','11','3','200','23','40','70',(4,2))):
    _l1(f'PESD{_m}1BA,115',col=dict(v=_v,lo=_lo,t=_t,hi=_hi,ir=_ir,u=_u,r=_r,c=_c,ipp=_ipp,w=_w,esd=_esd),clamp=[5,SURGE+', maxima','max',(1,_v1),(float(_ipp),_vm)],cj=(7,_f[0],_f[1],'1 MHz, 25 C, typical'))
sheet('Nexperia','C84276','PESD3V3S2UT, 11 April 2023',lcsc=True,package='SOT23N',net=lines('1 2','3',names={'1':'K1 (cathode of diode 1)','2':'K2 (cathode of diode 2)'}),what='3.3 V two-line common-anode ESD protection diode in SOT23',rows='''vrwm_V|4|//3.3|1|
vbr_V|4|5.2/5.6/6|1|5 mA
vbr_at_mA|4|/5/|1|
ir_uA|4|/0.7/2|1|3.3 V
rdif_1mA_ohm|4|//400|1|1 mA
cj_pF|4|/207/300|1|0 V, 1 MHz
ipp_A|3|//18|1|8/20 us
ppk_W|3|//330|1|8/20 us
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//150|1|''',clamp=[4,SURGE+', maxima','max',(1,'7'),(18,'20')],cj=(5,1,0,'1 MHz, 25 C, typical'),gaps=_g)('PESD3V3S2UT,215')
sheet('Nexperia','C552486','PESD2CANFD24V-T, 11 August 2020',lcsc=True,package='SOT23N',net=lines('1 2','3','bidirectional',names={'1':'K1 (line 1)','2':'K2 (line 2)'}),what='24 V two-line bidirectional CAN FD bus protector',rows='''vrwm_V|4|//24|1|
vbr_V|4|25.5/30/35.5|1|10 mA
vbr_at_mA|4|/10/|1|
ir_uA|4|/1/50|1e-3|24 V
rdyn_ohm|4|/0.7/|1|TLP, 10 A
cj_pF|4|/5.2/6|1|2.5 V, 1 MHz
cj_at_V|4|/2.5/|1|
ipp_A|3|//2.6|1|8/20 us
esd_contact_kV|3|23//|1|IEC 61000-4-2 contact discharge
tj_max_C|3|//175|1|''',clamp=[4,SURGE+', typical at 1 A','typ',(1,'33')],tlp=(5,1,TLP+', typical'),gaps=dict(ppk_W='No pulse power rating.'),
    cj=(4,2,((0.,6.37),(.25,6.31),(.5,6.11),(1.,5.67),(1.5,5.4),(2.5,5.01),(4.,4.63),(6.,4.3),(9.,3.97),(12.,3.75),(16.,3.54),(20.,3.39),(23.4,3.28)),
        'line to pin 3, pin 3 at the lower voltage, typical; within 3 % of it the other way round',1.,VERTICES),
    notes=['Pin 3 is the common cathode of the pin table; the graphic symbol and Fig. 3 show each line clamped both ways.'],
    ambiguities=[dict(kind='figure',keys=['cj_vs_vr'],says='p. 4 Fig. 4: the voltage axis contradicts itself. Its ends are -24 and 24 V and its six divisions are equal, 8 V each, but the grid lines at -8 and 8 V are labelled -12 and 12. The curve has 4.07 pF at the line labelled 12 V, and 3.75 pF at 12 V if the axis is linear between its ends.',
        used='the axis linear from -24 to 24 V, the two labels -12 and 12 ignored; the stored voltages would differ if they were right.')])('PESD2CANFD24V-TR')

# Added in the second batch: ESD diodes and arrays of makers that print their own pin diagram
sheet('Born Semiconductor','C314264','PESD5V0S1BBN, Revision 2022-Jan-1-A',lcsc=True,package='BORN523',net=both(),family='Born Semiconductor PESD5V0S1BBN, bidirectional silicon-avalanche ESD protection diode',
    what='5 V bidirectional ESD protection diode in SOD-523',rows='''vrwm_V|2|//5.0|1|
vbr_V|2|6.2/7.2/9.5|1|1 mA
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.5|1|5 V, 25 C
cj_pF|2|/8/10|1|0 V, 1 MHz
cj_at_V|2|/0/|1|
ipp_A|2|//5.0|1|8/20 us
ppk_W|2|//75|1|8/20 us
esd_contact_kV|2|30//|1|IEC 61000-4-2 contact discharge, rating
esd_air_kV|2|30//|1|IEC 61000-4-2 air discharge, rating
tj_max_C|2|-55//150|1|junction''',clamp=[2,SURGE+', typical; the first point is the typical breakdown voltage at its test current','typ',(5,'12')],limit=(5,'15'),surge=(3,3,SURGE+', 25 C, typical'),
    gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws no capacitance figure.'),
    notes=['The sheet prints no pin numbers: the part is a two-terminal bidirectional diode and the pins 1 and 2 of the record are labels only.'])('PESD5V0S1BBN')
sheet('JCET','C70435','CESD3V3AP, C, Mar, 2014',lcsc=True,package='JCET23',net=lines('1 2','3'),family='JCET CESD3V3AP, unidirectional ESD protection diode, common anode',
    what='3.3 V two-diode common-anode ESD protection diode in SOT-23',rows='''vrwm_V|3|//3.3|1|
vbr_V|3|5.0//5.9|1|1 mA
vbr_at_mA|3|/1/|1|
ir_uA|3|//10|1|3.3 V
vf_V|3|//0.9|1|10 mA
vf_at_A|3|/10/|1e-3|
cj_pF|3|/120/|1|0 V, 1 MHz
cj_at_V|3|/0/|1|
ipp_A|2|//16|1|8/20 us
ppk_W|2|//210|1|8/20 us
esd_contact_kV|2|25//|1|IEC 61000-4-2 contact discharge, rating
esd_air_kV|2|25//|1|IEC 61000-4-2 air discharge, rating
tj_max_C|2|//150|1|junction''',clamp=[3,SURGE+', maxima; the first point is the highest breakdown voltage at its test current','max',(16,'13')],
    cj=(4,3,0,'25 C, 1 MHz, typical'),surge=(4,2,SURGE+', 25 C, typical'),
    gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.'),
    notes=['The sheet calls the part a protection diode for one line but draws two diodes, pins 1 and 2 to a common pin 3 (cathodes at pins 1 and 2); the record follows the drawing.'])('CESD3V3AP')
sheet('ProTek Devices','C32677','PSM712, 05094.R8 10/12',lcsc=True,package='PROTEK23',net=lines('1 2','3','bidirectional'),family='ProTek PSM712, asymmetrical TVS array for RS-485, avalanche diodes',
    what='two-line RS-485 surge protector, +12 V and -7 V',rows='''vrwm_V|2|//12.0|1|pins 1 and 2 positive
vrwm_negative_V|2|//7.0|1|pin 3 positive; magnitude
vbr_V|2|13.3//|1|1 mA, pins 1 and 2 positive
vbr_negative_V|2|7.5//|1|1 mA, pin 3 positive; magnitude
vbr_at_mA|2|/1/|1|
ir_uA|2|//1|1|12 V, pins 1 and 2 positive
ir_negative_uA|2|//20|1|7 V, pin 3 positive
cj_pF|2|/75/|1|0 V, 1 MHz, per line
ppk_W|2|//600|1|8/20 us, per line
tj_max_C|2|-55//150|1|printed as operating temperature''',clamp=[2,SURGE+', pins 1 and 2 positive, maxima','max',(1,'19.0'),(30,'30')],negative=[2,SURGE+', pin 3 positive, maxima','max',(1,'11.0'),(34,'17')],
    gaps=dict(rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',cj_vs_vr='The sheet draws none.',ipp_A='The table gives two clamping points of different currents (30 A and 34 A) and no single rating; features quote 24 A (IEC 61000-4-5 level), see the notes.',
        esd_contact_kV='The features say compatible with 8 kV contact and 15 kV air, no stress rating.'),
    pair=dict(page=4,positive=dict(bv=13.3,ibv=1e-6,cjo=123,rs=.4,**{'is':1e-13}),negative=dict(bv=7.5,ibv=20e-6,cjo=146,rs=.28,**{'is':1e-11})),
    ambiguities=[dict(kind='document',keys=['ppk_W','vclamp_vs_ipp'],says='p. 2: the rating is 600 W per line at 8/20 us, while the maximum clamping points of the table are 30 V at 30 A (900 W, pins 1 and 2 positive) and 17 V at 34 A (578 W, pin 3 positive).',used='as printed at the place each value names; nothing is corrected.')])('PSM712-LF-T7')

sheet('ST','C115286','DVIULC6-4SC6, Doc ID 11599 Rev 4, September 2012',lcsc=True,package='SOT236_DVI',net=rails('1 3 4 6','2','5',rail='VBUS'),family='ST DVIULC6-4SC6, ultralow capacitance ESD protection array with supply clamp',
    what='four-line 0.85 pF ESD protector for DVI, HDMI and USB, with supply clamp',rows='''vrwm_V|2|//5|1|leakage test voltage VRM
vbr_V|2|6//|1|1 mA, VBUS to GND
vbr_at_mA|2|/1/|1|
ir_uA|2|//0.5|1|5 V
cj_pF|2|/0.85/1|1|I/O to GND, 0 V, 1 MHz
cj_at_V|2|/0/|1|
cj_line_line_pF|2|/0.42/0.5|1|I/O to I/O, 0 V, 1 MHz
ppk_W|2|//80|1|peak pulse power; the table names no waveform
esd_contact_kV|2|15//|1|IEC 61000-4-2 contact discharge, absolute rating
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge, absolute rating
tj_max_C|2|-40//125|1|operating junction temperature''',clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12'),(5,'17')],
    cj=(3,0,((0.,.56),(4.,.56)),'I/O to GND, 825 MHz, 500 mV rms, VBUS open, 25 C, typical; a flat line in the figure'),
    gaps=dict(ipp_A='No surge current rating: clamping is specified up to 5 A (8/20 us).',rdyn_ohm='Not in the table; the slope of vclamp_vs_ipp gives it.',spice_model='The sheet names no model; none was looked for.'),
    ambiguities=[dict(kind='document',keys=['esd_contact_kV'],says='p. 1 says IEC 61000-4-2 level 4 with 8 kV contact discharge, while Table 1 on p. 2 gives the peak pulse voltage as 15 kV contact.',used='esd_contact_kV holds the 15 kV of Table 1, the absolute rating; level 4 of the standard is 8 kV.'),
        dict(kind='figure',keys=['cj_pF','cj_vs_vr'],says='Table 2 gives 0.85 pF typical (1 MHz) and 0.6 pF (825 MHz) for I/O to GND; Figure 2 draws 0.56 pF flat against voltage at 825 MHz.',used='both, as printed: params hold the table, curves the figure at 825 MHz. Neither is corrected.')])('DVIULC6-4SC6')

sheet('onsemi','C233379','CM1224/D, July 2012, Rev. 5',lcsc=True,package='SOT236_CM',net=rails('1 3 4 6','2','5',rail='VP'),family='onsemi CM1224, low capacitance ESD protection array, steering diodes with supply Zener',
    what='four-channel 0.7 pF ESD protection array with supply Zener, for USB 2.0, HDMI and DVI',rows='''vrwm_V|3|//5.5|1|maximum operating supply voltage VP-VN; the line clamps to the rails
ir_uA|3|/0.1/1.0|1|channel leakage, magnitude, 25 C, VP 5 V, VN 0 V
vf_V|3|0.6/0.8/0.95|1|8 mA, 25 C, top and bottom diode
vf_at_A|3|/8/|1e-3|
cj_pF|3|0.6/0.7/0.8|1|channel to VN, 1 MHz, VP 3.3 V, VIN 1.65 V
cj_at_V|3|/1.65/|1|
vclamp_V|3|/10/|1|positive transient, 8/20 us, 1 A, VP floating, 25 C
vclamp_at_A|3|/1/|1|
vclamp_negative_1A_V|3|/1.8/|1|negative transient magnitude, 8/20 us, 1 A, VP floating, 25 C
rdyn_ohm|3|/1.08/|1|positive transient, 8/20 us, 1 A, any I/O to ground, VP floating
rdyn_negative_ohm|3|/0.66/|1|negative transient, 8/20 us, 1 A, any I/O to ground, VP floating
esd_contact_kV|3|8//|1|IEC 61000-4-2 contact discharge, in system, VP 3.3 V, 25 C''',
    cj=(4,0,((0.,.87),(.5,.82),(1.,.82),(1.5,.84),(2.,.87),(2.5,.93),(3.,1.01),(3.3,1.11)),'channel to VN, 1 MHz, VP 3.3 V with 0.1 uF between VP and VN, 25 C, typical; the figure is an embedded picture'),
    gaps=dict(vbr_V='The sheet prints no breakdown voltage of the supply Zener.',vbr_at_mA='No breakdown test current: see vbr_V.',ipp_A='No surge current rating: clamping is given at 1 A (8/20 us).',ppk_W='No pulse power rating.',
        tj_max_C='Only the operating temperature range is given (-40 to 85 C).',vclamp_vs_ipp='The sheet gives one clamping point per polarity (1 A) and no clamping figure.',spice_model='The sheet names no model; none was looked for.'),
    ambiguities=[dict(kind='figure',keys=['cj_pF','cj_vs_vr'],says='Table 4 gives 0.7 pF typical for the channel capacitance at 1 MHz, VP 3.3 V, VIN 1.65 V; the first figure of p. 4 (Typical Variation of CIN vs VIN, same conditions with a 0.1 uF capacitor between VP and VN) reads about 0.85 pF at 1.65 V.',used='both, as printed: params hold the table, curves the figure. Neither is corrected.')],
    notes=['Pins 1, 3, 4 and 6 are channels 1 to 4, pin 2 is VN (ground) and pin 5 is VP.'])('CM1224-04SO')

sheet('AOS','C20266652','AOZ8846DT-05, Rev. 1.0 March 2018',lcsc=True,package='DFN5_AOS',net=lines('1 3 4 5','2',count=5),family='AOS AOZ8846DT-05, 4-channel ultra-low capacitance TVS array, steering diodes with internal TVS',
    what='four-channel 0.3 pF ESD protection array for HDMI 2.0 and USB 3.1 in DFN-5',rows='''vrwm_V|3|//5|1|I/O pin to ground
vbr_V|3|6/9/11|1|100 uA, I/O pin to ground
vbr_at_mA|3|/100/|1e-3|
ir_uA|3|//100|1e-3|3.3 V, I/O pin to ground
vf_V|3|/0.85/|1|15 mA
vf_at_A|3|/15/|1e-3|
vclamp_3A_V|3|/4/|1|8/20 us, 3 A, I/O pin to ground, typical
cj_pF|3|/0.3/0.4|1|I/O pin to ground, 0 V, 1 MHz
cj_at_V|3|/0/|1|
cj_line_line_pF|3|/0.15/|1|I/O pin to I/O pin, 0 V, 1 MHz
rdyn_ohm|3|/0.75/|1|100 ns TLP, 4 to 16 A, positive
rdyn_negative_ohm|3|/0.40/|1|100 ns TLP, -4 to -16 A
ipp_A|1|//3|1|8/20 us; feature statement (IEC 61000-4-5), no stress rating table
esd_contact_kV|2|12//|1|IEC 61000-4-2 contact discharge, rating
esd_air_kV|2|15//|1|IEC 61000-4-2 air discharge, rating
tj_max_C|2|-40//125|1|operating junction temperature''',clamp=[3,TLP+', I/O to GND, typical','typ',(4,'4'),(16,'13')],limit=(16,'15'),negative=[3,TLP+', GND to I/O, typical','typ',(4,'3'),(16,'8')],
    tlp=(4,0,TLP+', I/O to GND, typical',((2,2.5),(4,3.5),(6,5.6),(8,8.5),(10,10.1),(12,11.1),(14,11.9),(16,12.7))),tln=(4,1,TLP+', GND to I/O, typical',((2,2.4),(4,3.2),(6,3.9),(8,4.8),(10,5.6),(12,6.5),(14,7.2))),
    cj=(4,2,((0.,.32),(.5,.28),(1.,.25),(1.5,.236),(2.,.229),(3.,.219),(4.,.216),(5.,.216)),'I/O to GND, 1 MHz, typical; the figure is an embedded picture'),
    gaps=dict(ppk_W='No pulse power rating.',spice_model='The sheet names no model; none was looked for.'),
    notes=['The figures of p. 4 are embedded pictures: figvec.figures finds no figure on that page with default settings, dashes=True or ribbons=True. TLP and capacitance curves were read from the rendered page by pixel position against the printed grid.','The eight steering diodes of the drawing meet at an internal node with the TVS to pin 2: each channel clamps to VN like an avalanche diode in series with a forward diode; the node has no pin.','The part snaps back: it breaks down at 9 V typical but then holds about 1.5 to 4 V, below the 5 V stand-off voltage. Do not put it on a line whose DC source can hold it there.'])('AOZ8846DT-05')

sheet('Nexperia','C15771','PESD1CAN, Rev. 04, 15 February 2008',lcsc=True,package='SOT23_NXPDS',net=lines('1 2','3','bidirectional'),family='Nexperia PESD1CAN, CAN bus ESD protection diode, bidirectional two-line array',
    what='24 V two-line bidirectional CAN bus ESD protection diode in SOT23',rows='''vrwm_V|4|//24|1|per diode
vbr_V|4|25.4/27.8/30.3|1|5 mA
vbr_at_mA|4|/5/|1|
ir_uA|4|//50|1e-3|24 V
rdif_1mA_ohm|4|//300|1|1 mA
cj_pF|4|/11/17|1|0 V, 1 MHz
cj_at_V|4|/0/|1|
ipp_A|2|//3|1|8/20 us, pin 1 or 2 to pin 3
ppk_W|2|//200|1|8/20 us, pin 1 or 2 to pin 3
esd_contact_kV|3|23//|1|IEC 61000-4-2 contact discharge, rating, ten pulses
tj_max_C|2|//150|1|junction temperature''',clamp=[4,SURGE+', pin 1 or 2 to pin 3, maxima','max',(1,'40'),(3,'70')],cj=(5,3,0,'1 MHz, 25 C, typical'),gaps=_g,
    ambiguities=[dict(kind='document',keys=['vbr_V','vrwm_V'],says='p. 2: the pinning table calls pins 1 and 2 cathodes and pin 3 the common cathode, while the symbol draws two diodes back to back between each of pins 1 and 2 and pin 3, and Fig 6 is for a bidirectional diode.',used='the topology follows the symbol and Fig 6: each line is bidirectional against pin 3.')])('PESD1CAN,215')
sheet('Nexperia','C75176','PESD2CAN, Rev. 2, 27 September 2012',lcsc=True,package='SOT23_NXPDS',net=lines('1 2','3','bidirectional'),family='Nexperia PESD2CAN, CAN bus ESD protection diode, bidirectional two-line array, AEC-Q101',
    what='24 V two-line bidirectional CAN bus ESD protection diode in SOT23',rows='''vrwm_V|5|//24|1|per diode
vbr_V|5|26.2/28/30.3|1|1 mA
vbr_at_mA|5|/1/|1|
ir_uA|5|//10|1e-3|24 V
rdif_1mA_ohm|5|//300|1|1 mA
cj_pF|5|/25/30|1|0 V, 1 MHz
cj_at_V|5|/0/|1|
ipp_A|3|//5|1|8/20 us, pin 1 or 2 to pin 3
ppk_W|3|//230|1|8/20 us, pin 1 or 2 to pin 3
esd_contact_kV|3|30//|1|IEC 61000-4-2 contact discharge, rating, ten pulses
tj_max_C|3|//150|1|junction temperature''',clamp=[5,SURGE+', pin 1 or 2 to pin 3, maxima','max',(1,'34'),(5,'41')],cj=(6,0,3,'1 MHz, 25 C (curve 4 of the figure), typical'),gaps=_g,
    ambiguities=[dict(kind='document',keys=['vbr_V','vrwm_V'],says='p. 2: the pinning table calls pins 1 and 2 cathodes and pin 3 the common cathode, while the symbol draws two diodes back to back between each of pins 1 and 2 and pin 3, and Fig 8 is for a bidirectional diode.',used='the topology follows the symbol and Fig 8: each line is bidirectional against pin 3.')])('PESD2CAN,215')

# ProTek
sheet('ProTek Devices','C85364','05150.R16 4/16',lcsc=True,package='SOT236P',what='four-line 3.5 pF ESD and surge protector with supply clamp',net=rails('1 3 4 6','2','5',rail='REF'),rows='''vrwm_V|2|//5.0|1|
vbr_V|2|6.0//|1|1 mA, pin 5 to pin 2
vbr_at_mA|2|/{one}/|1|
ir_uA|2|//5|1|5 V
cj_pF|2|/3.5/5.0|1|I/O to GND, 0 V, 1 MHz
cj_line_line_pF|2|/2.5/4.0|1|I/O to I/O, 0 V, 1 MHz
ipp_A|2|//30|1|8/20 us, pin 5 to pin 2
ppk_W|2|//500|1|8/20 us
esd_contact_kV|1|8//|1|IEC 61000-4-2 contact discharge
tj_max_C|2|-55//150|1|printed as operating temperature''',col=dict(one='1'),clamp=[2,SURGE+', any I/O pin to GND, maxima','max',(1,'12.0'),(5,'15.0')],
    model=dict(page=5,low=dict(bv=200,cjo=3,rs=.31,m=.33,vj=.6,**{'is':1e-13}),high=dict(bv=200,cjo=3,rs=.31,m=.33,vj=.6,**{'is':1e-13}),zener=dict(bv=6.0,cjo=230,rs=.014,m=.33,vj=.6,ibv=1e-6,**{'is':1e-11}),r_io=0.,r_gnd=0.,l_io=0.,l_gnd=.7),
    gaps=_srvgap|dict(cj_vs_vr='The sheet has no capacitance figure.'))('SRV05-4-P-T7')


# axis ends of figures whose labels figvec cannot read: powers of ten with a raised digit
ENDS = {('C461181',6):{(6,400,450):(('log!',1,100),('log!',10,1e4))}}


def curve(pdf,spec,k=1.):
    page,index,rank = spec[:3]
    fig = figvec.figures(str(pdf),page,tol=.006,crossing=True,ends=ENDS.get((pdf.stem,page)))[index]
    if 'limits' not in fig:
        raise ValueError(f'p. {page} figure {index}: {fig.get("error")}')
    return fig,rank


def capacitance(pdf,spec,scale=1.):
    if isinstance(spec[2],tuple):                       # read by eye from the rendered page
        return [list(q) for q in spec[2]]
    fig,rank = curve(pdf,spec)
    cs = figcurves.curves(fig,.2)
    if not cs:                                  # drawn with too few vertices for the curve finder
        cs = [t['points'] for t in fig['traces']]
    if not cs:
        raise ValueError(f'p. {spec[0]}: no curve')
    lift = lambda c:[(x,y*scale) for x,y in c]
    cs = sorted(cs,key=lambda c:-np.mean([y for _,y in c]))
    pts = lift(figcurves.thin(cs[rank],fig,most=30)[0] if len(cs[rank])>30 else cs[rank])
    out = []
    near = max(.025,.003*(pts[-1][0]-pts[0][0]))        # the first vertex of a curve drawn from 0 V
    for x,y in pts:
        x = 0. if abs(x)<near else x
        if not out or x>out[-1][0]:
            out.append([sig(x),sig(y)])
    return out


def pulsed(pdf,spec):
    """Voltage at rising current from a transmission-line figure drawn as current over voltage, after any snapback."""
    page,index = spec[:2]
    if len(spec)>3 and isinstance(spec[3],int):         # a figure drawn as voltage over current: the curve of that rank from the top
        cs = figcurves.curves(figvec.figures(str(pdf),page,tol=.006,crossing=True)[index],.25)
        c = sorted(cs,key=lambda c:-np.mean([y for _,y in c]))[spec[3]]
        return [[sig(x),sig(y)] for x,y in c[::3]]
    if len(spec)>3:                                     # read by eye from the rendered page
        return [list(q) for q in spec[3]]
    fig = figvec.figures(str(pdf),page,tol=.006,crossing=True)[index]
    if 'limits' not in fig:
        raise ValueError(f'p. {page} figure {index}: {fig.get("error")}')
    cs = [t['points'] for t in fig['traces'] if np.ptp([x for x,_ in t['points']])>.5]   # as drawn: a curve that snaps back has two voltages per current
    if not cs:
        raise ValueError(f'p. {page} figure {index}: no curve')
    c = max(cs,key=lambda c:max(abs(y) for _,y in c))
    c = np.abs(np.array(c))
    top = c[:,1].max()
    levels = [i for i in (.5,1,2,3,4,5,6,8,10,12,14,16,18,20,24,28) if i<top*.98]
    out = []
    for i in levels:
        near = c[np.abs(c[:,1]-i)<max(.12*i,.15)]
        if len(near)<2:
            v = [a[0]+(b[0]-a[0])*(i-a[1])/(b[1]-a[1]) for a,b in zip(c,c[1:]) if (a[1]-i)*(b[1]-i)<=0 and a[1]!=b[1]]
            if not v:
                continue
            v = float(np.median(v))
        else:
            slope = np.polyfit(near[:,1],near[:,0],1) if np.ptp(near[:,1])>.05*i else (0,float(np.median(near[:,0])))
            v = float(np.polyval(slope,i))
        if out and v<out[-1][1]*.985:           # still snapping back
            out = []
        out.append([i,sig(v)])
    return out


def surge(pdf,spec):
    page,index = spec[:2]
    fig = figvec.figures(str(pdf),page,tol=.006,crossing=True)[index]
    c, = figcurves.curves(fig,.25)
    return [[sig(x),sig(y)] for x,y in c[::3] if x>0]     # a line drawn over the axis starts below 0 A


def breakdown(card,amps):
    n = card.get('n',1.)
    return card['bv']+VT*math.log(amps/card.get('ibv',1e-3))+card['rs']*amps


def printed_model(p,C,m,mpn):
    """Clamping voltage and line capacitance of the network of diodes whose parameters the sheet prints."""
    for part in ('low','high','zener'):
        for k,unit in (('bv','V'),('rs','ohm'),('cjo','pF')):
            p[f'model_{part}_{k}_{unit}'] = dict(typ=m[part][k],cond='SPICE model parameter',src='ds',loc=f"p. {m['page']} SPICE parameters")
    for k,unit in (('l_io','nH'),('l_gnd','nH')):
        if m[k]:
            p[f'model_{k}_{unit}'] = dict(typ=m[k],cond='SPICE model, lead inductance',src='ds',loc=f"p. {m['page']} SPICE parameters")
    top = C['vclamp_vs_ipp']['points'][-1][0]
    high = {'d':{k:v for k,v in m['high'].items() if k!='bv' and k!='cjo'}}
    pts = [[i,sig(spicediode.forward(high,i,27)+breakdown(m['zener'],i)+i*(m['r_io']+m['r_gnd']))] for i in (.1,.5,1,2,3,5,8,10) if i<=max(top,5)]
    C['vclamp_vs_ipp_model'] = dict(x='ipp_A',y='vclamp_V',points=pts,cond='line to GND, 27 C, lead inductance left out',method='model',src='ds',loc=f"p. {m['page']} SPICE parameters")
    line = lambda v:m['low']['cjo']*(1+v/m['low']['vj'])**-m['low']['m']+1/(1/m['high']['cjo']+1/m['zener']['cjo'])
    p['model_cj_pF'] = dict(typ=sig(line(0.),3),cond='line to GND, 0 V, supply pin open; from the printed CJ0 values',src='ds',loc=f"p. {m['page']} SPICE parameters",method='model')
    row = max((q for q in pts if q[0]<=5),key=lambda q:q[0])
    return f"The sheet prints a SPICE model (network and parameters). It clamps at {row[1]:.3g} V at {row[0]:g} A."


def pair_model(pdf,p,C,m):
    """Two avalanche diodes back to back per line, parameters printed: clamping voltage each way and the capacitance at 0 V."""
    loc = f"p. {m['page']} Table 2, SPICE parameters"
    body = text(pdf,m['page'])
    a,b = m['positive'],m['negative']
    for d in (a,b):
        if not re.search(rf"\s{d['bv']:g}\s+{d['ibv']*1e6:g}\s+{d['cjo']}\s+1E{round(math.log10(d['is']))}\s+{d['rs']:.2f}\s",body):
            raise ValueError(f'{d} is not printed on p. {m["page"]}')
    seen = []
    for name,key,x,y in (('positive','vclamp_vs_ipp',a,b),('negative','vclamp_negative_vs_ipp',b,a)):
        volts = lambda i:x['bv']+VT*math.log(i/x['ibv'])+VT*math.log(i/y['is']+1)+(x['rs']+y['rs'])*i
        top,limit = C[key]['points'][-1]
        C[key+'_model'] = dict(x='ipp_A',y='vclamp_V',points=[[i,sig(volts(i))] for i in (.1,1,2,5,10,20,top)],cond=f'pins 1 and 2 {name}, 25 C, lead inductance left out',method='model',src='ds',loc=loc)
        for k,unit in (('bv','V'),('rs','ohm'),('cjo','pF')):
            p[f'model_{name}_{k}_{unit}'] = dict(typ=x[k],cond=f'avalanche diode that breaks down with pins 1 and 2 {name}',src='ds',loc=loc)
        seen.append(f'{volts(top):.3g} V against at most {limit:g} V at {top:g} A')
    p['model_cj_pF'] = dict(typ=sig(1/(1/a['cjo']+1/b['cjo']),3),cond='line to pin 3, 0 V; from the printed CJ0 values',src='ds',loc=loc,method='model')
    return "The model the sheet prints disagrees with vclamp_vs_ipp and vclamp_negative_vs_ipp of its table: "+' and '.join(seen)+'. Its resistance has no heating or pulse length.'


def can_model(C,path):
    """onsemi's NUP2105L subcircuit: each direction is a breakdown branch (RZ, a threshold source and a diode) in series with a forward diode."""
    body = path.read_text()
    get = lambda pat:float(re.search(pat,body)[1])
    rz,ibv,rbv = get(r'RZ 2 3 (\S+)'),get(r'IBV 0 6 (\S+)'),get(r'RBV 6 0 MDRBV (\S+)')
    fwd = {'d':dict(zip(('is','n','rs'),(get(r'MDD1 D IS=(\S+)'),1.,get(r'XTI=1 RS=(\S+)'))))}
    pts = []
    for i in (.01,.1,.5,1,2,4,8,16,20):
        soft = .5*VT*math.log(i/1e-3)               # MDD3 carries the current, its twin the 1 mA reference
        pts.append([i,sig(ibv*rbv+rz*i+soft+spicediode.forward(fwd,i))])
    C['vclamp_vs_ipp_model'] = dict(x='ipp_A',y='vclamp_V',points=pts,cond='line to GND, 25 C',method='model',src='model',loc='.SUBCKT nup2105l-tvs')
    return pts


def library_model(p,C,path):
    """onsemi's one-way subcircuits (MODPEX): the breakdown branch RZ, a threshold source and a diode with its 1 mA twin; for the NUP4114 behind a steering diode."""
    body = path.read_text()
    if not re.search(r'\*\s+anode cathode\s+\*node:\s+7\s+1\s',body) or 'N=0.5' not in body or not re.search(r'IT 0 8 0.001\b',body):
        raise ValueError(f'{path.name} has another network')
    get = lambda pat:float(re.search(pat,body)[1])
    rz,vb = get(r'RZ 2 3 (\S+)'),get(r'IBV 0 6 (\S+)')*get(r'RBV 6 0 MDRBV (\S+)')
    steer = '.MODEL diode1' in body and {'d':{'is':get(r'\+IS=(\S+)'),'n':get(r'N=(\S+) EG'),'rs':get(r'RS=(\S+) N')}}
    v = lambda i:sig(vb+rz*i+.5*VT*math.log(i/1e-3)+(steer['d']['n']*VT*math.log1p(i/steer['d']['is'])+steer['d']['rs']*i if steer else 0.))
    at,vc = p['vclamp_at_A']['typ'],p['vclamp_V']
    name = re.search(r'\.SUBCKT (\S+)',body)[1]
    C['vclamp_vs_ipp_model'] = dict(x='ipp_A',y='vclamp_V',points=[[i,v(i)] for i in sorted({at,*(i for i in (.001,.01,.1,.5,1,2,5,10) if i<at)})],cond='line to ground, 25 C' if steer else 'cathode to anode, 25 C',method='model',src='model',loc=f'.SUBCKT {name}')
    return name,f"The maker's model clamps at {v(at):.3g} V at {at:g} A, the sheet gives {vc.get('typ',vc.get('max')):g} V {'typical' if 'typ' in vc else 'at most'} ({vc['cond'].split(',')[0]}). The model has no heating"+(f", and its steering diode has a constant {steer['d']['rs']:.3g} ohm: too much at surge currents." if steer else '.')


def vishay(mpn,s,pdf):
    """The rows of the SMAJ and SMBJ tables."""
    v,two = VISHAY[s['series']],s['two']
    m = re.search(rf"\(\+\){re.escape(s['type'])}(?: \(5\))?\s+(\S+)\s+(\S+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)",text(pdf,2))
    if not m:
        raise ValueError(f"{s['type']} is not in the table")
    lo,hi,it,vwm,ir,ipp,vc,tc = map(float,m.groups()[2:])
    if two and s['type'].endswith('J5.0A'):
        if '7.25' not in text(pdf,2):
            raise ValueError('note 5')
        hi = 7.25
    if two and vwm<=10:
        ir *= 2
    E = 'p. 2 Electrical characteristics'
    row = lambda cond,loc=E,**k:dict(**k,cond=cond,src='ds',loc=loc)
    pulse = '10/1000 us pulse'
    p = dict(vrwm_V=row('',max=vwm),vbr_V=row(f'{it:g} mA, pulsed',min=lo,max=hi),vbr_at_mA=row('',typ=it),ir_uA=row(f'{vwm:g} V'+(', doubled as note 3 says for bidirectional types up to 10 V' if two and vwm<=10 else ''),max=ir),
        vclamp_V=row(pulse,max=vc),vclamp_at_A=row('rated peak pulse current',typ=ipp),ipp_A=row(pulse,max=ipp),vbr_tempco_pct_C=row('',max=tc))
    p |= declared(pdf,f"""ppk_W|1|//{v['watts']}|1|10/1000 us pulse
pd_W|1|//{v['pd']}|1|infinite heat sink, 50 C
tj_max_C|1|-55//150|1|
theta_ja_K_W|3|/{v['ja']}/|1|minimum recommended pad layout
theta_jl_K_W|3|/{v['jl']}/|1|junction to lead"""+('' if two else f"\nifsm_A|1|//{v['ifsm']}|1|8.3 ms half sine wave"+('\nvf_V|2|//3.5|1|25 A' if s['series']=='SMAJ' else '')))
    if 'vf_V' in p:
        p['vf_at_A'] = row('',typ=25.)
    C = dict(vclamp_vs_ipp=dict(x='ipp_A',y='vclamp_V',points=[[it/1e3,hi],[ipp,vc]],cond='maxima: VBR at its test current, VC at the rated peak pulse current (10/1000 us pulse)',method='table',src='ds',loc=E))
    fig = figvec.figures(str(pdf),4,tol=.006,crossing=True)[1]
    cs = sorted(figcurves.curves(fig,.25),key=lambda c:c[len(c)//2][1])
    name = 'p. 4 Fig. 4'
    unc = 'vector path read from the PDF, straight in log-log between the vertices, about 3 %'
    def read(c):
        c = [(math.log(x),math.log(y)) for x,y in c]
        if vwm<math.exp(c[0][0])*.96:
            return None
        return sig(math.exp(np.interp(math.log(vwm),*zip(*c))),3)
    gaps = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',esd_contact_kV='The sheet gives no ESD rating.',stock='No distributor listing looked up.')
    if s['series']=='SMAJ':
        c = read(cs[0 if two else 1])
        if c:
            p['cj_pF'] = dict(typ=c,cond=f'{vwm:g} V, 1 MHz',src='ds',loc=name,method='digitized',uncertainty=unc)
            p['cj_at_V'] = dict(typ=vwm,cond='',src='ds',loc=name)
        else:
            gaps['cj_pF'] = f'Fig. 4 starts at 6.2 V stand-off voltage, where it reads {cs[0 if two else 1][0][1]:.0f} pF; a {vwm:g} V part has more.'
        gaps['cj_vs_vr'] = 'Fig. 4 gives each type at its stand-off voltage only.'
    else:
        at = lambda c,x:float(np.interp(math.log(x),[math.log(q[0]) for q in c],[math.log(q[1]) for q in c]))
        cs = sorted(cs,key=lambda c:at(c,100.))         # at 100 V, from the bottom: both ways biased, one way biased, both ways at 0 V, one way at 0 V
        zero,biased = (cs[2],cs[0]) if two else (cs[3],cs[1])
        a,b = read(zero),read(biased)
        p['cj_pF'] = dict(typ=a,cond='0 V, 1 MHz',src='ds',loc=name,method='digitized',uncertainty=unc)
        C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[[0.,a],[vwm,b]],cond='1 MHz, 25 C, typical; two points',method='digitized',src='ds',loc=name,uncertainty=unc)
    s = dict(s,package=v['package'],net=both() if two else one(k='K (cathode band)'),what=f"{vwm:g} V {v['watts']} W {'bi' if two else 'uni'}directional TVS diode in {v['package']}")
    return s,p,C,gaps,[]

def st_tvs(mpn,s,pdf):
    """The rows of Table 3 of ST's SMAJ and SMBJ sheets (page 3): 13 numbers per row, the two directions share it."""
    two,v = s['two'],ST_TVS[s['series'][2:]]
    m = re.search(rf"^\s*{re.escape(s['type'])}A/CA\s+((?:[\d.]+\s+){{12}}[\d.]+)\s*$",text(pdf,3),re.M)
    if not m:
        raise ValueError(f"{s['type']} is not in Table 3")
    irm25,irm85,vrm,vbr_min,vbr_typ,ir_mA,vcl,ipp,rd,vcl2,ipp2,rd2,at = map(float,m[1].split())
    if ir_mA not in (1.,10.) or not vbr_min<vbr_typ<vcl<vcl2:
        raise ValueError(f'{mpn}: the row does not parse as expected: {m[1]}')
    E = 'p. 3 Table 3 Electrical characteristics'
    row = lambda cond,loc=E,**k:dict(**k,cond=cond,src='ds',loc=loc)
    p = dict(vrwm_V=row('',max=vrm),vbr_V=row(f'{ir_mA:g} mA, pulse test tp < 50 ms; the sheet prints minimum and typical, no maximum',min=vbr_min,typ=vbr_typ),vbr_at_mA=row('',typ=ir_mA),
        ir_uA=row(f'{vrm:g} V, 25 C',max=irm25),ir_85C_uA=row(f'{vrm:g} V, 85 C',max=irm85),
        vclamp_V=row('10/1000 us pulse',max=vcl),vclamp_at_A=row('rated peak pulse current, 10/1000 us pulse',typ=ipp),ipp_A=row('10/1000 us pulse; both directions',max=ipp),
        vclamp_8_20us_V=row('8/20 us pulse',max=vcl2),ipp_8_20us_A=row('8/20 us pulse; both directions',max=ipp2),
        rdyn_ohm=row('10/1000 us pulse; the table gives no min/typ/max label for RD, it is the value of note 2 for VCLmax = VCL - RD x (IPP - IPPappli)',max=rd),
        rdyn_8_20us_ohm=row('8/20 us pulse; as rdyn_ohm',max=rd2),
        vbr_tempco_pct_C=row('alpha T, VBR and VCL at TJ = value at 25 C x (1 + alpha T x (TJ - 25)); printed in 10^-4 per C',max=sig(at/100,3)))
    p |= declared(pdf,f"""ppk_W|1|//{v['watts']}|1|10/1000 us pulse
tj_max_C|2|-55//150|1|operating junction temperature
theta_jl_K_W|2|/{v['jl']}/|1|junction to leads
theta_ja_K_W|2|/{v['ja']}/|1|junction to ambient, recommended pad layout
esd_contact_kV|1|8//|1|IEC 61000-4-2 level 4, contact discharge, as a rating
esd_air_kV|1|15//|1|IEC 61000-4-2 level 4, air discharge, as a rating""")
    for k,loc in (('ppk_W','p. 1 Features'),('esd_contact_kV','p. 1 Features'),('esd_air_kV','p. 1 Features')):
        p[k]['loc'] = loc
    p['ppk_W']['cond'] = '10/1000 us pulse, TJ initial 25 C'
    p['tj_max_C']['loc'] = 'p. 2 Table 1 Absolute maximum ratings'
    for k in ('theta_jl_K_W','theta_ja_K_W'):
        p[k]['loc'] = 'p. 2 Table 2 Thermal resistances'
    def clamping(pulse,v,i,r):
        return dict(x='ipp_A',y='vclamp_V',points=[[ir_mA/1e3,sig(v-r*(i-ir_mA/1e3),4)],[i,v]],method='computed',src='ds',loc=E+' and its note 2',
            cond=f'maxima, {pulse} pulse: first point VCL - RD x (IPP - I) at the test current of VBR, last point VCL at the rated peak pulse current')
    C = dict(vclamp_vs_ipp=clamping('10/1000 us',vcl,ipp,rd),vclamp_8_20us_vs_ipp=clamping('8/20 us',vcl2,ipp2,rd2))
    cap = figvec.figures(str(pdf),5,dashes=True)
    gaps = dict(stock='No distributor listing looked up.',spice_model="The maker's site did not answer the automated client. A web search found its TVS simulator and an application note on electro-thermal models, neither read, and no model file for this series.")
    if s['type'][4:] in ST_DRAWN:
        fig = f"p. 5 Figure {7 if two else 6}"
        cs = sorted((t['points'] for t in cap[1 if two else 0]['traces'] if len(t['points'])>3),key=lambda c:-c[0][1])
        if len(cs)!=len(ST_DRAWN) or any(abs(c[0][0]-1)>.01 for c in cs):
            raise ValueError(f'{fig}: {len(cs)} curves')
        c = cs[ST_DRAWN.index(s['type'][4:])]
        c = [(math.log(x),math.log(y)) for x,y in c]
        end = math.exp(c[-1][0])
        pts = [[sig(v,4),sig(math.exp(np.interp(math.log(v),*zip(*c))),3)] for v in (1,2,3,5,7,10,15,20,30,50,70,100,150) if v<end*.9]+[[sig(end,4),sig(math.exp(c[-1][1]),3)]]
        unc = 'line vertices read from the PDF vectors, about 2 %'
        C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=pts,cond=f"typical, 1 MHz, 30 mV rms, 25 C; the curve labelled {s['type']}{'CA' if two else 'A'}",method='digitized',src='ds',loc=fig,uncertainty=unc)
        p['cj_pF'] = dict(typ=pts[0][1],cond='1 V, 1 MHz',src='ds',loc=fig,method='digitized',uncertainty=unc)
        p['cj_at_V'] = dict(typ=1.,cond='',src='ds',loc=fig)
    else:
        gaps['cj_pF'] = gaps['cj_vs_vr'] = 'The table has no capacitance; Figures 6 and 7 draw six labelled types only ('+', '.join(ST_DRAWN)+' V).'
    if not two:
        c, = [t['points'] for t in cap[2]['traces'] if t['colour'].startswith('rgb(13.7') and len(t['points'])>9]    # black: 25 C; blue: 125 C
        c = [(math.log(i),v) for v,i in c]
        C['vclamp_negative_vs_ipp'] = dict(x='ipp_A',y='vclamp_V',points=[[i,sig(float(np.interp(math.log(i),*zip(*c))),3)] for i in (.01,.1,.5,1,2,5,10,20,50)],
            cond='forward voltage, typical, 25 C, one curve for the series, magnitudes',method='digitized',src='ds',loc='p. 5 Figure 8',uncertainty='line vertices read from the PDF vectors, about 0.02 V')
    notes = ['Table 3 lists the A and CA types in one row: the leakage, breakdown and clamping values are printed once for both.'+(' Table 5 also names SMBJ43A and SMBJ43CA, which have no row in Table 3: no record.' if s['series']=='STSMBJ' else ''),
        'Figure 5 (p. 4) draws the maximum clamping voltage of six types over current for both pulses: read from the PDF vectors, it agrees with VCL - RD x (IPP - I) within 1.5 % from 0.1 A up.']
    if two and s['series']=='STSMBJ' and 'cj_pF' in p:
        notes.append('cj_pF: Figure 7 draws the bidirectional types above the unidirectional ones of Figure 6, in conflict with the sheet of the 400 W series, where two junctions in series have the smaller capacitance.')
    if vcl*ipp>v['watts']*1.06:
        notes.append(f"vclamp_V, ipp_A and ppk_W are inconsistent in the sheet: {vcl:g} V x {ipp:g} A = {vcl*ipp:.0f} W, on a type rated {v['watts']} W.")
    s = dict(s,package=v['package'],net=both() if two else one(k='K (cathode band)'),family=f"ST {s['series'][2:]} Transil, planar-junction TVS diode, {v['watts']} W 10/1000 us",
        what=f"{vrm:g} V {v['watts']} W {'bi' if two else 'uni'}directional planar TVS diode in {v['case']}")
    return s,p,C,gaps,notes

def mdd_capacitance(series,two,v):
    """Typical capacitance at 0 V and at the stand-off voltage of a type with breakdown voltage v, and the ratio of the two dashed lines."""
    (x1,px,y1,py,top),*lines = MDD_CJ[series]
    def read(line):
        a,b,c,d = line
        x = x1+px*math.log10(v)
        if not a-1<x<c:
            raise ValueError(f'{series}: {v:g} V is not on Figure 4')
        return 10**(top-(b+(x-a)/(c-a)*(d-b)-y1)/py)
    far = [read(q) for q in lines[2:]]
    return read(lines[1 if two else 0]),math.sqrt(far[0]*far[1]),max(far)/min(far)


def mdd_tvs(mpn,s,pdf):
    """The rows of the Electrical Characteristics table of MDD's SMAJ, SMBJ and SMCJ sheets (pages 2 and 3)."""
    two,v,t = s['two'],MDD_TVS[s['series'][3:]],s['type']
    body = text(pdf,2)+text(pdf,3)
    m = re.search(rf"^\s*{re.escape(t)}A\s+{re.escape(t)}CA\s+\w+\s+\w+\s+([\d.]+)\s+([\d.]+)~([\d.]+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s*$",body,re.M)
    if not m:
        raise ValueError(f'{t} is not in the table')
    vrm,lo,hi,it,vc,ipp,ir = map(float,m.groups())
    if not .94<vc*ipp/v['watts']<1.06 or not lo<hi<vc:
        raise ValueError(f'{mpn}: the row does not parse as expected: {m[0]!r}')
    E = 'p. 2 Electrical Characteristics table'
    row = lambda cond,loc=E,**k:dict(**k,cond=cond,src='ds',loc=loc)
    double = two and vrm<=10
    p = dict(vrwm_V=row('',max=vrm),vbr_V=row(f'{it:g} mA',min=lo,max=hi),vbr_at_mA=row('',typ=it),
        ir_uA=row(f'{vrm:g} V, 25 C'+('; doubled as the sheet note says for bidirectional types of 10 V and less' if double else ''),max=ir*2 if double else ir),
        vclamp_V=row('10/1000 us pulse',max=vc),vclamp_at_A=row('rated peak pulse current',typ=ipp),ipp_A=row('10/1000 us pulse',max=ipp))
    p |= declared(pdf,f"""ppk_W|1|{v['watts']}//|1|10/1000 us pulse, 25 C; the sheet prints it as the minimum
pd_W|1|//{v['pd']}|1|steady state, TA 50 C
tj_max_C|1|-65//150|1|operating junction and storage temperature
theta_jl_K_W|1|/{v['jl']}/|1|junction to lead
theta_ja_K_W|1|/{v['ja']}/|1|junction to ambient"""+('' if two else f"\nifsm_A|1|//{v['ifsm']}|1|8.3 ms half sine wave on rated load; the sheet's Figure 6 is for unidirectional types only")+('\nesd_contact_kV|1|30//|1|feature statement on page 1, no test conditions printed\nesd_air_kV|1|30//|1|feature statement on page 1, no test conditions printed' if v.get('esd') else ''))
    for k in ('ppk_W','pd_W','tj_max_C','ifsm_A','esd_contact_kV','esd_air_kV'):
        if k in p:
            p[k]['loc'] = 'p. 1 Maximum ratings and characteristics' if k!='esd_contact_kV' and k!='esd_air_kV' else 'p. 1 Features'
    for k in ('theta_jl_K_W','theta_ja_K_W'):
        p[k]['loc'] = 'p. 1 Maximum ratings and characteristics'
    C = dict(vclamp_vs_ipp=dict(x='ipp_A',y='vclamp_V',points=[[it/1e3,hi],[ipp,vc]],cond='maxima: VBR at its test current, VC at the rated peak pulse current (10/1000 us pulse)',method='table',src='ds',loc=E))
    c0,cr,ratio = mdd_capacitance(s['series'][3:],two,(lo+hi)/2)
    unc = 'about 15 %: line ends read from the PDF vectors, logarithmic axes calibrated on the decades'
    fig = f"p. 3 Figure 4, the {'bi' if two else 'uni'}directional line at the middle of VBR"
    p['cj_pF'] = row('0 V, 1 MHz, 50 mV peak to peak, 25 C, typical of the series at this breakdown voltage',fig,typ=sig(c0,3),method='digitized',uncertainty=unc)
    C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[[0.,sig(c0,3)],[vrm,sig(cr,3)]],method='digitized',src='ds',loc=fig,
        cond='typical, 1 MHz, 25 C; two points: 0 V, and "VR", taken as the stand-off voltage: the sheet does not define it',
        uncertainty=unc+f'; at VR the lines for one and both ways cross and cannot be told apart: the middle is taken, {(math.sqrt(ratio)-1)*100:.0f} % from either')
    gaps = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',stock='No distributor listing looked up.')
    fit = f"pd_W: the sheet is inconsistent: {v['pd']:g} W at an ambient temperature of 50 C needs {100/v['pd']:.0f} K/W to stay at 150 C, but theta_ja_K_W is {v['ja']}; theta_jl_K_W is {v['jl']}, so the rating holds with the leads at 50 C."
    if two:
        gaps['ifsm_A'] = 'The sheet gives the forward surge rating for unidirectional types only (Figure 6).'
    if not v.get('esd'):
        gaps['esd_contact_kV'] = 'The sheet gives no ESD rating.'
    s = dict(s,package=v['package'],net=both() if two else one(k='K (cathode band)'),family=f"MDD {s['series'][3:]}, glass-passivated TVS diode, {v['watts']} W 10/1000 us",
        what=f"{vrm:g} V {v['watts']} W {'bi' if two else 'uni'}directional glass-passivated TVS diode in {v['case']}")
    return s,p,C,gaps,[fit]


# Littelfuse SMCJ-HR: one table on page 2 (the sheet's page 3 in print numbering is the table), unidirectional and bidirectional name side by side
LF_HR = dict(file='C1977818',revision='SMCJ-HR Series, revised 03/10/20')
def lf_tvs(mpn,s,pdf):
    two = mpn.endswith('CA-HR')
    body = text(pdf,2)
    rows = {}
    row = re.compile(r'^\s*(SMCJ\S+A-HR)\s+(SMCJ\S+CA-HR)\s+(\w+)\s+(\w+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+(\d+)\s+(\S)\s*$',re.M)
    for m in row.finditer(body):
        rows[m[1]],rows[m[2]] = m,m
    lines = [l for l in body.splitlines() if re.match(r'\s*SMCJ\S+A-HR\s',l)]
    if len(lines)!=len({m.start() for m in rows.values()}):
        raise ValueError('rows of the SMCJ-HR table that the pattern does not match: '+'; '.join(l.strip() for l in lines if not row.match(l)))
    m = rows.get(mpn)
    if not m:
        raise ValueError(f'{mpn} is not in the table')
    vrm,lo,hi,it,vc,ipp,ir = map(float,m.groups()[4:11])
    if not .97<vc*ipp/1500<1.03 or not lo<hi<vc:
        raise ValueError(f'{mpn}: the row does not parse as expected: {m[0]!r}')
    E = 'p. 2 Electrical Characteristics table'
    row_ = lambda cond,loc=E,**k:dict(**k,cond=cond,src='ds',loc=loc)
    p = dict(vrwm_V=row_('',max=vrm),vbr_V=row_(f'{it:g} mA',min=lo,max=hi),vbr_at_mA=row_('',typ=it),ir_uA=row_(f'{vrm:g} V',max=ir),
        vclamp_V=row_('10/1000 us pulse',max=vc),vclamp_at_A=row_('rated peak pulse current',typ=ipp),ipp_A=row_('10/1000 us pulse',max=ipp))
    p |= declared(pdf,"""ppk_W|1|//1500|1|10/1000 us waveform, TA 25 C
pd_W|1|//6.5|1|infinite heat sink, TA 50 C
tj_max_C|1|-65//150|1|operating junction and storage temperature
theta_jl_K_W|1|/15/|1|junction to lead, typical
theta_ja_K_W|1|/75/|1|junction to ambient, typical, 8 x 8 mm copper pad on each terminal (note 2)"""+('' if two else """
ifsm_A|1|//200|1|8.3 ms half sine wave, unidirectional only
vf_V|1|//5.0|1|100 A, unidirectional only; the sheet prints 3.5/5.0 V and refers to a note 4 that it does not print
vf_at_A|1|/100/|1|"""))
    for k in p:
        if p[k]['loc']=='p. 1 electrical characteristics' or k in ('ppk_W','pd_W','tj_max_C','theta_jl_K_W','theta_ja_K_W','ifsm_A','vf_V','vf_at_A'):
            p[k]['loc'] = 'p. 1 maximum ratings and thermal characteristics'
    C = dict(vclamp_vs_ipp=dict(x='ipp_A',y='vclamp_V',points=[[it/1e3,hi],[ipp,vc]],cond='maxima: VBR at its test current, VC at the rated peak pulse current (10/1000 us pulse)',method='table',src='ds',loc=E))
    mid,name = (lo+hi)/2,'p. 4 Figure 5'
    fig, = [f for f in figvec.figures(str(pdf),4,tol=.006,crossing=True,strokes=.7) if f.get('x')=='log' and f['limits'][3]>9e4]
    line = sorted((t['points'] for t in fig['traces'] if len(t['points'])==2),key=lambda c:-c[0][1])      # from the top at 5 V: one way at 0 V, both ways at 0 V, one way at VR, both ways at VR
    if len(line)!=4 or not all(c[0][0]<mid<c[1][0] for c in line):
        raise ValueError('Figure 5: not four lines over the breakdown voltage')
    zero,biased = (sig(math.exp(np.interp(math.log(mid),*[[math.log(q[k]) for q in c] for k in (0,1)])),3) for c in (line[1 if two else 0],line[3 if two else 2]))
    unc = f'vector path read from the PDF, straight in log-log, about 3 %; read at VBR {mid:.4g} V, the middle of its limits'
    p['cj_pF'] = row_('0 V, 1 MHz, 25 C',name,typ=zero,method='digitized',uncertainty=unc)
    C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[[0.,zero],[vrm,biased]],cond='1 MHz, 25 C, typical; two points, 0 V and the stand-off voltage',method='digitized',src='ds',loc=name,
        uncertainty=unc+'. The two lines at VR, one-way and two-way, lie within 20 % of each other and their labels point between them: the line that is higher at low voltage was taken for the unidirectional types')
    gaps = dict(rdyn_ohm='Not given; the slope of vclamp_vs_ipp gives it.',
        esd_contact_kV='The sheet gives no ESD rating.',
        spice_model='The sheet names no model; none was looked for.',stock='No distributor listing looked up.')
    if two:
        gaps['ifsm_A'] = 'The sheet gives the forward surge rating for unidirectional types only (Figure 7).'
        gaps['vf_V'] = 'The sheet gives the forward voltage for unidirectional types only.'
    s = dict(s,package='LF_SMC',net=both() if two else one(k='K (cathode band)'),family='Littelfuse SMCJ-HR, glass passivated chip TVS diode, 1500 W 10/1000 us, 5 % voltage tolerance',
        what=f"{vrm:g} V 1500 W {'bi' if two else 'uni'}directional glass-passivated high-reliability TVS diode in SMC (DO-214AB)")
    amb = [] if two else [dict(kind='document',keys=['vf_V'],says='p. 1: the forward voltage at 100 A is printed as 3.5/5.0 V for unidirectional types with a reference to note 4, but the notes of the sheet end at 3: which types take which value is not said.',used='vf_V holds the larger value, 5.0 V, as a maximum.')]
    s['ambiguities'] = amb
    return s,p,C,gaps,[]

for _n in '5.0 6.0 6.5 7.0 7.5 8.0 8.5 9.0 10 11 12 13 14 15 16 17 18 20 22 24 26 28 30 33 36 40 43 45 48 51 54 58 60 64 70 75 78 85 90 100 110 120 130 150 154 160 170'.split():
    for _d,_two in (('A',False),('CA',True)):
        PARTS[f'SMCJ{_n}{_d}-HR'] = dict(series='LFHR',type=f'SMCJ{_n}',two=_two,maker='Littelfuse',lcsc=True,file=LF_HR['file'],revision=LF_HR['revision'])


def record(mpn,cache):
    s = PARTS[mpn]
    pdf = cache/(s.get('dir') or ('lcsc' if s.get('lcsc') else s['maker'].lower()))/(s['file']+'.pdf')
    if 'series' in s:
        if s['series'].startswith('MDD'):
            s,p,C,gaps,notes = mdd_tvs(mpn,s,pdf)
            url = (cache/'lcsc'/(s['file']+'.url')).read_text().strip()
        elif s['series']=='LFHR':
            s,p,C,gaps,notes = lf_tvs(mpn,s,pdf)
            url = (cache/'lcsc'/(s['file']+'.url')).read_text().strip()
        elif s['series'].startswith('ST'):
            s,p,C,gaps,notes = st_tvs(mpn,s,pdf)
            url = (cache/'lcsc'/(s['file']+'.url')).read_text().strip()
        else:
            s,p,C,gaps,notes = vishay(mpn,s,pdf)
            url = 'https://www.vishay.com/docs/'+VISHAY[s['series']]['doc']
    else:
        col = s.get('col',{})
        fill = lambda x:re.sub(r'\{(\w+)\}',lambda m:str(col.get(m[1],m[0])),x)
        s = dict(s,what=fill(s['what']))
        p = declared(pdf,fill(s['rows'].strip()))
        if s.get('milli'):
            p['ir_uA'] = {**p['ir_uA'],'max':sig(p['ir_uA']['max']*1e3)}
        p |= s.get('read',{})                           # numbers whose font has no character map, read from the rendered page
        C,gaps,notes = {},{**s.get('gaps',{}),'stock':'No distributor listing looked up.'},list(s.get('notes',[]))
        url = (cache/'lcsc'/(s['file']+'.url')).read_text().strip() if s.get('lcsc') else pdf.with_name(pdf.name+'.url').read_text().strip() if s.get('dir') else {'ST':f"https://www.st.com/resource/en/datasheet/{s['file']}.pdf",
            'TI':f"https://www.ti.com/lit/ds/symlink/{s['file']}.pdf",'onsemi':f"https://www.onsemi.com/pdf/datasheet/{s['file']}-d.pdf"}[s['maker']]
        how = 'line vertices read from the PDF vectors, axes from the grid; '
        def table(key,spec):
            page,cond,slot,*pts = spec
            body = text(pdf,page)
            for _,v in pts:
                if not re.search(rf'(?<![\d.]){re.escape(v)}(?!\d|\.\d)',body):
                    raise ValueError(f'clamp: {v} is not printed on p. {page}')
            slot = {'{slot}':'typ','mixed':'max'}.get(slot,slot)
            pts = [[float(i),float(v)] for i,v in pts]
            C[key] = dict(x='ipp_A',y='vclamp_V',points=pts,cond=cond.replace('{slot}','typical'),method='table',src='ds',loc=f'p. {page} electrical characteristics')
            return page,slot,pts
        if 'clamp' in s:
            page,slot,pts = table('vclamp_vs_ipp',s['clamp'])
            for i,v in pts[:-1]:
                if i<=.01:                          # the breakdown voltage
                    continue
                p[f'vclamp_{i:g}A_V'.replace('.','p')] = {'typ' if s['clamp'][2]=='mixed' else slot:v,'cond':f'{i:g} A, '+C['vclamp_vs_ipp']['cond'].split(', maxima')[0].split(', typical')[0],'src':'ds','loc':f'p. {page} electrical characteristics'}
            i,v = pts[-1]
            p['vclamp_V'] = {slot:v,'cond':C['vclamp_vs_ipp']['cond'].split(', maxima')[0].split(', typical')[0].split('; the first')[0],'src':'ds','loc':f'p. {page} electrical characteristics'}
            p['vclamp_at_A'] = dict(typ=i,cond='',src='ds',loc=f'p. {page} electrical characteristics')
            if 'limit' in s:
                declared(pdf,f"vclamp_V|{page}|//{s['limit'][1]}|1|")
                p['vclamp_V']['max'] = float(s['limit'][1])
            for i,typ,most in s.get('both',()):            # typical and highest value printed at one current: (A, typical, highest)
                key = 'vclamp_V' if i==pts[-1][0] else f'vclamp_{i:g}A_V'.replace('.','p')
                row = declared(pdf,f'{key}|{page}|/{typ}/{most}|1|{i:g} A, 8/20 us pulse')[key]
                p[key] = {**p.get(key,row),**{q:row[q] for q in ('typ','max') if q in row}}
            if len(pts)==1 and not ({'tlp','surge'} & set(s)):
                b = p['vbr_V']
                v0 = b.get('typ') or (((b['min']+b['max'])/2) if {'min','max'}<=set(b) else b['min'])+float((s.get('start') or ('0',))[0])
                C['vclamp_vs_ipp']['points'] = [[p.get('vbr_at_mA',{}).get('typ',1.)/1e3,sig(v0)],*pts]
                if 'first point' not in C['vclamp_vs_ipp']['cond']:
                    C['vclamp_vs_ipp']['cond'] += '; the first point is the '+('typical breakdown voltage' if 'typ' in b else 'middle of the breakdown voltage limits' if {'min','max'}<=set(b) else 'minimum breakdown voltage')+' at its test current, not a pulse'
        if 'surge2' in s:
            table('vclamp_8_20us_vs_ipp',s['surge2'])
        if 'negative' in s:
            table('vclamp_negative_vs_ipp',s['negative'])
            C['vclamp_negative_vs_ipp']['cond'] += ', magnitudes'
        for key,spec in (('vclamp_vs_ipp',s.get('tlp')),('vclamp_negative_vs_ipp',s.get('tln')),('vclamp_vs_ipp',s.get('surge')),('vclamp_supply_vs_ipp',s.get('supplyfig'))):
            if not spec:
                continue
            pts = (surge if spec in (s.get('surge'),s.get('supplyfig')) else pulsed)(pdf,spec)
            new = dict(x='ipp_A',y='vclamp_V',points=pts,cond=spec[2]+(', magnitudes' if 'negative' in key else ''),method='digitized',src='ds',loc=f'p. {spec[0]} figure',uncertainty=('read by eye from the rendered page, ' if isinstance(spec[-1],tuple) else how)+'current levels interpolated along the drawn line, about 0.2 V')
            old = C.get(key)
            if old and spec[2].split(',')[0]==old['cond'].split(',')[0]:
                for i,v in old['points']:
                    if pts[0][0]<=i<=pts[-1][0]:
                        got = float(np.interp(i,*zip(*pts)))
                        limit = 'maxima' in old['cond']
                        if got>v*1.02 if limit else abs(got/v-1)>.1:
                            notes.append(f"{key}: the figure reads {got:.3g} V at {i:g} A, the table {v:g} V{' at most' if limit else ''}. Both are kept.")
            C[key] = new
        if 'vclamp_V' not in p and 'vclamp_vs_ipp' in C:
            i,v = min(C['vclamp_vs_ipp']['points'],key=lambda q:abs(q[0]-5))
            printed = [f"{q.get('typ',q.get('max')):g} V {'typical' if 'typ' in q else 'maximum'} ({q['cond']})" for k,q in p.items() if k.startswith('vclamp_')] if s.get('tabled') else []
            p['vclamp_V'] = dict(typ=v,cond=C['vclamp_vs_ipp']['cond'],src='ds',loc=C['vclamp_vs_ipp']['loc'],method='digitized',note='Read from the figure; the table '+('prints '+'; '.join(printed)+'.' if printed else 'has no value.'))
            p['vclamp_at_A'] = dict(typ=float(i),cond='',src='ds',loc=C['vclamp_vs_ipp']['loc'])
        if 'cjtab' in s:                                   # capacitance printed at several voltages: [page, condition, (V, pF), ...]
            page,cond,*pts = s['cjtab']
            for v,c in pts:
                declared(pdf,f'cj_pF|{page}|/{c}/|1|')
            C['cj_vs_vr'] = dict(x='vr_V',y='cj_pF',points=[[float(v),float(c)] for v,c in pts],cond=cond,method='table',src='ds',loc=f'p. {page} electrical characteristics')
        for key,spec,unit in (('cj_vs_vr',s.get('cj'),'cj_pF'),('cj_line_line_vs_vr',s.get('cll'),'cj_line_line_pF')):
            if spec:
                pts = capacitance(pdf,spec,spec[4] if len(spec)>4 else 1.)
                C[key] = dict(x='vr_V',y=unit,points=pts,cond=spec[3],method='digitized',src='ds',loc=f'p. {spec[0]} figure',uncertainty=spec[5] if len(spec)>5 else 'read by eye from the rendered page, about 1 % of full scale' if isinstance(spec[2],tuple) else how+'about 1 % of full scale')
                if key in s.get('uneven',{}):            # compared with the figure: the reason why curvecheck finds it
                    C[key]['note'] = f"As drawn: {s['uneven'][key]}"
                want,at = p.get(unit),p.get('cj_at_V',{}).get('typ',0.)
                if want and pts[0][0]-.1<=at<=pts[-1][0]:            # a curve drawn from 0.1 V is compared with the 0 V of the table
                    at = max(at,pts[0][0])
                    got = float(np.interp(at,*zip(*pts)))
                    if 'typ' in want and abs(got/want['typ']-1)>.15:
                        notes.append(f"{unit}: the figure reads {got:.3g} pF at {at:g} V, the table {want['typ']:g} pF typical. Both are kept.")
                    if 'max' in want and got>want['max']:
                        notes.append(f"{unit}: the figure reads {got:.3g} pF at {at:g} V, above the table maximum of {want['max']:g} pF.")
    date = lambda path:datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()
    source = lambda i,kind,url,rev,path:dict(id=i,kind=kind,url=url,revision=rev,retrieved=date(path),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    sources,models = [source('ds','datasheet',url,s['revision'],pdf)],[]
    if 'model' in s:
        body = text(pdf,s['model']['page'])
        for part in ('low','high','zener'):
            for k in ('bv','rs'):
                if not re.search(r'(?<![\d.])'+re.escape(f"{s['model'][part][k]:g}"),body):
                    raise ValueError(f"model {part} {k} is not printed on p. {s['model']['page']}")
        notes.append(printed_model(p,C,s['model'],mpn))
        real,model = (C[k]['points'] for k in ('vclamp_vs_ipp','vclamp_vs_ipp_model'))
        i = min(real[-1][0],model[-1][0])
        a,b = (float(np.interp(i,*zip(*q))) for q in (real,model))
        if C['vclamp_vs_ipp']['method']=='digitized' and abs(b/a-1)>.1:
            s = dict(s,ambiguities=[*s.get('ambiguities',[]),dict(kind='model',keys=['vclamp_vs_ipp','vclamp_vs_ipp_model'],says=f"At {i:.3g} A the maker's model ({C['vclamp_vs_ipp_model']['loc']}) clamps at {b:.3g} V, the sheet's own figure ({C['vclamp_vs_ipp']['loc']}) reads {a:.3g} V.",
                used=f"vclamp_vs_ipp holds the figure. Do not judge a surge by the maker's model: it is {'optimistic' if b<a else 'pessimistic'} by {abs(a-b):.2g} V.")])
        models.append(dict(kind='spice',url=url,note=f"network and parameters printed on p. {s['model']['page']} of the data sheet; key values in params model_*, clamping voltage in vclamp_vs_ipp_model."))
    elif 'pair' in s:
        notes.append(pair_model(pdf,p,C,s['pair']))
        models.append(dict(kind='spice',url=url,note=f"network and parameters printed on p. {s['pair']['page']} of the data sheet; key values in params model_*, clamping voltage in the curves ending in _model."))
    elif 'spice' in s:
        path = cache/'onsemi'/(s['spice']+'.lib')
        murl = f"https://www.onsemi.com/download/models/lib/{s['spice']}.lib"
        sources.append(source('model','model',murl,'onsemi PSpice library, .SUBCKT nup2105lt1, generated Apr 8, 10',path))
        pts = can_model(C,path)
        at = lambda i:float(np.interp(i,*zip(*pts)))
        table8 = dict(map(tuple,s['clamp'][3:]))
        notes.append('Maker\'s model against the table, typical: '+', '.join(f'{at(i):.3g} V against {v} V at {i:g} A' for i,v in table8.items())+f' (8/20 us). The model has no heating and more resistance than the TLP figure ({at(16):.3g} V against {np.interp(16,*zip(*C["vclamp_vs_ipp"]["points"])):.3g} V at 16 A).')
        models.append(dict(kind='spice',url=murl,note='.SUBCKT nup2105lt1 (pins 1 and 2 lines, 3 ground); clamping voltage evaluated in vclamp_vs_ipp_model; get the file from the maker. Not committed.'))
    elif 'library' in s:
        path = cache/'onsemi'/(s['library']+'.lib')
        murl = f"https://www.onsemi.com/download/models/lib/{s['library']}.lib"
        name,note = library_model(p,C,path)
        sources.append(source('model','model',murl,f"onsemi PSpice library, .SUBCKT {name}, {re.search(r'generated on (.+)',path.read_text())[1].strip()}",path))
        notes.append(note)
        models.append(dict(kind='spice',url=murl,note=f".SUBCKT {name} ({'nodes are the pins' if name.startswith('nup') else 'one line: node 7 anode, node 1 cathode'}); clamping voltage evaluated in vclamp_vs_ipp_model; get the file from the maker. Not committed."))
    else:
        gaps['spice_model'] = gaps.get('spice_model') or {'onsemi':'onsemi\'s model library path returned no file under this part\'s name.','TI':'No model was looked up: TI offers IBIS or S-parameter files for some of these parts on the product pages.'}.get(s['maker'],'None found.')
    net = s['net']
    pack = P[s['package']]
    if 'lands_mm' not in pack:
        gaps['lands_mm'] = pack['loc'][0].upper()+pack['loc'][1:]+'.'
    gaps = [dict(key=k,reason=v) for k,v in gaps.items() if k not in p and k not in C]
    clamp = p.get('vclamp_V')
    summary = f"{mpn}: {s['what']}; stand-off {p['vrwm_V']['max']:g} V"+(f", clamps at {clamp.get('typ',clamp.get('max')):g} V {'typical' if 'typ' in clamp else 'max'} at {p['vclamp_at_A']['typ']:g} A ({clamp['cond'].split(',')[0]})" if clamp else ', clamping voltage not given')+(f", {p['cj_pF'].get('typ',p['cj_pF'].get('max')):g} pF" if 'cj_pF' in p else '')+'.'
    return dict(schema='haslam.part/1',mpn=mpn,manufacturer=s['maker'],**{'class':'protection'},status='research record',summary=summary,family=s.get('family') or f"{s['maker']} {s.get('series') or s['revision'].split(',')[0]}",variants=[],sources=sources,
        package={**{k:v for k,v in pack.items()},'pins':net['pins'],'src':'ds'},topology={k:net[k] for k in ('elements','lines','reference','supply') if k in net},params=p,curves=C,models=models,gaps=gaps,notes=notes,**({'ambiguities':s['ambiguities']} if s.get('ambiguities') else {}))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('cache',type=Path)
    a.add_argument('part',nargs='+',choices=[*PARTS,'all'])
    a.add_argument('--out',type=Path,default=partlib.ROOT/'protection')
    a = a.parse_args(argv)
    a.out.mkdir(parents=True,exist_ok=True)
    bad = 0
    for mpn in PARTS if 'all' in a.part else a.part:
        try:
            rec = json.loads(json.dumps(record(mpn,a.cache)))
            problems = partlib.check(modelcheck.state(rec),a.out/partlib.filename(mpn))+[f'missing {k}' for k in partlib.missing(rec)]
        except (ValueError,IndexError) as e:
            problems = [f'{type(e).__name__} {e}']
        if problems:
            print(f'FAILED {mpn}: {problems}')
            bad += 1
            continue
        partlib.write(a.out/partlib.filename(mpn),rec)
        print(rec['summary'])
        for n in rec.get('notes',()):
            print('   -',n)
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
