# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Nets that carry a load's current and are no rail: a relay contact to its screw terminal, a low-side transistor to the
connector of what it switches, a fuse between two terminals. No supply pin or IC names them, so they read as signals.

A net is one when (loads):
- a part that exists to switch, protect or measure a load current has a power terminal on it: a relay contact, a fuse, a
  current shunt, or a transistor's channel ending at a connector (its other end on ground or a rail); and
- at least one more conducting part continues the path (a connector, or another part of _series kind); and
- nothing on it reads or drives a signal: no IC, module, optocoupler or crystal pin, no pull-up resistor to a rail, no
  capacitor or resistor into a net of an IC, no RF, audio or data connector.

Its current is bounded by the parts on it, never guessed from a name or a class. Every conducting part states a rating
(its value, part number or description, or the parts library) or does not. A net carries at most the largest rating of its
parts and at most what its other parts can bring in or take away; a part in series carries at most what either of its nets
does, so the weakest rated element limits its whole path. A transistor's rated drain current holds on an ideal heat sink,
so its land limits it too. Where no part states a rating the estimate is geometric: the
current that heats a track as wide as the narrowest land on the path by the design rise (IPC-2221 turned round), as the
part's maker sized that land for its current. It is marked assumed, and haslam.board_hazards asks for the real one.
The working voltage is only ever a stated one: the net's name, else a contact's or fuse's rated voltage as an upper bound (a terminal
block's is no sign of its use: most are rated 300 V or more)."""
import re

from . import values as V

# parts that conduct a load current from one terminal to the other
SERIES = ('fuse', 'ferrite', 'inductor', 'common_mode_choke', 'jumper', 'net_tie', 'switch')
SIGNAL_KINDS = ('ic', 'module', 'optocoupler', 'crystal', 'oscillator', 'antenna', 'microphone', 'transformer')
SIGNAL_CONNECTORS = ('rf', 'audio', 'usb', 'ethernet', 'hdmi', 'card', 'debug', 'board_to_board', 'ffc_fpc', 'sfp')
SHUNT_OHM = 0.2         # a resistor at or below this is a current shunt (haslam.circuit.roles)
LINK_OHM = 1.0          # at or below this it is in the power path (haslam.circuit.roles._series_power)
_AMPS = re.compile(r'(?<![\w.])[TF]?' + V.NUM + r'\s?(m?)A(?![\w/])')
_VOLTS = re.compile(r'(?<![\w.])' + V.NUM + r'\s?V(?:AC|DC)?(?![\w/])')


def _text(part):
    return ' '.join([part.value or '', *(str(v) for k, v in part.fields.items() if k not in ('Datasheet', 'Sheetfile', 'Sheetname', 'Reference'))])


def rated_amps(part):
    """(A, source) a part states for itself: written in its value, part number or description, else a parts-library record
    (a transistor's drain current, a diode's average current), else None. A list of ratings counts its first."""
    m = _AMPS.search(_text(part))
    if m:
        a = float(m.group(1)) * (1e-3 if m.group(2) else 1.0)
        if a > 0:
            return a, f"{part.refdes} states {m.group(0).strip()}"
    try:
        from haslam.excite.beliefs import lookup
        f = lookup(part.value) if part.value else {}
    except Exception:           # noqa: BLE001 - no library: the part states nothing
        f = {}
    for k in ('I_d_max_A', 'I_f_max_A'):
        if f.get(k):
            return float(f[k][0]), f"{part.refdes}: parts library {k}"
    return None


def rated_volts(part):
    v = [float(m.group(1)) for m in _VOLTS.finditer(_text(part))]
    return max(v) if v else None


def coil_nets(nl, roles, ref):
    """The two nets of a relay's coil: the pins its library calls A1/A2 or coil, else the pair its driver shows: a net with
    a transistor, IC or freewheel diode on it and the net that diode returns to, or the rail beside it. None: not known."""
    part = nl.parts[ref]
    named = {p.net for p in part.pins if p.net and (re.match(r'^(A[12]|COIL\w*)$', p.fn or '') or re.match(r'^A[12]$', p.number or ''))}
    if named:
        return named
    power = set(roles.rails) | set(roles.grounds)
    for n in sorted(part.nets):
        for p in nl.nets[n].pins:
            q = nl.parts[p.ref]
            if roles.parts[p.ref].kind == 'diode' and len(q.nets) == 2 and q.nets <= part.nets:
                return set(q.nets)
    driven = {n for n in part.nets if n not in power and any(roles.parts[p.ref].kind in ('transistor', 'ic') for p in nl.nets[n].pins)}
    fed = {n for n in part.nets if n in power}
    return (driven | fed) if len(driven) == 1 and len(fed) == 1 else None


def _channel(part):
    """The nets of a transistor's channel ({D} , {S}) or None."""
    by = {}
    for p in part.pins:
        if p.net:
            by.setdefault((p.fn or ' ')[0], set()).add(p.net)
    for a, b in (('D', 'S'), ('C', 'E')):
        if len(by.get(a, ())) == 1 and len(by.get(b, ())) == 1:
            return next(iter(by[a])), next(iter(by[b]))
    return None


def _conducts(nl, roles):
    """{ref: [set of nets one current passes between]}: every conducting part's power terminals."""
    out = {}
    for ref, part in nl.parts.items():
        pr = roles.parts[ref]
        if part.dnp:
            continue
        if pr.kind == 'relay':
            coil = coil_nets(nl, roles, ref)
            if coil is not None:
                out[ref] = [n for n in part.nets - coil]
        elif pr.kind == 'transistor':
            ch = _channel(part)
            if ch and ch[0] != ch[1]:
                out[ref] = list(ch)
        elif pr.kind == 'connector' or pr.kind == 'battery':
            out[ref] = list(part.nets)
        elif pr.kind == 'inductor' and len(part.nets) > 2:
            continue                                # coupled windings: a transformer (_signal), not a path
        elif pr.kind in SERIES and len(part.nets) >= 2:
            out[ref] = list(part.nets)
        elif pr.kind == 'resistor' and len(part.nets) == 2:
            o = V.resistance(part.value)
            if pr.subtype == 'shunt' or (o is not None and o <= LINK_OHM):
                out[ref] = list(part.nets)
    return out


def _signal(nl, roles, net, cond):
    """Whether something on `net` reads or drives it as a signal."""
    power = set(roles.rails) | set(roles.grounds)
    for p in nl.nets[net].pins:
        pr, part = roles.parts[p.ref], nl.parts[p.ref]
        if pr.kind in SIGNAL_KINDS or (pr.kind == 'inductor' and len(part.nets) > 2) or (pr.kind == 'connector' and pr.subtype in SIGNAL_CONNECTORS):
            return True
        if pr.kind == 'transistor' and net not in (cond.get(p.ref) or ()):
            return True                             # its gate or base
        if pr.kind in ('resistor', 'capacitor') and p.ref not in cond and len(part.nets) == 2:
            far = nl.other_net(part, net)
            if pr.kind == 'resistor' and far in roles.rails:
                return True                         # a pull-up: a dry contact or an open-drain output that is read
            if far not in power and any(roles.parts[q.ref].kind in ('ic', 'module') for q in nl.nets[far].pins):
                return True
    return False


def _triggers(nl, roles, net, cond):
    """Why `net` carries a load: the parts on it that exist to switch, protect or measure a load's current."""
    out = []
    power = set(roles.rails) | set(roles.grounds)
    kinds = [roles.parts[p.ref].kind for p in nl.nets[net].pins]
    for ref in sorted({p.ref for p in nl.nets[net].pins}):
        if net not in cond.get(ref, ()):
            continue
        pr, part = roles.parts[ref], nl.parts[ref]
        if pr.kind == 'relay':
            out.append(f"contact of relay {ref}")
        elif pr.kind == 'fuse' and len(part.nets) == 2:
            out.append(f"fuse {ref}")
        elif pr.kind == 'resistor' and (pr.subtype == 'shunt' or 0 < (V.resistance(part.value) or 0) <= SHUNT_OHM):
            out.append(f"current shunt {ref}")
        elif pr.kind == 'transistor' and 'connector' in kinds:
            far = next(n for n in cond[ref] if n != net)
            if far in power:
                out.append(f"transistor {ref} switches it to '{nl.nets[far].short}'")
    return out


def loads(nl, roles, land=None, t_cu=0.035, dT=10.0):
    """{net: dict(amps, assumed, why, volts_rated, limit)} of the load-current nets. land(ref, net): the width (mm) of the
    copper lands a part has on a net, or None; without it a net with no rating keeps amps None."""
    cond = _conducts(nl, roles)
    skip = set(roles.rails) | set(roles.grounds) | set(roles.switch_nodes) | set(roles.supply_returns)
    nets = {}
    for net in nl.nets:
        if net in skip or nl.nets[net].nn.unconnected:
            continue
        on = {p.ref for p in nl.nets[net].pins if net in cond.get(p.ref, ())}
        if len(on) < 2:
            continue
        why = _triggers(nl, roles, net, cond)
        if why and not _signal(nl, roles, net, cond):
            nets[net] = (on, why)
    # the ratings: a part's own, then every net's bound, then a series part's through its nets, to a fixed point
    inf = float('inf')
    from haslam.route.power_copper import ipc_current
    lim = {}
    for r in sorted({r for on, _ in nets.values() for r in on}):
        lim[r] = v = rated_amps(nl.parts[r]) or (inf, None)
        w = [x for x in (land(r, n) for n in cond[r]) if x] if land and roles.parts[r].kind == 'transistor' else []
        if w and ipc_current(min(w), dT, t_cu) < v[0]:
            # a transistor's rated drain current holds on an ideal heat sink; on a board its land and the track on it limit it
            lim[r] = (ipc_current(min(w), dT, t_cu), f"assumed: what a track as wide as {r}'s {min(w):.2f} mm land carries at {dT:g} K" +
                      (f" ({v[1]} on a heat sink)" if v[1] else ""))
    bound = {n: (inf, None) for n in nets}
    for _ in range(len(nets) + 1):
        done = True
        for n, (on, _w) in nets.items():
            a = sorted((lim[r] for r in on), key=lambda x: -x[0])
            rest = sum(x[0] for x in a[1:])
            new = a[0] if a[0][0] <= rest else (rest, a[1][1] if len(a) == 2 else 'the sum of its smaller parts\' ratings')
            if new[0] < bound[n][0]:
                bound[n], done = new, False
        for n, (on, _w) in nets.items():
            for r in on:
                if roles.parts[r].kind not in ('connector', 'battery') and len(cond[r]) == 2 and bound[n][0] < lim[r][0]:
                    lim[r], done = bound[n], False
        if done:
            break
    out = {}
    for n, (on, why) in sorted(nets.items()):
        a, src = bound[n]
        assumed = a == inf
        known = [lim[r] for r in on if lim[r][0] < inf]
        if assumed and known:                       # the parts without a rating could carry more than the one that has it
            a, src = max(known)
            src = f"assumed: {src.removeprefix('assumed: ')}; other parts on the net state none"
        elif assumed:
            w = [x for x in ((land(r, n), r) for r in sorted(on)) if x[0]] if land else []
            if w:
                mm, r = min(w)
                a = ipc_current(mm, dT, t_cu)
                src = f"assumed: no part on it states a current; what a track as wide as {r}'s {mm:.2f} mm land carries at {dT:g} K"
            else:
                a, src = None, 'no part on it states a current'
        assumed = assumed or str(src).startswith('assumed')
        v = [x for x in (rated_volts(nl.parts[r]) for r in on if roles.parts[r].kind in ('relay', 'fuse', 'switch')) if x]
        out[n] = dict(amps=None if a is None else float(f"{a:.3g}"), assumed=assumed, why='; '.join(why), limit=src,
                      volts_rated=min(v) if v else None, parts=sorted(on))
    return out


def widths(brief, stated=None, t_cu=0.035, dT=10.0):
    """{net: (heat width mm, assumed)} of the brief's load-current nets: `stated` currents ({net: A}, the design's own)
    before the parts' bound."""
    from haslam.physics.distribution import ipc_width_mm
    out = {}
    for n, d in (brief.get('nets') or {}).items():
        c = (d or {}).get('carries')
        if not c:
            continue
        a = (stated or {}).get(n)
        amps, assumed = (a, False) if a else (c.get('amps'), bool(c.get('assumed')))
        if amps:
            out[n] = (ipc_width_mm(amps, dT, t_cu), assumed)
    return out
