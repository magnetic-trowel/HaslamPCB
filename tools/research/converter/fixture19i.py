# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Research host: 4S LiFePO4 charger with supervised four-switch power train."""
import json
from pathlib import Path
from haslamsynth.ir import Design,PartDef,PinDef

G='GND'
FIXED={'J1':(4,26),'J2':(106,24),'J3':(106,48),'J4':(106,66),'U4':(84,7)}


def parts():
    table=[]
    def add(ref,value,land,labels,nets):
        names=labels.split()
        links=nets.split()
        assert len(names)==len(links),(ref,names,links)
        table.append((ref,value,land,names,links))
    def pair(ref,value,land,a,b):
        add(ref,value,land,'1 2',a+' '+b)
    def r(n,v,a,b=G,size='0603'):
        pair('R'+str(n),v,'Resistor_SMD:R_'+size+'_'+dict(
            zip(['0603','2512'],['1608','6332']))[size]+'Metric',a,b)
    def c(n,v,a,b=G,big=False):
        pair('C'+str(n),v,'Capacitor_SMD:C_'+('1210_3225' if big else '0805_2012')+'Metric',a,b)
    for j,net in enumerate(['PV','BAT','LOAD','TS'],1):
        pair(f'J{j}',net,'Bench:Port',net,G)
    add('U1','BQ25756RRV','Bench:Charger',
        'SCL SDA INT STAT1 STAT2 PG CE TS ICHG ILIM FBG FB SRN SRP NC15 NC16 PGND SW2 HIDRV2 BTST2 LODRV2 PGND22 DRV_SUP REGN LODRV1 BTST1 HIDRV1 SW1 ACN ACP NC31 VAC32 VAC33 ACUV ACOV FSW PAD',
        'SCL SDA INT STAT1 STAT2 PG CE TS ICHG ILIM FBG FB BATS SYS - - GND SW2 GH2 BST2 GL2 GND REGN REGN GL1 BST1 GH1 SW1 BUS VAC - VAC VAC UV OV FSW GND')
    pair('F1','PV fuse DC','Bench:Fuse','PV','PVF')
    pair('D1','Blocking Schottky 60V','Diode_SMD:D_SMC','VAC','PVF')
    r(1,'5m 1% Kelvin','VAC','BUS','2512')
    r(2,'5m 1% Kelvin','SYS','BATS','2512')
    pair('F2','Pack fuse DC','Bench:Fuse','BATS','BAT')
    pair('L1','15uH Isat>=9A','Inductor_SMD:L_12x12mm_H6mm','SW1','SW2')
    for n,(s,g,d) in enumerate([('SW1','GH1','BUS'),(G,'GL1','SW1'),('SW2','GH2','SYS'),
                                (G,'GL2','SW2'),('SYS','LG','LOAD')],1):
        add(f'Q{n}','P-FET 40V' if n==5 else 'N-FET 60V logic',
            'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm','S1 S2 S3 G D1 D2 D3 D4',' '.join([s]*3+[g]+[d]*4))
    for n,net in enumerate(['BUS','BUS','BUS','SYS','SYS','SYS'],1):
        c(n,'10u 50V' if net=='BUS' else '22u 25V',net,big=True)
    for n,(v,a,b) in enumerate([('1u 50V','VAC',G),('470n','VAC','BUS'),('470n','SYS','BATS'),
            ('4u7','REGN',G),('4u7','REGN',G),('100n','BST1','SW1'),('100n','BST2','SW2'),
            ('100n','3V3',G),('10u 25V','SYS',G),('10u','5V',G)],7):
        c(n,v,a,b)
    for n,(v,a,b) in enumerate([('10k5','ICHG',G),('6k98','ILIM',G),('133k','FSW',G),
            ('249k 0.1%','BATS','FB'),('30k2 0.1%','FB','FBG'),('5k23','REGN','TS'),
            ('30k1','TS',G),('301k','VAC','UV'),('36k5','UV',G),('324k','VAC','OV'),
            ('10k','OV',G),('10k','REGN','CE'),('100k','ENABLE',G),('4k7','3V3','SCL'),
            ('4k7','3V3','SDA'),('10k','3V3','INT'),('10k','3V3','ALERT'),
            ('47k','SYS','LG'),('4k7','LG','PULL'),('100k','LOUT',G)],3):
        r(n,v,a,b)
    for n,gate,drain in [(6,'LOUT','PULL'),(7,'ENABLE','CE')]:
        add(f'Q{n}','2N7002','Package_TO_SOT_SMD:SOT-23','G S D',f'{gate} GND {drain}')
    pair('D2','10V Zener','Diode_SMD:D_SOD-123','SYS','LG')
    for n,signal in enumerate(['STAT1','STAT2','PG'],1):
        r(22+n,'1k','3V3','LED'+str(n))
        pair(f'D{n+2}',signal,'LED_SMD:LED_0805_2012Metric',signal,'LED'+str(n))
    add('U2','INA228','Bench:Sense','A1 A0 ALERT SDA SCL VS GND VBUS INM INP',
        'GND GND ALERT SDA SCL 3V3 GND BATS BATS SYS')
    add('U3','TSR 1-2450','Converter_DCDC:Converter_DCDC_TRACO_TSR-1_THT','IN GND OUT','SYS GND 5V')
    m=['-']*38
    for pin,net in {1:'3V3',7:'ENABLE',8:'LOUT',9:'INT',10:'ALERT',14:G,19:'5V',
                    20:G,22:'SCL',25:'SDA',26:G}.items():
        m[pin-1]=net
    add('U4','ESP32-DevKitC-V4','Bench:DevKit',' '.join('J%d_%d'%(2+i//19,i%19+1) for i in range(38)),' '.join(m))
    return table


def build():
    d=Design('sun',title='M19i solar controller | research only')
    d.domain('LV',ref=G,kind='selv')
    labels=sorted({net for *_,pins in parts() for net in pins if net!='-'})
    nets={n:d.net(n,domain='LV',kind='ground' if n==G else 'signal',**({'v':0} if n==G else {})) for n in labels}
    block=d.block('charger',domain='LV')
    for ref,value,land,names,links in parts():
        card=PartDef(value=value,footprint=land,generic=True,
                     pins=[PinDef(str(i),name) for i,name in enumerate(names,1)])
        obj=block.add(card,ref=ref)
        for i,n in enumerate(links,1):
            if n=='-':
                obj.nc_pins(str(i),reason='unused on this board')
            else:
                nets[n].connect(obj[str(i)])
    return d


if __name__=='__main__':
    root=Path(__file__).parent
    lib=root/'footprints/Bench.pretty'
    lib.mkdir(parents=True,exist_ok=True)
    from fixture19b import land_pattern
    for name,lands in {
        'Fuse':[(-2.55,0,2,3.2),(2.55,0,2,3.2)],
        'Sense':[(s*2.15,s*(1-.5*i),.95,.27) for s in (-1,1) for i in range(5)],
        'Charger':[pad for s in (-1,1) for pad in
                   [(s*2.4,s*(2.25-.5*i),.6,.25) for i in range(10)]+
                   [(s*(1.75-.5*i),-s*2.9,.25,.6) for i in range(8)]]+[(0,0,3.6,4.6)]
    }.items():
        (lib/(name+'.kicad_mod')).write_text(land_pattern(dict(ref=name,
            pads=[dict(number=i,land=p) for i,p in enumerate(lands,1)])))
    for name,w,h,xy,drill,size in [('Port',4,6,[(0,0),(0,5.08)],1.3,2.8),
            ('DevKit',14.5,24.5,[(x,i*2.54) for x in (-12.7,12.7) for i in range(19)],1.,1.7)]:
        mid=xy[-1][1]/2
        pads=' '.join(f'(pad "{i}" thru_hole circle (at {x} {y}) (size {size} {size}) (drill {drill}) (layers "*.Cu" "*.Mask"))' for i,(x,y) in enumerate(xy,1))
        (lib/(name+'.kicad_mod')).write_text(f'(footprint "{name}" (version 20240108) (generator "haslam") (layer "F.Cu") (attr through_hole) (fp_rect (start {-w} {mid-h}) (end {w} {mid+h}) (stroke (width 0.05) (type default)) (fill none) (layer "F.CrtYd")) {pads})')
    (root/'board.json').write_text(json.dumps(dict(layers=4,outline=[112,82],outline_required=True,
        fixed={k:dict(x=x,y=y,rot=0) for k,(x,y) in FIXED.items()},
        layer_types={"In2.Cu":"signal"})))
