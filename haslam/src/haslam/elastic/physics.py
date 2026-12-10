# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Placement physics for the elastic relaxation: `haslam.physics.place_terms.Terms` on the engine's bodies.

    physics.attach(design)           # once, after io.load: sets design.physics (None when no brief or no terms)
    relax.seed(design) / relax.relax(design, ...)   # read design.physics; nothing else changes

Bridge. Terms works on footprint poses {uuid: (x, y, rot, side)} of the unplaced input board (`design.source`) and
the brief io already built (`design.brief`). A body's footprints get their board pose from the body pose
(`Body.part_pose` for any (x, y, theta)); the pose dict is cached and only the entries of bodies that moved are
replaced, so `Terms.delta` re-syncs only those parts (it keys its caches on dict-entry identity).

Two Terms over one brief:
    drive   barrier 0, u_sat 3 (the old annealer's setting, `place.pipeline.SA_U_SAT`): utilisation priced linearly
            and saturated beyond 3x budget, so a structure far over budget keeps a gradient without outbidding the
            rest. All forces, escapes and keep-away distances use it.
    report  the terms' own defaults (barrier 4, u_sat 10): the score every arm is judged by (`total`, `breakdown`).

What it gives the relaxation (each refreshed by `refresh`, i.e. once per relax call):
    weight       mm of tension length one unit of drive cost is worth: tension length at the first refresh / number of
                 structures (the old annealer's cost: wl / W0 + phys / nstruct).
    net_mult     tension multiplier per (net, body pair) inside a structure (loops, decaps, crystals, ESD paths,
                 power paths) from its utilisation u: 1 at u <= U_LO, rising MULT_K per unit of u to MULT_MAX,
                 smoothed over rounds. Replaces io's fixed x3 there; a hot net's other connections pull with 1.
    keep         (off by default, `on["keep"]`: they spread the compact seed; see Physics.__init__) coupling keep-aways: for each coupling structure over budget, its strongest aggressor's terminals
                 against each movable victim body; need = present distance + the distance the victims must move
                 away (radially) until the structure's u <= KEEP_U, by line search on the drive terms (capped).
    order        protection-order hinges of protected connector chains (connector -> protection -> protected part,
                 as `place.clusters.protection_order` and the annealer's `_order_pen`): over =
                 max(0, d(conn, prot) + ORDER_MARGIN - min(d(target, conn), d(target, prot))).
    grad         finite-difference gradient of the drive total on the bodies of structures with u > U_FD (forces).
    jumps        seed-phase escapes: the bodies of the worst structures (u > U_JUMP) try jumps of 2/5/10 mm.
    relations    (off by default, `on["relations"]`) the intent's near / keep_away relations between two parts and its
                 region keep-ins (place.relations.from_brief; weights as the old placer, demoted to weak where the
                 terms price the part). Measured through the whole engine they lost: Terms and opens got worse.

Measured (3 dev boards x 3 seeds, whole engine + KiCad, 2026-12-05): place_terms total median off -> on
bme280-array 280 -> 17, obd-solar 8763 -> 499, solar-small 3395 -> 236; KiCad unconnected sums 8/6/3 -> 4/11/5.
"""
from __future__ import annotations

import math
import os
import time

import numpy as np

from haslam import budget

KEEP_DEFAULT = False  # coupling keep-aways on by default (see Physics.__init__ for why not)
U_LO = 0.7            # structures under this utilisation pull with tension 1
MULT_K = 2.0          # tension per unit of u above U_LO
MULT_MAX = 8.0
MULT_SMOOTH = 0.5     # new multiplier = (1 - s) target + s old
KEEP_MODE = "local"   # 'local' (physics-limited, victim only) or 'radial' (the first form: either end, up to KEEP_MAX)
KEEP_VICTIM_PADS = 4  # local: victims that may be moved (passives, small transistors)
KEEP_REACH = 8.0      # local: mm searched for the distance where u reaches KEEP_U
KEEP_LOCAL = 3.0      # local: mm a victim is pulled at most; farther needs go to turns and swaps
KEEP_U = 1.0          # victims move away until the coupling structure's u drops to this
KEEP_STEPS = (0.5, 1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0)   # mm tried, in order
KEEP_MAX = 12.0       # mm: never ask for more than this beyond the present distance
ORDER_MARGIN = 0.5    # mm, as the annealer
U_FD = 1.0            # structures over this get finite-difference forces
FD_H = 0.2            # mm (turns: arc length at the body radius)
U_JUMP = 2.0         # structures over this utilisation try jump escapes in the seed phase
JUMP_STRUCTS = 4
JUMP_BODIES = 8
PHYS_KINDS_TENSION = ("commutation", "decap", "bulk", "crystal", "esd", "power_path", "power_hop")


def planned_heat():
    """--planned-heat: heat sources from the intent's DC plan (physics.build.with_planned_heat). Off by default."""
    return os.environ.get("HASLAM_PLANNED_HEAT", "off").lower() in ("1", "on", "true")


class Physics:
    def __init__(self, design, brief=None, board=None, log=None):
        """`board`: the input board model (default: loaded from design.source); `brief`: default design.brief."""
        from haslam.physics.place_terms import Terms
        from haslam.physics.priors import Knobs
        t0 = time.time()
        self.log = log or (lambda s: None)
        if board is None:
            from haslam.board.kicad_file import load
            board = load(design.source)
        if brief is None:
            brief = getattr(design, "brief", None)
        if brief is None:
            from haslam.place.stubs import make_brief
            brief = make_brief(board)[0]
        doc = None
        if planned_heat():
            from haslam.intent.facts import facts_of, for_board
            from haslam.physics.build import with_planned_heat

            doc, _ = for_board(design.source)
        if doc:
            try:
                brief = with_planned_heat(board, brief, facts_of(doc))
            except Exception as e:  # noqa: BLE001 - planned heat is an addition: its failure must not turn physics off
                self.log(f"physics: planned heat unavailable ({type(e).__name__}: {str(e)[:120]})")
        self.board, self.brief = board, brief
        self.T = Terms(board, brief, knobs=Knobs(barrier=0.0, u_sat=3.0))
        self._R = None
        # footprint <-> body
        self.parts = []                          # per body: [(ref, uuid)]
        for b in design.bodies:
            self.parts.append([(r, design.uuids[r]) for r in b.refs if r in design.uuids])
        self.body_of = {}                        # uuid -> body index
        for bi, lst in enumerate(self.parts):
            for _r, u in lst:
                self.body_of[u] = bi
        self.tpart_body = np.array([self.body_of.get(u, -1) for u in self.T.uids], int)
        touched = set(self.T.inc) | set(self.T.th_parts)
        self.bodies = sorted({int(self.tpart_body[i]) for i in touched if self.tpart_body[i] >= 0})
        self.body_set = set(self.bodies)
        self.nstruct = max(1, len(self.T.structs))
        self._poses = {}
        self._bpose = {}
        self.weight = None
        self.net_mult = {}
        self.struct_nets = set()
        self.keep = []                           # [(body a, local a, body b, local b, need)]
        self.keep_victims = set()                # local keep-aways: victims for turn / swap escapes
        self.order = self.order_rules(design)
        self.bundle, self.rel_error = self._bundle(design)
        self.rel = []                            # [(a, la, b, lb, target mm, +1 near / -1 keep_away, weight, id)]
        self.regions = []                        # [(polygon, [body], weight, id)]: keep-ins of intent regions
        self.util = {}
        self.refreshes = 0
        self.stats = dict(build_s=time.time() - t0, delta_calls=0, delta_s=0.0)
        # relations off by default: on the 3 dev boards x 3 seeds they cost physics and completion (bme280's required
        # regions crowd the converters: Terms 17 -> 577, signal opens 4 -> 29); see the module docstring
        # keep-aways off by default: on the compact seed (3 boards x 3 seeds, 2026-12-05) they were the force that
        # spread the board (obd-solar hull share 0.81 -> 0.63 and tension length 1569 -> 1340 without them) and the
        # score did not need them (obd-solar 703 -> 400, bme280-array 14 -> 14, solar-small within seed noise): the
        # finite-difference forces already price coupling where its structure is over budget. Shorter and softer
        # keep-aways (KEEP_MAX 2-4 mm, K_KEEP 2-5) still spread obd-solar (hull 0.68-0.75) for no better score.
        self.on = dict(escapes=True, keep=KEEP_DEFAULT, tension=True, order=True, fd=True, relations=False)

    # ---- poses --------------------------------------------------------------------------------------------
    @staticmethod
    def part_pose(b, ref, x, y, theta_deg):
        lx, ly, lrot, lside = b.part_poses[ref]
        if b.side == "B":
            ly = -ly
        t = math.radians(theta_deg)
        c, s = math.cos(t), math.sin(t)
        bx, by = c * lx + s * ly + x, -s * lx + c * ly + y
        if b.side == "F":
            return (float(bx), float(by), (theta_deg + lrot) % 360.0, lside)
        return (float(bx), float(by), (theta_deg - lrot) % 360.0, "B" if lside == "F" else "F")

    def _body_poses(self, design, bi, x, y, theta_deg):
        b = design.bodies[bi]
        return [(u, self.part_pose(b, r, x, y, theta_deg)) for r, u in self.parts[bi]]

    def poses(self, design, X=None):
        """{uuid: pose} at the bodies' poses (X: relax's (N+1, 3) array, theta in radians; else the bodies')."""
        for bi in self.bodies:
            b = design.bodies[bi]
            p = (b.x, b.y, b.theta) if X is None else (float(X[bi, 0]), float(X[bi, 1]), math.degrees(X[bi, 2]))
            if self._bpose.get(bi) != p:
                self._bpose[bi] = p
                for u, q in self._body_poses(design, bi, *p):
                    self._poses[u] = q
        return self._poses

    # ---- scores -------------------------------------------------------------------------------------------
    def report_terms(self):
        if self._R is None:
            from haslam.physics.place_terms import Terms
            self._R = Terms(self.board, self.brief)
        return self._R

    def total(self, design, X=None):
        """The report score (the terms' defaults) at the present poses."""
        return float(self.report_terms().total(dict(self.poses(design, X))))

    def summary(self, design, X=None):
        if not (self.rel or self.regions) and self.bundle is not None:
            self._relations(design)
        bd = self.report_terms().breakdown(dict(self.poses(design, X)))
        return dict(total=round(sum(r["cost"] for r in bd), 2), over=sum(1 for r in bd if r["util"] > 1),
                    worst=[(r["id"], round(r["util"], 2)) for r in sorted(bd, key=lambda r: -r["cost"])[:5]],
                    order_violations=self.order_violations(design), relations=self.relations_status(design))

    def drive_total(self, design, X=None):
        return float(self.T.total(self.poses(design, X)))

    def delta(self, design, X, moved, Y):
        """Change of the drive total when bodies `moved` go from rows of X to rows of Y (theta in radians)."""
        P = self.poses(design, X)
        us, ps = [], []
        for bi in moved:
            if bi not in self._bpose:
                continue
            for u, q in self._body_poses(design, bi, float(Y[bi, 0]), float(Y[bi, 1]), math.degrees(Y[bi, 2])):
                us.append(u)
                ps.append(q)
        if not us:
            return 0.0
        t = time.time()
        d = float(self.T.delta(P, us, ps))
        self.stats["delta_calls"] += 1
        budget.charge("el_phys_delta", 1)          # counted work (haslam.budget)
        self.stats["delta_s"] += time.time() - t
        return d

    # ---- what the relaxation reads -------------------------------------------------------------------------
    def refresh(self, design, tension_len=None, keep=True):
        """Utilisations at the present poses -> tension multipliers, keep-aways; `weight` set once."""
        self.refreshes += 1
        P = self.poses(design)
        bd = self.T.breakdown(P)
        self.util = {r["id"]: float(r["util"]) for r in bd}
        if self.weight is None and tension_len:
            self.weight = float(tension_len) / self.nstruct
        if self.on["tension"]:
            self._tension(design, bd)
        else:
            self.net_mult, self.struct_nets = {}, set()
        if self.on.get("relations") and self.bundle is not None:
            self._relations(design)
        else:
            self.rel = []
        if keep and self.on["keep"]:
            self._keep(design, bd)
        elif not self.on["keep"]:
            self.keep = []

    def _tension(self, design, bd):
        """Multipliers per (net, body pair) inside a structure: only the connections the structure's loop uses
        pull harder, not every connection of a shared rail or ground."""
        body_nets = {}
        for name, spec in design.nets.items():
            for bi, _pi in spec.pins:
                body_nets.setdefault(bi, set()).add(name)
        target = {}
        for r in bd:
            if r["kind"] not in PHYS_KINDS_TENSION:
                continue
            bs = sorted({self.body_of[u] for u in r["uuids"] if u in self.body_of})
            if len(bs) < 2:
                continue
            m = min(MULT_MAX, 1.0 + MULT_K * max(0.0, float(r["util"]) - U_LO))
            for i, a in enumerate(bs):
                for b in bs[i + 1:]:
                    for n in body_nets.get(a, set()) & body_nets.get(b, set()):
                        key = (n, a, b)
                        target[key] = max(target.get(key, 1.0), m)
        new = {}
        for key in set(target) | set(self.net_mult):
            t = target.get(key, 1.0)
            o = self.net_mult.get(key, t)
            new[key] = (1 - MULT_SMOOTH) * t + MULT_SMOOTH * o
        self.net_mult = new
        self.struct_nets = {k[0] for k in new}

    def tension_of(self, net, a, b, base):
        """A connection's tension in the relaxation. Inside a structure: its multiplier (replacing io's fixed hot
        weight); a hot net's other connections: signal weight 1; everything else: io's weight."""
        if not self.net_mult:
            return base
        from .io import HOT_TENSION
        m = self.net_mult.get((net, min(a, b), max(a, b)))
        if m is not None:
            return m if base >= HOT_TENSION else base * m
        if base >= HOT_TENSION and net in self.struct_nets:
            return 1.0
        return base

    # coupling keep-aways
    def _local(self, design, bi, p):
        b = design.bodies[bi]
        th = math.radians(b.theta)
        c, s = math.cos(th), math.sin(th)
        dx, dy = p[0] - b.x, p[1] - b.y
        return np.array([c * dx - s * dy, s * dx + c * dy])

    def _term_xy(self, t):
        from haslam.physics.structures import txy
        return np.asarray(txy(self.T.st, t), float).reshape(2)

    def _keep(self, design, bd):
        """Coupling keep-aways for over-budget coupling structures (u > KEEP_U): victim terminal -> nearest aggressor
        terminal hinges, need = present distance + the distance the victims must move radially until u <= KEEP_U.
        KEEP_MODE 'local': only victims with at most KEEP_VICTIM_PADS pads, the rest distance found by bisection
        (beyond it the force is zero), searched only to KEEP_REACH; a victim that needs more than KEEP_LOCAL (or
        cannot get there) is pulled at most KEEP_LOCAL and listed in `keep_victims` for turn and swap escapes; relax
        applies the force to the victim only."""
        self.keep_victims = set()
        T = self.T
        P = self.poses(design)
        T.total(P)          # brings T.st in step with P
        out = []
        X = np.array([(b.x, b.y, math.radians(b.theta)) for b in design.bodies] + [(0.0, 0.0, 0.0)])
        for k, s in enumerate(T.structs):
            if s.kind != "coupling" or self.util.get(s.id, 0.0) <= KEEP_U:
                continue
            vals = list(T._cv[k])
            if not vals:
                continue
            c = s.comps[int(np.argmax(vals))]
            aT = list(c.al.T if c.al is not None else ()) + list(c.an.T if c.an is not None else ())
            vT = list(c.vl.T if c.vl is not None else ()) + list(c.vn.T if c.vn is not None else ())
            abody = {int(self.tpart_body[t.i]) for t in aT}
            vic = {}
            for t in vT:
                bi = int(self.tpart_body[t.i])
                if bi < 0 or bi in abody or design.bodies[bi].fixed:
                    continue
                vic.setdefault(bi, []).append(t)
            aT = [t for t in aT if self.tpart_body[t.i] >= 0]
            if not vic or not aT:
                continue
            A = np.array([self._term_xy(t) for t in aT])
            ac = A.mean(0)
            dirs = {}
            if KEEP_MODE == "local":
                # only small victims move (a passive, not the IC its cluster hangs on); the aggressor never does
                vic = {bi: ts for bi, ts in vic.items() if len(design.bodies[bi].pads) <= KEEP_VICTIM_PADS}
                if not vic:
                    continue
            for bi in vic:
                v = X[bi, :2] - ac
                n = float(np.linalg.norm(v))
                dirs[bi] = v / n if n > 1e-6 else np.array([1.0, 0.0])
            # line search: how far must the victims move away until u <= KEEP_U
            u0 = self.util[s.id]
            alloc = s.alloc.value

            def u_at(d):
                Y = X.copy()
                for bi, dv in dirs.items():
                    Y[bi, :2] += d * dv
                _dd, per = T.delta_by_struct(P, *self._moved(design, list(vic), Y))
                v = self._value_after(k, per.get(k, 0.0))
                return None if v is None or alloc <= 0 else v / alloc

            need = KEEP_MAX
            reach = KEEP_REACH if KEEP_MODE == "local" else KEEP_MAX
            prev, found = 0.0, False
            for d in KEEP_STEPS:
                if d > reach:
                    break
                u = u_at(d)
                if u is not None and u <= KEEP_U:
                    need, found = d, True
                    break
                prev = d
            if KEEP_MODE == "local":
                if not found:
                    self.keep_victims |= set(vic)   # translation within reach cannot do it: turns and swaps may
                    continue
                lo, hi = prev, need                 # the hinge's rest distance: where u reaches 1 (bisection)
                for _ in range(4):
                    mid = 0.5 * (lo + hi)
                    u = u_at(mid)
                    if u is not None and u <= KEEP_U:
                        hi = mid
                    else:
                        lo = mid
                need = hi
                if need > KEEP_LOCAL:
                    self.keep_victims |= set(vic)   # far: prefer a turn or a swap in the cluster
                    need = KEEP_LOCAL
            for bi, ts in vic.items():
                V = np.array([self._term_xy(t) for t in ts]).mean(0)
                j = int(np.argmin(np.linalg.norm(A - V, axis=1)))
                ab = int(self.tpart_body[aT[j].i])
                if design.bodies[ab].fixed and design.bodies[bi].fixed:
                    continue
                dist = float(np.linalg.norm(A[j] - V))
                out.append((bi, self._local(design, bi, V), ab, self._local(design, ab, A[j]), dist + need, s.id, u0))
        self.keep = out

    def _moved(self, design, bodies, Y):
        us, ps = [], []
        for bi in bodies:
            for u, q in self._body_poses(design, bi, float(Y[bi, 0]), float(Y[bi, 1]), math.degrees(Y[bi, 2])):
                us.append(u)
                ps.append(q)
        return us, ps

    def _value_after(self, k, dk):
        """A drive structure's value after a cost change dk (inverts phi at barrier 0, u_sat 3)."""
        T = self.T
        s = T.structs[k]
        c = s.conf if T.knobs.use_confidence else 1.0
        if c <= 0:
            return None
        y = (T._scost[k] + dk) / c
        us = T.knobs.u_sat
        u = y if y <= us else us * math.exp((y - us) / us)
        return u * s.alloc.value

    # intent relations (place.relations): near and keep_away between two parts, as soft hinges
    def _bundle(self, design):
        try:
            from haslam.place.relations import from_brief
            bd, err = from_brief(self.board, self.brief, design.source or None)
        except Exception as e:      # noqa: BLE001 - relations are an extra
            return None, f"{type(e).__name__}: {e}"[:200]
        if bd is not None:
            # relations_vs_physics 'physics': a soft relation on a part the terms price weighs as weak
            bd.struct_parts = {self.T.uids[i]: True for i in set(self.T.inc) if self.T.uids[i]}
        return bd, err

    def _relations(self, design):
        bd = self.bundle
        out = []
        for x in bd.rels:
            if x.kind not in ("near", "keep_away") or x.a is None or x.b is None:
                continue
            if x.b.kind not in ("part", "pins") or len(x.a.parts) != 1 or len(x.b.parts) != 1:
                continue
            ua, ub = x.a.parts[0], x.b.parts[0]
            ba, bb = self.body_of.get(ua), self.body_of.get(ub)
            if ba is None or bb is None or ba == bb or (design.bodies[ba].fixed and design.bodies[bb].fixed):
                continue
            try:
                (_, ka), (_, kb) = bd.pad_sides(x)
                t = float(bd.target_mm(x))
                w = float(bd.weight(x.strength, [ua, ub], x))
            except Exception:       # noqa: BLE001 - a relation the resolver cannot size is skipped
                continue
            if bd.metric(x) != "pad":
                # a courtyard gap as a pad distance: plus how deep each side's pads sit in its courtyard
                try:
                    t += bd._inset(ua, ka) + bd._inset(ub, kb)
                except Exception:   # noqa: BLE001
                    pass
            pa = self._pad_pts(design, ba, ua, ka)
            pb = self._pad_pts(design, bb, ub, kb)
            if not len(pa) or not len(pb):
                continue
            A = design.bodies[ba].to_board(pa)
            B = design.bodies[bb].to_board(pb)
            D = np.linalg.norm(A[:, None] - B[None], axis=2)
            i, j = np.unravel_index(int(np.argmin(D)), D.shape)
            out.append((ba, _eff_loc(design.bodies[ba], pa[i]), bb, _eff_loc(design.bodies[bb], pb[j]), t,
                        1 if x.kind == "near" else -1, w, x.id))
        self.rel = out
        regs = []
        for x in bd.rels:
            if x.kind != "region" or x.place is None or getattr(x.place, "geom", None) is None:
                continue
            g = x.place.geom
            if g.is_empty or g.area <= 0:
                continue
            bs = sorted({self.body_of[u] for u in x.members if u in self.body_of
                         and not design.bodies[self.body_of[u]].fixed})
            if not bs:
                continue
            try:
                w = float(bd.weight(x.strength, list(x.members), x))
            except Exception:       # noqa: BLE001
                w = 1.0
            regs.append((g, bs, w, x.id))
        self.regions = regs

    def _pad_pts(self, design, bi, uuid, ks):
        b = design.bodies[bi]
        ref = next((r for r, u in self.parts[bi] if u == uuid), None)
        fp = next((f for f in self.board.footprints if f.uuid == uuid), None)
        if ref is None or fp is None:
            return np.zeros((0, 2))
        nums = {fp.pads[k].number for k in ks if 0 <= k < len(fp.pads)}
        pts = [(p.shape.centroid.x, p.shape.centroid.y) for p in b.pads if p.ref == ref and p.number in nums
               and not p.shape.is_empty]
        return np.array(pts, float).reshape(-1, 2)

    def relations_status(self, design):
        """{n, met} of the near / keep_away relations the relaxation holds, at the present poses."""
        reg_n = reg_met = 0
        for g, bs, _w, _id in self.regions:
            reg_n += 1
            gg = g.buffer(0.05)
            reg_met += all(gg.contains(design.bodies[b].place(design.bodies[b].outline)) for b in bs)
        if not self.rel:
            return dict(n=0, met=0, regions=reg_n, regions_met=reg_met)
        met = 0
        for a, la, b, lb, t, sg, _w, _id in self.rel:
            A = design.bodies[a].to_board([_uneff(design.bodies[a], la)])[0]
            B = design.bodies[b].to_board([_uneff(design.bodies[b], lb)])[0]
            d = float(np.linalg.norm(A - B))
            met += (d <= t + 1e-6) if sg > 0 else (d >= t - 1e-6)
        return dict(n=len(self.rel), met=int(met), regions=reg_n, regions_met=reg_met)

    # protection order
    def order_rules(self, design):
        """[((conn body, local pt), (prot body, local pt), (target body, local pt))] from the brief's protected
        connector chains, as `place.clusters.protection_order` (points: centroids of the chain pads on each part)."""
        uref = {u: r for r, u in design.uuids.items()}
        out, seen = [], set()
        for s in (self.brief or {}).get("structures", []):
            if s.get("kind") != "connector_chain" or s.get("protected") is False:
                continue
            from haslam.place.clusters import _ids, _nums
            prot = set(_ids(s.get("protection")))
            conn = s.get("connector")
            ch = []
            for m in s.get("chain", []):
                if not (isinstance(m, (list, tuple)) and m and m[0] in self.body_of):
                    continue
                bi = self.body_of[m[0]]
                nums = set(_nums(m[1] if len(m) > 1 else None))
                ref = uref.get(m[0])
                b = design.bodies[bi]
                pts = [p.shape.centroid for p in b.pads if p.ref == ref and (not nums or p.number in nums)
                       and not p.shape.is_empty]
                if not pts:
                    continue
                loc = np.array([(q.x, q.y) for q in pts]).mean(0)
                if b.side == "B":
                    loc = np.array([loc[0], -loc[1]])          # effective-local frame (relax._eff)
                ch.append((m[0], bi, loc))
            c = next(((bi, loc) for u, bi, loc in ch if u == conn), None)
            tgt = next(((bi, loc) for u, bi, loc in reversed(ch) if u != conn and u not in prot), None)
            if c is None or tgt is None:
                continue
            for u, bi, loc in ch:
                if u in prot and bi not in (c[0], tgt[0]):
                    key = (c[0], bi, tgt[0])
                    B = design.bodies
                    if key not in seen and not (B[c[0]].fixed and B[bi].fixed and B[tgt[0]].fixed):
                        seen.add(key)
                        out.append((c, (bi, loc), tgt))
        return out

    def order_violations(self, design):
        n = 0
        for (cb, cl), (pb, pl), (tb, tl) in self.order:
            C, Pp, Tt = (np.asarray(design.bodies[b].to_board([_uneff(design.bodies[b], l)])[0])
                         for b, l in ((cb, cl), (pb, pl), (tb, tl)))
            if np.linalg.norm(Pp - C) > min(np.linalg.norm(Tt - C), np.linalg.norm(Tt - Pp)):
                n += 1
        return n

    def jump_bodies(self, n_struct=JUMP_STRUCTS):
        """Movable bodies of the worst structures over U_JUMP (drive cost): coupling victims (not their aggressors),
        else every member. Candidates for the seed phase's jump escapes."""
        T = self.T
        worst = sorted((k for k, s in enumerate(T.structs) if self.util.get(s.id, 0.0) > U_JUMP),
                       key=lambda k: -T._scost[k])[:n_struct]
        out = []
        vic = {}
        for a, _la, b, _lb, _need, sid, _u in self.keep:
            vic.setdefault(sid, set()).add(a)
        for k in worst:
            s = T.structs[k]
            bs = vic.get(s.id) if s.kind == "coupling" else None
            if bs is None:
                bs = {int(self.tpart_body[i]) for i in s.members if self.tpart_body[i] >= 0}
            out += [b for b in sorted(bs) if b not in out]
        return out[:JUMP_BODIES]

    # finite-difference forces
    def fd_bodies(self):
        T = self.T
        out = set()
        for k, s in enumerate(T.structs):
            if self.util.get(s.id, 0.0) > U_FD:
                out |= {int(self.tpart_body[i]) for i in s.members if self.tpart_body[i] >= 0}
        return sorted(out)

    def gradient(self, design, X, bodies, radius):
        """d(drive total)/d(x, y, theta) for `bodies` (central differences), (len, 3)."""
        G = np.zeros((len(bodies), 3))
        for r, bi in enumerate(bodies):
            for c, h in ((0, FD_H), (1, FD_H), (2, FD_H / max(radius[bi], 0.5))):
                Y = X.copy()
                Y[bi, c] += h
                dp = self.delta(design, X, [bi], Y)
                Y[bi, c] -= 2 * h
                dm = self.delta(design, X, [bi], Y)
                G[r, c] = (dp - dm) / (2 * h)
        return G


def _eff_loc(b, loc):
    return np.array([loc[0], -loc[1]]) if b.side == "B" else np.array([loc[0], loc[1]], float)


def _uneff(b, loc):
    return (loc[0], -loc[1]) if b.side == "B" else (loc[0], loc[1])


def attach(design, log=print):
    """Build the physics bridge for `design` (after io.load) and set `design.physics`; None when the board has no
    brief structures or the terms fail to build. relax.seed / relax.relax read the attribute."""
    try:
        ph = Physics(design, log=log)
    except Exception as e:      # noqa: BLE001 - physics is an extra: never lose the run
        log(f"physics: off ({type(e).__name__}: {str(e)[:120]})")
        design.physics = None
        return None
    if not ph.T.structs and (ph.T.thermal is None or not planned_heat()):
        log("physics: off (no structures in the brief)")
        design.physics = None
        return None
    design.physics = ph
    log(f"physics: {len(ph.T.structs)} structures over {len(ph.bodies)} bodies, {len(ph.order)} protection-order "
        f"rules, built in {ph.stats['build_s']:.1f}s")
    return ph
