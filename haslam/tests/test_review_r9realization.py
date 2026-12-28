# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DRC and net/geometry preservation are separate properties."""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from shapely.geometry import Polygon

from haslam.board.model import Track, Via, Zone
from haslam.review import realization as R


def copper():
    return SimpleNamespace(
        tracks=[Track("a","G","F.Cu",.42,(3.,2.),(4.,2.)), Track("b","G","F.Cu",.4,(3.,2.),(4.,2.),(3.5,1.5))],
        vias=[Via("c","G",4.,2.,.6,.3,["F.Cu","B.Cu"])],
        zones=[Zone("d","Z","G",["B.Cu"],Polygon([(0,0),(3,0),(3,5),(0,5)]))])


def test_net_migration_visible_across_save():
    b = copper()
    before = R.inventory(b)
    witness = R.receipt(before)
    for t in [*b.tracks, *b.vias]:
        t.net = "OUT"
    delta = R.differences(before, R.inventory(b))
    for key in ("tracks","vias"):
        assert delta[key]["changed_net_example"] == dict(requested="G",saved="OUT")
        assert delta[key]["missing"] == delta[key]["unexpected"]
    with pytest.raises(ValueError, match="net assignments.*tracks, vias"):
        R.require(b, witness)


def test_reordering_and_regeneration():
    b = copper()
    witness = R.receipt(R.inventory(b))
    b.tracks = [replace(t,start=t.end,end=t.start,uuid="new"+t.uuid) for t in reversed(b.tracks)]
    b.zones[0].outline = Polygon([(3.,0.),(0.,0.),(0.,5.),(3.,5.)])
    b.zones.append(replace(b.zones[0],teardrop=True))
    assert R.require(b, witness) == witness


def test_each_relevant_mutation_changes_identity():
    def changes(b):
        t = b.tracks[1]
        v = b.vias[0]
        z = b.zones[0]
        yield "tracks", replace(t, width=t.width+.000001)
        yield "tracks", replace(t, layer="B.Cu")
        yield "tracks", replace(t, mid=(3.51,1.5))
        yield "tracks", replace(t, mid=None)
        yield "tracks", replace(t, locked=True)
        yield "vias", replace(v, size=v.size+.1)
        yield "vias", replace(v, drill=v.drill+.1)
        yield "vias", replace(v, layers=["F.Cu","In1.Cu"])
        yield "zones", replace(z, net="other")
        yield "zones", replace(z, priority=3)
        yield "zones", replace(z, outline=Polygon([(0,0),(3,0),(3,5),(0,5)], [[(1,1),(2,1),(1,2)]]))
    witness = R.receipt(R.inventory(copper()))
    for name, change in changes(copper()):
        b = copper()
        getattr(b,name)[-1] = change
        with pytest.raises(ValueError, match=name):
            R.require(b, witness)


def test_stage_receipt_survives_serialization_and_protects_portfolio(tmp_path):
    import json
    from haslam.review import portfolio
    from haslam.review.stage import stage
    from haslam.review.dc import Snapshot
    from test_review_r8stage import inputs, bind
    from test_review_r8assist import ID

    src, snapshot, report = inputs(tmp_path)
    key = bind(report, {"tracks":{ID:.34}})
    staged = stage(snapshot,report,key,tmp_path/"staged")
    result = tmp_path/"staged"/staged["board"]
    routes = json.loads(json.dumps(staged["routes"]))
    R.require(Snapshot(result).board,routes)
    file = tmp_path/"compare.json"
    spec = dict(boards=dict(input=src.name, trial=str(result.relative_to(tmp_path))), baseline="input",
                loads={"V":{"A.1":1., "B.1":-1.}}, pitch_mm=.5, routes=dict(trial=routes))
    file.write_text(json.dumps(spec))
    result.write_bytes(src.read_bytes())
    with pytest.raises(ValueError,match="net assignments.*tracks"):
        portfolio.load(file)
    spec["routes"] = {"omitted":routes}
    file.write_text(json.dumps(spec))
    with pytest.raises(ValueError,match="route receipts"):
        portfolio.load(file)


def test_multiplicity():
    witness = R.receipt(R.inventory(copper()))
    for name in ("tracks","vias","zones"):
        b = copper()
        rows = getattr(b,name)
        rows.append(rows[0])
        with pytest.raises(ValueError, match=name):
            R.require(b, witness)
