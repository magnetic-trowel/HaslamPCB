# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""partgen_module.py on a made-up sheet; no download needed."""
import re
import unittest
from pathlib import Path
from unittest import mock

import partgen_module as g

PAGE = g.squeeze('''Selection Guide   Part   Input   Output   Current   Efficiency  Load
   X05S-1W    4.5 – 5.5    5     200/20    78/82     2,400
   X12S-1W   (10.8-13.2)   12     84/9     79/83      560
   X12S-1WL    7.2         12     90/9     70/75      560
 Ripple & Noise 20 MHz    --   30   75 mVp-p''')


LINES = '''
  Parameter            Condition     min.   typ.   max.
  Ripple & Noise       20 MHz               30     75    mVp-p
  Supply current       no load                     12    mA
  Start-up current     9 A peak'''.split('\n')


class Module(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(g,'layout',lambda path: [LINES])
        p.start()
        self.addCleanup(p.stop)
        s = self.sheet = g.Sheet.__new__(g.Sheet)
        s.name,s.bad,s.books,s.paths = 'x',[],[[PAGE+g.squeeze(' '.join(LINES))]],[Path('x')]
        s.spec = dict(table=[(1,'Selection Guide','{mpn} {any}{vo} {ma}/{mamin} {effmin}/{eff.typ} {cout}')])

    def test_a_template_reads_the_row_of_the_part_and_no_other(self):
        sheet = self.sheet
        facts,bad = sheet.tables('X12S-1W')
        assert not bad
        assert facts['vout_V']['typ']==12 and facts['iout_max_A']['max']==.084 and facts['cout_max_uF']['max']==560
        assert facts['efficiency_full_load_pct']['min']==79 and facts['efficiency_full_load_pct']['typ']==83
        assert facts['iout_max_A']['cond'].endswith(': max 84 mA')

    def test_a_thousands_separator_is_read(self):
        sheet = self.sheet
        assert sheet.tables('X05S-1W')[0]['cout_max_uF']['max']==2400

    def test_a_condition_of_a_field_that_the_template_lacks_is_refused(self):
        sheet = self.sheet
        page,place,line = sheet.spec['table'][0]
        sheet.spec = dict(table=[(page,place,line,{'cout':'cold start'})])
        assert sheet.tables('X12S-1W')[0]['cout_max_uF']['cond'].startswith('cold start') and not sheet.tables('X12S-1W')[1]
        sheet.spec = dict(table=[(page,place,line,{'cout_max_uF':'cold start'})])
        assert sheet.tables('X12S-1W')[1]

    def test_a_part_without_a_row_is_refused(self):
        sheet = self.sheet
        assert sheet.tables('X24S-1W')[1]

    def test_a_row_needs_its_number_in_the_text_and_the_text_on_the_page(self):
        sheet = self.sheet
        good = 'ripple_mV | 1 | /30/75 | 1 | Output | peak to peak | Ripple & Noise ... 30 75 mVp-p'
        facts,bad = sheet.rows(good)
        assert not bad and facts['ripple_mV']=={'typ':30,'max':75,'cond':'peak to peak','src':'ds','loc':'p. 1, Output'}
        assert sheet.rows(good.replace('/30/75','/30/7'))[1]
        assert sheet.rows(good.replace('Ripple','Jitter'))[1]

    def test_a_number_goes_into_the_column_it_is_printed_in(self):
        sheet = self.sheet
        row = 'quiescent_uA | 1 | {} | 1e3 | Input | no load | Supply current no load 12 mA'
        assert not sheet.rows(row.format('//12'))[1]
        assert 'names no column' in sheet.rows(row.format('12'))[1][0]
        assert 'the page names max' in sheet.rows(row.format('/12/'))[1][0]
        assert not sheet.rows(row.format('/12!/'))[1]

    def test_a_number_under_no_heading_says_so(self):
        sheet = self.sheet
        row = 'inrush_A | 1 | {} | 1 | Input | cold start | Start-up current 9 A peak'
        assert 'the page names no column' in sheet.rows(row.format('/9/'))[1][0]
        facts,bad = sheet.rows(row.format('/9?/'))
        assert facts['inrush_A']['cond'].endswith(g.OPEN)

    def test_a_template_names_the_column_of_typical_or_maximum_values(self):
        sheet = self.sheet
        page,place,line = sheet.spec['table'][0]
        sheet.spec = dict(table=[(page,place,line.replace('{eff.typ}','{eff}'))])
        assert '{eff} names no column' in sheet.tables('X12S-1W')[1]
        sheet.spec = dict(table=[(page,place,line.replace('{eff.typ}','{eff.open}'))])
        assert sheet.tables('X12S-1W')[0]['efficiency_full_load_pct']['cond'].endswith(g.OPEN)

    def test_a_pattern_stops_at_the_end_of_the_part_number(self):
        sheet = self.sheet
        sheet.spec = {}
        takes = re.compile(sheet.pattern('TEN 5-2411')).match
        assert takes('TEN 5-2411') and takes('TEN5-2411') and takes('TEN 5-2411-ND')
        assert not any(map(takes,('TEN 5-2411WI','TEN 5-24110','TEN 5-2411-HI','TEN 5-2411/X')))

    def test_a_computed_value_names_its_formula_and_needs_every_constant_in_the_text(self):
        sheet = self.sheet
        row = 'supply_A | 1 | =82*30//=20*78+50%*30 | 1e-3 | Output | by formula | 78/82 ... 20 MHz -- 30 {} | range over designs'
        facts,bad = sheet.rows(row.format('75 mVp-p'))
        assert [b for b in bad if '50 is not in' in b] and len(bad)==1
        f = facts['supply_A']
        assert f['min']==2.46 and f['max']==1.575 and f['method']=='computed' and 'max = 20 x 78 + 50% x 30' in f['cond']
        with self.assertRaises(ValueError):
            g.computed('2**9')

    def test_a_value_read_from_a_figure_carries_its_reading_error(self):
        sheet = self.sheet
        f = sheet.rows('supply_A | 1,1 | //~1.72+-0.02 | 1 | Figure 2 | read | Selection Guide')[0]['supply_A']
        assert f['max']==1.72 and f['method']=='digitized' and f['uncertainty'].endswith('+-0.02') and f['loc']=='p. 1, 1, Figure 2'

    def test_a_number_is_not_found_inside_another(self):
        assert g.prints('4.75-34 3.3 500','4.75') and g.prints("1'000 uF",'1000')
        assert not g.prints('4.75-34 3.3 500','75') and not g.prints('2500','500') and not g.prints('3.35','3.3')

    def test_every_sheet_names_its_missing_facts(self):
        import module_sheets
        import module_sheets_more  # noqa: F401
        for name,s in module_sheets.SHEETS.items():
            assert s['maker'] and s['series'] and s['parts'],name
            assert all(len(d)>=2 and d[1] for d in s['docs']),name

    def test_every_part_kept_of_a_long_series_is_declared(self):
        import module_sheets
        from module_sheets_more import RECORDED
        for name,kept in RECORDED.items():
            parts = [m for m in module_sheets.SHEETS[name]['parts'] if g.recorded(name,m,RECORDED)]
            assert len(parts)==len(kept.split())<len(module_sheets.SHEETS[name]['parts']),name


if __name__=='__main__':
    unittest.main()
