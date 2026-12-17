# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M9 discrete buck template. Component values in SI, copper rectangles in mm."""
import csv
import json
from collections import defaultdict
from evidence8c import request,window
from real8c import BOM,lands,VO

PINS = 'CSP CSN SS FB COMP FADJ SYNC EN PGOOD VIN GND VDD LG SW HG CBOOT EP'.split()
# LM27402 HTSSOP, followed by the exposed ground pad.
CONTROLLER = 'CSP CSN SS FB COMP FADJ GND EN PGOOD BIAS GND VDD LG SW HG BOOT GND'.split()
CHOKES = {
    '472': ('XGL4030-472MEC',4.7e-6,.0285,750,8450),
    '562': ('XGL4030-562MEC',5.6e-6,.0315,806,9530),
}


def circuit(code,network,*,integrated_khz=None):
    parts = {}
    copper = lands()
    mpn,L,dcr,rs,rset = (('XGL4030-222MEC',2.2e-6,.0135,None,None)
                         if code=='222' and integrated_khz else CHOKES[code])
    copper[mpn] = copper[BOM[2][0]]

    def add(ref,value,nets,package,part=None,**spec):
        if ref in parts:
            raise ValueError('duplicate reference')
        if part:
            pads = copper[part]
        else:
            # Staging patterns only. Select actual support parts in M9b.
            x,w,h = {'0603':(.8,.85,.95),'0805':(1.,1.,1.4),
                     'SOD-123':(1.7,1.,1.2),'wire':(2.,2.5,3.)}[package]
            pads = [(1,-x,0,w,h),(2,x,0,w,h)]
        pins = {str(i):net for i,net in enumerate(nets,1)}
        if {str(p[0]) for p in pads}!=set(pins):
            raise ValueError('pin and land mismatch')
        parts[ref] = dict(value=value,mpn=part,package=package,pins=pins,lands=pads,**spec)

    if integrated_khz is not None:
        if integrated_khz not in (500,1200):
            raise ValueError('unsupported RT option')
        copper['TPS62933DRLR'] = [(i+1 if side<0 else 8-i,side*.74,(i-1.5)*.5,.67,.3)
                                 for side in (-1,1) for i in range(4)]
        rt = '' if integrated_khz==500 else 'GND'
        add('U1','TPS62933',[rt,'EN','VIN','GND','SW','BOOT','SS','FB'],
            'DRL0008A','TPS62933DRLR',functions='RT EN VIN GND SW BST SS FB'.split())
    else:
        add('U1','LM27402',CONTROLLER,'PWP0016A',BOM[0][0],functions=PINS)
        for ref,source,gate,drain in [('Q1','SW','HG','VIN'),('Q2','GND','LG','SW')]:
            add(ref,'CSD17577Q3AT',[source]*3+[gate]+[drain]*5,'Q3A',BOM[1][0],
                functions=list('SSSGDDDDD'))
    add('L1',f'{L*1e6:g}uH',['SW','OUT'],'XGL4030',mpn,H=L,dcr_ohm=dcr,tolerance=.20)
    for i in (1,2,3,4,6,7):
        inp = i<5
        add(f'C{i}','10uF' if inp else '22uF',['VIN' if inp else 'OUT','GND'],
            '1206',BOM[3 if inp else 4][0],F=10e-6 if inp else 22e-6,
            tolerance=.1 if inp else .2,rating_V=50 if inp else 35)
    add('J1','INPUT',['VIN','GND'],'wire')
    add('J2','OUTPUT',['OUT','GND'],'wire')

    def resistor(i,a,b,r):
        add(f'R{i}',f'{r:g}R',[a,b],'0603',ohm=r,tolerance=.001 if i<=2 else .01)

    def capacitor(i,a,b,c,rating=16):
        add(f'C{i}',f'{c*1e9:g}nF',[a,b],'0805' if c>=1e-7 else '0603',F=c,rating_V=rating)

    if integrated_khz:
        resistor(1,'OUT','DIV',30100)
        resistor(2,'DIV','FB',1400)
        resistor(3,'FB','GND',10000)
        resistor(7,'VIN','EN',100000)
        resistor(8,'EN','GND',18000)
        capacitor(5,'VIN','GND',100e-9,50)
        capacitor(13,'BOOT','SW',100e-9,25)
        capacitor(14,'SS','GND',33e-9)
        return parts
    add('D1','Schottky 40V',['BOOT','VDD'],'SOD-123',functions=['K','A'],rating_V=40)
    resistor(1,'OUT','FB',13600)
    resistor(2,'FB','GND',3000)
    resistor(3,'OUT','LEAD',network.lead_R)
    capacitor(8,'LEAD','FB',network.lead_C)
    resistor(4,'COMP','LAG',network.series_R)
    capacitor(9,'LAG','FB',network.series_C)
    capacitor(10,'COMP','FB',network.shunt_C)
    resistor(5,'FADJ','GND',20000)
    resistor(6,'VIN','BIAS',1)
    capacitor(11,'BIAS','GND',1e-6,35)
    capacitor(12,'VDD','GND',1e-6)
    capacitor(13,'BOOT','SW',100e-9)
    capacitor(14,'SS','GND',10e-9)
    resistor(7,'VIN','EN',100000)
    resistor(8,'EN','GND',18000)
    resistor(9,'VDD','PGOOD',10000)
    resistor(10,'SW','CSP',rs)
    capacitor(15,'CSP','OUT',220e-9,25)
    resistor(11,'OUT','CSN',rset)
    return parts


def check(parts,output=VO):
    nets = defaultdict(list)
    for ref,p in parts.items():
        for pin,net in p['pins'].items():
            nets[net].append(ref+'.'+pin)
        if set(p['pins'])!={str(pad[0]) for pad in p['lands']}:
            raise ValueError('missing land')
    if any(len(nodes)<2 for nodes in nets.values()):
        raise ValueError('floating net')
    critical = {'HG':{'U1.15','Q1.4'},'LG':{'U1.13','Q2.4'},
                'BOOT':{'U1.16','D1.1','C13.1'},'CSP':{'U1.1','R10.2','C15.1'},
                'CSN':{'U1.2','R11.2'},'FB':{'U1.4','R1.2','R2.1','C8.2','C9.2','C10.2'},
                'SW':{'Q1.1','Q1.2','Q1.3','U1.14','C13.2','L1.1','R10.1',
                      *('Q2.'+str(i) for i in range(5,10))}}
    for net,pins in critical.items():
        if set(nets[net])!=pins:
            raise ValueError('miswired '+net)
    if abs(.6*(1+parts['R1']['ohm']/parts['R2']['ohm'])-output)>1e-9:
        raise ValueError('divider mismatch')
    L = parts['L1']
    tau = parts['R10']['ohm']*parts['C15']['F']
    error = tau*L['dcr_ohm']/L['H']-1
    if abs(error)>.02:
        raise ValueError('DCR sense mismatch')
    return dict(nets=dict(nets),divider_V=window(),sense_time_error=error,
                nominal_trip_A=10e-6*parts['R11']['ohm']/L['dcr_ohm'],
                nominal_soft_start_s=.6*parts['C14']['F']/3e-6)


def board(parts,nets,*,foil=.018,core=.382,positions=None,header=None):
    if header is None:
        from mount5 import PCB
        header = PCB.read_text().split('  (net 0')[0]
    lines = [header,'  (net 0 "")']
    lines[0] = lines[0].replace('0.418)',f'{core+2*foil:g})').replace(
        '0.382)',f'{core:g})').replace('0.018)',f'{foil:g})')
    codes = {net:i for i,net in enumerate(sorted(nets),1)}
    lines.extend(f'  (net {i} "{net}")' for net,i in codes.items())
    lines.append('  (gr_rect (start 10 10) (end 70 60) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))')
    for j,(ref,p) in enumerate(parts.items()):
        x,y = 15+10*(j%6),15+8*(j//6)
        if positions is not None:
            x,y = positions[ref]
        lines.append(f'  (footprint "M9:{p["package"]}" (layer "F.Cu") (at {x} {y})')
        for key,val,dy in [('Reference',ref,-3.25),('Value',p['value'],3.25)]:
            layer = 'F.SilkS' if key=='Reference' else 'F.Fab'
            lines.append(f'    (property "{key}" "{val}" (at 0 {dy}) (layer "{layer}") '
                         '(effects (font (size 0.65 0.65) (thickness 0.1))))')
        for i,u,v,w,h in p['lands']:
            net = p['pins'][str(i)]
            lines.append(f'    (pad "{i}" smd rect (at {u} {v}) (size {w} {h}) '
                         f'(layers "F.Cu" "F.Mask") (net {codes[net] if net else 0} "{net}"))')
        lines.append('  )')
    return '\n'.join(lines+[')',''])


def export(out,parts,study):
    details = check(parts)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'bom.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['ref','value','package','mpn','rating_V','tolerance_fraction','selection'])
        for ref,p in parts.items():
            w.writerow([ref,p['value'],p['package'],p['mpn'],p.get('rating_V'),p.get('tolerance'),
                        'verify' if p['mpn'] else 'unselected'])
    payload = dict(schema='haslam.buck-circuit/1',release=False,stage='unrouted',
                   required=study['required'],questions=request()['questions'],parts=parts,**details)
    (out/'circuit.json').write_text(json.dumps(payload,indent=2,allow_nan=False)+'\n')
    (out/'staging.kicad_pcb').write_text(board(parts,details['nets']))
