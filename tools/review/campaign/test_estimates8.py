# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from the R8 campaign environment with the reviewer on PYTHONPATH."""
from contextlib import chdir
from pathlib import Path
import tempfile
import unittest

import estimates8 as e
from fixtures8 import save, sha
from haslam.review.assist import _identity, options
from haslam.review.summary import digest


class Estimates(unittest.TestCase):
    def test_display_precision_and_unknowns(self):
        report = dict(results={"V":dict(loss_W=1.234567e-6,drop_V=.0081234567),
                               "G":dict(loss_W=1e-6,drop_V=.0001)},
                      assist=dict(policy=dict(compact_nets=["S","T"])))
        card = dict(estimated_total_uW=1.,estimated_worst_mV=6.,estimated_compact_added_mm2={"S":0.})
        self.assertEqual(e.display(report,card),dict(loss_uW=(2.23457,1.),drop_mV=(8.12346,6.)))
        card["estimated_compact_added_mm2"]["T"]=None
        self.assertNotIn("area_mm2",e.display(report,card))
        card["estimated_compact_added_mm2"]["T"]=0.
        self.assertEqual(e.display(report,card)["area_mm2"],(0.,0.))
        self.assertEqual(e.display(report,{}),{})

    def test_magnitude_direction_and_change(self):
        row = e.observe([100.,105.],[90.,80.],(102.,75.),"lower")
        self.assertEqual((row["coarse_error"],row["fine_error"],row["change_error"]),(-15.,-5.,-2.))
        self.assertEqual(row["relative_error_pct"],-6.25)
        area = e.observe([5.],[4.],(0.,2.),"lower",area=True)
        self.assertEqual(area["fine_error"],3.)
        self.assertIsNone(area["relative_error_pct"])
        self.assertEqual(e.stats([area])["direction"],{"higher_lower":1})
        self.assertEqual(e.stats([]),{"n":0})

    def test_minimum_ties_and_distinct_parent_grids(self):
        row = dict(loss_W=1e-6, drop_V=.02,refinement=dict(denser=True,loss_W=1.1e-6,drop_V=.022))
        mesh=e.sensitivity(dict(results={"net":row}))
        row["refinement"]["same_mesh"]=True
        self.assertFalse(e.sensitivity(dict(results={"net":row})))
        items=[dict(key=k,kind=kind,provisional=dict(loss_uW=(1.,v)),parent_mesh=mesh)
               for k,kind,v in (("a","x",.5),("a","y",.5),("b","x",.125),("b","y",.5))]
        self.assertEqual(e.preview_gaps(items,"loss_uW"),
                         dict(menus=2,lowest_in_report_order={"x":2},ties=1,distinct_parent_mesh=2,
                              gap_below_parent_shift=1,median_gap_pct_parent=18.75))

    def test_order_compares_within_start_including_ties_and_overlaps(self):
        def sample(estimate,*values):
            return dict(estimate=estimate,checked=list(values))
        totals=e.order(dict(a=[sample(1,2,3),sample(2,5,6),sample(1,7,8)],
                            b=[sample(4,5,8),sample(9,7,10)],c=[sample(9,99,101)]),
                       dict(a=[[0,1]],b=[[6,8]],unrelated=[[0,0]]))
        self.assertEqual(totals.pop("lowest_estimate"),dict(also_unpriced=2,unpriced_beats_pick=1,
                         unpriced_beats_all=1,display_tied=1,fine_min=2,strictly_beaten=0))
        self.assertEqual(totals,dict(starts=2,pairs=4,agree=1,opposite=1,
                                     tied_prediction=1,unresolved_reference=1))

    def test_partial_does_not_order_incomplete_sets(self):
        rows=[dict(key="k",kind="paired",group="held",rail_model=True,exposed=True,branch="a",
                   provisional=dict(loss_uW=(10.,v)),loss_uW=e.observe([10.,10.],[v,v],(10.,v),"lower"),
                   status="eligible") for v in (3.,5.)]
        out=e.summarize(rows,{"k"})["loss_uW"]
        self.assertEqual(out["plane_exposed"]["n"],2)
        self.assertEqual(out["ordering"]["pairs"],0)
        self.assertEqual(e.summarize(rows,set())["loss_uW"]["ordering"]["pairs"],1)

    def test_receipt_cannot_be_reused_on_another_branch(self):
        with tempfile.TemporaryDirectory() as tmp,chdir(tmp):
            src=Path("starts/p")
            root=Path("installed/p")
            native=Path("live/p/balanced")
            data=Path("data/motor")
            for folder in (src/"shipped",root,native/"input",data):
                folder.mkdir(parents=True)
            for folder in (src,native/"input"):
                (folder/e.BOARD).write_bytes(b"same board")
            board=sha(src/e.BOARD)
            files={".kicad_pcb":board}
            spec=dict(board="motor",board_sha256=board,group="held")
            save(data/"loads.json",{})
            save(root/"checks.json",{})
            policy=dict(compact_nets=[])
            trial=dict(kind="balanced",edit={"width":{"V":2.}})
            report=dict(results={},board_sha256=board,loads_sha256=digest({}),checks_sha256=digest({}),
                        assist=dict(policy=policy,variants=[trial]))
            uid=trial["id"]=_identity(report,policy,trial)
            save(root/"request.json",report)
            save(root/"options.json",options(report))
            save(root/"run.json",dict(key="p",board_sha256=board,proposals=1,auto=dict(id=uid,kind="balanced")))
            args=("p",spec,root.parent)
            self.assertEqual(e.plans(*args)[1],"manifest")
            d={label:dict(status="no_proposal",branch="start") for label in
               ("projected","distribution","joint","guarded","reinforced")}
            d["auto"]=dict(branch="balanced",kind="balanced",id=uid,status="same")
            d["balanced"]=dict(d["auto"],status="shared")
            path=src/"shipped/dispatch.json"
            save(path,d)
            self.assertEqual(e.plans(*args)[1],"editor")
            save(native/"decision.json",trial["edit"])
            (native/e.BOARD).write_bytes(b"revision")
            save(native/"drc.json",dict(violations=[],unconnected_items=[]))
            save(native/"outcome.json",dict(key="p",arm="balanced",parent="start",clear=True,
                 board_sha256=sha(native/e.BOARD),errors={},opens=0,
                 request_sha256=digest(["start",digest(files),trial["edit"]])))
            rows,missing=e.plans(*args)
            self.assertIsNone(missing)
            self.assertEqual(list(rows),[uid])
            for mutation in ("id","request","drc","board"):
                with self.subTest(mutation=mutation):
                    if mutation=="id":
                        save(path,dict(d,balanced=dict(d["balanced"],id="bad")))
                    if mutation=="request":
                        save(native/"decision.json",{})
                    if mutation=="drc":
                        save(native/"drc.json",dict(violations=[],unconnected_items=[dict(type="open")]))
                    if mutation=="board":
                        (native/"input"/e.BOARD).write_bytes(b"wrong")
                    with self.assertRaises(ValueError):
                        e.plans(*args)
                    save(path,d)
                    save(native/"decision.json",trial["edit"])
                    save(native/"drc.json",dict(violations=[],unconnected_items=[]))


if __name__=="__main__":
    unittest.main()
