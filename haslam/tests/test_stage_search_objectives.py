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


def test_stage_quotes_share_one_refill_with_separate_cell_facts(monkeypatch, tmp_path):
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.route import critical_recheck
    from haslam.stage import alone

    path = Path(__file__).resolve().parents[2] / "tools/research/elastic/stage_synth.py"
    spec = spec_from_file_location("stage_synth", path)
    stage = module_from_spec(spec)
    spec.loader.exec_module(stage)
    board, refills, quotes = object(), [], []
    copper = {}
    cells = [{"id": "first"}, {"id": "second"}]
    monkeypatch.setattr(kicad_file, "load", lambda _: board)
    monkeypatch.setattr(brief, "build", lambda *_args, **_opts: {"structures": cells})
    monkeypatch.setattr(alone, "port_facts", lambda _board, cell, _facts: ({"cell": cell["id"]}, []))

    def refill(path):
        refills.append(path)
        return copper

    def quote(row, cell, facts, *, board, fills):
        quotes.append((cell["id"], facts["cell"], board, fills))
        row.update(quote={"state": "ok"}, quote_W=0.1)

    monkeypatch.setattr(critical_recheck, "fills_of", refill)
    monkeypatch.setattr(stage, "quote", quote)
    pcb = tmp_path / "stage.kicad_pcb"
    assert list(stage.measured_quotes(pcb, ["first", "second"], None, "drc")) == ["first", "second"]
    assert refills == [pcb]
    assert quotes == [("first", "first", board, copper), ("second", "second", board, copper)]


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
