# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The via, track width and clearance every haslam stage lays for a net, from the pure-Python board model (no KiCad).

One resolver for all stages: haslam.route.constraints.via_choice, which the default flow's routing plan uses (with
KiCad's own probes there). The net class's via where the board's rules allow it; where they do not (a class via
under the board's minimum hole or annular ring, e.g. a 0.25 / 0.15 mm Default class on a board whose rules ask a
0.3 mm hole and a 0.1 mm ring), the smallest legal via no smaller than it, resolved as KiCad resolves board
minimums, net-class rules and the custom .kicad_dru rules. Each replacement is recorded once per class
(constraints.via_notice: the run's report lists it among its hazards) and returned as a note.

    vias = BoardVias.of(board)       # cached on the board model
    D, d = vias.via(net)             # what to lay
    D, d = vias.smallest(net)        # the smallest legal via (no class via)
    vias.notes                       # one line per replaced class via or width
    w, lo, hi = vias.track(net)      # track width (constraints.width_choice), its legal [min, max] on every layer
    c = vias.clearance(net)          # the net's own clearance: class, board minimum, custom rules naming it

Track widths follow the same rule (constraints.width_choice, the routing plan's): the class width clamped into the
resolved [min, max] (a 0.15 mm class on a board whose minimum is 0.1524 mm lays 0.1524).
"""
from __future__ import annotations


def rule_info(board, copper):
    """The rules input haslam.route.constraints.rule_board takes, from the board model (no KiCad): board
    setup minimums, effective net classes (composites included) and each net's class."""
    r = board.rules
    g = (lambda k: float(getattr(r, k) or 0.0)) if r is not None else (lambda k: 0.0)
    settings = dict(min_clearance=g("clearance"), min_track=g("track_min"), min_via=g("via_min"),
                    min_annular=g("annular_min"), min_drill=g("via_drill_min"), min_uvia=g("microvia_min"),
                    min_uvia_drill=g("microvia_drill_min"), hole_clearance=g("hole_clearance"),
                    hole_to_hole=g("hole_to_hole"), edge_clearance=g("edge_clearance"), min_conn=0.0)
    ncs = {}
    for name, c in ((r.netclasses if r is not None else {}) or {}).items():
        ncs[name] = dict(constituents=[x for x in name.split(",") if x], clearance=c.clearance,
                         track_width=c.track_width, via_diameter=c.via_diameter, via_drill=c.via_drill,
                         uvia_diameter=c.microvia_diameter, uvia_drill=c.microvia_drill,
                         dp_width=c.diff_pair_width, dp_gap=c.diff_pair_gap)
    nets = {n: {"netclass": v.netclass or "Default"} for n, v in board.nets.items()}
    return dict(copper=list(copper), settings=settings, netclasses=ncs, nets=nets)


def _copper(board):
    if board.stackup and board.stackup.copper:
        return list(board.stackup.copper)
    cu = [l for l in (board.layers or {}) if l.endswith(".Cu")]
    return cu or ["F.Cu", "B.Cu"]


class BoardVias:
    """Legal vias of one board's nets. `info`/`rb`: an existing rules input and rule board (haslam.elastic.io has
    them); else built from `board` and the .kicad_dru beside `board_path` (default board.path)."""

    def __init__(self, board, board_path=None, info=None, rb=None):
        from . import constraints as C
        self.board = board
        path = board_path if board_path is not None else getattr(board, "path", "") or ""
        self.info = info if info is not None else rule_info(board, _copper(board))
        self.rb = rb if rb is not None else C.rule_board(self.info, path or "board.kicad_pcb")
        # without custom rules a via's limits depend on its class only (one resolution per class)
        self._per_net = any(not r.implicit for r in self.rb.rules)
        self._memo = {}
        self.replaced = {}      # netclass -> constraints.via_class_check report
        self.notes = []

    @classmethod
    def of(cls, board, board_path=None):
        """The board's BoardVias, cached on the board model (it is rebuilt when the model is)."""
        v = getattr(board, "_legal_vias", None)
        if v is None:
            v = cls(board, board_path)
            try:
                board._legal_vias = v
            except AttributeError:
                pass
        return v

    def _class(self, net):
        return self.info["nets"].get(net, {}).get("netclass", "Default") if net else "Default"

    def _class_via(self, net):
        """The class via as the board model holds it (a composite class without one: the Default class's)."""
        ncs = self.info["netclasses"]
        nc = ncs.get(self._class(net)) or {}
        D, d = nc.get("via_diameter"), nc.get("via_drill")
        dflt = ncs.get("Default") or {}
        return (D if D is not None else dflt.get("via_diameter"), d if d is not None else dflt.get("via_drill"))

    def via(self, net, opt=None):
        """(diameter, drill) haslam lays for `net`. `opt` = (diameter, drill): the class via a caller already
        resolved, used where the rules hold none."""
        from . import constraints as C
        key = ("via", net if self._per_net else self._class(net), opt)
        v = self._memo.get(key)
        if v is None:
            fb = opt or self._class_via(net)
            fb = fb if fb[0] and fb[1] else None
            D, d, _ring = C.via_choice(self.info, self.rb, net, fb)
            if D <= 0 or d <= 0:            # neither rules nor class set a via: the caller's own
                D, d = fb or (D, d)
            v = self._memo[key] = (D, d)
            nc = self._class(net)
            if nc not in self.replaced:
                rep = C.via_class_check(self.info, self.rb, net, fb)
                self.replaced[nc] = rep
                if rep:
                    self.notes.append(C.via_notice(rep, [net]))
        return v

    def track(self, net, layer=None, opt=None):
        """(width, min, max) of a track of `net` on `layer` (None: legal on every copper layer: the largest minimum,
        the smallest maximum): the class width (`opt` where the rules hold none) clamped into the resolved
        [min, max], as the routing plan sizes it. A class width the rules refuse is noted once per class."""
        from . import constraints as C
        from . import rules as R
        key = ("trk", net if self._per_net else self._class(net), layer, opt)
        v = self._memo.get(key)
        if v is None:
            nc = self.info["netclasses"].get(self._class(net)) or {}
            cw = nc.get("track_width")
            if cw is None:
                cw = (self.info["netclasses"].get("Default") or {}).get("track_width")
            cw = cw if cw is not None else opt
            ws, los, his = [], [], []
            for l in ([layer] if layer else self.info["copper"]):
                strict = R.strictest(self.rb, "track_width", C.net_item(self.info, net, "track", l), None, l)
                w, lo, hi = C._width_choice(None, strict, cw)
                ws.append(w)
                los.append(lo)
                if hi is not None:
                    his.append(hi)
            lo, hi = max(los), (min(his) if his else None)
            w = max(ws)
            if hi is not None and w > hi:
                w = max(hi, lo)
            v = self._memo[key] = (w, lo, hi)
            nm = self._class(net)
            if cw and (cw < lo - 1e-6 or (hi is not None and cw > hi + 1e-6)) and ("trk", nm) not in self.replaced:
                self.replaced[("trk", nm)] = True
                self.notes.append(C.width_notice(nm, cw, w, lo, hi, [net]))
        return v

    def clearance(self, net):
        """The clearance KiCad asks of copper of `net` by its own rules: its class's, the board minimum, and custom
        rules that name its net or class (a rule on the pair's other item is the other net's own clearance)."""
        from . import constraints as C
        from . import rules as R
        key = ("clr", net if self._per_net else self._class(net))
        v = self._memo.get(key)
        if v is None:
            nc = self.info["netclasses"].get(self._class(net)) or {}
            it = C.net_item(self.info, net, "track", self.info["copper"][0])
            v = max([float(nc.get("clearance") or 0.0), float(self.info["settings"].get("min_clearance") or 0.0)] +
                     [R.strictest(self.rb, "clearance", it, it, l).min or 0.0 for l in self.info["copper"]])
            self._memo[key] = v
        return v

    def smallest(self, net):
        """(diameter, drill) of the smallest through via of `net` the board's rules allow."""
        from . import constraints as C
        key = ("min", net if self._per_net else self._class(net))
        v = self._memo.get(key)
        if v is None:
            D, d, _ring = C.via_choice(self.info, self.rb, net, smallest=True)
            v = self._memo[key] = (D, d)
        return v


def board_vias(board, board_path=None):
    """BoardVias.of(board): the legal-via resolver of a board model."""
    return BoardVias.of(board, board_path)

