# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""partgen_tantalum.py on the text of made-up sheets: columns, tolerance and voltage tables, and that nothing is dropped in silence."""
import contextlib
import io
from unittest import TestCase
from unittest.mock import patch

import _haslam  # noqa: F401
import partgen_tantalum as pt

SPEC = """TECHNICAL SPECIFICATIONS
Rated Voltage (VR)       ≤ +85°C:   6.3   10
Category Voltage (VC)    ≤ +125°C:  4     7
Surge Voltage (VS)       ≤ +85°C:   8     13
Surge Voltage (VS)       ≤ +125°C:  5     8
"""
ROWS = """TPSA106*010#0900   A  10  10  85  7  125  1.0  6  900  0.289  0.260  0.115  1
TPSB336*006#0600   B  33  6.3 85  4  125  2.1  6  600
"""


class Tables(TestCase):
    def read(self,key,text):
        out = io.StringIO()
        with patch.object(pt,'pages',lambda pdf:text.split('\f')),contextlib.redirect_stdout(out):
            return pt.avx_rows(key,None),out.getvalue()

    def test_columns_and_unmatched_rows(self):
        (found,lost),_ = self.read('TPS',SPEC+'\f'+ROWS)
        self.assertEqual([(r['row'],r['size'],r['cap'],r['vc'],r['esr'],r['r125'],r['page']) for r in found],[('TPSA106*010#0900','A',10.,7.,900.,.115,2)])
        self.assertEqual([l.split()[0] for l in lost],['TPSB336*006#0600'])          # a row that lost columns is handed back, not dropped

    def test_a_60_degree_part_is_named_and_left_out(self):
        (found,lost),said = self.read('F98','F980J106MUALZT  U  10  6.3  25.0  40  20  27  25  –  11  ±30  3\n')
        self.assertEqual((found,lost),([],[]))
        self.assertIn('F980J106MUALZT',said)

    def test_voltage_tables(self):
        with patch.object(pt,'pages',lambda pdf:[SPEC,'']):
            self.assertEqual(pt.avx_table(None,'Category Voltage (VC'),{125:{6.3:4.,10.:7.}})
            self.assertEqual(pt.avx_table(None,'Surge Voltage (VS'),{85:{6.3:8.,10.:13.},125:{6.3:5.,10.:8.}})
        with patch.object(pt,'pages',lambda pdf:[SPEC.replace('4     7','4'),'']),self.assertRaises(ValueError):
            pt.avx_table(None,'Category Voltage (VC')

    def test_a_missing_sentence_stops_the_record(self):
        with patch.object(pt,'pages',lambda pdf:['one  two','three']):
            self.assertEqual(pt.page_of(None,'one two'),1)
            with self.assertRaises(ValueError):
                pt.page_of(None,'four')

    def test_spread_is_wide_and_repeatable(self):
        rows = [dict(row=f'{c}{v}',cap=c,V=v,size=s,esr=1.*e) for c in (1.,10.,100.) for v,s in ((4.,'A'),(35.,'D')) for e in (10,900)]
        a = pt.spread(rows,5)
        self.assertEqual(a,pt.spread(rows,5))
        self.assertEqual((len(a),{r['cap'] for r in a}>={1.,100.},{r['size'] for r in a}),(5,True,{'A','D'}))

    def test_every_series_keeps_its_own_sheet(self):
        self.assertEqual({k:pt.SHEETS[k]['maker'] for k in ('TPS','TPC','POSCAP-TPS','POSCAP-TPC')},{'TPS':'KYOCERA AVX','TPC':'KYOCERA AVX','POSCAP-TPS':'Panasonic Industry','POSCAP-TPC':'Panasonic Industry'})
        self.assertEqual(len({pt.file_of(k,'.') for k in ('TPS','TPC','POSCAP-TPS','POSCAP-TPC')}),4)

    def test_poscap_rows(self):
        text = """6TPE220MAZB  A  105 5.0 105 3.5 2.8 1.9 B2 1900 35 0.10 138.6 xyz 3000
6TPE330MAZ   A  105 5.0 105 9.9 2.8 1.9 B2 1900 35 0.10 138.6 xyz 3000
"""
        with patch.object(pt,'pages',lambda pdf:[text]):
            found,lost = pt.poscap_rows('TPE',None)
        self.assertEqual([(r['row'],r['V'],r['cap'],r['vc'],r['ripple'],r['esr'],r['size']) for r in found],[('6TPE220MAZB',6.3,220.,5.,1900.,35.,'B2')])
        self.assertEqual(len(lost),1)

    def test_vishay_rows(self):
        text = """ 6.3 VDC AT +85 °C; 4 VDC AT +125 °C
  10   A   TR3A106(1)6R3(2)2000   0.6   6   2.000   0.19
  220  B   TR3B227M6R3(2)1100   8.8   18   1.100   0.28
  33   A   TR3A106(1)6R3(2)1500   0.6   6   1.500   0.22
  15   A   TR3A156(1)6R3(2)1500   0.9   6
"""
        with patch.object(pt,'pages',lambda pdf:[text]):
            found,lost = pt.vishay_rows('TR3',None)
        self.assertEqual([(r['pn'],r['tol'],r['V'],r['vc']) for r in found],[('TR3A106K6R3C2000',10,6.3,4.),('TR3A106M6R3C2000',20,6.3,4.),('TR3B227M6R3C1100',20,6.3,4.)])
        self.assertEqual(len(lost),2)           # a part number that contradicts its row, and a row that lost columns

    def test_vishay_rows_that_contradict_themselves(self):
        text = 'MAXIMUM PERMISSIBLE POWER DISSIPATION AT +25 °C (W) IN FREE AIR\n A 0.075\n B 0.085\n ESR in mΩ'
        def on(row,esr,ripple,key='TR3'):
            doubts = []
            with patch.object(pt,'pages',lambda pdf:[text]):
                got = pt.vishay_doubts(key,dict(row=row,size='B',ripple=ripple,page=1),None,esr,doubts)
            return got,[d['keys'][0] for d in doubts]
        self.assertEqual(on('TR3B475(1)025(2)0900',900.,.31),((900.,.31),[]))
        self.assertEqual(on('TR3B475(1)025(2)0900',9000.,.1),((900.,.31),['esr_100kHz_mohm']))                    # the code names the ESR
        self.assertEqual(on('293D475X9025B2',900.,.4,'293D'),((900.,.31),['esr_100kHz_mohm']))                    # above the power limit: the limit
        self.assertEqual(on('293D475X9025B2',900.,.2,'293D'),((900.,.2),['ripple_current_100kHz_25C_A']))         # below it: as printed
        with self.assertRaises(ValueError):
            on('TR3B475(1)025(2)0900',9000.,.5)

    def test_floor_life_cells_span_rows(self):
        words = [('Reflow',500,10),('Reflow',540,10),('2a',500,30),('3',540,30),('5',500,65),('–',540,65),('6TPE100MI',50,25),('6TPE100MIL',50,35),('2TPSF270M6E',50,65)]
        rules = [(480,560,y) for y in (20,50,80)]+[(40,480,30)]
        with patch.object(pt,'ruled',lambda pdf,page:(words,rules)):
            self.assertEqual([pt.floor_life(None,1,p) for p in ('6TPE100MI','6TPE100MIL','2TPSF270M6E')],[['2a','3'],['2a','3'],['5','–']])
