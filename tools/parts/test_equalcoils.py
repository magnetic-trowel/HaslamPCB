# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Equal tables and curves of inductors and beads are marked, and counted once."""
import copy
import unittest

import equalcoils

VALUES = {1.:(50,9000.,.9),2.2:(80,6000.,.8),4.7:(130,4000.,.7),10.:(240,3000.,.5),22.:(480,1900.,.4),47.:(900,1100.,.3)}


def series(maker,scale=1.,code='J',**change):
    out = {}
    for nh,(dcr,srf,amps) in VALUES.items():
        m = f'{maker}-{nh:g}N{code}'
        out[m] = {'mpn':m,'class':'inductor','manufacturer':maker,'family':f'{maker} coil','package':dict(name='0402 (1005 metric)'),
                  'params':dict(inductance_uH=dict(typ=nh/1e3),dcr_mohm=dict(max=dcr*scale),srf_MHz=dict(min=srf*scale),irms_A=dict(max=amps)),'notes':['Generated.']}
    return out


def curve(k=1.):
    return dict(x='frequency_MHz',y='impedance_ohm',points=[[f,k*f**.5*100] for f in (1.,3.,10.,30.,100.,300.)],method='digitized',uncertainty='+-10 ohm (1 % of the axis)')


class EqualCoilsTest(unittest.TestCase):
    def test_table_of_two_makers(self):
        r = {**series('Aaa'),**series('Bbb'),**series('Ccc',1.3)}
        equalcoils.mark(r)
        p = r['Bbb-10NJ']['params']
        self.assertEqual((p['dcr_mohm']['shared_as'],p['srf_MHz']['shared_as']),('Aaa-10NJ',)*2)
        self.assertNotIn('shared_as',r['Aaa-10NJ']['params']['dcr_mohm'])
        self.assertNotIn('shared_as',r['Ccc-10NJ']['params']['dcr_mohm'])        # only the round currents agree
        self.assertNotIn('shared_as',r['Ccc-10NJ']['params']['irms_A'])
        self.assertIn('Aaa-10NJ (Aaa)',r['Bbb-10NJ']['notes'][0])
        again = copy.deepcopy(r)
        equalcoils.mark(again)
        self.assertEqual(again,r)

    def test_tolerances_of_one_maker(self):
        r = {**series('Aaa'),**series('Bbb'),**series('Bbb',code='G')}
        equalcoils.mark(r)
        p = r['Bbb-10NJ']['params']['dcr_mohm']
        self.assertEqual((p['same_as'],p['shared_as']),('Bbb-10NG','Aaa-10NJ'))
        self.assertEqual(r['Bbb-10NG']['params']['dcr_mohm'].get('same_as'),None)
        names = {x['params']['dcr_mohm'].get('shared_as',x['params']['dcr_mohm'].get('same_as',m)) for m,x in r.items() if '-10N' in m}
        self.assertEqual(names,{'Aaa-10NJ'})

    def test_curves(self):
        r = {**series('Aaa'),**series('Aaa',code='K'),**series('Ddd',1.3)}
        for m,k in (('Aaa-10NJ',1.),('Aaa-10NK',1.005),('Ddd-10NJ',1.)):
            r[m]['curves'] = dict(impedance_vs_frequency=curve(k))
        equalcoils.mark(r)
        self.assertEqual(r['Aaa-10NK']['curves']['impedance_vs_frequency']['same_as'],'Aaa-10NJ')
        self.assertNotIn('same_as',r['Ddd-10NJ']['curves']['impedance_vs_frequency'])      # another maker, another table, one curve: chance
        r['Aaa-10NK']['curves']['impedance_vs_frequency'] = curve(1.2)
        equalcoils.mark(r)
        self.assertNotIn('same_as',r['Aaa-10NK']['curves']['impedance_vs_frequency'])

    def test_equal_plateau_is_not_an_equal_curve(self):
        def line(peak):
            return dict(x='frequency_MHz',y='inductance_uH',points=[[1.,.47],[3.,.46],[10.,.452],[30.,.451],[100.,.538],[150.,.7+peak/8],[200.,1.2+peak]],method='digitized',uncertainty='+-3 %')
        self.assertTrue(equalcoils.alike(line(0.),line(.03)))
        self.assertFalse(equalcoils.alike(line(0.),line(.23)))

    def test_library_is_marked(self):
        paths,records = equalcoils.load()
        fresh = copy.deepcopy(records)
        equalcoils.mark(fresh)
        self.assertEqual([m for m in records if records[m]!=fresh[m]],[])


if __name__=='__main__':
    unittest.main()
