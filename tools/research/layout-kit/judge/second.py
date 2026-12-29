# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""second physics model on a graded board: critical loops, rails, return path"""
import sys,json
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route.critical_recheck import board_physics
from haslam.physics import return_path
p=Path(sys.argv[1]); b=load(p); ph=board_physics(b,brief=build(b))
m={k:v.get('u') for k,v in ph.items() if not k.startswith('_')}
r=[x for g in (ph.get('_rails') or {}).values() if isinstance(g,dict) for x in g.values() if isinstance(x,(int,float))]
print(json.dumps(dict(loops_u=round(sum(3 if u is None else min(u,5) for u in m.values()),2),loops=m,rail_max_mohm=max(r,default=None),refplane=return_path.analyze(p)['summary'].get('score'))))
