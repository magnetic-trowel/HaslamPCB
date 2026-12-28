# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The reader of capacitance range grids and the part number codes of partgen_mlcc_catalogue.py, without the catalogues."""
import unittest

import _haslam  # noqa: F401
import partgen_mlcc_catalogue as cat


def page(cells):
    """Two sizes with four and five voltages; cells are (x, row, entry)."""
    volts = [(100,'10'),(120,'16'),(140,'25'),(160,'50'),(180,'10'),(200,'16'),(220,'25'),(240,'50'),(260,'100')]
    rows = {'(100)':150,'(101)':160}
    return [(130,90,'0402'),(220,90,'0603')]+[(x,110,t) for x,t in volts]+[(60,y,t) for t,y in rows.items()]+[(x,rows[r],t) for x,r,t in cells]


def read(cells,row='(101)'):
    return cat.grid(page(cells),set(cat.METRIC),lambda t:t==row,r'([\d.]+)',r'[A-Z]')


class Grid(unittest.TestCase):
    def test_a_cell_belongs_to_the_voltage_above_it(self):
        self.assertEqual(read([(161,'(101)','N'),(259,'(101)','S'),(200,'(100)','X')]),{('0402',50.):'N',('0603',100.):'S'})

    def test_an_empty_cell_stays_empty(self):
        self.assertNotIn(('0402',50.),read([(140,'(101)','N')]))

    def test_a_title_that_is_missing_gives_nothing(self):
        w = [x for x in page([(161,'(101)','N')]) if x[2]!='0402']
        self.assertEqual(cat.grid(w,set(cat.METRIC),lambda t:t=='(101)',r'([\d.]+)',r'[A-Z]'),{})


class Codes(unittest.TestCase):
    def test_capacitance(self):
        self.assertEqual([cat.picofarad(c) for c in ('104','2R4','0R5','226')],[1e5,2.4,.5,2.2e7])

    def test_part_numbers(self):
        self.assertEqual(cat.TDK.fullmatch('CGA3E1X7R1V105K080AC').groups()[1:7],('3','E','1','X7R','1V','105'))
        self.assertEqual(cat.TY.fullmatch('LMK107BBJ106MALT').groups()[:6],('L','107','B','BJ','106','M'))
        self.assertEqual(cat.TY.fullmatch('EMK105BJ105MV-F').groups()[:6],('E','105','','BJ','105','M'))
        self.assertIsNone(cat.WALSIN.fullmatch('0402B104K160'))


if __name__=='__main__':
    unittest.main()
