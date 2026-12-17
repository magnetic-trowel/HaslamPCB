# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest

from design12 import design,AXES
from evolve12 import parents
from run12 import read
from optimize11 import VIEWS
from verify12 import refine


def result(x,*,failed=False):
    metrics = dict.fromkeys(AXES,x)
    return dict(rows=[(1,dict(card='c',vin=15,**metrics))],
                results={'net':dict(metrics=metrics,reasons=['invalid'] if failed else [])})


def example(values):
    return {k:dict(choice=dict(stage='discrete'),fast=result(v)) for k,v in values.items()}


class Accelerated(unittest.TestCase):
    def test_promote_and_recalibrate(self):
        pool = example(dict(a=1,b=1.1,c=1.4,d=4))
        controls = dict(a=result(1.1),b=result(1.55),c=result(1.4),d=result(4))
        checked,r = refine(pool,lambda names:((k,controls[k]) for k in names))
        self.assertEqual(r['rounds'],[['a'],['b'],['c']])
        self.assertEqual(set(checked),{'a','b','c'})
        self.assertEqual(r['witnesses'],{'d':'a'})

    def test_no_failed_witness(self):
        pool = example(dict(a=1,b=2,c=3))
        _,r = refine(pool,lambda names:((k,result(1,failed=True)) for k in names))
        self.assertFalse(r['witnesses'])
        with self.assertRaises(ValueError):
            refine(pool,lambda names:[])

    def test_architecture_and_ties(self):
        pool = example(dict(a=1,b=2,c=1,d=4))
        pool['b']['choice']['stage'] = 'integrated'
        checked,r = refine(pool,lambda names:((k,pool[k]['fast']) for k in names))
        self.assertEqual(set(checked),{'a','b','c'})
        self.assertEqual(set(r['witnesses']),{'d'})
        self.assertEqual(set(parents(pool,{'a'})),{'b','c','d'})

    def test_protection_requires_additional_checks(self):
        from fresh12 import synthesize,asdict
        pool = example(dict(a=1,b=2))
        d = synthesize('integrated',0)
        for n,item in pool.items():
            item['choice'] = asdict(d)
            r = item['fast']
            row = r['results'].pop('net')
            row['metrics']['headroom_A'] = 1 if n=='a' else 2
            r['results'][d.key] = row
            r['rows'][0][1].update(headroom_A=row['metrics']['headroom_A'],reasons=[])
        def evaluate(names):
            return {n:pool[n]['fast'] for n in names}
        self.assertEqual(set(refine(pool,evaluate)[0]),{'a'})
        self.assertEqual(set(refine(pool,evaluate,views=[VIEWS['protection']])[0]),{'a','b'})

    def test_validate_first(self):
        with TemporaryDirectory() as tmp:
            req = read(Path(__file__).with_name('intent12.json'))
            req['required']['vout_nominal_V'] = 6
            out = Path(tmp)/'unused'
            self.assertEqual(design(req,accelerated=out)['status'],'unsupported')
            self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                design(req,accelerated=out,run=out)

    @unittest.skipUnless(os.environ.get('HASLAM_M12C_RUN'),'requires completed comparison')
    def test_actual_selection(self):
        out = Path(os.environ['HASLAM_M12C_RUN'])
        req = read(Path(__file__).with_name('intent12.json'))
        proof = read(out/'m12c-audit.json')
        for priority,k in proof['direct'].items():
            r = design(dict(req,priority=None if priority=='balanced' else priority,
                            alternatives='front'),run=out,detail=True)
            self.assertEqual(r['candidate'],k)
            self.assertFalse(r['release'])
            self.assertEqual(r['front_size'],proof['selected']['views']['thermal']['size'])
            self.assertEqual(r['coverage']['direct_layouts'],proof['verified'])
            self.assertTrue((out/r['package']['folder']/'board.kicad_pcb').is_file())
