# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""15 W and dual 15 W externally loaded supply ports. Research fixtures only."""
from pathlib import Path
import json

from haslamsynth.ir import Design, PartDef, PinDef
from haslamsynth.lib import Conn
from fixture19b import land_pattern


def recipes(folder):
    data = json.loads((folder/'industrial19c.json').read_text())
    for i in range(2 if folder.name in ('dual','east','north','fork') else 1):
        menu = json.loads(json.dumps(data))
        for t in menu.values():
            for name, item in t['parts'].items():
                item['ref'] = name[0]+str(100*(i+1)+int(name[1:]))
        yield menu


def build(folder=None, outputs=None):
    folder = folder or Path(__file__).resolve().parent
    d = Design(folder.name,title='24 V input, independent 5 V rails')
    d.domain('LV',ref='GND',kind='selv')
    g = d.net('GND',domain='LV',kind='ground',v=0)
    v = d.net('VIN',domain='LV',kind='power',v=24,i_max=2,external=True)
    d.haslam.net('VIN',24,why='24 V bench supply')
    inputs = d.block('source',domain='LV')
    def connector():
        return Conn(2,'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical')
    inputs.wire(connector(),'J1',{'1':v,'2':g})
    for i,menu in enumerate(recipes(folder)):
        b = d.block('buck'+str(i+1),domain='LV')
        out = d.net('OUT'+str(i+1),domain='LV',kind='power',v=5,i_max=3)
        if outputs is None:
            b.wire(connector(),'J'+str(i+2),{'1':out,'2':g})
        else:
            outputs.append((out,g))
        roles = dict(VIN=v,GND=g,OUT=out)
        for name,item in menu['b00003']['parts'].items():
            pins,net = [],{}
            for pad in item['pads']:
                n,role = pad['number'],pad['net']
                if role not in roles:
                    roles[role] = b.net(role,kind='switching' if role=='SW' else 'signal')
                pins.append(PinDef(n,role+n))
                net[n] = roles[role]
            card = PartDef(value=item['value'],footprint='Bench:'+name,pins=pins,
                           mpn=item['value'] if name=='U1' else None,generic=name!='U1')
            b.wire(card,item['ref'],net)
        d.converter(menu['b00003']['parts']['U1']['ref'],'buck',vin='VIN',vout=out.name,
                    v_in=24,v_out=5,i_out=3,f_sw_Hz=1350000,why='M14b industrial full load')
    return d


if __name__=='__main__':
    folder = Path(__file__).resolve().parent
    lib = folder/'footprints/Bench.pretty'
    lib.mkdir(parents=True,exist_ok=True)
    for name,p in next(recipes(folder))['b00003']['parts'].items():
        p['ref'] = name
        (lib/(name+'.kicad_mod')).write_text(land_pattern(p))
    dual = folder.name in ('dual','east','north','fork')
    w,h = (76,48) if dual else (50,42)
    fixed = dict(J1=dict(x=3,y=h/2-1.27,rot=0),J2=dict(x=w-3,y=(h/4 if dual else h/2)-1.27,rot=0))
    if dual:
        fixed['J3'] = dict(x=w-3,y=.75*h-1.27,rot=0)
    stack = dict(copper_mm=.07,thickness_mm=.82,er=4.2)
    (folder/'board.json').write_text(json.dumps(dict(outline=[w,h],fixed=fixed,stackup=stack,outline_required=True)))
