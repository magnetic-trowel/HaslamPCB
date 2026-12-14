# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/research/power/search.py objectives: values per fidelity, binding-limit margin, Pareto and dominance."""
import os
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
import search as S  # noqa: E402

OBJ = ["watts", "emission", "resources", "margin"]      # the parity study's objectives


def _elastic_stage_synth():
    path = Path(__file__).resolve().parents[2] / "tools/research/elastic/stage_synth.py"
    spec = spec_from_file_location("stage_synth", path)
    stage = module_from_spec(spec)
    spec.loader.exec_module(stage)
    return stage


def test_stage_quotes_share_one_refill_with_separate_cell_facts(monkeypatch, tmp_path):
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.route import critical_recheck
    from haslam.stage import alone

    stage = _elastic_stage_synth()
    board, refills, quotes = object(), [], []
    copper = {}
    cells = [{"id": "first"}, {"id": "second"}]
    monkeypatch.setattr(kicad_file, "load", lambda _: board)
    monkeypatch.setattr(brief, "build", lambda *_args, **_opts: {"structures": cells})
    monkeypatch.setattr(alone, "port_facts", lambda _board, cell, _facts: ({"cell": cell["id"]}, []))

    def refill(path):
        refills.append(path)
        return copper

    def quote(row, cell, facts, *, board, fills, refine=False):
        assert refine
        quotes.append((cell["id"], facts["cell"], board, fills))
        row.update(quote={"state": "ok"}, quote_W=0.1)

    monkeypatch.setattr(critical_recheck, "fills_of", refill)
    monkeypatch.setattr(stage, "quote", quote)
    pcb = tmp_path / "stage.kicad_pcb"
    assert list(stage.measured_quotes(pcb, ["first", "second"], None, "drc")) == ["first", "second"]
    assert refills == [pcb]
    assert quotes == [("first", "first", board, copper), ("second", "second", board, copper)]


def test_stage_trial_dedup_uses_realized_poses_and_copper_settings(monkeypatch):
    stage = _elastic_stage_synth()
    cell = {"id": "cell"}
    knobs = [dict(ind_dir=direction, n_vias=vias) for direction, vias in ((0, 12), (1, 12), (2, 12), (0, 8))]
    args = [("input", cell, k, f"trial-{i}", {}, None, "reference", {}, False)
            for i, k in enumerate(knobs)]

    def placement(_board, _cell, _info, k, _fills, _facts):
        return {"L1": (3.0, 4.0, 0.0, "B" if k["ind_dir"] == 2 else "F")}, {"unplaced": []}

    monkeypatch.setattr(S, "trial_placement", placement)
    unique, aliases = stage._trial_jobs(None, None, args, {})
    assert list(unique) == [0, 2, 3]
    assert aliases == {1: 0}


def test_interface_checks_reuse_exact_snapshots_and_invalidate_on_rule_change(tmp_path, monkeypatch):
    from haslam.stage import interface

    drcs, refills = [], []

    def check(board, report):
        drcs.append(board)
        Path(report).write_text("{}")
        return {"source": board.name, "violations": [], "unconnected_items": []}

    def refill(board):
        refills.append(board)
        return {}

    monkeypatch.setattr(interface.drc, "run", check)
    monkeypatch.setattr(interface, "fills_of", refill)
    checks = interface.InterfaceChecks()
    a, b = (tmp_path / f"{stem}.kicad_pcb" for stem in ("a", "b"))
    for p in (a, b):
        p.write_text("(kicad_pcb)")
        p.with_suffix(".kicad_dru").write_text("rules")
    assert checks.core_drc(a, a.with_suffix(".json")) == checks.core_drc(b, b.with_suffix(".json"))
    assert '"source": "b.kicad_pcb"' in b.with_suffix(".json").read_text()
    assert checks.fills(a) is checks.fills(b)
    assert len(drcs) == len(refills) == 1
    b.with_suffix(".kicad_dru").write_text("other rules")
    checks.core_drc(b, b.with_suffix(".json"))
    assert checks.fills(a) is not checks.fills(b)
    assert len(drcs) == len(refills) == 2


def test_margin_is_the_binding_limit_against_the_yardstick():
    u = {"overshoot": 3.0, "pickup": 0.2, "temp.junction": 0.5, "supply": 9.0}
    ref = {"overshoot": 4.0}                      # the human is over the line on overshoot: allowed up to 4
    assert S.margin_u(u, ref) == 0.75
    assert S.margin_u({}, ref) == 0.0
    assert S.yardstick_values(dict(cost_W=1.0, limit_u={"overshoot": 4.0, "supply": 2.0}))["margin"] == 1.0


def test_values_per_fidelity():
    full = dict(fidelity="full", cost_W=0.01, emission_u=2.0, margin_u=0.4, drc_excess=0, other_excess=0.0,
                resources=dict(objective_mm2=1.5))
    v, c, f = S.objective_values(full, OBJ)
    assert v == [0.01, 2.0, 1.5, 0.4] and c == [0.0, 0.0] and f == "full"
    v, c, f = S.objective_values(full, ["watts", "emission"])
    assert v == [0.01, 2.0]
    q = dict(quote_W=0.02, resources=dict(objective_mm2=0.7))
    v, c, f = S.objective_values(q, OBJ)
    assert f == "quote" and v == [0.02, S.UNKNOWN, 0.7, S.UNKNOWN] and c == [0.0, 0.0]
    v, c, f = S.objective_values(dict(drc_excess=3), OBJ)
    assert f == "none" and v == [S.FAILED[o] for o in OBJ] and c == [3.0, 1.0]


def test_nondominated_and_dominates():
    pts = [(1, 1, 5), (2, 2, 1), (2, 2, 6), (1, 1, 5)]
    assert S.nondominated(pts) == [0, 1, 3]
    ref = dict(watts=1.0, emission=1.0, resources=1.0, margin=1.0)
    assert S.dominates(dict(watts=0.9, emission=1.01, resources=1.0, margin=0.5), ref, OBJ, tol=0.02)
    assert not S.dominates(dict(watts=0.9, emission=1.0, resources=1.1, margin=0.5), ref, OBJ, tol=0.02)
    assert S.dominates(dict(watts=0.9), dict(watts=1.0, resources=None), OBJ) is None


def test_stage_internal_routing_demand_survives_dc_cancellation(monkeypatch):
    from types import SimpleNamespace as Obj
    from haslam.physics import feeds
    stage = _elastic_stage_synth()
    board = Obj(footprints=[Obj(ref="U1", pads=[Obj(number=i, net=n) for i, n in
                                                [(1, "sw"), (2, "sw"), (2, "sw"), (3, "out"), (4, "out")]])])
    monkeypatch.setattr(feeds, "pad_currents", lambda *_: {"U1.1": 2., "U1.2": -2., "U1.3": 2., "U1.4": -.5})
    assert stage.boundary_currents(board, {"U1"}, {"out"}, {}) == {"out": 1.5}
    assert stage.boundary_currents(board, {"U1"}, {"out"}, {}, include_internal=True) == {"sw": 2., "out": 1.5}
