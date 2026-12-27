# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A failed hold rejects a location. It cannot disqualify a whole layout."""

import shapely as sh

from haslam.stage import integrate, pose_pool
from test_stage_integrate import _variant_board, _variant


def test_retry_history_crosses_reservations_without_excluding_alternatives():
    pool = pose_pool.PosePool(None, (), {}, (), None, None, None)
    def row(path, x, watts):
        return dict(cell="c", path=path, pose=[x, 0, 0], obj={"W.stage": watts, "W.feed": 0.})
    a, b, c = row("a", 1, 1.), row("b", 1, 2.), row("a", 2, 3.)
    front = [a, b, c]
    def pick():
        return integrate.pick(front, retry_counts=pool.retry_counts(front))
    assert pick()[0] == 0
    pool.current["c"] = "before"
    pool.reject(a)
    pool.reject(a)
    pool.current["c"] = "after"
    assert not any(pool.failed(candidate) for candidate in front)
    assert pool.retry_counts(front) == [1, 1, 0]
    i, report = pick()
    assert i == 2 and report["pose_retry"]["eligible"] == [2]
    pool.reject(c)
    assert pick()[0] == 0


def test_one_rejected_pose_still_allows_the_same_module():
    cell="cell:buck:U1"
    design=_variant("watts",.02,2.,1.)
    design["host_poses"]=[[18.,12.,0.],[18.,16.,0.]]
    variants=[("a.module.json",design)]
    pool=pose_pool.PosePool(_variant_board(False),set(),{},("track",),lambda *_:None,None,None)
    first=pool.front(cell,variants,None)
    assert first["considered"]==2
    pick=first["front"][0]
    pool.reject(pick)
    second=pool.front(cell,variants,None)
    assert pool.hits==1 and second["considered"]==1
    other,=second["front"]
    assert other["module"]==pick["module"] and other["pose"]!=pick["pose"]
    pool.reject(other)
    assert not pool.front(cell,variants,None)["front"]
    # A changed neighbor must be checked afresh.
    assert pool.front(cell,variants,sh.box(.1,.1,.2,.2))["considered"]==2
    assert pool.hits==2


def test_dominated_pose_restored_after_all_feed_modes_of_best_pose_fail(monkeypatch):
    def row(x,mode):
        return dict(cell="c",module="a",path="folder/a",pose=[x,0,0],feed_mode=mode,obj={"W":x})
    a,b,c=row(1,"track"),row(1,"pour"),row(2,"track")
    def build(*args,**kwargs):
        return {"c":dict(front=[a,b],candidates=[a,b,c],considered=3,variants=[dict(module="a",poses=3)])}
    monkeypatch.setattr(integrate,"front",build)
    pool=pose_pool.PosePool(None,None,None,None,None,None,None)
    pool.front("c",[],None)
    pool.reject(a)
    assert pool.failed(b)
    assert pool.front("c",[],None)["front"]==[c]
    assert not pool.failed(dict(c,path="fallback/a",pose=a["pose"]))


def test_changed_reservation_reuses_only_fixed_checks(monkeypatch):
    cell="cell:buck:U1"
    design=_variant("watts",.02,2.,1.)
    design["host_poses"]=[[18.,12.,0.],[18.,16.,0.]]
    variants=[("a.module.json",design)]
    board=_variant_board(False)
    def fresh():
        return pose_pool.PosePool(board,set(),{},("track",),lambda *_:None,None,None)
    calls=[]
    original=integrate.StagePose._exact_at
    def counted(self,pose):
        calls.append(tuple(pose))
        return original(self,pose)
    monkeypatch.setattr(integrate.StagePose,"_exact_at",counted)
    pool=fresh()
    first=pool.front(cell,variants,None)
    count=len(calls)
    assert count and first["considered"]==2
    blocked=sh.box(17.9,11.9,18.1,12.1)
    second=pool.front(cell,variants,blocked)
    assert len(calls)==count and second["considered"]<2
    ref=fresh().front(cell,variants,blocked)
    assert second["variants"]==ref["variants"]
    assert [(p["pose"],p["obj"]) for p in second["front"]]==[(p["pose"],p["obj"]) for p in ref["front"]]
    assert first["front"][0]["_sp"].legal((18.,12.,0.))
    count=len(calls)
    pool.front(cell,variants,sh.box(.1,.1,.2,.2))
    assert len(calls)==count
    first["front"][0]["_sp"].exact((18.000001,12.,0.))
    assert len(calls)==count+1
