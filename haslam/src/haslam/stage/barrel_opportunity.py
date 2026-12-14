# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite through-barrel opportunities on a frozen thermal operating point."""

from functools import lru_cache

import numpy as np

from haslam import budget
from haslam import materials as mat
from haslam.em import ordering


class BarrelMap:
    """Reuse one shifted factor for finite moves including interactions and peak migration.

    Keep source currents and cooling fixed, retaining copper TCR and package slopes.
    Never use this estimate for electrical eligibility or as an operating limit.
    """

    def __init__(self, scene, *, cache_bytes=16 * 1024**2):
        if scene.missing or scene.unknown or scene.plan.get("shortfalls"):
            raise ValueError("unresolved thermal sources")
        th = scene._network()
        t, j, q, p, state = scene._steady(th)
        if not state["converged"] or not (np.any(q) or np.any(p)):
            raise ValueError("need stable excited scene")
        self.grid = scene.grid
        self.n_cells = th.n_cells
        self.idx = th.idx
        self.ambient = scene.plan["ambient"]
        self.refs = tuple(scene.refs)
        self._existing = {(v.x, v.y) for v in self.grid.vias}
        self.limits = np.array(
            [scene.plan["parts"][ref]["limit_C"] for ref in self.refs]
        )
        self.initial = np.r_[th._cell_values(t), j]
        self.slope = np.r_[mat.ALPHA_CU * th._cell_values(scene.q), scene.s]
        factor = th.lu
        if np.any(self.slope):
            from scipy.sparse import diags

            factor = th._factor((th.A - diags(self.slope)).tocsc())
            budget.charge("em_factor", ordering.fill(factor))
        nnz = ordering.fill(factor)
        self.gaps = np.asarray(self.grid.board.stackup.gaps)
        if (
            not len(self.gaps)
            or not np.isfinite(self.initial).all()
            or not np.isfinite(self.limits).all()
            or not np.isfinite(self.ambient)
        ):
            raise ValueError("invalid multilayer scene")
        self.before = self._metrics(self.initial)
        if type(cache_bytes) is not int or cache_bytes < 0:
            raise ValueError("invalid response cache size")
        # Hold only immutable factor data in the closure. Bound cache payload
        # by response bytes, independently of the number of proposed sites.
        n = len(self.initial)

        @lru_cache(maxsize=cache_bytes // self.initial.nbytes)
        def column(a, b):
            rhs = np.zeros(n)
            rhs[a] = 1
            rhs[b] = -1
            budget.charge("em_thermal_solve", nnz)
            return factor.solve(rhs)

        self._column = column

    def _metrics(self, values):
        j = values[self.n_cells :] + self.ambient
        return {
            "peak_rise_K": float(values[: self.n_cells].max()),
            "junction_C": dict(zip(self.refs, j.tolist(), strict=True)),
            "margin_K": dict(zip(self.refs, (self.limits - j).tolist(), strict=True)),
        }

    def _site(self, x, y):
        m = self.grid
        if not np.isfinite([x, y]).all():
            raise ValueError("invalid site")
        j, i = m.cell(x, y)
        if not (0 <= j < m.ny and 0 <= i < m.nx and m.active[j, i]):
            raise ValueError("site outside active board")
        return j, i

    def evaluate(self, additions):
        """Joint response to (x_mm, y_mm, drill_mm) tuples. No lands or tracks."""
        sites = {}
        coords = set()
        for x, y, d in additions:
            if not 0 < d < np.inf or (x, y) in coords or (x, y) in self._existing:
                raise ValueError("invalid drill or duplicate location")
            coords.add((x, y))
            key = self._site(x, y)
            sites[key] = sites.get(key, 0.0) + mat.barrel_area_mm2(
                d, mat.VIA_PLATING_MM
            )
        if not sites:
            raise ValueError("empty addition")
        # B contains signed layer differences. Solve the small system
        # (G^-1 + B' A^-1 B) f = B' T, then T_new = T - A^-1 B f.
        # Co-located raster links add in parallel, without assuming
        # equal sharing in the electrical network.
        idx = np.array([self.idx[:, j, i] for j, i in sites])
        u, v = idx[:, :-1].ravel(), idx[:, 1:].ravel()
        g = np.concatenate([mat.K_CU * a * 1e-3 / self.gaps for a in sites.values()])
        z = np.column_stack([self._column(a, b) for a, b in zip(u, v, strict=True)])
        flow = np.linalg.solve(
            np.diag(1 / g) + z[u] - z[v], self.initial[u] - self.initial[v]
        )
        relief = z @ flow
        if not np.isfinite(relief).all():
            raise ArithmeticError("nonfinite barrel response")
        after = self._metrics(self.initial - relief)
        cooling = {
            r: self.before["junction_C"][r] - j for r, j in after["junction_C"].items()
        }
        return dict(
            after,
            peak_gain_K=self.before["peak_rise_K"] - after["peak_rise_K"],
            junction_gain_K=cooling,
            loss_reduction_W=float(self.slope @ relief),
            resolved_sites=len(sites),
            verified=False,
            scope="fixed currents, added thermal barrels only",
        )

    def twins(self, option):
        """Stage 01 adapter. Excludes connecting traces and changed copper."""
        if option.get("kind") != "twins" or option.get("vias") or len(self.gaps) != 1:
            raise ValueError("expected two-layer added twins")
        return self.evaluate((x, y, d) for _, x, y, _, d in option["added"])

    def field(self, drill_mm, *, mask=None, ref=None):
        """Finite cooling in K for one through barrel. Untested cells remain NaN."""
        if not 0 < drill_mm < np.inf:
            raise ValueError("invalid drill")
        active = self.grid.active.copy()
        for x, y in self._existing:
            j, i = self.grid.cell(x, y)
            if 0 <= j < self.grid.ny and 0 <= i < self.grid.nx:
                active[j, i] = False
        if mask is not None:
            mask = np.asarray(mask)
            if mask.shape != active.shape or mask.dtype != bool:
                raise ValueError("expected boolean site mask")
            active = active & mask
        if ref is not None and ref not in self.refs:
            raise ValueError("unknown package")
        out = np.full(active.shape, np.nan)
        m = self.grid
        for j, i in zip(*np.nonzero(active), strict=True):
            r = self.evaluate(
                [(m.x0 + (i + 0.5) * m.pitch, m.y0 + (j + 0.5) * m.pitch, drill_mm)]
            )
            out[j, i] = r["peak_gain_K"] if ref is None else r["junction_gain_K"][ref]
        return out


def rank_twins(scenarios, options, *, rise_K):
    """Order same-price Stage 01 options on the worst matched thermal constraint.

    Supply a BarrelMap per mesh and operating case on the same parent geometry.
    Preserve every offer for Stage 03 price_tiers and full independent checks.
    """
    if not scenarios or not options or not 0 < rise_K < np.inf:
        raise ValueError("need scenarios, offers and positive rise budget")
    first = next(iter(scenarios.values()))
    for m in scenarios.values():
        if m.grid.names != first.grid.names or set(m.refs) != set(first.refs):
            raise ValueError("unmatched layers or packages")

    def slack(r):
        return min([rise_K - r["peak_rise_K"], *r["margin_K"].values()])

    rows = {}
    for key, option in options.items():
        cases = {label: m.twins(option) for label, m in scenarios.items()}
        worst = min(cases, key=lambda label: slack(cases[label]))
        gains = [
            slack(r) - slack(scenarios[label].before) for label, r in cases.items()
        ]
        rows[key] = {
            "worst_case": worst,
            "minimum_slack_K": slack(cases[worst]),
            "matched_gain_K": (min(gains), max(gains)),
            "cases": cases,
            "verified": False,
        }
    return dict(sorted(rows.items(), key=lambda pair: -pair[1]["minimum_slack_K"]))
