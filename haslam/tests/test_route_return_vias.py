# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.return_vias: candidate order, and the finish (gate=False) write with one journal entry per signal via."""
import math
import shutil
from pathlib import Path

from haslam.physics import return_path as RP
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


def _finding(t_r_ns=0.5, share=1.0, **kw):
    """A layer change on JLCPCB's 4-layer stack (planes 1.035 mm apart), 0.45/0.2 mm vias, no return via."""
    return dict(plane_gap_mm=1.035, barrel_mm=0.1, share=share, nearest_mm=0.55, t_r_ns=t_r_ns, **kw)


def test_the_fastest_edges_get_the_nearest_legal_via():
    """Their info floor lies nearer than two vias can stand (0.18 mm at 0.5 ns against 0.55): the pass had no candidate."""
    for t_r in (0.1, 0.3, 0.5):
        f = _finding(t_r)
        assert RP.return_within_mm(1.035, 0.1, t_r, nearest=0.0) < 0.55
        d, pts = RV.best_spot(f, [(0.0, 0.0)], 50.0, lambda x, y: True, 0.225, 0.225, 0.7)
        assert len(pts) == 1 and abs(d - 0.55) < 1e-9
        assert RP.dv_at(f, 50.0) - RP.dv_at(f, d) > RP.DV_INFO
    # nothing to win: a return already next to it, or a slow edge
    assert RV.best_spot(_finding(0.5), [(0.0, 0.0)], 0.6, lambda x, y: True, 0.225, 0.225, 0.7) == (None, [])
    assert RV.best_spot(_finding(100.0), [(0.0, 0.0)], 5.0, lambda x, y: x > 4.0, 0.225, 0.225, 0.7)[0] > 4.0
    # a crowded spot: a farther via while it still helps
    d, pts = RV.best_spot(_finding(0.5), [(0.0, 0.0)], 50.0, lambda x, y: x > 3.0, 0.225, 0.225, 0.7)
    assert 3.0 < d < 4.0


def test_a_pair_gets_a_mirrored_set_or_nothing():
    legs = [(0.0, 0.0), (0.8, 0.0)]
    f = _finding(0.1, 0.3, pair_pitch_mm=0.8)

    def check(legal):
        d, pts = RV.best_spot(f, legs, 50.0, legal, 0.225, 0.225, 0.7)
        if pts:
            a, b = (min(math.dist(leg, p) for p in pts) for leg in legs)
            assert abs(a - b) < 1e-9 and abs(a - d) < 1e-9
            mirror = {(round(0.8 - x, 6), round(y, 6)) for x, y in pts}
            assert mirror == {(round(x, 6), round(y, 6)) for x, y in pts}
        return pts
    assert len(check(lambda x, y: True)) == 1                       # on the bisector: one via serves both legs
    assert len(check(lambda x, y: abs(x - 0.4) > 0.5)) == 2         # the middle is blocked
    assert check(lambda x, y: x < 0.3) == []                        # only one side is free: no lopsided via


def test_a_mirrored_set_is_one_journal_entry(tmp_path, monkeypatch):
    src = tmp_path / "in.kicad_pcb"
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        shutil.copy2(DATA / f"fixture{ext}", src.with_suffix(ext))
    ids = [f"{i}1111111-1111-1111-1111-111111111111" for i in (1, 2)]
    vias = [("GND", 10.0 + 2 * i, 10.0, 0.6, 0.3, u, False) for i, u in enumerate(ids)]
    rows = [dict(via="other", net="X", ref_net="GND", dv=0.02, within_mm=1.5, unfixed="no spot"),
            dict(via="sigvia", net="P", pair_net="N", ref_net="GND", dv=0.02, within_mm=1.5, uuid=ids[0], uuid2=ids[1])]
    monkeypatch.setattr(RV, "plan", lambda path, opts=None, log=print: (vias, rows, dict(summary={})))
    rep = RV.run(src, tmp_path / "out.kicad_pcb", workdir=tmp_path / "wd", gate=False, log=lambda *a: None)
    (e,) = rep["_entries"]
    assert set(e.after) == set(ids) and rep["unfixed"] == 1
