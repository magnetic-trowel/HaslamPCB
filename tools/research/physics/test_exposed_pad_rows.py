# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""intent_from_spec and board_summary around the exposed-pad review: one bad row costs only that row, and a review
that cannot be built is reported in the summary instead of failing it."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board_summary as B  # noqa: E402
import intent_from_spec as I  # noqa: E402

OWNER = dict(ref="U1", value="BUCK1", lib_id="Pkg:QFN", lands=[["2", "GND"], ["3", "SW"]])


def test_one_bad_row_keeps_the_valid_rows():
    from haslam.stage.assembly import validate
    rows = [dict(ref="U1", pad="2", net="GND", decision="forbid", value="BUCK1", lib_id="Pkg:QFN"),
            dict(ref="U9", pad="1", net="GND", decision="forbid", value="X", lib_id="Y"),
            dict(ref="U1", pad="2", net="GND", decision="forbid", value="BUCK1", lib_id="Pkg:QFN"),
            dict(ref="U1", pad="3", net="SW", decision="forbid", value="BUCK1", lib_id="Pkg:QFN")]
    kept, errors = I.valid_rows(validate, rows, [OWNER])
    assert [r["pad"] for r in kept] == ["2", "3"]
    assert [e.split("]")[0] for e in errors] == ["assembly.exposed_pads[1", "assembly.exposed_pads[2"]
    assert I.valid_rows(validate, "x", [OWNER]) == ([], ["assembly.exposed_pads must be a list"])


def test_review_errors_are_reported_in_the_summary(monkeypatch):
    from haslam.stage import assembly

    def broken(b, br):
        raise ValueError("bad pad outline")
    monkeypatch.setattr(assembly, "questions", broken)
    review, err = B.assembly_review(None, {})
    assert review is None and "ValueError: bad pad outline" in err
    monkeypatch.setattr(assembly, "questions", lambda b, br: dict(parts=[]))
    assert B.assembly_review(None, {}) == (dict(parts=[]), None)
