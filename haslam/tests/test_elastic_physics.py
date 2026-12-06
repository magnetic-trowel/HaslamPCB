# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.physics: place_terms on the engine's bodies (no KiCad; the buck fixture of the physics tests)."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).parent))
from place_terms_fixtures import buck_board  # noqa: E402

from haslam.elastic import physics as PH  # noqa: E402
from haslam.elastic import relax as R  # noqa: E402
from haslam.elastic.model import Body, Design, NetSpec, PadShape  # noqa: E402
from haslam.physics.place_terms import Terms  # noqa: E402


def _design(board, at_board=True):
    """Bodies from the board's footprints (pads as boxes in the library frame), at their board poses."""
    bodies, uuids, nets = [], {}, {}
    for f in board.footprints:
        pads = [PadShape(f.ref, p.number, p.net or "", box(p.lx - p.size[0] / 2, p.ly - p.size[1] / 2,
                                                         p.lx + p.size[0] / 2, p.ly + p.size[1] / 2), ("F.Cu",))
                for p in f.pads]
        b = Body(f.ref, (f.ref,), pads, f.courtyard[0], part_poses={f.ref: (0.0, 0.0, 0.0, "F")})
        if at_board:
            b.x, b.y, b.theta, b.side = f.x, f.y, f.rot, f.side
        bodies.append(b)
        uuids[f.ref] = f.uuid
    for bi, b in enumerate(bodies):
        for pi, p in enumerate(b.pads):
            if p.net:
                nets.setdefault(p.net, NetSpec(p.net, 0.2, 0.2, 0.2, pins=[])).pins.append((bi, pi))
    ol = board.outline[0]
    return Design(bodies=bodies, nets=nets, outline=ol, layers=["F.Cu", "B.Cu"], uuids=uuids)


@pytest.fixture(scope="module")
def buck():
    return buck_board()


def test_bridge_matches_terms_at_board_poses(buck):
    b, brief = buck
    d = _design(b)
    ph = PH.Physics(d, brief=brief, board=b)
    poses = {f.uuid: (f.x, f.y, f.rot, f.side) for f in b.footprints}
    ref = Terms(b, brief)
    assert ph.total(d) == pytest.approx(ref.total(poses), rel=1e-9)
    assert ph.summary(d)["over"] == sum(1 for r in ref.breakdown(poses) if r["util"] > 1)


def test_delta_matches_total_difference(buck):
    b, brief = buck
    d = _design(b)
    ph = PH.Physics(d, brief=brief, board=b)
    X = np.array([(q.x, q.y, math.radians(q.theta)) for q in d.bodies] + [(0.0, 0.0, 0.0)])
    i = [q.name for q in d.bodies].index("C2")
    Y = X.copy()
    Y[i, 0] += 3.0
    Y[i, 2] += math.pi / 2
    dlt = ph.delta(d, X, [i], Y)
    t0 = ph.drive_total(d, X)
    t1 = ph.drive_total(d, Y)
    assert dlt == pytest.approx(t1 - t0, rel=1e-6, abs=1e-9)


def test_module_part_pose_matches_body_part_pose():
    b = Body("M", ("A", "B"), [], box(-1, -1, 1, 1), x=3.0, y=4.0, theta=30.0, side="B",
             part_poses={"A": (1.0, 2.0, 90.0, "F"), "B": (-1.0, 0.5, 0.0, "B")})
    for r in ("A", "B"):
        got, want = PH.Physics.part_pose(b, r, b.x, b.y, b.theta), b.part_pose(r)
        assert got[:3] == pytest.approx(want[:3])
        assert got[3] == want[3]


def test_refresh_keep_tension_order(buck):
    b, brief = buck
    d = _design(b)
    i_r1 = [q.name for q in d.bodies].index("R1")
    # put the sense divider on the switch node
    l1 = d.bodies[[q.name for q in d.bodies].index("L1")]
    for name in ("R1", "R2"):
        q = d.bodies[[x.name for x in d.bodies].index(name)]
        q.x, q.y = l1.x - 4.9, l1.y + 3.0 + (0 if name == "R1" else 1.5)
    ph = PH.Physics(d, brief=brief, board=b)
    assert not ph.on["keep"]                     # off by default (module docstring); the mechanism still works
    ph.on["keep"] = True
    ph.refresh(d, tension_len=100.0)
    assert ph.weight == pytest.approx(100.0 / ph.nstruct)
    assert ph.util["victim:analog:SENS"] > 1
    assert any(k[0] == i_r1 for k in ph.keep)
    for a, _la, bb, _lb, need, sid, _u in ph.keep:
        assert need > 0 and sid.startswith("victim")
    assert len(ph.order) == 1                    # J1 -> D1 -> U1
    # a hot loop's connections get a multiplier; others of a hot net fall back to 1
    assert ph.net_mult
    assert ph.tension_of("UNRELATED", 0, 1, 3.0) == 3.0


def test_relax_with_physics_lowers_the_score(buck):
    b, brief = buck
    d = _design(b, at_board=False)
    ph = PH.Physics(d, brief=brief, board=b)
    R.seed(d, seed=0)
    R.relax(d, seed=0, final=True)
    t_off = ph.total(d)
    d2 = _design(b, at_board=False)
    ph2 = PH.Physics(d2, brief=brief, board=b)
    d2.physics = ph2
    R.seed(d2, seed=0)
    r = R.relax(d2, seed=0, final=True)
    assert r["legal"]
    assert "physics" in r
    assert ph2.total(d2) < t_off
    assert ph2.order_violations(d2) == 0


def test_attach_failure_is_off(buck):
    b, _brief = buck
    d = _design(b)
    d.source = "nowhere.kicad_pcb"
    assert PH.attach(d, log=lambda s: None) is None          # the board does not load: physics off, run goes on
    assert d.physics is None


def test_local_keep_moves_only_small_victims(buck):
    """KEEP_MODE local: every keep-away's victim is a small part, needs stop at KEEP_LOCAL beyond the present
    distance, and far needs list the victim for turns and swaps."""
    b, brief = buck
    d = _design(b)
    l1 = d.bodies[[q.name for q in d.bodies].index("L1")]
    for name in ("R1", "R2"):
        q = d.bodies[[x.name for x in d.bodies].index(name)]
        q.x, q.y = l1.x - 4.9, l1.y + 3.0 + (0 if name == "R1" else 1.5)
    ph = PH.Physics(d, brief=brief, board=b)
    ph.on["keep"] = True
    ph.refresh(d, tension_len=100.0)
    assert PH.KEEP_MODE == "local"
    for a, la, bb, lb, need, sid, _u in ph.keep:
        assert len(d.bodies[a].pads) <= PH.KEEP_VICTIM_PADS
        pa, pb = d.bodies[a].to_board([la])[0], d.bodies[bb].to_board([lb])[0]
        assert need <= float(np.hypot(*(pa - pb))) + PH.KEEP_LOCAL + 1e-6
    assert ph.keep or ph.keep_victims
