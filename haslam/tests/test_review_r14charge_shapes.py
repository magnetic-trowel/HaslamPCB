# SPDX-License-Identifier: GPL-3.0-or-later
"""Small in-memory surfaces checking the public receiver comparison."""
import numpy as np
import pytest
import shapely as sh
from haslam.review import charge, electric

def test_receiver_in_guard_aperture(monkeypatch):
    # The annular remainder and the receiver used to share a centroid.
    h=10/9
    x,y=20.5*h,.5*h
    pad=sh.Point(x,y).buffer(.12,quad_segs=48)
    guard=sh.box(x-1.8,y-1.8,x+1.8,y+1.8).difference(pad.buffer(.1))
    faces=[(1,0.,sh.box(-5,-5,5,5)),(-1,0.,pad),(-2,0.,guard)]
    monkeypatch.setattr(electric,"_faces",lambda *args:(faces,1.5,1.))
    result=charge.evaluate([None],{"net":"A","victims":["B"],"reference":["G"]},True)
    assert not result["held"]
    assert len(result["levels"])==3
    for level in result["levels"]:
        a,b=level["after"]["values"]["victim_pF/B"]
        assert a>0 and b==pytest.approx(a,rel=1e-9,abs=1e-15)

def test_nested_disconnected_parts_and_touches(monkeypatch):
    left=sh.box(.1,.1,.3,.9)
    right=sh.box(.7,.1,.9,.9)
    shape=sh.MultiPolygon([left,right])
    mixed=sh.GeometryCollection([shape,sh.LineString([(0,0),(0,1)])])
    monkeypatch.setattr(electric,"_clip",lambda *args: np.array([mixed]))
    panels=electric._panels(0,0.,shape,shape,np.array([.5,.5]),1.,1.,8,
                            probe=sh.box(7,7,8,8))
    assert len(panels)==2
    assert sh.contains_xy(shape,*panels[:,:2].T).all()
    assert panels[:,3].sum()==pytest.approx(shape.area)
    np.testing.assert_allclose((panels[:,:2]-.5).T@panels[:,3],0.,atol=1e-15)

def test_coplanar_clearance_with_common_registration(monkeypatch):
    def build(gap,*_):
        return [(1,0.,sh.box(-5,-.25,5,0)),(-1,0.,sh.box(-5,gap,5,gap+.25))],1.5,1.
    monkeypatch.setattr(electric,"_faces",build)
    spec={"net":"A","victims":["B"]}
    a=charge.evaluate([.05,.8],spec,True)
    b=charge.evaluate([.8,.05],spec,True)
    assert not a["held"] and not b["held"]
    assert a["axes"]["victim_pF/B"]["direction"]=="lower"
    for x,y in zip(a["levels"],b["levels"],strict=True):
        assert x["pitch_mm"]==y["pitch_mm"] and x["origin_mm"]==y["origin_mm"]
        assert x["after"]==y["before"] and x["before"]==y["after"]

def test_unresolved_far_receiver_stays_held():
    faces=[(1,0.,sh.box(0,0,1,1)),(-1,0.,sh.box(48.0001,.0001,48.0002,.0002))]
    with pytest.raises(ValueError,match="every named electrode"):
        charge._common([faces],True,receivers=1)
