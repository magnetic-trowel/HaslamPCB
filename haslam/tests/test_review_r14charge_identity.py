# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent charge probes stay attached to the PCB that was solved."""
import pytest

from haslam.review import pair
from test_review_r14independent import request, SOURCES


@ pytest.mark.parametrize("block_all", [False, True])
@ pytest.mark.parametrize("bad_level,bad_index", [(0, 0), (1, 1)])
def test_electric_issue_stays_with_its_drawing(tmp_path,monkeypatch,block_all,bad_level,bad_index):
    p=request(tmp_path)
    real=pair.evaluate
    drawings={}
    def withheld(*args,**kwargs):
        result=real(*args,**kwargs)
        result["unresolved"]={name:["coupling polarity reversed on rising"]
                              for name in result["records"] if block_all or name=="original"}
        drawings.update({id(v):k for k,v in kwargs["observed"].items()})
        return result
    invalid=[]
    def panels(copies,test,refine):
        levels=[]
        assert len(copies)==2
        invalid.append(drawings[id(copies[bad_index])])
        for level in range(2):
            group=[dict(values={"source_pF":[1.0],"victim_pF/S":[.125]},
                        panels=50,driven_panels=15,invalid_sign=[]) for _ in copies]
            if level==bad_level:
                group[bad_index]["invalid_sign"]=["victim_pF/S"]
                del group[bad_index]["values"]["victim_pF/S"]
            levels.append((.4/(1+level),[0,0],group))
        return 1.5,4.3,levels
    monkeypatch.setattr(pair,"evaluate",withheld)
    monkeypatch.setattr(pair.charge,"columns",panels)
    result=pair.alternatives(p,SOURCES,refine=True)
    assert result["status"]=="held" and result["recommended"] is None
    assert set(result["pending_review"])=={"original","trial"}
    assert result["retained"]==([] if block_all else ["trial"])
    assert result["charge"]["diagnostic_only"] and not result["charge"]["only_separated_minimum"]
    field=result["charge"]["sources"]["V"]
    assert "victim_pF/S" not in field["axes"]
    assert field["unresolved"]==[dict(id=invalid[0],level=bad_level,axes=["victim_pF/S"])]
