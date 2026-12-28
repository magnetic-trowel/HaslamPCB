# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The subcircuits of protection.py against the records they are built from, in ngspice."""
import copy
import math
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import _haslam  # noqa: F401
import partgen_protection
from haslam.parts import library as partlib
from haslam.parts import protection,spicediode

NGSPICE = os.environ.get('NGSPICE') or shutil.which('ngspice')
RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'protection').glob('*.json'))]
CLAMPED = [r for r in RECORDS if 'vclamp_vs_ipp' in r['curves']]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


def spice(text):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/'t.cir'
        path.write_text(text)
        return subprocess.run([NGSPICE,'-b',str(path)],capture_output=True,text=True,timeout=60).stdout


def bench(record,body,control):
    text,_ = protection.subckt(record)
    ports = re.search(r'\.subckt (\S+) (.*)',text)
    ref = record['topology']['reference']
    nodes = ['0' if p=='p'+ref else p for p in ports[2].split()]
    # board joins nothing: every other pin hangs on 1 Gohm
    hang = [f'Rh{n} {n} 0 1g' for n in nodes if n!='0']
    return spice('\n'.join(['t',text,'X1 '+' '.join(nodes)+' '+ports[1],*hang,*body,'.options temp=25 tnom=25','.control',*control,'.endc','.end','']))


# Parts that the model misses by more than 3 % at the last point of the capacitance curve. RISING: the capacitance rises
# with the voltage, a junction's falls.
RISING = {'ESD102U102ELSE6327XTSA1','ESD112B102ELE6327XTMA1','ESD113-B1-02ELS','ESD114U102ELE6327XTMA1','ESD131B1W0201E6327','ESD5V3U2U03FH6327XTSA1','ESD7321MUT5G','ESD8006MUTAG','NSP8814MUTAG','TPD4E101DPWR','TPD4E6B06DPWR','WE05DRF-B','WE05DUCF-B','TPD4E02B04DQAR','TPD1E0B04DPLR','TPD1E0B04DPYR','TPD2E009DRTR','TPD2E009DBZR','TPD2EUSB30DRTR','TPD2EUSB30ADRTR','TPD4EUSB30DQAR','ESD7004MUTAG',
    'ESD204DQAR','ESD224DQAR','ESD2CANFD24DBZR','ESD321DPYR','ESD321DYAR','ESD351DPYR','ESD751DYAR','ESDS302DBVR','ESDS304DBVR','ESDS311DYFR','ESDS312DBVR','ESDS314DBVR','TSD03DYFR',
    'TPD1E1B04DPYR','TPD2E2U06QDBZRQ1','TPD2E2U06QDCKRQ1','TPD4E1B06DCKR','TPD4E1B06DRLR','ESD8351MUT5G','ESD8704MUTAG','D3V3XA4B10LP-7','SP3012-04UTG','SP3012-06UTG','ESD8451MUT5G','ESD8451N2T5G','ESD7551N2T5G','NSPM0051MUT5G',
    'ESD7381MUT5G','ESD7462N2T5G','ESD7481MUT5G','ESD7501MUT5G','ESD8004MUTAG','ESD8024MNTAG','ESD8111FCT5G','ESD8118MUTAG','ESD9101P2T5G','VBUS05L1-DD1-G-08'}


def capacitance(jobs):
    """pF of the first line of each (record, volts, ...) at 1 MHz, or at 1 kHz where the sheet measures there (varistors of some nF), all in one netlist."""
    text,known = ['t'],set()
    for k,(r,v,*_) in enumerate(jobs):
        sub = protection.subckt(r)[0]
        name,ports = re.search(r'\.subckt (\S+) (.*)',sub).groups()
        if name not in known:
            known.add(name)
            text.append(sub)
        nodes = ['0' if p=='p'+r['topology']['reference'] else f'{p}_{k}' for p in ports.split()]
        text += [f'X{k} '+' '.join(nodes)+' '+name,*(f'Rh{k}{n} {n} 0 1g' for n in nodes if n!='0'),f"V{k} p{r['topology']['lines'][0]}_{k} 0 dc {v} ac 1"]
    out = spice('\n'.join([*text,'.options temp=25 tnom=25','.control',*(c for f in ('1e6','1e3') for c in (f'ac lin 1 {f} {f}',*(f'print imag(i(v{k}))' for k in range(len(jobs))))),'.endc','.end','']))
    amps = [-float(x) for x in re.findall(r'^imag\(i\(v\d+\)\) = (\S+)',out,re.M)]
    slow = ['1 kHz' in r['params'].get('cj_pF',{}).get('cond','') for r,*_ in jobs]
    return [amps[len(jobs)*s+k]/(2*math.pi*(1e3 if s else 1e6))*1e12 for k,s in enumerate(slow)]


# Parts whose clamping curve begins below the breakdown voltage because they snap back: the model follows it from the first point above
SNAPBACK = {'ESD131B1W0201E6327':6,'ESD249B1W0201E6327XTSA1':10,'PUSB3F96X':10,'TPD2E001DRLR':10,'AOZ8846DT-05':8,'PUSB3FR4Z':14,'DT1042-04SO-7':6,'ESD8351HT1G':8,'ESD8351XV2T1G':8,'ESD8351MUT5G':8,'ESD8704MUTAG':10,'D3V3XA4B10LP-7':10,'ESD8011MUT5G':5,'ESD8451MUT5G':3,'ESD8451N2T5G':5,'ESDL1531MX4T5G':8,
    'ESD8004MUTAG':10,'ESD8006MUTAG':16,'ESD8024MNTAG':10,'ESD8111FCT5G':8,'ESD8708MUTAG':8,'ESD9101P2T5G':12}
# Parts whose curve bends down in its middle, below what a table can follow: the straight line is up to 8 % too high there, and the model says so
BENDS = {'TPD1E01B04DPYR','TPD1E01B04DPLR','TPD1E04U04DPYR','TPD1E04U04DPLR','ESDLIN1524BJ','PESD1LIN','LR1LINT1G'}
# Parts whose stand-off and leakage lie so close to the breakdown voltage that the exponential must be steeper than ngspice's relative
# tolerance follows: at some points it stops up to 5.4 % too high (0.1 % with reltol=1e-5)
TIGHT = {'DESD3V3S1BL-7B','ESD7951ST5G','NSPM2051MUT5G'}
# The capacitance curve goes on to 6 V, the table allows breakdown from 4 V, and there the model conducts
CONDUCTS = {'ESDBM3V3AH1'}
K1 = math.exp(-(1.1/2)*(1.8*2/1.1)**(1/1.8))            # IEC 61000-4-2, the normalising constants of its current waveform
K2 = math.exp(-(12/37)*(1.8*37/12)**(1/1.8))


def copies(record,drives,control):
    """What ngspice prints for one netlist with a copy of the part per drive (pin, source line with @ for its number); its node is n@.

    The other pins hang on 1 Tohm: several on one line would leak more than some parts through 1 Gohm."""
    sub = protection.subckt(record)[0]
    name,ports = re.search(r'\.subckt (\S+) (.*)',sub).groups()
    text,ref = ['t',sub],record['topology']['reference']
    for k,(pin,source) in enumerate(drives):
        nodes = ['0' if p=='p'+ref else f'n{k}' if p=='p'+pin else f'{p}_{k}' for p in ports.split()]
        text += [f'X{k} '+' '.join(nodes)+' '+name,*(f'Rh{k}{n} {n} 0 1t' for n in nodes if '_' in n),source.replace('@',str(k))]
    return spice('\n'.join([*text,'.options temp=25 tnom=25','.control',*control,'.endc','.end','']))


class Topology(unittest.TestCase):
    def test_every_line_reaches_the_reference(self):
        for r in RECORDS:
            top = r['topology']
            for line in top['lines']:
                self.assertTrue(any(line in e[1:] for e in top['elements']),r['mpn'])
            if any(e[0]=='steering' for e in top['elements']):
                self.assertIn(['avalanche',top['supply'],top['reference']],top['elements'],r['mpn'])

    def test_a_pin_without_a_name_is_refused(self):
        with self.assertRaisesRegex(ValueError,r"pins \['3', '5'\] of 5 have no name"):
            partgen_protection.lines('1 4','2',count=5)
        with self.assertRaisesRegex(ValueError,'both named'):
            partgen_protection.rails('1 4','2','5',count=5,nc='3 4')
        net = partgen_protection.rails('1 4','2 6','5 7',count=7,nc='3')
        self.assertEqual(net['pins'],{'1':'I/O 1','2':'GND','3':'not connected','4':'I/O 2','5':'VCC','6':'GND','7':'VCC'})
        self.assertEqual((net['reference'],net['supply']),('2','5'))

    def test_a_wrong_pin_is_refused(self):
        r = copy.deepcopy(RECORDS[0])
        r['topology']['elements'][0][1] = '99'
        self.assertTrue(partlib.check(r,Path(partlib.filename(r['mpn']))))

    def test_clamp_reads_the_curve_and_does_not_extrapolate(self):
        r = get('SMAJ24A-E3/61')
        self.assertAlmostEqual(protection.clamp_V(r,r['params']['ipp_A']['max']),r['params']['vclamp_V']['max'])
        with self.assertRaises(ValueError):
            protection.clamp_V(r,1000)

    def test_a_record_without_a_clamping_voltage_gives_no_subcircuit(self):
        with self.assertRaises(ValueError):
            protection.subckt(get('TPD3E001DRLR'))

    def test_assumptions_are_named(self):
        text,assumed = protection.subckt(get('ESD9B5.0ST5G'))
        self.assertTrue(assumed)
        for a in assumed:
            self.assertIn('* assumed: '+a,text)

    def test_an_unpublished_capacitance_is_named(self):
        without = [r for r in CLAMPED if 'cj_pF' not in r['params'] and 'cj_vs_vr' not in r['curves']]
        self.assertGreaterEqual(sum(r['mpn'].startswith('PTVS') for r in without),66)
        for r in CLAMPED:
            self.assertEqual(any('no capacitance: the record has none' in a for a in protection.subckt(r)[1]),r in without,r['mpn'])

    def test_forward_voltage_of_a_model_card_above_5_V(self):
        # RCLAMP0504S: five times the resistance of the card and the junction's logarithm
        card = {'d':{'is':1.53e-16,'n':1.1,'rs':.951}}
        for amps in (1,10,100):
            vt = (27+273.15)/11604.518
            self.assertAlmostEqual(spicediode.forward(card,amps,27),.951*amps+1.1*vt*math.log(amps/1.53e-16),places=3)


@unittest.skipUnless(NGSPICE,'needs ngspice (set NGSPICE)')
class Ngspice(unittest.TestCase):
    def test_clamping_voltage(self):
        for r in CLAMPED:
            pts = [q for q in r['curves']['vclamp_vs_ipp']['points'] if q[0]>=SNAPBACK.get(r['mpn'],0)]
            line = 'p'+r['topology']['lines'][-1]
            for i,v in (pts[0],pts[-1]):
                out = bench(r,[f'I1 0 {line} {i}'],['op',f'print v({line})'])
                got = float(re.search(r'v\(\w+\) = (\S+)',out)[1])
                self.assertLess(abs(got/v-1),.015,f"{r['mpn']} at {i} A: {got} V, record {v} V")

    def test_bidirectional_parts_clamp_both_ways(self):
        for r in CLAMPED:
            if r['topology']['elements'][0][0]!='bidirectional':
                continue
            i,v = r['curves'].get('vclamp_negative_vs_ipp',r['curves']['vclamp_vs_ipp'])['points'][-1]
            line = 'p'+r['topology']['lines'][0]
            got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,[f'I1 {line} 0 {i}'],['op',f'print v({line})']))[1])
            self.assertLess(abs(-got/v-1),.015,r['mpn'])

    def test_a_line_pulled_below_the_reference(self):
        for r in CLAMPED:
            c = r['curves'].get('vclamp_negative_vs_ipp')
            if not c:
                continue
            line = 'p'+r['topology']['lines'][0]
            for i,v in (c['points'][0],c['points'][-1]):
                got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,[f'I1 {line} 0 {i}'],['op',f'print v({line})']))[1])
                self.assertLess(abs(-got/v-1),.03,f"{r['mpn']} at -{i} A: {got} V, record -{v} V")

    def test_rated_forward_voltage(self):
        r = get('SMAJ24A-E3/61')
        got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,['I1 p1 0 25'],['op','print v(p1)']))[1])
        self.assertLess(abs(-got/3.5-1),.05)

    def test_test_currents_fit_the_ratings(self):
        """A milliampere read as an ampere shows against the ratings: a forward voltage above 1 A needs a forward surge
        rating of that size, a clamping current above the surge rating a shorter pulse, and a breakdown test little power."""
        for r in RECORDS:
            p = r['params']
            top = lambda k:max((v for q,v in p.get(k,{}).items() if q in ('min','typ','max')),default=0)
            if (i := top('vf_at_A')) > 1:
                self.assertLessEqual(i,2*top('ifsm_A'),f"{r['mpn']}: forward voltage at {i:g} A")
            if top('ipp_A') and not re.search('transmission|TLP|pulse of an ESD',p.get('vclamp_V',{}).get('cond','')):
                self.assertLessEqual(top('vclamp_at_A'),2*top('ipp_A'),f"{r['mpn']}: clamping voltage")
            if top('vbr_at_mA') and top('vbr_V'):
                self.assertLess(top('vbr_at_mA')*top('vbr_V')/1e3,5,f"{r['mpn']}: breakdown test power in W")

    def test_both_pins_of_a_line_are_joined(self):
        r = get('USBLC6-2SC6')
        got = float(re.search(r'v\(\w+\) = (\S+)',bench(r,['I1 0 p6 5'],['op','print v(p6)']))[1])
        self.assertLess(abs(got/17-1),.015)

    def test_leakage_and_breakdown_are_those_of_the_table(self):
        """Both ways where the part clamps both ways: at VRWM no more than the largest printed leakage; at the VBR limits, 0.1 % beyond, no more and no less than the test current.

        A voltage is applied, because ngspice ends an operating point of a driven current within 0.1 % of a volt per volt."""
        compared = 0
        for r in CLAMPED:
            top = r['topology']
            pin = protection.supply_pin(r) or top['lines'][0]
            checks = []
            for s,side in ((1,r),(-1,protection.other_way(r))) if top['elements'][0][0]=='bidirectional' else ((1,r),):
                p = side['params']
                ir = p.get('ir_uA',{})              # ESD204DQAR: none in the table
                amps = p.get('vbr_at_mA',{}).get('typ')
                checks += [(top.get('supply',pin),s*p['vrwm_V']['max'],0,ir.get('max',ir.get('typ',math.inf))*1e-6)]
                checks += [(pin,s*p['vbr_V']['min']*.999,0,amps*1e-3)] if amps and 'min' in p['vbr_V'] else []
                checks += [(pin,s*p['vbr_V']['max']*1.001,amps*1e-3,math.inf)] if amps and 'max' in p['vbr_V'] else []
            out = copies(r,[(pin,f'V@ n@ 0 {v}') for pin,v,_,_ in checks],['op',*(f'print i(v{k})' for k in range(len(checks)))])
            got = [abs(float(x)) for x in re.findall(r'^i\(v\d+\) = (\S+)',out,re.M)]
            self.assertEqual(len(got),len(checks),r['mpn'])
            for i,(_,v,low,high) in zip(got,checks):
                compared += 1
                # ngspice puts its GMIN, 1e-12 S, beside every junction; the TPD4E1B06 leaks 0.5 nA
                self.assertTrue(low<=i<=high+2e-12*abs(v),f"{r['mpn']}: {i:g} A at {v:g} V, the table allows {low:g} to {high:g} A")
        self.assertGreater(compared,2000)

    def test_every_clamping_point_of_the_parts_with_a_table(self):
        some = {r['mpn']:r for r in CLAMPED if ' V=pwl(' in protection.subckt(r)[0]}
        self.assertEqual(len(some),202)
        self.assertLess(set(SNAPBACK),set(some))
        for mpn,r in some.items():
            for sign in (1,-1) if r['topology']['elements'][0][0]=='bidirectional' else (1,):
                curve = r['curves'].get('vclamp_negative_vs_ipp') if sign<0 else None
                way = 'the other way: ' if curve else ''
                tabled = any(a.startswith(way+'breaks down at') for a in protection.subckt(r)[1])         # else a straight line that keeps to BENT
                points = [q for q in (curve or r['curves']['vclamp_vs_ipp'])['points'] if q[0]>=SNAPBACK.get(mpn,0) and q[0]>0]
                out = copies(r,[(r['topology']['lines'][0],f'I@ 0 n@ {sign*i}') for i,_ in points],['op',*(f'print v(n{k})' for k in range(len(points)))])
                got = [float(x)*sign for x in re.findall(r'^v\(n\d+\) = (\S+)',out,re.M)]
                self.assertEqual(len(got),len(points),mpn)
                for v,(i,want) in zip(got,points):
                    # the voltage of ESD321 still falls from 0.5 to 1 A, a last piece of its snapback; the table only rises
                    self.assertLess(abs(v/want-1),.02 if mpn.startswith('ESD321') else .06 if mpn in TIGHT else protection.BENT+.005 if not tabled else .015,f'{mpn} at {sign*i} A: {v} V, record {want} V')
            self.assertEqual('snaps back' in ' '.join(protection.subckt(r)[1]),mpn in SNAPBACK)

    def test_the_middle_of_a_clamping_curve_is_followed_or_its_error_stated(self):
        for r in CLAMPED:
            points = [q for q in r['curves']['vclamp_vs_ipp']['points'] if q[0]>=SNAPBACK.get(r['mpn'],0) and q[0]>0]
            if len(points)<3:
                continue
            out = copies(r,[(r['topology']['lines'][0],f'I@ 0 n@ {i}') for i,_ in points],['op',*(f'print v(n{k})' for k in range(len(points)))])
            got = [float(x) for x in re.findall(r'^v\(n\d+\) = (\S+)',out,re.M)]
            self.assertEqual(len(got),len(points),r['mpn'])
            off = max(abs(v/want-1) for v,(_,want) in zip(got,points))
            stated = any(a.startswith('clamping voltage: ') for a in protection.subckt(r)[1])
            self.assertTrue(stated or off<.032,f"{r['mpn']}: {off:.3f}")
            self.assertLess(off,.08 if r['mpn'] in BENDS else .05,r['mpn'])

    def test_surge_and_discharge_converge(self):
        """8/20 us at the rated current, and the contact discharge of IEC 61000-4-2, both polarities."""
        for r in CLAMPED:
            p,line = r['params'],r['topology']['lines'][0]
            points = r['curves']['vclamp_vs_ipp']['points']
            peak = p['ipp_A'].get('max',p['ipp_A'].get('typ')) if 'ipp_A' in p else points[-1][0]
            kv = p.get('esd_contact_kV',{})
            kv = kv.get('max',kv.get('typ',kv.get('min',8.)))
            rise = lambda tau:f'((time/{tau})**1.8/(1+(time/{tau})**1.8))'
            surge = f'{peak}*0.01243*(time*1e6)**3*exp(-time/3.911u)'
            strike = f'{kv/4}*(16.6/{K1}*{rise("1.1n")}*exp(-time/2n)+9.3/{K2}*{rise("12n")}*exp(-time/37n))'
            for wave,step,stop in ((surge,'50n',60e-6),(strike,'0.2n',300e-9)):
                out = copies(r,[(line,f'B@ 0 n@ I={s}({wave})') for s in '+-'],[f'tran {step} {stop:g}','let last=time[length(time)-1]','print last','print vecmax(v(n0))','print vecmin(v(n1))'])
                got = [float(x) for x in re.findall(r'^\S+ = (\S+)',out,re.M)]
                self.assertEqual(len(got),3,f"{r['mpn']}: {out[-400:]}")
                self.assertAlmostEqual(got[0]/stop,1,places=3,msg=r['mpn'])
                self.assertTrue(all(math.isfinite(x) for x in got),r['mpn'])
                if step=='50n' and math.isclose(peak,points[-1][0]):
                    self.assertAlmostEqual(got[1]/points[-1][1],1,delta=.02,msg=r['mpn'])

    def test_line_capacitance(self):
        """Both ends of the capacitance curve, or the table value, with ngspice's default options: each part alone and all in one netlist."""
        jobs = []
        for r in CLAMPED:
            p = r['params'].get('cj_pF')
            curve = protection.capacitance_points(r)
            if curve and 'steering' not in {e[0] for e in r['topology']['elements']}:
                jobs += [(r,*curve[0]),(r,*curve[-1])]
            elif p:
                jobs.append((r,r['params'].get('cj_at_V',{}).get('typ',0.),p.get('typ',p.get('max'))))
        self.assertGreater(len(jobs),700)
        together = capacitance(jobs)
        alone = [capacitance([j])[0] for j in jobs]
        for how,got in (('alone',alone),('together',together)):
            self.assertEqual(len(got),len(jobs))
            out = {}
            for (r,v,want),c in zip(jobs,got):
                if not abs(c/want-1)<.03:
                    out[r['mpn']] = f'{c/want-1:+.3f} at {v:g} V'
            self.assertEqual(set(out),RISING|CONDUCTS,f'{how}: {out}')
        for r in CLAMPED:           # and the subcircuit says so
            said = ' '.join(protection.subckt(r)[1])
            if r['mpn'] in RISING:
                self.assertIn('capacitance constant: ',said,r['mpn'])


if __name__=='__main__':
    unittest.main()
