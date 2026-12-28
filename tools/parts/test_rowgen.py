# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How rowgen.py looks a number up in the text of a sheet."""
import contextlib
import io
import re
import unittest
from unittest import mock

import rowgen
from rowgen import as_printed,curve,listed,number,pieces


class Numbers(unittest.TestCase):
    def test_commas(self):
        for value,printed,found in (('1.23','1.23 V',True),('1.23','1,23 V',True),('1.234','1.234',True),('1.234','1,234 pF',False),('0.125','0,125',True),('-1.5','−1,5',True),
                                    ('1234','1234 pF',True),('1234','1,234 pF',True),('12345','12,345',True),('1,500','1,500',True),('1234','12345',False),('1.23','11.23',False),
                                    ('1.23','1.234',False),('123','1.123',False),('5','5.0',True),('5','5.01',False),('1.2','1,200',False),('1.2','1,20',True),('1.2','1.200',True),('0.12','0,120',True),('8','.....8 V',True),('0.4-0.5','0.4-0.5',True),('0.4-0.5','0.4-0.55',False)):
            with self.subTest(value,printed=printed):
                self.assertEqual(bool(re.search(number(value),printed)),found)

    def test_a_value_keeps_its_own_point(self):
        for value,printed,want in (('1.2','1,20 V','1.20'),('12','12.0 V','12.0'),('-3','−3.00','-3.00'),('1234','1,234 pF','1234'),('1.2','1,200 pF','1.2'),('10','10 V','10'),('0.8','0.8 V','0.8')):
            with self.subTest(value,printed=printed):
                self.assertEqual(as_printed(printed,value),want)


def frame(*lines):
    return dict(x='linear',y='linear',limits=(0,100,0,100),traces=[dict(points=list(p)) for p in lines])


class Pieces(unittest.TestCase):
    def test_a_hole_is_refused(self):
        g = frame
        a,b,c = [(0,80),(20,60)],[(20,60),(60,20)],[(60,20),(100,10)]
        self.assertEqual(pieces(g(a,b,c),[(10,70),(40,40),(80,15)],'k'),[[(0,80),(20,60),(60,20),(100,10)]])
        with self.assertRaisesRegex(ValueError,'no piece named between 20 and 60'):
            pieces(g(a,b,c),[(10,70),(80,15)],'k')
        for top in 100,105,99.5:                                                # out over the top and back; the drawing may stop a hair below it
            self.assertEqual([len(run) for run in pieces(g([(0,50),(20,top)],[(60,top),(100,40)]),[(0,50),(100,40)],'k')],[2,2])

    def test_a_line_along_an_edge_has_not_left_the_frame(self):
        for y in 99.1,.9:
            with self.assertRaisesRegex(ValueError,'no piece named between 20 and 80'):
                pieces(frame([(0,y),(20,y)],[(80,y),(100,y)]),[(10,y),(90,y)],'k')
        with self.assertRaisesRegex(ValueError,'no piece named'):                # out over the top, back over the bottom
            pieces(frame([(0,50),(20,100)],[(60,0),(100,40)]),[(10,75),(80,20)],'k')

    def test_a_next_piece_that_starts_to_the_left(self):
        with self.assertRaisesRegex(ValueError,'no piece named'):
            pieces(frame([(0,80),(40,60)],[(39,10),(100,5)]),[(20,70),(70,7.5)],'k')
        points, = pieces(frame([(0,80),(40,60)],[(36,62),(100,30)]),[(20,70),(70,45)],'k')                        # the pieces overlap
        self.assertEqual([points[0],points[-1]],[(0,80),(100,30)])
        with self.assertRaisesRegex(ValueError,'ends left of'):
            pieces(frame([(0,80),(40,60)],[(10,73),(30,63)]),[(5,77.5),(30,63)],'k')

    def test_what_is_covered_is_said(self):
        for at,says in (([(10,70),(40,40)],'x 0 to 60 of a frame 0 to 100; A DRAWN PIECE GOES ON right to 100'),([(40,40),(80,15)],'x 20 to 100 of a frame 0 to 100; A DRAWN PIECE GOES ON left to 0'),
                        ([(10,70),(40,40),(80,15)],'x 0 to 100 of a frame 0 to 100\n')):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                rowgen.SAID.clear()
                pieces(frame([(0,80),(20,60)],[(20,60),(60,20)],[(60,20),(100,10)]),at,'k')
            self.assertIn(says,out.getvalue())

    def test_a_straight_stroke_on_a_log_axis(self):
        g = dict(x='log',y='log',limits=(1,1000,1,1000),traces=[dict(points=[(1,1000),(1000,1)])])
        points, = pieces(g,[(10,100)],'k')
        self.assertGreater(len(points),20)
        for x,y in points:
            self.assertAlmostEqual(x*y,1000,delta=1)


class Curves(unittest.TestCase):
    def test_product_page_value_belongs_to_its_parameter(self):
        page = '{"name":"Frequency Stability","value":"±20ppm"} other part {"name":"Tolerance","value":"±10ppm"} <td>±80ppm</td>'
        listed(page,'k','Frequency Stability','±20ppm')
        for name,words in (('Frequency Stability','±10ppm'),('Frequency Stability','±80ppm'),('ESR','±20ppm')):
            with self.subTest(name,words=words),self.assertRaises(ValueError):
                listed(page,'k',name,words)

    def test_ink_keeps_lines_that_cross_apart(self):
        line = lambda colour,slope,start:dict(colour=colour,width=1.,points=[(x/20,start+slope*x/20) for x in range(21)])
        fig = lambda *_,**k:[dict(title='',frame=(0,0,100,100),limits=(0,1,0,1),x='linear',y='linear',legend=[],traces=[line('rgb(100%,0%,0%)',.8,.1),line('rgb(0%,69%,31%)',-.8,.9)])]
        with mock.patch('rowgen.figvec.figures',fig):
            for ink,first,last in (('rgb(100%',.1,.9),('rgb(0%',.9,.1)):
                pts = curve('',(1,0,None,'k','x','y',1,1,'','',dict(ink=ink)))
                pts = (pts[1] if isinstance(pts,tuple) else pts)['points']
                with self.subTest(ink):
                    self.assertEqual((round(pts[0][1],3),round(pts[-1][1],3)),(first,last))


if __name__=='__main__':
    unittest.main()
