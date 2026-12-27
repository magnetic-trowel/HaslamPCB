# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compatibility exports. Implementation lives in haslam.physics."""
from haslam.physics.switching import (
    inverse_flux, _cycle, coefficients,
)

from haslam.physics.switching import operating_point as _operating_point
from broadband import stage


def operating_point(model,vin,step,seed=None,*,circuit=None):
    return _operating_point(model,vin,step,seed,circuit=stage(model,vin) if circuit is None else circuit)
