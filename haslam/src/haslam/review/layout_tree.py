# SPDX-License-Identifier: GPL-3.0-or-later
"""An unrouted trace-only current proxy. Never use it to omit verification."""
import math

def feeder_tree(nodes, width):
    """Return an octilinear minimum spanning tree in O(n²) time, O(n) memory.

    Nodes are (terminal, x, y, signed current). Width is the nominal trace
    width from design rules. End-point current is positive into board copper.
    The calculation is a sensitivity estimate on a hypothetical tree.
    """
    if not nodes or not width or width<=0 or not math.isfinite(width):
        return None
    nodes = sorted(nodes)
    keys, xs, ys, loads = zip(*nodes)
    if len(keys)!=len(set(keys)) or not math.isclose(
            math.fsum(i for i in loads if i>0),-math.fsum(i for i in loads if i<0),
            rel_tol=1e-10):
        return None
    currents = list(loads)
    count = len(keys)
    remaining = list(range(1, count))
    # Prim's algorithm with an explicit total edge order. A tie depends
    # on the sorted terminal IDs, never on board or dictionary order.
    closest = [None]*count
    order = []
    vertex = 0
    excess = math.sqrt(2.)-1.
    while remaining:
        for i in remaining:
            dx = abs(xs[vertex]-xs[i])
            dy = abs(ys[vertex]-ys[i])
            edge = (max(dx,dy)+excess*min(dx,dy),min(i,vertex),max(i,vertex))
            if closest[i] is None or edge<closest[i]:
                closest[i] = edge
        vertex = min(remaining,key=closest.__getitem__)
        remaining.remove(vertex)
        order.append(vertex)
    losses = []
    branches = []
    for i in reversed(order):
        length,lo,hi = closest[i]
        j = hi if i==lo else lo
        flow = currents[i]
        currents[j] += flow
        if not flow:
            continue
        a,b = (i,j) if flow>0 else (j,i)
        term = flow*flow*length/width
        if not math.isfinite(term):
            return None
        losses.append(term)
        branches.append(dict(source=keys[a],sink=keys[b],length_mm=length,
                             current_A=abs(flow),weighted_squares_A2=term))
    return dict(weighted_squares_A2=math.fsum(losses),branches=branches)


def forecast(geometry, state, loads):
    """Include unexcited taps in the tree. Exclude nets with declared planes.

    The branch current is the sum of signed injections on one side of the
    edge. It can flow past a zero-current pin without entering the device.
    An ambiguous contact or unresolved trace width invalidates the total.
    """
    planes = sorted(loads.keys() & geometry.planes.keys())
    names = sorted(loads.keys()-geometry.planes.keys())
    if not names:
        return None
    boxes = geometry.boxes(state)
    pos = (boxes[:,:2]+boxes[:,2:])/2.
    costs = []
    largest = None
    for net in names:
        if net not in geometry.nets or net not in geometry.score.rules:
            return None
        currents = loads[net]
        nodes = [(geometry.pin[i], *map(float,pos[i]), currents.get(geometry.pin[i],0.))
                 for i in geometry.nets[net]]
        if currents.keys()-{n for n,*_ in nodes}:
            return None
        try:
            tree = feeder_tree(nodes,geometry.score.rules[net][1])
            if tree is None:
                return None
            costs.append(tree["weighted_squares_A2"])
            for row in tree["branches"]:
                if largest is None or row["weighted_squares_A2"]>largest["weighted_squares_A2"]:
                    largest = dict(net=net,**row)
        except OverflowError:
            return None
    total = sum(costs)
    if not math.isfinite(total):
        return None
    return dict(weighted_squares_A2=total, largest=largest, excluded_plane_nets=planes,
                scope="Hypothetical trace tree at rule widths. Taps can carry through-current. "
                      "Verify routed DC, loops, coupling and heat before choosing.")
