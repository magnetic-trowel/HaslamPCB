# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""IPC-2152's inner-layer track heating: the temperature rise of a long isolated track inside the board.

IPC-2221's inner curve is its outer one with the current halved. Nobody measured it: the 1956 NBS tests were of outer
tracks, and inner ones were derated "on the expectation" that they cool worse. IPC-2152 (2009) measured both and found
inner tracks slightly cooler than outer ones: laminate takes heat from a track better than still air does. Brooks and
Adam digitized its inner charts and fitted, for each copper weight tested,

    dT = K I^a W^b Th^-1.52          (K, A, mils)

(D. Brooks, J. Adam, "Trace Currents and Temperatures Revisited", 2015, Table 3-1 and Appendix 6; the charts
themselves are paid and were not read; the paper reproduces one of them, the 2 oz inner chart, IPC-2152 Figure A-28, and the fit is
within 15 % of it). Where a weight has several K by track width the largest is used here, so the
fit errs hot on wide tracks: by up to 40 % of the rise on 0.5 oz tracks over 2.5 mm, up to 1.5x on 3 oz tracks under 0.5 mm.

Scope: one long track, no copper plane near it, 1.78 mm polyimide board, still air, widths from 0.13 mm. A plane beside
it makes it far cooler (Brooks and Adam's simulation of an outer track: 94.7 K alone, 33.7 K with a plane 0.25 mm
under it; haslam.em.thermal: 2.5-3x cooler at 0.2 mm). No measurement of that was found, so nothing here takes credit for it.
Neighbouring hot tracks and a thinner board make it hotter (IPC-2152 as quoted by Csapody and Geczy, ISSE 2025: outer
tracks 10-20 % on 1.5 mm FR-4, 30-40 % on 0.97 mm); the heat evaluator (haslam.excite.heat) is the check for those.

Used to read the rise of a track that exists (excite.dc.ipc_dT, `heat.track`), not to size one: the router, the intent
widths and the width gate keep IPC-2221's inner width, 1.4-4x wider. The 0.5 and 1 oz inner charts were seen only as these
authors digitized them, the fit reads up to 16 % cool on the narrowest 0.5 oz tracks, IPC-2152's conservative chart asks
for up to 1.4x its widths, and on a 0.8 mm board it has no margin left in the heat solver.
docs/topics/rules/power/high-current.md, "Trace width"."""
from __future__ import annotations

import math

MIL = 0.0254            # mm
TH_EXP = -1.52
# copper thickness (mils, the authors' value for 0.5, 1, 2 and 3 oz) -> K, a, b
FITS = ((0.65, 130.0, 2.0, -1.10), (1.35, 200.0, 1.9, -1.10), (2.7, 300.3, 2.0, -1.15), (3.9, 300.0, 1.9, -1.15))


def coefficients(t_mm):
    """(K, a, b) for a copper thickness: a tested weight's own, between two weights ln(dT) linear in ln(Th) (so the
    rise has no step where the nearest weight changes), beyond the tested weights the end one's."""
    x = math.log(t_mm / MIL)
    th = [math.log(f[0]) for f in FITS]
    if x <= th[0]:
        return FITS[0][1:]
    for x0, x1, lo, hi in zip(th, th[1:], FITS, FITS[1:]):
        if x <= x1:
            s = (x - x0) / (x1 - x0)
            return (math.exp((1 - s) * math.log(lo[1]) + s * math.log(hi[1])),
                    (1 - s) * lo[2] + s * hi[2], (1 - s) * lo[3] + s * hi[3])
    return FITS[-1][1:]


def inner_dT(current_a, width_mm, t_mm):
    """Temperature rise (K) of an inner track."""
    if current_a <= 0 or width_mm <= 0 or t_mm <= 0:
        return 0.0
    k, a, b = coefficients(t_mm)
    return k * current_a ** a * (width_mm / MIL) ** b * (t_mm / MIL) ** TH_EXP


def inner_width(current_a, dT, t_mm):
    """Width (mm) of an inner track for a current at a temperature rise."""
    if current_a <= 0:
        return 0.0
    k, a, b = coefficients(t_mm)
    return (dT / (k * current_a ** a * (t_mm / MIL) ** TH_EXP)) ** (1 / b) * MIL


def inner_ampacity(width_mm, t_mm, dT):
    """Current (A) an inner track carries at a temperature rise."""
    k, a, b = coefficients(t_mm)
    return (dT / (k * (width_mm / MIL) ** b * (t_mm / MIL) ** TH_EXP)) ** (1 / a)
