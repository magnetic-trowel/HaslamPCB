# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run in the independent environment with python -m unittest test_referee10."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import math
import tempfile
import unittest
from unittest.mock import patch

import run10
from run10 import independent, ReviewFree

independent()
import numpy as np
import shapely as sh

import dc10
import fields10
import fv8
import inputs10
import lock10
import matched10
import score10
import signals10
from haslam.em.mesh import Layer, Mesh
from haslam.em import thermal


class IndependentControls(unittest.TestCase):
    def test_import_boundary(self):
        independent()
        with self.assertRaises(ImportError):
            ReviewFree.find_spec("haslam.review.dc")

    def test_seal_binds_rules_and_parents(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for key in lock10.REQUIRED:
                lock10.write(d/(key+".json"), {})
            for stem in ("reference", "candidate", "before"):
                (d/(stem+lock10.PCB)).write_text(stem)
            pcb = d/("candidate"+lock10.PCB)
            proposal = d/"edit.json"
            lock10.write(proposal, {})
            row = dict(board="x", seed=1, arm="base", id="0", chosen=True, data=d, file=pcb,
                       stage="edit", before=d/("before"+lock10.PCB), edit=proposal,
                       files=lock10.hashes(lock10.board_files(pcb)))
            first = lock10.bind(row)
            no_op = dict(row, edit=None, edited=False)
            with self.assertRaises(ValueError):
                lock10.bind(no_op)
            retained = lock10.bind(dict(no_op, before=pcb))
            self.assertEqual(retained["job"], lock10.bind(dict(row, before=pcb))["job"])
            with self.assertRaises(ValueError):
                lock10.bind(dict(no_op, before=pcb, edited=True))
            self.assertEqual(first["job"], lock10.bind(dict(row, arm="second"))["job"])
            lock10.write(proposal, {"width":{"rail":1.}})
            self.assertNotEqual(first["job"], lock10.bind(row)["job"])
            with self.assertRaises(ValueError):
                lock10.seal([row,row])
            with self.assertRaises(ValueError):
                lock10.bind(dict(row, stage="layout"))
            (d/"reference.kicad_dru").write_text("fixed policy")
            self.assertNotEqual(first["case"], lock10.bind(row)["case"])
            pcb.with_suffix(".kicad_pro").write_text("{}")
            with self.assertRaises(ValueError):
                lock10.bind(row)
            (d/"loads.json").write_text('{"x":1,"x":2}')
            with self.assertRaises(ValueError):
                lock10.read(d/"loads.json")

    def test_nanometre_overlay(self):
        def example(y):
            upper = sh.Polygon([(0,2),(1,2),(7,y),(10,5.000001),(10,8),(0,8)])
            lower = sh.Polygon([(0,0),(10,0),(10,5.000001),(1,2),(0,2)])
            return dc10.quantization({"N":{"F.Cu":[upper,lower]}})
        _, diag = example(4.000001)
        row = diag["N"]["F.Cu"]
        self.assertEqual(row["native"]["holes"], 1)
        self.assertEqual(row["overlay"]["holes"], 0)
        self.assertAlmostEqual(row["edge_distance_mm"], 3.)
        self.assertAlmostEqual(row["changed_mm2"], 1.5e-6, places=10)
        for y in (4., 4.000002):
            self.assertEqual(example(y), ({},{}))

    def test_uniform_strip_voltage_sign_and_via_barrel(self):
        # 10 mm clear conductor between full-width ideal end contacts.
        pads = (fv8.Contact("a", sh.box(0,0,1,1)), fv8.Contact("b", sh.box(11,0,12,1)))
        sheet = fv8.Sheet(.035, sh.box(0,0,12,1), pads)
        exact = fv8.RHO*10/.035
        for phase in fv8.PHASES:
            coarse = fv8.solve([sheet], {"a":1., "b":-1.}, .1, phase=phase)
            fine = fv8.solve([sheet], {"a":-2., "b":2.}, .05, phase=phase)
            # Arbitrary transverse phase clips the two edge rows. Require
            # second-order convergence and the correct sign on reversal.
            ratio = (coarse["loss_W"]-exact)/(fine["loss_W"]/4-exact)
            self.assertAlmostEqual(ratio, 4., places=2)
            self.assertAlmostEqual(fine["port_V"]["a"]-fine["port_V"]["b"],
                                   -fine["loss_W"]/2, places=10)
        aligned = fv8.solve([sheet], {"a":1., "b":-1.}, .1, phase=(.5,.5))
        self.assertAlmostEqual(aligned["loss_W"], exact, places=10)
        with self.assertRaises(ValueError):
            fv8.solve([sheet], {"a":1., "b":-.5}, .1)
        barrel = fv8.barrel("a","b",.30,1.6)
        self.assertAlmostEqual(barrel.ohm, fv8.RHO*1.6/(math.pi*.32*.02), places=14)

    def test_trapezoidal_parseval(self):
        point = dict(frequency_Hz=1e6, duty=.37, rise_s=8e-9, fall_s=6e-9, current_A=2.)
        samples = [SimpleNamespace(values=dict(loss_W=.010, frequency_Hz=k*1.e6),
                                   power=np.array([.002,.008])) for k in (1,3,5)]
        # Include all evaluated harmonics for this constant-resistance control.
        samples[-1].values["frequency_Hz"] = 1e11
        out, power = fields10.harmonics(point, samples, terms=20000)
        expected = .01*4*(.37*(1-.37) - 1e6*(8e-9+6e-9)/6)
        self.assertAlmostEqual(out["loss_W"], expected, places=10)
        np.testing.assert_allclose(power, [expected*.2, expected*.8], rtol=1e-9)

    def test_two_face_thermal_balance(self):
        grid = Mesh.over(0,0,10,10,.5,[Layer("F.Cu", 1.565,.035), Layer("B.Cu", 0,.035)])
        solver = thermal.Thermal(grid, [1.53], h=10.)
        area = grid.nx*grid.ny*(grid.pitch*1e-3)**2
        q = np.full(grid.lab.shape, .02/grid.lab.size)
        t = solver.solve(q)
        np.testing.assert_allclose(t, .02/(2*area*10.), rtol=1e-9)

    def test_four_layer_conductor_and_thermal_closure(self):
        # One through via is the only metallic path between the two electrodes.
        layers = [Layer(name, z, .035) for name, z in zip(
            ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], [1.565, 1.265, .3, 0.])]
        m = Mesh.over(0, 0, 8, 4, .2, layers)
        for j in range(4):
            m.rect(j, "N", 0, 0, 8, 4)
        m.via(4.1, 1.9, list(range(4)), "N", drill=.3)
        m.terminal("a", 0, geom=sh.box(.2,.2,.8,3.8), net="N")
        m.terminal("b", 3, geom=sh.box(7.2,.2,7.8,3.8), net="N")
        stack = SimpleNamespace(gaps=[.265,.93,.265])
        board = SimpleNamespace(footprints=[], outline=[sh.box(0,0,8,4)], stackup=stack)
        bm = SimpleNamespace(m=m, pads={}, b=board)
        with fields10.em.Operator.temporary_kernels():
            solve, mapper = fields10.ports(bm, {"pins":{"a":"N","b":"N"}}, 2)
            result, = solve([{"a":1., "b":-1.}], 0)
            heat = fields10.thermal_map(bm, mapper, {"h_W_m2K":10., "ambient_C":25.}, result.power)
        peak = result.values["concentration"]["driven"]["N"]
        self.assertEqual(peak["plated_sections"], 3)
        self.assertAlmostEqual(peak["via_current_peak"]["magnitude_A"], 1., places=9)
        self.assertTrue(peak["density_peak"]["plated"])
        self.assertAlmostEqual(result.values["concentration"]["via_peak_A"], 1., places=9)
        self.assertLess(result.values["kcl_relative"], 1e-9)
        self.assertAlmostEqual(heat["copper_W"], result.values["port_W"], places=9)
        self.assertLess(heat["energy_relative"], 1e-8)

    def test_failed_submissions_cannot_veto_a_valid_mesh(self):
        rows = {"bad":dict(strict=False, refill_clean=True), "valid":dict(strict=True)}
        with (patch.object(run10, "read_cached", side_effect=lambda p,c,k,s:rows[k]),
              patch.object(run10, "fingerprint", return_value="test"),
              patch.object(run10, "native_sources", return_value="mesh") as source,
              patch.object(fields10, "common_pitches", return_value={}) as plan):
            run10.plan(Path("test"), rows.keys())
        source.assert_called_once_with(Path("test/valid"), rows["valid"])
        plan.assert_called_once_with({"valid":"mesh"})

    def test_harmonic_moment_and_signed_pickup(self):
        point = dict(frequency_Hz=1e6, duty=.5, current_A=2., rise_s=0., fall_s=0.)
        self.assertAlmostEqual(signals10.current_rms(1, point), 2*math.sqrt(2.)/math.pi)
        self.assertAlmostEqual(signals10.current_rms(2, point), 0.)
        cases = {"rails":{"N":{"samples":[{"sense":{"k":dict(V=-.1,reverse_V=-.1,reciprocity=0.)}}]}}}
        self.assertEqual(signals10.sense_checks(cases)["k"]["signed_V"]["median"], -.1)

    def test_match_keeps_absent_seeds_and_identical_artifacts(self):
        x = dict(chosen=True, case="f", board="b", seed=1, arm="one", strict=True,
                 job="x", artifact_sha256="a", axes={}, projection={}, missing={})
        y = dict(x, arm="two", job="y")
        report = dict(candidates=[x, y, dict(y, seed=2)], manifest_sha256="m")
        out = matched10.compare_reports(report, report, "one", "two")
        self.assertEqual(out["totals"]["outcomes"], {"same-artifact":1})
        self.assertEqual(out["unmatched_right"], [("b",2)])
        with self.assertRaises(ValueError):
            matched10.compare_reports(report, report, "one", "absent")
        with self.assertRaises(ValueError):
            matched10.selected(dict(candidates=[x,x]), "one")

    def test_unresolved_axes_cannot_win(self):
        def sample(k, a, b):
            return dict(case="f", job=k, arm=k, board="d", seed=1, strict=True,
                        missing={}, projection={}, axes={
                            "copper":{"m":score10.interval(a)}, "pickup":{"m":score10.interval(b)}})
        p = sample("p",[1.,2.],[1.,2.])
        q = sample("q",[3.,4.],[3.,4.])
        self.assertEqual(score10.compare(p,q)["outcome"], "left-dominates")
        self.assertEqual(score10.compare(q,p)["outcome"], "right-dominates")
        self.assertEqual(score10.compare(p,dict(p, arm="alias"))["outcome"],"same-artifact")
        self.assertEqual(score10.compare(p,dict(q,strict=False))["outcome"], "left-only-clean")
        self.assertEqual(score10.compare(dict(p,artifact_sha256="x"),
                                         dict(q,artifact_sha256="x"))["outcome"], "same-artifact")
        self.assertEqual(score10.compare(dict(p,field_support={"grids":[.2]}),
                                         dict(q,field_support={"grids":[.3]}))["outcome"], "incomplete")
        self.assertEqual(score10.compare(p,dict(q,missing={"thermal":"absent"}))["outcome"], "incomplete")
        self.assertEqual(score10.compare(p,sample("x",[2.,4.],[3.,4.]))["outcome"], "unresolved")
        self.assertEqual(score10.compare(p,sample("x",[3.,4.],[0.,.5]))["outcome"], "tradeoff")
        self.assertEqual(score10.compare(p,dict(q,axes={}))["outcome"], "incomplete")
        with self.assertRaises(ValueError):
            score10.compare(p,dict(q,case="changed"))


if __name__ == "__main__":
    unittest.main()
