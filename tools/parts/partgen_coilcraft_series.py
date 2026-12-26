# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What partgen_coilcraft.py cannot read by itself, per data sheet: read from the rendered pages.

cols     table columns after the part number: L, tol, dt dm (DCR typ, max), srf (typ) or srfmin, i10 i20 i30 (Isat at 10/20/30 % drop), r20 r40 (Irms at 20/40 °C rise)
package  {pattern of the part number: _pads(body L, W, H, pad width, pad length, pad centre distance, where)}; L and the pads lie along the terminal axis (the record puts the longer side first);
         a height the drawing prints with a tolerance is nominal here and made the maximum by HEIGHT
axes     {page: {panel number: (value in the panel, x (first, last, step[, 'log'[, tolerance]]), y (...)[, kind])}} for panels whose labels are outlines or misplaced; x None keeps the printed axes; 'skip' leaves one out
         a name may be (value, 'XEL4014') when two sizes share the value; names of one level in rising order
ribbons  pages on which a curve is drawn as the filled outline of its stroke
crop     right edge, points, of a table that has the notes printed beside it
notes    numbers of the sheet's notes where they differ; None when there is none
part_notes {part: [text]}, lf_gap (why the L against frequency figure is not used)
L_scale  µH per unit of the table's inductance column (0.001 for nH); dcr_scale mOhm per unit of its DCR columns
outline_drawing  the drawing's numbers are outlines, so the declared ones cannot be searched in the text
misprint parts whose row of the SPICE table is not used because it is a misprint beyond doubt; the row is quoted in an ambiguity
accept   {part: reasons} a disagreement looked at in the figure and kept: drop, level, late
"""

MARKED = {'1':'winding start (short lead, marked by the top bar; connect the high dv/dt node here)','2':'winding end'}
DOT = {'1':'winding start (marked by the dot; connect the high dv/dt node here)','2':'winding end'}
START = {'1':'winding start (short lead, indicated by the dash number of the marking; connect the high dv/dt node here for the lowest EMI)','2':'winding end'}
PLAIN = {'1':'winding terminal','2':'winding terminal'}


def _pads(L,W,H,w=None,h=None,pitch=None,loc='mechanical drawing and Recommended Land Pattern',pins=MARKED,gap=None):
    if gap:
        pitch = round(w+gap,3)
    p = dict(body=(L,W,H),pins=pins,loc=f'{loc}: pads {w} × {h} mm, {pitch} mm centre to centre'+(f' (computed from the {gap} mm printed between the pads)' if gap else '')
             +f'; body {L} mm along the terminal axis × {W} mm (nominal), height {H} mm max')
    p['pads'] = (w,h,pitch)
    if gap:
        p['printed'] = (L,W,H,w,h,gap)
    return p



def _rects(L,W,H,rects,says,height,pins=PLAIN,where='mechanical drawing and Recommended Land Pattern'):
    """C-shaped pads: rects (x, y, w, h) of the right-hand pad, inside its copper; the left one is the mirror image."""
    return dict(body=(L,W,H),rects=rects,printed=(L,W,H),pins=pins,loc=f'{where}: {says} Body {L} × {W} mm (case without terminations), height {H} mm {height}')


def _bracket(L,H,out,spine,tip,arm,edge,tall=None,height='nominal'):
    """The two bracket pads of the LPS series: out across both pads, spine and tip between the inner faces of spines and arm ends, arm between the arms, edge the straight outer side."""
    tall = tall or out
    w,h,e = round((out-spine)/2,4),round((spine-tip)/2,4),round((tall-arm)/2,4)
    return _rects(L,L,H,[(round((out+spine)/4,4),0,w,edge),(round((spine+tip)/4,4),round((tall+arm)/4,4),h,e),(round((spine+tip)/4,4),-round((tall+arm)/4,4),h,e)],
        f'each pad is a bracket opening towards the centre, both inside {out} × {tall} mm with cut corners; spines {spine} mm apart, arm ends {tip} mm apart, arms {arm} mm apart, straight outer side {edge} mm. '
        'lands_mm holds three rectangles for each pad computed from these; the chamfers are left out.',height)


def _round(L,H,out,strip,dia,height='max',pins=PLAIN):
    """Two pads that are strips of a square with a round hole cut out (MSS5121 to MSS7341): rectangles inside the copper."""
    x0,r = out/2-strip,dia/2
    y0 = (r*r-x0*x0)**.5
    s = out/2-r
    return _rects(L,L,H,[(round(out/2-s/2,4),0,round(s,4),out),*((round((x0+r)/2,4),sgn*round((y0+out/2)/2,4),round(r-x0,4),round(out/2-y0,4)) for sgn in (1,-1))],
        f'two {out} × {strip} mm strips at the ends of a {out} mm square with a {dia} mm circle cut out (drawn one above the other; this record puts the terminal axis on x). '
        'lands_mm holds three rectangles for each pad inside the copper, computed from these numbers.',height,pins)


def _pair(L,W,H,w,h,pitch,height='nominal',pins=PLAIN):
    return dict(_pads(L,W,H,w,h,pitch,pins=pins),loc=f'mechanical drawing and Recommended Land Pattern: two {h} × {w} mm pads on {pitch} mm centres (drawn one above the other; this record puts the terminal axis on x). '
                f'Body {L} mm along the terminal axis × {W} mm (nominal), height {H} mm {height}')


def _three(L,W,H,lands,printed,says,height='max',live=False,size='',where='mechanical drawing and Recommended Land Pattern'):
    """Two winding pads and a third pad that only holds the part; lands as [pin, x, y, w, h], y down as in lands_mm."""
    hold = 'mounting pad for stability only; connected to the winding inside the part, must not be connected to ground or any circuit' if live else 'mounting pad for stability only'
    return dict(body=(L,W,H),lands=lands,printed=(L,W,H,*printed),pins=dict(PLAIN,**{'3':hold}),loc=f'{where}: {says} Body {L} × {W} mm{size}, height {H} mm {height}')


def _side(L,W,H,w,h,gap,across,w3,h3,height='max',size=''):
    """SER parts with pads 1 and 2 in one column and pad 3 in the other; the origin is the centre of the whole land pattern."""
    out = w+across+w3
    x1,x3,y = round(w/2-out/2,4),round(out/2-w3/2,4),round((h+gap)/2,4)
    return _three(L,W,H,[[1,x1,-y,w,h],[2,x1,y,w,h],[3,x3,0,w3,h3]],(w,h,gap,across,w3,h3),
        f'pads 1 and 2 {w} × {h} mm, one above the other with {gap} mm between them; {across} mm across to pad 3, {w3} × {h3} mm. Origin at the centre of the land pattern.',height,size=size)


def _front(L,W,H,w,h,gap,w3,h3,up,down,printed,live,height='max',**k):
    """SER parts with pads 1 and 2 in front of the body and pad 3 behind it; up and down are the inner edges of pad 3 and of pads 1, 2 from the centre line of the body."""
    x,y = round((w+gap)/2,4),round(down+h/2,4)
    return _three(L,W,H,[[1,-x,y,w,h],[2,x,y,w,h],[3,0,-round(up+h3/2,4),w3,h3]],printed,
        f'pads 1 and 2 {w} × {h} mm with {gap:g} mm between them, inner edges {down:g} mm from the centre line of the body; pad 3 {w3} × {h3} mm on the other side, inner edge {up} mm from it. Origin on that centre line.',height,live,**k)

ONE = 'L dt dm srf i30 r20 r40'
THREE = 'L dt dm srf i10 i20 i30 r20 r40'
PADS40 = (.98,3.4,2.37)
PADS50 = (1.18,4.7,3.31)
PADS60 = (1.43,5.5,4.04)
PADS15 = (3.18,13.2,10.6)
MISPRINT = 'inductance_vs_current, figure vs table: the panel\'s inductance axis is printed {0} and would put the curve at {2} at 0 A; it is read as {1}, the only decade that fits the table value and the saturation current.'
LABEL = 'inductance_vs_current, figure vs table: one label of the panel\'s inductance axis is printed {0}; the other labels ({1}) make it {2}, which is used.'
X = 'Shielded Power Inductors - '
S = X
MAX = 'L tol dm srf i10 i20 i30 r20 r40'          # maximum DCR only
MAX0 = 'L dm srf i10 i20 i30 r20 r40'
BOTH = 'L tol dt dm srf i10 i20 i30 r20 r40'
LPS = dict(cols=MAX0,dcr_scale=1000,crop=366,outline_drawing=True)
MSS = dict(cols=MAX,crop=366,outline_drawing=True,notes=dict(dcr=None,srf=3,isat=4,irms=5))

SERIES = {
 'XAL40xx':dict(ds='xal4000',spice='spice_xal40xx',title=X+'XAL40xx',cols=ONE,heads=('XAL4020','XAL4030','XAL4040'),
   package={'XAL4020':_pads(4.0,4.0,2.1,*PADS40),'XAL4030':_pads(4.0,4.0,3.1,*PADS40),'XAL4040':_pads(4.0,4.0,4.1,*PADS40)}),
 'XAL50xx':dict(ds='xal50xx',title=X+'XAL50xx',cols=ONE,outline_drawing=True,heads=('XAL5030','XAL5050'),
   package={'XAL5030':_pads(5.28,5.48,3.1,*PADS50),'XAL5050':_pads(5.28,5.48,5.1,*PADS50)}),
 'XAL60xx':dict(ds='xal60xx',title=X+'XAL60xx',cols=ONE,heads=('XAL6030','XAL6060'),
   package={'XAL6030':_pads(6.36,6.56,3.1,*PADS60),'XAL6060':_pads(6.36,6.56,6.1,*PADS60)}),
 'XAL6020':dict(ds='xal6020',title=X+'XAL6020',cols=ONE,package={'XAL6020':_pads(6.36,6.56,2.1,*PADS60)}),
 'XAL7020':dict(ds='xal7020',title=X+'XAL7020',cols=ONE,package={'XAL7020-(151|271)':_pads(7.5,7.5,2.05,1.78,6.5,4.72),'XAL7020':_pads(7.5,7.5,2.0,1.78,6.5,4.72)}),
 'XAL7030':dict(ds='xal7030',title=X+'XAL7030',cols=ONE,package={'XAL7030-(161|301|601|102|152|222|272|332)':_pads(7.5,7.5,3.1,1.78,6.5,gap=2.94),'XAL7030':_pads(7.5,7.5,3.1,1.58,6.5,gap=2.94)}),
 'XAL7050':dict(ds='xal7050',title=X+'XAL7050',cols=ONE,outline_drawing=True,package={'XAL7050':_pads(7.2,7.5,5.0,1.92,6.5,4.82)},ribbons=(2,),
   axes={2:{1:([10,22,33,47],(.1,100,None,'log'),(1,1000,None,'log'),'lf'),2:(15,(0,10,2),(0,20,5,'linear',.02))}}),
 'XAL7070':dict(ds='xal7070',title=X+'XAL7070',cols=ONE,outline_drawing=True,table_pages=(2,2),facts_pages=(1,2),package={'XAL7070':_pads(7.2,7.5,7.0,1.92,6.5,4.82)},
   figures_on_1=True,axes={1:{0:([47,22,10,6.8,4.7,2.2,1.8,1.2,1.0,.8,.65,.3],(.1,100,None,'log'),(.1,1000,None,'log'),'lf')},
    3:{0:(.16,(0,90,10),(0,.24,.04)),1:(1.0,(0,40,4),(0,1.6,.4)),2:(.30,(0,60,10),(0,.5,.1)),3:(1.2,(0,40,4),(0,2.0,.4)),4:(.55,(0,50,5),(0,.8,.1)),
     5:(1.8,(0,30,5),(0,2.4,.4)),6:(.65,(0,50,5),(0,1.0,.2)),7:(2.2,(0,25,5),(0,3.0,.6)),8:(.8,(0,45,5),(0,1.2,.2)),9:(3.3,(0,25,5),(0,5,1))},
    4:{0:(4.7,(0,20,2),(0,8,2)),1:(15,(0,10,2),(0,20,5)),2:(5.6,(0,15,1),(0,8,2)),3:(18,(0,10,2),(0,24,4)),4:(6.8,(0,15,1),(0,10,2)),
     5:(22,(0,10,2),(0,30,10)),6:(10,(0,12,2),(0,16,4)),7:(33,(0,8,1),(0,40,10)),8:(12,(0,12,2),(0,16,4)),9:(47,(0,6,1),(0,60,10))}}),
 'XAL8050':dict(ds='xal8050',title=X+'XAL8050',cols=THREE,outline_drawing=True,package={'XAL8050':_pads(8.1,8.6,5.0,1.78,7.0,5.16)}),
 'XAL8080':dict(ds='xal8080',title=X+'XAL8080',cols=ONE,outline_drawing=True,package={'XAL8080':_pads(8.1,8.6,8.0,1.78,7.0,5.16)},
   axes={2:{5:(12,(0,14,2),(0,16,4)),7:(15,(0,12,2),(0,20,5)),9:(18,(0,10,2),(0,25,5))},
    3:{0:(22,(0,10,2),(0,30,10)),1:([47,22,15,10,6.8,4.7,2.2,1.0,.68],(.1,100,None,'log'),(.1,1000,None,'log',.015),'lf'),2:(33,(0,8,2),(0,40,10)),3:(47,(0,6,1),(0,60,20))}}),
 'XAL1010':dict(ds='xal1010',title=X+'XAL1010',cols=ONE,package={'XAL1010':_pads(10.0,11.3,10.0,2.38,9.0,6.65)}),
 'XAL1030':dict(ds='xal1030',title=X+'XAL1030',cols=ONE,package={'XAL1030':_pads(10.0,11.3,3.1,2.38,9.0,6.65)}),
 'XAL1060':dict(ds='xal1060',title=X+'XAL1060',cols=ONE,package={'XAL1060':_pads(10.0,11.3,6.0,2.38,9.0,6.65)},
   axes={2:{5:(3.3,(0,36,2),(0,5,1))}}),
 'XAL1350':dict(ds='xal1350',title=X+'XAL1350',cols='L tol dt dm srf i30 r20 r40',package={'XAL1350':_pads(13.0,14.0,5.0,2.98,12.0,8.6)}),
 'XAL1510':dict(ds='xal1510',title=X+'XAL1510',cols=ONE,package={'XAL1510-333':_pads(15.2,16.2,11.0,*PADS15),'XAL1510':_pads(15.2,16.2,10.0,*PADS15)},
   axes={2:{0:(4.7,(0,50,5),(0,6,1))}}),
 'XAL1513':dict(ds='xal1513',title=X+'XAL1513-153',cols=ONE,package={'XAL1513':_pads(15.2,16.2,13.0,*PADS15)}),
 'XAL1580':dict(ds='xal1580',title=X+'XAL1580',cols=ONE,package={'XAL1580-(401|741|102)':_pads(15.2,16.2,8.2,*PADS15),'XAL1580':_pads(15.2,16.2,8.0,*PADS15)},
   axes={3:{0:([.40,.74,1.0,1.3,2.0,3.0,4.5,6.1],(.1,100,None,'log'),(.1,10,None,'log'),'lf')}}),
 'XEL3515':dict(ds='xel3515',title=X+'XEL3515',cols=THREE,L_scale=.001,package={'XEL3515':_pads(3.2,3.5,1.5,.81,3.2,1.8)}),
 'XEL3520':dict(ds='xel3520',title=X+'XEL3520',cols=THREE,package={'XEL3520':_pads(3.2,3.5,2.0,.81,3.2,1.8)},
   axes={2:{0:(.07,(0,22,2),(0,.1,.02))}},lf_gap='prints the L against frequency figure with an axis 100 times too high for all its curves; it is not used.',
   part_notes={'XEL3520-700':[MISPRINT.format('0-1.0 µH','0-0.10 µH','0.73 µH')]}),
 'XEL3530':dict(ds='xel3530',title=X+'XEL3530',cols=THREE,package={'XEL3530':_pads(3.2,3.5,3.0,.81,3.2,1.8)}),
 'XEL401x':dict(ds='xel4012',title=X+'XEL4012, XEL4014',cols='L tol '+ONE[2:],L_scale=.001,heads=('XEL4012','XEL4014'),
   package={'XEL4012':_pads(4.0,4.0,1.2,*PADS40),'XEL4014':_pads(4.0,4.0,1.4,*PADS40)},
   axes={2:{0:(92,(0,40,5),(0,120,20)),1:([92,(220,'XEL4012'),(220,'XEL4014'),330,560,780],(1,1000,None,'log'),(10,10000,None,'log'),'lf'),2:(220,(0,25,5),(0,300,50)),3:(220,(0,25,5),(0,300,50)),
     4:(330,(0,20,2),(0,500,100)),5:(560,(0,15,1),(0,700,100)),6:(780,(0,14,1),(0,1000,200))}}),
 'XEL4020':dict(ds='xel4020',title=X+'XEL4020',cols=ONE,package={'XEL4020-800':_pads(4.0,4.0,2.2,*PADS40),'XEL4020':_pads(4.0,4.0,2.1,*PADS40)},
   axes={2:{0:(.08,(0,50,5),(0,.12,.02))}}),
 'XEL4030':dict(ds='xel4030',title=X+'XEL4030',cols=ONE,outline_drawing=True,package={'XEL4030-(101|201|301)':_pads(4.0,4.0,3.2,*PADS40),'XEL4030':_pads(4.0,4.0,3.1,*PADS40)}),
 'XEL5020':dict(ds='xel5020',title=X+'XEL5020',cols=ONE,outline_drawing=True,package={'XEL5020-101':_pads(5.28,5.48,2.2,*PADS50),'XEL5020':_pads(5.28,5.48,2.1,*PADS50)},axes={2:{3:(.38,(0,40,5),(0,.5,.1))}}),
 'XEL5030':dict(ds='xel5030',title=X+'XEL5030',cols=ONE,package={'XEL5030-(131|261|421|601)':_pads(5.28,5.48,3.2,*PADS50),'XEL5030':_pads(5.28,5.48,3.1,*PADS50)},
   axes={3:{0:(.13,(0,65,5),(0,.16,.04))}},part_notes={'XEL5030-131':[MISPRINT.format('0-1.6 µH','0-0.16 µH','1.30 µH')]}),
 'XEL5050':dict(ds='xel5050',title=X+'XEL5050',cols=THREE,lf_gap='prints the L against frequency figure with an axis 10 times too high for all its curves; it is not used.',package={'XEL5050-(141|281|471|681|901|122)':_pads(5.28,5.48,5.3,*PADS50),'XEL5050-(182|222)':_pads(5.28,5.48,5.2,*PADS50),
   'XEL5050':_pads(5.28,5.48,5.1,*PADS50)}),
 'XEL6030':dict(ds='xel6030',title=X+'XEL6030',cols=ONE,package={'XEL6030-(151|281|471|821)':_pads(6.36,6.56,3.2,*PADS60),'XEL6030':_pads(6.36,6.56,3.1,*PADS60)},accept={'XEL6030-821':('late',)},
   part_notes={'XEL6030-821':['inductance_vs_current, figure vs table: the current labels of this panel stand one grid line (1 A) off: the frame begins at 1 A by the labels 5-35 A but is labelled 0. The labels 5-35 A were used; near zero the current may read up to 1 A high.']}),
 'XEL6060':dict(ds='xel6060',title=X+'XEL6060',cols=THREE,package={'XEL6060':_pads(6.36,6.56,6.1,*PADS60)},
   axes={2:{1:(2.2,(0,28,2),(0,3,.5)),6:(1.0,(0,40,5),(0,1.4,.2))},3:{1:([.33,.56,.82,1.0,1.5,2.2,2.7,4.7,6.8,8.2,12,33],(.1,100,None,'log'),(.1,100,None,'log'),'lf'),2:(33,(0,8,1),(0,40,10))}}),
 'XGL4020':dict(ds='xgl4020',title=X+'XGL4020',cols=THREE,package={'XGL4020':_pads(4.0,4.0,2.1,*PADS40)},
   axes={2:{0:(.04,None),2:(.11,(0,45,5),(0,.14,.02)),4:(.25,(0,30,5),(0,.3,.05))}}),
 'XGL4030':dict(ds='xgl4030',title=X+'XGL4030',part_notes={'XGL4030-131':[LABEL.format('0.50 µH','0, 0.10, 0.15 and 0.20 µH','0.05 µH')]},cols=THREE,outline_drawing=True,package={'XGL4030':_pads(4.0,4.0,3.1,*PADS40)},
   axes={2:{0:(.045,(0,60,10),(0,.06,.02)),1:(.47,(0,25,5),(0,.8,.2,'linear',.012)),2:(.13,(0,50,10),(0,.2,.05,'linear',.012)),3:(.62,(0,20,4),(0,.8,.2,'linear',.012)),4:(.27,(0,30,5),(0,.4,.1)),
     5:(.76,(0,20,4),(0,1.0,.2)),6:(.30,(0,30,5),(0,.4,.1)),7:(1.0,(0,20,5),(0,1.5,.5)),8:(.40,(0,30,5),(0,.5,.1)),9:(1.2,(0,16,2),(0,2,.5))},
    3:{0:(1.5,(0,15,3),(0,2,.4)),1:(6.8,(0,6,1),(0,10,2)),2:(2.2,(0,12,2),(0,3,1)),3:(8.2,(0,6,1),(0,10,2)),4:(3.3,(0,10,2),(0,5,1)),
     5:(10,(0,6,1),(0,12,2)),6:(4.7,(0,8,1),(0,8,2)),7:(12,(0,5,1),(0,16,4,'linear',.012)),8:(5.6,(0,8,1),(0,8,2))},
    4:{0:([.045,.13,.30,.47,.76,1.0,1.5,2.2,3.3,4.7,6.8,10,12],(.1,1000,None,'log'),(.01,100,None,'log'),'lf')}}),
 'XGL6060':dict(ds='xgl6060',title=X+'XGL6060',cols=THREE,outline_drawing=True,table_pages=(2,2),facts_pages=(1,2),figures_on_1=True,package={'XGL6060':_pads(6.51,6.71,6.1,*PADS60)},
   axes={1:{0:([.22,.47,.68,1.0,2.2,4.7,6.8,10,15,22,33,47],(.1,1000,None,'log'),(.1,1000,None,'log'),'lf')},
    3:{0:(.22,(0,60,10),(0,.3,.05)),1:(1.5,(0,25,5),(0,2,.5)),2:(.47,(0,45,5),(0,.6,.2)),3:(1.8,(0,25,5),(0,2,.5)),4:(.68,(0,40,5),(0,1,.2)),
     5:(2.2,(0,25,5),(0,3,1)),6:(1.0,(0,35,5),(0,1.2,.2)),7:(3.3,(0,25,5),(0,4,1)),8:(1.2,(0,30,5),(0,1.6,.4)),9:(4.7,(0,16,2),(0,6,2))},
    4:{0:(5.6,(0,14,2),(0,8,2)),1:(15,(0,10,2),(0,20,4)),2:(6.8,(0,14,2),(0,8,2)),3:(18,(0,8,1),(0,25,5)),4:(8.2,(0,12,2),(0,10,2)),
     5:(22,(0,8,1),(0,30,10)),6:(10,(0,12,2),(0,12,2)),7:(33,(0,6,1),(0,50,10)),8:(12,(0,10,2),(0,16,4)),9:(47,(0,5,1),(0,60,20))}}),
 'XFL3012':dict(ds='xfl3012',title='Shielded Power Inductor - XFL3012',cols=THREE,dcr_scale=1000,outline_drawing=True,table_pages=(2,2),facts_pages=(1,2),figures_on_1=True,
   package={'XFL3012':_pads(3.0,3.0,1.3,1.0,2.9,2.03,pins=DOT)},
   axes={3:{0:(.33,(0,4,.5),(0,.5,.1)),2:(.56,(0,4,.5),(0,1,.2)),4:(.68,(0,4,.5),(0,1,.2)),7:(10,(0,1,.1),(0,15,5))}}),
 'XFL4012':dict(ds='xfl4012',title=X+'XFL4012',cols=THREE,package={'XFL4012':_pads(4.0,4.0,1.2,*PADS40)},axes={2:{3:(.47,(0,8,1),(0,.8,.1)),4:(.6,(0,8,1),(0,1,.2))}},
   part_notes={'XFL4012-471':[MISPRINT.format('0-8 µH','0-0.8 µH','4.7 µH')],'XFL4012-601':[MISPRINT.format('0-10 µH','0-1.0 µH','6.3 µH')]}),
 'XFL4015':dict(ds='xfl4015',title=X+'XFL4015',cols=THREE,package={'XFL4015':_pads(4.0,4.0,1.6,*PADS40)},axes={2:{4:(.7,(0,7,1),(0,1,.2))}},
   part_notes={'XFL4015-181':[LABEL.format('0.03 µH','0 to 0.25 µH in steps of 0.05','0.30 µH')],'XFL4015-701':[MISPRINT.format('0-10 µH','0-1.0 µH','6.6 µH')]}),
 'XFL4020':dict(ds='xfl4020',title=X+'XFL4020',cols=THREE,package={'XFL4020':_pads(4.0,4.0,2.1,*PADS40)},
   axes={2:{0:(.12,(0,16,2),(0,.16,.04)),2:(.24,(0,10,2),(0,.4,.1)),4:(.33,(0,8,2),(0,.5,.1)),6:(.47,(0,8,2),(0,.8,.2)),8:(.56,(0,6,1),(0,.8,.2))},
     3:{0:([.12,.24,.33,.47,.56,1.0,1.5,2.2,3.3,4.7],(.1,100,None,'log'),(.1,10,None,'log'),'lf')}},
   accept={'XFL4020-152':('drop',),'XFL4020-472':('drop',)},part_notes={'XFL4020-331':[MISPRINT.format('0-5.0 µH','0-0.5 µH','3.3 µH')]}),
 'XFL4030':dict(ds='xfl4030',title=X+'XFL4030',cols=THREE,package={'XFL4030':_pads(4.0,4.0,3.1,*PADS40)}),
 'XFL501x':dict(ds='xfl5015',title=X+'XFL5015, XFL5018',cols=THREE,heads=('XFL5015','XFL5018'),package={'XFL5015':_pads(5.28,5.48,1.5,*PADS50),'XFL5018':_pads(5.28,5.48,1.8,*PADS50)},
   axes={2:{3:(2.2,(0,5,1),(0,3,.5,'linear',.045))},3:{0:([.22,.42,.68,1.2,1.5,2.2,3.3],None,None,'lf')}}),
 'XFL5030':dict(ds='xfl5030',title=X+'XFL5030',cols=THREE,accept={'XFL5030-561':('drop',)},package={'XFL5030':_pads(5.28,5.48,3.1,*PADS50)},
   axes={2:{2:(.56,(0,10,1,'linear',.01),(0,.8,.2)),4:(2.2,(0,5,.5,'linear',.01),(0,3,.5)),6:(4.7,(0,4,.5),(0,6,1))}}),
 'XFL6012':dict(ds='xfl6012',title=X+'XFL6012',cols=THREE,package={'XFL6012':_pads(6.36,6.56,1.2,*PADS60)}),
 'LPS3010':dict(LPS,ds='lps3010',title=S+'LPS3010',package={'LPS3010':_bracket(2.95,.9,3.30,1.78,1.02,1.65,2.54,3.05)}),
 'LPS3015':dict(LPS,ds='lps3015',title=S+'LPS3015',package={'LPS3015':_bracket(2.95,1.4,3.30,1.78,1.02,1.65,2.54,3.05)}),
 'LPS3314':dict(LPS,ds='lps3314',title=S+'LPS3314',accept={'LPS3314-102':('drop',),'LPS3314-103':('drop',)},package={'LPS3314':_bracket(3.30,1.3,3.70,2.65,1.60,1.77,2.65)}),
 'LPS4018':dict(LPS,ds='lps4018',title=S+'LPS4018',accept={'LPS4018-102':('drop',)},cols=MAX,axes={2:{0:([1.0,4.7,22,680],(.01,10,None,'log'),(.1,10000,None,'log'),'lf'),1:([1.0,4.7,22,680],(.01,10,None,'log'),(.1,10000,None,'log'),'li')}}),
 'LPS5010':dict(LPS,ds='lps5010',title=S+'LPS5010',package={'LPS5010':_bracket(4.80,.9,5.51,3.40,1.52,3.40,3.40)}),
 'LPS5015':dict(LPS,ds='lps5015',title=S+'LPS5015',package={'LPS5015':_bracket(4.80,1.4,5.51,3.40,1.52,3.40,3.40)}),
 'LPS5030':dict(LPS,ds='lps5030',title=S+'LPS5030',accept={'LPS5030-104':('drop',)}),
 'LPS6225':dict(LPS,ds='lps6225',title=S+'LPS6225',accept={'LPS6225-335':('drop',)},package={'LPS6225':_bracket(6.00,2.4,6.60,4.25,2.00,4.20,4.25)}),
 'LPS6235':dict(LPS,ds='lps6235',title=S+'LPS6235'),
 'MSS5121':dict(MSS,ds='mss5121',title=S+'MSS5121',dcr_scale=1000,cols=MAX0,package={'MSS5121':_round(5.1,2.2,5.08,1.74,4.05)}),
 'MSS5131':dict(MSS,ds='mss5131',title=S+'MSS5131',dcr_scale=1000,cols=MAX0,package={'MSS5131':_round(5.1,3.1,5.08,1.74,3.50)}),
 'MSS6122':dict(MSS,ds='mss6122',title=S+'MSS6122',dcr_scale=1000,cols=MAX0,package={'MSS6122':_round(6.1,1.85,6.0,2.0,4.85,'nominal')}),
 'MSS6132':dict(MSS,ds='mss6132',title=S+'MSS6132',dcr_scale=1000,cols=MAX0,package={'MSS6132':_round(6.1,2.85,6.0,2.0,4.85,'nominal',START)}),
 'MSS7331':dict(MSS,ds='mss7331',title=S+'MSS7331',accept={'MSS7331-393':('drop',),'MSS7331-104':('drop',)},dcr_scale=1000,cols=BOTH,table_pages=(2,2),facts_pages=(1,2),figures_on_1=True,crop=612,package={'MSS7331':_round(7.3,3.1,7.1,2.5,5.65)}),
 'MSS7341':dict(MSS,ds='mss7341',title=S+'MSS7341',axes={2:{0:'skip'}},dcr_scale=1000,cols=BOTH,table_pages=(2,2),facts_pages=(1,2),figures_on_1=True,crop=612,notes=dict(dcr=None),package={'MSS7341':_round(7.3,4.1,7.1,2.5,5.65)}),
 'MSS1038':dict(MSS,ds='mss1038',title=S+'MSS1038',package={'MSS1038':_pair(10.2,10.0,3.8,1.78,3.56,9.40)}),
 'MSS1048':dict(MSS,ds='mss1048',title=S+'MSS1048',package={'MSS1048':_pair(10.2,10.0,4.8,1.78,3.56,9.40)}),
 'MSS1210':dict(MSS,ds='mss1210',title=S+'MSS1210',accept={'MSS1210-103':('drop',)},dcr_scale=1000,cols=BOTH,table_pages=(2,2),facts_pages=(1,2),figures_on_1=True,crop=612,notes={},package={'MSS1210':_pair(12.0,12.0,10.0,3.0,5.5,9.5,pins=START)}),
 'MSS1246':dict(MSS,ds='mss1246',title=S+'MSS1246',cols=BOTH,table_pages=(2,2),facts_pages=(1,2),figures_on_1=True,crop=612,notes={},package={'MSS1246':_pair(12.0,12.0,4.6,4.0,5.5,8.5,pins=START)}),
 'MSS1260':dict(MSS,ds='mss1260',title=S+'MSS1260',misprint=('MSS1260-154',),cols=BOTH,crop=385,notes={},package={'MSS1260':_pair(12.0,12.0,6.0,4.0,5.5,8.5,pins=START)}),
 'MSS1278':dict(MSS,ds='mss1278',title=S+'MSS1278',misprint=('MSS1278-183',),cols=BOTH,crop=385,notes={},package={'MSS1278':_pair(12.0,12.0,7.8,4.0,5.5,8.5,pins=START)}),
 'MSS1583':dict(MSS,ds='mss1583',title=S+'MSS1583',dcr_scale=1000,cols=BOTH,crop=612,notes={},package={'MSS1583':_pair(15.0,15.0,8.6,3.8,6.0,11.5,'max')}),
 'MSS7348':dict(MSS,ds='mss7348',title=S+'MSS7348',cols=THREE,dcr_scale=1000,crop=612,notes=dict(dcr=None,srf=3,isat=4,irms=5),package={'MSS7348':dict(_pads(7.0,7.0,4.8,1.6,2.2,gap=4.4,pins=PLAIN))},
   axes={2:{0:([3.3,10,33,100,330,1000],None,None,'lf'),1:([3.3,10,33,100,330,1000],None,None,'li')}},
   say=['The headings of the two figures of Doc 879-2 are exchanged: the panel headed "Typical L vs Current" has the axis title Frequency (MHz) and rises towards the SRF of the table, the one headed "Typical L vs Frequency" has the axis title Current (A). The axis titles were followed.']),
 'SER1052':dict(ds='ser1052',title=X+'SER1052',accept={'SER1052-572':('drop',)},cols=MAX0,crop=366,facts=dict(column_tolerance=20.),package={'SER1052':_side(10.9,10.2,5.2,2.30,3.00,3.00,5.47,3.40,3.18)}),
 'SER1360':dict(ds='ser1360',title=X+'SER1360',accept={'SER1360-402':('drop',),'SER1360-802':('drop',)},cols=THREE,axes={2:{2:'skip'}},package={'SER1360':_side(12.7,12.6,5.45,2.26,3.07,4.14,8.38,2.26,2.77,'nominal (±0.35)')}),
 'SER1390':dict(ds='ser1390',title=X+'SER1390',cols=THREE,package={'SER1390':_side(12.7,12.6,9.0,2.26,3.07,4.14,8.38,2.26,2.77)}),
 'SER1400':dict(ds='ser1400',title=X+'SER1400',accept={'SER1412-301':('drop',),'SER1412-501':('drop',),'SER1408-501':('drop',)},cols=THREE+' skip skip skip',heads=('SER1408','SER1410','SER1412'),
   package={f'SER{h}':dict(body=(15.24,12.0,H),lands=[[1,-4.415,1.09,3.3,9.02],[2,4.415,1.09,3.3,9.02]],printed=(15.24,12.0,H,3.3,9.02,8.83,5.6),pins=PLAIN,
      loc=f'mechanical drawing and Recommended Land Pattern (p. 2): two pads 3.30 × 9.02 mm on 8.83 mm centres, lower ends 5.60 mm from the centre line of the core, which is the origin; body 15.24 × 12.00 mm max including the winding, height {H} mm max (table)')
      for h,H in ((1408,8.26),(1410,10.56),(1412,12.66))},
   axes={3:{**{n:([(v,'SER1412') for v in (.3,.5,.68,1.0,1.2,1.5,2.0,3.6)],None,None,k) for n,k in ((0,'lf'),(1,'li'))},
            **{n:([(.3,'SER1408'),(.5,'SER1408'),(.68,'SER1408'),(1.0,'SER1408'),(1.5,'SER1410'),(2.0,'SER1410')],None,None,k) for n,k in ((2,'lf'),(3,'li'))}}}),
 'SER1590':dict(ds='ser1590',title=X+'SER1590',cols='L dt dm srf i10 i20 i30 r40',axes={2:{2:'skip'}},package={'SER1590':_front(15.75,16.26,10.16,3.81,4.06,4.57,6.35,3.81,3.81,8.89-3.81,(3.81,4.06,4.57,6.35,8.89),True,size=' max including the leads')}),
 'SER2000':dict(ds='ser2000',title='Shielded Power Inductor - SER2000',misprint=('SER2011-102',),cols='L dt dm srf i10 r20 r40 skip',crop=360,table_pages=(2,2),facts_pages=(1,2),heads=tuple(f'SER20{n:02}' for n in range(9,15)),
   facts=dict(column_tolerance=20.,mass_by_head={'SER2009':(6.65,6.89),'SER2010':(7.46,7.90),'SER2011':(8.63,9.08),'SER2012':(9.92,10.3),'SER2013':(10.8,11.4),'SER2014':(11.7,12.4)}),
   axes={4:{n:(None,None,None,'li') for n in range(6)}},
   package={h:_front(19.18,18.70,H,3.81,4.70,6.60,7.37,4.06,5.33,round(11.94-5.33,2),(3.81,4.7,6.6,7.37,4.06,5.33,11.94),True,size=' (nominal, including the leads)')
      for h,H in (('SER2009',8.64),('SER2010',9.40),('SER2011',10.67),('SER2012',11.94),('SER2013',12.95),('SER2014',13.97))}),
 'SER2211':dict(ds='ser2211',title=X+'SER2211',cols=THREE,package={'SER2211':_side(19.2,22.5,10.5,4.25,5.50,7.80,11.0,4.25,5.50,size=' max')},
   say=['Doc 1084-2 prints "Parts shown are preproduction products available for evaluation only."'],part_notes={'SER2211-123':['The figures label this curve 12.2 µH, the table gives 12.0 µH.']}),
 'SER2900':dict(ds='ser2900',title=X+'SER2900',accept={'SER2915L-152':('drop',),'SER2915H-222':('drop',)},part_notes={'SER2915H-222':['The 2.2 µH curve of the figure is one straight line that rises slowly to the end of the axis (100 A) and shows no saturation, although the table gives a 10 % drop at 100 A.'],'SER2915L-152':['The 1.5 µH curve of the figure rises slowly to the end of the axis (100 A) and shows no saturation, although the table gives a 10 % drop at 100 A.']},cols=THREE,crop=392,pack='',facts=dict(column_tolerance=10.,mass_by_head={'SER2915L':(28.5,28.5),'SER2915H':(29.7,29.7),'SER2918H':(35.7,35.7)}),
   heads=('SER2915L','SER2915H','SER2918H'),axes={3:{0:(None,None,None,'li'),2:([33,22,15,10,6.8,4.7,3.3,2.2],None,None,'li'),4:(None,None,None,'li')}},
   package={h:_front(27.9,27.94,H,5.33,5.59,4.82,6.35,5.28,5.08,11.56,(5.33,5.59,2.41,6.35,5.28,5.08,11.56),False,size=' max including the leads') for h,H in (('SER2915L',15.36),('SER2915H',15.36),('SER2918H',17.78))}),
}

# The drawing prints these heights with a tolerance: nominal, plus, minus, what its footnote adds to the height for the terminations; body_mm takes the largest
HEIGHT = {'LPS3010':(.9,.1,.1,.13),'LPS3015':(1.4,.1,.1,.13),'LPS3314':(1.3,.1,.15,0),'LPS5010':(.9,.1,.1,.13),'LPS5015':(1.4,.1,.1,.13),'LPS6225':(2.4,.1,.1,.13),
 'MSS1038':(3.8,.2,.2,0),'MSS1048':(4.8,.3,.3,0),'MSS1210':(10.0,.2,.2,0),'MSS1246':(4.6,.2,.2,0),'MSS1260':(6.0,.2,.2,0),'MSS1278':(7.8,.25,.25,0),
 'MSS6122':(1.85,.35,.15,0),'MSS6132':(2.85,.35,.35,0),'SER1360':(5.45,.35,.35,0)}
for _name,(_nom,_up,_down,_add) in HEIGHT.items():
    _p = SERIES[_name]['package'][_name]
    _tol = f'±{_up:g}' if _up==_down else f'+{_up:g}/-{_down:g}'
    _old = f"height {_nom} mm nominal"+(' (±0.35)' if _name=='SER1360' else '')
    if _p['body'][2]!=_nom or not _p['loc'].endswith(_old):
        raise ValueError(f'{_name}: height declared twice with different numbers')
    _p.setdefault('printed',(*_p['body'],*_p.get('pads',())))
    _p['body'] = (*_p['body'][:2],round(_nom+_up+_add,3))
    _p['loc'] = _p['loc'][:-len(_old)]+f"height {_nom} {_tol} mm; body_mm holds the maximum height"+(' including the terminations' if _add else '')
    _p['thick'] = dict(min=round(_nom-_down,3),typ=_nom,max=round(_nom+_up+_add,3),
        cond=f'height {_nom} {_tol} mm'+(f'; the maximum adds the {_add} mm the sheet gives for the terminations' if _add else ''))
