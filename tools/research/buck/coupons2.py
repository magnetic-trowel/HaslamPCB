# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M2 geometry fixtures. All dimensions in m. Ports stay fixed under refinement."""
from shapely import affinity
from shapely.geometry import LineString, box

from mesh2 import Copper, Contact, Barrel


def line(name, z, x, y, w):
    return Contact(name, name[:-1], z, LineString([(x, y-w/2), (x, y+w/2)]))


def trace(name, z, width, y=0., length=.006, t=18e-6):
    return (Copper(name, z, box(0, y-width/2, length, y+width/2), t),
            [line(name+str(i), z, x, y, width) for i, x in enumerate((0., length))])


def over_plane(angle=None, *, victim=False, open_slot=False):
    """A 6 mm trace over a finite 4 mm wide return with an optional through-slot."""
    strip, top = trace('T', .0004, .0006)
    plane, bottom = trace('P', 0., .004)
    if angle is not None:
        h = .004 if open_slot else .00135
        cut = affinity.rotate(box(.00286, -h, .00314, h), angle, origin=(.003, 0.))
        plane = Copper('P', 0., plane.shape.difference(cut), plane.thickness)
    copper, ports = [strip, plane], top+bottom
    if victim:
        other, taps = trace('V', .0004, .0004, .0011)
        copper.append(other)
        ports.extend(taps)
    return copper, ports


def notched_plane():
    """A diagonal edge cut and a separate off-centre triangular clearance."""
    from shapely.geometry import Polygon
    copper, ports = over_plane()
    plane = copper[1]
    notch = Polygon([(.0008,-.0021), (.0012,-.0021), (.0025,.00045), (.0021,.00045)])
    gap = Polygon([(.0034,.0012), (.0047,-.0005), (.0049,.00065)])
    copper[1] = Copper('P', 0., plane.shape.difference(notch.union(gap)), plane.thickness)
    return copper, ports


def tee(split):
    stem = box(0, -.0005, .004, .0005)
    bar = box(.003, -.002, .004, .002)
    copper = [Copper("T", 0., p, 18e-6) for p in ([stem, bar] if split else [stem.union(bar)])]
    ports = [line("T0", 0., 0., 0., .001)]
    for i, y in enumerate((-.002, .002)):
        ports.append(Contact("T"+str(i+1), "T", 0., LineString([(.003,y), (.004,y)])))
    return copper, ports


def transition(sides=12):
    via = Barrel("A", (0., 0.), 0., .0008, .00018, 20e-6, sides)
    copper = [Copper("A", z, shape, 18e-6) for z, shape in (
        (0., box(-.002, -.0005, .0005, .0005)), (.0008, box(-.0005, -.0005, .002, .0005)))]
    ports = [line("A0", 0., -.002, 0., .001), line("A1", .0008, .002, 0., .001)]
    return copper, ports, [via]


def loops():
    copper, ports = [], []
    for name, z, y in (("A", .0004, 0.), ("B", 0., 0.), ("C", .0004, .001), ("D", 0., .001)):
        strip, taps = trace(name, z, .0005, y, .004)
        copper.append(strip)
        ports.extend(taps)
    return copper, ports
