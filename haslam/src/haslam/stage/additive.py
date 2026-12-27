# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""KiCad 10 additive via/zone proposals and refilled geometry."""
from pathlib import Path
from uuid import uuid5,NAMESPACE_OID
import re
import json
import shapely as sh
from haslam.board.sexpr import strip_blocks,parse,kids,first


BLOCK=re.compile(r'^\t\((footprint|segment|via|zone|gr_line)\b.*?^\t\)$',re.M|re.S)
XY=re.compile(r'\((at|start|end|xy) ([-.0-9]+) ([-.0-9]+)')
UID=re.compile(r'\(uuid "([^"]+)"\)')


def pt(p):
    return '%.6f %.6f'%tuple(p)


def pts(ring):
    return '(pts '+ ' '.join('(xy '+pt(p)+')' for p in ring)+')'


def apply(text,spec):
    """Append additive copper. KiCad refills it against all nearby obstacles."""
    priority=max(map(int,re.findall(r'\(priority (\d+)\)',text)),default=0)
    extra=[]
    used=set(UID.findall(text))
    def ident(k):
        namespace='haslam-19f-'+str(k)
        value=str(uuid5(NAMESPACE_OID,namespace))
        while value in used:
            namespace+='-next'
            value=str(uuid5(NAMESPACE_OID,namespace))
        used.add(value)
        return value
    for i,z in enumerate(spec['zones']):
        rings=' '.join('(polygon '+pts(g)+')' for g in [z['outline'],*z['holes']])
        extra.append(f"""(zone (net {json.dumps(z['net'])}) (layer "{z['layer']}")
 (uuid "{ident(i)}") (name "feed-spread-{i}") (hatch edge 0.5)
 (priority {priority+i+1}) (connect_pads yes (clearance 0.2)) (min_thickness 0.25)
 (fill yes (thermal_gap 0.5) (thermal_bridge_width 0.5)) {rings})""")
    for i,v in enumerate(spec['vias']):
        extra.append(f"""(via (at {pt((v['x'],v['y']))}) (size {v['size']}) (drill {v['drill']})
 (layers "F.Cu" "B.Cu") (net {json.dumps(v['net'])}) (uuid "{ident(-1-i)}"))""")
    return text.rstrip()[:-1]+'\n'+'\n'.join(extra)+'\n)\n'


def filled(path):
    """Read the existing KiCad refill. Never silently operate on raw outlines."""
    result={}
    for m in BLOCK.finditer(Path(path).read_text()):
        if m[1]!='zone' or '(filled_polygon' not in m[0]:
            continue
        z=parse(m[0])
        name=first(z,'net')[1]
        for piece in kids(z,'filled_polygon'):
            layer=first(piece,'layer')[1]
            ring=[(float(p[1]),float(p[2])) for p in kids(first(piece,'pts'),'xy')]
            if len(ring)<3:
                continue
            g=sh.Polygon(ring)
            if not g.is_valid:
                g=g.buffer(0)
            result.setdefault(name,{}).setdefault(layer,[]).append(g)
    if not result:
        raise ValueError('missing zone refill')
    return result
