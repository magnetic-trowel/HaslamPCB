# SPDX-License-Identifier: GPL-3.0-or-later
import copy

import pytest

from field_cost14 import inspect, statistics


def receipt():
    p=dict(shape=[2,26,27],cpu_s=16,elapsed_s=18,peak_kib=145,terminal_s=3,
           electric_s=10.0,terminal_error=None,electric_error=None,thermal_error="held",
           thermal=None,energy=1.e-12,kcl=1.e-11)
    return dict(board="led",arm="capacity",artifact_sha="geometry",strict=True,
                measurements={"paired":{"probe_mm":[.1,.2]}},fv_seconds=104.,fv_complete=False,
                fields={"0.1":dict(p,mesh="a"),"0.2":dict(p,mesh="b"),"0.3":dict(p,mesh="c")})


def test_alias_dedup_and_unmatched():
    a=receipt()
    b=dict(a,arm="fit")
    c=dict(a,arm="hybrid",measurements={"all":{"probe_mm":[.2,.3]}},artifact_sha="c")
    trials,probes=inspect("both-led",[a,b,c,dict(a,arm="retry",strict=False)])
    q,=statistics("both-led",trials,probes)
    assert (q["labels"],q["artifacts"],q["paired_artifacts"],q["generated_artifacts"])==(3,2,1,1)
    assert q["paired_cpu_s"]==32 and q["retained_cpu_s"]==96
    assert q["paired_peak_KiB"]==145 and q["recorded_fv_s"]==208


def test_holds_stay_holds():
    a=receipt()
    t,r=inspect("x",[dict(a,fields={},measurements={})])
    q,=statistics("x",t,r)
    assert q["paired_peak_KiB"] is None and not r
    with pytest.raises(ValueError):
        inspect("x",[dict(a,fields={})])
    b=copy.deepcopy(a)
    b["fields"]["0.2"]["mesh"]="a"
    with pytest.raises(ValueError):
        inspect("x",[b])
    b["fields"]["0.2"]["mesh"]="c"
    with pytest.raises(ValueError):
        inspect("x",[a,b])
    b["fields"]["0.2"]["cpu_s"]=float("nan")
    with pytest.raises(ValueError):
        inspect("x",[b])
