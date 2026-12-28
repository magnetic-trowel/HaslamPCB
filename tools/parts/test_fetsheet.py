# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The table reader of the MOSFET sheets, the packages of fetpkg.py and the entries in tools/parts/fets."""
from unittest import TestCase,main

import _haslam  # noqa: F401
import equalfets
import fetchannel
import figcheck
import figread
import figvec
import fetpkg
import fetpkg_asia
import fettable
import outputcheck
import partgen_fetsheet

PACKAGES = {k:v for k,v in {**vars(fetpkg_asia),**vars(fetpkg)}.items() if isinstance(v,dict) and 'name' in v}


class Table(TestCase):
    def test_conditions(self):
        c = fettable.condition('VDD =15V, VGS = -10V, ID =250mA, RG =3.0Ω')
        self.assertEqual((c['VDS'],c['VGS'],c['ID'],c['RG']),(15,10,.25,3))
        self.assertTrue(fettable.condition('VDS = VGS, ID = 250uA')['same'])
        self.assertEqual(fettable.condition('TJ =125 °C')['T'],('j',125))

    def test_a_test_condition_is_no_symbol(self):
        line = [(10,0,20,8,'ID'),(21,0,24,8,'='),(25,0,40,8,'5A')]
        self.assertIsNone(fettable.symbols(line,('id_A',)))
        self.assertEqual(fettable.symbols(line[:1],('id_A',)),('id_A',10))

    def test_numbers_keep_their_printed_form(self):
        self.assertEqual(fettable.g(fettable.Printed('1,250')),'1,250')
        self.assertEqual(fettable.Printed('0.170')*1000,170)


class Packages(TestCase):
    def test_lands(self):
        for name,p in PACKAGES.items():
            with self.subTest(name):
                self.assertTrue(p.get('lands_mm') or p.get('no_lands'))
                lands = p.get('lands_mm',[])
                self.assertLessEqual({str(l[0]) for l in lands},set(p.get('pins') or [str(l[0]) for l in lands]))
                body = p.get('body_mm',[1,1,1])
                self.assertGreaterEqual(body[0],body[1])
                if not lands:
                    continue
                for i in (1,2) if p['loc'].endswith(fetpkg.END) else ():                    # centred over all; other drawings have an origin of their own
                    lo,hi = min(l[i]-l[i+2]/2 for l in lands),max(l[i]+l[i+2]/2 for l in lands)
                    self.assertAlmostEqual(lo+hi,0,2)
                first = {}
                for l in lands:
                    first.setdefault(l[0],l)
                ring = [l[1:3] for l in sorted(first.values(),key=lambda l:str(l[0])) if 'pad' not in p['pins'][str(l[0])]]
                area = sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(ring,ring[1:]+ring[:1]))
                self.assertLess(area,1e-9,'pins run counterclockwise in the top view')


class Entries(TestCase):
    def test_every_entry_names_a_package_and_a_page(self):
        for name,f in partgen_fetsheet.entries().items():
            with self.subTest(name):
                self.assertIn(f['package'],PACKAGES)
                self.assertTrue(int(f['pkg_page'])>0 and f['maker'] and f['family'] and f['revision'] and f['polarity'] in 'NP')


class Figures(TestCase):
    def test_a_chain_of_outlined_pieces_has_no_kinks(self):
        a,b,c = (0,0),(10,20),(20,30)                 # two strokes 1 pt wide, each a box of four corners
        def box(p,q):
            n = ((q[0]-p[0])**2+(q[1]-p[1])**2)**.5
            u,v = -(q[1]-p[1])/n/2,(q[0]-p[0])/n/2
            return [(p[0]+u,p[1]+v),(q[0]+u,q[1]+v),(q[0]-u,q[1]-v),(p[0]-u,p[1]-v),(p[0]+u,p[1]+v)]
        for p,q in ((a,b),(b,c)):
            line = figvec._ribbon(box(p,q),True)
            self.assertAlmostEqual(min(abs(line[0][0]-e[0])+abs(line[0][1]-e[1]) for e in (p,q)),0)
            self.assertAlmostEqual(min(abs(line[-1][0]-e[0])+abs(line[-1][1]-e[1]) for e in (p,q)),0)
            self.assertGreater(min(abs(figvec._ribbon(box(p,q))[0][0]-e[0]) for e in (p,q)),.1)       # the corners, as before
        self.assertIsNone(figvec._ribbon([(0,0),(1,0),(0,.5),(0,0)],True))       # a sliver at a joint

    def test_axis_titles(self):
        ok = figcheck.misfit
        self.assertIsNone(ok('rds_v',('gate to source voltage v gs (v)','on-resistance r ds(on)')))
        self.assertIn('x axis',ok('rds_v',('drain current i d (a)','on-resistance r ds(on)')))
        self.assertIn('y axis',ok('diode',('gate to source voltage','r ds(on) on-resistance')))
        self.assertIn('y axis',ok('rds_t',('junction temperature t j (c)','threshold voltage v th')))
        self.assertIsNone(ok('gate',('','')))
        self.assertTrue(figcheck.milliamperes('diode',('v sd volts','i s source current (ma)')))
        self.assertFalse(figcheck.milliamperes('diode',('v sd volts','i s source current (a)')))

    def test_the_flat_part_of_a_gate_charge_curve(self):
        a,b = figread.flat_part([[0,0],[.69,2.8],[2.12,2.8],[5.1,10]])
        self.assertAlmostEqual(a,.69,1)
        self.assertAlmostEqual(b,2.12,1)
        self.assertIsNone(figread.flat_part([[0,0],[2,4],[5,10]]))

    def test_a_plateau_far_above_the_threshold(self):
        P = dict(vgs_th_V=dict(max=2.6),rds_on_mohm=dict(max=500,cond='VGS 4 V, ID 0.5 A'))
        plateau = lambda v:dict(P,vgs_plateau_V=dict(typ=v,cond='VDS 24 V, ID 1.6 A',method='digitized'))
        self.assertEqual([k for k,_ in figcheck.doubts(dict(params=plateau(8.14),curves={}))],['vgs_plateau_V'])
        self.assertEqual(figcheck.doubts(dict(params=plateau(2.82),curves={})),[])

    def test_a_line_on_the_axis_is_no_current(self):
        fig = dict(limits=(0,1.2,0,12),frame=(0,0,100,100),traces=[dict(width=.8)])
        c = [(.02*k,.05) for k in range(20)]+[(.4,.07),(.5,.3),(.8,6)]
        self.assertEqual(figread.lifted(c,fig,25)[0],(.5,.3))
        self.assertEqual(figread.lifted(c[20:],fig,25),c[20:])            # a short foot is the curve

    @staticmethod
    def drawn(mpn,volts=40,**figures):
        """A record with one figure per keyword: name=(points, condition)."""
        said = 'linear x, linear y; read to 0.4% of the frame height'
        return dict(mpn=mpn,params={'vds_max_V':dict(max=volts)},curves={k:dict(points=p,cond=cond,loc=k,x='x_V',y='y_pF',method='digitized',uncertainty=said) for k,(p,cond) in figures.items()})

    def test_one_drawing_in_two_records(self):
        hyperbola,gate = [[x/2,100/(1+x/6)] for x in range(81)],[[0,0],[1,3],[3,3.1],[4,5],[8,10]]
        thinned = [p for n,p in enumerate(hyperbola) if n%3 or n in (0,80)]
        cut = [p for p in hyperbola if p[0]>=.5]                                 # read from 0.5 V up
        one = self.drawn('A',ciss_vs_vds=(hyperbola,'VGS 0 V'),gate_charge=(gate,'VDS 20 V, ID 5 A'))
        for other in (thinned,cut):
            self.assertEqual(equalfets.groups([one,self.drawn('B',ciss_vs_vds=(other,'VGS 0 V'),gate_charge=(gate,'VDS 20 V, ID 5 A'))]),{('B','ciss_vs_vds'):'A',('B','gate_charge'):'A'})
        self.assertEqual(equalfets.groups([one,self.drawn('B',60,ciss_vs_vds=(thinned,''),gate_charge=(gate,''))]),{('A','ciss_vs_vds'):'B',('A','gate_charge'):'B'})

    def test_curves_that_only_resemble_each_other(self):
        hyperbola,gate = [[x/2,100/(1+x/6)] for x in range(81)],[[0,0],[1,3],[3,3.1],[4,5],[8,10]]
        a = self.drawn('A',ciss_vs_vds=(hyperbola,'VGS 0 V'),gate_charge=(gate,'VDS 20 V, ID 5 A'))
        higher = [[x,1.05*y] for x,y in hyperbola]
        self.assertEqual(equalfets.groups([a,self.drawn('B',ciss_vs_vds=(higher,'VGS 0 V'),gate_charge=(gate,'VDS 20 V, ID 5 A'))]),{})     # another die
        self.assertEqual(equalfets.groups([a,self.drawn('B',gate_charge=(gate,'VDS 20 V, ID 5 A'))]),{})            # one figure of three corners
        more = lambda mpn,amps:self.drawn(mpn,ciss_vs_vds=(hyperbola,'VGS 0 V'),crss_vs_vds=(hyperbola,'VGS 0 V'),gate_charge=(gate,f'VDS 20 V, ID {amps} A'))
        pair = [more('A',5),more('B',7)]
        found = equalfets.groups(pair)
        self.assertEqual(found,{('B',k):'A' for k in ('ciss_vs_vds','crss_vs_vds','gate_charge')})                  # another current beside the same drawing
        said = equalfets.notes(pair,found)
        self.assertEqual(said['B','gate_charge'],'the sheet of A (for ID 5 A) prints the same drawing; at most one of these conditions belongs to it')
        self.assertIn('B (for ID 7 A)',said['A','gate_charge'])
        self.assertEqual(len(said),2)
        self.assertEqual(equalfets.OTHER.sub('','read up to 5 A; '+said['B','gate_charge']),'read up to 5 A')
        two = [self.drawn(m,ciss_vs_vds=(hyperbola,'VGS 0 V'),gate_charge=(gate,f'VDS 20 V, ID {i} A')) for m,i in (('A',5),('B',7))]
        self.assertEqual(equalfets.groups(two),{})                                                                 # which alone proves nothing

    def test_doubts(self):
        curve = lambda x,y,pts,cond='':dict(x=x,y=y,points=pts,cond=cond,method='digitized')
        rec = dict(params={'rds_on_mohm':dict(typ=10,cond='VGS 10 V, ID 5 A'),'id_A':dict(max=5),'body_diode_vf_V':dict(typ=.8,cond='IS 5 A')},curves={})
        def why(**c):
            return ' '.join(w for _,w in figcheck.doubts({**rec,'curves':c}))
        self.assertEqual(why(rds_on_vs_vgs_25C=curve('vgs_V','rds_on_mohm',[[4,20],[6,12],[10,10]]),body_diode_25C=curve('vsd_V','source_current_A',[[.6,.1],[.8,5],[1,20]])),'')
        self.assertIn('rises',why(rds_on_vs_vgs_25C=curve('vgs_V','rds_on_mohm',[[4,10],[6,12],[10,14]])))
        self.assertIn('table',why(rds_on_vs_vgs_25C=curve('vgs_V','rds_on_mohm',[[4,60],[6,50],[10,30]])))
        self.assertIn('UNANCHORED',why(rds_on_vs_vgs_25C=curve('vgs_V','rds_on_mohm',[[4,15],[6,12],[8,11]])))
        self.assertIn('rated',why(body_diode_25C=curve('vsd_V','source_current_A',[[.6,100],[.8,5000]])))
        self.assertIn('temperature',why(rds_on_vs_temperature=curve('temperature_C','rds_on_normalized_ratio',[[-50,1.2],[25,1],[150,.6]])))


class Curves(TestCase):
    def test_the_side_below_zero_volt_is_cut(self):
        rec = {'params':{},'curves':{'ciss_vs_vds':{'points':[[-4,900],[-1,800],[1,600],[10,300],[20,200]]}}}
        partgen_fetsheet.trim(rec)
        self.assertEqual(rec['curves']['ciss_vs_vds']['points'],[[0.,700],[1,600],[10,300],[20,200]])

    def test_the_way_back_to_the_axis_is_cut(self):
        rec = {'params':{},'curves':{'transfer_25C':{'points':[[1,.1],[2,5],[3,20],[3.1,.1]]}}}
        partgen_fetsheet.trim(rec,transfer=True)
        self.assertEqual(rec['curves']['transfer_25C']['points'],[[1,.1],[2,5],[3,20]])

    def test_the_hot_diode_has_the_lower_voltage(self):
        cold,hot = [[.6,.1],[.8,1],[1.,10]],[[.4,.1],[.6,1],[.9,10]]
        rec = {'params':{},'curves':{'body_diode_150C':{'points':cold},'body_diode_25C':{'points':hot}}}
        partgen_fetsheet.trim(rec)
        self.assertEqual((rec['curves']['body_diode_150C']['points'],rec['curves']['body_diode_25C']['points']),(hot,cold))

    def test_a_curve_drawn_in_steps_is_joined_at_its_vertices(self):
        steps = [[(2.1,1.05),(.9,.45)],[(1.9,.95),(4.1,.95)],[(3.9,1.),(10,8)],[(0,5),(5,5.)],[(4.9,5.),(10,6)]]      # the first one runs backwards
        for limits,sign in (((0,10,0,10),1),((0,-10,0,-10),-1)):
            g = {'limits':limits,'x':'linear','y':'linear','title':'','traces':[{'points':[(sign*x,sign*y) for x,y in p]} for p in steps]}
            a,b = [[(round(sign*x,3),round(sign*y,3)) for x,y in t['points']] for t in fetchannel.joined(g)['traces']]
            self.assertEqual(a,[(.9,.45),(2.,1.),(4.,.975),(10,8)])
            self.assertEqual(b,[(0,5),(4.95,5.),(10,6)])

    def test_output_curves_count_only_where_they_are_straight(self):
        volts = [.01*k for k in range(1,301)]
        curve = [[v,10*(v-v*v/2) if v<1 else 5.+.001*v] for v in volts]                     # 0.1 ohm at zero, past the knee at 1 V
        v,i = outputcheck.straight(curve,4.9)
        self.assertLess(i,3)
        self.assertLess(v/i,.13)
        self.assertEqual(round(outputcheck.straight(curve,.5)[1],3),.5)
        rec = lambda typ,amps:dict(params=dict(rds_on_mohm=dict(typ=typ,max=2*typ,cond=f'VGS 4.5 V, ID {amps} A, TJ 25 C')),curves=dict(output_4V5=dict(points=curve)))
        self.assertEqual([x[-1] for t in (100.,30.) for x in outputcheck.compare(rec(t,4.9))],[False,True])
        self.assertFalse(outputcheck.compare(rec(100.,.2))[0][-1])


if __name__=='__main__':
    main()
