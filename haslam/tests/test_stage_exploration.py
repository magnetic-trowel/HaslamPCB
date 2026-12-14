# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from haslam.stage import exploration as ex
from haslam.stage import feedback
from test_stage_feedback import sample


def stage():
    m = sample()
    m.update(
        cells=["switch"],
        anchor={},
        parts={},
        lanes={},
        copper=[],
        vias=[],
        zone_objects=[],
        verification="isolated_refill",
        interface_complete=True,
    )
    m["ports"][0]["pads"] = ["U.1"]
    m["thermal"]["pitch_mm"] = 0.4
    row = m["output_stress"]["results"][0]
    row["terminal"] = [["U.1"]]
    row["cases"] = [dict(row, injection={"U.1": 1.2})]
    return m


def moves(m, cells):
    if len(m["copper"]) < 2:
        yield ("grow", ("out",), 1.25, None)


def fine(a, b, record):
    record.update(fine_before={"pitch_mm": 0.2}, fine_after={"pitch_mm": 0.2})


def trap(pair, move, i, row):
    m, path = deepcopy(pair)
    m["copper"].append(i)
    m["thermal"]["peak_rise_K"] = 65 if path == 0 else 54
    return m, path + 1


def run(evaluate=trap, confirm=fine, **kw):
    return ex.search(
        (stage(), 0),
        evaluate,
        [],
        6,
        kw.pop("expired", lambda: False),
        confirm,
        config=kw.pop("config", ex.Config()),
        context="fixed",
        propose=moves,
        **kw
    )


@pytest.mark.parametrize("policy", ["beam", "repair"])
def test_two_step_trap_and_determinism(policy, monkeypatch):
    monkeypatch.setattr(feedback, "proposals", moves)
    assert feedback.search((stage(), 0), trap, [], 6, lambda: False, fine)[0][1] == 0
    result, log = run(config=ex.Config(policy=policy), clock=lambda: 0)
    assert result[1] == 2
    assert log[0]["rejection"] == "peak_rise_K regression"
    assert log[1]["parent"] == 1 and log[1]["incumbent"] == 2
    assert (result, log) == run(config=ex.Config(policy=policy), clock=lambda: 0)


@pytest.mark.parametrize(
    "problem",
    ["open", "missing", "duplicate", "changed", "pending", "nan", "unauthorized"],
)
def test_invalid_shortcuts(problem):
    def evaluate(pair, move, i, row):
        m, path = pair
        if problem == "duplicate":
            return pair
        m["copper"].append(i)
        m["thermal"]["total_W"] = 0.001
        if problem == "open":
            m["output_stress"]["results"].clear()
        elif problem == "missing":
            del m["thermal"]["peak_rise_K"]
        elif problem == "changed":
            m["ports"][0]["current_A"] = 0
        elif problem == "pending":
            row["obligations"] = ["out"]
        elif problem == "nan":
            m["thermal"]["total_W"] = float("nan")
        elif problem == "unauthorized":
            raise ValueError("locked obstacle")
        return m, 1

    result, log = run(evaluate)
    assert result == (stage(), 0)
    assert len(log) == 1 and log[0]["rejection"]


def test_late_solve_and_memory(monkeypatch):
    late = [False]

    def slow(*args):
        late[0] = True
        return trap(*args)

    result, log = run(slow, expired=lambda: late[0])
    assert result[1] == 0 and "Timeout" in log[0]["rejection"]
    assert log[-1]["stop"] == "deadline"

    # Each trial holds 1 GB more of 2.5 GB: after two trials 0.5 GB is left, too little for a third.
    from haslam.physics import memory as mem

    held = [0.0]
    monkeypatch.setattr(mem, "plan_bytes", lambda: 2.5e9 - held[0])

    def grow(*args):
        held[0] += 1e9
        return trap(*args)

    result, log = run(grow, memory=lambda: held[0])
    assert len(log) == 2 and "another exploration trial" in log[-1]["stop"]
    monkeypatch.setattr(mem, "plan_bytes", lambda: None)
    assert len(run(grow, memory=lambda: held[0])[1]) > 1
    assert run(config=ex.Config(solves=1))[0][1] == 0


def test_fine_rollback_after_first_gain():
    def gain(pair, move, i, row):
        m, path = pair
        m["thermal"]["peak_rise_K"] -= 1
        m["copper"].append(i)
        return m, path + 1

    def check(a, b, record):
        fine(a, b, record)
        if b[1] == 2:
            return "fine-grid regression"

    result, log = run(gain, check)
    assert result[1] == 1 and result[0]["thermal"]["peak_rise_K"] == 59
    assert log[-1]["incumbent"] == 1
    assert run(gain, lambda *args: None)[0][1] == 0


def test_context_and_per_terminal_regression():
    m = stage()
    assert ex.geometry(m, "a") != ex.geometry(m, "b")
    trial = deepcopy(m)
    trial["thermal"]["total_W"] -= 0.02
    trial["output_stress"]["results"][0]["cases"][0]["rise_K"] += 2
    assert ex.verdict(m, trial) == "terminal regression"


def test_partial_repair_keeps_the_next_retry():
    m = stage()
    m["thermal"]["high_parts"] = ["U"]
    m["output_stress"]["results"][0]["over_limit"] = True

    def proposals(module, cells):
        if not module["copper"]:
            yield ("invalid", (), 1.0, None)
            yield ("launch", ("out",), 1.0, None)
            yield ("decoy", (), 1.0, None)
        elif len(module["copper"]) == 1:
            yield ("spread", (), 1.0, {"layer": "F.Cu"})

    def evaluate(pair, move, i, record):
        mod, path = pair
        if move[0] == "spread":
            record["blocked"] = ["out"]
            raise ValueError("blocked")
        if move[0] == "invalid":
            raise ValueError("open")
        mod["copper"].append(i)
        mod["output_stress"]["results"][0]["over_limit"] = False
        if move[0] == "infill":
            mod["thermal"]["high_parts"] = []
        return mod, path + 1

    result, steps = ex.search(
        (m, 0),
        evaluate,
        [],
        4,
        lambda: False,
        fine,
        config=ex.Config(),
        context="same",
        propose=proposals,
    )
    assert [r["kind"] for r in steps] == ["invalid", "launch", "spread", "infill"]
    assert steps[1]["incumbent"] == 0 and result[1] == 2


def test_drc_and_mesh_fail_closed():
    def invalid(pair, move, i, record):
        record["drc"] = {"unconnected": 1}
        return trap(pair, move, i, record)

    assert run(invalid)[1][0]["rejection"] == "ValueError: failed DRC"

    def coarse(a, b, record):
        record.update(fine_before={"pitch_mm": 0.4}, fine_after={"pitch_mm": 0.4})

    assert run(confirm=coarse)[0][1] == 0
