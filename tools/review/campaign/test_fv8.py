# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analytic circuits and convergence tests for the independent R8 verifier."""
import math
import unittest

try:
    import shapely as sh
    from shapely.affinity import rotate
    from fv8 import Contact, PHASES, Sheet, barrel, solve, transfer
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in ("numpy", "scipy", "shapely"):
        raise
    raise unittest.SkipTest("requires NumPy, SciPy and Shapely") from exc


def strip(width=.12, length=5., angle=0., start="a", end="b", thickness=.035):
    def rect(*args):
        return rotate(sh.box(*args), angle, origin=(0, 0))

    pads = (Contact(start, rect(-.38, 0, 0, width)),
            Contact(end, rect(length, 0, length+.38, width)))
    return Sheet(thickness, rect(0, 0, length, width), pads)


def slotted():
    plate = strip(2., 4.)
    slot = rotate(sh.box(2., .45, 2.13, 2.7), 27, origin=(2., .45))
    return Sheet(.035, plate.metal.difference(slot), plate.contacts)


class FiniteVolumeTests(unittest.TestCase):
    def check_physics(self, result, expected, tol=.001):
        self.assertAlmostEqual(result["loss_W"]/expected, 1., delta=tol)
        self.assertLess(result["kcl_relative"], 1e-8)
        self.assertLess(result["energy_relative"], 1e-8)

    def test_rectangular_and_diagonal(self):
        for width in (.10, .28):
            for angle in (0, 22.5, 45, 77.1):
                for phase in PHASES:
                    with self.subTest(angle=angle, width=width, phase=phase):
                        result = solve([strip(width, angle=angle)], {"a": .25, "b": -.25},
                                       .02, phase=phase)
                        r = 1.72e-5 * 5 / (.035 * width)
                        self.check_physics(result, .25**2 * r)
                        self.assertAlmostEqual(result["drop_V"] / (.25*r), 1., delta=.001)

    def test_parallel_and_branch(self):
        a = strip(.15, 4.)
        b = strip(.30, 5., 45.)
        ra, rb = (1.72e-5 * l / (.035 * w) for l, w in [(4., .15), (5., .30)])
        result = solve([a, b], {"a": .8, "b": -.8}, .02)
        self.check_physics(result, .8**2/(1/ra + 1/rb))
        c = strip(.30, 5., 45., end="c")
        result = solve([a, c], {"a": .8, "b": -.5, "c": -.3}, .02)
        self.check_physics(result, .5**2 * ra + .3**2 * rb)
        self.assertAlmostEqual(result["drop_V"] / max(.5*ra, .3*rb), 1., delta=.001)

    def test_two_layers_and_barrel(self):
        a = strip(.3, 3., end="top")
        b = strip(.2, 4., 22.5, start="bottom", thickness=.07)
        result = solve([a, b], {"a": 1., "b": -1.}, .02,
                       links=[barrel("top", "bottom", .3, 1.53)])
        expected = 1.72e-5*(3/(.3*.035) + 4/(.2*.07) + 1.53/(math.pi*.32*.02))
        self.check_physics(result, expected)

    def test_slotted_pour(self):
        uncut = 1.72e-5 * 4 / (2 * .035)
        values = [solve([slotted()], {"a": 1., "b": -1.}, h, phase=phase)["loss_W"]
                  for h in (.06, .03, .015) for phase in PHASES]
        self.assertGreater(min(values), uncut)
        self.assertLess(abs(values[-2]/values[-1]-1), .004)
        self.assertLess(abs(sum(values[2:4])/sum(values[4:])-1), .005)

    def test_shared_return_reciprocity(self):
        s = strip(.4)
        taps = (Contact("c", sh.box(1., 0, 1.3, .4)),
                Contact("d", sh.box(3.5, 0, 3.8, .4)))
        sheet = Sheet(s.thickness, s.metal, s.contacts + taps)
        expected = 1.72e-5 * (3.5 - 1.3) / (.4*.035)
        for pair, sign in [(("c", "d"), 1.), (("d", "c"), -1.)]:
            r = transfer([sheet], {"a": .35, "b": -.35}, pair, .02)
            self.assertAlmostEqual(r["transfer_ohm"]/expected, sign, delta=.001)
            self.assertAlmostEqual(r["sense_V"]/expected, sign*.35, delta=.001)
            self.assertLess(r["reciprocity_relative_to_bound"], 1e-9)
        loose = Sheet(s.thickness, s.metal, s.contacts + (Contact("x", sh.box(7, 0, 8, 1)),))
        with self.assertRaisesRegex(ValueError, "open circuit"):
            transfer([loose], {"a": 1, "b": -1}, ("x", "b"), .02)

    def test_independent_fem_slot(self):
        try:
            from haslam.physics import copper_sheet
        except ModuleNotFoundError as exc:
            self.skipTest(f"FEM unavailable ({exc.name})")
        sheet = slotted()
        pads = [(c.name, c.shape, ["F.Cu"]) for c in sheet.contacts]
        drive = {"a": 1., "b": -1.}
        fem = copper_sheet.evaluate(
            "V", [], [], pads, {"F.Cu": [sheet.metal]}, drive, {"F.Cu": .035}, 1.6,
            {"F.Cu": 0}, pitch=.03, electrical_only=True)
        for phase in PHASES:
            r = solve([sheet], drive, .015, phase=phase)
            self.assertAlmostEqual(r["loss_W"]/fem["power"], 1., delta=.005)

    def test_subgrid_u_turn_does_not_bridge_gap(self):
        # A 5 um slot through nearly all of a 4 mm U turn. The copper on
        # either side belongs to one island, so connected components alone
        # cannot catch an accidental short across a cut cell.
        pads = (Contact("a", sh.box(-.3, 0, 0, .18)),
                Contact("b", sh.box(-.3, .185, 0, .365)))
        shape = sh.box(0, 0, 4., .365).difference(sh.box(-1, .18, 3.7, .185))
        for phase in PHASES:
            result = solve([Sheet(.035, shape, pads)], {"a": 1., "b": -1.}, .04,
                           phase=phase)
            self.assertGreater(result["loss_W"], 1.72e-5 * 7.3 / (.18*.035))

    def test_disconnected_and_invalid(self):
        a = strip()
        with self.assertRaisesRegex(ValueError, "open circuit"):
            split = a.metal.difference(sh.box(1., -.2, 1.001, .2))
            solve([Sheet(.035, split, a.contacts)], {"a": 1, "b": -1}, .05)
        for drive in ({"a": 1}, {"a": 1, "c": -1}, {"a": 1, "b": math.nan}):
            with self.assertRaises(ValueError):
                solve([a], drive, .05)
        with self.assertRaisesRegex(ValueError, "limit"):
            solve([a], {"a": 1., "b": -1.}, .001, max_cells=32)


if __name__ == "__main__":
    unittest.main()
