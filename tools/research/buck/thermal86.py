# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compatibility exports. Implementation lives in haslam.physics."""
from haslam.physics.thermal_fem import (
    triangulate, patches, mass, assemble, operators, conduction, Domain, Native,
)
from haslam.physics.thermal_fem import K_CU, K_FR4, K_FR4_IN
