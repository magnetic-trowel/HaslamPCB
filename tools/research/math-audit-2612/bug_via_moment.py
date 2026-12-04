# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""reduce.Reduced._element_moments: a via branch runs from its first landing (the top layer, as haslam.em.kicad lists
them) to the next one down, so positive current flows -z; the moment uses +dz. A vertical loop's dipole moment is wrong."""
import numpy as np
from haslam.em import solve as S, reduce as RD
from haslam.em.mesh import Layer, Mesh, Network
def build(order):
    m=Mesh.over(0,0,10,2,0.25,[Layer("T",1.535,0.035,1),Layer("B",0,0.035,1)])   # index 0 = top, as kicad.layers_of
    m.rect(0,"A",1,0.5,4.75,1.5); m.rect(0,"A",5.25,0.5,9,1.5); m.rect(1,"A",1,0.5,9,1.5)
    m.via(1.625,1.125,order,"A",drill=0.3); m.via(8.375,1.125,order,"A",drill=0.3)
    X,Y=m.centres()
    m.terminal("p",0,mask=(X>4.5)&(X<4.75)&(m.lab[0]>=0)); m.terminal("n",0,mask=(X>5.25)&(X<5.5)&(m.lab[0]>=0))
    return m
for order in ([0,1],[1,0]):
    m=build(order)
    net=Network(m); op=S.Operator(net)
    out,info=S.potentials(m,{"p":1.0,"n":-1.0},1e3,net=net,op=op,tol=1e-9)
    I=info["I"]
    red=RD.Reduced(op,[{"p":1.0,"n":-1.0}],log=lambda s:None)
    EM=red._element_moments()
    mom=(EM.T@I).real
    nv=len(net.vseg); ov=net.off["v"]
    print("via layer order",order,"moment (A m^2)",mom, "| via part m_y",(EM[ov:ov+nv].T@I[ov:ov+nv]).real[1],"bars part m_y",(EM[:ov].T@I[:ov]).real[1])
    # independent: loop area from the geometry: current path centre lines: x from 1.625 to 8.375 (6.75 mm), z between layer centres 1.535 mm
    print("   expected |m_y| = I * area =",6.75e-3*1.535e-3)
    # origin independence: shift z origin by 1 m -> closed loop moment must not change
