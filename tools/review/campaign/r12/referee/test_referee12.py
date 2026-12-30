# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline controls. Exercise the full executable with the README replay for KiCad."""
import copy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest

import numpy as np
from shapely.geometry import box

import changed12
import gates12
import plan12
import probe12
import rate12
import run10
import score10


def case(values=(1.,2.)):
    grids=[.3,.2]
    return dict(board="x",seed=7,arm="a",id="a",chosen=True,case="c",
                artifact_sha="a",strict=True,fv_mm=[.1,.065],
                fields={str(p):dict(shape=[2,9,9],window=[0,0,5,5]) for p in grids},
                measurements={"nominal":dict(probe_mm=grids,complete=True,extra={},electric={},
                    axes={"dc_W":{"peec":score10.interval(list(values))}})})


class Referee(unittest.TestCase):
    def test_product_independence(self):
        run10.independent()
        with self.assertRaises(ImportError):
            run10.ReviewFree.find_spec("haslam.review.dc")

    def test_private_paths(self):
        for value in ("../escape","operator@host", "/absolute","two/parts",""):
            with self.assertRaises(ValueError):
                plan12.valid_label(value)
        self.assertEqual(plan12.valid_label("unit-02.ctl"),"unit-02.ctl")

    def test_source_references(self):
        board=Obj(nets={"SW","A","G"})
        q={"sources":[dict(net="SW",victims=["A"],reference=["G"])]}
        self.assertEqual(plan12.sourceconfig(board,q),1)
        for invalid in ("unknown","G","SW"):
            bad=copy.deepcopy(q)
            bad["sources"][0]["victims"]=[invalid]
            with self.assertRaises(AssertionError):
                plan12.sourceconfig(board,bad)

    def test_receipt_corruption(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"voltage.json"
            gates12.save(path,{"symbol":"stable"})
            self.assertEqual(gates12.readpacket(path)["symbol"],"stable")
            path.write_text(path.read_text().replace("stable","corrupt"))
            with self.assertRaises(AssertionError):
                gates12.readpacket(path)

    def test_direction_and_delta(self):
        a,b=case(),case((3.,4.))
        b["artifact_sha"]="b"
        u=rate12.compare(a,b,"nominal",True)
        v=rate12.compare(b,a,"nominal",True)
        self.assertEqual(u["outcome"],"left-dominates")
        self.assertEqual(v["outcome"],"right-dominates")
        self.assertEqual(u["delta"]["dc_W"]["peec"]["low"],-v["delta"]["dc_W"]["peec"]["high"])
        self.assertEqual(rate12.compare(a,a,"nominal",True)["outcome"],"same-artifact")

    def test_overlap_and_reversal(self):
        a,b=case(),case((2.,3.))
        b["artifact_sha"]="b"
        self.assertEqual(rate12.compare(a,b,"nominal",True)["outcome"],"unresolved")
        x,y=score10.interval([1.,2.]),score10.interval([3.,4.])
        self.assertEqual(score10.compare_axis({"one":x,"two":y},{"one":y,"two":x}),"reversal")
        self.assertEqual(score10.compare_axis({"one":x},{"two":x}),"unavailable")

    def test_holds_and_support(self):
        a,b=case(),case((3.,4.))
        b["artifact_sha"]="b"
        b["strict"]=False
        self.assertEqual(rate12.compare(a,b,"nominal",True)["outcome"],"held")
        b["strict"]=True
        b["measurements"]["nominal"]["probe_mm"]=[.3,.21]
        self.assertFalse(rate12.compare(a,b,"nominal",True)["full"])
        b["measurements"]["nominal"]["probe_mm"]=[.3,.2]
        b["fields"]["0.2"]["window"][0]=.05
        with self.assertRaises(AssertionError):
            rate12.compare(a,b,"nominal",True)

    def test_copper_union_and_midpoints(self):
        board=Obj(nets={"A"},tracks=[],footprints=[],vias=[],copper={})
        single={"A":{"F.Cu":[box(0,0,2,1)]}}
        split={"A":{"F.Cu":[box(0,0,1,1),box(1,0,2,1)]}}
        growth={"A":{"F.Cu":[box(0,0,3,1)]}}
        self.assertFalse(changed12.geometry_delta((board,single),(board,split)))
        change=changed12.geometry_delta((board,split),(board,growth))
        self.assertAlmostEqual(change["A"]["F.Cu"]["added_mm2"],1.)
        xy=np.array([[0.,0.],[1.,.5],[3.,.1]])
        np.testing.assert_equal(probe12.pointmask(split["A"]["F.Cu"],xy),[True,True,False])

    def test_nonphysical_response(self):
        def sample(forward,reverse):
            data={"A":dict(column_F={"B":forward},self_F=4.,world_F=.1,positive_offdiag_F=max(0,forward)),
                  "B":dict(column_F={"A":reverse},self_F=2.)}
            return dict(models={"panel":data,"coverage":data})
        valid=sample(-.5,-.49)
        invalid=sample(.5,-.5)
        good,errors=changed12.measure_columns([valid,valid],["A"],{"B"})
        self.assertFalse(errors)
        self.assertIn("pickup_F/A→B",good)
        bad,errors=changed12.measure_columns([valid,invalid],["A"],{"B"})
        self.assertTrue(errors)
        self.assertNotIn("pickup_F/A→B",bad)
        self.assertNotIn("world_F/A",bad)


if __name__=="__main__":
    unittest.main()
