# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Contract, mutation and adversarial checks without simulator dependencies."""
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from audit13 import mixed
from kit13 import CONTROL,control,create,digest,header,library,read,save,template
from registry import FIELDS,ROLES,FEATURES,INPUTS,applicable
from validate13 import Check,evaluate,inspect_job
from replay13 import Inputs


class Contract(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = header(CONTROL,{})
        cls.good = control(digest(cls.project),library())

    def check(self,data):
        return evaluate(self.project,data)

    def test_mixed_and_repeat(self):
        data = mixed(digest(self.project))
        report = self.check(data)
        self.assertEqual(report,self.check(deepcopy(data)))
        self.assertEqual(report['eligible'],['discrete','integrated'])
        self.assertGreater(len(report['gaps']),50)
        self.assertFalse(report['release'])
        for k in ('integrated','discrete'):
            row = deepcopy(data)
            row['parts'][k]['library_digest'] = '0'*64
            self.assertEqual(self.check(row)['status'],'invalid')

    def test_complete_field_union(self):
        covered = set()
        for role in ROLES+['application']+FEATURES:
            roles = [role] if role not in ROLES else ['*',role]
            facts = {k:dict(state='not_applicable',reason='schema test') for k in applicable(roles)}
            for k in facts:
                c = Check()
                c.facts('test','subject',dict(facts={f:v for f,v in facts.items() if f!=k}),roles)
                self.assertEqual([i['path'] for i in c.issues],['test.facts.'+k])
                covered.add(k)
        self.assertEqual(covered,set(FIELDS))

    def test_closed_boundary(self):
        for scope,keys in INPUTS.items():
            with self.assertRaises(KeyError):
                Inputs().take(scope,dict(undeclared=1),'undeclared')
            for field in keys:
                with self.assertRaises(KeyError):
                    Inputs().take(scope,{},field)

    def test_new_architectures(self):
        for family,feature in [('buck_boost','crossing'),('flyback','isolated'),('extension','extension')]:
            data = deepcopy(self.good)
            x = data['applications']['trial'] = dict(controller='discrete',family=family,
                                                     companions=[],features=[],facts={})
            paths = {i['path'] for i in self.check(data)['issues']}
            self.assertIn('applications.trial.features',paths)
            for k in applicable([feature]):
                self.assertIn('applications.trial.facts.'+k,paths)
            x['family'] = 'invented'
            self.assertIn('applications.trial.family',{i['path'] for i in self.check(data)['issues']})

    def test_crossing_request(self):
        s = '8–16 V in to 12 V out at 2 A'
        project = header(s,{})
        data = control(digest(project),library())
        data['request'].update(brief=s,requirements={k:dict(quote=s,value=v) for k,v in
             dict(vin_V=[8,16],vout_nominal_V=12,current_out_A=2).items()},
             scenarios={str(v):dict(input='input',output='output',vin_V=v,vout_V=12,current_A=2)
                        for v in (8,12,16)})
        r = evaluate(project,data)
        self.assertEqual(r['status'],'blocked')
        self.assertFalse(r['eligible'])

    def test_all_conflicts(self):
        data = deepcopy(self.good)
        r = data['request']
        r['requirements']['vin_V']['value'].reverse()
        r['requirements']['power_out_W']['unit'] = 'mW'
        r['requirements']['controller'] = dict(value='MISSING',quote='not in brief')
        r['ports']['output']['polarity'] = 'negative'
        r['scenarios']['11']['current_A'] = 40
        data['parts']['integrated']['approved'] = True
        report = self.check(data)
        self.assertTrue(any('polarity' in i['reason'] for i in report['issues']))
        self.assertGreaterEqual(len(report['issues']),7)
        self.assertFalse(report['eligible'])

    def test_limits_and_mandate(self):
        data = deepcopy(self.good)
        data['request']['requirements']['controller'] = dict(value='TPS62933DRLR',quote='converter')
        self.assertEqual(self.check(data)['status'],'invalid')
        project = header(CONTROL+' Must use TPS62933DRLR.',{})
        data['request'].update(brief=project['brief'],id=digest(project))
        data['request']['requirements']['controller']['quote'] = 'TPS62933DRLR'
        self.assertEqual(evaluate(project,data)['eligible'],['integrated'])
        data['request']['requirements']['other'] = dict(value='EMI',quote='converter')
        self.assertEqual(evaluate(project,data)['status'],'blocked')

    def test_publication(self):
        data = mixed(digest(self.project))
        data['sources']['DS'] = dict(publisher='Fixture',document='TEST',revision='1',
            retrieved='2026-01-01',url='https://example.invalid/test')
        fact = dict(state='published',source='DS',grade='typical',conditions='25 C',locator='p. 8')
        f = data['parts']['trial']['facts']
        for field in ['vin_min','rds']:
            del data['gaps']['missing_'+field]
        f['vin_min'] = dict(fact,unit='V',value=3)
        f['rds'] = dict(fact,columns=FIELDS['rds']['columns'],rows=[[25,5,1,.01]],
                        method='test',uncertainty='unknown')
        self.assertFalse(self.check(data)['issues'])
        f['rds']['rows'][0].pop()
        f['vin_min'].update(unit='mV',source='bad',grade='approved')
        self.assertGreaterEqual(len(self.check(data)['issues']),4)

    def test_bundle(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/'job'
            info = create(CONTROL,folder)
            self.assertEqual(info['fields'],len(FIELDS))
            self.assertEqual(inspect_job(folder)[0]['status'],'invalid')
            packet = control(info['id'],library())
            save(folder/'combined.json',packet)
            for key,v in packet.items():
                save(folder/(key+'.json'),v)
            a,_ = inspect_job(folder)
            b,_ = inspect_job(folder,folder/'combined.json')
            self.assertEqual(a,b)
            self.assertEqual(a['status'],'research_ready')
            (folder/'gaps.json').write_text('{"X":1,"X":2}')
            (folder/'sources.json').write_text('{"X":NaN}')
            save(folder/'manifest.json',{})
            save(folder/'library.json',{})
            self.assertGreaterEqual(len(inspect_job(folder)[0]['issues']),4)
            with self.assertRaises(FileExistsError):
                create(CONTROL,folder)
