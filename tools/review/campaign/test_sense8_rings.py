# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline controls for the installed finite-ring tap comparison."""
from copy import deepcopy
import unittest

try:
    import sense8_rings as audit
except ModuleNotFoundError as exc:
    if exc.name.split(".")[0] not in {"haslam","numpy","scipy","shapely"}:
        raise
    raise unittest.SkipTest("requires the full Haslam environment") from exc


class RingSenseTests(unittest.TestCase):
    def test_requires_signed_samples_ordered_taps_and_load(self):
        axis = "sense_V/tap"
        taps = dict(net="GND", positive="P.1", negative="N.1")
        identity = dict(key="example", choice="input", board_sha256="abc")
        drive = {"A.1":1., "B.1":-1.}
        info = dict(identity, **taps, label="tap", injection_A=drive)
        signed = [-1.,-2.,-3.]
        replay = dict(identity, signed_V=signed)
        spec = dict(checks=dict(sense={"tap":taps}), loads={"GND":drive})
        row = dict(board_sha256="abc", sense={"tap":taps}, missing=[], issues=[],
                   samples={axis:[1.,2.,3.]}, signed={axis:signed},
                   confirmation=dict(requested_mm=list(audit.PITCHES), repeated=[]))
        report = dict(unresolved={}, records={"input":row})
        self.assertEqual(audit.installed(info,spec,report,replay),signed)
        for bad in (dict(info,positive="N.1",negative="P.1"), dict(info,board_sha256="def"),
                    dict(info,injection_A={"A.1":-1., "B.1":1.})):
            with self.assertRaises(ValueError):
                audit.installed(bad,spec,report,replay)
        for component in ("signed","samples","confirmation"):
            damaged = deepcopy(report)
            item = damaged["records"]["input"][component]
            if component=="confirmation":
                item["repeated"] = ["GND"]
            else:
                item[axis][0] *= -1
            with self.assertRaises(ValueError):
                audit.installed(info,spec,damaged,replay)

    def test_keep_full_three_pitch_overlap(self):
        rows = []
        for key in audit.CASES:
            for choice,client,fv in (("input",[10.,11.,12.],[11.,12.]),
                                     ("trial-01",[1.,2.,3.],[3.,3.1]),
                                     ("trial-02",[2.5,3.5,4.5],[4.,4.1])):
                rows.append(dict(key=key,choice=choice,signed_V=client,
                                 fv=[dict(signed_V=v) for v in fv*2]))
        _,pairs = audit.score(rows)
        sibling = next(r for r in pairs if r["before"]=="trial-01")
        for method in ("first_two","last_two","fv"):
            self.assertEqual(sibling[method]["magnitude"],"higher")
        for method in ("client","envelope"):
            self.assertEqual(sibling[method]["magnitude"],"overlap")
        with self.assertRaises(ValueError):
            audit.score(rows[:-1])


if __name__ == "__main__":
    unittest.main()
