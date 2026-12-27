# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An escape is part of the movable module and the original remains available."""
from copy import deepcopy
import json
from pathlib import Path

import shapely as sh

from haslam.board.model import Keepout
from haslam.board.transform import place_geom
from haslam.module import plan
from haslam.place.legalize import pad_shape
from haslam.stage import dispatch, egress, integrate, switching
from test_stage_halo_offer import fixture


def example():
    board, module=fixture()
    module["screen"]=dict(trapped_ports=0,unlaunched_ports=1)
    pin=dict(ref="U1",number="3",net="SW",layers=["F.Cu"],status="via",
             clearance_mm=.15,width_mm={"F.Cu":.15},via_mm=[.6,.3])
    return board,module,pin


def test_fanout_transports_contact_and_via_without_via_in_pad():
    board,module,pin=example()
    original=deepcopy(module)
    alt=egress.fanout(board,module,[pin])
    assert module==original and alt["screen"]["unlaunched_ports"]==0
    anchor=next(f for f in board.footprints if f.ref==pin["ref"])
    pad=next(q for q in anchor.pads if q.number==pin["number"])
    for angle in (0.,22.5,90.,180.):
        p=plan(board,alt,anchor.ref,at=(18.,12.,angle))
        assert not p["vias_dropped"] and not integrate.internal_conflicts(board,p)
        v,=p["vias"]
        pt=sh.Point(v["x"],v["y"])
        land=place_geom(pad_shape(pad),*p["moves"][anchor.uuid])
        assert land.distance(pt)>v["size"]/2
        stubs=[sh.LineString([t["a"],t["b"]]).buffer(t["width"]/2)
               for t in p["tracks"] if t["net"]==pin["net"]]
        assert v["net"]==pin["net"] and len(stubs)>0
        assert sh.union_all([land,*stubs,pt.buffer(v["size"]/2)]).geom_type=="Polygon"
    board.keepouts.append(Keepout("blocked","no drill",["*.Cu"],board.outline[0],vias=True,
                                  footprint=anchor.uuid))
    assert not egress.fanout(board,module,[pin])


def test_dispatch_preserves_offer_and_halo_for_each_fanout(tmp_path,monkeypatch):
    board,module,pin=example()
    planar=dict(pin,net="control",number="8",status="planar")
    evidence=dict(pin_egress=dict(ports=[pin,planar],unknown=[],trapped=[]))
    calls=[]
    fanout=egress.fanout
    def capture(b,m,pins,*,ports=None):
        calls.append((pins,ports))
        return fanout(b,m,pins)
    monkeypatch.setattr(egress,"fanout",capture)
    monkeypatch.setattr(switching,"variant",lambda *a,**kw:(module,evidence,None))
    path=tmp_path/"in.kicad_pcb"
    path.write_text("fixture")
    cell=dict(cell=module["source"]["cell"],reason=None)
    report=dispatch._offers(board,path,tmp_path,[cell],1,None)
    assert calls==[([pin],[pin,planar])]
    files=[Path(report["offers"])/r["file"] for r in cell["offers"]]
    assert len(files)==4
    assert [e["metrics"]["unlaunched_ports"] for e in cell["offers"]] == [1,1,0,0]
    assert [len(json.loads(f.read_text())["vias"]) for f in files]==[0,0,1,1]
    menu=integrate.menus(integrate.load_modules(files))[cell["cell"]]
    assert [m["screen"]["unlaunched_ports"] for _,m in menu]==[0,0,1,1]


def test_only_comparable_fanouts_get_priority():
    cheap=dict(obj={"W.stage":.01,"trapped_ports":0,"unlaunched_ports":2})
    escaped=dict(obj={"W.stage":.02,"trapped_ports":0,"unlaunched_ports":0})
    front=integrate.non_dominated([cheap,escaped])
    assert len(front)==2 and integrate.pick(front)[0]==1
    assert integrate.pick(front,axes=("W",))[0]==0
    del cheap["obj"]["unlaunched_ports"]
    front=integrate.non_dominated([cheap,escaped])
    assert len(front)==2 and integrate.pick(front)[0]==0


def test_landing_can_be_legal_yet_seal_a_neighbour(monkeypatch):
    board, _, pin = example()
    # A 1.2 mm mouth opens to the right. A 0.6 mm via in its centre is
    # legal against each wall but leaves no centreline for the other pad.
    rows = [
        ("F.Cu", "SW", sh.box(-.2, -.2, .2, .2), .2, None, ("U1", "3"), False),
        ("F.Cu", "S", sh.box(-.2, 1.5, .2, 1.9), .2, None, ("U1", "7"), False),
        ("F.Cu", "GND", sh.box(-1, -.9, 1, -.6), .2, None, None, False),
        ("F.Cu", "GND", sh.box(-1, .6, 1, .9), .2, None, None, False),
        ("F.Cu", "GND", sh.box(-1, -.7, -.6, .7), .2, None, None, False),
    ]
    monkeypatch.setattr(egress.port_escape, "_regions", lambda b, cu: iter(rows))
    neighbor = dict(pin, number="7", net="S")
    for status in ("planar", "via"):
        accept = egress._guard(board, dict(tracks=[], vias=[]), [], [dict(pin, status=status), neighbor])
        assert not accept("S", sh.LineString([(0, 1.7), (1.5, 1.7), (1.5, 0), (.9, 0)]), .15, .6, .3)
        assert accept("S", sh.LineString([(0, 1.7), (1.5, 1.7)]), .15, .6, .3)
