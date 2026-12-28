# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The key rules (keyrules.py) on made-up records, and the form of its table. Once the script has run on the records, `keyrules.py --check` tests these."""
import copy
from unittest import TestCase

import keyrules as kr

SHEET = 'ab'*32
KEY = SHEET[:12]


def record(kind='regulator',package=None,**params):
    """A record of one sheet; each parameter is (number name, value, cond)."""
    return dict(mpn='MADE-UP1',**{'class':kind},sources=[dict(id='ds',sha256=SHEET)],package=package or dict(name='SOIC-8',pins={'1':'IN','2':'GND'}),
                params={k:{n:v,'cond':c,'src':'ds','loc':'p. 3 table'} for k,(n,v,c) in params.items()},gaps=[])


def row(key,was,action,to='',cond='',part=''):
    return {KEY:[dict(sheet=KEY,part=part,key=key,was=was,action=action,to=to,cond=cond,page='3',words='words of the sheet')]}


class Rules(TestCase):
    def run_rules(self,r,rows=None):
        """The record after the rules; a second run must change nothing."""
        rows,found = rows or {},[]
        r = copy.deepcopy(r)
        found += [f for f in kr.from_table(r,rows)]
        for rule in kr.RULES:
            found += rule(r)
        again = copy.deepcopy(r)
        self.assertEqual([m for rule in kr.RULES for m in rule(again)],[])
        kr.from_table(again,rows)
        self.assertEqual(again,r)
        return r,found

    def same(self,r,rows=None):
        after,found = self.run_rules(r,rows)
        self.assertEqual((after,found),(r,[]))

    def test_case_top_moves_and_the_pad_value_in_cond_gets_its_key(self):
        r,_ = self.run_rules(record(theta_jc_K_W=('typ',76.9,'RthetaJC(top), DSG; RthetaJC(bot) 8.6')))
        self.assertEqual(r['params']['theta_jc_top_K_W']['typ'],76.9)
        self.assertEqual(r['params']['theta_jc_K_W']['typ'],8.6)

    def test_what_was_said_of_a_split_value_holds_for_both(self):
        r = record(theta_jc_K_W=('typ',41.2,'junction-to-case (top), KC TO-220; 0.4 C/W bottom'))
        r['ambiguities'] = [dict(kind='condition',keys=['theta_jc_K_W'],says='theta_jc_K_W: another maker gives 5.0.',used='this one')]
        a = self.run_rules(r)[0]['ambiguities'][0]
        self.assertEqual(a['keys'],['theta_jc_top_K_W','theta_jc_K_W'])
        self.assertIn('0.4',a['says'])

    def test_a_temperature_named_neither_way_stays_and_says_so(self):
        r = record(tj_max_C=('max',150.,'junction temperature; the sheet says neither operating nor absolute maximum'))
        self.same(r)
        self.assertEqual(kr.broken(r),[])

    def test_the_top_value_in_cond_does_not_move_the_pad_value(self):
        r,_ = self.run_rules(record(theta_jc_K_W=('typ',8.3,'case bottom (case top: 76.9)')))
        self.assertEqual(r['params']['theta_jc_K_W']['typ'],8.3)
        self.assertEqual(r['params']['theta_jc_top_K_W']['typ'],76.9)

    def test_junction_to_case_without_a_face_is_left_and_reported(self):
        r = record(theta_jc_K_W=('typ',30.,'junction to case'))
        self.same(r)
        self.assertEqual([b[:2] for b in kr.broken(r)],[('1','theta_jc_K_W')])
        r['package']['name'] = 'TO-252'
        self.assertEqual(kr.broken(r),[])

    def test_no_exposed_pad_is_no_pad(self):
        self.assertFalse(kr.padded(record(package=dict(name='HTSSOP-8, no exposed pad',pins={}))))

    def test_operating_limit_stays(self):
        r = record(tj_max_C=('max',125.,'operating junction temperature, maximum ratings'))
        self.same(r)
        self.assertEqual(kr.broken(r),[])

    def test_absolute_maximum_moves_and_leaves_a_gap(self):
        r,_ = self.run_rules(record(tj_max_C=('max',150.,'absolute maximum junction temperature')))
        self.assertEqual(list(r['params']),['tj_abs_max_C'])
        self.assertEqual([g['key'] for g in r['gaps']],['tj_max_C'])

    def test_bare_words_absolute_maximum_are_reported_and_the_table_decides(self):
        r = record(tj_max_C=('max',150.,'absolute maximum'))
        self.same(r)
        self.assertEqual([b[0] for b in kr.broken(r)],['2'])
        moved,_ = self.run_rules(r,row('tj_max_C','150 | absolute maximum','move','tj_abs_max_C','maximum junction temperature'))
        self.assertEqual(list(moved['params']),['tj_abs_max_C'])
        stays,_ = self.run_rules(r,row('tj_max_C','150 | absolute maximum','stay',cond='operating junction temperature'))
        self.assertEqual(kr.broken(stays),[])

    def test_a_table_row_for_another_value_or_part_does_nothing(self):
        r = record(tj_max_C=('max',150.,'junction temperature'))
        self.same(r,row('tj_max_C','125 | junction temperature','move','tj_abs_max_C'))
        self.same(r,row('tj_max_C','150 | junction temperature','move','tj_abs_max_C',part='MADE-UP2'))

    def test_another_absolute_maximum_is_not_written_over(self):
        self.same(record(tj_max_C=('max',150.,'absolute maximum junction temperature'),tj_abs_max_C=('max',165.,'short time')))

    def test_ambient_range(self):
        r,_ = self.run_rules(record(tj_max_C=('max',85.,'operating ambient temperature')))
        self.assertEqual(list(r['params']),['ambient_max_C'])

    def test_current_into_a_short(self):
        r,_ = self.run_rules(record('load_switch',current_limit_A=('typ',1.,'device enabled into a short')))
        self.assertEqual(list(r['params']),['current_short_A'])
        self.same(record('controller',current_limit_A=('typ',.6,'IPK shorted to GND')))

    def test_isolation_voltage_is_a_minimum(self):
        r,_ = self.run_rules(record('optocoupler',isolation_kV=('typ',5.,'1 min, RMS')))
        self.assertEqual(r['params']['isolation_kV']['min'],5.)

    def test_body_longer_side_first(self):
        r,_ = self.run_rules(record(package=dict(name='SOIC-8',pins={},body_mm=[3.9,4.9,1.75])))
        self.assertEqual(r['package']['body_mm'],[4.9,3.9,1.75])

    def test_pad_net(self):
        pins = {'1':'IN','2':'GND','9':'exposed pad, connect to GND'}
        r,_ = self.run_rules(record(package=dict(name='DFN-8',pins=pins)))
        self.assertEqual(r['package']['pins']['9'],'GND (exposed pad)')
        self.same(record(package=dict(name='DFN-8',pins={**pins,'9':'exposed pad, isolated from GND'})))

    def test_a_pad_without_a_net_gets_a_note(self):
        r = record(package=dict(name='DFN-8',pins={'1':'IN','9':'exposed pad'}))
        self.assertEqual([b[0] for b in kr.broken(r)],['6'])
        r,_ = self.run_rules(r,row('pins.9','exposed pad','note','The data sheet names no net for the exposed pad (pin 9).'))
        self.assertEqual((r['package']['pins']['9'],kr.broken(r)),('exposed pad',[]))

    def test_controller_rated_current_and_lower_ends(self):
        r,_ = self.run_rules(record('controller',output_current_A=('max',3.,'continuous'),vout_min_V=('typ',.8,'')))
        self.assertEqual(list(r['params']),['iout_max_A','vout_V'])
        self.assertEqual(r['params']['vout_V']['min'],.8)
        peak = record('controller',output_current_A=('max',1.2,'peak'))
        self.same(peak)
        self.assertEqual([b[0] for b in kr.broken(peak)],['7'])

    def test_transistor_rating_at_the_case(self):
        r,_ = self.run_rules(record('bjt',pd_W=('max',65.,'Tc 25 C'),pd_ambient_W=('max',2.,'TA 25 C')))
        self.assertEqual({k:p['max'] for k,p in r['params'].items()},dict(pd_case_W=65.,pd_W=2.))


class Table(TestCase):
    def test_every_row_is_well_formed(self):
        for name,rows in kr.table().items():
            self.assertRegex(name,r'^[0-9a-f]{12}$')
            for r in rows:
                with self.subTest(sheet=name,part=r['part'],key=r['key']):
                    self.assertNotIn(None,[*r,*r.values()])
                    self.assertIn(r['action'],('move','stay','value','add','split','pin','height','note','open'))
                    if r['action'] in ('move','value','add','split','pin','height','note'):
                        self.assertTrue(r['to'])
                    if r['action'] in ('stay','open','add','value'):
                        self.assertTrue(r['cond'])
                    if r['action']!='open':
                        self.assertTrue(r['words'] and (r['page'] or 'page not noted' in r['words']))

    def test_no_value_is_decided_twice(self):
        for name,rows in kr.table().items():
            for i,r in enumerate(rows):
                for s in rows[:i]:
                    twice = r['key']==s['key'] and r['was']==s['was'] and (r['part']==s['part'] or '' in (r['part'],s['part']))
                    self.assertFalse(twice,(name,r['part'],r['key']))
