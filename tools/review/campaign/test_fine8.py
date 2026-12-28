# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent checks on the finer-grid comparison audit."""
from copy import deepcopy
import unittest

from fine8 import describe,summary


def case(pitch):
    def layout(name,x):
        return dict(board_sha256=name,samples={"loss_W/A":x,"drop_V/A":x,"probe_W":x,"max_drop_V":x})
    return dict(baseline="input",recommended="trial",prefer="probe_W",frontier=["trial"],
                records=dict(input=layout("parent",[5+pitch,5+pitch/2]),
                             trial=layout("other",[2+pitch,2+pitch/2])),
                unresolved={},missing=[])


class Finer(unittest.TestCase):
    def test_match(self):
        first,second=case(.5),case(.25)
        old=deepcopy(first)
        second["frontier"].append("input")
        row=describe(first,second)
        self.assertEqual(first,old)
        row["time"]=dict(wall_s=3,max_rss_KiB=25)
        s=summary({"case":row})
        self.assertEqual((s["complete"],s["overlap_samples"],s["retained"],s["fine_front"]),(1,8,1,2))
        self.assertEqual(s["newly_retained"],{"case":["input"]})
        self.assertEqual(s["loss"]["counts"],{"lower to lower":1})

    def test_unavailable(self):
        first,second=case(.5),case(.25)
        second["unresolved"]={"input":["repeated mesh"]}
        result=describe(first,second)
        self.assertEqual(result["checks"],{})
        self.assertFalse(result["matched"])

    def test_changed_geometry_or_common_pitch(self):
        first,second=case(.5),case(.25)
        second["records"]["trial"]["samples"]["probe_W"][0]*=1.01
        with self.assertRaisesRegex(ValueError,"common sample"):
            describe(first,second)
        second["records"]["trial"]["board_sha256"]="different"
        with self.assertRaisesRegex(ValueError,"different copper"):
            describe(first,second)


if __name__=="__main__":
    unittest.main()
