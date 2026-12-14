# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional load-dependent ranking on reciprocal DC copper port bases.

Each row is an independent balanced 1 A drive. Columns of the response
share the same physical node order. Each AC row is a positive-frequency
RMS phasor. Impedances in ohms, currents in A, losses in W. No automatic
selection of capacitor ties, source parasitics or return path.
"""
from dataclasses import dataclass
import numpy as np

from .electrical_moves import Prediction


def resistance(model, drives, *, groups, specific, leads):
    """Project a Stage 08 contact model, including interfaces and leads once."""
    d = np.asarray(drives, float)
    if d.ndim != 2 or not np.isfinite(d).all() or np.any(abs(d.sum(1)) > 1e-10):
        raise ValueError("unbalanced physical drives")
    r = model.solve(d, specific, groups=groups, lead_ohm=leads)
    matrix = r.volts @ d.T
    if not np.allclose(matrix.diagonal(), r.total_W, rtol=1e-7, atol=1e-11):
        raise ArithmeticError("power projection mismatch")
    return _check(matrix), r


def _check(r):
    r = np.asarray(r)
    if (r.ndim != 2 or r.shape[0] != r.shape[1] or not len(r) or np.iscomplexobj(r)
            or not np.isfinite(r).all() or not np.allclose(r, r.T, rtol=1e-7, atol=1e-11)
            or np.linalg.eigvalsh(r).min() < -1e-11):
        raise ValueError("invalid reciprocal port loss matrix")
    return (r+r.T)*.5


def buck_spectrum(feed, winding, ripple, count):
    """Return RMS phasors of the input pulse and winding ripple in CCM.

    Rise during on time, fall during off time. The unrepresented squared
    currents are reported in A². A tail is not a bound on resonant losses.
    """
    if (not 0 < feed < winding < np.inf or not 0 <= ripple < 2*winding
            or not isinstance(count, int) or count < 1):
        raise ValueError("invalid operating point")
    duty = feed/winding
    z = -2j*np.pi*np.arange(1, count+1)

    def ramp(width):
        # Integral of (t/width - 1/2) exp(z*t) from zero to width.
        x = z*width
        return width * (np.exp(x)/x - np.expm1(x)*(1/x**2 + .5/x))

    up = ripple*ramp(duty)
    pulse = np.sqrt(2)*(winding*np.expm1(z*duty)/z + up)
    triangle = np.sqrt(2)*(up - ripple*np.exp(z*duty)*ramp(1-duty))
    power = np.array([duty*(winding**2+ripple**2/12)-feed**2, ripple**2/12])
    ac = np.column_stack([pulse, triangle])
    return ac, np.maximum(0, power - np.sum(abs(ac)**2, axis=0))


def impedances(hz, series):
    """Per-branch external R, L, C in ohm, H, F. Use None for no series C."""
    f = np.asarray(hz, float)
    if f.ndim != 1 or not len(f) or not np.isfinite(f).all() or np.any(f <= 0):
        raise ValueError("invalid frequencies")
    z = 2j*np.pi*f
    columns = []
    for r, l, c in series:
        if not (0 <= r < np.inf and 0 <= l < np.inf and (c is None or 0 < c < np.inf)):
            raise ValueError("passive branches required")
        columns.append(r + z*l + (0 if c is None else 1/(z*c)))
    return np.column_stack(columns)


@dataclass(frozen=True)
class Response:
    matrix: np.ndarray
    amps: np.ndarray
    loss_W: float
    external_W: float | None
    gradient: np.ndarray
    frozen: np.ndarray

    def rms(self, transfer):
        """Signed unit responses, one column per monitored section."""
        a = np.asarray(transfer)
        if (a.ndim != 2 or a.shape[0] != len(self.matrix) or np.iscomplexobj(a)
                or not np.isfinite(a).all()):
            raise ValueError("missing signed basis")
        return np.linalg.norm(self.amps @ a, axis=0)

    def predict(self, candidate, *, gained_mm2, lost_mm2, matched, frozen=False):
        """First variation from a proposed change in the reduced R matrix.

        matched certifies same ordered excitations, stack, contact definition,
        reference temperature and compatible topology. Refit after each move.
        """
        if not matched:
            return Prediction({}, gained_mm2, lost_mm2, ("rebuild unmatched ports",))
        r = _check(candidate)
        if (r.shape != self.matrix.shape or not 0 <= gained_mm2 < np.inf
                or not 0 <= lost_mm2 < np.inf):
            raise ValueError("invalid move")
        change = np.sum((self.frozen if frozen else self.gradient)*(r-self.matrix))
        return Prediction({"loss": float(change)}, gained_mm2, lost_mm2)


def solve(matrix, dc, pulse, external, fixed):
    """Partition one demanded AC pulse among parallel sources.

    The first m ports share pulse. Remaining currents are imposed, including
    independent return drives. Include common copper and mutual resistance
    in matrix. External is (harmonics, m) series impedance excluding copper.
    DC is explicit. Frequency-dependent field redistribution is excluded.
    """
    r = _check(matrix)
    z = np.asarray(external, complex)
    dc, pulse, fixed = np.asarray(dc), np.asarray(pulse, complex), np.asarray(fixed, complex)
    if z.ndim != 2 or not z.size:
        raise ValueError("missing branch impedance")
    h, m = z.shape
    n = len(r)
    if (dc.shape != (n,) or np.iscomplexobj(dc) or pulse.shape != (h,)
            or fixed.shape != (h, n-m) or np.any(z.real < 0)
            or not all(np.isfinite(x).all() for x in (dc, pulse, z, fixed))):
        raise ValueError("invalid excitation")
    # Eliminate the common voltage and first current. Columns conserve KCL.
    u = np.zeros((n, m-1))
    u[0] = -1.
    u[1:m] = np.eye(m-1)
    x = np.zeros((h, n), complex)
    x[:, 0], x[:, m:] = pulse, fixed
    correction = np.zeros_like(x)
    if m > 1:
        a = u.T @ r @ u + np.einsum("hi,ij,ik->hjk", z, u[:m], u[:m])
        if np.max(np.linalg.cond(a)) > 1e11:
            raise ValueError("ill-conditioned sharing")
        def project(rhs):
            return np.linalg.solve(a, (rhs @ u)[..., None])[..., 0] @ u.T
        initial = x @ r
        initial[:, :m] += x[:, :m]*z
        x -= project(initial)
        correction = project(x.conj() @ r)
    volts = (x @ r)[:, :m] + x[:, :m]*z
    if (not np.allclose(x[:, :m].sum(1), pulse, atol=1e-10, rtol=1e-8)
            or not np.allclose(volts, volts[:, :1], atol=1e-10, rtol=1e-8)):
        raise ArithmeticError("port balance")
    amps = np.vstack([dc, x])
    frozen = (amps.conj().T @ amps).real
    cross = (correction.T @ x).real
    gradient = frozen - cross - cross.T
    return Response(r, amps, float(np.sum(frozen*r)), float(np.sum(z.real*abs(x[:, :m])**2)),
                    gradient, frozen)


class SiteBank:
    """Reuse one Stage 08 mesh to screen alternative wetting locations.

    The first fixed contacts are invariant. Remaining contacts are mutually
    exclusive sites on continuous existing metal. One is bonded at a time.
    Never populate all alternative contacts as floating equipotentials.
    Build a bank for each conductor and pair sites by physical pose.
    """

    def __init__(self, model, fixed, drives, *, specific):
        from scipy.sparse.linalg import splu
        d = np.asarray(drives, float)
        tags = tuple(model.tags)
        if (not isinstance(fixed, int) or not 1 <= fixed < len(tags)
                or len(set(tags)) != len(tags) or not 0 < specific < np.inf
                or d.ndim != 2 or not len(d) or d.shape[1] != fixed+1
                or not np.isfinite(d).all() or np.any(abs(d.sum(1)) > 1e-10)):
            raise ValueError("invalid bank")
        n = model.n
        self.mesh = (model, fixed, specific) if hasattr(model, "points") else None
        k = model.matrix
        for link in model.links[:fixed]:
            k = k + link/specific
        # Ground the last fixed terminal. Eliminate inactive alternatives.
        size = n+fixed-1
        factor = splu(k[:size, :size].tocsc())
        rhs = np.zeros((size, len(d)))
        rhs[n:] = d[:, :fixed-1].T
        self.mobile = d[:, -1]
        self.factor = factor
        self.base = factor.solve(rhs)
        self.base_r = rhs.T @ self.base
        self.sites = {}
        for j in range(fixed, len(tags)):
            link = model.links[j]
            ix = link.indices[link.indices < n]
            ix = np.unique(ix)
            local = link[np.r_[ix, n+j]][:, np.r_[ix, n+j]].toarray()/specific
            g = local[-1, -1]
            weights = -local[:-1, -1]/g
            if not g > 0 or not np.isclose(weights.sum(), 1., atol=1e-9, rtol=0):
                raise ValueError("invalid contact film")
            # Schur complement of the terminal. D is the zero-net shunt
            # caused by current redistribution over a finite equipotential.
            shunt = local[:-1, :-1] - g*np.outer(weights, weights)
            self.sites[tags[j]] = (ix, weights, g, shunt)

    def project(self, site, *, exact=False, steps=0):
        """Return port R for one site. Default uniform transfer is an upper
        bound at fixed currents only. exact=True restores finite crowding
        by a local Woodbury solve. Alternatively, positive steps enrich
        the current subspace using repeated local shunt responses.
        """
        if not isinstance(steps, int) or steps < 0 or (steps and exact):
            raise ValueError("choose one film approximation")
        ix, w, g, shunt = self.sites[site]
        s = len(self.base)
        load = np.zeros(s)
        load[ix] = w
        response = self.factor.solve(load)
        cross = np.outer(w @ self.base[ix], self.mobile)
        r = (self.base_r + cross + cross.T
             + (1/g + w @ response[ix])*np.outer(self.mobile, self.mobile))
        v = self.base[ix] + np.outer(response[ix], self.mobile)
        if steps:
            # Block Krylov subspace in local potentials. For T spanning
            # {V, GDV, ...}, the restricted redistribution is D T c.
            # Its dual cost matrix is T' D T + (D T)' G (D T).
            modes, images = [], []
            trial = v
            for _ in range(steps):
                trial = trial - trial.mean(0)
                if modes:
                    q = np.column_stack(modes)
                    trial -= q @ (q.T @ trial)
                q, singular, _ = np.linalg.svd(trial, full_matrices=False)
                q = q[:, singular > max(1e-15, singular[0]*1e-10)]
                if not q.size:
                    break
                modes.append(q)
                rhs = np.zeros((s, q.shape[1]))
                rhs[ix] = shunt @ q
                trial = self.factor.solve(rhs)[ix]
                images.append(trial)
            if modes:
                t = np.column_stack(modes)
                b = t.T @ shunt
                gram = b @ (t + np.column_stack(images))
                y = b @ v
                r -= y.T @ np.linalg.pinv(gram, hermitian=True, rcond=1e-11) @ y
        if exact:
            green = np.empty_like(shunt)
            for j, node in enumerate(ix):
                unit = np.zeros(s)
                unit[node] = 1.
                green[:, j] = self.factor.solve(unit)[ix]
            current = np.linalg.solve(np.eye(len(ix)) + shunt @ green, shunt @ v)
            r -= v.T @ current
        return _check(r)

    def add_mask(self, site, polygon):
        """Add a single-layer candidate on the same mesh.

        Mutually exclusive candidates can overlap one another. Check the
        actual fixed contact quadrature footprints and copper coverage.
        Moving a wetting mask assumes unchanged metal and no drill changes.
        """
        import shapely as sh
        if site in self.sites or self.mesh is None:
            raise ValueError("requires unique site on a single sheet")
        if polygon.geom_type != "Polygon" or not polygon.is_valid or polygon.area <= 0:
            raise ValueError("invalid wetting polygon")
        model, fixed, specific = self.mesh
        for _, _, _, mids in model.samples[:fixed]:
            # Recover vertices from the three cyclic edge midpoints.
            tri = mids.sum(axis=1, keepdims=True) - 2*mids
            if np.sum(sh.area(sh.intersection(sh.polygons(tri), polygon))) > 1e-12:
                raise ValueError("overlaps a fixed contact")
        mesh = model.points[model.ids]
        x, y, u, v = polygon.bounds
        idx = np.flatnonzero(((mesh.max(1) >= (x, y)) & (mesh.min(1) <= (u, v))).all(1))
        cut = sh.intersection(sh.polygons(mesh[idx]), polygon)
        triangles, parent = sh.get_parts(sh.constrained_delaunay_triangles(cut), return_index=True)
        area = sh.area(triangles)
        if not len(area) or not np.isclose(area.sum(), polygon.area, atol=1e-11, rtol=1e-7):
            raise ValueError("contact outside copper")
        cells = idx[parent]
        points = sh.get_coordinates(triangles).reshape(-1, 4, 2)[:, :3]
        # Consistent linear triangle mass matrix in original nodal basis.
        basis = (points-mesh[cells, :1]) @ model.grad[cells]
        basis[:, :, 0] += 1.
        mass = (basis.transpose(0, 2, 1) @ (np.eye(3)+1) @ basis)
        mass *= (area/(12*specific))[:, None, None]
        ix, ids = np.unique(model.ids[cells], return_inverse=True)
        ids = ids.reshape(-1, 3)
        g = area.sum()/specific
        matrix = np.zeros((len(ix), len(ix)))
        np.add.at(matrix, (ids[:, :, None], ids[:, None, :]), mass)
        w = matrix.sum(1)/g
        self.sites[site] = ix, w, g, matrix - g*np.outer(w, w)


def rank_poses(banks, poses, incumbent, cases, *, steps=2, refine=2):
    """Prioritize matched fixed-metal pad poses for full layout validation.

    banks are disjoint conductor models with consistent drive bases. poses
    maps pose IDs to one site per conductor. Each case is (dc, pulse,
    external, fixed) as in solve. Minimize worst modeled loss over supplied
    scenarios. The incumbent and first refine alternatives are re-solved
    locally. All remaining candidates retain their provisional ordering.
    No eligibility, fabrication, contact limit or thermal pass is implied.
    """
    banks, cases = tuple(banks), tuple(cases)
    if (not banks or len(set(map(id, banks))) != len(banks) or incumbent not in poses
            or not cases or not isinstance(refine, int) or refine < 0
            or len({b.base_r.shape for b in banks}) != 1):
        raise ValueError("missing or duplicate conductor, pose or load")
    cache = {}

    def evaluate(key, exact):
        sites = poses[key]
        if len(sites) != len(banks):
            raise ValueError("incomplete physical pose")
        terms = []
        for bank, site in zip(banks, sites):
            tag = bank, site, exact
            if tag not in cache:
                cache[tag] = bank.project(site, exact=exact, steps=0 if exact else steps)
            terms.append(cache[tag])
        r = sum(terms)
        return tuple(solve(r, *case).loss_W for case in cases)

    provisional = {k: evaluate(k, False) for k in poses}
    order = sorted((k for k in poses if k != incumbent), key=lambda k: max(provisional[k]))
    checked = {k: evaluate(k, True) for k in [incumbent, *order[:refine]]}
    result = {}
    for k in sorted(checked, key=lambda k: max(checked[k])) + order[refine:]:
        values = checked.get(k, provisional[k])
        base = checked[incumbent] if k in checked else provisional[incumbent]
        result[k] = dict(loss_W=values, change_W=tuple(a-b for a, b in zip(values, base)),
                         refined=k in checked, verified=False,
                         prediction=Prediction({"loss": max(values)-max(base)}, 0., 0.))
    return result


def cycle_response(solution, winding_A):
    """Differentiate a Stage 12 J112-source resolved harmonic solution.

    Preserve the native winding, external, local... column order, including
    mutual terms and boost polarity. Use solution.point() separately for
    tail intervals. The derivative covers the explicit harmonics only.
    """
    r = _check(sum(solution.sheets.values()))
    x, d = solution.current, solution.d
    if not 0 < solution.port < winding_A < np.inf or x.shape[1] != len(r):
        raise ValueError("invalid winding basis")
    dc = np.r_[winding_A, solution.port, np.zeros(len(r)-2)]
    amps = np.vstack([dc, x])
    fixed = (amps.conj().T @ amps).real
    if not np.allclose(fixed, solution.known, rtol=1e-9, atol=1e-11):
        raise ValueError("solution point mismatch")
    rhs = (x.conj() @ r @ d)[..., None]
    projected = np.linalg.solve(solution.loop @ d, rhs)[..., 0] @ d.T
    cross = (projected.T @ x).real
    return Response(r, amps, float(np.sum(fixed*r)), None, fixed-cross-cross.T, fixed)


def contact_map(response, model, drives, *, groups, specific, leads, conductor):
    """Return per-sample W and d(total W)/d(log local conductance).

    Use the same contact model and ordered columns as the supplied conductor.
    Includes redistribution on every other conductor via response.gradient.
    Sum the derivative over a fractional perturbation of an existing film.
    New, removed or translated contacts still require a SiteBank or refit.
    These are sensitivity diagnostics, never an additional heat source.
    """
    d = np.asarray(drives, float)
    n = len(response.matrix)
    if (d.ndim != 2 or len(d) != n or not np.isfinite(d).all()
            or np.any(abs(d.sum(1)) > 1e-10)):
        raise ValueError("inconsistent basis")
    target = _check(conductor)
    if target.shape != (n, n):
        raise ValueError("unmatched conductor shape")
    _check(response.matrix-target)
    # Polarize quadratic contact losses with one common factorization.
    i, j = np.triu_indices(n, 1)
    states = np.vstack([d, d[i]+d[j]])
    rows = []

    def contract(power, matrix):
        off = power[:, n:]-power[:, i]-power[:, j]
        return power[:, :n] @ matrix.diagonal() + off @ matrix[i, j]

    def collect(kind, layer, key, xy, watts):
        if kind != "interface":
            return
        if (not layer or not key or xy.shape != (len(watts), 2)
                or watts.shape != (len(xy), len(states)) or not np.isfinite(watts).all()
                or not np.isfinite(xy).all() or np.any(watts < 0)):
            raise ValueError("unlabelled or invalid contact sample")
        heat = contract(watts, response.frozen)
        if np.min(heat) < -1e-11:
            raise ArithmeticError("negative contact heat")
        rows.append(dict(layer=layer, key=key, xy_mm=xy, watts=np.maximum(heat, 0.),
                         dW_dlogG=-contract(watts, response.gradient)))

    r = model.solve(states, specific, groups=groups, lead_ohm=leads, tagged=collect)
    if ([(x["layer"], x["key"]) for x in rows] != list(model.tags)
            or not np.allclose(r.volts[:n] @ d.T, target, rtol=1e-7, atol=1e-11)):
        raise ValueError("unmatched contact operator")
    expected = contract(r.interface_W.T, response.frozen)
    if not np.allclose([x["watts"].sum() for x in rows], expected, atol=1e-10, rtol=1e-7):
        raise ArithmeticError("contact heat mismatch")
    return rows
