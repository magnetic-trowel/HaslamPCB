# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent integration from exported currents, plus exhaustive numerical-envelope checks."""
from itertools import product
import json
import math
from random import Random

import pytest
from haslam import materials
from haslam.review import crowding, portfolio, trade
from haslam.review.dc import Snapshot
from test_review_r10heat import saved, LOADS, TRACKS


def test_sheet_scaling_and_channel_width(tmp_path):
    s=Snapshot(saved(tmp_path))
    for net,w in (("VIN",.2),("GND",.5)):
        for current in (1.,2.5,-.5):
            r=s.solve(net,{n:a*current for n,a in LOADS[net].items()},pitch=.25)
            density=abs(current)/(s.thickness["F.Cu"]*w)
            assert r[crowding.AXIS]==pytest.approx(density,rel=1e-7)
            assert r[crowding.NUMERATOR]==pytest.approx(r["loss_W"]*density**2,rel=1e-7)


def test_independent_vector_quadrature_includes_through_barrel(tmp_path):
    route="""
      (segment (start 3 3) (end 5 3) (width 0.7) (layer "F.Cu") (net "VIN"))
      (via (at 5 3) (size 0.9) (drill 0.45) (layers "F.Cu" "B.Cu") (net "VIN"))
      (segment (start 5 3) (end 11 6) (width 0.45) (layer "B.Cu") (net "VIN"))
      (via (at 11 6) (size 0.8) (drill 0.3) (layers "F.Cu" "B.Cu") (net "VIN"))
      (segment (start 11 6) (end 14 3) (width 0.5) (layer "F.Cu") (net "VIN"))
    """
    s=Snapshot(saved(tmp_path,tracks=route))
    r=s.solve("VIN",{"J1.1":-2.2,"U1.1":2.2},pitch=.25,field=True)
    powers=[]
    moments=[]
    for row in r["field"].values():
        for (jx,jy),watts in zip(row["J_A_mm2"],row["loss_W"]):
            powers.append(watts)
            moments.append(watts*(jx*jx+jy*jy))
    assert len(r["vias"])==2
    for x,y,l,amps,watts in r["vias"]:
        powers.append(watts)
        area=materials.barrel_area_mm2({5:.45,11:.3}[x])
        moments.append(watts*(amps/area)**2)
    assert math.fsum(powers)==pytest.approx(r["loss_W"])
    assert math.fsum(moments)==pytest.approx(r[crowding.NUMERATOR])
    assert math.sqrt(math.fsum(moments)/math.fsum(powers))==pytest.approx(r[crowding.AXIS])


def test_coupled_ratio_extremes_are_not_the_ratio_of_independent_extremes():
    rng=Random(3479)
    for n in range(1,7):
        for i in range(12):
            groups=[[(10**rng.uniform(-6,1),rng.random()) for _ in range(3)] for _ in range(n)]
            brute=[math.sqrt(sum(c for _,c in v)/sum(p for p,_ in v)) for v in product(*groups)]
            assert crowding.envelope(groups)==pytest.approx([min(brute),max(brute)],rel=1e-13)


def test_aggregate_across_driven_sheets_and_refinement(tmp_path):
    a=saved(tmp_path)
    b=saved(tmp_path,"wide",TRACKS.replace("(width 0.2)","(width 0.5)"))
    file=tmp_path/"study.json"
    file.write_text(json.dumps(dict(boards=dict(a=a.name,b=b.name),baseline="a",loads=LOADS,pitch_mm=.5)))
    trial=portfolio.load(file,refine=True)
    assert not trial["unresolved"]
    t=Snapshot(a).thickness["F.Cu"]
    ja,jb=1/(t*.2),1/(t*.5)
    assert trial["records"]["a"]["samples"][crowding.AXIS]==pytest.approx(
        [math.sqrt((2.5*ja**2+jb**2)/3.5)]*3)
    assert trade.interval(trial["records"]["b"],crowding.AXIS)==pytest.approx([jb,jb])
