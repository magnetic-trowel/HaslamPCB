# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamsynth: from an LLM-authored circuit description to checked KiCad schematics and
placement intent. See synth/README.md."""
from .ir import (Barrier, Block, Design, DesignError, Domain, Isolation, Net, Part, PartDef, PinDef,
                 Ratings, VLimit)
from .boardgeom import SlotBarrier
from .placement import BoardSpec, Hole
from .wiring import Wiring

__all__ = ["Barrier", "Block", "BoardSpec", "Design", "DesignError", "Domain", "Hole", "Isolation", "Net",
           "Part", "PartDef", "PinDef", "Ratings", "SlotBarrier", "VLimit", "Wiring"]
__version__ = "0.1.0"
