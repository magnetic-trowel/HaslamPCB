# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Analytical and small-geometry checks for the M19k experiments."""
from types import SimpleNamespace as NS
import numpy as np
import shapely as sh
from audit19k import integrate,evaluate
from haslam.stage.orient import place
from trial19k import choose


def test_rectangular_sheet_unit_current_moment():
    tracks=[NS(net='V',layer='F.Cu',mid=None,width=1.,start=(1.,1.),end=(9.,1.))]
    pads=[(name,sh.box(x-.5,.5,x+.5,1.5),['F.Cu']) for name,x in [('a',1.),('b',9.)]]
    for sign in [-1,1]:
        data=evaluate('V',tracks,[],pads,{},dict(a=sign,b=-sign),
                      {'F.Cu':.035},1.6,{'F.Cu':.001},pitch=.35,electrical_only=True,
                      loss_map='vectors')
        layer,xy,amps=data['vectors'][0]
        np.testing.assert_allclose(amps.sum(axis=0),[7*sign,0],atol=1e-9)
        amps[:]=0  # detached cache result


def test_mutual_units_reciprocity_and_direction():
    a=np.array([[0.,0.,.3,2.,0.]])
    b=np.array([[0.,1.,.4,3.,0.]])
    expected=.6*(1/np.sqrt(1.05)-1/np.sqrt(1.53))
    np.testing.assert_allclose([integrate(a,b),integrate(b,a)],expected)
    b[0,3]=-3.
    np.testing.assert_allclose(integrate(a,b),-expected)


def test_pose_preserves_local_geometry():
    src='\t(footprint "N"\n\t\t(at 1 2)\n\t\t(property "Reference" "R1")\n\t\t(pad "1" smd rect (at 2 0 90))\n\t)'
    rotated=place(src,{'R1':(2,3,22.5)})
    assert '(at 2.000000 3.000000 22.5)' in rotated
    assert '(at 2 0 112.5)' in rotated
    assert place(src,{})==src


def test_rank_retains_nondominated_tradeoff():
    assert choose([[1.,2.,1.,.1],[2.,3.,4.,.2]])==0
    assert choose([[3.,3.,3.,.3],[2.,1.,2.,.2],[1.,4.,1.,.1]])!=0
