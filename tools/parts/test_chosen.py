# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The choice of values out of a long series."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import chosen

E12 = (1.,1.2,1.5,1.8,2.2,2.7,3.3,3.9,4.7,5.6,6.8,8.2)


def coil(nh,amps=.5,height=.5):
    code = (f'{nh:.1f}'.replace('.','N') if nh<10 else f'{nh:.0f}N') if nh<100 else f'R{nh/10:.0f}'
    return {'class':'inductor','family':'Maker XX','mpn':f'XX1005-{code}JT','package':dict(name='0402',body_mm=[1.,.5,height]),
            'params':dict(inductance_uH=dict(typ=nh/1e3),rated_current_A=dict(max=amps))}


class ChosenTest(unittest.TestCase):
    def setUp(self):
        self.series = [coil(round(e*10**d,1)) for d in (0,1) for e in E12]+[coil(100.)]

    def values(self,keep,records=None):
        return sorted(chosen.value(r) for r in records or self.series if r['mpn'] in keep)

    def test_step_and_ends(self):
        self.assertEqual([round(v,1) for v in self.values(chosen.choose(self.series,()))],[1.,1.5,2.2,3.3,4.7,6.8,10.,15.,22.,33.,47.,68.,100.])

    def test_census_name_with_another_tolerance(self):
        keep = chosen.choose(self.series,{'XX100527NKB','XX10053N9'})
        self.assertIn('XX1005-27NJT',keep)
        self.assertIn('XX1005-3N9JT',keep)
        self.assertNotIn('XX1005-39NJT',keep)

    def test_rating_and_height(self):
        odd = [coil(18.,.9) if r['mpn']=='XX1005-18NJT' else coil(82.,height=.8) if r['mpn']=='XX1005-82NJT' else r for r in self.series]
        keep = chosen.choose(odd,())
        self.assertIn('XX1005-18NJT',keep)
        self.assertIn('XX1005-82NJT',keep)

    def test_value_in_two_heights(self):
        both = [coil(12.,.9,.5) if r['mpn']=='XX1005-12NJT' else r for r in self.series]
        low = coil(12.,.5,.8)
        low['mpn'] = 'XX1005L12NJT'
        keep = chosen.choose(both+[low],())
        self.assertIn('XX1005L12NJT',keep)                          # the only one of its height
        thick = [dict(coil(v,.5,.8),mpn=f'XX1005T{v:.0f}NJT') for v in (47.,56.,68.)]
        keep = chosen.choose(self.series+thick,())
        self.assertLessEqual({'XX1005T47NJT','XX1005T68NJT'},keep)

    def test_stem_of_a_rounded_code(self):
        self.assertEqual(chosen.stem(dict(coil(12.3),mpn='0806SQ-12NJLC')),'0806SQ12N')
        self.assertEqual(chosen.stem(dict(coil(3.3),mpn='1206CS-030XJRC')),'1206CS030')
        bead = {'class':'ferrite_bead','params':dict(impedance_100MHz_ohm=dict(typ=600.))}
        self.assertEqual(chosen.stem(dict(bead,mpn='HZ0201A601R-10')),'HZ0201A601')

    def test_small_series_stays(self):
        self.assertEqual(len(chosen.choose(self.series[:8],())),8)

    def test_write(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(chosen.partlib,'ROOT',Path(t)), mock.patch.object(chosen.partlib,'write') as w:
            (Path(t)/'inductor').mkdir()
            rec = self.series[0]
            self.assertFalse(chosen.write(Path(t)/'inductor',rec))
            self.assertTrue(chosen.write(Path(t)/'inductor',rec,[rec['mpn']]))
            self.assertTrue(chosen.write(Path(t)/'elsewhere'/'x',rec))
            self.assertEqual(w.call_count,2)
            self.assertTrue(chosen.write(Path(t)/'inductor',dict(rec,mpn='YY-T'),['YY'],'YY'))
            self.assertEqual(chosen.absent(['YY','YY-T',rec['mpn'],'ZZ']),['ZZ'])


if __name__=='__main__':
    unittest.main()
