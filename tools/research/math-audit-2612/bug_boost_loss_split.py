# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))  # repository root
"""Boost converter loss split: build._cell_losses passes the cell's excite V (the boost's OUTPUT bus, as
haslam.circuit.structures sets it: excite V = volts(rail), rail = output rail for a boost) as v_in."""
import sys
sys.path.insert(0, os.path.join(_ROOT, 'haslam/tests'))
from place_terms_fixtures import buck_board
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs, converter_loss_split
from haslam.physics.converter import duty, ETA
b, brief = buck_board(p_w=0.5)
cell = brief['structures'][0]
# make it a 3.3 V -> 12 V boost the way haslam.circuit.structures writes one: rail = the output rail, excite V = volts(rail)
cell.update({'class': 'boost', 'rail': 'VOUT', 'vin': '3V3', 'vout': 'VOUT', 'excite': {'V': 12.0, 'I': 1.0, 't_sw_ns': 5.0}})
T = Terms(b, brief, knobs=Knobs(jit='off'))
print('split notes (code):', T._th_info['split'])
d_true = duty('boost', 3.3, 12.0)
print('true D', d_true, '1-D', 1 - d_true, ' code D = duty(boost, 12, 12) =', duty('boost', 12.0, 12.0), 'eta', ETA[1])
print('expected split:', converter_loss_split(0.5, 3.3, 12.0, 1.0, True, True, False))
print('code split    :', converter_loss_split(0.5, 12.0, 12.0, 1.0, True, True, False))
# without excite V the net voltage is used and the split is right
cell['excite'] = {'I': 1.0, 't_sw_ns': 5.0}
T = Terms(b, brief, knobs=Knobs(jit='off'))
print('no excite V  :', T._th_info['split'])
