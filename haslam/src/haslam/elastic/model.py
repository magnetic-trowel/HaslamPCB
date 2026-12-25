# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared types of haslam.elastic. The contract between its modules: change it only through its owner (loop).

Frames. A body's local frame is its anchor's footprint library frame seen from the top (front) side. Board
coordinates of a local point p for pose (x, y, theta, side): mirror p's y when side == 'B' (the convention of
haslam.board.transform.to_board), rotate by theta degrees
(KiCad sense: positive theta is counter-clockwise on screen, y down; use `Body.to_board`), translate by (x, y).
A flipped body also swaps its layers front to back (`Design.flip_layer`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon

ALL = "*"   # layer wildcard: every copper layer (through-hole pads, through vias)


@dataclass
class PadShape:
    """One copper land of a body, in the body's local frame (front side up)."""
    ref: str                 # footprint reference the pad belongs to
    number: str              # pad number ('' for module copper that is not a pad)
    net: str                 # '' = no net (still an obstacle)
    shape: Polygon           # copper outline, local frame
    layers: tuple            # layer names with the body on the front, or (ALL,) for a through-hole pad
    drill: float = 0.0       # hole diameter, 0 without a hole (a hole without copper has an empty net and blocks ALL)
    port: str = ""           # a module's port (where an external net leaves its copper): its role, e.g. 'vin'; not a
                             # footprint pad (ref is the module's name), never written; '' for a real pad
    clearance: float = 0.0   # the pad's own clearance (its override, else its footprint's), mm; 0 = none

    @property
    def through(self):
        return ALL in self.layers


@dataclass
class Copper:
    """Fixed copper inside a module (tracks as polygons, pours, vias), local frame. An obstacle to every other net;
    for its own net it is connected metal: a band of that net may end on it (it is a port of the module)."""
    net: str
    shape: Polygon
    layers: tuple            # layer names (front side up) or (ALL,) for a via
    priority: int | None = None   # a stage's zone: its fill priority among the module's zones (holes kept when
                                  # written); None: plain module copper, written as before
    track: bool = False           # a module's track (a stage's escape, haslam.elastic.escape): written as the
                                  # body's `module_tracks`, not as a zone


@dataclass
class Body:
    """A rigid body: one part, or a module of several parts with their internal copper."""
    name: str                # the part's reference, or the module's name
    refs: tuple              # footprint references it carries (one for a plain part)
    pads: list               # [PadShape], local frame
    outline: Polygon         # keep-clear outline for other bodies on the same side (courtyard, else body), local
    x: float = 0.0
    y: float = 0.0
    theta: float = 0.0       # degrees, any value
    side: str = "F"          # 'F' | 'B'
    fixed: bool = False      # locked parts, connectors pinned to an edge, mounting holes: never moved
    can_flip: bool = False   # may change side (v0: False everywhere)
    copper: list = field(default_factory=list)       # [Copper], modules only
    part_poses: dict = field(default_factory=dict)   # ref -> (lx, ly, lrot, lside) of each footprint in the local
                                                     # frame; a plain part: {ref: (0, 0, 0, 'F')}
    angles: tuple | None = None   # allowed theta values, None = free rotation
    both_sides: bool = False      # True when the body blocks placement on both sides (through-hole parts)
    keepouts: list = field(default_factory=list)     # [(Polygon, layers, kinds)] rule areas its footprints own, local
                                                     # frame, layers as PadShape's: they move with the body

    def to_board(self, pts):
        """Local (n, 2) points -> board coordinates at the current pose."""
        p = np.asarray(pts, float).reshape(-1, 2).copy()
        if self.side == "B":
            p[:, 1] = -p[:, 1]
        t = math.radians(self.theta)
        c, s = math.cos(t), math.sin(t)
        # KiCad: positive angle turns counter-clockwise on screen with y down
        out = np.empty_like(p)
        out[:, 0] = c * p[:, 0] + s * p[:, 1] + self.x
        out[:, 1] = -s * p[:, 0] + c * p[:, 1] + self.y
        return out

    def place(self, geom):
        """A local shapely geometry -> board coordinates at the current pose."""
        g = affinity.scale(geom, xfact=1, yfact=-1, origin=(0, 0)) if self.side == "B" else geom
        t = math.radians(self.theta)
        c, s = math.cos(t), math.sin(t)
        return affinity.affine_transform(g, [c, s, -s, c, self.x, self.y])

    def part_pose(self, ref):
        """Board pose (x, y, rot degrees, side) of footprint `ref` at the body's current pose."""
        lx, ly, lrot, lside = self.part_poses[ref]
        (bx, by), = self.to_board([(lx, ly)])
        if self.side == "F":
            return float(bx), float(by), (self.theta + lrot) % 360.0, lside
        return float(bx), float(by), (self.theta - lrot) % 360.0, "B" if lside == "F" else "F"


@dataclass
class NetSpec:
    name: str
    width: float             # track width this net asks for, mm (current-sized where a current is known)
    clearance: float         # to other nets, mm
    neck: float              # narrowest width allowed for the last stretch into a pad, mm (<= width)
    tension: float = 1.0     # weight of length: > 1 keep short (hot loops, decoupling, crystals), 1 normal,
                             # ~0 length does not matter
    target_len: float | None = None   # matched-length nets: wanted routed length, mm (None = as short as priced)
    plane: bool = False      # served by a pour (ground, rails with a zone): pads join the pour by a stub and via;
                             # not planned as bands
    pins: list = field(default_factory=list)   # [(body index, pad index)]
    current: float = 0.0     # A, 0 = unknown
    via_size: float = 0.6
    via_drill: float = 0.3
    via_min: tuple | None = None   # (diameter, drill) of the smallest via the board's rules allow (route.legal_via)
    power_limits: dict | None = None
    copper_mm: float = 0.035
    seed_width: float = 0.
    marginal_cost: float = 0.  # policy cost of an extra mm at target width, a planning tie-break
    reserve_mm: float = 0.0  # placement demand only, never a routing minimum


@dataclass
class Design:
    bodies: list                 # [Body]
    nets: dict                   # name -> NetSpec
    outline: Polygon             # board outline (holes = cut-outs)
    layers: list                 # copper layer names, top to bottom, e.g. ['F.Cu', 'B.Cu']
    plane_layers: dict = field(default_factory=dict)   # layer -> net of the pour that owns it
    plane_cost: float = 4.0      # length multiplier for a signal band on a plane layer (it cuts the pour)
    edge_clearance: float = 0.3  # copper to board edge
    min_clearance: float = 0.15
    min_width: float = 0.15
    keepouts: list = field(default_factory=list)   # [(Polygon, layers tuple, kinds)] of the board and of fixed parts;
                                                   # kinds: 'tracks', 'vias', 'pads', 'footprints', 'pours' (kept out).
                                                   # Readers take `rule_areas`, which adds the movable bodies' own
    board_copper: list = field(default_factory=list)   # [(Polygon, net, layer)] copper graphics drawn on the board
    max_error: float = 0.005     # KiCad's arc approximation error: courtyards are taken in by it, gaps short by less pass
    courtyard_shrink: float = 0.0   # further take-in per courtyard where the project waives their overlap (haslam.place)
    source: str = ""             # path of the unplaced board it came from
    uuids: dict = field(default_factory=dict)      # ref -> footprint uuid in `source`

    def flip_layer(self, name):
        """The layer a front-side layer becomes when its body is on the back."""
        i = self.layers.index(name)
        return self.layers[len(self.layers) - 1 - i]

    def pad_layers(self, body, pad):
        """Board layers a pad (or Copper) of `body` occupies at the body's current side."""
        if ALL in pad.layers:
            return tuple(self.layers)
        return tuple(self.flip_layer(n) for n in pad.layers) if body.side == "B" else tuple(pad.layers)


    def copper_on(self, layer):
        """Every fixed piece of copper on `layer` at the bodies' current poses: [(board polygon, net, body index,
        pad index or -1 for module copper)]. Pads, module copper and the board's copper graphics (body -1, a wall
        that does not move); no bands, no planned vias."""
        out = []
        for bi, b in enumerate(self.bodies):
            for pi, p in enumerate(b.pads):
                if layer in self.pad_layers(b, p):
                    out.append((b.place(p.shape), p.net, bi, pi))
            for c in b.copper:
                if layer in self.pad_layers(b, c):
                    out.append((b.place(c.shape), c.net, bi, -1))
        out += [(g, net, -1, -1) for g, net, ly in self.board_copper if ly == layer]
        return out

    def local_clearance(self, body_index, pad_index):
        """The clearance a piece of `copper_on` asks for itself (a pad's override), 0 when it has none."""
        if body_index < 0 or pad_index < 0:
            return 0.0
        return self.bodies[body_index].pads[pad_index].clearance

    def body_keepouts(self, body_index):
        """The rule areas body `body_index` carries, at its current pose: [(board polygon, layers, kinds)]."""
        b = self.bodies[body_index]
        return [(b.place(g), tuple(self.layers) if ALL in lays else
                 tuple(self.flip_layer(n) for n in lays) if b.side == "B" else tuple(lays), kinds)
                for g, lays, kinds in b.keepouts]

    def rule_areas(self):
        """Every rule area at the current poses: [(board polygon, layers, kinds, owner)], owner the body that
        carries it, -1 for one that does not move."""
        out = [(g, lays, kinds, -1) for g, lays, kinds in self.keepouts]
        for bi, b in enumerate(self.bodies):
            if b.keepouts:
                out += [(*k, bi) for k in self.body_keepouts(bi)]
        return out

    def pad_point(self, body_index, pad_index):
        """Board position of a pad's centre."""
        b = self.bodies[body_index]
        c = b.pads[pad_index].shape.centroid
        (x, y), = b.to_board([(c.x, c.y)])
        return float(x), float(y)


# ---- plan: what plan.py returns, what relax.py and realise.py read ------------------------------------------

@dataclass
class Portal:
    """A gap on one layer: the shared edge of two free-space triangles."""
    layer: str
    a: tuple                 # end points, board mm
    b: tuple
    owner_a: int             # body index whose copper end `a` touches; -1 board edge / keep-out; -2 a planned via
    owner_b: int
    length: float            # usable width, mm: clearances to both walls already taken off
    load: float = 0.0        # sum over bands through it of (width + clearance), mm
    reserve_mm: float = 0.0  # extra room for later current-sized widening

    @property
    def over(self):
        return max(0.0, self.load - self.length)


@dataclass
class ViaSite:
    net: str
    x: float
    y: float
    size: float
    drill: float


@dataclass
class Band:
    """One two-pin connection of a net (nets are split into tree edges by the planner)."""
    net: str
    a: tuple                 # (body index, pad index)
    b: tuple
    width: float
    legs: list = field(default_factory=list)   # [(layer, [portal index, ...])] in order from a to b; a via between
                                               # consecutive legs
    vias: list = field(default_factory=list)   # [ViaSite], len(legs) - 1
    path: list = field(default_factory=list)   # taut centre line per leg: [(layer, [(x, y), ...])]
    length: float = 0.0      # taut length, mm (vias priced in)
    routed: bool = True      # False: the planner found no way (no corridor exists even over capacity)
    tension: float | None = None   # the band's own tension (a ground scheme's band); None = its net's
    rank: int = 1            # order rank in planning and drawing: 0 first, 1 default, 2 last (ground schemes)


@dataclass
class Plan:
    portals: list            # [Portal], every layer
    bands: list              # [Band]
    meshes: dict = field(default_factory=dict)   # layer -> the planner's own mesh object (opaque to others)

    def overflow(self):
        return float(sum(p.over for p in self.portals))


@dataclass
class Push:
    """Pressure on bodies: the gap between point pa (on body a) and pb (on body b) should grow by `mm`.

    a or b is -1 for a wall that cannot move (board edge, keep-out, fixed copper): then only the other body moves.
    Produced from overfull portals (plan.pressure) and from bands that could not be drawn (realise). io.judge states
    KiCad's placement errors in the same form; the loop answers those with the placer's repair (haslam.elastic.settle)."""
    a: int
    b: int
    pa: tuple
    pb: tuple
    mm: float
    layer: str = ""
    source: str = "plan"     # plan | realise | drc


@dataclass
class Drawn:
    """Geometry of the bands that were drawn."""
    tracks: list = field(default_factory=list)   # [{'net', 'layer', 'a': [x, y], 'b': [x, y], 'width'}]
    vias: list = field(default_factory=list)     # [ViaSite]
    failed: list = field(default_factory=list)   # [band index] not drawn
    pushes: list = field(default_factory=list)   # [Push] for what did not fit
