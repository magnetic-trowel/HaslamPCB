# SPDX-License-Identifier: GPL-3.0-or-later
import json

from haslam.review.__main__ import main
from haslam.review.exchange import handoff
from test_review_r12probe import BOARD


def test_load_without_assist_can_inform_evolution(tmp_path,capsys):
    pcb=tmp_path/"blank.kicad_pcb"
    pcb.write_text(BOARD)
    loads=tmp_path/"loads.json"
    loads.write_text(json.dumps({"V":{"J1.1":1.,"H1.1":-1.}}))
    assert main([str(pcb),"--loads",str(loads),"--pitch",".5","--refine"])==0
    r=json.loads(capsys.readouterr().out)
    action,held=handoff(r)
    assert not held
    assert action["evolve"]["loss_W"]=={"V":r["results"]["V"]["loss_W"]}
    r["results"]["V"]["refinement"]={"error":"incomplete"}
    action,held=handoff(r)
    assert held and "evolve" not in action
