# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stackup of a board that states none: what JLCPCB builds when an order asks for nothing special.

KiCad fills an unstated stackup with equal dielectrics (BOARD_STACKUP::BuildDefaultStackupList: 35 um copper, 10 um mask
per side, the rest split evenly), 0.48 mm each on a 1.6 mm 4-layer board. No fab builds that: the outer dielectrics are
thin prepreg (0.1-0.2 mm) and the cores take the rest, so the even split puts the planes 2-5 times too far away and every
loop over them reads too tall. JLCPCB's page (jlcpcb.com/impedance, read 2026-12-24) lists a "No requirement Stackup" for
1.6 mm boards with 1 oz outer and 0.5 oz inner copper:

    4 layers: 0.2104 prepreg (7628), 1.065 core, 0.2104 prepreg
    6 layers: 0.0994 prepreg (3313), 0.55 core, 0.1088 prepreg (2116), 0.55 core, 0.0994 prepreg

Other board thicknesses keep the prepregs and change the cores by the difference, the way the page's own variants differ;
8 and more layers repeat the 6-layer pattern (both inferred: the page's text shows 1.6 mm, 4 and 6 layers only). Two
layers need no assumption beyond the thickness. Copper weights are judged apart from the dielectrics: a file whose copper
is edited over default dielectrics keeps its copper, and the cores give up what that copper takes.
docs/topics/rules/stackup.md, "A board that states no stackup"."""
from __future__ import annotations

from .model import Stackup

CU_OUTER, CU_INNER, MASK = 0.035, 0.0152, 0.01          # mm; the mask per side is KiCad's
NOMINAL = 1.6                                           # mm, the boards the page lists
P7628, P3313, P2116, CORE = (0.2104, 4.4), (0.0994, 4.1), (0.1088, 4.16), 4.6      # (mm, permittivity); core permittivity
EVEN_TOL = 2e-3                                         # mm: KiCad writes the split rounded


def even_split(n, thickness, cu=None):
    """KiCad's default dielectric (mm) for n copper layers (35 um each, or `cu`, mm) in a board of `thickness`."""
    return (thickness - (sum(cu) if cu else CU_OUTER * n) - 2 * MASK) / max(1, n - 1)


def edited_copper(cu):
    """Whether somebody entered copper thicknesses `cu` (mm): KiCad's default is 35 um on every layer. One edited layer
    states the whole column, since a 35 um layer beside it was seen and left."""
    return any(abs(t - CU_OUTER) > 1e-6 for t in cu)


def fab_default(copper, thickness, cu=None):
    """The assumed Stackup of `copper` (layer names, top to bottom) for a board of `thickness` mm. `cu`: the copper
    thicknesses (mm) the file does state; they stay, marked so in cu_source, and the cores take the difference."""
    n = len(copper)
    build = [CU_OUTER] + [CU_INNER] * (n - 2) + [CU_OUTER] if n > 1 else [CU_OUTER]
    gaps, er = [even_split(n, thickness, cu)] * (n - 1), [4.5] * (n - 1)      # 2 layers (and an odd count)
    cu_source, cu = ("file", list(cu)) if cu else ("assumed", build)
    if n >= 4 and n % 2 == 0:
        outer = P7628 if n == 4 else P3313
        k = (n - 2) // 2                                                      # cores
        if n in (4, 6):
            core = {4: 1.065, 6: 0.55}[n] + (thickness - NOMINAL - (sum(cu) - sum(build))) / k
        else:
            core = (thickness - 2 * MASK - sum(cu) - 2 * outer[0] - (k - 1) * P2116[0]) / k
        if core > 0:
            gaps, er = [outer[0]], [outer[1]]
            for i in range(k):
                gaps += [core, (outer if i == k - 1 else P2116)[0]]
                er += [CORE, (outer if i == k - 1 else P2116)[1]]
    return Stackup(copper=list(copper), cu_thickness=cu, gaps=gaps, er=er, thickness=thickness, source="assumed",
                   cu_source=cu_source)


def untouched_default(gaps, er, thickness):
    """(why, the board's thickness) when a multilayer file's dielectrics are KiCad's own default that nobody edited, or
    None. The default is all equal, and one of: the even split of the stated thickness; the even split of KiCad's 1.6 mm
    (what stays when only copper is edited: KiCad then updates the total); 1.51 mm, the dielectric of the 1.6 mm 2-layer
    board the layers were added to (KiCad then states their 4.7 mm sum as a 4-layer board's thickness, which nobody
    chose either: 1.6 mm). Equal dielectrics of any other thickness, a split redone for edited copper among them, or any
    permittivity other than KiCad's 4.5 were entered by somebody and stand. edited_copper judges the copper."""
    n = len(gaps) + 1
    if n < 3 or max(gaps) - min(gaps) > EVEN_TOL or any(abs(e - 4.5) > 1e-6 for e in er):
        return None
    if abs(gaps[0] - even_split(2, NOMINAL)) <= EVEN_TOL:
        return (f"{n - 1} dielectrics of {gaps[0]:.3g} mm, a 2-layer board's repeated for every added layer",
                NOMINAL if thickness >= sum(gaps) else thickness)
    for t in (thickness, NOMINAL):
        if abs(gaps[0] - even_split(n, t)) <= EVEN_TOL:
            return f"{n - 1} equal dielectrics of {gaps[0]:.3g} mm, KiCad's even split of {t:g} mm", thickness
    return None
