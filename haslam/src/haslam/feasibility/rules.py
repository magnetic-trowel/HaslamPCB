# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The board's design rules as the feasibility check reads them, from the pure-Python board model
(haslam.board.kicad_file) and KiCad's rule resolution (haslam.route.rules), without KiCad.

Every value is the loosest the rules allow for the items asked (the smaller of the two resolutions of a
geometric condition, a custom rule below error severity softened as KiCad's DRC counts it), so that a finding
built on them is a proof: no legal layout does better. Values the rules leave at zero are floored at the
board's fab's finest class (haslam.route.fab): nothing finer can be built.
"""
from __future__ import annotations

from pathlib import Path

from haslam.route import fab as F
from haslam.route import rules as R

NON_ERROR = R.NON_ERROR


def _settings(r):
    return dict(min_track=r.track_min, min_drill=r.via_drill_min, min_annular=r.annular_min, min_via=r.via_min,
                hole_to_hole=r.hole_to_hole, hole_clearance=r.hole_clearance, edge_clearance=r.edge_clearance,
                min_uvia=r.microvia_min, min_uvia_drill=r.microvia_drill_min, min_clearance=r.clearance)


def _netclasses(r):
    return {name: dict(clearance=c.clearance, track_width=c.track_width, via_diameter=c.via_diameter,
                       via_drill=c.via_drill, uvia_diameter=c.microvia_diameter, uvia_drill=c.microvia_drill,
                       dp_width=c.diff_pair_width, dp_gap=c.diff_pair_gap)
            for name, c in (r.netclasses or {}).items()}


class BoardRules:
    """Rule queries for one board. `fab` is a haslam.route.fab profile name (None: the board's HASLAM_FAB, else
    haslam's default fab)."""

    def __init__(self, board, board_path, fab=None):
        self.board = board
        self.path = Path(board_path)
        r = board.rules
        self.copper = list(board.stackup.copper) if board.stackup else [l for l, t in board.layers.items()
                                                                          if l.endswith(".Cu")]
        dru = self.path.with_suffix(".kicad_dru")
        self.rb = R.build(self.copper, _settings(r), _netclasses(r), set(board.nets),
                          str(dru) if dru.exists() else None)
        self.severities = dict(r.severities or {})
        self.prof = F.profile(fab, board_path=str(board_path)) if fab is None else F.profile(fab)
        self.nlay = len(self.copper)
        self.floor = dict(track=F.floor(self.prof, self.nlay, "track") or 0.0,
                          space=F.floor(self.prof, self.nlay, "space") or 0.0,
                          via=F.floor(self.prof, self.nlay, "via") or (0.0, 0.0))
        self._memo = {}

    # ------------------------------------------------------------------ items (haslam.route.rules dicts)
    def netclass(self, net):
        n = self.board.nets.get(net) if net else None
        return (n.netclass if n is not None else None) or "Default"

    def pad_item(self, fp, pad):
        nc = self.netclass(pad.net)
        return dict(type="Pad", net=pad.net, netclass=nc, constituents=nc.split(","), copper=True,
                    connected=bool(pad.net), pad_type={"smd": "SMD", "np_thru_hole": "NPTH, mechanical"}.get(pad.kind, "Through-hole"),
                    fab_property=pad.fab or "None", ref=fp.ref, lib=fp.lib_id, drilled=bool(pad.drill),
                    override=pad.clearance or None, local=None, layers=list(pad.layers))

    def track_item(self, net, layer=None, width=None):
        nc = self.netclass(net)
        return dict(type="Track", net=net, netclass=nc, constituents=nc.split(","), copper=True, connected=True,
                    layer=layer, width=width, layers=[layer] if layer else [])

    def via_item(self, net, micro=False):
        nc = self.netclass(net)
        return dict(type="Via", net=net, netclass=nc, constituents=nc.split(","), copper=True, connected=True,
                    via_type="Micro" if micro else "Through", drilled=True, plated=True, layers=list(self.copper))

    # ------------------------------------------------------------------ resolution
    def _eval(self, ctype, a, b=None, layer=None):
        """The loosest of KiCad's two resolutions (geometric conditions true or false)."""
        out = []
        for geo in (False, True):
            c = R._soften(self.rb, R.evaluate(self.rb, ctype, a, b, layer, geometric=geo), ctype, a, b, layer, geo)
            out.append(c)
        return out

    def _key(self, it):
        # without custom rules a clearance depends only on the items' classes, types, local overrides and whether
        # they have a net (a net class applies only to an item of a net: two items of no net get the board minimum)
        custom = self._memo.get("custom")
        if custom is None:
            custom = self._memo["custom"] = any(not r.implicit for r in self.rb.rules)
        own = (it.get("net"), it.get("ref"), it.get("pad_type"), it.get("fab_property")) if custom else None
        return (it["type"], it.get("netclass"), it.get("override"), it.get("via_type"), bool(it.get("connected")), own)

    def clearance(self, a, b, layer=None):
        """The smallest copper clearance between items a and b the rules require (mm)."""
        k = ("clr", self._key(a), self._key(b), layer)
        v = self._memo.get(k)
        if v is None:
            mins = [c.min or 0.0 for c in self._eval("clearance", a, b, layer)]
            v = self._memo[k] = min(mins)
        return v

    def hole_clearance(self, a, b, layer=None):
        k = ("hclr", self._key(a), self._key(b), layer)
        v = self._memo.get(k)
        if v is None:
            v = self._memo[k] = min(c.min or 0.0 for c in self._eval("hole_clearance", a, b, layer))
        return v

    def width_min(self, net, layer=None):
        """(the smallest legal track width of `net`, its source). Where the rules set none (0), haslam's routers
        use the narrowest net-class width (haslam.route.critical_space.Space.width_limits); never below the fab's
        finest class."""
        k = ("w", self.netclass(net), net, layer)
        v = self._memo.get(k)
        if v is None:
            it = self.track_item(net, layer)
            w = min(c.min or 0.0 for c in self._eval("track_width", it, None, layer))
            src = "rules"
            if w <= 0:
                ws = [c.track_width for c in (self.board.rules.netclasses or {}).values() if c.track_width]
                if ws:
                    w, src = min(ws), "narrowest net-class width (haslam's routers' minimum where the rules set none)"
            if w < self.floor["track"]:
                w, src = self.floor["track"], f"{self.prof['name']}'s finest track class"
            v = self._memo[k] = (w, src)
        return v

    def width_legal(self, net, layer=None):
        """(the narrowest track of `net` KiCad's DRC accepts, its source): the rules' track_width minimum (board
        setup, custom rules), never below the fab's finest track class. Unlike width_min, not the width haslam's
        routers lay where the rules set none: what can be built, not what a tool chooses."""
        k = ("wl", self.netclass(net), net, layer)
        v = self._memo.get(k)
        if v is None:
            w = min(c.min or 0.0 for c in self._eval("track_width", self.track_item(net, layer), None, layer))
            src = "rules"
            if w < self.floor["track"]:
                w, src = self.floor["track"], f"{self.prof['name']}'s finest track class (the rules set {w:g} mm)"
            v = self._memo[k] = (w, src)
        return v

    def via_min(self, net, micro=False):
        """(diameter, drill, source) of the smallest via of `net` the rules allow (through, or micro), never
        finer than the fab's finest class."""
        k = ("via", self.netclass(net), net, micro)
        v = self._memo.get(k)
        if v is None:
            it = self.via_item(net, micro)
            d = min(c.min or 0.0 for c in self._eval("hole_size", it))
            D = min(c.min or 0.0 for c in self._eval("via_diameter", it))
            ann = 0.0 if micro else min(c.min or 0.0 for c in self._eval("annular_width", it, None, self.copper[0]))
            D = max(D, d + 2 * ann)
            src = "rules"
            fD, fd = self.floor["via"]
            if D < fD or d < fd:
                D, d, src = max(D, fD), max(d, fd), f"rules, floored at {self.prof['name']}'s finest via class"
            v = self._memo[k] = (round(D, 4), round(d, 4), src)
        return v

    def hole_to_hole(self):
        return self.board.rules.hole_to_hole or 0.0

    def counted(self, check):
        """True when the project's DRC counts `check` (a KiCad check key) as an error."""
        return str(self.severities.get(check, "error")).lower() not in NON_ERROR

    def label(self, param, value):
        """dict(fab, fab_class, fab_cost) for a rule value (haslam.route.fab.label)."""
        return F.label(self.prof, self.nlay, param, value)
