# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What an antenna's feed line and its surroundings cost, in dB of radiated power.

Feed line: the width of a 50 ohm line over the board's own reference copper (`z0`: Hammerstad-Jensen microstrip, or
conductor-backed coplanar waveguide where a ground pour runs beside it: Ghione and Naldi's conformal map), and the
mismatch of a line of another impedance between 50 ohm ends (`mismatch_db`). Ordinary radio and coax ports are 50 ohm;
that is assumed unless a part states otherwise.

Surroundings (`space_loss_db`): an antenna radiates against the losses of the board next to it. The Chu limit gives the
radiation Q of an antenna confined to a radius a, Q = 1/(ka)^3 + 1/(ka) (McLean 1996; docs/topics/physics/rf-geometry.md
section 8). Board copper inside the reactive near field (radius 1/k = lambda / 2 pi) takes that room from it, so a is
the radius of the disc with the area the copper leaves free there, and the efficiency is 1 / (1 + Q_rad / Q_loss) with
Q_loss = 1 / tan(delta) of FR-4, the reactive energy taken as stored in the board (the worst case). It is an estimate
to rank positions with, not a simulation: it says that an antenna at the edge of the board has half its near field
free, and one in the middle only what is cleared for it.
"""
from __future__ import annotations

import math

import numpy as np

from .kernels import C0, eps_eff_hj, z0_air_hj

Z_PORT = 50.0            # ohm: radio and coax ports (assumed)
TAN_D = 0.02             # FR-4 loss tangent at 1-3 GHz (laminate datasheets, 0.015-0.025; assumed)
F_BAND = {"gnss": 1.575e9, "cellular": 0.9e9, "subghz": 0.915e9, "wifi_bt": 2.45e9}     # haslam.circuit.roles.radio_kind


def _ratio(k):
    """K(k) / K(k') of the complete elliptic integrals, by the arithmetic-geometric mean."""
    def agm(a, b):
        while abs(a - b) > 1e-12 * a:
            a, b = (a + b) / 2.0, math.sqrt(a * b)
        return a
    k = min(max(k, 1e-9), 1.0 - 1e-12)
    kp = math.sqrt(1.0 - k * k)
    return agm(1.0, k) / agm(1.0, kp)


def z0(w, h, er, gap=None):
    """(Z0 ohm, eps_eff) of an outer-layer line of width w at height h over its plane; gap: the distance to a ground
    pour on both sides of it (None: no copper beside it)."""
    ee = eps_eff_hj(w, h, er)
    ms = z0_air_hj(w, h) / math.sqrt(ee)
    if gap is None:
        return ms, ee
    k = w / (w + 2.0 * gap)
    k3 = math.tanh(math.pi * w / (4.0 * h)) / math.tanh(math.pi * (w + 2.0 * gap) / (4.0 * h))
    a, b = _ratio(k), _ratio(k3)
    ec = (a + er * b) / (a + b)
    zc = 60.0 * math.pi / math.sqrt(ec) / (a + b)
    return (zc, ec) if zc < ms else (ms, ee)          # far copper changes nothing: never above the microstrip


def width_for(z, h, er, gap=None):
    """The width (mm) of a line of impedance z."""
    lo, hi = 0.01, 20.0
    for _ in range(50):
        w = math.sqrt(lo * hi)
        if z0(w, h, er, gap)[0] > z:
            lo = w
        else:
            hi = w
    return math.sqrt(lo * hi)


def mismatch_db(z, length, f_hz, ee, z_port=Z_PORT):
    """Power a line of impedance z and this length between two z_port ends reflects, as a loss in dB. It peaks at a
    quarter wave and is held there beyond: a layout cannot count on a half-wave line's return to match."""
    th = min(2.0 * math.pi * f_hz * 1e-9 * math.sqrt(ee) / C0 * length, math.pi / 2.0)
    r = (z / z_port - z_port / z) / 2.0 * math.sin(th)
    return 10.0 * math.log10(1.0 + r * r)             # |S21|^2 = 1 / (1 + r^2) of a lossless line section


def outer_reference(board, layer):
    """(h mm, er) from an outer copper layer to the next copper layer."""
    st = board.stackup
    i = 0 if layer == st.copper[0] else len(st.gaps) - 1
    return float(st.gaps[i]), float(st.er[i])


def feed_widths(board, brief, ground=None):
    """{net: {outer layer: mm}}: the width of a 50 ohm line for each net of an antenna's feed (the brief's `antenna`
    structures whose feed reaches the radio), at most the narrowest land the feed solders to (copper past the lands is
    a stub, not a line). On a two-layer board the ground pour runs beside the line at the ground's clearance."""
    st = board.stackup
    if st is None or len(st.copper) < 2:
        return {}
    grounds = {n for n, r in (brief.get("nets") or {}).items() if (r or {}).get("role") == "ground"}
    rails = {n for n, r in (brief.get("nets") or {}).items() if (r or {}).get("role") == "rail"}
    by = {fp.uuid: fp for fp in board.footprints}
    gap = None
    if len(st.copper) == 2:
        gap = max([float(getattr(board.rules, "clearance_min", 0.0) or 0.0)]
                  + [_clearance(board, g) for g in grounds]) or None
    out = {}
    for s in brief.get("structures") or []:
        if s.get("kind") != "antenna" or s.get("integrated") or not s.get("reaches"):
            continue
        lands = {}
        for u, num in s.get("feed") or []:
            for p in by[u].pads if u in by else ():
                if str(p.number) == str(num) and p.net and p.net not in grounds and p.net not in rails:
                    lands.setdefault(p.net, []).append(min(p.size))
        for net, ws in lands.items():
            for layer in (st.copper[0], st.copper[-1]):
                h, er = outer_reference(board, layer)
                out.setdefault(net, {})[layer] = round(min([width_for(Z_PORT, h, er, gap)] + ws), 3)
    return out


def _clearance(board, net):
    from haslam.board.kicad_file import netclass_of
    try:
        nc = netclass_of(board.rules, net)
        nc = board.rules.netclasses.get(nc) if isinstance(nc, str) else nc
        return float(getattr(nc, "clearance", 0.0) or 0.0)
    except Exception:       # noqa: BLE001 - no rules: no pour gap known
        return 0.0


def space_loss_db(free_mm2, f_hz):
    """Loss of an antenna whose near field keeps `free_mm2` clear of board copper (module docstring)."""
    ka = max(2.0 * math.pi * f_hz * 1e-9 / C0 * math.sqrt(max(free_mm2, 0.0) / math.pi), 0.05)
    q = 1.0 / ka ** 3 + 1.0 / ka
    return 10.0 * math.log10(1.0 + q * TAN_D)


class AntennaSpace:
    """The near field of one antenna sampled at equal-area points in its part's library frame; `loss_db` prices the
    part's pose on the board (outline: shapely region of the board, copper everywhere but in the antenna's section)."""
    N = 400
    STEP = 0.5           # mm: raster of the board

    def __init__(self, section, outline, f_hz):
        import shapely
        self.f = f_hz
        R = C0 / (2.0 * math.pi * f_hz * 1e-9)
        self.area = math.pi * R * R
        k = np.arange(self.N) + 0.5
        r, a = R * np.sqrt(k / self.N), k * math.pi * (3.0 - math.sqrt(5.0))
        c = section.centroid
        x, y = c.x + r * np.cos(a), c.y + r * np.sin(a)
        outside = ~shapely.contains_xy(section, x, y)          # the section itself is kept clear of copper
        self.x, self.y = x[outside], y[outside]
        x0, y0, x1, y1 = outline.bounds
        self.x0, self.y0 = x0, y0
        nx, ny = int((x1 - x0) / self.STEP) + 1, int((y1 - y0) / self.STEP) + 1
        gx, gy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * self.STEP, y0 + (np.arange(ny) + 0.5) * self.STEP)
        self.mask = np.zeros((ny + 2, nx + 2), bool)           # one empty cell all round: off the board
        self.mask[1:-1, 1:-1] = shapely.contains_xy(outline, gx, gy)

    def free_mm2(self, X, Y, C, S, G):
        ly = self.y * G
        i = np.floor((X + self.x * C + ly * S - self.x0) / self.STEP).astype(np.int64) + 1
        j = np.floor((Y - self.x * S + ly * C - self.y0) / self.STEP).astype(np.int64) + 1
        ny, nx = self.mask.shape
        on = self.mask[np.clip(j, 0, ny - 1), np.clip(i, 0, nx - 1)]
        return self.area * (1.0 - np.count_nonzero(on) / self.N)

    def loss_db(self, X, Y, C, S, G):
        return space_loss_db(self.free_mm2(X, Y, C, S, G), self.f)
