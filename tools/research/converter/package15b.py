# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Manufacturer terminal maps and application synthesis. Dimensions in mm."""
from math import pi
from stage15 import circuit as reference
from catalog13 import require

PINS = dict(
    sync='VCC EN FSW SW SW SW SW BOOT VIN SS NC NC MODE OUT OUT OUT FB COMP ILIM AGND PGND',
    diode='SW SW VIN EN SS SYNC AGND COMP FB FREQ NC PGND PGND PGND PGND',
    four='NC NC BST2 PGND SW2 PVOUT PVOUT SW2 PGND PGOOD SVCC FB VC SGND MPPC VCC RT RUN VIN PGND SW1 PVIN PVIN SW1 PGND BST1 NC PWM PGND')
PACKAGES = dict(sync='RHL0020A',diode='PWP0014K',four='FE28')
BODIES = dict(XGL6060=(6.71,6.91),RHL0020A=(4,5),PWP0014K=(7.4,5.2),FE28=(6.8,10.))
ORDER = dict(sync='TPS61088RHLR',diode='TPS55340PWP',four='LTC3119EFE')
NET = dict(NC='GND',PGND='GND',SGND='GND',AGND='GND',MODE='GND',SYNC='GND',
           SVCC='VCC',MPPC='VCC',PWM='VCC',RUN='EN',PVIN='VIN',PVOUT='OUT',
           SW1='LX',SW2='SW',FREQ='RT',FSW='RT',VC='COMP')


def lands(kind):
    pads,exits = [],{}
    def add(i,x,y,w,h,axis):
        pads.append([i,round(x,6),round(y,6),w,h])
        if axis:
            exits[str(i)] = [x+(axis=='x')*(1 if x>0 else -1)*(w/2+.55),
                             y+(axis=='y')*(1 if y>0 else -1)*(h/2+.55)]
    if kind=='sync':
        for j in range(8):
            for pin,sign in [(2+j,-1),(19-j,1)]:
                add(pin,sign*1.65,(j-3.5)*.5,.6,.24,'x')
        for pin,x,y in [(1,-.75,-2.15),(20,.75,-2.15),(10,-.75,2.15),(11,.75,2.15)]:
            add(pin,x,y,.24,.6,'y')
        add(21,0,0,2.05,3.05,None)
        # RHL ground paddle has four narrow extensions and two broad necks.
        for side in (-1,1):
            add(21,0,side*1.68,.75,.35,None)
            for x in (-.275,.275):
                add(21,x,side*2.1,.2,.70,None)
    else:
        # FE drawing rotated so pin 1 is upper left. PWP uses the exposed mask opening.
        n,row,w,ep = (7,2.9,1.5,(2.60,2.59)) if kind=='diode' else (14,2.775,1.05,(3.05,7.56))
        for j in range(n):
            for pin,sign in [(1+j,-1),(2*n-j,1)]:
                add(pin,sign*row,(j-(n-1)/2)*.65,w,.45,'x')
        add(2*n+1,0,0,*ep,None)
    return sorted(pads,key=lambda p:p[0]),exits


GAINS = dict(sync=(190e-6,1/.08),diode=(360e-6,1/.015),four=(120e-6,10.8))
MAX_TJ = dict(sync=125,diode=150,four=125)


def application(card):
    """Digestible research binding, separately from controller family evidence."""
    k = card['kind']
    names = PINS[k].split()
    return dict(revision='package-stage/1',order=ORDER[k],package=PACKAGES[k],
                functions=names,nets=[NET.get(n,n) for n in names],
                lands_mm=lands(k)[0],power_groups=terminals(k),drives=drives(k),
                source=card['source'],land_source=('https://www.ti.com/lit/ml/qfnd077n/qfnd077n.pdf'
                                                   if k=='sync' else card['source']),
                locator=dict(sync='RHL0020A layout and datasheet sections 5, 6, 7',
                             diode='PWP0014K layout and sections 5, 6, 7',
                             four='FE drawing, Pin Functions and Applications Information')[k],
                gm_S=GAINS[k][0],effective_inner_A_V=GAINS[k][1],max_operating_Tj_C=MAX_TJ[k],
                assumptions='Averaged current loop, ideal divider and passives. Controller copper lands only. '
                            'Thermal contacts and inner-loop gain require validation.',release=False)


def filter_limits(m):
    if m['kind']=='sync' and m['L']>10e-6:
        return ['TPS61088 effective inductance exceeds 10 uH']
    return []


def network(m):
    kind,fs = m['kind'],m['fs']
    vin = (min(m['lines'])+max(m['lines']))/2
    vref = m['card']['feedback_typ_V']
    # Approximate current-command gain, A/V. See source table in roadmap.
    gm,gain = GAINS[kind]
    rt = dict(four=(1e8/fs-8)*1e3/1.2,diode=57500e3*(fs/1000)**-1.03,
              sync=4*(1/fs-89e-9*m['vo']/vin)/23e-12)[kind]
    beta = vref/m['vo']
    b = min(1.,min(m['lines'])/m['vo'])
    load = m['vo']/m['io']
    rhp = load*b*b/(2*pi*m['L'])
    fc = min(fs/20,rhp/6)
    rc = 2*pi*fc*m['C']/(gain*b*gm*beta)
    cc = load*m['C']/(2*rc)
    cp = 1/(pi*fs*rc)
    start = dict(sync=22e-9*vref/5e-6,diode=22e-9*1.8/6e-6,four=.006)[kind]
    require(min(rt,rc,cc,cp)>0,'unsupported compensation')
    return dict(rt=rt,gm=gm,gain=gain,rc=rc,cc=cc,cp=cp,beta=beta,soft_s=start,target_Hz=fc)


def parts(m):
    p = reference(m)
    kind = m['kind']
    ids = PINS[kind].split()
    pads,exits = lands(kind)
    p['U1'] = dict(package=PACKAGES[kind],value=ORDER[kind],mpn=ORDER[kind],functions=ids,
                   pins={str(i):NET.get(n,n) for i,n in enumerate(ids,1)},lands=pads,exits=exits)
    c = network(m)
    def pair(k,a,b,x,package='0603'):
        d,w,h = (.8,.8,.9) if package=='0603' else (1.,1.,1.25)
        p[k] = dict(package=package,value=f'{x:.9g}',pins={'1':a,'2':b},
                    lands=[[1,-d,0,w,h],[2,d,0,w,h]])
    pair('R3','COMP','CZ',c['rc'])
    pair('C3','CZ','GND',c['cc'])
    pair('C4','COMP','GND',c['cp'])
    pair('R4','RT','SW' if kind=='sync' else 'GND',c['rt'])
    pair('R5','VIN','EN',100000)
    pair('R6','EN','GND',47000 if kind=='four' and min(m['lines'])*47/147>1.24 else 100000)
    if kind!='four':
        pair('C5','SS','GND',22e-9)
    if kind!='diode':
        pair('C2','VCC','GND',4.7e-6,'0805')
    if kind=='sync':
        pair('R7','ILIM','GND',100000)
        pair('C7','BOOT','SW',1e-7)
    if kind=='four':
        pair('R7','VCC','PGOOD',100000)
        pair('C7','BST1','LX',1e-7)
        pair('C8','BST2','SW',1e-7)
    return p


def terminals(kind):
    # Pad groups are ideal common package nodes. External branch currents
    # are solved across the actual lands, without assuming equal division.
    groups = dict(sync=[[4,5,6,7],[14,15,16],[21]],diode=[[1,2],[12,13,14,15]],
                  four=[[5,8],[6,7],[4,9,20,25,29],[21,24],[22,23]])[kind]
    return [['U1.'+str(i) for i in group] for group in groups]


def drives(kind):
    from stage15 import ports
    names = dict(zip(['U1.3','U1.4','U1.5','U1.2','U1.1'],
                     [g[0] for g in terminals(kind)] if kind!='diode' else ['U1.1',None,'U1.12']))
    return [[(names.get(a,a),names.get(b,b)) for a,b in drive] for drive in ports(kind)]
