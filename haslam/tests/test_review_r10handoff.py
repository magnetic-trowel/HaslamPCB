# SPDX-License-Identifier: GPL-3.0-or-later
"""Portable choice, staging and harmonic coverage."""
from copy import deepcopy
import json

import pytest

from haslam.review import spectral_axes as spectrum, trade
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb
from test_review_r10layout_links import FRAME


def test_reserve_short_connection_round_trip(tmp_path,capsys):
    p=pcb(tmp_path,FRAME+pad("J1",-4)+pad("R1",4))
    original=p.read_bytes()
    def put(name, obj):
        path=tmp_path/(name+".json")
        path.write_text(json.dumps(obj))
        return path
    def invoke(*args):
        assert main([str(s) for s in args])==0
        return json.loads(capsys.readouterr().out)
    spec=put("req", {"opens":["V"]})
    r=invoke(p,"--reserve",spec)
    assert [e["net"] for e in r["reservations"]]==["V"]
    menu=put("menu",r)
    assert invoke("--report",menu,"--next")["suggestions"][0]["id"]=="R1"
    dst=tmp_path/"reserved"
    out=invoke(p,"--report",menu,"--variant","all","--stage",dst)
    t,=Snapshot(dst/out["board"]).board.tracks
    assert t.net=="V" and not t.locked and t.start==(-4.,0.) and t.end==(4.,0.)
    assert p.read_bytes()==original
    hold=put("protected",dict(preserve_nets=["V"]))
    assert invoke(p,"--reserve",spec,"--checks",hold)["reservations"]==[]
    reserved=put("authorize",dict(opens=["V"],route_sensitive=["V"]))
    invite=invoke(p,"--reserve",reserved,"--checks",hold)
    assert invite["reservations"][0]["net"]=="V"
    with pytest.raises(SystemExit):
        invoke(p,"--reserve",put("unknown",dict(route_sensitive=["V"])),"--checks",hold)
    r["reservations"][0]["points_mm"][0][0]=-1.
    bad=tmp_path/"forged"
    with pytest.raises(SystemExit):
        invoke(p,"--report",put("altered",r),"--variant","R1","--stage",bad)
    assert not bad.exists()
    p.write_bytes(original+b"\n")
    with pytest.raises(SystemExit):
        invoke(p,"--report",menu,"--variant","R1","--stage",bad)
    assert not bad.exists()


def test_compare_harmonics_on_matching_package_assumptions():
    def harmonic(value,n=1):
        return dict(n=n,frequency_Hz=n*1e6,source_moment_rms_A_mm2=value,uniform_field_V_per_T=1.)
    def case(value,link):
        return dict(operating="on", harmonic_context={"units":"RMS"},
                    corners={"on":dict(magnetic_harmonics=[harmonic(value),harmonic(value,3)],
                    electric_harmonics=[dict(n=1,injected_rms_A={"/ADC":{"fixed":2e-6}})],
                    straight_links=dict(magnetic_harmonics=[harmonic(link)]))})
    def row(a,b):
        axes, missing = {}, []
        spectrum.record("/SW",(case(a,b),case(a,b)),axes,missing)
        return dict(samples=axes,missing=missing,signature="same",issues=[])
    a, b = row(5,1), row(2,3)
    key="source_moment_rms_A_mm2/~1SW/on/1"
    assert a["samples"][key]==[5,5] and a["samples"]["linked_"+key]==[1,1]
    assert a["samples"]["injection_rms_A/~1SW/on/1/~1ADC/fixed"]==[2e-6]*2
    ranking=trade.rank(dict(base=a,offer=b),"base",prefer=key)
    assert ranking["frontier"]==["base","offer"]
    assert key in trade.ranges(ranking)["choices"]["offer"]["absolute"]
    assert key[:-1]+"3" not in trade.ranges(ranking)["choices"]["offer"]["absolute"]
    short=spectrum.carrier(case(5,1),case(4,2))["carrier"]
    assert short["source_moment_rms_A_mm2"]==[1,5]
    assert short["largest_injection"]["net"]=="/ADC"
    failed=case(5,1)
    del failed["corners"]["on"]["magnetic_harmonics"]
    data=deepcopy(a)
    spectrum.extend("/SW", failed, data)
    assert key in data["missing"] and key not in data["samples"]
    axes,missing={},[]
    spectrum.record("/SW",(failed,case(4,3)),axes,missing)
    assert key in missing and key not in axes
