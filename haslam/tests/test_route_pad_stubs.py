# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Breakout stubs for small power pads (haslam.route.pad_stubs): planned on power_width_bench's buck board, written
as locked tracks, and as fattened DSN pins."""
from pathlib import Path

import pytest
from shapely.geometry import LineString, Point

from haslam.route import pad_stubs as P
from haslam.route.specctra import find, findall, parse

REPO = Path(__file__).resolve().parents[2]
BUCK = REPO / "tools/research/routing/power_width_bench/boards/buck_tssop/buck_tssop.kicad_pcb"


@pytest.fixture(scope="module")
def buck():
    if not BUCK.exists():
        pytest.skip("power_width_bench boards not in this checkout")
    from haslam.board.kicad_file import load
    return load(BUCK, rules=True)


def test_stubs_clear_their_neighbours_and_end_where_the_class_width_fits(buck):
    from haslam.route.critical_recheck import pad_poly
    st = P.plan(buck)
    assert st, "the TSSOP's SW pins need stubs"
    assert {s["net"] for s in st} <= set(P.power_nets(buck))
    pads = [(pad_poly(f, p, "F.Cu"), p.net) for f in buck.footprints for p in f.pads if "F.Cu" in p.layers]
    for s in st:
        assert s["width"] <= s["w_class"] + 1e-9 and s["length"] <= P.MAX_LEN + 1e-9
        seg = LineString([s["start"], s["end"]])
        e = Point(s["end"])
        for g, net in pads:
            if net == s["net"]:
                continue
            clr = P._clearance(buck.rules, s["net"], net) - P.MARGIN
            assert g.distance(seg) >= s["width"] / 2 + clr - 1e-6
            assert g.distance(e) >= s["w_class"] / 2 + clr - 1e-6


def test_write_adds_locked_segments_and_the_project(buck, tmp_path):
    st = P.plan(buck)
    out = P.write(BUCK, tmp_path / "stubbed.kicad_pcb", st)
    text = out.read_text()
    assert text.count("(locked yes)") >= len(st)
    assert (tmp_path / "stubbed.kicad_pro").exists()
    from haslam.board.kicad_file import load
    b = load(out, rules=True)
    assert sum(1 for t in b.tracks if t.locked) == len(st)


def test_fatten_dsn_grows_one_pin_of_a_component_copy():
    tree = parse("""(pcb x (resolution um 10) (unit um)
      (structure (layer F.Cu (type signal)) (layer B.Cu (type signal)))
      (placement (component IMG (place U1 0 0 front 0) (place U2 10000 0 front 0)))
      (library
        (image IMG (pin PS 1 -1000 0) (pin PS 2 1000 0))
        (padstack PS (shape (rect F.Cu -200 -200 200 200)) (attach off))))""")
    stub = dict(net="P", ref="U1", pad="1", layer="F.Cu", start=[-1.0, 0.0], end=[-1.0, -1.0], width=0.3,
                w_class=1.0, length=1.0)
    rep = P.fatten_dsn(tree, [stub], dict(copper=["F.Cu", "B.Cu"]))
    assert rep["fat_pins"] == 1
    lib, place = find(tree, "library"), find(tree, "placement")
    comps = {str(c[1]): [str(p[1]) for p in findall(c, "place")] for c in findall(place, "component")}
    assert comps["IMG"] == ["U2"] and comps["IMG::haslamfat_U1"] == ["U1"]
    img = next(im for im in findall(lib, "image") if str(im[1]) == "IMG::haslamfat_U1")
    pins = {P._pin_name(p): str(p[1]) for p in findall(img, "pin")}
    assert pins["2"] == "PS" and pins["1"] != "PS"
    ps = next(p for p in findall(lib, "padstack") if str(p[1]) == pins["1"])
    g = P._dsn_shape(find(ps, "shape")[1])
    # board y down, DSN y up: the stub runs to board y -1 mm = DSN +1000 in the pin's frame
    assert g.equals(g.convex_hull)          # the fork splits non-convex pins (and lets other nets cross them)
    assert g.contains(Point(0, 0)) and g.buffer(1).contains(Point(0, 1000)) and not g.contains(Point(0, -500))
