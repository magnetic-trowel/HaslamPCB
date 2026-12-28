# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""rasterfig on a drawn picture: the frame, the colours and the values come back."""
import math
import unittest

import numpy as np
from PIL import Image,ImageDraw,ImageFilter

import rasterfig

BOX = 40,30,640,430                                     # 1 to 1000 MHz, 0 to 100


def level(f,peak):
    return 90/math.hypot(1,2*math.log10(f/peak))


def picture():
    im = Image.new('RGB',(700,470),(255,255,255))
    d = ImageDraw.Draw(im)
    x0,y0,x1,y1 = BOX
    for q in rasterfig.log_ticks(1,1000):
        d.line([(x0+q*(x1-x0),y0),(x0+q*(x1-x0),y1)],fill=(90,90,90),width=2)
    for k in range(21):
        d.line([(x0,y0+k*(y1-y0)/20),(x1,y0+k*(y1-y0)/20)],fill=(110,110,110),width=2)
    for colour,peak in (((210,40,45),100),((55,85,165),200),((45,30,100),500)):
        d.line([(x0+q/300*(x1-x0),y1-level(1000**(q/300),peak)/100*(y1-y0)) for q in range(301)],fill=colour,width=4)
    return np.asarray(im.filter(ImageFilter.GaussianBlur(.8))).astype(float)


class Raster(unittest.TestCase):
    def test_frame(self):
        a = picture()
        box = rasterfig.grid_box(a,(30,22,655,440),rasterfig.log_ticks(1,1000),45)
        for got,want in zip(box,BOX):
            self.assertAlmostEqual(got,want,delta=1.5)
        self.assertGreater(min(rasterfig.grid_fit(a,box,rasterfig.log_ticks(1,1000),[0,.5,1])),.9)

    def test_curves(self):
        a = picture()
        colours = {0.:(210,40,45),1.:(55,85,165),2.:(45,30,100)}
        groups = rasterfig.hue_groups(colours)
        self.assertEqual(groups,[[0.],[1.,2.]])        # blue and navy cannot be told apart
        for g,peaks in zip(groups,((100,),(200,500))):
            got = []
            for _ in g:
                got.append(rasterfig.follow(a,BOX,tuple(np.mean([colours[k] for k in g],0)),[colours[k] for k in colours if k not in g],taken=got,least=22.))
            got.sort(key=lambda p:-np.interp(.5,*zip(*p)))
            for p,peak in zip(got,peaks):
                off = [abs(100*v-level(1000**f,peak)) for f,v in p]
                self.assertGreater(len(p),300)
                self.assertLess(float(np.median(off)),1.)


if __name__=='__main__':
    unittest.main()
