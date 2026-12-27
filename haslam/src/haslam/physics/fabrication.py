# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Uniform board process perturbations in mm and relative material scales."""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Process:
    foil: float = 1.          # relative to specified finish
    etch: float = 0.          # radial removal, negative for growth
    dx: float = 0.            # global drill registration
    dy: float = 0.
    plating: float = .020
    core: float = 1.
    er: float = 4.2
    conductivity: float = 1.

    def __post_init__(self):
        if (not np.isfinite(list(vars(self).values())).all() or self.er<1 or
                min(self.foil,self.plating,self.core,self.conductivity)<=0):
            raise ValueError('invalid build')
