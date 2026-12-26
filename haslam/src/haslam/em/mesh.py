# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The raster of a board's copper, the conductor network on it, and its terminals.

Every copper layer is rasterized on one square grid (pitch p, origin x0, y0, in mm), each cell
labelled with its net. Neighbouring cells of the same net on a layer are joined by a bar (x or
y directed, p long, p wide, the layer's thickness), split through the thickness into `nsub`
parallel filaments that share the bar's end nodes, so current can crowd toward a facing plane.
Vias are vertical barrels joining their own net's cells on each layer they pass. Terminals
(a pad, a via landing) are equipotential: their cells are contracted to one node. Lumped
branches (a part between two terminals: R, L, C in series) carry no mutual inductance.

The square grid is a finite-volume discretization of the sheet current: a square network is
isotropic in the continuum limit, so diagonal copper is represented. At its edges the face between
two cells carries the copper that crosses it (`Mesh.bars`), so a boundary at any angle or offset
conducts at its true width. A track narrower than 3 p is a chain of cells whose bars stand for the
track as drawn: its width and length in R, and its true strip in the near field (haslam.em.near),
so its inductance does not depend on its angle to the grid. The current across it is taken uniform.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from haslam import materials as MAT

from . import near as NR

MM = 1e-3
SIGMA_CU = MAT.SIGMA_CU   # S/m, annealed copper at T_REF_C (haslam.materials)
ALPHA_CU = MAT.ALPHA_CU   # 1/K, copper's resistance temperature coefficient at T_REF_C (haslam.materials)
T_REF_C = MAT.T_REF_C     # C, the temperature SIGMA_CU holds at
PLATING = MAT.VIA_PLATING_MM * 1e-3   # m, via barrel wall (IPC-6012 class 2 average, haslam.materials)


@dataclass
class Layer:
    name: str
    z: float              # bottom of the copper, mm (B.Cu at 0 counts upward)
    t: float              # thickness, mm
    nsub: int = 2         # filaments through the thickness

    def subs(self):
        """[(z_bottom, thickness)] in m: slices graded toward both faces (Chebyshev spacing), where
        high-frequency current crowds."""
        n = self.nsub
        e = (1 - np.cos(np.pi * np.arange(n + 1) / n)) / 2
        return [((self.z + self.t * e[k]) * MM, self.t * (e[k + 1] - e[k]) * MM) for k in range(n)]


@dataclass
class Via:
    x: float
    y: float
    layers: list          # layer indices it joins, top to bottom
    net: int
    drill: float          # mm
    plating: float = PLATING


# the DC limit of a part's impedance function: evaluated at W_DC (rad/s), an open circuit beyond OPEN ohms
# (a 1 nF capacitor reads 1e15 at W_DC; the reduced solves are equilibrated, haslam.em.reduce)
W_DC = 1e-6
OPEN = 1e12


@dataclass
class Lumped:
    a: str
    b: str
    R: float = 0.0
    L: float = 0.0
    C: float | None = None
    name: str = ""
    zf: object = None        # callable w -> impedance (a circuit model), replacing R, L, C

    @property
    def short(self):
        return self.zf is None and self.R == 0 and self.L == 0 and not self.C

    def z(self, w):
        """Impedance at w (rad/s); at w = 0 the DC limit: a capacitor in series is open (OPEN ohms)."""
        if self.zf is not None:
            if w > 0:
                return complex(self.zf(w))
            z = complex(self.zf(W_DC))
            return z if abs(z) < OPEN else complex(OPEN)
        z = self.R + 1j * w * self.L
        if self.C:
            z = z + (1 / (1j * w * self.C) if w > 0 else OPEN)
        return z


@NR.njit(cache=True)
def _flood(ok, seed):
    """The samples of ok (bool, 2-D) reached from seed's through 4-neighbours."""
    ny, nx = ok.shape
    out = seed & ok
    grew = True
    while grew:
        grew = False
        for j in range(ny):
            for i in range(nx):
                if ok[j, i] and not out[j, i] and ((j > 0 and out[j - 1, i]) or (j + 1 < ny and out[j + 1, i])
                                                   or (i > 0 and out[j, i - 1]) or (i + 1 < nx and out[j, i + 1])):
                    out[j, i] = grew = True
    return out


@NR.njit(cache=True)
def _main_piece(sub):
    """Per cell (n, s, s) of samples: its largest connected piece, the copper its node stands for."""
    out = np.zeros(sub.shape, np.bool_)
    s = sub.shape[1]
    for q in range(sub.shape[0]):
        left = sub[q].copy()
        best = 0
        for j in range(s):
            for i in range(s):
                if left[j, i]:
                    seed = np.zeros((s, s), np.bool_)
                    seed[j, i] = True
                    piece = _flood(left, seed)
                    n = piece.sum()
                    if n > best:
                        best = n
                        out[q] = piece
                    left &= ~piece
    return out


@NR.njit(cache=True)
def _joined(sub, main, ka, kb, horizontal):
    """Per bar between cells ka and kb (rows of sub; -1: all copper), kb next to ka along x (horizontal) or y: do their
    main pieces join within the two cells?"""
    s = sub.shape[1]
    out = np.ones(ka.size, np.bool_)
    for q in range(ka.size):
        ok, seed, goal = np.ones((s, 2 * s), np.bool_), np.zeros((s, 2 * s), np.bool_), np.zeros((s, 2 * s), np.bool_)
        for j in range(s):
            for i in range(s):
                u, v = (j, i) if horizontal else (i, j)            # the pair laid along the second axis
                if ka[q] >= 0:
                    ok[u, v] = sub[ka[q], j, i]
                seed[u, v] = ka[q] < 0 or main[ka[q], j, i]
                if kb[q] >= 0:
                    ok[u, v + s] = sub[kb[q], j, i]
                goal[u, v + s] = kb[q] < 0 or main[kb[q], j, i]
        out[q] = (_flood(ok, seed) & goal).any()
    return out


@dataclass
class Mesh:
    x0: float
    y0: float
    nx: int
    ny: int
    pitch: float
    layers: list
    sigma: float = SIGMA_CU
    nets: list = field(default_factory=list)
    vias: list = field(default_factory=list)
    lumped: list = field(default_factory=list)
    terminals: dict = field(default_factory=dict)      # name -> list of (layer, j, i)
    ports: list = field(default_factory=list)          # (name, plus terminal, minus terminal)
    internal: list = field(default_factory=list)       # nodes inside parts (an IC's die): no copper
    exact_coverage: bool = False   # diagnostic: clip polygon boundaries instead of sampling

    def __post_init__(self):
        self.lab = np.full((len(self.layers), self.ny, self.nx), -1, np.int32)
        self.thin = {}          # (layer, orientation, j, i) -> (width mm, length scale): sub-cell tracks
        self.strip = {}         # same keys: the strip of track each such bar stands for (haslam.em.near): (x, y centre,
        #                         ux, uy direction, length mm, width mm, |cos| to the bar's axis, segment number)
        self.panel = {}         # (layer, j, i) of a thin track's cell -> the strip its charge sits on, likewise
        self.n_seg = 0          # straight thin-track segments painted so far
        self.bridges = []       # thin tracks' skipped cells: (layer, net, cell a, cell b, length mm, width mm)
        self.ends = []          # thin tracks' ends: (layer, net, point, chain cell | None, other point | None,
        #                         length mm from the point to the cell (or to the other point), width mm)
        self.end_chains = []    # per end (same order): (the track's chain cells from that end inward with their
        #                         distance along the track from the end cell (mm), the track's other end point,
        #                         its length mm); None for a track with no cell of its own
        self.cov = np.zeros(self.lab.shape)    # copper coverage of each cell (0..1), for edge cells
        # the copper fraction of each cell's face to the next cell along x and y; nan: not known (bars)
        precision = np.float64 if self.exact_coverage else np.float32
        self.face = {o: np.full(self.lab.shape, np.nan, precision) for o in ("x", "y")}
        self.face_at = {o: np.zeros(self.lab.shape, precision) for o in ("x", "y")}      # its middle, cells off centre

    @classmethod
    def over(cls, x0, y0, x1, y1, pitch, layers, **kw):
        nx = int(np.ceil((x1 - x0) / pitch - 1e-9))
        ny = int(np.ceil((y1 - y0) / pitch - 1e-9))
        return cls(x0, y0, nx, ny, pitch, layers, **kw)

    # ------------------------------------------------------------------ painting
    def net_id(self, name):
        if name not in self.nets:
            self.nets.append(name)
        return self.nets.index(name)

    def centres(self):
        xs = self.x0 + (np.arange(self.nx) + 0.5) * self.pitch
        ys = self.y0 + (np.arange(self.ny) + 0.5) * self.pitch
        return np.meshgrid(xs, ys)

    def _window(self, geom, ring=0):
        """(j0, j1, i0, i1): the cells under geom's bounds and `ring` more on each side, clipped to the grid."""
        p = self.pitch
        gx0, gy0, gx1, gy1 = geom.bounds
        i0, j0 = max(int(np.floor((gx0 - self.x0) / p)) - ring, 0), max(int(np.floor((gy0 - self.y0) / p)) - ring, 0)
        i1 = min(int(np.floor((gx1 - self.x0) / p)) + 1 + ring, self.nx)
        j1 = min(int(np.floor((gy1 - self.y0) / p)) + 1 + ring, self.ny)
        return j0, j1, i0, i1

    def cells_in(self, geom):
        """Boolean (ny, nx): cell centres inside a shapely geometry (mm)."""
        import shapely
        out = np.zeros((self.ny, self.nx), bool)
        if geom is None or geom.is_empty:
            return out
        j0, j1, i0, i1 = self._window(geom, 1)
        if j0 >= j1 or i0 >= i1:
            return out
        p = self.pitch
        X, Y = np.meshgrid(self.x0 + (np.arange(i0, i1) + 0.5) * p, self.y0 + (np.arange(j0, j1) + 0.5) * p)
        shapely.prepare(geom)
        out[j0:j1, i0:i1] = shapely.contains_xy(geom, X, Y)
        return out

    SUB = 4                # sub-samples per cell side for the coverage of edge cells
    FACE = 16              # sample points along a cell face for its copper aperture
    MIN_COV = 0.25         # a thin track's chain may take a cell another net covers less than this (paint_line)

    def _sampled(self, geom):
        """(window (j0, j1, i0, i1), cov, sub, at) of a shapely geometry (mm): each window cell's covered fraction; for
        the cells its outline passes, their SUB x SUB samples sub[at[j, i]] (at: -1 for the other cells, which are all
        copper or none). None off the grid. The outline itself is walked, so a slot narrower than a cell is seen also
        where every cell centre around it lies in copper, and a pad between two rows of centres covers half of each."""
        import shapely
        p = self.pitch
        j0, j1, i0, i1 = self._window(geom, 2)
        if i0 >= i1 or j0 >= j1:
            return None
        X, Y = np.meshgrid(self.x0 + (np.arange(i0, i1) + 0.5) * p, self.y0 + (np.arange(j0, j1) + 0.5) * p)
        shapely.prepare(geom)
        cov = shapely.contains_xy(geom, X, Y).astype(float)
        xy = shapely.get_coordinates(shapely.segmentize(shapely.boundary(geom), p / 4))
        ii = np.floor((xy[:, 0] - self.x0) / p).astype(np.int64) - i0
        jj = np.floor((xy[:, 1] - self.y0) / p).astype(np.int64) - j0
        ok = (ii >= 0) & (ii < i1 - i0) & (jj >= 0) & (jj < j1 - j0)
        edge = np.zeros(cov.shape, bool)
        edge[jj[ok], ii[ok]] = True
        at = np.full(cov.shape, -1, np.int64)
        jj, ii = np.nonzero(edge)
        at[jj, ii] = np.arange(len(jj))

        def samples(j, i, n):
            off = (np.arange(n) + 0.5) / n - 0.5
            oy, ox = np.meshgrid(off, off, indexing="ij")
            s = shapely.contains_xy(geom, X[j, i][:, None] + ox.ravel()[None] * p, Y[j, i][:, None] + oy.ravel()[None] * p)
            return np.asarray(s, bool).reshape(-1, n, n)
        n = self.SUB
        sub = samples(jj, ii, n)
        if len(jj):
            cov[jj, ii] = sub.mean(axis=(1, 2))
            # a cell the outline passes and no sample hits holds a corner or a sliver (its face can still pass a tenth
            # of the copper of a track at 45 degrees): looked at n times finer
            q = np.nonzero(~sub.any(axis=(1, 2)))[0]
            fine = samples(jj[q], ii[q], n * n)
            cov[jj[q], ii[q]] = fine.mean(axis=(1, 2))
            sub[q] = fine.reshape(-1, n, n, n, n).any(axis=(2, 4))
        return (j0, j1, i0, i1), cov, sub, at

    def _clip_coverage(self, geom, cov, j0, j1, i0, i1):
        """Exact area of polygonal input, before occupancy and connectivity rules.

        Test cells against every boundary ring including holes narrower than a
        pixel. Away from the boundary, the centre test is exact. Limit live
        GEOS polygons even when a plane spans the whole board.
        """
        import shapely
        shapely.prepare(geom)
        boundary = geom.boundary
        if boundary is None:
            raise ValueError("exact coverage requires polygonal geometry")
        shapely.prepare(boundary)
        p = self.pitch
        count = (j1 - j0) * (i1 - i0)
        for start in range(0, count, 4096):
            j, i = np.divmod(np.arange(start, min(start + 4096, count)), i1 - i0)
            j += j0
            i += i0
            x, y = self.x0 + i * p, self.y0 + j * p
            cells = shapely.box(x, y, self.x0 + (i + 1) * p, self.y0 + (j + 1) * p)
            edge = shapely.intersects(boundary, cells)
            values = shapely.contains_xy(geom, x + p/2, y + p/2).astype(float)
            if edge.any():
                area = shapely.area(shapely.intersection(geom, cells[edge]))
                frac = np.clip(area / (p * p), 0., 1.)
                # A translated, exactly quarter-filled cell must not flicker
                # across MIN_COV solely because of coordinate subtraction.
                tol = 16 * np.finfo(float).eps * max(p, np.abs(x).max(), np.abs(y).max()) / p
                frac[np.abs(frac - self.MIN_COV) <= tol] = self.MIN_COV
                values[edge] = frac
            cov[j, i] = values
        return cov

    def coverage(self, geom=None, rect=None):
        """(ny, nx) fraction of each cell covered by the copper: exact 0/1 away from its edge, sampled
        on SUB x SUB points per cell along it by default. Mesh.over(..., exact_coverage=True)
        clips polygons at cell boundaries instead. The occupancy threshold, thin-track chains,
        terminal placement and conductor model are unchanged. Sampling also considers cells where no
        cell centre lies inside it (a 0.25 mm pad between two rows of centres at 0.25 mm pitch, whose
        edges fall on the centres: it covers half of each row, not nothing)."""
        if rect is not None:
            X, Y = self.centres()
            x0, y0, x1, y1 = rect
            p = self.pitch
            fx = np.clip((np.minimum(X + p / 2, x1) - np.maximum(X - p / 2, x0)) / p, 0, 1)
            fy = np.clip((np.minimum(Y + p / 2, y1) - np.maximum(Y - p / 2, y0)) / p, 0, 1)
            return fx * fy
        cov = np.zeros((self.ny, self.nx))
        if geom is None or geom.is_empty:
            return cov
        if self.exact_coverage:
            j0, j1, i0, i1 = self._window(geom, 2)
            if i0 >= i1 or j0 >= j1:
                return cov
            return self._clip_coverage(geom, cov, j0, j1, i0, i1)
        s = self._sampled(geom)
        if s is not None:
            j0, j1, i0, i1 = s[0]
            cov[j0:j1, i0:i1] = s[1]
        return cov

    def claim(self, layer, cells, net_id):
        """Give the cells (a (ny, nx) mask or one (j, i)) of `layer` to a net; what was known of a cell that changes
        hands (its faces' apertures, a thin track in it) is forgotten."""
        take = np.zeros((self.ny, self.nx), bool)
        take[cells] = True
        new = take & (self.lab[layer] != net_id)
        ax, ay = self.face["x"][layer], self.face["y"][layer]
        ax[new] = np.nan
        ax[:, :-1][new[:, 1:]] = np.nan
        ay[new] = np.nan
        ay[:-1][new[1:]] = np.nan
        self.lab[layer][take] = net_id
        if self.panel or self.thin:                    # and so are the thin tracks that ran there
            for j, i in np.argwhere(new):
                self.panel.pop((layer, j, i), None)
                for key in ((layer, "x", j, i), (layer, "x", j, i - 1), (layer, "y", j, i), (layer, "y", j - 1, i)):
                    self.thin.pop(key, None), self.strip.pop(key, None)

    def paint(self, layer, net, geom=None, mask=None, cov=None):
        """Label the cells of `geom` (shapely, mm) or `mask` on layer index `layer` with `net`, keeping
        each cell's copper coverage (edge cells: partial). Later paint wins where it covers a cell at
        least as much. The copper crossing the face between two cells sets their bar's width (_faces)."""
        k = self.net_id(net)
        shape = None
        clipped = False
        if mask is not None and cov is None:
            cov = mask.astype(float)
        elif cov is None and self.exact_coverage and geom is not None and not geom.is_empty:
            cov = self.coverage(geom)
            clipped = True
        elif cov is None:
            cov = np.zeros((self.ny, self.nx))
            shape = self._sampled(geom) if geom is not None and not geom.is_empty else None
            if shape is not None:
                j0, j1, i0, i1 = shape[0]
                cov[j0:j1, i0:i1] = shape[1]
        # every cell the copper covers any of: a wide track at 45 degrees loses 14 % of its conductance with the cells
        # it covers less than a quarter of
        m = cov > 0
        own = self.lab[layer] == k
        take = m & (own | (cov >= self.cov[layer] * 0.999) | (self.lab[layer] < 0))
        self.cov[layer][take] = np.where(own[take], np.maximum(self.cov[layer][take], cov[take]), cov[take])
        self.claim(layer, take, k)
        if shape is not None:
            self._faces(layer, k, geom, shape)
        elif clipped:
            self._exact_faces(layer, k, geom, cov)
        return int(take.sum())

    def _exact_faces(self, layer, k, geom, cov):
        """Intersect adjacent cut cells to measure their shared copper.

        A node represents one connected piece. As for the sampled mesh,
        use the largest piece so a slot within a cell cannot short its banks.
        """
        import shapely as sh

        def largest(g):
            if g.geom_type == "Polygon":
                return g
            return max((largest(p) for p in getattr(g, "geoms", ())),
                       key=lambda p: p.area, default=sh.Polygon())

        p = self.pitch
        def pieces(j, i):
            cells = sh.box(self.x0 + i*p, self.y0 + j*p, self.x0 + (i+1)*p, self.y0 + (j+1)*p)
            cut = sh.intersection(geom, cells)
            for idx in np.flatnonzero(sh.get_type_id(cut) != sh.GeometryType.POLYGON):
                cut[idx] = largest(cut[idx])
            return cut

        mine = (self.lab[layer] == k) & (cov > 0)
        for o, dj, di in (("x", 0, 1), ("y", 1, 0)):
            a, b = (np.s_[:, :-1], np.s_[:, 1:]) if di else (np.s_[:-1], np.s_[1:])
            both = mine[a] & mine[b]
            whole = both & (cov[a] == 1) & (cov[b] == 1)
            self.face[o][layer][a][whole] = 1.
            self.face_at[o][layer][a][whole] = 0.
            jj, ii = np.nonzero(both & ~whole)
            for start in range(0, len(jj), 4096):
                j, i = jj[start:start+4096], ii[start:start+4096]
                face = sh.intersection(pieces(j, i), pieces(j+dj, i+di))
                ap = np.clip(sh.length(face) / p, 0., 1.)
                open_face = ap > 0
                center = sh.centroid(face[open_face])
                pos = sh.get_y(center) - self.y0 if di else sh.get_x(center) - self.x0
                mid = np.zeros_like(ap)
                mid[open_face] = pos/p - (j if di else i)[open_face] - .5
                self._store_face(layer, o, j, i, ap, mid)

    def _store_face(self, layer, o, jj, ii, ap, mid):
        f, c = self.face[o][layer], self.face_at[o][layer]
        up = ~(f[jj, ii] >= ap)  # painted twice: the wider copper
        f[jj[up], ii[up]], c[jj[up], ii[up]] = ap[up], mid[up]

    def _faces(self, layer, k, geom, shape):
        """The aperture (0..1) of the faces between net k's neighbouring cells where geom's outline passes: the
        fraction of the shared face inside the copper, which is what an in-plane current crosses (a cut-cell finite
        volume's face). The smaller of the two cells' coverages, used before, read a wide 45 degree track's DC
        resistance up to a third high (its edge cells are half covered while the face between them is not) and an
        empty slot along a face as copper. It is 0, no bar, where the copper of the two cells does not join within
        them (a slot through a cell leaves its faces whole)."""
        import shapely
        (j0, j1, i0, i1), cov, sub, at = shape
        p = self.pitch
        mine = self.lab[layer, j0:j1, i0:i1] == k
        off = (np.arange(self.FACE) + 0.5) / self.FACE - 0.5
        main = _main_piece(sub)
        for o in ("x", "y"):
            a, b = (np.s_[:, :-1], np.s_[:, 1:]) if o == "x" else (np.s_[:-1], np.s_[1:])
            sel = mine[a] & mine[b] & ((at[a] >= 0) | (at[b] >= 0)) & (cov[a] > 0) & (cov[b] > 0)
            jj, ii = np.nonzero(sel)
            if not len(jj):
                continue
            x, y = self.x0 + (i0 + ii) * p, self.y0 + (j0 + jj) * p      # the lower cell's corner
            if o == "x":
                px, py = np.broadcast_arrays((x + p)[:, None], (y + p / 2)[:, None] + off[None] * p)
            else:
                px, py = np.broadcast_arrays((x + p / 2)[:, None] + off[None] * p, (y + p)[:, None])
            hit = np.asarray(shapely.contains_xy(geom, px, py), float)
            ap = hit.mean(axis=1)
            mid = (hit @ off) / np.maximum(hit.sum(axis=1), 1.0)
            ap[~_joined(sub, main, at[a][jj, ii], at[b][jj, ii], o == "x")] = 0.0
            self._store_face(layer, o, j0 + jj, i0 + ii, ap, mid)

    def bars(self, layer, o):
        """(width mm, length scale), each (ny, nx - 1) for o = "x" or (ny - 1, nx) for "y": the copper joining each cell
        to its next one along o (0: none). The one definition of what conducts in plane, current and heat alike: a thin
        track's own width and path length (paint_line), else the aperture of the face the two cells share (paint), else
        (cells painted by mask) the smaller of their coverages. Two thin tracks of one net in neighbouring cells join
        only where their copper touches."""
        lab, cov = self.lab[layer], self.cov[layer]
        a, b = (np.s_[:, :-1], np.s_[:, 1:]) if o == "x" else (np.s_[:-1], np.s_[1:])
        same = (lab[a] >= 0) & (lab[a] == lab[b])
        cv = np.minimum(cov[a], cov[b])
        w = np.where(cv > 0, np.minimum(cv, 1.0), 1.0)
        f = self.face[o][layer][a]
        w = np.where(same, np.where(np.isnan(f), w, f), 0.0) * self.pitch
        apart = self._tracks_apart(layer, o, same)
        w[apart] = 0.0
        scale = np.ones(w.shape)
        thin = [(j, i) + v for (l, o_, j, i), v in self.thin.items() if l == layer and o_ == o]
        if thin:
            T = np.array(thin, float)
            j, i = T[:, 0].astype(np.int64), T[:, 1].astype(np.int64)
            use = same[j, i] & ~(f[j, i] * self.pitch >= T[:, 2])          # over wider copper of its net: that
            w[j[use], i[use]], scale[j[use], i[use]] = T[use, 2], T[use, 3]
        return w, scale

    def _tracks_apart(self, layer, o, same):
        """(j, i) of the neighbouring cells of one net along o that hold two thin tracks with a gap between them (the
        turns of a coil, a track folded back at less than a cell)."""
        import shapely
        dj, di = (0, 1) if o == "x" else (1, 0)
        at = {(j, i): v for (l, j, i), v in self.panel.items() if l == layer}
        pairs = [(j, i, v, at[(j + dj, i + di)]) for (j, i), v in at.items()
                 if (j + dj, i + di) in at and same[j, i] and at[(j + dj, i + di)][6] != v[6]]
        if not pairs:
            return np.zeros(0, np.int64), np.zeros(0, np.int64)
        a, b = np.array([p[2] for p in pairs]), np.array([p[3] for p in pairs])

        def line(s):
            h = s[:, 2:4] * s[:, 4:5] / 2
            return shapely.linestrings(np.stack([s[:, :2] - h, s[:, :2] + h], axis=1))
        gap = shapely.distance(line(a), line(b)) - (a[:, 5] + b[:, 5]) / 2
        ji = np.array([p[:2] for p in pairs])[gap > 1e-6]
        return ji[:, 0], ji[:, 1]

    def paint_line(self, layer, net, pts, width):
        """A track narrower than a few cells: a 4-connected chain of cells along its centre line, so it
        conducts at any pitch. Its bars carry the track's true width and length (Network applies them to
        R and to the self inductance), unless the cells were copper of the net already (a pour).
        A track of zero width is no copper (nothing is etched), so it paints nothing."""
        if not width or width <= 0:
            return
        k = self.net_id(net)
        lab = self.lab[layer]
        p = self.pitch
        carry, gap = None, 0.0               # the last cell of the net's chain, and the skipped length since
        chain = []                           # the chain's cells in order, with the track length at each (mm)
        lead, total = None, 0.0              # the chain's first cell and the skipped length before it; the length
        for (xa, ya), (xb, yb) in zip(pts[:-1], pts[1:]):
            seg = float(np.hypot(xb - xa, yb - ya))
            n = max(2, int(np.ceil(seg / (p / 4))) + 1)
            cells = []
            for t in np.linspace(0, 1, n):
                c = self.cell(xa + (xb - xa) * t, ya + (yb - ya) * t)
                if not cells or c != cells[-1]:
                    if cells and c[0] != cells[-1][0] and c[1] != cells[-1][1]:
                        # a diagonal step: go through the neighbour the line passes nearer
                        (j0, i0), (j1, i1) = cells[-1], c
                        cand = [(j0, i1), (j1, i0)]
                        cx = lambda q: (self.x0 + (q[1] + 0.5) * p, self.y0 + (q[0] + 0.5) * p)
                        dx, dy = xb - xa, yb - ya
                        dist = lambda q: abs((cx(q)[0] - xa) * dy - (cx(q)[1] - ya) * dx)
                        cells.append(min(cand, key=dist))
                    cells.append(c)
            # the strip of the segment each bar of the chain stands for (haslam.em.near)
            strips, panels = self._strips_of(cells, (xa, ya), (xb, yb), width)
            # each bar's share of the track's length: of the whole segment's bars, not only of those on the grid (a track
            # that left a cell window at once carried its whole length's resistance on the few bars inside)
            scale = seg / (max(len(cells) - 1, 1) * p)
            cells = [(j, i) for j, i in cells if 0 <= j < self.ny and 0 <= i < self.nx]
            if len(cells) < 2:
                for j, i in cells:
                    if self._free(layer, (j, i), k):
                        self.claim(layer, (j, i), k)
                        if carry is None:
                            lead = ((j, i), total)
                        carry, gap = (j, i), 0.0
                        if not chain or chain[-1][0] != (j, i):
                            chain.append(((j, i), total))
                total += seg
                if carry is not None and not (cells and carry == cells[-1]):
                    gap += seg
                continue
            pre = {c: lab[c] == k for c in cells}
            # a cell another net's copper owns is not taken (a fine-pitch neighbour shares the raster cell):
            # the chain skips it and the cells either side are joined by a bridge (bridge_gaps)
            mine = [self._free(layer, c, k) for c in cells]
            for q, c in enumerate(cells):
                if q > 0:
                    total += p * scale
                    if carry is not None:
                        gap += p * scale
                if not mine[q]:
                    continue
                if carry is None:
                    lead = (c, total)
                if carry is not None and carry != c and gap > p * scale * 1.5:
                    self.bridges.append((layer, net, carry, c, gap, width))
                carry, gap = c, 0.0
                if not chain or chain[-1][0] != c:
                    chain.append((c, total))
            for q, c in enumerate(cells):
                if mine[q]:
                    self.claim(layer, c, k)
            for q in range(len(cells) - 1):
                if not (mine[q] and mine[q + 1]):
                    continue
                (j0, i0), (j1, i1) = cells[q], cells[q + 1]
                if pre[(j0, i0)] and pre[(j1, i1)] and self.cov[layer][j0, i0] >= 0.999 and self.cov[layer][j1, i1] >= 0.999:
                    continue
                o = "x" if j0 == j1 else "y"
                key = (layer, o, min(j0, j1), min(i0, i1))
                if key not in self.thin or self.thin[key][0] < width:
                    self.thin[key] = (width, scale)
                    self.strip[key] = strips[key[1:]]
            for q, (j, i) in enumerate(cells):
                if mine[q]:
                    key = (layer, j, i)
                    if not pre[(j, i)] or (key in self.panel and self.panel[key][5] < width):
                        self.panel[key] = panels[(j, i)]
                    self.cov[layer][j, i] = 1.0
        # the track's ends as its chain reached them: a chain that starts or stops short of its end point (the
        # cells there are another net's) is joined to the copper at that point by bridge_gaps; a track with no
        # cell of its own joins its two end points
        if carry is None:
            self.ends.append((layer, net, tuple(pts[0]), None, tuple(pts[-1]), total, width))
            self.end_chains.append(None)
        else:
            self.ends.append((layer, net, tuple(pts[0]), lead[0], None, lead[1], width))
            self.ends.append((layer, net, tuple(pts[-1]), carry, None, gap, width))
            self.end_chains.append(([(c, t - chain[0][1]) for c, t in chain], tuple(pts[-1]), total))
            self.end_chains.append(([(c, chain[-1][1] - t) for c, t in reversed(chain)], tuple(pts[0]), total))

    def _free(self, layer, c, k):
        """May a thin track of net k run through cell c: empty, its own, or barely touched by another net's copper (a
        clearance that ends inside the cell)."""
        return self.lab[layer][c] < 0 or self.lab[layer][c] == k or self.cov[layer][c] < self.MIN_COV

    def _strips_of(self, cells, a, b, width):
        """{(o, j, i): strip} for the bars of a chain `cells` along the straight segment a-b (mm): each x bar takes an
        equal share of the segment for the segment's x-directed current, each y bar one for the y-directed current."""
        self.n_seg += 1
        dx, dy = b[0] - a[0], b[1] - a[1]
        seg = float(np.hypot(dx, dy))
        steps = [("x" if c0[0] == c1[0] else "y", min(c0[0], c1[0]), min(c0[1], c1[1]))
                 for c0, c1 in zip(cells[:-1], cells[1:])]
        out = {}
        for o, d in (("x", abs(dx)), ("y", abs(dy))):
            bars = [s for s in steps if s[0] == o]
            for q, key in enumerate(bars):
                t = (q + 0.5) / len(bars)
                # a nearly perpendicular segment has few bars of this direction, each for a long share: the share is
                # kept within the corrected neighbourhood, its moment (length x |cos|) unchanged
                ln = min(seg / len(bars), (NR.NEAR_CELLS + 1) * self.pitch)
                out[key] = (a[0] + t * dx, a[1] + t * dy, dx / seg, dy / seg, ln, width,
                            d / len(bars) / ln, self.n_seg)
        u, n = (dx / seg, dy / seg) if seg > 0 else (1.0, 0.0), len(cells)
        panels = {c: (a[0] + (q + 0.5) / n * dx, a[1] + (q + 0.5) / n * dy, *u, max(seg / n, width / 4), width, self.n_seg)
                  for q, c in enumerate(cells)}
        return out, panels

    RHO_CU_OHM_MM = MAT.RHO_CU_OHM_MM
    THIN_L_H_PER_MM = 1.0e-9          # a thin track's partial self inductance, about 1 nH/mm

    def bridge_gaps(self):
        """The thin tracks' skipped cells (paint_line) as lumped series parts: the track's resistance and an
        inductance of ~1 nH/mm over the skipped length, between its cells either side. Connectivity and
        R and L stay right; only those fractions of a millimetre lose their field coupling. Returns the count."""
        n = 0
        for b_, (l, net, ca, cb, length, width) in enumerate(self.bridges):
            k = self.net_id(net)
            if self.lab[l][ca] != k or self.lab[l][cb] != k:
                continue                      # overwritten since (a pad's centre cell): nothing to join
            ma = np.zeros((self.ny, self.nx), bool)
            mb = np.zeros((self.ny, self.nx), bool)
            ma[ca], mb[cb] = True, True
            ta = self.terminal(f"bridge:{b_}:a", l, net=net, mask=ma)
            tb = self.terminal(f"bridge:{b_}:b", l, net=net, mask=mb)
            R = self.RHO_CU_OHM_MM * length / (max(width, 1e-3) * self.layers[l].t)
            self.part(ta, tb, R=R, L=self.THIN_L_H_PER_MM * length, name=f"bridge:{net}")
            n += 1
        for l, net, ca, cb, length, width in self._end_bridges():
            ma = np.zeros((self.ny, self.nx), bool)
            mb = np.zeros((self.ny, self.nx), bool)
            ma[ca], mb[cb] = True, True
            ta = self.terminal(f"bridge:e{n}:a", l, net=net, mask=ma)
            tb = self.terminal(f"bridge:e{n}:b", l, net=net, mask=mb)
            R = self.RHO_CU_OHM_MM * length / (max(width, 1e-3) * self.layers[l].t)
            self.part(ta, tb, R=R, L=self.THIN_L_H_PER_MM * length, name=f"bridge:{net}")
            n += 1
        return n

    def _own_at(self, lab, k, P):
        """(distance mm, cell) of the cell of net k nearest to point P among the cell under P and its 8 neighbours, or
        None."""
        j, i = self.cell(*P)
        best = None
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                jj, ii = j + dj, i + di
                if 0 <= jj < self.ny and 0 <= ii < self.nx and lab[jj, ii] == k:
                    cx, cy = self.x0 + (ii + 0.5) * self.pitch, self.y0 + (jj + 0.5) * self.pitch
                    d = 0.0 if (dj, di) == (0, 0) else float(np.hypot(cx - P[0], cy - P[1]))
                    if best is None or d < best[0]:
                        best = (d, (jj, ii))
        return best

    def _end_bridges(self):
        """[(layer, net, cell a, cell b, length mm, width mm)]: thin tracks whose chains stop short of their end
        points (paint_line) joined at those points, to each other and to the net's copper under the point: per
        point (and the points a track without cells joins), every chain end that stopped short is bridged to the
        one that reached the point (or came nearest), over the length skipped on both sides."""
        import heapq
        groups = {}
        walk = {}               # (layer, chain-end cell) -> the chains ending there, from that end inward
        for e, ch in zip(self.ends, self.end_chains):
            groups.setdefault((e[0], e[1]), []).append(e)
            if e[3] is not None and ch:
                walk.setdefault((e[0], e[3]), []).append(ch)
        out = []
        p = self.pitch
        for (l, net), es in groups.items():
            if not any(e[3] is None or e[5] > 0 for e in es):
                continue                              # every chain reached its ends
            k = self.nets.index(net)
            lab = self.lab[l]
            key = lambda xy: (round(xy[0], 3), round(xy[1], 3))
            att, adj, width = {}, {}, {}
            for pt, cell, other, d, w in ((e[2], e[3], e[4], e[5], e[6]) for e in es):
                P = key(pt)
                width[P] = max(width.get(P, 0.0), w)
                if cell is not None:
                    # a chain's end cell that other copper took since it was painted (a pad's centre cell, painted
                    # after the thin tracks) is attached as is: _end_bridges walks that chain inward along the track's
                    # own copper to the first cell still the net's (dropping the cell here, as #200 did, can leave the
                    # net in two pieces: adafruit apds9999's SCL at 1 mm)
                    att.setdefault(P, []).append((d, cell))
                else:
                    Q = key(other)
                    adj.setdefault(P, []).append((Q, d))
                    adj.setdefault(Q, []).append((P, d))
                    width[Q] = max(width.get(Q, 0.0), w)
            # the net's copper under each point (a pad, a pour, another chain): the nearest own cell within one cell
            for P in set(att) | set(adj):
                best = self._own_at(lab, k, P)
                if best is not None:
                    att.setdefault(P, []).append(best)

            def inward(c, l=l, k=k, lab=lab):
                """(c, 0) if c is still the net's; else the first own cell along a chain ending at c and the track
                length to it (the nearest over the chains that end there). A chain other copper took entirely ends
                where its track does: the net's copper at the track's other end point (the rule for any point, within
                one cell of it), the whole track length away. (None, 0.0) if neither has copper of the net."""
                if lab[c] == k:
                    return c, 0.0
                best = None
                for cells, other, total in walk.get((l, c), ()):
                    q = next(((cc, t) for cc, t in cells if lab[cc] == k), None)
                    if q is None:
                        o = self._own_at(lab, k, other)
                        q = (o[1], total + o[0]) if o is not None else None
                    if q is not None and (best is None or q[1] < best[1]):
                        best = q
                return best if best is not None else (None, 0.0)
            seen = set()
            for P0 in list(att) + list(adj):
                if P0 in seen:
                    continue
                # the points joined through cell-less tracks, with their distance from P0
                dist, heap = {P0: 0.0}, [(0.0, P0)]
                while heap:
                    d, P = heapq.heappop(heap)
                    if d > dist.get(P, np.inf):
                        continue
                    for Q, w in adj.get(P, ()):
                        if d + w < dist.get(Q, np.inf):
                            dist[Q] = d + w
                            heapq.heappush(heap, (d + w, Q))
                seen |= set(dist)
                cand = [(d0 + dist[P], cell, P) for P in dist for d0, cell in att.get(P, ())]
                if len(cand) < 2:
                    continue
                cand.sort()
                d_hub, hub, _ = cand[0]
                done = {hub}
                for d, cell, P in cand[1:]:
                    if cell in done or abs(cell[0] - hub[0]) + abs(cell[1] - hub[1]) <= 1:
                        continue
                    done.add(cell)
                    # a chain's end cell that other copper took since it was painted (a pad's centre cell, painted
                    # after the thin tracks) is no longer this net's: a terminal there had no copper of the net under
                    # it and the whole mesh failed ("terminal bridge:eN:a: no copper under it"; obd-solar's 1 mm quote
                    # mesh). The bridge then ends where the track's own chain is still the net's, walking inward along
                    # the chain it was painted as, longer by the track length walked: the bridge stands for that track
                    # (its width, its length), so no radius is chosen. A chain with no own cell left is left out, as
                    # bridge_gaps' first loop leaves out its overwritten cells. The choice of bridges is the one made
                    # before, so a mesh that built is unchanged
                    a_, da = inward(hub)
                    b_, db = inward(cell)
                    if a_ is None or b_ is None or a_ == b_:
                        continue
                    length = max(d + d_hub + da + db, p)
                    out.append((l, net, a_, b_, length, width.get(P, 0.1)))
        return out

    def rect(self, layer, net, x0, y0, x1, y1):
        return self.paint(layer, net, cov=self.coverage(rect=(x0, y0, x1, y1)))

    def via(self, x, y, layers, net, drill=0.3, plating=PLATING):
        if not drill > 0:       # a barrel of no radius: its self inductance is NaN, and every solve with it
            raise ValueError(f"via at ({x}, {y}) on {net}: drill {drill} mm; a barrel needs a positive drill")
        self.vias.append(Via(x, y, list(layers), self.net_id(net), drill, plating))

    def via_landing(self, v):
        """[(layer, [(layer, j, i) cells])]: a via's own-net cells within its barrel (radius + p/2) on each layer it
        joins that has them (the cell under its centre when no cell centre is that close)."""
        p = self.pitch
        rr = v.drill / 2 + p / 2
        i0 = max(int(np.floor((v.x - rr - self.x0) / p)) - 1, 0)
        j0 = max(int(np.floor((v.y - rr - self.y0) / p)) - 1, 0)
        i1 = min(int(np.floor((v.x + rr - self.x0) / p)) + 2, self.nx)
        j1 = min(int(np.floor((v.y + rr - self.y0) / p)) + 2, self.ny)
        disk = np.zeros((max(j1 - j0, 0), max(i1 - i0, 0)), bool)
        if disk.size:
            X, Y = np.meshgrid(self.x0 + (np.arange(i0, i1) + 0.5) * p, self.y0 + (np.arange(j0, j1) + 0.5) * p)
            disk = (X - v.x) ** 2 + (Y - v.y) ** 2 <= rr * rr
        if not disk.any():
            j, i = self.cell(v.x, v.y)
            if not (0 <= j < self.ny and 0 <= i < self.nx):
                return []
            j0, i0, disk = j, i, np.ones((1, 1), bool)
        out = []
        for l in v.layers:
            jj, ii = np.nonzero(disk & (self.lab[l, j0:j0 + disk.shape[0], i0:i0 + disk.shape[1]] == v.net))
            if len(jj):
                out.append((l, [(l, int(j0 + j), int(i0 + i)) for j, i in zip(jj, ii)]))
        return out

    def cell(self, x, y):
        return (int(np.floor((y - self.y0) / self.pitch)), int(np.floor((x - self.x0) / self.pitch)))

    def terminal(self, name, layer, geom=None, net=None, xy=None, mask=None):
        """An equipotential terminal: the cells of `net` (any if None) under geom (or the one cell at
        xy, or mask) on `layer` (index, or a list of indices for a through-hole pad)."""
        cells = []
        for l in (layer if isinstance(layer, (list, tuple)) else [layer]):
            if xy is None and mask is None:
                m = self.cells_under(l, geom, net)
            else:
                if xy is not None:
                    j, i = self.cell(*xy)
                    mask = np.zeros((self.ny, self.nx), bool)
                    if 0 <= j < self.ny and 0 <= i < self.nx:
                        mask[j, i] = True
                lab = self.lab[l]
                m = mask & ((lab >= 0) if net is None else (lab == self.net_id(net)))
            cells += [(l, int(j), int(i)) for j, i in zip(*np.nonzero(m))]
        if not cells:
            raise ValueError(f"terminal {name}: no copper under it")
        labs = {int(self.lab[c]) for c in cells}
        if len(labs) > 1:
            # a terminal is one node: contracting two nets' cells would short them
            raise ValueError(f"terminal {name}: its cells hold copper of nets {sorted(self.nets[k] for k in labs)}")
        self.terminals.setdefault(name, []).extend(cells)
        return name

    def cells_under(self, layer, geom, net=None):
        """(ny, nx) bool: the cells of `net` (any copper if None) on `layer` whose centres lie in geom; where no
        centre does (a pad no wider than a cell, between two rows of centres), the cells it covers most."""
        lab = self.lab[layer]
        if net is not None and net not in self.nets:
            return np.zeros(lab.shape, bool)
        own = (lab >= 0) if net is None else (lab == self.nets.index(net))
        m = self.cells_in(geom) & own
        if not m.any():
            cov = self.coverage(geom) * own
            if cov.max() > 0:
                m = cov >= min(self.MIN_COV, cov.max())
        return m

    def internal_node(self, name):
        """A node inside a part (an IC's die node): lumped parts connect it to the copper; it has none."""
        if name in self.terminals:
            raise ValueError(f"internal node {name}: already a copper terminal")
        if name not in self.internal:
            self.internal.append(name)
        return name

    def part(self, a, b, R=0.0, L=0.0, C=None, name="", zf=None):
        """A lumped part between terminals a and b; R = L = 0 with no C (and no zf) is an ideal short."""
        self.lumped.append(Lumped(a, b, R, L, C, name, zf))

    def port(self, name, plus, minus):
        self.ports.append((name, plus, minus))

    def copper_components(self, groups=()):
        """(L, ny, nx) int array: the connected piece of copper each cell belongs to (-1: no copper), through what
        the conductor network joins: same-net neighbours on a layer (bars), via and through-hole barrels (their
        landings), terminals (contracted), the raster's bridges (lumped parts named 'bridge:'), and `groups`, extra
        lists of (layer, j, i) cells taken as one node each (pads not yet made terminals). No other lumped part
        counts: this is the copper alone. Cells of two nets never share a piece (a bar joins one net's cells)."""
        import scipy.sparse as sp
        from scipy.sparse.csgraph import connected_components
        L, ny, nx = self.lab.shape
        idx = np.arange(L * ny * nx).reshape(L, ny, nx)
        rows, cols = [], []
        for l in range(L):
            for o in ("x", "y"):
                a, b = (np.s_[l, :, :-1], np.s_[l, :, 1:]) if o == "x" else (np.s_[l, :-1], np.s_[l, 1:])
                j = self.bars(l, o)[0] > 0
                rows.append(idx[a][j])
                cols.append(idx[b][j])

        def chain(cells):
            if len(cells) > 1:
                k = np.array([idx[c] for c in cells])
                rows.append(k[:-1])
                cols.append(k[1:])
        for v in self.vias:                       # a barrel joins its landings on every layer
            chain([c for _, cs in self.via_landing(v) for c in cs])
        for cells in self.terminals.values():
            chain(cells)
        for g in groups:
            chain(list(g))
        for q in self.lumped:
            if q.name.startswith("bridge:") and q.a in self.terminals and q.b in self.terminals:
                chain([self.terminals[q.a][0], self.terminals[q.b][0]])
        r, c = np.concatenate(rows), np.concatenate(cols)
        n = L * ny * nx
        g = sp.coo_matrix((np.ones(len(r), np.int8), (r, c)), shape=(n, n))
        _, comp = connected_components(g, directed=False)
        comp = comp.reshape(L, ny, nx)
        return np.where(self.lab >= 0, comp, -1)

    def thin_cells(self, layer):
        """(ny, nx) bool: copper cells of `layer` in features of their own net narrower than 3 cells (the cells a
        3 x 3 morphological opening of the net's copper removes; a thin track beside another net's pour counts)."""
        lab = self.lab[layer]
        ny, nx = lab.shape
        pad = np.full((ny + 2, nx + 2), -2, lab.dtype)
        pad[1:-1, 1:-1] = lab
        sh = [(dj, di) for dj in (-1, 0, 1) for di in (-1, 0, 1)]
        # interior: the whole 3 x 3 window holds the cell's own net
        inner = lab >= 0
        for dj, di in sh:
            inner &= pad[1 + dj:1 + dj + ny, 1 + di:1 + di + nx] == lab
        il = np.full((ny + 2, nx + 2), -3, lab.dtype)
        il[1:-1, 1:-1] = np.where(inner, lab, -3)
        # kept by the opening: some interior cell of the same net within the 3 x 3 window
        kept = np.zeros((ny, nx), bool)
        for dj, di in sh:
            kept |= il[1 + dj:1 + dj + ny, 1 + di:1 + di + nx] == lab
        return (lab >= 0) & ~kept

    def resolution(self, nets=None):
        """{net: (cells in features narrower than 3 cells, copper cells)} over every layer, for `nets` (default
        all)."""
        ids = None if nets is None else {self.nets.index(n) for n in nets if n in self.nets}
        out = {}
        for l in range(len(self.layers)):
            lab = self.lab[l]
            thin = self.thin_cells(l)
            ks, n_all = np.unique(lab[lab >= 0], return_counts=True)
            n_thin = np.bincount(lab[thin], minlength=int(ks.max()) + 1 if len(ks) else 0)
            for k, n in zip(ks, n_all):
                if ids is not None and int(k) not in ids:
                    continue
                t, a = out.get(self.nets[k], (0, 0))
                out[self.nets[k]] = (t + int(n_thin[k]), a + int(n))
        return out

    def check(self):
        """Resolution warnings: copper features narrower than 3 cells (per net) on any layer. Their R, self
        inductance and near coupling are those of the track as drawn (paint_line, haslam.em.near); the crowding of
        the current at their edges and the return current under them are resolved only to a cell."""
        out = []
        for l, lay in enumerate(self.layers):
            occ = self.lab[l] >= 0
            if not occ.any():
                continue
            frac = self.thin_cells(l).sum() / occ.sum()
            if frac > 0.02:
                out.append(f"{lay.name}: {frac:.0%} of copper cells are in features narrower than 3 cells "
                           f"({3 * self.pitch:g} mm); refine the pitch for them")
        return out


class Network:
    """The branch network of a mesh: nodes, filaments, via segments, lumped parts."""

    def __init__(self, m: Mesh):
        import scipy.sparse as sp
        self.m = m
        L, ny, nx = m.lab.shape
        p = m.pitch * MM
        # cell nodes, contracted by terminals and via landings
        occ = m.lab >= 0
        cid = -np.ones(m.lab.shape, np.int64)
        cid[occ] = np.arange(int(occ.sum()))
        n = int(occ.sum())
        parent = np.arange(n)

        def find(a):
            r = a
            while parent[r] != r:
                r = parent[r]
            while parent[a] != r:
                parent[a], a = r, parent[a]
            return r

        def union(cells):
            ids = [cid[c] for c in cells]
            r = find(ids[0])
            for q in ids[1:]:
                parent[find(q)] = r
            return r
        for name, cells in m.terminals.items():
            union(cells)
        shorts = [q for q in m.lumped if q.short]
        for q in shorts:
            union([m.terminals[q.a][0], m.terminals[q.b][0]])
        # via landings: the via's own-net cells within the barrel (radius + p/2) on each layer
        self.via_nodes = []
        for v in m.vias:
            land = []
            for l, cs in m.via_landing(v):
                union(cs)
                land.append((l, cs[0]))
            self.via_nodes.append(land)
        roots = np.array([find(a) for a in range(n)], np.int64)
        uniq, node_of = np.unique(roots, return_inverse=True)
        self.n_nodes = len(uniq)
        node = -np.ones(m.lab.shape, np.int64)
        node[occ] = node_of
        self.node = node
        self.term_node = {name: int(node[cells[0]]) for name, cells in m.terminals.items()}
        for k, name in enumerate(m.internal):                  # parts' internal nodes follow the copper's
            self.term_node[name] = self.n_nodes + k
        self.n_nodes += len(m.internal)

        # sublayers
        subs, sub_of = [], []
        for l, lay in enumerate(m.layers):
            sub_of.append(list(range(len(subs), len(subs) + lay.nsub)))
            subs += lay.subs()
        self.subs = subs
        self.sub_of = sub_of
        self.layer_of_sub = np.zeros(len(subs), np.int64)
        for l, ss in enumerate(sub_of):
            self.layer_of_sub[ss] = l

        # bars -> filaments, per orientation: arrays (s, j, i, a, b, R), and the bar (a layer's stack) each belongs to
        self.fil = {}
        n_bar = 0
        near = []                  # per orientation: the bars' inductance corrections (haslam.em.near)
        tm = [(lay.z * MM, lay.t * MM) for lay in m.layers]
        for o, (dj, di) in (("x", (0, 1)), ("y", (1, 0))):
            S, J, I, A, B, R, BAR = [], [], [], [], [], [], []
            cells, shape, seg, narrow = [], [], [], []
            thin = {}
            for (l, o_, j, i), st in m.strip.items():
                if o_ == o:
                    thin.setdefault(l, []).append((j, i) + m.thin[(l, o_, j, i)] + st)
            for l, lay in enumerate(m.layers):
                bw, bs = m.bars(l, o)
                jj, ii = np.nonzero(bw > 0)
                na = node[l, jj, ii]
                nb = node[l, jj + dj, ii + di]
                keep = na != nb                       # inside one terminal: shorted
                jj, ii, na, nb = jj[keep], ii[keep], na[keep], nb[keep]
                width, lscale = bw[jj, ii], bs[jj, ii]
                wfac = m.pitch / width
                edge_w = np.where(width < 0.999 * m.pitch, width, np.nan)
                # what each bar stands for in the near field: its cell-wide self, or a thin track's strip
                sh = np.zeros((len(jj), 7))
                sh[:, 0] = m.x0 + (ii + 0.5 + di / 2) * m.pitch
                sh[:, 1] = m.y0 + (jj + 0.5 + dj / 2) * m.pitch
                sh[:, 2], sh[:, 3], sh[:, 4], sh[:, 5], sh[:, 6] = di, dj, m.pitch, m.pitch, 1.0
                sg = np.full(len(jj), -1, np.int64)
                part = np.isfinite(edge_w)            # an edge bar: the copper of its face, where it is
                at_ = m.face_at[o][l, jj, ii] * m.pitch
                sh[:, 0] += np.where(part, di == 0, 0) * at_
                sh[:, 1] += np.where(part, dj == 0, 0) * at_
                sh[part, 5] = edge_w[part]
                if l in thin:
                    at = np.full((ny, nx), -1, np.int64)
                    at[jj, ii] = np.arange(len(jj))
                    T = np.array(thin[l], float)
                    q = at[T[:, 0].astype(np.int64), T[:, 1].astype(np.int64)]
                    ok = (q >= 0) & (width[q] == T[:, 2])          # not over wider copper of its net (bars)
                    T, q = T[ok], q[ok]
                    part[q] = True
                    sh[q], sg[q] = T[:, 4:11], T[:, 11].astype(np.int64)
                cells.append(np.c_[np.full(len(jj), l), jj, ii])
                shape.append(sh), seg.append(sg), narrow.append(part)
                for s in sub_of[l]:
                    ts = subs[s][1]
                    S.append(np.full(len(jj), s))
                    J.append(jj), I.append(ii), A.append(na), B.append(nb)
                    R.append(wfac * lscale / (m.sigma * ts))     # p / (sigma w t), times the path's length scale
                    BAR.append(n_bar + np.arange(len(jj)))
                n_bar += len(jj)
            cat = (lambda xs, dt: np.concatenate(xs).astype(dt) if xs else np.zeros(0, dt))
            self.fil[o] = dict(s=cat(S, np.int64), j=cat(J, np.int64), i=cat(I, np.int64),
                               a=cat(A, np.int64), b=cat(B, np.int64), R=cat(R, float), bar=cat(BAR, np.int64))
            sh = np.concatenate(shape)
            sh[:, [0, 1, 4, 5]] *= MM
            near.append(NR.inductance(p, tm, m.lab.shape, np.concatenate(cells), sh, np.concatenate(seg),
                                      np.concatenate(narrow), o == "x"))
        near = sp.block_diag(near, format="csr")
        near.eliminate_zeros()
        own = near.diagonal()
        for f in self.fil.values():
            f["Lc"] = own[f["bar"]]
        # via segments between consecutive landings
        vs = []
        for v, land in zip(m.vias, self.via_nodes):
            for (la, ca), (lb, cb) in zip(land[:-1], land[1:]):
                za = (m.layers[la].z + m.layers[la].t / 2) * MM
                zb = (m.layers[lb].z + m.layers[lb].t / 2) * MM
                na, nb = int(node[ca]), int(node[cb])
                if na == nb:
                    continue
                if za > zb:           # every via branch runs +z (a below b): the mutuals between via segments
                    na, nb = nb, na   # and their magnetic moments (reduce) take that direction, whatever the landing order
                h = abs(za - zb)
                r = v.drill / 2 * MM
                R = h / (m.sigma * MAT.barrel_area_mm2(v.drill, v.plating / MM) * MM * MM)   # pi (d + t) t
                vs.append((na, nb, v.x * MM, v.y * MM, min(za, zb), max(za, zb), r, R))
        self.vseg = np.array(vs, float).reshape(-1, 8)
        self.lump = [(self.term_node[q.a], self.term_node[q.b], q) for q in m.lumped
                     if not q.short and self.term_node[q.a] != self.term_node[q.b]]

        nf = {o: len(f["a"]) for o, f in self.fil.items()}
        self.off = {"x": 0, "y": nf["x"], "v": nf["x"] + nf["y"], "l": nf["x"] + nf["y"] + len(self.vseg)}
        self.n_br = self.off["l"] + len(self.lump)
        a = np.concatenate([self.fil["x"]["a"], self.fil["y"]["a"], self.vseg[:, 0].astype(np.int64),
                            np.array([q[0] for q in self.lump], np.int64)])
        b = np.concatenate([self.fil["x"]["b"], self.fil["y"]["b"], self.vseg[:, 1].astype(np.int64),
                            np.array([q[1] for q in self.lump], np.int64)])
        self.br_a, self.br_b = a, b
        self.R = np.concatenate([self.fil["x"]["R"], self.fil["y"]["R"], self.vseg[:, 7] if len(self.vseg) else [],
                                 np.zeros(len(self.lump))])
        # the bars' inductance corrections: a filament's own on the diagonal (Lc), the rest (its stack's other
        # filaments, the bars near a thin track) in Lc_off
        self.Lc = np.concatenate([self.fil["x"]["Lc"], self.fil["y"]["Lc"], np.zeros(len(self.vseg) + len(self.lump))])
        bar = np.concatenate([self.fil["x"]["bar"], self.fil["y"]["bar"],
                              np.full(len(self.vseg) + len(self.lump), -1, np.int64)])
        self.Lc_off = NR.Stack(near, bar, self.Lc) if near.nnz else None
        self._components()

    def Lc_apply(self, I):
        """The narrow bars' inductance correction times branch currents I ((n_br,) or (n_br, P))."""
        out = (self.Lc * I.T).T
        if self.Lc_off is not None:
            out = out + self.Lc_off @ I
        return out

    def _components(self):
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        n = self.n_nodes
        g = coo_matrix((np.ones(len(self.br_a)), (self.br_a, self.br_b)), shape=(n, n))
        self.ncomp, self.comp = connected_components(g, directed=False)

    def stats(self):
        return dict(nodes=self.n_nodes, x_fil=len(self.fil["x"]["a"]), y_fil=len(self.fil["y"]["a"]),
                    via_segs=len(self.vseg), lumped=len(self.lump), sublayers=len(self.subs),
                    components=int(self.ncomp))
