# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The records of partgen_ti_switcher_more.py: units, key names and junction limits, and the column of a printed number."""
import json
import re
from pathlib import Path
from unittest import TestCase, mock

import check_columns as cc
import partgen_ti_switcher as base
import partgen_ti_switcher_more as more

RECORDS = Path(__file__).parents[2]/'haslam/src/haslam/parts/records'


def records():
    """(mpn, record) of every part the generator writes."""
    files = {p.name:p for p in RECORDS.glob('*/*.json')}
    for f in more.F.values():
        for mpn in f['parts']:
            yield mpn,json.loads(files[mpn.replace('/','_')+'.json'].read_text())


def limits(p):
    return [p[k] for k in ('min','typ','max') if p.get(k) is not None]


class Records(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.all = list(records())

    def test_reference_is_in_volts_and_below_the_output(self):
        for mpn,r in self.all:
            p = r['params']
            if 'reference_V' not in p:
                continue
            ref = limits(p['reference_V'])
            with self.subTest(mpn):
                self.assertTrue(all(.03<abs(v)<=5.2 for v in ref),ref)
                out = limits(p.get('output_V',{})) or limits(p.get('vout_V',{}))
                if out and max(out)>0:
                    self.assertLessEqual(min(ref),max(out)*1.03)

    def test_output_equation_uses_the_reference(self):
        for mpn,r in self.all:
            e = (r.get('equations') or {}).get('output_setting') or {}
            m = re.search(r'= -?([\d.]+) V\*\(1 \+',e.get('expr',''))
            ref = limits(r['params'].get('reference_V',{}))
            if m and ref and mpn!='TPS63710DRRR':                                # its reference is 0.9 of the output of the inverting stage: 0.7 V/0.9
                with self.subTest(mpn):
                    self.assertTrue(min(ref)*.98<=float(m[1])<=max(ref)*1.02,(m[1],ref))

    def test_one_name_for_one_quantity(self):
        for mpn,r in self.all:
            with self.subTest(mpn):
                self.assertEqual(set(r['params'])&set(more.NAMES),set())
                self.assertEqual([k for k in r['params'] if re.match('rds_(on_)?(high|low|hs|ls)',k)],[])

    def test_limits_in_order(self):
        for mpn,r in self.all:
            for k,p in r['params'].items():
                if isinstance(p,dict) and all(isinstance(v,(int,float)) for v in limits(p)):
                    with self.subTest(mpn,key=k):
                        self.assertEqual(limits(p),sorted(limits(p)))


HEAD = dict(cond=200,min=340,typ=380,max=420)


def page(*rows):
    out = [cc.Word(50,100,90,108,'PARAMETER')]+[cc.Word(HEAD[k],100,HEAD[k]+20,108,k.upper()) for k in ('min','typ','max')]+[cc.Word(460,100,480,108,'UNIT')]
    for n,(label,cells) in enumerate(rows):
        y,x = 120+20*n,50
        for w in label.split():
            out.append(cc.Word(x,y,x+5*len(w),y+8,w))
            x += 5*len(w)+3
        out += [cc.Word(HEAD[k],y,HEAD[k]+5*len(v),y+8,v) for k,v in cells.items()]
    return out


class Column(TestCase):
    def state(self,key,values,*rows):
        ws = page(*rows)
        with mock.patch.object(base,'_table',return_value=(ws,[(100,[(k,next(w for w in ws if w.text==k.upper())) for k in ('min','typ','max')])])):
            return base.column_of('x.pdf',1,key,values)[0]

    def test_value_in_its_column(self):
        self.assertEqual(self.state('quiescent_uA',{'typ':'12','max':'20'},('Quiescent current',dict(typ='12',max='20'))),'right')

    def test_value_in_another_column(self):
        self.assertEqual(self.state('quiescent_uA',{'max':'12'},('Quiescent current',dict(typ='12'))),'wrong')

    def test_value_not_on_the_page(self):
        self.assertEqual(self.state('quiescent_uA',{'max':'13'},('Quiescent current',dict(typ='12'))),'unknown')
