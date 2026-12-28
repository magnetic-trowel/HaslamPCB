# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""partgen_bulkcap reads tables by where the words stand on the page: checked on a made-up page, without a data sheet."""
import unittest
from unittest import mock

import partgen_bulkcap as gen


def word(x,y,t):
    return (x,y-3.,x+4.*len(t),y+3.,t)


class Tables(unittest.TestCase):
    def read(self,page,**s):
        with mock.patch.object(gen,'words',lambda pdf,p:page):
            return gen.matrix_rows(dict(decode=lambda r:r,**s),None)

    def test_capacitance_down_voltage_across(self):
        page = [word(110,10,'16V'),word(210,10,'25V'),word(20,30,'1,000'),word(20,50,'47'),
                word(90,27,'8×10'),word(120,27,'0.17'),word(140,27,'450'),word(90,33,'10×7.7'),word(120,33,'0.16'),word(140,33,'460'),
                word(190,50,'5×5.7*'),word(220,50,'0.8'),word(240,50,'150'),word(90,50,'8×10'),word(120,50,'90')]
        t = [dict(page=1,heads=(16.,25.),shape='{:g}V',left=80,cap_right=60,end=100)]
        found,lost = self.read(page,matrix=t,cell=('z','ripple'),case=r'(?P<D>\d+(?:\.\d+)?)×(?P<L>\d+(?:\.\d+)?)\*?')
        self.assertEqual([(r['V'],r['cap'],r['D'],r['L'],r['z'],r['ripple']) for r in found],[(16,1000,8,10,.17,450),(16,1000,10,7.7,.16,460),(25,47,5,5.7,.8,150)])
        self.assertEqual(lost,['p. 1 y 50: 8×10 90'])         # a number is missing: printed, not read

    def test_a_cell_between_two_capacitances_is_not_read(self):
        page = [word(110,10,'16V'),word(20,30,'33'),word(20,50,'47'),word(90,40,'8×10'),word(120,40,'450')]
        found,lost = self.read(page,matrix=[dict(page=1,heads=(16.,),shape='{:g}V',left=80,cap_right=60,end=100)],cell=('ripple',))
        self.assertEqual((found,len(lost)),([],1))

    def test_size_down_voltage_across(self):
        page = [word(110,10,'16'),word(210,10,'25'),word(20,30,'5×11'),word(90,30,'100'),word(120,30,'0.22'),word(190,30,'68'),word(220,30,'0.25')]
        found,lost = self.read(page,matrix=[dict(page=1,by_size=1,heads=(16.,25.),left=80,cap_right=60,end=100)],cell=('cap','z'))
        self.assertEqual([(r['V'],r['cap'],r['D'],r['L'],r['z']) for r in found],[(16,100,5,11,.22),(25,68,5,11,.25)])
        self.assertFalse(lost)

    def test_voltage_printed_once_beside_its_block(self):
        line = lambda y,c,size:[word(60,y,c),word(100,y,size),word(140,y,'250'),word(180,y,'0.4')]
        page = [word(20,35,'16'),*line(30,'47','5×11'),*line(40,'1,000','10×16'),word(20,65,'25'),*line(60,'33','5×11'),*line(70,'100','6.3×11')]
        s = dict(decode=lambda r:r,cell=('ripple','z'),stack=[dict(page=1,lo=0,cap=50,hi=300,top=5,end=100)])
        with mock.patch.object(gen,'words',lambda pdf,p:page):
            found,lost = gen.stack_rows(s,None)
        self.assertEqual([(r['V'],r['cap'],r['D'],r['L'],r['z']) for r in found],[(16,47,5,11,.4),(16,1000,10,16,.4),(25,33,5,11,.4),(25,100,6.3,11,.4)])
        self.assertFalse(lost)
        page.append(word(20,90,'35'))          # a voltage without a block
        with mock.patch.object(gen,'words',lambda pdf,p:page),self.assertRaises(ValueError):
            gen.stack_rows(s,None)

    def test_letters_set_apart_are_joined(self):
        self.assertEqual([w[4] for w in gen.glued([(0,0,4,6,'6'),(5,0,6,6,'.'),(7,0,11,6,'3'),(20,0,24,6,'8')],1.6)],['6.3','8'])

    def test_ruled_cells_merged_over_rows(self):
        # three columns, three rows; the capacitance is one cell over the first two rows
        v = [(x,0,60) for x in (0,50,100,150)]
        page = [word(20,20,'100'),word(20,50,'47'),word(60,10,'8×10'),word(60,30,'10×10'),word(60,50,'5×11'),word(110,10,'0.17'),word(110,30,'0.12')]
        h = [(y,0,150) for y in (0,40,60)]+[(20,50,150)]
        s = dict(ruled=[dict(page=1,top=0,end=60,V=16.,cols=dict(cap=25,size=70,z=120))],decode=lambda r:r)
        with mock.patch.object(gen,'words',lambda pdf,p:page),mock.patch.object(gen,'rules',lambda pdf,p:(h,v)):
            found,lost = gen.ruled_rows(s,None)
        self.assertEqual([(r['V'],r['cap'],r['D'],r['L'],r['z']) for r in found],[(16,100,8,10,.17),(16,100,10,10,.12)])
        self.assertEqual(len(lost),2)          # 47 uF and its size: the impedance is missing

    def test_curve_drawn_as_a_branch_is_completed(self):
        low = [(10.,100.),(100.,10.),(1000.,1.),(10000.,.1),(100000.,.1)]
        branch = [(1000.,1.),(10000.,.4),(100000.,.4)]
        fig = [dict(frame=(0,0,100,100),traces=[dict(points=low),dict(points=branch),dict(points=[(10.,1.),(20.,1.)])])]
        with mock.patch.object(gen.figvec,'figures',lambda *a,**k:fig):
            got = gen.traces('sheet',1,(50,50),(10,1e5,.01,100))
        self.assertEqual(got,[[(10.,100.),(100.,10.),*branch],low])          # the fragment of the grid is dropped


class Series(unittest.TestCase):
    def test_a_row_that_contradicts_itself_is_not_read(self):
        from bulkcap_series import jianghai
        row = dict(z=.1,tan=.22,lc='63',ripple='1 190',D=10.,L=10.2)
        r = jianghai(dict(row,esr120=.3,pn='ECV0JVZ2102M1010V1ΔE3'))
        self.assertEqual((r['V'],r['cap'],r['ripple'],r['pn'],r['variants'][0][:21]),(6.3,1000.,1190.,'ECV0JVZ2102M1010V1XE3','ECV0JVZ2102M1010V1GE3'))
        with self.assertRaises(ValueError):          # 0.03 ohm at 120 Hz is not 1000 uF with tan 0.22
            jianghai(dict(row,esr120=.03,pn='ECV0JVZ2102M1010V1ΔE3'))
        with self.assertRaises(ValueError):          # the order code says 12.5 mm
            jianghai(dict(row,esr120=.3,pn='ECV0JVZ2102M1213V1ΔE3'))
        self.assertIsNone(jianghai(dict(row,esr120=.3,pn='ECR2CBK101M◊◊∆∆1012')))          # 160 V

    def test_size_tan_and_capacitance_must_fit_the_part_number(self):
        from bulkcap_series import aishi,jarson,ovz
        volts = aishi((6.3,35.),(.22,.12))
        r = volts(dict(D=10.,L=12.5,tan=.24,z=.05,ripple=1.,pn='ERE0JM222G1BOT'))          # 2200 uF: 0.22 and 0.02 once more
        self.assertEqual((r['V'],r['cap']),(6.3,2200.))
        self.assertIsNone(volts(dict(D=8.,L=11.,tan=.2,pn='ERE2EM100F11OT')))          # 250 V
        for bad in (dict(D=8.,L=11.,tan=.12,pn='ERE1VM101E11OT'),dict(D=8.,L=11.,tan=.22,pn='ERE1VM101F11OT'),dict(D=8.,L=11.,tan=.12,lc=500.,pn='SPZ1VM331F11O00RAXXX')):
            with self.assertRaises(ValueError):          # diameter; tan of another voltage; leakage below 0.2 CV
                volts(bad)
        self.assertEqual(jarson(dict(D=12.5,L=13.5,before=6.3,pn='LZ0J222M1313'))['cap'],2200.)          # 6.3 is the voltage beside the row
        with self.assertRaises(ValueError):
            jarson(dict(D=4.,L=5.7,before=10.,pn='FZ1C150M0406'))
        self.assertEqual(ovz(dict(surge=18.,cap=470.,D=10.,L=12.6))['pn'],'OVZ471M1CTR-1013')
        self.assertIsNone(ovz(dict(surge=18.,cap=100.,D=6.3,L=7.7)))

    def test_part_number_and_life_from_the_size(self):
        from bulkcap_series import samxon,sk_life
        row = dict(V=25.,cap=470.,D=10.,L=12.5,pf=477.)
        self.assertEqual(samxon('GT')(row)['pn'],'EGT477M1EG1BRR')
        with self.assertRaises(ValueError):
            samxon('GT')(dict(row,pf=227.))          # the code beside the capacitance says 220 uF
        self.assertEqual([sk_life(dict(V=V,D=D,L=L)) for V,D,L in ((6.3,6.3,12.),(25.,8.,12.),(63.,8.,16.),(63.,10.,12.5),(6.3,10.,16.))],[6000,9000,9000,9000,10000])

    def test_rows_read_by_eye_belong_to_one_file(self):
        import tempfile
        from bulkcap_series import ymin
        with tempfile.NamedTemporaryFile() as f:
            f.write(b'sheet')
            f.flush()
            s = dict(seen=gen.hashlib.sha256(b'sheet').hexdigest(),cell=('lc','tan','esr','ripple'),decode=ymin('VPL','VTM'),by_eye={3:'25 330 10x8.5 1650 0.08 16 4100'})
            r = gen.seen_rows(s,f.name)[0][0]
            self.assertEqual((r['pn'],r['page'],r['esr']),('VPLE0851E331MVTM',3,16.))
            with self.assertRaises(ValueError):
                gen.seen_rows(s|dict(seen='0'*64),f.name)
            with self.assertRaises(ValueError):          # leakage that is not 0.2 CV: a slip of the eye
                gen.seen_rows(s|dict(by_eye={3:'25 330 10x8.5 1050 0.08 16 4100'}),f.name)

    def test_every_series_names_its_sheet_and_what_it_rests_on(self):
        from bulkcap_series import SERIES
        for k,s in SERIES.items():
            with self.subTest(k):
                self.assertTrue((s.get('expect') or len(s['seen'])==64) and s['url'].startswith('https://') and s['file'])
                self.assertIn(s['mount'],('smd','radial','chip'))
                if s['mount']=='chip':
                    self.assertTrue(s['chip'] and s['terminals'] and len(s['chip_tol'])==3 and ('ripple_at' not in s or s['ripple_at_loc']))


if __name__=='__main__':
    unittest.main()
