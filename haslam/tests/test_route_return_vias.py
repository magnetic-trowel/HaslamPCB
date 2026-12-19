# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.return_vias: candidate order, and the finish (gate=False) write with one journal entry per signal via."""
import math
import shutil
from pathlib import Path

from haslam.route import finish, return_vias as RV

DATA = Path(__file__).parent / "data" / "board"


def test_candidates_are_nearest_first_and_within_reach():
    c = RV.candidates(1.0, 2.0, 0.25, 0.3, 1.2)
    ds = [d for d, _x, _y in c]
    assert ds == sorted(ds) and ds[0] > 0.55 - 1e-9 and ds[-1] <= 1.2
    assert all(abs(math.hypot(x - 1.0, y - 2.0) - d) < 1e-9 for d, x, y in c)


def test_finish_part_writes_the_planned_vias_as_entries(tmp_path, monkeypatch):
    src = tmp_path / "in.kicad_pcb"
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        shutil.copy2(DATA / f"fixture{ext}", src.with_suffix(ext))
    vias = [("GND", 10.0, 10.0, 0.6, 0.3, "11111111-1111-1111-1111-111111111111", False)]
    rows = [dict(via="sigvia", net="SIG", ref_net="GND", dv=0.02, within_mm=1.5, at=[10.0, 10.0], dist_mm=0.8,
                 uuid=vias[0][5])]
    monkeypatch.setattr(RV, "plan", lambda path, opts=None, log=print: (vias, rows, dict(summary={})))
    out = tmp_path / "out.kicad_pcb"
    rep = RV.run(src, out, workdir=tmp_path / "wd", gate=False, log=lambda *a: None)
    assert rep["kept"] == 1 and vias[0][5] in out.read_text()
    (e,) = rep["_entries"]
    assert e.stage == "return_vias" and "rv:sigvia" in e.id and vias[0][5] in e.after


def test_return_vias_is_a_default_finish_part_after_the_planes():
    assert finish.PARTS[-1] == "return_vias" and "planes" in finish.PARTS and "return_vias" not in finish.OPTIONAL
    assert "return_vias" in finish.estimate(DATA / "fixture.kicad_pcb", parts=("return_vias",))
