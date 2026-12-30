# SPDX-License-Identifier: GPL-3.0-or-later
from hashlib import sha256
from pathlib import Path
import json
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from account12 import charged, group, load_native
from benchcheck12 import body


def test_keep_total_tokens_distinct_from_inclusive_cached_and_reasoning():
    record=dict(input_tokens=100,output_tokens=12,reasoning_output_tokens=7,
                cached_input_tokens=60,wall_s=1.5,total_tokens=112)
    assert charged(record)["gross"]==112
    for item in (dict(input_tokens=0),dict(total_tokens=152),dict(wall_s=0,output_tokens=3)):
        with pytest.raises(ValueError):
            charged({**record,**item})


def test_crossed_repeats_are_a_circuit_tie_even_with_missed_nomination(tmp_path):
    def one(arm,start,nominated):
        gate=dict(errors={},opens=0)
        r=dict(original=gate,saved=gate,strict=True,geometry=dict(feasible_2d=True),
               issues=[],changed_fill_mm2={},submitted_clean=True)
        packet=dict(job="ok",result=r)
        p=tmp_path/"ok"
        p.mkdir(exist_ok=True)
        packet["sha256"]=sha256(json.dumps(packet,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        (p/"native.json").write_text(json.dumps(packet))
        row=dict(job="ok",lock=dict(files={".kicad_pcb":"same"}),chosen=nominated,id="choice",
                 arm=arm,board="small",seed=start)
        return load_native(tmp_path,row)[0]
    rows=[one("a",1,True),one("a",2,False),one("b",2,True)]
    enrolled={("small",1),("small",2),("large",1)}
    r=group(rows,enrolled,["b","a"],"b",dict(small=4,large=40))
    assert r["a"]["against_b"]["circuit_sign"]["tied"]==2
    assert r["a"]["selected"]["overall"]["any_strict"]==2
    assert r["a"]["selected"]["overall"]["strict"]==1
    assert r["a"]["selected"]["large"]["scheduled"]==1
    with pytest.raises(ValueError):
        group(rows+[rows[0]],enrolled,["b","a"],"b",dict(small=4,large=40))


def test_projection_only_allows_top_level_version():
    a=b'{"solver_version": "0.10.6","geometry":[1.0,2]}'
    b=a.replace(b"0.10.6",b"0.10.7")
    assert body(a,"0.10.6")==body(b,"0.10.7")
    assert body(a,"0.10.6")!=body(b.replace(b"1.0",b"1.000"),"0.10.7")
    with pytest.raises(ValueError):
        body(b,"0.10.6")
