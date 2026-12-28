# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

from haslam.review.switching import focus, measured

VM = "coupled_pF/~1SW/~1FB"


def choice():
    def row(x,y):
        samples = {"layout_W":x,VM:y}
        return dict(samples=samples,board_sha256="a"*64)
    return dict(prefer="layout_W",axes=["layout_W",VM],missing=[],recommended="input",
                unresolved={"open":["broken net"]},baseline="input",
                frontier=["input","touch","loss","victim","area"],
                records=dict(input=row([3,4],[3,4]),touch=row([4,5],[4,6]),
                             loss=row([.5,.6],[9,10]),victim=row([11,12],[.5,.8]),
                             area=row([5,6],[5,6]),open=row([0,0],[0,0])))


def test_projection_excludes_blocked_inputs_preserves_touches_and_does_not_prune():
    result = choice()
    original = deepcopy(result)
    subset = measured(result)["focus"]
    assert subset["choices"]==["loss","input","touch","victim"]
    assert subset["measured"]==5 and subset["count"]==4
    assert result==original
    assert focus(result,limit=2)["choices"]==["loss","input"]


def test_fixed_values_can_tie_uncertain_values_cannot():
    result = choice()
    for r in result["records"].values():
        r["samples"][VM] = [.1,.2]
    assert focus(result)["count"]==5
    for r in result["records"].values():
        r["samples"][VM] = [.1,.1]
    assert focus(result)["choices"]==["loss"]


def test_cannot_cancel_opposite_mesh_drift():
    result = choice()
    for r in result["records"].values():
        r["samples"][VM] = [.1,.1]
    row = result["records"]["input"]["samples"]
    row.update(probe_W=[1.5,1.5],layout_W=[2.,2.],**{
        "loss_W/a":[1.25,.25],"loss_W/b":[.25,1.25],
        "switching_W/SW":[.5,.5],"pulse_W/SW":[.5,.01],"charge_W/SW":[0.,.49]})
    assert focus(result)["choices"]==["loss","input"]


def test_missing_victim_stops_projection():
    result = choice()
    del result["records"]["touch"]["samples"][VM]
    assert "unavailable" in focus(result)
    result["axes"].remove(VM)
    assert "unavailable" in focus(result)


def test_bank_subtotal_keeps_component_heat_separate():
    result = choice()
    result["prefer"] = "bank_layout_band_W"
    result["axes"].append(result["prefer"])
    for k,r in result["records"].items():
        r["samples"][result["prefer"]] = r["samples"]["layout_W"]
        r["samples"][VM] = [.2,.2]
        r["samples"]["bank_ESR_band_W/x"] = [0.,0.] if k=="victim" else [2.,2.]
    assert "unavailable" in focus(result)
    result["axes"].append("bank_ESR_band_W/x")
    assert focus(result)["choices"]==["loss","victim"]
