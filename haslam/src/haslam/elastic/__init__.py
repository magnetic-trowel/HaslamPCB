# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic: place and route as one elastic state, from the netlist.

Input: an unplaced board (footprints, nets, outline, rules: what `sch_to_board.py` makes from a schematic).
No existing placement or copper is read. Opt-in: nothing else in haslam imports this package.

State (model.py)
    Body     a rigid thing with a pose (x, y, theta, side): one part, or a module (several parts plus their own
             copper and vias, moved and turned as a block). Any angle is allowed.
    Band     one connection of a net as a route through the free space of copper layers: per layer a chain of
             portals (gaps) it passes, joined by vias. Its drawn geometry is derived, never stored in the plan.
    Layers   each copper layer has its own free space. A surface-mount pad blocks only its own layer, so the
             layers under a part are open; a through-hole pad or a via blocks every layer. A layer given to a
             pour (plane) carries signal bands only at a price (`Design.plane_cost`).

Loop (loop.py)
    1 seed     bodies packed by connectivity, overlapping allowed (relax.seed)
    2 plan     mesh each layer's free space, route every band over portals with negotiated prices (plan.plan)
    3 relax    bodies slide and turn under band tension, portal pressure and overlap until settled (relax.relax)
       repeat 2-3 until no portal is overfull or nothing improves
    4 realise  draw each band inside its own corridor only (realise.realise); what does not fit is pressure
    5 settle   poses the placer's exact check rejects go through its legaliser (settle.settle: after the seed and
               around the draw phase), then the plan follows warm
    6 judge    KiCad DRC on the written board (io.judge); errors among the placed parts are the next settle's
               constraints and the board is drawn again; errors of tracks and vias go to the finishing bridge

Ground (grounds/): how ground is planned, drawn and written is a SPEC of ground schemes (`loop.run(ground=...)`,
`--ground`): part-attached vias, a priced plane layer, local ground groups, return vias, a planned skeleton, an
experimental lattice; 'auto' picks per board. ground.py models the pour as a conducting sheet; grounds/metrics.py
measures a routed board's ground.

Modules, one owner each: model.py (shared types, no logic beyond geometry helpers), io.py (board <-> Design,
writing, KiCad judge, test inputs), mesh.py + plan.py (free space, portals, band planner, pressure), relax.py
(seed, energy, moves), settle.py (the staged placer's check and repair on the bodies), realise.py (corridor drawing), loop.py + __main__.py (driver).

Units: mm, degrees, KiCad board frame (y down). Geometry: shapely 2 and numpy.
"""
