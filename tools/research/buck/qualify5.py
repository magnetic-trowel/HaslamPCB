# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 thermal refinement and boundary sensitivity. No hardware claims."""
from time import perf_counter
from bench4 import peak
import numpy as np
from electro5 import fixture,verify


def run():
    def trial(board,line,level='screen'):
        t = perf_counter()
        a = verify(board,line,level=level)
        print(board.m.pitch,board.h,line,level,round(perf_counter()-t,3),
              a['state'][4:],a['watts'],a['surface'].min(),a['surface'].max(),
              a['start_delta_K'],a['thermal_balance_W'],peak()/2**20,flush=True)
        return a
    coarse = trial(fixture(.2),13.)
    mid = fixture()
    base = trial(mid,13.)
    fine = trial(fixture(.05),13.)
    delta = max(abs(base['state']-fine['state']))
    print('refinement K',max(abs(coarse['state']-base['state'])),delta,flush=True)
    if not delta<.3:
        raise ArithmeticError("mesh sensitivity")
    no_via = trial(fixture(vias=False),13.)
    cooled = trial(fixture(h=15.),13.)
    if not cooled['state'][4]<base['state'][4]<no_via['state'][4]:
        raise ArithmeticError("unexpected thermal trend")
    for v in (11.,13.,15.):
        row = trial(mid,v,'final')
        if v==13. and max(abs(row['state']-base['state']))>.3:
            raise ArithmeticError("electrical refinement")


if __name__=='__main__':
    run()
