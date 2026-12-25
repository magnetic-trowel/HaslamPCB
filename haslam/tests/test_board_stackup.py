# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stackup of a board that states none, or that carries KiCad's unedited default (haslam.board.stackup)."""
import pytest

from haslam.board.kicad_file import load as load_board
from haslam.board.stackup import even_split, fab_default, untouched_default


def names(n):
    return ["F.Cu"] + [f"In{i}.Cu" for i in range(1, n - 1)] + ["B.Cu"]


def pcb(tmp_path, n, gaps=None, thickness=1.6, cu=None):
    layers = "".join(f'({0 if L == "F.Cu" else 2 if L == "B.Cu" else 2 + 2 * i} "{L}" signal)' for i, L in enumerate(names(n)))
    su = ""
    if gaps:
        rows = []
        for i, L in enumerate(names(n)):
            rows.append(f'(layer "{L}" (type "copper") (thickness {cu[i] if cu else 0.035}))')
            if i < n - 1:
                rows.append(f'(layer "dielectric {i + 1}" (type "core") (thickness {gaps[i]}) (material "FR4") (epsilon_r 4.5))')
        su = f"(stackup {' '.join(rows)})"
    p = tmp_path / "b.kicad_pcb"
    p.write_text(f'(kicad_pcb (version 20250114) (generator "t") (general (thickness {thickness})) '
                 f'(layers {layers} (25 "Edge.Cuts" user)) (setup {su}))')
    return load_board(str(p), rules=False)


def test_an_unstated_stackup_is_the_fabs_build_not_an_even_split(tmp_path):
    st = pcb(tmp_path, 4).stackup
    assert st.source == "assumed" and st.gaps == pytest.approx([0.2104, 1.065, 0.2104])      # was 3 x 0.48 mm
    assert st.cu_thickness == [0.035, 0.0152, 0.0152, 0.035] and st.er == [4.4, 4.6, 4.4]
    two = pcb(tmp_path, 2).stackup
    assert two.gaps == pytest.approx([1.51]) and two.cu_thickness == [0.035, 0.035] and two.er == [4.5]


@pytest.mark.parametrize("n", (4, 6, 8, 10, 12))
@pytest.mark.parametrize("t", (1.0, 1.2, 1.6, 2.0))
def test_the_assumed_build_fills_the_stated_thickness(n, t):
    st = fab_default(names(n), t)
    assert len(st.gaps) == len(st.er) == n - 1 and st.gaps == pytest.approx(st.gaps[::-1])
    assert sum(st.gaps) + sum(st.cu_thickness) + 0.02 == pytest.approx(t, abs=0.05)
    assert min(st.gaps) > 0 and st.gaps[0] < 0.25


def test_kicads_unedited_default_is_not_a_stated_stackup(tmp_path):
    """Layers added to a 2-layer board keep its 1.51 mm dielectric for every gap: a 4.7 mm board nobody ordered."""
    b = pcb(tmp_path, 4, [1.51] * 3, 4.69)
    assert b.stackup.source == "assumed" and b.stackup.gaps == pytest.approx([0.2104, 1.065, 0.2104])
    assert b.stackup.thickness == 1.6 and any("unedited default" in w for w in b.warnings)
    assert pcb(tmp_path, 4, [0.48] * 3).stackup.source == "assumed"             # the even split of 1.6 mm
    assert even_split(4, 1.6) == pytest.approx(0.48)


@pytest.mark.parametrize("gap, thickness", ((0.48, 1.6), (0.48, 1.67), (1.51, 4.76)))
def test_stated_copper_survives_default_dielectrics(tmp_path, gap, thickness):
    """2 oz outer and 1 oz inner copper over dielectrics nobody chose, as KiCad writes them (total not updated, total
    updated, layers added to a 2-layer board): was read as 35/15.2/15.2/35 um."""
    from haslam.excite.evaluate import assume_stackup
    cu = [0.07, 0.035, 0.035, 0.07]
    b = pcb(tmp_path, 4, [gap] * 3, thickness, cu)
    st = b.stackup
    assert st.cu_thickness == cu and st.cu_source == "file" and st.source == "assumed"
    assert st.gaps[0] == st.gaps[2] == pytest.approx(0.2104)
    assert sum(st.gaps) + sum(cu) + 0.02 == pytest.approx(st.thickness, abs=0.01)     # the core gives up the difference
    assert any("keeping the copper thicknesses the file states" in w for w in b.warnings)
    _, (hz,), text = assume_stackup(b)
    assert "states its copper thicknesses but no dielectrics" in text and "stated 70/35/35/70 um copper" in text
    assert hz["evidence"]["gaps_source"] == "assumed" and hz["evidence"]["cu_source"] == "file"


def test_what_is_assumed_is_said_per_field(tmp_path):
    st = pcb(tmp_path, 4).stackup
    assert (st.source, st.cu_source) == ("assumed", "assumed")
    st = pcb(tmp_path, 4, [0.48] * 3).stackup                                   # copper at KiCad's 35 um: nobody chose it
    assert (st.source, st.cu_source) == ("assumed", "assumed") and st.cu_thickness == [0.035, 0.0152, 0.0152, 0.035]
    st = pcb(tmp_path, 4, [0.2, 1.2, 0.2], cu=[0.07] * 4).stackup
    assert (st.source, st.cu_source) == ("file", "file") and st.cu_thickness == [0.07] * 4
    st = pcb(tmp_path, 4, [0.5] * 3, cu=[0.02] * 4).stackup                     # a split redone for the copper was looked at
    assert (st.source, st.cu_source) == ("file", "file") and st.gaps == [0.5] * 3


@pytest.mark.parametrize("gaps", ([0.2, 1.2, 0.2], [0.36, 0.36, 0.36], [0.1, 1.51, 0.1], [0.48, 0.5, 0.48]))
def test_an_entered_stackup_stands(tmp_path, gaps):
    st = pcb(tmp_path, 4, gaps).stackup
    assert st.source == "file" and st.gaps == pytest.approx(gaps)
    assert untouched_default([0.48] * 3, [4.2] * 3, 1.6) is None                 # KiCad writes 4.5: somebody changed it
    assert untouched_default([1.51], [4.5], 1.6) is None                        # a 2-layer board's own dielectric
