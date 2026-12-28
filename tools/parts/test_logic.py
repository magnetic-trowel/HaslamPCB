# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The declared rows of the logic records: every record comes from an entry and holds its numbers, and similar type numbers stay apart."""
import json
import unittest
from unittest import mock

import partgen_logic as gen
import partgen_logic_series
from haslam.excite.beliefs import match_of

ENTRIES = gen.entries(partgen_logic_series.SHEETS)


NAMES = [
    ('SN74HC04DR','SN74HC04'),('SN74HCT04N','SN74HCT04'),('SN74HCU04','SN74HCU04'),('CD74HC4050PWR','CD74HC4050'),('SN74HC4066D','SN74HC4066'),
    ('SN74LVC1G17DCKR','SN74LVC1G17'),('SN74LVC1G175DBVR','SN74LVC1G175'),('SN74AHCT1G125DBVR','SN74AHCT1G125'),('SN74HC595BPWR','SN74HC595B'),
    ('PCA9554APW','PCA9554'),('PCA9555APW','PCA9555A'),('TCA9534APWR','TCA9534A'),('PCAL6416AHF,128','PCAL6416A'),('74HC4049',None),('74HC404',None),
    ('74LVC1G125DBVRE4','SN74LVC1G125'),('74LVC1G125GW,125','74LVC1G125'),('74LVC1G125','74LVC1G125'),('74LVC2G125DCTRE4','SN74LVC2G125'),('74LVC2G125DP','74LVC2G125'),
    ('74ALVC164245DGGRE4','SN74ALVC164245'),('74ALVC164245DGG:11','74ALVC164245'),('74HC595PWR','SN74HC595'),('74HC595PW,118','74HC595'),('74HC595D','74HC595'),
    ('74LVC07APWR','SN74LVC07A'),('74LVC07ADRG4','SN74LVC07A'),('74LVC07APW','74LVC07A'),('74LVC245ABQ','74LVC245A'),('74HC4051M96','CD74HC4051'),('74HC04DT','SN74HC04'),('74HC4051PWR','CD74HC4051'),('74HC4051PW','74HC4051'),
    ('NLV74HC4051ADR2G','MC74HC4051A'),('NLV74HC4053ADTR2G','MC74HC4053A'),('NLV74LCX245DTR2G','MC74LCX245'),('NLVSX4373DR2G','NLSX4373')]


def rows_of(rows):
    """The proposal for a sheet of these table rows: (title, text, {column head: number}) or with several groups [{...}]."""
    made = []
    for i,(title,t,groups) in enumerate(rows):
        made.append(dict(page=1,y=100*i,title=title,text=t,whole=t+' '+' '.join(v for g in groups for k,v in g.items() if k!='head'),groups=[dict(dict(head=''),**g) for g in groups]))
    with mock.patch.object(gen,'text',lambda *a:'Texas Instruments'),mock.patch.object(gen,'page_count',lambda pdf:1),mock.patch.object(gen.coltable,'rows',lambda *a:made):
        return {o[0]:(o[2],o[4]) for o in gen.propose('SN74LVC1G00.pdf')}


class Logic(unittest.TestCase):
    def test_the_record_holds_the_declared_numbers(self):
        for mpn,e in ENTRIES.items():
            with self.subTest(mpn):
                rec = json.loads(gen.path_of(mpn).read_text())
                self.assertEqual((rec['mpn'],rec['match'],rec['manufacturer']),(mpn,e['match'],e['maker']))
                self.assertTrue(match_of(rec['match'],mpn))
                self.assertEqual(list(rec['params']),[r[0] for r in e['rows']])
                for name,page,values,factor,*_ in e['rows']:
                    for k,v in zip(gen.KINDS,values.split('/')):
                        if v:
                            want = abs(float(v))*float(factor or 1)
                            self.assertAlmostEqual(rec['params'][name][k],want,delta=1e-6*want)
                    self.assertTrue(rec['params'][name]['loc'].startswith(f'p. {page}'))

    def test_a_type_number_gets_its_own_record(self):
        for text,mpn in NAMES:
            with self.subTest(text):
                hits = [(-len(m.group(0)),gen.path_of(n).name,n) for n,e in ENTRIES.items() if (m := match_of(e['match'],text))]        # the longest match, then the first file
                self.assertEqual(min(hits)[2] if hits else None,mpn)

    def test_a_proposal_refuses_what_the_sheet_leaves_open(self):
        head = lambda v,**g:dict(g,head=v)
        # the edge rate at a supply is no supply range
        self.assertNotIn('supply_V',rows_of([('recommended','VCC(A) = 2.7 V to 3.0 V ns/V',[dict(min='0',max='20')])]))
        # columns by supply without the wanted one
        self.assertNotIn('propagation_delay_ns',rows_of([('switching','tpd A to Y 50 pF',[head('VCC = 2.7 V',min='1',max='7.3')])]))
        # the clock path before the reset, whatever their order; no path named, no value
        both = [('switching','tpd CLR to Q VCC = 3.3 V 50 pF',[dict(max='9')]),('switching','tpd CLK to Q VCC = 3.3 V 50 pF',[dict(max='7')])]
        got = rows_of(both)['propagation_delay_ns']
        self.assertEqual(got[0].strip('/'),'7')
        self.assertIn('CLK to Q',got[1])
        self.assertNotIn('propagation_delay_ns',rows_of([(a,'tpd VCC = 3.3 V 50 pF',g) for a,_,g in both]))
        # two supplies: the sum, or each by its name
        a,b,s = [('electrical',f'{n} IO = 0',[dict(max=v)]) for n,v in (('ICCA','5'),('ICCB','6'),('ICCA + ICCB','10'))]
        self.assertEqual(rows_of([a,b,s])['quiescent_uA'][0],'//10')
        got = rows_of([b,a])
        self.assertEqual((got['quiescent_uA'][0],got['quiescent_b_uA'][0]),('//5','//6'))


if __name__=='__main__':
    unittest.main()
