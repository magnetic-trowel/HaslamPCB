# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the archived board’s VBAT approach costs on a 9x9 grid at four rotations."""

from haslam.place import power_room as pr
from haslam.board.kicad_file import load
from shapely import STRtree, union_all
from profile_repair import ARCHIVE
from time import process_time


def main():
    b = load(ARCHIVE, rules=True)
    c = pr.context(b, loops=False)
    a = next(row for row in pr.small_power_pins(c, c.poses0) if row[2] == "VBAT")
    ref, p, net, geom, u, end = a
    partner = "C104"
    w, clear = c.power[net]
    g = w / 2 + clear
    obs = []
    for r in c.fps:
        if r == partner:
            continue
        pp = c.pads(r, c.poses0[r])
        obs.extend(geo.buffer(g) for q, geo in pp if q.net != net)
        if r != ref and not any(q.net == net for q, _ in pp):
            obs.append(c.courtyard(r, c.poses0[r]))
    union = union_all(obs)
    index = STRtree(obs)
    items = []
    x, y, rot, side = c.poses0[partner]
    for dx in range(-4, 5):
        for dy in range(-4, 5):
            for rot1 in (0.0, 90.0, 180.0, 270.0):
                pads = c.pads(partner, (x + dx, y + dy, rot1, side))
                target = next(geo for q, geo in pads if q.net == net)
                own = [geo.buffer(g) for q, geo in pads if q.net != net]
                items.append(((c, c.poses0, end, u, target, net), own))
    for i in range(3):
        t = process_time()
        a = [pr._approach(*args, union.union(union_all(own)), pr.ESCAPE_LEN) for args, own in items]
        d = process_time() - t
        t = process_time()
        z = [pr._approach(*args, index, pr.ESCAPE_LEN, own) for args, own in items]
        print(len(obs), len(items), d, process_time() - t, max(abs(x - y) for x, y in zip(a, z)))
        assert max(abs(x - y) for x, y in zip(a, z)) < 1e-9


if __name__ == "__main__":
    main()
