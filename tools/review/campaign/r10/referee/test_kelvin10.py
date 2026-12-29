# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Enumerate graph identifiability independently of the electrode-cut witness."""
from fractions import Fraction
from itertools import combinations
from random import Random
from types import SimpleNamespace as N
from dataclasses import dataclass
import unittest
import shapely as sh

import kelvin10 as k


def connected(edges, subset):
    # Contract every available edge in this induced subgraph.
    pieces = {i:{i} for i in subset}
    for i,j in edges:
        if i not in pieces or j not in pieces:
            continue
        block = pieces[i] | pieces[j]
        for v in block:
            pieces[v] = block
    return bool(pieces) and all(set(subset) == p for p in pieces.values())


def partitions(vertices, edges):
    # A connected bipartition supporting a transfer produces a nonzero
    # response for sufficiently weak conductances across it. Conversely, the
    # two-forest expansion cannot have a nonzero term without such a cut.
    n = len(vertices)
    return [side for bits in range(1,(1<<(n-1))) if
            connected(edges,side:={j for j in range(n-1) if bits & (1<<j)})
            and connected(edges,vertices-side)]


def graph(vertices, edges):
    g = {j:set() for j in vertices}
    for i,j in edges:
        g[i].add(j)
        g[j].add(i)
    return g


def exhaustive():
    counts = dict(connected=0,tests=0,exact_zero=0,proved=0)
    for n in range(2,6):
        vertices = set(range(n))
        pairs = list(combinations(sorted(vertices),2))
        for mask in range(1,1<<len(pairs)):
            edges = [e for i,e in enumerate(pairs) if mask&(1<<i)]
            if not connected(edges,vertices):
                continue
            counts["connected"] += 1
            cuts = partitions(vertices,edges)
            g = graph(vertices,edges)
            for drive in pairs:
                source = [c for c in cuts if len(set(drive)&c)==1]
                for probe in pairs:
                    independent_zero = all(len(set(probe)&c)!=1 for c in source)
                    actual = k.graph_witness(g,set(drive),probe)["proved"]
                    counts["tests"] += 1
                    counts["exact_zero"] += independent_zero
                    counts["proved"] += actual
                    if actual and not independent_zero:
                        raise AssertionError((n,edges,drive,probe))
    return counts


def exact(n, conductors, currents):
    # Rational Dirichlet solve with node n-1 grounded.
    a = [[Fraction(0) for _ in range(n)] for _ in range(n-1)]
    for (i,j),conductance in conductors.items():
        a[i][i] += conductance
        if j < n-1:
            a[j][j] += conductance
            a[i][j] -= conductance
            a[j][i] -= conductance
    for i,row in enumerate(a):
        row[-1] = Fraction(currents.get(i,0))
    for i,row in enumerate(a):
        divisor = row[i]
        assert divisor > 0
        a[i] = [v/divisor for v in row]
        for j,c in enumerate(a):
            if i != j and c[i]:
                a[j] = [u-c[i]*v for u,v in zip(c,a[i])]
    return [r[-1] for r in a]+[Fraction(0)]


def random_networks():
    rnd = Random(4701)
    counts = dict(tests=0,proved=0,equal=0)
    for _ in range(380):
        n = rnd.randrange(3,15)
        vertices = set(range(n))
        edges = {(rnd.randrange(i),i):rnd.randrange(1,40) for i in range(1,n)}
        for i,j in combinations(range(n),2):
            if rnd.random() < .08:
                edges[i,j] = rnd.randrange(1,40)
        g = graph(vertices,edges)
        current = {v:rnd.randrange(-2,3) for v in rnd.sample(range(n-1),rnd.randrange(1,n))}
        if not any(current.values()):
            current[0] = 1
        current[n-1] = -sum(current.values())
        driven = {v for v,x in current.items() if x}
        potentials = exact(n,edges,current)
        for pair in combinations(range(n),2):
            actual = k.graph_witness(g,driven,pair)["proved"]
            equal = potentials[pair[0]] == potentials[pair[1]]
            counts["tests"] += 1
            counts["proved"] += actual
            counts["equal"] += equal
            if actual and not equal:
                raise AssertionError((edges,current,pair))
    return counts


@dataclass(frozen=True)
class Sheet:
    metal: object
    contacts: tuple


@dataclass(frozen=True)
class Contact:
    name: str
    shape: object


def cases():
    c = lambda name,x,y:Contact(name,sh.box(x-.5,y-.5,x+.5,y+.5))
    supply,bond,probe = c("s",-3,0), c("a",0,0), c("v",3,0)
    inj,pair = {"s":1,"a":-1},("v","a")
    copper = sh.box(-3,-.25,3,.25)
    cs = (supply,bond,probe)
    clean = Sheet(copper,cs)
    baseline = k.checks([clean],[],inj,pair)
    assert all(z["proved"] for z in baseline.values())
    passive = Sheet(sh.union_all([copper,sh.box(2,-2,2.25,2)]),cs+(c("sibling",2,2),))
    assert k.checks([passive],[],inj,pair)["nominal"]["proved"]
    assert not k.checks([passive],[],dict(inj,s=1.-2.**-52,sibling=2.**-52),pair)["nominal"]["proved"]
    # A continuous path just outside the landing, even 1 nm, invalidates equality.
    for y,nominal,envelope in ((.5+1e-6,False,False),(.5,True,False),(.5-1e-6,True,False),(.499,True,True)):
        sheet = Sheet(sh.box(-3,-.24,3,y),cs)
        result = k.checks([sheet],[],inj,pair)
        assert (result["nominal"]["proved"],result["database_diagonal"]["proved"]) == (nominal,envelope), (y,result)
    # Narrowing a contact keeps copper underneath. It exposes finite pad spreading.
    assert not k.checks(k.finite_contact([clean],{"a"},.8),[],inj,pair)["nominal"]["proved"]
    v1,v2 = c("l1",-1.5,0),c("l2",1.5,0)
    a,b = c("b1",-1.5,0),c("b2",1.5,0)
    below = Sheet(sh.box(-1.5,-.1,1.5,.1),(a,b))
    up = Sheet(copper,cs+(v1,v2))
    via = [N(a="l1",b="b1",ohm=.02),N(a="l2",b="b2",ohm=.05)]
    assert not k.checks([up,below],via,inj,pair)["nominal"]["proved"]
    assert k.checks([up,below],via[:1],inj,pair)["nominal"]["proved"]
    # A disconnected sense land cannot be certified through an empty passive set.
    try:
        k.checks([Sheet(sh.box(-3,-.1,0,.1),cs)],[],inj,pair)
        raise AssertionError("open should fail")
    except ValueError as e:
        assert "disconnected" in str(e)



class KelvinChecks(unittest.TestCase):
    def test_every_connected_graph_with_up_to_five_nodes(self):
        counts = exhaustive()
        self.assertEqual(counts,dict(connected=771,tests=74205,exact_zero=10566,proved=10566))

    def test_no_false_certificate_under_rational_multi_injection(self):
        counts = random_networks()
        self.assertGreater(counts["proved"],0)
        self.assertGreater(counts["equal"],counts["proved"])

    def test_positive_area_bypass_barrel_detour_and_open(self):
        cases()

    def test_aliased_terminals_are_labeled_explicitly(self):
        def at(name,x):
            return Contact(name,sh.box(x-.5,-.5,x+.5,.5))
        sheet = Sheet(sh.box(-3,-.25,3,.25),(at("A",0),at("V",.9),at("B",-2)))
        q = k.checks([sheet],[],{"A":1,"B":-1},("A","V"))
        self.assertEqual(q["nominal"]["reason"],"same ideal electrode")

    def test_balanced_subcircuits_do_not_imply_unconditional_equality(self):
        # Separate balanced drives can accidentally leave the central link
        # current-free. Varying one load invalidates that observation.
        links = {(0,1):1,(1,2):7,(2,3):1}
        g = graph(set(range(4)),links)
        current = {0:1,1:-1,2:1,3:-1}
        values = exact(4,links,current)
        self.assertEqual(values[1],values[2])
        self.assertFalse(k.graph_witness(g,set(current),(1,2))["proved"])
        self.assertNotEqual(*exact(4,links,{0:1,3:-1})[1:3])


if __name__ == "__main__":
    unittest.main()
