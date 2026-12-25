# SPDX-License-Identifier: GPL-3.0-or-later
"""Which pads of a net are one conductor inside their part, for the DC solves (copper_sheet, power_copper.branch_currents).

The name of a pad, "REF.NUMBER", is no terminal: several parts can carry one reference (four "REF**" mounting holes,
an unannotated board), and one part can repeat a number on lands that nothing joins inside it (a connector's hold-down
tabs). Joining those would short the board's copper through a part that does not conduct. So pads are one terminal
only within one footprint, and only when

- the footprint says so (Footprint.jumpers: KiCad's jumper pad groups and duplicate_pad_numbers_are_jumpers), or
- the DC plan puts current on their number: the plan's source or load is one node of the part (a supply pin, a tab)
  and its lands feed it together.

Any other repeat is solved apart, on its own copper, as KiCad's connectivity takes it. That can overstate a loss (a
tab that is joined inside but that neither the footprint nor the plan names), never hide a thin or missing link."""


class NetPad(tuple):
    """(token "REF.NUMBER", geometry, layers) of one pad, which also knows its footprint (`fp`, any hashable identity)
    and the bonded pad group of the footprint it belongs to (`bond`: index in Footprint.jumpers, else None)."""

    def __new__(cls, token, geom, layers, fp=None, bond=None):
        self = super().__new__(cls, (token, geom, layers))
        self.fp, self.bond = fp, bond
        return self


def bonds_of(footprint):
    """{pad number: index of its bonded group} of a board footprint."""
    return {str(num): k for k, grp in enumerate(getattr(footprint, "jumpers", None) or ()) for num in grp}


def terminals(pads, inj):
    """([terminal of each pad], {terminal: A}): equal terminals are one conductor. `pads`: NetPads, or plain (token,
    geometry, layers) of parts whose references are distinct. Parts that share a reference cannot be told apart by the
    plan: a current on their name is shared evenly between them."""
    ids, of = [], {}
    for i, p in enumerate(pads):
        fp, bond = getattr(p, "fp", None), getattr(p, "bond", None)
        if fp is None:
            fp = p[0].rsplit(".", 1)[0]
        t = (fp, "bond", bond) if bond is not None else (fp, p[0]) if inj.get(p[0]) else (fp, p[0], i)
        ids.append(t)
        of.setdefault(p[0], {})[t] = None
    amps = {}
    for tok, a in inj.items():
        for t in of.get(tok, ()):
            amps[t] = amps.get(t, 0.0) + a / len(of[tok])
    return ids, amps


def net_pads(space, nets=None):
    """{net: [NetPad]} of a routing space's pads (haslam.route.critical_space.Space), of `nets` or of every net."""
    pads, bonds = {}, {}
    fps = getattr(space, "fp_by_index", {})
    for items in space.pads_by_fp.values():
        for p in items:
            if p.kind == "pad" and (nets is None or p.net in nets) and isinstance(p.owner, tuple):
                part = getattr(p, "part", None)
                if part not in bonds:
                    bonds[part] = bonds_of(fps.get(part))
                pads.setdefault(p.net, []).append(NetPad(f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers, part,
                                                         bonds[part].get(str(p.owner[1]))))
    return pads
