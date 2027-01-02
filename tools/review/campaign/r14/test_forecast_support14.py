# SPDX-License-Identifier: GPL-3.0-or-later
from compare14 import required_models
from forecast14 import observe
from test_assay14 import record


def test_sparse_probes_cannot_validate_the_predicted_loss():
    a,b=record((1.,2.)),record((3.,4.),"b")
    def decision():
        return next(j for i,k,j in observe(a,b,{}, {}) if k=="dc_W")
    assert decision()=="missing"
    for v in (a,b):
        fields=v["measurements"]["paired"]["axes"]["dc_W"]
        fields.update({name:dict(fields["peec"]) for name in required_models("axes","dc_W")})
        v["fv_mm"]=[.1,.2]
    assert decision()=="lower"
    a["fv_mm"]=[.15,.2]
    assert decision()=="missing"
    b["fv_mm"]=[.15,.2]
    assert decision()=="lower"
    del a["measurements"]["paired"]["axes"]["dc_W"]["land"]
    assert decision()=="missing"


def test_sparse_victim_probe_is_still_an_opportunity():
    cases={k for axis,k,_ in observe(None,None,{}, {},fields={
        ("electric","victim_F/IN/C"),("electric","victim_F/IN/B")}) if axis=="victim_F"}
    assert cases=={"victim_F/IN/C","victim_F/IN/B"}
