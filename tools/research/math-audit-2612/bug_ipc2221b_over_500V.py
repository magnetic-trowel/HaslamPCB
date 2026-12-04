# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))  # repository root
"""IPC-2221B Table 6-1 above 500 V: spacing = the 500 V row + (V - 500) x rate (IPC's own worked example: B1 at 600 V =
0.25 + 100 x 0.0025 = 0.50 mm). The code returns V x rate. Equal for B2 (500 x 0.005 = 2.5), wrong for B1 (and B4/A6 in
haslamsynth)."""
import sys
from haslam.board_hazards import ipc2221b_spacing, IPC2221B, IPC2221B_PER_V
row500 = IPC2221B[-1]
for v in (500, 501, 600, 1000):
    for ext, name, base, rate in ((False, 'B1', row500[1], IPC2221B_PER_V[0]), (True, 'B2', row500[2], IPC2221B_PER_V[1])):
        exp = base if v <= 500 else base + (v - 500) * rate
        print(f'{v} V {name}: code {ipc2221b_spacing(v, ext):.4f} mm, IPC {exp:.4f} mm')
sys.path.insert(0, os.path.join(_ROOT, 'tools/research/llm-design/synth/src'))
try:
    from haslamsynth.emit import project as PJ
    r500 = PJ.IPC2221B[-1][1]
    for col in ('B1', 'B2', 'B4', 'A6'):
        v = 600
        print(f'synth {v} V {col}: code {PJ.ipc2221b_spacing(v, col)} mm, IPC {r500[col] + (v - 500) * PJ.IPC2221B_PER_V[col]:.3f} mm')
except Exception as e:
    print('synth import failed', e)
