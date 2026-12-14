# SPDX-License-Identifier: GPL-3.0-or-later
"""host_front.export_load refines the export grid to convergence, bounded only by available memory."""
from types import SimpleNamespace as NS

import pytest

from haslam.board import kicad_file
from haslam.route import critical_recheck
from haslam.stage import broadband, cells, cycle, cycle_export, host_front, options, thermal


def point(pitch, loss, rise):
    return dict(state="conditional", pitch_mm=pitch, output_A=2., input_A=1.1, terminals={}, switching_Hz=1e6,
                duty=.55, ripple_pp_A=.2, high_parts=[], junction_C=25.+rise, peak_rise_K=rise,
                conversion_loss_W=loss, packages={"U1": dict(junction_C=25.+rise)},
                barrels=dict(state="no_barrels", unresolved_nets=[], sections=[]))


@pytest.fixture
def solver(monkeypatch, tmp_path):
    """A mocked export whose loss and junction rise converge geometrically with the pitch."""
    path = tmp_path/"board.kicad_pcb"
    path.write_bytes(b"board")
    board = NS(outline=[__import__("shapely").box(0, 0, 10, 5)], stackup=NS(copper=["F.Cu", "B.Cu"]))
    calls, memory = [], dict(VmRSS=100, VmHWM=1100, MemAvailable=10**9)
    monkeypatch.setattr(kicad_file, "load", lambda p: board)
    monkeypatch.setattr(critical_recheck, "fills_of", lambda p: {})
    monkeypatch.setattr(options, "operating_facts", lambda p: {})
    monkeypatch.setattr(thermal, "package_plan", lambda b, f: dict(cells=[dict(**{"class": "buck"})], ambient=25.))
    monkeypatch.setattr(cells, "_operating_point", lambda *a: dict(t_i=1e-8))
    monkeypatch.setattr(cycle, "device", lambda *a: None)
    monkeypatch.setattr(broadband, "_memory_kB", lambda key: memory[key])
    monkeypatch.setattr(broadband, "_reset_peak", lambda: None)
    monkeypatch.setattr(host_front, "_EXPORTS", {})

    class Export:
        def __init__(self, board, fills, cell, plan, *, feed, load, split, pitch, budget, sheet_pitch):
            # the heat grid gets exactly the cells of its pitch; the sheet shares the pitch
            assert budget == -(-10//pitch)*-(-5//pitch)*2 and sheet_pitch == pitch
            self.pitch = pitch

        def solve(self, plan, op, dev):
            calls.append(self.pitch)
            return point(self.pitch, 1.+self.pitch, 40.*(1+self.pitch))
    monkeypatch.setattr(cycle_export, "Export", Export)
    return NS(path=path, calls=calls, memory=memory)


def run(s, start=1.):
    return host_front.export_load(s.path, feed={"J1.1": 1.}, load={"J2.1": 1.}, split={}, start_mm=start)


def test_halves_until_loss_and_junction_change_below_tol(solver):
    result = run(solver)
    record = result["resolution"]
    assert record["state"] == "converged" and record["change"] < broadband.TOL
    pitches = [lv["pitch_mm"] for lv in record["levels"]]
    assert pitches == [2.**-k for k in range(len(pitches))]
    # the level before the last had not converged: the stop is the first level under TOL
    assert record["levels"][-2].get("change", 1.) >= broadband.TOL
    # the summary is over the converged pair (the last two levels)
    assert result["metrics"]["export_conversion_loss_W"] == 1.+pitches[-2]
    assert solver.calls == pitches
    # a repeated call on the same board content reuses every level
    assert run(solver)["resolution"]["levels"] == record["levels"] and solver.calls == pitches


def test_stops_where_the_next_level_would_not_fit(solver, monkeypatch):
    # each level measures 1000 kB, so the next needs 4000 kB: room for the second level, not the third
    calls, asked = solver.calls, []

    def avail(key):
        if key == "MemAvailable":
            asked.append(key)
            return 4001 if len(asked) == 1 else 3999
        return solver.memory[key]
    monkeypatch.setattr(broadband, "_memory_kB", avail)
    record = run(solver)["resolution"]
    assert record["state"] == "memory_bound" and record["next_need_kB"] == 4000 and record["available_kB"] == 3999
    assert [lv["pitch_mm"] for lv in record["levels"]] == [1., .5] and calls == [1., .5]


def test_no_second_level_is_no_evidence(solver):
    solver.memory["MemAvailable"] = 10
    with pytest.raises(ValueError, match="no independent thermal refinement"):
        run(solver)


def test_incomparable_levels_do_not_converge():
    a = point(1., 1., 40.)
    b = dict(point(.5, 1., 40.), packages={})
    assert host_front._export_change(a, b, 25.) is None
    assert host_front._export_change(a, point(.5, 1., 40.), 25.) == 0.
