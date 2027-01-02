# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import check_human as c

class Sensitivity(unittest.TestCase):
    def test_topology_before_values(self):
        a={.3,.2,.15}; b={.3,.15,.14375}
        self.assertEqual(c.common_pitches("register",[a,b]),(.3,.15))
        self.assertEqual(c.common_pitches("register",[a,a]),(.3,.2))
        self.assertFalse(c.common_pitches("register",[a,b,{.15,.14375}]))

    def test_no_favorable_subset(self):
        entry={"peec":{"low":1,"median":2,"high":3,"count":2}}
        self.assertFalse(c.bound([entry,{}]))
        self.assertFalse(c.bound([entry,{"peec":dict(entry["peec"],count=1)}]))
        x=c.bound([entry])
        self.assertEqual(c.vote(x,x,{"peec","wall"}),"missing")

    def test_coincident_and_opposing_intervals(self):
        x=[1,1.5,2,2]; y=[2,3,4,2]; z=[3,3.5,4,2]
        a={"peec":x,"wall":z}
        b={"peec":z,"wall":x}
        self.assertEqual(c.vote(a,b,set(a)),"mixed")
        self.assertEqual(c.vote({"peec":x},{"peec":y},{"peec"}),"overlap")
        self.assertEqual(c.vote({"peec":z},{"peec":x},{"peec"}),"higher")
        with self.assertRaises(ValueError):
            c.vote({"peec":[1,2,3,1]},{"peec":x},{"peec"})

    @unittest.skipUnless(c.Path("values.csv").exists(),"requires archived replay")
    def test_slots_intervals_and_aliases(self):
        with open("slots.csv") as f:
            slots=list(c.csv.DictReader(f))
        self.assertEqual(len(slots),36)
        strict=[r for r in slots if r["strict"]=="True"]
        self.assertEqual(len(strict),29)
        self.assertEqual(len({r["file_sha"] for r in strict}),23)
        for r in strict:
            peer,=[x for x in slots if x["board"]==r["board"] and x["seed"]==r["seed"]
                   and x["arm"]==r["owner"]]
            self.assertEqual(peer["file_sha"],r["file_sha"])
        with open("values.csv") as f:
            for r in c.csv.DictReader(f):
                for key in ["owner","file_sha"]:
                    self.assertEqual(len(r[key].split()),len(r["members"].split()))
                for key in ["human","author"]:
                    a,b,d=[float(r[key+"_"+suffix]) for suffix in ("low","mid","high")]
                    self.assertTrue(a<=b<=d)
                if r["support"]=="FV only":
                    self.assertEqual(r["peec_mm"],"")
                    self.assertIn(r["model"],{"land","wall","overlay_land","overlay_wall"})

    @unittest.skipUnless(c.Path("mid").exists(),"requires archived replay")
    def test_overlapping_support(self):
        def values(dc):
            return {(k,n,x["contact"],tuple(x["phase"])):x
                    for k in ("rails","overlay_rails") for n,r in dc.get(k,{}).items()
                    for x in r["samples"] if x["pitch_mm"]==.214}
        count=0
        for f in c.Path("mid").glob("*.json"):
            obj=c.g.readpacket(f)
            root=c.G/"both-rails"/obj["binding"]["job"]
            orig=root/"submitted_dc.json"
            old=values(c.g.readpacket(orig)["dc"] if orig.exists()
                       else c.lock.read(root/"dc.json")["result"])
            new=values(obj["dc"])
            self.assertEqual(set(old),set(new))
            for k in old:
                for name in ("loss_W","drop_V"):
                    self.assertEqual(old[k][name],new[k][name])
                    count+=1
                for name,term in old[k]["sense"].items():
                    self.assertEqual(term["V"],new[k]["sense"][name]["V"])
                    count+=1
        self.assertEqual(count,390)

if __name__=="__main__":
    unittest.main()
