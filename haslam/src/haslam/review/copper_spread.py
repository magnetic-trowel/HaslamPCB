# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Thermal spreading sensitivity on the present copper, for search only."""
import math

import numpy as np
import shapely as sh

from haslam.materials import K_CU
from . import heat


def _density(triangles, temperature, areas, thickness):
    """k t |grad T|² for each P1 element, in W K per square mm."""
    # Rotating every edge 90 degrees leaves the norm unchanged. Subtract
    # one nodal temperature to avoid a common-mode error on skinny cells.
    edges = np.roll(triangles, 1, axis=1)-np.roll(triangles, -1, axis=1)
    gradient = np.einsum("ni,nij->nj", temperature-temperature[:, :1], edges)/(2*areas[:, None])
    return K_CU*1.e-3*thickness*np.sum(gradient**2, axis=1)


def benefits(base, views, net, report, pitch, spec):
    """Sensitivity to adding metal on a single net under fixed heat sources.

    For K T = p the derivative of thermal compliance p.T T is -T.T dK T.
    Insert only each candidate's additional sheet conductance. Keep the
    original pulse watts and the baseline DC distributions for this test.
    The derivative is a search direction, never an estimate of peak rise.
    """
    mesh = heat.fem.Mesh(base, *heat.fem.geometry(base), pitch, heat.validate(spec))
    heat.contacts(base, mesh, spec)
    for name, row in report["results"].items():
        field = base.solve(name, row["injection_A"], pitch=pitch, field=True)
        if "error" in field:
            raise ValueError("unresolved thermal screening source on "+name)
        heat.transport(mesh, [field], field["loss_W"])
    heat.switching(base, mesh, report["checks"].get("switching", {}), pitch, fine=False)
    theta, _ = mesh.solve()
    values = [0.]*len(views)
    for j, layer in enumerate(mesh.layers):
        def sheet(view):
            return sh.union_all([g for n,g,_ in view._shapes[layer] if n == net])
        old = sheet(base)
        density = None
        for i, view in enumerate(views):
            extra = sheet(view).difference(old)
            if not extra.area:
                continue
            if density is None:
                density = _density(mesh.pts[mesh.ix], theta[j, mesh.ix], mesh.area, base.thickness[layer])
            ids = mesh.index.query(extra, predicate="intersects")
            area = sh.area(sh.intersection(mesh.faces[ids], extra))
            values[i] += float(area @ density[ids])
    if not all(math.isfinite(x) and x >= 0. for x in values):
        raise ValueError("nonfinite thermal sensitivity")
    return values
