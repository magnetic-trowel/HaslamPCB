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
