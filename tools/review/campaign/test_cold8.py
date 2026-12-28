# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run under the isolated full Haslam environment with campaign/ on PYTHONPATH."""
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest

try:
    import cold8 as c
    from haslam.board.model import Board, Footprint, Keepout, Pad, Stackup, Track
    import shapely as sh
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in ("haslam","numpy","shapely","compare19n6"):
        raise
    raise unittest.SkipTest("requires full Haslam verification environment") from exc


def sample_board():
    p=Pad("1","V","smd","rect",(1,.5),1.,0.,90.,3.,2.,["F.Cu"])
    f=Footprint("U1","A","lib","aa",2.,2.,0.,"F",False,pads=[p],body=[sh.box(-1,-1,1,1)])
    keep=Keepout("bb","arc",["F.Cu"],sh.box(1,0,2,5),tracks=True)
    return Board("file",10,footprints=[f],outline=[sh.box(0,0,10,10)],keepouts=[keep],
                 stackup=Stackup(["F.Cu","B.Cu"],[.035,.035],[1.53],[4.2]))


def field(pitch,loss=1.):
    return dict(mesh=dict(pitch_mm=pitch,topology={}),verified_capabilities=True,total=dict(complete=True),
                ledger=[dict(subject="U1",name="t_v_s",unit="s",typ=1e-9,lo=1e-9,hi=2e-9)],
                cells=[dict(cell="a",source="s",state="ok",L_loop_nH=1.,window=dict(pitch=pitch/2))],
                capabilities=dict(plan=dict(corners=2)),corners=dict(U1=[{"v":1},{"v":2}]),
                observations=[dict(id="loss.copper",unit="W",scope=dict(kind="dc_loss",nets=["V"],
                                       by_net=dict(V=loss),ac_W=loss/3),values=[loss,loss*2]),
                              dict(id="pickup.peak",unit="V",scope=dict(observer="FB",source="s"),
                                   values=[loss,-loss])])


def stats(loss):
    return dict(status="done",clean=True,contract_sha256="x",sources=dict(loads="h"),
                distinct_mesh={"V":True},
                dc={str(h):dict(sum_probe_loss_W=loss,nets={"V":dict(loss_W=loss,drop_V=loss)})
                    for h in c.DC},excitation={str(h):field(h,loss) for h in c.FIELD})


class Cold(unittest.TestCase):
    def test_pose_ignores_rotated_absolute_pad_coordinates(self):
        b=sample_board()
        f=b.footprints[0]
        p=replace(f.pads[0],x=2,y=1,uuid="moved")
        after=replace(b,footprints=[replace(f,rot=90,pads=[p])])
        self.assertEqual(c.identity(b,after,{}),[])
        self.assertIn("copper edit changed poses",c.identity(b,after,{},parent=b))
        after.footprints[0].pads[0].size=(1,1)
        self.assertIn("parts",c.identity(b,after,{}))

    def test_keepout_count_not_enough(self):
        b=sample_board()
        after=deepcopy(b)
        after.keepouts[0].outline=sh.box(1,1,2,5)
        self.assertIn("keepouts",c.identity(b,after,{}))
        after=deepcopy(b)
        after.keepouts[0].tracks=False
        self.assertIn("keepouts",c.identity(b,after,{}))

    def test_locked_and_protected(self):
        b=sample_board()
        t=Track("a","V","F.Cu",.2,(1,1),(2,1))
        b.tracks.append(t)
        after=replace(b,tracks=[replace(t,width=.3)])
        self.assertIn("protected copper",c.identity(b,after,{},parent=b,protected=["V"]))
        self.assertEqual(c.identity(b,after,{}),[])
        b.tracks[0].locked=True
        self.assertIn("locked copper",c.identity(b,after,{}))
        self.assertEqual(c.identity(after,b,{}),[])

    def test_invalid_loads(self):
        board=NS(nets={"V":None})
        for bad in ({"a":1,"b":-.5},{"a":False,"b":0},{"a":float("nan"),"b":-1}):
            with self.assertRaises(ValueError):
                c.validate({"V":bad},[],{},board)
        c.validate({"V":{"a":.005,"b":-.005}},[],{},board)

    def test_rules_not_sheet_names(self):
        with TemporaryDirectory() as td:
            p=Path(td)/"board.kicad_pro"
            def check(exclusions,sheet):
                p.write_text(json.dumps(dict(board=dict(design_settings=dict(drc_exclusions=exclusions)),
                                             sheets=[sheet])))
                return c.process(p)
            self.assertEqual(check([],"a"),check([],"b"))
            self.assertNotEqual(check([],"a"),check(["override"],"a"))

    def test_area_counts_overlap_once_and_avoids_same_net(self):
        board=sample_board()
        p=NS(pc=NS(board=board),pads={},
             all_fills={"SW":{"F.Cu":[sh.box(1,1,4,3),sh.box(2,1,4,3)],"B.Cu":[sh.box(2,1,4,3)]},
                        "GND":{"B.Cu":[sh.box(1,1,2,3)]}})
        info=c.switch_geometry(p,["SW"],["GND"])["compact"]["SW"]
        self.assertEqual(info["area_mm2"],10.)
        self.assertEqual(info["overlap_mm2"],2.)
        self.assertTrue(info["opposing"][0]["protected"])
        self.assertAlmostEqual(info["plate_pF"],.0088541878128*4.2*2/1.53)

    def test_identity_matches_measurements_but_not_missing_nets(self):
        a,b=stats(.01),stats(.02)
        self.assertEqual(c.pair(a,b)["worst_loss.copper"],"lower")
        b["excitation"]["0.32"]["observations"][0]["scope"]["by_net"].pop("V")
        self.assertEqual(c.pair(a,b)["worst_loss.copper"],"unavailable")

    def test_corners_and_ledger(self):
        a,b=stats(.01),stats(.02)
        for e in b["excitation"].values():
            e["ledger"][0]["typ"]=1.1e-9
        self.assertIn("field_unavailable",c.pair(a,b))
        b=stats(.02)
        b["excitation"]["0.42"]["corners"]["U1"][1]["v"]=3
        self.assertIn("field_unavailable",c.pair(a,b))

    def test_repeated_field_or_loop_mesh(self):
        a,b=stats(.01),stats(.02)
        b["excitation"]["0.32"]["mesh"]["pitch_mm"]=.42
        self.assertIn("field_unavailable",c.pair(a,b))
        b=stats(.02)
        b["excitation"]["0.32"]["cells"][0]["window"]["pitch"]=.21
        self.assertNotIn("max_L_loop_nH",c.pair(a,b))
        self.assertEqual(c.pair(a,b)["worst_loss.copper"],"lower")

    def test_mismatched_observers(self):
        a,b=stats(.01),stats(.02)
        self.assertEqual(c.pair(a,b)["worst_pickup.peak"],"lower")
        b["excitation"]["0.32"]["observations"][1]["scope"]["observer"]="other"
        self.assertEqual(c.pair(a,b)["worst_pickup.peak"],"unavailable")

    def test_only_complete_dc(self):
        a,b=stats(.01),stats(.02)
        self.assertEqual(c.pair(a,b)["probe_W"],"lower")
        b["distinct_mesh"]["V"]=False
        self.assertIn("unavailable",c.pair(a,b))
        b=stats(.02)
        b["clean"]=False
        self.assertIn("unavailable",c.pair(a,b))
        b=stats(.02)
        b["sources"]["loads"]="other"
        self.assertIn("unavailable",c.pair(a,b))


if __name__=="__main__":
    unittest.main()
