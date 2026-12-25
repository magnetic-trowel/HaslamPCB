# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A padstack's copper differs by layer: the placer clears each side by that side's shape. Regression:
pads round on the front and three times as long on the back were modelled round on both, and parts on the
back shorted them."""
import pytest

from haslam.board.kicad_file import load
from haslam.place.legalize import exact_check, legalize
from haslam.place.problem import Problem
from haslam.place.state import State, grid_violations

pytestmark = pytest.mark.usefixtures("work_budget")
STACK = ('(padstack (mode front_inner_back) (layer "Inner" (shape circle) (size 1.27 1.27)) '
         '(layer "B.Cu" (shape rect) (size 4 1.27)))')


def _uuid(n):
    return f'(uuid "00000000-0000-4000-8000-{n:012d}")'


def _board(tmp_path, side, dx, stack=STACK):
    """J1 (locked) at (10, 10) with one drilled pad; R1 on `side`, its 1 x 1 mm pad centred dx beside it."""
    s = ['(kicad_pcb (version 20250101) (generator "pcbnew")',
         '(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user) (1 "F.Mask" user) (3 "B.Mask" user))',
         '(setup (pad_to_mask_clearance 0))', '(net 0 "")', '(net 1 "A")', '(net 2 "B")',
         '(gr_rect (start 0 0) (end 20 20) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))',
         f'(footprint "t:J" (layer "F.Cu") {_uuid(1)} (locked yes) (at 10 10) (property "Reference" "J1" (at 0 0) (layer "F.Mask") {_uuid(11)})'
         f' (pad "1" thru_hole circle (at 0 0) (size 1.27 1.27) (drill 0.7) (layers "*.Cu" "*.Mask") (net 1 "A") {stack}))',
         f'(footprint "t:R" (layer "{side}.Cu") {_uuid(2)} (at {10 + dx} 10) (property "Reference" "R1" (at 0 0) (layer "{side}.Mask") {_uuid(12)})'
         f' (pad "1" smd rect (at 0 0) (size 1 1) (layers "{side}.Cu" "{side}.Mask") (net 2 "B"))))']
    f = tmp_path / "stack.kicad_pcb"
    f.write_text("\n".join(s))
    b = load(f)
    b.rules.clearance = 0.2
    return b


def _judge(tmp_path, side, dx, **kw):
    P = Problem.build(_board(tmp_path, side, dx, **kw))
    st = State(P)
    i = next(p.i for p in P.parts if p.ref == "R1")
    st.X[i], st.Y[i] = P.grid_of(P.parts[i].x0, P.parts[i].y0)
    st.K[i] = 0
    return P, st, [v["type"] for v in exact_check(P, st)], bool(grid_violations(st))


def test_each_side_is_cleared_by_its_own_shape(tmp_path):
    # back pad reaches x 12, front pad 10.635; R1's pad starts 1.5 mm from the centre
    assert "clearance" in _judge(tmp_path, "B", 2.0)[2]
    assert _judge(tmp_path, "B", 2.0)[3]
    assert _judge(tmp_path, "B", 3.0)[2:] == ([], False)
    assert _judge(tmp_path, "F", 2.0)[2:] == ([], False)


def test_a_pad_with_one_shape_is_modelled_as_before(tmp_path):
    P, st, found, grid = _judge(tmp_path, "B", 2.0, stack="")
    assert found == [] and not grid


def test_legalize_clears_the_back_copper(tmp_path):
    P, st, found, _ = _judge(tmp_path, "B", 1.8)
    assert found
    legalize(P, st, time_s=20.0, workers=1, seed=0)
    assert exact_check(P, st) == [] and not grid_violations(st)


def test_the_back_copper_keeps_clear_of_the_edge(tmp_path):
    b = _board(tmp_path, "F", 5.0)
    j = next(f for f in b.footprints if f.ref == "J1")
    assert j.pads[0].layer_shapes
    j.locked = False
    b.rules.edge_clearance = 0.3
    P = Problem.build(b)
    st = State(P)
    i = next(p.i for p in P.parts if p.ref == "J1")
    k = next(q for q, r in enumerate(P.parts[i].rots) if r.rot == 0)
    for x, bad in ((2.0, True), (2.5, False)):       # back copper 4 mm long: 0 or 0.5 mm from the edge
        st.X[i], st.Y[i] = P.grid_of(x, 10)
        st.K[i] = k
        assert ("copper_edge_clearance" in [v["type"] for v in exact_check(P, st, parts=[i])]) is bad
