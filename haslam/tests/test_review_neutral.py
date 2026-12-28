# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
from hashlib import sha256

import pytest

from haslam.review.dc import Snapshot
from haslam.review.neutral import to_kicad


def fixture(net="V"):
    return dict(schema="haslam.review.board/1", units="mm",
                layers=[dict(name=name, copper_mm=.035) for name in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")],
                dielectrics=[dict(gap_mm=.48, er=4.5)]*3,
                pads=[dict(ref=ref, pin="1", layer="F.Cu", net=net, at=[x, 0], size=[1, 1], shape="rect")
                      for x, ref in [(0, "J1"), (11, "J2")]],
                tracks=[dict(net=net, layer="F.Cu", start=[0, 0], end=[11, 0], width=.5, locked=True)],
                vias=[])


def test_snapshot_preserves_stack_and_untrusted_names(tmp_path):
    net = 'A" )(segment (net "B")) \\ Ω'
    p = tmp_path/"snapshot.json"
    raw = json.dumps(fixture(net)).encode()
    p.write_bytes(raw)
    b = Snapshot(p)
    assert b.board.stackup.gaps == [.48]*3
    assert b.thickness["In1.Cu"] == .035
    assert len(b.board.tracks) == 1 and b.board.tracks[0].locked
    result = b.solve(net, {"J1.1": 1, "J2.1": -1})
    assert result["loss_W"] == pytest.approx(1.72e-5*10/(.5*.035))
    assert b.saved.board_sha256 == sha256(raw).hexdigest()
    assert p.read_bytes() == raw and list(tmp_path.iterdir()) == [p]


def test_saved_hole_and_blind_via(tmp_path):
    spec = fixture()
    spec["fills"] = [dict(net="G", layer="B.Cu", ring=[[0, 0], [8, 0], [8, 4], [0, 4]],
                          holes=[[[1, 1], [1, 2], [2, 2], [2, 1]]])]
    spec["vias"] = [dict(net="V", layers=["F.Cu", "In1.Cu"], size=.8, drill=.3, at=[5, 0])]
    p = tmp_path/"board.json"
    p.write_text(json.dumps(spec))
    b = Snapshot(p)
    assert b.fills["G"]["B.Cu"][0].area == pytest.approx(31)
    assert b.zones["G"] == {"saved_unverified"}
    assert b.board.vias[0].layers == ["F.Cu", "In1.Cu"]


def test_reject_unsupported_neutral():
    with pytest.raises(ValueError, match="duplicate"):
        to_kicad(b'{"schema":1,"schema":2}')
    for bad in [dict(units="mil"), dict(schema="other"), dict(keepout=[]), dict(layers=[]),
                dict(pads=[{**fixture()["pads"][0], "shape": "custom"}]),
                dict(tracks=[{**fixture()["tracks"][0], "width": float("nan")}]),
                dict(tracks=[{**fixture()["tracks"][0], "layer": "other"}]),
                dict(vias=[dict(net="G", layers=["F.Cu", "In1.Cu"], size=.5, drill=.8, at=[0, 0])])]:
        with pytest.raises(ValueError):
            to_kicad(json.dumps({**fixture(), **bad}).encode())
