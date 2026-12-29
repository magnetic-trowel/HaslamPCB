# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the actual offline CLI from an admitted revision through assisted edits."""
from copy import deepcopy
import json

import pytest

from haslam.review import assist, realization
from haslam.review.__main__ import main
from haslam.review.summary import digest
from test_review_r8assist import command
from test_review_r9branch import scene


parametrize = pytest.mark.parametrize


@parametrize("with_edit",[False,True])
def test_assembly_forecast_uses_the_saved_lands_before_build(tmp_path,capsys,with_edit):
    resistor = """(footprint "R_0805" (layer "F.Cu") (at 1 0)
      (property "Reference" "R1")
      (pad "1" smd rect (at 0 0)(size 1 1)(layers "F.Cu")(net "V"))
      (pad "2" smd rect (at 0 3)(size 1 1)(layers "F.Cu")(net "Z")))"""
    s,r,_ = scene(tmp_path,extra=resistor)
    loads = {n:q["injection_A"] for n,q in r["results"].items()}
    path = tmp_path/"loads.json"
    path.write_text(json.dumps(loads))
    args = [str(s.board.path),"--pitch",".5","--loads",str(path),"--assist"]
    if with_edit:
        idea = tmp_path/"idea.json"
        idea.write_text(json.dumps(dict(tracks={s.board.tracks[0].uuid:.24})))
        args.extend(["--edit",str(idea)])
    report = command(capsys,args)
    assert report["lands"]["checked"]==1 and report["lands"]["complete"]
    rows = [row["estimated_reflow"] for row in assist.options(report)["trials"] if "estimated_reflow" in row]
    assert rows and all(r["available"] and r["checked"]==1 for r in rows)


def test_refill_optional_routes_are_checked_against_the_loaded_copy(tmp_path,capsys):
    s,_,_ = scene(tmp_path)
    expected = realization.receipt(realization.inventory(s.board))
    path = tmp_path/"refilled.json"
    record = dict(producer="synthetic test",board_sha256=s.saved.board_sha256,
                  fill_inputs_sha256=digest(s.saved.inputs),refilled=True)
    args = [str(s.board.path),"--refill-record",str(path)]
    path.write_text(json.dumps(record))
    assert "routes_matched" not in command(capsys,args)["refill_evidence"]
    path.write_text(json.dumps(dict(record,routes=expected)))
    assert command(capsys,args)["refill_evidence"]["routes_matched"]
    altered = deepcopy(expected)
    altered["tracks"]["sha256"] = "0"*64
    for invalid in (altered,None):
        path.write_text(json.dumps(dict(record,routes=invalid)))
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code==2
        assert "route" in capsys.readouterr().err
