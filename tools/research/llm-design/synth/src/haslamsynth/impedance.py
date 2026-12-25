# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width and gap of the design's high-speed pairs, from its own stackup (haslam.physics.pair_geometry), as net-class data.

What the design has to say: nothing new. A pair is recognised by its nets' names (USB_DP / USB_DM, MDI0_P / MDI0_N, ...),
its impedance by the interface or by a net class named for one, the stackup by d.board(layers, thickness_mm, copper_oz)
and board.json. The result is a net class of the pair's own, `<domain>_DIFF90R`, with track width, pair width and pair
gap. A net that states netclass= or width_mm= keeps it. Where no width can give the impedance (two layers: no plane; a
plane on part of its layer, since nothing says yet where the pair will run), or the width cannot leave the pair's own
pads, the pair stays in its ordinary class and the build says so.
"""
from __future__ import annotations


def _short(net):
    return net.name if net.is_global else f"{net.block.name}/{net.name}"


class Pairs:
    """targets: {net: (partner, interface, (ohm, low, high, source))}; geometry(net, clearance) solves on demand."""

    def __init__(self, design, hand=None, fplibs=None):
        self.d, self.hand, self.fplibs = design, hand or {}, fplibs
        self.targets, self.notes, self._memo, self._boards = {}, [], {}, {}
        try:
            from haslam.physics import pair_geometry as PG
        except ImportError:
            PG = None
        self.PG = PG
        if PG is None:
            return
        by_board = {}
        for n in design.all_nets():
            if n.pins:
                by_board.setdefault(self._board(n), {})[_short(n)] = n
        for nets in by_board.values():
            for p, m, iface in PG.name_pairs(nets):
                a, b = nets[p], nets[m]
                t = PG.target_of(iface, a.netclass if a.netclass == b.netclass else "")
                if t:
                    self.targets[a], self.targets[b] = (b, iface, t), (a, iface, t)

    @staticmethod
    def _board(net):
        return net.pins[0].part.block.board_name

    def stack(self, name):
        """(Stackup, planes, broken (layers a plane has only part of), spec) of one physical board."""
        if name not in self._boards:
            from haslam.board import stackup as ST
            from haslam.board.model import Stackup

            from . import boardgeom
            from .layout import _board_spec
            spec = self.d.boards.get(name) or self.d.board_spec
            n, bs = (spec.layers if spec else 2) or 2, _board_spec()
            cu = bs.copper_layers(n)
            over = {**(boardgeom.stackup_over(spec) if spec else {}), **(self.hand.get("stackup") or {})}
            try:
                s = bs.stackup(dict(layers=n, stackup=over))
                if n == 2:
                    core = s["thickness_mm"] - 2 * s["copper_mm"] - 2 * s["mask_mm"]
                    st = Stackup(cu, [s["copper_mm"]] * 2, [core], [s["er"]], s["thickness_mm"])
                else:
                    st = Stackup(cu, s["copper"], [d["thickness_mm"] for d in s["dielectrics"]],
                                 [d["er"] for d in s["dielectrics"]], s["thickness_mm"])
            except ValueError:                          # no fab stackup known for this layer count, and none stated
                st = ST.fab_default(cu, spec.thickness_mm)
            poured, whole = {}, set()
            inner = set(cu[1:-1])
            for z in (spec.zones if spec else None) or self.hand.get("zones") or []:
                if z["layer"] in inner:
                    poured.setdefault(z["layer"], set()).add(z["net"])
                    if "rect" not in z and "area" not in z:
                        whole.add(z["layer"])
            # a keep-out of pours alone holes the plane where a pair may still run
            holed = {l for k in ((spec.keepouts if spec else None) or []) + (self.hand.get("keepouts") or [])
                     if "pours" in (k.get("no") or []) and not {"copper", "tracks"} & set(k["no"])
                     for l in (inner if k.get("layers") == "all" else inner & set(k.get("layers") or []))}
            planes = {l for l in whole - holed if len(poured[l]) == 1} if poured else {cu[1], cu[-2]} - holed if n > 2 else set()
            self._boards[name] = st, planes, (set(poured) | holed) - planes, spec
        return self._boards[name]

    def geometry(self, net, clearance):
        """The pair_geometry result for `net` at its class clearance, or None when it is in no pair."""
        if net not in self.targets:
            return None
        name = self._board(net)
        ohm = self.targets[net][2][0]
        key = (name, ohm, clearance)
        if key not in self._memo:
            st, planes, broken, spec = self.stack(name)
            floor = (spec.min_track_mm if spec else None) or self.PG.TRACK
            self._memo[key] = self.PG.pair_geometry(st, st.copper[0], planes, ohm, clearance, floor, broken=broken)
        g = self._memo[key]
        bad = self._pads(net, g.width, clearance) if g.ok else None
        return self.PG.NoGeometry(g.layer, bad) if bad else g

    def _pads(self, net, width, clearance):
        """Why a track of `width` cannot leave the pads of the pair `net` is in, or None (also for footprints not at hand)."""
        from .layout import footprint_geometry
        pair = (net, self.targets[net][0])
        for part in {id(q.part): q.part for n in pair for q in n.pins}.values():
            fp = part.defn.footprint
            if not (part.on_board and fp and self.fplibs and self.fplibs.has(fp)):
                continue
            lands = [self.PG.Land(q.number, part.conn.get(q.number), q.x, q.y, *q.extents())
                     for q in footprint_geometry(str(self.fplibs.path(fp)))[0] if q.smd and q.copper]
            bad = self.PG.pad_conflict(lands, pair, width, clearance)
            if bad:
                return f"{part.ref}: {bad}"
        return None

    def findings(self, netclasses, add):
        """add(check, severity, message, objects) per pair, once."""
        if self.PG is None:
            add("layout.impedance_unchecked", "info", "haslam is not importable (put haslam/src on PYTHONPATH): no pair's "
                "width and gap were derived from the stackup", [])
        seen = set()
        for net, (other, iface, (ohm, lo, hi, src)) in self.targets.items():
            if other in seen:
                continue
            seen.add(net)
            cls = netclasses.classes[netclasses.assign_of(net)]
            g = self.geometry(net, cls["clearance"])
            names, what = [_short(net), _short(other)], f"{_short(net)} / {_short(other)}: {ohm:g} ohm ({src})"
            if net.netclass or net.width_mm or other.netclass or other.width_mm:
                st, planes, broken, _ = self.stack(self._board(net))
                z = self.PG.impedance_of(st, st.copper[0], planes, cls["track_width"], cls["clearance"], broken=broken)
                if z and not lo <= z <= hi:
                    add("layout.impedance", "warning", f"{what}. The width the design states, {cls['track_width']:g} mm, gives "
                        f"{z:.0f} ohm at a gap of {cls['clearance']:g} mm on {st.copper[0]}, outside {lo:g}-{hi:g}"
                        + (f"; {g.width:g} mm would meet it" if g.ok else ""), names)
            elif g.ok and "diff_pair_width" in cls:
                add("layout.impedance", "info", f"{what}. Net class {cls['name']}: width {g.width:g} mm, gap {g.gap:g} mm on the "
                    f"outer layers, {g.height:g} mm over {g.plane}. Keep {g.plane} whole under the pair and order the board "
                    f"with impedance control (without it the etch can move it to {g.z_etch[0]:g}-{g.z_etch[1]:g} ohm)", names)
            elif not g.ok:
                d = self.PG.surface_delay(self.stack(self._board(net))[0])
                mm = self.PG.matters_from_mm(iface, d)
                add("layout.impedance_unmet", "warning", f"{what}: no width and gap are written: {g.reason}. "
                    + (f"At this interface's edge the mismatch starts to act at about {mm:.0f} mm of track: keep the pair "
                       "shorter, or " if mm else "To have it, ") + "give it one net's whole plane on the layer next to it", names)
