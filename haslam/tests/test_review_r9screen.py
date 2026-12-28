# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Concurrent edit constraints on small synthetic geometry, without native CAD."""
from collections import defaultdict
import json
from types import SimpleNamespace as Obj
import unittest

import shapely as sh

from haslam.board.model import Keepout, Rules, Track, Zone
from haslam.review.edit_screen import connectivity_changes, evaluate

F, B = "F.Cu", "B.Cu"
UID = "aa012345-0000-0000-1111-0123456789ab"


def scene():
    rules = Rules(clearance=.15, track_min=.1, via_min=.5, via_drill_min=.2,
                  hole_clearance=.2, hole_to_hole=.3, annular_min=.1, edge_clearance=.3)
    board = Obj(tracks=[], vias=[], zones=[], copper={}, keepouts=[], nets={},
                footprints=[], outline=[sh.box(0,0,10,10)], rules=rules)
    board.nets = {n:Obj(netclass="Default") for n in ("P","Q","V")}
    return Obj(board=board, z={F:0.,B:1.}, saved=Obj(layers=[]), _terminals={},
               _electrodes={}, _local_gap={}, _holes=[], _plated=defaultdict(list),
               _shapes=defaultdict(list), _strokes=defaultdict(list), pads={},
               fills=defaultdict(lambda:defaultdict(list)))


def track(net="P", y=4., w=.8, layer=F):
    return dict(net=net, layer=layer, width=w, start=[2,y], end=[8,y])


def via(net="Q", y=4.):
    return dict(net=net, layers=[F,B], size=.6, drill=.3, at=[5,y])


def old(s, net="P", y=4., uid=UID, locked=False):
    t = Track(uid,net,F,.2,(2,y),(8,y),locked=locked)
    geom = sh.LineString([t.start,t.end]).buffer(t.width/2)
    s.board.tracks.append(t)
    s._strokes[net,F].append((t,geom))
    s._shapes[F].append((net,geom,0))
    return t


def screen(s, *, geometry=None, edit=None, **kw):
    edit = dict(edit or {})
    if geometry is not None:
        edit["geometry"] = geometry
    response = evaluate(s, edit, editable=["P","Q"], **kw)
    json.dumps(response, allow_nan=False)
    return response


def kinds(response):
    return {r["kind"] for r in response["conflicts"]}


class EditScreenTest(unittest.TestCase):
    def test_two_edits_exceed_shared_space(self):
        s = scene()
        t = old(s)
        q = {"tracks":[track("Q",4.8)]}
        self.assertFalse(kinds(screen(s, geometry=q)))
        for ident in [UID, UID[:8]]:
            result = screen(s, geometry=q, edit={"tracks":{ident:.8}})
            self.assertEqual(result["conflict_count"],1)
            pair = result["conflicts"][0]
            self.assertEqual(pair["item"], {"uuid":ident})
            self.assertEqual(pair["other"], {"kind":"tracks","index":0})
            self.assertEqual(pair["sum_limit_mm"],1.3)
            self.assertEqual(t.width,.2)

    def test_changed_pair_with_nothing_existing(self):
        s = scene()
        both = [track("P",6.35,.98), track("Q",7.65,1.7)]
        report = screen(s,geometry={"tracks":both})
        self.assertEqual(report["conflicts"][0]["sum_limit_mm"],2.3)
        both[1]["layer"] = B
        self.assertFalse(kinds(screen(s,geometry={"tracks":both})))

    def test_drill_independent_of_land_clearance(self):
        s = scene()
        s.board.rules.hole_clearance = .4
        args = {"tracks":[track(w=.2)],"vias":[via(y=4.6)]}
        self.assertEqual(kinds(screen(s,geometry=args)),{"other drill"})
        old(s)
        args.pop("tracks")
        self.assertEqual(kinds(screen(s,geometry=args)),{"drill to copper"})
        s._plated[F].append(("Q",sh.Point(5,4.6).buffer(.15)))
        self.assertIn("existing hole", kinds(screen(s,edit={"tracks":{UID:.3}})))

    def test_same_net_drill_spacing(self):
        s = scene()
        items = [via(y=4),via(y=4.5)]
        self.assertEqual(kinds(screen(s,geometry={"vias":items})), {"drill spacing"})
        s._holes.append(sh.Point(5,4.35).buffer(.2))
        self.assertIn("existing drill spacing",kinds(screen(s,geometry={"vias":items[:1]})))

    def test_artwork_and_edge_are_distinct(self):
        s = scene()
        s.board.rules.severities["copper_edge_clearance"] = "ignore"
        a = sh.box(3,.2,3.5,.5)
        s._shapes[F].append(("",a,0))
        row = screen(s,geometry={"tracks":[track(y=.4,w=.3)]})
        self.assertEqual(row["conflicts"][0]["blocker"]["kind"], "artwork")
        self.assertIn("board edge",{q["kind"] for q in row["advisories"]})

    def test_issued_veto_and_unresolved_approvals(self):
        s = scene()
        old(s)
        row = screen(s,edit={"width":{"P":.15}}, compact=["P"])
        self.assertEqual(row["conflict_count"],0)
        self.assertEqual(row["advisory_count"],1)
        row = screen(s,edit={"width":{"P":.3}},protected=["P"])
        self.assertIn("protected or ambiguous track",kinds(row))
        old(s,"Q",5,"aa012345-other")
        self.assertIn("unknown or ambiguous track",kinds(screen(s,edit={"tracks":{UID[:8]:1}})))
        old(s,"P",6,"locked",True)
        self.assertIn("protected or unavailable net", kinds(screen(s,geometry={"tracks":[track()]})))

    def test_unknown_immutable_and_yielding_fills(self):
        s = scene()
        poly=sh.box(2,3,5,5)
        z=Zone("zone","","Q",[F],poly,clearance=.4)
        s.board.zones.append(z)
        args={"tracks":[track("P",5.5,.3)]}
        self.assertEqual(kinds(screen(s,geometry=args)),{"unknown fill"})
        s.saved.layers.append(Obj(zone=z.uuid,layer=F,status="saved_unverified",polygons=(poly,)))
        s._shapes[F].append(("Q",poly,0))
        s.fills["Q"][F].append(poly)
        handled=screen(s,geometry=args)
        self.assertEqual(handled["conflict_count"],0)
        self.assertEqual(handled["displaced_fill_candidates"],["Q"])
        z.locked=True
        self.assertEqual(kinds(screen(s,geometry=args)),{"fixed fill"})
        self.assertEqual(kinds(screen(s,geometry={"pours":[dict(net="P",layer=F,
                                        ring=[[1,2],[7,2],[1,5]])]})),{"fixed fill"})

    def test_constraints_and_bounded_diagnostics(self):
        s = scene()
        s.board.keepouts.append(Keepout("KO","access",[F],sh.box(3,3,8,6),
                                       tracks=True,vias=True,copperpour=True))
        edit = {"tracks":[track(),track("Q",5.)],"vias":[via(y=4.15)]}
        short = screen(s,geometry=edit,limit=1)
        full = screen(s,geometry=edit,limit=0)
        self.assertEqual(short["conflict_count"],len(full["conflicts"]))
        self.assertEqual(len(short["conflicts"]),1)
        self.assertIn("keepout",kinds(full))
        with self.assertRaises(ValueError):
            screen(s,geometry=edit,limit=-1)

    def test_post_save_island_and_short(self):
        before=Obj(connectivity={"terminal_groups":{"P":[["C1","U1"],["J1"]]}})
        after=Obj(connectivity={"terminal_groups":{"P":[["U1"],["C1"],["J1"]]},
                                 "possible_shorts":[{"nets":["P","Q"],"layer":F}]})
        self.assertEqual(connectivity_changes(before,before)["count"],0)
        report=connectivity_changes(before,after)
        self.assertEqual(report["count"],2)
        self.assertEqual({d["kind"] for d in report["changes"]},{"new split","new possible short"})

    def test_repeated_package_pin(self):
        def snapshot(*groups):
            return Obj(connectivity={"terminal_groups":{"P":groups}})
        before=snapshot(["U1.2","C1.1","U1.2"])
        same=snapshot(["C1.1","U1.2","U1.2"])
        after=snapshot(["U1.2","C1.1"],["U1.2"])
        self.assertEqual(connectivity_changes(before,same)["count"],0)
        self.assertEqual(connectivity_changes(before,after)["changes"][0]["kind"],"new split")

    def test_geometry_validation_and_unknown_access(self):
        s=scene()
        self.assertEqual(kinds(screen(s,geometry={"tracks":[dict(track(),mid=[3,5])]})),
                         {"invalid geometry fields"})
        self.assertEqual(kinds(screen(s,geometry={"tracks":[track(layer="X.Cu")]})),
                         {"unknown layer"})
        with self.assertRaises(ValueError):
            evaluate(s, {}, editable="POWER")

    def test_foreign_per_pad_gap(self):
        s=scene()
        obstacle=sh.box(3,5,7,5.5)
        s._shapes[F].append(("Q",obstacle,0))
        s._terminals={"Q":[("U1.1",0)]}
        s._local_gap[id(obstacle)]=.5
        row=screen(s,geometry={"tracks":[track(y=4.2)]})
        self.assertEqual(row["conflicts"][0]["blocker"]["pin"],"U1.1")


if __name__ == "__main__":
    unittest.main()
