# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power-distribution proposal invariants and independent geometry replay."""
from collections import defaultdict
import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import shapely as sh

from haslam.review.dc import Snapshot
from haslam.review.distribute import _rings, infer_compact, propose
from test_review_dc import pad, pcb, track


FLOW = {"V": {"A.1": 1., "B.1": -1.}}
PAIR = {**FLOW, "G": {"C.1": -1., "D.1": 1.}}
PATH = pad("A", 0) + pad("B", 10) + track(0, 10, .2)


def polygons(trial):
    grouped = defaultdict(list)
    for t in trial["geometry"]["tracks"]:
        grouped[t["net"]].append(sh.LineString([t["start"], t["end"]]).buffer(t["width"]/2))
    for p in trial["geometry"]["pours"]:
        region = sh.Polygon(p["ring"])
        assert region.is_valid and region.area > 0
        assert not region.interiors and 3 <= len(p["ring"]) <= 512
        grouped[p["net"]].append(region)
    return {net: sh.union_all(parts) for net, parts in grouped.items()}


def replay(tmp_path, pieces, trial):
    for t in trial["geometry"]["tracks"]:
        net, layer = t["net"], t["layer"]
        a, b = t["start"], t["end"]
        pieces += (f'(segment (start {a[0]} {a[1]})(end {b[0]} {b[1]})'
                   f'(width {t["width"]})(layer "{layer}")(net "{net}"))')
    for p in trial["geometry"]["pours"]:
        coords = " ".join(f"(xy {x} {y})" for x,y in p["ring"])
        net, layer = p["net"], p["layer"]
        pieces += f'(zone (net "{net}")(layer "{layer}")(filled_polygon (layer "{layer}")(pts {coords})))'
    return Snapshot(pcb(tmp_path,pieces,"replay"))


def test_normalized_current_and_single_parent(tmp_path):
    path = pcb(tmp_path, PATH)
    data = path.read_bytes()
    snap = Snapshot(path)
    low_amp = {"V": {"A.1": 1.e-6, "B.1": -1.e-6}}
    full = propose(snap,FLOW)
    small = propose(snap,low_amp)
    json.dumps(full,allow_nan=False)
    assert full["trials"] and full["trials"] == small["trials"]
    assert full["loads_sha256"] != small["loads_sha256"]
    assert propose(snap,FLOW,limit=1)["trials"] == full["trials"][:1]
    assert path.read_bytes() == data and not snap.fills
    assert snap.saved.board_sha256 == full["board_sha256"]
    trial = full["trials"][0]
    candidate = replay(tmp_path,PATH,trial)
    for pitch in (.5,.25):
        old = snap.solve("V",FLOW["V"],pitch=pitch)
        new = candidate.solve("V",FLOW["V"],pitch=pitch)
        assert new["loss_W"] < old["loss_W"] and new["drop_V"] < old["drop_V"]


def test_opposite_side_of_an_obstacle(tmp_path):
    parts = PATH + track(1, 9, .2, .85, net="SIG")
    snap = Snapshot(pcb(tmp_path,parts))
    trials = propose(snap,FLOW,fixed=["SIG"])["trials"]
    assert trials
    for trial in trials:
        if trial["kind"] == "sided":
            continue
        v = polygons(trial)["V"]
        at_middle = v.intersection(sh.LineString([(5,-5),(5,5)]))
        assert abs(at_middle.bounds[1]) > at_middle.bounds[3]
        assert v.distance(snap._strokes["SIG","F.Cu"][0][1]) >= .5
    protected = propose(snap,FLOW,fixed=["V"])
    assert not protected["trials"] and "V" in protected["skipped"]


def test_sided_growth_at_minimum_gap_and_tight_pad(tmp_path):
    parts = PATH + track(1, 9, .2, .4, net="REF")
    parts += pad("P",5,-1,net="CTRL")
    snap = Snapshot(pcb(tmp_path,parts))
    candidates = propose(snap,FLOW,fixed=["REF","CTRL"])["trials"]
    sided = next(t for t in candidates if t["kind"]=="sided")
    addition = polygons(sided)["V"]
    assert addition.bounds[1] < -.5
    for n, g, _ in snap._shapes["F.Cu"]:
        if n != "V":
            assert addition.distance(g) >= .2
    after = replay(tmp_path,parts,sided)
    assert after.solve("V",FLOW["V"])["loss_W"] < snap.solve("V",FLOW["V"])["loss_W"]


def test_compact_evidence_requires_topology(tmp_path):
    parts = pad("U1",0).replace('(net "V")','(net "V")(pinfunction "SW")')
    parts += pad("SW1",3)
    assert not infer_compact(Snapshot(pcb(tmp_path,parts)), FLOW)
    parts += pad("L1",8)[:-1]
    parts += '(pad "2" smd rect (at 2 0)(size 1 1)(layers "F.Cu")(net "OUT")))'
    hints = infer_compact(Snapshot(pcb(tmp_path,parts,"series")), FLOW)
    assert "L1" in hints["V"][0] and "U1.1" in hints["V"][0]


def test_both_competing_rails_get_room(tmp_path):
    parts = PATH + pad("C",0,2,net="G") + pad("D",10,2,net="G") + track(0,10,.2,2,net="G")
    snap = Snapshot(pcb(tmp_path,parts))
    result = propose(snap,PAIR)
    for trial in result["trials"]:
        claims = polygons(trial)
        if len(claims)==2:
            gap = .2 if trial["kind"] == "sided" else .5
            assert claims["V"].distance(claims["G"]) >= gap
    first = result["trials"][0]
    assert first["nets"]==["G","V"]
    candidate = replay(tmp_path,parts,first)
    for n,v in PAIR.items():
        assert candidate.solve(n,v)["loss_W"] < snap.solve(n,v)["loss_W"]
    scoped = propose(snap,PAIR,targets=["V"],compact=["V"])
    for trial in scoped["trials"]:
        assert trial["nets"]==["V"]
        assert sh.box(-.5,-.5,10.5,.5).covers(polygons(trial)["V"])


def test_locked_and_disconnected(tmp_path):
    snapped = Snapshot(pcb(tmp_path,PATH.replace("(segment","(segment (locked yes)")))
    assert "locked" in propose(snapped,FLOW)["skipped"]["V"]
    disconnected = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10),"split"))
    skipped = propose(disconnected,FLOW)
    assert not skipped["trials"] and "disconnected" in skipped["skipped"]["V"]


def test_affected_plane_and_keepout(tmp_path):
    plane = '(zone (net "G")(layer "F.Cu") (filled_polygon (layer "F.Cu")(pts (xy -2 0.8)(xy 12 0.8)(xy 12 2)(xy -2 2))))'
    parts = PATH + plane + pad("C",0,1.4,net="G") + pad("D",10,1.4,net="G")
    snap = Snapshot(pcb(tmp_path,parts))
    protected = propose(snap,PAIR,fixed={"G"})
    for trial in protected["trials"]:
        assert polygons(trial)["V"].distance(snap.fills["G"]["F.Cu"][0]) >= .5
    for trial in propose(snap,PAIR)["trials"]:
        assert not trial["exposed_planes"]
    area = '''(zone (net "")(layer "F.Cu")
      (keepout (tracks allowed)(vias allowed)(copperpour not_allowed))
      (polygon (pts (xy 2 -3)(xy 8 -3)(xy 8 3)(xy 2 3))))'''
    keep = Snapshot(pcb(tmp_path,PATH+area,"keep"))
    assert keep.board.keepouts
    trials = propose(keep,FLOW)["trials"]
    assert trials and all(polygons(t)["V"].disjoint(sh.box(2,-3,8,3)) for t in trials)


def test_split_rings_are_native_writer_compatible(monkeypatch):
    monkeypatch.setitem(sys.modules,"pcbnew",SimpleNamespace())
    cad = runpy.run_path(str(Path(__file__).resolve().parents[2]/"tools/review/campaign/cad.py"))
    g = sh.Point(0,0).buffer(5,quad_segs=200).difference(sh.box(-2,-1,1,1))
    parts = list(_rings(g))
    assert len(parts) >= 2
    assert sh.union_all(parts).symmetric_difference(g).area < 1.e-4
    for part in parts:
        cad["polygon"]([list(p) for p in part.exterior.coords[:-1]])


def test_split_zone_reunites_thin_tab_without_filling_a_hole():
    from haslam.review.distribute import _zone_parts, _ZONE_WEB
    # The cut through the hole at x=5 also clips off a 100 µm tab of
    # the top arm. It cannot stand alone as a 250 µm minimum web zone.
    body = sh.box(0,0,10,4).difference(sh.box(4,1,6,3))
    g = body.union(sh.box(0,4,1,5)).union(sh.box(0,4.5,5.1,5))
    from shapely.affinity import rotate
    for shape in (g, rotate(g,90)):
        assert any(p.buffer(-_ZONE_WEB/2).is_empty for p in _rings(shape))
        parts, material = _zone_parts(shape)
        assert all(not p.buffer(-_ZONE_WEB/2).is_empty and not p.interiors for p in parts)
        assert sh.union_all(parts).symmetric_difference(shape).area < 1.e-9
        assert material.equals(shape)


def test_unprintable_zone_does_not_grow_or_inflate_the_estimate():
    from haslam.review.distribute import _zone_parts, _ZONE_WEB
    good = sh.box(0,0,3,_ZONE_WEB)
    isolated = sh.box(4,0,6,_ZONE_WEB/2)
    parts, material = _zone_parts(sh.union_all([good,isolated]))
    assert len(parts)==1 and parts[0].equals(good) and material.equals(good)
    parts, material = _zone_parts(isolated)
    assert not parts and material.is_empty


def test_diagonal_grid_corners_and_unchanged_request_bytes(monkeypatch):
    from haslam.review.stage import _polygon
    from haslam.review.summary import digest
    monkeypatch.setitem(sys.modules,"pcbnew",SimpleNamespace())
    cad = runpy.run_path(str(Path(__file__).resolve().parents[2]/"tools/review/campaign/cad.py"))
    # The first four points form a 45-degree edge in integer nanometres.
    # Binary floating-point precision can hide the redundant vertices.
    run = [(101.234567,110.234567),(101.544567,109.924567),
           (101.855678,109.613456),(102.234567,109.234567)]
    remainder = [(103.,111.),(101.,111.)]
    expected = {(round(x*1e6),round(y*1e6)) for x,y in [run[0],run[-1],*remainder]}
    for i in range(6):
        points = run+remainder
        part, = _rings(sh.Polygon(points[i:]+points[:i]))
        ring = [list(p) for p in part.exterior.coords[:-1]]
        assert len(_polygon(ring)) == 4
        assert set(cad["polygon"](ring)) == expected

    # A genuine corner one nanometre away from the diagonal must survive.
    clean = sh.Polygon([run[0],(101.544567,109.924568),run[-1],*remainder])
    old = sh.set_precision(clean,1.e-6).simplify(0.)
    part, = _rings(clean)
    assert len(part.exterior.coords) == 6
    assert digest(old.exterior.coords[:]) == digest(part.exterior.coords[:])


def test_invalid_controls():
    for request in (dict(limit=False),dict(limit=0),dict(pitch=float("nan")),dict(pitch=0),
                    dict(compact="V"),dict(fixed="V"),dict(targets=["missing"])):
        with pytest.raises(ValueError):
            propose(None,FLOW,**request)
