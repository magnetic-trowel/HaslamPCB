# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which nets KiCad's custom rules tell apart (haslam.route.constraints groups nets into routing classes by it).

A routing class holds one clearance to every other class, so two nets may share a class only when every custom
rule treats them alike against every partner. A rule that names two nets
(A.NetName == 'X' && B.NetName == 'Y') says nothing about X alone: evaluated for one item without a partner it is
false for every net, X stayed with the nets it was grouped with, and the 0.6 mm the rule asks between X and Y was
never written to the router (obd-solar: 55 net pairs held at 0.15 mm).

`split(board, nets, ...)` gives each net a key; nets with equal keys are alike. Two kinds of rule:

- A condition that reads only the items' nets, net classes and layer (and where they lie, which the resolution tries
  both ways: rules.strictest) is decided for every pair of nets and layer before routing. What such rules ask of a pair is the fold of the matching ones in file order, and a net's row of
  those against every other net is its key. A thousand net-by-net rules therefore split the nets by what the rules
  ask, not by which rule asks it: nets whose rows are equal stay together however many rules name them.
- Any other condition that names a net (with a pad's footprint, an item type) is reduced to what is left
  of it once the net is known; nets that leave the same remainder stay together.

Rules that name no net cannot tell nets of one net class apart and only delimit the first kind's folds, because a
later rule replaces an earlier one.
"""
import itertools

import numpy as np

from . import rules as R

# the constraints of a pair of items the routing plan reads (the physical ones: KiCad tests them beside the electrical)
PAIR_TYPES = ("clearance", "hole_clearance", "hole_to_hole", "diff_pair_gap", "edge_clearance", "physical_clearance",
              "physical_hole_clearance")
_NET_KEYS = {"net"}
_CLASS_KEYS = {"netclass", "constituents"}
_COUPLED = "iscoupleddiffpair"      # a pair's own relation: the plan asks for coupled and uncoupled pairs apart


def _sides(node, out):
    """The items ('A', 'B', 'AB', ...) a condition's node names."""
    if isinstance(node, (tuple, list)):
        if node and node[0] in ("prop", "call") and len(node) > 2:
            out.add(str(node[1]).upper())
        for x in node[1:]:
            _sides(x, out)
    return out


def _leaf(node):
    """(side, reads the net, reads the layer) of a test on the net, net class or layer of one item; None for any
    other node."""
    if node[0] not in ("cmp", "call"):
        return None
    sides = _sides(node, set())
    if len(sides) != 1 or next(iter(sides)) not in ("A", "B"):
        return None
    reads = set()
    if not R._reads(node, reads):
        return None
    items = {k for t, k in reads if t == "item"}
    ctx = {k for t, k in reads if t == "ctx"}
    if not items <= _NET_KEYS | _CLASS_KEYS or not ctx <= {"layer"}:
        return None
    return next(iter(sides)), bool(items & _NET_KEYS), "layer" in ctx


def _net_relation(node):
    """True for a comparison of the two items' nets with each other: one answer for every pair of different nets."""
    if node[0] != "cmp" or node[2][0] != "prop" or node[3][0] != "prop":
        return False
    keys = [R._PROPS.get(x[2].lower(), x[2].lower()) for x in (node[2], node[3])]
    return keys == ["net", "net"] and {str(x[1]).upper() for x in (node[2], node[3])} == {"A", "B"}


def names_net(node):
    """Whether a condition tests the net of an item (other than against the other item's net)."""
    if not isinstance(node, (tuple, list)) or not node:
        return False
    if node[0] in ("cmp", "call"):
        if _net_relation(node) or (node[0] == "call" and node[2].lower() == _COUPLED):
            return False
        lf = _leaf(node)
        if lf is not None:
            return lf[1]
    if node[0] == "prop":
        return R._PROPS.get(node[2].lower(), node[2].lower()) == "net"
    return any(names_net(x) for x in node[1:])


def _of_pass(node):
    """True for a function of where an item lies (an area, a courtyard, a group): not known before routing, so
    rules.strictest resolves each pair twice, with every such test false and with every one true."""
    return node[0] == "call" and node[2].lower() in R._FN_GEOMETRIC and str(node[1]).upper() in ("A", "B")


class _Tests:
    """The distinct tests of one item (its net, net class or layer) in a board's conditions, each written once as a
    test of A, and conditions compiled to them."""

    def __init__(self):
        self.nodes, self.index = [], {}
        self.net, self.layer = [], []       # whether test i reads the net, the layer

    def add(self, node, reads_net, reads_layer):
        node = _as_a(node)
        k = repr(node)
        i = self.index.get(k)
        if i is None:
            i = self.index[k] = len(self.nodes)
            self.nodes.append(node)
            self.net.append(reads_net)
            self.layer.append(reads_layer)
        return i

    def compile(self, node):
        """`node` over test indices, or None when more than the nets, net classes and layer decide it."""
        k = node[0]
        if k in ("and", "or"):
            # chains of a thousand alternatives are left-deep: walk them, don't recurse
            parts, n = [], node
            while n[0] == k:
                parts.append(n[2])
                n = n[1]
            parts = [self.compile(x) for x in [n, *reversed(parts)]]
            return None if any(x is None for x in parts) else (k, parts)
        if k == "not":
            x = self.compile(node[1])
            return None if x is None else ("not", x)
        if k == "num":
            return ("const", node[1] != 0)
        if _net_relation(node):
            return ("const", node[1] == "!=")
        if _of_pass(node):
            return ("pass",)
        lf = _leaf(node)
        return None if lf is None else ("test", lf[0], self.add(node, lf[1], lf[2]))

    def answers(self, board, item, layer):
        return [R.truth(R.ev(n, R.Ctx(item, item, layer, "", False, board))) for n in self.nodes]


def _over_pairs(node, ans, geometric):
    """A compiled condition for every ordered pair of items at once: a test of A is a column, of B a row.
    ans: (item, test) -> bool; geometric: what the tests of where an item lies say (_of_pass)."""
    k = node[0]
    if k in ("and", "or"):
        f = np.logical_and if k == "and" else np.logical_or
        out = None
        for x in sorted((_over_pairs(x, ans, geometric) for x in node[1]), key=np.size):
            out = x if out is None else f(out, x)
        return out
    if k == "not":
        return ~_over_pairs(node[1], ans, geometric)
    if k in ("const", "pass"):
        return np.full((1, 1), geometric if k == "pass" else node[1])
    v = ans[:, node[2]]
    return v[:, None] if node[1] == "A" else v[None, :]


def _any(node, what):
    """Whether `what` holds for a leaf of a compiled condition."""
    if node[0] in ("and", "or"):
        return any(_any(x, what) for x in node[1])
    return _any(node[1], what) if node[0] == "not" else what(node)


def _remainder(board, node, side, item):
    """`node` with every test of `item`'s net, type and footprint (as item `side`) decided: True, False or what is
    left. Two nets with equal remainders are alike to the rule."""
    k = node[0]
    if k in ("and", "or"):
        x, y = (_remainder(board, n, side, item) for n in node[1:3])
        stop = k == "or"
        if x is stop or y is stop:
            return stop
        if isinstance(x, bool):
            return y
        if isinstance(y, bool):
            return x
        return (k, x, y)
    if k == "not":
        x = _remainder(board, node[1], side, item)
        return (not x) if isinstance(x, bool) else ("not", x)
    if k in ("cmp", "call") and not _net_relation(node) and _sides(node, set()) == {side}:
        reads = set()
        if R._reads(node, reads) and {t for t, _ in reads} <= {"item"} and \
                {key for _, key in reads} <= _NET_KEYS | {"type", "ref", "lib"}:
            return R.truth(R.ev(node, R.Ctx(item, item, None, "", False, board)))
        if any(key == "net" for t, key in reads if t == "item"):
            return ("net", item["net"], repr(node))
    return repr(node)


def split(board, nets, item, copper, types=PAIR_TYPES):
    """{net: key}: nets with equal keys (and equal net class, widths and vias, which the caller compares) are treated
    alike by every custom rule of `board` with a constraint of `types`, against every partner. `item(net, kind)`:
    the net's 'track' or 'via' as a rules item."""
    rules = [r for r in board.rules if r.source == "custom" and any(c.type in types for c in r.constraints)]
    naming = {id(r) for r in rules if r.condition is not None and names_net(r.condition)}
    if not nets or not naming:
        return {n: () for n in nets}
    tests = _Tests()
    compiled = {id(r): tests.compile(r.condition) for r in rules if id(r) in naming}
    mixed = [r for r in rules if id(r) in naming and compiled[id(r)] is None]
    tracks = {n: item(n, "track") for n in nets}
    # nets with the same net class and the same answer to every net test are one item; the mixed conditions' net
    # tests need no index of their own: a remainder is compared as it is
    layers = list(copper)
    answers = {n: tests.answers(board, tracks[n], layers[0]) for n in nets}
    left = {}
    for n in nets:
        its = (tracks[n], item(n, "via")) if mixed else ()
        left[n] = tuple(repr(_remainder(board, r.condition, s, it)) for r in mixed for s in "AB" for it in its)
    facts, member, reps = {}, {}, []
    # a diff_pair_gap binds a net to its complement only: what such a rule asks of any other pair splits nothing
    gaps = any(c.type == "diff_pair_gap" for r in rules if id(r) in naming for c in r.constraints)
    mate = {n: R.complement_net(n) for n in nets} if gaps else {}
    for n in nets:
        f = (tracks[n]["netclass"], tuple(answers[n]), left[n], tuple(answers.get(mate.get(n)) or ()))
        if f not in facts:
            facts[f] = len(reps)
            reps.append(n)
        member[n] = facts[f]
    m = len(reps)
    ans = {l: np.array([tests.answers(board, tracks[n], l) if any(tests.layer) else answers[n] for n in reps], bool)
           .reshape(m, -1) for l in layers}
    hits = {}
    pairs = np.array([i * m + member[mate[n]] for i, n in enumerate(reps) if mate.get(n) in member], np.int64)

    by_layer = {i: c is not None and _any(c, lambda x: x[0] == "test" and tests.layer[x[2]]) for i, c in compiled.items()}
    by_pass = {i: c is not None and _any(c, lambda x: x[0] == "pass") for i, c in compiled.items()}

    def hit(r, l, geometric):
        i = id(r)
        k = (i, l if by_layer[i] else None, geometric and by_pass[i])
        if k not in hits:
            t = _over_pairs(compiled[i], ans[l], geometric)
            hits[k] = np.flatnonzero(np.broadcast_to(t | t.T, (m, m)))      # conditions hold for A,B or B,A
        return hits[k]

    # ---- codes[x, y] names the fold of what the rules decided per pair ask of x and y, one array per constraint
    # type, layer and run of rules
    rows = [[left[n]] for n in reps]
    for ctype in types:
        of_type = [(r, [c for c in r.constraints if c.type == ctype]) for r in rules]
        of_type = [(r, cons) for r, cons in of_type if cons]
        passes = (False, True) if any(by_pass.get(id(r)) for r, _ in of_type) else (False,)
        for l, geometric in itertools.product(layers, passes):
            code, seen, asked = np.zeros(m * m, np.int64), {(None, None): 0}, [(None, None)]
            dirty = False
            for r, cons in [*of_type, (None, ())]:
                if r is None or compiled.get(id(r)) is None:
                    if dirty:           # another rule may replace what these ask: the run ends here
                        for i, row in enumerate(code.reshape(m, m)):
                            rows[i].append(row.max() if ctype == "diff_pair_gap" else row.tobytes())
                        code, dirty = np.zeros(m * m, np.int64), False
                    continue
                if r.layers is not None and not r.layers(l):
                    continue
                at = hit(r, l, geometric)
                if ctype == "diff_pair_gap":
                    at = np.intersect1d(at, pairs)
                if not at.size:
                    continue
                for c in cons:
                    olds, inv = np.unique(code[at], return_inverse=True)
                    new = []
                    for old in olds:
                        # the plan reads a pair's minimum; a constraint without one leaves it as it was
                        now = (c.min if c.min is not None else asked[old][0], r.severity)
                        if now not in seen:
                            seen[now] = len(asked)
                            asked.append(now)
                        new.append(seen[now])
                    code[at] = np.array(new, np.int64)[inv]
                    dirty = True
    ids = {}
    key = [ids.setdefault(tuple(row), len(ids)) for row in rows]
    return {n: (key[member[n]],) for n in nets}


def _as_a(node):
    """A test of one item written as a test of A."""
    if isinstance(node, tuple) and node:
        if node[0] in ("prop", "call"):
            return (node[0], "A", node[2], *(_as_a(x) for x in node[3:]))
        return tuple(_as_a(x) for x in node)
    return [_as_a(x) for x in node] if isinstance(node, list) else node
