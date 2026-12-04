# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))  # repository root
"""decap_alloc classes the IC's transient current by len(pad_num) (pads), not distinct pins (build.n_pins)."""
import sys, math
sys.path.insert(0, os.path.join(_ROOT, 'haslam/tests'))
from shapely.geometry import box
from place_terms_fixtures import fp, cap0402, board, NETS
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs, decap_budget, ic_current_prior
from haslam.physics import build
def mk(ep_pads):
    pads = []
    n = 0
    for side in range(4):
        for k in range(7):
            n += 1
            t = -1.5 + 0.5 * k
            x, y = [(-2.5, t), (t, 2.5), (2.5, -t), (-t, -2.5)][side]
            net = '3V3' if n == 1 else 'GND' if n == 2 else f'S{n}'
            pads.append((str(n), net, x, y, 0.3, 0.3))
    m = int(math.sqrt(ep_pads))
    for a in range(m):
        for c in range(m):
            pads.append(("29", "GND", -1 + 2 * a / max(m - 1, 1) if m > 1 else 0, -1 + 2 * c / max(m - 1, 1) if m > 1 else 0, 3.0 / m, 3.0 / m))
    u = fp('U1', 'Package_DFN_QFN:QFN-32-1EP_5x5mm', pads, 20, 20, court=box(-3, -3, 3, 3))
    c1 = cap0402('C1', '3V3', 'GND', 16.0, 18.25)
    b = board([u, c1])
    brief = dict(nets=NETS, parts={}, structures=[dict(id='d', kind='decap', confidence=0.9, ic='uuid-U1', power_pins=['1'], ground_pins=['2'],
                 rail='3V3', ground='GND', caps=['uuid-C1'], hf_caps=['uuid-C1'], caps_p={'uuid-C1': 0.95}, function='load')])
    return b, brief
for ep in (1, 9):
    b, brief = mk(ep)
    T = Terms(b, brief, knobs=Knobs(jit='off'))
    s = T.structs[0]
    P = T.bv.parts[T.u2i['uuid-U1']]
    print('EP drawn as', ep, 'pads: pads', len(P.pad_num), 'distinct pins', build.n_pins(P), '->', s.alloc.basis[:110], '| alloc', round(s.alloc.value, 3), 'L_c', round(s.info.get('L_careful', 0), 3))
print('prior by pins: 33 ->', ic_current_prior(33), 'A; 41 ->', ic_current_prior(41), 'A')
