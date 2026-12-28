# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A read-only netlist view of the board model (Contract 1), the only input comprehension uses.

`Netlist.from_board(board)` reads these Contract-1 fields and nothing else:
  Board.footprints (list or ref -> Footprint), Board.nets (name -> Net), Board.zones (net only);
  Footprint.ref, value, lib_id, uuid, attrs, fields, pads;
  Pad.number, net, kind, pinfunction, pintype;
  Net.name, netclass.
Also the board outline's bounding-box size and the stackup (haslam.circuit.edges: how long a route can
get, and how fast it propagates). Positions (x, y, rot, side), courtyards, tracks and vias are never read: comprehension
must not depend on where parts sit, so the same brief serves the place task (parts off the
board) and the routed reference. The only extra read is a footprint's schematic sheet (haslam.board's
`Footprint.sheet`, else its symbol `path`), which comes from the .kicad_pcb, not the schematic.

Pins are deduplicated per (pad number, net): an exposed pad split into nine pads is one pin.
"""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from functools import cached_property

from . import capacitors
from .values import NetName, clean_net, package, part_text


def _items(container):
    if container is None:
        return []
    if isinstance(container, dict):
        return list(container.values())
    return list(container)


def _attrs(a) -> frozenset:
    if a is None:
        return frozenset()
    if isinstance(a, dict):
        return frozenset(str(k) for k, v in a.items() if v)
    if isinstance(a, str):
        return frozenset(a.split())
    return frozenset(str(x) for x in a)


def _netname(n) -> str | None:
    if n is None:
        return None
    if isinstance(n, str):
        return n or None
    name = getattr(n, 'name', None)
    return name or None


def _filed(fp):
    """(value, fields) of the file where the facts state another part than the board (haslam.intent.facts), else None."""
    return getattr(fp, 'board_says', None) if (getattr(fp, 'fields', None) or {}).get('facts.parts.mpn') else None


def _sheet_of(fp) -> str | None:
    """The schematic sheet instance a footprint came from: haslam.board's `sheet` (sheet name path,
    e.g. '/Power/'), else the symbol `path` without its last UUID, else a Sheetname field."""
    s = getattr(fp, 'sheet', None)
    if s:
        return str(s)
    path = str(getattr(fp, 'path', '') or '')
    if path.count('/') >= 2:
        return path.rsplit('/', 1)[0]
    flds = getattr(fp, 'fields', None) or {}
    for k in ('Sheetname', 'Sheetfile'):
        if flds.get(k):
            return str(flds[k])
    return None


def _extent(board) -> tuple | None:
    """(w, h) mm of the bounding box of the board outline (Edge.Cuts), or None: the board's size, which
    bounds how long a route can be (haslam.circuit.edges); no part position is read."""
    bs = [g.bounds for g in _items(getattr(board, 'outline', None)) if hasattr(g, 'bounds') and not g.is_empty]
    if not bs:
        return None
    w = max(b[2] for b in bs) - min(b[0] for b in bs)
    h = max(b[3] for b in bs) - min(b[1] for b in bs)
    return (round(w, 3), round(h, 3)) if w > 0 and h > 0 else None


@dataclass(frozen=True)
class Pin:
    ref: str
    number: str
    net: str | None
    function: str      # pin function from the symbol ('' when absent)
    ptype: str         # pin electrical type without '+no_connect' ('' when absent)
    nc: bool           # typed no_connect
    pad_kind: str      # smd, thru_hole, np_thru_hole, connect

    @cached_property
    def fn(self) -> str:
        """Pin function, upper case, KiCad overbar, subscript and superscript markup removed (V_{DD} -> VDD,
        IO_{1} -> IO1, VBUS_{OUT} -> VBUS_OUT), and a trailing copy of the pad number dropped ('SW_6' on
        pad 6 -> 'SW': some libraries name pins function_number)."""
        f = re.sub(r'~\{([^}]*)\}', r'\1', self.function or '')
        f = re.sub(r'(?<![A-Za-z0-9])([A-Za-z])_\{([^}]*)\}', r'\1\2', f)
        f = re.sub(r'_\{(\d+)\}', r'\1', f)
        f = re.sub(r'_\{([^}]*)\}', r'_\1', f)
        f = re.sub(r'\^\{([^}]*)\}', r'\1', f)
        f = f.replace('{slash}', '/').strip().upper()
        num = (self.number or '').upper()
        if num and f.endswith('_' + num) and len(f) > len(num) + 1:
            f = f[:-(len(num) + 1)]
        return f

    @property
    def label(self) -> str:
        return f"{self.ref}.{self.number}" + (f" ({self.function})" if self.function and self.function != self.number else '')


@dataclass
class Part:
    ref: str                  # unique key (the reference designator; '#n' added to repeats)
    refdes: str               # as written on the board
    value: str
    lib_id: str
    fields: dict
    attrs: frozenset
    pins: list
    npads: int
    sheet: str | None
    uuid: str | None
    prefix: str = ''
    number: int | None = None
    filed: tuple | None = None        # (value, fields) of the board file where the facts state another part (haslam.intent.facts.restated)
    nets: frozenset = frozenset()
    _by_net: dict = field(default_factory=dict, repr=False)

    def __post_init__(self):
        m = re.match(r'([A-Za-z_#]+)(\d*)', self.refdes or '')
        self.prefix = (m.group(1).upper().rstrip('_') if m else '')
        self.number = int(m.group(2)) if m and m.group(2) else None
        by = defaultdict(list)
        for p in self.pins:
            if p.net:
                by[p.net].append(p)
        self._by_net = dict(by)
        self.nets = frozenset(by)

    @property
    def lib(self) -> str:
        return self.lib_id.split(':', 1)[0] if ':' in self.lib_id else ''

    @property
    def fpname(self) -> str:
        return self.lib_id.split(':', 1)[-1]

    @property
    def package(self):
        return package(self.lib_id)

    @property
    def capacitor(self):
        """What kind of capacitor its text and footprint name (haslam.circuit.capacitors.Kind)."""
        return capacitors.of_footprint(self)

    @property
    def dnp(self) -> bool:
        return 'dnp' in self.attrs

    @property
    def description(self) -> str:
        return str(self.fields.get('Description') or self.fields.get('description') or '')

    def text(self) -> str:
        """Value, footprint, description and part-number fields joined: the text keyword rules read."""
        return part_text(self.value, self.lib_id, self.fields)

    def as_filed(self) -> 'Part':
        """The part as the board file has it, where the facts state another one."""
        return replace(self, value=self.filed[0], fields=self.filed[1], filed=None) if self.filed else self

    def symbol_text(self) -> str:
        """text(), with what the board file said where another part is stated: for rules on what the pins are called, as the symbol is the board's."""
        return self.text() + (f" {self.as_filed().text()}" if self.filed else '')

    def pins_on(self, net: str) -> list:
        return self._by_net.get(net, [])

    def active_pins(self) -> list:
        """Pins with a net, not typed no_connect."""
        return [p for p in self.pins if p.net and not p.nc]


@dataclass
class NetView:
    name: str
    nn: NetName
    netclass: str
    pins: list = field(default_factory=list)

    @property
    def short(self) -> str:
        return self.nn.short

    @property
    def refs(self) -> set:
        return {p.ref for p in self.pins}


class Netlist:
    """Parts, nets and pins, with the indexes the inference rules need."""

    def __init__(self, parts: dict, nets: dict, zone_layers: dict | None = None, path: str = '',
                 extent_mm: tuple | None = None, stackup=None):
        self.parts = parts
        self.nets = nets
        self.zone_layers = zone_layers or {}
        self.path = path
        self.extent_mm = extent_mm      # (w, h) of the board outline's bounding box, or None
        self.stackup = stackup          # haslam.board.model.Stackup, or None

    def as_filed(self) -> 'Netlist':
        """The netlist with every part as the board file has it (Part.as_filed), its pins without what was inferred of them."""
        parts, nets = {}, {n: NetView(v.name, v.nn, v.netclass) for n, v in self.nets.items()}
        for key, part in self.parts.items():
            parts[key] = replace(part.as_filed(), pins=[replace(p) for p in part.pins])
            for p in parts[key].pins:
                if p.net:
                    nets[p.net].pins.append(p)
        return Netlist(parts, nets, self.zone_layers, self.path, self.extent_mm, self.stackup)

    # ------------------------------------------------------------ construction
    @classmethod
    def from_board(cls, board) -> 'Netlist':
        parts: dict[str, Part] = {}
        seen = defaultdict(int)
        netclass = {}
        for n in _items(getattr(board, 'nets', None)):
            nm = _netname(n)
            if nm:
                cl = str(getattr(n, 'netclass', '') or '')
                netclass[nm] = '' if cl == 'Default' else cl
        for fp in _items(getattr(board, 'footprints', None)):
            refdes = str(getattr(fp, 'ref', '') or '?')
            seen[refdes] += 1
            key = refdes if seen[refdes] == 1 else f"{refdes}#{seen[refdes]}"
            pins, keyset, npads = [], set(), 0
            for pd in _items(getattr(fp, 'pads', None)):
                npads += 1
                num = str(getattr(pd, 'number', '') or '')
                net = _netname(getattr(pd, 'net', None))
                pt = str(getattr(pd, 'pintype', '') or '')
                k = (num, net)
                if k in keyset or (not num and net):
                    # a pad on a net without a number is no pin: the footprint's extra copper (an inductor's or a sensor's
                    # unnumbered pads, fastino's L7 on both its nets). As pins they all were REF. on several nets, the
                    # one token the circuit model took for both ends of L7 (its DC path cut, the cell's current
                    # balancing nowhere)
                    continue
                keyset.add(k)
                pins.append(Pin(ref=key, number=num, net=net, function=str(getattr(pd, 'pinfunction', '') or ''),
                                ptype=pt.split('+')[0], nc='no_connect' in pt,
                                pad_kind=str(getattr(pd, 'kind', '') or '')))
            parts[key] = Part(ref=key, refdes=refdes, value=str(getattr(fp, 'value', '') or ''),
                              lib_id=str(getattr(fp, 'lib_id', '') or ''), fields=dict(getattr(fp, 'fields', None) or {}),
                              attrs=_attrs(getattr(fp, 'attrs', None)), pins=pins, npads=npads, sheet=_sheet_of(fp),
                              filed=_filed(fp), uuid=getattr(fp, 'uuid', None))
        nets: dict[str, NetView] = {}
        for p in parts.values():
            for pin in p.pins:
                if pin.net:
                    nv = nets.get(pin.net)
                    if nv is None:
                        nv = nets[pin.net] = NetView(pin.net, clean_net(pin.net), netclass.get(pin.net, ''))
                    nv.pins.append(pin)
        zl = defaultdict(int)
        for z in _items(getattr(board, 'zones', None)):
            nm = _netname(getattr(z, 'net', None)) or getattr(z, 'net_name', None)
            if nm:
                lys = getattr(z, 'layers', None) or [getattr(z, 'layer', None)]
                zl[nm] += max(1, len([x for x in lys if x]))
        return cls(parts, nets, dict(zl), str(getattr(board, 'path', '') or ''), extent_mm=_extent(board),
                   stackup=getattr(board, 'stackup', None))

    # ------------------------------------------------------------ queries
    def pins(self, net: str) -> list:
        nv = self.nets.get(net)
        return nv.pins if nv else []

    def parts_on(self, net: str) -> list:
        return [self.parts[r] for r in sorted(self.nets[net].refs)] if net in self.nets else []

    def other_net(self, part: Part, net: str) -> str | None:
        """For a two-net part, the net on its other side."""
        ns = [n for n in part.nets if n != net]
        return ns[0] if len(part.nets) == 2 and len(ns) == 1 else None

    def two_nets(self, part: Part) -> tuple | None:
        """(net_a, net_b) for a part with exactly two distinct nets on its active pins."""
        ns = sorted({p.net for p in part.active_pins()})
        return (ns[0], ns[1]) if len(ns) == 2 else None

    def netclass(self, net: str) -> str:
        nv = self.nets.get(net)
        return nv.netclass if nv else ''
