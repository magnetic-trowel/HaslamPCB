# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the offline LLM contract without an LLM or network."""
from io import StringIO
import json
import unittest
from study import brief,evaluate,intake,read_json


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.study = brief()
        self.request = intake(self.study)
        self.reply = self.request['reply_template']
        self.answers = self.reply['answers']

    def test_before_schematic(self):
        a = intake(dict(schema='haslam.buck-study/1',brief='Design a synchronous buck.'))
        self.assertIn('operating_point',a['user_questions'])
        self.assertIn('circuit',[q['id'] for q in a['requests']])
        self.assertNotIn('operating_point',self.request['user_questions'])

    def test_model_groups(self):
        rows = {q['id']:q for q in evaluate(self.study)['intake']['requests']}
        self.assertEqual(rows['C1.impedance']['refs'],['C1','C2'])
        self.assertEqual(rows['C6.bias']['refs'],['C6','C7'])
        self.assertIn('core_W',rows['L1.loss']['columns'])
        self.assertIn('C3.part',rows)
        self.assertNotIn('C1.part',rows)

    def test_round_trip(self):
        self.answers['environment'] = dict(kind='assumed',source='fixture',revision='1',
            conditions='still air',uncertainty='unknown',
            rows=[dict(min_C=-10,max_C=45,cooling_text='free air')])
        self.answers['switching'] = dict(kind='unknown',reason='No public characterization')
        self.answers['C1.impedance'] = dict(kind='measured',source='synthetic test',revision='1',
            conditions='13 V',uncertainty='unknown',
            rows=[dict(Hz=500000,bias_V=13,temperature_C=25,real_ohm=.002,
                       imag_ohm=-.03,plane_text='terminal')])
        r = evaluate(self.study,json.loads(json.dumps(self.reply)))
        a = r['intake']
        self.assertEqual(a['awaiting_review'],['C1.impedance'])
        self.assertIn('environment',a['user_questions'])
        self.assertIn('switching',[q['id'] for q in a['requests']])
        self.assertEqual(a['reply_template'],self.reply)
        self.assertFalse(a['solver_inputs_applied'])
        self.assertEqual(r['nominal'],evaluate(self.study)['nominal'])
        self.study['intake']['proposals']['C1'] = 'changed'
        with self.assertRaises(ValueError):
            intake(self.study,self.reply)

    def test_rejections(self):
        with self.assertRaises(ValueError):
            read_json(StringIO('{"a":1,"a":2}'))
        self.answers['typo'] = {}
        with self.assertRaises(ValueError):
            intake(self.study,self.reply)
        self.answers.clear()
        for value in (True,float('nan'),-1.,'20'):
            self.answers['environment'] = dict(kind='user',source='test',revision='1',
                conditions='indoor',uncertainty='unknown',
                rows=[dict(min_C=0,max_C=value,cooling_text='fan')])
            with self.assertRaises(ValueError):
                intake(self.study,self.reply)
        self.answers['environment']['rows'][0] = dict(low=0,high=20)
        with self.assertRaises(ValueError):
            intake(self.study,self.reply)
        self.answers['environment'] = dict(kind='vendor',source='test',revision='1',
            conditions='indoor',uncertainty='unknown',
            rows=[dict(min_C=0,max_C=40,cooling_text='air')])
        with self.assertRaises(ValueError):
            intake(self.study,self.reply)
