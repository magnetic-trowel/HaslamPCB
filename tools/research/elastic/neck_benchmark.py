# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic two-terminal sheet benchmark. Print CSV to stdout."""
import csv
import sys

import numpy as np
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from haslam.physics.copper_sheet import evaluate
from haslam.stage.neck_profile import series_gain, sheet_squares


def resistance(top, bottom, resolution):
    """Unit sheet resistance, equipotential full ends, zero flux at sides.

    Square finite-volume cells with unit conductance between neighbors
    and half-cell distance to each end contact. Drive with one volt.
    """
    dx = 1 / resolution
    x = np.arange(8 * resolution) // resolution
    y = (np.arange(-2 * resolution, 2 * resolution) + .5) * dx
    mask = (y[:, None] < top[x]) & (y[:, None] > -bottom[x])
    return sheet_squares(mask)


def fem_power(shape, pitch):
    """Independent linear triangle solver. One ampere and ideal end contacts."""
    layer = "F.Cu"
    pads = [("in", box(-1, -2, 0, 2), [layer]), ("out", box(8, -2, 9, 2), [layer])]
    return evaluate("strip", [], [], pads, {layer: [shape]}, {"in": 1., "out": -1.},
                    {layer: .035}, 1.6, {layer: 1e-4}, pitch=pitch,
                    electrical_only=True)["power"]


def benchmark(count=128):
    rng = np.random.default_rng(3)
    axis = LineString([(0, 0), (8, 0)])
    old = box(0, -.5, 8, .5)
    reference = fem_power(old, .0625)
    for index in range(count):
        top, bottom = .5 + rng.integers(0, 7, (2, 8)) / 4
        shape = unary_union([box(i, -b, i + 1, t)
                             for i, (t, b) in enumerate(zip(top, bottom))])
        yield dict(sample=index, area=1 - old.area / shape.area,
                   series=series_gain(axis, 1, 4, old, shape),
                   coarse=1 - resistance(top, bottom, 8) / 8,
                   fine=1 - resistance(top, bottom, 16) / 8,
                   fem=1 - fem_power(shape, .0625) / reference)


if __name__ == "__main__":
    writer = csv.DictWriter(sys.stdout, fieldnames="sample area series coarse fine fem".split())
    writer.writeheader()
    writer.writerows(benchmark())
