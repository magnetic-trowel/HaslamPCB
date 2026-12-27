# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run in the prepared benchmark workspace with M19C_RESULTS set."""
import json
import os
from pathlib import Path
import unittest
from copy import deepcopy
from haslam.stage.negotiate import Exchange, verified_archive
from offer19c import problem
from report19c import audit


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.ex = problem(Path('designs/dual/out/dual.kicad_pcb'))

    def test_shared_resources(self):
        ex = self.ex
        win = ex.search(rounds=1)
        a,b = win['bids']
        self.assertIsNone(ex.compose([a,a],'none'))
        self.assertFalse(a.core.intersects(b.core))
        self.assertIs(ex.bid(a.cell,ex.menu[a.cell].index(a.module),a.pose),a)
        both = ex.price(ex.compose([a,b],'ground'))
        self.assertEqual(len(both['zones']),1)
        self.assertGreater(min(both['temperatures']),ex.price(ex.compose([a],'ground'))['temperatures'][0])
        ex.offer['planes']['power']['layer']='B.Cu'
        self.assertIsNone(ex.price(ex.compose([a,b],'both')))

    def test_exclusion_and_denial(self):
        ex = self.ex
        request = deepcopy(ex.offer)
        request.update(planes={},allow_spread=False,reserved=[[[36,2],[37,2],[37,12],[36,12]]])
        test = Exchange(ex.path,ex.board,request,ex.menu)
        win = test.search(rounds=1)
        self.assertFalse(win['zones'])
        self.assertTrue(all(not test.reserved.intersects(b.core) for b in win['bids']))
        s = next(iter(request['cells'].values()))
        s.update(hard_box=True,box=[5,5,6,6])
        with self.assertRaisesRegex(ValueError,'no feasible'):
            Exchange(ex.path,ex.board,request,ex.menu).search(rounds=1)

    def test_archive(self):
        def row(w,t):
            return dict(errors=[],open=0,parity=0,solves=[dict(total_W=w,peak_C=t)]*2)
        r = verified_archive(dict(a=row(.1,100),b=row(.2,90),bad=row(.3,110),
                                  lost=dict(row(.01,80),rejected=['displaced']),failed=dict(row(.01,80),open=1)))
        self.assertEqual(r['front'],['a','b'])
        self.assertEqual(r['front'],r['sensitive'])

    def test_feedback(self):
        folder = Path(os.environ['M19C_RESULTS'])/'dual-v1'
        d = json.loads((folder/'agreement/agreement.json').read_text())
        r = audit(folder)
        ex = self.ex
        self.assertNotEqual(ex.rev,ex.reopen(d,r).rev)
        for key in ('revision','agreement_key','open','rejected'):
            with self.assertRaises(ValueError):
                ex.reopen(d,dict(r,**{key:1}))


if __name__=='__main__':
    unittest.main()
