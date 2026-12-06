# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Boards with more than two copper layers in board.json ("layers", "stackup", "layer_types", inner zones,
keep-outs on "all" layers) and the stackup block as haslam reads it back; no KiCad needed."""
import importlib.util
from pathlib import Path

import pytest

from haslam.board.kicad_file import load as load_board

SCRIPTS = Path(__file__).parents[1] / "scripts"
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
