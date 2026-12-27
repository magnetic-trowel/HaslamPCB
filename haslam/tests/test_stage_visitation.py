# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import json
from pathlib import Path

import pytest


@ pytest.fixture
def v(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import visitation22
    return visitation22


def save_history(v, root, count):
    rows = []
    for i in range(count):
        tag = "incumbent" if not i else f"p{i-1}"
        path = root / tag / "out.kicad_pcb"
        path.parent.mkdir()
        path.write_text(tag)
        rows.append(dict(tag=tag, parent=rows[-1]["tag"] if i else None, focus=None,
                         output=v.dispatch.digest(path), mechanical=dict(clear=True), seed=8+i-2 if i else 8,
                         retained=True, opens=0, errors=0, local={"growth":True} if i else None,
                         selected={"a":"a.module.json"}, axes={"loss.copper":1+i,"pickup.peak":4-i}))
    (root/"progress.json").write_text(json.dumps(dict(members=rows)))
    return rows


def test_no_future_information_or_counterfactual_production_writes(v, tmp_path, monkeypatch):
    rows = save_history(v, tmp_path, 3)
    original = deepcopy(rows)
    visits = []
    def generate(root, history, parent, info, seed):
        visits.append((len(history), seed, parent["tag"]))
        assert history == original[:len(history)]
        return dict(generated=False)
    monkeypatch.setattr(v, "generate", generate)
    choose = v.allocation.choose
    report = v.replay(tmp_path, proposals=True)
    assert v.allocation.choose is choose
    assert [x[:2] for x in visits] == [(2,8), (2,8), (3,9), (3,9)]
    assert report["turns"][0]["recorded"] == "p0"
    assert report["turns"][1]["recorded"] is None
    assert report["turns"][0]["off"]["projection"] is None
    assert report["turns"][0]["on"]["projection"]
    assert v.inputs(tmp_path) == original
    assert v.summary([report])["off_generated"] == 0
    assert not list(tmp_path.rglob("field.json"))


def test_missing_or_corrupt_history_is_not_a_real_visit(v, tmp_path):
    rows = save_history(v, tmp_path, 2)
    path = tmp_path / "p0"
    (path / "field.json").write_text(json.dumps(dict(key="a"*64)))
    with pytest.raises(ValueError, match="field replay"):
        v.field(tmp_path, rows[-1])
    (path / "field.json").write_text(json.dumps(dict(key="a"*64, status="unavailable",
            reason="no sensitive port pairs",output=rows[-1]["output"])))
    assert v.field(tmp_path, rows[-1]) == {}
    (path / "out.kicad_pcb").write_text("other")
    with pytest.raises(ValueError, match="historical parent"):
        v.inputs(tmp_path)


def test_leading_parent_is_not_necessarily_visited(v):
    turn = dict(recorded="a", recorded_nominee="b",
                on=dict(nominee="b",parent="a",focus="vias",field_missing=[]),
                off=dict(nominee="a",parent="a",focus="exposure",field_missing=[]))
    totals = v.summary([dict(completed=True,turns=[turn])])
    assert totals["changed_nominee"] == totals["changed_focus"] == 1
    assert totals["recorded_override"] == totals["on_overrides"] == totals["reproduced"] == 1
    assert totals["off_overrides"] == totals["changed_parent"] == 0
