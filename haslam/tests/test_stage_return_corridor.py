# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Obj

import pytest

from haslam.stage import feedback
from haslam.stage.return_corridor import releasable, residuals


def module(*flags):
    paths = [
        dict(net=str(i), state="nominal", load_A=2, rise_K=15 if hot else 1,
             terminal=["left", "right"], over_limit=hot)
        for i, hot in enumerate(flags)
    ]
    return (dict(phase_stress=dict(results=paths), dc_screen=dict(results=[]),
                 output_stress=dict(results=[])), "file")


def test_only_residual_overloads_after_matched_gain():
    before = module(True, True)
    after = module(False, True)
    row = dict(kind="extend", rejection="no finite coupled estimate", step=3, nets=["0"])
    moves = list(residuals(before, after, row))
    assert [m[3]["strategy"] for m in moves] == ["reuse_area", "move_stubs"]
    assert all(m[1] == ("1",) and m[3]["parent"] is after for m in moves)
    assert not list(residuals(before, before, row))
    assert not list(residuals(before, module(False), row))
    assert not list(residuals(module(True, False), after, row))
    assert not list(residuals(before, after, dict(row, kind="joint")))
    assert not list(residuals(before, after, dict(row, rejection="lost path")))


def test_displacement_requires_a_single_unlocked_surface_stub():
    nets = "abcdefghij"
    board = Obj(
        footprints=[Obj(pads=[Obj(net=n) for n in nets + "b"])],
        tracks=[Obj(net=n, layer="back" if n == "c" else "front", width=.25,
                    uuid=n if n != "j" else None, locked=n == "d") for n in nets],
        vias=[Obj(net="e")],
        zones=[Obj(net="f", name="plane", locked=False, footprint=False)],
    )
    ports = [dict(net=n, port=dict(layer="front", w_mm=.2)) for n in nets]
    assert releasable(board, [dict(gnd="g", sw="h")], ports, [dict(net="i")]) == {"a": .25}
    ports[0]["port"]["current_A"] = -.1
    assert not releasable(board, [dict(gnd="g", sw="h")], ports, [dict(net="i")])


def test_pending_displacement_cannot_win_or_seed_the_next_attempt():
    seed = module(True)
    def evaluate(parent, move, i, row):
        assert parent is seed
        row["obligations"] = ["stub"]
        return module(False)
    moves = [("joint", ("0",), 1., None)] * 2
    best, log = feedback.search(seed, evaluate, [], 2, lambda: False,
                                options_for=lambda _: iter(moves))
    assert best is seed
    assert [r["rejection"] for r in log] == ["ValueError: pending reroute"] * 2


def test_profile_retry_charged_to_original_incumbent():
    seed = module(True)
    def option(margin):
        return ("neck", ("0",), 1., dict(margin_mm=margin))
    def evaluate(parent, move, i, row):
        assert parent is seed
        if not i:
            row.update(retry_profile=option(.2), foreign_losses=["return"])
        raise ValueError("regression")
    planner = lambda parent, cells: [option(.1)]
    _, log = feedback.search(seed, evaluate, [], 2, lambda: False, planner=planner)
    assert [x["neck"]["margin_mm"] for x in log] == [.1, .2]
    with pytest.raises(ValueError, match="single"):
        feedback.search(seed, evaluate, [], 2, lambda: False, planner=planner,
                        options_for=lambda _: iter(()))
