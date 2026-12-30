# SPDX-License-Identifier: GPL-3.0-or-later
"""A saved report is evidence. Do not use it to bypass an unresolved route."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from haslam.review.__main__ import main
from haslam.review.exchange import handoff
from test_review_r12probe import BOARD


def review(tmp_path,capsys,source,*,thermal=True):
    path=tmp_path/"hot.kicad_pcb"
    loads=tmp_path/"loads.json"
    checks=tmp_path/"checks.json"
    path.write_text(source)
    loads.write_text(json.dumps({"V":{"J1.1":1.,"H1.1":-1.}}))
    setup = {"compact_nets":[]}
    if thermal:
        setup["heat"]=dict(h_W_m2K=10.,ambient_C=25.,part_W={"H1":.1})
    checks.write_text(json.dumps(setup))
    assert main([str(path),"--loads",str(loads),"--checks",str(checks),"--pitch",".5","--refine","--assist"])==0
    output=tmp_path/"output.json"
    output.write_text(capsys.readouterr().out)
    return str(path),str(output)


def test_connected_screen_and_changed_rail(tmp_path,capsys):
    path,full=review(tmp_path,capsys,BOARD)
    assert main(["--report",full,"--handoff","--priorities","thermal,loss"])==0
    view=json.loads(capsys.readouterr().out)
    assert view["coverage"]["requested_sections"]["heat"]["coarse"]==1
    assert view["coverage"]["external"] and view["focus"]["group"]=="thermal"
    assert main([path,"--report",full,"--spread","fin"])==0
    plan=json.loads(capsys.readouterr().out)
    assert plan["edit"]["geometry"]["pours"] and plan["verify"]["changed_driver"]=="V"
    assert (tmp_path/"hot.kicad_pcb").read_text()==BOARD
    (tmp_path/"hot.kicad_pcb").write_text(BOARD+"\n")
    with pytest.raises(SystemExit):
        main([path,"--report",full,"--spread","via"])
    assert "wrong report" in capsys.readouterr().err


def test_an_unloaded_open_blocks_edit_even_with_a_solved_heater(tmp_path,capsys):
    source=BOARD[:-1]+"""(footprint "Probe" (layer "F.Cu") (at 4 1)
      (property "Reference" "K1") (property "Value" "Check")
      (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "N"))
      (pad "2" smd rect (at 5 0) (size 1 1) (layers "F.Cu") (net "N"))))"""
    path,full=review(tmp_path,capsys,source,thermal=False)
    for option in (["--handoff"],[path,"--spread","fin"]):
        assert main(["--report",full,*option])==1
        check=json.loads(capsys.readouterr().out)
        assert check["connection_holds"]==dict(split_nets=1)
        assert check["held"] and check["witness"]["net"]=="N"
        assert not {"trial","edit","local","focus"} & check.keys()


def test_an_incomplete_second_solve_is_never_silently_omitted(tmp_path,capsys):
    review(tmp_path,capsys,BOARD)
    r=json.loads((tmp_path/"output.json").read_text())
    r["results"]["V"]["refinement"]={"error":"incomplete"}
    check,held=handoff(r)
    assert held and check["blocked_measurements"][0]["mesh"]=="fine" and "local" not in check


def test_standard_library_reads_a_real_thermal_screen(tmp_path,capsys):
    path,full=review(tmp_path,capsys,BOARD)
    Path(path).rename(tmp_path/"offline.kicad_pcb")
    expected=handoff(json.loads(Path(full).read_text()),priorities=["thermal","loss"])
    # A consumer should be able to open this without site packages,
    # the layout author's environment, working directory, board or CAD.
    launch=("import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
            "runpy.run_module('haslam.review',run_name='__main__')")
    root=Path(__file__).resolve().parents[1]/"src"
    result=subprocess.run([sys.executable,"-I","-S","-c",launch,str(root),"--report",full,
                           "--handoff","--priorities","thermal,loss"],
                          stdin=subprocess.DEVNULL,capture_output=True,cwd=tmp_path)
    assert result.returncode==int(expected[1]),result.stderr
    assert json.loads(result.stdout)==expected[0]
