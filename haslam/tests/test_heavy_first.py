# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Heavy copper first: a burnt net is laid wide, and only the light wiring in its way is lifted."""
import shutil

import pytest

from haslam.board.kicad_file import load
from haslam.physics import burnt
from haslam.route import bridge, heavy_first, incremental


def _fp(ref, x, y, net, w=4.0):
    return f'''\t(footprint "t:{ref}" (layer "F.Cu") (uuid "{ref}") (at {x} {y})
\t\t(property "Reference" "{ref}" (at 0 0 0) (layer "F.SilkS"))
\t\t(pad "1" smd rect (at 0 0) (size {w} {w}) (layers "F.Cu") (net "{net}") (uuid "{ref}-1")))'''


def _seg(uid, a, b, net, w=0.25, locked=False):
    return (f'\t(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width {w}){" (locked yes)" if locked else ""} '
            f'(layer "F.Cu") (net "{net}") (uuid "{uid}"))')


def _write(path, locked=False):
    fps = [_fp("J1", 10, 20, "P"), _fp("J2", 50, 20, "P")]
    fps += [_fp("R1", 30, 5, "S", 1), _fp("R2", 30, 35, "S", 1), _fp("R3", 10, 38, "T", 1), _fp("R4", 50, 38, "T", 1)]
    segs = [_seg("p1", (10, 20), (28, 20), "P"), _seg("p2", (32, 20), (50, 20), "P"),
            _seg("p3", (28, 20), (32, 20), "P"), _seg("s1", (30, 5), (30, 18), "S", locked=locked),
            _seg("t1", (10, 38), (50, 38), "T")]
    edge = '\t(gr_rect (start 0 0) (end 60 42) (stroke (width 0.1) (type solid)) (fill no) (layer "Edge.Cuts") (uuid "e"))'
    path.write_text("\n".join(['(kicad_pcb (version 20260206) (generator "pcbnew") (generator_version "10.0")',
                               '\t(general (thickness 1.6))',
                               '\t(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user) (5 "F.SilkS" user))',
                               '\t(setup)', *fps, edge, *segs, ")"]) + "\n")
    return path


@pytest.fixture
def around(monkeypatch):
    """No router: what is open stays open, so the test sees what the pass itself laid, lifted and locked."""
    seen = {}

    def route_open(src, dst, **kw):
        seen["locked"] = {i.uuid for i in load(src).tracks if i.locked}
        shutil.copy2(src, dst)
        return dict(status="routed")
    monkeypatch.setattr(incremental, "route_open", route_open)
    monkeypatch.setattr(bridge, "last_mile_only", lambda i, b, o, **kw: (shutil.copy2(b, o), dict(status="ok"))[1])
    monkeypatch.setattr(burnt, "plan", lambda b, path, intent=None: ({"J1.1": 6.0, "J2.1": -6.0}, None, None))
    return seen


@pytest.mark.parametrize("protect", [True, False])
def test_the_burnt_net_is_laid_wide_and_only_what_is_in_its_way_is_lifted(tmp_path, around, protect):
    src, out = _write(tmp_path / "in.kicad_pcb"), tmp_path / "out.kicad_pcb"
    rep = heavy_first.relay(src, src, out, ["P"], time_s=10, workdir=tmp_path / "w", protect=protect)
    assert rep["laid"] == {"P": [1, 0]}
    b = load(out)
    p = [t for t in b.tracks if t.net == "P"]
    assert p and max(t.width for t in p) > 1.0 and not {"p1", "p2", "p3"} & {t.uuid for t in p}
    assert "t1" in {t.uuid for t in b.tracks}                     # light wiring far away stays
    assert bool({t.uuid for t in p} & around["locked"]) == protect
    assert not any(t.locked for t in b.tracks)                    # nothing is left locked that was not


def test_fixed_and_locked_copper_is_never_lifted(tmp_path, around):
    src, out = _write(tmp_path / "in.kicad_pcb", locked=True), tmp_path / "out.kicad_pcb"
    rep = heavy_first.relay(src, src, out, ["P"], time_s=10, workdir=tmp_path / "w", fixed={"p1", "t1"})
    assert rep["laid"]
    by = {t.uuid: t for t in load(out).tracks}
    assert {"s1", "p1", "t1"} <= set(by) and by["s1"].locked and not by["t1"].locked


def test_no_plan_lays_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(burnt, "plan", lambda b, path, intent=None: ({}, None, "no DC plan"))
    src, out = _write(tmp_path / "in.kicad_pcb"), tmp_path / "out.kicad_pcb"
    rep = heavy_first.relay(src, src, out, ["P"], time_s=10, workdir=tmp_path / "w")
    assert rep == dict(laid={}, why="no DC plan") and not out.exists()


def test_widths_run_from_the_currents_own_to_the_class():
    ws = heavy_first.widths(6.0, 0.25)
    assert ws == sorted(ws, reverse=True) and ws[-1] == 0.25 and ws[0] > 2
    assert heavy_first.widths(0.1, 0.25) == [0.25]


@pytest.mark.parametrize("off, lifted", [(0.19, True), (0.21, False)])
def test_light_wiring_nearer_than_its_net_class_allows_is_lifted(tmp_path, around, off, lifted):
    """The Default class asks 0.2 mm while the board's own minimum is 0."""
    src = _write(tmp_path / "in.kicad_pcb")
    probe = tmp_path / "probe.kicad_pcb"
    heavy_first.relay(src, src, probe, ["P"], time_s=10, workdir=tmp_path / "w0")
    edge = max(max(t.start[1], t.end[1]) + t.width / 2 for t in load(probe).tracks if t.net == "P")
    y = edge + off + 0.125
    src.write_text(src.read_text().rstrip()[:-1] + _seg("near", (25, y), (35, y), "T") + "\n)\n")
    out = tmp_path / "out.kicad_pcb"
    heavy_first.relay(src, src, out, ["P"], time_s=10, workdir=tmp_path / "w")
    assert ("near" not in {t.uuid for t in load(out).tracks}) == lifted


def test_a_hole_counts_through_its_ring(tmp_path):
    """Hole clearance 0.25 mm, ring 0.02 mm: 0.23 mm from copper to copper, more than the class's 0.2."""
    from haslam.board.model import Via
    from haslam.route import critical
    src = _write(tmp_path / "in.kicad_pcb")
    sp = critical.Session(str(src), opts=dict(rails="none", kinds=(), guards=(), intent_source="none"),
                          log=lambda m: None).space
    assert sp.rb.settings["hole_clearance"] == 0.25
    new = [("P", "F.Cu", 2.0, (0, 0), (40, 0), "n", True)]
    light = [Via(uuid=f"v{d}", net="T", x=20, y=1.0 + 0.17 + d, size=0.34, drill=0.3, layers=["F.Cu", "B.Cu"])
             for d in (0.19, 0.22, 0.24)]
    assert heavy_first.in_the_way(sp, light, new, []) == {"v0.19", "v0.22"}
    assert heavy_first.in_the_way(sp, light, [], [("P", 20, 0, 2.0, 1.0, "n", True)]) == {"v0.19", "v0.22"}
