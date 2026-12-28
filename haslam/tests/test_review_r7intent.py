# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review import intent
from haslam.review.actions import compact
from haslam.review.dc import Snapshot
from haslam.review.__main__ import inspect
from haslam.review.neutral import to_kicad
from test_review_neutral import fixture


def rect(x, y, w=2, h=2):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def board(tmp_path, native=False, side="B"):
    b = fixture()
    b.update(outline=rect(-5,-5,25,16), components=[
        dict(ref="J1", side="B", at=[0,0], angle_deg=90, locked=True, courtyard=rect(-1,-1)),
        dict(ref="H1", side=side, at=[4,3], angle_deg=180, courtyard=rect(3,2))],
        keepouts=[dict(layer="B.Cu", owner="J1", forbid=["footprints"], ring=rect(-1,-1,7,6))])
    b["pads"][0].update(layer="B.Cu", at=[0,.25])
    raw = json.dumps(b).encode()
    path = tmp_path/("board.kicad_pcb" if native else "board.json")
    path.write_bytes(to_kicad(raw).encode() if native else raw)
    return Snapshot(path)


evidence = dict(source="assembly drawing", confidence="declared")


parametrize = pytest.mark.parametrize


@parametrize("native", [True, False])
@parametrize("side", ["F","B"])
def test_rotated_owner_keepout_and_orientation(tmp_path, native, side):
    snap = board(tmp_path, native, side)
    result = intent.inspect(snap, dict(orientation={"H1":dict(side="F", angle_deg=-180, **evidence)}))
    json.dumps(result, allow_nan=False)
    assert result["overview"]["locked"] == ["J1"]
    assert result["overview"]["no_pads"] == ["H1"]
    assert result["overview"]["bounds_mm"] == (-5,-5,20,11)
    parts = {p["ref"]: p for p in result["parts"]}
    assert parts["J1"]["pads"][0]["xy_mm"] == pytest.approx([0,.25])
    assert parts["J2"]["pose"] is None
    assert parts["J2"]["extent_source"] == "fallback"
    conflicts = result["preflight"]["conflicts"]
    if side == "B":
        orientation, keepout = conflicts
        assert orientation["kind"] == "orientation"
        assert keepout["blocker"] == "H1" and keepout["mm2"] == pytest.approx(4)
        assert keepout["owner"] == parts["J1"]["uuid"]
    else:
        assert not conflicts


@parametrize("kind", ["fingers","plug","hardware","thermal","antenna"])
def test_access_blocked_and_clear(tmp_path, kind):
    snap = board(tmp_path, side="F")
    for x in [3,7]:
        item = dict(kind=kind, ref="J1", side="F", ring=rect(x,2), **evidence)
        pre = intent.inspect(snap, {"access":[item]})["preflight"]
        if x == 3:
            assert pre["conflicts"][0]["blocker"] == "H1"
        else:
            assert not pre["conflicts"]


def test_scenarios_and_actions(tmp_path):
    snap = board(tmp_path)
    run = dict(loads={"V":{"J1.1":2, "J2.1":-2}}, duty=.25, **evidence)
    report = inspect(snap, {})
    report["inspect"] = intent.inspect(snap, {"scenarios":{"run":run}})
    view = compact(report, limit=1)["inspect"]
    assert view["scenarios"] == ["run"] and not report["results"]
    assert view["conflicts_count"] == 1 and len(view["unresolved"]) == 1
    for invalid in [dict(duty=2), dict(source=""), dict(confidence="certain"),
                    dict(loads={"V":{"J1.1":1, "X.1":-1}}), dict(loads={"V":{"J1.1":1}})]:
        with pytest.raises(ValueError):
            intent.inspect(snap, {"scenarios":{"bad":{**run, **invalid}}})


def test_actions_retain_return_gap_and_signed_coupling(tmp_path, capsys):
    from haslam.review.__main__ import main
    from test_review_dc import pcb, track
    from test_review_loops import branch, rect as loop
    path = pcb(tmp_path, branch("P", 0)+branch("G", 3)+branch("S", 6)
               +track(-1, 6, 1., layer="B.Cu", net="R"))
    checks = tmp_path/"checks.json"
    checks.write_text(json.dumps(dict(
        returns={"P":dict(reference="R", layers={"F.Cu":"B.Cu"})},
        loops={"shared":dict(drive=loop("P","G"), receiver=loop("S","G"), current_A=-2, di_dt_A_per_s=1e6)})))
    assert not main([str(path), "--inspect", "--checks", str(checks), "--actions", "--refine"])
    output = json.loads(capsys.readouterr().out)
    rows = {r["kind"]:r for r in output["findings"]}
    assert rows["returns"]["longest_gap"]["length_mm"] == pytest.approx(4.5)
    shared = rows["loops"]
    assert shared["shared_V"] < 0 and shared["mesh"]["shared_V"] < 0
    assert shared["magnetic_V"] == pytest.approx(shared["mutual_nH"]*.001)
    assert "inspect" in output
