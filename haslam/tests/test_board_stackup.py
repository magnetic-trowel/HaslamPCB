# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The stackup of a board that states none, or that carries KiCad's unedited default (haslam.board.stackup)."""
import pytest

from haslam.board.kicad_file import load as load_board
from haslam.board.stackup import even_split, fab_default, untouched_default


def names(n):
    return ["F.Cu"] + [f"In{i}.Cu" for i in range(1, n - 1)] + ["B.Cu"]


def pcb(tmp_path, n, gaps=None, thickness=1.6):
    layers = "".join(f'({0 if L == "F.Cu" else 2 if L == "B.Cu" else 2 + 2 * i} "{L}" signal)' for i, L in enumerate(names(n)))
    su = ""
    if gaps:
        rows = []
        for i, L in enumerate(names(n)):
            rows.append(f'(layer "{L}" (type "copper") (thickness 0.035))')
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


@pytest.mark.parametrize("gaps", ([0.2, 1.2, 0.2], [0.36, 0.36, 0.36], [0.1, 1.51, 0.1], [0.48, 0.5, 0.48]))
def test_an_entered_stackup_stands(tmp_path, gaps):
    st = pcb(tmp_path, 4, gaps).stackup
    assert st.source == "file" and st.gaps == pytest.approx(gaps)
    assert untouched_default([0.48] * 3, [4.2] * 3, 1.6) is None                 # KiCad writes 4.5: somebody changed it
    assert untouched_default([1.51], [4.5], 1.6) is None                        # a 2-layer board's own dielectric
