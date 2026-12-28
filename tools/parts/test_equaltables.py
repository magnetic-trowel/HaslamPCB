# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""equaltables names the parts that repeat one figure of a ratings table: on made-up tables, and on the fields the library holds."""
import unittest

import equaltables
from haslam.parts import library as partlib

SIZES = ((5.,11.),(6.3,11.),(8.,12.),(10.,16.))


def table(series,mohm,maker='M',volts=(16.,25.),longer=0.,key='esr_100kHz_mohm',tech='aluminium electrolytic'):
    """One part per size and voltage; `mohm` holds one value per size."""
    out = {}
    for (D,L),z in zip(SIZES,mohm):
        for V in volts:
            m = f'{series}-{D:g}-{V:g}'
            out[m] = dict(mpn=m,manufacturer=maker,family=f'{maker} {series}',technology=tech,package=dict(name=f'radial can {D:g} x {L+longer:g} mm, 2 mm pitch'),
                          params={'rated_V':dict(max=V),key:dict(max=z),'esr_120Hz_mohm':dict(max=z)})
    return out


class Marks(unittest.TestCase):
    def names(self,records,key='esr_100kHz_mohm'):
        return {m:(p.get('same_as'),p.get('shared_as')) for m,r in records.items() for k,p in r['params'].items() if k==key}

    def test_one_series_counts_each_size_once(self):
        r = table('A',(300,130,72,72))
        for _ in range(2):                                  # a second run changes nothing
            equaltables.mark(r)
            got = self.names(r)
            self.assertEqual(got['A-5-16'],(None,None))
            self.assertEqual(got['A-5-25'],('A-5-16',None))
            self.assertEqual(got['A-10-16'],(None,None))          # the value of 8 x 12 mm, but another can
            self.assertEqual(len({s or m for m,(s,_) in got.items()}),4)
        self.assertNotIn('same_as',r['A-5-25']['params']['esr_120Hz_mohm'])          # that one follows the capacitance

    def test_series_that_share_a_table(self):
        z = (300,130,72,50)
        r = table('A',z)|table('B',z[:3]+(45,),'N',longer=.5,key='impedance_100kHz_mohm')|table('C',(300,120,80,45),'O')
        equaltables.mark(r)
        got = self.names(r)|self.names(r,'impedance_100kHz_mohm')
        self.assertEqual(got['A-8-16'],(None,None))
        self.assertEqual(got['B-8-16'],(None,'A-8-16'))
        self.assertEqual(got['B-8-25'],('B-8-16','A-8-16'))
        self.assertEqual(got['B-10-25'],('B-10-16',None))          # 45 against 50 mohm: evidence of its own
        self.assertEqual(got['C-5-16'],(None,None))          # one equal value does not make a shared table

    def test_ripple_current_printed_again_for_another_temperature(self):
        amps = (.3,.5,.9,1.4)
        r = table('A',amps,key='ripple_current_100kHz_105C_A')|table('B',amps,key='ripple_current_100kHz_125C_A')|table('C',amps,key='ripple_current_120Hz_105C_A')
        equaltables.mark(r)
        self.assertEqual(self.names(r,'ripple_current_100kHz_125C_A')['B-5-16'],(None,'A-5-16'))
        self.assertEqual(self.names(r,'ripple_current_120Hz_105C_A')['C-5-16'],(None,None))

    def test_only_named_records_are_written(self):
        r = table('A',(300,130,72,50))
        equaltables.mark(r,['A-8-25'])
        self.assertEqual({m for m,(s,_) in self.names(r).items() if s},{'A-8-25'})

    def test_names_of_the_library_stand_for_themselves(self):
        recs = {r['mpn']:r for r in partlib.records().values() if str(r.get('technology')).startswith('aluminium')}
        marked = 0
        for m,r in recs.items():
            for k,p in r['params'].items():
                for field in ('same_as','shared_as'):
                    if field in p:
                        marked += 1
                        other = [q for n,q in recs[p[field]]['params'].items() if equaltables.kind(n)==equaltables.kind(k) and equaltables.equal(*map(equaltables.value,(p,q)))]
                        with self.subTest(m,param=k,field=field):
                            self.assertTrue(any(not {'same_as',field}&set(q) for q in other))
                            if field=='same_as':
                                self.assertEqual(recs[p[field]]['family'],r['family'])
        self.assertGreater(marked,1000)


if __name__=='__main__':
    unittest.main()
