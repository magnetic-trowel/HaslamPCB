# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""pytest of the physics coupon: the fab archives are complete, and the independent solver meets a known answer."""
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import export  # noqa: E402
import structures as S  # noqa: E402

BOARDS = ("physics-coupon-em", "physics-coupon-th")


@pytest.mark.parametrize("stem", BOARDS)
def test_archive_holds_every_copper_layer(stem):
    copper = export.copper_layers((HERE / "fab" / f"{stem}.kicad_pcb").read_text())
    assert copper == S.CU
    bad, _ = export.check_archive(HERE / "fab" / f"{stem}-gerbers.zip", copper)
    assert not bad


def test_archive_without_inner_layers_is_refused(tmp_path):
    z = tmp_path / "x.zip"
    with zipfile.ZipFile(HERE / "fab" / f"{BOARDS[0]}-gerbers.zip") as a, zipfile.ZipFile(z, "w") as b:
        for n in a.namelist():
            if "In" not in n.split("-")[-1]:
                b.writestr(n, a.read(n))
    bad, _ = export.check_archive(z, S.CU)
    assert [q.split(":")[0] for q in bad] == ["In1.Cu", "In2.Cu"]


def test_board_carries_the_ordered_stackup():
    t = (HERE / "fab" / f"{BOARDS[0]}.kicad_pcb").read_text()
    got = [float(x) for x in re.findall(r"\(thickness ([\d.]+)", t[t.index("(stackup"):t.index("(copper_finish")])]
    assert got == [0.01] + [r[1] for r in S.STACK] + [0.01]


def test_via_between_planes_has_its_coaxial_inductance(monkeypatch):
    peec = pytest.importorskip("peec", exc_type=ImportError)
    R, ra, t = 3.0, 0.532, np.arange(16) * np.pi / 8
    win = (-4, -4, 4, 4)
    sh = {"F.Cu": [(-ra, -ra, ra, ra, True)], "In1.Cu": [(*win, True), (-ra, -ra, ra, ra, False)], "In2.Cu": [(*win, True)], "B.Cu": []}
    vias = [(0.0, 0.0, ["F.Cu", "In2.Cu"])] + [(R * np.cos(a), R * np.sin(a), ["In1.Cu", "In2.Cu"]) for a in t]
    monkeypatch.setattr(peec, "shapes", lambda s: (sh, vias, ((0.0, 0.0, 0.2),) * 2, win))
    L = peec.solve(S._s("X", "", decap={}), refine=0.5)[1]
    z = peec.layer_z()
    exact = 2e-10 * (z["F.Cu"][0] - z["In2.Cu"][1]) * np.log(R / (S.VIA[1] / 2))
    assert L == pytest.approx(exact, rel=0.03)


def test_wide_strip_follows_the_line_formula():
    peec = pytest.importorskip("peec", exc_type=ImportError)
    import uncertainty as U
    L = [peec.solve(S.loop("X", "", length=n), refine=0.4)[1] for n in (10.0, 20.0)]
    assert (L[1] - L[0]) * 1e8 == pytest.approx(U.lprime(0.5, 0.0994), rel=0.06)
