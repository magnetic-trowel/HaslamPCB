# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Entry
from unittest import TestCase
from grade_holes import hole_contract


class NPTH(TestCase):
    def setUp(self):
        self.cu=["F.Cu","In1.Cu","In2.Cu","B.Cu"]
        self.pad=Entry(kind="np_thru_hole",number="",net="",shape="circle",drill=1.,slot=None,
                       size=(1.,1.),offset=(0.,0.),outline=None,layer_shapes={},layers=list(self.cu),
                       uuid="retained",lx=0.,ly=1.)
        self.board=Entry(stackup=Entry(copper=self.cu),footprints=[Entry(ref="H",pads=[self.pad])])

    def witness(self):
        def contact(b):
            return {"parts":b.footprints[0].pads[0].layers}
        return hole_contract(self.board,contact)

    def test_inert_drill_serialization(self):
        p,h=self.witness()
        self.assertEqual(p,["F.Cu","B.Cu"])
        self.assertEqual(h,[("H","retained",1.,0.,1.)])
        self.assertEqual(self.pad.layers,self.cu)
        self.pad.layers=["F.Cu","B.Cu"]
        self.assertEqual(self.witness(),(p,h))

    def test_never_relax_pads_or_other_layers(self):
        for name,value in (("kind","thru_hole"),("number","1"),("net","GND"),("size",(1.1,1.1)),
                           ("shape","oval"),("slot",(1.,1.1)),("offset",(.1,.1)),("outline",True),
                           ("layer_shapes",{"F.Cu":"circle"}),("layers",self.cu+["F.Mask"]),
                           ("layers",self.cu[1:]),("layers",self.cu[::2])):
            with self.subTest(name=name,value=value):
                saved=getattr(self.pad,name)
                setattr(self.pad,name,value)
                self.assertEqual(self.witness(),(self.pad.layers,[]))
                setattr(self.pad,name,saved)
