# SPDX-License-Identifier: GPL-3.0-or-later
"""Scale only for display and never treat a measurement as a preference."""
import json

import pytest
from haslam.review import contrast, trade
from haslam.review.__main__ import main
from test_review_r10diagnostics import item


def test_named_voltage_vs_magnetic_vs_power(tmp_path,capsys):
    def candidate(w,uv,loop):
        row=item(w,signed={"sense_V/ref":[uv*1e-6]*2})
        row["samples"].update({"sense_V/ref":[abs(uv)*1e-6]*2, "drive_area_mm2/hot":[loop,loop]})
        return row
    menu=trade.rank(dict(original=candidate(1,2,6),compact=candidate(.8,3,3),
                         guarded=candidate(.9,1,4)),"original")
    report=tmp_path/"compare.json"
    report.write_text(json.dumps(menu))
    assert main(["--report",str(report),"--tradeoffs"])==0
    v=json.loads(capsys.readouterr().out)
    assert v["retained"]==["compact","guarded"]
    assert v["order"]==["original","compact","guarded"]
    assert v["measurements"]["sense_uV/ref"]==[2.,3.,1.]
    assert v["vs_input"]["sense_uV/ref"]=={"lower":["guarded"],"higher":["compact"]}
    assert v["only_separated_minimum"]=={"dc_uW":"compact","sense_uV/ref":"guarded","loop_mm2/hot":"compact"}
    assert "recommended" not in v
    menu=trade.rank(dict(a=candidate(1,2,6),b=candidate(.5,-1,3)),"a")
    v=contrast.contrasts(menu)
    assert v["flags"]["b"]["polarity_changed"]==["sense_V/ref"]
    assert "sense_uV/ref" not in v["only_separated_minimum"]
    assert v["signed"]["sense_uV/ref"]["b"]==-1.
    assert len(v["retained"])==2
    report.write_text("{}")
    with pytest.raises(SystemExit):
        main(["--report",str(report),"--tradeoffs"])


def test_diagnostic_cannot_nominate_and_missing_is_not_zero():
    bad=item(.5,"coupling polarity reversed on pulse",signed={"mutual_nH/pulse":[-1.,2.]})
    v=contrast.contrasts(trade.rank(dict(a=item(1),b=bad,c=item(.3,"split_nets")),"a"))
    assert v["measurements"]["dc_uW"]==[1e6,5e5,None]
    assert v["only_separated_minimum"]=={}
    assert v["flags"]["b"]["independent_readings_only"]
    assert v["flags"]["c"]["withheld"]==["split_nets"]


def test_carrier_per_corner_and_limits_of_precision():
    a,b=item(1.),item(.5)
    for r,factor in ((a,1.),(b,.5)):
        for h in (1,3,5):
            r["samples"][f"source_moment_rms_A_mm2/SW/hot/{h}"]=[factor]*2
            r["samples"][f"injection_rms_A/SW/idle/{h}/J1.1/open"]=[factor*1e-6]*2
    a["grid_samples"]={"probe_W":[.2]}
    plan=trade.rank(dict(a=a,b=b),"a")
    view=contrast.contrasts(plan)
    assert "dc_uW" not in view["only_separated_minimum"]
    assert view["measurements"]["moment_A_mm2/SW/hot/1"]==[1.,.5]
    assert view["measurements"]["injection_uA/SW/idle/1/J1.1/open"]==[1.,.5]
    assert view["not_shown"]==4
    assert len(plan["axes"])==8
    a["fill_precision"]=[1]
    assert not contrast.contrasts(plan)["only_separated_minimum"]
