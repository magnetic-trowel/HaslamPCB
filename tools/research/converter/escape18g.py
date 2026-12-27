# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Local ball escapes followed by the standard conservative two-layer maze."""
from boards18f import bom,drives,inspect,measure,layout
from kit13 import save
from model18f import require

BALLS = {'FC8':'A1 A3 B2 C1 C3 D2 E1 E3'.split(),'WLCSP6':'A1 A2 B1 B2 C1 C2'.split()}


def ports(a):
    labels = BALLS.get(a['package'])
    def terminal(t):
        return 'U1.'+labels[int(t[3:])-1] if labels and t.startswith('U1.') else t
    return [[tuple(map(terminal,edge)) for edge in group] for group in drives(a)]


class Escape:
    def __init__(self,q,pos,angles):
        self.part = q['U1']
        self.xy = pos['U1']
        self.rotation = angles['U1']

    def __call__(self,pads,codes,tracks,vias,obstacles):
        self.stubs = []
        ox,oy = [(u-11)*10 for u in self.xy]
        def rotate(a,b):
            for _ in range(self.rotation//90):
                a,b = b,-a
            return ox+a,oy+b
        for pin,dx,dy,w,h in self.part['lands']:
            net = self.part['pins'][pin]
            n = codes[net]
            x,y = ox+10*dx,oy+10*dy
            pads[net].remove((round(x),round(y),'U1'))
            fc = self.part['package']=='FC8'
            side = -1 if pin[-1]=='1' or pin=='B2' and fc else 1
            row = ord(pin[0])-ord('C' if fc else 'B')
            points = []
            if fc and pin[1]=='2':
                points.append(rotate(side*6.5,row*2.5))
            points.append(rotate(side*17,row*9))
            width = .075 if fc else .1
            r = width*5
            for a,b in points:
                self.stubs.append((x,y,a,b,0,n,width))
                for j in range(12):
                    u,v = x+(a-x)*j/12,y+(b-y)*j/12
                    h,k = u+(a-x)/12,v+(b-y)/12
                    obstacles.append((min(u,h)-r,min(v,k)-r,max(u,h)+r,max(v,k)+r,0,n,1))
                x,y = a,b
            obstacles.append((x-1,y-1,x+1,y+1,0,n,1))
            pads[net].append((round(x),round(y),'U1'))


def devices(a,d):
    from caps18g import data
    p = bom(a,d)
    labels = BALLS.get(a['package'])
    if labels:
        u = p['U1']
        u.update(pad_shape='circle',pins=dict(zip(labels,a['pins'],strict=True)),
                 lands=[[pin,*land[1:]] for pin,land in zip(labels,u['lands'],strict=True)])
    for k in ('C1','C2'):
        pkg = data(d[k])['package']
        p[k].update(value=d[k],package=pkg['name'].split()[0],lands=pkg['lands_mm'],body=pkg['body_mm'][:2])
    return p


def route(path,a,d,seed,parent,validator=None,*,stack=None):
    p = devices(a,d)
    fine = a['package'] in BALLS
    if fine:
        gap = .075 if a['package']=='FC8' else .1
        save(path.with_suffix('.kicad_pro'),dict(board=dict(design_settings=dict(rules=dict(
            min_clearance=gap,min_track_width=gap))),net_settings=dict(classes=[
            dict(name='Default',clearance=gap,track_width=.2,via_diameter=.6,via_drill=.3)])))
    pour = bool(seed%2)
    b = layout(path,seed,0,parent,devices=p,pour=dict(net='GND',radius=8) if pour else None,
               escape=Escape if fine else None,validator=validator,land_clearance=True,stack=stack)
    b['quality'] = measure(path,{'VIN','GND','SW','OUT'},pour)
    inspect(path,p)
    return b
