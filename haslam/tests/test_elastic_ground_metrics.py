# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.grounds.metrics on the io fixture board (no KiCad for most tests): the dict's keys, plane cuts
from a track added on the poured layer, block failures recorded instead of raised, the caller's design untouched."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from haslam.elastic import ground as G
from haslam.elastic import io
from haslam.elastic.fixtures import toy
from haslam.elastic.grounds import metrics

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
JUDGE = dict(summary=dict(signal_unconnected=2, plane_unconnected=1, clearance=3, other=5),
             counts=dict(starved_thermal=2, clearance=3, silk_overlap=3))
CORE = ("sig_unc", "gnd_unc", "starved", "clearance", "other", "vias", "gnd_vias", "track_mm", "gnd_track_mm",
        "cut_mm", "hops", "longest_slot_mm", "plane_left", "plane_pieces", "hot_cross", "hot_cross_mm",
        "max_cell_mm2", "r_source_med_mohm", "r_source_max_mohm", "spof_pads", "sheet_islands", "sheet_breaks",
        "sheet_bridges", "seconds")


@pytest.fixture(scope="module")
def design():
    return io.load(FIXTURE)


def _copy(tmp_path, extra=""):
    """The fixture with its project files in tmp_path, `extra` s-expressions added before the closing paren."""
    for f in FIXTURE.parent.glob("fixture.*"):
        shutil.copy2(f, tmp_path / f.name)
    p = tmp_path / "fixture.kicad_pcb"
    if extra:
        txt = p.read_text().rstrip()
        assert txt.endswith(")")
        p.write_text(txt[:-1] + extra + "\n)\n")
    return p


def _seg(x0, y0, x1, y1, net, layer="B.Cu", w=0.25, k=1):
    return (f'\n\t(segment (start {x0} {y0}) (end {x1} {y1}) (width {w}) (layer "{layer}") (net "{net}") '
            f'(uuid "00000000-0000-4000-8000-0000000009{k:02d}"))')


def test_keys_and_judge_summary(design):
    m = metrics.measure(design, FIXTURE, judge=JUDGE, physics=False, fills="model")
    assert not [k for k in m if k.endswith("_error")], m
    for k in CORE:
        assert k in m, k
    assert (m["sig_unc"], m["gnd_unc"], m["starved"], m["clearance"], m["other"]) == (2, 1, 2, 3, 3)
    assert m["other_kinds"] == {"silk_overlap": 3}
    assert m["gnd_net"] == "GND" and m["ref_layer"] == "B.Cu" and m["fill_source"] == "model"
    assert m["vias"] == 2 and m["track_mm"] > 0
    assert m["cut_mm"] == 0.0 and m["hops"] == 0
    assert 0 < m["plane_left"] <= 1 and m["plane_pieces"] >= 1
    assert "physics" not in m["seconds"]
    json.dumps(m)                       # plain JSON


def test_cut_on_the_plane_is_measured(design, tmp_path):
    p = _copy(tmp_path, _seg(10, 20, 20, 20, "SIG1", k=1) + _seg(20, 20, 20, 24, "SIG1", k=2)
              + _seg(40, 34, 45, 34, "VCC", k=3))
    m = metrics.measure(design, p, judge=JUDGE, physics=False, fills="model")
    assert not [k for k in m if k.endswith("_error")], m
    assert m["hops"] == 2
    assert m["cut_mm"] == pytest.approx(19.0, abs=0.5)
    assert m["longest_slot_mm"] == pytest.approx(10.0, abs=1.5)
    base = metrics.measure(design, FIXTURE, judge=JUDGE, physics=False, fills="model")
    assert m["plane_left"] < base["plane_left"]


def test_caller_design_is_not_moved(design):
    before = [(b.x, b.y, b.theta, b.side, len(b.copper)) for b in design.bodies]
    metrics.measure(design, FIXTURE, judge=JUDGE, physics=False, fills="model")
    assert [(b.x, b.y, b.theta, b.side, len(b.copper)) for b in design.bodies] == before


def test_a_failing_block_is_recorded(design, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("sheet down")
    monkeypatch.setattr(G, "solve", boom)
    m = metrics.measure(design, FIXTURE, judge=JUDGE, physics=False, fills="model")
    assert "sheet down" in m["sheet_error"]
    assert "fills_error" in m                         # the model fill comes from the sheet
    assert m["sig_unc"] == 2 and m["vias"] == 2       # other blocks still ran
    assert m["cut_mm"] == 0.0                          # plane cuts do not need the fill


def test_no_board_never_raises():
    m = metrics.measure(toy(plane=True), "/nonexistent/board.kicad_pcb", physics=True, fills="model")
    assert "setup_error" in m and "copper_error" in m and "seconds" in m


def _kicad():
    try:
        from haslam.board import pcbnew_io
        from haslam.route import drc
        drc.kicad_cli()
        return pcbnew_io.available()
    except Exception:       # noqa: BLE001 - not configured
        return False


@pytest.mark.skipif(not _kicad(), reason="KiCad (pcbnew + kicad-cli) not configured")
def test_with_kicad(design, tmp_path):
    import os
    base = os.environ.get("APPTAINER_BIND")
    d = Path(base.split(",")[0].split(":")[0]) / f"gm-test-{os.getpid()}" if base else tmp_path
    d.mkdir(parents=True, exist_ok=True)
    try:
        p = _copy(d)
        m = metrics.measure(design, p, physics=True)
        assert "kicad_error" not in m and "setup_error" not in m, m
        assert m["fill_source"] == "kicad"
        assert isinstance(m["sig_unc"], int) and isinstance(m["gnd_unc"], int)
    finally:
        if base:
            shutil.rmtree(d, ignore_errors=True)
