# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pins against lands over the whole library, and a sample of the offline converter sheets generated again."""
import json
import unittest
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib


def landless(package):
    """The pins without a land. A lead may share the land of another pin of its net (the cut middle lead and the tab of a DPAK, leads
    fused to a pad); an exposed pad, whose function names it in brackets, and a pin without a net (NC) share none. A heat slug on top of
    the package touches no board. A pad for which the maker's footprint draws no land is one that the record says so of."""
    if not package.get('lands_mm') or not package.get('pins'):
        return []
    pins,held = package['pins'],set()
    for land in {str(r[0]) for r in package['lands_mm']}:
        first,_,last = land.partition('-')
        held |= {str(i) for i in range(int(first),int(last)+1)} if first.isdigit() and last.isdigit() else {land}
    nets = {pins.get(p,'').split(' (')[0] for p in held}-{'','NC','N.C.','nc'}
    bare = 'draws no land for the ' in package.get('loc','')
    return sorted(p for p,net in pins.items() if p not in held and net not in nets and not net.endswith('slug on top)') and not (bare and net.endswith('(pad)')))


class Packages(unittest.TestCase):
    def test_every_pin_has_a_land(self):
        found = {}
        for p in sorted(partlib.ROOT.glob('*/*.json')):
            r = json.loads(p.read_text())
            if lost := landless(r.get('package') or {}):
                found[r['mpn']] = ' '.join(lost)
        self.assertEqual(found,{})

    def test_a_missing_land_is_seen(self):
        pins = {'1':'VCC','2':'FB','3':'GND','4':'NC','5':'NC'}
        lands = [[str(i),i,0,.5,.5] for i in range(1,6)]
        self.assertEqual(landless(dict(pins=pins,lands_mm=lands)),[])
        self.assertEqual(landless(dict(pins=pins,lands_mm=lands[:2]+lands[3:])),['3'])
        self.assertEqual(landless(dict(pins=pins,lands_mm=lands[:4])),['5'])
        self.assertEqual(landless(dict(pins={'1':'G','2':'D','3':'S','TAB':'D (tab)'},lands_mm=[['1',0,0,1,1],['3',2,0,1,1],['TAB',1,5,6,6]])),[])
        self.assertEqual(landless(dict(pins={'1':'D','2':'S','17':'S (heat slug on top)'},lands_mm=lands[:2])),[])
        pad = dict(pins={'1':'G','2':'S','3':'D','4':'D2 (pad)'},lands_mm=lands[:3])
        self.assertEqual(landless(pad),['4'])
        self.assertEqual(landless(dict(pad,loc='footprint; it draws no land for the drain pad 4 under the body')),[])
        self.assertEqual(landless(dict(pins={'1':'GND','2':'IN','EP':'GND (exposed pad)'},lands_mm=lands[:2])),['EP'])

    def test_the_body_has_its_length_first(self):
        p = partlib.ROOT/'gate_driver'/'UCC5304DWVR.json'
        r = partlib.load(p)
        self.assertEqual(partlib.check(r,p),[])
        r['package']['body_mm'][:2] = r['package']['body_mm'][1::-1]
        self.assertIn('L the longer side',str(partlib.check(r,p)))


CACHE = Path.home()/'haslam-parts-cache'


class Generator(unittest.TestCase):
    def test_a_sample_of_the_offline_sheets_gives_the_records(self):
        """One part of every tenth sheet, and every part of the sheets with special rows."""
        import partgen_offline as gen
        import rowgen
        import keyrules
        rows = keyrules.table()
        moved = lambda r:keyrules.apply(r,rows) and r or r
        n = 0
        for kind,F in ('controller',gen.F),('gate_driver',gen.G):
            for i,(file,f) in enumerate(F.items()):
                if i%10 and file not in ('onsemi/ncp12700','ti/lm5021','ti/lm5071') or not (CACHE/(file+'.pdf')).exists():
                    continue
                for mpn in list(f['parts'])[:1 if i%10==0 else None]:
                    with self.subTest(mpn):
                        have = json.loads((partlib.ROOT/kind/partlib.filename(mpn)).read_text())
                        same = lambda r:{k:v for k,v in r.items() if k!='sources'}         # they carry the date and the hash of the copy
                        self.assertEqual(same(moved(json.loads(json.dumps(rowgen.record(kind,F,mpn,CACHE))))),same(have))
                        n += 1
        if not n:
            self.skipTest('no data sheets in the cache')


if __name__=='__main__':
    unittest.main()
