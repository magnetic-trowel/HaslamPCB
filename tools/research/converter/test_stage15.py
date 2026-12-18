# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Topology, evidence, admission and switched interval regression checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from kit13 import create,control,library,save
from validate13 import inspect_job
from catalog13 import lookup,selection
from stage15 import states,ports,synthesize,circuit,SPECS,request_spec


def prepare(folder,spec):
    lo,hi = spec['vin_V']
    phrase = spec['topology'].replace('_','-')
    quotes = dict(vin_V=f'{lo} to {hi} V',vout_nominal_V=f"{spec['vout_nominal_V']} V",
                  current_out_A=f"{spec['current_out_A']} A",topology=phrase)
    brief = f"Design a {phrase} from {quotes['vin_V']} to {quotes['vout_nominal_V']} at {quotes['current_out_A']}."
    project = create(brief,folder)
    packet = control(project['id'],library())
    refs = selection(stages=True)
    for key in refs:
        packet[key] = {k:v for k,v in refs[key].items() if k in ('tps61088','tps55340','ltc3119')}
    packet['request'].update(brief=brief,search_scope='Reference stages',assumptions=['Full load at 25 C'],
            requirements={k:dict(value=v,quote=quotes[k]) for k,v in spec.items()},
            scenarios={'full':dict(input='input',output='output',vin_V=lo,
                         vout_V=spec['vout_nominal_V'],current_A=spec['current_out_A'])})
    for k,x in packet.items():
        save(folder/(k+'.json'),x)
    return inspect_job(folder)


class Stages(TestCase):
    def test_offline_intake(self):
        with TemporaryDirectory() as d:
            for name,expected in [('boost',['tps55340','tps61088']),('crossing',['ltc3119'])]:
                report,packet = prepare(Path(d)/name,SPECS[name])
                self.assertEqual(report['eligible'],expected,report)
                self.assertEqual(request_spec(packet['request']),SPECS[name])
                self.assertFalse(report['release'])

    def test_evidence_is_not_automatic_qualification(self):
        for name in ('TPS61023','TPS630701','STSPIN240','TLV62569','AP63203','BQ24295'):
            lead = lookup(name,True)['matches']['leads/'+name]
            self.assertFalse(lead['eligible'])
            self.assertNotIn('packet',lead)
        self.assertIn('SY7208',lookup('SY7208')['unresolved'])
        self.assertNotIn('tps61088',selection()['parts'])

    def test_stage_domain(self):
        for spec in [dict(SPECS['crossing'],topology='boost'),dict(SPECS['boost'],current_out_A=6),
                     dict(SPECS['boost'],vin_V=[0,7]),dict(SPECS['crossing'],current_out_A=.01),
                     dict(SPECS['crossing'],vin_V=[12,19])]:
            with self.assertRaises(ValueError):
                synthesize(spec)
        self.assertEqual({x['kind'] for x in synthesize(dict(SPECS['boost'],topology='auto'))},
                         {'sync','diode','four'})
        self.assertEqual({x['kind'] for x in synthesize(dict(SPECS['boost'],vout_nominal_V=15))},{'diode'})

    def test_ports_and_polarity(self):
        for spec in SPECS.values():
            for m in synthesize(spec):
                p = circuit(m)
                def net(k):
                    name,pin = k.split('.')
                    return p[name]['pins'][pin]
                for drive in ports(m['kind']):
                    for a,b in drive:
                        self.assertEqual(net(a),net(b))
                self.assertEqual('D1' in p,m['kind']=='diode')
                self.assertEqual(p['L1']['pins']['1'],'LX' if m['kind']=='four' else 'VIN')

    def test_charge_and_volt_second_signs(self):
        for mode,q in [('buck',.75),('boost',.625),('crossing',-.04),('crossing',0),('crossing',.04)]:
            seq = states('four',mode,q)
            self.assertAlmostEqual(sum(t for t,a,b in seq),1.)
            self.assertTrue(all(t>0 and a+b for t,a,b in seq))
            ratio = sum(a*t for t,a,b in seq)/sum(b*t for t,a,b in seq)
            self.assertAlmostEqual(ratio,{'boost':1/q if q else 0,'buck':q,
                                         'crossing':(.85+q)/(.85-q)}[mode])

    def test_singular_freewheel_propagation(self):
        import numpy as np
        from scipy.linalg import expm
        from switch15 import samples,NODES
        # A constant current discharge has a defective zero eigenvalue.
        F = np.zeros((4,4))
        F[2,3] = -.25
        F[0,0] = -1
        x = np.array([2.,5.,12.,1.])
        ref = [expm(F*(u+1)/2)@x for u in NODES]
        np.testing.assert_allclose(samples(F,1.,x,NODES),ref,rtol=1e-13)

    def test_stage_limits_and_shared_copper(self):
        import numpy as np
        from switch15 import operating
        class Thermal:
            shape = (2,1)
            transfer = np.array([[1.],[0.]])
            def solve_j(self,cells,parts):
                return cells,np.asarray(parts)
        R = np.eye(5)*.01
        R[2,3] = R[3,2] = -.003
        f = dict(R=R,L=np.eye(5)*1e-9,heat=R[None,:,:],thermal=Thermal())
        for spec in SPECS.values():
            models = synthesize(spec)
            for kind in {m['kind'] for m in models}:
                m = next(x for x in models if x['kind']==kind)
                f['contacts'] = ['U1','L1','C1','C6']+(['D1'] if kind=='diode' else [])
                for v in m['lines']:
                    row = operating(m,f,v,1.)
                    self.assertAlmostEqual(row['output_V'],m['vo'],places=9)
                    self.assertLess(abs(row['residual_W']),1e-8)
                    self.assertGreater(row['min_A'],0)
                    self.assertGreater(row['ripple_V'],0)
                    self.assertAlmostEqual(row['ripple_V'],operating(m,f,v,1.,True)['ripple_V'],places=10)
                with self.assertRaises(ValueError):
                    operating(dict(m,limit=.01),f,m['lines'][0],1.)

    def test_routing_policy_and_library_identity(self):
        from search14 import routing_options
        for w in [[],[.01],[float('nan')]]:
            with self.assertRaises(ValueError):
                routing_options(w,'auto')
        self.assertIn('leads/AP63203',lookup('AP63203WU-7')['matches'])
        self.assertIn('leads/TLV62569',lookup('tlv62569dbvr.pdf')['matches'])
