# SPDX-License-Identifier: GPL-3.0-or-later
"""Analytic, provenance and negative tests. Does not grade campaign boards."""
from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import aliases9
import cold8
import cold9
import collect9
import controls9
import excitation9
import fv8
import matrix9
import measure9
import provenance9
import reliability9
import rings9
import score9
import spectrum9
import verify


NOM = dict(name="nominal", swing_V=12., duty=.3, current_A=1.6, rise_s=5e-9,
           fall_s=7e-9, frequency_Hz=1.e6)


def fixture(root):
    switch = dict(schema="haslam.review.switching/1", nodes={"SW": dict(
        drive="commutate", source="controlled fixture", assumptions=["hard-switched CCM"],
        corners=[dict(NOM), dict(NOM,name="fast",rise_s=2e-9,fall_s=2e-9),
                 dict(NOM,name="slow",rise_s=10e-9,fall_s=10e-9)])})
    loads = dict(VIN={"J1.1":.5, "U1.1":-.5}, VO={"L1.2":1.6, "J2.1":-1.6})
    loop = dict(drive=[["VIN","C1.1","U1.1"],["GND","U1.2","C1.2"]])
    op = dict(controller="U1", topology="buck", vin="VIN", vout="VO",
              V_in_V=12.,V_out_V=3.6,I_out_A=1.6)
    for name, obj in dict(switching=switch, checks=dict(loops=dict(commutate=loop)),
                          loads=loads, roles=dict(compact=["SW"]), operating=op).items():
        cold8._write(root/(name+".json"), obj)
    return switch


class Spectrum(unittest.TestCase):
    def test_parseval_asymmetric_edges(self):
        # No skin extrapolation below the last given frequency.
        hs = [dict(R_mohm=10., f_MHz=float(k)) for k in (1, 10000)]
        for d in (.07,.4,.5,.85):
            c = dict(NOM,duty=d)
            ideal = c["current_A"]**2*(d*(1-d)-.012/6) * .010
            self.assertAlmostEqual(measure9.pulse_loss(c,hs,10000),ideal,places=9)

    def test_legacy_harmonic_normalization(self):
        hs = [dict(R_mohm=r, f_MHz=float(k)) for k,r in ((1,2.3),(3,4.3),(5,5.2))]
        c = dict(NOM, fall_s=5e-9)
        R = measure9.hotloop.r_of_f(dict(R_harmonics=hs))
        expected = measure9.hotloop.ac_loop_loss(1.6,.3,1.e6,5.e-9,R)
        self.assertAlmostEqual(measure9.pulse_loss(c,hs), expected, places=15)
        high = [dict(Hz=n*1.e6,watts=.004*math.sqrt(n)) for n in (1,3,5,9,20,50)]
        d = spectrum9.distribution(c,high)
        self.assertAlmostEqual(d["pulse_W"], d["via_sqrt_tail_W"], places=13)
        self.assertAlmostEqual(d["ac2_A2"], d["ac2_harmonics_A2"], places=7)
        with self.assertRaises(ValueError):
            measure9.pulse_loss(c, hs[::-1])
        with self.assertRaises(ValueError):
            measure9.pulse_loss(c, [*hs[:2],dict(hs[2],R_mohm=-1)])

    def test_charge_and_receiver(self):
        s = measure9.charged(dict(self_F=2e-12,column_F={"SW":2e-12, "FB":-.1e-12}),NOM)
        self.assertAlmostEqual(s["hard_cycle_W"],.000288)
        self.assertEqual(s["hard_cycle_W"],2*s["hard_turnon_W"])
        self.assertAlmostEqual(s["induced_A"]["FB"],.00024)
        f = dict(z=[0.,.002], f_Hz=1.e6)
        edge = dict(z=[0.,-2*math.pi*10e6*.5e-9], f_Hz=10e6)
        q = dict(I_A=1.6, I_pk_A=2.1,D=.5,t_i_s=5e-9)
        ob = dict(scope=dict(observer="test",to_nets=["FB"]), transfer=dict(fund=f,edge=edge),
                  values=[.21+.002*2*1.6/math.pi])
        r = score9.receiver(ob,q,NOM,0)
        self.assertAlmostEqual(r["signed_mutual_H"],-.5e-9)
        self.assertAlmostEqual(r["declared_edge_V"],.16)
        ob["values"][0] *= 1.001
        with self.assertRaises(ArithmeticError):
            score9.receiver(ob,q,NOM,0)

    def test_common_mode(self):
        # Off-diagonal couplings, including both directions of an internal capacitance.
        nets = ["SW","BST","FB"]
        C = [[2,-.1,-.05],[-.1,.4,-.08],[-.05,-.08,.3]]
        q = {n:dict(column_F={r:v*1e-12 for r,v in zip(nets,col)}) for n,col in zip(nets,C)}
        a = matrix9.sensitivity(q,"SW",dict(victims=["FB"],followers=["BST"]),NOM)
        self.assertFalse(any(r["delta_F"] for r in a["reciprocity"]))
        states = a["cases"]
        self.assertAlmostEqual(states["tracking"]["equivalent_F"]*1e12,2.2)
        self.assertAlmostEqual(states["fixed"]["feedback"]["FB"]["signed_F"]*1e12,-.05)
        self.assertAlmostEqual(states["tracking"]["feedback"]["FB"]["signed_F"]*1e12,-.13)
        self.assertAlmostEqual(states["tracking"]["feedback"]["FB"]["fixed_potential_peak_A"],.000312)

    def test_annular_spreading(self):
        via = SimpleNamespace(x=0., y=0., drill=.3, size=.6)
        sheets = []
        for side,x in (("F.Cu",-1),("B.Cu",1)):
            contacts = (fv8.Contact(side,cold8.sh.Point(x,0).buffer(.16)),
                        fv8.Contact("via:0:"+side,cold8.sh.Point(0,0).buffer(.3)))
            sheets.append(fv8.Sheet(.035,cold8.sh.box(min(x,0),-.2,max(x,0),.2),contacts))
        fixed = rings9.drill_contacts(sheets,[via])
        drive = {"F.Cu":1.,"B.Cu":-1.}
        vias = [fv8.barrel("via:0:F.Cu","via:0:B.Cu",.3,.745)]
        raw, spread = [fv8.solve(s,drive,.04,links=vias) for s in (sheets,fixed)]
        self.assertGreater(spread["loss_W"], raw["loss_W"])
        self.assertEqual(set(spread["port_V"]),set(drive))


class Inputs(unittest.TestCase):
    def test_validated_inputs_and_plans(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            switch = fixture(root)
            cfg = measure9.config(root)
            match = {"SW":dict(id="power")}
            rows = measure9.plans(cfg,match)
            self.assertEqual({k:r[1] for k,r in rows.items()},
                             dict(nominal=0,fast=3,slow=4))
            self.assertEqual(len({cold8.digest(r[0]) for r in rows.values()}),1)
            self.assertEqual(len({cold8.digest(r[0]) for r in
                                  measure9.plans(cfg,match,True).values()}),3)
            cfg["points"]["slow"]["SW"]["frequency_Hz"] = 700000.
            self.assertTrue(all(r[1]==0 for r in measure9.plans(cfg,match).values()))
            for key,value in (("frequency_Hz",True),("current_A",0),("rise_s",.001),
                              ("duty",1.),("name","slow")):
                malformed = deepcopy(switch)
                malformed["nodes"]["SW"]["corners"][0][key] = value
                cold8._write(root/"switching.json",malformed)
                with self.assertRaises(ValueError):
                    measure9.config(root)

    def test_mismatched_topology_or_rail(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            fixture(root)
            c = measure9.config(root)
            s = dict(id="converter",kind="commutation_cell",sw="SW",controller="pin",
                     vin="VIN",vout="VO")
            raw = dict(structures=[dict(s,**{"class":"boost"})],parts=dict(pin=dict(ref="U1")))
            with patch.object(measure9.B,"build",return_value=raw), patch.object(cold8,"validate"):
                with self.assertRaises(ValueError):
                    measure9.circuit(SimpleNamespace(), c)
                raw["structures"][0].update({"class":"buck","vin":"other"})
                with self.assertRaises(ValueError):
                    measure9.circuit(SimpleNamespace(), c)

    def test_shared_sample_tampering(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            key = {"file":"board","method":"test","frequency":2e6}
            events = []
            def work():
                events.append(1)
                return {"watts":.21}
            _,a = cold9.memo(root,key,work)
            _,b = cold9.memo(root,key,work)
            self.assertFalse(a["reused"])
            self.assertTrue(b["reused"])
            cold9.memo(root,dict(key,frequency=1e6),work)
            self.assertEqual(len(events),2)
            (root/a["code"]/"sample.json").write_text("{}")
            with self.assertRaises(ValueError):
                cold9.memo(root,key,work)

    def test_lock_bytes(self):
        with TemporaryDirectory() as folder:
            a,b = [Path(folder)/n for n in ("raw","released")]
            a.write_bytes(b"(track\n  (locked yes)\n  (width 0.2)\n)")
            b.write_bytes(b"(track\n  (width 0.2)\n)")
            self.assertTrue(controls9.only_lock_edits(a,b,1))
            self.assertFalse(controls9.only_lock_edits(a,b,0))
            b.write_bytes(b"(track\n  (width 0.4)\n)")
            self.assertFalse(controls9.only_lock_edits(a,b,1))

    def test_protected_comparison(self):
        lo,hi = score9.interval([1.,2.]),score9.interval([3.,4.])
        self.assertEqual(score9.direction(lo,hi),"lower")
        self.assertEqual(score9.direction(lo,score9.interval([2.,3.])),"overlap")
        with self.assertRaises(ValueError):
            score9.interval([.1,math.nan])
        left = dict(identity="a",dc=dict(loss_W=lo),cases={},admissible=True)
        right = dict(identity="b",dc=dict(loss_W=hi),cases={},admissible=True)
        self.assertIn("unavailable",score9.pair(left,right))
        right["identity"]="a"
        self.assertTrue(score9.pair(left,right)["dominates"])

    def test_observed_spread_and_crossed_objectives(self):
        def metrics(value):
            return dict(identity="same",dc=dict(loss_W=score9.interval([value])),
                        cases={},admissible=True)
        a,b = metrics(1.),metrics(1.5)
        a["dc"]["loss_W"] = score9.interval([.3,1.7])
        self.assertTrue(collect9.dominates(score9.axes(a),score9.axes(b)))
        self.assertFalse(score9.pair(a,b)["dominates"])
        for left,value in ((a,2.), (b,.1)):
            left["cases"] = dict(nominal=dict(nodes=dict(SW=dict(metrics=dict(
                pulse_W=score9.interval([value]))))))
        self.assertFalse(collect9.dominates(score9.axes(a),score9.axes(b)))
        self.assertFalse(collect9.dominates(score9.axes(b),score9.axes(a)))
        with self.assertRaises(ValueError):
            collect9.dominates(score9.axes(a),score9.axes(metrics(1.)))

    def test_pitch_changes_keep_phase(self):
        samples = [dict(pitch_mm=h,phase=[p,p],loss_W=W)
                   for h,p,W in ((.1,.1,1.),(.1,.9,3.),(.2,.1,1.),(.2,.9,4.))]
        v = reliability9.fv_changes(dict(nets=dict(VIN=dict(samples=samples))))
        self.assertEqual(v["pitch_worst"],.25)
        self.assertEqual(v["phase_fine"],2./3.)
        self.assertEqual(v["phase_coarse"],.75)
        self.assertEqual(reliability9.shift(0.,0.),0.)

    def test_aliases_share_frontier(self):
        rows = [dict(code=k,geometry_sha256=g,admissible=True,strict_native=True)
                for k,g in (("r1","A"),("r2","A"),("r3","B"))]
        values = (0.1,math.nextafter(.1,math.inf),.2)
        boards = {row["code"]:dict(identity="same",dc=dict(loss_W=score9.interval([v])),
                                  cases={},admissible=True)
                  for row,v in zip(rows,values)}
        table, = collect9.pareto(rows,boards,True)
        self.assertEqual(table["distinct_geometry"],2)
        self.assertEqual(table["nondominated_medians"],["r1","r2"])
        self.assertEqual(table["not_strictly_dominated_over_observed_envelopes"],["r1","r2"])

    def test_drive_orientation_and_sharing(self):
        inj = excitation9.prescribed([["VIN","C1.1","U.1"],["GND","U.2","C1.2"]])
        for gain in (1.,-1.,1.+.3j):
            replay = excitation9.compare(inj,{k:v*gain for k,v in inj.items()})
            self.assertAlmostEqual(replay["residual_rms"],0.)
            self.assertAlmostEqual(replay["amplitude"],abs(gain))
            self.assertEqual(replay["coefficient"],[gain.real,gain.imag])
        shared = dict(inj)
        shared.update({"C1.1":.5,"C2.1":.5,"C1.2":-.5,"C2.2":-.5})
        self.assertGreater(excitation9.compare(inj,shared)["residual_rms"],0.)

    def test_failed_record_visibility(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)/"index.json"
            cold8._write(p,dict(records={"x":dict(error="sensitive local filename")},
                candidates=[dict(code=k) for k in ("x","y")]))
            with self.assertRaises(ValueError):
                collect9.collect([p],p.parent)
            out = collect9.collect([p],p.parent,partial=True)
            self.assertEqual([r["state"] for r in out["unavailable"]],["failed","pending"])
            self.assertNotIn("sensitive",str(out))

    def test_alias_assignment(self):
        with TemporaryDirectory() as folder:
            p,m,b = [Path(folder)/n for n in ("index.json","manifest.json","board.kicad_pcb")]
            b.write_bytes(b"(kicad_pcb)")
            bare=dict(board="case",seed=2,arm="group")
            entries=[dict(bare,file=str(b),id=k,automatic=bool(k),chosen=bool(k)) for k in (0,1)]
            cold8._write(m,entries)
            cold8._write(p,dict(manifest_sha256=verify.sha(m),
                candidates=[dict(bare,pcb_sha256=verify.sha(b),chosen=x) for x in (True,False)]))
            records=aliases9.attach(p,m)["candidates"]
            self.assertEqual([r["id"] for r in records],[1,0])
            self.assertTrue(records[0]["automatic"])
            b.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                aliases9.attach(p,m)

    def test_transfer_sensitivity_replaces_charge_once(self):
        def v(x):
            return score9.interval([x])
        q = dict(nodes=dict(SW=dict(corners=[dict(NOM)])))
        coeff = NOM["swing_V"]**2*NOM["frequency_Hz"]
        metrics = dict(pulse_W=v(.01),feedback=dict(tracking=dict(group_C_F=v(.007/coeff))))
        record = dict(cases=dict(nominal=dict(nodes=dict(SW=dict(metrics=metrics)))),
            dc=dict(triangle_W=v(.03), fv_W=v(.04)),
            prescribed=dict(DC_W=v(.05),pulse_W=dict(SW=v(.02))),
            operating_inputs=dict(switch=q), conditional_layout_subtotal_W=dict(triangle=v(.043)))
        p=collect9.scenarios(record)
        self.assertAlmostEqual(p["fixed"]["triangle"]["median"],.043)
        self.assertAlmostEqual(p["tracking"]["triangle"]["median"],.047)
        self.assertAlmostEqual(p["tracking"]["terminal"]["median"],.077)

    def test_frozen_board_sidecars(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            b=root/"board.kicad_pcb"
            pro=b.with_suffix(".kicad_pro")
            b.write_bytes(b"PCB")
            pro.write_bytes(b"native")
            a,f=root/"audit.json",root/"frozen.json"
            cold8._write(a,[dict(file=str(b),files={x.suffix:verify.sha(x) for x in (b,pro)})])
            cold8._write(f,{a.name:verify.sha(a)})
            digest=verify.sha(f)
            self.assertEqual(provenance9.inspect(a,f,digest)["unique"],1)
            with self.assertRaises(ValueError):
                provenance9.inspect(a,f,"wrong")
            pro.write_bytes(b"edited")
            with self.assertRaises(ValueError):
                provenance9.inspect(a,f,digest)
            pro.write_bytes(b"native")
            b.with_suffix(".kicad_dru").write_bytes(b"new")
            with self.assertRaises(ValueError):
                provenance9.inspect(a,f,digest)


if __name__=="__main__":
    unittest.main()
