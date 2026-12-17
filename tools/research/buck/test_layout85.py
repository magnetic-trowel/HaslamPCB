# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import os
import shutil
import numpy as np
from layout85 import family,save,render,NETS,LAYERS
from layout83 import load_mesh
from audit85 import verify,metrics
from mount5 import saved_fills


class GeneralRouting(TestCase):
    def test_three_edits(self):
        for seed,kind in [(0,'parallel'),(2,'pour'),(4,'angle')]:
            pair,info = family(seed)
            self.assertEqual(info['kind'],kind)
            (a,z),(b,w) = pair
            self.assertEqual(a.sites,b.sites)
            self.assertEqual(a.vias,b.vias)
            self.assertNotEqual(z[0],info['branch'][0])
            self.assertEqual(z==w,kind!='pour')
            self.assertEqual(a.traces==b.traces,kind=='pour')
            self.assertNotEqual(render(a,z),render(b,w))
            self.assertEqual(family(seed), (pair,info))
            for board in (a,b):
                self.assertTrue(any(dx*dy!=0 and abs(dx)!=abs(dy) for
                                (x,y),(u,v),_,_ in board.traces for dx,dy in [(x-u,y-v)]))

    def test_unfilled_rejected(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'raw.kicad_pcb'
            path.write_text(render(*family(0)[0][0]))
            with self.assertRaisesRegex(ValueError,'refill'):
                list(saved_fills(path))

    @skipUnless(shutil.which(os.environ.get('HASLAM_KICAD_CLI','kicad-cli')),'KiCad required')
    def test_saved_fill_and_loop(self):
        with TemporaryDirectory() as tmp:
            pair,info = family(0)
            rows = []
            for i,(b,z) in enumerate(pair):
                path = Path(tmp)/f'loop{i}.kicad_pcb'
                r = save(path,b,z,info['branch'])
                self.assertGreater(r['added'],0)
                self.assertEqual({(n,l) for n,l,_ in saved_fills(path)},
                                 {(NETS[z[0]],LAYERS[z[1]])})
                self.assertEqual(len(load_mesh(path).electrodes),25)
                data = dict(trial=[1,2,3],buck=dict(values=[.5,.015,60],thermal=0.,
                            duty=.28,residual=.0001))
                row = dict(r,**info,base=data,fine=data)
                verify(path,row)
                rows.append(row)
                row['holes'] += 1
                with self.assertRaisesRegex(ValueError,'loop count'):
                    verify(path,row)
                row['holes'] -= 1
            self.assertEqual(rows[1]['holes'],rows[0]['holes']+1)
            np.testing.assert_allclose(metrics(rows,'fine','trial')[:,4:],[[.5,.015,60]]*2)
