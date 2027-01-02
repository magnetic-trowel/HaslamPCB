# SPDX-License-Identifier: GPL-3.0-or-later
from joint14 import classify


def entry(x,y):
    return dict(loss={"contact":(x,x+0.5)},coupling={"panel":(y,y+0.5)})


def test_need_the_same_design():
    axes=["loss","coupling"]
    a,b=dict(a=entry(1,7),b=entry(8,1)),dict(c=entry(3,5))
    assert classify(a,b,axes)==("left separate copies",set())
    assert classify(b,a,axes)==("right separate copies",set())
    a["d"]=entry(1,2)
    assert classify(a,b,axes)==("left",{"d"})
    assert classify(a,a,axes)==("same",set())


def test_shared_geometry_and_holds():
    m=["loss","coupling"]
    a,b=dict(k=entry(1,8)),dict(n=entry(3,3))
    assert classify(a,b,m)==("crossed",set())
    assert classify({},b,m)==("no pair",set())
    b.update(a)
    assert classify(a,b,m)==("unresolved",set())
    b["z"]=dict(loss={"contact":(1,2)})
    assert classify(a,b,m)==("missing",set())
