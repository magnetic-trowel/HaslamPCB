# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Obj

import pytest
from shapely.geometry import box

from haslam.stage import pose_contacts as pc, pose_review


def test_offsets():
    p = Obj(original={"x": (1, 1, 90, "F")}, proposed={"x": (1, 3, 90, "F")})
    assert pc.offsets(p, [1, 1], [-1, 0, 1]) == [(2, 2), (0, 2), (-2, 2)]
    with pytest.raises(ValueError):
        pc.offsets(p, [-1], [1])
    p.proposed["x"] = (1, 3, 0, "F")
    with pytest.raises(ValueError):
        pc.offsets(p, [1], [1])


def test_probe(monkeypatch):
    def footprint(name, x):
        return Obj(side="F", on_board=True, uuid=name, x=x,
                   pads=[Obj(net=n, uuid=n, kind="smd", drill=None, layers=["F.Cu"]) for n in "ab"])
    fixed, move = footprint("fixed", 0), footprint("move", 2)
    board = Obj(footprints=[fixed, move], stackup=Obj(copper=["F.Cu"], cu_thickness=[.035]))
    fills = {n: {"F.Cu": [box(0, 0, 5, 1)]} for n in "ab"}
    monkeypatch.setattr(pc, "pad_poly", lambda f, p, l: box(f.x, 0, f.x+1, 1))
    anchors = {n: ("fixed", n) for n in "ab"}

    def rank(banks, poses, root, cases, refine):
        assert len(banks) == 2 and refine == 1 and cases[0][0] == [1.]
        return {k: dict(change_W=[-k[0]*1e-6]) for k in poses}
    opts = dict(permissions={}, amps=1., specific=5e-5, pitches=[.25, .125],
                translations=lambda b, f, m, keys, **kw: {k: k[0] > 1 for k in keys},
                sheet=lambda *args, pitch_mm, **kw: Obj(n=int(1/pitch_mm), tags=[0, 1]),
                bank=lambda *args, **kw: Obj(add_mask=lambda *a: None), rank=rank)
    args = board, fills, move, anchors, [(1, 0), (2, 0)]
    result = pc.sweep(*args, **opts)
    assert result["order"] == [(1, 0), (0, 0)] and not result["verified"]
    assert result["grids"][1]["nodes"] == [8, 8]
    result["grids"][1]["change_W"][1, 0] = 1e-6
    assert pc.consensus([result])[0] == (0, 0)
    opts["pitches"] = [.25, .24]
    with pytest.raises(ValueError, match="stalled"):
        pc.sweep(*args, **opts)
    anchors.pop("a")
    with pytest.raises(ValueError, match="fixed contact"):
        pc.sweep(*args, **opts)


def test_multi_layer_audit():
    fills = {"v": {"a": [], "b": []}, "g": {"a": []}}
    changes = {("v", "a"): (0, 4), ("v", "b"): (0, 2), ("g", "a"): (0, 0)}
    def check(keys):
        return pose_review.refill_changes(fills, fills, targets=keys, audit=lambda *a: (4, 2, changes))
    keys = [("v", "a"), ("v", "b")]
    assert check(keys)["intended_mm2"] == 6 and not check(keys)["retain_control"]
    assert check(keys[:1])["other_mm2"] == 2 and check(keys[:1])["retain_control"]
    changes["v", "a"] = (.00001, 4)
    assert check(keys)["retain_control"]
    changes.pop(("g", "a"))
    with pytest.raises(ValueError, match="incomplete"):
        check(keys)


def test_exit_pair(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/elastic"))
    import stage_exit_trials as trials
    def module(n):
        return dict(name=n, cells=[n], parts={n: []}, anchor=n, ports=[dict(net=n, current_A=1.)],
                    escapes=[dict(net=n, port=dict(current_A=1.))], verification="isolated_refill",
                    source=dict(board="a"), interface_complete=True, lanes=[], copper=[], vias=[], zone_objects=[])
    root, peer = module("a"), module("b")
    def trial(board, modules, seed):
        assert seed == 4 and modules[-1]["name"] == "b"
        if modules[0]["vias"]:
            raise ValueError("bad via")
        return dict(violations=0, unrouted=len(modules), overflow_mm=1., routing_mm=1.)
    monkeypatch.setattr(trials, "_trial", trial)
    offers = dict(moved=dict(root, lanes=[1]), failed=dict(root, vias=[1]),
                  foreign=dict(root, source=dict(board="b")),
                  changed=dict(root, escapes=[dict(net="a", port=dict(current_A=2))]))
    result = trials.compare("a", [root, peer], 0, offers, seed=4)
    arms = result["arms"]
    assert set(arms["release"]["held"]) == {"b"}
    assert arms["root"]["held"] != arms["moved"]["held"]
    assert arms["moved"]["delta_release"]["unrouted"] == 1
    assert all("failure" in arms[k] for k in ("changed", "foreign", "failed"))
    assert "variant" not in root and not result["verified"]


def test_reprice_exits(monkeypatch):
    from haslam.stage import wire, interface
    original = [dict(net="a", port=dict(current_A=-.1, design_current_A=2.0)),
                dict(net="b", port=dict(current_A=None))]
    def move(path, cells, full, checks, trial):
        assert trial[0]["port"]["current_A"] == 2.
        assert trial[1]["port"]["current_A"] is None
        trial[0] = dict(net="a", previous_port=trial[0]["port"], port=dict(current_A=2., w_mm=.45))
        return None, {}
    monkeypatch.setattr(wire, "movable_ports", move)
    def check(path, exits, fills):
        assert exits[0]["port"] == dict(w_mm=.45, current_A=-.1, design_current_A=2.)
        assert exits[0]["previous_port"] == original[0]["port"]
    monkeypatch.setattr(interface, "_verify_ports", check)
    _, _, new = pc.reprice_exits(None, None, None, None, original)
    assert "w_mm" not in original[0]["port"] and new[1] == original[1]
    with pytest.raises(ValueError, match="ambiguous"):
        pc.reprice_exits(None, None, None, None, original*2)
    original[0]["port"]["design_current_A"] = float("nan")
    with pytest.raises(ValueError, match="invalid exit"):
        pc.reprice_exits(None, None, None, None, original)


def test_offer_only_complete_drives(monkeypatch):
    from haslam.stage import interface
    def check(*args, **kw):
        raise interface.WalledPorts({"a", "b"})
    monkeypatch.setattr(interface, "_verify_ports", check)
    exits = [dict(net=n, pads=[n+".1"]) for n in "ab"]
    def options(drivers):
        return dict(pc.exit_options(None, exits, {}, drivers))
    assert list(options({})) == ["local", "perimeter"]
    assert len(options({"a": ["a.1"], "b": ["b.2"]})) == 2
    opts = options({"a": ["a.1"], "b": ["b.1"]})
    assert len(opts) == 4 and opts["local-source"]["relocate"] == {"a", "b"}
    assert opts["perimeter-source"]["bypass"] == {"a": {"a.1"}, "b": {"b.1"}}
    monkeypatch.setattr(interface, "_verify_ports", lambda *a, **k: None)
    assert not options({})
