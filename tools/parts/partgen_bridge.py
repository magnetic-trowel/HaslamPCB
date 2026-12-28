# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Records of bridge rectifiers (class bridge), silicon and Schottky.

    partgen_bridge.py CACHE MPN... | all [--show]          rowgen.py describes the entries

io_avg_A is the output of the whole bridge; forward voltage, leakage, capacitance and their curves are of one diode. Pins are PLUS, MINUS,
AC1 and AC2 under the numbers of the sheet; where it prints signs only, the numbers here count as UNNUMBERED says.
"""
import sys

import rowgen

F = {}
VF,IR,CJ = ('vf_vs_if','if_A','vf_V',1,1),('ir_vs_vr','vr_V','ir_uA'),('cj_vs_vr','vr_V','cj_pF')
PIN4 = 'PLUS MINUS AC1 AC2'                         # anticlockwise, seen from above
ROW = 'MINUS AC1 AC2 PLUS'                          # in line, left to right
BACK = 'PLUS AC1 AC2 MINUS'                         # in line the other way round; also the numbers of the Bourns chips
LINE = 'The sheet marks the leads with signs only; numbered here from left to right, seen from the marked side.'
UNNUMBERED = {PIN4:'The sheet marks the leads with signs only; numbered here anticlockwise from plus, seen from above.',
              ROW:LINE,BACK:LINE}
UNREAD = 'Figure {} could not be read from the page.'
HOLE = 'Through hole: the sheet gives no hole pattern.'
OPEN = dict(tol=.03,crossing=True)                  # a sheet that draws the page under one transform or labels it loosely
LIN,LOG = 'linear','log'


def ends(page,x,y,across,up):
    """Axis ends where the labels stand off the decades of the grid; x, y: a point inside the frame, in points of the page."""
    return dict(OPEN,ends={(page,x,y):(across,up)})


def pack(name,body,rows,pitch,long,wide,page,numbers=''):
    """Two leads a side; rows: distance of the two rows of lands, centre to centre; long: along the leads."""
    return dict(name=name,body_mm=body,lands_mm=rowgen.dual(4,rows,pitch,long,wide),numbers=numbers,loc=f'p. {page} mounting pad layout')


def drawn(name,body,page,why=HOLE):
    return dict(name=name,body_mm=body,loc=f'p. {page} package outline',nolands=why)


def sheet(file,maker,family,revision,summary,rows,volts,figures,gaps=None,pins=PIN4,numbered=False,names=None,extra=None,**more):
    """volts: 'MPN:vrrm ...'. figures(v) gives those of a part of v volts: a reverse voltage axis in percent has the factor v/100."""
    p = more.pop('vrrm',1)
    F[file] = dict(maker=maker,family=family,revision=revision,summary=summary+', {what} V',rows=rows,gaps=gaps or {},
     notes=([] if numbered else [UNNUMBERED[pins]])+more.pop('notes',[]),
     parts={m:dict(what=v,rows=f'vrrm_V|{p}|//{v}|1|absolute maximum|~'+(extra or {}).get(m,''),figures=figures(float(v)),pins=pins,printed=(names or {}).get(m,m))
            for m,v in (t.rsplit(':',1) for t in volts.split())},**more)


def vf(page,i,at,cond,title,opt=None,key='',**more):
    return (page,i,at,VF[0]+key,*VF[1:],cond+', per diode',title,dict(opt or {},swap=True,**more))


def ir(page,i,at,v,cond,title,opt=None,key='',y=1):
    return (page,i,at,IR[0]+key,*IR[1:],v/100,y,cond+', per diode',title,*([opt] if opt else []))


def cj(page,i,at,cond,title,opt=None):
    return (page,i,at,*CJ,1,1,cond+', per diode',title,*([opt] if opt else []))


# --- onsemi
ON = 'onsemi'
E751 = pack('SOIC4-W (case 751EP)',[4.95,4.2,2.9],6.5,2.54,2.1,1.55,4)
MBROWS = """io_avg_A|2|//0.5|1|output of the bridge, TA 50 C, on glass-epoxy board|~
ifsm_A|2|//35|1|one half sine wave of 8.3 ms
i2t_A2s|2|//5.0|1|{}
vf_V|2|//1.0|1|0.5 A, 25 C, per diode|~
vf_at_A|2|/0.5/|1||~
ir_uA|2|//5.0|1|rated VRRM, 25 C, per diode
ir_125C_uA|2|//0.5|1000|rated VRRM, 125 C, per diode
{}
tj_max_C|2|//150|1|operating junction temperature
theta_K_W|2|/85/|1|junction to ambient, per diode, on a board of 13 x 13 mm|~
theta_jl_K_W|2|/20/|1|junction to lead, per diode, on a board of 13 x 13 mm|~
pd_W|2|//1.4|1|absolute maximum"""


def mbfig(v):
    return [vf(3,4,(1.036,1.739),'25 C','Figure 5',OPEN),ir(3,1,(59.85,.0831),v,'25 C','Figure 2',OPEN),ir(3,1,(59.58,25.45),v,'125 C','Figure 2',OPEN,'_125C'),
            cj(3,3,(9.05,10.97),'25 C, 1 MHz','Figure 4',ends(3,445,372,(LOG,.1,168),(LIN,0,30)))]


CAP = 'cj_pF|2|/13/|1|4 V, 1 MHz, per diode'
VAXIS = ('figure','cj_vs_vr','The voltage labels of Figure 4 (p. 3) stand up to 1.6 % of the frame off the decade lines of its grid: read by the labels a voltage near 100 V comes out about 11 % higher.','the grid lines')
MA = lambda file,n,table:('figure','ir_vs_vr',f'{file} (p. {n[0]}) prints its current axis in {n[1]}; the table allows {table} at the rated voltage and 25 C, and in the printed unit the curve would lie far above that.','the figures of the axis as µA')
sheet('onsemi/mb8s-d',ON,'onsemi MB1S to MB8S, glass passivated silicon bridge','August, 2021 − Rev. 5','bridge rectifier, 0.5 A',MBROWS.format('per diode, t < 8.3 ms',CAP),
      'MB2S:200 MB4S:400 MB6S:600',mbfig,numbered=True,pkg=E751,vrrm=2,
      ambiguities=[('document','vf_V','The table prints the forward voltage of 1.0 V at 0.5 A as "per Bridge"; Figure 5 gives 0.91 V at 0.5 A per leg, and two diodes conduct in series.','per diode'),VAXIS])
sheet('onsemi/mb10s-d',ON,'onsemi MB10S, glass passivated silicon bridge','February, 2024 − Rev. 3','bridge rectifier, 0.5 A',MBROWS.format('t < 8.3 ms',CAP),
      'MB10S:1000',mbfig,numbered=True,pkg=E751,vrrm=2,ambiguities=[VAXIS])
sheet('onsemi/df10s-d',ON,'onsemi DF005S to DF10S, glass passivated silicon bridge','March, 2025 − Rev 3','bridge rectifier, 1.5 A',"""io_avg_A|2|//1.5|1|output of the bridge, TA 40 C|~
ifsm_A|2|//50|1|one half sine wave of 8.3 ms
i2t_A2s|2|//10|1|t < 8.35 ms
vf_V|2|//1.1|1|1.5 A, 25 C, per diode|~
vf_at_A|2|/1.5/|1||~
ir_uA|2|//5.0|1|rated VRRM, 25 C, per diode
ir_125C_uA|2|//500|1|rated VRRM, 125 C, per diode
cj_pF|2|/25/|1|4 V, 1 MHz, per diode
tj_max_C|2|//150|1|operating junction temperature
theta_K_W|2|/50/|1|junction to ambient, two diodes heated, 13 x 13 mm lands of 2 oz copper on a board of 76.2 x 114.3 mm|~
theta_ja_min_pad_K_W|2|/105/|1|junction to ambient, two diodes heated, 1.3 x 1.5 mm lands|~""",
      'DF06S:600 DF10S:1000',lambda v:[vf(3,2,(.8773,.4772),'25 C','Figure 5'),vf(3,2,(.7455,.4777),'125 C','Figure 5',key='_125C'),
        *([(3,3,(601.1,.05016),*IR,1,1,'25 C, part of 1000 V, per diode','Figure 6')] if v==1000 else [])],
      gaps={'cj_vs_vr':'The sheet gives the capacitance at 4 V only.','ir_vs_vr':'Figure 6 (p. 3) has an axis in volts and does not name its part.'},numbered=True,vrrm=2,
      pkg=pack('SDIP-4 (PDIP4 GW, case 709AE)',[8.51,6.5,2.93],8.9,5.1,1.5,1.3,5))
sheet('onsemi/df10m-d',ON,'onsemi DF005M to DF10M, glass passivated silicon bridge','Rev. 3.3','bridge rectifier, 1.5 A',"""io_avg_A|2|//1.5|1|output of the bridge, TA 40 C|~
ifsm_A|2|//50|1|one half sine wave of 8.3 ms|~
i2t_A2s|3|//10|1|t < 8.35 ms
vf_V|3|//1.1|1|1.0 A, 25 C, per diode
vf_at_A|3|/1.0/|1||~
ir_uA|3|//5.0|1|rated VRRM, 25 C, per diode
ir_125C_uA|3|//500|1|rated VRRM, 125 C, per diode
cj_pF|3|/25/|1|4 V, 1 MHz, per diode|~
tj_max_C|2|//150|1|operating junction temperature
theta_K_W|3|/40/|1|junction to ambient, per diode, on a board of 13 x 13 mm
pd_W|3|//3.1|1|absolute maximum""",
      'DF01M:100 DF06M:600 DF10M:1000',lambda v:[vf(4,2,(.9332,1.001),'25 C','Figure 3'),ir(4,3,(92.77,.03064),v,'25 C','Figure 4')],
      vrrm=2,gaps={'cj_vs_vr':'The sheet gives the capacitance at 4 V only.'},pkg=drawn('MDIP-4 (MDIP 4L)',[8.51,6.5,3.3],5))
GBU = [22.3,3.56,18.8]
sheet('onsemi/gbu4m-d',ON,'onsemi GBU4A to GBU4M, glass passivated silicon bridge','May, 2024 − Rev. 3','bridge rectifier, 4 A with a heat sink',"""io_avg_A|2|//4.0|1|output of the bridge, TA 100 C as printed (Figure 1: with a heat sink)|~
io_avg_free_air_A|2|//3.0|1|output of the bridge, TA 40 C|~
ifsm_A|2|//150|1|one half sine wave of 8.3 ms
i2t_A2s|2|//93|1|
vf_V|2|//1.0|1|4.0 A, 25 C, per diode
vf_at_A|2|/4.0/|1||~
ir_uA|2|//5.0|1|rated VRRM, 25 C, per diode
ir_125C_uA|2|//500|1|rated VRRM, 125 C, per diode
tj_max_C|2|//150|1|operating junction temperature
theta_K_W|2|/19/|1|junction to ambient, per diode, on a board of 12 x 12 mm
pd_W|2|//8|1|absolute maximum""",
      'GBU4G:400 GBU4J:600 GBU4M:1000',lambda v:[vf(3,1,(.9944,10.09),'25 C','Figure 2'),ir(3,2,(92.78,.3063),v,'25 C','Figure 3')],
      gaps={'cj_pF':'Figure 5 (p. 3) only.','cj_vs_vr':'Figure 5 (p. 3) has two curves for two groups of voltages.'},pins=ROW,pkg=drawn('GBU 4L (case 127EL)',GBU,4),vrrm=2,ambiguities=[MA('Figure 3',(3,'mA'),'5 µA')])
sheet('onsemi/gbu6m-d',ON,'onsemi GBU6A to GBU6M, glass passivated silicon bridge','June, 2022 − Rev. 3','bridge rectifier, 6 A with a heat sink',"""io_avg_A|2|//6.0|1|output of the bridge, TA 100 C as printed|~
ifsm_A|2|//175|1|one half sine wave of 8.3 ms
i2t_A2s|2|//127|1|t < 8.35 ms
vf_V|2|//1.0|1|6.0 A, 25 C, per diode
vf_at_A|2|/6.0/|1||~
ir_uA|2|//5.0|1|rated VRRM, 25 C, per diode
ir_125C_uA|2|//500|1|rated VRRM, 125 C, per diode
tj_max_C|2|//150|1|operating junction temperature
theta_K_W|2|/18.6/|1|junction to ambient, per diode, on a board of 12 x 12 mm
theta_jl_K_W|2|/3.1/|1|junction to lead, per diode, on an aluminum plate of 6.5 x 3.5 x 0.15 cm
pd_W|2|//12|1|absolute maximum""",
      'GBU6A:50 GBU6G:400 GBU6J:600 GBU6M:1000',lambda v:[vf(3,1,(.9943,10.05),'25 C','Figure 2'),ir(3,2,(92.78,.03063),v,'25 C','Figure 3'),cj(3,4,(14.67,168.7),'25 C','Figure 5')],
      gaps={'cj_pF':'Figure 5 (p. 3) only.'},pins=ROW,pkg=drawn('GBU 4L (case 127EL)',GBU,4),vrrm=2,
      ambiguities=[MA('Figure 3',(3,'mA'),'5 µA'),('figure','io_avg_A','The table prints 6 A at 100 C; the derating curve of Figure 1 (p. 3) starts at 5 A.','6 A, the table')])

# --- Vishay
VI = 'Vishay General Semiconductor'


def vishay(p,io,iocond,ifsm,i2t,vfat,vfv,ir,ir125,cap,theta,jl,jlkey='theta_jl_K_W',thcond='',jlcond='',q=2):
    return f"""io_avg_A|1|//{io}|1|output of the bridge, {iocond}|~
ifsm_A|1|//{ifsm}|1|one half sine wave of 8.3 ms, superimposed on rated load|~
"""+(f'i2t_A2s|1|//{i2t}|1|t < 8.3 ms\n' if i2t else '')+f"""vf_V|{p}|//{vfv}|1|{vfat} A, 25 C, per diode|~
vf_at_A|{p}|/{vfat}/|1||~
ir_uA|{p}|//{ir}|1|rated VRRM, 25 C, per diode|~
ir_125C_uA|{p}|//{ir125}|{1000 if ir125=='1.0' else 1}|rated VRRM, 125 C, per diode|~
"""+(f'cj_pF|{p}|/{cap}/|1|4 V, 1 MHz, per diode|~\n' if cap else '')+f"""tj_max_C|1|//150|1|operating junction temperature|~
theta_K_W|{q}|/{theta}/|1|junction to ambient, {thcond}|~
{jlkey}|{q}|/{jl}/|1|junction to {'case' if 'jc' in jlkey else 'lead'}, {jlcond or thcond}|~"""


def names(volts,suffix):
    return {f'{m}{suffix}':m for m in (t.split(':')[0] for t in volts.split())}


def suffixed(volts,suffix):
    return ' '.join(t.replace(':',suffix+':') for t in volts.split())


V = 'MB2S:200 MB4S:400 MB6S:600'
sheet('lcsc/C145443',VI,'Vishay MB2S to MB6S, glass passivated silicon bridge','19-Aug-13','bridge rectifier, 0.5 A',
      vishay(2,'0.5','on a glass-epoxy board','35','5.0','0.4','1.0','5.0','100','13','85','20',thcond='glass-epoxy board, 1.3 x 1.3 mm lands'),
      suffixed(V,'-E3/80'),lambda v:[vf(3,0,(.9992,1.431),'25 C','Fig. 3',OPEN),vf(3,0,(.8466,1.012),'150 C','Fig. 3',OPEN,'_150C'),ir(3,2,(59.73,.08284),v,'25 C','Fig. 4',OPEN),
        ir(3,2,(60.18,25.43),v,'125 C','Fig. 4',OPEN,'_125C'),cj(3,1,(10.06,10.57),'25 C, 1 MHz','Fig. 5',OPEN)],names=names(V,'-E3/80'),
      pkg=pack('MBS (TO-269AA)',[4.95,4.1,2.9],6.15,2.54,.76,.58,3,'6.91 0.76 0.58'))
V = 'DF005S:50 DF06S:600 DF10S:1000'
sheet('lcsc/C428753',VI,'Vishay DF005S to DF10S, glass passivated silicon bridge','09-Jul-2020','bridge rectifier, 1 A',
      vishay(2,'1.0','TA 40 C, 13 x 13 mm copper pads','50','10','1.0','1.1','5.0','500','25','40','15',thcond='13 x 13 mm copper pads'),suffixed(V,'-E3/77'),
      lambda v:[vf(3,4,(.9429,1.232),'25 C','Fig. 3'),ir(3,1,(94.52,.2034),v,'50 C','Fig. 4',key='_50C'),ir(3,1,(79.92,20.4),v,'125 C','Fig. 4',key='_125C')],names=names(V,'-E3/77'),
      gaps={'cj_vs_vr':UNREAD.format('5 (p. 3)'),'ir_vs_vr':'Figure 4 (p. 3) labels its lower curve 50 C, not 25 C: ir_vs_vr_50C.'},pkg=pack('DFS',[8.51,6.5,3.3],8.74,5.1,1.52,1.2,4,'10.26 1.52 1.20'))
V = 'GBU4G:400 GBU4J:600 GBU4M:1000'
sheet('lcsc/C511081',VI,'Vishay GBU4A to GBU4M, glass passivated silicon bridge','05-Aug-15','bridge rectifier, 4 A with a heat sink',
      vishay(2,'4.0','case at 100 C, on an aluminum plate of 4 x 4 x 0.15 cm','150','93','4.0','1.0','5.0','500','57','22','4.2','theta_jc_K_W','12 x 12 mm copper pads, 9.5 mm leads','aluminum plate of 4 x 4 x 0.15 cm')
      +'\nio_avg_free_air_A|1|//3.0|1|output of the bridge, TA 40 C, 12 x 12 mm copper pads, 9.5 mm leads|~',suffixed(V,'-E3/51'),
      lambda v:[vf(3,0,(1.019,6.507),'25 C','Fig. 3'),ir(3,2,(60.01,.1288),v,'25 C','Fig. 4'),cj(3,1,(4.511,55),'25 C, 1 MHz','Fig. 5')],names=names(V,'-E3/51'),pins=ROW,
      pkg=drawn('GBU',GBU,3))
V = 'W01G:100 W02G:200 W04G:400 W06G:600 W10G:1000'
sheet('lcsc/C145304',VI,'Vishay W005G to W10G, glass passivated silicon bridge','08-Jul-13','bridge rectifier, 1.5 A',
      vishay(1,'1.5','TA 25 C, 9.5 mm leads','50','10','1.0','1.0','5.0','500','14','36','11',thcond='9.5 mm leads, board of 5.5 x 5.5 mm'),suffixed(V,'-E4/51'),
      lambda v:[vf(2,1,(1.138,7.154),'25 C','Fig. 3'),ir(2,3,(65.58,.04224),v,'25 C','Fig. 4'),cj(3,0,(19.47,9.02),'25 C, 1 MHz','Fig. 5')],names=names(V,'-E4/51'),
      pins='PLUS AC1 MINUS AC2',numbered=True,notes=['The sheet marks the leads with signs only; numbered here around the circle from plus.'],pkg=drawn('WOG, round',[9.86,9.86,5.6],3))
V = 'KBU6G:400 KBU6J:600 KBU6M:1000'
sheet('lcsc/C3009126',VI,'Vishay KBU6A to KBU6M, plastic passivated silicon bridge','14-Apr-2020','bridge rectifier, 6 A with a heat sink',
      vishay(1,'6.0','case at 100 C with a heat sink, or TA 40 C','250','','6.0','1.0','5.0','1.0','','8.6','3.1','theta_jc_K_W','free air, 12 x 12 mm copper pads, 9.5 mm leads','aluminum plate of 6.5 x 3.5 x 0.15 cm'),suffixed(V,'-E4/51'),
      lambda v:[vf(2,1,(.9029,6.269),'25 C','Fig. 3'),ir(2,3,(40.74,.09952),v,'25 C','Fig. 4'),cj(3,0,(9.818,157.9),'25 C, 1 MHz','Fig. 5')],names=names(V,'-E4/51'),pins=ROW,
      gaps={'i2t_A2s':'The sheet gives none.','cj_pF':'Figure 5 (p. 3) only.'},pkg=drawn('KBU',[23.7,7.1,19.3],3),
      ambiguities=[('document','ifsm_A','The table of primary characteristics prints 200 A, the table of maximum ratings 250 A, both on p. 1; Fig. 2 starts at 250 A.','250 A')])

# --- Taiwan Semiconductor
TS = 'Taiwan Semiconductor'


def tsc(io,iocond,ifsm,i2t,rows,ir,ir125,theta,jl,cap='',jlkey='theta_jc_K_W',thcond='',i='8.3 ms'):
    return f"""io_avg_A|1|//{io}|1|output of the bridge, {iocond}|~
ifsm_A|1|//{ifsm}|1|one half sine wave of {i}, superimposed on rated load|~
i2t_A2s|1|//{i2t}|1|t < 8.3 ms|~
{rows}
ir_uA|2|//{ir}|1|rated VRRM, 25 C, per diode|~
ir_125C_uA|2|//{ir125}|1|rated VRRM, 125 C, per diode|~
tj_max_C|1|//150|1|operating junction temperature|~
"""+(f'theta_K_W|2|/{theta}/|1|junction to ambient{thcond}|~\n' if theta else '')+f"""{jlkey}|2|/{jl}/|1|junction to {'case' if 'jc' in jlkey else 'lead'}{thcond}|~
"""+(f'cj_pF|2|/{cap}/|1|4 V, 1 MHz, per diode|~' if cap else '')


def tfig(vf25,ir25,ir125,cap):
    return lambda v:[vf(3,3,vf25,'25 C','Fig.4',OPEN),ir(3,2,ir25,v,'25 C','Fig.3',OPEN),ir(3,2,ir125,v,'125 C','Fig.3',OPEN,'_125C'),
                     *([cj(3,1,cap if isinstance(cap,tuple) else cap[v>400],'25 C, 1 MHz','Fig.2',OPEN)] if cap else [])]


sheet('tsc/MBS6',TS,'Taiwan Semiconductor MBS2 to MBS10, glass passivated silicon bridge','Version: Q2309','bridge rectifier, 0.8 A',
      tsc('0.8','TA 25 C, on an aluminum board of 20 x 20 mm','35','5.08','vf_V|2|//1|1|0.4 A, 25 C, per diode|~\nvf_at_A|2|/0.4/|1||~','5','100','85','20','13','theta_jl_K_W',', glass-epoxy board with 1.3 x 1.3 mm pads').replace('TA 25 C, ','')
      +'\nio_avg_fr4_A|1|//0.5|1|output of the bridge, on a glass-epoxy board with 1.3 x 1.3 mm pads|~','MBS2:200 MBS6:600 MBS10:1000',
      tfig((.9399,.9996),(50,.0769),(50,27.54),(3.162,14.63)),pkg=pack('MBS (TO-269AA)',[4.9,4.1,2.9],6.3,2.5,1.8,.9,4))
sheet('tsc/DBL101G',TS,'Taiwan Semiconductor DBL101G to DBL107G, glass passivated silicon bridge','Version: R2103','bridge rectifier, 1 A',
      tsc('1','see Fig.1 for the ambient temperature','40','6.64','vf_V|2|//1.1|1|1 A, 25 C, per diode|~\nvf_at_A|2|/1/|1||~','2','500','40','15','25','theta_jl_K_W'),
      'DBL104G:400 DBL105G:600 DBL107G:1000',tfig((1.04,.9997),(55,.1373),(55,26.5),None),names={f'DBL10{i}G':f'10{i}G' for i in range(1,8)},
      extra={'DBL107G':'\nifsm_A|1|//30|1|one half sine wave of 8.3 ms, superimposed on rated load|~\ni2t_A2s|1|//3.73|1|t < 8.3 ms|~'},     # 101G to 105G: 40 A
      gaps={'cj_vs_vr':UNREAD.format('2 (p. 3)')},pkg=drawn('DBL',[8.51,6.5,2.6],4))
GB = 'vf_V|2|//1.1|1|{0} A, 25 C, per diode|~\nvf_at_A|2|/{0}/|1||~\nvf_{1}A_V|2|//1.0|1|{1} A, 25 C, per diode|~'
sheet('tsc/GBU606',TS,'Taiwan Semiconductor GBU601 to GBU607, glass passivated silicon bridge','Version: N2103','bridge rectifier, 6 A with a heat sink',
      tsc('6','see Fig.1 for the temperature','175','127',GB.format(6,3),'5','500','21','2'),
      'GBU604:400 GBU605:600 GBU607:1000',tfig((1.05,6.002),(50,.2753),(52.5,17.25),[(1.001,299.8),(1.001,139.9)]),pins=ROW,
      names={f'GBU60{i}':f'60{i}' for i in range(1,8)},extra={f'GBU60{i}':f"\ncj_pF|2|/{'211' if i<5 else '94'}/|1|4 V, 1 MHz, per diode|~" for i in range(1,8)},pkg=drawn('GBU',[22.3,3.56,18.8],4))
sheet('tsc/GBU804',TS,'Taiwan Semiconductor GBU804-K to GBU807-K, glass passivated silicon bridge','Version: F2103','bridge rectifier, 8 A with a heat sink',
      tsc('8','see Fig.1 for the temperature','200','166',GB.format(8,4),'5','500','21','2'),
      'GBU804-K:400 GBU805-K:600 GBU807-K:1000',tfig((1.05,6.002),(50,.2753),(52.5,17.25),[(1.001,299.8),(1.001,139.9)]),pins=ROW,
      extra={f'GBU80{i}-K':f"\ncj_pF|2|/{'211' if i<5 else '94'}/|1|4 V, 1 MHz, per diode|~" for i in range(4,8)},pkg=drawn('GBU',[22.3,3.56,18.8],4))
sheet('tsc/TS10P05G',TS,'Taiwan Semiconductor TS10P01G to TS10P07G, glass passivated silicon bridge','Version: L2203','bridge rectifier, 10 A with a heat sink',
      tsc('10','see Fig.1 for the temperature','200','166',GB.format(10,5),'10','500','','1.4'),
      'TS10P04G:400 TS10P05G:600 TS10P07G:1000',tfig((.8545,2.589),(52.5,.05418),(52.5,1.77),(3.162,79.65)),
      gaps={'theta_K_W':'The sheet gives junction to case only.','cj_pF':'Figure 2 (p. 3) only.'},names={f'TS10P0{i}G':f'0{i}G' for i in range(1,8)},
      pins=BACK,pkg=drawn('TS-6P',[30.3,4.8,20.3],4))

# --- Panjit
PJ = 'Panjit'
for m,v,io,free,ifsm,i2t,vfv,at,ir25,cap,theta,f1,f2,f3,date in (
        ('GBU410','1000','4','3.1','160','106.2','1.05','2','5','50','8',(.9464,4.497),(55,.05007),(64.99,18.26),0),
        ('GBU1008LV','800','10','3.2','240','239','0.94','5','5','85','8',(.9264,6.998),(55,.05766),(64.99,36.46),1),
        ('GBU1510','1000','15','2.9','200','166','1.05','7.5','5','65','8',(.9512,6.992),(55,.03484),(64.98,26.73),0)):
    jc = '4' if m=='GBU1510' else '3'
    sheet(f'panjit/{m}',PJ,f'Panjit {m}, glass passivated silicon bridge',f'{m}-REV.00',f'bridge rectifier, {io} A with a heat sink',f"""io_avg_A|2|//{io}|1|output of the bridge, with a heat sink|~
io_avg_free_air_A|2|//{free}|1|output of the bridge, without a heat sink|~
ifsm_A|2|//{ifsm}|1|one half sine wave of 8.3 ms, 25 C|~
i2t_A2s|2|//{i2t}|1|t = 8.3 ms|~
vf_V|2|//{vfv}|1|{at} A, 25 C, per diode|~
vf_at_A|2|/{at}/|1||~
ir_uA|2|//{ir25}|1|{v} V, 25 C, per diode|~
ir_125C_uA|2|//100|1|{v} V, 125 C, per diode|~
cj_pF|2|/{cap}/|1|4 V, 1 MHz, per diode|~
tj_max_C|2|//150|1|operating junction temperature|~
theta_K_W|2|/{theta}/|1|junction to ambient, on a fin type heat sink of 10 x 9.4 x 2.6 cm|~
theta_jc_K_W|2|/{jc}/|1|junction to case, on the same heat sink|~""",f'{m}:{v}',
          lambda v,f1=f1,f2=f2,f3=f3,c=date:[vf(3,3,f1,'25 C','Fig.4',OPEN),ir(3,2,f2,v,'25 C','Fig.3',OPEN),cj(3,c,f3,'25 C, 1 MHz','Fig.2',OPEN)],
          pins=ROW,vrrm=2,pkg=drawn('GBU-2',[22.3,3.5,18.8],4))

# --- Bourns
BO = 'Bourns'


def chip(name,body,rows,pitch,long,wide,page=3):
    x,y = pitch/2,rows/2
    return dict(name=name,body_mm=body,lands_mm=[['1',x,-y,wide,long],['2',x,y,wide,long],['3',-x,y,wide,long],['4',-x,-y,wide,long]],note='Top view, y down, origin at the pattern centre. The long side lies along y.',loc=f'p. {page} recommended footprint')


def bourns(io,ifsm,ir,cap,theta,jl,tj,unit=1000):
    return f"""io_avg_A|1|//{io}|1|output of the bridge, TA 55 C|~
ifsm_A|1|//{ifsm}|1|one half sine wave of 8.3 ms, superimposed on rated load|~
vf_at_A|1|/{io}/|1||~
{ir}cj_pF|1|{cap}|1|4 V, 1 MHz, per diode|~
tj_max_C|1|//{tj}|1|operating junction temperature|~
theta_K_W|1|/{theta}/|1|junction to ambient, 5 x 5 mm copper pads|~
theta_jl_K_W|1|/{jl}/|1|junction to lead, 5 x 5 mm copper pads|~"""


HD = chip('CD-HD chip carrier, 4 pads',[6.25,4.85,1.22],5.9,2.5,1.2,1.2)
NOI2T = 'The sheet gives none.'
HDVF = (LIN,0,1),(LOG,.01,10)
sheet('bourns/cd-hd0x',BO,'Bourns CD-HD0x, Schottky bridge','REV. 04/21/20','Schottky bridge rectifier, 1 A',bourns('1.0','30.0','ir_uA|1|/0.025/0.20|1000|rated VRRM, 25 C, per diode|~\n','//250','110','15','125'),
      'CD-HD004:40 CD-HD006:60 CD-HD01:100',lambda v:[vf(2,2,{40:(.3142,.09795),60:(.3823,.1635),100:(.4599,.09901)}[v],'25 C','Forward Characteristics',ends(2,184,448,*HDVF)),
        ir(2,3,(39.76,.005251),v,'25 C','Reverse Characteristics',ends(2,438,448,(LIN,0,100),(LOG,.001,100)),y=1000)],
      gaps={'i2t_A2s':NOI2T,'cj_vs_vr':'The capacitance lines of the figure on p. 2 follow no scale (3000, 2000, 1000 ... 200, 100, 0 pF at uneven distances), so its curve cannot be read exactly.'},pins=BACK,numbered=True,extra={'CD-HD004':'\nvf_V|1|/0.49/0.5|1|1 A, 25 C, per diode|~','CD-HD006':'\nvf_V|1|/0.60/0.70|1|1 A, 25 C, per diode|~','CD-HD01':'\nvf_V|1|/0.75/0.85|1|1 A, 25 C, per diode|~'},pkg=HD)
HD2 = {'CD-HD2004':(4,(.3081,.09795),0,(39.77,.005341)),'CD-HD2006':(4,(.3732,.1635),0,(39.77,.005341)),'CD-HD201':(4,(.3903,.09901),0,(39.77,.005341)),
       'CD-HD2006L':(5,(.2863,.09874),1,(38.13,.007703))}
sheet('bourns/cd-hd2xl',BO,'Bourns CD-HD2x(L), Schottky bridge','REV. 03/23','Schottky bridge rectifier, 2 A',bourns('2.0','50.0','','//250','110','15','125'),
      'CD-HD2004:40 CD-HD2006:60 CD-HD201:100 CD-HD2006L:60',lambda v:[],
      gaps={'i2t_A2s':NOI2T,'cj_vs_vr':'The figure on p. 3 could not be read from the page.'},pins=BACK,numbered=True,
      extra={m:f'\nvf_V|1|/{a}|1|2 A, 25 C, per diode|~\nir_uA|1|/{b}|1000|rated VRRM, 25 C, per diode|~' for m,a,b in (('CD-HD2004','0.49/0.5','0.025/0.20'),('CD-HD2006','0.60/0.70','0.025/0.20'),('CD-HD201','0.75/0.85','0.025/0.20'),('CD-HD2006L','0.50/0.55','0.03/0.2'))},pkg=dict(HD,loc='p. 4 recommended footprint'))
for m,(i,at,k,ir_at) in HD2.items():
    q = F['bourns/cd-hd2xl']['parts'][m]
    q['figures'] = [vf(2,i,at,'25 C','Forward Characteristics',ends(2,174,617,*HDVF) if i==4 else OPEN),ir(3,k,ir_at,float(q['what']),'25 C','Reverse Characteristics',OPEN,y=1000)]
MB = chip('CD-MBL chip carrier, 4 pads',[5.9,5.4,1.35],5.72,4.1,1.5,1.1)
SL = lambda m:m.endswith('SL')
SHORT = {f'CD-MBL{m}':f'MBL{m}' for m in '206S 208S 210S 206SL 208SL 210SL 106SL 108SL 110SL'.split()}
M2 = 'CD-MBL206S:600 CD-MBL208S:800 CD-MBL210S:1000 CD-MBL206SL:600 CD-MBL208SL:800 CD-MBL210SL:1000'
sheet('bourns/cd-mbl2xxsl',BO,'Bourns CD-MBL2xxS(L), silicon bridge','REV. 08/19','bridge rectifier, 2 A',bourns('2.0','50.0','','//250','95','15','175'),M2,
      lambda v:[vf(2,3,(.8392,.6103),'25 C','Forward Characteristics (CD-MBL2xxS(L))',ends(2,440,419,(LIN,.3,1.1),(LOG,.01,10))),
        ir(2,4,(110.7,.1034),v,'25 C','Reverse Characteristics',ends(2,188,643,(LIN,0,140),(LOG,.01,100)))],
      gaps={'i2t_A2s':NOI2T},pins=BACK,numbered=True,pkg=MB,names=SHORT,
      extra={m:f"\nifsm_A|1|//{'60.0' if SL(m) else '50.0'}|1|one half sine wave of 8.3 ms, superimposed on rated load|~\nvf_V|1|/{'0.94/0.96' if SL(m) else '0.95/1.0'}|1|2 A, 25 C, per diode|~\nir_uA|1|/0.08/5.0|1|rated VRRM, 25 C, per diode|~\ncj_pF|1|/{'35' if SL(m) else '25'}/|1|4 V, 1 MHz, per diode|~" for m in (t.split(':')[0] for t in M2.split())})
for m,q in F['bourns/cd-mbl2xxsl']['parts'].items():
    q['figures'].append(cj(2,5,(3.895,29.38) if SL(m) else (4.28,20.42),'25 C, 1 MHz','Typical Junction Capacitance',ends(2,439,616,(LOG,.1,100),(LOG,1,100))))
sheet('bourns/cd-mbl1xxsl',BO,'Bourns CD-MBL1xxSL, silicon bridge','REV. 08/19','bridge rectifier, 1 A',bourns('1.0','45','ir_uA|1|//5.0|1|rated VRRM, 25 C, per diode|~\nvf_V|1|/0.92/0.95|1|1 A, 25 C, per diode|~\n','/25/','95','20','175'),
      'CD-MBL106SL:600 CD-MBL108SL:800 CD-MBL110SL:1000',lambda v:[],names=SHORT,gaps={'i2t_A2s':NOI2T,**{k:'The figure on p. 2 could not be read from the page.' for k in ('vf_vs_if','ir_vs_vr','cj_vs_vr')}},
      pins=BACK,numbered=True,pkg=dict(MB,body_mm=[5.9,5.4,1.16]))

# --- Infineon: a quad for reverse polarity protection; the current is that of the pair which conducts
SOT143 = dict(name='SOT-143 (PG-SOT143)',body_mm=[2.9,1.3,1.1],lands_mm=[['1',-.8,1,1.2,.9],['2',1,1,.8,.9],['3',1,-1,.8,.9],['4',-1,-1,.8,.9]],loc='p. 5 foot print')
IFX = 'Infineon'
REVERSE = 'PLUS is pin 4 and MINUS pin 1; the maker names it a diode quad for reverse polarity protection (RPP).'
sheet('infineon/BAS4002A-RPP',IFX,'Infineon BAS4002A-RPP, Schottky bridge','2008-05-16','Schottky bridge rectifier, 200 mA',"""io_avg_A|1|//200|0.001|forward current, soldering point up to 124 C; two diodes conduct for one polarity|~
ifsm_A|1|//2|1|10 ms|~
vf_V|2|/0.69/0.79|1|0.2 A, 25 C, per diode|~
vf_at_A|2|/200/|0.001||~
vf_10mA_V|2|/0.39/0.44|1|10 mA, 25 C, per diode|~
vf_100mA_V|2|/0.55/0.62|1|100 mA, 25 C, per diode|~
ir_uA|2|//10|1|40 V, 25 C, per diode|~
cj_pF|2|/2/5|1|5 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|junction temperature|~
theta_K_W|1|//130|1|junction to soldering point|~""",'BAS4002A-RPP:40',lambda v:[cj(3,0,(15,1.442),'25 C, 1 MHz','Diode capacitance',OPEN)],
      gaps={'i2t_A2s':'The sheet gives none.','vf_vs_if':'The sheet gives the forward voltage over temperature at four currents only.','ir_vs_vr':UNREAD.format('of the reverse current (p. 3)')},
      pins='MINUS AC1 AC2 PLUS',numbered=True,notes=[REVERSE],pkg=SOT143)
sheet('lcsc/C6430958',IFX,'Infineon BAS3007A-RPP, Schottky bridge','2007-11-20','Schottky bridge rectifier, 700 mA',"""io_avg_A|1|//700|0.001|forward current, soldering point up to 82 C (900 mA up to 46 C); two diodes conduct for one polarity|~
ifsm_A|1|//5|1|10 ms|~
vf_V|2|/0.5/0.6|1|0.7 A, 25 C, per diode|~
vf_at_A|2|/700/|0.001||~
vf_100mA_V|2|/0.35/0.4|1|100 mA, 25 C, per diode|~
ir_uA|2|//350|1|30 V, 25 C, per diode|~
cj_pF|2|/9/15|1|5 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|junction temperature|~
theta_K_W|2|//95|1|junction to soldering point|~""",'BAS3007A-RPP:30',lambda v:[cj(3,0,(13.57,5.531),'25 C, 1 MHz','Diode capacitance',OPEN)],
      gaps={'i2t_A2s':'The sheet gives none.','vf_vs_if':'The sheet gives the forward voltage over temperature at four currents only.','ir_vs_vr':UNREAD.format('of the reverse current (p. 3)')},
      pins='MINUS AC1 AC2 PLUS',numbered=True,notes=[REVERSE],pkg=SOT143)

# --- MDD, Slkor, Fuxin, Goodwork
MD = 'MDD (Microdiode)'
DASH = dict(tol=.03,dashes=True)
sheet('lcsc/C65028',MD,'MDD ABS2 to ABS10, glass passivated silicon bridge','Rev:2025A3','bridge rectifier, 1 A',"""io_avg_A|1|//1.0|1|output of the bridge, case at 125 C|~
ifsm_A|1|//35|1|one half sine wave of 8.3 ms, superimposed on rated load|~
vf_V|1|//1.1|1|1 A, 25 C, per diode|~
vf_at_A|1|/1/|1||~
ir_uA|1|//5|1|rated VRRM, 25 C, per diode|~
ir_125C_uA|1|//100|1|rated VRRM, 125 C, per diode|~
cj_pF|1|/13/|1|4 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|operating junction temperature|~
theta_K_W|1|/72/|1|junction to ambient, 38 x 38 mm copper pad|~
theta_jc_K_W|1|/20/|1|junction to case|~""",'ABS2:200 ABS6:600 ABS10:1000',lambda v:[vf(2,2,(1.002,1.106),'25 C','Fig.3',DASH),ir(2,1,(63.39,.7023),v,'25 C','Fig.2',DASH),
        cj(2,3,(29.21,6.593),'25 C','Fig.4',DASH)],gaps={'i2t_A2s':'The sheet gives none.'},pkg=pack('ABS',[5.1,4.7,1.42],5.72,4,1,.9,3,'5.72 4.00 1.00 0.90'))
sheet('lcsc/C2491',MD,'MDD MB05F to MB10F, glass passivated silicon bridge','Rev:2026A1','bridge rectifier, 0.8 A',"""io_avg_A|1|//0.8|1|output of the bridge, case at 30 C, on an aluminum board of 20 x 20 mm|~
ifsm_A|1|//30|1|one half sine wave of 8.3 ms, superimposed on rated load|~
vf_V|1|//1.0|1|0.4 A, 25 C, per diode|~
vf_at_A|1|/0.4/|1||~
ir_uA|1|//5|1|rated VRRM, 25 C, per diode|~
cj_pF|1|/13/|1|4 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|operating junction temperature|~
theta_K_W|1|/75/|1|junction to ambient|~""",'MB2F:200 MB6F:600 MB10F:1000',lambda v:[vf(2,2,(.9124,.748),'25 C','FIG.3',OPEN),ir(2,3,(78.46,.01597),v,'25 C','FIG.4',OPEN)],
      gaps={'i2t_A2s':'The sheet gives none.','cj_vs_vr':'The sheet gives the capacitance at 4 V only.'},pkg=pack('MBF',[4.95,4.1,1.6],6,2.4,1.84,1.2,3,'6.00 2.40 1.84 1.20'))
sheet('lcsc/C3081',MD,'MDD KBP2005 to KBP210, glass passivated silicon bridge','Rev:2024A3','bridge rectifier, 2 A',"""io_avg_A|1|//2.0|1|output of the bridge, case at 50 C|~
ifsm_A|1|//35|1|one half sine wave of 8.3 ms, superimposed on rated load|~
vf_V|1|//1.1|1|2.0 A, 25 C, per diode|~
vf_at_A|1|/2.0/|1||~
ir_uA|1|//10|1|rated VRRM, 25 C, per diode|~
ir_125C_uA|1|//1|1000|rated VRRM, 125 C, per diode|~
tj_max_C|1|//150|1|operating junction temperature|~
theta_K_W|1|/25/|1|junction to ambient, glass epoxy board|~""",'KBP204:400 KBP206:600 KBP210:1000',lambda v:[vf(2,3,(.853,2.782),'25 C','Fig. 3',OPEN),ir(2,2,(103.4,.0401),v,'25 C','Fig. 4',dict(ends(2,450,436,(LIN,0,140),(LOG,.01,10)),high=112))],
      gaps={'i2t_A2s':'The sheet gives none.','cj_pF':'Figure 5 (p. 2) only.','cj_vs_vr':UNREAD.format('5 (p. 2)')},ambiguities=[MA('Fig. 4',(2,'amperes'),'10 µA')],pins=BACK,pkg=drawn('KBP',[14.2,3.4,10.8],1))
PICTURE = {k:'The figures on p. 2 are not drawn as lines and could not be read.' for k in ('vf_vs_if','ir_vs_vr','cj_vs_vr')}
sheet('lcsc/C2826463','Slkor (SLKORMICRO)','Slkor DB201S to DB207S, glass passivated silicon bridge','www.slkormicro.com','bridge rectifier, 2 A',"""io_avg_A|1|//2.0|1|output of the bridge, TA 40 C|~
ifsm_A|1|//60|1|one half sine wave of 8.3 ms, superimposed on rated load|~
i2t_A2s|1|//10.4|1|t < 8.3 ms|~
vf_V|1|//1.1|1|2.0 A, 25 C, per diode (the table does not say per diode)|~
vf_at_A|1|/2.0/|1||~
ir_uA|1|//10|1|rated VRRM, 25 C|~
ir_125C_uA|1|//500|1|rated VRRM, 125 C|~
cj_pF|1|/25/|1|4 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|operating junction temperature|~
theta_K_W|1|/40/|1|junction to ambient, 13 x 13 mm copper pads|~""",'DB204S:400 DB205S:600 DB207S:1000',lambda v:[],gaps=PICTURE,undated=True,
      ambiguities=[('document','theta_K_W','The table prints the thermal resistance of 40 K/W as junction to case, its note 2 as junction to ambient.','junction to ambient')],
      pkg=drawn('DBS',[8.8,6.5,2.6],1,'The sheet gives no land pattern.'))
F['lcsc/C2826463']['revision'] = 'no revision printed'
sheet('lcsc/C880909','Fuxin Semiconductor','Fuxin KMB12F to KMB110F, Schottky bridge','Ver2.1','Schottky bridge rectifier, 1 A',"""io_avg_A|1|//1.0|1|output of the bridge, Fig. 1 for the temperature|~
ifsm_A|1|//30|1|one half sine wave of 8.3 ms|~
vf_at_A|1|/1.0/|1||~
ir_uA|1|//0.1|1000|rated VRRM, 25 C, per diode|~
ir_100C_uA|1|//10|1000|rated VRRM, 100 C, per diode|~
cj_pF|1|/28/|1|4 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|operating temperature|~
theta_K_W|1|/75/|1|junction to ambient|~""",'KMB12F:20 KMB14F:40 KMB16F:60 KMB110F:100',lambda v:[],names={f'KMB1{i}F':'fuxinsemi' for i in (2,4,6,8,10)},
      extra={m:f'\nvf_V|1|//{v}|1|1.0 A, 25 C, per diode|~' for m,v in (('KMB12F','0.55'),('KMB14F','0.55'),('KMB16F','0.70'),('KMB18F','0.85'),('KMB110F','0.85'))},
      gaps={'i2t_A2s':'The sheet gives none.',**{k:'The figures on p. 2 could not be read from the page.' for k in ('vf_vs_if','ir_vs_vr','cj_vs_vr')}},pkg=pack('MBF',[5,4,1.6],6.51,2.36,.76,.58,3,'0.58 0.76'))
sheet('lcsc/C525765','GOODWORK','GOODWORK GBJ25005 to GBJ2510, glass passivated silicon bridge','REV 2.0 2025 JAN','bridge rectifier, 25 A with a heat sink',"""io_avg_A|1|//25.0|1|output of the bridge, case at 100 C with a heat sink|~
io_avg_free_air_A|1|//4.2|1|output of the bridge, without a heat sink|~
ifsm_A|1|//350|1|one half sine wave of 8.3 ms, superimposed on rated load|~
vf_V|1|//1.05|1|12.5 A, 25 C, per diode|~
vf_at_A|1|/12.5/|1||~
ir_uA|1|//10|1|rated VRRM, 25 C, per diode|~
ir_125C_uA|1|//500|1|rated VRRM, 125 C, per diode|~
cj_pF|1|/85/|1|4 V, 1 MHz, per diode|~
tj_max_C|1|//150|1|operating temperature|~
theta_jc_K_W|1|/0.6/|1|junction to case, copper plate of 300 x 300 x 1.6 mm|~""",'GBJ2506:600 GBJ2508:800 GBJ2510:1000',lambda v:[vf(2,1,(.8859,5.214),'25 C','FIG.2',OPEN),ir(2,2,(60.93,2.36),v,'100 C','FIG.3',OPEN,'_100C')],
      gaps={'i2t_A2s':'The sheet gives none.','theta_K_W':'The sheet gives junction to case only.','ir_vs_vr':'Figure 3 (p. 2) shows a curve at 100 C only.','cj_vs_vr':'The sheet gives the capacitance at 4 V only.'},pins=BACK,pkg=drawn('GBJ',[30.3,4.8,20.3],3))


if __name__=='__main__':
    sys.exit(rowgen.main('bridge',F,__doc__))
