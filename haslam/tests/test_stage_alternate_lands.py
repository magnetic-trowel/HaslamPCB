# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Duplicate pin numbers must not connect disjoint plated lands."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
import shapely as sh

from haslam.stage import operating, switching


def test_repeated_leads_have_separate_barrels_and_worst_case(monkeypatch):
    layers=["F.Cu","B.Cu"]
    def pad(x,pin):
        return NS(number=pin,net="OUT",layers=layers,drill=.8,kind="thru_hole",
                  size=(1.6,1.6),x=x,y=0.,uuid=str(x))
    holes=[pad(1.,"1"),pad(5.,"1")]
    b=NS(footprints=[NS(ref="C1",pads=holes+[pad(8.,"2")])],vias=[],tracks=[],
         stackup=NS(copper=layers,thickness=1.6,gaps=[1.53],cu_thickness=[.035,.035]))
    drive={"OUT":{"C1.1":[1.],"C1.2":[-1.]}}
    monkeypatch.setattr(operating,"pad_poly",lambda f,p,*a:sh.Point(p.x,p.y).buffer(.8))
    seen=[]
    def evaluate(net,tracks,vias,pads,*a,**kw):
        assert len(vias)==2
        assert len(pads)==5
        active,=[g for k,g,ls in pads if k=="C1.1" and ls==["F.Cu"]]
        value=round(active.centroid.x)
        seen.append(value)
        return dict(power=value,loss_map=[("F.Cu",None,np.array([value]))],
                    barrel_loss=[],pad_V={"C1.1":value,"C1.2":0.})
    monkeypatch.setattr(operating,"evaluate",evaluate)
    with pytest.raises(ValueError,match="disjoint pads"):
        operating.operating(b,{},drive,[1.],pitch=.2)
    field,cases=switching.contact_screen(b,drive,[1.],{"C1.1":holes},moments=False)
    assert seen==[1,5]
    assert field["watts"]==5 and cases["range_W"]==[1,5]
    assert all(p.number=="1" for p in holes)
