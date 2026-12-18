# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The via every stage lays (haslam.route.legal_via, constraints.via_choice): the net-class via where the board's
rules allow it, else the smallest legal via no smaller than it, with the replacement recorded."""
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from haslam import settings as S
from haslam.board.kicad_file import load
from haslam.route import constraints as C
from haslam.route import rules as R
from haslam.route.legal_via import BoardVias

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
CU = ["F.Cu", "B.Cu"]


@pytest.fixture(autouse=True)
def _fresh_notices(monkeypatch):
    monkeypatch.setattr(S, "_NOTICES", {})


def _rules(settings, netclasses, nets, dru=None, tmp_path=None):
    path = None
    if dru is not None:
        path = tmp_path / "b.kicad_dru"
        path.write_text("(version 1)\n" + dru)
    s = dict(min_clearance=0.15, min_track=0.1, min_via=0.0, min_annular=0.0, min_drill=0.0)
    s.update(settings)
    ncs = {k: dict(dict(constituents=[k], clearance=0.2, track_width=0.2), **v) for k, v in netclasses.items()}
    info = dict(copper=CU, settings=s, netclasses=ncs, nets={n: dict(netclass=c) for n, c in nets.items()})
    rb = R.build(CU, s, ncs, set(nets), str(path) if path else None)
    return info, rb


def test_class_via_kept_where_legal():
    info, rb = _rules(dict(min_drill=0.3, min_annular=0.1, min_via=0.45),
                      dict(Default=dict(via_diameter=0.6, via_drill=0.3)), dict(N="Default"))
    assert C.via_choice(info, rb, "N")[:2] == (0.6, 0.3)
    assert C.via_class_check(info, rb, "N") is None


def test_illegal_class_via_becomes_smallest_legal():
    """ericmullally power-supply: a 0.25 / 0.15 mm Default class on a board asking a 0.3 mm hole and a 0.1 mm ring;
    the legal via is 0.5 / 0.3 (what the default flow lays, clean)."""
    info, rb = _rules(dict(min_drill=0.3, min_annular=0.1, min_via=0.0),
                      dict(Default=dict(via_diameter=0.25, via_drill=0.15)), dict(N="Default"))
    D, d, ring = C.via_choice(info, rb, "N")
    assert (D, d) == (0.5, 0.3) and ring == pytest.approx(0.1)
    assert C.via_choice(info, rb, "N", smallest=True)[:2] == (0.5, 0.3)
    rep = C.via_class_check(info, rb, "N")
    assert rep["class_via"] == (0.25, 0.15) and rep["via"] == (0.5, 0.3)
    assert any("minimum hole" in w for w in rep["why"]) and any("annular ring" in w for w in rep["why"])


def test_only_the_illegal_dimension_grows():
    """A power class's large via with a drill under the minimum keeps its diameter (no smaller than the class via)."""
    info, rb = _rules(dict(min_drill=0.3, min_annular=0.1, min_via=0.45),
                      dict(Default=dict(via_diameter=1.0, via_drill=0.2)), dict(N="Default"))
    assert C.via_choice(info, rb, "N")[:2] == (1.0, 0.3)
    assert C.via_choice(info, rb, "N", smallest=True)[:2] == (0.5, 0.3)
    # a ring too thin at a legal drill: the diameter grows to drill + 2 rings
    info, rb = _rules(dict(min_drill=0.3, min_annular=0.15, min_via=0.0),
                      dict(Default=dict(via_diameter=0.5, via_drill=0.3)), dict(N="Default"))
    assert C.via_choice(info, rb, "N")[:2] == (0.6, 0.3)


def test_custom_rule_per_net(tmp_path):
    """A custom rule's hole minimum binds only the nets it names."""
    info, rb = _rules(dict(min_drill=0.2, min_annular=0.1), dict(Default=dict(via_diameter=0.45, via_drill=0.2)),
                      dict(A="Default", B="Default"),
                      dru="(rule big_hole (condition \"A.NetName == 'B'\") (constraint hole_size (min 0.35mm)))\n",
                      tmp_path=tmp_path)
    assert C.via_choice(info, rb, "A")[:2] == (0.45, 0.2)
    assert C.via_choice(info, rb, "B")[:2] == (0.55, 0.35)


def test_class_via_fallback_when_rules_hold_none():
    """A caller's own class via (opt) stands where the rules carry no opt, raised to the minimums all the same."""
    info, rb = _rules(dict(min_drill=0.3, min_annular=0.1), dict(Default=dict()), dict(N="Default"))
    assert C.via_choice(info, rb, "N", (0.25, 0.15))[:2] == (0.5, 0.3)
    assert C.via_choice(info, rb, "N", (0.8, 0.4))[:2] == (0.8, 0.4)


def _fixture(tmp_path, via=None, **mins):
    """The test board, its Default class via and board minimums changed."""
    for f in FIXTURE.parent.glob("fixture.*"):
        shutil.copy2(f, tmp_path / f.name)
    pro = tmp_path / "fixture.kicad_pro"
    j = json.loads(pro.read_text())
    if via is not None:
        dflt = next(c for c in j["net_settings"]["classes"] if c["name"] == "Default")
        dflt["via_diameter"], dflt["via_drill"] = via
    j["board"]["design_settings"]["rules"].update(mins)
    pro.write_text(json.dumps(j))
    return tmp_path / "fixture.kicad_pcb"


def test_board_vias_clean_board_unchanged(tmp_path):
    b = load(_fixture(tmp_path))
    v = BoardVias.of(b)
    assert v.via("GND") == (0.6, 0.3) and v.via("VCC") == (0.8, 0.4)
    assert v.notes == [] and S.notices() == []
    assert BoardVias.of(b) is v                    # cached on the model


def test_board_vias_illegal_class_noted(tmp_path):
    b = load(_fixture(tmp_path, via=(0.25, 0.15), min_via_diameter=0.0))
    v = BoardVias.of(b)
    assert v.via("GND") == (0.5, 0.3)
    assert v.via("VCC") == (0.8, 0.4)              # the Power class's via is legal: kept
    assert v.smallest("VCC") == (0.5, 0.3)
    assert len(v.notes) == 1 and "'Default'" in v.notes[0] and "0.5 / 0.3" in v.notes[0]
    (n,) = S.notices()
    assert n["code"] == "netclass_via_replaced" and n["evidence"]["laid_via"] == [0.5, 0.3]


def test_elastic_nets_lay_legal_vias(tmp_path):
    from haslam.elastic import io
    d = io.load(str(_fixture(tmp_path, via=(0.25, 0.15), min_via_diameter=0.0)))
    assert (d.nets["GND"].via_size, d.nets["GND"].via_drill) == (0.5, 0.3)
    assert (d.nets["VCC"].via_size, d.nets["VCC"].via_drill) == (0.8, 0.4)
    assert d.nets["GND"].via_min == (0.5, 0.3)
    assert any("netclass" in n or "net class" in n for n in d.notes if n.startswith("rules:"))
    # ground slots take the board's smallest net via, never under this net's own minimums
    for b in d.bodies:
        for s in getattr(b, "ground_slots", []) or []:
            assert s["drill"] >= 0.3 - 1e-9 and (s["size"] - s["drill"]) / 2 >= 0.1 - 1e-9


def test_elastic_clean_board_unchanged(tmp_path):
    from haslam.elastic import io
    d = io.load(str(_fixture(tmp_path)))
    assert (d.nets["GND"].via_size, d.nets["GND"].via_drill) == (0.6, 0.3)
    assert (d.nets["VCC"].via_size, d.nets["VCC"].via_drill) == (0.8, 0.4)
    assert not any("its via" in n for n in d.notes if n.startswith("rules:"))


def test_stage_via_spec_legal(tmp_path):
    from haslam.stage.copper import _via_spec
    (tmp_path / "clean").mkdir()
    assert _via_spec(load(_fixture(tmp_path / "clean")), "GND")[:2] == (0.6, 0.3)
    b = load(_fixture(tmp_path, via=(0.25, 0.15), min_via_diameter=0.0))
    assert _via_spec(b, "GND")[:2] == (0.5, 0.3)


def test_escape_band_via_size_legal(tmp_path):
    from haslam.place.escape_band import _via_size
    assert _via_size(load(_fixture(tmp_path, via=(0.25, 0.15), min_via_diameter=0.0))) == 0.5


def test_space_fallback_keeps_the_ring():
    from haslam.route.critical_space import Space

    class Eff:
        def via(self, net):
            raise KeyError(net)
    sp = SimpleNamespace(eff=Eff(), settings=dict(min_via=0.0, min_drill=0.4, min_annular=0.15))
    assert Space.via_size(sp, "N") == (0.7, 0.4)


# ------------------------------------------------------------------ track widths and clearances
def test_track_width_raised_to_the_board_minimum(tmp_path):
    """healthypi-6 display: a 0.15 mm Default class under a 0.1524 mm board minimum; the stage module laid 0.15 mm
    tracks (track_width errors). Laid at the minimum, noted once."""
    b = load(_fixture(tmp_path, min_track_width=0.3))
    lv = BoardVias.of(b)
    w, lo, hi = lv.track("GND")
    assert (w, lo) == (0.3, 0.3) and hi is None
    assert lv.track("VCC")[0] == 0.5                          # the Power class's 0.5 is legal: kept
    assert any("track width 0.25" in n for n in lv.notes)
    assert any(n["code"] == "netclass_width_replaced" for n in S.notices())


def test_track_width_custom_rule(tmp_path):
    """The fixture's hs_width rule (outer layers: min 0.15, opt 0.2, max 10 mil) sizes the HS nets, as the routing
    plan does (constraints._width_choice); a class width inside the rule's limits is not a replacement."""
    b = load(_fixture(tmp_path))
    lv = BoardVias.of(b)
    w, lo, hi = lv.track("SIG1")
    assert w == pytest.approx(0.2) and lo == pytest.approx(0.15) and hi == pytest.approx(0.254)
    assert lv.track("GND")[0] == 0.25 and lv.notes == []
    # SIG3 is HS and Power (composite class): Power's 0.5 mm is over the HS rule's 10 mil maximum, as KiCad reads it
    assert lv.track("SIG3")[0] == pytest.approx(0.254) and len(lv.notes) == 1


def test_clearance_custom_rule(tmp_path):
    b = load(_fixture(tmp_path))
    dru = tmp_path / "fixture.kicad_dru"
    dru.write_text(dru.read_text() + "(rule gnd_wide (condition \"A.NetName == 'GND'\") (constraint clearance (min 0.4mm)))\n")
    lv = BoardVias.of(b)
    assert lv.clearance("GND") == pytest.approx(0.4)
    assert lv.clearance("SIG1") == pytest.approx(0.2)
    from haslam.stage.copper import net_clearance
    assert net_clearance(b, "GND") == pytest.approx(0.4) and net_clearance(b, "SIG1") == pytest.approx(0.2)


def test_stage_track_spec_legal(tmp_path):
    from haslam.stage.copper import _track_spec
    (tmp_path / "clean").mkdir()
    assert _track_spec(load(_fixture(tmp_path / "clean")), "GND") == (0.25, 0.2)
    b = load(_fixture(tmp_path, min_track_width=0.3, min_clearance=0.25))
    assert _track_spec(b, "GND") == (0.3, 0.25)


def test_elastic_widths_inside_the_rules(tmp_path):
    from haslam.elastic import io
    d = io.load(str(_fixture(tmp_path, min_track_width=0.3)))
    ns = d.nets["GND"]
    assert ns.width >= 0.3 - 1e-9 and ns.neck >= 0.3 - 1e-9 and ns.seed_width >= 0.3 - 1e-9
    (tmp_path / "c").mkdir()
    d = io.load(str(_fixture(tmp_path / "c")))
    assert d.nets["SIG1"].width <= 0.254 + 1e-9 and d.nets["SIG1"].neck >= 0.15 - 1e-9


def test_placement_estimates_use_the_laid_width(tmp_path):
    from haslam.place.escape_band import _track_and_clearance
    assert _track_and_clearance(load(_fixture(tmp_path, min_track_width=0.3))) == (0.3, 0.2)


def test_stage_escape_tracks_take_the_board_minimum(tmp_path):
    """healthypi-6 display: an elastic stage's escape tracks were drawn at a fixed 0.15 mm (elastic.escape.TRACK_W)
    under the board's 0.1524 mm minimum. They take the net's resolved minimum."""
    from haslam.elastic import io
    from test_elastic_stages import STAGE, _stage_body
    spec = dict(STAGE, copper=STAGE["copper"] + [
        {"net": "GND", "layers": ["F.Cu"], "outline": [[-3, -2], [-0.5, -2], [-0.5, 0.4], [-3, 0.4]],
         "holes": [[[-2.2, -1.2], [-0.8, -1.2], [-0.8, -0.4], [-2.2, -0.4]]], "priority": 0, "kind": "fill"}])
    d = io.load(str(_fixture(tmp_path, min_track_width=0.2)), modules=[spec])
    b = _stage_body(d)
    assert "U1.1" in b.stage["escape"]["escaped"]
    tracks = [t for t in b.module_tracks if t[0] == "SIG1"]
    assert tracks and all(t[2] == pytest.approx(0.2) for t in tracks)
