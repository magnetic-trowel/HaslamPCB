# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""4-layer boards for haslam.elastic: board.json "layers"/"stackup" (synth/scripts/board_spec.py), the stackup as
haslam reads it back, and the engine's inner-plane handling (grounds.plane_layer / choose / _more_planes,
ground._ref_layer, grounds.metrics.sheet_ohm). No KiCad needed."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import box

from haslam.board.kicad_file import load as load_board
from haslam.elastic import fixtures, ground, grounds
from haslam.elastic.grounds import metrics

SCRIPTS = Path(__file__).resolve().parents[2] / "tools" / "research" / "llm-design" / "synth" / "scripts"
L4 = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")


def _board_spec():
    spec = importlib.util.spec_from_file_location("board_spec", SCRIPTS / "board_spec.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---- board.json: layers, keep-outs, layer types, stackup ----------------------------------------------------------

def test_layers_default_two_and_keepouts_all():
    bs = _board_spec()
    assert bs.copper_layers(4) == list(L4)
    with pytest.raises(ValueError):
        bs.copper_layers(3)
    s = bs.resolve({"outline": [50, 40], "keepouts": [{"rect": [0, 0, 5, 5], "layers": "all"}]})
    assert s["layers"] == 2 and s["keepouts"][0]["layers"] == ["F.Cu", "B.Cu"]
    s = bs.resolve({"outline": [50, 40], "layers": 4, "keepouts": [{"rect": [0, 0, 5, 5], "layers": "all"}],
                    "zones": [{"net": "GND", "layer": "In1.Cu"}, {"net": "P", "layer": "In2.Cu", "rect": [0, 0, 9, 9]}]})
    assert s["keepouts"][0]["layers"] == list(L4)
    assert bs.layer_types(s) == {"In1.Cu": "power", "In2.Cu": "signal"}      # a whole-board pour is a power plane
    with pytest.raises(ValueError):                                          # an inner zone on a 2-layer board
        bs.resolve({"outline": [50, 40], "zones": [{"net": "GND", "layer": "In1.Cu"}]})


def test_jlc_4layer_stackup_and_overrides():
    bs = _board_spec()
    st = bs.stackup({"layers": 4})
    assert st["copper"] == [0.035, 0.0152, 0.0152, 0.035]
    assert [d["thickness_mm"] for d in st["dielectrics"]] == [0.2104, 1.0346, 0.2104]
    assert st["thickness_mm"] == pytest.approx(1.5758)
    st = bs.stackup({"layers": 4, "stackup": {"copper_mm": 0.07, "thickness_mm": 1.6}})
    assert st["copper"][0] == 0.07 and st["thickness_mm"] == pytest.approx(1.6, abs=1e-3)
    assert st["dielectrics"][0]["thickness_mm"] == 0.2104                    # prepregs kept, the core takes it up
    with pytest.raises(ValueError):
        bs.stackup({"layers": 6})                                             # no fab default: dielectrics needed


def test_two_layer_stackup_text_unchanged():
    """The 2-layer block is what sch_to_board wrote before 4-layer support (core = 1.6 - copper - mask)."""
    bs = _board_spec()
    txt = bs.stackup_text(bs.stackup({}))
    assert '(layer "dielectric 1"\n\t\t\t\t(type "core")\n\t\t\t\t(thickness 1.51)\n' in txt
    assert txt.count('(type "copper")') == 2 and "In1.Cu" not in txt


def _pcb(stackup_block, n):
    names = ["F.Cu"] + [f"In{i}.Cu" for i in range(1, n - 1)] + ["B.Cu"]
    ids = {"F.Cu": 0, "B.Cu": 2, **{f"In{i}.Cu": 2 + 2 * i for i in range(1, n - 1)}}
    layers = "".join(f'\t\t({ids[L]} "{L}" signal)\n' for L in names)
    return (f'(kicad_pcb\n\t(version 20250114)\n\t(generator "test")\n\t(general\n\t\t(thickness 1.5758)\n\t)\n'
            f'\t(layers\n{layers}\t\t(25 "Edge.Cuts" user)\n\t)\n\t(setup\n{stackup_block}\t)\n)\n')


def test_stackup_reads_back_with_four_copper_layers(tmp_path):
    bs = _board_spec()
    p = tmp_path / "b.kicad_pcb"
    p.write_text(_pcb(bs.stackup_text(bs.stackup({"layers": 4})), 4))
    st = load_board(str(p), rules=False).stackup
    assert st.source == "file" and st.copper == list(L4)
    assert st.cu_thickness == pytest.approx([0.035, 0.0152, 0.0152, 0.035])
    assert st.gaps == pytest.approx([0.2104, 1.0346, 0.2104]) and st.er == pytest.approx([4.4, 4.6, 4.4])


# ---- engine: inner planes ---------------------------------------------------------------------------------------

def _toy4(planes=("In1.Cu",)):
    d = fixtures.toy(n_passives=8, n_ics=2, seed=3, layers=L4, plane=True)
    d.plane_layers = {L: "GND" for L in planes}
    d.pours = [("GND", L, d.outline) for L in planes]
    d.pour_rules = {}
    d.notes = []
    return d


def test_inner_plane_is_the_plane_layer_and_auto_picks_it():
    d = _toy4()
    assert grounds.plane_layer(d) == "In1.Cu"                 # parts on F: the inner plane nearest them
    spec, why = grounds.choose(d)
    assert spec == grounds.AUTO_PLANE and "inner" in why
    d2 = _toy4(planes=())                                     # no inner pour: as before (outer, opposite the parts)
    assert grounds.plane_layer(d2) == "B.Cu"


def test_second_inner_ground_plane_is_priced():
    d = _toy4(planes=("In1.Cu", "In2.Cu"))
    rep = grounds.apply(d, "plane=30")
    assert rep["schemes"]["plane"]["layer"] == "In1.Cu"
    assert rep["inner_planes"] == dict(plane="In1.Cu", priced=["In2.Cu"], k=d.plane_cost)
    xs, ys = np.array([5.0]), np.array([5.0])
    assert d.ground_field("In2.Cu", xs, ys)[0] == pytest.approx(d.plane_cost - 1)
    assert d.ground_field("In1.Cu", xs, ys)[0] == pytest.approx(29.0)
    assert d.ground_field("F.Cu", xs, ys)[0] == 0.0
    assert d.ground_draw_cost("N1", "In2.Cu") == d.plane_cost and d.ground_draw_cost("GND", "In2.Cu") == 1.0
    assert d.plane_layers["In2.Cu"] == "GND"


def test_two_layer_plane_has_no_extra_planes():
    d = fixtures.toy(n_passives=8, n_ics=2, seed=3, plane=True)
    d.pours, d.pour_rules, d.notes = [("GND", "B.Cu", d.outline)], {}, []
    rep = grounds.apply(d, "plane=30")
    assert "inner_planes" not in rep and rep["schemes"]["plane"]["layer"] == "B.Cu"


def test_reference_layer_is_the_inner_plane():
    d = _toy4(planes=("In1.Cu",))
    pours = [("GND", "F.Cu", d.outline), ("GND", "In1.Cu", d.outline), ("GND", "B.Cu", d.outline)]
    assert ground._ref_layer(d, pours) == "In1.Cu"
    assert ground._ref_layer(d, [("GND", "F.Cu", d.outline), ("GND", "B.Cu", d.outline)]) == "B.Cu"
    small = [("GND", "In1.Cu", box(0, 0, 1, 1)), ("GND", "B.Cu", d.outline)]
    assert ground._ref_layer(d, small) == "B.Cu"              # a small inner island is no plane


def test_sheet_resistance_follows_the_copper():
    bd = SimpleNamespace(stackup=SimpleNamespace(copper=list(L4), cu_thickness=[0.035, 0.0152, 0.0152, 0.035]))
    assert metrics.sheet_ohm(bd, "F.Cu") == pytest.approx(metrics.RS_OHM)
    assert metrics.sheet_ohm(bd, "In1.Cu") == pytest.approx(metrics.RS_OHM * 0.035 / 0.0152)
    assert metrics.sheet_ohm(SimpleNamespace(stackup=None), "F.Cu") == metrics.RS_OHM
