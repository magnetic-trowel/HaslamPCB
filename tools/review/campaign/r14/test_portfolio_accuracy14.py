# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from paired_screen14 import pair_interval,relation,observations,verdict,probes
from transfer14 import observe, ranges, electrostatic


def test_rounded_display_and_source_order():
    assert pair_interval(0)==(0,0)
    assert pair_interval(2.)==(2.,2.)
    for bad in (True,float("inf"),[-1,3],[1],[],[2,1],[0,float("nan")]):
        with pytest.raises(ValueError):
            pair_interval(bad)
    data=dict(order=["x","y"],measurements={"dc_uW":[[1,2],None]},
        charge={"order":["y","x"],"sources":{"p":{"axes":{"victim_pF/s":[0.5,[1,2]]}}}})
    assert observations(data,"p:victim_pF/s")=={"y":(.5,.5),"x":(1,2)}
    assert observations(data,"dc_uW")=={"x":(1,2),"y":None}
    data["charge"]["order"]=["y","x","z"]
    with pytest.raises(ValueError):
        observations(data,"p:victim_pF/s")


def test_no_direction_on_contact_disagreement():
    assert relation([1,3],[3,4])=="overlap"
    assert verdict("higher","mixed")=="models differ"
    assert verdict("overlap","missing")=="missing"
    assert verdict("overlap","higher")=="reference only"
    assert verdict("lower","higher")=="opposite"
    assert verdict("overlap","overlap")=="neither"
    spec={"sources":[{"net":"/SW","victims":["/FB"]}]}
    names={p[0]:p[1] for p in probes(spec)}
    assert names["copper_partial_pH/transient"]=="copper_mutual_H/transient"
    assert names["/SW:victim_pF//FB"]=="victim_F//SW//FB"
    assert "mutual_pH/transient" not in names


def test_sign_kept_in_independent_diagnostic():
    c=dict(copper_mutual_H=-1e-9,shared_ohm=.025,inductive_V=-.01,
           shared_V=.05,energy_bound_H=2e-9,reciprocal_H=-1e-9,
           reciprocal_ohm=.025,passivity_bound_ohm=.05)
    a=observe(c,2.,1e7)
    assert a["magnetic_V"]<0 and a["common_V"]>0
    assert a["magnetic_fraction"]==a["common_fraction"]==.5
    stats=ranges([a,dict(a,magnetic_V=.01)])
    assert stats["magnetic_V_crosses_zero"] and not stats["common_V_crosses_zero"]
    with pytest.raises(ValueError):
        observe(c,1.,1e7)
    v=dict(physical_pair=True,induced_C_per_V=-.75,reverse_C_per_V=-.75,
           passivity_bound_F=1.)
    src=dict(victims={"out":v},residual=1e-8,physical_column=True,world_F=.5)
    f=dict(electrical=dict(panel=dict(sources={"in":src})))
    x=electrostatic(f,"in","out")
    assert x["electric_panel_receiver_C_per_V"]<0
    v["physical_pair"]=False
    assert "electric_panel_receiver_C_per_V" not in electrostatic(f,"in","out")
