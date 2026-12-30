# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""ask BOARD [BOARD2 ..] KIND ..: one question about a board's copper, answered with number, unit and assumptions. No verdict.

  pads   REF..                         pads of parts: name, net, place
  drop   LOADS ..  [--net N] [--at A/B ..]   voltage at every load pad, copper loss, where it sits, current per via group, offset A minus B
         LOADS: a loads.json {net: {pad: A}} (into the copper positive), or 'NET: J2.1=28 Q1.3=-28; NET2: ..'; 'name=' may stand before either
  res    'A>B' ..                      resistance between pads or groups
  loop   'C1.1>Q1.2, Q1.3>Q2.2, Q2.3>C1.2' [--i A --t s] [--c F]   inductance of the copper of a current's whole way round, step and ring
  supply U3.6/U3.29 --cap C8=100n[,ESR[,ESL]] .. [--src 'J3.1/J3.2,R,L'] [--i A --t s]   impedance at a chip pin; droop for a current edge
  couple --at 'R2.2>U1.4, U1.3>R3.1' .. [--from PATH --i A --t s [--f Hz ..]] [--net N --dv V --tv s] [--rv ohm] [--cv F] [--cap ..]
         voltage a current (--from) and a swinging net (--net) put into a victim's loop (--at); --cap parts complete a current's way

A way (PATH) is what the current does in copper: 'from>to, from>to'; between two legs it runs inside a part. Pads REF.NUM; a group 'Q1.1+Q1.1a' or
'Q1.1*' is one node; a point of a net 'NET@x:y:F'. A leg may carry a share: 'A>B*0.5'.
With --cap, 'A / B' (blanks round the slash) names two pads of different nets: the voltage between them, or a current that finds its own way through the parts. Units: 5n, 2.2u, 20m, 100k, 1.5M.
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import os
import pickle
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
GRIDS = (0.05, 0.07, 0.1, 0.125, 0.15, 0.2, 0.25, 0.3, 0.4)
SI = dict(f=1e-15, p=1e-12, n=1e-9, u=1e-6, m=1e-3, k=1e3, K=1e3, M=1e6, G=1e9)


def num(s):
    m = re.fullmatch(r"\s*([-+]?[\d.]+(?:e[-+]?\d+)?)\s*([fpnumkKMG]?)[A-Za-z]*\s*", str(s))
    if not m:
        raise SystemExit(f"not a number: {s!r}")
    return float(m[1]) * SI.get(m[2], 1)


def show(v, unit):
    """value in engineering notation; a pair is a range"""
    if isinstance(v, (tuple, list)):
        a, b = sorted(v)
        return show(a, unit) if show(a, unit) == show(b, unit) else f"{show(a, unit)} .. {show(b, unit)}"
    if v is None:
        return "-"
    if isinstance(v, str) or not unit:
        return str(v)
    if abs(v) < 1e-20:
        return f"0 {unit}"
    if unit in ("x", "%"):
        return f"{v:.3g} {unit}"
    e = min(max(math.floor(math.log10(abs(v)) / 3 + 1e-9), -6), 2)
    return f"{v / 1000 ** e:.3g} {['a', 'f', 'p', 'n', 'u', 'm', '', 'k', 'M'][e + 6]}{unit}"


# ------------------------------------------------------------------ the board
class Board:
    def __init__(self, path):
        from haslam.board.kicad_file import load
        path = Path(path).resolve()
        pro = path.with_suffix(".kicad_pro")
        key = hashlib.sha1(path.read_bytes() + (pro.read_bytes() if pro.exists() else b"")).hexdigest()[:16]
        d = HERE / "cache" / key
        if not (d / "fills.pkl").exists():                  # KiCad's own refill, on a copy: nothing is written beside the board
            from haslam.route.critical_recheck import fills_of
            d.mkdir(parents=True, exist_ok=True)
            for p in (path, pro, path.with_suffix(".kicad_dru")):
                if p.exists():
                    shutil.copy(p, d / ("board" + p.suffix))
            fills = fills_of(str(d / "board.kicad_pcb"))
            tmp = d / f"fills.{os.getpid()}"
            tmp.write_bytes(pickle.dumps(fills))
            tmp.rename(d / "fills.pkl")
        self.fills = pickle.loads((d / "fills.pkl").read_bytes())
        self.path, self.b, self.notes = str(path), load(str(path)), []
        from haslam.board import transform
        self.pads = {}
        for f in self.b.footprints:
            for p in f.pads:
                if any(l.endswith(".Cu") for l in p.layers):
                    self.pads.setdefault(f"{f.ref}.{p.number}", []).append((*transform.pad_xy(f, p), p.net, p, f))
        xs = [q[0] for v in self.pads.values() for q in v] + [c[0] for t in self.b.tracks for c in (t.start, t.end)]
        ys = [q[1] for v in self.pads.values() for q in v] + [c[1] for t in self.b.tracks for c in (t.start, t.end)]
        for per in self.fills.values():
            for pgs in per.values():
                for g in pgs:
                    x0, y0, x1, y1 = g.bounds
                    xs += [x0, x1]
                    ys += [y0, y1]
        self.box = (min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1)
        s = self.b.stackup
        self.h = s.gaps[0] if len(s.copper) > 1 else None
        self.notes.append(f"copper {'/'.join(f'{1e3 * t:.0f}' for t in s.cu_thickness)} um, dielectric {'/'.join(f'{g:.2f}' for g in s.gaps)} mm"
                          f" er {'/'.join(map(str, s.er))} ({'from the file' if s.source == 'file' else 'ASSUMED, the file has no stackup'}), vias plated 20 um, copper at 20 C (+0.39 %/K)")

    def expand(self, token):
        """[pad names] of 'A.1+A.2' or 'A.1*'; a point stays as it is"""
        out = []
        for t in token.strip().split("+"):
            t = t.strip()
            if "@" in t:
                out.append(t)
            elif t.endswith("*"):
                hit = [k for k in self.pads if k.startswith(t[:-1]) and not k[len(t) - 1:len(t)].isdigit()]
                if not hit:
                    raise SystemExit(f"no pad {t}")
                out += hit
            elif t in self.pads:
                out.append(t)
            else:
                ref = t.rsplit(".", 1)[0]
                raise SystemExit(f"no pad {t}; {ref} has " + (", ".join(f"{k} ({v[0][2]})" for k, v in self.pads.items() if k.rsplit('.', 1)[0] == ref) or "none"))
        return out

    def net(self, token):
        t = self.expand(token)[0]
        return t.split("@")[0] if "@" in t else self.pads[t][0][2]

    def extent(self, net):
        """box around one net's copper"""
        from haslam.board.transform import place_geom
        from haslam.place.legalize import pad_shape
        at = [p for t in self.b.tracks if t.net == net for p in (t.start, t.end)]
        for _, _, n, p, f in (q for v in self.pads.values() for q in v):
            if n == net:
                x0, y0, x1, y1 = place_geom(pad_shape(p, next(l for l in p.layers if l.endswith(".Cu"))), f.x, f.y, f.rot, f.side).bounds
                at += [(x0, y0), (x1, y1)]
        for pgs in self.fills.get(net, {}).values():
            for g in pgs:
                x0, y0, x1, y1 = g.bounds
                at += [(x0, y0), (x1, y1)]
        x, y = zip(*at)
        big = 1 + max([0] + [t.width / 2 for t in self.b.tracks if t.net == net])
        return min(x) - big, min(y) - big, max(x) + big, max(y) + big

    def xy(self, token):
        t = self.expand(token)[0]
        if "@" in t:
            return tuple(map(float, t.split("@")[1].split(":")[:2]))
        return self.pads[t][0][:2]


def path(board, text):
    """[(from, to, share)] of 'A>B, C>D*0.5'"""
    legs = []
    for leg in text.split(","):
        between = re.fullmatch(r"\s*(.+?)\s+/\s+(.+?)\s*(?:\*\s*(-?[\d.]+))?\s*", leg)
        if between:                                      # from net to net, through the parts named by --cap
            legs.append((between[1], between[2], float(between[3] or 1)))
            continue
        m = re.fullmatch(r"\s*(.+?)\s*>\s*(.+?)\s*(?:\*\s*(-?[\d.]+))?\s*", leg)
        if not m:
            raise SystemExit(f"a way is 'A>B, C>D', not {leg!r}")
        a, b, k = m[1], m[2], float(m[3] or 1)
        na, nb = board.net(a), board.net(b)
        if na != nb:
            raise SystemExit(f"{a} is on {na}, {b} on {nb}: a leg runs in one net's copper; between legs the current is inside a part")
        legs.append((a, b, k))
    return legs


class Copper:
    """One raster of the board, terminals for the pads asked about, and solves on it."""

    def __init__(self, board, tokens, pitch=None, nsub=1, nets=None, margin=None, cells=50_000, least=0.1, box=None):
        from haslam.em.kicad import BoardMesh
        self.board, x0, y0, x1, y1 = board, *(box or board.box)
        if margin is not None:
            at = [q[:2] for t in tokens for k in board.expand(t) for q in ([board.xy(k)] if "@" in k else board.pads[k])]
            x0, y0 = max(x0, min(p[0] for p in at) - margin), max(y0, min(p[1] for p in at) - margin)
            x1, y1 = min(x1, max(p[0] for p in at) + margin), min(y1, max(p[1] for p in at) + margin)
        want = max(least, math.sqrt((x1 - x0) * (y1 - y0) / cells))
        self.pitch = pitch or next((p for p in GRIDS if p >= want), want)        # the same few grids, so that two boards compare
        self.window = (x0, y0, x1, y1)
        self.bm = BoardMesh(board.path, self.window, self.pitch, nsub, b=board.b, fills=board.fills, nets=nets)
        self.m, self.caps, self._net = self.bm.m, [], None
        for t in tokens:
            self.node(t)

    def node(self, token):
        names = self.board.expand(token)
        for t in names:
            if t in self.m.terminals:
                continue
            if "@" in t:
                net, at = t.split("@")
                x, y, k = at.split(":")
                self.m.terminal(t, self.bm.li[k if k.endswith(".Cu") else k + ".Cu"], xy=(float(x), float(y)), net=net)
            else:
                self.bm.pad(t)
        for t in names[1:]:
            if not any(q.a == names[0] and q.b == t for q in self.m.lumped):
                self.m.part(names[0], t)
        return names[0]

    def part(self, a, b, R, L, C):
        self.m.part(self.node(a), self.node(b), R, L, C, f"{a}/{b}")

    def pattern(self, legs):
        out = {}
        for a, b, k in legs:
            out[self.node(a)] = out.get(self.node(a), 0) + k
            out[self.node(b)] = out.get(self.node(b), 0) - k
        return out

    def solve(self, patterns, f):
        from haslam.em import solve as S
        from haslam.em.mesh import Network
        if self._net is None:
            self._net = Network(self.m)
            self._op = S.Operator(self._net)
        net, dc = self._net, self._net.R
        if f > 0:                                      # current crowded to one face of the sheet: the slab's exact factor
            from haslam.em import skin
            net.R = dc.copy()
            for o in "xy":
                k = net.layer_of_sub[net.fil[o]["s"]]
                fac = np.array([skin.correction(f, l.t * 1e-3, l.nsub) for l in self.m.layers])
                net.R[net.off[o]:net.off[o] + len(k)] *= fac[k]
        try:
            r = S.potentials_many(self.m, patterns, f, net=net, op=self._op, tol=1e-9 if f == 0 else 1e-4)
        finally:
            net.R = dc
        for v, i in r:
            if v is None:
                raise Open("current cannot get from " + "; ".join(" / ".join(d["terms"]) for d in i["open_islands"]) + f": not joined by copper within the window {tuple(round(x, 1) for x in self.window)}")
            if not i["converged"]:
                self.board.notes.append(f"WARNING: the field solve at {show(f, 'Hz')} did not converge")
        return r

    def Z(self, drive, read, f):
        """matrix [read, drive] of ohms at f; current patterns in A"""
        r = self.solve(drive, f)
        return np.array([[sum(k * v[t] for t, k in p.items()) for v, _ in r] for p in read])


class Open(Exception):
    pass


def ac_mesh(board, tokens, build):
    """build(Copper) on a window around the pads (ten times the height to the plane), the whole board where that is small or the window cuts the current off"""
    small = max(board.box[2] - board.box[0], board.box[3] - board.box[1]) < 45
    for margin in (None,) if small else (15, None):
        try:
            c = Copper(board, tokens, margin=margin)
            out = build(c)
            break
        except Open:
            if margin is None:
                raise
    board.notes.append(f"field solved on a {c.pitch:g} mm grid with every net's copper, slots and return currents; part bodies are not in it")
    return out


def high(L, grid):
    """the range a solved inductance stands for. Measured (test/conv*.py, against grids of 0.05 to 0.1 mm): it reads high, by up to 10 % or 1 nH per mm of grid"""
    return (max(0.0, L - max(0.1 * abs(L), 1e-9 * grid)), L)


def about(M, La, Lb):
    """range of a solved mutual inductance; measured likewise: 10 %, and half a percent of the two loops' own"""
    d = 0.1 * abs(M) + 0.005 * math.sqrt(abs(La * Lb))
    return (max(0.0, abs(M) - d), abs(M) + d)


# ------------------------------------------------------------------ the questions
def loads_of(board, text):
    m = re.match(r"([\w. -]+)=(?=[^:]*:|.*\.json$)", text)          # a name in front, before any net
    name, rest = (m[1], text[m.end():]) if m else (Path(text).stem if text.endswith(".json") else "", text)
    if rest.endswith(".json"):
        d = json.loads(Path(rest).read_text())
    else:
        d = {}
        for part in rest.split(";"):
            net, _, pads = part.rpartition(":")
            d[net.strip()] = {k: num(v) for k, v in (q.rsplit("=", 1) for q in pads.split())}
    for net, p in d.items():
        for t in p:
            if board.net(t) != net:
                raise SystemExit(f"{t} is on {board.net(t)}, not {net}")
        off, big = sum(p.values()), max(map(abs, p.values()))
        if abs(off) > 0.02 * big:
            raise SystemExit(f"{name}: currents of {net} do not add to zero ({off:+.3g} A left over)")
    return name, d


def drop(board, a):
    states = [(n or f"state {k + 1}", d) for k, (n, d) in enumerate(loads_of(board, t) for t in a.loads)]
    pairs = [re.split(r"\s*/\s*", t) for t in a.at or []]
    for p, q in pairs:
        if board.net(p) != board.net(q):
            raise SystemExit(f"{p} is on {board.net(p)}, {q} on {board.net(q)}: an offset is between two places of one net")
    nets = sorted({n for _, d in states for n in d if not a.net or n in a.net})
    for p, _ in pairs:
        if board.net(p) not in nets:
            raise SystemExit(f"no currents given for {board.net(p)}: no offset there")
    got, total, grids = {}, [0.0] * len(states), []
    # each net on a grid of its own, as fine as its size allows
    with cf.ThreadPoolExecutor(4) as ex:
        for q, r in zip(nets, ex.map(lambda q: one_net(board, a, q, [d.get(q) for _, d in states], [p for p in pairs if board.net(p[0]) == q]), nets)):
            got[q] = r
            grids.append(r[0])
    rows = []
    for k, (state, _) in enumerate(states):
        S = f"[{state}] " if len(states) > 1 else ""
        for q in nets:
            for label, v, u, n in got[q][1][k]:
                rows.append((S + label, v, u, n))
                if label.endswith(": copper loss"):
                    total[k] += v
        rows.append((f"{S}all nets: copper loss", total[k], "W", ""))
    board.notes.append(f"direct current solved on {min(grids):g} to {max(grids):g} mm grids; the pads named are one node each, "
                       + ("and so is every pad on the way (--solid)" if a.solid else "pads on the way count as bare copper (--solid: solder and lead bridge them, the lower limit)"))
    return rows


def one_net(board, a, q, loads, pairs):
    """(grid, rows of each load state) of one net"""
    named = dict.fromkeys(t for d in loads if d for t in d)
    # a pin drawn as several pads (1, 1a, 1b ..) of which only one is given a current: the lead joins them
    tie = {t: [t] + [k for k, v in board.pads.items() if k not in named and v[0][2] == q and re.fullmatch(re.escape(t) + "[a-z]", k)] for t in named}
    if any(len(v) > 1 for v in tie.values()):
        board.notes.append("lettered pads taken as one pin with the pad that has the current: " + ", ".join(f"{t} ({len(v)})" for t, v in tie.items() if len(v) > 1))
    tokens = ["+".join(tie[t]) for t in named] + [t for p in pairs for t in p]
    if a.solid:
        tokens += [k for k, v in board.pads.items() if v[0][2] == q]
    c = Copper(board, tokens, nets={q}, nsub=1, pitch=a.pitch, cells=100_000, least=0.05, box=board.extent(q))
    pats = []
    for d in loads:
        pat = {}
        if d:
            k = max(d, key=lambda t: abs(d[t]))
            d = dict(d)
            d[k] -= sum(d.values())
            for t, i in d.items():
                pat[c.node(t)] = pat.get(c.node(t), 0) + i
        pats.append(pat)
    live = [k for k, p in enumerate(pats) if p]
    sol = dict(zip(live, c.solve([pats[k] for k in live], 0.0)))
    net, m = c._net, c.m
    X, Y, K = [], [], []                                  # place and layer of every branch
    for o in "xy":
        f = net.fil[o]
        X.append(m.x0 + (f["i"] + (1.0 if o == "x" else 0.5)) * m.pitch)
        Y.append(m.y0 + (f["j"] + (1.0 if o == "y" else 0.5)) * m.pitch)
        K.append(net.layer_of_sub[f["s"]])
    nv = len(net.vseg)
    X, Y = np.concatenate(X + [net.vseg[:, 2] * 1e3]), np.concatenate(Y + [net.vseg[:, 3] * 1e3])
    K = np.concatenate(K + [np.full(nv, -1)])
    n = len(X)
    names = [l.name.split(".")[0] for l in m.layers]
    mine = [(k, p[0], p[1]) for k, v in board.pads.items() for p in v if p[2] == q]
    out = []
    for k, d in enumerate(loads):
        rows = []
        out.append(rows)
        if k not in sol:
            continue
        v, info = sol[k]
        I = np.real(info["I"][:n])
        P = I ** 2 * net.R[:n]
        w = P.sum()
        ref = max(d, key=lambda t: (abs(d[t]), t))
        rows.append((f"{q}: copper loss", w, "W", f"via barrels {show(P[K < 0].sum(), 'W')}"))
        volt = {t: np.real(v[c.node(t)] - v[c.node(ref)]) for t in d}
        far = max(volt, key=lambda t: abs(volt[t]))
        keep = [t for t in d if t != ref]
        if len(keep) > 8 and not a.all:
            keep = sorted(keep, key=lambda t: -abs(volt[t]))[:8]
        for t in keep:
            rows.append((f"{q}: {t} against {ref}", volt[t], "V", f"{d[t]:+.3g} A into the copper at {t}" + (" (largest)" if t == far and len(keep) > 1 else "")))
        sq = {}                                           # the 3 mm squares that lose most
        for b in np.flatnonzero(P > 0):
            key = int(X[b] // 3), int(Y[b] // 3), names[K[b]] if K[b] >= 0 else "vias"
            sq[key] = sq.get(key, 0) + P[b]
        text = []
        for (i, j, l), pw in sorted(sq.items(), key=lambda t: -t[1])[:a.top]:
            if pw < 0.03 * w:
                break
            x, y = 3 * i + 1.5, 3 * j + 1.5
            text.append(f"{100 * pw / w:.0f} % {l} ({x:.1f}, {y:.1f}) by {min(mine, key=lambda p: math.dist(p[1:3], (x, y)))[0]}")
        rows.append((f"{q}: where (3 mm squares)", "; ".join(text) or "spread, no square above 3 %", "", ""))
        groups = []                                       # vias within 2 mm of each other
        for b in range(n - nv, n):
            near = [g for g in groups if any(math.dist((X[b], Y[b]), (X[u], Y[u])) < 2 for u in g)]
            groups = [g for g in groups if g not in near] + [sum(near, []) + [b]]
        big = max(map(abs, d.values()))
        for g in sorted(groups, key=lambda g: -sum(abs(I[b]) for b in g))[:a.top]:
            tot, one = sum(abs(I[b]) for b in g), max(abs(I[b]) for b in g)
            if tot >= 0.05 * big:
                rows.append((f"{q}: via group at ({np.mean([X[b] for b in g]):.0f}, {np.mean([Y[b] for b in g]):.0f})", tot, "A", f"{len(g)} barrels, most in one {one:.3g} A"))
        for p, r in pairs:
            rows.append((f"{p} minus {r}", np.real(v[c.node(p)] - v[c.node(r)]), "V", f"on {q}"))
    return c.pitch, out


def res(board, a):
    ways = [path(board, w) for w in a.ways]
    tokens = list(dict.fromkeys(t for w in ways for x in w for t in x[:2]))
    c = Copper(board, tokens, nets={board.net(t) for t in tokens}, nsub=1, pitch=a.pitch, cells=100_000)
    pat = [c.pattern(w) for w in ways]
    Z = c.Z(pat, pat, 0.0).real
    board.notes.append(f"direct current solved on a {c.pitch:.2f} mm grid; each pad or group is one node")
    return [(text, Z[k, k], "ohm", "") for k, text in enumerate(a.ways)]


def bodies(board, legs):
    """(H of the two-pad parts between the legs, H of the other parts, words): a strip from pad to pad as wide as the pads, over the next copper
    layer (Hammerstad and Jensen). For a transistor or chip that is a rough stand-in for its lead frame."""
    from haslam.physics.kernels import lprime_hj
    out, rough, note = 0.0, 0.0, []
    for (_, b, _), (a, _, _) in zip(legs, legs[1:] + legs[:1]):
        p, q = board.expand(b)[0], board.expand(a)[0]
        ref = p.rsplit(".", 1)[0]
        if "@" in p + q or ref != q.rsplit(".", 1)[0]:
            continue
        a_, b_ = board.pads[p][0][3], board.pads[q][0][3]
        along = abs(a_.lx - b_.lx) > abs(a_.ly - b_.ly)
        turned = round(a_.lrot / 90) % 2 == 1
        ln, w = math.dist(board.xy(p), board.xy(q)), a_.size[1 if along != turned else 0]        # as wide as its pads
        L = lprime_hj(w, board.h) * ln * 1e-9
        if len([k for k in board.pads if k.rsplit(".", 1)[0] == ref]) == 2:
            out += L
            note.append(f"{ref} {show(L, 'H')}")
        else:
            wb = min(b_.size)
            L = lprime_hj(min(min(a_.size), wb), board.h) * ln * 1e-9
            rough += L
            note.append(f"{ref} between {p} and {q} {show(L, 'H')}, rough")
    return out, rough, "; ".join(note)


def edge(a, board, t="t"):
    v = getattr(a, t)
    if v:
        return num(v)
    board.notes.append("edge time NOT GIVEN: inductance taken at 100 MHz, no volts")
    return None


def loop(board, a):
    legs = path(board, a.way)
    tr = edge(a, board)
    f = 0.35 / tr if tr else 1e8
    tokens = list(dict.fromkeys(t for x in legs for t in x[:2]))

    def build(c):
        p = c.pattern(legs)
        z = c.Z([p], [p], f)[0, 0]
        return z.imag / (2 * math.pi * f), z.real, c.pitch
    L1, R1, grid = ac_mesh(board, tokens, build)
    lo, hi = high(L1, grid)
    Lb, Lr, words = bodies(board, legs)
    rows = [("loop inductance, copper", (lo, hi), "H", f"at {show(f, 'Hz')}, plane's return included; range: the grid's known error"),
            ("part bodies in the way", (Lb, Lb + Lr) if Lr else Lb, "H", (words or "none") + " (strip formula over the next layer; the same for any layout with these parts)"),
            ("resistance at that frequency", R1, "ohm", "")]
    L = (lo + Lb, hi + Lb + Lr)
    rows.append(("whole loop", L, "H", "copper and bodies; the coupling between them is not counted"))
    if tr and a.i:
        i = num(a.i)
        rows.append((f"step for {show(i, 'A')} in {show(tr, 's')}", tuple(x * i / tr for x in L), "V", "L di/dt over copper and bodies while the edge lasts"))
        if a.c:
            C = num(a.c)
            pk, fr = [], []
            for x in L:
                w = 1 / math.sqrt(x * C)
                after = i * math.sqrt(x / C) * abs(math.sin(w * tr / 2) / (w * tr / 2))
                pk.append(max(x * i / tr * (1 - math.cos(min(w * tr, math.pi))), after))
                fr.append(w / 2 / math.pi)
            rows += [(f"ringing with {show(C, 'F')}", tuple(fr), "Hz", ""), ("peak of the ringing", tuple(pk), "V", "above the settled value, no damping counted: an upper bound")]
        else:
            board.notes.append("no --c (switch-node or pin capacitance): no ringing frequency or peak")
    return rows


def caps_of(board, texts, rail, ground, closed=True):
    """[(ref, pad on the rail, pad on ground, C, ESR, ESL)] of 'C8=100n,5m,0.4n'"""
    out = []
    for t in texts or []:
        ref, _, v = t.partition("=")
        v = [num(x) for x in v.split(",") if x]
        if not v:
            raise SystemExit(f"--cap {ref}=VALUE[,ESR[,ESL]]")
        pads = [k for k in board.pads if k.rsplit(".", 1)[0] == ref]
        p, g = [k for k in pads if rail is None and board.net(k) not in ground or board.net(k) == rail], [k for k in pads if board.net(k) in ground]
        if not p or not g:
            raise SystemExit(f"{ref} is not between {rail} and {ground}: " + ", ".join(f"{k} {board.net(k)}" for k in pads))
        if len(v) < 2:
            board.notes.append(f"{ref}: ESR NOT GIVEN, taken as 0 (resonances then read too sharp)")
        L = v[2] if len(v) > 2 else bodies(board, [(g[0], p[0], 1), (g[0], g[0], 1)][:1])[0]
        if len(v) <= 2:
            board.notes.append(f"{ref}: ESL NOT GIVEN, its body taken as {show(L, 'H')} (strip formula)")
        out.append((ref, p[0], g[0], v[0], v[1] if len(v) > 1 else 0.0, L))
    return out


def supply(board, a):
    up, ug = re.split(r"\s*/\s*", a.pin)
    rail, gnd = board.net(up), board.net(ug)
    caps = caps_of(board, a.cap, rail, {gnd})
    if a.src:
        w, r, l = a.src.split(",")
        p, g = re.split(r"\s*/\s*", w)
        caps.append((f"source {p}", p, g, math.inf, num(r), num(l)))
    if not caps:
        raise SystemExit("name at least one --cap or --src")
    board.notes.append("capacitances as given: loss under DC bias is not applied; the chip's package and die are not included")
    tokens = [up, ug] + [t for c in caps for t in c[1:3]]
    tr = edge(a, board) if a.i else None
    knee = 0.35 / tr if tr else 1e8
    fs = sorted({1e6, knee} if knee > 3e6 else {1e6, 1e7, knee})

    def build(c):
        pat = [c.pattern([(p, up, 1), (ug, g, 1)]) for _, p, g, *_ in caps]
        return [c.Z(pat, pat, f) for f in fs]
    Zc = ac_mesh(board, tokens, build)
    n = len(caps)
    Rf, Lf = np.array([z.real for z in Zc]), np.array([z.imag / (2 * math.pi * f) for z, f in zip(Zc, fs)])

    def at(f):
        x = np.log(np.clip(f, fs[0], fs[-1]))
        k = min(np.searchsorted(np.log(fs), x, side="right"), len(fs) - 1)
        t = (x - math.log(fs[k - 1])) / math.log(fs[k] / fs[k - 1])
        R, L = (1 - t) * Rf[k - 1] + t * Rf[k], (1 - t) * Lf[k - 1] + t * Lf[k]
        w = 2 * math.pi * f
        A = R + 1j * w * L + np.diag([r + 1j * w * l + (0 if c == math.inf else 1 / (1j * w * c)) for *_, c, r, l in caps])
        return 1 / np.linalg.solve(A, np.ones(n)).sum()
    L = Lf[fs.index(knee)]
    rows = [(f"{c[0]} to {up}/{ug}: copper loop", L[k, k], "H", f"{c[1]}, {c[2]}; body {show(c[5], 'H')} more") for k, c in enumerate(caps)]
    Le = L + np.diag([c[5] for c in caps])
    y = np.linalg.solve(Le, np.ones(n))
    rows.append(("inductance seen at the pin, all together", 1 / y.sum(), "H", "with the bodies; the grid reads up to 10 % or 0.1 to 0.2 nH high"))
    if n > 1:
        rows.append(("share of a fast edge", ", ".join(f"{c[0]} {100 * s:.0f} %" for c, s in zip(caps, y / y.sum())), "", ""))
    for f in (1e6, 3e6, 1e7, 3e7, 1e8, 3e8):
        rows.append((f"impedance at {show(f, 'Hz')}", abs(at(f)), "ohm", ""))
    if a.i and tr:
        i0 = num(a.i)
        rows.append((f"droop for {show(i0, 'A')} in {show(tr, 's')}", droop(Le, Rf[fs.index(knee)] + np.diag([c[4] for c in caps]), np.array([c[3] for c in caps]), i0, tr, 20 * tr), "V",
                     "largest within 20 edge times, at the chip's pins"))
    else:
        board.notes.append("no --i and --t (current edge of the chip): no droop in volts")
    return rows


def droop(L, R, C, i0, tr, T, steps=4000):
    """largest fall of the pin when its current ramps to i0 in tr: implicit steps of the coupled branches"""
    n, dt = len(C), T / steps
    i, q, worst = np.zeros(n), np.zeros(n), 0.0
    A = np.zeros((n + 1, n + 1))
    A[:n, :n] = L / dt + R + np.diag(dt / C)
    A[:n, n] = -1
    A[n, :n] = 1
    B = np.linalg.inv(A)
    for k in range(steps):
        now = i0 * min(1.0, (k + 1) * dt / tr)
        x = B @ np.append(L @ i / dt - q / C, now)          # L di/dt + R i + q/C = V, the fall at the pin
        i, V = x[:n], x[n]
        q = q + dt * i
        worst = max(worst, V)
    return float(worst)


def couple(board, a):
    vic = [path(board, w) for w in a.at]
    src = path(board, a.src) if a.src else None
    if not src and not a.net:
        raise SystemExit("name what disturbs: --from PATH (a current) and/or --net NET (a swing)")
    tokens = list(dict.fromkeys(t for w in vic + ([src] if src else []) for x in w for t in x[:2]))
    ground = {board.net(t) for t in tokens if board.net(t).upper().endswith("GND")} | set(a.ground or [])
    caps = caps_of(board, a.cap, None, ground) if a.cap else []
    tokens += [t for c in caps for t in c[1:3]]
    tr = num(a.t) if a.t else None
    i0 = num(a.i) if a.i else None
    if src and not (tr and i0):
        board.notes.append("current or edge time NOT GIVEN: ohms and henries only")
    f = 0.35 / tr if tr else 1e8
    rv, cv = num(a.rv) if a.rv else None, num(a.cv) if a.cv else 0.0
    freqs = [num(x) for x in a.f or []]
    rows = []

    def build(c):
        for _, p, g, C, R, L in caps:
            c.part(p, g, R, L, C)
        read = [c.pattern(w) for w in vic]
        out = {}
        if src:
            for q in freqs:
                out[q] = c.Z([c.pattern(src)], read, q)[:, 0]
            every = [c.pattern(src)] + read
            own = c.Z(every, every, f)
            out[f] = own[1:, 0]
            out["own"] = np.abs(own.diagonal().imag) / (2 * math.pi * f)
        if a.net:
            from haslam.excite.capacitive import stack_of
            from haslam.em.static import Electrostatic
            es = Electrostatic(c.m, *stack_of(c.bm, board.b.stackup))
            names = list(dict.fromkeys([a.net] + [board.net(w[0][0]) for w in vic]))
            out["C"] = es.capacitance(names)[0]
        return out
    Z = ac_mesh(board, tokens + ([next(k for k in board.pads if board.net(k) == a.net)] if a.net else []), build)
    for k, (w, text) in enumerate(zip(vic, a.at)):
        T = f"{text}: " if len(vic) > 1 else ""
        n = board.net(w[0][0])
        self_c = Z["C"][n][n] if a.net else 0.0
        tot = cv + self_c
        if src:
            M = about(Z[f][k].imag / (2 * math.pi * f), Z["own"][0], Z["own"][k + 1])
            rows.append((T + "mutual inductance", M, "H", f"at {show(f, 'Hz')}" + (", parts named included" if caps else "")))
            if tr and i0:
                v = [m * i0 / tr for m in M]
                rows.append((T + f"induced while {show(i0, 'A')} changes in {show(tr, 's')}", v, "V", "in series in the victim's loop, no filter counted"))
                if rv and tot:
                    rows.append((T + "the same at the pin", [x * (1 - math.exp(-tr / (rv * tot))) for x in v], "V", f"behind {show(rv, 'ohm')} into {show(tot, 'F')}"))
            for q in freqs:
                z = abs(Z[q][k])
                rows.append((T + f"transfer impedance at {show(q, 'Hz')}", z, "ohm", ""))
                if i0:
                    rows.append((T + f"for {show(i0, 'A')} at {show(q, 'Hz')}", z * i0, "V", "same measure as the current given (peak, peak to peak)"))
        if a.net and n != a.net:
            Cm = -Z["C"][a.net].get(n, 0.0)
            rows.append((T + f"capacitance {a.net} to {n}", Cm, "F", f"{n} to everything {show(self_c, 'F')}"))
            if a.dv:
                dv, t = num(a.dv), num(a.tv or a.t or 0) or None
                free = Cm / tot * dv
                if rv and t:
                    rows.append((T + f"picked up from {show(dv, 'V')} in {show(t, 's')}", rv * Cm * dv / t * (1 - math.exp(-t / (rv * tot))), "V", f"node of {show(rv, 'ohm')} and {show(tot, 'F')}, by the electric field"))
                else:
                    rows.append((T + f"picked up from {show(dv, 'V')}", free, "V", f"node resistance or edge time NOT GIVEN: as if nothing but {show(tot, 'F')} held it (upper bound)"))
    if not a.rv:
        board.notes.append("victim's resistance NOT GIVEN (--rv)")
    if not a.cv:
        board.notes.append("no capacitor at the victim given (--cv): only the copper's own capacitance holds it" if a.net else "no capacitor at the victim given (--cv)")
    if src and a.net:
        board.notes.append("field and current pickup have no common sign here: at worst they add")
    board.notes.append("stray field of inductors and other parts is not included, only currents in copper")
    return rows


def pads(board, a):
    return [(k, f"{q[2] or '-'}  ({q[0]:.2f}, {q[1]:.2f}) {'back' if q[4].side in ('B', 'back', 'bottom') else 'front'}", "", "") for k, v in board.pads.items() for q in v
            if k.rsplit(".", 1)[0] in a.refs or q[2] in a.refs]


def answer(file, args):
    t = time.time()
    b = Board(file)
    try:
        rows = globals()[args.kind](b, args)
    except Open as e:
        rows = [("no answer", str(e), "", "")]
    clean = lambda v: str(v) if isinstance(v, str) else tuple(map(float, v)) if isinstance(v, (tuple, list)) else v if v is None or isinstance(v, str) else float(v)
    return [(l, clean(v), u, n) for l, v, u, n in rows], list(dict.fromkeys(b.notes)), time.time() - t


def main():
    argv = sys.argv[1:]
    boards = []
    while argv and argv[0].endswith(".kicad_pcb"):
        boards.append(argv.pop(0))
    ap = argparse.ArgumentParser(prog="ask BOARD [BOARD2 ..]", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true")
    sub = ap.add_subparsers(dest="kind", required=True)
    s = sub.add_parser("pads")
    s.add_argument("refs", nargs="+")
    s = sub.add_parser("drop")
    s.add_argument("loads", nargs="+")
    s.add_argument("--net", action="append")
    s.add_argument("--at", action="append")
    s.add_argument("--top", type=int, default=5)
    s.add_argument("--all", action="store_true")
    s.add_argument("--solid", action="store_true")
    s.add_argument("--pitch", type=float)
    s = sub.add_parser("res")
    s.add_argument("ways", nargs="+")
    s.add_argument("--pitch", type=float)
    s = sub.add_parser("loop")
    s.add_argument("way")
    for k in ("--i", "--t", "--c"):
        s.add_argument(k)
    s = sub.add_parser("supply")
    s.add_argument("pin")
    s.add_argument("--cap", action="append")
    for k in ("--src", "--i", "--t"):
        s.add_argument(k)
    s = sub.add_parser("couple")
    s.add_argument("--at", action="append", required=True)
    s.add_argument("--from", dest="src")
    s.add_argument("--f", action="append")
    s.add_argument("--cap", action="append")
    s.add_argument("--ground", action="append")
    for k in ("--i", "--t", "--net", "--dv", "--tv", "--rv", "--cv"):
        s.add_argument(k)
    a = ap.parse_args(argv)
    if not boards:
        raise SystemExit("name a .kicad_pcb first")
    if len(boards) == 1:
        got = [answer(boards[0], a)]
    else:
        with cf.ProcessPoolExecutor(min(2, len(boards))) as ex:
            got = list(ex.map(answer, boards, [a] * len(boards)))
    if a.json:
        print(json.dumps([dict(board=b, rows=r, assumptions=n, seconds=round(t, 1)) for b, (r, n, t) in zip(boards, got)], indent=1))
        return
    if len(boards) == 1:
        for l, v, u, n in got[0][0]:
            print(f"{l}: {show(v, u)}" + (f"   ({n})" if n else ""))
    else:
        for k, b in enumerate(boards):
            print(f"{chr(65 + k)} = {b}")
        labels = list(dict.fromkeys(l for r, _, _ in got for l, *_ in r))
        for l in labels:
            hit = [next((x for x in r if x[0] == l), None) for r, _, _ in got]
            one = next(x for x in hit if x)
            vals = [show(x[1], x[2]) if x else "-" for x in hit]
            tail = ""
            if len(hit) == 2 and all(hit) and one[2]:
                p, q = (np.mean(x[1]) for x in hit)
                if p and q and p * q > 0:
                    tail = f"   B/A {q / p:.2f}"
                    if isinstance(hit[0][1], float):
                        tail += f", B-A {show(q - p, one[2])}"
            same = len({x[3] for x in hit if x}) == 1
            print(f"{l}: " + " | ".join(vals) + tail + (f"   ({one[3]})" if one[3] and same else "   (" + " | ".join(x[3] if x else "-" for x in hit) + ")" if any(x and x[3] for x in hit) else ""))
    notes = [list(n) for _, n, _ in got]
    print("assumed: " + "\n         ".join(notes[0]))
    for k, n in enumerate(notes[1:]):
        for x in n:
            if x not in notes[0]:
                print(f"         {chr(66 + k)}: {x}")
    print(f"({max(t for *_, t in got):.0f} s)")


if __name__ == "__main__":
    main()
