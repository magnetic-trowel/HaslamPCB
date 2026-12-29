# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Layout kit: an intent file says what the circuit needs, the kit makes several complete boards of it and measures them.

    python -m haslam.layout info                          the circuit, as text
    python -m haslam.layout explore INTENT                eight boards and a table
    python -m haslam.layout check   DESIGN.py             placement and hand copper only
    python -m haslam.layout build   DESIGN.py [--keep Y]  one changed board, the rest as in Y
    python -m haslam.layout finish  DESIGN.py             full rebuild, variants, the best one written

Whoever writes the files (a person or a language model) says what serves what, chooses and changes; the code does what is
exact or repetitive. `intent` reads the intent file, `arrange` places from it, `explore` makes and compares candidates,
`design` reads a design file, `copper` draws, `power` makes the copper of the supplies, `maze` routes, `measure` and
`lint` report, `kicad_side` runs under KiCad's Python. Two copper layers, the back being the ground plane. How to use it:
plugins/haslam/skills/layout-pcb/SKILL.md.
"""
