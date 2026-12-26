# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two 5 V converters, MCU, 5 V solenoid and two low-side outputs. Bench only."""
from pathlib import Path
import json
from haslamsynth.ir import PartDef, PinDef
from haslamsynth.lib import Conn,R,C
from fixture19c import build as supplies, recipes
from fixture19b import land_pattern

HOSTS = dict(east=(88,56,[(3,28),(85,12),(85,31),(85,46)]),
             north=(80,64,[(40,61),(10,4),(46,4),(70,4)]),
             fork=(94,50,[(47,46),(3,18),(91,12),(91,36)]))


def build():
    rails = []
    d = supplies(Path(__file__).resolve().parent,rails)
    (v,g),(aux,_) = rails
    b = d.block('control',domain='LV')

    def net(name):
        return b.net(name,kind='signal')

    def part(value,footprint,pins):
        return PartDef(value=value,footprint=footprint,generic=True,
                       pins=[PinDef(str(i+1),n) for i,n in enumerate(pins.split())])

    def wire(card,ref,*signals):
        b.wire(card,ref,{str(i+1):s for i,s in enumerate(signals)})

    reset,miso,sck = map(net,['RESET','MISO','SCK'])
    drive = [net('PWM'+str(i)) for i in range(3)]
    wire(part('ATtiny85-20SU','Package_SO:SOIC-8_5.3x5.3mm_P1.27mm','RST PB3 PB4 GND PB0 PB1 PB2 VCC'),
         'U9',reset,drive[0],drive[1],g,drive[2],miso,sck,v)
    wire(Conn(6,'Connector_PinHeader_2.54mm:PinHeader_2x03_P2.54mm_Vertical'),'J5',miso,v,sck,drive[2],reset,g)
    wire(R('10k','0603'),'R9',v,reset)
    wire(C('100nF',16,'0603'),'C9',v,g)
    for i,(rail,cmd) in enumerate(zip((v,aux,aux),drive),1):
        gate,drain = net('GATE'+str(i)),net('DRAIN'+str(i))
        wire(R('100','0603'),'R'+str(i),cmd,gate)
        wire(R('100k','0603'),'R'+str(i+3),gate,g)
        wire(part('AO3400A','Package_TO_SOT_SMD:SOT-23','G S D'),'Q'+str(i),gate,g,drain)
        wire(part('SS34','Diode_SMD:D_SMA','K A'),'D'+str(i),rail,drain)
        wire(Conn(2,'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical'),
             'J'+str(i+1),rail,drain)
    return d


if __name__=='__main__':
    folder = Path(__file__).resolve().parent
    lib = folder/'footprints/Bench.pretty'
    lib.mkdir(parents=True,exist_ok=True)
    for name,p in next(recipes(folder))['b00003']['parts'].items():
        p['ref'] = name
        (lib/(name+'.kicad_mod')).write_text(land_pattern(p))
    w,h,points = HOSTS[folder.name]
    fixed = {'J'+str(i+1):dict(x=x,y=y-1.27,rot=0) for i,(x,y) in enumerate(points)}
    stack = dict(copper_mm=.07,thickness_mm=.82,er=4.2)
    (folder/'board.json').write_text(json.dumps(dict(outline=[w,h],fixed=fixed,stackup=stack,outline_required=True)))
