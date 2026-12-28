# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The column check (check_columns.py) on made-up tables."""
from unittest import TestCase

import check_columns as cc

PLACES = dict(label=50,cond=200,min=340,typ=380,max=420,unit=460)


def page(*table):
    """Words of a page; each line a dict of place -> text, one word per 5 points a letter."""
    out = []
    for n,line in enumerate(table):
        for place,text in line.items():
            x = PLACES[place]
            for w in text.split(' '):
                out.append(cc.Word(x,100+15*n,x+5*len(w),108+15*n,w))
                x += 5*len(w)+2.5
    return out


HEAD = dict(label='PARAMETER',cond='TEST CONDITIONS',min='MIN',typ='TYP',max='MAX',unit='UNIT')
TABLE = page(
    HEAD,
    dict(label='Quiescent current',cond='no load',typ='12',max='20',unit='uA'),
    dict(label='Reference voltage',min='0.59',typ='0.60',max='0.61',unit='V'),
    dict(label='Current limit',min='1,500',typ='-',max='-',unit='mA'),
    dict(label='Offset voltage',max='±5',unit='mV'),
    dict(label='Minimum on-time',max='80',unit='ns'),
    dict(label='THERMAL METRIC',cond='PACKAGE',unit='UNIT'),
    dict(label='Thermal resistance',min='45',unit='K/W'))


class Columns(TestCase):
    def check(self,key,**p):
        record = dict(mpn='MADE-UP1',params={key:dict(dict(src='ds',loc='p. 7 characteristics',cond=''),**p)})
        return cc.check(record,{'ds':lambda n:TABLE if n==7 else []})

    def test_right_column(self):
        for key,p in (('quiescent_uA',dict(typ=12,max=20)),('reference_V',dict(min=.59,typ=.6,max=.61)),('current_limit_A',dict(min=1.5)),('on_time_min_ns',dict(max=80))):
            with self.subTest(key):
                self.assertEqual(self.check(key,**p),([],1))

    def test_wrong_column(self):
        for key,p,printed in (('quiescent_uA',dict(max=12),{'max':{'typ'}}),('current_limit_A',dict(typ=1.5),{'typ':{'min'}}),('on_time_min_ns',dict(typ=80),{'typ':{'max'}})):
            with self.subTest(key):
                hits,n = self.check(key,**p)
                self.assertEqual([(h[0],h[3]) for h in hits],[(key,7)])
                self.assertEqual({k:set(v) for k,v in hits[0][2].items()},printed)

    def test_plus_minus_gives_both_limits(self):
        self.assertEqual(self.check('offset_voltage_mV',min=-5,max=5),([],1))

    def test_no_row_no_verdict(self):
        self.assertEqual(self.check('quiescent_uA',typ=12.5),([],0))            # a number that is not printed
        self.assertEqual(self.check('gate_charge_nC',max=12),([],0))            # a number of some other row
        self.assertEqual(self.check('theta_ja_K_W',typ=45),([],0))              # a table without the headings
        self.assertEqual(self.check('quiescent_uA',max=12,method='model'),([],0))

    def test_turned_heading_is_no_table(self):
        self.assertEqual(cc.heading(page(dict(min='MAX',typ='TYP',max='MIN'))),[])
        self.assertEqual([k for k,_ in cc.heading(page(dict(min='Min.',typ='Nom',max='(Max)')))],['min','typ','max'])
