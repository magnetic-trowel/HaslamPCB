# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Emit and check bare, two-sided material coupons for geometry review."""
import json
import os
from pathlib import Path
import subprocess
from build8 import BUILDS
from geometry7 import digest
from release7 import reopen


def board(b):
    t = b.copper_um*.001
    h = b.core_mm
    text = f'''(kicad_pcb (version 20240108) (generator "HaslamPCB")
  (general (thickness {h+2*t:.6f}))
  (layers (0 "F.Cu" signal) (31 "B.Cu" signal)
    (38 "B.Mask" user) (39 "F.Mask" user) (44 "Edge.Cuts" user))
  (setup (stackup
    (layer "F.Cu" (type "copper") (thickness {t:.6f}))
    (layer "dielectric 1" (type "core") (thickness {h}) (material "{b.name}")
      (epsilon_r {b.dk[2]}) (loss_tangent {b.df[2]}))
    (layer "B.Cu" (type "copper") (thickness {t:.6f}))))
  (net 0 "") (net 1 "A") (net 2 "B")
  (gr_rect (start 0 0) (end 10 6) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))
'''
    for i,(side,net) in enumerate([('F','A'),('B','B')],1):
        text += f'''  (footprint "Sheet" (layer "{side}.Cu") (at 5 3)
    (property "Reference" "J{i}" (at 0 0) (layer "{side}.SilkS") (hide yes) (effects (font (size 1 1) (thickness 0.15))))
    (pad "1" smd rect (at 0 0) (size 4 0.6) (layers "{side}.Cu" "{side}.Mask") (net {i} "{net}")))
'''
    return text+')\n'


def save(root):
    from mount5 import load,pad_shape,place_geom
    from shapely.geometry import box
    import numpy as np
    root.mkdir(exist_ok=False,parents=True)
    records = {}
    for key,b in BUILDS.items():
        p = root/(key+'.kicad_pcb')
        p.write_text(board(b))
        cli = os.environ.get('HASLAM_KICAD_CLI','kicad-cli')
        subprocess.run([cli,'pcb','drc','--refill-zones','--save-board','--format','json',
                        '-o',str(p.with_suffix('.json')),str(p)],check=True,timeout=60)
        records[key] = reopen(p,digest(p))
        pcb = load(p)
        if not pcb.outline[0].equals(box(0,0,10,6)) or len(pcb.footprints)!=2:
            raise ValueError('board outline or electrode count')
        np.testing.assert_allclose(pcb.stackup.gaps,[b.core_mm])
        np.testing.assert_allclose(pcb.stackup.cu_thickness,[b.copper_um*.001]*2)
        np.testing.assert_allclose(pcb.stackup.er,[b.dk[2]])
        if f'(loss_tangent {b.df[2]})' not in p.read_text():
            raise ValueError('unexpected loss tangent')
        if len({f.side for f in pcb.footprints})!=2:
            raise ValueError('expected two sides')
        for f in pcb.footprints:
            pad, = f.pads
            land = place_geom(pad_shape(pad,next(l for l in pad.layers if l.endswith('.Cu'))),
                              f.x,f.y,f.rot,f.side)
            np.testing.assert_allclose(land.bounds,[3,2.7,7,3.3])
    (root/'boards.json').write_text(json.dumps(records,indent=2))


if __name__=='__main__':
    import sys
    save(Path(sys.argv[1]))
