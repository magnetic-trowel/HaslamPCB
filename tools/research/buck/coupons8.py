# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8 passive two-branch fixture, dimensions in mm. No solver calls."""
import json
import math
import os
from pathlib import Path
import subprocess

from geometry7 import digest
from release7 import reopen

# role, rotation in degrees, branch separation, return construction
CASES = {
    'straight': ('calibration',0,3,'top'),
    'solid': ('calibration',0,3,'plane'),
    'rotated': ('blind',37,3,'top'),
    'spaced': ('blind',0,5,'top'),
    'transition': ('blind',0,3,'bottom'),
    'slot': ('blind',0,3,'slot'),
}


def render(key):
    _,angle,gap,kind = CASES[key]
    a = math.radians(angle)
    def xy(x,y):
        return f'{22+x*math.cos(a)-y*math.sin(a):.6f} {22+x*math.sin(a)+y*math.cos(a):.6f}'
    lines = ['''(kicad_pcb (version 20240108) (generator "HaslamPCB")
  (general (thickness 0.418))
  (layers (0 "F.Cu" signal) (31 "B.Cu" signal)
    (37 "F.SilkS" user "F.Silkscreen") (38 "B.Mask" user) (39 "F.Mask" user)
    (44 "Edge.Cuts" user))
  (setup (stackup
    (layer "F.Cu" (type "copper") (thickness 0.018))
    (layer "dielectric 1" (type "core") (thickness 0.382) (material "FR4") (epsilon_r 4.2))
    (layer "B.Cu" (type "copper") (thickness 0.018))))
  (net 0 "") (net 1 "A") (net 2 "B")
  (gr_rect (start 2 2) (end 42 42) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))''']
    lines.append(f'  (gr_text "M8 {key}" (at 22 5) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))')
    def track(x,u,y,n,layer='F.Cu'):
        lines.append(f'  (segment (start {xy(x,y)}) (end {xy(u,y)}) (width 0.5) (layer "{layer}") (net {n}))')
    for n,(net,y) in enumerate([('A',-gap/2),('B',gap/2)],1):
        bottom = n==2 and kind!='top'
        for side,x in enumerate((-12,12)):
            ref = 'J'+str(2*n-1+side)
            lines.append(f'''  (footprint "Kelvin" (layer "F.Cu") (at {xy(x,y)})
    (property "Reference" "{ref}" (at 0 0) (layer "F.SilkS") (hide yes) (effects (font (size 1 1) (thickness 0.15))))
    (pad "1" smd circle (at 0 0) (size 1.8 1.8) (layers "F.Cu" "F.Mask") (net {n} "{net}")))''')
            lines.append(f'  (gr_text "{ref}" (at {xy(x*1.24,y)} { -angle}) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.13))))')
            if bottom:
                u = x*10/12
                track(x,u,y,n)
                lines.append(f'  (via (at {xy(u,y)}) (size 0.8) (drill 0.4) (layers "F.Cu" "B.Cu") (net 2))')
        if not bottom:
            track(-12,12,y,n)
        elif kind=='bottom':
            track(-10,10,y,n,'B.Cu')
        else:
            # An oblique notch removes copper only, leaving dielectric intact.
            points = [(-12,-5)]
            if kind=='slot':
                points += [(-3,-5),(.5,2),(1.3,2),(-2.2,-5)]
            points += [(12,-5),(12,5),(-12,5)]
            pts = ' '.join(f'(xy {xy(*p)})' for p in points)
            lines.append(f'''  (zone (net 2) (net_name "B") (layer "B.Cu") (hatch edge 0.5)
    (connect_pads yes (clearance 0.25)) (min_thickness 0.2)
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
    (polygon (pts {pts})))''')
    return '\n'.join(lines+[')',''])


def inspect(path,key):
    from mount5 import geometry,saved_fills
    area = sum(g.area for net,layer,g in saved_fills(path) if (net,layer)==('B','B.Cu'))
    expected = {'solid':240.,'slot':234.4}.get(key,0.)
    if abs(area-expected)>.05:
        raise ValueError('return plane mismatch')
    loop = [('J1.1','J2.1'),('J4.1','J3.1')]
    mesh,_ = geometry(path,(),(),drives=[loop],inset=.75,simplify=.002)
    if set(mesh.nets)!={'A','B'} or len(mesh.electrodes)!=4:
        raise ValueError('missing branch or contact')
    return area


def save(root,key):
    path = root/(key+'.kicad_pcb')
    path.write_text(render(key))
    cli = os.environ.get('HASLAM_KICAD_CLI','kicad-cli')
    subprocess.run([cli,'pcb','drc','--refill-zones','--save-board','--format','json',
                    '-o',str(root/(key+'.json')),str(path)],check=True,timeout=60)
    report = reopen(path,digest(path))
    return dict(role=CASES[key][0],plane_mm2=inspect(path,key),**report)


def packet(root):
    from zipfile import ZipFile,ZIP_DEFLATED
    from bench8 import plan
    list(plan(root))
    with ZipFile(root.with_name(root.name+'.zip'),'x',ZIP_DEFLATED) as archive:
        for name in ('bench8.py','protocol.md'):
            archive.write(Path(__file__).with_name(name),name)
        for name in ['boards.json',*(k+'.kicad_pcb' for k in CASES),
                     *(role+'-'+kind+'.csv' for role in ('blind','calibration')
                       for kind in ('predictions','measurements'))]:
            archive.write(root/name,name)


if __name__=='__main__':
    import sys
    root = Path(sys.argv[1])
    root.mkdir(exist_ok=False)
    records = {k:save(root,k) for k in CASES}
    (root/'boards.json').write_text(json.dumps(records,indent=2))
    from bench8 import templates
    templates(root)
    packet(root)
