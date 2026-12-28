# SPDX-License-Identifier: GPL-3.0-or-later
from collections import Counter

import pytest

import tradeoffs8 as audit


def example(warnings,lands):
    return dict(drc=dict(violations=[dict(type=name,severity="warning") for name in warnings]),
                editor=dict(samples={"land_warnings":[len(lands)]} if lands is not None else {},
                            land_warnings=lands))


def test_new_issues_do_not_cancel():
    base=example(["silk","silk"],["D1","C2"])
    child=example(["silk","copper_sliver"],["D1","R3"])
    stats=audit.changes(child,base)
    assert stats["new_land_refs"]==["R3"]
    assert stats["additional_slivers"]==stats["added_native"]==1
    assert audit.changes(child,example([],None))["new_land_count"] is None


def test_unresolved_cold_contacts_are_never_imputed(monkeypatch):
    monkeypatch.setattr(audit,"load",lambda *a:dict(raw={"status":"done"},failure="mesh"))
    item=audit.data("case","unresolved",None)
    row=audit.paired("case","board","policy","trial","input",item,{})
    assert "gain_pct" not in row
    result=audit.summarize([row])
    assert result==dict(n=0,unavailable={"case":{"candidate":"mesh","reference":None}})
    monkeypatch.setattr(audit,"load",lambda *a:dict(raw={"status":"dc"},failure="mesh"))
    with pytest.raises(ValueError,match="unchecked"):
        audit.data("case","unresolved",None)


def test_confirmed_front_uses_layout_identity_and_two_axes(monkeypatch):
    # Two mechanisms, the same physical board. The original stays available
    # but loses on both axes. A distinct proposed layout trades loss for drop.
    rows={"start":(10,10),"ordinary":(7,4),"projected":(7,4),"auto":(5,9),"repeat":(5,9)}
    def load(key,name):
        a,b=rows[name]
        return dict(raw={"status":"done"},failure="",
                    sample={"probe_W":[a,a],"drop_V":[b,b]})
    monkeypatch.setattr(audit,"load",load)
    monkeypatch.setattr(audit,"scopes",lambda t:(
        {k:["probe_W","drop_V"] for k in ("total","extended")},[]))
    decision=dict(program6=dict(attempts=["auto","repeat"]),projected=dict(attempts=["projected"]),
                  released=dict(attempts=list(rows)[1:],branch="auto",unresolved={},failed=[]))
    identity={n:str(x) for n,x in rows.items()}
    result=audit.contributions("usb",decision,identity)
    assert result["unique"]==3
    assert result["selected"]=="automatic"
    assert all(Counter(r)=={"automatic":1,"projected+raw":1} for r in result["fronts"].values())
    decision["released"].update(unresolved={"ordinary":["changed lock"]})
    assert audit.contributions("usb",decision,identity)["fronts"]["dc_fine"]=={"automatic":1,"projected":1}
    with pytest.raises(ValueError,match="unmatched"):
        audit.contributions("usb",decision,{})
