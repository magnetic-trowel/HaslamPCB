# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M1 test coupons in metres. Only full end-face contacts are conductive joins."""
from dataclasses import dataclass, replace
from math import cos, sin, hypot, isfinite
import numpy as np

EPS = 1e-12  # m, roundoff tolerance for transformed endpoints


@dataclass(frozen=True)
class Terminal:
    x: float
    y: float

    def __post_init__(self):
        if not (isfinite(self.x) and isfinite(self.y)):
            raise ValueError("nonfinite terminal")

    def move(self, angle, dx, dy):
        c, s = cos(angle), sin(angle)
        return Terminal(dx+c*self.x-s*self.y, dy+s*self.x+c*self.y)


@dataclass(frozen=True)
class Stack:
    # Copper centre elevations, bottom first. Uniform thickness.
    z: tuple[float, ...]
    thickness: float

    def __post_init__(self):
        if not isinstance(self.z, tuple) or not self.z or not all(map(isfinite, self.z)):
            raise ValueError("invalid elevations")
        if not isfinite(self.thickness) or self.thickness <= 0 or any(
                b-a <= self.thickness for a, b in zip(self.z, self.z[1:])):
            raise ValueError("invalid thickness or overlapping layers")


@dataclass(frozen=True)
class Strip:
    name: str
    net: str
    layer: int
    start: Terminal
    end: Terminal
    width: float

    def __post_init__(self):
        if not self.net or not self.name or self.length <= EPS or not isfinite(self.length):
            raise ValueError("invalid strip")
        if not isfinite(self.width) or self.width <= EPS or type(self.layer) is not int or self.layer < 0:
            raise ValueError("invalid width or layer")

    @property
    def length(self):
        return hypot(self.end.x-self.start.x, self.end.y-self.start.y)

    @property
    def axis(self):
        return np.array([self.end.x-self.start.x, self.end.y-self.start.y])/self.length

    def move(self, angle, dx=0., dy=0.):
        return replace(self, start=self.start.move(angle, dx, dy), end=self.end.move(angle, dx, dy))

    def reverse(self):
        return replace(self, start=self.end, end=self.start)


def pair(broadside=False, gap=40e-6):
    """10 mm feed and return. Gap between copper faces in the separation direction."""
    w, t = 100e-6, 35e-6
    y = 0 if broadside else w+gap
    stack = Stack((0., t+gap) if broadside else (0.,), t)
    return stack, (Strip("feed", "VIN", 0, Terminal(0, 0), Terminal(.01, 0), w),
                   Strip("return", "GND", int(broadside), Terminal(0, y), Terminal(.01, y), w))


def squares(gap=.001):
    """Two parallel 10 mm square electrodes at the stated sheet spacing."""
    a = Strip("lo", "a", 0, Terminal(0, 0), Terminal(.01, 0), .01)
    return Stack((0., gap), min(gap/4, 35e-6)), (a, replace(a, layer=1, name="hi", net="b"))


def corners():
    """Centreline of the 10 mm by 5 mm closed-loop coupon."""
    return tuple(Terminal(x, y) for x, y in ((0., 0.), (.01, 0.), (.01, .005), (0., .005)))


def _faces(s):
    return np.array([[s.start.x, s.start.y], [s.end.x, s.end.y]])


def _touch(a, b):
    # Separating-axis test for closed rectangles, including edge contact.
    fa, fb = _faces(a), _faces(b)
    for u in (a.axis, b.axis):
        for v in (u, np.array([-u[1], u[0]])):
            bounds = []
            for s, faces in ((a, fa), (b, fb)):
                p = faces @ v
                w = abs(s.axis[0]*v[1]-s.axis[1]*v[0])*s.width/2
                bounds.append((p.min()-w, p.max()+w))
            if max(x for x, _ in bounds) > min(y for _, y in bounds)+EPS:
                return False
    return True


def contacts(stack, strips):
    """Map (strip name, end index) to physical node. Reject ambiguous junctions."""
    if not strips or len({s.name for s in strips}) != len(strips):
        raise ValueError("empty coupon or duplicate ID")
    nodes = {}
    for k, a in enumerate(strips):
        if a.layer >= len(stack.z):
            raise ValueError("missing layer")
        for end in (0, 1):
            nodes[a.name, end] = (a.name, end)
        for b in strips[:k]:
            if a.layer != b.layer or not _touch(a, b):
                continue
            if a.net != b.net:
                raise ValueError("physical short")
            joins = [(i, j) for i, p in enumerate(_faces(a)) for j, q in enumerate(_faces(b))
                     if np.linalg.norm(p-q) <= EPS]
            if len(joins) != 1 or abs(a.width-b.width) > EPS:
                raise ValueError("unsupported contact")
            i, j = joins[0]
            if np.linalg.norm((1-2*i)*a.axis + (1-2*j)*b.axis) > 1e-9:
                raise ValueError("unsupported junction")
            nodes[a.name, i] = nodes[b.name, j]
    return nodes


def dc(stack, strips, plus, minus, amps, rho, grant):
    """One two-terminal coupon with ideal electrodes tying the listed end faces."""
    if not isfinite(rho) or rho <= 0 or not isfinite(amps) or not plus or not minus:
        raise ValueError("invalid DC excitation")
    if type(grant) is not int or grant < 256*len(strips)**2 + 2048*len(strips) + 16384:
        raise MemoryError("dense DC workspace exceeds grant")
    nodes = contacts(stack, strips)
    try:
        p, m = ({nodes[e] for e in group} for group in (plus, minus))
    except KeyError as error:
        raise ValueError("unknown electrode contact") from error
    if p & m:
        raise ValueError("shorted electrodes")
    ids = {x: 0 for x in m}
    ids.update({x: 1 for x in p})
    for node in nodes.values():
        if node not in ids:
            ids[node] = max(ids.values())+1
    edges = [(ids[nodes[s.name, 0]], ids[nodes[s.name, 1]]) for s in strips]
    reached = {0}
    for _ in range(len(edges)):
        for a, b in edges:
            if a in reached or b in reached:
                reached.update((a, b))
    if 1 not in reached:
        raise ValueError("open drive")
    if reached != set(ids.values()):
        raise ValueError("floating copper")
    inc = np.zeros((len(reached), len(edges)))
    for k, (a, b) in enumerate(edges):
        inc[a, k] += 1
        inc[b, k] -= 1
    g = np.array([s.width*stack.thickness/(rho*s.length) for s in strips])
    rhs = np.zeros(len(reached))
    rhs[:2] = -amps, amps
    lap = (inc*g) @ inc.T
    v = np.r_[0., np.linalg.solve(lap[1:, 1:], rhs[1:])]
    currents = g*(inc.T @ v)
    return dict(drop_V=v[1], currents_A=currents, heat_W=np.sum(currents**2/g),
                residual_A=np.max(abs(inc @ currents-rhs)))
