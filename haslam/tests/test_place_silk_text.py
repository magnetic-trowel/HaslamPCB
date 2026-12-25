# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""silk_text: a designator on a neighbour's pad goes beside its own part; nothing but its (at ...) changes."""
import math
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import Polygon, box

from haslam.board import transform
from haslam.place import silk_text


def _fp(uid, x, y, w=2.0, h=1.0, rot=0.0):
    pad = NS(shape_poly=box(-w / 2, -h / 2, w / 2, h / 2), mask_margin=None)
    return NS(uuid=uid, x=x, y=y, rot=rot, side="F", pads=[pad], silk={}, graphics={})


@pytest.fixture
def plain(monkeypatch):
    from haslam.place import exact, legalize
    monkeypatch.setattr(legalize, "pad_shape", lambda p: p.shape_poly)
    monkeypatch.setattr(exact, "mask_sides", lambda p: (0,))


def _board(fps):
    return NS(footprints=fps, rules=NS(silk_clearance=0.0, mask_margin=0.0), graphics={}, outline=[box(-20, -20, 20, 20)])


def _text(uid, owner, x, y, w=1.6, h=0.8, field=True):
    b = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    return dict(uuid=uid, owner=owner, layer="F.Silkscreen", text=uid, field=field, polys=[[list(b.exterior.coords)]])


def test_field_on_a_neighbours_pad_moves_beside_its_own_part(plain):
    a, b = _fp("a", 0, 0), _fp("b", 4, 0)
    moves, rep = silk_text.plan(_board([a, b]), [_text("R1", "a", 4, 0), _text("R2", "b", 4, -1.5)])
    assert rep["moved"] == rep["cleared"] == 1 and [m[0] for m in moves] == ["R1"]
    _u, dx, dy = moves[0]
    t = box(4 + dx - .8, dy - .4, 4 + dx + .8, dy + .4)
    pa, pb = box(-1, -.5, 1, .5), box(3, -.5, 5, .5)
    assert not t.intersects(pa) and not t.intersects(pb) and t.distance(pa) <= t.distance(pb)


def test_a_clear_field_and_a_board_text_stay(plain):
    a = _fp("a", 0, 0)
    moves, rep = silk_text.plan(_board([a]), [_text("R1", "a", 0, 2), _text("logo", "", 0, 0, field=False)])
    assert moves == [] and rep["conflicts"] == 0


def test_a_field_without_a_spot_of_its_own_stays(plain):
    a = _fp("a", 0, 0)
    ring = [_fp(f"n{i}", 4 * math.cos(k), 4 * math.sin(k), 3, 3) for i, k in enumerate(i * math.pi / 8 for i in range(16))]
    moves, rep = silk_text.plan(_board([a] + ring), [_text("R1", "a", 0, 0, w=9, h=6)])
    assert rep["conflicts"] == 1 and rep["cleared"] == 0


@pytest.mark.parametrize("rot", [0, 90, 37])
def test_write_moves_only_the_named_field_in_board_axes(tmp_path, rot):
    src = tmp_path / "a.kicad_pcb"
    src.write_text(f'(kicad_pcb\n\t(footprint "x"\n\t\t(at 10 20 {rot})\n\t\t(property "Reference" "R1"\n\t\t\t(at 1 2 {rot})\n'
                   '\t\t\t(uuid "aa-1")\n\t\t)\n\t\t(property "Value" "V"\n\t\t\t(at 0 0 0)\n\t\t\t(uuid "bb-2")\n\t\t)\n\t)\n)\n')
    dst = tmp_path / "b.kicad_pcb"
    assert silk_text.write(src, dst, [("aa-1", 0.5, -1.0)], None) == 1
    f = silk_text._fields(dst.read_text())
    g = [transform.place_geom(Polygon([(x, y), (x + .1, y), (x, y + .1)]), 10, 20, rot, "F").exterior.coords[0]
         for x, y in ((1, 2), f["aa-1"][2])]
    assert g[1][0] - g[0][0] == pytest.approx(0.5, abs=1e-5) and g[1][1] - g[0][1] == pytest.approx(-1.0, abs=1e-5)
    assert f["bb-2"][2] == (0.0, 0.0)
    assert len(src.read_text().split()) == len(dst.read_text().split())
