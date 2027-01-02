# SPDX-License-Identifier: GPL-3.0-or-later
from paired21 import compare


def test_paired_order():
    x = {"a":(1,2,3,"coarse fine")}
    y = {"a":(4,5,6,"coarse fine")}
    assert compare(x,y,("a",))=="lower"
    assert compare(y,x,("a",))=="higher"
    assert compare(x,y,("a","b"))=="missing"
    assert compare(x,{"a":(4,5,6,"other")},("a",))=="missing"
    assert compare(x,{"a":(3,4,5,"coarse fine")},("a",))=="overlap"
    assert compare(dict(x,b=y["a"]),dict(y,b=x["a"]),("a","b"))=="unresolved"
