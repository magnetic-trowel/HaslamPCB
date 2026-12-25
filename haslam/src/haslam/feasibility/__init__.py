# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Early feasibility check: can this board be built under its own rules, before any placement or routing?

`check(board_path, ...)` reads the board with the pure-Python loader (no KiCad, seconds) and returns a report of
findings. A finding that is a proof under the board's rules and the fab table (severity "block") stops the run:
routing it would only compute a bad result. Each finding names what is infeasible, the binding numbers, the
smallest rule relaxations that remove it (each labelled with the cheapest fab class that builds it,
haslam.route.fab), and whether it needs a decision. Estimates are marked `proof: false` and never stop a run.
The caller (the commanding LLM) decides: it changes the board's rules or stack-up (board facts), records the
change (haslam.feasibility.overrides), and the check runs again.

Checks (haslam.feasibility.core):
1. pad spacing and input integrity: different-net copper fixed relative to each other (one footprint's pads; the
   pads of parts the task does not move; input tracks and vias) closer than the clearance the rules require, or
   touching (an import defect inside a footprint, a short in the input);
2. ball grids: whether a track fits between two balls, whether a via of each type the rules allow fits at the
   diagonal site or in the pad, whether in-pad vias of neighbouring balls keep their clearance, and whether the
   balls a through via must take down are walled in on every layer; the via technology the part needs;
   each net class's via (the one the routers lay) against the board's own via rules (hole, annular ring,
   diameter), with the smallest legal via;
3. the human reference (when given): where it is closer than the task's clearance and the gap it uses;
4. placement density (movable parts): courtyard area against board area per side;
5. pins no copper can reach (`pins_cannot_escape`): pads that neither the narrowest legal track nor the smallest legal
   through via can touch while keeping the clearance to the copper fixed around them.

docs/topics/architecture/feasibility-check.md describes the report and the override loop.
"""
from .core import GATE_FILE, SCHEMA, check, gate  # noqa: F401
