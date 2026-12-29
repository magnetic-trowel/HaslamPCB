# SPDX-License-Identifier: GPL-3.0-or-later
"""DC current crowding from the same sheet and via fields as the loss.

Aggregate by power before taking a square root. Neither averaging the net
RMS values nor taking the maximum of a mesh-dependent point field represents
the simultaneous experiment.
"""
import math
from fractions import Fraction

AXIS = "j_eff_A_mm2"
NUMERATOR = "concentration_W_A2_mm4"


def _sample(row):
    p,c = row.get("loss_W"), row.get(NUMERATOR)
    if (not all(type(v) in (int,float) and math.isfinite(v) for v in (p,c))
            or p<=0 or c<0):
        raise ValueError("incomplete current concentration sample")
    return p,c


def _rms(pairs):
    return math.sqrt(math.fsum(c for p,c in pairs)/math.fsum(p for p,c in pairs))


def _extreme(groups, pick):
    """Extremize a ratio of sums without enumerating the product of the mesh choices.

    At any trial r, each rail independently extremizes C - r P. If the
    sum vanishes, the associated ratio is optimal. Otherwise it strictly
    improves and the finite set of sample combinations ensures termination.
    Exact fractions avoid cycles when two witnesses differ by a few ulps.
    """
    r=Fraction()
    while True:
        witness = [pick(variants, key=lambda v:v[1]-r*v[0]) for variants in groups]
        best = sum(c for p,c in witness)/sum(p for p,c in witness)
        if r==best:
            return math.sqrt(float(r))
        r=best


def envelope(variants):
    """Each (P,C) pair must come from the same rail on the same mesh."""
    groups=[[(Fraction(p),Fraction(c)) for p,c in rows] for rows in variants]
    return [_extreme(groups,op) for op in (min,max)]


def attach(record, results, refinement=None):
    """Keep simultaneous levels separate from the independent rail sensitivity check."""
    if (record["issues"] or not results or
            not any(NUMERATOR in row for row in results.values())):
        return
    levels=[[row,row["refinement"]] for row in results.values()]
    if refinement:
        for name,group in zip(results,levels):
            group.append(refinement.get(name,group[-1]))
    try:
        aligned=[_rms([_sample(row) for row in rows]) for rows in zip(*levels)]
        bounds=envelope([[_sample(r) for row in group for r in
                         ([row,row["grid_check"]] if "grid_check" in row else [row])]
                         for group in levels])
    except ValueError as exc:
        record["missing"]=sorted(set(record["missing"])|{str(exc)})
        return
    record["samples"][AXIS]=aligned
    record.setdefault("grid_samples",{})[AXIS]=bounds
