# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in M5 time-domain capacitor banks. No equivalent ESR iteration."""
from banks5 import compile_banks
from parts5 import Candidate
from thermal46 import HeatEngine
from design45 import LEVELS,Level


def attach(circuit,pair):
    """Bind a fresh circuit to two passive banks at its frozen operating point."""
    from copy import copy
    b = copy(circuit)
    object.__setattr__(b,'banks',compile_banks(pair))
    object.__setattr__(b,'networks',pair)
    return b


class Switching(Candidate):
    levels = dict(LEVELS,screen=Level(10,5,140,7,.4,LEVELS['screen'].margin))

    def __init__(self,provider,**kwargs):
        super().__init__(**kwargs)
        self.provider = provider
        self.local_C = (80.,70.,65.,65.)

    def device(self,model,vin):
        b = super().device(model,vin)
        return attach(b,self.provider(vin,b.target,*self.local_C[2:]))

    def solve(self,layout,level,vin=13.):
        row,heat = HeatEngine.solve(self,layout,level,vin)
        row.update(branch_rms_A=heat.branch_rms,devices_C=list(self.local_C))
        return row,heat
