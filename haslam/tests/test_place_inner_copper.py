"""haslam.place: board-level copper on inner layers. A drilled pad (or a via) reaches every inner
layer, so it keeps its clearance from inner copper of another net; a surface-mount part above that
copper touches nothing. Regression (connectm ecovent): a net-less filled rectangle on both inner
planes was invisible to the placer, and test points and a header landed on it (shorting_items)."""
from pathlib import Path

import pytest
import shapely

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.place.legalize import exact_check, legalize, pad_shape
from haslam.place.problem import Problem, is_drilled
from haslam.place.state import State, grid_violations

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
STRIP = (0.5, 15.0, 59.5, 19.0)     # across the 60 x 40 mm fixture, between the part rows

pytestmark = pytest.mark.usefixtures("work_budget")


def _load(path):
    """The board without its rule areas: those that forbid tracks bring region tables of their own
    (haslam.place.reach), beside the ones under test."""
    b = load(path)
    b.keepouts = []
    return b


def _board(tmp_path, net=None):
    """The fixture with a filled rectangle on In1.Cu (net-less, or on `net`)."""
    s = FIXTURE.read_text()
    x0, y0, x1, y1 = STRIP
    n = f'\n\t\t(net "{net}")' if net else ""
    rect = (f'\t(gr_rect\n\t\t(start {x0} {y0})\n\t\t(end {x1} {y1})\n\t\t(stroke\n\t\t\t(width 0)\n'
            f'\t\t\t(type default)\n\t\t)\n\t\t(fill yes)\n\t\t(layer "In1.Cu"){n}\n'
            f'\t\t(uuid "00000000-0000-4000-8000-0000000009a1")\n\t)\n')
    i = s.rstrip().rfind(")")
    f = tmp_path / "inner.kicad_pcb"
    f.write_text(s[:i] + rect + s[i:])
    return _load(f)


def _put_pad(P, st, ref, k, x, y):
    """Move part `ref` (rotation 0) so its pad k's centre is at (x, y)."""
    p = next(q for q in P.parts if q.ref == ref)
    pd = p.fp.pads[k]
    st.X[p.i], st.Y[p.i] = P.grid_of(x - pd.lx, y - pd.ly)
    st.K[p.i] = 0
    return p


def _drilled_on_strip(P, st, i):
    """Drilled pads of part i (not of the strip's net) closer to the strip than 0.1 mm."""
    p = P.parts[i]
    strip = shapely.box(*STRIP)
    pose = st.pose(i)
    return [pd.number for pd in p.fp.pads if is_drilled(pd)
            and transform.place_geom(pad_shape(pd), *pose).distance(strip) < 0.1]


def test_a_board_without_inner_copper_is_unchanged():
    P = Problem.build(_load(FIXTURE))
    assert P.inner_copper == [] and P.thru_tabs == []
    assert all(r.g_thru == () for p in P.parts for r in p.rots)


def test_drilled_pads_keep_off_inner_copper_and_smd_parts_may_sit_above_it(tmp_path):
    P = Problem.build(_board(tmp_path))
    assert len(P.inner_copper) == 1
    by = {p.ref: p for p in P.parts}
    assert by["J1"].rots[0].g_thru and by["U1"].rots[0].g_thru     # through-hole pads
    assert by["Y1"].rots[0].g_thru == () and by["R1"].rots[0].g_thru == ()   # surface mount only
    st = State(P)
    cx, cy = (STRIP[0] + STRIP[2]) / 2, (STRIP[1] + STRIP[3]) / 2
    y1 = _put_pad(P, st, "Y1", 0, cx, cy)
    assert P.region_cells(y1.i, int(st.X[y1.i]), int(st.Y[y1.i]), 0) == 0
    j1 = _put_pad(P, st, "J1", 0, cx, cy)
    assert P.region_cells(j1.i, int(st.X[j1.i]), int(st.Y[j1.i]), 0) > 0
    assert any(r[0] == "region" for r in grid_violations(st, parts=[j1.i]).get(j1.i, []))
    found = [v for v in exact_check(P, st, parts=[j1.i]) if "inner-layer copper" in v.get("detail", "")]
    assert found and found[0]["type"] == "clearance"


def test_a_pad_on_the_copper_s_own_net_may_touch_it(tmp_path):
    """J1's pad 2 is GND: on GND inner copper only pad 1 (VCC) is held off, by its own table."""
    P = Problem.build(_board(tmp_path, net="GND"))
    j1 = next(p for p in P.parts if p.ref == "J1")
    ts = {t for (_, _, _, _, t) in j1.rots[0].g_thru}
    assert len(ts) == 2                       # VCC's pad: every inner copper; GND's: none but other nets'
    st = State(P)
    _put_pad(P, st, "J1", 1, 10.0, (STRIP[1] + STRIP[3]) / 2)
    found = [v for v in exact_check(P, st, parts=[j1.i]) if "inner-layer copper" in v.get("detail", "")]
    assert all(" 2 " not in v["detail"] for v in found)


def test_legalize_moves_drilled_pads_off_inner_copper(tmp_path):
    P = Problem.build(_board(tmp_path))
    st = State(P)
    for i in P.mov:                           # every movable part on the strip
        (st.X[i], st.Y[i]), st.K[i] = P.grid_of((STRIP[0] + STRIP[2]) / 2, (STRIP[1] + STRIP[3]) / 2), 0
    rep = legalize(P, st, time_s=30.0, workers=2, seed=0)
    assert rep["end_violators"] == 0 and not grid_violations(st)
    assert exact_check(P, st) == []
    assert not [P.parts[i].ref for i in P.mov if _drilled_on_strip(P, st, i)]
