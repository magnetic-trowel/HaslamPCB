# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""partgen_film.py on the text of made-up sheets: columns, part number checks, sparse tables, and that nothing is dropped in silence."""
from unittest import TestCase
from unittest.mock import patch

import _haslam  # noqa: F401
import partgen_film as pf

WIMA_PAGE = """ 100 VDC/63 VAC        250 VDC/180 VAC
 0.01 uF   4   9   10   7.5 MKP1D021002C_ _ _ _ _ _     4   9   13   10   MKP1F021003C_ _ _ _ _ _
 47   ,,   45  65  57  52.5 MKP1D054709J_ _ _ _ _ _     4   9        10   MKP1F021503C_ _ _ _ _ _
"""
SNUBBER = """Lead spacing 10 mm
Type         B32671L
VRMS (V AC)  200     250            500
VR (V DC)    400     630    1000    1000
CR (nF)      dV/dt in V/us  dV/dt values
  4.7                       810     3800
 22          400     540    810
"""


class Tables(TestCase):
    def on(self,text,f,*a):
        with patch.object(pf,'pages',lambda pdf:text.split('\f')):
            return f(*a)

    def test_kemet_rows_check_the_code(self):
        text = """250 180 1.2 13.0 22.0 26.5 22.5 300 150,000 360 16 4.6 10.3 31 76IN4120(1)H3(2) R76IN4120(1)H3(2)
250 180 1.5 13.0 22.0 26.5 22.5 300 150,000 360 16 4.6 10.3 31 76IN4120(1)H3(2) R76IN4120(1)H3(2)
400 250 1.2 24.0 15.0 41.5 37.5 180 144,000 216 20 5 10.9 24 76MW4120(1)HLO2) R76MW4120(1)HLO2)
"""
        found,lost = self.on(text,pf.r76_all,'R76H',None)
        self.assertEqual([(r['pn'],r['cap'],r['esr'],r['irms'],r['rth']) for r in found],[('R76IN4120SEH3K',1.2,4.6,10.3,31.)])
        self.assertEqual(len(lost),2)

    def test_cde_group_voltage_and_repeated_row(self):
        text = """600 Vdc (275 Vac)
.10 940C6P1K-F 9.0 34.0 0.8 28 20 200 20 2.5
.10 940C6P1K-F 9.0 34.0 0.8 28 20 200 20 2.5
.15 940C6P15K-F 9.0 34.0 0.8 28
"""
        found,lost = self.on(text,pf.cde_rows,'940C',None)
        self.assertEqual([(r['pn'],r['V'],r['ac'],r['cap'],r['irms']) for r in found],[('940C6P1K-F',600.,275.,.1,2.5)])
        self.assertEqual(len(lost),2)

    def test_wima_columns_voltage_and_pins(self):
        found,lost = self.on(WIMA_PAGE,pf.wima_rows,'MKP10',None)
        self.assertEqual([(r['pn'],r['cap'],r['V'],r['ac'],r['pitch']) for r in found],
                         [('MKP1D021002C00KSSD',.01,100.,63.,7.5),('MKP1F021003C00KSSD',.01,250.,180.,10.),('MKP1D054709JD4KSSD',47.,100.,63.,52.5)])
        self.assertEqual(len(lost),1)

    def test_pulse_table_refuses_a_gap_between_its_ranges(self):
        text = '1000 ... 2200 1250 2300 2300 2300 3500 3500 7000 11500 11500 –\n0.1 ... 0.22 250 650 650 1150 1800 1800 1800 1800 1800 1800'
        self.assertEqual(self.on(text,pf.wima_dvdt,'MKP10',None,dict(cap=.0015,V=250.)),2300)
        self.assertEqual(self.on(text,pf.wima_dvdt,'MKP10',None,dict(cap=.22,V=100.)),250)
        for bad in (dict(cap=.082,V=100.),dict(cap=.001,V=3000.)):
            with self.assertRaises(ValueError):
                self.on(text,pf.wima_dvdt,'MKP10',None,bad)

    def test_sparse_dvdt_columns(self):
        rows = [dict(type='B32671',V=v,ac=a) for a,v in ((200.,400.),(250.,630.),(250.,1000.),(500.,1000.))]
        with patch.object(pf,'tdk_small_rows',lambda key,pdf:(rows,[])):
            get = lambda c,V,ac:self.on(SNUBBER,pf.tdk_l_dvdt,None,dict(type='B32671',cap=c,V=V,ac=ac))
            self.assertEqual([get(.0047,1000.,250.),get(.0047,1000.,500.),get(.022,630.,250.),get(.022,400.,200.)],[810,3800,540,400])
            with self.assertRaises(ValueError):
                get(.0047,400.,200.)

    def test_film_chip_rows_compare_the_code_with_the_first_column(self):
        text = """ 63 VDC = C0 100 VDC = D0
 63 VDC/40 VAC*   100 VDC/63 VAC*
 0.1 F 1812 3.0 SMDIC03100KA00_ _ _ _ 2220 3.5 SMDID03100QA00_ _ _ _
 2220 3.5 SMDIC03100QA00_ _ _ _ 2824 3.0 SMDID03150TA00_ _ _ _
"""
        found,lost = self.on(text,pf.chip_rows,'SMDPPS',None)
        self.assertEqual([(r['pn'],r['cap'],r['V'],r['code'],r['h']) for r in found],
                         [('SMDIC03100KA00KS00',.1,63.,'1812',3.),('SMDID03100QA00KS00',.1,100.,'2220',3.5),('SMDIC03100QA00KS00',.1,63.,'2220',3.5)])
        self.assertEqual(len(lost),1)

    def test_echu_rows(self):
        text = '0.012 ECHU1C123_X5 3.2 1.6 0.9 H1 ECHU1H123_X5 3.2 2.5 1.1 G1\n0.013 ECHU1C153_X5 3.2 1.6 0.9 H1'
        found,lost = self.on(text,pf.echu_rows,'ECHU',None)
        self.assertEqual([(r['pn'],r['cap'],r['V'],r['code']) for r in found],[('ECHU1C123JX5',.012,16.,'H1'),('ECHU1H123JX5',.012,50.,'G1')])
        self.assertEqual(len(lost),1)

    def test_an_esr_that_cannot_heat_the_part_is_not_taken(self):
        row = '250 180 {} 13.0 22.0 26.5 22.5 300 150,000 360 16 {} {} 31 76IN4{}(1)H3(2) R76IN4{}(1)H3(2)'
        text = '\n'.join(row.format(c,esr,amps,n,n) for c,esr,amps,n in ((1.0,4.6,10.3,'100'),(1.2,4.6,10.3,'120'),(1.5,.5,9.8,'150')))
        found,_ = self.on(text,pf.r76_all,'R76H',None)
        rise = [r['irms']**2*r['esr']/1e3*r['rth'] for r in found]
        self.assertEqual({round(r['usual'],1) for r in found},{15.1})
        self.assertEqual([r['pn'] for r,x in zip(found,rise) if x<.5*r['usual']],['R76IN4150SEH3K'])

    def test_figure_values(self):
        self.assertFalse(set(pf.RESONANCE)&pf.REFUSED)
        for (key,size,cap),(MHz,how) in pf.RESONANCE.items():
            self.assertIn(key,pf.FIGURE)
            nH = 1e3/((2*pf.pi*MHz)**2*cap)
            if size:
                self.assertTrue(.14<nH/(size+9)<1,(key,size,cap,nH))      # a box is up to 5 mm longer than its pins, leads 2 x 2 mm
