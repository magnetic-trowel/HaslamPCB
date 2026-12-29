# SPDX-License-Identifier: GPL-3.0-or-later
"""Carry explicit interface constraints into a blank-board search.

Component sides are immutable. A required angle only fixes orientation, so
the user may still leave translation to the solver. Keep board-space service
areas distinct from component-owned, moving CAD keepouts.
"""
from __future__ import annotations

from copy import copy

import shapely as sh

from .intent import placement_checker


class Roles:
    """Use boxes for trial generation, the same polygons as inspection for acceptance."""

    def __init__(self, snapshot, request, names):
        self.check = placement_checker(snapshot, request)
        self.access = [(r["ref"],r["side"],sh.Polygon(r["ring"]).bounds)
                       for r in request.get("access",()) if r["confidence"]=="declared"]
        self.plugs = {r["ref"] for r in request.get("access",())
                      if r["confidence"]=="declared" and r["kind"]=="plug"}
        required = {n:r for n,r in request.get("orientation",{}).items()
                    if r["confidence"]=="declared"}
        self.angles = {n:r["angle_deg"]%360 for n,r in required.items() if n in names}
        self.blocked = []
        if self.check is None:
            return
        for f in snapshot.board.footprints:
            if f.ref in required:
                if "haslam_pose_unknown" in f.attrs:
                    self.blocked.append(dict(ref=f.ref,reason="unresolved declared orientation"))
                    continue
                if f.side!=required[f.ref]["side"]:
                    self.blocked.append(dict(ref=f.ref,reason="cannot change component side"))
                    continue
            if f.ref not in names:
                self.blocked.extend(self.check(f.ref,(f.x,f.y,f.rot)))

    def obstacles(self, name):
        for owner,side,box in self.access:
            if owner!=name:
                yield side,True,box

    def issues(self, state):
        return [c for n,p in state.items() for c in self.check(n,p)]

    def repair(self, scene, target):
        """Project the whole request jointly, retaining the relative sketch.

        The normal packer partitions collisions by board face. Give an access
        region its own partition containing its fixed rectangle and each
        non-owner body on that face. Do this only when a true polygon conflict
        survives ordinary legalization, never to reject a valid prior pose.
        """
        goal = {n:(x,y,self.angles.get(n,a)) for n,(x,y,a) in target.items()}
        simple = scene.pack(goal,scene.names)
        if not simple or not self.issues(simple):
            return simple
        view = copy(scene)
        view.blocks = [*scene.blocks,*[(i,True,box) for i,(_,_,box) in enumerate(self.access)]]

        def shape(n, angle):
            boxes,limit,lands = scene.shape(n,angle)
            extra = [(i,False,g) for i,(owner,side,_) in enumerate(self.access) if owner!=n
                     for face,ko,g in boxes if face==side and not ko]
            return boxes+extra,limit,lands

        view.shape = shape
        return view.pack(goal,scene.names)
