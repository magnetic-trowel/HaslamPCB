# SPDX-License-Identifier: GPL-3.0-or-later
"""Contact topology must not be inferred solely from changes in area."""
import shapely as sh

from haslam.review.fill_precision import probe
from haslam.review.trade import interval


def test_same_net_slit_at_native_precision():
    def copper(y):
        return [sh.Polygon([(0,2),(1,2),(7,y),(10,5.000001),(10,8),(0,8)]),
                sh.Polygon([(0,0),(10,0),(10,5.000001),(1,2),(0,2)])]
    raw=copper(4.000001)
    snapped,details=probe(raw)
    assert details["components"]==[1,1]
    assert details["holes"]==[1,0]
    assert details["boundary_mm"][0]-details["boundary_mm"][1]>18
    assert abs(details["area_change_mm2"])<2.e-6
    assert len(sh.union_all(raw).interiors)==1
    assert len(sh.union_all(snapped).interiors)==0
    assert probe(copper(4.0)) is None
    assert probe(copper(4.000002)) is None
    assert probe([raw[0]]) is None


def test_grid_samples_expand_pareto_intervals_without_replacing_primary():
    values={"loss_W/P":[1.,1.1],"loss_W/G":[.7,.6],"drop_V/P":[.5,.6],
            "probe_W":[1.7,1.7],"max_drop_V":[.5,.6],"layout_W":[2.,2.],
            "switching_W/S":[.3,.3]}
    r={"samples":values,"grid_samples":{"loss_W/P":[.9,1.2],"drop_V/P":[.7]}}
    assert interval(r,"probe_W")==[1.5,1.9]
    assert interval(r,"max_drop_V")==[.5,.7]
    assert interval(r,"layout_W")[0]==1.8
    assert r["samples"]["layout_W"]==[2.,2.]
