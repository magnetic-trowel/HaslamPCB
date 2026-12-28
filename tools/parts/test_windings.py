# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The circuit of parts with several windings (haslam.parts.windings) against the records it is made from, and against ngspice when NGSPICE names one."""
import contextlib
from copy import deepcopy
import io
import json
from math import pi, sqrt
import os
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

import _haslam  # noqa: F401
from haslam.parts import library as partlib, windings

NGSPICE = which(os.environ.get('NGSPICE','ngspice'))
load = lambda kind,mpn:partlib.load(partlib.ROOT/kind/f'{mpn}.json')
PAIR = load('coupled_inductor','MSD1583-103MED')


def flyback():
    """A made-up transformer: a primary of 40 uH in two halves of 2 turns, a secondary of 1 turn, 0.4 uH leakage."""
    r = deepcopy(PAIR)
    fact = lambda v,cond='':dict(typ=v,cond=cond,src='ds',loc='p. 1')
    r['class'] = 'transformer'
    r['windings'].update(rows=[['primary_a','1','2',2],['primary_b','2','3',2],['secondary','4','5',1]],measured=['primary_a','primary_b'])
    r['params'] = dict(magnetizing_inductance_uH=fact(40.),leakage_inductance_uH=fact(.4),dcr_primary_mohm=fact(100.),dcr_secondary_mohm=fact(10.),isat_A=fact(2.))
    return r


class Windings(unittest.TestCase):
    def test_every_record_gives_a_circuit_or_says_why_not(self):
        n = 0
        for kind,main in windings.INDUCTANCE.items():
            for p in sorted((partlib.ROOT/kind).glob('*.json')):
                r = partlib.load(p)
                with self.subTest(p.stem):
                    try:
                        c = windings.circuit(r)
                    except ValueError as e:
                        self.assertTrue({main,'leakage_inductance_uH'} & partlib.gap_keys(r) or 'no resistance' in str(e),e)
                        continue
                    n += 1
                    self.assertTrue(.5<c['k']<1)
                    self.assertEqual(bool(c['assumed']),len(c['windings'])>2)
                    self.assertEqual('WARNING' in windings.spice(r),r['windings']['dots']=='not printed')
                    self.assertAlmostEqual(sqrt(sum(sqrt(a['L_uH']*b['L_uH']) for a in c['windings'] for b in c['windings']
                                                    if {a['name'],b['name']}<=set(r['windings']['measured'])))/sqrt(windings.value(r,main)),1,6)
        self.assertGreater(n,50)

    def test_turns_and_halves(self):
        c = windings.circuit(flyback())
        self.assertEqual([w['L_uH'] for w in c['windings']],[10,10,2.5])
        self.assertEqual([w['R_ohm'] for w in c['windings']],[.05,.05,.01])
        self.assertAlmostEqual(windings.saturation(flyback(),[1.5,1.5,-2])['current_A'],1.)

    def test_nothing_is_guessed(self):
        r = deepcopy(PAIR)
        for k in ('leakage_inductance_uH','coupling_ratio'):
            r['params'].pop(k)
        with self.assertRaisesRegex(ValueError,'give k'):
            windings.circuit(r)
        self.assertEqual(windings.circuit(r,.9)['k'],.9)
        with self.assertRaisesRegex(ValueError,'refused'):
            windings.circuit(PAIR,1.)
        with self.assertRaisesRegex(ValueError,'no windings'):
            windings.circuit({'mpn':'X','class':'inductor'})

    def test_an_impossible_leakage_is_refused(self):
        r = deepcopy(PAIR)
        r['params'].pop('coupling_ratio',None)
        r['params']['leakage_inductance_uH'] = dict(r['params']['leakage_inductance_uH'],typ=windings.value(r,'inductance_uH'))
        self.assertTrue(any('of which it is a part' in p for p in partlib.check(r)))
        with self.assertRaisesRegex(ValueError,'a leakage of'):
            windings.circuit(r)

    @unittest.skipUnless(NGSPICE,'needs ngspice')
    def test_every_transformer_gives_its_leakage_inductance_ratio_and_polarity_back(self):
        """The measured winding is driven, with its sections joined as measured; all others open, then shorted."""
        n = 0
        for p in sorted((partlib.ROOT/'transformer').glob('*.json')):
            r = partlib.load(p)
            try:
                c = windings.circuit(r)
            except ValueError:
                continue
            W = {w['name']:w for w in c['windings']}
            measured = r['windings']['measured']
            beside = next((g for g in r['windings'].get('parallel',[]) if measured[0] in g),[])
            others = [w for w in W.values() if w['name'] not in (*measured,*beside)]
            a,b = W[measured[0]]['start'],W[measured[-1]]['finish']
            net = windings.spice(r)
            pins = net.split('.subckt ')[1].split('\n')[0].split()
            join = [(W[x]['finish'],W[y]['start']) for x,y in zip(measured,measured[1:])]+[(W[x][e],q) for x in beside for e,q in (('start',a),('finish',b))]
            join = [f'Rj{i} p{x} p{y} 1u' for i,(x,y) in enumerate(join) if x!=y]
            shorts = [f"Rs{i} p{w['start']} p{w['finish']} 1u" for i,w in enumerate(others)]
            top = 1e3/(W[measured[0]]['L_uH']*1e-6)          # Hz: the reactance is far above the resistances and far below the 1 Gohm to ground
            got = []
            for short in ([],shorts):
                leads = ' '.join(f"v(p{w['start']},p{w['finish']})" for w in others)
                deck = [net,f"X1 {' '.join(pins[1:])} {pins[0]}",f'I1 p{b} p{a} ac 1',f'Rg p{b} 0 1u',*(f'Rl{q} {q} 0 1g' for q in pins[1:]),*join,*short,
                        '.control','set wr_singlescale','set wr_vecnames',f'ac lin 1 {top:.6g} {top:.6g}',f'wrdata out.txt v(p{a},p{b}) {leads}','.endc','.end']
                with TemporaryDirectory() as d:
                    Path(d,'t.cir').write_text('* t\n'+'\n'.join(deck)+'\n')
                    run([NGSPICE,'-b','t.cir'],cwd=d,check=True,capture_output=True)
                    got.append([float(v) for v in Path(d,'out.txt').read_text().split('\n')[1].split()])
            with self.subTest(p.stem):
                self.assertAlmostEqual(got[0][2]/(2*pi*top)*1e6/windings.value(r,windings.INDUCTANCE['transformer']),1,2)
                turns = sum(W[x]['turns'] for x in measured)
                for i,w in enumerate(others):
                    self.assertAlmostEqual(got[0][4+2*i]/got[0][2]/(c['k']*w['turns']/turns),1,2)
                if c['basis']=='from the leakage inductance':
                    self.assertAlmostEqual(got[1][2]/(2*pi*top)*1e6/windings.value(r,'leakage_inductance_uH'),1,2)
                n += 1
        self.assertGreater(n,80)

    @unittest.skipUnless(NGSPICE,'needs ngspice')
    def test_ngspice_gives_the_leakage_and_the_polarity_back(self):
        for r,short,ends in ((PAIR,'2 4','1 3'),(flyback(),'4 5','1 3')):
            main = windings.INDUCTANCE[r['class']]
            a,b = ends.split()
            s,t = short.split()
            name = 'MSD1583_103MED'
            pins = ' '.join('0' if p==b else f'n{p}' for p in sorted({p for w in r['windings']['rows'] for p in w[1:3]}))
            deck = f"* t\n{windings.spice(r)}\nX1 {pins} {name}\nI1 0 n{a} ac 1\nV1 n{t} 0 0\nRs n{s} 0 {{r}}\n.control\nset wr_singlescale\nset wr_vecnames\nac lin 1 1meg 1meg\nwrdata out.txt v(n{a}) v(n{s})\n.endc\n.end\n"
            got = []
            for load in ('1g','1n'):
                with TemporaryDirectory() as d:
                    Path(d,'t.cir').write_text(deck.replace('{r}',load))
                    run([NGSPICE,'-b','t.cir'],cwd=d,check=True,capture_output=True)
                    got.append([float(v) for v in Path(d,'out.txt').read_text().split('\n')[1].split()])
            self.assertAlmostEqual(got[0][2]/(2*pi)/windings.value(r,main),1,3)                  # open: the inductance, uH at 1 MHz
            self.assertAlmostEqual(got[1][2]/(2*pi)/r['params']['leakage_inductance_uH']['typ'],1,2)
            self.assertGreater(got[0][4],0)                                                       # the dotted end follows the driven dotted end


class Generator(unittest.TestCase):
    def test_a_record_with_two_ambiguities_comes_out_as_in_the_file(self):
        import partgen_windings as gen
        from partgen_windings_sheets import S
        cache,s = Path.home()/'haslam-parts-cache',S['srf2012a']
        if not (cache/(s['file']+'.pdf')).exists():
            self.skipTest('no data sheet in the cache')
        with contextlib.redirect_stdout(io.StringIO()):
            made = gen.record(cache,s,'SRF2012-361YA',gen.table(cache/(s['file']+'.pdf'),s)['SRF2012-361YA'])
        have = partlib.load(partlib.ROOT/'common_mode_choke'/'SRF2012-361YA.json')
        self.assertEqual(len(have['ambiguities']),2)
        self.assertEqual(json.dumps(made['ambiguities']),json.dumps(have['ambiguities']))


if __name__=='__main__':
    unittest.main()
