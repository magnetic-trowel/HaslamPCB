# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One bad relation drops only itself when a board's intent file is loaded (obd-solar FRICTION.md #58)."""
import json

import pytest

from haslam.intent import facts as F
from haslam.intent.objective import IntentError, load
from haslam.intent.relations import for_brief

GOOD = {"id": "R1", "kind": "near", "a": "C1", "b": "U1", "why": "decoupling"}
DOC = {"schema": "haslam.intent/1", "facts": {},
       "relations": [GOOD, dict(GOOD), {"id": "R2", "kind": "no_such_kind"}]}


def test_strict_load_still_raises():
    with pytest.raises(IntentError):
        load(DOC)


def test_drop_keeps_good_relations_and_lists_the_rest():
    it = load(DOC, bad_relations="drop")
    assert [r["id"] for r in it["relations"]] == ["R1"]
    assert [d["id"] for d in it["relations_dropped"]] == ["R1", "R2"]       # the duplicate and the unknown kind


def test_board_sidecar_keeps_facts_and_reports_dropped(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    F.sidecar(board).write_text(json.dumps(DOC))
    assert F.load_doc(F.sidecar(board)) is not None                          # was an IntentError: facts lost
    r = for_brief(board)
    assert [x["id"] for x in r["intent"]["relations"]] == ["R1"] and len(r["dropped"]) == 2
