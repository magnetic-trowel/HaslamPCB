# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regression checks for the independent post-union geometry control."""
from types import SimpleNamespace

import pytest

import driver8_bores as b
import driver8_clipping as clipped


def test_through_slot_and_partial_via_have_different_drill_spans():
    class Holes(set):
        def Append(self,shape):
            self.update(shape)

        def Simplify(self):
            pass

    class Blind:
        def GetEffectiveHoleShape(self):
            return self

        def TransformToPolygon(self,hole,error,inside):
            hole.add("via")

        def IsOnLayer(self,index):
            return index<2

    pad = SimpleNamespace(GetDrillSize=lambda:SimpleNamespace(x=1),
                          TransformHoleToPolygon=lambda g,*args:g.add("slot"))
    source = SimpleNamespace(GetFootprints=lambda:[SimpleNamespace(Pads=lambda:[pad])],
                             GetTracks=lambda:[Blind()])
    k = SimpleNamespace(SHAPE_POLY_SET=Holes,PCB_VIA=Blind,ERROR_INSIDE=1)
    holes = b.masks(k,source,[0,1,2],100)
    assert holes=={0:{"slot","via"},1:{"slot","via"},2:{"slot"}}


def test_correction_replaces_source_and_facing_without_changing_probe_or_original():
    before = {"input":dict(samples={"area_mm2/S":[5.],"overlap_mm2/S":[4.],"plate_pF/S":[.1],
                                     "facing_mm2/S/X":[4.],"facing_pF/S/X":[.1],"probe_W":[2.,3.]},
                           facing={"S":{"X":dict(mm2=4.,pF=.1)}})}
    native = {"input":dict(probes=[dict(clipped={"S":dict(area_mm2=3.,
                                      facing={"X":dict(mm2=2.,pF=.02)})})])}
    after = b.projected(before,native,0,"clipped")["input"]
    assert after["facing"]["S"]["X"]==dict(mm2=2.,pF=.02)
    assert after["samples"]=={"area_mm2/S":[3.],"overlap_mm2/S":[2.],"plate_pF/S":[.02],"probe_W":[2.,3.]}
    assert before["input"]["samples"]["area_mm2/S"]==[5.]
    assert before["input"]["facing"]["S"]["X"]==dict(mm2=4.,pF=.1)


def test_compatibility_retains_source_error_and_requires_matched_geometry():
    old = dict(records={"trial-01":dict(samples={"area_mm2/S":[12.]})})
    native = dict(metrics={"trial-01":{"S":{"area_mm2":[10.1,12.,10.]}}})
    with pytest.raises(ValueError,match="matching"):
        clipped.observations(old,native,["input"])
    items = clipped.observations(old,native,["trial-01"])
    row = dict(observations=items,matched=["trial-01"],issued=4,changes={})
    metrics = clipped.summarize({"case":row})["axes"]["area_mm2"]
    assert metrics["n"]==metrics["smaller_error"]==metrics["clipped"]==1
    assert metrics["old_abs"]["mean"]==2.
    assert metrics["new_abs"]["mean"]==pytest.approx(.1)


def test_default_handshake_recognizes_the_extra_handle_but_keeps_real_differences(tmp_path,monkeypatch):
    import driver8 as d
    from fixtures8 import save
    monkeypatch.setattr(clipped,"precision",lambda request,card:{})
    monkeypatch.setattr(clipped,"realized",lambda root,card,request:{})
    for version in ("old","new"):
        folder = tmp_path/version
        folder.mkdir()
        binding = dict.fromkeys(("board_sha256","design_sha256","fill_inputs_sha256",
                                 "loads_sha256","checks_sha256"),"same")
        binding["solver_version"] = version
        variants = []
        for kind in ("paired","switch-follow"):
            item = dict(kind=kind,edit={})
            variants.append(dict(item,id=d._digest([binding,{},item])[:16]))
        save(folder/"request.json",dict(binding,assist=dict(variants=variants,policy={})))
        save(folder/"next.json",dict(trial=dict(id=variants[0]["id"],
                                                limited_compact_additions=dict(id=variants[1]["id"]))))
    a,bpath = tmp_path/"old",tmp_path/"new"
    assert clipped.exchange(a,bpath)["changes"]=={}
    card = d.read(bpath/"next.json")
    card["trial"]["limited_compact_additions"]["id"]="forged"
    save(bpath/"next.json",card)
    assert clipped.exchange(a,bpath)["changes"]=={"card":["trial"]}
