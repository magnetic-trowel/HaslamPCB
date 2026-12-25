# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which nets may carry a copper zone: a fact of the design, read once and honoured by every pass that adds copper.

A design can limit its pours: a net whose copper must stay a track (a sense or a filtered supply, a fused or
current-limited rail), or a reviewer or fab that takes pours on ground alone. Two inputs state it:

- the board's intent file, `facts.requirements.pour_nets`: the complete list of the nets that may be poured, ground
  included when it may. An entry is a net's name; `*` and `?` match as in KiCad's own rules;
- the project's own rules: `(constraint disallow zone)` with a condition on the net (`A.NetName`, `A.NetClass`) or a
  layer clause, which KiCad's DRC checks too (haslam.route.rules.disallowed).

Both hold when both are given. A board that states neither has no limit, and nothing changes for it.

The limit is on added zones. A net that may not be poured still gets its copper as tracks: the rail pours of
haslam.route.power_copper become widened tracks, a power plane of haslam.route.ref_planes is no candidate. A zone the
input already has is the designer's and stays."""
from __future__ import annotations

import re
from pathlib import Path


def _glob(pattern):
    """A net pattern with KiCad's wildcards: * and ? only (a bus net's [ ] are literal, as fnmatch's are not)."""
    return re.compile("".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in pattern), re.S)


class PourNets:
    """allows(net, layer) for one board. `stated` is the intent's list (None: not stated); `rb` a rules board with
    the project's custom rules (None: no zone rule)."""

    def __init__(self, stated=None, rb=None, netclass=None):
        self.stated = None if stated is None else list(stated)
        self._pats = [_glob(p) for p in self.stated or []]
        self.rb = rb
        self._netclass = netclass or (lambda net: "Default")

    @property
    def limited(self):
        return self.stated is not None or self.rb is not None

    def why_not(self, net, layer=None):
        """Why a zone of `net` on `layer` is not allowed, or None when it is. layer None: a rule for some layers
        only does not forbid the net."""
        if not net:
            return None
        if self.stated is not None and not any(p.fullmatch(net) for p in self._pats):
            return "facts.requirements.pour_nets does not name it"
        if self.rb is not None:
            from . import rules as R
            nc = self._netclass(net)
            it = dict(type="Zone", net=net, netclass=nc, constituents=nc.split(","), copper=True, connected=True)
            layers = [layer] if layer else self.rb.copper
            if layers and all(R.disallowed(self.rb, dict(it, layer=l, layers=[l]), l, "zone") for l in layers):
                return "a (constraint disallow zone) rule of the project"
        return None

    def allows(self, net, layer=None):
        return self.why_not(net, layer) is None

    def unmatched(self, nets):
        """The stated entries that name no net of the board (a misspelt net would silently lose its pour)."""
        return [s for s, p in zip(self.stated or [], self._pats) if not any(p.fullmatch(n) for n in nets if n)]


def for_board(board_path, board=None):
    """The PourNets of the board file at `board_path` (its intent file and .kicad_dru lie beside it)."""
    from haslam.intent import facts as F
    path = Path(board_path)
    doc, _p = F.for_board(path)
    stated = (F.facts_of(doc).get("requirements") or {}).get("pour_nets")
    dru, rb = path.with_suffix(".kicad_dru"), None
    netclass = None
    if dru.exists() and "disallow" in dru.read_text(encoding="utf-8", errors="replace"):
        from haslam.board.kicad_file import load, netclass_of
        from . import rules as R
        from .ref_planes import copper_order
        board = board or load(path)
        rb = R.build(copper_order(board), {}, {}, set(board.nets), str(dru))
        if not any(c.type == "disallow" and "zone" in c.items for r in rb.rules for c in r.constraints):
            rb = None
        elif board.rules is not None:
            netclass = lambda net: netclass_of(board.rules, net) or "Default"      # noqa: E731
    return PourNets(stated, rb, netclass)


def hazards(output, project_board, out_board=None):
    """Zones of the board at `output` that its input `project_board` did not have, on nets the design does not let
    be poured; and stated names that match no net."""
    from haslam import hazards as H
    from haslam.board.kicad_file import load
    pn = for_board(project_board)
    if not pn.limited:
        return []
    b = out_board or load(output)
    given = {z.uuid for z in load(project_board).zones or []}
    out, bad = [], {}
    for z in b.zones or []:
        if not z.net or z.uuid in given:
            continue
        for l in z.layers or []:
            why = pn.why_not(z.net, l)
            if why:
                bad.setdefault((z.net, why), set()).add(l)
    for (net, why), layers in sorted(bad.items()):
        out.append(H.make("pour_on_disallowed_net", "block", "electrical",
                          f"A copper zone was added on {net} ({', '.join(sorted(layers))}), a net the design does not "
                          f"let be poured: {why}.", objects=[net], evidence=dict(layers=sorted(layers), rule=why),
                          fix="Remove the zone and route the net as tracks, or name the net in "
                              "facts.requirements.pour_nets if it may be poured."))
    miss = pn.unmatched(b.nets)
    if miss:
        out.append(H.make("pour_net_unknown", "warn", "data",
                          f"facts.requirements.pour_nets names {', '.join(miss)}, no net of this board: "
                          "a net spelt otherwise gets no pour.", objects=miss,
                          fix="Write the net's name as the board has it, with its sheet path."))
    return out
