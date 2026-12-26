# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copper without a net (artwork, marks, texts) as every step sees it: board texts on inner layers under drilled
pads, exposed-copper shapes KiCad 9+ writes on two layers, texts of a footprint on copper, and the stage engine's
obstacles."""
from pathlib import Path

import pytest
import shapely

from haslam.board.kicad_file import load
from haslam.place.legalize import exact_check
from haslam.place.problem import Problem, fixed_copper, fixed_text, inner_text
from haslam.place.state import State

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
pytestmark = pytest.mark.usefixtures("work_budget")

TEXT = ('(gr_text "{t}" (at {x} {y}) (layer "{ly}") (uuid "00000000-0000-4000-8000-0000000009b1")'
        ' (effects (font (size 2 2) (thickness 0.3))))')
EXPOSED = ('(gr_poly (pts (xy 28 15) (xy 34 15) (xy 34 19) (xy 28 19)) (stroke (width 0) (type solid)) (fill yes)'
           ' (layers "F.Cu" "F.Mask") (uuid "00000000-0000-4000-8000-0000000009b2"))')


def _board(tmp_path, item, into=None):
    """The fixture with `item` added at board level, or inside the footprint with reference `into`."""
    s = FIXTURE.read_text()
    if into:
        i = s.index(f'"Reference" "{into}"')
        i = s.rindex("(property", 0, i)
    else:
        i = s.rstrip().rfind(")")
    f = tmp_path / "b.kicad_pcb"
    f.write_text(s[:i] + item + "\n" + s[i:])
    return load(f)


def _at(P, st, ref, k, x, y):
    p = next(q for q in P.parts if q.ref == ref)
    pd = p.fp.pads[k]
    st.X[p.i], st.Y[p.i] = P.grid_of(x - pd.lx, y - pd.ly)
    st.K[p.i] = 0
    return p


def test_a_text_on_an_inner_layer_holds_off_drilled_pads(tmp_path):
    b = _board(tmp_path, TEXT.format(t="HHHH", x=30, y=17, ly="In1.Cu"))
    assert fixed_text(b) == [] and len(inner_text(b)) == 1
    P = Problem.build(b)
    st = State(P)
    j = _at(P, st, "J1", 0, 30, 17)
    assert P.region_cells(j.i, int(st.X[j.i]), int(st.Y[j.i]), 0) > 0
    y = _at(P, st, "Y1", 0, 30, 17)                  # surface mount: the inner layer is not its concern
    assert P.region_cells(y.i, int(st.X[y.i]), int(st.Y[y.i]), 0) == 0
    P.inner_text_cu = [(inner_text(b)[0][0], "HHHH")]        # what refine_silk_text fills in
    assert any("inner-layer copper text" in v["detail"] for v in exact_check(P, st, parts=[j.i]))


def test_an_exposed_copper_shape_on_two_layers_is_fixed_copper(tmp_path):
    b = _board(tmp_path, EXPOSED)
    assert [(s, round(g.area, 3), n) for s, g, n in fixed_copper(b)] == [(0, 24.0, "")]
    assert fixed_text(b) == []
    P = Problem.build(b)
    st = State(P)
    r = _at(P, st, "Y1", 0, 31, 17)
    assert any("fixed copper" in v["detail"] for v in exact_check(P, st, parts=[r.i]))


def test_drawn_copper_carries_the_net_its_number_names(tmp_path):
    """KiCad 8 and 9 write a graphic's net as its number: read as a name, its own pads would keep off it."""
    b = _board(tmp_path, '(net 907 "GND")\n' + EXPOSED.replace('(fill yes)', '(fill yes) (net 907)'))
    assert [n for _, _, n in fixed_copper(b)] == ["GND"]


def test_a_footprint_s_text_on_copper_keeps_clearance_from_other_pads(tmp_path):
    text = ('(fp_text user "HHHH" (at 0 6) (layer "F.Cu") (uuid "00000000-0000-4000-8000-0000000009b3")'
            ' (effects (font (size 2 2) (thickness 0.3))))')
    b = _board(tmp_path, text, into="U1")
    u = next(f for f in b.footprints if f.ref == "U1")
    assert list(u.cu_text) == ["F.Cu" if u.side == "F" else "B.Cu"] and not any(ly.endswith(".Cu") for ly in u.silk_text)
    P = Problem.build(b)
    st = State(P)
    p = next(q for q in P.parts if q.ref == "U1")
    x, y = shapely.union_all(P_text(p, st)).centroid.coords[0]
    r = _at(P, st, "Y1", 0, x, y)
    assert any(v["detail"].startswith("copper graphic near pad") for v in exact_check(P, st, parts=[p.i, r.i]))


def test_a_footprint_s_copper_text_beside_the_board_is_no_edge_error(tmp_path):
    """A drawing sheet's note: KiCad reports no edge clearance for copper that lies wholly beside the board, and no
    room on the board is held for a text longer than the board. One the edge cuts is an error."""
    text = ('(fp_text user "{t}" (at 0 {y}) (layer "F.Cu") (uuid "00000000-0000-4000-8000-0000000009b3")'
            ' (effects (font (size 2 2) (thickness 0.3))))')
    x0, y0, x1, y1 = Problem.build(load(FIXTURE)).outline.bounds

    def edge(dy, t="HH"):
        b = _board(tmp_path, text.format(t=t, y=dy), into="U1")
        P = Problem.build(b)
        p = next(q for q in P.parts if q.ref == "U1")
        st = State(P)
        ys = shapely.union_all(P_text(p, st)).bounds
        return P, p, ys, [v for v in exact_check(P, st, parts=[p.i]) if v["detail"].startswith("copper graphic")]
    P, p, b0, _ = edge(0)
    sgn = 1 if edge(1)[2][1] > b0[1] else -1
    P, p, b, bad = edge(sgn * (y1 - b0[1] + 10))
    assert b[1] > y1 + 5 and not bad
    P, p, b, bad = edge(sgn * (y1 - (b0[1] + b0[3]) / 2))
    assert b[1] < y1 < b[3] and bad
    own = [q.rots[0].own for q in (p, next(q for q in edge(sgn * (y1 - b0[1] + 10), "H" * 200)[0].parts if q.ref == "U1"),
                                   next(q for q in Problem.build(load(FIXTURE)).parts if q.ref == "U1"))]
    assert own[1] == own[2] != own[0]


def P_text(p, st):
    from haslam.board import transform
    from haslam.place.exact import cu_text_at
    x, y, rot, side = st.pose(p.i)
    return [transform.place_geom(g, x, y, rot, side) for gs in cu_text_at(p, rot).values() for g in gs]


@pytest.mark.parametrize("item", [EXPOSED, TEXT.format(t="HHHH", x=31, y=17, ly="F.Cu")])
def test_the_stage_engine_sees_board_level_artwork(tmp_path, item):
    from haslam.stage.copper import netless_copper
    from haslam.stage.integrate import fixed_copper as held_off
    b = _board(tmp_path, item)
    pt = shapely.Point(31, 17)
    assert any(g.distance(pt) == 0 for g in netless_copper(b, "F.Cu"))
    assert not any(g.distance(pt) == 0 for g in netless_copper(b, "B.Cu"))
    assert any(n == "" and ly == "F.Cu" and g.distance(pt) == 0 for n, ly, g in held_off(b))
    assert type(b).from_dict(b.to_dict()).netless.keys() == b.netless.keys()


def test_a_board_without_netless_copper_is_unchanged():
    b = load(FIXTURE)
    P = Problem.build(b)
    assert not b.netless and not P.inner_text and P.thru_tabs == [] and not any(f.cu_text for f in b.footprints)
